"""请求级的临时调整:参与者 → 身份条目(第三步第三片,Q05;台账 §3.152、§3.153)。

一次发起把场景声明的某个「参与者 × 服务」临时指到另一个身份条目
(``participantOverrides [{key, service, identity}]``)—— 不改执行配置、随发起
清除。发起 / 预检 / 生效预览三个入口走同一个解析入口
(``execution_context.resolve_effective_context``),调整在 ④b 并进参与者
映射,之后没有分叉:

* 同一道硬门:取用、圈定、令牌范围比的都是调整后的最终身份;
* 调整本身的四道核(不是声明的「参与者 × 服务」/ 同一处调了两次 / 没有
  步骤引用 / 条目不存在或已属于别的基础服务)拒绝 —— 预检
  ``contextError``、派发与预览 409 ``participant_override_invalid`` 同码;
* Q05 冲突规则:临时调整与数据行 ``@slot`` 指到不同的最终身份 → 派发 409
  ``participant_override_conflict``,带两处来源与行位;按条目比,不按账户;
  旧模式(配置映射 + 行级覆盖)行为不变;
* 执行上下文快照与 ``config_json`` 留档;重跑按首发换算表回放最终身份;
* 令牌面(第五步 5-1,Q06,2026-12-28 定):标准 / RAW 的发起、预检、预览都
  可带,与 JWT 面同一条解析,令牌范围按调整后的最终身份比;候选读面仍
  是 JWT 专属;编排图 / 临时调用携带即拒;
* 候选读面 ``GET /runs/participant-candidates``。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models import AuditLog, AuthAccount, Environment, ServiceIdentity
from app.routers.run_precheck import PrecheckResult, blocking_reasons
from app.services import participants

from tests._fanout_stub import _capture_fanout
from tests.helpers import make_draft, register_and_login
from tests.test_adhoc_run import _wait_terminal
from tests.test_authz_s8_project_credentials import _mk_project
from tests.test_exec_config_chain import _last_cfg
from tests.test_execution_context_snapshot import _frozen
from tests.test_participant_resolution import (
    BOUND,
    DECL,
    LABEL,
    OTHER,
    _cfg_row,
    _dispatch_error,
    _draft,
    _mk_config,
    _no_execution,
    _pair,
    _patch_config,
    _preview,
    _token_fixture,
    _wait,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _project_account,
    _step,
)
from tests.test_run_m1_capabilities import _patch_launch_capture, _run_payload
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

OTHER_SVC = "po-other-svc"
MOVED_SVC = "po-moved-svc"
NO_ACCOUNT = "po-noacct"


def _over(identity: str, *, key: str = "maker", service: str = SVC) -> dict:
    return {"key": key, "service": service, "identity": identity}


def _row(identity: str, original: str | None, *, key: str = "maker",
         display: str = "制单人", service: str = SVC, label: str = LABEL) -> dict:
    return {"key": key, "display": display, "service": service,
            "label": label, "identity": identity, "originalIdentity": original}


async def _env_id(name: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(Environment.id).where(
            Environment.name == name))).scalar_one()


async def _identity_on(alias: str, base: str, env_id: int, username: str) -> None:
    """条目锚在指定的基础服务上(``_identity`` 只会建在 SVC 上)。"""
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(alias_name=alias, base_service=base,
                              env_id=env_id, ref_mode="username",
                              ref_username=username))
        await s.commit()


async def _repoint(alias: str, base: str) -> None:
    """条目被重指到别的基础服务(external 条目删掉同名重建也会是这个结果)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == alias).values(base_service=base))
        await s.commit()


async def _reasons(out: dict) -> list[str]:
    return [code for code, _text in blocking_reasons(
        PrecheckResult.model_validate(out))]


async def _candidates(client, h: dict, sid: str, **params) -> dict:
    r = await client.get("/api/runs/participant-candidates", headers=h,
                         params={"scenarioId": sid, "key": "maker",
                                 "service": SVC, **params})
    assert r.status_code == 200, r.text
    return r.json()


async def _dataset(client, h: dict, sid: str, rows: list[dict]) -> str:
    r = await client.post(f"/api/scenarios/{sid}/data-sets", headers=h,
                          json={"name": "账号列", "rows": rows})
    assert r.status_code == 201, r.text
    return r.json()["datasetId"]


# ── 解析:并进参与者映射,走同一道门 ──────────────────────────────


