"""清理包 a(适配与 Carry):适配写面的数据保真 / 归档冻结 / 跨所有者通知 /
批量提交读闸。

* 适配清空 ui(附 E.5 数据丢失):apply 构造草稿漏带 ui,store.update 对
  ui 没有 param_slots 那样的缺键保留 —— 存量 ui.fieldStates 被清空
  (该状态参与同意指纹)。修后草稿透传 row.payload 的 ui。
* A3(适配面):apply / 回滚经 store 直写不走 can(),归档项目照写;修后落库前
  判写目标所属项目状态,冻结 → 409 ``project_not_active``。
* 通知段必抛(附 E.5 功能缺陷):notify_cross_owner 访问 IntegrationTask
  不存在的 holder_id,必抛被提交侧吞掉;修后按订阅行取持有人。
* A5⑤(判序族):submit-batch 先比较后过闸,不可读但存在的场景经失败文案
  可探;修后逐场景先过读闸,不可读与不存在同形状。
* 顺带(9.2 守卫补形状,两处落在本包文件):submit-suite copy 模式的属主
  判定由「值在前」的等值比较改走 ``is_row_owner`` 单源;carry 写面的项目
  管理员判定改读 ``ProjectMember.ROLE_ADMIN`` —— 均为等值改写,行为不变。
"""
from __future__ import annotations

from copy import deepcopy

from app.core import db as db_module
from app.models import (
    AdaptationOp,
    IntegrationTask,
    Suite,
    SuiteMember,
    User,
)
from app.models.integration_subscription import IntegrationSubscription
from app.services import scenario_store
from app.services.adaptation_service import notify_cross_owner
from sqlalchemy import select

from .helpers import (
    default_space_id,
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
)
from .test_cleanup_a_carry_batch import (
    _VARS,
    _add_op,
    _notes,
    _open_batch,
    _project_scenario,
    _scenario_payload,
    _step,
)


async def _uid(s, username: str) -> int:
    return (await s.execute(
        select(User.id).where(User.username == username))).scalar_one()


def _patch_plate_ok(monkeypatch, diff_calls: list | None = None) -> None:
    """plate 侧打桩(适配 flow 测试同款):convert / 按修订 full 放行;差异
    接口返回零差异并记录调用。"""
    from app.services import adaptation_service, plate_client

    async def fake_convert(trial):
        return {"consumer": "gimbal", "converted": {}}

    async def fake_full_at(eid, ref):
        return {"id": eid, "request": {"declarations": [
            {"name": "amount", "path": "$.amount", "state": "form",
             "required": True},
            {"name": "flag", "path": "$.flag", "state": "form"}]}}

    async def fake_diff(system, from_ref, to_ref):
        if diff_calls is not None:
            diff_calls.append((system, from_ref, to_ref))
        return {"from": from_ref, "to": to_ref, "added": [], "removed": [],
                "changed": {}}

    monkeypatch.setattr(plate_client, "convert", fake_convert)
    monkeypatch.setattr(plate_client, "get_endpoint_full_at", fake_full_at)
    monkeypatch.setattr(adaptation_service, "plate_diff_for_adaptation",
                        fake_diff)


# ── 适配清空 ui: 应用适配 op 后 ui.fieldStates 不变 ─────────────────

