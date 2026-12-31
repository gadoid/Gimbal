"""逐单元的请求级临时调整(第五步 5-3,P12 后端;页面稿 §5 P12 与 §6 第五步;
Q08,2026-12-28 用户评审定;台账 §3.185)。

场景集与编排图入口开放**逐单元**的请求级临时调整(第三步第三片的同一种
「仅本次使用」,此前这两个入口携带即拒 409 ``participant_overrides_unsupported``):

* 编排图入口(``POST /api/runs`` 带 ``graph``):调整挂在**单元**上
  (``graph.units / before / after`` 各自的 ``participantOverrides``);顶层的
  ``participantOverrides`` 与 graph 同发照旧 409,话术指向单元级字段 ——
  顶层说不出是哪个单元的调整,静默丢弃会制造「看似生效」的假象;
* 场景集发起与校验(``POST /api/suites/{id}/run`` / ``validate``):请求体带
  ``participantOverrides: {单元键: [{key, service, identity}]}``,键的约定与
  ``only`` 相同 —— 编排模式按单元 ref、聚合模式按成员 scenarioId;不属于本
  场景集的键 422 ``participant_override_invalid`` 点名,不静默丢;
* 解析单源:逐单元的生效执行上下文(``graph_context.resolve_unit_contexts``)
  把单元的调整交给 ``resolve_effective_context``,四道核同码
  ``participant_override_invalid`` 并带 ``unit``;调整并进映射之后取用、账户
  都按最终身份 —— 编排单元的凭证只认自己的(第二十四轮评审 P1-01)不变;
* 圈定(需求稿 §5.2 第 3 条:临时输入不得越过身份圈定):单元里被调整到的
  身份须在该单元生效配置的圈定集内,否则 409 ``identity_not_circled``(带
  ``unit`` 与 ``aliases``,与硬门同码同明细);单元原有映射的圈定闸维持现状
  (编排链本就不设闸);
* 留档:逐单元快照与 ``config_json.graphSpec`` 记下调整;「重跑失败单元」
  回放首发时仍在当前场景集里的那些单元的调整;
* 校验回包新增 ``units``:逐单元列出环境、参与者身份与账户、缺项与错误
  (页面稿 P12「按前置、成员、后置逐单元列出环境、身份和缺项」的数据源)。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.execution import Execution
from app.models.suite import Suite, SuiteMember

from tests.helpers import wait_until as _wait
from tests.test_exec_config_chain import _last_cfg
from tests.test_execution_context_snapshot import _frozen
from tests.test_participant_entries import _mk_orch_suite, _mk_suite
from tests.test_participant_overrides import _env_id, _over
from tests.test_participant_resolution import (
    BOUND,
    LABEL,
    OTHER,
    _draft,
    _no_execution,
    _pair,
    _project_default,
)
from tests.test_precheck_dispatch_consistency import SVC, _scenario_project_id
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final


def _users_by_ref(launched: dict) -> dict[str, dict]:
    """下发给执行器的编排里,逐单元的 ``config.users`` 折成 {声明标签: 账号}
    (主体 / 前置 / 后置三段都收)。"""
    out: dict[str, dict] = {}
    for section in ("units", "before", "after"):
        for u in launched.get(section) or []:
            out[u["ref"]] = {k: v["username"]
                             for k, v in u["scenario"]["config"]["users"].items()}
    return out


def _graph(units: list[dict], **sections: list[dict]) -> dict:
    return {"mode": "chain", "units": units, **sections}


# ── 编排图入口:调整挂在单元上 ────────────────────────────────────


async def test_graph_unit_override_fills_a_gap_and_runs(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """单元缺口(配置行里没有映射)由单元的调整补上:201,下发的那个单元里
    users 以声明标签为键、值是调整到的条目的账户 —— 与库场景直接带调整
    发起同一份。不带调整时照旧 409 participant_unmapped。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_gap", "sc-upo-gap", extra=(OTHER,))
    body = {"scenarioId": sid, "dataSetIds": [], "graph": _graph(
        [{"ref": "a", "scenarioId": sid}])}

    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_unmapped", r.text

    body["graph"]["units"][0]["participantOverrides"] = [_over(OTHER)]
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done"
    assert _users_by_ref(launched[0]) == {"a": {LABEL: "upo_gap-t24-b"}}, launched[0]


