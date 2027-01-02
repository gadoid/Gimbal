"""P1-04(第八轮评审):首次执行绑定预检确认的执行配置。

修前(评审 §6.3):首发发起(POST /suites/{id}/run 编排模式)不带任何
预检凭据 —— 预检通过与正式派发之间编排/单元配置/映射可以变化,用户
确认的配置与实际入队的不一致(预检 [a=1, b=1] → 修改单元 a 的
execConfigId → 实际入队 [a=2, b=1])。重跑(rerun-failed)已有
``X-Suite-Precheck`` 凭据机制;用户裁决:首发复用同一机制。

修后契约:
* validate(非 replay、编排模式)通过时回包带 ``launch.inputCredential`` +
  ``launch.suiteRev``(HMAC 绑 user/suite/rev/graph_spec/快照,execution_id=0);
* 发起带 ``expectedRev`` + ``X-Suite-Precheck``:派发前与实际拼装的
  graph_spec + 冻结快照现算签名比对 —— 预检后改编排/单元配置 → 409
  ``precheck_input_changed``,不建执行行;
* 不带凭据 = 旧客户端,不参与(与单场景 v2 同哲学)。
"""
from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import make_draft, register_and_login
from tests.test_suites_validate import _patch_convert

STEPS = [{
    "call": {"view_hints": {"endpoint_id": "fin.order.add"}},
    "request": {"body": {"customer_id": "${var.customer_id}"}},
}]


async def _mk_scenario(client: AsyncClient, headers: dict, sid: str) -> None:
    draft = make_draft(sid, steps=STEPS)
    draft["definition"]["config"] = {
        "timePolicy": {"kind": "record"},
        "vars": {"customer_id": "261"},
    }
    r = await client.post("/api/scenarios", headers=headers, json=draft)
    assert r.status_code in (200, 201), r.text


async def _mk_compose_suite(
    client: AsyncClient, headers: dict, sids: list[str], name: str,
) -> int:
    r = await client.post("/api/suites", headers=headers,
                          json={"name": name, "description": ""})
    assert r.status_code == 201, r.text
    suite_id = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{suite_id}/members", headers=headers,
                          json={"scenarioIds": sids})
    assert r.status_code == 200, r.text
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=headers,
                         json={"rev": r.json()["rev"], "mode": "compose",
                               "members": [{"scenarioId": s} for s in sids],
                               "modeConfig": {"units": {}}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_validate_launch_credential_issued_and_gates_changes(
    client: AsyncClient, monkeypatch,
) -> None:
    """首发预检签发凭据;预检后改编排 → 旧凭据 409、零执行行。"""
    await register_and_login(client, "p14_admin", "p14_admin_pass123")
    _patch_convert(monkeypatch)
    bob = await register_and_login(client, "p14_bob", "p14_bob_pass123")
    await _mk_scenario(client, bob, "sc-p14-a")
    await _mk_scenario(client, bob, "sc-p14-b")
    sid = await _mk_compose_suite(
        client, bob, ["sc-p14-a", "sc-p14-b"], "首发凭据组")

    # 预检:通过 → 回包带 launch.inputCredential
    r = await client.post(f"/api/suites/{sid}/validate", headers=bob, json={})
    assert r.status_code == 200, r.text
    out = r.json()
    launch = out.get("launch")
    assert launch and launch.get("inputCredential"), (
        "首发预检(编排、无 error)必须签发 launch.inputCredential(P1-04)")
    rev0 = launch["suiteRev"]

    # 预检之后修改编排(改单元 needs 结构 —— graph_spec 变化使凭据失效)
    r = await client.put(f"/api/suites/{sid}/composition", headers=bob, json={
        "rev": rev0, "mode": "compose",
        "members": [{"scenarioId": "sc-p14-a"}, {"scenarioId": "sc-p14-b"}],
        "modeConfig": {"units": {
            "sc-p14-b": {"needs": ["sc-p14-a"]}}}})
    assert r.status_code == 200, r.text
    rev1 = r.json()["rev"]

    # 用旧凭据发起(带当前 rev,越过版本闸):签名对不上 → 409
    # precheck_input_changed,不建执行行
    from app.core import db as db_module
    from app.models.execution import Execution
    from sqlalchemy import select as _sel
    r = await client.post(
        f"/api/suites/{sid}/run", headers={**bob, "X-Suite-Precheck":
                                          launch["inputCredential"]},
        params={"expectedRev": rev1})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "precheck_input_changed"
    async with db_module.SessionLocal() as s:
        n = (await s.execute(
            _sel(Execution.id).where(Execution.suite_id == sid))).scalar_one_or_none()
    assert n is None, "凭据核验失败不得产生执行记录(P1-04 验收)"


async def test_launch_credential_round_trip_ok(
    client: AsyncClient, monkeypatch,
) -> None:
    """凭据与实际输入一致 → 201 正常入队(不误拦)。"""
    await register_and_login(client, "p14r_admin", "p14r_admin_pass123")
    _patch_convert(monkeypatch)
    bob = await register_and_login(client, "p14r_bob", "p14r_bob_pass123")
    await _mk_scenario(client, bob, "sc-p14r-a")
    sid = await _mk_compose_suite(
        client, bob, ["sc-p14r-a"], "凭据回环组")

    r = await client.post(f"/api/suites/{sid}/validate", headers=bob, json={})
    assert r.status_code == 200, r.text
    launch = r.json()["launch"]
    assert launch and launch.get("inputCredential")

    # 预检到发起之间零变化 → 201
    r = await client.post(
        f"/api/suites/{sid}/run", headers={**bob, "X-Suite-Precheck":
                                          launch["inputCredential"]},
        params={"expectedRev": launch["suiteRev"]})
    assert r.status_code == 201, r.text
    assert "executionId" in r.json()


async def test_launch_without_credential_still_runs(
    client: AsyncClient,
) -> None:
    """旧客户端不带凭据:不参与核验(兼容期,与单场景 v2 同哲学)。"""
    await register_and_login(client, "p14o_admin", "p14o_admin_pass123")
    bob = await register_and_login(client, "p14o_bob", "p14o_bob_pass123")
    await _mk_scenario(client, bob, "sc-p14o-a")
    sid = await _mk_compose_suite(
        client, bob, ["sc-p14o-a"], "无凭据兼容组")

    r = await client.post(f"/api/suites/{sid}/run", headers=bob, json={})
    assert r.status_code == 201, r.text


async def test_launch_credential_expected_rev_mismatch(
    client: AsyncClient, monkeypatch):
    """带凭据但 expectedRev 落后 → 409 suite_rev_conflict(早于派发)。"""
    await register_and_login(client, "p14v_admin", "p14v_admin_pass123")
    _patch_convert(monkeypatch)
    bob = await register_and_login(client, "p14v_bob", "p14v_bob_pass123")
    await _mk_scenario(client, bob, "sc-p14v-a")
    sid = await _mk_compose_suite(
        client, bob, ["sc-p14v-a"], "版本核对组")

    r = await client.post(f"/api/suites/{sid}/validate", headers=bob, json={})
    launch = r.json()["launch"]
    # 假装预检是旧版做的:expectedRev 落后于当前 rev
    r = await client.post(
        f"/api/suites/{sid}/run", headers={**bob, "X-Suite-Precheck":
                                          launch["inputCredential"]},
        params={"expectedRev": launch["suiteRev"] - 1})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "suite_rev_conflict"
