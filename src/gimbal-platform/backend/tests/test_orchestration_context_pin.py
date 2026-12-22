"""编排入队之后执行上下文的一致性(第二十五轮外部评审,2026-12-22;
页面稿 §6 第三步;台账 §3.140)。

场景集编排发起与编排图入口入队时,任务里此前只有单元规格(graph_spec):
Worker 物化时重新读项目默认行、重新解析映射 —— 入队之后改了执行配置
(或条目改指了别的账户),同一次执行就静默换成另一套账户下发。

这里钉:

* 派发时把逐单元的生效执行上下文钉进任务(``context_pin``:生效配置行的
  执行投影、注入清单、换算表、每个声明名落到哪个账户、执行标签),Worker
  物化前按同一份核对 —— 不一致不下发,执行按 failed 收口、dispatcherError
  写明哪个单元的什么变了、请重新发起;
* 核对的是执行投影而不是修订号:只改名字(不进执行投影)照常执行;
* 凭证装载消费**核对过的取用结果**(按落到的账户 id 取行解密),不按条目
  名再解析一遍 —— 核对通过之后条目改指了账户,下发的仍是核对时落到的账户;
  账户被删了不下发(此前装载自己再解析:核对通过之后改指,下发新账户;
  账户没了,静默少一份凭证下发);
* 没跑成的执行不再收成 done —— 没下发就失败(物化阶段的领域拒绝 / 上下文
  变了 / 下发之前异常)、下发之后任务体异常、执行器没起来。此前单元全记
  blocked、failed=0,执行按计数推导成 done,原因只在图行与日志里;现在
  显式 failed + 原因,没出结果的单元计入失败。
"""
from __future__ import annotations

import asyncio
import copy

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Environment, ExecConfig, ServiceIdentity
from app.models.auth_account import AuthAccount
from app.models.execution import ExecutionJob, ExecutionRow
from app.services import graph_dispatch, run_prepare
from app.services.graph_dispatch import GraphDispatchError

from tests.test_participant_entries import (
    SHARED,
    _mk_orch_suite_of,
    _same_label_two_units,
)
from tests.test_participant_resolution import BOUND, OTHER, _set_project_default_mapping
from tests.test_precheck_dispatch_consistency import (
    _account,
    _scenario_project_id,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final

ENTRIES = ("suite", "graph")     # 场景集编排发起 / 编排图入口(POST /api/runs)


class _Gate:
    """把 Worker 挡在物化之前:入队之后、重新解析之前改布景。"""

    def __init__(self, monkeypatch) -> None:
        self.entered = asyncio.Event()
        self._release = asyncio.Event()
        self._left = asyncio.Event()
        self._closed = False
        orig = graph_dispatch.materialize_graph

        async def _gated(*a, **kw):
            self.entered.set()
            await self._release.wait()
            try:
                if self._closed:       # 用例已经结束:不再往下物化
                    raise RuntimeError("用例已结束,不再物化")
                return await orig(*a, **kw)
            finally:
                self._left.set()

        monkeypatch.setattr(graph_dispatch, "materialize_graph", _gated)

    async def hold(self) -> None:
        """等 Worker 走到物化之前(任务已入队、上下文还没重新解析)。"""
        await asyncio.wait_for(self.entered.wait(), 10)

    def open(self) -> None:
        """放行:Worker 用改过的布景重新解析。"""
        self._release.set()

    async def close(self) -> None:
        """收尾:用例失败也放行,别把 Worker 留在物化之前。"""
        self._closed = True
        self._release.set()
        if self.entered.is_set():
            await asyncio.wait_for(self._left.wait(), 10)


@pytest.fixture
async def worker_gate(monkeypatch) -> _Gate:
    gate = _Gate(monkeypatch)
    yield gate
    await gate.close()


async def _launch(client, h: dict, entry: str, units: dict[str, str],
                  username: str) -> int:
    """两个单元(a / b)经指定入口入队,返回执行 id。"""
    if entry == "suite":
        suite_id = await _mk_orch_suite_of(client, h, units, f"{username} 编排集")
        r = await client.post(f"/api/suites/{suite_id}/run", headers=h)
    else:
        sid = next(iter(units))
        r = await client.post("/api/runs", headers=h, json={
            "scenarioId": sid, "dataSetIds": [],
            "graph": {"mode": "aggregate",
                      "units": [{"ref": ref, "scenarioId": sid}
                                for sid, ref in units.items()]}})
    assert r.status_code == 201, r.text
    return r.json()["executionId"]


def _sids(tag: str) -> tuple[str, str]:
    """两个场景 id(场景 id 只认小写字母、数字与连字符)。"""
    return f"sc-pe-pin-{tag}-a", f"sc-pe-pin-{tag}-b"


async def _rows(execution_id: int) -> list[ExecutionRow]:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(ExecutionRow).where(ExecutionRow.execution_id == execution_id)
            .order_by(ExecutionRow.seq))).scalars().all()


