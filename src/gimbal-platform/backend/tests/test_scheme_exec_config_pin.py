"""运行方案固定执行配置(Q04,第三步第二片;台账 §3.141)。

一次执行用哪份执行配置:请求显式 > 方案固定 > 项目默认,规则只在
``execution_context.resolve_effective_context`` 一处;预检 / 生效预览 /
派发 / 编排单元读同一个结论。本文件覆盖:

* 写面:``execConfigId`` ↔ 显式列双向映射(不落 payload)、整稿 PUT 缺省即
  取消固定、revision 随固定变化递增;只能固定本人个人行或场景所属项目
  的项目行(422 两码);
* 删除闸:被方案固定的配置行不可删(409 ``exec_config_in_use``);
* 解析四态:方案固定 / 请求显式压过固定 / ``execConfigMode=project_default``
  压过固定 / 都没有走项目默认 —— 预检、派发、预览三面同一个结论;固定
  失效不回落(带处置指引);两键同发 422;执行快照记来源;
* 复制恒剥固定;处置(删号)解离固定;资产包带引用(名称跟着导出人的可见
  范围走 —— 别人的个人配置不带名称)、恢复只接本人的 / 目标项目的同名配置;
* 编排单元与令牌面认固定(同一个解析入口)。
"""
from __future__ import annotations

import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.exec_config import ExecConfig
from app.models.user import User
from app.schemas.scenario_composer import ScenarioDraft
from app.services import exec_config as exec_config_svc
from app.services import graph_dispatch, scenario_store, scheme_store
from app.services import scenario_asset_package as asset_pkg

from ._fanout_stub import _capture_fanout
from .helpers import (
    default_space_id,
    mk_normal_project,
    register_and_login,
    register_and_login_as,
)
from .helpers import make_draft as _draft
from .test_access_tokens import _user_id
from .test_adhoc_run import _personal, _wait_terminal
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _config,
    _deploy,
    _dispatch_error,
    _env,
    _identity,
    _instance,
    _precheck,
    _precheck_item,
    _project_default_config,
    _scenario,
    _scenario_project_id,
    _t21_pair,
)
from .test_run_m1_capabilities import _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

_OPTIONS = {"step_from": None, "step_to": None, "n_runs": 1, "parallel": 1,
            "subscribe": None}


def _body(name: str, **extra) -> dict:
    body = {"name": name, "isDefault": False, "dataSetSelection": [],
            "injectionEntryIds": [], "serviceBindings": {}, "options": _OPTIONS}
    body.update(extra)
    return body


async def _cfg_named(uid: int, name: str, aliases: list[str]) -> int:
    """个人执行配置行(名字可指定:同一人的配置名唯一)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=uid, name=name, payload={
            "systems": [{"service": SVC, "aliases": aliases}]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _pin(client, h, sid: str, cfg: int, *, name: str = "固定配置") -> dict:
    """经 API 新建一个固定了 ``cfg`` 的非默认方案,返回响应体。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body(name, execConfigId=cfg))
    assert r.status_code == 201, r.text
    return r.json()


async def _preview(client, h, body: dict):
    return await client.post("/api/runs/preview", headers=h, json=body)


async def _scheme_row(sid: str, scheme_id: str) -> ComposerRunScheme:
    async with db_module.SessionLocal() as s:
        return await scheme_store.get_row(s, sid, scheme_id)


# ── 写面 ──────────────────────────────────────────────────────────


async def test_pin_roundtrip_wire_and_revision(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """固定 ↔ 显式列;payload 不落;整稿 PUT 缺省即取消固定;revision 随
    固定变化递增。"""
    h, sid, _default = await _t21_pair(client, "q04_rt", "sc-q04-rt")
    uid = await _user_id("q04_rt")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])

    made = await _pin(client, h, sid, cfg)
    scheme_id = made["schemeId"]
    assert made["execConfigId"] == cfg
    row = await _scheme_row(sid, scheme_id)
    assert row.exec_config_id == cfg
    assert "execConfigId" not in (row.payload or {})      # 显式列,不进 payload
    lst = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                            headers=h)).json()
    assert next(x for x in lst if x["schemeId"] == scheme_id)["execConfigId"] == cfg

    url = f"/api/scenarios/{sid}/run-schemes/{scheme_id}"
    # 整稿 PUT 不带 execConfigId = 取消固定
    r = await client.put(url, headers=h, json=_body("固定配置"))
    assert r.status_code == 200, r.text
    assert r.json()["execConfigId"] is None
    assert r.json()["revision"] == made["revision"] + 1
    # 显式 null 同义
    r = await client.put(url, headers=h, json=_body("固定配置", execConfigId=None))
    assert r.status_code == 200, r.text
    assert r.json()["execConfigId"] is None
    # 再固定
    r = await client.put(url, headers=h, json=_body("固定配置", execConfigId=cfg))
    assert r.status_code == 200, r.text
    assert r.json()["execConfigId"] == cfg
    assert r.json()["revision"] == made["revision"] + 3

    # normalized 对 payload 里的同键恒剥(无第二事实源)
    assert "execConfigId" not in scheme_store.normalized({"execConfigId": cfg})


