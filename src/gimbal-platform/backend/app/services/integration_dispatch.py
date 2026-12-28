"""integration_dispatch — UPC 3B:Integration 执行的认领、派发与恢复。

计划「切片 3B」的运行时心脏:运行事实只在平台库一处,由平台独写;
核心包不引入任何存储。本模块按「正常执行的事务边界」组织:

* **认领**:一个事务内锁订阅、检查名下非终态 Execution、idle→running
  CAS、写 running_since、INSERT queued Execution 与 queued 任务
  (kind=integration,载荷只带 execution_id 与 subscription_id)。
  手动触发同律,CAS 条件沿用 ``state <> 'running'``。
* **解析**:一次解析不可变 DTO(七项确认值、配置与版本、Scheme、
  组合、Carry、别名地址、账户引用 + credential_version、逐行 @slot
  覆盖、plate convert 后**不含秘密**的目标),持久化于
  execution_context_snapshot —— 恢复期同键重建直接取它,不再调
  plate。解析或预检失败时,首发前的执行按原因写 Execution failed 并
  暂停订阅,不保留执行。DTO 与审计不写明文。
* **冻结**:锁 Subscription、Execution 和任务行,复验 running、
  queued、租约与 attempt,写执行上下文,推进 running 后提交。
* **取槽与签发**:acquire_slot 记下 execution_id(接手的 worker 与
  收口路径按执行找回并归还);签发是短事务:实例行 FOR UPDATE、先判
  issued_count 后加一,写 launch_id 与目标实例、epoch —— 签发标记
  提交之前不得发出 POST;达到阈值的回滚本事务、先换代再用新实例重新
  进入签发。
* **握手**:一个事务内按锁序完成启动授权重验(取消位、epoch、账户
  credential_version 行锁复验),持锁发出 POST /runs 并等它返回,等待
  上限远小于任务租约;返回 runId 即写 accepted 与 executor_run_id 并
  提交。409/422/503/unknown 各按计划分类收口。
* **消费与终态**:Integration 的写面统一经 lock_parent_and_check_attempt
  (事务内锁父 Execution 行并比较 execution_jobs.attempts,失配即零写入);
  完整 run.finished 载荷随终态事务落 execution_events;合法终态与订阅
  state/run_status/last_*、任务行终态、边沿通知、webhook 行、取消
  outbox 清理同一事务;收口信号(reconfirmed_pending/resume_requested)
  按「收口时的信号消费」四步消费。
* **恢复窗口**:任务体不是盲重跑,而是按 Execution 状态推进的恢复
  驱动器 —— 每次认领先读执行状态,按下表(计划「恢复窗口」)对账、
  续接或收口。

故障注入:``set_fault_hook`` 提供命名停点(验收 10a–10g 的崩溃/
断连/提交失败注入面),生产恒为空。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..models.execution import (
    Execution,
    ExecutionJob,
    ExecutionSnapshot,
)
from ..models.execution import (
    ExecutionEvent as _MAXSEQ_TABLE,
)
from ..models.execution_runtime import IntegrationCancellationOutbox
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from . import execution_queue as _eq
from . import integration_context as _ic
from . import integration_runner as _ir
from .cron_expr import next_fire
from .executor_registry import active_instance

if TYPE_CHECKING:
    from .execution_context import EffectiveContext

logger = logging.getLogger(__name__)

SOURCE_INTEGRATION = "integration_subscription"
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
STATUS_CANCELED = "canceled"

HANDSHAKE_TIMEOUT_SEC = float(
    getattr(settings, "EXEC_HANDSHAKE_TIMEOUT_SEC", 30.0))
ISSUE_THRESHOLD = int(
    getattr(settings, "EXEC_INSTANCE_ISSUE_THRESHOLD", 500))
UNREACHABLE_WINDOW_S = float(
    getattr(settings, "EXEC_UNREACHABLE_WINDOW_S", 60.0))
WALL_CLOCK_SEC = _ir.RUN_LEASE_SECONDS   # accepted 起算的墙钟上限
# 对账/键冲突观察的轮询间隔(测试可调快)
_RECON_POLL_S = 2.0

# 手动触发的入站令牌契约变更面(计划 3B):不再同步等待,改走队列后
# 返回 executionId(202)。


# ── 故障注入(验收 10a–10g;生产恒空)──────────────────────────

_FAULT_HOOKS: dict[str, Callable[[], Awaitable[None] | None]] = {}


def set_fault_hook(name: str, fn: Callable[[], Awaitable[None] | None] | None
                   ) -> None:
    """测试用命名停点注册;``fn`` 抛异常即模拟该点的崩溃/断连。"""
    if fn is None:
        _FAULT_HOOKS.pop(name, None)
    else:
        _FAULT_HOOKS[name] = fn


async def _trip(name: str) -> None:
    fn = _FAULT_HOOKS.get(name)
    if fn is not None:
        out = fn()
        if asyncio.iscoroutine(out):
            await out


def _utcnow() -> datetime:
    return datetime.now(UTC)


# ── 认领事务 ─────────────────────────────────────────────────

class IntegrationClaimError(Exception):
    """认领拒绝(code → 端点状态码与 detail 码)。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


async def has_open_execution(db, subscription_id: int) -> bool:
    """订阅名下是否存在非终态 Execution(订阅状态门与认领共用判定)。"""
    row = (await db.execute(
        select(Execution.id).where(
            Execution.subscription_id == subscription_id,
            Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING))).limit(1))
    ).first()
    return row is not None


def _source_revision(tpl: IntegrationTask, sub: IntegrationSubscription) -> str:
    """integration 执行的内容版本锚(0073:``tpl:<rev>:fp:<fingerprint>``)。"""
    return f"tpl:{tpl.revision}:fp:{sub.consent_fingerprint or ''}"


# H3(含 S5,实现评审):订阅持有人已停用 —— 认领闸与停用入口共用的暂停
# 原因。运维态直写(不是运行失败):不建 Execution、不计 fail_streak
PAUSE_HOLDER_INACTIVE = "holder_inactive"
_HOLDER_INACTIVE_MSG = ("订阅持有人账号已停用,执行已暂停;账号重新启用后"
                        "可在集成详情「启动」恢复")
_HOLDER_INACTIVE_CLAIM_ERROR = (
    "subscription_holder_inactive",
    "订阅持有人账号已停用,订阅已暂停;账号重新启用后请先恢复订阅")


async def _holder_inactive(db, sub: IntegrationSubscription) -> bool:
    """H3:订阅者在职判定(认领闸、握手段与停用入口同一谓词)。持有人行
    缺失或已停用 = 不在职;系统账号(``is_system``,如 ``__platform__``)
    豁免 —— 它不登录、不受停用面约束(routers/users 对系统用户一律
    409),名下订阅照常认领。"""
    from ..models.user import User
    if not sub.holder_id:
        return False
    holder = await db.get(User, sub.holder_id)
    if holder is None:
        return True
    return not holder.is_active and not holder.is_system


async def _pause_holder_inactive(
    db, sub: IntegrationSubscription, tpl: IntegrationTask,
) -> dict:
    """H3:持有人已停用的订阅收口(运维态直写,**不提交**):置 paused +
    ``holder_inactive``、清租约、写 last_error,注册方自己的订阅落
    ``integration.paused`` 回调行(与 pause_token_instances 同形)。没有
    运行发生 —— run_status / fail_streak 不动。返回 :func:`_post_commit_
    effects` 的 summary(时间线与通知由调用方在提交后消费)。"""
    from ..core.timeutil import iso_utc_z
    from .webhook_outbox import enqueue_integration_event

    sub.state = "paused"
    sub.paused_reason = PAUSE_HOLDER_INACTIVE
    sub.last_error = _HOLDER_INACTIVE_MSG
    sub.running_since = None
    await enqueue_integration_event(
        db, tpl, sub, event_type="integration.paused",
        fields={"reason": PAUSE_HOLDER_INACTIVE,
                "message": _HOLDER_INACTIVE_MSG,
                "at": iso_utc_z(_utcnow())})
    return {"auto_paused": False, "notify_check": None,
            "prev_run": sub.run_status or "",
            "prev_check": sub.check_status or "",
            "run_ok": False, "pause_reason": PAUSE_HOLDER_INACTIVE}


async def _claim_run(db, sub_id: int, *, manual: bool,
                     holder_paused: list | None = None) -> int | None:
    """认领事务核心(调度与手动同律);返回新建 execution_id 或 None。

    手动触发沿用现有 CAS 条件 ``state <> 'running'``(暂停中的订阅可以
    手动启动,暂停原因保留到本轮终态);两者都要求名下无非终态
    Execution —— 每条订阅至多一个非终态 Execution 由本事务保证,
    进程内 _inflight 计数随之退役。

    H3(含 S5):认领前判订阅者在职 —— 持有人已停用的订阅不认领、不建
    Execution,同事务按 ``holder_inactive`` 暂停,经 ``holder_paused``
    带回 (subscription_id, template_id, summary);提交与收口归调用方。
    """
    sub = await db.get(IntegrationSubscription, sub_id, with_for_update=True)
    if sub is None:
        return None
    cas_state = (IntegrationSubscription.state != STATUS_RUNNING) if manual \
        else (IntegrationSubscription.state == "idle")
    now = _utcnow()
    # CAS 复验(行锁内重判,等价条件更新)
    if not (await db.execute(
            select(IntegrationSubscription.id).where(
                IntegrationSubscription.id == sub.id, cas_state))).first():
        return None
    if await has_open_execution(db, sub.id):
        return None
    tpl = await db.get(IntegrationTask, sub.template_id)
    if tpl is None:
        return None
    # 0073 CHECK:项目双快照 both-NULL-or-both-set —— 一并取 project_uid
    proj_uid = None
    if tpl.project_id is not None:
        from ..models.project import Project as _Proj
        proj_row = await db.get(_Proj, tpl.project_id)
        # 删除管线期(0076,§13.1:Deleting 起禁止调度)不再认领 ——
        # quiesce 步已按 project_deleting 暂停订阅,本闸兜竞态与直写
        if proj_row is not None and \
                proj_row.status != _Proj.STATUS_ACTIVE:
            return None
        proj_uid = proj_row.project_uid if proj_row is not None else None
    # H3(含 S5):在职闸排在项目状态闸之后 —— 项目非 active 的订阅维持
    # idle 交项目管线处置,不在这里改写暂停。已暂停的不覆盖真实成因
    # (手动路径可从 paused 启动),只有 idle 的在这里落 holder_inactive
    if await _holder_inactive(db, sub):
        if sub.state == "idle":
            summary = await _pause_holder_inactive(db, sub, tpl)
            if holder_paused is not None:
                holder_paused.append((sub.id, tpl.id, summary))
        return None
    sub.state = STATUS_RUNNING
    sub.running_since = now
    ex = Execution(
        status=STATUS_QUEUED,
        source_type=SOURCE_INTEGRATION,
        source_id=str(sub.id),
        scenario_name=None,
        subscription_id=sub.id,
        template_id=tpl.id,
        template_revision=tpl.revision,
        exec_config_id=sub.exec_config_id,
        exec_config_revision=sub.exec_config_revision,
        principal_id_snapshot=sub.holder_id or 0,
        project_id_snapshot=tpl.project_id,
        project_uid_snapshot=proj_uid,
        source_revision=_source_revision(tpl, sub),
        dispatch_state="pending",
        total_runs=1, passed=0, failed=0, skipped=0,
        config_json={"integration": {
            "subscriptionId": sub.id, "templateId": tpl.id,
            "manual": manual}},
    )
    db.add(ex)
    await db.flush()
    db.add(ExecutionJob(
        execution_id=ex.id, kind=_eq.INTEGRATION_KIND, status="queued",
        payload={"execution_id": ex.id, "subscription_id": sub.id}))
    await db.flush()
    return ex.id


async def claim_scheduled(db, limit: int = 10) -> list[tuple[int, int]]:
    """调度认领:返回 (subscription_id, execution_id) 列表(已提交)。

    沿用 _claim_due 的到期筛选与短持 advisory lock 语义(调用方
    scheduler_tick 持锁);worker 经队列认领任务,由
    :func:`run_integration_job` 驱动。
    """
    now = _utcnow()
    rows = (await db.execute(
        select(IntegrationSubscription.id).where(
            IntegrationSubscription.state == "idle",
            IntegrationSubscription.enabled == True,
            IntegrationSubscription.consent_fingerprint != "",
            IntegrationSubscription.next_run_at.is_not(None),
            IntegrationSubscription.next_run_at <= now,
        ).limit(limit))).all()
    claimed: list[tuple[int, int]] = []
    # H3:本拍按 holder_inactive 暂停的订阅(与认领同一事务提交)
    holder_paused: list[tuple[int, int, dict]] = []
    for (sub_id,) in rows:
        try:
            exec_id = await _claim_run(db, sub_id, manual=False,
                                       holder_paused=holder_paused)
        except Exception as e:  # noqa: BLE001 — 单行失败不波及同批
            logger.warning("integration_dispatch: 认领订阅 %s 失败: %s",
                           sub_id, e)
            await db.rollback()
            # 回滚连带本批此前未提交的暂停写入,收口登记一并作废
            holder_paused.clear()
            continue
        if exec_id is not None:
            claimed.append((sub_id, exec_id))
    # H3:有暂停无认领的拍同样提交(此前只在有认领时提交,暂停会随会话丢弃)
    if claimed or holder_paused:
        await db.commit()
    for _sid, _tid, _summary in holder_paused:
        await _post_commit_effects(_sid, _tid, _summary)
    return claimed


async def claim_manual(db, sub: IntegrationSubscription) -> int:
    """手动触发认领(路由层已做完可见性/预检闸);返回 execution_id。

    抛 :class:`IntegrationClaimError`:``subscription_running`` /
    ``subscription_has_open_execution`` → 409;持有人已停用 →
    ``subscription_holder_inactive``(订阅同事务按 holder_inactive 暂停
    并提交,不建 Execution)。
    """
    holder_paused: list[tuple[int, int, dict]] = []
    exec_id = await _claim_run(db, sub.id, manual=True,
                               holder_paused=holder_paused)
    if exec_id is None and holder_paused:
        # H3:持有人已停用 —— 暂停先落库(与调度认领同闸),再给显式答复
        _sid, _tid, _summary = holder_paused[0]
        await db.commit()
        await _post_commit_effects(_sid, _tid, _summary)
        raise IntegrationClaimError(*_HOLDER_INACTIVE_CLAIM_ERROR)
    if exec_id is None:
        cur = await db.get(IntegrationSubscription, sub.id)
        if cur is not None and cur.state == STATUS_RUNNING and \
                await has_open_execution(db, sub.id):
            raise IntegrationClaimError(
                "subscription_has_open_execution",
                "订阅已有未收口的执行,等它收口后再次触发")
        if cur is not None and await _holder_inactive(db, cur):
            # H3:已暂停的订阅不改写暂停原因(真实成因保留),只给显式答复
            raise IntegrationClaimError(*_HOLDER_INACTIVE_CLAIM_ERROR)
        raise IntegrationClaimError(
            "subscription_running", "订阅正在执行中")
    now = _utcnow()
    await db.execute(
        update(IntegrationSubscription)
        .where(IntegrationSubscription.id == sub.id)
        .values(last_manual_run_at=now))
    await db.commit()
    await _trip("claim_committed")
    return exec_id


# ── 解析 DTO(一次解析;恢复期直接取,不再调 plate)──────────────

# DTO 不写明文(计划 3B):convertedTarget 是 plate convert 后、
# **不含秘密**的目标(秘密只按 account_id + credential_version 装载,
# 装载到握手之间版本仍可能变化,由握手在账户行锁下复验)。


