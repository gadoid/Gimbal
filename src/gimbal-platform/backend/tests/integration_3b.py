"""UPC 3B 测试驱动面(手动触发 202 契约;多测试文件共用)。

* :func:`seed_executor_instance` —— 登记 fake 执行器实例行(签发事务
  要求 active 行与 epoch;进程标识用测试进程自身 PID)。
* :func:`fake_executor_env` —— 打桩握手/续接(``_acquire_executor``)
  与 worker 池:POST 返回 200 + runId,事件流一条 run.finished;
  测试同步驱动任务体,不真拉执行器进程。
* :func:`drive_integration_job` —— 同步驱动一次 integration 任务体
  (模拟 worker 认领;测试不依赖队列 worker 的时序)。

用法(手动触发腿)::

    epoch = await seed_executor_instance()
    fake_executor_env(monkeypatch, epoch=epoch, finished={...})
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202
    ex_id = r.json()["executionId"]
    await drive_integration_job()
"""
from __future__ import annotations


async def seed_executor_instance(instance_id: str = "integration-ch-0") -> int:
    """登记 fake 执行器实例行(签发事务要求 active 行与 epoch)。"""
    import os as _os

    from app.core import db as _dbm
    from app.services import executor_registry
    async with _dbm.SessionLocal() as s:
        row = await executor_registry.register_instance(
            s, instance_id=instance_id, endpoint="http://127.0.0.1:1",
            token="tok", pid=_os.getpid())
        await s.commit()
        return int(row.epoch)


def fake_executor_env(monkeypatch, *, epoch: int, finished: dict | None = None,
                      run_id: str = "rk-1"):
    """打桩握手/续接与 worker 池(测试同步驱动任务体,不真拉执行器)。

    ``finished``:事件流里唯一的 run.finished 事件 dict;``run_id``:
    POST 应答与 accepted 绑定的 executor_run_id。
    """
    from app.services import execution_queue as _eq
    from app.services import integration_dispatch as _idp

    if finished is None:
        finished = {"event_type": "run.finished", "data": {
            "exit_code": 0, "total": 1, "passed": 1, "failed": 0,
            "skipped": 0, "attempts": 0,
            "details": [{"scenario_id": "sc-x", "status": "passed",
                         "outputs": {"order_id": "O1"}}]}}

    class _Resp:
        status_code = 200

        def json(self):
            return {"runId": run_id}

    class _Handle:
        instance_id = "integration-ch-0"

        async def post_run(self, body, *, timeout=30.0):
            return _Resp()

        async def key_query(self, key, fp):
            return _Resp()

        async def seal_key(self, key):
            return _Resp()

        async def cancel_run(self, run_id_):
            return True

        async def close(self):
            pass

        async def iter_events(self, run_id_, last):
            yield finished

    _Handle.epoch = int(epoch)

    async def _acquire(execution_id):
        return _Handle()

    monkeypatch.setattr(_idp, "_acquire_executor", _acquire)
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()   # 清掉同进程可能残留的真实 worker


async def drive_integration_job() -> dict:
    """同步驱动一次 integration 任务体(模拟 worker 认领)。返回任务快照。"""
    from app.core import db as _dbm
    from app.services import execution_queue as _eq
    from app.services import integration_dispatch as _idp
    async with _dbm.SessionLocal() as s:
        job = await _eq.claim_next(s, ("integration",))
        await s.commit()
    assert job is not None, "队列里应有 integration 任务"
    await _idp.run_integration_job(job)
    return job
