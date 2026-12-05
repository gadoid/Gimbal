"""场景导入流水线(W3/W4,场景导入 v2.3 方案):precheck 析出 + 单事务落库。

覆盖:析出三分支(复用/映射/新建)、P5「有接管者才清除」不变量、
敏感路径不进 carry、config.users 清空、URL 清除条件、ID 重铸、
mapping_stale、authz W7 门(User 可导入 + create 需 alias.write)、
体积门、格式判别。P2-B.6 导入映射按 ref 语义重做后全量恢复:回报键
``authEntries``/``authRenames``,建条目 env 落默认环境。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.permission import AuditLog
from app.models.service_identity import ServiceIdentity
from app.models.user import User
from app.services import carry_store, scenario_import
from app.services.scenario_store import definition_from_payload
from sqlalchemy import select

from .helpers import register_and_login, register_and_login_as
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

_SCENARIO_ID = "sc-imp-1"


async def _seed_env() -> int:
    """条目 env 必填:导入建条目前要有默认环境(create 分支前置)。"""
    from app.models import Environment
    async with db_module.SessionLocal() as s:
        env = Environment(name="测试", is_default=True)
        s.add(env)
        await s.commit()
        return env.id


def _bundle(sid: str = _SCENARIO_ID, plate: dict | None = None) -> dict:
    """可执行形态测试文件:两服务(fin-service=目录内 / fin-service-qa=别名式)
    + carry 面字面值(remark/appCode 非敏感,api_token 敏感)+ ${auth.qa1} 引用
    + config.services 源 URL + config.users 导出人明文。"""
    return {
        "kind": "step",  # 顶层杂键:可执行产物可能带,不参与判别
        "scenarioId": sid,
        "meta": {
            "scenarioId": sid, "name": "Import", "module": "order",
            "priority": 1, "system": ["fin"],
            "plate": plate if plate is not None else {"fin": "1.0#1"},
        },
        "steps": [
            {"kind": "step", "endpoint": "fin.ep1",
             "call": {"service": "fin-service",
                      "headers": {"Authorization": "${auth.qa1.token}"}},
             "request": {"kind": "request", "body": {
                 "remark": "压测-张三", "appCode": "TRACE-V2",
                 "api_token": "sk-live", "keep_me": "always"}}},
            {"kind": "step", "endpoint": "fin.ep1",
             "call": {"service": "fin-service-qa", "headers": {}},
             "request": {"kind": "request", "body": {
                 "remark": "压测-李四", "api_token": "sk-qa"}}},
        ],
        "config": {
            "services": {"fin-service": "https://src",
                         "fin-service-qa": "https://src-qa"},
            "users": {"qa1": {"username": "src-user", "password": "src-pass"}},
        },
    }


def _mock_faces(pm: PlateMock) -> None:
    pm.behaviour = "echo"
    pm.services = [{"name": "fin-service"}]
    pm.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string"},
        {"path": "$.appCode", "state": "carry", "type": "string"},
        {"path": "$.api_token", "state": "carry", "type": "string"},
    ]}}}


async def _stored_definition(sid: str) -> dict:
    async with db_module.SessionLocal() as db:
        row = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        return definition_from_payload(row.payload or {})


# ── precheck ────────────────────────────────────────────────────────


async def test_precheck_analysis_branches(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service", {"$.remark": "压测-张三"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()

    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _bundle()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["blocking"] is False
    assert body["idConflict"] is False
    assert body["workingDeclarations"] == []
    assert body["authRefs"] == [{"tag": "qa1", "inMyPool": False}]

    by_key = {s["serviceKey"]: s for s in body["services"]}
    # fin-service(目录内,本机有部分值):remark 命中、appCode/api_token
    # 本机缺 → 路径级判"映射"(P7-⑤),缺值路径保留字面值
    fs = by_key["fin-service"]
    assert fs["suggestion"] == "map"
    assert fs["fieldsToAlias"] == 1          # 仅 remark 有本机接管者
    assert fs["fieldsKeptLiteral"] == 2      # appCode + api_token(敏感)
    assert fs["sensitivePaths"] == ["$.api_token"]
    # fin-service-qa(本机无):create;derive_base 落回 fin-service 可原样登记
    qa = by_key["fin-service-qa"]
    assert qa["suggestion"] == "create"
    assert qa["fieldsToAlias"] == 1          # remark(非敏感)
    assert qa["fieldsKeptLiteral"] == 1      # api_token(敏感,不进 carry)
    assert qa["createNameAvailable"] is True


async def test_precheck_reuse_when_all_matched(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service",
            {"$.remark": "压测-张三", "$.appCode": "TRACE-V2",
             "$.api_token": "sk-live"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _bundle()})
    by_key = {s["serviceKey"]: s for s in r.json()["services"]}
    assert by_key["fin-service"]["suggestion"] == "reuse"
    assert by_key["fin-service"]["fieldsToAlias"] == 3


async def test_precheck_blocking_missing_revision(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _bundle(plate={"fin": "1.0#9"})})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["blocking"] is True
    # 缺失给可选集(PlateMock 缺省 /lines/{line}/revisions 回 [#1,#2])
    assert body["availableRevisions"].get("1.0") == ["1.0#1", "1.0#2"]


async def test_precheck_bad_bundle_422(client, plate_mock: PlateMock):
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": {"scenarioId": "sc-x"}})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "invalid_file"


# ── land ────────────────────────────────────────────────────────────


async def test_land_create_branch(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    bob = await register_and_login_as(client, "admin0", "admin0pass123", role="super_admin")
    env_id = await _seed_env()
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}],
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["scenarioId"], body["idMode"]) == (_SCENARIO_ID, "keep")
    # S7.5(ref 口径):qa1 经 ${auth.qa1.token} 模板进注入清单;新建条目
    # fin-service-qa 本身即注入键(步骤引用服务 × 条目命中)
    assert body["authEntries"] == [
        {"entry": "qa1", "bound": False, "fromBuiltin": True,
         "system": None, "envId": None},
        {"entry": "fin-service-qa", "bound": False, "fromBuiltin": False,
         "system": None, "envId": env_id}]
    assert body["undeclaredUsers"] == [] and body["droppedUsers"] == []

    async with db_module.SessionLocal() as db:
        ident = (await db.execute(select(ServiceIdentity).where(
            ServiceIdentity.alias_name == "fin-service-qa"))).scalar_one()
        assert (ident.ref_mode, ident.base_service, ident.env_id) == (
            "default", "fin-service", env_id)
        # S6:别名团队共享(个人别名退役);carry 只写非敏感路径的文件值
        # (api_token 不落库,P7-②);H4(实现评审 S12):导入写的 carry 行
        # 落目标项目层(缺省导入 = 导入人默认私有空间),运行时读得到
        from app.models.user import User

        from .helpers import default_space_id
        importer = (await db.execute(select(User.id).where(
            User.username == "admin0"))).scalar_one()
        binds = await carry_store.get_bindings(
            db, "fin-service-qa",
            scope=("project", await default_space_id(db, importer)))
        assert binds == {"$.remark": {"value": "压测-李四"}}
        audits = (await db.execute(select(AuditLog).where(
            AuditLog.resource_id == "fin-service-qa"))).scalars().all()
        assert {a.action for a in audits} >= {"alias.write", "carry.write"}

    defn = await _stored_definition(_SCENARIO_ID)
    step2 = defn["steps"][1]
    # P5:remark 有接管者(新别名)→ 清除;api_token 敏感未接管 → 字面值保留
    assert step2["request"]["body"] == {"api_token": "sk-qa"}
    # step1 未映射 → 原样(含字面值)
    assert defn["steps"][0]["request"]["body"]["remark"] == "压测-张三"
    # P2:config.users 清空;本机部署表无地址 → 源 URL 保留(不变量)
    assert "users" not in (defn.get("config") or {})
    assert defn["config"]["services"]["fin-service"] == "https://src"
    assert defn["config"]["services"]["fin-service-qa"] == "https://src-qa"


async def test_land_map_branch_never_deletes_uncovered(
        client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service", {"$.remark": "压测-张三"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service", "decision": "map"}],
    })
    assert r.status_code == 201, r.text
    defn = await _stored_definition(_SCENARIO_ID)
    body = defn["steps"][0]["request"]["body"]
    # remark 本机有值 → 清除(本机为准);appCode/api_token 本机缺 → 保留
    assert "remark" not in body
    assert body["appCode"] == "TRACE-V2" and body["api_token"] == "sk-live"
    # 不向已有别名补值:fin-service 绑定仍只有 remark
    async with db_module.SessionLocal() as db:
        binds = await carry_store.get_bindings(db, "fin-service")
        assert binds == {"$.remark": {"value": "压测-张三"}}


async def test_land_url_cleared_only_with_base_url(
        client, plate_mock: PlateMock):
    """S6:本机部署表登记了该服务(其基础服务)的地址才清源 URL。"""
    from .helpers import seed_deployment
    _mock_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        env_id = await seed_deployment(db, "fin-service", "https://local")
        db.add(ServiceIdentity(alias_name="fin-service",
                               base_service="fin-service", env_id=env_id,
                               ref_mode="default"))
        await db.commit()
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(), "mappings": []})
    assert r.status_code == 201, r.text
    defn = await _stored_definition(_SCENARIO_ID)
    services = defn["config"]["services"]
    # 部署表有地址 → 清;fin-service-qa 无部署地址 → 保留源 URL
    assert "fin-service" not in services
    assert services["fin-service-qa"] == "https://src-qa"


async def test_land_id_conflict_and_new_mode(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    # 第一次导入落库
    r1 = await client.post("/api/scenarios/import", headers=bob,
                           json={"bundle": _bundle(), "mappings": []})
    assert r1.status_code == 201, r1.text
    # 同 ID 再导(keep)→ 409 现状语义
    r2 = await client.post("/api/scenarios/import", headers=bob,
                           json={"bundle": _bundle(), "mappings": []})
    assert r2.status_code == 409
    assert r2.json()["detail"]["code"] == "scenario_id_exists"
    # new 模式:newId 回传(P4/R7)→ 201 且最终 ID = 回传值
    r3 = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(), "mappings": [],
        "idMode": "new", "newId": "sc-import-abc123"})
    assert r3.status_code == 201, r3.text
    assert r3.json()["scenarioId"] == "sc-import-abc123"
    defn = await _stored_definition("sc-import-abc123")
    assert defn["scenarioId"] == "sc-import-abc123"
    # newId 格式非法 → 422
    r4 = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(), "mappings": [], "idMode": "new",
        "newId": "Bad_ID"})
    assert r4.status_code == 422


async def test_land_mapping_stale(client, plate_mock: PlateMock):
    _mock_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    # "映射到已有"但本机不存在该服务 → 落库重算拒绝(mapping_stale)
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service-qa", "decision": "map"}]})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "mapping_stale"
    # 整体回滚:场景/别名/carry 均无残留
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == _SCENARIO_ID))
        ).scalar_one_or_none() is None


# ── authz W7:导入门开放 + alias.write 能力闸(方案 §七/§2.1)───────
# 原「user 角色 403」门删除(review B17:现状导入 member+ 专属);新口径
# = User 可导入,但 decision=create(注册表建名)需 alias.write 能力。

@pytest.mark.parametrize("decision", ["map", "reuse"])
async def test_import_open_to_user_map_reuse(
        client, plate_mock: PlateMock, decision):
    """User(原 403 面)precheck 200 + map/reuse 到已有服务全流程 201。"""
    _mock_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        # 三路径本机等值种子:reuse 全命中;map 只要有接管者即可
        await carry_store.put_bindings(
            db, "fin-service",
            {"$.remark": "压测-张三", "$.appCode": "TRACE-V2",
             "$.api_token": "sk-live"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    await register_and_login(client, "admin0", "admin0pass123")  # 占首注位
    plain = await register_and_login(client, "plainuser", "pw123456")  # role=user

    r = await client.post("/api/scenarios/import/precheck", headers=plain,
                          json={"bundle": _bundle()})
    assert r.status_code == 200, r.text          # 门已放开(不再是 403)
    assert r.json()["blocking"] is False

    r = await client.post("/api/scenarios/import", headers=plain, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service", "decision": decision}]})
    assert r.status_code == 201, r.text
    assert r.json()["scenarioId"] == _SCENARIO_ID
    defn = await _stored_definition(_SCENARIO_ID)
    # 未接管路径两种决策都保留字面值(keep_me 无声明,永不被清)
    assert defn["steps"][0]["request"]["body"]["keep_me"] == "always"


async def test_import_user_create_requires_alias_write(
        client, plate_mock: PlateMock):
    """decision=create 建名仍需 alias.write(§2.1 Admin 职责):User 403
    capability_forbidden(9.7 契约,含 capability 字段),整体不落库。"""
    _mock_faces(plate_mock)
    await register_and_login(client, "admin0", "admin0pass123")
    plain = await register_and_login(client, "plainuser", "pw123456")
    r = await client.post("/api/scenarios/import", headers=plain, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}]})
    assert r.status_code == 403, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "capability_forbidden"
    assert detail["capability"] == "alias.write"
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ServiceIdentity).where(
            ServiceIdentity.alias_name == "fin-service-qa"))
        ).scalar_one_or_none() is None
        assert (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == _SCENARIO_ID))
        ).scalar_one_or_none() is None


async def test_import_admin_create_still_works(client, plate_mock: PlateMock):
    """Admin(原 member 级)有 alias.write:create 照旧建名(test_land_
    create_branch 钉的是首注 super_admin,这里钉显式 admin 角色)。"""
    _mock_faces(plate_mock)
    from .helpers import role_headers

    await _seed_env()
    h = await role_headers(client, "imp_admin7", role="admin")
    r = await client.post("/api/scenarios/import", headers=h, json={
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}]})
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ServiceIdentity).where(
            ServiceIdentity.alias_name == "fin-service-qa"))
        ).scalar_one() is not None


# ── 一致性判定 + 按步骤清除(合入评估 §1 修复,Codfish 规则)──────
#
# 矩阵:同一服务多个步骤、各步骤取值不一致 / 模板混用 / 同名 form 字段 /
# 无锚点步骤 —— 三种决策(create/reuse/map)下都不得改写或删除任何步
# 骤的字面值;只有各步取值一致的路径才交给别名接管,且只从各步**自己
# carry 面**上清除。


def _multi_bundle(sid: str = "sc-imp-multi", svc: str = "fin-service-qa",
                  s1_remark="B") -> dict:
    """四步骤文件:s0/s1 同端点(ep1,remark 属 carry 面)取值不一致;
    s2 另一端点(ep2,remark 是 **form** 字段);s3 无锚点原始调用。"""
    return {
        "scenarioId": sid,
        "meta": {
            "scenarioId": sid, "name": "Multi", "module": "order",
            "priority": 1, "system": ["fin"], "plate": {"fin": "1.0#1"},
        },
        "steps": [
            {"kind": "step", "endpoint": "fin.ep1",
             "call": {"service": svc, "headers": {}},
             "request": {"kind": "request", "body": {
                 "remark": "A", "other": "keep"}}},
            {"kind": "step", "endpoint": "fin.ep1",
             "call": {"service": svc, "headers": {}},
             "request": {"kind": "request", "body": {"remark": s1_remark}}},
            {"kind": "step", "endpoint": "fin.ep2",
             "call": {"service": svc, "headers": {}},
             "request": {"kind": "request", "body": {
                 "remark": "ep2-business"}}},
            {"kind": "step",
             "call": {"service": svc, "method": "POST", "path": "/raw"},
             "request": {"kind": "request", "body": {
                 "remark": "raw-step"}}},
        ],
        "config": {"services": {svc: "https://src"}},
    }


def _multi_faces(pm: PlateMock) -> None:
    pm.behaviour = "echo"
    pm.services = [{"name": "fin-service"}]
    pm.fulls = {
        "fin.ep1": {"request": {"declarations": [
            {"path": "$.remark", "state": "carry", "type": "string"}]}},
        "fin.ep2": {"request": {"declarations": [
            {"path": "$.remark", "state": "form", "type": "string"}]}},
    }


async def _remarks(sid: str) -> list:
    """落库后各步骤 body 的 remark 观测(None = 键不存在)。"""
    defn = await _stored_definition(sid)
    out = []
    for st in defn.get("steps") or []:
        body = (st.get("request") or {}).get("body") or {}
        out.append(body.get("remark", "<保留:键不存在>"))
    return out


async def test_inconsistent_values_never_taken_over__create(
        client, plate_mock: PlateMock):
    """取值不一致(A/B):create 也不接管 —— 四步骤 remark 全部原样,
    新别名零 carry 条目;预检把该路径列进 inconsistentPaths。"""
    _multi_faces(plate_mock)
    bob = await register_and_login_as(client, "admin0", "admin0pass123", role="super_admin")
    await _seed_env()
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _multi_bundle()})
    by_key = {s["serviceKey"]: s for s in r.json()["services"]}
    qa = by_key["fin-service-qa"]
    assert qa["suggestion"] == "create"
    assert qa["fieldsToAlias"] == 0
    assert qa["inconsistentPaths"] == ["$.remark"]

    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _multi_bundle(),
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}]})
    assert r.status_code == 201, r.text
    assert await _remarks("sc-imp-multi") == ["A", "B", "ep2-business",
                                              "raw-step"]
    async with db_module.SessionLocal() as db:
        # H4(实现评审 S12):导入写的 carry 行落目标项目层(导入人默认
        # 私有空间);一致值不存在 → 该层为空
        from .helpers import default_space_id
        uid = (await db.execute(select(User.id).where(
            User.username == "admin0"))).scalar()
        binds = await carry_store.get_bindings(
            db, "fin-service-qa",
            scope=("project", await default_space_id(db, uid)))
        assert binds == {}


async def test_inconsistent_values_never_taken_over__map_and_reuse(
        client, plate_mock: PlateMock):
    """map/reuse 同守:本机有值的别名不统一覆盖取值不一致的各步骤
    (旧缺陷:map 会把各步统一改写成 carry 值)。"""
    _multi_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service",
            {"$.remark": "A"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    bob = await register_and_login(client, "admin0", "admin0pass123")
    for decision in ("map", "reuse"):
        sid = f"sc-imp-m-{decision}"
        bundle = _multi_bundle(sid, svc="fin-service")
        r = await client.post("/api/scenarios/import", headers=bob, json={
            "bundle": bundle,
            "mappings": [{"serviceKey": "fin-service",
                          "decision": decision}]})
        assert r.status_code == 201, (decision, r.text)
        assert await _remarks(sid) == ["A", "B", "ep2-business",
                                       "raw-step"], decision


async def test_template_literal_mix_kept(client, plate_mock: PlateMock):
    """模板与字面值混用:不进接管集,模板与字面值都原样保留。"""
    _multi_faces(plate_mock)
    bob = await register_and_login_as(client, "admin0", "admin0pass123", role="super_admin")
    await _seed_env()
    bundle = _multi_bundle(s1_remark="${vars.t}")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": bundle})
    qa = {s["serviceKey"]: s for s in r.json()["services"]}["fin-service-qa"]
    assert qa["inconsistentPaths"] == ["$.remark"]
    assert qa["fieldsToAlias"] == 0

    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": bundle,
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}]})
    assert r.status_code == 201, r.text
    assert await _remarks("sc-imp-multi") == ["A", "${vars.t}",
                                              "ep2-business", "raw-step"]


async def test_consistent_values_cleared_only_from_own_carry_face(
        client, plate_mock: PlateMock):
    """正控:各步取值一致(A/A)才接管,且只清 carry 面上该清的步骤
    —— ep2 的 form remark 与无锚点步骤的 remark 不在面内,永不清。"""
    _multi_faces(plate_mock)
    bob = await register_and_login_as(client, "admin0", "admin0pass123", role="super_admin")
    await _seed_env()
    bundle = _multi_bundle(s1_remark="A")
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": bundle,
        "mappings": [{"serviceKey": "fin-service-qa",
                      "decision": "create"}]})
    assert r.status_code == 201, r.text
    assert await _remarks("sc-imp-multi") == [
        "<保留:键不存在>", "<保留:键不存在>", "ep2-business", "raw-step"]
    # 非 face 字段不受牵连;carry 写的是一致值
    defn = await _stored_definition("sc-imp-multi")
    assert defn["steps"][0]["request"]["body"] == {"other": "keep"}
    async with db_module.SessionLocal() as db:
        # H4(实现评审 S12):导入写的 carry 行落目标项目层(导入人默认
        # 私有空间)
        from .helpers import default_space_id
        uid = (await db.execute(select(User.id).where(
            User.username == "admin0"))).scalar()
        binds = await carry_store.get_bindings(
            db, "fin-service-qa",
            scope=("project", await default_space_id(db, uid)))
        assert binds == {"$.remark": {"value": "A"}}


async def test_consistent_values_reuse_and_map(client, plate_mock: PlateMock):
    """一致值 × reuse/map:接管集按决策过滤,清除同样只落在锚点步骤。"""
    _multi_faces(plate_mock)
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin-service", {"$.remark": "A"},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    bob = await register_and_login(client, "admin0", "admin0pass123")
    for decision in ("map", "reuse"):
        sid = f"sc-imp-c-{decision}"
        r = await client.post("/api/scenarios/import", headers=bob, json={
            "bundle": _multi_bundle(sid, svc="fin-service", s1_remark="A"),
            "mappings": [{"serviceKey": "fin-service",
                          "decision": decision}]})
        assert r.status_code == 201, (decision, r.text)
        assert await _remarks(sid) == [
            "<保留:键不存在>", "<保留:键不存在>",
            "ep2-business", "raw-step"], decision


async def test_precheck_inconsistent_listed_for_ui(client, plate_mock: PlateMock):
    """预检/落库共用同一计算:确认界面看到的 inconsistentPaths 就是
    落库保留的(取值摘要一并给出)。"""
    _multi_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _multi_bundle()})
    qa = {s["serviceKey"]: s for s in r.json()["services"]}["fin-service-qa"]
    assert qa["inconsistentPaths"] == ["$.remark"]
    assert qa["fieldsKeptLiteral"] == 1   # remark(不一致)
    assert qa["sensitivePaths"] == []


async def test_precheck_counts_by_decision(client, plate_mock: PlateMock):
    """复盘 2026-10-15:切换决策后接管面不同 —— countsByDecision 给出
    create/map/reuse 三套计数(本机无值时 map 接管 0、create 写 1),
    确认界面按当前选择显示。"""
    _mock_faces(plate_mock)   # fin-service 在目录但本机无任何绑定值
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _bundle()})
    fs = {s["serviceKey"]: s for s in r.json()["services"]}["fin-service"]
    assert fs["suggestion"] == "map"
    assert fs["countsByDecision"]["map"] == {
        "fieldsToAlias": 0,        # 本机缺值:映射不接管
        "fieldsKeptLiteral": 3}
    assert fs["countsByDecision"]["create"] == {
        "fieldsToAlias": 2,        # 新建接管非敏感一致路径(remark+appCode)
        "fieldsKeptLiteral": 1}    # api_token 敏感
    assert fs["countsByDecision"]["reuse"] == fs["countsByDecision"]["map"]
    # 顶层计数 = 建议决策(map)的那套
    assert fs["fieldsToAlias"] == 0 and fs["fieldsKeptLiteral"] == 3


async def test_bodyless_step_counts_as_unfilled(client, plate_mock: PlateMock):
    """无请求体的步骤按「未填」观测:其他步骤的同路径一致字面值不再
    被接管(carry 可能给它注入源文件没有的字段)。"""
    _multi_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    bundle = _multi_bundle()
    # 第 4 步(无锚点)换成有锚点但无请求体的步骤,与步骤 0 同端点
    bundle["steps"][3] = {
        "kind": "step", "endpoint": "fin.ep1",
        "call": {"service": "fin-service-qa", "headers": {}},
    }
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": bundle})
    qa = {s["serviceKey"]: s for s in r.json()["services"]}["fin-service-qa"]
    # remark:步骤 0 = A(字面),步骤 1 = B(不一致),步骤 3 = 无 body
    # (未填)—— 混用判不一致,三种决策都不接管
    assert qa["inconsistentPaths"] == ["$.remark"]
    assert qa["countsByDecision"]["create"]["fieldsToAlias"] == 0


# ── 体积门(服务函数直测,N3:解析前拒绝)─────────────────────────


class _FakeRequest:
    """体积门桩:headers + chunk 列表(stream() 逐块产出,记录已消费
    块数以断言「超限即中止」);body() 兼容旧的整读路径。"""

    def __init__(self, headers: dict, body: bytes, chunk_size: int = 1024):
        self.headers, self._body = headers, body
        self.chunks = [body[i:i + chunk_size]
                       for i in range(0, len(body), chunk_size)] or [b""]
        self.consumed = 0

    async def stream(self):
        for c in self.chunks:
            self.consumed += 1
            yield c

    async def body(self) -> bytes:
        return self._body


async def test_read_bundle_size_gate():
    req = _FakeRequest({"content-length": str(6 * 1024 * 1024)}, b"x")
    try:
        await scenario_import.read_bundle(req)
        raise AssertionError("expected payload_too_large")
    except scenario_import.ImportRejected as e:
        assert (e.code, e.http) == ("payload_too_large", 413)
    # 无 content-length 头时按流式累计复核(超限即弃读中止)
    req2 = _FakeRequest({}, b"x" * (7 * 1024 * 1024), chunk_size=1024 * 1024)
    try:
        await scenario_import.read_bundle(req2)
        raise AssertionError("expected payload_too_large")
    except scenario_import.ImportRejected as e:
        assert e.code == "payload_too_large"
    assert req2.consumed < len(req2.chunks)   # 第 6 块越限后不再读(共 7 块)


async def test_read_bundle_small_stream_ok():
    req = _FakeRequest({}, b'{"bundle": 1}')
    assert await scenario_import.read_bundle(req) == {"bundle": 1}
    assert req.consumed == len(req.chunks)


# ── 落库竞态与复验(合入评估 §3)────────────────────────────────────


async def test_land_alias_name_race_409(client, plate_mock: PlateMock):
    """§3-1:别名主键冲突(同请求内两服务同名双建 / 预检后被人抢注)
    → 409 alias_name_taken(前端自愈链已挂该 code),事务回滚零残留。"""
    _mock_faces(plate_mock)
    bob = await register_and_login_as(client, "admin0", "admin0pass123", role="super_admin")
    await _seed_env()
    # land 对 alias_names 快照的占用检查挡不住「同一请求内」的两条同名
    # create 映射:首插未提交即撞主键,IntegrityError 须映射 409 而非 500
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(),
        "mappings": [
            {"serviceKey": "fin-service-qa", "decision": "create",
             "createName": "fin-service-qa"},
            {"serviceKey": "fin-service", "decision": "create",
             "createName": "fin-service-qa"},
        ]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "alias_name_taken"
    # 整体回滚:场景无残留、首插的别名也随回滚消失
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == _SCENARIO_ID))
        ).scalar_one_or_none() is None
        assert (await db.execute(select(ServiceIdentity).where(
            ServiceIdentity.alias_name == "fin-service-qa"))
        ).scalar_one_or_none() is None


async def test_land_rechecks_rewritten_definition(client, plate_mock: PlateMock,
                                                  monkeypatch):
    """§3-3:改写后的 definition 落库前再 convert 复验 —— 第二次 convert
    被拒 → 422 convert_rejected,零落库。"""
    _mock_faces(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    calls = {"n": 0}
    real_convert = scenario_import.plate_client.convert

    async def _convert(definition, *a, **kw):
        calls["n"] += 1
        if calls["n"] == 2:   # 复验那次:改写后的形态
            raise scenario_import.plate_client.PlateRejectedError(
                code="invalid_action", message="rewritten shape rejected")
        return await real_convert(definition, *a, **kw)

    monkeypatch.setattr(scenario_import.plate_client, "convert", _convert)
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _bundle(), "mappings": []})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "convert_rejected"
    assert "接管改写后校验失败" in r.json()["detail"]["message"]
    assert calls["n"] == 2   # 原文件一次 + 改写后复验一次
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == _SCENARIO_ID))
        ).scalar_one_or_none() is None


# ── 重锚定(2026-10-15 #323)────────────────────────────────────────


def _exec_bundle(sid: str = "sc-import-exec") -> dict:
    """无锚点可执行形态(导出产物原样):call 带 binding 派生字段。"""
    return {
        "scenarioId": sid,
        "meta": {"scenarioId": sid, "name": "Exec", "module": "order",
                 "priority": 1, "system": ["fin"],
                 "plate": {"fin": "1.0#1"}},
        "steps": [{
            "kind": "step",
            "call": {"kind": "call", "protocol": "http",
                     "service": "fin-service", "method": "POST",
                     "path": "/api/order/orderEntrust/orderPage",
                     "timeout": 30, "auth": "none",
                     "headers": {"Authorization": "${auth.qa1.token}"}},
            "request": {"kind": "request", "body": {"page_no": 1}},
            "strategy": [],
        }],
        "config": {"services": {"fin-service": "https://src"}},
    }


def _mock_reanchor_plate(pm: PlateMock) -> None:
    """反查桩:working 清单 + /full(钉定修订复核 + carry 面)。"""
    pm.behaviour = "echo"
    pm.services = [{"name": "fin-service"}]
    pm.system_endpoints["fin"] = [{
        "id": "fin.order_entrust.order_page", "system": "fin",
        "service": "fin-service", "method": "POST",
        "path": "/api/order/orderEntrust/orderPage"}]
    pm.fulls["fin.order_entrust.order_page"] = {
        "binding": {"protocol": "http", "method": "POST",
                    "path": "/api/order/orderEntrust/orderPage",
                    "timeout": 30},
        "request": {"declarations": [
            {"path": "$.page_no", "state": "form", "type": "integer"},
        ]},
    }


async def test_precheck_reports_reanchoring(client, plate_mock: PlateMock):
    _mock_reanchor_plate(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _exec_bundle()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["blocking"] is False
    assert body["anchoring"]["unresolved"] == []
    assert body["anchoring"]["anchored"] == [{
        "index": 0, "service": "fin-service", "method": "POST",
        "path": "/api/order/orderEntrust/orderPage",
        "endpoint": "fin.order_entrust.order_page", "reason": None}]


async def test_precheck_revision_drift_reports_unresolved(
        client, plate_mock: PlateMock):
    """#323 口径缺口回归(2026-10-15 实测):钉定修订 path 漂移的步骤
    实际未锚(落库执行仍走 carry 降级门控),预检必须把它归入
    unresolved —— 旧实现按 endpoint 字段判定,漂移条目携带命中候选
    被误报成 anchored、unresolved 反而为空。"""
    _mock_reanchor_plate(plate_mock)
    plate_mock.fulls["fin.order_entrust.order_page"] = {
        "binding": {"protocol": "http", "method": "POST",
                    "path": "/api/renamed",       # 修订里已漂移
                    "timeout": 30},
        "request": {"declarations": []},
    }
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import/precheck", headers=bob,
                          json={"bundle": _exec_bundle()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["anchoring"]["anchored"] == []
    assert len(body["anchoring"]["unresolved"]) == 1
    entry = body["anchoring"]["unresolved"][0]
    assert entry["reason"] == "not_in_revision"
    assert entry["endpoint"] == "fin.order_entrust.order_page"  # 排查可见


async def test_land_stores_reanchored_storage_form(client,
                                                   plate_mock: PlateMock):
    """#323 回归:无锚点可执行文件落库 = 锚定存储形态 —— endpoint 回填,
    binding 派生字段(protocol/method/path/timeout)由存储闸剥离。
    不锚则 dispatch carry 降级门控会灌服务绑定全表(orderPage ES 400)。"""
    _mock_reanchor_plate(plate_mock)
    bob = await register_and_login(client, "admin0", "admin0pass123")
    r = await client.post("/api/scenarios/import", headers=bob, json={
        "bundle": _exec_bundle(), "mappings": []})
    assert r.status_code == 201, r.text
    defn = await _stored_definition("sc-import-exec")
    step = defn["steps"][0]
    assert step["endpoint"] == "fin.order_entrust.order_page"
    call = step["call"]
    for k in ("protocol", "method", "path", "timeout"):
        assert k not in call, f"binding 派生字段 {k} 应被存储闸剥离"
    assert call["service"] == "fin-service"
    assert call["headers"] == {"Authorization": "${auth.qa1.token}"}
    assert step["request"]["body"] == {"page_no": 1}
