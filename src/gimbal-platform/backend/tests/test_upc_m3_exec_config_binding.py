"""切片 2(计划 0072,验收 8 + 验收 6 的 ExecConfig 腿 + 验收 9 的配置
快照腿):订阅 ExecConfig 绑定与版本 CAS。

- **验收 8**:ExecConfig 并发更新严格递增(触发器:API/原生 SQL 同律,
  设默认与纯时间戳写不推进);PATCH 缺 expectedRevision 422、过期 409
  ``exec_config_revision_conflict`` 带当前 revision(第二编辑会话保留
  草稿由前端 vitest 验,见 ExecConfigsView 测试)。
- **验收 6(ExecConfig 相关腿)**:绑定/重绑校验(个人归本人、项目归
  模板项目 + use 面,默认行同样 fail-closed);修改内容使旧确认失效
  (指纹含 exec_config 组块 = 投影 + revision);只设默认不推进其他配置
  版本、订阅不被迫重新确认;未绑定时默认 C1→C2 改变投影 → 暂停;
  重绑到投影与版本均相同的行只记审计(指纹不变,不迫使重确认);入口
  正反:graph 显式带配置 409、adhoc 只认发起主体本人个人行;场景执行
  rerun 沿用冻结终值(既有 test_exec_config_chain 钉住,不在此重放)。
- **验收 9(配置快照腿,0072 可验部分)**:绑定时固化 exec_config_
  revision;绑定行内容变化后旧快照保持原值,重确认才落新值;实际执行
  版本的随行冻结随 3B 落地(执行行不存在,台账登记)。
- **升级腿**:0071 → 0072 真实升级(列/FK/索引就位,触发器在升级后
  的库上推进内容版本);fresh 双路径结构一致性由 test_upc_dual_path
  钉住(全量套件内)。
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from alembic import command
from app.core import db as db_module
from app.models import Environment, ServiceIdentity
from app.models.exec_config import ExecConfig
from sqlalchemy import create_engine, inspect, text
from sqlalchemy import select as _sel

from tests.helpers import make_draft, mk_normal_project, register_and_login
from tests.integration_3b import (
    drive_integration_job,
    fake_executor_env,
    seed_executor_instance,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)

from .test_integration_consent_fixes import (
    FULLS,
    _inst,
    _normal_pid,
    _user_id,
)


async def _mk_normal_tid(client, h, tid_sid: str, plate: dict, *,
                         owner: str, member: str) -> int:
    """普通项目模板布景 —— consent_fixes 版 `_mk_normal_tid` 的项目
    路径等价(UPC M4 切片 12:场景与模板创建走项目路径;全局
    POST body.projectId 已退役)。布景形状(锚点步/修订钉/发布)与其
    保持一致。"""
    from tests.helpers import make_draft, mk_normal_project

    from .helpers import seed_service_runtime
    from .inbound_fixtures import publish_scenario
    from .test_integration_consent_fixes import ANCHORED_STEPS

    await mk_normal_project(f"np-{tid_sid}",
                            {owner: "admin", member: "member"})
    await seed_service_runtime("jira-svc")
    pid = await _normal_pid(f"np-{tid_sid}")
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(tid_sid, steps=ANCHORED_STEPS,
                                          plate=plate, system=["jira"]))
    assert r.status_code in (200, 201), r.text
    await publish_scenario(tid_sid)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h, json={
        "name": "fixes", "scenarioId": tid_sid, "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _subscribe_with(client, h, tid: int, exec_config_id: int | None,
                        scheme_choice: str = "default"):
    """带执行配置绑定的确认流(与 SubscriptionDialog 同序):摘要 →
    改绑选值 → preview 重取指纹 → subscribe 提交(预览/确认同解析)。
    ``scheme_choice``:"raw" = 不选执行方案(后端明确支持的空配方模式)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    conf = {**s["confirmation"], "execConfigId": exec_config_id,
            "schemeChoice": scheme_choice}
    if scheme_choice == "raw":
        conf["schemeId"] = None
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=h, json=conf)
    if pv.status_code != 200:
        # 绑定解析失败(预览与执行同一解析):直接把错误面交给断言
        return pv, {}
    p = pv.json()
    assert p.get("crossEnvSwap") is None, p.get("crossEnvSwap")
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=h, json={"confirmation": conf,
                         "expectedFingerprint": p["fingerprint"]})
    return r, p


async def _manual_run(client, h, tid: int, monkeypatch) -> dict:
    """手动派发(UPC 3B 契约):登记 fake 执行器并停用真实 worker 池,
    POST 受理 202(返回 executionId/subscription)→ 同步驱动任务体
    (解析 → 冻结 → 签发 → 握手 → 消费 → 收口)后再断言订阅面 ——
    暂停原因(template_changed/precheck_config 等)由任务体解析段收口。"""
    epoch = await seed_executor_instance()
    fake_executor_env(monkeypatch, epoch=epoch)
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202, r.text
    await drive_integration_job()
    return r.json()


async def _exec_status(r: dict) -> str | None:
    """手动派发返回体对应的执行行状态(None = 没有执行行)。订阅面在
    「一轮失败、不暂停」之后也留在 idle —— 断言跑完要看执行行。"""
    from app.models import Execution

    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, r["executionId"])
        return ex.status if ex is not None else None


async def _rebound_events(tpl_id: int) -> list[dict]:
    from app.models.activity_event import ActivityEvent
    from sqlalchemy import select as sa_select
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(sa_select(ActivityEvent.detail).where(
            ActivityEvent.kind == "integration.exec_config_rebound",
            ActivityEvent.resource_id == str(tpl_id)))).scalars().all()
    return [dict(x) for x in rows if x]


# ── 验收 8:版本 CAS 与触发器 ─────────────────────────────────────


async def test_revision_cas_and_concurrent_increment(client, fresh_db):
    """验收 8:缺 expectedRevision 422;过期 409 带当前 revision;并发/
    原生 SQL 更新严格递增;设默认与纯时间戳写不推进版本。"""
    h = await register_and_login(client, "ecas_u", "pw123456")
    row = (await client.post("/api/exec-configs", headers=h,
                             json={"name": "a"})).json()
    cid = row["id"]
    assert row["revision"] == 0

    # 缺 expectedRevision → 422
    r = await client.patch(f"/api/exec-configs/{cid}", headers=h,
                           json={"name": "a2"})
    assert r.status_code == 422, r.text

    # 过期版本 → 409 带当前 revision(0)
    r = await client.patch(f"/api/exec-configs/{cid}", headers=h,
                           json={"name": "a2", "expectedRevision": 5})
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert d["code"] == "exec_config_revision_conflict"
    assert d["revision"] == 0

    # 顺序保存:严格 +1,旧版本随版本推进失效
    rev = 0
    for i in range(5):
        r = await client.patch(f"/api/exec-configs/{cid}", headers=h, json={
            "name": f"a{i}", "expectedRevision": rev})
        assert r.status_code == 200, r.text
        assert r.json()["revision"] == rev + 1
        rev = r.json()["revision"]

    # 并发原生 SQL 三路(行锁串行,触发器逐次推进)→ 终值 = 5 + 3
    async def _raw(i: int) -> None:
        async with db_module.SessionLocal() as s:
            await s.execute(text(
                "UPDATE exec_configs SET name = :n WHERE id = :i")
                .bindparams(n=f"raw{i}", i=cid))
            await s.commit()

    await asyncio.gather(*[_raw(i) for i in range(3)])
    r = await client.get(f"/api/exec-configs/{cid}", headers=h)
    assert r.json()["revision"] == 8

    # 设默认不推进版本(is_default 非内容列 —— 验收 6「只设默认」腿)
    r = await client.post(f"/api/exec-configs/{cid}/default", headers=h)
    assert r.status_code == 200 and r.json()["revision"] == 8

    # 纯时间戳写不推进
    async with db_module.SessionLocal() as s:
        await s.execute(text(
            "UPDATE exec_configs SET updated_at = now() WHERE id = :i")
            .bindparams(i=cid))
        await s.commit()
    r = await client.get(f"/api/exec-configs/{cid}", headers=h)
    assert r.json()["revision"] == 8


