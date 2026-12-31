"""新入口按项目的开放状态与关闭闸(改造计划 S15;台账 §3.206)。

发布计划要「按项目开放、按入口关闭」三个新入口:新工作选择(新版交互契约
v2)、同场景多方案的批量发起、新方案编辑(新界面 + 新编辑命令 PATCH)。此前
v2 与批量是前端的编译期常量、新方案编辑没有开关,部署后要么全开要么全关。

本片起三张「已开放的项目」清单在后端配置(``EXEC_CONTRACT_V2_PROJECTS`` /
``EXEC_CONTRACT_BATCH_PROJECTS`` / ``EXEC_CONTRACT_EDIT_PROJECTS``;``*`` = 全部,
空 = 都不开),读面 ``GET /projects/{id}/context`` 的 ``entries`` 给前端,**关着
= 后端 403 ``exec_contract_not_open``(点名 entry),不悄悄退回旧规则**。旧客户端
/ 令牌面 / 集成面 / 场景集从不带新标记,不受清单影响。

conftest 把测试环境的 v2 与批量清单缺省设成 ``*``(既有 v2 用例写的都是「开着
时」的行为);这里的用例按需显式改清单。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.core.config import parse_project_list, settings
from app.models import AuthAccount
from app.services import entry_flags

from tests.helpers import register_and_login
from tests.test_exec_config_contract_v2 import (
    V2,
    _default_row,
    _launch,
    _launched_user,
    _precheck,
    _preview,
    _scene,
)
from tests.test_precheck_dispatch_consistency import SVC, _identity
from tests.test_query_face_debug_context import _capture, _query
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_edit_command import _DS, _OPTS, _ev, _url
from tests.test_scheme_exec_config_pin import _body


def _lists(monkeypatch, *, v2: str = "*", batch: str = "*", edit: str = "*") -> None:
    """三张清单一次给全(省得用例之间互相漏改)。"""
    monkeypatch.setattr(settings, "EXEC_CONTRACT_V2_PROJECTS", v2)
    monkeypatch.setattr(settings, "EXEC_CONTRACT_BATCH_PROJECTS", batch)
    monkeypatch.setattr(settings, "EXEC_CONTRACT_EDIT_PROJECTS", edit)


def _closed(r) -> dict:
    assert r.status_code == 403, r.text
    d = r.json()["detail"]
    assert d["code"] == "exec_contract_not_open" and d["message"]
    return d


# ── 清单的写法 ─────────────────────────────────────────────────


def test_project_list_parsing():
    assert parse_project_list("") == set()
    assert parse_project_list(" 7 ") == {7}
    assert parse_project_list("7, 12,15,,") == {7, 12, 15}
    assert parse_project_list("*") is None            # 全部
    assert parse_project_list("7,*") is None
    for bad in ("all", "p7", "-1", "0", "7;8", "北京"):
        with pytest.raises(ValueError):
            parse_project_list(bad)


def test_settings_reject_malformed_lists_at_startup():
    """写错的清单起服就拒(与 REGISTRY_ONLY_* 用 Literal 同理),不留到运行期
    才发现「以为开了、其实没开」。"""
    from app.core.config import Settings
    from pydantic import ValidationError

    with pytest.raises((ValidationError, ValueError)):
        Settings(_env_file=None, EXEC_CONTRACT_V2_PROJECTS="7,all")
    ok = Settings(_env_file=None, EXEC_CONTRACT_V2_PROJECTS="7, 8",
                  EXEC_CONTRACT_EDIT_PROJECTS="")
    assert ok.EXEC_CONTRACT_V2_PROJECTS == "7, 8"


def test_entries_follow_lists_and_batch_requires_v2(monkeypatch):
    _lists(monkeypatch, v2="7", batch="7, 8", edit="")
    assert entry_flags.entries_of(7) == {
        "contractV2": True, "schemeBatch": True, "schemeEdit": False}
    # 8 在批量清单里但不在 v2 清单:批量要求 v2,一并算关
    assert entry_flags.entries_of(8) == {
        "contractV2": False, "schemeBatch": False, "schemeEdit": False}
    assert entry_flags.entries_of(9) == {
        "contractV2": False, "schemeBatch": False, "schemeEdit": False}
    # 没有项目的调用面(私有 / 匿名)只认 *
    assert entry_flags.entries_of(None)["contractV2"] is False
    _lists(monkeypatch)
    assert entry_flags.entries_of(9) == {
        "contractV2": True, "schemeBatch": True, "schemeEdit": True}
    assert entry_flags.entries_of(None)["contractV2"] is True
    # 部署缺省(v2 / 批量关、编辑全开)
    _lists(monkeypatch, v2="", batch="", edit="*")
    assert entry_flags.entries_of(7) == {
        "contractV2": False, "schemeBatch": False, "schemeEdit": True}


async def test_context_read_face_reports_entries(client, monkeypatch):
    h = await register_and_login(client, "s15ctx", "pw123456")
    from tests.helpers import mk_normal_project

    pid = await mk_normal_project("s15-team", {"s15ctx": "admin"})
    path = f"/api/projects/{pid}/context"

    async def ctx() -> dict:
        r = await client.get(path, headers=h)
        assert r.status_code == 200, r.text
        return r.json()["entries"]

    _lists(monkeypatch, v2="", batch="*", edit="*")
    assert await ctx() == {"contractV2": False, "schemeBatch": False, "schemeEdit": True}
    _lists(monkeypatch, v2=str(pid), batch="*", edit="")
    assert await ctx() == {"contractV2": True, "schemeBatch": True, "schemeEdit": False}
    _lists(monkeypatch, v2=f"{pid + 1000}", batch=str(pid), edit="*")
    assert await ctx() == {"contractV2": False, "schemeBatch": False, "schemeEdit": True}


async def test_scenario_options_carry_the_project_id(client, plate_mock: PlateMock):  # noqa: F811
    """执行器入队只拿得到场景号:选择器清单(``?fields=options``)自此带所属项目
    (改造计划 S15),前端按它取那个项目的新入口开放状态。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s15opts")
    r = await client.get("/api/scenarios", headers=sc["h"],
                         params={"fields": "options", "pageSize": 200})
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["items"] if x["scenarioId"] == sc["sid"])
    assert row["projectId"] == sc["pid"]
    assert {"scenarioId", "name", "visibility", "owner"} <= set(row)


