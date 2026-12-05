"""N2 终态迁移归一回归(+P0:三态返回/周期对账/集成租约令牌)。

覆盖:transition_execution 原子守卫(重复迁移无效、不重复通知)、
派生状态(failed>0 → failed)、计数兜底、counterDrift、三个异常路径
补通知(stuck / 启动对账 / graph 恢复口径共用同一函数)、canceled
三类不发通知;P0(webhook 设计 v3):三态返回与 FAILED 重试一次、周期
对账宽限与 reason 前缀、对账 job canceled → 执行 canceled 不通知。
UPC 3B 改形面:墙钟到期只登记协作取消(取消位 + outbox 来源
timeout,first-writer-wins)不写终态;调度认领走认领事务(建 queued
Execution 与 kind=integration 任务),租约判定改比较
execution_jobs.attempts,迟到结果/迟到暂停照旧丢弃。
"""
from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa
from app.core import db as db_module
from app.models import Notification
from app.models.execution import Execution
from app.models.integration_subscription import (
    IntegrationSubscription,
)
from app.models.integration_task import IntegrationTask
from app.services import integration_runner as ir
from app.services import run_dispatcher as rd

from tests.helpers import ensure_fk_users, register_and_login

from .execution_seed import mk_execution


async def _seed_execution(*, status="running", passed=0, failed=0,
                          total=2, owner=1, kind="scenario") -> int:
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, owner)
        s.add(mk_execution(
            scenario_id="sc-n2", owner_id=owner, total_runs=total,
            scenario_name="n2用例", status=status, kind=kind))
        await s.flush()
        ex_id = (await s.execute(sa.select(Execution.id).order_by(
            Execution.id.desc()))).scalars().first()
        if passed or failed:
            await s.execute(sa.text(
                "UPDATE executions SET passed=:p, failed=:f WHERE id=:i"),
                {"p": passed, "f": failed, "i": ex_id})
        await s.commit()
    return ex_id


async def _notify_count(owner: int) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(sa.func.count()).select_from(Notification)
            .where(Notification.user_id == owner,
                   Notification.type == "execution_finished"))
        ).scalar() or 0


async def _get_ex(ex_id: int) -> Execution:
    async with db_module.SessionLocal() as s:
        return await s.get(Execution, ex_id)


class TestTransitionExecution:

    async def test_idempotent_no_duplicate_notify(self, client):
        await register_and_login(client, "n2_a", "pw123456")
        async with db_module.SessionLocal() as s:
            owner = (await s.execute(sa.text(
                "SELECT id FROM users WHERE username='n2_a'"))).scalar_one()
        ex_id = await _seed_execution(owner=owner)

        moved = await rd.transition_execution(
            rd.session_factory, ex_id, "failed")
        assert moved is rd.TransitionResult.MOVED
        ex = await _get_ex(ex_id)
        assert ex.status == "failed" and ex.finished_at is not None
        assert await _notify_count(owner) == 1      # 异常收口也发(N2-2)

        moved2 = await rd.transition_execution(
            rd.session_factory, ex_id, "failed")
        assert moved2 is rd.TransitionResult.ALREADY_TERMINAL   # 已终态:幂等跳过
        assert await _notify_count(owner) == 1       # 不重复通知
        assert (await _get_ex(ex_id)).status == "failed"

    async def test_derived_status_and_drift_flag(self, client):
        await register_and_login(client, "n2_b", "pw123456")
        # passed=total → 派生 done,无 drift
        ex_ok = await _seed_execution(passed=2, failed=0, total=2)
        assert await rd.transition_execution(
            rd.session_factory, ex_ok, None) is rd.TransitionResult.MOVED
        ex = await _get_ex(ex_ok)
        assert ex.status == "done"
        assert not (ex.config_json or {}).get("counterDrift")
        # failed=1 且 total=3 → 派生 failed + 计数兜底 + drift 标记
        ex_bad = await _seed_execution(passed=0, failed=1, total=3)
        assert await rd.transition_execution(
            rd.session_factory, ex_bad, None,
            count_fallback=True) is rd.TransitionResult.MOVED
        ex = await _get_ex(ex_bad)
        assert ex.status == "failed"
        assert (ex.config_json or {}).get("counterDrift") is True

    async def test_canceled_paths_do_not_notify(self, client):
        await register_and_login(client, "n2_c", "pw123456")
        async with db_module.SessionLocal() as s:
            owner = (await s.execute(sa.text(
                "SELECT id FROM users WHERE username='n2_c'"))).scalar_one()
        ex_id = await _seed_execution(status="queued", owner=owner)
        job = {"payload": {"args": {"execution_id": ex_id}}}
        await rd.finalize_canceled_before_start(job)
        ex = await _get_ex(ex_id)
        assert ex.status == "canceled"
        assert ex.started_at is None        # 取消类不回填 started_at
        assert await _notify_count(owner) == 0

    async def test_stuck_finalize_notifies_with_fallback(self, client):
        await register_and_login(client, "n2_d", "pw123456")
        async with db_module.SessionLocal() as s:
            owner = (await s.execute(sa.text(
                "SELECT id FROM users WHERE username='n2_d'"))).scalar_one()
        ex_id = await _seed_execution(owner=owner)   # passed=failed=0
        await rd.finalize_execution_if_stuck(ex_id, "boom")
        ex = await _get_ex(ex_id)
        assert ex.status == "failed"
        assert ex.failed == 2                       # count_fallback=total
        assert (ex.config_json or {}).get("dispatcherError") == "boom"
        assert await _notify_count(owner) == 1       # N2-2:兜底也发

    async def test_reconcile_migrates_notifies_and_idempotent(self, client):
        await register_and_login(client, "n2_e", "pw123456")
        async with db_module.SessionLocal() as s:
            owner = (await s.execute(sa.text(
                "SELECT id FROM users WHERE username='n2_e'"))).scalar_one()
        ex_id = await _seed_execution(status="queued", owner=owner)

        n = await rd.reconcile_stale_executions(rd.session_factory)
        assert n == 1
        ex = await _get_ex(ex_id)
        assert ex.status == "failed"
        assert ex.failed == 2                        # 零计数兜底
        assert "reconciled" in (ex.config_json or {})
        assert ex.started_at == ex.created_at        # created_at 回填
        assert await _notify_count(owner) == 1        # N2-2:对账也发

        assert await rd.reconcile_stale_executions(rd.session_factory) == 0
        assert await _notify_count(owner) == 1        # 幂等:不重复


