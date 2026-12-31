"""S12 单场景多方案。真实预检、派发、执行记录，隔离库与假引擎。"""
from __future__ import annotations

from tests.helpers import make_draft, register_and_login, wait_until
from tests.test_exec_config_contract_v2 import (
    _default_row,
    _executions,
    _scene,
    _step,
    _touch_scenario,
)
from tests.test_participant_overrides import (
    BOUND,
    LABEL,
    OTHER,
    _dataset,
    _mk_config,
    _over,
    _pair,
)
from tests.test_run_injection import _await_final
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_exec_config_pin import _body


async def _create(client, h, sid, name, **kw):
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body(name, **kw))
    assert r.status_code in (200, 201), r.text
    return r.json()


def _item(sid, scheme, **kw):
    return dict(scenarioId=sid, schemeId=scheme["schemeId"], schemeBatch=True,
                expectedSchemeUid=scheme["schemeUid"], expectedRevision=scheme["revision"],
                execConfigContract="v2", credentialSource="personal", **kw)


async def _check(client, h, items):
    r = await client.post("/api/run/precheck", headers=h, json=items)
    assert r.status_code == 200, r.text
    return r.json()


def _request(item, scheme, result, index):
    req = {k: v for k, v in item.items() if k != "schemeBatch"}
    return dict(req, batchId="s12", clientRef=f"s12-{index}",
                dataSetSelection=scheme["dataSetSelection"],
                injectionEntryIds=scheme["injectionEntryIds"],
                expectedResourceVersion=result["resourceVersion"],
                expectedScenarioRevision=result["scenarioRevision"],
                inputCredential=result["inputCredential"])


async def test_three_schemes_share_base_but_have_distinct_cases(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s12three")
    sid, h = sc["sid"], sc["h"]
    cfg = await _default_row(sc["pid"], sc)
    step = _step(sc["x"])
    step["request"]["body"] = {"amount": "${var.amount}"}
    draft = make_draft(sid, steps=[step], vars_map={"amount": 100})
    draft["assertion_registry"] = {"entries": [
        {"id": f"inj-{i}", "name": f"断言{i}",
         "path": {"stepIndex": 0, "source": "body", "jsonpath": "$.amount"},
         "value": -i,
         "asserts": [{"stepIndex": 0, "target": "$.response_body.code",
                      "operator": "eq", "expected": str(400+i), "mode": "append"}]}
        for i in range(1, 4)]}
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=draft)
    assert r.status_code == 200, r.text
    ds = await _dataset(client, h, sid, [{"amount": i} for i in range(3)])
    schemes = [await _create(
        client, h, sid, f"方案{i}",
        dataSetSelection=[{"datasetId": ds, "rowIndexes": list(range(i))}],
        injectionEntryIds=[f"inj-{i}"]) for i in range(1, 4)]
    items = [_item(sid, s) for s in schemes]
    checks = await _check(client, h, items)
    assert all(p["schemeValid"] and p["execConfigId"] == cfg for p in checks), checks
    assert len({p["inputCredential"] for p in checks}) == 3
    assert len({p["resourceVersion"] for p in checks}) == 1
    cases = []
    _patch_launch_capture(monkeypatch, cases)
    for i, (s, item, p) in enumerate(zip(schemes, items, checks), 1):
        assert p["batchFacts"] == {"rowCount": i, "injectionCount": 1,
                                   "totalRuns": i, "credentialSource": "personal"}
        req = _request(item, s, p, i)
        cases.clear()
        r = await client.post("/api/runs", headers=h, json=req)
        assert r.status_code == 201, r.text
        eid = r.json()["executionId"]
        await wait_until(lambda count=i: len(cases) >= count)
        await _await_final(client, h, eid)
        assert sorted(c["config"]["vars"]["amount"] for c in cases) == list(range(i))
        for case in cases:
            assert next(iter(case["config"]["users"].values()))["username"] == sc["y"]
            assert any(a.get("expected") == str(400+i) for a in case["steps"][0]["strategy"])
        ex = (await client.get(f"/api/executions/{eid}", headers=h)).json()
        assert ex["total_runs"] == i and ex["batch_id"] == "s12"
        assert ex["source_revision"] == str(p["scenarioRevision"])
        assert ex["client_ref"] == req["clientRef"]
        again = await client.post("/api/runs", headers=h, json=req)
        assert again.status_code == 409 and again.json()["detail"]["executionId"] == eid
        query = await client.get("/api/executions", headers=h,
                                 params={"batch_id": "s12", "clientRef": f"s12-{i}"})
        assert [x["id"] for x in query.json()["items"]] == [eid]
        assert query.json()["items"][0]["configSummary"]["schemeId"] == s["schemeId"]
    assert await _executions() == 3