async def test_graph_unit_override_replaces_the_mapping_and_is_archived(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行里有映射:单元的调整压过它。生效的那一条随逐单元快照
    (``participantOverrides`` + ``participantMap`` 是调整后的最终身份)与
    任务配方里的 ``graph_spec`` 留档;只调整了的那一个单元带这个键。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_map", "sc-upo-map", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND},
                           circled=(BOUND, OTHER))
    launched = _patch_pipeline(monkeypatch, _events(
        ("a", "passed"), ("b", "passed")))
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid, "participantOverrides": [_over(OTHER)]},
             {"ref": "b", "scenarioId": sid}])})
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    ex = await _wait_final(ex_id)
    assert ex.status == "done"
    users = _users_by_ref(launched[0])
    assert users["a"][LABEL] == "upo_map-t24-b", users
    assert users["b"][LABEL] == "upo_map-t24-a", users

    payload, frozen = await _frozen(ex_id)
    by_ref = {u["ref"]: u for u in frozen["units"]}
    assert by_ref["a"]["participantOverrides"] == [{
        "key": "maker", "display": "制单人", "service": SVC,
        "label": LABEL, "identity": OTHER, "originalIdentity": BOUND}], by_ref
    assert by_ref["a"]["participantMap"] == {LABEL: OTHER}
    assert "participantOverrides" not in by_ref["b"], by_ref["b"]
    assert by_ref["b"]["participantMap"] == {LABEL: BOUND}
    spec = payload["args"]["graph_spec"]
    assert spec["units"][0]["participantOverrides"] == [_over(OTHER)]
    assert spec["units"][1]["participantOverrides"] is None, spec   # 模型整份落档,没带的为空


async def test_graph_unit_invalid_override_is_refused_with_the_unit(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """四道核与库场景同一份(这里钉 undeclared 与 target 两种):409
    participant_override_invalid,带出问题的单元与原因,不建执行。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_bad", "sc-upo-bad", extra=(OTHER,))

    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid,
              "participantOverrides": [_over(BOUND, key="nobody")]}])})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_override_invalid", detail
    assert detail["unit"] == "a" and detail["reason"] == "undeclared", detail
    assert detail["key"] == "nobody", detail

    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid,
              "participantOverrides": [_over("upo-no-such-entry")]}])})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_override_invalid", detail
    assert detail["unit"] == "a" and detail["reason"] == "target", detail
    await _no_execution(sid)


async def test_graph_unit_override_outside_the_circle_is_refused(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """单元生效配置的圈定集 = {t24-a}:把参与者临时调到圈外的 t24-b → 409
    identity_not_circled(带单元与条目,与硬门同码同明细);调到圈内的照常
    201。配置行原有的映射(t24-a,在圈内)不受影响。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_circle", "sc-upo-circle", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND}, circled=(BOUND,))

    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid,
              "participantOverrides": [_over(OTHER)]}])})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "identity_not_circled", detail
    assert detail["unit"] == "a" and detail["aliases"] == [OTHER], detail
    await _no_execution(sid)

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid,
              "participantOverrides": [_over(BOUND)]}])})
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done"
    assert _users_by_ref(launched[0]) == {"a": {LABEL: "upo_circle-t24-a"}}


async def test_before_and_after_units_take_overrides_too(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """前置 / 后置单元与主体单元同款:各自带各自的调整,互不串。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_ba", "sc-upo-ba", extra=(OTHER,))
    launched = _patch_pipeline(monkeypatch, _events(
        ("b0", "passed"), ("a", "passed"), ("z9", "passed")))
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "graph": _graph(
            [{"ref": "a", "scenarioId": sid, "participantOverrides": [_over(BOUND)]}],
            before=[{"ref": "b0", "scenarioId": sid,
                     "participantOverrides": [_over(OTHER)]}],
            after=[{"ref": "z9", "scenarioId": sid,
                    "participantOverrides": [_over(OTHER)]}])})
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done"
    users = _users_by_ref(launched[0])
    assert users["b0"][LABEL] == "upo_ba-t24-b", users
    assert users["a"][LABEL] == "upo_ba-t24-a", users
    assert users["z9"][LABEL] == "upo_ba-t24-b", users


async def test_top_level_overrides_with_a_graph_point_to_the_unit_field(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """顶层 participantOverrides 与 graph 同发照旧 409(说不出是哪个单元的),
    话术指向单元级字段。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_top", "sc-upo-top", extra=(OTHER,))
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "participantOverrides": [_over(OTHER)],
        "graph": _graph([{"ref": "a", "scenarioId": sid}])})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_overrides_unsupported", detail
    assert "participantOverrides" in detail["message"], detail
    assert "单元" in detail["message"], detail