class TestIntegrationRecoverStuck:
    """UPC 3B 改形:running_since 超租约的订阅回收退役 —— 墙钟上限改按
    执行的 accepted_at 扫,到期只登记协作取消(取消位 + cancellation
    outbox,来源 timeout),不直接写终态;终态仍由 worker 消费实际结束
    写入。"""

    async def _seed_running_instance(self, *, fail_streak=0,
                                     cron="*/5 * * * *",
                                     accepted_at=None) -> tuple[int, int]:
        from app.models.execution import ExecutionJob
        async with db_module.SessionLocal() as s:
            await ensure_fk_users(s, 1, 2)
            from tests.helpers import default_space_id

            proj_id = await default_space_id(s, 1)
            s.add(IntegrationTask(
                name="n2集成", owner_id=1,
                project_id=proj_id,
                scenario_id="sc-n2i",
                trigger_cron=cron, result_policy="latest"))
            await s.flush()
            tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
                IntegrationTask.id.desc()))).scalars().first()
            s.add(IntegrationSubscription(
                template_id=tpl_id, holder_id=2, enabled=True,
                state="running",
                running_since=datetime(2026, 1, 1, tzinfo=UTC),
                next_run_at=datetime(2026, 1, 1, tzinfo=UTC),
                fail_streak=fail_streak,
                run_status="ok",
                consent_fingerprint="seeded-fp"))
            await s.flush()
            from app.models.project import Project as _Proj
            tpl_proj = await s.get(_Proj, proj_id)
            sub_id = (await s.execute(sa.select(IntegrationSubscription.id)
                                       .where(
                IntegrationSubscription.template_id == tpl_id,
                IntegrationSubscription.holder_id == 2))).scalars().one()
            ex = Execution(
                status="running", source_type="integration_subscription",
                source_id=str(sub_id),
                subscription_id=sub_id, template_id=tpl_id,
                template_revision=1, principal_id_snapshot=2,
                project_id_snapshot=proj_id,
                project_uid_snapshot=(tpl_proj.project_uid
                                      if tpl_proj is not None else None),
                source_revision="tpl:1:fp:seeded-fp",
                dispatch_state="accepted",
                launch_id="seed-launch",
                executor_instance_id=1, executor_instance_epoch=1,
                executor_run_id="seed-run",
                accepted_at=accepted_at or datetime(2026, 1, 1, tzinfo=UTC),
                total_runs=1)
            s.add(ex)
            await s.flush()
            s.add(ExecutionJob(
                execution_id=ex.id, kind="integration", status="running",
                payload={"execution_id": ex.id, "subscription_id": sub_id}))
            await s.commit()
            return sub_id, ex.id

    async def test_wall_clock_registers_cooperative_cancel_only(self, client):
        """到期只登记协作取消:取消位置位 + outbox(来源 timeout)恰好
        一行;执行与订阅都不写终态 —— 终态由 worker 消费实际结束写入。"""
        from app.models.execution import ExecutionJob
        from app.models.execution_runtime import IntegrationCancellationOutbox
        from app.services import integration_dispatch as _idp
        sub_id, ex_id = await self._seed_running_instance()
        async with db_module.SessionLocal() as db:
            n = await _idp.sweep_wall_clock(db)
        assert n == 1
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            inst = await s.get(IntegrationSubscription, sub_id)
            assert ex.status == "running"           # 不直接写终态
            assert inst.state == "running"
            job = (await s.execute(sa.select(ExecutionJob)
                                    .where(ExecutionJob.execution_id == ex_id))
                   ).scalar_one()
            assert job.cancel_requested is True
            out_rows = (await s.execute(sa.select(
                IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.execution_id == ex_id))
            ).scalars().all()
            assert len(out_rows) == 1
            assert out_rows[0].cancel_source == "timeout"

    async def test_wall_clock_first_writer_wins_source(self, client):
        """用户先取消、随后到期仍 canceled(first-writer-wins):
        outbox 首行来源不被墙钟覆盖,至多一行。"""
        from app.models.execution_runtime import IntegrationCancellationOutbox
        from app.services import integration_dispatch as _idp
        _sub_id, ex_id = await self._seed_running_instance()
        async with db_module.SessionLocal() as db:
            out = await _idp.request_execution_cancel(
                db, ex_id, source="user", snapshot={})
            assert out["cancel_requested"]
            n = await _idp.sweep_wall_clock(db)
        assert n == 0 or n == 1   # 已有取消位,墙钟不重复登记来源
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(sa.select(
                IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.execution_id == ex_id))
            ).scalars().all()
            assert len(rows) == 1
            assert rows[0].cancel_source == "user"


