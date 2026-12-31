"""C5(P3-05)graph 编排执行链测试。

覆盖:GraphSpec 校验、materialize_graph(场景解析/convert/物化/乘法与
横切面透传)、_fanout_graph 端到端(mock launch 流式事件 → 台账投影)。
"""
from __future__ import annotations
import pytest  # noqa: E402

import asyncio
import json

import sqlalchemy as sa
from httpx import AsyncClient

from app.core import db as db_module
from app.models.execution import Execution, ExecutionRow
from tests.helpers import make_draft, register_and_login
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock, plate_mock)

STEPS = [{
    "call": {"view_hints": {"endpoint_id": "fin.order.add"}},
    "request": {"body": {"customer_id": "${var.customer_id}"}},
}]


async def _mk_scenario(client, headers, sid="sc-g") -> None:
    draft = make_draft(sid, steps=STEPS)
    draft["definition"]["config"] = {
        "timePolicy": {"kind": "record"},
        "vars": {"customer_id": "261"},
    }
    r = await client.post("/api/scenarios", headers=headers, json=draft)
    assert r.status_code in (200, 201), r.text


class TestGraphSpecValidation:

    async def test_rejects_unknown_mode(self, client):
        headers = await register_and_login(client)
        r = await client.post("/api/runs", headers=headers, json={
            "scenarioId": "sc-x",
            "graph": {"mode": "bogus",
                      "units": [{"ref": "a", "scenarioId": "sc-x"}]},
        })
        assert r.status_code == 422

    async def test_rejects_string_service_bindings(self, client):
        """serviceBindings 值收紧为 ServiceBinding(评审 2026-11-01):
        此前 Any —— 字符串别名会被 exec_auth_aliases 的 isinstance(dict)
        分支静默跳过(凭证清单/注入双漏),入站 API 上线前在 wire 面
        422 拒掉,不留给运行时静默丢弃。graph 级与单元级同口径。"""
        headers = await register_and_login(client)
        for where in ("graph", "unit"):
            graph = {"mode": "aggregate",
                     "units": [{"ref": "a", "scenarioId": "sc-x"}]}
            if where == "graph":
                graph["serviceBindings"] = {"fin.order": "qa1"}
            else:
                graph["units"][0]["serviceBindings"] = {"fin.order": "qa1"}
            r = await client.post("/api/runs", headers=headers, json={
                "scenarioId": "sc-x", "graph": graph})
            assert r.status_code == 422, (where, r.text)


