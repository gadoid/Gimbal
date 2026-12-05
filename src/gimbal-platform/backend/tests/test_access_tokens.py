"""访问令牌(webhook v4 §2–§5)— 认证分流、生命周期、范围、权限矩阵。

替代 v3 的 test_inbound_identity.py;共享助手(GET_STEP/_register/_gtk
等)在此导出,test_adhoc_run / test_token_scope 复用。
"""
from __future__ import annotations
import pytest  # noqa: E402

import sqlalchemy as sa
from httpx import AsyncClient

from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models import ServiceIdentity
from app.models.permission import AuditLog
from app.models.user import User
from app.services import access_token as at_svc

from .helpers import make_draft as _draft, wait_until as _wait
from .inbound_fixtures import (
    mk_token, seed_alias
)

# ── 共享助手(供 test_adhoc_run / test_token_scope 复用)─────────

GET_STEP = {"kind": "step", "id": "s1", "call": {
    "protocol": "http", "service": "svc", "method": "GET", "path": "/x"},
    "request": {"kind": "request", "body": {}}, "strategy": []}
POST_STEP = {"kind": "step", "id": "s1", "call": {
    "protocol": "http", "service": "svc", "method": "POST", "path": "/x"},
    "request": {"kind": "request", "body": {}}, "strategy": []}


async def _register(client: AsyncClient, username: str) -> dict:
    await client.post("/api/auth/register", json={
        "username": username, "password": "pw123456",
        "display_name": username})
    r = await client.post("/api/auth/login", json={
        "username": username, "password": "pw123456"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _register_role(client: AsyncClient, username: str,
                         role: str) -> dict:
    """注册后直插提权到 role(测试直改,免 admin 走管理面的副作用)。"""
    h = await _register(client, username)
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(User).where(
            User.username == username))).scalar_one()
        row.role = role
        await s.commit()
    # role 不进 JWT,每请求查库 → 头不用换
    return h


async def _user_id(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(User.id).where(User.username == username))).scalar_one()


def _gtk(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _api_token(client: AsyncClient, h: dict, body: dict) -> dict:
    r = await client.post("/api/access-tokens", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _add_credential(username: str, alias: str = "qa-cred") -> int:
    """四件套:条目 alias(username-ref)+ 本人池账户;返回账户 id
    (令牌范围 authIds 存账户 id)。"""
    from .conftest import seed_identity_fixture
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(sa.select(User.id).where(
            User.username == username))).scalar_one()
        return await seed_identity_fixture(
            s, alias=alias, username=f"{alias}-u", password="p",
            service="svc", owner_id=uid)


async def _seed_alias_account(name: str, username: str, owner_id: int,
                              *, base_url: str | None = None) -> int:
    """seed_alias 之上的取用账户(条目服务键进注入清单 → S5 需池内
    可解;条目 default-ref → 同名系统默认账户)。返回账户 id。"""
    from app.core.security import fernet_encrypt
    from app.models import AuthAccount, Service
    from .helpers import seed_deployment
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.text(
            "SELECT id FROM environments WHERE is_default = TRUE"
        ))).scalar()
        # 主档行幂等(seed_alias 已补同款行;两处都建会撞 name 唯一键)
        if (await s.execute(sa.select(Service.id).where(
                Service.name == name))).scalar_one_or_none() is None:
            s.add(Service(name=name, system=name, kind="plate"))
        acc = AuthAccount(owner_id=owner_id, system=name, env_id=env,
                          username=username,
                          password_enc=fernet_encrypt("p"), is_default=True)
        s.add(acc)
        await s.commit()
        return acc.id


async def _exec_done(execution_id: int) -> None:
    """等队列任务体收口到终态(测试收尾的跨 schema 泄漏防线;
    helpers._wait 只吃同步谓词,这里自旋)。"""
    import asyncio
    from app.models.execution import Execution as _E

    async def _done() -> bool:
        async with db_module.SessionLocal() as s:
            ex = await s.get(_E, execution_id)
            return ex is not None and ex.status in ("done", "failed",
                                                    "canceled")

    for _ in range(200):
        if await _done():
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"execution {execution_id} 未在 10s 内终态")


async def _recent_audit(token_id: int) -> list[AuditLog]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(AuditLog).where(
            AuditLog.resource_type == "access_token",
            AuditLog.resource_id == str(token_id))
            .order_by(AuditLog.id.desc()))).scalars().all())


# ── 认证分流矩阵(§3.1 ① / §5.4)─────────────────────────────────


class TestAuthFork:
    async def test_jwt_path_unchanged(self, client: AsyncClient):
        h = await _register(client, "p1_alice")
        r = await client.get("/api/executions", headers=h)
        assert r.status_code == 200

    async def test_bad_token_401_and_audited(self, client):
        r = await client.get("/api/executions", headers=_gtk("gtk_nope"))
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_invalid"
        # 未命中:资源列为空,只进审计面板
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(sa.select(AuditLog).where(
                AuditLog.action == "inbound.denied"))).scalars().all()
            assert rows and rows[-1].resource_id is None

    async def test_revoked_same_as_missing(self, client):
        uid = await _user_id((await _register(client, "rv_u")) and "rv_u")
        tid, plain = await mk_token(principal_id=uid, revoked=True)
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_invalid"
        # hash 命中已吊销令牌 → 被拒请求归到该令牌名下(§7.2)
        rows = await _recent_audit(tid)
        assert rows and rows[0].action == "inbound.denied"
        assert rows[0].resource_id == str(tid)

    async def test_expired_401(self, client):
        await _register(client, "exp_u")
        uid = await _user_id("exp_u")
        _, plain = await mk_token(principal_id=uid, days=-1)
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_expired"

    async def test_invalidated_401(self, client):
        await _register(client, "inv_u")
        uid = await _user_id("inv_u")
        _, plain = await mk_token(principal_id=uid, invalidated=True)
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_invalidated"

    async def test_owner_role_user_can_use(self, client):
        """authz W5:「属主角色不低于 admin」使用门删除 —— user 角色的
        个人令牌照常调用(token_owner_ineligible 不再产生,存量由
        0036 恢复)。"""
        await _register(client, "role_first")   # 占首注(admin)
        from .inbound_fixtures import mk_user
        uid = await mk_user("role_u", role="user")
        _, plain = await mk_token(principal_id=uid)
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 200, r.text

    async def test_owner_deactivated_401(self, client):
        await _register(client, "deact_u")
        uid = await _user_id("deact_u")
        _, plain = await mk_token(principal_id=uid)
        async with db_module.SessionLocal() as s:
            row = await s.get(User, uid)
            row.is_active = False
            await s.commit()
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_invalidated"

    async def test_legacy_prefixes_401_with_message(self, client):
        for legacy in ("gic_abc", "ggt_abc"):
            r = await client.get("/api/executions", headers=_gtk(legacy))
            assert r.status_code == 401
            assert r.json()["detail"]["code"] == "token_invalid"
            assert "gtk_" in r.json()["detail"]["message"]

    async def test_token_cannot_call_management(self, client):
        """令牌不能管理令牌(§2.2:D8)——管理端点只认 JWT → 401。"""
        await _register(client, "mgmt_u")
        uid = await _user_id("mgmt_u")
        tid, plain = await mk_token(principal_id=uid)
        r = await client.get("/api/access-tokens", headers=_gtk(plain))
        assert r.status_code == 401


