"""执行配置引用组合(第四步第一片,2026-12-27;台账 §3.177)。

一个服务条目可以不直接维护参与者映射,而是引用一份**参与者组合**、只存差异
(解析稿 §1.1)。四个口径(提问未获答复,按推荐落地):

* 两代组合同表:``account_combos.kind`` —— ``service_alias``(原有组合,一条
  一服务,只挂运行方案外键)/ ``participant``(参与者组合:一个系统、每个基础
  服务一条 ``participants``);引用关系 = 条目里的 ``comboRef`` + 关联表
  ``exec_config_combo_refs``;
* 只开放**项目配置行**引用**本项目**的参与者组合;个人配置照旧只能直接配置;
* 引用跟随**最新修订**:预检到发起之间组合变过,``resourceVersion`` 核对
  (409 ``run_resources_changed``);订阅指纹带组合版本;
* 孤立差异(组合删掉了某参与者,配置里对它的覆盖还在)**失败关闭**:那一格按
  「参与者未映射」拦下并点名原因,不拿覆盖值顶上。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import (
    AccountCombo,
    AuthAccount,
    Environment,
    ExecConfig,
    ExecConfigComboRef,
    Service,
    ServiceIdentity,
)
from app.models.execution import Execution
from app.services import account_combo as combo_svc
from app.services import exec_config as exec_config_svc
from app.services import participants

from tests.helpers import make_draft, mk_normal_project, register_and_login
from tests.helpers import wait_until as _wait
from tests.test_access_tokens import _user_id
from tests.test_exec_config_chain import _last_cfg
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _scenario_project_id,
    _step,
)
from tests.test_run_m1_capabilities import _patch_launch_capture, _run_payload
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

A, B, C = "t40-a", "t40-b", "t40-c"          # 三个身份条目,基础服务都是 SVC
STK, STK_SVC = "t40-stk", "t40-stk-svc"      # 另一个基础服务(另一个系统)上的条目
DECL = [{"key": "maker", "display": "制单人", "services": {SVC: ""}},
        {"key": "auditor", "display": "审核人", "services": {SVC: ""}}]
L_MAKER = participants.label_for("maker", SVC)
L_AUD = participants.label_for("auditor", SVC)
GAP_AUD = {"key": "auditor", "display": "审核人", "service": SVC, "label": L_AUD}
DIRECT_A = {"service": SVC, "participants": {"maker": A}}


# ── 布景 ──────────────────────────────────────────────────────────


def _draft(sid: str) -> dict:
    body = make_draft(sid, steps=[_step(L_MAKER), _step(L_AUD)])
    body["definition"]["config"]["participants"] = DECL
    return body


async def _mk_scheme(client, h, sid: str) -> dict:
    """自建方案(不带任何服务绑定:身份全靠执行配置的参与者映射)。"""
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h, json={
        "name": "自建方案", "dataSetSelection": [], "injectionEntryIds": [],
        "serviceBindings": {}, "options": {
            "step_from": None, "step_to": None,
            "n_runs": 1, "parallel": 1, "subscribe": None}})
    assert r.status_code == 201, r.text
    return r.json()


async def _setup(client, username: str, sid: str):
    """用户 + 三个条目(各带账户)+ 部署 + 登录口 + 声明两个参与者、两步各引用
    一个标签的场景 + 自建方案。返回 (请求头, 用户 id, 场景 id, 方案 id,
    场景所属项目 id = 本人的私有空间)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    for alias in (A, B, C):
        await _identity(alias, env, f"{username}-{alias}")
        await _account(uid, env, f"{username}-{alias}")
    await _deploy(env)
    await _instance(env)
    r = await client.post("/api/scenarios", headers=h, json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    scheme = await _mk_scheme(client, h, sid)
    return h, uid, sid, scheme["schemeId"], await _scenario_project_id(sid)


async def _seed_other_service(username: str, uid: int) -> None:
    """另一个基础服务(系统随服务名,与 SVC 不同)上的条目与账户。"""
    from tests.conftest import seed_identity_fixture

    async with db_module.SessionLocal() as s:
        await seed_identity_fixture(
            s, alias=STK, username=f"{username}-{STK}", password="pw123456",
            service=STK_SVC, owner_id=uid, is_default=True)


def _pentries(mapping: dict, service: str = SVC) -> list[dict]:
    return [{"service": service, "participants": dict(mapping)}]


async def _combo(client, h, pid: int, mapping: dict | None = None, *,
                 name: str = "ERP 标准组", kind: str = "participant",
                 entries: list | None = None) -> object:
    body = {"name": name, "kind": kind,
            "entries": entries if entries is not None
            else _pentries(mapping if mapping is not None else {"maker": A})}
    return await client.post(f"/api/projects/{pid}/account-combos",
                             headers=h, json=body)


def _ref(combo_id: int, overrides: dict | None = None, *,
         service: str = SVC) -> dict:
    system = {"service": service, "mode": "reference", "comboRef": combo_id}
    if overrides is not None:
        system["overrides"] = dict(overrides)
    return system


async def _cfg(client, h, pid: int, systems: list, *, name: str = "上海标准回归",
               is_default: bool = False) -> object:
    return await client.post(f"/api/projects/{pid}/exec-configs", headers=h, json={
        "name": name, "systems": systems, "isDefault": is_default})


async def _patch_combo(client, h, pid: int, cid: int, mapping: dict) -> object:
    return await client.patch(f"/api/projects/{pid}/account-combos/{cid}",
                              headers=h, json={"entries": _pentries(mapping)})


async def _patch_cfg(client, h, pid: int, row: dict, systems: list) -> object:
    return await client.patch(
        f"/api/projects/{pid}/exec-configs/{row['id']}", headers=h, json={
            "expectedRevision": row["revision"], "systems": systems})


async def _refs_of(config_id: int) -> list[tuple]:
    async with db_module.SessionLocal() as s:
        return sorted((await s.execute(sa.select(
            ExecConfigComboRef.service, ExecConfigComboRef.combo_id).where(
            ExecConfigComboRef.exec_config_id == config_id))).all())


async def _choice(config_id: int, uid: int, pid: int):
    async with db_module.SessionLocal() as s:
        return await exec_config_svc.load_choice(s, uid, pid, config_id)


async def _precheck(client, h, sid: str, scheme_id: str, cfg_id: int | None = None,
                    **extra) -> dict:
    item: dict = {"scenarioId": sid, "schemeId": scheme_id}
    if cfg_id is not None:
        item["execConfigId"] = cfg_id
    item.update(extra)
    return await _precheck_item(client, h, item)


async def _account_id(uid: int, username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(AuthAccount.id).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == username))).scalar_one()


