"""集成任务详情的分块比对(页面稿 P14;第五步 5-6;迁移 0085)。

订阅读面此前只有一个整份的同意指纹,拆不出「当时确认的是哪几项」。0085 起
确认写点随指纹一起落**确认记录**(每个组块一枚 sha256 + 身份类组块的可读小抄),
``GET /api/integration/tasks/{id}/subscription/compare`` 按当前条件重算后逐块
比对。钉住:

* **纯函数**:未记录按全部组块给一遍;确认记录与指纹出自同一份投影(分块
  摘要的键 = 投影的顶层键;只记摘要的三块不进小抄);一致 / 变了 / 新出现的
  组块 / 当前算不出来四种结论;
* **确认写点落记录**:subscribe、播种、refresh_consent_fingerprint 三处;
* **读面**:刚确认 = 全部一致;主人换了修订 = 场景内容那一块变了、其余
  一致,最近执行给本订阅最新那条(派发时冻结的模板版本);旧订阅没有
  记录 = 全部未记录;没有订阅 / 别人看不见;
* **负责人变化**:项目令牌换绑负责人,注册方订阅迁到新负责人并留痕,读面带出。

布景借 test_integration_consent_fixes(普通项目模板 + 成员订阅)。
"""
from __future__ import annotations

import hashlib
import json
import uuid

from app.core import db as db_module
from app.models.execution import Execution
from app.models.integration_subscription import IntegrationSubscription
from app.models.project import Project
from app.models.user import User
from app.services import integration_context as ic
from app.services import integration_runner as ir
from sqlalchemy import select

import tests.test_scenario_composer_plate_integration as _plate_mod
from tests.helpers import register_and_login
from tests.test_integration_consent_fixes import (
    FULLS,
    _inst,
    _mk_normal_tid,
    _normal_pid,
    _subscribe,
    _user_id,
)

#: 夹具再导出(pytest 按模块命名空间收夹具;不走 import 语句,免得用例形参被
#: lint 当成「重定义未用的导入」)
plate_mock = _plate_mod.plate_mock


def _inputs(**over) -> ic.ConsentInputs:
    base: dict = {
        "scen_payload": {"definition": {"steps": [{"endpoint": "a.b", "call": {"x": 1}}],
                                        "config": {}, "meta": {"plate": {"jira": "1.0#1"}}}},
        "scheme_payload": {"serviceBindings": {"erp": {"alias": "erp-uat"}},
                           "dataSetIds": ["ds-1"], "dataSetSelection": []},
        "row_dict": None,
        "confirmation": {"triggerCron": "*/5 * * * *", "resultPolicy": "latest",
                      "targetSystem": "", "outputMapping": {}, "stateMapping": {},
                      "credentialSource": None, "schemeChoice": "default",
                      "schemeId": None, "schemeUid": None},
        "exec_config": None, "target_identity": {"templateId": 7, "revision": 1},
        "template_env": None, "alias_urls": {"jira-svc": "https://jira.example"},
        "alias_creds": {"jira-svc": "jira-reader"}, "slot_bindings": {},
        "scheme_identity": {"schemeUid": None, "revision": None, "combo": None},
        "participants": None}
    base.update(over)
    return ic.ConsentInputs(**base)


class _Cfg:
    config_id = 12
    name = "回归配置"
    revision = 4


