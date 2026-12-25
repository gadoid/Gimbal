"""Runner 拆分第一步 S1:集成订阅链「一次执行的事实只算一次」的钉子
(2026-12-18;台账 §3.117)。

同意指纹的输入(模板环境、服务地址、凭证默认命中、行级绑定、方案与目标
身份投影)此前在确认摘要、确认提交、派发前、收口重算四个面各装一遍,
摘要面内部还各装两遍;派发段一次执行把凭证池算最多 4 次、方案身份算
2 次、场景定义解包 6 次。这里按面钉住「每个事实一次执行只算一次」:

* 摘要 / 预览面:模板环境 3 次 → 1 次、地址 2 次 → 1 次(视图与跨环境
  判定共用同一份输入);
* 确认提交面:模板环境 2 次 → 1 次;
* 派发段:环境、地址、目标身份、行级绑定、方案身份、凭证池各 1 次
  (此前凭证池最多 4 次、方案身份 2 次);
* 收口重算:各 1 次(此前就是 1 次,只钉住);
* 装袋函数把调用方给的生效方案载荷原样交给环境解析与指纹(不回头读
  方案行原始载荷 —— 第十二份评审 P1-01 的那一类,现在四个面同一处);
* 装袋的接线图(不连库):取数函数收到的参数、落进 ``ConsentInputs`` 的
  字段、``fingerprint()`` 交给 ``consent_fingerprint_of`` 的各项,逐个按
  对象身份核对 —— 指纹函数自己对每组输入都敏感(护栏文件的金标核过
  十一组),但「输入有没有被接进指纹」此前没有用例直接守。

布景复用既有测试的助手(带换用的订阅);只数次数、不看内容 —— 内容由
护栏文件的金标与快照钉着。叶子函数(``_template_env`` 等)内部的
``definition_from_payload`` 调用不在此数:这里数的是派发段自己那一层。
"""
from __future__ import annotations

import sys

from app.core import db as db_module
from app.models import IntegrationSubscription, IntegrationTask
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir
from app.services import scenario_store
from sqlalchemy import select as _sel

from .test_integration_consent_fixes import _inst
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from .test_upc_m3_exec_config_binding import (
    _exec_status,
    _manual_run,
    _swap_scene,
    _swap_subscription,
)

#: 指纹输入的六个取数函数(模块属性名 —— 既有用例在这些名字上打桩)
_FACTS = ("_template_env", "_alias_urls_of", "_target_identity_of",
          "_slot_bindings_of", "_scheme_identity_of",
          "instance_cred_project_id")


def _spy_every(monkeypatch, names=tuple(_FACTS)) -> dict[str, dict]:
    """给 ``integration_runner`` 上的每个取数函数套一层计数(原函数照跑)。"""
    out: dict[str, dict] = {}
    for name in names:
        orig = getattr(_ir, name)
        box: dict[str, int] = {"n": 0}

        async def _spy(*a, _orig=orig, _box=box, **kw):
            _box["n"] += 1
            return await _orig(*a, **kw)

        monkeypatch.setattr(_ir, name, _spy)
        out[name] = box
    return out


def _counts(boxes: dict[str, dict]) -> dict[str, int]:
    return {k: b["n"] for k, b in boxes.items()}


async def test_summary_face_resolves_template_env_and_urls_once(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """摘要 / 预览面:视图里的指纹与跨环境判定共用同一份输入 —— 模板环境
    与地址各只解析一次(此前视图装一遍、指纹再装一遍、跨环境判定第三遍)。"""
    _u2, tid, _uid, cfg_id = await _swap_scene(
        client, plate_mock, "s1sum", accounts=("jira-svc-uat",))
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=_u2)).json()
    conf = {**s["confirmation"], "execConfigId": cfg_id}
    boxes = _spy_every(monkeypatch)
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=_u2, json=conf)
    assert r.status_code == 200, r.text
    # 同环境换用:跨环境判定确实跑了(没有跨环境),不是「没走到所以没查」
    assert r.json()["crossEnvSwap"] is None, r.json()["crossEnvSwap"]
    assert _counts(boxes) == {
        "_template_env": 1, "_alias_urls_of": 1, "_target_identity_of": 1,
        "_slot_bindings_of": 1, "_scheme_identity_of": 1,
        "instance_cred_project_id": 0}


