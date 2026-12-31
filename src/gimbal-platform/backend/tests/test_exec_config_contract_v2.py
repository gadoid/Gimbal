"""新版交互契约 ``execConfigContract = "v2"``(改造计划 S05 的后端一片;台账 §3.195)。

旧规则:未显式选定执行配置时解析到的项目默认行**不自动换用**(只圈定、吃 carry);
显式选同一行才换用。新版交互(跟随项目默认)要与显式选同一行**换用结果相同**,
但「由谁定」仍报 ``project_default``。S05 后端:

* 四个请求面(取数 / 预检 / 生效预览 / 发起)收 ``execConfigContract = "v2"``:
  跟随时解析到的项目默认行按显式语义换用;来源不变;令牌面与集成面不带
  (令牌带了 422),旧调用不带 = 旧规则;别的值 422。
* 预检从实际读取的场景行返回 ``scenarioRevision``;v2 预检另返回服务端签发的
  本次输入凭据 ``inputCredential``(HMAC 签名的 JSON,无状态):用户 / 项目 /
  场景及版本 / 方案及版本 / 选择来源与实际行 / 资源版本 / 凭证池 /
  规范化的临时调整 / 签发时刻。
* v2 发起必带 ``expectedScenarioRevision`` + ``inputCredential``(缺 → 422
  ``precheck_evidence_missing``);凭据签名 / 主体不对 → 422 ``precheck_input_invalid``;
  服务端按**实际派发输入**逐项复核,变了 → 409 ``precheck_input_changed`` 并列
  ``changed``。方案修订 / 资源版本沿用各自的码。

旧客户端不带新字段的行为不变(既有用例钉着);前端接入在 S08。
"""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.exec_config import ExecConfig

from tests.helpers import make_draft as _draft
from tests.helpers import register_and_login
from tests.helpers import wait_until as _wait
from tests.test_access_tokens import _api_token, _gtk, _user_id
from tests.test_exec_config_chain import _last_cfg
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _scenario,
    _scenario_project_id,
    _step,
)
from tests.test_query_face_debug_context import _capture, _query
from tests.test_run_m1_capabilities import _patch_launch_capture, _run_payload
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_exec_config_pin import _body

V2 = {"execConfigContract": "v2"}


async def _scene(client, tag: str) -> dict:
    """用户 + 两个条目 X / Y(各有账户,X 在环境 1、Y 在环境 2)+ 部署 + 登录口
    + 一步直引 X 的场景 + 把服务绑到 X 的默认方案。默认行把 X 换成 Y 时,
    预检的环境与最终账户都会跟着变。"""
    h = await register_and_login(client, tag, "pw123456")
    uid = await _user_id(tag)
    x, y = f"{tag}-x", f"{tag}-y"
    e1, e2 = await _env(f"env-{tag}-1"), await _env(f"env-{tag}-2")
    await _identity(x, e1, x)
    await _identity(y, e2, y)
    await _account(uid, e1, x)
    await _account(uid, e2, y)
    for e in (e1, e2):
        await _deploy(e)
        await _instance(e)
    sid = f"sc-{tag}"
    await _scenario(client, h, sid, [x])
    scheme = await _default_scheme_id(sid)
    r = await client.put(f"/api/scenarios/{sid}/run-schemes/{scheme}", headers=h,
                         json=_body("默认方案", isDefault=True,
                                    serviceBindings={SVC: {"alias": x}}))
    assert r.status_code == 200, r.text
    return {"h": h, "uid": uid, "sid": sid, "scheme": scheme,
            "pid": await _scenario_project_id(sid),
            "e1": e1, "e2": e2, "x": x, "y": y}


def _system(sc: dict, swap: bool) -> dict:
    return {"service": SVC, "aliases": [sc["x"], sc["y"]],
            "bindings": {sc["x"]: sc["y"]} if swap else {}}


