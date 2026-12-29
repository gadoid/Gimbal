"""CRUD store for composer_run_schemes(workbench spec §5;UPC M2 §16.1)。

行形状:关系的做关系(scenario 归属/name 唯一/default 标记/组合绑定
显式列在列),文档的做文档(方案体一个 JSON payload,camelCase wire
形状)。store 层错误约定:ValueError("name_conflict") /
ValueError("default_protected") / KeyError(scheme_id) —— 路由层负责
翻译成 409/405/404。

UPC M2(§16.1 组合绑定读写点收敛):

* **绑定唯一持久化事实 = ``account_combo_id`` 显式列**(§20.2);API
  同名 DTO 字段(``accountComboId``)在此双向映射 —— ``normalized()``
  把 payload 里的该键**恒剥**(含历史残留与恶意直写),持久化 payload
  不再保存绑定,无第二事实源。
* ``project_id`` 从父场景派生(冗余校验键,复合 FK 钉死一致),创建
  时随场景写入,此后不存在独立修改归属的路径。
* **复制恒剥绑定**(§5.1/v4 §4.3:副本 = 新建),但**继承阻塞**
  (§20.3:复制不得通过普通空绑定清除 blocked —— 源 blocked 则副本
  blocked,同原因)。
* ``revision`` 乐观锁:修复命令与绑定变更 expected_revision 原子校验,
  方案内容保存同事务递增(§20.3「绑定与 revision 同事务」)。
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.composer_run_scheme import ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from . import scheme_write_audit

DEFAULT_SCHEME_NAME = "默认方案"

# M2 RunOptions 形状(执行参数收进 options 包裹;stepTo/nRuns→
# step_to/n_runs 蛇形,logSub→subscribe,plugins 删除 Q15)
_EMPTY_OPTIONS: dict = {
    "step_from": None, "step_to": None, "n_runs": 1, "parallel": 1,
    "subscribe": None,
}
_EMPTY_PAYLOAD: dict = {
    "dataSetSelection": [], "injectionEntryIds": [], "serviceBindings": {},
    "options": dict(_EMPTY_OPTIONS),
}

_UNSET: Any = object()


def normalized(payload: dict | None) -> dict:
    """合并缺省键,保证 wire 形状完整(存量/旧端点数据可能缺新键)。

    旧形状兼容:只有 dataSetIds(整库语义)而无行级选择时,合成
    dataSetSelection(spec v3 §4 权威键;rowIndexes 空 = 整库)。
    执行参数:M10 RunOptions 形状(options 包裹),迁移已完成
    (scripts/migrate_scheme_run_options.py --apply),不再收旧平铺键。

    UPC M2(§16.1):``accountComboId`` 恒剥 —— 绑定走显式列,
    payload 不保存(入参残留/历史行/直写一律剥离,无第二事实源)。
    Q04(2026-12-22)同款:``execConfigId`` 走显式列 ``exec_config_id``。
    """
    p = dict(payload or {})
    p.pop("accountComboId", None)
    p.pop("execConfigId", None)
    out = dict(_EMPTY_PAYLOAD)
    out.update({k: v for k, v in p.items() if k in out})
    # 旧形状兼容:只有 dataSetIds(整库语义)而无行级选择时,合成
    # dataSetSelection(spec v3 §4 权威键;rowIndexes 空 = 整库)。
    # 合成必须放 update 之后 —— 路由层模型 dump 恒带显式空
    # dataSetSelection([]),先合成会被它盖回,经 /run-schemes 创建的
    # 旧形状方案将静默丢数据集(审计追修)。
    if not p.get("dataSetSelection") and p.get("dataSetIds"):
        out["dataSetSelection"] = [
            {"datasetId": d, "rowIndexes": []} for d in p["dataSetIds"]
        ]
    # authz M2a S6:绑定 = 服务键 → {alias};存量形态的 url/authAlias
    # 读面剥离(0047 已清洗落库值,此处兜底防旧行漏网)
    from ..schemas.scenario_composer import scrub_retired_bindings
    out["serviceBindings"] = scrub_retired_bindings(out["serviceBindings"])
    # authz M2a S2.1:方案环境(环境链第二位)—— 设置了才落键,未设置
    # 的方案 wire 形状不变(不补 null 键)
    if p.get("environmentId") is not None:
        out["environmentId"] = p["environmentId"]
    return out


def _sanitize_default(payload: dict) -> dict:
    p = normalized(payload)
    p["dataSetSelection"] = []
    p["injectionEntryIds"] = []
    return p


async def _next_scheme_id(db: AsyncSession) -> str:
    """分配最小未用的 rs-NNN(仿 data_set_store._next_dataset_id)。"""
    rows = (await db.execute(select(ComposerRunScheme.scheme_id))).scalars().all()
    used = {r for r in rows if r.startswith("rs-")}
    n = 1
    while f"rs-{n:03d}" in used:
        n += 1
    return f"rs-{n:03d}"


async def _scenario_project_id(db: AsyncSession, scenario_id: str) -> int:
    """方案归属从父场景派生(§20.2 冗余校验键的唯一写入来源)。"""
    pid = (await db.execute(
        select(ComposerScenario.project_id).where(
            ComposerScenario.scenario_id == scenario_id)
    )).scalar_one_or_none()
    if pid is None:
        raise KeyError(scenario_id)
    return pid


def _to_wire(row: ComposerRunScheme, *,
             repair_reason: str | None = None) -> dict:
    # 迁移完成:不再展开平铺键;前端读 options 形状(M10/RunOptions)。
    # UPC M2:accountComboId ↔ 显式列双向映射;repairStatus/revision
    # 随行;repairReason 由路由层经 §20.3 授权投影后注入(此处缺省
    # None = ready;内部精确原因不直接序列化)。
    return {
        # 0071(计划 1A+1B):不可变 UID 随读面带出 —— Scheme 身份的
        # 比较一律用它(订阅固化 scheme_uid;响应模型字段化见路由层)
        "schemeUid": str(row.scheme_uid),
        "schemeId": row.scheme_id,
        "name": row.name,
        "isDefault": bool(row.is_default),
        "accountComboId": row.account_combo_id,
        # Q04:方案固定的执行配置(显式列;None = 不固定,运行时跟项目默认)
        "execConfigId": row.exec_config_id,
        "repairStatus": row.repair_status,
        "repairReason": (repair_reason if row.repair_status == "blocked"
                         else None),
        "revision": row.revision,
        **normalized(row.payload),
    }


#: 兼容分类(改造计划 §3.1「存量分类与迁移」;台账 §3.194)。原因的顺序即读面
#: ``compatReasons`` 的顺序。
COMPAT_NEW = "new"
COMPAT = "compat"
COMPAT_REASON_PIN = "pin"
COMPAT_REASON_COMBO = "combo"
COMPAT_REASON_BINDINGS = "bindings"
COMPAT_REASON_BLOCKED = "blocked"


def compat_kind(row: ComposerRunScheme) -> tuple[str, list[str]]:
    """方案按行上**实际存储的值**分类 —— 每次读取重新识别,不落库、不重写数据:

    * ``("new", [])``:无固定配置 / 直绑组合 / 服务绑定,且 ``ready`` —— 可进
      新界面(数据、注入、策略与只读生效资源);
    * ``("compat", [...])``:带哪几类绑定就点名哪几类(pin / combo / bindings);
      待修复的即便三类绑定都空也算(blocked)—— 先修复,不绕过原修复状态。

    旧客户端整稿 PUT 写回绑定,下一次读取就是 compat;清掉又回 new。只在路由
    读面随行带出(``compatKind`` / ``compatReasons``),不进执行配方。"""
    flags = scheme_write_audit.binding_flags(row)
    reasons = [r for r, on in ((COMPAT_REASON_PIN, flags["hasPin"]),
                               (COMPAT_REASON_COMBO, flags["hasCombo"]),
                               (COMPAT_REASON_BINDINGS, flags["hasBindings"]))
               if on]
    if row.repair_status != "ready":
        reasons.append(COMPAT_REASON_BLOCKED)
    return (COMPAT, reasons) if reasons else (COMPAT_NEW, [])


async def ensure_default_scheme(
    db: AsyncSession, scenario_id: str, *, commit: bool = True,
) -> None:
    """``commit=False``:调用方自持事务(场景集的单事务深拷贝)—— 默认方案
    行只入队,随调用方的事务一起成败。"""
    hit = (await db.execute(
        select(ComposerRunScheme.id).where(
            ComposerRunScheme.scenario_id == scenario_id,
            ComposerRunScheme.is_default.is_(True),
        )
    )).scalar_one_or_none()
    if hit is None:
        db.add(ComposerRunScheme(
            scheme_id=await _next_scheme_id(db),
            scenario_id=scenario_id,
            project_id=await _scenario_project_id(db, scenario_id),
            name=DEFAULT_SCHEME_NAME,
            is_default=True,
            payload=dict(_EMPTY_PAYLOAD),
        ))
        if commit:
            await db.commit()


async def list_schemes(
    db: AsyncSession, scenario_id: str, *,
    repair_reasons: dict[str, str | None] | None = None,
) -> list[dict]:
    rows = (await db.execute(
        select(ComposerRunScheme)
        .where(ComposerRunScheme.scenario_id == scenario_id)
        .order_by(ComposerRunScheme.is_default.desc(), ComposerRunScheme.name)
    )).scalars().all()
    reasons = repair_reasons or {}
    return [_to_wire(r, repair_reason=reasons.get(r.scheme_id))
            for r in rows]


async def create_scheme(
    db: AsyncSession, scenario_id: str, *,
    name: str, payload: dict, is_default: bool = False,
    account_combo_id: int | None = None,
    exec_config_id: int | None = None,
    actor: scheme_write_audit.Actor | None = None,
) -> dict:
    """新建方案。``actor``(改造计划 S00 旧写入观测;台账 §3.193):给了就在
    同一事务落一条 ``scheme.create`` 审计行(写入后的三个绑定标记);不给 =
    系统路径(默认方案物化、场景复制),不落。"""
    if not is_default and name == DEFAULT_SCHEME_NAME:
        raise ValueError("name_conflict")
    exists = (await db.execute(
        select(ComposerRunScheme.id).where(
            ComposerRunScheme.scenario_id == scenario_id,
            ComposerRunScheme.name == name,
        )
    )).scalar_one_or_none()
    if exists is not None:
        raise ValueError("name_conflict")
    row = ComposerRunScheme(
        scheme_id=await _next_scheme_id(db),
        scenario_id=scenario_id,
        project_id=await _scenario_project_id(db, scenario_id),
        name=name, is_default=is_default,
        # 原生新建 = 已确认组合语义(绑定或空绑定都 ready;§20.3
        # 状态机 [*] → Ready),修复状态不接受调用方指定
        repair_status="ready",
        account_combo_id=account_combo_id,
        exec_config_id=exec_config_id,
        payload=_sanitize_default(payload) if is_default else normalized(payload),
    )
    db.add(row)
    # scheme_uid 由库默认生成:flush 之后行上才有,审计行才取得到
    await db.flush()
    if actor is not None:
        scheme_write_audit.record(
            db, action="scheme.create", actor=actor,
            source=scheme_write_audit.SOURCE_CREATE,
            scheme_id=row.scheme_id, project_id=row.project_id,
            scenario_id=row.scenario_id, scheme_uid=row.scheme_uid,
            before=None, after=scheme_write_audit.binding_flags(row))
    await db.commit()
    return _to_wire(row)


async def get_row(
    db: AsyncSession, scenario_id: str, scheme_id: str,
) -> ComposerRunScheme:
    row = (await db.execute(
        select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == scenario_id,
            ComposerRunScheme.scheme_id == scheme_id,
        )
    )).scalar_one_or_none()
    if row is None:
        raise KeyError(scheme_id)
    return row


async def resolve_unit_scheme(
    db: AsyncSession, scenario_id: str, *, scheme_id: str | None,
    row_spec: Any = None,
) -> tuple[dict | None, str | None]:
    """编排**单元**的方案选择(评审四轮 P2-5:预检与执行器共用单源,
    与 ``graph_units.resolve_graph_units`` 同语义):

    * 显式 ``scheme_id`` → 该方案(找不到 = 引用失效,error 非空);
    * 仅选行(row_spec,无 schemeId)→ 默认方案;
    * 都没有 → **裸基线**(None, None)—— 执行器不选方案,预检不得
      误报 blocked(修前预检走 resolve_for_run 回落默认/首个)。

    返回 ``(scheme, error)``,scheme 为 list_schemes 同形态 DTO
    (含 ``repairStatus``);error 非空时执行器将 GraphDispatchError。
    """
    if scheme_id is None and row_spec is None:
        return None, None
    schemes = await list_schemes(db, scenario_id)
    if scheme_id is not None:
        scheme = next(
            (s for s in schemes if s.get("schemeId") == scheme_id), None)
        if scheme is None:
            return None, f"scheme not found: {scheme_id}"
        return scheme, None
    return next((s for s in schemes if s.get("isDefault")), None), None


async def resolve_for_run(
    db: AsyncSession, scenario_id: str, scheme_id: str | None,
) -> ComposerRunScheme | None:
    """执行时的方案选择(唯一实现,集成链与入站调用共用)。

    指定 → **必须属于本场景**(跨场景/不存在视为未指定,回落默认 ——
    与集成链既有口径一致);未指定 → 默认方案;无默认 → 首个;场景
    无方案 → None(空配方执行)。

    新鲜发起(令牌调用与 JWT 手动)的「指定方案不存在 / 跨场景」在路由层
    先拦成 422(``scheme_not_owned`` —— 调用方显式给了错的 id,静默回退
    默认会让它跑错配方);本函数的回落语义服务于重跑回放、集成链与
    「模板上存了一个已删除的方案 id」这类存量场景。
    """
    scheme = None
    if scheme_id:
        scheme = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == scheme_id,
            ComposerRunScheme.scenario_id == scenario_id,
        ))).scalar()
    if scheme is None:
        row = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == scenario_id,
            ComposerRunScheme.is_default == True,  # noqa: E712
        ))).scalar()
        scheme = row or (await db.execute(
            select(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == scenario_id)
        )).scalars().first()
    return scheme


class SchemeRevisionConflict(Exception):
    """调用方看到的方案版本与库里的不一致 —— 派发面 / 生效预览 409
    ``scheme_revision_conflict``,预检 ``contextError`` 同码。

    2026-12-16 第五份评审:执行器的入队快照锁得住随请求下发的绑定与参数,
    锁不住账户组合(派发时按方案现读);带上 ``expectedRevision`` 由服务端
    在读取处判定,关掉「检查与使用之间」的窗口。

    2026-12-17 第六份评审 P1-01:方案编号取最小未用(删了会被复用),新方案
    的修订又从 1 起 —— 只比修订,「删除后同号同版重建」会被放行(两个方案
    可以绑着完全不同的账户组合)。版本 = 实体 + 修订:实体是库生成的
    ``schemeUid``,删除重建必不同;``recreated`` 标明这一种。"""

    def __init__(self, scheme_id: str, expected: int, actual: int, *,
                 recreated: bool = False) -> None:
        self.scheme_id = scheme_id
        self.expected = expected
        self.actual = actual
        self.recreated = recreated
        super().__init__(
            (f"方案 {scheme_id} 已被删除后重建(不是你看到的那个方案):"
             f"刷新方案后重新发起") if recreated else
            (f"方案 {scheme_id} 在别处改过(你看到的是第 {expected} 版,"
             f"现在是第 {actual} 版):刷新方案后重新发起"))


def check_scheme_version(scheme, expected_revision: int | None,
                         expected_scheme_uid: str | None = None) -> None:
    """方案版本校验 —— 预检 / 生效预览 / 派发三入口共用的唯一实现。

    请求带了 ``expectedRevision`` 与 ``expectedSchemeUid`` 就与**已经取到
    的那一行**比:先比实体,再比修订;校验与后续装配消费同一份记录,不会
    校验完再读出另一个版本。两样都不带 = 旧客户端,不校验;``scheme`` 为空
    (raw / 场景无方案)同样不校验。只带一样在入口就拒(422)—— 只比修订
    正是第六份评审指出的放行口子,走到这里说明入口漏了,抛错不静默放行。"""
    if expected_revision is None and expected_scheme_uid is None:
        return
    if expected_revision is None or expected_scheme_uid is None:
        raise ValueError("expectedRevision 与 expectedSchemeUid 须成对")
    if scheme is None:
        return
    scheme_id = str(getattr(scheme, "scheme_id", ""))
    if str(getattr(scheme, "scheme_uid", "") or "") != str(expected_scheme_uid):
        raise SchemeRevisionConflict(
            scheme_id, int(expected_revision),
            int(getattr(scheme, "revision", 0) or 0), recreated=True)
    actual = int(getattr(scheme, "revision", 0) or 0)
    if actual != int(expected_revision):
        raise SchemeRevisionConflict(
            scheme_id, int(expected_revision), actual)


async def update_scheme(
    db: AsyncSession, scenario_id: str, scheme_id: str, *,
    name: str | None, payload: dict | None,
    account_combo_id: Any = _UNSET,
    exec_config_id: Any = _UNSET,
    expected_revision: int | None = None,
    actor: scheme_write_audit.Actor | None = None,
    source: str = scheme_write_audit.SOURCE_LEGACY_PUT,
) -> dict:
    """方案保存(整稿 PUT)。``account_combo_id``:_UNSET = 调用方未传
    (保留存量);None = 解绑;int = 换绑 —— 绑定与 revision 同事务
    (§16.1)。``exec_config_id`` 同一组语义(Q04:None = 取消固定;int =
    固定为该行;不传不动)。blocked 方案的绑定改动由 ck_scheme_combo_repair 在库层
    拒绝(普通 PATCH 不得清除阻塞,§20.3)—— 修复命令经
    ``services.scheme_repair`` 专用路径,不经此处。

    ``expected_revision``(评审二轮 P2-14,可选 CAS):传入时在恒取的
    行锁内校验,不匹配抛 ``ValueError("revision_conflict")``;未传
    维持「最后写入」语义(兼容存量客户端),但评审六轮 P2-3 起写入
    基于**行锁内重读**的当前值 —— 不再是过期快照上的盲覆盖
    (「200 但未生效」与 revision 重号一并消除)。

    ``actor`` / ``source``(改造计划 S00 旧写入观测;台账 §3.193):给了
    ``actor`` 就在同一事务落一条 ``scheme.update`` 审计行,记写入前后三个
    绑定标记(行锁内重读之后、改动之前取前值);``source`` 缺省是整稿 PUT,
    S10 的新编辑命令走同一入口时另给。"""
    row = await get_row(db, scenario_id, scheme_id)
    # 评审六轮 P2-3:保存**恒取方案行锁** —— 修前仅 CAS 腿刷新
    # FOR UPDATE,无 CAS 保存工作在过期快照上:并发 rebind 提交后,
    # 解绑 PUT 的 ORM 对象仍持旧值,「赋同值」不产生 UPDATE diff →
    # 200 但绑定未生效,且 revision 从旧值 +1 与并发写共享同号
    # (破坏后续 CAS token 的唯一性)。行锁位于调用方 combo 校验
    # (require_combo_bindable 已锁组合行)之后,combo→scheme 全序不变;
    # 锁内重读后 revision 严格递增。
    await db.refresh(row, with_for_update=True)
    if expected_revision is not None and expected_revision != row.revision:
        raise ValueError("revision_conflict")
    before = scheme_write_audit.binding_flags(row)
    if row.is_default:
        if payload is not None:
            row.payload = _sanitize_default(payload)
    else:
        if name is not None:
            if name == DEFAULT_SCHEME_NAME:
                raise ValueError("name_conflict")
            dup = (await db.execute(
                select(ComposerRunScheme.id).where(
                    ComposerRunScheme.scenario_id == scenario_id,
                    ComposerRunScheme.name == name,
                    ComposerRunScheme.scheme_id != scheme_id,
                )
            )).scalar_one_or_none()
            if dup is not None:
                raise ValueError("name_conflict")
            row.name = name
        if payload is not None:
            row.payload = normalized(payload)
    if account_combo_id is not _UNSET:
        if (row.repair_status == "blocked"
                and account_combo_id is not None):
            # §20.3:普通保存不得解除/改绑 blocked —— 修复命令是仅有入口
            # (库层 ck_scheme_combo_repair 兜底;此处先行给人话错误)
            raise ValueError("scheme_repair_required")
        row.account_combo_id = account_combo_id
    if exec_config_id is not _UNSET:
        # Q04:固定 / 取消固定(可空性由路由层 require_exec_config_bindable
        # 先校验;修复状态机只管组合,固定与 blocked 互不相干)
        row.exec_config_id = exec_config_id
    row.revision += 1
    await db.flush()
    if actor is not None:
        scheme_write_audit.record(
            db, action="scheme.update", actor=actor,
            source=source, scheme_id=row.scheme_id,
            project_id=row.project_id, scenario_id=row.scenario_id,
            scheme_uid=row.scheme_uid, before=before,
            after=scheme_write_audit.binding_flags(row))
    await db.commit()
    return _to_wire(row)


#: 新编辑命令开放的字段(白名单;wire 名)。没给的不动。
EDITABLE_FIELDS = ("name", "dataSetSelection", "injectionEntryIds", "options")
#: 绑定三字段:新编辑命令不收 —— 改绑定走旧整稿 PUT / 修复命令(S11 起只在兼容区)
BINDING_FIELDS = ("execConfigId", "accountComboId", "serviceBindings")


class SchemeEditRefused(ValueError):
    """新编辑命令的 422:带了绑定字段 / 没开放的字段 / 默认方案不接受的内容。
    ``code`` 是回给调用方的错误码,``fields`` 点名字段;一律不落库。"""

    def __init__(self, code: str, fields: list[str]) -> None:
        self.code = code
        self.fields = fields
        super().__init__(f"{code}: {', '.join(fields)}")


def check_edit_fields(given: Iterable[str]) -> None:
    """新编辑命令的字段闸:绑定字段 → ``scheme_edit_binding_forbidden``(即使
    与现值相同也拒 —— 这条命令不承载绑定语义);白名单之外的别的字段 →
    ``scheme_edit_field_unknown``。"""
    given = list(given)
    binding = [k for k in BINDING_FIELDS if k in given]
    if binding:
        raise SchemeEditRefused("scheme_edit_binding_forbidden", binding)
    unknown = [k for k in given if k not in EDITABLE_FIELDS]
    if unknown:
        raise SchemeEditRefused("scheme_edit_field_unknown", unknown)


async def edit_scheme(
    db: AsyncSession, scenario_id: str, scheme_id: str, *,
    expected_revision: int, expected_scheme_uid: str,
    name: str | None = None,
    data_set_selection: list[dict] | None = None,
    injection_entry_ids: list[str] | None = None,
    options: dict | None = None,
    actor: scheme_write_audit.Actor | None = None,
) -> dict:
    """新编辑命令(改造计划 S10;台账 §3.194):只改给到的白名单字段,绑定三处
    (显式两列 + payload 的 ``serviceBindings``)**原值保留** —— 无损保存:三类
    绑定及混合形态的旧方案改名、改数据不再清绑定。实体 + 修订必带,行锁内
    校验(``SchemeRevisionConflict``);默认方案的数据限制不变 —— 想改名称 /
    数据行 / 断言注入就 ``SchemeEditRefused`` 点名,不悄悄丢。成功即修订 +1、
    同事务落审计行(来源 ``edit``)。字段闸在路由层先过(``check_edit_fields``)。"""
    row = await get_row(db, scenario_id, scheme_id)
    # 同 update_scheme:行锁内重读,再比实体与修订;锁内 revision 严格递增
    await db.refresh(row, with_for_update=True)
    check_scheme_version(row, expected_revision, expected_scheme_uid)
    before = scheme_write_audit.binding_flags(row)
    if row.is_default:
        restricted = [k for k, v in (
            ("name", name is not None),
            ("dataSetSelection", bool(data_set_selection)),
            ("injectionEntryIds", bool(injection_entry_ids))) if v]
        if restricted:
            raise SchemeEditRefused("scheme_edit_default_restricted", restricted)
    if name is not None and not row.is_default:
        if name == DEFAULT_SCHEME_NAME:
            raise ValueError("name_conflict")
        dup = (await db.execute(
            select(ComposerRunScheme.id).where(
                ComposerRunScheme.scenario_id == scenario_id,
                ComposerRunScheme.name == name,
                ComposerRunScheme.scheme_id != scheme_id,
            )
        )).scalar_one_or_none()
        if dup is not None:
            raise ValueError("name_conflict")
        row.name = name
    # 没给的部分沿用库里的值;serviceBindings 与两个显式列不在改动之列
    payload = dict(row.payload or {})
    if data_set_selection is not None:
        payload["dataSetSelection"] = data_set_selection
    if injection_entry_ids is not None:
        payload["injectionEntryIds"] = injection_entry_ids
    if options is not None:
        payload["options"] = options
    row.payload = normalized(payload)
    row.revision += 1
    await db.flush()
    if actor is not None:
        scheme_write_audit.record(
            db, action="scheme.update", actor=actor,
            source=scheme_write_audit.SOURCE_EDIT, scheme_id=row.scheme_id,
            project_id=row.project_id, scenario_id=row.scenario_id,
            scheme_uid=row.scheme_uid, before=before,
            after=scheme_write_audit.binding_flags(row))
    await db.commit()
    return _to_wire(row)


async def delete_scheme(
    db: AsyncSession, scenario_id: str, scheme_id: str,
    *, actor: scheme_write_audit.Actor | None = None,
) -> None:
    row = await get_row(db, scenario_id, scheme_id)
    if row.is_default:
        raise ValueError("default_protected")
    before = scheme_write_audit.binding_flags(row)
    # 删除后行上的属性取不到:身份四件先留下
    ident = (row.scheme_id, row.project_id, row.scenario_id, row.scheme_uid)
    await db.delete(row)
    await db.flush()
    if actor is not None:
        scheme_write_audit.record(
            db, action="scheme.delete", actor=actor,
            source=scheme_write_audit.SOURCE_DELETE, scheme_id=ident[0],
            project_id=ident[1], scenario_id=ident[2], scheme_uid=ident[3],
            before=before, after=None)
    await db.commit()


async def copy_schemes(
    db: AsyncSession, src_scenario_id: str, dst_scenario_id: str,
) -> dict[str, str]:
    """逐行复制(重新分配 scheme_id)。不 commit — 调用方
    (scenario_store.copy_scenario)把它并进自己的事务。

    dst 侧先整组清空再复制:copy_scenario 已先为 dst 物化默认方案,直接
    补插源侧 default 行会撞「每场景恰一默认」的部分唯一索引(及
    (scenario, name) 唯一索引);整组替换保证 dst ≡ src(含默认方案的
    payload 定制)。

    UPC M2(§5.1/§20.3):**绑定恒剥**(副本 = 新建,不携带组合引用;
    Q04 方案固定的执行配置同款恒剥 —— 副本不固定,运行时跟副本所属
    项目的默认行);**阻塞继承** —— 源 blocked 则副本 blocked(同原因),
    普通复制不得通过空绑定清除 blocked;源 ready(含空绑定)副本 ready。
    新 scheme_uid 由库默认生成(不可复用身份,删除重建是新身份)。

    返回 ``{源 scheme_id: 副本 scheme_id}``(1C:fork 按它确定性重挂
    模板建议方案;既有调用方忽略返回值,不受影响)。
    """
    await db.execute(sa_delete(ComposerRunScheme).where(
        ComposerRunScheme.scenario_id == dst_scenario_id
    ))
    dst_pid = await _scenario_project_id(db, dst_scenario_id)
    rows = (await db.execute(
        select(ComposerRunScheme)
        .where(ComposerRunScheme.scenario_id == src_scenario_id)
    )).scalars().all()
    mapping: dict[str, str] = {}
    for r in rows:
        new_id = await _next_scheme_id(db)
        mapping[r.scheme_id] = new_id
        db.add(ComposerRunScheme(
            scheme_id=new_id,
            scenario_id=dst_scenario_id, name=r.name,
            project_id=dst_pid,
            is_default=r.is_default,
            # 绑定恒剥;阻塞继承(ready 保持 ready)—— §20.3「发布、
            # 复制不得自动把 blocked 改为 ready」(复核 P1 终裁:继承
            # 修复死角由闸面承接 —— blocked 副本不可建任务/订阅,调度
            # 遇之暂停;回源修复后重发布)
            repair_status=r.repair_status,
            repair_reason=r.repair_reason,
            payload=dict(r.payload or {}),
        ))
    return mapping


async def scheme_counts(db: AsyncSession) -> dict[str, int]:
    rows = (await db.execute(
        select(ComposerRunScheme.scenario_id, func.count())
        .group_by(ComposerRunScheme.scenario_id)
    )).all()
    return {sid: n for sid, n in rows}
