"""订阅知情同意修复轮(P1/P2.1/P2.2/P2.3/P3.1)。

- P1:锚点步骤的 method/path 在存储面被 strip_binding_fields 剥掉
  (钉定系统),订阅摘要改按 plate 取 binding(钉修订按修订),readonly
  并入 query_safe(POST + query_safe = 读;无标记 = 写)—— 真实第三方
  场景(全锚点)的弹窗不再「空白 + 全标写」;
- P2.1:内容指纹投影纳入 meta.plate —— 主人换修订(1.0#1 → 1.0#2,
  步骤不变)触发订阅者 template_changed 重新确认;
- P2.2:subscribe 回传摘要 fingerprint,与当前内容不一致 → 409
  consent_stale(确认的必须是订阅者看到的那份内容);
- P2.3:转私有后非 owner 实例的两条漏网路径(运行中回 idle 再被调度
  认领 / 凭证复活钩子拉回调度)由执行闸兜住 → paused/made_private
  (转私有后订阅者不可见,HTTP 面已 404,漏网面在调度器 —— 库级调度认领
  绕过路由,同 test_runner_internal_gate_fails_working_scenario;执行闸
  本体在 integration_dispatch 解析段,驱动面见
  tests/test_cleanup_s13_live_path_gates.py);
- P3.1:保存端 kind 预检走 30s TTL 目录缓存(catalog 行带 kind),
  不再每次保存逐系统 HTTP(以「目录 kind 与 /api/system kind 冲突时
  以目录为准」证缓存路径);
- v1.12:指纹投影纳入 ui.fieldStates carry 面(P2.1 同款第四层)——
  主人改字段态(步骤/修订/方案不动)即触发订阅者 template_changed。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from sqlalchemy import select

from tests.helpers import make_draft, mk_normal_project, register_and_login
from tests.integration_3b import drive_integration_job, fake_executor_env, seed_executor_instance
from tests.test_cleanup_s13_live_path_gates import (
    arm_zero_dispatch,
    assert_gate_paused,
    assert_zero_dispatch,
    drive_live,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    plate_mock,
)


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


async def _run_task(client, h, tid: int, monkeypatch, *, executor=False):
    """手动派发(UPC 3B 契约):202 受理(返回 executionId)→ 同步驱动
    任务体。``executor=False`` 用于解析段收口腿(暂停/基础设施兜底,
    不触执行器);``executor=True`` 登记 fake 执行器走完整握手链。"""
    if executor:
        epoch = await seed_executor_instance()
        fake_executor_env(monkeypatch, epoch=epoch)
    else:
        from app.services import execution_queue as _eq
        monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
        _eq.reset_worker_state()
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202, r.text
    await drive_integration_job()
    return r



# 钉定系统的锚点步骤:草稿带内联 method/path(保存时被 strip 剥掉,
# 即 P1 的复现前提 —— 存储里只剩场景自有字段)。
ANCHORED_STEPS = [
    {"kind": "step", "description": "搜索", "endpoint": "jira.search",
     "call": {"service": "jira-svc", "method": "POST",
              "path": "/rest/api/2/search"},
     "request": {"kind": "request", "body": {}}, "strategy": []},
    {"kind": "step", "description": "建单", "endpoint": "jira.createIssue",
     "call": {"service": "jira-svc", "method": "POST",
              "path": "/rest/api/2/issue"},
     "request": {"kind": "request", "body": {}}, "strategy": []},
]

FULLS = {
    "jira.search": {
        "binding": {"method": "POST", "path": "/rest/api/2/search"},
        "metadata": {"query_safe": True}},
    "jira.createIssue": {
        "binding": {"method": "POST", "path": "/rest/api/2/issue"}},
}


def _task_body(sid: str, **over) -> dict:
    # S1.3:公共模板引用公共副本(<原 id>-public;夹具建场景即发布)
    body = {"name": "fixes", "scenarioId": f"{sid}-public",
            "identityMode": "personal",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "visibility": "public"}
    body.update(over)
    return body


async def _mk_scenario(client, h, sid: str, plate: dict, *,
                       project_id: int | None = None) -> None:
    from .helpers import seed_service_runtime
    await seed_service_runtime("jira-svc")   # M3 §8.5:定时路径硬门地址落点
    # 切片 12(D6):项目内创建走项目路径(?projectId= 已 422 指路退役)
    url = (f"/api/projects/{project_id}/scenarios"
           if project_id is not None else "/api/scenarios")
    r = await client.post(url, headers=h,
                          json=make_draft(sid, steps=ANCHORED_STEPS,
                                          plate=plate, system=["jira"]))
    assert r.status_code in (200, 201), r.text
    from .inbound_fixtures import publish_scenario

    await publish_scenario(sid)


async def _mk_normal_tid(client, h, sid: str, plate: dict, *,
                         owner: str, member: str) -> int:
    """AC-50 新模型布景:普通项目模板(属主 = 项目 admin 成员,订阅者
    = member)。公共模板直订已拒(AC-50),订阅语义用例迁此。"""
    from tests.helpers import mk_normal_project

    pid = await mk_normal_project(f"np-{sid}", {owner: "admin",
                                                member: "member"})
    from .helpers import seed_service_runtime
    await seed_service_runtime("jira-svc")
    # 切片 12(D6):场景与模板都走项目路径(?projectId= / body.projectId
    # 已 422 指路退役)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, steps=ANCHORED_STEPS,
                                          plate=plate, system=["jira"]))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=h, json={
        "name": "fixes", "scenarioId": sid, "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _normal_pid(name: str) -> int:
    """普通项目名 → id(跨文件布景共用:test_upc_m3_exec_config_binding
    等按项目名取路径项目 id)。"""
    from app.models.project import Project
    from sqlalchemy import select as _sel
    async with db_module.SessionLocal() as db:
        return (await db.execute(_sel(Project.id).where(
            Project.name == name))).scalar_one()


async def _user_id(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(User).where(
            User.username == username))).scalars().one().id


async def _inst(tpl_id: int, holder: int) -> IntegrationSubscription | None:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalar()


async def test_fingerprint_covers_row_account_columns(client, plate_mock):
    """CFG-02 回归钉(2026-11-20 审计):数据集首行 ``@slot`` 账号列的
    绑定 id 进订阅指纹 —— 此前 ``_slot_bindings_of`` 读 PickedIdentity
    不存在的 ``.id``,行级绑定一命中即 AttributeError,订阅摘要直接
    500(订阅摘要/订阅比对/定时执行闸三路径全断)。修复后摘要 200,
    且换行级绑定(qa1 → qa2 账户)指纹翻转 = 绑定值确实参与指纹。
    """
    from .test_authz_m2b_q3_dataset_accounts import _binding
    from .test_authz_s8_project_credentials import _STEP, _seed_registry_base

    u1 = await register_and_login(client, "fp_row_a", "pw123456")
    await _seed_registry_base()
    owner = await _user_id("fp_row_a")
    await _binding(owner=owner, alias="qa1", org="acct-a")
    await _binding(owner=owner, alias="qa2", org="acct-b")

    r = await client.post("/api/scenarios", headers=u1,
                          json=make_draft("sc-fp-row", steps=[_STEP],
                                          system=["fin"]))
    assert r.status_code in (200, 201), r.text
    from .inbound_fixtures import publish_scenario
    await publish_scenario("sc-fp-row")

    seq = iter((1, 2))

    async def _fp_for(row: dict) -> str:
        n = next(seq)
        ds = await client.post("/api/scenarios/sc-fp-row/data-sets",
                               headers=u1,
                               json={"name": f"acct-{n}", "rows": [row]})
        assert ds.status_code in (200, 201), ds.text
        sch = await client.post("/api/scenarios/sc-fp-row/run-schemes",
                                headers=u1,
                                json={"name": f"s-{n}", "dataSetIds":
                                      [ds.json()["datasetId"]]})
        assert sch.status_code == 201, sch.text
        # 带 schemeId 的任务引用原件(方案/数据集挂原件;-public 副本
        # 恒剥离,方案归属校验会 422 scheme_not_owned)
        tid = (await client.post(
            "/api/integration/tasks", headers=u1,
            json=_task_body("sc-fp-row", visibility="private",
                            scenarioId="sc-fp-row",
                            schemeId=sch.json()["schemeId"]))
        ).json()["id"]
        summary = await client.get(
            f"/api/integration/tasks/{tid}/subscription-summary", headers=u1)
        assert summary.status_code == 200, summary.text
        return summary.json()["fingerprint"]

    fp_qa1 = await _fp_for({"@slot.qa1": "qa1"})
    fp_qa2 = await _fp_for({"@slot.qa1": "qa2"})
    assert fp_qa1 and fp_qa2 and fp_qa1 != fp_qa2, (
        "行级绑定 id 未参与指纹(或摘要失败)")


async def test_summary_fetches_binding_for_anchored_steps(
    client, plate_mock,
):
    """P1:锚点步骤存储无 method/path,摘要按钉修订从 plate 取 binding,
    readonly 含 query_safe(搜索 POST 但只读)。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "fix_a", "pw123456")
    u2 = await register_and_login(client, "fix_b", "pw123456")
    await _mk_scenario(client, u1, "sc-fix1", {"jira": "1.0#1"})
    # 切片 12(D6):公共模板走公共项目路径创建(全局 visibility=public
    # 已 422 指路退役)
    from tests.helpers import http_public_project_id

    ppid = await http_public_project_id(client, u1)
    tid = (await client.post(f"/api/projects/{ppid}/integration-tasks",
                             headers=u1,
                             json=_task_body("sc-fix1"))).json()["id"]

    # 复现前提:钉定系统的锚点步骤,存储面 method/path 已被剥掉
    async with db_module.SessionLocal() as db:
        row = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-fix1"))).scalar()
        call = row.payload["definition"]["steps"][0]["call"]
        assert "method" not in call and "path" not in call

    r = await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary", headers=u2)
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["steps"][0] == {
        "service": "jira-svc", "method": "POST",
        "path": "/rest/api/2/search", "endpoint": "jira.search",
        "readonly": True,      # query_safe:POST 也可只读
    }
    assert view["steps"][1] == {
        "service": "jira-svc", "method": "POST",
        "path": "/rest/api/2/issue", "endpoint": "jira.createIssue",
        "readonly": False,     # POST 无 query_safe → 写
    }


