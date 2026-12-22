"""Runner 拆分第一步 S2:场景链的服务地址只有一个计算位置(2026-12-19;
台账 §3.118)。

「被引用的服务键 → 本环境的部署地址 → ``resolvedServices`` 形状」这段
(``base_urls_for`` 接 ``resolve_service_sources``)此前写了三遍:派发段的
追溯覆写、路由层的追溯预计算、生效预览。现在三处都经
``execution_context.resolve_service_addresses``;查询时机不变(护栏文件
的次数基线 S2 收口后重新钉)。这里钉住:

* **计算位置的接线图**(不连库):服务键、环境、地址表怎么从叶子传到
  叶子;无环境的判断留在 ``base_urls_for`` 里;
* **graph 预计算的接线图**:按顶层场景的声明身份推环境(不吃任何绑定),
  混拼吞成「无环境」,再走计算位置 —— 不折不绕;
* **库场景新鲜发起**:只有派发段调一次计算位置(生效环境),落进
  ``config_json``;路由层不再按声明身份另算 —— 那一份必然被覆写、从不
  被采用(多出的一次环境解析与地址查询随之去掉,护栏基线 2 / 4 →
  1 / 3;快照专项片 A 起 Worker 不再查表,再收到 1 / 2 —— 台账 §3.145);
* **声明身份跨环境、换用后同环境**:追溯与实际执行都是生效环境的地址
  (第九份评审 P2-01 的那一类,现在由「只有一处算」保证);
* **graph** 只有路由层那一次(派发段不覆写);**临时调用** 只有派发段那
  一次(路由层不算);**生效预览** 一次,环境是上下文里那一份。

布景复用护栏文件与 test_exec_config_chain 的助手。
"""
from __future__ import annotations

import asyncio

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Deployment, Execution, Service, ServiceIdentity
from app.services import env_chain, run_materialize, service_aliases
from app.services import execution_context as _xc

from .helpers import make_draft as _draft
from .helpers import register_and_login
from .helpers import wait_until as _wait
from .test_adhoc_exec_config_timing import _swap_config, _swap_ready
from .test_adhoc_run import _body, _post, _wait_terminal
from .test_exec_config_chain import (
    _ALIAS,
    _BASE,
    _env,
    _mk_config,
    _seed_default_account,
    _seed_entry,
    _uid,
)
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_runner_split_characterization import (
    PlateMock,
    _cfg_of,
    _scenario_scene,
    _spy_lookups,
    plate_mock,  # noqa: F401
)


def _step(service: str) -> dict:
    return {"kind": "step",
            "call": {"service": service, "method": "GET", "path": "/x"},
            "request": {"kind": "request", "body": {}}, "strategy": []}


def _spy_site(monkeypatch: pytest.MonkeyPatch) -> dict[str, list]:
    """给计算位置的两个函数套一层记录(原函数照跑):谁调的、带什么环境、
    算出什么。调用方与 ``_by_declared`` 内部都按模块属性取,打这里即可。"""
    site, by_declared = (_xc.resolve_service_addresses,
                         _xc.resolve_service_addresses_by_declared)
    seen: dict[str, list] = {"by_declared": [], "site": []}

    async def _spy_s(_db, *, steps, env):
        out = await site(_db, steps=steps, env=env)
        seen["site"].append((env, out))
        return out

    async def _spy_d(_db, **kw):
        seen["by_declared"].append(kw)
        return await by_declared(_db, **kw)

    monkeypatch.setattr(_xc, "resolve_service_addresses", _spy_s)
    monkeypatch.setattr(_xc, "resolve_service_addresses_by_declared", _spy_d)
    return seen


def _envs(seen: dict[str, list]) -> list:
    """每次调用带的环境 → (标签 id, 来源);None = 无环境。"""
    return [(None if e is None else (e.env_id, e.source))
            for e, _out in seen["site"]]


# ── ① 计算位置的接线图 ──────────────────────────────────────────────