def request_fingerprint(dto: dict) -> str:
    """canonical 请求指纹:覆盖冻结业务载荷、M2 身份与 credential_version,
    排除幂等键(launch_id)、实例凭据、端点和秘密(计划「请求身份」)。
    """
    proj = {
        "convertedTarget": dto.get("convertedTarget") or {},
        "confirmation": dto.get("confirmation") or {},
        "scheme": dto.get("schemeIdentity") or {},
        "execConfig": dto.get("execConfig") or {},
        "accounts": [
            {"alias": a.get("alias"), "account_id": a.get("account_id"),
             "credential_version": a.get("credential_version")}
            for a in (dto.get("accounts") or [])],
        "carry": dto.get("carry") or {},
        "slotOverrides": dto.get("slotOverrides") or {},
    }
    blob = json.dumps(proj, ensure_ascii=False, sort_keys=True,
                      default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# 同意闸族暂停原因(非运行失败):通知走「需要重新确认」直通面
#(与旧实现的同意闸暂停同口径;旧实现
# integration_runner._pause_consent_changed 已随 S13 清理删除,本模块
# 是唯一一份)。
_CONSENT_PAUSE_REASONS = frozenset({
    "template_changed", "scheme_blocked", "public_template", "made_private",
})


class ParseFailure(Exception):
    """解析/预检失败(首发前按原因收口:Execution failed + 订阅暂停)。"""

    def __init__(self, run_status: str, error: str, *,
                 pause_reason: str | None = None,
                 late_result: dict | None = None):
        super().__init__(error)
        self.run_status = run_status
        self.error = error
        self.pause_reason = pause_reason
        self.late_result = late_result


async def _env_label(db, env_id: int | None) -> str:
    """环境展示名(标签链解析到「无环境」时记为「无」)。"""
    from sqlalchemy import select as _sel

    from ..models import Environment
    if env_id is None:
        return "无"
    row = (await db.execute(_sel(Environment.name).where(
        Environment.id == env_id))).scalar_one_or_none()
    return str(row) if row else f"#{env_id}"


async def cross_env_swap_of(
    db, scen, definition: dict, bindings: dict,
    slot_map: dict[str, str], template_env, *,
    resolved: EffectiveContext | None = None,
) -> tuple[str, str] | None:
    """集成订阅暂不支持跨环境换用(第十一份评审 P1-01 的最小保护,
        第十二份评审起确认 / 恢复两面复用):换用后的最终身份按标签链
        (身份 > 项目默认 > 平台默认)解析出的环境必须与 ``template_env``
        一致,且自身不分属多个环境。返回 ``(种类, 明细)`` —— ``cross_env``
        的明细是「声明条目(环境「X」) → 换用条目(环境「Y」)」,``mixed``
        是换用后的身份分属多个环境;None = 换用后仍在模板环境。环境解析的
        基础设施故障向上抛,调用方按各面口径收口(派发:本轮失败、订阅不
        暂停)。模板自身的身份条目混拼不在这里判 —— 由模板环境解析处收口
        (派发暂停 ``precheck_config``,确认面 503)。

        ``resolved`` = 派发段已经解析好的生效执行上下文(台账 §3.159):
        换算后最终身份的环境与混拼明细取解析器第 ⑥ 步那一份 —— 同一个
        事实不多算一遍(注入清单同理);确认 / 恢复面不传,在这里解析。
        参与者标签不是身份条目、没有环境可解:映射后的条目已计入模板环境
        (D4),跨环境的明细里不列它。"""
    from . import participants as _pa
    from .env_chain import EnvMixed, resolve_execution_tag
    from .service_aliases import exec_auth_aliases_of_definition

    declared = (list(resolved.auth_aliases) if resolved is not None else
                list(await exec_auth_aliases_of_definition(
                    db, definition, bindings)))
    labels = set(_pa.resolve_labels(definition))
    if resolved is None:
        try:
            final_env = await resolve_execution_tag(
                db, identity_names=[slot_map.get(a, a) for a in declared],
                project_id=scen.project_id)
        except EnvMixed as e:
            return "mixed", f"换用后的身份分属多个环境({e})"
    elif resolved.env is None and resolved.env_mixed:
        return "mixed", f"换用后的身份分属多个环境({EnvMixed(resolved.env_mixed)})"
    else:
        final_env = resolved.env
    if final_env.env_id == template_env.env_id:
        return None
    crossing = []
    for a in declared:
        b = slot_map.get(a, a)
        if b == a or a in labels:
            continue
        ea = await resolve_execution_tag(
            db, identity_names=[a], project_id=scen.project_id)
        eb = await resolve_execution_tag(
            db, identity_names=[b], project_id=scen.project_id)
        if ea.env_id != eb.env_id:
            crossing.append(
                f"{a}(环境「{await _env_label(db, ea.env_id)}」) → "
                f"{b}(环境「{await _env_label(db, eb.env_id)}」)")
    return ("cross_env",
            "、".join(crossing) or "换用后的身份所在环境与模板环境不同")


_CROSS_ENV_TAILS = {
    "dispatch": "—— 集成订阅暂不支持跨环境换用;订阅已暂停;"
                "请把换用目标改到模板所在环境,或解除绑定后恢复",
    "confirm": "—— 集成订阅暂不支持跨环境换用;"
               "请把换用目标改到模板所在环境,或不绑定这份执行配置后再确认",
    "resume": "—— 集成订阅暂不支持跨环境换用;"
              "请先把换用目标改到模板所在环境,或解除绑定,再恢复",
}


def cross_env_swap_message(kind: str, detail: str, *, face: str) -> str:
    """跨环境换用不支持的提示(三个面同一份措辞,只换结尾的处置建议):
    ``face`` ∈ dispatch / confirm / resume。"""
    head = "绑定配置的换用跨环境:" + detail
    if kind == "cross_env":
        head += "(账户与登录口跟换用后的条目走,业务请求地址仍按模板环境解析) "
    else:
        head += " "
    return head + _CROSS_ENV_TAILS[face]


def _pf(run_status: str, error: str, *,
        pause_reason: str | None = None) -> ParseFailure:
    """解析闸失败(调用方按 run_status / pause_reason 收口)。"""
    return ParseFailure(run_status, error, pause_reason=pause_reason)


#: 订阅上下文的领域错误 → 暂停 precheck_config 之后给出的处置话(码 / 话
#: 本身只有一处:execution_context.context_error_of;这里只补集成链的尾巴)
_CONTEXT_FIX_TAILS = {
    "identity_combo_missing": "请重新绑定账户组合后恢复",
    "participant_label_conflict": "请改名其一(场景里的参与者 / 身份条目)后恢复",
    "participant_binding_stale": "请到执行配置里重新绑定后恢复",
    "participant_override_invalid": "请到执行配置里调整后恢复",
    "exec_config_combo_unusable":
        "请把执行配置里引用该组合的条目改回直接配置或改引用其他组合后恢复",
}


def _context_pause(e: Exception) -> ParseFailure:
    """订阅上下文的领域错误(换用失效除外,它点名服务与别名)→ 暂停
    precheck_config:配置问题,修好后下一次调度自动恢复(台账 §3.159 D2)。"""
    from .execution_context import context_error_of

    shape = context_error_of(e)
    return _pf("auth", f"{shape.message} —— 订阅已暂停;"
                f"{_CONTEXT_FIX_TAILS.get(shape.code, '请修执行配置后恢复')}",
                pause_reason="precheck_config")


async def _ctx_scheme_shape(db, sub, tpl, scen):
    """方案固化 UID(0071 §11.5);形态装载先于全部闸(绑定/数据集解析)。
    场景定义只解包一次(纯函数,取 payload.definition):同一次解析里
    令牌范围、指纹输入、圈定、跨环境判定、预检硬门共用这一份。
    生效执行上下文在这里解析一次(不抛;integration_context.
    resolve_subscription_context,台账 §3.159)—— 令牌复核 #6 要按最终
    身份比,而它排在配置闸 / 换用闸之前:解析结果留给后面的各道闸,领域
    错误由配置闸 / 换用闸在原来的位置收口(闸序、多错并存时的首错都不变)。"""
    from ..services.scenario_store import (
        definition_from_payload as _dfp,
    )
    from .run_semantics import working_preview

    # 方案固化 UID(0071 §11.5);形态装载先于全部闸(绑定/数据集解析)
    scheme = await _ir._scheme_of_subscription(db, scen, sub)
    if sub.scheme_choice != "raw" and scheme is None:
        raise _pf("auth",
                  "确认的执行方案已失效(被删除或同号重建),请重新确认订阅",
                  pause_reason="template_changed")
    scheme_payload, bindings, row_dict, _ds_name = \
        await _ir._exec_shape_of_scheme(db, scen, scheme)
    if scheme is not None and scheme.repair_status == "blocked":
        raise _pf("auth",
                  f"运行方案「{scheme.name}」处于待修复状态(组合依赖受阻),"
                  "执行已暂停;请在方案修复入口完成修复后重新确认订阅",
                  pause_reason="scheme_blocked")
    definition = _dfp(scen.payload)
    sub_ctx = await _ic.resolve_subscription_context(
        db, scen, holder_id=sub.holder_id,
        exec_config_id=sub.exec_config_id, scheme=scheme, bindings=bindings,
        config_project_id=tpl.project_id)

    if working_preview(scen.payload):
        raise _pf("channel",
                  "场景声明 working(预览执行),集成任务拒绝触发:"
                  "请在编排器钉定修订后重试(外部服务不受影响)")
    return scheme, scheme_payload, bindings, row_dict, definition, sub_ctx


async def _ctx_token_recheck(db, tpl, sub, scen, definition,
                             scheme_payload, sub_ctx, now) -> None:
    """webhook v4 §3.3 复核 #1–#4/#6(令牌注册方自己的订阅):吊销 / 失效 /
    属主停用 / 到期,与超出令牌范围。#6 按**最终身份**比 —— 凭证集按订阅生效
    执行上下文的换算表折(装载的就是它;§3.111 给库场景与临时调用定下的
    同一口径,2026-12-19 补到集成链,台账 §3.119;台账 §3.159 起换算表 =
    旧换用 ∪ 参与者映射)。上下文解析不出领域错误时换算表是空表:退回
    按声明名比,与此前相同 —— 这些情形走不到装载,下面的配置闸 / 换用闸
    先收口。"""
    from ..core.timeutil import ensure_aware as _ea
    from ..models.access_token import AccessToken
    from ..models.user import User
    from . import access_token as at_svc

    _token = (await db.get(AccessToken, tpl.token_id)
              if tpl.token_id is not None else None)
    if _token is not None and sub.holder_id == tpl.owner_id:
        if _token.revoked_at is not None:
            raise _pf("auth",
                      f"令牌「{_token.name}」已吊销,任务暂停;"
                      "请在集成详情「解绑令牌」后由账号接管",
                      pause_reason=at_svc.PAUSE_TOKEN_REVOKED)
        if _token.invalidated_at is not None:
            raise _pf("auth",
                      f"令牌「{_token.name}」已失效"
                      f"({_token.invalidated_reason or 'unknown'}),任务暂停;"
                      "在个人设置重新生成后自动恢复",
                      pause_reason=at_svc.PAUSE_TOKEN_INVALIDATED)
        if at_svc.is_project_token(_token):
            _hp = await at_svc.holder_problem(db, _token)
            if _hp is not None:
                raise _pf("auth",
                          f"项目令牌「{_token.name}」{_hp},任务暂停;"
                          "项目管理员换绑负责人后自动恢复",
                          pause_reason=at_svc.PAUSE_TOKEN_HOLDER_INVALID)
        else:
            _tok_owner = await db.get(User, _token.principal_id)
            if _tok_owner is None or not _tok_owner.is_active:
                raise _pf("auth",
                          f"令牌「{_token.name}」属主已停用,任务暂停;"
                          "重新生成后自动恢复",
                          pause_reason=at_svc.PAUSE_TOKEN_INVALIDATED)
        if _ea(_token.expires_at) <= now:
            raise _pf("auth",
                      f"令牌「{_token.name}」已到期,任务暂停;续期或"
                      "重新生成后自动恢复",
                      pause_reason=at_svc.PAUSE_TOKEN_EXPIRED)
        # #6 超出令牌范围(绑定取 _exec_shape_of_scheme 的方案绑定)
        _used = await at_svc.used_sets_for_definition(
            db, definition, dict(scheme_payload.get("serviceBindings") or {}),
            project_id=scen.project_id, lookup=sub_ctx.slot_map)
        if (sub.credential_source == "project"
                and not at_svc.is_project_token(_token)):
            _used.auths = []
        _missing = await at_svc.check_scope(db, _token,
                                            _token.principal_id, _used)
        if _missing:
            raise _pf("auth",
                      "超出令牌授权范围:" + at_svc.missing_hint(_missing),
                      pause_reason=at_svc.PAUSE_RESOURCE_NOT_ALLOWED)


async def _ctx_member_gates(db, tpl, sub, scen) -> None:
    """成员/可见性闸(闸序移植自旧实现,说明一并搬来,原注释随旧实现删除)。
    W0a③:订阅知情同意闸 —— 执行前比对成员可见性与内容指纹,不满足
    即暂停并通知持有人重新确认。0071 起订阅行 holder 非空,闸恒生效。
    **AC-50(v2.10 §22 验收矩阵):闸覆盖私有所有者自订阅与普通项目
    其他成员订阅** —— 确认过的对象(内容七要素 + 方案身份 + 七项
    确认输入)变了,owner 也不例外(此前 owner 豁免是 v1.4 §2 旧口径,
    与「旧订阅因 UID 变化保持暂停」冲突,已收口)。
    S8:普通项目模板对仍是项目成员的持有人放行(「成员也可以订阅」);
    非成员(被移出项目)按转私有同口径暂停。成员复核不豁免 owner ——
    普通项目模板的属主被移出项目后,自有订阅同样暂停(成员门按持有者
    判,属主身份不替代成员关系)。
    UPC M2:私有空间模板(真实容器)与旧私有模板同语义 —— 无成员闸,
    仅空间所有者可执行;转私有前的订阅者(漏网路径)按 made_private
    收口。公共模板走下方公共分支:AC-50(复核 P1 终裁)对属主和非属主
    都禁止直接调度 —— 持有人一律暂停,零派发。
    P2.3:非 owner 订阅只在 public 模板上执行。W0a⑤ 的联动暂停只覆盖
    转私有那一刻 idle 的行 —— 运行中订阅跑完回 idle 会被再认领、
    missing_credential/auth_failed 暂停的订阅会被凭证复活钩子拉回
    调度;两条漏网路径都在这道闸兜死(联动暂停降级为「提前通知」)。"""
    from ..models.project import Project as _Proj
    from ..models.user import User
    from ..routers._ownership import can_run_scenario as _crs
    from ..services.zone import can_use_project_credentials

    _tpl_proj_row = (await db.get(_Proj, tpl.project_id)
                     if tpl.project_id is not None else None)
    _tpl_kind = _tpl_proj_row.kind if _tpl_proj_row else None
    if _tpl_kind == "private":
        _member_ok = sub.holder_id == tpl.owner_id
    elif _tpl_kind == "public":
        _member_ok = False
    else:
        _member_ok = await can_use_project_credentials(
            db, sub.holder_id, tpl.project_id)
    if not _member_ok:
        if _tpl_kind == "public":
            raise _pf("auth",
                      "公共模板不能直接调度(AC-50):请先复制到你的普通"
                      "项目并确认订阅",
                      pause_reason="public_template")
        raise _pf("auth",
                  "模板已转为私有,或持有人已不在模板所属项目成员中 —— "
                  "执行已暂停;满足条件后请重新确认订阅",
                  pause_reason="made_private")
    # §11.5 同区不变量与目标执行权
    if tpl.project_id != scen.project_id:
        raise _pf("auth",
                  "模板与执行目标不在同一项目(§11.5 同区不变量)—— "
                  "执行已暂停;请将模板迁入目标项目或重建模板后重新确认"
                  "订阅",
                  pause_reason="made_private")
    _holder = await db.get(User, sub.holder_id)
    if _holder is None or not await _crs(
            db, _holder, scenario_id=scen.scenario_id,
            owner_id=scen.owner_id, project_id=scen.project_id):
        raise _pf("auth",
                  "持有人已无目标场景执行权(模板已转为私有,或已不在"
                  "目标项目成员中)—— 执行已暂停;满足条件后请重新确认"
                  "订阅",
                  pause_reason="made_private")


async def _ctx_config_env(db, sub, tpl, scen, scheme_payload, definition,
                           bindings, sub_ctx):
    """0072 执行配置绑定解析(配置行与指纹组块取上面那一次解析;配置行
    用不了在这里按原口径收口 —— 位置不变)+ S2.1 模板环境。
    模板自身的身份条目分属多个环境是配置问题 → 暂停 precheck_config;
    其余异常是基础设施故障 → 本轮失败(channel)、订阅不暂停;合法的
    「无环境」(标签链全空)照旧继续后续业务校验。

    模板环境按**声明身份**解析(台账 §3.159 D4:维持现状口径 —— 直引
    身份的换用不计,跨环境换用守卫不动);参与者标签不是身份条目、没有
    环境可解,映射后的条目计入。上下文解析失败的那一路退回声明身份
    (走不到装载,换用闸先收口)。"""
    from ..services.exec_config import ExecConfigNotFound
    from ..services.service_aliases import exec_auth_aliases_of_definition
    from .env_chain import EnvMixed as _EnvMixed

    if isinstance(sub_ctx.error, ExecConfigNotFound):
        # 只有这一类在这里收口;其余领域错误留给换用闸(排在同意闸之后)
        raise _pf("auth",
                  f"执行配置不可用: {sub_ctx.error} —— 订阅已暂停;请修复"
                  "绑定或重新确认后恢复",
                  pause_reason="precheck_config") from sub_ctx.error
    _cfg_block = sub_ctx.block
    try:
        tpl_env = await _ir._template_env(
            db, scen, scheme_payload, identity_names=(
                [sub_ctx.ctx.participant_map.get(a, a)
                 for a in sub_ctx.ctx.auth_aliases]
                if sub_ctx.ctx is not None else
                list(await exec_auth_aliases_of_definition(
                    db, definition, bindings))))
    except _EnvMixed as e:
        raise _pf(
            "auth",
            f"模板的身份条目分属多个环境({e}) —— 同一次执行的地址/登录口/"
            "版本线必须落同一标签;订阅已暂停;请统一这些身份条目的标签,"
            "或改用项目/平台默认后恢复",
            pause_reason="precheck_config") from None
    except Exception as e:
        raise _pf("channel", f"模板环境解析失败,本轮未执行: {e}") from e
    return _cfg_block, tpl_env


async def _ctx_consent_slot(db, tpl, sub, scen, scheme, scheme_payload,
                            bindings, row_dict, definition, _cfg_block,
                            sub_ctx, tpl_env):
    """W0a③ 同意闸(恒生效)+ 0072 换池取用与圈定即承诺 + 跨环境换用的
    最小保护。指纹输入一处装齐(目标身份、凭证默认命中、行级绑定、方案
    身份、执行配置与参与者两个组块;环境与地址是刚解析的那一份)—— 与
    确认摘要、确认提交、收口重算同一装袋(integration_context)。DTO 里的
    确认投影与方案身份也取这一份:同一次解析里这两个事实不再算第二遍。
    换用表取上面那一次解析的结果(领域错误在这里、按原口径收口 —— 位置
    不变),圈定检查与装载(prepare_exec(slot_map=…))消费同一份。
    返回 (指纹输入, 指纹, 别名地址, 配置选择, 换用表)。"""
    from . import participants as _pa
    from .execution_context import CONTEXT_ERRORS
    from .service_aliases import BindingAliasInvalid

    try:
        alias_urls = await _ir._alias_urls_of(db, scen.payload, tpl_env)
    except Exception as e:
        raise _pf("channel", f"服务地址解析失败,本轮未执行: {e}") from e
    inputs = await _ic.consent_inputs(
        db, tpl, scen, scheme=scheme, scheme_payload=scheme_payload,
        bindings=bindings, row_dict=row_dict,
        confirmation=_ir.confirmation_of_subscription(sub),
        exec_config=_cfg_block, template_env=tpl_env, alias_urls=alias_urls,
        participants=sub_ctx.participants)
    fp = inputs.fingerprint()
    if (sub.consent_fingerprint or "") != fp:
        raise _pf("auth",
                  "模板内容已变更(场景/方案/数据集/服务地址/执行配置/参与者映射),"
                  "请重新确认订阅后恢复执行",
                  pause_reason="template_changed")

    _cfg_choice = sub_ctx.exec_cfg
    # 换用目标在确认之后被删 / 重指 → 订阅暂停 precheck_config(与圈定
    # 未覆盖同款收口),不静默回退成「按声明身份执行」—— 那会把另一条
    # 有效的换用一起丢掉,无人值守的订阅更是拿不到「执行身份 ≠ 授权
    # 意图」的任何提示;基础设施故障不吞 —— 交给任务体外层的解析段
    # 兜底(本轮失败、订阅不暂停,保住重试能力)。上下文的其余领域错误
    # (组合缺失、参与者撞名 / 映射失效)在同一位置收口(台账 §3.159 D2)。
    try:
        if sub_ctx.error is not None:
            raise sub_ctx.error
    except BindingAliasInvalid as e:
        raise _pf(
            "auth",
            f"绑定配置的换用已失效({e.service} → {e.alias}),"
            f"{e.message} —— 订阅已暂停;请修执行配置后恢复",
            pause_reason="precheck_config") from None
    except CONTEXT_ERRORS as e:
        raise _context_pause(e) from None
    ctx = sub_ctx.ctx
    # 步骤引用了参与者、生效配置里没有这一格的映射:无人值守的派发同样
    # 暂停 precheck_config 并点名(D2)—— 库场景的派发面在这里 409
    # participant_unmapped
    if ctx.participant_gaps:
        raise _pf(
            "auth", _pa.unmapped_message(ctx.participant_gaps)
            + " —— 订阅已暂停;指定后自动恢复",
            pause_reason="precheck_config")
    _cfg_slot = dict(ctx.slot_map)
    if _cfg_choice is not None and _cfg_choice.circled:
        _off = sorted(set(ctx.folded) - set(_cfg_choice.circled))
        if _off:
            raise _pf("auth",
                      f"绑定配置的圈定未覆盖取用身份: {','.join(_off)}"
                      " —— 订阅已暂停;请修圈定或重绑后恢复",
                      pause_reason="precheck_config")

    # 跨环境换用的最小保护(2026-12-18 第十一份评审 P1-01):集成链的
    # 环境与业务地址按模板的声明身份解析(上面的 tpl_env / alias_urls,
    # 订阅确认指纹同此),账户与登录口却按换用后的条目走 —— 换用跨环境
    # 时执行器收到「换用侧的账户 + 模板环境的业务地址」(红用例实测:
    # 装载 B 的账户,地址仍是 A 所在环境的)。长期做法是确认 / 摘要 /
    # 指纹 / 预检 / 装载统一按最终身份定环境 —— 牵动订阅知情同意指纹,
    # 只改派发一处会与确认时的指纹不一致(评审的对照实测:暂停
    # template_changed),随 Runner 拆分做;在那之前先明确阻断:换用后
    # 的最终身份与模板环境不一致、或自身分属多个环境 → 暂停
    # precheck_config,不装载、不出执行器请求。环境解析的基础设施故障
    # 不吞:本轮失败、订阅不暂停(channel,保住重试)。第十二份评审起
    # 确认摘要 / 确认提交 / 恢复三个面复用同一判定(cross_env_swap_of),
    # 不再让用户确认出一份必然无法运行的订阅。
    if _cfg_slot:
        # 基础设施故障:本轮失败、不暂停(重新抛出领域失败,不是盲接)
        try:
            _cross = await cross_env_swap_of(
                db, scen, definition, bindings, _cfg_slot, tpl_env,
                resolved=ctx)
        except Exception as e:
            raise _pf("channel",
                      f"换用后的执行环境解析失败,本轮未执行: {e}") from e
        if _cross is not None:
            raise _pf("auth", cross_env_swap_message(
                *_cross, face="dispatch"), pause_reason="precheck_config")
    return inputs, fp, alias_urls, _cfg_choice, _cfg_slot


async def _ctx_cred_gate(db, sub, tpl, scen, definition, bindings,
                         _cfg_slot, tpl_env) -> int | None:
    """凭证池一次解析,往下都用这一份:预检硬门、装载、首行账号列、DTO
    此前各算一次(一次派发最多 4 次),成员关系在中间被改时四处可能
    各说各话;现在的值 = 原来第一次(硬门)那一次。M3 §8.5 预检硬门 ——
    与装载同一份换用表(2026-12-18 第十份评审 P1-02:此前这里漏传,
    硬门查的是被换掉的声明身份,只有换用目标有账户的合法订阅被暂停
    missing_credential、要求登记一个不会用的账户)。"""
    from .run_gate import (
        _GATE_CREDENTIAL_CODES,
        PrecheckGateError,
        precheck_hard_gate,
    )

    holder = sub.holder_id
    cred_project_id = await _ir.instance_cred_project_id(db, sub, tpl)
    try:
        await precheck_hard_gate(
            db, project_id=scen.project_id,
            definition=definition,
            user_id=holder or -1, bindings=bindings,
            slot_map=_cfg_slot or None,
            cred_project_id=cred_project_id,
            env=tpl_env)
    except PrecheckGateError as e:
        _reason = ("missing_credential" if e.code in _GATE_CREDENTIAL_CODES
                   else "precheck_config")
        raise _pf("auth", f"预检未过({e.code}): {e.message}",
                  pause_reason=_reason) from e
    return cred_project_id


async def _ctx_prepare(db, sub, scen, holder, bindings, row_dict,
                       tpl_env, _cfg_slot, _cfg_choice, cred_project_id):
    """N1 归一:装载准备统一 prepare_exec(strict)+ M2b Q3 首行账号列
    覆盖。行绑定失败按 missing_credential 收口;订阅执行数据集敏感列剥
    (原件不动,指纹按原行算)。返回 (装载结果, 剥好的行)。"""
    from ..services.exec_config import (
        carry_overrides_for,
        carry_removals_for,
    )
    from ..services.scenario_store import strip_sensitive_columns
    from .run_prepare import (
        AuthResolveError,
        MissingAuthAliases,
        apply_row_bindings,
        lookup_row_bindings,
        prepare_exec,
        resolve_row_bindings,
        row_binding_refs,
        strip_row_binding_columns,
    )

    _ui_fs = ((scen.payload or {}).get("ui") or {}).get("fieldStates") or {}
    try:
        prep = await prepare_exec(
            _ir.db_module.SessionLocal, scen.payload,
            owner_id=holder or -1, bindings=bindings,
            ui_field_states=_ui_fs,
            auth_policy="strict", resolve_mode="none",
            scenario_owner_id=scen.owner_id,
            environment=tpl_env,
            project_id=scen.project_id,
            slot_map=_cfg_slot or None,
            exec_carry_overrides=carry_overrides_for(_cfg_choice),
            exec_carry_removals=(
                {k: list(v) for k, v in
                 (carry_removals_for(_cfg_choice) or {}).items()}
                if _cfg_choice is not None else None),
            cred_project_id=cred_project_id)
    except MissingAuthAliases as e:
        raise _pf("auth", f"缺少凭证: {','.join(e.missing)}",
                  pause_reason="missing_credential") from e
    except AuthResolveError as e:
        raise _pf("auth", f"凭证解析失败: {e}",
                  pause_reason="missing_credential") from e

    # M2b Q3 首行账号列覆盖
    _refs = row_binding_refs(row_dict)
    row_over: dict = {}
    if _refs:
        _hit, _miss, _amb = await lookup_row_bindings(
            db, holder, set(_refs.items()), cred_project_id=cred_project_id)
        if _miss or _amb:
            raise _pf("auth",
                      "数据集账号列缺少/歧义绑定: " + ",".join(
                          f"{sl}={al}" for sl, al in (_miss + _amb)),
                      pause_reason="missing_credential")
        try:
            row_over = await resolve_row_bindings(
                _ir.db_module.SessionLocal, holder, set(_refs.items()),
                cred_project_id=cred_project_id)
        except AuthResolveError as e:
            raise _pf("auth", f"凭证解析失败: {e}",
                      pause_reason="missing_credential") from e
        prep.resolved_auths = apply_row_bindings(
            prep.resolved_auths, row_dict, row_over)
    row_dict = strip_row_binding_columns(row_dict)
    if row_dict and sub.holder_id != scen.owner_id:
        # authz W6:订阅执行数据集敏感列剥(原件不动,指纹按原行算)
        row_dict = strip_sensitive_columns([row_dict])[0]
    return prep, row_dict


async def _ctx_dto(db, sub, scen, scheme, row_dict, prep, inputs,
                   fp, alias_urls, _cfg_block, _cfg_slot, tpl_env,
                   cred_project_id) -> dict:
    """解析产物 DTO:确认投影、配置组块、方案身份、别名地址、账户引用与
    credential_version、carry 快照、跨次状态注入后的转换目标。秘密
    (用户名/口令/token)不进 DTO,只记账户引用与 credential_version,
    物化发生在握手成功前的装载段(:func:`load_secrets`)。JsonVar
    序列化归一(UUID/datetime 等以字符串落盘;DTO 与审计不写明文,
    秘密只在 resolved_auths 的进程内生命周期)。"""
    from . import plate_client
    from .run_prepare import compose_scenario

    # 账户引用 + credential_version(DTO 无秘密;装载按版本对账)
    accounts = await _account_refs_of(db, prep.resolved_auths)
    # 跨次状态注入(state_vars 先注入、数据集行覆盖)
    composed = compose_scenario(
        scen.payload, {**(sub.state_vars or {}), **row_dict})
    converted = (await plate_client.convert(composed)).get("converted") or {}

    dto = {
        "confirmation": inputs.confirmation,
        "execConfig": {"id": sub.exec_config_id,
                       "revision": sub.exec_config_revision,
                       "block": _cfg_block or None},
        "schemeIdentity": inputs.scheme_identity,
        "schemePayloadVersion": getattr(scheme, "revision", None)
        if scheme is not None else None,
        "aliasUrls": alias_urls,
        "accounts": accounts,
        "slotOverrides": _cfg_slot or {},
        "carry": _prep_carry_snapshot(prep.carry_ctx),
        "convertedTarget": converted,
        "environment": tpl_env,
        "credProjectId": cred_project_id,
        "scenarioOwnerId": scen.owner_id,
        "scenarioProjectId": scen.project_id,
        "datasetRow": row_dict,
        "loginFacts": _login_facts_of(prep.resolved_auths),
        "fingerprintSource": "consent:" + fp,
    }
    return json.loads(json.dumps(dto, ensure_ascii=False, default=str))


async def parse_execution_context(db, sub, tpl, scen) -> dict:
    """解析不可变 DTO(集成派发的全部前置闸,锁外执行;本函数是唯一
    一份 —— 旧实现 ``integration_runner.run_instance`` 已随 S13 清理
    删除)。

    闸序:方案固化 UID → blocked → working →
    webhook 复核 → 成员/可见性 → 同区 → 目标执行权 → 执行配置绑定 →
    同意指纹 → 换用闸(换用失效 / 组合缺失 / 参与者撞名、映射失效、缺口)
    → 圈定即承诺 → 预检硬门 → prepare_exec → 行绑定覆盖。
    任一失败抛 :class:`ParseFailure`(调用方按原因收口)。

    产物是 DTO,不当场物化 case;
    秘密(用户名/口令/token)不进 DTO,只记账户引用与 credential_version,
    物化发生在握手成功前的装载段(:func:`load_secrets`)。
    """
    now = _ir._now()
    scheme, scheme_payload, bindings, row_dict, definition, sub_ctx = \
        await _ctx_scheme_shape(db, sub, tpl, scen)
    await _ctx_token_recheck(
        db, tpl, sub, scen, definition, scheme_payload, sub_ctx, now)
    await _ctx_member_gates(db, tpl, sub, scen)
    _cfg_block, tpl_env = await _ctx_config_env(
        db, sub, tpl, scen, scheme_payload, definition, bindings, sub_ctx)
    inputs, fp, alias_urls, _cfg_choice, _cfg_slot = await _ctx_consent_slot(
        db, tpl, sub, scen, scheme, scheme_payload, bindings, row_dict,
        definition, _cfg_block, sub_ctx, tpl_env)
    cred_project_id = await _ctx_cred_gate(
        db, sub, tpl, scen, definition, bindings, _cfg_slot, tpl_env)
    holder = sub.holder_id
    prep, row_dict = await _ctx_prepare(
        db, sub, scen, holder, bindings, row_dict,
        tpl_env, _cfg_slot, _cfg_choice, cred_project_id)
    return await _ctx_dto(
        db, sub, scen, scheme, row_dict, prep, inputs,
        fp, alias_urls, _cfg_block, _cfg_slot, tpl_env, cred_project_id)




async def _account_refs_of(db, resolved_auths: list) -> list[dict]:
    """resolved_auths(list[ResolvedAuth])→ 账户引用(无秘密)。

    ``ResolvedAuth.binding_id`` 即账户行 id(run_prepare._materialize_
    identities 同款);credential_version 单批补读 —— DTO 只存引用与
    版本,秘密装载 (:func:`load_secrets`) 按 ``id + credential_version``
    命中,装载到握手之间版本仍可能变化,由握手在账户行锁下复验。
    """
    from ..models.auth_account import AuthAccount
    auths = [ra for ra in (resolved_auths or []) if getattr(ra, "alias", None)]
    acc_ids = {ra.binding_id for ra in auths if ra.binding_id is not None}
    versions: dict[int, int] = {}
    if acc_ids:
        rows = (await db.execute(
            select(AuthAccount.id, AuthAccount.credential_version)
            .where(AuthAccount.id.in_(acc_ids)))).all()
        versions = {aid: int(v) for aid, v in rows}
    refs: list[dict] = []
    for ra in auths:
        refs.append({
            "alias": ra.alias,
            "account_id": ra.binding_id,
            "credential_version": versions.get(ra.binding_id or -1),
            "url": getattr(ra, "url", None),
            "token_type": getattr(ra, "token_type", None),
            "expires_in": getattr(ra, "expires_in", None),
        })
    return refs


def _login_facts_of(resolved_auths: list) -> dict:
    """逐行登录口判定事实(DTO 只记事实,不记秘密)。"""
    facts = {}
    for ra in (resolved_auths or []):
        alias = getattr(ra, "alias", None)
        if alias:
            facts[alias] = {
                "hasUsername": bool(getattr(ra, "username", None)),
                "hasPassword": bool(getattr(ra, "password", None)),
                "tokenType": getattr(ra, "token_type", None),
            }
    return facts


def _prep_carry_snapshot(carry_ctx) -> dict:
    """carry 快照(业务数据;prepare_exec 故障降级 None)。

    CarryContext 是纯值冻结数据类(run_materialize §4.1:step_fields /
    service_bindings / global_defaults 三字段全 JSON 值),按字段展平
    存 DTO;消费端 :func:`_carry_of_dto` 重建同构数据类 —— 与
    resolved_auths「快照存引用 + 秘密另装」同一恢复语义(step_fields 的
    步骤下标经 JSON 往返后还原成整数,还原只有 execution_snapshot 一处)。"""
    if carry_ctx is None:
        return {}
    if isinstance(carry_ctx, dict):   # 旧/测试注入形态:原样净化
        return json.loads(json.dumps(carry_ctx, ensure_ascii=False,
                                     default=str))
    return {
        "step_fields": getattr(carry_ctx, "step_fields", None) or {},
        "service_bindings": (getattr(carry_ctx, "service_bindings", None)
                             or {}),
        "global_defaults": getattr(carry_ctx, "global_defaults", None) or {},
    }


def _carry_of_dto(dto: dict):
    """DTO carry 快照 → CarryContext(空快照 → None,零注入)。恢复期从
    快照行读回的 DTO 经过了 JSON 往返,步骤下标是字符串键 —— 还原与库
    场景链同一处实现(:func:`execution_snapshot.carry_of_snapshot`)。"""
    from .execution_snapshot import carry_of_snapshot

    return carry_of_snapshot((dto or {}).get("carry"))


async def load_secrets(db, accounts: list[dict]) -> list | None:
    """按 ``WHERE id=:id AND credential_version=:v`` 装载秘密(无 DTO 持久化)。

    返回 ResolvedAuth 列表(materialize_run_copy 消费形态);任一账户
    版本不符(凭证在装载后、握手前被改写)返回 None —— 调用方按
    ``credential_changed_during_dispatch`` 收口:执行按键封口后失败,
    订阅不停,下一次到期重新解析(计划「锁序与启动授权」)。无账户行
    的引用(理论上不出现:strict 解析恒有账户行)同样返回 None,由
    调用方回恢复窗口重解析。
    """
    from ..core.security import fernet_decrypt
    from ..models.auth_account import AuthAccount
    from .run_prepare import ResolvedAuth

    out: list = []
    for ref in accounts or []:
        acc_id = ref.get("account_id")
        if acc_id is None:
            return None
        row = (await db.execute(
            select(AuthAccount).where(
                AuthAccount.id == int(acc_id),
                AuthAccount.credential_version ==
                int(ref.get("credential_version") or 0)))
        ).scalar_one_or_none()
        if row is None:
            return None
        try:
            password = fernet_decrypt(row.password_enc)
        except Exception as e:  # noqa: BLE001
            logger.warning("integration_dispatch: 账户 %s 解密失败: %s",
                           acc_id, e)
            return None
        out.append(ResolvedAuth(
            alias=ref["alias"], url=ref.get("url") or "",
            username=row.username, password=password,
            token_type=row.token_type or "Bearer",
            expires_in=row.expires_in or 0,
            account_fields=dict(row.account_fields or {})))
    return out


# ── 冻结(短事务:锁 Subscription → Execution → 任务行)─────────────

async def lock_parent_and_check_attempt(db, execution_id: int,
                                        attempts: int) -> Execution | None:
    """Integration 写面的统一围栏(计划 3B):事务内锁父 Execution 行并
    比较 ``execution_jobs.attempts`` —— 失配(旧 worker 迟到复活)即
    返回 None,调用方零写入。任务路径与 Integration 比较的是同一个
    ``execution_jobs.attempts``,不存在第二套 attempt。
    """
    ex = await db.get(Execution, execution_id, with_for_update=True)
    if ex is None:
        return None
    job_attempts = (await db.execute(
        select(ExecutionJob.attempts).where(
            ExecutionJob.execution_id == execution_id))).scalar()
    if job_attempts is None or int(job_attempts) != int(attempts):
        return None
    return ex


async def freeze_execution(db, execution_id: int, attempts: int,
                           dto: dict) -> bool:
    """冻结:锁 Subscription、Execution、任务行,复验订阅仍 running、
    Execution 仍 queued、attempt 是本人;写执行上下文(解析 DTO 持久化于
    execution_context_snapshot),推进 running 后提交。

    失配即零写入返回 False(旧 attempt 的冻结写入零行 —— 验收 10a)。
    """
    ex = await db.get(Execution, execution_id, with_for_update=True)
    if ex is None or ex.status != STATUS_QUEUED or ex.launch_id:
        return False
    job_attempts = (await db.execute(
        select(ExecutionJob.attempts).where(
            ExecutionJob.execution_id == execution_id))).scalar()
    if job_attempts is None or int(job_attempts) != int(attempts):
        return False
    sub = await db.get(IntegrationSubscription, ex.subscription_id,
                       with_for_update=True)
    if sub is None or sub.state != STATUS_RUNNING:
        return False
    ex.status = STATUS_RUNNING
    snap = (await db.execute(
        select(ExecutionSnapshot)
        .where(ExecutionSnapshot.execution_id == execution_id))).scalar_one_or_none()
    if snap is None:
        db.add(ExecutionSnapshot(execution_id=execution_id,
                                 source_snapshot={},
                                 execution_context_snapshot=dto))
    else:
        snap.execution_context_snapshot = dto
    await db.commit()
    await _trip("freeze_committed")
    return True


async def load_frozen_dto(db, execution_id: int) -> dict | None:
    """恢复期同键重建直接取 DTO(不再调 plate)。"""
    snap = (await db.execute(
        select(ExecutionSnapshot.execution_context_snapshot)
        .where(ExecutionSnapshot.execution_id == execution_id))).scalar()
    return snap if isinstance(snap, dict) else None


# ── 取槽与签发 ───────────────────────────────────────────────

class ExecutorHandle:
    """签发/握手/续接使用的执行器会话面(测试可整体替换 _acquire_executor)。

    绑定一个通道槽位与其上的 ServerSession;实例行的登记(含 PID 与
    进程创建时刻)由 ServerSession.start 在拉起时完成,本句柄只携带
    instance_id 与 epoch 供签发/取消对账。
    """

    def __init__(self, slot, session) -> None:
        self.slot = slot
        self.session = session
        self.instance_id: str | None = getattr(slot, "instance_id", None)

    @property
    def epoch(self) -> int | None:
        return getattr(self.slot, "epoch", None)

    async def post_run(self, body: dict, *, timeout: float):
        return await self.session.keyed_post_run(body, timeout=timeout)

    async def key_query(self, execution_key: str, fingerprint: str | None):
        return await self.session.key_query(execution_key, fingerprint)

    async def seal_key(self, execution_key: str):
        return await self.session.seal_key(execution_key)

    async def iter_events(self, run_id: str, last_event_id: int | None):
        async for ev in self.session.iter_run_events(run_id, last_event_id):
            yield ev

    async def cancel_run(self, run_id: str) -> bool:
        return await self.session.cancel(run_id)

    async def close(self) -> None:
        """槽位会话关闭(换代/实例重建路径);借还语义由通道池管理。"""
        try:
            await self.session.close()
        except Exception as e:  # noqa: BLE001
            logger.warning("integration_dispatch: 执行器会话关闭异常: %s", e)


async def _acquire_executor(execution_id: int) -> ExecutorHandle:
    """取槽(记下 execution_id —— 接手的 worker 与收口路径按执行找回并
    归还);槽上无活会话则拉起新执行器(实例行随 start 登记)。"""
    slot = await _ir.channels.acquire_for_execution(execution_id)
    session = slot.session
    if session is None or not getattr(session, "is_alive", lambda: True)():
        if session is not None:
            try:
                await session.close()
            except Exception as e:  # noqa: BLE001
                logger.debug("integration_dispatch: 旧会话关闭异常: %s", e)
        session = await _ir.channels.start_slot_session(slot)
    return ExecutorHandle(slot, session)


def _release_executor(execution_id: int) -> None:
    """释放槽位(容量占用 409 的回滚路径;收口路径不释放——收口后才归还)。"""
    _ir.channels.release_for_execution(execution_id)


class IssueOutcome:
    """签发结果(ISSUED=launch_id 已提交;CANCELED=签发事务内复验到
    取消位,零签发;STALE=订阅/执行状态变化,本 attempt 放弃)。"""

    ISSUED = "issued"
    CANCELED = "canceled"
    STALE = "stale"
    REBUILD = "rebuild"       # issued_count 达阈值 → 回滚,先换代再重新签发


async def issue_on_instance(db, execution_id: int, attempts: int,
                            handle: ExecutorHandle) -> str:
    """签发短事务:锁 Subscription、Execution、任务行,取实例行 FOR
    UPDATE,复验 running、租约、attempt、无取消位且 launch_id 为空;
    实例行锁内读 issued_count,达到阈值的回滚本事务、先换代,再用新
    实例重新进入签发(调用方重试);未达的写入 launch_id 与目标实例、
    epoch,并把 issued_count 加一,同一事务提交。

    签发标记(launch_id = 平台幂等键)提交之前不得发出 POST;只有未
    签发的执行进入这个事务:已签发执行的重发不进它,也不计数。
    """
    ex = await db.get(Execution, execution_id, with_for_update=True)
    if ex is None or ex.launch_id or ex.status != STATUS_RUNNING:
        return IssueOutcome.STALE
    job = (await db.execute(
        select(ExecutionJob.attempts, ExecutionJob.cancel_requested)
        .where(ExecutionJob.execution_id == execution_id))).first()
    if job is None or int(job[0]) != int(attempts):
        return IssueOutcome.STALE
    if job[1]:
        return IssueOutcome.CANCELED
    sub = await db.get(IntegrationSubscription, ex.subscription_id,
                       with_for_update=True)
    if sub is None or sub.state != STATUS_RUNNING:
        return IssueOutcome.STALE
    inst = await active_instance(db, handle.instance_id)
    if inst is None:
        return IssueOutcome.STALE          # 实例行不在(换代中),调用方重取
    # populate_existing 必带:上一行 SELECT 已把实例行装进会话身份映射,
    # 缺省会直接命中缓存而不发 FOR UPDATE —— 并发签发就不再串行判定
    inst = await db.get(type(inst), inst.id, with_for_update=True,
                        populate_existing=True)
    if inst.status != "active" or int(inst.issued_count) >= ISSUE_THRESHOLD:
        # 阈值到达:回滚本事务,调用方先换代再用新实例重新进入签发
        await db.rollback()
        return IssueOutcome.REBUILD
    ex.launch_id = secrets.token_hex(16)
    ex.executor_instance_id = inst.id
    ex.executor_instance_epoch = inst.epoch
    inst.issued_count = int(inst.issued_count) + 1
    await db.commit()
    await _trip("issue_committed")
    return IssueOutcome.ISSUED


# ── 握手(持锁 POST;等待上限远小于任务租约)───────────────────

class HandshakeResult:
    ACCEPTED = "accepted"                 # 200 → accepted 提交
    RESPONSE_LOST = "response_lost"      # 无响应/断连/超时 → unknown
    CAPACITY = "capacity"                 # 409 one_run_at_a_time → 退避重试
    SEALED = "sealed"                     # 409 execution_key_closed
    KEY_CONFLICT = "key_conflict"         # 409 execution_key_conflict
    INVALID = "invalid"                   # 422 校验错误 → failed
    REJECTED_503 = "rejected_503"        # 执行器受理后没能启动 run
    AUTH_REJECTED = "auth_rejected"       # 401 → 实例已换代
    CREDENTIAL_CHANGED = "credential_changed"
    CANCELED = "canceled"                 # 锁内复验到取消位 → 零 POST


def _post_body(dto: dict, resolved_auths: list) -> dict:
    """POST /runs 载荷:plate convert 后的目标 + 逐行登录口秘密(物化
    产物),幂等键与指纹按 3B 契约(M10 形态 + executionId/fingerprint)。"""
    from .run_materialize import materialize_run_copy
    case = materialize_run_copy(
        dto.get("convertedTarget") or {},
        resolved_auths=resolved_auths,
        carry_context=_carry_of_dto(dto),
        alias_base_urls=dto.get("aliasUrls") or {})
    return {
        "target": case,
        "options": {},
        "executionId": dto.get("launchKey"),
        "fingerprint": dto.get("requestFingerprint"),
    }


async def load_secrets_for_handshake(db_factory, accounts: list) -> list | None:
    """握手前的秘密装载(锁外、独立会话;按 id+credential_version 命中)。"""
    from ..core import db as db_module
    async with db_module.SessionLocal() as s:
        return await load_secrets(s, accounts)


async def handshake(db_factory, execution_id: int, attempts: int,
                    handle: ExecutorHandle, dto: dict) -> tuple[str, dict]:
    """握手:一个事务内按锁序(Subscription → Execution → 任务 → 实例
    → 授权输入)完成启动授权重验,持锁发出 POST /runs 并等它返回,等待
    上限收敛到远小于任务租约;返回 runId 即写 accepted 与 executor_run_id
    并提交(仅返回值分类,收口动作归调用方)。

    重验清单(计划「锁序与启动授权」的 Integration 投影):Subscription
    与 Execution 均为 running、本轮租约与 attempt、无取消位、实例 epoch
    未变、users.is_active、账户行 credential_version 与 DTO 一致(FOR
    SHARE,按 account_id 升序)。秘密装载在锁外完成;握手事务内只做
    行锁复验,不持锁解密。
    """
    resolved = await load_secrets_for_handshake(db_factory, dto.get("accounts"))
    if resolved is None:
        return HandshakeResult.CREDENTIAL_CHANGED, {}

    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is None or ex.status != STATUS_RUNNING or not ex.launch_id:
            return HandshakeResult.CREDENTIAL_CHANGED, {}
        job = (await db.execute(
            select(ExecutionJob.attempts, ExecutionJob.cancel_requested)
            .where(ExecutionJob.execution_id == execution_id))).first()
        if job is None or int(job[0]) != int(attempts):
            return HandshakeResult.CREDENTIAL_CHANGED, {}
        if job[1]:
            # 签发提交之后、取得锁之前到达的取消在此被看到:零 POST,
            # 按键封口后 canceled 收口(验收 10e ③)
            return HandshakeResult.CANCELED, {}
        sub = await db.get(IntegrationSubscription, ex.subscription_id,
                           with_for_update=True)
        if sub is None or sub.state != STATUS_RUNNING:
            return HandshakeResult.CREDENTIAL_CHANGED, {}
        inst = await active_instance(db, handle.instance_id)
        if inst is None or int(inst.epoch) != int(handle.epoch or -1):
            return HandshakeResult.AUTH_REJECTED, {}
        # 账户行 FOR SHARE 复验 credential_version(按 account_id 升序)
        from ..models.auth_account import AuthAccount
        # H3:在职判定与认领闸同谓词(系统账号豁免)—— 认领后、握手前被
        # 停用的仍在此拒发,订阅回 idle 后由下一拍认领闸按 holder_inactive 暂停
        if await _holder_inactive(db, sub):
            return HandshakeResult.AUTH_REJECTED, {}
        for ref in sorted(dto.get("accounts") or [],
                          key=lambda r: int(r.get("account_id") or 0)):
            acc_id = ref.get("account_id")
            if acc_id is None:
                continue
            row = (await db.execute(
                select(AuthAccount.credential_version)
                .where(AuthAccount.id == int(acc_id))
                .with_for_update(read=True))).scalar()   # FOR SHARE
            if row is None or int(row) != int(ref.get("credential_version")
                                             or 0):
                # 版本不一致:零发送,执行按键封口后按
                # credential_changed_during_dispatch 失败收口,订阅不停
                return HandshakeResult.CREDENTIAL_CHANGED, {}

        body = _post_body({**dto, "launchKey": ex.launch_id,
                           "requestFingerprint": request_fingerprint(dto)},
                          resolved)
        # ── 持锁 POST(有界等待)──
        await _trip("before_post")
        try:
            r = await handle.post_run(body, timeout=HANDSHAKE_TIMEOUT_SEC)
        except Exception as e:  # noqa: BLE001 — 无响应/断连 → response_lost
            logger.warning(
                "integration_dispatch: 握手无响应 execution %s : %s",
                execution_id, e)
            r = None
        await _trip("after_post")

        if r is not None and getattr(r, "status_code", None) == 200:
            run_id = None
            try:
                run_id = r.json().get("runId")
            except Exception as e:  # noqa: BLE001
                logger.debug("integration_dispatch: 应答缺 runId: %s", e)
                run_id = None
            if run_id:
                ex.dispatch_state = "accepted"
                ex.executor_run_id = str(run_id)
                ex.accepted_at = _utcnow()
                await db.commit()
                await _trip("accept_committed")
                return HandshakeResult.ACCEPTED, {"runId": str(run_id)}
            # 200 但无 runId:按校验错误口径收口
            await db.rollback()
            return HandshakeResult.INVALID, {}

        # 非 200:回滚握手事务里的任何痕写,按状态码分类
        await db.rollback()
        code = getattr(r, "status_code", None) if r is not None else None
        detail = {}
        try:
            detail = r.json() if r is not None else {}
        except Exception as e:  # noqa: BLE001
            logger.debug("integration_dispatch: 应答体解析失败: %s", e)
            detail = {}
        if code is None:
            return HandshakeResult.RESPONSE_LOST, {}
        if code == 409:
            dc = detail.get("code") or (detail.get("detail") or {}).get("code")
            if dc == "one_run_at_a_time":
                return HandshakeResult.CAPACITY, detail
            if dc == "execution_key_closed":
                return HandshakeResult.SEALED, detail
            if dc == "execution_key_conflict":
                return HandshakeResult.KEY_CONFLICT, detail
            return HandshakeResult.RESPONSE_LOST, detail
        if code == 422:
            return HandshakeResult.INVALID, detail
        if code == 503:
            return HandshakeResult.REJECTED_503, detail
        if code == 401:
            return HandshakeResult.AUTH_REJECTED, detail
        return HandshakeResult.RESPONSE_LOST, detail


# ── 消费(SSE 续流;写面统一经 lock_parent_and_check_attempt)─────

def _launch_fields_of_finished(ev: dict) -> dict:
    """run.finished 事件 → 计数/details。

    执行器 SSE ``data:`` 帧即事件本体,计数字段在**顶层**(iter_run_events
    yield 的就是已解析帧;演练库 execution 305 实证:按嵌套 ``data`` 读取
    拿到空 fields,exit_code=None 使 classify_outcome 落兜底把全绿 run
    误分类成 contract 失败)。嵌套 ``{"data": {...}}`` 形态保留兼容
    (历史合成载荷)。
    """
    data = ev.get("data") if isinstance(ev, dict) else None
    if not isinstance(data, dict) or \
            ("exit_code" not in data and "total" not in data):
        data = ev if isinstance(ev, dict) else {}
    return {
        "exit_code": data.get("exit_code"),
        "total": data.get("total"),
        "passed": data.get("passed"),
        "failed": data.get("failed"),
        "skipped": data.get("skipped"),
        "attempts": data.get("attempts"),
        "details": data.get("details") or [],
    }


async def max_event_seq(db, execution_id: int) -> int:
    """事件序号从库内 max(seq) 续接(SSE 带 Last-Event-ID)。"""
    seq = (await db.execute(
        select(func.max(_MAXSEQ_TABLE.seq)).where(
            _MAXSEQ_TABLE.execution_id == execution_id))).scalar()
    return int(seq or 0)


async def ingest_events(db, execution_id: int, attempts: int,
                        events: list) -> bool:
    """事件入库(有界批次):事务内锁父 Execution 行并比较 attempts,
    失配即零写入返回 False(旧 attempt 的延迟事件不得覆盖新 attempt)。"""
    ex = await lock_parent_and_check_attempt(db, execution_id, attempts)
    if ex is None:
        return False
    base = await max_event_seq(db, execution_id)
    from ..models.execution import ExecutionEvent as _EE
    for i, ev in enumerate(events, start=1):
        if not isinstance(ev, dict):
            continue
        et = str(ev.get("event_type") or "")
        ts_raw = ev.get("ts") or ev.get("time") or ev.get("timestamp")
        try:
            from ..core.timeutil import parse_utc as _parse
            ts = _parse(ts_raw) if isinstance(ts_raw, str) else None
        except Exception as e:  # noqa: BLE001
            logger.debug("integration_dispatch: 事件时间戳解析失败: %s", e)
            ts = None
        db.add(_EE(
            execution_id=execution_id, seq=base + i,
            ts=ts or _utcnow(), kind="event",
            event_type=et or None,
            unit=ev.get("unit"), attempt=str(ev.get("attempt") or "") or None,
            message=str(ev.get("message") or "")[:2000] or None,
            payload=ev))
    await db.commit()
    return True


async def consume_to_finish(db_factory, execution_id: int, attempts: int,
                            handle: ExecutorHandle,
                            run_id: str) -> dict | None:
    """accepted 后的消费:SSE 续流(序号从库内 max(seq) 续接并带
    Last-Event-ID),直到 run.finished;返回其事件 dict;执行器事件缓冲
    已被回收(SSE 立即结束无 finished)时返回 None —— 由调用方转按键
    摘要收口并标注明细不全。

    消费中途 attempt 失配(租约被回收/新 worker 接管)抛 asyncio.
    CancelledError 由调用方停止本任务体。
    """
    async with db_factory() as db:
        last = await max_event_seq(db, execution_id)
    batch: list = []
    async for ev in handle.iter_events(run_id, last or None):
        batch.append(ev)
        if len(batch) >= 50:
            async with db_factory() as db:
                if not await ingest_events(db, execution_id, attempts, batch):
                    raise asyncio.CancelledError("attempt 失配,停止消费")
            batch = []
        if isinstance(ev, dict) and ev.get("event_type") == "run.finished":
            if batch:
                async with db_factory() as db:
                    if not await ingest_events(db, execution_id, attempts,
                                               batch):
                        raise asyncio.CancelledError("attempt 失配,停止消费")
            return ev
    if batch:
        async with db_factory() as db:
            if not await ingest_events(db, execution_id, attempts, batch):
                raise asyncio.CancelledError("attempt 失配,停止消费")
    return None


# 延迟导入占位(避免模块级循环):max_event_seq 的表引用
# ── 终态事务(执行域唯一终态迁移 + 订阅面同事务)─────────────────

async def _apply_subscription_outcome(
    db, sub, tpl, run_status: str, error: str, *,
    check_status: str = "unknown", check_message: str = "",
    outputs: dict | None = None, duration_ms: int = 0,
    pause_reason: str | None = None,
) -> dict:
    """订阅面状态机(`_finish` 的移植与归一;**不提交**,提交归调用方)。

    返回摘要 {auto_paused, notify_check, prev_run, prev_check, run_ok,
    paused_detail} —— 提交后的时间线/通知由 :func:`_post_commit_effects`
    消费。canceled 不计入 fail_streak(计划 3B 取消口径)。

    两类写入在这里分开(S13 迁移旧用例时补回的区分):
    * 运行结果(含鉴权类失败):写 last_run_at / run_status,按结果累计
      fail_streak;
    * 运维态暂停 —— 同意闸族(template_changed / scheme_blocked /
      public_template / made_private):只写 state / paused_reason /
      last_error,不动运行结论、不计失败(与认领闸 ``holder_inactive``
      同口径)。重新确认不清零 fail_streak,记了会提前触发连续失败
      告警与自动暂停。
    手动启动前留下的暂停原因「保留到本轮终态」:收口回 idle 时清掉。
    """
    from ..core.timeutil import ensure_aware, iso_utc_z
    from .webhook_outbox import enqueue_integration_event

    now = _utcnow()
    prev_check = sub.check_status or ""
    prev_run = sub.run_status or ""
    prev_outputs_json = _ir._json_of(sub.last_outputs)
    prev_last_run = sub.last_run_at
    # ① 前捕获:执行在飞期间已落下的暂停(暂停写面/手动启动前的暂停)
    # —— 本轮终态不自动恢复它(计划「收口时的信号消费」:恢复只经③
    # resume_requested 信号或恢复入口)。dispatch_unknown 例外:非人工
    # 暂停,未决收口后按正常恢复规则重算 due(恢复矩阵「自动恢复」类)
    was_paused = (sub.state == "paused" and bool(sub.paused_reason)
                  and sub.paused_reason != "dispatch_unknown")

    if run_status == "auth" and pause_reason is None:
        pause_reason = "auth_failed"
    consent_gate = pause_reason in _CONSENT_PAUSE_REASONS
    if pause_reason:
        sub.state = "paused"
        sub.paused_reason = pause_reason
    elif was_paused:
        # 暂停保留到本轮终态:状态、原因不动,due 清空(不回调度)
        sub.state = "paused"
        sub.next_run_at = None
    else:
        sub.state = "idle"
        sub.paused_reason = ""      # 本轮终态:启动前的暂停原因到此消费
    sub.running_since = None
    sub.last_error = (error or "")[:500]
    if not consent_gate:
        sub.last_run_at = now
        sub.run_status = run_status

    if run_status == "ok":
        if check_status != (sub.check_status or ""):
            sub.check_changed_at = now
        sub.check_status = check_status
        sub.check_message = (check_message or "")[:500]

    new_outputs = dict(outputs or {})
    _ir._scrub(new_outputs)
    if run_status == "ok":
        changed_out = _ir._json_of(new_outputs) != prev_outputs_json
        if (sub.result_policy != "on_change"
                or check_status != prev_check or changed_out
                or not sub.last_outputs):
            sub.last_outputs = new_outputs

    # canceled/interrupted 不计入 fail_streak(取消是处置;换代收口是
    # 基础设施事件,不是运行失败 —— 验收 10f:只通知一次且不计入);
    # 同意闸族的运维态暂停同理不计
    if consent_gate:
        pass
    elif run_status == "ok":
        sub.fail_streak = 0
    elif run_status not in ("canceled", "interrupted"):
        sub.fail_streak = (sub.fail_streak or 0) + 1
    auto_paused = False
    if (run_status not in ("ok", "canceled", "interrupted")
            and pause_reason is None
            and sub.fail_streak >= _ir.FAIL_STREAK_AUTO_PAUSE):
        sub.state = "paused"
        sub.paused_reason = "fail_streak"
        auto_paused = True

    if (run_status == "ok" and isinstance(sub.state_mapping, dict)
            and sub.state_mapping and new_outputs):
        merged = dict(sub.state_vars or {})
        for src, dst in sub.state_mapping.items():
            if isinstance(dst, str) and dst and src in new_outputs:
                merged[dst] = new_outputs[src]
        sub.state_vars = merged
    try:
        if sub.state != "paused" or not was_paused:
            # 在飞暂停保留分支不重算 due(上面已清空);其余照常重算
            sub.next_run_at = next_fire(sub.trigger_cron, now)
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "integration_dispatch: 订阅 %s 下次调度 cron 解析失败,顺延 1 小时:%s",
            sub.id, e)
        sub.next_run_at = now + timedelta(hours=1)

    notify_check = None
    if run_status == "ok" and sub.check_status in ("pass", "fail"):
        prev_notified = sub.check_notified_status or ""
        if prev_notified in ("pass", "fail"):
            period = _ir._period_seconds(sub.trigger_cron, prev_last_run)
            last_notified = ensure_aware(sub.check_notified_at)
            due = last_notified is None or (
                (now - last_notified).total_seconds() >= period)
            if sub.check_status != prev_notified and due:
                notify_check = sub.check_status
                sub.check_notified_status = sub.check_status
                sub.check_notified_at = now
        else:
            sub.check_notified_status = sub.check_status

    if pause_reason or auto_paused:
        await enqueue_integration_event(
            db, tpl, sub, event_type="integration.paused",
            fields={"reason": pause_reason or "fail_streak",
                    "message": (sub.last_error or "")[:500],
                    "at": iso_utc_z(now)})
    else:
        await enqueue_integration_event(
            db, tpl, sub, event_type="integration.run_finished",
            fields={"runStatus": sub.run_status or "",
                    "checkStatus": sub.check_status or "",
                    "checkMessage": (sub.check_message or "") or None,
                    "error": (sub.last_error or "") or None,
                    "outputs": dict(sub.last_outputs or {})
                    if run_status == "ok" else {},
                    "durationMs": duration_ms,
                    "finishedAt": iso_utc_z(now)})
    return {"auto_paused": auto_paused, "notify_check": notify_check,
            "prev_run": prev_run, "prev_check": prev_check,
            "run_ok": run_status == "ok",
            "pause_reason": pause_reason}


