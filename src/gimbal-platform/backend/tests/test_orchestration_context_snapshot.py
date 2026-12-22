"""编排入队之后执行上下文的一致性(执行上下文快照专项片 B,2026-12-22;
台账 §3.146;此前的两轮整改见 §3.140 / §3.143)。

场景集编排发起与编排图入口在派发那一刻把逐单元的执行上下文冻结进任务
(``context``:派发时 compose 好的单元场景定义、生效配置、映射、每个声明名
落到哪个账户、地址、carry),Worker 只消费 —— 入队之后改了映射、条目改指了
账户、配置内容变了、场景改了、部署地址挪了,在途的执行用的仍是派发时那
一份。

这里钉:

* **按冻结的跑**:上面五种改动都不影响在途的执行(此前是「入队后上下文
  变了就终止」—— 终止是没有快照时的补丁,§3.140;再之前 Worker 重新解析,
  同一次执行静默换成另一套账户下发);
* **引用的账户行已经不在了**:不下发,执行 failed、原因点名单元与账户;
* 快照两处同一份(任务配方与快照行)、没有明文;生效的是哪一行配置就记哪
  一行(项目默认行也记);
* Worker 不重读场景、不解析上下文、不查地址、不建 carry(次数基线);plate
  版本线相关的 convert 仍在 Worker;
* 升级前入队的存量任务(带 ``context_pin``、没有快照):仍按钉子核对、变了就
  终止;没有钉的照旧物化 —— 这一段随后片随回落分支一起删;
* 没跑成的执行不收 done —— 没下发就失败(物化阶段的领域拒绝 / 任务体异常)、
  执行器没起来。
"""
from __future__ import annotations

import asyncio
import copy
import json

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Deployment, Environment, ExecConfig, ServiceIdentity
from app.models.auth_account import AuthAccount
from app.models.composer_scenario import ComposerScenario
from app.models.execution import (
    Execution,
    ExecutionJob,
    ExecutionRow,
    ExecutionSnapshot,
)
from app.services import (
    carry_injection,
    execution_snapshot,
    graph_dispatch,
    plate_client,
    run_dispatcher,
    run_prepare,
    service_aliases,
)
from app.services.graph_dispatch import GraphDispatchError

from tests.test_participant_entries import (
    SHARED,
    _mk_orch_suite_of,
    _same_label_two_units,
)
from tests.test_participant_resolution import BOUND, OTHER, _set_project_default_mapping
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _scenario_project_id,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from tests.test_suites_orch_run import _events, _patch_pipeline, _wait_final

ENTRIES = ("suite", "graph")     # 场景集编排发起 / 编排图入口(POST /api/runs)
OLD_DEP = "http://b0-deploy"
NEW_DEP = "http://b0-moved"


class _Gate:
    """把 Worker 挡在物化之前:入队之后、装载之前改布景。"""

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
        """等 Worker 走到物化之前(任务已入队、还没装载)。"""
        await asyncio.wait_for(self.entered.wait(), 10)

    def open(self) -> None:
        """放行:Worker 用派发时冻结的那一份物化。"""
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
    return f"sc-pe-frozen-{tag}-a", f"sc-pe-frozen-{tag}-b"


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
    """没下发执行器(launched 为空),其余同未下发的失败,领域码是
    ``execution_context_changed``。"""
    reason = await _assert_undispatched_failure(
        execution_id, head="execution_context_changed",
        needle=needles[0], row_status="dispatcher_error")
    for needle in needles[1:]:
        assert needle in reason, reason
    assert launched == [], f"不得下发执行器(实际下发:{_dispatched(launched)})"
    return reason


