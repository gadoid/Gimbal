"""清理包 u:A4 账号自助面(impl-plan 附 B「A4」四子项 / 附 E.5「账号自助面」)。

* ① 自改面:PATCH /users/{id} 改本人不得带 ``is_active`` / ``new_password``;
* ② 末位管理员保护:计数只数在职(与 models/project.py 延迟触发器的有效
  管理员口径同源),并覆盖停用轴;目标自身不计入剩余;
* ③ ``core.deps.principal_or_user`` 的 JWT 分支补强制改密门;
* ④ 平台管理员经 PATCH 改他人密码并入重置密码三件套(与 reset-password
  入口同一实现)。

全部经 HTTP 面驱动(client fixture);直插只用于布景(停用后残留的超管
行、个人令牌、令牌注册的实例)。
"""
from __future__ import annotations

import json

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.user import User

from tests.helpers import register_and_login, register_and_login_as, role_headers

# 令牌分流面(routers 的 PrincipalIn 依赖 = principal_or_user)的只读入口
_TOKEN_FACE_PATHS = ("/api/executions", "/api/integration/tasks")


async def _uid_of(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(User.id).where(
            User.username == username))).scalar_one()


async def _mk_inactive_admin(username: str) -> int:
    """直插一名**已停用**的超管(默认私有空间同事务补齐 —— 库层延迟约束
    要求每个非系统用户有默认空间):模拟停用后残留的管理员行。"""
    from app.services.project_space import ensure_default_private_project

    async with db_module.SessionLocal() as s:
        ghost = User(username=username, display_name="", password_hash="x",
                     role="super_admin", is_active=False)
        s.add(ghost)
        await s.flush()
        await ensure_default_private_project(s, ghost.id)
        await s.commit()
        return ghost.id


async def _login(client, username: str, password: str):
    return await client.post("/api/auth/login", json={
        "username": username, "password": password})