async def test_subscribe_face_resolves_template_env_once(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """确认提交面:指纹与跨环境判定共用同一份输入 —— 模板环境与地址各
    只解析一次(此前指纹装一遍、跨环境判定再装一遍)。"""
    _u2, tid, uid, cfg_id = await _swap_scene(
        client, plate_mock, "s1sub", accounts=("jira-svc-uat",))
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=_u2)).json()
    conf = {**s["confirmation"], "execConfigId": cfg_id}
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=_u2, json=conf)
    assert pv.status_code == 200, pv.text
    boxes = _spy_every(monkeypatch)
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe", headers=_u2,
        json={"confirmation": conf,
              "expectedFingerprint": pv.json()["fingerprint"]})
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid)) is not None
    # 凭证池那一次是确认面自己的回显(缺失凭证角标),只算一次
    assert _counts(boxes) == {
        "_template_env": 1, "_alias_urls_of": 1, "_target_identity_of": 1,
        "_slot_bindings_of": 1, "_scheme_identity_of": 1,
        "instance_cred_project_id": 1}


async def test_dispatch_computes_each_fact_once(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """派发段:一次执行里环境、地址、目标身份、行级绑定、方案身份、凭证池
    各算一次。此前凭证池最多 4 次(硬门、装载、行绑定、DTO 各一次;这个
    布景的数据集首行不带账号列,行绑定那一步不走,是 3 次);方案身份
    2 次 —— 指纹一次、DTO 再一次,中间隔着装载。场景定义在派发段自己
    这一层只解包一次(``_dfp`` 是函数内按名导入的,数得出来;叶子函数
    内部的解包不在此数)。"""
    u2, tid, uid = await _swap_subscription(
        client, plate_mock, "s1dsp", accounts=("jira-svc-uat",))
    boxes = _spy_every(monkeypatch)
    # 只数派发段自己那一层的调用:按调用方的函数名过滤(同一条手动派发
    # 链上还有别的函数按名导入它,不在这一片的范围里)。拆分后(台账
    # §3.136)这一层 = 编排器 + 它的 _ctx_* 助手 —— 层没变,数法跟着名字走
    dfp = {"n": 0}
    _dfp_orig = scenario_store.definition_from_payload
    _dfp_callers = frozenset(("parse_execution_context", "_ctx_scheme_shape"))

    def _dfp_spy(*a, **kw):
        if sys._getframe(1).f_code.co_name in _dfp_callers:
            dfp["n"] += 1
        return _dfp_orig(*a, **kw)

    monkeypatch.setattr(scenario_store, "definition_from_payload", _dfp_spy)
    r = await _manual_run(client, u2, tid, monkeypatch)
    assert await _exec_status(r) == "done"
    sub = await _inst(tid, uid)
    assert sub.state == "idle", f"{sub.state}/{sub.paused_reason}: {sub.last_error}"
    assert _counts(boxes) == {
        "_template_env": 1, "_alias_urls_of": 1, "_target_identity_of": 1,
        "_slot_bindings_of": 1, "_scheme_identity_of": 1,
        "instance_cred_project_id": 1}
    assert dfp["n"] == 1, dfp["n"]


async def test_closeout_recompute_resolves_each_fact_once(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """收口重算:与派发前同一个装袋函数 —— 各事实一次;内容没变时重算
    的指纹等于订阅行里的那一个(存量订阅的指纹字节不变)。"""
    _u2, tid, uid = await _swap_subscription(
        client, plate_mock, "s1clo", accounts=("jira-svc-uat",))
    boxes = _spy_every(monkeypatch)
    async with db_module.SessionLocal() as s:
        sub = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid,
            IntegrationSubscription.holder_id == uid))).scalar_one()
        tpl = await s.get(IntegrationTask, tid)
        fp = await _idp._reconfirm_fingerprint_now(s, sub, tpl)
        assert fp == sub.consent_fingerprint
    assert _counts(boxes) == {
        "_template_env": 1, "_alias_urls_of": 1, "_target_identity_of": 1,
        "_slot_bindings_of": 1, "_scheme_identity_of": 1,
        "instance_cred_project_id": 0}


