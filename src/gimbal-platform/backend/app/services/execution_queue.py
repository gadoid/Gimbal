"""services/execution_queue.py — C11(P3-01)+ UPC 3B:执行任务持久化队列。

POST /api/runs 只入队;本模块的 worker 循环认领并驱动执行
(run_dispatcher 的 _fanout/_fanout_graph 是场景任务体;
integration_dispatch 是 Integration 任务体)。

多 worker 正确性:PG 上 ``FOR UPDATE SKIP LOCKED`` 认领——两个 worker
同抢一行时只有一个 UPDATE 成功;SQLite(测试链)无 SKIP LOCKED,退化为
普通子查询(单连接测试无并发抢占面)。

**UPC 3B 分池**:按 kind 分 worker 池——场景/graph 走 ``exec-worker-*``
(``EXEC_WORKERS``),Integration 任务长驻、必须排在独立池
``integration-worker-*``(``EXEC_INTEGRATION_WORKERS`` = 通道数),否则
一次订阅执行会占住唯一 worker 数小时。

**租约与心跳(3B)**:全部任务体周期心跳(租约/3),心跳 UPDATE 带
status 与本次认领的 attempt 条件——失配即停,旧 worker 迟到复活不给
新 attempt 续租;``sweep_stale`` 改为周期执行但**先只覆盖 Integration
任务**(场景任务的任务体与写面尚未比较 attempt,扩围前置见计划),回队
与失败 UPDATE 都带 status 与 heartbeat_at 条件,已续租或已完成的任务
不被改回队列重跑。带签发标记(launch_id)的 Integration 任务不因达
attempt 上限而失败:达上限后仍可回队,重认领只做按键判定与收口。

重启恢复:``queued`` 任务原样等待认领;``running`` 且租约过期的孤儿由
sweep_stale 回收。优雅关闭时 worker 释放当前任务(回队、attempts 不变)。

取消:``cancel_requested`` DB 位(ADR-0003 #23,无进程内集合);场景
worker 在行边界/任务起点收敛为 canceled 终态;Integration 任务**跳过**
启动前取消检查——带取消位回队的任务由任务体按恢复窗口处理,先按键
对账再收口,不得在按键判定前被置终态。

ExecutionJob.status 写入点全量(本模块内,别处零写入;新增写入点须回
此登记):enqueue(建行 queued) / claim_next(running) / finish(done|
failed|canceled;带 running 与本次认领 attempt 条件) / release(worker
优雅关闭回队 queued) / sweep_stale(回队)。执行行的终态写入一律经 run_dispatcher 的终态迁移内核
(transition_execution 及其收口门),不经本模块。
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text, update

from ..core.config import settings
from ..models.execution import ExecutionJob

logger = logging.getLogger(__name__)

WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"

# 运行中租约(秒):heartbeat 周期 = 租约/3;超过租约未续 = 孤儿
LEASE_SEC = float(getattr(settings, "EXEC_JOB_LEASE_SEC", 120.0))
# 认领次数上限(含首次):孤儿回收超过即失败收口
# (Integration 带签发标记的任务不适用,见模块 docstring)
MAX_ATTEMPTS = int(getattr(settings, "EXEC_JOB_MAX_ATTEMPTS", 2))

# 任务池划分(3B):场景/graph 一个池,integration 独立池
TASK_KINDS: tuple[str, ...] = ("cases", "graph")
INTEGRATION_KIND = "integration"

_workers: set[asyncio.Task] = set()
_stopping = False
# 本进程正在执行的任务 id 集(优雅关闭/测试 teardown 的「在途」观测面)
_busy: set[int] = set()
# 取消快速通道(advisory cache):权威在 DB 位;同进程写入即时可见
# (路由与 worker 同进程的开发/测试拓扑下消除 0.5s 轮询延迟——
# 快执行会在轮询节拍前自然跑完)。fanout teardown 出清。
_cancel_hint: set[int] = set()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ─── 入队 / 认领 / 终态 ────────────────────────────────────────

async def enqueue(db, execution_id: int, *, kind: str, payload: dict,
                  commit: bool = True) -> None:
    """入队(默认自决提交 —— 与 _create_execution 的旧口径同款;失败整个
    请求 500,不留「有执行无任务」的半态)。

    P1-06(第八轮评审):dispatch_run / suite 编排发起传 ``commit=False``
    —— 建行方(_create_execution)同款 flush 不提交,Execution+快照+Job
    由调用方在 enqueue 之后一次 commit 拼成**同一事务**:Job 插入失败 /
    序列化失败 / 提交失败时整体回滚,执行行不再孤立落库。聚合逐成员
    派发保持每成员自决(一个成员失败不撤销已提交成员)。"""
    db.add(ExecutionJob(execution_id=execution_id, kind=kind,
                        status="queued", payload=payload))
    if commit:
        await db.commit()
    else:
        await db.flush()


async def claim_next(db, kinds: Sequence[str] = TASK_KINDS) -> Optional[dict]:
    """认领下一个 queued 任务(attempts+1、租约起点);无任务返回 None。

    ``kinds`` 是池过滤(3B 分池):场景池传 :data:`TASK_KINDS`,
    Integration 池传 ``("integration",)``。PG 用 FOR UPDATE SKIP LOCKED
    (并发安全);SQLite 无该语法。返回 job 的 dict 快照
    (id/execution_id/kind/payload/attempts)。
    """
    bind = db.get_bind()
    dialect = bind.dialect.name
    skip = "FOR UPDATE SKIP LOCKED" if dialect == "postgresql" else ""
    kind_filter = ""
    if kinds:
        names = ",".join(f"'{k.replace(chr(39), '')}'" for k in kinds)
        kind_filter = f"AND kind IN ({names})"
    stmt = text(f"""
        UPDATE execution_jobs
           SET status = 'running',
               claimed_by = :worker,
               claimed_at = :now,
               heartbeat_at = :now,
               attempts = attempts + 1
         WHERE id = (
               SELECT id FROM execution_jobs
                WHERE status = 'queued'
                {kind_filter}
                ORDER BY id
                LIMIT 1
               {skip}
         )
        RETURNING id, execution_id, kind, payload, attempts
    """)
    row = (await db.execute(stmt, {"worker": WORKER_ID, "now": _utcnow()})).first()
    if row is None:
        return None
    payload = row[3]
    if isinstance(payload, str):   # SQLite:原生 RETURNING 绕过 JSON 类型解析
        import json as _json
        payload = _json.loads(payload)
    return {"id": row[0], "execution_id": row[1], "kind": row[2],
            "payload": payload or {}, "attempts": row[4]}


async def heartbeat(db, job_id: int, attempts: int) -> bool:
    """周期心跳(3B 改形):带 status 与本次认领的 attempt 条件。

    旧实现无条件更新并改写 ``claimed_by``,WORKER_ID 是进程级、分不出
    新旧 attempt,旧 worker 迟到复活会给新 attempt 续租。现在条件失配
    即返回 False,心跳循环随之停止。
    """
    res = await db.execute(
        update(ExecutionJob)
        .where(ExecutionJob.id == job_id,
               ExecutionJob.status == "running",
               ExecutionJob.attempts == attempts)
        .values(heartbeat_at=_utcnow()))
    return bool(res.rowcount)


async def finish(db, job_id: int, status: str,
                 last_error: str | None = None,
                 *, attempts: int | None = None) -> bool:
    """任务终态落库,返回是否改到了行。

    条件是 ``status='running'``;给出 ``attempts`` 时再要求仍是本次认领
    的 attempt(与 heartbeat / release / sweep_stale 同口径)。任务体返回
    到这句收尾之间有窗口:事件循环被任务体卡过租约的任务已被 sweep
    回队、另一 worker 认领重跑,此时按 id 无条件更新会把在跑的新
    attempt 标成完成(它之后崩溃就再没人回队),或把已回队的行改回终态
    (再无人认领)。迟到的收尾落空才是对的。
    """
    stmt = update(ExecutionJob).where(
        ExecutionJob.id == job_id,
        ExecutionJob.status == "running")
    if attempts is not None:
        stmt = stmt.where(ExecutionJob.attempts == attempts)
    res = await db.execute(stmt.values(
        status=status, heartbeat_at=_utcnow(), last_error=last_error))
    return bool(res.rowcount)


async def release(db, job_id: int, *, reason: str = "",
                  attempts: int | None = None) -> bool:
    """释放回队(优雅关闭/取消未启动):attempts 不变,清租约。

    3B:UPDATE 带 status='running'(与 attempts,若给出)条件 ——
    迟到的 release 不得把已终态或已被新 attempt 认领的任务行改回队列。
    """
    stmt = update(ExecutionJob).where(
        ExecutionJob.id == job_id,
        ExecutionJob.status == "running").values(
        status="queued", claimed_by=None, claimed_at=None,
        heartbeat_at=None, last_error=reason or None)
    if attempts is not None:
        stmt = stmt.where(ExecutionJob.attempts == attempts)
    res = await db.execute(stmt)
    return bool(res.rowcount)


# ─── 取消(DB 位)─────────────────────────────────────────────

async def request_cancel(db, execution_id: int) -> bool:
    """标记取消请求(DB 权威位 + 本进程 advisory 快速通道)。

    返回是否存在可取消的任务(queued/running)。
    """
    res = await db.execute(
        update(ExecutionJob)
        .where(ExecutionJob.execution_id == execution_id,
               ExecutionJob.status.in_(("queued", "running")))
        .values(cancel_requested=True))
    _cancel_hint.add(execution_id)
    return bool(res.rowcount)


async def is_cancel_requested(db, execution_id: int) -> bool:
    if execution_id in _cancel_hint:
        return True   # 本进程快速通道(权威位的镜像;fanout teardown 出清)
    row = await db.execute(
        text("SELECT cancel_requested FROM execution_jobs "
             "WHERE execution_id = :eid"),
        {"eid": execution_id})
    return bool(row.scalar())


def withdraw_cancel_hint(execution_id: int) -> None:
    """撤回一次没有提交成真的取消提示(镜像位随权威位一起回滚)。

    :func:`request_cancel` 先写快速通道,权威位随后由调用方的事务落库;
    事务回滚时权威位消失,提示却留在进程里 —— 同一进程里的在飞执行会被
    误取消。在**自己的事务里**置取消位、而事务最终没提交的调用方,回滚
    之后对那批执行逐个调这里(统一取消入口自带提交,用不到)。"""
    _cancel_hint.discard(execution_id)


def clear_cancel_hints() -> None:
    """清空本进程取消快速通道(测试隔离用)。

    TRUNCATE RESTART IDENTITY 后执行 id 复用,残留提示会把下一测的
    同号执行误判为已取消(worker 启动前取消检查即命中)—— 与
    ``_row_states`` 的跨测串味同类,逐测收尾清空。
    """
    _cancel_hint.clear()


# ─── 孤儿回收 / 启动恢复 ──────────────────────────────────────

async def sweep_stale(db, kinds: Sequence[str] | None = None) -> int:
    """租约过期的 running 孤儿回收(3B 改形)。

    ``kinds=None`` 全量(启动期,沿用场景任务「租约只在启动时判定」的
    约定);周期调用只传 ``("integration",)``(场景任务的写面尚未按
    attempt 围栏,扩围前置见计划)。

    回队与失败 UPDATE 都带 status 与观察到的 heartbeat_at 条件:周期
    执行后遇到数据库抖动或事件循环停顿,已续租或已完成的任务不被改回
    队列重跑。Integration 任务(带签发标记与否)一律回队、不因达
    attempt 上限而失败 —— 带签发标记的达上限后重认领只做按键判定与
    收口,不计上限;无签发标记的达上限由任务体在认领内收口。
    """
    cutoff = _utcnow() - timedelta(seconds=LEASE_SEC)
    kind_filter = ""
    if kinds is not None:
        if not kinds:
            return 0
        names = ",".join(f"'{k.replace(chr(39), '')}'" for k in kinds)
        kind_filter = f"AND kind IN ({names})"
    stale = (await db.execute(
        text("SELECT id, execution_id, attempts, kind, heartbeat_at "
             "FROM execution_jobs "
             f"WHERE status = 'running' {kind_filter} "
             "AND (heartbeat_at IS NULL OR heartbeat_at < :cutoff)"),
        {"cutoff": cutoff})).all()
    processed = 0
    for jid, eid, attempts, kind, observed_hb in stale:
        if kind == INTEGRATION_KIND:
            # 一律回队(条件:仍 running 且心跳仍是观察到的过期值)
            res = await db.execute(
                text("UPDATE execution_jobs SET status='queued', "
                     "claimed_by=NULL, claimed_at=NULL, heartbeat_at=NULL, "
                     "last_error='lease expired; requeued' "
                     "WHERE id = :id AND status = 'running' "
                     "AND heartbeat_at IS NOT DISTINCT FROM :hb"),
                {"id": jid, "hb": observed_hb})
            processed += bool(res.rowcount)
            continue
        if attempts < MAX_ATTEMPTS:
            res = await db.execute(
                text("UPDATE execution_jobs SET status='queued', "
                     "claimed_by=NULL, claimed_at=NULL, heartbeat_at=NULL, "
                     "last_error='lease expired; requeued' "
                     "WHERE id = :id AND status = 'running' "
                     "AND heartbeat_at IS NOT DISTINCT FROM :hb"),
                {"id": jid, "hb": observed_hb})
        else:
            res = await db.execute(
                update(ExecutionJob).where(
                    ExecutionJob.id == jid,
                    ExecutionJob.status == "running",
                    ExecutionJob.heartbeat_at == observed_hb)
                .values(status="failed",
                        last_error="lease expired; attempts exhausted"))
        processed += bool(res.rowcount)
    return processed


# ─── worker 循环 ─────────────────────────────────────────────

async def _heartbeat_loop(job_id: int, attempts: int) -> None:
    """任务体周期心跳(租约/3);条件失配即停(新 attempt 已接管)。"""
    from ..core import db as db_module
    period = max(5.0, LEASE_SEC / 3.0)
    while True:
        await asyncio.sleep(period)
        try:
            async with db_module.SessionLocal() as session:
                ok = await heartbeat(session, job_id, attempts)
                await session.commit()
            if not ok:
                logger.info("execution_queue: job %s 心跳条件失配(attempt "
                            "%s),停止心跳", job_id, attempts)
                return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.debug("execution_queue: 心跳单拍写失败(库抖动),下一拍重试")
            # 真失联由 sweep 处置


async def _execute_job(job: dict) -> None:
    """任务体分派(延迟导入避免与 run_dispatcher 循环依赖)。"""
    from ..core import db as db_module
    from . import run_dispatcher

    integration = job["kind"] == INTEGRATION_KIND
    async with db_module.SessionLocal() as session:
        await heartbeat(session, job["id"], job["attempts"])
        await session.commit()
    _busy.add(job["id"])
    hb_task = asyncio.create_task(_heartbeat_loop(job["id"], job["attempts"]))
    try:
        await run_dispatcher.run_job_from_payload(job)
        if not integration:
            # Integration 任务不做任务体之后的收尾:任务行状态只由任务
            # 体的收口事务或 release 决定(任务体刚回队的行不许被改成
            # done —— 恢复窗口的 worker 还要按它续接)。
            async with db_module.SessionLocal() as session:
                await finish(session, job["id"], "done",
                             attempts=job["attempts"])
                await session.commit()
    except asyncio.CancelledError:
        # 优雅关闭:当前任务回队(行边界已执行的行保持终态,
        # 重跑从头再来——与"重启后排队任务继续执行"同一口径)
        async with db_module.SessionLocal() as session:
            await release(session, job["id"], reason="worker shutdown",
                          attempts=job["attempts"])
            await session.commit()
        raise
    except Exception as exc:
        if integration:
            logger.exception("execution_queue: integration job %s failed",
                             job["id"])
            # Integration 任务体自己收口异常,不上抛到本兜底:首发前按
            # 原因经内核写 failed 并同事务写订阅状态,已签发且未登记
            # unknown_outcome 的回队交恢复窗口(见 integration_dispatch)。
        else:
            logger.exception("execution_queue: job %s failed", job["id"])
            async with db_module.SessionLocal() as session:
                await finish(session, job["id"], "failed",
                             last_error=str(exc)[:2000],
                             attempts=job["attempts"])
                await session.commit()
            # 任务体异常时执行行由任务体自身收口;此处兜底标 failed
            # (幂等守卫在 transition_execution 内:已终态的不再改、
            #   不重复通知 —— N2 归一)
            from . import run_dispatcher as rd
            await rd.finalize_execution_if_stuck(job["execution_id"], str(exc))
    finally:
        hb_task.cancel()
        _busy.discard(job["id"])


async def _worker_loop(idx: int, kinds: Sequence[str],
                       pool_name: str) -> None:
    from ..core import db as db_module
    logger.info("execution_queue: worker %s#%d started", pool_name, idx)
    try:
        while not _stopping:
            job = None
            try:
                async with db_module.SessionLocal() as session:
                    job = await claim_next(session, kinds)
                    await session.commit()
            except Exception:
                logger.exception("execution_queue: claim failed (worker %d)", idx)
                job = None
            if job is None:
                await asyncio.sleep(0.5)
                continue
            # 取消先于启动:场景任务直接 canceled 收口。Integration 任务
            # 跳过 —— 签发后带取消位回队的任务必须由任务体按恢复窗口
            # 按键对账之后才收口(现码只因 Integration 载荷没有 args 才
            # 落空,不能依赖)。
            if job["kind"] != INTEGRATION_KIND:
                try:
                    async with db_module.SessionLocal() as session:
                        cancelled = await is_cancel_requested(
                            session, job["execution_id"])
                    if cancelled:
                        from . import run_dispatcher as rd
                        await rd.finalize_canceled_before_start(job)
                        async with db_module.SessionLocal() as session:
                            await finish(session, job["id"], "canceled",
                                         attempts=job["attempts"])
                            await session.commit()
                        continue
                except Exception:
                    logger.exception("execution_queue: pre-start cancel check failed")
            await _execute_job(job)
    except asyncio.CancelledError:
        logger.info("execution_queue: worker %s#%d cancelled", pool_name, idx)
        raise


def _live_workers_on_loop(loop) -> set[asyncio.Task]:
    return {t for t in _workers
            if not t.done() and t.get_loop() is loop}


def start_workers(count: int | None = None) -> None:
    """启动两池 worker 循环(幂等;lifespan 与 dispatch 惰性 ensure 双入口)。

    跨事件循环清理:测试每用例新 loop,旧 loop 的任务在本 loop 复位
    (已 done 或 loop 已关的先出清,不跨 loop 复用 asyncio 任务)。
    Integration 池大小 = ``EXEC_INTEGRATION_WORKERS``(= 通道数):
    长驻任务与场景任务分池,总并发由池大小约束(3B 删除了进程内
    _inflight 计数,每条订阅至多一个非终态 Execution 由认领事务保证)。
    """
    global _stopping
    _stopping = False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    for t in list(_workers):
        if t.done() or t.get_loop() is not loop:
            _workers.discard(t)
    n_task = count if count is not None else int(
        getattr(settings, "EXEC_WORKERS", 1))
    n_int = int(getattr(settings, "EXEC_INTEGRATION_WORKERS", 2))

    def _spawn_pool(prefix: str, kinds: Sequence[str], n: int) -> None:
        for i in range(n):
            if any(t.get_name() == f"{prefix}-{i}" and not t.done()
                   for t in _workers):
                continue
            t = asyncio.create_task(_worker_loop(i, kinds, prefix),
                                     name=f"{prefix}-{i}")
            _workers.add(t)
            t.add_done_callback(_workers.discard)

    _spawn_pool("exec-worker", TASK_KINDS, n_task)
    _spawn_pool("integration-worker", (INTEGRATION_KIND,), n_int)


def ensure_workers() -> None:
    """dispatch 侧惰性入口:lifespan 未跑(如测试 ASGITransport 直连)
    时也能驱动队列。幂等。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _live_workers_on_loop(loop):
        return
    start_workers()


async def stop_workers(timeout_s: float = 15.0) -> int:
    """优雅停止:通知停止 → 等在飞任务收口(当前任务回队)→ 返回数。"""
    global _stopping
    _stopping = True
    tasks = list(_workers)
    if not tasks:
        return 0
    done, pending = await asyncio.wait(tasks, timeout=timeout_s)
    for t in pending:
        t.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    return len(done) + len(pending)


def reset_worker_state() -> None:
    """测试复位。"""
    global _stopping
    _stopping = False
    for t in list(_workers):
        t.cancel()
    _workers.clear()
    _busy.clear()
    _cancel_hint.clear()
