"""M2a S7.0 项目页后端支撑:列表/详情读面、项目内新建门、集成可见性
按成员、scope=private。

IA 修正(2026-11-09)的读面落点:项目成为一级入口 —— 公共项目置顶
全员可见;普通项目非成员 404;列表 / 详情下发表 C 的 behaviors,前端
不再自拼 canManage(授权体系切片 1g)。写面 = D6
「项目内可直接新建」:场景 / 场景集 / 集成模板收 ``projectId``,门 =
项目成员(公共项目 422 —— 进公共项目只有「发布」一条路,S1.3)。
集成模板可见性按成员收口是**行为修正**:此前「project_id 非空即可见」
把普通项目模板泄露给非成员。
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.helpers import make_draft, role_headers


async def _mk_project(name: str, *, members: dict[str, str]) -> int:
    """直插普通项目 + 成员(UPC §20 布景守卫单点:无 admin 自动补
    守夜人 —— 活跃普通项目 ≥1 有效 admin 的库层不变量)。"""
    from tests.helpers import mk_normal_project

    return await mk_normal_project(name, members)


async def _public_project_id() -> int:
    from sqlalchemy import select as sa_select

    from app.core import db as db_module
    from app.models.project import Project

    async with db_module.SessionLocal() as db:
        return (await db.execute(sa_select(Project.id).where(
            Project.kind == "public"))).scalar_one()


class TestProjectsReadFace:
    """GET /projects 统一可见性(UPC M1:公共置顶 + 我所在 + 我的私有
    空间;Admin+ 不旁路,AC-51)与详情读面。

    切片 3(私有空间与协作项目补全)起列表多一段**项目目录**:我不是成员
    的、进行中的普通项目各一行目录行(只有名称、描述、成员数、加入方式),
    没有 ``behaviors``。带 ``behaviors`` 的成员行仍与 /auth/me、详情同源;
    目录行读详情照样 404 —— 看得见名字不等于进得去。"""

    async def test_list_public_pinned_plus_mine(self, client: AsyncClient):
        h_u = await role_headers(client, "s70_lu", role="user")
        h_other = await role_headers(client, "s70_lo", role="user")
        await _mk_project("s70-mine", members={"s70_lu": "member"})
        q_id = await _mk_project("s70-theirs", members={"s70_lo": "admin"})
        r = await client.get("/api/projects", headers=h_u)
        assert r.status_code == 200, r.text
        items = r.json()
        # 公共项目恒置顶;我的默认私有空间在列;别人的普通项目不在成员行里
        assert items[0]["kind"] == "public"
        assert items[0]["myRole"] is None
        assert items[0]["behaviors"]["public.govern"] is False
        assert "canManage" not in items[0] and "canWrite" not in items[0]
        member_rows = [it for it in items if "behaviors" in it]
        assert [it["name"] for it in member_rows[1:]] == ["默认空间", "s70-mine"]
        # 别人的普通项目只以目录行出现:键集固定,没有 behaviors 与内容计数
        catalog = [it for it in items if "behaviors" not in it]
        assert [it["id"] for it in catalog] == [q_id]
        assert set(catalog[0]) == {
            "id", "name", "kind", "description", "status", "memberCount",
            "joinMode", "myRole"}
        assert catalog[0]["myRole"] is None
        assert catalog[0]["joinMode"] == "apply"      # 默认需申请
        assert catalog[0]["memberCount"] == 1
        mine = next(it for it in items if it["name"] == "s70-mine")
        assert mine["myRole"] == "member"
        assert mine["behaviors"]["member.manage"] is False

    async def test_list_admin_no_bypass_ac51(self, client: AsyncClient):
        """AC-51:Admin+ 不旁路 —— 他人普通项目/私有空间均不可枚举(切片 3
        起他人普通项目以目录行出现,但平台角色换不来 behaviors);自己的
        空间可管理(公共项目 = Admin+ 治理位;读表 C 的 behaviors)。"""
        h_admin = await role_headers(client, "s70_adm", role="admin")
        await role_headers(client, "s70_x1", role="user")
        other_pid = await _mk_project("s70-other", members={"s70_x1": "member"})
        r = await client.get("/api/projects", headers=h_admin)
        assert r.status_code == 200, r.text
        member_rows = [it for it in r.json() if "behaviors" in it]
        names = [it["name"] for it in member_rows]
        assert "s70-other" not in names and names[0] == "公共"
        assert other_pid not in [it["id"] for it in member_rows]
        # 目录行:Admin+ 非成员与普通用户拿到的是同一种行,详情照样 404
        other = [it for it in r.json() if it["id"] == other_pid]
        assert len(other) == 1 and "behaviors" not in other[0]
        assert (await client.get(
            f"/api/projects/{other_pid}", headers=h_admin)).status_code == 404
        mine = next(it for it in member_rows if it["kind"] == "private")
        assert mine["behaviors"]["project.update"] is True   # 自己的空间
        pub = member_rows[0]
        assert pub["behaviors"]["public.govern"] is True     # 公共库治理位
        assert all(it["behaviors"]["member.manage"] is False
                   for it in member_rows[1:] if it["kind"] == "normal")

    async def test_project_admin_can_manage_member_cannot(
            self, client: AsyncClient):
        await role_headers(client, "s70_pa", role="user")
        await role_headers(client, "s70_pm", role="user")
        h_admin = await role_headers(client, "s70_padm", role="admin")
        pid = await _mk_project(
            "s70-role", members={"s70_pa": "admin", "s70_pm": "member"})
        r = await client.get(f"/api/projects/{pid}",
                             headers=await role_headers(
                                 client, "s70_pa", role="user"))
        assert r.json()["behaviors"]["member.manage"] is True
        r = await client.get(f"/api/projects/{pid}",
                             headers=await role_headers(
                                 client, "s70_pm", role="user"))
        assert r.json()["behaviors"]["member.manage"] is False
        # 公共项目:无成员行 → 只有 Admin+ 有治理位(表 C public.govern)
        ppid = await _public_project_id()
        pub = (await client.get(
            f"/api/projects/{ppid}", headers=h_admin)).json()
        assert pub["behaviors"]["public.govern"] is True
        assert pub["myRole"] is None

    async def test_get_normal_project_visibility(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_gm", role="user")
        h_x = await role_headers(client, "s70_gx", role="user")
        pid = await _mk_project("s70-vis", members={"s70_gm": "member"})
        assert (await client.get(
            f"/api/projects/{pid}", headers=h_x)).status_code == 404
        assert (await client.get(
            f"/api/projects/{pid}", headers=h_m)).status_code == 200
        # 公共项目全员可读(项目页数据源)
        ppid = await _public_project_id()
        assert (await client.get(
            f"/api/projects/{ppid}", headers=h_x)).status_code == 200

    async def test_me_projects_same_shape(self, client: AsyncClient):
        h_u = await role_headers(client, "s70_me", role="user")
        pid = await _mk_project("s70-meproj", members={"s70_me": "member"})
        r = await client.get("/api/auth/me", headers=h_u)
        assert r.status_code == 200, r.text
        projects = r.json()["projects"]
        assert projects[0]["kind"] == "public"
        assert projects[0]["role"] is None
        assert any(p["id"] == pid and p["role"] == "member"
                   for p in projects[1:])


class TestCreateInProject:
    """D6 项目内新建门:成员可建;非成员 404(Admin+ 不旁路,D1);
    公共项目 422(只有「发布」一条路)。"""

    async def test_create_scenario_in_project(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_cm", role="user")
        pid = await _mk_project("s70-create", members={"s70_cm": "member"})
        # 切片 12(D6):项目内创建走项目路径(全局 ?projectId= 已 422)
        r = await client.post(f"/api/projects/{pid}/scenarios",
                              headers=h_m, json=make_draft("sc-s70-in"))
        assert r.status_code in (200, 201), r.text
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == "sc-s70-in"))
            ).scalar_one()
            assert row.project_id == pid

    async def test_create_scenario_gates(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_cgm", role="user")
        h_a = await role_headers(client, "s70_cga", role="admin")
        h_x = await role_headers(client, "s70_cgx", role="user")
        pid = await _mk_project("s70-gate", members={"s70_cgm": "member"})
        ppid = await _public_project_id()
        # 非成员 404(不泄露存在性);Admin+ 非成员同样 404(D1)
        # (切片 12:项目路径创建,门语义不变)
        r = await client.post(f"/api/projects/{pid}/scenarios",
                              headers=h_x, json=make_draft("sc-s70-x1"))
        assert r.status_code == 404 and \
            r.json()["detail"]["code"] == "not_found"
        r = await client.post(f"/api/projects/{pid}/scenarios",
                              headers=h_a, json=make_draft("sc-s70-x2"))
        assert r.status_code == 404
        # 公共项目 422:内容进公共项目只有「发布」一条路
        r = await client.post(f"/api/projects/{ppid}/scenarios",
                              headers=h_m, json=make_draft("sc-s70-x3"))
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "public_project_create_forbidden"

    async def test_create_suite_in_project(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_sm", role="user")
        h_x = await role_headers(client, "s70_sx", role="user")
        pid = await _mk_project("s70-suite", members={"s70_sm": "member"})
        ppid = await _public_project_id()
        # 切片 12(D6):项目内建套件走项目路径(body.projectId 已退役)
        r = await client.post(f"/api/projects/{pid}/suites", headers=h_m,
                              json={"name": "s70-in-proj"})
        assert r.status_code in (200, 201), r.text
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.suite import Suite

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_select(Suite).where(
                Suite.name == "s70-in-proj"))).scalar_one()
            assert row.project_id == pid
        # 非成员 404;公共项目 422
        r = await client.post(f"/api/projects/{pid}/suites", headers=h_x,
                              json={"name": "s70-x"})
        assert r.status_code == 404
        r = await client.post(f"/api/projects/{ppid}/suites", headers=h_m,
                              json={"name": "s70-x2"})
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "public_project_create_forbidden"

    async def test_create_integration_task_in_project(self, client):
        h_m = await role_headers(client, "s70_tm", role="user")
        h_x = await role_headers(client, "s70_tx", role="user")
        pid = await _mk_project("s70-task", members={"s70_tm": "member"})
        r = await client.post(f"/api/projects/{pid}/scenarios",
                              headers=h_m, json=make_draft("sc-s70-t"))
        assert r.status_code in (200, 201), r.text
        # 切片 12(D6):项目内模板走项目路径(body.projectId 全局面已退役)
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_m, json={
            "name": "s70-proj-tpl", "scenarioId": "sc-s70-t",
            "identityMode": "personal", "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text
        # 场景不在同一项目 → 422
        r2 = await client.post("/api/scenarios", headers=h_m,
                               json=make_draft("sc-s70-t2"))
        assert r2.status_code in (200, 201), r2.text
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_m, json={
            "name": "s70-mismatch", "scenarioId": "sc-s70-t2",
            "identityMode": "personal", "triggerCron": "0 3 * * *"})
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "scenario_not_in_project"
        # 非成员 → 404;visibility=public 与普通项目路径不符 → 422
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_x, json={
            "name": "s70-x", "scenarioId": "sc-s70-t",
            "identityMode": "personal", "triggerCron": "0 3 * * *"})
        assert r.status_code == 404
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_m, json={
            "name": "s70-x2", "scenarioId": "sc-s70-t",
            "identityMode": "personal", "triggerCron": "0 3 * * *",
            "visibility": "public"})
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "path_body_conflict"


class TestIntegrationVisibility:
    """模板可见性三区收口:私有 = 属主;公共项目 = 全员;普通项目 =
    项目成员(修复:此前 project_id 非空即可见)。"""

    async def _mk_project_tpl(self, client) -> tuple[dict, int, int]:
        h_m = await role_headers(client, "s70_ivm", role="user")
        pid = await _mk_project("s70-iv", members={"s70_ivm": "member"})
        await client.post(f"/api/projects/{pid}/scenarios",
                          headers=h_m, json=make_draft("sc-s70-iv"))
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h_m, json={
            "name": "s70-proj-tpl", "scenarioId": "sc-s70-iv",
            "identityMode": "personal", "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text
        return h_m, pid, r.json()["id"]

    async def test_project_template_member_only(self, client: AsyncClient):
        h_m, pid, tpl_id = await self._mk_project_tpl(client)
        h_x = await role_headers(client, "s70_ivx", role="user")
        # 非成员:详情 404、列表不可见(切片 12:模板详情 GET 走项目路径)
        r = await client.get(
            f"/api/projects/{pid}/integration-tasks/{tpl_id}", headers=h_x)
        assert r.status_code == 404
        lst = (await client.get("/api/integration/tasks",
                                headers=h_x)).json()["items"]
        assert tpl_id not in [t["id"] for t in lst]
        # 成员:详情可见;项目路径页签过滤只出本项目模板(切片 12:
        # ?projectId= 查询参数退役)
        assert (await client.get(
            f"/api/projects/{pid}/integration-tasks/{tpl_id}",
            headers=h_m)).status_code == 200
        lst = (await client.get(
            f"/api/projects/{pid}/integration-tasks",
            headers=h_m)).json()["items"]
        assert [t["id"] for t in lst] == [tpl_id]
        assert lst[0]["projectId"] == pid

    async def test_public_template_all_users(self, client: AsyncClient):
        h_o = await role_headers(client, "s70_pvo", role="user")
        await client.post("/api/scenarios", headers=h_o,
                          json=make_draft("sc-s70-pv"))
        r = await client.post("/api/scenarios/sc-s70-pv/publish",
                              headers=h_o)
        assert r.status_code == 200, r.text
        # 切片 12:公共模板走公共项目路径创建(visibility=public 翻转
        # 在全局面已退役)
        ppid = await _public_project_id()
        r = await client.post(f"/api/projects/{ppid}/integration-tasks",
                              headers=h_o, json={
            "name": "s70-pub-tpl", "scenarioId": "sc-s70-pv-public",
            "identityMode": "personal", "triggerCron": "0 3 * * *",
            "visibility": "public"})
        assert r.status_code == 201, r.text
        tpl_id = r.json()["id"]
        h_x = await role_headers(client, "s70_pvx", role="user")
        # 公共项目路径详情 = 全员可读(切片 12:全局详情 GET 已收敛)
        assert (await client.get(
            f"/api/projects/{ppid}/integration-tasks/{tpl_id}",
            headers=h_x)).status_code == 200
        lst = (await client.get("/api/integration/tasks",
                                headers=h_x)).json()["items"]
        assert tpl_id in [t["id"] for t in lst]


class TestSlotStatus:
    """S7.3 成员凭证清单:项目场景引用槽位 × 成员绑定态(只读)。"""

    async def test_slot_status_matrix(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_ss1", role="user")
        h_n = await role_headers(client, "s70_ss2", role="user")
        h_x = await role_headers(client, "s70_ssx", role="user")
        pid = await _mk_project(
            "s70-slots", members={"s70_ss1": "member", "s70_ss2": "member"})
        draft = make_draft("sc-s70-slot", steps=[{
            "id": "s1", "kind": "step",
            "call": {"service": "fin", "path": "/x"}}])
        r = await client.post(f"/api/projects/{pid}/scenarios",
                              headers=h_m, json=draft)
        assert r.status_code in (200, 201), r.text
        # 成员甲可解条目 fin(四件套直插;条目注册走 API 较重)
        from app.core import db as db_module
        from app.models.user import User
        from sqlalchemy import select as sa_select

        from .conftest import seed_identity_fixture

        async with db_module.SessionLocal() as db:
            uid = (await db.execute(sa_select(User.id).where(
                User.username == "s70_ss1"))).scalar_one()
            await seed_identity_fixture(
                db, alias="fin", username="u", password="p",
                service="fin", owner_id=uid)
        r = await client.get(f"/api/projects/{pid}/slot-status", headers=h_m)
        assert r.status_code == 200, r.text
        slots = r.json()["slots"]
        # 断言形态而非具体槽名(条目装载矩阵形状契约)
        assert isinstance(slots, list)
        for it in slots:
            assert set(it) >= {"slot", "scenarios", "members"}
            for m in it["members"]:
                assert set(m) >= {"userId", "username", "bound"}
        # 非成员 404
        assert (await client.get(
            f"/api/projects/{pid}/slot-status", headers=h_x)).status_code == 404


class TestScopePrivate:
    """scope=private = 我名下且未加入任何项目(「我的」页口径,IA 修正)。"""

    async def test_scenarios_scope_private(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_spm", role="user")
        pid = await _mk_project("s70-sp", members={"s70_spm": "member"})
        await client.post("/api/scenarios", headers=h_m,
                          json=make_draft("sc-s70-priv"))
        await client.post(f"/api/projects/{pid}/scenarios",
                          headers=h_m, json=make_draft("sc-s70-proj"))
        r = await client.get("/api/scenarios?scope=private", headers=h_m)
        assert r.status_code == 200, r.text
        ids = [it["meta"]["scenarioId"] for it in r.json()["items"]]
        assert ids == ["sc-s70-priv"]
        # scope=mine 仍含项目内(镜头 = 我创建的全部)
        r = await client.get("/api/scenarios?scope=mine", headers=h_m)
        ids = [it["meta"]["scenarioId"] for it in r.json()["items"]]
        assert set(ids) == {"sc-s70-priv", "sc-s70-proj"}
        # 项目页签过滤走项目路径镜头(切片 12:?projectId= 退役)
        r = await client.get(f"/api/projects/{pid}/scenarios", headers=h_m)
        ids = [it["meta"]["scenarioId"] for it in r.json()["items"]]
        assert ids == ["sc-s70-proj"]

    async def test_suites_scope_private(self, client: AsyncClient):
        h_m = await role_headers(client, "s70_ssm", role="user")
        pid = await _mk_project("s70-ssp", members={"s70_ssm": "member"})
        await client.post("/api/suites", headers=h_m,
                          json={"name": "s70-suite-priv"})
        await client.post(f"/api/projects/{pid}/suites", headers=h_m,
                          json={"name": "s70-suite-proj"})
        r = await client.get("/api/suites?scope=private", headers=h_m)
        assert r.status_code == 200, r.text
        names = [it["name"] for it in r.json()["items"]]
        assert names == ["s70-suite-priv"]
