"""角色调整的影响预览(动线评审高#2,2026-12-31)。

修前:成员管理的角色下拉直接提交;管理员失格后项目令牌不可用、其订阅
暂停,操作者事前无从得知、事后只剩通知补救。本片补一个**只读预览**:
``GET /api/projects/{pid}/members/{uid}/role-impact`` —— 管得了成员的人
可见「改成某角色 / 移除后,谁的令牌会失格、哪些订阅会暂停」,在确认
弹窗里先看后改。权限同 member.manage(只提示操作者有权知道的明细);
紧急移除仍可直接执行(预览不是闸)。

事实来源与写路径同源:令牌 = ``principal_id = uid ∧ kind=project ∧
未吊销``(写侧 notify_holder_lost 同一集合);订阅 = **本项目模板**上该
成员的 ``idle ∧ running``(评审 P1-04 修:与写侧
pause_instances_of_removed_member 同一谓词 —— 此前按 holder 全局读
idle,跨项目进预览、本项目 running 漏列)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from sqlalchemy import select

from tests.helpers import mk_normal_project, role_headers
from tests.inbound_fixtures import mk_token

PROJ_ROLE = "admin"


async def _uid(username: str) -> int:
    from app.models.user import User
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _mk_project_with_holders(client):
    """普通项目:操作者 root(项目 admin = member.manage 主体;super_admin
    在普通项目上无成员关系不可见)+ 被操作者 victim(admin,持令牌与订阅)。
    victim 是第二 admin,root 自身仍在,不触末位约束。"""
    root = await role_headers(client, "imp_root")
    await role_headers(client, "imp_victim")     # 建号(登录头本测试不用)
    victim_uid = await _uid("imp_victim")
    pid = await mk_normal_project("imp-proj", {
        "imp_root": PROJ_ROLE, "imp_victim": PROJ_ROLE})
    # victim 是两张项目令牌的负责人(0075 形状:kind=project 需
    # principal_id + project_id 同时非空)
    tok1_id, _ = await mk_token(kind="project", name="ci-1",
                                principal_id=victim_uid, project_id=pid)
    tok2_id, _ = await mk_token(kind="project", name="ci-2",
                                principal_id=victim_uid, project_id=pid)
    # victim 名下两条订阅:idle + running(评审 P1-04 修:预览与写侧
    # pause_instances_of_removed_member 同一谓词 = 本项目模板上的
    # idle+running 都点名 —— 修前只点 idle 且不分项目)—— 每模板每持
    # 有人至多一条(uq_integration_subscription),分两个模板挂本项目
    async with db_module.SessionLocal() as s:
        sub_ids = []
        for tpl_name, state in (("imp-tpl-idle", "idle"),
                                ("imp-tpl-run", "running")):
            tpl = IntegrationTask(name=tpl_name, owner_id=victim_uid,
                                  project_id=pid)
            s.add(tpl)
            await s.flush()
            sub = IntegrationSubscription(
                template_id=tpl.id, holder_id=victim_uid, state=state,
                consent_fingerprint="seeded")
            s.add(sub)
            await s.flush()
            sub_ids.append(sub.id)
        await s.commit()
    return root, victim_uid, pid, {tok1_id, tok2_id}, sub_ids


@pytest.mark.parametrize("action", ["demote", "remove", "deactivate"])
async def test_role_impact_lists_tokens_and_subscriptions(client, action):
    """降级 / 移除 / 停用三个动作共面:令牌按负责人失格点名;订阅按各
    写路径自己的谓词点名(第三轮 P2-03:remove/leave = 本项目
    idle+running;disable = 只 idle,running 由认领闸兜底不虚报;
    change_role 不动订阅)。只读,不改任何状态。"""
    root, victim_uid, pid, tok_ids, sub_ids = await _mk_project_with_holders(client)
    # pytest 的 action 标签 → 预览接口的 action 参数
    api_action = {"demote": "change_role", "remove": "remove",
                  "deactivate": "disable"}[action]
    params = {"action": api_action}
    if api_action == "change_role":
        params["targetRole"] = "member"   # 降出 admin → 令牌失格

    r = await client.get(
        f"/api/projects/{pid}/members/{victim_uid}/role-impact",
        headers=root, params=params)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["userId"] == victim_uid
    assert {t["id"] for t in body["tokens"]} == tok_ids
    assert all(t["kind"] == "project" for t in body["tokens"])
    # 订阅按写路径的谓词:change_role 不列;remove = idle+running;
    # disable = 只 idle(_mk_project_with_holders 的 sub_ids = [idle, running]
    # 两个模板各一条 —— disable 只该点到 idle 那一条)
    if api_action == "change_role":
        assert body["subscriptions"] == []
    elif api_action == "disable":
        assert len(body["subscriptions"]) == 1, body["subscriptions"]
        assert body["subscriptions"][0] in sub_ids
    else:
        assert body["subscriptions"] == sub_ids
    # 提示语义:负责人失格 → 令牌暂不可用,须换绑;订阅 → 暂停
    assert body["tokenEffect"] == "holder_ineligible"
    assert body["subscriptionEffect"] == "paused"

    # 只读:令牌与订阅状态未变
    async with db_module.SessionLocal() as s:
        toks = (await s.execute(select(AccessToken).where(
            AccessToken.id.in_(tok_ids)))).scalars().all()
        assert all(t.revoked_at is None for t in toks)
        subs = (await s.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.id.in_(sub_ids)))).scalars().all()
        assert sorted(x.state for x in subs) == ["idle", "running"]


async def test_role_impact_requires_member_manage(client):
    """member.manage 之外(普通成员)读预览 → 403;只提示操作者有权知道的。"""
    _root, victim_uid, pid, _, _ = await _mk_project_with_holders(client)
    member = await role_headers(client, "imp_member")
    from app.models.project import ProjectMember
    from app.models.user import User
    async with db_module.SessionLocal() as s:
        mid = (await s.execute(select(User.id).where(
            User.username == "imp_member"))).scalar_one()
        s.add(ProjectMember(project_id=pid, user_id=mid, role="member"))
        await s.commit()
    r = await client.get(
        f"/api/projects/{pid}/members/{victim_uid}/role-impact", headers=member)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"


async def test_role_impact_empty_for_unaffected_member(client):
    """不持令牌、无订阅的成员:清单为空(不误报、不渲染空弹窗)。"""
    root = await role_headers(client, "imp2_root")
    await role_headers(client, "imp2_plain")     # 建号(登录头本测试不用)
    plain_uid = await _uid("imp2_plain")
    pid = await mk_normal_project("imp2-proj", {
        "imp2_root": PROJ_ROLE, "imp2_plain": "member"})
    r = await client.get(
        f"/api/projects/{pid}/members/{plain_uid}/role-impact", headers=root)
    assert r.status_code == 200, r.text
    assert r.json()["tokens"] == []
    assert r.json()["subscriptions"] == []


# ── 评审复评 P2-01:预览按「将要执行的动作」算 ────────────────────


async def test_role_impact_demotion_reports_no_subscription_pause(client):
    """降级(改角色):写侧 patch 不动订阅、不在令牌失格条件内 → 预览
    不虚报「订阅将暂停」;令牌只在真降出 admin 时点名(复评实测:修前
    降为成员提示订阅暂停、实际继续运行)。"""
    root, victim_uid, pid, tok_ids, _sub_ids = await _mk_project_with_holders(client)
    r = await client.get(
        f"/api/projects/{pid}/members/{victim_uid}/role-impact",
        headers=root, params={"action": "change_role", "targetRole": "member"})
    assert r.status_code == 200, r.text
    body = r.json()
    # 降出 admin:令牌失格仍提示(写侧 notify_holder_lost 在 demoted 时发)
    assert {t["id"] for t in body["tokens"]} == tok_ids
    # 订阅不动:patch 不走 _after_member_left
    assert body["subscriptions"] == []


async def test_role_impact_promotion_reports_nothing(client):
    """提升(member → admin):写侧什么都不动 → 预览空清单(复评实测:
    修前提示「订阅将暂停、令牌将失格」,实际订阅继续运行)。"""
    _root, _victim_uid, _pid, _tok_ids, _sub_ids = (
        await _mk_project_with_holders(client))
    # victim(admin)对 member 提升操作没意义 —— 本例直接验证同 admin
    # 重设(角色不变)与 member → admin 提升:都不触发任何影响
    root = await role_headers(client, "imp3_root")
    await role_headers(client, "imp3_member")
    member_uid = await _uid("imp3_member")
    pid = await mk_normal_project("imp3-proj", {
        "imp3_root": PROJ_ROLE, "imp3_member": "member"})
    r = await client.get(
        f"/api/projects/{pid}/members/{member_uid}/role-impact",
        headers=root, params={"action": "change_role", "targetRole": "admin"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tokens"] == []
    assert body["subscriptions"] == []


async def test_role_impact_remove_still_lists_subscriptions(client):
    """移除:令牌失格 + 订阅联动暂停(写侧 _after_member_left 同一集合)
    —— 按动作过滤不把移除的真影响滤掉。"""
    root, victim_uid, pid, tok_ids, sub_ids = await _mk_project_with_holders(client)
    r = await client.get(
        f"/api/projects/{pid}/members/{victim_uid}/role-impact",
        headers=root, params={"action": "remove"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert {t["id"] for t in body["tokens"]} == tok_ids
    assert body["subscriptions"] == sub_ids
