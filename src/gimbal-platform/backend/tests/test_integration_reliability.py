"""S3 + S2 修复(修复方案 2026-11-01 §6/§7):执行与投递可靠性。

S3(UPC 3B 改形):墙钟到期只登记协作取消,单行异常不波及同批;
S2:投递三段式 —— 短事务领取(投递租约)+ 令牌分组并发发送 + 逐行
回写;慢接收端不队头阻塞,同令牌组内按 id 串行(v4 领取键 token_id)。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from app.core import db as db_module
from app.models.integration_subscription import (
    IntegrationSubscription,
)
from app.models.integration_task import IntegrationTask
from app.models.webhook_delivery import WebhookDelivery
from app.services import integration_runner as ir
from app.services import webhook_outbox as wo

from .helpers import register_and_login
from .inbound_fixtures import (
    allow_delivery_hosts,
    mk_pending,
    mk_token,
)
from .inbound_fixtures import (
    mk_task_pair as _mk_pair,
)


class TestS3RecoverStuck:
    """UPC 3B 改形:running_since 租约回收退役 —— 墙钟按执行的
    accepted_at 扫(含模板已删分支),到期只登记协作取消(取消位 +
    cancellation outbox 来源 timeout),不写终态;单行异常不波及同批。"""

    async def _seed_accepted(self, *, name, removed_tpl=False):
        from app.models.execution import Execution, ExecutionJob
        from app.models.project import Project
        tpl_id, inst_id, _owner = await _mk_pair(name=name)
        old = datetime.now(UTC) - timedelta(
            seconds=ir.RUN_LEASE_SECONDS + 60)
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tpl_id)
            if removed_tpl:
                tpl.removed_at = datetime.now(UTC)
            inst = await s.get(IntegrationSubscription, inst_id)
            proj = await s.get(Project, tpl.project_id)                 if tpl.project_id is not None else None
            ex = Execution(
                status="running", source_type="integration_subscription",
                source_id=str(inst_id), subscription_id=inst_id,
                template_id=tpl_id, template_revision=tpl.revision or 1,
                principal_id_snapshot=inst.holder_id or 0,
                project_id_snapshot=tpl.project_id,
                project_uid_snapshot=(proj.project_uid
                                      if proj is not None else None),
                source_revision=f"tpl:{tpl.revision or 1}:fp:"
                                f"{inst.consent_fingerprint or ''}",
                dispatch_state="accepted", launch_id=f"s3-{name}",
                executor_instance_id=1, executor_instance_epoch=1,
                executor_run_id=f"run-{name}", accepted_at=old,
                total_runs=1)
            s.add(ex)
            await s.flush()
            s.add(ExecutionJob(
                execution_id=ex.id, kind="integration", status="running",
                payload={"execution_id": ex.id,
                         "subscription_id": inst_id}))
            await s.commit()
            return ex.id, inst_id

    async def test_second_row_survives_first_row_failure(
            self, client, monkeypatch):
        """同批两行:第一行登记取消中途抛异常 → 第二行照常登记
        (单行异常不波及同批;两行都不写终态)。"""
        from app.services import integration_dispatch as _idp
        ex_a, _ = await self._seed_accepted(name="s3-a")
        ex_b, _ = await self._seed_accepted(name="s3-b")
        calls = {"n": 0}
        orig = _idp.request_execution_cancel

        async def _flaky(db, execution_id, *, source="user",
                          snapshot=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("db blip")
            return await orig(db, execution_id, source=source,
                               snapshot=snapshot)

        monkeypatch.setattr(_idp, "request_execution_cancel", _flaky)
        async with db_module.SessionLocal() as db:
            n = await _idp.sweep_wall_clock(db)
        assert n == 1                     # 只有第二行登记成功
        from app.models.execution import Execution as _Ex
        async with db_module.SessionLocal() as s:
            assert (await s.get(_Ex, ex_a)).status == "running"
            assert (await s.get(_Ex, ex_b)).status == "running"

    async def test_template_removed_row_commits_independently(self, client):
        """墙钟含模板已删分支:模板移除的执行照常登记协作取消。"""
        from app.models.execution import Execution as _Ex
        from app.services import integration_dispatch as _idp
        ex_id, _inst = await self._seed_accepted(name="s3-c",
                                                 removed_tpl=True)
        async with db_module.SessionLocal() as db:
            n = await _idp.sweep_wall_clock(db)
        assert n == 1
        async with db_module.SessionLocal() as s:
            assert (await s.get(_Ex, ex_id)).status == "running"


# ── S2:投递三段式 ────────────────────────────────────────────────


class _Resp:
    def __init__(self, code):
        self.status_code = code


class _SlowClient:
    """按 URL 延迟的替身:slow 主机挂起,快主机即时返回。"""

    events: list[tuple[str, float]] = []

    def __init__(self, *a, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, *, content=None, headers=None):
        import time as _t
        if "slow" in url:
            await asyncio.sleep(2.0)
        _SlowClient.events.append((url, _t.monotonic()))
        return _Resp(200)


class TestS2DeliveryLoop:
    async def test_slow_alias_does_not_block_others(
            self, client, monkeypatch):
        """令牌 A 的接收端挂起 2s,令牌 B 的投递不受阻(并发)。"""
        allow_delivery_hosts(monkeypatch)
        await register_and_login(client, "rl_slow", "pw123456")
        await register_and_login(client, "rl_fast", "pw123456")
        from tests.test_integration import _uid_of

        slow_tid, _ = await mk_token(name="slow",
                                      principal_id=await _uid_of("rl_slow"),
                                      callback_url="https://slow.example/cb",
                                      callback_secret="s")
        fast_tid, _ = await mk_token(name="fast",
                                      principal_id=await _uid_of("rl_fast"),
                                      callback_url="https://fast.example/cb",
                                      callback_secret="s")
        await mk_pending(token_id=slow_tid,
                          url="https://slow.example/cb")
        await mk_pending(token_id=fast_tid,
                          url="https://fast.example/cb")
        _SlowClient.events.clear()
        monkeypatch.setattr(wo.httpx, "AsyncClient", _SlowClient)
        t0 = asyncio.get_event_loop().time()
        n = await wo.delivery_once()
        assert n == 2
        fast_done = [t for u, t in _SlowClient.events if "fast" in u][0]
        assert fast_done - t0 < 1.5       # 未被慢组拖住

    async def test_same_alias_serial_by_id(self, client, monkeypatch):
        """同一令牌的两行按 id 顺序发送。"""
        allow_delivery_hosts(monkeypatch)
        await register_and_login(client, "rl_serial", "pw123456")
        from tests.test_integration import _uid_of

        tid, _ = await mk_token(name="serial",
                                principal_id=await _uid_of("rl_serial"),
                                callback_url="https://cb.example.local/1",
                                callback_secret="s")
        first = await mk_pending(token_id=tid,
                                  url="https://cb.example.local/1")
        second = await mk_pending(token_id=tid,
                                   url="https://cb.example.local/2")
        _SlowClient.events.clear()
        monkeypatch.setattr(wo.httpx, "AsyncClient", _SlowClient)
        await wo.delivery_once()
        urls = [u for u, _ in _SlowClient.events]
        assert urls == ["https://cb.example.local/1",
                        "https://cb.example.local/2"]
        assert first < second

    async def test_delivery_lease_reclaim_after_crash(
            self, client, monkeypatch):
        """发送中进程退出(不回写)→ 投递租约到期后被重新领取。"""
        await register_and_login(client, "rl_lease", "pw123456")
        from tests.test_integration import _uid_of

        tok_tid, _ = await mk_token(name="lease",
                                     principal_id=await _uid_of("rl_lease"))
        row_id = await mk_pending(token_id=tok_tid)
        # 只领取、发送阶段整体失败(模拟崩溃:进程在 writeback 前退出)
        jobs = await wo._claim(db_module.SessionLocal)
        assert len(jobs) == 1
        async with db_module.SessionLocal() as s:
            row = await s.get(WebhookDelivery, row_id)
            assert row.status == "pending"       # 仍是 pending
            assert row.attempts == 0             # 未计数
            lease_until = row.next_retry_at
            assert lease_until is not None
        # 租约内不重领
        assert await wo._claim(db_module.SessionLocal) == []
        # 租约到期 → 重新领取
        async with db_module.SessionLocal() as s:
            row = await s.get(WebhookDelivery, row_id)
            row.next_retry_at = datetime.now(UTC) - timedelta(
                seconds=1)
            await s.commit()
        assert len(await wo._claim(db_module.SessionLocal)) == 1

    async def test_concurrent_claim_sends_once(self, client, monkeypatch):
        allow_delivery_hosts(monkeypatch)
        await register_and_login(client, "rl_once", "pw123456")
        from tests.test_integration import _uid_of

        once_tid, _ = await mk_token(name="once",
                                     principal_id=await _uid_of("rl_once"),
                                     callback_secret="s")
        await mk_pending(token_id=once_tid)
        calls = {"n": 0}

        class _Count:
            def __init__(self, *a, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, *, content=None, headers=None):
                calls["n"] += 1
                return _Resp(200)

        monkeypatch.setattr(wo.httpx, "AsyncClient", _Count)
        await asyncio.gather(wo.delivery_once(), wo.delivery_once())
        assert calls["n"] == 1