async def test_pin_write_face_scope(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """只能固定本人个人行或场景所属项目的项目行:别人的个人行 / 别的项目的
    项目行 → 422 run_scheme_exec_config_scope_mismatch;不存在 → 422
    run_scheme_exec_config_not_found;被拒的写入不落库。"""
    h, sid, _default = await _t21_pair(client, "q04_scope", "sc-q04-scope")
    await register_and_login(client, "q04_other", "pw123456")
    uid_other = await _user_id("q04_other")
    foreign_cfg = await _config(uid_other, [{"service": SVC, "aliases": []}])

    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("别人的", execConfigId=foreign_cfg))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "run_scheme_exec_config_scope_mismatch"
    assert r.json()["detail"]["execConfigId"] == foreign_cfg

    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("不存在", execConfigId=999999))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "run_scheme_exec_config_not_found"

    # 别的项目的项目配置:固定不了
    async with db_module.SessionLocal() as s:
        other_space = await default_space_id(s, uid_other)
        pcfg = ExecConfig(project_id=other_space, name="别人的项目配置",
                          payload={"systems": []})
        s.add(pcfg)
        await s.commit()
        other_project_cfg = pcfg.id
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h,
                          json=_body("别项目的", execConfigId=other_project_cfg))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "run_scheme_exec_config_scope_mismatch"

    # 本场景所属项目(默认私有空间)的项目配置:可以
    pid = await _scenario_project_id(sid)
    async with db_module.SessionLocal() as s:
        pcfg = ExecConfig(project_id=pid, name="本项目配置", payload={"systems": []})
        s.add(pcfg)
        await s.commit()
        own_project_cfg = pcfg.id
    ok = await _pin(client, h, sid, own_project_cfg, name="固定项目配置")
    assert ok["execConfigId"] == own_project_cfg

    names = {x["name"] for x in (await client.get(
        f"/api/scenarios/{sid}/run-schemes", headers=h)).json()}
    assert {"别人的", "不存在", "别项目的"}.isdisjoint(names)


async def test_pinned_config_delete_blocked(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """被方案固定的配置行不可删(409 exec_config_in_use);取消固定后可删。"""
    h, sid, _default = await _t21_pair(client, "q04_del", "sc-q04-del")
    uid = await _user_id("q04_del")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    made = await _pin(client, h, sid, cfg)
    scheme_id = made["schemeId"]

    r = await client.delete(f"/api/exec-configs/{cfg}", headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_in_use"
    assert "运行方案固定" in r.json()["detail"]["message"]

    r = await client.put(f"/api/scenarios/{sid}/run-schemes/{scheme_id}",
                         headers=h, json=_body("固定配置"))
    assert r.status_code == 200, r.text
    r = await client.delete(f"/api/exec-configs/{cfg}", headers=h)
    assert r.status_code == 204, r.text
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(ExecConfig.id).where(
            ExecConfig.id == cfg))).scalar_one_or_none() is None


# ── 解析:预检 / 派发 / 预览三面同一个结论 ─────────────────────────