async def test_site_wiring(monkeypatch):
    """被引用的服务键、环境、地址表逐个按对象身份从叶子传到叶子;有没有
    ③ 层由 ``base_urls_for`` 判,计算位置不抢(环境为 None 照样问)。"""
    db, env, steps = object(), object(), [_step("svc")]
    sent = {k: object() for k in ("R", "U", "S")}
    got: dict[str, tuple] = {}

    def _stub(name: str, ret):
        async def _f(*a, **kw):
            got[name] = (a, kw)
            return ret
        return _f

    def _stub_sync(name: str, ret):      # referenced_services 是同步纯函数
        def _f(*a, **kw):
            got[name] = (a, kw)
            return ret
        return _f

    monkeypatch.setattr(run_materialize, "referenced_services",
                        _stub_sync("referenced_services", sent["R"]))
    monkeypatch.setattr(service_aliases, "base_urls_for",
                        _stub("base_urls_for", sent["U"]))
    monkeypatch.setattr(run_materialize, "resolve_service_sources",
                        _stub_sync("resolve_service_sources", sent["S"]))

    out = await _xc.resolve_service_addresses(db, steps=steps, env=env)
    assert got["referenced_services"] == ((steps,), {})
    assert got["base_urls_for"] == ((db, sent["R"]), {"env": env})
    assert got["resolve_service_sources"] == (
        (steps,), {"alias_base_urls": sent["U"]})
    assert out is sent["S"]

    got.clear()
    await _xc.resolve_service_addresses(db, steps=steps, env=None)
    assert got["base_urls_for"] == ((db, sent["R"]), {"env": None})
    assert got["resolve_service_sources"] == (
        (steps,), {"alias_base_urls": sent["U"]})


async def test_declared_precompute_wiring(monkeypatch):
    """graph 预计算:注入清单 → 按声明身份推环境 → 计算位置,顺序与参数
    逐个核对;不吃任何绑定(注入清单恒按空表取);声明身份混拼吞成「无
    环境」(执行侧逐单元各自判,追溯面不抢先报错),仍走计算位置;定义
    没有 steps 是空列表。"""
    db = object()
    steps = [_step("svc")]
    definition = {"steps": steps, "config": {}}
    names, env, res = ["alias-b"], object(), object()
    order: list[str] = []
    got: dict[str, tuple] = {}

    def _stub(mod, name: str, ret):
        async def _f(*a, **kw):
            order.append(name)
            got[name] = (a, kw)
            return ret
        monkeypatch.setattr(mod, name, _f)

    _stub(service_aliases, "exec_auth_aliases_of_definition", names)
    _stub(env_chain, "resolve_execution_tag", env)
    _stub(_xc, "resolve_service_addresses", res)

    out = await _xc.resolve_service_addresses_by_declared(
        db, definition=definition, project_id=7)
    assert order == ["exec_auth_aliases_of_definition",
                     "resolve_execution_tag", "resolve_service_addresses"]
    assert got["exec_auth_aliases_of_definition"] == (
        (db, definition, {}), {})
    assert got["resolve_execution_tag"] == (
        (db,), {"identity_names": names, "project_id": 7})
    assert got["resolve_service_addresses"] == (
        (db,), {"steps": steps, "env": env})
    assert out is res

    async def _mixed(*a, **kw):
        order.append("resolve_execution_tag")
        got["resolve_execution_tag"] = (a, kw)
        raise env_chain.EnvMixed({"a": 1, "b": 2})

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _mixed)
    got.clear()
    order.clear()
    out2 = await _xc.resolve_service_addresses_by_declared(
        db, definition={"config": {}}, project_id=None)
    assert order == ["exec_auth_aliases_of_definition",
                     "resolve_execution_tag", "resolve_service_addresses"]
    assert got["exec_auth_aliases_of_definition"] == (
        (db, {"config": {}}, {}), {})
    assert got["resolve_execution_tag"] == (
        (db,), {"identity_names": names, "project_id": None})
    assert got["resolve_service_addresses"] == ((db,), {"steps": [], "env": None})
    assert out2 is res


# ── ② 库场景新鲜发起 ────────────────────────────────────────────────