# ─── P0-3.2:三态返回与重试(webhook 设计 v3)────────────────────────
class TestTransitionTriState:

    async def test_failed_retries_once(self, client, monkeypatch):
        """FAILED → 1 秒(测试传 0)重试一次:重试成功返回 MOVED;
        两次都失败返回 FAILED(记 error,等待周期对账兜底)。"""
        calls = {"n": 0, "seq": [rd.TransitionResult.FAILED,
                                 rd.TransitionResult.MOVED]}

        async def fake(factory, ex_id, status=None, **kw):
            calls["n"] += 1
            return (calls["seq"].pop(0) if calls["seq"]
                    else rd.TransitionResult.MOVED)

        monkeypatch.setattr(rd, "transition_execution", fake)
        out = await rd.transition_with_retry(
            rd.session_factory, 1, "failed", retry_delay=0)
        assert calls["n"] == 2 and out is rd.TransitionResult.MOVED

        calls.update(n=0, seq=[rd.TransitionResult.FAILED,
                               rd.TransitionResult.FAILED])
        out = await rd.transition_with_retry(
            rd.session_factory, 1, "failed", retry_delay=0)
        assert calls["n"] == 2 and out is rd.TransitionResult.FAILED

    async def test_terminal_and_moved_skip_retry(self, client, monkeypatch):
        """ALREADY_TERMINAL 幂等跳过、不重试(重试反而可能覆写)。"""
        calls = {"n": 0}

        async def fake(factory, ex_id, status=None, **kw):
            calls["n"] += 1
            return rd.TransitionResult.ALREADY_TERMINAL

        monkeypatch.setattr(rd, "transition_execution", fake)
        out = await rd.transition_with_retry(
            rd.session_factory, 1, None, retry_delay=0)
        assert calls["n"] == 1 and out is rd.TransitionResult.ALREADY_TERMINAL

    async def test_write_failure_returns_failed(self, client):
        """db 工厂炸 → FAILED(旧 bool 把它与「已终态」混为同一个
        False,调用方无从分辨、静默等下次启动对账)。"""
        class _Boom:
            def __call__(self):
                raise OSError("db gone")

        assert await rd.transition_execution(
            _Boom(), 1, "failed") is rd.TransitionResult.FAILED