class TestGraphRunEndToEnd:

    async def test_graph_run_projects_units(self, client, monkeypatch):
        headers = await register_and_login(client)
        await _mk_scenario(client, headers, "sc-a")
        await _mk_scenario(client, headers, "sc-b")

        launched: list[dict] = []

        async def _launch(case_path, *, step_to=None, report_dir=None,
                          cwd=None, timeout=None, engine_log_path=None,
                          on_event=None, on_log=None, log_counters=None, n_runs=1,
                          retry=0, cancel_file=None):
            graph = json.loads(
                __import__("pathlib").Path(case_path).read_text(encoding="utf-8"))
            launched.append(graph)
            for ev in [
                {"event_type": "scenario.start", "seq": 2,
                 "scenario_id": "sc-a", "scenario_name": "a", "step_count": 1,
                 "unit": "a", "attempt": "1.1"},
                {"event_type": "scenario.end", "seq": 3,
                 "scenario_id": "sc-a", "status": "passed", "step_count": 1,
                 "unit": "a", "attempt": "1.1"},
                {"event_type": "run.finished", "seq": 4, "exit_code": 0,
                 "total": 2, "passed": 2, "failed": 0, "skipped": 0,
                 "attempts": 3, "unit": "a"},
            ]:
                if on_event is not None:
                    on_event(dict(ev))
                await asyncio.sleep(0)
            import dataclasses
            from tests.helpers import launch_ok
            return launch_ok()

        async def _fake_convert(scenario):
            return {"consumer": "platform", "converted": dict(scenario)}

        from app.services import plate_client as pc
        from tests import _fake_engine as fe
        monkeypatch.setattr(fe, "launch", _launch)   # B6③:假引擎缝
        monkeypatch.setattr(pc, "convert", _fake_convert)

        r = await client.post("/api/runs", headers=headers, json={
            "scenarioId": "sc-a",
            "graph": {
                "mode": "aggregate",
                "units": [
                    {"ref": "a", "scenarioId": "sc-a", "nRuns": 3},
                    {"ref": "b", "scenarioId": "sc-b"},
                ],
                "gates": [{"metric": "pass_rate", "op": "gte", "value": 1.0}],
            },
        })
        assert r.status_code == 201, r.text
        exec_id = r.json()["executionId"]

        ex = None
        for _ in range(400):
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, exec_id)
            if ex and ex.status in ("done", "failed"):
                break
            await asyncio.sleep(0.05)
        assert ex is not None and ex.status in ("done", "failed"), ex and ex.status

        # 下发的 SuiteGraph:单元 ref/乘法/gates 透传
        assert len(launched) == 1
        graph = launched[0]
        assert graph["kind"] == "graph" and graph["mode"] == "aggregate"
        by_ref = {u["ref"]: u for u in graph["units"]}
        assert by_ref["a"]["policy_kwargs"]["n_runs"] == 3
        assert graph["gates"] == [{"metric": "pass_rate", "op": "gte",
                                   "value": 1.0}]

        # 台账(重构方案第 3 处):seq=0 图行(总状态/attempts)+
        # seq=1.. 逐单元行(a 有事件 → passed;b 无事件 → blocked)
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(sa.select(ExecutionRow).where(
                ExecutionRow.execution_id == exec_id)
                .order_by(ExecutionRow.seq))).scalars().all()
        assert [(r.seq, r.unit_id, r.status) for r in rows] == [
            (0, "graph", "passed"), (1, "a", "passed"), (2, "b", "blocked")]
        assert rows[0].attempts == 3

    async def test_total_status_follows_exit_code(self, client, monkeypatch):
        """总状态取 run.finished 的 exit_code(第 3 处修正):主体失败、
        后置 teardown 通过时不得被「最后一个 scenario.end」覆盖成通过;
        计数按单元累累加。"""
        await register_and_login(client, "ts_boot", "ts_bootpass123")
        h = await register_and_login(client, "ts_owner", "ts_ownerpass123")
        await _mk_scenario(client, h, "sc-ts-a")
        await _mk_scenario(client, h, "sc-ts-b")

        async def _launch(case_path, *, on_event=None, **_kw):
            for ev in [
                {"event_type": "scenario.end", "seq": 2, "unit": "main",
                 "scenario_id": "sc-ts-a", "status": "failed",
                 "timestamp": "2026-10-09T07:00:00+00:00"},
                # 后置通过 —— 旧口径会把它当作总状态
                {"event_type": "scenario.end", "seq": 3, "unit": "teardown",
                 "scenario_id": "sc-ts-b", "status": "passed",
                 "timestamp": "2026-10-09T07:00:01+00:00"},
                {"event_type": "run.finished", "seq": 4, "exit_code": 1,
                 "attempts": 2},
            ]:
                if on_event is not None:
                    on_event(dict(ev))
                await asyncio.sleep(0)
            from app.services.gimbal_launcher import LaunchResult
            return LaunchResult(launch_status="ok", exit_code=1,
                                total=2, passed=1, failed=1)

        from tests import _fake_engine as fe  # B6③:假引擎缝(legacy 链退役)
        monkeypatch.setattr(fe, "launch", _launch)

        async def _fake_convert(scenario):
            return {"consumer": "platform", "converted": dict(scenario)}
        from app.services import plate_client as pc
        monkeypatch.setattr(pc, "convert", _fake_convert)

        r = await client.post("/api/runs", headers=h, json={
            "scenarioId": "sc-ts-a",
            "graph": {"mode": "compose",
                      "units": [{"ref": "main", "scenarioId": "sc-ts-a"}],
                      "after": [{"ref": "teardown", "scenarioId": "sc-ts-b"}]},
        })
        assert r.status_code == 201, r.text
        exec_id = r.json()["executionId"]
        ex = None
        for _ in range(400):
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, exec_id)
            if ex and ex.status in ("done", "failed"):
                break
            await asyncio.sleep(0.05)
        assert ex is not None and ex.status == "failed", ex and ex.status
        # 计数按单元累加:主体失败 1、后置通过 1(不再整图计 1/0)
        assert ex.failed == 1 and ex.passed == 1
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(sa.select(ExecutionRow).where(
                ExecutionRow.execution_id == exec_id)
                .order_by(ExecutionRow.seq))).scalars().all()
        assert [(r2.unit_id, r2.status) for r2 in rows] == [
            ("graph", "failed"), ("main", "failed"),
            ("teardown", "passed")]