async def test_override_fills_a_gap_and_runs(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """执行配置里没有映射(缺口)→ 本次临时指到 t24-b:预检通过并回带调整
    明细;发起成功,引擎拿到的 users 是 t24-b 的账户;换算表、任务配方里的
    执行上下文、快照行与 config_json 记的都是它;执行配置行本身没被改。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "po_gap", "sc-po-gap", extra=(OTHER,))
    # 有配置、没映射(缺口);圈定把 t24-b 也圈进去 —— 圈定按最终身份比,
    # 那一道另有一条用例
    cfg_id = await _mk_config(client, h, circled=(BOUND, OTHER))
    over = [_over(OTHER)]

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": over})
    assert out["schemeValid"] is True, out
    assert out["participantGaps"] == [] and out["missingAuths"] == [], out
    assert out["participantOverrides"] == [_row(OTHER, None)]

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=over))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "po_gap-t24-b"

    cfg = await _last_cfg()
    assert cfg["execSlotMap"] == {LABEL: OTHER}
    assert cfg["participantOverrides"] == [_row(OTHER, None)]
    job, snap = await _frozen(ex_id)
    assert snap["slotMap"] == {LABEL: OTHER}
    assert snap["participantMap"] == {LABEL: OTHER}
    assert snap["participantOverrides"] == [_row(OTHER, None)]
    assert job["args"]["context"]["participantOverrides"] == [_row(OTHER, None)]
    # 执行配置行没被改:这次调整不落配置
    assert "participants" not in (await _cfg_row(cfg_id)).payload["systems"][0]


async def test_override_replaces_the_config_mapping(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """配置里映射到 t24-a,本次临时指到 t24-b:生效的是 t24-b,原条目记在
    originalIdentity(预检回带、config_json 与快照同形)。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "po_rep", "sc-po-rep", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))
    over = [_over(OTHER)]

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": over})
    assert out["schemeValid"] is True, out
    assert out["participantOverrides"] == [_row(OTHER, BOUND)]

    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=over))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    cfg = await _last_cfg()
    assert cfg["execSlotMap"] == {LABEL: OTHER}
    assert cfg["participantOverrides"] == [_row(OTHER, BOUND)]
    # 不带调整:换算表回到配置的映射,config_json 不带这个键(旧行形状不变)
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await _wait_terminal(ex_id)
    assert (await _last_cfg())["execSlotMap"] == {LABEL: BOUND}
    assert "participantOverrides" not in await _last_cfg()
    _job, snap = await _frozen(ex_id)
    assert "participantOverrides" not in snap and snap["slotMap"] == {LABEL: BOUND}