async def test_fingerprint_covers_meta_plate(client, plate_mock, monkeypatch):
    """P2.1:主人换修订(步骤不变)→ 指纹翻转 → 订阅者待重新确认。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "fix_c", "pw123456")
    u2 = await register_and_login(client, "fix_d", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-fix2", {"jira": "1.0#1"},
                               owner="fix_c", member="fix_d")
    uid2 = await _user_id("fix_d")
    await _subscribe(client, u2, tid)

    # 换修订:1.0 线第二个修订(校验面需要),步骤原样
    plate_mock.lines = {"jira": [{"line": "1.0", "revisions": 2,
                                  "latest": "1.0#2"}]}
    r = await client.put("/api/scenarios/sc-fix2", headers=u1, json=make_draft(
        "sc-fix2", steps=ANCHORED_STEPS, plate={"jira": "1.0#2"},
        system=["jira"]))
    assert r.status_code == 200, r.text
    # S1.3:模板引用公共副本 —— 重发布刷新副本,指纹才会变
    assert (await client.post(
        "/api/scenarios/sc-fix2/publish", headers=u1)).status_code == 200

    # 3B:202 受理后由任务体解析闸收口(指纹失配 → 暂停面不变)
    await _run_task(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"


async def test_fingerprint_covers_carry_field_states(
        client, plate_mock, monkeypatch):
    """v1.12:主人改 ui.fieldStates(步骤/修订/方案全不动)→ 指纹翻转 →
    订阅者待重新确认。carry 面是执行内容(build_carry_context 的增量
    输入),v1.9 登记的已知后续项就此关闭。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "fs_a", "pw123456")
    u2 = await register_and_login(client, "fs_b", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-fs", {"jira": "1.0#1"},
                               owner="fs_a", member="fs_b")
    uid2 = await _user_id("fs_b")
    await _subscribe(client, u2, tid)
    fp1 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()["fingerprint"]

    # 主人把 step0 的查询字段划成 carry(只有 fieldStates 变)
    draft = make_draft("sc-fs", steps=ANCHORED_STEPS,
                       plate={"jira": "1.0#1"}, system=["jira"])
    draft["ui"] = {"fieldStates": {"0": {"$.body.query": "carry"}}}
    r = await client.put("/api/scenarios/sc-fs", headers=u1, json=draft)
    assert r.status_code == 200, r.text
    # S1.3:模板引用公共副本 —— 重发布刷新副本,指纹才会变
    assert (await client.post(
        "/api/scenarios/sc-fs/publish", headers=u1)).status_code == 200

    fp2 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()["fingerprint"]
    assert fp2 != fp1

    # 3B:202 受理后由任务体解析闸收口(carry 面指纹失配)
    await _run_task(client, u2, tid, monkeypatch)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused"
    assert inst.paused_reason == "template_changed"


