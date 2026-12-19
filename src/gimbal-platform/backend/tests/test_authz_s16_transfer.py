"""M2a S1.6(S1-e)转移维护者:四类公共项目对象 × 门矩阵 / 受让人校验 /
写权交接 / 模板连带 / 删用户联动(公共内容默认受让人 = 执行 Admin)。"""
from __future__ import annotations

from app.models.integration_subscription import (
    IntegrationSubscription,
)
from app.models.integration_task import IntegrationTask
from httpx import AsyncClient

from tests.helpers import make_draft, role_headers


async def _uid(client: AsyncClient, h_roster: dict, username: str) -> int:
    # 直查 DB:roster 端点排除调用者本人,查自己会 StopIteration
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select as sa_select

    async with db_module.SessionLocal() as db:
        return (await db.execute(sa_select(User.id).where(
            User.username == username))).scalar_one()


async def _row(model, **filt):
    from app.core import db as db_module
    from sqlalchemy import select as sa_select

    async with db_module.SessionLocal() as db:
        return (await db.execute(
            sa_select(model).filter_by(**filt))).scalar_one_or_none()


class TestScenarioTransfer:
    async def _publish(self, client, h, sid):
        r = await client.post("/api/scenarios", headers=h,
                              json=make_draft(sid))
        assert r.status_code in (200, 201), r.text
        assert (await client.post(
            f"/api/scenarios/{sid}/publish", headers=h)).status_code == 200

    async def test_gates_and_handover(self, client: AsyncClient):
        h_m = await role_headers(client, "s16_m", role="user")
        h_new = await role_headers(client, "s16_new", role="user")
        h_out = await role_headers(client, "s16_out", role="user")
        h_adm = await role_headers(client, "s16_adm", role="super_admin")
        await self._publish(client, h_m, "sc-s16-t")
        new_uid = await _uid(client, h_adm, "s16_new")

        # 路人(公共读者)→ 403;受让人无效(不存在)→ 422
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h_out, json={"toUserId": new_uid})
        assert r.status_code == 403, r.text
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h_m, json={"toUserId": 99999})
        assert r.status_code == 422, r.text

        # 维护者本人 → 200;owner_id 交接;写权随之转移
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h_m, json={"toUserId": new_uid})
        assert r.status_code == 200, r.text
        from app.models.composer_scenario import ComposerScenario

        row = await _row(ComposerScenario, scenario_id="sc-s16-t-public")
        assert row.owner_id == new_uid
        # 原维护者再转移 → 403;新维护者可;Admin+ 也可
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h_m, json={"toUserId": new_uid})
        assert r.status_code in (403, 422), r.text  # 非维护者 403
        h2 = await role_headers(client, "s16_third", role="user")
        third = await _uid(client, h_adm, "s16_third")
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h_adm, json={"toUserId": third})
        assert r.status_code == 200, r.text
        r = await client.post("/api/scenarios/sc-s16-t-public/transfer",
                              headers=h2, json={"toUserId": new_uid})
        assert r.status_code == 200, r.text

        # 通知与动态流(from/to)
        from app.core import db as db_module
        from app.models.activity_event import ActivityEvent
        from app.models.permission import Notification
        from sqlalchemy import select as sa_sel

        async with db_module.SessionLocal() as db:
            acts = (await db.execute(sa_sel(ActivityEvent).where(
                ActivityEvent.kind
                == "scenario.maintainer_transferred"))).scalars().all()
            assert len(acts) >= 3
            assert {"fromUserId", "toUserId"} <= set(acts[0].detail)
            notes = (await db.execute(sa_sel(Notification).where(
                Notification.type == "maintenance_transferred"))).scalars().all()
            assert len(notes) >= 4  # 每次转移新旧各一(best-effort)
            # 通知带深链:场景 → 详情页
            assert {n.link for n in notes} == {
                "/scenarios/sc-s16-t-public/detail"}
            # 审计(授权变更类):每次转移一行,资源 = 这份公共内容,受影响的人
            # = 新维护者(userId;流水按人筛认这个键),前后两位各带 id
            from app.models.permission import AuditLog

            rows = (await db.execute(sa_sel(AuditLog).where(
                AuditLog.action == "content.transfer")
                .order_by(AuditLog.id))).scalars().all()
            assert len(rows) >= 3
            last = rows[-1]      # 按写入序取最后一行(无 ORDER BY 时行序不保证)
            assert (last.resource_type, last.resource_id) == (
                "scenario", "sc-s16-t-public")
            assert last.detail["userId"] == new_uid
            assert last.detail["fromUserId"] == third
            assert last.detail["toUserId"] == new_uid
            assert last.detail["objType"] == "scenario"

    async def test_private_object_not_applicable(self, client):
        h = await role_headers(client, "s16_pv", role="user")
        await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-s16-pv"))
        r = await client.post("/api/scenarios/sc-s16-pv/transfer",
                              headers=h, json={"toUserId": 1})
        assert r.status_code == 404, r.text


