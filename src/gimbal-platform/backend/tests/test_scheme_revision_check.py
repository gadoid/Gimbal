"""方案版本校验(2026-12-16 第五份外部评审;2026-12-17 第六份补上实体核对;
台账 §3.106、§3.107)。

预检 / 生效预览 / 派发三入口共用 ``scheme_store.check_scheme_version``:
请求带 ``expectedRevision`` 与 ``expectedSchemeUid`` 就与**已经取到的那一行**
比(校验与后续装配消费同一份记录),不一致 —— 派发与生效预览 409
``scheme_revision_conflict``(带 expectedRevision / currentRevision),预检
``contextError`` 同码。两样要么都带、要么都不带:方案编号取最小未用,删了
会被复用,新方案的修订又从 1 起 —— 只比修订,「删除后同号同版重建」会被
放行(ABA),所以实体(``schemeUid``,库生成、不复用)与修订一起确认。
都不带 = 旧客户端,不校验;raw 裸配方不参与;令牌调用带了同样校验。

新鲜发起(JWT / 令牌 / 场景集成员)显式指定的方案在派发段读不到就直接
拒绝,不回落默认方案 —— 路由层查过它在、派发段读之前被删的那个窗口里,
回落会让一次执行跑成默认方案的配方。历史重跑保留回落(既有兼容策略)。

背景:执行器的入队快照锁得住随请求下发的绑定与参数,锁不住账户组合
(派发时按方案现读)——「检查与使用之间」的窗口只能由服务端在读取处判定。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.schemas.scenario_composer import RunRequest, ScenarioDraft
from app.services import scenario_store, scheme_store

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .test_access_tokens import _user_id
from .test_adhoc_run import _personal, _wait_terminal
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _config,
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
ANY_UID = "00000000-0000-0000-0000-000000000001"


async def _default_row(client, h: dict, sid: str) -> dict:
    rows = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                             headers=h)).json()
    return next(r for r in rows if r["isDefault"])


def _seen(row: dict) -> dict:
    """「调用方看到的方案」= 实体 + 修订。"""
    return {"expectedRevision": row["revision"],
            "expectedSchemeUid": row["schemeUid"]}


async def _save_default(client, h: dict, sid: str) -> tuple[dict, dict]:
    """在别处保存一次默认方案(绑上 t24-a,场景里的服务才有标签与地址)
    → revision +1。返回 (调用方看到的那一对, 现在的那一对)。"""
    before = await _default_row(client, h, sid)
    r = await client.put(
        f"/api/scenarios/{sid}/run-schemes/{before['schemeId']}", headers=h,
        json={"name": before["name"], "dataSetSelection": [],
              "injectionEntryIds": [],
              "serviceBindings": {SVC: {"alias": "t24-a"}}, "options": {
                  "step_from": None, "step_to": None,
                  "n_runs": 1, "parallel": 1, "subscribe": None}})
    assert r.status_code == 200, r.text
    return _seen(before), _seen(r.json())


async def _mk_custom(client, h: dict, sid: str, name: str = "自建方案") -> dict:
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h, json={
        "name": name, "dataSetSelection": [], "injectionEntryIds": [],
        "serviceBindings": {SVC: {"alias": "t24-a"}}, "options": {
            "step_from": None, "step_to": None,
            "n_runs": 1, "parallel": 1, "subscribe": None}})
    assert r.status_code == 201, r.text
    return r.json()


def test_check_scheme_version_itself_refuses_half_pair():
    """校验函数自己是最后一道:入口之外的调用方(服务端内部拼的请求)
    只带实体或只带修订,不放行也不比半对 —— 抛错。两样都带 / 都不带、
    raw(方案行为空)照常。"""
    from types import SimpleNamespace

    row = SimpleNamespace(scheme_id="rs-001", revision=3, scheme_uid=ANY_UID)
    scheme_store.check_scheme_version(row, None, None)          # 旧客户端
    scheme_store.check_scheme_version(row, 3, ANY_UID)          # 一致
    scheme_store.check_scheme_version(None, 999, ANY_UID)       # raw / 无方案
    with pytest.raises(ValueError):
        scheme_store.check_scheme_version(row, 3, None)
    with pytest.raises(ValueError):
        scheme_store.check_scheme_version(row, None, ANY_UID)


async def test_precheck_reports_revision_conflict(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """预检带旧版本:不可跑,contextError 同码并点名两边的版本号;带当前
    版本 / 不带:照常(旧客户端兼容)。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_pc", "sc-rv-pc")
    old, new = await _save_default(client, h, sid)
    assert (new["expectedRevision"], new["expectedSchemeUid"]) == (
        old["expectedRevision"] + 1, old["expectedSchemeUid"])

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, **old})
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == CODE
    assert (err["expectedRevision"], err["currentRevision"]) == (
        old["expectedRevision"], new["expectedRevision"])
    assert not err.get("schemeRecreated")

    ok = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, **new})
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
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id, **old))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (
        old["expectedRevision"], new["expectedRevision"])

    await _capture_fanout(monkeypatch)
    for extra in (new, {}):
        # 执行器对默认方案是展平了绑发起的(派发只认请求):带上绑定,
        # 场景里的服务才有标签与地址
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
            serviceBindings={SVC: {"alias": "t24-a"}}, **extra))
        assert r.status_code == 201, r.text
        await _wait_terminal(r.json()["executionId"])