class TestGraphUnitAuthz:
    """请求侧 unit 属主闸(《Suite成员层、引用分享与浏览镜头-设计方案》
    §8.2 必修缺口)。

    顶层场景闸此前已存在;units / before / after 括号场景此前只在
    worker 侧物化时查存在性、无归属检查——本组测试钉住「编排不能
    绕过属主闸」(P0 阶段 = 属主 ∨ admin,与顶层闸同款契约)。
    """

    async def test_non_owner_unit_rejected(self, client):
        await register_and_login(client, "gauth0", "gauth0pass123")  # bootstrap
        alice = await register_and_login(client, "gauth1", "gauth1pass123")
        bob = await register_and_login(client, "gauth2", "gauth2pass123")
        await _mk_scenario(client, alice, "sc-g-alice")
        await _mk_scenario(client, alice, "sc-g-alice2")
        await _mk_scenario(client, bob, "sc-g-bob")
        # 顶层是 bob 自己的(过顶层闸);unit 与 before 括号引 alice 的
        # 私有场景 → 403 not_owner(编排不再是绕过属主闸的通道)
        r = await client.post("/api/runs", headers=bob, json={
            "scenarioId": "sc-g-bob",
            "graph": {
                "mode": "aggregate",
                "units": [
                    {"ref": "mine", "scenarioId": "sc-g-bob"},
                    {"ref": "stolen", "scenarioId": "sc-g-alice"},
                ],
                "before": [{"ref": "pre", "scenarioId": "sc-g-alice2"}],
            },
        })
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "not_owner"

    async def test_nonexistent_unit_404(self, client):
        h = await register_and_login(client, "gauth3", "gauth3pass123")
        await _mk_scenario(client, h, "sc-g-own3")
        r = await client.post("/api/runs", headers=h, json={
            "scenarioId": "sc-g-own3",
            "graph": {"units": [{"ref": "a", "scenarioId": "sc-g-ghost"}]},
        })
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "scenario_not_found"

    async def test_admin_gate_open_for_units(self, client):
        """authz W3 翻转:admin 对他人 unit 场景不再有越属主授权
        (表 B scenario.run = owner ∨ ref);admin 自己的 unit 照常过闸。"""
        admin = await register_and_login(client, "gauth4", "gauth4pass123")
        member = await register_and_login(client, "gauth5", "gauth5pass123")
        await _mk_scenario(client, member, "sc-g-mem5")
        await _mk_scenario(client, admin, "sc-g-adm4")
        # 混入他人私有 unit → 403 not_owner
        r = await client.post("/api/runs", headers=admin, json={
            "scenarioId": "sc-g-adm4",
            "graph": {"units": [
                {"ref": "a", "scenarioId": "sc-g-adm4"},
                {"ref": "b", "scenarioId": "sc-g-mem5"},
            ]},
        })
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "not_owner"
        # 全自有的 unit → 过闸
        r2 = await client.post("/api/runs", headers=admin, json={
            "scenarioId": "sc-g-adm4",
            "graph": {"units": [
                {"ref": "a", "scenarioId": "sc-g-adm4"},
            ]},
        })
        assert r2.status_code == 201, r2.text


