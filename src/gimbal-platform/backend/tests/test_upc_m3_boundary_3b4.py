"""UPC M3 切片 3B 收尾:主项 10 剩余腿(计划 333-342 行;台账 §3.36 停点)。

* 组1 10g 平台侧收口面:带取消位的执行查到未注册后、封口前被迟到的
  POST 登记 —— 封口原样返回已登记,改走协作取消/摘要收口(不按
  canceled 直接收口,不产生第二个 run);键冲突的取消应答丢失重发取消、
  对端 run 不可达回队保持非终态(下一轮按键查询仍冲突即重新进入取消-
  观察),对端事件不进本执行事件流;
* 组2 墙钟族:从 accepted_at 起算、到期只登记协作取消(source=timeout,
  不写本地终态)、排队等槽不误伤;run 因到期取消收尾归类 timeout、
  cancelIgnored 留痕;用户先取消后到期仍 canceled、到期后用户取消仍
  timeout;
* 组3 换代族:实例仍在运行时换代确认退出前不推进 epoch/不收口/不认领;
  旧 PID 被复用(创建时刻不同)不动那个进程直接按已退出换代;
  unknown_outcome 由换代自动收口并记审计;issued_count 阈值两签发事务
  并发行锁内串行判定,借回槽位重发不计数不判定;
* 组4 attempt 上限三结局:未注册先封口后 channel failed / 换代
  interrupted / 不可达无法终止 unknown_outcome,收口后 dispatch_state
  只落 accepted 或 pending、dispatch_reason 为空;无签发标记的任务达
  上限时任务行、Execution 与订阅状态同事务收口;unknown_outcome 之后
  认领/周期 sweep/取消回队/异常回队/对账都不再触碰;
* 组5 对账与队列:订阅被写面误置 idle 后对账按执行侧纠正回 running 并
  记审计(paused 在飞不动);取槽后签发前 worker 死亡,接手 worker 按
  执行找回槽位、其他槽位不被占死;心跳条件更新(旧 attempt 不续租、
  已续租/已完成不被回队);
* 组6 终态事务与投递:注入故障整笔回滚(webhook 行同事务);无收口
  凭据的薄封装对已签发执行零行;取消投递 epoch 不符不投递转换代收口、
  不可达置 unreachable 退避重试直至投递;取消 outbox 对 executions 的
  RESTRICT 拒删、收口后可删。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.execution import Execution, ExecutionJob
from app.models.execution_runtime import (
    ExecutorInstance,
    IntegrationCancellationOutbox,
)
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.permission import AuditLog
from app.services import execution_queue as _eq
from app.services import executor_registry, run_dispatcher
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir

from tests.integration_3b import seed_executor_instance
from tests.test_upc_m3_dispatch_3b import (
    _FINISHED_CANCELLED,
    _FINISHED_OK,
    FakeHandle,
    _claim_job,
    _claim_manual,
    _ex_of,
    _materialize_passthrough,
    _no_workers,
    _outbox_of,
    _plate_passthrough,
    _Resp,
    _seed_case,
    _sub_of,
    _use_handle,
)


async def _signed_pending(monkeypatch, name: str, *, post=None):
    """库级种子 + 手工推进到「已签发未接受」(冻结 + 签发提交)。"""
    _no_workers(monkeypatch)
    _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name=name)
    _plate_passthrough(monkeypatch)
    _materialize_passthrough(monkeypatch)
    epoch = await seed_executor_instance()
    handle = FakeHandle(post=post or (lambda body: _Resp(500)))
    handle.epoch = epoch
    _use_handle(monkeypatch, handle)
    ex_id = await _claim_manual(sub_id)
    job = await _claim_job()
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, ex_id)
        sub = await s.get(IntegrationSubscription, sub_id)
        tpl = await s.get(IntegrationTask, ex.template_id)
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        dto = await _idp.parse_execution_context(s, sub, tpl, scen)
        await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
        out = await _idp.issue_on_instance(s, ex_id, job["attempts"], handle)
        await s.commit()
        assert out == _idp.IssueOutcome.ISSUED
    return ex_id, sub_id, handle, job, dto


async def _advance_accepted(monkeypatch, name: str, *, run_id="rk-wc"):
    """推进到 accepted(冻结 + 签发 + 握手 200);不消费。"""
    ex_id, sub_id, handle, job, dto = await _signed_pending(
        monkeypatch, name)
    handle._post = lambda body: _Resp(200, {"runId": run_id})
    r = await _idp.handshake(
        db_module.SessionLocal, ex_id, job["attempts"], handle, dto)
    assert r[0] == _idp.HandshakeResult.ACCEPTED
    return ex_id, sub_id, handle, job, dto


async def _expire_and_sweep(monkeypatch) -> int:
    """墙钟到期:临时把平台时钟推到 accepted_at + 上限之后跑 sweep
    (accepted_at 是 once-written 列,不能回写老化,只能移时钟)。"""
    future = datetime.now(UTC) + timedelta(
        seconds=_idp.WALL_CLOCK_SEC + 60)
    orig = _idp._utcnow
    monkeypatch.setattr(_idp, "_utcnow", lambda: future)
    try:
        async with db_module.SessionLocal() as s:
            n = await _idp.sweep_wall_clock(s)
    finally:
        monkeypatch.setattr(_idp, "_utcnow", orig)
    return n


async def _job_row(execution_id: int) -> ExecutionJob:
    async with db_module.SessionLocal() as s:
        return await s.get(ExecutionJob,
                           (await s.execute(sa.select(
                               ExecutionJob.id).where(
                               ExecutionJob.execution_id == execution_id)
                           )).scalar_one())


def _fast_recon(monkeypatch):
    """对账/不可达窗口与轮询调快(测试不等真实 60s 窗)。"""
    monkeypatch.setattr(_idp, "UNREACHABLE_WINDOW_S", 0.05)
    monkeypatch.setattr(_idp, "_RECON_POLL_S", 0.01)


# ══ 组1:10g 平台侧收口面 ═══════════════════════════════════════

class TestLatePostSealRegistered:

    async def test_cancel_bit_seal_finds_registered_goes_cooperative(
            self, client, monkeypatch):
        """带取消位的执行查到未注册、封口前被迟到的 POST 登记:封口
        原样返回已登记(running + runId),改走协作取消 —— 绑定 accepted、
        同事务补 outbox、续流到实际取消收尾;不按 canceled 直接收口,
        也不产生第二个 run(零 POST)。"""
        ex_id, sub_id, handle, job, _dto = await _signed_pending(
            monkeypatch, "g5")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        handle._key = lambda k, fp: _Resp(200, {"result": "unregistered"})
        # 封口那一刻迟到的 POST 已登记(封口原样返回登记结果)
        handle._seal = lambda k: _Resp(200, {
            "result": "running", "runId": "rk-late"})
        handle._events = [_FINISHED_CANCELLED]
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"            # 协作取消收尾
        assert ex.dispatch_state == "accepted"    # 不是直接 canceled 收口
        assert ex.executor_run_id == "rk-late"
        assert handle.seal_calls == [ex.launch_id]
        assert handle.post_calls == []            # 不产生第二个 run
        assert await _outbox_of(ex_id) == []      # 收口同事务清理
        sub = await _sub_of(sub_id)
        assert sub.run_status == "canceled"
        assert sub.fail_streak == 0

    async def test_seal_finds_finished_finalizes_from_summary(
            self, client, monkeypatch):
        """封口发现已登记且已结束:按登记摘要收口(cancelled + 取消位
        → canceled),明细不全路径,零 POST。"""
        ex_id, _sub_id, handle, job, _dto = await _signed_pending(
            monkeypatch, "g6")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        handle._key = lambda k, fp: _Resp(200, {"result": "unregistered"})
        handle._seal = lambda k: _Resp(200, {
            "result": "finished", "runId": "rk-late2",
            "summary": {"status": "cancelled", "total": 1, "passed": 0,
                        "failed": 0, "skipped": 0}})
        handle._events = []                       # 缓冲已回收,只剩摘要
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert ex.executor_run_id == "rk-late2"
        assert handle.post_calls == []


class TestKeyConflictDisposal:

    async def _conflict_env(self, monkeypatch, name: str):
        """走真实握手路径(POST 409 execution_key_conflict)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(post=lambda body: _Resp(409, {
            "code": "execution_key_conflict",
            "runId": "rk-peer", "status": "running"}))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name=name)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        return ex_id, sub_id, handle, job

    async def test_cancel_answer_lost_resends_until_peer_ends(
            self, client, monkeypatch):
        """取消应答丢失:按键查询(不带指纹)仍见 running → 重发取消,
        直到对端 run 确认结束才按 failed 收口;对端 run 的事件不进本
        执行的事件流。"""
        _fast_recon(monkeypatch)
        ex_id, sub_id, handle, job = await self._conflict_env(
            monkeypatch, "kc1")
        polls = {"n": 0}

        def _peer(k, fp):
            polls["n"] += 1
            # 前两轮仍 running(取消应答丢失),第三轮确认结束
            state = "running" if polls["n"] < 3 else "finished"
            return _Resp(200, {"result": state, "runId": "rk-peer"})
        handle._key = _peer
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"              # 对端结束才收口
        assert handle.cancel_calls.count("rk-peer") >= 3   # 重发取消
        sub = await _sub_of(sub_id)
        assert sub.run_status == "channel"
        # 对端 run 的事件不进本执行的事件流
        from sqlalchemy import text
        async with db_module.SessionLocal() as s:
            n_ev = (await s.execute(
                text("SELECT count(*) FROM execution_events "
                     "WHERE execution_id = :e"), {"e": ex_id})).scalar()
            assert n_ev == 0

    async def test_peer_unreachable_requeues_non_terminal(
            self, client, monkeypatch):
        """对端 run 不可达:按不可达重试处理 —— 任务行回队、本执行保持
        非终态;下一轮按键查询仍冲突即重新进入取消-观察,查到结束才收口。"""
        _fast_recon(monkeypatch)
        monkeypatch.setattr(_eq, "MAX_ATTEMPTS", 3)
        ex_id, sub_id, handle, job = await self._conflict_env(
            monkeypatch, "kc2")

        def _unreachable(k, fp):
            raise ConnectionError("对端不可达")
        handle._key = _unreachable
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "running"             # 保持非终态
        j = await _job_row(ex_id)
        assert j.status == "queued"               # 已回队交恢复窗口
        # 下一轮:按键查询(带指纹)仍 409 冲突 → 重新进入取消-观察,
        # 这次对端可达且已结束 → failed 收口
        job2 = await _claim_job()
        assert job2["attempts"] == job["attempts"] + 1

        def _peer_done(k, fp):
            # 带指纹查询恒 409(同键异指纹);不带指纹的观察查询见结束
            return _Resp(409, {"detail": {
                "code": "execution_key_conflict",
                "runId": "rk-peer", "status": "finished"}}) \
                if fp is not None else _Resp(200, {
                    "result": "finished", "runId": "rk-peer"})
        handle._key = _peer_done
        await _idp.run_integration_job(job2)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "channel"


