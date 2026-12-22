"""批量预检与派发的一致性(多用户执行改造第 0 批 —— T21 / T22 / RAW 预检)。

同一输入下 ``POST /api/run/precheck`` 与 ``POST /api/runs`` 必须给出同一个
有效身份、圈定集与环境;生效执行配置不可加载时,预检报派发面同一错误码。

* T21 配置来源四态:省略配置 ID 落项目默认行(默认行的圈定同样生效)、
  显式选同一默认行、显式选失效配置(``execConfigError``;一条不连坐)、
  方案固定了配置而请求省略(Q04,2026-12-22 —— 与显式选同一行同一个结论);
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
                    exec_config_id: int | None = None, **extra) -> dict:
    item: dict = {"scenarioId": sid, "schemeId": scheme_id}
    if exec_config_id is not None:
        item["execConfigId"] = exec_config_id
    item.update(extra)
    return await _precheck_item(client, h, item)


async def _precheck_item(client, h, item: dict) -> dict:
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


async def test_t21_scheme_pinned_state(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """第四态(Q04 方案固定):方案固定了配置、请求省略 —— 与显式选那一行
    同一个结论(圈定同样生效、派发 409 同一组差集),并回传
    ``execConfigSource=scheme``;``execConfigMode=project_default`` 明确跟随
    项目默认,压过固定(派发照样按默认行判)。"""
    h, sid, scheme_id = await _t21_pair(client, "b0_t21d", "sc-b0-t21d")
    uid = await _user_id("b0_t21d")
    pinned = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    async with db_module.SessionLocal() as s:
        await scheme_store.update_scheme(
            s, sid, scheme_id, name=None, payload=None, exec_config_id=pinned)

    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t21-b"]

    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] == pinned
    assert out["execConfigSource"] == "scheme"
    assert out["notCircled"] == ["t21-b"]
    assert out["schemeValid"] is False

    default_row_id = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a", "t21-b"])
    follow = await _precheck(client, h, sid, scheme_id,
                             execConfigMode="project_default")
    assert follow["execConfigId"] == default_row_id
    assert follow["execConfigSource"] == "project_default"
    assert follow["schemeValid"] is True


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


# ── T24:临时换绑 × 凭证来源 —— 预检与派发同一份生效上下文 ──────────
#
# 2026-12-15 第二轮外部评审 P1-03:预检只收方案原值,生效预览与派发认的是
# 请求里的临时绑定与凭证来源 —— 右栏换绑后「预检通过但发起 409」,或方案
# 原值跑不了、右栏修好了预检仍判跑不了(启动键禁用,想启动也启动不了)。
# PrecheckItem 补 serviceBindings / credentialSource,预检经与派发同一个
# 解析器(execution_context.resolve_effective_context)取绑定 / 换用 / 圈定 /
# 标签 / 凭证池。


def _plain_step() -> dict:
    """不带模板身份引用的步骤:身份只经「服务 SVC → 条目」的绑定注入 ——
    右栏临时换绑改的就是它(不带绑定 = 该服务不注入身份)。"""
    return {"kind": "step",
            "call": {"service": SVC, "method": "GET", "path": "/x"},
            "request": {"kind": "request", "body": {}}, "strategy": []}


async def _project_account(pid: int, env_id: int, username: str) -> None:
    """项目池账户(system = SVC)。"""
    async with db_module.SessionLocal() as s:
        s.add(AuthAccount(owner_id=None, project_id=pid, system=SVC,
                          env_id=env_id, username=username,
                          password_enc=fernet_encrypt("p"),
                          is_default=False))
        await s.commit()


async def _t24_pair(client, username: str, sid: str, *,
                    accounts: tuple[str, ...] = ("a", "b"),
                    ) -> tuple[dict, int, str, str, int]:
    """两身份 t24-a / t24-b 同标签(base = SVC);``accounts`` = 执行人个人池
    有账户的身份;场景步骤不带模板引用。返回 (请求头, uid, 场景 id,
    默认方案 id, 标签 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    await _identity("t24-a", env, f"{username}-a")
    await _identity("t24-b", env, f"{username}-b")
    for which in accounts:
        await _account(uid, env, f"{username}-{which}")
    await _deploy(env)
    await _instance(env)
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_plain_step()]))
    assert r.status_code in (200, 201), r.text
    return h, uid, sid, await _default_scheme_id(sid), env


