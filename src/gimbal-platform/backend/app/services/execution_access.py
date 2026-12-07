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

三个位的上界与行级授权条件登记在 ``authz/row_rules`` 的 ``execution``
(授权体系切片 2b ⑥),与 ``tests/authz_expected.yaml`` 的 ``row_rules`` 段对拍;
这里只做定域,并按域调同一个位的求值(``services/row_caps.bit``):取消 /
删除的上界读原执行所在的项目,个人域读表 C 的「无项目」列,重跑读目标当前
所在的项目。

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
    """发起人本人 —— 行能力位的行事实 ``initiator_self``(读取器在
    ``services/row_caps``,与能力位是同一个定义):令牌 = 发起的那一枚
    (``token_id`` 相同);JWT = ``owner_id`` 本人。``owner_id`` 与
    ``principal_id_snapshot`` 在发起时写入的都是令牌的属主,所以属主经 JWT
    也算发起人(读取与取消对令牌的要求不同是既有规则:读认本人的任意一枚
    个人令牌,取消只认发起的那一枚)。"""
    from .row_caps import fact

    return fact(principal, "execution", "initiator_self", ex)


def _row_condition(principal: Any, ex: Execution, action: str,
                   where: Any, ctx: Any) -> bool:
    """这一位登记的行级授权条件对这条执行的求值(``authz/row_rules`` 的
    ``execution``;今天是「发起人本人,或直接命中上界」)。内置事实
    ``bound_direct``(主体直接命中上界、非经行级管辖)由上界求值给,与
    ``services/row_caps.bit`` 同一个来源。执行这一类不引用表 B 谓词(校验器
    挡着),表 B 那一支走不到。写点与能力位读的是同一条登记。"""
    from ..authz.behaviors import upper
    from ..authz.row_rules import ROW_RULES, eval_cond
    from ..authz.subjects import subject_of
    from .row_caps import fact

    def no_table_b(verb: str) -> bool:
        raise AssertionError(
            f"execution.{action} 的行级授权条件引用了表 B 谓词:{verb}")

    rule = ROW_RULES["execution"][action]
    loaded = {"bound_direct": upper(rule.bound, subject_of(principal), where, ctx)[2]}
    return eval_cond(
        rule.row, table_b=no_table_b, in_public=False,
        fact=lambda name: fact(principal, "execution", name, ex, loaded=loaded))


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
    * 个人域:没有项目上界,读表 C 的「无项目」列(裸的 ``row``),资格全在
      行级授权条件里(取消、删除都是「发起人本人」);删除只认 JWT。不满足 404
      (与不存在同形,不泄露存在性);
    * 项目域:这一位登记的上界(表 C 的 ``execution.cancel`` /
      ``execution.delete``),走 :func:`require_project_write` —— 过门之后立刻
      锁内重验,锁持有到请求的事务结束。行级那一段(``pad ∨ (mem ∧ row)`` 的
      row)是「发起人本人」,行事实在定域时已核对,以 ``row_ok`` 交给门。不可见
      404;可见但无资格 403 ``behavior_forbidden``(统一门的权限步 —— 能看到这
      条执行的人本来就知道它存在);生命周期按各键自己的档(取消收缩、删除
      扩张)。

    上界与行级授权条件读 ``authz/row_rules`` 的 ``execution``(授权体系切片
    2b ⑥),与能力位是同一次登记。``action`` 只认 ``cancel`` / ``delete``;重跑
    端点的判据是目标的当前执行权,不在这里。"""
    assert action in ("cancel", "delete"), action
    from ..authz.behaviors import PERSONAL
    from ..authz.context import AuthzContext
    from ..authz.gates import behavior_forbidden, require_project_write
    from ..authz.row_rules import ROW_RULES
    from ..authz.subjects import subject_of

    scope = await locate_scope(db, ex)
    if scope.domain is ExecutionDomain.PERSONAL:
        where: Any = PERSONAL                # 上界读表 C 的「无项目」列
    elif scope.domain is ExecutionDomain.PROJECT:
        where = scope.project
    else:
        raise _not_found(ex.id)              # 拒绝(定位失败)/ 冻结(删除流程中)
    is_token = getattr(principal, "is_token", False)
    if action == "delete" and is_token:
        raise _not_found(ex.id)              # 删除只认 JWT

    key = ROW_RULES["execution"][action].bound
    who = subject_of(principal)
    ctx = await AuthzContext.load(db, who)
    # 行级授权条件(登记的那一条,写点与能力位同一次求值)
    row_ok = _row_condition(principal, ex, action, where, ctx)
    if scope.domain is ExecutionDomain.PERSONAL:
        if not row_ok:
            raise _not_found(ex.id)
        return

    # 可见性在前(不可见 404,与门的第一步同源);权限步读表 C 的格 + 行事实。
    # 格里行级那一段是「发起人本人」;统一门把「落进行级管辖却不带 row_ok」
    # 视作调用方的编程错误(ValueError),所以权限步在这里先判:不过 403,
    # 核对过的才带 row_ok 交门(锁内重验用的也是这同一个行事实)。
    if not await can_view_project(db, who.id, scope.project):
        raise _not_found(ex.id)
    if not _qualifies(key, who, scope.project, ctx, mine=row_ok):
        raise behavior_forbidden(key)
    await require_project_write(db, principal, scope.project.id, key, row_ok=row_ok)


def _qualifies(key: str, who: Any, project: Project, ctx: Any, *,
               mine: bool) -> bool:
    """权限步的结论(与门读的是表 C 的同一格):直接命中为真;落进行级管辖的
    看行事实(发起人本人);拒绝为假。"""
    from ..authz.behaviors import ProjectScope, row_allowed

    return row_allowed(key, who, ProjectScope(project), ctx, row_ok=mine)


def _bit(principal: Any, ctx: Any, caches: dict, feature: str, ex: Execution,
         where: Any, loaded: dict | None = None) -> bool:
    """按域调行能力位的求值(``services/row_caps.bit``):``where`` 是上界所读
    的项目 —— 个人域、原执行所在的项目,或重跑目标当前所在的项目;为空
    (定位失败、目标已不在)即假。上界与生命周期只看项目,同一项目共用一份
    缓存。"""
    from .row_caps import bit

    if where is None:
        return False
    return bit(principal, "execution", feature, ex, project=where, ctx=ctx,
               loaded=loaded, _cache=caches.setdefault(where, {}))


async def action_capabilities(
    db: AsyncSession, principal: Any, rows: list[Execution],
) -> dict[int, dict[str, bool]]:
    """取消 / 删除 / 重跑三个能力位,列表与详情共用 —— 按域调行能力位的求值
    (上界与行级授权条件登记在 ``authz/row_rules`` 的 ``execution``,与写点是
    同一次登记)。批量:定域、重跑的目标场景与模板及其项目、集成来源的订阅各
    一条 IN 查询;成员角色表、私有空间集合、公共项目 id 走会话缓存,不逐行
    打库。

    * 取消 / 删除:上界读原执行所在的项目(项目域)或表 C 的「无项目」列
      (个人域),不含状态条件 —— 取消还要执行处于可取消的状态(行上的
      ``cancelable``),删除要求终态(端点 409 ``execution_not_terminal``);
    * 重跑:上界 = 发起执行,读**目标当前所在的项目**,不按原执行当初所在的
      项目 —— 场景来源 = 目标场景仍在,对它当前所在的项目有当前执行权,不限
      发起人;集成来源 = 我对模板有一份已确认的订阅,模板仍在;两者都要求
      目标项目 active(扩张动作);其余来源(Suite 编排、入站临时调用)恒假。
      位为真,重跑端点就不会回 403 / 404 —— 之后是端点自己的约束(派发闸);
    * 拒绝(定位失败)与冻结(项目在删除流程中):三位全假。

    调用前各行都已过读权门 —— 不可见的行不会传进来。"""
    from ..authz.behaviors import PERSONAL
    from ..authz.context import AuthzContext
    from ..authz.subjects import USER, subject_of
    from ..models.composer_scenario import ComposerScenario
    from ..models.execution import is_scenario_backed

    if not rows:
        return {}
    who = subject_of(principal)
    ctx = await AuthzContext.load(db, who)
    scopes = await locate_scopes(db, rows)

    targets: dict[str, int | None] = {}     # 场景 id → 当前所在的项目(重跑的目标)
    homes: dict[int, int | None] = {}       # 模板 id → 当前所在的项目
    confirmed: set[int] = set()             # 本人已确认订阅的集成模板
    scen_ids = {e.scenario_id for e in rows
                if e.scenario_id and is_scenario_backed(e.source_type)}
    tpl_ids = {e.template_id for e in rows
               if e.source_type == "integration_subscription"
               and e.template_id is not None}
    if scen_ids:
        targets = dict((await db.execute(
            select(ComposerScenario.scenario_id, ComposerScenario.project_id)
            .where(ComposerScenario.scenario_id.in_(scen_ids))
        )).all())
    if tpl_ids:
        from ..models.integration_task import IntegrationTask

        homes = dict((await db.execute(
            select(IntegrationTask.id, IntegrationTask.project_id)
            .where(IntegrationTask.id.in_(tpl_ids),
                   IntegrationTask.removed_at.is_(None))
        )).all())
        if who.kind == USER:                # 重跑只收 JWT:令牌主体不必查订阅
            from ..models.integration_subscription import IntegrationSubscription

            # 空指纹 = 未确认(0071 起不派发),与重跑端点同一判据
            confirmed = set((await db.execute(
                select(IntegrationSubscription.template_id)
                .where(IntegrationSubscription.template_id.in_(tpl_ids),
                       IntegrationSubscription.holder_id == principal.user.id,
                       IntegrationSubscription.consent_fingerprint != "")
            )).scalars().all())
    wanted = {pid for pid in (*targets.values(), *homes.values())
              if pid is not None}
    projects = ({p.id: p for p in (await db.execute(
        select(Project).where(Project.id.in_(wanted)))).scalars().all()}
                if wanted else {})

    caches: dict[Any, dict] = {}
    out: dict[int, dict[str, bool]] = {}
    nothing = {"target_scenario_exists": False, "subscription_confirmed": False}
    for e in rows:
        scope = scopes[e.id]
        if scope.domain is ExecutionDomain.PERSONAL:
            where: Any = PERSONAL            # 上界读表 C 的「无项目」列
        elif scope.domain is ExecutionDomain.PROJECT:
            where = scope.project
        else:
            out[e.id] = {"cancel": False, "delete": False, "rerun": False}
            continue
        cancel = _bit(principal, ctx, caches, "cancel", e, where)
        delete = _bit(principal, ctx, caches, "delete", e, where)
        if scope.domain is not ExecutionDomain.PROJECT:
            rerun = _bit(principal, ctx, caches, "rerun", e, where, nothing)
        elif e.source_type == "integration_subscription" and e.template_id in homes:
            rerun = _bit(principal, ctx, caches, "rerun", e,
                         projects.get(homes[e.template_id]),
                         dict(nothing, subscription_confirmed=(
                             e.template_id in confirmed)))
        elif e.scenario_id in targets and is_scenario_backed(e.source_type):
            rerun = _bit(principal, ctx, caches, "rerun", e,
                         projects.get(targets[e.scenario_id]),
                         dict(nothing, target_scenario_exists=True))
        else:
            rerun = False
        out[e.id] = {"cancel": cancel, "delete": delete, "rerun": rerun}
    return out
