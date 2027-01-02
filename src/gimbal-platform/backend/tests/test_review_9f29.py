"""Regression tests for Suite launch inputs and concurrent edits."""

import asyncio

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionJob
from app.services import exec_config, scenario_store
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_project_space_transfer_concurrency import _wait_blocked_by
from tests.test_review_271f import _aggregate
from tests.test_suite_launch_credential import _mk_scenario
from tests.test_suite_review_66cf import _prepare
from tests.test_suites_validate import _mk, _mk_suite

pytestmark = pytest.mark.asyncio


async def _run(client, url, h, preview, body):
    launch = preview["launch"]
    return await client.post(
        url + "/run",
        headers={**h, "X-Suite-Precheck": launch["inputCredential"]},
        params={"expectedRev": launch["suiteRev"]},
        json={**body, "credentialSource": "personal"},
    )


async def _receipts():
    async with db.SessionLocal() as s:
        rows = (await s.scalars(select(Execution.config_json))).all()
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
        return [
            (r.get("execConfigId"), r.get("execCarryOverrides")) for r in rows
        ], jobs


@pytest.mark.parametrize("variant", ["web-full", "web-only", "explicit-personal"])
async def test_personal_launch_contract(client, monkeypatch, variant):
    # SuiteRunPreflight omits the default source for validate and emits personal for run.
    url, h, ids = await _aggregate(client, monkeypatch)
    body = {"only": ids[:1]} if variant == "web-only" else {}
    params = {"credentialSource": "personal"} if variant == "explicit-personal" else {}
    r = await client.post(
        url + "/validate", headers=h, params=params, json=body or None
    )
    r.raise_for_status()
    out = r.json()
    assert out["ok"] and not out["degraded"] and out["launch"], out
    assert all(m["credentialSource"] == "personal" for m in out["memberSources"])
    r = await _run(client, url, h, out, body)
    rows, jobs = await _receipts()
    n = 1 if body else len(ids)
    assert (r.status_code, len(rows), jobs) == (201, n, n), (
        variant,
        r.status_code,
        r.json(),
        rows,
        jobs,
    )


def _systems(value):
    return [{"service": "fin.order", "bindings": {}, "carryOverrides": {"$.pv": value}}]