# ── 一、组合侧:参与者组合的形状、校验与原有路径的守卫 ──────────────


async def test_participant_combo_create_list_view(client, fresh_db):
    h, _uid, _sid, _scheme, pid = await _setup(client, "cr_c", "sc-cr-c")
    r = await _combo(client, h, pid, {"maker": A, "auditor": B})
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["kind"] == "participant"
    assert row["entries"] == [
        {"service": SVC, "participants": {"maker": A, "auditor": B}}]
    assert row["revision"] == 1 and row["isDefault"] is False
    assert row["configReferenceCount"] == 0 and row["configs"] == []
    # 能力位如实:参与者组合没有「设默认」(端点 422),改与删照旧
    assert row["capabilities"]["setDefault"] is False
    assert row["capabilities"]["edit"] is True
    # 所属系统(第四步第二片):参与者组合带 —— 列表 / 编辑框按它分组与筛选,
    # 不用再去主档反查(保存时校验「全部条目同一系统」算出来的那一个)
    assert row["system"] == SVC

    # 原有组合照旧:不带 kind 就是 service_alias,一条一服务
    r = await _combo(client, h, pid, name="旧组", kind="service_alias",
                     entries=[{"service": SVC, "alias": A}])
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "service_alias"
    assert r.json()["entries"] == [{"service": SVC, "alias": A}]
    assert r.json()["capabilities"]["setDefault"] is True
    assert "system" not in r.json()          # 原有组合不带这个键

    r = await client.get(
        f"/api/projects/{pid}/account-combos?kind=participant", headers=h)
    assert [c["name"] for c in r.json()] == ["ERP 标准组"]
    assert r.json()[0]["capabilities"]["setDefault"] is False      # 列表的批量位同款
    assert r.json()[0]["system"] == SVC                             # 列表同款
    cid = r.json()[0]["id"]
    assert (await client.get(
        f"/api/projects/{pid}/account-combos/{cid}",
        headers=h)).json()["system"] == SVC                        # 详情同款
    r = await client.get(
        f"/api/projects/{pid}/account-combos?kind=service_alias", headers=h)
    assert [c["name"] for c in r.json()] == ["旧组"]
    assert "system" not in r.json()[0]