async def _post_commit_effects(sub_id: int, tpl_id: int, summary: dict) -> None:
    """提交后的时间线与通知(独立会话;通知是增强,失败只告警)。"""
    async with _ir.db_module.SessionLocal() as db:
        sub = await db.get(IntegrationSubscription, sub_id)
        tpl = await db.get(IntegrationTask, tpl_id)
        if sub is None or tpl is None:
            return
        run_status = sub.run_status or ""
        pause_reason = sub.paused_reason or ""
        auto_paused = summary.get("auto_paused")
        notify_check = summary.get("notify_check")
        error = sub.last_error or ""
        if pause_reason or auto_paused:
            detail = {"reason": pause_reason or "fail_streak"}
            if auto_paused:
                detail["streak"] = sub.fail_streak
            await _ir._record_activity(db, sub, tpl, "integration.paused",
                                       detail)
        elif summary.get("prev_run") and \
                (summary["prev_run"] == "ok") != (run_status == "ok"):
            await _ir._record_activity(db, sub, tpl, "integration.run_flipped",
                                       {"from": summary["prev_run"],
                                        "to": run_status})
        if (summary.get("run_ok") and summary.get("prev_check") in
                ("pass", "fail") and (sub.check_status or "") in
                ("pass", "fail") and
                sub.check_status != summary["prev_check"]):
            await _ir._record_activity(db, sub, tpl, "integration.check_flipped",
                                       {"from": summary["prev_check"],
                                        "to": sub.check_status})
        # 通知(口径:同意闸族走「需要重新确认」直通通知;其余同运行收口:
        # auth 立即;streak 每 N 次;自动暂停;结论翻转按 D9 节流)
        auth_notify = run_status == "auth"
        consent_gate = pause_reason in _CONSENT_PAUSE_REASONS
        # 本轮结果就是同意闸暂停(与「在飞期间被同意闸暂停、本轮照常收口」
        # 区分:后者不在这里再通知):运维态暂停不改运行结论,run_status
        # 可能仍是上一轮的值,通知闸按原因本身放行
        outcome_consent = summary.get("pause_reason") in _CONSENT_PAUSE_REASONS
        # H3:持有人停用的运维态暂停(认领闸写入)—— 没有运行发生,按原因
        # 本身通知,不看 run_status(上一轮可能是 ok / auth 的任意值)
        holder_inactive = pause_reason == PAUSE_HOLDER_INACTIVE
        streak_notify = (
            run_status not in ("ok", "auth", "canceled") and not auto_paused
            and not consent_gate
            and (sub.fail_streak or 0) >= _ir.FAIL_STREAK_NOTIFY
            and (sub.fail_streak or 0) % _ir.FAIL_STREAK_NOTIFY == 0)
        if (auth_notify or streak_notify or auto_paused
                or notify_check is not None
                or holder_inactive or outcome_consent) and sub.holder_id:
            try:
                from .notifications import create_notification
                if consent_gate:
                    # 同意闸族(非运行失败):通知持有人重新确认
                    title = f"集成任务「{tpl.name}」需要重新确认"
                    body = error[:200]
                elif holder_inactive:
                    title = f"集成任务「{tpl.name}」已暂停"
                    body = error[:200]
                elif auth_notify and pause_reason in (
                        "token_revoked", "token_invalidated",
                        "token_expired", "resource_not_allowed"):
                    title = f"集成任务「{tpl.name}」授权已失效,已暂停"
                    if pause_reason == "token_revoked":
                        body = ("访问令牌已吊销(终态)—— 请在集成详情"
                                "「解绑令牌」转由账号管理;如只是轮换"
                                "请用重新生成")
                    elif pause_reason == "token_invalidated":
                        body = ("访问令牌已失效 —— 在个人设置重新生成后,"
                                "任务自动恢复")
                    elif pause_reason == "token_expired":
                        body = ("访问令牌已到期 —— 在个人设置续期或重新"
                                "生成后,任务自动恢复")
                    else:
                        body = ("超出令牌授权范围 —— 处置说明见任务详情;"
                                "范围恢复后可在集成详情「启动」")
                elif auth_notify:
                    title = f"集成任务「{tpl.name}」凭证失效,已暂停"
                    body = "认证失败(auth)——请在我的凭证中更新凭证后自动恢复"
                elif auto_paused:
                    title = (f"集成任务「{tpl.name}」连续失败 "
                             f"{sub.fail_streak} 次,已自动暂停")
                    body = (error[:160] + ";可在集成详情或功能卡「启动」恢复,"
                            "恢复后失败计数重新累计")
                elif notify_check is not None:
                    if notify_check == "fail":
                        title = f"集成任务「{tpl.name}」检查不通过"
                        body = (sub.check_message
                                or "断言未通过,详见卡片")[0:200]
                    else:
                        title = f"集成任务「{tpl.name}」检查已恢复"
                        body = "检查结论由不通过恢复为通过"
                else:
                    title = f"集成任务「{tpl.name}」连续失败 {sub.fail_streak} 次"
                    body = error[:200]
                await create_notification(
                    db, user_id=sub.holder_id, type_="integration",
                    title=title, body=body, link="/integrations")
                await db.commit()
            except Exception:  # noqa: BLE001 — 通知是增强
                logger.warning("integration_dispatch: notify failed")