async def test_apply_scenario_op_keeps_ui_field_states(client):
    """apply 构造草稿只带 definition / orchestration / assertion_registry,
    ui 缺键回落 default {} —— 存量 ui.fieldStates 被静默清空。"""
    adm = await role_headers(client, "ca_ui_adm", role="admin")
    mem = await role_headers(client, "ca_ui_mem", role="user")
    # 操作者须是目标项目的可写成员(授权体系切片 1e-③:平台 admin 另受目标
    # 项目上界约束,不再是成员就旁路)
    pid = await mk_normal_project(
        "ca-ui", {"ca_ui_mem": "member", "ca_ui_adm": "member"})
    sid = await _project_scenario(client, mem, pid, "sc-ca-ui")
    ui = {"fieldStates": {"0": {"$.amount": "carry"}}}
    async with db_module.SessionLocal() as s:
        row = await scenario_store.get_row(s, sid)
        row.payload = {**deepcopy(row.payload), "ui": ui}
        await s.commit()

    batch_id = await _open_batch(client, adm)
    op = await _add_op(client, adm, batch_id, {
        "opType": "renameVar", "scenarioId": sid,
        "payload": {"from": "amount", "to": "amt"}})
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"

    payload = await _scenario_payload(sid)
    # op 确实落了(变量改名),不是没应用
    assert payload["definition"]["config"]["vars"] == {"amt": 100, "flag": "a"}
    assert payload["ui"] == ui


# ── A3(适配面): 归档项目冻结 apply / 回滚 ───────────────────────────

async def test_apply_scenario_op_frozen_on_archived_project(client):
    """apply 经 scenario_store 直写不走 can():归档项目的场景照改。修后
    落库前判写目标所属项目 → 409 project_not_active,场景与 op 状态零
    变化;恢复后同一 op 放行。"""
    adm = await role_headers(client, "ca_a3_adm", role="admin")
    pad = await role_headers(client, "ca_a3_apad", role="user")
    mem = await role_headers(client, "ca_a3_amem", role="user")
    # 操作者同是项目的可写成员(授权体系切片 1e-③:目标项目上界先于这里
    # 要测的状态门,非成员的平台 admin 在门口就是 404)
    pid = await mk_normal_project("ca-a3-apply", {
        "ca_a3_apad": "admin", "ca_a3_amem": "member",
        "ca_a3_adm": "member"})
    sid = await _project_scenario(client, mem, pid, "sc-ca-a3-apply")
    batch_id = await _open_batch(client, adm)
    op = await _add_op(client, adm, batch_id, {
        "opType": "renameVar", "scenarioId": sid,
        "payload": {"from": "amount", "to": "amt"}})
    before = await _scenario_payload(sid)
    r = await client.post(f"/api/projects/{pid}/archive", headers=pad)
    assert r.status_code == 200, r.text

    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=adm)
    assert r.status_code == 409, r.text
    assert "project_not_active" in r.text
    assert await _scenario_payload(sid) == before
    async with db_module.SessionLocal() as s:
        assert (await s.get(AdaptationOp, op["id"])).status == "pending"

    # 恢复解冻:同一 op 放行
    r = await client.post(f"/api/projects/{pid}/restore", headers=pad)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"


async def test_rs4a_rollback_frozen_on_archived_project(client, monkeypatch):
    """RS4a 批次回滚还原场景 payload,同样不经 can():归档项目上照写。
    修后 → 409 project_not_active,场景保持提交后形态;恢复后回滚放行。
    操作者 = 项目管理员 ∧ ops.write(批次级端点的门)。"""
    pad = await role_headers(client, "ca_a3_rb", role="admin")
    pid = await mk_normal_project("ca-a3-rollback", {"ca_a3_rb": "admin"})
    sid = await _project_scenario(client, pad, pid, "sc-ca-a3-rollback",
                                  plate={"fin": "1.0#1"})
    _patch_plate_ok(monkeypatch)
    r = await client.post("/api/adaptations/submit", headers=pad, json={
        "scenarioId": sid, "ops": [], "targetRevision": "1.0#2",
        "saveMode": "direct"})
    assert r.status_code == 200, r.text
    batch_id = r.json()["batch_id"]
    submitted = await _scenario_payload(sid)
    assert submitted["definition"]["meta"]["plate"] == {"fin": "1.0#2"}

    r = await client.post(f"/api/projects/{pid}/archive", headers=pad)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=pad)
    assert r.status_code == 409, r.text
    assert "project_not_active" in r.text
    assert await _scenario_payload(sid) == submitted

    r = await client.post(f"/api/projects/{pid}/restore", headers=pad)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=pad)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rolled_back"
    payload = await _scenario_payload(sid)
    assert payload["definition"]["meta"]["plate"] == {"fin": "1.0#1"}


