"""清理包 s13 · 集成收口语义迁活路径:驱动面 + 收口分类锚点。

旧实现 ``integration_runner.run_instance`` / ``_finish`` /
``_pause_consent_changed``(连同其 ``running_since`` 租约判定)退役前,
绑在上面的用例改走现行派发链 ``integration_dispatch``:认领
(``claim_manual`` / ``claim_scheduled``)→ 解析 ``parse_execution_context``
→ 冻结 → 签发 → 握手 ``handshake`` → ``consume_to_finish`` →
``finalize_execution``(终态事务:attempt 围栏
``lock_parent_and_check_attempt`` → ``_apply_subscription_outcome``
订阅状态机 → ``_post_commit_effects`` 时间线与通知)。

本文件只放**种子与驱动面**:判定一律由被测代码执行,测试里不重实现。
对应的业务断言留在各自原文件(用例不搬家);这里另有一组锚点用例钉住
「事件形状 → run/check 分类」—— 迁移用例靠假执行器事件配出指定终态,
事件形状走样时先在这里红,而不是让业务断言静默换含义。

* :func:`seed_runnable` —— 库级种子:场景 + 默认方案 + 模板 + 订阅
  (到期、指纹经 ``refresh_consent_fingerprint`` 归一,可直接被认领);
* :func:`finished_pass` / :func:`finished_check_fail` /
  :func:`finished_transport` / :func:`finished_timeout` —— 执行器
  ``run.finished`` 事件(SSE 帧真实形状:计数字段在**顶层**),分别配出
  通过 / 断言失败 / 通道 / 超时终态;
* :func:`fake_executor` —— 假执行器环境(plate convert / 物化透传 +
  实例行 + 只含一条 run.finished 的事件流),返回句柄供断言外呼次数;
* :func:`claim_and_drive` —— 认领 → 任务行 → 任务体跑完(真实分类 +
  终态事务),返回 (execution_id, job 快照);
* :func:`claim_due` / :func:`make_due` —— 调度认领面:到期筛选 → 认领
  事务 → 入队(纯前置闸类用例的「定时领取」腿);
* :func:`assert_paused_before_dispatch` / :func:`arm_dispatch_counter` ——
  「零派发」的两面事实:执行从未签发,且握手(POST /runs)零次;
* :func:`finish_with` / :func:`close_out` —— 以指定 (run, check, outputs)
  结果走终态事务收口:结果值直接给定、不经执行器(状态机精度用例),
  认领与围栏同真;后者断言确实收口;
* :func:`expire_lease_and_reclaim` —— 任务租约过期 → 周期 sweep 回队 →
  新 worker 认领(attempts+1),造「回收后新一轮已认领」;
* :func:`subscription_row` / :func:`bump_template_revision` /
  :func:`integration_notifications` —— 迟到写入的观测面:订阅行整列
  快照(「零字段改动」的逐列比对)、让同意闸命中的版本推进、通知列表。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.execution import Execution, ExecutionJob
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import execution_queue as _eq
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir

from tests.helpers import (
    default_space_id,
    make_draft,
    register_and_login,
    seed_service_runtime,
)
from tests.integration_3b import seed_executor_instance
from tests.test_upc_m3_dispatch_3b import (
    FakeHandle,
    _claim_job,
    _claim_manual,
    _materialize_passthrough,
    _no_workers,
    _plate_passthrough,
    _use_handle,
)

SERVICE = "svc"

# 无断言探活步骤:通过的 run 归 check=none(classify_outcome 规则 6)
PROBE_STEPS = [{
    "kind": "step", "description": "探活",
    "call": {"protocol": "http", "service": SERVICE,
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]
# 带断言的同一探活:通过的 run 归 check=pass
ASSERT_STEPS = [{
    "kind": "step", "description": "探活",
    "call": {"protocol": "http", "service": SERVICE,
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}},
    "strategy": [{"kind": "assertion",
                  "target": "$.call.response.body.code",
                  "operator": "eq", "expected": "0"}],
}]


# ══ 种子 ═════════════════════════════════════════════════════════════

async def uid_of(username: str) -> int:
    from app.models.user import User
    async with db_module.SessionLocal() as db:
        return (await db.execute(sa.select(User.id).where(
            User.username == username))).scalars().one()


async def seed_runnable(
    name: str, *, owner: int, holder: int | None = None,
    steps: list | None = None, project_id: int | None = None,
    cron: str = "*/5 * * * *", result_policy: str = "latest",
) -> tuple[int, int, int]:
    """库级种子:场景 + 默认方案 + 模板 + holder 的订阅(到期、指纹经
    refresh_consent_fingerprint 归一,可直接被认领)。

    ``project_id`` 缺省 = owner 默认私有空间;``holder`` 缺省 = owner。
    返回 (template_id, subscription_id, project_id)。"""
    await seed_service_runtime(SERVICE)
    holder = owner if holder is None else holder
    async with db_module.SessionLocal() as s:
        pid = project_id if project_id is not None \
            else await default_space_id(s, owner)
        s.add(ComposerScenario(
            scenario_id=f"sc-{name}", owner_id=owner, owner_name="seed",
            project_id=pid,
            payload=make_draft(f"sc-{name}", steps=steps or PROBE_STEPS)))
        await s.flush()
        scheme = ComposerRunScheme(
            scheme_id=f"rs-{name}", scenario_id=f"sc-{name}",
            project_id=pid, name="默认", is_default=True, payload={})
        s.add(scheme)
        await s.flush()
        s.add(IntegrationTask(
            name=f"task-{name}", owner_id=owner, project_id=pid,
            scenario_id=f"sc-{name}", trigger_cron=cron,
            result_policy=result_policy))
        await s.flush()
        tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
            IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=holder, enabled=True,
            state="idle", next_run_at=datetime.now(UTC),
            trigger_cron=cron, result_policy=result_policy,
            scheme_choice="default", scheme_uid=str(scheme.scheme_uid),
            consent_fingerprint=""))
        await s.commit()
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == f"sc-{name}"))).scalar_one()
        sub = (await s.execute(sa.select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalar_one()
        await _ir.refresh_consent_fingerprint(
            s, await s.get(IntegrationTask, tpl_id), scen, sub)
        await s.commit()
        return tpl_id, sub.id, pid


# ══ 执行器事件(形状锚点见本文件 TestFinishedShapes)═══════════════════

def _step(**over) -> dict:
    """步骤行(classify_outcome 的输入形状;默认 = 失败步)。"""
    row = {"step_id": "s1", "status": "failed", "error": "",
           "error_phase": None, "error_kind": "", "duration_ms": 1}
    row.update(over)
    return row


def _unit(*, status: str, steps: list | None, outputs: dict | None) -> dict:
    return {"scenario_id": "sc-s13", "status": status, "halted": False,
            "steps": steps or [], "outputs": outputs or {}}


def finished(*, exit_code: int, status: str = "passed",
             steps: list | None = None, outputs: dict | None = None,
             failed: int = 0) -> dict:
    """执行器 ``run.finished`` 事件(SSE 帧真实形状:计数字段在**顶层**,
    见 ``integration_dispatch._launch_fields_of_finished``)。"""
    return {"event_type": "run.finished", "run": "run-s13", "seq": 10,
            "exit_code": exit_code, "total": 1,
            "passed": 0 if failed else 1, "failed": failed, "skipped": 0,
            "attempts": 0,
            "details": [_unit(status=status, steps=steps, outputs=outputs)]}


def finished_pass(*, outputs: dict | None = None) -> dict:
    """全绿 run(有断言 → check=pass;无断言 → check=none)。"""
    return finished(exit_code=0, outputs=outputs)


def finished_check_fail(message: str = "期望 A 实际 B", *,
                        outputs: dict | None = None) -> dict:
    """断言失败:run=ok、check=fail(§2.2 规则 5 —— 检查不通过不是运行失败)。"""
    return finished(
        exit_code=1, failed=1, status="failed", outputs=outputs,
        steps=[_step(error=message, error_phase="verifying",
                     error_kind="logic")])


def finished_transport(error: str = "connection refused", *,
                       outputs: dict | None = None) -> dict:
    """网络不通:run=transport(v1.3 与超时分立两格)。"""
    return finished(
        exit_code=1, failed=1, status="failed", outputs=outputs,
        steps=[_step(error=error, error_phase="calling",
                     error_kind="transport")])


def finished_timeout(error: str = "Request timeout", *,
                     outputs: dict | None = None) -> dict:
    """单元超时:run=timeout。"""
    return finished(
        exit_code=1, failed=1, status="failed", outputs=outputs,
        steps=[_step(error=error, error_phase="calling",
                     error_kind="timeout")])


# ══ 驱动面 ═══════════════════════════════════════════════════════════

async def fake_executor(monkeypatch, event: dict) -> FakeHandle:
    """假执行器环境:plate convert / 物化透传 + 登记实例行 + 事件流只含
    ``event`` 一条 run.finished;worker 池停用(测试同步驱动任务体)。
    返回句柄(``post_calls`` 即外呼事实)。"""
    _no_workers(monkeypatch)
    _plate_passthrough(monkeypatch)
    _materialize_passthrough(monkeypatch)
    epoch = await seed_executor_instance()
    handle = FakeHandle(events=[event], epoch=epoch)
    _use_handle(monkeypatch, handle)
    return handle


async def claim_and_drive(sub_id: int) -> tuple[int, dict]:
    """认领(手动触发同律 ``claim_manual``)→ 任务行 → 任务体
    ``run_integration_job``(解析 → 冻结 → 签发 → 握手 → 消费 → 终态)。
    返回 (execution_id, job 快照)。"""
    ex_id = await _claim_manual(sub_id)
    job = await _claim_job()
    await _idp.run_integration_job(job)
    return ex_id, job


async def claim_due(sub_id: int) -> int:
    """调度认领(``claim_scheduled``:到期筛选 → 认领事务 → 入队),断言
    本拍认到的正是这条订阅。返回新建的 execution_id;调用方随后驱动
    任务体(``tests.integration_3b.drive_integration_job``)。"""
    async with db_module.SessionLocal() as s:
        claimed = await _idp.claim_scheduled(s)
    assert [sid for sid, _ in claimed] == [sub_id], claimed
    return claimed[0][1]


async def make_due(sub_id: int) -> None:
    """订阅拨到「idle + 已到期」(调度认领到期筛选的两个条件)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(IntegrationSubscription).where(
            IntegrationSubscription.id == sub_id).values(
                state="idle", next_run_at=datetime.now(UTC)))
        await s.commit()