async def test_fresh_launch_only_dispatch_calls_the_site(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """库场景新鲜发起:计算位置只有派发段调一次(生效环境 uat),落进
    ``config_json``;路由层不算 —— 按声明身份(sit)推的那一份必然被覆
    写,此前每次发起多一次环境解析与地址查询。护栏文件的次数基线随之
    从 (环境 2、地址 4) 收到 (1、3);快照专项片 A 起派发时冻结地址、
    Worker 只消费,再收到 (1、2)(台账 §3.145)。"""
    h, _u, uat, _sit, cid, cases, sid = await _scenario_scene(
        client, plate_mock, monkeypatch, "s2_sc", bindings={_ALIAS: "merchant-b"})
    seen = _spy_site(monkeypatch)
    lookups = _spy_lookups(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = await _cfg_of(r.json()["executionId"])
    assert seen["by_declared"] == []
    assert _envs(seen) == [(uat, "identity")], seen
    uat_services = {_ALIAS: {"alias": _ALIAS, "source": "alias",
                             "url": "http://uat-fin"}}
    assert seen["site"][0][1] == uat_services       # 派发段那份(落档)
    assert cfg["resolvedServices"] == uat_services
    assert cases[0]["config"]["services"][_ALIAS] == "http://uat-fin"
    assert (lookups.env, lookups.urls) == (1, 2), vars(lookups)


async def test_declared_cross_env_swapped_into_one_env(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """两个步骤各引用一个条目(fin-dev 在 sit、fin-uat-dev 在 uat),执行
    配置把两者都换到 uat 的条目:声明身份跨环境,但除派发段之外没有别处
    再按声明身份算地址 —— 追溯与实际执行都是 uat 的地址,只有一次计算
    (生效环境)。"""
    user, uat_alias = "s2_mx", "fin-uat-dev"
    sid = f"sc-{user.replace('_', '-')}"      # 场景 id 只允许小写字母、数字、连字符
    plate_mock.behaviour = "echo"
    await register_and_login(client, user, "pw123456")
    h = await register_and_login(client, user, "pw123456")
    uid = await _uid(user)
    async with db_module.SessionLocal() as s:
        uat = await _env(s, f"s2-uat-{user}")
        sit = await _env(s, f"s2-sit-{user}", is_default=True)
        if (await s.execute(sa.select(Service.id).where(
                Service.name == _BASE))).scalar_one_or_none() is None:
            s.add(Service(name=_BASE, system=_BASE, kind="plate"))
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=sit, ref_mode="default"))
        s.add(ServiceIdentity(alias_name=uat_alias, base_service=_BASE,
                              env_id=uat, ref_mode="default"))
        for env_id, url in ((uat, "http://uat-fin"), (sit, "http://sit-fin")):
            s.add(Deployment(base_service=_BASE, env_id=env_id, base_url=url))
        await s.commit()
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=uat)
    await _seed_entry(uid, "auditor", "auditor-u", env_id=uat)
    await _seed_default_account(uid, "default-u", env_id=sit)
    cid = await _mk_config(uid, "UAT套",
                           bindings={_ALIAS: "merchant-b", uat_alias: "auditor"})
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_step(_ALIAS), _step(uat_alias)]))
    assert r.status_code in (200, 201), r.text
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    seen = _spy_site(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = await _cfg_of(r.json()["executionId"])
    assert seen["by_declared"] == []
    assert _envs(seen) == [(uat, "identity")], seen
    uat_services = {svc: {"alias": svc, "source": "alias", "url": "http://uat-fin"}
                    for svc in (_ALIAS, uat_alias)}
    assert seen["site"][0][1] == uat_services
    assert cfg["resolvedServices"] == uat_services
    assert cfg["resolvedServices"] == uat_services
    assert cfg["execSlotMap"] == {_ALIAS: "merchant-b", uat_alias: "auditor"}
    assert cases[0]["config"]["services"] == {
        _ALIAS: "http://uat-fin", uat_alias: "http://uat-fin"}


# ── ③ graph / 临时调用 / 生效预览 ───────────────────────────────────

async def test_graph_route_precompute_is_the_only_caller(client, monkeypatch):
    """graph:路由层预计算那一次就是顶层 ``resolvedServices``(没有上下文,
    派发段不覆写),计算位置只调一次。"""
    from app.services import plate_client as pc

    from tests import _fake_engine as fe
    from tests.helpers import launch_ok

    h = await register_and_login(client, "s2_gr", "pw123456")
    draft = make_graph_draft("sc-s2-gr")
    r = await client.post("/api/scenarios", headers=h, json=draft)
    assert r.status_code in (200, 201), r.text

    async def _launch(case_path, *, on_event=None, **_kw):
        return launch_ok()

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}

    monkeypatch.setattr(fe, "launch", _launch)
    monkeypatch.setattr(pc, "convert", _fake_convert)
    seen = _spy_site(monkeypatch)
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": "sc-s2-gr",
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": "sc-s2-gr"}]}})
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    for _ in range(400):
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
        if ex is not None and ex.status in ("done", "failed", "canceled"):
            break
        await asyncio.sleep(0.05)
    assert ex is not None and ex.status in ("done", "failed"), ex and ex.status
    assert len(seen["by_declared"]) == 1
    assert len(seen["site"]) == 1
    assert (await _cfg_of(ex_id))["resolvedServices"] == seen["site"][0][1]


