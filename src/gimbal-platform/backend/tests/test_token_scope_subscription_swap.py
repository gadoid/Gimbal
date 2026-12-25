"""集成链的令牌范围按最终身份比对(2026-12-19;台账 §3.119)。

§3.111 把库场景与临时调用两个面的令牌范围改成按换算表折(装载的身份必须
在范围内)。集成链还按**声明名**比,而装载用的是换用后的条目
(``_cfg_slot``,与圈定、预检硬门、装载同一份)。这里盯三个面:

* **运行期复核 #6**(派发前,``integration_dispatch.parse_execution_context``
  的令牌复核段):令牌范围里只有声明条目 A 的账户,注册方自己的订阅绑定
  了把 A 换成 B 的执行配置 —— 修复前照常执行、装载的是 B(实测越权);
* **令牌页逐任务预检**(详情 / 列表计数 / PUT 范围试算):与运行期同
  口径 —— 否则页面说「满足」而派发暂停;
* **保存面范围闸**(令牌 PATCH 换方案):按注册方自己的订阅**当前**绑定折。

注册面没有换算表可折:执行配置是订阅确认时才绑定的(``sub.exec_config_
id``);注册闸跑在创建面的属主订阅播种之前,那一刻还没有订阅行 ——
这里不涉及。

复核 #6 另有一条既有规则:订阅用项目凭证而令牌是个人令牌时不比凭证集
(账户取自项目池)。折换算表之后令牌页与保存闸必须跟着这条规则走,不然
会对实际能跑的任务误报 —— 这里按「折了之后不误报」钉。

多错并存时的首错不变:复核 #6 排在「执行配置绑定」「换用表」两道闸之前,
折换算表需要的配置行与换用表在它之前先解析一次;解析不了不抢先报 ——
#6 退回按声明名比(与此前相同),原来的两道闸照旧在原来的位置按原来的
口径收口。

布景:普通项目模板(属主 = 持有人 = 令牌属主),两个条目同基础服务、同
环境(不触发跨环境换用的拦截),账户种进属主个人池与项目池两处。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import AuthAccount, Service, ServiceIdentity, SystemEnvInstance

from tests.helpers import register_and_login, seed_service_runtime

from .inbound_fixtures import mk_token
from .test_integration_consent_fixes import FULLS, _inst, _normal_pid, _user_id
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from .test_upc_m3_exec_config_binding import _manual_run, _mk_normal_tid

#: 声明条目 A(步骤的服务键即条目名)与换用目标 B,同基础服务 jira-svc
_A, _B = "jira-svc", "jira-svc-uat"
_MISSING_B = {"kind": "auth", "name": _B, "deleted": False}


async def _token_swap_scene(
    client, pm: PlateMock, tag: str, *, in_scope: tuple[str, ...] = (_A,),
    member_first: bool = False, extra: tuple[str, ...] = (),
) -> dict:
    """令牌注册方自己的订阅 + 同环境换用的布景。令牌范围 = 条目 A +
    ``in_scope`` 里各条目在属主个人池的账户(缺省只有 A)。返回请求头、
    属主 uid、模板 id、场景 id、令牌 id 与明文、各条目的账户 id、执行
    配置 id、条目 → 账户名。
    ``member_first``:项目成员比属主先注册(id 比属主小;订阅表的唯一
    索引是 (template_id, holder_id),按索引取时排在属主前面 —— 给「只看
    注册方自己的订阅」那条用)。
    ``extra``:在同一基础服务上再登记几个条目(账户名 = ``<tag>-`` 加条目
    名去掉 ``jira-`` 前缀),账户同样种进两个池 —— 给账户组合 / 显式绑定
    的用例用。"""
    from app.core.security import fernet_encrypt

    pm.fulls.update(FULLS)
    owner, member = f"ts_{tag}_o", f"ts_{tag}_m"
    if member_first:
        await register_and_login(client, member, "pw123456")
    h = await register_and_login(client, owner, "pw123456")
    await register_and_login(client, member, "pw123456")
    tid = await _mk_normal_tid(client, h, f"sc-{tag}", {"jira": "1.0#1"},
                               owner=owner, member=member)
    uid = await _user_id(owner)
    pid = await _normal_pid(f"np-sc-{tag}")          # _mk_normal_tid 的项目名
    env = await seed_service_runtime("jira-svc")
    users = {_A: f"{tag}-a", _B: f"{tag}-b",
             **{a: f"{tag}-{a.split('-', 1)[1]}" for a in extra}}
    async with db_module.SessionLocal() as s:
        s.add(Service(name="jira-svc", system="jira", kind="plate"))
        s.add(SystemEnvInstance(system="jira", env_id=env,
                                login_url="http://jira-login"))
        for alias, user in users.items():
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
    tok_id, plain = await mk_token(
        principal_id=uid, scope_aliases=[_A],
        scope_auths=[acc[a] for a in in_scope])
    async with db_module.SessionLocal() as s:
        # 令牌注册的模板(与注册面同效;注册先于订阅,指纹按绑定后的状态算)
        await s.execute(sa.text(
            "UPDATE integration_tasks SET token_id = :t WHERE id = :i"),
            {"t": tok_id, "i": tid})
        await s.commit()
    cfg = (await client.post("/api/exec-configs", headers=h, json={
        "name": "换uat", "systems": [{"service": "jira-svc",
                                      "aliases": [_A, _B],
                                      "bindings": {_A: _B}}]})).json()
    assert cfg.get("id"), cfg
    return {"h": h, "uid": uid, "tid": tid, "sid": f"sc-{tag}", "pid": pid,
            "tok": tok_id, "plain": plain, "acc": acc, "cfg": cfg["id"],
            "users": users}


async def _subscribe(client, h: dict, tid: int, cfg_id: int | None, *,
                     source: str = "personal", choice: str = "default",
                     scheme_id: str | None = None) -> None:
    """属主自己走确认流(与 SubscriptionDialog 同序),带执行配置绑定。
    ``source``:个人令牌配项目凭证时复核 #6 不比凭证集(既有规则,见对照
    用例),所以缺省显式选个人凭证。``choice`` / ``scheme_id``:方案选择
    (default = 场景的默认方案;explicit 须带 schemeId;raw 无方案)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    conf = {**s["confirmation"], "execConfigId": cfg_id,
            "schemeChoice": choice, "credentialSource": source}
    if choice == "raw":
        conf["schemeId"] = None
    elif choice == "explicit":
        conf["schemeId"] = scheme_id
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=h, json=conf)
    assert pv.status_code == 200, pv.text
    p = pv.json()
    assert p.get("crossEnvSwap") is None, p.get("crossEnvSwap")
    r = await client.post(
        f"/api/integration/tasks/{tid}/subscribe",
        headers=h, json={"confirmation": conf,
                         "expectedFingerprint": p["fingerprint"]})
    assert r.status_code == 200, r.text


