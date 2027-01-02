"""Checks for first-launch inputs, provenance and aggregate consistency."""

import asyncio

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionSnapshot
from app.routers import suites
from app.services import execution_queue, run_dispatcher
from sqlalchemy import select

from tests import test_exec_config_combo_refs as combo
from tests.test_review_9f29 import _receipts, _run, _systems
from tests.test_review_271f import _aggregate
from tests.test_review_fixes_compat_strip import _mk_suite
from tests.test_scenario_composer_plate_integration import (
    plate_mock as _plate_mock_fixture,  # fixture 注册用,测试参数名 plate_mock
)

plate_mock = _plate_mock_fixture

pytestmark = pytest.mark.asyncio


async def _with_combo(client, monkeypatch):
    monkeypatch.setattr(execution_queue, "ensure_workers", lambda: None)
    h, _, sid, _, pid = await combo._setup(client, "revdispatch", "sc-revdispatch")
    cid = (
        await combo._combo(client, h, pid, {"maker": combo.A, "auditor": combo.B})
    ).json()["id"]
    cfg = (await combo._cfg(client, h, pid, [combo._ref(cid)])).json()
    suite = await _mk_suite(client, h, "combo", [sid])
    return f"/api/suites/{suite}", h, sid, cid, cfg


@pytest.mark.parametrize("use_proof", [False, True])
async def test_aggregate_override_round_trip(
    client, monkeypatch, plate_mock, use_proof
):
    plate_mock.behaviour = "echo"
    url, h, sid, _, cfg = await _with_combo(client, monkeypatch)
    body = {
        "execConfigId": cfg["id"],
        "participantOverrides": {
            sid: [{"key": "maker", "service": combo.SVC, "identity": combo.C}]
        },
    }
    preview = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert preview["ok"] and preview.get("launch"), preview
    if use_proof:
        r = await _run(client, url, h, preview, body)
    else:
        r = await client.post(
            url + "/run", headers=h, json={**body, "credentialSource": "personal"}
        )
    assert r.status_code == 201 and len(r.json()["started"]) == 1, r.text
    async with db.SessionLocal() as s:
        record = await s.scalar(select(Execution.config_json))
    assert record["execSlotMap"][combo.L_MAKER] == combo.C
    assert record["participantOverrides"][0]["identity"] == combo.C


@pytest.mark.parametrize("use_proof", [False, True])
async def test_aggregate_provenance(client, monkeypatch, plate_mock, use_proof):
    plate_mock.behaviour = "echo"
    url, h, _, cid, cfg = await _with_combo(client, monkeypatch)
    body = {"execConfigId": cfg["id"]}
    preview = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert preview["ok"] and preview.get("launch"), preview
    if use_proof:
        r = await _run(client, url, h, preview, body)
    else:
        r = await client.post(
            url + "/run", headers=h, json={**body, "credentialSource": "personal"}
        )
    assert r.status_code == 201 and len(r.json()["started"]) == 1, r.text
    async with db.SessionLocal() as s:
        record = await s.scalar(select(Execution.config_json))
        snapshot = await s.scalar(select(ExecutionSnapshot.execution_context_snapshot))
    expected = [{"service": combo.SVC, "comboId": cid, "revision": 1}]
    assert record["execSlotMap"][combo.L_MAKER] == combo.A
    actual = (
        record.get("execConfigSource"),
        record.get("execComboRefs"),
        snapshot["execConfig"].get("revision"),
        snapshot["execConfig"].get("comboRefs"),
        snapshot.get("participantMap"),
    )
    assert actual[:4] == ("project", expected, cfg["revision"], expected), actual
    assert actual[4]


