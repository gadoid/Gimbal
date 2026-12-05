"""外部系统集成 P1:cron 解析 + 模板 CRUD/只读闸/手动执行 + 卡片批量。

- cron_expr:五段子集解析 + next_fire(分段跳、2/29 位面)+ 人话摘要;
- integration 路由:P1 只开放平台模式;只读闸(保存前 + 执行前);
  软删;冷却;平台凭证 admin 闸;
- integration_runner:is_scenario_read_only + state_vars 脱敏(E1)
  + on_change 只在翻转时落(评审 E7);
- 平台系统用户:登录拒绝(0015 闸)。
执行链(compose→convert→materialize→通道)在路由手动执行测试里以
打桩通道验证接线;gimbal 真执行由引擎侧测试覆盖(P1 不动执行器)。
"""
from __future__ import annotations

from datetime import datetime

import pytest
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from app.services.cron_expr import CronError, next_fire, parse_cron
from httpx import AsyncClient
from sqlalchemy import select

from tests.helpers import make_draft, register_and_login, register_and_login_as
from tests.test_cleanup_s13_live_path_gates import (
    arm_zero_dispatch,
    assert_zero_dispatch,
    claim_next_job,
    drive_live,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    plate_mock,
)


async def _subscribe(client, h, tid: int):
    """显式订阅 —— 摘要回带 confirmation DTO 与指纹,按 0071 契约提交
    (单次提交 DTO 与 expectedFingerprint,服务端按 DTO 重算)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    return await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=h, json={"confirmation": s["confirmation"],
                         "expectedFingerprint": s["fingerprint"]})



STEPS_GET = [{
    "kind": "step", "description": "探活",
    "call": {"service": "platform.health", "method": "GET", "path": "/api/health"},
    "request": {"kind": "request", "body": {}},
    "strategy": [],
}]
STEPS_POST = [{
    "kind": "step", "description": "下单",
    "call": {"service": "fin.order", "method": "POST", "path": "/x"},
    "request": {"kind": "request", "body": {"amount": 1}},
    "strategy": [],
}]


async def _uid_of(username: str) -> int:
    from app.core import db as _dbm
    from app.models.user import User
    from sqlalchemy import select as _sel
    async with _dbm.SessionLocal() as s:
        return (await s.execute(_sel(User.id).where(
            User.username == username))).scalar_one()


def _task_body(sid: str, **over) -> dict:
    body = {
        "name": "保活探针", "scenarioId": sid, "identityMode": "platform",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
        "visibility": "private",
    }
    body.update(over)
    return body


async def _mk_scenario(client: AsyncClient, h: dict, sid: str,
                       steps: list, *, publish: bool = False) -> str:
    """建草稿场景;publish=True 时发布(S1.3 = 复制到公共项目),返回
    任务应引用的 id:公共模板须引用公共副本(<原 id>-public),私有/
    个人模板照旧引用原件。"""
    from .helpers import seed_service_runtime
    for _svc in {str((st.get("call") or {}).get("service") or "")
                 for st in steps if isinstance(st, dict)}:
        if _svc:
            await seed_service_runtime(_svc)   # M3 §8.5:定时路径硬门地址落点
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft(sid, steps=steps))
    assert r.status_code in (200, 201), r.text
    if publish:
        from .inbound_fixtures import publish_scenario
        await publish_scenario(sid)
        return f"{sid}-public"
    return sid


async def _seed_platform_user() -> None:
    from app.core.security import hash_password
    async with db_module.SessionLocal() as db:
        exists = (await db.execute(
            select(User).where(User.is_system == True))).scalar()
        if exists is None:
            db.add(User(
                username="__platform__", display_name="平台系统",
                password_hash=hash_password("x"), is_system=True))
            await db.commit()


# ── cron_expr ────────────────────────────────────────────────────

class TestCronExpr:
    def test_every_n_minutes(self):
        m, h, _dom, _mon, _dow = parse_cron("*/5 * * * *")
        assert m == {0, 5, 10, 55} | {x for x in range(0, 60, 5)}
        assert h == set(range(24))

    def test_range_step_and_list(self):
        m, h, *_ = parse_cron("0,30 8-18/2 * * 1-5")
        assert m == {0, 30}
        assert h == {8, 10, 12, 14, 16, 18}

    def test_invalid_shapes(self):
        for bad in ["* * * *", "*/0 * * * *", "61 * * * *", "0 25 * * *",
                    "a * * * *", "5-1 * * * *"]:
            with pytest.raises(CronError):
                parse_cron(bad)

    def test_next_fire_steps(self):
        t = datetime(2026, 10, 9, 10, 2)
        assert next_fire("*/5 * * * *", t) == datetime(2026, 10, 9, 10, 5)
        assert next_fire("*/5 * * * *", datetime(2026, 10, 9, 10, 5)) \
            == datetime(2026, 10, 9, 10, 10)
        # 日/周位面:10-09(周五)不命中周日-only → 跳到 10-11
        assert next_fire("0 9 * * 0", datetime(2026, 10, 9, 10)) \
            == datetime(2026, 10, 11, 9, 0)
        # 月位面:2/29 只在闰年(2028)
        t2 = datetime(2027, 1, 1, 0, 0)
        assert next_fire("0 0 29 2 *", t2) == datetime(2028, 2, 29, 0, 0)


# ── 只读护栏 + E1 脱敏 ──────────────────────────────────────────

class TestScrubOnly:
    @pytest.mark.asyncio
    def test_scrub_sensitive_keys(self):
        from app.services.integration_runner import _scrub
        data = {"token": "abc", "nested": {"accessToken": "x", "ok": 1}}
        _scrub(data)
        assert data["token"] == "***"
        assert data["nested"]["accessToken"] == "***"
        assert data["nested"]["ok"] == 1


# ── 路由:模板 CRUD / 只读闸 / 软删 / 凭证闸 ─────────────────────

@pytest.mark.asyncio
class TestIntegrationRouter:
    async def test_platform_user_cannot_login(self, client):
        await _seed_platform_user()
        r = await client.post("/api/auth/login", json={
            "username": "__platform__", "password": "x"})
        assert r.status_code == 401

    async def test_platform_user_hidden_from_lists(self, client):
        h = await register_and_login_as(client, "ig_list", "ig_listpass123", role="super_admin")
        await _seed_platform_user()
        r = await client.get("/api/users", headers=h)
        assert all(u["username"] != "__platform__"
                   for u in r.json()["items"])
    async def test_create_ok_and_instance_seeded(self, client):
        h = await register_and_login(client, "ig_ok", "ig_okpass123")
        _sid = await _mk_scenario(client, h, "sc-ig-ok", STEPS_GET,
                                  publish=True)
        # identityMode 是兼容字段(列已删,0039):显式传 personal 照常建
        # 切片 12(D6):公共模板走公共项目路径(全局 visibility=public
        # 已 422 指路)
        from tests.helpers import http_public_project_id

        ppid = await http_public_project_id(client, h)
        r = await client.post(f"/api/projects/{ppid}/integration-tasks",
                              headers=h,
                              json=_task_body(_sid, visibility="public",
                                              identityMode="personal"))
        assert r.status_code == 201, r.text
        out = r.json()
        assert "identityMode" not in out
        assert out["cronText"].startswith("每 5 分钟")
        assert out["instance"]["state"] in ("idle", "none")

    async def test_soft_delete_and_visibility(self, client):
        h = await register_and_login(client, "ig_del", "ig_delpass123")
        _sid = await _mk_scenario(client, h, "sc-ig-del", STEPS_GET,
                                  publish=True)
        from tests.helpers import http_public_project_id

        ppid = await http_public_project_id(client, h)
        r = await client.post(f"/api/projects/{ppid}/integration-tasks",
                              headers=h,
                              json=_task_body(_sid, visibility="public",
                                              identityMode="personal"))
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        # 其他人可见公共模板
        h2 = await register_and_login(client, "ig_del2", "ig_del2pass123")
        r = await client.get("/api/integration/tasks", headers=h2)
        assert any(t["id"] == tid for t in r.json()["items"])
        # 非 owner/admin 改/删 → 403
        r = await client.delete(f"/api/integration/tasks/{tid}", headers=h2)
        assert r.status_code == 403
        # owner 软删 → 双方都不可见
        r = await client.delete(f"/api/integration/tasks/{tid}", headers=h)
        assert r.status_code == 200
        for hh in (h, h2):
            r = await client.get("/api/integration/tasks", headers=hh)
            assert all(t["id"] != tid for t in r.json()["items"])

    async def test_cards_batch_removed_for_strangers(self, client):
        h = await register_and_login(client, "ig_card", "ig_cardpass123")
        await _mk_scenario(client, h, "sc-ig-card", STEPS_GET, publish=True)
        r = await client.post("/api/integration/tasks", headers=h,
                              json=_task_body("sc-ig-card",
                                              identityMode="personal"))
        tid = r.json()["id"]
        # 本人批量取卡 → idle;陌生人 → removed(私有模板)
        r = await client.post("/api/integration/cards", headers=h,
                              json={"ids": [f"fn:{tid}", "notfn", "fn:x"]})
        items = {i["id"]: i for i in r.json()["items"]}
        assert items[f"fn:{tid}"]["state"] in ("idle", "none", "running")
        h2 = await register_and_login(client, "ig_card2", "ig_card2pass123")
        r = await client.post("/api/integration/cards", headers=h2,
                              json={"ids": [f"fn:{tid}"]})
        assert r.json()["items"][0]["state"] == "removed"

    async def test_manual_run_happy_path(self, client, monkeypatch):
        """手动执行:打桩通道 + 真 plate convert(测试环境 plate_mock/
        convert 透传由 conftest 决定;这里直接双桩走通接线)。"""
        h = await register_and_login(client, "ig_run", "ig_runpass123")
        await _mk_scenario(client, h, "sc-ig-run", STEPS_GET, publish=True)
        r = await client.post("/api/integration/tasks", headers=h,
                              json=_task_body("sc-ig-run", identityMode="personal"))
        tid = r.json()["id"]

        # 桩:plate convert 透传 + 假执行器(握手 200 + 一条 run.finished)
        from app.models.execution import Execution as _Ex
        from app.services import plate_client as pc
        from app.services import run_materialize as _rm

        async def _fake_convert(scenario):
            return {"consumer": "platform", "converted": dict(scenario)}
        monkeypatch.setattr(pc, "convert", _fake_convert)
        # materialize 原样(不依赖真实 services 物化细节)
        monkeypatch.setattr(
            _rm, "materialize_run_copy",
            lambda converted, **kw: dict(converted))
        epoch = await _seed_executor_instance()
        _fake_executor_env(
            monkeypatch, epoch=epoch, finished={
                "event_type": "run.finished", "data": {
                    "exit_code": 0, "total": 1, "passed": 1,
                    "failed": 0, "skipped": 0, "attempts": 0,
                    # G2/Y2:outputs = details[].outputs(执行器已脱敏);
                    # 顶层 token 形态不再进 last_outputs(载荷不是业务输出)
                    "details": [{"scenario_id": "sc-ig-run",
                                 "status": "passed",
                                 "outputs": {
                                     "token": "should-be-scrubbed",
                                     "order_id": "O1"}}]}})

        # UPC 3B:202 + executionId;在飞执行未收口前再点 → 409
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert r.status_code == 202, r.text
        ex_id = r.json()["executionId"]
        r2 = await client.post(f"/api/integration/tasks/{tid}/run",
                               headers=h)
        assert r2.status_code == 409, r2.text
        assert r2.json()["detail"]["code"] == "subscription_has_open_execution"

        # 同步驱动任务体:解析 → 冻结 → 签发 → 握手 → 消费 → 终态
        await _drive_integration_job()
        async with db_module.SessionLocal() as db:
            inst = (await db.execute(select(IntegrationSubscription).where(
                IntegrationSubscription.template_id == tid))).scalar()
            assert inst.state == "idle"
            # I3.5:新字段判 run/check
            assert inst.run_status == "ok"
            assert inst.check_status == "none"
            # E1:outputs 内敏感键被脱敏
            assert inst.last_outputs["token"] == "***"
            assert inst.last_outputs["order_id"] == "O1"
            ex = await db.get(_Ex, ex_id)
            assert ex.status == "done"
            assert (ex.total_runs, ex.passed, ex.failed) == (1, 1, 0)
            assert ex.dispatch_state == "accepted"
            assert ex.launch_id
            assert ex.executor_run_id == "rk-1"
        # personal(W5 后唯一可建模式)无冷却:上一轮收口后再点照常受理
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert r.status_code == 202, r.text

    async def test_manual_run_rejects_working_preview(self, client, plate_mock):
        """A-4/W6(版本模型 §6):任一受管系统 working(含未钉修订)→
        409 拒触发;钉定后过闸(只验闸,不验执行)。"""
        h = await register_and_login(client, "ig_wp", "ig_wppass123")
        anchored = [{
            "kind": "step", "description": "查单",
            "endpoint": "fin.orders.get",
            "call": {"service": "fin.order", "method": "GET", "path": "/o"},
            "request": {"kind": "request", "body": {}},
            "strategy": [],
        }]
        # C-1/C-2 后 make_draft 缺省声明 working → 保存剥离 call.method →
        # Y5 只读闸的 method 权威 = plate 工作面(/full);注入条目供判定。
        plate_mock.fulls["fin.orders.get"] = {"binding": {"method": "GET"}}
        await _mk_scenario(client, h, "sc-ig-wp", anchored, publish=True)
        tid = (await client.post("/api/integration/tasks", headers=h,
                                 json=_task_body("sc-ig-wp", identityMode="personal"))).json()["id"]

        # 未钉修订(锚点系统缺声明)→ 409 working_preview
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "working_preview"

        # 显式 working → 同样 409
        d = make_draft("sc-ig-wp", steps=anchored, plate={"fin": "working"})
        assert (await client.put(
            "/api/scenarios/sc-ig-wp", headers=h, json=d)).status_code == 200
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "working_preview"

        # 钉定 → 过闸(后续执行成败与本闸无关,只断言不再是 working_preview)
        d = make_draft("sc-ig-wp", steps=anchored, plate={"fin": "1.0#1"})
        assert (await client.put(
            "/api/scenarios/sc-ig-wp", headers=h, json=d)).status_code == 200
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert not (r.status_code == 409 and
                    r.json()["detail"]["code"] == "working_preview"), r.text

    async def test_runner_internal_gate_fails_working_scenario(self, client, plate_mock, monkeypatch):
        """A-4/W6 调度路径兜底闸:路由面先 409(手动触发),绕过路由的
        调度路径由任务体解析段兜底 —— 场景 working → 本轮 channel 失败
        收口 + 文案指路、零派发(外部服务/无锚点不受影响)。"""
        h = await register_and_login(client, "ig_wp2", "ig_wp2pass123")
        anchored = [{
            "kind": "step", "description": "查单",
            "endpoint": "fin.orders.get",
            "call": {"service": "fin.order", "method": "GET", "path": "/o"},
            "request": {"kind": "request", "body": {}},
            "strategy": [],
        }]
        plate_mock.fulls["fin.orders.get"] = {"binding": {"method": "GET"}}
        await _mk_scenario(client, h, "sc-ig-wp2", anchored, publish=True)
        await client.post("/api/integration/tasks", headers=h,
                          json=_task_body("sc-ig-wp2", identityMode="personal"))
        from app.models.execution import Execution
        from app.services import integration_runner as ir
        async with db_module.SessionLocal() as db:
            tpl = (await db.execute(select(IntegrationTask).where(
                IntegrationTask.scenario_id == "sc-ig-wp2"))).scalar_one()
            # owner 订阅由创建面播种(已确认,到期 idle)
            sub = await ir.get_subscription(db, tpl.id, tpl.owner_id)
            assert sub is not None
            tpl_id, sub_id = tpl.id, sub.id
        # 路由面先行拒绝:手动触发 409 working_preview
        r = await client.post(f"/api/integration/tasks/{tpl_id}/run", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "working_preview"
        # 调度路径兜底:库级调度认领绕过路由 → 任务体解析段的 working 闸
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(sub_id, scheduled=True)
        assert_zero_dispatch(probe, ex_id)
        async with db_module.SessionLocal() as db:
            inst = await db.get(IntegrationSubscription, sub_id)
            ex = await db.get(Execution, ex_id)
            assert ex.status == "failed"
            assert ex.launch_id is None          # 从未签发
            assert inst.state == "idle"          # 普通失败:不暂停
            assert inst.run_status == "channel"
            assert "拒绝触发" in (inst.last_error or "")


async def test_non_auth_failure_keeps_running(client):
    """普通失败不暂停(照常 idle,fail_streak 累计)——P1 行为不变。

    活路径:订阅状态机在收口事务里(``finalize_execution``,旧直驱管线
    结果回写的移植)—— 先真实认领建 Execution,再按 transport 收口。"""
    from app.core import db as db_module
    from app.models.execution import Execution, ExecutionJob
    from app.models.integration_task import IntegrationTask
    from app.services import integration_dispatch as _idp

    await register_and_login(client, "authrev2_admin", "pw123456")
    async with db_module.SessionLocal() as s:
        from tests.helpers import default_space_id

        s.add(IntegrationTask(
            name="普通失败", owner_id=1,
            project_id=await default_space_id(s, 1),
            scenario_id="sc-x",
            target_system="fin", trigger_cron="*/5 * * * *",
            result_policy="latest"))
        await s.commit()
        tpl_id = (await s.execute(
            __import__("sqlalchemy").select(IntegrationTask.id).order_by(
                IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=1,
            enabled=True, state="idle"))
        await s.commit()
        inst_id = (await s.execute(
            __import__("sqlalchemy").select(
                IntegrationSubscription.id).order_by(
            IntegrationSubscription.id.desc()))).scalars().first()

    # 真实认领(建 Execution + 队列任务)→ worker 认领任务(attempt 围栏),
    # 随后按普通失败收口:任务行随终态同事务置终态
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, inst_id)
        ex_id = await _idp.claim_manual(s, sub)
    job = await claim_next_job()
    assert job is not None and job["execution_id"] == ex_id
    moved = await _idp.finalize_execution(
        db_module.SessionLocal, ex_id, attempts=job["attempts"],
        run_status="transport", error="connect refused")
    assert moved == "moved"
    async with db_module.SessionLocal() as s:
        inst = await s.get(IntegrationSubscription, inst_id)
        assert inst.state == "idle" and inst.paused_reason in (None, "")
        assert inst.run_status == "transport"
        assert inst.fail_streak == 1            # 累计失败,但不暂停
        assert (await s.get(Execution, ex_id)).status == "failed"
        assert (await s.get(ExecutionJob, job["id"])).status == "done"


# ── Y5:只读闸 ext: 锚点分支 ──────────────────────────────────────
async def test_personal_mode_lifecycle(client):
    """Y3 核心链:personal 模板建即有 owner 订阅实例;另一用户首次
    触发 = 订阅即建;写操作(POST 步骤)个人模式放行;无冷却。"""
    from app.core import db as db_module
    from sqlalchemy import select as _sel

    u1 = await register_and_login(client, "p1_alice", "pw123456")
    u2 = await register_and_login(client, "p1_bob", "pw123456")

    # 普通项目模板(AC-50 新模型:成员订阅;公共模板直订已拒):
    # 场景带 POST 步骤(平台模式会拒)→ 201
    from tests.helpers import mk_normal_project

    pid = await mk_normal_project("np-p1", {"p1_alice": "admin",
                                            "p1_bob": "member"})
    draft = make_draft("sc-p1", steps=[{
        "kind": "step",
        "call": {"protocol": "http", "service": "svc",
                 "method": "POST", "path": "/push", "headers": {}},
        "request": {"kind": "request", "body": {}}, "strategy": []}])
    # 切片 12(D6):项目内场景/模板走项目路径(?projectId= 与
    # body.projectId 全局面已退役 422 指路)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=u1,
                          json=draft)
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=u1, json={
        "name": "p1", "scenarioId": "sc-p1", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    async with db_module.SessionLocal() as s:
        rows = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().all()
        # 创建即订阅:owner 的实例在(个人模式不建平台实例)
        assert len(rows) == 1 and rows[0].holder_id is not None

    # W0a①(P-1=b 播种收口):未订阅用户 run → 409 引导订阅,不建实例
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u2)
    assert r.status_code == 409, r.text
    assert "subscription_required" in r.text
    # 显式订阅(知情同意入口)→ u2 实例建立
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().all()
        assert len(rows) == 2                     # u1 + u2 各一份


# ── UPC 3B:手动触发 202 契约的测试驱动面(共享面见 tests/integration_3b)──
from tests.integration_3b import (
    drive_integration_job as _drive_integration_job,
)
from tests.integration_3b import (
    fake_executor_env as _fake_executor_env,
)
from tests.integration_3b import (
    seed_executor_instance as _seed_executor_instance,
)


async def test_personal_manual_run_no_cooldown(client, monkeypatch):
    """个人模式手动执行无冷却(方案 §3 操作表);UPC 3B 改走队列(202),
    上一轮收口后(含失败收口的暂停态)再次触发照常受理 —— 暂停中的
    订阅可以手动启动,暂停原因保留到本轮终态。"""
    from app.services import execution_queue as _eq0
    monkeypatch.setattr(_eq0, "ensure_workers", lambda: None)
    _eq0.reset_worker_state()   # 清掉同进程可能残留的真实 worker

    u = await register_and_login(client, "p2_alice", "pw123456")
    draft = make_draft("sc-p2", steps=[{
        "kind": "step",
        "call": {"protocol": "http", "service": "svc",
                 "method": "GET", "path": "/x", "headers": {}},
        "request": {"kind": "request", "body": {}}, "strategy": []}])
    await client.post("/api/scenarios", headers=u, json=draft)
    r = await client.post("/api/integration/tasks", headers=u, json=_task_body(
        "sc-p2", identityMode="personal"))
    tid = r.json()["id"]

    # 服务未注册 runtime → 预检地址落点缺失,任务体按 precheck_config
    # 收口(暂停态);暂停中的订阅再次手动启动照常受理(CAS state<>running)
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u)
    assert r.status_code == 202, r.text
    ex1 = r.json()["executionId"]
    await _drive_integration_job()
    from app.core import db as _dbm
    from app.models.integration_subscription import IntegrationSubscription as _IS
    from sqlalchemy import select as _sel
    async with _dbm.SessionLocal() as s:
        inst = (await s.execute(_sel(_IS).where(
            _IS.template_id == tid))).scalars().one()
        assert inst.state == "paused"
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u)
    assert r.status_code == 202, r.text
    ex2 = r.json()["executionId"]
    assert ex2 != ex1                       # 无冷却:收口后新一轮照常创建


async def test_missing_credential_pauses_and_revives(client, monkeypatch):
    """Y3/方案 §8:场景引 ${auth.*} 而订阅者无该凭证 → 实例
    paused/missing_credential;凭证补齐(复活钩子)→ idle。"""
    from app.core import db as db_module
    from app.services import execution_queue as _eq0
    from app.services import integration_runner as ir
    from sqlalchemy import select as _sel
    monkeypatch.setattr(_eq0, "ensure_workers", lambda: None)
    _eq0.reset_worker_state()   # 清掉同进程可能残留的真实 worker
    u = await register_and_login(client, "p3_alice", "pw123456")
    draft = make_draft("sc-p3", steps=[{
        "kind": "step",
        "call": {"protocol": "http", "service": "svc",
                 "method": "GET", "path": "/x",
                 "headers": {"Authorization": "${auth.gitlab.token}"}},
        "request": {"kind": "request", "body": {}}, "strategy": []}])
    await client.post("/api/scenarios", headers=u, json=draft)
    r = await client.post("/api/integration/tasks", headers=u, json=_task_body(
        "sc-p3", identityMode="personal"))
    tid = r.json()["id"]

    # 任务体真跑(resolve 解不到凭证 → missing_credential 收口);
    # plate/通道不真发(precheck 之前就停在凭证段)
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u)
    assert r.status_code == 202, r.text
    await _drive_integration_job()              # 任务体内部收口

    async with db_module.SessionLocal() as s:
        inst = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        assert inst.state == "paused"
        assert inst.paused_reason == "missing_credential"

    # 凭证补齐 → 复活
    assert await ir.revive_paused_instances(user_id=1) >= 1
    async with db_module.SessionLocal() as s:
        s.expire_all()
        inst = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        assert inst.state == "idle"


# ── Y4:state_mapping 跨次游标 + cards 输出投影 ────────────────────

async def test_state_mapping_cursor_roundtrip(client, monkeypatch):
    """state_mapping 命中的输出回写 state_vars;下次执行注入为变量
    (调用点合并 —— 数据集行覆盖优先)。"""
    from app.core import db as db_module
    from app.models.integration_task import IntegrationTask
    from app.services import integration_runner as ir
    from sqlalchemy import select as _sel

    from .helpers import seed_service_runtime
    await seed_service_runtime("svc")   # M3 §8.5:定时路径硬门地址落点
    u = await register_and_login(client, "p4_alice", "pw123456")
    draft = make_draft("sc-p4", steps=[{
        "kind": "step",
        "call": {"protocol": "http", "service": "svc",
                 "method": "GET", "path": "/x", "headers": {}},
        "request": {"kind": "request", "body": {}}, "strategy": []}])
    await client.post("/api/scenarios", headers=u, json=draft)
    r = await client.post("/api/integration/tasks", headers=u, json=_task_body(
        "sc-p4", identityMode="personal"))
    tid = r.json()["id"]

    async with db_module.SessionLocal() as s:
        # 0071:state_mapping 是七项确认输入之一 —— 游标映射写**订阅
        # 确认值**;同会话按现值重封指纹(映射入指纹)
        from app.models.composer_scenario import ComposerScenario
        scen = (await s.execute(_sel(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-p4"))).scalar_one()
        sub = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        sub.state_mapping = {"updated_at": "since"}   # 输出键 → 状态键
        tpl = await s.get(IntegrationTask, tid)
        await ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        await s.commit()
        sub_id = sub.id

    # 直接驱动收口事务(finalize_execution,旧直驱管线结果回写的移植):
    # 命中键回写、未命中不动。先真实认领建 Execution、worker 认领任务
    # (attempt 围栏),再按 ok 收口(任务行随终态置终态,队列不留尾巴)
    from app.services import integration_dispatch as _idp
    async with db_module.SessionLocal() as s:
        ex1 = await _idp.claim_manual(
            s, await s.get(IntegrationSubscription, sub_id))
    job = await claim_next_job()
    assert job is not None and job["execution_id"] == ex1
    moved = await _idp.finalize_execution(
        db_module.SessionLocal, ex1, attempts=job["attempts"],
        run_status="ok", error="",
        check_status="pass",
        outputs={"updated_at": "2026-10-12T10:00:00Z", "other": "x"},
        counts={"total": 1, "passed": 1, "failed": 0, "skipped": 0})
    assert moved == "moved"
    async with db_module.SessionLocal() as s:
        s.expire_all()
        inst = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        assert inst.state_vars == {"since": "2026-10-12T10:00:00Z"}

    # 注入链:任务体的解析组合调用点合并 state_vars(经 POST 载荷断言)
    seen: dict = {}
    from app.services import plate_client as pc
    from app.services import run_materialize as _rm

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}

    monkeypatch.setattr(pc, "convert", _fake_convert)
    monkeypatch.setattr(
        _rm, "materialize_run_copy",
        lambda converted, **kw: dict(converted))
    epoch = await _seed_executor_instance()
    _fake_executor_env(
        monkeypatch, epoch=epoch, finished={
            "event_type": "run.finished", "data": {
                "exit_code": 0, "total": 1, "passed": 1,
                "failed": 0, "skipped": 0, "attempts": 0,
                "details": [{"scenario_id": "sc-p4", "status": "passed",
                             "outputs": {
                                 "updated_at":
                                     "2026-10-12T11:00:00Z"}}]}})

    async def _capture_post(body, *, timeout=30.0):
        seen["target"] = body["target"]
        class _R:
            status_code = 200
            def json(self):
                return {"runId": "rk-p4"}
        return _R()

    import app.services.integration_dispatch as _idp_mod
    _orig_acquire = _idp_mod._acquire_executor

    async def _acquire_capture(execution_id):
        handle = await _orig_acquire(execution_id)
        handle.post_run = _capture_post
        return handle

    monkeypatch.setattr(_idp_mod, "_acquire_executor", _acquire_capture)

    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u)
    assert r.status_code == 202, r.text
    await _drive_integration_job()
    # POST 载荷(compose+convert 产物)的 vars 带游标(since 注入)
    vars_ = (seen.get("target") or {}).get("config", {}).get("vars", {})
    assert vars_.get("since") == "2026-10-12T10:00:00Z"
    # 新输出回写推进游标
    async with db_module.SessionLocal() as s:
        s.expire_all()
        inst = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        assert inst.state_vars == {"since": "2026-10-12T11:00:00Z"}


async def test_cards_output_projection(client):
    """cards 出参带 outputs:output_mapping 投影;空 mapping = 全量。"""
    u = await register_and_login(client, "p5_alice", "pw123456")
    draft = make_draft("sc-p5", steps=[{
        "kind": "step",
        "call": {"protocol": "http", "service": "svc",
                 "method": "GET", "path": "/x", "headers": {}},
        "request": {"kind": "request", "body": {}}, "strategy": []}])
    await client.post("/api/scenarios", headers=u, json=draft)
    from .inbound_fixtures import publish_scenario
    await publish_scenario("sc-p5")  # 模板可见性口径不变
    r = await client.post("/api/integration/tasks", headers=u,
                          json=_task_body("sc-p5", identityMode="personal"))
    tid = r.json()["id"]

    from app.core import db as db_module
    from sqlalchemy import select as _sel
    # 0071:output_mapping 是七项确认输入之一 —— 投影取**订阅确认值**
    async with db_module.SessionLocal() as s:
        sub = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        sub.last_outputs = {"mr_count": 7, "build": "ok", "secret": "***"}
        sub.output_mapping = {"mr_count": "待评审数"}
        await s.commit()

    r = await client.post("/api/integration/cards", headers=u,
                          json={"ids": [f"fn:{tid}"]})
    assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["outputs"] == {"待评审数": 7}   # mapping 投影

    async with db_module.SessionLocal() as s:
        sub = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        sub.output_mapping = {}
        await s.commit()
    r = await client.post("/api/integration/cards", headers=u,
                          json={"ids": [f"fn:{tid}"]})
    assert r.json()["items"][0]["outputs"] == {
        "mr_count": 7, "build": "ok", "secret": "***"}   # 空 = 全量
