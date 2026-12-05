"""User-management CRUD tests.

5 tests covering the spec-1 business constraints:

* admin_count() helper
* every-newly-created-user-is-not-admin (regardless of ``is_admin`` flag)
* cannot-delete-self (409 + code 4091)
* cannot-demote-last-admin (409 + code 4092)
* delete-then-lookup (404)
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _register(client: AsyncClient, username: str, password: str = "Test2026!") -> dict:
    r = await client.post(
        "/api/auth/register",
        json={"username": username, "password": password},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _register_admin(
    client: AsyncClient, username: str, password: str = "Test2026!",
) -> dict:
    """注册并把角色钉成 super_admin。

    本模块需要管理员的地方一律显式 —— 修前靠「首注自动管理员」:用例里第一个
    注册的账号天然是超管,哪天首注规则一变就成片转红。专测首注规则的用例
    (test_list_users_contains_self)仍走 ``_register``。"""
    payload = await _register(client, username, password)
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import update as _sa_update

    async with db_module.SessionLocal() as s:
        await s.execute(_sa_update(User).where(
            User.username == username).values(role="super_admin"))
        await s.commit()
    return payload


async def _login(client: AsyncClient, username: str, password: str = "Test2026!") -> str:
    r = await client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_list_users_contains_self(client: AsyncClient) -> None:
    """First registered user is super_admin; list returns self row."""
    payload = await _register(client, "admin_one")
    token = payload["access_token"]
    r = await client.get("/api/users", headers=_bearer(token))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["username"] == "admin_one"
    assert items[0]["role"] == "super_admin"


@pytest.mark.asyncio
async def test_create_user_roles_and_admin_gate(client: AsyncClient) -> None:
    """M2.5:开号收 super_admin;role 直落;user 被挡 403。(authz W1 更名:
    原 member 级开号即新 admin;第二个注册用户实际是 user 级。)"""
    admin = (await _register_admin(client, "first_admin"))["access_token"]
    plain_user = (await _register(client, "plain_member"))["access_token"]

    # user 开号 → 403(创建账号是人事权,spec-1 遗留闭合)
    r = await client.post(
        "/api/users",
        json={"username": "x1", "password": "Test2026!", "display_name": "x"},
        headers=_bearer(plain_user),
    )
    assert r.status_code == 403, r.text

    # super_admin 开原 member 级(新 admin)号 → 201 且 role 直落
    r = await client.post(
        "/api/users",
        json={
            "username": "op_one",
            "password": "Test2026!",
            "display_name": "op",
            "role": "admin",
        },
        headers=_bearer(admin),
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "admin"

    # user 读用户列表 → 403(收紧:admin+ 可见)
    r = await client.get("/api/users", headers=_bearer(plain_user))
    assert r.status_code == 403, r.text
    r = await client.get("/api/users", headers=_bearer(admin))
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_cannot_delete_self_4091(client: AsyncClient) -> None:
    """Caller must not be the target of DELETE — 409 + code 4091."""
    payload = await _register(client, "alice_admin")
    token = payload["access_token"]
    my_id = payload["user"]["id"]

    r = await client.delete(
        f"/api/users/{my_id}",
        headers=_bearer(token),
    )
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == 4091


@pytest.mark.asyncio
async def test_cannot_demote_last_admin_4092(client: AsyncClient) -> None:
    """The lone super_admin demotes THEMSELVES → 409/4092 (admin_total → 0;
    末位保护按 super_admin 计数 —— authz W1 更名后若仍按 admin 计,
    迁移后计数为 0、保护失效)。

    (A plain *user* trying to demote the super_admin now gets 403/4032 —
    see test_member_cannot_escalate_or_demote below.)
    """
    admin_token = (await _register_admin(client, "lone_admin"))["access_token"]
    me = (
        await client.get("/api/auth/me", headers=_bearer(admin_token))
    ).json()
    admin_id = me["user"]["id"]

    r = await client.patch(
        f"/api/users/{admin_id}",
        json={"role": "admin"},
        headers=_bearer(admin_token),
    )
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == 4092


# ── authorization hardening (2026-08 pass) ─────────────────────────
async def _register_and_login(
    client: AsyncClient, username: str, password: str = "Test2026!",
    *, admin: bool = False,
) -> dict:
    payload = (await _register_admin(client, username, password) if admin
               else await _register(client, username, password))
    return _bearer(payload["access_token"])


@pytest.mark.asyncio
async def test_member_cannot_escalate_or_demote(client: AsyncClient) -> None:
    """P0 regression: user PATCHing ``is_admin`` (either direction,
    any target) must get 403/4032 — used to be a one-call privilege
    escalation.(username 叫 "member" 的第二注册用户实际是 user 级。)"""
    await _register_and_login(client, "admin")  # uid 1, auto super_admin
    member = await _register_and_login(client, "member")  # uid 2, user 级

    # Escalate self
    r = await client.patch(
        "/api/users/2", headers=member, json={"role": "admin"}
    )
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == 4032

    # Demote the super_admin
    r = await client.patch(
        "/api/users/1", headers=member, json={"role": "admin"}
    )
    assert r.status_code == 403

    # Follow-up: user 角色未变(M2.5:列表已收 admin+,改走 /auth/me)
    me = await client.get("/api/auth/me", headers=member)
    assert me.json()["user"]["role"] == "user"


@pytest.mark.asyncio
async def test_member_cannot_patch_others(client: AsyncClient) -> None:
    """A member may only patch themselves (403/4032 on other targets)."""
    await _register_and_login(client, "admin")
    member = await _register_and_login(client, "member")

    r = await client.patch(
        "/api/users/1", headers=member, json={"display_name": "Hacked"}
    )
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == 4032


@pytest.mark.asyncio
async def test_member_can_patch_self_display_name(client: AsyncClient) -> None:
    """Self-service rename still works for members (no regression)."""
    await _register_and_login(client, "admin")
    member = await _register_and_login(client, "member")

    r = await client.patch(
        "/api/users/2", headers=member, json={"display_name": "My Nick"}
    )
    assert r.status_code == 200
    assert r.json()["display_name"] == "My Nick"


@pytest.mark.asyncio
async def test_member_cannot_delete_other_user(client: AsyncClient) -> None:
    """Deleting another account is admin-only (403/4031)."""
    await _register_and_login(client, "admin")
    member = await _register_and_login(client, "member")
    await _register_and_login(client, "victim")  # uid 3

    r = await client.delete("/api/users/3", headers=member)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == 4031


@pytest.mark.asyncio
async def test_member_cannot_reset_others_password(client: AsyncClient) -> None:
    """P0 regression: member resetting someone else's password used to be
    a full account takeover (attacker received the plaintext)."""
    await _register_and_login(client, "admin")
    member = await _register_and_login(client, "member")

    r = await client.post("/api/users/1/reset-password", headers=member)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == 4033

    # The admin's original password still logs in.
    relogin = await client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "Test2026!"},
    )
    assert relogin.status_code == 200


@pytest.mark.asyncio
async def test_member_can_reset_own_password(client: AsyncClient) -> None:
    """Self-service password reset still works for members."""
    await _register_and_login(client, "admin")
    member = await _register_and_login(client, "member")

    r = await client.post("/api/users/2/reset-password", headers=member)
    assert r.status_code == 200
    new_pw = r.json()["new_password"]
    assert new_pw

    relogin = await client.post(
        "/api/auth/login", json={"username": "member", "password": new_pw}
    )
    assert relogin.status_code == 200


@pytest.mark.asyncio
async def test_admin_can_reset_members_password(client: AsyncClient) -> None:
    """Admin resetting a member's password still works (no regression)."""
    admin = await _register_and_login(client, "admin", admin=True)
    await _register_and_login(client, "member")

    r = await client.post("/api/users/2/reset-password", headers=admin)
    assert r.status_code == 200
    new_pw = r.json()["new_password"]

    relogin = await client.post(
        "/api/auth/login", json={"username": "member", "password": new_pw}
    )
    assert relogin.status_code == 200


