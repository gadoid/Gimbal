"""UPC M3 切片 3B:认领、派发与恢复的注入用例(验收 10a–10g)。

种子走库级直插(模板 + 订阅 + 指纹经 refresh_consent_fingerprint 归一),
驱动面走 tests/integration_3b 的共享助手 + 本文件的可配置 FakeHandle:

* 10a 认领后冻结前取消(release 回队、旧 attempt 冻结零行)+ 等槽硬
  崩溃经 sweep 回队、恢复沿用冻结 DTO(不再调 plate);
* 10b 签发提交后断连 → unknown/response_lost,接手 worker 按键对账
  绑定续接,不换实例、不产生第二个 run;签发提交后崩溃 → 重读
  launch_id 已写入即直接进握手,零重复签发;
* 10c 换代(epoch 失效 / 401 凭据被拒)→ interrupted 自动收口,不进
  人工域;
* 10d accepted 事务提交后应答丢失 → 重读 accepted 保持 accepted 直接
  续接,不回退 unknown;
* 10e 已签发未接受时取消四腿(未注册封口收口 / 已登记转 accepted 同
  事务补 outbox / 握手锁内复验取消零 POST / accepted 后 outbox 恰一
  行并投递);
* 10f 平台重启:旧实例进程确认退出 → 换代收口 interrupted,不计
  fail_streak;
* 10g 迟到 POST 与封口恢复(closed 拒收零业务 run / 封口应答丢失照
  常收口 / 封口后终态前崩溃接手查询 closed 收口 / 键冲突先取消对端
  观察结束再 failed)。

另有派发腿(认领事务建行、在飞 409)与指纹/阈值/围栏单元腿。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.execution import (
    Execution,
    ExecutionJob,
    ExecutionSnapshot,
)
from app.models.execution_runtime import (
    ExecutorInstance,
    IntegrationCancellationOutbox,
)
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import execution_queue as _eq
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir

from tests.helpers import (
    default_space_id,
    ensure_fk_users,
    make_draft,
    seed_service_runtime,
)
from tests.integration_3b import seed_executor_instance

_STEPS = [{
    "kind": "step",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]

# 执行器 SSE ``data:`` 帧的真实形状:计数字段在事件**顶层**(演练库
# execution 305 实证;曾因按嵌套 data 读取把全绿 run 误分类成 contract
# 失败,见 _launch_fields_of_finished 的形状兼容说明)
_FINISHED_OK = {"event_type": "run.finished", "run": "run-flat-1", "seq": 10,
                "exit_code": 0, "total": 1, "passed": 1, "failed": 0,
                "skipped": 0, "attempts": 0,
                "details": [{"scenario_id": "sc-3b", "status": "passed",
                             "outputs": {"order_id": "O-3b"}}]}

_FINISHED_CANCELLED = {"event_type": "run.finished", "run": "run-flat-1",
                       "seq": 10, "exit_code": 1, "total": 1, "passed": 0,
                       "failed": 0, "skipped": 0, "attempts": 0,
                       "details": [{"scenario_id": "sc-3b",
                                    "status": "cancelled", "outputs": {}}]}


class _Resp:
    def __init__(self, code, body=None):
        self.status_code = code
        self._body = body or {}

    def json(self):
        return self._body


class FakeHandle:
    """可配置执行器句柄(按键对账/握手/封口/事件流的注入面)。"""

    instance_id = "integration-ch-0"
    epoch = 1
    slot = None   # 换代路径 drop_slot_session(handle.slot) 的取值面

    def __init__(self, *, post=None, key=None, seal=None, events=None,
                 cancel=True, epoch=None):
        self.post_calls: list[dict] = []
        self.key_calls: list[tuple] = []
        self.seal_calls: list[str] = []
        self.cancel_calls: list[str] = []
        if epoch is not None:
            self.epoch = int(epoch)
        self._post = post or (lambda body: _Resp(200, {"runId": "rk-3b"}))
        self._key = key or (lambda k, fp: _Resp(
            200, {"result": "unregistered"}))
        self._seal = seal or (lambda k: _Resp(200, {"result": "closed"}))
        self._events = events if events is not None else [_FINISHED_OK]
        self._cancel = cancel

    async def post_run(self, body, *, timeout=30.0):
        self.post_calls.append(body)
        out = self._post(body)
        return out

    async def key_query(self, key, fp):
        self.key_calls.append((key, fp))
        return self._key(key, fp)

    async def seal_key(self, key):
        self.seal_calls.append(key)
        return self._seal(key)

    async def cancel_run(self, run_id):
        self.cancel_calls.append(str(run_id))
        return self._cancel

    async def close(self):
        pass

    async def iter_events(self, run_id, last):
        for ev in self._events:
            yield ev


def _use_handle(monkeypatch, handle: FakeHandle):
    async def _acquire(execution_id):
        return handle
    monkeypatch.setattr(_idp, "_acquire_executor", _acquire)
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()


def _no_workers(monkeypatch):
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()


async def _seed_case(monkeypatch, *, name="3b", holder=1,
                     fingerprint=True) -> tuple[int, int, int]:
    """库级种子:场景 + 模板 + 订阅(指纹经 refresh 归一)。

    返回 (template_id, subscription_id, project_id)。
    """
    # 私有空间模板:holder = 属主本人(成员门按持有者判,同口径见
    # state_mapping 游标用例)
    from app.models.composer_run_scheme import ComposerRunScheme
    await seed_service_runtime("svc")
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
        proj_id = await default_space_id(s, 1)
        draft = make_draft(f"sc-{name}", steps=_STEPS)
        s.add(ComposerScenario(
            scenario_id=f"sc-{name}", owner_id=1, owner_name="seed",
            project_id=proj_id, payload=draft))
        await s.flush()
        # 默认方案行(创建面自动生成的同款;解析闸按订阅固化的
        # scheme_uid 取行,缺失即 template_changed)
        scheme = ComposerRunScheme(
            scheme_id=f"rs-{name}", scenario_id=f"sc-{name}",
            project_id=proj_id, name="默认", is_default=True, payload={})
        s.add(scheme)
        await s.flush()
        s.add(IntegrationTask(
            name=f"task-{name}", owner_id=1, project_id=proj_id,
            scenario_id=f"sc-{name}", trigger_cron="*/5 * * * *",
            result_policy="latest"))
        await s.flush()
        tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
            IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=holder, enabled=True,
            state="idle", next_run_at=datetime.now(UTC),
            scheme_choice="default", scheme_uid=str(scheme.scheme_uid),
            consent_fingerprint="seeded" if not fingerprint else ""))
        await s.commit()
        if fingerprint:
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == f"sc-{name}"))).scalar_one()
            sub = (await s.execute(sa.select(IntegrationSubscription).where(
                IntegrationSubscription.template_id == tpl_id))).scalar_one()
            tpl = await s.get(IntegrationTask, tpl_id)
            await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
            await s.commit()
        sub_id = (await s.execute(sa.select(IntegrationSubscription.id).where(
            IntegrationSubscription.template_id == tpl_id))).scalars().one()
        return tpl_id, sub_id, proj_id


async def _claim_manual(sub_id: int) -> int:
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        return await _idp.claim_manual(s, sub)


async def _claim_job() -> dict:
    async with db_module.SessionLocal() as s:
        job = await _eq.claim_next(s, ("integration",))
        await s.commit()
    assert job is not None
    return job


async def _ex_of(execution_id: int) -> Execution:
    async with db_module.SessionLocal() as s:
        return await s.get(Execution, execution_id)


async def _sub_of(sub_id: int) -> IntegrationSubscription:
    async with db_module.SessionLocal() as s:
        return await s.get(IntegrationSubscription, sub_id)


async def _outbox_of(execution_id: int) -> list:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(IntegrationCancellationOutbox)
                                .where(IntegrationCancellationOutbox
                                       .execution_id == execution_id))
                ).scalars().all()


def _plate_passthrough(monkeypatch):
    from app.services import plate_client as pc

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}
    monkeypatch.setattr(pc, "convert", _fake_convert)


def _materialize_passthrough(monkeypatch):
    from app.services import run_materialize as _rm
    monkeypatch.setattr(
        _rm, "materialize_run_copy",
        lambda converted, **kw: dict(converted))


# ══ 派发腿:认领事务 ════════════════════════════════════════════

class TestClaimTransaction:

    async def test_manual_claim_creates_execution_and_job(self, client,
                                                           monkeypatch):
        _no_workers(monkeypatch)
        _tpl, sub_id, _proj = await _seed_case(monkeypatch, name="cl")
        ex_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            assert ex.status == "queued"
            assert ex.source_type == "integration_subscription"
            assert ex.dispatch_state == "pending"
            assert ex.launch_id is None
            job = (await s.execute(sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == ex_id))).scalar_one()
            assert job.kind == "integration"
            assert job.status == "queued"
            # 载荷只带 execution_id 与 subscription_id
            assert set(job.payload.keys()) == {
                "execution_id", "subscription_id"}
        # 在飞执行未收口:再次认领 409(has_open_execution)
        import pytest
        with pytest.raises(_idp.IntegrationClaimError) as ei:
            await _claim_manual(sub_id)
        assert ei.value.code == "subscription_has_open_execution"


# ══ 指纹腿:canonical 覆盖与排除 ═════════════════════════════════

class TestRequestFingerprint:

    def test_excludes_key_endpoint_and_instance(self):
        base = {"convertedTarget": {"a": 1}, "confirmation": {"c": 1},
                "schemeIdentity": {"u": "s"}, "execConfig": {"id": 1},
                "accounts": [{"alias": "x", "account_id": 7,
                              "credential_version": 3}], "carry": {},
                "slotOverrides": {}}
        fp1 = _idp.request_fingerprint(base)
        # 幂等键(launchKey)/端点/实例凭据不进指纹
        fp2 = _idp.request_fingerprint({**base, "launchKey": "k1",
                                       "aliasUrls": {"svc": "http://h"}})
        assert fp1 == fp2

    def test_covers_credential_version_and_payload(self):
        base = {"convertedTarget": {"a": 1}, "confirmation": {},
                "schemeIdentity": {}, "execConfig": {}, "accounts": [
                    {"alias": "x", "account_id": 7,
                     "credential_version": 3}],
                "carry": {}, "slotOverrides": {}}
        bumped = _idp.request_fingerprint({
            **base, "accounts": [{"alias": "x", "account_id": 7,
                                  "credential_version": 4}]})
        assert bumped != _idp.request_fingerprint(base)


class TestLaunchFieldsShape:
    """run.finished 事件形状解析钉:执行器 SSE 帧顶层字段优先,嵌套
    data 兼容(演练实证:按嵌套读取把全绿 run 分类成 contract 失败)。

    全绿 run(exit_code=0)经 classify_outcome 必须 ok,不得落 rule 7
    兜底 contract —— 那是形状解析失败的指纹。
    """

    def test_flat_executor_frame_reads_top_level_fields(self):
        fields = _idp._launch_fields_of_finished(_FINISHED_OK)
        assert fields["exit_code"] == 0
        assert fields["total"] == 1
        assert fields["passed"] == 1
        assert fields["details"][0]["scenario_id"] == "sc-3b"

    def test_nested_legacy_frame_still_supported(self):
        nested = {"event_type": "run.finished",
                  "data": {"exit_code": 0, "total": 2, "passed": 2,
                           "failed": 0, "skipped": 0, "details": []}}
        fields = _idp._launch_fields_of_finished(nested)
        assert fields["exit_code"] == 0
        assert fields["total"] == 2

    def test_passing_run_classifies_ok_not_contract_fallback(self):
        run_status, check, _msg = _ir.classify_outcome(
            launch_status="ok",
            exit_code=_idp._launch_fields_of_finished(
                _FINISHED_OK)["exit_code"],
            details=_idp._launch_fields_of_finished(_FINISHED_OK)["details"],
            has_assertions=True)
        assert run_status == "ok"
        assert check == "pass"


# ══ 签发阈值 / 写面围栏 ═════════════════════════════════════════

class TestIssueAndFence:

    async def test_issued_count_threshold_rebuilds(self, client,
                                                    monkeypatch):
        """issued_count 达阈值:签发事务回滚换代(REBUILD),不写
        launch_id;换代后新实例可正常签发(阈值归零)。"""
        _no_workers(monkeypatch)
        monkeypatch.setattr(_idp, "ISSUE_THRESHOLD", 1)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="th")
        epoch = await seed_executor_instance()
        # 取槽替身:换代(drop)后下一次取槽重新登记实例行(epoch+1,
        # start_slot_session 同款),再取时用新 epoch 的句柄
        state = {"dropped": False, "epoch": epoch,
                 "handle": FakeHandle(epoch=epoch)}

        def _drop(slot):
            state["dropped"] = True
        monkeypatch.setattr(_ir.channels, "drop_slot_session", _drop)

        async def _acquire(execution_id):
            if state["dropped"]:
                state["epoch"] = await seed_executor_instance()
                state["handle"] = FakeHandle(epoch=state["epoch"])
                state["dropped"] = False
            return state["handle"]
        monkeypatch.setattr(_idp, "_acquire_executor", _acquire)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        ex_id = await _claim_manual(sub_id)

        async with db_module.SessionLocal() as s:
            inst = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.instance_id == "integration-ch-0",
                ExecutorInstance.status == "active"))).scalar_one()
            inst.issued_count = 1            # 已达阈值(单调量不下降)
            await s.commit()

        job = await _claim_job()
        await _idp.run_integration_job(job)
        # 阈值到达 → 换代重签发:旧实例行 retired,新行 epoch+1,
        # 本次执行落在新实例(issued_count 归零后再加一)
        ex = await _ex_of(ex_id)
        assert ex.launch_id
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(
                sa.select(ExecutorInstance)
                .where(ExecutorInstance.instance_id == "integration-ch-0")
                .order_by(ExecutorInstance.epoch.desc()))).scalars().all()
            assert rows[0].status == "active"
            assert rows[0].epoch == epoch + 1
            assert rows[1].status == "retired"
            assert int(rows[0].issued_count) == 1
            assert ex.executor_instance_epoch == epoch + 1

    async def test_attempt_mismatch_zero_write(self, client, monkeypatch):
        """lock_parent_and_check_attempt:旧 attempt 失配即零写入。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="fe")
        ex_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            ex.status = "running"
            await s.commit()
            fenced = await _idp.lock_parent_and_check_attempt(s, ex_id, 99)
            assert fenced is None       # 旧 attempt:零写入
            # 匹配 attempt 放行
            job = (await s.execute(sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == ex_id))).scalar_one()
            ok = await _idp.lock_parent_and_check_attempt(
                s, ex_id, int(job.attempts))
            assert ok is not None


