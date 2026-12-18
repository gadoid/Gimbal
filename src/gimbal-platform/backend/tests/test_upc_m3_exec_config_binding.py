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


async def _subscribe_with(client, h, tid: int, exec_config_id: int | None):
    """带执行配置绑定的确认流(与 SubscriptionDialog 同序):摘要 →
    改绑选值 → preview 重取指纹 → subscribe 提交(预览/确认同解析)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    conf = {**s["confirmation"], "execConfigId": exec_config_id}
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=h, json=conf)
    if pv.status_code != 200:
        # 绑定解析失败(预览与执行同一解析):直接把错误面交给断言
        return pv, {}
    p = pv.json()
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
    from app.services.exec_config import execution_projection, fingerprint_block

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
    assert fingerprint_block(a)["revision"] == 3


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
    r, _p = await _subscribe_with(client, u2, tid, cfg["id"])
    assert r.status_code == 200, r.text
    return u2, tid, uid2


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


# ── 跨环境换用守卫的单元面(同一道标签链、混拼、无标签兜底、基础设施故障)──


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


async def _guard(definition: dict, slot_map: dict[str, str]):
    from types import SimpleNamespace

    from app.services.integration_dispatch import (
        _assert_swap_stays_in_template_env,
    )
    async with db_module.SessionLocal() as db:
        return await _assert_swap_stays_in_template_env(
            db, SimpleNamespace(project_id=None), definition, {}, slot_map)


async def test_cross_env_guard_names_both_sides_of_the_swap(client):
    """守卫在换用后的环境 ≠ 模板环境时暂停 precheck_config,错误点名
    「声明条目(环境) → 换用条目(环境)」;同环境不拦。"""
    from app.services.integration_dispatch import ParseFailure

    dflt = await _default_env_id()
    await _xenv_scene("swxg", {"xenv-a": dflt, "xenv-b": "UAT"})
    definition = {"steps": [_xenv_step("xenv-a")]}
    with pytest.raises(ParseFailure) as ei:
        await _guard(definition, {"xenv-a": "xenv-b"})
    assert ei.value.run_status == "auth"
    assert ei.value.pause_reason == "precheck_config"
    assert "跨环境" in ei.value.error and "暂不支持" in ei.value.error
    assert "xenv-a(环境「" in ei.value.error
    assert "xenv-b(环境「UAT-swxg」)" in ei.value.error
    # 同环境的换用(标签相同)不拦
    await _xenv_scene("swxg2", {"xenv-c": dflt, "xenv-d": dflt})
    assert await _guard({"steps": [_xenv_step("xenv-c")]},
                        {"xenv-c": "xenv-d"}) is None


async def test_cross_env_guard_reports_mixed_final_identities(client):
    """换用后的身份自身分属多个环境(一个换到 UAT、另一个留在模板环境)
    —— 同样暂停 precheck_config,错误说明「分属多个环境」。"""
    from app.services.integration_dispatch import ParseFailure

    dflt = await _default_env_id()
    await _xenv_scene(
        "swxm", {"xenv-a": dflt, "xenv-c": dflt, "xenv-b": "UAT"})
    definition = {"steps": [_xenv_step("xenv-a"), _xenv_step("xenv-c")]}
    with pytest.raises(ParseFailure) as ei:
        await _guard(definition, {"xenv-a": "xenv-b"})
    assert ei.value.pause_reason == "precheck_config"
    assert "分属多个环境" in ei.value.error


async def test_cross_env_guard_pauses_on_a_mixed_template_with_a_swap(client):
    """模板自己的身份条目就分属多个环境(模板环境定不下来),又带着换用
    —— 无从确认换用后仍在模板环境:同样暂停 precheck_config,错误说明
    是模板的身份条目混拼。"""
    from app.services.integration_dispatch import ParseFailure

    dflt = await _default_env_id()
    await _xenv_scene("swxp", {"xenv-a": "UAT", "xenv-c": dflt,
                               "xenv-b": dflt})
    definition = {"steps": [_xenv_step("xenv-a"), _xenv_step("xenv-c")]}
    with pytest.raises(ParseFailure) as ei:
        await _guard(definition, {"xenv-a": "xenv-b"})
    assert ei.value.pause_reason == "precheck_config"
    assert ei.value.error.startswith("模板的身份条目分属多个环境")


async def test_cross_env_guard_fails_the_round_on_infra_errors(
        client, monkeypatch):
    """环境解析的基础设施故障不吞、也不暂停订阅:本轮失败(channel),
    下一轮可重试。"""
    from app.services import env_chain
    from app.services.integration_dispatch import ParseFailure

    dflt = await _default_env_id()
    await _xenv_scene("swxi", {"xenv-a": dflt, "xenv-b": "UAT"})

    async def _boom(*a, **kw):
        raise RuntimeError("db down")

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _boom)
    with pytest.raises(ParseFailure) as ei:
        await _guard({"steps": [_xenv_step("xenv-a")]},
                     {"xenv-a": "xenv-b"})
    assert ei.value.run_status == "channel"
    assert ei.value.pause_reason is None
    assert "db down" in ei.value.error
