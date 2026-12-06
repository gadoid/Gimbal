"""队列收尾的迟到写入(清理终验时由一次偶发超时追出)。

worker 在任务体提交终态之后还有一句 finish(),原来按 id 无条件更新。
任务体返回到这句之间有窗口:窗口里任务被 sweep 回队、另一 worker 认领
重跑时,迟到的收尾会把在跑的新 attempt 标成终态(它之后崩溃就再没人
回队)。窗口放到 1 秒即可稳定复现 —— ``test_p35_rollout_fixes`` 的恢复
用例就是这样偶发超时的。本文件钉住四个调用点都把认领条件传到了
finish;条件本身在 ``test_execution_queue.py::test_finish_lands_only_on_own_claim``。
"""
from __future__ import annotations

import asyncio

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.execution import Execution, ExecutionJob
from app.services import execution_queue as eq
from app.services import integration_dispatch as idis

from tests.helpers import launch_ok, make_draft, register_and_login


@pytest.fixture
def racing_finish(monkeypatch) -> list[dict]:
    """收尾落库之前插进一次「sweep 回队 + 另一 worker 认领(attempt+1)」,
    并记下每个调用点传来的状态与 attempt。"""
    orig_finish = eq.finish
    seen: list[dict] = []

    async def _racing_finish(db, job_id, status, last_error=None, *,
                             attempts=None):
        seen.append({"status": status, "attempts": attempts})
        async with db_module.SessionLocal() as s2:
            await eq.release(s2, job_id)
            await s2.commit()
            other = await eq.claim_next(s2)
            await s2.commit()
        seen[-1]["other_attempts"] = other["attempts"] if other else None
        return await orig_finish(db, job_id, status, last_error,
                                 attempts=attempts)

    monkeypatch.setattr(eq, "finish", _racing_finish)
    return seen


async def _wait_worker_idle(seen: list[dict]) -> None:
    # 收尾在任务体之后才落;等 worker 把它跑完(_busy 出清)再读任务行。
    # 「取消先于启动」那条路径在 worker 循环里直接收尾、不经过 _execute_job,
    # 任务 id 从不进 _busy —— 只看 _busy,会在 _racing_finish 记下状态、还没记下
    # 另一 worker 的 attempt 时就返回(缺 other_attempts 的偶发)。所以还要等
    # 夹具把这一笔记完;夹具没跑到时仍由下面的 30 秒兜底。
    deadline = asyncio.get_running_loop().time() + 30.0
    while asyncio.get_running_loop().time() < deadline and (
            not seen or "other_attempts" not in seen[-1] or eq._busy):
        await asyncio.sleep(0.05)


async def _job_of(execution_id: int) -> tuple[str, int]:
    async with db_module.SessionLocal() as s:
        job = (await s.execute(
            sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == execution_id))).scalar_one()
        return job.status, job.attempts


async def _post_run(client) -> int:
    h = await register_and_login(client, "qlf", "pw123456")
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-qlf", vars_map={"a": "1"}))
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/scenarios/sc-qlf/data-sets", headers=h,
                          json={"name": "ds", "rows": [{"a": "1"}]})
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": "sc-qlf", "dataSetIds": [r.json()["datasetId"]]})
    assert r.status_code == 201, r.text
    return r.json()["executionId"]


async def _wait_final(execution_id: int, timeout_s: float = 30.0) -> str:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, execution_id)
            if ex.status in ("done", "failed", "canceled"):
                return ex.status
        await asyncio.sleep(0.1)
    raise AssertionError(f"execution {execution_id} not final in {timeout_s}s")


async def test_worker_late_finish_leaves_reclaimed_job_running(
        client, monkeypatch, racing_finish):
    """任务体正常结束:迟到的 finish(done) 落空,任务行仍是新认领的 running。"""
    from app.services import plate_client as pc

    from tests import _fake_engine as fe

    async def _fake_launch(case_path, *, step_to=None, report_dir=None,
                           cwd=None, timeout=None, engine_log_path=None,
                           on_event=None, on_log=None, log_counters=None,
                           n_runs=1):
        if on_event is not None:
            on_event({"event_type": "run.meta", "unit": "u1"})
            on_event({"event_type": "run.finished", "status": "passed",
                      "passed": 1, "failed": 0, "skipped": 0, "attempts": 1,
                      "unit": "u1"})
        return launch_ok()

    async def _fake_convert(scenario: dict) -> dict:
        return {"consumer": "platform", "converted": dict(scenario)}

    monkeypatch.setattr(fe, "launch", _fake_launch)
    monkeypatch.setattr(pc, "convert", _fake_convert)

    eid = await _post_run(client)
    assert await _wait_final(eid) == "done"
    await _wait_worker_idle(racing_finish)

    assert racing_finish == [{"status": "done", "attempts": 1,
                              "other_attempts": 2}]
    assert await _job_of(eid) == ("running", 2)


async def test_worker_late_failure_finish_leaves_reclaimed_job_running(
        client, monkeypatch, racing_finish):
    """任务体抛异常:迟到的 finish(failed) 同样落空。"""
    from app.services import run_dispatcher as rd

    async def _boom(job):
        raise RuntimeError("body exploded")

    monkeypatch.setattr(rd, "run_job_from_payload", _boom)

    eid = await _post_run(client)
    assert await _wait_final(eid) == "failed"
    await _wait_worker_idle(racing_finish)

    assert racing_finish == [{"status": "failed", "attempts": 1,
                              "other_attempts": 2}]
    assert await _job_of(eid) == ("running", 2)


async def test_late_cancel_finish_leaves_reclaimed_job_running(
        client, racing_finish):
    """取消先于启动:迟到的 finish(canceled) 同样落空。"""
    from tests.execution_seed import mk_execution
    from tests.helpers import ensure_fk_users

    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
        ex = mk_execution(scenario_id="sc-qlf-c", owner_id=1, status="queued",
                          total_runs=1, config_json={})
        s.add(ex)
        await s.commit()
        s.add(ExecutionJob(
            execution_id=ex.id, status="queued", kind="cases",
            cancel_requested=True,
            payload={"kind": "cases", "args": {"execution_id": ex.id}}))
        await s.commit()
        eid = ex.id

    eq.ensure_workers()
    assert await _wait_final(eid) == "canceled"
    await _wait_worker_idle(racing_finish)

    assert racing_finish == [{"status": "canceled", "attempts": 1,
                              "other_attempts": 2}]
    assert await _job_of(eid) == ("running", 2)


async def test_integration_driver_finish_carries_attempt(client):
    """集成驱动器在执行已终态时收尾任务行:带本次认领的 attempt,旧
    attempt 的收尾落空,本次认领的照常。"""
    from tests.execution_seed import mk_execution
    from tests.helpers import ensure_fk_users

    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
        ex = mk_execution(scenario_id="sc-qlf-i", owner_id=1, status="done",
                          total_runs=1, config_json={})
        s.add(ex)
        await s.commit()
        eid = ex.id
        s.add(ExecutionJob(execution_id=eid, status="running",
                           kind=eq.INTEGRATION_KIND, attempts=2, payload={}))
        await s.commit()

    await idis._drive(db_module.SessionLocal, eid, attempts=1)
    assert await _job_of(eid) == ("running", 2)

    await idis._drive(db_module.SessionLocal, eid, attempts=2)
    assert await _job_of(eid) == ("done", 2)
