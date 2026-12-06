"""私有空间转移(私有空间与协作项目补全 · 切片 2;``POST /projects/{id}/transfer``)。

钉住:

* **门与错误码**(表 C 新键 ``project.transfer``,只有私有空间属主):他人与
  平台 Admin+ 一律 404;协作项目 / 公共库 409 ``project_kind_not_transferable``;
  归档 409 ``project_not_active``;受让人不存在 / 已停用 / 系统账号 / 本人
  422 ``transfer_to_invalid``;受让人同名 409 ``project_name_taken``;默认
  空间没有接替 409 ``default_space_protected``;
* **按 ID 逐个验证**:转移后原属主凭着已知的 ID 对这个空间里的场景、场景集、
  报告定义、集成模板,读、改、执行、分享、项目面入口全部失效;新属主全部可用;
* **运行面一并收口**:模板上的令牌绑定与回调地址覆盖清掉、原属主的订阅暂停
  (原因 ``made_private``)、名下非终态执行置取消位、没投递的回调行作废
  (不按令牌,别的订阅的行不动)、在途的加入申请撤回、最近访问删掉;
* **一个事务**:中途失败整体回滚,各项原样,没有审计行与通知行;先于提交写进
  进程的取消提示一并撤回;
* 批准时复核原件仍在申请人名下(与转移同一瞬间创建的在途申请,撤回面拦不住);
* 库层的死锁 / 序列化失败 / 空间名唯一索引竞态映射为 409。

并发(真库两个连接 + 屏障)与四种交错顺序在
``tests/test_project_space_transfer_concurrency.py``。
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.execution import ExecutionJob
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.permission import AuditLog, Notification
from app.models.project import Project
from app.models.project_promotion import ProjectPromotion
from app.models.recent_visit import RecentVisit
from app.models.report_definition import ReportDefinitionRow
from app.models.suite import Suite
from app.models.user import User
from app.models.webhook_delivery import WebhookDelivery
from app.routers import projects as projects_mod
from app.services import execution_queue as _eq
from app.services import integration_dispatch as _idp
from app.services import webhook_outbox
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import (
    NIGHT_ADMIN,
    default_space_id,
    make_draft,
    mk_normal_project,
    role_headers,
    seed_service_runtime,
)
from tests.inbound_fixtures import mk_token, seed_platform_user

_STEPS = [{
    "kind": "step",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]
_CB = "https://cb.example.com/hook"
_CONFLICT = [{"service": "svc", "path": "$.a",
              "sourceValue": "s", "projectValue": "p"}]


# ── 布景助手 ────────────────────────────────────────────────────────
async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _row(model, rid):
    async with db_module.SessionLocal() as s:
        return await s.get(model, rid)


async def _mk_space(client, headers, name: str) -> int:
    r = await client.post("/api/projects", headers=headers,
                          json={"name": name, "kind": "private"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _transfer(client, headers, pid: int, to_uid: int):
    return await client.post(f"/api/projects/{pid}/transfer", headers=headers,
                             json={"toUserId": to_uid})


def _code(r) -> tuple[int, str | None]:
    detail = r.json().get("detail") if r.content else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _seed_rich(client, owner: str, target: str, tag: str) -> dict:
    """「带运行面」的空间:场景、直插模板(绑令牌 + 回调地址覆盖)、订阅、一条
    已认领的执行、待投递回调行、一条在途加入申请、最近访问。原属主在自己
    的默认空间里另有一个同款模板(令牌不同)做对照。返回全部 id。"""
    h_owner = await role_headers(client, owner)
    await role_headers(client, target)
    uid_owner, uid_target = await _uid(owner), await _uid(target)
    await seed_service_runtime("svc")
    pid = await _mk_space(client, h_owner, f"空间-{tag}")
    sid = f"sc-{tag}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_owner,
                          json=make_draft(sid, steps=_STEPS))
    assert r.status_code == 201, r.text
    tid, _ = await mk_token(principal_id=uid_owner, name=f"tok-{tag}",
                            callback_url=_CB, callback_secret="s" * 32)
    other_tid, _ = await mk_token(principal_id=uid_owner, name=f"tok2-{tag}",
                                  callback_url=_CB, callback_secret="s" * 32)
    npid = await mk_normal_project(f"pst-n-{tag}", {owner: "member"})
    async with db_module.SessionLocal() as s:
        other_space = await default_space_id(s, uid_owner)
        tpl = IntegrationTask(
            name=f"任务-{tag}", owner_id=uid_owner, project_id=pid,
            scenario_id=sid, token_id=tid, callback_path_override="/hook",
            trigger_cron="*/5 * * * *", result_policy="latest")
        other_tpl = IntegrationTask(
            name=f"别的任务-{tag}", owner_id=uid_owner, project_id=other_space,
            scenario_id=sid, token_id=other_tid,
            trigger_cron="*/5 * * * *", result_policy="latest")
        s.add_all([tpl, other_tpl])
        await s.flush()
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=uid_owner, enabled=True,
            state="idle", consent_fingerprint=f"fp-{tag}",
            next_run_at=datetime.now(UTC))
        other_sub = IntegrationSubscription(
            template_id=other_tpl.id, holder_id=uid_owner, enabled=True,
            state="idle", consent_fingerprint=f"fp2-{tag}",
            next_run_at=datetime.now(UTC))
        s.add_all([sub, other_sub])
        await s.flush()
        promo = ProjectPromotion(
            project_id=npid, kind="scenario", source_id=sid,
            applicant_id=uid_owner, status="pending", conflicts=_CONFLICT)
        s.add_all([
            promo,
            RecentVisit(principal_id=uid_owner, kind="project",
                        object_id=str(pid), project_id=pid),
            RecentVisit(principal_id=uid_owner, kind="scenario",
                        object_id=sid, project_id=pid),
            RecentVisit(principal_id=uid_owner, kind="project",
                        object_id=str(other_space), project_id=other_space),
            RecentVisit(principal_id=uid_target, kind="project",
                        object_id=str(other_space), project_id=other_space),
        ])
        # 待投递回调:两条挂在本空间的订阅上;第三条挂在别的订阅上,令牌相同
        # —— 作废按订阅不按令牌,它必须留下
        for sub_id, ev in ((sub.id, "integration.run_finished"),
                           (sub.id, "integration.paused"),
                           (other_sub.id, "integration.run_finished")):
            s.add(WebhookDelivery(
                token_id=tid, token_name=f"tok-{tag}", event_type=ev,
                subscription_id=sub_id, url=_CB, body="{}",
                status="pending", attempts=0))
        await s.commit()
        ex_id = await _idp.claim_manual(s, sub)
    return {"pid": pid, "sid": sid, "tid": tid, "tpl": tpl.id, "sub": sub.id,
            "other_tid": other_tid, "other_sub": other_sub.id,
            "other_tpl": other_tpl.id, "other_space": other_space,
            "ex": ex_id, "promo": promo.id, "npid": npid,
            "owner": uid_owner, "target": uid_target, "h_owner": h_owner}


async def _notifications(uid: int, type_: str = "resource_transferred") -> list:
    async with db_module.SessionLocal() as s:
        rows = await s.execute(
            select(Notification)
            .where(Notification.user_id == uid, Notification.type == type_)
            .order_by(Notification.id))
        return list(rows.scalars().all())


async def _audit_rows(action: str, resource_id: int | None = None) -> list:
    async with db_module.SessionLocal() as s:
        q = select(AuditLog).where(AuditLog.action == action)
        if resource_id is not None:
            q = q.where(AuditLog.resource_id == str(resource_id))
        rows = await s.execute(q.order_by(AuditLog.id))
        return list(rows.scalars().all())


async def _cancel_bit(ex_id: int) -> bool:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(ExecutionJob.cancel_requested).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()


async def _state(v: dict) -> dict:
    """「转移前后必须原样」的全量快照(回滚用例比它)。"""
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, v["pid"])
        tpl = await s.get(IntegrationTask, v["tpl"])
        sub = await s.get(IntegrationSubscription, v["sub"])
        promo = await s.get(ProjectPromotion, v["promo"])

        async def all_rows(stmt):
            return (await s.execute(stmt)).all()

        defaults = sorted(await all_rows(select(
            Project.owner_id, Project.is_default).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id.in_((v["owner"], v["target"])))))
        deliveries = [(d.id, d.status, d.last_error) for d in (
            await s.execute(select(WebhookDelivery).order_by(
                WebhookDelivery.id))).scalars()]
        visits = list((await s.execute(select(RecentVisit.id).order_by(
            RecentVisit.id))).scalars())
        scen = (await s.execute(select(
            ComposerScenario.owner_id, ComposerScenario.owner_name).where(
            ComposerScenario.scenario_id == v["sid"]))).one()
        audits = list((await s.execute(select(AuditLog.action).order_by(
            AuditLog.id))).scalars())
        notes = (await s.execute(select(
            Notification.user_id, Notification.type).order_by(
            Notification.id))).all()
    return {
        "owner": proj.owner_id, "default": proj.is_default,
        "defaults": defaults,
        "tpl": (tpl.owner_id, tpl.token_id, tpl.callback_path_override),
        "sub": (sub.state, sub.paused_reason, sub.last_error),
        "cancel": await _cancel_bit(v["ex"]),
        "promo": promo.status,
        "deliveries": deliveries,
        "visits": visits,
        "scen": scen,
        "audits": audits,
        "notes": notes,
    }


# ══ 门与错误码 ════════════════════════════════════════════════════
class TestGateAndCodes:
    async def test_only_the_owner_sees_the_endpoint(self, client):
        h_other = await role_headers(client, "gc_other")
        h_admin = await role_headers(client, "gc_admin", role="admin")
        h_super = await role_headers(client, "gc_super", role="super_admin")
        h_owner = await role_headers(client, "gc_own")
        pid = await _mk_space(client, h_owner, "别人的空间")
        uid_other, uid_owner = await _uid("gc_other"), await _uid("gc_own")
        # 可见性 404 对谁都一样,不泄露存在性;判序在容器约束之前(协作项目
        # 与公共库人人可见,所以是 409 —— 见下一条)
        for who, h in (("普通用户", h_other), ("平台 admin", h_admin),
                       ("超管", h_super)):
            r = await _transfer(client, h, pid, uid_other)
            assert _code(r) == (404, "not_found"), (who, r.status_code, r.text)
        # 原属主自己:门放行,停在受让人复核
        r = await _transfer(client, h_owner, pid, uid_owner)
        assert _code(r) == (422, "transfer_to_invalid"), r.text
        assert (await _row(Project, pid)).owner_id == uid_owner

    async def test_normal_and_public_are_not_transferable(self, client):
        h_owner = await role_headers(client, "gc_pad")
        await role_headers(client, "gc_tgt")
        uid_target = await _uid("gc_tgt")
        npid = await mk_normal_project("gc-n", {"gc_pad": "admin"})
        pub = next(p for p in (await client.get(
            "/api/projects", headers=h_owner)).json() if p["kind"] == "public")
        for what, pid in (("协作项目", npid), ("公共库", pub["id"])):
            r = await _transfer(client, h_owner, pid, uid_target)
            assert _code(r) == (409, "project_kind_not_transferable"), (what, r.text)

    async def test_archived_space_is_not_active(self, client):
        h = await role_headers(client, "gc_arch")
        uid = await _uid("gc_arch")
        await role_headers(client, "gc_t")
        pid = await _mk_space(client, h, "归档的")
        r = await client.post(f"/api/projects/{pid}/archive", headers=h)
        assert r.status_code == 200, r.text
        r = await _transfer(client, h, pid, await _uid("gc_t"))
        assert _code(r) == (409, "project_not_active"), r.text
        assert (await _row(Project, pid)).owner_id == uid

    async def test_invalid_transferee_variants(self, client):
        h_owner = await role_headers(client, "gc_inv")
        uid_owner = await _uid("gc_inv")
        pid = await _mk_space(client, h_owner, "待转")
        h_admin = await role_headers(client, "gc_inv_adm", role="super_admin")
        r = await _transfer(client, h_owner, pid, 999_999)          # 不存在
        assert _code(r) == (422, "transfer_to_invalid"), r.text
        await role_headers(client, "gc_inv_off")                     # 已停用
        r = await client.patch(f"/api/users/{await _uid('gc_inv_off')}",
                               headers=h_admin, json={"is_active": False})
        assert r.status_code == 200, r.text
        r = await _transfer(client, h_owner, pid, await _uid("gc_inv_off"))
        assert _code(r) == (422, "transfer_to_invalid"), r.text
        sys_uid = await seed_platform_user()                         # 系统账号
        r = await _transfer(client, h_owner, pid, sys_uid)
        assert _code(r) == (422, "transfer_to_invalid"), r.text
        r = await _transfer(client, h_owner, pid, uid_owner)         # 本人
        assert _code(r) == (422, "transfer_to_invalid"), r.text
        assert (await _row(Project, pid)).owner_id == uid_owner
        assert await _audit_rows("project.transferred") == []

    async def test_name_taken_by_transferee(self, client):
        h_owner = await role_headers(client, "gc_nm_own")
        await role_headers(client, "gc_nm_tgt")
        uid_owner, uid_target = await _uid("gc_nm_own"), await _uid("gc_nm_tgt")
        pid = await _mk_space(client, h_owner, "同名")
        assert (await _transfer(client, h_owner, pid, uid_target)).status_code == 204
        # 受让人名下已有「同名」:第二个同名的转不过去,空间留在原属主名下
        pid2 = await _mk_space(client, h_owner, "同名")
        r = await _transfer(client, h_owner, pid2, uid_target)
        assert _code(r) == (409, "project_name_taken"), r.text
        assert (await _row(Project, pid2)).owner_id == uid_owner
        assert len(await _notifications(uid_target)) == 1

    async def test_default_space_needs_a_replacement(self, client):
        h_owner = await role_headers(client, "gc_df_own")
        await role_headers(client, "gc_df_tgt")
        uid_owner, uid_target = await _uid("gc_df_own"), await _uid("gc_df_tgt")
        async with db_module.SessionLocal() as s:
            d = await default_space_id(s, uid_owner)
        # 只有默认空间:不可转移(§4 每用户须恰一默认)。此刻名字也是冲突的
        # (每个用户的默认空间都叫「默认空间」)—— 报的是默认空间保护:这条
        # 属主自己就能修,不必先去让受让人改名
        r = await _transfer(client, h_owner, d, uid_target)
        assert _code(r) == (409, "default_space_protected"), r.text
        # 另一个空间是归档的:接替不了
        other = await _mk_space(client, h_owner, "归档的接替者")
        r = await client.post(f"/api/projects/{other}/archive", headers=h_owner)
        assert r.status_code == 200, r.text
        r = await _transfer(client, h_owner, d, uid_target)
        assert _code(r) == (409, "default_space_protected"), r.text
        assert (await _row(Project, d)).owner_id == uid_owner
        # 有了接替者之后,剩下的才是名字冲突(受让人名下已有一个「默认空间」)
        r = await client.post(f"/api/projects/{other}/restore", headers=h_owner)
        assert r.status_code == 200, r.text
        r = await _transfer(client, h_owner, d, uid_target)
        assert _code(r) == (409, "project_name_taken"), r.text
        assert (await _row(Project, d)).is_default is True
        r = await client.patch(f"/api/projects/{d}", headers=h_owner,
                               json={"name": "要让位的"})
        assert r.status_code == 200, r.text
        # 默认位切到接替者,默认空间转走
        r = await _transfer(client, h_owner, d, uid_target)
        assert r.status_code == 204, r.text
        assert (await _row(Project, d)).owner_id == uid_target
        assert (await _row(Project, d)).is_default is False
        assert (await _row(Project, other)).is_default is True
        rows = await _audit_rows("project.default_switched", other)
        assert [row.detail for row in rows] == [{
            "fromProjectId": d, "toProjectId": other, "reason": "space_transfer"}]

    async def test_replacement_with_lower_id_than_the_default(self, client):
        """接替空间的 id 比正在让位的默认空间小:默认位的唯一索引即时校验,
        「清旧 → 置新」两步必须严格有序,不能交给同一次 flush 的迭代序。"""
        h_owner = await role_headers(client, "gc_lo_own")
        await role_headers(client, "gc_lo_tgt")
        uid_owner, uid_target = await _uid("gc_lo_own"), await _uid("gc_lo_tgt")
        async with db_module.SessionLocal() as s:
            first = await default_space_id(s, uid_owner)
        later = await _mk_space(client, h_owner, "后建的")
        r = await client.post(f"/api/projects/{later}/set-default", headers=h_owner)
        assert r.status_code == 200, r.text
        assert later > first
        r = await _transfer(client, h_owner, later, uid_target)
        assert r.status_code == 204, r.text
        assert (await _row(Project, later)).is_default is False
        assert (await _row(Project, later)).owner_id == uid_target
        assert (await _row(Project, first)).is_default is True
        assert (await _row(Project, first)).owner_id == uid_owner

    async def test_old_default_is_cleared_in_the_database_before_the_new_one_is_set(
            self, client):
        """默认位的唯一索引即时校验。同一批 flush 里两行 UPDATE 的先后由对象
        地址决定(脏集合按 InstanceState 的哈希迭代),不能交给它:「清旧」必须
        先落库 —— 给接替空间置位的赋值发生时,清旧的语句已经在数据库里执行
        过。按语句与赋值的先后钉,不看当次碰巧的结果。"""
        from sqlalchemy import event
        h_owner = await role_headers(client, "gc_ord_own")
        await role_headers(client, "gc_ord_tgt")
        uid_target = await _uid("gc_ord_tgt")
        async with db_module.SessionLocal() as s:
            d = await default_space_id(s, await _uid("gc_ord_own"))
        r = await client.patch(f"/api/projects/{d}", headers=h_owner,
                               json={"name": "要让位的"})
        assert r.status_code == 200, r.text
        repl = await _mk_space(client, h_owner, "接替者")
        engine = db_module.engine.sync_engine
        trace: list[tuple[str, object]] = []

        def before_cursor_execute(conn, cursor, statement, parameters, context,
                                  executemany):
            if statement.startswith("UPDATE projects") and "is_default" in statement:
                trace.append(("db", parameters[0]))

        def on_set(target, value, oldvalue, initiator):
            if value is True:
                trace.append(("assign", target.id))

        event.listen(engine, "before_cursor_execute", before_cursor_execute)
        event.listen(Project.is_default, "set", on_set)
        try:
            r = await _transfer(client, h_owner, d, uid_target)
        finally:
            event.remove(engine, "before_cursor_execute", before_cursor_execute)
            event.remove(Project.is_default, "set", on_set)
        assert r.status_code == 204, r.text
        assert trace[0] == ("db", False), trace          # 清旧先落库
        assert ("assign", repl) in trace[1:], trace      # 之后才给接替者置位


# ══ 按 ID 逐个验证 ════════════════════════════════════════════════
class TestById:
    async def test_old_owner_loses_every_entry_and_new_owner_gains_them(
            self, client):
        owner, target = "id_own", "id_tgt"
        h_owner = await role_headers(client, owner)
        h_target = await role_headers(client, target)
        uid_owner, uid_target = await _uid(owner), await _uid(target)
        await seed_service_runtime("svc")
        pid = await _mk_space(client, h_owner, "要转走的空间")
        sid = "sc-id"
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_owner,
                              json=make_draft(sid, steps=_STEPS))
        assert r.status_code == 201, r.text
        r = await client.post(f"/api/projects/{pid}/suites", headers=h_owner,
                              json={"name": "套件"})
        assert r.status_code == 201, r.text
        suite_id = r.json()["suiteId"]
        r = await client.post(f"/api/projects/{pid}/report-definitions",
                              headers=h_owner, json={
                                  "name": "报告", "description": "",
                                  "selection": {}, "projection": {}})
        assert r.status_code == 201, r.text
        rd_id = r.json()["id"]
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_owner, json={
                                  "name": "任务", "scenarioId": sid,
                                  "identityMode": "personal",
                                  "triggerCron": "*/5 * * * *",
                                  "resultPolicy": "latest"})
        assert r.status_code == 201, r.text
        tpl_id = r.json()["id"]
        npid = await mk_normal_project("id-n", {owner: "member"})
        # 转移之前:原属主样样都行(下面断言的「失效」才有对照)
        assert (await client.get(f"/api/scenarios/{sid}", headers=h_owner)
                ).status_code == 200

        r = await _transfer(client, h_owner, pid, uid_target)
        assert r.status_code == 204, r.text

        # 原属主:列表入口
        listed = {p["id"] for p in (await client.get(
            "/api/projects", headers=h_owner)).json()}
        assert pid not in listed
        me = (await client.get("/api/auth/me", headers=h_owner)).json()
        assert pid not in {p["id"] for p in me["projects"]}

        # 原属主:项目面(读、写、生命周期、再转移)一律 404
        project_face = [
            ("GET", f"/api/projects/{pid}", None),
            ("GET", f"/api/projects/{pid}/context", None),
            ("GET", f"/api/projects/{pid}/scenarios", None),
            ("GET", f"/api/projects/{pid}/suites", None),
            ("GET", f"/api/projects/{pid}/integration-tasks", None),
            ("GET", f"/api/projects/{pid}/integration-tasks/{tpl_id}", None),
            ("GET", f"/api/projects/{pid}/report-definitions", None),
            ("GET", f"/api/projects/{pid}/report-definitions/{rd_id}", None),
            ("POST", f"/api/projects/{pid}/scenarios/{sid}/execute", {}),
            ("PATCH", f"/api/projects/{pid}", {"name": "抢改"}),
            ("POST", f"/api/projects/{pid}/archive", None),
            ("POST", f"/api/projects/{pid}/set-default", None),
            ("POST", f"/api/projects/{pid}/transfer", {"toUserId": uid_owner}),
        ]
        for method, url, body in project_face:
            rr = await client.request(method, url, headers=h_owner, json=body)
            assert rr.status_code == 404, (method, url, rr.status_code, rr.text)

        # 原属主:凭已知 ID 走全局路径(读 / 改 / 执行 / 删 / 触发)
        by_id = [
            ("GET", f"/api/scenarios/{sid}", None),
            ("PUT", f"/api/scenarios/{sid}",
             make_draft(sid, steps=_STEPS, name="抢改")),
            ("DELETE", f"/api/scenarios/{sid}", None),
            ("GET", f"/api/suites/{suite_id}", None),
            ("PATCH", f"/api/suites/{suite_id}", {"name": "抢改"}),
            ("GET", f"/api/integration/tasks/{tpl_id}/subscription-summary", None),
            ("PATCH", f"/api/integration/tasks/{tpl_id}", {"name": "抢改"}),
            ("POST", f"/api/integration/tasks/{tpl_id}/run", None),
            ("DELETE", f"/api/integration/tasks/{tpl_id}", None),
        ]
        for method, url, body in by_id:
            rr = await client.request(method, url, headers=h_owner, json=body)
            assert rr.status_code == 404, (method, url, rr.status_code, rr.text)

        # 分享:原属主仍是那个普通项目的成员,但原件已不归他
        r = await client.post(f"/api/projects/{npid}/promotions", headers=h_owner,
                              json={"kind": "scenario", "sourceId": sid})
        assert (r.status_code, r.json()["detail"]["code"]) == (403, "not_owner"), r.text
        async with db_module.SessionLocal() as s:
            assert (await s.execute(select(ProjectPromotion.id).where(
                ProjectPromotion.source_id == sid))).first() is None

        # 新属主:列表里有了,项目级行为位齐全
        mine = next(p for p in (await client.get(
            "/api/projects", headers=h_target)).json() if p["id"] == pid)
        assert mine["kind"] == "private" and mine["isDefault"] is False
        assert mine["myRole"] is None
        for key in ("project.read", "project.update", "project.transfer",
                    "project.delete", "content.write", "integration.manage"):
            assert mine["behaviors"][key] is True, key

        # 新属主:读得到、改得动
        for url in (f"/api/projects/{pid}", f"/api/projects/{pid}/context",
                    f"/api/projects/{pid}/scenarios", f"/api/projects/{pid}/suites",
                    f"/api/projects/{pid}/integration-tasks/{tpl_id}",
                    f"/api/projects/{pid}/report-definitions/{rd_id}",
                    f"/api/scenarios/{sid}", f"/api/suites/{suite_id}"):
            rr = await client.get(url, headers=h_target)
            assert rr.status_code == 200, (url, rr.status_code, rr.text)
        rr = await client.get(f"/api/scenarios/{sid}", headers=h_target)
        assert rr.json()["meta"]["owner"] == target
        rr = await client.put(f"/api/scenarios/{sid}", headers=h_target,
                              json=make_draft(sid, steps=_STEPS, name="新属主改"))
        assert rr.status_code == 200, rr.text
        assert rr.json()["meta"]["name"] == "新属主改"
        rr = await client.patch(f"/api/suites/{suite_id}", headers=h_target,
                                json={"name": "新属主的套件"})
        assert rr.status_code == 200, rr.text

        # 行上的属主
        async with db_module.SessionLocal() as s:
            assert (await s.execute(select(ComposerScenario.owner_id).where(
                ComposerScenario.scenario_id == sid))).scalar_one() == uid_target
            assert (await s.execute(select(Suite.owner_id).where(
                Suite.id == suite_id))).scalar_one() == uid_target
            assert (await s.execute(select(ReportDefinitionRow.owner_id).where(
                ReportDefinitionRow.id == rd_id))).scalar_one() == uid_target
            tpl = await s.get(IntegrationTask, tpl_id)
            assert (tpl.owner_id, tpl.token_id) == (uid_target, None)

        # 审计与通知各一份,通知给受让人
        rows = await _audit_rows("project.transferred", pid)
        assert len(rows) == 1
        assert rows[0].detail["toUserId"] == uid_target
        assert (rows[0].detail["scenarios"], rows[0].detail["suites"],
                rows[0].detail["reportDefinitions"], rows[0].detail["templates"]
                ) == (1, 1, 1, 1)
        assert len(await _notifications(uid_target)) == 1
        assert await _notifications(uid_owner) == []


# ══ 运行面一并收口 ═════════════════════════════════════════════════
class TestRuntimeShutdown:
    async def test_subscriptions_executions_callbacks_promotions_visits(self, client):
        v = await _seed_rich(client, "rt_own", "rt_tgt", "rt")
        assert await _cancel_bit(v["ex"]) is False

        r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
        assert r.status_code == 204, r.text

        # 模板:属主换了,令牌绑定与回调地址覆盖清掉;原属主另一个空间里的
        # 模板(令牌不同)原样
        tpl = await _row(IntegrationTask, v["tpl"])
        assert (tpl.owner_id, tpl.token_id, tpl.callback_path_override) == (
            v["target"], None, None)
        other = await _row(IntegrationTask, v["other_tpl"])
        assert (other.owner_id, other.token_id) == (v["owner"], v["other_tid"])

        # 订阅:原属主的这条暂停(原因 made_private),持有人不变、不删行;
        # 另一个空间里的订阅不动
        sub = await _row(IntegrationSubscription, v["sub"])
        assert (sub.holder_id, sub.state, sub.paused_reason) == (
            v["owner"], "paused", "made_private")
        assert (await _row(IntegrationSubscription, v["other_sub"])).state == "idle"

        # 执行:行还在,取消位置上(终态由 worker 写)
        assert await _cancel_bit(v["ex"]) is True

        # 回调:本空间订阅上的两条作废;别的订阅上那条(令牌相同)留下
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(select(WebhookDelivery).order_by(
                WebhookDelivery.id))).scalars().all()
        by_sub = {d.subscription_id: d for d in rows}
        assert {d.status for d in rows if d.subscription_id == v["sub"]} == {"failed"}
        assert {d.last_error for d in rows if d.subscription_id == v["sub"]} == {
            "space_transferred"}
        assert by_sub[v["other_sub"]].status == "pending"

        # 在途加入申请撤回;原属主对这个空间的最近访问删掉,其余三条留下
        assert (await _row(ProjectPromotion, v["promo"])).status == "withdrawn"
        async with db_module.SessionLocal() as s:
            left = (await s.execute(select(RecentVisit.principal_id,
                                           RecentVisit.project_id))).all()
        assert sorted(left) == sorted([
            (v["owner"], v["other_space"]), (v["target"], v["other_space"])])

        # 审计:主审计一份(各项计数)+ 解绑留痕一份;通知给受让人、恰好一份
        rows = await _audit_rows("project.transferred", v["pid"])
        assert len(rows) == 1
        detail = rows[0].detail
        assert (detail["fromUserId"], detail["toUserId"]) == (v["owner"], v["target"])
        assert detail["defaultSwitchedTo"] is None
        assert (detail["scenarios"], detail["templates"], detail["subscriptionsPaused"],
                detail["executionsCancelRequested"], detail["callbacksVoided"],
                detail["promotionsWithdrawn"], detail["recentVisitsDeleted"]
                ) == (1, 1, 1, 1, 2, 1, 2)
        assert detail["unboundTokens"] == [{"templateId": v["tpl"], "tokenId": v["tid"]}]
        unbind = await _audit_rows("token.task.unbind", v["tpl"])
        assert len(unbind) == 1
        assert (unbind[0].detail["token"], unbind[0].detail["reason"]) == (
            v["tid"], "space_transferred")
        notes = await _notifications(v["target"])
        assert len(notes) == 1 and notes[0].link == f"/projects/{v['pid']}"
        assert await _notifications(v["owner"]) == []

    async def test_subscription_paused_for_another_reason_is_left_alone(self, client):
        """已因别的原因暂停的订阅不改写(真实成因保留),也不计入「已暂停」数;
        它的模板照常换属主,没绑令牌就没有解绑留痕。"""
        v = await _seed_rich(client, "rt2_own", "rt2_tgt", "rt2")
        async with db_module.SessionLocal() as s:
            tpl2 = IntegrationTask(
                name="早停的任务", owner_id=v["owner"], project_id=v["pid"],
                scenario_id=v["sid"], trigger_cron="*/5 * * * *",
                result_policy="latest")
            s.add(tpl2)
            await s.flush()
            sub2 = IntegrationSubscription(
                template_id=tpl2.id, holder_id=v["owner"], enabled=True,
                state="paused", paused_reason="scheme_blocked",
                last_error="原原因", next_run_at=None)
            s.add(sub2)
            await s.commit()
            tpl2_id, sub2_id = tpl2.id, sub2.id

        r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
        assert r.status_code == 204, r.text

        sub2 = await _row(IntegrationSubscription, sub2_id)
        assert (sub2.state, sub2.paused_reason, sub2.last_error) == (
            "paused", "scheme_blocked", "原原因")
        assert (await _row(IntegrationTask, tpl2_id)).owner_id == v["target"]
        rows = await _audit_rows("project.transferred", v["pid"])
        assert (rows[0].detail["templates"],
                rows[0].detail["subscriptionsPaused"]) == (2, 1)
        assert await _audit_rows("token.task.unbind", tpl2_id) == []


# ══ 一个事务 ═══════════════════════════════════════════════════════
class TestRollback:
    async def test_failure_halfway_leaves_everything_untouched(self, client, monkeypatch):
        v = await _seed_rich(client, "rb_own", "rb_tgt", "rb")
        before = await _state(v)

        async def boom(*args, **kwargs):
            raise RuntimeError("注入:作废回调这一步失败")
        monkeypatch.setattr(webhook_outbox, "void_pending_of_subscriptions", boom)
        try:
            r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
        except RuntimeError:
            pass                                   # 异常透到 ASGI 测试客户端
        else:
            assert r.status_code == 500, r.text    # 或由兜底处理器接成 500

        assert await _state(v) == before
        # 先于提交写进进程的取消提示随权威位一起撤回(同一进程里的在飞执行
        # 不会被一次没成的转移误取消)
        async with db_module.SessionLocal() as s:
            assert await _eq.is_cancel_requested(s, v["ex"]) is False


# ══ 批准时复核原件仍属申请人 ═══════════════════════════════════════
class TestApproveRecheck:
    async def test_phantom_promotion_cannot_copy_the_new_owners_content(self, client):
        v = await _seed_rich(client, "ap_own", "ap_tgt", "ap")
        assert (await _transfer(client, v["h_owner"], v["pid"], v["target"])
                ).status_code == 204
        assert (await _row(ProjectPromotion, v["promo"])).status == "withdrawn"
        # 与转移同一瞬间创建、撤回面拦不住的那一条(这里直插模拟)
        async with db_module.SessionLocal() as s:
            phantom = ProjectPromotion(
                project_id=v["npid"], kind="scenario", source_id=v["sid"],
                applicant_id=v["owner"], status="pending", conflicts=_CONFLICT)
            s.add(phantom)
            await s.commit()
            phantom_id = phantom.id
        h_admin = await role_headers(client, NIGHT_ADMIN)
        r = await client.post(f"/api/project-promotions/{phantom_id}/approve",
                              headers=h_admin,
                              json={"decisions": [{"service": "svc", "path": "$.a",
                                                   "use": "source"}]})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "source_not_available"
        async with db_module.SessionLocal() as s:
            assert (await s.execute(select(ComposerScenario.id).where(
                ComposerScenario.project_id == v["npid"]))).first() is None
            assert (await s.get(ProjectPromotion, phantom_id)).status == "pending"


# ══ 库层冲突的映射 ═════════════════════════════════════════════════
class _Orig(Exception):
    def __init__(self, sqlstate: str, message: str = "db error") -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


class TestConflictMapping:
    @pytest.mark.parametrize("sqlstate", ["40P01", "40001"])
    async def test_deadlock_and_serialization_map_to_409(self, client, monkeypatch,
                                                         sqlstate):
        h = await role_headers(client, "dl_own")
        await role_headers(client, "dl_tgt")
        uid = await _uid("dl_own")
        pid = await _mk_space(client, h, "撞上了")

        async def boom(db, proj, actor, target):
            raise DBAPIError("stmt", {}, _Orig(sqlstate))
        monkeypatch.setattr(projects_mod, "transfer_private_space", boom)
        r = await _transfer(client, h, pid, await _uid("dl_tgt"))
        assert _code(r) == (409, "transfer_conflict"), r.text
        assert (await _row(Project, pid)).owner_id == uid

    async def test_other_db_errors_are_not_swallowed(self, client, monkeypatch):
        h = await role_headers(client, "dl_db")
        await role_headers(client, "dl_db_tgt")
        pid = await _mk_space(client, h, "别的数据库错")

        async def boom(db, proj, actor, target):
            raise DBAPIError("stmt", {}, _Orig("23503"))
        monkeypatch.setattr(projects_mod, "transfer_private_space", boom)
        with pytest.raises(DBAPIError):
            await _transfer(client, h, pid, await _uid("dl_db_tgt"))

    async def test_name_index_race_maps_to_name_taken(self, client, monkeypatch):
        h = await role_headers(client, "dl_ix")
        await role_headers(client, "dl_ix_tgt")
        pid = await _mk_space(client, h, "索引竞态")

        async def boom(db, proj, actor, target):
            raise IntegrityError(
                "stmt", {}, _Orig("23505", 'duplicate key violates unique '
                                  'constraint "uq_projects_name_private"'))
        monkeypatch.setattr(projects_mod, "transfer_private_space", boom)
        r = await _transfer(client, h, pid, await _uid("dl_ix_tgt"))
        assert _code(r) == (409, "project_name_taken"), r.text
        # 回滚之后实例已失效:文案里的空间名取的是锁内留下的那一份
        assert "索引竞态" in r.json()["detail"]["message"]
        assert (await _row(Project, pid)).owner_id == await _uid("dl_ix")

    async def test_other_integrity_errors_map_to_conflict(self, client, monkeypatch):
        h = await role_headers(client, "dl_ix2")
        await role_headers(client, "dl_ix2_tgt")
        pid = await _mk_space(client, h, "别的唯一冲突")

        async def boom(db, proj, actor, target):
            raise IntegrityError("stmt", {}, _Orig("23505", "some other index"))
        monkeypatch.setattr(projects_mod, "transfer_private_space", boom)
        r = await _transfer(client, h, pid, await _uid("dl_ix2_tgt"))
        assert _code(r) == (409, "transfer_conflict"), r.text

    async def test_commit_failure_withdraws_the_cancel_hint(self, client, monkeypatch):
        """服务返回之后提交才失败(这里注入死锁):映射同库层冲突;调用方据
        摘要撤回先于提交写进进程的取消提示 —— 同一进程里的在飞执行不会被
        一次没成的转移误取消,库里各项原样。"""
        v = await _seed_rich(client, "cm_own", "cm_tgt", "cm")
        armed = {"on": False}
        real_transfer = projects_mod.transfer_private_space

        async def arm(*args, **kwargs):
            out = await real_transfer(*args, **kwargs)
            armed["on"] = True                # 服务已返回:下一次提交是调用方的
            return out

        monkeypatch.setattr(projects_mod, "transfer_private_space", arm)
        real_commit = AsyncSession.commit

        async def flaky_commit(self):
            if armed["on"]:
                armed["on"] = False
                raise DBAPIError("COMMIT", {}, _Orig("40P01"))
            return await real_commit(self)

        monkeypatch.setattr(AsyncSession, "commit", flaky_commit)
        r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
        assert _code(r) == (409, "transfer_conflict"), r.text
        assert v["ex"] not in _eq._cancel_hint
        async with db_module.SessionLocal() as s:
            assert await _eq.is_cancel_requested(s, v["ex"]) is False
        assert (await _row(Project, v["pid"])).owner_id == v["owner"]
        assert (await _row(IntegrationSubscription, v["sub"])).state == "running"
        assert await _audit_rows("project.transferred", v["pid"]) == []
        assert await _notifications(v["target"]) == []