# ── 纯函数 ───────────────────────────────────────────────────────
def test_record_and_fingerprint_share_one_projection():
    inputs = _inputs(participants={"maker": "maker-zhang"})
    projection = inputs.projection()
    assert hashlib.sha256(ir._canonical_json(projection).encode()).hexdigest() \
        == inputs.fingerprint() == ir.consent_fingerprint_of(
            inputs.scen_payload, inputs.scheme_payload, inputs.row_dict,
            inputs.confirmation["triggerCron"], inputs.alias_urls,
            alias_creds=inputs.alias_creds, slot_bindings=inputs.slot_bindings,
            scheme_identity=inputs.scheme_identity,
            target_identity=inputs.target_identity,
            confirmation=inputs.confirmation, exec_config=inputs.exec_config,
            participants=inputs.participants)
    record = inputs.consent_record(_Cfg())
    assert record["v"] == 1
    # 分块摘要的键 = 投影的顶层键(参与者只在声明了时才有)
    assert set(record["blocks"]) == set(projection) == {
        "scenario", "scheme", "scheme_identity", "target", "confirmation",
        "exec_config", "participants", "dataset_row", "cron", "base_urls",
        "alias_creds", "slot_bindings"}
    assert all(len(v) == 64 for v in record["blocks"].values())
    # 小抄:身份类组块给值,只记摘要的三块不给;执行配置的可读部分来自选择
    summary = record["summary"]
    assert set(summary) == {"scenario", "scheme", "scheme_identity", "target",
                            "confirmation", "cron", "base_urls",
                            "exec_config", "participants"}
    assert summary["exec_config"] == {"id": 12, "name": "回归配置", "revision": 4}
    assert summary["scenario"] == {"steps": 1, "plate": {"jira": "1.0#1"}}
    assert summary["participants"] == {"maker": "maker-zhang"}
    assert summary["base_urls"] == {"jira-svc": "https://jira.example"}
    assert _inputs().consent_record(None)["summary"]["exec_config"] is None
    assert "participants" not in _inputs().consent_record(None)["summary"]
    # 方案 uid 列是 Uuid:投影里是 uuid.UUID(指纹侧经 _canonical_json 的
    # default=str 变字符串),小抄同样规整成字符串 —— 不带 default 的
    # json.dumps 能过 = 能进 JSONB 列(否则播种 / 确认写点 500)
    scheme_uid = uuid.UUID("0f0e0d0c-0b0a-4909-8807-060504030201")
    record = _inputs(scheme_identity={"schemeUid": scheme_uid,
                                      "schemeRevision": 2, "combo": None},
                     participants={"maker": {"id": scheme_uid, "name": "z"}},
                     confirmation=dict(_inputs().confirmation,
                                       schemeUid=scheme_uid)).consent_record(None)
    assert record["summary"]["scheme_identity"]["schemeUid"] == str(scheme_uid)
    assert record["summary"]["confirmation"]["schemeUid"] == str(scheme_uid)
    assert record["summary"]["participants"]["maker"]["id"] == str(scheme_uid)
    json.dumps(record)


def test_consent_compare_states():
    inputs = _inputs()
    record = inputs.consent_record(_Cfg())
    same = ir.consent_compare(record, inputs.projection(),
                              ir.consent_summary(inputs.projection(), exec_cfg=_Cfg()))
    assert [b["key"] for b in same] == [k for k, _ in ir.CONSENT_BLOCK_LABELS
                                        if k != "participants"]
    assert all(b["state"] == "same" for b in same)
    by = {b["key"]: b for b in same}
    assert by["exec_config"]["confirmed"] == by["exec_config"]["current"] == {
        "id": 12, "name": "回归配置", "revision": 4}
    for key in ("dataset_row", "alias_creds", "slot_bindings"):
        assert by[key]["confirmed"] is None and by[key]["current"] is None
    assert by["cron"]["label"] == "触发周期"

    # 主人换了修订:场景内容那一块变了,其余一致;两侧小抄都给
    changed_inputs = _inputs(scen_payload={
        "definition": {"steps": [{"endpoint": "a.b", "call": {"x": 1}}],
                       "config": {}, "meta": {"plate": {"jira": "1.0#2"}}}})
    rows = {b["key"]: b for b in ir.consent_compare(
        record, changed_inputs.projection(),
        ir.consent_summary(changed_inputs.projection(), exec_cfg=_Cfg()))}
    assert rows["scenario"]["state"] == "changed"
    assert rows["scenario"]["confirmed"]["plate"] == {"jira": "1.0#1"}
    assert rows["scenario"]["current"]["plate"] == {"jira": "1.0#2"}
    assert rows["scheme"]["state"] == "same" and rows["cron"]["state"] == "same"

    # 场景后来声明了参与者:新的组块 = 变了,已确认那一侧没有
    rows = {b["key"]: b for b in ir.consent_compare(
        record, _inputs(participants={"maker": "maker-zhang"}).projection(),
        None)}
    assert rows["participants"]["state"] == "changed"
    assert rows["participants"]["confirmed"] is None
    assert rows["participants"]["label"] == "参与者映射"

    # 当前条件算不出来:全部 unresolved
    rows = ir.consent_compare(record, None, None)
    assert {b["state"] for b in rows} == {"unresolved"}
    assert all(b["current"] is None for b in rows)


