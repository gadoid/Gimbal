"""Tests for the /api/auths router(registry rework §1.4 账户实体化)。

Covers(P1-7 续期,布景按 conftest.seed_identity_fixture 四件套):
- list/create/get/patch/delete lifecycle(账户四元组 (pool,system,env,
  username) 唯一;首账户自动 is_default)
- password is encrypted at rest(never plaintext in DB or response);
  username 明文实体键
- cross-owner isolation: alice can't see/edit bob's accounts
- /test endpoint: 实例 login_url + 账户凭据(实例缺席明确报)+ 4xx
- set-default 端点与 patch is_default 的同域互斥
"""
from __future__ import annotations

from sqlalchemy import select

from app.core import db as db_module
from app.models import AuthAccount, Environment
from app.models.service import Service
from app.models.service_identity import ServiceIdentity

from .conftest import seed_identity_fixture
from .helpers import register_and_login, role_headers


async def _seed_env(name: str = "测试") -> int:
    """API 测试的最低布景:一个环境行(账户 env 必填的外键落点)。"""
    factory = db_module.SessionLocal
    async with factory() as db:
        env = (await db.execute(
            select(Environment.id).where(Environment.name == name))
        ).scalar_one_or_none()
        if env is None:
            db.add(Environment(name=name, is_default=True))
            await db.commit()
            env = (await db.execute(
                select(Environment.id).where(Environment.name == name))
            ).scalar_one()
        return env


# ── lifecycle ────────────────────────────────────────────────────
async def test_list_initially_empty(client) -> None:
    auth = await register_and_login(client)
    r = await client.get("/api/auths", headers=auth)
    assert r.status_code == 200
    assert r.json()["items"] == []


async def test_list_q_matches_identity_alias(client) -> None:
    """q 第三命中面(2026-11-19):**身份条目名** —— 缺凭证角标
    (FunctionCard)与导入对话框的修复深链发的是条目名,账户化后
    条目名 ≠ username/system,此前恒 0 命中、落「暂无账户」空态。
    命中口径 = 条目名 → base 服务 → 该系统的本人账户。"""
    auth = await register_and_login(client)
    uid = (await client.get("/api/auth/me", headers=auth)).json()["user"]["id"]
    factory = db_module.SessionLocal
    async with factory() as db:
        await seed_identity_fixture(
            db, alias="fin-service.qa9", username="alice", password="pw123456",
            service="fin-service", owner_id=uid)
    # 条目名(全名/子串)经 条目→base→system 命中
    body = (await client.get("/api/auths", headers=auth,
                             params={"q": "fin-service.qa9"})).json()
    assert body["total"] == 1
    assert body["items"][0]["username"] == "alice"
    # 原 username / system 两路命中不受影响;无命中仍空
    assert (await client.get("/api/auths", headers=auth,
                             params={"q": "alice"})).json()["total"] == 1
    assert (await client.get("/api/auths", headers=auth,
                             params={"q": "fin-service"})).json()["total"] == 1
    assert (await client.get("/api/auths", headers=auth,
                             params={"q": "nope"})).json()["total"] == 0


async def test_create_requires_known_environment(client) -> None:
    """env 必填收紧(§1.4):环境不存在 → 404 code=environment_not_found。"""
    auth = await register_and_login(client)
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": 999,
              "username": "u", "password": "p12345"},
    )
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "environment_not_found"