async def _default_row(pid: int, sc: dict, *, swap: bool = True,
                       name: str = "北京") -> int:
    """项目默认行(圈定 X、Y;``swap`` = 带 X → Y 的换用)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(project_id=pid, name=name, is_default=True,
                         payload={"systems": [_system(sc, swap)]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _switch_default(pid: int, sc: dict, *, swap: bool) -> int:
    """管理员切项目默认:旧行取消默认,新行成为默认(同一事务)。"""
    async with db_module.SessionLocal() as s:
        for row in (await s.execute(sa.select(ExecConfig).where(
                ExecConfig.project_id == pid,
                ExecConfig.is_default.is_(True)))).scalars().all():
            row.is_default = False
        await s.flush()
        cfg = ExecConfig(project_id=pid, name="上海", is_default=True,
                         payload={"systems": [_system(sc, swap)]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _precheck(client, sc: dict, **extra) -> dict:
    return await _precheck_item(client, sc["h"], {
        "scenarioId": sc["sid"], "schemeId": "default", **extra})


async def _preview(client, sc: dict, **extra):
    return await client.post("/api/runs/preview", headers=sc["h"], json={
        "scenarioId": sc["sid"], "schemeId": sc["scheme"], **extra})


async def _post(client, sc: dict, **extra):
    """页面路径的发起:方案的服务绑定由客户端展平进请求(派发只认请求)。"""
    return await client.post("/api/runs", headers=sc["h"], json=_run_payload(
        scenarioId=sc["sid"], schemeId=sc["scheme"], dataSetIds=[],
        serviceBindings={SVC: {"alias": sc["x"]}}, **extra))


async def _launch(client, sc: dict, monkeypatch, **extra) -> tuple[int, dict, list]:
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await _post(client, sc, **extra)
    if r.status_code == 201:
        await _wait(lambda: len(cases) >= 1)
    return r.status_code, (r.json().get("detail") if r.status_code != 201
                           else r.json()), cases


def _launched_user(cases: list[dict]) -> str:
    users = cases[0]["config"]["users"]
    assert len(users) == 1
    return next(iter(users.values()))["username"]


async def _touch_scenario(client, sc: dict) -> None:
    """改一步的路径再整稿保存 —— 场景内容变了,行上的 revision 由触发器 +1。"""
    step = _step(sc["x"])
    step["call"]["path"] = "/touched"
    r = await client.put(f"/api/scenarios/{sc['sid']}", headers=sc["h"],
                         json=_draft(sc["sid"], steps=[step]))
    assert r.status_code == 200, r.text


async def _executions() -> int:
    from app.models import Execution

    async with db_module.SessionLocal() as s:
        return len((await s.execute(sa.select(Execution))).scalars().all())


def _claims(token: str) -> dict:
    pad = "=" * (-len(token.split(".")[0]) % 4)
    return json.loads(base64.urlsafe_b64decode(token.split(".")[0] + pad))


# ── 换用:跟随 = 显式选同一行 ───────────────────────────────────


async def test_v2_follow_applies_the_default_row_swap_on_all_four_faces(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 形参沿用夹具名
    """同一默认行带 X → Y 的换用(批 1 统一口径):跟随与显式对同一行跑出
    同一个答案(Y、环境 2),来源分别报 project_default / project;v2 标记
    只差证据链(不带 = 不签发 inputCredential)。取数、预检、生效预览、
    发起四面同一个答案。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s05swap")
    row = await _default_row(sc["pid"], sc)

    # 批 1:不带标记也换用(与显式同答案)—— 换用语义不再随标记分叉
    legacy = await _precheck(client, sc)
    assert (legacy["envContext"]["environmentId"], legacy["execConfigSource"]) == (
        sc["e2"], "project_default")
    follow = await _precheck(client, sc, **V2)
    assert (follow["envContext"]["environmentId"], follow["execConfigSource"]) == (
        sc["e2"], "project_default")
    assert follow["execConfigId"] == row and follow["schemeValid"] is True
    explicit = await _precheck(client, sc, execConfigId=row, **V2)
    assert explicit["envContext"]["environmentId"] == sc["e2"]
    assert explicit["execConfigSource"] == "project"

    calls = _capture(monkeypatch)
    assert await _query(client, sc["h"], sc["sid"], **V2) == (200, None)
    assert calls[-1]["alias"] == sc["y"]
    # 批 1:不带标记取数同样换用(最终身份 Y)
    assert await _query(client, sc["h"], sc["sid"]) == (200, None)
    assert calls[-1]["alias"] == sc["y"]

    r = await _preview(client, sc, **V2)
    assert r.status_code == 200, r.text
    assert {v["username"] for v in r.json()["auths"].values()} == {sc["y"]}
    r = await _preview(client, sc)
    assert r.status_code == 200, r.text
    assert {v["username"] for v in r.json()["auths"].values()} == {sc["y"]}

    ev = await _precheck(client, sc, **V2)
    status, body, cases = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=ev["scenarioRevision"],
        inputCredential=ev["inputCredential"], **V2)
    assert status == 201, body
    assert _launched_user(cases) == sc["y"]
    assert (await _last_cfg())["execConfigSource"] == "project_default"
    status, body, cases = await _launch(client, sc, monkeypatch)
    assert status == 201, body
    assert _launched_user(cases) == sc["y"]     # 批 1:不带标记也换用