async def test_second_dispatch_after_edit_stops_before_persistence(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s12edit")
    h, sid = sc["h"], sc["sid"]
    await _default_row(sc["pid"], sc)
    schemes = [await _create(client, h, sid, name) for name in ("甲", "乙")]
    items = [_item(sid, s) for s in schemes]
    checks = await _check(client, h, items)
    _patch_launch_capture(monkeypatch, [])
    for i in range(2):
        req = _request(items[i], schemes[i], checks[i], i)
        r = await client.post("/api/runs", headers=h, json=req)
        if not i:
            assert r.status_code == 201, r.text
            await _await_final(client, h, r.json()["executionId"])
            await _touch_scenario(client, sc)
        else:
            assert r.status_code == 409 and "scenarioRevision" in r.json()["detail"]["changed"]
    assert await _executions() == 1


async def test_only_explicit_batch_scans_selected_rows(client, plate_mock: PlateMock):  # noqa: F811
    h, _, sid, _ = await _pair(client, "s12row", "sc-s12row", extra=(OTHER,))
    cfg = await _mk_config(client, h, mapping={"maker": OTHER}, circled=(BOUND, OTHER))
    ds = await _dataset(client, h, sid, [{}, {f"@slot.{LABEL}": BOUND}])
    items = []
    for i in range(3):
        scheme = await _create(client, h, sid, f"行{i}",
                               dataSetSelection=[{"datasetId": ds, "rowIndexes": [i]}])
        items.append(_item(sid, scheme, execConfigId=cfg, participantOverrides=[_over(OTHER)]))
    a, b, c, legacy = await _check(client, h, [*items, dict(items[1], schemeBatch=False)])
    assert a["schemeValid"] and a["batchFacts"]["totalRuns"] == 1
    assert not b["schemeValid"] and b["contextError"]["code"] == "participant_override_conflict"
    assert not c["schemeValid"] and c["contextError"]["code"] == "row_index_out_of_range"
    assert legacy["schemeValid"] and not legacy.get("batchFacts")
    assert not b["inputCredential"] and not c["inputCredential"]
    assert await _executions() == 0


async def test_explicit_entry_requires_versioned_new_scheme_and_v2(client, plate_mock: PlateMock):  # noqa: F811
    sc = await _scene(client, "s12kinds")
    h, sid = sc["h"], sc["sid"]
    cfg = await _default_row(sc["pid"], sc)
    path = f"/api/scenarios/{sid}/run-schemes"
    old = (await client.get(path, headers=h)).json()[0]
    scheme = await _create(client, h, sid, "new")
    item = _item(sid, scheme)
    for key in ("execConfigContract", "expectedSchemeUid", "expectedRevision"):
        bad = {k: v for k, v in item.items() if k != key}
        assert (await client.post("/api/run/precheck", headers=h, json=[bad])).status_code == 422
    compat, follow, explicit, legacy = await _check(client, h, [
        _item(sid, old), item, dict(item, execConfigId=cfg),
        {"scenarioId": sid, "schemeId": scheme["schemeId"], "execConfigId": cfg}])
    assert not compat["schemeValid"] and not compat["inputCredential"]
    assert compat["contextError"]["code"] == "scheme_batch_incompatible"
    assert follow["execConfigSource"] == "project_default"
    assert explicit["execConfigSource"] == "project"
    assert follow["envContext"]["environmentId"] == explicit["envContext"]["environmentId"] == sc["e2"]
    # 批 1(统一换用):不带 v2 标记的旧形态请求跟随时也换用(环境与
    # 显式同)—— 证据链(版本对/凭据)仍是 v2 专属,上面 422 三条钉着
    assert legacy["envContext"]["environmentId"] == sc["e2"]
    assert (await client.delete(f"{path}/{scheme['schemeId']}", headers=h)).is_success
    replacement = await _create(client, h, sid, "new")
    assert replacement["schemeId"] == scheme["schemeId"]
    assert replacement["schemeUid"] != scheme["schemeUid"]
    stale, = await _check(client, h, [item])
    assert not stale["schemeValid"] and stale["contextError"]["schemeRecreated"]
    assert not stale["inputCredential"]


async def test_other_user_cannot_check_or_reconcile_private_batch(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    plate_mock.behaviour = "echo"
    sc = await _scene(client, "s12private")
    h, sid = sc["h"], sc["sid"]
    await _default_row(sc["pid"], sc)
    scheme = await _create(client, h, sid, "订单")
    item = _item(sid, scheme)
    check, = await _check(client, h, [item])
    _patch_launch_capture(monkeypatch, [])
    request = _request(item, scheme, check, 1)
    first = await client.post("/api/runs", headers=h, json=request)
    assert first.status_code == 201, first.text
    await _await_final(client, h, first.json()["executionId"])
    outsider = await register_and_login(client, "s12outside", "pw123456")
    other, = await _check(client, outsider, [item])
    assert not other["found"] and not other["inputCredential"] and not other["batchFacts"]
    denied = await client.post("/api/runs", headers=outsider, json=request)
    assert denied.status_code in (403, 404, 422)
    rows = await client.get("/api/executions", headers=outsider,
                            params={"batch_id": "s12", "clientRef": "s12-1"})
    assert rows.json()["items"] == []
    assert await _executions() == 1
