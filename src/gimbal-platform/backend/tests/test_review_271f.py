"""Suite aggregate launch and delete/save interleavings, using the test DB."""

import asyncio

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionJob
from app.services import scenario_store
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_suite_launch_credential import _mk_scenario
from tests.test_suite_review_66cf import _prepare

pytestmark = pytest.mark.asyncio


async def _aggregate(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    rev = (await client.get(url, headers=h)).json()["rev"]
    change = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": rev,
            "mode": "aggregate",
            "members": [{"scenarioId": s} for s in ids],
            "modeConfig": {"units": {}},
        },
    )
    assert change.status_code == 200, change.text
    return url, h, ids


@pytest.mark.parametrize("scope", ["full", "only", "legacy"])
async def test_aggregate_unchanged_launch(client, monkeypatch, scope):
    url, h, ids = await _aggregate(client, monkeypatch)
    body = {"only": ids[:1]} if scope == "only" else {}
    out = (
        await client.post(
            url + "/validate",
            headers=h,
            params={"credentialSource": "personal"},
            json=body,
        )
    ).json()
    assert out["ok"] and not out["degraded"] and out["launch"], out
    launch = out["launch"]
    params = {}
    if scope != "legacy":
        h = {**h, "X-Suite-Precheck": launch["inputCredential"]}
        params["expectedRev"] = launch["suiteRev"]
    r = await client.post(
        url + "/run",
        headers=h,
        params=params,
        json={**body, "credentialSource": "personal"},
    )
    async with db.SessionLocal() as s:
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
        executions = await s.scalar(select(func.count()).select_from(Execution))
    expected = 1 if scope == "only" else 2
    assert (r.status_code, executions, jobs) == (201, expected, expected), (
        scope,
        r.status_code,
        r.json(),
        executions,
        jobs,
    )
    assert len(r.json()["started"]) == expected


async def test_delete_while_new_reference_already_being_saved(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    target = "sc-incoming"
    await _mk_scenario(client, h, target)
    rev = (await client.get(url, headers=h)).json()["rev"]
    locked, deleting, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    original = scenario_store.get_row
    execute = AsyncSession.execute

    # Pause a new membership write after the shared scenario lock, before commit.
    async def hold(db, scenario_id, **kwargs):
        row = await original(db, scenario_id, **kwargs)
        if scenario_id == target and kwargs.get("for_share"):
            locked.set()
            await asyncio.wait_for(release.wait(), 10)
        return row

    # The delete has already read its Suite list when it asks for the scenario lock.
    async def observe(self, stmt, *args, **kwargs):
        if (
            locked.is_set()
            and not deleting.is_set()
            and getattr(stmt, "_for_update_arg", None) is not None
        ) and "FROM composer_scenarios" in str(stmt) and "FOR UPDATE" in str(stmt):
            deleting.set()
        return await execute(self, stmt, *args, **kwargs)

    monkeypatch.setattr(scenario_store, "get_row", hold)
    monkeypatch.setattr(AsyncSession, "execute", observe)
    units = {target: {"ref": "tmp"}, ids[0]: {"ref": "start", "needs": [target]}}
    save = asyncio.create_task(
        client.put(
            url + "/composition",
            headers=h,
            json={
                "rev": rev,
                "mode": "compose",
                "members": [{"scenarioId": s} for s in [target, *ids]],
                "modeConfig": {"units": units},
            },
        )
    )
    try:
        await asyncio.wait_for(locked.wait(), 5)
        delete = asyncio.create_task(
            client.delete("/api/scenarios/" + target, headers=h)
        )
        await asyncio.wait_for(deleting.wait(), 5)
    finally:
        release.set()
    a, b = await asyncio.gather(save, delete)
    assert (a.status_code, b.status_code) == (200, 204), (a.text, b.text)
    final = (await client.get(url, headers=h)).json()
    members = [{"scenarioId": m["scenarioId"]} for m in final["members"]]
    assert target not in [m["scenarioId"] for m in members]
    retry = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": final["rev"],
            "mode": final["mode"],
            "members": members,
            "modeConfig": final["modeConfig"],
        },
    )
    assert retry.status_code == 200, (
        rev,
        final["rev"],
        final["modeConfig"],
        retry.text,
    )
    assert final["rev"] == rev + 2
    assert target not in final["modeConfig"]["units"]
    assert target not in final["modeConfig"]["units"][ids[0]].get("needs", [])


async def test_aggregate_precheck_binds_config(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    previews = []
    configs = []
    for name in ("cfg-one", "cfg-two"):
        resp = await client.post("/api/exec-configs", headers=h, json={"name": name})
        resp.raise_for_status()
        cfg = resp.json()["id"]
        configs.append(cfg)
        out = (
            await client.post(
                url + "/validate",
                headers=h,
                params={"credentialSource": "personal"},
                json={"execConfigId": cfg},
            )
        ).json()
        assert out["ok"] and len(out["memberSources"]) == len(ids)
        assert all(
            m["execConfigId"] == cfg and not m["configError"]
            for m in out["memberSources"]
        ), out
        previews.append(out["launch"])
    assert configs[0] != configs[1]
    r = await client.post(
        url + "/run",
        headers={**h, "X-Suite-Precheck": previews[0]["inputCredential"]},
        params={"expectedRev": previews[0]["suiteRev"]},
        json={"credentialSource": "personal", "execConfigId": configs[1]},
    )
    async with db.SessionLocal() as s:
        dispatched = [
            row.get("execConfigId")
            for row in (await s.scalars(select(Execution.config_json))).all()
        ]
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
    assert (r.status_code, dispatched, jobs) == (409, [], 0), (
        configs,
        r.json(),
        dispatched,
        jobs,
    )
    assert previews[0]["inputCredential"] != previews[1]["inputCredential"], configs


async def test_all_aggregate_members_have_invalid_config(client, monkeypatch):
    url, h, ids = await _aggregate(client, monkeypatch)
    r = await client.post(url + "/validate", headers=h, json={"execConfigId": 999999})
    r.raise_for_status()
    out = r.json()
    assert len(out["memberSources"]) == len(ids)
    assert all(m["configError"] for m in out["memberSources"])
    assert not out["ok"] and not out.get("launch")


async def test_deleting_config_must_not_break_unit(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    r = await client.post("/api/exec-configs", headers=h, json={"name": "in-use"})
    r.raise_for_status()
    cfg = r.json()["id"]
    rev = (await client.get(url, headers=h)).json()["rev"]
    units = {ids[0]: {"ref": "a", "execConfigId": cfg}, ids[1]: {"ref": "b"}}
    save = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": rev,
            "mode": "compose",
            "members": [{"scenarioId": s} for s in ids],
            "modeConfig": {"units": units},
        },
    )
    assert save.status_code == 200, save.text
    assert (await client.post(url + "/validate", headers=h, json={})).json()["ok"]
    deletion = await client.delete(f"/api/exec-configs/{cfg}", headers=h)
    after = (await client.post(url + "/validate", headers=h, json={})).json()
    assert deletion.status_code in (204, 409)
    assert after["ok"], (deletion.status_code, after["items"])