async def test_participant_combo_entry_validation(client, fresh_db):
    h, uid, _sid, _scheme, pid = await _setup(client, "cr_v", "sc-cr-v")
    await _seed_other_service("cr_v", uid)
    cases = [
        (_pentries({"maker": A}) + _pentries({"keeper": STK}, STK_SVC),
         "account_combo_cross_system"),                   # 跨了两个系统
        (_pentries({"maker": A}) + _pentries({"auditor": B}),
         "account_combo_entry_invalid"),                  # 同一服务两条
        ([{"service": SVC, "alias": A}],
         "account_combo_entry_invalid"),                  # 没带参与者
        (_pentries({"bad-key": A}), "participant_key_invalid"),
        (_pentries({"maker": "ghost-entry"}), "slot_alias_unknown"),
        (_pentries({"maker": STK}), "slot_alias_mismatch"),
    ]
    for i, (entries, code) in enumerate(cases):
        r = await _combo(client, h, pid, name=f"组-{i}", entries=entries)
        assert r.status_code == 422, (code, r.text)
        assert r.json()["detail"]["code"] == code, (code, r.text)


async def test_participant_combo_needs_at_least_one_entry(client, fresh_db):
    """一条条目都不带的参与者组合是 422 域码,不是 500(自评审一轮 P1:条目
    校验末尾无条件取首条)。创建与整体替换的 PATCH 同口径;PATCH 被拒之后
    原条目还在。"""
    h, _uid, _sid, _scheme, pid = await _setup(client, "cr_e", "sc-cr-e")
    r = await _combo(client, h, pid, entries=[])
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "account_combo_entry_invalid"
    cid = (await _combo(client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    r = await client.patch(f"/api/projects/{pid}/account-combos/{cid}",
                           headers=h, json={"entries": []})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "account_combo_entry_invalid"
    r = await client.get(f"/api/projects/{pid}/account-combos/{cid}", headers=h)
    assert r.json()["entries"] == [
        {"service": SVC, "participants": {"maker": A, "auditor": B}}]
    assert r.json()["revision"] == 1


async def test_participant_combo_revision_follows_entries(client, fresh_db):
    h, _uid, _sid, _scheme, pid = await _setup(client, "cr_r", "sc-cr-r")
    cid = (await _combo(client, h, pid)).json()["id"]
    r = await _patch_combo(client, h, pid, cid, {"maker": A})      # 内容没变
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    r = await _patch_combo(client, h, pid, cid, {"maker": A, "auditor": B})
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 2
    assert r.json()["entries"][0]["participants"] == {"maker": A, "auditor": B}


async def test_participant_combo_is_not_for_schemes(client, fresh_db):
    """参与者组合只给执行配置引用:方案绑它 422,设默认 422。"""
    h, _uid, sid, _scheme, pid = await _setup(client, "cr_s", "sc-cr-s")
    cid = (await _combo(client, h, pid)).json()["id"]
    r = await client.post(f"/api/scenarios/{sid}/run-schemes", headers=h, json={
        "name": "绑组合", "dataSetSelection": [], "injectionEntryIds": [],
        "serviceBindings": {}, "accountComboId": cid, "options": {
            "step_from": None, "step_to": None, "n_runs": 1,
            "parallel": 1, "subscribe": None}})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "account_combo_kind_mismatch"
    r = await client.post(
        f"/api/projects/{pid}/account-combos/{cid}/set-default", headers=h)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "account_combo_kind_mismatch"


async def test_probe_context_tells_the_two_generations_apart(client, fresh_db):
    """探测带 ``kind``(评审一轮:此前这个入参收了不用):同名、同代次、条目
    一致才算可复用;原有组合的草稿撞上同名的参与者组合只算重名;未知的
    kind 是 422,不是悄悄按原有组合算。"""
    h, _uid, _sid, _scheme, pid = await _setup(client, "cr_p", "sc-cr-p")
    await _combo(client, h, pid, {"maker": A})          # 参与者组合「ERP 标准组」
    probe = f"/api/projects/{pid}/account-combos/probe-context"
    r = await client.post(probe, headers=h, json={
        "name": "ERP 标准组", "kind": "participant",
        "entries": _pentries({"maker": A})})
    assert r.status_code == 200, r.text
    assert (r.json()["nameExists"], r.json()["exactMatch"]) == (True, True)
    r = await client.post(probe, headers=h, json={
        "name": "ERP 标准组", "entries": [{"service": SVC, "alias": A}]})
    assert r.status_code == 200, r.text
    assert (r.json()["nameExists"], r.json()["exactMatch"]) == (True, False)
    r = await client.post(probe, headers=h, json={
        "name": "ERP 标准组", "kind": "widget", "entries": _pentries({"maker": A})})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "account_combo_kind_invalid"


# ── 二、执行配置写面:引用模式的闸与关联表 ────────────────────────


async def test_project_config_references_combo(client, fresh_db):
    h, uid, _sid, _scheme, pid = await _setup(client, "rf_ok", "sc-rf-ok")
    cid = (await _combo(client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    r = await _cfg(client, h, pid, [_ref(cid, {"auditor": C})])
    assert r.status_code == 201, r.text
    row = r.json()
    # 回包 = 落库的形状:三个新键只在引用时带,其余与存量条目相同
    assert row["systems"] == [{"service": SVC, "aliases": [], "bindings": {},
                               "carryOverrides": {}, "carryRemovals": [],
                               "mode": "reference", "comboRef": cid,
                               "overrides": {"auditor": C}}]
    assert await _refs_of(row["id"]) == [(SVC, cid)]
    choice = await _choice(row["id"], uid, pid)
    assert choice.participants == {SVC: {"maker": A, "auditor": C}}
    # 引用本身不打开白名单:与等价的直接配置(没圈 aliases)同一行为 ——
    # 否则一改成引用,场景里别的身份全被 identity_not_circled 拦住
    assert choice.circled == frozenset()
    info = choice.combo_refs[SVC]
    assert (info.combo_id, info.revision) == (cid, 1)
    assert info.inherited == {"maker": A, "auditor": B}
    assert info.overrides == {"auditor": C} and info.orphans == ()

    # 配置圈了身份(白名单生效):继承与覆盖到的条目视同圈定 —— 引用条目
    # 没法把继承来的条目逐个写进 aliases,不并入就全被 identity_not_circled 拦住
    r = await _cfg(client, h, pid, [dict(_ref(cid, {"auditor": C}), aliases=[B])],
                   name="圈定版")
    assert r.status_code == 201, r.text
    assert (await _choice(r.json()["id"], uid, pid)).circled == {A, B, C}


async def test_personal_config_cannot_reference(client, fresh_db):
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_p", "sc-rf-p")
    cid = (await _combo(client, h, pid)).json()["id"]
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": "个人", "systems": [_ref(cid)]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "exec_config_reference_scope"


async def test_reference_and_direct_mapping_are_exclusive(client, fresh_db):
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_x", "sc-rf-x")
    cid = (await _combo(client, h, pid)).json()["id"]
    both = dict(_ref(cid), participants={"maker": A})
    for systems in ([both],
                    [{"service": SVC, "comboRef": cid}],
                    [{"service": SVC, "overrides": {"maker": A}}],
                    [{"service": SVC, "mode": "reference"}]):   # 引用却不说是哪份
        r = await _cfg(client, h, pid, systems)
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "exec_config_reference_conflict"


async def test_reference_write_gates(client, fresh_db):
    h, uid, _sid, _scheme, pid = await _setup(client, "rf_g", "sc-rf-g")
    await _seed_other_service("rf_g", uid)
    good = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    legacy = (await _combo(
        client, h, pid, name="旧组", kind="service_alias",
        entries=[{"service": SVC, "alias": A}])).json()["id"]
    elsewhere = (await _combo(
        client, h, pid, name="只有库存",
        entries=[{"service": STK_SVC, "participants": {"keeper": STK}}]
    )).json()["id"]
    # 同区校验:别的项目(普通项目,本人是管理员)里的组合不可引用
    other_project = await mk_normal_project("rf_g", members={"rf_g": "admin"})
    foreign = (await _combo(
        client, h, other_project, name="别的项目的组")).json()["id"]
    cases = [
        (_ref(999999), "exec_config_combo_not_found"),       # 不存在
        (_ref(foreign), "exec_config_combo_not_found"),      # 别的项目(同区)
        (_ref(legacy), "exec_config_combo_kind"),            # 原有组合
        (_ref(elsewhere), "exec_config_combo_service"),      # 组合没这个服务
        (_ref(good, {"ghost": C}), "exec_config_override_orphaned"),
        (_ref(good, {"auditor": "ghost-entry"}), "slot_alias_unknown"),
        (_ref(good, {"auditor": STK}), "slot_alias_mismatch"),
        (_ref(good, {"bad-key": C}), "participant_key_invalid"),
    ]
    for system, code in cases:
        r = await _cfg(client, h, pid, [system])
        assert r.status_code == 422, (code, r.text)
        assert r.json()["detail"]["code"] == code, (code, r.text)


async def test_patch_rewrites_refs_copy_gets_its_own_delete_cascades(
    client, fresh_db,
):
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_t", "sc-rf-t")
    c1 = (await _combo(client, h, pid)).json()["id"]
    c2 = (await _combo(client, h, pid, name="组二",
                       entries=_pentries({"maker": A, "auditor": B}))).json()["id"]
    row = (await _cfg(client, h, pid, [_ref(c1)])).json()
    assert await _refs_of(row["id"]) == [(SVC, c1)]

    # PATCH 整包替换:关联表跟着换
    row = (await _patch_cfg(client, h, pid, row, [_ref(c2)])).json()
    assert await _refs_of(row["id"]) == [(SVC, c2)]
    # 复制:副本自己成行
    r = await client.post(
        f"/api/projects/{pid}/exec-configs/{row['id']}/copy",
        headers=h, json={"name": "副本"})
    assert r.status_code == 201, r.text
    copy_id = r.json()["id"]
    assert await _refs_of(copy_id) == [(SVC, c2)]
    # 转回直接配置:关联行清掉
    row = (await _patch_cfg(client, h, pid, row, [DIRECT_A])).json()
    assert await _refs_of(row["id"]) == []
    # 删配置行:关联行随行带走
    r = await client.delete(f"/api/projects/{pid}/exec-configs/{copy_id}",
                            headers=h)
    assert r.status_code == 204, r.text
    assert await _refs_of(copy_id) == []


async def test_delete_referenced_combo_is_409_then_freed(client, fresh_db):
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_d", "sc-rf-d")
    cid = (await _combo(client, h, pid)).json()["id"]
    row = (await _cfg(client, h, pid, [_ref(cid)])).json()
    r = await client.get(f"/api/projects/{pid}/account-combos/{cid}", headers=h)
    assert r.json()["configReferenceCount"] == 1
    assert r.json()["configs"] == [{"configId": row["id"],
                                    "configName": row["name"],
                                    "services": [SVC]}]
    r = await client.delete(f"/api/projects/{pid}/account-combos/{cid}",
                            headers=h)
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "account_combo_in_use"
    assert det["configs"][0]["configId"] == row["id"] and det["schemes"] == []
    # 列表的被引用计数同样带上
    r = await client.get(f"/api/projects/{pid}/account-combos", headers=h)
    assert r.json()[0]["configReferenceCount"] == 1

    row = (await _patch_cfg(client, h, pid, row, [DIRECT_A])).json()
    r = await client.delete(f"/api/projects/{pid}/account-combos/{cid}",
                            headers=h)
    assert r.status_code == 204, r.text


async def test_delete_gate_integrity_fallback_names_the_config(
    client, fresh_db, monkeypatch,
):
    """闸漏了的兜底(并发窗口:复核之后、提交之前恰好有一套配置改成引用它):
    库层外键 ``fk_exec_config_combo_refs_combo`` 在 ``delete_combo`` 的 flush
    上报 IntegrityError —— 同样收口成 409 ``account_combo_in_use``,清单照带,
    不是 500。用「闸看不清」模拟这个窗口。"""
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_fb", "sc-rf-fb")
    cid = (await _combo(client, h, pid)).json()["id"]
    row = (await _cfg(client, h, pid, [_ref(cid)])).json()

    # 闸那一次看不清(窗口);兜底里重查清单那一次照常
    real = combo_svc.referencing_configs
    seen = {"n": 0}

    async def _blind_once(db, combo_id):
        seen["n"] += 1
        return [] if seen["n"] == 1 else await real(db, combo_id)

    monkeypatch.setattr(combo_svc, "referencing_configs", _blind_once)
    r = await client.delete(f"/api/projects/{pid}/account-combos/{cid}",
                            headers=h)
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "account_combo_in_use"
    assert det["schemes"] == []
    assert det["configs"][0]["configId"] == row["id"]
    # 组合还在(删除没有落库)
    r = await client.get(f"/api/projects/{pid}/account-combos/{cid}", headers=h)
    assert r.status_code == 200, r.text


async def test_private_space_disposal_clears_refs_before_combos(client, fresh_db):
    """私有空间的资产收口(用户删除走这里)按外键依赖序删:组合先于配置行。
    引用它的关联行必须先清 —— 否则 ``fk_exec_config_combo_refs_combo``
    (NO ACTION)让整笔处置回滚、用户删不掉。"""
    from app.services.project_space import dispose_private_assets

    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_ds", "sc-rf-ds")
    cid = (await _combo(client, h, pid)).json()["id"]
    row = (await _cfg(client, h, pid, [_ref(cid)])).json()
    assert await _refs_of(row["id"]) == [(SVC, cid)]
    async with db_module.SessionLocal() as s:
        await dispose_private_assets(s, [pid])
        await s.commit()
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(sa.func.count()).select_from(
            AccountCombo).where(AccountCombo.id == cid))).scalar_one() == 0
    assert await _refs_of(row["id"]) == []


# ── 三、解析:继承 ∪ 覆盖、跟随最新修订、孤立差异、不可用 ──────────


async def test_reference_resolves_inherited_and_overridden(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
    fresh_db,
):
    """预检通过;发起后引擎拿到的 users:制单人 = 继承的条目,审核人 = 覆盖的
    条目;快照记下引用的组合与修订。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id, pid = await _setup(client, "rs_i", "sc-rs-i")
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid, {"auditor": C})])).json()["id"]

    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is True and out["participantGaps"] == [], out
    assert f"c{cid}.1" in out["resourceVersion"]

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    users = cases[0]["config"]["users"]
    assert users[L_MAKER]["username"] == "rs_i-t40-a"
    assert users[L_AUD]["username"] == "rs_i-t40-c"
    snapshot = await _last_cfg()
    assert snapshot["execSlotMap"] == {L_MAKER: A, L_AUD: C}
    assert snapshot["execComboRefs"] == [
        {"service": SVC, "comboId": cid, "revision": 1}]


async def test_default_project_row_expands_references_too(
    client, plate_mock: PlateMock,  # noqa: F811
    fresh_db,
):
    """项目默认行(不显式选定)里的引用同样展开(Q05:默认行的参与者映射生效)。"""
    h, _uid, sid, scheme_id, pid = await _setup(client, "rs_d", "sc-rs-d")
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    r = await _cfg(client, h, pid, [_ref(cid)], is_default=True)
    assert r.status_code == 201, r.text
    out = await _precheck(client, h, sid, scheme_id)
    assert out["schemeValid"] is True and out["participantGaps"] == [], out


async def test_reference_follows_the_latest_combo_revision(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
    fresh_db,
):
    """组合改了:新运行按新映射解析(不钉版本);预检之后组合变过,带着旧
    resourceVersion 发起被 409 run_resources_changed 拦下。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id, pid = await _setup(client, "rs_f", "sc-rs-f")
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid)])).json()["id"]

    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is True, out
    rv_before = out["resourceVersion"]
    r = await _patch_combo(client, h, pid, cid, {"maker": C, "auditor": B})
    assert r.status_code == 200, r.text
    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["resourceVersion"] != rv_before
    assert f"c{cid}.2" in out["resourceVersion"]

    # 带旧版本发起:拦下
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id,
        expectedResourceVersion=rv_before))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "run_resources_changed"

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id,
        expectedResourceVersion=out["resourceVersion"]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][L_MAKER]["username"] == "rs_f-t40-c"