class TestGraphCompositionInline:
    """重构方案 B1:单行内联(schemeId/row)、map / control 透传。

    约束 5:编排单元只跑一行 —— schemeId(空=默认方案)+ row
    {datasetId, rowIndex} 选定;方案的服务绑定随行合入。
    第 6 处:map 改名透传到 UnitDecl.map;第 2 处:control 只落
    only / to_node(执行器 snake_case),fromNode 拼装侧拒绝。
    """

    STEPS_SVC = [{
        "kind": "step", "description": "下单",
        "call": {"service": "fin.order", "method": "POST", "path": "/x"},
        "request": {"kind": "request", "body": {"amount": 1}},
        "strategy": [],
    }]

    async def _mk_svc_scenario(self, client, h, sid) -> None:
        draft = make_draft(sid, steps=self.STEPS_SVC)
        draft["definition"]["config"] = {
            "timePolicy": {"kind": "record"},
            "vars": {"customer_id": "261"},
        }
        r = await client.post("/api/scenarios", headers=h, json=draft)
        assert r.status_code in (200, 201), r.text

    async def _fake_convert_patch(self, monkeypatch):
        from app.services import plate_client as pc

        async def _fake_convert(scenario):
            return {"consumer": "platform", "converted": dict(scenario)}
        monkeypatch.setattr(pc, "convert", _fake_convert)

    async def test_row_and_scheme_inline(self, client, monkeypatch):
        await register_and_login(client, "gi_boot", "gi_bootpass123")
        h = await register_and_login(client, "gi_owner", "gi_ownerpass123")
        await self._mk_svc_scenario(client, h, "sc-gi-a")
        r = await client.post("/api/scenarios/sc-gi-a/data-sets", headers=h,
                              json={"datasetId": "ds-gi-rows", "name": "行集",
                                    "rows": [{"customer_id": "111"},
                                             {"customer_id": "222"}]})
        assert r.status_code == 201, r.text
        ds_id = r.json()["datasetId"]
        _scheme = {"name": "带绑定", "dataSetSelection": [],
                   "injectionEntryIds": [],
                   "options": {"step_from": None, "step_to": None,
                               "n_runs": 1, "parallel": 1, "subscribe": None}}
        # 批 2(0086):方案不收 serviceBindings(带字面 —— 任何形态 ——
        # 恒 422 binding_field_retired 指路)
        r = await client.post("/api/scenarios/sc-gi-a/run-schemes", headers=h,
                              json={**_scheme, "serviceBindings": {
                                  "fin.order": {"url": "http://fin:1"}}})
        assert r.status_code == 422, r.text
        assert "binding_field_retired" in r.text
        r = await client.post("/api/scenarios/sc-gi-a/run-schemes", headers=h,
                              json=_scheme)
        assert r.status_code == 201, r.text
        scheme_id = r.json()["schemeId"]
        await self._fake_convert_patch(monkeypatch)

        from app.core import db as db_module
        from app.models.user import User
        from app.services import graph_dispatch, scheme_store
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gi_owner"))).scalar_one()
            await scheme_store.ensure_default_scheme(s, "sc-gi-a")  # 默认分支可查
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-gi-a",
                           "schemeId": scheme_id,
                           "row": {"datasetId": ds_id,
                                   "rowIndex": 1}}],
            })
        unit = graph["units"][0]
        # 单行内联:所选那一行的值合入(默认方案语境)
        assert str(unit["scenario"]["config"]["vars"]["customer_id"]) == "222"
        # 无 row = 裸基线(此前的唯一行为,保持兼容)
        async with db_module.SessionLocal() as s:
            graph0 = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-gi-a"}],
            })
        assert str(graph0["units"][0]["scenario"]["config"]
                   ["vars"]["customer_id"]) == "261"

    async def test_scheme_auth_alias_binding_materializes(self, client,
                                                          monkeypatch):
        """N0 回归:单元绑定 → materialize_graph 正常执行(S6:绑定选
        条目 fin.order → fin.order-qa9,注入键 = 条目名)。

        修复前:_resolve_exec_auths 收到活会话(db)→ ``AsyncSession``
        不可调用,清单非空即 TypeError;修复后走会话工厂,种子账户注入
        单元 case 的 users。
        """
        await register_and_login(client, "gi_b9", "gi_b9pass123")
        h = await register_and_login(client, "gi_o9", "gi_o9pass123")
        await self._mk_svc_scenario(client, h, "sc-gi-9")
        await self._fake_convert_patch(monkeypatch)

        from app.models.user import User
        from app.services import graph_dispatch, scheme_store
        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gi_o9"))).scalar_one()
            # 四件套:条目 fin.order-qa9(username-ref → 属主池账户)
            await seed_identity_fixture(
                s, alias="fin.order-qa9", username="u9", password="p9",
                service="fin.order", owner_id=uid)
            await scheme_store.ensure_default_scheme(s, "sc-gi-9")
            await s.commit()
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-gi-9",
                           "serviceBindings": {
                               "fin.order": {"alias": "fin.order-qa9"}}}],
            })
        unit = graph["units"][0]
        users = unit["scenario"]["config"].get("users") or {}
        assert "fin.order-qa9" in users   # 注入键 = 条目名;修复前到不了这行

    async def test_graph_level_binding_materializes_and_unit_overrides(
            self, client, monkeypatch):
        """图级 ``serviceBindings`` 是请求面的正式键(GraphSpec:图级垫底、
        单元覆盖同名),合并只有 ``graph_units.unit_merged_bindings`` 一处 ——
        校验 / 预览面的按请求物化、派发时冻结、逐单元上下文都吃这一份。
        片 C 把编排模块拆成三层时这个函数原样搬进 graph_units,图级这一半
        此前没有用例(变异查出)。两个条目都不占默认位:users 里只会有绑定
        选中的那一个,断言不受「步骤服务默认命中的身份」干扰。"""
        await register_and_login(client, "gi_b11", "gi_b11pass123")
        h = await register_and_login(client, "gi_o11", "gi_o11pass123")
        await self._mk_svc_scenario(client, h, "sc-gi-11")
        await self._fake_convert_patch(monkeypatch)

        from app.models.user import User
        from app.services import graph_dispatch, graph_units, scheme_store

        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gi_o11"))).scalar_one()
            for n in ("qa11", "qa12"):
                await seed_identity_fixture(
                    s, alias=f"fin.order-{n}", username=f"u{n}", password="p",
                    service="fin.order", owner_id=uid, is_default=False)
            await scheme_store.ensure_default_scheme(s, "sc-gi-11")
            await s.commit()
        # 纯函数:图级 ∪ 单元级,单元级覆盖同名
        graph_level = {"serviceBindings": {"fin.order": {"alias": "fin.order-qa11"}}}
        assert graph_units.unit_merged_bindings(
            graph_level, {"serviceBindings": {}}) == {
            "fin.order": {"alias": "fin.order-qa11"}}
        assert graph_units.unit_merged_bindings(
            graph_level,
            {"serviceBindings": {"fin.order": {"alias": "fin.order-qa12"}}}) == {
            "fin.order": {"alias": "fin.order-qa12"}}

        def _req(unit_bindings: dict | None) -> dict:
            unit = {"ref": "a", "scenarioId": "sc-gi-11"}
            if unit_bindings:
                unit["serviceBindings"] = unit_bindings
            return {"mode": "chain",
                    "serviceBindings": graph_level["serviceBindings"],
                    "units": [unit]}

        async with db_module.SessionLocal() as s:
            by_graph = await graph_dispatch.materialize_graph(s, uid, _req(None))
            overridden = await graph_dispatch.materialize_graph(
                s, uid, _req({"fin.order": {"alias": "fin.order-qa12"}}))
        users = [g["units"][0]["scenario"]["config"].get("users") or {}
                 for g in (by_graph, overridden)]
        assert "fin.order-qa11" in users[0], users          # 图级绑定生效
        assert "fin.order-qa12" in users[1], users          # 单元级覆盖同名
        assert "fin.order-qa11" not in users[1], users

    async def test_map_and_control_passthrough(self, client, monkeypatch):
        import pytest

        await register_and_login(client, "gc_boot", "gc_bootpass123")
        h = await register_and_login(client, "gc_owner", "gc_ownerpass123")
        await self._mk_svc_scenario(client, h, "sc-gc-1")
        await self._mk_svc_scenario(client, h, "sc-gc-2")
        await self._fake_convert_patch(monkeypatch)

        from app.core import db as db_module
        from app.models.user import User
        from app.services import graph_dispatch
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gc_owner"))).scalar_one()
        req = {"mode": "compose",
               "units": [
                   {"ref": "auth", "scenarioId": "sc-gc-1",
                    "map": {"token": "authToken"}},
                   {"ref": "order", "scenarioId": "sc-gc-2",
                    "needs": ["auth"]}],
               "control": {"only": ["order"], "toNode": "order"}}
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, req)
        by_ref = {u["ref"]: u for u in graph["units"]}
        assert by_ref["auth"]["map"] == {"token": "authToken"}
        assert graph["control"] == {"only": ["order"], "to_node": "order"}
        # fromNode 不透传:拼装侧直接拒绝
        async with db_module.SessionLocal() as s:
            with pytest.raises(graph_dispatch.GraphDispatchError):
                await graph_dispatch.materialize_graph(s, uid, {
                    "mode": "chain",
                    "units": [{"ref": "a", "scenarioId": "sc-gc-1"}],
                    "control": {"fromNode": "a"}})

    async def test_api_accepts_new_unit_fields(self, client, monkeypatch):
        """GraphSpec/GraphUnitSpec 别名接线:row/schemeId/map/control 经
        POST /api/runs 可达物化层(launched 产物携带)。"""
        launched: list[dict] = []

        async def _launch(case_path, **_kw):
            import pathlib
            launched.append(json.loads(
                pathlib.Path(case_path).read_text(encoding="utf-8")))
            from tests.helpers import launch_ok
            return launch_ok()

        from tests import _fake_engine as fe
        monkeypatch.setattr(fe, "launch", _launch)   # B6③:假引擎缝
        await self._fake_convert_patch(monkeypatch)

        await register_and_login(client, "ga_boot", "ga_bootpass123")
        h = await register_and_login(client, "ga_owner", "ga_ownerpass123")
        await self._mk_svc_scenario(client, h, "sc-ga-1")
        await self._mk_svc_scenario(client, h, "sc-ga-2")
        r = await client.post("/api/runs", headers=h, json={
            "scenarioId": "sc-ga-1",
            "graph": {
                "mode": "compose",
                "units": [
                    {"ref": "auth", "scenarioId": "sc-ga-1",
                     "map": {"token": "authToken"}},
                    {"ref": "order", "scenarioId": "sc-ga-2",
                     "needs": ["auth"]},
                ],
                "control": {"only": ["order"]},
            },
        })
        assert r.status_code == 201, r.text
        exec_id = r.json()["executionId"]
        for _ in range(400):
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, exec_id)
            if ex and ex.status in ("done", "failed"):
                break
            await asyncio.sleep(0.05)
        assert ex is not None
        if not launched:
            from app.services.run_dispatcher import _run_dir
            rd = _run_dir(ex.config_json["runId"])
            logs = []
            for f in sorted(rd.rglob("*.log")) + sorted(rd.rglob("*.jsonl")):
                logs.append(f"== {f} ==")
                try:
                    logs.append(f.read_text(encoding="utf-8", errors="replace")[-1500:])
                except Exception as e:
                    logs.append(f"<{e}>")
            raise AssertionError(
                f"graph 未下发 status={ex.status} dir={rd} :: "
                + " | ".join(logs))
        assert launched
        assert launched[0]["control"] == {"only": ["order"]}
        assert launched[0]["units"][0]["map"] == {"token": "authToken"}


