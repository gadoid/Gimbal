"""普通项目的加入(私有空间与协作项目补全 · 切片 3):申请、直接加入与裁决。

列得出不等于进得去:``GET /projects`` 对非成员只给目录行(名称、描述、
成员数),详情与内容仍按成员关系拒绝。进项目只有两条路,由项目的加入
方式(``Project.join_mode``)决定:

* ``apply``(需申请,默认):落一条待审批申请,项目管理员批准或驳回;
* ``direct``(可直接加入):本人点了就是成员,固定只读成员(``user``)。

**库层是权威**:同一人在同一项目至多一条待审批(部分唯一索引),成员行
主键拦重复加入;应用层的预检只为了给出清楚的回答,拦不住的并发由约束
兜住、映射成同一个 409。

**锁序**(与手动添加成员同一口径):项目行 → 成员行 → 申请行。申请行
永远最后锁;撤回只锁申请行。加入入口在项目门之外(申请人还不是成员,
过不了可见性门),自己锁项目行,锁内读当时的加入方式 —— 改设置与加入
并发时,以加锁那一刻的设置为准。

成员写全部先锁项目行,所以批准 × 批准、重复提交、直接加入 × 手动添加
同一人、批准 × 手动添加,两两串行;撤回只持申请行,批准拿到项目行后
在申请行上等它。每种的终态都是某个合法串行顺序的结果。

本模块的函数都不提交,事务归路由。
"""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.grants import ADD, PROJECT_ROLE, MemberFacts, employed, grant_permits
from ..models.project import Project, ProjectMember
from ..models.project_join_request import ProjectJoinRequest
from ..models.user import User
from . import notifications as notify_svc
from .project_promotion import project_admin_ids

#: 加入入口的两种结果:直接成了成员 / 已提交申请
JOINED = "joined"
PENDING = "pending"

#: 项目角色在通知文案里的叫法(批准、手动添加、改角色三处通知当事人时
#: 共用;与可授角色同一组取值,新增角色时这里要跟着补)。与界面同一口径
#: (称谓单点,授权体系切片 2c):``member`` 界面上叫「开发者」,通知里
#: 原先叫「成员」—— 同一个角色两个词,后端这一半随收尾片统一(台账 §3.83)
ROLE_LABELS = {
    ProjectMember.ROLE_ADMIN: "项目管理员",
    ProjectMember.ROLE_MEMBER: "开发者",
    ProjectMember.ROLE_USER: "只读成员",
}


def _not_found(request_id: int) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found", "message": f"join request not found: {request_id}"})


def _assert_pending(req: ProjectJoinRequest) -> None:
    """锁内复查:只有待审批的申请还能转换。并发裁决里后到的一方在这里
    被挡下(它等前一方的事务结束后才拿到行锁,读到的是前一方写的结果)。"""
    if req.status != ProjectJoinRequest.STATUS_PENDING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "not_pending",
                    "message": f"申请当前状态 {req.status},"
                               "只有待审批的申请可以这样处理"})


async def supersede_pending(
    db: AsyncSession, project_id: int, user_id: int, *, actor_id: int,
) -> int:
    """把这个人在这个项目的待审批申请关闭为 ``superseded``(本人已经由
    别的路成了成员)。调用方须已持有项目行锁 —— 申请行永远最后锁。
    返回关闭的条数。"""
    res = await db.execute(
        update(ProjectJoinRequest)
        .where(ProjectJoinRequest.project_id == project_id,
               ProjectJoinRequest.user_id == user_id,
               ProjectJoinRequest.status == ProjectJoinRequest.STATUS_PENDING)
        .values(status=ProjectJoinRequest.STATUS_SUPERSEDED,
                decided_by=actor_id, decided_at=datetime.now(UTC))
        .execution_options(synchronize_session=False))
    return res.rowcount or 0


#: 项目进入删除流程时,待审批申请的收口理由(申请人看得到)
DISPOSAL_REASON = "项目已进入删除流程"