# ── 关闭 = 后端拒,不悄悄退回旧规则 ───────────────────────────────


async def test_closed_v2_is_rejected_on_all_four_faces(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 形参沿用夹具名
    """本项目 v2 没开:取数 / 预检 / 生效预览 / 发起带标记都 403 点名
        contract_v2;同一场景不带标记照旧可跑(批 1 起不带标记也换用成 Y
        —— 换用语义已统一,闸只管 v2 的证据链请求面);把项目加进清单后
        同一个 v2 请求照常 —— 开关是按项目的,不是改语义。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s15closed")
    await _default_row(sc["pid"], sc)
    # 开着时预检过、拿到了证据(关入口那一刻还开着的页面就是这种状态)
    ev = await _precheck(client, sc, **V2)
    assert ev["schemeValid"] and ev["inputCredential"]
    calls = _capture(monkeypatch)                  # 取数面的实际外呼(看最终身份)
    _lists(monkeypatch, v2="", batch="*")

    r = await client.post("/api/run/precheck", headers=sc["h"], json=[{
        "scenarioId": sc["sid"], "schemeId": "default", **V2}])
    assert _closed(r)["entry"] == "contract_v2"
    assert _closed(await _preview(client, sc, **V2))["entry"] == "contract_v2"
    status_q, detail = await _query(client, sc["h"], sc["sid"], **V2)
    assert status_q == 403 and detail["entry"] == "contract_v2" and detail["code"] == "exec_contract_not_open"
    status, body, _ = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=ev["scenarioRevision"],
        inputCredential=ev["inputCredential"], **V2)
    assert status == 403 and body["entry"] == "contract_v2"

    legacy = await _precheck(client, sc)
    # 批 1(统一换用语义):不带标记也换用(环境 2 / Y),「由谁定」仍
    # project_default —— 入口闸只管 v2 请求面(证据链),不再分管换用
    assert (legacy["envContext"]["environmentId"], legacy["execConfigSource"]) == (
        sc["e2"], "project_default")
    assert await _query(client, sc["h"], sc["sid"]) == (200, None)
    assert calls[-1]["alias"] == sc["y"]           # 批 1:跟随时换用成 Y(与显式同)

    _lists(monkeypatch, v2=str(sc["pid"]), batch="*")
    follow = await _precheck(client, sc, **V2)
    assert follow["envContext"]["environmentId"] == sc["e2"] and follow["schemeValid"]
    r = await _preview(client, sc, **V2)
    assert r.status_code == 200 and {v["username"] for v in r.json()["auths"].values()} == {sc["y"]}
    assert await _query(client, sc["h"], sc["sid"], **V2) == (200, None)
    assert calls[-1]["alias"] == sc["y"]           # 开了之后:跟随时换用成 Y
    status, body, cases = await _launch(
        client, sc, monkeypatch, expectedScenarioRevision=follow["scenarioRevision"],
        inputCredential=follow["inputCredential"], **V2)
    assert status == 201, body
    assert _launched_user(cases) == sc["y"]


async def test_other_project_stays_closed_while_one_is_open(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """按项目:给项目甲开 v2,项目乙(另一个用户、另一个场景)带标记照旧 403。"""
    plate_mock.behaviour = "echo"
    a = await _scene(client, "s15open")
    b = await _scene(client, "s15shut")
    assert a["pid"] != b["pid"]
    _lists(monkeypatch, v2=str(a["pid"]), batch="")
    assert (await _precheck(client, a, **V2))["schemeValid"] is True
    assert _closed(await _precheck_raw(client, b))["entry"] == "contract_v2"


async def _precheck_raw(client, sc):
    return await client.post("/api/run/precheck", headers=sc["h"], json=[{
        "scenarioId": sc["sid"], "schemeId": "default", **V2}])


async def test_batch_precheck_requires_the_batch_entry(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 形参沿用夹具名
    """v2 开着、批量没开:``schemeBatch: true`` 的预检 403 点名 scheme_batch;
    同一方案不带 schemeBatch 的 v2 预检照常(单方案运行不受影响);批量开了
    才给 batchFacts。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s15batch")
    sid, h = sc["sid"], sc["h"]
    await _default_row(sc["pid"], sc)
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("多方案一"))
    assert r.status_code == 201, r.text
    s = r.json()
    item = {"scenarioId": sid, "schemeId": s["schemeId"], "schemeBatch": True,
            "expectedSchemeUid": s["schemeUid"], "expectedRevision": s["revision"],
            **V2, "credentialSource": "personal"}
    single = {k: v for k, v in item.items() if k != "schemeBatch"}

    _lists(monkeypatch, v2="*", batch="")
    assert _closed(await client.post("/api/run/precheck", headers=h, json=[item]))[
        "entry"] == "scheme_batch"
    r = await client.post("/api/run/precheck", headers=h, json=[single])
    assert r.status_code == 200 and r.json()[0]["schemeValid"] is True

    _lists(monkeypatch, v2="*", batch=str(sc["pid"]))
    r = await client.post("/api/run/precheck", headers=h, json=[item])
    assert r.status_code == 200, r.text
    assert r.json()[0]["batchFacts"]["totalRuns"] == 1


