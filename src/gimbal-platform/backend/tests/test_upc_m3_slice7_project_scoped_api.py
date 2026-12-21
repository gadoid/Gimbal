"""UPC 阶段 4 切片 7 — 项目作用域 API(D6 唯一正式契约;验收 16 项目腿)。

钉住(计划 §切片 7):

* **settings 聚合端点**(冻结设计 §9 之外的新增契约):默认环境唯一
  写面 = ``PATCH /projects/{id}/settings``,``project_default_environment``
  能力判定 + Public 显式 403 ``capability_forbidden``;旧 PATCH 带
  ``defaultEnvironmentId`` 422 不静默忽略;归档/deleting 写 409;
* **项目作用域 scenarios**:GET/POST/execute/copy —— 归属由路径在
  创建时确定,copy 遵循 D5(路径项目 = 源归属,目标 =
  ``targetProjectId`` 显式指定,目标三 kind 创建门 = 能力 + 同区映射);
  execute 能力门(公共项目关执行 403);
* **项目作用域 suites / exec-configs / carry / integration-tasks**:
  薄路由与全局被替代面同一实现;请求体越权改归属 422
  ``path_body_conflict``;项目不可见 404;模块能力门(Public 的项目
  ExecConfig)403;
* **项目作用域 report-definitions**:GET/POST/PUT/DELETE,归属 = 路径
  项目;表 B 勘误(read + member、write/delete + contributor)后
  Normal 项目成员可读写、项目用户只读 403;路径与源归属不符 404;
  请求体 ``public`` 旗标 422;公共创建 = 治理面(403);
* **错误契约统一**:404 ``not_found`` / 403 ``capability_forbidden``
  两码判定项目失效与模块关闭(M4 切片 10 消费面);
* **组合诊断与探测上下文**(只读;切片 13 前置):同名候选按 service
  排序比较 {service, alias} 对 —— 完全一致才 ``exactMatch``;
  相同名称但 alias 不同不得误复用;条目诊断零明文(聚合布尔)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.project import Project
from app.models.service_identity import ServiceIdentity
from sqlalchemy import select

from .helpers import (
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
    wait_until,
)
from .test_run_m1_capabilities import _patch_launch_capture
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

_STEP = {"kind": "step",
         "call": {"service": "svc-a", "method": "GET", "path": "/x"},
         "request": {"kind": "request", "body": {}}, "strategy": []}


async def _mk_env(name: str, *, is_default: bool = False) -> int:
    async with db_module.SessionLocal() as s:
        from app.models.environment import Environment

        env = Environment(name=name, description="",
                          is_default=is_default)
        s.add(env)
        await s.commit()
        return env.id


async def _proj(pid: int) -> Project | None:
    async with db_module.SessionLocal() as s:
        return await s.get(Project, pid)


async def _pub_pid() -> int | None:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(Project.id).where(
            Project.kind == "public"))).scalar_one_or_none()


async def _seed_service_face(base: str = "svc-a", system: str = "Fin") -> None:
    """主档 + 实例行(组合诊断/探测布景;env 显式化)。"""
    async with db_module.SessionLocal() as s:
        from app.models.service import Service

        if (await s.execute(select(Service.id).where(
                Service.name == base))).scalar_one_or_none() is None:
            from app.models.system_env_instance import SystemEnvInstance

            env_id = await _mk_env(f"{base}-env")
            s.add(Service(name=base, system=system, kind="plate"))
            s.add(SystemEnvInstance(system=system, env_id=env_id))
        await s.commit()


async def _seed_alias(alias: str, base: str = "svc-a", *,
                      ref_mode: str = "default",
                      ref_username: str = "") -> None:
    async with db_module.SessionLocal() as s:
        if (await s.execute(select(ServiceIdentity.id).where(
                ServiceIdentity.alias_name == alias))
        ).scalar_one_or_none() is not None:
            return
        env_id = await _mk_env(f"{alias}-env")
        s.add(ServiceIdentity(alias_name=alias, base_service=base,
                              env_id=env_id, ref_mode=ref_mode,
                              ref_username=ref_username))
        await s.commit()


async def _seed_account(username: str, system: str = "Fin", *,
                        project_id: int | None = None,
                        is_default: bool = False) -> None:
    async with db_module.SessionLocal() as s:
        from app.models.auth_account import AuthAccount

        uid = await mk_user_with_space(username)
        env_id = await _mk_env(f"{username}-acc-env")
        s.add(AuthAccount(owner_id=uid, system=system,
                          username=f"{username}-cred", password_enc="",
                          env_id=env_id, project_id=project_id,
                          is_default=is_default))
        await s.commit()


# ══ settings(切片 7 新增契约)══════════════════════════════════════

async def test_settings_aggregate_faces(client):
    owner = await role_headers(client, "s7_set_o", role="user")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "s7-set-priv", "kind": "private"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]

    # GET 聚合读面(缺省 None)
    r = await client.get(f"/api/projects/{pid}/settings", headers=owner)
    assert r.status_code == 200, r.text
    assert r.json()["projectId"] == pid
    assert r.json()["defaultEnvironmentId"] is None

    # 旧 PATCH 带 defaultEnvironmentId → 422(不静默忽略)
    env = await _mk_env("s7-set-env")
    r = await client.patch(f"/api/projects/{pid}", headers=owner,
                           json={"defaultEnvironmentId": env})
    assert r.status_code == 422, r.text
    # settings 唯一写面:不存在环境 422;设置成功 + 名称投影
    r = await client.patch(f"/api/projects/{pid}/settings", headers=owner,
                           json={"defaultEnvironmentId": 999999})
    assert r.status_code == 422, r.text
    r = await client.patch(f"/api/projects/{pid}/settings", headers=owner,
                           json={"defaultEnvironmentId": env})
    assert r.status_code == 200, r.text
    assert r.json()["defaultEnvironmentId"] == env
    assert r.json()["defaultEnvironmentName"] == "s7-set-env"
    # 元数据仍走 PATCH /projects(名称/描述)
    r = await client.patch(f"/api/projects/{pid}", headers=owner,
                           json={"name": "s7-set-priv-2"})
    assert r.status_code == 200, r.text
    assert r.json()["defaultEnvironmentId"] == env


async def test_settings_public_capability_gate(client):
    owner = await role_headers(client, "s7_set_pub", role="user")
    pub = await _pub_pid()
    env = await _mk_env("s7-set-pub-env")
    r = await client.get(f"/api/projects/{pub}/settings", headers=owner)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"
    r = await client.patch(f"/api/projects/{pub}/settings", headers=owner,
                           json={"defaultEnvironmentId": env})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"


async def test_settings_normal_role_and_lifecycle_gates(client):
    adm = await role_headers(client, "s7_set_adm", role="user")
    mem = await role_headers(client, "s7_set_mem", role="user")
    usr = await role_headers(client, "s7_set_usr", role="user")
    pid = await mk_normal_project("s7-set-norm", {
        "s7_set_adm": "admin", "s7_set_mem": "member",
        "s7_set_usr": "user"})
    env = await _mk_env("s7-set-norm-env")
    # 项目用户(只读 + 执行)读 200;写 = 管理面 → 项目成员 403
    r = await client.get(f"/api/projects/{pid}/settings", headers=usr)
    assert r.status_code == 200, r.text
    r = await client.patch(f"/api/projects/{pid}/settings", headers=mem,
                           json={"defaultEnvironmentId": env})
    assert r.status_code == 403, r.text
    # 项目管理员可写
    r = await client.patch(f"/api/projects/{pid}/settings", headers=adm,
                           json={"defaultEnvironmentId": env})
    assert r.status_code == 200, r.text
    # 归档起禁止写(§13.1;读面保持)
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "archived"
        await s.commit()
    r = await client.patch(f"/api/projects/{pid}/settings", headers=adm,
                           json={"defaultEnvironmentId": None})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    # 删除态管理面封闭(0076)
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "deleting"
        await s.commit()
    r = await client.patch(f"/api/projects/{pid}/settings", headers=adm,
                           json={})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"


# ══ scenarios(GET / POST / copy D5 / execute)══════════════════════

async def test_project_scenarios_list_create(client, plate_mock: PlateMock):  # noqa: F811
    owner = await role_headers(client, "s7_scn_o", role="user")
    other = await role_headers(client, "s7_scn_x", role="user")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "s7-scn-priv", "kind": "private"})
    pid = r.json()["id"]

    # 项目路径创建(归属 = 路径项目)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft("sc-s7-priv", steps=[_STEP]))
    assert r.status_code == 201, r.text
    assert r.json()["projectId"] == pid
    # 列表(可见性 = 项目可见;他者 404 不泄露)
    r = await client.get(f"/api/projects/{pid}/scenarios", headers=owner)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["meta"]["scenarioId"] == "sc-s7-priv"
    r = await client.get(f"/api/projects/{pid}/scenarios", headers=other)
    assert r.status_code == 404, r.text
    # options 镜头
    r = await client.get(f"/api/projects/{pid}/scenarios?fields=options",
                         headers=owner)
    assert r.status_code == 200
    assert r.json()["items"][0]["scenarioId"] == "sc-s7-priv"


async def test_project_scenarios_normal_role_gates(
        client, plate_mock: PlateMock):  # noqa: F811
    adm = await role_headers(client, "s7_scn_adm", role="user")
    usr = await role_headers(client, "s7_scn_usr", role="user")
    pid = await mk_normal_project("s7-scn-norm", {
        "s7_scn_adm": "admin", "s7_scn_usr": "user"})
    # 项目用户只读 + 执行:项目路径创建 403(表 C content.create:普通项目
    # 的可写角色;授权体系切片 1d 起回 behavior_forbidden 并带 behavior 键)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=usr,
                          json=make_draft("sc-s7-nusr", steps=[_STEP]))
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    assert r.json()["detail"]["behavior"] == "content.create"
    # 项目管理员可创建;请求体越权改归属 422
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-nadm", steps=[_STEP]))
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/api/projects/{pid}/scenarios?projectId=999999", headers=adm,
        json=make_draft("sc-s7-nadm2", steps=[_STEP]))
    # 查询参数在项目路径被忽略:目标恒 = 路径项目(路径 = 唯一归属)
    assert r.status_code == 201, r.text
    assert r.json()["projectId"] == pid
    # 归档起先权限后状态:项目用户仍是 403(无资格),项目管理员 409
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "archived"
        await s.commit()
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=usr,
                          json=make_draft("sc-s7-nusr2", steps=[_STEP]))
    assert (r.status_code, r.json()["detail"]["code"]) == (
        403, "behavior_forbidden"), r.text
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-nadm3", steps=[_STEP]))
    assert (r.status_code, r.json()["detail"]["code"]) == (
        409, "project_not_active"), r.text


async def test_project_scenario_copy_d5(client, plate_mock: PlateMock):  # noqa: F811
    adm = await role_headers(client, "s7_cpy_adm", role="user")
    pid = await mk_normal_project("s7-cpy-norm", {"s7_cpy_adm": "admin"})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-src", steps=[_STEP],
                                          name="S7 源"))
    assert r.status_code == 201, r.text
    # 目标 = 调用者自己的**另一个**私有空间(D5:targetProjectId 显式
    # 指定;他人私有空间在目标创建门 404)
    r = await client.post("/api/projects", headers=adm,
                          json={"name": "s7-cpy-tgt", "kind": "private"})
    assert r.status_code == 201, r.text
    tpid = r.json()["id"]
    # 第二个源场景(同名冲突腿用)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-src2", steps=[_STEP],
                                          name="S7 源2"))
    assert r.status_code == 201, r.text
    # 缺 targetProjectId → 422
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-src/copy",
                          headers=adm, json={})
    assert r.status_code == 422, r.text
    # 路径与源归属不符 → 404(他项目场景走他项目路径)
    r = await client.post(f"/api/projects/{tpid}/scenarios/sc-s7-src/copy",
                          headers=adm,
                          json={"targetProjectId": tpid})
    assert r.status_code == 404, r.text
    # D5 正腿:复制到目标项目;副本落目标
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-src/copy",
                          headers=adm,
                          json={"targetProjectId": tpid,
                                "name": "S7 副本"})
    assert r.status_code == 201, r.text
    copy_id = r.json()["meta"]["scenarioId"]
    async with db_module.SessionLocal() as s:
        from app.models.composer_scenario import ComposerScenario

        row = (await s.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == copy_id))).scalar_one()
        assert row.project_id == tpid
    # 同名再复制 → 409 + suggestion(目标项目域软校验)
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-src2/copy",
                          headers=adm,
                          json={"targetProjectId": tpid, "name": "S7 副本"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "name_taken"
    assert "suggestion" in r.json()["detail"]
    # 目标 = 公共项目 → 同区映射拒绝(内容进公共只有发布一条路)
    pub = await _pub_pid()
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-src/copy",
                          headers=adm, json={"targetProjectId": pub})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "public_project_create_forbidden"


async def test_project_scenario_execute(client, plate_mock: PlateMock,  # noqa: F811
                                        monkeypatch: pytest.MonkeyPatch):
    from .conftest import seed_identity_fixture

    adm = await role_headers(client, "s7_exe_adm", role="user")
    pid = await mk_normal_project("s7-exe-norm", {"s7_exe_adm": "admin"})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-exe", steps=[_STEP]))
    assert r.status_code == 201, r.text
    # 地址 ③ 层布景(派发硬门:sdk-a 需部署行落点;四件套一键)
    from app.models.user import User

    async with db_module.SessionLocal() as s:
        adm_uid = (await s.execute(select(User.id).where(
            User.username == "s7_exe_adm"))).scalar_one()
        await seed_identity_fixture(
            s, alias="svc-a-main", username="s7-exe-cred", password="x",
            service="svc-a", owner_id=adm_uid)
    calls: list[dict] = []
    _patch_launch_capture(monkeypatch, calls)
    # 项目路径执行(场景 = 路径场景;body.scenarioId 省略)
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-exe/execute",
                          headers=adm, json={})
    assert r.status_code == 201, r.text
    # 请求体越权改目标 → 422
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-exe/execute",
                          headers=adm, json={"scenarioId": "sc-other"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "path_body_conflict"
    # 路径与源归属不符 → 404
    r = await client.post(
        f"/api/projects/{pid}/scenarios/sc-elsewhere/execute",
        headers=adm, json={})
    assert r.status_code == 404, r.text
    # 执行行真实落库(虚行路径:场景单跑)
    from app.models.execution import Execution

    async with db_module.SessionLocal() as s:
        n = (await s.execute(select(Execution.id).where(
            Execution.project_id_snapshot == pid))).scalars().all()
    assert len(n) >= 1
    # 归档起禁止新执行(§13.1):统一门在行装载之前就 409。修前请求穿到
    # 执行闸,回的是 403 not_owner —— 把「项目冻结」说成了「不是属主」
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "archived"
        await s.commit()
    # 第一次执行的派发是异步的:等它到了引擎再采样 —— 采样早于它的话,这条
    # 「归档后不再发起」的断言会被它自己的那一次 launch 撞红(并行满载时偶发)
    await wait_until(lambda: len(calls) >= 1)
    launched = len(calls)
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-s7-exe/execute",
                          headers=adm, json={})
    assert (r.status_code, r.json()["detail"]["code"]) == (
        409, "project_not_active"), r.text
    assert len(calls) == launched


async def test_project_scenario_execute_public_gate(client):
    """公共项目执行能力关闭(§7):403 capability_forbidden(模块门)。"""
    usr = await role_headers(client, "s7_exe_pub", role="user")
    pub = await _pub_pid()
    r = await client.post(
        f"/api/projects/{pub}/scenarios/sc-anything/execute",
        headers=usr, json={})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"


# ══ suites(GET / POST)═════════════════════════════════════════════

async def test_project_suites_faces(client):
    adm = await role_headers(client, "s7_sui_adm", role="user")
    other = await role_headers(client, "s7_sui_x", role="user")
    pid = await mk_normal_project("s7-sui-norm", {"s7_sui_adm": "admin"})
    r = await client.post(f"/api/projects/{pid}/suites", headers=adm,
                          json={"name": "S7 套件"})
    assert r.status_code == 201, r.text
    # 请求体归属键退役(schema 422;切片 12:body.projectId 不再进套件面
    # —— FastAPI 校验错,不再是旧路由 _conflict)
    r = await client.post(f"/api/projects/{pid}/suites", headers=adm,
                          json={"name": "S7 越权", "projectId": 999999})
    assert r.status_code == 422, r.text
    assert "退役" in r.text
    # 列表(项目域;他者 404)
    r = await client.get(f"/api/projects/{pid}/suites", headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["name"] == "S7 套件"
    r = await client.get(f"/api/projects/{pid}/suites", headers=other)
    assert r.status_code == 404, r.text


# ══ exec-configs(项目变体;Public 模块门)══════════════════════════

async def test_project_exec_configs_faces(client):
    adm = await role_headers(client, "s7_exe_adm2", role="user")
    pid = await mk_normal_project("s7-exc-norm", {"s7_exe_adm2": "admin"})
    # scope/projectId 请求体键退役(切片 12):schema 422 指路(FastAPI
    # 校验错,不再是旧路由 _conflict)
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=adm,
                          json={"name": "cfg-a", "scope": "user"})
    assert r.status_code == 422, r.text
    assert "退役" in r.text
    # 正腿创建(归属 = 路径项目;请求体不再带 scope/projectId)
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=adm,
                          json={"name": "cfg-a", "isDefault": True})
    assert r.status_code == 201, r.text
    cfg = r.json()
    assert cfg["scope"] == "project"
    # 列表 + 详情
    r = await client.get(f"/api/projects/{pid}/exec-configs", headers=adm)
    assert r.status_code == 200 and len(r.json()) == 1
    # CAS 保存(revision 必填)
    r = await client.patch(
        f"/api/projects/{pid}/exec-configs/{cfg['id']}", headers=adm,
        json={"expectedRevision": cfg["revision"], "name": "cfg-a2"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "cfg-a2"
    # 路径与源归属不符:他项目路径访问 → 404
    pid2 = await mk_normal_project("s7-exc-norm2", {"s7_exe_adm2": "admin"})
    r = await client.get(f"/api/projects/{pid2}/exec-configs/{cfg['id']}",
                         headers=adm)
    assert r.status_code == 404, r.text
    # 删除
    r = await client.delete(f"/api/projects/{pid}/exec-configs/{cfg['id']}",
                            headers=adm)
    assert r.status_code == 204, r.text


async def test_project_exec_configs_public_module_gate(client):
    usr = await role_headers(client, "s7_exc_pub", role="user")
    pub = await _pub_pid()
    r = await client.get(f"/api/projects/{pub}/exec-configs", headers=usr)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"
    # 干净请求体(schema 已无 scope/projectId 键)→ 能力闸 403 在校验后
    # 真实命中(模块门覆盖;带 retired 键会先撞 schema 422)
    r = await client.post(f"/api/projects/{pub}/exec-configs", headers=usr,
                          json={"name": "cfg-p"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"


# ══ carry(项目层 / 公共层;路径钉死)═══════════════════════════════

async def test_project_carry_faces(client):
    adm = await role_headers(client, "s7_car_adm", role="user")
    mem = await role_headers(client, "s7_car_mem", role="user")
    pid = await mk_normal_project("s7-car-norm", {
        "s7_car_adm": "admin", "s7_car_mem": "member"})
    # 项目层默认值写(管理员;键域 = 指针 $.x,与 store 归一同域)
    r = await client.put(f"/api/projects/{pid}/carry/defaults", headers=adm,
                         json={"defaults": {"$.appCode": {"value": 1}}})
    assert r.status_code in (200, 201), r.text
    # 成员可读;非管理员写 403(表 C carry.write:项目管理员)
    r = await client.get(f"/api/projects/{pid}/carry/defaults", headers=mem)
    assert r.status_code == 200, r.text
    assert r.json()["scope"] == "project"
    assert r.json()["scopeId"] == pid
    assert r.json()["defaults"]["$.appCode"]["value"] == 1
    r = await client.put(f"/api/projects/{pid}/carry/defaults", headers=mem,
                         json={"defaults": {"$.other": {"value": 2}}})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    assert r.json()["detail"]["behavior"] == "carry.write"
    # 非成员 404
    other = await role_headers(client, "s7_car_x", role="user")
    r = await client.get(f"/api/projects/{pid}/carry/defaults", headers=other)
    assert r.status_code == 404, r.text
    # 服务键绑定面
    r = await client.put(f"/api/projects/{pid}/carry/bindings/svc-a",
                         headers=adm,
                         json={"bindings": {"$.timeout": {"value": 30}}})
    assert r.status_code in (200, 201), r.text
    r = await client.get(f"/api/projects/{pid}/carry/bindings/svc-a",
                         headers=adm)
    assert r.status_code == 200 and "$.timeout" in r.json()["bindings"]
    # 私有空间 carry 值层开放(DP-04:§7 矩阵 project_carry[private]
    # =True,容器能力;属主读写,他人不可见 → 404 不泄露存在性)
    owner = await role_headers(client, "s7_car_o", role="user")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "s7-car-priv", "kind": "private"})
    ppid = r.json()["id"]
    r = await client.get(f"/api/projects/{ppid}/carry/defaults",
                         headers=owner)
    assert r.status_code == 200, r.text
    assert r.json()["scope"] == "project"
    assert r.json()["scopeId"] == ppid
    r = await client.put(f"/api/projects/{ppid}/carry/defaults",
                         headers=owner,
                         json={"defaults": {"$.priv": {"value": 9}}})
    assert r.status_code in (200, 201), r.text
    r = await client.get(f"/api/projects/{ppid}/carry/defaults",
                         headers=owner)
    assert r.json()["defaults"]["$.priv"]["value"] == 9
    # 非属主对私有空间 carry 面 404(可见性门,不泄露存在性)
    r = await client.get(f"/api/projects/{ppid}/carry/defaults",
                         headers=other)
    assert r.status_code == 404, r.text


async def test_project_carry_public_layer(client):
    """公共项目路径 = 公共层(旧 ?scope=global 的承接面):读全员,写
    Admin+(表 C carry.write 公共库格 = 平台 admin;拒绝码是权限步的
    behavior_forbidden)。"""
    usr = await role_headers(client, "s7_car_pub", role="user")
    adm = await role_headers(client, "s7_car_padm", role="admin")
    pub = await _pub_pid()
    r = await client.get(f"/api/projects/{pub}/carry/defaults", headers=usr)
    assert r.status_code == 200, r.text
    r = await client.put(f"/api/projects/{pub}/carry/defaults", headers=usr,
                         json={"defaults": {"$.p.q": {"value": 1}}})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    r = await client.put(f"/api/projects/{pub}/carry/defaults", headers=adm,
                         json={"defaults": {"$.p.q": {"value": 1}}})
    assert r.status_code in (200, 201), r.text


# ══ integration-tasks(GET / POST / 详情)═══════════════════════════

async def test_project_integration_tasks(client, plate_mock: PlateMock):  # noqa: F811
    adm = await role_headers(client, "s7_itk_adm", role="user")
    other = await role_headers(client, "s7_itk_x", role="user")
    pid = await mk_normal_project("s7-itk-norm", {"s7_itk_adm": "admin"})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-s7-itk", steps=[_STEP]))
    assert r.status_code == 201, r.text
    # 项目路径创建(归属 = 路径项目)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=adm,
                          json={"name": "S7 模板", "scenarioId": "sc-s7-itk",
                                "triggerCron": "*/5 * * * *",
                                "resultPolicy": "latest"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["projectId"] == pid
    # 请求体越权改归属 422
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=adm,
                          json={"name": "S7 越权", "scenarioId": "sc-s7-itk",
                                "projectId": 999999})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "path_body_conflict"
    # 列表(项目域;他者 404)
    r = await client.get(f"/api/projects/{pid}/integration-tasks",
                         headers=adm)
    assert r.status_code == 200 and len(r.json()["items"]) == 1
    r = await client.get(f"/api/projects/{pid}/integration-tasks",
                         headers=other)
    assert r.status_code == 404, r.text
    # 详情(行属于路径项目)
    r = await client.get(f"/api/projects/{pid}/integration-tasks/{tid}",
                         headers=adm)
    assert r.status_code == 200 and r.json()["id"] == tid


# ══ report-definitions(CRUD + 表 B 勘误)═══════════════════════════

# M2 ReportDefinition 顶层展开缺省即合法(strict 形状,extra=forbid);
# 空定义 = 全缺省(selection/projection/presentation 各取平台缺省)
_DEF = {"definition": {}}


async def test_project_report_definitions_normal_roles(client):
    adm = await role_headers(client, "s7_rep_adm", role="user")
    mem = await role_headers(client, "s7_rep_mem", role="user")
    usr = await role_headers(client, "s7_rep_usr", role="user")
    pid = await mk_normal_project("s7-rep-norm", {
        "s7_rep_adm": "admin", "s7_rep_mem": "member",
        "s7_rep_usr": "user"})
    # 项目管理员创建(归属 = 路径项目)
    r = await client.post(f"/api/projects/{pid}/report-definitions",
                          headers=adm, json={"name": "R1", **_DEF})
    assert r.status_code == 201, r.text
    did = r.json()["id"]
    # 项目成员:可读 + 可写(表 B 勘误:read + member,write + contributor)
    r = await client.get(f"/api/projects/{pid}/report-definitions",
                         headers=mem)
    assert r.status_code == 200 and len(r.json()) == 1
    r = await client.get(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=mem)
    assert r.status_code == 200, r.text
    r = await client.put(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=mem, json={"name": "R1-mem"})
    assert r.status_code == 200, r.text
    # 项目用户只读:读 200;新建 / 修改 403 behavior_forbidden(表 C
    # content.create / content.write:普通项目的可写角色;带 behavior 键)
    r = await client.get(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=usr)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/projects/{pid}/report-definitions",
                          headers=usr, json={"name": "R2", **_DEF})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    assert r.json()["detail"]["behavior"] == "content.create"
    r = await client.put(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=usr, json={"name": "R1-usr"})
    assert (r.status_code, r.json()["detail"]["code"]) == (
        403, "behavior_forbidden"), r.text
    assert r.json()["detail"]["behavior"] == "content.write"
    # 请求体归属旗标(public)→ 422;越权改归属不可静默
    r = await client.put(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=adm, json={"public": True})
    assert r.status_code == 422, r.text
    # 全局面成员可读(表 B 勘误的全局面投影:详情 can(read))
    r = await client.get(f"/api/report-definitions/{did}", headers=mem)
    assert r.status_code == 200, r.text
    # 归档起先权限后状态:项目用户 403(无资格),成员 409;读面不冻结
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "archived"
        await s.commit()
    r = await client.put(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=usr, json={"name": "R1-usr2"})
    assert (r.status_code, r.json()["detail"]["code"]) == (
        403, "behavior_forbidden"), r.text
    r = await client.delete(f"/api/projects/{pid}/report-definitions/{did}",
                            headers=usr)
    assert (r.status_code, r.json()["detail"]["code"]) == (
        403, "behavior_forbidden"), r.text
    assert r.json()["detail"]["behavior"] == "content.delete"
    r = await client.put(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=mem, json={"name": "R1-mem2"})
    assert (r.status_code, r.json()["detail"]["code"]) == (
        409, "project_not_active"), r.text
    r = await client.delete(f"/api/projects/{pid}/report-definitions/{did}",
                            headers=mem)
    assert (r.status_code, r.json()["detail"]["code"]) == (
        409, "project_not_active"), r.text
    r = await client.get(f"/api/projects/{pid}/report-definitions/{did}",
                         headers=usr)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        proj = await s.get(Project, pid)
        proj.status = "active"
        await s.commit()
    # 成员经全局面可删(表 B delete + contributor)
    r = await client.delete(f"/api/projects/{pid}/report-definitions/{did}",
                            headers=mem)
    assert r.status_code == 204, r.text


async def test_project_report_definitions_cross_project_and_public(client):
    adm = await role_headers(client, "s7_rep2_adm", role="admin")
    pid = await mk_normal_project("s7-rep-norm2", {"s7_rep2_adm": "admin"})
    pid2 = await mk_normal_project("s7-rep-norm3", {"s7_rep2_adm": "admin"})
    r = await client.post(f"/api/projects/{pid}/report-definitions",
                          headers=adm, json={"name": "RX", **_DEF})
    did = r.json()["id"]
    # 路径与源归属不符 → 404(不泄露他项目行)
    r = await client.get(f"/api/projects/{pid2}/report-definitions/{did}",
                         headers=adm)
    assert r.status_code == 404, r.text
    r = await client.put(f"/api/projects/{pid2}/report-definitions/{did}",
                         headers=adm, json={"name": "RX2"})
    assert r.status_code == 404, r.text
    # 公共项目:普通用户创建 403(公共库的报告定义没有发布这条路,由平台
    # 治理面直接维护 —— 键 public.govern,Admin+);Admin+ 201 + isPublic
    pub = await _pub_pid()
    r = await client.post(f"/api/projects/{pub}/report-definitions",
                          headers=adm, json={"name": "R-pub", **_DEF})
    assert r.status_code == 201, r.text
    assert r.json()["isPublic"] is True
    pub_did = r.json()["id"]
    usr = await role_headers(client, "s7_rep2_usr", role="user")
    r = await client.post(f"/api/projects/{pub}/report-definitions",
                          headers=usr, json={"name": "R-pub2", **_DEF})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    assert r.json()["detail"]["behavior"] == "public.govern"
    # 公共定义可读(全员);维护者转移仍走全局治理入口(存在性)
    r = await client.get(f"/api/projects/{pub}/report-definitions/{pub_did}",
                         headers=usr)
    assert r.status_code == 200, r.text
    # 公共库上的改 / 删由行级管辖(表 B):编辑只有维护者;撤下另有 Admin+
    adm2 = await role_headers(client, "s7_rep2_adm2", role="admin")
    for headers in (usr, adm2):
        r = await client.put(f"/api/projects/{pub}/report-definitions/{pub_did}",
                             headers=headers, json={"name": "R-pub-x"})
        assert (r.status_code, r.json()["detail"]["code"]) == (
            403, "not_maintainer"), r.text
    r = await client.delete(f"/api/projects/{pub}/report-definitions/{pub_did}",
                            headers=usr)
    assert (r.status_code, r.json()["detail"]["code"]) == (
        403, "not_maintainer"), r.text
    r = await client.delete(f"/api/projects/{pub}/report-definitions/{pub_did}",
                            headers=adm2)
    assert r.status_code == 204, r.text


async def test_project_report_definitions_m2_gate(client):
    adm = await role_headers(client, "s7_rep3_adm", role="user")
    pid = await mk_normal_project("s7-rep-norm4", {"s7_rep3_adm": "admin"})
    # M2 形状闸:坏定义 422 report_definition_invalid
    r = await client.post(f"/api/projects/{pid}/report-definitions",
                          headers=adm, json={"name": "R-bad",
                                             "definition": {"nope": 1}})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "report_definition_invalid"


# ══ 组合诊断与探测上下文(只读;切片 13 前置)══════════════════════

async def test_combo_probe_context_and_diagnosis(client):
    adm = await role_headers(client, "s7_cmb_adm", role="user")
    mem = await role_headers(client, "s7_cmb_mem", role="user")
    pid = await mk_normal_project("s7-cmb-norm", {
        "s7_cmb_adm": "admin", "s7_cmb_mem": "member"})
    await _seed_service_face()
    await _seed_alias("svc-a-main", "svc-a")
    # 组合(既有 CRUD 面)
    r = await client.post(f"/api/projects/{pid}/account-combos",
                          headers=adm,
                          json={"name": "S7 组合",
                                "entries": [{"service": "svc-a",
                                             "alias": "svc-a-main"}]})
    assert r.status_code == 201, r.text
    combo_id = r.json()["id"]
    # 探测上下文:同名同条目 → exactMatch(切片 13 重试复用语义)
    r = await client.post(f"/api/projects/{pid}/account-combos/probe-context",
                          headers=adm,
                          json={"name": "S7 组合",
                                "entries": [{"service": "svc-a",
                                             "alias": "svc-a-main"}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["nameExists"] is True and body["exactMatch"] is True
    assert body["matchingComboId"] == combo_id
    assert body["entries"][0]["ok"] is True
    assert body["entries"][0]["aliasRegistered"] is True
    assert body["entries"][0]["baseMatch"] is True
    # 相同名称但 alias 不同 → 不得误复用(exactMatch False)
    await _seed_alias("svc-a-alt", "svc-a")
    r = await client.post(f"/api/projects/{pid}/account-combos/probe-context",
                          headers=adm,
                          json={"name": "S7 组合",
                                "entries": [{"service": "svc-a",
                                             "alias": "svc-a-alt"}]})
    assert r.json()["nameExists"] is True
    assert r.json()["exactMatch"] is False
    assert r.json()["matchingComboId"] is None
    # 未登记别名 → ok False(诊断信号)
    r = await client.post(f"/api/projects/{pid}/account-combos/probe-context",
                          headers=adm,
                          json={"entries": [{"service": "svc-a",
                                             "alias": "svc-a-ghost"}]})
    assert r.json()["entries"][0]["ok"] is False
    assert r.json()["entries"][0]["aliasRegistered"] is False
    # 既有组合诊断(条目注册事实;账户未装载 → False,零明文)
    r = await client.get(
        f"/api/projects/{pid}/account-combos/{combo_id}/diagnosis",
        headers=mem)
    assert r.status_code == 200, r.text
    entry = r.json()["entries"][0]
    assert entry["ok"] is True
    assert entry["system"] == "Fin"
    assert entry["instanceCount"] >= 1
    assert entry["myAccountsLoaded"] is False
    assert "username" not in entry
    # 装载本人默认账户后 resolvedForMe 翻真(ref_mode=default)
    await _seed_account("s7_cmb_adm", is_default=True)
    r = await client.get(
        f"/api/projects/{pid}/account-combos/{combo_id}/diagnosis",
        headers=adm)
    assert r.json()["entries"][0]["myAccountsLoaded"] is True
    # 非成员 404
    other = await role_headers(client, "s7_cmb_x", role="user")
    r = await client.post(f"/api/projects/{pid}/account-combos/probe-context",
                          headers=other, json={})
    assert r.status_code == 404, r.text


async def test_project_scoped_not_found_codes(client):
    """统一错误契约:不可见项目一律 404 not_found(读写同判)。"""
    owner = await role_headers(client, "s7_nf_o", role="user")
    other = await role_headers(client, "s7_nf_x", role="user")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "s7-nf-priv", "kind": "private"})
    pid = r.json()["id"]
    for method, path, json in (
            ("get", f"/api/projects/{pid}/scenarios", None),
            ("post", f"/api/projects/{pid}/scenarios",
             make_draft("sc-s7-nf")),
            ("get", f"/api/projects/{pid}/suites", None),
            ("get", f"/api/projects/{pid}/exec-configs", None),
            ("get", f"/api/projects/{pid}/carry/defaults", None),
            ("get", f"/api/projects/{pid}/integration-tasks", None),
            ("get", f"/api/projects/{pid}/report-definitions", None),
            ("get", f"/api/projects/{pid}/settings", None),
    ):
        call = getattr(client, method)
        r = await call(path, headers=other, json=json) if json else \
            await call(path, headers=other)
        assert r.status_code == 404, (method, path, r.text)
        assert r.json()["detail"]["code"] == "not_found", (method, path)
