"""C11(P3-01):执行队列语义 — 认领/租约/取消位/孤儿回收/重启恢复。

进程内注册表退役后的权威行为面；多 worker 不重复执行由
SKIP LOCKED(PG)保证,SQLite 测试链验证状态机本身。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.execution import Execution, ExecutionJob
from app.services import execution_queue as eq

from .execution_seed import mk_execution


async def _seed_exec(owner_id: int, status: str = "queued") -> int:

    async with db_module.SessionLocal() as s:
        # 2-5(2026-10-13):PG 强制 FK —— owner 用户与 job 的 execution
        # 行都必须真实存在(SQLite 默认不强制,此前裸 id 一直假绿)。
        from tests.helpers import ensure_fk_users
        await ensure_fk_users(s, owner_id)
        ex = mk_execution(scenario_id="sc-q", owner_id=owner_id, status=status,
                       total_runs=1, config_json={})
        s.add(ex)
        await s.commit()
        return ex.id


async def _seed_job(execution_id: int, *, status: str = "queued",
                    attempts: int = 0, cancel: bool = False,
                    heartbeat=None, payload: dict | None = None,
                    with_exec: bool = True) -> int:
    if with_exec:
        # PG:execution_jobs.execution_id 外键 —— 先确保对应行存在
        # (已由 _seed_exec 建过则跳过)
        from sqlalchemy import select as _sel
        async with db_module.SessionLocal() as s:
            exists = (await s.execute(
                _sel(Execution.id).where(Execution.id == execution_id))
            ).scalar_one_or_none()
        if exists is None:
            from tests.helpers import ensure_fk_users
            async with db_module.SessionLocal() as s:
                await ensure_fk_users(s, 1)
                s.add(mk_execution(scenario_id="sc-q", owner_id=1,
                                id=execution_id, status="running",
                                total_runs=1, config_json={}))
                await s.commit()
    return await _seed_job_orig(execution_id, status=status, attempts=attempts,
                                cancel=cancel, heartbeat=heartbeat,
                                payload=payload)


async def _seed_job_orig(execution_id: int, *, status: str = "queued",
                         attempts: int = 0, cancel: bool = False,
                         heartbeat=None, payload: dict | None = None) -> int:
    async with db_module.SessionLocal() as s:
        job = ExecutionJob(execution_id=execution_id, status=status,
                           kind="cases", attempts=attempts,
                           cancel_requested=cancel,
                           payload=payload or {"kind": "cases", "args": {}})
        s.add(job)
        await s.commit()
        return job.id


async def test_enqueue_claim_lifecycle(client):
    await _seed_job(1, with_exec=True)   # PG:FK 需 executions 行(占位)
    from sqlalchemy import delete as _del
    async with db_module.SessionLocal() as s:
        await s.execute(_del(ExecutionJob).where(ExecutionJob.execution_id == 1))
        await s.commit()
    async with db_module.SessionLocal() as s:
        await eq.enqueue(s, 1, kind="cases",
                         payload={"kind": "cases", "args": {"n_runs": 3}})
        await s.commit()

        job = await eq.claim_next(s)
        assert job is not None
        assert job["execution_id"] == 1
        assert job["payload"]["args"]["n_runs"] == 3   # JSON 往返安全
        await s.commit()

        # 认领即 running + attempts+1;再认领无货(唯一 queued 已被占)
        assert await eq.claim_next(s) is None

        await eq.finish(s, job["id"], "done")
        await s.commit()
        assert await eq.claim_next(s) is None


async def test_claim_does_not_touch_running_or_done(client):
    """仅 queued 可认领(running/done/canceled 均不出货)。"""
    e1 = await _seed_exec(1, status="running")
    await _seed_job(e1, status="running", attempts=1)
    e2 = await _seed_exec(1, status="done")
    await _seed_job(e2, status="done", attempts=1)
    async with db_module.SessionLocal() as s:
        assert await eq.claim_next(s) is None


async def test_cancel_bit_and_hint(client):
    eid = await _seed_exec(1, status="running")
    await _seed_job(eid, status="running", attempts=1)
    async with db_module.SessionLocal() as s:
        assert await eq.request_cancel(s, eid) is True
        await s.commit()
        assert await eq.is_cancel_requested(s, eid) is True
        eq._cancel_hint.discard(eid)          # 退 hint 后 DB 位仍权威
        assert await eq.is_cancel_requested(s, eid) is True

        # 终态 job 不可取消
        job_id = (await s.execute(
            __import__("sqlalchemy").select(ExecutionJob.id)
            .where(ExecutionJob.execution_id == eid))).scalar_one()
        await eq.finish(s, job_id, "done")
        await s.commit()
        eq._cancel_hint.discard(eid)
        assert await eq.request_cancel(s, eid) is False


async def test_sweep_stale_requeues_under_attempts_cap(client):
    """租约过期的 running 孤儿:attempts 未超上限 → 回队重跑。"""
    eid = await _seed_exec(1, status="running")
    jid = await _seed_job(eid, status="running", attempts=1,
                          heartbeat=None)      # 无心跳 = 孤儿
    async with db_module.SessionLocal() as s:
        n = await eq.sweep_stale(s)
        await s.commit()
        assert n == 1
        job = await s.get(ExecutionJob, jid)
        assert job.status == "queued" and job.claimed_by is None


async def test_sweep_stale_fails_at_attempts_cap(client):
    eid = await _seed_exec(1, status="running")
    jid = await _seed_job(eid, status="running",
                          attempts=eq.MAX_ATTEMPTS)
    async with db_module.SessionLocal() as s:
        assert await eq.sweep_stale(s) == 1
        await s.commit()
        job = await s.get(ExecutionJob, jid)
        assert job.status == "failed"


async def test_finish_lands_only_on_own_claim(client):
    """finish 带 running(与 attempt)条件:迟到的收尾不碰已回队、或已被
    新 attempt 认领的任务行;本次认领自己的收尾照常。"""
    eid = await _seed_exec(1, status="running")
    jid = await _seed_job(eid)

    async def _job_state(s) -> tuple[str, int]:
        s.expire_all()
        job = await s.get(ExecutionJob, jid)
        return job.status, job.attempts

    async with db_module.SessionLocal() as s:
        first = await eq.claim_next(s)
        assert first["id"] == jid and first["attempts"] == 1
        await s.commit()

        # 任务已被 sweep 回队:旧 attempt 迟到的收尾落空,仍是 queued
        assert await eq.release(s, jid, attempts=1) is True
        await s.commit()
        assert await eq.finish(s, jid, "done") is False
        await s.commit()
        assert await _job_state(s) == ("queued", 1)

        # 已被新 attempt 认领:旧 attempt 的收尾不把它标成完成
        second = await eq.claim_next(s)
        assert second["attempts"] == 2
        await s.commit()
        assert await eq.finish(s, jid, "done", attempts=1) is False
        await s.commit()
        assert await _job_state(s) == ("running", 2)

        # 本次认领自己的收尾照常落库;已终态的行不再被改写
        assert await eq.finish(s, jid, "done", attempts=2) is True
        await s.commit()
        assert await _job_state(s) == ("done", 2)
        assert await eq.finish(s, jid, "failed", attempts=2) is False


async def test_startup_recovery_keeps_queued_and_fails_jobless(client, monkeypatch):
    """重启恢复:queued 任务继续执行(job 留存);无 job 的僵尸执行收口 failed。"""
    from app.services import run_dispatcher as rd

    e_live = await _seed_exec(1, status="queued")
    await _seed_job(e_live, status="queued")
    e_zombie = await _seed_exec(1, status="running")   # 无 job(0009 前遗留)

    stale, _ = await rd.startup_recovery()
    assert stale >= 1
    async with db_module.SessionLocal() as s:
        live = await s.get(Execution, e_live)
        zombie = await s.get(Execution, e_zombie)
        assert live.status == "queued"          # 排队任务不受影响
        assert zombie.status == "failed"
        cfg = zombie.config_json or {}
        assert cfg.get("reconciled", {}).get("reason") == \
            "backend restarted mid-dispatch"