async def _consume_closeout_signals(db, sub, tpl, *,
                                    failure_pause: bool) -> bool:
    """收口时的信号消费(计划「收口时的信号消费」四步,同事务):
    ② reconfirmed_pending:按当前内容重算指纹(与派发相同的函数)与
    重确认写入订阅行的同意指纹比较,一致则确认值与指纹保持、清除信
    号;不一致说明重确认之后 Scheme、配置或模板又变了,按
    template_changed 暂停并清除信号,要求重新确认(重算装载失败同按
    失配 —— fail-closed,与同意闸同口径)。
    ③ resume_requested:清除信号,仅当①②没留下失败类暂停原因才恢复
    idle 并重算 due(在飞暂停保留分支在此被信号拉回;本次收口新增了
    失败类原因的,信号作废)。先重确认后恢复 —— 恢复的前提是同意有效。
    """
    if sub.reconfirmed_pending:
        sub.reconfirmed_pending = False
        fp_now = await _reconfirm_fingerprint_now(db, sub, tpl)
        if fp_now is None or fp_now != (sub.consent_fingerprint or ""):
            sub.state = "paused"
            sub.paused_reason = "template_changed"
            # 重算没成功(装载 / 环境解析故障)与「又变了」分开说:前者
            # 不是用户改了内容,文案不能指认用户
            sub.last_error = (
                "重确认之后 Scheme、配置或模板又变了,请重新确认订阅"
                if fp_now is not None else
                "重确认后的指纹没有算出来(装载或环境解析故障),"
                "为保险起见先暂停;请稍后重新确认订阅")
            sub.next_run_at = None
            failure_pause = True
    if sub.resume_requested:
        sub.resume_requested = False
        if not failure_pause:
            sub.state = "idle"
            sub.paused_reason = ""
            sub.next_run_at = _utcnow()
    return failure_pause