async def assert_paused_before_dispatch(ex_id: int) -> Execution:
    """解析闸收口的执行 = 零派发的事实:从未签发(``launch_id`` 是平台
    幂等键,签发标记提交之前不得发出 POST)、未绑定 run,终态 failed。"""
    ex = await execution_of(ex_id)
    assert ex.status == "failed"
    assert ex.launch_id is None
    assert ex.dispatch_state == "pending"
    assert ex.executor_run_id is None
    return ex


def no_workers(monkeypatch) -> None:
    """停用队列 worker 池(测试同步驱动任务体,不依赖 worker 时序)。"""
    _no_workers(monkeypatch)


def arm_dispatch_counter(monkeypatch) -> dict:
    """在真实对外派发入口(``integration_dispatch.handshake``,持锁 POST
    /runs 的唯一通路)装调用计数 —— 执行记录行不是外呼事实,闸失效时
    行为不变、计数可见。包装真实实现。"""
    calls = {"n": 0}
    real = _idp.handshake

    async def _counting(*a, **kw):
        calls["n"] += 1
        return await real(*a, **kw)

    monkeypatch.setattr(_idp, "handshake", _counting)
    return calls


async def finish_with(sub_id: int, run_status: str, error: str = "", *,
                      pause_reason: str | None = None,
                      check_status: str = "unknown",
                      check_message: str = "",
                      outputs: dict | None = None,
                      duration_ms: int = 0) -> str:
    """以指定结果收口一次执行:认领 → 任务行 → 终态事务
    ``finalize_execution``(attempt 围栏内;返回其结果 moved / lost_attempt…)。

    与旧 ``_finish`` 直调同形的入参,但经的是活路径唯一终态事务:
    订阅状态机、webhook 行、任务行终态、时间线与通知全在其中。"""
    ex_id = await _claim_manual(sub_id)
    job = await _claim_job()
    return await _idp.finalize_execution(
        db_module.SessionLocal, ex_id, attempts=job["attempts"],
        run_status=run_status, error=error, pause_reason=pause_reason,
        check_status=check_status, check_message=check_message,
        outputs=outputs, duration_ms=duration_ms)