# ══ 组2:墙钟族 ═════════════════════════════════════════════════

class TestWallClock:

    async def test_wall_clock_registers_timeout_cancel_only(
            self, client, monkeypatch):
        """到期只登记协作取消(outbox source=timeout + 取消位),不写
        本地终态;排队等槽(frozen running、未 accepted)的执行不被误伤。"""
        ex_id, _sub_id, _handle, _job, _dto = await _advance_accepted(
            monkeypatch, "wc1")
        # 排队等槽腿:另一订阅冻结在 running/pending(等槽),accepted_at 空
        _tpl2, sub2_id, _p2 = await _seed_case(monkeypatch, name="wc1b")
        ex2_id = await _claim_manual(sub2_id)
        job2 = await _claim_job()
        async with db_module.SessionLocal() as s:
            sub2 = await s.get(IntegrationSubscription, sub2_id)
            ex2 = await s.get(Execution, ex2_id)
            tpl2 = await s.get(IntegrationTask, ex2.template_id)
            scen2 = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl2.scenario_id))).scalar_one()
            dto2 = await _idp.parse_execution_context(s, sub2, tpl2, scen2)
            await _idp.freeze_execution(s, ex2_id, job2["attempts"], dto2)
            await s.commit()
        n = await _expire_and_sweep(monkeypatch)
        assert n == 1                              # 只吃 accepted 到期腿
        ex = await _ex_of(ex_id)
        assert ex.status == "running"              # 不写本地终态
        rows = await _outbox_of(ex_id)
        assert len(rows) == 1
        assert rows[0].cancel_source == "timeout"
        assert rows[0].status == "pending"
        # 排队等槽腿:无取消位、无 outbox(超 RUN_LEASE_SECONDS 不误伤)
        async with db_module.SessionLocal() as s:
            assert await _eq.is_cancel_requested(s, ex2_id) is False
        assert await _outbox_of(ex2_id) == []

    async def test_timeout_cancelled_run_closes_as_timeout(
            self, client, monkeypatch):
        """run 因到期取消而收尾的归类 timeout:终态随实际结束写入,
        订阅 run_status=timeout(计入 fail_streak),outbox 清理。"""
        ex_id, sub_id, handle, job, _dto = await _advance_accepted(
            monkeypatch, "wc2")
        await _expire_and_sweep(monkeypatch)
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-wc"})
        handle._events = [_FINISHED_CANCELLED]
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"               # timeout → failed 面
        sub = await _sub_of(sub_id)
        assert sub.run_status == "timeout"
        assert int(sub.fail_streak or 0) == 1
        assert await _outbox_of(ex_id) == []

    async def test_user_cancel_then_timeout_stays_canceled(
            self, client, monkeypatch):
        """用户先取消、随后到期:first-writer-wins,outbox 仍是 user,
        run 协作取消收尾 → canceled。"""
        ex_id, sub_id, handle, job, _dto = await _advance_accepted(
            monkeypatch, "wc3")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        await _expire_and_sweep(monkeypatch)      # 到期不改来源
        rows = await _outbox_of(ex_id)
        assert len(rows) == 1
        assert rows[0].cancel_source == "user"
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-wc"})
        handle._events = [_FINISHED_CANCELLED]
        await _idp.run_integration_job(job)
        sub = await _sub_of(sub_id)
        assert sub.run_status == "canceled"
        assert int(sub.fail_streak or 0) == 0

    async def test_timeout_then_user_cancel_stays_timeout(
            self, client, monkeypatch):
        """到期后用户再取消:outbox 仍是 timeout,收口为 timeout。"""
        ex_id, sub_id, handle, job, _dto = await _advance_accepted(
            monkeypatch, "wc4")
        await _expire_and_sweep(monkeypatch)
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        rows = await _outbox_of(ex_id)
        assert len(rows) == 1
        assert rows[0].cancel_source == "timeout"
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-wc"})
        handle._events = [_FINISHED_CANCELLED]
        await _idp.run_integration_job(job)
        sub = await _sub_of(sub_id)
        assert sub.run_status == "timeout"

    async def test_cancel_ignored_leaves_trace(self, client, monkeypatch):
        """登记取消时 run 已实际结束(协作取消没生效):照实落账为 ok,
        留 cancelIgnored 痕。"""
        ex_id, sub_id, handle, job, _dto = await _advance_accepted(
            monkeypatch, "wc5")
        await _expire_and_sweep(monkeypatch)
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-wc"})
        handle._events = [_FINISHED_OK]            # 已实际成功结束
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"                 # 照实落账
        sub = await _sub_of(sub_id)
        assert sub.run_status == "ok"
        assert "cancelIgnored" in (sub.last_error or "")


