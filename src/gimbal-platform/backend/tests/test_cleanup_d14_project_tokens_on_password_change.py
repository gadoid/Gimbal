"""D14(清理;按方案建议先行落地,未经裁定 —— 撤销方式见方案文档附 F.4):
密码被重置或本人改密时,本人负责的项目令牌与个人令牌同口径失效。

修前三个改密入口(管理员重置 / 管理员 PATCH 改密 / 本人自助改密)都只
失效个人令牌(``kind = personal``):持有旧密码的人注册的项目令牌照常
可用 —— 项目令牌能注册集成模板与入站回调,等于一条绕过改密的后门。
方案建议「失效并通知其余项目管理员换绑」,这里按建议落地:令牌落库失效
(原因 password)、注册方实例按 token_invalidated 暂停、各项目其余管理员
收到「待重新生成」提醒;本人改密的 ``invalidateTokens`` 关掉时两者都不动
(与个人令牌同一个开关)。出路:项目管理员重新生成令牌,任务自动恢复。

项目令牌一律经真实接口签发(项目管理员 POST /projects/{id}/tokens)。
"""
import pytest
import sqlalchemy as sa

from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.permission import AuditLog, Notification
from tests.helpers import login_user, mk_user_with_space

ROOT = "d14_root"


@pytest.fixture
async def root(client):
    """超管调用方:重置他人密码、改他人密码都要 users.manage。"""
    await mk_user_with_space(ROOT, role="super_admin")
    return await login_user(client, ROOT, "x")


async def _user(client, username: str) -> dict[str, str]:
    """直插在职普通用户(密码 x)并登录 → Bearer 头。"""
    await mk_user_with_space(username, role="user")
    return await login_user(client, username, "x")


async def _uid_of(client, headers: dict) -> int:
    return (await client.get("/api/auth/me", headers=headers)).json()["user"]["id"]


async def _project_with_admins(client, root_h: dict, name: str,
                               *admin_hdrs: dict) -> int:
    """普通项目;首名管理员 = ``admin_hdrs[0]``,其余依次拉为管理员。"""
    r = await client.post("/api/projects", headers=root_h, json={
        "name": name, "kind": "normal",
        "firstAdminUserId": await _uid_of(client, admin_hdrs[0])})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    for h in admin_hdrs[1:]:
        r = await client.post(f"/api/projects/{pid}/members",
                              headers=admin_hdrs[0],
                              json={"userId": await _uid_of(client, h),
                                    "role": "admin"})
        assert r.status_code == 201, r.text
    return pid


async def _project_token(client, admin_h: dict, pid: int, name: str) -> "tuple[int, str]":
    """经签发接口建一张项目令牌(负责人 = 发起人)。"""
    r = await client.post(f"/api/projects/{pid}/tokens", headers=admin_h,
                          json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


async def _tok_state(tok_id: int) -> "tuple[bool, str | None]":
    """(是否已失效, 失效原因)。"""
    async with db_module.SessionLocal() as s:
        tok = await s.get(AccessToken, tok_id)
        return tok.invalidated_at is not None, tok.invalidated_reason


async def _notes(user_id: int, type_: str) -> list:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == type_).order_by(Notification.id))).scalars().all()


async def _use_token(client, plaintext: str):
    return await client.get("/api/executions", headers={
        "Authorization": f"Bearer {plaintext}"})


# ── 管理员重置密码 ──────────────────────────────────────────────────
async def test_admin_reset_invalidates_only_holders_project_tokens(client, root):
    h_t = await _user(client, "d14_t1")
    h_u = await _user(client, "d14_u1")
    pid = await _project_with_admins(client, root, "重置·项目", h_t, h_u)
    tok_t, plain_t = await _project_token(client, h_t, pid, "持有人T的令牌")
    tok_u, plain_u = await _project_token(client, h_u, pid, "同事U的令牌")
    t_id = await _uid_of(client, h_t)
    u_id = await _uid_of(client, h_u)

    r = await client.post(f"/api/users/{t_id}/reset-password", headers=root)
    assert r.status_code == 200, r.text

    # 落库失效(原因 password);同项目同事的令牌不受影响
    assert await _tok_state(tok_t) == (True, "password")
    assert await _tok_state(tok_u) == (False, None)
    # 旧明文不可再用(修前:照常 200)
    r = await _use_token(client, plain_t)
    assert r.status_code == 401, r.text
    assert r.json()["detail"]["code"] == "token_invalidated"
    # 正控:同事的令牌照常可用
    r = await _use_token(client, plain_u)
    assert r.status_code == 200, r.text
    # 同项目其余管理员收到「待重新生成」;本人收到改密通知且写明项目令牌
    u_notes = await _notes(u_id, "project_token")
    assert len(u_notes) == 1
    assert "持有人T的令牌" in u_notes[0].body
    assert "重新生成" in u_notes[0].title
    assert "/projects/" in (u_notes[0].link or "")
    t_acct = await _notes(t_id, "account")
    assert len(t_acct) == 1
    assert "项目令牌" in t_acct[0].body