# ── 场景集:发起与校验带逐单元的调整 ─────────────────────────────


async def test_suite_orchestration_runs_with_unit_overrides(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """编排模式:键是单元 ref。校验与发起认同一份调整 —— 不带时缺口照旧报
    (error participant_unmapped、发起 409),带上之后校验通过、发起 201,
    下发的单元用的是调整到的账户。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_orch", "sc-upo-orch", extra=(OTHER,))
    suite_id = await _mk_orch_suite(client, h, sid)        # ref = "a"
    body = {"participantOverrides": {"a": [_over(OTHER)]}}

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200 and r.json()["ok"] is False, r.text
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True, r.json()

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h, json=body)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done"
    assert _users_by_ref(launched[0]) == {"a": {LABEL: "upo_orch-t24-b"}}
    assert (await _last_cfg())["graphSpec"]["units"][0]["participantOverrides"] == [
        _over(OTHER)]


async def test_suite_orchestration_invalid_override_is_refused_with_the_unit(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """非法的调整:校验面 error 条目、码与派发面相同并定位到单元;发起 409
    同码、不建执行。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_orch_bad", "sc-upo-orch-bad", extra=(OTHER,))
    suite_id = await _mk_orch_suite(client, h, sid)
    body = {"participantOverrides": {"a": [_over("upo-no-such-entry")]}}

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h, json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] is False, out
    item = next(i for i in out["items"] if i["code"] == "participant_override_invalid")
    assert item["level"] == "error" and item["refs"] == ["a"], item
    assert item["units"] == [sid], item

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h, json=body)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_override_invalid", detail
    assert detail["unit"] == "a" and detail["reason"] == "target", detail
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


@pytest.mark.parametrize("face", ["run", "validate"])
async def test_suite_refuses_keys_that_are_not_units_of_this_suite(
    client, plate_mock: PlateMock, face: str,  # noqa: F811
):
    """不属于本场景集的键(编排模式按 ref)422 点名,不静默丢弃;两个面同码。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, f"upo_key_{face}", f"sc-upo-key-{face}", extra=(OTHER,))
    suite_id = await _mk_orch_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/{face}", headers=h,
                          json={"participantOverrides": {"zz": [_over(OTHER)]}})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_override_invalid", detail
    assert detail["units"] == ["zz"], detail
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


async def test_aggregate_members_take_overrides_keyed_by_scenario(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """聚合模式的键是成员 scenarioId(与 only 同约定):成员带着调整经库场景
    那条链发起,用的是调整到的账户;非法的调整该成员归 skipped、原因
    participant_override_invalid(校验类失败的既有口径);按 ref 式的键不认。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_agg", "sc-upo-agg", extra=(OTHER,))
    suite_id = await _mk_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h,
                          json={"participantOverrides": {sid: [_over("upo-none")]}})
    assert r.status_code == 200, r.text
    out = r.json()
    # 聚合模式「默认方案不可跑」是 warn 级条目(既有口径):与发起时该成员
    # 归 skipped 是同一个结论,话是预检 contextError 的那一句
    item = next(i for i in out["items"] if i["code"] == "scheme_invalid")
    assert item["level"] == "warn" and item["units"] == [sid], item
    assert "upo-none" in item["message"], item

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h,
                          json={"participantOverrides": {sid: [_over("upo-none")]}})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["started"] == [] and body["skipped"] == [
        {"scenarioId": sid, "reason": "participant_override_invalid"}], body

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h,
                          json={"participantOverrides": {"a": [_over(OTHER)]}})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["units"] == ["a"], r.text

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h,
                          json={"participantOverrides": {sid: [_over(OTHER)]}})
    assert r.status_code in (200, 201), r.text
    assert len(r.json()["started"]) == 1 and r.json()["skipped"] == [], r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "upo_agg-t24-b"
    assert (await _last_cfg())["participantOverrides"] == [{
        "key": "maker", "display": "制单人", "service": SVC,
        "label": LABEL, "identity": OTHER, "originalIdentity": None}]