async def _assert_undispatched_failure(execution_id: int, *, head: str,
                                       needle: str, row_status: str) -> str:
    """没下发就失败:执行 failed、dispatcherError 以处置指引开头(列表首屏
    的失败原因截断到 512 字,指引不能被截掉),其后是 ``head``(领域码)与
    ``needle``;图行记 ``row_status`` 并带同一句原因,单元行 blocked;未跑的
    单元计入失败(不是跳过)。返回原因。"""
    ex = await _wait_final(execution_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    reason = (ex.config_json or {}).get("dispatcherError") or ""
    assert reason.startswith("执行未下发,请处理后重新发起:"), reason
    assert head in reason and needle in reason, reason
    rows = await _rows(execution_id)
    assert [(r.unit_id, r.status) for r in rows] == [
        ("graph", row_status), ("a", "blocked"), ("b", "blocked")], rows
    assert rows[0].run_error == reason, rows[0].run_error
    assert (ex.passed, ex.failed, ex.skipped) == (0, 2, 0), (
        ex.passed, ex.failed, ex.skipped)
    return reason


def _dispatched(launched: list[dict]) -> dict[str, str]:
    """执行器收到的 {单元 ref: 声明标签 SHARED 落到的账户}。"""
    return {u["ref"]: (u["scenario"]["config"].get("users") or {})
            .get(SHARED, {}).get("username")
            for g in launched for u in g["units"]}


async def _assert_terminated(execution_id: int, launched: list[dict],
                             *needles: str) -> str:
    """上下文核对不上:没下发执行器(launched 为空),其余同未下发的失败。
    先等终态再判 launched —— 放行那一刻 Worker 才刚恢复,清单还是空的。"""
    reason = await _assert_undispatched_failure(
        execution_id, head="execution_context_changed",
        needle=needles[0], row_status="dispatcher_error")
    for needle in needles[1:]:
        assert needle in reason, reason
    assert launched == [], f"上下文已变化,不得下发执行器(实际下发:{_dispatched(launched)})"
    return reason


@pytest.mark.parametrize("entry", ENTRIES)
async def test_mapping_changed_after_enqueue_terminates_instead_of_switching(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """两个单元的映射在入队之后对调(管理员改了项目默认行)。修复前 Worker
    重新解析:单元 a 用 t24-b 的账户、b 用 t24-a 的账户照常跑完。现在任务里
    带着派发时钉住的上下文(换算表、落到的账户),Worker 核对不上就不下发,
    执行 failed、原因点名单元与映射变化。"""
    user, sid_a, sid_b = f"pe_pin_swap_{entry}", *_sids(f"swap-{entry}")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    pid = await _scenario_project_id(sid_a)
    await _set_project_default_mapping(pid, {"maker": OTHER, "checker": BOUND})
    worker_gate.open()
    await _assert_terminated(ex_id, launched, "单元 a", "单元 b", SHARED)

    # 任务里钉住的是派发那一刻的上下文(逐单元:换算表 + 每个声明名落到的账户),
    # 不随之后的修改变
    async with db_module.SessionLocal() as s:
        job = (await s.execute(sa.select(ExecutionJob).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()
    pin = job.payload["args"]["context_pin"]
    assert set(pin["units"]) == {"a", "b"}, pin
    assert pin["units"]["a"]["slotMap"] == {SHARED: BOUND}, pin
    assert pin["units"]["b"]["slotMap"] == {SHARED: OTHER}, pin
    assert pin["units"]["a"]["accounts"] != pin["units"]["b"]["accounts"], pin


async def test_account_repointed_after_enqueue_terminates_too(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """执行配置行没动,条目 t24-b 改指了另一个账户:换算表不变、落到的账户
    变了 —— 同样核对不上(钉的是账户,不只是配置行)。"""
    user, sid_a, sid_b = "pe_pin_acct", *_sids("acct")
    h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    async with db_module.SessionLocal() as s:
        env_id = (await s.execute(sa.select(Environment.id).where(
            Environment.name == f"env-{user}"))).scalar_one()
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == OTHER).values(
            ref_username=f"{user}-other"))
        await s.commit()
    await _account(uid, env_id, f"{user}-other")
    worker_gate.open()
    await _assert_terminated(ex_id, launched, "单元 b", "账户")


async def test_config_content_changed_after_enqueue_terminates(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """配置行的执行内容变了、账户没变(圈定多圈了一个条目):执行消费的必须是
    确认时的那一行 —— 同样终止(fail-closed,不猜这次改动影不影响身份)。"""
    user, sid_a, sid_b = "pe_pin_cfg", *_sids("cfg")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "graph", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    pid = await _scenario_project_id(sid_a)
    async with db_module.SessionLocal() as s:
        cfg = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.project_id == pid,
            ExecConfig.is_default.is_(True)))).scalar_one()
        systems = [dict(x) for x in (cfg.payload or {}).get("systems") or []]
        systems[0]["aliases"] = [*systems[0]["aliases"], "t24-spare"]
        cfg.payload = {"systems": systems}
        await s.commit()
    worker_gate.open()
    await _assert_terminated(ex_id, launched, "执行配置")


async def test_rename_only_after_enqueue_still_runs(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """对照:入队之后只改了配置行的名字(不进执行投影)—— 账户与映射都没变,
    照常执行,下发的仍是确认时那两个账户。"""
    user, sid_a, sid_b = "pe_pin_rename", *_sids("rename")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    pid = await _scenario_project_id(sid_a)
    async with db_module.SessionLocal() as s:
        cfg = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.project_id == pid,
            ExecConfig.is_default.is_(True)))).scalar_one()
        cfg.name = "常设(改名)"
        await s.commit()
    worker_gate.open()
    ex = await _wait_final(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert not (ex.config_json or {}).get("dispatcherError"), ex.config_json
    assert len(launched) == 1, launched
    users = {u["ref"]: u["scenario"]["config"]["users"] for u in launched[0]["units"]}
    assert users["a"][SHARED]["username"] == f"{user}-{BOUND}", users
    assert users["b"][SHARED]["username"] == f"{user}-{OTHER}", users


async def test_job_without_a_pin_is_not_checked(
        client, plate_mock: PlateMock,  # noqa: F811
):
    """升级前入队的存量任务没有 context_pin:不核对、照旧物化(缺键不是
    「上下文变了」)。"""
    user, sid_a, sid_b = "pe_pin_legacy", *_sids("legacy")
    _h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    pid = await _scenario_project_id(sid_a)
    await _set_project_default_mapping(pid, {"maker": OTHER, "checker": BOUND})
    async with db_module.SessionLocal() as s:
        graph = await graph_dispatch.materialize_graph(s, uid, {
            "mode": "aggregate",
            "units": [{"ref": "a", "scenarioId": sid_a},
                      {"ref": "b", "scenarioId": sid_b}]})
    users = {u["ref"]: u["scenario"]["config"]["users"] for u in graph["units"]}
    assert users["a"][SHARED]["username"] == f"{user}-{OTHER}", users


def _mutate_after_check(monkeypatch, mutate) -> None:
    """在 Worker **核对通过之后、装载凭证之前**改布景。挂在逐单元地址解析
    上(物化里排在上下文核对之后、凭证装载之前):第一次被调到时先执行
    ``mutate`` 再继续。要配合 ``worker_gate`` —— 先把 Worker 挡在物化之前,
    挂好钩再放行,派发那一侧的地址解析不会误触。"""
    orig = graph_dispatch.service_aliases.base_urls_for
    fired: list[int] = []

    async def _gated(*a, **kw):
        if not fired:
            fired.append(1)
            await mutate()
        return await orig(*a, **kw)

    monkeypatch.setattr(graph_dispatch.service_aliases, "base_urls_for", _gated)


async def _repoint_other(user: str, uid: int) -> None:
    """条目 t24-b 改指另一个账户(新账户同标签,取用唯一命中)。"""
    async with db_module.SessionLocal() as s:
        env_id = (await s.execute(sa.select(Environment.id).where(
            Environment.name == f"env-{user}"))).scalar_one()
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == OTHER).values(
            ref_username=f"{user}-other"))
        await s.commit()
    await _account(uid, env_id, f"{user}-other")