# ── 通知段必抛: 版本变更通知按订阅持有人发 ──────────────────────────

async def test_submit_notifies_integration_subscription_holders(
        client, monkeypatch):
    """notify_cross_owner 原取 task.holder_id(IntegrationTask 无此列)→
    AttributeError 被提交侧吞掉,引用方一条通知也没有。修后按订阅行取
    持有人;无订阅的模板回落属主(原「持有人,缺省属主」语义),有订阅的
    模板属主不收。"""
    owner = await role_headers(client, "ca_nt_own", role="user")
    await role_headers(client, "ca_nt_hld", role="user")
    await role_headers(client, "ca_nt_tpo", role="user")
    await role_headers(client, "ca_nt_solo", role="user")
    r = await client.post("/api/scenarios", headers=owner, json=make_draft(
        "sc-ca-notify", steps=[_step()], system=["fin"], vars_map=_VARS))
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as s:
        ids = {}
        for name in ("ca_nt_own", "ca_nt_hld", "ca_nt_tpo", "ca_nt_solo"):
            ids[name] = await _uid(s, name)
        with_sub = IntegrationTask(
            name="被订阅的引用模板", owner_id=ids["ca_nt_tpo"],
            scenario_id="sc-ca-notify",
            project_id=await default_space_id(s, ids["ca_nt_tpo"]))
        s.add(with_sub)
        await s.flush()
        s.add(IntegrationSubscription(template_id=with_sub.id,
                                      holder_id=ids["ca_nt_hld"]))
        s.add(IntegrationTask(
            name="无订阅的引用模板", owner_id=ids["ca_nt_solo"],
            scenario_id="sc-ca-notify",
            project_id=await default_space_id(s, ids["ca_nt_solo"])))
        await s.commit()
    _patch_plate_ok(monkeypatch)

    r = await client.post("/api/adaptations/submit", headers=owner, json={
        "scenarioId": "sc-ca-notify", "ops": [], "targetRevision": "1.0#2",
        "saveMode": "direct"})
    assert r.status_code == 200, r.text

    notes = await _notes("scenario.version_change")
    by_user = {n.user_id: n for n in notes}
    assert set(by_user) == {ids["ca_nt_hld"], ids["ca_nt_solo"]}
    assert "被订阅的引用模板" in by_user[ids["ca_nt_hld"]].body
    assert "无订阅的引用模板" in by_user[ids["ca_nt_solo"]].body


async def test_notify_cross_owner_dedupes_holder_across_templates(fresh_db):
    """服务层直证:同一持有人订了多个引用模板只收一条;无订阅的模板回落
    属主;修复前首个 task 即 AttributeError。"""
    holder = await mk_user_with_space("ca_nt_h2", role="user")
    solo = await mk_user_with_space("ca_nt_s2", role="user")
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, solo)
        t1 = IntegrationTask(name="引用模板一", owner_id=solo,
                             scenario_id="sc-ca-notify-2", project_id=space)
        t2 = IntegrationTask(name="引用模板二", owner_id=solo,
                             scenario_id="sc-ca-notify-2", project_id=space)
        t3 = IntegrationTask(name="无订阅模板", owner_id=solo,
                             scenario_id="sc-ca-notify-2", project_id=space)
        s.add_all([t1, t2, t3])
        await s.flush()
        s.add(IntegrationSubscription(template_id=t1.id, holder_id=holder))
        s.add(IntegrationSubscription(template_id=t2.id, holder_id=holder))
        await s.commit()
        sent = await notify_cross_owner(
            s, "sc-ca-notify-2", from_rev="1.0#1", to_rev="1.0#2",
            batch_id="bt-ca-notify")
    assert sent == 2
    notes = await _notes("scenario.version_change")
    assert sorted(n.user_id for n in notes) == sorted([holder, solo])
    assert "无订阅模板" in next(n for n in notes if n.user_id == solo).body