# ── 管理员 PATCH 改他人密码(与重置同一实现)──────────────────────────
async def test_patch_new_password_invalidates_project_tokens(client, root):
    h_t = await _user(client, "d14_t2")
    pid = await _project_with_admins(client, root, "PATCH·项目", h_t)
    tok_t, plain_t = await _project_token(client, h_t, pid, "T的令牌")

    r = await client.patch(f"/api/users/{await _uid_of(client, h_t)}",
                           headers=root, json={"new_password": "AdminSet12345"})
    assert r.status_code == 200, r.text
    assert await _tok_state(tok_t) == (True, "password")
    r = await _use_token(client, plain_t)
    assert r.status_code == 401, r.text
    assert r.json()["detail"]["code"] == "token_invalidated"


# ── 本人自助改密 ────────────────────────────────────────────────────
async def test_self_change_password_invalidates_project_tokens_by_default(client, root):
    """``invalidateTokens`` 默认勾选:项目令牌随个人令牌一起失效;审计的
    失效张数把项目令牌计在内。"""
    h_t = await _user(client, "d14_t3")
    t_id = await _uid_of(client, h_t)
    pid = await _project_with_admins(client, root, "自助·项目", h_t)
    tok_t, plain_t = await _project_token(client, h_t, pid, "T的令牌")

    r = await client.post("/api/auth/change-password", headers=h_t, json={
        "old_password": "x", "new_password": "NewPass12345"})
    assert r.status_code == 200, r.text
    assert await _tok_state(tok_t) == (True, "password")
    r = await _use_token(client, plain_t)
    assert r.status_code == 401, r.text
    async with db_module.SessionLocal() as s:
        audits = (await s.execute(sa.select(AuditLog).where(
            AuditLog.action == "token.invalidate",
            AuditLog.resource_id == str(t_id)))).scalars().all()
    assert len(audits) == 1
    assert audits[0].detail["count"] == 1
    assert audits[0].detail["reason"] == "password"


async def test_self_change_password_switch_off_keeps_project_tokens(client, root):
    """``invalidateTokens`` 关掉:与个人令牌同一个开关,项目令牌也不动。"""
    h_t = await _user(client, "d14_t4")
    pid = await _project_with_admins(client, root, "自助·不失效", h_t)
    tok_t, plain_t = await _project_token(client, h_t, pid, "T的令牌")

    r = await client.post("/api/auth/change-password", headers=h_t, json={
        "old_password": "x", "new_password": "NewPass12345",
        "invalidateTokens": False})
    assert r.status_code == 200, r.text
    assert await _tok_state(tok_t) == (False, None)
    r = await _use_token(client, plain_t)
    assert r.status_code == 200, r.text


# ── 订阅面与出路 ────────────────────────────────────────────────────
async def test_registered_instance_pauses_and_revives_after_regenerate(client, root):
    """令牌注册的任务按 token_invalidated 暂停;同项目管理员重新生成令牌后
    自动恢复(出路走得通,不必删了重建)。"""
    from app.models.integration_subscription import IntegrationSubscription

    from tests.inbound_fixtures import mk_task_pair

    h_t = await _user(client, "d14_t5")
    h_u = await _user(client, "d14_u5")
    pid = await _project_with_admins(client, root, "订阅·项目", h_t, h_u)
    tok_t, _plain = await _project_token(client, h_t, pid, "T的令牌")
    t_id = await _uid_of(client, h_t)
    _tpl_id, sub_id, _owner = await mk_task_pair(
        token_id=tok_t, owner_id=t_id, name="d14-task")

    r = await client.post(f"/api/users/{t_id}/reset-password", headers=root)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "token_invalidated"

    r = await client.post(
        f"/api/projects/{pid}/tokens/{tok_t}/regenerate", headers=h_u)
    assert r.status_code == 200, r.text
    assert await _tok_state(tok_t) == (False, None)
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        assert sub.state != "paused", sub.state