@pytest.mark.parametrize("entry", ENTRIES)
async def test_repoint_after_the_check_passes_loads_the_checked_account(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """核对通过**之后**、装载之前,单元 b 的条目改指了另一个账户。核对过的
    是「b 落到原账户」—— 装载就必须还是原账户:凭证装载消费核对时留下的
    取用结果,不按条目名再解析一遍(此前装载自己再解析,下发的就是新账户,
    执行照常 done)。"""
    user, sid_a, sid_b = f"pe_pin_late_{entry}", *_sids(f"late-{entry}")
    h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    _mutate_after_check(monkeypatch, lambda: _repoint_other(user, uid))
    worker_gate.open()

    ex = await _wait_final(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert not (ex.config_json or {}).get("dispatcherError"), ex.config_json
    assert len(launched) == 1, launched
    users = {u["ref"]: u["scenario"]["config"]["users"] for u in launched[0]["units"]}
    assert users["a"][SHARED]["username"] == f"{user}-{BOUND}", users
    assert users["b"][SHARED]["username"] == f"{user}-{OTHER}", (
        "核对通过之后条目改指,下发的必须是核对时落到的账户", users)


@pytest.mark.parametrize("entry", ENTRIES)
async def test_account_deleted_after_the_check_passes_stops_dispatch(
        client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """核对通过之后、装载之前,单元 b 落到的账户被删了:不带着少了一份凭证
    的清单下发(此前装载解不到就静默跳过,单元到执行期才因缺凭证失败)——
    执行 failed、原因点名单元与账户,同 ``execution_context_changed``。"""
    user, sid_a, sid_b = f"pe_pin_gone_{entry}", *_sids(f"gone-{entry}")
    h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)

    async def drop_account() -> None:
        async with db_module.SessionLocal() as s:
            await s.execute(sa.delete(AuthAccount).where(
                AuthAccount.owner_id == uid,
                AuthAccount.username == f"{user}-{OTHER}"))
            await s.commit()

    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    _mutate_after_check(monkeypatch, drop_account)
    worker_gate.open()
    reason = await _assert_terminated(ex_id, launched, "单元 b", "已不存在")
    assert "取用的账户 #" in reason, reason


async def test_loading_consumes_the_checked_pick_at_service_level(
        client, plate_mock: PlateMock,  # noqa: F811
):
    """服务层同一结论:取用结果定了之后条目改指,装载仍是取用结果里的账户,
    注入标签是声明名;取用到的账户被删,装载直接抛错(不静默少一份)。"""
    user, sid_a, sid_b = "pe_pin_consume", *_sids("consume")
    _h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    graph_req = {"mode": "aggregate",
                 "units": [{"ref": "a", "scenarioId": sid_a},
                           {"ref": "b", "scenarioId": sid_b}]}
    async with db_module.SessionLocal() as s:
        resolved = await graph_dispatch.resolve_graph_units(
            s, graph_req["units"], uid)
        ctxs = await graph_dispatch.resolve_unit_contexts(
            s, graph_req, resolved, uid)
        _drift, picked = await graph_dispatch.context_pin_drift(
            s, resolved, ctxs, uid, pin=None)
        await _repoint_other(user, uid)
    auths = await graph_dispatch.unit_exec_auths(
        db_module.SessionLocal, ctxs, picked=picked)
    assert [(r["unit"]["ref"], [(a.alias, a.username) for a in own])
            for r, own in zip(resolved, auths)] == [
        ("a", [(SHARED, f"{user}-{BOUND}")]), ("b", [(SHARED, f"{user}-{OTHER}")])]

    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == f"{user}-{OTHER}"))
        await s.commit()
    with pytest.raises(run_prepare.PickedAccountGone) as e:
        await graph_dispatch.unit_exec_auths(
            db_module.SessionLocal, ctxs, picked=picked)
    assert set(e.value.slots) == {OTHER}, e.value.slots
    # 取用结果为空(清单里没有要装载的)= 空清单,不开会话
    assert await graph_dispatch.unit_exec_auths(
        db_module.SessionLocal, ctxs, picked={}) == [[], []]