def test_consent_compare_unrecorded_lists_every_block():
    rows = ir.consent_compare(None, _inputs().projection(), None)
    assert [b["key"] for b in rows] == [k for k, _ in ir.CONSENT_BLOCK_LABELS]
    assert {b["state"] for b in rows} == {"unrecorded"}
    assert all(b["confirmed"] is None for b in rows)
    # 两边都没有也是全部组块一遍(界面才有行可画)
    assert len(ir.consent_compare(None, None, None)) == 12


# ── 端点 ─────────────────────────────────────────────────────────
async def _compare(client, h, tid: int):
    return await client.get(f"/api/integration/tasks/{tid}/subscription/compare",
                            headers=h)


async def _seed_run(sub_id: int, tpl_id: int, pid: int, uid: int, name: str,
                   revision: int) -> int:
    """给订阅种一条已完成的执行(0073:派发时冻结模板版本 ``revision``)。"""
    async with db_module.SessionLocal() as s:
        puid = (await s.execute(select(Project.project_uid).where(
            Project.id == pid))).scalar_one()
        ex = Execution(
            source_type="integration_subscription", source_id=str(sub_id),
            scenario_id=None, subscription_id=sub_id, template_id=tpl_id,
            template_revision=revision, source_revision="tpl:0:fp:seed",
            principal_id_snapshot=uid, project_id_snapshot=pid,
            project_uid_snapshot=puid, owner_id=uid, owner_name=name,
            status="done", total_runs=1, passed=1, config_json={})
        s.add(ex)
        await s.commit()
        return ex.id


async def _seed_and_subscribe(client, plate_mock, *, sid: str, owner: str,
                              member: str) -> tuple[int, dict, int, int]:
    plate_mock.fulls.update(FULLS)
    h_owner = await register_and_login(client, owner, "pw123456")
    h_member = await register_and_login(client, member, "pw123456")
    tid = await _mk_normal_tid(client, h_owner, sid, {"jira": "1.0#1"},
                               owner=owner, member=member)
    assert (await _subscribe(client, h_member, tid)).status_code == 200
    return tid, h_member, await _user_id(member), await _normal_pid(f"np-{sid}")


