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
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import db as db_module
from ..models.composer_run_scheme import ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from .cron_expr import next_fire
from .run_materialize import referenced_services
from .run_semantics import PIN, ref_category
from .scenario_store import definition_from_payload, steps_from_payload

if TYPE_CHECKING:                     # 只为类型标注:运行期在函数内取
    from .integration_context import ConsentInputs


# 与 gimbal/protocols/result.py 同口径(评审 E1:state_vars 不收敏感键)
_REDACT_KEYS = ("authorization", "cookie", "x-auth-token", "token",
                "secret", "password")

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 无对外副作用的策略类型(P3 设计 §九):extract / assign / assertion /
# sleep;令牌范围外目标清单(access_token §7.1)据此识别白名单外条目。
_SAFE_STRATEGY_KINDS = frozenset({"extract", "assign", "assertion", "sleep"})

# 准入上限(P1 定值;上线检查项随真实数据复核)
GLOBAL_INFLIGHT_CAP = 2        # = 通道数
# 运行租约:超时回收(running_since 超过 → idle + run_status=timeout)
RUN_LEASE_SECONDS = 15 * 60
# 半常驻通道空闲收口
CHANNEL_IDLE_SECONDS = 5 * 60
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
    participants: dict | None = None,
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

    台账 §3.159 D3:**最终身份进指纹** —— ``participants`` 组块 = 被步骤
    引用的参与者标签 → 映射后的身份条目(缺口留在标签本身),换映射 =
    换身份 = 需重新确认。只在场景声明了参与者时带键(None 不写):不声明
    参与者的存量订阅,投影逐字节不变、不被迫重新确认。
    """
    return hashlib.sha256(_canonical_json(consent_projection(
        scen_payload, scheme_payload, row_dict, cron, alias_urls,
        alias_creds=alias_creds, slot_bindings=slot_bindings,
        scheme_identity=scheme_identity, target_identity=target_identity,
        confirmation=confirmation, exec_config=exec_config,
        participants=participants)).encode("utf-8")).hexdigest()


def consent_projection(
    scen_payload: dict, scheme_payload: dict, row_dict: dict,
    cron: str, alias_urls: dict, *, alias_creds: dict | None = None,
    slot_bindings: dict | None = None,
    scheme_identity: dict | None = None,
    target_identity: dict | None = None,
    confirmation: dict | None = None,
    exec_config: dict | None = None,
    participants: dict | None = None,
) -> dict:
    """:func:`consent_fingerprint_of` 的投影本体(顶层键 = 组块,页面稿 P14
    的「已确认版本 vs 当前有效条件」按组块比对;入参与指纹函数逐一相同)。"""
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
        # 参与者组块(台账 §3.159 D3):标签 → 最终身份;只在声明了参与者
        # 时带键 —— 不声明的存量订阅投影不变
        **({"participants": dict(participants)}
           if participants is not None else {}),
        "dataset_row": row_dict,
        "cron": cron,
        "base_urls": dict(alias_urls or {}),
        # 别名表凭证默认命中(member+ 可改全局层,与 base_url 同入指纹)
        "alias_creds": dict(alias_creds or {}),
        # S5(D4):默认命中集合的取用绑定 id(换绑不同账号 = 订阅
        # 者应知情;模板属主池口径,同模板同指纹不变量保持)
        "slot_bindings": dict(slot_bindings or {}),
    }
    return projection


#: 组块的人读名(页面稿 P14;比对回包按这个顺序给,前端不另抄一份)
CONSENT_BLOCK_LABELS: tuple[tuple[str, str], ...] = (
    ("scenario", "场景内容"), ("scheme", "方案内容"),
    ("scheme_identity", "方案身份"), ("target", "目标与模板版本"),
    ("confirmation", "确认输入"), ("exec_config", "执行配置"),
    ("participants", "参与者映射"), ("dataset_row", "数据集首行"),
    ("cron", "触发周期"), ("base_urls", "服务地址"),
    ("alias_creds", "默认凭证命中"), ("slot_bindings", "行级绑定"),
)

#: 只记摘要、不落值的组块(数据集首行是业务值;默认命中与行级绑定是取用
#: 绑定 id)—— 用户 2026-12-29 定(台账 §3.188)
CONSENT_DIGEST_ONLY: frozenset[str] = frozenset({
    "dataset_row", "alias_creds", "slot_bindings"})


def consent_blocks(projection: dict) -> dict[str, str]:
    """投影 → 每个组块一枚 sha256(canonical JSON;顶层键即组块名)。"""
    return {key: hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()
            for key, value in projection.items()}


def _jsonable(value):
    """小抄进 JSONB 列前的规整:方案 uid / 项目 uid 这类 ``Uuid`` 列读出来是
    ``uuid.UUID``,不是 JSON 原生值 —— 转成字符串(与 :func:`_canonical_json`
    的 ``default=str`` 同一口径,指纹侧不受影响),嵌套按层走。"""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if value is None or isinstance(value, (str, int, float)):
        return value
    return str(value)


def consent_summary(projection: dict, *, exec_cfg=None) -> dict:
    """投影 → 身份类组块的可读小抄(页面稿 P14;与分块摘要一起落在订阅行,
    详情页据此把「变了」说成「哪里变了」)。``CONSENT_DIGEST_ONLY`` 的三块
    不在这里。``exec_config`` 的可读部分(行 id / 名 / 修订)取自生效选择
    —— 指纹组块本身按设计不含它们。值一律经 :func:`_jsonable` 规整。"""
    out = {key: _jsonable(projection[key]) for key in (
        "scheme", "scheme_identity", "target", "confirmation", "cron",
        "base_urls") if key in projection}
    scen = projection.get("scenario") or {}
    out["scenario"] = _jsonable(
        {"steps": len(scen.get("steps") or []),
         "plate": dict(scen.get("plate") or {})})
    out["exec_config"] = (
        _jsonable({"id": getattr(exec_cfg, "config_id", None),
                   "name": getattr(exec_cfg, "name", None),
                   "revision": int(getattr(exec_cfg, "revision", 0) or 0)})
        if exec_cfg is not None else None)
    if "participants" in projection:
        out["participants"] = _jsonable(projection["participants"])
    return out


#: 比对结论(页面稿 P14):same 一致 / changed 变了 / unrecorded 旧订阅没有
#: 分块记录(0085 之前确认的,下次确认才落)/ unresolved 当前条件算不出来
CONSENT_COMPARE_SAME = "same"
CONSENT_COMPARE_CHANGED = "changed"
CONSENT_COMPARE_UNRECORDED = "unrecorded"
CONSENT_COMPARE_UNRESOLVED = "unresolved"


def consent_compare(record: dict | None, current: dict | None,
                    current_summary: dict | None = None) -> list[dict]:
    """「已确认版本 vs 当前有效条件」的逐块比对(纯函数)。

    ``record`` = 订阅行上的确认记录(:meth:`ConsentInputs.consent_record`;None = 未记录),
    ``current`` = 当前条件算出的投影(None = 算不出来),``current_summary`` =
    当前条件的身份小抄。按 :data:`CONSENT_BLOCK_LABELS` 的顺序给,认得的之外
    的键(以后新增的组块)排在后面、按原键名当标签。只记摘要的三块
    (:data:`CONSENT_DIGEST_ONLY`)两侧的可读值都是 None。"""

    def readable(side_summary: dict | None, key: str) -> dict | None:
        if key in CONSENT_DIGEST_ONLY or not side_summary:
            return None
        return side_summary.get(key)

    confirmed_blocks = dict((record or {}).get("blocks") or {})
    confirmed_summary = (record or {}).get("summary") or {}
    current_blocks = consent_blocks(current) if current is not None else {}
    if record is None:
        # 未记录:按全部组块给一遍「未记录」,界面才有行可画
        keys = [k for k, _ in CONSENT_BLOCK_LABELS]
    else:
        keys = [k for k, _ in CONSENT_BLOCK_LABELS
                if k in confirmed_blocks or k in current_blocks]
    keys += sorted((set(confirmed_blocks) | set(current_blocks))
                   - {k for k, _ in CONSENT_BLOCK_LABELS})
    labels = dict(CONSENT_BLOCK_LABELS)
    out: list[dict] = []
    for key in keys:
        if record is None:
            state = CONSENT_COMPARE_UNRECORDED
        elif current is None:
            state = CONSENT_COMPARE_UNRESOLVED
        elif key not in confirmed_blocks or key not in current_blocks:
            state = CONSENT_COMPARE_CHANGED
        else:
            state = (CONSENT_COMPARE_SAME if confirmed_blocks[key] == current_blocks[key]
                     else CONSENT_COMPARE_CHANGED)
        out.append({
            "key": key, "label": labels.get(key, key), "state": state,
            "confirmed": (None if record is None
                          else readable(confirmed_summary, key)),
            "current": readable(current_summary, key)})
    return out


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


async def _scheme_bindings_of(
    db, scheme: ComposerRunScheme | None,
) -> dict:
    """方案行的**生效绑定**:组合垫底 + 方案显式绑定覆盖(M3,v4 §3.2 ——
    合并终值只进返回值,不写回 ORM payload)。``scheme=None`` → ``{}``
    (raw / 无方案)。

    派发的形态装载(:func:`_exec_shape_of_scheme`)与令牌页 / 注册闸 /
    保存闸的令牌范围比对(2026-12-19,第十三份评审 P1-01;台账 §3.120)
    同一实现。后三个面只要绑定、不取数据集首行,所以与形态装载分开 ——
    免得为了一份绑定多查一次数据集。"""
    if scheme is None:
        return {}
    from .account_combo import scheme_bindings_with_combo
    return dict(await scheme_bindings_with_combo(db, scheme))


async def _exec_shape_of_scheme(
    db, scen: ComposerScenario, scheme: ComposerRunScheme | None,
) -> tuple[dict, dict, dict, str | None]:
    """按**已解析**的方案行装载执行形态:组合垫底(M3,v4 §3.2 ——
    合并终值写回视图,不写回 ORM payload)+ 数据集首行(S0① 场景
    归属收口)。``scheme=None`` → 空配方(raw / 无方案场景)。
    ``_load_exec_shape``(模板建议寻址)与确认形态装载共用,不另开
    漂移面。绑定取自 :func:`_scheme_bindings_of`(与令牌范围比对同源)。"""
    from .run_prepare import find_dataset_by_id

    scheme_payload = (scheme.payload if scheme else {}) or {}
    bindings = await _scheme_bindings_of(db, scheme)
    if scheme is not None:
        scheme_payload = dict(scheme_payload)
        scheme_payload["serviceBindings"] = dict(bindings)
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


async def confirmation_inputs(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    shape: ConfirmationShape,
    exec_config: dict | None = None,
    participants: dict | None = None,
) -> ConsentInputs:
    """shape(装载行)→ 同意指纹的输入(确认提交面:指纹与跨环境判定
    共用同一份,模板环境只解析一次)。装袋只有一处
    (:mod:`integration_context`)。``exec_config``(0072)= 订阅生效配置的
    指纹组块(:attr:`integration_context.SubscriptionContext.block`;无
    配置 = None);``participants`` = 同一份里的参与者组块。别名查询失败
    向上抛(确认面 503 口径)。"""
    from . import integration_context as _ic

    return await _ic.consent_inputs_of_shape(
        db, tpl, scen, shape, exec_config=exec_config,
        participants=participants)


async def confirmation_fingerprint(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    shape: ConfirmationShape,
    exec_config: dict | None = None,
    participants: dict | None = None,
) -> str:
    """shape(装载行)→ 同意指纹(订阅摘要 / 重确认 / 派发前三个
    计算点同一算法;输入由 :func:`confirmation_inputs` 一处装齐)。
    ``exec_config`` / ``participants`` 同 :func:`confirmation_inputs`。
    别名查询失败向上抛(确认面 503 口径)。"""
    inputs = await confirmation_inputs(
        db, tpl, scen, shape, exec_config, participants)
    return inputs.fingerprint()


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
    的正规入口是 subscribe —— 本函数不改变确认语义,只按现值重算:
    执行配置与参与者两个组块按派发同一个解析取(台账 §3.159),重封
    出来的指纹与派发前重算的同值。
    """
    from . import integration_context as _ic

    scheme = await _scheme_of_subscription(db, scen, sub)
    scheme_payload, bindings, row_dict, _ = \
        await _exec_shape_of_scheme(db, scen, scheme)
    shape = ConfirmationShape(
        confirmation=confirmation_of_subscription(sub), scheme=scheme,
        scheme_payload=scheme_payload, bindings=bindings,
        row_dict=row_dict, dataset_name=None)
    sub_ctx = await _ic.resolve_subscription_context(
        db, scen, holder_id=sub.holder_id,
        exec_config_id=sub.exec_config_id, scheme=scheme, bindings=bindings,
        config_project_id=tpl.project_id)
    inputs = await confirmation_inputs(
        db, tpl, scen, shape, exec_config=sub_ctx.block,
        participants=sub_ctx.participants)
    fp = inputs.fingerprint()
    sub.consent_fingerprint = fp
    sub.consented_at = _now()
    # 确认记录与指纹同一份输入(页面稿 P14;0085)
    sub.consent_blocks = inputs.consent_record(sub_ctx.exec_cfg)
    return fp