async def test_subscribe_with_stale_fingerprint_409(client, plate_mock):
    """P2.2:摘要之后内容变了 → 回传旧指纹 409 consent_stale;重拉摘要
    后新指纹通过。"""
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "fix_e", "pw123456")
    u2 = await register_and_login(client, "fix_f", "pw123456")
    tid = await _mk_normal_tid(client, u1, "sc-fix3", {"jira": "1.0#1"},
                               owner="fix_e", member="fix_f")
    uid2 = await _user_id("fix_f")

    s1 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    fp1 = s1["fingerprint"]
    # 摘要看完后主人改模板内容(cron 是建议值,但模板 revision 随内容
    # 触发器推进 → 目标身份投影翻转 → 旧摘要失配,0071 同律生效)
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"triggerCron": "*/7 * * * *"})
    assert r.status_code == 200, r.text

    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u2, json={
                              "confirmation": s1["confirmation"],
                              "expectedFingerprint": fp1})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "consent_stale"
    assert await _inst(tid, uid2) is None   # 409 不留半确认订阅行

    s2 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u2)).json()
    fp2 = s2["fingerprint"]
    assert fp2 != fp1
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u2, json={
                              "confirmation": s2["confirmation"],
                              "expectedFingerprint": fp2})
    assert r.status_code == 200, r.text
    assert (await _inst(tid, uid2)).consent_fingerprint == fp2


