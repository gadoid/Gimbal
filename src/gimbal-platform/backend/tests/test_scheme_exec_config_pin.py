"""运行方案固定执行配置(Q04,第三步第二片;台账 §3.141)—— 批 2 退役。

一次执行用哪份执行配置:批 2(0086)起只剩**请求显式 > 项目默认**两条
(方案固定列 ``exec_config_id`` 已随剥离兼容层剥除);规则只在
``execution_context.resolve_effective_context`` 一处。本文件原覆盖的
固定写面 / 删除闸 / 固定解析四态 / 资产包引用重指随列退役,改为钉「退役
面不再收旧字面」;存留的是与固定无关的解析语义(显式压默认、
``execConfigMode=project_default``、两键同发 422、快照记来源)与
``_body`` 夹具(其他套件引用)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.services import scheme_store
from sqlalchemy import select as _sa_select

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .test_access_tokens import _user_id
from .test_adhoc_run import _personal, _wait_terminal
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _config,
    _deploy,
    _dispatch_error,
    _env,
    _identity,
    _instance,
    _precheck,
    _precheck_item,
    _project_default_config,
    _scenario,
    _scenario_project_id,
    _t21_pair,
)
from .test_run_m1_capabilities import _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

_OPTIONS = {"step_from": None, "step_to": None, "n_runs": 1, "parallel": 1,
            "subscribe": None}


def _body(name: str, **extra) -> dict:
    body = {"name": name, "isDefault": False, "dataSetSelection": [],
            "injectionEntryIds": [], "options": _OPTIONS}
    body.update(extra)
    return body


async def _pin(client, h, sid: str, cfg: int, *, name: str = "固定配置") -> dict:
    """批 2(0086)兼容夹具形:原「新建固定 cfg 的方案」→ 现在只建普通方案
    并回显配置 id(调用方把 cfg 走请求面;固定列已退役)。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body(name))
    assert r.status_code == 201, r.text
    out = r.json()
    out["execConfigId"] = cfg       # 原返回形状保留(调用方读)
    return out


async def _scheme_row(sid: str, scheme_id: str) -> ComposerRunScheme:
    async with db_module.SessionLocal() as s:
        return await scheme_store.get_row(s, sid, scheme_id)


# ── 批 2 退役面:旧固定字面 422 指路 ──────────────────────────────


async def test_pin_fields_retired(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """批 2(0086):``execConfigId`` 不再是方案字段 —— POST/PUT 带字面
    422 ``binding_field_retired`` 指路(绑定写在执行配置行)。"""
    h, sid, _default = await _t21_pair(client, "q04_rt", "sc-q04-rt")
    uid = await _user_id("q04_rt")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])

    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("带固定", execConfigId=cfg))
    assert r.status_code == 422, r.text
    assert "binding_field_retired" in r.text
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("普通方案"))).json()
    r = await client.put(f"/api/scenarios/{sid}/run-schemes/{made['schemeId']}",
                         headers=h, json=_body("普通方案", execConfigId=cfg))
    assert r.status_code == 422, r.text
    assert "binding_field_retired" in r.text


async def test_pinned_config_delete_gate_retired(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """批 2(0086):方案固定删除闸恒 0 —— 配置不再被方案固定,
    删除只剩订阅绑定一道闸。"""
    h, _sid, _default = await _t21_pair(client, "q04_del", "sc-q04-del")
    uid = await _user_id("q04_del")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    r = await client.delete(f"/api/exec-configs/{cfg}", headers=h)
    assert r.status_code == 204, r.text


async def test_release_scheme_pins_retired(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """批 2(0086):``release_scheme_pins`` 恒 0(函数形保留,处置序不变)。"""
    from app.services import exec_config as exec_config_svc

    async with db_module.SessionLocal() as s:
        assert await exec_config_svc.release_scheme_pins(
            s, principal_id=1) == 0
        assert await exec_config_svc.release_scheme_pins(
            s, project_ids=[1]) == 0


async def test_copy_schemes_has_no_pin(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """复制产物无固定(本来恒剥,批 2 起连列都不在)。"""
    h, sid, _default = await _t21_pair(client, "q04_copy", "sc-q04-copy")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("源方案"))).json()
    dst = "sc-q04-copy-dst"
    await _scenario(client, h, dst, ["t21-a"])

    async with db_module.SessionLocal() as s:
        await scheme_store.ensure_default_scheme(s, dst, commit=False)
        mapping = await scheme_store.copy_schemes(s, sid, dst)
        await s.commit()
    copy = await _scheme_row(dst, mapping[made["schemeId"]])
    assert copy.repair_status == "ready"
    assert not hasattr(copy, "exec_config_id")


# ── 存留解析语义(与固定无关)────────────────────────────────────


async def test_request_explicit_overrides_default(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """请求显式选了 → 听请求,来源按那一行的归属层(personal)。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_explicit", "sc-q04-explicit")
    uid = await _user_id("q04_explicit")
    chosen = await _config(uid, [{"service": SVC, "aliases": ["t21-b"]}])

    out = await _precheck(client, h, sid, scheme_id, chosen)
    assert out["execConfigId"] == chosen
    assert out["execConfigSource"] == "personal"
    assert out["notCircled"] == ["t21-a"]
    _, det = await _dispatch_error(
        client, h, _run_payload(scenarioId=sid, schemeId=scheme_id,
                                execConfigId=chosen, dataSetIds=[]))
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t21-a"]


async def test_project_default_mode(client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
                                    monkeypatch):
    """``execConfigMode=project_default`` = 明确跟随项目默认;没有默认行时
    按「无配置」。派发照常可跑,快照记来源。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_mode", "sc-q04-mode")

    # 没有项目默认行:跟项目默认 = 无配置(不圈定,可跑)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "project_default"})
    assert out["execConfigId"] is None
    assert out["execConfigSource"] is None
    assert out["schemeValid"] is True

    cap = await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigMode="project_default"))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert cap
    from app.models.execution import Execution
    async with db_module.SessionLocal() as s:
        cfg_json = (await s.execute(_sa_select(Execution.config_json).where(
            Execution.id == r.json()["executionId"]))).scalar_one()
    assert "execConfigId" not in cfg_json        # 无配置:两键都不带
    assert "execConfigSource" not in cfg_json

    # 有项目默认行(圈了 a、b):来源 project_default、生效行 = 默认行
    default_row = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a", "t21-b"])
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "project_default"})
    assert out["execConfigId"] == default_row
    assert out["execConfigSource"] == "project_default"
    assert out["schemeValid"] is True