def _capture_loaded(monkeypatch: pytest.MonkeyPatch) -> list:
    """记下装载段实际取用的 (注入标签, 账户)。"""
    from app.services import run_prepare as _rp

    loaded: list = []
    orig = _rp.prepare_exec

    async def _capture(*a, **kw):
        prep = await orig(*a, **kw)
        loaded.extend((r.alias, r.username) for r in prep.resolved_auths)
        return prep

    monkeypatch.setattr(_rp, "prepare_exec", _capture)   # 集成链调用时才按名导入
    return loaded


def _tok(plain: str) -> dict:
    return {"Authorization": f"Bearer {plain}"}


# ── ① 运行期复核 #6 ────────────────────────────────────────────────

async def test_dispatch_pauses_when_the_swap_leaves_the_token_scope(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """令牌范围里只有声明条目 A 的账户,订阅绑定的执行配置把 A 换成 B:
    装载的是 B 的账户 —— 复核 #6 必须按 B 比,暂停 resource_not_allowed、
    点名 B,不装载。修复前:按声明名比(通过),照常执行、装载的是 B。"""
    sc = await _token_swap_scene(client, plate_mock, "tsd1")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    assert loaded == [], loaded
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "paused", (sub.state, sub.last_error)
    assert sub.paused_reason == "resource_not_allowed"
    assert _B in (sub.last_error or "")


async def test_dispatch_runs_when_the_swapped_target_is_in_scope(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """对照:B 的账户也在令牌范围里 —— 照常跑完,装载的是 B(不误拦)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsd2",
                                 in_scope=(_A, _B))
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert loaded == [(_A, "tsd2-b")], loaded


async def test_dispatch_keeps_the_project_credential_rule(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """对照(既有规则,这次只折换算表、不动它):个人令牌 + 订阅用项目凭证
    —— 账户取自项目池,复核 #6 不比凭证集。换用后的条目照常放行。"""
    sc = await _token_swap_scene(client, plate_mock, "tsd3")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"], source="project")
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    assert sub.state == "idle", sub.last_error
    assert loaded == [(_A, "tsd3-b")], loaded


async def _run_with_broken_binding(client, pm, monkeypatch, tag: str, *,
                                   in_scope: tuple[str, ...],
                                   break_cfg=False, break_swap=False):
    """订阅照常确认,派发时让生效执行上下文解析失败(配置行用不了 /
    换用目标失效;解析入口 integration_context.resolve_effective_context
    按模块属性取,打在这里即可 —— 台账 §3.159 起派发、令牌页、保存闸
    共用这一份)。返回 (订阅行, 装载记录)。"""
    from app.services import exec_config as _ec
    from app.services import integration_context as _ic
    from app.services.service_aliases import BindingAliasInvalid

    sc = await _token_swap_scene(client, pm, tag, in_scope=in_scope)
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    loaded = _capture_loaded(monkeypatch)
    with monkeypatch.context() as m:
        if break_cfg:
            async def _gone(*a, **kw):
                raise _ec.ExecConfigNotFound(0)
            m.setattr(_ic, "resolve_effective_context", _gone)
        if break_swap:
            async def _invalid(*a, **kw):
                raise BindingAliasInvalid(
                    "binding_alias_invalid", "条目已不存在",
                    service=_A, alias=_B)
            m.setattr(_ic, "resolve_effective_context", _invalid)
        await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    return await _inst(sc["tid"], sc["uid"]), loaded


async def test_scope_is_reported_first_when_the_declared_identity_is_out_of_scope_too(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """多错并存时的首错(一):声明条目 A 也不在范围 + 配置行不可用 ——
    复核 #6 在配置闸之前,仍是 resource_not_allowed(换用表解析不了,
    按声明名比,A 缺)。"""
    sub, loaded = await _run_with_broken_binding(
        client, plate_mock, monkeypatch, "tsd4a", in_scope=(), break_cfg=True)
    assert (sub.state, sub.paused_reason) == ("paused", "resource_not_allowed"), (
        sub.state, sub.paused_reason, sub.last_error)
    assert loaded == []


async def test_config_gate_keeps_its_place_when_the_declared_identity_is_in_scope(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """多错并存时的首错(二):A 在范围、B 不在 + 配置行不可用 —— 复核 #6
    不因「折不了」抢报,仍是配置闸的 precheck_config,位置与文案不变。"""
    sub, loaded = await _run_with_broken_binding(
        client, plate_mock, monkeypatch, "tsd4b", in_scope=(_A,), break_cfg=True)
    assert (sub.state, sub.paused_reason) == ("paused", "precheck_config"), (
        sub.state, sub.paused_reason, sub.last_error)
    assert "执行配置不可用" in (sub.last_error or "")
    assert loaded == []


async def test_swap_gate_keeps_its_place_when_the_swap_target_is_stale(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """多错并存时的首错(三):A 在范围、B 不在 + 换用目标失效 —— 仍是
    换用闸的 precheck_config(「换用已失效」),位置与文案不变。"""
    sub, loaded = await _run_with_broken_binding(
        client, plate_mock, monkeypatch, "tsd4c", in_scope=(_A,),
        break_swap=True)
    assert (sub.state, sub.paused_reason) == ("paused", "precheck_config"), (
        sub.state, sub.paused_reason, sub.last_error)
    assert "换用已失效" in (sub.last_error or "")
    assert loaded == []


# ── ② 令牌页逐任务预检 ─────────────────────────────────────────────

async def _token_page(client, sc: dict, *, scope: tuple[str, ...]) -> dict:
    """令牌页三处结论:详情里该任务的一条、列表计数、按给定范围试算的
    不满足清单。"""
    r = await client.get(f"/api/access-tokens/{sc['tok']}", headers=sc["h"])
    assert r.status_code == 200, r.text
    task = next(t for t in r.json()["tasks"] if t["id"] == sc["tid"])
    r = await client.get("/api/access-tokens", headers=sc["h"])
    assert r.status_code == 200, r.text
    mine = next(t for t in r.json()["items"] if t["id"] == sc["tok"])
    body = {"aliases": [_A], "authIds": [sc["acc"][a] for a in scope]}
    r = await client.put(f"/api/access-tokens/{sc['tok']}/scope",
                         headers=sc["h"], params={"dryRun": "1"}, json=body)
    assert r.status_code == 200, r.text
    return {"task": task, "counts": mine["taskCounts"],
            "unsatisfied": r.json()["unsatisfied"]}


async def test_token_page_reports_the_swapped_target(
        client, plate_mock: PlateMock):  # noqa: F811
    """详情、列表计数、PUT 范围试算三处都按换用后的条目判:修复前页面
    说「满足」(按声明名比),而派发按 B 暂停。"""
    sc = await _token_swap_scene(client, plate_mock, "tsp1")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is False
    assert page["task"]["missing"] == [_MISSING_B]
    assert _B in page["task"]["hint"]
    assert page["counts"] == {"total": 1, "unsatisfied": 1}
    assert len(page["unsatisfied"]) == 1 and page["unsatisfied"][0]["id"] == sc["tid"]
    assert page["unsatisfied"][0]["missing"] == [_MISSING_B]


async def test_token_page_passes_when_the_swapped_target_is_in_scope(
        client, plate_mock: PlateMock):  # noqa: F811
    """对照:B 的账户也在范围里 —— 页面判满足(与派发一致:照常跑)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsp2",
                                 in_scope=(_A, _B))
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    page = await _token_page(client, sc, scope=(_A, _B))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}
    assert page["unsatisfied"] == []


async def test_token_page_follows_the_project_credential_rule(
        client, plate_mock: PlateMock):  # noqa: F811
    """对照:个人令牌 + 订阅用项目凭证 —— 派发不比凭证集(上文的对照
    用例),页面同样不比:换用后的 B 不在范围也判满足,不误报。"""
    sc = await _token_swap_scene(client, plate_mock, "tsp3")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"], source="project")
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}
    assert page["unsatisfied"] == []


async def test_token_page_has_nothing_to_fold_without_an_exec_config_binding(
        client, plate_mock: PlateMock):  # noqa: F811
    """注册方自己的订阅(重新确认过、用个人凭证)没有绑定执行配置 →
    没有换算表可折,按声明名比:A 在范围即满足。钉住折的范围:只折
    订阅绑定了的执行配置的换用。(不重新确认的话,在的是创建面播种的
    那条 —— 普通项目模板缺省项目凭证,个人令牌不比凭证集,断言就不
    落在「不折」上了。)"""
    sc = await _token_swap_scene(client, plate_mock, "tsp4")
    await _subscribe(client, sc["h"], sc["tid"], None)
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True
    assert page["counts"] == {"total": 1, "unsatisfied": 0}
    assert page["unsatisfied"] == []


async def test_token_page_folds_only_the_registrants_own_subscription(
        client, plate_mock: PlateMock):  # noqa: F811
    """令牌的结论只看注册方自己的订阅(§3.3:#1–#4/#6 的作用域):项目里
    另一位成员的订阅绑了换用,注册方自己的订阅没绑 —— 那不是这张令牌的
    实例,不折进来,页面照常判满足。这位成员比注册方先注册(id 更小):
    查询若丢了持有人条件,无论按索引序还是按写入序,取到的第一行都是
    成员那条。"""
    sc = await _token_swap_scene(client, plate_mock, "tsp6", member_first=True)
    member = await register_and_login(client, "ts_tsp6_m", "pw123456")
    cfg = (await client.post("/api/exec-configs", headers=member, json={
        "name": "换uat", "systems": [{"service": "jira-svc",
                                      "aliases": [_A, _B],
                                      "bindings": {_A: _B}}]})).json()
    assert cfg.get("id"), cfg
    await _subscribe(client, member, sc["tid"], cfg["id"])
    await _subscribe(client, sc["h"], sc["tid"], None)
    from app.models import IntegrationTask
    from app.services import access_token as at_svc

    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, sc["tid"])
        own = await at_svc.registrant_subscription(s, tpl)
        assert own is not None and own.holder_id == sc["uid"]
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}


async def test_token_page_defers_to_dispatch_when_the_swap_target_is_stale(
        client, plate_mock: PlateMock):  # noqa: F811
    """换用目标在确认之后失效(被删;引用计数管不到执行配置的 JSON):
    换算表算不出来 —— 页面不抢报(那是派发段的 precheck_config,已有用例
    钉),也不按一张算不出来的换用表误判,退回按声明名比。配置行不可用
    (丢了项目 use 面)同理,走同一个兜底;被订阅绑定的配置行有外键保护
    删不掉,那一种状态在派发段用桩钉(见上文首错三条)。"""
    from sqlalchemy import delete as sa_delete

    sc = await _token_swap_scene(client, plate_mock, "tsp5")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ServiceIdentity).where(
            ServiceIdentity.alias_name == _B))
        await s.commit()
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}


async def test_token_page_defers_to_dispatch_when_the_bound_config_is_unavailable(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """绑定的配置行对持有人不再可用(丢了项目的执行面):同一条兜底 ——
    页面不抢报(派发段暂停 precheck_config)、按声明名比。这种状态造不
    出来(被绑定的配置行删不掉),上下文解析打桩。"""
    from app.services import exec_config as _ec
    from app.services import integration_context as _ic

    sc = await _token_swap_scene(client, plate_mock, "tsp7")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])

    async def _gone(*a, **kw):
        raise _ec.ExecConfigNotFound(0)

    with monkeypatch.context() as m:
        m.setattr(_ic, "resolve_effective_context", _gone)
        page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}


# ── ③ 保存面范围闸(令牌 PATCH 换方案)────────────────────────────────

async def test_save_gate_folds_the_live_subscription_binding(
        client, plate_mock: PlateMock):  # noqa: F811
    """令牌 PATCH 换方案:注册方自己的订阅当前绑定的执行配置把 A 换成
    B,B 不在范围 → 422 resource_not_allowed、点名 B。修复前只按声明名
    比,放行(200),而派发按 B 暂停。"""
    sc = await _token_swap_scene(client, plate_mock, "tss1")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    r = await client.patch(f"/api/integration/tasks/{sc['tid']}",
                           headers=_tok(sc["plain"]), json={"schemeId": ""})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "resource_not_allowed"
    assert _MISSING_B in detail["missing"]


async def test_save_gate_passes_when_the_swapped_target_is_in_scope(
        client, plate_mock: PlateMock):  # noqa: F811
    """对照:B 的账户也在范围里 → 200。"""
    sc = await _token_swap_scene(client, plate_mock, "tss2",
                                 in_scope=(_A, _B))
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"])
    r = await client.patch(f"/api/integration/tasks/{sc['tid']}",
                           headers=_tok(sc["plain"]), json={"schemeId": ""})
    assert r.status_code == 200, r.text


async def test_save_gate_follows_the_project_credential_rule(
        client, plate_mock: PlateMock):  # noqa: F811
    """对照:个人令牌 + 订阅用项目凭证 —— 与派发同口径,不比凭证集,
    200(不因折了换用表而误拦)。"""
    sc = await _token_swap_scene(client, plate_mock, "tss3")
    await _subscribe(client, sc["h"], sc["tid"], sc["cfg"], source="project")
    r = await client.patch(f"/api/integration/tasks/{sc['tid']}",
                           headers=_tok(sc["plain"]), json={"schemeId": ""})
    assert r.status_code == 200, r.text


async def test_save_gate_has_nothing_to_fold_without_an_exec_config_binding(
        client, plate_mock: PlateMock):  # noqa: F811
    """注册方自己的订阅(重新确认过、用个人凭证)没有绑定执行配置 →
    保存闸没有换算表可折,按声明名比:A 在范围即 200。"""
    sc = await _token_swap_scene(client, plate_mock, "tss4")
    await _subscribe(client, sc["h"], sc["tid"], None)
    r = await client.patch(f"/api/integration/tasks/{sc['tid']}",
                           headers=_tok(sc["plain"]), json={"schemeId": ""})
    assert r.status_code == 200, r.text
