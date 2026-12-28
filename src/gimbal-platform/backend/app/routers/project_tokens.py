"""项目令牌管理面(authz M2b Q2,m2b-detail §2.6)。

项目令牌 = 以「项目用户」权限访问单个项目的外部调用身份(``kind=
'project'``):区锁到本项目、执行恒用项目凭证;负责人(holder)是指定的
一位项目管理员,承担问责 / 通知,执行记录属主 = 调用时的负责人。

Endpoints(前缀 ``/projects/{project_id}/tokens``)。门走统一门
(``authz.gates.require_project``,授权体系实现方案 §4.3),端点只声明表 C 的
行为键 —— 项目管理员,Admin+ 不旁路(令牌是项目的,不是平台的;非成员
404、成员非管理员 403 ``behavior_forbidden``;公共项目 409):

- GET  ``""``                    列表(含负责人 / 待确认 / 负责人是否合格)
                                  ── ``token.read``
- GET  ``/scope-candidates``     范围候选 = 全部服务别名 + 本项目凭证
                                  ── ``token.read``
- POST ``""``                    签发(principalId 缺省 = 发起人,须是项目
                                 管理员);明文只返回一次;每项目 5 枚
- GET  ``/{tid}``                详情(范围 / 注册任务预检 / 最近调用)
- POST ``/{tid}/renew`` · ``/regenerate`` · PUT ``/{tid}/scope`` ·
  PUT ``/{tid}/callback`` · POST ``/{tid}/callback-secret/rotate`` ·
  PUT  ``/{tid}/holder``         以上签发类 ── ``token.manage``:扩张,归档起
                                 冻结(409 ``project_not_active``,D6)
- DELETE ``/{tid}``              吊销 ── ``token.revoke``:收缩,归档后仍可
                                  (与个人令牌同语义,复用 access_tokens 核心);
                                  已吊销 409 ``token_revoked``(终态只读)
- POST ``/{tid}/holder/accept``  接任 ── ``token.hold``(现任项目管理员;扩张)
- POST ``/{tid}/holder/decline`` 拒绝接任 ── ``token.holder.decline``:行级
                                  管辖的收缩动作,待接任本人即可,不要求
                                  管理员资格,归档后仍可
- 换绑(发起) ── ``token.manage``:目标 = 发起人 → 立即生效;否则待目标
  确认(M4)

列表与详情每枚下发 ``capabilities``(授权体系切片 2b,登记在
``authz/row_rules`` 的 ``project_token``):位 = 上界非拒绝 ∧ 行级授权条件
(未吊销 / 待接任本人)∧ 生命周期,与各端点的门同一次登记。签发与换绑时
「负责人须是现任项目管理员」读表 D(授予物「项目令牌负责人」)。

写面另记审计 ``project.token.write``(资源 = 项目;detail = op / 令牌 id)。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi import Path as PathParam
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import require_project, require_project_write
from ..authz.grants import ASSIGN, TOKEN_HOLDER, TargetFacts, grant_permits
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.access_token import AccessToken
from ..models.auth_account import AuthAccount
from ..models.project import Project, ProjectMember
from ..models.service_identity import ServiceIdentity
from ..models.user import User
from ..schemas.check_call import CheckCallIn, CheckCallOut
from ..services import access_token as at
from ..services import audit as audit_svc
from ..services.check_call import check_call
from . import access_tokens as pt
from .projects import _audit

router = APIRouter(prefix="/projects/{project_id}/tokens",
                   tags=["project-tokens"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
TokenId = Annotated[int, PathParam(ge=1)]


def _bad(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code,
                         detail={"code": code, "message": message})


async def _load_normal_project(db: AsyncSession, project_id: int) -> Project:
    """存在性 + 容器约束(公共项目没有项目令牌),不判权。"""
    proj = await db.get(Project, project_id)
    if proj is None:
        raise _bad("not_found", f"project not found: {project_id}", 404)
    if proj.kind == "public":
        raise _bad("public_project_no_tokens",
                   "公共项目没有项目令牌(无成员;外部调用请用个人令牌)", 409)
    return proj


def _closed(project_id: int) -> dict[str, HTTPException]:
    """项目令牌只在普通项目上有意义:公共项目 409;私有空间不落成员行,
    属主与其他人一样是 404(旧契约如此)。都与主体无关,由统一门排在权限
    之前回答。"""
    return {
        Project.KIND_PUBLIC: _bad(
            "public_project_no_tokens",
            "公共项目没有项目令牌(无成员;外部调用请用个人令牌)", 409),
        Project.KIND_PRIVATE: _bad(
            "not_found", f"project not found: {project_id}", 404),
    }


async def _manage_gate(db: AsyncSession, user, project_id: int,
                       key: str) -> Project:
    """令牌面管理门(读),走统一门:查看 ``token.read``(表 C:项目管理员;
    Admin+ 不旁路)。非成员 404;成员非管理员 403 ``behavior_forbidden``
    (先权限后状态)。签发类与吊销走 :func:`_manage_gate_write` —— 读 / 写
    各走各的函数,不在一个函数里按形参分叉:写点锁内重验的静态守卫按路径看
    每个写端点的出口,合在一起分不清。"""
    return await require_project(db, user, project_id, key,
                                 closed=_closed(project_id))


async def _manage_gate_write(db: AsyncSession, user, project_id: int,
                             key: str) -> Project:
    """令牌面管理门(写;写点锁内重验):签发类 ``token.manage``、吊销
    ``token.revoke``(表 C:项目管理员;Admin+ 不旁路)。签发类是扩张,归档起
    冻结(D6);吊销是收缩,归档后仍可;删除流程中管理面封闭。与读面同一道
    门,过门之后立刻锁内重验 —— 锁紧跟在门后,持有到请求的事务结束。"""
    return await require_project_write(db, user, project_id, key,
                                       closed=_closed(project_id))


async def _get_ptoken(db: AsyncSession, proj: Project, tid: int) -> AccessToken:
    tok = await db.get(AccessToken, tid)
    if tok is None or not at.is_project_token(tok) \
            or tok.project_id != proj.id:
        raise _bad("token_not_found", f"令牌不存在: {tid}", 404)
    return tok


async def _is_project_admin(db: AsyncSession, project_id: int,
                            user_id: int) -> bool:
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id))).scalar_one_or_none()
    return role == ProjectMember.ROLE_ADMIN


async def _holder_assignable(db: AsyncSession, project_id: int,
                             user_id: int) -> bool:
    """这位能不能被指定为负责人:表 D「项目令牌负责人 · 指定」的授予资格
    (现任项目管理员)。签发与发起换绑两条路都从这里判。"""
    return grant_permits(TOKEN_HOLDER, ASSIGN, TargetFacts(
        project_admin=await _is_project_admin(db, project_id, user_id)))


async def _labels(db: AsyncSession, ids: set) -> dict[int, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    rows = (await db.execute(select(
        User.id, User.username, User.display_name).where(
            User.id.in_(ids)))).all()
    return {uid: (dn or un) for uid, un, dn in rows}


async def _holder_fields(db: AsyncSession, tok: AccessToken,
                         labels: dict[int, str]) -> dict:
    problem = await at.holder_problem(db, tok)
    return {
        "projectId": tok.project_id,
        # 0075 问责主体:负责人 = principal_id 本尊(holder_id 列已删)
        "principalId": tok.principal_id,
        "principalName": labels.get(tok.principal_id),
        # holderPendingId 只记录换绑待确认工作流(列保留)
        "holderPendingId": tok.holder_pending_id,
        "holderPendingName": labels.get(tok.holder_pending_id),
        "principalValid": problem is None,
        "principalProblem": problem,
    }


async def _project_audit(db, user, proj: Project, op: str,
                         tok: AccessToken, **extra) -> None:
    try:
        await _audit(db, user, "project.token.write", proj, {
            "op": op, "tokenId": tok.id, "tokenName": tok.name, **extra})
    except Exception:  # noqa: BLE001 — 审计失败不阻断写面
        logger.opt(exception=True).warning("project token audit failed")


# ── 列表 / 候选 ──────────────────────────────────────────────────


@router.get("")
async def list_project_tokens(
    user: CurrentUser, db: DbSession, project_id: int,
) -> dict:
    proj = await _manage_gate(db, user, project_id, "token.read")
    rows = (await db.execute(select(AccessToken).where(
        AccessToken.kind == at.PROJECT_KIND,
        AccessToken.project_id == proj.id).order_by(
            AccessToken.id.desc()))).scalars().all()
    ids = [r.id for r in rows]
    scopes = await pt._scope_counts(db, ids)
    tasks = await pt._task_counts(db, ids)
    labels = await _labels(db, {r.principal_id for r in rows}
                           | {r.holder_pending_id for r in rows})
    from ..services import row_caps

    caps = await row_caps.attach(db, user, rows, "project_token")
    items = []
    for r in rows:
        items.append({
            **pt._token_out(
                r, scope=scopes.get(r.id, {"aliases": 0, "auths": 0}),
                tasks=tasks.get(r.id, {"total": 0, "unsatisfied": 0})),
            **await _holder_fields(db, r, labels),
            "capabilities": caps[r.id].capabilities})
    used = sum(1 for r in rows if r.revoked_at is None)
    return {"items": items,
            "quota": {"used": used, "limit": at.TOKEN_LIMIT}}


@router.get("/scope-candidates")
async def project_scope_candidates(
    user: CurrentUser, db: DbSession, project_id: int,
) -> dict:
    """范围候选(重构:别名 → 身份条目;凭证 → 项目池账户)。"""
    proj = await _manage_gate(db, user, project_id, "token.read")
    aliases = (await db.execute(select(ServiceIdentity.alias_name).order_by(
        ServiceIdentity.alias_name))).scalars().all()
    rows = (await db.execute(select(
        AuthAccount.id, AuthAccount.username, AuthAccount.system).where(
            AuthAccount.project_id == proj.id).order_by(
                AuthAccount.system, AuthAccount.id))).all()
    return {"aliases": list(aliases),
            "auths": [{"id": rid, "username": username, "system": system}
                      for rid, username, system in rows]}


# ── 签发 ────────────────────────────────────────────────────────


class ProjectTokenCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    ttlDays: int = Field(default=at.TOKEN_DEFAULT_TTL_DAYS, ge=1,
                         le=at.TOKEN_MAX_TTL_DAYS)
    callbackUrl: str | None = Field(default=None, max_length=512)
    scope: pt.ScopeIn = Field(default_factory=pt.ScopeIn)
    # 问责主体 = 负责人(缺省 = 发起人;须是本项目的项目管理员)
    principalId: int | None = Field(default=None, ge=1)
    # 第五步 5-1(Q07):可否发起临时调用(POST /api/runs 带 steps)。
    # 缺省不授予 —— 存量项目令牌不因此新增权限;签发后可在详情开关
    allowAdhoc: bool = False


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project_token(
    body: ProjectTokenCreateIn, user: CurrentUser, db: DbSession,
    project_id: int,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    principal_id = body.principalId or user.id
    if not await _holder_assignable(db, proj.id, principal_id):
        raise _bad("holder_not_project_admin",
                   "负责人必须是本项目的项目管理员", 422)
    secret_plain: str | None = None
    if body.callbackUrl:
        ok, _host = at.check_callback_url(body.callbackUrl)
        if not ok:
            raise _bad(at.ERR_CALLBACK_HOST_NOT_ALLOWED,
                       "回调主机不在白名单内(联系管理员配置 CALLBACK_HOST_"
                       "ALLOWLIST)")
    await pt._validate_scope_candidates(db, None, body.scope,
                                        project_id=proj.id)
    # 额度:每项目 5 枚(不含已吊销);锁项目行串行化并发签发
    await db.execute(select(Project.id).where(
        Project.id == proj.id).with_for_update())
    used = (await db.execute(select(func.count()).select_from(AccessToken)
        .where(AccessToken.kind == at.PROJECT_KIND,
               AccessToken.project_id == proj.id,
               AccessToken.revoked_at.is_(None)))).scalar_one()
    if used >= at.TOKEN_LIMIT:
        raise _bad(at.ERR_TOKEN_LIMIT_REACHED,
                   f"项目令牌额度已满({at.TOKEN_LIMIT} 张,不含已吊销)", 409)
    plaintext = at.generate_plaintext()
    tok = AccessToken(
        # 0075:项目令牌直接写问责主体(原「user_id 空 + holder_id」双列
        # 收敛为 principal_id 一列,ck_token_kind_shape 两者都非空)
        principal_id=principal_id, kind=at.PROJECT_KIND,
        project_id=proj.id, name=body.name.strip()[:64],
        token_hash=at.sha256_hex(plaintext),
        token_hint=at.token_hint_of(plaintext),
        expires_at=at.expire_at(body.ttlDays),
        callback_url=body.callbackUrl or None,
        allow_adhoc=body.allowAdhoc, created_by=user.id)
    if body.callbackUrl:
        secret_plain = at.generate_callback_secret()
        tok.callback_secret = at.encrypt_secret(secret_plain)
    db.add(tok)
    await db.flush()
    await pt._write_scope(db, tok, body.scope)
    await db.commit()
    await db.refresh(tok)
    await audit_svc.record(
        db, actor_id=user.id, actor_name=user.display_name or user.username,
        action="token.create", resource_type="access_token",
        resource_id=str(tok.id), resource_name=tok.name,
        detail={"userId": principal_id, "kind": tok.kind,
                "project_id": proj.id,
                "principal_id": principal_id, "ttl_days": body.ttlDays,
                "allow_adhoc": body.allowAdhoc,
                "scope": {"aliases": body.scope.aliases,
                          "auth_ids": body.scope.authIds},
                "callback_set": bool(body.callbackUrl)})
    await _project_audit(db, user, proj, "create", tok,
                         principalId=principal_id,
                         allowAdhoc=body.allowAdhoc)
    return {"id": tok.id, "token": plaintext, "callbackSecret": secret_plain}


class ProjectTokenAdhocIn(BaseModel):
    allowed: bool


# ── 详情 / 生命周期(复用个人令牌核心)─────────────────────────────


@router.get("/{tid}")
async def get_project_token(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate(db, user, project_id, "token.read")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.token_detail(db, tok)
    labels = await _labels(db, {tok.principal_id, tok.holder_pending_id})
    out.pop("ownerId", None)
    out.pop("ownerName", None)
    from ..services import row_caps

    caps = await row_caps.for_row(db, user, "project_token", tok)
    return {**out, **await _holder_fields(db, tok, labels),
            "capabilities": caps.capabilities}


@router.post("/{tid}/check-call", response_model=CheckCallOut)
async def check_call_project_token(
    body: CheckCallIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId,
) -> CheckCallOut:
    """项目令牌「检查调用」(页面稿 P13;第五步 5-2):只读,门同读面
    (``token.read``)。标准 / RAW 按令牌所属项目的凭证池与执行配置口径预检;
    临时调用只在这枚令牌被授予时给(未授予 403 ``adhoc_not_granted``)。"""
    proj = await _manage_gate(db, user, project_id, "token.read")
    tok = await _get_ptoken(db, proj, tid)
    return await check_call(db, tok, body, user=user)


@router.post("/{tid}/renew")
async def renew_project_token(
    body: pt.TokenRenewIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.renew_core(db, user, tok, body)
    await _project_audit(db, user, proj, "renew", tok)
    return out


@router.post("/{tid}/regenerate")
async def regenerate_project_token(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.regenerate_core(db, user, tok)
    await _project_audit(db, user, proj, "regenerate", tok)
    return out


@router.put("/{tid}/scope")
async def put_project_token_scope(
    body: pt.ScopeIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId, dryRun: bool = False,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.put_scope_core(db, user, tok, body, dry_run=dryRun)
    if not dryRun:
        await _project_audit(db, user, proj, "scope", tok)
    return out


@router.put("/{tid}/callback")
async def put_project_token_callback(
    body: pt.CallbackIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.put_callback_core(db, user, tok, body)
    await _project_audit(db, user, proj, "callback", tok)
    return out


@router.post("/{tid}/callback-secret/rotate")
async def rotate_project_token_secret(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    out = await pt.rotate_secret_core(db, user, tok)
    await _project_audit(db, user, proj, "rotate_secret", tok)
    return out


@router.put("/{tid}/adhoc")
async def put_project_token_adhoc(
    body: ProjectTokenAdhocIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId,
) -> dict:
    """临时调用授予开关(第五步 5-1 · Q07):项目令牌缺省不可发起临时调用
    (``POST /api/runs`` 带 ``steps``),项目管理员在这里显式开启 / 关闭。
    签发类写面(扩张归 ``token.manage``;已吊销 = 终态只读 409)。值没变
    时幂等返回,不写审计。发起时的池语义:身份与账户只在项目池、执行配置
    只认本项目的行、执行属主 = 负责人(``runs._post_adhoc_run``)。"""
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    try:
        at.ensure_active_for_write(tok)
    except at.TokenAuthError as e:
        raise _bad(e.code, e.message, e.status_code)
    if tok.allow_adhoc != body.allowed:
        tok.allow_adhoc = body.allowed
        await db.commit()
        await _project_audit(db, user, proj, "adhoc", tok,
                             allowed=body.allowed)
    return {"id": tok.id, "allowAdhoc": bool(tok.allow_adhoc)}


@router.delete("/{tid}")
async def revoke_project_token(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.revoke")
    tok = await _get_ptoken(db, proj, tid)
    if tok.revoked_at is not None:
        # 已吊销 = 终态只读(与同行其余写端点同一个码;能力位 ``revoke`` 的行
        # 条件「未吊销」)。此前经 ``revoke_core`` 幂等回 200,却照样记一条吊销
        # 审计 —— 位为假而端点放行,审计还记了一件没发生的事(授权体系切片 2b
        # 的一致性用例抓到)。个人令牌面的再吊销幂等不变
        raise _bad(at.ERR_TOKEN_REVOKED, "令牌已吊销(终态只读)", 409)
    out = await pt.revoke_core(db, user, tok)
    await _project_audit(db, user, proj, "revoke", tok)
    return out


# ── 换绑(M4)────────────────────────────────────────────────────


class HolderIn(BaseModel):
    userId: int = Field(ge=1)


async def _apply_holder(db: AsyncSession, tok: AccessToken, proj: Project,
                        actor, new_holder: int) -> None:
    """换绑生效(0075 问责主体):principal_id 改写 + 令牌注册模板迁移
    + **提交前**资格行锁复验 + 同事务严格审计,一笔提交。

    复验拿 ProjectMember 行锁、排在迁移钩子之后提交之前:与成员角色
    写面(降级 / 移除)串行 —— 提交前读到非管理员即 409 整笔拒绝
    (改写 / 迁移 / 审计全部回滚,零部分写入);认证侧派生拒绝
    (holder_problem)仍是第二道防线。复活是提交后的增强,失败不追回。"""
    from ..models.permission import AuditLog
    from ..services import integration_runner as ir

    old = tok.principal_id
    tok.principal_id = new_holder
    tok.holder_pending_id = None
    await ir.rebind_token_templates(db, tok.id, new_holder)
    # 提交前资格复验(ProjectMember 行锁):与成员角色写面(降级 /
    # 移除)串行 —— 复验读到非管理员即 409,principal 改写 / 模板迁移 /
    # 审计整笔回滚,零部分写入(入口处的快速预检挡不住检查后失格)
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == proj.id,
        ProjectMember.user_id == new_holder).with_for_update())
    ).scalar_one_or_none()
    if role != ProjectMember.ROLE_ADMIN:
        raise _bad("holder_not_project_admin",
                   "新负责人已不是本项目的项目管理员,换绑未生效", 409)
    # 同事务严格审计(0075:换绑与审计一笔提交,不吞错 —— flush 失败
    # 随整笔换绑回滚,不留「已换绑、无审计」的假事实)
    db.add(AuditLog(
        actor_id=actor.id, actor_name=actor.display_name or actor.username,
        action="project.token.write", resource_type="project",
        resource_id=str(proj.id),
        detail={"op": "holder", "tokenId": tok.id, "tokenName": tok.name,
                "fromPrincipal": old, "toPrincipal": new_holder}))
    await db.commit()
    try:
        await ir.revive_paused_instances(token_id=tok.id)
    except Exception:  # noqa: BLE001 — 复活是增强
        logger.opt(exception=True).warning("project token: revive failed")


async def _notify(db: AsyncSession, user_id: int | None, title: str,
                  body: str, link: str) -> None:
    if user_id is None:
        return
    from ..services.notifications import create_notification
    try:
        await create_notification(db, user_id=user_id, type_="project_token",
                                  title=title, body=body, link=link)
    except Exception:  # noqa: BLE001 — 通知是增强
        logger.opt(exception=True).warning("project token notify failed")


@router.put("/{tid}/holder")
async def rebind_holder(
    body: HolderIn, user: CurrentUser, db: DbSession,
    project_id: int, tid: TokenId,
) -> dict:
    proj = await _manage_gate_write(db, user, project_id, "token.manage")
    tok = await _get_ptoken(db, proj, tid)
    if tok.revoked_at is not None:
        raise _bad(at.ERR_TOKEN_REVOKED, "令牌已吊销(终态只读)", 409)
    if not await _holder_assignable(db, proj.id, body.userId):
        raise _bad("holder_not_project_admin",
                   "负责人必须是本项目的项目管理员", 422)
    link = f"/projects/{proj.id}?tab=tokens"
    if body.userId == tok.principal_id:
        tok.holder_pending_id = None
        await db.commit()
        return {"id": tok.id, "principalId": tok.principal_id,
                "holderPendingId": None, "pending": False}
    if body.userId == user.id:
        # 换给自己:立即生效(本人即知情;审计在 _apply_holder 同事务)
        old = tok.principal_id
        await _apply_holder(db, tok, proj, user, body.userId)
        await _notify(db, old, f"项目令牌「{tok.name}」负责人已变更",
                      f"{user.display_name or user.username} 接任了负责人",
                      link)
        return {"id": tok.id, "principalId": tok.principal_id,
                "holderPendingId": None, "pending": False}
    tok.holder_pending_id = body.userId
    await db.commit()
    await _project_audit(db, user, proj, "holder_request", tok,
                         toPrincipal=body.userId)
    await _notify(db, body.userId, f"请确认接任项目令牌「{tok.name}」负责人",
                  f"{user.display_name or user.username} 请你接任项目"
                  f"「{proj.name}」令牌「{tok.name}」的负责人;确认前令牌"
                  "仍由原负责人负责", link)
    return {"id": tok.id, "principalId": tok.principal_id,
            "holderPendingId": tok.holder_pending_id, "pending": True}


async def _pending_gate(db: AsyncSession, user, project_id: int,
                        tid: int, *, key: str) -> tuple[Project, AccessToken]:
    """待接任面的门。行事实先行:邀请只对被邀请人可见 —— 不是待接任本人
    一律 404,不泄露令牌与邀请的存在性(此前这道门没有任何可见性与资格
    判定,被移出项目的被邀请人照样能拒绝接任)。随后过统一门(``key``):
    可见性(被移出项目 → 404)→ 容器约束 → 上界(接任 ``token.hold`` = 现任
    项目管理员;拒绝 ``token.holder.decline`` 是行级管辖,不要求管理员资格
    —— 行事实已在上面核对,故 ``row_ok``)→ 生命周期(接任是扩张,归档起
    冻结;拒绝是收缩,归档后仍可)。

    接任与拒绝都是写:过门之后立刻锁内重验(写点锁内重验)。"""
    proj = await _load_normal_project(db, project_id)
    tok = await _get_ptoken(db, proj, tid)
    if tok.holder_pending_id != user.id:
        raise _bad("token_not_found", f"令牌不存在: {tid}", 404)
    await require_project_write(db, user, project_id, key,
                                closed=_closed(project_id), row_ok=True)
    return proj, tok


@router.post("/{tid}/holder/accept")
async def accept_holder(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    # 现任项目管理员由门判:被降级的接任人 403 behavior_forbidden(此前
    # 409 holder_not_project_admin);提交前成员行锁内的资格复验仍在
    # _apply_holder —— 过门起本人成员行已上锁,另一事务的降级排在这笔
    # 之后(写点锁内重验);复验留着兜不经这道锁的写面
    proj, tok = await _pending_gate(db, user, project_id, tid,
                                    key="token.hold")
    if tok.revoked_at is not None:
        raise _bad(at.ERR_TOKEN_REVOKED, "令牌已吊销(终态只读)", 409)
    old = tok.principal_id
    await _apply_holder(db, tok, proj, user, user.id)
    await _notify(db, old, f"项目令牌「{tok.name}」负责人已变更",
                  f"{user.display_name or user.username} 已确认接任负责人",
                  f"/projects/{proj.id}?tab=tokens")
    return {"id": tok.id, "principalId": tok.principal_id,
            "holderPendingId": None}


@router.post("/{tid}/holder/decline")
async def decline_holder(
    user: CurrentUser, db: DbSession, project_id: int, tid: TokenId,
) -> dict:
    """拒绝接任:待接任本人即可(行级管辖的收缩动作 —— 被邀请后遭降级的人
    仍应能拒绝;令牌已吊销时拒绝也无害,只是清掉待定标记)。"""
    proj, tok = await _pending_gate(db, user, project_id, tid,
                                    key="token.holder.decline")
    tok.holder_pending_id = None
    await db.commit()
    await _project_audit(db, user, proj, "holder_decline", tok)
    await _notify(db, tok.principal_id, f"项目令牌「{tok.name}」换绑被拒绝",
                  f"{user.display_name or user.username} 拒绝接任负责人",
                  f"/projects/{proj.id}?tab=tokens")
    return {"id": tok.id, "principalId": tok.principal_id,
            "holderPendingId": None}


# ── 项目删除 / 负责人失格的联动(projects / users 路由调用)──────────


async def dispose_tokens_for_project(db: AsyncSession, actor,
                                     project_id: int, *,
                                     exclude_event: str | None = None) -> int:
    """项目删除的令牌处置段(0075 最小闭环;0076 起由删除管线 dispose
    步调用):pending 投递显式置 failed(token_deleted)后**删行**
    (project_id FK RESTRICT,行不删项目删不动;scopes 随 CASCADE,
    executions/integration_tasks/webhook_deliveries 的 token_id 引用
    FK SET NULL 保留台账)。

    ``exclude_event`` 给删除通知(``project.disposal``)留投递窗口:
    它们的收口(failed(token_deleted))在管线 verify 步按 quiesce
    台账的 deliveryId 集合做,不在此处一并打死(services.
    project_disposal)。

    Token 处置审计**同事务 strict**:直接 ``db.add(AuditLog(...))`` +
    flush,失败不吞 —— 异常上抛,调用方整笔回滚(项目、令牌、审计
    全部回位);``project.deleted`` 主审计由调用方维持 M2 提交后语义。
    ``actor`` 为 None 时(管线步)审计 actor = project-disposal(与
    0075 迁移审计 ``actor_name='migration'`` 同例)。调用方 commit。
    返回处置行数。"""
    from ..models.permission import AuditLog
    from ..services.webhook_outbox import fail_pending_of_token

    rows = (await db.execute(select(AccessToken).where(
        AccessToken.kind == at.PROJECT_KIND,
        AccessToken.project_id == project_id))).scalars().all()
    for tok in rows:
        await fail_pending_of_token(db, tok.id, "token_deleted",
                                    exclude_event=exclude_event)
    await db.execute(sa_delete(AccessToken).where(
        AccessToken.kind == at.PROJECT_KIND,
        AccessToken.project_id == project_id))
    if rows:
        db.add(AuditLog(
            actor_id=getattr(actor, "id", None),
            actor_name=(actor.display_name or actor.username)
            if actor is not None else "project-disposal",
            action="token.dispose", resource_type="project",
            resource_id=str(project_id),
            detail={"reason": "project_deleted", "count": len(rows),
                    "tokens": [{"id": t.id, "name": t.name,
                                "principalId": t.principal_id}
                               for t in rows]}))
        # strict:flush 失败(约束/列溢出/会话损坏)即整笔回滚,不留
        # 「令牌已删、审计缺席」或反之的半截事实
        await db.flush()
    return len(rows)


async def notify_holder_lost(db: AsyncSession, project_id: int,
                             user_id: int) -> None:
    """负责人失格(移出 / 降级 / 停用)→ 通知该项目其余项目管理员换绑。
    best-effort;不落库状态(认证派生拒绝即生效)。"""
    try:
        toks = (await db.execute(select(AccessToken).where(
            AccessToken.kind == at.PROJECT_KIND,
            AccessToken.project_id == project_id,
            AccessToken.principal_id == user_id,
            AccessToken.revoked_at.is_(None)))).scalars().all()
        if not toks:
            return
        admins = (await db.execute(select(ProjectMember.user_id).where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == ProjectMember.ROLE_ADMIN,
            ProjectMember.user_id != user_id))).scalars().all()
        names = "、".join(f"「{t.name}」" for t in toks)
        for aid in admins:
            await _notify(db, aid, "项目令牌待换绑负责人",
                          f"令牌 {names} 的负责人已失格,令牌暂不可用;"
                          "请在项目令牌页换绑负责人",
                          f"/projects/{project_id}?tab=tokens")
    except Exception:  # noqa: BLE001
        logger.opt(exception=True).warning("notify_holder_lost failed")


async def invalidate_holder_tokens_on_password_change(
    db: AsyncSession, user_id: int,
) -> tuple[int, list[int]]:
    """D14(清理;按方案建议先行落地,未经裁定):密码被重置或本人改密时,
    本人负责的项目令牌与个人令牌同口径失效。

    修前只有个人令牌失效(``kind = personal``):持有旧密码的人注册的项目
    令牌照常可用,重置密码断不掉它 —— 项目令牌能注册集成模板与入站回调,
    等于一条绕过改密的后门。与个人令牌同序处置:先暂停注册方实例(UPC 3B
    锁序:订阅面先于令牌行),再落库失效(原因 password;重新生成后任务
    自动恢复),最后提醒各项目其余管理员。

    只写不提交(调用方同事务一笔提交);给管理员的通知是增强,不影响
    失效面。返回 ``(失效令牌数, 提交后待置取消位的在飞执行 id)``。"""
    from sqlalchemy import update as _sa_update

    toks = (await db.execute(select(AccessToken).where(
        AccessToken.kind == at.PROJECT_KIND,
        AccessToken.principal_id == user_id,
        AccessToken.revoked_at.is_(None),
        AccessToken.invalidated_at.is_(None),
    ).order_by(AccessToken.id))).scalars().all()
    if not toks:
        return 0, []
    open_executions: list[int] = []
    names_by_project: dict[int | None, list[str]] = {}
    for tok in toks:
        paused = await at.pause_token_instances(
            db, tok, at.PAUSE_TOKEN_INVALIDATED,
            "令牌因负责人密码已变更而失效;重新生成后任务自动恢复")
        open_executions.extend(paused["open_executions"])
        names_by_project.setdefault(tok.project_id, []).append(tok.name)
    await db.execute(_sa_update(AccessToken).where(
        AccessToken.id.in_([t.id for t in toks]),
        AccessToken.invalidated_at.is_(None),
    ).values(invalidated_at=at.now_utc(),
             invalidated_reason=at.REASON_PASSWORD))
    for pid, names in names_by_project.items():
        admins = (await db.execute(select(ProjectMember.user_id).where(
            ProjectMember.project_id == pid,
            ProjectMember.role == ProjectMember.ROLE_ADMIN,
            ProjectMember.user_id != user_id))).scalars().all()
        label = "、".join(f"「{n}」" for n in names)
        for aid in admins:
            await _notify(
                db, aid, "项目令牌已因负责人改密失效,待重新生成",
                f"令牌 {label} 的负责人更改或重置了密码,令牌已同步失效、"
                "经它注册的任务已暂停;请在项目令牌页重新生成(任务自动"
                "恢复),或先换绑负责人再重新生成",
                f"/projects/{pid}?tab=tokens")
    return len(toks), open_executions
