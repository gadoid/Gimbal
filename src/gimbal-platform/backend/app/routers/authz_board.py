"""授权看板只读(授权体系第 3 期;行为稿 §8)。

三个只读端点,与用户管理同一能力门(``users.manage``:超级管理员)。看板不是
策略来源:每一块都是既有单源的求值,或治理元数据的只读查询 —— 这里不新增
任何判定,也不保存任何授权状态。

边界(行为稿 §8.4):

* **不越过数据面** —— 私有空间只给计数,不给名称;令牌只给名称、状态与
  提示码;项目画像仅普通项目,不含任何内容数据。画像里带的授权变更流水
  同样守这条:每行只给这个页面允许展示的字段(``authz/profile_trail``)
  —— 私有空间上的写不给名称与内容;
* **访问留痕** —— 查看他人的授权画像写审计(``authz.profile.read``),超管对
  超管也留痕;看自己的不记(本人看得到的东西不比别处多)。

授权变更流水的筛选与导出在 ``routers/admin.py`` 的审计读面(行为稿 §8.3
第 ④ 块:扩展现有审计读端点)。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ..authz import profile_trail, reference
from ..core.db import get_db
from ..core.deps import AdminUser
from ..models.access_token import AccessToken
from ..models.project import Project, ProjectMember
from ..models.project_join_request import ProjectJoinRequest
from ..models.project_promotion import ProjectPromotion
from ..models.user import User
from ..policies import capabilities_of_kind
from ..routers._ownership import capabilities_of
from ..schemas.authz_board import (
    AuthzReferenceOut,
    MemberRow,
    Membership,
    PendingJoin,
    PendingPromotion,
    ProjectProfileOut,
    ProjectTokenBrief,
    ProjectTokenRow,
    RowFeatureState,
    TokenBrief,
    UserProfileOut,
)
from ..services import audit as audit_svc
from ..services.project_space import valid_admin_ids_by_project
from ..services.zone import my_private_projects
from .projects import _join_mode_of

router = APIRouter(prefix="/admin/authz", tags=["admin-authz"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

#: 用户授权画像带的授权变更流水的条数(最新在前;全量在审计页按人筛)
TRAIL_ROWS = 20


def _not_found(kind: str, missing_id: int) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found", "message": f"{kind} not found: {missing_id}"})


def _label(username: str, display_name: str | None) -> str:
    return display_name or username


def _sole_admin(holders: set[int], user_id: int) -> bool:
    """他是这个项目唯一有效的项目管理员:有效管理员的集合里只有他。已停用的
    管理员不在集合里 —— 哪怕项目里恰好只剩一名有效管理员,也不标他。"""
    return user_id in holders and len(holders) == 1


def _token(tok: AccessToken) -> dict:
    """令牌概要:名称、状态、提示码 —— 没有别的。"""
    return {"id": tok.id, "name": tok.name, "kind": tok.kind,
            "status": tok.status, "hint": tok.token_hint,
            "expiresAt": tok.expires_at, "lastUsedAt": tok.last_used_at,
            "createdAt": tok.created_at}


# ── ① 角色能力参照 ──────────────────────────────────────────────────

@router.get("/reference", response_model=AuthzReferenceOut)
async def authz_reference(user: AdminUser) -> AuthzReferenceOut:
    """表 A、表 C、能力开关与行级功能开关的求值结果(行为稿 §8.3 第 ① 块)。
    纯求值,不查库:界面不可能与代码漂移。"""
    return AuthzReferenceOut.model_validate(reference.reference())


# ── ② 用户授权画像 ──────────────────────────────────────────────────

@router.get("/users/{user_id}", response_model=UserProfileOut)
async def user_profile(
    user_id: int, viewer: AdminUser, db: DbSession,
) -> UserProfileOut:
    """一个人在平台上的授权:平台角色与能力、所在普通项目与角色(标出他是
    不是唯一有效的项目管理员)、私有空间**计数**、令牌概要、落到他身上的
    授权变更流水(行为稿 §8.3 第 ② 块)。

    流水每行只给这个页面允许展示的字段:``detail`` 按动作走白名单,私有
    空间上的写不给名称与内容(对象列称 ``private_space``)—— 全量在审计
    页按人筛。"""
    target = await db.get(User, user_id)
    if target is None or target.is_system:
        raise _not_found("user", user_id)

    # 所在的普通项目。私有空间不在这里 —— 下面只数个数
    links = (await db.execute(
        select(ProjectMember, Project.name, Project.status)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(ProjectMember.user_id == target.id,
               Project.kind == Project.KIND_NORMAL)
        .order_by(Project.name, Project.id))).all()
    valid = await valid_admin_ids_by_project(
        db, [member.project_id for member, _, _ in links])
    memberships = [Membership(
        projectId=member.project_id, projectName=name, status=project_status,
        role=member.role,
        soleAdmin=_sole_admin(valid.get(member.project_id, set()), target.id),
        addedAt=member.added_at)
        for member, name, project_status in links]

    # 私有空间只数个数。数的是表 B owner 谓词的那条口径(zone 单点),不看状态
    space_count = len(await my_private_projects(db, target.id))

    personal = (await db.execute(
        select(AccessToken)
        .where(AccessToken.principal_id == target.id,
               AccessToken.project_id.is_(None))
        .order_by(AccessToken.id))).scalars().all()
    # 现负责的项目令牌;待他确认接任的另列
    held = (await db.execute(
        select(AccessToken, Project.name)
        .join(Project, Project.id == AccessToken.project_id)
        .where(AccessToken.principal_id == target.id,
               AccessToken.project_id.is_not(None))
        .order_by(AccessToken.id))).all()
    pending = (await db.execute(
        select(AccessToken, Project.name)
        .join(Project, Project.id == AccessToken.project_id)
        .where(AccessToken.holder_pending_id == target.id)
        .order_by(AccessToken.id))).all()

    trail_rows, trail_total = await audit_svc.list_page(
        db, category="authz", user_id=target.id, page=1, page_size=TRAIL_ROWS)
    trail_kinds = await profile_trail.project_kinds(db, trail_rows)

    # 访问留痕:看别人的才记。这条动作不在授权变更类动作里,不进上面的流水
    if viewer.id != target.id:
        await audit_svc.record(
            db, actor_id=viewer.id,
            actor_name=viewer.display_name or viewer.username,
            action="authz.profile.read", resource_type="user",
            resource_id=str(target.id),
            resource_name=_label(target.username, target.display_name),
            detail={"username": target.username, "role": target.role})

    return UserProfileOut(
        id=target.id, username=target.username,
        displayName=target.display_name, role=target.role,
        isActive=target.is_active, createdAt=target.created_at,
        capabilities=capabilities_of(target.role),
        memberships=memberships, privateSpaceCount=space_count,
        personalTokens=[TokenBrief(**_token(tok)) for tok in personal],
        projectTokens=[ProjectTokenBrief(**_token(tok), projectId=tok.project_id,
                                         projectName=name)
                       for tok, name in held],
        pendingTokens=[ProjectTokenBrief(**_token(tok), projectId=tok.project_id,
                                         projectName=name)
                       for tok, name in pending],
        trailTotal=trail_total,
        trail=[profile_trail.trail_row(row, trail_kinds)
               for row in trail_rows])


# ── ③ 项目授权画像 ──────────────────────────────────────────────────

@router.get("/projects/{project_id}", response_model=ProjectProfileOut)
async def project_profile(
    project_id: int, user: AdminUser, db: DbSession,
) -> ProjectProfileOut:
    """一个普通项目的授权现状:成员与角色(标出末位管理员)、待审批的申请、
    项目令牌与负责人、这类容器的能力开关与行级功能开关(行为稿 §8.3 第
    ③ 块)。不含任何内容数据。"""
    proj = await db.get(Project, project_id)
    if proj is None or proj.kind != Project.KIND_NORMAL:
        # 仅普通项目。私有空间与公共库一律按不存在回答 —— 不泄露名称
        raise _not_found("project", project_id)

    rows = (await db.execute(
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == proj.id)
        .order_by(ProjectMember.user_id))).all()
    holders = (await valid_admin_ids_by_project(db, [proj.id])).get(proj.id, set())
    members = [MemberRow(
        userId=member.user_id, username=target.username,
        displayName=target.display_name, isActive=target.is_active,
        role=member.role,
        soleAdmin=_sole_admin(holders, member.user_id),
        addedAt=member.added_at) for member, target in rows]

    joins = (await db.execute(
        select(ProjectJoinRequest, User)
        .join(User, User.id == ProjectJoinRequest.user_id)
        .where(ProjectJoinRequest.project_id == proj.id,
               ProjectJoinRequest.status == ProjectJoinRequest.STATUS_PENDING)
        .order_by(ProjectJoinRequest.id))).all()
    promotions = (await db.execute(
        select(ProjectPromotion, User)
        .join(User, User.id == ProjectPromotion.applicant_id)
        .where(ProjectPromotion.project_id == proj.id,
               ProjectPromotion.status == "pending")
        .order_by(ProjectPromotion.id))).all()

    holder, waiting = aliased(User), aliased(User)
    tokens = (await db.execute(
        select(AccessToken,
               holder.username, holder.display_name,
               waiting.username, waiting.display_name)
        .join(holder, holder.id == AccessToken.principal_id)
        .outerjoin(waiting, waiting.id == AccessToken.holder_pending_id)
        .where(AccessToken.project_id == proj.id)
        .order_by(AccessToken.id))).all()

    return ProjectProfileOut(
        id=proj.id, name=proj.name, status=proj.status,
        joinMode=_join_mode_of(proj), createdAt=proj.created_at,
        capabilities=capabilities_of_kind(proj.kind),
        # 投影交出的就是回包形状的键(objectType / feature / enabled)
        rowFeatures=[RowFeatureState(**item)
                     for item in reference.row_features_of(proj.kind)],
        members=members,
        joinRequests=[PendingJoin(
            id=req.id, userId=req.user_id, username=applicant.username,
            displayName=applicant.display_name, createdAt=req.created_at)
            for req, applicant in joins],
        promotions=[PendingPromotion(
            id=promo.id, applicantId=promo.applicant_id,
            applicantName=_label(applicant.username, applicant.display_name),
            kind=promo.kind, sourceId=promo.source_id,
            createdAt=promo.created_at) for promo, applicant in promotions],
        tokens=[ProjectTokenRow(
            id=tok.id, name=tok.name, status=tok.status, hint=tok.token_hint,
            expiresAt=tok.expires_at, holderId=tok.principal_id,
            holderName=_label(holder_name, holder_display),
            pendingHolderId=tok.holder_pending_id,
            pendingHolderName=(_label(waiting_name, waiting_display)
                               if tok.holder_pending_id is not None else None))
            for tok, holder_name, holder_display,
                  waiting_name, waiting_display in tokens])
