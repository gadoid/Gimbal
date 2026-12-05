"""S2(实现评审 2026-12-04,P0):查询视图的凭证按请求人装载。

修前 ``routers/query_views.py`` 的上下文通道把凭证装载身份取成场景行
属主(``ctx.owner_id``):公共副本的行属主是维护者,任何登录用户都能
让平台用维护者的个人凭证登录被测系统取数,全程无审计。本模块钉:

* 读者经上下文通道查他人(项目同事 / 公共副本维护者)的场景 → 装载
  读者本人的凭证池,行属主账户的密文连解密都不发生,会话缓存键也
  落在请求人名下;
* 路由契约:两条地址通道传给 runner 的 ``owner_id`` 恒为请求人;
* 上下文以 ``scenario_owner_id`` 如实报告行属主(展示 / 诊断用)。

外部依赖全部打桩:plate 索引(MockTransport)、SUT 请求
(``httpx.request``)、登录(runner 的 ``_AUTHENTICATE`` seam)。
"""
from __future__ import annotations

import httpx
import pytest
from app.core import db as db_module
from app.core import security
from app.models import AuthAccount, User
from app.models.project import ProjectMember
from app.services import query_context as qc
from app.services import query_view_runner as run
from sqlalchemy import select as sa_select

from tests.conftest import seed_identity_fixture
from tests.helpers import (
    make_draft,
    mk_normal_project,
    register_and_login,
    role_headers,
)
from tests.inbound_fixtures import publish_scenario
from tests.test_query_views_route import _IDX, _call_step, _install_plate

ALIAS = "svc"   # _call_step 的服务键 = 生效别名(无绑定时条目兜底)
MAINTAINER_PASSWORD = "MAINT-POOL-SECRET-1"
READER_PASSWORD = "READER-POOL-SECRET-1"


@pytest.fixture(autouse=True)
def _reset_runner():
    """runner 的索引 memo / 会话 / 行集缓存是模块级状态 —— 逐例隔离。"""
    run.reset_state_for_tests()
    yield
    run.reset_state_for_tests()


async def _plain_users(client, *usernames: str) -> list[dict[str, str]]:
    """注册若干默认角色账号并登录,返回各自的 Bearer 头。先注册一个
    一次性账号吃掉「首注自动管理员」,主角不带平台角色 —— 本例要钉
    的是普通用户之间的口径。"""
    await register_and_login(client, f"boot_{usernames[0]}")
    return [await register_and_login(client, name) for name in usernames]


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa_select(User.id).where(
            User.username == username))).scalar_one()


async def _seed_two_pools(*, maint_id: int, reader_id: int) -> tuple[str, str]:
    """同一个身份条目(全局唯一)在两个个人池各挂一个账户:条目引用的
    账号名相同、密码不同 —— 登录用的是哪个池,看密码即知。返回
    (行属主账户密文, 读者账户密文),供「行属主密文是否被解密」断言。"""
    async with db_module.SessionLocal() as s:
        maint_acc_id = await seed_identity_fixture(
            s, alias=ALIAS, username="shared_user", password=MAINTAINER_PASSWORD,
            service="svc", owner_id=maint_id, env_name="查询环境",
            login_url="https://svc-deploy.internal/auth",
            base_url="https://svc-deploy.internal")
        maint = await s.get(AuthAccount, maint_acc_id)
        maint_cipher = maint.password_enc
        reader_cipher = security.fernet_encrypt(READER_PASSWORD)
        s.add(AuthAccount(
            owner_id=reader_id, system=maint.system, env_id=maint.env_id,
            username=maint.username, password_enc=reader_cipher))
        await s.commit()
        return maint_cipher, reader_cipher


def _stub_sut(monkeypatch, logins: list) -> None:
    """登录 seam 记录实际装载的 (账号, 密码) 并发 token;SUT 请求回行集。"""

    def fake_auth(session, why):
        logins.append((session.username, session.password))
        session.apply_token("tok-s2", 3600)

    monkeypatch.setattr(run, "_AUTHENTICATE", fake_auth)
    monkeypatch.setattr(httpx, "request", lambda m, u, **kw: httpx.Response(
        200, json={"d": [{"nm": "y"}]}))


def _spy_decrypt(monkeypatch) -> list:
    """记录请求期间被解密的全部密文(``_materialize_identities`` 调用时
    才从 app.core.security 取名,打桩生效)。"""
    decrypted: list = []
    real_decrypt = security.fernet_decrypt

    def spy(token):
        decrypted.append(token)
        return real_decrypt(token)

    monkeypatch.setattr(security, "fernet_decrypt", spy)
    return decrypted


