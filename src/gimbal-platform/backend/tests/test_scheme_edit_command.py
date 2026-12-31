"""新编辑命令(改造计划 S10「新旧方案编辑」的后端一片;台账 §3.194)。

整稿 PUT 的隐患:界面隐藏绑定字段后照旧整稿提交,旧绑定就被清掉。S10 后端
先行。批 2(0086)起方案旧绑定三件套(固定配置 / 直绑组合 / 服务绑定)
随列剥除,**兼容分类下线**:读面不再有 compatKind / compatReasons,所有
方案都是新形态(绑定请写在执行配置行)。

存留的是**新编辑命令** ``PATCH …/run-schemes/{scheme_id}`` —— 只收白名单
字段(名称、数据行选择、断言注入、运行选项),必带 ``expectedSchemeUid`` +
``expectedRevision``;没开放的字段 422 点名、不落库;只改给到的字段,
修订 +1,审计行来源 ``edit``(严格同事务);默认方案的数据限制不变 ——
想给默认方案塞名称 / 数据 / 注入就 422 点名,不悄悄丢。

旧整稿 PUT 的语义不变(既有用例钉着);访问日志对账把 PATCH 归到 ``edit``
(与整稿 PUT 分开数)。界面一侧在 S11。
"""
from __future__ import annotations

from unittest.mock import ANY

import pytest
from app.services import scheme_store, scheme_write_audit

from .helpers import register_and_login
from .test_precheck_dispatch_consistency import _t21_pair
from .test_scheme_exec_config_pin import _body, _scheme_row
from .test_scheme_write_audit import _audit_rows, _timeline

_DS = [{"datasetId": "ds-1", "rowIndexes": [0, 2]}]
_OPTS = {"step_from": None, "step_to": None, "n_runs": 3, "parallel": 2,
         "subscribe": None}


def _url(sid: str, scheme_id: str) -> str:
    return f"/api/scenarios/{sid}/run-schemes/{scheme_id}"


def _ev(scheme: dict, revision: int | None = None) -> dict:
    return {"expectedSchemeUid": scheme["schemeUid"],
            "expectedRevision": scheme["revision"] if revision is None
            else revision}


async def _listed(client, h, sid: str) -> dict[str, dict]:
    lst = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                            headers=h)).json()
    return {x["schemeId"]: x for x in lst}


# ── 新编辑命令 ──────────────────────────────────────────────────


async def test_edit_changes_only_given_fields(client):
    """方案:改名、改数据行、改注入、改选项一次提交;再只改选项,别的字段
    不动;每次修订 +1、审计来源 edit(成功写入)。批 2 起绑定三字段
    已退役,不再出现在响应里。"""
    h, sid, _default = await _t21_pair(client, "s10_edit", "sc-s10-edit")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("原名"))).json()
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
    assert out["revision"] == made["revision"] + 1
    # 批 2(0086):读面不再下发 compatKind / compatReasons / 绑定字段
    assert "compatKind" not in out and "compatReasons" not in out
    assert "execConfigId" not in out and "accountComboId" not in out
    # RunSchemeOut extra=allow:payload 残留键不投影,响应不含绑定面
    assert not any(k in out for k in ("serviceBindings", "compatKind"))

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
        # 批 2(0086):绑定三件套退役,审计前后标记恒空形态
        assert x.detail["before"] == x.detail["after"] == {
            "hasPin": False, "hasCombo": False, "hasBindings": False}
        assert x.resource_id == made["schemeId"]

    row = await _scheme_row(sid, made["schemeId"])
    assert "serviceBindings" not in (row.payload or {})


async def test_edit_refuses_unknown_fields(client):
    """没开放的字段(含旧绑定字面 —— 批 2 起一律 422)→ 422 点名字段;
    修订不动、不落审计。"""
    h, sid, _default = await _t21_pair(client, "s10_refuse", "sc-s10-refuse")
    made = (await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("原样"))).json()
    baseline = _timeline(await _audit_rows())
    url = _url(sid, made["schemeId"])

    for field, value in (("execConfigId", 1), ("execConfigId", None),
                         ("accountComboId", 1), ("accountComboId", None),
                         ("serviceBindings", {}), ("serviceBindings", {"x": {"alias": "y"}})):
        r = await client.patch(url, headers=h, json={
            **_ev(made), "name": "不该生效", field: value})
        assert r.status_code == 422, (field, r.text)
        # 批 2:BINDING_FIELDS 闸保留(PATCH 通道独立于 RunScheme 校验)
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


# ── 批 2(0086):兼容分类退役的回归钉 ────────────────────────────


def test_compat_classification_retired():
    """批 2:compat_kind 不再存在(读面分类随旧绑定三件套退役);
    旧绑定字面写面 422 由 RunScheme 的 _reject_retired_bindings 钉
    (见 test_run_schemes_crud_api)。这里钉「模块属性已下线」本身。"""
    assert not hasattr(scheme_store, "compat_kind")
    assert not hasattr(scheme_store, "COMPAT_KIND_NEW")