async def test_create_then_list_returns_one(client) -> None:
    auth = await register_and_login(client)
    env = await _seed_env()

    r = await client.post(
        "/api/auths",
        headers=auth,
        json={
            "system": "fin-service",
            "envId": env,
            "username": "alice_user",
            "password": "s3cret",
            "token_type": "Bearer",
            "expires_in": 3600,
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["username"] == "alice_user"
    assert body["system"] == "fin-service"
    assert body["envId"] == env
    assert body["isDefault"] is True  # 该 (system,env) 首账户即默认
    assert body["password_masked"] == "<REDACTED>"
    assert "password" not in body  # plaintext never leaks

    r = await client.get("/api/auths", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1 and body["page"] == 1
    items = body["items"]
    assert len(items) == 1
    assert items[0]["username"] == "alice_user"


async def test_password_is_encrypted_at_rest(client) -> None:
    """Direct DB introspection — the password column must NOT contain the plaintext."""
    auth = await register_and_login(client)
    env = await _seed_env()

    await client.post(
        "/api/auths",
        headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "alice_user", "password": "plaintext-pw-12345"},
    )

    factory = db_module.SessionLocal
    async with factory() as s:
        rows = (await s.execute(select(AuthAccount))).scalars().all()
    assert len(rows) == 1
    row = rows[0]
    assert "plaintext-pw-12345" not in row.password_enc
    # username 是账户实体键(进唯一键)—— 明文列,不再是密文
    assert row.username == "alice_user"
    # Fernet ciphertext is a base64 token starting with 'gAAA' typically.
    assert len(row.password_enc) > 32


# ── account tuple uniqueness ─────────────────────────────────────
async def test_account_tuple_must_be_unique(client) -> None:
    """同 (owner, system, env, username) 二次登记 → 409。"""
    auth = await register_and_login(client)
    env = await _seed_env()

    payload = {"system": "fin-service", "envId": env,
               "username": "u", "password": "p12345"}
    r1 = await client.post("/api/auths", headers=auth, json=payload)
    assert r1.status_code == 201
    r2 = await client.post("/api/auths", headers=auth, json=payload)
    assert r2.status_code == 409
    assert "already exists" in r2.json()["detail"].lower()


async def test_same_account_different_owners_is_ok(client) -> None:
    """账户按池隔离:alice/bob 各自登记同 (system,env,username) 都行。"""
    a_auth = await register_and_login(client)
    b_auth = await register_and_login(client, "bob", "bobpass456")
    env = await _seed_env()

    for headers in (a_auth, b_auth):
        r = await client.post(
            "/api/auths",
            headers=headers,
            json={"system": "fin-service", "envId": env,
                  "username": "u", "password": "p12345"},
        )
        assert r.status_code == 201, r.text

    a_list = await client.get("/api/auths", headers=a_auth)
    b_list = await client.get("/api/auths", headers=b_auth)
    assert len(a_list.json()["items"]) == 1
    assert len(b_list.json()["items"]) == 1


# ── cross-owner isolation ─────────────────────────────────────────
async def test_cannot_get_other_owners_auth(client) -> None:
    a_auth = await register_and_login(client)
    env = await _seed_env()

    r = await client.post(
        "/api/auths", headers=a_auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "p12345"},
    )
    alice_id = r.json()["id"]

    b_auth = await register_and_login(client, "bob", "bobpass456")

    r = await client.get(f"/api/auths/{alice_id}", headers=b_auth)
    assert r.status_code == 404, r.text
    r = await client.patch(
        f"/api/auths/{alice_id}", headers=b_auth, json={"token_type": "Basic"}
    )
    assert r.status_code == 404
    r = await client.delete(f"/api/auths/{alice_id}", headers=b_auth)
    assert r.status_code == 404


# ── patch ────────────────────────────────────────────────────────
async def test_patch_updates_password_and_token_type(client) -> None:
    auth = await register_and_login(client)
    env = await _seed_env()

    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "p12345"},
    )
    aid = r.json()["id"]

    # 一处改密处处生效(决策 5):只重加密 password
    r = await client.patch(
        f"/api/auths/{aid}", headers=auth, json={"password": "new-pw-999"})
    assert r.status_code == 200
    r = await client.patch(
        f"/api/auths/{aid}", headers=auth, json={"token_type": "Basic"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "Basic"
    assert r.json()["username"] == "u"  # 实体键不可改


async def test_default_is_exclusive_per_system_env(client) -> None:
    """同 (system,env) 至多一个默认:patch isDefault 挤掉旧默认;
    set-default 端点同语义。"""
    auth = await register_and_login(client)
    env = await _seed_env()

    r1 = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u1", "password": "p12345"})
    r2 = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u2", "password": "p12345"})
    assert r1.json()["isDefault"] is True  # 首账户即默认
    assert r2.json()["isDefault"] is False

    r = await client.patch(f"/api/auths/{r2.json()['id']}", headers=auth,
                           json={"isDefault": True})
    assert r.status_code == 200
    items = (await client.get("/api/auths", headers=auth)).json()["items"]
    by_user = {i["username"]: i["isDefault"] for i in items}
    assert by_user == {"u1": False, "u2": True}

    # set-default 端点把默认换回 u1
    r = await client.post(
        f"/api/auths/{r1.json()['id']}/default", headers=auth)
    assert r.status_code == 200
    assert r.json()["isDefault"] is True
    items = (await client.get("/api/auths", headers=auth)).json()["items"]
    by_user = {i["username"]: i["isDefault"] for i in items}
    assert by_user == {"u1": True, "u2": False}


# ── delete ──────────────────────────────────────────────────────
async def test_delete_returns_204(client) -> None:
    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "p12345"},
    )
    aid = r.json()["id"]
    r = await client.delete(f"/api/auths/{aid}", headers=auth)
    assert r.status_code == 204
    r = await client.get(f"/api/auths/{aid}", headers=auth)
    assert r.status_code == 404


