"""S14 按调用入口的换用回归(剥离兼容层批 1 重写口径;原基线对照见 §3.205)。

**口径已翻(2026-12-31 用户拍板「旧入口统一按新规则」)**:项目默认行的换用
对所有执行入口生效(令牌标准 / RAW / 场景集 / 编排 / 图 / Adhoc / 集成)。
原「同一默认行,旧入口跑 A、新入口跑 B」的分叉(执行面 ``explicit`` 语义
只在 default_as_bound / v2 标记时抬)已退役 —— 同一配置只有一个身份答案,
「由谁定」仍按来源报(``project_default`` / ``project`` / ``scheme``)。

每条用例记枚举值事实(``record_property("s14", <json>)``)供差异报告与巡检;
基线对照使命已完结(基线 41269b61 vs 旧树的报告已产出),现役身份 = 统一
换用行为的常规回归。

布景(``_scene``):普通项目 + 项目默认行「默认换用」(``A → B`` 的换用、圈定 A / B、
Carry 覆盖 east),场景一步直引 A;默认方案带服务绑定 ``{SVC: A}``,可固定到那一行。
``A`` = 不换用时的身份(环境 A、地址 ``http://s14-a.test``),``B`` = 换用后。

入口 ↔ 用例:

* 令牌标准 / RAW / 旧客户端(不选、跟随、显式、固定)/ 场景集聚合 / 编排 / 图:
  ``test_legacy_entry``
* 新版跟随 = 显式:发起 ``test_v2_follow_vs_explicit``;预检 / 生效预览 / 取数
  ``test_v2_faces``;同场景多方案 ``test_v2_batch_follow_vs_explicit``
* Adhoc ``test_adhoc_entry``;复制 + 发布 ``test_copy_and_publish``;复制导入
  ``test_asset_import``;归档 / 处置 ``test_archive_and_disposal``
* 集成确认 ``test_subscription_project_default``;普通重跑 ``test_ordinary_replay``;
  集成重跑 ``test_integration_rerun``

跑法(两侧同一份文件;``junit_family`` 用 xunit1,``record_property`` 才不告警)::

    DATABASE_URL=TEST_DATABASE_URL=postgresql+asyncpg://…/<一次性库> \\
    python -m pytest tests/test_s14_compatibility.py -n0 -o junit_family=xunit1 \\
        --junitxml=<out>/s14-base.xml        # 基线树同理,另一个一次性库
    python scripts/s14_entry_diff_report.py --baseline <out>/s14-base.xml \\
        --current <out>/s14-cur.xml
"""
from __future__ import annotations

import json

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import AuthAccount, Deployment, ServiceIdentity
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.exec_config import ExecConfig
from app.services import exec_config as exec_config_svc
from app.services import execution_context as _ec
from app.services import scenario_store
from app.services.execution_store import context_snapshot_of

from tests import test_adhoc_run as _adhoc
from tests.helpers import make_draft, mk_normal_project, register_and_login, role_headers
from tests.integration_3b import drive_integration_job
from tests.test_access_tokens import _gtk, _user_id
from tests.test_adhoc_exec_config_timing import (
    UAT,
    UAT_USER,
    _seed_uat_target,
    _swap_config,
    _swap_ready,
)
from tests.test_adhoc_project_token import PROJ_USER, _bearer, _project_account
from tests.test_execution_context_snapshot import _frozen
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _step,
)
from tests.test_precheck_dispatch_consistency import (
    _project_account as _scene_project_account,
)
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_exec_config_pin import _body
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final
from tests.test_token_scope_subscription_swap import (
    _A,
    _B,
    _capture_loaded,
    _inst,
    _manual_run,
    _subscribe,
    _token_swap_scene,
)

ADHOC_SVC = _adhoc.SVC             # settle-service-sit(临时调用的被调条目)
SID = "sc-s14-order"
COPY_SID = "sc-s14-order-copy"
PUBLIC_SID = scenario_store.public_copy_id(SID)
A, B = "s14-a", "s14-b"
BIND = {SVC: {"alias": A}}
CARRY = {"region": {"value": "east"}}
CARRY_OVER = {SVC: {"region": "east"}}

#: 基线树没有新版交互契约(S05 之后才有):v2 的用例只在当前树上跑
HAS_V2 = hasattr(_ec, "CONTRACT_V2")
requires_v2 = pytest.mark.skipif(
    not HAS_V2, reason="这棵树没有新版交互契约 execConfigContract(S05 之前)")