async def test_orphan_override_fails_closed_as_a_gap(
    client, plate_mock: PlateMock,  # noqa: F811
    fresh_db,
):
    """组合删掉了审核人,配置里对审核人的覆盖还在:那一格按「参与者未映射」
    拦下并点名是孤立差异,不拿覆盖值顶上;别的参与者照常。"""
    h, uid, sid, scheme_id, pid = await _setup(client, "rs_o", "sc-rs-o")
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid, {"auditor": C})])).json()["id"]
    r = await _patch_combo(client, h, pid, cid, {"maker": A})   # 组合里没有审核人了
    assert r.status_code == 200, r.text

    choice = await _choice(cfg_id, uid, pid)
    assert choice.combo_refs[SVC].orphans == ("auditor",)
    assert choice.participants == {SVC: {"maker": A}}          # 覆盖没有顶上

    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is False, out
    assert out["participantGaps"] == [dict(GAP_AUD, reason="override_orphaned")]
    # 生效预览的参与者行同款:缺口那一行带 reason,其余行不带这个键
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert r.status_code == 200, r.text
    rows = {p["key"]: p for p in r.json()["participants"]}
    assert rows["auditor"]["identity"] is None
    assert rows["auditor"]["reason"] == "override_orphaned"
    assert "reason" not in rows["maker"]
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "participant_unmapped"
    # 提示把原因说出来(数据里带 reason 之外,人读的那句也要点明):这一格不是
    # 没绑,是配置里的覆盖失效了 —— 处置是删掉这条差异或让组合加回参与者
    assert "覆盖已失效" in det["message"], det
    assert "让组合加回" in det["message"]
    # 阻断原因短语同款(场景集离线校验把它写进条目)
    from app.routers.run_precheck import PrecheckResult, blocking_reasons
    phrase = [t for c, t in blocking_reasons(PrecheckResult.model_validate(out))
              if c == "participant_unmapped"]
    assert len(phrase) == 1 and "覆盖已失效" in phrase[0] and "让组合加回" in phrase[0], phrase
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(Execution.id).where(
            Execution.scenario_id == sid))).scalar_one_or_none() is None

    # 组合把审核人加回来:孤立差异重新变成有效覆盖,同一条可发起
    r = await _patch_combo(client, h, pid, cid, {"maker": A, "auditor": B})
    assert r.status_code == 200, r.text
    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is True and out["participantGaps"] == [], out