async def test_graph_precompute_follows_project_default(client, monkeypatch):
    """graph 的顶层追溯就是路由层预计算那一份 —— 服务键不是身份条目时
    按场景所属项目的默认环境,不是平台默认。这个输入只在这里看得见
    (库场景新鲜发起不再经这条预计算)。"""
    from app.services import plate_client as pc

    from tests import _fake_engine as fe
    from tests.helpers import default_space_id, launch_ok

    user, sid = "s2_gi", "sc-s2-gi"
    await register_and_login(client, user, "pw123456")
    h = await register_and_login(client, user, "pw123456")
    uid = await _uid(user)
    async with db_module.SessionLocal() as s:
        proj_env = await _env(s, "s2-proj-default")
        plat_env = await _env(s, "s2-platform-default", is_default=True)
        space = await default_space_id(s, uid)
        await s.execute(sa.text(
            "UPDATE projects SET default_environment_id = :e WHERE id = :p"),
            {"e": proj_env, "p": space})
        if (await s.execute(sa.select(Service.id).where(
                Service.name == _BASE))).scalar_one_or_none() is None:
            s.add(Service(name=_BASE, system=_BASE, kind="plate"))
        for env_id, url in ((proj_env, "http://proj-fin"),
                            (plat_env, "http://plat-fin")):
            s.add(Deployment(base_service=_BASE, env_id=env_id, base_url=url))
        await s.commit()
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_step(_BASE)]))        # 服务键 = 基础服务名,不是身份条目
    assert r.status_code in (200, 201), r.text

    async def _launch(case_path, *, on_event=None, **_kw):
        return launch_ok()

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}

    monkeypatch.setattr(fe, "launch", _launch)
    monkeypatch.setattr(pc, "convert", _fake_convert)
    seen = _spy_site(monkeypatch)
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid,
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": sid}]}})
    assert r.status_code == 201, r.text
    assert len(seen["site"]) == 1 and len(seen["by_declared"]) == 1
    assert _envs(seen) == [(proj_env, "project")], seen
    resolved = {_BASE: {"alias": _BASE, "source": "alias",
                        "url": "http://proj-fin"}}
    assert seen["site"][0][1] == resolved
    assert (await _cfg_of(r.json()["executionId"]))["resolvedServices"] == resolved


async def test_adhoc_dispatch_overwrite_is_the_only_caller(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """临时调用:路由层不算(2026-12-18 第十份评审 P1-01 删掉了那一份),
    派发段覆写是计算位置唯一的调用方,环境按换用后的最终身份。"""
    from tests._fanout_stub import _capture_fanout

    h, uid = await _swap_ready(client, plate_mock, "s2_ad")
    cfg_id = await _swap_config(uid)
    await _capture_fanout(monkeypatch)          # 派发入队后不真跑
    seen = _spy_site(monkeypatch)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    assert seen["by_declared"] == []
    assert len(seen["site"]) == 1
    env, out = seen["site"][0]
    assert (env.env_id, env.source) == (
        ex.config_json["environmentId"], "identity")
    assert ex.config_json["resolvedServices"] == out == {
        "settle-service-sit": {"alias": "settle-service-sit", "source": "alias",
                               "url": "https://settle.uat.local"}}


async def test_preview_uses_the_site(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """生效预览:地址经同一个计算位置,环境是上下文里那一份;预览面只把
    来源名换成展示用的 ``deployment``。"""
    h, _u, uat, _sit, cid, _cases, sid = await _scenario_scene(
        client, plate_mock, monkeypatch, "s2_pv", bindings={_ALIAS: "merchant-b"})
    seen = _spy_site(monkeypatch)
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "execConfigId": cid})
    assert r.status_code == 200, r.text
    assert seen["by_declared"] == []
    assert _envs(seen) == [(uat, "identity")], seen
    assert seen["site"][0][1] == {_ALIAS: {"alias": _ALIAS, "source": "alias",
                                            "url": "http://uat-fin"}}
    assert r.json()["services"] == {
        _ALIAS: {"alias": _ALIAS, "source": "deployment",
                 "url": "http://uat-fin"}}


def make_graph_draft(sid: str) -> dict:
    draft = _draft(sid, steps=[{
        "call": {"view_hints": {"endpoint_id": "fin.order.add"}},
        "request": {"body": {"customer_id": "261"}},
    }])
    draft["definition"]["config"] = {
        "timePolicy": {"kind": "record"}, "vars": {"customer_id": "261"}}
    return draft
