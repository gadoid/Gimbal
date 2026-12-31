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

保存闸判的对象是「将生效的方案」(2026-12-19;台账 §3.121;第十四份评审
P2-02):PATCH 带 ``schemeId: null`` 与不带同义(写入面如此,空串才是
清除)—— 此前范围闸按「字段出现」判,把 null 当成清除后回落默认方案去
比,默认方案带范围外条目时一次只改名的请求也被拒。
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


async def _put_default_scheme(client, h: dict, sid: str) -> str:
    """改场景的默认方案(PUT 整包;批 2 起不收绑定字段);返回方案 id。"""
    rows = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                             headers=h)).json()
    default = next(r for r in rows if r["isDefault"])
    r = await client.put(
        f"/api/scenarios/{sid}/run-schemes/{default['schemeId']}", headers=h,
        json={"name": default["name"],
              "dataSetSelection": [], "injectionEntryIds": [],
              "options": _OPTIONS})
    assert r.status_code == 200, r.text
    return default["schemeId"]


async def _new_scheme(client, h: dict, sid: str, name: str) -> str:
    """新建非默认方案(批 2 起不收绑定字段)。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json={"name": name, "isDefault": False,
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

async def test_scheme_binding_faces_retired(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """批 2(0086):方案不再绑组合 / serviceBindings —— 令牌页 / 注册闸 /
    保存闸 / 派发的范围判定不再有「方案合并绑定」这一维;判定只剩模板
    定义与生效配置(执行配置行)。默认方案不整稿绑定,页面按模板比。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc1", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"])
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,))
    # 模板引用 A(在范围里)→ 页面满足、派发装载 A
    assert both["page"] == both["dispatch"] == "in", both
    assert both["loaded"] == [(_A, "tsc1-a")], both["loaded"]
    assert both["task"]["missing"] == [] and both["unsatisfied"] == []


# ── ② raw 订阅:派发无方案 ────────────────────────────────────────

async def test_raw_subscription_is_judged_without_the_default_scheme(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """订阅选的是 raw(无方案)—— 派发不带任何方案绑定(批 2 起方案本就
    无绑定),装载的是 A 的账户,范围内;令牌页同样判满足。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc5", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"])
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,),
                             choice="raw")
    assert both["dispatch"] == "in", both
    assert both["loaded"] == [(_A, "tsc5-a")], both["loaded"]
    assert both["page"] == "in", both["task"]
    assert both["task"]["missing"] == [] and both["unsatisfied"] == []


# ── ③ 显式方案:订阅选的与模板的不是同一个 ───────────────────────

async def test_explicit_subscription_scheme_is_the_one_judged(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """批 2 改口径:订阅显式选了另一个方案(方案不持绑定)—— 派发与
    页面都按模板定义装载 A(范围内)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc6", extra=(_C,))
    z = await _new_scheme(client, sc["h"], sc["sid"], "显式选的方案")
    both = await _both_sides(client, monkeypatch, sc, scope=(_A,),
                             choice="explicit", scheme_id=z)
    assert both["dispatch"] == "in", both
    assert both["loaded"] == [(_A, "tsc6-a")], both["loaded"]
    assert both["page"] == "in", both["task"]
    assert both["task"]["missing"] == []


# ── 播种的订阅与退订之后 ─────────────────────────────────────────

async def test_seeded_subscription_is_judged_with_its_credential_source(
        client, plate_mock: PlateMock):  # noqa: F811
    """创建面会给属主播种一条确认订阅(按模板建议值;普通项目模板缺省
    项目凭证)—— 页面跟的就是这一条:默认方案绑了范围外的组合条目,但
    订阅用项目凭证、个人令牌不比凭证集,页面判满足(与派发同规则,见
    ``test_token_scope_subscription_swap`` 的项目凭证对照用例)。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc8", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"])
    page = await _token_page(client, sc, scope=(_A,))
    assert page["task"]["satisfied"] is True and page["task"]["missing"] == []
    assert page["counts"] == {"total": 1, "unsatisfied": 0}


async def test_after_unsubscribing_the_page_follows_the_template_scheme(
        client, plate_mock: PlateMock):  # noqa: F811
    """退订之后没有订阅行,没有「订阅实际选择的方案」可跟 —— 页面按
    模板的方案比(新订阅确认时的建议),同样合并账户组合;没有订阅,
    也就没有「项目凭证不比凭证集」那条规则。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc7", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"])
    r = await client.delete(f"/api/integration/tasks/{sc['tid']}/subscription",
                            headers=sc["h"])
    assert r.status_code == 204, r.text
    async with db_module.SessionLocal() as s:
        from app.models import IntegrationTask
        from app.services import access_token as at_svc

        assert await at_svc.registrant_subscription(
            s, await s.get(IntegrationTask, sc["tid"])) is None
    page = await _token_page(client, sc, scope=(_A,))
    # 批 2:模板引用 A(范围内)→ 无订阅行也判满足
    assert page["task"]["satisfied"] is True
    assert page["task"]["missing"] == []


# ── 保存闸判的对象:将生效的方案(第十四份评审 P2-02)───────────

async def test_save_gate_judges_only_the_scheme_that_will_take_effect(
        client, plate_mock: PlateMock):  # noqa: F811
    """PATCH 带 ``schemeId: null`` = 不改方案(空串才是清除);批 2 起
    方案不持绑定,范围闸只按模板定义比 —— null / 清除 / 切换都是模板
    引用的 A(范围内)→ 200。"""
    sc = await _token_swap_scene(client, plate_mock, "tsc9", extra=(_C,))
    await _put_default_scheme(client, sc["h"], sc["sid"])
    await _subscribe(client, sc["h"], sc["tid"], None)
    url = f"/api/integration/tasks/{sc['tid']}"
    r = await client.patch(url, headers=_tok(sc["plain"]), json={"name": "只改名"})
    assert r.status_code == 200, r.text
    assert r.json()["schemeId"] is None
    r = await client.patch(url, headers=_tok(sc["plain"]),
                           json={"name": "带 null 改名", "schemeId": None})
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["schemeId"]) == ("带 null 改名", None)
    # 清除:回落默认方案(无绑定)→ 模板比 → 200
    r = await client.patch(url, headers=_tok(sc["plain"]),
                           json={"schemeId": ""})
    assert r.status_code == 200, r.text
    z = await _new_scheme(client, sc["h"], sc["sid"], "显式选的方案")
    r = await client.patch(url, headers=_tok(sc["plain"]), json={"schemeId": z})
    assert r.status_code == 200, r.text
    assert r.json()["schemeId"] == z
    r = await client.patch(url, headers=_tok(sc["plain"]),
                           json={"name": "再改名", "schemeId": None})
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["schemeId"]) == ("再改名", z)