async def _dispatch_ok(client, h, payload: dict) -> None:
    r = await client.post("/api/runs", headers=h, json=payload)
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_t24_override_binding_precheck_matches_dispatch(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名
):
    """右栏临时换绑后,预检与派发对同一个绑定给同一个结论:换到未圈定的
    条目 → 派发 409 identity_not_circled,预检 notCircled 同一组(此前预检
    不收绑定,按方案原值判「通过」);换到已圈定的 → 预检可跑,派发通过。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "b0_t24a", "sc-b0-t24a")
    await _project_default_config(await _scenario_project_id(sid), ["t24-a"])
    await _capture_fanout(monkeypatch)

    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, serviceBindings={SVC: {"alias": "t24-b"}}, dataSetIds=[]))
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t24-b"]

    bad = await _precheck(client, h, sid, scheme_id,
                          serviceBindings={SVC: {"alias": "t24-b"}})
    assert bad["schemeValid"] is False
    assert bad["notCircled"] == ["t24-b"]

    ok = await _precheck(client, h, sid, scheme_id,
                         serviceBindings={SVC: {"alias": "t24-a"}})
    assert ok["schemeValid"] is True
    assert ok["notCircled"] == []
    await _dispatch_ok(client, h, _run_payload(
        scenarioId=sid, serviceBindings={SVC: {"alias": "t24-a"}}, dataSetIds=[]))


async def test_t24_override_rescues_false_negative(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """方案原值绑到未圈定的条目:预检与派发都判不可跑。右栏临时换到已圈定
    的条目后,派发能过 —— 此前预检仍按方案原值判「跑不了」,启动键禁用。"""
    h, _uid, sid, _default, _env = await _t24_pair(client, "b0_t24b", "sc-b0-t24b")
    await _project_default_config(await _scenario_project_id(sid), ["t24-a"])
    scheme_id = await _scheme(sid, "映到B", {
        "serviceBindings": {SVC: {"alias": "t24-b"}}})
    await _capture_fanout(monkeypatch)
    bound = {"alias": "t24-b"}

    plain = await _precheck(client, h, sid, scheme_id)
    assert plain["schemeValid"] is False
    assert plain["notCircled"] == ["t24-b"]
    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, serviceBindings={SVC: bound},
        dataSetIds=[]))
    assert det["code"] == "identity_not_circled"

    fixed = await _precheck(client, h, sid, scheme_id,
                            serviceBindings={SVC: {"alias": "t24-a"}})
    assert fixed["schemeValid"] is True
    assert fixed["notCircled"] == []
    await _dispatch_ok(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id,
        serviceBindings={SVC: {"alias": "t24-a"}}, dataSetIds=[]))


async def test_t24_credential_source_project_precheck(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """选了项目凭证:预检按项目池判登录口与跨标签(个人池判不出来),项目
    来源不可用时与派发同码 credential_source_invalid。清单按生效上下文算;
    缺槽与缺登录口按所选池阻断(2026-12-16 第五份评审:此前只提示 ——
    预检「通过」、发起 409)。"""
    from tests.helpers import mk_normal_project

    username = "b0_t24c"
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    pid = await mk_normal_project("b0-t24c", {username: "member"})
    e1, e2 = await _env("b0-t24c-e1"), await _env("b0-t24c-e2")
    await _identity("t24-a", e1, f"{username}-a")
    await _identity("t24-b", e1, f"{username}-b")
    await _account(uid, e1, f"{username}-a")            # 个人池:只有 a
    await _project_account(pid, e1, f"{username}-a")    # 项目池:a、b 都有
    await _project_account(pid, e2, f"{username}-b")    # b 的账户落在 e2
    await _deploy(e1)
    await _instance(e1)                                 # e2 没有登录口
    sid = "sc-b0-t24c"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h, json=_draft(
        sid, steps=[_step("t24-a"), _step("t24-b")]))
    assert r.status_code in (200, 201), r.text
    scheme_id = await _default_scheme_id(sid)
    await _capture_fanout(monkeypatch)

    # 个人来源:个人池缺 b(阻断,与下面派发 409 account_missing 同判),
    # 项目池齐全 —— 两份清单都是池的事实
    personal = await _precheck(client, h, sid, scheme_id, credentialSource="personal")
    assert personal["missingAuths"] == ["t24-b"]
    assert personal["projectMissingAuths"] == []
    assert personal["loginMissing"] == []
    assert personal["schemeValid"] is False

    # 项目来源:项目池取用 b 的账户在 e2 —— 登录口缺(派发 409 login_missing
    # 的同一组,预检同判阻断),跨标签提示点名 b
    project = await _precheck(client, h, sid, scheme_id, credentialSource="project")
    assert project["contextError"] is None
    assert project["schemeValid"] is False             # 缺登录口阻断
    assert project["loginMissing"] == [
        {"alias": "t24-b", "system": SVC, "envId": e2}]
    assert any("t24-b" in w for w in project["envWarnings"])
    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, credentialSource="project", dataSetIds=[]))
    assert det["code"] == "login_missing"
    assert det["logins"] == [{"alias": "t24-b", "system": SVC, "envId": e2}]

    # 个人来源的派发参照:个人池缺 b → 409 account_missing
    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, credentialSource="personal", dataSetIds=[]))
    assert det["code"] == "account_missing"
    assert det["aliases"] == ["t24-b"]

    # 给 e2 补上登录口:预检登录口清单清空、转为可跑,派发通过
    await _instance(e2)
    fixed = await _precheck(client, h, sid, scheme_id, credentialSource="project")
    assert fixed["loginMissing"] == []
    assert fixed["schemeValid"] is True
    await _dispatch_ok(client, h, _run_payload(
        scenarioId=sid, credentialSource="project", dataSetIds=[]))


async def test_t24_credential_source_invalid_matches_dispatch(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """场景不在普通项目里却选项目凭证:派发 409 credential_source_invalid,
    预检 contextError 同码且不可跑(此前预检不认凭证来源,照常「通过」)。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "b0_t24d", "sc-b0-t24d")

    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, credentialSource="project", dataSetIds=[]))
    assert det["code"] == "credential_source_invalid"

    out = await _precheck(client, h, sid, scheme_id, credentialSource="project")
    assert out["schemeValid"] is False
    assert out["contextError"]["code"] == "credential_source_invalid"


