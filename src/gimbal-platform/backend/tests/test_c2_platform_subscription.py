"""authz C2:平台模板转订阅制 + platform 系统静态令牌认证(dev-plan §十一)。

① 静态令牌认证(自举系统 platform,consolidated §3.3):auth 会话免
   登录 URL —— 令牌本体直接以 bearer 施加,不走登录流程;/test 对
   静态方式不做拨测。入站面 gtk_ 个人令牌 bearer 直连(无令牌 401)。
② 指纹闸覆盖平台模板(0038 改写后的形态:owner=__platform__ 的公共
   personal 模板):订阅 → 模板被改 → paused/template_changed →
   重新确认恢复;存量订阅实例迁移后照跑(钉 0038 的 visibility=
   'public' 双条件改写 —— 只改 identity_mode 的话闸内
   visibility != public → made_private 会暂停全部订阅,评审 R1)。
   运行闸用例走活路径(真实认领 → worker 任务体,闸在
   integration_dispatch 解析段命中收口;驱动面见
   tests/test_cleanup_s13_live_path_gates.py),并断言零派发。
③ 平台模板维护口径:__platform__ 持有、Admin+(ops.write)维护;恒
   公共;维护面不外溢到他人的个人公共模板。
"""
from __future__ import annotations
import pytest  # noqa: E402

from httpx import AsyncClient

from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from tests.helpers import make_draft, register_and_login, mk_normal_project
from tests.test_cleanup_s13_live_path_gates import (
    PAUSE_PUBLIC_TEMPLATE,
    arm_zero_dispatch,
    assert_gate_paused,
    assert_zero_dispatch,
    drive_live,
)
from tests.test_integration_consent_fixes import (
    ANCHORED_STEPS,
    FULLS,
    _run_task,
    _subscribe,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401 — 模块级导入即 fixture 注册
    PlateMock, plate_mock,
)


async def _uid(username: str) -> int:
    from sqlalchemy import select as sa_select

    async with db_module.SessionLocal() as s:
        return (await s.execute(sa_select(User.id).where(
            User.username == username))).scalars().one()