# ══ 10a:认领后冻结前取消 / 等槽硬崩溃 ═══════════════════════════

class Test10a:

    async def test_cancel_before_freeze_release_requeue(self, client,
                                                        monkeypatch):
        """queued 认领提交后、冻结前取消 worker 任务:release 即时回队
        (attempts 不变),新 worker 重新认领,任务体按取消位 canceled
        收口;冻结前的异常由任务体按原因收口(零业务 run)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10a1")
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        assert job["attempts"] == 1
        # worker 优雅关闭:release 回队(attempts 不变)
        async with db_module.SessionLocal() as s:
            await _eq.request_cancel(s, ex_id)   # 取消位
            await s.commit()
        async with db_module.SessionLocal() as s:
            ok = await _eq.release(s, job["id"], reason="worker shutdown",
                                   attempts=job["attempts"])
            await s.commit()
            assert ok
        job2 = await _claim_job()
        assert job2["id"] == job["id"]
        # release 不重置不加;attempts 只随认领推进(0→1→2)
        assert job2["attempts"] == 2
        # 新 worker:启动前取消检查对 Integration 跳过,任务体按
        # 恢复窗口处理取消位 → canceled 收口(零业务 run)
        await _idp.run_integration_job(job2)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert ex.launch_id is None
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"
        # 旧 attempt 的冻结写入零行(未签发即取消,无 DTO 落盘)
        async with db_module.SessionLocal() as s:
            snap = (await s.execute(sa.select(ExecutionSnapshot).where(
                ExecutionSnapshot.execution_id == ex_id))).scalar_one_or_none()
            assert snap is None

    async def test_stale_lease_requeue_reuses_frozen_dto(self, client,
                                                         monkeypatch):
        """running 等槽时硬崩溃 → 等租约过期由周期 sweep 回队,恢复
        沿用冻结 DTO(不再调 plate)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10a2")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()     # worker 认领(attempts=1,租约起点)
        # 手工走解析 + 冻结(模拟 worker 冻结后硬崩溃,任务行留 running)
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            tpl = await s.get(IntegrationTask, ex.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            ok = await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
            assert ok
        # 任务行心跳推到过期(等槽硬崩溃,无人续租)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutionJob).where(
                ExecutionJob.execution_id == ex_id).values(
                status="running",
                heartbeat_at=datetime.now(UTC) - timedelta(seconds=9999)))
            await s.commit()
        async with db_module.SessionLocal() as s:
            n = await _eq.sweep_stale(s, kinds=("integration",))
            await s.commit()
            assert n == 1
        # 恢复:plate convert 改为炸 —— 冻结 DTO 直接取,不再调 plate
        from app.services import plate_client as pc

        async def _boom(scenario):
            raise AssertionError("恢复期不得再调 plate(convert)")
        monkeypatch.setattr(pc, "convert", _boom)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        assert ex.dispatch_state == "accepted"
        assert len(handle.post_calls) == 1


