"""Runner 拆分第一步的护栏(2026-12-18;台账 §3.116)。

这一步是纯重构:同一个执行事实(身份、换用表、环境、服务地址、指纹输入)
在一次执行里只算一次。「行为不变」要能被证明,所以先把现在的事实钉住:

* **同意指纹金标** —— 固定输入 → 现在算出的字面量。指纹的输入投影变了
  一个字节,存量订阅全部要重新确认,这是这一步最不能碰的东西;
* **五条链路(场景新鲜发起 / 临时调用 / 重跑 / graph / 集成订阅)各发起
  一次执行**,把 ``config_json`` 里与环境、换用、圈定、carry、追溯有关的
  键值钉住 —— 重跑回放读的就是这些键;
* **环境解析与地址查询的调用次数基线** —— 后面每一片把这些次数往下收,
  收完钉住新的次数;次数只会减少,快照与指纹不变。

布景全部复用既有测试的助手;这里只做「发起一次 + 读快照 + 数次数」,
不改产品代码。
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import types

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Deployment, Execution, ExecutionSnapshot
from app.services import env_chain, service_aliases
from app.services.integration_runner import consent_fingerprint_of

from .helpers import register_and_login
from .helpers import wait_until as _wait
from .test_adhoc_exec_config_timing import _swap_config, _swap_ready
from .test_adhoc_run import _body, _post, _wait_terminal
from .test_exec_config_chain import (
    _ALIAS,
    _BASE,
    _env,
    _last_cfg,
    _mk_config,
    _seed_default_account,
    _seed_entry,
    _seed_scene,
    _uid,
)
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from .test_upc_m3_exec_config_binding import _manual_run, _swap_subscription

#: config_json 里与「一次执行的事实」有关的键;缺键记 ``<缺>``(缺键也是
#: 形状的一部分 —— 重跑回放按「有没有快照」分流)
SNAP_KEYS = (
    "environmentId", "environmentSource", "execConfigId", "execSlotMap",
    "execCircledAliases", "execCarryOverrides", "execCarryRemovals",
    "resolvedServices",
)
#: 探查时打开(``RS_DUMP=1``):把快照与次数打出来,钉新基线用
DUMP = bool(os.environ.get("RS_DUMP"))


def _snap(cfg: dict) -> dict:
    return {k: cfg.get(k, "<缺>") for k in SNAP_KEYS}


def _dump(label: str, obj) -> None:
    if DUMP:
        print(f"\n@@ {label}: {json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)}")


class Lookups:
    """环境解析 / 地址查询的调用次数(每个用例从零起数)。"""

    def __init__(self) -> None:
        self.env = 0
        self.urls = 0


def _spy_everywhere(monkeypatch: pytest.MonkeyPatch, name: str, orig, spy,
                    skip: str) -> None:
    """把 ``name`` 换成 ``spy``:定义它的模块 + 所有按名导入持有同一个
    函数的 app 模块(函数内晚导入的在调用时从定义模块取,一并覆盖)。"""
    for mod_name, mod in list(sys.modules.items()):
        if not mod_name.startswith("app.") or mod_name == skip:
            continue
        if isinstance(mod, types.ModuleType) and getattr(mod, name, None) is orig:
            monkeypatch.setattr(mod, name, spy)


def _spy_lookups(monkeypatch: pytest.MonkeyPatch) -> Lookups:
    c = Lookups()
    orig_env = env_chain.resolve_execution_tag
    orig_urls = service_aliases.base_urls_for

    async def _env(*a, **kw):
        c.env += 1
        return await orig_env(*a, **kw)

    async def _urls(*a, **kw):
        c.urls += 1
        return await orig_urls(*a, **kw)

    _spy_everywhere(monkeypatch, "resolve_execution_tag", orig_env, _env,
                    "app.services.env_chain")
    _spy_everywhere(monkeypatch, "base_urls_for", orig_urls, _urls,
                    "app.services.service_aliases")
    monkeypatch.setattr(env_chain, "resolve_execution_tag", _env)
    monkeypatch.setattr(service_aliases, "base_urls_for", _urls)
    return c


async def _cfg_of(execution_id: int) -> dict:
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, execution_id)
        return dict(ex.config_json or {})


# ── ① 同意指纹金标 ────────────────────────────────────────────────

_SCEN = {
    "definition": {
        "steps": [{"kind": "step",
                   "call": {"service": "fin", "method": "GET", "path": "/x"},
                   "request": {"kind": "request", "body": {}}, "strategy": [],
                   "description": "展示字段不进指纹"}],
        "config": {"vars": {"customer_id": "record"}},
        "meta": {"plate": {"sys": "1.0#1"}},
    },
    "ui": {"fieldStates": {"0": {"customer_id": "record"}}},
}
_SCHEME = {"name": "方案名不进指纹",
           "serviceBindings": {"fin": {"alias": "fin-dev"}},
           "dataSetSelection": [], "dataSetIds": [], "remark": "不进指纹"}
_ROW = {"@slot": "b1", "amount": "1"}
_URLS = {"fin": "http://fin.invalid"}
_CREDS = {"fin-dev": {"source": "personal"}}
_SLOTB = {"b1": {"id": 7, "alias": "fin-dev"}}
_SCHEME_ID = {"scheme_uid": "u-1", "revision": 3, "combo": None}
_TARGET = {"project_id": 4, "project_uid": "p-1", "template_id": 9,
           "revision": 2}
_CONF = {"triggerCron": "*/5 * * * *", "resultPolicy": "latest",
         "targetSystem": "", "outputMapping": {}, "stateMapping": {},
         "credentialSource": None, "schemeChoice": "default",
         "schemeId": "s-1", "schemeUid": "u-1"}
_EXECCFG = {"projection": {"systems": [
    {"service": "fin", "bindings": {}, "carryOverrides": {}}]}, "revision": 0}
GOLDEN = "90396430e2486806ed8d690d0b724fd264e2078abc6e0aa7ace71ec7881f6380"


def _fp(**over) -> str:
    kw = {"alias_urls": _URLS, "alias_creds": _CREDS,
          "slot_bindings": _SLOTB, "scheme_identity": _SCHEME_ID,
          "target_identity": _TARGET, "confirmation": _CONF,
          "exec_config": _EXECCFG}
    kw.update(over)
    return consent_fingerprint_of(
        _SCEN, _SCHEME, _ROW, _CONF["triggerCron"], **kw)


def test_consent_fingerprint_golden() -> None:
    """固定输入 → 固定指纹;十组输入各动一处都要翻(投影没有漏项)。"""
    assert _fp() == GOLDEN
    scen2 = json.loads(json.dumps(_SCEN))
    scen2["definition"]["steps"][0]["description"] = "改了展示字段"
    scen2["definition"]["steps"][0]["call"]["path"] = "/y"
    scheme2 = {**_SCHEME, "dataSetIds": ["d1"]}
    conf2 = {**_CONF, "resultPolicy": "on_change"}
    execcfg2 = {**_EXECCFG, "revision": 1}
    flips = {
        "场景步骤": consent_fingerprint_of(
            scen2, _SCHEME, _ROW, _CONF["triggerCron"], _URLS,
            alias_creds=_CREDS, slot_bindings=_SLOTB,
            scheme_identity=_SCHEME_ID, target_identity=_TARGET,
            confirmation=_CONF, exec_config=_EXECCFG),
        "方案数据集": consent_fingerprint_of(
            _SCEN, scheme2, _ROW, _CONF["triggerCron"], _URLS,
            alias_creds=_CREDS, slot_bindings=_SLOTB,
            scheme_identity=_SCHEME_ID, target_identity=_TARGET,
            confirmation=_CONF, exec_config=_EXECCFG),
        "数据集首行": consent_fingerprint_of(
            _SCEN, _SCHEME, {"@slot": "b2", "amount": "1"},
            _CONF["triggerCron"], _URLS, alias_creds=_CREDS,
            slot_bindings=_SLOTB, scheme_identity=_SCHEME_ID,
            target_identity=_TARGET, confirmation=_CONF,
            exec_config=_EXECCFG),
        "周期": consent_fingerprint_of(
            _SCEN, _SCHEME, _ROW, "*/10 * * * *", _URLS, alias_creds=_CREDS,
            slot_bindings=_SLOTB, scheme_identity=_SCHEME_ID,
            target_identity=_TARGET, confirmation=_CONF,
            exec_config=_EXECCFG),
        "服务地址": _fp(alias_urls={"fin": "http://other.invalid"}),
        "凭证默认命中": _fp(alias_creds={}),
        "行级绑定": _fp(slot_bindings={}),
        "方案身份": _fp(scheme_identity={"scheme_uid": "u-2", "revision": 3,
                                   "combo": None}),
        "目标身份": _fp(target_identity={**_TARGET, "revision": 3}),
        "确认值": _fp(confirmation=conf2),
        "执行配置组块": _fp(exec_config=execcfg2),
    }
    assert all(v != GOLDEN for v in flips.values()), flips
    # 展示字段不进指纹:只改 description,指纹不动
    scen3 = json.loads(json.dumps(_SCEN))
    scen3["definition"]["steps"][0]["description"] = "再改一次展示字段"
    assert consent_fingerprint_of(
        scen3, _SCHEME, _ROW, _CONF["triggerCron"], _URLS, alias_creds=_CREDS,
        slot_bindings=_SLOTB, scheme_identity=_SCHEME_ID,
        target_identity=_TARGET, confirmation=_CONF,
        exec_config=_EXECCFG) == GOLDEN


# ── ② 场景新鲜发起 ────────────────────────────────────────────────

async def _scenario_scene(client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
                          user: str, *, bindings: dict | None = None):
    """库场景布景(复用 test_exec_config_chain 的助手):声明条目在默认
    环境 sit、换用目标条目在 uat(各有部署地址);返回请求头与几个 id。
    场景 id 由用户名派生(只允许小写字母、数字、连字符)。"""
    sid = f"sc-{user.replace('_', '-')}"
    plate_mock.behaviour = "echo"
    await register_and_login(client, user, "pw123456")
    h = await register_and_login(client, user, "pw123456")
    uid = await _uid(user)
    async with db_module.SessionLocal() as s:
        uat = await _env(s, f"rs-uat-{user}")
        sit = await _env(s, f"rs-sit-{user}", is_default=True)
        for env_id, url in ((uat, "http://uat-fin"), (sit, "http://sit-fin")):
            s.add(Deployment(base_service=_BASE, env_id=env_id, base_url=url))
        await s.commit()
    await _seed_scene(client, h, sid, env_id=sit)
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=uat)
    await _seed_default_account(uid, "default-u", env_id=sit)
    cid = await _mk_config(uid, "UAT套", bindings=bindings)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    return h, uid, uat, sit, cid, cases, sid


async def test_scenario_fresh_launch_snapshot(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """库场景新鲜发起:环境按换用后的最终身份、换用表与配置 id 进快照、
    追溯是派发段按生效环境覆写的那份。"""
    h, _u, uat, _sit, cid, cases, sid = await _scenario_scene(
        client, plate_mock, monkeypatch, "rs_sc", bindings={_ALIAS: "merchant-b"})
    lookups = _spy_lookups(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    snap = _snap(await _last_cfg())
    _dump("scenario", {"snap": snap, "lookups": vars(lookups)})
    assert snap == {
        "environmentId": uat, "environmentSource": "identity",
        "execConfigId": cid, "execSlotMap": {_ALIAS: "merchant-b"},
        "execCircledAliases": [], "execCarryOverrides": None,
        "execCarryRemovals": None,
        "resolvedServices": {_ALIAS: {"alias": _ALIAS, "source": "alias",
                                      "url": "http://uat-fin"}}}
    # 次数基线(S2 收口后的新数):环境 1 次(上下文解析 1);地址 2 次
    # (派发段 1 + 预检硬门 1)。S0 钉的是 2 / 4 —— 多出的各一次是路由层
    # 按声明身份的追溯预计算,库场景那份必然被派发覆写、从不被采用,S2
    # 去掉(只留 graph 用),收到 1 / 3;快照专项片 A 起派发时冻结地址、
    # Worker 只消费,装载那 1 次去掉(台账 §3.145)。后面的片只减不增
    assert (lookups.env, lookups.urls) == (1, 2), vars(lookups)


# ── ③ 重跑回放 ────────────────────────────────────────────────────

async def test_rerun_replays_the_first_launch_snapshot(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """首发后改配置(换用目标换成别的条目)→ 重跑行记的是首发的快照,
    不回查改过的配置行,也不再解析环境。"""
    h, uid, uat, _sit, cid, cases, sid = await _scenario_scene(
        client, plate_mock, monkeypatch, "rs_rr", bindings={_ALIAS: "merchant-b"})
    await _seed_entry(uid, "auditor", "auditor-u", env_id=uat)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    first = await _last_cfg()
    async with db_module.SessionLocal() as s:
        ex_id = (await s.execute(sa.select(Execution.id).order_by(
            Execution.id.desc()))).scalars().first()
    r = await client.patch(f"/api/exec-configs/{cid}", headers=h, json={
        "expectedRevision": 0,
        "systems": [{"service": _BASE, "bindings": {_ALIAS: "auditor"},
                     "carryOverrides": {}}]})
    assert r.status_code == 200, r.text
    lookups = _spy_lookups(monkeypatch)
    r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    again = await _last_cfg()
    _dump("rerun", {"first": _snap(first), "again": _snap(again),
                    "lookups": vars(lookups)})
    assert {k: v for k, v in _snap(again).items() if k != "resolvedServices"} == {
        k: v for k, v in _snap(first).items() if k != "resolvedServices"}
    # 首发行的追溯是派发段按生效环境覆写的那份;重跑行沿用调用方传入的
    # 追溯 —— 这一路没有预计算,这一键缺席(既有行为,这一步不改,记台账)
    assert first["resolvedServices"] == {
        _ALIAS: {"alias": _ALIAS, "source": "alias", "url": "http://uat-fin"}}
    assert "resolvedServices" not in again
    assert cases[1]["config"]["users"][_ALIAS]["username"] == "merchant-u"
    # 次数基线:环境 0 次(按首发快照回放,不重解析);地址 2 次(预检硬门 1
    # + 派发段冻结进重跑自己的快照 1;装载不再查 —— 台账 §3.145)
    assert (lookups.env, lookups.urls) == (0, 2), vars(lookups)


# ── ④ 临时调用 ────────────────────────────────────────────────────

async def test_adhoc_snapshot(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """临时调用(个人令牌)带执行配置换用:环境与追溯按换用后的最终身份。"""
    from tests._fanout_stub import _capture_fanout

    h, uid = await _swap_ready(client, plate_mock, "rs_ad")
    cfg_id = await _swap_config(uid)
    await _capture_fanout(monkeypatch)          # 派发入队后不真跑
    lookups = _spy_lookups(monkeypatch)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    from app.models import Environment

    async with db_module.SessionLocal() as s:
        uat_env = (await s.execute(sa.select(Environment.id).where(
            Environment.name.like("env-uat-%")))).scalar_one()
    snap = _snap(ex.config_json)
    _dump("adhoc", {"snap": snap, "lookups": vars(lookups)})
    assert snap == {
        "environmentId": uat_env, "environmentSource": "identity",
        "execConfigId": cfg_id,
        "execSlotMap": {"settle-service-sit": "settle-service-uat"},
        "execCircledAliases": [], "execCarryOverrides": None,
        "execCarryRemovals": None,
        "resolvedServices": {"settle-service-sit": {
            "alias": "settle-service-sit", "source": "alias",
            "url": "https://settle.uat.local"}}}
    # 次数基线:环境 2 次(校验链 1 —— 地址落点与版本线共用同一份,S3
    # 收口,此前是各 1 次;+ 派发段 1);地址 2 次(校验链 1 + 派发覆写 1;
    # 装载那一次被扇出桩截掉,不计)
    assert (lookups.env, lookups.urls) == (2, 2), vars(lookups)


# ── ⑤ graph ───────────────────────────────────────────────────────

async def test_graph_snapshot(client, monkeypatch):
    """graph:顶层环境快照为空(逐单元在 materialize_graph 内解析),没有
    执行配置层(显式配置在入口就被拒)。"""
    from app.services import plate_client as pc

    from tests import _fake_engine as fe
    from tests.helpers import launch_ok, make_draft

    h = await register_and_login(client, "rs_gr", "pw123456")
    draft = make_draft("sc-rs-gr", steps=[{
        "call": {"view_hints": {"endpoint_id": "fin.order.add"}},
        "request": {"body": {"customer_id": "261"}},
    }])
    draft["definition"]["config"] = {
        "timePolicy": {"kind": "record"}, "vars": {"customer_id": "261"}}
    r = await client.post("/api/scenarios", headers=h, json=draft)
    assert r.status_code in (200, 201), r.text

    async def _launch(case_path, *, on_event=None, **_kw):
        return launch_ok()

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}

    monkeypatch.setattr(fe, "launch", _launch)
    monkeypatch.setattr(pc, "convert", _fake_convert)
    lookups = _spy_lookups(monkeypatch)
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": "sc-rs-gr",
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": "sc-rs-gr"}]}})
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    for _ in range(400):
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, ex_id)
        if ex is not None and ex.status in ("done", "failed", "canceled"):
            break
        await asyncio.sleep(0.05)
    assert ex is not None and ex.status in ("done", "failed"), ex and ex.status
    snap = _snap(await _cfg_of(ex_id))
    _dump("graph", {"snap": snap, "lookups": vars(lookups)})
    assert snap == {"environmentId": "<缺>", "environmentSource": "<缺>",
                    "execConfigId": "<缺>", "execSlotMap": {},
                    "execCircledAliases": [], "execCarryOverrides": None,
                    "execCarryRemovals": None, "resolvedServices": {}}
    # 次数基线:环境 2 次(派发前逐单元判定 1 —— 第二十四轮评审 P2-01:单元内
    # 标签混拼在派发前就拒,这一步多查一次;+ 路由层预计算 1)、地址 2 次
    # (派发时冻结进逐单元快照 1 + 路由层预计算 1)。S2 钉的是 3 / 2(多出的
    # 一次环境是逐单元物化);快照专项片 B 起 Worker 只消费,物化里的那一次
    # 去掉(台账 §3.146)。后面的片只减不增
    assert (lookups.env, lookups.urls) == (2, 2), vars(lookups)


# ── ⑥ 集成订阅 ────────────────────────────────────────────────────

async def test_integration_snapshot(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """集成订阅(默认方案 + 同环境换用):换用表进快照;环境按模板的声明
    身份解析(与订阅同意指纹同源)。"""
    u2, tid, _uid2 = await _swap_subscription(
        client, plate_mock, "rsint", accounts=("jira-svc-uat",))
    lookups = _spy_lookups(monkeypatch)
    r = await _manual_run(client, u2, tid, monkeypatch)
    async with db_module.SessionLocal() as s:
        dto = (await s.execute(sa.select(ExecutionSnapshot.
                                         execution_context_snapshot).where(
            ExecutionSnapshot.execution_id == r["executionId"]))).scalar_one()
    _dump("integration", {"dto_keys": sorted(dto), "lookups": vars(lookups)})
    assert sorted(dto) == [
        "accounts", "aliasUrls", "carry", "confirmation", "convertedTarget",
        "credProjectId", "datasetRow", "environment", "execConfig",
        "fingerprintSource", "loginFacts", "scenarioOwnerId",
        "scenarioProjectId", "schemeIdentity", "schemePayloadVersion",
        "slotOverrides"]
    assert dto["slotOverrides"] == {"jira-svc": "jira-svc-uat"}
    assert dto["aliasUrls"] == {"jira-svc": "https://runtime.internal"}
    assert dto["execConfig"]["block"]["projection"]["systems"][0][
        "bindings"] == {"jira-svc": "jira-svc-uat"}
    # ``environment`` 落库的是 EnvChoice 的字符串形式(没有消费方)——
    # 既有行为,这一步不改,记台账
    assert dto["environment"] == "EnvChoice(env_id=1, source='identity')"
    # 次数基线:环境 2 次(模板环境 1 + 跨环境判定 1);地址 3 次(同意指纹 1
    # + 预检硬门 1 + 装载 1)
    assert (lookups.env, lookups.urls) == (2, 3), vars(lookups)