async def _current_consent_inputs(db, sub, tpl) -> tuple[
        _ic.ConsentInputs | None, _ic.SubscriptionContext | None, str | None]:
    """按当前条件装出同意指纹的输入(与派发前重算同一套装载:场景 →
    方案 → 执行形态 → 订阅上下文 → 指纹输入)。成功 → ``(inputs, sub_ctx,
    None)``;场景缺失 / 装载或环境解析失败 → ``(None, None, 原因码)``,不抛
    (日志带细节)。收口信号的重确认复核与详情页的分块比对读面
    (``routers/integration.subscription_compare``)同源 —— 两处不会对
    「当前条件」给出不同的答案。``sub_ctx`` 给需要生效选择的面(执行配置
    的行 id / 名 / 修订只在它上面)。"""
    try:
        from ..models.composer_scenario import ComposerScenario
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
            if tpl.scenario_id else None
        if scen is None:
            return None, None, "scenario_missing"
        scheme = await _ir._scheme_of_subscription(db, scen, sub)
        scheme_payload, bindings, row_dict, _ = await _ir._exec_shape_of_scheme(
            db, scen, scheme)
        # 执行配置与参与者两个组块按派发同一个解析取(台账 §3.159)
        sub_ctx = await _ic.resolve_subscription_context(
            db, scen, holder_id=sub.holder_id,
            exec_config_id=sub.exec_config_id, scheme=scheme,
            bindings=bindings, config_project_id=tpl.project_id)
        _cfg_block = sub_ctx.block
        # 模板环境解析失败不再降级成「无环境」去硬算指纹(第十二份评审
        # P2-01 的同款:降级后的地址与确认时不同,会被说成「又变了」)——
        # 按失败口径交给外层。这条路径本身是 fail-closed(重算不出来就不
        # 恢复),但不再把「算不出」说成「内容变了」。装袋与派发前同一处
        # (integration_context):查询异常从这里向上抛、被下面的 except 接住。
        inputs = await _ic.consent_inputs(
            db, tpl, scen, scheme=scheme, scheme_payload=scheme_payload,
            bindings=bindings, row_dict=row_dict,
            confirmation=_ir.confirmation_of_subscription(sub),
            exec_config=_cfg_block, participants=sub_ctx.participants)
        return inputs, sub_ctx, None
    except Exception as e:  # noqa: BLE001
        logger.warning("integration_dispatch: 重确认指纹重算失败: %s", e)
        return None, None, "resolve_failed"


async def _reconfirm_fingerprint_now(db, sub, tpl) -> str | None:
    """按当前内容重算同意指纹(与派发相同的函数;装载失败返回 None)。"""
    inputs, _sub_ctx, _reason = await _current_consent_inputs(db, sub, tpl)
    return inputs.fingerprint() if inputs is not None else None


async def finalize_execution(
    db_factory, execution_id: int, *,
    attempts: int | None = None,
    credential: str = "attempt",
    run_status: str = "ok", error: str = "",
    check_status: str = "unknown", check_message: str = "",
    outputs: dict | None = None, duration_ms: int = 0,
    pause_reason: str | None = None,
    counts: dict | None = None,
    run_finished_event: dict | None = None,
    details: list | None = None,
    cancel_source: str | None = None,
    detail_incomplete: bool = False,
    dispatch_reason: str | None = None,
) -> str:
    """Integration 终态事务:执行行终态、订阅面状态、任务行终态、边沿
    通知、webhook 行、取消 outbox 清理、收口信号消费 —— 一个事务提交。

    ``credential``:``attempt``(持有效租约且 attempt 匹配的 worker;围栏
    = lock_parent_and_check_attempt)/ ``epoch_invalidated``(换代自动收
    口)/ ``manual_disposition``(unknown_outcome 人工处置)—— 三类凭据
    之外的路径不得经本函数写已签发执行(收口门在内核,薄封装零行)。

    返回 "moved" / "already" / "lost_attempt" / "failed"。
    """
    from . import run_dispatcher as _rd
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is None:
            return "already"
        if ex.status not in (STATUS_QUEUED, STATUS_RUNNING):
            return "already"
        job_id = None
        if attempts is not None and credential == "attempt":
            fenced = await lock_parent_and_check_attempt(
                db, execution_id, attempts)
            if fenced is None:
                return "lost_attempt"
            job_id = (await db.execute(
                select(ExecutionJob.id).where(
                    ExecutionJob.execution_id == execution_id))).scalar()
        elif attempts is not None:
            job_id = (await db.execute(
                select(ExecutionJob.id).where(
                    ExecutionJob.execution_id == execution_id))).scalar()
        sub = await db.get(IntegrationSubscription, ex.subscription_id,
                           with_for_update=True)
        tpl = (await db.get(IntegrationTask, ex.template_id)
               if ex.template_id is not None else None)
        if sub is None or tpl is None:
            await db.rollback()
            return "failed"

        # ① 本次的终态结果及其直接带来的订阅状态(先于信号消费)
        summary = await _apply_subscription_outcome(
            db, sub, tpl, run_status, error,
            check_status=check_status, check_message=check_message,
            outputs=outputs, duration_ms=duration_ms,
            pause_reason=pause_reason)

        # 完整 run.finished 载荷随终态事务落 execution_events + 行/步骤
        # 映射(平台据它做 run/check 分类并提取 outputs,不依赖执行器
        # 进程内存);事件缓冲已被回收的只剩按键摘要,标注明细不全。
        if run_finished_event is not None:
            base = await max_event_seq(db, execution_id)
            from ..models.execution import ExecutionEvent as _EE
            db.add(_EE(execution_id=execution_id, seq=base + 1,
                       ts=_utcnow(), kind="event",
                       event_type="run.finished",
                       payload=run_finished_event))
        if details is not None:
            await _upsert_rows_of_details(db, execution_id, details,
                                          detail_incomplete)
        if counts:
            ex.total_runs = int(counts.get("total") or 0)
            ex.passed = int(counts.get("passed") or 0)
            ex.failed = int(counts.get("failed") or 0)
            ex.skipped = int(counts.get("skipped") or 0)
        elif ex.launch_id is None:
            # 从未签发(解析段闸、模板已不存在等首发前收口):没有运行发生,
            # 认领时预置的 total_runs=1 只是占位 —— 归零。否则内核按「计数
            # 对不上」记 ERROR 日志并打 counterDrift 对账标记(S13 迁移旧
            # 用例时发现:每次解析段闸暂停都触发一次)
            ex.total_runs = ex.passed = ex.failed = ex.skipped = 0

        # unknown 残态清场(先于内核终态写,避免事务中途 autoflush 落
        # 「终态 + unknown」的违约组合):终态行不得留 unknown
        # (ck_execution_dispatch_state:终态 ⇒ dispatch_state <> 'unknown');
        # 落点按是否已绑定 run 定(accepted 需 executor_run_id,未绑定的
        # 签发行落 pending —— 签发三元组保持非空,审计面不动)
        if ex.dispatch_state == "unknown":
            ex.dispatch_state = ("accepted" if ex.executor_run_id
                                 else "pending")
            ex.dispatch_reason = None

        # 执行行终态(内核;本调用持凭据,门放行)。run_status=canceled
        # → Execution.status=canceled;run_status 非 ok 的失败面
        # (auth/timeout/transport/contract/channel)→ failed;ok 走内核
        # 严格推导(failed>0 → failed,否则 done)。订阅面 run_status=
        # timeout 沿用既有超时口径(fail_streak 累计)。
        if run_status == "canceled":
            final_status = STATUS_CANCELED
        elif run_status != "ok":
            final_status = STATUS_FAILED
        else:
            final_status = None
        res = await _rd.transition_execution_kernel(
            db, execution_id, final_status, close_gate=None)
        if res is not _rd.TransitionResult.MOVED:
            await db.rollback()
            return "already" if res is _rd.TransitionResult.ALREADY_TERMINAL \
                else "failed"

        # 取消 outbox 清理:执行收口的同一事务删除它名下全部 outbox 行,
        # 不论状态(投递已无对象;终态执行名下恒无 outbox 行)。
        await db.execute(
            delete(IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.execution_id == execution_id))

        # 任务行同事务置终态(执行一旦收口,队列不再认领已收口的执行)
        if job_id is not None:
            job_status = ("canceled" if final_status == STATUS_CANCELED
                          else "done")
            await db.execute(
                update(ExecutionJob).where(ExecutionJob.id == job_id)
                .values(status=job_status, heartbeat_at=_utcnow(),
                        last_error=(error or "")[:2000] or None))

        # ②③ 收口信号消费(重确认先于恢复)
        failure_pause = bool(summary["pause_reason"]) or summary["auto_paused"]
        failure_pause = await _consume_closeout_signals(
            db, sub, tpl, failure_pause=failure_pause)

        try:
            await db.commit()
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "integration_dispatch: 终态事务提交失败 execution %s: %s",
                execution_id, e)
            return "failed"
        from .webhook_outbox import wake
        wake()
        # 提交后取标量(detach 安全),时间线/通知在独立会话
        sub_id, tpl_id = ex.subscription_id, ex.template_id
    await _post_commit_effects(sub_id, tpl_id, summary)
    # 槽位归还(3B 借还语义「收口后才归还」—— 归还调用点此前缺失:
    # 每次成功收口泄漏一槽,GLOBAL_INFLIGHT_CAP=2 的池两轮耗尽后,后续
    # 全部派发在 acquire_for_execution 的条件等待里永久挂起;演练实证
    # 305/309/310 收口即泄槽,311/312 卡 running 的根因)。幂等:无绑定
    # 该执行的槽即零操作;仅 "moved" 路径归还 —— 借回同槽的新 attempt
    # 可能正在用,旧 attempt 的 already/lost_attempt 不许误放。
    _ir.channels.release_for_execution(execution_id)
    await _trip("finalize_committed")
    return "moved"


