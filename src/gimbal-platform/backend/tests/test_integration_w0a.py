"""W0a(个人侧方案 v1.4 §2):订阅知情同意 + 播种收口 + visibility 联动。

- ①收口:列表/详情/卡片 GET 无写入副作用;未订阅 run → 409;
  subscribe/退订幂等,重订须重新确认(指纹刷新);
- ③同意闸:owner 改 cron / 别名 base_url 变更 → 实例(订阅者与
  **owner 自有实例同受闸 —— AC-50 私有所有者自订阅覆盖**)
  paused/template_changed + 通知持有人;
  重新确认(再订阅)恢复;别名查询失败 → run=channel 收口,
  不翻 template_changed、不跳过比对(失败口径反例);
- ⑤联动:public→private → 非 owner 实例 paused/made_private + 通知,
  转回 public 不自动恢复;
- 未留指纹的存量/异常实例 → 按未确认处理(暂停待确认)。

派发面用例一律走 UPC 3B 活路径(认领 → 解析 → 收口):手动触发经
202 + 同步驱动任务体,定时领取经调度认领 ``claim_scheduled``;驱动面
与「零派发」事实断言见 tests/test_cleanup_s13_finish_semantics.py。
"""
from __future__ import annotations

import pytest  # noqa: E402
from app.core import db as db_module
from app.models import Service
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.permission import Notification
from app.models.user import User
from sqlalchemy import select

from tests.helpers import make_draft, mk_normal_template, register_and_login
from tests.integration_3b import drive_integration_job
from tests.test_cleanup_s13_finish_semantics import (
    arm_dispatch_counter as _arm_dispatch_counter,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    plate_mock,
)


async def _run_gate(client, h, tid: int, monkeypatch):
    """手动派发触发同意闸(UPC 3B 契约):202 受理 → 同步驱动任务体,
    解析闸在 worker 段收口(暂停/失败面与路由内联闸同口径)。"""
    from app.services import execution_queue as _eq
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202, r.text
    await drive_integration_job()
    return r


