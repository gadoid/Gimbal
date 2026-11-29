"""integration_runner — 集成任务执行器(外部系统集成)。

《GIMBAL-外部系统集成架构设计》§5 定稿口径:
- **不写任何执行记录**(决策 3):行台账/事件/case.json 案卷全不落,
  状态只回写 ``integration_subscriptions`` 订阅行(0071 拆表:模板/
  订阅分家,确认值与调度状态随订阅);
- **复用执行链既有零件**:compose → plate convert → materialize →
  gimbal server 通道,装载准备统一经 run_prepare.prepare_exec
  (strict/none;N1 归一 + 评审 §3.1A:凭证清单/严格解析/别名地址/
  carry/内置 users 与单场景链同一实现;修订不解析的定案理由见
  run_prepare 模块 docstring),不另开漂移面;
- **半常驻通道**(评审 E4-A):执行后保留 N 分钟,空闲即收口 ——
  不引入常驻池的看护逻辑;
- **E1**:state_vars/last_outputs 不接收敏感键(脱敏键表口径),
  token 复用走执行器会话缓存,不落库;
- 调度入口 :func:`scheduler_tick`(15s,后台任务注册表驱动):短持
  advisory lock 选主(评审 E5)→ 认领到期实例 → 准入 → 执行。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import db as db_module
from ..models.composer_run_scheme import ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from ..models.user import User
from .cron_expr import next_fire
from .run_materialize import materialize_run_copy, referenced_services
from .run_semantics import PIN, ref_category
from .scenario_store import definition_from_payload, steps_from_payload

# 与 gimbal/protocols/result.py 同口径(评审 E1:state_vars 不收敏感键)
_REDACT_KEYS = ("authorization", "cookie", "x-auth-token", "token",
                "secret", "password")

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 无对外副作用的策略类型(P3 设计 §九):extract / assign / assertion /
# sleep;令牌范围外目标清单(access_token §7.1)据此识别白名单外条目。
_SAFE_STRATEGY_KINDS = frozenset({"extract", "assign", "assertion", "sleep"})

# 准入上限(P1 定值;上线检查项随真实数据复核)
GLOBAL_INFLIGHT_CAP = 2        # = 通道数
PER_HOLDER_SYSTEM_CAP = 2
# 运行租约:超时回收(running_since 超过 → idle + run_status=timeout)
RUN_LEASE_SECONDS = 15 * 60
# 半常驻通道空闲收口
CHANNEL_IDLE_SECONDS = 5 * 60
MANUAL_COOLDOWN_SECONDS = 60
FAIL_STREAK_NOTIFY = 3
# 连续失败自动暂停阈值 —— run≠ok 累计到该值即退回
# paused/fail_streak,不再按周期无限重试(auth/缺凭证已各自即停,
# 不占此路径)。3 次先告警、5 次暂停 = 告警在前;持有人「启动」
# 恢复并清零计数。
FAIL_STREAK_AUTO_PAUSE = 5

def _now() -> datetime:
    # aware UTC(utcnow 3.12 起废弃;与 UtcDateTime/ensure_aware 口径同向)
    return datetime.now(UTC)


def _json_of(value: Any) -> str:
    """D8:on_change 的 outputs 比较口径 —— 脱敏后序列化比较
    (sort_keys 键序稳定、深度覆盖、实现一行)。"""
    return json.dumps(value or {}, sort_keys=True, ensure_ascii=False,
                      default=str)


# 跨次游标键豁免(与引擎 Engine._CURSOR_KEYS 同表)——
# nextToken/pageToken 命中 "token" 子串会被脱敏,state_mapping 跨次
# 注入的即 ***redacted***,游标失效。仅精确键名豁免。
_CURSOR_KEYS = frozenset({"nexttoken", "pagetoken", "cursor", "next_cursor"})


def _scrub(value, key_hint: str = "") -> None:
    """就地脱敏 dict 的敏感键(评审 E1:同键表口径,子串不敏感处理)。"""
    if not isinstance(value, dict):
        return
    for k in list(value.keys()):
        lk = str(k).lower()
        if (any(rk in lk for rk in _REDACT_KEYS)
                and lk not in _CURSOR_KEYS):
            value[k] = "***"
        else:
            _scrub(value[k], lk)


def scrub_outputs(value: dict | None) -> dict:
    """公开脱敏入口(N1「唯一实现」纪律,不跨模块触私有名):单 case
    outputs 写入 ``config_json.outputs``(webhook 设计 v3 §5.5/D10)前
    过同一张键表 —— 复制后就地改,不动调用方原 dict(引擎 details 里的
    outputs 可能还被 registry/证据面引用)。"""
    out = dict(value or {})
    _scrub(out)
    return out


async def _anchored_call_shape(
    step: dict, meta_plate: dict,
) -> tuple[str, str | None, bool]:
    """单步骤调用形态 → ``(method, path, query_safe)``。

    只读闸(:func:`is_scenario_read_only`)与订阅摘要
    (:func:`subscription_view`)的**同一取数实现**:
    * 内联 method 优先(手写原始调用 / 未声明系统的锚点步骤,存储
      自有字段即执行面);
    * 锚点步骤(无内联 method)按声明类别取 plate 契约:PIN 按修订
      (:func:`plate_client.get_endpoint_full_at`),integration /
      working / 未声明取当前定义(:func:`plate_client.get_endpoint_full`);
      method/path 取 binding,query_safe 取端点 metadata;
    * 契约不可得 → method「未知方法」、query_safe=False —— fail-closed,
      只读闸不得因取不到契约而放行(P1:钉修订场景的锚点步骤在存储里
      无 method/path,摘要必须走这条 plate 取数,否则空方法一律标「写」)。
    """
    from . import plate_client

    call = step.get("call") if isinstance(step, dict) else None
    call = call if isinstance(call, dict) else {}
    method = str(call.get("method") or "").upper()
    endpoint = str(step.get("endpoint") or "") if isinstance(step, dict) else ""
    if method or not endpoint:
        return method, call.get("path"), False
    # (归一 v1.0 §2.1)ext: DB 分支已删 —— 存量 ext: 步骤
    # 必带内联 method,落入 plate 分支取不到定义即 fail-closed
    # (过渡期行为见 §3.5)。
    ref = meta_plate.get(endpoint.split(".")[0])
    if ref_category(ref) == PIN:  # 读取按类别
        item = await plate_client.get_endpoint_full_at(endpoint, ref)
    else:
        item = (await plate_client.get_endpoint_full(endpoint)).item
    binding = ((item or {}).get("binding")
               if isinstance(item, dict) else None) or {}
    meta = ((item or {}).get("metadata")
            if isinstance(item, dict) else None) or {}
    return (str(binding.get("method") or "").upper() or "未知方法",
            binding.get("path"), bool(meta.get("query_safe")))




# ── 集成线 v2(I2):运行状态 × 检查结论 分立(方案 §2.2/§2.3)─────

# 规则 3(UPC 3B 拆分):单元真实超时(plan.py)仍归 timeout;协作取消
# (scenario_runner 的 error_phase=cancelled)不再一并归 timeout ——
# 带取消位的按取消位与 outbox 来源在 integration_dispatch 判 canceled/
# timeout,取消位未命中的按实际结果落账(落后续规则)。标记不经
# calling 阶段类型化,error_kind 是 logic,不补会落兜底错判 contract
_TIMEOUT_PHASES = frozenset({"timeout"})
# 规则 4:提取/前置失败 = 契约不符(被检系统结构变了);双拼写兼容
# before_request/after_request(引擎 StrategyPhase 值)
_CONTRACT_PHASES = frozenset({
    "preparing", "extracting", "before_request", "after_request"})


def _steps_of(details: Any) -> list[dict]:
    """details[](LaunchResult 行,与 _detail_row 同形)摊平成 step 行。"""
    steps: list[dict] = []
    for d in details or []:
        if isinstance(d, dict):
            steps.extend(s for s in d.get("steps") or [] if isinstance(s, dict))
    return steps


def classify_outcome(
    *, launch_status: str, exit_code: int | None,
    details: Any, has_assertions: bool,
) -> tuple[str, str, str]:
    """§2.2 分类算法(纯函数,表驱动可测)→ (run, check, check_message)。

    输入为 LaunchResult 的真实字段(launch_status / exit_code / details),
    不经 ``run_result`` counts-only 投影。按序判定命中即停:
    检查规则的唯一来源是场景断言 —— run 面(能不能跑完)与 check 面
    (被检对象是否健康)分立,断言失败 = run ok + check fail。
    """
    steps = _steps_of(details)
    # 1 通道/平台面。launch=timeout 是真实的「超时」(墙钟);error/
    # 其余 launch 故障、M2 校验拒绝(exit 2,case 形态问题,与被检系统
    # 无关)、调试链 halted → channel
    if launch_status == "timeout":
        return "timeout", "unknown", ""
    if launch_status != "ok":
        return "channel", "unknown", ""
    if any(bool(d.get("halted")) for d in details or []
           if isinstance(d, dict)):
        return "channel", "unknown", ""
    overall = "passed" if exit_code == 0 else (
        "gimbal_rejected" if exit_code == 2 else "failed")
    if overall == "gimbal_rejected":
        return "channel", "unknown", ""
    # 2 auth(先于 verifying:响应 401 断言的 [auth_status:] 标记在此归位,
    # 凭证失效暂停的面)
    if any(s.get("error_kind") == "auth" for s in steps):
        return "auth", "unknown", ""
    # 3 超时与网络分立(v1.3,不可再合并 —— 并入 timeout 会让角标
    # 「网络异常」永远出不来)
    if any(s.get("error_kind") == "timeout"
           or s.get("error_phase") in _TIMEOUT_PHASES for s in steps):
        return "timeout", "unknown", ""
    if any(s.get("error_kind") == "transport" for s in steps):
        return "transport", "unknown", ""
    # 4 契约不符:提取/前置失败(依赖 I1 执行器修复)
    if any(s.get("error_phase") in _CONTRACT_PHASES for s in steps):
        return "contract", "unknown", ""
    # 5 断言失败:运行正常,检查不通过
    for s in steps:
        if s.get("error_phase") == "verifying" and s.get("error"):
            return "ok", "fail", str(s.get("error"))[:500]
    # 6 全部通过:有断言 pass / 无断言 none(仅软失败按通过计,D6)
    if overall == "passed":
        return ("ok", "pass" if has_assertions else "none", "")
    # 7 兜底:logic 未归类 → 宁报运行异常,不误报检查不通过
    return "contract", "unknown", ""


def _has_assertions(case: dict | None) -> bool:
    """编译后 case 是否存在 verifying 阶段断言(§2.2 规则 6 输入)。
    集成链不注入断言注册表条目(那是执行队列的 injection 面),
    步骤 strategy 里的 assertion 即唯一来源;disabled 不计。"""
    for step in (case or {}).get("steps") or []:
        if not isinstance(step, dict):
            continue
        for st in step.get("strategy") or []:
            if (isinstance(st, dict) and st.get("kind") == "assertion"
                    and st.get("enabled", True)):
                return True
    return False


STALE_GRACE_SECONDS = 120   # 调度节拍 15s + 准入顺延余量(§2.3)


def is_stale(tpl_cron: str, last_run_at: datetime | None,
             now: datetime | None = None) -> bool:
    """§2.3 双触发法(D10):``now > next_fire(cron, next_fire(cron,
    last_run_at)) + 2min`` 判过期(错过两次应有的触发)。

    取代旧「now - last_run_at > 1h」:*/1 保活任务停摆 1h 才变灰、
    每天一次的任务每天误报;双触发对不规则 cron(仅工作日)同样成立。
    无 cron / 解析失败 / 从未跑过 → 回退旧口径 fail-open(1h / 不过期)。
    """
    from ..core.timeutil import ensure_aware

    now = now or _now()
    if last_run_at is None:
        return False
    lr = ensure_aware(last_run_at)
    try:
        nf1 = next_fire(tpl_cron, lr)
        nf2 = next_fire(tpl_cron, nf1)
        return now > ensure_aware(nf2) + timedelta(seconds=STALE_GRACE_SECONDS)
    except Exception as e:
        logger.warning("integration: 过期判定 cron 解析失败,回退 1 小时口径:{}", e)
        return (now - lr) > timedelta(hours=1)


def _period_seconds(cron: str, anchor: datetime | None) -> float:
    """通知节流间隔 = 周期(§2.3,口径同过期计算的双触发法:nf2 -
    nf1)。两步前瞻的触发间距与锚点落点无关 —— 手动执行发生在周期内
    任意时刻(如整点 cron 前两分钟),旧「nf - 锚点」口径会把周期算
    成 2 分钟、节流随之偏松;nf2 - nf1 恒为真实周期。解析失败回退
    1 小时。下限 60s 防畸形 cron。"""
    from ..core.timeutil import ensure_aware

    try:
        base = ensure_aware(anchor) if anchor is not None else _now()
        nf1 = ensure_aware(next_fire(cron, base))
        nf2 = ensure_aware(next_fire(cron, nf1))
        return max(60.0, (nf2 - nf1).total_seconds())
    except Exception as e:
        logger.warning("integration: 通知节流周期 cron 解析失败,回退 3600s:{}", e)
        return 3600.0


# ── 半常驻通道(评审 E4-A;UPC 3B 槽位跟随 run)──────────────────

class _ChannelSlot:
    def __init__(self, instance_id: str) -> None:
        # 稳定实例标识(重建不换名、换代际;签发/取消按本表解析)
        self.instance_id = instance_id
        self.session: object | None = None
        self.last_used: datetime | None = None
        # 忙闲标记:「有会话」≠「忙」—— 半常驻
        # 通道跑完保留会话,旧实现按 session is None 选槽,两槽预热后恒
        # 回落 slots[0],并发两次挤同一单 run server(409)并在异常分支
        # 关掉另一次正在用的会话。busy 只在借出期间为 True。
        self.busy: bool = False
        # UPC 3B 取槽登记:取槽时就记下 execution_id —— 取槽之后、签发
        # 之前 worker 死亡时,槽位 busy 却没有任何绑定,接手的 worker 再
        # 取槽只能一直等;接手的 worker 与收口路径按执行找回并归还。
        self.execution_id: int | None = None
        # 当前代际实例行(ServerSession 拉起时登记;换代重置)
        self.instance_row_id: int | None = None
        self.epoch: int = 0


class IntegrationChannels:
    """N 槽半常驻 gimbal server 通道:执行时借/按需拉起,空闲超
    CHANNEL_IDLE_SECONDS 由调度循环收口(reap_idle)。单槽串行(引擎
    /runs 单 run 设计),槽间并行。

    借还语义(3B 槽位跟随 run):``_acquire_for_execution`` 在条件变
    量下独占一个空闲槽并记下 execution_id;已签发执行的重发**借回原
    槽位**(按执行找回,不换实例、不产生第二个 run);全忙则等待归还;
    执行收口后才归还(release_for_execution)。旧 ``run_case`` 的借还
    包住整次执行的方式退役(测试直调路径保留)。

    会话层异常只关闭**本次独占**的会话(其他槽不受影响)。
    """

    def __init__(self, size: int = GLOBAL_INFLIGHT_CAP) -> None:
        self.size = max(1, size)
        self.slots = [_ChannelSlot(f"integration-ch-{i}")
                      for i in range(self.size)]
        self._cond = asyncio.Condition()

    async def _acquire(self) -> _ChannelSlot:
        async with self._cond:
            while True:
                free = [s for s in self.slots if not s.busy]
                if free:
                    # 热槽优先(省一次冷启动);同为热槽取最近使用者
                    warm = [s for s in free if s.session is not None]
                    slot = (max(warm, key=lambda s: s.last_used or _now())
                            if warm else free[0])
                    slot.busy = True
                    return slot
                await self._cond.wait()

    async def _release(self, slot: _ChannelSlot) -> None:
        async with self._cond:
            slot.busy = False
            slot.last_used = _now()
            self._cond.notify()

    # ── 3B:取槽记执行 / 借回 / 归还 ─────────────────────────

    async def acquire_for_execution(self, execution_id: int) -> _ChannelSlot:
        """取槽并登记 execution_id(签发绑定的实例借回原槽位续接)。"""
        async with self._cond:
            while True:
                bound = [s for s in self.slots
                         if s.execution_id == execution_id]
                if bound:
                    # 借回:接手的 worker 按签发时绑定的实例续接
                    # (worker 死亡时槽位不归还;只认签发绑定会漏掉
                    # 取槽后、签发前的窗口,故按 execution_id 找回)
                    slot = bound[0]
                    slot.busy = True
                    return slot
                free = [s for s in self.slots if not s.busy]
                if free:
                    warm = [s for s in free if s.session is not None]
                    slot = (max(warm, key=lambda s: s.last_used or _now())
                            if warm else free[0])
                    slot.busy = True
                    slot.execution_id = execution_id
                    return slot
                await self._cond.wait()

    def release_for_execution(self, execution_id: int) -> None:
        """执行收口后归还槽位(容量占用的回滚路径也走这里)。"""
        self._cond_sync_notify(execution_id)

    def _cond_sync_notify(self, execution_id: int) -> None:
        for s in self.slots:
            if s.execution_id == execution_id:
                s.execution_id = None
                s.busy = False
                s.last_used = _now()
        # notify 需在事件循环内;同步路径交给下一次异步取槽的等待者
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._notify_waiters())

    async def _notify_waiters(self) -> None:
        async with self._cond:
            self._cond.notify_all()

    async def start_slot_session(self, slot: _ChannelSlot) -> object:
        """拉起执行器并登记实例行(含 PID 与进程创建时刻;epoch 只在
        旧进程确认退出后随重建原子加一 —— ServerSession.start 拉起新
        进程,旧会话已由调用方 close 确认退出)。"""
        from . import executor_registry
        from .gimbal_server_session import ServerSession
        sess = ServerSession()
        await sess.start()
        slot.session = sess
        async with db_module.SessionLocal() as rdb:
            row = await executor_registry.register_instance(
                rdb, instance_id=slot.instance_id,
                endpoint=sess.base_url, token=sess.token,
                pid=sess.pid)
            await rdb.commit()
            slot.instance_row_id = row.id
            slot.epoch = int(row.epoch)
        return sess

    def drop_slot_session(self, slot: _ChannelSlot) -> None:
        """会话已由调用方关闭(换代路径):清槽引用,下次取槽重拉。"""
        slot.session = None
        slot.instance_row_id = None

    async def run_case(self, case_path: str | Path) -> object:
        """旧借还入口(测试直调路径;生产派发走 integration_dispatch
        的 acquire_for_execution + 握手/续接)。"""
        slot = await self._acquire()
        try:
            from .gimbal_server_session import ServerSession
            if slot.session is None:
                sess = ServerSession()
                await sess.start()
                slot.session = sess
            slot.last_used = _now()
            try:
                return await slot.session.run_case(case_path)
            except Exception:
                # 会话层故障:只收口本槽(独占中,不会误伤别的执行),
                # 下次借到该槽时重新拉起;异常上抛
                sess, slot.session = slot.session, None
                try:
                    await sess.close()
                except Exception as close_err:
                    logger.warning(
                        "integration: 故障会话收口 close 失败(可能留进程):{}",
                        close_err)
                raise
        finally:
            await self._release(slot)

    async def reap_idle(self) -> int:
        """回收空闲超时的会话 —— 借出中的槽不回收(长执行不被腰斩)。

        UPC 3B:实例上还有未被消费的 run(该实例名下的非终态执行)时
        不回收 —— 旧实现只看槽位忙闲,worker 一死就会把仍在跑或已结束
        未消费的执行器关掉;执行收口后才归还/可回收。
        """
        from sqlalchemy import select as _sel

        from ..models.execution import Execution as _Ex
        to_close: list[object] = []
        async with self._cond:
            for s in self.slots:
                if not (not s.busy and s.session is not None
                        and s.last_used is not None
                        and (_now() - s.last_used).total_seconds()
                        > CHANNEL_IDLE_SECONDS):
                    continue
                if s.instance_row_id is not None:
                    try:
                        async with db_module.SessionLocal() as rdb:
                            open_row = (await rdb.execute(
                                _sel(_Ex.id).where(
                                    _Ex.executor_instance_id ==
                                    s.instance_row_id,
                                    _Ex.status.in_(("queued", "running")))
                            )).first()
                    except Exception as e:
                        logger.debug("integration: 未消费 run 查库失败,"
                                     "本槽保守不回收: %s", e)
                        open_row = "unknown"
                    if open_row is not None:
                        continue   # 有未消费 run:不回收
                to_close.append(s.session)
                s.session = None
                s.instance_row_id = None
        for sess in to_close:
            try:
                await sess.close()
            except Exception as e:
                logger.warning("integration: 空闲会话回收 close 失败:{}", e)
        return len(to_close)

    async def close_all(self) -> None:
        for s in self.slots:
            if s.session is not None:
                try:
                    await s.session.close()
                except Exception as e:
                    logger.warning("integration: close_all 会话收口失败:{}", e)
                s.session = None
                s.instance_row_id = None


channels = IntegrationChannels()


# ── 执行 ────────────────────────────────────────────────────────

class IntegrationRunError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


async def _auth_aliases_of(
    db, scen_payload: dict, bindings: dict,
) -> list[str]:
    """注入清单 —— 两链唯一实现(service_aliases.exec_auth_aliases:
    ${auth.*} 模板扫描(含 config.setup/teardown,§3.2)∪ 生效别名声明
    条目(S6:方案绑定选别名即换用);查表失败降级跳过)。
    此前集成为「绑定 ∪ 全 definition 正则扫描」且不含别名默认 ——
    与 dispatch 漂移,已收敛。"""
    from .service_aliases import exec_auth_aliases_of_definition
    return await exec_auth_aliases_of_definition(
        db, definition_from_payload(scen_payload), bindings)


# ── W0a(个人侧方案 v1.4 §2):订阅知情同意 ──────────────────────

def _canonical_json(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def confirmation_projection(
    *, trigger_cron: str, result_policy: str, target_system: str,
    output_mapping: dict, state_mapping: dict,
    credential_source: str | None, scheme_choice: str,
    scheme_id: str | None, scheme_uid: str | None,
) -> dict:
    """七项确认输入的规范化投影(D7;指纹与确认回显共用)。

    canonical JSON 的 sort_keys 兜底键序 —— 「映射按规范排序」由序列
    化单源保证。schemeId 只随 explicit 入投影(default/raw 不带:
    身份比较一律 ``scheme_uid``,raw 无身份)。"""
    return {
        "triggerCron": trigger_cron,
        "resultPolicy": result_policy,
        "targetSystem": target_system,
        "outputMapping": dict(output_mapping or {}),
        "stateMapping": dict(state_mapping or {}),
        "credentialSource": credential_source,
        "schemeChoice": scheme_choice,
        "schemeId": scheme_id if scheme_choice == "explicit" else None,
        "schemeUid": scheme_uid,
    }


def confirmation_of_subscription(sub: IntegrationSubscription) -> dict:
    """订阅行 → 确认投影(派发前同意闸与预填共用;确认值固化在订阅
    行,模板建议变化不覆盖,D10)。"""
    return confirmation_projection(
        trigger_cron=sub.trigger_cron, result_policy=sub.result_policy,
        target_system=sub.target_system,
        output_mapping=sub.output_mapping, state_mapping=sub.state_mapping,
        credential_source=sub.credential_source,
        scheme_choice=sub.scheme_choice, scheme_id=sub.scheme_id,
        scheme_uid=sub.scheme_uid)


def subscription_confirmation_prefill(
    tpl: IntegrationTask, sub: IntegrationSubscription | None = None,
) -> dict:
    """确认对话框的缺省输入(计划 1A+1B):首次预览从 Template 取
    建议;已有订阅从自身取值。返回 router 层 SubscriptionConfirmation
    同形的 DTO(dict);schemeId 只用于请求寻址。"""
    if sub is not None:
        return {
            "triggerCron": sub.trigger_cron,
            "resultPolicy": sub.result_policy,
            "targetSystem": sub.target_system,
            "outputMapping": dict(sub.output_mapping or {}),
            "stateMapping": dict(sub.state_mapping or {}),
            # 已有订阅从自身取值:personal(存储 NULL)必须以 DTO 形式
            # 如实回传,否则缺省规则会把普通项目模板重默认回 project,
            # 覆盖已确认的凭证来源
            "credentialSource": ("project"
                                 if sub.credential_source == "project"
                                 else "personal"),
            "schemeChoice": sub.scheme_choice,
            "schemeId": sub.scheme_id,
            # 0072:已绑定配置回填(未显式绑定 = None,派发按模板项目
            # 默认解析);选择是绑定不是七项确认输入,不入确认投影
            "execConfigId": sub.exec_config_id,
        }
    return {
        "triggerCron": tpl.trigger_cron,
        "resultPolicy": tpl.result_policy,
        "targetSystem": tpl.target_system,
        "outputMapping": dict(tpl.output_mapping or {}),
        "stateMapping": dict(tpl.state_mapping or {}),
        # S8 缺省:普通项目模板新订阅按项目凭证,其余个人
        "credentialSource": None,
        "schemeChoice": ("explicit" if tpl.scheme_id else "default"),
        "schemeId": tpl.scheme_id,
        "execConfigId": None,
    }


def consent_fingerprint_of(
    scen_payload: dict, scheme_payload: dict, row_dict: dict,
    cron: str, alias_urls: dict, *, alias_creds: dict | None = None,
    slot_bindings: dict | None = None,
    scheme_identity: dict | None = None,
    target_identity: dict | None = None,
    confirmation: dict | None = None,
    exec_config: dict | None = None,
) -> str:
    """订阅知情同意的内容指纹(小设计 §2.2.1;0071 起全链唯一哈希结构)。

    投影 = 执行形态七要素:场景步骤(逐 step 去 description 展示字段)
    + definition.config、**meta.plate 声明**(P2.1:主人把钉定系统从
    1.0#2 换到 1.0#5,实际执行的 method/path/请求体随新修订变化,
    属主动改内容,须触发重新确认 —— 与「有意不覆盖 plate 定义」不
    冲突:那是共享定义自己变了,这是主人改声明)、**ui.fieldStates
    carry 面**(v1.12:build_carry_context 的增量输入,主人改字段
    态 = 主动改注入内容,须触发重新确认;值是纯状态词表,无值噪音)、
    方案(serviceBindings/dataSetSelection/dataSetIds,去方案名)、
    数据集首行注入值、cron、别名 base_url 集合。**有意不覆盖**
    (R3,实现勿再纠结):plate 接口定义(git 评审、全员共享同一份,
    纳入只会全员频繁重确认)、名称/描述等展示性字段。canonical
    JSON(sort_keys)→ sha256 hex。

    v2.10 §11.5(复核 P1):身份/版本组 —— ``target``(实际目标项目
    id + 不可复用 project_uid、模板行 id 及其版本)与 ``scheme_identity``
    (scheme_uid + scheme 修订 + 组合 id/name/revision)。同 UID 目标
    迁移、模板行修订(含未入内容投影的管理字段)、方案重排修订均
    触发重新确认;与内容七要素同哈希,三个计算点(订阅摘要/重确认/
    派发前)同一算法。

    0071(计划 D7/D10):**七项确认输入入指纹**(``confirmation``
    = :func:`confirmation_projection` 的规范化投影)。确认值固化在
    订阅行,派发闸按订阅行自己的值重算 —— 模板建议变化不覆盖确认
    值、也不触发既有订阅重新确认;改建议后**重新确认**才会把新值
    写进订阅行并推进指纹。cron 顶层键与 confirmation.triggerCron
    同值(保留顶层键 = 投影形状稳定,便于指纹对照排障)。
    """
    definition = definition_from_payload(scen_payload) or {}
    steps = []
    for st in (definition.get("steps") or []):
        steps.append({k: v for k, v in st.items() if k != "description"}
                     if isinstance(st, dict) else st)
    projection = {
        "scenario": {"steps": steps,
                     "config": definition.get("config") or {},
                     "plate": (definition.get("meta") or {}).get("plate") or {},
                     # carry 面:resolve_state 的增量输入(M4 起 payload
                     # .ui.fieldStates,按步骤位置索引)。原样投影 —— 含
                     # 无效词表条目也入指纹(resolve_state 读穿、执行等价
                     # 但指纹不同:往「多确认一次」方向错,不来「漏确认」)。
                     "ui_field_states": (
                         (scen_payload.get("ui") or {}).get("fieldStates")
                         or {})},
        "scheme": {k: scheme_payload.get(k) for k in (
            "serviceBindings", "dataSetSelection", "dataSetIds")},
        # 方案身份投影(AC-50,复核 P1):内容七要素之外记录不可变
        # ``scheme_uid``、**方案修订**(§11.5「实际 Scheme 及修订」——
        # 修订推进即版本变化,重排/修复命令 +1 同样触发重确认)与组合
        # 溯源(id+name+revision —— account_combo 修订纪律的既有声明)。
        # 删原方案同内容重建 = 新 uid → 指纹变 → 重新确认;换绑组合/
        # 组合条目变更(+revision)同理 —— M2 已提供不可变身份,下游
        # 按内容辨认的缺口在此收口。
        "scheme_identity": scheme_identity,
        # 目标身份投影(§11.5「实际目标项目、模板及版本」):实际执行
        # 项目(不可复用 project_uid)+ 本地模板行 id 及**内容版本
        # revision**(0071 行级触发器推进;拆表前取 updated_at —— 任何
        # 写入都推进、非内容写入也推进,不能作版本,计划 D2 同款裁定)。
        "target": target_identity,
        # 七项确认输入(0071):确认面与派发面同源同值
        "confirmation": confirmation,
        # 执行配置组块(0072,计划切片 2):``exec_config.fingerprint_
        # block`` = 规范化投影(systems 的 service/aliases/bindings/
        # carryOverrides/carryRemovals)+ revision。不含 configId 与
        # name —— 重绑到投影与版本均相同的行指纹不变(只记审计);
        # is_default 不推进版本,设默认不迫使重新确认;绑定行内容变化
        # 或未绑定时默认 C1→C2 改变投影 → 失配暂停重确认。
        "exec_config": exec_config,
        "dataset_row": row_dict,
        "cron": cron,
        "base_urls": dict(alias_urls or {}),
        # 别名表凭证默认命中(member+ 可改全局层,与 base_url 同入指纹)
        "alias_creds": dict(alias_creds or {}),
        # S5(D4):默认命中集合的取用绑定 id(换绑不同账号 = 订阅
        # 者应知情;模板属主池口径,同模板同指纹不变量保持)
        "slot_bindings": dict(slot_bindings or {}),
    }
    return hashlib.sha256(
        _canonical_json(projection).encode("utf-8")).hexdigest()


async def _scheme_identity_of(
    db, scheme: ComposerRunScheme | None,
) -> dict | None:
    """订阅指纹的方案身份投影(:func:`consent_fingerprint_of` 的输入;
    无方案 → None)。组合行按 id 取当前溯源快照 —— 订阅确认与派发前
    复核的同一取数实现(:func:`_load_exec_shape`),修订在两处看到同一值。"""
    if scheme is None:
        return None
    from ..models.account_combo import AccountCombo

    combo = (await db.get(AccountCombo, scheme.account_combo_id)
             if scheme.account_combo_id is not None else None)
    return {
        "schemeUid": scheme.scheme_uid,
        "schemeRevision": scheme.revision,
        "combo": ({"id": combo.id, "name": combo.name,
                   "revision": combo.revision}
                  if combo is not None else None),
    }


async def _target_identity_of(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    proj_row=None,
) -> dict | None:
    """订阅指纹的目标身份投影(§11.5):实际目标项目(id + 不可复用
    ``project_uid``,§13.2)+ 本地模板行 id 及内容版本 ``revision``
    (0071 行级触发器推进;拆表前取行 ``updated_at`` —— 任何写入都
    推进、令牌解绑等非内容写也推进,版本口径见计划 D2 同款裁定)。
    同 UID 目标迁移、模板内容列修订不再漏确认。"""
    if scen is None:
        return None
    from ..models.project import Project as _Proj

    proj = proj_row if proj_row is not None else await db.get(
        _Proj, scen.project_id)
    # revision 显式取数(同步 ORM 读不安全):同会话写模板行后该属性
    # 可能过期待回填 —— 显式 SELECT 自动先 autoflush,读到本次写入
    # 推进后的版本;订阅面与派发面同值同口径。
    revision = (await db.execute(
        select(IntegrationTask.revision).where(
            IntegrationTask.id == tpl.id))).scalar_one_or_none()
    return {
        "projectId": scen.project_id,
        "projectUid": (str(proj.project_uid) if proj is not None else None),
        "templateId": tpl.id,
        "templateVersion": int(revision or 0),
    }


async def _load_exec_shape(
    db, scheme_id: str | None, scen: ComposerScenario,
) -> tuple[ComposerRunScheme | None, dict, dict, dict, str | None]:
    """执行形态装载(W0a 抽出;0071 起服务于**模板建议寻址**面 ——
    W1 创建前置预览与别名清单):场景限定的方案(S0①)、方案载荷、
    服务绑定、数据集首行(S0① 场景归属收口)、数据集名。

    方案选择段(§11.5 复核 P1:未绑定/显式绑定分流):未指定 → 既定
    默认选择规则(:func:`scheme_store.resolve_for_run` 的回落语义);
    **显式指定 → 须属本场景,失效(缺失/跨场景)不回落默认、直接报
    IntegrationRunError("explicit_scheme_invalid")**。订阅面不走本函数
    —— 确认值固化在订阅行,派发按固化 UID 取行
    (:func:`_scheme_of_subscription`)。"""
    from .scheme_store import resolve_for_run

    if scheme_id:
        scheme = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == scheme_id,
            ComposerRunScheme.scenario_id == scen.scenario_id
        ))).scalar_one_or_none()
        if scheme is None:
            raise IntegrationRunError(
                "explicit_scheme_invalid",
                f"执行方案引用已失效(缺失或不属于目标场景): {scheme_id}")
    else:
        scheme = await resolve_for_run(db, scen.scenario_id, None)
    scheme_payload, bindings, row_dict, dataset_name = \
        await _exec_shape_of_scheme(db, scen, scheme)
    return scheme, scheme_payload, bindings, row_dict, dataset_name


async def _template_env(db, scen: ComposerScenario,
                        scheme_payload: dict | None,
                        identity_names: list[str] | None = None):
    """模板执行标签(§8.2,ADR-0003 #21):**有效身份标签 >
    场景项目默认 > 平台默认**。方案不携带环境链位;``identity_names`` =
    模板定义的有效身份集(调用方给;缺省现场解析)。

    仍不吃任何个人维度:订阅实例的知情同意按模板内容算,「同一模板
    全订阅者同一指纹」(不变量)—— 标签由模板(身份 / 项目)决定。
    """
    from .env_chain import resolve_execution_tag
    from .service_aliases import exec_auth_aliases_of_definition
    names = identity_names
    if names is None:
        names = list(await exec_auth_aliases_of_definition(
            db, definition_from_payload(scen.payload),
            scheme_payload.get("serviceBindings") or {}))
    return await resolve_execution_tag(
        db, identity_names=names, project_id=scen.project_id)


async def normal_project_of(db, tpl: IntegrationTask) -> int | None:
    """模板所属**普通**项目 id(UPC M2:kind 判定 —— 私有空间/公共项目
    模板 → None;旧「project_id 非空且非公共」口径随真实容器退役,
    否则私有空间模板会被误配项目凭证源)。"""
    if tpl.project_id is None:
        return None
    from ..models.project import Project

    proj = await db.get(Project, tpl.project_id)
    if proj is None or proj.kind != "normal":
        return None
    return tpl.project_id


async def instance_cred_project_id(
    db, sub: IntegrationSubscription, tpl: IntegrationTask,
) -> int | None:
    """S8:订阅执行用的项目凭证池 —— ``credential_source='project'``
    且模板属普通项目 → 该项目;否则 None(持有人个人池)。

    01-03 §4.1 双保险:holder(含 owner)须仍是项目成员 —— 被移出即
    不再吃项目凭证池(执行前成员闸通常先拦,此处防闸序/复活钩子的
    失效面);非成员回落个人池,预检按 missing_credential 口径暂停。"""
    if sub.credential_source != "project":
        return None
    pid = await normal_project_of(db, tpl)
    if pid is None or sub.holder_id is None:
        return pid
    from .zone import can_use_project_credentials
    if not await can_use_project_credentials(db, sub.holder_id, pid):
        return None
    return pid


async def _slot_bindings_of(db, tpl: IntegrationTask,
                            scen: ComposerScenario,
                            scheme_payload: dict,
                            row_dict: dict | None = None) -> dict[str, int]:
    """S5:别名默认命中集合的取用绑定 id(模板属主池 + 模板环境;
    S6 起按方案绑定选中的生效别名命中)。

    S8:普通项目模板取**项目凭证池**(项目集成默认用项目凭证;模板级
    不变量 —— 同模板同指纹,与实例来源无关)。"""
    from .run_prepare import binding_ids_for, lookup_row_bindings, row_binding_refs
    from .service_aliases import credential_alias_hits

    hits = await credential_alias_hits(
        db, definition_from_payload(scen.payload).get("steps") or [],
        scheme_payload.get("serviceBindings") or {})
    refs = row_binding_refs(row_dict)
    if not hits and not refs:
        return {}
    # §8.3:取用不校验标签 —— 绑定 id/行级覆盖不再带环境位
    cred_pid = await normal_project_of(db, tpl)
    out = await binding_ids_for(
        db_module.SessionLocal, tpl.owner_id, sorted(set(hits.values())),
        cred_project_id=cred_pid) if hits else {}
    if refs:
        # M2b Q3:首行账号列覆盖的绑定 id 进指纹(订阅人知情;缺失记 -1)
        hit, _m, _e = await lookup_row_bindings(
            db, tpl.owner_id, set(refs.items()),
            cred_project_id=cred_pid)
        for slot, alias in refs.items():
            b = hit.get((slot, alias))
            # PickedIdentity 的绑定标识是 account_id(与 run_dispatcher
            # 同类修复 —— 此前读不存在的 .id,首行含 @slot 列且命中即
            # AttributeError,打击订阅摘要/比对/定时执行三路径)。
            out = {**out, slot: b.account_id if b is not None else -1}
    return out


async def _alias_urls_of(db, scen_payload: dict,
                        env=None) -> dict[str, str]:
    """场景引用服务的 base_url 集合(执行期活解析;指纹与物化共用)。

    ``env``(S2.1):模板环境(:func:`_template_env`),并入部署表地址。

    查询异常**向上抛** —— consent 闸调用方按失败口径收口(本轮不执行
    run=channel):不得以空集算指纹(误判 template_changed)、不得跳过
    比对(绕闸)。非 consent 路径(owner/platform)沿用「增强项失败
    跳过」旧口径,由调用方 try/except。
    """
    from . import service_aliases
    return await service_aliases.base_urls_for(
        db, sorted(referenced_services(
            definition_from_payload(scen_payload).get("steps") or [])),
        env=env)


async def _exec_shape_of_scheme(
    db, scen: ComposerScenario, scheme: ComposerRunScheme | None,
) -> tuple[dict, dict, dict, str | None]:
    """按**已解析**的方案行装载执行形态:组合垫底(M3,v4 §3.2 ——
    合并终值写回视图,不写回 ORM payload)+ 数据集首行(S0① 场景
    归属收口)。``scheme=None`` → 空配方(raw / 无方案场景)。
    ``_load_exec_shape``(模板建议寻址)与确认形态装载共用,不另开
    漂移面。"""
    from .run_prepare import find_dataset_by_id

    scheme_payload = (scheme.payload if scheme else {}) or {}
    if scheme is not None:
        from .account_combo import scheme_bindings_with_combo
        _merged = await scheme_bindings_with_combo(db, scheme)
        scheme_payload = dict(scheme_payload)
        scheme_payload["serviceBindings"] = _merged
    bindings = dict(scheme_payload.get("serviceBindings") or {})
    # P1 取一行:首个选中数据集的首行;未选 = 裸基线
    row_dict: dict = {}
    dataset_name: str | None = None
    sel = scheme_payload.get("dataSetSelection") or []
    ds_id = None
    if sel and isinstance(sel[0], dict) and sel[0].get("datasetId"):
        ds_id = str(sel[0]["datasetId"])
    if not ds_id:
        ids = scheme_payload.get("dataSetIds") or []
        ds_id = str(ids[0]) if ids else None
    if ds_id:
        ds = await find_dataset_by_id(db, ds_id)
        # S0①(G-A):数据集必须属于本场景 —— get_row 按 dataset_id
        # 全局查(归属检查只在 data_sets 路由层),跨场景不注入
        if ds is not None and ds.scenario_id == scen.scenario_id:
            dataset_name = ds.name or None
            if ds.rows:
                row_dict = dict(ds.rows[0] or {})
    return scheme_payload, bindings, row_dict, dataset_name


class ConfirmationShape:
    """确认 DTO 的装载结果(预览/确认/派发闸共用;0071)。

    ``confirmation`` = :func:`confirmation_projection` 的规范化七项
    确认输入;``scheme`` 为解析出的方案行(default/explicit 固化其
    ``scheme_uid``,raw 为 None)。
    """

    __slots__ = ("bindings", "confirmation", "dataset_name", "row_dict",
                 "scheme", "scheme_payload")

    def __init__(self, *, confirmation: dict,
                 scheme: ComposerRunScheme | None,
                 scheme_payload: dict, bindings: dict, row_dict: dict,
                 dataset_name: str | None) -> None:
        self.confirmation = confirmation
        self.scheme = scheme
        self.scheme_payload = scheme_payload
        self.bindings = bindings
        self.row_dict = row_dict
        self.dataset_name = dataset_name


async def resolve_confirmation_shape(
    db, tpl: IntegrationTask, scen: ComposerScenario, dto: dict,
) -> ConfirmationShape:
    """按确认 DTO 装载执行形态 + 规范化确认投影(D7:预览、确认与
    派发指纹同一实现)。

    schemeChoice(§11.5):``raw`` → 无方案(scheme_uid 恒空);
    ``explicit`` → schemeId 须属本场景,解析出行并固化不可变
    ``scheme_uid``;``default`` → 唯一合法默认(is_default;无默认
    报错,**禁止选第一条** —— 冻结设计「无唯一合法默认时暂停」的
    确认面收口)。schemeId 只用于请求寻址;Scheme 身份的比较一律用
    scheme_uid。"""
    choice = str(dto.get("schemeChoice") or "default")
    scheme: ComposerRunScheme | None = None
    if choice == "raw":
        scheme = None
    elif choice == "explicit":
        sid = str(dto.get("schemeId") or "")
        if not sid:
            raise IntegrationRunError(
                "scheme_not_owned", "explicit 选择必须携带 schemeId")
        scheme = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == sid,
            ComposerRunScheme.scenario_id == scen.scenario_id,
        ))).scalar_one_or_none()
        if scheme is None:
            raise IntegrationRunError(
                "scheme_not_owned",
                f"执行方案不存在或不属于该场景: {sid}")
    else:
        if choice != "default":
            raise IntegrationRunError(
                "scheme_choice_invalid",
                f"schemeChoice ∈ default | explicit | raw,收到: {choice}")
        scheme = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == scen.scenario_id,
            ComposerRunScheme.is_default == True,
        ))).scalar_one_or_none()
        if scheme is None:
            raise IntegrationRunError(
                "scheme_default_missing",
                "该场景没有默认方案:请显式选择方案,或以 raw 确认空配方")
    scheme_payload, bindings, row_dict, dataset_name = \
        await _exec_shape_of_scheme(db, scen, scheme)
    # 凭证来源投影取**存储语义**(personal → NULL 列):确认面与派发
    # 闸都经本投影,两处同值才不产生假性 template_changed
    _cred = dto.get("credentialSource")
    confirmation = confirmation_projection(
        trigger_cron=str(dto.get("triggerCron") or tpl.trigger_cron),
        result_policy=str(dto.get("resultPolicy") or "latest"),
        target_system=str(dto.get("targetSystem") or ""),
        output_mapping=dict(dto.get("outputMapping") or {}),
        state_mapping=dict(dto.get("stateMapping") or {}),
        credential_source=("project" if _cred == "project" else None),
        scheme_choice=choice,
        # 寻址快照与固化身份都取解析行(确认面即固化点)
        scheme_id=(scheme.scheme_id if scheme is not None else None),
        scheme_uid=(str(scheme.scheme_uid) if scheme is not None else None),
    )
    return ConfirmationShape(
        confirmation=confirmation, scheme=scheme,
        scheme_payload=scheme_payload, bindings=bindings,
        row_dict=row_dict, dataset_name=dataset_name)


async def confirmation_fingerprint(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    shape: ConfirmationShape,
    exec_config: dict | None = None,
) -> str:
    """shape(装载行)→ 同意指纹(订阅摘要 / 重确认 / 派发前三个
    计算点同一算法)。``exec_config``(0072)= 绑定解析出的指纹组块
    (:func:`exec_config.fingerprint_block`;无配置 = None)。别名
    查询失败向上抛(确认面 503 口径)。"""
    # 目标身份先取快照:别名/绑定查询可能中途提交并使 ORM 行过期
    # (过期属性的同步读 = MissingGreenlet),快照必须落袋于任何
    # 内部 await 之前。
    target_identity = await _target_identity_of(db, tpl, scen)
    alias_urls = await _alias_urls_of(
        db, scen.payload, await _template_env(db, scen, shape.scheme_payload))
    from .service_aliases import credential_alias_hits
    hits = await credential_alias_hits(
        db, definition_from_payload(scen.payload).get("steps") or [],
        shape.bindings)
    slot_bindings = await _slot_bindings_of(
        db, tpl, scen, shape.scheme_payload, shape.row_dict)
    return consent_fingerprint_of(
        scen.payload, shape.scheme_payload, shape.row_dict,
        shape.confirmation["triggerCron"], alias_urls,
        alias_creds=hits, slot_bindings=slot_bindings,
        scheme_identity=await _scheme_identity_of(db, shape.scheme),
        target_identity=target_identity,
        confirmation=shape.confirmation,
        exec_config=exec_config)


async def _scheme_of_subscription(
    db, scen: ComposerScenario, sub: IntegrationSubscription,
) -> ComposerRunScheme | None:
    """订阅的派发方案(身份 = 固化的 ``scheme_uid``,§11.5):default
    与 explicit 同按 UID 取行 —— 删除后同号重建(新 UID)、默认改指、
    方案行迁移场景都算失效;raw 无方案。失效(None)由调用方按
    template_changed 暂停(验收 5:原 UID 失效保持暂停)。"""
    if sub.scheme_choice == "raw" or not sub.scheme_uid:
        return None
    return (await db.execute(select(ComposerRunScheme).where(
        ComposerRunScheme.scheme_uid == sub.scheme_uid,
        ComposerRunScheme.scenario_id == scen.scenario_id,
    ))).scalar_one_or_none()


async def get_subscription(
    db, tpl_id: int, holder_id: int,
) -> IntegrationSubscription | None:
    """模板下当前持有人的订阅(只读,不播种:订阅即确认,未订阅
    409 引导确认 —— W0a① 口径不变)。"""
    return (await db.execute(select(IntegrationSubscription).where(
        IntegrationSubscription.template_id == tpl_id,
        IntegrationSubscription.holder_id == holder_id))).scalar()


async def refresh_consent_fingerprint(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    sub: IntegrationSubscription,
) -> str:
    """按订阅行**已固化的确认值**重算并写入同意指纹与确认时刻。

    确认值与内容都不变时的同值重封口径(测试/维护场景:模板行被
    移动等管理写之后,模拟「同会话重新确认」把闸面喂到指纹匹配,
    以验证**指纹之外**的独立闸,如 §11.5 派发前同区核对)。确认写面
    的正规入口是 subscribe —— 本函数不改变确认语义,只按现值重算。
    """
    scheme = await _scheme_of_subscription(db, scen, sub)
    scheme_payload, bindings, row_dict, _ = \
        await _exec_shape_of_scheme(db, scen, scheme)
    shape = ConfirmationShape(
        confirmation=confirmation_of_subscription(sub), scheme=scheme,
        scheme_payload=scheme_payload, bindings=bindings,
        row_dict=row_dict, dataset_name=None)
    fp = await confirmation_fingerprint(db, tpl, scen, shape)
    sub.consent_fingerprint = fp
    sub.consented_at = _now()
    return fp


async def subscription_view(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    shape: ConfirmationShape,
    exec_config: dict | None = None,
) -> dict:
    """订阅确认摘要(W0a③ + 0071):只暴露执行所需结构信息(步骤
    系统·方法·只读标记、凭证别名、服务地址、数据集名、cron),不含
    场景全文与数据值(私有场景可见性边界,§2.1)。

    0071:摘要按**确认形态**装载(``shape`` = 调用方用订阅行自身值或
    建议值/编辑后 DTO 经 :func:`resolve_confirmation_shape` 装载)——
    摘要、确认与派发指纹同源;``schemeUid`` 与规范化 ``confirmation``
    一并返回,前端编辑后带 DTO 重取摘要、提交时回带 expected_
    fingerprint。场景装载移至调用方(摘要与确认共用同一次装载)。

    P1:锚点步骤的 method/path 存储里被 strip_binding_fields 剥掉,
    摘要按 :func:`_anchored_call_shape` 从 plate 取(钉修订按修订、
    integration 取当前定义),readonly 与只读闸同口径 —— 含
    ``query_safe``(如 jira search 是 POST 但实际只读)。契约不可得
    显示「未知方法」且标「写」(fail-closed:看不出写不写的按写对待)。
    """
    aliases = await _auth_aliases_of(db, scen.payload, shape.bindings)
    alias_urls = await _alias_urls_of(
        db, scen.payload, await _template_env(db, scen, shape.scheme_payload))
    fp = await confirmation_fingerprint(
        db, tpl, scen, shape, exec_config)
    meta_plate = (((definition_from_payload(scen.payload) or {}).get("meta") or {})
                  .get("plate") or {})
    steps = []
    for st in (steps_from_payload(scen.payload) or []):
        st = st if isinstance(st, dict) else {}
        call = st.get("call") or {}
        endpoint = str(st.get("endpoint") or "")
        method, path, query_safe = await _anchored_call_shape(st, meta_plate)
        steps.append({
            "service": call.get("service")
            or (endpoint.split(".")[0] if endpoint else None),
            "method": method,
            "path": path,
            "endpoint": st.get("endpoint"),
            "readonly": method in _SAFE_METHODS or query_safe,
        })
    # 回显 = **DTO 形态**(round-trip 稳定):确认投影内部用存储语义
    # (personal → NULL 列),但摘要回给前端的 confirmation 必须能原样
    # 回传 —— credentialSource 回 None 会被缺省规则重默认(普通项目
    # 模板 → project),覆盖已确认的个人凭证并翻转指纹(409 假性
    # stale)。指纹本体仍按存储语义计算,不随回显变化。
    echo = dict(shape.confirmation)
    if echo.get("credentialSource") is None:
        echo["credentialSource"] = "personal"
    return {"fingerprint": fp,
            "confirmation": echo,
            "schemeUid": shape.confirmation["schemeUid"],
            "steps": steps, "authAliases": aliases,
            "baseUrls": alias_urls, "datasetName": shape.dataset_name,
            "cron": shape.confirmation["triggerCron"]}


async def scenario_aliases(
    db, scen: ComposerScenario, scheme_id: str | None,
) -> list[str]:
    """场景+方案(可选)的注入清单(W1 创建前置预览用;与执行期
    `_auth_aliases_of` 同口径:${auth.*} 扫描 ∪ 步骤服务条目)。"""
    _, _, bindings, _, _ = await _load_exec_shape(db, scheme_id, scen)
    return await _auth_aliases_of(db, scen.payload, bindings)


async def auth_aliases_view(db, tpl: IntegrationTask) -> list[str]:
    """任务当前注入清单(W0b④;与执行期 `_auth_aliases_of` 同口径:
    场景 ${auth.*} 扫描 ∪ 步骤服务条目)。场景缺失返回空。"""
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
        if tpl.scenario_id else None
    if scen is None:
        return []
    return await scenario_aliases(db, scen, tpl.scheme_id)


async def _record_activity(db, sub: IntegrationSubscription,
                           tpl: IntegrationTask,
                           kind: str, detail: dict) -> None:
    """时间线:集成边沿事件(subscribed/unsubscribed/paused/resumed/
    check_flipped/run_flipped)。

    只落订阅(holder 是真实用户)。调用点全部在业务 commit 之后;
    best-effort(activity.record 自兜底)。"""
    from . import activity
    if not sub.holder_id:
        return
    await activity.record(
        db, actor_id=sub.holder_id, kind=kind,
        resource_type="integration", resource_id=str(tpl.id),
        detail={"name": tpl.name, **detail}, coalesce=False)


async def _lease_alive(db, sub: IntegrationSubscription, lease) -> bool:
    """本轮运行的租约判定(P0-3.1,webhook 设计 v3:行锁单事务版)。

    ``running_since`` 是本次运行的令牌(认领时写入)。FOR UPDATE 锁行
    取最新值,``state='running'`` 且 ``running_since == lease`` 才是本轮
    运行;不满足即迟到 —— 本轮已被租约回收(timeout 收口)或被新一轮
    认领,迟到的结果/暂停都不得改写行。持锁直至调用方 commit/rollback,
    判定与写入同一事务:进程在两者之间崩溃只会回滚,订阅仍是 running,
    由现有租约回收接管(**不引入 finishing 中间态** —— 那会把崩溃窗口
    留在一个新状态里,回收与前端都要跟着扩,v3 讨论定案弃用)。

    ``lease=None``(测试直调等无认领上下文的旧路径)跳过判定、维持
    旧行为;生产两条入口(调度 ``_spawn``、手动端点)恒传。"""
    if lease is None:
        return True
    from ..core.timeutil import ensure_aware
    await db.refresh(sub, with_for_update=True)
    return (sub.state == "running"
            and sub.running_since is not None
            and ensure_aware(sub.running_since) == ensure_aware(lease))


def _late_result(inst_id: int, lease) -> dict:
    """迟到结果的统一返回(不记为失败 —— 本轮已被回收/新一轮接手)。

    只收标量参数:调用点 rollback 后 ORM 属性已过期,异步会话上再读
    会触发隐式懒加载(MissingGreenlet)。"""
    logger.info(
        "integration: instance {} 迟到结果丢弃(租约不匹配,lease={})",
        inst_id, lease)
    return {"status": "discarded", "durationMs": 0,
            "error": "租约不匹配,迟到结果已丢弃"}


async def _pause_consent_changed(
    db, sub: IntegrationSubscription, tpl: IntegrationTask, *,
    paused_reason: str, message: str, lease=None,
) -> dict:
    """知情同意闸暂停(非运行失败:不动 last_run_at/fail_streak,不走
    运维/结论通知通道;直接通知持有人)。

    N2 分类:这是「运维态」写入而非运行结果 —— 不经 _finish 是设计
    决策(暂停发生在执行之前,没有 run 可回写),见订阅模型 docstring
    的 state 写入点分类表。P0-3.1:同走租约判定 —— 迟到的暂停(made_
    private/template_changed)不得把已被回收、重新调度的新一轮运行
    按停;判定失败 = rollback 释放锁,零字段改动。"""
    _sub_id = sub.id            # 回滚后属性过期,先取标量
    if not await _lease_alive(db, sub, lease):
        await db.rollback()
        return _late_result(_sub_id, lease)
    sub.state = "paused"
    sub.paused_reason = paused_reason
    sub.last_error = message[:500]
    sub.running_since = None
    # P2-2(webhook 设计 v3 §5.1/D9):同意闸暂停也回调 integration.paused
    # (注册方自己的订阅才回,D12 判定在 enqueue 内)—— 同事务写行。
    from ..core.timeutil import iso_utc_z
    from .webhook_outbox import enqueue_integration_event
    await enqueue_integration_event(
        db, tpl, sub, event_type="integration.paused",
        fields={"reason": paused_reason, "message": message[:500],
                "at": iso_utc_z(_now())})
    await db.commit()
    from .webhook_outbox import wake
    wake()
    await _record_activity(db, sub, tpl, "integration.paused",
                           {"reason": paused_reason})
    try:
        from .notifications import create_notification
        if sub.holder_id:
            await create_notification(
                db, user_id=sub.holder_id, type_="integration",
                title=f"集成任务「{tpl.name}」需要重新确认",
                body=message, link="/integrations")
    except Exception:
        logger.warning("integration: consent notify failed")
    return {"status": "paused", "durationMs": 0, "error": message}


async def retire_templates_for_public_target(
    db, *, scenario_id: str | None = None,
    suite_id: int | None = None,
) -> list:
    """S1.3 公共内容下架连带:引用该场景/套件**公共副本**的公共模板
    软删(``removed_at``;订阅卡片转「已移除」态)。返回软删的模板,
    调用方在提交后用 :func:`notify_subscribers` 发人话通知(与模板
    删除同口径)。平台模板(is_platform_template)同样软删 —— 其引用
    的公共场景下架后无内容可执行。"""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from ..models.integration_task import IntegrationTask
    from ..services.zone import public_project_id as _ppid_retire

    conds = [
        IntegrationTask.removed_at.is_(None),
        IntegrationTask.project_id == await _ppid_retire(db),
    ]
    if scenario_id is not None:
        conds.append(IntegrationTask.scenario_id == scenario_id)
    if suite_id is not None:
        conds.append(IntegrationTask.suite_id == suite_id)
    tpls = (await db.execute(
        select(IntegrationTask).where(*conds))).scalars().all()
    now = datetime.now(UTC)
    for tpl in tpls:
        tpl.removed_at = now
    return tpls


async def notify_subscribers(
    tpl: IntegrationTask, *, title: str, message: str,
) -> int:
    """W2(G-E):向全部非 owner 持有人发通知(模板删除等管理事件)。"""
    async with db_module.SessionLocal() as db:
        holders = (await db.execute(
            select(IntegrationSubscription.holder_id).where(
                IntegrationSubscription.template_id == tpl.id,
                IntegrationSubscription.holder_id != tpl.owner_id,
            ))).scalars().all()
    for uid in holders:
        try:
            from .notifications import create_notification
            async with db_module.SessionLocal() as ndb:
                await create_notification(
                    ndb, user_id=uid, type_="integration",
                    title=title, body=message, link="/integrations")
        except Exception:
            logger.warning("integration: subscriber notify failed")
    return len(holders)


async def pause_subscriber_instances(
    tpl: IntegrationTask, *, paused_reason: str, message: str,
) -> int:
    """W0a⑤(G-C):模板转 private 等 —— 暂停全部非 owner 订阅并
    逐持有人通知;已暂停的不动(不覆盖真实成因)。UPC 3B 取消位接线:
    running 订阅同样暂停(名下非终态执行经统一取消入口置取消位、
    清 due、保留 running_since,在飞的按撤销协作取消收口)。
    返回置取消位的执行数。"""
    from . import integration_dispatch as _idp
    async with db_module.SessionLocal() as db:
        sub_ids = list((await db.execute(
            select(IntegrationSubscription.id).where(
                IntegrationSubscription.template_id == tpl.id,
                IntegrationSubscription.holder_id != tpl.owner_id,
                IntegrationSubscription.state.in_(("idle", "running")),
            ).order_by(IntegrationSubscription.id))).scalars().all())
    cancelled = await _idp.pause_subscriptions_for_revocation(
        db_module.SessionLocal, sub_ids,
        reason=paused_reason, message=message)
    name = tpl.name
    async with db_module.SessionLocal() as db:
        rows = ((await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.id.in_(sub_ids))))
            .scalars().all()) if sub_ids else []
        for r in rows:
            await _record_activity(db, r, tpl, "integration.paused",
                                   {"reason": paused_reason})
        holders = [r.holder_id for r in rows]
    for uid in holders:
        try:
            from .notifications import create_notification
            async with db_module.SessionLocal() as ndb:
                await create_notification(
                    ndb, user_id=uid, type_="integration",
                    title=f"集成任务「{name}」已暂停",
                    body=message, link="/integrations")
        except Exception:
            logger.warning("integration: pause notify failed")
    return cancelled


async def pause_retired_template_subscriptions(
    tpls, *, message: str,
) -> int:
    """模板软删/公共内容下架的撤销面(UPC 3B 取消位接线):软删模板的
    存量订阅(含 owner 自有)按 template_changed 暂停(派发侧预检同
    枚举),名下非终态执行经统一取消入口置取消位(撤销来源)、清 due、
    保留 running_since。已暂停的不动。返回置取消位的执行数。"""
    from . import integration_dispatch as _idp
    n = 0
    for tpl in tpls:
        async with db_module.SessionLocal() as db:
            sub_ids = list((await db.execute(
                select(IntegrationSubscription.id).where(
                    IntegrationSubscription.template_id == tpl.id,
                    IntegrationSubscription.state.in_(("idle", "running")),
                ).order_by(IntegrationSubscription.id))).scalars().all())
        if sub_ids:
            n += await _idp.pause_subscriptions_for_revocation(
                db_module.SessionLocal, sub_ids,
                reason="template_changed", message=message)
    return n


async def pause_instances_of_removed_member(project_id: int, user_id: int) -> int:
    """01-03 §4.1:成员移除联动 —— 暂停该成员在**本项目模板**上的全部
    订阅(owner 自有订阅含:属主身份不替代成员关系)。

    paused_reason 沿用 made_private(恢复路径 = 重新确认订阅,与
    S8 执行闸同枚举)。UPC 3B 取消位接线:running 订阅同样暂停
    (非终态执行置取消位、清 due、保留 running_since,在飞的按撤销
    协作取消收口);已暂停的不动。执行闸是权威,本联动 = 即时收口 +
    人话通知。返回暂停的订阅数。"""
    from . import integration_dispatch as _idp
    async with db_module.SessionLocal() as db:
        tpl_ids = (await db.execute(select(IntegrationTask.id).where(
            IntegrationTask.project_id == project_id,
            IntegrationTask.removed_at.is_(None)))).scalars().all()
        if not tpl_ids:
            return 0
        sub_ids = list((await db.execute(
            select(IntegrationSubscription.id).where(
                IntegrationSubscription.template_id.in_(tpl_ids),
                IntegrationSubscription.holder_id == user_id,
                IntegrationSubscription.state.in_(("idle", "running")),
            ).order_by(IntegrationSubscription.id))).scalars().all())
    msg = ("你已被移出模板所属项目,执行已暂停;重新加入项目后请"
           "重新确认订阅")
    await _idp.pause_subscriptions_for_revocation(
        db_module.SessionLocal, sub_ids,
        reason="made_private", message=msg)
    async with db_module.SessionLocal() as db:
        rows = ((await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.id.in_(sub_ids))))
            .scalars().all()) if sub_ids else []
        for r in rows:
            tpl = await db.get(IntegrationTask, r.template_id)
            await _record_activity(db, r, tpl, "integration.paused",
                                   {"reason": "made_private",
                                    "memberRemoved": True})
        count = len(rows)
    if count:
        try:
            from .notifications import create_notification
            async with db_module.SessionLocal() as ndb:
                await create_notification(
                    ndb, user_id=user_id, type_="integration",
                    title=f"{count} 个项目集成任务已暂停",
                    body=msg, link="/integrations")
        except Exception:
            logger.warning("integration: member-removal notify failed")
    return count


async def run_instance(subscription_id: int, *, lease=None) -> dict:
    """执行一个订阅并回写状态。不写执行记录;明文凭证只存在于
    materialize 产物与通道请求内(case 落临时目录,执行后删除)。

    **UPC 3B:本函数保留为测试/兼容直驱管线** —— 生产派发全部改走
    execution_queue(integration 任务)→ integration_dispatch 的恢复
    驱动器(认领事务建 Execution,解析/冻结/签发/握手/消费按恢复窗口
    推进);调度与手动触发不再直调本函数。

    0071:订阅行(integration_subscriptions)承载确认值与调度状态;
    方案按订阅固化的 ``scheme_uid`` 取行(:func:`_scheme_of_subscription`),
    同意闸按订阅行自己的七项确认值重算指纹。

    ``lease`` = 认领时写入的 ``running_since``(P0-3.1):经 :func:`_finish`
    / :func:`_pause_consent_changed` 的租约判定丢弃迟到结果;``None``
    (测试直调)跳过判定。

    返回 {status, durationMs, error}(手动执行回显用)。
    """
    from . import plate_client
    from .run_prepare import (
        AuthResolveError,
        MissingAuthAliases,
        compose_scenario,
        prepare_exec,
    )

    started = _now()
    async with db_module.SessionLocal() as db:
        sub = await db.get(IntegrationSubscription, subscription_id)
        if sub is None:
            raise IntegrationRunError("subscription_not_found", "订阅不存在")
        tpl = await db.get(IntegrationTask, sub.template_id)
        if tpl is None or tpl.removed_at is not None:
            raise IntegrationRunError(
                "template_removed", "功能已移除,不可执行")
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
            if tpl.scenario_id else None
        if scen is None:
            raise IntegrationRunError(
                "scenario_not_found", f"场景不存在: {tpl.scenario_id}")
        # §11.5(0071):订阅的方案按固化 UID 取行 —— 删除后同号重建
        # (新 UID)、默认改指都算失效,**暂停订阅**、禁止改跑默认
        # 方案;raw 无方案。与 blocked 闸同位零派发;重新确认后恢复
        # (template_changed ∈ 重确认恢复集合)。
        scheme = await _scheme_of_subscription(db, scen, sub)
        if sub.scheme_choice != "raw" and scheme is None:
            return await _pause_consent_changed(
                db, sub, tpl,
                paused_reason="template_changed",
                message="确认的执行方案已失效(被删除或同号重建),"
                        "请重新确认订阅", lease=lease)
        # 执行前段(形态装载/只读闸/同意闸/prepare_exec)整段兜底:
        # 非凭证类异常(数据库抖动、装载查询失败、plate 其它故障)裸抛
        # 会被 _spawn 吞成 warning,订阅卡 running 到租约回收(≈15
        # 分钟),期间用户看不到任何原因 —— 统一 channel 收口,当轮
        # 可见(与下方 convert/物化段兜底同一哲学)。
        try:
            scheme_payload, bindings, row_dict, _ds_name = \
                await _exec_shape_of_scheme(db, scen, scheme)

            # §20.3 统一装配闸(UPC M3 schedule/execute 面):方案待修复
            # (blocked)不进入任何装配/凭证解析 —— **立即暂停订阅**
            # (复核 P1 终裁:不再当轮 channel 收口后继续调度;修复后
            # 须重新确认 —— 非 _RESUMABLE,resume 409 引导再订阅);
            # 零派发(先于任何装配/凭证解析,与 working_preview 同位;
            # 与 require_ready 接入约定第 3 步一致,不透传内部 reason)。
            if scheme is not None and scheme.repair_status == "blocked":
                return await _pause_consent_changed(
                    db, sub, tpl,
                    paused_reason="scheme_blocked",
                    message=f"运行方案「{scheme.name}」处于待修复状态"
                            "(组合依赖受阻),执行已暂停;请在方案修复"
                            "入口完成修复后重新确认订阅",
                    lease=lease)

            # A-4/W6(版本模型 §6):声明 working 的场景拒绝触发集成 ——
            # 不计入入库标准的预览执行不进集成链。external 不受影响
            # (working_preview 只看锚点系统的钉定状态)。调度路径与手动
            # 触发路由的双闸之一;手动面在 routers/integration.py 先行 409。
            from .run_semantics import working_preview
            if working_preview(scen.payload):
                return await _finish(
                    db, sub, tpl, "channel",
                    "场景声明 working(预览执行),集成任务拒绝触发:"
                    "请在编排器钉定修订后重试(外部服务不受影响)",
                    lease=lease)

            # ── webhook v4 §3.3:定时任务运行前复核 #1–#6 ──────────
            # #1–#4/#6 只作用于令牌注册方自己的订阅(holder = 模板属主);
            # 订阅者按自身 JWT 身份与凭证池运行(D19),不受注册令牌
            # 影响。
            from ..core.timeutil import ensure_aware as _ea
            from ..models.access_token import AccessToken
            from . import access_token as at_svc
            _token: AccessToken | None = (
                await db.get(AccessToken, tpl.token_id)
                if tpl.token_id is not None else None)
            # 平台模式复核 #5(场景范围闸)随平台身份退役删除;
            # #1–#4/#6 只作用于令牌注册方自己的订阅(holder = 模板属主)。
            if _token is not None and sub.holder_id == tpl.owner_id:
                # #1 令牌已吊销
                if _token.revoked_at is not None:
                    return await _finish(
                        db, sub, tpl, "auth",
                        f"令牌「{_token.name}」已吊销,任务暂停;请在集成详情"
                        "「解绑令牌」后由账号接管(如只是轮换请用重新生成)",
                        pause_reason=at_svc.PAUSE_TOKEN_REVOKED, lease=lease)
                # #2 令牌已失效(改密/停用/admin);属主未启用为派生拒绝
                if _token.invalidated_at is not None:
                    return await _finish(
                        db, sub, tpl, "auth",
                        f"令牌「{_token.name}」已失效"
                        f"({_token.invalidated_reason or 'unknown'}),任务暂停;"
                        "在个人设置重新生成后自动恢复",
                        pause_reason=at_svc.PAUSE_TOKEN_INVALIDATED, lease=lease)
                if at_svc.is_project_token(_token):
                    # M2b Q2:项目令牌 —— 负责人派生判定(空 / 停用 / 已非
                    # 项目管理员 → 暂停;换绑生效后复活钩子拉起)
                    _hp = await at_svc.holder_problem(db, _token)
                    if _hp is not None:
                        return await _finish(
                            db, sub, tpl, "auth",
                            f"项目令牌「{_token.name}」{_hp},任务暂停;"
                            "项目管理员换绑负责人后自动恢复",
                            pause_reason=at_svc.PAUSE_TOKEN_HOLDER_INVALID,
                            lease=lease)
                else:
                    _tok_owner = await db.get(User, _token.principal_id)
                    if _tok_owner is None or not _tok_owner.is_active:
                        return await _finish(
                            db, sub, tpl, "auth",
                            f"令牌「{_token.name}」属主已停用,任务暂停;"
                            "重新生成后自动恢复",
                            pause_reason=at_svc.PAUSE_TOKEN_INVALIDATED,
                            lease=lease)
                # #3 令牌已到期
                if _ea(_token.expires_at) <= _now():
                    return await _finish(
                        db, sub, tpl, "auth",
                        f"令牌「{_token.name}」已到期,任务暂停;续期或"
                        "重新生成后自动恢复",
                        pause_reason=at_svc.PAUSE_TOKEN_EXPIRED, lease=lease)
                # (#4「个人令牌属主角色低于 admin 即暂停」的产生逻辑已随
                # authz W5 删除 —— 所有注册用户可使用个人令牌;存量该
                # 原因的暂停实例由 0036 迁移恢复,常量保留供历史展示)
                # #6 超出令牌范围(缺项按 §3.3 分类:未授权 / 已删除)
                from ..services.scenario_store import definition_from_payload as _dfp
                _bindings = dict(scheme_payload.get("serviceBindings") or {})
                _used = await at_svc.used_sets_for_definition(
                    db, _dfp(scen.payload), _bindings,
                    project_id=scen.project_id)
                if (sub.credential_source == "project"
                        and not at_svc.is_project_token(_token)):
                    # S8:个人令牌范围只覆盖个人池 —— 项目凭证源实例跳过
                    # 凭证项(项目令牌的范围就是项目池,M2b Q2 照常核对)
                    _used.auths = []
                _missing = await at_svc.check_scope(
                    db, _token, _token.principal_id, _used)
                if _missing:
                    return await _finish(
                        db, sub, tpl, "auth",
                        "超出令牌授权范围:" + at_svc.missing_hint(_missing),
                        pause_reason=at_svc.PAUSE_RESOURCE_NOT_ALLOWED,
                        lease=lease)

            # W0a③:订阅知情同意闸 —— 执行前比对内容指纹,不一致 →
            # paused/template_changed 并通知持有人重新确认。0071 起订阅
            # 行 holder 非空,闸恒生效。
            # **AC-50(v2.10 §22 验收矩阵):闸覆盖私有所有者自订阅与普通
            # 项目其他成员订阅** —— 确认过的对象(内容七要素 + 方案身份
            # + 七项确认输入)变了,owner 也不例外(此前 owner 豁免是
            # v1.4 §2 旧口径,与「旧订阅因 UID 变化保持暂停」冲突,已
            # 收口)。指纹的别名地址/凭证默认命中走主会话(指纹投影自取):
            # 查询失败按失败口径收口(本轮不执行 run=channel —— 不以
            # 空集算指纹、不跳过比对)。执行注入面(地址③层/carry)由
            # 下方 prepare_exec 独立构建(失败降级语义)—— 指纹与执行
            # 是两个关注点,失败策略不同(评审 §3.1A 定案;此前地址集与
            # 物化共用一份,归一后物化改吃 prep.alias_base_urls)。
            # P2.3:非 owner 订阅只在 public 模板上执行。W0a⑤ 的联动暂停
            # 只覆盖转私有那一刻 idle 的行 —— 运行中订阅跑完回 idle 会被
            # _claim_due 再认领、missing_credential/auth_failed 暂停的订阅
            # 会被凭证复活钩子拉回调度;两条漏网路径都在这道闸兜死
            # (联动暂停降级为「提前通知」)。

            # S8:普通项目模板对仍是项目成员的持有人放行(「成员也可以
            # 订阅」);非成员(被移出项目)按转私有同口径暂停。
            # 成员复核不豁免 owner ——
            # 普通项目模板的属主被移出项目后,自有订阅同样暂停(成员
            # 门按持有者判,属主身份不替代成员关系)。
            # UPC M2:私有空间模板(真实容器)与旧私有模板同语义 ——
            # 无成员闸;公共模板走下方公共分支。成员闸只对**普通项目**
            # 模板生效。
            from ..models.project import Project as _Proj

            _tpl_proj_row = (await db.get(_Proj, tpl.project_id)
                             if tpl.project_id is not None else None)
            _tpl_kind = _tpl_proj_row.kind if _tpl_proj_row else None
            _member_ok = False
            if _tpl_kind == "private":
                # UPC M2:私有空间模板 —— 仅空间所有者可执行;
                # 转私有前的订阅者(漏网路径)按 made_private 收口
                _member_ok = sub.holder_id == tpl.owner_id
            elif _tpl_kind == "public":
                # AC-50(复核 P1 终裁):公共模板对属主和非属主都
                # 禁止直接调度 —— 持有人一律暂停,零派发
                _member_ok = False
            else:  # normal:成员闸(属主身份不替代成员关系)
                from ..services.zone import can_use_project_credentials
                _member_ok = await can_use_project_credentials(
                    db, sub.holder_id, tpl.project_id)
            if not _member_ok:
                if _tpl_kind == "public":
                    return await _pause_consent_changed(
                        db, sub, tpl,
                        paused_reason="public_template",
                        message="公共模板不能直接调度(AC-50):请先复制"
                                "到你的普通项目并确认订阅", lease=lease)
                return await _pause_consent_changed(
                    db, sub, tpl,
                    paused_reason="made_private",
                    message="模板已转为私有,或持有人已不在模板所属项目"
                            "成员中 —— 执行已暂停;满足条件后请重新确认"
                            "订阅", lease=lease)
            # §11.5(复核 P1 终裁):派发前**独立核对**模板与目标同区 —
            # 存量跨区分叉行即使持有人两边均有权、内容/指纹全未变,也
            # 不得派发(同区是不变量,不因成员资格或指纹匹配而豁免)。
            if tpl.project_id != scen.project_id:
                return await _pause_consent_changed(
                    db, sub, tpl,
                    paused_reason="made_private",
                    message="模板与执行目标不在同一项目(§11.5 同区不变"
                            "量)—— 执行已暂停;请将模板迁入目标项目或"
                            "重建模板后重新确认订阅", lease=lease)
            # §11.5(复核 P1):派发以订阅主体重验**实际目标**执行权 ——
            # 成员门按模板项目判,拦不住模板与目标分叉的存量行/场景迁
            # 项目后「已不在场景项目」的持有人(指纹不含目标项目成员
            # 关系,场景与模板都不改版时指纹不变)。同区新行此闸与成员
            # 门同真,纯增量复核。
            from ..routers._ownership import can_run_scenario as _crs

            _holder = await db.get(User, sub.holder_id)
            if _holder is None or not await _crs(
                    db, _holder, scenario_id=scen.scenario_id,
                    owner_id=scen.owner_id,
                    project_id=scen.project_id):
                return await _pause_consent_changed(
                    db, sub, tpl,
                    paused_reason="made_private",
                    message="持有人已无目标场景执行权(模板已转为私有,"
                            "或已不在目标项目成员中)—— 执行已暂停;"
                            "满足条件后请重新确认订阅", lease=lease)
            # 0072(计划切片 2):订阅执行配置绑定解析 —— 显式绑定按行,
            # 未绑定按模板项目默认;与确认面同一实现(bindable_config),
            # 归属/use 面校验 fail-closed,不降级为「无配置」:解析失败
            # 暂停 precheck_config(修好绑定或重确认后 resume,恢复前
            # 重验)。
            from ..services.exec_config import ExecConfigNotFound, bindable_config
            try:
                _cfg_row, _cfg_block = await bindable_config(
                    db, sub.holder_id, tpl.project_id, sub.exec_config_id)
            except ExecConfigNotFound as e:
                return await _finish(
                    db, sub, tpl, "auth",
                    f"执行配置不可用: {e} —— 订阅已暂停;请修复绑定"
                    "或重新确认后恢复",
                    pause_reason="precheck_config", lease=lease)
            # S2.1:模板环境(指纹与执行同一份,不吃持有人偏好)
            try:
                tpl_env = await _template_env(db, scen, scheme_payload)
            except Exception as e:
                logger.warning("integration: 模板环境查询失败,按无环境解析:{}", e)
                tpl_env = None
            # W0a③ 同意闸(恒生效,见上):按订阅行自己的七项确认值
            # 重算 —— 模板建议变化不覆盖确认值、不触发重确认;方案按
            # 固化 UID 已在上文解析。目标身份按 scen.project_id 解析
            # (同 db.get 缓存命中,目标迁移态与 tpl.project_id 分叉时也
            # 取真实目标)。
            try:
                alias_urls = await _alias_urls_of(
                    db, scen.payload, tpl_env)
            except Exception as e:  # noqa: BLE001
                return await _finish(
                    db, sub, tpl, "channel",
                    f"服务地址解析失败,本轮未执行: {e}", lease=lease)
            from .service_aliases import credential_alias_hits
            hits = await credential_alias_hits(
                db, definition_from_payload(scen.payload).get("steps") or [],
                bindings)
            fp = consent_fingerprint_of(
                scen.payload, scheme_payload, row_dict,
                sub.trigger_cron, alias_urls, alias_creds=hits,
                slot_bindings=await _slot_bindings_of(
                    db, tpl, scen, scheme_payload, row_dict),
                scheme_identity=await _scheme_identity_of(db, scheme),
                target_identity=await _target_identity_of(db, tpl, scen),
                confirmation=confirmation_of_subscription(sub),
                exec_config=_cfg_block)
            if (sub.consent_fingerprint or "") != fp:
                return await _pause_consent_changed(
                    db, sub, tpl,
                    paused_reason="template_changed",
                    message="模板内容已变更(场景/方案/数据集/服务地址"
                            "/执行配置),请重新确认订阅后恢复执行",
                    lease=lease)
            # 0072:绑定的配置对执行生效(§11.2 单选对全部字段生效)——
            # 换池取用(slot_overrides)、carry 覆盖/删除、圈定即承诺。
            # 环境标签层保持模板口径(§2.1「同模板同指纹」,配置换用
            # 只影响凭证池与 carry,确认/派发两面对称)。
            from ..services.exec_config import choice_of_row as _cfg_choice_of
            _cfg_choice = (_cfg_choice_of(_cfg_row, explicit=True)
                           if _cfg_row is not None else None)
            _cfg_slot: dict[str, str] = {}
            if (_cfg_choice is not None and _cfg_choice.explicit
                    and _cfg_choice.bindings):
                from .service_aliases import slot_lookup_overrides as _slo
                try:
                    _cfg_slot = dict(await _slo(
                        db,
                        definition_from_payload(scen.payload).get("steps")
                        or [], bindings, _cfg_choice.bindings))
                except Exception as e:
                    logger.warning(
                        "integration: 配置换用解析失败,按无换用执行:{}", e)
                    _cfg_slot = {}
            if _cfg_choice is not None and _cfg_choice.circled:
                # 决策 1 圈定即承诺(与单场景派发同一道门):换用后取用集
                # ⊄ 圈定集 → precheck_config 暂停(修圈定或重绑后 resume)
                from .service_aliases import exec_auth_aliases_of_definition
                _used = {_cfg_slot.get(a, a) for a in
                         await exec_auth_aliases_of_definition(
                             db, definition_from_payload(scen.payload),
                             bindings)}
                _off = sorted(_used - set(_cfg_choice.circled))
                if _off:
                    return await _finish(
                        db, sub, tpl, "auth",
                        f"绑定配置的圈定未覆盖取用身份: {','.join(_off)}"
                        " —— 订阅已暂停;请修圈定或重绑后恢复",
                        pause_reason="precheck_config", lease=lease)

            holder = sub.holder_id
            # M3 §8.5 预检硬门 —— webhook 定时路径(与 UI/JWT、access
            # token 经派发漏斗同一条判定,共用 run_precheck 的分类实现)。
            # 命中 → 订阅暂停:凭证域码(identity/account/login/ambiguous)
            # 沿用 missing_credential(凭证补齐后复活钩子自动恢复);标签/
            # 地址域码(env_unspecified/env_mixed/address_missing)新增
            # precheck_config(修好配置后人工 resume,integration._RESUMABLE
            # 已放行)。tpl_env 传入门内复用;上方宽吞异常吞掉的混拼会在此
            # 重解析现形(不再静默降级无标签)。
            from ..routers.run_precheck import (
                _GATE_CREDENTIAL_CODES,
                PrecheckGateError,
                precheck_hard_gate,
            )
            try:
                await precheck_hard_gate(
                    db, project_id=scen.project_id,
                    definition=definition_from_payload(scen.payload),
                    user_id=holder or -1, bindings=bindings,
                    cred_project_id=await instance_cred_project_id(
                        db, sub, tpl),
                    env=tpl_env)
            except PrecheckGateError as e:
                _reason = ("missing_credential"
                           if e.code in _GATE_CREDENTIAL_CODES
                           else "precheck_config")
                return await _finish(
                    db, sub, tpl, "auth",
                    f"预检未过({e.code}): {e.message}",
                    pause_reason=_reason, lease=lease)
            # N1 归一(评审 §3.1A):装载准备统一走 run_prepare.prepare_exec
            # —— 凭证清单(exec_auth_aliases:模板扫描 ∪ 绑定 ∪ 别名默认,
            # 此前 _auth_aliases_of 仅导清单,解析/严格检查是手写的同逻辑
            # 拷贝)/strict 解析(清单别名在 holder 名下解不到 → 暂停实例,
            # 一步不执行)/别名地址(查表失败降级空表)/carry(与 dispatch
            # 同入口同快照语义,故障降级 None)/内置 users 基座,与单场景
            # 链同一实现;resolve_mode="none" 的定案理由见 run_prepare 模块
            # docstring(集成声明域恒为完整钉修订,无 resolve+merge 必要)。
            _ui_fs = ((scen.payload or {}).get("ui") or {}).get("fieldStates") or {}
            # 0072:选定配置的 carry 覆盖/删除(§11.4:被删键不回填;
            # 与单场景链同一裁决函数,预览/执行/调度同源)
            from ..services.exec_config import carry_overrides_for, carry_removals_for
            try:
                prep = await prepare_exec(
                    db_module.SessionLocal, scen.payload,
                    owner_id=holder or -1, bindings=bindings,
                    ui_field_states=_ui_fs,
                    auth_policy="strict", resolve_mode="none",
                    # authz W6 主规则:订阅执行(holder ≠ 场景属主)不带
                    # 作者内置凭证
                    scenario_owner_id=scen.owner_id,
                    environment=tpl_env,
                    # S4:carry 作用域(模板场景项目;私有区 → 持有人个人层)
                    project_id=scen.project_id,
                    # 0072:绑定配置的换池取用与 carry 层(分层②)
                    slot_overrides=_cfg_slot or None,
                    exec_carry_overrides=carry_overrides_for(_cfg_choice),
                    exec_carry_removals=(
                        {k: list(v) for k, v in
                         (carry_removals_for(_cfg_choice) or {}).items()}
                        if _cfg_choice is not None else None),
                    # S8:订阅凭证来源 = 项目 → 模板所属项目的项目凭证池
                    cred_project_id=await instance_cred_project_id(
                        db, sub, tpl))
            except MissingAuthAliases as e:
                # Y3/方案 §8:缺凭证 → paused/missing_credential(卡片提示
                # 去配置;凭证补齐后复活钩子恢复),不是普通失败;last_error
                # 只列缺失别名
                return await _finish(
                    db, sub, tpl, "auth",
                    f"缺少凭证: {','.join(e.missing)}",
                    pause_reason="missing_credential", lease=lease)
            except AuthResolveError as e:
                return await _finish(
                    db, sub, tpl, "auth", f"凭证解析失败: {e}",
                    pause_reason="missing_credential", lease=lease)
            # M2b Q3:首行账号列覆盖(与单场景派发同口径:池内同名绑定,
            # 缺失 / 环境不符 → 暂停 missing_credential,补齐后复活)
            from .run_prepare import (
                apply_row_bindings,
                lookup_row_bindings,
                resolve_row_bindings,
                row_binding_refs,
                strip_row_binding_columns,
            )
            _refs = row_binding_refs(row_dict)
            if _refs:
                _cred_pid = await instance_cred_project_id(db, sub, tpl)
                # §8.3:取用不校验标签 —— 无环境位
                _hit, _miss, _amb = await lookup_row_bindings(
                    db, holder, set(_refs.items()),
                    cred_project_id=_cred_pid)
                if _miss or _amb:
                    return await _finish(
                        db, sub, tpl, "auth",
                        "数据集账号列缺少/歧义绑定: " + ",".join(
                            f"{sl}={al}" for sl, al in (_miss + _amb)),
                        pause_reason="missing_credential", lease=lease)
                try:
                    _over = await resolve_row_bindings(
                        db_module.SessionLocal, holder, set(_refs.items()),
                        cred_project_id=_cred_pid)
                except AuthResolveError as e:
                    return await _finish(
                        db, sub, tpl, "auth", f"凭证解析失败: {e}",
                        pause_reason="missing_credential", lease=lease)
                prep.resolved_auths = apply_row_bindings(
                    prep.resolved_auths, row_dict, _over)
            row_dict = strip_row_binding_columns(row_dict)
        except Exception as e:  # noqa: BLE001 — 基础设施兜底
            # 异常可能来自主会话上的 SQL —— PG 已把该事务标记中止,
            # 同一会话再写必然二次失败(实测:手动触发 500、订阅照旧
            # 卡 running 等租约回收,兜底形同虚设)。先 rollback 再开
            # 新会话重载 sub/tpl 收口 —— 回滚后原对象属性过期,异步
            # 会话上再读会炸,不能沿用(与下方收口段同款两段式)。
            await db.rollback()
            async with db_module.SessionLocal() as db2:
                sub2 = await db2.get(IntegrationSubscription, subscription_id)
                if sub2 is None:
                    raise IntegrationRunError("subscription_gone", "订阅已删除")
                tpl2 = await db2.get(IntegrationTask, sub2.template_id)
                if tpl2 is None:
                    raise IntegrationRunError("template_gone", "模板已删除")
                return await _finish(
                    db2, sub2, tpl2, "channel",
                    f"执行准备失败,本轮未执行: {e}", lease=lease)

        scen_payload = scen.payload
        inst_state_vars = dict(sub.state_vars or {})
        if row_dict and sub.holder_id != scen.owner_id:
            # authz W6:订阅执行(持有人 ≠ 场景属主)数据集敏感列剥 ——
            # 原件不动;指纹(上方同意闸)仍按原行算,模板全订阅者同一
            # 指纹,不因持有人不同而漂移
            from .scenario_store import strip_sensitive_columns
            row_dict = strip_sensitive_columns([row_dict])[0]

    # 转换 + 物化 + 执行(DB 会话外跑,避免长事务)
    try:
        # Y4/方案 §5:跨次状态注入 —— state_vars(上次执行按
        # state_mapping 回写的游标)先注入,数据集行覆盖(与
        # 行值 > 场景 vars 同链:显式选择最强)。纯调用点合并,
        # compose_scenario 公共签名不动。
        composed = compose_scenario(
            scen_payload, {**(inst_state_vars or {}), **row_dict})
        converted = (await plate_client.convert(composed)).get("converted") or {}
        # carry 在 prepare_exec 内构建(与 run_dispatcher 同一入口、同一
        # 快照语义 —— 归一方案 D-M:carry 覆盖第三方端点,集成场景与
        # 测试执行同口径注入。此前传 None 跳过整层,依赖 carry 的场景
        # (如带 carry 面的导入用例)业务必败、误报「契约不符」)。carry
        # 是增强不是前置条件:构建故障在 prepare_exec 内降级为 None,
        # 不阻塞执行。
        case = materialize_run_copy(
            converted,
            resolved_auths=prep.resolved_auths,
            carry_context=prep.carry_ctx,
            alias_base_urls=prep.alias_base_urls,

        )
        with tempfile.TemporaryDirectory(prefix="integration-case-") as td:
            case_path = Path(td) / "case.json"
            case_path.write_text(
                json.dumps(case, ensure_ascii=False, default=str),
                encoding="utf-8")
            result = await channels.run_case(case_path)
        # I2:直接消费 LaunchResult 真实字段 —— 旧代码读 run_result 投影
        # 的 .get("status")/.get("details"),而该投影按设计 counts-only,
        # 真实链路失败跑不出 failed/auth/outputs(测试桩伪造的形状掩盖
        # 了这一点);分类函数据此判定 run/check(§2.2)
        launch_status = str(getattr(result, "launch_status", "ok") or "ok")
        exit_code = getattr(result, "exit_code", None)
        details = list(getattr(result, "details", None) or [])
        chan_error = str(getattr(result, "error", "") or "")
        # G2/Y2:outputs = 各单元 outputs 合并(场景作用域变量,执行器侧
        # 已脱敏);分类(§2.2)用同一个 details
        outputs: dict = {}
        for d in details:
            if isinstance(d, dict) and isinstance(d.get("outputs"), dict):
                outputs.update(d["outputs"])
        run_status, check_status, check_message = classify_outcome(
            launch_status=launch_status, exit_code=exit_code,
            details=details, has_assertions=_has_assertions(case))
        if launch_status == "timeout":
            error = f"执行超时: {chan_error}"
        elif launch_status != "ok":
            error = f"通道故障({launch_status}): {chan_error}"
        elif run_status == "channel":
            error = f"case 校验拒绝(exit {exit_code}): {chan_error}"
        else:
            error = next(
                (str(s["error"]) for s in _steps_of(details) if s.get("error")),
                "") or (chan_error if run_status != "ok" else "")
    except Exception as e:  # noqa: BLE001 — plate/通道任何故障 = 失败收口
        # 平台内部异常(含 plate convert)→ channel(§2.2 规则 1)
        run_status, check_status, check_message = "channel", "unknown", ""
        error, outputs = str(e)[:500], {}

    async with db_module.SessionLocal() as db:
        sub = await db.get(IntegrationSubscription, subscription_id)
        if sub is None:
            raise IntegrationRunError("subscription_gone", "订阅已删除")
        tpl = await db.get(IntegrationTask, sub.template_id)
        if tpl is None:
            raise IntegrationRunError("template_gone", "模板已删除")
        return await _finish(
            db, sub, tpl, run_status, error,
            check_status=check_status, check_message=check_message,
            outputs=outputs,
            duration_ms=int((_now() - started).total_seconds() * 1000),
            lease=lease)


async def _finish(
    db, sub: IntegrationSubscription, tpl: IntegrationTask, run_status: str,
    error: str, *, check_status: str = "unknown", check_message: str = "",
    outputs: dict | None = None, duration_ms: int = 0,
    pause_reason: str | None = None, lease=None,
) -> dict:
    """结果回写(集成线 v2 §2.3 重写):run/check 分立落库。

    - **暂停只看 run**:`run=auth` 立即暂停(auth_failed,不按周期重试,
      防错凭证反复登录锁号,方案 §8);missing_credential 原样;
    - **fail_streak / 运维通知**只在 `run ≠ ok` 时累加(D2:check=fail
      不累加、不通知、不暂停);W4:累计达 ``FAIL_STREAK_AUTO_PAUSE``
      次自动退回 ``paused/fail_streak``,「启动」恢复并清零;
    - **check**:run ≠ ok(unknown)保留上次结论与文案(卡片标「结论
      可能过期」);run = ok 写新结论,`check_changed_at` 记翻转时刻;
    - **结论变化通知 = 边沿合并**(D9):仅 pass↔fail 翻转发送,
      none↔有结论不发;`check_notified_status ∈ {'', unknown}` 静默
      回写(不落 `check_notified_at` = 间隔按已满足,首拍真翻转不被
      节流挡);被节流的翻转下次执行自动补发;
    - **outputs**:run ≠ ok 不覆盖(卡片继续显示上次数据);run = ok
      无论 check 都写入(fail 的输出本身就是证据)。on_change 落盘
      基准 = 结论翻转**或** outputs 序列化变化(D8);
    - 通知对象:auth 面按身份模式定向(个人=持有人,平台=全体
      admin/member);结论通知按 D3(个人=持有人,平台=模板 owner)。

    P0-3.1(webhook 设计 v3):入口先做租约判定(:func:`_lease_alive`,
    行锁单事务)—— 迟到的结果(本轮已被租约回收/新一轮认领)丢弃:
    零字段改动、不通知、不回调(上线后即无重复 integration.run_
    finished);``lease=None`` 旧路径跳过判定。
    """
    _sub_id = sub.id            # 回滚后属性过期,先取标量
    if not await _lease_alive(db, sub, lease):
        await db.rollback()
        return _late_result(_sub_id, lease)
    from ..core.timeutil import ensure_aware

    now = _now()
    prev_check = sub.check_status or ""
    prev_run = sub.run_status or ""
    prev_outputs_json = _json_of(sub.last_outputs)
    prev_last_run = sub.last_run_at

    if run_status == "auth" and pause_reason is None:
        pause_reason = "auth_failed"
    if pause_reason:
        sub.state = "paused"
        sub.paused_reason = pause_reason
    else:
        sub.state = "idle"
    sub.running_since = None
    sub.last_run_at = now
    sub.run_status = run_status
    sub.last_error = (error or "")[:500]

    # check:run=ok 写新结论;run≠ok 保留上次(§2.3)
    if run_status == "ok":
        if check_status != (sub.check_status or ""):
            sub.check_changed_at = now
        sub.check_status = check_status
        sub.check_message = (check_message or "")[:500]

    # outputs + on_change 基准(§2.3)—— result_policy 是订阅确认值
    # (0071:模板建议不覆盖确认值)
    new_outputs = dict(outputs or {})
    _scrub(new_outputs)
    if run_status == "ok":
        changed_out = _json_of(new_outputs) != prev_outputs_json
        if (sub.result_policy != "on_change"
                or check_status != prev_check or changed_out
                or not sub.last_outputs):
            sub.last_outputs = new_outputs

    # fail_streak 只看 run(check=fail 不累加,§2.3)
    sub.fail_streak = 0 if run_status == "ok" else (sub.fail_streak or 0) + 1
    # W4:连续失败自动暂停 —— 无专属暂停原因(auth/缺凭证)的运行失败
    # 累计到阈值即退回 paused/fail_streak,覆盖上面默认的回 idle。
    auto_paused = False
    if (run_status != "ok" and pause_reason is None
            and sub.fail_streak >= FAIL_STREAK_AUTO_PAUSE):
        sub.state = "paused"
        sub.paused_reason = "fail_streak"
        auto_paused = True

    # Y4/方案 §5:跨次状态回写 —— state_mapping {输出键 → 状态键},
    # 命中的输出复制进 state_vars(下次执行注入为变量,增量游标)。
    # 仅 run=ok 推进(失败跑的一半数据不前移游标);复制源 = **已脱敏
    # 拷贝** new_outputs(原读未脱敏原件会让密文经
    # state_vars 落库 —— 旧注释「已过脱敏」与实现相反的教训);
    # mapping 为空 = 不回写。state_mapping 是订阅确认值(0071)。
    if (run_status == "ok" and isinstance(sub.state_mapping, dict)
            and sub.state_mapping and new_outputs):
        merged = dict(sub.state_vars or {})
        for src, dst in sub.state_mapping.items():
            if isinstance(dst, str) and dst and src in new_outputs:
                merged[dst] = new_outputs[src]
        sub.state_vars = merged
    try:
        sub.next_run_at = next_fire(sub.trigger_cron, now)
    except Exception as e:
        logger.warning("integration: 订阅 {} 下次调度 cron 解析失败,顺延 1 小时:{}",
                       sub.id, e)
        sub.next_run_at = now + timedelta(hours=1)

    # ── 结论通知边沿合并(D9)── 状态机在 commit 前算好,发送在 commit 后
    notify_check: str | None = None
    if run_status == "ok" and sub.check_status in ("pass", "fail"):
        prev_notified = sub.check_notified_status or ""
        if prev_notified in ("pass", "fail"):
            period = _period_seconds(sub.trigger_cron, prev_last_run)
            last_notified = ensure_aware(sub.check_notified_at)
            due = last_notified is None or (
                (now - last_notified).total_seconds() >= period)
            if sub.check_status != prev_notified and due:
                notify_check = sub.check_status
                sub.check_notified_status = sub.check_status
                sub.check_notified_at = now
        else:
            # 初始化静默:只回写状态,不落通知时间(= 间隔已满足)。
            # 已知取舍:迁移后首跑直接 fail 这次不发 —— 此类订阅
            # 改造前一直在走 fail_streak 运维通知,不存在「没人知道」。
            sub.check_notified_status = sub.check_status

    # P2-2(webhook 设计 v3 §5.1):outbox 同事务写行 —— 注册方自己的
    # 订阅才回调(D12 判定在 enqueue_integration_event 内);暂停分支
    # (含 fail_streak 自动暂停)发 integration.paused(D9),否则
    # integration.run_finished。写行异常自然传播 → 两者都不落库。
    from ..core.timeutil import iso_utc_z
    from .webhook_outbox import enqueue_integration_event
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
    await db.commit()
    from .webhook_outbox import wake
    wake()

    # 时间线(边沿事件,与通知同一状态机):暂停事件优先(它已含
    # run 翻转的语义,ok→auth 双记是噪音);run 翻转只在未暂停时记;
    # check 翻转取真边沿(不套 D9 节流 —— 时间线是历史面,节流属于
    # 通知面的事)。
    if pause_reason or auto_paused:
        _paused_detail = {"reason": pause_reason or "fail_streak"}
        if auto_paused:
            _paused_detail["streak"] = sub.fail_streak
        await _record_activity(db, sub, tpl, "integration.paused",
                               _paused_detail)
    elif prev_run and (prev_run == "ok") != (run_status == "ok"):
        await _record_activity(db, sub, tpl, "integration.run_flipped",
                               {"from": prev_run, "to": run_status})
    if (run_status == "ok" and prev_check in ("pass", "fail")
            and sub.check_status in ("pass", "fail")
            and sub.check_status != prev_check):
        await _record_activity(db, sub, tpl, "integration.check_flipped",
                               {"from": prev_check, "to": sub.check_status})

    # 通知(方案 §8):auth 面立即;普通运行失败 → 连续
    # FAIL_STREAK_NOTIFY 次才通知;结论翻转通知(D9/D3)。收件人一律
    # = 持有人(authz C1 后每个订阅都有持有人;任务名与错误信息属私有
    # 区,不再群发 Admin+)。
    auth_notify = (run_status == "auth")
    streak_notify = (run_status not in ("ok", "auth") and not auto_paused
                     and sub.fail_streak >= FAIL_STREAK_NOTIFY
                     and sub.fail_streak % FAIL_STREAK_NOTIFY == 0)
    if (auth_notify or streak_notify or auto_paused
            or notify_check is not None) and sub.holder_id:
        try:
            from .notifications import create_notification
            async with db_module.SessionLocal() as ndb:
                uids = [sub.holder_id]
                if auth_notify and pause_reason in (
                        "token_revoked", "token_invalidated",
                        "token_expired", "resource_not_allowed"):
                    # webhook v4 §3.3:令牌/范围类暂停与凭证无关,更新凭证
                    # 不会复活它们 —— 文案按 pause_reason 分立,各指向自己
                    # 的恢复路径。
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
                                "生成,任务自动恢复")
                    else:
                        body = ("超出令牌授权范围 —— 处置说明见任务详情;"
                                "范围恢复后可在集成详情「启动」")
                elif auth_notify:
                    title = f"集成任务「{tpl.name}」凭证失效,已暂停"
                    body = "认证失败(auth)——请在我的凭证中更新凭证后自动恢复"
                elif auto_paused:
                    title = (f"集成任务「{tpl.name}」连续失败 "
                             f"{sub.fail_streak} 次,已自动暂停")
                    body = ((sub.last_error or "")[:160]
                            + ";可在集成详情或功能卡「启动」恢复,"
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
                    body = (sub.last_error or "")[:200]
                for uid in uids:
                    await create_notification(
                        ndb, user_id=uid, type_="integration",
                        title=title, body=body, link="/integrations")
        except Exception:
            logger.warning("integration: notify failed")
    return {"status": "passed" if run_status == "ok" else "failed",
            "durationMs": duration_ms, "error": error}


# ── 调度(评审 E5:短持 advisory lock)────────────────────────────

_SCHED_LOCK_KEY = 0x696E7473   # 'ints' — 集成调度固定锁号
# UPC 3B:进程内 _inflight 计数连同 _claim_due/_spawn 的读写一并删除
# —— 每条订阅至多一个非终态 Execution 已由认领事务保证,总并发由
# Integration worker 池的大小(= 通道数)约束;保留它会因为不再
# _spawn 而只增不减。


async def _claim_due(db, limit: int = 10) -> list[tuple[int, int]]:
    """认领到期订阅(UPC 3B:一个事务内锁订阅、检查名下非终态
    Execution、idle→running CAS、INSERT queued Execution 与 queued 任务
    kind=integration)。返回 (订阅 id, execution_id);worker 经队列认领
    任务,不直接调用 run_instance。

    0071:调度认领要求**指纹非空**(未确认的订阅行不派发;确认面是
    唯一写指纹的入口)。模板已删/移除的行停订阅(旧行为保留)。
    """
    from . import integration_dispatch as _idp
    now = _now()
    rows = (await db.execute(
        select(IntegrationSubscription.id, IntegrationSubscription.template_id)
        .where(
            IntegrationSubscription.state == "idle",
            IntegrationSubscription.enabled == True,
            IntegrationSubscription.consent_fingerprint != "",
            IntegrationSubscription.next_run_at.is_not(None),
            IntegrationSubscription.next_run_at <= now,
        ).limit(limit))).all()
    disabled = 0
    for sub_id, tpl_id in rows:
        tpl = await db.get(IntegrationTask, tpl_id)
        if tpl is None or tpl.removed_at is not None:
            await db.execute(
                update(IntegrationSubscription)
                .where(IntegrationSubscription.id == sub_id)
                .values(enabled=False))
            disabled += 1
    if disabled:
        await db.commit()
    return await _idp.claim_scheduled(db, limit=limit)


async def scheduler_tick() -> dict:
    """15s 一拍:通道空闲收口(实例名下有未消费 run 的不回收)→
    墙钟登记(accepted 超 RUN_LEASE_SECONDS 只登记协作取消,不直接写
    终态)→ (短持锁)认领到期实例入队。执行由 Integration worker 池
    (integration-worker-*)经 execution_queue 认领任务驱动,本循环
    不再 _spawn 直调;任务租约的孤儿回收交给周期 sweep_stale。
    """
    from . import integration_dispatch as _idp
    reaped = await channels.reap_idle()
    stuck = 0
    reconciled = 0
    async with db_module.SessionLocal() as db:
        stuck = await _idp.sweep_wall_clock(db)
        # 订阅状态对账(主项 10):写面误置 idle 而名下仍有非终态执行的,
        # 按执行侧纠正回 running 并记审计(执行照常续接)
        reconciled = await _idp.reconcile_subscription_states(db)
        await db.commit()
    claimed: list[tuple[int, int]] = []
    engine = db_module.engine
    if engine.dialect.name == "postgresql":
        async with engine.connect() as conn:
            got = (await conn.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": _SCHED_LOCK_KEY})
            ).scalar()
            if not got:
                return {"claimed": [], "reaped": reaped,
                        "stuck": stuck, "reconciled": reconciled}
            try:
                async with db_module.SessionLocal() as db:
                    claimed = await _claim_due(db)
            finally:
                await conn.execute(
                    text("SELECT pg_advisory_unlock(:k)"), {"k": _SCHED_LOCK_KEY})
                await conn.commit()
    else:
        async with db_module.SessionLocal() as db:
            claimed = await _claim_due(db)
    return {"claimed": claimed, "reaped": reaped,
            "stuck": stuck, "reconciled": reconciled}


async def rebind_token_templates(
    db: AsyncSession, token_id: int, new_holder: int,
) -> int:
    """项目令牌换绑生效(M2b Q2 §2.7):把该令牌注册的模板迁到新负责人,
    保持不变量「模板 owner = 令牌负责人;注册方订阅 holder = 模板
    owner、项目凭证源」。新负责人已有该模板的订阅 → 该订阅转为注册方
    订阅,原注册方订阅删除(``uq_integration_subscription`` 不冲突)。
    调用方 commit。返回迁移的模板数。"""
    tpls = (await db.execute(select(IntegrationTask).where(
        IntegrationTask.token_id == token_id))).scalars().all()
    for tpl in tpls:
        old_holder = tpl.owner_id
        if old_holder == new_holder:
            continue
        subs = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl.id))).scalars().all()
        reg = next((s for s in subs if s.holder_id == old_holder), None)
        mine = next((s for s in subs if s.holder_id == new_holder), None)
        if mine is not None:
            mine.credential_source = "project"
            if reg is not None:
                await db.delete(reg)
        elif reg is not None:
            reg.holder_id = new_holder
        tpl.owner_id = new_holder
        tpl.updated_by = new_holder
    await db.flush()
    return len(tpls)


async def revive_paused_instances(
    user_id: int | None = None, *, token_id: int | None = None,
    project_id: int | None = None,
) -> int:
    """恢复钩子(webhook v4 §3.3 自动恢复;凭证复活沿用方案 §8)。

    恢复范围(按入口分派):

    * 凭证更新(auth_sessions 路由):``paused_reason ∈
      {auth_failed, missing_credential}`` —— user_id 匹配 holder。
    * 令牌续期/重新生成(``token_id``):该令牌注册方订阅的
      ``token_expired`` / ``token_invalidated`` 暂停(§3.4 自动恢复)。
    * 项目凭证更新(S8 ``project_id``):凭证来源 = 项目、模板属该项目
      的订阅;个人凭证更新(``user_id``)不再拉起项目来源订阅。

    恢复 = state=idle + next_run_at=now(下拍调度即重试);paused_reason
    清空。manual 暂停的订阅不受影响。返回恢复条数(审计/日志用)。

    UPC 3B 订阅状态门:恢复类写面在名下有非终态 Execution 时**只置
    ``resume_requested``**(保留暂停原因、running_since 和空 due),
    信号在执行收口时消费;没有非终态 Execution 且符合恢复条件时才恢复
    idle 并重算 due。
    """
    from . import integration_dispatch as _idp
    now = _now()
    async with db_module.SessionLocal() as db:
        stmt = select(IntegrationSubscription).where(
            IntegrationSubscription.state == "paused",
        )
        if token_id is not None:
            stmt = stmt.where(
                IntegrationSubscription.template_id.in_(
                    select(IntegrationTask.id).where(
                        IntegrationTask.token_id == token_id)),
                IntegrationSubscription.paused_reason.in_(
                    ("token_expired", "token_invalidated",
                     # M2b Q2:项目令牌负责人失格(换绑生效后恢复)
                     "token_holder_invalid")))
        else:
            stmt = stmt.where(IntegrationSubscription.paused_reason.in_(
                ("auth_failed", "missing_credential")))
        rows = (await db.execute(stmt)).scalars().all()
        revived = 0
        signalled = 0
        revived_pairs: list[tuple[IntegrationSubscription, IntegrationTask]] = []
        for sub in rows:
            tpl = await db.get(IntegrationTask, sub.template_id)
            if tpl is None:
                continue
            if token_id is None and project_id is not None:
                if (sub.credential_source != "project"
                        or tpl.project_id != project_id):
                    continue      # 只恢复该项目凭证源的订阅
            elif (token_id is None and user_id is not None
                    and (sub.holder_id != user_id
                         or sub.credential_source == "project")):
                continue          # 他人更新凭证 ≠ 我的凭证恢复
            if await _idp.has_open_execution(db, sub.id):
                # 订阅状态门:名下有非终态 Execution 时只置信号,
                # 保留暂停原因与空 due;收口事务消费信号后才恢复
                sub.resume_requested = True
                signalled += 1
                continue
            sub.state = "idle"
            sub.paused_reason = ""   # 列 NOT NULL:空串 = 无暂停原因
            sub.next_run_at = now
            revived += 1
            revived_pairs.append((sub, tpl))
        if revived or signalled:
            await db.commit()
            # 时间线 + 通知:自动恢复此前完全静默(暂停侧发通知,恢复侧
            # 没有 —— 持有人不知道任务已经自己跑起来了)
            for sub, tpl in revived_pairs:
                via = ("token_revive" if token_id is not None
                       else "credential_revive")
                await _record_activity(db, sub, tpl, "integration.resumed",
                                       {"via": via})
            try:
                from .notifications import create_notification
                notified = [(s, t) for s, t in revived_pairs if s.holder_id]
                async with db_module.SessionLocal() as ndb:
                    for sub, tpl in notified:
                        await create_notification(
                            ndb, user_id=sub.holder_id, type_="integration",
                            title=f"集成任务「{tpl.name}」已自动恢复",
                            body=("访问令牌已续期或重新生成,此前因令牌"
                                  "暂停的任务已恢复调度"
                                  if token_id is not None else
                                  "凭证已更新,此前因凭证问题暂停的任务"
                                  "已恢复调度"),
                            link="/integrations")
            except Exception:
                logger.warning("integration: revive notify failed")
    return revived
