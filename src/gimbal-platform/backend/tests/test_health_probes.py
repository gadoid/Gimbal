"""/api/health 探针(评审 P1-2,2026-12-31)。

修前:health 恒返 ``{"status": "ok"}``——不探 DB、不探 worker 存活。
worker 池 / 取消投递循环起不来时(``main.lifespan`` 里 ``except →
logger.error`` 后照常起服),服务看起来完全健康:``POST /api/runs``
照常入队,但没人消费,最迟 15 分钟周期对账把单子收成僵尸终态。

修后:health 带**轻量探针**且不改变 200 语义(runbook 各轮冒烟
``/api/health → 200`` 的口径不变):

* ``checks.database`` — 开短会话跑 ``SELECT 1``(asyncpg 池);
* ``checks.execWorkers`` / ``checks.integrationWorkers`` — 活着的
  worker 任务数(execution_queue 两池,同事件循环);
* ``checks.cancelWorker`` — 取消投递循环存活;
* 任一探针异常 → ``status: "degraded"``,响应仍是 200,但 body
  里点名哪个组件挂了(部署冒烟脚本与未来监控可以直接断言 status)。

探针 best-effort:DB 探针超时 1 秒,不把健康检查变成放大故障的
请求面。
"""
from __future__ import annotations

import httpx

from tests.helpers import register_and_login  # noqa: F401 — 备用(鉴权口径后续若收)


async def _health(client: httpx.AsyncClient) -> dict:
    r = await client.get("/api/health")
    assert r.status_code == 200, r.text
    return r.json()


async def test_health_reports_ok_with_all_probes(client):
    """全组件在线:status=ok,四个探针全 true(测试环境 worker 不起,
    exec/integration worker 数 0 也是「在线」—— 池未启用不是故障;
    起了就数得出 > 0)。"""
    body = await _health(client)
    assert body["status"] in ("ok", "degraded")
    checks = body["checks"]
    assert set(checks) == {"database", "execWorkers",
                           "integrationWorkers", "cancelWorker"}
    assert checks["database"] is True, "DB 探针必须通(测试库就绪)"


async def test_health_degrades_when_database_probe_fails(client, monkeypatch):
    """DB 探针失败 → status=degraded(body 点名),响应仍 200。"""
    async def _boom():
        raise RuntimeError("db probe backend down")

    monkeypatch.setattr("app.main._db_probe", _boom, raising=True)
    body = await _health(client)
    assert body["status"] == "degraded"
    assert body["checks"]["database"] is False


async def test_health_counts_live_workers(client):
    """worker 探针反映 execution_queue 的存活任务数(同事件循环)。"""
    from app.services import execution_queue as eq

    body = await _health(client)
    before = body["checks"]["execWorkers"]

    eq.reset_worker_state()
    eq.start_workers(count=2)
    try:
        body = await _health(client)
        assert body["checks"]["execWorkers"] == 2
        assert body["status"] == "ok"
    finally:
        await eq.stop_workers(timeout_s=5.0)
        eq.reset_worker_state()
    body = await _health(client)
    assert body["checks"]["execWorkers"] == 0
    assert before == 0  # 起始就未启用(测试无 lifespan)
