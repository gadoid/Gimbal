"""清理包 i(H4,实现评审升级为 S12):导入接管值落目标项目层。

修前:``decision=create`` 的接管集里,步骤体字面值被清除,值写进
``scope=("user", 导入人)`` 的个人层 —— 该层已随执行配置分层⑥(决策 8)
退役,运行时合并(``carry_injection.build_carry_context``)只读公共层 <
项目层:值在运行时丢失,预检承诺的「已接管 N 项」永不生效。

修后钉住:
* 接管值落**目标项目层**(缺省导入 = 导入人默认私有空间;项目路径导入
  = 路径项目),经项目层接口读得到;已退役的个人层与公共层都不写;
* 运行时装载(``run_prepare.prepare_exec``,与派发同一入口)按场景所在
  项目读得到,物化后注入回被清除的步骤体;换个项目读不到(不串层);
* 层口径不变:敏感路径(api_token)不落层、字面值留在步骤体(P7-②);
  可见面 = 项目成员(私有空间 = 属主),非成员 404;
* 合并写:导入只覆盖接管路径,项目层同键既有行(值行 / 墓碑)不被清掉。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.carry_binding import CarryServiceBinding
from app.models.composer_scenario import ComposerScenario
from app.models.permission import AuditLog
from app.models.project import ProjectMember
from app.services import carry_store, run_prepare
from app.services.carry_injection import build_carry_context
from app.services.run_materialize import materialize_run_copy
from app.services.scenario_store import definition_from_payload
from sqlalchemy import select

from .helpers import default_space_id, mk_normal_project, role_headers
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from .test_scenario_import_pipeline import _bundle, _mock_faces, _seed_env

_ALIAS = "fin-service-qa"
_CREATE_ALIAS = [{"serviceKey": _ALIAS, "decision": "create"}]
# 项目层接口回包形态(union 出参:值行恒带 removed=False)
_TAKEN = {"$.remark": {"value": "压测-李四", "removed": False}}


async def _user_id(client, headers: dict) -> int:
    r = await client.get("/api/auth/me", headers=headers)
    return r.json()["user"]["id"]


async def _import_create(client, headers: dict, sid: str, *,
                         pid: int | None = None,
                         mappings: list | None = None):
    """decision=create 导入;``pid`` 缺省 = 导入人默认私有空间,给了走
    项目路径。导入人须有 alias.write(用例里一律平台 admin)。"""
    url = (f"/api/projects/{pid}/scenarios/import" if pid is not None
           else "/api/scenarios/import")
    return await client.post(url, headers=headers, json={
        "bundle": _bundle(sid),
        "mappings": _CREATE_ALIAS if mappings is None else mappings})


async def _runtime_bodies(sid: str, step: int, *, owner_id: int,
                          project_id: int) -> tuple[dict, dict]:
    """运行时同款装载(``run_prepare.prepare_exec`` → carry 预解析,tier 序
    = 公共层 < ``project_id`` 项目层)后物化,返回 ``(落库请求体, 物化后
    请求体)`` —— 前者证明字面值已清,后者证明值经项目层注回。"""
    async with db_module.SessionLocal() as db:
        payload = (await db.execute(select(ComposerScenario.payload).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
    defn = definition_from_payload(payload)
    prep = await run_prepare.prepare_exec(
        db_module.SessionLocal, payload, owner_id=owner_id,
        scenario_owner_id=owner_id, project_id=project_id,
        with_auth=False, resolve_mode="none")
    assert prep.carry_ctx is not None, "carry 预解析被降级为 None(见告警日志)"
    out = materialize_run_copy({"steps": defn["steps"]},
                               carry_context=prep.carry_ctx)
    return (defn["steps"][step]["request"]["body"],
            out["steps"][step]["request"]["body"])


async def test_default_space_import_carry_lands_in_private_space_layer(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """缺省导入:接管值落导入人默认私有空间的项目层 —— 属主经项目层
    接口读得到、他人 404;个人层不再写;落地条数 = 预检承诺的接管数;
    运行时注入回被清除的步骤体。"""
    _mock_faces(plate_mock)
    await _seed_env()
    imp = await role_headers(client, "ci_priv", role="admin")
    other_admin = await role_headers(client, "ci_priv_x", role="admin")
    uid = await _user_id(client, imp)
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)

    # 预检承诺:新建接管 1 项(remark;api_token 敏感不进)
    r = await client.post("/api/scenarios/import/precheck", headers=imp,
                          json={"bundle": _bundle("sc-ci-priv")})
    assert r.status_code == 200, r.text
    qa = {s["serviceKey"]: s for s in r.json()["services"]}[_ALIAS]
    promised = qa["countsByDecision"]["create"]["fieldsToAlias"]
    assert promised == 1

    r = await _import_create(client, imp, "sc-ci-priv")
    assert r.status_code == 201, r.text

    # 项目层接口:属主读得到,层标签 = 私有空间的项目层
    url = f"/api/projects/{space}/carry/bindings/{_ALIAS}"
    r = await client.get(url, headers=imp)
    assert r.status_code == 200, r.text
    assert (r.json()["scope"], r.json()["scopeId"]) == ("project", space)
    assert r.json()["bindings"] == _TAKEN
    r = await client.get(url, headers=other_admin)
    assert r.status_code == 404, r.text

    # 落地条数 = 预检承诺;已退役的个人层与公共层都不写
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(select(CarryServiceBinding).where(
            CarryServiceBinding.config_key == _ALIAS))).scalars().all()
        public = await carry_store.get_bindings(db, _ALIAS)
    assert len(rows) == promised
    assert {(x.scope, x.scope_id) for x in rows} == {("project", space)}
    assert public == {}

    # 运行时:按场景所在容器装载 → remark 注入回被清除的步骤体;
    # api_token 敏感未接管,始终是步骤体里的字面值
    stored, injected = await _runtime_bodies(
        "sc-ci-priv", 1, owner_id=uid, project_id=space)
    assert stored == {"api_token": "sk-qa"}
    assert injected == {"api_token": "sk-qa", "remark": "压测-李四"}


async def test_project_route_import_carry_lands_in_path_project_layer(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """项目路径导入:接管值落**路径项目**的项目层 —— 成员经项目层接口
    读得到(层口径 = 项目成员),非成员 404(平台 admin 也不旁路);运行时
    在该项目注入到位,换个项目读不到(不串层);carry.write 审计带层标签。"""
    _mock_faces(plate_mock)
    await _seed_env()
    imp = await role_headers(client, "ci_prj_a", role="admin")
    mate = await role_headers(client, "ci_prj_u", role="user")
    outsider = await role_headers(client, "ci_prj_x", role="admin")
    pid = await mk_normal_project("ci-prj", {
        "ci_prj_a": ProjectMember.ROLE_ADMIN,
        "ci_prj_u": ProjectMember.ROLE_USER})
    other = await mk_normal_project(
        "ci-prj-other", {"ci_prj_a": ProjectMember.ROLE_ADMIN})
    uid = await _user_id(client, imp)

    r = await _import_create(client, imp, "sc-ci-proj", pid=pid)
    assert r.status_code == 201, r.text

    # 项目层接口:导入人与同项目的只读成员都读得到;非成员 404
    url = f"/api/projects/{pid}/carry/bindings/{_ALIAS}"
    for who in (imp, mate):
        r = await client.get(url, headers=who)
        assert r.status_code == 200, r.text
        assert r.json()["bindings"] == _TAKEN
    r = await client.get(url, headers=outsider)
    assert r.status_code == 404, r.text

    stored, injected = await _runtime_bodies(
        "sc-ci-proj", 1, owner_id=uid, project_id=pid)
    assert stored == {"api_token": "sk-qa"}
    assert injected == {"api_token": "sk-qa", "remark": "压测-李四"}

    # 不串层:同一定义换到别的项目装载读不到;审计记层标签
    async with db_module.SessionLocal() as db:
        payload = (await db.execute(select(ComposerScenario.payload).where(
            ComposerScenario.scenario_id == "sc-ci-proj"))).scalar_one()
        ctx = await build_carry_context(
            db, definition_from_payload(payload), project_id=other)
        audits = (await db.execute(select(AuditLog).where(
            AuditLog.action == "carry.write",
            AuditLog.resource_id == _ALIAS))).scalars().all()
    assert ctx.service_bindings[_ALIAS] == {}
    assert len(audits) == 1
    assert (audits[0].detail["scope"],
            audits[0].detail["scopeId"]) == ("project", pid)


async def test_import_carry_write_merges_into_project_layer(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """合并写:导入只覆盖接管路径,项目层同键既有行(值行 / 墓碑)不被清
    掉。键取目录服务名 fin-service:decision=create 不换名时 carry 键就是
    服务档键,项目层上早有项目自己配的值 —— put_bindings 是整表替换,
    直写会把它们一并删掉。接管路径以文件值为准(字面值已清,运行时只能
    从这一层注回)。"""
    _mock_faces(plate_mock)
    await _seed_env()
    imp = await role_headers(client, "ci_mg_a", role="admin")
    pid = await mk_normal_project(
        "ci-mg", {"ci_mg_a": ProjectMember.ROLE_ADMIN})
    uid = await _user_id(client, imp)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service",
            {"$.env": {"value": "项目既存"}, "$.gone": {"removed": True},
             "$.remark": {"value": "项目旧值"}},
            updated_by_id=None, updated_by_name="seed",
            scope=("project", pid))
        await db.commit()

    r = await _import_create(client, imp, "sc-ci-mg", pid=pid, mappings=[
        {"serviceKey": "fin-service", "decision": "create"}])
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as db:
        binds = await carry_store.get_bindings(
            db, "fin-service", scope=("project", pid))
    assert binds == {
        "$.env": {"value": "项目既存"},        # 未接管路径:原样保留
        "$.gone": {"removed": True},           # 墓碑:原样保留
        "$.remark": {"value": "压测-张三"},     # 接管路径:文件值为准
        "$.appCode": {"value": "TRACE-V2"}}    # 接管路径:新落
    # 运行时:接管路径注回文件值;$.env 不在该端点 carry 面,不注入
    stored, injected = await _runtime_bodies(
        "sc-ci-mg", 0, owner_id=uid, project_id=pid)
    assert stored == {"api_token": "sk-live", "keep_me": "always"}
    assert injected == {"api_token": "sk-live", "keep_me": "always",
                        "remark": "压测-张三", "appCode": "TRACE-V2"}