# ── A5⑤: submit-batch 先过读闸,不可见恒「不存在」 ───────────────────

async def test_submit_batch_unreadable_scenario_indistinguishable_from_missing(
        client, monkeypatch):
    """修复前 compare 先判系统数 / 版本声明、提交闸再 403:他人私有场景
    的失败文案是 not_scenario_owner(且白跑一次 plate 差异),不存在的是
    scenario_not_found —— 存在性可探。修后逐场景先过读闸,两者同形状;
    可读场景照常提交。"""
    req = await role_headers(client, "ca_sb_req", role="user")
    vic = await role_headers(client, "ca_sb_vic", role="user")
    for headers, sid in ((req, "sc-ca-sb-own"), (vic, "sc-ca-sb-priv")):
        r = await client.post("/api/scenarios", headers=headers, json=make_draft(
            sid, steps=[_step()], system=["fin"], vars_map=_VARS))
        assert r.status_code == 201, r.text
    diff_calls: list = []
    _patch_plate_ok(monkeypatch, diff_calls)

    r = await client.post("/api/adaptations/submit-batch", headers=req, json={
        "scenarioIds": ["sc-ca-sb-own", "sc-ca-sb-priv", "sc-ca-sb-missing"],
        "targetRevision": "1.0#2"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["total"], body["succeeded"], body["failed"]) == (3, 1, 2)
    items = {i["scenario_id"]: i for i in body["items"]}
    assert items["sc-ca-sb-own"]["success"] is True
    assert items["sc-ca-sb-missing"] == {
        "scenario_id": "sc-ca-sb-missing", "success": False,
        "message": "scenario_not_found: sc-ca-sb-missing"}
    assert items["sc-ca-sb-priv"] == {
        "scenario_id": "sc-ca-sb-priv", "success": False,
        "message": "scenario_not_found: sc-ca-sb-priv"}
    # 不可读场景不进比较:差异接口只为可读场景调用一次
    assert diff_calls == [("fin", "working", "1.0#2")]


# ── 顺带(9.2 守卫补形状): submit-suite copy 模式属主判定改走单源 ────

async def test_submit_suite_copy_mode_still_owner_only(client, monkeypatch):
    """copy 模式的「公共项目 ∨ 属主」收窄由等值比较改写为
    ``is_row_owner``(操作数反写的等值比较同属属主比较冻结守卫的形状),
    行为不变:可读但非属主的成员 404,属主照常 fork。"""
    owner = await role_headers(client, "ca_su_own", role="user")
    other = await role_headers(client, "ca_su_oth", role="user")
    pid = await mk_normal_project("ca-su-copy", {"ca_su_own": "admin",
                                                 "ca_su_oth": "member"})
    sid = await _project_scenario(client, owner, pid, "sc-ca-su")
    async with db_module.SessionLocal() as s:
        suite = Suite(name="ca 引用套件", owner_id=await _uid(s, "ca_su_own"),
                      description="", project_id=pid,
                      mode_config={"units": {sid: {}}})
        s.add(suite)
        await s.flush()
        s.add(SuiteMember(suite_id=suite.id, scenario_id=sid, project_id=pid,
                          sort=0))
        await s.commit()
        suite_id = suite.id
    _patch_plate_ok(monkeypatch)
    body = {"suiteId": suite_id, "targetRevision": "1.0#2", "saveMode": "copy"}

    r = await client.post("/api/adaptations/submit-suite", headers=other,
                          json=body)
    assert r.status_code == 404, r.text
    assert "suite_not_found" in r.text

    r = await client.post("/api/adaptations/submit-suite", headers=owner,
                          json=body)
    assert r.status_code == 200, r.text
    assert r.json()["new_suite_id"] not in (None, suite_id)