async def _subscribe(client, h, tid: int):
    """显式订阅 —— 摘要回带 confirmation DTO 与指纹,按 0071 契约提交
    (单次提交 DTO 与 expectedFingerprint,服务端按 DTO 重算)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    return await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=h, json={"confirmation": s["confirmation"],
                         "expectedFingerprint": s["fingerprint"]})



STEPS = [{
    "kind": "step", "description": "探活",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]


def _task_body(sid: str, **over) -> dict:
    # S1.3:公共模板引用公共副本(<原 id>-public;夹具建场景即发布)
    body = {"name": "W0a", "scenarioId": f"{sid}-public",
            "identityMode": "personal",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "visibility": "public"}
    body.update(over)
    return body


async def _mk_scenario(client, h, sid: str) -> None:
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft(sid, steps=STEPS))
    assert r.status_code in (200, 201), r.text
    from .inbound_fixtures import publish_scenario

    await publish_scenario(sid)


async def _mk_task(client, h, sid: str) -> int:
    # 切片 12(D6):公共模板走公共项目路径创建
    # (全局 POST visibility=public 已 422 指路)
    from tests.helpers import http_public_project_id

    pid = await http_public_project_id(client, h)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h, json=_task_body(sid))
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _user_id(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(User).where(
            User.username == username))).scalars().one().id


async def _inst(tpl_id: int, holder: int) -> IntegrationSubscription | None:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalar()


async def _notify_count(user_id: int, keyword: str) -> int:
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(select(Notification).where(
            Notification.user_id == user_id))).scalars().all()
        return sum(1 for n in rows if keyword in (n.title or "")
                   or keyword in (n.body or ""))


async def test_subscribe_flow_and_gate(client, monkeypatch):
    """收口 + 同意闸主链:409 → 摘要 → 订阅(指纹)→ owner 改 cron →
    template_changed 暂停+通知 → 再订阅恢复 → 退订删行。"""
    u1 = await register_and_login(client, "w0a_alice", "pw123456")
    u2 = await register_and_login(client, "w0a_bob", "pw123456")
    # AC-50 新模型:普通项目模板(成员订阅);公共模板直订已被拒
    tid = await mk_normal_template(client, u1, owner="w0a_alice",
                                   member="w0a_bob", sid="sc-w0a",
                                   steps=STEPS)
    uid2 = await _user_id("w0a_bob")

    # ①未订阅 run → 409;列表/卡片/详情 GET 不播种
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u2)
    assert r.status_code == 409 and "subscription_required" in r.text, r.text
    await client.get("/api/integration/tasks", headers=u2)
    await client.get(f"/api/integration/tasks/{tid}", headers=u2)
    await client.post("/api/integration/cards", headers=u2,
                      json={"ids": [f"fn:{tid}"]})
    assert await _inst(tid, uid2) is None

    # ③订阅摘要(结构信息)→ 订阅(指纹落底)
    r = await client.get(f"/api/integration/tasks/{tid}/subscription-summary",
                         headers=u2)
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["steps"] and view["steps"][0]["service"] == "svc"
    assert view["steps"][0]["readonly"] is True
    assert view["cron"] == "*/5 * * * *"
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    inst = await _inst(tid, uid2)
    assert inst is not None and inst.consent_fingerprint
    assert inst.consented_at is not None
    # 摘要指纹与实例指纹一致(同一投影)
    assert inst.consent_fingerprint == view["fingerprint"]

    # owner 改 cron → 订阅者下次执行被闸(template_changed + 通知);
    # 3B:202 受理后由任务体解析闸收口
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"triggerCron": "*/7 * * * *"})
    assert r.status_code == 200, r.text
    await _run_gate(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"
    assert await _notify_count(uid2, "重新确认") >= 1

    # owner 自有实例同受闸(AC-50 私有所有者自订阅覆盖):内容变更后
    # 照样 template_changed 暂停
    await _run_gate(client, u1, tid, monkeypatch)
    inst1 = await _inst(tid, await _user_id("w0a_alice"))
    assert inst1.state == "paused"
    assert inst1.paused_reason == "template_changed"
    # owner 重新确认(再订阅)恢复
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text
    inst1 = await _inst(tid, await _user_id("w0a_alice"))
    assert inst1.state == "idle" and inst1.paused_reason == ""

    # 重新确认 = 再订阅:刷新指纹并恢复调度
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    inst = await _inst(tid, uid2)
    assert inst.state == "idle" and inst.paused_reason == ""

    # 退订(P-3)删行;重订幂等重建(重新确认)
    r = await client.delete(f"/api/integration/tasks/{tid}/subscription",
                            headers=u2)
    assert r.status_code == 204, r.text
    assert await _inst(tid, uid2) is None
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).consent_fingerprint


async def test_base_url_change_triggers_template_changed(client, monkeypatch):
    """G-F:部署地址变更 → 指纹翻转 → 订阅者实例待确认(authz M2a S6:
    地址只来自部署表,别名 base_url 已删)。"""
    u1 = await register_and_login(client, "w0a_c", "pw123456")
    u2 = await register_and_login(client, "w0a_d", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_c",
                                   member="w0a_d", sid="sc-w0b",
                                   steps=STEPS)
    uid2 = await _user_id("w0a_d")

    from .helpers import seed_deployment
    async with db_module.SessionLocal() as db:
        db.add(Service(name="svc", system="svc", kind="plate"))
        await seed_deployment(db, "svc", "http://host-a")
        await db.commit()

    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    fp0 = (await _inst(tid, uid2)).consent_fingerprint

    # 部署地址指向别的主机(G-F 向量)→ 下次执行前被闸(3B:任务体闸)
    async with db_module.SessionLocal() as db:
        await seed_deployment(db, "svc", "http://evil-host")
        await db.commit()
    await _run_gate(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"
    assert inst.consent_fingerprint == fp0   # 未确认前不刷新


async def test_alias_query_failure_is_channel_not_consent(client, monkeypatch):
    """失败口径反例:别名查询失败 → run=channel 普通失败收口,
    不翻 template_changed、不跳过比对(实例未 paused)。"""
    from app.services import integration_runner as ir

    u1 = await register_and_login(client, "w0a_e", "pw123456")
    u2 = await register_and_login(client, "w0a_f", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_e",
                                   member="w0a_f", sid="sc-w0c",
                                   steps=STEPS)
    uid2 = await _user_id("w0a_f")
    await _subscribe(client, u2, tid)

    async def _boom(db, payload):
        raise RuntimeError("alias db down")

    monkeypatch.setattr(ir, "_alias_urls_of", _boom)
    await _run_gate(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.paused_reason != "template_changed"   # 不是同意闸
    assert inst.run_status == "channel"
    assert "服务地址解析失败" in (inst.last_error or "")
    assert inst.state != "paused"   # 普通失败不暂停


async def test_visibility_private_pauses_subscribers(client):
    """W0a⑤(G-C):public→private → 非 owner 实例暂停+通知,转回
    public 不自动恢复;owner 实例不受影响。"""
    u1 = await register_and_login(client, "w0a_g", "pw123456")
    u2 = await register_and_login(client, "w0a_h", "pw123456")
    await _mk_scenario(client, u1, "sc-w0d")
    tid = await _mk_task(client, u1, "sc-w0d")
    uid1 = await _user_id("w0a_g")
    uid2 = await _user_id("w0a_h")
    # 公共模板自 AC-50 起无订阅面 —— 联动暂停机制以 legacy 行直插模拟
    async with db_module.SessionLocal() as db:
        db.add(IntegrationSubscription(
            template_id=tid, holder_id=uid2, state="idle", enabled=True))
        await db.commit()

    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"visibility": "private"})
    assert r.status_code == 200, r.text
    inst2 = await _inst(tid, uid2)
    assert inst2.state == "paused" and inst2.paused_reason == "made_private"
    assert await _notify_count(uid2, "私有") >= 1
    inst1 = await _inst(tid, uid1)
    assert inst1.state != "paused"

    # 转回 public:不自动恢复(需订阅者重新确认)
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"visibility": "public"})
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).state == "paused"
    # 转回 public 后重订阅:新模型下公共模板无订阅面(409,须复制)
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_subscribe_forbidden"


async def test_unstamped_instance_treated_as_unconfirmed(client):
    """未留指纹的实例(存量残留/异常路径)→ 按未确认处理:暂停待确认。"""
    u1 = await register_and_login(client, "w0a_i", "pw123456")
    u2 = await register_and_login(client, "w0a_j", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_i",
                                   member="w0a_j", sid="sc-w0e",
                                   steps=STEPS)
    uid2 = await _user_id("w0a_j")

    # 直插无指纹实例(模拟清理遗漏的存量行)
    async with db_module.SessionLocal() as db:
        db.add(IntegrationSubscription(
            template_id=tid, holder_id=uid2, state="idle", enabled=True))
        await db.commit()

    # 0071:手动触发与调度认领同律要求指纹非空 —— 未确认行不执行,
    # 返回 409 引导确认;行保持 idle(不改判、不暂停:确认面是唯一
    # 写指纹的入口,未确认不是失败态)
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u2)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "subscription_required"
    inst = await _inst(tid, uid2)
    assert inst.state == "idle" and inst.paused_reason == ""



async def test_scheme_delete_recreate_same_content_reconfirms(
        client, monkeypatch):
    """AC-50(复核 P1):删默认方案、以**相同业务 ID、名称、revision 和
    内容**在同一场景重建(设计 §22 验收矩阵指定向量)—— 内容七要素
    全同,但不可变 scheme_uid 换代 → 订阅指纹翻转 → 派发前暂停
    (template_changed,零派发)。覆盖私有所有者自订阅(本腿)与普通
    项目其他成员订阅(u2 腿);再订阅恢复(新身份知情)。"""
    u1 = await register_and_login(client, "w0a_g", "pw123456")
    u2 = await register_and_login(client, "w0a_h", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_g",
                                   member="w0a_h", sid="sc-w0d",
                                   steps=STEPS)
    uid1 = await _user_id("w0a_g")
    uid2 = await _user_id("w0a_h")
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    fp0 = (await _inst(tid, uid2)).consent_fingerprint

    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as s:
        from app.models.integration_task import IntegrationTask as _IT
        _scen_id = (await s.get(_IT, tid)).scenario_id   # 任务挂发布副本场景
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == _scen_id,
            ComposerRunScheme.is_default == True))).scalar_one()
        old_uid = row.scheme_uid
        # 设计指定向量:同业务 ID(scheme_id)、同名称、同 revision、
        # 同内容(绑定/数据集/组合位全同)—— 唯一约束随删行释放,重建
        # 行占回同一业务 ID,仅 uid 换代
        old = {"scheme_id": row.scheme_id,
               "scenario_id": row.scenario_id,
               "project_id": row.project_id, "name": row.name,
               "is_default": True, "payload": dict(row.payload or {}),
               "account_combo_id": row.account_combo_id,
               "repair_status": "ready", "revision": row.revision}
        await s.delete(row)
        await s.flush()
        clone = ComposerRunScheme(**old)
        s.add(clone)
        await s.commit()
        new_uid = clone.scheme_uid
    assert str(clone.scheme_id) == str(old["scheme_id"]), \
        "重建必须占回同一业务 ID(设计指定向量)"
    assert str(new_uid) != str(old_uid), "重建必须换代 uid(AC-50 前提)"

    # 成员订阅腿(普通项目其他成员):零派发暂停(3B:任务体闸)
    await _run_gate(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"
    assert inst.consent_fingerprint == fp0     # 未确认前不刷新

    # 私有所有者自订阅腿(AC-50 指定覆盖):owner 实例同样暂停
    await _run_gate(client, u1, tid, monkeypatch)
    inst1 = await _inst(tid, uid1)
    assert inst1.state == "paused"
    assert inst1.paused_reason == "template_changed"

    # 重新确认 = 再订阅:新身份被知情,恢复调度(两腿各恢复)
    for h, u_ in ((u2, uid2), (u1, uid1)):
        r = await _subscribe(client, h, tid)
        assert r.status_code == 200, r.text
        inst = await _inst(tid, u_)
        assert inst.state == "idle" and inst.paused_reason == ""


async def test_scheme_recreate_pauses_private_owner_self_subscription(
        client, monkeypatch):
    """AC-50 私有所有者自订阅腿:私有模板(引用本人私有场景),删默认
    方案以同业务 ID 同内容重建 → owner 自有实例派发前暂停
    (template_changed;此前 owner 豁免的旧口径与验收矩阵冲突,已收口)。"""
    u1 = await register_and_login(client, "w0a_i", "pw123456")
    await _mk_scenario(client, u1, "sc-w0e")
    r = await client.post("/api/integration/tasks", headers=u1,
                          json=_task_body("sc-w0e", visibility="private",
                                          scenarioId="sc-w0e",
                                          identityMode="personal"))
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    uid1 = await _user_id("w0a_i")

    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-w0e",
            ComposerRunScheme.is_default == True))).scalar_one()
        old = {"scheme_id": row.scheme_id,
               "scenario_id": row.scenario_id,
               "project_id": row.project_id, "name": row.name,
               "is_default": True, "payload": dict(row.payload or {}),
               "account_combo_id": row.account_combo_id,
               "repair_status": "ready", "revision": row.revision}
        await s.delete(row)
        await s.flush()
        s.add(ComposerRunScheme(**old))
        await s.commit()

    await _run_gate(client, u1, tid, monkeypatch)
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"


async def test_public_template_direct_subscribe_rejected(client):
    """AC-50(复核 P1):公共模板直接订阅/调度拒绝 —— 订阅走「复制、
    映射并确认」后的本域模板;公共模板上成员零实例零派发;属主重
    确认不受闸。"""
    u1 = await register_and_login(client, "w0a_k", "pw123456")
    u2 = await register_and_login(client, "w0a_l", "pw123456")
    await _mk_scenario(client, u1, "sc-w0f")
    tid = await _mk_task(client, u1, "sc-w0f")   # visibility=public 模板
    uid2 = await _user_id("w0a_l")
    from tests.helpers import default_space_id, http_public_project_id

    ppid = await http_public_project_id(client, u2)

    # 可见但不可订阅(详情走项目路径;全局 GET /integration/tasks/{id}
    # 已退役)
    r = await client.get(f"/api/projects/{ppid}/integration-tasks/{tid}",
                         headers=u2)
    assert r.status_code == 200, r.text
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u2, json={
                              "confirmation": s["confirmation"],
                              "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_subscribe_forbidden"
    assert await _inst(tid, uid2) is None
    # 直接 run → 409(AC-50 终裁:公共模板直调先于订阅闸拒绝)
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u2)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_dispatch_forbidden"
    assert await _inst(tid, uid2) is None
    # 属主自订阅**统一拒**(复核 P2:属主新建自订阅只会被运行闸暂停
    # 成 public_template 死循环;公共模板 = 纯目录面,执行走复制)
    s1 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": s1["confirmation"],
                              "expectedFingerprint": s1["fingerprint"]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_subscribe_forbidden"

    # 正路:复制场景(fork)→ 建本域模板 → 订阅(复制、映射并确认)
    # (切片 12:复制走项目路径,目标 = 本人默认私有空间)
    async with db_module.SessionLocal() as db:
        space_id = await default_space_id(db, uid2)
    copy_sid = (await client.post(
        f"/api/projects/{ppid}/scenarios/sc-w0f-public/copy", headers=u2,
        json={"targetProjectId": space_id})
    ).json()["meta"]["scenarioId"]
    r = await client.post("/api/integration/tasks", headers=u2, json={
        "name": "fork 模板", "scenarioId": copy_sid,
        "identityMode": "personal", "triggerCron": "*/5 * * * *",
        "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    tid2 = r.json()["id"]
    s2 = (await client.get(
        f"/api/integration/tasks/{tid2}/subscription-summary",
        headers=u2)).json()
    r = await client.post(f"/api/integration/tasks/{tid2}/subscribe",
                          headers=u2, json={
                              "confirmation": s2["confirmation"],
                              "expectedFingerprint": s2["fingerprint"]})
    assert r.status_code == 200, r.text
    inst2 = await _inst(tid2, uid2)
    assert inst2 is not None and inst2.consent_fingerprint


async def test_public_template_direct_dispatch_forbidden_owner_too(
        client, monkeypatch):
    """AC-50 终裁验收(复核 P1):公共模板对**属主和非属主**都禁止直接
    调度 —— 手动触发 409(属主也不例外);定时领取(调度认领)在
    运行闸暂停 public_template;**外部派发次数为零**(握手计数 + 执行
    从未签发,复核 P2:Execution 行不是外呼事实)。
    执行走复制后的本域模板。"""
    calls = _arm_dispatch_counter(monkeypatch)
    u1 = await register_and_login(client, "w0a_m", "pw123456")
    u2 = await register_and_login(client, "w0a_n", "pw123456")
    await _mk_scenario(client, u1, "sc-w0g")
    tid = await _mk_task(client, u1, "sc-w0g")     # visibility=public 模板
    uid1 = await _user_id("w0a_m")

    # 手动触发:属主与非属主都 409(零派发)
    for h, tag in ((u1, "属主"), (u2, "非属主")):
        r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
        assert r.status_code == 409, f"{tag}: {r.text}"
        assert r.json()["detail"]["code"] == "public_template_dispatch_forbidden"
    assert calls["n"] == 0, "公共模板手动触发不得触达外呼通道"

    # 定时领取(调度认领路径):属主自有实例 → 运行闸暂停,零派发。
    # 活路径:调度认领(到期筛选 → 认领事务建 Execution 与任务)→ 任务体
    # 解析段 parse_execution_context 的成员/可见性闸抛
    # ParseFailure(public_template)→ 终态事务收口 —— 握手从未发生,
    # 执行从未签发(launch_id 空 = POST 从未发出)即 paused/public_template
    from app.services import integration_runner as ir

    from tests.test_cleanup_s13_finish_semantics import (
        assert_paused_before_dispatch,
        claim_due,
        no_workers,
    )
    no_workers(monkeypatch)
    async with db_module.SessionLocal() as s:
        sub = await ir.get_subscription(s, tid, uid1)
        assert sub is not None, "属主订阅由确认面落行"
        sub_id = sub.id
    ex_id = await claim_due(sub_id)
    await drive_integration_job()
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "public_template"
    assert calls["n"] == 0, "公共模板定时领取不得触达外呼通道"
    await assert_paused_before_dispatch(ex_id)


async def test_blocked_scheme_pauses_subscription_until_reconfirm(
        client, monkeypatch):
    """AC-50 终裁验收(复核 P1):调度遇 blocked 立即暂停订阅
    (scheme_blocked,零派发,手动触发与定时领取同口径);修复后须
    重新确认 —— resume 409 引导,再订阅(闸核对 ready)恢复派发。
    零派发断言数真实外呼通道(握手计数 + 执行从未签发,复核 P2)。"""
    calls = _arm_dispatch_counter(monkeypatch)

    u1 = await register_and_login(client, "w0a_o", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_o",
                                   member="w0a_o", sid="sc-w0h",
                                   steps=STEPS)
    uid1 = await _user_id("w0a_o")
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text

    # 订阅后源方案被显式处置置 blocked(Ready→Blocked 状态机边)
    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as s:
        drow = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-w0h",
            ComposerRunScheme.is_default == True))).scalar_one()
        blocked_id = drow.scheme_id
    from app.services import scheme_repair

    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == blocked_id))).scalar_one()
        await scheme_repair.mark_blocked(
            s, row, reason="combo_missing", action="import.blocked",
            actor_id=uid1, actor_name="w0a_o")
        await s.commit()

    # 手动触发 → 立即暂停,零派发(3B:任务体闸)
    await _run_gate(client, u1, tid, monkeypatch)
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "scheme_blocked"

    # 复核 P1:强制暂停原因不得被手动暂停改写 —— 已暂停(scheme_blocked)
    # 再调手动暂停,原因保持 scheme_blocked(否则修复后原因已是
    # manual,普通恢复即可回 idle,绕过重新确认)
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/pause", headers=u1)
    assert r.status_code == 200, r.text
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "scheme_blocked", "手动暂停不得覆盖强制暂停原因"

    # 定时领取同口径:回 idle 并到期后再认领,仍被闸暂停(活路径:调度
    # 认领 → 解析段 blocked 闸抛 ParseFailure(scheme_blocked)→ 终态
    # 事务收口;握手零次、新执行从未签发)
    from tests.test_cleanup_s13_finish_semantics import (
        assert_paused_before_dispatch,
        claim_due,
        make_due,
    )
    sub_id = (await _inst(tid, uid1)).id
    await make_due(sub_id)
    ex_id = await claim_due(sub_id)
    await drive_integration_job()
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "scheme_blocked"
    assert calls["n"] == 0, "blocked 方案两条触发路径均不得触达外呼通道"
    await assert_paused_before_dispatch(ex_id)

    # 修复前 resume → 409 引导重新确认(scheme_blocked ∉ _RESUMABLE)
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u1)
    assert r.status_code == 409 and "resume_not_allowed" in r.text, r.text

    # 修复(rebind 同区组合走 confirm_no_combo 语义;此处以服务层
    # mark 修复态 ready 模拟修复完成)→ 重新确认订阅 → 恢复派发资格
    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == blocked_id))).scalar_one()
        await scheme_repair.confirm_no_combo(
            s, row, user=type("U", (), {"id": uid1})(),
            reason="测试修复", expected_revision=row.revision)
        await s.commit()
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid1)).state == "idle"


async def test_fingerprint_target_project_change_requires_reconfirm(
        client, monkeypatch):
    """§11.5(复核 P1):确认指纹包含**实际目标项目**(id + 不可复用
    project_uid)—— 同 Scheme UID 的目标迁移(场景+方案行+模板行迁往
    另一普通项目,uid/修订/内容都不变)旧订阅派发即暂停、旧预览指纹
    再确认 409;补齐指纹重新确认后才可恢复。"""
    from app.models.composer_run_scheme import ComposerRunScheme
    from app.models.composer_scenario import ComposerScenario
    from app.models.project import Project
    from sqlalchemy import text as sa_text

    from tests.helpers import mk_normal_project

    u1 = await register_and_login(client, "w0a_p", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_p",
                                   member="w0a_p", sid="sc-w0i", steps=STEPS)
    uid1 = await _user_id("w0a_p")
    old_summary = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    fp_old = old_summary["fingerprint"]
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text

    # 目标迁移(无独立端点,按行模拟):场景 + 方案行 + 模板行整体迁往
    # 另一普通项目 —— Scheme 行原样随迁(与「删除重建换 UID」相对的
    # 迁移语义);复合 FK 可延迟,同事务 DEFER 后迁父行再随迁子行
    pid_b = await mk_normal_project("np-w0i-b", {"w0a_p": "admin"})
    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-w0i",
            ComposerRunScheme.is_default == True))).scalar_one()
        ident_before = (row.scheme_uid, row.revision, dict(row.payload))
        proj_b = await s.get(Project, pid_b)
        assert proj_b is not None and proj_b.project_uid
        scen = (await s.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-w0i"))).scalar_one()
        from app.models.integration_task import IntegrationTask
        tpl = await s.get(IntegrationTask, tid)
        await s.execute(
            sa_text("SET CONSTRAINTS fk_scheme_scenario_zone DEFERRED"))
        scen.project_id = pid_b
        for sch in (await s.execute(select(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == "sc-w0i"))).scalars().all():
            sch.project_id = pid_b
        tpl.project_id = pid_b
        await s.commit()
        s.expire_all()
        row2 = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-w0i",
            ComposerRunScheme.is_default == True))).scalar_one()
        assert (row2.scheme_uid, row2.revision, dict(row2.payload)) == \
            ident_before, "迁移不改 Scheme 身份/修订/内容"

    # 旧订阅派发 → 目标指纹不符 → 暂停 template_changed(须重新确认;
    # 3B:任务体闸)
    await _run_gate(client, u1, tid, monkeypatch)
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"

    # 旧预览指纹再确认 → 409(事务内重算不一致,保持原状态)
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": old_summary["confirmation"],
                              "expectedFingerprint": fp_old})
    assert r.status_code == 409, r.text

    # 新指纹重新确认 → 恢复派发资格
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid1)).state == "idle"


async def test_fingerprint_scheme_revision_bump_requires_reconfirm(
        client, monkeypatch):
    """§11.5(复核 P1):确认指纹包含**实际 Scheme 修订** —— 内容逐字
    相同、仅修订推进(+1)同样触发重确认:旧订阅派发即暂停、旧预览
    指纹再确认 409;新指纹重新确认后恢复。"""
    from app.models.composer_run_scheme import ComposerRunScheme
    from app.services import scheme_store

    u1 = await register_and_login(client, "w0a_q", "pw123456")
    tid = await mk_normal_template(client, u1, owner="w0a_q",
                                   member="w0a_q", sid="sc-w0j", steps=STEPS)
    uid1 = await _user_id("w0a_q")
    old_summary = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    fp_old = old_summary["fingerprint"]
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text

    # 修订推进而不改内容:同 payload 重存(内容投影逐字节相同,
    # revision +1 是唯一变化 —— 指纹必须感知,否则重排/修复命令
    # 无从触发重确认)
    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-w0j",
            ComposerRunScheme.is_default == True))).scalar_one()
        uid_before, rev_before, payload_before = (
            row.scheme_uid, row.revision, dict(row.payload))
        sid_before = row.scheme_id   # commit 后行过期,先取业务 ID
        await scheme_store.update_scheme(
            s, "sc-w0j", sid_before, name=None, payload=payload_before)
        await s.commit()
        s.expire_all()
        row2 = (await s.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == sid_before))).scalar_one()
        assert row2.revision == rev_before + 1
        assert row2.scheme_uid == uid_before
        assert row2.payload == payload_before, "内容不变,仅修订推进"

    # 旧订阅派发 → 指纹不符(schemeRevision)→ 暂停 template_changed
    # (3B:任务体闸)
    await _run_gate(client, u1, tid, monkeypatch)
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"

    # 旧预览指纹再确认 → 409(事务内重算不一致)
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": old_summary["confirmation"],
                              "expectedFingerprint": fp_old})
    assert r.status_code == 409, r.text

    # 新指纹重新确认 → 恢复派发资格
    r = await _subscribe(client, u1, tid)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid1)).state == "idle"


async def test_template_target_same_zone_enforced(client, monkeypatch):
    """§11.5(复核 P1):模板与实际执行目标**同区** —— 三面收口。

    创建:普通项目场景省略 projectId → 422(模板不得落默认私有空间
    与目标分叉);显式指定同区 projectId → 201。确认:存量分叉行
    (模板行直移私有空间模拟)再订阅 → 409 target_zone_mismatch。
    派发(活路径:调度认领 / 手动启动 → 解析段 → 终态事务):持有人
    被移出目标场景所在项目 → 派发闸拦截暂停 made_private,零新增外呼
    (移出前同区正向腿先证明闸不误伤:各闸全过、真实握手恰一次)。"""
    from app.models.composer_scenario import ComposerScenario
    from app.models.project import ProjectMember
    from app.services import integration_runner as ir
    from app.services.project_space import get_default_private_project
    from sqlalchemy import delete as sa_delete

    from tests.helpers import add_project_admin, mk_normal_project, seed_service_runtime
    from tests.test_cleanup_s13_finish_semantics import (
        assert_paused_before_dispatch,
        claim_due,
        fake_executor,
        finished_pass,
        make_due,
    )
    from tests.test_upc_m3_dispatch_3b import _claim_manual

    calls = _arm_dispatch_counter(monkeypatch)
    await seed_service_runtime("svc")
    u1 = await register_and_login(client, "w0a_r", "pw123456")
    uid1 = await _user_id("w0a_r")
    await register_and_login(client, "w0a_s", "pw123456")
    pid = await mk_normal_project("np-sz", {"w0a_r": "admin",
                                            "w0a_s": "member"})
    # 切片 12(D6):项目内场景走项目路径创建(?projectId= 已退役)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=u1,
                          json=make_draft("sc-sz", steps=STEPS,
                                          plate={"svc": "1.0#1"}))
    assert r.status_code in (200, 201), r.text

    # ── 创建面:普通项目场景 + 缺省 projectId → 422(同区闸;
    # 全局缺省只接受本人默认私有空间的场景)
    r = await client.post("/api/integration/tasks", headers=u1, json={
        "name": "SZ", "scenarioId": "sc-sz", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
        "visibility": "private"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "scenario_not_in_project"

    # 显式指定同区 projectId → 创建成功(切片 12:走项目路径;
    # 全局 body.projectId 已 422 指路)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=u1, json={
        "name": "SZ", "scenarioId": "sc-sz", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
        "visibility": "private"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    # ── 确认面:存量分叉行(模板行直移注册者私有空间,模拟旧数据
    # 的「私有模板 + 普通项目目标」)再订阅 → 409
    async with db_module.SessionLocal() as s:
        space_id = (await get_default_private_project(s, uid1)).id
        tpl = await s.get(IntegrationTask, tid)
        tpl.project_id = space_id
        await s.commit()
    stale_summary = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": stale_summary["confirmation"],
                              "expectedFingerprint": "stale"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "target_zone_mismatch"

    # ── 派发面(正向对照):模板归回目标项目(同区)+ 指纹重确认 →
    # 同区闸/目标执行权复核/指纹/working 各闸全过,真实外呼执行(plate
    # convert 透传 + 假执行器握手 200、run.finished 全绿;STEPS 无凭证
    # 需求,跑完回 idle —— 证明同区闸不误伤合法派发,握手计数 +1 也
    # 证明后续各腿的「零派发」断言量的是真外呼)
    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, tid)
        tpl.project_id = pid
        scen = (await s.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-sz"))).scalar_one()
        inst = (await s.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid,
            IntegrationSubscription.holder_id == uid1))).scalars().one()
        inst_id = inst.id
        await ir.refresh_consent_fingerprint(s, tpl, scen, inst)
        await s.commit()
    await fake_executor(monkeypatch, finished_pass())
    await make_due(inst_id)
    await claim_due(inst_id)
    await drive_integration_job()
    inst = await _inst(tid, uid1)
    assert inst.state == "idle" and inst.paused_reason == "", \
        "同区闸不得误伤模板与目标同项目的订阅(不得在闸面暂停)"
    assert inst.run_status == "ok"            # 越过各闸,执行跑完
    assert calls["n"] == 1, "正向对照应恰好外呼一次"

    # ── 派发面(复核 P1 终裁):存量跨区分叉行 + 两边均有权 + **指纹
    # 已匹配**(直移模板行出目标项目后同会话重确认)→ 派发前独立
    # 同区核对 → 暂停,零派发(不因成员资格或指纹匹配豁免)
    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, tid)
        tpl.project_id = space_id
        scen = (await s.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-sz"))).scalar_one()
        inst = (await s.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid,
            IntegrationSubscription.holder_id == uid1))).scalars().one()
        await ir.refresh_consent_fingerprint(s, tpl, scen, inst)
        await s.commit()
    await make_due(inst_id)
    ex_id = await claim_due(inst_id)
    await drive_integration_job()
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "made_private", \
        "跨区分叉行即使两边均有权、指纹匹配也必须被同区核对拦下"
    assert calls["n"] == 1, "跨区分叉行不得触达外呼通道"
    await assert_paused_before_dispatch(ex_id)

    # 持有人被移出目标场景所在项目(同事务补守夜人满足 §20 admin
    # 不变量)→ 撤权腿保持:派发闸再次拦截,零派发。订阅已暂停,走
    # 手动启动(claim_manual 的 CAS 是 state <> running;调度认领只取
    # idle),任务体解析段的派发闸照拦(模板仍落在私有空间:解析段
    # 闸序 = 成员门 → 同区核对 → 目标执行权复核,同区核对先命中,
    # 与撤权复核同为 made_private)
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == uid1))
        await add_project_admin(s, pid)
        await s.commit()
    ex_id = await _claim_manual(inst_id)
    await drive_integration_job()
    inst = await _inst(tid, uid1)
    assert inst.state == "paused"
    assert inst.paused_reason == "made_private", \
        "被移出目标项目后派发必须被拦下"
    assert calls["n"] == 1, "撤权/跨区两腿均不得触达外呼通道"
    await assert_paused_before_dispatch(ex_id)