async def test_subscribe_without_fingerprint_422(client, plate_mock):
    """P2.2 反例:fingerprint 必填 —— 不带指纹(或空串)的订阅 422,
    不留「不看摘要也能订阅」的口子(平台未上线,无旧客户端兼容)。"""
    u1 = await register_and_login(client, "cfp_a", "pw123456")
    u2 = await register_and_login(client, "cfp_b", "pw123456")
    draft = make_draft("sc-cfp", steps=ANCHORED_STEPS,
                       plate={"jira": "1.0#1"})
    r = await client.post("/api/scenarios", headers=u1, json=draft)
    assert r.status_code in (200, 201), r.text
    from .inbound_fixtures import publish_scenario

    await publish_scenario("sc-cfp")
    # 切片 12(D6):公共模板走公共项目路径创建(全局 visibility=public
    # 已 422 指路退役)
    from tests.helpers import http_public_project_id

    ppid = await http_public_project_id(client, u1)
    r = await client.post(f"/api/projects/{ppid}/integration-tasks",
                          headers=u1,
                          json=_task_body("sc-cfp", identityMode="personal"))
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    # 不带 body / 缺 expectedFingerprint → 均为 422,订阅不建立
    # (0071:单次提交 DTO 与 expectedFingerprint,两者皆必填)
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe", headers=u2)
    assert r.status_code == 422, r.text
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u2, json={
                              "confirmation": (await client.get(
                                  f"/api/integration/tasks/{tid}/"
                                  "subscription-summary",
                                  headers=u2)).json()["confirmation"],
                              "expectedFingerprint": ""})
    assert r.status_code == 422, r.text
    # 详情走项目路径(全局 GET /integration/tasks/{id} 已退役)
    r = await client.get(f"/api/projects/{ppid}/integration-tasks/{tid}",
                         headers=u2)
    assert r.json()["instance"] is None