async def test_unusable_combo_is_a_context_error(
    client, plate_mock: PlateMock,  # noqa: F811
    fresh_db,
):
    """引用的组合不再是参与者组合(库里直接改的):预检 contextError、派发 409,
    同一个码,带服务与组合坐标。"""
    h, _uid, sid, scheme_id, pid = await _setup(client, "rs_u", "sc-rs-u")
    cid = (await _combo(client, h, pid)).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid)])).json()["id"]
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE account_combos SET kind = 'service_alias' WHERE id = :c"),
            {"c": cid})
        await s.commit()

    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is False, out
    assert out["contextError"]["code"] == "exec_config_combo_unusable"
    assert out["contextError"]["comboId"] == cid
    assert out["contextError"]["service"] == SVC
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_combo_unusable"


async def test_combo_outside_the_config_project_is_unusable(client, fresh_db):
    """读面同样核「组合属于配置所在项目」:写面闸只管保存那一刻。行的 payload
    被别的路径带到别的项目之后,装载不得去解析别项目的组合(那是越区的身份
    映射)—— 按「组合用不了」拒,原因 scope。"""
    h, uid, _sid, _scheme, pid = await _setup(client, "rs_scope", "sc-rs-scp")
    cid = (await _combo(client, h, pid, {"maker": A})).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid)])).json()["id"]
    other = await mk_normal_project("rs_scope", members={"rs_scope": "admin"})
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE exec_configs SET project_id = :p WHERE id = :c"),
            {"p": other, "c": cfg_id})
        await s.commit()
    with pytest.raises(exec_config_svc.ExecConfigComboUnusable) as ei:
        await _choice(cfg_id, uid, other)
    assert ei.value.reason == "scope"
    # 没挪走之前它本来是能用的(对照:不是布景本身装载不了)
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE exec_configs SET project_id = :p WHERE id = :c"),
            {"p": pid, "c": cfg_id})
        await s.commit()
    assert (await _choice(cfg_id, uid, pid)).participants == {SVC: {"maker": A}}


