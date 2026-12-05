"""UPC 阶段 4 切片 4(0076)— 项目删除与外部处置(验收 13;AC-53 实态流转)。

钉住(计划 §切片 4 + 设计 §13.1):

* **0076 迁移腿**:内部进度表(步骤 / 对象台账 / 重试退避 / 恢复点)
  CHECK ×2、(project, step) 唯一、领取索引、FK RESTRICT(进度行先于
  项目行删除)、initiated_by SET NULL;fresh 链守卫空转;downgrade
  对称删表;
* **外部状态机**:active / archived / deleting / delete_failed;
  Deleting 起禁止新写入/授权/执行/调度(管理面 409 ``project_not_
  active``、撤权封闭、_claim_run 调度门);
* **Quiescing**:撤权 + 停调度(paused/project_deleting,已 paused
  不覆盖真实成因)+ 提交后统一取消入口处置运行任务;成员通知同事务;
* **Disposing**:名下非终态 Execution(§13.2 双键)→ DeleteFailed,
  收口后重试;停订阅(删行)、清秘密引用、处置 0075 Token;
* **Verifying**:依赖清零核实(实态)后物理删除,管线行随项目清零,
  ``project.deleted`` 主审计维持 M2 提交后语义;
* **默认私有空间先原子切换默认项**(接替者 = 同主最早活跃空间;审计
  ``project.default_switched`` reason=project_delete);
* **恢复以实态对账**(两崩溃窗口):①外部操作已完成但本地进度未写
  → 续跑不重复取消;②发送成功但 delivered 未写 → 重发同一行,
  接收方按 deliveryId / 稳定键 (projectId, step, object) 去重,
  业务效果唯一;
* **AC-53 实态流转**:delete_failed 拒历史读取(真实删除流转替代
  3C 直写),物理删除后双键悬空腿复验。
"""
from __future__ import annotations

import json

import pytest
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.integration_subscription import IntegrationSubscription
from app.models.project import Project, ProjectMember
from app.models.project_disposal import ProjectDisposalStep
from app.models.webhook_delivery import WebhookDelivery
from sqlalchemy import delete as sa_delete
from sqlalchemy import select, text
from sqlalchemy import update as sa_update

from .helpers import mk_normal_project, role_headers
from .test_access_tokens import _user_id
from .test_migrations import _cfg, _revision, _upgrade_to, temp_schema

CB_URL = "https://cb.example.com/hook"   # 公网可解析,投递面白名单内


# ── 布景助手 ────────────────────────────────────────────────────────
async def _issue_ptoken(client, h, pid: int, **body) -> tuple[int, str]:
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                          json={"name": "s4-t", **body})
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


async def _proj_row(pid: int) -> Project | None:
    async with db_module.SessionLocal() as s:
        return await s.get(Project, pid)


async def _steps(pid: int) -> dict[str, ProjectDisposalStep]:
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(ProjectDisposalStep).where(
            ProjectDisposalStep.project_id == pid))).scalars().all()
        return {r.step: r for r in rows}


async def _audit_actions(pid: int, actions: tuple | None = None) -> list[str]:
    from app.models.permission import AuditLog
    q = select(AuditLog.action).where(
        AuditLog.resource_type == "project",
        AuditLog.resource_id == str(pid))
    if actions:
        q = q.where(AuditLog.action.in_(actions))
    async with db_module.SessionLocal() as s:
        return sorted((await s.execute(q)).scalars().all())


async def _seed_member_admin(username: str, pid: int) -> None:
    """把既有用户补成项目成员管理员(直插;活跃 normal 不变量满足)。"""
    uid = await _user_id(username)
    async with db_module.SessionLocal() as s:
        s.add(ProjectMember(project_id=pid, user_id=uid, role="admin"))
        await s.commit()