def _payload(aliases: list[str], *, swap: bool = True) -> dict:
    """默认行的内容:圈定 ``aliases``、``A → B`` 的换用、系统级 Carry 覆盖 east。"""
    return {"systems": [{"service": SVC, "aliases": aliases,
                         "bindings": {A: B} if swap else {},
                         "carryOverrides": CARRY}]}


async def _scene(client, *, pinned=False, direct=False, token=False):
    h = await register_and_login(client, "s14runner", "pw123456")
    uid = await _user_id("s14runner")
    pid = await mk_normal_project("s14-team", {"s14runner": "admin"})
    envs = {}
    for alias in (A, B):
        env = envs[alias] = await _env(alias)
        await _identity(alias, env, alias)
        await _account(uid, env, alias)
        await _scene_project_account(pid, env, alias)
        await _instance(env)
        async with db_module.SessionLocal() as db:
            db.add(Deployment(base_service=SVC, env_id=env,
                              base_url=f"http://{alias}.test"))
            await db.commit()
    if token:
        # 令牌圈定要 SVC 条目:挂在 B 的环境(批 1 起默认行换用对令牌面
        # 也生效,A→B 之后 SVC 与 B 须同标签,否则 env_mixed)
        await _identity(SVC, envs[B], A)
    async with db_module.SessionLocal() as db:
        row = ExecConfig(project_id=pid, name="默认换用", is_default=True, payload=_payload(
            [SVC, A, B] if token else [A, B]))
        db.add(row)
        await db.commit()
        cid = row.id
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(SID, steps=[_step(A)]))
    assert r.status_code in (200, 201), r.text
    scheme = await _default_scheme_id(SID)
    r = await client.put(f"/api/scenarios/{SID}/run-schemes/{scheme}", headers=h,
                         json=_body("默认方案", isDefault=True,
                                    serviceBindings={} if direct else BIND,
                                    execConfigId=cid if pinned else None))
    assert r.status_code == 200, r.text
    return h, pid, cid, scheme, envs


async def _token(client, h, pid, project):
    async with db_module.SessionLocal() as db:
        ids = list((await db.scalars(sa.select(AuthAccount.id).where(
            AuthAccount.username.in_([A, B]),
            AuthAccount.project_id == pid if project else AuthAccount.owner_id.is_not(None)
        ))).all())
    assert len(ids) == 2
    body = {"name": "s14", "scope": {"aliases": [SVC, A, B], "authIds": ids}}
    path = f"/api/projects/{pid}/tokens" if project else "/api/access-tokens"
    if not project:
        body.update(kind="personal", ttlDays=30)
    r = await client.post(path, headers=h, json=body)
    assert r.status_code == 201, r.text
    return _gtk(r.json()["token"])


def _letter(name) -> str | None:
    """别名 → 报告里的字母:``s14-a`` / ``s14-b`` → A / B;基础服务 SVC 原样大写。"""
    return "SVC" if name == SVC else name[-1].upper() if name else None


def _env_letter(envs: dict, env_id) -> str | None:
    return _letter({v: k for k, v in envs.items()}.get(env_id))


def _addr_letter(url) -> str | None:
    return _letter((url or "").removeprefix("http://").removesuffix(".test"))


async def _run(client, h, body: dict) -> int:
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["executionId"]


async def _identity_env(alias: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(ServiceIdentity.env_id).where(
            ServiceIdentity.alias_name == alias))).scalar_one()


async def _facts(ex, ctx, envs) -> dict:
    """执行上下文快照 → 枚举值事实(不严格断言形状;给处置后没有配置行等形态用)。"""
    carry = (ctx.get("carryRules") or {}).get("overrides")
    return {
        "identity": _letter((ctx.get("slotMap") or {}).get(A, A)),
        "environment": _env_letter(envs, (ctx.get("env") or {}).get("environmentId")),
        "address": _addr_letter(((ctx.get("addresses") or {}).get(SVC) or {}).get("url")),
        "pool": "project" if ctx.get("credProjectId") else "personal",
        "carry": "east" if carry == CARRY_OVER else "none" if not carry else "other",
        "circled": ",".join(sorted(_letter(x) for x in (ctx.get("circled") or ()))) or "none",
        "runs": ex.total_runs,
        "source": (ctx.get("execConfig") or {}).get("source"),
    }


