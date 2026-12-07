"""授权体系切片 2a:成员行能力位 ↔ 成员写端点的一致性,与自助退出端点(D9)。

成员列表每行下发 ``capabilities`` / ``grantableRoles`` / ``blockedReason``,与成员
写端点在锁内判的是同一组函数(表 D,``app/authz.grants``)。同源不能只靠读代码,
两个方向都要真打端点:

* **位为真 ⇒ 端点放行**:列表说能改、能移、能退的,照着做不得回 403 / 404 / 409;
* **位为假 ⇒ 端点拒绝**:列表说不能的,照着做必被拒(403 ``behavior_forbidden``、
  409 ``last_project_admin`` / ``project_not_active``,不会悄悄成功);
* **可授角色 = 端点接受的角色**:下拉里有的改得动,没有的改不动。

末位保护按「有效」管理员数(在职 ∧ 非系统):停用的管理员行不占名额、也拦不住
别人(方案 §3.7 的三条后果,接口层)。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.authz import grants as G
from app.core import db as db_module
from app.models.permission import AuditLog, Notification
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.routers import projects as projects_router
from sqlalchemy import select

from tests.helpers import default_space_id, mk_normal_project, role_headers

_A, _M, _U = (ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER,
              ProjectMember.ROLE_USER)
_ALL = [_A, _M, _U]
_NONE_MGMT = {"changeRole": False, "remove": False}


def _code(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _uids(*names: str) -> tuple[int, ...]:
    async with db_module.SessionLocal() as s:
        out = []
        for name in names:
            out.append((await s.execute(select(User.id).where(
                User.username == name))).scalar_one())
        return tuple(out)


async def _rows(client, h: dict, pid: int) -> dict[int, dict]:
    """成员列表按 userId 索引。"""
    r = await client.get(f"/api/projects/{pid}/members", headers=h)
    assert r.status_code == 200, r.text
    return {row["userId"]: row for row in r.json()}


async def _member_role(pid: int, uid: int) -> str | None:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(ProjectMember.role).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == uid))).scalar_one_or_none()


async def _deactivate(client, root: dict, uid: int) -> None:
    r = await client.patch(f"/api/users/{uid}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text


async def _leave(client, h: dict, pid: int):
    return await client.post(f"/api/projects/{pid}/members/leave", headers=h)


# ── 能力位 ↔ 端点 ─────────────────────────────────────────────────────

async def test_the_sole_admin_sees_per_row_bits_and_the_endpoints_agree(client):
    """唯一有效项目管理员看自己那一行:改不了、移不了、退不了,下拉只剩现角色;
    别的行都能动。位为假的三个动作端点全回 409,位为真的全放行。"""
    root = await role_headers(client, "a2_sole_root", role="super_admin")
    pad = await role_headers(client, "a2_sole_pad")
    await role_headers(client, "a2_sole_dev")
    await role_headers(client, "a2_sole_ro")
    await role_headers(client, "a2_sole_ghost")
    pid = await mk_normal_project("a2-sole", {
        "a2_sole_pad": _A, "a2_sole_dev": _M, "a2_sole_ro": _U,
        "a2_sole_ghost": _A})
    pad_uid, dev_uid, ro_uid, ghost_uid = await _uids(
        "a2_sole_pad", "a2_sole_dev", "a2_sole_ro", "a2_sole_ghost")
    await _deactivate(client, root, ghost_uid)        # 停用的管理员行:不占名额

    rows = await _rows(client, pad, pid)
    mine = rows[pad_uid]
    assert mine["capabilities"] == {"changeRole": False, "remove": False,
                                    "leave": False}
    assert mine["grantableRoles"] == [_A]
    assert mine["blockedReason"] == G.BLOCKED_REASONS["valid_admin_remains"]
    for uid in (dev_uid, ro_uid, ghost_uid):
        row = rows[uid]
        assert row["capabilities"] == {"changeRole": True, "remove": True,
                                       "leave": False}, row
        assert row["grantableRoles"] == _ALL and row["blockedReason"] is None

    base = f"/api/projects/{pid}/members"
    # 位为假 → 拒绝
    assert _code(await client.patch(f"{base}/{pad_uid}", headers=pad,
                                    json={"role": _M})) == (409, "last_project_admin")
    assert _code(await client.delete(f"{base}/{pad_uid}", headers=pad)) \
        == (409, "last_project_admin")
    assert _code(await _leave(client, pad, pid)) == (409, "last_project_admin")
    assert await _member_role(pid, pad_uid) == _A
    # 位为真 → 放行;单行回包同样带能力位
    r = await client.patch(f"{base}/{dev_uid}", headers=pad, json={"role": _U})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == _U
    assert r.json()["capabilities"]["changeRole"] is True
    assert r.json()["grantableRoles"] == _ALL
    r = await client.patch(f"{base}/{dev_uid}", headers=pad, json={"role": _M})
    assert r.status_code == 200, r.text
    assert (await client.delete(f"{base}/{ghost_uid}", headers=pad)).status_code == 204
    assert await _member_role(pid, ghost_uid) is None


async def test_grantable_roles_are_exactly_what_the_endpoint_accepts(client):
    """下拉里的角色改得动,下拉外的改不动;管理员之间对等(D7)。"""
    pad = await role_headers(client, "a2_grant_pad")
    await role_headers(client, "a2_grant_pad2")
    await role_headers(client, "a2_grant_dev")
    pid = await mk_normal_project("a2-grant", {
        "a2_grant_pad": _A, "a2_grant_pad2": _A, "a2_grant_dev": _M})
    pad_uid, pad2_uid, dev_uid = await _uids(
        "a2_grant_pad", "a2_grant_pad2", "a2_grant_dev")
    base = f"/api/projects/{pid}/members"
    rows = await _rows(client, pad, pid)
    for uid in (pad_uid, pad2_uid, dev_uid):
        assert rows[uid]["grantableRoles"] == _ALL

    for role in _ALL:
        r = await client.patch(f"{base}/{dev_uid}", headers=pad, json={"role": role})
        assert r.status_code == 200, (role, r.text)
    # 另一名项目管理员:降得下来,也升得回去
    for role in (_M, _A):
        r = await client.patch(f"{base}/{pad2_uid}", headers=pad, json={"role": role})
        assert r.status_code == 200, r.text

    # 只剩一名有效项目管理员时:下拉只剩现角色 —— 保持放行,别的角色 409
    assert (await client.delete(f"{base}/{pad2_uid}", headers=pad)).status_code == 204
    rows = await _rows(client, pad, pid)
    assert rows[pad_uid]["grantableRoles"] == [_A]
    assert rows[pad_uid]["capabilities"] == {
        "changeRole": False, "remove": False, "leave": False}
    r = await client.patch(f"{base}/{pad_uid}", headers=pad, json={"role": _A})
    assert r.status_code == 200, r.text
    assert _code(await client.patch(f"{base}/{pad_uid}", headers=pad,
                                    json={"role": _U})) == (409, "last_project_admin")


async def test_members_who_cannot_manage_see_no_management_bits(client):
    """开发者与只读成员读得到列表(DP-05),但两个管理位为假、可授角色为空、
    不给原因;照着调端点必 403。本人的行带 leave 位。"""
    await role_headers(client, "a2_view_pad")     # 项目管理员的行要有,头用不上
    dev = await role_headers(client, "a2_view_dev")
    ro = await role_headers(client, "a2_view_ro")
    out = await role_headers(client, "a2_view_out")
    ops = await role_headers(client, "a2_view_ops", role="admin")
    pid = await mk_normal_project("a2-view", {
        "a2_view_pad": _A, "a2_view_dev": _M, "a2_view_ro": _U})
    dev_uid, ro_uid = await _uid("a2_view_dev"), await _uid("a2_view_ro")
    base = f"/api/projects/{pid}/members"
    for viewer, own in ((dev, dev_uid), (ro, ro_uid)):
        rows = await _rows(client, viewer, pid)
        for uid, row in rows.items():
            assert row["capabilities"] == {
                **_NONE_MGMT, "leave": uid == own}, (viewer, row)
            assert row["grantableRoles"] == [] and row["blockedReason"] is None
        assert _code(await client.patch(f"{base}/{ro_uid}", headers=viewer,
                                        json={"role": _A})) == (403, "behavior_forbidden")
        assert _code(await client.delete(f"{base}/{ro_uid}", headers=viewer)) \
            == (403, "behavior_forbidden")
    # 非成员(含平台 Admin+,D1 不旁路)与不存在同形:连列表都读不到
    for h in (out, ops):
        assert (await client.get(base, headers=h)).status_code == 404
        assert _code(await _leave(client, h, pid)) == (404, "not_found")


async def test_an_archived_project_freezes_every_member_bit(client):
    """归档起成员面整体冻结:列表的位全假(含退出),端点 409 project_not_active;
    恢复之后回来。"""
    pad = await role_headers(client, "a2_frozen_pad")
    dev = await role_headers(client, "a2_frozen_dev")
    pid = await mk_normal_project("a2-frozen", {
        "a2_frozen_pad": _A, "a2_frozen_dev": _M})
    dev_uid = await _uid("a2_frozen_dev")
    base = f"/api/projects/{pid}/members"
    assert (await client.post(f"/api/projects/{pid}/archive", headers=pad)
            ).status_code == 200
    for h in (pad, dev):
        rows = await _rows(client, h, pid)
        for row in rows.values():
            assert row["capabilities"] == {"changeRole": False, "remove": False,
                                           "leave": False}
            assert row["grantableRoles"] == [] and row["blockedReason"] is None
    assert _code(await client.patch(f"{base}/{dev_uid}", headers=pad,
                                    json={"role": _U})) == (409, "project_not_active")
    assert _code(await _leave(client, dev, pid)) == (409, "project_not_active")
    assert await _member_role(pid, dev_uid) == _M

    assert (await client.post(f"/api/projects/{pid}/restore", headers=pad)
            ).status_code == 200
    assert (await _rows(client, dev, pid))[dev_uid]["capabilities"]["leave"] is True
    assert (await _leave(client, dev, pid)).status_code == 204


# ── 自助退出(D9)─────────────────────────────────────────────────────

async def test_a_member_can_leave_and_loses_access(client):
    await role_headers(client, "a2_go_pad")       # 项目管理员的行要有,头用不上
    dev = await role_headers(client, "a2_go_dev")
    pid = await mk_normal_project("a2-go", {"a2_go_pad": _A, "a2_go_dev": _M})
    dev_uid = await _uid("a2_go_dev")

    assert (await _leave(client, dev, pid)).status_code == 204
    assert await _member_role(pid, dev_uid) is None
    # 访问权随之失去:详情与成员列表都与不存在同形
    assert (await client.get(f"/api/projects/{pid}", headers=dev)).status_code == 404
    assert (await client.get(f"/api/projects/{pid}/members",
                             headers=dev)).status_code == 404
    # 再退一次:已不是成员
    assert _code(await _leave(client, dev, pid)) == (404, "not_found")
    # 留痕:与移除同一个审计动作,detail.via 标明来源,操作者 = 本人
    async with db_module.SessionLocal() as s:
        audits = (await s.execute(select(AuditLog).where(
            AuditLog.action == "project.member_removed",
            AuditLog.resource_id == str(pid)))).scalars().all()
    assert len(audits) == 1 and audits[0].actor_id == dev_uid
    assert audits[0].detail["userId"] == dev_uid and audits[0].detail["via"] == "leave"
    # 项目里其余成员不受影响;之后可以重新申请加入(加入方式默认需申请)
    assert await _member_role(pid, await _uid("a2_go_pad")) == _A
    r = await client.post("/api/project-join-requests", headers=dev,
                          json={"projectId": pid})
    assert r.status_code == 201, r.text
    assert r.json()["outcome"] == "pending"


async def test_the_last_valid_admin_cannot_leave_until_another_admin_exists(client):
    pad = await role_headers(client, "a2_last_pad")
    await role_headers(client, "a2_last_dev")
    pid = await mk_normal_project("a2-last", {"a2_last_pad": _A, "a2_last_dev": _M})
    pad_uid, dev_uid = await _uid("a2_last_pad"), await _uid("a2_last_dev")

    assert _code(await _leave(client, pad, pid)) == (409, "last_project_admin")
    assert await _member_role(pid, pad_uid) == _A
    # 提拔另一人之后就能退;退完项目仍有有效管理员
    assert (await client.patch(f"/api/projects/{pid}/members/{dev_uid}",
                               headers=pad, json={"role": _A})).status_code == 200
    assert (await _leave(client, pad, pid)).status_code == 204
    assert await _member_role(pid, pad_uid) is None
    assert await _member_role(pid, dev_uid) == _A


async def test_an_inactive_admin_row_does_not_count_towards_the_last_admin(client):
    """末位保护数的是有效管理员(在职 ∧ 非系统):身边只剩一行停用的管理员时,
    有效管理员仍然只有本人,退不了;那一行可以移除。"""
    root = await role_headers(client, "a2_ghost_root", role="super_admin")
    pad = await role_headers(client, "a2_ghost_pad")
    await role_headers(client, "a2_ghost_ghost")
    pid = await mk_normal_project("a2-ghost", {
        "a2_ghost_pad": _A, "a2_ghost_ghost": _A})
    pad_uid, ghost_uid = await _uid("a2_ghost_pad"), await _uid("a2_ghost_ghost")
    await _deactivate(client, root, ghost_uid)

    rows = await _rows(client, pad, pid)
    assert rows[pad_uid]["capabilities"]["leave"] is False
    assert rows[ghost_uid]["capabilities"]["remove"] is True
    assert _code(await _leave(client, pad, pid)) == (409, "last_project_admin")
    assert (await client.delete(
        f"/api/projects/{pid}/members/{ghost_uid}", headers=pad)).status_code == 204
    assert _code(await _leave(client, pad, pid)) == (409, "last_project_admin")


async def test_leaving_as_a_token_holder_tells_the_other_admins_to_rebind(client):
    """离场的连带与被移除相同:退的人若是项目令牌负责人 → 其余项目管理员收到
    换绑提醒(M2b Q2)。"""
    pad = await role_headers(client, "a2_tok_pad")
    await role_headers(client, "a2_tok_pad2")
    pid = await mk_normal_project("a2-tok", {"a2_tok_pad": _A, "a2_tok_pad2": _A})
    pad2_uid = await _uid("a2_tok_pad2")
    r = await client.post(f"/api/projects/{pid}/tokens", headers=pad,
                          json={"name": "t"})
    assert r.status_code == 201, r.text

    assert (await _leave(client, pad, pid)).status_code == 204
    async with db_module.SessionLocal() as s:
        notes = (await s.execute(select(Notification).where(
            Notification.user_id == pad2_uid,
            Notification.type == "project_token"))).scalars().all()
    assert len(notes) == 1 and "换绑" in (notes[0].title + notes[0].body)


async def test_leave_applies_to_normal_projects_only(client):
    """私有空间与公共库没有成员概念:容器不适用 409(先于权限,对谁都一样);
    不存在的项目 404。"""
    h = await role_headers(client, "a2_kinds_u")
    async with db_module.SessionLocal() as s:
        my_space = await default_space_id(s, await _uid("a2_kinds_u"))
        public = (await s.execute(select(Project.id).where(
            Project.kind == Project.KIND_PUBLIC))).scalar_one()
    for pid in (my_space, public):
        assert _code(await _leave(client, h, pid)) == (409, "project_kind_no_members")
    assert _code(await _leave(client, h, 99999999)) == (404, "not_found")


async def test_the_commit_time_trigger_stops_a_sole_admin_from_leaving(client, monkeypatch):
    """双保险的另一半:应用层预检被绕过(锁外的并发改了有效管理员数、存量
    数据)时,提交期的延迟约束触发器仍拦得住,并映射成同一个 409 —— 不以
    500 收场,写在同一事务里的审计也随回滚撤销。"""
    pad = await role_headers(client, "a2_trig_pad")
    pid = await mk_normal_project("a2-trig", {"a2_trig_pad": _A})
    pad_uid = await _uid("a2_trig_pad")
    monkeypatch.setattr(projects_router, "revoke_permits", lambda *a, **k: True)

    r = await _leave(client, pad, pid)
    assert _code(r) == (409, "last_project_admin"), r.text
    assert await _member_role(pid, pad_uid) == _A
    async with db_module.SessionLocal() as s:
        audits = (await s.execute(select(AuditLog).where(
            AuditLog.action == "project.member_removed",
            AuditLog.resource_id == str(pid)))).scalars().all()
    assert audits == []


# ── 静态守卫:端点的门读的是表 D 登记的授予人,判定经表 D 的求值 ──────────

_GATE_CALLS = ("require_project", "lock_project_write")


def _gate_keys(fn: ast.AsyncFunctionDef) -> set[str]:
    """函数里以字面量传给门(require_project / lock_project_write)的键。"""
    return {
        arg.value
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id in _GATE_CALLS
        for arg in (*node.args, *(kw.value for kw in node.keywords))
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}


#: 每个端点经哪个求值函数读表 D(授予资格 / 可授角色 / 撤销资格)
_EVALUATOR = {G.ADD: "grant_permits", G.CHANGE: "grantable_roles",
              G.REMOVE: "revoke_permits", G.LEAVE: "revoke_permits"}


def _called_names(fn: ast.AsyncFunctionDef) -> set[str]:
    return {node.func.id for node in ast.walk(fn)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}


@pytest.mark.parametrize("fn_name, action", [
    ("add_member", G.ADD), ("patch_member", G.CHANGE),
    ("remove_member", G.REMOVE), ("leave_project", G.LEAVE)])
def test_each_member_endpoint_reads_table_d(fn_name, action):
    """成员四个端点读的是表 D:

    * 门(过门与锁内重验两处)用的键 = 该动作登记的授予人。键写成调用里的字面量
      (拒绝提示守卫按字面量追踪),靠这条钉着它与表 D 一致;
    * 授予 / 撤销资格经该动作的求值函数判,不在端点里另写一份末位判定 ——
      应用层预检与提交期触发器在接口层不可区分(同一个 409),「端点确实读了
      表 D」只能靠这条结构守卫。"""
    tree = ast.parse(Path(projects_router.__file__).read_text(encoding="utf-8"))
    fn = next(n for n in tree.body
              if isinstance(n, ast.AsyncFunctionDef) and n.name == fn_name)
    assert _gate_keys(fn) == {G.rule(G.PROJECT_ROLE, action).grantor}
    assert _EVALUATOR[action] in _called_names(fn), fn_name