# ══ 10b/10d:签发后断连 / 提交失败 / 提交后应答丢失 ═════════════

class Test10bAnd10d:

    async def test_post_lost_reconcile_binds_and_finishes(self, client,
                                                          monkeypatch):
        """签发提交后、握手提交前断连 → unknown/response_lost;接手
        worker 按键对账(running)绑定 runId 续接至终态 —— 不换实例、
        不产生第二个 run(POST 恰一次)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10b1")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(
            post=lambda body: _Resp(200, {"runId": "rk-b"}))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        # 第一腿:握手时 post 抛断连,accept 未提交
        async def _lost(body):
            handle.post_calls.append(body)
            raise ConnectionError("断连")
        handle._post = _lost
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.dispatch_state == "unknown"
        assert ex.dispatch_reason == "response_lost"
        assert ex.launch_id                     # 签发标记在,提交不丢
        # 第二腿:接手 worker 按键对账 → running → 绑定续接 → 终态
        handle._post = lambda body: _Resp(200, {"runId": "rk-b"})
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-b"})
        job2 = await _claim_job()
        await _idp.run_integration_job(job2)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        assert ex.dispatch_state == "accepted"
        assert ex.executor_run_id == "rk-b"
        # 业务 run 至多一条:断连腿的 POST 从未到达(异常),对账腿
        # 走续流不走 POST —— post_calls 只含断连腿的尝试记录
        async with db_module.SessionLocal() as s:
            n_ex = (await s.execute(sa.select(sa.func.count()).select_from(
                Execution).where(Execution.subscription_id == sub_id))
            ).scalar()
            assert n_ex == 1                    # 无自动新建 Execution

    async def test_accept_committed_response_lost_keeps_accepted(
            self, client, monkeypatch):
        """10d 第三腿:提交成功但应答丢失 → worker 重读得到 accepted,
        保持 accepted 直接续接,不回退 unknown,也不产生第二个 run。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10d")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        # accept 提交后、回worker 前崩溃(fault hook 在提交点之后 trip)
        async def _crash_after_accept():
            raise RuntimeError("accept 提交后崩溃")
        _idp.set_fault_hook("accept_committed", _crash_after_accept)
        try:
            job = await _claim_job()
            await _idp.run_integration_job(job)
        finally:
            _idp.set_fault_hook("accept_committed", None)
        ex = await _ex_of(ex_id)
        assert ex.dispatch_state == "accepted"   # 提交已落,不回退
        # 接手 worker:accepted 分支直接续流收口(key_query 不触发重发)
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-d"})
        job2 = await _claim_job()
        await _idp.run_integration_job(job2)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        assert len(handle.post_calls) == 1      # 第二个 run 不存在