def test_projection_normalization():
    """投影规范化:systems 排序 + 组内键排序,组序无关即相等;
    description/tags 不入投影(改说明不得触发重确认);指纹组块带
    revision。"""
    from app.services.exec_config import (
        choice_fingerprint_block,
        choice_of_row,
        execution_projection,
    )

    systems = [
        {"service": "s1", "aliases": ["b", "a"],
         "bindings": {"k2": "v2", "k1": "v1"},
         "carryOverrides": {"z": "1", "a": None},
         "carryRemovals": ["/b", "/a"]},
        {"service": "s0", "bindings": {}, "carryOverrides": {},
         "aliases": [], "carryRemovals": []},
    ]
    a = ExecConfig(id=1, name="a", revision=0, payload={
        "systems": systems, "description": "甲", "tags": ["t"]})
    b = ExecConfig(id=2, name="b", revision=0, payload={
        "systems": [systems[1], systems[0]],
        "description": "乙", "tags": ["u"]})
    assert execution_projection(a) == execution_projection(b)
    assert "description" not in str(execution_projection(a))
    a.revision = 3
    assert choice_fingerprint_block(choice_of_row(a, explicit=True)) == {
        "revision": 3, "projection": execution_projection(a)}


async def test_load_choice_default_use_gate(client, fresh_db):
    """load_choice 对项目默认加 use 面:成员解析到默认行(explicit=
    False);非成员/失权 → ExecConfigNotFound(默认失权被拒,不降级为
    无配置);显式越权(他人个人行)同样拒。"""
    from app.services.exec_config import ExecConfigNotFound, load_choice

    await register_and_login(client, "ec_gate_a", "pw123456")
    await register_and_login(client, "ec_gate_b", "pw123456")
    await register_and_login(client, "ec_gate_c", "pw123456")
    pid = await mk_normal_project("ec-gate", {
        "ec_gate_a": "admin", "ec_gate_b": "member"})
    ha = await register_and_login(client, "ec_gate_a", "pw123456")
    # 切片 12:项目默认行走项目路径(全局 POST = 个人面,不再收归属)
    row = (await client.post(f"/api/projects/{pid}/exec-configs",
                             headers=ha, json={
        "name": "dft", "isDefault": True})).json()
    uid_b = await _user_id("ec_gate_b")
    uid_c = await _user_id("ec_gate_c")
    async with db_module.SessionLocal() as db:
        ch = await load_choice(db, uid_b, pid, None)
        assert ch is not None and ch.explicit is False
        assert ch.config_id == row["id"]
        with pytest.raises(ExecConfigNotFound):
            await load_choice(db, uid_c, pid, None)
        mine = ExecConfig(principal_id=uid_c, name="c-p",
                          payload={"systems": []})
        db.add(mine)
        await db.commit()
        with pytest.raises(ExecConfigNotFound):
            await load_choice(db, uid_b, pid, mine.id)


# ── 验收 6 + 9:绑定生命周期 ──────────────────────────────────────


async def test_binding_lifecycle_pause_and_reconfirm(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """绑定点快照 → 内容变化暂停重确认 → 快照落新值(验收 6/9 主腿)。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "ec_b1", "pw123456")
    u2 = await register_and_login(client, "ec_b2", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-ecb", {"jira": "1.0#1"},
                               owner="ec_b1", member="ec_b2")
    uid2 = await _user_id("ec_b2")

    # 摘要:未绑定时无配置层;本人尚无个人配置、模板项目无项目配置
    # → 选项为空
    s0 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert s0["execConfig"] is None
    assert s0["execConfigOptions"] == []

    # 订阅者个人配置(带 carry 覆盖)建后选项可见(仅个人行)
    cp = (await client.post("/api/exec-configs", headers=u2, json={
        "name": "cp", "systems": [{"service": "jira-svc", "bindings": {},
                                   "carryOverrides": {"x": "1"}}]})).json()
    s0b = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert any(o["id"] == cp["id"] and o["scope"] == "user"
               for o in s0b["execConfigOptions"])

    r, p = await _subscribe_with(client, u2, tid, cp["id"])
    assert r.status_code == 200, r.text
    sub = await _inst(tid, uid2)
    assert sub.exec_config_id == cp["id"]
    assert sub.exec_config_revision == 0, "绑定时固化当时版本"
    assert sub.consent_fingerprint == p["fingerprint"]

    # 摘要回显绑定(round-trip:confirmation.execConfigId + resolved 行)
    s1 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert s1["confirmation"]["execConfigId"] == cp["id"]
    assert s1["execConfig"]["id"] == cp["id"]
    assert s1["execConfig"]["revision"] == 0

    # 绑定显式配置后手动派发照常(指纹含组块,匹配);3B:202 受理后
    # 同步驱动任务体,收口后订阅回 idle
    out = await _manual_run(client, u2, tid, monkeypatch)
    assert out["executionId"]
    assert (await _inst(tid, uid2)).state == "idle"

    # 绑定行内容变化(carry 值 x: 1 → 2)→ 触发器 +1;订阅快照保持原值
    r = await client.patch(f"/api/exec-configs/{cp['id']}", headers=u2,
                           json={"expectedRevision": 0,
                                 "systems": [{
                                     "service": "jira-svc", "bindings": {},
                                     "carryOverrides": {"x": "2"}}]})
    assert r.status_code == 200 and r.json()["revision"] == 1
    sub2 = await _inst(tid, uid2)
    assert sub2.exec_config_revision == 0, "旧快照保持原值(验收 9)"

    # 未重确认先派发 → 任务体解析段暂停 template_changed(修改内容使
    # 旧确认失效;解析闸移入 worker,原因面不变)
    await _manual_run(client, u2, tid, monkeypatch)
    sub3 = await _inst(tid, uid2)
    assert sub3.state == "paused"
    assert sub3.paused_reason == "template_changed"

    # 重确认:摘要(回填旧绑定)给新指纹,确认后快照落新值并恢复调度
    s2 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert s2["fingerprint"] != p["fingerprint"]
    assert s2["execConfig"]["revision"] == 1
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=u2, json={"confirmation": s2["confirmation"],
                          "expectedFingerprint": s2["fingerprint"]})
    assert r.status_code == 200, r.text
    sub4 = await _inst(tid, uid2)
    assert sub4.state == "idle"
    assert sub4.exec_config_revision == 1, "重确认才落新值(验收 9)"
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "idle"


async def test_bound_config_follows_the_combo_and_refuses_an_unusable_combo(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """绑定的**项目**配置引用参与者组合(第四步第一片,台账 §3.177):订阅指纹
    带组合的版本 —— 组合改了、配置没动,派发暂停 template_changed,重确认后
    恢复;组合不再是参与者组合(库里直接改的),派发同样暂停,重确认 409
    ``exec_config_combo_unusable``(订阅上下文里那一次二次装载不给它从处理器
    里抛出去)。"""
    from tests.conftest import seed_identity_fixture

    plate_mock.fulls.update(FULLS)
    owner = await register_and_login(client, "ec_c1", "pw123456")
    u2 = await register_and_login(client, "ec_c2", "pw123456")
    tid = await _mk_normal_tid(client, owner, "sc-ecc", {"jira": "1.0#1"},
                               owner="ec_c1", member="ec_c2")
    pid = await _normal_pid("np-sc-ecc")
    uid1 = await _user_id("ec_c1")
    uid2 = await _user_id("ec_c2")
    # 参与者组合(jira-svc 上一个登记条目)+ 引用它的项目配置
    async with db_module.SessionLocal() as s:
        await seed_identity_fixture(
            s, alias="ecc-ref", username="ecc-ref", password="pw123456",
            service="jira-svc", owner_id=uid1, is_default=True)
    combo = (await client.post(f"/api/projects/{pid}/account-combos",
                               headers=owner, json={
        "name": "标准组", "kind": "participant",
        "entries": [{"service": "jira-svc",
                     "participants": {"maker": "ecc-ref"}}]})).json()
    cfg = (await client.post(f"/api/projects/{pid}/exec-configs",
                             headers=owner, json={
        "name": "引用组合",
        "systems": [{"service": "jira-svc", "mode": "reference",
                     "comboRef": combo["id"]}]})).json()
    r, p = await _subscribe_with(client, u2, tid, cfg["id"])
    assert r.status_code == 200, r.text
    # 引用组合的配置照常派发
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "idle"

    # 组合改了修订(配置没动):未重确认先派发 → 暂停 template_changed
    r = await client.patch(
        f"/api/projects/{pid}/account-combos/{combo['id']}", headers=owner,
        json={"entries": [{"service": "jira-svc", "participants": {
            "maker": "ecc-ref", "auditor": "ecc-ref"}}]})
    assert r.status_code == 200 and r.json()["revision"] == 2, r.text
    assert (await client.get(
        f"/api/projects/{pid}/exec-configs/{cfg['id']}", headers=owner
    )).json()["revision"] == cfg["revision"], "配置自己没动"
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, uid2)
    assert (sub.state, sub.paused_reason) == ("paused", "template_changed")

    # 重确认:指纹已经变了(组合版本在指纹里),确认后恢复
    s2 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert s2["fingerprint"] != p["fingerprint"]
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=u2, json={"confirmation": s2["confirmation"],
                          "expectedFingerprint": s2["fingerprint"]})
    assert r.status_code == 200, r.text
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "idle"

    # 组合不再是参与者组合:派发暂停;重确认被拒,同码带坐标
    async with db_module.SessionLocal() as db:
        await db.execute(text(
            "UPDATE account_combos SET kind = 'service_alias' WHERE id = :c"),
            {"c": combo["id"]})
        await db.commit()
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "paused"
    # 摘要与预览照常渲染(与其余上下文错误同口径:确认提交时再按码拒);
    # 拒在确认提交面 —— 先于指纹比对
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u2, json=s2["confirmation"])
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=u2, json={"confirmation": s2["confirmation"],
                          "expectedFingerprint": s2["fingerprint"]})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "exec_config_combo_unusable", r.text
    assert det["service"] == "jira-svc" and det["comboId"] == combo["id"]


async def test_default_drift_rebind_audit_delete_guard(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """未绑定默认漂移暂停 / 重绑审计 / 删除闸 / 设默认不迫重确认。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "ec_d1", "pw123456")
    u2 = await register_and_login(client, "ec_d2", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-ecd", {"jira": "1.0#1"},
                               owner="ec_d1", member="ec_d2")
    uid2 = await _user_id("ec_d2")
    pid = await _normal_pid("np-sc-ecd")

    # 项目默认 C1(u1 = 项目 admin 建项目行;切片 12 走项目路径)
    c1 = (await client.post(f"/api/projects/{pid}/exec-configs",
                            headers=u1, json={
        "name": "c1", "isDefault": True,
        "systems": [{"service": "jira-svc", "bindings": {},
                     "carryOverrides": {"x": "1"}}]})).json()

    # 未显式绑定订阅:派发按项目默认解析,照常执行
    r, _p = await _subscribe_with(client, u2, tid, None)
    assert r.status_code == 200, r.text
    sub = await _inst(tid, uid2)
    assert sub.exec_config_id is None
    # 未显式绑定默认行派发:3B 受理 202 后驱动任务体,照常收口回 idle
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "idle"

    # 只设默认不推进其他配置版本:切默认到 C2,C1 revision 不动,
    # 订阅因默认 C1→C2 改变投影而暂停(指纹组块失配)
    c2 = (await client.post(f"/api/projects/{pid}/exec-configs",
                            headers=u1, json={
        "name": "c2",
        "systems": [{"service": "jira-svc", "bindings": {},
                     "carryOverrides": {"x": "9"}}]})).json()
    r = await client.post(
        f"/api/projects/{pid}/exec-configs/{c2['id']}/default", headers=u1)
    assert r.status_code == 200
    r = await client.get(f"/api/projects/{pid}/exec-configs/{c1['id']}",
                         headers=u1)
    assert r.json()["revision"] == 0, "设默认不推进其他配置的版本"
    # 默认漂移的暂停在任务体解析段收口(指纹组块失配)
    await _manual_run(client, u2, tid, monkeypatch)
    sub2 = await _inst(tid, uid2)
    assert sub2.state == "paused"
    assert sub2.paused_reason == "template_changed", (
        f"默认 C1→C2 改变投影应暂停: {sub2.paused_reason}")

    # 显式绑定 C1 → 删除被绑行 409(先重绑或退订);退绑后可删
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    conf = {**s["confirmation"], "execConfigId": c1["id"]}
    p = (await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u2, json=conf)).json()
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=u2, json={"confirmation": conf,
                          "expectedFingerprint": p["fingerprint"]})
    assert r.status_code == 200, r.text
    r = await client.delete(f"/api/projects/{pid}/exec-configs/{c1['id']}",
                            headers=u1)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "exec_config_in_use"

    # 重绑审计:显式绑 C1 已记 from=None → to=C1
    events = await _rebound_events(tid)
    assert any(e.get("from") is None and e.get("to") == c1["id"]
               for e in events)

    # 退绑(重确认 execConfigId=None)后删除放行;未绑定行可删
    r, _p2 = await _subscribe_with(client, u2, tid, None)
    assert r.status_code == 200, r.text
    r = await client.delete(f"/api/projects/{pid}/exec-configs/{c1['id']}",
                            headers=u1)
    assert r.status_code == 204
    events = await _rebound_events(tid)
    assert any(e.get("from") == c1["id"] and e.get("to") is None
               for e in events)