async def test_same_config_id_changed_content(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    cfg = await client.post(
        "/api/exec-configs",
        headers=h,
        json={"name": "rev-check", "systems": _systems("before")},
    )
    cfg.raise_for_status()
    cid = cfg.json()["id"]
    rev = cfg.json()["revision"]
    body = {"execConfigId": cid}

    async def preview():
        r = await client.post(
            url + "/validate",
            headers=h,
            params={"credentialSource": "personal"},
            json=body,
        )
        r.raise_for_status()
        out = r.json()
        assert out["ok"] and len(out["memberSources"]) == len(ids)
        assert all(
            m["execConfigId"] == cid and not m["configError"]
            for m in out["memberSources"]
        )
        return out

    first = await preview()
    changed = await client.patch(
        f"/api/exec-configs/{cid}",
        headers=h,
        json={"expectedRevision": rev, "systems": _systems("after")},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["revision"] > rev
    second = await preview()
    r = await _run(client, url, h, first, body)
    rows, jobs = await _receipts()
    assert (r.status_code, rows, jobs) == (409, [], 0), (
        rev,
        changed.json()["revision"],
        first["launch"] == second["launch"],
        r.status_code,
        r.json(),
        rows,
        jobs,
    )


async def test_delete_config_racing_first_suite_reference(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    cfg = await client.post("/api/exec-configs", headers=h, json={"name": "race"})
    cfg.raise_for_status()
    cid = cfg.json()["id"]
    rev = (await client.get(url, headers=h)).json()["rev"]
    original = exec_config.suite_unit_reference_count
    checked, release = asyncio.Event(), asyncio.Event()

    async def hold(*args, **kw):
        n = await original(*args, **kw)
        checked.set()
        await asyncio.wait_for(release.wait(), 10)
        return n

    monkeypatch.setattr(exec_config, "suite_unit_reference_count", hold)
    delete = asyncio.create_task(client.delete(f"/api/exec-configs/{cid}", headers=h))
    try:
        await asyncio.wait_for(checked.wait(), 5)
        save = asyncio.create_task(
            client.put(
                url + "/composition",
                headers=h,
                json={
                    "rev": rev,
                    "mode": "compose",
                    "members": [{"scenarioId": s} for s in ids],
                    "modeConfig": {
                        "units": {
                            ids[0]: {"ref": "a", "execConfigId": cid},
                            ids[1]: {"ref": "b"},
                        }
                    },
                },
            )
        )
        await asyncio.wait({save}, timeout=2)
    finally:
        release.set()
    a, b = await asyncio.gather(save, delete)
    out = (await client.post(url + "/validate", headers=h, json={})).json()
    assert a.status_code in (200, 404, 409, 422) and b.status_code in (204, 409)
    assert out["ok"], (a.status_code, b.status_code, out["items"])


async def test_all_unbound(client, monkeypatch):
    _, h, _ = await _prepare(client, monkeypatch)
    sid = await _mk_suite(
        client,
        h,
        "unbound",
        mode="aggregate",
        units={"sc-va": {"ref": "a"}, "sc-vb": {"ref": "b"}},
    )
    url = f"/api/suites/{sid}"
    out = (
        await client.post(
            url + "/validate", headers=h, params={"credentialSource": "personal"}
        )
    ).json()
    assert any(i["code"] == "unbound_services" for i in out["items"])
    launch_result = None
    if out["ok"] and out.get("launch"):
        r = await _run(client, url, h, out, {})
        launch_result = (r.status_code, r.json(), await _receipts())
    assert not out["ok"] and not out.get("launch"), launch_result


async def test_second_write_during_delete_rescan(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    target = "sc-rescan"
    await _mk_scenario(client, h, target)
    rev = (await client.get(url, headers=h)).json()["rev"]
    original = scenario_store.get_row
    execute = AsyncSession.execute
    first_locked, first_go, delete_locked, delete_go = [
        asyncio.Event() for _ in range(4)
    ]
    pids = {}

    async def hold(s, scenario_id, **kw):
        row = await original(s, scenario_id, **kw)
        if scenario_id == target and kw.get("for_share") and not first_locked.is_set():
            pids["first"] = await s.scalar(select(func.pg_backend_pid()))
            first_locked.set()
            await asyncio.wait_for(first_go.wait(), 10)
        return row

    async def pause_after_lock(self, stmt, *args, **kw):
        result = await execute(self, stmt, *args, **kw)
        if (
            first_locked.is_set()
            and not delete_locked.is_set()
            and getattr(stmt, "_for_update_arg", None) is not None
            and "FROM composer_scenarios" in str(stmt)
            and "FOR UPDATE" in str(stmt)
            and not stmt._for_update_arg.read
        ):
            pids["delete"] = await self.scalar(select(func.pg_backend_pid()))
            delete_locked.set()
            await asyncio.wait_for(delete_go.wait(), 10)
        return result

    monkeypatch.setattr(scenario_store, "get_row", hold)
    monkeypatch.setattr(AsyncSession, "execute", pause_after_lock)

    async def edit(version):
        return await client.put(
            url + "/composition",
            headers=h,
            json={
                "rev": version,
                "mode": "compose",
                "members": [{"scenarioId": s} for s in [target, *ids]],
                "modeConfig": {"units": {target: {"ref": "added"}}},
            },
        )

    # First write adds a reference after delete read its original list.
    # A second write takes the Suite lock before delete revisits that list.
    tasks = [asyncio.create_task(edit(rev))]
    try:
        await asyncio.wait_for(first_locked.wait(), 5)
        tasks.append(
            asyncio.create_task(client.delete("/api/scenarios/" + target, headers=h))
        )
        await _wait_blocked_by(pids["first"], timeout=5)
        first_go.set()
        await asyncio.wait_for(delete_locked.wait(), 5)
        assert (await tasks[0]).status_code == 200
        tasks.append(asyncio.create_task(edit(rev + 1)))
        await _wait_blocked_by(pids["delete"], timeout=5)
    finally:
        first_go.set()
        delete_go.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)
    status = [getattr(x, "status_code", str(x)[:210]) for x in results]
    assert all(isinstance(code, int) and code < 500 for code in status), status
    assert status[1] in (204, 409)
    assert status[2] in (200, 404, 409, 422)


async def test_one_runnable_member_still_starts(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    await _mk(client, h, "sc-unbound")
    rev = (await client.get(url, headers=h)).json()["rev"]
    r = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": rev,
            "mode": "aggregate",
            "members": [{"scenarioId": s} for s in [ids[0], "sc-unbound"]],
            "modeConfig": {"units": {}},
        },
    )
    assert r.status_code == 200, r.text
    out = (
        await client.post(
            url + "/validate", headers=h, params={"credentialSource": "personal"}
        )
    ).json()
    assert out["ok"] and out.get("launch"), out
    r = await _run(client, url, h, out, {})
    rows, jobs = await _receipts()
    assert (r.status_code, len(rows), jobs) == (201, 1, 1), r.text
    assert r.json()["skipped"] == [
        {"scenarioId": "sc-unbound", "reason": "address_missing"}
    ]