async def subscription_view(
    db, tpl: IntegrationTask, scen: ComposerScenario,
    shape: ConfirmationShape,
    exec_config: dict | None = None,
    participants: dict | None = None,
) -> tuple[dict, ConsentInputs]:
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

    返回 ``(摘要, 指纹输入)``:输入就是这份摘要的指纹所用的那一份
    (模板环境、服务地址各只解析一次)—— 调用方另有要用模板环境的
    地方(跨环境判定)直接拿它,不再解析第二遍。
    """
    aliases = await _auth_aliases_of(db, scen.payload, shape.bindings)
    inputs = await confirmation_inputs(
        db, tpl, scen, shape, exec_config, participants)
    fp = inputs.fingerprint()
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
    return ({"fingerprint": fp,
             "confirmation": echo,
             "schemeUid": shape.confirmation["schemeUid"],
             "steps": steps, "authAliases": aliases,
             "baseUrls": inputs.alias_urls, "datasetName": shape.dataset_name,
             "cron": shape.confirmation["triggerCron"]},
            inputs)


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
    任务,由 integration_dispatch.run_integration_job 驱动。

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
            # 负责人变化留痕(页面稿 P14;0085):这条订阅换了持有人 —— 详情页
            # 据此说明「换绑后订阅跟着谁走」
            reg.holder_prev_id = old_holder
            reg.holder_moved_at = _now()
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