async def test_v2_admin_switching_default_moves_followers_not_explicit(
        client, plate_mock: PlateMock):  # noqa: F811
    """管理员把默认从「换用的北京」切成「不换用的上海」:跟随者(v2、不选)
    下一次解析就是上海;显式选北京的仍是北京。批 1 起跟随与显式的换用
    语义相同 —— 差异只来自「默认行换了哪一行」,不再来自「跟不跟随」。"""
    sc = await _scene(client, "s05switch")
    beijing = await _default_row(sc["pid"], sc)
    assert (await _precheck(client, sc, **V2))["envContext"]["environmentId"] == sc["e2"]
    shanghai = await _switch_default(sc["pid"], sc, swap=False)

    follower = await _precheck(client, sc, **V2)
    assert follower["execConfigId"] == shanghai
    assert follower["envContext"]["environmentId"] == sc["e1"]
    assert follower["execConfigSource"] == "project_default"
    pinned = await _precheck(client, sc, execConfigId=beijing, **V2)
    assert pinned["execConfigId"] == beijing
    assert pinned["envContext"]["environmentId"] == sc["e2"]
    assert (await _precheck(client, sc))["envContext"]["environmentId"] == sc["e1"]


async def test_v2_personal_rows_swap_as_before_and_no_default_is_no_config(
        client, plate_mock: PlateMock):  # noqa: F811
    """v2 显式选个人行:换用照旧、来源 personal;项目没有默认行时 v2 跟随 =
    没有配置(不换用、来源空);显式选已删的行照旧 execConfigError。"""
    sc = await _scene(client, "s05personal")
    async with db_module.SessionLocal() as s:
        mine = ExecConfig(principal_id=sc["uid"], name="我的",
                          payload={"systems": [_system(sc, True)]})
        s.add(mine)
        await s.commit()
        mine_id = mine.id
    personal = await _precheck(client, sc, execConfigId=mine_id, **V2)
    assert personal["execConfigSource"] == "personal"
    assert personal["envContext"]["environmentId"] == sc["e2"]

    none = await _precheck(client, sc, **V2)
    assert none["execConfigId"] is None and none["execConfigSource"] is None
    assert none["envContext"]["environmentId"] == sc["e1"]
    assert none["schemeValid"] is True

    gone = await _precheck(client, sc, execConfigId=999999, **V2)
    assert gone["schemeValid"] is False
    assert gone["execConfigError"]["code"] == "exec_config_not_found"


