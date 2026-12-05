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

执行记录的三个动作(授权体系实现方案 §4.6,切片 1g-③):取消 / 删除 / 重跑
的资格由后端求值,随列表行与详情下发能力位 ``capabilities``,前端不再自己
按发起人或状态推断。**先定域,再求值**:

* 个人域(ad_hoc):没有项目,也就没有项目上界与项目生命周期 —— 取消 =
  发起人本人或发起的那枚令牌;删除 = 发起人本人(端点只认 JWT);重跑不支持。
* 项目域:表 C 的 ``execution.cancel`` / ``execution.delete`` —— 私有空间
  属主;普通项目 = 项目管理员 ∨(成员 ∧ 发起人本人)(D5);生命周期各按
  自己的档(取消收缩、删除扩张)。
* 拒绝(定位失败:项目已物理删除 / 同数字 ID 重建 / 缺键)与冻结(项目在
  删除流程中):读、取消、删除、重跑一律拒绝 —— 此前取消与删除只看属主,
  发起人对这两类执行仍能操作(B17)。

状态类的资源约束不进能力位:取消还要执行处于可取消的状态(行上的
``cancelable``),删除要求终态(端点 409 ``execution_not_terminal``)。
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..models.execution import SOURCE_ADHOC, Execution
from ..models.project import Project, ProjectMember
from .project_access import can_view_project

# §13.2 生命周期门:active/archived 按当前权限可读;deleting /
# delete_failed / 物理删除(双键无匹配行)一律拒绝。
READABLE_PROJECT_STATUSES = (Project.STATUS_ACTIVE, Project.STATUS_ARCHIVED)
_CLOSING = (Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED)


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


# ── 定域与三个动作(授权体系实现方案 §4.6,切片 1g-③)────────────────

class ExecutionDomain(str, Enum):
    PERSONAL = "personal"    # ad_hoc:没有项目,没有项目上界与项目生命周期
    PROJECT = "project"      # 双键定位到存活项目:该项目的格与生命周期
    REFUSED = "refused"      # 定位失败:项目已物理删除 / 同数字 ID 重建 / 缺键
    FROZEN = "frozen"        # 定位成功,项目在删除流程中:读与动作一律拒绝


@dataclass(frozen=True)
class ExecutionScope:
    domain: ExecutionDomain
    project: Project | None = None    # 仅 PROJECT / FROZEN 有


def scope_of(ex: Execution, project: Project | None) -> ExecutionScope:
    """定域是纯函数(执行行 + 双键定位到的项目行)。``project`` 为空既可能是
    临时调用,也可能是定位失败 —— 按 ``source_type`` 分流,不把空项目一律当
    个人域。ad_hoc 却带项目键的行库约束不允许存在,真出现了按定位失败拒。"""
    if ex.source_type == SOURCE_ADHOC:
        keyed = (ex.project_id_snapshot is not None
                 or ex.project_uid_snapshot is not None)
        return ExecutionScope(
            ExecutionDomain.REFUSED if keyed else ExecutionDomain.PERSONAL)
    if project is None:
        return ExecutionScope(ExecutionDomain.REFUSED)
    if project.status in _CLOSING:
        return ExecutionScope(ExecutionDomain.FROZEN, project)
    return ExecutionScope(ExecutionDomain.PROJECT, project)


async def locate_scope(db: AsyncSession, ex: Execution) -> ExecutionScope:
    return scope_of(ex, await locate_project(db, ex))


async def locate_scopes(
    db: AsyncSession, rows: list[Execution],
) -> dict[int, ExecutionScope]:
    """批量定域(一条 IN 查询,不逐行打库);单行的 :func:`locate_scope` 同口径。"""
    ids = {e.project_id_snapshot for e in rows
           if e.project_id_snapshot is not None}
    projects = ({p.id: p for p in (await db.execute(
        select(Project).where(Project.id.in_(ids)))).scalars().all()}
                if ids else {})
    out: dict[int, ExecutionScope] = {}
    for e in rows:
        hit = projects.get(e.project_id_snapshot) \
            if e.project_id_snapshot is not None else None
        if hit is not None and hit.project_uid != e.project_uid_snapshot:
            hit = None                         # 同数字 ID 重建后的旧快照
        out[e.id] = scope_of(e, hit)
    return out


