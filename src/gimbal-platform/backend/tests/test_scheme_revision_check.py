"""方案版本校验(2026-12-16 第五份外部评审;台账 §3.106)。

预检 / 生效预览 / 派发三入口共用 ``scheme_store.check_scheme_revision``:
请求带 ``expectedRevision`` 就与**已经取到的那一行**比(校验与后续装配
消费同一份记录),不一致 —— 派发与生效预览 409 ``scheme_revision_conflict``
(带 expectedRevision / currentRevision),预检 ``contextError`` 同码。
不带 = 旧客户端,不校验;raw 裸配方不参与;令牌调用带了同样校验,
不静默忽略。

背景:执行器的入队快照锁得住随请求下发的绑定与参数,锁不住账户组合
(派发时按方案现读)——「检查与使用之间」的窗口只能由服务端在读取处判定。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.schemas.scenario_composer import ScenarioDraft
from app.services import scenario_store

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .test_access_tokens import _user_id
from .test_adhoc_run import _personal, _wait_terminal
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _step,
    _t24_pair,
)
from .test_run_m1_capabilities import _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 三入口共用的稳定错误码(与方案保存的 CAS 落空同一个码)
CODE = "scheme_revision_conflict"


async def _default_row(client, h: dict, sid: str) -> dict:
    rows = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                             headers=h)).json()
    return next(r for r in rows if r["isDefault"])


async def _save_default(client, h: dict, sid: str) -> tuple[int, int]:
    """在别处保存一次默认方案(绑上 t24-a,场景里的服务才有标签与地址)
    → revision +1。返回 (旧, 新)。"""
    before = (await _default_row(client, h, sid))["revision"]
    row = await _default_row(client, h, sid)
    r = await client.put(
        f"/api/scenarios/{sid}/run-schemes/{row['schemeId']}", headers=h,
        json={"name": row["name"], "dataSetSelection": [],
              "injectionEntryIds": [],
              "serviceBindings": {SVC: {"alias": "t24-a"}}, "options": {
                  "step_from": None, "step_to": None,
                  "n_runs": 1, "parallel": 1, "subscribe": None}})
    assert r.status_code == 200, r.text
    return before, r.json()["revision"]


async def test_precheck_reports_revision_conflict(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """预检带旧版本:不可跑,contextError 同码并点名两边的版本号;带当前
    版本 / 不带:照常(旧客户端兼容)。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_pc", "sc-rv-pc")
    old, new = await _save_default(client, h, sid)
    assert new == old + 1

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "expectedRevision": old})
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == CODE
    assert (err["expectedRevision"], err["currentRevision"]) == (old, new)

    ok = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "expectedRevision": new})
    assert ok["schemeValid"] is True and ok.get("contextError") is None, ok
    compat = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert compat["schemeValid"] is True, compat


async def test_dispatch_rejects_stale_revision(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """派发带旧版本:409 同码、带版本号,不会建执行;带当前版本 / 不带:
    照常发起。校验用的是装配消费的那一行(方案只读一次)。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_dp", "sc-rv-dp")
    old, new = await _save_default(client, h, sid)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        expectedRevision=old))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (old, new)

    await _capture_fanout(monkeypatch)
    for extra in ({"expectedRevision": new}, {}):
        # 执行器对默认方案是展平了绑发起的(派发只认请求):带上绑定,
        # 场景里的服务才有标签与地址
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
            serviceBindings={SVC: {"alias": "t24-a"}}, **extra))
        assert r.status_code == 201, r.text
        await _wait_terminal(r.json()["executionId"])


async def test_preview_rejects_stale_revision(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """生效预览与派发同码同先后(待修复闸之后);不带照常;类型不对 422。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_pv", "sc-rv-pv")
    old, new = await _save_default(client, h, sid)

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "expectedRevision": old})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (old, new)

    for extra in ({"expectedRevision": new}, {}):
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": sid, "schemeId": scheme_id, **extra})
        assert r.status_code == 200, r.text

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "expectedRevision": "5"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "expected_revision_invalid"


async def test_raw_scheme_skips_revision_check(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """raw 裸配方没有方案行:带了 expectedRevision 也不校验(结论里没有
    版本冲突这一项;这条场景的服务没绑身份、没有地址,可跑与否是另一回事)。"""
    h, _uid, sid, _scheme_id, _env = await _t24_pair(client, "rv_raw", "sc-rv-raw")
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": "raw", "expectedRevision": 999})
    assert (out.get("contextError") or {}).get("code") != CODE, out
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": "raw", "expectedRevision": 999})
    assert r.status_code == 200, r.text


async def test_token_face_honours_expected_revision(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """令牌调用带 expectedRevision:同样校验(不在禁带清单里,也不静默
    忽略)—— 旧版本 409 同码;带当前版本照常发起。"""
    from .inbound_fixtures import mk_user

    await mk_user("rv_tok", role="admin")
    await _seed_token_scenario("rv_tok", "rvtok-a", "sc-rv-tok")
    sid, scheme_id = "sc-rv-tok", await _default_scheme_id("sc-rv-tok")
    h = await _personal(client, "rv_tok", scope_aliases=("rvtok-a",),
                        cred_usernames=("rv_tok-a",))
    old, new = await _bump_default_in_db(sid)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        expectedRevision=old))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (old, new)

    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        expectedRevision=new))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def _seed_token_scenario(username: str, alias: str, sid: str) -> None:
    """令牌面用的场景:直插(令牌调用不建场景),属主 = 令牌所属用户。"""
    uid = await _user_id(username)      # 调用方先 mk_user
    env = await _env(f"env-{username}")
    await _identity(alias, env, f"{username}-a")
    await _account(uid, env, f"{username}-a")
    await _deploy(env)
    await _instance(env)
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(_draft(
                sid, steps=[_step(alias, service=alias)])),
            owner=username, owner_id=uid)


async def _bump_default_in_db(sid: str) -> tuple[int, int]:
    """令牌面没有 JWT 去保存方案:直接把默认方案的 revision 推一格(与保存
    路径落下的结果相同)。返回 (旧, 新)。"""
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True),
        ))).scalar_one()
        old = int(row.revision or 0)
        row.revision = old + 1
        await s.commit()
        return old, old + 1
