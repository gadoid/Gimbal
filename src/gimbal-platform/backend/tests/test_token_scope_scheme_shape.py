"""令牌页 / 注册闸 / 保存闸取方案形态与派发同源(2026-12-19;台账 §3.120;
第十三份外部评审 P1-01 / P1-02)。

§3.119 把集成链三个面的令牌范围改成按最终身份比,但「原始绑定」仍由各
入口自己准备:令牌页与保存闸读方案行的原始载荷、令牌页按模板的
``scheme_id`` 取方案;派发读 ``_exec_shape_of_scheme``(合并账户组合后的
绑定)、按订阅行固化的方案选择取方案(raw 无方案)。三处差异,每处都有
两边结论相反的用例:

* **账户组合提供的身份**(方案绑了组合、自己没有显式 ``serviceBindings``):
  派发装载的是组合里的条目,令牌页 / 注册闸 / 保存闸看不到它 —— 页面说
  「满足」,派发暂停;
* **raw 订阅**:派发无方案,令牌页却按默认方案比 —— 误报;
* **显式方案**:订阅选的方案与模板的 ``scheme_id`` 不同,令牌页跟的是模板
  的那个。

每个情形同时取令牌页的结论与实际派发的结论,断言两边一致。布景复用
``test_token_scope_subscription_swap``(布景说明见那里)。
"""
from __future__ import annotations

from app.core import db as db_module

from .test_integration_consent_fixes import _inst
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)
from .test_token_scope_subscription_swap import (
    _A,
    _capture_loaded,
    _manual_run,
    _subscribe,
    _tok,
    _token_page,
    _token_swap_scene,
)

#: 组合 / 显式绑定提供的第三个条目,同基础服务 jira-svc
_C = "jira-maker"
_OPTIONS = {"step_from": None, "step_to": None, "n_runs": 1, "parallel": 1,
            "subscribe": None}


def _missing(alias: str) -> dict:
    return {"kind": "auth", "name": alias, "deleted": False}


async def _combo(client, sc: dict, tag: str, alias: str) -> int:
    """场景所在项目里的账户组合:一条条目(jira-svc → alias)。组合与方案
    的父场景须同项目(§5.1 硬同区),所以建在场景的项目下。"""
    r = await client.post(f"/api/projects/{sc['pid']}/account-combos",
                          headers=sc["h"], json={
                              "name": f"组合-{tag}",
                              "entries": [{"service": "jira-svc",
                                           "alias": alias}]})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _put_default_scheme(client, h: dict, sid: str, *, combo_id=None,
                              bindings=None) -> str:
    """改场景的默认方案(PUT 整包):绑组合 / 设显式绑定;返回方案 id。"""
    rows = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                             headers=h)).json()
    default = next(r for r in rows if r["isDefault"])
    r = await client.put(
        f"/api/scenarios/{sid}/run-schemes/{default['schemeId']}", headers=h,
        json={"name": default["name"],
              **({"accountComboId": combo_id} if combo_id is not None else {}),
              "dataSetSelection": [], "injectionEntryIds": [],
              "serviceBindings": bindings or {}, "options": _OPTIONS})
    assert r.status_code == 200, r.text
    return default["schemeId"]


async def _new_scheme(client, h: dict, sid: str, name: str,
                      bindings: dict) -> str:
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json={"name": name, "isDefault": False,
                                "serviceBindings": bindings,
                                "dataSetSelection": [], "injectionEntryIds": [],
                                "options": _OPTIONS})
    assert r.status_code == 201, r.text
    return r.json()["schemeId"]


async def _both_sides(client, monkeypatch, sc: dict, *, scope: tuple[str, ...],
                      choice: str = "default", scheme_id=None) -> dict:
    """属主确认订阅后,先取令牌页的结论,再实际派发一次取派发的结论。
    两个结论都归成「范围内 / 范围外」:页面看 satisfied,派发看是否暂停在
    resource_not_allowed(其余暂停原因不是范围问题,直接断言出来)。"""
    await _subscribe(client, sc["h"], sc["tid"], None, choice=choice,
                     scheme_id=scheme_id)
    page = await _token_page(client, sc, scope=scope)
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, sc["h"], sc["tid"], monkeypatch)
    sub = await _inst(sc["tid"], sc["uid"])
    if sub.state == "paused":
        assert sub.paused_reason == "resource_not_allowed", (
            sub.paused_reason, sub.last_error)
        dispatch = "out"
    else:
        assert sub.state == "idle", (sub.state, sub.last_error)
        dispatch = "in"
    return {"page": "in" if page["task"]["satisfied"] else "out",
            "dispatch": dispatch, "task": page["task"], "counts": page["counts"],
            "unsatisfied": page["unsatisfied"], "loaded": loaded,
            "error": sub.last_error or ""}


# ── ① 账户组合提供的身份 ──────────────────────────────────────────