async def test_resource_version_rejects_config_changed_after_precheck(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    from app.models.exec_config import ExecConfig

    h, uid, sid, scheme_id, _env = await _t24_pair(client, "rv_cfg", "sc-rv-cfg")
    cfg_id = await _config(uid, [{"service": SVC, "aliases": ["t24-a"]}])
    item = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
            "serviceBindings": {SVC: {"alias": "t24-a"}}}
    before = await _precheck_item(client, h, item)
    assert before["schemeValid"], before
    async with db_module.SessionLocal() as db:
        cfg = await db.get(ExecConfig, cfg_id)
        cfg.name = "changed"
        await db.commit()
    after = await _precheck_item(client, h, item)
    assert before["resourceVersion"] != after["resourceVersion"]
    await _capture_fanout(monkeypatch)
    for version, status in ((before["resourceVersion"], 409),
                            (after["resourceVersion"], 201)):
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            **item, dataSetIds=[], expectedResourceVersion=version))
        assert r.status_code == status, r.text
        if status == 409:
            assert r.json()["detail"]["code"] == "run_resources_changed"
        else:
            await _wait_terminal(r.json()["executionId"])


async def test_resource_version_rejects_combo_rebinding(
    client, plate_mock: PlateMock,  # noqa: F811
):
    from .helpers import default_space_id
    from .test_upc_m2_domain import _mk_scheme

    h, uid, sid, _, _env = await _t24_pair(client, "rv_combo", "sc-rv-combo")
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)
    path = f"/api/projects/{space}/account-combos"
    r = await client.post(path, headers=h, json={
        "name": "测试组合", "entries": [{"service": SVC, "alias": "t24-a"}]})
    assert r.status_code == 201, r.text
    combo_id = r.json()["id"]
    scheme = await _mk_scheme(client, h, sid, "组合方案", combo_id=combo_id)
    item = {"scenarioId": sid, "schemeId": scheme}
    before = await _precheck_item(client, h, item)
    assert before["schemeValid"], before
    r = await client.patch(f"{path}/{combo_id}", headers=h, json={
        "entries": [{"service": SVC, "alias": "t24-b"}]})
    assert r.status_code == 200, r.text
    assert r.json()["schemes"][0]["comboId"] == combo_id
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], expectedResourceVersion=before["resourceVersion"]))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "run_resources_changed", r.text


async def _executions_of(sid: str) -> int:
    """这个场景名下的执行行数(并行跑用例时只数自己的)。"""
    from app.models import Execution

    async with db_module.SessionLocal() as db:
        return (await db.scalar(sa.select(sa.func.count()).select_from(Execution)
                                .where(Execution.scenario_id == sid))) or 0


async def test_resource_version_unchanged_passes_and_rejection_starts_nothing(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """带 resourceVersion 发起不是「带了就被拒」(第三十一轮评审补的缺口用例):
    重检拿到新的版本串、资源没再动 → 照常发起;被拒的那一次拒在副作用之前
    —— 不派发、不建执行行。版本串点名组合:重绑后那一段换了。"""
    from .helpers import default_space_id
    from .test_upc_m2_domain import _mk_scheme

    h, uid, sid, _, _env = await _t24_pair(client, "rv_combo_ok", "sc-rv-combo-ok")
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)
    path = f"/api/projects/{space}/account-combos"
    r = await client.post(path, headers=h, json={
        "name": "测试组合", "entries": [{"service": SVC, "alias": "t24-a"}]})
    assert r.status_code == 201, r.text
    combo_id = r.json()["id"]
    scheme = await _mk_scheme(client, h, sid, "组合方案", combo_id=combo_id)
    item = {"scenarioId": sid, "schemeId": scheme}
    before = await _precheck_item(client, h, item)
    assert before["schemeValid"], before
    r = await client.patch(f"{path}/{combo_id}", headers=h, json={
        "entries": [{"service": SVC, "alias": "t24-b"}]})
    assert r.status_code == 200, r.text
    after = await _precheck_item(client, h, item)
    assert after["schemeValid"], after
    assert before["resourceVersion"] != after["resourceVersion"]
    assert (before["resourceVersion"].split("/")[1]
            != after["resourceVersion"].split("/")[1])

    cap = await _capture_fanout(monkeypatch)
    n0 = await _executions_of(sid)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], expectedResourceVersion=before["resourceVersion"]))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "run_resources_changed", r.text
    assert cap == []                                   # 没走到派发
    assert await _executions_of(sid) == n0             # 没建执行行

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], expectedResourceVersion=after["resourceVersion"]))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert await _executions_of(sid) == n0 + 1


