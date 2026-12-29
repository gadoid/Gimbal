"""方案写入观测(改造计划 S00「旧写入观测」;台账 §3.193)。

每一次**成功写入**方案落一条审计行(``scheme.create`` / ``scheme.update`` /
``scheme.delete``;资源 ``run_scheme``):操作者、来源接口、写入前后三个绑定
标记(``hasPin`` 固定执行配置 / ``hasCombo`` 直绑组合 / ``hasBindings`` 服务
绑定),不带请求体。这里盯三件事:

* 五个发射点各一行 —— 旧创建接口、整稿 PUT(默认来源)、删除、修复命令
  (来源 ``repair``)、导入复制(来源 ``import_copy``);被拒的写
  (409 / 404 / 405 / 422)与系统路径(默认方案物化、场景复制)不落;
* **严格同事务**(用户 2026-12-29 定):审计行写不进,业务写入一并回滚 ——
  不留「写了没记」;修复命令的审计行在命令与提交之间,同样一损俱损;
* 标记按行上实际存储的值判定(与改造计划 §3.1 的盘点 SQL 同口径):
  payload 的 ``serviceBindings`` 是 ``"null"`` / ``{}`` / None 都算没有。

访问日志侧的解析与对账(纯函数)见 ``test_scheme_write_observation.py``。
"""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.permission import AuditLog
from app.services import scheme_repair, scheme_store, scheme_write_audit
from sqlalchemy import select

from .helpers import default_space_id, make_draft, mk_normal_project, register_and_login
from .test_access_tokens import _user_id
from .test_precheck_dispatch_consistency import SVC, _config, _t21_pair
from .test_scheme_exec_config_pin import _body, _scheme_row

_SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "audit_scheme_writes.py"
_ACTIONS = ("scheme.create", "scheme.update", "scheme.delete")
_DETAIL_KEYS = {"project_id", "scenario_id", "scheme_uid", "source",
                "before", "after"}


def _flags(*, pin: bool = False, combo: bool = False,
           bindings: bool = False) -> dict[str, bool]:
    return {"hasPin": pin, "hasCombo": combo, "hasBindings": bindings}


async def _audit_rows() -> list[AuditLog]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(
            select(AuditLog).where(AuditLog.action.in_(_ACTIONS))
            .order_by(AuditLog.id))).scalars())


def _timeline(rows: list[AuditLog]) -> list[tuple[str, str]]:
    return [(r.action, r.detail["source"]) for r in rows]


async def _combo_id(client, h, uid: int, name: str) -> int:
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, uid)
        await s.commit()
    r = await client.post(f"/api/projects/{space}/account-combos", headers=h,
                          json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _scheme_names(sid: str) -> list[str]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(
            select(ComposerRunScheme.name).where(
                ComposerRunScheme.scenario_id == sid))).scalars())