async def test_combo_identity_out_of_scope_is_reported_on_both_sides(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """默认方案绑了组合(jira-svc → jira-maker)、没有显式绑定;令牌范围里
    只有 A 的账户。派发装载的是 jira-maker 的账户 —— 范围外;令牌页必须
    同样判不满足、点名 jira-maker。修复前页面读方案的原始绑定(空),
    只比 A,判「满足」。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc1", extra=(_C,))
    combo_id = await _combo(client, sc, "tsc1", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,))
    assert both["dispatch"] == "out", both
    assert _C in both["error"] and both["loaded"] == []
    assert both["page"] == "out", both["task"]
    assert both["task"]["missing"] == [_missing(_C)]
    assert both["counts"] == {"total": 1, "unsatisfied": 1}
    assert both["unsatisfied"][0]["missing"] == [_missing(_C)]


async def test_combo_identity_in_scope_passes_on_both_sides(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """对照:jira-maker 的账户也在令牌范围里 —— 页面满足,派发照常跑完,
    装载的是组合里的条目(注入标签是方案绑定后的生效条目名)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc2", extra=(_C,),
                                 in_scope=(_A, _C))
    combo_id = await _combo(client, sc, "tsc2", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    both = await _both_sides(client, monkeypatch, sc, scope=(_A, _C))
    assert both["page"] == both["dispatch"] == "in", both
    assert both["loaded"] == [(_C, "tsc2-maker")], both["loaded"]
    assert both["task"]["missing"] == [] and both["unsatisfied"] == []


async def test_registration_gate_sees_combo_identities(
        client, plate_mock: PlateMock):  # noqa: F811
    """注册闸(令牌注册模板)同样按合并后的绑定比:方案绑的组合里有范围
    外的条目 → 422 resource_not_allowed。修复前读原始绑定(空),201。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc3", extra=(_C,))
    combo_id = await _combo(client, sc, "tsc3", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    r = await client.post("/api/integration/tasks", headers=_tok(sc["plain"]),
                          json={"name": "再注册一个", "scenarioId": sc["sid"],
                                "projectId": sc["pid"], "identityMode": "personal",
                                "triggerCron": "0 3 * * *"})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "resource_not_allowed"
    assert _missing(_C) in detail["missing"]


async def test_save_gate_sees_combo_identities(
        client, plate_mock: PlateMock):  # noqa: F811
    """保存闸(令牌 PATCH 换方案)同样按合并后的绑定比:422、点名组合里的
    条目。修复前读原始绑定(空),200。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc4", extra=(_C,))
    combo_id = await _combo(client, sc, "tsc4", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    await _subscribe(client, sc["h"], sc["tid"], None)
    r = await client.patch(f"/api/integration/tasks/{sc['tid']}",
                           headers=_tok(sc["plain"]), json={"schemeId": ""})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "resource_not_allowed"
    assert _missing(_C) in detail["missing"]


# ── ② raw 订阅:派发无方案 ────────────────────────────────────────

async def test_raw_subscription_is_judged_without_the_default_scheme(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """默认方案显式绑了范围外的条目 jira-maker,注册方自己的订阅选的是
    raw(无方案)—— 派发不带任何方案绑定,装载的是 A 的账户,范围内;令牌页
    必须同样判满足。修复前页面按模板的方案(默认方案)比,误报不满足。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc5", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"],
                              bindings={_A: {"alias": _C}})
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,),
                             choice="raw")
    assert both["dispatch"] == "in", both
    assert both["loaded"] == [(_A, "tsc5-a")], both["loaded"]
    assert both["page"] == "in", both["task"]
    assert both["task"]["missing"] == [] and both["unsatisfied"] == []


# ── ③ 显式方案:订阅选的与模板的不是同一个 ───────────────────────

async def test_explicit_subscription_scheme_is_the_one_judged(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """默认方案不带绑定;订阅显式选了另一个方案(绑了范围外的条目
    jira-maker)—— 派发装载的是 jira-maker 的账户,范围外;令牌页必须跟
    订阅实际选择的方案走。修复前页面按模板的方案(默认方案)比,判满足。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc6", extra=(_C,))
    z = await _new_scheme(client, sc["h"], sc["sid"], "绑 maker",
                          {_A: {"alias": _C}})
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,),
                             choice="explicit", scheme_id=z)
    assert both["dispatch"] == "out", both
    assert _C in both["error"] and both["loaded"] == []
    assert both["page"] == "out", both["task"]
    assert both["task"]["missing"] == [_missing(_C)]


# ── 播种的订阅与退订之后 ─────────────────────────────────────────

async def test_seeded_subscription_is_judged_with_its_credential_source(
        client, plate_mock: PlateMock):  # noqa: F811
    """创建面会给属主播种一条确认订阅(按模板建议值;普通项目模板缺省
    项目凭证)—— 页面跟的就是这一条:默认方案绑了范围外的组合条目,但
    订阅用项目凭证、个人令牌不比凭证集,页面判满足(与派发同规则,见
    ``test_token_scope_subscription_swap`` 的项目凭证对照用例)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc8", extra=(_C,))
    combo_id = await _combo(client, sc, "tsc8", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}


async def test_after_unsubscribing_the_page_follows_the_template_scheme(
        client, plate_mock: PlateMock):  # noqa: F811
    """退订之后没有订阅行,没有「订阅实际选择的方案」可跟 —— 页面按
    模板的方案比(新订阅确认时的建议),同样合并账户组合;没有订阅,
    也就没有「项目凭证不比凭证集」那条规则。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc7", extra=(_C,))
    combo_id = await _combo(client, sc, "tsc7", _C)
    await _put_default_scheme(client, sc["h"], sc["sid"], combo_id=combo_id)
    r = await client.delete(f"/api/integration/tasks/{sc['tid']}/subscription",
                            headers=sc["h"])
    assert r.status_code == 204, r.text
    async with db_module.SessionLocal() as s:
        from app.models import IntegrationTask
        from app.services import access_token as at_svc

        assert await at_svc.registrant_subscription(
            s, await s.get(IntegrationTask, sc["tid"])) is None
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is False
    assert page["task"]["missing"] == [_missing(_C)]