# ── A4(①) 自改面 ────────────────────────────────────────────────────
async def test_self_patch_rejects_is_active_and_new_password(client):
    """普通用户经 PATCH 改本人带 ``is_active`` / ``new_password`` →
    403/4032,账号与密码原样(修前 200:本人可把自己停用、不验旧密码改密)。
    自助改名不受影响。"""
    await register_and_login(client, "u4_root", "pw123456")   # 首注 = 超管
    h_self = await register_and_login(client, "u4_selfsvc", "pw123456")
    uid = await _uid_of("u4_selfsvc")

    r = await client.patch(f"/api/users/{uid}", headers=h_self,
                           json={"is_active": False})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == 4032

    r = await client.patch(f"/api/users/{uid}", headers=h_self,
                           json={"new_password": "Hijacked123"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == 4032

    r = await client.patch(f"/api/users/{uid}", headers=h_self,
                           json={"display_name": "自助昵称"})
    assert r.status_code == 200, r.text
    assert r.json()["display_name"] == "自助昵称"

    async with db_module.SessionLocal() as s:
        assert (await s.get(User, uid)).is_active is True
    ok = await _login(client, "u4_selfsvc", "pw123456")
    assert ok.status_code == 200, ok.text
    bad = await _login(client, "u4_selfsvc", "Hijacked123")
    assert bad.status_code == 401, bad.text


async def test_self_patch_ban_binds_user_managers_too(client):
    """自改面的禁令对持 users.manage 的超管同口径:自改 new_password →
    403/4032(验旧密码的改密流程不可绕);非末位超管自改 is_active →
    403/4032 且仍在职(末位保护不拦,由自改面拦)。"""
    h_root = await register_and_login_as(client, "u4_mgr_root", "pw123456", role="super_admin")
    root_uid = await _uid_of("u4_mgr_root")

    r = await client.patch(f"/api/users/{root_uid}", headers=h_root,
                           json={"new_password": "pw654321"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == 4032
    ok = await _login(client, "u4_mgr_root", "pw123456")
    assert ok.status_code == 200, ok.text
    bad = await _login(client, "u4_mgr_root", "pw654321")
    assert bad.status_code == 401, bad.text

    h_peer = await role_headers(client, "u4_mgr_peer", role="super_admin")
    peer_uid = await _uid_of("u4_mgr_peer")
    r = await client.patch(f"/api/users/{peer_uid}", headers=h_peer,
                           json={"is_active": False})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == 4032
    async with db_module.SessionLocal() as s:
        assert (await s.get(User, peer_uid)).is_active is True


# ── A4(②) 末位管理员保护 ─────────────────────────────────────────────
async def test_last_admin_protection_counts_active_admins_only(client):
    """名义超管 2 行、在职 1 人:末位在职超管降级自己 → 409/4092(修前按
    角色持有人计数为 2 直接放行,平台降到零在职超管,此后无人能恢复)。"""
    h_root = await register_and_login_as(client, "u4_cnt_root", "pw123456", role="super_admin")
    root_uid = await _uid_of("u4_cnt_root")
    await _mk_inactive_admin("u4_cnt_ghost")

    r = await client.patch(f"/api/users/{root_uid}", headers=h_root,
                           json={"role": "admin"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == 4092
    async with db_module.SessionLocal() as s:
        assert (await s.get(User, root_uid)).role == "super_admin"


@pytest.mark.parametrize("with_inactive_admin_row", [False, True])
async def test_last_active_admin_cannot_be_deactivated(
    client, with_inactive_admin_row,
):
    """末位保护覆盖停用轴(此前只有降级轴):末位在职超管停用自己 →
    409/4092,账号仍在职、会话仍可用(修前 200)。带停用残留管理员行同样
    409(计数只数在职)。"""
    h_root = await register_and_login_as(client, "u4_deact_root", "pw123456", role="super_admin")
    root_uid = await _uid_of("u4_deact_root")
    if with_inactive_admin_row:
        await _mk_inactive_admin("u4_deact_ghost")

    r = await client.patch(f"/api/users/{root_uid}", headers=h_root,
                           json={"is_active": False})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == 4092
    async with db_module.SessionLocal() as s:
        assert (await s.get(User, root_uid)).is_active is True
    r = await client.get("/api/auth/me", headers=h_root)
    assert r.status_code == 200, r.text


async def test_admin_protection_spares_non_last_and_inactive_admins(client):
    """反向:另有在职超管留存时不误拦 —— 停用非末位超管放行(剩余 1);
    已停用的管理员行被降级 / 删除不减员(目标自身不计入剩余)→ 放行。"""
    h_root = await register_and_login_as(client, "u4_ok_root", "pw123456", role="super_admin")
    await role_headers(client, "u4_ok_peer", role="super_admin")
    peer_uid = await _uid_of("u4_ok_peer")

    r = await client.patch(f"/api/users/{peer_uid}", headers=h_root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        assert (await s.get(User, peer_uid)).is_active is False

    demote_uid = await _mk_inactive_admin("u4_ok_ghost_demote")
    r = await client.patch(f"/api/users/{demote_uid}", headers=h_root,
                           json={"role": "admin"})
    assert r.status_code == 200, r.text

    delete_uid = await _mk_inactive_admin("u4_ok_ghost_delete")
    r = await client.delete(f"/api/users/{delete_uid}", headers=h_root)
    assert r.status_code == 204, r.text


# ── A4(③) 令牌分流面的强制改密门 ─────────────────────────────────────
async def test_token_face_honors_forced_password_change_gate(client):
    """令牌分流面(principal_or_user)的 JWT 分支补强制改密门:临时密码登录
    后调 executions / integration 列表 → 403 password_change_required(修前
    200);白名单三口与经正规改密解除后的恢复不变。"""
    h_root = await register_and_login_as(client, "u4_gate_root", "pw123456", role="super_admin")
    h_victim = await register_and_login(client, "u4_gate_victim", "pw123456")
    victim_uid = await _uid_of("u4_gate_victim")

    # 基线:重置前 JWT 调令牌分流面正常
    for path in _TOKEN_FACE_PATHS:
        r = await client.get(path, headers=h_victim)
        assert r.status_code == 200, r.text

    r = await client.post(f"/api/users/{victim_uid}/reset-password",
                          headers=h_root)
    assert r.status_code == 200, r.text
    tmp_pw = r.json()["new_password"]
    login = await _login(client, "u4_gate_victim", tmp_pw)
    assert login.status_code == 200, login.text
    h_tmp = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 对照(JWT 专用面,既有行为)
    r = await client.get("/api/scenarios", headers=h_tmp)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "password_change_required"
    # 令牌分流面的 JWT 分支:同一道门
    for path in _TOKEN_FACE_PATHS:
        r = await client.get(path, headers=h_tmp)
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "password_change_required"
    # 白名单不受影响
    r = await client.get("/api/auth/me", headers=h_tmp)
    assert r.status_code == 200, r.text
    assert r.json()["must_change_password"] is True

    # 经唯一出口改密后,令牌分流面恢复
    r = await client.post("/api/auth/change-password", headers=h_tmp, json={
        "old_password": tmp_pw, "new_password": "Fresh2026pass"})
    assert r.status_code == 200, r.text
    h_new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    for path in _TOKEN_FACE_PATHS:
        r = await client.get(path, headers=h_new)
        assert r.status_code == 200, r.text


# ── A4(④) PATCH 改他人密码并入重置三件套 ──────────────────────────────
async def test_patch_new_password_merges_into_reset_flow(client):
    """超管经 PATCH 改他人密码 = 重置密码三件套(与 reset-password 入口同一
    实现):强制改密 + 个人令牌失效 + 旧 JWT 失效,并留同样的审计与通知
    (修前只写哈希:不失效令牌、不踢会话、不置强制改密)。"""
    from app.models.access_token import AccessToken
    from app.models.permission import AuditLog, Notification
    from app.services import access_token as at_svc

    from tests.inbound_fixtures import mk_token

    h_root = await register_and_login_as(client, "u4_pw_root", "pw123456", role="super_admin")
    h_victim = await register_and_login(client, "u4_pw_victim", "pw123456")
    victim_uid = await _uid_of("u4_pw_victim")
    tok_id, plain = await mk_token(principal_id=victim_uid)
    chosen_pw = "AdminSet12345"

    r = await client.patch(f"/api/users/{victim_uid}", headers=h_root,
                           json={"new_password": chosen_pw})
    assert r.status_code == 200, r.text
    assert chosen_pw not in r.text            # 回包不带密码面

    # ① 强制改密位置位:新密码可登录,但白名单外一律 403
    login = await _login(client, "u4_pw_victim", chosen_pw)
    assert login.status_code == 200, login.text
    h_new = {"Authorization": f"Bearer {login.json()['access_token']}"}
    r = await client.get("/api/auth/me", headers=h_new)
    assert r.json()["must_change_password"] is True
    r = await client.get("/api/scenarios", headers=h_new)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "password_change_required"

    # ② 旧 JWT 整体失效(token_version + 1)
    r = await client.get("/api/auth/me", headers=h_victim)
    assert r.status_code == 401, r.text
    assert r.json()["detail"]["code"] == "token_version_stale"

    # ③ 个人令牌落库失效(password)且不可再用
    r = await client.get("/api/executions", headers={
        "Authorization": f"Bearer {plain}"})
    assert r.status_code == 401, r.text
    assert r.json()["detail"]["code"] == "token_invalidated"
    async with db_module.SessionLocal() as s:
        assert (await s.get(AccessToken, tok_id)).invalidated_reason \
            == at_svc.REASON_PASSWORD

    # ④ 留痕与通知同重置入口;明文密码不进审计 / 通知
    async with db_module.SessionLocal() as s:
        audits = (await s.execute(sa.select(AuditLog).where(
            AuditLog.action == "user.reset_password",
            AuditLog.resource_id == str(victim_uid)))).scalars().all()
        assert len(audits) == 1
        assert audits[0].detail["self"] is False
        notes = (await s.execute(sa.select(Notification).where(
            Notification.user_id == victim_uid,
            Notification.type == "account"))).scalars().all()
        assert len(notes) == 1
        assert "重置" in notes[0].title
        assert chosen_pw not in (notes[0].body or "")
        assert chosen_pw not in json.dumps(audits[0].detail,
                                           ensure_ascii=False)


async def test_patch_new_password_pauses_token_registered_instance(client):
    """PATCH 改他人密码同样走三件套的订阅面:被失效令牌注册的实例按
    token_invalidated 暂停(修前令牌不失效,实例照常排期)。"""
    from app.models.integration_subscription import IntegrationSubscription

    from tests.inbound_fixtures import mk_task_pair, mk_token

    h_root = await register_and_login_as(client, "u4_pwsub_root", "pw123456", role="super_admin")
    await register_and_login(client, "u4_pwsub_victim", "pw123456")
    victim_uid = await _uid_of("u4_pwsub_victim")
    tok_id, _plain = await mk_token(principal_id=victim_uid)
    _tpl_id, sub_id, _ = await mk_task_pair(
        token_id=tok_id, owner_id=victim_uid, name="u4-pwsub-task")
    async with db_module.SessionLocal() as s:
        assert (await s.get(IntegrationSubscription, sub_id)).state \
            != "paused"                       # 布景前置:尚未暂停

    r = await client.patch(f"/api/users/{victim_uid}", headers=h_root,
                           json={"new_password": "AdminSet12345"})
    assert r.status_code == 200, r.text

    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "token_invalidated"