async def _two_unit_graph(client, tag: str) -> tuple[int, dict]:
    """两个单元(a / b)的布景(同标签、映射到不同条目),返回 (用户 id,
    图请求)—— 直接在服务层核对时用。"""
    user, sid_a, sid_b = f"pe_pin_{tag}", *_sids(tag)
    _h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    return uid, {"mode": "aggregate",
                 "units": [{"ref": "a", "scenarioId": sid_a},
                           {"ref": "b", "scenarioId": sid_b}]}


async def _drift_of(uid: int, graph_req: dict, pin) -> tuple:
    """布景不动:重新算一份钉,并与给的那份比。返回 (现在的钉, 结论)。"""
    async with db_module.SessionLocal() as s:
        resolved = await graph_dispatch.resolve_graph_units(
            s, graph_req["units"], uid)
        ctxs = await graph_dispatch.resolve_unit_contexts(
            s, graph_req, resolved, uid)
        now, _picked = await graph_dispatch.resolve_context_now(
            s, resolved, ctxs, uid)
        return now, graph_dispatch.pin_drift(pin, now)


@pytest.mark.parametrize("field, value, text, units", [
    ("execConfigId", 999, "生效的执行配置换了(#999 → #{cfg})", "b"),
    # 两个单元同用一行默认配置:行内容变了两个单元都受影响
    ("execConfig", ["t24-only"], "执行配置 #{cfg} 的内容变了", "ab"),
    ("aliases", ["other-label"], "注入清单变了", "b"),
    ("slotMap", {SHARED: BOUND}, f"身份映射变了({SHARED} {BOUND} → {OTHER})", "b"),
    ("accounts", {SHARED: 424242}, "取用的账户变了", "b"),
    ("env", 424242, "执行标签变了", "b"),
])
async def test_each_pinned_field_is_compared_on_its_own(
        client, plate_mock: PlateMock, field, value, text, units,  # noqa: F811
):
    """逐字段各自核对(布景不动,只改钉住的那一份里的单元 b):生效配置行
    换了 / 配置行内容变了 / 注入清单 / 换算表 / 落到的账户 / 执行标签,
    各报各的并定位到单元;原样、空钉、没有钉 → None。"""
    uid, graph_req = await _two_unit_graph(client, "fields")
    pin, same = await _drift_of(uid, graph_req, None)   # 先拿一份真实的钉
    assert same is None                                 # 没有钉 = 不核对
    assert (await _drift_of(uid, graph_req, pin))[1] is None
    assert (await _drift_of(uid, graph_req, {}))[1] is None
    assert pin["units"]["b"]["env"] is not None         # 布景里单元有执行标签
    cfg = pin["units"]["b"]["execConfigId"]
    tampered = copy.deepcopy(pin)
    if field == "execConfig":
        tampered["configs"][str(cfg)]["systems"][0]["aliases"] = value
    else:
        tampered["units"]["b"][field] = value
    err = (await _drift_of(uid, graph_req, tampered))[1]
    assert err is not None and err.code == "execution_context_changed", err
    assert err.unit == units[0], err
    assert text.format(cfg=cfg) in str(err), str(err)
    assert sorted({c["unit"] for c in err.extra["changes"]}) == list(units), (
        err.extra)
    assert {c["field"] for c in err.extra["changes"]} == {field}, err.extra