# ══ 组3:换代族 ═════════════════════════════════════════════════

class TestGenerationChange:

    async def test_dispose_waits_exit_before_epoch_or_closeout(
            self, client, monkeypatch):
        """实例仍在运行时发起换代:确认退出之前不推进 epoch、不收口、
        订阅不认领新执行;退出之后才按 interrupted 收口。"""
        ex_id, sub_id, _handle, _job, _dto = await _advance_accepted(
            monkeypatch, "gc1")
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutorInstance).where(
                ExecutorInstance.instance_id == "integration-ch-0").values(
                platform_process="oldhost:1"))
            await s.commit()
        alive = {"yes": True}
        monkeypatch.setattr(
            executor_registry, "identity_matches",
            lambda pid, started: alive["yes"])
        monkeypatch.setattr(
            executor_registry, "terminate_by_identity",
            lambda pid, started: False)            # 终止不了
        async with db_module.SessionLocal() as s:
            disposed = await executor_registry.dispose_foreign_instances(
                s, wait_exit_s=0.1)
            await s.commit()
        assert disposed == []                      # 等不到退出:不换代
        ex = await _ex_of(ex_id)
        assert ex.status == "running"              # 不收口
        async with db_module.SessionLocal() as s:
            inst = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.status == "active"))).scalar_one()
            assert int(inst.epoch) == 1            # epoch 不推进
        # 订阅不认领新执行(名下有非终态执行)
        with pytest.raises(_idp.IntegrationClaimError):
            await _claim_manual(sub_id)
        # 旧进程确认退出(或 PID 已被复用)→ 按已退出换代收口
        alive["yes"] = False
        async with db_module.SessionLocal() as s:
            disposed = await executor_registry.dispose_foreign_instances(s)
            await s.commit()
        assert len(disposed) == 1
        n = await _idp.closeout_stale_instance_executions(
            db_module.SessionLocal, disposed[0].id)
        assert n == 1
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"                 # 收口后才认领 E2
        assert await _claim_manual(sub_id) != ex_id

    async def test_pid_reuse_disposes_without_touching_process(
            self, client, monkeypatch):
        """旧 PID 已被别的进程复用(创建时刻不同):不动那个进程,
        直接按已退出换代。"""
        ex_id, sub_id, _handle, _job, _dto = await _advance_accepted(
            monkeypatch, "gc2")
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutorInstance).where(
                ExecutorInstance.instance_id == "integration-ch-0").values(
                platform_process="oldhost:1"))
            await s.commit()
        killed: list[int] = []
        monkeypatch.setattr(
            executor_registry, "identity_matches", lambda pid, started: False)
        monkeypatch.setattr(
            executor_registry, "terminate_by_identity",
            lambda pid, started: killed.append(pid) or True)
        async with db_module.SessionLocal() as s:
            disposed = await executor_registry.dispose_foreign_instances(s)
            await s.commit()
        assert len(disposed) == 1
        assert killed == []                        # 不动复用进程
        n = await _idp.closeout_stale_instance_executions(
            db_module.SessionLocal, disposed[0].id)
        assert n == 1
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"

    async def test_unknown_outcome_auto_closed_with_audit(
            self, client, monkeypatch):
        """已登记 unknown_outcome 的执行在旧进程确认退出后由换代自动
        收口(interrupted)并记审计;不出现两个业务 run。"""
        ex_id, sub_id, handle, _job, _dto = await _signed_pending(
            monkeypatch, "gc3")
        await _idp.register_unknown_outcome(
            db_module.SessionLocal, ex_id, note="实例不可达超窗")
        async with db_module.SessionLocal() as s:
            inst = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.status == "active"))).scalar_one()
        n = await _idp.closeout_stale_instance_executions(
            db_module.SessionLocal, inst.id)
        assert n == 1
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"
        assert handle.post_calls == []             # 不出现第二个业务 run
        async with db_module.SessionLocal() as s:
            audit = (await s.execute(sa.select(AuditLog).where(
                AuditLog.action == "integration.unknown_outcome_auto_closed"
            ))).scalars().first()
            assert audit is not None
            assert audit.detail["runStatus"] == "interrupted"

    async def test_issue_threshold_concurrent_serial_judgement(
            self, client, monkeypatch):
        """两个签发事务并发到达同一实例:实例行锁内串行判定,计数不
        超过阈值(一成一 REBUILD);已签发执行借回槽位重发时不判定键
        数、不计数。"""
        _no_workers(monkeypatch)
        monkeypatch.setattr(_idp, "ISSUE_THRESHOLD", 1)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        # 两条订阅各推进到冻结(认领 + 解析 + 冻结)
        ids = []
        for name in ("gc4a", "gc4b"):
            _tpl, sub_id, _p = await _seed_case(monkeypatch, name=name)
            ex_id = await _claim_manual(sub_id)
            job = await _claim_job()
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, ex_id)
                sub = await s.get(IntegrationSubscription, sub_id)
                tpl = await s.get(IntegrationTask, ex.template_id)
                scen = (await s.execute(sa.select(ComposerScenario).where(
                    ComposerScenario.scenario_id == tpl.scenario_id))
                ).scalar_one()
                dto = await _idp.parse_execution_context(s, sub, tpl, scen)
                await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
                await s.commit()
            ids.append((ex_id, job["attempts"]))

        async def _issue(ex_id, attempts):
            async with db_module.SessionLocal() as s:
                return await _idp.issue_on_instance(s, ex_id, attempts,
                                                    handle)
        out = await asyncio.gather(_issue(*ids[0]), _issue(*ids[1]))
        assert sorted(o for o in out) == sorted([
            _idp.IssueOutcome.ISSUED, _idp.IssueOutcome.REBUILD])
        async with db_module.SessionLocal() as s:
            inst = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.status == "active"))).scalar_one()
            assert int(inst.issued_count) == 1      # 串行判定,不超阈值
        # 借回槽位重发(launch_id 已在)不判定键数、不计数
        signed = next(e for e, o in zip(ids, out)
                      if o == _idp.IssueOutcome.ISSUED)
        again = await _issue(*signed)
        assert again == _idp.IssueOutcome.STALE
        async with db_module.SessionLocal() as s:
            inst = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.status == "active"))).scalar_one()
            assert int(inst.issued_count) == 1      # 不计数