async def test_rebind_same_projection_only_audit(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """重绑到投影与版本均相同的行:指纹不变(旧指纹提交不 409),
    只记审计,派发照常 —— 不迫使重新确认。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "ec_r1", "pw123456")
    u2 = await register_and_login(client, "ec_r2", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-ecr", {"jira": "1.0#1"},
                               owner="ec_r1", member="ec_r2")
    uid2 = await _user_id("ec_r2")

    systems = [{"service": "jira-svc", "bindings": {},
                "carryOverrides": {"x": "1"}}]
    a = (await client.post("/api/exec-configs", headers=u2,
                           json={"name": "A", "systems": systems})).json()
    b = (await client.post("/api/exec-configs", headers=u2,
                           json={"name": "B", "systems": systems})).json()
    assert a["revision"] == b["revision"] == 0

    r, p = await _subscribe_with(client, u2, tid, a["id"])
    assert r.status_code == 200, r.text

    # 重绑 B:用 A 时刻的摘要指纹直接提交(投影与版本均相同 → 指纹
    # 相同)—— 不是 consent_stale,闸面无事发生
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    conf = {**s["confirmation"], "execConfigId": b["id"]}
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=u2, json={"confirmation": conf,
                          "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 200, r.text
    sub = await _inst(tid, uid2)
    assert sub.exec_config_id == b["id"]
    assert sub.consent_fingerprint == p["fingerprint"], "指纹不变"
    assert any(e.get("from") == a["id"] and e.get("to") == b["id"]
               for e in await _rebound_events(tid)), "只记审计"

    # 派发照常(不因重绑暂停;3B:202 受理 + 同步驱动任务体)
    await _manual_run(client, u2, tid, monkeypatch)
    assert (await _inst(tid, uid2)).state == "idle"


async def test_invalid_bindings_rejected(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """绑定校验:他人个人行 / 他项目项目行 → 404 exec_config_not_found
    (摘要/preview/确认同一解析);派发面归属错误 → 暂停 precheck_config。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "ec_v1", "pw123456")
    u2 = await register_and_login(client, "ec_v2", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-ecv", {"jira": "1.0#1"},
                               owner="ec_v1", member="ec_v2")
    uid2 = await _user_id("ec_v2")

    # 属主(u1)的个人行:订阅者(u2)不可绑
    other = (await client.post("/api/exec-configs", headers=u1,
                               json={"name": "u1-p"})).json()
    r, _ = await _subscribe_with(client, u2, tid, other["id"])
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"

    # 他项目的项目行:同样拒(项目配置只认模板项目;切片 12:
    # 项目行走项目路径)
    pid2 = await mk_normal_project("ec-v2proj", {"ec_v1": "admin"})
    far = (await client.post(f"/api/projects/{pid2}/exec-configs",
                             headers=u1, json={"name": "far"})).json()
    r, _ = await _subscribe_with(client, u2, tid, far["id"])
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "exec_config_not_found"

    # 派发面 fail-closed:绑定本人行后,把绑定行改指他人行(模拟失权/
    # 归属错误的存量态)→ 手动派发暂停 precheck_config
    mine = (await client.post("/api/exec-configs", headers=u2,
                              json={"name": "u2-p"})).json()
    r, _p = await _subscribe_with(client, u2, tid, mine["id"])
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as db:
        await db.execute(text(
            "UPDATE integration_subscriptions SET exec_config_id = :c "
            "WHERE template_id = :t AND holder_id = :h")
            .bindparams(c=other["id"], t=tid, h=uid2))
        await db.commit()
    # 派发面 fail-closed 的暂停在任务体解析段收口(precheck_config)
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, uid2)
    assert sub.state == "paused"
    assert sub.paused_reason == "precheck_config"
    assert "执行配置" in (sub.last_error or "")