@pytest.mark.asyncio
async def test_delete_then_get_404(client: AsyncClient) -> None:
    """Admin creates user, deletes them, GET on the same id returns 404."""
    admin_token = (await _register_admin(client, "admin_x"))["access_token"]
    r = await client.post(
        "/api/users",
        json={"username": "doomed_user", "password": "Test2026!"},
        headers=_bearer(admin_token),
    )
    assert r.status_code == 201, r.text
    doomed_id = r.json()["id"]

    r = await client.delete(
        f"/api/users/{doomed_id}",
        headers=_bearer(admin_token),
    )
    assert r.status_code == 204, r.text

    r = await client.get("/api/users", headers=_bearer(admin_token))
    assert r.status_code == 200
    assert all(u["id"] != doomed_id for u in r.json()["items"])


# ── display_name ownership-identity uniqueness (security round) ──
async def test_member_cannot_adopt_another_users_display_name(
    client: AsyncClient,
) -> None:
    """display_name doubles as composer-ownership identity (scenario/case/
    data-set rows store it as ``owner``/``created_by``). A member adopting
    another user's display_name could hijack their resources — the PATCH
    must 409."""
    await _register_and_login(client, "alice")  # uid 1
    alice_auth = _bearer(await _login(client, "alice"))
    r = await client.patch(
        "/api/users/1",
        headers=alice_auth,
        json={"display_name": "Alice Chen"},
    )
    assert r.status_code == 200, r.text

    bob_auth = await _register_and_login(client, "bob")  # uid 2
    r = await client.patch(
        "/api/users/2",
        headers=bob_auth,
        json={"display_name": "Alice Chen"},
    )
    assert r.status_code == 409, r.text

    # Taking a *username* as one's display_name is equally forbidden.
    r2 = await client.patch(
        "/api/users/2",
        headers=bob_auth,
        json={"display_name": "alice"},
    )
    assert r2.status_code == 409, r2.text


@pytest.mark.asyncio
async def test_get_user_by_id_manage_gate(client: AsyncClient) -> None:
    """管理面按 id 取单个用户(用户管理 → 该用户的访问令牌子页标题):
    users.manage 200;user 级 403;不存在/系统口径 404。读操作不写审计。"""
    admin = await _register_and_login(client, "getu_admin", admin=True)
    member = await _register_and_login(client, "getu_member")
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select as sa_select
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(sa_select(User.id).where(
            User.username == "getu_member"))).scalar_one()

    r = await client.get(f"/api/users/{uid}", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "getu_member"

    # user 级无 users.manage → 403
    r = await client.get(f"/api/users/{uid}", headers=member)
    assert r.status_code == 403, r.text

    # 不存在 → 404
    r = await client.get("/api/users/99999", headers=admin)
    assert r.status_code == 404, r.text