async def test_orphan_reason_survives_an_alias_style_service_key(client, fresh_db):
    """声明用的是别名式服务键(别名 = 登记条目 B,基础服务 SVC):缺口行上的
    reason 按「参与者键 × 基础服务」对 —— 不能因为场景声明写的是别名就丢。"""
    h, _uid, sid, scheme_id, pid = await _setup(client, "rs_oa", "sc-rs-oa")
    l_alias = participants.label_for("auditor", B)
    body = make_draft(sid, steps=[_step(L_MAKER), _step(l_alias, service=B)])
    body["definition"]["config"]["participants"] = [
        {"key": "maker", "display": "制单人", "services": {SVC: ""}},
        {"key": "auditor", "display": "审核人", "services": {B: ""}}]
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid, {"auditor": C})])).json()["id"]
    r = await _patch_combo(client, h, pid, cid, {"maker": A})   # 组合里没有审核人了
    assert r.status_code == 200, r.text

    out = await _precheck(client, h, sid, scheme_id, cfg_id)
    assert out["schemeValid"] is False, out
    assert out["participantGaps"] == [{
        "key": "auditor", "display": "审核人", "service": B,
        "label": l_alias, "reason": "override_orphaned"}]
    # 临时调整顶上那一格:缺口消失,照常可发起(只影响这一格)
    out = await _precheck(client, h, sid, scheme_id, cfg_id, participantOverrides=[
        {"key": "auditor", "service": B, "identity": C}])
    assert out["schemeValid"] is True, out