async def _seed_running_execution(username: str, pid: int,
                                  scenario_id: str = "sc-s4") -> int:
    """真实双键执行种子(§13.2:project_id + project_uid 均指向真实行)。"""
    from .execution_seed import seed_execution
    uid = await _user_id(username)
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(
            s, scenario_id=scenario_id, owner_id=uid, project_id=pid,
            status="running", total_runs=1, config_json={})
        s.add(ex)
        await s.commit()
        return ex.id


async def _seed_template_and_subs(pid: int, holder: str,
                                  count: int = 2, *,
                                  due: bool = False) -> list[int]:
    """直插模板 + 订阅(布景用:内容闸使正常项目在删除入口不可能带
    模板 —— 订阅停度逻辑用直插布景钉住,恢复/调度门同此)。"""
    from datetime import UTC, datetime, timedelta

    uid = await _user_id(holder)
    ids: list[int] = []
    async with db_module.SessionLocal() as s:
        # (template, holder) 唯一 —— 每条订阅配一个独立模板
        for i in range(count):
            await s.execute(text("""
                INSERT INTO integration_tasks (name, owner_id, token_id,
                  project_id, target_type, target_system, trigger_cron,
                  result_policy, card_template, output_mapping,
                  state_mapping, created_at, updated_at)
                VALUES (:nm, :u, NULL, :p, 'scenario', '', '*/5 * * * *',
                  'latest', 'status', '{}'::jsonb, '{}'::jsonb, now(), now())
                """), {"u": uid, "nm": f"tpl-s4-{pid}-{i}", "p": pid})
            tpl = (await s.execute(text(
                "SELECT id FROM integration_tasks WHERE name = :nm"),
                {"nm": f"tpl-s4-{pid}-{i}"})).scalar_one()
            row = IntegrationSubscription(
                template_id=tpl, holder_id=uid,
                consent_fingerprint=f"fp-s4-{i}", enabled=True,
                state="idle",
                next_run_at=(datetime.now(UTC) - timedelta(minutes=1))
                if due else None)
            s.add(row)
            await s.flush()
            ids.append(row.id)
        await s.commit()
        return ids