async def _upsert_rows_of_details(db, execution_id: int, details: list,
                                  detail_incomplete: bool) -> None:
    """每单元一条 execution_rows,映射 steps/events(验收 11 的行级面)。

    Integration 单元 = LaunchResult details 的场景行;明细不全(事件缓冲
    已回收、只剩按键摘要)时按摘要的计数收口,rows 记一条占位行并标注。
    """
    from ..models.execution import ExecutionRow
    for i, d in enumerate(details or [], start=1):
        if not isinstance(d, dict):
            continue
        status = str(d.get("status") or "")
        row_status = ("passed" if status == "passed"
                      else "canceled" if status in ("halted", "cancelled")
                      else "failed")
        existing = (await db.execute(
            select(ExecutionRow).where(
                ExecutionRow.execution_id == execution_id,
                ExecutionRow.seq == i))).scalar_one_or_none()
        if existing is None:
            db.add(ExecutionRow(
                execution_id=execution_id, seq=i,
                unit_id=str(d.get("scenario_id") or f"unit-{i}"),
                branch="main", attempts=int(d.get("attempts") or 1),
                status=row_status,
                run_error=(str(d.get("error") or "")[:2000] or None),
                started_at=None, finished_at=_utcnow()))
        else:
            existing.status = row_status
            existing.finished_at = existing.finished_at or _utcnow()


# ── 取消入口与取消投递(计划「取消入口」「取消投递」)───────────

CANCEL_SOURCES = ("user", "timeout", "revocation")


async def request_execution_cancel(
    db, execution_id: int, *, source: str = "user",
    snapshot: dict | None = None,
) -> dict:
    """统一取消入口:置取消位;已 accepted 的执行同事务登记 cancellation
    outbox(来源 first-writer-wins),任务不在队列的(已签发且未登记
    unknown_outcome)同事务回队,由 worker 按键收口;已登记
    unknown_outcome 的保持不动、等待人工。

    返回 {cancel_requested, accepted, requeued, unknown_outcome}。
    对已签发 Execution 一律不写终态 —— 终态由 worker 消费实际结束写入。
    """
    out = await request_execution_cancel_in_tx(
        db, execution_id, source=source, snapshot=snapshot)
    if out is None:              # 执行行不在:与修前同形,不提交、不叫醒
        return {"cancel_requested": False, "accepted": False,
                "requeued": False, "unknown_outcome": False}
    await db.commit()
    wake_cancellation()
    return out


async def request_execution_cancel_in_tx(
    db, execution_id: int, *, source: str = "user",
    snapshot: dict | None = None,
) -> dict | None:
    """:func:`request_execution_cancel` 的不提交核心(调用方的事务、调用方
    提交、提交之后自己 :func:`wake_cancellation`)。私有空间转移要在同一
    个事务里给一批执行置取消位 —— 走自带提交的入口会把转移事务里此前的
    写入提前落库,失败时留半程状态。

    执行行不在返回 ``None``;其余同 :func:`request_execution_cancel`。"""
    assert source in CANCEL_SOURCES, f"非法取消来源: {source}"
    live = await _eq.request_cancel(db, execution_id)
    ex = await db.get(Execution, execution_id, with_for_update=True)
    if ex is None:
        return None
    unknown_outcome = (ex.dispatch_state == "unknown"
                       and ex.dispatch_reason == "unknown_outcome")
    accepted = ex.dispatch_state == "accepted"
    if accepted and not unknown_outcome:
        # outbox 行一经登记,后来的取消(含墙钟到期)只保证取消位在,
        # 不改来源 —— unique(execution_id) 冲突即跳过
        existing = (await db.execute(
            select(IntegrationCancellationOutbox.id).where(
                IntegrationCancellationOutbox.execution_id == execution_id))
        ).scalar()
        if existing is None:
            db.add(IntegrationCancellationOutbox(
                execution_id=execution_id, cancel_source=source,
                request_snapshot=dict(snapshot or {}),
                status="pending", next_attempt_at=_utcnow(),
                attempts=0))
    requeued = False
    # 任务行已终态(队列里没有可认领行):已签发未登记 unknown 的
    # 同事务回队,由 worker 按键收口(只做判定与收口,不计上限)
    if (not live and not unknown_outcome and ex.launch_id
            and ex.status in (STATUS_QUEUED, STATUS_RUNNING)):
        await db.execute(
            update(ExecutionJob).where(
                ExecutionJob.execution_id == execution_id)
            .values(status="queued", claimed_by=None, claimed_at=None,
                    heartbeat_at=None,
                    last_error="cancel requested; requeued"))
        requeued = True
    return {"cancel_requested": bool(live), "accepted": accepted,
            "requeued": requeued, "unknown_outcome": unknown_outcome}


# ── 暂停类写面的取消位接线(计划「暂停与清理」+ 订阅状态不变量)──

async def open_execution_ids(db, subscription_id: int) -> list[int]:
    """订阅名下非终态 Execution(按 id 升序)—— 订阅状态门与暂停类
    写面取消位接线的共同判定输入。"""
    return list((await db.execute(
        select(Execution.id).where(
            Execution.subscription_id == subscription_id,
            Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING)))
        .order_by(Execution.id))).scalars().all())


async def cancel_open_executions(
    db, execution_ids, *, source: str = "revocation",
    snapshot: dict | None = None,
) -> int:
    """撤销写面提交后的统一取消入口(计划「各撤销写面提交后调用同一
    取消入口,不各自实现」):逐非终态执行置取消位 —— 已 accepted 的
    同事务登记 cancellation outbox,任务不在队列的回队。必须在暂停
    事务提交之后调用(request_execution_cancel 自带提交)。返回置上
    取消位或回队的执行数。"""
    n = 0
    for ex_id in execution_ids:
        try:
            out = await request_execution_cancel(db, ex_id, source=source,
                                                 snapshot=snapshot)
            if out.get("cancel_requested") or out.get("requeued"):
                n += 1
        except Exception as e:  # noqa: BLE001 — 单执行失败不波及其余
            logger.warning(
                "integration_dispatch: 撤销置取消位失败 execution %s: %s",
                ex_id, e)
            await db.rollback()
    return n


async def pause_subscriptions_for_revocation(
    db_factory, sub_ids, *, reason: str, message: str,
    source: str = "revocation",
) -> int:
    """撤销类暂停写面的两阶段统一收口(计划:待对账执行遇暂停或撤销
    只置取消位,订阅暂停、清 due、保留 running_since;暂停类写面照常
    置暂停态和取消位)。

    阶段一(单事务,订阅按 id 升序 FOR UPDATE):idle/running 置
    paused + reason(已 paused 的不动,不覆盖真实成因);名下有非终态
    Execution 的清 due、保留 running_since,并收集执行。
    阶段二(阶段一提交后):逐执行经统一取消入口置取消位(已 accepted
    的登记 cancellation outbox,任务不在队列的回队)。
    返回置取消位的执行数;通知/时间线仍归调用方的家族逻辑。"""
    ordered = sorted({int(s) for s in sub_ids})
    open_ids: list[int] = []
    if not ordered:
        return 0
    async with db_factory() as db:
        for sid in ordered:
            sub = await db.get(IntegrationSubscription, sid,
                               with_for_update=True)
            if sub is None:
                continue
            if sub.state != "paused":
                sub.state = "paused"
                sub.paused_reason = reason
                sub.last_error = message[:500]
            ids = await open_execution_ids(db, sid)
            if ids:
                # 在飞腿:清 due 不回调度;running_since 保留到收口
                # (收口侧 was_paused 保留暂停,恢复只经信号/重新确认)
                sub.next_run_at = None
                open_ids.extend(ids)
        await db.commit()
    if open_ids:
        async with db_factory() as db:
            await cancel_open_executions(db, open_ids, source=source)
    return len(open_ids)


async def pause_scheme_blocked_subscriptions(db_factory, scheme_uids) -> int:
    """Scheme blocked 写面(§20.3 状态机 [*]→Blocked)的撤销收口:
    引用这些方案 UID 的订阅(scheme_choice 非 raw —— raw 无方案)按
    ``scheme_blocked`` 暂停(恢复路径 = 修复后重新确认订阅,与派发侧
    预检同枚举),名下非终态执行置取消位。返回置取消位的执行数。"""
    uids = [str(u) for u in scheme_uids if u]
    if not uids:
        return 0
    async with db_factory() as db:
        sub_ids = list((await db.execute(
            select(IntegrationSubscription.id).where(
                IntegrationSubscription.scheme_uid.in_(uids),
                IntegrationSubscription.scheme_choice != "raw",
                IntegrationSubscription.state.in_(("idle", "running")),
            ).order_by(IntegrationSubscription.id))).scalars().all())
    return await pause_subscriptions_for_revocation(
        db_factory, sub_ids, reason="scheme_blocked",
        message="运行方案已置待修复(blocked),执行已暂停;"
                "请在方案修复入口完成修复后重新确认订阅")


async def pause_subscriptions_of_deactivated(db: AsyncSession, user_id: int) -> int:
    """H3:停用入口的订阅收口(routers/users 停用分支调用,**不提交** ——
    与停用同一事务一笔提交,提交归调用方)。

    暂停该用户名下 ``state == 'idle'`` 的订阅,原因 ``holder_inactive``
    (恢复路径 = 账号重新启用后本人经「启动」恢复;重新启用不自动复活,
    行为模型 §2.1)。已暂停 / running 的不动,不覆盖真实成因:注册方
    实例已由 pause_token_instances 按 token_invalidated 先行处置,在飞的
    由收口后下一拍认领闸兜底。系统账号豁免(与认领闸同判)。

    时间线 ``integration.paused`` 与一条汇总通知随本事务落库、不另行
    提交(activity.record / create_notification 缺省会 commit,会把调用
    方尚未落库的停用写入提前提交)。返回暂停条数。"""
    from ..models import ActivityEvent
    from ..models.user import User
    from .notifications import create_notification

    user = await db.get(User, user_id)
    if user is None or user.is_system:
        return 0
    # 按持有人取本人名下的 idle 订阅(行锁、id 升序,与撤销类写面同序)
    subs = (await db.execute(
        select(IntegrationSubscription)
        .filter_by(holder_id=user_id, state="idle")
        .order_by(IntegrationSubscription.id)
        .with_for_update())).scalars().all()
    paused = 0
    for sub in subs:
        tpl = await db.get(IntegrationTask, sub.template_id)
        if tpl is None:
            continue   # 模板行缺失:认领闸同样不认领,不动
        await _pause_holder_inactive(db, sub, tpl)
        # 时间线行与 _ir._record_activity 同形,但留在本事务(见 docstring)
        db.add(ActivityEvent(
            actor_id=sub.holder_id, kind="integration.paused",
            resource_type="integration", resource_id=str(tpl.id),
            detail={"name": tpl.name, "reason": PAUSE_HOLDER_INACTIVE}))
        paused += 1
    if paused:
        try:
            await create_notification(
                db, user_id=user_id, type_="integration",
                title=f"账号已停用,{paused} 个集成任务已暂停",
                body=_HOLDER_INACTIVE_MSG, link="/integrations",
                commit=False)
        except Exception:  # noqa: BLE001 — 通知是增强
            logger.warning("integration_dispatch: notify failed")
    return paused


# ── 恢复窗口任务体(不是盲重跑:按 Execution 状态推进)───────────

async def run_integration_job(job: dict) -> None:
    """Integration 任务体(execution_queue → run_dispatcher 分流入口)。

    每次认领先读执行状态,执行已终态的把任务行置终态后结束;否则按
    恢复窗口表(计划「恢复窗口」)驱动。异常自收口:首发前按原因经
    内核写 failed 并同事务写订阅状态;已签发且未登记 unknown_outcome
    的回队交恢复窗口;已登记 unknown_outcome 的只结束不回队。
    """
    from ..core import db as db_module
    execution_id = int(job["execution_id"])
    attempts = int(job["attempts"])
    try:
        await _drive(db_module.SessionLocal, execution_id, attempts)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.exception("integration_dispatch: 任务体异常 execution %s",
                         execution_id)
        await _handle_task_body_exception(
            db_module.SessionLocal, execution_id, attempts, exc)


async def _handle_task_body_exception(db_factory, execution_id: int,
                                      attempts: int, exc: Exception) -> None:
    """任务体异常的自收口(不上抛 _execute_job 的 failed 兜底)。

    无签发标记:按原因经内核写 failed 并同事务写订阅状态(订阅不停在
    running);已签发且未登记 unknown_outcome:回队交恢复窗口;
    已登记 unknown_outcome:任务行已是 failed,保持不动。
    """
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is None:
            return
        unknown = (ex.dispatch_state == "unknown"
                   and ex.dispatch_reason == "unknown_outcome")
        signed = bool(ex.launch_id)
        if not signed and not unknown:
            await db.rollback()
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="channel",
                error=f"平台内部异常: {exc}"[:500])
            return
        if unknown:
            await db.rollback()
            return
        await db.rollback()
        # 已签发:回队(带条件:本 attempt 仍持有任务行)
        from ..core import db as db_module
        async with db_module.SessionLocal() as rdb:
            jid = await _job_id_of(rdb, execution_id)
            if jid is not None:
                await _eq.release(rdb, jid,
                                  reason=f"task body error: {exc}"[:200],
                                  attempts=attempts)
            await rdb.commit()


async def _job_id_of(db, execution_id: int) -> int | None:
    return (await db.execute(
        select(ExecutionJob.id).where(
            ExecutionJob.execution_id == execution_id))).scalar()


async def _drive(db_factory, execution_id: int, attempts: int) -> None:
    """恢复驱动器主循环:按执行状态决定本轮动作,直到收口或回队。"""
    while True:
        async with db_factory() as db:
            ex = await db.get(Execution, execution_id)
            if ex is None:
                return
            if ex.status not in (STATUS_QUEUED, STATUS_RUNNING):
                # 执行已终态:任务行同事务置终态后结束
                async with db_factory() as fdb:
                    jid = await _job_id_of(fdb, execution_id)
                    if jid is not None:
                        await _eq.finish(fdb, jid, "done", attempts=attempts)
                        await fdb.commit()
                return
            if (ex.dispatch_state == "unknown"
                    and ex.dispatch_reason == "unknown_outcome"):
                return   # 人工处置域:认领/sweep/取消都不触碰
            cancel_bit = await _eq.is_cancel_requested(db, execution_id)
            launch_id = ex.launch_id
            dispatch_state = ex.dispatch_state
            ex_status = ex.status

        handle = None
        try:
            if not launch_id:
                # ── 冻结前/冻结后未签发 ──
                if cancel_bit:
                    # 尚未签发:worker 在边界停止推进并按 canceled 收口
                    await finalize_execution(
                        db_factory, execution_id, attempts=attempts,
                        run_status="canceled",
                        error="取消请求先于签发,零业务 run",
                        cancel_source="user")
                    return
                if attempts > _eq.MAX_ATTEMPTS:
                    # 无签发标记的任务达上限(sweep 对 Integration 无条件
                    # 回队,认领数越过上限仍没走到签发):任务行、Execution
                    # 与订阅状态同事务收口,订阅不停在 running(主项 10)
                    await finalize_execution(
                        db_factory, execution_id, attempts=attempts,
                        run_status="channel",
                        error="任务认领达上限仍未签发,按失败收口")
                    return
                if dispatch_state == "pending" and ex_status == STATUS_QUEUED:
                    # 重新解析、冻结
                    dto = await _parse_or_finalize(
                        db_factory, execution_id, attempts)
                    if dto is None:
                        return
                    async with db_factory() as db:
                        ok = await freeze_execution(db, execution_id,
                                                    attempts, dto)
                    if not ok:
                        return   # 旧 attempt 零行 / 状态已被他人推进
                else:
                    # 冻结后、签发前:沿用冻结 DTO
                    async with db_factory() as db:
                        dto = await load_frozen_dto(db, execution_id)
                    if dto is None:
                        dto = await _parse_or_finalize(
                            db_factory, execution_id, attempts)
                        if dto is None:
                            return
                        async with db_factory() as db:
                            if not await freeze_execution(
                                    db, execution_id, attempts, dto):
                                return
                # 取槽、签发、握手
                handle = await _acquire_executor(execution_id)
                outcome = await _issue_and_handshake(
                    db_factory, execution_id, attempts, handle, dto)
                if outcome == "retry":
                    _release_executor(execution_id)
                    await asyncio.sleep(2.0)
                    continue
                return
            # ── 已签发(pending 已签发 / unknown 未登记 unknown_outcome)──
            handle = await _acquire_executor(execution_id)
            action = await _reconcile_signed(
                db_factory, execution_id, attempts, handle)
            if action == "retry":
                _release_executor(execution_id)
                await asyncio.sleep(2.0)
                continue
            return
        finally:
            pass


async def _parse_or_finalize(db_factory, execution_id: int,
                             attempts: int) -> dict | None:
    """解析(锁外);失败按原因收口(首发前的执行:failed + 订阅暂停,
    不保留执行,恢复后重新认领会新建 Execution)。"""
    from ..models.composer_scenario import ComposerScenario
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id)
        if ex is None:
            return None
        sub = await db.get(IntegrationSubscription, ex.subscription_id)
        tpl = await db.get(IntegrationTask, ex.template_id)
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
            if tpl is not None and tpl.scenario_id else None
        if sub is None or tpl is None or scen is None:
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="channel", error="模板或场景已不存在")
            return None
        try:
            return await parse_execution_context(db, sub, tpl, scen)
        except ParseFailure as pf:
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status=pf.run_status, error=pf.error[:500],
                pause_reason=pf.pause_reason)
            return None
        except Exception as e:  # noqa: BLE001 — 解析段基础设施兜底(评审
            # 2026-11-01 同律:channel 收口、last_error 带原因、独立新会话)
            logger.warning(
                "integration_dispatch: 解析段基础设施故障 execution %s: %s",
                execution_id, e)
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="channel",
                error=f"执行准备失败: {e}"[:500])
            return None


async def _issue_and_handshake(db_factory, execution_id: int, attempts: int,
                               handle: ExecutorHandle, dto: dict) -> str:
    """未签发路径的取槽签发 + 握手;返回 "done"(已收口/已 accepted 消费
    完毕)或 "retry"(容量占用/换代重签发)。"""
    async with db_factory() as db:
        outcome = await issue_on_instance(db, execution_id, attempts, handle)
    if outcome == IssueOutcome.CANCELED:
        # 取消位命中:按键封口后 canceled 收口(未签发其实无键可封,
        # 直接按取消位收口)
        await finalize_execution(
            db_factory, execution_id, attempts=attempts,
            run_status="canceled", error="取消请求先于签发,零业务 run",
            cancel_source="user")
        return "done"
    if outcome == IssueOutcome.STALE:
        return "done"
    if outcome == IssueOutcome.REBUILD:
        # issued_count 达阈值:换代(确认旧进程退出)再用新实例重新签发
        await _rebuild_slot_instance(handle)
        return "retry"

    result, detail = await handshake(
        db_factory, execution_id, attempts, handle, dto)
    return await _classify_handshake(
        db_factory, execution_id, attempts, handle, dto, result, detail)