async def test_override_goes_through_the_same_hard_gate(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """与配置的映射同一道门,比的都是调整后的最终身份:圈定 —— 指到没圈
    的 t24-b,预检 notCircled、派发 409 identity_not_circled 点名的是条目
    t24-b;凭证池 —— 指到执行人池里没有账户的条目,预检阻断原因
    account_missing、派发 409 同码。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "po_gate", "sc-po-gate", extra=(OTHER,))
    env = await _env_id("env-po_gate")
    await _identity(NO_ACCOUNT, env, "po_gate-ghost")
    cfg_id = await _mk_config(client, h, circled=(BOUND,))    # 没圈 t24-b

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [_over(OTHER)]})
    assert out["schemeValid"] is False and out["notCircled"] == [OTHER], out
    assert await _reasons(out) == ["identity_not_circled"]
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=[_over(OTHER)]))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert (det["code"], det["aliases"]) == ("identity_not_circled", [OTHER])

    await _patch_config(client, h, cfg_id, circled=(BOUND, OTHER, NO_ACCOUNT))
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [_over(NO_ACCOUNT)]})
    assert out["schemeValid"] is False, out
    assert out["missingAuths"] == [LABEL]          # 报回声明标签,不报条目名
    assert out["participantGaps"] == []
    assert await _reasons(out) == ["account_missing"]
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=[_over(NO_ACCOUNT)]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "account_missing"
    await _no_execution(sid)


# ── 调整本身的四道核 ────────────────────────────────────────────


async def _refused_everywhere(client, h: dict, sid: str, scheme_id: str,
                              cfg_id: int, over: list[dict], reason: str,
                              ) -> dict:
    """同一份不合法的调整:预检 contextError、派发 409、预览 409 —— 同码
    同 reason;派发带明细。返回派发的 detail。"""
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": over})
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == "participant_override_invalid" and err["reason"] == reason, err

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=over))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "participant_override_invalid" and det["reason"] == reason, det

    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text               # 不带调整照常可预览
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": over})
    assert r.status_code == 409, r.text
    p = r.json()["detail"]
    assert p["code"] == "participant_override_invalid" and p["reason"] == reason, p
    return det


async def test_invalid_overrides_are_refused_on_all_three_entries(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """不是声明的「参与者 × 服务」/ 同一处调了两次 / 条目不存在 / 条目已属于
    别的基础服务:三个入口同码拒绝,不建执行。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "po_bad", "sc-po-bad", extra=(OTHER,))
    env = await _env_id("env-po_bad")
    await _identity_on("po-elsewhere", OTHER_SVC, env, "po_bad-elsewhere")
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))

    det = await _refused_everywhere(
        client, h, sid, scheme_id, cfg_id,
        [_over(OTHER, key="nobody")], "undeclared")
    assert det["key"] == "nobody" and det["service"] == SVC

    await _refused_everywhere(
        client, h, sid, scheme_id, cfg_id,
        [_over(OTHER), _over(BOUND)], "duplicate")

    det = await _refused_everywhere(
        client, h, sid, scheme_id, cfg_id,
        [_over("no-such-entry")], "target")
    assert det["bindings"] == [{
        "key": "maker", "display": "制单人", "service": SVC, "label": LABEL,
        "target": "no-such-entry", "now": None}]

    det = await _refused_everywhere(
        client, h, sid, scheme_id, cfg_id,
        [_over("po-elsewhere")], "target")
    assert det["bindings"][0]["target"] == "po-elsewhere"
    assert det["bindings"][0]["now"] == OTHER_SVC
    await _no_execution(sid)

    # 同一处重复给同一个条目算一条,不是错误
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [_over(OTHER), _over(OTHER)]})
    assert out["schemeValid"] is True, out
    assert out["participantOverrides"] == [_row(OTHER, BOUND)]


async def test_override_for_an_unreferenced_participant_is_refused(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """声明了、但没有步骤引用的参与者:调整无从生效 —— 不静默丢弃,三个
    入口同码拒绝并点名是谁。被引用的那个照常可以调。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "po_unref", "sc-po-unref", extra=(OTHER,))
    decl = [
        {"key": "maker", "display": "制单人", "services": {SVC: ""}},
        {"key": "checker", "display": "复核人", "services": {SVC: ""}},
    ]
    r = await client.put(f"/api/scenarios/{sid}", headers=h,
                         json=_draft(sid, decl))
    assert r.status_code == 200, r.text
    checker_label = participants.label_for("checker", SVC)
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND})

    det = await _refused_everywhere(
        client, h, sid, scheme_id, cfg_id,
        [_over(OTHER, key="checker")], "unreferenced")
    assert det["participants"] == [{
        "key": "checker", "display": "复核人", "service": SVC,
        "label": checker_label}]
    await _no_execution(sid)


async def test_override_can_stand_in_for_a_stale_config_binding(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """配置映射到的 t24-b 之后被重指到别的基础服务:不带调整是
    participant_binding_stale;本次临时指到 t24-a 就能跑 —— 被调整的位置这一次
    不再看配置里失效的那一格(改配置是另一件事)。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "po_stale", "sc-po-stale", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": OTHER},
                              circled=(BOUND, OTHER))
    await _repoint(OTHER, MOVED_SVC)

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["contextError"]["code"] == "participant_binding_stale", out

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [_over(BOUND)]})
    assert out["schemeValid"] is True, out
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=[_over(BOUND)]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "po_stale-t24-a"


# ── Q05 冲突规则:临时调整 × 数据行的账号列 ──────────────────────