async def _assert_ran_frozen(execution_id: int, launched: list[dict],
                             user: str) -> dict:
    """按冻结的跑完:执行 done、没有失败原因、下发了一次、两个单元用的仍是
    派发时落到的账户。返回下发的 SuiteGraph。"""
    ex = await _wait_final(execution_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert not (ex.config_json or {}).get("dispatcherError"), ex.config_json
    assert len(launched) == 1, launched
    assert _dispatched(launched) == {"a": f"{user}-{BOUND}",
                                     "b": f"{user}-{OTHER}"}, launched
    return launched[0]


async def _frozen(execution_id: int) -> tuple[dict, dict]:
    """(任务配方, 快照行里的执行上下文)。"""
    async with db_module.SessionLocal() as s:
        job = (await s.execute(sa.select(ExecutionJob).where(
            ExecutionJob.execution_id == execution_id))).scalar_one()
        row = (await s.execute(sa.select(
            ExecutionSnapshot.execution_context_snapshot).where(
            ExecutionSnapshot.execution_id == execution_id))).scalar_one()
    return job.payload, row


def _units(ctx: dict) -> dict[str, dict]:
    return {u["ref"]: u for u in ctx["units"]}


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


async def _edit_scenario(sid: str, path: str) -> None:
    """入队之后改单元场景:第一步的调用路径。"""
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        payload = json.loads(json.dumps(row.payload))
        payload["definition"]["steps"][0]["call"]["path"] = path
        row.payload = payload
        await s.commit()


async def _move_deployment() -> None:
    """入队之后部署地址挪走(本用例的环境)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(Deployment).where(
            Deployment.base_url == OLD_DEP).values(base_url=NEW_DEP))
        await s.commit()


def _pin_of(ctx: dict) -> dict:
    """把逐单元快照折成升级前的上下文钉(``context_pin`` 的形状)—— 用来
    模拟升级前入队的存量任务。"""
    units = {u["ref"]: {"execConfigId": u["execConfig"]["id"],
                        "aliases": list(u["aliases"]),
                        "slotMap": dict(u["slotMap"]),
                        "accounts": {a: u["accounts"][u["slotMap"].get(a, a)]
                                     ["account_id"] for a in u["aliases"]},
                        "env": (u.get("env") or {}).get("environmentId")}
            for u in ctx["units"]}
    configs = {str(u["execConfig"]["id"]): u["execConfig"]["projection"]
               for u in ctx["units"] if u["execConfig"]["id"] is not None}
    return {"configs": configs, "units": units}


# ── 按冻结的跑 ─────────────────────────────────────────────────────


@pytest.mark.parametrize("entry", ENTRIES)
async def test_mapping_changed_after_enqueue_runs_the_frozen_one(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """两个单元的映射在入队之后对调(管理员改了项目默认行)。钉子时期:Worker
    重新解析、对不上就终止。现在任务里带着派发时冻结的那一份,两个单元照常
    跑完,用的仍是派发时落到的账户;快照两处同一份,配方里不再有 context_pin。"""
    user, sid_a, sid_b = f"pe_frozen_swap_{entry}", *_sids(f"swap-{entry}")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    pid = await _scenario_project_id(sid_a)
    await _set_project_default_mapping(pid, {"maker": OTHER, "checker": BOUND})
    worker_gate.open()
    await _assert_ran_frozen(ex_id, launched, user)

    payload, row = await _frozen(ex_id)
    ctx = payload["args"]["context"]
    assert ctx == row, "任务配方与快照行必须是同一份"
    assert "context_pin" not in payload["args"]
    assert (ctx["v"], ctx["kind"]) == (1, "graph")
    units = _units(ctx)
    assert list(units) == ["a", "b"]
    assert units["a"]["slotMap"] == {SHARED: BOUND}, units["a"]
    assert units["b"]["slotMap"] == {SHARED: OTHER}, units["b"]
    assert units["a"]["accounts"] != units["b"]["accounts"]
    # 参与者映射:被步骤引用的声明标签 → 映射到的条目(键不同、落到的条目不同)
    assert units["a"]["participantMap"] == {SHARED: BOUND}
    assert units["b"]["participantMap"] == {SHARED: OTHER}


@pytest.mark.parametrize("entry", ENTRIES)
async def test_account_repointed_after_enqueue_runs_the_frozen_account(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """执行配置行没动,条目 t24-b 改指了另一个账户:换算表不变、落到的账户
    变了 —— 在途的执行用的仍是派发时落到的那个账户(钉子时期同样终止;
    再之前 Worker 重新取用,下发的就是新账户)。"""
    user, sid_a, sid_b = f"pe_frozen_acct_{entry}", *_sids(f"acct-{entry}")
    h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    _, frozen = await _frozen(ex_id)
    await _repoint_other(user, uid)
    worker_gate.open()
    await _assert_ran_frozen(ex_id, launched, user)
    # 快照里的账户引用不随之后的修改变
    _, ctx = await _frozen(ex_id)
    assert ctx == frozen


async def test_config_content_changed_after_enqueue_runs_the_frozen_one(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """配置行的执行内容变了、账户没变(圈定多圈了一个条目):执行消费的仍是
    派发时那一行(钉子时期:不猜这次改动影不影响身份,同样终止)。生效的是
    项目默认行,快照里记的就是这一行(带执行投影与修订号)。"""
    user, sid_a, sid_b = "pe_frozen_cfg", *_sids("cfg")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "graph", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    pid = await _scenario_project_id(sid_a)
    async with db_module.SessionLocal() as s:
        cfg = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.project_id == pid,
            ExecConfig.is_default.is_(True)))).scalar_one()
        cfg_id = cfg.id
        systems = [dict(x) for x in (cfg.payload or {}).get("systems") or []]
        systems[0]["aliases"] = [*systems[0]["aliases"], "t24-spare"]
        cfg.payload = {"systems": systems}
        await s.commit()
    worker_gate.open()
    await _assert_ran_frozen(ex_id, launched, user)

    _, ctx = await _frozen(ex_id)
    for ref in ("a", "b"):
        unit = _units(ctx)[ref]
        assert unit["execConfig"]["id"] == cfg_id, unit["execConfig"]
        assert unit["execConfig"]["source"] == "project_default"
        assert isinstance(unit["execConfig"]["revision"], int)
        assert unit["execConfig"]["projection"], unit["execConfig"]
        assert "t24-spare" not in json.dumps(unit["execConfig"]["projection"])


async def test_rename_only_after_enqueue_still_runs(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """对照:入队之后只改了配置行的名字 —— 照常执行,下发的仍是派发时那两个
    账户。"""
    user, sid_a, sid_b = "pe_frozen_rename", *_sids("rename")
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
    await _assert_ran_frozen(ex_id, launched, user)


@pytest.mark.parametrize("entry", ENTRIES)
async def test_unit_scenario_edited_after_enqueue_runs_the_frozen_definition(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """入队之后改了单元场景(第一步的调用路径):在途的编排用的仍是派发时
    compose 好的那一份定义(用户 2026-12-22 定:编排单元的场景定义也冻结;
    此前 Worker 重读场景,改过的会漏进在途的编排)。"""
    user, sid_a, sid_b = f"pe_frozen_def_{entry}", *_sids(f"def-{entry}")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    await _edit_scenario(sid_b, "/edited-after-enqueue")
    worker_gate.open()
    graph = await _assert_ran_frozen(ex_id, launched, user)
    paths = {u["ref"]: u["scenario"]["steps"][0]["call"]["path"]
             for u in graph["units"]}
    assert paths == {"a": "/x", "b": "/x"}, paths
    _, ctx = await _frozen(ex_id)
    assert _units(ctx)["b"]["definition"]["steps"][0]["call"]["path"] == "/x"
    assert _units(ctx)["b"]["projectId"] == await _scenario_project_id(sid_b)


async def test_deployment_moved_after_enqueue_runs_the_frozen_address(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """入队之后部署地址挪了:下发的两个单元用的仍是派发时那一个(此前 Worker
    物化时才查表,用的是挪之后的)。"""
    user, sid_a, sid_b = "pe_frozen_addr", *_sids("addr")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    await _move_deployment()
    worker_gate.open()
    graph = await _assert_ran_frozen(ex_id, launched, user)
    for u in graph["units"]:
        assert u["scenario"]["config"]["services"][SVC] == OLD_DEP, u["ref"]
    _, ctx = await _frozen(ex_id)
    for ref in ("a", "b"):
        assert _units(ctx)[ref]["addresses"] == {
            SVC: {"url": OLD_DEP, "source": "alias", "alias": SVC}}, ref


async def test_carry_changed_after_enqueue_runs_the_frozen_carry(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """入队之后改了 carry 库(服务绑定值换了):在途的执行注入的仍是派发时
    那一份(此前 Worker 物化时才建 carry 上下文,用的是改后的)。两个单元的
    步骤都没有锚点 —— 降级门控按原值透传,看得见注入了什么。"""
    from app.services import carry_store

    user, sid_a, sid_b = "pe_frozen_carry", *_sids("carry")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)

    async def _put(value: str) -> None:
        async with db_module.SessionLocal() as s:
            pub = await carry_store.public_scope(s)
            await carry_store.put_bindings(
                s, SVC, {"$.trace": value}, updated_by_id=None,
                updated_by_name="t", scope=pub)
            await s.commit()

    await _put("at-dispatch")
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()

    await _put("after-enqueue")
    worker_gate.open()
    graph = await _assert_ran_frozen(ex_id, launched, user)
    for u in graph["units"]:
        assert u["scenario"]["steps"][0]["request"]["body"]["trace"] == "at-dispatch", (
            u["ref"], u["scenario"]["steps"][0]["request"]["body"])
    _, ctx = await _frozen(ex_id)
    carried = json.dumps([u["carry"] for u in ctx["units"]], ensure_ascii=False)
    assert "at-dispatch" in carried and "after-enqueue" not in carried, carried


async def test_snapshot_stored_twice_without_secrets(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """快照在任务配方与快照行里是同一份;逐单元带定义、方案、配置、映射、
    环境、账户引用、地址、carry;账户只有引用 —— 口令与用户名都不在里面。"""
    user, sid_a, sid_b = "pe_frozen_shape", *_sids("shape")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    payload, row = await _frozen(ex_id)
    ctx = payload["args"]["context"]
    assert ctx == row, "任务配方与快照行必须是同一份"
    assert payload["kind"] == "graph" and "context_pin" not in payload["args"]
    unit = _units(ctx)["a"]
    assert set(unit) == {
        "v", "kind", "ref", "definition", "projectId", "scheme", "execConfig",
        "env", "bindings", "slotMap", "circled", "aliases", "participantMap",
        "accounts", "rowBindings", "addresses", "carry", "carryRules",
        "credProjectId"}
    assert (unit["v"], unit["kind"]) == (1, "unit")
    assert unit["definition"]["steps"][0]["call"]["service"] == SVC
    assert unit["scheme"] is None                       # 裸基线(单元没选方案)
    assert unit["env"].get("environmentId") is not None
    assert unit["addresses"][SVC]["url"] == OLD_DEP
    assert unit["carryRules"]["overrides"] == {} and not unit["carryRules"]["removals"]
    assert unit["credProjectId"] is None
    for u in ctx["units"]:
        execution_snapshot.assert_no_secrets(u)
        ref = u["accounts"][u["slotMap"].get(SHARED, SHARED)]
        assert ref["entry"] in (BOUND, OTHER) and ref["login_url"]
        assert set(ref) == {"account_id", "credential_version", "entry", "env_id",
                            "system", "base_service", "identity_env_id",
                            "is_default", "login_url"}
    for where, blob in (("配方", payload), ("快照行", row)):
        text = json.dumps(blob, ensure_ascii=False)
        assert f"{user}-{BOUND}" not in text and f"{user}-{OTHER}" not in text, where
    text = json.dumps(ctx, ensure_ascii=False)
    for key in execution_snapshot.FORBIDDEN_REF_KEYS:
        assert f'"{key}"' not in text, key

    worker_gate.open()
    await _assert_ran_frozen(ex_id, launched, user)


@pytest.mark.parametrize("entry", ENTRIES)
async def test_worker_only_consumes_the_snapshot(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """快照在场:Worker 不重读单元场景、不解析上下文、不取用、不查地址、不建
    carry;plate 版本线相关的 convert 照做。计数器在 Worker 被挡住之后才装
    上 —— 派发段自己那几次不算。"""
    user, sid_a, sid_b = f"pe_frozen_only_{entry}", *_sids(f"only-{entry}")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    hits: dict[str, int] = {}

    def _count(mod, name):
        orig = getattr(mod, name)

        async def _wrapped(*a, **kw):
            hits[name] = hits.get(name, 0) + 1
            return await orig(*a, **kw)

        monkeypatch.setattr(mod, name, _wrapped)

    for mod, name in ((graph_dispatch, "resolve_graph_units"),
                      (graph_dispatch, "resolve_unit_contexts"),
                      (run_prepare, "pick_bindings_full"),
                      (run_prepare, "resolve_exec_auths"),
                      (run_prepare, "unit_carry_contexts"),
                      (service_aliases, "base_urls_for"),
                      (carry_injection, "build_carry_context"),
                      (plate_client, "convert")):
        _count(mod, name)
    worker_gate.open()
    await _assert_ran_frozen(ex_id, launched, user)
    assert hits == {"convert": 2}, hits


@pytest.mark.parametrize("entry", ENTRIES)
async def test_account_deleted_after_enqueue_stops_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, entry,  # noqa: F811
):
    """派发时取用的账户在入队之后被删了:不带着少了一份凭证的清单下发 ——
    执行 failed、原因点名单元与账户,同 ``execution_context_changed``。"""
    user, sid_a, sid_b = f"pe_frozen_gone_{entry}", *_sids(f"gone-{entry}")
    h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    ex_id = await _launch(client, h, entry, {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == f"{user}-{OTHER}"))
        await s.commit()
    worker_gate.open()
    reason = await _assert_terminated(ex_id, launched, "单元 b", "已不存在")
    assert "取用的账户 #" in reason, reason
    assert "入队之后执行上下文发生了变化" not in reason, reason


# ── 服务层:先冻结、后消费 ──────────────────────────────────────────


async def _two_unit_graph(client, tag: str) -> tuple[str, int, dict]:
    """两个单元(a / b)的布景(同标签、映射到不同条目),返回 (用户名, 用户
    id, 图请求)—— 直接在服务层用。"""
    user, sid_a, sid_b = f"pe_frozen_{tag}", *_sids(tag)
    _h, uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    return user, uid, {"mode": "aggregate",
                       "units": [{"ref": "a", "scenarioId": sid_a},
                                 {"ref": "b", "scenarioId": sid_b}]}


async def test_service_level_freeze_then_consume(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """服务层同一结论:派发前判定产出快照;之后条目改指、场景改了、地址挪了,
    按快照装载的仍是派发时落到的账户(注入标签是声明名),物化用的是派发时
    的定义与地址;取用到的账户被删,装载直接抛错(不静默少一份),物化转成
    ``execution_context_changed``;快照与图的单元对不上,明确失败。"""
    user, uid, graph_req = await _two_unit_graph(client, "svc")
    _patch_pipeline(monkeypatch, [])
    async with db_module.SessionLocal() as s:
        missing, ambiguous, snapshot = await graph_dispatch.pre_dispatch_check(
            s, graph_req, uid)
    assert (missing, ambiguous) == ([], [])
    frozen = execution_snapshot.FrozenGraph(snapshot)
    assert frozen.refs() == ["a", "b"]

    sid_b = graph_req["units"][1]["scenarioId"]
    await _repoint_other(user, uid)
    await _edit_scenario(sid_b, "/edited")
    await _move_deployment()
    own = await frozen.load_unit_auths(db_module.SessionLocal)
    assert [(ref, [(a.alias, a.username) for a in auths])
            for ref, auths in zip(frozen.refs(), own)] == [
        ("a", [(SHARED, f"{user}-{BOUND}")]),
        ("b", [(SHARED, f"{user}-{OTHER}")])]
    async with db_module.SessionLocal() as s:
        graph = await graph_dispatch.materialize_graph(
            s, uid, graph_req, context=snapshot)
    by_ref = {u["ref"]: u["scenario"] for u in graph["units"]}
    assert by_ref["b"]["config"]["users"][SHARED]["username"] == f"{user}-{OTHER}"
    assert by_ref["b"]["steps"][0]["call"]["path"] == "/x"
    assert by_ref["a"]["config"]["services"][SVC] == OLD_DEP
    # 快照与图的单元对不上(图里少一个单元 / 多一个快照里没有的单元):不猜,
    # 明确失败 —— 少一个不会悄悄只物化前面的,多一个不会悄悄丢掉。在账户还
    # 都在的时候判,错误只能来自这一道核对本身。
    async with db_module.SessionLocal() as s:
        for broken in ({"mode": "aggregate", "units": graph_req["units"][:1]},
                       {"mode": "aggregate",
                        "units": [*graph_req["units"],
                                  {"ref": "c", "scenarioId": sid_b}]}):
            with pytest.raises(GraphDispatchError) as m:
                await graph_dispatch.materialize_graph(
                    s, uid, broken, context=snapshot)
            assert m.value.code == "execution_context_changed", m.value
            assert m.value.unit is None and "对不上" in str(m.value), m.value

    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == f"{user}-{OTHER}"))
        await s.commit()
    with pytest.raises(run_prepare.PickedAccountGone) as e:
        await frozen.load_unit_auths(db_module.SessionLocal)
    assert set(e.value.slots) == {OTHER}, e.value.slots
    async with db_module.SessionLocal() as s:
        with pytest.raises(GraphDispatchError) as g:
            await graph_dispatch.materialize_graph(s, uid, graph_req, context=snapshot)
        assert g.value.code == "execution_context_changed" and g.value.unit == "b"
        assert "取用的账户 #" in str(g.value) and "已不存在" in str(g.value), g.value
    # 没有账户要装载(清单里没有引用)= 空清单,逐单元照常
    assert await execution_snapshot.FrozenGraph(
        {"v": 1, "kind": "graph", "units": []}).load_unit_auths(
            db_module.SessionLocal) == []
    # 读取面只认编排链的形状与版本
    for bad in ({"v": 99, "kind": "graph", "units": []},
                {"v": 1, "kind": "cases", "accounts": {}},
                {"v": 1, "kind": "graph", "units": {}}):
        with pytest.raises(ValueError):
            execution_snapshot.FrozenGraph(bad)


async def test_incomplete_picks_never_leave_dispatch(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """完整性守卫(编排链):取用结果缺了某个单元引用的条目(缺槽 / 歧义在
    派发前判定已经拦了 —— 这里把补读账户引用那一步换掉来模拟),冻结当场
    抛,执行行与任务都不落。"""
    user, sid_a, sid_b = "pe_frozen_incomplete", *_sids("incomplete")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)

    async def _no_refs(*a, **kw):
        return {}

    monkeypatch.setattr(execution_snapshot, "annotate_picked", _no_refs)
    with pytest.raises(RuntimeError, match="执行上下文冻结不完整:单元 a"):
        await _launch(client, h, "graph", {sid_a: "a", sid_b: "b"}, user)
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(sa.func.count()).select_from(
            ExecutionJob).join(
            Execution, Execution.id == ExecutionJob.execution_id).where(
            Execution.scenario_id.in_([sid_a, sid_b])))).scalar_one() == 0


# ── 升级前入队的存量任务(随后片随回落分支一起删)──────────────────


async def test_job_with_only_a_pin_is_still_checked(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """升级前入队的任务带 context_pin、没有快照:仍按钉子核对,入队之后映射
    变了就终止、不下发(配方形状由快照折出来模拟)。"""
    user, sid_a, sid_b = "pe_frozen_legacy", *_sids("legacy")
    h, _uid, sid_a, sid_b = await _same_label_two_units(client, user, sid_a, sid_b)
    launched = _patch_pipeline(monkeypatch, _events(("a", "passed"), ("b", "passed")))
    orig = run_dispatcher._fanout_graph

    async def _as_legacy_job(**kw):
        kw["context_pin"] = _pin_of(kw.pop("context"))
        return await orig(**kw)

    monkeypatch.setattr(run_dispatcher, "_fanout_graph", _as_legacy_job)
    ex_id = await _launch(client, h, "suite", {sid_a: "a", sid_b: "b"}, user)
    await worker_gate.hold()
    pid = await _scenario_project_id(sid_a)
    await _set_project_default_mapping(pid, {"maker": OTHER, "checker": BOUND})
    worker_gate.open()
    await _assert_terminated(ex_id, launched, "单元 a", "单元 b", SHARED)


async def test_job_without_a_pin_is_not_checked(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """既没有快照、也没有钉(校验 / 预览面):不核对、按请求物化(缺键不是
    「上下文变了」)。"""
    user, sid_a, sid_b = "pe_frozen_nopin", *_sids("nopin")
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


async def test_loading_consumes_the_checked_pick_at_service_level(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """存量路径的服务层结论:取用结果定了之后条目改指,装载仍是取用结果里的
    账户,注入标签是声明名;取用到的账户被删,装载直接抛错(不静默少一份)。"""
    user, uid, graph_req = await _two_unit_graph(client, "consume")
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
    """存量路径:逐字段各自核对(布景不动,只改钉住的那一份里的单元 b):生效
    配置行换了 / 配置行内容变了 / 注入清单 / 换算表 / 落到的账户 / 执行标签,
    各报各的并定位到单元;原样、空钉、没有钉 → None。"""
    _user, uid, graph_req = await _two_unit_graph(client, "fields")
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
    """存量路径:变化的单元多于 3 个,文案只点名前 3 个、以「等 n 个单元」收尾
    (dispatcherError 截断到 512 字,不能把后面的单元把处置指引挤掉);
    完整明细在 extra["changes"]。"""
    _user, uid, graph_req = await _two_unit_graph(client, "cap")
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


# ── 没跑成的执行不收 done ──────────────────────────────────────────


@pytest.mark.parametrize("failure, row_status, head, needle", [
    (GraphDispatchError("单元 a 的身份落在不同标签", code="env_mixed", unit="a"),
     "plate_rejected", "env_mixed: ", "单元 a"),
    (RuntimeError("boom"), "dispatcher_error", "dispatcher_error: ", "boom"),
])
async def test_undispatched_failure_ends_failed_with_the_reason(
    client, plate_mock: PlateMock, monkeypatch, failure, row_status, head, needle,  # noqa: F811
):
    """Worker 物化阶段失败(领域拒绝 / 任务体异常):没有任何单元交给执行器
    —— 执行 failed、dispatcherError 带领域码与「请重新发起」、未跑的单元计入
    失败。此前收成 done(0 通过 / 0 失败 / 全部跳过)、原因只在图行与日志里,
    列表上像一次成功的执行。"""
    user, sid_a, sid_b = "pe_frozen_fail", *_sids("fail")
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
    user, sid_a, sid_b = "pe_frozen_crash", *_sids("crash")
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
    user, sid_a, sid_b = f"pe_frozen_launch_{launch_status}", *_sids(
        f"launch-{launch_status}")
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
    user, sid_a, sid_b = "pe_frozen_late", *_sids("late")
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