async def close_out(sub_id: int, run_status: str, error: str = "",
                    **kw) -> None:
    """:func:`finish_with` 的断言形:确实收口了(moved)才继续 ——
    「不发通知 / 不改状态」一类断言不得在零写入上空过。"""
    assert await finish_with(sub_id, run_status, error, **kw) == "moved"


async def expire_lease_and_reclaim(ex_id: int) -> dict:
    """任务租约过期 → 周期 sweep 回队 → 新 worker 认领。返回新任务快照
    (``attempts`` 已 +1,即活路径的「新一轮令牌」)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ExecutionJob).where(
            ExecutionJob.execution_id == ex_id).values(
                heartbeat_at=datetime.now(UTC) - timedelta(
                    seconds=_eq.LEASE_SEC + 9999)))
        await s.commit()
        n = await _eq.sweep_stale(s, kinds=(_eq.INTEGRATION_KIND,))
        await s.commit()
    assert n == 1, "租约过期的任务应被周期 sweep 回队"
    return await _claim_job()


async def subscription_row(sub_id: int) -> dict:
    """订阅行整列快照(迟到写入「零字段改动」的逐列比对)。"""
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        return {c.name: getattr(sub, c.name)
                for c in IntegrationSubscription.__table__.columns}


async def bump_template_revision(tpl_id: int) -> None:
    """直推模板内容版本(认领之后、解析之前):目标身份投影含
    ``templateVersion``,同意指纹随之失配 —— 解析段的同意闸会命中。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE integration_tasks SET revision = revision + 1,"
            " updated_at = now() WHERE id = :i"), {"i": tpl_id})
        await s.commit()