async def _inst(tpl_id: int, holder: int) -> IntegrationSubscription | None:
    """0071 拆表:订阅行按 (template_id, holder_id) 定位。"""
    from sqlalchemy import select as sa_select

    async with db_module.SessionLocal() as s:
        return (await s.execute(sa_select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalar()


# ── ① 静态令牌认证 ────────────────────────────────────────────────
class TestStaticTokenAuth:
    async def test_static_token_account_without_instance(self, client: AsyncClient):
        """静态令牌方式:无实例登录口(loginUrl 回显空、拨测明确报),
        令牌本体 = 账户密码值,执行链照常解析。"""
        from .conftest import seed_identity_fixture
        from app.models import Environment
        from sqlalchemy import select as _sel

        h = await register_and_login(client, "c2_st")
        uid = await _uid("c2_st")
        # 四件套但不种实例行(login_url 传空 → 无实例)
        async with db_module.SessionLocal() as db:
            await seed_identity_fixture(
                db, alias="platform", username="me",
                password="gtk_static_token", service="platform-svc",
                owner_id=uid, login_url="")
            env = (await db.execute(_sel(Environment.id).where(
                Environment.is_default.is_(True)))).scalar_one()
        r = await client.get("/api/auths", headers=h)
        assert r.status_code == 200, r.text
        item = r.json()["items"][0]
        assert item["loginUrl"] == ""          # 无实例登录口
        aid = item["id"]

        # /test 拨测:实例缺席 = 配置缺失,明确报(不做登录流程)
        r = await client.post(f"/api/auths/{aid}/test", headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is False
        assert "实例未配置登录口" in r.json()["message"]

        # 执行链照常解析(令牌本体 = password 值)
        from app.services.run_prepare import resolve_exec_auths

        out = await resolve_exec_auths(
            db_module.SessionLocal, uid, ["platform"])
        assert out and out[0].password == "gtk_static_token"

    async def test_inbound_bearer_personal_token_no_login(
            self, client: AsyncClient):
        """入站面:gtk_ 个人令牌 bearer 直连;无令牌 401(不走登录)。"""
        from tests.inbound_fixtures import mk_token

        await register_and_login(client, "c2_ib")
        _, plain = await mk_token(principal_id=await _uid("c2_ib"))
        r = await client.get(
            "/api/executions", headers={"Authorization": f"Bearer {plain}"})
        assert r.status_code == 200, r.text
        r = await client.get("/api/executions")
        assert r.status_code in (401, 403), r.text


# ── ② 平台模板订阅指纹闸 ─────────────────────────────────────────
async def _mk_platform_template(client: AsyncClient, plate_mock: PlateMock,
                                *, sid: str = "sc-c2") -> tuple[int, dict]:
    """公共场景 + owner=__platform__ 的公共 personal 模板(0038 形态)。"""
    from tests.inbound_fixtures import seed_platform_user

    plate_mock.fulls.update(FULLS)
    h_own = await register_and_login(client, "c2_own")
    r = await client.post("/api/scenarios", headers=h_own, json=make_draft(
        sid, steps=ANCHORED_STEPS, plate={"jira": "1.0#1"}, system=["jira"]))
    assert r.status_code in (200, 201), r.text
    from tests.inbound_fixtures import publish_scenario

    await publish_scenario(sid)

    plat_uid = await seed_platform_user()
    async with db_module.SessionLocal() as s:
        from app.services.zone import public_project_id

        # S1.7 形态:平台模板判定走 is_platform_template 显式标记
        #(D10;0038 属主形态由 0040 迁移补标)+ 公共项目挂靠
        tpl = IntegrationTask(
            name="c2-platform-tpl", owner_id=plat_uid, project_id=await public_project_id(s),
            is_platform_template=True,
            scenario_id=sid, target_system="jira",
            trigger_cron="*/5 * * * *", result_policy="latest",
            card_template="status")
        s.add(tpl)
        await s.commit()
        await s.refresh(tpl)
        return tpl.id, {"owner_h": h_own}


class TestPlatformTemplateSubscription:
    async def test_template_change_pauses_and_reconfirm_revives(
            self, client: AsyncClient, plate_mock: PlateMock, monkeypatch):
        """属主改模板 → 实例暂停 template_changed → 重新确认(新指纹)
        恢复执行(AC-50 新模型:普通项目模板成员订阅;公共模板直订已拒)。"""
        plate_mock.fulls.update(FULLS)
        h_own = await register_and_login(client, "c2_own")
        h_sub = await register_and_login(client, "c2_sub")
        uid_sub = await _uid("c2_sub")
        pid = await mk_normal_project("np-c2a", {"c2_own": "admin",
                                                 "c2_sub": "member"})
        # 切片 12(D6):项目内场景/模板走项目路径(?projectId= 与
        # body.projectId 全局面已退役 422 指路)
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_own,
                              json=make_draft(
            "sc-c2", steps=ANCHORED_STEPS, plate={"jira": "1.0#1"},
            system=["jira"]))
        assert r.status_code in (200, 201), r.text
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_own, json={
            "name": "c2-np-tpl", "scenarioId": "sc-c2",
            "identityMode": "personal",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
        assert r.status_code in (200, 201), r.text
        tid = r.json()["id"]

        r = await _subscribe(client, h_sub, tid)
        assert r.status_code in (200, 201), r.text
        inst = await _inst(tid, uid_sub)
        assert inst is not None and inst.consent_fingerprint

        # 模板被改:触发周期变更(指纹七要素之「周期」;属主管理面)
        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=h_own, json={"triggerCron": "*/10 * * * *"})
        assert r.status_code == 200, r.text

        # 活路径:到期的订阅者实例被调度认领,任务体在解析段撞同意闸
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(inst.id, scheduled=True)
        await assert_gate_paused(ex_id, inst.id, reason="template_changed")
        # 同一拍属主自有实例也被认领:只断言订阅者这一次执行零派发
        assert_zero_dispatch(probe, ex_id)

        # 重新确认(取新摘要指纹再订阅)→ 恢复
        r = await _subscribe(client, h_sub, tid)
        assert r.status_code in (200, 201), r.text
        inst = await _inst(tid, uid_sub)
        assert inst.state == "idle" and inst.paused_reason == ""

    async def test_legacy_instance_keeps_running_after_migration(
            self, client: AsyncClient, plate_mock: PlateMock, monkeypatch):
        """R1 钉(AC-50 修订):0038 双条件改写(personal ∧ public)后,
        存量订阅实例不触发 made_private(那正是只改 identity_mode 的
        事故形态)—— 但公共模板直订/直调已按 AC-50 收口:非属主持有行
        由运行闸暂停 public_template(零派发,须复制后订阅)。"""
        tid, _ = await _mk_platform_template(client, plate_mock,
                                             sid="sc-c2b")
        await register_and_login(client, "c2_sub2")   # 建用户(legacy 行直插用)
        uid_sub = await _uid("c2_sub2")
        # AC-50:公共模板无订阅面 —— legacy 订阅行直插(迁移残留模拟,
        # 0071 形态:空表重建后手工残留行;raw + 已确认指纹,越过方案
        # UID/同意闸,让公共分支的运行闸正面对决)
        async with db_module.SessionLocal() as s:
            s.add(IntegrationSubscription(
                template_id=tid, holder_id=uid_sub,
                scheme_choice="raw", consent_fingerprint="legacy-fp",
                state="idle", enabled=True))
            await s.commit()
        inst = await _inst(tid, uid_sub)
        assert inst is not None

        # 活路径:legacy 行(无 due)走手动认领的同一步 → 任务体解析段
        # 撞成员 / 可见性闸的公共分支
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(inst.id)
        sub = await assert_gate_paused(
            ex_id, inst.id, reason=PAUSE_PUBLIC_TEMPLATE)
        assert_zero_dispatch(probe, ex_id)
        # 不按 made_private 误伤(R1 visibility 改写钉);AC-50 闸收口
        assert sub.paused_reason != "made_private"
        assert sub.paused_reason == "public_template"
        assert sub.paused_reason != "template_changed"


# ── ③ 平台模板维护口径(__platform__ 持有、Admin+ 维护)────────────
class TestPlatformTemplateMaintenance:
    async def test_admin_maintains_user_cannot(
            self, client: AsyncClient, plate_mock: PlateMock):
        """Admin+(ops.write)可改/删平台模板;普通用户 403;行能力位 ``edit``
        随之下发(管理权的旧投影 ``canManage`` 随授权体系切片 2c ⑥ 退役)。
        平台模板恒公共:转私有 409。"""
        from tests.helpers import role_headers

        tid, _ = await _mk_platform_template(client, plate_mock,
                                             sid="sc-c2m")
        h_user = await role_headers(client, "c2_mu", role="user")
        h_adm = await role_headers(client, "c2_ma", role="admin")

        # 详情走项目路径(切片 12:全局 GET /integration/tasks/{id} 退役;
        # 平台模板挂公共项目)
        from app.services.zone import public_project_id as _ppid

        async with db_module.SessionLocal() as s:
            ppid = await _ppid(s)
        r = await client.get(f"/api/projects/{ppid}/integration-tasks/{tid}",
                             headers=h_user)
        assert r.status_code == 200 and "canManage" not in r.json()
        assert r.json()["capabilities"]["edit"] is False
        r = await client.get(f"/api/projects/{ppid}/integration-tasks/{tid}",
                             headers=h_adm)
        assert r.status_code == 200 and r.json()["capabilities"]["edit"] is True

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=h_user,
                               json={"triggerCron": "*/10 * * * *"})
        assert r.status_code == 403, r.text
        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=h_adm,
                               json={"triggerCron": "*/10 * * * *"})
        assert r.status_code == 200, r.text
        assert r.json()["triggerCron"] == "*/10 * * * *"

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=h_adm, json={"visibility": "private"})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "platform_template_public"

        r = await client.post("/api/integration/cards", headers=h_adm,
                              json={"ids": [f"fn:{tid}"]})
        assert "canManage" not in r.json()["items"][0]   # 旧投影退役(切片 2c ⑥)

        r = await client.delete(f"/api/integration/tasks/{tid}",
                                headers=h_user)
        assert r.status_code == 403, r.text
        r = await client.delete(f"/api/integration/tasks/{tid}",
                                headers=h_adm)
        assert r.status_code == 200, r.text

    async def test_admin_cannot_manage_personal_public_template(
            self, client: AsyncClient):
        """维护面只覆盖 __platform__ 持有的模板 —— 他人的个人公共模板
        Admin+ 无改动权(对象级规则不因角色越属主)。"""
        from tests.helpers import role_headers

        h_own = await register_and_login(client, "c2_po")
        r = await client.post("/api/scenarios", headers=h_own,
                              json=make_draft("sc-c2p"))
        assert r.status_code in (200, 201), r.text
        async with db_module.SessionLocal() as s:
            from app.services.zone import public_project_id

            tpl = IntegrationTask(
                name="c2-personal-tpl", owner_id=await _uid("c2_po"),
                project_id=await public_project_id(s),
                scenario_id="sc-c2p", trigger_cron="*/5 * * * *",
                result_policy="latest", card_template="status")
            s.add(tpl)
            await s.commit()
            tid = tpl.id
        h_adm = await role_headers(client, "c2_pa", role="admin")
        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=h_adm, json={"name": "x"})
        assert r.status_code == 403, r.text