# ══ 组4:attempt 上限三结局 ═════════════════════════════════════

class TestAttemptEndings:

    async def _reclaimed_to_cap(self, monkeypatch, name):
        """推进到已签发未接受后回队、重认领达 attempt 上限(attempts=
        MAX_ATTEMPTS)。"""
        monkeypatch.setattr(_eq, "MAX_ATTEMPTS", 2)
        ex_id, sub_id, handle, job, dto = await _signed_pending(
            monkeypatch, name)
        async with db_module.SessionLocal() as s:
            ok = await _eq.release(s, job["id"], reason="requeue for cap",
                                   attempts=job["attempts"])
            await s.commit()
            assert ok
        job = await _claim_job()
        assert job["attempts"] == 2                 # 达上限
        return ex_id, sub_id, handle, job, dto

    async def test_cap_unregistered_seals_channel_failed(
            self, client, monkeypatch):
        """结局一 channel:达上限仍未注册 → 先按键封口再按 failed 收口;
        dispatch_state 只落 pending、dispatch_reason 为空。"""
        ex_id, sub_id, handle, job, _dto = await self._reclaimed_to_cap(
            monkeypatch, "ae1")
        handle._key = lambda k, fp: _Resp(200, {"result": "unregistered"})
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert handle.seal_calls == [ex.launch_id]   # 先封口后收口
        assert ex.dispatch_state == "pending"
        assert ex.dispatch_reason is None
        sub = await _sub_of(sub_id)
        assert sub.run_status == "channel"
        assert sub.state == "idle"

    async def test_cap_epoch_invalidated_interrupted(
            self, client, monkeypatch):
        """结局二 interrupted:达上限时实例已换代 → interrupted 自动
        收口,dispatch_state 落 accepted/pending、dispatch_reason 为空。"""
        ex_id, sub_id, handle, job, _dto = await self._reclaimed_to_cap(
            monkeypatch, "ae2")
        async with db_module.SessionLocal() as s:
            await executor_registry.register_instance(
                s, instance_id="integration-ch-0",
                endpoint="http://127.0.0.1:1", token="tok2", pid=999999)
            await s.commit()
            handle.epoch += 1
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert ex.dispatch_state == "pending"
        assert ex.dispatch_reason is None
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"

    async def test_cap_unreachable_unknown_outcome_untouched(
            self, client, monkeypatch):
        """结局三 unknown_outcome:达上限、不可达且无法终止 → 登记
        unknown_outcome;此后认领、周期 sweep、取消回队、异常回队与
        对账都不再触碰它。"""
        _fast_recon(monkeypatch)
        ex_id, sub_id, handle, job, _dto = await self._reclaimed_to_cap(
            monkeypatch, "ae3")

        def _unreachable(k, fp):
            raise ConnectionError("实例不可达")

        async def _close_boom():
            raise RuntimeError("无法终止该进程")
        handle._key = _unreachable
        handle.close = _close_boom
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "running"
        assert ex.dispatch_state == "unknown"
        assert ex.dispatch_reason == "unknown_outcome"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "dispatch_unknown"
        # ①认领不再触碰:队列里没有可认领行
        async with db_module.SessionLocal() as s:
            assert await _eq.claim_next(s, ("integration",)) is None
            await s.commit()
        # ②周期 sweep:已移出队列,无可回收行
        async with db_module.SessionLocal() as s:
            assert await _eq.sweep_stale(s, kinds=("integration",)) == 0
        # ③取消回队:unknown_outcome 不回队、不登记 outbox
        async with db_module.SessionLocal() as s:
            out = await _idp.request_execution_cancel(s, ex_id,
                                                      source="user")
            await s.commit()
        assert out["unknown_outcome"] is True
        assert out["requeued"] is False
        assert await _outbox_of(ex_id) == []
        # ④异常回队:任务行已是 failed,保持不动
        await _idp._handle_task_body_exception(
            db_module.SessionLocal, ex_id, job["attempts"],
            RuntimeError("迟到的异常"))
        j = await _job_row(ex_id)
        assert j.status == "failed"
        # ⑤对账:已签发执行无收口凭据 → 零行
        n = await run_dispatcher.reconcile_stale_executions(
            run_dispatcher.session_factory)
        assert n == 0
        assert (await _ex_of(ex_id)).status == "running"

    async def test_unsigned_cap_closes_all_same_transaction(
            self, client, monkeypatch):
        """无签发标记的任务达上限(反复回队没能走到签发):任务行、
        Execution 与订阅状态同事务收口,订阅不停在 running。"""
        _no_workers(monkeypatch)
        monkeypatch.setattr(_eq, "MAX_ATTEMPTS", 2)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="ae4")
        ex_id = await _claim_manual(sub_id)
        # 三轮认领(attempts 1→2→3 > MAX):任务体每轮都在解析前回队
        # (模拟取槽前硬崩溃 → sweep 回队),第三轮达上限收口
        for expected in (1, 2):
            job = await _claim_job()
            assert job["attempts"] == expected
            async with db_module.SessionLocal() as s:
                await _eq.release(s, job["id"], reason="crash before parse",
                                   attempts=job["attempts"])
                await s.commit()
        job = await _claim_job()
        assert job["attempts"] == 3
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert ex.launch_id is None
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"                 # 不停在 running
        assert sub.run_status == "channel"
        j = await _job_row(ex_id)
        assert j.status == "done"                  # 任务行同事务置终态


