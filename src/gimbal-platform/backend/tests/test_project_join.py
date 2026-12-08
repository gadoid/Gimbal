"""私有空间与协作项目补全 · 切片 3:项目目录、加入方式与加入申请(单连接)。

方案第三版「切片 3:列出协作项目 + 加入方式」的后端一半。三块:

* **目录**:`GET /projects` 在成员行之后多一段目录行 —— 进行中的普通项目
  里我不是成员的各一行 ``ProjectCatalogEntry``,键集固定(只有名称、描述、
  成员数、加入方式)。列得出不等于进得去:详情、context、成员、内容照旧
  按成员关系拒绝;``/auth/me`` 与成员行同源(AC-51)。
* **加入方式**:设置接口多一个 ``joinMode``;只有项目管理员改得了;只有
  请求里带了它,私有空间 / 公共库才回 409 ``project_kind_no_members``。
* **加入申请状态机**(逐行)::

      重复提交            → 库层部分唯一索引兜底,409
      重复点直接加入      → 成员行主键兜底,409
      申请后被手动添加    → 同一事务里关闭为 superseded
      需申请改可直接加入  → 旧申请不自动批准;本人直接加入时关闭
      申请后项目归档      → 批准被生命周期门挡住;申请保留,恢复后可批
      申请后项目删除      → 入口关闭为驳回(理由写明、无裁决人),申请人收通知
      申请人停用          → 批准时锁内复查 422
      用户删除            → 申请行级联删除

  并发那几行(两管理员同时批准、批准对撤回、直接加入对手动添加)在
  ``test_project_join_concurrency.py``。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import db as db_module
from app.models.permission import AuditLog, Notification
from app.models.project import Project, ProjectMember
from app.models.project_join_request import ProjectJoinRequest
from app.models.user import User
from app.services.project_disposal import start_disposal
from app.services.project_join import DISPOSAL_REASON
from httpx import AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from tests.helpers import role_headers

CATALOG_KEYS = {
    "id", "name", "kind", "description", "status", "memberCount",
    "joinMode", "myRole",
}
JOIN = "/api/project-join-requests"


# ── 布景与读数 ──────────────────────────────────────────────────────
async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _mk_env(name: str) -> int:
    async with db_module.SessionLocal() as db:
        from app.models.environment import Environment

        env = Environment(name=name, description="")
        db.add(env)
        await db.commit()
        return env.id


async def _set_status(pid: int, status: str) -> None:
    async with db_module.SessionLocal() as db:
        await db.execute(update(Project).where(
            Project.id == pid).values(status=status))
        await db.commit()


async def _set_active(username: str, active: bool) -> None:
    async with db_module.SessionLocal() as db:
        await db.execute(update(User).where(
            User.username == username).values(is_active=active))
        await db.commit()


async def _scene(client: AsyncClient, tag: str, *, mode: str | None = None,
                 name: str = "项目") -> SimpleNamespace:
    """ops(建项目的平台 admin,非成员)+ 两名项目管理员 + 一名普通成员
    + 两个路人,和一个普通项目。"""
    s = SimpleNamespace(tag=tag)
    s.h_ops = await role_headers(client, f"{tag}_ops", role="admin")
    s.h_pa = await role_headers(client, f"{tag}_pa", role="user")
    s.h_pb = await role_headers(client, f"{tag}_pb", role="user")
    s.h_pm = await role_headers(client, f"{tag}_pm", role="user")
    s.h_out = await role_headers(client, f"{tag}_out", role="user")
    s.h_out2 = await role_headers(client, f"{tag}_out2", role="user")
    r = await client.post("/api/projects", headers=s.h_ops, json={
        "name": f"{tag}-{name}", "kind": "normal",
        "firstAdminUserId": await _uid(f"{tag}_pa")})
    assert r.status_code == 201, r.text
    s.pid = r.json()["id"]
    for who, role in (("pb", "admin"), ("pm", "member")):
        r = await client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                              json={"userId": await _uid(f"{tag}_{who}"),
                                    "role": role})
        assert r.status_code == 201, r.text
    if mode is not None:
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": mode})
        assert r.status_code == 200, r.text
    return s


async def _apply(client: AsyncClient, headers: dict, pid: int):
    return await client.post(JOIN, headers=headers, json={"projectId": pid})


async def _requests(pid: int) -> list[tuple]:
    """项目里的申请行:(id, 申请人 id, 状态, 角色, 理由),按 id 升序。"""
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(select(
            ProjectJoinRequest.id, ProjectJoinRequest.user_id,
            ProjectJoinRequest.status, ProjectJoinRequest.role,
            ProjectJoinRequest.reason).where(
            ProjectJoinRequest.project_id == pid).order_by(
            ProjectJoinRequest.id))).all()
    return [tuple(r) for r in rows]


async def _role_of(pid: int, username: str) -> str | None:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(ProjectMember.role).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == await _uid(username)))).scalar_one_or_none()


async def _notified(username: str, type_: str) -> int:
    async with db_module.SessionLocal() as db:
        return len((await db.execute(select(Notification.id).where(
            Notification.user_id == await _uid(username),
            Notification.type == type_))).scalars().all())


async def _note_texts(username: str, type_: str) -> list[dict]:
    """某人收到的某一型通知(id 升序):标题、正文、链接。"""
    uid = await _uid(username)
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(select(Notification).where(
            Notification.user_id == uid, Notification.type == type_)
            .order_by(Notification.id))).scalars().all()
    return [{"title": n.title, "body": n.body, "link": n.link} for n in rows]


async def _admin_admin(client: AsyncClient, s: SimpleNamespace, tag: str) -> dict:
    """既是项目管理员、又是平台 admin 的用户(删普通项目两个身份都要有)。"""
    h = await role_headers(client, f"{tag}_pad", role="admin")
    r = await client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                          json={"userId": await _uid(f"{tag}_pad"), "role": "admin"})
    assert r.status_code == 201, r.text
    return h


async def _audits(action: str, pid: int, **want) -> list[dict]:
    """项目上的审计行(action + 资源 id),只留 detail 里带 ``want`` 这几项的。
    resource_name 是 record 统一补的快照,不是调用方给的 detail。"""
    async with db_module.SessionLocal() as db:
        rows = (await db.execute(select(AuditLog).where(
            AuditLog.action == action,
            AuditLog.resource_id == str(pid)).order_by(AuditLog.id))).scalars().all()
    out = []
    for a in rows:
        detail = {k: v for k, v in (a.detail or {}).items()
                  if k != "resource_name"}
        if all(detail.get(k) == v for k, v in want.items()):
            out.append({"actor": a.actor_id, **detail})
    return out


def _catalog(rows: list[dict]) -> list[dict]:
    return [r for r in rows if "behaviors" not in r]


def _member_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if "behaviors" in r]


# ══ 目录 ════════════════════════════════════════════════════════════
class TestCatalog:

    async def test_non_member_sees_catalog_rows_with_exact_keys(
            self, client: AsyncClient):
        s = await _scene(client, "cat1")
        other = await _scene(client, "cat2")
        r = await client.get("/api/projects", headers=s.h_out)
        assert r.status_code == 200, r.text
        rows = r.json()
        # 成员行在前(公共置顶 + 自己的默认空间),目录行在后(按 id)
        assert [x["kind"] for x in _member_rows(rows)] == ["public", "private"]
        catalog = _catalog(rows)
        assert [x["id"] for x in catalog] == [s.pid, other.pid]
        assert {x["name"] for x in catalog} == {"cat1-项目", "cat2-项目"}
        for row in catalog:
            assert set(row) == CATALOG_KEYS
            assert row["kind"] == "normal" and row["status"] == "active"
            assert row["joinMode"] == "apply"        # 默认需申请
            assert row["myRole"] is None
            assert row["description"] == ""
        assert {x["memberCount"] for x in catalog} == {3}

    async def test_member_row_keeps_full_shape_and_carries_join_mode(
            self, client: AsyncClient):
        s = await _scene(client, "cat3")
        other = await _scene(client, "cat4")
        await client.patch(f"/api/projects/{other.pid}/settings",
                           headers=other.h_pa, json={"joinMode": "direct"})
        r = await client.get("/api/projects", headers=s.h_pm)
        mine = next(x for x in _member_rows(r.json()) if x["id"] == s.pid)
        assert mine["joinMode"] == "apply" and mine["myRole"] == "member"
        assert "behaviors" in mine and "scenarioCount" in mine
        # 我是 A 的成员、不是 B 的成员:B 只以目录行出现,带上它的加入方式
        assert [(x["id"], x["joinMode"]) for x in _catalog(r.json())] == [
            (other.pid, "direct")]
        assert set(_catalog(r.json())[0]) == CATALOG_KEYS

    async def test_archived_and_closing_projects_are_not_listed(
            self, client: AsyncClient):
        s = await _scene(client, "cat5")
        gone = await _scene(client, "cat6")
        closing = await _scene(client, "cat7")
        r = await client.post(f"/api/projects/{gone.pid}/archive",
                              headers=gone.h_pa)
        assert r.status_code == 200, r.text
        await _set_status(closing.pid, "deleting")
        rows = (await client.get("/api/projects", headers=s.h_out)).json()
        assert [x["id"] for x in _catalog(rows)] == [s.pid]
        # 成员自己仍看得到归档的项目(成员行不因归档消失)
        rows = (await client.get("/api/projects", headers=gone.h_pm)).json()
        assert gone.pid in [x["id"] for x in _member_rows(rows)]

    async def test_private_spaces_never_become_catalog_rows(
            self, client: AsyncClient):
        s = await _scene(client, "cat8")
        r = await client.post("/api/projects", headers=s.h_pa, json={
            "name": "第二空间", "kind": "private"})
        assert r.status_code == 201, r.text
        rows = (await client.get("/api/projects", headers=s.h_out)).json()
        assert all(x["kind"] == "normal" for x in _catalog(rows))
        assert "第二空间" not in {x["name"] for x in rows}

    async def test_catalog_row_does_not_grant_access(self, client: AsyncClient):
        s = await _scene(client, "cat9")
        base = f"/api/projects/{s.pid}"
        # 路人与平台 admin(非成员)同 404;走统一门的带 not_found 码
        for who in (s.h_out, s.h_ops):
            for path in (f"{base}", f"{base}/context", f"{base}/members",
                         f"{base}/join-requests"):
                r = await client.get(path, headers=who)
                assert r.status_code == 404, (path, r.text)
                assert r.json()["detail"]["code"] == "not_found"
            for path in (f"{base}/scenarios", f"{base}/suites"):
                assert (await client.get(path, headers=who)).status_code == 404

    async def test_auth_me_matches_member_rows_not_catalog(
            self, client: AsyncClient):
        """AC-51 在目录行存在时仍成立:/auth/me、详情、context 与成员行同源。"""
        s = await _scene(client, "cat10")
        await _scene(client, "cat11")
        me = (await client.get("/api/auth/me", headers=s.h_pm)).json()
        ids_me = {p["id"] for p in me["projects"]}
        rows = (await client.get("/api/projects", headers=s.h_pm)).json()
        assert ids_me == {p["id"] for p in _member_rows(rows)}
        assert not ids_me & {p["id"] for p in _catalog(rows)}
        for pid in ids_me:
            assert (await client.get(
                f"/api/projects/{pid}", headers=s.h_pm)).status_code == 200

    async def test_join_mode_is_none_for_private_and_public(
            self, client: AsyncClient):
        s = await _scene(client, "cat12")
        rows = (await client.get("/api/projects", headers=s.h_pa)).json()
        by_id = {x["id"]: x for x in _member_rows(rows)}
        assert by_id[s.pid]["joinMode"] == "apply"
        assert all(x["joinMode"] is None for x in _member_rows(rows)
                   if x["kind"] in ("private", "public"))
        for pid in (x["id"] for x in _member_rows(rows)
                    if x["kind"] in ("private", "public")):
            r = await client.get(f"/api/projects/{pid}/settings", headers=s.h_pa)
            assert r.status_code in (200, 403), r.text
            if r.status_code == 200:
                assert r.json()["joinMode"] is None


# ══ 加入方式(设置接口)══════════════════════════════════════════════
class TestJoinModeSettings:

    async def test_only_project_admin_can_change_it(self, client: AsyncClient):
        s = await _scene(client, "jm1")
        r = await client.get(f"/api/projects/{s.pid}/settings", headers=s.h_pm)
        assert r.json()["joinMode"] == "apply"
        for who, code, status in ((s.h_pm, "behavior_forbidden", 403),
                                  (s.h_out, "not_found", 404),
                                  (s.h_ops, "not_found", 404)):
            r = await client.patch(f"/api/projects/{s.pid}/settings",
                                   headers=who, json={"joinMode": "direct"})
            assert r.status_code == status, r.text
            assert r.json()["detail"]["code"] == code
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": "direct"})
        assert r.status_code == 200, r.text
        assert r.json()["joinMode"] == "direct"
        assert (await client.get(f"/api/projects/{s.pid}/settings",
                                 headers=s.h_pm)).json()["joinMode"] == "direct"
        # 改回需申请
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pb, json={"joinMode": "apply"})
        assert r.status_code == 200 and r.json()["joinMode"] == "apply"

    async def test_change_is_audited(self, client: AsyncClient):
        """改加入方式留一条审计,detail 记改成的值与操作者。"""
        s = await _scene(client, "jm8")
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": "direct"})
        assert r.status_code == 200, r.text
        assert await _audits("project.settings_patched", s.pid) == [{
            "actor": await _uid("jm8_pa"), "joinMode": "direct"}]

    async def test_unknown_value_rejected_by_api_and_db(
            self, client: AsyncClient):
        s = await _scene(client, "jm2")
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": "open"})
        assert r.status_code == 422, r.text
        async with db_module.SessionLocal() as db:
            with pytest.raises(IntegrityError):
                await db.execute(update(Project).where(
                    Project.id == s.pid).values(join_mode="open"))
                await db.commit()
            await db.rollback()

    async def test_private_space_default_env_still_patchable(
            self, client: AsyncClient):
        """回归:私有空间照常能改默认环境;不带 joinMode 的请求不碰新约束。"""
        owner = await role_headers(client, "jm3_o", role="user")
        r = await client.post("/api/projects", headers=owner, json={
            "name": "jm3-空间", "kind": "private"})
        pid = r.json()["id"]
        env = await _mk_env("jm3-env")
        r = await client.patch(f"/api/projects/{pid}/settings", headers=owner,
                               json={"defaultEnvironmentId": env})
        assert r.status_code == 200, r.text
        assert r.json()["defaultEnvironmentId"] == env
        assert r.json()["joinMode"] is None

    async def test_private_space_rejects_join_mode_and_changes_nothing(
            self, client: AsyncClient):
        owner = await role_headers(client, "jm4_o", role="user")
        r = await client.post("/api/projects", headers=owner, json={
            "name": "jm4-空间", "kind": "private"})
        pid = r.json()["id"]
        env = await _mk_env("jm4-env")
        # 两个都带:409,默认环境也没被改动
        r = await client.patch(f"/api/projects/{pid}/settings", headers=owner,
                               json={"joinMode": "direct",
                                     "defaultEnvironmentId": env})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_kind_no_members"
        r = await client.patch(f"/api/projects/{pid}/settings", headers=owner,
                               json={"joinMode": "direct"})
        assert r.status_code == 409, r.text
        r = await client.get(f"/api/projects/{pid}/settings", headers=owner)
        assert r.json()["defaultEnvironmentId"] is None

    async def test_public_project_rejects_join_mode(self, client: AsyncClient):
        async with db_module.SessionLocal() as db:
            pub = (await db.execute(select(Project.id).where(
                Project.kind == "public"))).scalar_one()
        h_super = await role_headers(client, "jm5_super", role="super_admin")
        r = await client.patch(f"/api/projects/{pub}/settings", headers=h_super,
                               json={"joinMode": "direct"})
        assert r.status_code == 409, r.text          # 容器约束先于能力门
        assert r.json()["detail"]["code"] == "project_kind_no_members"
        r = await client.patch(f"/api/projects/{pub}/settings", headers=h_super,
                               json={})
        assert r.status_code == 403, r.text          # 旧行为不变(能力门)

    async def test_archived_project_cannot_change_it(self, client: AsyncClient):
        s = await _scene(client, "jm6")
        r = await client.post(f"/api/projects/{s.pid}/archive", headers=s.h_pa)
        assert r.status_code == 200, r.text
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": "direct"})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"

    async def test_null_join_mode_is_a_noop(self, client: AsyncClient):
        s = await _scene(client, "jm7", mode="direct")
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": None})
        assert r.status_code == 200 and r.json()["joinMode"] == "direct"


# ══ 需申请 ══════════════════════════════════════════════════════════
class TestApply:

    async def test_apply_creates_pending_request_and_notifies_admins(
            self, client: AsyncClient):
        s = await _scene(client, "ap1")
        r = await _apply(client, s.h_out, s.pid)
        assert r.status_code == 201, r.text
        assert r.json() == {"projectId": s.pid, "outcome": "pending"}
        rows = await _requests(s.pid)
        assert len(rows) == 1
        assert rows[0][1:] == (await _uid("ap1_out"), "pending", None, "")
        assert await _role_of(s.pid, "ap1_out") is None
        # 通知:两名项目管理员各一份,普通成员与申请人没有
        assert await _notified("ap1_pa", "project_join.pending") == 1
        assert await _notified("ap1_pb", "project_join.pending") == 1
        assert await _notified("ap1_pm", "project_join.pending") == 0
        assert await _notified("ap1_out", "project_join.pending") == 0
        # 我的申请:每项目最新一条
        r = await client.get(JOIN, headers=s.h_out)
        assert r.status_code == 200, r.text
        assert [(x["projectId"], x["projectName"], x["status"])
                for x in r.json()] == [(s.pid, "ap1-项目", "pending")]

    async def test_duplicate_pending_is_409(self, client: AsyncClient):
        s = await _scene(client, "ap2")
        assert (await _apply(client, s.h_out, s.pid)).status_code == 201
        r = await _apply(client, s.h_out, s.pid)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "join_request_exists"
        assert len(await _requests(s.pid)) == 1

    async def test_member_cannot_apply(self, client: AsyncClient):
        s = await _scene(client, "ap3")
        r = await _apply(client, s.h_pm, s.pid)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "member_exists"
        assert await _requests(s.pid) == []

    @pytest.mark.parametrize("target", ["missing", "private", "public",
                                        "archived"])
    async def test_join_entry_validations(self, client: AsyncClient, target):
        s = await _scene(client, "ap4")
        pid = {"missing": 999999,
               "private": await _private_space_of("ap4_pa"),
               "public": await _public_pid(),
               "archived": s.pid}[target]
        if target == "archived":
            r = await client.post(f"/api/projects/{pid}/archive",
                                  headers=s.h_pa)
            assert r.status_code == 200, r.text
        r = await _apply(client, s.h_out, pid)
        if target == "archived":
            assert r.status_code == 409, r.text
            assert r.json()["detail"]["code"] == "project_not_active"
        else:
            assert r.status_code == 404, r.text
            assert r.json()["detail"]["code"] == "not_found"
        assert await _requests(pid) == []

    async def test_join_entry_requires_login(self, client: AsyncClient):
        s = await _scene(client, "ap5")
        r = await client.post(JOIN, json={"projectId": s.pid})   # 不带登录头
        assert r.status_code == 401, r.text

    async def test_system_account_cannot_join(self, client: AsyncClient):
        from app.core.security import create_access_token

        s = await _scene(client, "ap6")
        async with db_module.SessionLocal() as db:
            db.add(User(username="ap6_sys", display_name="系统",
                        password_hash="!", is_system=True))
            await db.commit()
            sys_uid = (await db.execute(select(User.id).where(
                User.username == "ap6_sys"))).scalar_one()
        token = create_access_token(subject=sys_uid, tv=0)
        r = await client.post(JOIN, headers={"Authorization": f"Bearer {token}"},
                              json={"projectId": s.pid})
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "forbidden"
        assert await _requests(s.pid) == []

    async def test_withdraw_then_reapply(self, client: AsyncClient):
        s = await _scene(client, "ap7")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        r = await client.post(f"{JOIN}/{rid}/withdraw", headers=s.h_out)
        assert r.status_code == 200 and r.json()["status"] == "withdrawn"
        r = await client.post(f"{JOIN}/{rid}/withdraw", headers=s.h_out)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"
        # 撤回后不能再被批准
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pa, json={})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"
        assert await _role_of(s.pid, "ap7_out") is None
        # 重新申请落新行;「我的申请」只回最新一条
        assert (await _apply(client, s.h_out, s.pid)).status_code == 201
        assert [x[2] for x in await _requests(s.pid)] == ["withdrawn", "pending"]
        r = await client.get(JOIN, headers=s.h_out)
        assert [x["status"] for x in r.json()] == ["pending"]

    async def test_withdraw_only_by_applicant(self, client: AsyncClient):
        s = await _scene(client, "ap8")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        for who in (s.h_pa, s.h_pm):
            r = await client.post(f"{JOIN}/{rid}/withdraw", headers=who)
            assert r.status_code == 404, r.text
        assert (await _requests(s.pid))[0][2] == "pending"
        r = await client.post(f"{JOIN}/999999/withdraw", headers=s.h_out)
        assert r.status_code == 404, r.text

    async def test_rejected_reason_is_visible_until_reapply(
            self, client: AsyncClient):
        s = await _scene(client, "ap9")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/reject",
                              headers=s.h_pa, json={"reason": "人够了"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "rejected" and r.json()["reason"] == "人够了"
        assert await _notified("ap9_out", "project_join.rejected") == 1
        assert await _audits("project.join_request_rejected", s.pid) == [
            {"actor": await _uid("ap9_pa"), "userId": await _uid("ap9_out"),
             "requestId": rid, "reason": "人够了"}]
        assert await _role_of(s.pid, "ap9_out") is None
        r = await client.get(JOIN, headers=s.h_out)
        assert [(x["status"], x["reason"]) for x in r.json()] == [
            ("rejected", "人够了")]
        # 被驳回的人可以重新申请;之后不再显示旧的驳回理由
        assert (await _apply(client, s.h_out, s.pid)).status_code == 201
        r = await client.get(JOIN, headers=s.h_out)
        assert [(x["status"], x["reason"]) for x in r.json()] == [("pending", "")]

    async def test_my_requests_return_latest_per_project(self, client: AsyncClient):
        s1 = await _scene(client, "ap10a", name="甲")
        s2 = await _scene(client, "ap10b", name="乙")
        me = s1.h_out                        # 同一个路人对两个项目各申请
        await _apply(client, me, s1.pid)
        await _apply(client, me, s2.pid)
        rid1 = (await _requests(s1.pid))[0][0]
        await client.post(f"{JOIN}/{rid1}/withdraw", headers=me)
        await _apply(client, me, s1.pid)
        r = await client.get(JOIN, headers=me)
        body = r.json()
        assert sorted(x["projectName"] for x in body) == ["ap10a-甲", "ap10b-乙"]
        assert all(x["status"] == "pending" for x in body)
        assert len(body) == 2            # 甲只回最新的一条
        assert [x["id"] for x in body] == sorted(
            (x["id"] for x in body), reverse=True)

    async def test_requests_cascade_on_user_and_project_delete(
            self, client: AsyncClient):
        s = await _scene(client, "ap11")
        t = await _scene(client, "ap12")
        await _apply(client, s.h_out, s.pid)
        await _apply(client, t.h_out, t.pid)
        async with db_module.SessionLocal() as db:
            await db.execute(delete(Project).where(Project.id == t.pid))
            await db.commit()
        assert await _requests(t.pid) == []
        # 删用户:先清掉名下的私有空间(空间属主的外键不级联),再删用户行
        async with db_module.SessionLocal() as db:
            out_uid = await _uid("ap11_out")
            await db.execute(delete(Project).where(Project.owner_id == out_uid))
            await db.execute(delete(User).where(User.id == out_uid))
            await db.commit()
        assert await _requests(s.pid) == []

    async def test_pending_unique_index_is_db_authority(self, client: AsyncClient):
        s = await _scene(client, "ap13")
        out_uid = await _uid("ap13_out")
        async with db_module.SessionLocal() as db:
            db.add(ProjectJoinRequest(project_id=s.pid, user_id=out_uid))
            await db.commit()
            db.add(ProjectJoinRequest(project_id=s.pid, user_id=out_uid))
            with pytest.raises(IntegrityError):
                await db.commit()
            await db.rollback()
            # 旧行不再是待审批后,新的待审批行可以落
            await db.execute(update(ProjectJoinRequest).where(
                ProjectJoinRequest.project_id == s.pid).values(
                status="rejected"))
            await db.commit()
            db.add(ProjectJoinRequest(project_id=s.pid, user_id=out_uid))
            await db.commit()
        assert [x[2] for x in await _requests(s.pid)] == ["rejected", "pending"]


# ══ 批准 ════════════════════════════════════════════════════════════
class TestApprove:

    async def test_approve_adds_readonly_member_once(self, client: AsyncClient):
        s = await _scene(client, "ok1")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pb, json={})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "approved" and r.json()["role"] == "user"
        assert await _role_of(s.pid, "ok1_out") == "user"
        assert await _requests(s.pid) == [(rid, await _uid("ok1_out"),
                                           "approved", "user", "")]
        # 成员行、审计、通知各一份
        assert await _audits("project.member_added", s.pid,
                             userId=await _uid("ok1_out")) == [{
            "actor": await _uid("ok1_pb"), "userId": await _uid("ok1_out"),
            "role": "user", "via": "join_request", "requestId": rid}]
        assert await _notified("ok1_out", "project_join.approved") == 1
        # 申请人的「我的申请」与裁决面都反映结果;申请人现在读得到项目
        r = await client.get(JOIN, headers=s.h_out)
        assert [(x["status"], x["role"]) for x in r.json()] == [("approved", "user")]
        r = await client.get(f"/api/projects/{s.pid}", headers=s.h_out)
        assert r.status_code == 200 and r.json()["myRole"] == "user"
        r = await client.get(f"/api/projects/{s.pid}/join-requests",
                             headers=s.h_pa)
        assert r.json() == []

    @pytest.mark.parametrize("role", ["member", "admin"])
    async def test_approve_with_explicit_role(self, client: AsyncClient, role):
        s = await _scene(client, f"ok2_{role}")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pa, json={"role": role})
        assert r.status_code == 200 and r.json()["role"] == role
        assert await _role_of(s.pid, f"ok2_{role}_out") == role

    async def test_second_approve_is_409_and_leaves_no_duplicates(
            self, client: AsyncClient):
        s = await _scene(client, "ok3")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        url = f"/api/projects/{s.pid}/join-requests/{rid}/approve"
        assert (await client.post(url, headers=s.h_pa, json={})).status_code == 200
        r = await client.post(url, headers=s.h_pb, json={})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"
        assert len(await _audits("project.member_added", s.pid,
                                 via="join_request")) == 1
        assert await _notified("ok3_out", "project_join.approved") == 1
        r = await client.post(url.replace("approve", "reject"), headers=s.h_pb,
                              json={"reason": "晚了"})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"

    async def test_deactivated_applicant_cannot_be_approved(
            self, client: AsyncClient):
        s = await _scene(client, "ok4")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        await _set_active("ok4_out", False)
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pa, json={})
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "member_invalid"
        assert await _role_of(s.pid, "ok4_out") is None
        assert (await _requests(s.pid))[0][2] == "pending"    # 申请还在,可以驳回

    async def test_archived_project_blocks_approve_until_restored(
            self, client: AsyncClient):
        s = await _scene(client, "ok5")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        url = f"/api/projects/{s.pid}/join-requests/{rid}/approve"
        r = await client.post(f"/api/projects/{s.pid}/archive", headers=s.h_pa)
        assert r.status_code == 200, r.text
        r = await client.post(url, headers=s.h_pa, json={})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "project_not_active"
        assert (await _requests(s.pid))[0][2] == "pending"    # 申请保留
        assert (await client.post(f"/api/projects/{s.pid}/restore",
                                  headers=s.h_pa)).status_code == 200
        assert (await client.post(url, headers=s.h_pa, json={})).status_code == 200

    async def test_approve_notification_names_the_role_the_way_the_ui_does(
            self, client: AsyncClient):
        """通知里的项目角色叫法与界面同一口径(称谓单点,D11 的后端那一半):
        ``member`` 叫「开发者」;另两个角色原本就一致。"""
        for i, (role, label) in enumerate(
                [("member", "开发者"), ("admin", "项目管理员"), ("user", "只读成员")]):
            s = await _scene(client, f"lbl{i}")
            await _apply(client, s.h_out, s.pid)
            rid = (await _requests(s.pid))[0][0]
            r = await client.post(
                f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                headers=s.h_pa, json={"role": role})
            assert r.status_code == 200, r.text
            assert await _note_texts(f"lbl{i}_out", "project_join.approved") == [{
                "title": "加入项目申请已批准",
                "body": f"你已成为项目「lbl{i}-项目」的{label}",
                "link": f"/projects/{s.pid}"}]

    async def test_deleting_the_project_closes_pending_requests_and_tells_applicants(
            self, client: AsyncClient):
        """行为稿 H6 的另一半:项目进入删除流程,待审批的加入申请随之关闭 ——
        驳回态、理由写明原因、没有裁决人;申请人各收一条通知;删除入口的
        审计记关闭条数。只动待审批的:已撤回的申请原样留着。不再挂到
        管理员裁决时才 409。"""
        s = await _scene(client, "dj1")
        # out 申请后撤回;out2 的申请待审批
        await _apply(client, s.h_out, s.pid)
        r_withdrawn = (await _requests(s.pid))[0][0]
        assert (await client.post(f"{JOIN}/{r_withdrawn}/withdraw",
                                  headers=s.h_out)).status_code == 200
        await _apply(client, s.h_out2, s.pid)
        r_pending = (await _requests(s.pid))[1][0]
        # 只跑入口事务(不推进管线):项目停在 deleting,申请行留在库里看得见
        out, pa_id = await _uid("dj1_out"), await _uid("dj1_pa")
        async with db_module.SessionLocal() as db:
            proj = await db.get(Project, s.pid, with_for_update=True)
            await start_disposal(db, await db.get(User, pa_id), proj)
            await db.commit()
        assert await _requests(s.pid) == [
            (r_withdrawn, out, "withdrawn", None, ""),
            (r_pending, await _uid("dj1_out2"), "rejected", None, DISPOSAL_REASON)]
        async with db_module.SessionLocal() as db:
            rows = {rid: (decider, decided) for rid, decider, decided in (await db.execute(
                select(ProjectJoinRequest.id, ProjectJoinRequest.decided_by,
                       ProjectJoinRequest.decided_at)
                .where(ProjectJoinRequest.project_id == s.pid))).all()}
        # 系统关闭:有裁决时间、没有裁决人;撤回那一行的裁决人仍是申请人本人
        assert rows[r_pending][0] is None and rows[r_pending][1] is not None
        assert rows[r_withdrawn][0] == out
        told = {"title": "加入项目申请已关闭",
                "body": "项目「dj1-项目」已进入删除流程,你的加入申请已关闭",
                "link": "/projects"}
        assert await _note_texts("dj1_out2", "project_join.rejected") == [told]
        # 撤回过的人与项目管理员都不收
        assert await _note_texts("dj1_out", "project_join.rejected") == []
        assert await _note_texts("dj1_pa", "project_join.rejected") == []
        assert await _note_texts("dj1_pb", "project_join.rejected") == []
        (row,) = await _audits("project.delete_started", s.pid)
        assert row["joinRequestsClosed"] == 1 and row["actor"] == pa_id
        # 关了就是关了:管理员再批是 409,不会冒出成员行
        r = await client.post(
            f"/api/projects/{s.pid}/join-requests/{r_pending}/approve",
            headers=s.h_pa, json={})
        assert r.status_code == 409, r.text
        assert await _role_of(s.pid, "dj1_out2") is None

    async def test_delete_endpoint_leaves_no_pending_request_behind(
            self, client: AsyncClient):
        """走真实端点:删除被受理后不再有待审批的申请,通知与审计留下;
        没有待审批申请时入口审计记 0。"""
        s = await _scene(client, "dj2")
        h_pad = await _admin_admin(client, s, "dj2")
        await _apply(client, s.h_out, s.pid)
        r = await client.delete(f"/api/projects/{s.pid}", headers=h_pad)
        assert r.status_code == 204, r.text
        # 清空的项目当场物理删除,申请行随项目级联;即使还没删到,也没有 pending
        assert all(x[2] == "rejected" for x in await _requests(s.pid))
        assert await _note_texts("dj2_out", "project_join.rejected") == [{
            "title": "加入项目申请已关闭",
            "body": "项目「dj2-项目」已进入删除流程,你的加入申请已关闭",
            "link": "/projects"}]
        (row,) = await _audits("project.delete_started", s.pid)
        assert row["joinRequestsClosed"] == 1

        t = await _scene(client, "dj3")
        h_pad = await _admin_admin(client, t, "dj3")
        assert (await client.delete(f"/api/projects/{t.pid}",
                                    headers=h_pad)).status_code == 204
        (row,) = await _audits("project.delete_started", t.pid)
        assert row["joinRequestsClosed"] == 0

    async def test_management_faces_are_for_project_admins_only(
            self, client: AsyncClient):
        s = await _scene(client, "ok6")
        other = await _scene(client, "ok7")
        await _apply(client, s.h_out, s.pid)
        await _apply(client, other.h_out, other.pid)
        rid = (await _requests(s.pid))[0][0]
        foreign = (await _requests(other.pid))[0][0]
        base = f"/api/projects/{s.pid}/join-requests"
        for who, status, code in ((s.h_pm, 403, "behavior_forbidden"),
                                  (s.h_out, 404, "not_found"),
                                  (s.h_ops, 404, "not_found")):
            r = await client.get(base, headers=who)
            assert r.status_code == status, r.text
            assert r.json()["detail"]["code"] == code
        # 不借别处的申请 id:属于别的项目的申请,在这里按不存在回答
        r = await client.get(base, headers=s.h_pa)
        assert [(x["id"], x["userId"], x["username"], x["displayName"])
                for x in r.json()] == [(
            rid, await _uid("ok6_out"), "ok6_out", "ok6_out")]
        for tail, body in ((f"/{foreign}/approve", {}),
                           (f"/{foreign}/reject", {"reason": "x"})):
            r = await client.post(base + tail, headers=s.h_pa, json=body)
            assert r.status_code == 404, r.text
            assert (await _requests(other.pid))[0][2] == "pending"

    async def test_private_and_public_have_no_join_requests(
            self, client: AsyncClient):
        s = await _scene(client, "ok8")
        priv = await _private_space_of("ok8_pa")
        pub = await _public_pid()
        for pid, who in ((priv, s.h_pa), (pub, s.h_pa)):
            r = await client.get(f"/api/projects/{pid}/join-requests", headers=who)
            assert r.status_code == 409, r.text
            assert r.json()["detail"]["code"] == "project_kind_no_members"


# ══ 可直接加入 ══════════════════════════════════════════════════════
class TestDirectJoin:

    async def test_direct_join_adds_readonly_member(self, client: AsyncClient):
        s = await _scene(client, "dj1", mode="direct")
        r = await _apply(client, s.h_out, s.pid)
        assert r.status_code == 201, r.text
        assert r.json() == {"projectId": s.pid, "outcome": "joined"}
        assert await _role_of(s.pid, "dj1_out") == "user"
        assert await _requests(s.pid) == []            # 不落申请行
        assert await _audits("project.member_added", s.pid,
                             userId=await _uid("dj1_out")) == [{
            "actor": await _uid("dj1_out"), "userId": await _uid("dj1_out"),
            "role": "user", "via": "join"}]
        assert await _notified("dj1_pa", "project_join.joined") == 1
        assert await _notified("dj1_pb", "project_join.joined") == 1
        assert await _notified("dj1_out", "project_join.joined") == 0
        r = await client.get(f"/api/projects/{s.pid}", headers=s.h_out)
        assert r.status_code == 200 and r.json()["myRole"] == "user"

    async def test_second_direct_join_is_409(self, client: AsyncClient):
        s = await _scene(client, "dj2", mode="direct")
        assert (await _apply(client, s.h_out, s.pid)).status_code == 201
        r = await _apply(client, s.h_out, s.pid)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "member_exists"

    async def test_switch_to_direct_does_not_auto_approve_but_join_closes(
            self, client: AsyncClient):
        s = await _scene(client, "dj3")
        # 早先的一条被驳回:关闭待审批申请时只动待审批的,这一条原样
        await _apply(client, s.h_out, s.pid)
        old = (await _requests(s.pid))[0][0]
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{old}/reject",
                              headers=s.h_pa, json={"reason": "先不收"})
        assert r.status_code == 200, r.text
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[-1][0]
        r = await client.patch(f"/api/projects/{s.pid}/settings",
                               headers=s.h_pa, json={"joinMode": "direct"})
        assert r.status_code == 200, r.text
        # 旧申请不自动批准
        assert [x[2] for x in await _requests(s.pid)] == ["rejected", "pending"]
        assert await _role_of(s.pid, "dj3_out") is None
        # 本人直接加入:待审批的那条随之关闭,之后不能再批准
        assert (await _apply(client, s.h_out, s.pid)).status_code == 201
        assert [x[2] for x in await _requests(s.pid)] == ["rejected", "superseded"]
        assert (await _requests(s.pid))[0][4] == "先不收"     # 驳回的理由还在
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pa, json={})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"
        assert await _role_of(s.pid, "dj3_out") == "user"

    async def test_manual_add_closes_pending_request(self, client: AsyncClient):
        s = await _scene(client, "dj4")
        await _apply(client, s.h_out, s.pid)
        rid = (await _requests(s.pid))[0][0]
        r = await client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                              json={"userId": await _uid("dj4_out"),
                                    "role": "member"})
        assert r.status_code == 201, r.text
        assert [x[2] for x in await _requests(s.pid)] == ["superseded"]
        r = await client.post(f"/api/projects/{s.pid}/join-requests/{rid}/approve",
                              headers=s.h_pa, json={})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "not_pending"
        assert await _role_of(s.pid, "dj4_out") == "member"   # 手动定的角色不被覆盖


# ══ 词表 ════════════════════════════════════════════════════════════
async def test_join_notification_types_are_registered_and_always_on():
    from app.services import notifications as n

    for t in ("project_join.pending", "project_join.approved",
              "project_join.rejected", "project_join.joined"):
        assert t in n.NOTIFICATION_TYPES
        assert t in n.NOTIFICATION_ALWAYS_ON
        assert t not in n.switchable_types()


# ── 小件 ────────────────────────────────────────────────────────────
async def _private_space_of(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(Project.id).where(
            Project.kind == "private", Project.owner_id == await _uid(username),
            Project.is_default.is_(True)))).scalar_one()


async def _public_pid() -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(Project.id).where(
            Project.kind == "public"))).scalar_one()