# ── 重存/删除 = runner 凭证缓存复活钩子(§7.5 口径延续)─────────
async def test_patch_and_delete_drop_runner_credential(
    client, monkeypatch
) -> None:
    """重存/删除账户 → 按「引用该账户的身份条目名」drop_credential
    (查询视图的凭证解析按条目;条目 = seed 四件套的 alias)。"""
    from app.services import query_view_runner as run

    auth = await register_and_login(client)
    uid = (await client.get("/api/auth/me", headers=auth)).json()["user"]["id"]
    factory = db_module.SessionLocal
    async with factory() as db:
        await seed_identity_fixture(
            db, alias="qa1", username="alice", password="p",
            service="fin-service", owner_id=uid)

    items = (await client.get("/api/auths", headers=auth)).json()["items"]
    assert len(items) == 1
    aid = items[0]["id"]
    assert items[0]["identityRefCount"] == 1  # 条目 qa1 ref 该账户

    calls: list[tuple[int, str]] = []
    monkeypatch.setattr(run, "drop_credential",
                        lambda o, a: calls.append((o, a)))

    r = await client.patch(f"/api/auths/{aid}", headers=auth,
                           json={"password": "new-pw-9"})
    assert r.status_code == 200
    # 提交前后各同步清一次(此前是提交 → refresh → 查条目 → 才清,中间隔着
    # 两个 await:库里已是新口令、缓存里还是旧登录态)
    assert calls == [(uid, "qa1"), (uid, "qa1")]

    r = await client.delete(f"/api/auths/{aid}", headers=auth)
    assert r.status_code == 204
    assert calls == [(uid, "qa1")] * 3


# ── /test endpoint(拨测 = 实例 login_url + 账户凭据)────────────
async def test_test_endpoint_returns_token_preview(
    client, monkeypatch
) -> None:
    """Mock 同步 httpx.post(probe 经 to_thread 调认证器)验证 token 提取;
    登录口来自实例行(四件套 seed 的 login_url)。"""
    import httpx

    req = httpx.Request("POST", "https://x")

    def fake_post(*a: object, **kw: object) -> httpx.Response:
        return httpx.Response(
            200, json={"access_token": "fake-token-abcdef123456"}, request=req
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    auth = await register_and_login(client)
    uid = (await client.get("/api/auth/me", headers=auth)).json()["user"]["id"]
    factory = db_module.SessionLocal
    async with factory() as db:
        await seed_identity_fixture(
            db, alias="qa1", username="u", password="p",
            service="fin-service", owner_id=uid, login_url="https://x")
    aid = (await client.get("/api/auths", headers=auth)).json()["items"][0]["id"]

    r = await client.post(f"/api/auths/{aid}/test", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["status_code"] == 200
    assert "fake-token" in body["message"]


async def test_test_endpoint_instance_missing_reports_clearly(client) -> None:
    """实例缺席 = 配置缺失(§4.3):明确报,不回退业务地址。"""
    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "no-instance-svc", "envId": env,
              "username": "u", "password": "p12345"},
    )
    aid = r.json()["id"]

    r = await client.post(f"/api/auths/{aid}/test", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert "实例未配置登录口" in body["message"]


async def test_test_endpoint_4xx_returns_failure(
    client, monkeypatch
) -> None:
    """401 → raise_for_status 抛 HTTPStatusError → ok=False、status_code=None。

    迁移后 probe 失败路径不再透传 4xx 码(auth_probe.py 失败分支恒 None),
    前端弹框仅在 status_code 非空时显示 HTTP badge。
    """
    import httpx

    req = httpx.Request("POST", "https://x")

    def fake_post(*a: object, **kw: object) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad creds"}, request=req)

    monkeypatch.setattr(httpx, "post", fake_post)

    auth = await register_and_login(client)
    uid = (await client.get("/api/auth/me", headers=auth)).json()["user"]["id"]
    factory = db_module.SessionLocal
    async with factory() as db:
        await seed_identity_fixture(
            db, alias="qa1", username="u", password="p",
            service="fin-service", owner_id=uid, login_url="https://x")
    aid = (await client.get("/api/auths", headers=auth)).json()["items"][0]["id"]

    r = await client.post(f"/api/auths/{aid}/test", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert body["status_code"] is None
    assert "网络/认证错误" in body["message"]


# ── unauthenticated ─────────────────────────────────────────────
async def test_endpoints_require_auth(client) -> None:
    """All endpoints (except via register) need a valid token."""
    r = await client.get("/api/auths")
    assert r.status_code == 401
    r = await client.post(
        "/api/auths",
        json={"system": "x", "envId": 1, "username": "x", "password": "x"},
    )
    assert r.status_code == 401


# ── GET detail + include_secrets ─────────────────────────────────
async def test_detail_without_secrets_keeps_password_masked(client) -> None:
    """不带 include_secrets 的详情:行为与改造前一致,不泄露明文。"""
    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "s3cret"},
    )
    aid = r.json()["id"]

    r = await client.get(f"/api/auths/{aid}", headers=auth)
    assert r.status_code == 200
    assert "password" not in r.json()
    assert r.json()["password_masked"] == "<REDACTED>"