# ── 验收 6:入口正反(graph / adhoc)──────────────────────────────


async def test_graph_explicit_config_409(client, plate_mock):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """graph 显式携带 execConfigId → 409 exec_config_unsupported(不
    静默忽略);不带则按单元所属项目取默认(本腿只钉 409 面,默认消费
    由派发链与 s72 晋升用例覆盖)。"""
    h = await register_and_login(client, "ec_g1", "pw123456")
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-ecg"))
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": "sc-ecg", "execConfigId": 1,
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "a", "scenarioId": "sc-ecg"}]}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_unsupported"


@pytest.fixture
async def adhoc_ready(client, plate_mock: PlateMock) -> dict:  # noqa: F811
    """临时调用布景(同 test_adhoc_run.ready:个人令牌 + 被调条目 +
    属主账户 + plate 桩)。"""
    from .inbound_fixtures import mk_user
    from .test_adhoc_run import (
        SVC,
        _personal,
        _plate_ready,
        _seed_target,
        _seed_user_auth,
    )

    await _seed_target()
    await mk_user("ec_ad_u")
    account_user = await _seed_user_auth("ec_ad_u")
    h = await _personal(client, "ec_ad_u", scope_aliases=(SVC,),
                        cred_usernames=(account_user,))
    _plate_ready(plate_mock)
    return h


async def test_adhoc_personal_config_only(client, plate_mock, adhoc_ready,  # noqa: F811
                                           monkeypatch):
    """adhoc 无项目:显式只认发起主体本人个人行;项目行一律 404
    exec_config_not_found(fail-closed,不降级)。"""
    from .test_access_tokens import _user_id as _adhoc_uid
    from .test_adhoc_run import _body, _patch_launch, _wait_terminal

    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)   # 引擎桩(同 adhoc e2e 口径)
    uid = await _adhoc_uid("ec_ad_u")
    pid = await mk_normal_project("ec-adproj", {"ec_ad_u": "member"})
    async with db_module.SessionLocal() as db:
        mine = ExecConfig(principal_id=uid, name="p",
                          payload={"systems": []})
        proj = ExecConfig(project_id=pid, name="pj",
                          payload={"systems": []})
        db.add_all([mine, proj])
        await db.commit()

    r = await client.post("/api/runs", headers=adhoc_ready,
                          json={**_body(), "execConfigId": mine.id})
    assert r.status_code == 201, r.text
    # 带个人配置的执行链真实走通(终态 done,而非仅受理)
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    r = await client.post("/api/runs", headers=adhoc_ready,
                          json={**_body(), "execConfigId": proj.id})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"


async def test_adhoc_circled_is_enforced_for_personal_tokens(
    client, plate_mock, adhoc_ready, monkeypatch,  # noqa: F811
):
    """第五步 5-1 收紧(2026-12-28 用户定):个人令牌显式选了自己的个人行,
    行的圈定集不含被调条目 → 409 identity_not_circled(与硬门同码同明细;
    此前取用门只记不判 —— 快照写着圈定、装载的却是圈外条目);纳入后放行,
    快照记圈定。"""
    from .test_access_tokens import _user_id as _adhoc_uid
    from .test_adhoc_run import SERVICE, SVC, _body, _patch_launch, _wait_terminal
    from .test_execution_context_snapshot import _frozen

    uid = await _adhoc_uid("ec_ad_u")
    row = ExecConfig(principal_id=uid, name="圈定",
                     payload={"systems": [{"service": SERVICE,
                                           "aliases": ["ec-other"],
                                           "bindings": {}}]})
    async with db_module.SessionLocal() as db:
        db.add(row)
        await db.commit()
    r = await client.post("/api/runs", headers=adhoc_ready,
                          json={**_body(), "execConfigId": row.id})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert (det["code"], det["aliases"]) == ("identity_not_circled", [SVC])
    assert await _adhoc_executions_count() == 0

    async with db_module.SessionLocal() as db:
        cfg = await db.get(ExecConfig, row.id)
        cfg.payload = {"systems": [{"service": SERVICE,
                                    "aliases": [SVC], "bindings": {}}]}
        await db.commit()
    _patch_launch(monkeypatch, [])
    r = await client.post("/api/runs", headers=adhoc_ready,
                          json={**_body(), "execConfigId": row.id})
    assert r.status_code == 201, r.text
    _, ctx = await _frozen(r.json()["executionId"])
    assert ctx["circled"] == [SVC]
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]


async def _adhoc_executions_count() -> int:
    from app.models import Execution
    async with db_module.SessionLocal() as db:
        return len((await db.execute(_sel(Execution.id).where(
            Execution.source_type == "ad_hoc"))).scalars().all())


# ── 升级腿:0071 → 0072 ──────────────────────────────────────────


def test_0072_upgrade_leg() -> None:
    """真实升级:列/FK/索引就位;触发器在升级后的库上推进内容版本;
    存量行 revision 回填 0。"""
    from .test_migrations import _cfg, _upgrade_to, temp_schema

    with temp_schema() as (_schema, sync_url):
        # ≤0071 时代起点(共享链重放入口:退役表/两层实例列时代造形
        # 随 rev 自动补齐,0071 拆表后的链腿不再需要实例层造形)
        _upgrade_to(sync_url, "0071_integration_split")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO users (username, display_name, "
                    "password_hash, role, is_active, is_system, "
                    "created_at, updated_at) "
                    "VALUES ('u72', 'u72', 'x', 'user', true, false, "
                    "now(), now())"))
                uid = conn.execute(text(
                    "SELECT id FROM users WHERE username = 'u72'")).scalar()
                conn.execute(text(
                    "INSERT INTO projects (name, kind, is_default, owner_id)"
                    " VALUES ('sp72', 'private', true, :o)")
                    .bindparams(o=uid))
                conn.execute(text(
                    "INSERT INTO exec_configs (principal_id, name, "
                    "is_default, payload) VALUES (:o, 'ec72', false, "
                    "'{\"systems\": []}'::jsonb)").bindparams(o=uid))
        finally:
            eng.dispose()

        command.upgrade(_cfg(sync_url), "0072_exec_config_revision")
        eng = create_engine(sync_url)
        try:
            insp = inspect(eng)
            ec_cols = {c["name"]
                       for c in insp.get_columns("exec_configs")}
            assert "revision" in ec_cols
            sub_cols = {c["name"] for c in insp.get_columns(
                "integration_subscriptions")}
            assert {"exec_config_id", "exec_config_revision"} <= sub_cols
            fks = {fk["name"] for fk in insp.get_foreign_keys(
                "integration_subscriptions")}
            assert "fk_integration_subscription_exec_config" in fks
            with eng.begin() as conn:
                rev = conn.execute(text(
                    "SELECT revision FROM exec_configs "
                    "WHERE name = 'ec72'")).scalar()
                assert rev == 0, "存量行回填 0"
                conn.execute(text(
                    "UPDATE exec_configs SET name = 'ec72x' "
                    "WHERE name = 'ec72'"))
                rev2 = conn.execute(text(
                    "SELECT revision FROM exec_configs "
                    "WHERE name = 'ec72x'")).scalar()
                assert rev2 == 1, "升级后的库上触发器推进内容版本"
        finally:
            eng.dispose()