async def _check(ex_id, cases, envs, target, pool, *, raw=False, graph=False, token=False):
    """严格核对(钉本次预期的形状)并返回事实。"""
    ex = await _wait_final(ex_id)
    assert ex.status == "done" and ex.total_runs == 1, ex.status
    async with db_module.SessionLocal() as db:
        ctx = await context_snapshot_of(db, ex_id)
        if graph:
            ctx, = ctx["units"]
        assert ctx["credProjectId"] == pool
        assert ctx["env"]["environmentId"] == envs[target]
        assert ctx["slotMap"].get(A, A) == target
        account = await db.get(AuthAccount, ctx["accounts"][target]["account_id"])
        assert account.username == target and account.project_id == pool
        assert (account.owner_id is None) == (pool is not None)
    assert len(cases) == 1
    case = cases[0]["units"][0]["scenario"] if graph else cases[0]
    assert case["config"]["users"][A]["username"] == target
    assert ctx["addresses"][SVC]["url"] == f"http://{target}.test", ctx["addresses"]
    assert set(ctx["circled"]) == ({SVC, A, B} if token else {A, B})
    if raw:
        assert ex.config_json["carryPolicy"] == "off" and not ctx["carry"]
        assert not ctx["bindings"]
    else:
        assert ctx["carryRules"]["overrides"] == CARRY_OVER
    facts = await _facts(ex, ctx, envs)
    if raw:
        facts["carry"] = "off"            # RAW:跳过方案、关闭 Carry(规则仍在快照里)
    return facts


def _record(record_property, facts, **extra):
    record_property("s14", json.dumps({**facts, **extra}, sort_keys=True))


# ── 旧客户端 / 兼容入口 / 令牌 / RAW / 场景集 / 图 ──────────────────


@pytest.mark.parametrize("entry", [
    "legacy", "legacy-follow", "legacy-explicit", "pinned", "personal-token",
    "project-token", "personal-raw", "project-raw", "aggregate", "suite", "graph",
])
async def test_legacy_entry(client, plate_mock: PlateMock, monkeypatch, record_property, entry):  # noqa: F811
    """同一默认行带换用:**所有入口一律换用(B)**(批 1 口径:默认行按显式
    语义);「由谁定」仍按来源报(project_default / project / scheme)。
    幂等(同一 clientRef 重发 409 且指向同一条执行)与执行条数不漂移。"""
    plate_mock.behaviour = "echo"
    pinned = entry == "pinned" or entry.endswith("-raw")
    token = entry.endswith(("-token", "-raw"))
    h, pid, cid, scheme, envs = await _scene(client, pinned=pinned, token=token)
    raw = entry.endswith("-raw")
    project = entry.startswith("project-")
    target = B                        # 批 1:未显式跟随默认行也换用
    graph = entry in ("suite", "graph")
    if graph:
        cases = _patch_pipeline(monkeypatch, _events(("unit", "passed")))
    else:
        cases = []
        _patch_launch_capture(monkeypatch, cases)
    if entry in ("aggregate", "suite"):
        r = await client.post(f"/api/projects/{pid}/suites", headers=h, json={"name": "S14"})
        url = f"/api/suites/{r.json()['suiteId']}"
        r = await client.put(f"{url}/composition", headers=h, json={
            "rev": 0, "mode": "compose" if graph else "aggregate",
            "members": [{"scenarioId": SID}], "modeConfig": {"units": {SID: {"ref": "unit"}}}})
        assert r.status_code == 200, r.text
        r = await client.post(f"{url}/run", headers=h)
        assert r.status_code == 201, r.text
        eid = r.json()["executionId"] if graph else r.json()["started"][0]
    else:
        body = {"scenarioId": SID}
        if entry == "graph":
            body["graph"] = {"mode": "compose", "units": [{"ref": "unit", "scenarioId": SID}]}
        elif token:
            h = await _token(client, h, pid, project)
            if raw:
                body["schemeId"] = "raw"
        else:
            body.update(schemeId=scheme, serviceBindings=BIND)
            if entry == "legacy-explicit":
                body["execConfigId"] = cid
            if entry == "legacy-follow":
                body["execConfigMode"] = "project_default"
        if not graph:
            body["clientRef"] = "s14-retry"
        r = await client.post("/api/runs", headers=h, json=body)
        assert r.status_code == 201, r.text
        eid = r.json()["executionId"]
    facts = await _check(eid, cases, envs, target, pid if project else None,
                         raw=raw, graph=graph, token=token)
    if entry not in ("aggregate", "suite", "graph"):
        again = await client.post("/api/runs", headers=h, json=body)
        assert again.status_code == 409, again.text
        assert again.json()["detail"]["code"] == "duplicate_client_ref"
        assert again.json()["detail"]["executionId"] == eid
        facts["retry"] = "409/same"
    _record(record_property, facts)