async def test_copy_reports_a_vanished_combo_as_not_found(client, fresh_db):
    """复制不经引用闸:引用的组合不在了(库里绕过删除闸删的),撞库层外键 ——
    报「组合不存在」(409 同码),不是误报成重名。"""
    h, _uid, _sid, _scheme, pid = await _setup(client, "rf_fk", "sc-rf-fk")
    cid = (await _combo(client, h, pid)).json()["id"]
    row = (await _cfg(client, h, pid, [_ref(cid)])).json()
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "DELETE FROM exec_config_combo_refs WHERE combo_id = :c"), {"c": cid})
        await s.execute(sa.text(
            "DELETE FROM account_combos WHERE id = :c"), {"c": cid})
        await s.commit()
    r = await client.post(
        f"/api/projects/{pid}/exec-configs/{row['id']}/copy",
        headers=h, json={"name": "副本"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "exec_config_combo_not_found", r.text
    # 约束名从 IntegrityError 的哪里取(这套驱动下适配层异常不带名字)、其余
    # 几处同款分派:tests/test_integrity_constraint_name.py(台账 §3.178)


# ── 四、版本、指纹、反查 ──────────────────────────────────────────


async def test_projection_and_fingerprint_carry_the_reference(client, fresh_db):
    h, uid, _sid, _scheme, pid = await _setup(client, "fp_p", "sc-fp-p")
    cid = (await _combo(client, h, pid)).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [_ref(cid, {"maker": B})])).json()["id"]
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.id == cfg_id))).scalar_one()
        projection = exec_config_svc.execution_projection(row)
        choice = await exec_config_svc.load_choice(s, uid, pid, cfg_id)
        block = exec_config_svc.choice_fingerprint_block(choice)
    assert projection["systems"] == [{
        "service": SVC, "aliases": [], "bindings": {}, "carryOverrides": {},
        "carryRemovals": [], "mode": "reference", "comboRef": cid,
        "overrides": {"maker": B}}]
    assert block["combos"] == [{"id": cid, "revision": 1}]
    # 组合改了(配置没动):指纹块跟着变 —— 订阅要重新确认
    r = await _patch_combo(client, h, pid, cid, {"maker": A, "auditor": B})
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        choice2 = await exec_config_svc.load_choice(s, uid, pid, cfg_id)
    assert exec_config_svc.choice_fingerprint_block(choice2)["combos"] == [
        {"id": cid, "revision": 2}]
    # 存量形状(直接配置)的投影不带新键
    legacy = SimpleNamespace(payload={"systems": [{"service": SVC}]})
    assert exec_config_svc.execution_projection(legacy)["systems"] == [{
        "service": SVC, "aliases": [], "bindings": {}, "carryOverrides": {},
        "carryRemovals": []}]
    assert exec_config_svc.choice_fingerprint_block(choice)["combos"] == [
        {"id": cid, "revision": 1}]