async def test_pin_followed_when_omitted(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """请求没选配置 → 用方案固定的那一行(按「显式」:圈定与换用都来自它);
    预检、派发、预览三面一致,并回传生效的是哪一行、由谁定。"""
    h, sid, _default = await _t21_pair(client, "q04_follow", "sc-q04-follow")
    uid = await _user_id("q04_follow")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    scheme_id = (await _pin(client, h, sid, cfg))["schemeId"]

    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] == cfg
    assert out["execConfigSource"] == "scheme"
    assert out["notCircled"] == ["t21-b"]          # 固定行的圈定生效
    assert out["schemeValid"] is False

    status, det = await _dispatch_error(
        client, h, _run_payload(scenarioId=sid, schemeId=scheme_id,
                                dataSetIds=[]))
    assert status == 409
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t21-b"]

    r = await _preview(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert r.status_code == 200, r.text
    assert r.json()["execConfigId"] == cfg
    assert r.json()["execConfigSource"] == "scheme"


async def test_request_explicit_overrides_pin(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """请求显式选了 → 听请求(固定不参与),来源按请求显式那一行的归属层。"""
    h, sid, _default = await _t21_pair(client, "q04_explicit", "sc-q04-explicit")
    uid = await _user_id("q04_explicit")
    pinned = await _cfg_named(uid, "固定行", ["t21-a"])
    chosen = await _cfg_named(uid, "选中行", ["t21-b"])
    scheme_id = (await _pin(client, h, sid, pinned))["schemeId"]

    out = await _precheck(client, h, sid, scheme_id, chosen)
    assert out["execConfigId"] == chosen
    assert out["execConfigSource"] == "personal"
    assert out["notCircled"] == ["t21-a"]
    _, det = await _dispatch_error(
        client, h, _run_payload(scenarioId=sid, schemeId=scheme_id,
                                execConfigId=chosen, dataSetIds=[]))
    assert det["code"] == "identity_not_circled"
    assert det["aliases"] == ["t21-a"]
    r = await _preview(client, h, {"scenarioId": sid, "schemeId": scheme_id,
                                   "execConfigId": chosen})
    assert r.json()["execConfigSource"] == "personal"


async def test_project_default_mode_overrides_pin(client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
                                                  monkeypatch):
    """``execConfigMode=project_default`` = 明确跟随项目默认,固定不参与;
    没有默认行时按「无配置」。派发照常可跑,快照记来源。"""
    h, sid, _default = await _t21_pair(client, "q04_mode", "sc-q04-mode")
    uid = await _user_id("q04_mode")
    pinned = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    scheme_id = (await _pin(client, h, sid, pinned))["schemeId"]

    # 没有项目默认行:跟项目默认 = 无配置(不圈定,可跑)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "project_default"})
    assert out["execConfigId"] is None
    assert out["execConfigSource"] is None
    assert out["schemeValid"] is True

    cap = await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigMode="project_default"))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert cap
    from app.models.execution import Execution

    async with db_module.SessionLocal() as s:
        cfg_json = (await s.execute(sa.select(Execution.config_json).where(
            Execution.id == r.json()["executionId"]))).scalar_one()
    assert "execConfigId" not in cfg_json        # 无配置:两键都不带
    assert "execConfigSource" not in cfg_json

    # 有项目默认行(圈了 a、b):来源 project_default、生效行 = 默认行
    default_row = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a", "t21-b"])
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "project_default"})
    assert out["execConfigId"] == default_row
    assert out["execConfigSource"] == "project_default"
    assert out["schemeValid"] is True
    r = await _preview(client, h, {"scenarioId": sid, "schemeId": scheme_id,
                                   "execConfigMode": "project_default"})
    assert r.json()["execConfigId"] == default_row
    assert r.json()["execConfigSource"] == "project_default"