async def test_stale_swap_target_pauses_the_subscription(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """换用目标在确认之后失效(被删;引用计数管不到执行配置的 JSON):
    订阅暂停 precheck_config、错误点名换用(第九份评审 P1-02,2026-12-18)
    —— 不静默回退成「按声明身份执行」(那会把另一条有效的换用一起丢掉,
    无人值守的订阅也拿不到任何提示)。恢复路径与圈定未覆盖同款:修执行
    配置后 resume。"""
    from app.models import ServiceIdentity
    from sqlalchemy import delete as sa_delete

    from tests.helpers import seed_service_runtime

    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "ec_sw1", "pw123456")
    u2 = await register_and_login(client, "ec_sw2", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-ecsw", {"jira": "1.0#1"},
                               owner="ec_sw1", member="ec_sw2")
    uid2 = await _user_id("ec_sw2")
    # 声明条目(服务键即条目名)与换用目标,同基础服务 —— 确认时写闸过,
    # 之后目标被删(执行配置里的绑定是 JSON,引用计数管不到)
    await seed_service_runtime("jira-svc")
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(alias_name="jira-svc", base_service="jira-svc",
                              env_id=await seed_service_runtime("jira-svc"),
                              ref_mode="default"))
        s.add(ServiceIdentity(alias_name="jira-svc-uat",
                              base_service="jira-svc",
                              env_id=await seed_service_runtime("jira-svc"),
                              ref_mode="default"))
        await s.commit()
    cfg = (await client.post("/api/exec-configs", headers=u2, json={
        "name": "换uat", "systems": [{"service": "jira-svc",
                                      "aliases": ["jira-svc"],
                                      "bindings": {"jira-svc": "jira-svc-uat"}}]}
    )).json()
    assert cfg["id"], cfg
    r, _p = await _subscribe_with(client, u2, tid, cfg["id"])
    assert r.status_code == 200, r.text

    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == "jira-svc-uat"))
        await s.commit()
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, uid2)
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "precheck_config"
    assert "jira-svc-uat" in (sub.last_error or "")
    assert "换用" in (sub.last_error or "")


# ── 集成预检与实际装载同一份换用表(第十份评审 P1-02,2026-12-18)────


async def _swap_subscription(client, pm, tag: str, *,
                             accounts: tuple[str, ...],
                             cross_env: bool = False,
                             scheme_choice: str = "default"):
    """带换用的订阅布景 + 确认流(布景见 _swap_scene)。"""
    u2, tid, uid2, _cfg_id = await _swap_scene(
        client, pm, tag, accounts=accounts, cross_env=cross_env)
    r, _p = await _subscribe_with(client, u2, tid, _cfg_id,
                                  scheme_choice=scheme_choice)
    assert r.status_code == 200, r.text
    return u2, tid, uid2


async def _swap_scene(client, pm, tag: str, *,
                      accounts: tuple[str, ...],
                      cross_env: bool = False):
    """带换用的订阅布景:声明条目 A(jira-svc,步骤的服务键即条目名)被
    执行配置换用为 B(jira-svc-uat),同基础服务;服务主档行 + 登录口
    实例 + 两个条目;``accounts`` 里的账户种进持有人个人池与项目池
    两处(订阅缺省用哪个池不影响断言)。``cross_env``:B 放在另一个
    环境(自己的部署地址 ``https://uat-sub.invalid`` 与登录口
    ``https://uat-login.invalid``),A 仍在默认环境 —— 集成订阅跨环境
    换用的布景(缺省同环境、同标签)。返回 (订阅人请求头, 模板 id,
    订阅人 uid)。"""
    from app.core.security import fernet_encrypt
    from app.models import (
        AuthAccount,
        Service,
        SystemEnvInstance,
    )

    from tests.helpers import seed_deployment, seed_service_runtime

    pm.fulls.update(FULLS)
    a, b = f"ec_{tag}_1", f"ec_{tag}_2"
    u1 = await register_and_login(client, a, "pw123456")
    u2 = await register_and_login(client, b, "pw123456")
    tid = await _mk_normal_tid(client, u1, f"sc-{tag}", {"jira": "1.0#1"},
                               owner=a, member=b)
    uid2 = await _user_id(b)
    pid = await _normal_pid(f"np-sc-{tag}")     # _mk_normal_tid 的项目名
    env = await seed_service_runtime("jira-svc")     # 默认环境 + 部署行
    target_env = env
    users = {"jira-svc": f"{tag}-a", "jira-svc-uat": f"{tag}-b"}

    def _env_of(alias: str) -> int:
        return target_env if alias == "jira-svc-uat" else env

    async with db_module.SessionLocal() as s:
        if cross_env:
            s.add(Environment(name=f"UAT-{tag}", is_default=False))
            await s.flush()
            target_env = (await s.execute(_sel(Environment.id).where(
                Environment.name == f"UAT-{tag}"))).scalar_one()
            await seed_deployment(s, "jira-svc", "https://uat-sub.invalid",
                                  env_id=target_env)
            s.add(SystemEnvInstance(system="jira", env_id=target_env,
                                    login_url="https://uat-login.invalid"))
        s.add(Service(name="jira-svc", system="jira", kind="plate"))
        s.add(SystemEnvInstance(system="jira", env_id=env,
                                login_url="http://jira-login"))
        for alias, user in users.items():
            s.add(ServiceIdentity(alias_name=alias, base_service="jira-svc",
                                  env_id=_env_of(alias), ref_mode="username",
                                  ref_username=user))
        for alias in accounts:
            for owner, project in ((uid2, None), (None, pid)):
                s.add(AuthAccount(
                    owner_id=owner, project_id=project, system="jira",
                    env_id=_env_of(alias), username=users[alias],
                    password_enc=fernet_encrypt("p"), is_default=False))
        await s.commit()
    cfg = (await client.post("/api/exec-configs", headers=u2, json={
        "name": "换uat", "systems": [{"service": "jira-svc",
                                      "aliases": ["jira-svc", "jira-svc-uat"],
                                      "bindings": {"jira-svc": "jira-svc-uat"}}]}
    )).json()
    assert cfg.get("id"), cfg
    return u2, tid, uid2, cfg["id"]


