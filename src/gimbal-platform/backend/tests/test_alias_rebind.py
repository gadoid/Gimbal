"""P02 批量换绑(v0.43 定稿,2026-12-26):事务整批、行锁、口径校验、权限、
回包与缓存失效。

决策要点(页面稿 v0.43 ①):逐条 PATCH 有「前几条成功后几条失败」的部分
成功风险 —— 批量端点事务保证整批成功或失败;「原绑定未变」的校验 = 每条
当前仍引用发起账户(fromUsername),漂移即 409 带当前值(前端刷新重取);
校验期间持有行锁,并发的写入方拿到锁后看到的是新值,不会覆盖别人的改动;
跟随默认(ref_mode=default)的条目不参与,不因换账户被改成指定用户名;写
权限与单条 PATCH 同门(ops.write)。

自评审整改(台账 §3.169):请求体去掉逐条 expectedRefUsername(与
fromUsername 语义重复,且服务端此前不校验 from)—— 原值只有一个,就是
fromUsername;查询加 FOR UPDATE;回包带条目所属主档的 kind;条目改引用
后清查询视图按条目名缓存的登录态(单条 PATCH 同步补)。
"""
from __future__ import annotations

import asyncio

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models.auth_account import AuthAccount
from app.models.environment import Environment
from app.models.service import Service
from app.models.service_identity import ServiceIdentity

from .conftest import seed_identity_fixture
from .helpers import register_and_login

ALIASES = ("rb-a", "rb-b", "rb-d", "rb-e", "rb-x")
#: rb-u2 的账户 id(换绑请求声明的目标账户;_setup 每次重填)
_TARGET_ID: int | None = None


async def _uid(username: str) -> int:
    from app.models.user import User

    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(User.id).where(User.username == username))).scalar_one()