def initiated_by(principal: Any, ex: Execution) -> bool:
    """发起人本人:令牌 = 发起的那一枚(``token_id`` 相同);JWT = ``owner_id``
    本人。``owner_id`` 与 ``principal_id_snapshot`` 在发起时写入的都是令牌的
    属主,所以属主经 JWT 也算发起人(读取与取消对令牌的要求不同是既有规则:
    读认本人的任意一枚个人令牌,取消只认发起的那一枚)。"""
    if getattr(principal, "is_token", False):
        return ex.token_id is not None and ex.token_id == principal.token_id
    return ex.owner_id is not None and ex.owner_id == principal.user.id


def _not_found(execution_id: int) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        detail=f"execution not found: {execution_id}")


async def require_execution_action(
    db: AsyncSession, principal: Any, ex: Execution, action: str,
) -> None:
    """取消 / 删除端点的入口(写点):先定域,再按域判。

    * 拒绝(定位失败)与冻结(项目在删除流程中):一律 404 —— 此前取消与删除
      没有这道前置门,发起人对这两类执行仍能操作(B17);
    * 个人域:取消 = 发起人本人或发起的那枚令牌;删除 = 发起人本人(只认
      JWT)。不满足 404(与不存在同形,不泄露存在性);
    * 项目域:表 C 的 ``execution.cancel`` / ``execution.delete``,走
      :func:`require_project_write` —— 过门之后立刻锁内重验,锁持有到请求的
      事务结束。行级那一段(``pad ∨ (mem ∧ row)`` 的 row)是「发起人本人」,
      行事实在定域时已核对,以 ``row_ok`` 交给门。不可见 404;可见但无资格
      403 ``behavior_forbidden``(统一门的权限步 —— 能看到这条执行的人本来
      就知道它存在);生命周期按各键自己的档(取消收缩、删除扩张)。

    ``action`` 只认 ``cancel`` / ``delete``;重跑端点的判据是目标场景的当前
    执行权,不在这里。"""
    assert action in ("cancel", "delete"), action
    scope = await locate_scope(db, ex)
    is_token = getattr(principal, "is_token", False)
    mine = initiated_by(principal, ex)
    if scope.domain is ExecutionDomain.PERSONAL:
        if not mine or (action == "delete" and is_token):
            raise _not_found(ex.id)
        return
    if scope.domain is not ExecutionDomain.PROJECT:
        raise _not_found(ex.id)
    if action == "delete" and is_token:
        raise _not_found(ex.id)                # 删除只认 JWT

    from ..authz.context import AuthzContext
    from ..authz.gates import behavior_forbidden, require_project_write
    from ..authz.subjects import subject_of

    key = f"execution.{action}"
    who = subject_of(principal)
    ctx = await AuthzContext.load(db, who)
    # 可见性在前(不可见 404,与门的第一步同源);权限步读表 C 的格 + 行事实。
    # 格里行级那一段是「发起人本人」;统一门把「落进行级管辖却不带 row_ok」
    # 视作调用方的编程错误(ValueError),所以权限步在这里先判:不过 403,
    # 核对过的才带 row_ok 交门(锁内重验用的也是这同一个行事实)。
    if not await can_view_project(db, who.id, scope.project):
        raise _not_found(ex.id)
    if not _qualifies(key, who, scope.project, ctx, mine=mine):
        raise behavior_forbidden(key)
    await require_project_write(db, principal, scope.project.id, key, row_ok=mine)


def _qualifies(key: str, who: Any, project: Project, ctx: Any, *,
               mine: bool) -> bool:
    """权限步的结论(与门读的是表 C 的同一格):直接命中为真;落进行级管辖的
    看行事实(发起人本人);拒绝为假。写点与能力位共用。"""
    from ..authz.behaviors import ProjectScope, row_allowed

    return row_allowed(key, who, ProjectScope(project), ctx, row_ok=mine)


def _granted(key: str, who: Any, project: Project, ctx: Any, *, mine: bool) -> bool:
    """权限步 + 生命周期:与 :func:`require_execution_action` 走的是同一份登记,
    同一个顺序(权限不通过在前,冻结在后)。"""
    from ..authz.behaviors import frozen

    return _qualifies(key, who, project, ctx, mine=mine) \
        and not frozen(key, project.status)


def _expanding(project: Project) -> bool:
    """重跑是扩张动作(§3.5:发起执行、预检、重跑 —— 仅 active):目标项目不在
    active,位为假。场景来源看目标场景当前所在的项目,集成来源看模板所在的项目。"""
    return project.status == Project.STATUS_ACTIVE