# ── ④ 订阅执行:持有人 ≠ 场景属主 → 数据集敏感列不进执行 ──────────────
async def test_subscriber_run_strips_dataset_sensitive_columns(
        client: AsyncClient, plate_mock: PlateMock, monkeypatch):
    """原件不剥(authz W6 修订)后,订阅执行由运行面兜底:选中行的敏感
    列剥离后才合成;指纹仍按原行算(同一模板全订阅者同一指纹)。"""
    from sqlalchemy import select as sa_select

    from app.models.composer_run_scheme import ComposerRunScheme
    from app.services import run_prepare

    plate_mock.fulls.update(FULLS)
    from .helpers import seed_service_runtime
    await seed_service_runtime("jira-svc")   # M3 §8.5:定时路径硬门地址落点
    h_own = await register_and_login(client, "c2_dso")
    h_sub = await register_and_login(client, "c2_dss")
    pid = await mk_normal_project("np-c2ds", {"c2_dso": "admin",
                                              "c2_dss": "member"})
    draft = make_draft("sc-c2ds", steps=ANCHORED_STEPS,
                       plate={"jira": "1.0#1"}, system=["jira"])
    draft["definition"]["config"]["vars"] = {"amount": 1, "password": ""}
    # 切片 12(D6):项目内场景/模板走项目路径(?projectId= 与
    # body.projectId 全局面已退役 422 指路)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_own,
                          json=draft)
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/scenarios/sc-c2ds/data-sets", headers=h_own,
                          json={"name": "ds", "rows": [
                              {"amount": 3, "password": "pw-secret"}]})
    ds_id = r.json()["datasetId"]
    async with db_module.SessionLocal() as s:
        sch = (await s.execute(sa_select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-c2ds"))).scalars().first()
        sch.payload = {**(sch.payload or {}), "dataSetIds": [ds_id]}
        await s.commit()
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h_own, json={
        "name": "c2-ds-tpl", "scenarioId": "sc-c2ds",
        "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]

    r = await _subscribe(client, h_sub, tid)
    assert r.status_code in (200, 201), r.text
    inst = await _inst(tid, await _uid("c2_dss"))

    seen: list[dict] = []
    orig = run_prepare.compose_scenario

    def _spy(payload, row, *a, **kw):
        seen.append(dict(row))
        return orig(payload, row, *a, **kw)

    monkeypatch.setattr(run_prepare, "compose_scenario", _spy)
    # 活路径:订阅者手动触发(202)→ 假执行器走完握手 / 消费 / 收口;
    # 合成点在任务体解析段(parse_execution_context 末尾)
    await _run_task(client, h_sub, tid, monkeypatch, executor=True)
    inst = await _inst(tid, await _uid("c2_dss"))
    assert (inst.state, inst.run_status) == ("idle", "ok")
    assert inst.paused_reason != "template_changed"   # 指纹未漂移
    assert seen, "未走到合成"
    assert seen[-1].get("amount") == 3
    assert "password" not in seen[-1]


# ── ⑤ 订阅执行最终产物零作者凭证(断言 materialize 产物,不断言中间层)──
async def test_subscriber_run_product_has_no_author_credentials(
        client: AsyncClient, plate_mock: PlateMock, monkeypatch):
    """持有人 ≠ 场景属主:convert 原样带回作者 config.users(echo),落进
    用例文件的物化产物里不得出现作者明文 —— 此前 materialize 以 converted
    的 users 为合并基座,call.auth 直引别名的写法还会直接用作者账号。"""
    import json

    secret = "author-secret-sub-77"
    plate_mock.fulls.update(FULLS)
    from .helpers import seed_service_runtime
    await seed_service_runtime("jira-svc")   # M3 §8.5:定时路径硬门地址落点
    h_own = await register_and_login(client, "c2_fpo")
    h_sub = await register_and_login(client, "c2_fps")
    pid = await mk_normal_project("np-c2fp", {"c2_fpo": "admin",
                                              "c2_fps": "member"})
    draft = make_draft("sc-c2fp", steps=ANCHORED_STEPS,
                       plate={"jira": "1.0#1"}, system=["jira"])
    # 切片 12(D6):项目内场景/模板走项目路径(?projectId= 与
    # body.projectId 全局面已退役 422 指路)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_own,
                          json=draft)
    assert r.status_code in (200, 201), r.text
    from tests.helpers import seed_legacy_users
    await seed_legacy_users("sc-c2fp", {
        "jira-svc": {"url": "https://jira", "username": "author-acct",
                     "password": secret}})
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h_own, json={
        "name": "c2-fp-tpl", "scenarioId": "sc-c2fp",
        "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    r = await _subscribe(client, h_sub, tid)
    assert r.status_code in (200, 201), r.text
    inst = await _inst(tid, await _uid("c2_fps"))

    plate_mock.behaviour = "echo"
    products: list[dict] = []
    # 活路径的物化点在 dispatch 握手段(_post_body,函数级导入自
    # run_materialize)—— 包装真实现,捕获最终物化产物
    from app.services import run_materialize as _rm
    orig = _rm.materialize_run_copy

    def _spy(*a, **kw):
        out = orig(*a, **kw)
        products.append(out)
        return out

    monkeypatch.setattr(_rm, "materialize_run_copy", _spy)
    await _run_task(client, h_sub, tid, monkeypatch, executor=True)
    assert products, "未走到物化"
    inst = await _inst(tid, await _uid("c2_fps"))
    assert (inst.state, inst.run_status) == ("idle", "ok")
    dumped = json.dumps(products[-1], default=str)
    assert secret not in dumped and "author-acct" not in dumped
