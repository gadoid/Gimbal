"""Runner 拆分第一步 S4:重跑回放只有一个读取入口(2026-12-19;台账 §3.123)。

``POST /executions/{id}/rerun`` 按首发行的 ``config_json`` 重建一次发起。
快照里有哪些键、各键怎么回放,此前写在路由函数里(十几处 ``cfg.get``);
现在只有 ``run_replay.replay_of`` 一个函数知道。分叉逻辑原样搬过去、
没有改:执行配置终值(两个键有其一才回放,旧行回落默认链解析)、环境
快照(有 id 才回放)、入站参数(带参数的行剥掉数据集与注入)、运行选项
(旧行平铺映射)、退役绑定(剥离)。派发段怎么用这两份回放输入没有动。

这里钉住:

* **读取入口的映射**(纯函数,不连库):新行的完整快照 → 配方 / 执行
  配置终值 / 环境快照;旧行的几种缺键形态各自回落;
* **路由的接线图**:重跑路由只经读取入口读快照 —— 交给读取入口的就是
  首发行的 ``config_json``,交给派发段的两份回放输入就是读取入口返回
  的那两个对象;路由函数里不再出现这些键名;
* 端到端(首发后改配置再重跑,按首发快照)由护栏
  ``test_runner_split_characterization.test_rerun_replays_the_first_
  launch_snapshot`` 钉着,原样通过,这里不重复。
"""
from __future__ import annotations

import inspect

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Execution
from app.routers import executions
from app.services import run_dispatcher, run_replay

from .test_exec_config_chain import _ALIAS
from .test_runner_split_characterization import (
    PlateMock,
    _last_cfg,
    _scenario_scene,
    _wait,
    plate_mock,  # noqa: F401
)

#: 快照里只有读取入口该认识的键(路由函数里不该再出现)
SNAPSHOT_KEYS = (
    "execSlotMap", "execCarryOverrides", "execCarryRemovals",
    "execCircledAliases", "execConfigId", "environmentId",
    "environmentSource", "inboundParams", "runOptions", "dataSetIds",
    "dataSetSelection", "injectionEntryIds", "serviceBindings", "schemeId",
    "schemeName", "credentialSource",
)

_FULL = {
    "dataSetIds": ["d1"],
    "dataSetSelection": [{"datasetId": "d1", "rowIndexes": [0]}],
    "serviceBindings": {"fin": {"alias": "fin-dev"}},
    "injectionEntryIds": ["i1"],
    "runOptions": {"step_to": 2, "n_runs": 3, "parallel": 2},
    "schemeId": "s-1", "schemeName": "方案甲",
    "credentialSource": "project",
    "execConfigId": 9, "execSlotMap": {"fin": "fin-dev"},
    "execCarryOverrides": {"fin": {"grade": "B"}},
    "execCarryRemovals": {"fin": ["legacy"]},
    "execCircledAliases": ["fin-dev"],
    "environmentId": 7, "environmentSource": "identity",
    # 不回放的:clientRef / batchId(重跑是新的一次独立发起)
    "clientRef": "不回放", "batchId": "不回放",
}


# ── ① 读取入口的映射(不连库)────────────────────────────────────

def test_reader_maps_a_full_snapshot():
    out = run_replay.replay_of(_FULL)
    assert out.request == {
        "dataSetIds": ["d1"],
        "dataSetSelection": [{"datasetId": "d1", "rowIndexes": [0]}],
        "serviceBindings": {"fin": {"alias": "fin-dev"}},
        "injectionEntryIds": ["i1"],
        "runOptions": {"step_to": 2, "n_runs": 3, "parallel": 2},
        "schemeId": "s-1", "schemeName": "方案甲",
        "credentialSource": "project",
    }
    assert out.exec_replay == {
        "execConfigId": 9, "slotMap": {"fin": "fin-dev"},
        "carryOverrides": {"fin": {"grade": "B"}},
        "carryRemovals": {"fin": ["legacy"]},
        "circledAliases": ["fin-dev"]}
    assert out.env_replay == {"environmentId": 7, "environmentSource": "identity"}
    assert run_replay.replay_of(None).exec_replay is None
    assert run_replay.replay_of({}).env_replay is None


@pytest.mark.parametrize("snapshot, expected", [
    # 旧行:两个键都没有 → 不回放执行配置,派发段按默认链解析
    ({}, None),
    ({"execConfigId": 9, "execCircledAliases": ["a"]}, None),
    # 只有换用表键(carry 键出现之前的行):回放,carry 缺键 = 无
    ({"execSlotMap": {"fin": "fin-dev"}}, {
        "execConfigId": None, "slotMap": {"fin": "fin-dev"},
        "carryOverrides": None, "carryRemovals": None, "circledAliases": []}),
    # 只有 carry 键(两个键有其一就回放):换用表缺 = 空表
    ({"execCarryOverrides": {"fin": {"grade": "B"}}}, {
        "execConfigId": None, "slotMap": {},
        "carryOverrides": {"fin": {"grade": "B"}},
        "carryRemovals": None, "circledAliases": []}),
    # 两个键都在、都是空的:按空回放(空表 / None 同义;当时未圈 = 白名单
    # 关闭,圈定集是空集)
    ({"execSlotMap": {}, "execCarryOverrides": {},
      "execCarryRemovals": {}, "execCircledAliases": []}, {
        "execConfigId": None, "slotMap": {}, "carryOverrides": None,
        "carryRemovals": None, "circledAliases": []}),
])
def test_exec_replay_forks_on_the_two_keys(snapshot, expected):
    """分层④:``execSlotMap`` / ``execCarryOverrides`` 有键才回放;其余
    键缺省时的取值(配置 id 缺 = None;carry 的空表与 None 同义;圈定集
    缺 = 空集)与搬之前逐项相同。"""
    assert run_replay.replay_of(snapshot).exec_replay == expected


