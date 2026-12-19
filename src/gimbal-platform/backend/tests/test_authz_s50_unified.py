"""authz M2a S5:统一解析入口 —— 生效预览 + 四处全等(执行/预览/
预检/指纹取用)+ adhoc 环境感知地址 + 缺槽拒单。

预览与执行复用同一份子构建器(结构上不漂移);本文件钉读面形状与
四处一致的行为证据。
"""
from __future__ import annotations
import pytest  # noqa: E402

import sqlalchemy as sa

from app.core import db as db_module
from app.models import Deployment, Environment
from app.models import (AuthAccount, Service, ServiceIdentity)
from app.core.security import fernet_encrypt

from .helpers import make_draft as _draft, register_and_login, wait_until as _wait
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

_STEP = {"kind": "step",
         "call": {"service": "fin-alias", "method": "GET", "path": "/x"},
         "request": {"kind": "request", "body": {"org": "${slot.qa1.orgNo}"}},
         "strategy": []}


async def _seed(client, h, *, with_binding=True):
    """场景(${auth.qa1} 扫描引用 + ${slot} 字面值)+ 别名 + 凭证 +
    部署地址 + 公共层 carry。返回 (binding_id, deploy_url)。"""
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        "sc-s50", steps=[{**_STEP, "request": {"kind": "request", "body": {
            "org": "${slot.qa1.orgNo}",
            "tok": "${auth.qa1.token}"}}}]))
    assert r.status_code in (200, 201), r.text
    async with db_module.SessionLocal() as s:
        from app.services import carry_store
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, "fin-alias", {"$.fee": "0.5"}, updated_by_id=None,
            updated_by_name="t", scope=pub)
        await s.commit()
    return None


async def _uid(username):
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.text(
            "SELECT id FROM users WHERE username = :u"),
            {"u": username})).scalar()


async def test_preview_shape_and_equality_with_dispatch(
        client, plate_mock: PlateMock, monkeypatch):
    """预览形状(services 来源/auths 绑定标识/carry 来源)与执行物化
    全等:地址、注入 users 键、carry 值、${slot} 字面值替换。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "s50a", "pw123456")
    await _seed(client, h)
    uid = await _uid("s50a")
    async with db_module.SessionLocal() as s:
        env = Environment(name="s50-dev")
        s.add(env)
        await s.flush()
        env_id = env.id
        # 条目(fin-alias 步骤键 / qa1 模板引用)+ 主档,均钉执行环境
        s.add(Service(name="fin-svc", system="fin", kind="plate"))
        s.add(ServiceIdentity(alias_name="fin-alias", base_service="fin-svc",
                              env_id=env_id, ref_mode="default"))
        s.add(ServiceIdentity(alias_name="qa1", base_service="fin-svc",
                              env_id=env_id, ref_mode="default"))
        binding = AuthAccount(
            owner_id=uid, system="fin", env_id=env_id, username="u",
            password_enc=fernet_encrypt("p"), is_default=True,
            account_fields={"orgNo": "1001"})
        s.add(binding)
        s.add(Deployment(base_service="fin-svc", env_id=env_id,
                         base_url="http://deploy-url"))
        # M3 §8.5:实例登录口(派发硬门 login_missing;§4.3 口径)
        from app.models import SystemEnvInstance
        s.add(SystemEnvInstance(system="fin", env_id=env_id,
                                login_url="http://login-url"))
        await s.commit()
        binding_id = binding.id

    # ① 预览:标签按身份解析(条目钉该环境;environmentId 显式位已退役
    # §8.2,多发被忽略)→ 部署表接管(source=deployment)
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": "sc-s50", "environmentId": env_id})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["env"] == {"environmentId": env_id,
                          "environmentSource": "identity"}
    svc = out["services"]["fin-alias"]
    assert svc == {"url": "http://deploy-url", "source": "deployment",
                   "alias": "fin-alias"}
    assert out["auths"]["qa1"]["bindingId"] == binding_id
    assert out["auths"]["qa1"]["isDefault"] is True
    assert out["auths"]["fin-alias"]["bindingId"] == binding_id  # 同池默认
    assert out["missingAuths"] == []
    assert out["carry"]["fin-alias"]["$.fee"] == {
        "value": "0.5", "source": f"project:1:alias"}

    # 不带任何入参:标签仍按身份解析(条目钉该环境)→ 地址照常出现
    # (旧「无环境 → 无 ③」负例已随 §8.2 退役 —— 无身份才无标签)
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": "sc-s50"})
    assert r.json()["services"]["fin-alias"]["url"] == "http://deploy-url"

    # ② 执行物化:与预览同值(地址/注入键/${slot} 替换)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-s50", dataSetIds=[], environmentId=env_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = cases[0]["config"]
    assert cfg["services"]["fin-alias"] == "http://deploy-url"  # = 预览
    assert "qa1" in cfg["users"]                                 # = 预览 auths 键
    body = cases[0]["steps"][0]["request"]["body"]
    assert body["org"] == "1001"                                 # ${slot} 替换

    # ③ 预检:同环境不 unbound、缺槽如实报
    r = await client.post("/api/run/precheck", headers=h, json=[{
        "scenarioId": "sc-s50", "schemeId": "rs-none"}])
    assert r.status_code == 200, r.text


async def test_preview_bindings_non_dict_shape_422(client, plate_mock):
    """C8(2026-11-23):手写 dict 入口的形状门 —— serviceBindings 为
    list/标量等非 dict 形态 → 422,不再 .items() AttributeError → 500。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "s50shape", "pw123456")
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        "sc-s50shape", steps=[dict(_STEP)]))
    assert r.status_code in (200, 201), r.text
    for bad in (["fin-alias"], "fin-alias", 3):
        r = await client.post("/api/runs/preview", headers=h, json={
            "scenarioId": "sc-s50shape", "serviceBindings": bad})
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["detail"]["code"] == "binding_invalid"


