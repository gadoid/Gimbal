"""切片 1C(计划验收 7 的 fork 腿 + D8 + D13):公共模板 fork 与
Suite 边界。

- fork 来源版本钉死:分别从源 v1、v2 fork 的 A、B 永久保留各自
  fork 时刻的 ``source_template_version``;源模板演进不追溯。
- 确定性映射:本地模板指向本地副本场景,建议方案按 copy_schemes
  新旧映射重挂(绑定恒剥);本地实际派发以**本地**模板 revision
  入指纹 —— 源建议值演进不强迫 A 重新确认、不暂停派发。
- 公共源直接订阅/调度 409(AC-50 回归)。
- 依赖未就绪禁启用:源方案 blocked(副本阻塞继承)→ fork 的首份
  订阅落库但不启用(scheme_blocked);修复后摘要重新确认恢复。
- 目标授权:缺省私有空间;普通项目须可写成员(项目用户只读 403);
  公共项目 422;非公共模板不可 fork。
- D13:Suite 模板启用面统一 409 ``suite_subscription_deferred``,不
  预建逐成员订阅列。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from sqlalchemy import select, text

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

from .inbound_fixtures import publish_scenario

STEPS = [{
    "kind": "step", "description": "探活",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]


async def _arm_service() -> None:
    """派发预检需要的服务目录 + 部署地址(w0a 同款配方;
    plate_mock 承担接口定义与实际执行)。"""
    from app.models import Service

    from .helpers import seed_deployment
    async with db_module.SessionLocal() as db:
        db.add(Service(name="svc", system="svc", kind="plate"))
        await seed_deployment(db, "svc", "http://host-a")
        await db.commit()


async def _mk_public_scenario(client, h, sid: str) -> None:
    """建场景并发布(公共副本 = ``<sid>-public``,S1.3)。"""
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft(sid, steps=STEPS))
    assert r.status_code in (200, 201), r.text
    await publish_scenario(sid)


async def _mk_public_task(client, h, sid: str, **over) -> int:
    """公共模板 = 公共项目路径创建面(切片 12:全局 POST 的
    visibility=public 翻转已退役)。"""
    from tests.helpers import http_public_project_id

    pub = await http_public_project_id(client, h)
    body = {"name": "fk-src", "scenarioId": f"{sid}-public",
            "identityMode": "personal", "triggerCron": "*/5 * * * *",
            "resultPolicy": "latest", "visibility": "public"}
    body.update(over)
    r = await client.post(f"/api/projects/{pub}/integration-tasks",
                          headers=h, json=body)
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


async def _default_scheme(scenario_id: str) -> ComposerRunScheme:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == scenario_id,
            ComposerRunScheme.is_default == True))).scalar_one()


async def _block_scheme(scenario_id: str) -> None:
    async with db_module.SessionLocal() as db:
        await db.execute(text(
            "UPDATE composer_run_schemes SET repair_status = 'blocked', "
            "repair_reason = 'combo_dependency_invalid' "
            "WHERE scenario_id = :sid").bindparams(sid=scenario_id))
        await db.commit()


async def _repair_scheme(scenario_id: str) -> None:
    async with db_module.SessionLocal() as db:
        await db.execute(text(
            "UPDATE composer_run_schemes SET repair_status = 'ready', "
            "repair_reason = NULL WHERE scenario_id = :sid"
        ).bindparams(sid=scenario_id))
        await db.commit()


async def test_fork_pins_source_version_and_local_dispatch(
        client, plate_mock, monkeypatch):  # noqa: F811 — 夹具参数遮蔽同名导入(pyflakes 语义,consent_fixes 同款)
    """验收 7 fork 腿:来源版本稳定 + 本地派发版本独立记录(D8)。

    A(v1 时 fork)与 B(v2 时 fork)各自保留来源版本;源建议值演进
    后 A 不被迫重确认(摘要指纹与存储指纹仍一致)、手动派发不因源
    版本变化暂停 —— 派发对账的是**本地**模板 revision。"""
    plate_mock.behaviour = "echo"
    u1 = await register_and_login(client, "fk_a1", "pw123456")
    u2 = await register_and_login(client, "fk_a2", "pw123456")
    u3 = await register_and_login(client, "fk_a3", "pw123456")
    await _arm_service()
    await _mk_public_scenario(client, u1, "sc-fka")
    # 源模板带显式建议方案(重挂腿:fork 后指向副本新 id)
    src_scheme_id = (await _default_scheme("sc-fka-public")).scheme_id
    tid = await _mk_public_task(client, u1, "sc-fka",
                                schemeId=src_scheme_id)
    uid2 = await _user_id("fk_a2")

    # A:u2 fork(缺省 → 本人默认私有空间)
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u2, json={})
    assert r.status_code == 201, r.text
    out = r.json()
    tid_a = out["id"]
    assert out["sourceTemplateId"] == tid
    assert out["sourceTemplateVersion"] == 0, "fork 时刻源 revision = 0"
    sid_a = out["scenarioId"]
    assert sid_a != "sc-fka-public" and "-fork-" in sid_a
    # 确定性映射:建议方案重挂副本新 id,不沿用公共源方案 id
    assert out["schemeId"] and out["schemeId"] != src_scheme_id
    copy_scheme = (await _default_scheme(sid_a))
    assert copy_scheme.scheme_id == out["schemeId"]
    # 批 2(0086):方案旧绑定列已剥 —— 副本方案纯数据(绑定恒无从谈起)
    assert not hasattr(copy_scheme, "account_combo_id")
    # 首份订阅:确认整组落库,启用待派发
    sub_a = await _inst(tid_a, uid2)
    assert sub_a is not None and sub_a.enabled and sub_a.state == "idle"
    assert sub_a.consent_fingerprint

    # 源推进(改建议 cron → revision 1)后 B fork:来源版本 = 1;
    # A 永久保留 0,不随源演进
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"triggerCron": "*/10 * * * *"})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u3, json={})
    assert r.status_code == 201, r.text
    out_b = r.json()
    assert out_b["sourceTemplateVersion"] == 1
    # 详情 = 项目镜头(fork 缺省落本人默认私有空间;全局 GET 详情切片
    # 12 退役)
    detail_a = (await client.get(
        f"/api/projects/{out['projectId']}/integration-tasks/{tid_a}",
        headers=u2)).json()
    assert detail_a["sourceTemplateVersion"] == 0, "A 永久保留 v0"

    # 本地派发版本独立:源建议演进不推翻 A 的确认 —— 摘要指纹与
    # 存储指纹一致;手动派发照常(对账本地 revision,零暂停)
    s_a = (await client.get(
        f"/api/integration/tasks/{tid_a}/subscription-summary",
        headers=u2)).json()
    assert s_a["fingerprint"] == sub_a.consent_fingerprint
    # 手动派发(UPC 3B 契约):fake 执行器(握手 200 + 一条
    # run.finished)→ POST 受理 202 → 同步驱动任务体收口
    epoch = await seed_executor_instance()
    fake_executor_env(monkeypatch, epoch=epoch)
    r = await client.post(f"/api/integration/tasks/{tid_a}/run",
                          headers=u2)
    assert r.status_code == 202, r.text
    assert r.json()["executionId"]
    await drive_integration_job()
    fresh_a = await _inst(tid_a, uid2)
    assert fresh_a.state == "idle", (
        f"源演进不得使本地派发暂停: {fresh_a.paused_reason} / "
        f"{fresh_a.last_error}")
    assert fresh_a.consent_fingerprint == sub_a.consent_fingerprint

    # 公共源直订/直调仍 409(AC-50 回归;fork 不旁路公共闸)
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u3, json={
                              "confirmation": s_a["confirmation"],
                              "expectedFingerprint": "x"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_subscribe_forbidden"
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u3)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_template_dispatch_forbidden"


async def test_fork_destination_gates(client):
    """fork 目标授权(§11.5):缺省私有空间;普通项目须可写成员;
    公共项目 422(发布是唯一进公共的路);非公共模板不可 fork。"""
    u1 = await register_and_login(client, "fk_g1", "pw123456")
    u2 = await register_and_login(client, "fk_g2", "pw123456")
    u3 = await register_and_login(client, "fk_g3", "pw123456")
    await _mk_public_scenario(client, u1, "sc-fkg")
    tid = await _mk_public_task(client, u1, "sc-fkg")
    pid = await mk_normal_project("fk-proj", {
        "fk_g2": "member", "fk_g3": "user"})

    # 普通项目可写成员:fork 落本项目
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u2, json={"projectId": pid})
    assert r.status_code == 201, r.text
    assert r.json()["projectId"] == pid
    # 项目用户(只读):403(授权体系 1d 起创建门是统一门 content.create 的
    # 薄壳,回 behavior_forbidden)
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u3, json={"projectId": pid})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    # 公共项目:422(内容进公共项目只有「发布」一条路)
    async with db_module.SessionLocal() as db:
        from app.models.project import Project
        pub = (await db.execute(select(Project).where(
            Project.kind == "public"))).scalar_one()
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u2, json={"projectId": pub.id})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "public_project_create_forbidden"
    # 私有模板(源非公共)→ 422 template_not_public
    await client.post("/api/scenarios", headers=u2,
                      json=make_draft("sc-fkg-priv", steps=STEPS))
    r = await client.post("/api/integration/tasks", headers=u2, json={
        "name": "fk-priv", "scenarioId": "sc-fkg-priv",
        "identityMode": "personal", "triggerCron": "*/5 * * * *",
        "resultPolicy": "latest", "visibility": "private"})
    assert r.status_code == 201, r.text
    tid_priv = r.json()["id"]
    r = await client.post(f"/api/integration/tasks/{tid_priv}/fork",
                          headers=u2, json={})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "template_not_public"


async def test_fork_missing_deps_not_enabled_then_reconfirm(
        client, plate_mock):  # noqa: F811 — 同上
    """D8 依赖缺失禁启用:源默认方案 blocked(副本阻塞继承)→ fork
    首份订阅落库但**不启用**(scheme_blocked,零指纹);本地修复后
    摘要重新确认恢复启用(重确认清待确认暂停)。"""
    plate_mock.behaviour = "echo"
    u1 = await register_and_login(client, "fk_d1", "pw123456")
    u2 = await register_and_login(client, "fk_d2", "pw123456")
    await _mk_public_scenario(client, u1, "sc-fkd")
    tid = await _mk_public_task(client, u1, "sc-fkd")
    await _block_scheme("sc-fkd-public")   # 源依赖未就绪
    uid2 = await _user_id("fk_d2")

    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u2, json={})
    assert r.status_code == 201, r.text
    out = r.json()
    tid_f = out["id"]
    # 副本阻塞继承(§20.3):fork 本身不因 blocked 拒绝
    copy_scheme = await _default_scheme(out["scenarioId"])
    assert copy_scheme.repair_status == "blocked"
    # 首份订阅:落库但不进调度(D8:paused 即不被认领,与手动暂停
    # 同口径 —— enabled 保留用户开关语义),指纹留空(未完成确认)
    sub = await _inst(tid_f, uid2)
    assert sub is not None
    assert sub.state == "paused"
    assert sub.paused_reason == "scheme_blocked"
    assert not sub.consent_fingerprint
    # 手动执行:未完成确认口径拒绝(不派发)
    r = await client.post(f"/api/integration/tasks/{tid_f}/run",
                          headers=u2)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "subscription_required"

    # 修复本地依赖 → 摘要 + 重新确认 → 启用恢复
    await _repair_scheme(out["scenarioId"])
    s = (await client.get(
        f"/api/integration/tasks/{tid_f}/subscription-summary",
        headers=u2)).json()
    r = await client.post(f"/api/integration/tasks/{tid_f}/subscribe",
                          headers=u2, json={
                              "confirmation": s["confirmation"],
                              "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 200, r.text
    fresh = await _inst(tid_f, uid2)
    assert fresh.state == "idle"
    assert fresh.paused_reason == ""
    assert fresh.consent_fingerprint == s["fingerprint"]


async def test_suite_template_enable_deferred(client):
    """D13(切片 1C):Integration 的 Suite 订阅延期 —— 启用面
    (summary/preview/subscribe/run/fork)统一 409,不预建逐成员
    订阅列;模板读写面照常。"""
    u1 = await register_and_login(client, "fk_s1", "pw123456")
    uid1 = await _user_id("fk_s1")
    from app.services.project_space import get_default_private_project
    async with db_module.SessionLocal() as db:
        proj_id = (await get_default_private_project(db, uid1)).id
        db.add(IntegrationTask(
            name="suite-tpl", owner_id=uid1, target_type="suite",
            project_id=proj_id, updated_by=uid1))
        await db.commit()
        tid = (await db.execute(select(IntegrationTask).where(
            IntegrationTask.name == "suite-tpl"))).scalar_one().id

    # 读面照常(列表/详情可见;详情 = 项目镜头,全局 GET 详情已退役)
    r = await client.get(
        f"/api/projects/{proj_id}/integration-tasks/{tid}", headers=u1)
    assert r.status_code == 200, r.text
    assert r.json()["targetType"] == "suite"
    # 启用面统一 409(先于公共/场景闸)
    r = await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary", headers=u1)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "suite_subscription_deferred"
    conf = {"triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "targetSystem": "", "outputMapping": {}, "stateMapping": {},
            "credentialSource": "personal", "schemeChoice": "default",
            "schemeId": None}
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u1, json=conf)
    assert r.status_code == 409, r.text
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                         headers=u1, json={"confirmation": conf,
                                           "expectedFingerprint": "x"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "suite_subscription_deferred"
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u1)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "suite_subscription_deferred"
    # fork 面同样延期(套件 fork 随承接切片走)
    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=u1, json={})
    assert r.status_code == 409, r.text
    # 不预建逐成员订阅列:该模板名下订阅行数为零
    async with db_module.SessionLocal() as db:
        n = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().all()
    assert n == [], "suite 模板不预建逐成员订阅列"