# ── A. 0076 迁移腿 ──────────────────────────────────────────────────
def test_migration_0076_progress_table():
    """升级腿:进度表形态(CHECK ×2 / 唯一 / 领取索引 / FK RESTRICT /
    initiated_by SET NULL)+ RESTRICT 整笔拒绝;fresh 链守卫空转;
    downgrade 对称删表。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.exc import IntegrityError

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0075_token_principal")
        # 0001 baseline 按当前模型建表 —— 降回 0075 时代(无本表)再造真腿
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                conn.exec_driver_sql("DROP TABLE project_disposal_steps")
        finally:
            eng.dispose()
        command.upgrade(_cfg(sync_url), "head")
        assert _revision(sync_url) == "0080_server_default_converge"
        eng = create_engine(sync_url)
        try:
            insp = inspect(eng)
            assert insp.has_table("project_disposal_steps")
            cols = {c["name"] for c in insp.get_columns(
                "project_disposal_steps")}
            assert {"id", "project_id", "initiated_by", "step", "status",
                    "attempts", "next_retry_at", "objects", "last_error",
                    "started_at", "finished_at", "created_at",
                    "updated_at"} <= cols
            checks = {c["name"] for c in insp.get_check_constraints(
                "project_disposal_steps")}
            assert {"ck_project_disposal_step",
                    "ck_project_disposal_status"} <= checks
            ixs = {i["name"]: i for i in insp.get_indexes(
                "project_disposal_steps")}
            assert ixs["uq_project_disposal_step"]["column_names"] == [
                "project_id", "step"]
            assert ixs["uq_project_disposal_step"]["unique"] is True
            assert ixs["ix_project_disposal_due"]["column_names"] == [
                "status", "next_retry_at"]
            fks = insp.get_foreign_keys("project_disposal_steps")
            by_col = {f["constrained_columns"][0]: f for f in fks}
            assert (by_col["project_id"]["referred_table"],
                    by_col["project_id"]["options"].get("ondelete")) == (
                "projects", "RESTRICT")
            # NO ACTION 反射为 None(dialect 过滤),有 FK 即可
            assert by_col["initiated_by"]["referred_table"] == "users"
            # RESTRICT 整笔拒绝:进度行在,直接删项目 → 拒
            with eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO users (username, display_name,"
                    " password_hash, role, is_active, is_system, created_at,"
                    " updated_at) VALUES ('s4u', 's4u', 'x', 'user', true,"
                    " false, now(), now())"))
                conn.execute(text(
                    "INSERT INTO projects (project_uid, name, kind,"
                    " description, owner_id, is_default, status,"
                    " created_at) VALUES (:pu, 's4-space', 'private', '',"
                    " (SELECT id FROM users WHERE username = 's4u'), true,"
                    " 'active', now())"),
                    {"pu": "11111111-1111-4111-8111-111111111111"})
            with eng.begin() as conn:
                pid = conn.execute(text(
                    "SELECT id FROM projects WHERE name = 's4-space'"
                )).scalar_one()
                conn.execute(text(
                    "INSERT INTO project_disposal_steps (project_id, step,"
                    " status, attempts, objects, last_error, created_at,"
                    " updated_at) VALUES (:p, 'quiesce', 'pending', 0,"
                    " '{}'::jsonb, '', now(), now())"), {"p": pid})
            done = False
            try:
                with eng.begin() as conn:
                    conn.execute(text(
                        "DELETE FROM projects WHERE name = 's4-space'"))
            except IntegrityError:
                done = True
            assert done, "RESTRICT 未拦截携带进度行的项目直删"
        finally:
            eng.dispose()
        # fresh 链守卫空转(baseline 即终态,再升 head 不重复建)
        command.upgrade(_cfg(sync_url), "head")
        assert _revision(sync_url) == "0080_server_default_converge"
        # downgrade 对称删表
        command.downgrade(_cfg(sync_url), "0075_token_principal")
        eng = create_engine(sync_url)
        try:
            assert not inspect(eng).has_table("project_disposal_steps")
        finally:
            eng.dispose()


# ── B. 清空项目:内联快路径(与 M2 即删等价)────────────────────────
class TestCleanPipeline:
    async def test_normal_project_clean_delete_inline_pipeline(self, client):
        """清空项目 DELETE = 入口提交 + 内联推进当场物理删除:行/成员/
        令牌全清、进度行随项目清零;审计链 delete_started → disposal
        (quiesce)→ disposal(dispose)→ deleted;成员通知同事务在案。"""
        from app.models.permission import Notification
        h = await role_headers(client, "s4_c", role="admin")
        pid = await mk_normal_project("s4-clean", members={"s4_c": "admin"})
        uid = await _user_id("s4_c")
        _tid, _plain = await _issue_ptoken(client, h, pid, name="s4-ctk")
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204
        async with db_module.SessionLocal() as s:
            assert await s.get(Project, pid) is None
            assert (await s.execute(select(ProjectMember.user_id).where(
                ProjectMember.project_id == pid))).scalars().all() == []
            assert (await s.execute(select(AccessToken.id).where(
                AccessToken.project_id == pid))).scalars().all() == []
            assert (await s.execute(select(ProjectDisposalStep.id).where(
                ProjectDisposalStep.project_id == pid))).scalars().all() == []
            notes = (await s.execute(select(Notification).where(
                Notification.user_id == uid,
                Notification.type == "project"))).scalars().all()
            assert any("正在删除" in n.title for n in notes)
        assert await _audit_actions(pid, (
            "project.delete_started", "project.deleted",
            "project.disposal")) == [
            "project.delete_started", "project.deleted",
            "project.disposal", "project.disposal"]


# ── C. DeleteFailed × AC-53 实态流转 × tick 重试 ────────────────────
class TestDeleteFailedAndAc53:
    async def test_open_execution_delete_failed_then_tick_retries(
            self, client):
        """名下非终态 Execution:dispose 步转 DeleteFailed(对象台账 +
        退避);deleting/delete_failed 拒历史读取(真实流转);收口 +
        退避到期 → worker tick 实态续跑物理删除;双键悬空腿复验。"""
        from app.models.execution import Execution
        from app.services.project_disposal import disposal_tick_once
        h = await role_headers(client, "s4_df", role="user")
        r = await client.post("/api/projects", headers=h, json={
            "name": "s4-df-space", "kind": "private"})
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        ex_id = await _seed_running_execution("s4_df", pid)
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204
        steps = await _steps(pid)
        assert steps["quiesce"].status == "done"
        assert steps["dispose"].status == "failed"
        assert steps["dispose"].last_error == "open_executions"
        assert steps["dispose"].objects == [
            {"type": "execution", "ids": [ex_id]}]
        assert steps["dispose"].next_retry_at is not None
        assert steps["dispose"].attempts == 1
        proj = await _proj_row(pid)
        assert proj is not None and proj.status == "delete_failed"
        # AC-53 实态:delete_failed 拒历史读取(所有者本人亦拒)
        r = await client.get(f"/api/executions/{ex_id}", headers=h)
        assert r.status_code == 404
        # 可查询通道:项目行暴露外部状态(所有者可见,对账入口)
        r = await client.get(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 200
        assert r.json()["status"] == "delete_failed"
        # 收口(取消已外部生效)+ 退避记账清零(模拟时间流逝)→ tick
        async with db_module.SessionLocal() as s:
            await s.execute(sa_update(Execution).where(
                Execution.id == ex_id).values(status="canceled"))
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid).values(
                next_retry_at=None))
            await s.commit()
        assert await disposal_tick_once() >= 1
        assert await _proj_row(pid) is None
        steps = await _steps(pid)
        assert steps == {}                       # 管线行随项目清零
        # AC-53 物理删除腿(真实删除流转):双键悬空 → 404
        r = await client.get(f"/api/executions/{ex_id}", headers=h)
        assert r.status_code == 404
        assert "project.deleted" in await _audit_actions(pid)


# ── D. 恢复以实态对账(两崩溃窗口)─────────────────────────────────
class TestReconcile:
    async def test_crash_window_external_done_progress_missing(
            self, client, monkeypatch):
        """窗口①:外部操作(取消)已完成但本地进度未写 —— 恢复按实态
        对账:执行已终态则统一取消入口零调用(不重复取消/撤权)。"""
        import app.services.integration_dispatch as id_mod
        from app.models.execution import Execution
        from app.services.project_disposal import advance_project
        h = await role_headers(client, "s4_rw", role="user")
        r = await client.post("/api/projects", headers=h, json={
            "name": "s4-rw-space", "kind": "private"})
        pid = r.json()["id"]
        ex_id = await _seed_running_execution("s4_rw", pid, "sc-s4-rw")
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204
        assert (await _proj_row(pid)).status == "delete_failed"
        # 外部完成:执行已收口(取消生效),dispose 进度仍停在断点
        async with db_module.SessionLocal() as s:
            await s.execute(sa_update(Execution).where(
                Execution.id == ex_id).values(status="canceled"))
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid).values(
                next_retry_at=None))
            await s.commit()
        calls: list[int] = []

        async def _counting(db, ids, **kw):
            calls.extend(ids)
            return 0

        monkeypatch.setattr(id_mod, "cancel_open_executions", _counting)
        st = await advance_project(db_module.SessionLocal, pid)
        assert st == "deleted"
        assert calls == []                       # 实态对账:零重复取消
        assert await _proj_row(pid) is None

    async def test_crash_window_send_ok_delivered_missing_resend_dedupe(
            self, client, monkeypatch):
        """窗口②:发送成功但 delivered 未写 → 重发同一行;接收方按
        ``deliveryId``(= 行 id,``X-Gimbal-Delivery``)与稳定键
        ``(projectId, step, object)`` 去重,业务效果唯一。"""
        import httpx
        from app.services import webhook_outbox as wo

        from .inbound_fixtures import allow_delivery_hosts
        h = await role_headers(client, "s4_ow", role="admin")
        pid = await mk_normal_project("s4-ob", members={"s4_ow": "admin"})
        allow_delivery_hosts(monkeypatch)   # 建令牌即校验回调白名单
        tid, _plain = await _issue_ptoken(client, h, pid, name="s4-obtk",
                                          callbackUrl=CB_URL)
        await _seed_running_execution("s4_ow", pid, "sc-s4-ob")
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204              # delete_failed(执行未收口)
        qstep = await _steps(pid)
        dids = [i for o in qstep["quiesce"].objects
                if o.get("type") == "webhook_delivery"
                for i in o.get("ids", [])]
        assert len(dids) == 1                    # quiesce 同事务写的 outbox 行
        # 令牌仍存活(delete_failed 期间)→ 行可领取
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            assert tok is not None
        allow_delivery_hosts(monkeypatch)
        seen: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(json.loads(request.content))
            return httpx.Response(200)

        real_async_client = httpx.AsyncClient

        class _FakeAC:
            def __init__(self, **kw):
                self._inner = real_async_client(
                    transport=httpx.MockTransport(handler))

            async def __aenter__(self):
                return self._inner

            async def __aexit__(self, *exc):
                await self._inner.aclose()

        monkeypatch.setattr(wo.httpx, "AsyncClient", _FakeAC)
        # 第一拍:发送成功,回写前崩溃(delivered 未写)
        real_writeback = wo._writeback

        async def _crash_writeback(factory, job, ok, err):
            raise RuntimeError("crash before delivered")

        monkeypatch.setattr(wo, "_writeback", _crash_writeback)
        with pytest.raises(RuntimeError):
            await wo.delivery_once(db_factory=db_module.SessionLocal)
        async with db_module.SessionLocal() as s:
            row = await s.get(WebhookDelivery, dids[0])
            assert row.status == "pending"       # delivered 未写
            assert row.attempts == 0
        # 第二拍:回写恢复 → 重发同一行(同 deliveryId 同字节)。领取
        # 租约在第一拍已续期(真实世界等租约到期;测试把租约清零缩短窗口)
        monkeypatch.setattr(wo, "_writeback", real_writeback)
        async with db_module.SessionLocal() as s:
            await s.execute(sa_update(WebhookDelivery).where(
                WebhookDelivery.id == dids[0]).values(next_retry_at=None))
            await s.commit()
        n = await wo.delivery_once(db_factory=db_module.SessionLocal)
        assert n == 1
        async with db_module.SessionLocal() as s:
            row = await s.get(WebhookDelivery, dids[0])
            assert row.status == "delivered"
        # 接收方视角:两次投递同一 deliveryId + 同一稳定键 → 去重后
        # 业务效果唯一
        assert len(seen) == 2
        assert seen[0]["deliveryId"] == seen[1]["deliveryId"] == dids[0]
        assert seen[0]["event"] == "project.disposal"
        keys = {json.dumps(b["dedupeKey"], sort_keys=True) for b in seen}
        assert len(keys) == 1
        assert seen[0]["dedupeKey"] == {
            "projectId": pid, "step": "quiesce",
            "object": {"type": "project", "id": pid}}


# ── E. Quiescing 对账:暂停幂等,不覆盖真实成因 ─────────────────────
class TestQuiesceReconcile:
    async def test_pause_reconcile_preserves_existing_reason(self, client):
        """已 paused(made_private)的订阅不覆盖真实成因;idle 的按
        project_deleting 暂停并清 due;成员撤权一次到位。"""
        from app.services.project_disposal import (
            _run_quiesce,
            start_disposal,
        )
        await role_headers(client, "s4_qr", role="admin")
        pid = await mk_normal_project("s4-qr", members={"s4_qr": "admin"})
        uid = await _user_id("s4_qr")
        sub_ids = await _seed_template_and_subs(pid, "s4_qr")
        async with db_module.SessionLocal() as s:
            await s.execute(sa_update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_ids[0])
                .values(state="paused", paused_reason="made_private"))
            await s.commit()
            # 入口段(服务直调,布景可控)
            from app.models.user import User
            actor = await s.get(User, uid)
            proj = await s.get(Project, pid)
            await start_disposal(s, actor, proj)
            await s.commit()
        r = await _run_quiesce(db_module.SessionLocal, pid)
        assert r == "done"
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(select(IntegrationSubscription).where(
                IntegrationSubscription.id.in_(sub_ids)))).scalars().all()
            by_id = {r_.id: r_ for r_ in rows}
            assert by_id[sub_ids[0]].paused_reason == "made_private"
            assert by_id[sub_ids[1]].paused_reason == "project_deleting"
            assert by_id[sub_ids[1]].state == "paused"
            assert by_id[sub_ids[1]].next_run_at is None
            assert (await s.execute(select(ProjectMember.user_id).where(
                ProjectMember.project_id == pid))).scalars().all() == []
        # 步进账:对象台账记录订阅 ids;通知/审计同事务在案
        qstep = await _steps(pid)
        assert qstep["quiesce"].status == "done"
        assert {"type": "subscription", "ids": sub_ids} in \
            qstep["quiesce"].objects
        assert await _audit_actions(pid, ("project.disposal",)) == [
            "project.disposal"]
        # 收尾:布景模板是内容(真实入口的内容闸不允许带模板进入删除
        # —— 服务直调布景先收口),subs 在 dispose 删行、项目物理删除
        async with db_module.SessionLocal() as s:
            await s.execute(text(
                "DELETE FROM integration_subscriptions WHERE template_id IN"
                " (SELECT id FROM integration_tasks WHERE project_id = :p)"),
                {"p": pid})
            await s.execute(text(
                "DELETE FROM integration_tasks WHERE project_id = :p"),
                {"p": pid})
            await s.commit()
        from app.services.project_disposal import advance_project
        assert await advance_project(db_module.SessionLocal, pid) == "deleted"


# ── F. Verifying 依赖清零核实(实态)→ DeleteFailed → 续跑 ───────────
class TestVerifyDeps:
    async def test_deps_block_records_and_resumes(self, client):
        """核实非零(恢复台账行残留)→ delete_failed 记 deps 清单;
        依赖清零后 tick 续跑物理删除 —— 核实以实态为准,进度行只定位。"""
        from app.models.scenario_asset_import import ScenarioAssetImport
        from app.models.user import User
        from app.services.project_disposal import (
            disposal_tick_once,
            start_disposal,
        )
        await role_headers(client, "s4_vd", role="admin")
        pid = await mk_normal_project("s4-vd", members={"s4_vd": "admin"})
        uid = await _user_id("s4_vd")
        async with db_module.SessionLocal() as s:
            actor = await s.get(User, uid)
            proj = await s.get(Project, pid)
            await start_disposal(s, actor, proj)
            await s.commit()
            # 杂散依赖:恢复台账行(入口 API 面会收口;服务直调布景绕过
            # 入口 —— verify 按实态把它逮出来)
            s.add(ScenarioAssetImport(
                project_id=pid, package_id="pkg-s4",
                source_scenario_id="sc-s4", request_digest="d" * 8,
                restored_scenario_id="sc-s4"))
            await s.commit()
        from app.services.project_disposal import advance_project
        st = await advance_project(db_module.SessionLocal, pid)
        assert st == "delete_failed"
        vstep = await _steps(pid)
        assert vstep["verify"].status == "failed"
        assert vstep["verify"].last_error == "deps:ledger"
        assert vstep["verify"].objects == [{"type": "ledger", "count": 1}]
        assert (await _proj_row(pid)).status == "delete_failed"
        # 依赖清零(杂散台账行收口)+ 退避到期 → tick 物理删除
        async with db_module.SessionLocal() as s:
            await s.execute(sa_delete(ScenarioAssetImport).where(
                ScenarioAssetImport.project_id == pid))
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid).values(
                next_retry_at=None))
            await s.commit()
        assert await disposal_tick_once() >= 1
        assert await _proj_row(pid) is None
        assert "project.deleted" in await _audit_actions(pid)


# ── G. 默认私有空间:先原子切换默认项 ───────────────────────────────
class TestDefaultSwitch:
    async def test_default_space_switch_atomic_on_delete(self, client):
        """默认空间删除 = 原子切换到同主最早活跃空间(审计带 reason)
        → 空间删除;接替者成为唯一默认(§4 不变式保持)。"""
        from app.models.permission import AuditLog
        h = await role_headers(client, "s4_ds", role="user")
        async with db_module.SessionLocal() as s:
            uid = await _user_id("s4_ds")
            default_pid = (await s.execute(select(Project.id).where(
                Project.kind == "private", Project.owner_id == uid,
                Project.is_default.is_(True)))).scalar_one()
        r = await client.post("/api/projects", headers=h, json={
            "name": "s4-second", "kind": "private"})
        assert r.status_code == 201, r.text
        pid2 = r.json()["id"]
        r = await client.delete(f"/api/projects/{default_pid}", headers=h)
        assert r.status_code == 204
        async with db_module.SessionLocal() as s:
            assert await s.get(Project, default_pid) is None
            survivor = await s.get(Project, pid2)
            assert survivor.is_default is True
            row = (await s.execute(select(AuditLog).where(
                AuditLog.action == "project.default_switched",
                AuditLog.resource_id == str(pid2)))).scalars().one()
            assert row.detail.get("fromProjectId") == default_pid
            assert row.detail.get("reason") == "project_delete"


# ── H. Deleting 起禁止新写入/授权/执行/调度 ─────────────────────────
class TestDeletingBlocksFaces:
    async def test_blocked_pipeline_closes_write_authorize_schedule(
            self, client):
        """delete_failed 管线期:令牌管理面对已撤权的原成员 404(A5
        判序族③:成员判定先于状态闸,不可见恒 404)、对窗口期仍在册的
        成员 409 ``project_not_active``(先于角色判定);成员授权面封闭
        (撤权后不可见 404);到期订阅被调度门拒绝(项目非 active 不
        认领,订阅保持 idle)。"""
        from app.services.integration_dispatch import claim_scheduled
        h = await role_headers(client, "s4_bg", role="admin")
        pid = await mk_normal_project("s4-blk", members={"s4_bg": "admin"})
        await _seed_running_execution("s4_bg", pid, "sc-s4-blk")
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204              # delete_failed
        # 新令牌写入:quiesce 已撤权 → 非成员不可见恒 404(修前 409 +
        # 具体状态,把生命周期当探针)
        r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                              json={"name": "blk"})
        assert r.status_code == 404
        assert r.json()["detail"]["code"] == "not_found"
        # 授权写:quiesce 已撤权 → 管理面对原成员管理员封闭(不可见 404)
        uid = await _user_id("s4_bg")
        r = await client.post(f"/api/projects/{pid}/members", headers=h,
                              json={"userId": uid, "role": "admin"})
        assert r.status_code == 404
        # 成员撞状态闸:409(先于角色判定,确定性)—— 直写补回成员行,
        # 布景「入口与撤权之间的窗口」(管线期成员行不再经 API 写入)
        await _seed_member_admin("s4_bg", pid)
        r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                              json={"name": "blk"})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "project_not_active"
        # 调度门:到期订阅 + 项目非 active → 不认领
        sub_ids = await _seed_template_and_subs(pid, "s4_bg", count=1,
                                                due=True)
        async with db_module.SessionLocal() as db:
            claimed = await claim_scheduled(db)
        assert claimed == []
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(select(IntegrationSubscription).where(
                IntegrationSubscription.id.in_(sub_ids)))).scalars().all()
            assert all(r_.state == "idle" for r_ in rows)
