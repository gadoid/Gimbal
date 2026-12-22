"""project_disposal — 项目删除状态机(计划 §切片 4;设计 §13.1)。

外部状态 = ``projects.status``(active / archived / deleting /
delete_failed;DeleteFailed = 封闭可重试);内部管线 = 三步进度行
(``project_disposal_steps``,写入纪律见模型 docstring):

1. **quiesce(Quiescing)**:撤权(普通项目成员行删除;deleting 非
   active,活跃-admin 不变量不再适用)+ 停调度(项目模板的订阅按
   ``project_deleting`` 暂停、清 due —— 新写入点已在订阅模型
   docstring 登记)+ outbox 通知行(稳定键)同事务;提交后经**统一
   取消入口**处置运行任务(§13.1:Quiescing 撤权、停止调度并处置
   运行任务)。
2. **dispose(Disposing)**:先按实态对账名下非终态 Execution(§13.2
   双键)—— 有则该步转 DeleteFailed、提交后再请求一轮取消、收口后
   重试;无则同事务停订阅(删订阅行)、清秘密引用(项目凭证池行)与
   容器配置(项目执行配置行、项目层 carry 行)、处置 0075 Token(RESTRICT,
   strict 审计)+ 进度行 + 严格审计。
3. **verify(Verifying)**:依赖清零核实(内容/台账/订阅/令牌/凭证/
   成员/非终态执行,事实源 = 实态)后同事务物理删除(管线行随项目
   清零);``project.deleted`` 主审计维持 M2 提交后语义。

恢复(advance)一律**以实际系统状态对账**,进度行只做断点定位与
退避记账 —— 避免重复删除或撤权;外部副作用(取消入口、webhook
发送)不可假定事务可回滚,重复执行无害(取消位幂等、订阅暂停幂等、
删除按存在性判定)。通知稳定键 ``(projectId, step, 对象标识)`` 随
outbox 行下发,``deliveryId`` = 行 id 重发不变,接收方去重;无去重
能力的接收方以可查询通道(GET /projects/{id} 外部状态)对账,
平台侧限制登记实施台账。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from loguru import logger
from sqlalchemy import delete as sa_delete
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..core.db import AsyncSession
from ..models.access_token import AccessToken
from ..models.auth_account import AuthAccount
from ..models.carry_binding import CarryGlobalDefault, CarryServiceBinding
from ..models.exec_config import ExecConfig
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from ..models.project import Project, ProjectMember
from ..models.project_disposal import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_PENDING,
    STEP_DISPOSE,
    STEP_QUIESCE,
    STEP_VERIFY,
    STEPS,
    ProjectDisposalStep,
)
from . import access_token as at

# 删除通知事件(webhook 契约增量,登记实施台账)
EVENT_DISPOSAL = "project.disposal"

# 指数退避(重试记账;事实对账不读它):30s 起,封顶 30min,不限次数
_BACKOFF_BASE_S = 30
_BACKOFF_CAP_S = 30 * 60

# 步骤函数返回标记(advance 内部协议)
_DONE = "done"
_FAILED = "failed"
_GONE = "gone"
_IDLE = "idle"
_BACKOFF_WAIT = "backoff"


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(
        _BACKOFF_CAP_S, _BACKOFF_BASE_S * (2 ** min(attempts, 8))))


# ── 入口(DELETE 路由事务内调用)────────────────────────────────


async def default_replacement_id(db: AsyncSession, proj: Project) -> int | None:
    """默认位可以切到哪个空间:同主另一**活跃**、非默认的私有空间里 id
    最小的(最早创建优先,确定性 —— 归档空间不可为默认,与 set-default
    同闸)。只读;转移端点用它先判「有没有接替」再动任何行。"""
    return (await db.execute(
        select(Project.id).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == proj.owner_id,
            Project.id != proj.id,
            Project.status == Project.STATUS_ACTIVE,
            Project.is_default.is_(False))
        .order_by(Project.id).limit(1))).scalar_one_or_none()


async def switch_default_away(db: AsyncSession, proj: Project,
                              actor: Any, *, reason: str = "project_delete"
                              ) -> Project | None:
    """默认私有空间让位前置(§13.1:先原子切换默认项):把默认位切到
    同主另一活跃私有空间(接替者怎么选见 :func:`default_replacement_id`)。
    原子换序与 ``uq_projects_private_default`` 部分唯一索引同 AC-01:
    先清旧、后置新,同一事务。

    两步之间显式 flush:索引即时校验,而同一批 flush 里两行的 UPDATE
    先后由 ORM 的脏集合迭代序决定(不是主键序)—— 接替空间的 id 可能
    比正在让位的默认空间小(先建空间、后切默认),靠迭代序会撞唯一索引。

    ``reason`` 写进审计(删除前置 = ``project_delete``;私有空间转移 =
    ``space_transfer``)。返回接替空间;无可接替(§4 每非系统用户须恰一
    默认,唯一空间不可自证接替)返回 None,调用方 409 ``default_space_
    protected``。切换审计随入口事务 strict 落账(调用方 commit)。"""
    from .project_space import get_default_private_project
    cand_id = await default_replacement_id(db, proj)
    if cand_id is None:
        return None
    old = await get_default_private_project(db, proj.owner_id)
    if old is not None:
        old.is_default = False       # 先清旧(即时唯一索引,序敏感)
        await db.flush()
    target = await db.get(Project, cand_id)
    target.is_default = True
    from ..models.permission import AuditLog  # 函数内取:测试注入面一致
    db.add(AuditLog(
        actor_id=actor.id,
        actor_name=actor.display_name or actor.username,
        action="project.default_switched", resource_type="project",
        resource_id=str(target.id),
        detail={"fromProjectId": proj.id, "toProjectId": target.id,
                "reason": reason}))
    return target


async def start_disposal(db: AsyncSession, actor: Any,
                         proj: Project) -> None:
    """入口事务段:外部状态 → deleting + 待审批加入申请关闭 + 三步 pending
    进度行(**幂等插入**)+ 严格审计(直接 ``db.add`` + flush,失败上抛整笔
    回滚 —— 与 0075 处置审计同纪律)。调用方已过门(可见性/管理/内容闸)、
    行锁、默认私有空间原子切换与历史台账行收口;调用方 commit。"""
    from ..models.permission import AuditLog  # 函数内取:测试注入面一致
    proj.status = Project.STATUS_DELETING
    # H6 的另一半(行为稿;台账 §3.83 ②):项目进入删除流程,待审批的
    # 加入申请随之关闭并通知申请人 —— 此前一直挂到管理员裁决时才 409。
    # 只有普通项目有加入申请
    from .project_join import close_pending_for_disposal
    closed = (await close_pending_for_disposal(db, proj)
              if proj.kind == Project.KIND_NORMAL else 0)
    # H5+C11(实现评审): 进度行改幂等插入 —— 入口状态闸之外的重入(直调 /
    # 竞态)不再撞 uq_project_disposal_step(project_id, step) 报 500;
    # 已在案的步骤行原样保留(断点与退避记账不归零)。列级 default
    # (attempts/objects/last_error)由 Core 逐行套用,落库形态同 db.add
    await db.execute(pg_insert(ProjectDisposalStep).values([
        {"project_id": proj.id, "step": step_name, "status": STATUS_PENDING,
         "initiated_by": actor.id} for step_name in STEPS
    ]).on_conflict_do_nothing(index_elements=["project_id", "step"]))
    db.add(AuditLog(
        actor_id=actor.id,
        actor_name=actor.display_name or actor.username,
        action="project.delete_started", resource_type="project",
        resource_id=str(proj.id),
        detail={"name": proj.name, "kind": proj.kind,
                "joinRequestsClosed": closed}))
    # strict:进度行/审计任何失败上抛,项目状态翻转随整笔回滚
    await db.flush()


# ── 实态对账输入(§13.2 双键;事实源 = 实际系统状态)────────────


async def _open_executions(db: AsyncSession, project_id: int,
                           project_uid: Any) -> list[int]:
    """名下非终态 Execution(queued/running),按 §13.2 双键定位
    (同数字 ID 重建不算 —— uid 快照不匹配)。"""
    from ..models.execution import STATUS_QUEUED, STATUS_RUNNING, Execution
    return list((await db.execute(
        select(Execution.id).where(
            Execution.project_id_snapshot == project_id,
            Execution.project_uid_snapshot == project_uid,
            Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING)))
        .order_by(Execution.id))).scalars().all())


async def _sub_ids(db: AsyncSession, project_id: int) -> list[int]:
    """项目模板名下的订阅行(含软删模板的存量订阅 —— 停订阅一并收口)。"""
    return list((await db.execute(
        select(IntegrationSubscription.id)
        .join(IntegrationTask,
              IntegrationTask.id == IntegrationSubscription.template_id)
        .where(IntegrationTask.project_id == project_id)
        .order_by(IntegrationSubscription.id))).scalars().all())


async def _count(db: AsyncSession, stmt) -> int:
    return len(list((await db.execute(stmt)).scalars().all()))


async def _content_count(db: AsyncSession, project_id: int) -> int:
    """内容闸六表挂靠计数(与 DELETE 入口同口径;Verifying 复核)。"""
    from ..models.account_combo import AccountCombo
    from ..models.composer_scenario import ComposerScenario
    from ..models.report_definition import ReportDefinitionRow
    from ..models.suite import Suite
    n = 0
    # S4(实现评审): 执行配置进闸 —— exec_configs.project_id 外键 NO ACTION
    # 且修前处置面零引用,漏数则 verify 物理删除撞外键、项目永久卡在
    # deleting(修前只数五张表)
    for mdl in (ComposerScenario, Suite, AccountCombo, IntegrationTask,
                ReportDefinitionRow, ExecConfig):
        n += await _count(db, select(mdl.id).where(
            mdl.project_id == project_id))
    return n


def _pipeline_audit(db: AsyncSession, project_id: int, name: str,
                    detail: dict) -> None:
    """管线步审计(同事务 strict 由调用方 commit 保证):动作 =
    ``project.disposal``,actor = project-disposal(与 0075 迁移审计
    ``actor_name='migration'`` 同例);**不含秘密** —— 只记 id 与计数。"""
    from ..models.permission import AuditLog  # 函数内取:测试注入面一致
    db.add(AuditLog(
        actor_id=None, actor_name="project-disposal",
        action="project.disposal", resource_type="project",
        resource_id=str(project_id), detail={"name": name, **detail}))


async def _begin_step(db: AsyncSession, project_id: int,
                      step_name: str) -> tuple[Project | None, ProjectDisposalStep | None, str]:
    """断点守卫:锁项目行 + 步骤行,判定该步是否需要执行。

    返回 (proj, step, outcome);outcome 非 None = 直接返回该标记,
    调用方不得复用 proj/step。重试再入把外部状态拨回 deleting
    (§13.1 唯一回边 DeleteFailed → Deleting)。"""
    proj = await db.get(Project, project_id, with_for_update=True)
    step = (await db.execute(
        select(ProjectDisposalStep).where(
            ProjectDisposalStep.project_id == project_id,
            ProjectDisposalStep.step == step_name)
        .with_for_update())).scalar_one_or_none()
    if proj is None:
        return None, None, _GONE
    if proj.status not in (Project.STATUS_DELETING,
                           Project.STATUS_DELETE_FAILED):
        return None, None, _IDLE
    if step is None:            # 管线未启动(直写状态防御)
        return None, None, _IDLE
    if step.status == STATUS_DONE:
        return None, None, _DONE
    if step.status == STATUS_FAILED and step.next_retry_at is not None \
            and step.next_retry_at > _utcnow():
        return None, None, _BACKOFF_WAIT
    proj.status = Project.STATUS_DELETING
    return proj, step, ""


# ── 步骤 1 · Quiescing:撤权 + 停调度(运行任务处置在提交后)──────


async def _run_quiesce(db_factory: Any, project_id: int) -> str:
    async with db_factory() as db:
        proj, step, outcome = await _begin_step(db, project_id, STEP_QUIESCE)
        if outcome:
            return outcome
        pid, name = proj.id, proj.name
        # ── 撤权:普通项目成员行删除(§13.1);通知在撤权前同事务落库
        # (best-effort 类型开关照常生效;通知行与撤权同生共死)
        from .notifications import create_notification
        members = 0
        if proj.kind == Project.KIND_NORMAL:
            mids = list((await db.execute(
                select(ProjectMember.user_id).where(
                    ProjectMember.project_id == pid))).scalars().all())
            for m in mids:
                await create_notification(
                    db, user_id=m, type_="project",
                    title=f"项目「{name}」正在删除",
                    body="项目已进入删除流程,你的成员授权已被撤销;"
                         "执行历史按删除前快照停止可见。",
                    link=None, commit=False)
            await db.execute(sa_delete(ProjectMember).where(
                ProjectMember.project_id == pid))
            members = len(mids)
        if proj.kind == Project.KIND_PRIVATE and proj.owner_id is not None:
            await create_notification(
                db, user_id=proj.owner_id, type_="project",
                title=f"私有空间「{name}」正在删除",
                body="空间已进入删除流程;执行历史按删除前快照停止可见。",
                link=None, commit=False)
        # ── 停调度:项目模板的订阅暂停(已 paused 的不覆盖真实成因,
        # 同 pause_subscriptions_for_revocation 口径;在飞腿清 due、
        # 保留 running_since 到收口)
        sub_ids = await _sub_ids(db, pid)
        for sid in sub_ids:
            sub = await db.get(IntegrationSubscription, sid,
                               with_for_update=True)
            if sub is None:
                continue
            if sub.state != "paused":
                sub.state = "paused"
                sub.paused_reason = "project_deleting"
                sub.last_error = "模板所属项目正在删除,订阅已停止调度"
            sub.next_run_at = None
        # ── outbox 通知行(稳定键;与业务写入同事务,调用方 commit 后
        # wake 投递循环)—— 令牌回调面,快路径下窗口有限,接收方以
        # 可查询通道对账(限制登记台账)
        delivery_ids: list[int] = []
        from .webhook_outbox import enqueue_project_disposal
        toks = (await db.execute(select(AccessToken).where(
            AccessToken.kind == at.PROJECT_KIND,
            AccessToken.project_id == pid,
            AccessToken.revoked_at.is_(None)))).scalars().all()
        for t in toks:
            rid = await enqueue_project_disposal(db, t, {
                "dedupeKey": {"projectId": pid, "step": STEP_QUIESCE,
                              "object": {"type": "project", "id": pid}},
                "projectId": pid, "projectUid": str(proj.project_uid),
                "projectName": name, "step": STEP_QUIESCE,
                "members": members, "subscriptions": sub_ids})
            if rid is not None:
                delivery_ids.append(rid)
        # ── 进度行 + 严格审计(同事务)
        now = _utcnow()
        step.status = STATUS_DONE
        step.attempts += 1
        step.started_at = step.started_at or now
        step.finished_at = now
        step.next_retry_at = None
        step.last_error = ""
        step.objects = [{"type": "member", "count": members},
                        {"type": "subscription", "ids": sub_ids},
                        {"type": "webhook_delivery", "ids": delivery_ids}]
        _pipeline_audit(db, pid, name, {
            "step": STEP_QUIESCE, "members": members,
            "subscriptions": sub_ids, "notifications": len(delivery_ids)})
        await db.commit()
    # ── 提交后:处置运行任务(统一取消入口;自提交,外部副作用不可
    # 回滚 —— 崩溃窗口由 dispose 步按实态对账补请求,重复请求幂等)
    async with db_factory() as db:
        proj = await db.get(Project, pid)
        open_ids = (await _open_executions(db, pid, proj.project_uid)) \
            if proj is not None else []
    if open_ids:
        from .integration_dispatch import cancel_open_executions
        async with db_factory() as db:
            await cancel_open_executions(db, open_ids, source="revocation")
    from .webhook_outbox import wake
    wake()
    return _DONE


# ── 步骤 2 · Disposing:停订阅 + 清秘密引用 + 处置 0075 Token ────


async def _clear_container_config(
    db: AsyncSession, pid: int,
) -> tuple[int, int]:
    """S4(实现评审): 清项目的容器配置,返回 ``(执行配置数, carry 行数)``。

    * 项目执行配置行(含默认位;exec_configs.project_id 外键 NO ACTION,
      修前处置面零引用);
    * 项目层 carry 行 —— carry_service_bindings / carry_global_defaults 中
      (scope='project', scope_id=项目 id) 的行(含实例档)。scope_id 多态
      指向项目且不落 FK,项目删除后即孤儿行。

    它们是配置不是内容:入口内容闸与 _content_count 之外的漏网行(入口
    预检与状态翻转之间建成的配置 / 直写 / 修复上线前的存量)不在物理
    删除前清掉,verify 就撞外键、项目永久卡在 deleting。dispose 步与
    verify 步共用,幂等。"""
    # Q04:迁出本项目的场景里可能还有方案固定着这里的配置(写面只许固定
    # 场景所属项目的项目行,但场景可随用户处置迁走)—— 先解离再删,否则
    # fk_scheme_exec_config 拒绝、项目卡在 deleting。幂等。
    from .exec_config import release_scheme_pins
    await release_scheme_pins(db, project_ids=[pid])
    cfg_res = await db.execute(sa_delete(ExecConfig).where(
        ExecConfig.project_id == pid))
    n_configs = int(cfg_res.rowcount or 0)
    n_carry = 0
    for _mdl in (CarryServiceBinding, CarryGlobalDefault):
        _res = await db.execute(sa_delete(_mdl).where(
            _mdl.scope == "project", _mdl.scope_id == pid))
        n_carry += int(_res.rowcount or 0)
    return n_configs, n_carry


async def _run_dispose(db_factory: Any, project_id: int) -> str:
    async with db_factory() as db:
        proj, step, outcome = await _begin_step(db, project_id, STEP_DISPOSE)
        if outcome:
            return outcome
        pid, name = proj.id, proj.name
        # ① 对账:名下有非终态 Execution → 该步转 DeleteFailed,
        # 收口后重试(计划口径);取消位在提交后再请求一轮
        open_ids = await _open_executions(db, pid, proj.project_uid)
        if open_ids:
            now = _utcnow()
            step.status = STATUS_FAILED
            step.attempts += 1
            step.last_error = "open_executions"
            step.next_retry_at = now + _backoff(step.attempts)
            step.objects = [{"type": "execution", "ids": open_ids}]
            proj.status = Project.STATUS_DELETE_FAILED
            _pipeline_audit(db, pid, name, {
                "step": STEP_DISPOSE, "outcome": "delete_failed",
                "openExecutions": open_ids})
            await db.commit()
            from .integration_dispatch import cancel_open_executions
            async with db_factory() as db2:
                await cancel_open_executions(db2, open_ids,
                                             source="revocation")
            return _FAILED
        # ② 停订阅:删订阅行(名下无非终态执行;executions.subscription_id
        # 无 FK,历史快照值保留)
        sub_ids = await _sub_ids(db, pid)
        for sid in sub_ids:
            sub = await db.get(IntegrationSubscription, sid,
                               with_for_update=True)
            if sub is not None:
                await db.delete(sub)
        # ③ 清秘密引用:项目凭证池行(Fernet 密文;审计只计数不含秘密)
        acc_res = await db.execute(sa_delete(AuthAccount).where(
            AuthAccount.project_id == pid))
        n_accounts = int(acc_res.rowcount or 0)
        # S4(实现评审): 清容器配置(执行配置 + 项目层 carry 行;语句与
        # 说明见 _clear_container_config,verify 步同款幂等重放)
        n_configs, n_carry = await _clear_container_config(db, pid)
        # ④ 处置 0075 Token(strict 同事务审计在内部;给 project.disposal
        # 通知留投递窗口,收口在 verify 步)
        from ..routers.project_tokens import dispose_tokens_for_project
        n_tokens = await dispose_tokens_for_project(
            db, None, pid, exclude_event=EVENT_DISPOSAL)
        # ⑤ 进度行 + 严格审计(同事务)
        now = _utcnow()
        step.status = STATUS_DONE
        step.attempts += 1
        step.started_at = step.started_at or now
        step.finished_at = now
        step.next_retry_at = None
        step.last_error = ""
        step.objects = [{"type": "subscription", "ids": sub_ids},
                        {"type": "credentials", "count": n_accounts},
                        {"type": "exec_config", "count": n_configs},
                        {"type": "carry_binding", "count": n_carry},
                        {"type": "token", "count": n_tokens}]
        _pipeline_audit(db, pid, name, {
            "step": STEP_DISPOSE, "subscriptions": sub_ids,
            "credentials": n_accounts, "exec_configs": n_configs,
            "carry_bindings": n_carry, "tokens": n_tokens})
        await db.commit()
    return _DONE


# ── 步骤 3 · Verifying:依赖清零核实 → 物理删除 ──────────────────


async def _run_verify(db_factory: Any, project_id: int) -> str:
    async with db_factory() as db:
        proj, step, outcome = await _begin_step(db, project_id, STEP_VERIFY)
        if outcome == _DONE:
            # 三步全 done 但项目行仍在 = 不可能态(verify 与物理删除同
            # 事务);防御:按当前外部状态收敛
            return await _current_status(db_factory, project_id)
        if outcome:
            return "deleted" if outcome == _GONE else (
                await _current_status(db_factory, project_id))
        pid, name = proj.id, proj.name
        # S4(自愈): 存量卡单 —— 修复上线前 dispose 步已 done 而容器配置
        # 漏网的项目,这里先幂等重放同一条清理再核实。容器配置不在内容
        # 之列(内容仍由下面的依赖核实把关、不代删);项目既已进 deleting,
        # 这些行无论如何都要随容器收口。
        swept_cfg, swept_carry = await _clear_container_config(db, pid)
        if swept_cfg or swept_carry:
            _pipeline_audit(db, pid, name, {
                "step": STEP_VERIFY, "outcome": "swept_leftover_config",
                "exec_configs": swept_cfg, "carry_bindings": swept_carry})
        # 依赖清零核实(事实源 = 实态;任何一项非零 → DeleteFailed)
        deps: dict[str, int] = {}
        deps["content"] = await _content_count(db, pid)
        from ..models.project_promotion import ProjectPromotion
        from ..models.scenario_asset_import import ScenarioAssetImport
        deps["ledger"] = (await _count(db, select(ScenarioAssetImport.id)
                                       .where(ScenarioAssetImport.project_id == pid))
                          + await _count(db, select(ProjectPromotion.id)
                                         .where(ProjectPromotion.project_id == pid)))
        deps["subscriptions"] = len(await _sub_ids(db, pid))
        deps["tokens"] = await _count(db, select(AccessToken.id).where(
            AccessToken.project_id == pid))
        deps["credentials"] = await _count(db, select(AuthAccount.id).where(
            AuthAccount.project_id == pid))
        deps["members"] = await _count(db, select(ProjectMember.user_id)
                                       .where(ProjectMember.project_id == pid))
        open_ids = await _open_executions(db, pid, proj.project_uid)
        if open_ids:
            deps["executions"] = len(open_ids)
        pending = {k: v for k, v in deps.items() if v}
        if pending:
            now = _utcnow()
            step.status = STATUS_FAILED
            step.attempts += 1
            step.last_error = "deps:" + ",".join(sorted(pending))
            step.next_retry_at = now + _backoff(step.attempts)
            step.objects = [{"type": k, "count": v}
                            for k, v in sorted(pending.items())]
            proj.status = Project.STATUS_DELETE_FAILED
            _pipeline_audit(db, pid, name, {
                "step": STEP_VERIFY, "outcome": "delete_failed",
                "deps": pending})
            await db.commit()
            if "executions" in pending:
                from .integration_dispatch import cancel_open_executions
                async with db_factory() as db2:
                    await cancel_open_executions(db2, open_ids,
                                                 source="revocation")
            return Project.STATUS_DELETE_FAILED
        # ── 物理删除:删除通知收口(quiesce 台账的投递行;令牌已删、
        # token_id 已 SET NULL,不再可领取,显式 failed(token_deleted)
        # 结案)+ 管线行随项目行同事务清零
        qrow = (await db.execute(
            select(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid,
                ProjectDisposalStep.step == STEP_QUIESCE)
        )).scalar_one_or_none()
        delivery_ids: list[int] = []
        if qrow is not None:
            for o in (qrow.objects or []):
                if isinstance(o, dict) and o.get("type") == "webhook_delivery":
                    delivery_ids.extend(int(i) for i in o.get("ids", []))
        if delivery_ids:
            from sqlalchemy import update as sa_update

            from ..models.webhook_delivery import WebhookDelivery
            await db.execute(sa_update(WebhookDelivery)
                             .where(WebhookDelivery.id.in_(delivery_ids),
                                    WebhookDelivery.status == "pending")
                             .values(status="failed",
                                     last_error="token_deleted",
                                     next_retry_at=None))
        rows = (await db.execute(
            select(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid))).scalars().all()
        initiator = rows[0].initiated_by if rows else None
        # 显式语句先行(ORM 无 relationship,unit of work 不保证跨表
        # 删除序;RESTRICT 要求进度行先于项目行落 DELETE)
        await db.execute(sa_delete(ProjectDisposalStep).where(
            ProjectDisposalStep.project_id == pid))
        proj_id, proj_name = proj.id, proj.name   # 提交过期实例;快照先行
        await db.delete(proj)
        await db.commit()
    # ── 主审计(M2 语义:成功删除后;audit.record 自带 commit;
    # 归属 = 入口发起人,用户先行删除则回落 project-disposal)
    from . import audit as audit_svc
    actor_id = initiator
    actor_name = "project-disposal"
    if actor_id is not None:
        async with db_factory() as s:
            from ..models.user import User
            u = await s.get(User, actor_id)
            if u is not None:
                actor_name = u.display_name or u.username
    async with db_factory() as s:
        await audit_svc.record(
            s, actor_id=actor_id, actor_name=actor_name,
            action="project.deleted", resource_type="project",
            resource_id=str(proj_id), resource_name=proj_name,
            detail={"name": proj_name})
    return "deleted"


# ── 推进入口与 worker ────────────────────────────────────────────


async def _current_status(db_factory: Any, project_id: int) -> str:
    async with db_factory() as db:
        proj = await db.get(Project, project_id)
        return "deleted" if proj is None else proj.status


async def advance_project(db_factory: Any, project_id: int) -> str:
    """推进删除管线直到下一个断点;返回终值:物理删除 = ``"deleted"``
    (行已不存在),否则当前外部状态(deleting / delete_failed)。

    可重入:每步独立事务 + 断点守卫 + 实态对账(幂等);单步失败
    不吞 —— 异常上抛给调用方(worker 记日志跳过该拍;入口内联推进
    记日志交还 worker),进度行留在断点等重试。"""
    r = await _run_quiesce(db_factory, project_id)
    if r == _GONE:
        return "deleted"
    if r != _DONE:
        return await _current_status(db_factory, project_id)
    r = await _run_dispose(db_factory, project_id)
    if r == _GONE:
        return "deleted"
    if r != _DONE:
        return await _current_status(db_factory, project_id)
    return await _run_verify(db_factory, project_id)


async def disposal_tick_once(limit: int = 5) -> int:
    """worker 拍:推进到期管线(外部状态 deleting / delete_failed 且
    存在 pending 或退避到期的步骤行);每项目独立 advance,单项目
    失败不波及同批。由 background_tasks 注册(10s)。"""
    from ..core import db as db_module
    now = _utcnow()
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(
            select(ProjectDisposalStep.project_id)
            .join(Project, Project.id == ProjectDisposalStep.project_id)
            .where(Project.status.in_((Project.STATUS_DELETING,
                                       Project.STATUS_DELETE_FAILED)),
                   ProjectDisposalStep.status != STATUS_DONE,
                   or_(ProjectDisposalStep.status == STATUS_PENDING,
                       ProjectDisposalStep.next_retry_at.is_(None),
                       ProjectDisposalStep.next_retry_at <= now))
            .distinct().limit(limit))).scalars().all()
    pids = list(dict.fromkeys(rows))
    for pid in pids:
        try:
            st = await advance_project(db_module.SessionLocal, pid)
            if st == "deleted":
                logger.info("project-disposal: 项目 {} 已物理删除", pid)
        except Exception:  # noqa: BLE001 — 单项目失败不波及同批
            logger.opt(exception=True).warning(
                "project-disposal: 项目 {} 推进失败,等下一拍", pid)
    return len(pids)
