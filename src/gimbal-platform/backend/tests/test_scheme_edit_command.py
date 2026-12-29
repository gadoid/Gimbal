"""新编辑命令与兼容分类(改造计划 S10「新旧方案编辑」的后端一片;台账 §3.194)。

整稿 PUT 的隐患:界面隐藏绑定字段后照旧整稿提交,旧绑定就被清掉。S10 后端
先行,两件事:

* **兼容分类** —— 方案读面每次按行上**实际存储的值**重新识别:``new``
  (无固定配置 / 直绑组合 / 服务绑定,且 ``ready``)或 ``compat``(带
  ``compatReasons``:pin / combo / bindings / blocked)。不落库、不重写数据;
  旧客户端写回绑定,下一次读取就是 compat,清掉又回 new。
* **新编辑命令** ``PATCH …/run-schemes/{scheme_id}`` —— 只收白名单字段
  (名称、数据行选择、断言注入、运行选项),必带 ``expectedSchemeUid`` +
  ``expectedRevision``;绑定三字段与别的字段 422 点名、不落库;只改给到的
  字段,旧绑定(三类及混合形态)原值保留,修订 +1,审计行来源 ``edit``
  (严格同事务);默认方案的数据限制不变 —— 想给默认方案塞名称 / 数据 /
  注入就 422 点名,不悄悄丢。

旧整稿 PUT 的语义不变(既有用例钉着);访问日志对账把 PATCH 归到 ``edit``
(与整稿 PUT 分开数)。界面一侧在 S11。
"""
from __future__ import annotations

from unittest.mock import ANY

import pytest
from app.services import scheme_store, scheme_write_audit

from .helpers import register_and_login
from .test_access_tokens import _user_id
from .test_precheck_dispatch_consistency import SVC, _config, _t21_pair
from .test_scheme_exec_config_pin import _body, _scheme_row
from .test_scheme_write_audit import _audit_rows, _blocked_scheme, _combo_id, _timeline

_FLAGS_ALL = ("pin", "combo", "bindings")
_DS = [{"datasetId": "ds-1", "rowIndexes": [0, 2]}]
_OPTS = {"step_from": None, "step_to": None, "n_runs": 3, "parallel": 2,
         "subscribe": None}


def _url(sid: str, scheme_id: str) -> str:
    return f"/api/scenarios/{sid}/run-schemes/{scheme_id}"


def _ev(scheme: dict, revision: int | None = None) -> dict:
    return {"expectedSchemeUid": scheme["schemeUid"],
            "expectedRevision": scheme["revision"] if revision is None
            else revision}