async def test_row_account_column_conflicting_with_the_override_is_refused(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """数据行 ``@slot.<标签>`` 指到别的条目、而本次把这个参与者临时指到
    t24-b:派发 409 participant_override_conflict,带两处来源与行位,不建执行。
    行里指的就是 t24-b 不算冲突。不带调整时行级覆盖执行配置的映射照旧
    (旧模式行为不变)。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "po_row", "sc-po-row", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": OTHER},
                              circled=(BOUND, OTHER))
    # 两行:第 1 行不带账号列,第 2 行把参与者标签指到 t24-a
    ds = await _dataset(client, h, sid, [
        {}, {f"@slot.{LABEL}": BOUND}])
    over = [_over(OTHER)]

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[ds],
        execConfigId=cfg_id, participantOverrides=over))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "participant_override_conflict", det
    assert det["participants"] == [{"label": LABEL, "identity": OTHER}]
    assert det["rows"] == [{"datasetId": ds, "rowIndex": 1,
                            "slot": LABEL, "alias": BOUND}]
    assert f"@slot.{LABEL}" in det["message"] and OTHER in det["message"]
    await _no_execution(sid)

    # 行里指的就是临时调整的那一个条目:同一处指定说了两遍,不算冲突
    ds_same = await _dataset(client, h, sid, [
        {f"@slot.{LABEL}": OTHER}])
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[ds_same],
        execConfigId=cfg_id, participantOverrides=over))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "po_row-t24-b"

    # 旧模式:不带调整,行级覆盖配置的映射 —— 第 2 行用行里指定的 t24-a,
    # 第 1 行照配置的映射用 t24-b(捕获顺序 = 行序:ds/0 在 ds/1 之前)
    cases.clear()
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[ds],
        execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    assert [c["config"]["users"][LABEL]["username"] for c in cases] == [
        "po_row-t24-b", "po_row-t24-a"]


# ── 留档与回放 ──────────────────────────────────────────────────


async def test_rerun_replays_the_overridden_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """首发带调整 → 重跑(不带任何请求体)仍按首发的换算表回放:用的还是
    临时指定的 t24-b,不重新解析、也不回到配置里的 t24-a。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "po_rr", "sc-po-rr", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id, participantOverrides=[_over(OTHER)]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "po_rr-t24-b"

    r = await client.post(f"/api/executions/{r.json()['executionId']}/rerun",
                          headers=h)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    assert cases[1]["config"]["users"][LABEL]["username"] == "po_rr-t24-b"
    assert (await _last_cfg())["execSlotMap"] == {LABEL: OTHER}


# ── 生效预览 ────────────────────────────────────────────────────


async def test_preview_rows_carry_steps_source_and_account(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """参与者行带:被哪几步用到(steps,与报错里的「第 N 步」同一个数)、
    这一格由谁定(source)、调整前的原条目、实际取到的账户(账号明文 ——
    执行人自己的池);条目装载行同带 username,不带口令。"""
    h, uid, sid, scheme_id = await _pair(
        client, "po_pv", "sc-po-pv", extra=(OTHER,))
    env = await _env_id("env-po_pv")
    # 三步:1、3 引用参与者标签,2 直引 t24-a
    body = make_draft(sid, steps=[_step(LABEL), _step(BOUND), _step(LABEL)])
    body["definition"]["config"]["participants"] = DECL
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))
    id_a = await _account_id(uid, "po_pv-t24-a")
    id_b = await _account_id(uid, "po_pv-t24-b")
    base = {"key": "maker", "display": "制单人", "service": SVC,
            "label": LABEL, "steps": [1, 3], "hooks": []}

    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text
    assert r.json()["participants"] == [{
        **base, "identity": BOUND, "source": "exec_config",
        "account": {"id": id_a, "username": "po_pv-t24-a", "envId": env,
                    "isDefault": False}}]
    assert r.json()["auths"][LABEL]["username"] == "po_pv-t24-a"
    assert "password" not in r.json()["auths"][LABEL]

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [_over(OTHER)]})
    assert r.status_code == 200, r.text
    assert r.json()["participants"] == [{
        **base, "identity": OTHER, "source": "request_override",
        "originalIdentity": BOUND,
        "account": {"id": id_b, "username": "po_pv-t24-b", "envId": env,
                    "isDefault": False}}]
    assert r.json()["auths"][LABEL]["username"] == "po_pv-t24-b"

    # 没有映射、也不调整:缺口行 source / account 为 null,不带原条目
    await _patch_config(client, h, cfg_id, circled=(BOUND, OTHER))
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text
    assert r.json()["participants"] == [{
        **base, "identity": None, "source": None, "account": None}]