# ══ 组5:对账与队列 ═════════════════════════════════════════════

class TestSubscriptionReconcile:

    async def test_mis_idle_corrected_with_audit_then_continues(
            self, client, monkeypatch):
        """订阅被写面误置 idle(名下仍有非终态执行):对账按执行侧纠正
        回 running 并记审计,执行照常续接到终态。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="rc1")
        ex_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            # 写面误置 idle(模拟缺陷写面:清 running_since)
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                state="idle", running_since=None))
            await s.commit()
        async with db_module.SessionLocal() as s:
            n = await _idp.reconcile_subscription_states(s)
            await s.commit()
        assert n == 1
        sub = await _sub_of(sub_id)
        assert sub.state == "running"
        assert sub.running_since is not None
        async with db_module.SessionLocal() as s:
            audit = (await s.execute(sa.select(AuditLog).where(
                AuditLog.action == "integration.subscription_reconciled"
            ))).scalars().first()
            assert audit is not None
            assert audit.detail["correctedFrom"] == "idle"
        # 纠正后续接:worker 认领任务驱动到终态
        job = await _claim_job()
        await _idp.run_integration_job(job)
        assert (await _ex_of(ex_id)).status == "done"

    async def test_paused_with_open_execution_not_corrected(
            self, client, monkeypatch):
        """撤销流的中间态(paused + 非终态执行)不被纠正:暂停保留到
        收口,恢复只经信号/重新确认。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="rc2")
        await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                state="paused", paused_reason="user", next_run_at=None))
            await s.commit()
        async with db_module.SessionLocal() as s:
            n = await _idp.reconcile_subscription_states(s)
            await s.commit()
        assert n == 0
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "user"