async def test_alias_default_credentials_unified(client, plate_mock, monkeypatch):
    """两链统一:登记条目并入集成注入清单(exec_auth_aliases 唯一
    实现);方案绑定选条目 → 注入键随之换(authz M2a S6;条目模型
    无槽,键 = 条目名);缺可解账户按 S0② 暂停并列出;有账户则注入
    物化(resolved_auths 非空)。"""
    from app.core import db as dbm
    from app.core.security import fernet_encrypt
    from app.models import AuthAccount, Environment, Service, ServiceIdentity
    from app.models.composer_run_scheme import ComposerRunScheme
    from app.models.user import User
    from app.services import integration_runner as ir
    from sqlalchemy import select as _sel

    from .helpers import seed_service_runtime
    await seed_service_runtime("svc2")   # M3 §8.5:定时路径硬门地址落点
    u1 = await register_and_login(client, "cfa_a", "pw123456")
    # AC-50 新模型:普通项目模板(公共模板属主直调也已禁)
    from tests.helpers import mk_normal_project

    await register_and_login(client, "cfa_b", "pw123456")
    _pid = await mk_normal_project("np-cfa", {"cfa_a": "admin",
                                              "cfa_b": "member"})
    # 切片 12(D6):项目内场景/模板走项目路径(?projectId= /
    # body.projectId 已 422 指路退役)
    r = await client.post(f"/api/projects/{_pid}/scenarios", headers=u1,
                          json=make_draft(
        "sc-cfa", steps=[{
            "kind": "step",
            "call": {"protocol": "http", "service": "svc2",
                     "method": "GET", "path": "/x", "headers": {}},
            "request": {"kind": "request", "body": {}}, "strategy": []}]))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{_pid}/integration-tasks",
                          headers=u1, json={
        "name": "cfa", "scenarioId": "sc-cfa", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]

    async with dbm.SessionLocal() as db:
        env = (await db.execute(_sel(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()
        if env is None:
            db.add(Environment(name="测试", is_default=True))
            await db.flush()
            env = (await db.execute(_sel(Environment.id).where(
                Environment.is_default.is_(True)))).scalar()
        # 条目即注入键(条目模型无槽):svc2 / svc2-other(default-ref)
        db.add(Service(name="svc2", system="svc2", kind="plate"))
        db.add(ServiceIdentity(alias_name="svc2", base_service="svc2",
                               env_id=env, ref_mode="default"))
        db.add(ServiceIdentity(alias_name="svc2-other", base_service="svc2",
                               env_id=env, ref_mode="default"))
        await db.commit()

    # 摘要面:步骤服务键是登记条目 → 并入注入清单
    sm = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    assert "svc2" in sm["authAliases"]

    # 方案选条目:svc2 → svc2-other(注入键随之换)
    async with dbm.SessionLocal() as db:
        from tests.helpers import scenario_project_id

        db.add(ComposerRunScheme(
            scheme_id="rs-cfa", scenario_id="sc-cfa", name="s",
            project_id=await scenario_project_id(db, "sc-cfa"),
            payload={"serviceBindings": {"svc2": {"alias": "svc2-other"}}}))
        await db.commit()
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"schemeId": "rs-cfa"})
    assert r.status_code == 200, r.text
    # 0071(D10):模板建议不覆盖已确认订阅 —— 换注入键须**重新确认**
    # 显式选 rs-cfa(编辑后带 DTO 重取摘要),确认后注入键随之换
    base = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    conf_rs = dict(base["confirmation"],
                   schemeChoice="explicit", schemeId="rs-cfa")
    sm = (await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u1, json=conf_rs)).json()
    assert sm["authAliases"] == ["svc2-other"]
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": conf_rs,
                              "expectedFingerprint": sm["fingerprint"]})
    assert r.status_code == 200, r.text

    # 回默认方案;svc2 条目无账户可解 → run 暂停 missing_credential
    await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                       json={"schemeId": ""})
    # 0071:改建议(清除绑定)后**重新确认回 default**才生效;owner
    # 自有订阅同受指纹闸 —— 部署地址布景晚于上一轮确认,先按新 DTO
    # 预览取指纹再确认,验 missing_credential 腿
    _s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    _conf = dict(_s["confirmation"], credentialSource="personal",
                 schemeChoice="default", schemeId=None)
    _pv = (await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=u1, json=_conf)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": _conf,
                              "expectedFingerprint": _pv["fingerprint"]})
    assert r.status_code == 200, r.text
    # 3B:202 受理后任务体解析闸收口(S0② 缺凭证暂停)
    await _run_task(client, u1, tid, monkeypatch)
    async with dbm.SessionLocal() as db:
        inst = (await db.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalar()
        uid = (await db.execute(_sel(User).where(
            User.username == "cfa_a"))).scalars().one().id
    assert inst.paused_reason == "missing_credential"
    assert "svc2" in (inst.last_error or "")

    # 补账户(default-ref 取用行)+ 复活 → 物化收到注入
    async with dbm.SessionLocal() as db:
        env = (await db.execute(_sel(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()
        db.add(AuthAccount(
            owner_id=uid, system="svc2", env_id=env, username="codfish",
            password_enc=fernet_encrypt("p"), is_default=True))
        await db.commit()
    await ir.revive_paused_instances(user_id=uid)
    # 凭证默认命中集变化(补账户)→ 指纹翻转(S5/D4:换绑 = 订阅者应
    # 知情;owner 自有实例同受闸,AC-50)→ 先重确认再验物化注入腿
    _s2 = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=u1)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=u1, json={
                              "confirmation": _s2["confirmation"],
                              "expectedFingerprint": _s2["fingerprint"]})
    assert r.status_code == 200, r.text
    captured = {}

    # 3B:物化点在 dispatch 握手段(_post_body),包装真实现捕获注入面
    # (不再靠 raise 截断 —— fake 执行器可走完握手/消费/收口全链)
    from app.services import run_materialize as _rm
    _orig_mat = _rm.materialize_run_copy

    def _fake(converted, **kwargs):
        captured.update(kwargs)
        return _orig_mat(converted, **kwargs)

    monkeypatch.setattr(_rm, "materialize_run_copy", _fake)
    await _run_task(client, u1, tid, monkeypatch, executor=True)
    assert captured.get("resolved_auths"), captured.get("carry_context")


async def test_integration_passes_carry_context_to_materialize(
        client, plate_mock, monkeypatch):
    """carry 修复(与 run_dispatcher 同入口):集成链物化必须带上
    build_carry_context 的产物(此前传 None 跳过整层 —— 依赖 carry
    的场景创建单被业务层拒,误报「契约不符」);构建故障降级为 None
    不阻塞执行。"""
    import app.services.carry_injection as ci

    u1 = await register_and_login(client, "cfx_a", "pw123456")
    _npid = await mk_normal_project("np-cfx", {"cfx_a": "admin"})
    await _mk_scenario(client, u1, "sc-cfx", {"jira": "1.0#1"},
                       project_id=_npid)
    # 切片 12(D6):项目内模板走项目路径(body.projectId 已 422 指路退役)
    tid = (await client.post(f"/api/projects/{_npid}/integration-tasks",
                             headers=u1, json={
        "name": "cf", "scenarioId": "sc-cfx", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})).json()["id"]

    # 3B:物化点在 dispatch 握手段(_post_body)—— 包装真实现捕获
    captured = {}
    from app.services import run_materialize as _rm
    _orig_mat = _rm.materialize_run_copy

    def _fake_materialize(converted, **kwargs):
        captured.update(kwargs)
        return _orig_mat(converted, **kwargs)

    monkeypatch.setattr(_rm, "materialize_run_copy", _fake_materialize)
    await _run_task(client, u1, tid, monkeypatch, executor=True)
    assert captured.get("carry_context") is not None

    # 构建故障 → 降级为 None,链路仍走到物化(carry 是增强不是前置)
    async def _boom(db, definition, ui_field_states=None, **kw):
        raise RuntimeError("carry db down")

    monkeypatch.setattr(ci, "build_carry_context", _boom)
    captured.clear()
    await _run_task(client, u1, tid, monkeypatch, executor=True)
    assert "carry_context" in captured
    assert captured["carry_context"] is None


async def test_prepare_infra_failure_finishes_channel(
        client, plate_mock, monkeypatch):
    """执行前段基础设施兜底(评审 2026-11-01):prepare_exec 的非凭证
    异常(数据库抖动等)此前只两种凭证异常被捕获,其余被 _spawn 吞成
    warning,实例卡 running 到租约回收(≈15 分钟黑盒)—— 现统一
    channel 收口,当轮 idle、last_error 带原因。"""
    from app.services import run_prepare as rp

    async def _boom(*a, **kw):
        raise RuntimeError("db down")

    monkeypatch.setattr(rp, "prepare_exec", _boom)
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "cfx_b", "pw123456")
    _npid = await mk_normal_project("np-cfy", {"cfx_b": "admin"})
    await _mk_scenario(client, u1, "sc-cfy", {"jira": "1.0#1"},
                       project_id=_npid)
    # 切片 12(D6):项目内模板走项目路径(body.projectId 已 422 指路退役)
    tid = (await client.post(f"/api/projects/{_npid}/integration-tasks",
                             headers=u1, json={
        "name": "cf", "scenarioId": "sc-cfy", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})).json()["id"]

    # 3B:202 受理 + 任务体解析段兜底(不触执行器)
    await _run_task(client, u1, tid, monkeypatch)
    async with db_module.SessionLocal() as db:
        inst = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalar()
    assert inst.state == "idle"            # 不再卡 running 等租约回收
    assert inst.run_status == "channel"
    assert "执行准备失败" in (inst.last_error or "")
    assert "db down" in (inst.last_error or "")


async def test_main_session_sql_error_finishes_channel(
        client, plate_mock, monkeypatch):
    """主会话 SQL 故障下的兜底(评审三轮必修):异常来自主会话时,PG
    已把事务标记中止 —— 兜底在同一会话上回写必二次失败(实测:
    手动触发 500、实例照旧卡 running 等租约回收,兜底形同虚设)。
    兜底须先 rollback、再开新会话重载 inst/tpl 收口。替身在传入的
    主会话上执行坏 SQL,真正覆盖「事务中止」这一层。"""
    from app.services import integration_runner as ir
    from sqlalchemy import text as _sa_text

    async def _bad_sql_shape(db, scheme_id, scen):
        await db.execute(_sa_text("SELECT * FROM no_such_table_xyz"))

    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "cfx_c", "pw123456")
    _npid = await mk_normal_project("np-cfz", {"cfx_c": "admin"})
    await _mk_scenario(client, u1, "sc-cfz", {"jira": "1.0#1"},
                       project_id=_npid)
    # 切片 12(D6):项目内模板走项目路径(body.projectId 已 422 指路退役)
    tid = (await client.post(f"/api/projects/{_npid}/integration-tasks",
                             headers=u1, json={
        "name": "cf", "scenarioId": "sc-cfz", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})).json()["id"]

    # 补丁在创建后打:_exec_shape_of_shape 装载也被创建面摘要(_tpl_out_full →
    # auth_aliases_view)复用,打早了连任务都建不出来;此处只覆盖任务体
    # 解析段(parse_execution_context)的主会话路径
    monkeypatch.setattr(ir, "_exec_shape_of_scheme", _bad_sql_shape)

    # 3B:202 受理;解析段在任务体自持会话上撞坏 SQL → 兜底先回滚、
    # 再开新会话收口(收口不依赖已中止的事务)
    await _run_task(client, u1, tid, monkeypatch)
    async with db_module.SessionLocal() as db:
        inst = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalar()
    assert inst.state == "idle"            # 不再卡 running 等租约回收
    assert inst.run_status == "channel"
    assert "执行准备失败" in (inst.last_error or "")
    assert "no_such_table_xyz" in (inst.last_error or "")