async def test_t24_token_face_rejects_inbound_context(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌面派发拒收入站配方(serviceBindings / credentialSource → 422
    inbound_field_not_allowed):预检的令牌路径与 tokenId 范围预检同码拒收。"""
    from .inbound_fixtures import mk_token, mk_user
    from .test_adhoc_run import _personal

    await mk_user("b0_t24tok", role="admin")
    uid = await _user_id("b0_t24tok")
    env = await _env("b0-t24-tok")
    await _identity("tok-a", env, "b0_t24tok-a")
    await _account(uid, env, "b0_t24tok-a")
    await _deploy(env)
    await _instance(env)
    sid = "sc-b0-t24tok"
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(_draft(
                sid, steps=[_step("tok-a", service="tok-a")])),
            owner="b0_t24tok", owner_id=uid)
    scheme_id = await _default_scheme_id(sid)
    inbound = [
        {"serviceBindings": {"tok-a": {"alias": "tok-a"}}},
        {"credentialSource": "project"},
    ]

    # 派发参照:令牌调用带同样的键
    h = await _personal(client, "b0_t24tok", scope_aliases=("tok-a",),
                        cred_usernames=("b0_t24tok-a",))
    for extra in inbound:
        r = await client.post("/api/runs", headers=h, json=_run_payload(
            scenarioId=sid, dataSetIds=[], **extra))
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "inbound_field_not_allowed"

    # 令牌路径的预检:同码
    for extra in inbound:
        r = await client.post("/api/run/precheck", headers=h, json=[
            {"scenarioId": sid, "schemeId": scheme_id, **extra}])
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "inbound_field_not_allowed"
    ok = await _precheck(client, h, sid, scheme_id)
    assert ok["schemeValid"] is True

    # JWT 按令牌范围预检(?tokenId):同样拒收;不带照常
    jwt_h = await register_and_login(client, "b0_t24tok_jwt", "pw123456")
    jwt_uid = await _user_id("b0_t24tok_jwt")
    tok_id, _plain = await mk_token(principal_id=jwt_uid, scope_aliases=(),
                                    scope_auths=[])
    for extra in inbound:
        r = await client.post(f"/api/run/precheck?tokenId={tok_id}",
                              headers=jwt_h, json=[
                                  {"scenarioId": sid, "schemeId": scheme_id,
                                   **extra}])
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "inbound_field_not_allowed"


async def test_t24_context_error_binding_alias_unknown(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """临时绑定选了不存在的别名:派发 409 binding_alias_unknown,预检
    contextError 同码且不可跑(此前预检不校验绑定,报成可发起的「缺账户」)。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(client, "b0_t24e", "sc-b0-t24e")

    _, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, serviceBindings={SVC: {"alias": "ghost-alias"}},
        dataSetIds=[]))
    assert det["code"] == "binding_alias_unknown"

    out = await _precheck(client, h, sid, scheme_id,
                          serviceBindings={SVC: {"alias": "ghost-alias"}})
    assert out["schemeValid"] is False
    assert out["contextError"]["code"] == "binding_alias_unknown"
    assert out["contextError"]["service"] == SVC
    assert out["contextError"]["alias"] == "ghost-alias"


