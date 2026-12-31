"""第二十八轮评审(对象 ``ae0fb761``)三个发现的复现与回归。

评审给的回归补丁 ``review-ae0fb761.patch`` 不在本机(在评审方的 Windows
开发机上);这里的用例是按评审正文描述的复现步骤自己写的,布景与断言对着
代码核实过。补丁到了再原样并入另一个文件(与第二十七轮的
``test_review_local.py`` 同一做法)。

* P1-01 同一份执行配置经不同来源进入同一次编排(一个单元方案固定、另一个
  跟随项目默认;或两个单元都在默认位上):管理员在两个单元解析之间改了
  这一行,两个单元用的必须是同一版 —— 此前装载缓存按「来源」记,同一行经
  固定与默认两个来源各读一遍,第二个单元读到改后的,制单与审核落到了同一个
  账户上。
* P1-02 属主自己执行时,任务配方里的场景载荷与快照行的 ``source_snapshot``
  仍带存量场景的历史明文(``config.users``)—— 此前只在跨属主时剥;编排
  单元定义在第二十七轮已清,顶层的锚点场景载荷没清。
* P2-01 临时调用校验链核过地址之后、派发冻结之前部署地址被撤:查表成功
  但结果为空,此前照样按空地址冻结入队,执行器拿到缺地址的任务。

只用合成账户与假引擎(夹具 ``plate_mock`` / 拦下的下发),不向真实业务
系统发请求。
"""
from __future__ import annotations

import copy
import json

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Deployment
from app.models.execution import Execution, ExecutionSnapshot
from app.services import access_token as at_mod
from app.services import execution_context as ec
from app.services import scenario_store

from tests import test_execution_context_snapshot as c
from tests import test_orchestration_context_snapshot as g
from tests.test_adhoc_context_snapshot import _adhoc_executions
from tests.test_adhoc_run import (
    BASE_URL,
    SVC,
    _body,
    _patch_launch,
    _post,
    plate_mock,  # noqa: F401 — 夹具
    ready,  # noqa: F401 — 夹具
)
from tests.test_execution_context_snapshot import worker_gate as case_gate  # noqa: F401 — 夹具
from tests.test_orchestration_context_snapshot import (
    _launch_mixed,
    _pinned_scheme,
    _project_default_row_id,
)
from tests.test_orchestration_context_snapshot import (  # noqa: F401 — 夹具
    worker_gate as graph_gate,
)
from tests.test_scenario_composer_plate_integration import PlateMock

SENTINEL = "R28-SENTINEL-ONLY"


# ── 布景 ──────────────────────────────────────────────────────────


async def _put_legacy_users(sid: str, password: str) -> None:
    """存量场景的历史明文:内置凭证基座 config.users(发布不剥离)。"""
    async with db_module.SessionLocal() as db:
        s = await scenario_store.get_row(db, sid)
        d = copy.deepcopy(s.payload)
        d["definition"]["config"]["users"] = {
            "old": {"username": "sample", "password": password}}
        s.payload = d
        await db.commit()


async def _legacy_password(sid: str) -> str | None:
    async with db_module.SessionLocal() as db:
        s = await scenario_store.get_row(db, sid)
        return ((s.payload.get("definition") or {}).get("config") or {}
                ).get("users", {}).get("old", {}).get("password")


async def _source_snapshot(ex_id: int) -> dict:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(ExecutionSnapshot.source_snapshot).where(
            ExecutionSnapshot.execution_id == ex_id))).scalar_one()


# ── P1-01 同一行经不同来源进入:仍是一版 ────────────────────────────


@pytest.mark.parametrize("entry", ["suite", "graph"])
@pytest.mark.parametrize("pinned_first", [True, False])
async def test_same_row_through_pin_and_default_stays_one_version(
    client, plate_mock: PlateMock, monkeypatch, entry, pinned_first,  # noqa: F811
):
    """两个单元进入同一次编排:单元 a 显式选了项目的默认行(批 2:方案固定
    已退役,a 带方案 + 单元/请求级显式),单元 b 跟项目默认 —— 两个单元用的
    是同一行。管理员在两个单元解析之间把这一行的映射对调:两个单元仍按
    第一次读到的那一版(制单人、审核人各是各的账户,修订号与执行投影逐项
    相同);每个单元的选择来源与显式语义照旧
    (a = 显式、b = project_default)。"""
    user = "rv28mix"
    h, _uid, a, b = await g._same_label_two_units(client, user, *g._sids("mix"))
    pid = await g._scenario_project_id(a)
    cfg_id = await _project_default_row_id(pid)
    pinned = await _pinned_scheme(client, h, a, cfg_id)
    launched = g._patch_pipeline(
        monkeypatch, g._events(("a", "passed"), ("b", "passed")))
    real = ec.resolve_effective_context
    count = 0

    async def pause(*args, **kwargs):
        nonlocal count
        ctx = await real(*args, **kwargs)
        if g.SHARED in ctx.auth_aliases:
            count += 1
            if count == 1:                   # 第一个单元解析完、第二个之前
                await g._set_project_default_mapping(
                    pid, {"maker": g.OTHER, "checker": g.BOUND})
        return ctx

    monkeypatch.setattr(ec, "resolve_effective_context", pause)
    eid = await _launch_mixed(client, h, entry, a, b, pinned=pinned,
                              pinned_first=pinned_first, cfg=cfg_id)
    ex = await g._wait_final(eid)
    assert ex.status == "done", (entry, pinned_first, ex.status, ex.config_json)
    actual = g._dispatched(launched)
    assert len(set(actual.values())) == 2, (entry, pinned_first, actual)
    assert actual == {"a": f"{user}-{g.BOUND}", "b": f"{user}-{g.OTHER}"}, actual
    _, snap = await g._frozen(eid)
    by_ref = g._units(snap)
    assert (by_ref["a"]["execConfig"]["id"],
            by_ref["b"]["execConfig"]["id"]) == (cfg_id, cfg_id)
    # 批 2:suite 面请求级显式并进全部单元(两单元都显式);graph 面
    # a 显式、b 跟默认 —— 同一行,仍是同一版
    assert (by_ref["a"]["execConfig"]["source"],
            by_ref["b"]["execConfig"]["source"]) == (
        ("project", "project") if entry == "suite"
        else ("project", "project_default"))
    assert by_ref["a"]["execConfig"]["projection"] == by_ref["b"]["execConfig"][
        "projection"]
    assert (by_ref["a"]["slotMap"], by_ref["b"]["slotMap"]) == (
        {g.SHARED: g.BOUND}, {g.SHARED: g.OTHER})


