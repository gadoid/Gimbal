"""不支持参与者的入口显式拒绝(映射来源第一步,2026-12-17;台账 §3.108):
``participant_unsupported``。

场景集(运行与校验)与集成(模板注册、订阅确认)没有接统一执行上下文 ——
步骤引用了参与者标签的场景在这些入口上显式拒绝;不拦会落到运行期
「条目未登记 / 引用了未声明的标签」。留待第三步接入统一上下文后放开。
没有引用参与者的场景在这些入口上的行为不变。
"""
from __future__ import annotations

from tests.test_integration import _task_body
from tests.test_participant_resolution import _draft, _no_execution, _pair
from tests.test_precheck_dispatch_consistency import _default_scheme_id
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401


async def _mk_suite(client, h: dict, sid: str, *, mode: str) -> int:
    r = await client.post("/api/suites", headers=h,
                          json={"name": "参与者集", "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": mode, "members": [{"scenarioId": sid}],
        "modeConfig": {"units": {sid: {"ref": "a"}}} if mode != "aggregate" else {}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_aggregate_suite_skips_the_member(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """聚合模式:校验给一条 warn(发起时跳过);运行把该成员归 skipped、
    原因 participant_unsupported,不建执行。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_agg", "sc-pu-agg")
    suite_id = await _mk_suite(client, h, sid, mode="aggregate")

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    items = [i for i in r.json()["items"] if i["code"] == "participant_unsupported"]
    assert len(items) == 1 and items[0]["level"] == "warn", r.json()
    assert items[0]["units"] == [sid]

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code in (200, 201), r.text
    assert r.json()["started"] == []
    assert r.json()["skipped"] == [
        {"scenarioId": sid, "reason": "participant_unsupported"}]


async def test_orchestration_suite_is_refused(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """编排模式:图不能跳过单元 —— 校验 error 条目压 ok=false,运行 409。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_orc", "sc-pu-orc")
    suite_id = await _mk_suite(client, h, sid, mode="compose")

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False
    assert [i["code"] for i in body["items"]] == ["participant_unsupported"]
    assert body["items"][0]["level"] == "error"

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"
    assert r.json()["detail"]["scenarios"] == [sid]


async def test_integration_registration_and_subscribe_are_refused(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """模板注册(场景引用参与者)422;模板建好之后场景加了参与者 →
    订阅确认同样 422。没有参与者的场景照常可以注册。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_int", "sc-pu-int")
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(sid, identityMode="personal"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"

    # 没有参与者的场景:照常注册
    plain = "sc-pu-plain"
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        plain, [], label=None))
    assert r.status_code in (200, 201), r.text
    await _default_scheme_id(plain)
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(plain, identityMode="personal"))
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary", headers=h)).json()

    # 之后场景加了参与者 → 订阅确认拒绝
    r = await client.put(f"/api/scenarios/{plain}", headers=h, json=_draft(plain))
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe", headers=h,
                          json={"confirmation": s["confirmation"],
                                "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"


async def test_graph_run_is_refused(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """编排图入口(graph)逐单元物化,没有统一执行上下文 —— 单元场景的
    步骤引用了参与者就 409(与场景集编排同码),不建执行。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_graph", "sc-pu-graph")
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [],
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": sid}]}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"
    assert r.json()["detail"]["scenarios"] == [sid]
    await _no_execution(sid)