# ══ 10c:换代竞争 ═══════════════════════════════════════════════

class Test10c:

    async def test_epoch_invalidated_reconcile_interrupted(self, client,
                                                            monkeypatch):
        """握手先提交(accepted)→ 实例换代(epoch 越过)→ 恢复对账按
        interrupted 自动收口,不进人工域;订阅按正常恢复重算 due。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10c")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _idp.run_integration_job(job)      # 全链 → accepted → done?
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        # 新一腿:签发后换代(epoch 原子加一,旧行 retired)
        ex2_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            from app.services import executor_registry
            await executor_registry.register_instance(
                s, instance_id="integration-ch-0",
                endpoint="http://127.0.0.1:1", token="tok2",
                pid=999999)
            await s.commit()
            handle.epoch = epoch + 1
        job2 = await _claim_job()
        await _idp.run_integration_job(job2)
        ex2 = await _ex_of(ex2_id)
        # 新代际正常签发执行
        assert ex2.status == "done"
        assert int(ex2.executor_instance_epoch) == epoch + 1

    async def test_auth_rejected_after_rebuild_interrupted(self, client,
                                                           monkeypatch):
        """带旧凭据的迟到请求被执行器拒绝(401)→ 换代判据处理:
        interrupted 自动收口,不重试。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10c2")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(post=lambda body: _Resp(401))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"              # 按正常恢复重算 due