# ── 令牌 API:创建 / 额度 / 明文一次性(§5.1)─────────────────────


class TestTokenApi:
    async def test_create_one_time_plaintext(self, client):
        h = await _register_role(client, "mk_member", "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "agent", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        assert out["token"].startswith("gtk_")
        # 列表不返回明文,只有 hint
        r = await client.get("/api/access-tokens", headers=h)
        item = next(t for t in r.json()["items"] if t["name"] == "agent")
        assert "…" in item["tokenHint"] and "gtk_" not in item["tokenHint"]
        assert len(item["tokenHint"]) == 9
        assert item["status"] == "active"

    async def test_create_with_callback_returns_secret_once(self, client):
        h = await _register_role(client, "cb_member", "admin")
        import app.services.access_token as at
        orig = at.callback_allowlist
        at.callback_allowlist = lambda: ["cb.example.local"]
        try:
            out = await _api_token(client, h, {
                "kind": "personal", "name": "cbt", "ttlDays": 30,
                "callbackUrl": "https://cb.example.local/hook",
                "scope": {"aliases": [], "authIds": []}})
            assert out.get("callbackSecret")
            r = await client.get("/api/access-tokens", headers=h)
            item = next(t for t in r.json()["items"] if t["name"] == "cbt")
            assert item["callbackSecretSet"] is True
            assert "callbackSecret" not in item
        finally:
            at.callback_allowlist = orig

    async def test_callback_host_not_allowed_422(self, client):
        h = await _register_role(client, "cb2_member", "admin")
        r = await client.post("/api/access-tokens", headers=h, json={
            "kind": "personal", "name": "bad", "ttlDays": 30,
            "callbackUrl": "https://evil.example.com/hook",
            "scope": {"aliases": [], "authIds": []}})
        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "callback_host_not_allowed"

    async def test_personal_quota_5(self, client):
        h = await _register_role(client, "q_member", "admin")
        for i in range(5):
            await _api_token(client, h, {
                "kind": "personal", "name": f"t{i}", "ttlDays": 30,
                "scope": {"aliases": [], "authIds": []}})
        r = await client.post("/api/access-tokens", headers=h, json={
            "kind": "personal", "name": "t5", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "token_limit_reached"
        # 吊销一张后腾出额度(吊销不占)
        first = (await client.get("/api/access-tokens", headers=h)
                 ).json()["items"][-1]
        await client.delete(f"/api/access-tokens/{first['id']}", headers=h)
        r = await client.post("/api/access-tokens", headers=h, json={
            "kind": "personal", "name": "t5", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        assert r.status_code == 201

    async def test_user_role_can_issue_and_revoke(self, client):
        """authz W5:user 角色可签发、查看与吊销(乃至管理)自己的
        个人令牌(签发门删除)。"""
        await _register(client, "plain_u")
        login = await client.post("/api/auth/login", json={
            "username": "plain_u", "password": "pw123456"})
        h_own = {"Authorization": f"Bearer {login.json()['access_token']}"}
        # user 角色直接签发(W5:不再 403)
        out = await _api_token(client, h_own, {
            "kind": "personal", "name": "mine", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = out["id"] if "id" in out else None
        if tid is None:
            async with db_module.SessionLocal() as s:
                tok = (await s.execute(sa.select(AccessToken).where(
                    AccessToken.token_hash == at_svc.sha256_hex(out["token"]))
                )).scalar_one()
                tid = tok.id
        h_plain = await _register(client, "plain_u2")  # 另一个 user:404
        r = await client.delete(f"/api/access-tokens/{tid}",
                                headers=h_plain)
        assert r.status_code == 404
        # 属主(user 角色)可吊销自己的
        r = await client.delete(f"/api/access-tokens/{tid}", headers=h_own)
        assert r.status_code == 200


# ── 生命周期:renew / regenerate / revoke / invalidate(§3.4)──────


class TestLifecycle:
    async def _mk(self, client, username):
        h = await _register_role(client, username, "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "lc", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        return h, tid, out["token"]

    async def test_renew_extends_expiry(self, client):
        h, tid, _ = await self._mk(client, "lc1")
        r = await client.post(f"/api/access-tokens/{tid}/renew",
                              headers=h, json={"ttlDays": 90})
        assert r.status_code == 200
        item = next(t for t in (await client.get(
            "/api/access-tokens", headers=h)).json()["items"]
            if t["id"] == tid)
        assert item["status"] == "active"

    async def test_renew_gate_owner_any_role_admin_narrowed(self, client):
        """authz W5 写面矩阵:属主(任意角色,含 user)可续期自己的;
        admin(ops.write,无 users.manage)代管他人个人令牌 → 404;
        super_admin(users.manage 管理面)→ 200。"""
        from .inbound_fixtures import mk_user
        h_admin = await _register_role(client, "lcg_a", "admin")
        out = await _api_token(client, h_admin, {
            "kind": "personal", "name": "lcg", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h_admin)
               ).json()["items"][0]["id"]
        # admin(旧口径可代管)→ 404
        h_other_admin = await _register_role(client, "lcg_b", "admin")
        r = await client.post(
            f"/api/access-tokens/{tid}/renew", headers=h_other_admin,
            json={"ttlDays": 90})
        assert r.status_code == 404, r.text
        # super_admin 管理面 → 200
        h_root = await _admin_headers(client)
        r = await client.post(
            f"/api/access-tokens/{tid}/renew", headers=h_root,
            json={"ttlDays": 90})
        assert r.status_code == 200, r.text
        # user 角色属主管理自己的 → 200(把令牌挪给 user 属主)
        await mk_user("lcg_u", role="user")
        async with db_module.SessionLocal() as s2:
            tok = await s2.get(AccessToken, tid)
            tok.principal_id = (await s2.execute(
                sa.select(User.id).where(User.username == "lcg_u"))
            ).scalar_one()
            await s2.commit()
        login = await client.post("/api/auth/login", json={
            "username": "lcg_u", "password": "x"})
        h_u = {"Authorization": f"Bearer {login.json()['access_token']}"}
        r = await client.post(
            f"/api/access-tokens/{tid}/renew", headers=h_u,
            json={"ttlDays": 90})
        assert r.status_code == 200, r.text

    async def test_renew_invalidated_409(self, client):
        h, tid, _ = await self._mk(client, "lc2")
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            tok.invalidated_at = at_svc.now_utc()
            tok.invalidated_reason = "password"
            await s.commit()
        r = await client.post(f"/api/access-tokens/{tid}/renew",
                              headers=h, json={"ttlDays": 90})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "regenerate_required"

    async def test_regenerate_new_plaintext_old_401(self, client):
        h, tid, old_plain = await self._mk(client, "lc3")
        r = await client.post(f"/api/access-tokens/{tid}/regenerate",
                              headers=h)
        assert r.status_code == 200
        new_plain = r.json()["token"]
        assert new_plain != old_plain
        r = await client.get("/api/executions", headers=_gtk(old_plain))
        assert r.status_code == 401
        r = await client.get("/api/executions", headers=_gtk(new_plain))
        assert r.status_code == 200

    async def test_regenerate_clears_invalidated(self, client):
        h, tid, _ = await self._mk(client, "lc4")
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            tok.invalidated_at = at_svc.now_utc()
            tok.invalidated_reason = "admin"
            await s.commit()
        r = await client.post(f"/api/access-tokens/{tid}/regenerate",
                              headers=h)
        assert r.status_code == 200
        item = next(t for t in (await client.get(
            "/api/access-tokens", headers=h)).json()["items"]
            if t["id"] == tid)
        assert item["status"] == "active"
        assert item["invalidatedReason"] is None

    async def test_revoke_terminal_idempotent(self, client):
        h, tid, plain = await self._mk(client, "lc5")
        r = await client.delete(f"/api/access-tokens/{tid}", headers=h)
        assert r.status_code == 200
        assert r.json()["revoked"] is True
        # 再吊销幂等 200
        r = await client.delete(f"/api/access-tokens/{tid}", headers=h)
        assert r.status_code == 200
        # 写操作 409;明文 401
        r = await client.post(f"/api/access-tokens/{tid}/renew",
                              headers=h, json={"ttlDays": 30})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "token_revoked"
        r = await client.get("/api/executions", headers=_gtk(plain))
        assert r.status_code == 401

    async def test_admin_force_invalidate_with_note(self, client):
        h = await _register_role(client, "fi_member", "admin")
        await _api_token(client, h, {
            "kind": "personal", "name": "fi", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        # 首个注册者是 admin(空库);造 admin 头
        h_admin = await _register(client, "fi_admin0") \
            if False else await _admin_headers(client)
        r = await client.post(f"/api/access-tokens/{tid}/invalidate",
                              headers=h_admin,
                              json={"note": "疑似在 CI 日志中泄露"})
        assert r.status_code == 200
        item = next(t for t in (await client.get(
            "/api/access-tokens", headers=h)).json()["items"]
            if t["id"] == tid)
        assert item["status"] == "invalidated"
        assert item["invalidatedReason"] == "admin"
        # 属主收到带处置说明的通知
        from app.models.permission import Notification
        async with db_module.SessionLocal() as s:
            note = (await s.execute(sa.select(Notification).where(
                Notification.title.contains("fi")))).scalars().first()
        assert note is not None and "CI 日志" in (note.body or "")

    async def test_admin_all_view_and_filters(self, client):
        h = await _register_role(client, "av1", "admin")
        h2 = await _register_role(client, "av2", "admin")
        await _api_token(client, h, {
            "kind": "personal", "name": "mine", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        # 第二人一张个人令牌(all 视图按属主过滤的靶子)
        await mk_token(principal_id=await _user_id("av2"), name="pt")
        h_admin = await _admin_headers(client)
        r = await client.get("/api/access-tokens?all=1", headers=h_admin)
        assert r.status_code == 200
        items = r.json()["items"]
        assert all("principalName" in i for i in items)
        # member 不能用 all
        r = await client.get("/api/access-tokens?all=1", headers=h)
        assert r.status_code == 403

    async def test_detail_gate_owner_platform_and_manage(self, client):
        """authz W4 详情闸三态:本人 200;admin(ops.write,无
        users.manage)他人个人令牌 404;super_admin(管理面,dev-plan
        W4「勿扩大化」保留)200。执行/投递面的收敛不受此影响。"""
        h_owner = await _register_role(client, "dgv_o", "admin")
        made = (await client.post("/api/access-tokens", headers=h_owner, json={
            "kind": "personal", "name": "dgv", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}}))
        assert made.status_code == 201, made.text
        tid = made.json()["id"]
        r = await client.get(f"/api/access-tokens/{tid}", headers=h_owner)
        assert r.status_code == 200, r.text
        h_ops = await _register_role(client, "dgv_a", "admin")
        r = await client.get(f"/api/access-tokens/{tid}", headers=h_ops)
        assert r.status_code == 404, r.text
        h_root = await _admin_headers(client)
        r = await client.get(f"/api/access-tokens/{tid}", headers=h_root)
        assert r.status_code == 200, r.text

    async def test_admin_owner_name_filter(self, client):
        """2026-11-05 修复轮评审 P3-4/P3-3:ownerName 按用户名/昵称模糊
        (不区分大小写);输入里的 % / _ 按字面匹配,不当 LIKE 通配符
        (未转义时 '%'/'_' 会命中全部属主)。"""
        ha = await _register_role(client, "ownalpha", "admin")
        hb = await _register_role(client, "ownbeta", "admin")
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(User).where(
                User.username == "ownalpha").values(display_name="Alice Liddell"))
            await s.execute(sa.update(User).where(
                User.username == "ownbeta").values(display_name="50%_off"))
            await s.commit()
        for h, name in ((ha, "tok-a"), (hb, "tok-b")):
            await _api_token(client, h, {
                "kind": "personal", "name": name, "ttlDays": 30,
                "scope": {"aliases": [], "authIds": []}})
        h_admin = await _admin_headers(client)

        async def names(q: str) -> list[str]:
            r = await client.get("/api/access-tokens", headers=h_admin,
                                 params={"all": "1", "kind": "all", "ownerName": q})
            assert r.status_code == 200, r.text
            return sorted(i["name"] for i in r.json()["items"])

        assert await names("alpha") == ["tok-a"]        # 用户名
        assert await names("LIDDELL") == ["tok-a"]      # 昵称,不分大小写
        assert await names("%") == ["tok-b"]            # 字面 %
        assert await names("_") == ["tok-b"]            # 字面 _
        assert await names("nobody") == []

    async def test_admin_owner_id_filter_and_quota(self, client):
        """定属主视图(用户管理 → 该用户的访问令牌子页):all=1&owner=
        <id> 数值精确过滤;quota.used 按该属主 personal 未吊销全量计
        (与创建闸同口径),不随 status 筛选缩水。"""
        ha = await _register_role(client, "ownid1", "admin")
        hb = await _register_role(client, "ownid2", "admin")
        for h, name in ((ha, "tok-1"), (ha, "tok-2"), (hb, "tok-3")):
            await _api_token(client, h, {
                "kind": "personal", "name": name, "ttlDays": 30,
                "scope": {"aliases": [], "authIds": []}})
        # 属主 a 吊销一张:不占额度,但列表仍可见(status=revoked)
        tid = (await client.get("/api/access-tokens",
                                headers=ha)).json()["items"][0]["id"]
        assert (await client.delete(
            f"/api/access-tokens/{tid}", headers=ha)).status_code == 200
        h_admin = await _admin_headers(client)
        uid_a = await _user_id("ownid1")

        r = await client.get("/api/access-tokens", headers=h_admin,
                             params={"all": "1", "owner": uid_a})
        assert r.status_code == 200, r.text
        body = r.json()
        assert sorted(i["name"] for i in body["items"]) == ["tok-1", "tok-2"]
        assert body["quota"] == {"used": 1, "limit": 5}   # 吊销的不占额度

        # status=revoked 只回被吊销那张(id 倒序 items[0]=tok-2),但
        # used 仍是属主未吊销全量(2-1=1),不随筛选缩水
        r = await client.get("/api/access-tokens", headers=h_admin,
                             params={"all": "1", "owner": uid_a,
                                     "status": "revoked"})
        body = r.json()
        assert [i["name"] for i in body["items"]] == ["tok-2"]
        assert body["quota"]["used"] == 1

        # 无 users.manage 不得用 owner 视图
        r = await client.get("/api/access-tokens", headers=hb,
                             params={"all": "1", "owner": uid_a})
        assert r.status_code == 403

async def _admin_headers(client: AsyncClient) -> dict:
    """直插 admin(mk_user 口令 = x;首注 admin 规则不可依赖 —— 各测试
    注册顺序不同)。"""
    from .inbound_fixtures import mk_user
    await mk_user("root_admin", role="super_admin")
    r = await client.post("/api/auth/login", json={
        "username": "root_admin", "password": "x"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ── 范围(§3.2 / §3.3 缺项分类 / D4 空维度)──────────────────────


class TestScopeApi:
    async def test_scope_put_and_dry_run(self, client):
        await seed_alias("fin-test")
        await seed_alias("logi-test")
        h = await _register_role(client, "sc1", "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "sc", "ttlDays": 30,
            "scope": {"aliases": ["fin-test"], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        # dryRun:返回影响面,不落库
        r = await client.put(f"/api/access-tokens/{tid}/scope",
                             params={"dryRun": "1"}, headers=h,
                             json={"aliases": [], "authIds": []})
        assert r.status_code == 200
        assert "unsatisfied" in r.json()
        item = next(t for t in (await client.get(
            "/api/access-tokens", headers=h)).json()["items"]
            if t["id"] == tid)
        assert item["scopeCounts"]["aliases"] == 1
        # 正式替换:空维度合法(D4)
        r = await client.put(f"/api/access-tokens/{tid}/scope", headers=h,
                             json={"aliases": [], "authIds": []})
        assert r.status_code == 200
        item = next(t for t in (await client.get(
            "/api/access-tokens", headers=h)).json()["items"]
            if t["id"] == tid)
        assert item["scopeCounts"] == {"aliases": 0, "auths": 0}

    async def test_scope_unknown_objects_422(self, client):
        h = await _register_role(client, "sc2", "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "sc2", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        r = await client.put(f"/api/access-tokens/{tid}/scope", headers=h,
                             json={"aliases": ["no-such"], "authIds": []})
        assert r.status_code == 422

class TestRunScope:
    """POST /api/runs 的令牌范围闸(§3.1 ⑤,缺项分类)。"""

    async def test_scope_denied_403_with_classification(self, client):
        await seed_alias("fin-test", base_url="https://fin.local")
        await seed_alias("wms-test", base_url="https://wms.local")
        h = await _register_role(client, "rs1", "admin")
        # 场景引用 fin-test(经别名解析)+ authored 直连 svc-direct
        draft = _draft("sc-rs1", steps=[GET_STEP])
        draft["definition"]["config"]["services"] = {"svc": ""}
        await client.post("/api/scenarios", headers=h, json=draft)
        await _api_token(client, h, {
            "kind": "personal", "name": "rs", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})   # 空范围
        tok = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]
        # 场景步骤 service=svc,未配置别名 → 引擎地址缺口,不在范围判定
        # (③层未命中);构造命中:把别名直接当 service 键
        draft2 = _draft("sc-rs2", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="fin-test"))])
        await client.post("/api/scenarios", headers=h, json=draft2)
        _, plain = await mk_token(
            principal_id=await _user_id("rs1"),
            scope_aliases=["wms-test"])       # 范围里有 wms,没有 fin
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rs2"})
        assert r.status_code == 403
        detail = r.json()["detail"]
        assert detail["code"] == "resource_not_allowed"
        missing = detail["missing"]
        assert missing == [{"kind": "alias", "name": "fin-test",
                            "deleted": False}]   # 对象存在 = 未授权

    async def test_scope_auth_deterministic_pick_not_candidate_set(
            self, client, monkeypatch):
        """D1 收口(2026-11-22):范围复核对齐执行链确定性选账。同
        (system, username) 双账户跨 env 并存(唯一约束含 env_id,允许),
        条目 ref 标签指向范围外账户 B、范围只含同引用的账户 A —— 旧
        候选集口径因 A 在范围而放行,执行 _pick_one 同标签唯一确定选 B,
        越权注入范围外凭证。收口后:复核按确定性命中账户对账 → 反例
        403 未授权 / 正例(范围含 B)201。"""
        await seed_alias("d1-svc", base_url="https://d1.local")
        h = await _register_role(client, "rsd1", "admin")
        uid = await _user_id("rsd1")
        from app.core.security import fernet_encrypt
        from app.models import AuthAccount
        from app.models.environment import Environment
        async with db_module.SessionLocal() as s:
            env_x = (await s.execute(sa.text(
                "SELECT id FROM environments WHERE is_default = TRUE"
            ))).scalar()
            env_y = Environment(name="d1-env-y", is_default=False)
            s.add(env_y)
            await s.flush()
            a = AuthAccount(owner_id=uid, system="d1-svc", env_id=env_x,
                            username="d1-u", is_default=False,
                            password_enc=fernet_encrypt("p"))
            b = AuthAccount(owner_id=uid, system="d1-svc", env_id=env_y.id,
                            username="d1-u", is_default=False,
                            password_enc=fernet_encrypt("p"))
            s.add_all([a, b])
            await s.flush()
            acc_x, acc_y = a.id, b.id
            # 条目标签=envY → 地址链也按 envY 解:部署表补 envY 地址
            from .helpers import seed_deployment
            await seed_deployment(s, "d1-svc", "https://d1-y.local",
                                  env_id=env_y.id)
            # 条目标签改指 env Y(旧 seed_alias 挂默认环境 + default-ref)
            ident = (await s.execute(sa.select(ServiceIdentity).where(
                ServiceIdentity.alias_name == "d1-svc"))).scalar_one()
            ident.env_id = env_y.id
            ident.ref_mode = "username"
            ident.ref_username = "d1-u"
            await s.commit()
        draft = _draft("sc-rsd1", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="d1-svc"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        # 反例:范围含标签 X 的 A,不含条目实际命中的 B → 403
        _, plain = await mk_token(principal_id=uid, scope_aliases=["d1-svc"],
                                  scope_auths=[acc_x])
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rsd1"})
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["missing"] == [
            {"kind": "auth", "name": "d1-svc", "deleted": False}]
        # 正例:范围含确定性命中的 B → 过闸派发
        from app.services import run_dispatcher as rd
        cap: list[int] = []

        async def _fake_fanout(*, db_factory, execution_id, **kw):
            cap.append(execution_id)
            await rd.transition_with_retry(
                db_factory, execution_id, rd.STATUS_DONE)

        monkeypatch.setattr(rd, "_fanout", _fake_fanout)
        _, plain2 = await mk_token(principal_id=uid, scope_aliases=["d1-svc"],
                                   scope_auths=[acc_y])
        r2 = await client.post("/api/runs", headers=_gtk(plain2), json={
            "scenarioId": "sc-rsd1"})
        assert r2.status_code == 201, r2.text
        await _wait(lambda: len(cap) == 1)

    async def test_scope_deleted_object_classification(self, client):
        await seed_alias("gone-test", base_url="https://gone.local")
        h = await _register_role(client, "rs2", "admin")
        draft = _draft("sc-rs3", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="gone-test"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        _, plain = await mk_token(principal_id=await _user_id("rs2"),
                                  scope_aliases=["gone-test"])
        # 对象删除后范围行级联消失 → 缺项分类为「已删除」
        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa.select(ServiceIdentity).where(
                ServiceIdentity.alias_name == "gone-test"))).scalar_one()
            await s.delete(row)
            await s.commit()
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rs3"})
        assert r.status_code == 403
        assert r.json()["detail"]["missing"] == [
            {"kind": "alias", "name": "gone-test", "deleted": True}]

    async def test_scope_ok_passes_and_audited(self, client, monkeypatch):
        h = await _register_role(client, "rs3", "admin")
        await seed_alias("ok-test", base_url="https://ok.local")
        acc = await _seed_alias_account("ok-test", "ok-u",
                                        await _user_id("rs3"))
        draft = _draft("sc-rs4", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="ok-test"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        # 条目服务键进注入清单 → 范围须同时含条目与可取用账户
        tid, plain = await mk_token(principal_id=await _user_id("rs3"),
                                    scope_aliases=["ok-test"],
                                    scope_auths=[acc])
        from app.services import run_dispatcher as rd
        cap: list[int] = []

        async def _fake_fanout(*, db_factory, execution_id, **kw):
            cap.append(execution_id)
            await rd.transition_with_retry(
                db_factory, execution_id, rd.STATUS_DONE)

        monkeypatch.setattr(rd, "_fanout", _fake_fanout)
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rs4"})
        assert r.status_code == 201, r.text
        await _wait(lambda: len(cap) == 1)
        await _exec_done(r.json()["executionId"])
        # inbound.run 审计:资源列 = access_token/tid
        rows = await _recent_audit(tid)
        assert any(x.action == "inbound.run" for x in rows)
        # 执行 config_json 追溯块(§7.1)
        from app.models.execution import Execution
        async with db_module.SessionLocal() as s:
            ex = await s.get(Execution, r.json()["executionId"])
            assert ex.token_id == tid
            cfg = ex.config_json
            assert cfg["token"] == {"id": tid, "name": "t", "kind": "personal"}
            assert cfg["resolvedServices"]["ok-test"]["source"] == "alias"

    async def test_out_of_scope_direct_recorded_not_blocked(self, client,
                                                            monkeypatch):
        """架构终态(2026-11-21):② 直连层退役 → 引用键一律别名形态进令牌
        范围(D15 范围外标记随层消失)。声明地址的裸键无别名行 =
        范围缺失 → 403(与别名被删同分类)。"""
        h = await _register_role(client, "rs4", "admin")
        draft = _draft("sc-rs5", steps=[GET_STEP])
        draft["definition"]["config"]["services"] = {"svc": "https://direct.local"}
        await client.post("/api/scenarios", headers=h, json=draft)
        _, plain = await mk_token(principal_id=await _user_id("rs4"))
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rs5"})
        assert r.status_code == 403, r.text
        assert {"kind": "alias", "name": "svc",
                "deleted": True} in r.json()["detail"]["missing"]

    async def test_setup_teardown_auth_refs_in_scope(self, client,
                                                     monkeypatch):
        """§3.2:config.setup/teardown 条目的 ${auth.*} 计入凭证集。"""
        h = await _register_role(client, "rs5", "admin")
        cred_id = await _add_credential("rs5", alias="setup-cred")
        fs_uid = await _user_id("rs5")
        # 条目 + 取用账户(非默认,避开与 setup-cred 的 svc 默认账户撞车)
        await seed_alias("free-svc", base_url="https://direct.local")
        fs_acc = await _seed_alias_account("free-svc", "fs-u", fs_uid)
        draft = _draft("sc-rs6", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="free-svc"))])
        draft["definition"]["config"]["services"] = {
            "free-svc": "https://direct.local"}
        draft["definition"]["config"]["setup"] = [
            {"key": "k", "kind": "assign",
             "params": {"value": "${auth.setup-cred.password}"}}]
        await client.post("/api/scenarios", headers=h, json=draft)
        # 范围不含该凭证 → 403 resource_not_allowed(kind=auth)
        _, plain = await mk_token(principal_id=await _user_id("rs5"))
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rs6"})
        assert r.status_code == 403
        assert {"kind": "auth", "name": "setup-cred",
                "deleted": False} in r.json()["detail"]["missing"]
        # 纳入范围后放行
        _, plain2 = await mk_token(principal_id=await _user_id("rs5"),
                                   scope_auths=[cred_id, fs_acc],
                                   scope_aliases=["free-svc"])  # 终态:别名形态进范围,账户亦授权
        from app.services import run_dispatcher as rd

        async def _fake_fanout(*, db_factory, execution_id, **kw):
            await rd.transition_with_retry(
                db_factory, execution_id, rd.STATUS_DONE)

        monkeypatch.setattr(rd, "_fanout", _fake_fanout)
        r = await client.post("/api/runs", headers=_gtk(plain2), json={
            "scenarioId": "sc-rs6"})
        assert r.status_code == 201, r.text
        await _exec_done(r.json()["executionId"])


class TestPrecheck:
    async def test_precheck_token_scope(self, client):
        await seed_alias("pc-test", base_url="https://pc.local")
        h = await _register_role(client, "pc1", "admin")
        draft = _draft("sc-pc1", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="pc-test"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        # 建一个方案(POST /scenarios/{id}/run-schemes)
        r = await client.post("/api/scenarios/sc-pc1/run-schemes", headers=h,
                              json={"name": "base", "payload": {}})
        assert r.status_code == 201, r.text
        scheme_id = r.json().get("schemeId") or r.json().get("id")
        tid, plain = await mk_token(principal_id=await _user_id("pc1"))
        # 令牌路径自动以当前令牌预检
        r = await client.post("/api/run/precheck", headers=_gtk(plain), json=[
            {"scenarioId": "sc-pc1", "schemeId": scheme_id}])
        assert r.status_code == 200, r.text
        item = r.json()[0]
        assert item["scopeMissing"] == [
            {"kind": "alias", "name": "pc-test", "deleted": False}]
        # JWT 传 tokenId 预检自己可管理的令牌
        r = await client.post(
            f"/api/run/precheck?tokenId={tid}", headers=h, json=[
                {"scenarioId": "sc-pc1", "schemeId": scheme_id}])
        assert r.status_code == 200
        assert r.json()[0]["scopeMissing"]


class TestInterfaceFace:
    async def test_token_with_graph_422(self, client):
        """D20:令牌请求带 graph 一律 422(graph 为 JWT 专属)。"""
        h = await _register_role(client, "if1", "admin")
        _, plain = await mk_token(principal_id=await _user_id("if1"))
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "graph": {"mode": "aggregate",
                      "units": [{"ref": "a", "scenarioId": "sc-x"}]}})
        assert r.status_code == 422
        detail = r.json()["detail"]
        assert detail["code"] == "inbound_field_not_allowed"
        assert "graph" in detail["message"]

    async def test_cancel_isolated_by_token(self, client):
        """D25:令牌只能取消本令牌发起的执行;他人令牌 cancel 404。"""
        from .execution_seed import seed_execution
        h = await _register_role(client, "if2", "admin")
        uid = await _user_id("if2")
        tid_a, plain_a = await mk_token(principal_id=uid)
        _, plain_b = await mk_token(principal_id=uid, name="t-b")
        # 执行要定得了域才谈得上取消(授权体系 1g-③):挂在属主的默认私有空间里,
        # 由 A 令牌发起 —— 定位不到项目的行对谁都 404(见 1g 专项)
        from app.models.execution import ExecutionJob

        async with db_module.SessionLocal() as s:
            ex = await seed_execution(s, owner_id=uid, token_id=tid_a,
                                      scenario_id="sc-if2", owner_name="if2",
                                      status="running", total_runs=1)
            s.add(ex)
            await s.flush()
            s.add(ExecutionJob(execution_id=ex.id, status="running",
                               kind="cases", payload={}))
            await s.commit()
            ex_id = ex.id
        # B 令牌看不到也取消不了 A 的执行
        r = await client.post(f"/api/executions/{ex_id}/cancel",
                              headers=_gtk(plain_b))
        assert r.status_code == 404
        # A 令牌取消自己的执行
        r = await client.post(f"/api/executions/{ex_id}/cancel",
                              headers=_gtk(plain_a))
        assert r.status_code == 200, r.text

    async def test_recent_calls_success_denied_and_revoked(self, client,
                                                           monkeypatch):
        """§7.2 最近调用:成功与被拒同列;吊销后的被拒归到该令牌;
        hash 未命中不出现在任何令牌下。"""
        h = await _register_role(client, "if5", "admin")
        await seed_alias("rc-test", base_url="https://rc.local")
        acc = await _seed_alias_account("rc-test", "rc-u",
                                        await _user_id("if5"))
        draft = _draft("sc-rc1", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="rc-test"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        tid, plain = await mk_token(principal_id=await _user_id("if5"),
                                    scope_aliases=["rc-test"],
                                    scope_auths=[acc])
        # ① 成功调用一次
        from app.services import run_dispatcher as rd

        async def _fake_fanout(*, db_factory, execution_id, **kw):
            await rd.transition_with_retry(
                db_factory, execution_id, rd.STATUS_DONE)

        monkeypatch.setattr(rd, "_fanout", _fake_fanout)
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rc1"})
        assert r.status_code == 201, r.text
        await _exec_done(r.json()["executionId"])
        # ② 被拒一次(范围外场景)
        draft2 = _draft("sc-rc2", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="no-such-alias"))])
        await client.post("/api/scenarios", headers=h, json=draft2)
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rc2"})
        assert r.status_code == 403
        # ③ 吊销后再被拒一次(401,hash 命中已吊销仍归档到该令牌)
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            tok.revoked_at = at_svc.now_utc()
            await s.commit()
        r = await client.post("/api/runs", headers=_gtk(plain), json={
            "scenarioId": "sc-rc1"})
        assert r.status_code == 401
        # ④ hash 未命中(随机明文)—— 不归任何令牌
        r = await client.get("/api/executions", headers=_gtk("gtk_nope"))
        assert r.status_code == 401
        # 详情:三条都在(倒序:吊销后拒绝 → 超范围拒绝 → 成功)
        r = await client.get(f"/api/access-tokens/{tid}", headers=h)
        assert r.status_code == 200, r.text
        calls = r.json()["recentCalls"]
        assert len(calls) >= 3
        kinds = [(c["denied"], c.get("reason")) for c in calls[:3]]
        assert kinds[0] == (True, "token_invalid")   # 吊销后拒绝(最新)
        assert kinds[1][0] is True                   # 超范围拒绝
        assert kinds[2][0] is False                  # 成功调用
        # 无关令牌(if5b 用户的另一张)不含这些记录
        h_other = await _register_role(client, "if6", "admin")
        _, plain_other = await mk_token(
            principal_id=await _user_id("if6"), name="other")
        r = await client.get("/api/access-tokens", headers=h_other)
        other_id = r.json()["items"][0]["id"]
        r = await client.get(f"/api/access-tokens/{other_id}",
                             headers=h_other)
        assert r.json()["recentCalls"] == []


# ── 范围对象生命周期(§4.1:改名级联)与明文规格(§4.1)────────────────


class TestScopeObjects:
    async def test_alias_rename_cascades_scope(self, client):
        """§4.1:条目改名级联到范围行(ON UPDATE CASCADE),授权随名走。

        (改名不是服务面操作 —— 引用键稳定是架构决策;此处钉 DB 级
        FK 契约,重建同条目时授权语义的底座。)
        """
        await seed_alias("ren-a", base_url="https://ren.local")
        h = await _register_role(client, "so1", "admin")
        tid, _ = await mk_token(principal_id=await _user_id("so1"),
                                scope_aliases=["ren-a"])
        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa.select(ServiceIdentity).where(
                ServiceIdentity.alias_name == "ren-a"))).scalar_one()
            row.alias_name = "ren-b"
            await s.commit()
        r = await client.get(f"/api/access-tokens/{tid}", headers=h)
        assert r.status_code == 200
        assert r.json()["scope"]["aliases"] == ["ren-b"]

    async def test_plaintext_and_hint_shape(self, client):
        """§4.1:明文 = gtk_ + 43 字符 urlsafe;hint = 随机部分前4…后4。"""
        h = await _register_role(client, "so2", "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "shape", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        token = out["token"]
        assert token.startswith("gtk_")
        assert len(token) == len("gtk_") + 43   # secrets.token_urlsafe(32)
        item = (await client.get("/api/access-tokens", headers=h)
                ).json()["items"][0]
        rand = token[len("gtk_"):]
        assert item["tokenHint"] == f"{rand[:4]}…{rand[-4:]}"


# ── 注册/保存面范围闸(§5.4 状态码约定:注册与保存 422)──────────────


class TestRegisterScopeGate:
    async def test_create_out_of_scope_422_then_in_scope_201(self, client):
        """令牌注册超范围场景 → 422 resource_not_allowed;范围补齐 → 201。"""
        await seed_alias("rg-out", base_url="https://out.local")
        h = await _register_role(client, "rg1", "admin")
        draft = _draft("sc-rg1", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="rg-out"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        # 空范围令牌注册 → 422(缺项「未授权」)
        _, plain = await mk_token(principal_id=await _user_id("rg1"))
        r = await client.post("/api/integration/tasks", headers=_gtk(plain),
                              json={"name": "t", "scenarioId": "sc-rg1",
                                    "identityMode": "personal",
                                    "triggerCron": "0 3 * * *"})
        assert r.status_code == 422, r.text
        detail = r.json()["detail"]
        assert detail["code"] == "resource_not_allowed"
        assert detail["missing"] == [{"kind": "alias", "name": "rg-out",
                                      "deleted": False}]
        # 范围补齐 → 201;JWT 注册不受令牌范围约束
        _, plain2 = await mk_token(principal_id=await _user_id("rg1"),
                                   scope_aliases=["rg-out"])
        r = await client.post("/api/integration/tasks", headers=_gtk(plain2),
                              json={"name": "t2", "scenarioId": "sc-rg1",
                                    "identityMode": "personal",
                                    "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text
        r = await client.post("/api/integration/tasks", headers=h,
                              json={"name": "t3", "scenarioId": "sc-rg1",
                                    "identityMode": "personal",
                                    "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text

    async def test_patch_scheme_out_of_scope_422(self, client):
        """令牌 PATCH 换超范围方案 → 422(按将生效配方核对,§5.4 保存面)。"""
        # S6:注入键 = 条目名 —— 方案选 rg-in-wide 即换成范围外条目
        # (ref=username 锁定 auth-out 账户,与 rg-in 的默认账户区分)
        from app.core.security import fernet_encrypt
        from app.models import AuthAccount, Service
        await seed_alias("rg-in", base_url="https://in.local")
        await seed_alias("rg-in-wide", base_url=None, base_service="rg-in",
                         ref_mode="username", ref_username="auth-out")
        h = await _register_role(client, "rg2", "admin")
        uid_rg2 = await _user_id("rg2")
        async with db_module.SessionLocal() as s:
            env = (await s.execute(sa.text(
                "SELECT id FROM environments WHERE is_default = TRUE"
            ))).scalar()
            # 主档行幂等(seed_alias 已补同款行)
            if (await s.execute(sa.select(Service.id).where(
                    Service.name == "rg-in"))).scalar_one_or_none() is None:
                s.add(Service(name="rg-in", system="rg-in", kind="plate"))
            s.add(AuthAccount(owner_id=uid_rg2, system="rg-in", env_id=env,
                              username="auth-in",
                              password_enc=fernet_encrypt("p"),
                              is_default=True))
            s.add(AuthAccount(owner_id=uid_rg2, system="rg-in", env_id=env,
                              username="auth-out",
                              password_enc=fernet_encrypt("p"),
                              is_default=False))
            await s.commit()
        draft = _draft("sc-rg2", steps=[dict(GET_STEP, call=dict(
            GET_STEP["call"], service="rg-in"))])
        await client.post("/api/scenarios", headers=h, json=draft)
        # 方案 A:注入 rg-in(默认账户);方案 B:绑定换用 rg-in-wide
        # (ref 锁定 auth-out 账户)(body 是 RunScheme 平铺形状,serviceBindings 在顶层)
        r = await client.post("/api/scenarios/sc-rg2/run-schemes", headers=h,
                              json={"name": "ok", "serviceBindings": {}})
        assert r.status_code == 201, r.text
        scheme_ok = r.json().get("schemeId") or r.json().get("id")
        r = await client.post("/api/scenarios/sc-rg2/run-schemes", headers=h,
                              json={"name": "wide", "serviceBindings": {
                                  "rg-in": {"alias": "rg-in-wide"}}})
        assert r.status_code == 201, r.text
        scheme_wide = r.json().get("schemeId") or r.json().get("id")
        # 令牌范围:条目 rg-in + 账户 auth-in(不含 auth-out 账户)
        uid = await _user_id("rg2")
        async with db_module.SessionLocal() as s:
            from app.models import AuthAccount
            auth_in = (await s.execute(sa.select(AuthAccount.id).where(
                AuthAccount.owner_id == uid,
                AuthAccount.username == "auth-in"))).scalar_one()
        _, plain = await mk_token(principal_id=uid, scope_aliases=["rg-in"],
                                  scope_auths=[auth_in])
        r = await client.post("/api/integration/tasks", headers=_gtk(plain),
                              json={"name": "t", "scenarioId": "sc-rg2",
                                    "identityMode": "personal",
                                    "schemeId": scheme_ok,
                                    "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text
        task_id = r.json()["id"]
        # 换到超范围方案 → 422(缺项 = 条目 rg-in-wide 未授权;
        # 其 ref 账户在池但不在范围 → deleted=False)
        r = await client.patch(f"/api/integration/tasks/{task_id}",
                               headers=_gtk(plain),
                               json={"schemeId": scheme_wide})
        assert r.status_code == 422, r.text
        detail = r.json()["detail"]
        assert detail["code"] == "resource_not_allowed"
        assert {"kind": "auth", "name": "rg-in-wide",
                "deleted": False} in detail["missing"]
        # 换回范围内方案 → 200
        r = await client.patch(f"/api/integration/tasks/{task_id}",
                               headers=_gtk(plain),
                               json={"schemeId": scheme_ok})
        assert r.status_code == 200, r.text


async def test_scope_row_exactly_one_enforced_in_model(client):
    """C8(2026-11-23):ck_scope_exactly_one 对齐进模型(fresh 库按模型
    建表,此前只在迁移 0033)—— 双空范围行 INSERT 即 IntegrityError。"""
    from sqlalchemy.exc import IntegrityError

    from app.models.access_token import AccessTokenScope
    await _register(client, "s50scope")
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(sa.text(
            "SELECT id FROM users WHERE username = 's50scope'"))).scalar()
    tok_id, _ = await mk_token(principal_id=uid, name="shape")
    async with db_module.SessionLocal() as s:
        s.add(AccessTokenScope(token_id=tok_id))
        with pytest.raises(IntegrityError):
            await s.flush()
        await s.rollback()
