"""各入口接进统一的生效执行上下文(第三步「编排与运行」开场,2026-12-21;
页面稿 §6 第三步;台账 §3.138)。

映射来源第一步时,场景集与集成链没有接统一执行上下文,步骤引用了参与者
标签的场景在这些入口上显式拒绝 ``participant_unsupported``
(test_participant_unsupported)。第三步开场逐个接进来:参与者在哪解析、
缺口 / 撞名 / 映射失效怎么报,与库场景的预检、发起同一条链。

按入口收:已接进的入口在这里钉行为。集成链在第三步最后一片接进
(台账 §3.159,见 test_integration_participants)。当前已接:

* 场景集聚合模式 —— 成员经 ``dispatch_run`` 走库场景那条链;
* 场景集编排模式与编排图入口 —— 逐单元的生效执行上下文
  (``graph_dispatch.resolve_unit_contexts``):缺槽清单、物化、校验三处
  共用同一份;凭证按单元带各自的换算表装载。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.execution import Execution
from app.services import graph_dispatch

from tests.helpers import make_draft, register_and_login
from tests.helpers import wait_until as _wait
from tests.test_access_tokens import _user_id
from tests.test_exec_config_chain import _last_cfg
from tests.test_participant_resolution import (
    BOUND,
    DECL,
    LABEL,
    OTHER,
    _no_execution,
    _pair,
    _project_default,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _deploy,
    _env,
    _identity,
    _instance,
    _scenario_project_id,
    _step,
)
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final


async def _mk_suite(client, h: dict, sid: str) -> int:
    r = await client.post("/api/suites", headers=h,
                          json={"name": "参与者集", "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "aggregate",
        "members": [{"scenarioId": sid}], "modeConfig": {}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_aggregate_member_with_a_gap_is_skipped_by_the_unified_context(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """步骤引用了参与者、所选取的执行配置行里没有映射:校验面与库场景的
    预检同一条结论(默认方案不可跑,原因点名待匹配的标签);发起时该成员
    归 skipped、原因 participant_unmapped,不建执行。此前是一条笼统的
    「场景集暂不支持」(participant_unsupported,已退出契约)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_gap", "sc-pe-gap")
    suite_id = await _mk_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert "participant_unsupported" not in [i["code"] for i in items], items
    item = next(i for i in items if i["code"] == "scheme_invalid")
    assert item["level"] == "warn" and item["units"] == [sid], item
    assert "参与者待匹配" in item["message"], item
    assert LABEL in item["message"], item

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code in (200, 201), r.text
    assert r.json()["started"] == [], r.json()
    assert r.json()["skipped"] == [
        {"scenarioId": sid, "reason": "participant_unmapped"}], r.json()
    await _no_execution(sid)


async def test_aggregate_member_runs_once_mapped(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行里有映射:成员照常发起,执行与库场景直接发起同一份 ——
    引擎拿到的 users 以声明标签为键、值是映射到的条目的账户;执行快照的
    slotMap 是「标签 → 条目名」。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, _scheme_id = await _pair(client, "pe_map", "sc-pe-map")
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    suite_id = await _mk_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    assert not [i for i in r.json()["items"] if i["level"] == "error"], r.json()
    assert not [i for i in r.json()["items"] if i["code"] == "scheme_invalid"], (
        r.json())

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["skipped"] == [] and len(body["started"]) == 1, body
    await _wait(lambda: len(cases) >= 1)
    users = cases[0]["config"]["users"]
    assert users[LABEL]["username"] == "pe_map-t24-a"
    assert (await _last_cfg())["execSlotMap"] == {LABEL: BOUND}


async def _mk_orch_suite(client, h: dict, sid: str) -> int:
    r = await client.post("/api/suites", headers=h,
                          json={"name": "参与者编排集", "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "compose", "members": [{"scenarioId": sid}],
        "modeConfig": {"units": {sid: {"ref": "a"}}}})
    assert r.status_code == 200, r.text
    return suite_id


async def test_orchestration_unit_with_a_gap_is_refused_before_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """编排模式(图不能跳过单元):校验面 error 条目、码与派发面相同
    (participant_unmapped)并定位到单元;发起在派发前 409 同码 —— 不再是
    笼统的「场景集暂不支持」,也不等到执行期才失败。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_orc_gap", "sc-pe-orc-gap")
    suite_id = await _mk_orch_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False, body
    item = next(i for i in body["items"] if i["level"] == "error")
    assert item["code"] == "participant_unmapped", body
    assert item["units"] == [sid] and item["refs"] == ["a"], item
    assert "maker" in item["message"], item          # 与派发面同一句(unmapped_message)

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_unmapped", detail
    assert detail["unit"] == "a", detail
    assert [g["label"] for g in detail["participants"]] == [LABEL], detail
    from app.core import db as db_module
    from app.models.execution import Execution
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


async def test_orchestration_unit_runs_once_mapped(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行里有映射:编排照常发起;下发给执行器的那个单元里,users
    以声明标签为键、值是映射到的条目的账户(与库场景直接发起同一份)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_orc_map", "sc-pe-orc-map")
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    suite_id = await _mk_orch_suite(client, h, sid)

    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True, r.json()

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.last_error)
    assert len(launched) == 1, launched
    users = launched[0]["units"][0]["scenario"]["config"]["users"]
    assert users[LABEL]["username"] == "pe_orc_map-t24-a"


async def test_graph_run_entry_follows_the_unified_context(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """编排图入口(POST /api/runs 带 graph):缺口 → 派发段按逐单元上下文
    409 同码、不建执行;映射上了 → 201,下发的单元带映射到的账户。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pe_graph", "sc-pe-graph")
    body = {"scenarioId": sid, "dataSetIds": [],
            "graph": {"mode": "aggregate",
                      "units": [{"ref": "a", "scenarioId": sid}]}}

    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "participant_unmapped", detail
    assert detail["unit"] == "a", detail
    await _no_execution(sid)

    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed")))
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.last_error)
    users = launched[0]["units"][0]["scenario"]["config"]["users"]
    assert users[LABEL]["username"] == "pe_graph-t24-a"


