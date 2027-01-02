"""Regression coverage for Suite membership changes and launch after preflight."""

import asyncio

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionJob
from app.services import endpoint_ref_index
from sqlalchemy import func, select

from tests.test_suite_launch_credential import _mk_scenario
from tests.test_suite_review_66cf import _prepare

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("new_mode", ["compose", "aggregate"])
async def test_aggregate_preview_must_match_launch(client, monkeypatch, new_mode):
    url, h, ids = await _prepare(client, monkeypatch)
    rev = (await client.get(url, headers=h)).json()["rev"]

    async def change(mode, rev):
        r = await client.put(
            url + "/composition",
            headers=h,
            json={
                "rev": rev,
                "mode": mode,
                "members": [{"scenarioId": sid} for sid in ids],
                "modeConfig": {"units": {}},
            },
        )
        assert r.status_code == 200, r.text
        return r.json()["rev"]

    rev = await change("aggregate", rev)
    out = (await client.post(url + "/validate", headers=h, json={})).json()
    assert out["ok"] and not out["degraded"] and out["mode"] == "aggregate"
    if new_mode == "aggregate":
        await _mk_scenario(client, h, "sc-after-preview")
        ids.append("sc-after-preview")
    new_rev = await change(new_mode, rev)
    # Forward exactly the evidence supplied by preflight, as the Web client does.
    launch = out.get("launch")
    headers = dict(h)
    params = {}
    if launch:
        headers["X-Suite-Precheck"] = launch["inputCredential"]
        params["expectedRev"] = launch["suiteRev"]
    r = await client.post(
        url + "/run",
        headers=headers,
        params=params,
        json={"credentialSource": "personal"},
    )
    async with db.SessionLocal() as s:
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
        executions = await s.scalar(select(func.count()).select_from(Execution))
    print(
        "REVIEW reverse",
        new_mode,
        rev,
        new_rev,
        bool(launch),
        r.status_code,
        r.json(),
        executions,
        jobs,
    )
    assert (r.status_code, executions, jobs) == (409, 0, 0)


async def test_link_new_member_during_scenario_delete(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    target = "sc-new-member"
    await _mk_scenario(client, h, target)
    rev = (await client.get(url, headers=h)).json()["rev"]
    parked, release = asyncio.Event(), asyncio.Event()
    original = endpoint_ref_index.drop_scenario

    async def hold(*args, **kw):
        parked.set()
        await asyncio.wait_for(release.wait(), 10)
        return await original(*args, **kw)

    monkeypatch.setattr(endpoint_ref_index, "drop_scenario", hold)
    delete = asyncio.create_task(client.delete("/api/scenarios/" + target, headers=h))
    await asyncio.wait_for(parked.wait(), 5)
    units = {target: {"ref": "temp"}, ids[0]: {"ref": "existing", "needs": [target]}}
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
        await asyncio.wait({save}, timeout=2)
    finally:
        release.set()
    a, b = await asyncio.gather(save, delete)
    final = (await client.get(url, headers=h)).json()
    actual = final["modeConfig"].get("units", {})
    member_ids = [m["scenarioId"] for m in final["members"]]
    validate = (await client.post(url + "/validate", headers=h, json={})).json()
    print(
        "REVIEW new member",
        rev,
        a.status_code,
        b.status_code,
        final["rev"],
        member_ids,
        actual,
        validate.get("ok"),
        [i.get("code") for i in validate.get("items", [])],
    )
    assert b.status_code == 204
    assert a.status_code in (200, 404, 409, 422)
    assert target not in member_ids
    retry = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": final["rev"],
            "mode": final["mode"],
            "members": [{"scenarioId": sid} for sid in member_ids],
            "modeConfig": final["modeConfig"],
        },
    )
    print("REVIEW resave", retry.status_code, retry.json().get("detail"))
    assert retry.status_code == 200, retry.text
    assert target not in actual
    assert target not in actual.get(ids[0], {}).get("needs", [])
    if a.status_code == 200:
        assert final["rev"] == rev + 2


async def test_aggregate_member_added_after_preview(client, monkeypatch):
    """P1-07(复现实验二):聚合预检 2 成员 → 新增成员 C → 旧凭据发起
    → 409 零执行(用户只预检了两个场景,不得产生三个执行任务)。"""
    url, h, ids = await _prepare(client, monkeypatch)
    rev = (await client.get(url, headers=h)).json()["rev"]
    r = await client.put(url + "/composition", headers=h, json={
        "rev": rev, "mode": "aggregate",
        "members": [{"scenarioId": s} for s in ids],
        "modeConfig": {"units": {}}})
    assert r.status_code == 200, r.text
    out = (await client.post(url + "/validate", headers=h, json={})).json()
    assert out["ok"] and out["mode"] == "aggregate", out
    launch = out.get("launch")
    assert launch and launch.get("inputCredential"), "聚合预检必须签发凭据(P1-07)"

    # 预检之后新增成员 C(另一用户视角的成员变化,同一属主操作等价)
    await _mk_scenario(client, h, "sc-extra-member")
    r = await client.post(url + "/members", headers=h,
                          json={"scenarioIds": ["sc-extra-member"]})
    assert r.status_code == 200, r.text

    r = await client.post(
        url + "/run",
        headers={**h, "X-Suite-Precheck": launch["inputCredential"]},
        params={"expectedRev": launch["suiteRev"]},
        json={"credentialSource": "personal"},
    )
    async with db.SessionLocal() as s:
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
        executions = await s.scalar(select(func.count()).select_from(Execution))
    assert (r.status_code, executions, jobs) == (409, 0, 0), (
        f"旧凭据不得按新成员清单发起:{r.status_code} {r.json()}")