# ── W20:checks 生成物 CheckDecl(保存时校验)─────────────────────
async def test_graph_checks_generated_shape_validated(client):
    """checks 收 CheckDecl(生成物):合法载荷照常过;未知键/缺 strategy
    422 —— suite 编排面不再收任意 dict(镜像清零的校验收益)。"""
    h = await register_and_login(client, "gc_chk", "pw123456")
    for sid in ("sc-gc-a", "sc-gc-b"):
        r = await client.post("/api/scenarios", headers=h,
                              json=make_draft(sid))
        assert r.status_code == 201, r.text

    ok = {
        "scenarioId": "sc-gc-a",
        "graph": {
            "mode": "aggregate",
            "units": [{"ref": "a", "scenarioId": "sc-gc-a"}],
            "checks": [{"on": {"refs": ["a"]},
                        "strategy": {"kind": "assertion",
                                     "operator": "exists",
                                     "target": "$.response_status"}}],
        },
    }
    r = await client.post("/api/runs", headers=h, json=ok)
    assert r.status_code == 201, r.text

    bad_unknown = {
        "scenarioId": "sc-gc-a",
        "graph": {
            "mode": "aggregate",
            "units": [{"ref": "a", "scenarioId": "sc-gc-a"}],
            "checks": [{"on": {"refs": ["a"]}, "strategy": {},
                        "bogus": 1}],
        },
    }
    r = await client.post("/api/runs", headers=h, json=bad_unknown)
    assert r.status_code == 422, r.text

    bad_missing = {
        "scenarioId": "sc-gc-a",
        "graph": {
            "mode": "aggregate",
            "units": [{"ref": "a", "scenarioId": "sc-gc-a"}],
            "checks": [{"on": {"refs": ["a"]}}],
        },
    }
    r = await client.post("/api/runs", headers=h, json=bad_missing)
    assert r.status_code == 422, r.text


