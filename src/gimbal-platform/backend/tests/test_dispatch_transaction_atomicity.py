"""P1-06(第八轮评审):派发事务原子性 —— Execution+快照+Job 同一事务。

修前的缺口(评审 §2.3):``_create_execution`` 自决 commit 后才 enqueue
(第二个事务)—— 两者之间任何失败(库抖动 / Job 插入失败 / 序列化异常)
留下「执行行 queued、无 job」的半态:接口 201/500,Worker 无任务可消费,
只能靠周期对账事后收 failed。聚合模式另有连锁坑:成员异常分支 rollback
过期 ORM 实例后,下一成员在 try 块外访问 ``_scen.owner_id`` 触发
``MissingGreenlet``(本仓已文档化),后续成员连锁 500。

修后契约:
* 单成员:建行与入队同一事务,enqueue 失败整体回滚,执行行零残留;
* 聚合:逐成员独立事务语义不变(一个成员失败不撤销已提交成员);
  入队失败成员无执行行(而非「有执行无任务」),归 skipped;
  后续成员照常派发(不再 MissingGreenlet 连锁);
* 编排(graph):同样单事务(经 suites 编排发起面验证)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.execution import Execution, ExecutionJob
from app.services import run_dispatcher
from httpx import AsyncClient
from sqlalchemy import select

from tests.helpers import register_and_login
from tests.test_suites_run import (
    _mk_scenario,
    _mk_suite_with_members,
)


async def _exec_rows(batch_id: str) -> list[Execution]:
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(Execution).where(
            Execution.batch_id == batch_id))).scalars().all()
        for r in rows:
            s.expunge(r)
        return rows


async def _job_rows(execution_ids: list[int]) -> list[ExecutionJob]:
    if not execution_ids:
        return []
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(ExecutionJob).where(
            ExecutionJob.execution_id.in_(execution_ids)))).scalars().all()
        for r in rows:
            s.expunge(r)
        return rows


async def test_enqueue_failure_leaves_no_orphan_execution(
    client: AsyncClient, monkeypatch,
) -> None:
    """单成员:Job 入队失败 → 整体回滚,无孤立 queued Execution。

    修前:enqueue 之前 _create_execution 已自决 commit,执行行残留
    (评审 §2.4 场景 A 的根因)。"""
    await register_and_login(client, "p16_admin", "p16_admin_pass123")
    bob = await register_and_login(client, "p16_bob", "p16_bob_pass123")
    await _mk_scenario(client, bob, "sc-p16-a")

    import app.services.execution_queue as eq_mod

    async def boom(db, execution_id, *, kind, payload, commit=True):
        raise RuntimeError("simulated enqueue failure")

    real_dispatch = run_dispatcher.dispatch_run

    async def patched(db, user_id, req, **kw):
        # 拦 enqueue:dispatch_target 建行(flush 不提交)后在这里炸;
        # dispatch_target 在函数体内 `from . import execution_queue`,
        # 补丁打在模块属性上,finally 恢复
        orig = eq_mod.enqueue
        eq_mod.enqueue = boom
        try:
            return await real_dispatch(db, user_id, req, **kw)
        finally:
            eq_mod.enqueue = orig

    import pytest

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(run_dispatcher, "dispatch_run", patched)
        # enqueue 失败 → 整体回滚 → 异常原样上抛(500;ASGITransport
        # 默认把应用异常抛给测试 —— 断言「抛」本身就是「无半态」证据)
        with pytest.raises(RuntimeError, match="simulated enqueue failure"):
            await client.post("/api/runs", headers=bob, json={
                "scenarioId": "sc-p16-a"})
    # 修前:执行行已落库(半态);修后:整体回滚,查库无此执行
    async with db_module.SessionLocal() as s:
        n = (await s.execute(select(Execution.id).where(
            Execution.scenario_id == "sc-p16-a"))).scalar_one_or_none()
    assert n is None, "enqueue 失败后执行行残留 = P1-06 半态(修前行为)"


async def test_aggregate_member_enqueue_failure_no_orphan_and_rest_proceed(
    client: AsyncClient,
) -> None:
    """聚合:中间成员入队失败 → 无执行行(非「有执行无任务」)、归
    skipped(dispatch_error);前后成员照常;不 MissingGreenlet 连锁。"""
    await register_and_login(client, "p16b_admin", "p16b_admin_pass123")
    bob = await register_and_login(client, "p16b_bob", "p16b_bob_pass123")
    for s in ("sc-p16b-a", "sc-p16b-mid", "sc-p16b-c"):
        await _mk_scenario(client, bob, s)
    sid = await _mk_suite_with_members(
        client, bob, "原子性组", ["sc-p16b-a", "sc-p16b-mid", "sc-p16b-c"])

    import app.services.execution_queue as eq_mod
    real_enqueue = eq_mod.enqueue
    real_dispatch = run_dispatcher.dispatch_run

    async def patched(db, user_id, req, **kw):
        if req.scenario_id == "sc-p16b-mid":
            async def boom(db, execution_id, *, kind, payload, commit=True):
                raise RuntimeError("simulated enqueue failure")
            eq_mod.enqueue = boom
            try:
                return await real_dispatch(db, user_id, req, **kw)
            finally:
                eq_mod.enqueue = real_enqueue
        return await real_dispatch(db, user_id, req, **kw)

    import pytest

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(run_dispatcher, "dispatch_run", patched)
        r = await client.post(f"/api/suites/{sid}/run", headers=bob)
    assert r.status_code == 201, r.text
    body = r.json()

    # 失败成员:无执行行 → skipped(dispatch_error)(修前是 201+queued
    # 无 job 的「幽灵 started」或执行行残留)
    assert {"scenarioId": "sc-p16b-mid",
            "reason": "dispatch_error"} in body["skipped"]
    async with db_module.SessionLocal() as s:
        mid = (await s.execute(select(Execution.id).where(
            Execution.scenario_id == "sc-p16b-mid"))).scalar_one_or_none()
    assert mid is None, "入队失败成员不得残留执行行(P1-06)"

    # 其余成员照常 started,且每个 started 都有 job(原子性:有执行必有任务)
    async with db_module.SessionLocal() as s:
        ids = (await s.execute(select(Execution.id).where(
            Execution.scenario_id.in_(("sc-p16b-a", "sc-p16b-c"))))).scalars().all()
    assert len(ids) == 2, "前后成员应照常派发(不 MissingGreenlet 连坐)"
    for ex_id in ids:
        assert ex_id in body["started"]
        jobs = await _job_rows([ex_id])
        assert len(jobs) == 1, "started 的执行必须有对应 job(原子契约)"
