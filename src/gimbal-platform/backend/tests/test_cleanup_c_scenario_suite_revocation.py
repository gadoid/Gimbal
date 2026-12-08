"""清理包 c · 分享 / 场景 / 套件 —— 撤销面、判序与行属主显示名。

实现评审(附 B 第 0 期)钉子:

* A1 分享门补读权:行属主被移出项目后对行已不可见,发起分享 404 与
  不存在同形状(场景 / 套件两支;套件支不可见的草稿不再以 409 泄露状态);
* A5④ ``GET /scenarios/signals``:不可见场景与不存在同形状 —— 键集与
  调用者名下执行状态都不外泄;
* H2 删场景 → 引用它的活模板软删、存量订阅按 ``template_changed`` 暂停并
  通知持有人;重发布(同 id 覆盖公共副本)与 ``commit=False``(调用方
  自带模板处置)两个边界不触发软删;
* S10 直接 DELETE 公共副本走与下架端点同一撤销面:引用它的公共模板
  软删、订阅暂停、持有人通知;越属主删除入审计 + 通知维护者;原件不动;
* 行属主显示名(``owner_name``)只在属主本人保存时更新 —— 他人保存不再
  把它覆盖成「最后保存者」,请求里的 ``meta.owner`` 也不采信。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.permission import AuditLog, Notification
from app.models.project import ProjectMember
from app.services import scenario_store

from tests.execution_seed import seed_execution
from tests.helpers import (
    default_space_id,
    http_public_project_id,
    make_draft,
    mk_normal_project,
    register_and_login,
    role_headers,
)
from tests.test_upc_m3_boundary_3b2 import _sub_of, _uid_of


async def _plain_users(client, *usernames: str) -> list[dict[str, str]]:
    """注册若干默认角色账号并登录(首个一次性账号吃掉「首注自动管理员」)。"""
    await register_and_login(client, f"boot_{usernames[0]}")
    return [await register_and_login(client, name) for name in usernames]


async def _mk_scenario(client, headers: dict, sid: str) -> None:
    r = await client.post("/api/scenarios", headers=headers, json=make_draft(sid))
    assert r.status_code == 201, r.text


async def _seed_template_sub(
    *, owner: int, holder: int, name: str, project_id: int,
    scenario_id: str | None = None, suite_id: int | None = None,
) -> tuple[int, int]:
    """库级种子:引用 scenario_id / suite_id 的活模板(落在 project_id 区)
    + holder 的 idle 订阅。返回 (template_id, subscription_id)。"""
    async with db_module.SessionLocal() as s:
        tpl = IntegrationTask(
            name=f"task-{name}", owner_id=owner, project_id=project_id,
            target_type="suite" if suite_id is not None else "scenario",
            scenario_id=scenario_id, suite_id=suite_id,
            trigger_cron="*/5 * * * *", result_policy="latest")
        s.add(tpl)
        await s.flush()
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=holder, enabled=True, state="idle",
            paused_reason="", scheme_choice="default", scheme_uid="seeded",
            consent_fingerprint="seeded-fp")
        s.add(sub)
        await s.commit()
        return tpl.id, sub.id


async def _space_of(user_id: int) -> int:
    async with db_module.SessionLocal() as s:
        return await default_space_id(s, user_id)


async def _tpl_removed_at(tpl_id: int):
    async with db_module.SessionLocal() as s:
        return (await s.get(IntegrationTask, tpl_id)).removed_at


async def _notifications(user_id: int) -> list[Notification]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(Notification).where(
            Notification.user_id == user_id))).scalars().all())


async def _audits(action: str, resource_id: str) -> list[AuditLog]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(AuditLog).where(
            AuditLog.action == action,
            AuditLog.resource_id == resource_id))).scalars().all())


async def _assert_revoked(tpl_id: int, sub_id: int, holder_id: int) -> None:
    """撤销面三件套:模板软删、订阅按 template_changed 暂停、持有人收到
    「已移除」通知。"""
    assert await _tpl_removed_at(tpl_id) is not None
    sub = await _sub_of(sub_id)
    assert sub.state == "paused"
    assert sub.paused_reason == "template_changed"
    titles = [n.title or "" for n in await _notifications(holder_id)]
    assert any("已移除" in t for t in titles), titles


# ══ A1:分享门 = 可读 ∧ 属主 ═════════════════════════════════════════

class TestA1ShareReadGate:

    async def test_removed_row_owner_cannot_share_scenario(self, client):
        """行属主被移出项目:owner_id 未变、对行已不可读 → 分享 404,与
        不存在同形状(修前:属主判定通过即 201,把已不可见的内容拷走)。
        协作项目本身不开放分享:在项时是 422 的资源约束(可见才谈得上),
        被移出后读权先于它,一律 404。"""
        owner, _grantee, adm = await _plain_users(
            client, "c_a1_owner", "c_a1_grantee", "c_a1_adm")
        owner_id = await _uid_of("c_a1_owner")
        grantee_id = await _uid_of("c_a1_grantee")
        pid = await mk_normal_project("c-a1-proj", members={
            "c_a1_owner": ProjectMember.ROLE_MEMBER,
            "c_a1_adm": ProjectMember.ROLE_ADMIN})
        for sid in ("sc-c-a1-in", "sc-c-a1-out"):
            r = await client.post(f"/api/projects/{pid}/scenarios",
                                  headers=owner, json=make_draft(sid))
            assert r.status_code in (200, 201), r.text

        def _share(sid: str):
            return client.post("/api/shares", headers=owner, json={
                "resourceType": "scenario", "resourceId": sid,
                "granteeUserId": grantee_id})

        # 在项时:属主 ∧ 可读,但协作项目不开放分享 → 422(资源约束)
        r = await _share("sc-c-a1-in")
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "normal_project_share_forbidden"
        r = await client.delete(f"/api/projects/{pid}/members/{owner_id}",
                                headers=adm)
        assert r.status_code == 204, r.text
        r = await _share("sc-c-a1-out")
        assert r.status_code == 404, r.text
        assert r.json()["detail"] == "scenario_not_found"
        # 与不存在的资源同形状
        assert (await _share("sc-c-a1-nope")).status_code == 404

    async def test_removed_row_owner_cannot_share_suite(self, client):
        """套件支同款:被移出的套件属主分享 404;在项时协作项目不开放
        分享(正式套件与草稿都是 422);被移出后不可见的草稿不以 409
        suite_is_draft 泄露状态(读权先行)。"""
        owner, _grantee, adm = await _plain_users(
            client, "c_a1s_owner", "c_a1s_grantee", "c_a1s_adm")
        owner_id = await _uid_of("c_a1s_owner")
        grantee_id = await _uid_of("c_a1s_grantee")
        pid = await mk_normal_project("c-a1s-proj", members={
            "c_a1s_owner": ProjectMember.ROLE_MEMBER,
            "c_a1s_adm": ProjectMember.ROLE_ADMIN})
        # 带名创建不是草稿(空套件不可分享 → 先放一个成员);省略 name
        # = 画布草稿
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                              json=make_draft("sc-c-a1s-m"))
        assert r.status_code in (200, 201), r.text
        r = await client.post(f"/api/projects/{pid}/suites", headers=owner,
                              json={"name": "c-a1-suite", "description": ""})
        assert r.status_code == 201, r.text
        suite_id = int(r.json()["suiteId"])
        r = await client.put(f"/api/suites/{suite_id}/composition", headers=owner,
                             json={"rev": 0, "mode": "compose",
                                   "members": [{"scenarioId": "sc-c-a1s-m"}],
                                   "modeConfig": {
                                       "units": {"sc-c-a1s-m": {"ref": "order"}},
                                       "checks": []}})
        assert r.status_code == 200, r.text
        r = await client.post(f"/api/projects/{pid}/suites", headers=owner,
                              json={"description": ""})
        assert r.status_code == 201, r.text
        draft_id = r.json()["suiteId"]

        def _share(sid: int):
            return client.post("/api/shares", headers=owner, json={
                "resourceType": "suite", "resourceId": str(sid),
                "granteeUserId": grantee_id})

        # 在项时:协作项目不开放分享,正式套件与草稿同是 422(资源约束先于
        # 草稿态判定)
        for st in (suite_id, draft_id):
            r = await _share(st)
            assert r.status_code == 422, r.text
            assert r.json()["detail"]["code"] == "normal_project_share_forbidden"
        r = await client.delete(f"/api/projects/{pid}/members/{owner_id}",
                                headers=adm)
        assert r.status_code == 204, r.text
        for sid in (suite_id, draft_id):
            r = await _share(sid)
            assert r.status_code == 404, r.text
            assert r.json()["detail"] == "suite_not_found"


# ══ A5④:signals 不可见 ≡ 不存在 ═════════════════════════════════════

async def test_signals_invisible_scenario_shaped_as_missing(client):
    """carol 问 bob 的私有场景:回包与不存在的 id 逐键相同(修前带
    trendPins / schemeCount / defaultSchemeName,键集即泄露存在性;
    调用者名下若留有该场景的执行,lastRun 也会外泄)。"""
    bob, carol = await _plain_users(client, "c_sig_bob", "c_sig_carol")
    await _mk_scenario(client, bob, "sc-c-sig")
    carol_id = await _uid_of("c_sig_carol")
    async with db_module.SessionLocal() as s:
        s.add(await seed_execution(
            s, scenario_id="sc-c-sig", owner_id=carol_id,
            status="pass", total_runs=1, config_json={}))
        await s.commit()

    r = await client.get("/api/scenarios/signals",
                         params={"ids": "sc-c-sig,sc-c-missing"},
                         headers=carol)
    assert r.status_code == 200, r.text
    sig = r.json()["signals"]
    assert sig["sc-c-sig"] == {"trend": [], "lastRun": None}
    assert sig["sc-c-sig"] == sig["sc-c-missing"]

    # 对照:属主自己的查询是完整形态
    r = await client.get("/api/scenarios/signals", params={"ids": "sc-c-sig"},
                         headers=bob)
    own = r.json()["signals"]["sc-c-sig"]
    assert {"trend", "trendPins", "lastRun", "schemeCount",
            "defaultSchemeName"} <= set(own)


# ══ H2:删场景 → 引用模板随删 ════════════════════════════════════════

class TestH2DeleteRetiresTemplates:

    async def test_delete_scenario_retires_templates_and_pauses(self, client):
        """属主 DELETE 私有场景:引用它的活模板软删(卡片「已移除」),
        存量订阅按 template_changed 暂停,持有人收到通知 —— 不再留下
        悬空模板按计划反复空跑。"""
        owner, _holder = await _plain_users(client, "c_h2_owner", "c_h2_sub")
        owner_id, holder_id = await _uid_of("c_h2_owner"), await _uid_of("c_h2_sub")
        await _mk_scenario(client, owner, "sc-c-h2")
        space_id = await _space_of(owner_id)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-h2",
            project_id=space_id, scenario_id="sc-c-h2")

        r = await client.delete("/api/scenarios/sc-c-h2", headers=owner)
        assert r.status_code == 204, r.text
        assert (await client.get("/api/scenarios/sc-c-h2",
                                 headers=owner)).status_code == 404
        await _assert_revoked(tpl_id, sub_id, holder_id)

    async def test_republish_keeps_templates_of_public_copy(self, client):
        """重发布 = 同 id 覆盖公共副本内容:引用它的模板仍然有效,不软删、
        订阅不动(订阅者经指纹闸在下次执行暂停待确认)。"""
        owner, _holder = await _plain_users(client, "c_rep_owner", "c_rep_sub")
        owner_id, holder_id = await _uid_of("c_rep_owner"), await _uid_of("c_rep_sub")
        await _mk_scenario(client, owner, "sc-c-rep")
        assert (await client.post("/api/scenarios/sc-c-rep/publish",
                                  headers=owner)).status_code == 200
        pub_pid = await http_public_project_id(client, owner)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-rep",
            project_id=pub_pid, scenario_id="sc-c-rep-public")

        assert (await client.post("/api/scenarios/sc-c-rep/publish",
                                  headers=owner)).status_code == 200
        assert await _tpl_removed_at(tpl_id) is None
        assert (await _sub_of(sub_id)).state == "idle"

    async def test_delete_without_commit_leaves_templates_to_caller(
            self, client):
        """``commit=False`` 的调用方(用户处置 purge)自持事务、自带模板
        处置 —— 删除函数不替它软删(撤销面须在提交之后,独立会话)。"""
        owner, _holder = await _plain_users(client, "c_nc_owner", "c_nc_sub")
        owner_id, holder_id = await _uid_of("c_nc_owner"), await _uid_of("c_nc_sub")
        await _mk_scenario(client, owner, "sc-c-nc")
        space_id = await _space_of(owner_id)
        tpl_id, _ = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-nc",
            project_id=space_id, scenario_id="sc-c-nc")

        async with db_module.SessionLocal() as s:
            await scenario_store.delete(s, "sc-c-nc", commit=False)
            await s.commit()
        assert await _tpl_removed_at(tpl_id) is None


# ══ S10:直接 DELETE 公共副本 = 下架 ══════════════════════════════════

class TestS10DirectDeleteOfPublicCopy:

    async def test_owner_delete_runs_take_down_cascade(self, client):
        """属主直接 DELETE 公共副本:与下架端点同一撤销面 —— 引用它的
        公共模板软删、订阅暂停、持有人通知;原件不动;本人操作不入
        越属主审计。"""
        owner, _holder = await _plain_users(client, "c_s10_owner", "c_s10_sub")
        owner_id, holder_id = await _uid_of("c_s10_owner"), await _uid_of("c_s10_sub")
        await _mk_scenario(client, owner, "sc-c-s10")
        assert (await client.post("/api/scenarios/sc-c-s10/publish",
                                  headers=owner)).status_code == 200
        pub_pid = await http_public_project_id(client, owner)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-s10",
            project_id=pub_pid, scenario_id="sc-c-s10-public")

        r = await client.delete("/api/scenarios/sc-c-s10-public", headers=owner)
        assert r.status_code == 204, r.text
        assert (await client.get("/api/scenarios/sc-c-s10-public",
                                 headers=owner)).status_code == 404
        assert (await client.get("/api/scenarios/sc-c-s10",
                                 headers=owner)).status_code == 200
        await _assert_revoked(tpl_id, sub_id, holder_id)
        assert await _audits("scenario.admin_unpublish", "sc-c-s10-public") == []

    async def test_admin_delete_audits_and_notifies_maintainer(self, client):
        """Admin+ 越属主直接 DELETE 公共副本:语义是「下架」—— 入审计
        scenario.admin_unpublish、通知维护者;原件仍在维护者私有区。"""
        owner, _holder = await _plain_users(client, "c_s10a_owner", "c_s10a_sub")
        admin = await role_headers(client, "c_s10a_admin", role="admin")
        owner_id, holder_id = await _uid_of("c_s10a_owner"), await _uid_of("c_s10a_sub")
        admin_id = await _uid_of("c_s10a_admin")
        await _mk_scenario(client, owner, "sc-c-s10a")
        assert (await client.post("/api/scenarios/sc-c-s10a/publish",
                                  headers=owner)).status_code == 200
        pub_pid = await http_public_project_id(client, owner)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-s10a",
            project_id=pub_pid, scenario_id="sc-c-s10a-public")

        r = await client.delete("/api/scenarios/sc-c-s10a-public", headers=admin)
        assert r.status_code == 204, r.text
        assert (await client.get("/api/scenarios/sc-c-s10a",
                                 headers=owner)).status_code == 200
        await _assert_revoked(tpl_id, sub_id, holder_id)
        audits = await _audits("scenario.admin_unpublish", "sc-c-s10a-public")
        assert [a.actor_id for a in audits] == [admin_id]
        titles = [n.title or "" for n in await _notifications(owner_id)]
        assert any("已被下架" in t for t in titles), titles


async def _mk_published_suite(client, owner: dict, tag: str) -> tuple[int, int]:
    """私有场景 → 私有套件(单成员编排)→ 成员先发布 → 套件发布。
    返回 (原套件 id, 公共副本 id)。"""
    sid = f"sc-c-su-{tag}"
    await _mk_scenario(client, owner, sid)
    r = await client.post("/api/suites", headers=owner,
                          json={"name": f"c-su-{tag}", "description": ""})
    assert r.status_code == 201, r.text
    suite_id = int(r.json()["suiteId"])
    r = await client.put(f"/api/suites/{suite_id}/composition", headers=owner,
                         json={"rev": 0, "mode": "compose",
                               "members": [{"scenarioId": sid}],
                               "modeConfig": {"units": {sid: {"ref": "order"}},
                                              "checks": []}})
    assert r.status_code == 200, r.text
    assert (await client.post(f"/api/scenarios/{sid}/publish",
                              headers=owner)).status_code == 200
    r = await client.post(f"/api/suites/{suite_id}/publish", headers=owner)
    assert r.status_code == 200, r.text
    return suite_id, int(r.json()["suiteId"])


class TestS10DirectDeleteOfPublicSuiteCopy:

    async def test_owner_delete_runs_take_down_cascade(self, client):
        owner, _holder = await _plain_users(client, "c_su_owner", "c_su_sub")
        owner_id, holder_id = await _uid_of("c_su_owner"), await _uid_of("c_su_sub")
        orig, pub = await _mk_published_suite(client, owner, "s10")
        pub_pid = await http_public_project_id(client, owner)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-su-s10",
            project_id=pub_pid, suite_id=pub)

        r = await client.delete(f"/api/suites/{pub}", headers=owner)
        assert r.status_code == 204, r.text
        assert (await client.get(f"/api/suites/{pub}",
                                 headers=owner)).status_code == 404
        assert (await client.get(f"/api/suites/{orig}",
                                 headers=owner)).status_code == 200
        await _assert_revoked(tpl_id, sub_id, holder_id)
        assert await _audits("suite.admin_unpublish", str(orig)) == []

    async def test_admin_delete_audits_and_notifies_maintainer(self, client):
        owner, _holder = await _plain_users(client, "c_sua_owner", "c_sua_sub")
        admin = await role_headers(client, "c_sua_admin", role="admin")
        owner_id, holder_id = await _uid_of("c_sua_owner"), await _uid_of("c_sua_sub")
        admin_id = await _uid_of("c_sua_admin")
        orig, pub = await _mk_published_suite(client, owner, "s10a")
        pub_pid = await http_public_project_id(client, owner)
        tpl_id, sub_id = await _seed_template_sub(
            owner=owner_id, holder=holder_id, name="c-su-s10a",
            project_id=pub_pid, suite_id=pub)

        r = await client.delete(f"/api/suites/{pub}", headers=admin)
        assert r.status_code == 204, r.text
        assert (await client.get(f"/api/suites/{orig}",
                                 headers=owner)).status_code == 200
        await _assert_revoked(tpl_id, sub_id, holder_id)
        audits = await _audits("suite.admin_unpublish", str(orig))
        assert [a.actor_id for a in audits] == [admin_id]
        titles = [n.title or "" for n in await _notifications(owner_id)]
        assert any("Suite" in t and "已被下架" in t for t in titles), titles


# ══ 行属主显示名 ════════════════════════════════════════════════════

async def test_non_owner_save_keeps_row_owner_name(client):
    """项目内他人保存(可写成员)不把行属主显示名改成本人:``owner_id``
    与 ``owner_name`` 都跟属主走;请求里的 ``meta.owner`` 不采信;属主
    本人保存照常刷新自己的显示名。"""
    a, b = await _plain_users(client, "c_own_a", "c_own_b")
    pid = await mk_normal_project("c-own-proj", members={
        "c_own_a": ProjectMember.ROLE_MEMBER,
        "c_own_b": ProjectMember.ROLE_MEMBER})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=a,
                          json=make_draft("sc-c-own"))
    assert r.status_code in (200, 201), r.text
    assert r.json()["meta"]["owner"] == "c_own_a"

    r = await client.get("/api/scenarios/sc-c-own/draft", headers=b)
    assert r.status_code == 200, r.text
    draft = r.json()
    draft["definition"]["meta"]["owner"] = "spoofed"
    r = await client.put("/api/scenarios/sc-c-own", headers=b, json=draft)
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["owner"] == "c_own_a"
    r = await client.get("/api/scenarios/sc-c-own", headers=a)
    assert r.json()["meta"]["owner"] == "c_own_a"

    # 属主本人保存:显示名仍是自己
    r = await client.get("/api/scenarios/sc-c-own/draft", headers=a)
    r = await client.put("/api/scenarios/sc-c-own", headers=a, json=r.json())
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["owner"] == "c_own_a"