async def _classify_handshake(db_factory, execution_id: int, attempts: int,
                              handle: ExecutorHandle, dto: dict,
                              result: str, detail: dict) -> str:
    """握手结果分类收口(计划「握手」行);返回 "done" 或 "retry"。"""
    if result == HandshakeResult.ACCEPTED:
        run_id = detail.get("runId")
        # 转 accepted 的同一事务读到取消位 → 补建 cancellation outbox
        # (执行只要已 accepted 且带取消位,就一定有 outbox)
        async with db_factory() as db:
            if await _eq.is_cancel_requested(db, execution_id):
                await request_execution_cancel(
                    db, execution_id, source="user")
        await _consume_and_finalize(
            db_factory, execution_id, attempts, handle, run_id, dto)
        return "done"
    if result == HandshakeResult.CAPACITY:
        # 回滚、释放槽位、退避后同键重试(不重签发、不计数)
        return "retry"
    if result == HandshakeResult.SEALED:
        # 键已被平台封口:按当前取消位或失败原因直接收口,不重试
        async with db_factory() as db:
            cancel_bit = await _eq.is_cancel_requested(db, execution_id)
        if cancel_bit:
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="canceled", error="执行键已封口,按取消收口",
                cancel_source="user")
        else:
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="channel", error="执行键已被平台封口")
        return "done"
    if result == HandshakeResult.INVALID:
        # 422:同事务写 Execution failed 与订阅的本轮失败,零业务 run
        await finalize_execution(
            db_factory, execution_id, attempts=attempts,
            run_status="channel",
            error=f"执行器校验拒绝: {str(detail)[:400]}")
        return "done"
    if result == HandshakeResult.REJECTED_503:
        # 执行器受理后没能启动 run:failed,不重试
        await finalize_execution(
            db_factory, execution_id, attempts=attempts,
            run_status="channel",
            error="执行器受理后未能启动 run(503),本轮失败")
        return "done"
    if result == HandshakeResult.CREDENTIAL_CHANGED:
        # 零发送:按键封口后失败收口,订阅不停,下一次到期重新解析
        # (封口发现迟到 POST 已登记的改走续接,见 _seal_and_finalize)
        await _seal_and_finalize(
            db_factory, execution_id, attempts, handle, dto=dto,
            run_status="failed",
            error="凭证在派发期间发生变化(credential_changed_during_"
                  "dispatch),本轮未执行;下一次到期重新解析")
        return "done"
    if result == HandshakeResult.CANCELED:
        # 锁内复验到取消位:零 POST,按键封口后 canceled 收口
        await _seal_and_finalize(
            db_factory, execution_id, attempts, handle, dto=dto,
            run_status="canceled", error="签发后、握手前取消,零业务 run",
            cancel_source="user")
        return "done"
    if result == HandshakeResult.AUTH_REJECTED:
        # 实例已换代:本执行绑定的 epoch 已失效 → interrupted 自动收口
        await finalize_execution(
            db_factory, execution_id, attempts=None,
            credential="epoch_invalidated",
            run_status="interrupted",
            error="执行器实例已换代(凭据被拒),执行按 interrupted 收口",
            dispatch_reason=None)
        return "done"
    if result == HandshakeResult.KEY_CONFLICT:
        # 平台缺陷信号,不重试:对端 run 确认结束之后才按 failed 收口,
        # 不留没人观察的业务 run(对端 run 的事件不进本执行的事件流)
        await _resolve_key_conflict(
            db_factory, execution_id, attempts, handle, detail)
        return "done"
    # RESPONSE_LOST:提交 unknown/response_lost,交恢复窗口按键对账
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is not None and ex.status == STATUS_RUNNING and \
                ex.dispatch_state == "pending":
            ex.dispatch_state = "unknown"
            ex.dispatch_reason = "response_lost"
            jid = await _job_id_of(db, execution_id)
            await db.commit()
        else:
            jid = None
            await db.rollback()
        if jid is not None:
            # 本 attempt 结果不明:任务行回队(attempts 不变),接手
            # worker 按恢复窗口对账 —— 不依赖租约过期 sweep 兜底
            ok = await _eq.release(db, jid,
                                   reason="response lost; reconcile window",
                                   attempts=attempts)
            await db.commit()
            if not ok:
                logger.debug("integration_dispatch: response_lost 回队"
                             "条件失配 execution %s(已被接手)", execution_id)
    # 结果不明:先回滚再在新事务里重读执行行,按读到的状态继续
    # (读到 launch_id 已写入即保持已签发;这里 accepted 覆盖不了)
    return "done"


async def _seal_and_finalize(db_factory, execution_id: int, attempts: int,
                             handle: ExecutorHandle, *,
                             run_status: str, error: str,
                             cancel_source: str | None = None,
                             dto: dict | None = None) -> None:
    """已签发未接受的失败/取消收口:先按键封口、后写终态(计划恢复
    窗口「已签发且未注册的执行一律先封口、后写终态」的对偶 —— 即使
    POST 从未到达,封口保证此后不会再有这个键的业务 run)。

    封口应答分类(计划 10g:封口前被迟到的 POST 登记):键已登记的,
    执行器**原样返回登记结果**(running/finished + runId),封口不改写
    它 —— 此时改走协作取消/续接:绑定 accepted(取消位在则同事务补
    outbox),finished 按摘要收口、running 续流到实际结束,**不按
    canceled/failed 收口,也不产生第二个 run**;closed / 应答丢失才按
    原终态收口。"""
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id)
        key = ex.launch_id if ex is not None else None
    if key:
        seal_resp = None
        try:
            seal_resp = await handle.seal_key(key)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "integration_dispatch: 封口应答丢失 execution %s: %s"
                "(接手的 worker 重新查询得到 closed 即按此收口)",
                execution_id, e)
        registered = None
        if seal_resp is not None and \
                getattr(seal_resp, "status_code", None) == 200:
            try:
                body = seal_resp.json() or {}
            except Exception as e:  # noqa: BLE001
                logger.debug("integration_dispatch: 封口应答解析失败: %s", e)
                body = {}
            if body.get("result") in ("running", "finished") and body.get("runId"):
                registered = body
        if registered is not None:
            run_id = str(registered["runId"])
            ok = await _bind_accepted(db_factory, execution_id, attempts,
                                      handle, run_id)
            if ok:
                async with db_factory() as db:
                    cancel_bit = await _eq.is_cancel_requested(
                        db, execution_id)
                    live_dto = dto if dto is not None else \
                        await load_frozen_dto(db, execution_id)
                if registered["result"] == "finished":
                    await _finalize_from_summary(
                        db_factory, execution_id, attempts, handle, run_id,
                        registered.get("summary") or {}, cancel_bit, live_dto)
                else:
                    await _consume_and_finalize(
                        db_factory, execution_id, attempts, handle,
                        run_id, live_dto or {})
                return
            # attempt 失配(旧 attempt 零写入):不动,交新 attempt 推进
            return
    await finalize_execution(
        db_factory, execution_id, attempts=attempts,
        run_status=run_status, error=error, cancel_source=cancel_source)


async def _resolve_key_conflict(db_factory, execution_id: int,
                                attempts: int, handle: ExecutorHandle,
                                detail: dict) -> str:
    """409 execution_key_conflict(同键异指纹 —— 平台缺陷信号):对端
    run 先协作取消、观察到结束、再按 failed 收口;本执行保持非终态直到
    对端 run 确认结束。对端 run 的事件不进本执行的事件流。

    观察按**不带指纹**的按键查询(带指纹恒 409,读不到状态):查到
    running(取消应答丢失或尚未生效)→ 重发取消;查询不可达按不可达
    窗口计 —— 累计超窗且 attempt 未达上限的,任务行回队、本执行保持
    非终态交恢复窗口下一轮处置(下一轮按键查询仍 409 即重新进入本
    路径);达上限的走不可达收口(能终止的终止换 interrupted,不能的
    登记 unknown_outcome)。返回 "done"(已收口/已回队)。"""
    peer_run = detail.get("runId") or (detail.get("detail") or {}).get("runId")
    if peer_run:
        try:
            await handle.cancel_run(str(peer_run))
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "integration_dispatch: 对端 run 取消失败 execution %s: %s",
                execution_id, e)
        # 观察对端 run 到结束(不带指纹按键查询,退避轮询):可达但不
        # 结束的有界观察(超窗按 failed 收口);不可达单独计窗,超窗走
        # 不可达出口(回队保持非终态/达上限按不可达收口)—— 两条窗
        # 独立判定,不因观察窗到期把不可达腿误按 failed 收口
        deadline = time.monotonic() + UNREACHABLE_WINDOW_S
        unreachable_since: float | None = None
        while True:
            async with db_factory() as db:
                ex = await db.get(Execution, execution_id)
                key = ex.launch_id if ex is not None else None
            if not key:
                return "done"
            try:
                r = await handle.key_query(key, None)
                unreachable_since = None
                state = (r.json() or {}).get("result") \
                    if r is not None else None
                if state in ("finished", "closed", "unregistered"):
                    break
                if state == "running":
                    # 取消应答丢失或尚未生效:重发取消
                    await handle.cancel_run(str(peer_run))
            except Exception as e:  # noqa: BLE001
                logger.debug("integration_dispatch: 对端 run 观察失败: %s", e)
                if unreachable_since is None:
                    unreachable_since = time.monotonic()
            if unreachable_since is not None:
                if time.monotonic() - unreachable_since >= \
                        UNREACHABLE_WINDOW_S:
                    return await _conflict_unreachable_exit(
                        db_factory, execution_id, attempts,
                        f"对端 run {peer_run} 不可达")
            elif time.monotonic() > deadline:
                break        # 可达但迟迟不结束:有界观察后按 failed 收口
            await asyncio.sleep(_RECON_POLL_S)
    await finalize_execution(
        db_factory, execution_id, attempts=attempts,
        run_status="channel",
        error=f"执行键冲突(平台缺陷信号,对端 run {peer_run} 已确认结束)")


async def _conflict_unreachable_exit(db_factory, execution_id: int,
                                     attempts: int, note: str) -> str:
    """键冲突观察的不可达出口:attempt 未达上限 → 回队保持非终态
    (下一轮按键查询仍冲突即重新进入取消-观察);达上限 → 按实例
    不可达分支收口(能终止的 interrupted,不能的 unknown_outcome)。"""
    if attempts < _eq.MAX_ATTEMPTS:
        async with db_factory() as db:
            jid = await _job_id_of(db, execution_id)
            if jid is not None:
                ok = await _eq.release(
                    db, jid, reason=f"key conflict; {note}"[:200],
                    attempts=attempts)
                await db.commit()
                if ok:
                    return "done"
    return await _unreachable_closeout(db_factory, execution_id, attempts,
                                       None)


async def _reconcile_signed(db_factory, execution_id: int, attempts: int,
                            handle: ExecutorHandle) -> str:
    """已签发未接受 / unknown 未登记 unknown_outcome 的按键对账
    (计划恢复窗口表),返回 "done" 或 "retry"。"""
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id)
        if ex is None:
            return "done"
        key = ex.launch_id
        dto = await load_frozen_dto(db, execution_id)
        cancel_bit = await _eq.is_cancel_requested(db, execution_id)
    if not key:
        return "done"
    if dto is None:
        # 冻结前 DTU 缺失(理论上不可达:签发必经冻结)—— 按失败收口
        await finalize_execution(
            db_factory, execution_id, attempts=attempts,
            run_status="channel", error="执行上下文缺失,按失败收口")
        return "done"
    fp = request_fingerprint(dto)

    # 实例 epoch 已失效 → interrupted 自动收口,订阅按正常恢复重算 due
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id)
        if ex is None:
            return "done"
        from ..models.execution_runtime import ExecutorInstance
        inst = (await db.get(ExecutorInstance, ex.executor_instance_id)
                if ex.executor_instance_id else None)
        if (inst is None or inst.status != "active"
                or int(inst.epoch) != int(ex.executor_instance_epoch or -1)):
            await db.rollback()
            await finalize_execution(
                db_factory, execution_id, attempts=None,
                credential="epoch_invalidated",
                run_status="interrupted",
                error="执行器实例换代(epoch 失效),按 interrupted 自动收口")
            return "done"

    deadline = time.monotonic() + UNREACHABLE_WINDOW_S
    unreachable_since: float | None = None
    while True:
        try:
            r = await handle.key_query(key, fp)
            unreachable_since = None
        except Exception as e:  # noqa: BLE001
            logger.debug("integration_dispatch: 按键查询不可达 execution "
                          "%s: %s", execution_id, e)
            if unreachable_since is None:
                unreachable_since = time.monotonic()
            if time.monotonic() - unreachable_since >= UNREACHABLE_WINDOW_S:
                # 累计仍不可达:平台能终止该进程的终止后转上一行
                # (interrupted);不能的登记 unknown_outcome 交人工
                return await _unreachable_closeout(
                    db_factory, execution_id, attempts, handle)
            await asyncio.sleep(_RECON_POLL_S)
            continue
        body = {}
        try:
            body = r.json() if r is not None else {}
        except Exception as e:  # noqa: BLE001
            logger.debug("integration_dispatch: 按键应答解析失败: %s", e)
            body = {}
        code = getattr(r, "status_code", None)
        if code == 409:
            # 同键异指纹(平台缺陷信号):转取消-观察处置(重发取消、
            # 观察对端 run 结束;不可达回队保持非终态)
            dc = body.get("code") or (body.get("detail") or {}).get("code")
            if dc == "execution_key_conflict":
                return await _resolve_key_conflict(
                    db_factory, execution_id, attempts, handle, body)
        if code == 401:
            # 实例凭据被拒 = 已换代 → interrupted 自动收口
            await finalize_execution(
                db_factory, execution_id, attempts=None,
                credential="epoch_invalidated",
                run_status="interrupted",
                error="执行器实例已换代,执行按 interrupted 自动收口")
            return "done"
        state = body.get("result")
        summary = body.get("summary") or {}
        if state == "running" or state == "finished":
            # 应答指纹与平台一致才绑定 runId、实例与 epoch,转 accepted
            # (验收 10b:不换实例、不产生第二个 run)
            run_id = body.get("runId")
            if not run_id:
                await asyncio.sleep(_RECON_POLL_S)
                continue
            ok = await _bind_accepted(db_factory, execution_id, attempts,
                                       handle, str(run_id))
            if not ok:
                return "done"
            if state == "finished":
                # 已结束:先续流取完事件再收口;事件缓冲已被回收的只剩
                # 按键摘要,按它的状态与计数收口,标注明细不全
                await _finalize_from_summary(
                    db_factory, execution_id, attempts, handle,
                    str(run_id), summary, cancel_bit, dto)
                return "done"
            # running:更换消费者续接,事件序号从库内 max(seq) 续接
            await _consume_and_finalize(
                db_factory, execution_id, attempts, handle, str(run_id), dto)
            return "done"
        if state == "unregistered":
            # 查询那一刻没有登记 ≠ 此后不会再有业务 run;封口才是。
            if cancel_bit:
                # 有取消位则封口后 canceled 收口(封口前被迟到的 POST
                # 登记的,封口原样返回已登记,改走协作取消 —— 10g)
                await _seal_and_finalize(
                    db_factory, execution_id, attempts, handle, dto=dto,
                    run_status="canceled",
                    error="恢复窗口按键确认未注册,封口后取消收口",
                    cancel_source="user")
                return "done"
            if attempts >= _eq.MAX_ATTEMPTS:
                # attempt 达上限仍未注册:封口后按 failed 收口并记原因
                await _seal_and_finalize(
                    db_factory, execution_id, attempts, handle, dto=dto,
                    run_status="channel",
                    error="任务认领达上限仍未注册,按失败收口")
                return "done"
            # 同键重发 POST(迟到的前一个请求由执行器按键去重)
            result, detail = await handshake(
                db_factory, execution_id, attempts, handle, dto)
            return await _classify_handshake(
                db_factory, execution_id, attempts, handle, dto,
                result, detail)
        if state == "closed":
            # 不重发,也不必重新证明未注册:按取消位或失败原因收口
            if cancel_bit:
                await finalize_execution(
                    db_factory, execution_id, attempts=attempts,
                    run_status="canceled",
                    error="执行键已封口,按取消位收口",
                    cancel_source="user")
            else:
                await finalize_execution(
                    db_factory, execution_id, attempts=attempts,
                    run_status="channel",
                    error="执行键已封口(恢复窗口),按失败收口")
            return "done"
        # 未知应答:退避重查(有界)
        if time.monotonic() > deadline:
            return await _unreachable_closeout(
                db_factory, execution_id, attempts, handle)
        await asyncio.sleep(_RECON_POLL_S)


async def _bind_accepted(db_factory, execution_id: int, attempts: int,
                         handle: ExecutorHandle, run_id: str) -> bool:
    """已签发未接受 → accepted:绑定 runId 与实例、epoch;同事务读到
    取消位就登记 cancellation outbox(执行只要已 accepted 且带取消位,
    就一定有 outbox);attempt 失配返回 False(旧 attempt 零写入)。"""
    async with db_factory() as db:
        ex = await lock_parent_and_check_attempt(db, execution_id, attempts)
        if ex is None:
            return False
        if ex.status != STATUS_RUNNING or ex.dispatch_state == "accepted":
            was_accepted = ex.dispatch_state == "accepted"
            await db.rollback()
            return was_accepted
        inst = (await active_instance(db, handle.instance_id))
        ex.dispatch_state = "accepted"
        ex.dispatch_reason = None   # unknown 残因随转 accepted 清空(CHECK)
        ex.executor_run_id = run_id
        ex.accepted_at = ex.accepted_at or _utcnow()
        if inst is not None:
            ex.executor_instance_id = inst.id
            ex.executor_instance_epoch = inst.epoch
        if await _eq.is_cancel_requested(db, execution_id):
            existing = (await db.execute(
                select(IntegrationCancellationOutbox.id).where(
                    IntegrationCancellationOutbox.execution_id == execution_id))
            ).scalar()
            if existing is None:
                db.add(IntegrationCancellationOutbox(
                    execution_id=execution_id, cancel_source="user",
                    request_snapshot={}, status="pending",
                    next_attempt_at=_utcnow(), attempts=0))
        await db.commit()
        return True


async def _finalize_from_summary(db_factory, execution_id: int,
                                  attempts: int, handle: ExecutorHandle,
                                  run_id: str, summary: dict,
                                  cancel_bit: bool,
                                  dto: dict | None = None) -> None:
    """按键终态摘要收口(事件缓冲已被回收的腿):按摘要的状态与计数
    收口,记录上标注明细不全;摘要哈希与库内 run.finished 事件 data
    原文核对(对得上就按事件收口,对不上或没有按摘要收口)。"""
    # 先试续流:缓冲若仍在,先取完事件再收口
    ev = None
    try:
        ev = await consume_to_finish(
            db_factory, execution_id, attempts, handle, run_id)
    except asyncio.CancelledError:
        return   # attempt 失配,新 worker 已接管
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "integration_dispatch: 续流失败 execution %s: %s", execution_id, e)
    if ev is not None:
        await _finalize_from_event(
            db_factory, execution_id, attempts, ev, cancel_bit, dto)
        return
    end_state = str(summary.get("status") or "failed")
    counts = {
        "total": summary.get("total"), "passed": summary.get("passed"),
        "failed": summary.get("failed"), "skipped": summary.get("skipped")}
    if cancel_bit and end_state == "cancelled":
        await finalize_execution(
            db_factory, execution_id, attempts=attempts,
            run_status="canceled", error="按按键摘要收口(明细不全)",
            counts=counts, cancel_source="user", detail_incomplete=True)
        return
    # 成功 → ok;取消(未带取消位)→ timeout;其余 → channel(失败面)
    run_status = "ok" if end_state == "success" else (
        "timeout" if end_state == "cancelled" else "channel")
    await finalize_execution(
        db_factory, execution_id, attempts=attempts,
        run_status=run_status,
        error=f"按按键摘要收口(明细不全,end={end_state},"
              f"errorCode={summary.get('errorCode')})",
        counts=counts,
        detail_incomplete=True)