async def _bound_scheme(client, h, sid: str, name: str, *, cfg: int,
                        combo: int) -> dict:
    """带齐三类绑定的方案(混合形态)。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body(name, execConfigId=cfg,
                                     accountComboId=combo,
                                     serviceBindings={SVC: {"alias": "t21-a"}}))
    assert r.status_code == 201, r.text
    return r.json()


async def _listed(client, h, sid: str) -> dict[str, dict]:
    lst = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                            headers=h)).json()
    return {x["schemeId"]: x for x in lst}


# ── 兼容分类 ────────────────────────────────────────────────────


async def test_read_face_classifies_schemes_by_stored_bindings(client):
    """读面每次按存储值重新识别:无绑定且就绪 = new;带绑定 / 待修复 = compat
    并点名原因;清掉绑定下一次读取就回 new(不落库、不重写)。"""
    h, sid, default = await _t21_pair(client, "s10_kind", "sc-s10-kind")
    uid = await _user_id("s10_kind")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    combo = await _combo_id(client, h, uid, "分类组合")
    mixed = await _bound_scheme(client, h, sid, "混合", cfg=cfg, combo=combo)
    assert mixed["compatKind"] == "compat"
    assert mixed["compatReasons"] == ["pin", "combo", "bindings"]

    by_id = await _listed(client, h, sid)
    assert by_id[default]["compatKind"] == "new"
    assert by_id[default]["compatReasons"] == []
    assert by_id[mixed["schemeId"]]["compatReasons"] == list(_FLAGS_ALL)

    url = _url(sid, mixed["schemeId"])
    # 旧客户端整稿 PUT 写回:只剩组合 → 只点名 combo;全清 → 回 new
    r = await client.put(url, headers=h, json=_body("混合", accountComboId=combo))
    assert r.status_code == 200, r.text
    assert (r.json()["compatKind"], r.json()["compatReasons"]) == ("compat", ["combo"])
    r = await client.put(url, headers=h, json=_body("混合", accountComboId=None))
    assert r.status_code == 200, r.text
    assert (r.json()["compatKind"], r.json()["compatReasons"]) == ("new", [])

    # 待修复:即便三类绑定都空,也是 compat(先修复,不进新界面)
    blocked = await _blocked_scheme(client, h, uid, sid, "待修")
    by_id = await _listed(client, h, sid)
    assert by_id[blocked]["compatKind"] == "compat"
    assert by_id[blocked]["compatReasons"] == ["blocked"]


# ── 新编辑命令 ──────────────────────────────────────────────────


async def test_edit_changes_only_given_fields_and_keeps_bindings(client):
    """混合形态方案:改名、改数据行、改注入、改选项一次提交;绑定三类原值
    保留、分类不变;再只改选项,别的字段不动;每次修订 +1、审计来源 edit
    且前后标记相同(绑定没动也是一次成功写入)。"""
    h, sid, _default = await _t21_pair(client, "s10_edit", "sc-s10-edit")
    uid = await _user_id("s10_edit")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    combo = await _combo_id(client, h, uid, "编辑组合")
    made = await _bound_scheme(client, h, sid, "原名", cfg=cfg, combo=combo)
    baseline = _timeline(await _audit_rows())
    url = _url(sid, made["schemeId"])

    r = await client.patch(url, headers=h, json={
        **_ev(made), "name": "改名", "dataSetSelection": _DS,
        "injectionEntryIds": ["inj-1"], "options": _OPTS})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["name"] == "改名"
    assert out["dataSetSelection"] == _DS
    assert out["injectionEntryIds"] == ["inj-1"]
    assert out["options"] == _OPTS
    assert out["execConfigId"] == cfg and out["accountComboId"] == combo
    assert out["serviceBindings"] == {SVC: {"alias": "t21-a"}}
    assert out["revision"] == made["revision"] + 1
    assert out["compatKind"] == "compat"
    assert out["compatReasons"] == list(_FLAGS_ALL)

    r = await client.patch(url, headers=h, json={
        **_ev(out), "options": {**_OPTS, "n_runs": 5}})
    assert r.status_code == 200, r.text
    again = r.json()
    assert again["name"] == "改名"            # 没给的字段不动
    assert again["dataSetSelection"] == _DS and again["injectionEntryIds"] == ["inj-1"]
    assert again["options"]["n_runs"] == 5 and again["options"]["parallel"] == 2
    assert again["revision"] == out["revision"] + 1

    rows = (await _audit_rows())[len(baseline):]
    assert _timeline(rows) == [("scheme.update", "edit")] * 2
    for x in rows:
        assert x.detail["before"] == x.detail["after"] == {
            "hasPin": True, "hasCombo": True, "hasBindings": True}
        assert x.resource_id == made["schemeId"]

    # 库里确实没动:三处绑定与读面一致
    row = await _scheme_row(sid, made["schemeId"])
    assert (row.exec_config_id, row.account_combo_id) == (cfg, combo)
    assert row.payload["serviceBindings"] == {SVC: {"alias": "t21-a"}}


async def test_edit_refuses_binding_fields_and_unknown_fields(client):
    """绑定三字段(即使与现值相同)→ 422 点名字段;别的没开放的字段同样 422
    点名;修订不动、不落审计。"""
    h, sid, _default = await _t21_pair(client, "s10_refuse", "sc-s10-refuse")
    uid = await _user_id("s10_refuse")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    combo = await _combo_id(client, h, uid, "拒绝组合")
    made = await _bound_scheme(client, h, sid, "原样", cfg=cfg, combo=combo)
    baseline = _timeline(await _audit_rows())
    url = _url(sid, made["schemeId"])

    for field, value in (("execConfigId", cfg), ("execConfigId", None),
                         ("accountComboId", combo), ("accountComboId", None),
                         ("serviceBindings", {}), ("serviceBindings", {"x": {"alias": "y"}})):
        r = await client.patch(url, headers=h, json={
            **_ev(made), "name": "不该生效", field: value})
        assert r.status_code == 422, (field, r.text)
        assert r.json()["detail"]["code"] == "scheme_edit_binding_forbidden"
        assert r.json()["detail"]["fields"] == [field]
    for field in ("isDefault", "environmentId", "dataSetIds"):
        r = await client.patch(url, headers=h, json={**_ev(made), field: True})
        assert r.status_code == 422, (field, r.text)
        assert r.json()["detail"]["code"] == "scheme_edit_field_unknown"
        assert r.json()["detail"]["fields"] == [field]

    after = (await _listed(client, h, sid))[made["schemeId"]]
    assert after["name"] == "原样" and after["revision"] == made["revision"]
    assert _timeline(await _audit_rows()) == baseline


async def test_edit_requires_paired_version_evidence(client):
    """实体 + 修订必带且成对;修订落后 → 409 带两版号;删除后同号重建 →
    409 并标 schemeRecreated;三种都不动方案。"""
    h, sid, _default = await _t21_pair(client, "s10_ver", "sc-s10-ver")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("版本"))).json()
    url = _url(sid, made["schemeId"])
    for body in ({"expectedRevision": 1}, {"expectedSchemeUid": made["schemeUid"]}):
        r = await client.patch(url, headers=h, json={**body, "name": "缺证据"})
        assert r.status_code == 422, r.text
    r = await client.patch(url, headers=h, json={
        "expectedSchemeUid": made["schemeUid"], "expectedRevision": 9, "name": "落后"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == {
        "code": "scheme_revision_conflict", "message": ANY,
        "expectedRevision": 9, "currentRevision": 1}
    assert (await _listed(client, h, sid))[made["schemeId"]]["name"] == "版本"

    # 删掉再建:编号取最小未用,同号重建、修订同为 1,但实体(UID)不同
    r = await client.delete(url, headers=h)
    assert r.status_code == 204, r.text
    reborn = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                                json=_body("重建"))).json()
    assert reborn["schemeId"] == made["schemeId"] and reborn["revision"] == 1
    assert reborn["schemeUid"] != made["schemeUid"]
    r = await client.patch(url, headers=h, json={**_ev(made), "name": "旧实体"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["schemeRecreated"] is True
    assert r.json()["detail"]["code"] == "scheme_revision_conflict"
    assert (await _listed(client, h, sid))[made["schemeId"]]["name"] == "重建"


async def test_edit_keeps_default_scheme_restrictions(client):
    """默认方案不可改名、不带数据行与断言注入(限制不变):想改就 422 点名
    字段,不悄悄丢;只改运行选项可以,数据仍为空。"""
    h, sid, default = await _t21_pair(client, "s10_def", "sc-s10-def")
    url = _url(sid, default)
    cur = (await _listed(client, h, sid))[default]
    for part in ({"name": "想改名"}, {"dataSetSelection": _DS},
                 {"injectionEntryIds": ["inj-1"]}):
        r = await client.patch(url, headers=h, json={**_ev(cur), **part})
        assert r.status_code == 422, (part, r.text)
        assert r.json()["detail"]["code"] == "scheme_edit_default_restricted"
        assert r.json()["detail"]["fields"] == [next(iter(part))]

    r = await client.patch(url, headers=h, json={
        **_ev(cur), "options": _OPTS, "dataSetSelection": [],
        "injectionEntryIds": []})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["options"] == _OPTS
    assert out["dataSetSelection"] == [] and out["injectionEntryIds"] == []
    assert out["isDefault"] is True and out["revision"] == cur["revision"] + 1
    assert out["compatKind"] == "new"


async def test_edit_gates_like_the_other_scheme_writes(client):
    """写门同其余方案写接口:读不到场景 404、方案不存在 404、重名与保留名 409。"""
    h, sid, _default = await _t21_pair(client, "s10_gate", "sc-s10-gate")
    # 外人:登录即可,不建场景(夹具身份条目名全局唯一,第二次铺景会撞)
    stranger = await register_and_login(client, "s10_other", "pw123456")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("甲"))).json()
    second = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                                json=_body("乙"))).json()
    url = _url(sid, second["schemeId"])
    r = await client.patch(url, headers=stranger, json={**_ev(second), "name": "外人"})
    assert r.status_code == 404, r.text
    r = await client.patch(_url(sid, "rs-none"), headers=h,
                           json={**_ev(second), "name": "不存在"})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "run_scheme_not_found"
    for bad in ("甲", "默认方案"):
        r = await client.patch(url, headers=h, json={**_ev(second), "name": bad})
        assert r.status_code == 409, (bad, r.text)
        assert r.json()["detail"]["code"] == "run_scheme_name_conflict"
    assert (await _listed(client, h, sid))[second["schemeId"]]["name"] == "乙"
    assert made["name"] == "甲"


async def test_edit_audit_failure_takes_the_write_down_with_it(
        client, monkeypatch):
    """严格同事务:审计行写不进,这次编辑一并回滚(名称、数据、修订都不动)。"""
    h, sid, _default = await _t21_pair(client, "s10_strict", "sc-s10-strict")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("原样"))).json()

    def _down(*_a, **_k):
        raise RuntimeError("审计写不进")

    with monkeypatch.context() as m:
        m.setattr(scheme_write_audit, "record", _down)
        with pytest.raises(RuntimeError, match="审计写不进"):
            await client.patch(_url(sid, made["schemeId"]), headers=h, json={
                **_ev(made), "name": "没改成", "dataSetSelection": _DS})
    after = (await _listed(client, h, sid))[made["schemeId"]]
    assert after["name"] == "原样" and after["dataSetSelection"] == []
    assert after["revision"] == made["revision"]
    assert _timeline(await _audit_rows()) == [("scheme.create", "create")]


# ── 分类是纯函数:只读行上的值 ──────────────────────────────────


def test_compat_kind_reads_stored_values_only():
    from app.models.composer_run_scheme import ComposerRunScheme

    def _row(**kw) -> ComposerRunScheme:
        base = {"scheme_id": "rs-1", "project_id": 1, "scenario_id": "sc-1",
                "name": "x", "is_default": False, "repair_status": "ready",
                "revision": 1, "payload": {}}
        base.update(kw)
        return ComposerRunScheme(**base)

    assert scheme_store.compat_kind(_row()) == ("new", [])
    assert scheme_store.compat_kind(_row(exec_config_id=3)) == ("compat", ["pin"])
    assert scheme_store.compat_kind(_row(account_combo_id=3)) == ("compat", ["combo"])
    assert scheme_store.compat_kind(
        _row(payload={"serviceBindings": {"svc": {"alias": "a"}}})
    ) == ("compat", ["bindings"])
    assert scheme_store.compat_kind(_row(
        exec_config_id=3, account_combo_id=4,
        payload={"serviceBindings": {"svc": {"alias": "a"}}})) == (
        "compat", ["pin", "combo", "bindings"])
    assert scheme_store.compat_kind(_row(repair_status="blocked")) == ("compat", ["blocked"])
    # 空 / "null" / 缺键都不算绑定;默认方案照样按值分类
    for empty in ({}, "null", None):
        assert scheme_store.compat_kind(
            _row(payload={"serviceBindings": empty}))[0] == "new", empty
    assert scheme_store.compat_kind(_row(is_default=True, exec_config_id=3)) == (
        "compat", ["pin"])