async def action_capabilities(
    db: AsyncSession, principal: Any, rows: list[Execution],
) -> dict[int, dict[str, bool]]:
    """取消 / 删除 / 重跑三个能力位,列表与详情共用(批量:定域、重跑的目标
    场景与其项目、集成来源的订阅各一条 IN 查询;成员角色表、私有空间集合、
    公共项目 id 走会话缓存,不逐行打库)。

    * 取消 / 删除::func:`require_execution_action` 的资格,不含生命周期之外
      的状态条件 —— 取消还要执行处于可取消的状态(行上的 ``cancelable``),
      删除要求终态(端点 409 ``execution_not_terminal``);
    * 重跑(场景来源):历史可读 ∧ 目标场景仍在 ∧ 对它有当前执行权(私有空间
      属主 ∨ 普通项目成员,与 ``can_run_scenario`` 同口径)∧ 目标项目 active,
      不限发起人;集成来源:订阅持有人本人 ∧ 已确认 ∧ 模板仍在;两者都要求
      项目 active(扩张动作);其余来源(Suite 编排、入站临时调用)恒假。
      位为真,重跑端点就不会回 403 / 404 —— 之后是端点自己的约束(派发闸)。
      令牌主体不经重跑端点,三位里它恒假。

    调用前各行都已过读权门 —— 不可见的行不会传进来。"""
    from ..authz.context import AuthzContext
    from ..authz.subjects import USER, subject_of
    from ..models.composer_scenario import ComposerScenario
    from ..models.execution import is_scenario_backed

    if not rows:
        return {}
    who = subject_of(principal)
    ctx = await AuthzContext.load(db, who)
    is_token = who.kind != USER
    uid = principal.user.id
    scopes = await locate_scopes(db, rows)

    runnable: set[int] = set()                 # 可发起执行的项目:active ∧ 属主 / 成员
    targets: dict[str, int] = {}               # 场景 id → 归属项目 id(重跑的目标)
    confirmed: set[int] = set()                # 本人已确认订阅的集成模板
    if not is_token:
        scen_ids = {e.scenario_id for e in rows
                    if e.scenario_id and is_scenario_backed(e.source_type)}
        if scen_ids:
            targets = dict((await db.execute(
                select(ComposerScenario.scenario_id, ComposerScenario.project_id)
                .where(ComposerScenario.scenario_id.in_(scen_ids))
            )).all())
        projects = (await db.execute(
            select(Project).where(Project.id.in_(set(targets.values())))
        )).scalars().all() if targets else []
        runnable = {p.id for p in projects
                    if _expanding(p)
                    and (p.id in ctx.private_project_ids
                         or p.id in ctx.project_roles)}
        tpl_ids = {e.template_id for e in rows
                   if e.source_type == "integration_subscription"
                   and e.template_id is not None}
        if tpl_ids:
            from ..models.integration_subscription import IntegrationSubscription
            from ..models.integration_task import IntegrationTask

            confirmed = set((await db.execute(
                select(IntegrationSubscription.template_id)
                .join(IntegrationTask,
                      IntegrationTask.id == IntegrationSubscription.template_id)
                .where(IntegrationSubscription.template_id.in_(tpl_ids),
                       IntegrationSubscription.holder_id == uid,
                       # 空指纹 = 未确认(0071 起不派发),与重跑端点同一判据
                       IntegrationSubscription.consent_fingerprint != "",
                       IntegrationTask.removed_at.is_(None)))).scalars().all())

    out: dict[int, dict[str, bool]] = {}
    for e in rows:
        scope = scopes[e.id]
        mine = initiated_by(principal, e)
        cancel = delete = rerun = False
        if scope.domain is ExecutionDomain.PERSONAL:
            cancel = mine
            delete = mine and not is_token
        elif scope.domain is ExecutionDomain.PROJECT:
            cancel = _granted("execution.cancel", who, scope.project, ctx, mine=mine)
            delete = not is_token and _granted(
                "execution.delete", who, scope.project, ctx, mine=mine)
            if not is_token:
                if e.source_type == "integration_subscription":
                    rerun = e.template_id in confirmed and _expanding(scope.project)
                elif e.scenario_id and is_scenario_backed(e.source_type):
                    rerun = targets.get(e.scenario_id) in runnable
        out[e.id] = {"cancel": cancel, "delete": delete, "rerun": rerun}
    return out
