"""W0b(个人侧方案 v1.4 §2):④消费面字段(authAliases /
missingCredentials / subscribed,任务行与卡片) + ⑥订阅者自管
(pause/resume,paused/manual;复活钩子不覆盖 manual)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from sqlalchemy import select
from sqlalchemy import update as sa_update

from tests.helpers import make_draft, register_and_login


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



AUTH_STEPS = [{
    "kind": "step", "description": "拉取",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x",
             "headers": {"Authorization": "${auth.gitlab.token}"}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]


async def _user_id(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(User).where(
            User.username == username))).scalars().one().id


async def _inst(tpl_id: int, holder: int) -> IntegrationSubscription | None:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalar()


async def _mk_task(client, h, sid: str, *, owner: str,
                   members: list[str], **over) -> int:
    """AC-50 新模型:普通项目模板(属主 = 项目 admin;members = 成员,
    成员可见可订阅)。公共模板直订已拒(AC-50)。"""
    from tests.helpers import mk_normal_project

    pid = await mk_normal_project(
        f"np-{sid}", {owner: "admin",
                      **{m: "member" for m in members}})
    # 切片 12(D6):项目内场景/模板走项目路径(?projectId= 与
    # body.projectId 全局面已退役 422 指路)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, steps=AUTH_STEPS))
    assert r.status_code in (200, 201), r.text
    body = {"name": "W0b", "scenarioId": sid, "identityMode": "personal",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest"}
    body.update(over)
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _task_pid(tid: int) -> int:
    """模板行所属项目(切片 12:详情走项目路径,pid = 行归属)。"""
    async with db_module.SessionLocal() as db:
        return (await db.get(IntegrationTask, tid)).project_id


async def _item(client, h, tid: int) -> dict:
    r = await client.get("/api/integration/tasks", headers=h)
    assert r.status_code == 200, r.text
    return next(t for t in r.json()["items"] if t["id"] == tid)


async def test_consumer_fields_lifecycle(client):
    """④:未订阅 authAliases 可见 / 订阅后 subscribed+missing /
    补凭证后 missing 清空。"""
    u1 = await register_and_login(client, "w0b_a", "pw123456")
    u2 = await register_and_login(client, "w0b_b", "pw123456")
    tid = await _mk_task(client, u1, "sc-w0b1", owner="w0b_a",
                         members=["w0b_b"])
    uid2 = await _user_id("w0b_b")

    item = await _item(client, u2, tid)
    assert item["authAliases"] == ["gitlab"]
    assert item["subscribed"] is False
    assert item["instance"] is None

    # 本人池通道:显式 personal(普通项目模板缺省 = 项目池,S8 模板缺省)
    _sm = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    # 0071:凭证来源是七项确认输入之一 —— 编辑后带 DTO 重取摘要
    # (POST preview),提交时回带该次指纹;沿用未编辑摘要的指纹会
    # consent_stale(确认的必须是看到的那份)
    _conf = dict(_sm["confirmation"], credentialSource="personal")
    _pv = (await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u2, json=_conf)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u2,
                          json={"confirmation": _conf,
                                "expectedFingerprint": _pv["fingerprint"]})
    assert r.status_code == 200, r.text
    item = await _item(client, u2, tid)
    assert item["subscribed"] is True
    assert item["instance"]["missingCredentials"] == ["gitlab"]

    from .conftest import seed_identity_fixture
    async with db_module.SessionLocal() as db:
        # 四件套:条目 gitlab + 订阅者本人池账户 → missing 清空
        await seed_identity_fixture(
            db, alias="gitlab", username="u", password="p",
            service="svc", owner_id=uid2)
        await db.commit()
    r = await client.get(
        f"/api/projects/{await _task_pid(tid)}/integration-tasks/{tid}",
        headers=u2)
    assert r.status_code == 200, r.text
    assert r.json()["instance"]["missingCredentials"] == []

async def test_cards_carry_consumer_fields(client):
    """④:卡片出参带 authAliases / missingCredentials(W3 凭证引导)。"""
    u1 = await register_and_login(client, "w0b_d", "pw123456")
    u2 = await register_and_login(client, "w0b_e", "pw123456")
    tid = await _mk_task(client, u1, "sc-w0b3", owner="w0b_d",
                         members=["w0b_e"])
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    r = await client.post("/api/integration/cards", headers=u2,
                          json={"ids": [f"fn:{tid}"]})
    assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["authAliases"] == ["gitlab"]
    assert item["missingCredentials"] == ["gitlab"]


async def test_pause_resume_and_revive_scope(client, monkeypatch):
    """⑥:自暂停 manual / 复活钩子不覆盖 manual / resume 仅 manual
    可恢复(template_changed → 409 引导重新订阅)/ 未订阅 404。"""
    from app.services import integration_runner as ir

    u1 = await register_and_login(client, "w0b_f", "pw123456")
    u2 = await register_and_login(client, "w0b_g", "pw123456")
    u3 = await register_and_login(client, "w0b_h", "pw123456")
    tid = await _mk_task(client, u1, "sc-w0b4", owner="w0b_f",
                         members=["w0b_g", "w0b_h"])
    uid2 = await _user_id("w0b_g")
    await _subscribe(client, u2, tid)

    # 未订阅者自管 → 404
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/pause", headers=u3)
    assert r.status_code == 404, r.text

    # 自暂停 → paused/manual;陈旧运行错误随暂停清空(不当暂停说明
    # 展示,评审 2026-11-05 收敛检查);凭证复活钩子不覆盖 manual
    stale = await _inst(tid, uid2)
    async with db_module.SessionLocal() as db:
        await db.execute(sa_update(IntegrationSubscription).where(
            IntegrationSubscription.id == stale.id).values(
                last_error="上一轮运行失败:boom"))
        await db.commit()
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/pause", headers=u2)
    assert r.status_code == 200, r.text
    inst = await _inst(tid, uid2)
    assert inst.state == "paused" and inst.paused_reason == "manual"
    assert inst.last_error == ""
    await ir.revive_paused_instances(user_id=uid2)
    inst = await _inst(tid, uid2)
    assert inst.paused_reason == "manual"

    # resume 恢复;idle 再 resume 幂等
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).state == "idle"
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 200, r.text

    # template_changed 暂停不能 resume(引导重新订阅确认;3B:任务体闸)
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"triggerCron": "*/7 * * * *"})
    assert r.status_code == 200, r.text
    from app.services import execution_queue as _eq

    from tests.integration_3b import drive_integration_job
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u2)
    assert r.status_code == 202, r.text
    await drive_integration_job()
    assert (await _inst(tid, uid2)).paused_reason == "template_changed"
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 409 and "resume_not_allowed" in r.text, r.text
    # 重新订阅确认后再自管一轮
    r = await _subscribe(client, u2, tid)
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).state == "idle"


async def test_fail_streak_auto_pause_and_resume(client):
    """W4:连续失败达 FAIL_STREAK_AUTO_PAUSE(5)自动退回
    paused/fail_streak 并通知持有人;阈值前照常 idle;「启动」恢复
    即清零计数;复活钩子不覆盖 fail_streak。"""
    from app.models.permission import Notification
    from app.services import integration_runner as ir

    u1 = await register_and_login(client, "w0b_i", "pw123456")
    u2 = await register_and_login(client, "w0b_j", "pw123456")
    tid = await _mk_task(client, u1, "sc-w0b5", owner="w0b_i",
                         members=["w0b_j"])
    uid2 = await _user_id("w0b_j")
    await _subscribe(client, u2, tid)
    inst_id = (await _inst(tid, uid2)).id

    async def set_streak(n: int):
        async with db_module.SessionLocal() as s:
            row = await s.get(IntegrationSubscription, inst_id)
            row.fail_streak = n
            await s.commit()

    async def run_fail():
        async with db_module.SessionLocal() as s:
            await ir._finish(s, await s.get(IntegrationSubscription, inst_id),
                             await s.get(IntegrationTask, tid),
                             "transport", "网络连不通")

    # 阈值前(第 4 次)照常 idle、不暂停
    await set_streak(3)
    await run_fail()
    inst = await _inst(tid, uid2)
    assert inst.state == "idle" and inst.fail_streak == 4

    # 第 5 次 → 自动暂停(fail_streak)+ 通知持有人
    await run_fail()
    inst = await _inst(tid, uid2)
    assert inst.state == "paused" and inst.paused_reason == "fail_streak"
    assert inst.fail_streak == 5 and inst.run_status == "transport"
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(Notification).where(
            Notification.user_id == uid2))).scalars().all()
    assert any("连续失败" in n.title and "自动暂停" in n.title
               for n in rows), [n.title for n in rows]

    # 复活钩子(凭证面)不覆盖 fail_streak
    await ir.revive_paused_instances(user_id=uid2)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused" and inst.paused_reason == "fail_streak"

    # 「启动」恢复:idle + 计数清零 + 下拍即跑
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/resume", headers=u2)
    assert r.status_code == 200, r.text
    inst = await _inst(tid, uid2)
    assert inst.state == "idle" and inst.paused_reason in ("", None)
    assert inst.fail_streak == 0 and inst.next_run_at is not None


async def test_fail_streak_notifies_holder_only(client):
    """连续失败通知(第 FAIL_STREAK_NOTIFY 次)只发持有人 —— 任务名与
    错误信息属私有区,Admin+ 不再收到(平台时期的群发兜底已退役)。"""
    from app.models.permission import Notification
    from app.services import integration_runner as ir

    from tests.helpers import role_headers

    u1 = await register_and_login(client, "w0b_sn1", "pw123456")
    u2 = await register_and_login(client, "w0b_sn2", "pw123456")
    await role_headers(client, "w0b_snadm", role="admin")
    tid = await _mk_task(client, u1, "sc-w0bsn", owner="w0b_sn1",
                         members=["w0b_sn2"])
    uid1, uid2 = await _user_id("w0b_sn1"), await _user_id("w0b_sn2")
    uid_adm = await _user_id("w0b_snadm")
    await _subscribe(client, u2, tid)
    inst_id = (await _inst(tid, uid2)).id

    async with db_module.SessionLocal() as s:
        row = await s.get(IntegrationSubscription, inst_id)
        row.fail_streak = ir.FAIL_STREAK_NOTIFY - 1
        await s.commit()
    async with db_module.SessionLocal() as s:
        await ir._finish(s, await s.get(IntegrationSubscription, inst_id),
                         await s.get(IntegrationTask, tid),
                         "transport", "secret-host 连不通")

    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(Notification).where(
            Notification.title.contains("连续失败")))).scalars().all()
    got = {n.user_id for n in rows}
    assert got == {uid2}, [(n.user_id, n.title) for n in rows]
    assert uid1 not in got and uid_adm not in got


async def test_pause_resume_owner_rows(client):
    """W4:个人模式 owner 自有实例走订阅面端点暂停/恢复 —— 集成页
    owner 行的暂停/恢复按钮即此口径(authz C1:平台行分支退役)。"""
    u1 = await register_and_login(client, "w0b_k", "pw123456")
    tid_o = await _mk_task(client, u1, "sc-w0b7", owner="w0b_k",
                           members=["w0b_k"])
    uid1 = await _user_id("w0b_k")
    r = await client.post(
        f"/api/integration/tasks/{tid_o}/subscription/pause", headers=u1)
    assert r.status_code == 200, r.text
    inst = await _inst(tid_o, uid1)
    assert inst.state == "paused" and inst.paused_reason == "manual"
    r = await client.post(
        f"/api/integration/tasks/{tid_o}/subscription/resume", headers=u1)
    assert r.status_code == 200, r.text
    assert (await _inst(tid_o, uid1)).state == "idle"