async def _finalize_from_event(db_factory, execution_id: int, attempts: int,
                               run_finished_event: dict, cancel_bit: bool,
                               dto: dict | None = None) -> None:
    """按 run.finished 事件收口:分类(§2.2 拆分口径)、outputs 提取、
    计数;取消位命中而 run 确以协作取消收尾的按 outbox 来源区分
    canceled 与 timeout;取消位命中但 run 以其他方式结束的照实落账并留
    cancelIgnored 痕,不因取消位改判(口径同现码 _graph_cancel_verdict)。"""
    fields = _launch_fields_of_finished(run_finished_event)
    details = list(fields.get("details") or [])
    has_assertions = _ir._has_assertions(
        (dto or {}).get("convertedTarget") or {})
    exit_code = fields.get("exit_code")
    # 协作取消签名(引擎口径:error_phase=cancelled 的步骤行,或
    # 单元行 status halted/cancelled)
    cancelled_sig = _cancelled_signature_of(details)

    if cancel_bit and cancelled_sig:
        async with db_factory() as db:
            src = (await db.execute(
                select(IntegrationCancellationOutbox.cancel_source)
                .where(IntegrationCancellationOutbox.execution_id == execution_id))
            ).scalar()
        if src == "timeout":
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="timeout",
                error="墙钟到期,协作取消收尾(timeout)",
                counts=_counts_of(fields), cancel_source="timeout",
                run_finished_event=run_finished_event, details=details)
        else:
            await finalize_execution(
                db_factory, execution_id, attempts=attempts,
                run_status="canceled",
                error="协作取消收尾(canceled)",
                counts=_counts_of(fields), cancel_source="user",
                run_finished_event=run_finished_event, details=details)
        return

    run_status, check_status, check_message = _ir.classify_outcome(
        launch_status="ok", exit_code=exit_code,
        details=details, has_assertions=has_assertions)
    outputs: dict = {}
    for d in details:
        if isinstance(d, dict) and isinstance(d.get("outputs"), dict):
            outputs.update(d["outputs"])
    error = next((str(s.get("error")) for s in _ir._steps_of(details)
                  if isinstance(s, dict) and s.get("error")), "")
    if cancel_bit and not cancelled_sig:
        # 取消位命中但 run 以其他方式结束:照实落账并留 cancelIgnored 痕
        error = (error or "run 已实际结束,cancelIgnored")[:500]
    await finalize_execution(
        db_factory, execution_id, attempts=attempts,
        run_status=run_status, error=error[:500],
        check_status=check_status, check_message=check_message,
        outputs=outputs,
        counts=_counts_of(fields),
        run_finished_event=run_finished_event, details=details)


def _counts_of(fields: dict) -> dict:
    def _int(v):
        try:
            return int(v or 0)
        except (TypeError, ValueError):
            return 0
    return {"total": _int(fields.get("total")),
            "passed": _int(fields.get("passed")),
            "failed": _int(fields.get("failed")),
            "skipped": _int(fields.get("skipped"))}


def _cancelled_signature_of(details: list) -> bool:
    """协作取消签名(引擎口径):``__scenario_cancelled__`` 步骤行
    (error_phase=cancelled)或 graph 单元行 status halted/cancelled。"""
    for d in details or []:
        if not isinstance(d, dict):
            continue
        if str(d.get("status") or "") in ("halted", "cancelled"):
            return True
        for s in (d.get("steps") or []):
            if isinstance(s, dict) and (
                    str(s.get("error_phase") or "") == "cancelled"
                    or str(s.get("step_id") or "") == "__scenario_cancelled__"):
                return True
    return False


async def _consume_and_finalize(db_factory, execution_id: int, attempts: int,
                                handle: ExecutorHandle, run_id: str,
                                dto: dict) -> None:
    """accepted 后的消费到终态:SSE 续流(取消投递由 outbox worker 并行
    做)→ run.finished → 按事件收口;缓冲已被回收的转按键摘要。"""
    async with db_factory() as db:
        cancel_bit = await _eq.is_cancel_requested(db, execution_id)
    try:
        ev = await consume_to_finish(
            db_factory, execution_id, attempts, handle, run_id)
    except asyncio.CancelledError:
        return
    if ev is not None:
        await _finalize_from_event(
            db_factory, execution_id, attempts, ev, cancel_bit, dto)
        return
    # 事件缓冲已被回收:转按键查询拿终态摘要
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id)
        key = ex.launch_id if ex is not None else None
    if key:
        try:
            r = await handle.key_query(key, request_fingerprint(dto))
            summary = (r.json() or {}).get("summary") or {}
            await _finalize_from_summary(
                db_factory, execution_id, attempts, handle, run_id,
                summary, cancel_bit, dto)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "integration_dispatch: 按键摘要收口失败 execution %s: %s",
                execution_id, e)


async def _unreachable_closeout(db_factory, execution_id: int, attempts: int,
                                handle: ExecutorHandle) -> str:
    """实例不可达累计超窗(epoch 仍有效):平台能终止该进程的,终止并
    确认退出后按 interrupted 收口(换代);不能的登记 unknown_outcome,
    同事务把任务行移出队列,交人工。"""
    terminated = await _terminate_slot_instance(handle)
    if terminated:
        await finalize_execution(
            db_factory, execution_id, attempts=None,
            credential="epoch_invalidated",
            run_status="interrupted",
            error="实例不可达超窗,进程终止确认后按 interrupted 收口")
        return "done"
    await register_unknown_outcome(
        db_factory, execution_id,
        note="实例不可达超窗且平台无法终止该进程")
    return "done"


async def _terminate_slot_instance(handle: ExecutorHandle) -> bool:
    """按进程句柄终止槽位实例并确认退出(本平台进程拉起的路径)。"""
    try:
        await handle.close()
        # close 内部 stdin EOF → terminate → kill,退出即确认
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning("integration_dispatch: 终止实例失败: %s", e)
        return False


async def _rebuild_slot_instance(handle: ExecutorHandle) -> None:
    """换代重建(键数达到阈值/凭据被拒):close 旧会话(进程确认退出,
    ServerSession.close 逐级 stdin EOF → terminate → kill)后由下一次
    取槽拉起新实例;旧实例行在 register_instance 时置 retired、
    epoch 原子加一(以旧进程确认退出为前提,由 close 保证)。"""
    await handle.close()
    _ir.channels.drop_slot_session(handle.slot)


async def register_unknown_outcome(db_factory, execution_id: int, *,
                                   note: str = "") -> None:
    """unknown_outcome 登记:dispatch_state='unknown' +
    dispatch_reason='unknown_outcome' 为唯一持久判据;同事务写订阅暂停
    原因 dispatch_unknown、任务行 failed 并清租约 —— 队列里从此没有
    它的可认领行;处置人处理(人工只处理 unknown_outcome)。"""
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is None or ex.status not in (STATUS_QUEUED, STATUS_RUNNING):
            await db.rollback()
            return
        if not ex.launch_id:
            # 未签发不会产生没人观察的业务 run:直接按失败收口,
            # 不走人工
            await db.rollback()
            await finalize_execution(
                db_factory, execution_id, run_status="channel",
                error=note or "按失败收口(未签发)")
            return
        ex.dispatch_state = "unknown"
        ex.dispatch_reason = "unknown_outcome"
        sub = await db.get(IntegrationSubscription, ex.subscription_id,
                           with_for_update=True)
        if sub is not None:
            sub.state = "paused"
            sub.paused_reason = "dispatch_unknown"
            sub.last_error = (note or "派发结果不明,已登记人工处置")[:500]
        jid = await _job_id_of(db, execution_id)
        if jid is not None:
            await db.execute(
                update(ExecutionJob).where(ExecutionJob.id == jid)
                .values(status="failed", claimed_by=None, claimed_at=None,
                        heartbeat_at=None,
                        last_error="unknown_outcome; awaiting manual "
                                   "disposition"))
        await db.commit()


async def manual_disposition(db_factory, execution_id: int, *,
                             actor_id: int, reason: str,
                             risk_ack: bool) -> str:
    """人工处置(显式接受重复风险):先确认旧实例已终止或已换代,再以
    interrupted 收口旧执行;收口后订阅按正常恢复规则重算 due。处置人
    须为当前合格的 holder 本人、模板属主或项目管理员(admin 例外须单独
    记录 actor/reason/risk_ack —— 调用方路由层完成鉴权并把审计参数
    传入)。处置事实落审计(actor、reason、risk_ack 留痕,主项 10)。"""
    if not risk_ack:
        return "risk_ack_required"
    async with db_factory() as db:
        ex = await db.get(Execution, execution_id, with_for_update=True)
        if ex is None or ex.dispatch_reason != "unknown_outcome":
            await db.rollback()
            return "not_unknown_outcome"
        await db.rollback()
    moved = await finalize_execution(
        db_factory, execution_id, attempts=None,
        credential="manual_disposition",
        run_status="interrupted",
        error=f"人工处置收口(interrupted): {reason}"[:500])
    if moved == "moved":
        try:
            from . import audit as audit_svc
            async with db_factory() as db:
                await audit_svc.record(
                    db, actor_id=actor_id, actor_name="",
                    action="integration.manual_disposition",
                    resource_type="execution",
                    resource_id=str(execution_id),
                    detail={"reason": reason[:500], "riskAck": True})
        except Exception as e:  # noqa: BLE001 — 审计是增强,收口已生效
            logger.warning(
                "integration_dispatch: 人工处置审计失败 execution %s: %s",
                execution_id, e)
    return moved


# ── 换代自动收口 / 墙钟 / 周期 sweep ─────────────────────────

async def closeout_stale_instance_executions(db_factory, instance_row_id: int
                                             ) -> int:
    """换代自动收口:实例 epoch 失效后,它名下已签发的执行一律自动收口
    为 interrupted(未注册的从未产生业务 run,运行中的随进程终止,已
    结束未被消费的结果随之丢失 —— 三者结果都确定),订阅按正常恢复
    规则重算 due;已登记 unknown_outcome 的同样适用,不再等人工 ——
    旧进程确认退出即结果确定,自动收口并记审计(主项 10)。"""
    from ..models.execution_runtime import ExecutorInstance
    n = 0
    async with db_factory() as db:
        inst = await db.get(ExecutorInstance, instance_row_id)
        if inst is None:
            return 0
        rows = (await db.execute(
            select(Execution.id, Execution.dispatch_reason).where(
                Execution.executor_instance_id == instance_row_id,
                Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING)))
        )).all()
    for exec_id, dispatch_reason in rows:
        res = await finalize_execution(
            db_factory, exec_id, attempts=None,
            credential="epoch_invalidated",
            run_status="interrupted",
            error="执行器实例换代(epoch 失效),按 interrupted 自动收口")
        if res == "moved":
            n += 1
            if dispatch_reason == "unknown_outcome":
                # unknown_outcome 的换代自动收口记审计(不再等人工)
                try:
                    from . import audit as audit_svc
                    async with db_factory() as db:
                        await audit_svc.record(
                            db, actor_id=None, actor_name="system",
                            action="integration.unknown_outcome_auto_closed",
                            resource_type="execution",
                            resource_id=str(exec_id),
                            detail={"instance": instance_row_id,
                                    "runStatus": "interrupted"})
                except Exception as e:  # noqa: BLE001 — 审计是增强
                    logger.warning(
                        "integration_dispatch: unknown_outcome 换代收口"
                        "审计失败 execution %s: %s", exec_id, e)
    return n


async def sweep_wall_clock(db) -> int:
    """墙钟上限(accepted 起算,改按执行扫,不再按订阅 running_since):
    到期只登记协作取消(取消位 + cancellation outbox,来源 timeout),
    不直接写终态 —— 终态仍由 worker 消费实际结束写入;run 因这次取消
    收尾的归类 timeout;登记取消时 run 已实际结束、结果尚未被消费的,
    照实落账并留 cancelIgnored 痕(收口侧口径)。"""
    cutoff = _utcnow() - timedelta(seconds=WALL_CLOCK_SEC)
    rows = (await db.execute(
        select(Execution.id).where(
            Execution.source_type == SOURCE_INTEGRATION,
            Execution.status == STATUS_RUNNING,
            Execution.dispatch_state == "accepted",
            Execution.accepted_at.is_not(None),
            Execution.accepted_at < cutoff))).scalars().all()
    n = 0
    for exec_id in rows:
        try:
            out = await request_execution_cancel(
                db, exec_id, source="timeout",
                snapshot={"wallClockExceeded": True})
            if out.get("cancel_requested") or out.get("requeued"):
                n += 1
        except Exception as e:  # noqa: BLE001 — 单行失败不波及同批
            logger.warning(
                "integration_dispatch: 墙钟登记取消失败 execution %s: %s",
                exec_id, e)
            await db.rollback()
    return n


async def reconcile_subscription_states(db) -> int:
    """订阅状态对账(周期,主项 10):订阅被写面误置 idle 而名下仍有
    非终态 Execution 的,按执行侧纠正回 running 并记审计 —— 执行照常
    续接(认领门本就拒绝重复认领,纠正的是订阅面的可见状态与
    running_since);paused 且带非终态执行是撤销流的设计中间态,
    不动(暂停保留到收口,恢复只经信号/重新确认)。调用方提交。"""
    rows = (await db.execute(
        select(IntegrationSubscription.id).where(
            IntegrationSubscription.state == "idle",
            select(Execution.id).where(
                Execution.subscription_id == IntegrationSubscription.id,
                Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING)))
            .exists()))).scalars().all()
    if not rows:
        return 0
    from . import audit as audit_svc
    n = 0
    for sid in rows:
        sub = await db.get(IntegrationSubscription, sid,
                           with_for_update=True)
        if sub is None or sub.state != "idle":
            continue   # 行锁内复验:并发收口/纠正不重复计数
        open_ids = await open_execution_ids(db, sid)
        if not open_ids:
            continue
        sub.state = STATUS_RUNNING
        sub.running_since = sub.running_since or _utcnow()
        await audit_svc.record(
            db, actor_id=None, actor_name="system",
            action="integration.subscription_reconciled",
            resource_type="integration_subscription",
            resource_id=str(sid),
            detail={"openExecutions": open_ids,
                    "correctedFrom": "idle"}, commit=False)
        n += 1
    return n


# ── 取消投递 outbox worker ───────────────────────────────────

_cancellation_worker: asyncio.Task | None = None
_cancel_wake: asyncio.Event | None = None


def wake_cancellation() -> None:
    """取消登记后立即唤醒投递循环(写行提交后的事件)。"""
    if _cancel_wake is not None:
        _cancel_wake.set()


def _ensure_wake_event() -> asyncio.Event:
    global _cancel_wake
    if _cancel_wake is None:
        _cancel_wake = asyncio.Event()
    return _cancel_wake


def start_cancellation_worker() -> None:
    """启动取消投递循环(lifespan 注册;幂等)。"""
    global _cancellation_worker
    if _cancellation_worker is not None and not _cancellation_worker.done():
        return
    _ensure_wake_event()
    _cancellation_worker = asyncio.create_task(
        _cancellation_loop(), name="bg:integration-cancel-delivery")


def stop_cancellation_worker() -> None:
    global _cancellation_worker, _cancel_wake
    if _cancellation_worker is not None:
        _cancellation_worker.cancel()
        _cancellation_worker = None
    _cancel_wake = None


async def _cancellation_loop() -> None:
    """投递循环:10s 周期 + 登记后立即唤醒(注册表间隔切不开 10s 以下)。"""
    while True:
        try:
            await asyncio.wait_for(_ensure_wake_event().wait(), timeout=10.0)
        except TimeoutError:
            pass
        _ensure_wake_event().clear()
        try:
            await deliver_pending_cancellations()
        except Exception as e:  # noqa: BLE001
            logger.warning("integration_dispatch: 取消投递循环异常: %s", e)


async def deliver_pending_cancellations(limit: int = 20) -> int:
    """以租约 CAS 认领 pending/unreachable 行(退避时刻条件),按
    executor_run_id 与实例 epoch 解析 executor_instances 投递协作取消;
    epoch 不符不投递(直接转换代收口);实例不可达置 unreachable +
    退避重试(unreachable 行仍被认领重试,直至投递成功或执行收口)。
    SSE 断连不构成平台确认;outbox 只是投递机制 —— 终态事务同事务删除。"""
    from ..core import db as db_module
    from ..models.execution_runtime import ExecutorInstance
    delivered = 0
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(
            select(IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.status.in_(
                    ("pending", "unreachable")),
                (IntegrationCancellationOutbox.next_attempt_at.is_(None)) |
                (IntegrationCancellationOutbox.next_attempt_at <= _utcnow()))
            .limit(limit))).scalars().all()
        targets = []
        for row in rows:
            # 租约 CAS:领取时把 next_attempt_at 后推投递租约
            res = await db.execute(
                update(IntegrationCancellationOutbox)
                .where(IntegrationCancellationOutbox.id == row.id,
                       IntegrationCancellationOutbox.status.in_(
                           ("pending", "unreachable")))
                .values(next_attempt_at=_utcnow() + timedelta(seconds=30.0),
                        attempts=int(row.attempts) + 1))
            if res.rowcount:
                targets.append(row)
        await db.commit()
    for row in targets:
        try:
            async with db_module.SessionLocal() as db:
                ex = await db.get(Execution, row.execution_id)
                if ex is None or not ex.executor_run_id or \
                        ex.dispatch_state != "accepted":
                    # 执行已收口/未 accepted:行由终态事务清理,跳过
                    continue
                inst = (await db.get(ExecutorInstance,
                                     ex.executor_instance_id)
                        if ex.executor_instance_id else None)
                if inst is None or inst.status != "active" or \
                        int(inst.epoch) != int(ex.executor_instance_epoch or -1):
                    # epoch 不符不投递:直接按换代收口(interrupted);
                    # 实例行缺失时按执行自己登记的实例行收口
                    await closeout_stale_instance_executions(
                        db_module.SessionLocal,
                        inst.id if inst is not None
                        else (ex.executor_instance_id or -1))
                    continue
                ok = False
                try:
                    handle = await _acquire_executor(row.execution_id)
                    ok = await handle.cancel_run(str(ex.executor_run_id))
                except Exception as e:  # noqa: BLE001
                    logger.debug("integration_dispatch: 协作取消投递失败 "
                                 "execution %s: %s", row.execution_id, e)
                    ok = False
                async with db_module.SessionLocal() as sdb:
                    if ok:
                        await sdb.execute(
                            update(IntegrationCancellationOutbox)
                            .where(IntegrationCancellationOutbox.id == row.id)
                            .values(status="delivered"))
                        delivered += 1
                    else:
                        await sdb.execute(
                            update(IntegrationCancellationOutbox)
                            .where(IntegrationCancellationOutbox.id == row.id)
                            .values(
                                status="unreachable",
                                next_attempt_at=_utcnow() +
                                timedelta(seconds=15.0)))
                    await sdb.commit()
        except Exception as e:  # noqa: BLE001
            logger.warning("integration_dispatch: 取消投递失败 execution "
                           "%s: %s", row.execution_id, e)
    return delivered