# ─── P0-3.2/3.3:周期对账与 canceled 口径(webhook 设计 v3)─────────
class TestPeriodicReconcile:

    async def _old_running_with_job(self, *, job_status=None, minutes=11) -> int:
        """造一行 running 执行(created_at 拨回 N 分钟前)+ 可选 job 行。"""
        from app.models.execution import ExecutionJob
        ex_id = await _seed_execution(status="running")
        async with db_module.SessionLocal() as s:
            if job_status is not None:
                s.add(ExecutionJob(execution_id=ex_id, status=job_status,
                                   payload={}))
            await s.execute(sa.text(
                "UPDATE executions SET created_at = "
                "now() - make_interval(mins => (:m)::int) WHERE id = :i"),
                {"m": minutes, "i": ex_id})
            await s.commit()
        return ex_id

    async def test_periodic_grace_then_closes_done_job(self, client):
        """宽限(EXEC_RECONCILE_GRACE_S)内的单不动(可能与正在收尾的
        执行抢);超宽限 + job done → failed 收口,reason 带周期前缀
        (与启动期可区分)。"""
        ex_fresh = await self._old_running_with_job(
            job_status="done", minutes=0)
        assert await rd.reconcile_stale_executions(
            rd.session_factory, periodic=True) == 0
        assert (await _get_ex(ex_fresh)).status == "running"

        ex_old = await self._old_running_with_job(job_status="done")
        assert await rd.reconcile_stale_executions(
            rd.session_factory, periodic=True) == 1
        ex = await _get_ex(ex_old)
        assert ex.status == "failed"
        assert ex.config_json["reconciled"]["reason"].startswith(
            "periodic reconcile:")

    async def test_periodic_job_canceled_marks_canceled_no_notify(self, client):
        """P0-3.3/D7:job canceled → 执行 canceled;取消不是失败 ——
        不做零计数兜底、不发通知(回调面上线后 status=canceled)。"""
        await register_and_login(client, "n2_p2", "pw123456")
        async with db_module.SessionLocal() as s:
            owner = (await s.execute(sa.text(
                "SELECT id FROM users WHERE username='n2_p2'"))).scalar_one()
        ex_id = await self._old_running_with_job(job_status="canceled")
        assert await rd.reconcile_stale_executions(
            rd.session_factory, periodic=True) == 1
        ex = await _get_ex(ex_id)
        assert ex.status == "canceled"
        assert ex.failed == 0                     # 不做零计数兜底
        assert "canceled" in ex.config_json["reconciled"]["reason"]
        assert await _notify_count(owner) == 0    # 不通知