async def test_drift_text_names_at_most_three_units(
        client, plate_mock: PlateMock,  # noqa: F811
):
    """变化的单元多于 3 个:文案只点名前 3 个、以「等 n 个单元」收尾
    (dispatcherError 截断到 512 字,不能让后面的单元把处置指引挤掉);
    完整明细在 extra["changes"]。"""
    uid, graph_req = await _two_unit_graph(client, "cap")
    pin, _same = await _drift_of(uid, graph_req, None)
    tampered = copy.deepcopy(pin)
    for ref in ("a", "b"):
        tampered["units"][ref]["env"] = 424242
    for phantom in ("c", "d"):          # 钉里有、图里没有的单元
        tampered["units"][phantom] = copy.deepcopy(pin["units"]["b"])
    err = (await _drift_of(uid, graph_req, tampered))[1]
    text = str(err)
    assert err.unit == "a", err
    assert text.endswith("等 4 个单元"), text
    assert "单元 c:" in text and "单元 d:" not in text, text
    assert sorted({c["unit"] for c in err.extra["changes"]}) == [
        "a", "b", "c", "d"], err.extra


@pytest.mark.parametrize("failure, row_status, head, needle", [
    (GraphDispatchError("单元 a 的身份落在不同标签", code="env_mixed", unit="a"),
     "plate_rejected", "env_mixed: ", "单元 a"),
    (RuntimeError("boom"), "dispatcher_error", "dispatcher_error: ", "boom"),
])
async def test_undispatched_failure_ends_failed_with_the_reason(
        client, plate_mock: PlateMock, monkeypatch, failure, row_status, head, needle,  # noqa: F811
):
    """Worker 物化阶段失败(派发到执行之间配置变成了混拼 / 任务体异常):
    没有任何单元交给执行器 —— 执行 failed、dispatcherError 带领域码与
    「请重新发起」、未跑的单元计入失败。此前收成 done(0 通过 / 0 失败 /
    全部跳过)、原因只在图行与日志里,列表上像一次成功的执行。"""
    user, sid_a, sid_b = "pe_pin_fail", *_sids("fail")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)

    async def _boom(*a, **kw):
        raise failure

    monkeypatch.setattr(graph_dispatch, "materialize_graph", _boom)
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await _assert_undispatched_failure(
        ex_id, head=head, needle=needle, row_status=row_status)


