"""service_aliases 读写(服务画像方案 §4.1;重构 2026-11-16 切身份条目)。

模块名保留(``service_aliases``,40+ 引用点零改),底座已换
``service_identities``:别名 = 「某环境某服务以什么身份登录」的引用
声明(条目),slot/kind 字段退役 —— 注入键 = 条目名(slot=alias 口径
规约延续),kind 升服务主档(services.kind)。

注册校验**强约束**(口径延续):plate 态 ``alias_name``
必须通过 ``derive_base`` 落回已知服务集(目录 ∪ 主档)才可登记;
不可达且主档无此服务 → 校验恒失败。external 态不经目录派生
(base_service 显式指向主档 external 服务)。
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import delete as sa_delete, func, or_
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from loguru import logger

from ..models.auth_account import AuthAccount
from ..models.service import Service
from ..models.service_identity import ServiceIdentity
from . import service_names
from .account_pool_lock import lock_resolution_pools

if TYPE_CHECKING:
    from collections.abc import Callable

    from .env_chain import EnvChoice


class UnknownBaseService(Exception):
    """条目无法派生回已知服务集(裸声明 / plate 不可达且主档未登记)。"""


def identity_out(row: ServiceIdentity, *, kind: str = "plate",
                 env_id: int | None = None) -> dict:
    """条目行 → API 形状(字段名沿旧别名契约,前端零适配):
    ``slot`` = 条目名(取用键,规约延续);``kind`` 自服务主档带出。"""
    return {
        "aliasName": row.alias_name,
        "baseService": row.base_service,
        "slot": row.alias_name,
        "kind": kind,
        "envId": row.env_id if env_id is None else env_id,
        "refMode": row.ref_mode,
        "refUsername": row.ref_username or None,
        "display": row.display or "",
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


# 兼容别名(旧调用方):alias_out 需 kind —— 无主档 join 的调用点一律
# 先经 _kind_of 批量带出
async def _kinds_of(db: AsyncSession, base_services: set[str]) -> dict[str, str]:
    if not base_services:
        return {}
    rows = (await db.execute(
        select(Service.name, Service.kind).where(Service.name.in_(base_services))
    )).all()
    return {name: (kind or "plate") for name, kind in rows}


async def list_aliases(
    db: AsyncSession, *, base: str | None = None, q: str | None = None,
    alias: str | None = None, page: int = 1, page_size: int = 100,
) -> tuple[list[dict], int]:
    """M4(§6.3):q(alias/base/display 子串)+ base 精确 + Page 信封。
    返回 (当前页 dicts, 全量 total)。

    ``alias`` = 条目名**精确**过滤:``q`` 是子串模糊匹配且分页,「按名确认某一条目
    在不在」用它,同名条目落在后页就被当成没有(第二十一轮评审 P2-03);与 ``q``
    可叠加(各自独立过滤)。"""
    stmt = select(ServiceIdentity)
    if alias is not None:
        stmt = stmt.where(ServiceIdentity.alias_name == alias)
    if base is not None:
        stmt = stmt.where(ServiceIdentity.base_service == base)
    if q:
        stmt = stmt.where(or_(
            ServiceIdentity.alias_name.ilike(f"%{q}%"),
            ServiceIdentity.base_service.ilike(f"%{q}%"),
            ServiceIdentity.display.ilike(f"%{q}%"),
        ))
    total = (await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one()
    rows = (await db.execute(
        stmt.order_by(ServiceIdentity.alias_name)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    kinds = await _kinds_of(db, {r.base_service for r in rows})
    return ([identity_out(r, kind=kinds.get(r.base_service, "plate"))
             for r in rows], int(total))


async def _default_env_id(db: AsyncSession) -> int:
    """条目 env 必填(§1.3)的兜底:导入等无环境上下文的调用方落平台
    默认环境(环境链末位同款语义);无默认环境 → 明确拒绝。"""
    from ..models.environment import Environment

    env_id = (await db.execute(
        select(Environment.id).where(Environment.is_default.is_(True))
    )).scalar()
    if env_id is None:
        raise ValueError(
            "no_environment: 身份条目必须挂环境 —— 请先建环境并指定默认"
            "(或调用方显式传 env_id)")
    return env_id


async def create_alias_in_transaction(
    db: AsyncSession, *, alias_name: str,
    kind: str = "plate",
    base_service: str | None = None,
    catalog_names: "set[str] | None" = None,
    env_id: int | None = None,
    ref_mode: str = "default",
    ref_username: str = "",
    display: str = "",
    viewer: Any = None,
) -> ServiceIdentity:
    """Insert a new identity **without committing**(导入 W2/T2:建条目+写
    carry+建场景单事务落库,场景导入 v2.3 方案 §6)。

    校验行为与 :func:`create_alias` 一致(kind/derive_base/env 兜底);
    **提交与错误映射是调用方的责任**——alias_name 唯一,撞车的
    IntegrityError 在事务边界由调用方统一映射(如 ``alias_name_taken``)
    并回滚。返回**未 refresh** 的 row。

    ``catalog_names`` 为调用方在事务外预取的 plate 目录集合(P7-④:
    plate 调用不进事务)。旧 ``slot`` 参数随挂认证下拉退役(P2-B.6,
    条目模型无槽)。

    名字不能是存量场景声明的参与者标签(与身份条目名共用命名空间,映射
    来源第二步第二片):撞了抛 :class:`participants.ParticipantLabelTaken`
    (``ValueError`` 的子类),不落库。条目路由 / 实例建身份 / 导入建条目
    都经这里 —— 登记入口的唯一收口。``viewer`` = 发起登记的请求人:报错
    只给 TA 读得到的场景的明细(第十七份评审 P1-02;不传 = 都不给)。"""
    from . import participants

    clashes = await participants.label_clashes(db, [alias_name], viewer=viewer)
    if clashes:
        raise participants.ParticipantLabelTaken(
            participants.taken_message(clashes))
    if env_id is None:
        env_id = await _default_env_id(db)
    if base_service:
        # 显式服务锚(架构一致性轮):以服务主档为唯一权威 —— 同系统
        # 多服务时由用户选中的实例决定 base,不再靠别名前缀猜。
        # external 仍要求 base 指向主档第三方服务;plate/integration
        # 只要求主档已登记(目录派生是「无 base」时的兜底)。
        svc = (await db.execute(
            select(Service).where(Service.name == base_service)
        )).scalar_one_or_none()
        if svc is None:
            raise UnknownBaseService(
                f"unknown_base_service: {base_service!r} 不在服务主档")
        if kind == "external" and svc.kind not in ("external", "integration"):
            raise UnknownBaseService(
                f"unknown_base_service: {base_service!r} 不在服务主档的"
                "第三方服务内(external 条目须指向主档 external 服务;"
                "sut 服务请建 plate 条目)")
        base = svc.name
    elif kind == "external":
        # external 不派生 —— base_service 必须是主档登记的第三方服务
        # (重构:校验源从 plate 目录切主档,external 不受可达性影响)
        raise ValueError(
            "base_service_required: kind=external 须显式选择 base_service"
            "(主档登记的第三方服务名;不再派生 alias_name)")
    elif kind == "plate":
        # sut 派生候选 = plate 目录 sut 子集 ∪ 主档 plate 行
        # (重构:主档注册簿参与派生域)
        from . import plate_client

        if catalog_names is not None:
            names = set(catalog_names)
        else:
            entries = await plate_client.catalog_service_entries(refresh=True)
            names = {e["name"] for e in entries if e.get("kind") == "sut"}
        names |= set((await db.execute(
            select(Service.name).where(Service.kind == "plate"))).scalars())
        base = service_names.derive_base(alias_name, names)
        if base is None:
            # 强约束:含 plate 不可达且主档未登记场景
            raise UnknownBaseService(
                f"unknown_base_service: {alias_name!r} 不落在已知服务集内"
                "(裸声明不猜;plate 不可达且主档未登记时恢复后再登记;"
                "第三方服务请先在主档登记再建 external 条目)")
    else:
        raise ValueError(f"invalid_kind: {kind!r} (plate | external)")
    row = ServiceIdentity(
        alias_name=alias_name, base_service=base, env_id=env_id,
        ref_mode=ref_mode or "default", ref_username=ref_username or "",
        display=display or "")
    db.add(row)
    return row


async def create_alias(
    db: AsyncSession, *, alias_name: str,
    kind: str = "plate",
    base_service: str | None = None,
    env_id: int | None = None,
    ref_mode: str = "default",
    ref_username: str = "",
    display: str = "",
    viewer: Any = None,
) -> dict:
    """提交包装器(W2/T2):条目路由用;导入流水线走
    :func:`create_alias_in_transaction` 自管事务。旧 ``slot`` 参数随
    P2-B.6 退役(条目模型无槽;路由层兼容字段在请求模式层忽略)。"""
    row = await create_alias_in_transaction(
        db, alias_name=alias_name, kind=kind,
        base_service=base_service, env_id=env_id,
        ref_mode=ref_mode, ref_username=ref_username, display=display,
        viewer=viewer)
    await db.commit()
    await db.refresh(row)  # server_default 时间列:刷新防异步懒加载
    kind_row = (await db.execute(
        select(Service.kind).where(Service.name == row.base_service)
    )).scalar()
    return identity_out(row, kind=(kind_row or "plate"))


async def classify_services(
    db: AsyncSession, services: list[str],
) -> dict[str, list[str]]:
    """步骤 ``service`` 键 → 三态分类(P1.0 判定链;W7 入库分桶/
    W11 徽标与保存告警的数据源;重构:kind 自服务主档)。

    命中顺序:``alias_name`` 条目精确命中 → 其 base 的主档 kind;
    服务名在主档 → 主档 kind。两边都未命中 → ``unknown``(保存告警
    口径:提示接入 plate 或在主档登记 external)。
    """
    out: dict[str, list[str]] = {"plate": [], "external": [], "unknown": []}
    if not services:
        return out
    uniq = list(dict.fromkeys(services))
    id_bases = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service)
        .where(ServiceIdentity.alias_name.in_(uniq)))).all())
    names = set(uniq) | set(id_bases.values())
    kinds = dict((await db.execute(
        select(Service.name, Service.kind).where(Service.name.in_(names))
    )).all())

    def _one(svc: str) -> str:
        base = id_bases.get(svc, svc)
        k = kinds.get(base)
        if k in ("external", "integration"):
            return "external"
        if k == "plate":
            return "plate"
        return "unknown"

    for svc in uniq:
        out[_one(svc)].append(svc)
    return out


async def patch_alias(
    db: AsyncSession, alias_name: str, *,
    base_service: str | None = ...,
    kind: str | None = None,
    ref_mode: str | None = None,
    ref_username: str | None = None,
    display: str | None = None,
    flush_caches: Callable[[list[str]], None] | None = None,
) -> dict:
    """条目 patch:``ref_mode``/``ref_username``/``display`` 可改;
    ``base_service`` 仅 external 可改(重指主档第三方服务);``kind``
    由主档承载(条目不再可改 —— 转型走主档对账)。旧 ``slot`` 入参已
    随请求层清扫退役(输出面 ``slot`` = 条目名是 §2 键域契约,保留)。
    ``flush_caches``:改了取用口径时路由给的缓存失效回调(按条目名清查询
    视图的登录态与行集)—— 提交前后各同步一次,时机见
    ``_commit_with_cache_flush``(与批量换绑同一口径);只改展示名不传。
    """
    # alias_name 是业务键非主键(P1-7 收尾同款误用漏网:PK 是 int id,
    # db.get(str) 在 asyncpg 下直接 DataError → PATCH 端点必 500)
    row = (await db.execute(
        select(ServiceIdentity).where(
            ServiceIdentity.alias_name == alias_name)
    )).scalar_one_or_none()
    if row is None:
        raise KeyError(f"alias_not_found: {alias_name}")
    svc = (await db.execute(
        select(Service).where(Service.name == row.base_service)
    )).scalar_one_or_none()
    svc_kind = (svc.kind if svc else "plate")
    if base_service is not ...:
        if svc_kind != "external":
            raise ValueError(
                "base_service_immutable: 仅 external 条目可设置 base_service")
        target = (await db.execute(
            select(Service).where(Service.name == base_service)
        )).scalar_one_or_none()
        if target is None or target.kind not in ("external", "integration"):
            raise ValueError(
                f"kind_mismatch: base_service={base_service!r} 须指向主档"
                "第三方服务(external/integration)")
        row.base_service = base_service
    if kind is not None and kind != svc_kind:
        raise ValueError(
            f"kind_transition_invalid: kind 由服务主档承载({svc_kind!r}),"
            "条目不再可改 —— 转型走主档对账")
    if ref_mode is not None:
        if ref_mode not in ("default", "username"):
            raise ValueError(f"invalid_ref_mode: {ref_mode!r} (default | username)")
        row.ref_mode = ref_mode
    if ref_username is not None:
        row.ref_username = ref_username
    if display is not None:
        row.display = display
    # FE-04:patch 按合并后的**生效组合**校验(与创建面同规则)
    if row.ref_mode == "username" and not (row.ref_username or "").strip():
        raise ValueError(
            "ref_username_required: refMode=username 必须填写引用用户名")
    await _commit_with_cache_flush(db, flush_caches, [alias_name])
    await db.refresh(row)
    return identity_out(row, kind=svc_kind)


async def delete_alias(db: AsyncSession, alias_name: str) -> None:
    await db.execute(sa_delete(ServiceIdentity).where(
        ServiceIdentity.alias_name == alias_name))
    await db.commit()


async def _commit_with_cache_flush(
    db: AsyncSession, flush: Callable[[list[str]], None] | None,
    names: list[str],
) -> None:
    """提交,并在**提交前、提交后各同步调一次** ``flush(names)`` —— 两次都先于
    本协程之后的任何 await(行 refresh、审计)。

    为什么是两拍:「库上已提交」到「本协程恢复」之间有别的事件循环轮次,
    届时库里已是新口径、缓存里还是旧账户;提交前那一拍让这期间发起的查询
    不沿用缓存里的旧登录态,提交后那一拍把两拍之间装载到的旧值、连同它在途
    的一并作废(查询视图按凭证版本核对,见 query_view_runner._cred_version)。
    此前是提交 → 逐行 refresh → 路由逐条清缓存、逐条 await 审计:记第一条
    审计时第二条早已换绑完,旧登录态却还在缓存里(2026-12-26 第二轮评审
    P2-02;单条 PATCH 的同类窗口同批修)。
    """
    if flush is not None:
        flush(names)
    await db.commit()
    if flush is not None:
        flush(names)


class RebindConflict(Exception):
    """批量改绑(P02)的并发/口径冲突:条目查无、ref_mode=default 不
    参与、条目系统与发起账户不一致、条目已不再引用发起账户、或换绑后逐条取用不是所选账户(rebind_target_drift)。
    整批原子 —— 抛出即一条都没改。"""

    def __init__(self, alias_name: str, *, code: str, message: str,
                 current: dict | None = None) -> None:
        self.alias_name = alias_name
        self.code = code
        self.message = message
        self.current = current or {}
        super().__init__(message)


async def _rebind_target_pool(
    db: AsyncSession, *, system: str, to_username: str, to_account_id: int,
    to_source: str, to_project_id: int | None, owner_id: int,
) -> tuple[int | None, int | None]:
    """换绑目标的声明校验 → 取用池坐标 ``(请求人, 项目 id)``(与
    run_prepare._pool_clause 同一对参数)。

    声明要对得上:账户存在、就是 ``system`` 下用户名为 ``to_username`` 的那一
    行、在声明的池里(个人池 = 发起人自己的;项目池 = ``to_project_id``)——
    否则 ``ValueError``(调用面映射 422 ``rebind_target_mismatch``)。
    """
    def mismatch(why: str) -> ValueError:
        return ValueError(f"rebind_target_mismatch: {why}")

    acc = await db.get(AuthAccount, to_account_id)
    if acc is None or acc.system != system or acc.username != to_username:
        raise mismatch(
            f"账户 #{to_account_id} 不是系统 {system!r} 下用户名为 "
            f"{to_username!r} 的账户")
    if to_source == "personal":
        if acc.project_id is not None or acc.owner_id != owner_id:
            raise mismatch(f"账户 #{to_account_id} 不在你的个人池里")
        if to_project_id is not None:
            raise mismatch("个人池的账户不带 toProjectId")
        return owner_id, None
    if to_source == "project":
        if to_project_id is None or acc.project_id != to_project_id:
            raise mismatch(
                f"账户 #{to_account_id} 不在项目 #{to_project_id} 的凭证池里"
                "(toSource=project 须带该账户所在的 toProjectId)")
        return None, to_project_id
    raise mismatch(f"未知的取用池 {to_source!r}(personal / project)")


async def rebind_batch(
    db: AsyncSession, *, system: str, from_username: str,
    to_username: str, aliases: list[str],
    to_account_id: int, to_source: str, owner_id: int,
    to_project_id: int | None = None,
    flush_caches: Callable[[list[str]], None] | None = None,
) -> list[dict]:
    """P02 批量换绑(v0.43 定稿):把一批「指定用户名引用 ``from_username``
    的条目整批改指 ``to_username`` —— 事务保证整批成功或失败,不做
    「前几条成功、后几条失败」的部分成功。

    * 口径:只改 ``ref_username``;ref_mode=default 的条目**不参与**
      (跟随语义不因换账户被改成指定用户名 —— 想换跟随取用请去设
      默认账户);
    * 「原绑定未变」= 每条**当前仍引用** ``from_username``(旧值只有这一个,
      不另收逐条期望值),已改走即拒(409,前端刷新重取);条目所属系统
      (派生口径 base_service → services.system)与发起账户不一致同样拒
      —— 弹窗数据过期,防跨系统误改;
    * 并发:读取即加行锁(``FOR UPDATE``,持有到提交),并发的写入方拿到锁
      后读到的是对方提交后的值 —— 校验与写入之间没有可被插队的窗口,
      不会覆盖别人的改动;
    * ``from_username == to_username`` 直接拒(无操作语义);
    * ``flush_caches``:缓存失效回调(路由给 —— 按条目名清查询视图的登录态
      与行集),**整批**、提交前后各同步一次,都先于行 refresh 与审计(缘由
      见 ``_commit_with_cache_flush``;2026-12-26 第二轮评审 P2-02)。
    * ``to_account_id`` / ``to_source`` / ``to_project_id`` / ``owner_id``:
      目标账户与所属池的声明(2026-12-26 第三轮评审 P1-02)。换绑只写
      用户名,各条目换绑后在池里真正取到哪一行由取用规则定(同标签唯一
      → 池内同名唯一);前端逐条预演用的是打开弹窗那一刻的池,提交前
      池变了预演就不作数 —— 这里在同一事务里按声明重演逐条取用,取到
      的不是所选账户的整批拒绝(``rebind_target_drift``,409);账户与
      声明对不上 422(``rebind_target_mismatch``);
    * 重演与提交之间的并发:重演前取「账户池 × 系统」取用面的独占锁,握到
      提交(``account_pool_lock``)—— 账户的新建 / 删除 / 改系统取同一把锁的
      共享模式,不会插在重演与提交之间(2026-12-26 第四轮评审 P1-01);
    """
    if from_username == to_username:
        raise ValueError("rebind_same_username: 目标账户与当前账户相同,"
                          "没有要换的绑定")
    if not to_username.strip():
        # 与创建 / 单条 PATCH 的非空约束同一条(ref_username_required):请求层
        # 只校验 min_length,纯空白此前能入库 —— 前端按空白裁剪后是空、
        # 后端按原样比,解析分叉(2026-12-26 评审 P2-03)
        raise ValueError("ref_username_required: 目标账户的用户名不能是空白")
    names = list(dict.fromkeys(aliases))
    pool = await _rebind_target_pool(
        db, system=system, to_username=to_username,
        to_account_id=to_account_id, to_source=to_source,
        to_project_id=to_project_id, owner_id=owner_id)
    # 取用面的独占锁(2026-12-26 第四轮评审 P1-01):从重演前握到提交 —— 这个
    # 「账户池 × 系统」上的候选集到提交为止不会再变(账户的新建 / 删除 / 改系统
    # 取同一把锁的共享模式,会等着;见 account_pool_lock)。行锁只锁得住身份
    # 条目,锁不住往候选集里插新账户
    await lock_resolution_pools(db, (pool, system))
    rows = (await db.execute(
        select(ServiceIdentity).where(
            ServiceIdentity.alias_name.in_(names))
        .order_by(ServiceIdentity.id)        # 固定加锁顺序,避免两批交叉死锁
        .with_for_update())).scalars().all()
    by_name = {r.alias_name: r for r in rows}
    base_services = {r.base_service for r in rows}
    system_of = dict((await db.execute(
        select(Service.name, Service.system).where(
            Service.name.in_(base_services)))).all()) if base_services else {}
    kinds_of = await _kinds_of(db, base_services)
    # 先全量校验(任何一条不合法,第一条也不落),再整批改、一次提交
    for name in names:
        row = by_name.get(name)
        if row is None:
            raise RebindConflict(name, code="alias_not_found",
                                 message=f"alias_not_found: {name}")
        current = {"aliasName": name, "refMode": row.ref_mode,
                   "refUsername": row.ref_username or None}
        if row.ref_mode != "username":
            raise RebindConflict(
                name, code="rebind_default_not_supported",
                message=f"rebind_default_not_supported: {name} 是跟随默认"
                        "引用,不因换账户被改成指定用户名 —— 想换跟随取用"
                        "请去设默认账户",
                current=current)
        if system_of.get(row.base_service) != system:
            raise RebindConflict(
                name, code="rebind_system_mismatch",
                message=f"rebind_system_mismatch: {name} 所属系统"
                        f"({system_of.get(row.base_service)!r})与发起账户"
                        f"({system!r})不一致,请刷新后重试",
                current=current)
        if (row.ref_username or "") != from_username:
            raise RebindConflict(
                name, code="rebind_ref_changed",
                message=f"rebind_ref_changed: {name} 的引用用户名已变化"
                        f"(现为 {(row.ref_username or '')!r}),请刷新后重试",
                current=current)
    for name in names:
        by_name[name].ref_username = to_username
    # 服务端重演逐条取用(同一事务,读得到上面刚改的引用;抛出即整批回滚)
    from .run_prepare import pick_bindings

    await db.flush()
    pool_owner, pool_project = pool
    got = {p.slot: p.account_id for p in await pick_bindings(
        db, pool_owner, names, cred_project_id=pool_project)}
    for name in names:
        if got.get(name) != to_account_id:
            why = ("取不到或有歧义" if got.get(name) is None
                   else "取到了同名的另一个账户")
            raise RebindConflict(
                name, code="rebind_target_drift",
                message=f"rebind_target_drift: {name} 换绑后{why},不是所选"
                        "账户 —— 账户池变了,请刷新后重试",
                current={"aliasName": name, "refMode": "username",
                         "refUsername": to_username})
    await _commit_with_cache_flush(db, flush_caches, names)
    for row in by_name.values():
        await db.refresh(row)
    # 回包的 kind 取条目所属主档(与单条 PATCH 同口径;主档缺行按 plate)
    return [identity_out(by_name[n],
                         kind=kinds_of.get(by_name[n].base_service, "plate"))
            for n in names]


def effective_alias(svc: str, bindings: dict | None) -> str:
    """服务键的生效别名(authz M2a S6:``serviceBindings`` = 服务键 →
    别名):绑定选了别名取之,否则服务键自身 —— 条目默认与 carry 别名键
    的**唯一**换名口径(地址不经此:同基础服务校验保证部署地址一致)。"""
    b = (bindings or {}).get(svc)
    alias = b.get("alias") if isinstance(b, dict) else None
    return alias if isinstance(alias, str) and alias else svc


class BindingAliasInvalid(ValueError):
    """执行配置写面闸不过的载体(调用方映射 422 ``{code, message,
    service, alias}``):绑定选择的别名不存在 / 与服务键不同基础服务;
    参与者键的字符集;``systems`` 分组键重复(:func:`validate_unique_services`,
    ``service`` 与 ``alias`` 都是重复的服务键)。"""

    def __init__(self, code: str, message: str, *, service: str,
                 alias: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.service = service
        self.alias = alias


async def validate_binding_aliases(
    db: AsyncSession, bindings: dict | None,
) -> None:
    """绑定选择的条目须存在,且与服务键同基础服务(服务键的基础服务 =
    其条目行 ``base_service``,非条目即自身)—— 选条目只换身份 / carry
    条目键,不许借道改地址(地址只由环境决定)。"""
    pairs = {svc: effective_alias(svc, bindings)
             for svc in (bindings or {})}
    pairs = {s: a for s, a in pairs.items() if a != s}
    if not pairs:
        return
    names = set(pairs) | set(pairs.values())
    base_of = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_(names)))).all())
    for svc, alias in pairs.items():
        if alias not in base_of:
            raise BindingAliasInvalid(
                "binding_alias_unknown", f"别名 {alias!r} 不存在",
                service=svc, alias=alias)
        if base_of[alias] != base_of.get(svc, svc):
            raise BindingAliasInvalid(
                "binding_alias_mismatch",
                f"别名 {alias!r} 不属于服务 {svc!r} 的基础服务"
                f"({base_of[alias]} ≠ {base_of.get(svc, svc)})",
                service=svc, alias=alias)


async def validate_slot_overrides(
    db: AsyncSession, alias_overrides: dict[str, str] | None,
) -> None:
    """执行配置绑定(换用条目)的归属闸:声明条目与换用目标都须存在,且
    同基础服务 —— 换用只换「池内取哪条身份」,不许借道把别家基础服务的
    凭证注入原槽位发往原地址(与 ``validate_binding_aliases`` 两分支同款
    口径)。两处调用,同一道闸:

    * 写面(新建与 PATCH):不过 → 调用面映射 422;
    * 运行期(``slot_lookup_overrides``,2026-12-17 第八份评审):写面只
      在保存时过一次,之后条目可以被重指(``patch_alias``)或删掉
      (``delete_alias``;配置里的绑定是 JSON,引用计数管不到)——
      换用表出表之前再核一次,不过 → 预检 contextError、派发 409。

    刻意差异:本闸**键侧无回落** ——
    ``validate_binding_aliases`` 的服务键允许未注册(回落自身为基础
    服务),而这里声明条目必须真实存在于注册表:换用键是池内取用条目,
    未注册 = 无池身份 —— 写面 422 优于静默接受死配置;运行期同样拒
    (此前落到「条目未登记」的误导性分类)。对齐时勿反向抄回落。"""
    pairs = {k: v for k, v in (alias_overrides or {}).items() if k != v}
    if not pairs:
        return
    names = set(pairs) | set(pairs.values())
    base_of = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_(names)))).all())
    for declared, target in pairs.items():
        if declared not in base_of:
            raise BindingAliasInvalid(
                "slot_alias_unknown", f"声明条目 {declared!r} 不存在",
                service=declared, alias=declared)
        if target not in base_of:
            raise BindingAliasInvalid(
                "slot_alias_unknown", f"换用条目 {target!r} 不存在",
                service=declared, alias=target)
        if base_of[target] != base_of[declared]:
            raise BindingAliasInvalid(
                "slot_alias_mismatch",
                f"换用条目 {target!r} 不属于声明条目 {declared!r} 的基础服务"
                f"({base_of[target]} ≠ {base_of[declared]})",
                service=declared, alias=target)


async def credential_alias_hits(
    db: AsyncSession, steps: list,
    bindings: dict[str, dict] | None = None,
) -> dict[str, str]:
    """别名表凭证默认命中(raw 服务键 → 条目名;authz M2a S6:按服务键的
    **生效别名**取条目 —— 方案选了 ``fin → fin-maker`` 就吃 ``fin-maker``
    声明的槽)。查表失败降级 {}(别名默认是增强,不是前置条件)。订阅
    内容指纹同消费本函数。"""
    from .run_materialize import referenced_services
    eff = {svc: effective_alias(svc, bindings)
           for svc in referenced_services(steps or [])}
    try:
        hits = await credential_aliases_for(db, sorted(set(eff.values())))
    except Exception:  # noqa: BLE001
        logger.warning("service_aliases: credential default lookup failed; skipped")
        return {}
    hits = hits or {}
    return {svc: hits[a] for svc, a in eff.items() if a in hits}


async def exec_auth_aliases(
    db: AsyncSession, steps: list,
    bindings: dict[str, dict] | None = None,
    *,
    extra_scan_nodes: list | None = None,
) -> list[str]:
    """执行凭证注入清单 —— **五个装载入口的唯一实现,算法不得漂移**
    (N1 归一 + 评审 §3.1A:单场景执行/集成/导出经 ``run_prepare.prepare_
    exec``,Suite 编排与 Suite 预检经 ``run_prepare.graph_auth_aliases``
    直接调用):

    ``${auth.<name>.*}`` 模板扫描(auth_ref_scan,definition steps
    **+ config.setup/teardown 条目**,webhook v4 §3.2 —— setup 引用的
    凭证此前既不进清单也不注入,令牌范围与运行时注入同时生效)
    ∪ 步骤服务条目(``credential_alias_hits``,按绑定选中的生效别名)。
    去重保序。方案绑定 authAlias 一源随 S6 退役。
    """
    from .auth_ref_scan import scan_auth_aliases
    nodes = list(steps or [])
    if extra_scan_nodes:
        nodes.extend(extra_scan_nodes)
    hits = await credential_alias_hits(db, nodes, bindings)
    return list(dict.fromkeys([*scan_auth_aliases(nodes), *hits.values()]))


def setup_teardown_nodes(definition: dict) -> list:
    """``config.setup`` / ``config.teardown`` 条目(策略形态,不是 step,
    无 call.service —— 不进别名集,但 ``params`` 可含 ``${auth.*}``,
    扫描源须并入;§3.2/D30)。"""
    cfg = (definition or {}).get("config") or {}
    out: list = []
    for slot in ("setup", "teardown"):
        entries = cfg.get(slot)
        if isinstance(entries, list):
            out.extend(e for e in entries if isinstance(e, dict))
    return out


async def exec_auth_aliases_of_definition(
    db: AsyncSession, definition: dict,
    bindings: dict[str, dict] | None = None,
) -> list[str]:
    """定义级注入清单(steps ∪ setup/teardown 扫描;§3.2 唯一口径)。"""
    return await exec_auth_aliases(
        db, (definition or {}).get("steps") or [], bindings,
        extra_scan_nodes=setup_teardown_nodes(definition or {}))


async def unregistered_identities(
    db: AsyncSession, definition: dict,
) -> list[str]:
    """声明侧存在性闸(决策 1「引用即登记」,阶段 0):定义引用的身份
    条目名 diff 注册表,返回未登记名(有序去重)。

    引用集 = ``exec_auth_aliases_of_definition`` 单源口径(steps ∪
    setup/teardown 模板扫描 ∪ 步骤服务条目默认命中);登记集 =
    ``ServiceIdentity.alias_name``(全局唯一)。与 ``validate_binding_
    aliases`` 职责互补:那边管**换用目标**(绑定值存在 + 同基础服务),
    这里管**声明侧存在**——同一文件、一次调用链挂保存/更新/导入。

    off/audit/enforce 三态由调用方按 ``settings.REGISTRY_ONLY_
    IDENTITIES`` 分派;本函数只报事实,不做处置。
    """
    names = await exec_auth_aliases_of_definition(db, definition or {})
    if not names:
        return []
    known = set((await db.execute(
        select(ServiceIdentity.alias_name).where(
            ServiceIdentity.alias_name.in_(names)))).scalars())
    return sorted(set(names) - known)


def _usable_declared_url_v(value: object) -> bool:
    """authored 声明值可用性(与 run_materialize._usable_declared_url
    同口径):非空字符串且非全空白;空/空白视同缺。"""
    return isinstance(value, str) and bool(value.strip())


async def service_reference_audit(
    db: AsyncSession, definition: dict,
) -> tuple[list[str], list[str]]:
    """服务引用注册化审计(架构终态,2026-11-21):返回
    ``(unregistered_keys, declared_url_keys)`` —— 引用的服务键
    diff 注册域 + 带 authored URL 的引用键。调用方(路由闸/导入链)
    按 ``REGISTRY_ONLY_SERVICES`` 三态分派;本函数只报事实。

    * 引用键集 = ``referenced_services(steps)`` ∪ range 服务名 ∪ range
      实例派生出的身份条目名(范围收敛面:范围里的服务/实例也是引用 ——
      同样须注册;scope 不参与 same_base 闸,envMixed 亦保持 steps 口径);
    * 注册域 = 主档 ``services.name`` ∪ 条目表 ``alias_name``
      (DB-only,不依赖 plate 目录可达性 —— 目录未同步主档的键按
      未注册报,指引服务注册页同步/登记);
    * authored URL = ``config.services[键]`` 非空值(② 层退役的清理
      对象;空白值视同缺,不算活跃声明)。
    """
    from .run_materialize import referenced_services
    from .service_scope import (iter_scope_refs, scope_identity_keys,
                                scope_service_names)

    defn = definition or {}
    refs = iter_scope_refs(defn)
    keys = sorted(
        set(referenced_services(defn.get("steps") or []))
        | set(scope_service_names(refs))
        | set(await scope_identity_keys(db, refs)))
    if not keys:
        return [], []
    known: set[str] = set()
    if keys:
        known.update((await db.execute(
            select(Service.name).where(Service.name.in_(keys)))).scalars())
        known.update((await db.execute(
            select(ServiceIdentity.alias_name).where(
                ServiceIdentity.alias_name.in_(keys)))).scalars())
    declared = (defn.get("config") or {}).get("services")
    declared = declared if isinstance(declared, dict) else {}
    with_url = sorted(k for k in keys
                      if _usable_declared_url_v(declared.get(k)))
    return sorted(set(keys) - known), with_url


async def validate_participant_bindings(
    db: AsyncSession, systems: list | None,
) -> None:
    """执行配置条目参与者绑定的写面闸(映射来源第一步,2026-12-17):
    ``systems[].participants`` = {参与者键: 身份条目名},基础服务 = 该条的
    ``service``。键的字符集(``participant_key_invalid``);条目须已登记
    (``slot_alias_unknown``)且基础服务就是该条的 ``service``
    (``slot_alias_mismatch``)—— 参与者解析出的身份条目最终会把凭证注入
    这个服务的地址,与 :func:`validate_slot_overrides` 同一款口径。
    ``systems`` 的元素是 ``SystemSubConfig`` 模型。"""
    from .participants import KEY_RE
    pairs: list[tuple[str, str, str]] = []        # (service, 键, 条目名)
    for s in systems or []:
        service = str(getattr(s, "service", "") or "")
        for key, target in (getattr(s, "participants", None) or {}).items():
            if not KEY_RE.match(str(key)):
                raise BindingAliasInvalid(
                    "participant_key_invalid",
                    f"参与者键 {key!r} 须以字母开头,只含字母、数字、下划线,"
                    "1～32 位(不含连字符)", service=service, alias=str(key))
            pairs.append((service, str(key), str(target)))
    if not pairs:
        return
    base_of = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_({t for _, _, t in pairs})))).all())
    for service, key, target in pairs:
        if target not in base_of:
            raise BindingAliasInvalid(
                "slot_alias_unknown",
                f"参与者 {key} 在 {service} 上绑定的身份条目 {target!r} 不存在",
                service=service, alias=target)
        if base_of[target] != service:
            raise BindingAliasInvalid(
                "slot_alias_mismatch",
                f"参与者 {key} 绑定的身份条目 {target!r} 属于基础服务 "
                f"{base_of[target]},不是 {service}",
                service=service, alias=target)


def _service_key_of(system: object) -> str:
    """``systems`` 条目的分组键:写面是 ``SystemSubConfig`` 模型,存量行的
    载荷是 dict —— 查重、空白检查与存量审计共用同一读法。"""
    if isinstance(system, dict):
        return str(system.get("service") or "")
    return str(getattr(system, "service", "") or "")


def duplicate_services(systems: list | None) -> dict[str, int]:
    """``systems[].service`` 里出现不止一次的服务键 → 出现次数(按首次
    出现的次序;按原样比 —— 带空白的键先由 :func:`validate_service_keys`
    拒掉,存量行里它与原样的键是两个键,运行期也确实不互相覆盖)。写面闸
    :func:`validate_unique_services` 与存量审计脚本
    ``scripts/audit_stale_exec_config_bindings.py`` 同一实现。"""
    counts: dict[str, int] = {}
    for s in systems or []:
        if not isinstance(s, dict) and not hasattr(s, "service"):
            continue
        key = _service_key_of(s)
        counts[key] = counts.get(key, 0) + 1
    return {k: n for k, n in counts.items() if n > 1}


#: 零宽不换行空格 / BOM(U+FEFF,类别 Cf)。前端 ``String.prototype.trim()``
#: 去得掉、Python ``str.strip()`` 去不掉的字符只有这一个(2026-12-20,
#: 第十五份外部评审 P3-01;基本平面逐码位比对过):不去它,带 BOM 的服务键
#: 就绕过服务名闸,而页面上它与去掉 BOM 的名字是同一个(页面存不回来)。
BOM = "\ufeff"


def _edge_stripped(key: str) -> str:
    """服务键去掉首尾的空白与 BOM 之后的形态。覆盖面是前端 ``trim()`` 的
    **超集**(第十六份评审 P3-01:这里原先写「一致」,略偏):前端去的
    (空白 + U+FEFF,共 25 个码位)这里都去;另外 ``strip()`` 还去 Python
    认作空白、前端 ``trim()`` 不去的五个控制字符(U+001C～U+001F、
    U+0085)—— 后端更严,不构成前后端不一致。两种隔着、叠几层都去得掉。
    前端同一覆盖面的实现在 ``src/utils/serviceKey.ts``,两侧各有用例逐码位
    钉住(``tests/test_exec_config_duplicate_service.py``)。"""
    while True:
        trimmed = key.strip().strip(BOM)
        if trimmed == key:
            return key
        key = trimmed


def malformed_service_keys(systems: list | None) -> list[str]:
    """``systems[].service`` 里带首尾空白 / BOM,或去掉之后是空的服务键
    (原样,按首次出现的次序)。写面闸 :func:`validate_service_keys` 与存量
    审计脚本同一实现。"""
    out: list[str] = []
    for s in systems or []:
        if not isinstance(s, dict) and not hasattr(s, "service"):
            continue
        key = _service_key_of(s)
        if key != _edge_stripped(key) and key not in out:
            out.append(key)
    return out


def malformed_service_key_reason(key: str) -> str:
    """不合法的服务键是哪一种:``blank``(去掉首尾的空白与 BOM 之后是空)、
    ``bom``(带 BOM,可同时带空白)、``padded``(只带空白)。审计脚本用。"""
    if not _edge_stripped(key):
        return "blank"
    if key.strip() != key.strip().strip(BOM):
        return "bom"
    return "padded"


def _key_defects(key: str) -> str:
    """消息里的标注:纯空白 / 首尾空白 / 首尾 BOM / 首尾空白 + 首尾 BOM
    (两种隔着的时候,各自去掉对方再看)。"""
    if not _edge_stripped(key):
        return "纯空白"
    core = key.strip(BOM)
    defects: list[str] = []
    if core != core.strip():
        defects.append("首尾空白")
    if key.strip() != key.strip().strip(BOM):
        defects.append("首尾 BOM")
    return " + ".join(defects)


def validate_service_keys(systems: list | None, *,
                          source: str = "") -> None:
    """执行配置 ``systems`` 分组键的写面闸(一):服务名不能带首尾空白,
    也不能是纯空白(2026-12-19,第十四份外部评审 P2-01);首尾的 BOM 同样
    不算名字的一部分(2026-12-20,第十五份外部评审 P3-01)。

    前端编辑器保存前会去掉首尾空白再比重复,后端此前按原样比 ——
    ``"fin.order"`` 与 ``"fin.order "`` 直写 API 能存进去(两条「不同」
    的子配置),页面上却存不回来。带空白的服务键在运行期与任何步骤服务
    都对不上(这一条的参与者绑定、carry 不生效)。前端的 ``trim()`` 还去
    BOM,Python 的 ``strip()`` 不去 —— ``"\\ufefffin.order"`` 是同一种前后端
    不一致。

    闸放在写面而不是模型上:回包 ``ExecConfigView.systems`` 用的也是
    ``SystemSubConfig``,模型上一加校验,存量行里带空白的服务键会让读面
    直接报错。存量行的读面不改,由审计脚本点名。``source``:复制面给源
    配置的称呼。"""
    bad = malformed_service_keys(systems)
    if not bad:
        return
    listed = "、".join(f"{k!r}({_key_defects(k)})" for k in bad)
    raise BindingAliasInvalid(
        "exec_config_service_key_invalid",
        f"{source + ' ' if source else ''}子配置的服务名不合法:{listed}"
        " —— 服务名不能带首尾空白,也不能是空白;首尾的 BOM(U+FEFF,不可见,"
        "常从表格复制 / 文本导入带进来)同样不算名字的一部分",
        service=bad[0], alias=bad[0])


def validate_unique_services(systems: list | None, *,
                             source: str = "") -> None:
    """执行配置 ``systems`` 分组键的写面闸(二):同一个 ``service`` 只能
    有一条子配置(2026-12-19,第十三份外部评审 P1-03)。与(一)的先后
    (:func:`validate_systems_shape`)就是多错并存时的首错。

    ``service`` 是分组键 —— 参与者绑定、carry 覆盖与删除都按它落成「服务
    → 值」(``exec_config._flatten``,后一条覆盖前一条);重复时前一条的
    参与者映射整段不生效,保存、读回、运行期都不提示。两道分组键的闸都
    排在另两道写闸之前:分组键定了,「该条的 service」才有所指。

    ``source``:复制面给源配置的称呼(进消息,指向要改的那一行)。存量行
    的读面不改,由审计脚本点名。"""
    dups = duplicate_services(systems)
    if not dups:
        return
    listed = "、".join(f"{k} ×{n}" for k, n in dups.items())
    first = next(iter(dups))
    raise BindingAliasInvalid(
        "exec_config_duplicate_service",
        f"{source + ' ' if source else ''}子配置里服务名重复:{listed}"
        " —— 同一服务只能有一条子配置(参与者绑定按服务只取最后一条,"
        "其余条目的不生效)",
        service=first, alias=first)


def validate_systems_shape(systems: list | None, *,
                           source: str = "") -> None:
    """执行配置 ``systems`` 分组键的写面闸(创建 / PATCH / 复制同一处):
    先服务名(空白),后查重。"""
    validate_service_keys(systems, source=source)
    validate_unique_services(systems, source=source)


async def same_base_violations(
    db: AsyncSession, definition: dict,
    *, extra_bases: "dict[str, str] | None" = None,
) -> list[dict]:
    """声明侧**同 base** 闸(TOK-07 声明面收口;评审 P2 登记,阶段 3):
    逐步骤把声明的身份引用配对到所在步骤服务,已登记条目的 base 必须
    == 步骤服务的基础服务(基础服务口径与 ``validate_binding_aliases``
    同款:条目行 ``base_service``,非条目即自身)—— 直写 API 可声明
    跨服务条目引用(他服务凭证注入本服务地址),编排器选取器只给同基
    候选,这里是直写口子的保存面收口。

    扫描面 = ``auth_ref_scan.step_auth_refs``(步骤内 ``${auth.*}``
    模板 + ``call.user`` 直引)。刻意边界:
    * 未登记名跳过 —— 存在性是 ``unregistered_identities`` 的业务,
       本闸只裁已登记条目;否则 base 回落自身会造假阳性;
    * **``extra_bases``**:手配草稿名
       → base 的叠层(``auth_drafts.base_overrides``)。闸在落池前跑,
       草稿名未入库、按「未登记跳过」会整体漏裁;叠层把它们视为
       「将登记且 base 已知」参与比对 —— 跨服务引用草稿首存即拦,
       不再等到第二次 PUT(彼时条目已入库才被裁);
    * ``config.setup``/``teardown`` 条目与无 ``call.service`` 的步骤
       跳过 —— 无步骤服务锚点,不比对(其引用仍受存在闸覆盖);
    * 步骤服务键默认命中(条目名 == 服务键)自比同 base,无信息量,
       不产生行。

    返回违规清单(有序去重):``{index, service, identity,
    identityBase, serviceBase}``;index = definition.steps 下标。
    off/audit/enforce 三态由调用方分派;本函数只报事实。
    """
    from .auth_ref_scan import step_auth_refs
    steps = (definition or {}).get("steps")
    if not isinstance(steps, list):
        return []
    pairs: list[tuple[int, str, str]] = []
    scan_names: set[str] = set()
    svc_keys: set[str] = set()
    for idx, st in enumerate(steps):
        if not isinstance(st, dict):
            continue
        call = st.get("call")
        svc = call.get("service") if isinstance(call, dict) else None
        if not isinstance(svc, str) or not svc:
            continue
        svc_keys.add(svc)
        for name in step_auth_refs(st):
            scan_names.add(name)
            pairs.append((idx, svc, name))
    if not pairs:
        return []
    base_of = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_(scan_names | svc_keys)))).all())
    overrides = extra_bases or {}
    out: list[dict] = []
    seen: set[tuple[int, str, str]] = set()
    for idx, svc, name in pairs:
        if name in base_of:
            id_base = base_of[name]
        elif name in overrides:
            # 草稿名:落池前未入库,base 由 system→代表服务派生叠进来
            id_base = overrides[name]
        else:
            continue  # 未登记且非草稿 → 存在闸业务,这里跳过
        svc_base = base_of.get(svc, svc)
        if id_base == svc_base:
            continue
        key = (idx, svc, name)
        if key in seen:
            continue
        seen.add(key)
        out.append({"index": idx, "service": svc, "identity": name,
                    "identityBase": id_base, "serviceBase": svc_base})
    return out


async def credential_aliases_for(
    db: AsyncSession, raw_names: list[str],
) -> dict[str, str]:
    """执行期读:条目名 → 精确命中(重构:条目存在即声明身份,注入键 =
    条目名 —— 旧「别名可空槽」语义随条目化退役,迁移已补齐全量声明)。

    只做精确命中;绑定选条目的换名在调用方(``credential_alias_hits``
    按生效别名查)。凭证按执行者本人池子解析(resolve_exec_auths)。
    """
    if not raw_names:
        return {}
    rows = (await db.execute(
        select(ServiceIdentity.alias_name).where(
            ServiceIdentity.alias_name.in_(raw_names)))).scalars().all()
    return {name: name for name in rows}


def fold_slot_names(
    auth_aliases: list[str], slot_map: dict[str, str] | None,
) -> list[str]:
    """声明条目名按换用表换成实际取用的条目名:表里没有的保持原名,
    换成空名的丢掉;保持传入的顺序,不去重。

    换用表与 ``slot_lookup_overrides`` / 参与者映射同一个形状(声明名 →
    池取用条目),两份映射在调用方先并成一张表再折。
    """
    lookup = slot_map or {}
    return [n for n in (lookup.get(a, a) for a in auth_aliases) if n]


async def slot_lookup_overrides(
    db: AsyncSession, steps: list,
    bindings: dict[str, dict] | None = None,
    alias_overrides: dict[str, str] | None = None,
) -> dict[str, str]:
    """执行配置绑定的取用换条目映射(分层②,§5 注入表):{声明条目(注入
    标签,场景引用) → 池取用条目}。

    条目解析序:别名(缺省)> 执行配置绑定(覆盖)> 池内默认账户
    行(最终账号)。覆盖只换**池内命中哪条** —— 注入标签(场景步骤
    ``call.user``/``${auth.*}`` 引用的声明条目)不变,场景零改动可跑。
    ``${auth.X}`` 模板直引条目的标签不受别名键覆盖影响(无别名关系)。

    出表之前过归属闸 ``validate_slot_overrides``(2026-12-17 第八份
    评审;不过抛 ``BindingAliasInvalid``):写面只在保存时校验过一次,
    之后换用目标可以被重指到别的基础服务或删掉 —— 换用表只从这里出,
    出的每一份都复核,库场景与临时调用两个调用面就是同一道门。只有被
    步骤引用的声明条目出表,没人引用的绑定失效不在这里拦。
    """
    if not alias_overrides:
        return {}
    from .run_materialize import referenced_services
    eff = {svc: effective_alias(svc, bindings)
           for svc in referenced_services(steps or [])}
    hits = await credential_aliases_for(db, sorted(set(eff.values())))
    out: dict[str, str] = {}
    for _svc, alias in eff.items():
        label = hits.get(alias)
        lookup = alias_overrides.get(alias)
        if label and lookup and lookup != label and label not in out:
            out[label] = lookup
    await validate_slot_overrides(db, out)
    return out


async def base_urls_for(
    db: AsyncSession, raw_names: list[str],
    *, env: "EnvChoice | None" = None,
) -> dict[str, str]:
    """执行期读:raw 服务键 → 地址 —— services 物化优先级链「场景
    声明 > **③** > 缺口引擎报错」的数据源。

    authz M2a S6:**部署表单源** —— 服务键 → 基础服务 → 本次环境的部署
    地址(``env_chain.deployment_urls``);无环境(环境链全空)= 无 ③。
    别名自带 ``base_url`` 与影子期合并规则随别名瘦身退役(0047)。

    优先级裁决在唯一组装点 ``materialize_run_copy._apply_services``,
    本函数只提供数据。
    """
    if not raw_names or env is None or env.env_id is None:
        return {}
    from .env_chain import deployment_urls
    return await deployment_urls(db, raw_names, env.env_id)


# ─── 注册化保存/导入闸 判定单源 ──────────────────

from dataclasses import dataclass  # noqa: E402  (闸单源置于模块尾部)


@dataclass(frozen=True)
class RegistryGateOutcome:
    """身份三态闸 + 服务引用三态闸的判定结果(纯值)。

    enforce/audit 的拒收与告警载体(HTTP 头 / ImportRejected / 响应
    dict)由消费面映射;本单源只负责三态解析与判定,未知取值一律按
    off 处理并告警(闸失效最坏退化为现状,不因配置手误把保存面炸死
    —— 保存闸既有成文拍板)。"""

    identity_mode: str
    identity_mode_valid: bool
    unregistered: list[str]
    base_violations: list[dict]
    service_mode: str
    service_mode_valid: bool
    service_unregistered: list[str]
    service_authored_urls: list[str]


async def registry_gate_outcome(
    db: AsyncSession, definition: dict, *,
    extra_known: "set[str] | None" = None,
    extra_bases: "dict[str, str] | None" = None,
) -> RegistryGateOutcome:
    """保存(scenarios)与导入(scenario_import)共用的闸判定单源。

    此前两消费面各自实现判定分支 —— import 侧无未知取值告警(静默
    按 off)且分支互有漂移;本函数收口后形状不可能再漂移。"""
    from ..core.config import settings

    idm = settings.REGISTRY_ONLY_IDENTITIES
    idm_valid = idm in ("off", "audit", "enforce")
    if not idm_valid:
        logger.warning(
            "REGISTRY_ONLY_IDENTITIES 取值 %r 不在 off/audit/enforce,"
            "按 off 处理", idm)
        idm = "off"
    svm = settings.REGISTRY_ONLY_SERVICES
    svm_valid = svm in ("off", "audit", "enforce")
    if not svm_valid:
        logger.warning(
            "REGISTRY_ONLY_SERVICES 取值 %r 不在 off/audit/enforce,"
            "按 off 处理", svm)
        svm = "off"

    unreg: list[str] = []
    base_v: list[dict] = []
    svc_unreg: list[str] = []
    svc_url: list[str] = []
    if idm in ("audit", "enforce"):
        unreg = await unregistered_identities(db, definition)
        if extra_known:
            # 手配(§3.3 阶段 2)随保存同事务建条目 —— 引用名此刻未
            # 入库,闸判定时视为「将登记」(时序:闸在 store 落池前)。
            unreg = [n for n in unreg if n not in extra_known]
        # 参与者声明的标签(映射来源第一步)不是注册表的条目:它由执行
        # 配置的参与者映射解析到条目,存在闸这里视为「已知」。同基础服务
        # 的比对不用叠层:same_base_violations 对未登记名本来就跳过,而
        # 声明的标签不可能是已登记条目(保存面查撞名),步骤与标签的服务
        # 对不对得上由保存面的参与者校验判。
        from .participants import resolve_labels
        unreg = [n for n in unreg if n not in resolve_labels(definition)]
        base_v = await same_base_violations(db, definition,
                                            extra_bases=extra_bases)
    if svm in ("audit", "enforce"):
        svc_unreg, svc_url = await service_reference_audit(db, definition)
    return RegistryGateOutcome(
        identity_mode=idm, identity_mode_valid=idm_valid,
        unregistered=unreg, base_violations=base_v,
        service_mode=svm, service_mode_valid=svm_valid,
        service_unregistered=svc_unreg,
        service_authored_urls=svc_url)