async def test_no_explicit_is_project_default(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """不选 = 项目默认行(回传 project_default 与默认行 id);
    没有默认行 = 无配置(两键皆空)。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_none", "sc-q04-none")

    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] is None
    assert out["execConfigSource"] is None
    assert out["schemeValid"] is True

    default_row = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a", "t21-b"])
    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] == default_row
    assert out["execConfigSource"] == "project_default"


async def test_mode_and_id_mutually_exclusive(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """``execConfigMode=project_default`` 与 ``execConfigId`` 同发:预检 /
    派发 / 预览都是 422 exec_config_invalid;预览只收 project_default。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_x", "sc-q04-x")
    uid = await _user_id("q04_x")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    both = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg,
            "execConfigMode": "project_default"}

    r = await client.post("/api/run/precheck", headers=h, json=[both])
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg,
        execConfigMode="project_default"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await client.post("/api/runs/preview", headers=h, json=both)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "auto"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"


async def test_snapshot_records_source(client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
                                       monkeypatch):
    """执行快照 ``config_json`` 记生效行与来源(project_default / personal)。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_snap", "sc-q04-snap")
    uid = await _user_id("q04_snap")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a", "t21-b"]}])

    cap = await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert cap
    from app.models.execution import Execution
    async with db_module.SessionLocal() as s:
        cfg_json = (await s.execute(_sa_select(Execution.config_json).where(
            Execution.id == r.json()["executionId"]))).scalar_one()
    assert cfg_json["execConfigId"] == cfg
    assert cfg_json["execConfigSource"] == "personal"


# ── 令牌面 ───────────────────────────────────────────────────────


async def test_token_precheck_uses_project_default(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """令牌调用方预检:令牌不能带配方,方案不固定时跟项目默认行
    (与令牌派发同一个解析入口)。"""
    from app.models.composer_scenario import ComposerScenario
    from app.models.exec_config import ExecConfig
    from app.schemas.scenario_composer import ScenarioDraft
    from app.services import scenario_store

    from .inbound_fixtures import mk_user

    await mk_user("q04_tok", role="admin")
    uid = await _user_id("q04_tok")
    env = await _env("q04-tok")
    await _identity("q04-tok-ok", env, "q04_tok-ok")
    await _account(uid, env, "q04_tok-ok")
    await _deploy(env)
    await _instance(env)
    h = await _personal(client, "q04_tok", scope_aliases=("q04-tok-ok",),
                        cred_usernames=("q04_tok-ok",))
    sid = "sc-q04-tok"
    async with db_module.SessionLocal() as s:
        await scenario_store.create(
            s, ScenarioDraft.model_validate(_draft(
                sid, steps=[{"kind": "step",
                             "call": {"service": "q04-tok-ok", "method": "GET",
                                      "path": "/x",
                                      "headers": {"Authorization": "${{auth.q04-tok-ok.token}}"}},
                             "request": {"kind": "request", "body": {}},
                             "strategy": []}])),
            owner="q04_tok", owner_id=uid)
        await scheme_store.ensure_default_scheme(s, sid)
        scheme_id = (await s.execute(_sa_select(
            ComposerRunScheme.scheme_id).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True)))).scalar_one()
        pid = (await s.execute(_sa_select(
            ComposerScenario.project_id).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        cfg = ExecConfig(project_id=pid, name="令牌默认", is_default=True,
                         payload={"systems": [{"service": SVC,
                                               "aliases": ["q04-tok-ok"]}]})
        s.add(cfg)
        await s.commit()
        cfg_id = cfg.id

    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert out["execConfigSource"] == "project_default"
    assert out["execConfigId"] == cfg_id
    assert out["schemeValid"] is True