async def test_t24_parity_matrix_override_x_source(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """对拍表:临时绑定 × 凭证来源,逐格对齐预检与派发。预检有**硬信号**
    (上下文不可用、圈定)的格,派发必须拒;派发的拒绝码要么就是那个
    硬信号码,要么是一项**软信号**(缺账户、缺地址、缺登录口 —— 硬门里
    账户 / 登录口 / 地址排在圈定之前),且点名的那一组与预检的清单一致。
    两面都放行的格,预检不得有任何缺项清单。个人池只有 a 的账户;不带
    绑定时服务不注入身份,标签落到默认链,那里没有部署地址。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(
        client, "b0_t24f", "sc-b0-t24f", accounts=("a",))
    await _project_default_config(await _scenario_project_id(sid), ["t24-a"])
    await _capture_fanout(monkeypatch)
    soft_codes = {"account_missing", "identity_missing", "address_missing",
                  "login_missing", "account_ambiguous"}

    def _hard(out: dict) -> str | None:
        """预检的硬信号 → 派发面同码(None = 没有硬信号)。"""
        if out["contextError"] is not None:
            return out["contextError"]["code"]
        if out["notCircled"]:
            return "identity_not_circled"
        return None

    def _same_names(code: str, det: dict, out: dict) -> bool:
        """软信号的点名清单与预检的对应清单逐项相同。"""
        if code == "address_missing":
            return det["services"] == out["unboundServices"]
        if code in ("account_missing", "identity_missing"):
            return det["aliases"] == out["missingAuths"]
        if code == "login_missing":
            return det["logins"] == out["loginMissing"]
        return code == "account_ambiguous" and det["aliases"] == out["ambiguousAuths"]

    for source in (None, "personal", "project"):
        for alias in (None, "t24-a", "t24-b"):
            extra: dict = {}
            if source is not None:
                extra["credentialSource"] = source
            if alias is not None:
                extra["serviceBindings"] = {SVC: {"alias": alias}}
            out = await _precheck(client, h, sid, scheme_id, **extra)
            r = await client.post("/api/runs", headers=h, json=_run_payload(
                scenarioId=sid, dataSetIds=[], **extra))
            code = _hard(out)
            cell = (source, alias, r.text)
            if r.status_code == 201:
                # 两面都放行:预检既没有硬信号,也没有任何缺项清单
                assert code is None and out["schemeValid"] is True, cell
                assert not out["unboundServices"], cell
                assert not out["missingAuths"], cell
                await _wait_terminal(r.json()["executionId"])
                continue
            assert r.status_code == 409, cell
            det = r.json()["detail"]
            if code is not None:
                assert out["schemeValid"] is False, cell
            if det["code"] == code:
                if code == "identity_not_circled":
                    assert det["aliases"] == out["notCircled"], cell
                continue
            # 派发先撞上一项软信号:清单必须是预检报的那一组
            assert det["code"] in soft_codes, cell
            assert _same_names(det["code"], det, out), cell


async def test_t24_preview_same_resolver_same_order(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """生效预览是三入口之一,经同一个解析器:多错并存的先后 = 派发面
    (配置 404 先于绑定;此前预览先验绑定,同一对错误给 422);组合缺失与
    派发同码 409 identity_combo_missing(此前预览静默按「无组合」继续,
    派发则拒)。解析器在 API 面近不可达的组合缺失(库层外键),用替身把
    它抛到预览面前,钉的是预览面的映射。"""
    h, _uid, sid, scheme_id, _env = await _t24_pair(
        client, "b0_t24pv", "sc-b0-t24pv")
    ghost = {SVC: {"alias": "ghost-alias"}}

    # ① 配置不可用先于绑定失效 —— 预览与派发同一先后、同一码
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id,
        "execConfigId": 999999, "serviceBindings": ghost})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"
    code, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, dataSetIds=[], execConfigId=999999,
        serviceBindings=ghost))
    assert (code, det["code"]) == (404, "exec_config_not_found")

    # ② 只有绑定失效:码相同;状态码自 2026-12-19 起也相同(Runner 拆分
    # 第一步 S5:预览 422 → 409,此前这里钉的是「预览 422、派发 409」)
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "serviceBindings": ghost})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "binding_alias_unknown"
    code, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, dataSetIds=[], serviceBindings=ghost))
    assert (code, det["code"]) == (409, "binding_alias_unknown")

    # ③ 组合缺失:预览 409 同码,不静默按「无组合」继续
    import app.services.execution_context as ec

    async def _combo_gone(*_a, **_k):
        raise ec.ComboMissing("combo row gone")

    monkeypatch.setattr(ec, "resolve_effective_context", _combo_gone)
    r = await client.post("/api/runs/preview", headers=h,
                          json={"scenarioId": sid})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "identity_combo_missing"