async def test_patch_requires_the_edit_entry_while_put_is_unaffected(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """新方案编辑关着:PATCH 403 点名 scheme_edit、方案原样不动;整稿 PUT 与
    另存(POST)照旧 —— 回退到旧编辑是可用的;开了 PATCH 才过。"""
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s15edit")
    sid, h = sc["sid"], sc["h"]
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("原样"))
    made = r.json()
    url = _url(sid, made["schemeId"])
    _lists(monkeypatch, v2="", batch="", edit="")
    d = _closed(await client.patch(url, headers=h, json={
        **_ev(made), "name": "不该生效"}))
    assert d["entry"] == "scheme_edit"
    r = await client.get(f"/api/scenarios/{sid}/run-schemes", headers=h)
    assert next(x for x in r.json() if x["schemeId"] == made["schemeId"])["name"] == "原样"
    r = await client.put(url, headers=h, json=_body("整稿改名"))
    assert r.status_code == 200 and r.json()["name"] == "整稿改名"
    assert (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("另存"))).status_code == 201

    _lists(monkeypatch, edit=str(sc["pid"]))
    r = await client.patch(url, headers=h, json={
        **_ev(r.json()), "name": "新编辑", "dataSetSelection": _DS, "options": _OPTS})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "新编辑" and r.json()["dataSetSelection"] == _DS


