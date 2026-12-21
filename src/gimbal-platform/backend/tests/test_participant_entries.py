"""各入口接进统一的生效执行上下文(第三步「编排与运行」开场,2026-12-21;
页面稿 §6 第三步;台账 §3.138)。

映射来源第一步时,场景集与集成链没有接统一执行上下文,步骤引用了参与者
标签的场景在这些入口上显式拒绝 ``participant_unsupported``
(test_participant_unsupported)。第三步开场逐个接进来:参与者在哪解析、
缺口 / 撞名 / 映射失效怎么报,与库场景的预检、发起同一条链。

按入口收:已接进的入口在这里钉行为,还没接的留在
test_participant_unsupported。当前已接:

* 场景集聚合模式 —— 成员经 ``dispatch_run`` 走库场景那条链;
* 场景集编排模式与编排图入口 —— 逐单元的生效执行上下文
  (``graph_dispatch.resolve_unit_contexts``):缺槽清单、物化、校验三处
  共用同一份;凭证按单元带各自的换算表装载。
"""
from __future__ import annotations

import sqlalchemy as sa

from tests.helpers import wait_until as _wait
from tests.test_exec_config_chain import _last_cfg
from tests.test_participant_resolution import (
    BOUND,
    LABEL,
    _no_execution,
    _pair,
    _project_default,
)
from tests.test_precheck_dispatch_consistency import _scenario_project_id
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final


async def _mk_suite(client, h: dict, sid: str) -> int:
    r = await client.post("/api/suites", headers=h,
                          json={"name": "参与者集", "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "aggregate",
        "members": [{"scenarioId": sid}], "modeConfig": {}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_aggregate_member_with_a_gap_is_skipped_by_the_unified_context(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """步骤引用了参与者、所选取的执行配置行里没有映射:校验面与库场景的
    预检同一条结论(默认方案不可跑,原因点名待匹配的标签);发起时该成员
    归 skipped、原因 participant_unmapped,不建执行。此前是一条笼统的
    「场景集暂不支持」(participant_unsupported)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_gap", "sc-pe-gap")
    suite_id = await _mk_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert "participant_unsupported" not in [i["code"] for i in items], items
    item = next(i for i in items if i["code"] == "scheme_invalid")
    assert item["level"] == "warn" and item["units"] == [sid], item
    assert "参与者待匹配" in item["message"], item
    assert LABEL in item["message"], item

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code in (200, 201), r.text
    assert r.json()["started"] == [], r.json()
    assert r.json()["skipped"] == [
        {"scenarioId": sid, "reason": "participant_unmapped"}], r.json()
    await _no_execution(sid)


async def test_aggregate_member_runs_once_mapped(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行里有映射:成员照常发起,执行与库场景直接发起同一份 ——
    引擎拿到的 users 以声明标签为键、值是映射到的条目的账户;执行快照的
    slotMap 是「标签 → 条目名」。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, _scheme_id = await _pair(client, "pe_map", "sc-pe-map")
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    suite_id = await _mk_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    assert not [i for i in r.json()["items"] if i["level"] == "error"], r.json()
    assert not [i for i in r.json()["items"] if i["code"] == "scheme_invalid"], (
        r.json())

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["skipped"] == [] and len(body["started"]) == 1, body
    await _wait(lambda: len(cases) >= 1)
    users = cases[0]["config"]["users"]
    assert users[LABEL]["username"] == "pe_map-t24-a"
    assert (await _last_cfg())["execSlotMap"] == {LABEL: BOUND}


async def _mk_orch_suite(client, h: dict, sid: str) -> int:
    r = await client.post("/api/suites", headers=h,
                          json={"name": "参与者编排集", "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "compose", "members": [{"scenarioId": sid}],
        "modeConfig": {"units": {sid: {"ref": "a"}}}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_orchestration_unit_with_a_gap_is_refused_before_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """编排模式(图不能跳过单元):校验面 error 条目、码与派发面相同
    (participant_unmapped)并定位到单元;发起在派发前 409 同码 —— 不再是
    笼统的「场景集暂不支持」,也不等到执行期才失败。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_orc_gap", "sc-pe-orc-gap")
    suite_id = await _mk_orch_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False, body
    item = next(i for i in body["items"] if i["level"] == "error")
    assert item["code"] == "participant_unmapped", body
    assert item["units"] == [sid] and item["refs"] == ["a"], item
    assert "maker" in item["message"], item          # 与派发面同一句(unmapped_message)

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_unmapped", detail
    assert detail["unit"] == "a", detail
    assert [g["label"] for g in detail["participants"]] == [LABEL], detail
    from app.core import db as db_module
    from app.models.execution import Execution
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


async def test_orchestration_unit_runs_once_mapped(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行里有映射:编排照常发起;下发给执行器的那个单元里,users
    以声明标签为键、值是映射到的条目的账户(与库场景直接发起同一份)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_orc_map", "sc-pe-orc-map")
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    suite_id = await _mk_orch_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True, r.json()

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.last_error)
    assert len(launched) == 1, launched
    users = launched[0]["units"][0]["scenario"]["config"]["users"]
    assert users[LABEL]["username"] == "pe_orc_map-t24-a"


async def test_graph_run_entry_follows_the_unified_context(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """编排图入口(POST /api/runs 带 graph):缺口 → 派发段按逐单元上下文
    409 同码、不建执行;映射上了 → 201,下发的单元带映射到的账户。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_graph", "sc-pe-graph")
    body = {"scenarioId": sid, "dataSetIds": [],
            "graph": {"mode": "aggregate",
                      "units": [{"ref": "a", "scenarioId": sid}]}}

    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_unmapped", detail
    assert detail["unit"] == "a", detail
    await _no_execution(sid)

    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.last_error)
    users = launched[0]["units"][0]["scenario"]["config"]["users"]
    assert users[LABEL]["username"] == "pe_graph-t24-a"