class TestSuiteAndReportTransfer:
    async def test_suite_transfer(self, client):
        h_m = await role_headers(client, "s16_sm", role="user")
        h_new = await role_headers(client, "s16_snew", role="user")
        h_adm = await role_headers(client, "s16_sadm", role="admin")
        await client.post("/api/scenarios", headers=h_m,
                          json=make_draft("sc-s16-su"))
        r = await client.post("/api/suites", headers=h_m,
                              json={"name": "s16-suite", "description": ""})
        suite_id = r.json()["suiteId"]
        assert (await client.post(
            "/api/scenarios/sc-s16-su/publish", headers=h_m)).status_code == 200
        r = await client.post(f"/api/suites/{suite_id}/publish", headers=h_m)
        assert r.status_code == 200, r.text
        copy_id = r.json()["suiteId"]
        new_uid = await _uid(client, h_adm, "s16_snew")

        r = await client.post(f"/api/suites/{copy_id}/transfer",
                              headers=h_m, json={"toUserId": new_uid})
        assert r.status_code == 200, r.text
        from app.models.suite import Suite

        row = await _row(Suite, id=copy_id)
        assert row.owner_id == new_uid
        # 审计行 + 通知深链(场景集 → 管理页)
        from app.core import db as db_module
        from app.models.permission import AuditLog, Notification
        from sqlalchemy import select as sa_sel

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_sel(AuditLog).where(
                AuditLog.action == "content.transfer"))).scalar_one()
            assert (row.resource_type, row.resource_id) == (
                "suite", str(copy_id))
            assert row.detail["userId"] == new_uid
            notes = (await db.execute(sa_sel(Notification.link).where(
                Notification.type == "maintenance_transferred"))).scalars().all()
        assert set(notes) == {f"/suites/{copy_id}"}

    async def test_report_definition_transfer(self, client):
        from app.models.report_definition import ReportDefinitionRow

        from tests.helpers import http_public_project_id

        h_m = await role_headers(client, "s16_rm", role="user")
        h_new = await role_headers(client, "s16_rnew", role="user")
        h_adm = await role_headers(client, "s16_radm", role="admin")
        await role_headers(client, "s16_rnew2", role="user")
        new_uid = await _uid(client, h_adm, "s16_rnew")
        # 建公共定义:公共项目路径 = 治理面(Admin+;切片 12 后普通用户
        # 不可直建)—— admin 建后先转给 h_m,再由维护者走原转移链
        pub = await http_public_project_id(client, h_adm)
        r = await client.post(f"/api/projects/{pub}/report-definitions",
                              headers=h_adm, json={
            "name": "s16-rd", "description": "",
            "selection": {}, "projection": {}})
        assert r.status_code in (200, 201), r.text
        did = r.json()["id"]
        m_uid = await _uid(client, h_adm, "s16_rm")
        r = await client.post(f"/api/report-definitions/{did}/transfer",
                              headers=h_adm, json={"toUserId": m_uid})
        assert r.status_code == 200, r.text

        r = await client.post(f"/api/report-definitions/{did}/transfer",
                              headers=h_m, json={"toUserId": new_uid})
        assert r.status_code == 200, r.text
        row = await _row(ReportDefinitionRow, id=did)
        assert row.owner_id == new_uid
        # 报告定义没有独立详情页:审计照记,通知深链留空
        from app.core import db as db_module
        from app.models.permission import AuditLog, Notification
        from sqlalchemy import select as sa_sel

        async with db_module.SessionLocal() as db:
            rows = (await db.execute(sa_sel(AuditLog).where(
                AuditLog.action == "content.transfer"))).scalars().all()
            assert len(rows) == 2
            assert (rows[-1].resource_type, rows[-1].resource_id) == (
                "report_definition", str(did))
            links = (await db.execute(sa_sel(Notification.link).where(
                Notification.type == "maintenance_transferred"))).scalars().all()
        assert set(links) == {None}