# ── 第二十四轮外部评审(2026-12-21):编排单元的账户与环境只认自己的 ──────
#
# P1-01:单元映射到的条目解不到账户(缺账户 / 歧义)时,整图凭证合并把别的
# 单元**同名声明标签**的账户补了进来 —— B 的执行配置指定了另一个身份,物化
# 出来用的却是 A 的账户。这里钉三件事:合并不补(物化层)、发起在派发前拒
# (个人池与项目池同闸,与编排图入口一致)、校验面逐单元报(不再被别的单元
# 的同名标签掩盖)。
# P2-01:单元内环境混拼此前只在 Worker 物化时判(校验面 error、发起却受理,
# 最终收成 plate_rejected、领域原因丢失)—— 派发前逐单元判,与其余领域结论
# 同位 409 env_mixed(带 unit 与 identities)。

SHARED = "shared-maker"     # 两个场景共用的声明标签(自定义标签,不是条目名)


async def _same_label_two_units(client, username: str, sid_a: str, sid_b: str, *,
                                b_account: bool = True) -> tuple[dict, int, str, str]:
    """同一用户、同一项目(私有空间)下两个场景:声明标签 ``SHARED`` 相同、
    参与者键不同(maker / checker);项目默认行把两个键映射到不同条目
    (t24-a / t24-b)。``b_account=False`` = t24-b 只有条目、没有账户。
    返回 (请求头, 用户 id, 场景 a 的 id, 场景 b 的 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    await _identity(BOUND, env, f"{username}-{BOUND}")
    await _account(uid, env, f"{username}-{BOUND}")
    await _identity(OTHER, env, f"{username}-{OTHER}")
    if b_account:
        await _account(uid, env, f"{username}-{OTHER}")
    await _deploy(env)
    await _instance(env)
    for sid, key, display in ((sid_a, "maker", "制单人"),
                              (sid_b, "checker", "复核人")):
        draft = make_draft(sid, steps=[_step(SHARED)])
        draft["definition"]["config"]["participants"] = [
            {"key": key, "display": display, "services": {SVC: SHARED}}]
        r = await client.post("/api/scenarios", headers=h, json=draft)
        assert r.status_code in (200, 201), r.text
    pid = await _scenario_project_id(sid_a)
    assert await _scenario_project_id(sid_b) == pid
    await _project_default(pid, mapping={"maker": BOUND, "checker": OTHER},
                           circled=(BOUND, OTHER))
    return h, uid, sid_a, sid_b


async def _mk_orch_suite_of(client, h: dict, units: dict[str, str],
                            name: str) -> int:
    """编排模式场景集:``units`` = {场景 id: 单元 ref}。"""
    r = await client.post("/api/suites", headers=h,
                          json={"name": name, "description": ""})
    assert r.status_code in (200, 201), r.text
    suite_id = r.json()["suiteId"]
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=h, json={
        "rev": 0, "mode": "compose",
        "members": [{"scenarioId": s} for s in units],
        "modeConfig": {"units": {s: {"ref": ref} for s, ref in units.items()}}})
    assert r.status_code == 200, r.text
    return suite_id


async def _no_suite_execution(suite_id: int) -> None:
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            sa.select(Execution.id).where(Execution.suite_id == suite_id))
        ).scalar_one_or_none() is None


async def _executions_of(uid: int) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(sa.func.count()).select_from(Execution)
            .where(Execution.owner_id == uid))).scalar_one()


async def test_units_each_load_their_own_account_for_the_same_label(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """对照组:两个单元声明同一个标签、映射到不同条目,账户都在 —— 各自
    装载自己的账户(整图并集不改变本单元自己的那一格)。"""
    h, _uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_ok", "sc-pe-u2-ok-a", "sc-pe-u2-ok-b")
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "同标签两单元")
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True, r.json()

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 201, r.text
    ex = await _wait_final(r.json()["executionId"])
    assert ex.status == "done", (ex.status, ex.last_error)
    users = {u["ref"]: u["scenario"]["config"]["users"] for u in launched[0]["units"]}
    assert users["a"][SHARED]["username"] == "pe_u2_ok-t24-a", users
    assert users["b"][SHARED]["username"] == "pe_u2_ok-t24-b", users


async def test_a_unit_without_its_own_account_never_borrows_the_same_label(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """物化层:t24-b 只有条目、没有账户 —— 单元 b 不注入这个标签,也**不借**
    单元 a 的同名标签(此前合并时 seen 只收「成功装载的凭证」,a 的账户被补进
    b)。不同声明名之间的整图共享照旧。"""
    _h, uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_gap", "sc-pe-u2-gap-a", "sc-pe-u2-gap-b", b_account=False)
    async with db_module.SessionLocal() as s:
        graph = await graph_dispatch.materialize_graph(s, uid, {
            "mode": "aggregate",
            "units": [{"ref": "a", "scenarioId": sid_a},
                      {"ref": "b", "scenarioId": sid_b}]})
    users = {u["ref"]: (u["scenario"]["config"].get("users") or {})
             for u in graph["units"]}
    assert users["a"][SHARED]["username"] == "pe_u2_gap-t24-a", users
    assert SHARED not in users["b"], users


async def test_validation_names_the_unit_whose_own_account_is_missing(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """校验面逐单元判:t24-b 没有账户 → auth_alias_unresolved 只点名单元 b
    (此前全图别名求并集:a 解到了,b 的同名标签缺失就被掩盖)。"""
    h, _uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_val", "sc-pe-u2-val-a", "sc-pe-u2-val-b", b_account=False)
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "缺账户校验")
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    items = [i for i in r.json()["items"] if i["code"] == "auth_alias_unresolved"]
    assert [(i["refs"], i["units"]) for i in items] == [(["b"], [sid_b])], items
    assert SHARED in items[0]["message"], items


# ── 第二十五轮外部评审(2026-12-22):编排预检与发起同一结论 ────────────────
#
# P2-01:编排模式图不能跳过单元,必需账户缺失 / 歧义时发起必然 409;校验面
# 此前只报 warn、ok 仍为 true —— 运行按钮可点、点了必败。升为 error、
# ok:false(前端「服务端结论 ok 才放行」,不用改);单元与修复指引照旧点名。
# 聚合模式不动(成员缺槽走库场景预检那条链,语义不变)。

async def test_validation_blocks_when_a_unit_cannot_run(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """单元 b 自己的账户缺失:校验面 ok:false + error 条目(auth_alias_unresolved,
    定位到单元 b、文案指向「凭证管理」),不再给「pass」结论。"""
    h, _uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u3_val", "sc-pe-u3-val-a", "sc-pe-u3-val-b", b_account=False)
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "缺账户禁跑")
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False, body
    item = next(i for i in body["items"] if i["code"] == "auth_alias_unresolved")
    assert item["level"] == "error", item
    assert item["refs"] == ["b"] and item["units"] == [sid_b], item
    assert "凭证管理" in item["message"], item
    assert not [i for i in body["items"] if i["code"] == "pass"], body


async def test_validation_blocks_when_a_units_target_is_ambiguous(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """歧义同理:单元 b 映射到的条目有两个候选账户、没有同标签唯一命中,
    发起 409 auth_aliases_ambiguous —— 校验面同一条 error、ok:false。"""
    h, uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u3_amb", "sc-pe-u3-amb-a", "sc-pe-u3-amb-b", b_account=False)
    for n in ("x1", "x2"):
        env2 = await _env(f"env-pe_u3_amb-{n}")
        await _account(uid, env2, "pe_u3_amb-t24-b")
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "歧义禁跑")
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False, body
    item = next(i for i in body["items"] if i["code"] == "auth_alias_unresolved")
    assert item["level"] == "error" and item["refs"] == ["b"], item


async def test_launch_refuses_before_dispatch_when_a_units_own_account_is_missing(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """发起面:个人凭证池下单元 b 自己的账户缺失 —— 与项目池、与编排图入口
    同闸,派发前 409 auth_aliases_missing(credentialSource=personal),不建
    执行(此前个人池不拦,受理后在执行期才失败,或串用单元 a 的账户)。"""
    h, _uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_run", "sc-pe-u2-run-a", "sc-pe-u2-run-b", b_account=False)
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "缺账户发起")
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "auth_aliases_missing", detail
    assert detail["credentialSource"] == "personal", detail
    assert detail["aliases"] == [SHARED], detail
    await _no_suite_execution(suite_id)


async def test_launch_refuses_before_dispatch_when_a_units_target_is_ambiguous(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """发起面:单元 b 映射到的条目有两个候选账户、没有同标签唯一命中
    (歧义同样不注入)—— 个人池下同样在派发前拒,码 auth_aliases_ambiguous。"""
    h, uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_amb", "sc-pe-u2-amb-a", "sc-pe-u2-amb-b", b_account=False)
    # 条目 t24-b 的标签是 env-pe_u2_amb;它的两个候选账户都挂在别的标签上
    for n in ("x1", "x2"):
        env2 = await _env(f"env-pe_u2_amb-{n}")
        await _account(uid, env2, "pe_u2_amb-t24-b")
    suite_id = await _mk_orch_suite_of(
        client, h, {sid_a: "a", sid_b: "b"}, "歧义发起")
    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "auth_aliases_ambiguous", detail
    assert detail["credentialSource"] == "personal", detail
    assert detail["aliases"] == [SHARED], detail
    await _no_suite_execution(suite_id)


async def test_graph_run_entry_refuses_the_same_units_before_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """对照(编排图入口本来就是双池同闸):同样的两个单元经 POST /api/runs
    带 graph 发起,个人池缺账户同样 409 auth_aliases_missing、不建执行。"""
    h, uid, sid_a, sid_b = await _same_label_two_units(
        client, "pe_u2_gr", "sc-pe-u2-gr-a", "sc-pe-u2-gr-b", b_account=False)
    body = {"scenarioId": sid_a, "dataSetIds": [],
            "graph": {"mode": "aggregate",
                      "units": [{"ref": "a", "scenarioId": sid_a},
                                {"ref": "b", "scenarioId": sid_b}]}}
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "auth_aliases_missing", detail
    assert detail["credentialSource"] == "personal", detail
    assert detail["aliases"] == [SHARED], detail
    assert await _executions_of(uid) == 0


@pytest.mark.parametrize("other_account", [True, False],
                         ids=["accounts-ok", "other-account-missing"])
async def test_mixed_env_unit_is_refused_before_dispatch(
    client, plate_mock: PlateMock, other_account,  # noqa: F811
):
    """编排单元里两个身份落在不同标签(第一步经参与者映射用 A,第二步直引
    B):校验面 error env_mixed,发起面此前仍受理(混拼推迟到 Worker 物化才
    判,收成 plate_rejected)—— 现在派发前逐单元判,场景集与编排图入口都
    409 env_mixed(带 unit 与 identities,与库场景派发面同形状),不建执行。

    ``other-account-missing``:混拼与缺账户并存时仍报混拼 —— 派发前判定先
    判标签、后取用(库场景链同样混拼先于账户缺失);冻结点里另有一句同判
    是不出门的兜底,两道并存时只靠它,缺槽会抢在混拼前面报出来。"""
    tag = "ok" if other_account else "gap"
    username, sid = f"pe_u_mix_{tag}", f"sc-pe-u-mix-{tag}"
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env1, env2 = await _env("env-u-mix-1"), await _env("env-u-mix-2")
    for alias, env in ((BOUND, env1), (OTHER, env2)):
        await _identity(alias, env, f"{username}-{alias}")
        if other_account or alias == BOUND:      # 条目在、账户缺的那一半
            await _account(uid, env, f"{username}-{alias}")
        await _deploy(env)
        await _instance(env)
    draft = make_draft(sid, steps=[_step(LABEL), _step(OTHER)])
    draft["definition"]["config"]["participants"] = DECL
    r = await client.post("/api/scenarios", headers=h, json=draft)
    assert r.status_code in (200, 201), r.text
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND}, circled=(BOUND, OTHER))

    suite_id = await _mk_orch_suite_of(client, h, {sid: "a"}, "混拼单元")
    r = await client.post(f"/api/suites/{suite_id}/validate", headers=h)
    assert r.status_code == 200, r.text
    mixed = [i for i in r.json()["items"] if i["code"] == "env_mixed"]
    assert mixed and mixed[0]["refs"] == ["a"], r.json()

    r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "env_mixed" and detail["unit"] == "a", detail
    assert detail["identities"] == {BOUND: env1, OTHER: env2}, detail
    await _no_suite_execution(suite_id)

    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [],
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": sid}]}})
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "env_mixed" and detail["unit"] == "a", detail
    assert detail["identities"] == {BOUND: env1, OTHER: env2}, detail
    assert await _executions_of(uid) == 0