class TestSlotReclaim:

    async def test_slot_reclaimed_by_execution_others_not_starved(self):
        """取槽后、签发前 worker 死亡:接手的 worker 按执行找回槽位
        (同一槽),其他槽位不被占死。"""
        from app.services.integration_runner import IntegrationChannels
        channels = IntegrationChannels(size=2)
        slot_a = await channels.acquire_for_execution(101)   # worker 死亡
        # 接手 worker 按执行找回:同一槽位(不重新取槽、不占第二个)
        slot_a2 = await channels.acquire_for_execution(101)
        assert slot_a2 is slot_a
        # 其他槽位不被占死:另一执行取到别的槽
        slot_b = await channels.acquire_for_execution(202)
        assert slot_b is not slot_a
        # 收口后归还:两个执行各自归还,槽位回到可用池
        channels.release_for_execution(101)
        channels.release_for_execution(202)
        assert not slot_a.busy and slot_a.execution_id is None
        assert not slot_b.busy and slot_b.execution_id is None
        assert await channels.acquire_for_execution(303) in (
            slot_a, slot_b)

    async def test_finalize_execution_releases_bound_slot(self, client,
                                                          monkeypatch):
        """收口归还钉(演练实证 305/309/310 收口即泄槽):执行终态(moved)
        必须归还绑定槽位 —— 归还调用点此前缺失,GLOBAL_INFLIGHT_CAP=2 的
        池两轮耗尽后,后续派发全部在 acquire_for_execution 永久挂起
        (311/312 卡 running、308 永不收口的根因)。"""
        from app.services.integration_runner import IntegrationChannels
        _no_workers(monkeypatch)
        fresh = IntegrationChannels(size=1)
        monkeypatch.setattr(_ir, "channels", fresh)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="slot1")
        ex_id = await _claim_manual(sub_id)
        slot = await fresh.acquire_for_execution(ex_id)
        res = await _idp.finalize_execution(
            db_module.SessionLocal, ex_id,
            run_status="ok",
            counts={"total": 1, "passed": 1, "failed": 0, "skipped": 0})
        assert res == "moved"
        assert not slot.busy and slot.execution_id is None
        # 池回到可用:下一执行能取回同一槽
        assert await fresh.acquire_for_execution(999999) is slot


