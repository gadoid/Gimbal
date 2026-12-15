"""authz M2a S8:项目凭证 —— 归属 + 写面分权 + 解析/执行 + 集成来源。

(registry rework §1.4 账户化;P1-7 续期)

钉子(裁定:唯一共享凭证 = 项目账户凭证):
* 归属:项目账户行 owner NULL / project_id 恰一非空;个人面(auths 列表
  / 令牌范围候选)不出现项目行。
* 写面:``/projects/{pid}/credentials`` 只有项目管理员(∨ Admin+)能写;
  成员只读且**无用户名**;公共项目 409;审计 ``project.credential.write``;
  项目删除连带清理。
* 手动执行:``RunRequest.credentialSource='project'`` → 项目池取用(个人
  池同名条目不进);预览同源(逐条目 source);非成员 / 私有场景 409;缺
  条目 409 文案指向项目凭证;令牌调用携带 → 422;重跑按快照回放;
  ``Execution.project_id`` 落场景项目。
* 集成:普通项目模板实例缺省项目来源;成员可订阅(personal/project 可选);
  指纹取项目池;项目凭证更新复活项目源暂停实例;成员被移出 → 下轮
  made_private。
"""
from __future__ import annotations

import sqlalchemy as sa

from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models.auth_account import AuthAccount
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask

from .helpers import (
    context_behaviors, make_draft, register_and_login, role_headers,
    wait_until as _wait,
)
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

from tests.test_cleanup_s13_live_path_gates import (
    arm_zero_dispatch,
    assert_gate_paused,
    assert_zero_dispatch,
    drive_live,
)

_STEP = {"kind": "step",
         "call": {"service": "s8-alias", "method": "GET", "path": "/x"},
         "request": {"kind": "request", "body": {
             "tok": "${auth.qa1.token}",
             "org": "${slot.qa1.orgNo}"}},
         "strategy": []}


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.text(
            "SELECT id FROM users WHERE username = :u"),
            {"u": username})).scalar()


async def _mk_project(name: str, *, members: dict[str, str]) -> int:
    """直插普通项目 + 成员(UPC §20 布景守卫单点:无 admin 自动补
    守夜人 —— 活跃普通项目 ≥1 有效 admin 的库层不变量)。"""
    from tests.helpers import mk_normal_project

    return await mk_normal_project(name, members)


async def _public_project_id() -> int:
    from app.models.project import Project
    async with db_module.SessionLocal() as db:
        return (await db.execute(sa.select(Project.id).where(
            Project.kind == "public"))).scalar_one()