async def test_config_changed_between_read_and_freeze(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    cfg = (
        await client.post(
            "/api/exec-configs",
            headers=h,
            json={"name": "check-freeze", "systems": _systems("before")},
        )
    ).json()
    body = {"execConfigId": cfg["id"]}
    out = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert out["ok"] and out.get("launch")
    # Interleave a real PATCH after reading the final revision, before resolving its values.
    original = suites._resolve_member_config_pair
    edits = []
    count = 0

    async def at_last_claim(*args, **kwargs):
        nonlocal count
        pair = await original(*args, **kwargs)
        count += 1
        if count == len(ids):
            edits.append(
                asyncio.create_task(
                    client.patch(
                        f"/api/exec-configs/{cfg['id']}",
                        headers=h,
                        json={
                            "expectedRevision": cfg["revision"],
                            "systems": _systems("after"),
                        },
                    )
                )
            )
            await asyncio.wait(edits, timeout=2)
        return pair

    monkeypatch.setattr(suites, "_resolve_member_config_pair", at_last_claim)
    r = await _run(client, url, h, out, body)
    assert len(edits) == 1 and (await edits[0]).status_code == 200
    rows, jobs = await _receipts()
    assert (r.status_code, rows, jobs) in [
        (409, [], 0),
        (201, [(cfg["id"], {"fin.order": {"$.pv": "before"}})] * 2, 2),
    ], (r.status_code, rows, jobs)


async def test_new_project_default_mid_batch(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    pid = (await client.get(url, headers=h)).json()["projectId"]
    preview = (await client.post(url + "/validate", headers=h)).json()
    assert preview["ok"] and all(
        m["execConfigId"] is None for m in preview["memberSources"]
    )
    original = run_dispatcher.dispatch_run
    writes = []
    count = 0

    async def at_second(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            writes.append(
                asyncio.create_task(
                    combo._cfg(client, h, pid, _systems("new"), is_default=True)
                )
            )
            await asyncio.wait(writes, timeout=2)
        return await original(*args, **kwargs)

    monkeypatch.setattr(run_dispatcher, "dispatch_run", at_second)
    r = await _run(client, url, h, preview, {})
    assert len(writes) == 1
    created = await writes[0]
    assert created.status_code == 201, created.text
    rows, jobs = await _receipts()
    assert created.json()["isDefault"]
    assert (
        r.status_code == 201
        and jobs == len(ids)
        and all(cid is None and not carry for cid, carry in rows)
    ), (r.status_code, rows, jobs)


async def test_scenario_edited_before_second_dispatch(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    path = "/api/scenarios/" + ids[1]
    draft = (await client.get(path + "/draft", headers=h)).json()
    assert draft["definition"]["config"]["vars"]["customer_id"] == "261"
    draft["definition"]["config"]["vars"]["customer_id"] = "777"
    preview = (await client.post(url + "/validate", headers=h)).json()
    assert preview["ok"]
    original = run_dispatcher.dispatch_run
    writes = []
    count = 0

    async def at_second(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            writes.append(asyncio.create_task(client.put(path, headers=h, json=draft)))
            await asyncio.wait(writes, timeout=2)
        return await original(*args, **kwargs)

    monkeypatch.setattr(run_dispatcher, "dispatch_run", at_second)
    r = await _run(client, url, h, preview, {})
    assert len(writes) == 1 and (await writes[0]).status_code == 200
    async with db.SessionLocal() as s:
        data = (await s.scalars(select(ExecutionSnapshot.source_snapshot))).all()
    customers = [v["definition"]["config"]["vars"]["customer_id"] for v in data]
    _, jobs = await _receipts()
    assert customers == ["261", "261"] and jobs == 2, (
        r.status_code,
        customers,
        jobs,
        r.json(),
    )


async def test_aggregate_edited_after_version_check(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    path = "/api/scenarios/" + ids[0]
    draft = (await client.get(path + "/draft", headers=h)).json()
    assert draft["definition"]["config"]["vars"]["customer_id"] == "261"
    draft["definition"]["config"]["vars"]["customer_id"] = "777"
    preview = (await client.post(url + "/validate", headers=h)).json()
    assert preview["ok"]
    # Change the first member after the proof comparison, before member rows are reloaded.
    original = suites._aggregate_scen_rows
    writes = []

    async def after_check(*args, **kwargs):
        writes.append(asyncio.create_task(client.put(path, headers=h, json=draft)))
        await asyncio.wait(writes, timeout=2)
        return await original(*args, **kwargs)

    monkeypatch.setattr(suites, "_aggregate_scen_rows", after_check)
    r = await _run(client, url, h, preview, {})
    assert len(writes) == 1 and (await writes[0]).status_code == 200
    async with db.SessionLocal() as s:
        data = (await s.scalars(select(ExecutionSnapshot.source_snapshot))).all()
    customers = [v["definition"]["config"]["vars"]["customer_id"] for v in data]
    _, jobs = await _receipts()
    assert (r.status_code, customers, jobs) in [
        (409, [], 0),
        (201, ["261", "261"], 2),
    ], (r.status_code, customers, jobs)


@pytest.mark.parametrize("proof", [False, True])
async def test_blocked_participant_in_mixed_batch(
    client, monkeypatch, plate_mock, proof
):
    from tests.test_suite_launch_credential import _mk_scenario

    plate_mock.behaviour = "echo"
    monkeypatch.setattr(execution_queue, "ensure_workers", lambda: None)
    h, _, sid, _, pid = await combo._setup(client, "partcheck", "sc-blocked")
    cid = (await combo._combo(client, h, pid, {"maker": combo.A})).json()["id"]
    cfg = (await combo._cfg(client, h, pid, [combo._ref(cid)])).json()
    other = "sc-ok"
    await _mk_scenario(client, h, other)
    suite = await _mk_suite(client, h, "mixed", [sid, other])
    url = f"/api/suites/{suite}"
    body = {"execConfigId": cfg["id"]}
    out = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert (
        out["ok"]
        and out["memberSources"][0]["blocked"]
        and not out["memberSources"][1]["blocked"]
    ), out
    if proof:
        r = await _run(client, url, h, out, body)
    else:
        r = await client.post(url + "/run", headers=h, json=body)
    assert (
        r.status_code == 201
        and len(r.json()["started"]) == 1
        and r.json()["skipped"][0]["scenarioId"] == sid
    ), r.text

    assert r.json()["skipped"][0]["reason"] == "participant_unmapped", r.text