# ── 新版跟随(单列;只在当前树上)──────────────────────────────────


@requires_v2
@pytest.mark.parametrize("direct", [False, True], ids=["bound", "direct"])
async def test_v2_follow_vs_explicit(client, plate_mock: PlateMock, monkeypatch, record_property, direct):  # noqa: F811
    """发起面:带 ``execConfigContract=v2`` 跟随项目默认 = 显式选同一行(最终
    身份、环境、地址、池、Carry、圈定、执行条数全同),只有「由谁定」不同;
    ``direct`` = 新方案不带服务绑定、模板直引的换用(S12 补齐的那条路)。"""
    plate_mock.behaviour = "echo"
    h, _, cid, scheme, envs = await _scene(client, direct=direct)
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    observations = []
    for choice, source in [({}, "project_default"), ({"execConfigId": cid}, "project")]:
        req = {"scenarioId": SID, "schemeId": scheme, "execConfigContract": "v2", **choice}
        check = await _precheck_item(client, h, req)
        assert check["schemeValid"] and check["execConfigSource"] == source
        req.update(inputCredential=check["inputCredential"],
                   expectedScenarioRevision=check["scenarioRevision"],
                   serviceBindings={} if direct else BIND)
        cases.clear()
        r = await client.post("/api/runs", headers=h, json=req)
        assert r.status_code == 201, r.text
        obs = await _check(r.json()["executionId"], cases, envs, B, None)
        assert obs.pop("source") == source
        observations.append(obs)
    assert observations[0] == observations[1]
    _record(record_property, dict(observations[0], source="project_default/project"))


