"""Aggregate launch consistency, composition edge cases and concurrent deletion."""

import asyncio

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionSnapshot
from app.routers import exec_configs
from app.services import execution_queue, run_dispatcher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests import test_exec_config_combo_refs as combo
from tests.test_review_9f29 import _receipts, _run, _systems
from tests.test_review_271f import _aggregate
from tests.test_review_fixes_compat_strip import _mk_suite
from tests.test_scenario_composer_plate_integration import plate_mock  # noqa: F401
from tests.test_suite_launch_credential import _mk_scenario
from tests.test_suite_review_66cf import _prepare

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("changed", [False, True])
async def test_aggregate_combo_revision(client, monkeypatch, plate_mock, changed):  # noqa: F811
    plate_mock.behaviour = "echo"
    monkeypatch.setattr(execution_queue, "ensure_workers", lambda: None)
    h, _, sid, _, pid = await combo._setup(client, "revcombo", "sc-rc")
    cid = (
        await combo._combo(client, h, pid, {"maker": combo.A, "auditor": combo.B})
    ).json()["id"]
    cfg = (await combo._cfg(client, h, pid, [combo._ref(cid)])).json()["id"]
    suite = await _mk_suite(client, h, "combo", [sid])
    url = f"/api/suites/{suite}"
    body = {"execConfigId": cfg}
    preview = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert preview["ok"] and preview.get("launch"), preview
    if changed:
        update = await combo._patch_combo(
            client, h, pid, cid, {"maker": combo.C, "auditor": combo.B}
        )
        assert update.status_code == 200, update.text
    r = await _run(client, url, h, preview, body)
    async with db.SessionLocal() as s:
        rows = (await s.scalars(select(Execution.config_json))).all()
    actual = [(row.get("execSlotMap"), row.get("execComboRefs")) for row in rows]
    _, jobs = await _receipts()
    if changed:
        assert (r.status_code, actual, jobs) == (409, [], 0), (
            r.status_code,
            actual,
            jobs,
            r.json(),
        )
    else:
        assert (r.status_code, jobs) == (201, 1), r.text
        assert actual[0][0][combo.L_MAKER] == combo.A


@pytest.mark.parametrize("edit_before_member", [1, 2])
async def test_no_config_drift_during_aggregate_dispatch(
    client, monkeypatch, edit_before_member
):
    url, h, ids = await _aggregate(client, monkeypatch)
    cfg = (
        await client.post(
            "/api/exec-configs",
            headers=h,
            json={"name": "in-flight", "systems": _systems("before")},
        )
    ).json()
    body = {"execConfigId": cfg["id"]}
    out = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert out["ok"] and out["launch"]
    real = run_dispatcher.dispatch_run
    calls = 0
    edits = []

    async def dispatch(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == edit_before_member:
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
        return await real(*args, **kwargs)

    monkeypatch.setattr(run_dispatcher, "dispatch_run", dispatch)
    r = await _run(client, url, h, out, body)
    assert len(edits) == 1
    update = await edits[0]
    assert update.status_code == 200, update.text
    rows, jobs = await _receipts()
    if r.status_code == 409:
        assert (rows, jobs) == ([], 0)
    else:
        assert r.status_code == 201, r.text
        expected = (cfg["id"], {"fin.order": {"$.pv": "before"}})
        assert rows == [expected] * len(ids) and jobs == len(ids), (
            edit_before_member,
            r.status_code,
            rows,
            jobs,
        )


async def test_aggregate_without_main_members(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    rev = (await client.get(url, headers=h)).json()["rev"]
    r = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": rev,
            "mode": "aggregate",
            "members": [
                {"scenarioId": ids[0], "role": "before"},
                {"scenarioId": ids[1], "role": "after"},
            ],
            "modeConfig": {"units": {}},
        },
    )
    if r.status_code == 422:
        return
    assert r.status_code == 200, r.text
    out = (await client.post(url + "/validate", headers=h)).json()
    if out["ok"] and out.get("launch"):
        r = await _run(client, url, h, out, {})
        pytest.fail(
            str(
                (
                    out["unitCount"],
                    out["items"],
                    r.status_code,
                    r.json(),
                    await _receipts(),
                )
            )
        )
    assert not out["ok"] and not out.get("launch")