def test_ref_locations_reports_steps_and_hooks():
    """引用位置:步骤序号从 1 起、升序去重(``call.user`` 直引与模板引用都
    算);setup / teardown 条目没有序号,按所在槽记;没人引用的不在里面。"""
    defn = {
        "steps": [
            {"call": {"service": SVC, "user": "p-a-svc"}},
            {"headers": {"Authorization": "${auth.p-b-svc.token}"}},
            {"headers": {"Authorization": "${auth.p-a-svc.token}"}},
            {"headers": {"Authorization": "static"}},
        ],
        "config": {"setup": [{"name": "s", "params": {
            "t": "${auth.p-b-svc.token}"}},
            {"name": "s2", "headers": {"X": "${auth.p-b-svc.token}"}}],
            "teardown": [{"name": "t", "params": {
                "t": "${auth.p-b-svc.token}"}}]},
    }
    # 同一个槽里两个条目引用同一个标签:槽名只记一次
    assert participants.ref_locations(defn) == {
        "p-a-svc": {"steps": [1, 3], "hooks": []},
        "p-b-svc": {"steps": [2], "hooks": ["setup", "teardown"]},
    }
    assert participants.ref_locations(None) == {}


async def _account_id(uid: int, username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(AuthAccount.id).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == username))).scalar_one()