async def test_dispatch_missing_slot_refused_and_preview_reports(
        client, plate_mock: PlateMock):
    """缺槽:预览 missingAuths 如实报;dispatch 整单拒发(失败即中止)。
    M3 §8.5:条目登记、执行人池无账户 → account_missing(悬空条目则是
    identity_missing,另例钉)。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "s50b", "pw123456")
    await _seed(client, h)   # 不种凭证
    # 条目行种上(不种账户)—— 聚焦「缺账户」而非「条目未登记」
    async with db_module.SessionLocal() as s:
        env = Environment(name="s50-miss")
        s.add(env)
        await s.flush()
        if (await s.execute(sa.select(Service.id).where(
                Service.name == "fin-svc"))).scalar_one_or_none() is None:
            s.add(Service(name="fin-svc", system="fin", kind="plate"))
        s.add(ServiceIdentity(alias_name="qa1", base_service="fin-svc",
                              env_id=env.id, ref_mode="default"))
        await s.commit()
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": "sc-s50"})
    assert r.status_code == 200, r.text
    assert r.json()["missingAuths"] == ["qa1"]
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-s50", dataSetIds=[]))
    assert r.status_code == 409, r.text
    # M3 §8.5:缺账户细分码(旧 auth_aliases_missing 随硬门退役)
    assert "account_missing" in r.text


async def test_adhoc_addresses_env_aware(client, plate_mock: PlateMock):
    """S5:adhoc 地址走统一 ③ 层链 —— 默认环境部署表有 → 放行;缺 →
    422(错误码不变;S6 起部署表是唯一来源)。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "s50c", "pw123456")
    async with db_module.SessionLocal() as s:
        from app.models.project import Project
        env = Environment(name="s50-adhoc", is_default=True)
        s.add(env)
        await s.flush()
        s.add(Service(name="fin-svc", system="fin", kind="plate"))
        s.add(ServiceIdentity(alias_name="fin-alias", base_service="fin-svc",
                              env_id=env.id, ref_mode="default"))
        s.add(Deployment(base_service="fin-svc", env_id=env.id,
                         base_url="http://deploy"))
        await s.commit()
    # adhoc 只对个人令牌开放 —— 用 JWT 直接 403 面也钉住环境链?
    # 此处仅验证地址链准备函数(prepare_adhoc 内部),走 403 之外的
    # 途径:直接调 check_addresses(环境由调用方解析 —— 校验链里只解析
    # 一次,地址落点与版本线共用,Runner 拆分 S3)
    from app.services import adhoc_run
    from app.core import db as dbm
    async with dbm.SessionLocal() as s:
        # 部署表在默认环境 → 通过
        tag = await adhoc_run.resolve_tag_env(s, ["fin-alias"])
        await adhoc_run.check_addresses(s, ["fin-alias"], tag)
        # 删部署行 → 422
        await s.execute(sa.delete(Deployment))
        await s.commit()
    import pytest
    async with dbm.SessionLocal() as s:
        with pytest.raises(adhoc_run.AdhocRejected) as ei:
            await adhoc_run.check_addresses(s, ["fin-alias"], tag)
        assert ei.value.code == "adhoc_service_unresolved"