async def test_resource_version_rejects_config_named_only_at_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """预检时没带执行配置(版本串两段都是 -:请求不点名配置,后端也不会替个人
    套用默认行),发起时请求点名了一套 —— 生效的配置与预检不同,带旧的版本串
    被拒:不是只有「换了一套」才算变。"""
    h, uid, sid, scheme_id, _env = await _t24_pair(client, "rv_none", "sc-rv-none")
    item = {"scenarioId": sid, "schemeId": scheme_id,
            "serviceBindings": {SVC: {"alias": "t24-a"}}}
    before = await _precheck_item(client, h, item)
    assert before["schemeValid"], before
    assert before["resourceVersion"] == "-/-", before

    cfg_id = await _config(uid, [{"service": SVC, "aliases": ["t24-a"]}])
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], execConfigId=cfg_id, expectedResourceVersion="-/-"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "run_resources_changed", r.text
    # 按点名的那套重新预检 → 版本串跟着变,带着它发起照常
    after = await _precheck_item(client, h, {**item, "execConfigId": cfg_id})
    assert after["schemeValid"], after
    assert after["resourceVersion"].startswith(f"{cfg_id}."), after


async def test_preview_rejects_stale_revision(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """生效预览与派发同码同先后(待修复闸之后);不带照常;类型不对 422。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_pv", "sc-rv-pv")
    old, new = await _save_default(client, h, sid)

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, **old})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (
        old["expectedRevision"], new["expectedRevision"])

    for extra in (new, {}):
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": sid, "schemeId": scheme_id, **extra})
        assert r.status_code == 200, r.text

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "expectedRevision": "5",
        "expectedSchemeUid": ANY_UID})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "expected_revision_invalid"


async def test_raw_scheme_skips_revision_check(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """raw 裸配方没有方案行:带了也不校验(结论里没有版本冲突这一项;这条
    场景的服务没绑身份、没有地址,可跑与否是另一回事)。"""
    h, _uid, sid, _scheme_id, _env = await _t24_pair(client, "rv_raw", "sc-rv-raw")
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": "raw",
        "expectedRevision": 999, "expectedSchemeUid": ANY_UID})
    assert (out.get("contextError") or {}).get("code") != CODE, out
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": "raw",
        "expectedRevision": 999, "expectedSchemeUid": ANY_UID})
    assert r.status_code == 200, r.text


async def test_token_face_honours_expected_revision(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """令牌调用带这一对:同样校验(不在禁带清单里,也不静默忽略)—— 旧版本
    409 同码;带当前版本照常发起。"""
    from .inbound_fixtures import mk_user

    await mk_user("rv_tok", role="admin")
    await _seed_token_scenario("rv_tok", "rvtok-a", "sc-rv-tok")
    sid, scheme_id = "sc-rv-tok", await _default_scheme_id("sc-rv-tok")
    h = await _personal(client, "rv_tok", scope_aliases=("rvtok-a",),
                        cred_usernames=("rv_tok-a",))
    old, new = await _bump_default_in_db(sid)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id, **old))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == CODE
    assert (det["expectedRevision"], det["currentRevision"]) == (
        old["expectedRevision"], new["expectedRevision"])

    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id, **new))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_token_face_honours_expected_resource_version(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """令牌调用带 resourceVersion 同样校验(第三十一轮评审补的缺口):预检时
    没有执行配置(版本串 -/-),发起时请求点名了一套 —— 生效的配置与预检不
    同,409 run_resources_changed;按新预检的版本串照常发起。"""
    from .inbound_fixtures import mk_user

    await mk_user("rv_tok_rv", role="admin")
    await _seed_token_scenario("rv_tok_rv", "rvtokrv-a", "sc-rv-tokrv")
    sid, scheme_id = "sc-rv-tokrv", await _default_scheme_id("sc-rv-tokrv")
    h = await _personal(client, "rv_tok_rv", scope_aliases=("rvtokrv-a",),
                        cred_usernames=("rv_tok_rv-a",))
    item = {"scenarioId": sid, "schemeId": scheme_id}
    before = await _precheck_item(client, h, item)
    assert before["schemeValid"], before
    assert before["resourceVersion"] == "-/-", before

    uid = await _user_id("rv_tok_rv")
    cfg_id = await _config(uid, [{"service": "rvtokrv-a", "aliases": ["rvtokrv-a"]}])
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], execConfigId=cfg_id, expectedResourceVersion="-/-"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "run_resources_changed", r.text

    after = await _precheck_item(client, h, {**item, "execConfigId": cfg_id})
    assert after["schemeValid"], after
    assert after["resourceVersion"].startswith(f"{cfg_id}."), after
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        **item, dataSetIds=[], execConfigId=cfg_id,
        expectedResourceVersion=after["resourceVersion"]))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


# ── 2026-12-17 第六份外部评审 P1-01 ──────────────────────────────


async def test_recreated_scheme_with_same_id_and_revision_is_rejected(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """ABA:方案被删后在同一编号、同一修订上重建(编号取最小未用,删了就
    复用;新方案修订从 1 起)。只比修订会放行 —— 两个方案可以绑着完全不同
    的账户组合;实体与修订一起比才拦得住,三入口同码并标明是「重建」。"""
    h, _uid, sid, _scheme_id, _env = await _t24_pair(client, "rv_aba", "sc-rv-aba")
    old = await _mk_custom(client, h, sid, "原来的方案")
    assert old["revision"] == 1
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == old["schemeId"]))).scalar_one()
        project_id, payload = row.project_id, dict(row.payload)
        await scheme_store.delete_scheme(s, sid, old["schemeId"])
        # 不走编号分配(并行跑的别的用例可能抢走空出来的号),直接复现
        # 「删除重建、编号及版本碰巧相同」:同号、同修订,新的一行由库给新的
        # schemeUid
        reborn = ComposerRunScheme(
            scheme_id=old["schemeId"], project_id=project_id, scenario_id=sid,
            name="删除后重建的方案", is_default=False, payload=payload,
            revision=old["revision"])
        s.add(reborn)
        await s.flush()           # 库默认已生成,提交前读(提交后实例过期)
        new_uid = str(reborn.scheme_uid)
        await s.commit()
    assert new_uid != old["schemeUid"]
    seen = _seen(old)

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": old["schemeId"], **seen})
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == CODE and err["schemeRecreated"] is True, err
    assert (err["expectedRevision"], err["currentRevision"]) == (1, 1)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=old["schemeId"], **seen))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert (det["code"], det["schemeRecreated"]) == (CODE, True)

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": old["schemeId"], **seen})
    assert r.status_code == 409 and r.json()["detail"]["code"] == CODE, r.text
    assert r.json()["detail"]["schemeRecreated"] is True, r.text

    # 旧客户端两样都不带 = 不校验:重建的那个方案本身可跑
    ok = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": old["schemeId"]})
    assert ok["schemeValid"] is True, ok


async def test_expected_revision_and_uid_come_together(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """只带修订、不带实体 = 第六份评审指出的放行口子,三入口都拒(422);
    只带实体同理。两样都带或都不带照常。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_pair", "sc-rv-pair")
    seen = _seen(await _default_row(client, h, sid))
    only_rev = {"expectedRevision": seen["expectedRevision"]}
    only_uid = {"expectedSchemeUid": seen["expectedSchemeUid"]}

    for half in (only_rev, only_uid):
        r = await client.post("/api/run/precheck", headers=h, json=[
            {"scenarioId": sid, "schemeId": scheme_id, **half}])
        assert r.status_code == 422, (half, r.text)
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=scheme_id, **half))
        assert r.status_code == 422, (half, r.text)
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": sid, "schemeId": scheme_id, **half})
        assert r.status_code == 422, (half, r.text)
        assert r.json()["detail"]["code"] == "expected_revision_invalid"

    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        serviceBindings={SVC: {"alias": "t24-a"}}, **seen))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_fresh_launch_rejects_explicit_scheme_deleted_before_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """路由层查过「方案在」之后、派发段读之前,方案被删:不回落默认方案
    (回落会让这次执行跑成默认方案的配方),明确报不存在。"""
    from app.routers import runs as runs_router

    h, _uid, sid, _scheme_id, _env = await _t24_pair(client, "rv_race", "sc-rv-race")
    custom = await _mk_custom(client, h, sid)
    real = runs_router._require_can_run

    async def _then_deleted(db, user, scen, what=None):
        await real(db, user, scen, what=what)
        await scheme_store.delete_scheme(db, scen.scenario_id, custom["schemeId"])

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(runs_router, "_require_can_run", _then_deleted)
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=custom["schemeId"],
            serviceBindings={SVC: {"alias": "t24-a"}}))
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "run_scheme_not_found"
    async with db_module.SessionLocal() as s:
        n = (await s.execute(sa.text(
            "SELECT count(*) FROM executions WHERE scenario_id = :sid"),
            {"sid": sid})).scalar_one()
    assert n == 0, "回落会建出一条执行"


