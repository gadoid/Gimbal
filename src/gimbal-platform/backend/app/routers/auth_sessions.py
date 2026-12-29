"""Auth API(重构 2026-11-16 账户实体化 §1.4;Spec-2 §4.4 D 沿革)。

Endpoints:
- GET    /api/auths                     list owner's accounts
- POST   /api/auths                     create((pool,system,env,username) 唯一)
- GET    /api/auths/{id}                detail(include_secrets 携明文)
- PATCH  /api/auths/{id}                update(password/token_type/…;一处改密处处生效)
- DELETE /api/auths/{id}                delete(ref 条目被本人场景引用则 409)
- GET    /api/auths/{id}/references     引用反查(ref 条目 + 场景引用)
- POST   /api/auths/{id}/test           拨测 = 实例 login_url + 账户凭据

账户 = 登录信息实体:密码只存一份,身份条目按 ref 引用;登录口在
system_env_instances(实例缺席 → 拨测明确报,不回退)。username 明文
(进唯一键),password Fernet 密文。所有端点 owner-scoped —— 用户
永远看不到他人的账户,即使知道整型 id。
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi import Path as PathParam
from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz import AuthzContext, project_behaviors, subject_of
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..core.security import fernet_decrypt, fernet_encrypt
from ..models import AuthAccount, SystemEnvInstance
from ..schemas.auth_session import (
    AuthAccountCreateIn,
    AuthAccountOut,
    AuthAccountPatchIn,
    AuthAccountSecretsOut,
    AuthListOut,
    AuthReferencesOut,
    TestResult,
)
from ..services import auth_probe, auth_references, query_view_runner
from ..services.account_integrity import account_integrity_conflict
from ..services.account_pool_lock import lock_resolution_pools
from ._password_gate import require_maskable_password

router = APIRouter(prefix="/auths", tags=["auths"])


DbSession = Annotated[AsyncSession, Depends(get_db)]


def _safe_decrypt(encrypted: str) -> str:
    """Decrypt, degrading gracefully after a FERNET_KEY rotation.

    Rows encrypted under a previous (ephemeral) key become
    undecryptable; blowing up with ValueError → HTTP 500 on every
    GET would take the whole auth list down.  Masked placeholder
    instead — the row is still visible/editable so the user can
    re-enter the credential.
    """
    try:
        return fernet_decrypt(encrypted)
    except ValueError:
        return "<无法解密：密钥已轮换，请重新编辑保存>"


def _to_out(a: AuthAccount, *, login_url: str = "",
            identity_count: int = 0, scenario_count: int = 0,
            expose_account_fields: bool = True) -> AuthAccountOut:
    """username 明文(账户实体键);password 恒掩码。

    ``source`` 按行派生(owner XOR project CHECK 保证恰一)—— 项目池行
    自动带 ``source="project"`` 徽标(2c 双源检索);管理面 ``_member_view``
    掩码口径不受影响。

    ``account_fields`` 是自由 JSON,可能内联敏感的登录参数:调用方传
    ``expose_account_fields=False`` 时给空字典。项目池行只对有该项目
    ``credential.manage`` 的请求者给值(2026-12-15 评审 P1-02)—— 成员按名
    引用只需要 username,执行期注入走服务端物化、不经这里。个人池行是
    本人的,调用方不传这个参数。
    """
    return AuthAccountOut(
        id=a.id,
        username=a.username,
        source="project" if a.project_id is not None else "personal",
        system=a.system,
        env_id=a.env_id,
        token_type=a.token_type,
        expires_in=a.expires_in,
        is_default=a.is_default,
        account_fields=(a.account_fields or {}) if expose_account_fields else {},
        login_url=login_url,
        identity_ref_count=identity_count,
        scenario_ref_count=scenario_count,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


async def _login_urls_of(
    session: AsyncSession, accounts: list[AuthAccount],
) -> dict[int, str]:
    """账户行回显实例登录口((system, env) → login_url;缺席 = '')。
    按账户涉及的 system 收窄查询(此前无 WHERE 全表扫,list 分页
    每页都拉全部实例行)。"""
    pairs = {(a.system, a.env_id) for a in accounts}
    if not pairs:
        return {}
    rows = (await session.execute(
        select(SystemEnvInstance.system, SystemEnvInstance.env_id,
               SystemEnvInstance.login_url).where(
            SystemEnvInstance.system.in_({s for s, _ in pairs})))).all()
    by_pair = {(s, e): u for s, e, u in rows}
    return {a.id: by_pair.get((a.system, a.env_id), "") for a in accounts}


async def _get_owned(
    session: AsyncSession, auth_id: int, owner_id: int,
) -> AuthAccount:
    a = await session.get(AuthAccount, auth_id)
    if a is None or a.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"auth not found: {auth_id}"
        )
    return a


async def _revive(user_id: int) -> None:
    """G7/Y2:新建/更新账户 = 补齐信号 → auth_failed/缺失凭证暂停的
    集成实例恢复(失败不阻断)。"""
    try:
        from ..services import integration_runner as _ir
        await _ir.revive_paused_instances(user_id)
    except Exception as e:
        logger.warning("auth_sessions: 账户补齐信号恢复集成实例失败:{}", e)


def _drop_credential_cache(user_id: int, account: AuthAccount,
                           identities: list) -> None:
    """§7.5:重存 = 认证页「手动刷新」→ 清 runner 缓存会话与 401 拉黑
    (键 = 引用条目名 —— 查询视图的凭证解析按条目)。"""
    for ident in identities:
        query_view_runner.drop_credential(user_id, ident.alias_name)


# ── list ────────────────────────────────────────────────────────
@router.get("", response_model=AuthListOut)
async def list_auths(
    user: CurrentUser, session: DbSession,
    q: Annotated[str | None, Query(max_length=128)] = None,
    token_type: Annotated[str | None, Query(max_length=32)] = None,
    source: Annotated[Literal["personal", "project", "all"], Query()] = "personal",
    project_id: Annotated[int | None, Query(ge=1)] = None,
    env_id: Annotated[int | None, Query(ge=1)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuthListOut:
    """Page 信封 + 服务端过滤(§6.3):``q``(username/system 子串;
    username 账户化后为明文,可检索)、``token_type`` 精确。双计数 =
    ref 条目数 + 条目聚合场景数(auth_references.account_ref_counts)。

    ``q`` 第三命中面:**身份条目名** —— 缺凭证角标
    (FunctionCard)与导入对话框的修复深链发的是条目名,账户化后
    条目名 ≠ username/system,此前恒 0 命中、落「暂无账户」空态。
    命中口径 = 条目名所在系统的全部本人账户(哪条装载由条目 ref
    决定,列表按系统呈现即修复引导)。

    双源检索:``source`` 选池 —
    ``personal``(默认,存量行为不变)/ ``project``(须 ``project_id``)/
    ``all``(本人池 ∪ 该项目池,行带 ``source`` 徽标)。检索是独立
    口径,与执行链「单池互斥选一」(credential_source)无涉 —— 有序
    池回退不存在,合并去重也无从谈起(两池行本就是不同实体)。
    项目池行 **username 对成员可见**(按名引用必需;``_member_view``
    掩码只在 /projects/{id}/credentials 管理面保留);项目池行的
    ``accountFields`` 只给项目管理员(``credential.manage``),成员拿到空
    字典 —— 它可能内联敏感的登录参数,按名引用用不到(2026-12-15 评审
    P1-02)。门与项目凭证面同源:
    任意项目成员可读(表 C ``credential.read``)、非成员 404、公共项目 409
    ``public_project_no_credentials``;Admin+ 非成员不旁路。``env_id`` 精确
    过滤(执行标签同键域)。
    """
    pool_clause = AuthAccount.owner_id == user.id
    can_see_project_fields = True
    if source in ("project", "all"):
        if project_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "project_id_required",
                        "message": "source=project/all 时须提供 project_id"})
        # 惰性导入:project_credentials 模块顶层反向 import 本文件,
        # 顶层互引成环(与 _revive 的惰性同款纪律)
        from ..authz.gates import require_project
        from .project_credentials import _closed

        # 凭证是项目的,读面不因平台角色放宽;不可见统一 404
        proj = await require_project(
            session, user, project_id, "credential.read",
            closed=_closed(project_id))
        # 与项目凭证管理面同一个位(表 C credential.manage;与写端点的门
        # 同键):项目池行的 account_fields 只给有它的请求者
        who = subject_of(user)
        can_see_project_fields = project_behaviors(
            who, proj, await AuthzContext.load(session, who))["credential.manage"]
        if source == "project":
            pool_clause = AuthAccount.project_id == proj.id
        else:
            pool_clause = or_(AuthAccount.owner_id == user.id,
                              AuthAccount.project_id == proj.id)

    base = select(AuthAccount).where(pool_clause)
    if env_id is not None:
        base = base.where(AuthAccount.env_id == env_id)
    if q:
        from ..models.service_identity import ServiceIdentity

        ident_systems = select(ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.ilike(f"%{q}%")).scalar_subquery()
        base = base.where(or_(
            AuthAccount.username.ilike(f"%{q}%"),
            AuthAccount.system.ilike(f"%{q}%"),
            AuthAccount.system.in_(ident_systems),
        ))
    if token_type:
        base = base.where(AuthAccount.token_type == token_type)
    total = (await session.execute(
        select(func.count()).select_from(base.subquery())
    )).scalar_one()
    tt_counts = dict((await session.execute(
        select(AuthAccount.token_type, func.count())
        .where(pool_clause)
        .group_by(AuthAccount.token_type)
    )).all())
    rows = (
        (
            await session.execute(
                # 个人池行排前(同系统内);project_id NULL=个人池
                # 唯一 id 兜底(2026-12-26 第三轮评审 P2-03):同系统同用户名、
                # 只差环境标签的账户前三个排序键全相等 —— 分页边界上同一行
                # 可能出现在两页、另一行两页都没有
                base.order_by(AuthAccount.system.asc(),
                              AuthAccount.project_id.is_(None).desc(),
                              AuthAccount.username.asc(),
                              AuthAccount.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    counts = await auth_references.account_ref_counts(session, list(rows))
    urls = await _login_urls_of(session, list(rows))
    items = [
        _to_out(a, login_url=urls.get(a.id, ""),
                identity_count=counts.get(a.id, {}).get("identity_count", 0),
                scenario_count=counts.get(a.id, {}).get("scenario_count", 0),
                # 个人池行是本人的,恒给;项目池行看管理位
                expose_account_fields=a.project_id is None or can_see_project_fields)
        for a in rows
    ]
    return AuthListOut(
        items=items, total=total, page=page, page_size=page_size,
        token_type_counts=tt_counts,
    )


# ── create ──────────────────────────────────────────────────────
@router.post("", response_model=AuthAccountOut, status_code=status.HTTP_201_CREATED)
async def create_auth(
    payload: AuthAccountCreateIn,
    user: CurrentUser,
    session: DbSession,
) -> AuthAccountOut:
    from ..models.environment import Environment
    # 个人池对齐项目池 —— 密码 ≥6 位才受
    # 按值掩码保护(单源 _password_gate)
    require_maskable_password(payload.password)
    if await session.get(Environment, payload.env_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "environment_not_found",
                    "message": f"environment not found: {payload.env_id}"})
    # 账户实体键四元组唯一(DB NULLS NOT DISTINCT 兜并发)
    # 0073:凭证行 INSERT 统一经 credential_store(版本恒从 0 起)
    from ..services import credential_store
    # 未显式置默认时:该 system 首个账户即默认(§8.3 按 system;部分唯一索引钉死)
    is_default = payload.is_default or (await session.execute(
        select(AuthAccount.id).where(
            AuthAccount.owner_id == user.id,
            AuthAccount.system == payload.system,
            AuthAccount.is_default.is_(True)))).scalar_one_or_none() is None
    # 取用面的共享锁:与批量换绑的重演互斥到提交(services/account_pool_lock)
    await lock_resolution_pools(
        session, ((user.id, None), payload.system), shared=True)
    # 受影响条目的清单在取到锁**之后**查(2026-12-26 第五轮评审 P3-01):排在
    # 换绑后面等锁的时候,换绑可能把一批条目改指到这个用户名 —— 等锁之前
    # 查的清单到提交时已经过期,那些条目的缓存就漏清了
    # 新建账户也是取用面的变化(2026-12-26 第四轮评审 P1-02):指定用户名引用这个
    # 用户名的条目 —— 标签下原本没有同名账户的,现在换成它;同名账户多了一个的,
    # 取用可能变歧义 —— 以及(新账户即默认时)跟随默认的条目。它们在请求人名下
    # 缓存的登录态 / 401 名单 / 行集作废、凭证版本推进,提交前后各一次(时机
    # 口径同修改 / 设默认)。此前创建这一路什么都不清
    idents = await auth_references.identities_resolving_to(
        session, system=payload.system, username=payload.username,
        is_default=bool(is_default))
    a = credential_store.new_account(
        owner_id=user.id,
        system=payload.system,
        env_id=payload.env_id,
        username=payload.username,
        password_enc=fernet_encrypt(payload.password),
        token_type=payload.token_type,
        expires_in=payload.expires_in,
        account_fields=payload.account_fields,
        is_default=is_default,
    )
    session.add(a)
    try:
        _drop_credential_cache(user.id, a, idents)   # 提交前先清一次
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        # 按约束名分派(blanket 把默认位冲突误报
        # 成撞名)
        _code, _msg = account_integrity_conflict(e)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_msg or (
                f"account '{payload.username}' already exists for "
                f"system '{payload.system}' in this environment"),
        ) from e
    _drop_credential_cache(user.id, a, idents)
    await session.refresh(a)
    await _revive(user.id)
    return _to_out(a)


@router.post("/{auth_id}/default", response_model=AuthAccountOut)
async def set_default_account(
    auth_id: Annotated[int, PathParam(ge=1)],
    user: CurrentUser,
    session: DbSession,
) -> AuthAccountOut:
    """置为该 system 的默认账户(§8.3:ref_mode=default 条目的取用行,
    system 唯一);同 system 旧默认原子清除。"""
    a = await _get_owned(session, auth_id, user.id)
    # 0073:设默认经 credential_store(is_default 不推进版本)
    # 跟随默认的条目名在改动之前查:查询会触发 autoflush,别让待提交的
    # UPDATE 提前落地
    followers = await auth_references.default_followers(session, a.system)
    from ..services import credential_store
    await credential_store.set_default(session, a)
    # 默认账户一换,该系统里跟随默认的条目取用行就换了人:请求人名下这些
    # 条目缓存的登录态 / 401 名单 / 行集同步作废、凭证版本推进,提交前后各
    # 同步一次(时机口径同批量换绑)。此前设默认什么都不清 —— 强制刷新的
    # 查询照旧用旧默认账户的登录态(2026-12-26 第三轮评审 P1-03)
    def flush_followers() -> None:
        for alias in followers:
            query_view_runner.drop_credential_key(user.id, alias, None)

    flush_followers()
    await session.commit()
    flush_followers()
    await session.refresh(a)
    return _to_out(a)


# ── detail ─────────────────────────────────────────────────────
@router.get("/{auth_id}", response_model=AuthAccountSecretsOut | AuthAccountOut)
async def get_auth(
    auth_id: Annotated[int, PathParam(ge=1)],
    user: CurrentUser,
    session: DbSession,
    include_secrets: bool = False,
) -> AuthAccountOut | AuthAccountSecretsOut:
    a = await _get_owned(session, auth_id, user.id)
    urls = await _login_urls_of(session, [a])
    base = _to_out(a, login_url=urls.get(a.id, ""))
    if not include_secrets:
        return base
    # 明文回显护栏:明文回显是拍板保留的内网测试策略,
    # 但每次明文读取必须落审计行(best-effort,失败不阻塞读取)。
    from ..services import audit as audit_svc
    await audit_svc.record(
        session,
        actor_id=user.id, actor_name=user.display_name or user.username,
        action="auth.secret.read",
        resource_type="auth_account", resource_id=str(a.id),
        resource_name=a.username,
    )
    # 严解密:密钥轮换后的旧密文不可恢复。快照拷贝会把返回值当真值写进
    # 场景导出产物,不能像列表 _safe_decrypt 那样降级为占位符 — 显式 422。
    try:
        password = fernet_decrypt(a.password_enc)
    except ValueError as e:
        logger.warning("auth.get include_secrets: fernet decrypt failed: {}", e)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="加密凭据已损坏或密钥已轮换，请先在认证管理重新编辑保存",
        )
    return AuthAccountSecretsOut(
        **base.model_dump(by_alias=True, exclude={"password_masked"}),
        password=password)


# ── patch ──────────────────────────────────────────────────────
@router.patch("/{auth_id}", response_model=AuthAccountOut)
async def patch_auth(
    auth_id: Annotated[int, PathParam(ge=1)],
    payload: AuthAccountPatchIn,
    user: CurrentUser,
    session: DbSession,
) -> AuthAccountOut:
    a = await _get_owned(session, auth_id, user.id)
    # TOK-08a:改密同款闸(None = 不改密,闸内放行)
    require_maskable_password(payload.password)
    old = (a.system, a.env_id, a.is_default)
    # 校验与查询一律先于改动(2026-12-26 第四轮评审 P2-06):改动之后发出的任何
    # 查询都会触发 autoflush,待提交的 UPDATE 提前在 try 之外落地 —— 同时提交
    # system 与 envId 时,环境存在性查询就让「迁到已有默认的系统」这一笔撞默认位
    # 唯一约束成了 500(本该由提交处的 try 映射成 409)
    if "env_id" in payload.model_fields_set and payload.env_id is not None:
        from ..models.environment import Environment
        if await session.get(Environment, payload.env_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "environment_not_found",
                        "message": f"environment not found: "
                                   f"{payload.env_id}"})
    new_system = payload.system if "system" in payload.model_fields_set else a.system
    new_default = bool(a.is_default) or bool(payload.is_default)
    # 取用面的共享锁:改所属系统就是换一个取用面,新旧各一面;与批量换绑的
    # 重演互斥到提交(services/account_pool_lock)
    await lock_resolution_pools(
        session, ((user.id, None), old[0]), ((user.id, None), new_system),
        shared=True)
    # 取用这个账户的条目按改后的坐标算;改了系统 / 默认位的,旧坐标名下的也
    # 算上 —— 旧系统里指定用户名引用它的、它当默认时跟随默认的条目,取用行
    # 同样换了人(与设默认同类,2026-12-26 第三轮评审 P1-03)。清单在取到锁
    # **之后**查(2026-12-26 第五轮评审 P3-01):等锁期间换绑可能改了一批条目
    # 的指向,等锁之前查的清单到提交时已经过期
    idents = await auth_references.identities_resolving_to(
        session, system=new_system, username=a.username, is_default=new_default)
    if new_system != old[0] or new_default != bool(old[2]):
        idents += await auth_references.identities_resolving_to(
            session, system=old[0], username=a.username,
            is_default=bool(old[2]))
    # —— 以下才是改动;从这里到提交之间不发任何语句(每一条都会触发 autoflush,
    # 把改到一半的行提前写出去)。设默认的清位是一条 UPDATE:放在改动之前、按
    # **改后**的系统清(2026-12-26 第五轮评审 P2-02)
    if payload.is_default:
        from ..services import credential_store
        await credential_store.set_default(session, a, system=new_system)
    if "system" in payload.model_fields_set:
        a.system = payload.system
    if "env_id" in payload.model_fields_set:
        a.env_id = payload.env_id  # type: ignore[assignment]
    if payload.account_fields is not None:
        a.account_fields = payload.account_fields
    if payload.password is not None:
        # 一处改密处处生效(决策 5):ref 该账户的全部条目下次执行生效
        a.password_enc = fernet_encrypt(payload.password)
    if payload.token_type is not None:
        a.token_type = payload.token_type
    if payload.expires_in is not None:
        a.expires_in = payload.expires_in
    # 0073:内容列实变更 → 同一 UPDATE 递增 credential_version(更新面
    # 统一经 credential_store,3B 的按版本装载/复验才成立)
    from ..services import credential_store
    credential_store.stage_update(a)
    # 提交前后各清一次,都先于行 refresh(时机见 set_default_account)
    _drop_credential_cache(user.id, a, idents)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        # 按约束名分派(改默认位撞 uq_account_
        # default 不是撞名,别误报成「同名账户」)
        _code, _msg = account_integrity_conflict(e)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_msg or "更新冲突:同系统同环境已存在同名账户",
        ) from e
    _drop_credential_cache(user.id, a, idents)
    await session.refresh(a)
    await _revive(user.id)
    return _to_out(a)


# ── references / delete ────────────────────────────────────────
@router.get("/{auth_id}/references", response_model=AuthReferencesOut)
async def get_references(
    auth_id: Annotated[int, PathParam(ge=1)],
    user: CurrentUser,
    session: DbSession,
) -> AuthReferencesOut:
    """反查面板:谁在用这个账户(ref 条目清单 + 条目名聚合的场景引用)。
    读时实时扫(单一事实源,不建反向索引);场景名按 can_read_scenario
    过滤,剩余 = hidden_count。"""
    a = await _get_owned(session, auth_id, user.id)
    return AuthReferencesOut.model_validate(
        await auth_references.references(session, user=user, account=a))


@router.delete("/{auth_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_auth(
    auth_id: Annotated[int, PathParam(ge=1)],
    user: CurrentUser,
    session: DbSession,
) -> None:
    a = await _get_owned(session, auth_id, user.id)
    # 删除拦截(窄口径):ref 该账户的条目被本人场景模板引用 — 下次运行
    # 会真失效;快照与他人场景不阻断(名字引用,别人解析各自的账户)。
    blocking = await auth_references.blocking_refs(session, user=user, account=a)
    if blocking:
        idents = await auth_references.identities_for_account(session, a)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": (
                    f"账户 {a.username!r} 被身份条目 "
                    f"({'、'.join(i.alias_name for i in idents) or '—'}) "
                    f"引用,而条目又被 {len(blocking)} 个本人场景取到"
                    "(模板 / 方案绑定 / 执行配置 / 服务键),删除会让这些场景"
                    "下次运行取不到账户;"
                    "请先在场景中移除引用后再删除"
                ),
                "ownScenarioIds": blocking,
            },
        )
    # 取用面的共享锁:删掉的是一个候选,与批量换绑的重演互斥到提交;受影响条目的
    # 清单在取到锁之后查(等锁期间换绑可能改了条目的指向,2026-12-26 第五轮
    # 评审 P3-01)
    await lock_resolution_pools(session, ((user.id, None), a.system), shared=True)
    idents = await auth_references.identities_for_account(session, a)
    await session.delete(a)
    await session.commit()
    _drop_credential_cache(user.id, a, idents)


# ── test ───────────────────────────────────────────────────────
@router.post("/{auth_id}/test", response_model=TestResult)
async def test_auth(
    auth_id: Annotated[int, PathParam(ge=1)],
    user: CurrentUser,
    session: DbSession,
) -> TestResult:
    """拨测 = 实例登录口(system_env_instances.login_url)+ 账户凭据
    (重构 §4.3:登录口缺席 = 配置缺失,明确报,不回退业务地址)。"""
    a = await _get_owned(session, auth_id, user.id)
    login_url = (await session.execute(
        select(SystemEnvInstance.login_url).where(
            SystemEnvInstance.system == a.system,
            SystemEnvInstance.env_id == a.env_id))).scalar()
    if not login_url:
        return TestResult(
            ok=False, message="实例未配置登录口 —— 请在服务注册页"
            f"「{a.system} × 环境#{a.env_id}」的实例配置中维护登录地址"
            "后再拨测")
    try:
        password = fernet_decrypt(a.password_enc)
    except ValueError as e:
        logger.warning("auth.test: fernet decrypt failed: {}", e)
        return TestResult(ok=False, message="加密凭据已损坏，请重新录入")

    ok, status_code, message = await auth_probe.probe(
        login_url, a.username, password)
    # 拨测是明文出口(授权体系切片 2e):每次留痕,记坐标与结果,不记口令
    from ..services import audit as audit_svc
    await audit_svc.record_credential_probe(
        session, actor=user, account=a, ok=ok, status_code=status_code,
        pool="personal")
    return TestResult(ok=ok, status_code=status_code, message=message)