# ─── P0-3.1:集成租约令牌(webhook 设计 v3:行锁单事务版)────────────
class TestLeaseToken:
    """UPC 3B 改形:``running_since`` 租约令牌由 ``execution_jobs.attempts``
    取代 —— 收口统一经终态事务 ``finalize_execution`` 的 attempt 围栏
    (``lock_parent_and_check_attempt``):失配即零写入、不通知、不回调。
    「回收」= 任务租约过期由周期 sweep 回队,「新一轮认领」= 新 worker
    取走任务行(attempts+1)。"""

    async def _seed(self, *, state="running",
                    running_since=None) -> int:
        async with db_module.SessionLocal() as s:
            await ensure_fk_users(s, 1, 2)
            from tests.helpers import default_space_id

            s.add(IntegrationTask(
                name="租约", owner_id=1,
                project_id=await default_space_id(s, 1),
                scenario_id="sc-lease",
                trigger_cron="*/5 * * * *", result_policy="latest"))
            await s.flush()
            tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
                IntegrationTask.id.desc()))).scalars().first()
            s.add(IntegrationSubscription(
                template_id=tpl_id, holder_id=2, enabled=True,
                state=state,
                running_since=running_since,
                next_run_at=datetime(2026, 1, 1, tzinfo=UTC),
                fail_streak=0, run_status="ok",
                # 0071:调度认领要求指纹非空(未确认不派发)
                consent_fingerprint="seeded-fp"))
            await s.commit()
            return (await s.execute(sa.select(IntegrationSubscription.id).where(
                IntegrationSubscription.template_id == tpl_id,
                IntegrationSubscription.holder_id == 2))).scalars().one()

    async def test_late_result_after_recovery_discarded(self, client):
        """UPC 3B 改形:回收不再直接写终态 —— 墙钟登记协作取消后执行
        保持非终态,worker 消费实际结束写入终态(本测试直接驱动终态事务,
        断言收口后订阅回 idle、outbox 行同事务清理)。"""
        from app.models.execution import ExecutionJob
        from app.models.execution_runtime import IntegrationCancellationOutbox
        from app.services import integration_dispatch as _idp
        sub_id = await self._seed(running_since=datetime(2026, 1, 1,
                                                          tzinfo=UTC))
        async with db_module.SessionLocal() as s:
            tpl_row = (await s.execute(sa.select(IntegrationTask)
                .where(IntegrationTask.name == "租约"))).scalar_one()
            from app.models.project import Project as _Proj
            tpl_proj = (await s.get(_Proj, tpl_row.project_id)
                        if tpl_row.project_id is not None else None)
            s.add(Execution(
                status="running", source_type="integration_subscription",
                source_id=str(sub_id),
                subscription_id=sub_id, template_id=tpl_row.id,
                template_revision=1, principal_id_snapshot=2,
                project_id_snapshot=tpl_row.project_id,
                project_uid_snapshot=(tpl_proj.project_uid
                                      if tpl_proj is not None else None),
                source_revision="tpl:1:fp:seeded-fp",
                dispatch_state="accepted", launch_id="late-launch",
                executor_instance_id=1, executor_instance_epoch=1,
                executor_run_id="late-run",
                accepted_at=datetime(2026, 1, 1, tzinfo=UTC),
                total_runs=1))
            await s.flush()
            ex_id = (await s.execute(sa.select(Execution.id).order_by(
                Execution.id.desc()))).scalars().first()
            s.add(ExecutionJob(
                execution_id=ex_id, kind="integration", status="queued",
                payload={"execution_id": ex_id, "subscription_id": sub_id}))
            await s.commit()
        async with db_module.SessionLocal() as db:
            n = await _idp.sweep_wall_clock(db)
        assert n == 1
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            assert ex.status == "running"       # 登记取消 ≠ 写终态
        # worker 消费实际结束:终态事务收口(取消位 + outbox 同事务清理)
        moved = await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=None,
            credential="epoch_invalidated",
            run_status="channel", error="按 interrupted 收口")
        assert moved == "moved"
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            inst = await s.get(IntegrationSubscription, sub_id)
            assert ex.status == "failed"
            assert inst.state == "idle"         # 订阅不再卡 running
            rows = (await s.execute(sa.select(
                IntegrationCancellationOutbox).where(
                IntegrationCancellationOutbox.execution_id == ex_id))
            ).scalars().all()
            assert rows == []                    # 收口同事务清理 outbox

    async def test_late_result_after_reclaim_discarded(self, client):
        """回收后新一轮已认领(新令牌)→ 旧令牌的结果丢弃,新运行不被
        覆写、不被按停。

        活路径:旧 worker(attempts=1)失联 → 周期 sweep 回队 → 新 worker
        认领(attempts=2)。旧 worker 迟到的结果经终态事务
        ``finalize_execution`` 的 attempt 围栏失配 → ``lost_attempt``:
        订阅行整列零改动(照跑)、执行不被收口、不通知;新令牌匹配的
        收口照常放行。"""
        from app.services import integration_dispatch as _idp

        from tests.test_cleanup_s13_finish_semantics import (
            execution_of,
            expire_lease_and_reclaim,
            integration_notifications,
            subscription_row,
        )
        from tests.test_upc_m3_dispatch_3b import _claim_job, _claim_manual
        inst_id = await self._seed(state="idle", running_since=None)
        # 旧一轮:认领 + worker 取走任务行
        ex_id = await _claim_manual(inst_id)
        old_job = await _claim_job()
        # 回收 + 新一轮认领:租约过期 → sweep 回队 → 新 worker 取走
        new_job = await expire_lease_and_reclaim(ex_id)
        assert (new_job["id"], new_job["attempts"]) == (
            old_job["id"], old_job["attempts"] + 1)
        before = await subscription_row(inst_id)
        notes_before = await integration_notifications(2)

        # 旧令牌的迟到结果:围栏失配 → 丢弃
        res = await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=old_job["attempts"],
            run_status="ok", error="")
        assert res == "lost_attempt"
        assert await subscription_row(inst_id) == before    # 零字段改动
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "running"        # 新一轮照跑
            assert inst.run_status == "ok"
        assert (await execution_of(ex_id)).status in ("queued", "running")
        assert await integration_notifications(2) == notes_before

        # 新令牌匹配 → 新一轮照常收口
        res = await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=new_job["attempts"],
            run_status="ok", error="")
        assert res == "moved"
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "idle" and inst.run_status == "ok"

    async def test_late_consent_pause_discarded(self, client, monkeypatch):
        """迟到的同意闸暂停不把新一轮运行按停(v3 覆盖面定案:同意闸
        暂停同走围栏判定)。

        活路径:同意闸在解析段(``parse_execution_context`` 抛
        ParseFailure),暂停由任务体经终态事务写入 —— 同受 attempt 围栏。
        旧 worker 在新一轮认领之后才解析到「模板已变更」,迟到的
        template_changed 暂停 ``lost_attempt``:零写入、不通知;新一轮
        (令牌匹配)解析同一道闸则暂停生效。"""
        from app.services import integration_dispatch as _idp

        from tests.test_cleanup_s13_finish_semantics import (
            bump_template_revision,
            expire_lease_and_reclaim,
            integration_notifications,
            no_workers,
            seed_runnable,
            subscription_row,
            uid_of,
        )
        from tests.test_upc_m3_dispatch_3b import _claim_job, _claim_manual
        await register_and_login(client, "n2_lcp", "pw123456")
        owner = await uid_of("n2_lcp")
        tpl_id, inst_id, _pid = await seed_runnable("n2lcp", owner=owner)
        no_workers(monkeypatch)
        ex_id = await _claim_manual(inst_id)
        old_job = await _claim_job()
        # 认领后内容变更(模板版本推进):此后解析会命中同意闸
        await bump_template_revision(tpl_id)
        new_job = await expire_lease_and_reclaim(ex_id)
        before = await subscription_row(inst_id)
        notes_before = await integration_notifications(owner)

        # 旧 worker 迟到的解析:同意闸命中,暂停写入被围栏丢弃
        await _idp.run_integration_job(old_job)
        assert await subscription_row(inst_id) == before    # 零字段改动
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "running"
            assert not inst.paused_reason   # 列默认空串,未被迟到暂停写入
        assert await integration_notifications(owner) == notes_before

        # 对照:新一轮(令牌匹配)解析同一道闸 → 暂停生效、通知到达
        await _idp.run_integration_job(new_job)
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "paused"
            assert inst.paused_reason == "template_changed"
        added = [n for n in await integration_notifications(owner)
                 if n not in notes_before]
        assert any("需要重新确认" in title for title, _body in added), added

    async def test_matching_lease_finishes_normally(self, client, monkeypatch):
        """令牌匹配 → 正常收口(守卫不误伤正常路径):worker 持有效认领
        驱动任务体跑完 —— 解析、冻结、签发、握手、消费、终态事务全放行。"""
        from tests.test_cleanup_s13_finish_semantics import (
            claim_and_drive,
            execution_of,
            fake_executor,
            finished_pass,
            seed_runnable,
            uid_of,
        )
        await register_and_login(client, "n2_ok", "pw123456")
        owner = await uid_of("n2_ok")
        _tpl_id, inst_id, _pid = await seed_runnable("n2ok", owner=owner)
        await fake_executor(monkeypatch, finished_pass())
        ex_id, job = await claim_and_drive(inst_id)
        assert job["attempts"] == 1
        assert (await execution_of(ex_id)).status == "done"
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "idle" and inst.run_status == "ok"

    async def test_scheduler_claim_passes_lease(self, client, monkeypatch):
        """UPC 3B 改形:调度认领走认领事务 —— _claim_due 返回
        (订阅 id, execution_id),同事务建 queued Execution 与 queued 任务
        (kind=integration);scheduler_tick 不再 _spawn 直调,执行由
        Integration worker 池经队列驱动。"""
        from app.models.execution import ExecutionJob
        inst_id = await self._seed(state="idle", running_since=None)
        out = await ir.scheduler_tick()
        assert out["claimed"], "调度应认领到期实例"
        sub_id, exec_id = out["claimed"][0]
        assert sub_id == inst_id
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.state == "running"
            assert inst.running_since is not None
            ex = await s.get(Execution, exec_id)
            assert ex is not None
            assert ex.source_type == "integration_subscription"
            assert ex.dispatch_state == "pending"
            assert ex.launch_id is None
            assert ex.subscription_id == inst_id
            job = (await s.execute(sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == exec_id))).scalar_one()
            assert job.kind == "integration"
            assert job.status == "queued"
            assert job.payload["subscription_id"] == inst_id