async def test_preview_rejects_malformed_overrides(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """手写 dict 入口:形状不对 422 participant_override_invalid(不留到解析
    里崩);不认识的键同样 422。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "po_shape", "sc-po-shape", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND})
    for bad in ("x", [{"key": "maker", "service": SVC}],
                [{**_over(OTHER), "url": "http://evil"}]):
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
            "participantOverrides": bad})
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["detail"]["code"] == "participant_override_invalid"
    # 发起与预检走 pydantic:同样 422
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id,
        participantOverrides=[{**_over(OTHER), "url": "http://evil"}]))
    assert r.status_code == 422, r.text
    r = await client.post("/api/run/precheck", headers=h, json=[{
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
        "participantOverrides": [{"key": "maker"}]}])
    assert r.status_code == 422, r.text


# ── 令牌面(第五步 5-1,Q06)与不支持的入口 ────────────────────────


_TOK_MAKER = "maker-entry"      # _token_fixture 的场景在 maker-entry 上声明 maker
_TOK_OTHER = "other-entry"      # 同环境另一个条目:不在缺省令牌范围里


def _tok_over(identity: str) -> list[dict]:
    return [{"key": "maker", "service": _TOK_MAKER, "identity": identity}]


async def test_token_face_accepts_overrides_on_all_three_faces(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """Q06(2026-12-28 定):令牌面的标准调用可带 participantOverrides,发起 /
    预检 / 预览与 JWT 面同一条解析 —— 令牌面没有映射(缺口)时本次临时指到
    maker-entry:预检通过并回带调整明细、预览的参与者行是它、发起 201 且
    引擎按它取用、换算表 / 快照 / config_json 记的都是它。候选读面仍是
    JWT 专属(401)—— 令牌调用方自己报条目名。"""
    plate_mock.behaviour = "echo"
    h, sid, scheme_id, _pid = await _token_fixture(client, "po_tok")
    label = participants.label_for("maker", _TOK_MAKER)
    over = _tok_over(_TOK_MAKER)

    # 不带调整:缺口(令牌面没有映射)→ 预检未过、发起 409(旧行为不变)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id})
    assert out["schemeValid"] is False and out["participantGaps"], out

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id,
        "participantOverrides": over})
    assert out["schemeValid"] is True, out
    row = out["participantOverrides"][0]
    assert (row["key"], row["service"], row["label"], row["identity"],
            row["originalIdentity"]) == ("maker", _TOK_MAKER, label,
                                         _TOK_MAKER, None)

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id,
        "participantOverrides": over})
    assert r.status_code == 200, r.text
    assert r.json()["participants"][0]["identity"] == _TOK_MAKER

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=over))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][label]["username"] == "po_tok-maker-entry"
    await _wait_terminal(ex_id)
    cfg = await _last_cfg()
    assert cfg["execSlotMap"] == {label: _TOK_MAKER}
    assert cfg["participantOverrides"][0]["identity"] == _TOK_MAKER
    assert cfg["token"]["id"] is not None          # 令牌发起的追溯块照写
    assert "credentialSource" not in cfg           # 个人池:键缺席(旧形状不变)
    _job, snap = await _frozen(ex_id)
    assert snap["slotMap"] == {label: _TOK_MAKER}

    # 令牌调用方自己报条目名:候选读面不向令牌开放
    r = await client.get("/api/runs/participant-candidates", headers=h,
                         params={"scenarioId": sid, "key": "maker",
                                 "service": _TOK_MAKER})
    assert r.status_code == 401, r.text


async def test_token_face_scope_compares_the_overridden_identity(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """范围比对的是调整后的最终身份:本次临时指到 other-entry(条目与账户都
    在,只是不在这枚令牌的范围里)→ 预检 scopeMissing 点名 other-entry、
    schemeValid=False;发起 403 带 missing、写 inbound.denied 审计、不建执行。
    不带调整仍是缺口 409(对照)。"""
    h, sid, scheme_id, _pid = await _token_fixture(client, "po_tokscope")

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id,
        "participantOverrides": _tok_over(_TOK_OTHER)})
    assert out["schemeValid"] is False, out
    assert out["scopeMissing"] == [{"kind": "auth", "name": _TOK_OTHER,
                                    "deleted": False}]
    assert out["participantGaps"] == []      # 缺口被调整补上了,拦的是范围

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=_tok_over(_TOK_OTHER)))
    assert r.status_code == 403, r.text
    det = r.json()["detail"]
    assert det["code"] == "resource_not_allowed"
    assert det["missing"] == [{"kind": "auth", "name": _TOK_OTHER,
                               "deleted": False}]
    async with db_module.SessionLocal() as s:
        denied = (await s.execute(sa.select(AuditLog).where(
            AuditLog.action == "inbound.denied"))).scalars().all()
    assert denied, "范围拒绝要写 inbound.denied 审计"
    await _no_execution(sid)

    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "participant_unmapped")


async def test_token_face_rejects_invalid_overrides(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """调整本身的四道核与 JWT 面同码:不是声明的「参与者 × 服务」→ 预检
    contextError、发起 409 participant_override_invalid;形状不对 422
    (pydantic)。都不建执行。"""
    h, sid, scheme_id, _pid = await _token_fixture(client, "po_tokbad")

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id,
        "participantOverrides": [
            {"key": "ghost", "service": _TOK_MAKER, "identity": _TOK_MAKER}]})
    assert out["schemeValid"] is False, out
    assert out["contextError"]["code"] == "participant_override_invalid"

    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=[
            {"key": "ghost", "service": _TOK_MAKER, "identity": _TOK_MAKER}]))
    assert (status, det["code"]) == (409, "participant_override_invalid")

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=[{"key": "maker"}]))
    assert r.status_code == 422, r.text
    await _no_execution(sid)


async def test_token_face_raw_accepts_overrides(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """RAW(``schemeId:"raw"``,零方案裸配方)同样可带调整:预检通过、发起 201,
    换算表记的是调整后的条目;方案仍是零(不带方案组合、carry 关闭的既有
    语义不变)。"""
    plate_mock.behaviour = "echo"
    h, sid, _scheme_id, _pid = await _token_fixture(client, "po_tokraw")
    label = participants.label_for("maker", _TOK_MAKER)

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": "raw",
        "participantOverrides": _tok_over(_TOK_MAKER)})
    assert out["schemeValid"] is True, out

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId="raw", dataSetIds=[],
        participantOverrides=_tok_over(_TOK_MAKER)))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][label]["username"] == "po_tokraw-maker-entry"
    await _wait_terminal(r.json()["executionId"])
    cfg = await _last_cfg()
    assert cfg["execSlotMap"] == {label: _TOK_MAKER}
    assert cfg["schemeId"] == "raw"


async def test_token_face_expected_resource_version_pairs_with_precheck(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """版本核对与页面路径同一对字段(令牌面本就不在禁带清单里,这里钉住):
    预检回的 resourceVersion 随发起带回 → 201;带一个对不上的 → 409
    run_resources_changed,不建执行。"""
    plate_mock.behaviour = "echo"
    h, sid, scheme_id, _pid = await _token_fixture(client, "po_tokver")
    over = _tok_over(_TOK_MAKER)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id,
        "participantOverrides": over})
    assert out["schemeValid"] is True, out
    assert out["resourceVersion"], out

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=over, expectedResourceVersion="stale-version"))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "run_resources_changed"
    await _no_execution(sid)

    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        participantOverrides=over,
        expectedResourceVersion=out["resourceVersion"]))
    assert r.status_code == 201, r.text


async def test_graph_and_adhoc_refuse_overrides(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """编排图逐单元取各自执行配置的映射、临时调用没有场景声明的参与者:
    带了 participantOverrides 一律 409 participant_overrides_unsupported,
    不静默丢弃,不建执行。"""
    h, _uid, sid, _scheme_id = await _pair(client, "po_unsup", "sc-po-unsup")
    over = [_over(BOUND)]
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "participantOverrides": over,
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": sid}]}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_overrides_unsupported"

    r = await client.post("/api/runs", headers=h, json={
        "steps": [{"endpoint": "fin.order.get", "service": SVC, "body": {}}],
        "participantOverrides": over})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_overrides_unsupported"
    await _no_execution(sid)


# ── 候选读面 ────────────────────────────────────────────────────


async def test_candidates_list_entries_on_the_base_service_with_pool_picks(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """同基础服务上的条目逐个按执行人个人池取用:取得到的带账户与登录口,
    没账户的标 account_missing、多候选的标 account_ambiguous;别的基础服务
    上的条目不在候选里;poolAccounts 是这个系统下个人池的全部账户。"""
    h, uid, sid, _scheme_id = await _pair(
        client, "po_cand", "sc-po-cand", extra=(OTHER,))
    env = await _env_id("env-po_cand")
    await _identity(NO_ACCOUNT, env, "po_cand-ghost")
    await _identity_on("po-elsewhere", OTHER_SVC, env, "po_cand-elsewhere")
    await _account(uid, env, "po_cand-elsewhere")
    await _identity("po-amb", env, "po_cand-amb")
    tag_a = await _env("env-po-cand-a")
    tag_b = await _env("env-po-cand-b")
    await _account(uid, tag_a, "po_cand-amb")
    await _account(uid, tag_b, "po_cand-amb")

    out = await _candidates(client, h, sid)
    assert (out["key"], out["display"], out["service"], out["label"]) == (
        "maker", "制单人", SVC, LABEL)
    assert out["baseService"] == SVC and out["system"] == SVC
    assert out["credentialSource"] == "personal"
    by = {c["aliasName"]: c for c in out["candidates"]}
    assert sorted(by) == sorted([BOUND, OTHER, "po-amb", NO_ACCOUNT])
    for alias, username in ((BOUND, "po_cand-t24-a"), (OTHER, "po_cand-t24-b")):
        c = by[alias]
        assert c["baseService"] == SVC and c["envId"] == env
        assert c["problem"] is None and c["loginUrl"] == "http://b0-login"
        assert c["account"]["username"] == username
        assert c["account"]["envId"] == env and c["account"]["isDefault"] is False
    assert by[NO_ACCOUNT]["problem"] == "account_missing"
    assert by[NO_ACCOUNT]["account"] is None
    assert by["po-amb"]["problem"] == "account_ambiguous"
    assert sorted(a["username"] for a in out["poolAccounts"]) == [
        "po_cand-amb", "po_cand-amb", "po_cand-elsewhere",
        "po_cand-t24-a", "po_cand-t24-b"]
    assert "password" not in str(out) and "account_fields" not in str(out)


async def test_candidates_gates(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """读闸同生效预览(读不到 404,不泄露存在性);声明的「参与者 × 服务」
    不在场景里 404 participant_not_declared;场景进了公共项目之后别人读得到
    —— 候选按读的人自己的池取用(不是属主的),选项目凭证 409
    credential_source_invalid(公共项目没有项目凭证)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "po_cg", "sc-po-cg")
    outsider = await register_and_login(client, "po_outsider", "pw123456")
    r = await client.get("/api/runs/participant-candidates", headers=outsider,
                         params={"scenarioId": sid, "key": "maker",
                                 "service": SVC})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "scenario_not_found"

    r = await client.get("/api/runs/participant-candidates", headers=h,
                         params={"scenarioId": sid, "key": "nobody",
                                 "service": SVC})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "participant_not_declared"

    # 场景迁到公共项目(迁移形态:方案行随场景同迁)→ 其他人读得到
    from app.models.composer_run_scheme import ComposerRunScheme
    from app.models.composer_scenario import ComposerScenario
    from app.services.zone import public_project_id
    from sqlalchemy import text as _txt
    async with db_module.SessionLocal() as s:
        pub = await public_project_id(s)
        await s.execute(_txt("SET CONSTRAINTS fk_scheme_scenario_zone DEFERRED"))
        await s.execute(sa.update(ComposerScenario).where(
            ComposerScenario.scenario_id == sid).values(project_id=pub))
        await s.execute(sa.update(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid).values(project_id=pub))
        await s.commit()

    out = await _candidates(client, outsider, sid)
    assert [c["aliasName"] for c in out["candidates"]] == [BOUND]
    assert out["candidates"][0]["problem"] == "account_missing"   # 属主的账户不算
    assert out["poolAccounts"] == []
    r = await client.get("/api/runs/participant-candidates", headers=outsider,
                         params={"scenarioId": sid, "key": "maker",
                                 "service": SVC, "credentialSource": "project"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "credential_source_invalid"


async def test_candidates_and_override_follow_the_project_pool(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目场景 + 项目凭证:候选按项目池取用(执行人个人池里没有这个账户);
    同一次发起的临时调整按同一个池装载。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "po_proj", "pw123456")
    pid = await _mk_project("po-proj", members={"po_proj": "member"})
    env = await _env("env-po-proj")
    await _identity(BOUND, env, "po_proj-pa")
    await _deploy(env)
    await _instance(env)
    await _project_account(pid, env, "po_proj-pa")
    sid = "sc-po-proj"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    scheme_id = await _default_scheme_id(sid)

    out = await _candidates(client, h, sid, credentialSource="project")
    assert out["credentialSource"] == "project"
    assert [c["account"]["username"] for c in out["candidates"]] == ["po_proj-pa"]
    assert [a["username"] for a in out["poolAccounts"]] == ["po_proj-pa"]
    # 不选项目凭证 = 个人池:同一个条目取不到账户
    out = await _candidates(client, h, sid)
    assert out["candidates"][0]["problem"] == "account_missing"
    assert out["poolAccounts"] == []       # 个人池在这个系统下没有账户

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        credentialSource="project",
        participantOverrides=[_over(BOUND, service=SVC)]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "po_proj-pa"


async def test_same_key_on_two_services_is_told_apart(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """同一个参与者键在两个服务上各有一个标签:调整按「键 × 服务」只落到
    点名的那一个,另一个照执行配置的映射。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "po_two", "sc-po-two", extra=(OTHER,))
    label_other = participants.label_for("maker", OTHER)
    # 两步:第 1 步在基础服务上引用 maker 的标签,第 2 步在别名式服务键上
    body = make_draft(sid, steps=[
        _step(LABEL), _step(label_other, service=OTHER)])
    body["definition"]["config"]["participants"] = [
        {"key": "maker", "display": "制单人", "services": {SVC: "", OTHER: ""}}]
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text
    # 执行配置行按目录服务存一条:两个标签都映射到 t24-a
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))
    def item(service: str) -> dict:
        return {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id,
                "participantOverrides": [_over(OTHER, service=service)]}

    # 调别名式服务键上的那一格:只它变,基础服务上的那格照执行配置的映射
    out = await _precheck_item(client, h, item(OTHER))
    assert out["schemeValid"] is True, out
    assert out["participantOverrides"] == [
        _row(OTHER, BOUND, service=OTHER, label=label_other)]

    r = await client.post("/api/runs/preview", headers=h, json=item(OTHER))
    assert r.status_code == 200, r.text
    rows = {p["service"]: p for p in r.json()["participants"]}
    assert (rows[SVC]["identity"], rows[SVC]["source"]) == (BOUND, "exec_config")
    assert "originalIdentity" not in rows[SVC]
    assert (rows[OTHER]["identity"], rows[OTHER]["source"],
            rows[OTHER]["originalIdentity"]) == (OTHER, "request_override", BOUND)
    assert (rows[OTHER]["label"], rows[OTHER]["steps"]) == (label_other, [2])
    assert rows[SVC]["steps"] == [1]

    # 反过来调基础服务上的那一格(两个方向都问一遍:存量里键的先后不由
    # 声明顺序定,jsonb 按键长排序 —— 只问一个方向,「取第一个」也能蒙对)
    out = await _precheck_item(client, h, item(SVC))
    assert out["schemeValid"] is True, out
    assert out["participantOverrides"] == [
        _row(OTHER, BOUND, service=SVC, label=LABEL)]

    r = await client.post("/api/runs/preview", headers=h, json=item(SVC))
    assert r.status_code == 200, r.text
    rows = {p["service"]: p for p in r.json()["participants"]}
    assert (rows[SVC]["identity"], rows[SVC]["source"],
            rows[SVC]["originalIdentity"]) == (OTHER, "request_override", BOUND)
    assert (rows[OTHER]["identity"], rows[OTHER]["source"]) == (BOUND, "exec_config")
    assert "originalIdentity" not in rows[OTHER]