@requires_v2
async def test_v2_faces(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """预检 / 生效预览 / 取数三个请求面:跟随与显式选同一行结论相同(只差由谁定)。"""
    plate_mock.behaviour = "echo"
    from tests.test_query_face_debug_context import _capture, _query

    h, _, cid, scheme, envs = await _scene(client)
    faces = {}
    raws = {}
    for choice, source in [({}, "project_default"), ({"execConfigId": cid}, "project")]:
        req = {"scenarioId": SID, "schemeId": scheme, "execConfigContract": "v2", **choice}
        check = await _precheck_item(client, h, req)
        assert check["schemeValid"] and check["execConfigSource"] == source
        assert check["execConfigId"] == cid
        r = await client.post("/api/runs/preview", headers=h,
                              json={**req, "serviceBindings": BIND})
        assert r.status_code == 200, r.text
        body = r.json()
        calls = _capture(monkeypatch)
        status, detail = await _query(client, h, SID, execConfigContract="v2", **choice)
        assert (status, detail) == (200, None), detail
        faces[source] = {
            "precheck": {"env": _env_letter(envs, check["envContext"]["environmentId"]),
                         "row": "same"},
            "preview": {"identity": ",".join(sorted(
                _letter(v["username"]) for v in body["auths"].values()))},
            "query": {"identity": ",".join(sorted(
                _letter(c["username"]) for c in calls))},
        }
        raws[source] = (check["envContext"], body.get("env"), body.get("services"),
                        body.get("carry"), body.get("execConfigId"))
    assert faces["project_default"] == faces["project"], faces
    # 环境 / 服务地址 / carry / 生效的那一行:两份回包逐字节相同(内容不进报告)
    assert raws["project_default"] == raws["project"]
    assert faces["project_default"]["preview"]["identity"] == B[-1].upper()
    assert faces["project_default"]["query"]["identity"] == B[-1].upper()
    _record(record_property, dict(faces["project_default"],
                                  envServicesCarry="same", source="project_default/project"))


@requires_v2
async def test_v2_batch_follow_vs_explicit(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """同场景多方案(工作台整批预检的入口,``schemeBatch``):三个新方案整批跟随时
    与整批显式选同一行事实相同 —— 整批共用同一基础配置,各条独立发起。"""
    plate_mock.behaviour = "echo"
    h, _, cid, _scheme, envs = await _scene(client, direct=True)
    schemes = []
    for i in range(3):
        r = await client.post(f"/api/scenarios/{SID}/run-schemes", headers=h,
                              json=_body(f"批量{i}"))
        assert r.status_code in (200, 201), r.text
        schemes.append(r.json())
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    batches = {}
    for key, choice in (("follow", {}), ("explicit", {"execConfigId": cid})):
        items = [{"scenarioId": SID, "schemeId": s["schemeId"], "schemeBatch": True,
                  "expectedSchemeUid": s["schemeUid"], "expectedRevision": s["revision"],
                  "execConfigContract": "v2", "credentialSource": "personal", **choice}
                 for s in schemes]
        r = await client.post("/api/run/precheck", headers=h, json=items)
        assert r.status_code == 200, r.text
        checks = r.json()
        assert all(c["schemeValid"] for c in checks), checks
        assert len({c["resourceVersion"] for c in checks}) == 1
        facts = []
        for i, (item, check) in enumerate(zip(items, checks)):
            req = {k: v for k, v in item.items() if k != "schemeBatch"}
            req.update(batchId="s14", clientRef=f"s14-batch-{key}-{i}", dataSetSelection=[],
                       injectionEntryIds=[], expectedResourceVersion=check["resourceVersion"],
                       expectedScenarioRevision=check["scenarioRevision"],
                       inputCredential=check["inputCredential"])
            cases.clear()
            eid = await _run(client, h, req)
            facts.append(await _check(eid, cases, envs, B, None))
        batches[key] = facts
    sources = {k: sorted({f["source"] for f in v}) for k, v in batches.items()}
    assert sources == {"follow": ["project_default"], "explicit": ["project"]}, sources
    assert [{k: v for k, v in f.items() if k != "source"} for f in batches["follow"]] == [
        {k: v for k, v in f.items() if k != "source"} for f in batches["explicit"]]
    _record(record_property, {"items": [{k: v for k, v in f.items() if k != "source"}
                                         for f in batches["follow"]],
                              "source": "project_default/project"})


# ── Adhoc ──────────────────────────────────────────────────────────


async def _adhoc_project_scene(client, pm):
    """项目令牌的临时调用:SVC(默认环境)+ UAT(换用目标),项目池各有账户;项目默认行
    圈定两条、带换用(批 1:未显式跟随也换用);另一行同内容供显式选。"""
    await _adhoc._seed_target()
    await _seed_uat_target(account_owner=None, deploy=True)
    name = "s14adhop"
    h = await role_headers(client, name)
    pid = await mk_normal_project("s14-adhoc", {name: "admin"})
    uat_env = await _identity_env(UAT)
    async with db_module.SessionLocal() as s:
        s.add(AuthAccount(owner_id=None, project_id=pid, system=_adhoc.SYSTEM,
                          env_id=uat_env, username=UAT_USER,
                          password_enc=fernet_encrypt("p"), is_default=False))
        await s.commit()
    await _project_account(pid)
    _adhoc._plate_ready(pm)
    async with db_module.SessionLocal() as s:
        auth_ids = list((await s.execute(sa.select(AuthAccount.id).where(
            AuthAccount.project_id == pid,
            AuthAccount.username.in_([PROJ_USER, UAT_USER])))).scalars().all())
    assert len(auth_ids) == 2
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h, json={
        "name": "s14", "allowAdhoc": True,
        "scope": {"aliases": [ADHOC_SVC, UAT], "authIds": auth_ids}})
    assert r.status_code == 201, r.text
    system = {"service": _adhoc.SERVICE, "aliases": [ADHOC_SVC, UAT],
              "bindings": {ADHOC_SVC: UAT}}
    async with db_module.SessionLocal() as s:
        default = ExecConfig(project_id=pid, name="常设", is_default=True,
                             payload={"systems": [system]})
        explicit = ExecConfig(project_id=pid, name="显式", payload={"systems": [system]})
        s.add_all([default, explicit])
        await s.commit()
    return _bearer(r.json()["token"]), pid, default.id, explicit.id


@pytest.mark.parametrize("variant", [
    "personal-none", "personal-explicit", "project-none", "project-explicit"])
async def test_adhoc_entry(client, plate_mock: PlateMock, monkeypatch, record_property, variant):  # noqa: F811
    """临时调用(批 1 口径):个人令牌无项目可跟、维持 SIT;**项目令牌未显式
    选时取本项目默认行并应用换用(UAT)**(此前未显式不换 —— 批 1 翻)。
    账户只从本池取。"""
    plate_mock.behaviour = "echo"
    cases: list[dict] = []
    _adhoc._patch_launch(monkeypatch, cases)
    explicit = variant.endswith("-explicit")
    body = _adhoc._body()
    if variant.startswith("personal-"):
        h, uid = await _swap_ready(client, plate_mock, "s14adho")
        if explicit:
            body["execConfigId"] = await _swap_config(uid)
        pool, expected = "personal", f"{_adhoc.CRED}-user"
    else:
        token, _pid, _default, chosen = await _adhoc_project_scene(client, plate_mock)
        if explicit:
            body["execConfigId"] = chosen
        h, pool, expected = token, "project", PROJ_USER
    r = await _adhoc._post(client, h, body)
    assert r.status_code == 201, r.text
    ex = await _adhoc._wait_terminal(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1
    if explicit or variant == "project-none":
        expected = UAT_USER            # 批 1:项目默认行的换用对未显式也生效
    assert cases[0]["config"]["users"][ADHOC_SVC]["username"] == expected, cases
    _, ctx = await _frozen(ex.id)
    target = UAT if (explicit or variant == "project-none") else ADHOC_SVC
    assert ctx["env"]["environmentId"] == await _identity_env(target)
    where = "UAT" if (explicit or variant == "project-none") else "SIT"
    _record(record_property, {
        "identity": where, "environment": where, "address": where, "pool": pool,
        "carry": "none", "runs": ex.total_runs,
        "source": (ctx.get("execConfig") or {}).get("source")})


# ── 复制 + 发布 ─────────────────────────────────────────────────────


async def _default_scheme_of(sid: str) -> ComposerRunScheme:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True)))).scalar_one()


