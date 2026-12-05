"""清理包 t · 集成任务 —— 集成模板 PATCH 的两道门。

* 模板越区(实现评审,附 E.5「越区」):``visibility=private`` 直接把模板写
  进属主的默认私有空间,而引用的场景留在项目里 —— 区锁(§11.5 同区闸)
  只在创建时生效。普通项目内的模板转私 → 422 ``scenario_not_in_project``
  (与创建闸同码同形),模板不迁区、订阅者订阅不受影响;
* A3(本包部分,归档冻结缺口 ④):集成模板 PATCH 不查项目状态 → 归档项目
  上仍可改模板。补状态门:归档 / 删除态 409 ``project_not_active``。判序
  按 R1 —— 不可见 404 先于无权 403 先于状态 409。

对照腿:私有空间模板转私(落点即所在空间,原地不动)与 active 项目上的
PATCH 照旧 200,两道门只拦各自的缺口。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask

from tests.helpers import (
    login_user,
    make_draft,
    mk_normal_template,
    register_and_login,
)
from tests.test_upc_m3_boundary_3b2 import _STEPS, _subscribe, _uid_of


async def _tpl_of(tpl_id: int) -> IntegrationTask:
    async with db_module.SessionLocal() as s:
        return await s.get(IntegrationTask, tpl_id)


async def _member_sub(tpl_id: int, member_id: int) -> IntegrationSubscription:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == member_id))).scalar_one()


async def _project_template(
    client, *, owner: str, member: str, sid: str,
) -> tuple[str, str, int, int]:
    """普通项目 + 项目内模板 + 成员订阅。返回 (owner 头, member 头, 模板
    id, 项目 id)。"""
    owner_h = await register_and_login(client, owner, "pw123456")
    await register_and_login(client, member, "pw123456")
    tid = await mk_normal_template(
        client, owner_h, owner=owner, member=member, sid=sid, steps=_STEPS)
    member_h = await login_user(client, member, "pw123456")
    r = await _subscribe(client, member_h, tid)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        pid = (await s.execute(sa.select(IntegrationTask.project_id).where(
            IntegrationTask.id == tid))).scalar_one()
    return owner_h, member_h, tid, pid


# ══ 模板越区:项目内模板转私 422 ═════════════════════════════════════

class TestProjectTemplateToPrivate:

    async def test_normal_project_template_to_private_422(self, client):
        """项目模板转私 422:模板不迁区,订阅者的订阅不被动暂停。"""
        owner_h, _m_h, tid, pid = await _project_template(
            client, owner="t9_o", member="t9_m", sid="sc-t9")
        member = await _uid_of("t9_m")

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=owner_h,
                               json={"visibility": "private"})

        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "scenario_not_in_project"
        tpl = await _tpl_of(tid)
        assert tpl.project_id == pid          # 未迁回属主默认私有空间
        sub = await _member_sub(tid, member)
        assert sub.state == "idle"
        assert sub.paused_reason == ""

    async def test_mixed_patch_fields_all_rejected(self, client):
        """转私与其他字段同批:整笔拒绝,随行的字段也不落库(422 先于
        commit,同事务零写入)。"""
        owner_h, _m_h, tid, pid = await _project_template(
            client, owner="t9_o2", member="t9_m2", sid="sc-t9b")

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=owner_h,
                               json={"visibility": "private",
                                     "name": "随行改名"})

        assert r.status_code == 422, r.text
        tpl = await _tpl_of(tid)
        assert tpl.project_id == pid
        assert tpl.name != "随行改名"

    async def test_private_space_template_to_private_still_ok(self, client):
        """对照:私有空间模板(已在属主默认空间)转私 = 原地不动,照旧
        200 —— 闸只拦普通项目内的模板。"""
        h = await register_and_login(client, "t9_priv", "pw123456")
        r = await client.post("/api/scenarios", headers=h,
                              json=make_draft("sc-t9-priv", steps=_STEPS))
        assert r.status_code in (200, 201), r.text
        r = await client.post("/api/integration/tasks", headers=h, json={
            "name": "私有模板", "scenarioId": "sc-t9-priv",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        before = (await _tpl_of(tid)).project_id

        r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                               json={"visibility": "private"})

        assert r.status_code == 200, r.text
        assert (await _tpl_of(tid)).project_id == before


# ══ A3:归档项目上 PATCH 模板 409 ════════════════════════════════════

class TestArchivedProjectPatch:

    async def test_owner_patch_archived_project_409(self, client):
        owner_h, _m_h, tid, _pid = await _project_template(
            client, owner="t9a_o", member="t9a_m", sid="sc-t9a")
        pid = (await _tpl_of(tid)).project_id
        r = await client.post(f"/api/projects/{pid}/archive", headers=owner_h)
        assert r.status_code == 200, r.text
        name_before = (await _tpl_of(tid)).name

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=owner_h, json={"name": "归档后改名"})

        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        assert (await _tpl_of(tid)).name == name_before   # 零写入

    async def test_archived_to_private_still_409(self, client):
        """归档项目上带 visibility=private:状态门(409)先于越区门(422)
        —— 归档冻结是容器级事实,先答。"""
        owner_h, _m_h, tid, _pid = await _project_template(
            client, owner="t9a2_o", member="t9a2_m", sid="sc-t9a2")
        pid = (await _tpl_of(tid)).project_id
        r = await client.post(f"/api/projects/{pid}/archive", headers=owner_h)
        assert r.status_code == 200, r.text

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=owner_h,
                               json={"visibility": "private"})

        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"

    async def test_judging_order_readonly_403_writable_409_outsider_404(self, client):
        """判序(R1):归档项目上 —— 只读成员可见但无资格 → 403(先于状态
        409);非成员不可感知 → 404(先于一切);不向无权者泄露项目状态。
        切片 1f-① 起非属主的可写成员也有管理资格(方案 D4):过门后停在
        状态门 409,不再是 403。"""
        owner_h, member_h, tid, pid = await _project_template(
            client, owner="t9a3_o", member="t9a3_m", sid="sc-t9a3")
        await register_and_login(client, "t9a3_r", "pw123456")
        readonly_h = await login_user(client, "t9a3_r", "pw123456")
        from app.models.project import ProjectMember
        from app.models.user import User

        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "t9a3_r"))).scalar_one()
            s.add(ProjectMember(project_id=pid, user_id=uid,
                                role=ProjectMember.ROLE_USER))
            await s.commit()
        await register_and_login(client, "t9a3_x", "pw123456")
        outsider_h = await login_user(client, "t9a3_x", "pw123456")
        r = await client.post(f"/api/projects/{pid}/archive", headers=owner_h)
        assert r.status_code == 200, r.text

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=readonly_h, json={"name": "只读改名"})
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "behavior_forbidden"
        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=member_h, json={"name": "成员改名"})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=outsider_h, json={"name": "外人改名"})
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "not_found"
        assert (await _tpl_of(tid)).name != "成员改名"     # 零写入

    async def test_archived_private_space_patch_409(self, client):
        """私有空间(非默认)归档同闸:空间内模板 PATCH → 409。"""
        h = await register_and_login(client, "t9a4", "pw123456")
        r = await client.post("/api/projects", headers=h, json={
            "name": "arch-t9a4", "kind": "private"})
        assert r.status_code in (200, 201), r.text
        pid = r.json()["id"]
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                              json=make_draft("sc-t9a4", steps=_STEPS))
        assert r.status_code in (200, 201), r.text
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h, json={
            "name": "空间模板", "scenarioId": "sc-t9a4",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        r = await client.post(f"/api/projects/{pid}/archive", headers=h)
        assert r.status_code == 200, r.text

        r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                               json={"name": "归档后改名"})

        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"

    async def test_active_project_patch_still_ok(self, client):
        """对照:active 项目上的 PATCH 照旧 200(状态门不误伤)。"""
        owner_h, _m_h, tid, _pid = await _project_template(
            client, owner="t9a5_o", member="t9a5_m", sid="sc-t9a5")

        r = await client.patch(f"/api/integration/tasks/{tid}",
                               headers=owner_h, json={"name": "在役改名"})

        assert r.status_code == 200, r.text
        assert (await _tpl_of(tid)).name == "在役改名"

    async def _archived_space_with_bound_template(self, client, tag: str):
        """非默认私有空间 + 挂了注册令牌的模板 + 归档。令牌绑定关系只在
        创建时定,这里直写 token_id 布景(解绑逻辑本身由既有用例覆盖,
        本类只钉状态门的判序)。返回 (属主头, 模板 id)。"""
        from tests.inbound_fixtures import mk_token

        user = f"t9u_{tag}"
        h = await register_and_login(client, user, "pw123456")
        r = await client.post("/api/projects", headers=h, json={
            "name": f"unbind-{tag}", "kind": "private"})
        assert r.status_code in (200, 201), r.text
        pid = r.json()["id"]
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                              json=make_draft(f"sc-{tag}", steps=_STEPS))
        assert r.status_code in (200, 201), r.text
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=h, json={
            "name": "挂令牌的模板", "scenarioId": f"sc-{tag}",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest"})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        uid = await _uid_of(user)
        tok_id, _plain = await mk_token(principal_id=uid)
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tid)
            tpl.token_id = tok_id
            await s.commit()
        r = await client.post(f"/api/projects/{pid}/archive", headers=h)
        assert r.status_code == 200, r.text
        return h, tid, tok_id

    async def test_unbind_alone_allowed_on_archived_project(self, client):
        """收缩类放行:归档项目上只带 tokenId=null 的 PATCH(解绑 = 停回调、
        实例暂停)照常 200,令牌解绑落库。"""
        h, tid, tok_id = await self._archived_space_with_bound_template(
            client, "ub1")
        assert (await _tpl_of(tid)).token_id == tok_id

        r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                               json={"tokenId": None})

        assert r.status_code == 200, r.text
        assert (await _tpl_of(tid)).token_id is None

    async def test_unbind_with_other_fields_still_409_on_archived(self,
                                                                   client):
        """解绑与扩张字段同批:归档项目上整体 409,令牌仍绑定(零写入)。"""
        h, tid, tok_id = await self._archived_space_with_bound_template(
            client, "ub2")

        r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                               json={"tokenId": None, "name": "顺带改名"})

        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        tpl = await _tpl_of(tid)
        assert tpl.token_id == tok_id
        assert tpl.name != "顺带改名"