async def _blocked_scheme(client, h, uid: int, sid: str, name: str) -> str:
    """经 API 建一个方案,再按导入的样子置 blocked(组合缺失)。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body(name))
    assert r.status_code == 201, r.text
    scheme_id = r.json()["schemeId"]
    async with db_module.SessionLocal() as s:
        row = await scheme_store.get_row(s, sid, scheme_id)
        await scheme_repair.mark_blocked(
            s, row, reason="combo_missing", action="import.blocked",
            source_combo_ref="combo:legacy", actor_id=uid, actor_name="seed")
        await s.commit()
    return scheme_id


# ── 发射点 ──────────────────────────────────────────────────────


async def test_create_put_delete_each_leave_one_row_with_binding_flags(client):
    """旧创建 → 整稿 PUT ×2 → 删除:四个写入四行,来源与前后标记逐一对上;
    清掉最后一个绑定也留得下证据(前值有、后值无)。"""
    h, sid, _default = await _t21_pair(client, "s00_w", "sc-s00-w")
    uid = await _user_id("s00_w")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    combo = await _combo_id(client, h, uid, "直绑组合")
    assert await _audit_rows() == []        # 默认方案物化是系统路径,不落

    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("观测方案", execConfigId=cfg,
                                     serviceBindings={SVC: {"alias": "t21-a"}}))
    assert r.status_code == 201, r.text
    scheme_id = r.json()["schemeId"]
    row = await _scheme_row(sid, scheme_id)

    rows = await _audit_rows()
    assert _timeline(rows) == [("scheme.create", "create")]
    made = rows[0]
    assert made.actor_id == uid and made.actor_name == "s00_w"
    assert made.resource_type == "run_scheme"
    assert made.resource_id == scheme_id
    assert made.detail == {
        "project_id": row.project_id, "scenario_id": sid,
        "scheme_uid": str(row.scheme_uid), "source": "create",
        "before": None, "after": _flags(pin=True, bindings=True)}

    url = f"/api/scenarios/{sid}/run-schemes/{scheme_id}"
    r = await client.put(url, headers=h,
                         json=_body("观测方案", accountComboId=combo))
    assert r.status_code == 200, r.text
    r = await client.put(url, headers=h,
                         json=_body("观测方案", accountComboId=None))
    assert r.status_code == 200, r.text
    r = await client.delete(url, headers=h)
    assert r.status_code == 204, r.text

    rows = await _audit_rows()
    assert _timeline(rows) == [
        ("scheme.create", "create"), ("scheme.update", "legacy_put"),
        ("scheme.update", "legacy_put"), ("scheme.delete", "delete")]
    put, unbind, gone = rows[1], rows[2], rows[3]
    assert put.detail["before"] == _flags(pin=True, bindings=True)
    assert put.detail["after"] == _flags(combo=True)
    assert unbind.detail["before"] == _flags(combo=True)
    assert unbind.detail["after"] == _flags()
    assert gone.detail["before"] == _flags()
    assert gone.detail["after"] is None
    for x in rows:
        # 身份四件一致;detail 只有这六个键(没有请求体 / 名称 / 业务数据)
        assert x.resource_id == scheme_id and x.actor_id == uid
        assert set(x.detail) == _DETAIL_KEYS
        assert x.detail["scheme_uid"] == str(row.scheme_uid)
        assert x.detail["scenario_id"] == sid
        assert x.detail["project_id"] == row.project_id


async def test_rejected_writes_leave_no_row(client):
    """被拒的写没有写入:重名 409、别名不存在 422、revision 冲突 409、
    不存在 404、默认方案不可删 405 —— 审计行一条不多。"""
    h, sid, default = await _t21_pair(client, "s00_r", "sc-s00-r")
    uid = await _user_id("s00_r")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("存量方案", execConfigId=cfg))
    assert r.status_code == 201, r.text
    scheme_id = r.json()["schemeId"]
    before = _timeline(await _audit_rows())

    url = f"/api/scenarios/{sid}/run-schemes/{scheme_id}"
    cases = [
        ("post", f"/api/scenarios/{sid}/run-schemes", _body("存量方案"), 409),
        ("post", f"/api/scenarios/{sid}/run-schemes",
         _body("选幽灵", serviceBindings={SVC: {"alias": "ghost"}}), 422),
        ("put", url, _body("存量方案", expectedRevision=99), 409),
        ("put", f"/api/scenarios/{sid}/run-schemes/rs-none", _body("存量方案"), 404),
        ("delete", f"/api/scenarios/{sid}/run-schemes/{default}", None, 405),
    ]
    for method, path, body, status in cases:
        kw = {"json": body} if body is not None else {}
        r = await getattr(client, method)(path, headers=h, **kw)
        assert r.status_code == status, (method, path, r.text)
    assert _timeline(await _audit_rows()) == before == [("scheme.create", "create")]


async def test_repair_command_is_one_update_row_from_repair(client):
    """修复命令也是一次绑定写入:来源 ``repair``,前值无组合、后值有。"""
    user = "s00_rep"
    h = await register_and_login(client, user, "pw123456")
    uid = await _user_id(user)
    sid = "sc-s00-rep"
    r = await client.post("/api/scenarios", headers=h, json=make_draft(sid))
    assert r.status_code == 201, r.text
    combo = await _combo_id(client, h, uid, "修复目标组合")
    scheme_id = await _blocked_scheme(client, h, uid, sid, "待修")
    # 置 blocked 是导入的样子(不是写接口):到这里只有建方案那一行
    assert _timeline(await _audit_rows()) == [("scheme.create", "create")]

    r = await client.post(
        f"/api/scenarios/{sid}/run-schemes/{scheme_id}/rebind-combo",
        headers=h, json={"comboId": combo, "expectedRevision": 2})
    assert r.status_code == 200, r.text

    rows = await _audit_rows()
    assert _timeline(rows) == [("scheme.create", "create"),
                               ("scheme.update", "repair")]
    rep = rows[1]
    assert rep.actor_id == uid and rep.resource_id == scheme_id
    assert rep.detail["before"] == _flags()
    assert rep.detail["after"] == _flags(combo=True)

    # ready 之后再修 → 409,不多一行
    r = await client.post(
        f"/api/scenarios/{sid}/run-schemes/{scheme_id}/confirm-no-combo",
        headers=h, json={"expectedRevision": 3, "reason": "不再依赖"})
    assert r.status_code == 409, r.text
    assert _timeline(await _audit_rows()) == [("scheme.create", "create"),
                                              ("scheme.update", "repair")]


async def test_import_copy_is_one_create_row_per_restored_scheme(client):
    """导入复制出的每个方案(含副本的默认方案 —— 同一个循环建的)各落一行
    ``scheme.create``,来源 ``import_copy``,操作者是导入人;固定接上的那行
    后值带 ``hasPin``。"""
    user = "s00_imp"
    h, sid, _default = await _t21_pair(client, user, "sc-s00-imp")
    uid = await _user_id(user)
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("带固定", execConfigId=cfg))
    assert r.status_code == 201, r.text
    bundle = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                               headers=h)).json()
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, uid)
        await s.commit()
    assert _timeline(await _audit_rows()) == [("scheme.create", "create")]

    r = await client.post(f"/api/projects/{space}/asset-bundles",
                          headers=h, json=bundle)
    assert r.status_code == 201, r.text
    report = r.json()
    restored = next(x for x in report["schemeIds"]
                    if x != report["defaultSchemeId"])

    rows = await _audit_rows()
    assert _timeline(rows) == [("scheme.create", "create"),
                               ("scheme.create", "import_copy"),
                               ("scheme.create", "import_copy")]
    copies = {x.resource_id: x for x in rows[1:]}
    assert set(copies) == set(report["schemeIds"])
    for copy in copies.values():
        row = await _scheme_row(report["scenarioId"], copy.resource_id)
        assert copy.actor_id == uid
        assert copy.detail["project_id"] == row.project_id
        assert copy.detail["scenario_id"] == report["scenarioId"]
        assert copy.detail["scheme_uid"] == str(row.scheme_uid)
        assert copy.detail["before"] is None
    assert copies[restored].detail["after"] == _flags(pin=True)
    assert copies[report["defaultSchemeId"]].detail["after"] == _flags()


async def test_system_paths_do_not_audit(client):
    """默认方案物化与场景复制(``copy_schemes``,绑定恒剥)不是写接口,不落。"""
    user = "s00_sys"
    h, sid, _default = await _t21_pair(client, user, "sc-s00-sys")
    uid = await _user_id(user)
    dest = await mk_normal_project("np-s00-sys", {user: "member"})
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, uid)
        await s.commit()
    assert await _audit_rows() == []

    r = await client.post(f"/api/projects/{space}/scenarios/{sid}/copy",
                          headers=h, json={"targetProjectId": dest})
    assert r.status_code == 201, r.text
    copy_sid = r.json()["meta"]["scenarioId"]
    assert len(await _scheme_names(copy_sid)) == 1       # 副本的默认方案在
    assert await _audit_rows() == []


# ── 严格同事务 ──────────────────────────────────────────────────


async def test_audit_failure_takes_the_write_down_with_it(client, monkeypatch):
    """审计行写不进 → 业务写入一并回滚:建没建成、改没改成、删没删掉、
    修复没修上;之后审计恢复,同样的写照常生效。"""
    user = "s00_strict"
    h, sid, _default = await _t21_pair(client, user, "sc-s00-strict")
    uid = await _user_id(user)
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    combo = await _combo_id(client, h, uid, "严格组合")
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("原方案", execConfigId=cfg))
    assert r.status_code == 201, r.text
    scheme_id = r.json()["schemeId"]
    keep = await _blocked_scheme(client, h, uid, sid, "待修")
    baseline = _timeline(await _audit_rows())
    url = f"/api/scenarios/{sid}/run-schemes/{scheme_id}"

    def _down(*_args, **_kwargs) -> None:
        raise RuntimeError("审计写不进")

    with monkeypatch.context() as m:
        m.setattr(scheme_write_audit, "record", _down)
        with pytest.raises(RuntimeError, match="审计写不进"):
            await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                              json=_body("建不成的方案"))
        with pytest.raises(RuntimeError, match="审计写不进"):
            await client.put(url, headers=h,
                             json=_body("改名了", accountComboId=combo))
        with pytest.raises(RuntimeError, match="审计写不进"):
            await client.delete(f"/api/scenarios/{sid}/run-schemes/{keep}",
                                headers=h)
        with pytest.raises(RuntimeError, match="审计写不进"):
            await client.post(
                f"/api/scenarios/{sid}/run-schemes/{keep}/rebind-combo",
                headers=h, json={"comboId": combo, "expectedRevision": 2})

    assert sorted(await _scheme_names(sid)) == sorted(["默认方案", "原方案", "待修"])
    row = await _scheme_row(sid, scheme_id)
    assert row.name == "原方案" and row.exec_config_id == cfg
    assert row.account_combo_id is None
    blocked = await _scheme_row(sid, keep)
    assert blocked.repair_status == "blocked" and blocked.revision == 2
    assert blocked.account_combo_id is None
    assert _timeline(await _audit_rows()) == baseline

    r = await client.put(url, headers=h, json=_body("改名了", accountComboId=combo))
    assert r.status_code == 200, r.text
    assert _timeline(await _audit_rows())[-1] == ("scheme.update", "legacy_put")


# ── 对账脚本读审计行 ────────────────────────────────────────────


@pytest.fixture(scope="module")
def script():
    path = list(sys.path)
    spec = importlib.util.spec_from_file_location("audit_scheme_writes", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path          # 脚本会把 backend 目录插到 sys.path,撤掉
        sys.modules.pop(spec.name, None)
    return module


async def test_script_reads_audit_rows_on_local_wall_clock(client, script,
                                                           monkeypatch):
    """脚本的区间过滤与取回都按本机时间:审计行的 UTC 值换回本机后与
    「现在」同口径,前后一小时的窗口才框得住;不换的话差一个时区。
    脚本的会话工厂在夹具装载时绑的是原引擎,这里指到本测的池 schema。"""
    monkeypatch.setattr(script, "SessionLocal", db_module.SessionLocal)
    h, sid, _default = await _t21_pair(client, "s00_scr", "sc-s00-scr")
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("给脚本看的"))
    assert r.status_code == 201, r.text
    rows = await script.fetch_audit_rows(None, None)
    assert [(x["action"], x["source"]) for x in rows] == [("scheme.create", "create")]
    now = datetime.now()
    assert rows[0]["ts"].tzinfo is None
    assert abs((now - rows[0]["ts"]).total_seconds()) < 300
    assert await script.fetch_audit_rows(now + timedelta(minutes=5), None) == []
    assert await script.fetch_audit_rows(None, now - timedelta(minutes=5)) == []
    hit = await script.fetch_audit_rows(now - timedelta(hours=1),
                                        now + timedelta(hours=1))
    assert [(x["action"], x["source"]) for x in hit] == [("scheme.create", "create")]


# ── 标记口径 ────────────────────────────────────────────────────


async def test_binding_flags_follow_stored_values_and_record_validates_source(
        fresh_db):
    """三个标记按行上实际存储的值判:``serviceBindings`` 是 ``"null"`` /
    ``{}`` / None / 非字典都算没有;来源不在表里直接拒。"""

    class _Row:
        exec_config_id = None
        account_combo_id = 7
        payload: object = None

    row = _Row()
    assert scheme_write_audit.binding_flags(row) == _flags(combo=True)
    for empty in ("null", {}, None, [], ""):
        row.payload = {"serviceBindings": empty}
        assert scheme_write_audit.binding_flags(row) == _flags(combo=True), empty
    row.payload = "not a dict"
    assert scheme_write_audit.binding_flags(row) == _flags(combo=True)
    row.payload = {"serviceBindings": {"svc": {"alias": "a"}}}
    row.exec_config_id = 3
    assert scheme_write_audit.binding_flags(row) == _flags(pin=True, combo=True,
                                                          bindings=True)

    async with db_module.SessionLocal() as s:
        with pytest.raises(ValueError, match="unknown scheme write source"):
            scheme_write_audit.record(
                s, action="scheme.update", actor=(1, "x"), source="guess",
                scheme_id="rs-1", project_id=1, scenario_id="sc-1",
                scheme_uid="u", before=None, after=None)
        scheme_write_audit.record(
            s, action="scheme.create", actor=(None, ""), source="import_copy",
            scheme_id="rs-1", project_id=None, scenario_id="sc-1",
            scheme_uid=None, before=None, after=_flags())
        await s.flush()
        row = (await s.execute(select(AuditLog).where(
            AuditLog.action == "scheme.create"))).scalar_one()
        assert row.actor_id is None and row.actor_name == ""
        assert row.detail["scheme_uid"] is None and row.detail["source"] == "import_copy"
        await s.rollback()