async def test_two_entries_on_one_combo_count_once_in_versions(
    client, fresh_db,
):
    """一套配置的两个服务条目引用同一份组合(同系统的两个基础服务):版本
    只记一份 —— ``combo_versions`` 去重,指纹块 ``combos`` 一行(资源版本
    末尾的 ``+c{id}.{修订}`` 同出这一份,不会写两遍);展开按服务各取各的。"""
    SVC2 = "t40-svc2"                      # 与 SVC 同系统的另一个基础服务
    h, uid, _sid, _scheme, pid = await _setup(client, "fp_2", "sc-fp-2")
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.name == "env-fp_2"))).scalar_one()
        s.add(Service(name=SVC2, system=SVC, kind="plate"))
        s.add(ServiceIdentity(alias_name="t40-d", base_service=SVC2, env_id=env,
                              ref_mode="username", ref_username="fp_2-t40-d"))
        await s.commit()
    cid = (await _combo(client, h, pid, entries=[
        {"service": SVC, "participants": {"maker": A}},
        {"service": SVC2, "participants": {"checker": "t40-d"}}])).json()["id"]
    cfg_id = (await _cfg(client, h, pid, [
        _ref(cid), _ref(cid, service=SVC2)])).json()["id"]
    assert await _refs_of(cfg_id) == [(SVC, cid), (SVC2, cid)]

    choice = await _choice(cfg_id, uid, pid)
    assert choice.combo_versions == ((cid, 1),)
    assert choice.participants == {SVC: {"maker": A}, SVC2: {"checker": "t40-d"}}
    assert exec_config_svc.choice_fingerprint_block(choice)["combos"] == [
        {"id": cid, "revision": 1}]


async def test_reverse_references_count_inherited_identities(client, fresh_db):
    """经组合间接用到某个条目的配置,账户的反查里列得出来(仍记执行配置这一种)。
    组合 {制单人: A, 审核人: B},配置把制单人覆盖成 B —— 生效映射只用 B。"""
    h, uid, sid, _scheme, pid = await _setup(client, "rr_i", "sc-rr-i")
    cid = (await _combo(
        client, h, pid, {"maker": A, "auditor": B})).json()["id"]
    r = await _cfg(client, h, pid, [_ref(cid, {"maker": B})], is_default=True)
    assert r.status_code == 201, r.text

    r = await client.get(
        f"/api/auths/{await _account_id(uid, 'rr_i-t40-b')}/references", headers=h)
    assert r.status_code == 200, r.text
    used = {i["aliasName"]: i for i in r.json()["identityRefs"]}
    assert any(v["scenarioId"] == sid for v in used[B]["scenarioRefs"]["visible"])
    # A 被覆盖掉了:这个场景不经这套配置用到它
    r = await client.get(
        f"/api/auths/{await _account_id(uid, 'rr_i-t40-a')}/references", headers=h)
    mine = {i["aliasName"]: i for i in r.json()["identityRefs"]}.get(A)
    assert mine is None or all(
        v["scenarioId"] != sid for v in mine["scenarioRefs"]["visible"])
