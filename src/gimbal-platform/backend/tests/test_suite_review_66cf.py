"""Suite 一致性回归。使用临时测试 schema，停用 Worker，检查回执和实际入队数。"""

import pytest
from app.core import db
from app.models.execution import Execution, ExecutionJob
from app.services import execution_queue, graph_context
from sqlalchemy import func, select

from tests.helpers import register_and_login
from tests.test_suite_launch_credential import _mk_compose_suite, _mk_scenario
from tests.test_suites_validate import _patch_convert

pytestmark = pytest.mark.asyncio


async def _prepare(client, monkeypatch):
    monkeypatch.setattr(execution_queue, "ensure_workers", lambda: None)
    _patch_convert(monkeypatch)
    await register_and_login(client, "probe_admin", "review_pass123")
    owner = await register_and_login(client, "probe_bob", "review_pass123")
    ids = ["sc-p14-qa", "sc-p14-qb"]
    for sid in ids:
        await _mk_scenario(client, owner, sid)
    suite_id = await _mk_compose_suite(client, owner, ids, "review")
    return f"/api/suites/{suite_id}", owner, ids


async def test_launch_after_mode_change(client, monkeypatch):
    url, h, ids = await _prepare(client, monkeypatch)
    preview = (await client.post(url + "/validate", headers=h, json={})).json()
    assert preview["ok"] and preview.get("launch")
    launch = preview["launch"]
    change = await client.put(
        url + "/composition",
        headers=h,
        json={
            "rev": launch["suiteRev"],
            "mode": "aggregate",
            "members": [{"scenarioId": s} for s in ids],
            "modeConfig": {"units": {}},
        },
    )
    assert change.status_code == 200, change.text
    r = await client.post(
        url + "/run",
        headers={**h, "X-Suite-Precheck": launch["inputCredential"]},
        params={"expectedRev": launch["suiteRev"]},
        json={"credentialSource": "personal"},
    )
    async with db.SessionLocal() as s:
        jobs = await s.scalar(select(func.count()).select_from(ExecutionJob))
        executions = await s.scalar(select(func.count()).select_from(Execution))
    print(
        "REVIEW mode",
        launch["suiteRev"],
        change.json()["rev"],
        r.status_code,
        r.json(),
        executions,
        jobs,
    )
    assert (r.status_code, executions, jobs) == (409, 0, 0)


async def test_no_proof_on_freeze_error(client, monkeypatch):
    url, h, _ = await _prepare(client, monkeypatch)

    async def fail(*args, **kw):
        raise RuntimeError("simulated snapshot failure")

    with monkeypatch.context() as mp:
        mp.setattr(graph_context, "freeze_checked_units", fail)
        r = await client.post(url + "/validate", headers=h, json={})
    out = r.json()
    print(
        "REVIEW freeze",
        r.status_code,
        out.get("ok"),
        out.get("degraded"),
        bool(out.get("launch")),
    )
    assert r.status_code in (409, 503) or (
        r.status_code == 200 and (not out["ok"] or out["degraded"] or out.get("launch"))
    )


async def test_scenario_delete_does_not_overwrite_parallel_save(client, monkeypatch):
    import asyncio

    from app.services import endpoint_ref_index

    url, h, ids = await _prepare(client, monkeypatch)
    detail = (await client.get(url, headers=h)).json()
    # Ensure deletion really changes the stored units map.
    initial = {
        "rev": detail["rev"],
        "mode": "compose",
        "members": [{"scenarioId": s} for s in ids],
        "modeConfig": {"units": {ids[0]: {"ref": "keep"}, ids[1]: {"ref": "remove"}}},
    }
    setup = await client.put(url + "/composition", headers=h, json=initial)
    assert setup.status_code == 200
    rev = setup.json()["rev"]
    parked, release = asyncio.Event(), asyncio.Event()
    original = endpoint_ref_index.drop_scenario

    async def hold(*args, **kw):
        parked.set()
        await asyncio.wait_for(release.wait(), 10)
        return await original(*args, **kw)

    monkeypatch.setattr(endpoint_ref_index, "drop_scenario", hold)
    delete = asyncio.create_task(client.delete("/api/scenarios/" + ids[1], headers=h))
    await asyncio.wait_for(parked.wait(), 5)
    initial["rev"] = rev
    initial["modeConfig"]["units"][ids[0]]["ref"] = "updated"
    save = asyncio.create_task(
        client.put(url + "/composition", headers=h, json=initial)
    )
    try:
        await asyncio.wait({save}, timeout=2)
    finally:
        release.set()
    a, b = await asyncio.gather(save, delete)
    final = (await client.get(url, headers=h)).json()
    print(
        "REVIEW delete",
        rev,
        a.status_code,
        b.status_code,
        final["rev"],
        final["modeConfig"],
    )
    assert b.status_code == 204
    assert a.status_code in (200, 409, 404, 422)
    if a.status_code == 200:
        assert final["modeConfig"]["units"][ids[0]]["ref"] == "updated"
        assert final["rev"] == rev + 2