async def test_subscribe_records_blocks_and_compare_says_same(client, plate_mock):
    tid, h_member, uid, pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp1", owner="cmp_o1", member="cmp_m1")
    sub = await _inst(tid, uid)
    assert sub.consent_blocks is not None
    # 属主自己那条订阅跑过执行:不算「本订阅的最近执行」
    owner_sub = await _inst(tid, await _user_id("cmp_o1"))
    await _seed_run(owner_sub.id, tid, pid, owner_sub.holder_id, "cmp_o1", 1)
    assert set(sub.consent_blocks["blocks"]) >= {
        "scenario", "scheme", "target", "confirmation", "cron", "base_urls"}

    r = await _compare(client, h_member, tid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["subscribed"] is True and body["recorded"] is True
    assert body["matches"] is True and body["current"]["resolvable"] is True
    assert body["current"]["fingerprint"] == sub.consent_fingerprint
    assert body["consentedAt"] is not None
    assert body["holder"]["id"] == uid and body["holder"]["name"]
    assert body["holder"]["prevId"] is None
    assert body["holder"]["prevName"] is None and body["holder"]["movedAt"] is None
    assert body["latestExecution"] is None
    states = {b["key"]: b["state"] for b in body["blocks"]}
    assert states and set(states.values()) == {"same"}
    by = {b["key"]: b for b in body["blocks"]}
    assert by["cron"]["confirmed"] == by["cron"]["current"] == "*/5 * * * *"
    assert by["scenario"]["label"] == "场景内容"
    assert by["dataset_row"]["confirmed"] is None


async def test_compare_points_at_the_changed_block(client, plate_mock):
    tid, h_member, uid, pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp2", owner="cmp_o2", member="cmp_m2")
    h_owner = await register_and_login(client, "cmp_o2", "pw123456")
    # 主人换了修订(步骤不变)
    plate_mock.lines = {"jira": [{"line": "1.0", "revisions": 2,
                                  "latest": "1.0#2"}]}
    from tests.helpers import make_draft
    from tests.test_integration_consent_fixes import ANCHORED_STEPS
    r = await client.put("/api/scenarios/sc-cmp2", headers=h_owner, json=make_draft(
        "sc-cmp2", steps=ANCHORED_STEPS, plate={"jira": "1.0#2"}, system=["jira"]))
    assert r.status_code == 200, r.text
    assert (await client.post("/api/scenarios/sc-cmp2/publish",
                              headers=h_owner)).status_code == 200
    # 本订阅跑过两次:最近执行 = 最新那条,带派发时冻结的模板版本
    sub = await _inst(tid, uid)
    await _seed_run(sub.id, tid, pid, uid, "cmp_m2", 1)
    latest_id = await _seed_run(sub.id, tid, pid, uid, "cmp_m2", 2)

    body = (await _compare(client, h_member, tid)).json()
    assert body["recorded"] is True and body["matches"] is False
    assert body["current"]["resolvable"] is True
    by = {b["key"]: b for b in body["blocks"]}
    assert by["scenario"]["state"] == "changed"
    assert by["scenario"]["confirmed"]["plate"] == {"jira": "1.0#1"}
    assert by["scenario"]["current"]["plate"] == {"jira": "1.0#2"}
    assert by["cron"]["state"] == "same" and by["scheme"]["state"] == "same"
    # 订阅行上的记录没有被读面顺手改掉(旧记录不拿现值补)
    assert (await _inst(tid, uid)).consent_blocks["summary"]["scenario"]["plate"] \
        == {"jira": "1.0#1"}
    assert body["latestExecution"]["id"] == latest_id
    assert body["latestExecution"]["templateRevision"] == 2
    assert body["latestExecution"]["status"] == "done"


async def test_legacy_subscription_without_record_is_unrecorded(client, plate_mock):
    tid, h_member, uid, _pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp3", owner="cmp_o3", member="cmp_m3")
    async with db_module.SessionLocal() as db:
        sub = await db.get(IntegrationSubscription, (await _inst(tid, uid)).id)
        sub.consent_blocks = None          # 0085 之前确认的订阅
        await db.commit()
    body = (await _compare(client, h_member, tid)).json()
    assert body["recorded"] is False and body["matches"] is True
    assert {b["state"] for b in body["blocks"]} == {"unrecorded"}
    assert all(b["confirmed"] is None for b in body["blocks"])
    # 读面不回填:记录仍是空的
    assert (await _inst(tid, uid)).consent_blocks is None


async def test_compare_unresolved_when_current_cannot_be_computed(client, plate_mock):
    """当前条件算不出来(场景没了):全部 unresolved、``resolvable`` 假 ——
    不把「算不出」说成「内容变了」;已确认一侧的小抄照给。"""
    from app.models.integration_task import IntegrationTask

    tid, h_member, _uid, _pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp7", owner="cmp_o7", member="cmp_m7")
    async with db_module.SessionLocal() as db:
        tpl = await db.get(IntegrationTask, tid)
        tpl.scenario_id = "sc-cmp7-gone"
        await db.commit()
    body = (await _compare(client, h_member, tid)).json()
    assert body["recorded"] is True and body["matches"] is False
    assert body["current"] == {"resolvable": False, "fingerprint": None,
                               "reason": "scenario_missing"}
    assert {b["state"] for b in body["blocks"]} == {"unresolved"}
    assert all(b["current"] is None for b in body["blocks"])
    by = {b["key"]: b for b in body["blocks"]}
    assert by["cron"]["confirmed"] == "*/5 * * * *"
    assert by["scenario"]["confirmed"]["plate"] == {"jira": "1.0#1"}


async def test_refresh_consent_fingerprint_records_blocks(client, plate_mock):
    from app.models.composer_scenario import ComposerScenario
    from app.models.integration_task import IntegrationTask

    tid, _h, uid, _pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp4", owner="cmp_o4", member="cmp_m4")
    async with db_module.SessionLocal() as db:
        tpl = await db.get(IntegrationTask, tid)
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
        sub = await db.get(IntegrationSubscription, (await _inst(tid, uid)).id)
        sub.consent_blocks = None
        await ir.refresh_consent_fingerprint(db, tpl, scen, sub)
        await db.commit()
    assert sub.consent_blocks is not None and sub.consent_blocks["v"] == 1


async def test_rebind_moves_registrant_subscription_and_records_holder_change(client, plate_mock):
    """换绑走真端点:属主签发项目令牌 → 发起换绑 → 新负责人(项目管理员)
    接任。注册方订阅(创建面给属主播种的那条)迁到新负责人并留痕;成员
    自己的订阅不随令牌走。"""
    from app.models.integration_task import IntegrationTask
    from app.models.project import ProjectMember

    from tests.helpers import register_and_login_as

    tid, _h, member_uid, pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp5", owner="cmp_o5", member="cmp_m5")
    old_uid = await _user_id("cmp_o5")
    h_owner = await register_and_login(client, "cmp_o5", "pw123456")
    h_new = await register_and_login_as(client, "cmp_new5", "pw123456")
    new_uid = await _user_id("cmp_new5")
    async with db_module.SessionLocal() as db:
        db.add(ProjectMember(project_id=pid, user_id=new_uid, role="admin"))
        await db.commit()
    # 属主签发一枚项目令牌;模板挂到它名下(令牌注册的模板)
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h_owner,
                          json={"name": "cmp-tok5"})
    assert r.status_code == 201, r.text
    token_id = r.json()["id"]
    async with db_module.SessionLocal() as db:
        tpl = await db.get(IntegrationTask, tid)
        tpl.token_id = token_id
        await db.commit()
    # 换绑:属主发起 → 新负责人接任(立即生效)
    r = await client.put(f"/api/projects/{pid}/tokens/{token_id}/holder",
                         headers=h_owner, json={"userId": new_uid})
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/api/projects/{pid}/tokens/{token_id}/holder/accept", headers=h_new)
    assert r.status_code == 200, r.text
    moved = await _inst(tid, new_uid)
    assert moved is not None and moved.holder_id == new_uid
    assert moved.consent_blocks is not None      # 播种时落的记录跟着迁
    assert moved.holder_prev_id == old_uid and moved.holder_moved_at is not None
    assert await _inst(tid, old_uid) is None
    # 成员自己的订阅不随令牌走(只迁注册方那条):没有留痕
    assert (await _inst(tid, member_uid)).holder_prev_id is None

    holder = (await _compare(client, h_new, tid)).json()["holder"]
    assert holder["id"] == new_uid and holder["prevId"] == old_uid
    assert holder["prevName"] == "cmp_o5" and holder["movedAt"]


async def test_compare_without_subscription_or_invisible(client, plate_mock):
    tid, _h, _uid, _pid = await _seed_and_subscribe(
        client, plate_mock, sid="sc-cmp6", owner="cmp_o6", member="cmp_m6")
    # 同项目里没订阅的人:没有订阅可比(加进项目才有可见性 —— 模板对项目成员可见)
    stranger = await register_and_login(client, "cmp_s6", "pw123456")
    async with db_module.SessionLocal() as db:
        from app.models.project import ProjectMember
        pid = await _normal_pid("np-sc-cmp6")
        sid = (await db.execute(select(User.id).where(
            User.username == "cmp_s6"))).scalar_one()
        db.add(ProjectMember(project_id=pid, user_id=sid, role="member"))
        await db.commit()
    body = (await _compare(client, stranger, tid)).json()
    assert body["subscribed"] is False and body["blocks"] == []
    # 项目外的人:不可见 404,不泄露存在性
    outsider = await register_and_login(client, "cmp_x6", "pw123456")
    assert (await _compare(client, outsider, tid)).status_code == 404