# ── P1-02 历史明文不落任务配方与快照行 ──────────────────────────────


@pytest.mark.parametrize("entry", ["cases", "graph"])
async def test_legacy_users_never_reach_the_job_payload_or_source_snapshot(
    client, plate_mock: PlateMock, monkeypatch, case_gate, graph_gate,  # noqa: F811
    entry,
):
    """属主自己执行(不跨属主,此前不剥):存量场景里的历史明文不得出现在任务
    配方的场景载荷与快照行的 source_snapshot 里;场景原件不动;执行照常跑完,
    执行器拿到的 case 里也没有它。cases = 库场景链的顶层场景;graph = 直接经
    POST /api/runs 发起编排时顶层锚点场景的那一份(单元定义已清,顶层没清)。"""
    cases: list[dict] = []
    if entry == "cases":
        sc = await c._pair(client, "rv28own", "sc-r28-own")
        sid = sc.sid
        await _put_legacy_users(sid, SENTINEL)
        c._patch_launch_capture(monkeypatch, cases)
        eid = await c._launch(client, sc)
        await case_gate.hold()
        gate, wait = case_gate, c._wait_terminal
    else:
        user = "rv28graph"
        h, _uid, a, b = await g._same_label_two_units(client, user, *g._sids("own"))
        sid = a                              # 顶层锚点场景 = 第一个单元的场景
        await _put_legacy_users(sid, SENTINEL)
        g._patch_pipeline(
            monkeypatch, g._events(("a", "passed"), ("b", "passed")))
        eid = await g._launch(client, h, "graph", {a: "a", b: "b"}, user)
        await graph_gate.hold()
        gate, wait = graph_gate, g._wait_final

    payload, _ctx = await c._frozen(eid)
    src = await _source_snapshot(eid)
    persisted = payload["args"]["scenario_payload"]
    for where, blob in (("任务配方", payload), ("快照行", src)):
        assert SENTINEL not in json.dumps(blob, ensure_ascii=False), where
    assert persisted["definition"]["config"]["users"] == {}, persisted
    assert src["definition"]["config"]["users"] == {}, src
    assert await _legacy_password(sid) == SENTINEL          # 原件不动
    if entry == "cases":
        # 派发段后面的计算仍看得到内置认证的名字(追溯块记名字、不记值)
        async with db_module.SessionLocal() as s:
            cfg_json = (await s.execute(sa.select(Execution.config_json).where(
                Execution.id == eid))).scalar_one()
        assert cfg_json.get("builtinAuths") == ["old"], cfg_json.get("builtinAuths")

    gate.open()
    ex = await wait(eid)
    assert ex.status == "done", (entry, ex.status, ex.config_json)
    for case in cases:
        assert SENTINEL not in json.dumps(case, ensure_ascii=False)


# ── P2-01 临时调用:冻结前核地址完整性 ──────────────────────────────


async def test_adhoc_address_revoked_in_dispatch_window_is_rejected(
    client, plate_mock: PlateMock, ready, monkeypatch,  # noqa: F811
):
    """校验链的 check_addresses 刚核过地址;派发段冻结之前部署地址被撤(查表
    成功、结果为空):与校验链同码 422 ``adhoc_service_unresolved``,不建执行
    行、不入队。此前按空地址冻结入队,执行器拿到缺地址的任务。"""
    orig = at_mod.check_scope

    async def _revoke_then_check(db, token, user_id, used):
        async with db_module.SessionLocal() as s:
            await s.execute(sa.delete(Deployment).where(
                Deployment.base_url == BASE_URL))
            await s.commit()
        return await orig(db, token, user_id, used)

    monkeypatch.setattr(at_mod, "check_scope", _revoke_then_check)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    r = await _post(client, ready, _body())
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "adhoc_service_unresolved", detail
    assert detail["services"] == [SVC], detail
    assert await _adhoc_executions() == 0
    assert cases == []
