"""P1-05(第八轮评审):异常重启后任务不再长期卡 Running。

修前的缺口(评审 §3.3):旧进程异常退出、新进程在租约到期前起来 ——
启动 sweep 扫不到(租约未过期),周期 sweep 只扫 Integration,对账对
running job 让位(``if job_status in ("queued","running"): continue``)。
cases/graph 的 job 与执行行**永久卡 running**,suite 防重也随之 409 死锁
(无人持有、无法认领、只能等下次重启)。

修后契约(近期方案,单进程约束):
* 启动时登记仍在租约内的旧 running job → 延迟复查任务在「最后心跳 +
  双倍租约」后回收(仍 running 且心跳/attempt 没变 = 无新认领);
* 周期对账(P1-05 收口空缺):running 且 claimed_by 非本进程、心跳过期
  超双倍租约 → 回队或 attempts 耗尽失败,执行行随 job 终态收口;
* 正常心跳的任务不会被误回收(claimed_by 是本进程、心跳恒新)。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core import db as db_module
from app.models.execution import Execution, ExecutionJob
from app.services import execution_queue as eq
from app.services import run_dispatcher as rd

from .test_execution_queue import _seed_exec


async def _seed_dead_job(
    *, attempts: int = 1, heartbeat_age_s: float = 400.0,
    claimed_by: str = "oldhost:9999:deadbeef",
) -> tuple[int, int]:
    """造一个「旧进程遗留」形态的 job:running、心跳已久、claimed_by
    非本进程。返回 (execution_id, job_id)。"""
    ex_id = await _seed_exec(1, status="running")
    hb = (datetime.now(UTC)
          - timedelta(seconds=heartbeat_age_s))
    async with db_module.SessionLocal() as s:
        s.add(ExecutionJob(
            execution_id=ex_id, kind="cases", status="running",
            attempts=attempts, claimed_by=claimed_by,
            claimed_at=hb, heartbeat_at=hb,
            payload={"kind": "cases", "args": {}}))
        await s.commit()
        jid = (await s.execute(
            __import__("sqlalchemy").select(
                ExecutionJob.id).where(
                ExecutionJob.execution_id == ex_id))).scalar_one()
    return ex_id, jid


async def _nowait(_s: float) -> None:
    """测试注入的零等待 sleep(真实等待是「心跳 + 双倍租约」,测试直接
    驱动复查逻辑,不睡墙钟)。"""
    return


async def test_delayed_recheck_requeues_dead_job(client):
    """延迟复查:无人持有的过期 running job → 回队(attempts 未达上限)。"""
    from sqlalchemy import select as _sel
    _ex_id, jid = await _seed_dead_job(attempts=1, heartbeat_age_s=400.0)
    # 直接驱动 _delayed_recheck_job:心跳观察值 = 库里的旧值
    async with db_module.SessionLocal() as s:
        hb = (await s.execute(
            _sel(ExecutionJob.heartbeat_at).where(
                ExecutionJob.id == jid))).scalar_one()
        att = (await s.execute(
            _sel(ExecutionJob.attempts).where(
                ExecutionJob.id == jid))).scalar_one()
    await rd._delayed_recheck_job(jid, att, hb, _sleep=_nowait)
    async with db_module.SessionLocal() as s:
        row = (await s.execute(
            _sel(ExecutionJob.status, ExecutionJob.claimed_by).where(
                ExecutionJob.id == jid))).first()
    assert row[0] == "queued", "死任务应回队(修前永久 running)"
    assert row[1] is None


async def test_delayed_recheck_fails_at_attempts_cap(client):
    """延迟复查:attempts 已达上限 → 失败收口(不无限回队)。"""
    from sqlalchemy import select as _sel
    _ex_id, jid = await _seed_dead_job(
        attempts=eq.MAX_ATTEMPTS, heartbeat_age_s=400.0)
    async with db_module.SessionLocal() as s:
        hb = (await s.execute(
            _sel(ExecutionJob.heartbeat_at).where(
                ExecutionJob.id == jid))).scalar_one()
    await rd._delayed_recheck_job(
        jid, eq.MAX_ATTEMPTS, hb, _sleep=_nowait)
    async with db_module.SessionLocal() as s:
        st = (await s.execute(
            _sel(ExecutionJob.status).where(
                ExecutionJob.id == jid))).scalar_one()
    assert st == "failed"


async def test_delayed_recheck_ignores_renewed_job(client):
    """正常心跳的任务不回收:复查时心跳已续(观察值 ≠ 当前值)→ 不动。"""
    from sqlalchemy import select as _sel
    _ex_id, jid = await _seed_dead_job(attempts=1, heartbeat_age_s=0.5)
    fresh = datetime.now(UTC)
    async with db_module.SessionLocal() as s:
        # 新 worker 认领(attempt+1)并续了心跳 —— 观察值是更早的旧值
        await s.execute(__import__("sqlalchemy").update(
            ExecutionJob).where(ExecutionJob.id == jid).values(
            attempts=2, heartbeat_at=fresh,
            claimed_by=eq.WORKER_ID))
        await s.commit()
    # 用「观察到的旧心跳」复查 → 当前心跳已变 → 不碰
    await rd._delayed_recheck_job(
        jid, 1, fresh - timedelta(seconds=60), _sleep=_nowait)
    async with db_module.SessionLocal() as s:
        row = (await s.execute(
            _sel(ExecutionJob.status, ExecutionJob.attempts).where(
                ExecutionJob.id == jid))).first()
    assert row == ("running", 2), "有新认领/续租的任务不得被回收"


async def test_periodic_reconcile_reclaims_dead_running_job(client):
    """周期对账收口空缺:claimed_by 非本进程 + 心跳过期超双倍租约的
    running job → 回队 + 执行行不再被 409 死锁路径持有。"""
    from sqlalchemy import select as _sel
    # 执行行 created_at 早于宽限期(周期模式只收宽限期外的单)
    _ex_id, jid = await _seed_dead_job(
        attempts=1, heartbeat_age_s=2000.0)
    async with db_module.SessionLocal() as s:
        from sqlalchemy import update as _upd
        await s.execute(_upd(Execution).where(
            Execution.id == _ex_id).values(
            created_at=datetime.now(UTC) - timedelta(hours=1)))
        await s.commit()
    await rd.reconcile_stale_executions(
        rd._session_factory, periodic=True)
    async with db_module.SessionLocal() as s:
        st = (await s.execute(
            _sel(ExecutionJob.status).where(
                ExecutionJob.id == jid))).scalar_one()
    assert st == "queued", "周期对账应回收无人持有的死任务(P1-05)"
    # 回队后执行行 job_status=queued → 对账 continue(留给新认领)


async def test_periodic_reconcile_skips_own_and_fresh_jobs(client):
    """本进程持有 / 心跳未过期的任务不在对账回收面。"""
    from sqlalchemy import select as _sel
    _ex_id, jid = await _seed_dead_job(attempts=1, heartbeat_age_s=5.0)
    async with db_module.SessionLocal() as s:
        await s.execute(__import__("sqlalchemy").update(
            ExecutionJob).where(ExecutionJob.id == jid).values(
            claimed_by=eq.WORKER_ID, heartbeat_at=datetime.now(UTC)))
        await s.commit()
    await rd.reconcile_stale_executions(rd._session_factory, periodic=True)
    async with db_module.SessionLocal() as s:
        st = (await s.execute(
            _sel(ExecutionJob.status).where(
                ExecutionJob.id == jid))).scalar_one()
    assert st == "running", "本进程持有的任务不得被对账回收"