async def test_null_units_is_normalized_or_rejected(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    rev = (await client.get(url, headers=h)).json()["rev"]
    r = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": rev,
            "mode": "compose",
            "members": [{"scenarioId": sid} for sid in ids],
            "modeConfig": {"units": None},
        },
    )
    assert r.status_code in (200, 422), r.text


async def test_two_overlapping_config_deletions(client, monkeypatch):
    _, h, _ = await _prepare(client, monkeypatch)
    cfg = (
        await client.post("/api/exec-configs", headers=h, json={"name": "delete-twice"})
    ).json()
    url = f"/api/exec-configs/{cfg['id']}"
    original = exec_configs._access_write
    barrier = asyncio.Barrier(2)

    async def authorized(*args, **kwargs):
        row = await original(*args, **kwargs)
        try:
            await asyncio.wait_for(barrier.wait(), 2)
        except TimeoutError:
            await barrier.abort()
        except asyncio.BrokenBarrierError:
            pass
        return row

    monkeypatch.setattr(exec_configs, "_access_write", authorized)
    results = await asyncio.gather(
        client.delete(url, headers=h),
        client.delete(url, headers=h),
        return_exceptions=True,
    )
    statuses = [getattr(x, "status_code", repr(x)) for x in results]
    assert 204 in statuses and all(c in (204, 404, 409) for c in statuses), statuses


async def test_aggregate_changed_scenario_definition(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    body = {"only": ids[:1]}
    first = (await client.post(url + "/validate", headers=h, json=body)).json()
    assert first["ok"] and first.get("launch")
    path = "/api/scenarios/" + ids[0]
    draft = (await client.get(path + "/draft", headers=h)).json()
    assert draft["definition"]["config"]["vars"]["customer_id"] == "261"
    draft["definition"]["config"]["vars"]["customer_id"] = "777"
    edit = await client.put(path, headers=h, json=draft)
    assert edit.status_code == 200, edit.text
    second = (await client.post(url + "/validate", headers=h, json=body)).json()
    r = await _run(client, url, h, first, body)
    async with db.SessionLocal() as s:
        snapshots = (await s.scalars(select(ExecutionSnapshot.source_snapshot))).all()
    customers = [
        row["definition"]["config"]["vars"]["customer_id"] for row in snapshots
    ]
    _, jobs = await _receipts()
    assert (r.status_code, customers, jobs) == (409, [], 0), (
        first["launch"] == second.get("launch"),
        r.status_code,
        customers,
        jobs,
    )


async def test_scenario_delete_retry_limit_is_conflict(client, monkeypatch):
    # A new reference commits just before each lock acquisition, over four attempts.
    _, h, _ = await _prepare(client, monkeypatch)
    target = "sc-retry"
    await _mk_scenario(client, h, target)
    pending = []
    for n in range(4):
        suite = await client.post("/api/suites", headers=h, json={"name": f"retry-{n}"})
        suite.raise_for_status()
        pending.append(suite.json()["suiteId"])
    original = AsyncSession.execute

    async def add_before_lock(self, stmt, *a, **kw):
        lock = getattr(stmt, "_for_update_arg", None)
        if (
            pending
            and lock is not None
            and not lock.read
            and "FROM composer_scenarios" in str(stmt)
        ):
            suite_id = pending.pop()
            added = await client.post(
                f"/api/suites/{suite_id}/members",
                headers=h,
                json={"scenarioIds": [target]},
            )
            assert added.status_code == 200, added.text
        return await original(self, stmt, *a, **kw)

    monkeypatch.setattr(AsyncSession, "execute", add_before_lock)
    r = await client.delete("/api/scenarios/" + target, headers=h)
    assert r.status_code in (204, 409), r.text
    if r.status_code == 409:
        assert (
            await client.get("/api/scenarios/" + target, headers=h)
        ).status_code == 200