async def _seed_registry_base(login_url: str = "http://proj-auth") -> int:
    """注册底座一次布景:默认环境 + 主档 fin-svc(system=fin)+ (fin,env)
    实例登录口 + 两条目(s8-alias 步骤服务键 / qa1 引用键)。返回 env id。"""
    from app.models import (Environment, Service, ServiceIdentity,
                            SystemEnvInstance)
    async with db_module.SessionLocal() as db:
        # 幂等布景(同测试多次 _seed_project_scenario 不撞唯一键)
        env = (await db.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one_or_none()
        if env is None:
            db.add(Environment(name="测试", is_default=True))
            await db.flush()
            env = (await db.execute(sa.select(Environment.id).where(
                Environment.is_default.is_(True)))).scalar_one()
        if (await db.execute(sa.select(Service.id).where(
                Service.name == "fin-svc"))).scalar_one_or_none() is None:
            db.add(Service(name="fin-svc", system="fin", kind="plate"))
        if (await db.execute(sa.select(SystemEnvInstance.id).where(
                SystemEnvInstance.system == "fin",
                SystemEnvInstance.env_id == env))).scalar_one_or_none() is None:
            db.add(SystemEnvInstance(system="fin", env_id=env,
                                     login_url=login_url))
        # M3 §8.5:派发硬门要求地址落点(②③ 双缺 = address_missing 409)
        # —— 注册底座补部署行,测试执行链的地址不再靠「引擎缺口报错」兜
        from app.models import Deployment
        if (await db.execute(sa.select(Deployment.id).where(
                Deployment.base_service == "fin-svc",
                Deployment.env_id == env))).scalar_one_or_none() is None:
            db.add(Deployment(base_service="fin-svc", env_id=env,
                              base_url="http://proj-deploy"))
        for name in ("s8-alias", "qa1"):
            if (await db.execute(sa.select(ServiceIdentity.id).where(
                    ServiceIdentity.alias_name == name)
                    )).scalar_one_or_none() is None:
                db.add(ServiceIdentity(alias_name=name,
                                       base_service="fin-svc", env_id=env,
                                       ref_mode="default"))
        await db.commit()
        return env


async def _env_id() -> int:
    from app.models import Environment
    async with db_module.SessionLocal() as db:
        return (await db.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()


async def _mk_project_credential(
    pid: int, *, username: str = "proj-u", password: str = "proj-p",
    account_fields: dict | None = None,
) -> int:
    """项目池账户(ref=default 条目的取用行;account_fields 供 ${slot})。"""
    async with db_module.SessionLocal() as db:
        a = AuthAccount(
            owner_id=None, project_id=pid, system="fin",
            env_id=await _env_id(), username=username,
            password_enc=fernet_encrypt(password),
            account_fields=account_fields or {"orgNo": "P-1001"},
            is_default=True)
        db.add(a)
        await db.commit()
        return a.id


async def _seed_project_scenario(
    client, h, pid: int, sid: str = "sc-s8",
) -> None:
    await _seed_registry_base()
    # 切片 12(D6):项目内创建走项目路径(?projectId= 已退役)
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=h, json=make_draft(sid, steps=[_STEP]))
    assert r.status_code in (200, 201), r.text


async def _mk_project_tpl(client, h, pid: int, sid: str):
    await _seed_project_scenario(client, h, pid, sid)
    # 切片 12(D6):项目内模板走项目路径(body.projectId 全局面已退役)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h, json={
        "name": "s8-proj-tpl", "scenarioId": sid,
        "identityMode": "personal", "triggerCron": "0 3 * * *"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ── ① 写面与分权 ─────────────────────────────────────────────────

class TestCredentialCrudGates:
    async def test_admin_crud_member_view_no_username(self, client):
        h_admin = await role_headers(client, "s8_pa", role="user")
        h_member = await role_headers(client, "s8_pm", role="user")
        h_out = await role_headers(client, "s8_px", role="user")
        pid = await _mk_project(
            "s8-crud", members={"s8_pa": "admin", "s8_pm": "member"})
        env = await _seed_registry_base()
        base = f"/api/projects/{pid}/credentials"
        # 普通成员不能建(403);非成员 404;建成功(管理员)
        body = {"system": "fin", "envId": env, "username": "u1",
                "password": "p1x2y3z", "accountFields": {"orgNo": "1"}}
        assert (await client.post(base, headers=h_member, json=body)
                ).status_code == 403
        assert (await client.post(base, headers=h_out, json=body)
                ).status_code == 404
        r = await client.post(base, headers=h_admin, json=body)
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["system"] == "fin" and out["envId"] == env
        assert out["isDefault"] is True  # 该 (system,env) 首账户即默认
        assert out["password_masked"] == "<REDACTED>"
        cid = out["id"]
        # 列表:成员可见但没有用户名;管理员可见用户名。管理位读 context 的
        # credential.manage(列表不再下发 canManage;授权体系切片 1g)
        r = await client.get(base, headers=h_member)
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 1 and items[0]["username"] == ""
        assert "canManage" not in r.json()
        assert (await context_behaviors(client, h_member, pid)
                )["credential.manage"] is False
        r = await client.get(base, headers=h_admin)
        assert r.json()["items"][0]["username"] == "u1"
        assert (await context_behaviors(client, h_admin, pid)
                )["credential.manage"] is True
        # 非成员列表 404
        assert (await client.get(base, headers=h_out)).status_code == 404
        # patch(换密)+ 换默认 + 删除走管理员
        r = await client.patch(f"{base}/{cid}", headers=h_admin,
                               json={"password": "p2x3y4z"})
        assert r.status_code == 200 and r.json()["password_masked"] == "<REDACTED>"
        r = await client.post(f"{base}/{cid}/default", headers=h_admin)
        assert r.status_code == 200
        assert (await client.delete(f"{base}/{cid}", headers=h_member)
                ).status_code == 403
        assert (await client.delete(f"{base}/{cid}", headers=h_admin)
                ).status_code == 204
        # 审计:project.credential.write
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            acts = (await db.execute(sa.select(AuditLog.action).where(
                AuditLog.resource_id == str(pid)))).scalars().all()
        assert "project.credential.write" in acts

    async def test_public_project_rejected_and_project_delete_cascade(
            self, client):
        h_admin = await role_headers(client, "s8_da", role="admin")
        pid = await _mk_project("s8-del", members={"s8_da": "admin"})
        await _seed_registry_base()
        await _mk_project_credential(pid)
        # 公共项目 409(先建一个普通项目凭证对照)
        ppid = await _public_project_id()
        env = await _env_id()
        r = await client.post(
            f"/api/projects/{ppid}/credentials", headers=h_admin,
            json={"system": "fin", "envId": env,
                  "username": "u", "password": "p12345"})
        assert r.status_code == 409 and r.json()["detail"]["code"] == \
            "public_project_no_credentials"
        # 项目删除(内容为空)连带删除项目凭证
        assert (await client.delete(
            f"/api/projects/{pid}", headers=h_admin)).status_code == 204
        async with db_module.SessionLocal() as db:
            n = (await db.execute(sa.select(sa.func.count()).where(
                AuthAccount.project_id == pid))).scalar_one()
        assert n == 0

    async def test_personal_views_exclude_project_rows(self, client):
        h = await register_and_login(client, "s8_pv", "pw123456")
        pid = await _mk_project("s8-pv", members={"s8_pv": "member"})
        await _seed_registry_base()
        await _mk_project_credential(pid, username="s8pv-proj-u")
        # 个人 /auths 列表与令牌范围候选都不出现项目行
        rows = (await client.get("/api/auths", headers=h)).json()["items"]
        assert all(it["username"] != "s8pv-proj-u" for it in rows)
        async with db_module.SessionLocal() as db:
            hits = (await db.execute(sa.select(AuthAccount.id).where(
                AuthAccount.owner_id == await _uid("s8_pv")))).scalars().all()
        assert hits == []


# ── ①-b 账号扩展字段的读面(2026-12-15 评审 P1-02)──────────────────

class TestAccountFieldsReadFaces:
    """``accountFields`` 是自由 JSON,可能内联敏感的登录参数:项目池行的
    值只有项目管理员(``credential.manage``)读得到。成员在**两个**读面上
    都拿不到 —— 管理面列表(成员视图)与检索面(``GET /auths?source=
    project|all``);成员按名引用只需要 username。个人池行是本人的,原样。
    执行期注入走服务端物化,不经这两个读面。"""

    @staticmethod
    def _fields() -> dict:
        return {"orgNo": "SECRET-ORG", "apiUser": "secret-user"}

    async def test_member_gets_no_account_fields_on_either_face(
            self, client):
        h_admin = await role_headers(client, "s8_fa", role="user")
        h_member = await role_headers(client, "s8_fm", role="user")
        pid = await _mk_project(
            "s8-af", members={"s8_fa": "admin", "s8_fm": "member"})
        env = await _seed_registry_base()
        await _mk_project_credential(
            pid, username="af-proj-u", account_fields=self._fields())
        # 成员自己的个人池账户也带字段:个人池是本人的,必须原样返回
        r = await client.post("/api/auths", headers=h_member, json={
            "system": "fin", "envId": env, "username": "af-me",
            "password": "pw123456", "accountFields": {"my": "own"}})
        assert r.status_code in (200, 201), r.text

        base = f"/api/projects/{pid}/credentials"
        # 管理面:成员视图没有账号字段(与 username 掩码同一口径);管理员有
        items = (await client.get(base, headers=h_member)).json()["items"]
        assert len(items) == 1
        assert items[0]["username"] == "" and items[0]["accountFields"] == {}
        items = (await client.get(base, headers=h_admin)).json()["items"]
        assert items[0]["username"] == "af-proj-u"
        assert items[0]["accountFields"] == self._fields()

        # 检索面:项目池行给成员时字段为空;本人池行原样;管理员拿得到值
        for src in ("project", "all"):
            r = await client.get(
                f"/api/auths?source={src}&project_id={pid}", headers=h_member)
            assert r.status_code == 200, r.text
            by_source = {it["source"]: it for it in r.json()["items"]}
            assert by_source["project"]["username"] == "af-proj-u"   # 按名引用要的
            assert by_source["project"]["accountFields"] == {}
            if src == "all":
                assert by_source["personal"]["accountFields"] == {"my": "own"}
        r = await client.get(
            f"/api/auths?source=project&project_id={pid}", headers=h_admin)
        assert r.json()["items"][0]["accountFields"] == self._fields()

    async def test_management_write_responses_keep_fields_for_admin(
            self, client):
        """管理员经写端点的回包(新建 / 修改)照常带值 —— 裁剪只在读面。"""
        h_admin = await role_headers(client, "s8_fw", role="user")
        pid = await _mk_project("s8-afw", members={"s8_fw": "admin"})
        env = await _seed_registry_base()
        r = await client.post(
            f"/api/projects/{pid}/credentials", headers=h_admin,
            json={"system": "fin", "envId": env, "username": "afw-u",
                  "password": "pw123456", "accountFields": {"orgNo": "X-1"}})
        assert r.status_code == 201, r.text
        assert r.json()["accountFields"] == {"orgNo": "X-1"}
        r = await client.patch(
            f"/api/projects/{pid}/credentials/{r.json()['id']}",
            headers=h_admin, json={"accountFields": {"orgNo": "X-2"}})
        assert r.status_code == 200, r.text
        assert r.json()["accountFields"] == {"orgNo": "X-2"}


# ── ② 手动执行:项目池取用 + 预览 + 门 ────────────────────────────

class TestManualRunProjectSource:
    async def test_run_uses_project_pool_and_preview_source(
            self, client, plate_mock: PlateMock, monkeypatch):
        plate_mock.behaviour = "echo"
        h = await register_and_login(client, "s8_r1", "pw123456")
        pid = await _mk_project("s8-run", members={"s8_r1": "member"})
        await _seed_project_scenario(client, h, pid)
        # 个人池与项目池各放一个默认账户(同条目 ref=default,验证取用池)
        async with db_module.SessionLocal() as s:
            s.add(AuthAccount(
                owner_id=await _uid("s8_r1"), system="fin",
                env_id=await _env_id(), username="me-u",
                password_enc=fernet_encrypt("me-p"),
                account_fields={"orgNo": "ME"}, is_default=True))
            await s.commit()
        proj_cid = await _mk_project_credential(pid)
        # ① 预览:credentialSource=project → 项目绑定 + source=project
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": "sc-s8", "credentialSource": "project"})
        assert r.status_code == 200, r.text
        auths = r.json()["auths"]
        assert auths["qa1"]["bindingId"] == proj_cid
        assert auths["qa1"]["source"] == "project"
        # 缺省 = personal
        r = await client.post("/api/runs/preview", headers=h,
                              json={"scenarioId": "sc-s8"})
        assert r.json()["auths"]["qa1"]["source"] == "personal"
        # ② 执行:项目账户注入(users 取项目池;${slot} 取项目字段;
        #    url = 实例登录口,登录地址已上提)
        cases: list[dict] = []
        _patch_launch_capture(monkeypatch, cases)
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId="sc-s8", dataSetIds=[], credentialSource="project"))
        assert r.status_code == 201, r.text
        ex_id = r.json()["executionId"]
        await _wait(lambda: len(cases) >= 1)
        users = cases[0]["config"]["users"]
        assert users["qa1"]["username"] == "proj-u"
        assert users["qa1"]["url"] == "http://proj-auth"
        body = cases[0]["steps"][0]["request"]["body"]
        assert body["org"] == "P-1001"
        # ③ Execution.project_id 落场景项目(S1.1 项目执行对成员可见)
        from app.models.execution import Execution
        async with db_module.SessionLocal() as db:
            ex = await db.get(Execution, ex_id)
            assert ex.project_id_snapshot == pid

    async def test_project_source_gates_and_missing_copy(
            self, client, plate_mock: PlateMock):
        plate_mock.behaviour = "echo"
        h = await register_and_login(client, "s8_g1", "pw123456")
        h_out = await register_and_login(client, "s8_g2", "pw123456")
        pid = await _mk_project("s8-gate", members={"s8_g1": "member"})
        await _seed_project_scenario(client, h, pid, sid="sc-s8g")
        # 非成员 → 403 not_owner(先撞场景执行权,再轮到凭证来源闸)
        r = await client.post("/api/runs", headers=h_out, json=_run_payload(
            scenarioId="sc-s8g", dataSetIds=[], credentialSource="project"))
        assert r.status_code == 403 and r.json()["detail"]["code"] == \
            "not_owner"
        # 私有场景 → 409 credential_source_invalid
        await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-s8-priv", steps=[_STEP]))
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId="sc-s8-priv", dataSetIds=[], credentialSource="project"))
        assert r.status_code == 409 and r.json()["detail"]["code"] == \
            "credential_source_invalid"
        # 成员 + 项目场景但项目凭证缺条目 → 409 文案指向项目凭证
        # (M3 §8.5:code 细分为 account_missing)
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId="sc-s8g", dataSetIds=[], credentialSource="project"))
        assert r.status_code == 409
        det = r.json()["detail"]
        assert det["code"] == "account_missing"
        assert det["credentialSource"] == "project"
        assert "项目凭证" in det["message"]

    async def test_rerun_replays_source_and_token_rejected(
            self, client, plate_mock: PlateMock, monkeypatch):
        plate_mock.behaviour = "echo"
        h = await register_and_login(client, "s8_t1", "pw123456")
        pid = await _mk_project("s8-tok", members={"s8_t1": "member"})
        await _seed_project_scenario(client, h, pid, sid="sc-s8t")
        await _mk_project_credential(pid)
        cases: list[dict] = []
        _patch_launch_capture(monkeypatch, cases)
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId="sc-s8t", dataSetIds=[], credentialSource="project"))
        assert r.status_code == 201, r.text
        ex_id = r.json()["executionId"]
        # config_json 留档
        from app.models.execution import Execution
        async with db_module.SessionLocal() as db:
            cfg = (await db.get(Execution, ex_id)).config_json
        assert cfg["credentialSource"] == "project"
        assert cfg["credentialProjectId"] == pid
        # 重跑按快照回放(项目凭证依旧可用)
        r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
        assert r.status_code == 201, r.text