async def close_pending_for_disposal(db: AsyncSession, proj: Project) -> int:
    """项目进入删除流程:它的待审批加入申请全部关闭为 ``rejected``,理由
    写明原因、没有裁决人,申请人各收一条通知(行为稿 H6 的另一半 ——
    此前申请一直挂到项目管理员裁决时才 409)。项目后来被恢复,申请人
    看到的就是「上次申请被驳回 + 这条理由」,可以重新申请。

    调用方已持有项目行锁 —— 申请行永远最后动,与批准 / 驳回串行:后到的
    一方在锁内复查被挡下。返回关闭的条数。不提交;通知行与关闭同生共死。"""
    rows = list((await db.execute(
        select(ProjectJoinRequest)
        .where(ProjectJoinRequest.project_id == proj.id,
               ProjectJoinRequest.status == ProjectJoinRequest.STATUS_PENDING)
        .order_by(ProjectJoinRequest.id))).scalars().all())
    for req in rows:
        req.status = ProjectJoinRequest.STATUS_REJECTED
        req.reason = DISPOSAL_REASON
        req.decided_by = None
        req.decided_at = datetime.now(UTC)
        await notify_svc.create_notification(
            db, user_id=req.user_id, type_="project_join.rejected",
            title="加入项目申请已关闭",
            body=f"项目「{proj.name}」已进入删除流程,你的加入申请已关闭",
            link="/projects", payload={"requestId": req.id}, commit=False)
    return len(rows)


async def join_or_apply(
    db: AsyncSession, user: User, project_id: int,
) -> tuple[Project, str, ProjectJoinRequest | None]:
    """加入入口(项目门之外):锁项目行,锁内读当时的加入方式。

    可直接加入 → 落成员行(只读成员),本人的待审批申请一并关闭;需申请
    → 落一条待审批申请。顺序:系统账号 → 不存在 / 不是普通项目(同形的
    404)→ 不是进行中(409)→ 已是成员(409)。返回 (项目, 结果, 申请)。
    不提交。"""
    if user.is_system:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "系统账号不能加入项目"})
    proj = await db.get(Project, project_id)
    if proj is None or proj.kind != Project.KIND_NORMAL:
        # kind 创建后不可变:不是普通项目的行不落锁,直接按不存在回答
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"project not found: {project_id}"})
    await db.refresh(proj, with_for_update=True)     # 锁内重读状态与加入方式
    if proj.status != Project.STATUS_ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "project_not_active",
                    "message": f"项目状态为 {proj.status},只有进行中的项目可以加入"})
    if await db.get(ProjectMember, (project_id, user.id)) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "member_exists", "message": "你已经是这个项目的成员"})
    if proj.join_mode == Project.JOIN_DIRECT:
        db.add(ProjectMember(project_id=project_id, user_id=user.id,
                             role=ProjectMember.ROLE_USER, added_by=user.id))
        await supersede_pending(db, project_id, user.id, actor_id=user.id)
        return proj, JOINED, None
    req = ProjectJoinRequest(project_id=project_id, user_id=user.id)
    db.add(req)
    await db.flush()                # 申请 id 入库,通知与返回体用
    return proj, PENDING, req


async def approve(
    db: AsyncSession, actor: User, proj: Project, req: ProjectJoinRequest, *,
    role: str,
) -> ProjectJoinRequest:
    """批准:调用方已过 ``member.manage`` 门并持有项目行锁(连同申请人的
    成员行)。这里最后锁申请行、锁内复查申请人仍然有效,再落成员行。"""
    await db.refresh(req, with_for_update=True)      # 申请行永远最后锁
    _assert_pending(req)
    applicant = await db.get(User, req.user_id)
    # 授予资格读表 D「项目角色 · 新增」(授权体系切片 2a):批准是一条加成员的
    # 路,与手动添加同一条规则 —— 在职 ∧ 非系统
    if not grant_permits(PROJECT_ROLE, ADD,
                         MemberFacts(role=role, employed=employed(applicant))):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "member_invalid",
                    "message": "申请人已停用、已删除或是系统账号,"
                               "不能批准为成员;可以驳回这条申请"})
    if await db.get(ProjectMember, (proj.id, req.user_id)) is not None:
        # 防御:成了成员的人不会再有待审批申请(三条加成员的路都关闭它)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "member_exists",
                    "message": "申请人已经是这个项目的成员"})
    req.status = ProjectJoinRequest.STATUS_APPROVED
    req.role = role
    req.decided_by = actor.id
    req.decided_at = datetime.now(UTC)
    db.add(ProjectMember(project_id=proj.id, user_id=req.user_id,
                         role=role, added_by=actor.id))
    await notify_svc.create_notification(
        db, user_id=req.user_id, type_="project_join.approved",
        title="加入项目申请已批准",
        body=f"你已成为项目「{proj.name}」的{ROLE_LABELS[role]}",
        link=f"/projects/{proj.id}", payload={"requestId": req.id}, commit=False)
    return req