@pytest.mark.parametrize("face", ["run", "validate"])
async def test_an_ambiguous_unit_key_is_refused_not_guessed(
    client, plate_mock: PlateMock, face: str,  # noqa: F811
):
    """成员 B 的显式 ref 撞上成员 A 的 scenarioId(A 不设 ref,缺省 ref 就是
    scenarioId)。按这个键给的调整对上两个单元:422 点名,不按「后写覆盖」
    静默并进其中一个。写入闸自台账 §3.192 起按生效别名判唯一,撞名在写入面
    就被拒 —— 发起面守的是闸收紧之前存下的存量,这里直接写库模拟。"""
    h, _uid, sid_a, _scheme_id = await _pair(
        client, "upo_amb", "sc-upo-amb-a", extra=(OTHER,))
    r = await client.post("/api/scenarios", headers=h, json=_draft("sc-upo-amb-b"))
    assert r.status_code in (200, 201), r.text
    sid_b = "sc-upo-amb-b"
    r = await client.post("/api/suites", headers=h,
                          json={"name": "撞名", "description": ""})
    suite_id = r.json()["suiteId"]
    composition = {
        "rev": 0, "mode": "chain",
        "members": [{"scenarioId": sid_a}, {"scenarioId": sid_b}],
        "modeConfig": {"units": {sid_b: {"ref": sid_a}}}}
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h,
                         json=composition)
    assert r.status_code == 422, r.text          # 写入面就拒(台账 §3.192)
    assert r.json()["detail"]["code"] == "duplicate_ref"
    async with db_module.SessionLocal() as s:
        suite = await s.get(Suite, suite_id)
        suite.mode = "chain"
        suite.mode_config = composition["modeConfig"]
        for i, sid in enumerate((sid_a, sid_b)):
            s.add(SuiteMember(suite_id=suite_id, scenario_id=sid,
                              project_id=suite.project_id, sort=i))
        suite.rev += 1
        await s.commit()
    r = await client.post(f"/api/suites/{suite_id}/{face}", headers=h,
                          json={"participantOverrides": {sid_a: [_over(OTHER)]}})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_override_invalid", detail
    assert detail["units"] == [sid_a], detail
    assert "多个单元" in detail["message"], detail
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


def test_launch_overrides_replay_is_all_or_nothing():
    """任一单元留档损坏就阻断，不得静默切回默认映射。"""
    from app.routers.suites import _launch_overrides
    from fastapi import HTTPException

    def _ex(units: list[dict]) -> Execution:
        return Execution(config_json={"graphSpec": {"units": units}})

    bad = dict(_over(OTHER), junk=1)
    with pytest.raises(HTTPException) as error:
        _launch_overrides(_ex([{"ref": "a", "participantOverrides": [_over(OTHER)]},
                               {"ref": "b", "participantOverrides": [bad]}]))
    assert error.value.status_code == 409
    ok = _launch_overrides(_ex([{"ref": "a", "participantOverrides": [_over(OTHER)]},
                                {"ref": "b", "participantOverrides": [_over(OTHER)]}]))
    assert {k: [o.model_dump() for o in v] for k, v in ok.items()} == {
        "a": [_over(OTHER)], "b": [_over(OTHER)]}