async def integration_notifications(user_id: int) -> list[tuple[str, str]]:
    """持有人名下的集成类通知 (title, body) 列表。"""
    from app.models import Notification
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(sa.select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == "integration"))).scalars().all()
        return [(n.title, n.body or "") for n in rows]


async def execution_of(ex_id: int) -> Execution:
    async with db_module.SessionLocal() as s:
        return await s.get(Execution, ex_id)


async def subscription_of(sub_id: int) -> IntegrationSubscription:
    async with db_module.SessionLocal() as s:
        return await s.get(IntegrationSubscription, sub_id)


# ══ 锚点:事件形状 → run/check 分类(迁移用例依赖的终态)════════════════

class TestFinishedShapes:
    """假执行器事件配出的终态经活路径分类后落账的 run/check。"""

    async def _run(self, client, monkeypatch, name: str, steps: list,
                   event: dict) -> tuple[int, int]:
        await register_and_login(client, name, "pw123456")
        owner = await uid_of(name)
        _tpl, sub_id, _pid = await seed_runnable(
            name, owner=owner, steps=steps)
        await fake_executor(monkeypatch, event)
        ex_id, _job = await claim_and_drive(sub_id)
        return sub_id, ex_id

    async def test_pass_without_assertions_is_none(self, client, monkeypatch):
        sub_id, ex_id = await self._run(
            client, monkeypatch, "s13_none", PROBE_STEPS, finished_pass())
        sub = await subscription_of(sub_id)
        assert (await execution_of(ex_id)).status == "done"
        assert (sub.run_status, sub.check_status) == ("ok", "none")
        assert sub.state == "idle"

    async def test_pass_with_assertions_is_pass(self, client, monkeypatch):
        sub_id, _ex = await self._run(
            client, monkeypatch, "s13_pass", ASSERT_STEPS, finished_pass())
        sub = await subscription_of(sub_id)
        assert (sub.run_status, sub.check_status) == ("ok", "pass")

    async def test_verifying_failure_is_run_ok_check_fail(
            self, client, monkeypatch):
        sub_id, _ex = await self._run(
            client, monkeypatch, "s13_ckfail", PROBE_STEPS,
            finished_check_fail("期望 A 实际 B", outputs={"mr_count": 3}))
        sub = await subscription_of(sub_id)
        assert (sub.run_status, sub.check_status) == ("ok", "fail")
        assert sub.check_message == "期望 A 实际 B"
        assert sub.last_outputs == {"mr_count": 3}

    async def test_transport_face_keeps_previous_check(self, client, monkeypatch):
        """通道故障:run=transport;check 结论保留(run≠ok 不写 unknown ——
        上一轮 pass 原样留着,§2.3),故障文案进 last_error。"""
        sub_id, _ex = await self._run(
            client, monkeypatch, "s13_tr", ASSERT_STEPS, finished_pass())
        await fake_executor(
            monkeypatch, finished_transport("connection refused"))
        await claim_and_drive(sub_id)
        sub = await subscription_of(sub_id)
        assert (sub.run_status, sub.check_status) == ("transport", "pass")
        assert "connection refused" in (sub.last_error or "")

    async def test_timeout_face(self, client, monkeypatch):
        """单元超时:run=timeout(新订阅的结论位保持列默认空,不被改写)。"""
        sub_id, _ex = await self._run(
            client, monkeypatch, "s13_to", PROBE_STEPS,
            finished_timeout("Request timeout"))
        sub = await subscription_of(sub_id)
        assert (sub.run_status, sub.check_status) == ("timeout", "")