async def test_v2_marker_is_validated_and_stays_off_the_token_faces(
        client, plate_mock: PlateMock):  # noqa: F811
    """标记只认 "v2":别的值四面 422(取数 / 预览带码 exec_config_invalid,
    预检 / 发起是模型校验的 422);与 execConfigMode 并用不冲突;令牌面带了
    就拒(真令牌打预检 / 生效预览 / 发起三处,与凭证来源同码;证据两样同样
    只给 JWT 面);不带标记的令牌预检照旧、不签发凭据。"""
    from app.routers import run_precheck as rp
    from app.routers import runs
    from app.schemas.scenario_composer import RunRequest

    sc = await _scene(client, "s05marker")
    await _default_row(sc["pid"], sc)
    r = await client.post("/api/run/precheck", headers=sc["h"], json=[{
        "scenarioId": sc["sid"], "schemeId": "default",
        "execConfigContract": "v3"}])
    assert r.status_code == 422 and "execConfigContract" in r.text, r.text
    r = await _preview(client, sc, execConfigContract="v3")
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    assert (await _query(client, sc["h"], sc["sid"], execConfigContract="v3"))[0] == 422
    r = await _post(client, sc, execConfigContract="v3")
    assert r.status_code == 422 and "execConfigContract" in r.text, r.text

    both = await _precheck(client, sc, execConfigMode="project_default", **V2)
    assert both["envContext"]["environmentId"] == sc["e2"]
    assert both["execConfigSource"] == "project_default"

    # 令牌面:发起与预检的禁带清单都认它(证据两样同样只给 JWT 面)
    body = RunRequest.model_validate(_run_payload(
        scenarioId=sc["sid"], dataSetIds=[], **V2))
    with pytest.raises(runs.HTTPException) as e:
        runs._reject_inbound_recipe(body)
    assert e.value.status_code == 422
    assert "execConfigContract" in e.value.detail["fields"]
    pair = RunRequest.model_validate(_run_payload(
        scenarioId=sc["sid"], dataSetIds=[], expectedScenarioRevision=0,
        inputCredential="x.y"))
    with pytest.raises(runs.HTTPException) as e:
        runs._reject_inbound_recipe(pair)
    assert sorted(e.value.detail["fields"]) == [
        "expectedScenarioRevision", "inputCredential"]
    item = rp.PrecheckItem.model_validate({
        "scenarioId": sc["sid"], "schemeId": "default", **V2})
    assert [label for attr, label in rp._INBOUND_CONTEXT_FIELDS
            if getattr(item, attr) is not None] == ["execConfigContract"]

    # 真令牌面:预检 / 生效预览 / 发起三处都拒,同码同形(不带标记照旧 200)
    tok = await _api_token(client, sc["h"], {
        "kind": "personal", "name": "s05", "ttlDays": 30,
        "scope": {"aliases": [sc["x"]], "authIds": []}})
    ht = _gtk(tok["token"])
    refused = (422, "inbound_field_not_allowed", ["execConfigContract"])
    r = await client.post("/api/run/precheck", headers=ht, json=[{
        "scenarioId": sc["sid"], "schemeId": "default", **V2}])
    assert (r.status_code, r.json()["detail"]["code"],
            r.json()["detail"]["fields"]) == refused, r.text
    r = await client.post("/api/runs/preview", headers=ht, json={
        "scenarioId": sc["sid"], "schemeId": sc["scheme"], **V2})
    assert (r.status_code, r.json()["detail"]["code"],
            r.json()["detail"]["fields"]) == refused, r.text
    r = await client.post("/api/runs", headers=ht, json=_run_payload(
        scenarioId=sc["sid"], dataSetIds=[], **V2))
    assert (r.status_code, r.json()["detail"]["code"],
            r.json()["detail"]["fields"]) == refused, r.text
    r = await client.post("/api/run/precheck", headers=ht, json=[{
        "scenarioId": sc["sid"], "schemeId": "default"}])
    assert r.status_code == 200, r.text
    assert r.json()[0]["inputCredential"] is None