async def reject(
    db: AsyncSession, actor: User, proj: Project, req: ProjectJoinRequest, *,
    reason: str,
) -> ProjectJoinRequest:
    """驳回:门与锁同批准。理由申请人看得到;被驳回的人可以重新申请。"""
    await db.refresh(req, with_for_update=True)      # 申请行永远最后锁
    _assert_pending(req)
    req.status = ProjectJoinRequest.STATUS_REJECTED
    req.reason = reason
    req.decided_by = actor.id
    req.decided_at = datetime.now(UTC)
    await notify_svc.create_notification(
        db, user_id=req.user_id, type_="project_join.rejected",
        title="加入项目申请被驳回",
        body=f"项目「{proj.name}」驳回了你的加入申请"
             + (f":{reason}" if reason else ""),
        link="/projects", payload={"requestId": req.id}, commit=False)
    return req


async def withdraw(db: AsyncSession, user: User, request_id: int) -> ProjectJoinRequest:
    """本人撤回:行事实(申请人本人),不看项目 —— 被归档、被移出项目后
    仍可撤回。不是本人的申请与不存在同形。只锁申请行。"""
    req = await db.get(ProjectJoinRequest, request_id)
    if req is None or req.user_id != user.id:
        raise _not_found(request_id)
    await db.refresh(req, with_for_update=True)
    _assert_pending(req)
    req.status = ProjectJoinRequest.STATUS_WITHDRAWN
    req.decided_by = user.id
    req.decided_at = datetime.now(UTC)
    return req


async def notify_admins(
    db: AsyncSession, proj: Project, *, type_: str, title: str, body: str,
) -> None:
    """给项目管理员各发一份(与加入审批的通知同一写法:同事务、不提交)。
    没有项目管理员时静默 —— 加入本身照常成功。"""
    for uid in await project_admin_ids(db, proj.id):
        await notify_svc.create_notification(
            db, user_id=uid, type_=type_, title=title, body=body,
            link=f"/projects/{proj.id}?tab=members", commit=False)


async def my_latest(db: AsyncSession, user_id: int) -> list[ProjectJoinRequest]:
    """「我的申请」:每个项目只取最新一条(id 最大),按 id 倒序 ——
    重新申请后不再显示旧的驳回理由。"""
    latest = (
        select(func.max(ProjectJoinRequest.id))
        .where(ProjectJoinRequest.user_id == user_id)
        .group_by(ProjectJoinRequest.project_id))
    return list((await db.execute(
        select(ProjectJoinRequest)
        .where(ProjectJoinRequest.id.in_(latest))
        .order_by(ProjectJoinRequest.id.desc()))).scalars().all())


async def pending_of(
    db: AsyncSession, project_id: int,
) -> list[tuple[ProjectJoinRequest, User]]:
    """项目里待审批的申请,先来先审(id 升序),连同申请人。"""
    return list((await db.execute(
        select(ProjectJoinRequest, User)
        .join(User, User.id == ProjectJoinRequest.user_id)
        .where(ProjectJoinRequest.project_id == project_id,
               ProjectJoinRequest.status == ProjectJoinRequest.STATUS_PENDING)
        .order_by(ProjectJoinRequest.id))).all())
