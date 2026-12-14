"""批量预检与派发的一致性(多用户执行改造第 0 批 —— T21 / T22 / RAW 预检)。

同一输入下 ``POST /api/run/precheck`` 与 ``POST /api/runs`` 必须给出同一个
有效身份、圈定集与环境;生效执行配置不可加载时,预检报派发面同一错误码。

* T21 配置来源三态:省略配置 ID 落项目默认行(默认行的圈定同样生效)、
  显式选同一默认行、显式选失效配置(``execConfigError``;一条不连坐);
* T22 方案绑定 × 配置换用叠加:方案把服务映到条目 X、配置再把 X 换成 Y
  —— 预检与派发看到同一个最终身份 Y(缺账户按 Y 判、环境标签随 Y);
* RAW:``schemeId="raw"`` 是零方案的裸配方,执行可用,预检同样按方案有效
  判定,身份/凭证检查照常(含先预检再裸调的令牌调用方)。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import (
    AuthAccount,
    Deployment,
    Environment,
    Service,
    ServiceIdentity,
    SystemEnvInstance,
)
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.exec_config import ExecConfig
from app.schemas.scenario_composer import ScenarioDraft
from app.services import scenario_store, scheme_store

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .helpers import register_and_login
from .test_access_tokens import _user_id
from .test_adhoc_run import _wait_terminal
from .test_run_m1_capabilities import _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 基础服务 = 步骤的服务键(系统同名);条目锚在它上面
SVC = "b0-svc"


# ── 布景 ──────────────────────────────────────────────────────────


async def _env(name: str) -> int:
    async with db_module.SessionLocal() as s:
        env = Environment(name=name, is_default=False)
        s.add(env)
        await s.commit()
        await s.refresh(env)
        return env.id


async def _identity(alias: str, env_id: int, username: str) -> None:
    """条目(username-ref,base = SVC);主档幂等补一行。"""
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa.select(Service.id).where(
                Service.name == SVC))).scalar_one_or_none() is None:
            s.add(Service(name=SVC, system=SVC, kind="plate"))
        s.add(ServiceIdentity(alias_name=alias, base_service=SVC,
                              env_id=env_id, ref_mode="username",
                              ref_username=username))
        await s.commit()


async def _account(uid: int, env_id: int, username: str) -> None:
    """执行人个人池账户(system = SVC)。"""
    async with db_module.SessionLocal() as s:
        s.add(AuthAccount(owner_id=uid, system=SVC, env_id=env_id,
                          username=username,
                          password_enc=fernet_encrypt("p"),
                          is_default=False))
        await s.commit()


async def _deploy(env_id: int) -> None:
    async with db_module.SessionLocal() as s:
        s.add(Deployment(base_service=SVC, env_id=env_id,
                         base_url="http://b0-deploy"))
        await s.commit()


async def _instance(env_id: int) -> None:
    async with db_module.SessionLocal() as s:
        s.add(SystemEnvInstance(system=SVC, env_id=env_id,
                                login_url="http://b0-login"))
        await s.commit()


def _step(alias: str, *, service: str = SVC) -> dict:
    """模板直引条目 ``alias``(token 面,需登录口);``service`` = 步骤的
    服务键,缺省基础服务。"""
    return {"kind": "step",
            "call": {"service": service, "method": "GET", "path": "/x",
                     "headers": {"Authorization": f"${{auth.{alias}.token}}"}},
            "request": {"kind": "request", "body": {}}, "strategy": []}


async def _scenario(client, h, sid: str, aliases: list[str]) -> None:
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_step(a) for a in aliases]))
    assert r.status_code in (200, 201), r.text


async def _scenario_direct(sid: str, aliases: list[str], *,
                           owner: str, owner_id: int) -> None:
    """直插场景(令牌面不建场景)。"""
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(_draft(
                sid, steps=[_step(a) for a in aliases])),
            owner=owner, owner_id=owner_id)


async def _scenario_project_id(sid: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(ComposerScenario.project_id).where(
            ComposerScenario.scenario_id == sid))).scalar_one()


async def _default_scheme_id(sid: str) -> str:
    async with db_module.SessionLocal() as s:
        await scheme_store.ensure_default_scheme(s, sid)
        return (await s.execute(sa.select(
            ComposerRunScheme.scheme_id).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True)))).scalar_one()


async def _scheme(sid: str, name: str, payload: dict) -> str:
    async with db_module.SessionLocal() as s:
        return (await scheme_store.create_scheme(
            s, sid, name=name, payload=payload))["schemeId"]


async def _config(uid: int, systems: list[dict]) -> int:
    """个人执行配置行(显式选定用)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=uid, name="b0",
                         payload={"systems": systems})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _project_default_config(project_id: int, aliases: list[str]) -> int:
    """项目默认执行配置行(圈定集 = ``aliases``)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(project_id=project_id, name="常设", is_default=True,
                         payload={"systems": [{"service": SVC,
                                               "aliases": aliases}]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _precheck(client, h, sid: str, scheme_id: str,
                    exec_config_id: int | None = None) -> dict:
    item: dict = {"scenarioId": sid, "schemeId": scheme_id}
    if exec_config_id is not None:
        item["execConfigId"] = exec_config_id
    r = await client.post("/api/run/precheck", headers=h, json=[item])
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    return r.json()[0]


async def _dispatch_error(client, h, payload: dict) -> tuple[int, dict]:
    r = await client.post("/api/runs", headers=h, json=payload)
    assert r.status_code in (404, 409), r.text
    return r.status_code, r.json()["detail"]


async def _t21_pair(client, username: str, sid: str) -> tuple[dict, str, str]:
    """两身份 a / b 同标签,执行人两账户齐备(无圈定时可跑)。返回
    (请求头, 场景 id, 默认方案 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    await _identity("t21-a", env, f"{username}-a")
    await _identity("t21-b", env, f"{username}-b")
    await _account(uid, env, f"{username}-a")
    await _account(uid, env, f"{username}-b")
    await _deploy(env)
    await _instance(env)
    await _scenario(client, h, sid, ["t21-a", "t21-b"])
    return h, sid, await _default_scheme_id(sid)


# ── T21:配置来源三态 ──────────────────────────────────────────────


async def test_t21_omitted_config_follows_project_default(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """省略配置 ID:预检与派发一样落到项目默认行,默认行的圈定同样生效
    —— 派发 409 identity_not_circled 的差集,预检 notCircled 同一组。
    显式选同一默认行结论相同(两态只差换用是否生效,圈定不差)。"""
    h, sid, scheme_id = await _t21_pair(client, "b0_t21a", "sc-b0-t21a")
    default_row_id = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a"])

    # 派发参照:省略配置 → 默认行圈定生效
    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, dataSetIds=[]))
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t21-b"]

    omitted = await _precheck(client, h, sid, scheme_id)
    assert omitted["notCircled"] == ["t21-b"]
    assert omitted["schemeValid"] is False
    explicit = await _precheck(client, h, sid, scheme_id, default_row_id)
    assert explicit["notCircled"] == ["t21-b"]
    assert explicit["schemeValid"] is False