async def test_token_faces_never_hit_the_entry_gate(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """令牌面不带新标记(S14 对照过的旧入口):三张清单全关也不影响令牌标准
    预检与发起(按令牌范围、旧规则);令牌带了标记照旧 422(既有口径),不是
    403 —— 入口闸只管 JWT 面的新标记。"""
    from tests.test_access_tokens import _api_token, _gtk, _user_id
    from tests.test_run_m1_capabilities import _patch_launch_capture, _run_payload

    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s15token")
    await _identity(SVC, sc["e1"], sc["x"])        # 令牌范围要含基础服务条目
    uid = await _user_id("s15token")
    async with db_module.SessionLocal() as s:
        acc_id = (await s.scalar(sa.select(AuthAccount.id).where(
            AuthAccount.username == sc["x"], AuthAccount.owner_id == uid)))
    tok = await _api_token(client, sc["h"], {
        "kind": "personal", "name": "s15", "ttlDays": 30,
        "scope": {"aliases": [SVC, sc["x"]], "authIds": [acc_id]}})
    ht = _gtk(tok["token"])
    _lists(monkeypatch, v2="", batch="", edit="")
    r = await client.post("/api/run/precheck", headers=ht, json=[{
        "scenarioId": sc["sid"], "schemeId": "default"}])
    assert r.status_code == 200 and r.json()[0]["schemeValid"] is True, r.text
    assert r.json()[0]["inputCredential"] is None
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=ht, json=_run_payload(
        scenarioId=sc["sid"], schemeId=sc["scheme"], dataSetIds=[]))
    assert r.status_code == 201, r.text
    refused = (422, "inbound_field_not_allowed", ["execConfigContract"])
    r = await client.post("/api/run/precheck", headers=ht, json=[{
        "scenarioId": sc["sid"], "schemeId": "default", **V2}])
    assert (r.status_code, r.json()["detail"]["code"],
            r.json()["detail"]["fields"]) == refused, r.text


async def test_batch_closed_after_precheck_stops_dispatch(client, plate_mock, monkeypatch):  # noqa: F811
    from tests.test_s12_scheme_batch import _check, _create, _item, _request

    _lists(monkeypatch)
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "reviewclose")
    h, sid = sc["h"], sc["sid"]
    await _default_row(sc["pid"], sc)
    scheme = await _create(client, h, sid, "批量关闭")
    item = _item(sid, scheme)
    result, = await _check(client, h, [item])
    assert result["batchFacts"]
    _lists(monkeypatch, batch="")
    req = _request(item, scheme, result, 1)
    response = await client.post("/api/runs", headers=h, json=req)
    assert _closed(response)["entry"] == "scheme_batch"