class TestIntegrationTemplateTransfer:
    async def test_transfer_unbinds_token_and_clears_own_instances(
            self, client):
        h_m = await role_headers(client, "s16_im", role="user")
        h_new = await role_headers(client, "s16_inew", role="user")
        # 建订阅者用户(实例行直插用;公共模板无订阅面,AC-50)
        await role_headers(client, "s16_isub", role="user")
        h_adm = await role_headers(client, "s16_iadm", role="admin")
        # 场景发布 → 公共模板引用副本(transfer = 仅公共项目模板的面)
        await client.post("/api/scenarios", headers=h_m,
                          json=make_draft("sc-s16-ig"))
        from tests.helpers import http_public_project_id
        from tests.inbound_fixtures import publish_scenario

        publish_sid = await publish_scenario("sc-s16-ig")
        # 公共模板 = 公共项目路径创建面(切片 12:全局 POST 的
        # visibility=public 翻转已退役)
        pub = await http_public_project_id(client, h_m)
        r = await client.post(f"/api/projects/{pub}/integration-tasks",
                              headers=h_m, json={
            "name": "s16-tpl", "scenarioId": publish_sid,
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "visibility": "public"})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        # 订阅实例:公共模板自 AC-50 起无订阅面 —— legacy 行直插模拟
        # (转移语义钉的是「订阅实例保留/维护者自有实例清除」)
        from app.core import db as db_module
        from app.models.user import User as _U
        from sqlalchemy import select as _sel

        async with db_module.SessionLocal() as db:
            sub_uid = (await db.execute(_sel(_U.id).where(
                _U.username == "s16_isub"))).scalar_one()
            db.add(IntegrationSubscription(
                template_id=tid, holder_id=sub_uid,
                state="idle", enabled=True))
            await db.commit()

        new_uid = await _uid(client, h_adm, "s16_inew")
        tpl = await _row(IntegrationTask, id=tid)
        r = await client.post(f"/api/integration/tasks/{tid}/transfer",
                              headers=h_m, json={"toUserId": new_uid})
        assert r.status_code == 200, r.text

        tpl = await _row(IntegrationTask, id=tid)
        assert tpl.owner_id == new_uid
        assert tpl.token_id is None, "注册令牌应解绑(回调停发)"
        # 订阅实例保留;原维护者自有实例(创建即订阅)被清
        from app.core import db as db_module
        from sqlalchemy import select as sa_sel

        async with db_module.SessionLocal() as db:
            insts = (await db.execute(sa_sel(
                IntegrationSubscription.holder_id).where(
                IntegrationSubscription.template_id == tid))).scalars().all()
        assert insts == [await _uid(client, h_adm, "s16_isub")], insts
        # 审计行(资源类型沿用时间线的 integration 域)+ 通知深链 → 模板详情页
        from app.models.permission import AuditLog, Notification

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_sel(AuditLog).where(
                AuditLog.action == "content.transfer"))).scalar_one()
            assert (row.resource_type, row.resource_id) == (
                "integration", str(tid))
            assert row.detail["objType"] == "integration_template"
            links = (await db.execute(sa_sel(Notification.link).where(
                Notification.type == "maintenance_transferred"))).scalars().all()
        assert set(links) == {f"/integrations/{tid}"}


class TestDisposalDefaultPublicTransferee:
    async def test_public_content_defaults_to_executing_admin(
            self, client):
        from app.models.composer_scenario import ComposerScenario

        h_adm = await role_headers(client, "s16_dadm", role="super_admin")
        h_victim = await role_headers(client, "s16_dv", role="user")
        h_keeper = await role_headers(client, "s16_dk", role="user")
        adm_uid = await _uid(client, h_adm, "s16_dadm")
        keeper_uid = await _uid(client, h_adm, "s16_dk")
        victim_uid = await _uid(client, h_adm, "s16_dv")

        # 公共副本 + 私有原件 + 私有 suite
        await client.post("/api/scenarios", headers=h_victim,
                          json=make_draft("sc-s16-dp"))
        await client.post("/api/scenarios", headers=h_victim,
                          json=make_draft("sc-s16-dv"))
        assert (await client.post(
            "/api/scenarios/sc-s16-dp/publish",
            headers=h_victim)).status_code == 200
        r = await client.post("/api/suites", headers=h_victim,
                              json={"name": "s16-dsuite", "description": ""})
        assert r.status_code == 201

        r = await client.request(
            "DELETE", f"/api/users/{victim_uid}", headers=h_adm,
            json={"disposal": "transfer", "transfer_to": keeper_uid})
        assert r.status_code in (200, 204), r.text

        pub = await _row(ComposerScenario, scenario_id="sc-s16-dp-public")
        prv = await _row(ComposerScenario, scenario_id="sc-s16-dv")
        assert pub.owner_id == adm_uid, "公共内容默认转给执行删除的 Admin"
        assert prv.owner_id == keeper_uid

    async def test_public_transfer_to_override(self, client):
        from app.models.composer_scenario import ComposerScenario

        h_adm = await role_headers(client, "s16_oadm", role="super_admin")
        h_victim = await role_headers(client, "s16_ov", role="user")
        h_pub_to = await role_headers(client, "s16_op", role="user")
        h_keeper = await role_headers(client, "s16_ok", role="user")
        adm_uid = await _uid(client, h_adm, "s16_oadm")
        pub_uid = await _uid(client, h_adm, "s16_op")
        keeper_uid = await _uid(client, h_adm, "s16_ok")
        victim_uid = await _uid(client, h_adm, "s16_ov")

        await client.post("/api/scenarios", headers=h_victim,
                          json=make_draft("sc-s16-op"))
        assert (await client.post(
            "/api/scenarios/sc-s16-op/publish",
            headers=h_victim)).status_code == 200
        r = await client.request(
            "DELETE", f"/api/users/{victim_uid}", headers=h_adm,
            json={"disposal": "transfer", "transfer_to": keeper_uid,
                  "public_transfer_to": pub_uid})
        assert r.status_code in (200, 204), r.text
        pub = await _row(ComposerScenario, scenario_id="sc-s16-op-public")
        assert pub.owner_id == pub_uid