async def test_detail_with_secrets_returns_plaintext(client) -> None:
    """include_secrets=true:附解密后的明文 password(内网测试环境策略)。"""
    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "alice_user", "password": "s3cret"},
    )
    aid = r.json()["id"]

    r = await client.get(f"/api/auths/{aid}?include_secrets=true", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["username"] == "alice_user"
    assert body["password"] == "s3cret"


async def test_detail_with_secrets_writes_audit_row(client) -> None:
    """TOK-05 护栏(2026-11-20 审计):明文读取落审计行;掩码详情不记。"""
    from app.models.permission import AuditLog

    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "audit_user", "password": "s3cret"},
    )
    aid = r.json()["id"]

    async def _actions() -> list[str]:
        async with db_module.SessionLocal() as db:
            return list((await db.execute(select(AuditLog.action).where(
                AuditLog.resource_type == "auth_account",
                AuditLog.resource_id == str(aid)))).scalars().all())

    r = await client.get(f"/api/auths/{aid}", headers=auth)
    assert r.status_code == 200
    assert await _actions() == []  # 普通详情(掩码)不落审计

    r = await client.get(f"/api/auths/{aid}?include_secrets=true", headers=auth)
    assert r.status_code == 200
    assert await _actions() == ["auth.secret.read"]


async def test_detail_with_secrets_cross_owner_404(client) -> None:
    a_auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=a_auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "p12345"},
    )
    aid = r.json()["id"]

    b_auth = await register_and_login(client, "bob", "bobpass456")
    r = await client.get(f"/api/auths/{aid}?include_secrets=true", headers=b_auth)
    assert r.status_code == 404


async def test_detail_with_secrets_rotation_422(
    client, monkeypatch
) -> None:
    """FERNET_KEY 轮换后的旧密文:严解密失败 → 422(带人话指引)。

    快照拷贝会把返回值当真值写进场景导出产物,所以这里不能像列表
    _safe_decrypt 那样降级为占位符 — 必须显式失败。
    """
    from app.routers import auth_sessions as router_mod

    def boom(_s: str) -> str:
        raise ValueError("key rotated")

    monkeypatch.setattr(router_mod, "fernet_decrypt", boom)

    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "u", "password": "p12345"},
    )
    aid = r.json()["id"]

    r = await client.get(f"/api/auths/{aid}?include_secrets=true", headers=auth)
    assert r.status_code == 422
    assert "重新编辑保存" in r.json()["detail"]