async def test_rerun_keeps_fallback_for_deleted_scheme(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """历史重跑保留既有兼容策略:首发用的方案后来被删,重跑照旧按默认方案
    的配方重跑(不套新鲜发起的严格读取)。"""
    h, _uid, sid, _scheme_id, _env = await _t24_pair(client, "rv_rr", "sc-rv-rr")
    custom = await _mk_custom(client, h, sid)
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=custom["schemeId"],
        serviceBindings={SVC: {"alias": "t24-a"}}))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await _wait_terminal(ex_id)

    async with db_module.SessionLocal() as s:
        await scheme_store.delete_scheme(s, sid, custom["schemeId"])
    r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
    assert r.status_code == 201, r.text
    again = r.json()["executionId"]
    await _wait_terminal(again)

    # 旧行(没有配置终值 / 环境快照,重跑的回放参数本来就是空)同样保留回落:
    # 「是不是重跑」不能从回放参数推
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE executions SET config_json = config_json - 'execSlotMap'"
            " - 'execCarryOverrides' - 'execCarryRemovals'"
            " - 'execCircledAliases' - 'environmentId' - 'environmentSource'"
            " WHERE id = :id"), {"id": again})
        await s.commit()
    r = await client.post(f"/api/executions/{again}/rerun", headers=h)
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_server_side_reads_stamp_what_they_saw(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """服务端自己读方案来拼请求的两处(令牌面按方案应用配方、场景集成员按
    默认方案拼请求),把读到的那一对写进请求 —— 派发段照它核对,两处读取
    之间方案变了就拒,不会「配方取自旧版、组合取自新版」。调用方自己带了
    的不动。"""
    from app.routers import runs as runs_router
    from app.routers.suites import _req_from_scheme

    _h, _uid, sid, scheme_id, _env = await _t24_pair(client, "rv_stamp", "sc-rv-stamp")
    async with db_module.SessionLocal() as db:
        scen = await scenario_store.get_row(db, sid)
        body = RunRequest.model_validate(_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=scheme_id))
        await runs_router._apply_scheme_recipe(db, scen, body)
        row = await scheme_store.get_row(db, sid, scheme_id)
        assert (body.expected_revision, body.expected_scheme_uid) == (
            row.revision, str(row.scheme_uid))
        # 调用方带了的不动(新旧由派发段判)
        given = RunRequest.model_validate(_run_payload(
            scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
            expectedRevision=999, expectedSchemeUid=ANY_UID))
        await runs_router._apply_scheme_recipe(db, scen, given)
        assert (given.expected_revision, given.expected_scheme_uid) == (999, ANY_UID)

    req = _req_from_scheme(sid, {
        "schemeId": scheme_id, "name": "默认", "revision": 7, "schemeUid": ANY_UID,
    }, "b-1")
    assert (req.expected_revision, req.expected_scheme_uid) == (7, ANY_UID)
    # 读面没带这一对的(旧数据):不写,派发段不校验
    req = _req_from_scheme(sid, {"schemeId": scheme_id, "name": "默认"}, "b-1")
    assert req.expected_revision is None and req.expected_scheme_uid is None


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


async def _bump_default_in_db(sid: str) -> tuple[dict, dict]:
    """令牌面没有 JWT 去保存方案:直接把默认方案的 revision 推一格(与保存
    路径落下的结果相同)。返回 (调用方看到的那一对, 现在的那一对)。"""
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True),
        ))).scalar_one()
        old = int(row.revision or 0)
        row.revision = old + 1
        await s.commit()
        uid = str(row.scheme_uid)
        return ({"expectedRevision": old, "expectedSchemeUid": uid},
                {"expectedRevision": old + 1, "expectedSchemeUid": uid})