@pytest.mark.parametrize("snapshot, expected", [
    ({"environmentId": 7, "environmentSource": "project"},
     {"environmentId": 7, "environmentSource": "project"}),
    # 来源缺键照放(派发段按默认来源读)
    ({"environmentId": 7}, {"environmentId": 7, "environmentSource": None}),
    # 旧行:没有环境 id → 不回放,按新链解析(来源有值也不算)
    ({"environmentId": None, "environmentSource": "identity"}, None),
])
def test_env_replay_needs_an_environment_id(snapshot, expected):
    assert run_replay.replay_of(snapshot).env_replay == expected


def test_inbound_params_strip_datasets_and_injections():
    """带入站参数的行走虚行路径:数据集与注入不回放(与 params 互斥,
    不剥会 409),params 原样带过去;不带参数的行照常回放。"""
    base = {"dataSetIds": ["d1"], "dataSetSelection": [{"datasetId": "d1"}],
            "injectionEntryIds": ["i1"]}
    out = run_replay.replay_of({**base, "inboundParams": {"customer_id": "x"}})
    assert out.request["dataSetIds"] == []
    assert out.request["dataSetSelection"] == []
    assert out.request["injectionEntryIds"] == []
    assert out.request["params"] == {"customer_id": "x"}
    out = run_replay.replay_of(base)
    assert "params" not in out.request
    assert (out.request["dataSetIds"], out.request["injectionEntryIds"]) == (
        ["d1"], ["i1"])


@pytest.mark.parametrize("snapshot, expected", [
    ({"runOptions": {"step_to": 2, "n_runs": 3, "parallel": 2}},
     {"step_to": 2, "n_runs": 3, "parallel": 2}),
    # 旧行平铺 stepTo / nRuns / parallel → 同一组缺省映射
    ({"stepTo": 2, "nRuns": 3, "parallel": 2},
     {"step_to": 2, "n_runs": 3, "parallel": 2}),
    ({}, {"step_to": None, "n_runs": 1, "parallel": 1}),
])
def test_run_options_new_rows_and_flat_old_rows(snapshot, expected):
    assert run_replay.replay_of(snapshot).request["runOptions"] == expected


def test_retired_binding_fields_are_scrubbed():
    """归档形态的绑定(退役的 url / authAlias)回放时剥离;没有 alias 的
    条目丢弃(历史数据不 422)。"""
    out = run_replay.replay_of({"serviceBindings": {
        "fin": {"alias": " fin-dev ", "url": "http://old", "authAlias": "a"},
        "crm": {"url": "http://only-url"}}})
    assert out.request["serviceBindings"] == {"fin": {"alias": "fin-dev"}}


# ── ② 路由的接线图 ────────────────────────────────────────────────

def test_route_function_no_longer_names_the_snapshot_keys():
    """重跑路由函数里不再出现快照的键名 —— 读快照只剩读取入口一处。"""
    src = inspect.getsource(executions.rerun_execution)
    named = [k for k in SNAPSHOT_KEYS if f'"{k}"' in src]
    assert named == [], named


async def test_route_hands_the_reader_output_to_dispatch_unchanged(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """一次真实的重跑:读取入口被调一次、收到的就是首发行的快照;派发段
    收到的 ``exec_replay`` / ``env_replay`` 就是读取入口返回的那两个对象
    (同一个对象,不是抄一份);``fresh_launch`` 为 False(重跑不套新鲜发起
    的严格读取)。"""
    h, _uid, uat, _sit, cid, cases, sid = await _scenario_scene(
        client, plate_mock, monkeypatch, "rs_s4", bindings={_ALIAS: "merchant-b"})
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": sid, "dataSetIds": [], "execConfigId": cid})
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    first = await _last_cfg()
    async with db_module.SessionLocal() as s:
        ex_id = (await s.execute(sa.select(Execution.id).order_by(
            Execution.id.desc()))).scalars().first()

    seen: dict[str, list] = {"reader": [], "dispatch": []}
    orig_reader, orig_dispatch = run_replay.replay_of, run_dispatcher.dispatch_run

    def _reader(config_json):
        out = orig_reader(config_json)
        seen["reader"].append((config_json, out))
        return out

    async def _dispatch(db, user_id, req, **kw):
        seen["dispatch"].append((req, kw))
        return await orig_dispatch(db, user_id, req, **kw)

    monkeypatch.setattr(run_replay, "replay_of", _reader)
    monkeypatch.setattr(executions.run_dispatcher, "dispatch_run", _dispatch)

    r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)

    assert len(seen["reader"]) == 1
    cfg, out = seen["reader"][0]
    # 读取入口收到的就是首发行的快照:只比 first 里已有的键 —— 派发写定的
    # 事实都在里面。config_json 还有别的写入者(事件批冲刷异步写
    # ingest_stats,何时写进来不定),整表相等要看时机。
    assert {k: cfg.get(k) for k in first} == first
    assert (out.exec_replay["execConfigId"], out.exec_replay["slotMap"]) == (
        cid, {_ALIAS: "merchant-b"})
    assert out.env_replay == {"environmentId": uat, "environmentSource": "identity"}
    assert len(seen["dispatch"]) == 1
    req, kw = seen["dispatch"][0]
    assert req.scenario_id == sid
    assert kw["exec_replay"] is out.exec_replay
    assert kw["env_replay"] is out.env_replay
    assert kw["fresh_launch"] is False