async def test_validate_lists_each_units_context(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """校验回包的 ``units``:逐单元列出环境、参与者(身份 / 由谁定 / 账户)与
    缺项;有缺口的单元带自己的错误码,别的单元照常列出。聚合模式没有图,
    ``units`` 为空。"""
    h, _uid, sid_a, _scheme_id = await _pair(
        client, "upo_units", "sc-upo-units-a", extra=(OTHER,))
    r = await client.post("/api/scenarios", headers=h,
                          json=_draft("sc-upo-units-b"))
    assert r.status_code in (200, 201), r.text
    sid_b = "sc-upo-units-b"
    r = await client.post("/api/suites", headers=h,
                          json={"name": "逐单元明细", "description": ""})
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "chain",
        "members": [{"scenarioId": sid_a}, {"scenarioId": sid_b}],
        "modeConfig": {"units": {sid_a: {"ref": "a"}, sid_b: {"ref": "b"}}}})
    assert r.status_code == 200, r.text

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h,
                          json={"participantOverrides": {"a": [_over(OTHER)]}})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] is False, out                       # 单元 b 仍有缺口
    rows = {u["ref"]: u for u in out["units"]}
    assert set(rows) == {"a", "b"}, out["units"]
    a, b = rows["a"], rows["b"]
    assert a["scenarioId"] == sid_a and a["role"] == "main", a
    assert a["env"]["environmentId"] == await _env_id("env-upo_units"), a
    assert a["credentialSource"] == "personal", a
    assert a["execConfigId"] is None and a["execConfigSource"] is None, a
    assert a["error"] is None, a
    row = a["participants"][0]
    assert (row["key"], row["label"], row["identity"]) == ("maker", LABEL, OTHER), row
    assert row["source"] == "request_override" and row["originalIdentity"] is None, row
    assert row["account"]["username"] == "upo_units-t24-b", row
    assert b["scenarioId"] == sid_b and b["role"] == "main", b
    assert b["error"]["code"] == "participant_unmapped", b
    assert b["participants"][0]["identity"] is None, b
    assert [g["label"] for g in b["gaps"]] == [LABEL], b

    agg = await _mk_suite(client, h, sid_a)
    r = await client.post(f"/api/suites/{agg}/validate", headers=h)
    assert r.status_code == 200 and r.json()["units"] == [], r.text


async def _failed_replay_fixture(client, monkeypatch):
    from app.routers import suites
    monkeypatch.setattr(suites, "_executor_compile", lambda graph: [])
    h, _uid, sid, _scheme_id = await _pair(
        client, "upo_rr", "sc-upo-rr", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND},
                           circled=(BOUND, OTHER))
    suite_id = await _mk_orch_suite(client, h, sid)        # ref = "a"
    launched = _patch_pipeline(monkeypatch, _events(("a", "failed")))
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h,
                          json={"participantOverrides": {"a": [_over(OTHER)]}})
    assert r.status_code == 201, r.text
    first = r.json()["executionId"]
    ex = await _wait_final(first)
    assert ex.status == "failed", ex.status
    assert _users_by_ref(launched[0]) == {"a": {LABEL: "upo_rr-t24-b"}}

    preview = await client.post(f"/api/suites/{suite_id}/validate", headers=h,
                                json={"rerunExecutionId": first})
    assert preview.json()["units"][0]["participants"][0]["identity"] == OTHER, preview.text
    return h, suite_id, first, preview, launched