async def test_t21_failed_config_reported_not_skipped(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """显式选失效配置:派发 404 exec_config_not_found,预检同码报
    execConfigError(不按「无配置」口径给出可跑结论);同批其余条目不受
    连坐。"""
    h, sid, scheme_id = await _t21_pair(client, "b0_t21c", "sc-b0-t21c")
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, execConfigId=999999, dataSetIds=[]))
    assert status == 404
    assert det["code"] == "exec_config_not_found"

    r = await client.post("/api/run/precheck", headers=h, json=[
        {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": 999999},
        {"scenarioId": sid, "schemeId": scheme_id},
    ])
    assert r.status_code == 200, r.text
    bad, good = r.json()
    assert bad["execConfigError"]["code"] == det["code"]
    assert bad["schemeValid"] is False
    assert good["execConfigError"] is None
    assert good["schemeValid"] is True


# ── T22:方案绑定 × 配置换用 ──────────────────────────────────────


async def test_t22_scheme_binding_then_config_swap(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """方案把服务映到条目 X、配置再把 X 换成 Y:派发按最终身份 Y 判
    (Y 在执行人池无账户 → 409 account_missing),预检必须看到同一个 Y
    —— 缺项报告键回声明名 X,环境标签随 Y。"""
    h = await register_and_login(client, "b0_t22", "pw123456")
    uid = await _user_id("b0_t22")
    e1, e2 = await _env("b0-t22-e1"), await _env("b0-t22-e2")
    await _identity("t22-x", e1, "b0_t22-x")
    await _identity("t22-y", e2, "b0_t22-y")     # 换用目标:执行人池无账户
    await _account(uid, e1, "b0_t22-x")
    await _deploy(e1)
    await _deploy(e2)
    await _instance(e1)
    await _instance(e2)
    sid = "sc-b0-t22"
    await _scenario(client, h, sid, ["t22-x"])
    scheme_id = await _scheme(sid, "映到X", {
        "serviceBindings": {SVC: {"alias": "t22-x"}}})
    cfg_id = await _config(uid, [{
        "service": SVC, "bindings": {"t22-x": "t22-y"}}])

    # 派发参照:最终身份 = Y
    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, execConfigId=cfg_id,
        serviceBindings={SVC: {"alias": "t22-x"}}, dataSetIds=[]))
    assert det["code"] == "account_missing"
    assert det["aliases"] == ["t22-y"]

    plain = await _precheck(client, h, sid, scheme_id)
    assert plain["missingAuths"] == []
    assert plain["envContext"]["environmentId"] == e1

    swapped = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert swapped["missingAuths"] == ["t22-x"]
    assert swapped["envContext"]["environmentId"] == e2


