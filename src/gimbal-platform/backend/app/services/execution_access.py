"""执行历史读取门(UPC M3 切片 3C / AC-53,冻结设计 §13.2 + D12)。

单行判定与 SQL 谓词此前分居 ``core/deps.can_view_execution`` 与
``routers/executions.list_executions``;本模块把两套收敛为一处:

* **前置门(先于一切读权)**:按 0073 双键定位项目 ——
  ``project_uid_snapshot = projects.project_uid AND
  project_id_snapshot = projects.id``。两键在库里已无匹配项目行
  (物理删除/同数字 ID 重建)→ 拒绝;项目状态非 active/archived
  (deleting / delete_failed)→ 拒绝。
* **当前主体读权**:§13.2 —— 原执行人、原所有者及原成员身份
  **均不单独赋权**;JWT 按项目当前可见性(private 属主 ∨ normal
  成员 ∨ public),令牌按「本令牌发起 ∧ 属主当前读权」(个人令牌)
  或「本令牌发起 ∧ 边界内」(项目令牌)。
* **ad_hoc 例外**(唯一无项目来源):以 ``principal_id_snapshot``
  定位,当前主体为本人(JWT)或本人个人令牌时可读,其余拒绝。
* **缺键 fail-closed**:0073 约束下非 ad_hoc 行落库即带双键,
  缺键行(直写/理论态)一律拒绝 —— 只在单元测试验证,不作真实
  PG 集成 fixture。

列表、计数、summary、聚合用 :func:`visible_executions_clause`
(与单行判定同口径);detail/rows/events/report/下载/日志/SSE/
rerun 用 :func:`can_view_execution`。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..models.execution import SOURCE_ADHOC, Execution
from ..models.project import Project, ProjectMember
from .project_access import can_view_project

# §13.2 生命周期门:active/archived 按当前权限可读;deleting /
# delete_failed / 物理删除(双键无匹配行)一律拒绝。
READABLE_PROJECT_STATUSES = (Project.STATUS_ACTIVE, Project.STATUS_ARCHIVED)


def _project_right_clause(viewer_id: int) -> ColumnElement[bool]:
    """viewer 在项目上的当前读权谓词(与 can_view_project 同口径)。"""
    my_memberships = select(ProjectMember.project_id).where(
        ProjectMember.user_id == viewer_id)
    return or_(
        and_(Project.kind == Project.KIND_PRIVATE,
             Project.owner_id == viewer_id),
        Project.id.in_(my_memberships),
        Project.kind == Project.KIND_PUBLIC,
    )


def readable_project_exists_clause(viewer_id: int) -> ColumnElement[bool]:
    """「执行行挂在 viewer 当前可读的存活项目上」EXISTS 谓词。

    双键定位 + 生命周期门 + 当前读权,一条 SQL;列表/计数/summary/
    聚合(Suite 三视图、失败链)共用 —— 聚合不得借 OWNER 旁路绕门。
    """
    return exists(select(1).where(and_(
        Project.id == Execution.project_id_snapshot,
        Project.project_uid == Execution.project_uid_snapshot,
        Project.status.in_(READABLE_PROJECT_STATUSES),
        _project_right_clause(viewer_id),
    )))


def visible_executions_clause(principal: Any) -> ColumnElement[bool]:
    """执行可见性 SQL 谓词(单点;list / 计数 / 聚合与单行判定同口径)。

    * JWT:ad_hoc 本人 ∨ 挂在当前可读的存活项目上;
    * 个人令牌:同 JWT 的 ad_hoc 本人腿(本人个人令牌可读)∨
      本令牌发起 ∧ 属主当前读权(撤权令牌连带失读);
    * 项目令牌:本令牌发起 ∧ 边界内(行所在项目 = 令牌项目)∧ 门。
    """
    if getattr(principal, "is_token", False):
        tok = principal.token
        from .access_token import is_project_token
        if is_project_token(tok):
            return and_(
                Execution.token_id == tok.id,
                exists(select(1).where(and_(
                    Project.id == Execution.project_id_snapshot,
                    Project.project_uid == Execution.project_uid_snapshot,
                    Project.status.in_(READABLE_PROJECT_STATUSES),
                    Project.id == tok.project_id,
                ))))
        viewer = principal.user.id
        return or_(
            and_(Execution.source_type == SOURCE_ADHOC,
                 Execution.principal_id_snapshot == viewer),
            and_(Execution.token_id == tok.id,
                 readable_project_exists_clause(viewer)),
        )
    viewer = principal.user.id
    return or_(
        and_(Execution.source_type == SOURCE_ADHOC,
             Execution.principal_id_snapshot == viewer),
        readable_project_exists_clause(viewer),
    )


async def locate_project(db: AsyncSession, ex: Execution) -> Project | None:
    """双键定位执行所属的**当前**项目行;无匹配(物理删除/同数字
    ID 重建后的旧快照)→ None。"""
    if ex.project_id_snapshot is None or ex.project_uid_snapshot is None:
        return None
    return (await db.execute(
        select(Project).where(
            Project.id == ex.project_id_snapshot,
            Project.project_uid == ex.project_uid_snapshot,
        ))).scalar_one_or_none()


async def can_view_execution(principal: Any, ex: Execution,
                             db: AsyncSession) -> bool:
    """单行读权判定(§13.2 全矩阵;detail/rows/events/report/下载/
    日志/SSE/rerun 的历史读权腿)。"""
    from .access_token import PERSONAL_KIND, is_project_token

    if ex.source_type == SOURCE_ADHOC:
        # ad_hoc:无项目,以 principal_id_snapshot 定位 —— 本人或本人
        # 个人令牌可读;项目令牌(JWT 亦然)之外的其余主体拒绝。
        if getattr(principal, "is_token", False):
            return (principal.token.kind == PERSONAL_KIND
                    and principal.user.id == ex.principal_id_snapshot)
        return principal.user.id == ex.principal_id_snapshot

    # 缺键 fail-closed:0073 约束下非 ad_hoc 行必带双键;缺键行只可能
    # 出现在直写/理论态,一律拒绝(单元测试钉住,不作 PG fixture)。
    proj = await locate_project(db, ex)
    if proj is None or proj.status not in READABLE_PROJECT_STATUSES:
        return False
    if getattr(principal, "is_token", False):
        # Token 匹配也须经过前置门(D12):本令牌发起 ∧ 门通过;
        # 个人令牌随属主当前读权(撤权即失读),项目令牌按边界。
        if ex.token_id != principal.token_id:
            return False
        if is_project_token(principal.token):
            return proj.id == principal.token.project_id
        return await can_view_project(db, principal.user.id, proj)
    return await can_view_project(db, principal.user.id, proj)