class TestHeartbeatFence:

    async def test_stale_attempt_heartbeat_no_renew(self, client,
                                                    monkeypatch):
        """旧 attempt 迟到复活:心跳条件失配即停,不给新 attempt 续租。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="hb1")
        await _claim_manual(sub_id)
        job = await _claim_job()
        async with db_module.SessionLocal() as s:
            assert await _eq.heartbeat(s, job["id"], 99) is False
            assert await _eq.heartbeat(s, job["id"],
                                       job["attempts"]) is True
            await s.commit()

    async def test_sweep_spares_renewed_and_finished(self, client,
                                                     monkeypatch):
        """已续租(心跳新鲜)或已完成的任务不被 sweep 回队;真孤儿照常
        回队。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="hb2")
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        old = datetime.now(UTC) - timedelta(seconds=_eq.LEASE_SEC * 10)
        # ①已续租:心跳新鲜 → 不回队
        async with db_module.SessionLocal() as s:
            n = await _eq.sweep_stale(s, kinds=("integration",))
            await s.commit()
        assert n == 0
        # ②真孤儿:心跳过期 → 回队
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutionJob).where(
                ExecutionJob.id == job["id"]).values(heartbeat_at=old))
            await s.commit()
        async with db_module.SessionLocal() as s:
            n = await _eq.sweep_stale(s, kinds=("integration",))
            await s.commit()
        assert n == 1
        # ③已完成:终态行心跳再旧也不被改回队列
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutionJob).where(
                ExecutionJob.id == job["id"]).values(
                status="done", heartbeat_at=old))
            await s.commit()
        async with db_module.SessionLocal() as s:
            n = await _eq.sweep_stale(s, kinds=("integration",))
            await s.commit()
        assert n == 0
        j = await _job_row(ex_id)
        assert j.status == "done"


# ══ 组6:终态事务与投递 ═════════════════════════════════════════