# ── RAW:零方案裸配方 ──────────────────────────────────────────────


async def test_raw_precheck_healthy_and_missing_account(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 同上
):
    """``schemeId="raw"`` 执行可用,预检按方案有效判定:账户齐备 → 无缺项;
    账户缺失 → missingAuths 点名(不被「方案无效」短路)。"""
    h = await register_and_login(client, "b0_raw", "pw123456")
    uid = await _user_id("b0_raw")
    env = await _env("b0-raw")
    await _identity("raw-ok", env, "b0_raw-ok")
    await _identity("raw-na", env, "b0_raw-na")   # 执行人池无该账户
    await _account(uid, env, "b0_raw-ok")
    await _deploy(env)
    await _instance(env)
    await _scenario(client, h, "sc-b0-raw-ok", ["raw-ok"])
    await _scenario(client, h, "sc-b0-raw-na", ["raw-na"])

    # 派发参照:raw 可执行(carry 关闭)
    cap = await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-b0-raw-ok", schemeId="raw", dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert cap and cap[0]["skip_carry"] is True

    ok = await _precheck(client, h, "sc-b0-raw-ok", "raw")
    assert ok["schemeFound"] is True
    assert ok["schemeValid"] is True
    assert ok["missingAuths"] == []
    assert ok["envContext"]["environmentId"] == env

    na = await _precheck(client, h, "sc-b0-raw-na", "raw")
    assert na["schemeFound"] is True
    assert na["missingAuths"] == ["raw-na"]


async def test_raw_precheck_for_token_caller(client, plate_mock: PlateMock):  # noqa: F811
    """令牌调用方先预检再裸调:令牌路径的批量预检同样认 raw 保留字。
    令牌范围的别名外键指向身份条目,步骤的服务键用条目名。"""
    from .inbound_fixtures import mk_user
    from .test_adhoc_run import _personal

    await mk_user("b0_rawtok", role="admin")
    uid = await _user_id("b0_rawtok")
    env = await _env("b0-raw-tok")
    await _identity("tok-ok", env, "b0_rawtok-ok")
    await _account(uid, env, "b0_rawtok-ok")
    await _deploy(env)
    await _instance(env)
    h = await _personal(client, "b0_rawtok", scope_aliases=("tok-ok",),
                        cred_usernames=("b0_rawtok-ok",))
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(_draft(
                "sc-b0-rawtok", steps=[_step("tok-ok", service="tok-ok")])),
            owner="b0_rawtok", owner_id=uid)
    out = await _precheck(client, h, "sc-b0-rawtok", "raw")
    assert out["schemeFound"] is True
    assert out["schemeValid"] is True
    assert out["scopeMissing"] == []