async def test_copy_and_publish(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """复制 / 发布 = 副本是新建:固定与组合恒剥,运行时跟副本所属项目的默认行
    (批 1:默认行换用对副本也生效 → B);原件不动(固定继续有效 → B);
    公共副本不可执行。"""
    plate_mock.behaviour = "echo"
    h, pid, cid, scheme, envs = await _scene(client, pinned=True)
    uid = await _user_id("s14runner")
    cases = []
    _patch_launch_capture(monkeypatch, cases)

    async def run(sid, scheme_id, ref, target):
        """页面路径的发起:方案的服务绑定由客户端展平进请求(派发只认请求)。"""
        cases.clear()
        return await _check(await _run(client, h, {
            "scenarioId": sid, "schemeId": scheme_id, "serviceBindings": BIND,
            "clientRef": ref}), cases, envs, target, None)

    original = await run(SID, scheme, "s14-orig", B)
    assert original["source"] == "scheme"
    async with db_module.SessionLocal() as db:
        mapping: dict[str, str] = {}
        await scenario_store.copy_scenario(
            db, SID, new_owner="s14runner", new_owner_id=uid, new_sid=COPY_SID,
            project_id=pid, scheme_map_out=mapping)
    copy = await _default_scheme_of(COPY_SID)
    assert copy.scheme_id == mapping[scheme] and copy.exec_config_id is None
    assert copy.payload["serviceBindings"] == BIND           # 服务绑定随载荷带走
    copied = await run(COPY_SID, copy.scheme_id, "s14-copy", B)
    assert copied["source"] == "project_default"

    r = await client.post(f"/api/scenarios/{SID}/publish", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["scenarioId"] == PUBLIC_SID
    public = await _default_scheme_of(PUBLIC_SID)
    assert public.exec_config_id is None                     # 公共副本恒剥固定
    assert (await _default_scheme_of(SID)).exec_config_id == cid   # 原件不动
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": PUBLIC_SID, "schemeId": public.scheme_id})
    assert r.status_code == 403, r.text                      # 公共项目关闭执行
    again = await run(SID, scheme, "s14-after-publish", B)
    assert again == dict(original, source="scheme")
    _record(record_property, {"original": original, "copy": copied,
                              "publicCopyPin": "stripped",
                              "publicRun": f"403/{r.json()['detail']['code']}"})


# ── 复制导入(资产包)────────────────────────────────────────────────


@pytest.mark.parametrize("variant", ["repointed", "unresolved"])
async def test_asset_import(client, plate_mock: PlateMock, monkeypatch, record_property, variant):  # noqa: F811
    """资产包只带固定的引用(归属层 + 名称),不带配置内容:目标项目有同名配置就
    重指(固定继续有效 → B);接不上就不固定、不阻断导入(运行时跟目标项目的默认
    行,批 1:默认行换用生效 → B);同包重放返回同一份映射。"""
    plate_mock.behaviour = "echo"
    h, _pid, _cid, scheme, envs = await _scene(client, pinned=True)
    bundle = (await client.get(f"/api/scenarios/{SID}/asset-bundle", headers=h)).json()
    ref = next(x for x in bundle["schemes"] if x["schemeId"] == scheme)["execConfigRef"]
    assert ref == {"scope": "project", "name": "默认换用"}
    assert "systems" not in json.dumps(ref)
    target = await mk_normal_project(f"s14-team-{variant}", {"s14runner": "admin"})
    async with db_module.SessionLocal() as db:
        row = ExecConfig(project_id=target, is_default=True, payload=_payload([A, B]),
                         name="默认换用" if variant == "repointed" else "别的名字")
        db.add(row)
        await db.commit()
        target_cfg = row.id
    body = {**bundle, "packageId": f"s14-import-{variant}"}
    r = await client.post(f"/api/projects/{target}/asset-bundles", headers=h, json=body)
    assert r.status_code == 201, r.text
    report = r.json()
    assert (report["restoredExecConfigPins"], len(report["unresolvedExecConfigPins"])) == (
        (1, 0) if variant == "repointed" else (0, 1)), report
    imported = await _default_scheme_of(report["scenarioId"])
    # 重指的是目标项目里的同名行(不是源项目那一行);接不上就不固定
    assert imported.exec_config_id == (target_cfg if variant == "repointed" else None)
    if variant == "unresolved":
        assert report["execConfigPinIssues"] == [
            {"schemeId": imported.scheme_id, "scope": "project", "reason": "no_match"}]
    again = await client.post(f"/api/projects/{target}/asset-bundles", headers=h, json=body)
    assert again.status_code in (200, 201) and again.json()["scenarioId"] == report["scenarioId"]
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    facts = await _check(await _run(client, h, {
        "scenarioId": report["scenarioId"], "schemeId": report["defaultSchemeId"],
        "serviceBindings": BIND, "clientRef": "s14-import"}), cases, envs,
        B, None)
    assert facts["source"] == ("scheme" if variant == "repointed" else "project_default")
    _record(record_property, dict(
        facts, pin="restored" if variant == "repointed" else "no_match", replay="same"))


# ── 归档 / 处置 ─────────────────────────────────────────────────────


async def test_archive_and_disposal(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """归档起禁止新执行与回放(409 project_not_active),恢复后固定照旧;配置行随
    容器处置删除前先解离方案固定(被引用时直删 409),解离后方案跟项目默认行 ——
    行已删 = 没有配置(不圈定、不吃 carry,身份回声明 A)。"""
    plate_mock.behaviour = "echo"
    h, pid, cid, scheme, envs = await _scene(client, pinned=True)
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    first = await _run(client, h, {"scenarioId": SID, "schemeId": scheme,
                                   "serviceBindings": BIND, "clientRef": "s14-arch"})
    pinned = await _check(first, cases, envs, B, None)
    assert pinned["source"] == "scheme"

    r = await client.post(f"/api/projects/{pid}/archive", headers=h)
    assert r.status_code == 200, r.text
    body = {"scenarioId": SID, "schemeId": scheme, "serviceBindings": BIND}
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "project_not_active", r.text
    r = await client.post(f"/api/executions/{first}/rerun", headers=h)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "project_not_active", r.text
    r = await client.post(f"/api/projects/{pid}/restore", headers=h)
    assert r.status_code == 200, r.text
    cases.clear()
    restored = await _check(await _run(client, h, dict(body, clientRef="s14-restored")),
                            cases, envs, B, None)
    assert restored == pinned

    cfg_path = f"/api/projects/{pid}/exec-configs/{cid}"
    r = await client.delete(cfg_path, headers=h)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "exec_config_in_use", r.text
    async with db_module.SessionLocal() as db:
        assert await exec_config_svc.release_scheme_pins(db, project_ids=[pid]) == 1
        await db.commit()
    r = await client.delete(cfg_path, headers=h)
    assert r.status_code == 204, r.text
    assert (await _default_scheme_of(SID)).exec_config_id is None
    cases.clear()
    eid = await _run(client, h, dict(body, clientRef="s14-disposed"))
    ex = await _wait_final(eid)
    async with db_module.SessionLocal() as db:
        disposed = await _facts(ex, await context_snapshot_of(db, eid), envs)
    assert disposed == {
        "identity": "A", "environment": "A", "address": "A", "pool": "personal",
        "carry": "none", "circled": "none", "runs": 1, "source": None}, disposed
    _record(record_property, {
        "archived": "409/project_not_active", "rerun": "409/project_not_active",
        "restored": restored, "deleteWhilePinned": "409/exec_config_in_use",
        "disposed": disposed})


# ── 集成确认 / 历史重跑 ─────────────────────────────────────────────


async def test_subscription_project_default(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """同标签的集成默认换用按已确认绑定处理，变更后暂停，不用旧同意派发。"""
    scene = await _token_swap_scene(client, plate_mock, "s14sub", in_scope=(_A, _B))
    async with db_module.SessionLocal() as db:
        cfg = ExecConfig(project_id=scene["pid"], name="订阅默认", is_default=True, payload={
            "systems": [{"service": _A, "aliases": [_A, _B], "bindings": {_A: _B}}]})
        db.add(cfg)
        await db.commit()
        cid = cfg.id
    h, tid, uid = scene["h"], scene["tid"], scene["uid"]
    await _subscribe(client, h, tid, None)
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, h, tid, monkeypatch)
    first = await _inst(tid, uid)
    assert first.state == "idle" and loaded == [(_A, scene["users"][_B])], first.last_error
    async with db_module.SessionLocal() as db:
        cfg = await db.get(ExecConfig, cid)
        cfg.payload = {"systems": [{"service": _A, "aliases": [_A, _B]}]}
        await db.commit()
    loaded.clear()
    await _manual_run(client, h, tid, monkeypatch)
    changed = await _inst(tid, uid)
    assert changed.state == "paused" and not loaded, (changed.state, changed.last_error)
    _record(record_property, {"identity": "B", "subscription": f"{first.state}/{changed.state}"})


async def test_ordinary_replay(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """普通重跑保留已确定的换用与环境，当前默认行变更不能重解释历史。"""
    plate_mock.behaviour = "echo"
    h, _, cid, scheme, envs = await _scene(client)
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": SID, "schemeId": scheme, "serviceBindings": BIND,
        "execConfigId": cid, "clientRef": "s14-original"})
    assert r.status_code == 201, r.text
    first = r.json()["executionId"]
    await _check(first, cases, envs, B, None)
    async with db_module.SessionLocal() as db:
        cfg = await db.get(ExecConfig, cid)
        cfg.payload = {"systems": [{"service": SVC, "aliases": [A]}]}
        await db.commit()
    cases.clear()
    r = await client.post(f"/api/executions/{first}/rerun", headers=h)
    assert r.status_code in (200, 201), r.text
    second = r.json()["executionId"]
    assert second != first
    _record(record_property, await _check(second, cases, envs, B, None))


async def test_integration_rerun(client, plate_mock: PlateMock, monkeypatch, record_property):  # noqa: F811
    """集成重跑等同手动触发:按订阅**当前**确认值与当前绑定重新发起,不沿用原执行
    冻结的配置(改绑后重跑旧执行用的是新绑定);指纹照常比较。"""
    scene = await _token_swap_scene(client, plate_mock, "s14rerun", in_scope=(_A, _B))
    h, tid, uid = scene["h"], scene["tid"], scene["uid"]
    await _subscribe(client, h, tid, scene["cfg"])           # 显式绑定 A → B
    loaded = _capture_loaded(monkeypatch)
    first = await _manual_run(client, h, tid, monkeypatch)
    assert loaded == [(_A, scene["users"][_B])], loaded
    assert (await _inst(tid, uid)).state == "idle"
    await _subscribe(client, h, tid, None)                   # 改绑:不再绑定(没有默认行)
    loaded.clear()
    r = await client.post(f"/api/executions/{first['executionId']}/rerun", headers=h)
    assert r.status_code == 202, r.text
    assert r.json()["executionId"] != first["executionId"]
    await drive_integration_job()
    assert loaded == [(_A, scene["users"][_A])], loaded
    sub = await _inst(tid, uid)
    assert sub.state == "idle", sub.last_error
    _record(record_property, {"first": "B", "rerun": "A", "subscription": sub.state})