async def test_create_and_patch_short_password_422(client) -> None:
    """TOK-08a(2026-11-20 审计):个人池对齐项目池 —— <6 位密码 422
    (password_too_short_for_masking;引擎按值掩码登记阈值即 6,短密码
    在证据面不受掩码保护)。"""
    auth = await register_and_login(client)
    env = await _seed_env()
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "shortpw", "password": "p1234"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "password_too_short_for_masking"

    # 合法建户后:patch 改短密同款 422;不带 password(不改密)放行
    r = await client.post(
        "/api/auths", headers=auth,
        json={"system": "fin-service", "envId": env,
              "username": "okpw", "password": "p123456"})
    aid = r.json()["id"]
    r = await client.patch(f"/api/auths/{aid}", headers=auth,
                           json={"password": "p1234"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "password_too_short_for_masking"
    r = await client.patch(f"/api/auths/{aid}", headers=auth,
                           json={"token_type": "Basic"})
    assert r.status_code == 200


# ── 双源检索(凭证治理 2c,拍板 #10)──────────────────────────────
async def _seed_project_account(project_id: int, env_id: int,
                                username: str = "svc1",
                                system: str = "fin") -> None:
    """项目池行直插(检索面只读;写面属项目管理员,API 链在 s8 已覆盖)。"""
    async with db_module.SessionLocal() as db:
        db.add(AuthAccount(project_id=project_id, system=system,
                           env_id=env_id, username=username,
                           password_enc="enc", token_type="Bearer"))
        await db.commit()


async def test_list_dual_source_merges_pools_with_badges(client) -> None:
    """source=all:本人池 ∪ 项目池,行带 source 徽标、个人池行在前;
    默认(无参)行为不变 = 纯个人池。"""
    from .test_authz_s8_project_credentials import _mk_project

    h = await role_headers(client, "ds_m", role="user")
    pid = await _mk_project("ds-proj", members={"ds_m": "user"})
    env = await _seed_env()
    await client.post(
        "/api/auths", headers=h,
        json={"system": "fin", "envId": env,
              "username": "me1", "password": "pw12345"})
    await _seed_project_account(pid, env, username="svc1")

    r = await client.get("/api/auths", headers=h,
                         params={"source": "all", "project_id": pid})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert [i["source"] for i in body["items"]] == ["personal", "project"]
    assert [i["username"] for i in body["items"]] == ["me1", "svc1"]
    # q 跨池命中:项目池行也可检索
    body = (await client.get("/api/auths", headers=h,
                             params={"source": "all", "project_id": pid,
                                     "q": "svc"})).json()
    assert body["total"] == 1 and body["items"][0]["source"] == "project"
    # 默认(无参)= 纯个人池(source 徽标恒在,存量消费者零感知)
    body = (await client.get("/api/auths", headers=h)).json()
    assert body["total"] == 1
    assert body["items"][0]["source"] == "personal"


async def test_list_project_source_member_sees_username(client) -> None:
    """拍板 #10(2026-11-20 深夜):检索端点项目池 username 对成员可见
    —— 按名引用必需(运行时本就允许成员用项目凭证执行);
    ``_member_view`` 掩码只在 /projects/{id}/credentials 管理面保留。"""
    from .test_authz_s8_project_credentials import _mk_project

    h = await role_headers(client, "ds_mv", role="user")
    pid = await _mk_project("ds-mv", members={"ds_mv": "user"})
    env = await _seed_env()
    await _seed_project_account(pid, env, username="svc1")

    r = await client.get("/api/auths", headers=h,
                         params={"source": "project", "project_id": pid})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["username"] == "svc1"
    assert items[0]["source"] == "project"
    # 对照:项目管理面板成员视图仍掩码(掩码口径不随检索面放宽)
    r2 = await client.get(f"/api/projects/{pid}/credentials", headers=h)
    assert r2.status_code == 200
    assert r2.json()["items"][0]["username"] == ""


async def test_list_project_source_gates(client) -> None:
    """门:非成员 404;Admin+ 非成员同 404(凭证是项目的,读面不因
    平台角色放宽);source=project 缺 project_id → 422。"""
    from .test_authz_s8_project_credentials import _mk_project

    h_in = await role_headers(client, "ds_in", role="user")
    h_out = await role_headers(client, "ds_out", role="user")
    h_admin = await role_headers(client, "ds_ad", role="admin")
    pid = await _mk_project("ds-gate", members={"ds_in": "user"})
    env = await _seed_env()
    await _seed_project_account(pid, env)

    params = {"source": "project", "project_id": pid}
    assert (await client.get("/api/auths", headers=h_in,
                             params=params)).status_code == 200
    r = await client.get("/api/auths", headers=h_out, params=params)
    assert r.status_code == 404
    r = await client.get("/api/auths", headers=h_admin, params=params)
    assert r.status_code == 404  # Admin+ 不旁路
    r = await client.get("/api/auths", headers=h_in,
                         params={"source": "project"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "project_id_required"


async def test_list_project_source_public_project_409(client) -> None:
    """公共项目无凭证面:_load_normal_project 同源 409(先于成员门;
    public kind 全库唯一 —— 直接用 fresh_db 预种的公共项目)。"""
    from app.models.project import Project

    h = await role_headers(client, "ds_pub", role="user")
    async with db_module.SessionLocal() as db:
        pid = (await db.execute(
            select(Project.id).where(Project.kind == "public"))).scalar_one()
    r = await client.get("/api/auths", headers=h,
                         params={"source": "project", "project_id": pid})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_project_no_credentials"


async def test_list_env_id_filter(client) -> None:
    """env_id 精确过滤(执行标签同键域)。"""
    auth = await register_and_login(client)
    env1 = await _seed_env()
    async with db_module.SessionLocal() as db:
        db.add(Environment(name="ds-env2"))
        await db.commit()
        env2 = (await db.execute(
            select(Environment.id).where(Environment.name == "ds-env2"))
        ).scalar_one()
    await client.post("/api/auths", headers=auth,
                      json={"system": "fin", "envId": env1,
                            "username": "u1", "password": "pw12345"})
    await client.post("/api/auths", headers=auth,
                      json={"system": "fin", "envId": env2,
                            "username": "u2", "password": "pw12345"})
    body = (await client.get("/api/auths", headers=auth,
                             params={"env_id": env2})).json()
    assert body["total"] == 1
    assert body["items"][0]["username"] == "u2"


async def test_set_default_drops_default_followers_cache(client) -> None:
    """设默认账户(2026-12-26 第三轮评审 P1-03):跟随默认(ref_mode=default)
    的条目取用行换了 —— 该用户名下、该系统里跟随默认的条目,查询视图缓存的
    登录态 / 401 名单 / 行集要清,凭证版本要推进(此前设默认什么都不清:
    强制刷新查询照旧用旧默认账户)。指定用户名的条目不动。"""
    from app.services import query_view_runner as run

    run.reset_state_for_tests()
    try:
        auth = await register_and_login(client)
        uid = (await client.get(
            "/api/auth/me", headers=auth)).json()["user"]["id"]
        async with db_module.SessionLocal() as db:
            await seed_identity_fixture(
                db, alias="u-fixed", username="alice", password="p",
                service="fin-service", owner_id=uid)
            new_default = await seed_identity_fixture(
                db, alias="d-follow", username="bob", password="p",
                service="fin-service", owner_id=uid, ref_mode="default",
                is_default=False)
        follow, fixed = (uid, "d-follow", None), (uid, "u-fixed", None)

        class _S:
            token = "tok"

        run._cred_sessions[follow] = _S()
        run._cred_sessions[fixed] = _S()
        run._cred_dead.add(follow)
        rows_key = ("v", None, follow)
        run._cache.put(rows_key, ([{"a": 1}], False), run._now_iso())
        stale = run._cred_version(follow)

        r = await client.post(f"/api/auths/{new_default}/default", headers=auth)
        assert r.status_code == 200, r.text
        assert follow not in run._cred_sessions, "跟随默认的条目:登录态作废"
        assert follow not in run._cred_dead
        assert run._cred_version(follow) != stale, "凭证版本推进:在途的也作废"
        assert run._cache.lookup(rows_key)[1] is False, "行集作废"
        assert fixed in run._cred_sessions, "指定用户名的条目不受影响"
    finally:
        run.reset_state_for_tests()


async def test_patch_system_change_drops_old_coordinates_cache(client) -> None:
    """PATCH 改账户所属系统(与设默认同类,顺带):旧系统里引用它的条目
    —— 指定用户名的、它当默认时跟随默认的 —— 取用行换了人,旧坐标名下的
    缓存也要清(此前只按改后的坐标算条目,旧坐标的一个都没清)。"""
    from app.services import query_view_runner as run

    run.reset_state_for_tests()
    try:
        auth = await register_and_login(client)
        uid = (await client.get(
            "/api/auth/me", headers=auth)).json()["user"]["id"]
        async with db_module.SessionLocal() as db:
            aid = await seed_identity_fixture(
                db, alias="u-fixed", username="alice", password="p",
                service="fin-service", owner_id=uid)
            await seed_identity_fixture(
                db, alias="d-follow", username="bob", password="p",
                service="fin-service", owner_id=uid, ref_mode="default",
                is_default=False)
        follow, fixed = (uid, "d-follow", None), (uid, "u-fixed", None)

        class _S:
            token = "tok"

        run._cred_sessions[follow] = _S()
        run._cred_sessions[fixed] = _S()

        r = await client.patch(f"/api/auths/{aid}", headers=auth,
                               json={"system": "svc-moved"})
        assert r.status_code == 200, r.text
        assert follow not in run._cred_sessions, "旧坐标:跟随默认的条目作废"
        assert fixed not in run._cred_sessions, "旧坐标:指定用户名的条目作废"
    finally:
        run.reset_state_for_tests()


async def test_list_paging_is_stable_across_ties(client) -> None:
    """列表排序带唯一兜底列(2026-12-26 第三轮评审 P2-03):同系统同用户名、
    只差环境标签的账户,前几个排序键全相等 —— 分页边界上同一行可能出现在
    两页、另一行两页都没有。按几种页长逐页取,不重不漏。"""
    auth = await register_and_login(client)
    ids: set[int] = set()
    async with db_module.SessionLocal() as db:      # 标签环境:非默认(默认唯一)
        for i in range(6):
            db.add(Environment(name=f"tie-{i}", is_default=False))
        await db.commit()
    async with db_module.SessionLocal() as db:
        envs = dict((await db.execute(
            select(Environment.name, Environment.id).where(
                Environment.name.like("tie-%")))).all())
    for i in range(6):
        env = envs[f"tie-{i}"]
        r = await client.post(
            "/api/auths", headers=auth,
            json={"system": "tie-svc", "envId": env, "username": "same",
                  "password": "s3cret", "token_type": "Bearer",
                  "expires_in": 3600})
        assert r.status_code == 201, r.text
        ids.add(r.json()["id"])
    for size in (1, 2, 3, 4, 5):
        seen: list[int] = []
        page = 1
        while True:
            body = (await client.get(
                "/api/auths", headers=auth,
                params={"page": page, "page_size": size})).json()
            seen += [a["id"] for a in body["items"]]
            if page * size >= body["total"]:
                break
            page += 1
        assert len(seen) == len(set(seen)) == len(ids), (size, seen)
        assert set(seen) == ids, (size, seen)


async def _seed_tag_env(name: str) -> int:
    """非默认环境(默认环境唯一;当账户 / 条目的标签用)。"""
    async with db_module.SessionLocal() as db:
        env = (await db.execute(
            select(Environment.id).where(Environment.name == name))
        ).scalar_one_or_none()
        if env is None:
            db.add(Environment(name=name, is_default=False))
            await db.commit()
            env = (await db.execute(
                select(Environment.id).where(Environment.name == name))
            ).scalar_one()
        return env


async def test_create_account_drops_affected_identity_cache(client) -> None:
    """新建账户也是取用面的变化(2026-12-26 第四轮评审 P1-02):设默认 / 修改 /
    删除都失效缓存,创建此前漏了 —— 条目标签下原本没有同名账户(跨标签取到旧
    账户),新增同标签的同名账户后取用换人;强制刷新的查询却照旧用旧登录态。
    新建后:指定用户名引用它的条目、(新账户成为默认时)跟随默认的条目,缓存
    作废、凭证版本推进;不相干的条目不动。"""
    from app.services import query_view_runner as run

    run.reset_state_for_tests()
    try:
        auth = await register_and_login(client)
        uid = (await client.get(
            "/api/auth/me", headers=auth)).json()["user"]["id"]
        env = await _seed_env("测试")
        tag = await _seed_tag_env("create-tag")
        async with db_module.SessionLocal() as db:
            # 旧账户 alice 在「测试」;条目 u-fixed 挂在另一个标签上(跨标签唯一)
            await seed_identity_fixture(
                db, alias="u-src", username="alice", password="p",
                service="fin-service", owner_id=uid)
            # 跟随默认的条目所在系统还没有账户(取不到)
            db.add(Service(name="fin-nodefault", system="fin-nodefault"))
            db.add(ServiceIdentity(
                alias_name="d-follow", base_service="fin-nodefault", env_id=env,
                ref_mode="default", ref_username=""))
            db.add(ServiceIdentity(
                alias_name="u-fixed", base_service="fin-service", env_id=tag,
                ref_mode="username", ref_username="alice"))
            await db.commit()
        async with db_module.SessionLocal() as db:
            await seed_identity_fixture(
                db, alias="u-other", username="carol", password="p",
                service="fin-other", owner_id=uid)
        fixed = (uid, "u-fixed", None)
        follow = (uid, "d-follow", None)
        other = (uid, "u-other", None)

        class _S:
            token = "tok"

        for key in (fixed, follow, other):
            run._cred_sessions[key] = _S()
            run._cred_dead.add(key)
        run._cache.put(("v", None, fixed), ([{"a": 1}], False), run._now_iso())
        before = {key: run._cred_version(key) for key in (fixed, follow, other)}

        # ① 条目标签下新增同名账户:u-fixed 从「跨标签取到 alice@测试」变成取到它
        r = await client.post("/api/auths", headers=auth, json={
            "system": "fin-service", "envId": tag, "username": "alice",
            "password": "pw123456"})
        assert r.status_code == 201, r.text
        assert fixed not in run._cred_sessions and fixed not in run._cred_dead, \
            "指定用户名引用它的条目:登录态作废"
        assert run._cred_version(fixed) != before[fixed], "凭证版本推进:在途的也作废"
        assert run._cache.lookup(("v", None, fixed))[1] is False, "行集作废"
        assert other in run._cred_sessions and run._cred_version(other) == before[other], \
            "不相干的条目不动"

        # ② 系统里的第一个账户即默认:跟随默认的条目从「取不到」变成取到它
        r = await client.post("/api/auths", headers=auth, json={
            "system": "fin-nodefault", "envId": tag, "username": "newbie",
            "password": "pw123456"})
        assert r.status_code == 201, r.text
        assert follow not in run._cred_sessions and follow not in run._cred_dead, \
            "跟随默认的条目:登录态作废"
        assert run._cred_version(follow) != before[follow]
    finally:
        run.reset_state_for_tests()


async def test_patch_system_and_env_together_keeps_write_inside_try(client) -> None:
    """同时提交 system 与 envId(2026-12-26 第四轮评审 P2-06):环境存在性查询不得
    让待提交的 UPDATE 提前落地 —— autoflush 在 try 之外撞默认位唯一约束就成了
    500。校验放在一切改动之前;这笔迁到已有默认的系统,该是 409。"""
    auth = await register_and_login(client)
    env = await _seed_env("测试")
    tag = await _seed_tag_env("patch-tag")
    r = await client.post("/api/auths", headers=auth, json={
        "system": "svc-a", "envId": env, "username": "u1", "password": "pw123456"})
    assert r.status_code == 201, r.text               # svc-a 的默认
    r = await client.post("/api/auths", headers=auth, json={
        "system": "svc-b", "envId": env, "username": "u2", "password": "pw123456"})
    assert r.status_code == 201, r.text               # svc-b 的默认
    r = await client.patch(f"/api/auths/{r.json()['id']}", headers=auth,
                           json={"system": "svc-a", "envId": tag})
    assert r.status_code == 409, r.text


async def _cred_version_of(account_id: int) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(AuthAccount.credential_version).where(
                AuthAccount.id == account_id))).scalar_one()


async def test_patch_system_env_and_default_displaces_old_default(client) -> None:
    """改所属系统的同时设默认(2026-12-26 第五轮评审 P2-02):清位
    (credential_store.set_default 里的一条 UPDATE)此前排在改动之后 —— 它触发
    autoflush,把「换了系统、还带着默认位」的账户提前写成一行,撞上目标系统现任
    默认的唯一约束成了 500。现在清位按**目标系统**在改动之前做,整笔改动在提交
    时一次写成:迁过去并接任默认,原默认让位。"""
    auth = await register_and_login(client)
    env = await _seed_env("测试")
    tag = await _seed_tag_env("patch-tag")
    a = (await client.post("/api/auths", headers=auth, json={
        "system": "svc-a", "envId": env, "username": "u1",
        "password": "pw123456"})).json()
    b = (await client.post("/api/auths", headers=auth, json={
        "system": "svc-b", "envId": env, "username": "u2",
        "password": "pw123456"})).json()
    assert a["isDefault"] and b["isDefault"]
    r = await client.patch(f"/api/auths/{b['id']}", headers=auth,
                           json={"system": "svc-a", "envId": tag,
                                 "isDefault": True})
    assert r.status_code == 200, r.text
    assert r.json()["system"] == "svc-a" and r.json()["isDefault"] is True
    items = {i["id"]: i for i in (
        await client.get("/api/auths", headers=auth)).json()["items"]}
    assert items[a["id"]]["isDefault"] is False, "目标系统的原默认让位"
    assert items[b["id"]]["isDefault"] is True


async def test_patch_system_env_and_default_advances_version(client) -> None:
    """同一组合的另一半:清位那条 UPDATE 触发的提前写库发生在版本递增之前 ——
    实体坐标改了,凭证版本却不动。现在改动与版本递增是同一次写。"""
    auth = await register_and_login(client)
    env = await _seed_env("测试")
    await client.post("/api/auths", headers=auth, json={
        "system": "svc-a", "envId": env, "username": "u1", "password": "pw123456"})
    await client.post("/api/auths", headers=auth, json={
        "system": "svc-b", "envId": env, "username": "u2", "password": "pw123456"})
    u3 = (await client.post("/api/auths", headers=auth, json={
        "system": "svc-b", "envId": env, "username": "u3",
        "password": "pw123456"})).json()
    assert u3["isDefault"] is False
    r = await client.patch(f"/api/auths/{u3['id']}", headers=auth,
                           json={"system": "svc-a", "isDefault": True})
    assert r.status_code == 200, r.text
    assert await _cred_version_of(u3["id"]) == 1, "系统变了:版本递增"