async def test_worker_crash_after_handoff_ends_failed_too(
        client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """对照「未下发」:已经交给执行器、任务体才异常 —— 单元可能已经在跑,
    行按已到的事件记(没出结果的仍记 blocked),没出结果的计入失败;执行
    failed,原因写明「异常终止」而不是「未下发」。"""
    user, sid_a, sid_b = "pe_pin_crash", *_sids("crash")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)

    async def _boom(*a, **kw):
        raise RuntimeError("after hand-off")

    monkeypatch.setattr(graph_dispatch, "execute_graph", _boom)
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    ex = await _wait_final(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    reason = ex.config_json["dispatcherError"]
    assert reason.startswith(
        "执行异常终止,请查看日志后重新发起:dispatcher_error: "), reason
    assert "after hand-off" in reason, reason
    rows = await _rows(ex_id)
    assert [(r.unit_id, r.status) for r in rows] == [
        ("graph", "dispatcher_error"), ("a", "blocked"), ("b", "blocked")], rows
    assert rows[0].run_error == reason, rows[0].run_error
    assert (ex.passed, ex.failed, ex.skipped) == (0, 2, 0), (
        ex.passed, ex.failed, ex.skipped)


@pytest.mark.parametrize("launch_status, row_status", [
    ("error", "launch_error"), ("timeout", "launch_timeout")])
async def test_executor_never_started_ends_failed(
        client, plate_mock: PlateMock, monkeypatch, launch_status, row_status,  # noqa: F811
):
    """已交给执行器、执行器没起来(启动失败 / 等待启动超时),没有任何单元
    出结果 —— 同属没跑成:执行 failed、原因写明「执行没有启动」,没出结果的
    单元计入失败。此前收成 done,只有图行记着 launch_error /
    launch_timeout。"""
    from app.services.gimbal_launcher import LaunchResult

    async def _never_started(*a, **kw):
        return LaunchResult(launch_status=launch_status, exit_code=1,
                            total=0, passed=0)

    monkeypatch.setattr(graph_dispatch, "execute_graph", _never_started)
    user, sid_a, sid_b = f"pe_pin_launch_{launch_status}", *_sids(f"launch-{launch_status}")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    ex = await _wait_final(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    reason = ex.config_json["dispatcherError"]
    assert reason.startswith("执行没有启动(") and reason.endswith(f":{row_status}"), reason
    rows = await _rows(ex_id)
    assert [(r.unit_id, r.status) for r in rows] == [
        ("graph", row_status), ("a", "blocked"), ("b", "blocked")], rows
    assert rows[0].run_error == reason, rows[0].run_error
    assert (ex.passed, ex.failed, ex.skipped) == (0, 2, 0), (
        ex.passed, ex.failed, ex.skipped)


async def test_executor_timeout_with_unit_results_keeps_their_verdict(
        client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """对照:等待启动超时,但单元已经出了结果(执行器其实在跑)—— 不按
    「没跑成」判,行与终态照旧按事件收口。"""
    from app.services.gimbal_launcher import LaunchResult

    events = _events(("a", "passed"), ("b", "failed"))

    async def _late(*a, on_event=None, **kw):
        for ev in events:
            on_event(dict(ev))
        return LaunchResult(launch_status="timeout", exit_code=1, total=0, passed=0)

    monkeypatch.setattr(graph_dispatch, "execute_graph", _late)
    user, sid_a, sid_b = "pe_pin_late", *_sids("late")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    ex = await _wait_final(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)       # 单元 b 失败
    assert not (ex.config_json or {}).get("dispatcherError"), ex.config_json
    rows = await _rows(ex_id)
    assert [(r.unit_id, r.status) for r in rows] == [
        ("graph", "launch_timeout"), ("a", "passed"), ("b", "failed")], rows
    assert (ex.passed, ex.failed, ex.skipped) == (1, 1, 0), (
        ex.passed, ex.failed, ex.skipped)