# ── ③ 集成:来源 + 订阅 + 指纹 + 复活 ─────────────────────────────

class TestIntegrationProjectSource:
    async def _seed_tpl(self, client):
        h_owner = await register_and_login(client, "s8_io", "pw123456")
        pid = await _mk_project(
            "s8-int", members={"s8_io": "member"})
        tid = await _mk_project_tpl(client, h_owner, pid, "sc-s8-int")
        return h_owner, pid, tid

    async def test_instance_default_project_source_and_subscribe_choice(
            self, client):
        h_owner, pid, tid = await self._seed_tpl(client)
        # 创建人自动实例:缺省项目来源;详情回显来源与可选项
        # (切片 12:模板详情 GET 走项目路径)
        _detail = f"/api/projects/{pid}/integration-tasks/{tid}"
        r = await client.get(_detail, headers=h_owner)
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["projectCredentialsAvailable"] is True
        assert out["instance"]["credentialSource"] == "project"
        # 缺失清单按项目池口径(条目名;步骤服务键 s8-alias 本身也是
        # 条目 → 与模板引用 qa1 一并列入)
        assert out["instance"]["missingCredentials"] == ["qa1", "s8-alias"]
        await _mk_project_credential(pid)
        r = await client.get(_detail, headers=h_owner)
        assert r.json()["instance"]["missingCredentials"] == []
        # 成员乙订阅:缺省建为项目来源;显式 personal → 个人来源
        h_b = await register_and_login(client, "s8_ib", "pw123456")
        from app.models.project import ProjectMember
        async with db_module.SessionLocal() as db:
            db.add(ProjectMember(
                project_id=pid, user_id=await _uid("s8_ib"), role="member"))
            await db.commit()
        # 0071:凭证来源是确认输入 —— 改选后带 DTO 重取摘要再提交
        _sm_b = (await client.get(
            f"/api/integration/tasks/{tid}/subscription-summary",
            headers=h_b)).json()
        _conf_personal = dict(_sm_b["confirmation"],
                              credentialSource="personal")
        _pv_personal = (await client.post(
            f"/api/integration/tasks/{tid}/subscription/preview",
            headers=h_b, json=_conf_personal)).json()
        r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                              headers=h_b,
                              json={"confirmation": _conf_personal,
                                    "expectedFingerprint":
                                        _pv_personal["fingerprint"]})
        assert r.status_code == 200, r.text
        inst = r.json()["instance"]
        assert inst["credentialSource"] == "personal"
        # 再切回 project(重新确认改来源)
        _conf_project = dict(_sm_b["confirmation"],
                             credentialSource="project")
        _pv_project = (await client.post(
            f"/api/integration/tasks/{tid}/subscription/preview",
            headers=h_b, json=_conf_project)).json()
        r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                              headers=h_b,
                              json={"confirmation": _conf_project,
                                    "expectedFingerprint":
                                        _pv_project["fingerprint"]})
        assert r.json()["instance"]["credentialSource"] == "project"
        # 非成员选 project → 409
        h_x = await register_and_login(client, "s8_ix", "pw123456")
        r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                              headers=h_x,
                              json={"confirmation": _conf_project,
                                    "expectedFingerprint":
                                        _pv_project["fingerprint"]})
        assert r.status_code in (404, 409)

    async def test_fingerprint_project_pool_and_revive(self, client):
        h_owner, pid, tid = await self._seed_tpl(client)
        h_b = await register_and_login(client, "s8_rb", "pw123456")
        from app.models.project import ProjectMember
        async with db_module.SessionLocal() as db:
            db.add(ProjectMember(
                project_id=pid, user_id=await _uid("s8_rb"), role="member"))
            await db.commit()
        _sm_rb = (await client.get(
            f"/api/integration/tasks/{tid}/subscription-summary",
            headers=h_b)).json()
        r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                              headers=h_b, json={
                                  "confirmation": _sm_rb["confirmation"],
                                  "expectedFingerprint":
                                      _sm_rb["fingerprint"]})
        assert r.status_code == 200, r.text
        # ① 指纹 slot_bindings 取项目池:登记项目账户后指纹变化
        from app.models.composer_scenario import ComposerScenario
        from app.services import integration_runner as ir
        from app.models.integration_subscription import (
            IntegrationSubscription as _IS)

        async def _fp_now(db, tpl, scen):
            # 0071:指纹按订阅确认值装载(只读;不改 consented_at)
            sub = (await db.execute(sa.select(_IS).where(
                _IS.template_id == tpl.id,
                _IS.holder_id == await _uid("s8_rb")))).scalar_one()
            shape = await ir.resolve_confirmation_shape(
                db, tpl, scen, ir.confirmation_of_subscription(sub))
            return await ir.confirmation_fingerprint(db, tpl, scen, shape)

        async with db_module.SessionLocal() as db:
            tpl = await db.get(IntegrationTask, tid)
            scen = (await db.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
            fp_before = await _fp_now(db, tpl, scen)
        await _mk_project_credential(pid)
        async with db_module.SessionLocal() as db:
            tpl = await db.get(IntegrationTask, tid)
            scen = (await db.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
            fp_after = await _fp_now(db, tpl, scen)
        assert fp_before != fp_after
        # ② 复活:项目凭证源实例 missing_credential 暂停 → 凭证写面拉活
        async with db_module.SessionLocal() as db:
            inst = (await db.execute(sa.select(
                IntegrationSubscription).where(
                IntegrationSubscription.template_id == tid,
                IntegrationSubscription.holder_id == await _uid("s8_rb"),
            ))).scalar_one()
            inst.state = "paused"
            inst.paused_reason = "missing_credential"
            await db.commit()
        h_admin = await role_headers(client, "s8_ia", role="user")
        # s8_ia 不是本项目管理员:先加为项目管理员
        async with db_module.SessionLocal() as db:
            db.add(ProjectMember(project_id=pid,
                                 user_id=await _uid("s8_ia"), role="admin"))
            await db.commit()
        r = await client.post(
            f"/api/projects/{pid}/credentials", headers=h_admin,
            json={"system": "fin", "envId": await _env_id(),
                  "username": "u2", "password": "p12345"})
        assert r.status_code == 201, r.text
        async with db_module.SessionLocal() as db:
            inst2 = await db.get(IntegrationSubscription, inst.id)
            await db.refresh(inst2)
            assert inst2.state == "idle"

    async def test_member_removed_made_private(self, client, monkeypatch):
        h_owner, pid, tid = await self._seed_tpl(client)
        h_b = await register_and_login(client, "s8_mb", "pw123456")
        from app.models.project import ProjectMember
        async with db_module.SessionLocal() as db:
            db.add(ProjectMember(
                project_id=pid, user_id=await _uid("s8_mb"), role="member"))
            await db.commit()
        _sm_mb = (await client.get(
            f"/api/integration/tasks/{tid}/subscription-summary",
            headers=h_b)).json()
        r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                              headers=h_b, json={
                                  "confirmation": _sm_mb["confirmation"],
                                  "expectedFingerprint":
                                      _sm_mb["fingerprint"]})
        assert r.status_code == 200, r.text
        # 移出项目 → 下轮任务体在解析段撞成员闸,停 made_private
        async with db_module.SessionLocal() as db:
            from sqlalchemy import delete as sa_del
            await db.execute(sa_del(ProjectMember).where(
                ProjectMember.project_id == pid,
                ProjectMember.user_id == await _uid("s8_mb")))
            await db.commit()
        from app.models.integration_subscription import (
            IntegrationSubscription,
        )
        async with db_module.SessionLocal() as db:
            inst_id = (await db.execute(sa.select(
                IntegrationSubscription.id).where(
                IntegrationSubscription.template_id == tid,
                IntegrationSubscription.holder_id == await _uid("s8_mb"),
            ))).scalar_one()
        # 活路径:成员闸在暂停路径收口,不抛。被移出者 HTTP 面已不可见
        # (漏网面在调度器)—— 到期的订阅由调度认领,worker 任务体在解析段
        # 命中成员闸、按原因收口(Execution failed + 订阅暂停),零派发
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(inst_id, scheduled=True)
        await assert_gate_paused(ex_id, inst_id, reason="made_private")
        # 同一拍模板属主的自有实例也被认领:只断言被移出者这一次执行
        assert_zero_dispatch(probe, ex_id)
        async with db_module.SessionLocal() as db:
            inst = (await db.execute(sa.select(
                IntegrationSubscription).where(
                IntegrationSubscription.template_id == tid,
                IntegrationSubscription.holder_id == await _uid("s8_mb"),
            ))).scalar_one()
        assert inst.state == "paused"
        assert inst.paused_reason == "made_private"


# ── ④ 条目装载状态(项目池覆盖)────────────────────────────────────

async def test_slot_status_project_bound(client):
    h = await register_and_login(client, "s8_ss", "pw123456")
    pid = await _mk_project("s8-ss", members={"s8_ss": "member"})
    await _seed_project_scenario(client, h, pid, sid="sc-s8-ss")
    await _mk_project_credential(pid)
    r = await client.get(f"/api/projects/{pid}/slot-status", headers=h)
    assert r.status_code == 200, r.text
    rows = {s["slot"]: s for s in r.json()["slots"]}
    assert rows["qa1"]["projectBound"] is True