async def test_member_query_loads_own_pool_not_row_owner(client, monkeypatch):
    """读者经上下文通道查同事(项目内)的场景:登录用的是读者本人池的
    密码;行属主账户的密文从未被解密,会话缓存键落在请求人名下。"""
    h_maint, h_reader = await _plain_users(client, "q2_maint", "q2_reader")
    pid = await mk_normal_project("q2-proj", members={
        "q2_maint": ProjectMember.ROLE_MEMBER,
        "q2_reader": ProjectMember.ROLE_MEMBER})
    r = await client.post(
        f"/api/projects/{pid}/scenarios", headers=h_maint,
        json=make_draft("sc-q2-proj", steps=[_call_step("svc")]))
    assert r.status_code in (200, 201), r.text
    maint_id, reader_id = await _uid("q2_maint"), await _uid("q2_reader")
    maint_cipher, reader_cipher = await _seed_two_pools(
        maint_id=maint_id, reader_id=reader_id)

    _install_plate(monkeypatch, [dict(_IDX[0], auth="bearer")])
    logins: list = []
    _stub_sut(monkeypatch, logins)
    decrypted = _spy_decrypt(monkeypatch)

    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": "sc-q2-proj", "stepIndex": 0},
                         headers=h_reader)
    assert r.status_code == 200, r.text
    assert r.json()["rows"] == [{"nm": "y"}]
    assert logins == [("shared_user", READER_PASSWORD)]
    assert reader_cipher in decrypted
    assert maint_cipher not in decrypted
    assert set(run._cred_sessions) == {(reader_id, ALIAS, None)}


async def test_public_copy_query_never_touches_maintainer_credentials(
        client, monkeypatch):
    """公共副本的行属主是维护者;与项目无关的登录用户取数时装载的是
    自己的凭证池,维护者凭证不被触达。上下文以 scenario_owner_id 如实
    报告行属主 —— 该字段只作展示 / 诊断,不再是装载身份。"""
    h_maint, h_reader = await _plain_users(client, "q2p_maint", "q2p_reader")
    maint_id, reader_id = await _uid("q2p_maint"), await _uid("q2p_reader")
    maint_cipher, reader_cipher = await _seed_two_pools(
        maint_id=maint_id, reader_id=reader_id)
    r = await client.post("/api/scenarios", headers=h_maint,
                          json=make_draft("sc-q2-pub", steps=[_call_step("svc")]))
    assert r.status_code == 201, r.text
    # 发布 = 复制到公共项目,副本行属主不动(= 维护者)
    copy_sid = await publish_scenario("sc-q2-pub")
    assert copy_sid == "sc-q2-pub-public"

    _install_plate(monkeypatch, [dict(_IDX[0], auth="bearer")])
    logins: list = []
    _stub_sut(monkeypatch, logins)
    decrypted = _spy_decrypt(monkeypatch)

    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": copy_sid, "stepIndex": 0},
                         headers=h_reader)
    assert r.status_code == 200, r.text
    assert logins == [("shared_user", READER_PASSWORD)]
    assert reader_cipher in decrypted
    assert maint_cipher not in decrypted
    assert set(run._cred_sessions) == {(reader_id, ALIAS, None)}

    async with db_module.SessionLocal() as s:
        reader = await s.get(User, reader_id)
        ctx = await qc.resolve_query_context(
            s, user=reader, scenario_id=copy_sid, step_index=0)
        assert ctx.scenario_owner_id == maint_id
        assert ctx.query_alias == ALIAS
        await s.rollback()


async def test_router_passes_requester_as_credential_owner(client, monkeypatch):
    """路由契约:上下文通道(行属主 = 维护者的公共副本)与显式
    service_url 通道传给 runner 的 owner_id 都是请求人本人。

    显式通道要 ops.write(D13):这一半换成运维身份调,契约不变。"""
    h_maint, h_reader = await _plain_users(client, "q2c_maint", "q2c_reader")
    maint_id = await _uid("q2c_maint")
    reader_id = await _uid("q2c_reader")
    h_ops = await role_headers(client, "q2c_ops", role="admin")
    ops_id = await _uid("q2c_ops")
    r = await client.post("/api/scenarios", headers=h_maint,
                          json=make_draft("sc-q2-own", steps=[_call_step("svc")]))
    assert r.status_code == 201, r.text
    copy_sid = await publish_scenario("sc-q2-own")
    # 上下文解析到地址所需的条目 + 部署行(挂在行属主名下)
    async with db_module.SessionLocal() as s:
        await seed_identity_fixture(
            s, alias=ALIAS, username="su", password="sp",
            service="svc", owner_id=maint_id,
            env_name="查询环境", login_url=None,
            base_url="https://svc-deploy.internal")

    captured: list = []

    async def fake_fetch(name, *, refresh, service_url, owner_id,
                         query_alias, load_credential, click_params=None,
                         service=None, **_kwargs):
        captured.append(owner_id)
        return run.RowsResult(name, [], False, "t", False, False)

    monkeypatch.setattr(run, "fetch_rows", fake_fetch)

    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": copy_sid, "stepIndex": 0},
                         headers=h_reader)
    assert r.status_code == 200, r.text
    r = await client.get("/api/query-views/v1/rows",
                         params={"service_url": "http://sut"}, headers=h_ops)
    assert r.status_code == 200, r.text
    assert captured == [reader_id, ops_id]