async def _ref_usernames() -> dict[str, str]:
    """rb 布景各条目的当前 ref(username 模式;default 模式恒空串)。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(sa.select(
            ServiceIdentity.alias_name, ServiceIdentity.ref_username).where(
            ServiceIdentity.alias_name.in_(ALIASES)))).all()
    return dict(rows)


async def _setup(client):
    """首个注册用户 = admin(ops.write);member 无写权。

    rb-svc 系:rb-a / rb-b 两条 username 引用都指 rb-u1(同一账户);
    rb-d 跟随默认(不参与);rb-e挂在 external 主档 rb-ext(系统同属
    rb-svc,回包 kind 应为 external);other-svc 系的 rb-x 也指 rb-u1 但
    不归本系统管 —— 整批改绑不该碰到它。
    """
    admin = await register_and_login(client, "rb_admin", "pw123456")
    member = await register_and_login(client, "rb_member", "pw123456")
    admin_id = await _uid("rb_admin")
    async with db_module.SessionLocal() as db:
        from app.models.environment import Environment

        await seed_identity_fixture(
            db, alias="rb-a", username="rb-u1", password="p",
            service="rb-svc", owner_id=admin_id)
        env = (await db.execute(sa.select(Environment.id).where(
            Environment.name == "测试"))).scalar_one()
        # rb-b 与 rb-a 同一账户:只补条目行(账户唯一约束,别再建)
        db.add(ServiceIdentity(alias_name="rb-b", base_service="rb-svc",
                               env_id=env, ref_mode="username",
                               ref_username="rb-u1"))
        # rb-e:external 主档、系统仍是 rb-svc —— 回包 kind 的对照
        db.add(Service(name="rb-ext", system="rb-svc", kind="external"))
        db.add(ServiceIdentity(alias_name="rb-e", base_service="rb-ext",
                               env_id=env, ref_mode="username",
                               ref_username="rb-u1"))
        await db.commit()
        await seed_identity_fixture(
            db, alias="rb-d", username="rb-u2", password="p",
            service="rb-svc", ref_mode="default", owner_id=admin_id,
            is_default=False)
        await seed_identity_fixture(
            db, alias="rb-x", username="rb-u1", password="p",
            service="other-svc", owner_id=admin_id)
    global _TARGET_ID
    async with db_module.SessionLocal() as db:
        _TARGET_ID = (await db.execute(sa.select(AuthAccount.id).where(
            AuthAccount.owner_id == admin_id,
            AuthAccount.username == "rb-u2"))).scalar_one()
    return admin, member


async def _seed_non_default_env(db, name: str) -> None:
    """seed_identity_fixture 新建的环境固定 is_default=True(默认环境唯一),
    第二个环境得先手工建好再用它布景。"""
    if (await db.execute(sa.select(Environment.id).where(
            Environment.name == name))).scalar_one_or_none() is None:
        db.add(Environment(name=name, is_default=False))
        await db.commit()


def _payload(**over) -> dict:
    """缺省:把 rb-a / rb-b 两条从 rb-u1 整批换到 rb-u2。"""
    base = {"system": "rb-svc", "fromUsername": "rb-u1",
            "toUsername": "rb-u2", "aliases": ["rb-a", "rb-b"],
            "toAccountId": _TARGET_ID, "toSource": "personal",
            "toProjectId": None}
    base.update(over)
    return base


def _seed_cached_sessions(alias: str, owners: tuple[int, ...] = (1, 2)):
    """往查询视图的凭证缓存里预埋「若干请求人名下按该条目名缓存的登录态」
    (个人池 None / 项目池 5 两种池变体)—— 键形 (请求人, 条目名, 池)。"""
    from app.services import query_view_runner as qvr

    for owner in owners:
        for pool in (None, 5):
            qvr._cred_sessions[(owner, alias, pool)] = object()
            qvr._cred_dead.add((owner, alias, pool))


def _cached_keys(alias: str) -> set[tuple]:
    from app.services import query_view_runner as qvr

    live = {k for k in qvr._cred_sessions
            if isinstance(k, tuple) and len(k) == 3 and k[1] == alias}
    dead = {k for k in qvr._cred_dead
            if isinstance(k, tuple) and len(k) == 3 and k[1] == alias}
    return live | dead


def _clear_seeded_cache() -> None:
    from app.services import query_view_runner as qvr

    for alias in ALIASES + ("rb-other",):
        for k in _cached_keys(alias):
            qvr._cred_sessions.pop(k, None)
            qvr._cred_dead.discard(k)


async def test_rebind_batch_success(client):
    """两条都换到 u2;跟随默认与他系统条目不动;逐条留审计;回包 kind 照主档。"""
    admin, _member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload())
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [i["aliasName"] for i in rows] == ["rb-a", "rb-b"]
    assert all(i["refMode"] == "username" and i["refUsername"] == "rb-u2"
               for i in rows)
    assert all(i["kind"] == "plate" for i in rows)
    assert await _ref_usernames() == {
        "rb-a": "rb-u2", "rb-b": "rb-u2", "rb-d": "",
        "rb-e": "rb-u1", "rb-x": "rb-u1"}, "default 与他系统条目不受批量改绑影响"
    from app.models.permission import AuditLog

    async with db_module.SessionLocal() as s:
        details = (await s.execute(sa.select(AuditLog.detail).where(
            AuditLog.resource_type == "alias"))).scalars().all()
    rebinds = [d for d in details
               if (d or {}).get("fn") == "rebind"
               and d.get("from") == "rb-u1" and d.get("to") == "rb-u2"]
    assert len(rebinds) == 2, "逐条各留一条 alias.write(fn=rebind) 审计"


async def test_rebind_response_carries_kind(client):
    """回包的 kind 取条目所属主档(与单条 PATCH 同口径):external 不报成 plate。"""
    admin, _member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(aliases=["rb-e"]))
    assert r.status_code == 200, r.text
    assert r.json()[0]["kind"] == "external", r.text


async def test_rebind_ref_drift_409_and_no_partial_writes(client):
    """其中一条已被别处改走(不再引用发起账户)→ 整批 409,带当前值;
    其余条目一条都没改。"""
    admin, _member = await _setup(client)
    # 弹窗打开之后,有人把 rb-b 单条改指了 rb-u9
    r = await client.patch("/api/service-aliases/rb-b", headers=admin,
                           json={"refUsername": "rb-u9"})
    assert r.status_code == 200, r.text

    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload())
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "rebind_ref_changed", detail
    assert detail["aliasName"] == "rb-b"
    assert detail["refUsername"] == "rb-u9", "当前值透出,前端点名并引导刷新"
    assert await _ref_usernames() == {
        "rb-a": "rb-u1", "rb-b": "rb-u9", "rb-d": "",
        "rb-e": "rb-u1", "rb-x": "rb-u1"}, "整批原子:rb-a 没被改"


async def test_rebind_default_mode_not_supported(client):
    """跟随默认的条目不在换绑面(保持跟随语义),提交了即整批拒绝。"""
    admin, _member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(aliases=["rb-d"]))
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "rebind_default_not_supported", detail


async def test_rebind_system_mismatch_and_unknown_alias(client):
    """弹窗数据过期:条目系统与发起账户不一致 / 条目已删,都整批拒绝。"""
    admin, _member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(aliases=["rb-x"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "rebind_system_mismatch"

    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(aliases=["rb-gone"]))
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "alias_not_found"


async def test_rebind_same_username_422_and_empty_aliases_422(client):
    """目标就是当前账户:无操作语义,422;空清单 422(schema)。"""
    admin, _member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(toUsername="rb-u1"))
    assert r.status_code == 422, r.text
    assert "rebind_same_username" in r.json()["detail"], r.text
    r = await client.post("/api/service-aliases/rebind", headers=admin,
                          json=_payload(aliases=[]))
    assert r.status_code == 422, r.text


async def test_rebind_requires_ops_write(client):
    """无 ops.write 的普通成员:403(与单条 PATCH 同门)。"""
    _admin, member = await _setup(client)
    r = await client.post("/api/service-aliases/rebind", headers=member,
                          json=_payload())
    assert r.status_code == 403, r.text


async def test_rebind_flushes_cached_credential_sessions(client):
    """条目改指别的账户后,所有请求人名下按该条目名缓存的查询视图登录态
    都作废(否则换账户之后查询仍用旧账号直到过期);别的条目不误伤。"""
    admin, _member = await _setup(client)
    _clear_seeded_cache()
    _seed_cached_sessions("rb-a", owners=(1, 2))
    _seed_cached_sessions("rb-other", owners=(1,))
    try:
        r = await client.post("/api/service-aliases/rebind", headers=admin,
                              json=_payload(aliases=["rb-a"]))
        assert r.status_code == 200, r.text
        assert _cached_keys("rb-a") == set(), "两位请求人 × 两种池变体全部作废"
        assert len(_cached_keys("rb-other")) == 2, "无关条目不误伤(1 人 × 2 池)"
    finally:
        _clear_seeded_cache()


async def test_patch_alias_ref_flushes_cached_credential_sessions(client):
    """单条 PATCH 改引用同样清缓存(与批量端点同一个钩子);只改展示名不清。"""
    admin, _member = await _setup(client)
    _clear_seeded_cache()
    try:
        _seed_cached_sessions("rb-a", owners=(3,))
        r = await client.patch("/api/service-aliases/rb-a", headers=admin,
                               json={"refUsername": "rb-u2"})
        assert r.status_code == 200, r.text
        assert _cached_keys("rb-a") == set()

        _seed_cached_sessions("rb-a", owners=(3,))
        r = await client.patch("/api/service-aliases/rb-a", headers=admin,
                               json={"display": "只是改展示名"})
        assert r.status_code == 200, r.text
        assert len(_cached_keys("rb-a")) == 2, "展示名与取用无关,不动缓存"
    finally:
        _clear_seeded_cache()


async def test_rebind_blank_target_username_422(client):
    """目标账户的用户名是纯空白 → 422、整批不动(与创建 / 单条 PATCH 的非空
    约束同一条;2026-12-26 评审 P2-03)。此前只靠 min_length=1,三个空格能
    入库 —— 前端按空白裁剪后是空、后端按原样比,解析分叉。"""
    admin, _member = await _setup(client)
    before = await _ref_usernames()
    for blank in ("   ", "\t", " \n "):
        r = await client.post("/api/service-aliases/rebind", headers=admin,
                              json=_payload(toUsername=blank))
        assert r.status_code == 422, (blank, r.text)
    assert await _ref_usernames() == before


async def test_patch_alias_base_service_flushes_cached_credential_sessions(client):
    """单条 PATCH 重指基础服务(external 条目;所属系统随之而变)同样清缓存
    (2026-12-26 评审 P1-03 附):取用账户按「条目所属系统」在池里找,换了
    系统就是换了一个取用口径 —— 此前只在改 ref 时失效。"""
    admin, _member = await _setup(client)
    async with db_module.SessionLocal() as db:
        db.add(Service(name="rb-ext2", system="rb-svc2", kind="external"))
        await db.commit()
    _clear_seeded_cache()
    try:
        _seed_cached_sessions("rb-e", owners=(3,))
        r = await client.patch("/api/service-aliases/rb-e", headers=admin,
                               json={"baseService": "rb-ext2"})
        assert r.status_code == 200, r.text
        assert _cached_keys("rb-e") == set()
    finally:
        _clear_seeded_cache()


async def test_rebind_flushes_whole_batch_before_refresh_and_audit(
        client, monkeypatch):
    """整批缓存失效紧跟提交、先于一切异步收尾(2026-12-26 第二轮评审 P2-02):
    此前提交后先逐行 refresh,路由再逐条清缓存、逐条 await 审计 —— 记第一条
    审计时第二条在库里已经换绑完,旧账户的登录态却还在缓存里。"""
    from app.services import audit as audit_svc
    from sqlalchemy.ext.asyncio import AsyncSession

    admin, _member = await _setup(client)
    batch = ("rb-a", "rb-b")

    def left() -> set[tuple]:
        return set().union(*(_cached_keys(a) for a in batch))

    seen = {"refresh": [], "audit": []}
    orig_refresh, orig_record = AsyncSession.refresh, audit_svc.record

    async def spy_refresh(self, instance, *a, **kw):
        seen["refresh"].append(left())
        return await orig_refresh(self, instance, *a, **kw)

    async def spy_record(db, **kw):
        seen["audit"].append(left())
        return await orig_record(db, **kw)

    monkeypatch.setattr(AsyncSession, "refresh", spy_refresh)
    monkeypatch.setattr(audit_svc, "record", spy_record)
    _clear_seeded_cache()
    try:
        _seed_cached_sessions("rb-a", owners=(3,))
        _seed_cached_sessions("rb-b", owners=(3,))
        resp = await client.post("/api/service-aliases/rebind",
                                 headers=admin, json=_payload())
        assert resp.status_code == 200, resp.text
        assert seen["refresh"], "回包前逐行 refresh 过"
        assert not any(seen["refresh"]), "行 refresh 之前整批缓存应已清空"
        assert seen["audit"] and not any(seen["audit"]), \
            "第一条审计之前整批缓存应已清空"
    finally:
        _clear_seeded_cache()


async def test_patch_alias_flushes_before_refresh_and_audit(client, monkeypatch):
    """单条 PATCH 的同类窗口(2026-12-26 第二轮评审 P2-02 的同类):此前提交后
    先 `await refresh`,路由才清缓存 —— 这一拍里库里已改指,缓存里还是旧账户的
    登录态。改口径的 PATCH 在提交前后同步清,都先于行 refresh 与审计。"""
    from app.services import audit as audit_svc
    from sqlalchemy.ext.asyncio import AsyncSession

    admin, _member = await _setup(client)

    def left() -> set[tuple]:
        return _cached_keys("rb-a")

    seen = {"refresh": [], "audit": []}
    orig_refresh, orig_record = AsyncSession.refresh, audit_svc.record

    async def spy_refresh(self, instance, *a, **kw):
        seen["refresh"].append(left())
        return await orig_refresh(self, instance, *a, **kw)

    async def spy_record(db, **kw):
        seen["audit"].append(left())
        return await orig_record(db, **kw)

    monkeypatch.setattr(AsyncSession, "refresh", spy_refresh)
    monkeypatch.setattr(audit_svc, "record", spy_record)
    _clear_seeded_cache()
    try:
        _seed_cached_sessions("rb-a", owners=(3,))
        resp = await client.patch("/api/service-aliases/rb-a", headers=admin,
                                  json={"refUsername": "rb-u3"})
        assert resp.status_code == 200, resp.text
        assert seen["refresh"], "提交后逐行 refresh 过"
        assert seen["refresh"][-1] == set(), "提交后的行 refresh 之前缓存应已清空"
        assert seen["audit"] and not any(seen["audit"]), \
            "审计之前缓存应已清空"
    finally:
        _clear_seeded_cache()


async def test_rebind_rejects_when_target_resolution_drifts(client):
    """目标账户的服务端一致性校验(2026-12-26 第三轮评审 P1-02):前端逐条预演
    用的是打开弹窗那一刻的池;提交前池里新增了同标签的同名账户,条目换绑后
    真正取到的就不是选中的那一行 —— 整批拒绝(409 rebind_target_drift),
    一条都不改。"""
    admin, _member = await _setup(client)
    admin_id = await _uid("rb_admin")
    async with db_module.SessionLocal() as db:
        await _seed_non_default_env(db, "rb-other")
        # 选中的目标:另一个标签下的 rb-u9 —— 池里只有它叫这名,预演:
        # 条目(标签「测试」)跨标签也取得到它
        target = await seed_identity_fixture(
            db, alias="rb-x9", username="rb-u9", password="p",
            service="rb-svc", env_name="rb-other", owner_id=admin_id,
            is_default=False)
        # 预演之后、提交之前:条目的标签下新增一个同名账户
        db.add(AuthAccount(
            owner_id=admin_id, system="rb-svc",
            env_id=(await db.execute(sa.select(Environment.id).where(
                Environment.name == "测试"))).scalar_one(),
            username="rb-u9", password_enc=fernet_encrypt("p"),
            token_type="Bearer", expires_in=7200))
        await db.commit()

    resp = await client.post("/api/service-aliases/rebind", headers=admin,
                             json=_payload(toUsername="rb-u9",
                                           toAccountId=target))
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "rebind_target_drift"
    assert await _ref_usernames() == {
        "rb-a": "rb-u1", "rb-b": "rb-u1", "rb-d": "", "rb-e": "rb-u1",
        "rb-x": "rb-u1"}, "整批拒绝:一条都不改"


async def test_rebind_target_must_match_stated_account_and_pool(client):
    """声明的目标账户要对得上(否则 422,不动库):账户不存在;账户的用户名与
    toUsername 不符;账户在别人的个人池里;声明项目池却不带项目。"""
    admin, _member = await _setup(client)
    before = await _ref_usernames()
    member_id = await _uid("rb_member")
    async with db_module.SessionLocal() as db:
        foreign = await seed_identity_fixture(
            db, alias="rb-y7", username="rb-u7", password="p",
            service="rb-svc", owner_id=member_id)

    resp = await client.post("/api/service-aliases/rebind", headers=admin,
                             json=_payload(toUsername="rb-u9"))
    assert resp.status_code == 422, resp.text          # 用户名与账户 id 不符
    resp = await client.post("/api/service-aliases/rebind", headers=admin,
                             json=_payload(toSource="project"))
    assert resp.status_code == 422, resp.text          # 项目池须带 toProjectId
    resp = await client.post(
        "/api/service-aliases/rebind", headers=admin,
        json=_payload(toUsername="rb-u7", toAccountId=foreign))
    assert resp.status_code == 422, resp.text          # 别人池里的账户
    resp = await client.post("/api/service-aliases/rebind", headers=admin,
                             json=_payload(toAccountId=10 ** 9))
    assert resp.status_code == 422, resp.text          # 账户不存在
    assert await _ref_usernames() == before, "一条都不改"



async def test_rebind_holds_resolution_pool_until_commit(client, monkeypatch):
    """换绑的取用重演与账户写入互斥到提交(2026-12-26 第四轮评审 P1-01):行锁只
    锁得住身份条目,锁不住「往候选集里插新账户」—— 重演之后、提交之前另一个
    事务新增同标签的同名账户,换绑照常 200,实际执行取到的却是新来的那一行。
    现在「账户池 × 系统」的取用面是事务级咨询锁:换绑从重演前握到提交,改这个
    面上候选集的账户写入(新建 / 删除 / 改所属系统)在同一个锁上等着。"""
    from app.services import run_prepare

    admin, _member = await _setup(client)
    admin_id = await _uid("rb_admin")
    async with db_module.SessionLocal() as db:
        await _seed_non_default_env(db, "rb-other")
        # 所选目标:另一个标签下的 rb-u9 —— 条目(标签「测试」)跨标签取得到它
        target = await seed_identity_fixture(
            db, alias="rb-x9", username="rb-u9", password="p",
            service="rb-svc", env_name="rb-other", owner_id=admin_id,
            is_default=False)
        env_test = (await db.execute(sa.select(Environment.id).where(
            Environment.name == "测试"))).scalar_one()

    replayed, proceed = asyncio.Event(), asyncio.Event()
    orig = run_prepare.pick_bindings

    async def paused(db, *a, **kw):
        got = await orig(db, *a, **kw)
        replayed.set()            # 重演已过、还没提交:停在这里
        await proceed.wait()
        return got

    monkeypatch.setattr(run_prepare, "pick_bindings", paused)
    rebind = asyncio.create_task(client.post(
        "/api/service-aliases/rebind", headers=admin,
        json=_payload(toUsername="rb-u9", toAccountId=target)))
    await asyncio.wait_for(replayed.wait(), timeout=5)

    # 另一个事务:条目标签下新增一个同名账户 —— 落地的话同标签唯一,取到的就是它
    add = asyncio.create_task(client.post("/api/auths", headers=admin, json={
        "system": "rb-svc", "envId": env_test, "username": "rb-u9",
        "password": "pw123456", "token_type": "Bearer", "expires_in": 3600}))
    await asyncio.sleep(0.5)
    assert not add.done(), "换绑提交之前,改这个取用面上候选集的写入要等着"
    proceed.set()
    r = await asyncio.wait_for(rebind, timeout=5)
    assert r.status_code == 200, r.text
    r2 = await asyncio.wait_for(add, timeout=5)      # 换绑提交之后照常落库
    assert r2.status_code == 201, r2.text


async def test_create_flushes_identities_read_after_pool_lock(client, monkeypatch):
    """受影响条目的清单在取到取用面锁**之后**查(2026-12-26 第五轮评审 P3-01):新建
    账户排在换绑后面等锁,等的时候换绑把一批条目改指到这个用户名 —— 此前清单在
    等锁之前就查好了(那时它们还不引用这个用户名),新建提交后不清这些条目的缓存,
    而两笔提交之间落进缓存的登录态还是按旧解析取的。"""
    from app.routers import auth_sessions as auth_router
    from app.services import run_prepare

    admin, _member = await _setup(client)
    admin_id = await _uid("rb_admin")
    async with db_module.SessionLocal() as db:
        await _seed_non_default_env(db, "rb-other")
        target = await seed_identity_fixture(
            db, alias="rb-x9", username="rb-u9", password="p",
            service="rb-svc", env_name="rb-other", owner_id=admin_id,
            is_default=False)
        env_test = (await db.execute(sa.select(Environment.id).where(
            Environment.name == "测试"))).scalar_one()

    replayed, proceed = asyncio.Event(), asyncio.Event()
    orig = run_prepare.pick_bindings

    async def paused(db, *a, **kw):
        got = await orig(db, *a, **kw)
        replayed.set()            # 重演已过、还没提交:停在这里(握着取用面的独占锁)
        await proceed.wait()
        return got

    monkeypatch.setattr(run_prepare, "pick_bindings", paused)
    flushed: list[list[str]] = []
    orig_drop = auth_router._drop_credential_cache

    def spy_drop(user_id, account, identities):
        flushed.append(sorted(i.alias_name for i in identities))
        orig_drop(user_id, account, identities)

    monkeypatch.setattr(auth_router, "_drop_credential_cache", spy_drop)
    rebind = asyncio.create_task(client.post(
        "/api/service-aliases/rebind", headers=admin,
        json=_payload(toUsername="rb-u9", toAccountId=target)))
    await asyncio.wait_for(replayed.wait(), timeout=5)
    # 新建账户排在换绑后面等锁(同一个取用面);换绑提交后它才继续
    add = asyncio.create_task(client.post("/api/auths", headers=admin, json={
        "system": "rb-svc", "envId": env_test, "username": "rb-u9",
        "password": "pw123456", "token_type": "Bearer", "expires_in": 3600}))
    await asyncio.sleep(0.5)
    assert not add.done()
    proceed.set()
    r = await asyncio.wait_for(rebind, timeout=5)
    assert r.status_code == 200, r.text
    r2 = await asyncio.wait_for(add, timeout=5)
    assert r2.status_code == 201, r2.text
    # 换绑刚把 rb-a / rb-b 改指到这个用户名:新建按取锁**之后**的清单清缓存
    assert flushed, "新建账户清过缓存"
    assert all({"rb-a", "rb-b", "rb-x9"} <= set(names) for names in flushed), flushed