async def test_rerun_failed_replays_the_launch_time_overrides(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """首发带单元调整(压过配置里的映射):只重跑失败单元时沿用那一份 ——
    不带任何请求体重跑,用的仍是临时指定的条目,不回到配置里的映射。"""
    h, suite_id, first, preview, _ = await _failed_replay_fixture(client, monkeypatch)
    rev = preview.json()["rerun"]["suiteRev"]
    url = f"/api/suites/{suite_id}/runs/{first}/rerun-failed"
    stale = await client.post(url, headers=h, params={"expectedRev": rev + 1})
    assert stale.status_code == 409 and "suite_rev_conflict" in stale.text
    relaunched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    missing = await client.post(url, headers=h, params={"expectedRev": rev})
    assert missing.status_code == 409 and "precheck_input_changed" in missing.text
    r = await client.post(url, params={"expectedRev": rev}, headers={
        **h, "X-Suite-Precheck": preview.json()["rerun"]["inputCredential"]})
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done"
    assert _users_by_ref(relaunched[0]) == {"a": {LABEL: "upo_rr-t24-b"}}
    assert (await _last_cfg())["graphSpec"]["units"][0]["participantOverrides"] == [
        _over(OTHER)]


async def test_suite_all_roles_keep_their_own_identity_through_replay(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    from app.routers import suites

    h, _, _, _ = await _pair(client, "s13_all", "sc-s13-main", extra=(OTHER,))
    for extra in ("sc-s13-before", "sc-s13-after"):
        r = await client.post("/api/scenarios", headers=h, json=_draft(extra))
        assert r.status_code in (200, 201), r.text
    r = await client.post("/api/suites", headers=h, json={"name": "三段核对"})
    url = f"/api/suites/{r.json()['suiteId']}"
    roles = {"before": "setup", "main": "order", "after": "clean"}
    r = await client.put(f"{url}/composition", headers=h, json={
        "rev": 0, "mode": "chain",
        "members": [{"scenarioId": f"sc-s13-{role}", "role": role} for role in roles],
        "modeConfig": {"units": {f"sc-s13-{role}": {"ref": ref}
                                 for role, ref in roles.items()}}})
    assert r.status_code == 200, r.text
    monkeypatch.setattr(suites, "_executor_compile", lambda graph: [])
    expected = {"setup": OTHER, "order": BOUND, "clean": OTHER}
    body = {"participantOverrides": {ref: [_over(name)] for ref, name in expected.items()}}
    for attempt in range(2):
        launched = _patch_pipeline(monkeypatch, _events(
            ("setup", "passed"), ("order", "failed" if not attempt else "passed"),
            ("clean", "passed")))
        r = await client.post(f"{url}/validate", headers=h, json=body)
        assert r.json()["ok"] and not r.json()["degraded"], r.text
        units = r.json()["units"]
        assert {u["role"]: u["ref"] for u in units} == roles
        assert {u["ref"]: u["participants"][0]["identity"] for u in units} == expected
        if attempt:
            proof = r.json()["rerun"]["inputCredential"]
            r = await client.post(f"{url}/runs/{body['rerunExecutionId']}/rerun-failed",
                                  headers={**h, "X-Suite-Precheck": proof})
        else:
            r = await client.post(f"{url}/run", headers=h, json=body)
        assert r.status_code == 201, r.text
        ex = await _wait_final(r.json()["executionId"])
        body = {"rerunExecutionId": ex.id}
        assert _users_by_ref(launched[0]) == {
            "setup": {LABEL: "s13_all-t24-b"}, "order": {LABEL: "s13_all-t24-a"},
            "clean": {LABEL: "s13_all-t24-b"}}
        graph = ex.config_json["graphSpec"]
        for section in ("before", "units", "after"):
            unit = graph[section][0]
            assert unit["participantOverrides"] == [_over(expected[unit["ref"]])]


async def test_replay_rejects_reused_ref_after_preview(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """别名相同也不能把旧账户和失败范围交给替换后的场景。"""
    h, suite_id, first, preview, launched = await _failed_replay_fixture(client, monkeypatch)
    rev = preview.json()["rerun"]["suiteRev"]
    sid2 = "sc-review-b"
    r = await client.post("/api/scenarios", headers=h, json=_draft(sid2))
    assert r.status_code in (200, 201), r.text
    url = f"/api/suites/{suite_id}"
    r = await client.put(f"{url}/composition", headers=h, json={
        "rev": rev, "mode": "compose", "members": [{"scenarioId": sid2}],
        "modeConfig": {"units": {sid2: {"ref": "a"}}}})
    assert r.status_code == 200, r.text
    retry = f"{url}/runs/{first}/rerun-failed"
    stale = await client.post(retry, headers=h, params={"expectedRev": rev})
    assert stale.status_code == 409 and "suite_rev_conflict" in stale.text
    for response in (
        await client.post(f"{url}/validate", headers=h, json={"rerunExecutionId": first}),
        await client.post(retry, headers=h, params={"expectedRev": rev + 1}),
    ):
        assert response.status_code == 409 and "rerun_input_invalid" in response.text
    assert len(launched) == 1


@pytest.mark.parametrize("role,ref", [("before", "a"), ("after", "a"), ("main", "renamed")])
def test_replay_rejects_changed_role_or_missing_failed_ref(role, ref):
    from types import SimpleNamespace

    from app.routers.suites import _check_replay_units
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        _check_replay_units({"units": [{"scenarioId": "s", "ref": "a"}]},
                            [SimpleNamespace(scenario_id="s", role=role)],
                            {"units": {"s": {"ref": ref}}}, ["a"])
    assert error.value.status_code == 409


@pytest.mark.parametrize("change", ["mapping", "before", "after"])
async def test_replay_protects_preview_and_adjusted_units(client, plate_mock, monkeypatch, change):  # noqa: F811
    from app.routers import suites

    from tests.test_participant_resolution import _set_project_default_mapping

    h, _, sid, _ = await _pair(client, "rr_again", "sc-main", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND}, circled=(BOUND, OTHER))
    r = await client.post("/api/scenarios", headers=h, json=_draft("sc-extra"))
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/suites", headers=h, json={"name": "重跑输入核对"})
    url = f"/api/suites/{r.json()['suiteId']}"
    monkeypatch.setattr(suites, "_executor_compile", lambda graph: [])
    role = "after" if change == "after" else "before"

    async def compose(rev, alias):
        out = await client.put(url + "/composition", headers=h, json={
            "rev": rev, "mode": "chain",
            "members": [{"scenarioId": "sc-extra", "role": role}, {"scenarioId": sid, "role": "main"}],
            "modeConfig": {"units": {"sc-extra": {"ref": alias}, sid: {"ref": "order"}}}})
        assert out.status_code == 200, out.text

    await compose(0, "extra")
    launched = _patch_pipeline(monkeypatch, _events(("extra", "passed"), ("order", "failed")))
    r = await client.post(url + "/run", headers=h,
                          json={"participantOverrides": {"extra": [_over(OTHER)]}})
    assert r.status_code == 201, r.text
    first = r.json()["executionId"]
    await _wait_final(first)
    assert _users_by_ref(launched[0])["extra"][LABEL] == "rr_again-t24-b"
    body = {"rerunExecutionId": first}
    preview = await client.post(url + "/validate", headers=h, json=body)
    assert preview.json()["ok"], preview.text
    evidence = preview.json()["rerun"]
    rev = evidence["suiteRev"]
    if change == "mapping":
        await _set_project_default_mapping(pid, {"maker": OTHER})
        code = "precheck_input_changed"
    else:
        await compose(rev, "renamed")
        rev += 1
        preview = await client.post(url + "/validate", headers=h, json=body)
        assert preview.status_code == 409 and "rerun_input_invalid" in preview.text
        code = "rerun_input_invalid"
    retry = f"{url}/runs/{first}/rerun-failed"
    r = await client.post(retry, params={"expectedRev": rev},
                          headers={**h, "X-Suite-Precheck": evidence["inputCredential"]})
    assert r.status_code == 409 and code in r.text, r.text
    assert len(launched) == 1
    if change == "mapping":
        fresh = await client.post(url + "/validate", headers=h, json=body)
        proof = fresh.json()["rerun"]["inputCredential"]
        assert proof != evidence["inputCredential"]
        r = await client.post(retry, params={"expectedRev": rev}, headers={**h, "X-Suite-Precheck": proof})
        assert r.status_code == 201, r.text
        await _wait_final(r.json()["executionId"])
        assert _users_by_ref(launched[1])["order"][LABEL] == "rr_again-t24-b"


@pytest.mark.parametrize("damage", ["missing_config", "different_identity", "missing_snapshot_row",
                                    "wrong_ref", "invalid_snapshot_row"])
async def test_rerun_rejects_conflicting_override_records(client, plate_mock, monkeypatch, damage):  # noqa: F811
    from copy import deepcopy

    from app.services import execution_store

    h, sid, eid, preview, launched = await _failed_replay_fixture(client, monkeypatch)
    async with db_module.SessionLocal() as db:
        ex = await db.get(Execution, eid)
        snapshot = deepcopy(await execution_store.context_snapshot_of(db, eid))
        cfg = deepcopy(ex.config_json)
        unit = cfg["graphSpec"]["units"][0]
        frozen = snapshot["units"][0]
        if damage == "missing_config":
            del unit["participantOverrides"]
        elif damage == "different_identity":
            unit["participantOverrides"] = [_over(BOUND)]
        elif damage == "missing_snapshot_row":
            del frozen["participantOverrides"]
        elif damage == "wrong_ref":
            frozen["ref"] = "different"
        else:
            frozen["participantOverrides"] = [{"key": "maker"}]
        ex.config_json = cfg
        await db.commit()

    async def read_snapshot(db, execution_id):
        assert execution_id == eid
        return snapshot

    monkeypatch.setattr(execution_store, "context_snapshot_of", read_snapshot)
    url = f"/api/suites/{sid}"
    evidence = preview.json()["rerun"]
    for result in (
        await client.post(url + "/validate", headers=h, json={"rerunExecutionId": eid}),
        await client.post(f"{url}/runs/{eid}/rerun-failed", params={"expectedRev": evidence["suiteRev"]},
                          headers={**h, "X-Suite-Precheck": evidence["inputCredential"]}),
    ):
        assert result.status_code == 409 and "rerun_input_invalid" in result.text
    assert len(launched) == 1
