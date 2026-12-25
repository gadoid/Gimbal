"""集成链接入统一生效执行上下文(第三步最后一片,2026-12-25;台账 §3.159):
注册 → 确认 → 派发全链上的参与者与方案固定。

集成链此前有自己的两件实现(``bindable_config`` 取行、``resolve_subscription_
swap_map`` 折换用),不看方案固定、不折参与者映射,模板注册与订阅确认两处
对引用参与者的场景显式拒绝。现在派发 / 摘要 / 确认提交 / 恢复 / 收口重算 /
令牌范围六个面共用 ``integration_context.resolve_subscription_context``
(底层就是库场景那条 ``resolve_effective_context``)。这里钉四条行为决定:

* D1 方案固定进入集成链:订阅未显式绑定时按「方案固定 > 模板项目默认」;
* D2 参与者缺口 / 映射失效 / 撞名 → 无人值守的派发暂停 ``precheck_config``
  并点名(修好后自动恢复),确认提交面按同一个码拒;
* D3 最终身份进同意指纹(``participants`` 组块)—— 不声明参与者的场景不带
  键,存量指纹逐字节不变;换映射 = 改身份 = 重新确认;
* D4 模板环境按声明身份解析(参与者映射后的条目计入,不按跨环境换用报)。

另有两条既有口径在接入时保住,这里一并钉住:订阅未显式绑定时解析到的项目
默认行按绑定行算(旧换用照常生效,0072 起);闸序与多错并存时的首错不变
(test_token_scope_subscription_swap)。

布景:普通项目模板(属主 = 持有人),锚点两步 —— 第一步的身份是参与者
「制单人」,第二步按服务默认别名取声明条目 A;条目 A / B 同基础服务、同
环境,账户种进属主个人池与项目池两处。
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import (
    AuthAccount,
    Environment,
    Service,
    ServiceIdentity,
    SystemEnvInstance,
)
from app.models.exec_config import ExecConfig
from app.services import integration_runner as _ir
from app.services import participants

from tests.helpers import (
    make_draft,
    mk_normal_project,
    register_and_login,
    seed_service_runtime,
)
from tests.inbound_fixtures import mk_token, publish_scenario
from tests.test_integration_consent_fixes import (
    ANCHORED_STEPS,
    FULLS,
    _inst,
    _normal_pid,
    _user_id,
)
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from tests.test_token_scope_subscription_swap import _capture_loaded, _tok
from tests.test_upc_m3_exec_config_binding import _manual_run

#: 声明条目 A(步骤的服务键即条目名)与映射目标 B,同基础服务 jira-svc;
#: C = 旧换用的目标(只在判定函数的单测里出现)
A, B, C = "jira-svc", "jira-svc-uat", "jira-svc-dr"
KEY, DISPLAY = "maker", "制单人"
LABEL = participants.label_for(KEY, A)           # p-maker-jira-svc
DECL = [{"key": KEY, "display": DISPLAY, "services": {A: ""}}]
_OPTIONS = {"step_from": None, "step_to": None, "n_runs": 1, "parallel": 1,
            "subscribe": None}


def _system(mapping: dict | None = None, *, bindings: dict | None = None) -> dict:
    system = {"service": A, "aliases": [A, B], "bindings": bindings or {}}
    if mapping is not None:
        system["participants"] = mapping
    return system


def _steps() -> list[dict]:
    """锚点两步:第一步的身份是参与者「制单人」(模板引用标签),第二步按
    服务默认别名取声明条目 A。"""
    first = {**ANCHORED_STEPS[0], "call": {
        **ANCHORED_STEPS[0]["call"],
        "headers": {"Authorization": f"${{auth.{LABEL}.token}}"}}}
    return [first, dict(ANCHORED_STEPS[1])]


def _missing(alias: str) -> dict:
    return {"kind": "auth", "name": alias, "deleted": False}


async def _scene(client, pm: PlateMock, tag: str, *,
                 with_participant: bool = True,
                 make_template: bool = True) -> dict:
    """普通项目模板(属主 = 持有人)+ 条目 A / B 与各自的账户(属主个人池
    + 项目池)。``with_participant`` = False 给「没有参与者」的对照;
    ``make_template`` = False 只搭到条目与账户(要先摆项目默认行再建模板
    的用例自己调 :func:`_mk_template`)。"""
    pm.fulls.update(FULLS)
    owner, member = f"ip_{tag}_o", f"ip_{tag}_m"
    h = await register_and_login(client, owner, "pw123456")
    await register_and_login(client, member, "pw123456")
    sid = f"sc-{tag}"
    await mk_normal_project(f"np-{sid}", {owner: "admin", member: "member"})
    env = await seed_service_runtime("jira-svc")
    pid = await _normal_pid(f"np-{sid}")
    body = make_draft(sid, steps=_steps() if with_participant
                      else ANCHORED_STEPS, plate={"jira": "1.0#1"},
                      system=["jira"])
    if with_participant:
        body["definition"]["config"]["participants"] = DECL
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    await publish_scenario(sid)
    uid = await _user_id(owner)
    users = {A: f"{tag}-a", B: f"{tag}-b"}
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa.select(Service.id).where(
                Service.name == "jira-svc"))).scalar_one_or_none() is None:
            s.add(Service(name="jira-svc", system="jira", kind="plate"))
        s.add(SystemEnvInstance(system="jira", env_id=env,
                                login_url="http://jira-login"))
        for alias, user in users.items():
            # 同一个用例里搭两次布景时条目已在(条目名全局唯一):沿用
            if (await s.execute(sa.select(ServiceIdentity.alias_name).where(
                    ServiceIdentity.alias_name == alias))).scalar_one_or_none() \
                    is None:
                s.add(ServiceIdentity(alias_name=alias, base_service="jira-svc",
                                      env_id=env, ref_mode="username",
                                      ref_username=user))
        for user in users.values():
            for o, p in ((uid, None), (None, pid)):   # 属主个人池 + 项目池
                s.add(AuthAccount(
                    owner_id=o, project_id=p, system="jira", env_id=env,
                    username=user, password_enc=fernet_encrypt("p"),
                    is_default=False))
        await s.commit()
    acc: dict[str, int] = {}
    async with db_module.SessionLocal() as s:
        for alias, user in users.items():
            acc[alias] = (await s.execute(sa.select(AuthAccount.id).where(
                AuthAccount.owner_id == uid,
                AuthAccount.username == user))).scalar_one()
    sc = {"h": h, "uid": uid, "sid": sid, "pid": pid, "acc": acc,
          "users": users}
    if make_template:
        await _mk_template(client, sc)
    return sc


async def _mk_template(client, sc: dict) -> int:
    """在 ``sc`` 的项目里建模板(创建面给属主播种一条确认订阅)。"""
    r = await client.post(f"/api/projects/{sc['pid']}/integration-tasks",
                          headers=sc["h"], json={
                              "name": "参与者", "scenarioId": sc["sid"],
                              "identityMode": "personal",
                              "triggerCron": "*/5 * * * *",
                              "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    sc["tid"] = r.json()["id"]
    return sc["tid"]


async def _cfg(client, h: dict, *, mapping: dict | None = None,
               name: str = "参与者") -> int:
    """个人执行配置行(缺省不带映射 = 缺口)。"""
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": name, "systems": [_system(mapping)]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _patch_cfg(client, h: dict, cfg_id: int, **kw) -> None:
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.id == cfg_id))).scalar_one()
        revision = int(row.revision or 0)
    r = await client.patch(f"/api/exec-configs/{cfg_id}", headers=h, json={
        "expectedRevision": revision, "systems": [_system(**kw)]})
    assert r.status_code == 200, r.text


async def _project_default(pid: int, **kw) -> int:
    """模板所在项目的默认执行配置行。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(project_id=pid, name="常设", is_default=True,
                         payload={"systems": [_system(**kw)]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _confirm(client, sc: dict, *, exec_config_id=None,
                   scheme_choice: str = "default", scheme_id=None,
                   source: str = "personal") -> tuple:
    """确认流(与 SubscriptionDialog 同序):摘要 → 带选择重取 → 提交。
    返回 (重取的响应, 提交的响应),失败面交给断言。"""
    tid = sc["tid"]
    s = (await client.get(f"/api/integration/tasks/{tid}/subscription-summary",
                          headers=sc["h"])).json()
    conf = {**s["confirmation"], "execConfigId": exec_config_id,
            "schemeChoice": scheme_choice, "credentialSource": source}
    if scheme_choice == "raw":
        conf["schemeId"] = None
    elif scheme_choice == "explicit":
        conf["schemeId"] = scheme_id
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=sc["h"], json=conf)
    if pv.status_code != 200:
        return pv, None
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe", headers=sc["h"],
        json={"confirmation": conf,
              "expectedFingerprint": pv.json()["fingerprint"]})
    return pv, r