async def test_subscription_runs_when_only_the_swapped_target_has_an_account(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """预检与装载消费同一份换用表:项目 / 个人池里只有换用目标 B 的账户
    —— 实际执行用的是 B,订阅应照常跑完。此前集成链调预检硬门时漏传
    换用表,硬门检查的是被换掉的声明身份 A,合法订阅被暂停
    missing_credential、要求登记一个根本不会用的账户。装载清单直接断言:
    注入标签是声明条目 A、取用的是换用目标 B 的账户(§3.112 记的那个
    缺口 —— 集成链「全绿换用运行」只有变异守、没有直接断言 —— 补上)。"""
    from app.services import run_prepare as _rp

    loaded: list[tuple[str, str]] = []
    _orig = _rp.prepare_exec

    async def _capture(*a, **kw):
        prep = await _orig(*a, **kw)
        loaded.extend((r.alias, r.username) for r in prep.resolved_auths)
        return prep

    monkeypatch.setattr(_rp, "prepare_exec", _capture)   # 集成链调用时才按名导入
    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swpa", accounts=("jira-svc-uat",))
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "idle", sub.last_error
    assert set(loaded) == {("jira-svc", "swpa-b")}, loaded


async def test_subscription_pauses_when_the_swapped_target_has_no_account(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """对照:只有声明身份 A 的账户 —— 实际装载的 B 缺账户,订阅暂停
    missing_credential,错误点名 B(不是那个有账户、也不会被用到的 A)。"""
    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swpb", accounts=("jira-svc",))
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "missing_credential"
    assert "jira-svc-uat" in (sub.last_error or "")
    assert "预检未过(account_missing)" in (sub.last_error or "")


async def test_subscription_pauses_when_the_swap_crosses_environments(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """跨环境换用的最小保护(第十一份评审 P1-01):声明条目 A 在默认
    环境,换用目标 B 在另一个环境(各有部署地址与登录口)。集成链的环境
    与业务地址按模板的声明身份解析(订阅确认指纹同此),账户与登录口却
    按换用后的条目走 —— 修复前订阅照常跑完:装载的是 B 的账户,业务
    地址是 A 所在环境的。现在暂停 precheck_config、提示跨环境换用暂不
    支持,不装载、不出执行器请求。"""
    from app.models import Execution
    from app.services import run_prepare as _rp

    loaded: list[tuple[str, str]] = []
    urls: list[dict] = []
    _orig = _rp.prepare_exec

    async def _capture(*a, **kw):
        prep = await _orig(*a, **kw)
        loaded.extend((r.alias, r.username) for r in prep.resolved_auths)
        urls.append(dict(prep.alias_base_urls))
        return prep

    monkeypatch.setattr(_rp, "prepare_exec", _capture)
    await _confirm_as_legacy(monkeypatch)     # 订阅在确认面拦截之前确认
    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swxc", accounts=("jira-svc-uat",),
        cross_env=True)
    r = await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "paused", (
        f"state={sub.state} last_error={sub.last_error} "
        f"loaded={loaded} urls={urls}")
    assert sub.paused_reason == "precheck_config"
    assert "跨环境" in (sub.last_error or "")
    assert "jira-svc" in (sub.last_error or "")
    assert "jira-svc-uat" in (sub.last_error or "")
    assert loaded == [] and urls == []
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, r["executionId"])
        assert ex is not None and not ex.executor_run_id


# ── 确认面拦跨环境换用:摘要给原因、确认提交 409、恢复再校验(第十二份评审)──


async def _confirm_as_legacy(monkeypatch):
    """让确认面放行跨环境换用 —— 模拟「拦截之前确认的存量订阅」(派发段
    的守卫仍是最后一道)。返回原函数(之后要按现行规则校验时用
    monkeypatch.setattr 设回去;不要 monkeypatch.undo —— 它会连测试库的
    布线一起撤掉)。"""
    from app.routers import integration as _router

    async def _no_note(*a, **kw):
        return None

    orig = _router._cross_env_swap_note
    monkeypatch.setattr(_router, "_cross_env_swap_note", _no_note)
    return orig


async def test_summary_reports_cross_env_swap_and_subscribe_is_rejected(
        client, plate_mock):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """跨环境换用在确认面就拦:摘要 / 预览给出不支持的原因(点名「声明
    条目 → 换用条目」),确认提交 409 exec_config_cross_env,不落订阅。
    此前允许用户确认出一份必然无法运行的订阅,第一次触发才被告知。"""
    u2, tid, _uid, cfg_id = await _swap_scene(
        client, plate_mock, "swcfm", accounts=("jira-svc-uat",),
        cross_env=True)
    # 不带这份配置:没有跨环境换用,摘要照常
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    assert s["crossEnvSwap"] is None
    conf = {**s["confirmation"], "execConfigId": cfg_id}
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u2, json=conf)
    assert pv.status_code == 200, pv.text
    note = pv.json()["crossEnvSwap"]
    assert note and "跨环境" in note, note
    assert "jira-svc(环境「" in note and "jira-svc-uat(环境「UAT-swcfm」)" in note
    assert "业务请求地址仍按模板环境解析" in note
    assert "再确认" in note and "订阅已暂停" not in note
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe", headers=u2,
        json={"confirmation": conf,
              "expectedFingerprint": pv.json()["fingerprint"]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_cross_env"
    assert "跨环境" in r.json()["detail"]["message"]
    assert await _inst(tid, _uid) is None


async def test_resume_rejects_while_the_swap_crosses_environments(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """恢复时再校验:派发段拦下(precheck_config)的跨环境订阅,没改配置
    就恢复 → 409 exec_config_cross_env、仍暂停;把换用目标挪回模板环境
    之后再恢复 → 通过。"""
    _orig_note = await _confirm_as_legacy(monkeypatch)
    u2, tid, uid2 = await _swap_subscription(
        client, plate_mock, "swres", accounts=("jira-svc-uat",),
        cross_env=True)
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, uid2)
    assert sub.paused_reason == "precheck_config"
    from app.routers import integration as _router
    monkeypatch.setattr(_router, "_cross_env_swap_note", _orig_note)
                                            # 恢复面按现行规则校验
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_cross_env"
    assert "再恢复" in r.json()["detail"]["message"]
    sub = await _inst(tid, uid2)
    assert sub.state == "paused"
    # 把换用目标挪回模板所在环境 → 不再跨环境 → 恢复通过
    async with db_module.SessionLocal() as s:
        dflt = (await s.execute(_sel(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()
        row = (await s.execute(_sel(ServiceIdentity).where(
            ServiceIdentity.alias_name == "jira-svc-uat"))).scalar_one()
        row.env_id = dflt
        await s.commit()
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 200, r.text
    sub = await _inst(tid, uid2)
    assert sub.state == "idle"


# ── 存量审计脚本(第十二份评审):只读,只列跨环境换用的订阅 ──────────


def _load_audit_script():
    """按文件装载存量审计脚本(与 test_slot_binding_runtime._load_script
    同款:脚本会把 backend 目录插到 sys.path,装完撤掉)。"""
    spec = importlib.util.spec_from_file_location(
        "audit_cross_env_subscriptions",
        Path(__file__).resolve().parents[4] / "scripts"
        / "audit_cross_env_subscriptions.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    path = list(sys.path)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path
        sys.modules.pop(spec.name, None)
    return module


async def test_audit_script_lists_cross_env_subscriptions(
        client, plate_mock, monkeypatch, capsys, tmp_path):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """部署前核对的只读脚本:按派发段同一套解析逐个订阅判,只列跨环境
    换用的 —— 订阅 / 模板 / 执行配置的 id 与名称、声明条目 → 换用条目、
    模板环境与最终环境、订阅状态与暂停原因;同环境换用与没带配置的不列;
    换用目标已失效的单列带原因;输出里不含地址。跨环境那一条按「确认面
    拦截之前确认的存量订阅」布景。"""
    from sqlalchemy import delete as sa_delete

    mod = _load_audit_script()
    await _confirm_as_legacy(monkeypatch)     # 两份订阅都在确认面拦截之前确认
    u2, tid, uid2, x_cfg = await _swap_scene(
        client, plate_mock, "swadx", accounts=("jira-svc-uat",),
        cross_env=True)
    r, _p = await _subscribe_with(client, u2, tid, x_cfg)
    assert r.status_code == 200, r.text
    x_sub = await _inst(tid, uid2)
    # 同一模板的另一个订阅人:换到默认环境里的另一个条目(同环境)→ 不列
    u1 = await register_and_login(client, "ec_swadx_1", "pw123456")
    uid1 = await _user_id("ec_swadx_1")
    async with db_module.SessionLocal() as s:
        dflt, dflt_name = (await s.execute(_sel(
            Environment.id, Environment.name).where(
            Environment.is_default.is_(True)))).one()
        uat = (await s.execute(_sel(Environment.id).where(
            Environment.name == "UAT-swadx"))).scalar_one()
        s.add(ServiceIdentity(alias_name="jira-svc-b2",
                              base_service="jira-svc", env_id=dflt,
                              ref_mode="username", ref_username="swadx-c"))
        await s.commit()
    z_cfg = (await client.post("/api/exec-configs", headers=u1, json={
        "name": "换同环境", "systems": [
            {"service": "jira-svc",
             "aliases": ["jira-svc", "jira-svc-b2"],
             "bindings": {"jira-svc": "jira-svc-b2"}}]})).json()
    assert z_cfg.get("id"), z_cfg
    r, _p = await _subscribe_with(client, u1, tid, z_cfg["id"])
    assert r.status_code == 200, r.text
    z_sub = await _inst(tid, uid1)

    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert (out["subscriptions"], out["bound"]) == (2, 2), out
    assert out["unresolved"] == []
    assert [i["subscriptionId"] for i in out["crossEnv"]] == [x_sub.id], out
    assert z_sub is not None
    row = out["crossEnv"][0]
    assert (row["templateId"], row["templateName"]) == (tid, "fixes")
    assert (row["execConfigId"], row["execConfigName"]) == (x_cfg, "换uat")
    assert row["holderId"] == uid2 and row["kind"] == "cross_env"
    assert row["swaps"] == [{"declared": "jira-svc",
                             "target": "jira-svc-uat"}]
    assert (row["templateEnvId"], row["templateEnv"]) == (dflt, dflt_name)
    assert (row["finalEnvId"], row["finalEnv"]) == (uat, "UAT-swadx")
    assert row["state"] == x_sub.state and row["pausedReason"] is None
    assert "jira-svc" in row["detail"] and "jira-svc-uat" in row["detail"]

    # 命令行输出:清单一行点全 id、名称与两侧环境;不带地址;--json 落全量
    out_path = tmp_path / "xenv.json"
    assert await mod.main(out_path) == 0
    text = capsys.readouterr().out
    assert "跨环境换用(升级后会暂停) : 1" in text
    line = mod._line(row)
    for needle in (f"#{x_sub.id}", f"#{tid}", f"#{x_cfg}「换uat」",
                   "jira-svc → jira-svc-uat", f"{dflt_name} → UAT-swadx"):
        assert needle in line, line
    assert line in text
    assert "invalid" not in text and "http" not in text
    dumped = json.loads(out_path.read_text(encoding="utf-8"))
    assert [i["subscriptionId"] for i in dumped["crossEnv"]] == [x_sub.id]

    # 同环境那一份改成不带配置(重新确认):不计入「绑定了配置」,也不列
    r, _p = await _subscribe_with(client, u1, tid, None)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid1)).exec_config_id is None
    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert (out["subscriptions"], out["bound"]) == (2, 1), out
    assert [i["subscriptionId"] for i in out["crossEnv"]] == [x_sub.id]
    assert out["unresolved"] == []

    # 换用后的身份自身分属多个环境:定不出「最终环境」,照常列出、不崩
    # (判定与最终环境的解析都按混拼布:脚本不该再去硬算最终环境)
    from app.services import integration_dispatch as _idp
    from app.services.env_chain import EnvMixed

    async def _mixed(*a, **kw):
        return "mixed", "换用后的身份分属多个环境(…)"

    async def _mixed_env(*a, **kw):
        raise EnvMixed({"jira-svc": dflt, "jira-svc-b2": dflt})

    r, _p = await _subscribe_with(client, u1, tid, z_cfg["id"])   # 再带配置
    assert r.status_code == 200, r.text
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_idp, "cross_env_swap_of", _mixed)
        mp.setattr(mod, "resolve_execution_tag", _mixed_env)
        async with db_module.SessionLocal() as s:
            out = await mod.collect(s)
    rows = {i["subscriptionId"]: i for i in out["crossEnv"]}
    assert sorted(rows) == sorted([x_sub.id, z_sub.id]), out
    for i in rows.values():                  # 两份都列出:最终环境记不出
        assert (i["kind"], i["finalEnvId"]) == ("mixed", None)
        assert i["finalEnv"].startswith("分属多个环境")
        assert (i["templateEnvId"], i["templateEnv"]) == (dflt, dflt_name)
    assert rows[z_sub.id]["swaps"] == [{"declared": "jira-svc",
                                        "target": "jira-svc-b2"}]

    # 换用目标之后被删:不再进跨环境清单,单列为 stale_swap(派发段按这个
    # 原因暂停)
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == "jira-svc-uat"))
        await s.commit()
    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert out["crossEnv"] == [] and out["bound"] == 2, out
    assert [(i["subscriptionId"], i["reason"])
            for i in out["unresolved"]] == [(x_sub.id, "stale_swap")]