async def test_inputs_feed_the_given_scheme_payload_to_env_and_fingerprint(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """装袋函数把调用方给的**生效**方案载荷原样交给模板环境解析与指纹,
    不回头读方案行的原始载荷(第十二份评审 P1-01 在派发段的那一类;现在
    摘要、确认提交、收口重算都经这一个函数)。布景不需要真实的账户组合:
    给生效载荷打一个不进指纹的标记键,断言环境解析与指纹拿到的都是这
    同一个对象。"""
    from app.models import ComposerScenario
    from app.services import integration_context as _ic

    _u2, tid, uid = await _swap_subscription(
        client, plate_mock, "s1eff", accounts=("jira-svc-uat",))
    seen: dict[str, list] = {"env": [], "fp": []}
    _env, _fp = _ir._template_env, _ir.consent_fingerprint_of

    async def _spy_env(_db, _scen, payload, *a, **kw):
        seen["env"].append(payload)
        return await _env(_db, _scen, payload, *a, **kw)

    def _spy_fp(_scen_payload, scheme_payload, *a, **kw):
        seen["fp"].append(scheme_payload)
        return _fp(_scen_payload, scheme_payload, *a, **kw)

    monkeypatch.setattr(_ir, "_template_env", _spy_env)
    monkeypatch.setattr(_ir, "consent_fingerprint_of", _spy_fp)
    async with db_module.SessionLocal() as s:
        sub = (await s.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid,
            IntegrationSubscription.holder_id == uid))).scalar_one()
        tpl = await s.get(IntegrationTask, tid)
        scen = (await s.execute(_sel(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        scheme = await _ir._scheme_of_subscription(s, scen, sub)
        scheme_payload, bindings, row_dict, _ = await _ir._exec_shape_of_scheme(
            s, scen, scheme)
        marked = dict(scheme_payload)
        marked["_merged"] = True             # 模拟组合合并多出来的内容
        inputs = await _ic.consent_inputs(
            s, tpl, scen, scheme=scheme, scheme_payload=marked,
            bindings=bindings, row_dict=row_dict,
            confirmation=_ir.confirmation_of_subscription(sub))
        fp = inputs.fingerprint()
    assert len(seen["env"]) == 1 and seen["env"][0] is marked, seen["env"]
    assert len(seen["fp"]) == 1 and seen["fp"][0] is marked, seen["fp"]
    assert inputs.scheme_payload is marked and fp


async def test_consent_inputs_wiring(monkeypatch):
    """装袋的接线图(不连库):六个取数函数各收到调用方给的哪些参数、返回
    值落进 ``ConsentInputs`` 的哪个字段、``fingerprint()`` 把哪些字段交给
    ``consent_fingerprint_of`` —— 逐个按**对象身份**核对。指纹函数自己对
    每组输入都敏感(护栏文件的金标核过十一组),但「输入有没有被接进指纹」
    此前没有用例直接守;现在四个面都经这一个函数,传错、传漏在这里红。"""
    from types import SimpleNamespace

    from app.services import integration_context as _ic

    db, tpl, scheme = object(), object(), object()
    steps = [{"kind": "step",
              "call": {"service": "svc", "method": "GET", "path": "/"}}]
    payload = {"definition": {"steps": steps}}
    scen = SimpleNamespace(payload=payload)
    sp, bindings, row_dict = {"serviceBindings": {}}, {"svc": "alias-b"}, {"c": "1"}
    conf = {"triggerCron": "*/5 * * * *", "schemeUid": "s-1"}
    xblock = {"systems": []}
    sent = {k: object() for k in ("T", "E", "U", "C", "S", "I")}
    got: dict[str, tuple] = {}

    def _stub(name: str, ret):
        async def _f(*a, **kw):
            got[name] = (a, kw)
            return ret

        return _f

    def _stub_sync(name: str, ret):        # consent_fingerprint_of 是同步函数
        def _f(*a, **kw):
            got[name] = (a, kw)
            return ret

        return _f

    for mod, name, key in ((_ir, "_target_identity_of", "T"),
                           (_ir, "_template_env", "E"),
                           (_ir, "_alias_urls_of", "U"),
                           (_ic, "credential_alias_hits", "C"),
                           (_ir, "_slot_bindings_of", "S"),
                           (_ir, "_scheme_identity_of", "I")):
        monkeypatch.setattr(mod, name, _stub(name, sent[key]))
    monkeypatch.setattr(_ir, "consent_fingerprint_of", _stub_sync(
        "consent_fingerprint_of", "fp"))

    inputs = await _ic.consent_inputs(
        db, tpl, scen, scheme=scheme, scheme_payload=sp, bindings=bindings,
        row_dict=row_dict, confirmation=conf, exec_config=xblock)
    assert got["_target_identity_of"] == ((db, tpl, scen), {})
    assert got["_template_env"] == ((db, scen, sp), {})
    assert got["_alias_urls_of"] == ((db, payload, sent["E"]), {})
    assert got["credential_alias_hits"] == ((db, steps, bindings), {})
    assert got["_slot_bindings_of"] == ((db, tpl, scen, sp, row_dict), {})
    assert got["_scheme_identity_of"] == ((db, scheme), {})
    assert inputs.scen_payload is payload and inputs.scheme_payload is sp
    assert inputs.row_dict is row_dict and inputs.confirmation is conf
    assert inputs.exec_config is xblock
    assert (inputs.target_identity, inputs.template_env, inputs.alias_urls,
            inputs.alias_creds, inputs.slot_bindings,
            inputs.scheme_identity) == (
        sent["T"], sent["E"], sent["U"], sent["C"], sent["S"], sent["I"])
    assert inputs.fingerprint() == "fp"
    assert got["consent_fingerprint_of"] == (
        (payload, sp, row_dict, conf["triggerCron"], sent["U"]),
        {"alias_creds": sent["C"], "slot_bindings": sent["S"],
         "scheme_identity": sent["I"], "target_identity": sent["T"],
         "confirmation": conf, "exec_config": xblock,
         # 参与者组块(台账 §3.159 D3):没给 = None,投影不带这个键
         "participants": None})

    # 环境与地址由调用方传入(派发段在原位置解析):不再解析,原样落袋
    got.clear()
    env2, urls2 = object(), object()
    inputs = await _ic.consent_inputs(
        db, tpl, scen, scheme=scheme, scheme_payload=sp, bindings=bindings,
        row_dict=row_dict, confirmation=conf, exec_config=xblock,
        template_env=env2, alias_urls=urls2)
    assert "_template_env" not in got and "_alias_urls_of" not in got
    assert inputs.template_env is env2 and inputs.alias_urls is urls2

    # 确认形态已装载的三个面:各项都取形态自己的,执行配置组块原样带过去
    got.clear()
    shape = SimpleNamespace(scheme=scheme, scheme_payload=sp,
                            bindings=bindings, row_dict=row_dict,
                            confirmation=conf)
    inputs = await _ic.consent_inputs_of_shape(
        db, tpl, scen, shape, exec_config=xblock)
    assert got["_template_env"] == ((db, scen, sp), {})
    assert got["credential_alias_hits"] == ((db, steps, bindings), {})
    assert got["_slot_bindings_of"] == ((db, tpl, scen, sp, row_dict), {})
    assert got["_scheme_identity_of"] == ((db, scheme), {})
    assert inputs.confirmation is conf and inputs.exec_config is xblock

    # 参与者组块原样落袋(声明了参与者的订阅才有):模板环境按映射后的
    # 条目折(台账 §3.159 D4),指纹输入里带的是同一个组块
    got.clear()
    pblock = {"p-x-svc": "entry-b"}
    inputs = await _ic.consent_inputs(
        db, tpl, scen, scheme=scheme, scheme_payload=sp, bindings=bindings,
        row_dict=row_dict, confirmation=conf, exec_config=xblock,
        participants=pblock)
    assert inputs.participants is pblock
    env_kw = got["_template_env"][1]
    assert "p-x-svc" not in env_kw["identity_names"]      # 声明里没有它
    got.clear()
    inputs.fingerprint()
    assert got["consent_fingerprint_of"][1]["participants"] is pblock
