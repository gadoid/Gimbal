"""项目凭证 API(authz M2a S8;重构 2026-11-16 项目账户池对称化 §1.4)。

项目凭证 = 归属项目的登录账户(``auth_accounts.project_id``;owner_id
NULL)。修订总原则 1:唯一的共享账户;只有项目管理员能录入 / 修改,
成员只能选用。可见性三口径:**本管理面列表**掩码(``_member_view``:
成员视图 ``username=''``、``account_fields={}``,密码恒掩码;引用计数
``identityRefCount`` / ``scenarioRefCount`` 照给,口径同个人池列表 ——
条目按 system + ref 匹配、不看池,是「可能取到」的超集);**检索面**
(``GET /auth?source=project``)username 对成员明文 —— 按名引用必需,掩码
在此面不适用;**账号扩展字段**(``account_fields``,自由 JSON,可能内联
敏感的登录参数)在两个读面上都只给项目管理员(``credential.manage``),
成员拿到空字典 —— 执行期注入走服务端物化,不经读面(2026-12-15 评审
P1-02)。

Endpoints(前缀 ``/projects/{project_id}/credentials``):

- GET                 列表 —— 任意成员(表 C ``credential.read``;非成员
                      404,Admin+ 不旁路)
- POST                新建 —— 项目管理员(表 C ``credential.manage``);(system,
                      env, username) 唯一;密码 ≥6 位(r6 掩码阈值)
- PATCH  /{cid}       修改 —— 同上;一处改密处处生效(条目 ref 共享)
- POST   /{cid}/default  同 system 原子换默认(0059 起默认按
  (池, system) 唯一,清旧默认不看 env)—— 同上
- DELETE /{cid}       删除 —— 同上(依赖它的项目源实例下次执行暂停)
- POST   /{cid}/test  拨测 —— 实例 login_url + 账户凭据(§4.3)
- GET    /{cid}/references  被引用反查 —— 任意成员(``credential.read``):ref 到
                      该账户的身份条目 + 经条目取到凭据的场景(与个人池
                      ``GET /auths/{id}/references`` 同一实现,2026-12-23
                      维护动线收尾)

**行能力位**(授权体系切片 2b):列表与新建 / 改 / 设默认的回包每行带
``capabilities{edit, delete, setDefault, probe}``(登记在 ``authz/row_rules`` 的
``project_credential``),与上面四个管理端点的门同一次登记 —— 位为真端点必
放行,为假必拒。成员视图(username 掩码)的位全假。

门走统一门 ``authz.gates.require_project``(授权体系实现方案 §4.3):可见性
404 → 容器不适用 → 表 C 权限(拒绝 403 ``behavior_forbidden``)→ 生命周期
(归档起冻结管理写,409 ``project_not_active``)。

公共项目:409 ``public_project_no_credentials``。明文唯一出口 = 拨测。
登录地址(url)已上提实例(system_env_instances.login_url)—— 账户
表单不再收,「改址须重录密码」防护随口径迁移至实例面(服务注册页
由 ops.write 治理)。写面审计 ``project.credential.write``;写后复活
该项目凭证源暂停的集成实例。
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi import Path as PathParam
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz import AuthzContext, project_behaviors, subject_of
from ..authz.gates import require_project, require_project_write
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..core.security import fernet_decrypt, fernet_encrypt
from ..models import AuthAccount, Project, SystemEnvInstance
from ..models.environment import Environment
from ..schemas.auth_session import (
    AuthAccountCreateIn,
    AuthAccountOut,
    AuthAccountPatchIn,
    AuthReferencesOut,
    TestResult,
)
from ..services import auth_probe, auth_references
from ..services.account_integrity import account_integrity_conflict
from ..services.account_pool_lock import lock_resolution_pools

# r6 小项闸已上提单源(TOK-08a:个人池对齐同款),本地名保留免改调用点
from ._password_gate import require_maskable_password as _require_maskable_password
from .auth_sessions import _login_urls_of, _to_out
from .projects import _audit

router = APIRouter(prefix="/projects/{project_id}/credentials",
                   tags=["project-credentials"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


class ProjectCredentialCapabilities(BaseModel):
    """项目凭证的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
    ``project_credential``):与改 / 删 / 设默认 / 拨测四个端点的门同一次登记
    (都是 ``credential.manage``:项目管理员;归档起冻结)。"""

    edit: bool
    delete: bool
    setDefault: bool
    probe: bool


class ProjectCredentialOut(AuthAccountOut):
    """项目池账户的回包:比个人池的 ``AuthAccountOut`` 多一个行能力位。
    个人池没有项目上界,不带这个键(另一份模型,不动)。"""

    capabilities: ProjectCredentialCapabilities


class ProjectCredentialListOut(BaseModel):
    items: list[ProjectCredentialOut] = Field(default_factory=list)


async def _out(db: AsyncSession, user, a: AuthAccount, *,
               login_url: str = "", capabilities: dict[str, bool] | None = None,
               identity_count: int = 0, scenario_count: int = 0,
               ) -> ProjectCredentialOut:
    """单行的回包视图。列表给批量求好的位(``capabilities``)与引用计数;没给
    就现算位(新建 / 改 / 设默认的写回包,计数不填、恒 0)。"""
    if capabilities is None:
        from ..services import row_caps

        capabilities = (await row_caps.for_row(
            db, user, "project_credential", a)).capabilities
    return ProjectCredentialOut(
        **_to_out(a, login_url=login_url,
                  identity_count=identity_count,
                  scenario_count=scenario_count).model_dump(),
        capabilities=ProjectCredentialCapabilities(**capabilities))


def _not_found(project_id: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found",
                "message": f"project not found: {project_id}"})


def _closed(project_id: int) -> dict[str, HTTPException]:
    """这个端点族只在普通项目上有意义:公共项目没有项目凭证;私有空间
    不落成员行,属主与其他人一样是 404(旧契约如此)。都与主体无关,由
    统一门排在权限之前回答。"""
    return {
        Project.KIND_PUBLIC: HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "public_project_no_credentials",
                    "message": "公共项目没有项目凭证(公共内容由订阅者用"
                               "自己的凭证执行)"}),
        Project.KIND_PRIVATE: _not_found(project_id),
    }


async def _manage_gate(db: AsyncSession, user, project_id: int) -> Project:
    """管理位门(读;拨测用。表 C ``credential.manage``:项目管理员;Admin+ 不
    旁路)。非成员 404;成员非管理员 403 ``behavior_forbidden``;顺序是先权限
    后状态(评审五轮 P2-1:不可见的项目恒 404,归档态不当成存在性探针)。
    写端点走 :func:`_manage_gate_write` —— 读 / 写各走各的函数:写点锁内
    重验的静态守卫按路径看每个写端点的出口,拨测不该被带上锁。"""
    return await require_project(db, user, project_id, "credential.manage",
                                 closed=_closed(project_id))


async def _manage_gate_write(db: AsyncSession, user, project_id: int) -> Project:
    """管理面门(写;写点锁内重验。表 C ``credential.manage``:项目管理员;归档
    起冻结凭证管理写 —— 评审四轮 P1-2,凭证是执行配置)。与读面同一道门,过门
    之后立刻锁内重验。"""
    return await require_project_write(db, user, project_id, "credential.manage",
                                       closed=_closed(project_id))


# r6 小项闸已上提单源(_password_gate;本地名经由顶部 import 保留)


async def _get_cred(db: AsyncSession, project_id: int, cid: int) -> AuthAccount:
    a = await db.get(AuthAccount, cid)
    if a is None or a.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"credential not found: {cid}"})
    return a


async def _current_default_id(db: AsyncSession, a: AuthAccount) -> int | None:
    """同池同 system 现任默认凭证的 id —— 设默认时被摘掉的那一个;没有,
    或要设的就是它自己 → None(口径同 credential_store.set_default 的清位条件)。"""
    return (await db.execute(select(AuthAccount.id).where(
        AuthAccount.project_id == a.project_id,
        AuthAccount.system == a.system,
        AuthAccount.is_default.is_(True),
        AuthAccount.id != a.id))).scalar_one_or_none()


# 审计前值(授权体系切片 2e)记改之前值的列:口令与 account_fields 不在其中
# —— 口令永不落审计,account_fields 是自由 JSON,可能内联敏感值,只记「改没改」
_BEFORE_COLUMNS = ("system", "env_id", "token_type", "expires_in")


async def _after_write(db: AsyncSession, user, proj: Project, op: str,
                       a, *, extra: dict | None = None) -> None:
    """审计 + 查询面缓存失效 + 复活钩子(best-effort,均不阻断写面)。
    ``extra`` 是调用方补的审计前值(改之前的列值、原默认凭证)。"""
    # 查询面项目池键 (请求人, alias, pool) 随凭证写面整体作废
    # (创建/改密/默认位/删除同清 —— 与 auth_sessions 个人钩子同闭环;
    # S2 起属主维度 = 发起查询的请求人,凭证写面拿不到,按池维度整清)
    from ..services import query_view_runner as _qvr
    _qvr.drop_project_pool(proj.id)
    await _audit(db, user, "project.credential.write", proj, {
        "op": op, "credentialId": a.id,
        "system": a.system, "username": a.username, **(extra or {})})
    if op == "delete":
        return
    try:
        from ..services import integration_runner as _ir
        await _ir.revive_paused_instances(project_id=proj.id)
    except Exception:
        logger.opt(exception=True).warning(
            "project credentials: revive hook failed")


async def _commit_flushing_pool(db: AsyncSession, proj: Project) -> None:
    """提交,并在**提交前、提交后各同步清一次**项目池的查询面缓存(登录态 /
    401 名单 / 行集,连带凭证版本)—— 两次都先于本协程之后的任何 await(行
    refresh、审计)。

    此前是 提交 → refresh → _after_write 才清:refresh 等待期间发起的查询,
    库里默认账户已经是新的那一行,用的还是旧账户的登录态(2026-12-26 第四轮
    评审 P2-01)。两拍的缘由同 services.service_aliases._commit_with_cache_flush:
    提交前那一拍堵「库上已提交、协程还没恢复」之间发起的查询,提交后那一拍
    作废两拍之间装载到的旧值、连同它在途的。"""
    from ..services import query_view_runner as _qvr

    _qvr.drop_project_pool(proj.id)
    await db.commit()
    _qvr.drop_project_pool(proj.id)


def _member_view(out: ProjectCredentialOut) -> ProjectCredentialOut:
    """成员视图:不给账号(用户名)与账号扩展字段;密码本就恒掩码。

    account_fields 可能内联敏感的登录参数(见上方审计注释),成员按名引用
    只需要 username —— 与检索面 ``GET /auths?source=project`` 同一口径
    (2026-12-15 评审 P1-02)。"""
    return out.model_copy(update={"username": "", "account_fields": {}})


# ── list ────────────────────────────────────────────────────────
@router.get("", response_model=ProjectCredentialListOut)
async def list_project_credentials(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectCredentialListOut:
    # r5-2.2:Admin+ 非成员同 404 —— 凭证是项目的,读面不因平台角色放宽
    proj = await require_project(db, user, project_id, "credential.read",
                                 closed=_closed(project_id))
    # 管理位与写端点的门同口径(表 C ``credential.manage``:项目管理员,
    # 归档起冻结 —— 评审四轮 P1-2),这里只用来决定账号名脱不脱敏。写面的
    # 显隐由前端读 context 的同一个投影(切片 1g:不再下发 canManage)
    who = subject_of(user)
    can_manage = project_behaviors(
        who, proj, await AuthzContext.load(db, who))["credential.manage"]
    rows = (await db.execute(select(AuthAccount).where(
        AuthAccount.project_id == proj.id).order_by(
        AuthAccount.system, AuthAccount.id))).scalars().all()
    urls = await _login_urls_of(db, list(rows))
    # 行能力位(授权体系切片 2b):批量求值;成员视图的位全假(管理写只属于
    # 项目管理员),与成员照着调端点必 403 一致
    from ..services import row_caps

    caps = await row_caps.attach(db, user, rows, "project_credential")
    # 引用计数(与个人池列表同一次扫、同一口径:auth_references.account_ref_counts)
    counts = await auth_references.account_ref_counts(db, list(rows))
    items = [await _out(db, user, a, login_url=urls.get(a.id, ""),
               capabilities=caps[a.id].capabilities,
               identity_count=counts.get(a.id, {}).get("identity_count", 0),
               scenario_count=counts.get(a.id, {}).get("scenario_count", 0))
        for a in rows]
    if not can_manage:
        items = [_member_view(o) for o in items]
    return ProjectCredentialListOut(items=items)


# ── create ──────────────────────────────────────────────────────
@router.post("", response_model=ProjectCredentialOut,
             status_code=status.HTTP_201_CREATED)
async def create_project_credential(
    payload: AuthAccountCreateIn, user: CurrentUser, db: DbSession,
    project_id: int,
) -> ProjectCredentialOut:
    proj = await _manage_gate_write(db, user, project_id)
    _require_maskable_password(payload.password)
    if await db.get(Environment, payload.env_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "environment_not_found",
                    "message": f"environment not found: {payload.env_id}"})
    # 0073:凭证行 INSERT 统一经 credential_store(版本恒从 0 起)
    from ..services import credential_store
    a = credential_store.new_account(
        owner_id=None, project_id=proj.id,
        system=payload.system, env_id=payload.env_id,
        username=payload.username,
        password_enc=fernet_encrypt(payload.password),
        token_type=payload.token_type, expires_in=payload.expires_in,
        account_fields=payload.account_fields,
        # 未显式置默认时:该 system 首个账户即默认(§8.3 按 system)
        is_default=payload.is_default or (await db.execute(
            select(AuthAccount.id).where(
                AuthAccount.project_id == proj.id,
                AuthAccount.system == payload.system,
                AuthAccount.is_default.is_(True)))).scalar_one_or_none() is None,
    )
    # 取用面的共享锁:与批量换绑的重演互斥到提交(services/account_pool_lock)
    await lock_resolution_pools(db, ((None, proj.id), payload.system), shared=True)
    db.add(a)
    try:
        await _commit_flushing_pool(db, proj)
    except IntegrityError as e:
        await db.rollback()
        # 按约束名分派(blanket 把默认位冲突误报
        # 成撞名)
        _code, _msg = account_integrity_conflict(e)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": _code,
                    "message": _msg or (
                        f"account '{payload.username}' already exists "
                        f"for system '{payload.system}' in this "
                        "environment")}) from e
    await db.refresh(a)
    await _after_write(db, user, proj, "create", a)
    return await _out(db, user, a)


async def _set_default(
    db: AsyncSession, a: AuthAccount, *, system: str | None = None,
) -> None:
    # 0073:设默认经 credential_store(个人池/项目池共用车辙;is_default
    # 不推进版本)
    from ..services import credential_store
    # system = 清位的系统(改所属系统的写面传改后的,并在改动账户行之前调 ——
    # 见 credential_store.set_default;2026-12-26 第五轮评审 P2-02)
    await credential_store.set_default(db, a, system=system)


@router.post("/{cid}/default", response_model=ProjectCredentialOut)
async def set_default_project_credential(
    user: CurrentUser, db: DbSession, project_id: int,
    cid: Annotated[int, PathParam(ge=1)],
) -> ProjectCredentialOut:
    proj = await _manage_gate_write(db, user, project_id)
    a = await _get_cred(db, proj.id, cid)
    default_from = await _current_default_id(db, a)   # 审计前值:原默认凭证
    await _set_default(db, a)
    await _commit_flushing_pool(db, proj)
    await db.refresh(a)
    await _after_write(db, user, proj, "default", a,
                       extra={"default_from": default_from})
    return await _out(db, user, a)


# ── patch ──────────────────────────────────────────────────────
@router.patch("/{cid}", response_model=ProjectCredentialOut)
async def patch_project_credential(
    payload: AuthAccountPatchIn, user: CurrentUser, db: DbSession,
    project_id: int, cid: Annotated[int, PathParam(ge=1)],
) -> ProjectCredentialOut:
    proj = await _manage_gate_write(db, user, project_id)
    a = await _get_cred(db, proj.id, cid)
    _require_maskable_password(payload.password)
    # 审计前值(授权体系切片 2e):请求碰到的列各记改之前(``before``)与改之后
    # (``after``)的值;``changed`` 是碰到的全部字段 —— 口令与 account_fields
    # 在里面,值不在
    touched = sorted(payload.model_fields_set)
    columns = [col for col in _BEFORE_COLUMNS if col in payload.model_fields_set]
    before = {col: getattr(a, col) for col in columns}
    # 校验与查询一律先于改动(2026-12-26 第四轮评审 P2-06,个人池 PATCH 同款):
    # 改动之后发出的查询会触发 autoflush,待提交的 UPDATE 提前在 try 之外落地
    if "env_id" in payload.model_fields_set and payload.env_id is not None \
            and await db.get(Environment, payload.env_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "environment_not_found",
                    "message": f"environment not found: {payload.env_id}"})
    default_from = (await _current_default_id(db, a)
                    if payload.is_default else None)
    # 取用面的共享锁:改所属系统就是换一个取用面,新旧各一面;与批量换绑的
    # 重演互斥到提交(services/account_pool_lock)
    new_system = (payload.system if "system" in payload.model_fields_set
                  else a.system)
    await lock_resolution_pools(db, ((None, proj.id), a.system),
                                ((None, proj.id), new_system), shared=True)
    # —— 以下才是改动;从这里到提交之间不发任何语句(每一条都会触发 autoflush,
    # 把改到一半的行提前写出去)。设默认的清位是一条 UPDATE:放在改动之前、按
    # **改后**的系统清(2026-12-26 第五轮评审 P2-02)
    if payload.is_default:
        await _set_default(db, a, system=new_system)
    if "system" in payload.model_fields_set:
        a.system = payload.system
    if "env_id" in payload.model_fields_set:
        a.env_id = payload.env_id  # type: ignore[assignment]
    if payload.account_fields is not None:
        a.account_fields = payload.account_fields
    if payload.password is not None:
        a.password_enc = fernet_encrypt(payload.password)
    if payload.token_type is not None:
        a.token_type = payload.token_type
    if payload.expires_in is not None:
        a.expires_in = payload.expires_in
    # 0073:内容列实变更 → 同一 UPDATE 递增 credential_store 版本
    from ..services import credential_store
    credential_store.stage_update(a)
    try:
        await _commit_flushing_pool(db, proj)
    except IntegrityError as e:
        await db.rollback()
        # 按约束名分派(改默认位撞 uq_account_
        # default 不是泛化「更新冲突」)
        _code, _msg = account_integrity_conflict(e)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": _code if _msg else "update_conflict",
                    "message": _msg or "更新冲突"}) from e
    await db.refresh(a)
    extra: dict = {"changed": touched, "before": before,
                   "after": {col: getattr(a, col) for col in columns}}
    if payload.is_default:
        extra["default_from"] = default_from
    await _after_write(db, user, proj, "update", a, extra=extra)
    return await _out(db, user, a)


# ── delete ─────────────────────────────────────────────────────
@router.delete("/{cid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_credential(
    user: CurrentUser, db: DbSession, project_id: int,
    cid: Annotated[int, PathParam(ge=1)],
) -> None:
    proj = await _manage_gate_write(db, user, project_id)
    a = await _get_cred(db, proj.id, cid)
    snapshot = SimpleNamespace(
        id=a.id, system=a.system, username=a.username)
    # 取用面的共享锁:删掉的是一个候选,与批量换绑的重演互斥到提交
    await lock_resolution_pools(db, ((None, proj.id), a.system), shared=True)
    await db.delete(a)
    await _commit_flushing_pool(db, proj)
    await _after_write(db, user, proj, "delete", snapshot)


# ── references ─────────────────────────────────────────────────
@router.get("/{cid}/references", response_model=AuthReferencesOut)
async def get_project_credential_references(
    user: CurrentUser, db: DbSession, project_id: int,
    cid: Annotated[int, PathParam(ge=1)],
) -> AuthReferencesOut:
    """被引用反查(页面稿 P02「查看引用」):谁在装载这个项目账户 —— ref 到
    它的身份条目 + 经条目取到凭据的场景。与个人池 ``GET /auths/{id}/references``
    同一实现(``auth_references.references`` 与池无关:条目按 system + ref 匹配,
    是「可能取到」的超集;模板引用才是真依赖,快照只展示);场景名按查看权限
    过滤,不可见的只计数。任意成员可读(表 C ``credential.read``),非成员 404。"""
    proj = await require_project(db, user, project_id, "credential.read",
                                 closed=_closed(project_id))
    a = await _get_cred(db, proj.id, cid)
    return AuthReferencesOut.model_validate(
        await auth_references.references(db, user=user, account=a))


# ── test ───────────────────────────────────────────────────────
@router.post("/{cid}/test", response_model=TestResult)
async def test_project_credential(
    user: CurrentUser, db: DbSession, project_id: int,
    cid: Annotated[int, PathParam(ge=1)],
) -> TestResult:
    """拨测 = 实例登录口 + 项目账户凭据(§4.3:缺席明确报,不回退)。"""
    proj = await _manage_gate(db, user, project_id)
    a = await _get_cred(db, proj.id, cid)
    login_url = (await db.execute(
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
        logger.warning("project credential test: decrypt failed: {}", e)
        return TestResult(ok=False, message="加密凭据已损坏，请重新录入")
    ok, status_code, message = await auth_probe.probe(
        login_url, a.username, password)
    # 拨测是明文出口(授权体系切片 2e):每次留痕,记坐标与结果,不记口令
    from ..services import audit as audit_svc
    await audit_svc.record_credential_probe(
        db, actor=user, account=a, ok=ok, status_code=status_code,
        pool="project", project_id=proj.id)
    return TestResult(ok=ok, status_code=status_code, message=message)