# ── 场景版本与输入凭据 ──────────────────────────────────────────


async def test_precheck_reports_the_scenario_revision_it_read(
        client, plate_mock: PlateMock):  # noqa: F811
    """预检回传实际读取的场景行版本(初值 0);改了场景再预检就是新版本。
    旧调用不签发凭据。"""
    sc = await _scene(client, "s05rev")
    first = await _precheck(client, sc)
    assert first["scenarioRevision"] == 0
    assert first["inputCredential"] is None
    await _touch_scenario(client, sc)
    again = await _precheck(client, sc, **V2)
    assert again["scenarioRevision"] == 1


async def test_v2_launch_requires_the_precheck_evidence(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """v2 发起缺证据 → 422 precheck_evidence_missing 点名缺哪样;不带标记的
    旧发起不要求;v2 不配临时调用(422 exec_config_invalid)。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s05evidence")
    r = await _post(client, sc, **V2)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "precheck_evidence_missing"
    assert r.json()["detail"]["missing"] == [
        "expectedScenarioRevision", "inputCredential"]
    out = await _precheck(client, sc, **V2)
    r = await _post(client, sc, expectedScenarioRevision=out["scenarioRevision"], **V2)
    assert r.status_code == 422 and r.json()["detail"]["missing"] == ["inputCredential"]
    r = await _post(client, sc, inputCredential=out["inputCredential"], **V2)
    assert r.status_code == 422
    assert r.json()["detail"]["missing"] == ["expectedScenarioRevision"]

    r = await client.post("/api/runs", headers=sc["h"], json={
        "steps": [{"endpoint": "/x", "service": SVC}], **V2})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "exec_config_invalid"
    # 旧发起:两样都不带照旧
    status, body, _cases = await _launch(client, sc, monkeypatch)
    assert status == 201, body


async def test_v2_input_credential_round_trip_and_tampering(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """v2 预检签发的凭据原样带回 → 发起 201,用的是换用后的账户;凭据是
    两段 base64url、载荷里没有账户 / 凭证;改了载荷或签名 → 422
    precheck_input_invalid;别的用户的凭据同样拒;都不建执行。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s05cred")
    await _default_row(sc["pid"], sc)
    out = await _precheck(client, sc, **V2)
    token = out["inputCredential"]
    assert isinstance(token, str) and token.count(".") == 1
    payload = _claims(token)
    for leak in (sc["x"], sc["y"], "password", "username"):
        assert leak not in json.dumps(payload), leak
    assert payload["configRow"] == out["execConfigId"]
    assert payload["source"] == "project_default"
    assert payload["scnRev"] == out["scenarioRevision"] == 0

    status, body, cases = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=out["scenarioRevision"],
        inputCredential=token, **V2)
    assert status == 201, body
    assert _launched_user(cases) == sc["y"]

    head, sig = token.split(".")
    forged = {**payload, "configRow": 999999}
    edited = base64.urlsafe_b64encode(json.dumps(
        forged, sort_keys=True, separators=(",", ":")).encode()
    ).rstrip(b"=").decode() + "." + sig
    other_sig = "A" * len(sig) if sig[0] != "A" else "B" * len(sig)
    before = await _executions()
    for bad in (edited, head + "." + other_sig, "not-a-token", head):
        status, body, _ = await _launch(
            client, sc, monkeypatch, expectedScenarioRevision=out["scenarioRevision"],
            inputCredential=bad, **V2)
        assert (status, body["code"]) == (422, "precheck_input_invalid"), bad
    assert await _executions() == before

    other = await _scene(client, "s05credb")
    r = await _post(client, other, expectedScenarioRevision=0, inputCredential=token, **V2)
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "precheck_input_invalid")