class TestGraphN1Unification:
    """N1-2:编排链凭证清单/补 carry 与单场景链同源。"""

    AUTH_STEPS = [{
        "kind": "step", "description": "带认证头的调用",
        "call": {"service": "fin.order", "method": "POST", "path": "/x",
                 "headers": {"Authorization": "${auth.qa7.token}"}},
        "request": {"kind": "request", "body": {"amount": 1}},
        "strategy": [],
    }]

    async def test_auth_template_scan_without_binding(self, client,
                                                      monkeypatch):
        """单元 steps 模板引用 ${auth.qa7.token}(无任何绑定)→ 凭证清单
        收扫到并注入 users —— 此前编排只收显式绑定,模板扫描层整缺。"""
        await register_and_login(client, "gn_b7", "gn_b7pass123")
        h = await register_and_login(client, "gn_o7", "gn_o7pass123")
        draft = make_draft("sc-gn-7", steps=self.AUTH_STEPS)
        draft["definition"]["config"] = {"timePolicy": {"kind": "record"}}
        r = await client.post("/api/scenarios", headers=h, json=draft)
        assert r.status_code in (200, 201), r.text
        await self._fake_convert(monkeypatch)

        from app.models.user import User
        from app.services import graph_dispatch, scheme_store
        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gn_o7"))).scalar_one()
            # 四件套:条目 qa7(username-ref → 属主池账户)
            await seed_identity_fixture(
                s, alias="qa7", username="u7", password="p7",
                service="fin.order", owner_id=uid)
            await scheme_store.ensure_default_scheme(s, "sc-gn-7")
            await s.commit()
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-gn-7"}],
            })
        users = graph["units"][0]["scenario"]["config"].get("users") or {}
        assert "qa7" in users        # 模板扫描层(此前整缺)

    async def _fake_convert(self, monkeypatch):
        from app.services import plate_client as pc

        async def _fake_convert(scenario):
            return {"consumer": "platform", "converted": dict(scenario)}
        monkeypatch.setattr(pc, "convert", _fake_convert)

    async def test_unit_carry_injected(self, client, plate_mock):
        """N1-2:Suite 编排 carry 按单元注入 —— 修复「显式 None」权宜
        留下的功能缺口(单场景链有 carry、编排链没有)。"""
        from app.services import carry_store
        from app.services import graph_dispatch

        plate_mock.behaviour = "echo"
        plate_mock.services = [{"name": "fin-service"}]
        plate_mock.fulls = {"fin.ep1": {"request": {"declarations": [
            {"path": "$.remark", "state": "carry", "type": "string"}]}}}
        async with db_module.SessionLocal() as db:
            await carry_store.put_bindings(
                db, "fin-service", {"$.remark": "编排-李四"},
                updated_by_id=None, updated_by_name="alice")
            await db.commit()

        await register_and_login(client, "gn_b8", "gn_b8pass123")
        h = await register_and_login(client, "gn_o8", "gn_o8pass123")
        draft = make_draft("sc-gn-8", steps=[{
            "kind": "step",
            "call": {"service": "fin-service", "path": "/x",
                     "view_hints": {"endpoint_id": "fin.ep1"}},
            "request": {"kind": "request", "body": {"order_id": "o-1"}}}])
        r = await client.post("/api/scenarios", headers=h, json=draft)
        assert r.status_code in (200, 201), r.text

        from app.models.user import User
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gn_o8"))).scalar_one()
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-gn-8"}],
            })
        body = graph["units"][0]["scenario"]["steps"][0]["request"]["body"]
        assert body.get("remark") == "编排-李四"   # carry 注入(此前恒缺)

    async def test_same_service_different_aliases_per_unit(self, client,
                                                           monkeypatch):
        """评审 2026-11-01 §2 回归:N1 曾把逐单元绑定按服务压平成
        {服务: 别名} 再算清单 —— 两个单元给同一服务选不同别名(S6:
        各自声明槽位 qa1/qa2)时后写覆盖先写,qa1 丢凭证。逐单元算清单
        后两槽位都进清单、都解析,全单元共享的 users 两槽位齐备。"""
        await register_and_login(client, "gn_b9", "gn_b9pass123")
        h = await register_and_login(client, "gn_o9", "gn_o9pass123")
        plain = [{"kind": "step",
                  "call": {"service": "fin.order", "method": "POST",
                           "path": "/x"},
                  "request": {"kind": "request", "body": {"amount": 1}},
                  "strategy": []}]
        draft = make_draft("sc-gn-9", steps=plain)
        r = await client.post("/api/scenarios", headers=h, json=draft)
        assert r.status_code in (200, 201), r.text
        await self._fake_convert(monkeypatch)

        from app.models.user import User
        from app.services import graph_dispatch, scheme_store
        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gn_o9"))).scalar_one()
            # 两套四件套(条目名区分;同 (system,env) 第二个让出默认位)
            await seed_identity_fixture(
                s, alias="fin.order-qa1", username="qa1-u", password="p",
                service="fin.order", owner_id=uid)
            await seed_identity_fixture(
                s, alias="fin.order-qa2", username="qa2-u", password="p",
                service="fin.order", owner_id=uid, is_default=False)
            await scheme_store.ensure_default_scheme(s, "sc-gn-9")
            await s.commit()
        async with db_module.SessionLocal() as s:
            graph = await graph_dispatch.materialize_graph(s, uid, {
                "mode": "chain",
                "units": [
                    {"ref": "a", "scenarioId": "sc-gn-9",
                     "serviceBindings": {"fin.order": {"alias": "fin.order-qa1"}}},
                    {"ref": "b", "scenarioId": "sc-gn-9",
                     "serviceBindings": {"fin.order": {"alias": "fin.order-qa2"}}},
                ],
            })
        # graph 级解析一次、resolved_auths 全单元共享:两单元 users 都含
        # 两条目名(压平实现下单元 a 只剩 fin.order-qa2)
        for u in graph["units"]:
            users = u["scenario"]["config"].get("users") or {}
            assert {"fin.order-qa1", "fin.order-qa2"} <= set(users), (
                u["ref"], users)

    async def test_frozen_units_share_the_whole_graph_credentials(
            self, client, monkeypatch):
        """同一条口径在冻结路径上(片 C 由变异查出:按请求解析那一半有上一
        条用例,Worker 按快照物化这一半没有):派发时冻结、Worker 只消费 ——
        逐单元按账户引用装载之后同样取整图并集,两个单元的 users 都两条
        齐备。"""
        await register_and_login(client, "gn_b10", "gn_b10pass123")
        h = await register_and_login(client, "gn_o10", "gn_o10pass123")
        plain = [{"kind": "step",
                  "call": {"service": "fin.order", "method": "POST",
                           "path": "/x"},
                  "request": {"kind": "request", "body": {"amount": 1}},
                  "strategy": []}]
        r = await client.post("/api/scenarios", headers=h,
                              json=make_draft("sc-gn-10", steps=plain))
        assert r.status_code in (200, 201), r.text
        await self._fake_convert(monkeypatch)

        from app.models.user import User
        from app.services import graph_dispatch, scheme_store

        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gn_o10"))).scalar_one()
            await seed_identity_fixture(
                s, alias="fin.order-qa1", username="qa1-u", password="p",
                service="fin.order", owner_id=uid)
            await seed_identity_fixture(
                s, alias="fin.order-qa2", username="qa2-u", password="p",
                service="fin.order", owner_id=uid, is_default=False)
            await scheme_store.ensure_default_scheme(s, "sc-gn-10")
            await s.commit()
        req = {
            "mode": "chain",
            "units": [
                {"ref": "a", "scenarioId": "sc-gn-10",
                 "serviceBindings": {"fin.order": {"alias": "fin.order-qa1"}}},
                {"ref": "b", "scenarioId": "sc-gn-10",
                 "serviceBindings": {"fin.order": {"alias": "fin.order-qa2"}}},
            ],
        }
        async with db_module.SessionLocal() as s:
            missing, ambiguous, snapshot = await graph_dispatch.pre_dispatch_check(
                s, req, uid)
            assert (missing, ambiguous) == ([], [])
            graph = await graph_dispatch.materialize_graph(
                s, uid, req, context=snapshot)
        for u in graph["units"]:
            users = u["scenario"]["config"].get("users") or {}
            assert {"fin.order-qa1", "fin.order-qa2"} <= set(users), (
                u["ref"], users)