class TestFinalizeAtomicityAndGate:

    async def test_finalize_injected_failure_rolls_back_everything(
            self, client, monkeypatch):
        """终态事务注入故障(webhook 行写入失败):整笔回滚 —— 执行、
        订阅、任务行、outbox 全部保持原状。"""
        ex_id, sub_id, _handle, job, _dto = await _advance_accepted(
            monkeypatch, "fa1")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        assert len(await _outbox_of(ex_id)) == 1

        async def _boom(*a, **kw):
            raise RuntimeError("webhook 行写入失败")
        from app.services import webhook_outbox
        monkeypatch.setattr(webhook_outbox, "enqueue_integration_event",
                            _boom)
        with pytest.raises(RuntimeError):
            await _idp.finalize_execution(
                db_module.SessionLocal, ex_id, attempts=job["attempts"],
                run_status="canceled", cancel_source="user")
        ex = await _ex_of(ex_id)
        assert ex.status == "running"              # 整笔回滚
        sub = await _sub_of(sub_id)
        assert sub.state == "running"
        assert len(await _outbox_of(ex_id)) == 1
        j = await _job_row(ex_id)
        assert j.status == "running"

    async def test_unsigned_gate_zero_rows_for_signed(self, client,
                                                      monkeypatch):
        """无收口凭据的薄封装对已签发执行零行(GATE_BLOCKED)。"""
        ex_id, _sub_id, _handle, _job, _dto = await _signed_pending(
            monkeypatch, "fa2")
        res = await run_dispatcher.transition_execution(
            run_dispatcher.session_factory, ex_id, "failed",
            reconciled_reason="no credential path")
        assert res is run_dispatcher.TransitionResult.GATE_BLOCKED
        assert (await _ex_of(ex_id)).status == "running"


class TestCancellationDelivery:

    async def _accepted_with_outbox(self, monkeypatch, name):
        ex_id, sub_id, handle, job, dto = await _advance_accepted(
            monkeypatch, name)
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        return ex_id, sub_id, handle, job, dto

    async def test_epoch_mismatch_skips_delivery_closeouts_interrupted(
            self, client, monkeypatch):
        """实例 epoch 不符:不投递取消,直接转换代收口(interrupted),
        outbox 随终态事务清理。"""
        ex_id, sub_id, handle, _job, _dto = await self._accepted_with_outbox(
            monkeypatch, "cd1")
        async with db_module.SessionLocal() as s:
            await executor_registry.register_instance(
                s, instance_id="integration-ch-0",
                endpoint="http://127.0.0.1:1", token="tok2", pid=999999)
            await s.commit()
        delivered = await _idp.deliver_pending_cancellations()
        assert delivered == 0
        assert handle.cancel_calls == []           # epoch 不符不投递
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"               # interrupted 收口
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert await _outbox_of(ex_id) == []       # 终态同事务清理

    async def test_unreachable_outbox_retries_until_delivered(
            self, client, monkeypatch):
        """实例不可达:outbox 置 unreachable + 退避;退避到期重试
        (unreachable 行仍被认领),投递成功后置 delivered。"""
        ex_id, _sub_id, handle, _job, _dto = await self._accepted_with_outbox(
            monkeypatch, "cd2")
        state = {"ok": False}

        async def _flaky_cancel(run_id):
            if not state["ok"]:
                raise ConnectionError("实例不可达")
            return True

        async def _acquire(execution_id):
            return handle
        handle.cancel_run = _flaky_cancel
        monkeypatch.setattr(_idp, "_acquire_executor", _acquire)
        delivered = await _idp.deliver_pending_cancellations()
        assert delivered == 0
        rows = await _outbox_of(ex_id)
        assert rows[0].status == "unreachable"
        assert rows[0].attempts == 1
        # 退避到期后重试(不可达行仍被认领),这次成功
        state["ok"] = True
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.id == rows[0].id).values(
                next_attempt_at=datetime.now(UTC) - timedelta(seconds=1)))
            await s.commit()
        delivered = await _idp.deliver_pending_cancellations()
        assert delivered == 1
        rows = await _outbox_of(ex_id)
        assert rows[0].status == "delivered"

    async def test_outbox_restrict_blocks_execution_delete(
            self, client, monkeypatch):
        """带 outbox 行的执行被 RESTRICT 拒删;收口(outbox 同事务清理)
        后执行可直接删除。"""
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        ex_id, _sub_id, _handle, job, _dto = await self._accepted_with_outbox(
            monkeypatch, "cd3")
        async with db_module.SessionLocal() as s:
            with pytest.raises(IntegrityError):
                await s.execute(
                    text("DELETE FROM executions WHERE id = :i"),
                    {"i": ex_id})
                await s.commit()
            await s.rollback()
        # 收口后 outbox 已清理 → 删除放行
        await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=job["attempts"],
            run_status="canceled", cancel_source="user",
            run_finished_event=_FINISHED_CANCELLED,
            details=_FINISHED_CANCELLED["details"])
        assert await _outbox_of(ex_id) == []
        async with db_module.SessionLocal() as s:
            await s.execute(text("DELETE FROM executions WHERE id = :i"),
                            {"i": ex_id})
            await s.commit()