# ── 派发段的模板环境:按生效方案载荷解析、基础设施故障不吞(第十二份评审 P1-01 / P2-01)──


async def test_raw_subscription_with_a_same_env_swap_runs(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """raw 无方案 + 同环境换用 → 照常执行。此前派发段的模板环境读的是
    原始 scheme.payload(raw 时 scheme 为 None),读 .payload 抛异常、被
    兜底吞成「无环境」—— 地址解析为空,派发指纹 ≠ 确认指纹,订阅被误判
    「模板内容已变更」暂停(确认摘要与重确认指纹用的是生效方案载荷)。"""
    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swraw", accounts=("jira-svc-uat",),
        scheme_choice="raw")
    r = await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "idle", (
        f"{sub.state}/{sub.paused_reason}: {sub.last_error}")
    assert await _exec_status(r) == "done"     # 真跑完(失败一轮也留在 idle)


async def test_raw_subscription_with_a_cross_env_swap_pauses_precheck_config(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """raw 无方案 + 跨环境换用 → 走到跨环境守卫,暂停 precheck_config
    (此前在它之前就被误判 template_changed,守卫到不了)。"""
    await _confirm_as_legacy(monkeypatch)     # 订阅在确认面拦截之前确认
    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swrx", accounts=("jira-svc-uat",),
        cross_env=True, scheme_choice="raw")
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "paused"
    assert sub.paused_reason == "precheck_config", sub.last_error
    assert "跨环境" in (sub.last_error or "")


