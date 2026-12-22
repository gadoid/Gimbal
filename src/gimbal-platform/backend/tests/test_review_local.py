"""Regression probes for 06048a88. Only synthetic accounts and a fake engine."""

import copy
import json

import pytest
from app.services import execution_context as ec
from app.services import scenario_store

from tests import test_execution_context_snapshot as c
from tests import test_orchestration_context_snapshot as g
from tests.test_execution_context_snapshot import plate_mock  # noqa: F401
from tests.test_execution_context_snapshot import worker_gate as case_gate  # noqa: F401
from tests.test_orchestration_context_snapshot import worker_gate as graph_gate  # noqa: F401
from tests.test_precheck_dispatch_consistency import _env


@pytest.mark.parametrize("change", ["password", "envId", "system"])
async def test_only_same_coordinate_password_rotation_is_allowed(
    client,
    plate_mock,  # noqa: F811
    case_gate,  # noqa: F811
    monkeypatch,
    change,
):
    plate_mock.behaviour = "echo"
    sc = await c._pair(client, "revcase", "sc-rev-case")
    cases = []
    c._patch_launch_capture(monkeypatch, cases)
    eid = await c._launch(client, sc)
    await case_gate.hold()
    patch = {"password": "synthetic-review-value"}
    if change == "envId":
        patch[change] = await _env("review-other")
    if change == "system":
        patch[change] = "review-other-system"
    r = await client.patch(f"/api/auths/{sc.id_a}", headers=sc.h, json=patch)
    assert r.status_code == 200, r.status_code
    case_gate.open()
    ex = await c._wait_terminal(eid)
    if change == "password":
        assert (
            ex.status == "done"
            and cases[0]["config"]["users"][sc.a]["password"] == patch["password"]
        )
    else:
        wrong_destination = bool(
            cases
            and cases[0]["config"]["users"][sc.a]["url"] == sc.login
            and cases[0]["config"]["users"][sc.a]["password"] == patch["password"]
        )
        assert not wrong_destination, (ex.status, change, wrong_destination)
        assert ex.status == "failed" and not cases


@pytest.mark.parametrize("entry", ["suite", "graph"])
async def test_legacy_users_are_excluded_from_both_copies(
    client,
    plate_mock,  # noqa: F811
    graph_gate,  # noqa: F811
    monkeypatch,
    entry,
):
    user = "reviewold"
    h, _uid, a, b = await g._same_label_two_units(client, user, *g._sids("old"))
    async with g.db_module.SessionLocal() as db:
        s = await scenario_store.get_row(db, b)
        d = copy.deepcopy(s.payload)
        d["definition"]["config"]["users"] = {
            "old": {"username": "sample", "password": "review-sentinel-only"}
        }
        s.payload = d
        await db.commit()
    g._patch_pipeline(monkeypatch, g._events(("a", "passed"), ("b", "passed")))
    eid = await g._launch(client, h, entry, {a: "a", b: "b"}, user)
    await graph_gate.hold()
    payload, row = await g._frozen(eid)
    flags = ["review-sentinel-only" in json.dumps(obj) for obj in (payload["args"]["context"], row)]
    graph_gate.open()
    await g._wait_final(eid)
    assert flags == [False, False], flags


@pytest.mark.parametrize("entry", ["suite", "graph"])
@pytest.mark.parametrize("when", [0, 1, 2])
async def test_same_default_config_is_coherent_across_units(
    client,
    plate_mock,  # noqa: F811
    monkeypatch,
    entry,
    when,
):
    user = "rvconcur"
    h, _uid, a, b = await g._same_label_two_units(client, user, *g._sids("concur"))
    pid = await g._scenario_project_id(a)
    launched = g._patch_pipeline(monkeypatch, g._events(("a", "passed"), ("b", "passed")))
    real = ec.resolve_effective_context
    # Swap the mapping between units (1), just before freeze (2), or never (0).
    count = 0

    async def pause(*args, **kwargs):
        nonlocal count
        ctx = await real(*args, **kwargs)
        if g.SHARED in ctx.auth_aliases:
            count += 1
            if count == when:
                await g._set_project_default_mapping(pid, {"maker": g.OTHER, "checker": g.BOUND})
        return ctx

    monkeypatch.setattr(ec, "resolve_effective_context", pause)
    eid = await g._launch(client, h, entry, {a: "a", b: "b"}, user)
    ex = await g._wait_final(eid)
    assert ex.status == "done"
    _, snap = await g._frozen(eid)
    units = g._units(snap)
    actual = g._dispatched(launched)
    mapping = units["a"]["execConfig"]["projection"]["systems"][0]["participants"]
    assert len(set(actual.values())) == 2, (entry, when, actual, mapping)
    for ref, role in (("a", "maker"), ("b", "checker")):
        assert units[ref]["slotMap"][g.SHARED] == mapping[role], (entry, when, actual, mapping)
        assert actual[ref] == f"{user}-{mapping[role]}"