async def test_v2_launch_after_the_input_changed_is_409_naming_the_change(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """预检之后:改了场景 → scenarioRevision;管理员切了默认 → configRow +
    resourceVersion。每一种都 409 precheck_input_changed 并列 changed、不建
    执行;重新预检拿到新凭据又能发起。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s05changed")
    await _default_row(sc["pid"], sc)
    out = await _precheck(client, sc, **V2)
    ev = {"expectedScenarioRevision": out["scenarioRevision"],
          "inputCredential": out["inputCredential"], **V2}

    await _touch_scenario(client, sc)
    r = await _post(client, sc, **ev)
    assert r.status_code == 409, r.text
    assert (r.json()["detail"]["code"], r.json()["detail"]["changed"]) == (
        "precheck_input_changed", ["scenarioRevision"])

    fresh = await _precheck(client, sc, **V2)
    assert (fresh["scenarioRevision"], fresh["inputCredential"] != out["inputCredential"]) == (
        1, True)
    # 请求声明的场景版本单独落后:同样点名(凭据是新的也没用)
    r = await _post(client, sc, **{**ev, "expectedScenarioRevision": 0,
                                   "inputCredential": fresh["inputCredential"]})
    assert r.status_code == 409 and r.json()["detail"]["changed"] == ["scenarioRevision"]
    assert await _executions() == 0

    status, body, cases = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=1,
        inputCredential=fresh["inputCredential"], **V2)
    assert status == 201, body
    assert _launched_user(cases) == sc["y"]

    await _switch_default(sc["pid"], sc, swap=False)
    later = await _precheck(client, sc, **V2)
    assert later["envContext"]["environmentId"] == sc["e1"]
    r = await _post(client, sc, expectedScenarioRevision=1,
                    inputCredential=fresh["inputCredential"], **V2)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["changed"] == ["configRow", "resourceVersion"]
    status, body, cases = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=1,
        inputCredential=later["inputCredential"], **V2)
    assert status == 201, body
    assert _launched_user(cases) == sc["x"]


# ── 纯函数面 ─────────────────────────────────────────────────────


def test_input_credential_is_stateless_and_bound_to_the_subject():
    """签发 / 复核 / 篡改检测;主体或场景对不上按无效凭据拒;不读库。"""
    from app.services import precheck_input as pi

    issued = pi.issue(user_id=7, project_id=3, scenario_id="sc-1", scenario_revision=2,
                      scheme=None, config_row=11, source="project_default",
                      resource_version="11.3/-", pool=None, overrides=[], now=1000)
    claims = pi.verify(issued, user_id=7, scenario_id="sc-1")
    assert (claims["scnRev"], claims["configRow"], claims["iat"]) == (2, 11, 1000)
    assert claims["scheme"] is None and claims["ov"] == []
    assert set(claims) == {"uid", "pid", "scn", "scnRev", "scheme", "configRow",
                           "source", "rv", "pool", "ov", "iat", "schemeBatch"}
    assert claims["schemeBatch"] is False
    # 旧版签名有效，但无法证明是单条还是批量。升级后要求重新预检。
    old = pi._canonical({k: v for k, v in claims.items() if k != "schemeBatch"})
    with pytest.raises(pi.InputCredentialInvalid):
        pi.verify(f"{pi._b64(old)}.{pi._sign(old)}", user_id=7, scenario_id="sc-1")
    for uid, scn in ((8, "sc-1"), (7, "sc-2")):
        with pytest.raises(pi.InputCredentialInvalid):
            pi.verify(issued, user_id=uid, scenario_id=scn)
    with pytest.raises(pi.InputCredentialInvalid):
        pi.verify(issued[:-2] + "zz", user_id=7, scenario_id="sc-1")
    for junk in ("not-a-token", issued.split(".")[0], "", issued + ".x", 12345):
        with pytest.raises(pi.InputCredentialInvalid):
            pi.verify(junk, user_id=7, scenario_id="sc-1")
    # 签名对、但载荷缺复核要读的键(残缺 / 另一种版本的载荷):同样不收,
    # 不让复核去读不存在的键
    body = pi._canonical({"uid": 7, "pid": 3, "scn": "sc-1", "scnRev": 2})
    truncated = f"{pi._b64(body)}.{pi._sign(body)}"
    with pytest.raises(pi.InputCredentialInvalid):
        pi.verify(truncated, user_id=7, scenario_id="sc-1")

    # 规范化:临时调整按 (key, service, identity) 排序去重后进凭据,展示字段不进
    def _issue(overrides: list[dict]) -> str:
        return pi.issue(user_id=7, project_id=3, scenario_id="sc-1",
                        scenario_revision=2, scheme=None, config_row=None,
                        source=None, resource_version="-/-", pool=None,
                        overrides=overrides, now=1000)

    a = _issue([{"key": "b", "service": "s", "identity": "i", "display": "x"},
                {"key": "a", "service": "s", "identity": "j"}])
    b = _issue([{"key": "a", "service": "s", "identity": "j"},
                {"key": "b", "service": "s", "identity": "i", "label": "y"}])
    assert a == b
    assert pi.verify(a, user_id=7, scenario_id="sc-1")["ov"] == [
        ["a", "s", "j"], ["b", "s", "i"]]


def test_input_diff_names_each_changed_input():
    """逐项复核:哪一样变了点名哪一样,次序固定;全没变 = 空清单。"""
    from app.services import precheck_input as pi

    same = {"scenario_revision": 3, "scheme": None, "config_row": 11,
             "source": "project_default", "resource_version": "11.1/-",
             "pool": None, "overrides": []}
    claims = pi.verify(pi.issue(
        user_id=7, project_id=3, scenario_id="sc-1", **same, now=1000),
        user_id=7, scenario_id="sc-1")
    assert pi.diff(claims, expected_scenario_revision=3, **same) == []
    scheme = SimpleNamespace(scheme_id="s1", scheme_uid="u1", revision=2)
    override = [{"key": "k", "service": "s", "identity": "i"}]
    cases = [
        ({"expected_scenario_revision": 2}, ["scenarioRevision"]),
        ({"scenario_revision": 4}, ["scenarioRevision"]),
        ({"scheme": scheme}, ["schemeRevision"]),
        ({"config_row": 12}, ["configRow"]),
        ({"source": "project"}, ["configRow"]),
        ({"resource_version": "11.2/-"}, ["resourceVersion"]),
        ({"pool": 5}, ["pool"]),
        ({"overrides": override}, ["overrides"]),
    ]
    for change, want in cases:
        assert pi.diff(claims, **{"expected_scenario_revision": 3, **same, **change}) == want
    everything = pi.diff(claims, **{"expected_scenario_revision": 2, **same,
                                    "scenario_revision": 4, "scheme": scheme,
                                    "source": "project", "resource_version": "x",
                                    "pool": 5, "overrides": override})
    assert everything == ["scenarioRevision", "schemeRevision", "configRow",
                          "resourceVersion", "pool", "overrides"]
    # 方案实体与修订进凭据;raw / 无方案 = None
    held = pi.verify(pi.issue(
        user_id=7, project_id=3, scenario_id="sc-1", scenario_revision=3,
        scheme=scheme, config_row=None, source=None, resource_version="-/-",
        pool=None, overrides=[], now=1000), user_id=7, scenario_id="sc-1")
    assert held["scheme"] == {"id": "s1", "uid": "u1", "rev": 2}
    assert pi.diff(held, expected_scenario_revision=3, scenario_revision=3,
                   scheme=scheme, config_row=None, source=None,
                   resource_version="-/-", pool=None, overrides=[]) == []
    assert pi.diff(held, expected_scenario_revision=3, scenario_revision=3,
                   scheme=None, config_row=None, source=None,
                   resource_version="-/-", pool=None, overrides=[]) == ["schemeRevision"]