async def test_no_pin_no_explicit_is_project_default(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """不固定也不选 = 现状:项目默认行(回传 project_default 与默认行 id);
    没有默认行 = 无配置(两键皆空)。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_none", "sc-q04-none")

    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] is None
    assert out["execConfigSource"] is None
    assert out["schemeValid"] is True

    default_row = await _project_default_config(
        await _scenario_project_id(sid), ["t21-a", "t21-b"])
    out = await _precheck(client, h, sid, scheme_id)
    assert out["execConfigId"] == default_row
    assert out["execConfigSource"] == "project_default"


async def test_pinned_config_unusable_fails_closed(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """固定的行当前执行人用不了:不回落项目默认,预检 execConfigError /
    派发 404 同码,话术带处置指引(重新固定或取消固定)。"""
    h, sid, _default = await _t21_pair(client, "q04_stale", "sc-q04-stale")
    uid = await _user_id("q04_stale")
    await register_and_login(client, "q04_stale_other", "pw123456")
    uid_other = await _user_id("q04_stale_other")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    scheme_id = (await _pin(client, h, sid, cfg))["schemeId"]
    async with db_module.SessionLocal() as s:      # 配置行换了主人(执行人用不了)
        await s.execute(sa.update(ExecConfig).where(ExecConfig.id == cfg)
                        .values(principal_id=uid_other))
        await s.commit()

    out = await _precheck(client, h, sid, scheme_id)
    assert out["schemeValid"] is False
    assert out["execConfigError"]["code"] == "exec_config_not_found"
    assert "方案固定的执行配置不可用" in out["execConfigError"]["message"]
    assert out["execConfigId"] is None and out["execConfigSource"] is None

    status, det = await _dispatch_error(
        client, h, _run_payload(scenarioId=sid, schemeId=scheme_id,
                                dataSetIds=[]))
    assert status == 404
    assert det["code"] == out["execConfigError"]["code"]
    assert det["message"] == out["execConfigError"]["message"]

    # 明确「跟随项目默认」可以绕过失效的固定
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigMode": "project_default"})
    assert out["schemeValid"] is True
    assert out["execConfigError"] is None


async def test_mode_and_id_mutually_exclusive(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """``execConfigMode=project_default`` 与 ``execConfigId`` 同发:预检 /
    派发 / 预览都是 422 exec_config_invalid;预览只收 project_default。"""
    h, sid, scheme_id = await _t21_pair(client, "q04_x", "sc-q04-x")
    uid = await _user_id("q04_x")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    both = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg,
            "execConfigMode": "project_default"}

    r = await client.post("/api/run/precheck", headers=h, json=[both])
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg,
        execConfigMode="project_default"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await _preview(client, h, both)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"
    r = await _preview(client, h, {"scenarioId": sid, "schemeId": scheme_id,
                                   "execConfigMode": "auto"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_invalid"


async def test_snapshot_records_scheme_source(client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
                                              monkeypatch):
    """执行快照 ``config_json``:按方案固定跑的执行记 execConfigId(固定的
    行)与 execConfigSource=scheme。"""
    h, sid, _default = await _t21_pair(client, "q04_snap", "sc-q04-snap")
    uid = await _user_id("q04_snap")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a", "t21-b"]}])
    scheme_id = (await _pin(client, h, sid, cfg))["schemeId"]

    cap = await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])
    assert cap
    from app.models.execution import Execution

    async with db_module.SessionLocal() as s:
        cfg_json = (await s.execute(sa.select(Execution.config_json).where(
            Execution.id == r.json()["executionId"]))).scalar_one()
    assert cfg_json["execConfigId"] == cfg
    assert cfg_json["execConfigSource"] == "scheme"


# ── 复制 / 处置 / 资产包 ──────────────────────────────────────────


async def test_copy_strips_pin(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """复制恒剥固定:副本 = 新建,运行时跟副本所属项目的默认行。"""
    h, sid, _default = await _t21_pair(client, "q04_copy", "sc-q04-copy")
    uid = await _user_id("q04_copy")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    made = await _pin(client, h, sid, cfg)
    dst = "sc-q04-copy-dst"
    await _scenario(client, h, dst, ["t21-a"])

    async with db_module.SessionLocal() as s:
        await scheme_store.ensure_default_scheme(s, dst, commit=False)
        mapping = await scheme_store.copy_schemes(s, sid, dst)
        await s.commit()
    copy = await _scheme_row(dst, mapping[made["schemeId"]])
    assert copy.exec_config_id is None
    assert copy.repair_status == "ready"


async def test_release_scheme_pins_helper(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """处置解离的落点函数:只解离引用指定主体**全部**个人配置的方案(主体
    的配置行一起删,固定它们的方案一起解离),revision + 1;固定着项目配置
    的方案不动;幂等。"""
    h, sid, _default = await _t21_pair(client, "q04_rel", "sc-q04-rel")
    uid = await _user_id("q04_rel")
    cfg = await _cfg_named(uid, "解离", ["t21-a"])
    cfg2 = await _cfg_named(uid, "解离二", ["t21-b"])
    async with db_module.SessionLocal() as s:
        keep_row = ExecConfig(project_id=await _scenario_project_id(sid),
                              name="保留", payload={"systems": []})
        s.add(keep_row)
        await s.commit()
        keep = keep_row.id
    await _pin(client, h, sid, cfg, name="固定一")
    sid2 = "sc-q04-rel-2"
    await _scenario(client, h, sid2, ["t21-a"])
    await _pin(client, h, sid2, cfg2, name="固定二")
    await _pin(client, h, sid, keep, name="保留")

    async with db_module.SessionLocal() as s:
        # 按项目解除:引用的不是这些配置,零命中
        assert await exec_config_svc.release_scheme_pins(s, project_ids=[-1]) == 0
        assert await exec_config_svc.release_scheme_pins(s, principal_id=uid) == 2
        rows = (await s.execute(sa.select(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id.in_([sid, sid2])))).scalars().all()
        assert all(r.exec_config_id is None for r in rows
                   if r.name in ("固定一", "固定二"))
        assert all(r.revision == 2 for r in rows if r.name in ("固定一", "固定二"))
        assert next(r for r in rows if r.name == "保留").exec_config_id == keep
        assert next(r for r in rows if r.name == "保留").revision == 1
        assert await exec_config_svc.release_scheme_pins(s, principal_id=uid) == 0


async def test_user_disposal_releases_pins(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """删号(转让):被迁走场景的方案固定着的个人配置随主体删除 —— 固定
    先解离(NULL + revision + 1),处置 204 不撞外键;审计带解离数。"""
    victim_name, keeper_name, admin_name = (
        "q04_victim", "q04_keeper", "q04_admin")
    victim_h = await register_and_login(client, victim_name, "pw123456")
    await register_and_login(client, keeper_name, "pw123456")
    keeper_id = await _user_id(keeper_name)
    admin_h = await register_and_login_as(client, admin_name, "pw123456",
                                           role="super_admin")
    victim_id = await _user_id(victim_name)
    sid = "sc-q04-disposal"
    await _scenario(client, victim_h, sid, ["t21-a"])
    cfg = await _config(victim_id, [{"service": SVC, "aliases": ["t21-a"]}])
    made = await _pin(client, victim_h, sid, cfg)

    r = await client.request(
        "DELETE", f"/api/users/{victim_id}", headers=admin_h,
        json={"disposal": "transfer", "transfer_to": keeper_id})
    assert r.status_code == 204, r.text

    row = await _scheme_row(sid, made["schemeId"])
    assert row.exec_config_id is None
    assert row.revision == made["revision"] + 1
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(sa.func.count()).select_from(
            ExecConfig).where(ExecConfig.id == cfg))).scalar_one() == 0
    r = await client.get("/api/admin/audit-logs", headers=admin_h)
    assert r.status_code == 200, r.text
    deletes = [it for it in r.json()["items"] if it["action"] == "user.delete"]
    assert deletes and deletes[0]["detail"]["released_scheme_pins"] == 1


async def test_asset_bundle_carries_ref_and_repoints(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """资产包只带固定引用(归属层 + 名称),不带配置内容;恢复按目标项目 /
    导入人的同名配置重指,找不到就不固定(不阻断),报告带两份计数。"""
    h, sid, _default = await _t21_pair(client, "q04_imp", "sc-q04-imp")
    uid = await _user_id("q04_imp")
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=uid, name="固定用配置",
                         payload={"systems": [{"service": SVC,
                                               "aliases": ["t21-a"]}]})
        s.add(cfg)
        await s.commit()
        cfg_id = cfg.id
        space = await default_space_id(s, uid)
        await s.commit()
    made = await _pin(client, h, sid, cfg_id, name="带固定")

    bundle = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                               headers=h)).json()
    entry = next(x for x in bundle["schemes"]
                 if x["schemeId"] == made["schemeId"])
    assert entry["execConfigRef"] == {
        "scope": "personal", "name": "固定用配置", "principalId": uid}
    assert "systems" not in str(entry["execConfigRef"])

    # 同人同空间恢复:按名找到本人同名个人配置 → 固定恢复
    r = await client.post(f"/api/projects/{space}/asset-bundles",
                          headers=h, json=bundle)
    assert r.status_code == 201, r.text
    report = r.json()
    assert report["restoredExecConfigPins"] == 1
    assert report["unresolvedExecConfigPins"] == []
    restored = next(x for x in report["schemeIds"]
                    if x != report["defaultSchemeId"])
    row = await _scheme_row(report["scenarioId"], restored)
    assert row.exec_config_id == cfg_id

    # 包里的引用名在目标侧不存在:不阻断,方案不固定,报告逐条点名原因
    import copy as _copy

    ghost = _copy.deepcopy(bundle)
    ghost["packageId"] = "q04-ghost-package"
    for x in ghost["schemes"]:
        if x.get("execConfigRef"):
            x["execConfigRef"] = {"scope": "personal", "name": "不存在的配置",
                                  "principalId": uid}
    r = await client.post(f"/api/projects/{space}/asset-bundles",
                          headers=h, json=ghost)
    assert r.status_code == 201, r.text
    report = r.json()
    assert report["restoredExecConfigPins"] == 0
    assert len(report["unresolvedExecConfigPins"]) == 1
    row = await _scheme_row(report["scenarioId"],
                            report["unresolvedExecConfigPins"][0])
    assert row.exec_config_id is None
    assert report["execConfigPinIssues"] == [
        {"schemeId": row.scheme_id, "scope": "personal", "reason": "no_match"}]


async def _project_with_scenario(client, owner: str, member: str, *,
                                 sid: str) -> tuple[int, dict, dict, int, int]:
    """普通项目(admin ``owner`` + member ``member``)与项目内一个空场景。
    返回 (项目 id, 属主请求头, 成员请求头, 属主 id, 成员 id)。"""
    await register_and_login(client, owner, "pw123456")
    await register_and_login(client, member, "pw123456")
    pid = await mk_normal_project(f"np-{sid}", {owner: "admin", member: "member"})
    h_o = await register_and_login(client, owner, "pw123456")
    h_m = await register_and_login(client, member, "pw123456")
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_o,
                          json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    return pid, h_o, h_m, await _user_id(owner), await _user_id(member)


def _ref_of(bundle: dict, scheme_id: str) -> dict:
    return next(x for x in bundle["schemes"]
                if x["schemeId"] == scheme_id)["execConfigRef"]


async def _restore(client, h, project_id: int, bundle: dict, tag: str) -> dict:
    """换一个包标识再恢复(同包同目标是幂等重放,不重新导入)。"""
    body = {**bundle, "packageId": f"q04-{tag}-{uuid4().hex[:8]}"}
    r = await client.post(f"/api/projects/{project_id}/asset-bundles",
                          headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _non_default_scheme_id(report: dict) -> str:
    return next(x for x in report["schemeIds"] if x != report["defaultSchemeId"])


async def test_bundle_does_not_carry_others_personal_config_name(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """方案固定的是属主的个人配置:属主导出带名称与归属人;有场景读权的
    成员导出,看不到那份个人配置 —— 引用只留痕、不带名称(包里别处也不
    出现这个名字)。成员把包恢复到自己的空间:不固定(成员自己恰有同名
    配置也不接),报告点名哪个方案、为什么。"""
    sid = "sc-q04-vis"
    _pid, h_o, h_m, uid_o, uid_m = await _project_with_scenario(
        client, "q04_vis_o", "q04_vis_m", sid=sid)
    cfg = await _cfg_named(uid_o, "属主回归专用", ["t21-a"])
    made = await _pin(client, h_o, sid, cfg, name="带固定")
    await _cfg_named(uid_m, "属主回归专用", ["t21-a"])      # 成员自己的同名配置

    own = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                            headers=h_o)).json()
    assert _ref_of(own, made["schemeId"]) == {
        "scope": "personal", "name": "属主回归专用", "principalId": uid_o}
    theirs = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                               headers=h_m)).json()
    assert _ref_of(theirs, made["schemeId"]) == {
        "scope": "personal", "unresolved": "not_visible"}
    assert "属主回归专用" not in json.dumps(theirs, ensure_ascii=False)

    async with db_module.SessionLocal() as s:
        space_m = await default_space_id(s, uid_m)
    report = await _restore(client, h_m, space_m, theirs, "vis")
    restored = _non_default_scheme_id(report)
    assert (await _scheme_row(report["scenarioId"], restored)).exec_config_id is None
    assert report["restoredExecConfigPins"] == 0
    assert report["unresolvedExecConfigPins"] == [restored]
    assert report["execConfigPinIssues"] == [
        {"schemeId": restored, "scope": "personal", "reason": "not_visible"}]

    # 对照:属主自己恢复自己的包 → 按名接回自己的那份
    async with db_module.SessionLocal() as s:
        space_o = await default_space_id(s, uid_o)
    report = await _restore(client, h_o, space_o, own, "vis-own")
    restored = _non_default_scheme_id(report)
    assert (await _scheme_row(report["scenarioId"], restored)).exec_config_id == cfg
    assert report["restoredExecConfigPins"] == 1
    assert report["unresolvedExecConfigPins"] == [] and report["execConfigPinIssues"] == []


async def test_bundle_personal_ref_never_relinks_for_another_importer(
        client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """属主导出的包(引用带名称与归属人)由别人导入:不接到导入人自己的
    同名配置上(同名不同人 = 另一套配置),报告点名 not_yours。升级前导出的
    包没记归属人 —— 同样不接。"""
    sid = "sc-q04-yours"
    _pid, h_o, h_m, _uid_o, uid_m = await _project_with_scenario(
        client, "q04_yr_o", "q04_yr_m", sid=sid)
    cfg = await _cfg_named(_uid_o, "跨人同名", ["t21-a"])
    await _pin(client, h_o, sid, cfg, name="带固定")
    mine = await _cfg_named(uid_m, "跨人同名", ["t21-a"])
    own = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                            headers=h_o)).json()
    async with db_module.SessionLocal() as s:
        space_m = await default_space_id(s, uid_m)

    report = await _restore(client, h_m, space_m, own, "yours")
    restored = _non_default_scheme_id(report)
    row = await _scheme_row(report["scenarioId"], restored)
    assert row.exec_config_id is None, "别人的个人配置不接到导入人的同名配置上"
    assert mine != row.exec_config_id
    assert report["execConfigPinIssues"] == [
        {"schemeId": restored, "scope": "personal", "reason": "not_yours"}]

    legacy = {**own, "packageId": "q04-legacy"}
    for x in legacy["schemes"]:
        x.pop("principalId", None)          # 升级前导出的包:没记归属人
    report = await _restore(client, h_m, space_m, legacy, "legacy")
    restored = _non_default_scheme_id(report)
    assert (await _scheme_row(report["scenarioId"], restored)).exec_config_id is None
    assert report["execConfigPinIssues"][0]["reason"] == "not_yours"


async def test_bundle_project_config_ref_follows_read_access(
        client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """方案固定的是项目配置:对项目配置有读面的成员导出带名称;恢复接到
    目标项目的同名项目配置(没有唯一同名行 = no_match,点名)。看不到这个
    项目配置的人(非成员)导出引用只留痕。"""
    sid = "sc-q04-pcfg"
    pid, h_o, h_m, _uid_o, uid_m = await _project_with_scenario(
        client, "q04_pc_o", "q04_pc_m", sid=sid)
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(project_id=pid, name="项目回归", payload={
            "systems": [{"service": SVC, "aliases": ["t21-a"]}]})
        s.add(cfg)
        await s.commit()
        cfg_id = cfg.id
        space_m = await default_space_id(s, uid_m)
    made = await _pin(client, h_o, sid, cfg_id, name="带固定")

    bundle = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                               headers=h_m)).json()
    assert _ref_of(bundle, made["schemeId"]) == {"scope": "project", "name": "项目回归"}

    report = await _restore(client, h_m, space_m, bundle, "pcfg-none")
    restored = _non_default_scheme_id(report)
    assert (await _scheme_row(report["scenarioId"], restored)).exec_config_id is None
    assert report["execConfigPinIssues"] == [
        {"schemeId": restored, "scope": "project", "reason": "no_match"}]

    async with db_module.SessionLocal() as s:
        same = ExecConfig(project_id=space_m, name="项目回归", payload={
            "systems": [{"service": SVC, "aliases": ["t21-a"]}]})
        s.add(same)
        await s.commit()
        same_id = same.id
        # 非成员:对项目配置没有读面 —— 引用只留痕
        await register_and_login(client, "q04_pc_x", "pw123456")
        outsider = await s.get(User, await _user_id("q04_pc_x"))
        assert await asset_pkg._exec_config_ref(
            s, cfg, outsider, outsider.id) == {
            "scope": "project", "unresolved": "not_visible"}
    report = await _restore(client, h_m, space_m, bundle, "pcfg-same")
    restored = _non_default_scheme_id(report)
    assert (await _scheme_row(report["scenarioId"], restored)).exec_config_id == same_id
    assert report["execConfigPinIssues"] == []


@pytest.mark.parametrize("ref", [
    {"scope": "personal"},                                # 既没有名称也没有留痕
    {"scope": "personal", "unresolved": ""},              # 留痕不能是空串
    {"scope": "personal", "name": "x", "unresolved": "y"},  # 名称与留痕不同时带
    {"scope": "personal", "name": "x", "principalId": 0},
    {"scope": "personal", "name": "x", "principalId": True},
    {"scope": "team", "name": "x"},
])
async def test_bundle_rejects_malformed_exec_config_ref(
        client, plate_mock: PlateMock, ref,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """引用的两种形状之外的写法 422(形状错误不落成 500 或被静默当成能重指)。"""
    h, sid, _default = await _t21_pair(client, "q04_shape", "sc-q04-shape")
    uid = await _user_id("q04_shape")
    cfg = await _cfg_named(uid, "形状用", ["t21-a"])
    made = await _pin(client, h, sid, cfg)
    bundle = (await client.get(f"/api/scenarios/{sid}/asset-bundle",
                               headers=h)).json()
    for x in bundle["schemes"]:
        if x["schemeId"] == made["schemeId"]:
            x["execConfigRef"] = ref
    bundle["packageId"] = "q04-shape-bad"
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, uid)
    r = await client.post(f"/api/projects/{space}/asset-bundles",
                          headers=h, json=bundle)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "asset_bundle_shape_invalid"


# ── 编排单元 / 令牌面 ─────────────────────────────────────────────


async def test_graph_unit_honors_pin(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """编排单元认方案固定(同一个解析入口):固定行按「显式」生效。"""
    h, sid, _default = await _t21_pair(client, "q04_graph", "sc-q04-graph")
    uid = await _user_id("q04_graph")
    cfg = await _config(uid, [{"service": SVC, "aliases": ["t21-a"]}])
    scheme_id = (await _pin(client, h, sid, cfg))["schemeId"]

    async with db_module.SessionLocal() as s:
        resolved = await graph_dispatch.resolve_graph_units(
            s, [{"ref": "u1", "scenarioId": sid, "schemeId": scheme_id}], uid)
        assert resolved[0]["scheme"]["execConfigId"] == cfg
        ctxs = await graph_dispatch.resolve_unit_contexts(s, {}, resolved, uid)
    assert ctxs[0].exec_config_source == "scheme"
    assert ctxs[0].exec_cfg is not None and ctxs[0].exec_cfg.config_id == cfg
    assert ctxs[0].exec_cfg.explicit is True


async def test_token_precheck_follows_pin(client, plate_mock: PlateMock):  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
    """令牌调用方预检:令牌不能带配方,方案固定照样生效(与令牌派发同一
    个解析入口)。"""
    from .inbound_fixtures import mk_user

    await mk_user("q04_tok", role="admin")
    uid = await _user_id("q04_tok")
    env = await _env("q04-tok")
    await _identity("q04-tok-ok", env, "q04_tok-ok")
    await _account(uid, env, "q04_tok-ok")
    await _deploy(env)
    await _instance(env)
    h = await _personal(client, "q04_tok", scope_aliases=("q04-tok-ok",),
                        cred_usernames=("q04_tok-ok",))
    cfg = await _config(uid, [{"service": SVC, "aliases": ["q04-tok-ok"]}])
    sid = "sc-q04-tok"
    async with db_module.SessionLocal() as s:
        await scenario_store.create(
            s, ScenarioDraft.model_validate(_draft(
                sid, steps=[{"kind": "step",
                             "call": {"service": "q04-tok-ok", "method": "GET",
                                      "path": "/x",
                                      "headers": {"Authorization": "${{auth.q04-tok-ok.token}}"}},
                             "request": {"kind": "request", "body": {}},
                             "strategy": []}])),
            owner="q04_tok", owner_id=uid)
        await scheme_store.ensure_default_scheme(s, sid)
        scheme_id = (await s.execute(sa.select(ComposerRunScheme.scheme_id).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True)))).scalar_one()
        await scheme_store.update_scheme(
            s, sid, scheme_id, name=None, payload=None, exec_config_id=cfg)

    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert out["execConfigSource"] == "scheme"
    assert out["execConfigId"] == cfg
    assert out["schemeValid"] is True