async def _pin_scheme(client, h: dict, sid: str, cfg: int) -> str:
    """新建一个固定了 ``cfg`` 的非默认方案,返回方案 id。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json={"name": "固定配置", "isDefault": False,
                                "execConfigId": cfg, "serviceBindings": {},
                                "dataSetSelection": [], "injectionEntryIds": [],
                                "options": _OPTIONS})
    assert r.status_code == 201, r.text
    return r.json()["schemeId"]


async def _arm_token(sc: dict, *, in_scope: tuple[str, ...]) -> None:
    """模板改由属主的一张个人令牌注册:范围 = 条目 A 的别名 + ``in_scope``
    里各条目在属主个人池的账户。"""
    tok_id, plain = await mk_token(
        principal_id=sc["uid"], scope_aliases=[A],
        scope_auths=[sc["acc"][a] for a in in_scope])
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE integration_tasks SET token_id = :t WHERE id = :i"),
            {"t": tok_id, "i": sc["tid"]})
        await s.commit()
    sc["plain"] = plain


# ── 注册与确认:不再拒绝 ──────────────────────────────────────────


async def test_registration_and_confirmation_accept_participants(
        client, plate_mock: PlateMock):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """模板注册(场景引用参与者)与订阅确认都不再拒绝(此前两处 422
    ``participant_unsupported``);摘要照常给出,确认 200。"""
    sc = await _scene(client, plate_mock, "ip1")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    s = (await client.get(
        f"/api/integration/tasks/{sc['tid']}/subscription-summary",
        headers=sc["h"])).json()
    assert s["authAliases"] and LABEL in s["authAliases"], s["authAliases"]
    pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert pv.status_code == 200, pv.text
    assert pv.json()["crossEnvSwap"] is None, pv.json()["crossEnvSwap"]
    assert r.status_code == 200, r.text


# ── D2 / 装载:映射生效 ───────────────────────────────────────────


async def test_dispatch_loads_the_mapped_identity(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """步骤引用的是参与者标签,装载的是映射到的条目 B 的账户(注入标签
    保持声明名);没有映射的那一步照常取声明条目 A。令牌范围 #6、圈定、
    预检硬门、装载用的都是这一份换算表。"""
    sc = await _scene(client, plate_mock, "ip2")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert sorted(loaded) == sorted([(LABEL, sc["users"][B]),
                                     (A, sc["users"][A])]), loaded


async def test_gap_pauses_precheck_config_and_names_the_participant(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """步骤引用了参与者、生效配置里没有这一格的映射:无人值守的派发
    暂停 precheck_config(可恢复类),原因点名「显示名(键)× 服务」;
    不装载。确认面不拦(缺口不是解析错误)。"""
    sc = await _scene(client, plate_mock, "ip3")
    cfg = await _cfg(client, sc["h"])                 # 没有映射
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "precheck_config"
    assert DISPLAY in sub.last_error and KEY in sub.last_error
    assert A in sub.last_error and "订阅已暂停" in sub.last_error
    assert loaded == [], loaded


async def test_stale_mapping_pauses_precheck_config(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """映射到的条目在确认之后被删:同意指纹比的是「配置里写的」那一格
    (不变,不误报 template_changed),换用闸按 precheck_config 暂停、
    提示重新绑定;不装载。"""
    sc = await _scene(client, plate_mock, "ip4")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == B))
        await s.commit()
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "precheck_config"
    assert "重新绑定" in sub.last_error and B in sub.last_error
    assert loaded == [], loaded


async def test_label_clash_pauses_precheck_config(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """确认之后有人登记了与参与者标签同名的身份条目(「后登记撞名」):
    派发暂停 precheck_config、提示改名其一,不猜步骤引用的是哪一个。"""
    sc = await _scene(client, plate_mock, "ip5")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(alias_name=LABEL, base_service="jira-svc",
                              env_id=await seed_service_runtime("jira-svc"),
                              ref_mode="default"))
        await s.commit()
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "precheck_config"
    assert "改名其一" in sub.last_error


async def test_confirmation_rejects_a_context_that_cannot_run(
        client, plate_mock: PlateMock):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """确认提交面:映射已失效的订阅重新确认 → 409,码与明细同派发面
    (context_error_of);摘要照常渲染(确认框里先看到内容,提交时才知道
    跑不了)—— 不让用户确认出一份必然无法运行的订阅。"""
    sc = await _scene(client, plate_mock, "ip6")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == B))
        await s.commit()
    pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert pv.status_code == 200, pv.text
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == {
        "code": "participant_binding_stale",
        "message": r.json()["detail"]["message"],
        "bindings": [{"key": KEY, "display": DISPLAY, "service": A,
                      "label": LABEL, "target": B, "now": None}]}


# ── D3:最终身份进同意指纹 ─────────────────────────────────────────


async def test_changing_the_mapping_requires_reconfirmation(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """换映射 = 换身份:确认之后把参与者改映射到 A,下一次派发暂停
    template_changed(重新确认才恢复),不按新的身份执行。"""
    sc = await _scene(client, plate_mock, "ip7")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    await _patch_cfg(client, sc["h"], cfg, mapping={KEY: A})
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "template_changed"
    assert loaded == [], loaded
    # 重新确认后按新的身份执行
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    loaded.clear()
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert (LABEL, sc["users"][A]) in loaded, loaded


def test_fingerprint_carries_participants_only_when_declared(monkeypatch):
    """``participants`` 组块:给了才带键(存量订阅的投影逐字节不变 ——
    不声明参与者的场景 ``SubscriptionContext.participants`` 是 None);
    给了就原样进投影。"""
    seen: list[dict] = []
    orig = _ir._canonical_json
    monkeypatch.setattr(_ir, "_canonical_json",
                        lambda x: (seen.append(x), orig(x))[1])
    args = ({"definition": {"steps": []}}, {"serviceBindings": {}}, None,
            "0 3 * * *", {"jira-svc": "http://x"})
    plain = _ir.consent_fingerprint_of(*args)
    assert "participants" not in seen[-1]
    with_block = _ir.consent_fingerprint_of(
        *args, participants={LABEL: B})
    assert seen[-1]["participants"] == {LABEL: B}
    assert with_block != plain
    # 组块之外的部分相同:两个投影只差这一个键
    assert {k: v for k, v in seen[-1].items() if k != "participants"} == seen[-2]
    assert with_block == hashlib.sha256(
        orig(seen[-1]).encode("utf-8")).hexdigest()


async def _blocks(sc: dict, exec_config_ids: list) -> list:
    """``sc`` 这个订阅在各执行配置下的参与者组块(与入参同序;None = 未
    显式绑定)。会话在这里开、在这里关 —— 不把会话带出去。"""
    from app.models.composer_scenario import ComposerScenario
    from app.services import integration_context as _ic
    from app.services.integration_runner import _exec_shape_of_scheme

    out: list = []
    async with db_module.SessionLocal() as s:
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == sc["sid"]))).scalar_one()
        _scheme_payload, bindings, _row, _ = \
            await _exec_shape_of_scheme(s, scen, None)
        for cid in exec_config_ids:
            out.append((await _ic.resolve_subscription_context(
                s, scen, holder_id=sc["uid"], exec_config_id=cid, scheme=None,
                bindings=bindings,
                config_project_id=sc["pid"])).participants)
    return out


async def test_participants_block_is_the_effective_mapping(
        client, plate_mock: PlateMock):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """组块 = 被步骤引用的标签 → 映射后的条目;缺口留在标签本身。"""
    sc = await _scene(client, plate_mock, "ip8")
    mapped = await _cfg(client, sc["h"], mapping={KEY: B}, name="有映射")
    gap = await _cfg(client, sc["h"], name="无映射")
    assert await _blocks(sc, [mapped, gap]) == [{LABEL: B}, {LABEL: LABEL}]


async def test_participants_block_is_absent_without_participants(
        client, plate_mock: PlateMock):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """场景没有声明参与者 = None:指纹不带这个键,存量订阅的指纹不变。"""
    sc = await _scene(client, plate_mock, "ip8b", with_participant=False)
    assert await _blocks(sc, [None]) == [None]


# ── D1:方案固定进入集成链 ─────────────────────────────────────────


async def test_scheme_pinned_config_applies_when_unbound(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """订阅未显式绑定执行配置时,生效配置按「方案固定 > 模板项目默认」
    (与库场景 / 编排 / 临时调用同一条链;此前集成链只看项目默认)。
    摘要回显的是固定的那一行,装载按它的映射;取消固定 → 生效配置变 →
    暂停 template_changed。"""
    sc = await _scene(client, plate_mock, "ip9")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    scheme_id = await _pin_scheme(client, sc["h"], sc["sid"], cfg)
    pv, r = await _confirm(client, sc, exec_config_id=None,
                           scheme_choice="explicit", scheme_id=scheme_id)
    assert pv.status_code == 200, pv.text
    assert pv.json()["execConfig"]["id"] == cfg, pv.json()["execConfig"]
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert sub.exec_config_id is None            # 未显式绑定,绑定列不落
    assert (LABEL, sc["users"][B]) in loaded, loaded

    # 取消固定:生效配置变了(没有映射 = 缺口),确认过的对象变了
    url = f"/api/scenarios/{sc['sid']}/run-schemes/{scheme_id}"
    r = await client.put(url, headers=sc["h"], json={
        "name": "固定配置", "isDefault": False, "execConfigId": None,
        "serviceBindings": {}, "dataSetSelection": [], "injectionEntryIds": [],
        "options": _OPTIONS})
    assert r.status_code == 200, r.text
    loaded.clear()
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "template_changed"
    assert loaded == [], loaded


# ── 既有口径保住:默认行按绑定行算 ─────────────────────────────────


async def test_seeded_subscription_runs_with_the_default_row_mapping(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """创建面给属主播种的那条订阅,指纹的两个组块按派发同一个解析取
    (模板项目默认行的映射)—— 不重新确认也照常执行,不会一出生就
    template_changed。放开参与者之前这种场景根本建不了模板。"""
    sc = await _scene(client, plate_mock, "ip10s", make_template=False)
    await _project_default(sc["pid"], mapping={KEY: B})
    await _mk_template(client, sc)
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert (LABEL, sc["users"][B]) in loaded, loaded


async def test_default_row_still_applies_its_swaps(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """订阅未显式绑定时解析到的项目默认行,旧换用照常生效(0072 起的
    既有口径;库场景那边是「默认行不自动换用」)。没有参与者的对照。"""
    sc = await _scene(client, plate_mock, "ip10", with_participant=False)
    await _project_default(sc["pid"], bindings={A: B})
    pv, r = await _confirm(client, sc, exec_config_id=None)
    assert pv.status_code == 200, pv.text
    assert pv.json()["execConfig"]["id"] and pv.json()["execConfig"]["name"] == "常设"
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert loaded == [(A, sc["users"][B])], loaded


# ── 令牌范围按最终身份 ───────────────────────────────────────────


async def test_dispatch_recheck_compares_the_final_identity(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """令牌范围里只有声明条目 A 的账户,参与者映射到 B:装载的会是 B 的
    账户 —— 复核 #6 必须按 B 比,暂停 resource_not_allowed、点名 B,不
    装载。范围补齐后照常执行。"""
    sc = await _scene(client, plate_mock, "ip11")
    await _arm_token(sc, in_scope=(A,))
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "resource_not_allowed"
    assert B in sub.last_error
    assert loaded == [], loaded


async def test_token_page_and_registration_gate_fold_the_mapping(
        client, plate_mock: PlateMock):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """令牌页逐任务预检按订阅当前绑定的映射折:页面说「不满足」并点名 B
    (与派发同口径);注册闸没有订阅,按模板项目默认行的映射折 —— 修复前
    两处都按声明名比(参与者标签不是登记条目,不参与比对),放行后派发
    暂停。"""
    sc = await _scene(client, plate_mock, "ip12")
    await _arm_token(sc, in_scope=(A,))
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    r = await client.get("/api/access-tokens", headers=sc["h"])
    mine = next(t for t in r.json()["items"] if t["name"] == "t")
    assert mine["taskCounts"] == {"total": 1, "unsatisfied": 1}
    tok_id = mine["id"]
    r = await client.get(f"/api/access-tokens/{tok_id}", headers=sc["h"])
    task = next(t for t in r.json()["tasks"] if t["id"] == sc["tid"])
    assert task["satisfied"] is False and _missing(B) in task["missing"]

    # 注册闸:项目默认行映射到 B,B 的账户不在范围 → 422;补齐 → 201
    await _project_default(sc["pid"], mapping={KEY: B})
    body = {"name": "再注册一个", "scenarioId": sc["sid"],
            "projectId": sc["pid"], "identityMode": "personal",
            "triggerCron": "0 3 * * *"}
    r = await client.post("/api/integration/tasks", headers=_tok(sc["plain"]),
                          json=body)
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "resource_not_allowed"
    assert _missing(B) in detail["missing"]
    tok_id, plain = await mk_token(
        principal_id=sc["uid"], scope_aliases=[A],
        scope_auths=[sc["acc"][A], sc["acc"][B]])
    r = await client.post("/api/integration/tasks", headers=_tok(plain),
                          json=body)
    assert r.status_code == 201, r.text


# ── D4:模板环境按声明身份解析 ─────────────────────────────────────


async def test_mapped_participant_in_the_template_env_is_not_cross_env(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """参与者的标签不是身份条目、没有环境可解:映射到**模板所在环境**的
    条目不算跨环境换用(摘要不带 crossEnvSwap,派发照常执行)。"""
    sc = await _scene(client, plate_mock, "ip13")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert pv.status_code == 200 and pv.json()["crossEnvSwap"] is None
    assert r.status_code == 200, r.text
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert (LABEL, sc["users"][B]) in loaded, loaded


# ── 闸序与 D4 的两个尖场景 ─────────────────────────────────────────


async def test_consent_gate_keeps_its_place_before_the_swap_gate(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """多错并存时的首错不变:同意指纹失配与映射失效同时成立 → 先报
    template_changed(同意闸排在换用闸之前;携带的领域错误不在更早的
    配置闸收口 —— 那里只收执行配置行用不了这一类)。直接改存量指纹 =
    「确认之后内容变了」的等价物。"""
    sc = await _scene(client, plate_mock, "ip14")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == B))
        await s.execute(sa.text(
            "UPDATE integration_subscriptions SET consent_fingerprint = 'stale'"
            " WHERE template_id = :t AND holder_id = :h"),
            {"t": sc["tid"], "h": sc["uid"]})
        await s.commit()
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "template_changed", sub.last_error


async def test_mapped_participant_in_another_env_pauses_as_template_env_mixed(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
    """参与者映射到的条目换了环境(与声明条目 A 不再同环境):模板环境
    按声明身份解析时把它计入(D4)→ 分属多个环境,派发暂停 precheck_config,
    报的是模板环境那一句话并点名这个条目(不是跨环境换用的那句 —— 参与
    者标签不是换用)。"""
    sc = await _scene(client, plate_mock, "ip15")
    cfg = await _cfg(client, sc["h"], mapping={KEY: B})
    _pv, r = await _confirm(client, sc, exec_config_id=cfg)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        other = Environment(name=f"env-{sc['sid']}-uat", is_default=False)
        s.add(other)
        await s.flush()
        await s.execute(sa.text(
            "UPDATE service_identities SET env_id = :e WHERE alias_name = :a"),
            {"e": other.id, "a": B})
        await s.commit()
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", sub.last_error
    assert sub.paused_reason == "precheck_config"
    assert sub.last_error.startswith("模板的身份条目分属多个环境"), sub.last_error
    assert B in sub.last_error
    assert loaded == [], loaded


async def test_cross_env_detail_does_not_list_participant_labels(monkeypatch):
    """跨环境换用的明细只列直引身份的换用;参与者标签不是身份条目、没有
    环境可解(映射后的条目已计入模板环境,D4),不列。直接调判定函数:集成
    布景里这一支要「真实跨环境的旧换用 + 参与者映射」同时成立才走得到。"""
    from app.services import env_chain
    from app.services import integration_dispatch as _idp
    from app.services import service_aliases as _sa
    from app.services.env_chain import EnvChoice, EnvMixed

    definition = {"config": {"participants": DECL}, "steps": []}

    async def _aliases(*_a, **_k):
        return [A, LABEL]

    async def _tag(_db, *, identity_names, project_id=None):
        names = list(identity_names)
        if len(names) > 1:
            return EnvChoice(env_id=2, source="identity")   # 换算后:C、B 同在环境 2
        return EnvChoice(env_id={A: 1, C: 2, B: 2, LABEL: 3}[names[0]],
                         source="identity")

    async def _label(_db, env_id):
        return {1: "一", 2: "二", 3: "三"}[env_id]

    monkeypatch.setattr(_sa, "exec_auth_aliases_of_definition", _aliases)
    monkeypatch.setattr(env_chain, "resolve_execution_tag", _tag)
    monkeypatch.setattr(_idp, "_env_label", _label)
    kind, detail = await _idp.cross_env_swap_of(
        None, SimpleNamespace(project_id=None), definition, {},
        {A: C, LABEL: B}, EnvChoice(env_id=1, source="identity"))
    assert kind == "cross_env"
    assert detail == f"{A}(环境「一」) → {C}(环境「二」)"
    # 派发段带着已解析的上下文进来:混拼明细取解析器第 ⑥ 步那一份
    mixed = SimpleNamespace(auth_aliases=[A, LABEL], env=None,
                            env_mixed={A: 1, C: 2})
    assert await _idp.cross_env_swap_of(
        None, SimpleNamespace(project_id=None), definition, {},
        {A: C, LABEL: B}, EnvChoice(env_id=1, source="identity"),
        resolved=mixed) == ("mixed", f"换用后的身份分属多个环境({EnvMixed(mixed.env_mixed)})")