async def test_manual_run_passes_lease(client, plate_mock, monkeypatch):
    """手动触发与调度认领同口径(P0-3.1,UPC 3B 形态):认领事务的
    占用 CAS 写入 running_since 即本轮令牌,执行行 queued/dispatch
    pending;迟到结果的拦截由 attempt 栅(lock_parent_and_check_attempt)
    承担(3B 套件 TestIssueAndFence 覆盖),此处锁手动腿的令牌面。"""
    from app.models.execution import Execution
    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "cfx_d", "pw123456")
    _npid = await mk_normal_project("np-cfw", {"cfx_d": "admin"})
    await _mk_scenario(client, u1, "sc-cfw", {"jira": "1.0#1"},
                       project_id=_npid)
    # 切片 12(D6):项目内模板走项目路径(body.projectId 已 422 指路退役)
    tid = (await client.post(f"/api/projects/{_npid}/integration-tasks",
                             headers=u1, json={
        "name": "cf", "scenarioId": "sc-cfw", "identityMode": "personal",
        "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})).json()["id"]

    from app.services import execution_queue as _eq
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=u1)
    assert r.status_code == 202, r.text
    ex_id = r.json()["executionId"]
    async with db_module.SessionLocal() as db:
        inst = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalar()
        assert inst.running_since is not None, "认领 CAS 写入本轮令牌"
        ex = await db.get(Execution, ex_id)
        assert ex.status == "queued"
        assert ex.dispatch_state == "pending"
        assert not ex.launch_id, "签发前无 launch_id(未触执行器)"


async def test_made_private_gate_covers_leak_paths(client, plate_mock,
                                                  monkeypatch):
    """P2.3:转私有后,运行中回 idle 再被调度/凭证复活拉回的两条漏网
    路径由执行闸兜住 → paused/made_private(联动暂停 = 提前通知)。

    漏网面在调度器(HTTP 面订阅者已 404 不可见):活路径 = 到期的订阅被
    调度认领 → worker 任务体在解析段撞成员闸、按原因收口(Execution
    failed + 订阅暂停),签发 / 握手从不触达(零派发)。"""
    from app.services import integration_runner as ir

    plate_mock.fulls.update(FULLS)
    u1 = await register_and_login(client, "fix_g", "pw123456")
    await register_and_login(client, "fix_h", "pw123456")   # 建用户
    await _mk_scenario(client, u1, "sc-fix4", {"jira": "1.0#1"})
    # 切片 12(D6):公共模板走公共项目路径创建(全局 visibility=public
    # 已 422 指路退役)
    from tests.helpers import http_public_project_id

    ppid = await http_public_project_id(client, u1)
    tid = (await client.post(f"/api/projects/{ppid}/integration-tasks",
                             headers=u1,
                             json=_task_body("sc-fix4"))).json()["id"]
    _uid1 = await _user_id("fix_g")   # 建用户语义保留(uid2 对照持有)
    uid2 = await _user_id("fix_h")
    # 公共模板自 AC-50 起无订阅面 —— 漏网路径以**已确认**的 legacy 行
    # 直插模拟(0071:补齐固化 UID 与同意指纹,模拟确认面漏网的存量,
    # 让漏网腿撞的是转私有权闸而非内容闸)
    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as db:
        tpl = await db.get(IntegrationTask, tid)
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        drow = (await db.execute(select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == scen.scenario_id,
            ComposerRunScheme.is_default == True))).scalar_one()
        sub = IntegrationSubscription(
            template_id=tid, holder_id=uid2, state="idle", enabled=True,
            next_run_at=ir._now(),
            scheme_choice="default", scheme_id=drow.scheme_id,
            scheme_uid=str(drow.scheme_uid))
        db.add(sub)
        await db.flush()
        await ir.refresh_consent_fingerprint(db, tpl, scen, sub)
        await db.commit()
    inst_id = (await _inst(tid, uid2)).id

    r = await client.patch(f"/api/integration/tasks/{tid}", headers=u1,
                           json={"visibility": "private"})
    assert r.status_code == 200, r.text
    probe = await arm_zero_dispatch(monkeypatch)

    # 漏网路径①:转私有那一刻在跑,回 idle 后再次被认领执行
    # (HTTP 面订阅者已 404 不可见,漏网面在调度器 → 库级调度认领)
    async with db_module.SessionLocal() as db:
        row = await db.get(IntegrationSubscription, inst_id)
        row.state = "idle"      # 模拟运行结束回 idle
        await db.commit()
    ex_id, _ = await drive_live(inst_id, scheduled=True)
    await assert_gate_paused(ex_id, inst_id, reason="made_private")
    assert_zero_dispatch(probe, ex_id)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused" and inst.paused_reason == "made_private"

    # 漏网路径②:缺凭证暂停的实例,订阅者补凭证 → 复活钩子只看暂停
    # 原因拉回 idle,下拍即撞同一道闸
    async with db_module.SessionLocal() as db:
        row = await db.get(IntegrationSubscription, inst_id)
        row.state = "paused"
        row.paused_reason = "missing_credential"
        await db.commit()
    assert await ir.revive_paused_instances(uid2) == 1
    assert (await _inst(tid, uid2)).state == "idle"   # 复活钩子确实拉回了
    ex_id, _ = await drive_live(inst_id, scheduled=True)
    await assert_gate_paused(ex_id, inst_id, reason="made_private")
    assert_zero_dispatch(probe, ex_id)
    inst = await _inst(tid, uid2)
    assert inst.state == "paused" and inst.paused_reason == "made_private"


async def test_save_kind_precheck_uses_catalog_cache(
    client, plate_mock,
):
    """P3.1:kind 预检先读目录缓存 —— 目录行 kind=integration 而
    /api/system 回 sut(若走 HTTP 会被拒),声明 integration 保存成功
    即证缓存路径;目录 kind=sut 的系统声明 integration 仍拒。"""
    # 目录(b2-7 唯一访问件,30s TTL):jira 行带 kind=integration,
    # fin 行带 kind=sut;HTTP 面 system_kinds 故意与之冲突。
    plate_mock.services = [
        {"name": "jira-svc", "system": "jira", "kind": "integration"},
        {"name": "fin-svc", "system": "fin", "kind": "sut"},
    ]
    plate_mock.system_kinds = {"jira": "sut", "fin": "sut"}
    u = await register_and_login(client, "fix_i", "pw123456")

    steps = [{
        "kind": "step", "description": "x", "endpoint": "jira.search",
        "call": {"service": "jira-svc"},
        "request": {"kind": "request", "body": {}}, "strategy": [],
    }]
    r = await client.post("/api/scenarios", headers=u, json=make_draft(
        "sc-fix5", steps=steps, plate={"jira": "integration"},
        system=["jira"]))
    assert r.status_code in (200, 201), r.text   # 目录 kind 放行(非 HTTP)

    steps_fin = [{
        "kind": "step", "description": "x", "endpoint": "fin.a",
        "call": {"service": "fin-svc"},
        "request": {"kind": "request", "body": {}}, "strategy": [],
    }]
    r = await client.post("/api/scenarios", headers=u, json=make_draft(
        "sc-fix6", steps=steps_fin, plate={"fin": "integration"}))
    assert r.status_code == 422, r.text   # 目录 kind=sut → 拒(缓存口径仍拒)
    assert "meta_plate_invalid_ref" in r.text