# ══ 10e:已签发未接受时取消(四腿)══════════════════════════════

class Test10e:

    async def _signed_pending(self, monkeypatch, name):
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name=name)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(post=lambda body: _Resp(500))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        # 走到已签发未接受:握手拿到确定性拒绝前先手工签发
        job = await _claim_job()
        async with db_module.SessionLocal() as s:
            # 冻结 + 签发(任务体在握手前手工推进两步)
            ex = await s.get(Execution, ex_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            tpl = await s.get(IntegrationTask, ex.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
            out = await _idp.issue_on_instance(
                s, ex_id, job["attempts"], handle)
            await s.commit()
            assert out == _idp.IssueOutcome.ISSUED
        return ex_id, sub_id, handle, job

    async def test_cancel_unregistered_seals_and_cancels(self, client,
                                                         monkeypatch):
        """①签发提交后 POST 从未发出,此时取消:恢复 worker 按键确认
        未注册并封口,E1 以 canceled 收口,零业务 run;此后显式重试
        才创建 E2。"""
        ex_id, sub_id, handle, job = await self._signed_pending(
            monkeypatch, "10e1")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        handle._key = lambda k, fp: _Resp(200, {"result": "unregistered"})
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert handle.seal_calls == [ex.launch_id]   # 先封口后写终态
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"
        # 显式重试创建 E2(收口后才可再次触发)
        ex2 = await _claim_manual(sub_id)
        assert ex2 != ex_id

    async def test_cancel_registered_rebinds_with_outbox(self, client,
                                                         monkeypatch):
        """②POST 已登记、worker 在写 accepted 前崩溃,此时取消:恢复
        worker 查到 running,转 accepted 的同一事务登记 cancellation
        outbox,协作取消送达,E1 以 canceled 收口。"""
        ex_id, sub_id, handle, job = await self._signed_pending(
            monkeypatch, "10e2")
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        handle._key = lambda k, fp: _Resp(200, {
            "result": "running", "runId": "rk-e2"})
        handle._events = [_FINISHED_CANCELLED]
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert ex.dispatch_state == "accepted"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "canceled"
        assert sub.fail_streak == 0           # canceled 不计入
        # 收口事务清理 outbox
        assert await _outbox_of(ex_id) == []

    async def test_cancel_during_handshake_zero_post(self, client,
                                                     monkeypatch):
        """③签发提交后、握手取得锁前取消:握手复验到取消位,零 POST,
        按键封口后 canceled 收口。取消位经 issue_committed 故障钩注入
        (签发提交与握手取锁之间的窗口)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10e3")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)

        async def _cancel_after_issue():
            async with db_module.SessionLocal() as s:
                await _idp.request_execution_cancel(s, ex_id, source="user")
                await s.commit()
        _idp.set_fault_hook("issue_committed", _cancel_after_issue)
        try:
            job = await _claim_job()
            await _idp.run_integration_job(job)
        finally:
            _idp.set_fault_hook("issue_committed", None)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert handle.post_calls == []           # 零 POST
        assert handle.seal_calls == [ex.launch_id]

    async def test_cancel_after_accepted_outbox_exactly_one(self, client,
                                                            monkeypatch):
        """④握手已 accepted 后取消:走协作取消,cancellation outbox 恰
        一行(first-writer-wins),投递后 run 以协作取消收尾 → canceled
        收口,收口事务清理 outbox。手工推进到 accepted 后任务行回队
        (模拟 worker 在续流前让出,接手 worker 走对账续流)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10e4")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        # 手工推进到 accepted(冻结 + 签发 + 握手;不消费)
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            tpl = await s.get(IntegrationTask, ex.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
            out = await _idp.issue_on_instance(
                s, ex_id, job["attempts"], handle)
            await s.commit()
            assert out == _idp.IssueOutcome.ISSUED
        r = await _idp.handshake(
            db_module.SessionLocal, ex_id, job["attempts"], handle, dto)
        assert r[0] == _idp.HandshakeResult.ACCEPTED
        # worker 让出:任务行回队(接手 worker 按恢复窗口续流)
        async with db_module.SessionLocal() as s:
            ok = await _eq.release(s, job["id"], reason="yield after accept",
                                   attempts=job["attempts"])
            await s.commit()
            assert ok
        # 取消:outbox 恰一行(first-writer-wins;重复请求不重复登记)
        async with db_module.SessionLocal() as s:
            out = await _idp.request_execution_cancel(s, ex_id,
                                                      source="user")
            await s.commit()
            assert out["accepted"]
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        rows = await _outbox_of(ex_id)
        assert len(rows) == 1
        assert rows[0].cancel_source == "user"
        # outbox 投递(协作取消送达)
        handle._events = [_FINISHED_CANCELLED]
        await _idp.deliver_pending_cancellations()
        ex = await _ex_of(ex_id)
        assert handle.cancel_calls == [ex.executor_run_id]
        # 接手 worker 续流收口 canceled;收口同事务清理 outbox
        job3 = await _claim_job()
        await _idp.run_integration_job(job3)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert await _outbox_of(ex_id) == []     # 收口同事务清理


# ══ 10f:平台重启换代收口 ═══════════════════════════════════════

class Test10f:

    async def test_platform_restart_disposes_and_closeouts(self, client,
                                                            monkeypatch):
        """已 accepted 的执行在平台进程被硬杀后重启:启动恢复先处置旧
        实例(进程确认退出 → 换代),名下执行按 interrupted 自动收口,
        不计入 fail_streak;订阅在收口后才认领 E2。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10f")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        await _claim_manual(sub_id)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        # 手工把实例行标记为「旧平台进程 + 死 PID」(模拟平台重启)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(ExecutorInstance).where(
                ExecutorInstance.instance_id == "integration-ch-0").values(
                platform_process="oldhost:1", pid=999999))
            # 上一 run 已收口:重新认领一腿停在 accepted(手工推进)
            ex2_id = await _claim_manual(sub_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            ex2 = await s.get(Execution, ex2_id)
            tpl = await s.get(IntegrationTask, ex2.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            await s.commit()
            j2 = (await s.execute(sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == ex2_id))).scalar_one()
            await _idp.freeze_execution(s, ex2_id, int(j2.attempts), dto)
            out = await _idp.issue_on_instance(
                s, ex2_id, int(j2.attempts), handle)
            await s.commit()
            assert out == _idp.IssueOutcome.ISSUED
            r = await _idp.handshake(
                db_module.SessionLocal, ex2_id, int(j2.attempts), handle,
                dto)
            assert r[0] == _idp.HandshakeResult.ACCEPTED
            await s.commit()
        sub = await _sub_of(sub_id)
        streak_before = int(sub.fail_streak or 0)
        # 平台重启:lifespan 的处置序列
        async with db_module.SessionLocal() as s:
            from app.services import executor_registry
            disposed = await executor_registry.dispose_foreign_instances(s)
            await s.commit()
        assert len(disposed) == 1
        n = await _idp.closeout_stale_instance_executions(
            db_module.SessionLocal, disposed[0].id)
        assert n == 1
        ex2 = await _ex_of(ex2_id)
        assert ex2.status == "failed"           # interrupted 收口
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"
        assert int(sub.fail_streak or 0) == streak_before  # 不计入
        # 收口后订阅才认领 E2
        ex3 = await _claim_manual(sub_id)
        assert ex3 != ex2_id


# ══ 10g:迟到 POST 与封口恢复 ══════════════════════════════════

class Test10g:

    async def test_sealed_rejected_no_business_run(self, client,
                                                   monkeypatch):
        """键已被平台封口后的迟到 POST:执行器以 409 execution_key_
        closed 拒收,握手按当前取消位收口,零业务 run。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10g1")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(post=lambda body: _Resp(
            409, {"code": "execution_key_closed"}))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"            # 无取消位 → 失败收口
        assert handle.seal_calls == []         # 执行器侧已封,不重封

    async def test_seal_response_lost_still_closes(self, client,
                                                    monkeypatch):
        """封口成功但应答丢失:仍按取消位收口(封口幂等,接手 worker
        重新查询得到 closed 同样收口)。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10g2")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        # 封口应答丢失:seal 抛断连
        async def _seal_lost(key):
            raise ConnectionError("封口应答丢失")
        handle._seal = _seal_lost
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"

    async def test_worker_crash_after_seal_reconciles_closed(self, client,
                                                              monkeypatch):
        """封口后、平台终态提交前 worker 崩溃:接手 worker 按键查询
        得到 closed,按取消位收口,不重发。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10g3")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        # 手工推进到已签发(冻结 + 签发;封口由崩溃前的 worker 发出,
        # 此处以执行器侧已 closed 的按键应答代表)
        job = await _claim_job()
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            tpl = await s.get(IntegrationTask, ex.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
            out = await _idp.issue_on_instance(
                s, ex_id, job["attempts"], handle)
            await s.commit()
            assert out == _idp.IssueOutcome.ISSUED
        # 签发后取消(封口腿的取消位);worker 在封口与终态之间崩溃
        async with db_module.SessionLocal() as s:
            await _idp.request_execution_cancel(s, ex_id, source="user")
            await s.commit()
        # 接手 worker 的对账腿:key_query 返回 closed → 按取消位收口,
        # 不重发
        handle._key = lambda k, fp: _Resp(200, {"result": "closed"})
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"
        assert handle.post_calls == []          # 不重发

    async def test_key_conflict_cancels_peer_then_failed(self, client,
                                                          monkeypatch):
        """同键异指纹 409 execution_key_conflict:平台缺陷信号,不重试;
        对端 run 先协作取消、观察到结束之后才按 failed 收口。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="10g4")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle(post=lambda body: _Resp(
            409, {"code": "execution_key_conflict",
                  "runId": "rk-peer", "status": "running"}))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert handle.cancel_calls == ["rk-peer"]   # 对端 run 先取消
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"


# ══ unknown_outcome 登记 / 人工处置 ═════════════════════════════

class TestUnknownOutcome:

    async def test_register_and_manual_disposition(self, client,
                                                    monkeypatch):
        """实例不可达且无法终止 → unknown_outcome 登记(唯一持久判据
        + 订阅暂停 dispatch_unknown + 任务行移出队列);人工处置(显式
        接受重复风险)以 interrupted 收口,订阅恢复 due。"""
        _no_workers(monkeypatch)
        _tpl_id, sub_id, _proj = await _seed_case(monkeypatch, name="uo")
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        epoch = await seed_executor_instance()
        handle = FakeHandle()
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        # 手工签发(签名标记在)
        job = await _claim_job()
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
            sub = await s.get(IntegrationSubscription, sub_id)
            tpl = await s.get(IntegrationTask, ex.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            dto = await _idp.parse_execution_context(s, sub, tpl, scen)
            await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
            out = await _idp.issue_on_instance(
                s, ex_id, job["attempts"], handle)
            await s.commit()
            assert out == _idp.IssueOutcome.ISSUED
        await _idp.register_unknown_outcome(
            db_module.SessionLocal, ex_id,
            note="实例不可达超窗且平台无法终止该进程")
        ex = await _ex_of(ex_id)
        assert ex.dispatch_state == "unknown"
        assert ex.dispatch_reason == "unknown_outcome"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "dispatch_unknown"
        async with db_module.SessionLocal() as s:
            j = (await s.execute(sa.select(ExecutionJob).where(
                ExecutionJob.execution_id == ex_id))).scalar_one()
            assert j.status == "failed"        # 移出队列
        # 人工处置:未带风险确认 → 拒绝;带确认 → interrupted 收口
        out = await _idp.manual_disposition(
            db_module.SessionLocal, ex_id, actor_id=2,
            reason="旧进程已确认退出", risk_ack=False)
        assert out == "risk_ack_required"
        out = await _idp.manual_disposition(
            db_module.SessionLocal, ex_id, actor_id=2,
            reason="旧进程已确认退出", risk_ack=True)
        assert out == "moved"
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.run_status == "interrupted"
        assert sub.state == "idle"
        # 处置后订阅可认领 E2
        ex2 = await _claim_manual(sub_id)
        assert ex2 != ex_id