async def test_transient_env_failure_fails_the_round_without_pausing(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """订阅确认之后、第一次派发时模板环境查询出一次临时故障:本轮失败、
    订阅不暂停、故障过去后下一轮照常。此前异常被吞成「无环境」,指纹
    失配 → 误判 template_changed 暂停 —— 一次短暂故障变成需要人工恢复
    的长期停跑。"""
    from app.models import Execution
    from app.services import integration_runner as _ir

    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swinf", accounts=("jira-svc-uat",))
    _orig = _ir._template_env
    calls = {"n": 0}

    async def _flaky(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db down once")
        return await _orig(*a, **kw)

    monkeypatch.setattr(_ir, "_template_env", _flaky)
    r = await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state != "paused", (
        f"{sub.state}/{sub.paused_reason}: {sub.last_error}")
    assert calls["n"] == 1          # 本轮在环境解析处收口,没有往下走
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, r["executionId"])
        assert ex.status == "failed"
    # 故障过去之后,下一轮照常跑完
    r = await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "idle", (
        f"{sub.state}/{sub.paused_reason}: {sub.last_error}")
    assert await _exec_status(r) == "done"


async def test_dispatch_feeds_the_effective_scheme_payload_to_env_and_fingerprint(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """派发段的模板环境解析与同意指纹吃的是同一份**生效**方案载荷
    (``_exec_shape_of_scheme`` 的返回值 —— 账户组合与方案绑定合并后的
    那一份),不各自去读方案行的原始载荷(第十二份评审点出的相关隐患:
    原始载荷可能漏掉组合提供的生效绑定,环境与指纹的输入就和确认时不
    一样)。布景没有真实的账户组合,用桩模拟「合并多出来的内容」:给
    生效载荷打一个不进指纹的标记键,断言两处拿到的载荷都带着它。"""
    from app.services import integration_runner as _ir

    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "sweff", accounts=("jira-svc-uat",))
    seen: dict[str, list] = {"env": [], "fp": []}
    _shape, _env, _fp = (_ir._exec_shape_of_scheme, _ir._template_env,
                         _ir.consent_fingerprint_of)

    async def _marked_shape(*a, **kw):
        out = await _shape(*a, **kw)
        out[0]["_merged"] = True            # 模拟组合合并多出来的内容
        return out

    async def _spy_env(_db, _scen, payload, *a, **kw):
        seen["env"].append(payload)
        return await _env(_db, _scen, payload, *a, **kw)

    def _spy_fp(_scen_payload, scheme_payload, *a, **kw):
        seen["fp"].append(scheme_payload)
        return _fp(_scen_payload, scheme_payload, *a, **kw)

    monkeypatch.setattr(_ir, "_exec_shape_of_scheme", _marked_shape)
    monkeypatch.setattr(_ir, "_template_env", _spy_env)
    monkeypatch.setattr(_ir, "consent_fingerprint_of", _spy_fp)
    await _manual_run(client, u2, tid, monkeypatch)     # 确认在打桩之前
    sub = await _inst(tid, _uid)
    assert sub.state == "idle", (
        f"{sub.state}/{sub.paused_reason}: {sub.last_error}")
    assert seen["env"] and all(p.get("_merged") for p in seen["env"]), seen["env"]
    assert seen["fp"] and all(p.get("_merged") for p in seen["fp"]), seen["fp"]


# ── 跨环境换用判定的单元面(同一道标签链、混拼、三个面的措辞、基础设施故障)──


def _xenv_step(name: str) -> dict:
    """只靠 `${auth.<条目>.*}` 引用点名身份的步骤(服务名不带条目行)。"""
    return {"kind": "step", "call": {"service": "xenv-svc", "method": "POST",
                                     "path": "/x"},
            "request": {"kind": "request", "body": {},
                        "headers": {"Authorization": f"${{auth.{name}.token}}"}}}


async def _default_env_id() -> int:
    """默认环境 id(条目的 env_id 非空,布景先确保默认环境存在)。"""
    from tests.helpers import seed_service_runtime

    return await seed_service_runtime("xenv-svc")


async def _xenv_scene(tag: str, identities: dict[str, int | str]) -> None:
    """环境与条目布景:新建一个 UAT 环境,``identities`` = 条目名 → 标签
    ("UAT" = 这个新环境)。"""
    async with db_module.SessionLocal() as s:
        s.add(Environment(name=f"UAT-{tag}", is_default=False))
        await s.flush()
        uat = (await s.execute(_sel(Environment.id).where(
            Environment.name == f"UAT-{tag}"))).scalar_one()
        for alias, env_id in identities.items():
            s.add(ServiceIdentity(
                alias_name=alias, base_service="xenv-svc",
                env_id=uat if env_id == "UAT" else env_id,
                ref_mode="username", ref_username=f"{tag}-{alias}"))
        await s.commit()


async def _cross_of(definition: dict, slot_map: dict[str, str],
                    template_env_id: int):
    """按模板环境 ``template_env_id`` 判一份换用表(与派发 / 确认 / 恢复
    同一函数)。"""
    from types import SimpleNamespace

    from app.services.env_chain import EnvChoice
    from app.services.integration_dispatch import cross_env_swap_of
    async with db_module.SessionLocal() as db:
        return await cross_env_swap_of(
            db, SimpleNamespace(project_id=None), definition, {}, slot_map,
            EnvChoice(template_env_id, "identity"))


async def test_cross_env_check_names_both_sides_of_the_swap(client):
    """换用后的环境 ≠ 模板环境 → ("cross_env", 「声明条目(环境) → 换用
    条目(环境)」);同环境(标签相同)不拦。"""
    dflt = await _default_env_id()
    await _xenv_scene("swxg", {"xenv-a": dflt, "xenv-b": "UAT"})
    hit = await _cross_of({"steps": [_xenv_step("xenv-a")]},
                          {"xenv-a": "xenv-b"}, dflt)
    assert hit is not None
    kind, detail = hit
    assert kind == "cross_env"
    assert "xenv-a(环境「" in detail
    assert "xenv-b(环境「UAT-swxg」)" in detail
    await _xenv_scene("swxg2", {"xenv-c": dflt, "xenv-d": dflt})
    assert await _cross_of({"steps": [_xenv_step("xenv-c")]},
                           {"xenv-c": "xenv-d"}, dflt) is None


async def test_cross_env_check_reports_mixed_final_identities(client):
    """换用后的身份自身分属多个环境(一个换到 UAT、另一个留在模板环境)
    —— ("mixed", …)。"""
    dflt = await _default_env_id()
    await _xenv_scene(
        "swxm", {"xenv-a": dflt, "xenv-c": dflt, "xenv-b": "UAT"})
    hit = await _cross_of(
        {"steps": [_xenv_step("xenv-a"), _xenv_step("xenv-c")]},
        {"xenv-a": "xenv-b"}, dflt)
    assert hit is not None and hit[0] == "mixed"
    assert "分属多个环境" in hit[1]


async def test_cross_env_message_differs_only_by_face(client):
    """三个面(派发 / 确认 / 恢复)同一份措辞,只换结尾的处置建议;混拼
    的那一种不带「业务地址仍按模板环境解析」的说明。"""
    from app.services.integration_dispatch import cross_env_swap_message

    detail = "A(环境「X」) → B(环境「Y」)"
    msgs = {face: cross_env_swap_message("cross_env", detail, face=face)
            for face in ("dispatch", "confirm", "resume")}
    head = ("绑定配置的换用跨环境:" + detail
            + "(账户与登录口跟换用后的条目走,业务请求地址仍按模板环境解析)"
            " —— 集成订阅暂不支持跨环境换用;")
    for face, msg in msgs.items():
        assert msg.startswith(head), face
    assert "订阅已暂停" in msgs["dispatch"]
    assert "订阅已暂停" not in msgs["confirm"]
    assert "再确认" in msgs["confirm"]
    assert "再恢复" in msgs["resume"]
    mixed = cross_env_swap_message(
        "mixed", "换用后的身份分属多个环境(…)", face="dispatch")
    assert "业务请求地址仍按模板环境解析" not in mixed
    assert mixed.startswith("绑定配置的换用跨环境:换用后的身份分属多个环境(…) ")


async def test_cross_env_check_leaves_infra_errors_to_the_caller(
        client, monkeypatch):
    """环境解析的基础设施故障不被判成「跨环境」:原样上抛,由调用方按
    各面口径收口(派发:本轮失败、订阅不暂停 —— 见订阅级用例)。"""
    from app.services import env_chain

    dflt = await _default_env_id()
    await _xenv_scene("swxi", {"xenv-a": dflt, "xenv-b": "UAT"})

    async def _boom(*a, **kw):
        raise RuntimeError("db down")

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _boom)
    with pytest.raises(RuntimeError, match="db down"):
        await _cross_of({"steps": [_xenv_step("xenv-a")]},
                        {"xenv-a": "xenv-b"}, dflt)


async def test_mixed_template_env_pauses_the_subscription(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """模板自身的身份条目分属多个环境(模板环境定不下来)是配置问题:
    暂停 precheck_config、错误点名混拼。此前模板环境查询的异常被一律
    吞成「无环境」继续跑(第十二份评审的分类表:最终环境混拼 →
    precheck_config)。"""
    from app.services import integration_runner as _ir
    from app.services.env_chain import EnvMixed

    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swmix", accounts=("jira-svc-uat",))

    async def _mixed(*a, **kw):
        raise EnvMixed({"jira-svc": 1, "jira-svc-uat": 2})

    monkeypatch.setattr(_ir, "_template_env", _mixed)
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state == "paused"
    assert sub.paused_reason == "precheck_config", sub.last_error
    assert sub.last_error.startswith("模板的身份条目分属多个环境")


async def test_mixed_template_env_pauses_even_without_a_swap(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """模板自身混拼、不带换用的订阅同样暂停(第十二份评审的分类表:环境
    混拼是配置问题 → precheck_config)。此前这类订阅的模板环境查询异常
    被吞成「无环境」继续跑 —— 确认面对它本就是 503,只可能是存量。"""
    from app.services import integration_runner as _ir
    from app.services.env_chain import EnvMixed

    u2, tid, uid2, _cfg = await _swap_scene(
        client, plate_mock, "swmx0", accounts=("jira-svc",))
    r, _p = await _subscribe_with(client, u2, tid, None)      # 不带执行配置
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).exec_config_id is None

    async def _mixed(*a, **kw):
        raise EnvMixed({"jira-svc": 1, "jira-svc-uat": 2})

    monkeypatch.setattr(_ir, "_template_env", _mixed)
    await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, uid2)
    assert sub.state == "paused"
    assert sub.paused_reason == "precheck_config", sub.last_error
    assert sub.last_error.startswith("模板的身份条目分属多个环境")


async def test_guard_infra_failure_fails_the_round_without_pausing(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽(consent_fixes 同款)
    """环境解析遇到基础设施故障:本轮失败、订阅不暂停(不判成跨环境、
    也不吞)。台账 §3.159 起派发段的环境解析有两处 —— 生效上下文解析器解
    一次换算后最终身份的环境(跨环境判定复用它,不再解第二遍),模板环境
    一次;这里让第一处放行、第二处故障。"""
    from app.models import Execution
    from app.services import env_chain, execution_context

    u2, tid, _uid = await _swap_subscription(
        client, plate_mock, "swginf", accounts=("jira-svc-uat",))
    _orig = env_chain.resolve_execution_tag
    calls = {"n": 0}

    async def _flaky(*a, **kw):
        # 第 1 次 = 解析器解最终身份的环境(放行);之后 = 模板环境查询
        calls["n"] += 1
        if calls["n"] >= 2:
            raise RuntimeError("db down")
        return await _orig(*a, **kw)

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _flaky)
    # 解析器按模块属性持有这个名字(spy 要落在那里才命中)
    monkeypatch.setattr(execution_context, "resolve_execution_tag", _flaky)
    r = await _manual_run(client, u2, tid, monkeypatch)
    sub = await _inst(tid, _uid)
    assert sub.state != "paused", (
        f"{sub.state}/{sub.paused_reason}: {sub.last_error}")
    assert calls["n"] >= 2
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, r["executionId"])
        assert ex.status == "failed"      # 本轮失败,没有往下装载 / 派发
