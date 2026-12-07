"""普通项目的加入面(私有空间与协作项目补全 · 切片 3)。

申请人一侧(项目门之外 —— 申请人还不是成员,过不了可见性门;规则在
``services/project_join.py``):

* ``POST /project-join-requests {projectId}`` —— 加入入口:项目是「可直接
  加入」就直接成为只读成员(``joined``),是「需申请」就落一条待审批申请
  (``pending``)。以锁项目行那一刻的设置为准。
* ``GET /project-join-requests`` —— 我的申请,每个项目只回最新一条。
* ``POST /project-join-requests/{id}/withdraw`` —— 本人撤回。

项目管理员一侧(门 = 表 C ``member.manage``,与手动添加成员同键同序;
平台 admin 不旁路,D1):

* ``GET /projects/{id}/join-requests`` —— 待审批清单。
* ``POST /projects/{id}/join-requests/{rid}/approve {role?}`` —— 批准,
  角色白名单与默认值同手动添加(只读成员)。
* ``POST /projects/{id}/join-requests/{rid}/reject {reason?}`` —— 驳回。

私有空间与公共库不落成员行,没有「加入」这回事:裁决面回 409
``project_kind_no_members``,加入入口按项目不存在回答(404)。按申请 id
寻址的裁决端点先确认申请属于路径上的项目,不借申请 id 探测项目。

**行能力位**(授权体系切片 2b):两份清单每行下发 ``capabilities{approve,
reject, withdraw}``,登记在 ``authz/row_rules`` 的 ``join_request``,与三个端点
的门同一次登记 —— 位为真端点必放行,为假必拒。目标侧的授予资格(申请人须
在职、非系统,表 D「项目角色 · 新增」)不进位:它是被批准那个人的事实,不是
请求者的资格,由端点回 422 ``member_invalid``。
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import lock_project_write, require_project
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..core.timeutil import iso_utc_z
from ..models.project import Project, ProjectMember
from ..models.project_join_request import ProjectJoinRequest
from ..models.user import User
from ..services.project_join import (
    JOINED,
    approve,
    join_or_apply,
    my_latest,
    notify_admins,
    pending_of,
    reject,
    withdraw,
)
from .projects import _audit, _no_members

router = APIRouter(tags=["projects"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

_No_MEMBERS = _no_members("私有/公共项目无成员概念,没有加入申请")


class JoinIn(BaseModel):
    projectId: int = Field(ge=1)


class JoinResultOut(BaseModel):
    """加入入口的回答:``joined``(直接成了成员)| ``pending``(已提交申请)。"""
    projectId: int
    outcome: Literal["joined", "pending"]


class JoinRequestCapabilities(BaseModel):
    """申请行的能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
    ``join_request``):与批准 / 驳回 / 撤回三个端点的门同一次登记。裁决清单里
    的行恒为待审批,位只随项目生命周期变;「我的申请」里在待审批的本人申请上
    撤回位为真。"""

    approve: bool
    reject: bool
    withdraw: bool


class ProjectJoinRequestOut(BaseModel):
    id: int
    projectId: int
    projectName: str
    status: str
    # 批准时定的成员角色(仅 approved);驳回理由(仅 rejected)
    role: str | None = None
    reason: str = ""
    createdAt: str | None = None
    decidedAt: str | None = None
    # 行能力位(切片 2b);裁决端点与撤回端点的回包不带这个键(申请已离开
    # 待审批,位全假)—— 缺位不是 null
    capabilities: JoinRequestCapabilities | None = Field(
        default=None, exclude_if=lambda value: value is None)


class JoinRequestApplicantOut(ProjectJoinRequestOut):
    """裁决面多带申请人。"""
    userId: int
    username: str
    displayName: str


class ApproveIn(BaseModel):
    # 与手动添加成员同一白名单;不传 = 只读成员
    role: Literal["admin", "member", "user"] | None = None


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=512)


def _request_out(req: ProjectJoinRequest, project_name: str, *,
                 capabilities: JoinRequestCapabilities | None = None,
                 ) -> ProjectJoinRequestOut:
    return ProjectJoinRequestOut(
        id=req.id, projectId=req.project_id, projectName=project_name,
        status=req.status, role=req.role, reason=req.reason or "",
        createdAt=iso_utc_z(req.created_at) if req.created_at else None,
        decidedAt=iso_utc_z(req.decided_at) if req.decided_at else None,
        capabilities=capabilities)


def _name_of(user: User) -> str:
    return user.display_name or user.username


def _join_conflict(e: IntegrityError) -> HTTPException | None:
    """库层约束是权威:预检拦不住的并发在这里兜住,映射成与预检同一个码。
    认不出的违例不吞,交给调用方原样抛出。"""
    origin = str(getattr(e, "orig", None) or e)
    if "uq_project_join_requests_pending" in origin:
        return HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "join_request_exists",
                    "message": "你在这个项目已有一条待审批的申请"})
    if "project_members_pkey" in origin:
        return HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "member_exists", "message": "你已经是这个项目的成员"})
    return None


def _raise_conflict(e: IntegrityError) -> None:
    """``except IntegrityError`` 分支里调:认得出就换成 409,认不出原样再抛。"""
    conflict = _join_conflict(e)
    if conflict is None:
        raise e
    raise conflict from e


# ── 申请人 ─────────────────────────────────────────────────────────
@router.post("/project-join-requests", response_model=JoinResultOut,
             status_code=status.HTTP_201_CREATED)
async def join_project(
    user: CurrentUser, db: DbSession, body: JoinIn,
) -> JoinResultOut:
    """加入入口(201):可直接加入 → ``joined``;需申请 → ``pending``。"""
    try:
        proj, outcome, _ = await join_or_apply(db, user, body.projectId)
        if outcome == JOINED:
            await notify_admins(
                db, proj, type_="project_join.joined", title="有成员加入了项目",
                body=f"{_name_of(user)} 直接加入了项目「{proj.name}」")
        else:
            await notify_admins(
                db, proj, type_="project_join.pending", title="加入项目申请待审批",
                body=f"{_name_of(user)} 申请加入项目「{proj.name}」")
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        _raise_conflict(e)
    if outcome == JOINED:
        # 本人直接成为成员:与手动添加同一动作入审计(来源记在 detail)
        await _audit(db, user, "project.member_added", proj,
                     {"userId": user.id, "role": ProjectMember.ROLE_USER,
                      "via": "join"})
    return JoinResultOut(projectId=body.projectId, outcome=outcome)


@router.get("/project-join-requests", response_model=list[ProjectJoinRequestOut])
async def my_join_requests(
    user: CurrentUser, db: DbSession,
) -> list[ProjectJoinRequestOut]:
    """我的申请:每个项目只回最新一条(id 最大),按 id 倒序。带行能力位 ——
    待审批的本人申请上 ``withdraw`` 为真。"""
    from ..services import row_caps

    reqs = await my_latest(db, user.id)
    caps = await row_caps.attach(db, user, reqs, "join_request")
    out = []
    for req in reqs:
        proj = await db.get(Project, req.project_id)
        out.append(_request_out(req, proj.name if proj is not None else "",
                                capabilities=JoinRequestCapabilities(
                                    **caps[req.id].capabilities)))
    return out


@router.post("/project-join-requests/{request_id}/withdraw",
             response_model=ProjectJoinRequestOut)
async def withdraw_join_request(
    user: CurrentUser, db: DbSession, request_id: int,
) -> ProjectJoinRequestOut:
    """本人撤回(申请人自操作,不记审计)。"""
    req = await withdraw(db, user, request_id)
    await db.commit()
    await db.refresh(req)
    proj = await db.get(Project, req.project_id)
    return _request_out(req, proj.name if proj is not None else "")


# ── 项目管理员 ─────────────────────────────────────────────────────
async def _load_request(db: AsyncSession, project_id: int, request_id: int,
                        ) -> ProjectJoinRequest:
    """申请须属于路径上的项目;否则与不存在同形(不借申请 id 探测项目)。"""
    req = await db.get(ProjectJoinRequest, request_id)
    if req is None or req.project_id != project_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"join request not found: {request_id}"})
    return req


@router.get("/projects/{project_id}/join-requests",
            response_model=list[JoinRequestApplicantOut])
async def list_join_requests(
    user: CurrentUser, db: DbSession, project_id: int,
) -> list[JoinRequestApplicantOut]:
    """待审批的加入申请,先来先审。门 = ``member.manage``(项目管理员)。每行带
    行能力位(授权体系切片 2b):批准 / 驳回,归档起随扩张档冻结。"""
    from ..services import row_caps

    proj = await require_project(db, user, project_id, "member.manage",
                                 closed=_No_MEMBERS)
    pairs = await pending_of(db, project_id)
    caps = await row_caps.attach(
        db, user, [req for req, _applicant in pairs], "join_request")
    return [JoinRequestApplicantOut(
        **_request_out(req, proj.name, capabilities=JoinRequestCapabilities(
            **caps[req.id].capabilities)).model_dump(),
        userId=applicant.id, username=applicant.username,
        displayName=applicant.display_name or applicant.username)
        for req, applicant in pairs]


@router.post("/projects/{project_id}/join-requests/{request_id}/approve",
             response_model=ProjectJoinRequestOut)
async def approve_join_request(
    user: CurrentUser, db: DbSession, project_id: int, request_id: int,
    body: ApproveIn,
) -> ProjectJoinRequestOut:
    """批准:过门 → 锁项目行(连同申请人的成员行)→ 最后锁申请行 → 锁内
    复查仍是待审批、申请人仍然有效 → 落成员行。后到的并发裁决 409。"""
    proj = await require_project(db, user, project_id, "member.manage",
                                 closed=_No_MEMBERS)
    req = await _load_request(db, project_id, request_id)
    await lock_project_write(db, user, proj, "member.manage",   # P1-7 + P2-8
                             target_user_id=req.user_id)
    role = body.role or ProjectMember.ROLE_USER
    try:
        req = await approve(db, user, proj, req, role=role)
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        _raise_conflict(e)
    await db.refresh(req)
    await _audit(db, user, "project.member_added", proj,
                 {"userId": req.user_id, "role": role, "via": "join_request",
                  "requestId": req.id})
    return _request_out(req, proj.name)


@router.post("/projects/{project_id}/join-requests/{request_id}/reject",
             response_model=ProjectJoinRequestOut)
async def reject_join_request(
    user: CurrentUser, db: DbSession, project_id: int, request_id: int,
    body: RejectIn,
) -> ProjectJoinRequestOut:
    """驳回:门与锁同批准;理由申请人看得到,被驳回的人可以重新申请。"""
    proj = await require_project(db, user, project_id, "member.manage",
                                 closed=_No_MEMBERS)
    req = await _load_request(db, project_id, request_id)
    await lock_project_write(db, user, proj, "member.manage",   # P1-7 + P2-8
                             target_user_id=req.user_id)
    req = await reject(db, user, proj, req, reason=body.reason)
    await db.commit()
    await db.refresh(req)
    await _audit(db, user, "project.join_request_rejected", proj,
                 {"userId": req.user_id, "requestId": req.id,
                  "reason": body.reason})
    return _request_out(req, proj.name)
