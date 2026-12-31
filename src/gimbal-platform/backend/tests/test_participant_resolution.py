"""参与者解析(映射来源第一步后半,2026-12-17;解析稿 §1.1、§5.3、§5.4;
台账 §3.108)。

声明(前半,``tests/test_participants.py``)在这里落到执行链:声明的
「键 × 服务 → 标签」按选定的执行配置行(显式或项目默认)折成身份条目,
写进 ``slot_map`` —— 下游(注入清单、标签、凭证池、硬门、
``resolve_exec_auths`` 改回声明标签、引擎 ``config.users[<标签>]``)
不动。步骤引用了却没有映射的标签是缺口:预检 ``participantGaps`` +
阻断原因 ``participant_unmapped``,派发在硬门之前 409。

* 圈定与令牌范围比对的都是**最终身份**(条目名)—— 解析稿点名的坑:
  未解析的参与者在范围层会被放行(未登记名不参与范围比对);
* 重跑回放 ``execSlotMap`` 快照,不回查配置;
* 声明的标签与登记的身份条目同名(「后登记撞名」)= 阻断,不猜是哪一个;
* 各入口都已接进统一执行上下文(第三步,台账 §3.138、§3.159):场景集两种
  模式与编排图入口见 test_participant_entries,集成链见
  test_integration_participants;``participant_unsupported`` 这个码已退出。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models import Environment, ExecConfig, ServiceIdentity
from app.models.execution import Execution
from app.schemas.scenario_composer import ScenarioDraft
from app.services import participants, scenario_store

from tests.helpers import (
    http_default_space_id,
    make_draft,
    register_and_login,
)
from tests.helpers import (
    wait_until as _wait,
)
from tests.inbound_fixtures import mk_user
from tests.test_access_tokens import _user_id
from tests.test_adhoc_run import _personal, _wait_terminal
from tests.test_exec_config_chain import _last_cfg
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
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
from tests.test_scheme_revision_check import _mk_custom

from ._fanout_stub import _capture_fanout

BOUND = "t24-a"                                   # 方案绑定选中的条目
LABEL = participants.label_for("maker", SVC)      # p-maker-b0-svc
DECL = [{"key": "maker", "display": "制单人", "services": {SVC: ""}}]
GAP = [{"key": "maker", "display": "制单人", "service": SVC, "label": LABEL}]
OTHER = "t24-b"


def _system(mapping: dict | None = None, *, circled: tuple = (BOUND,),
            bindings: dict | None = None) -> dict:
    system = {"service": SVC, "aliases": list(circled), "bindings": bindings or {}}
    if mapping is not None:
        system["participants"] = mapping
    return system


def _draft(sid: str, decl=DECL, *, label: str | None = LABEL,
           service: str = SVC) -> dict:
    """一步引用参与者标签(服务 = 标签对应的服务键,缺省基础服务)。"""
    body = make_draft(sid, steps=[_step(label or BOUND, service=service)])
    body["definition"]["config"]["participants"] = decl
    return body


async def _pair(client, username: str, sid: str, *, extra: tuple = ()):
    """用户 + 条目 t24-a(+ ``extra``)+ 各自账户 + 部署 + 登录口 + 场景
    (一步引用参与者标签)+ 自建方案(绑定 t24-a)。
    返回 (请求头, 用户 id, 场景 id, 方案 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    for alias in (BOUND, *extra):
        await _identity(alias, env, f"{username}-{alias}")
        await _account(uid, env, f"{username}-{alias}")
    await _deploy(env)
    await _instance(env)
    r = await client.post("/api/scenarios", headers=h, json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    scheme = await _mk_custom(client, h, sid)
    return h, uid, sid, scheme["schemeId"]


async def _mk_config(client, h: dict, **kw) -> int:
    """个人执行配置行(显式选定用)。"""
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": "参与者", "systems": [_system(**kw)]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _patch_config(client, h: dict, cfg_id: int, **kw) -> None:
    row = await _cfg_row(cfg_id)
    r = await client.patch(f"/api/exec-configs/{cfg_id}", headers=h, json={
        "expectedRevision": int(row.revision or 0),
        "systems": [_system(**kw)]})
    assert r.status_code == 200, r.text


async def _project_default(project_id: int, **kw) -> int:
    """项目默认执行配置行(不显式选定时的那一行)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(project_id=project_id, name="常设", is_default=True,
                         payload={"systems": [_system(**kw)]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _set_project_default_mapping(project_id: int, mapping: dict) -> None:
    """改项目默认行的参与者映射(令牌面没有 JWT 去 PATCH,直接改行)。"""
    async with db_module.SessionLocal() as s:
        cfg = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.project_id == project_id,
            ExecConfig.is_default.is_(True)))).scalar_one()
        systems = [dict(s) for s in (cfg.payload or {}).get("systems") or []]
        systems[0]["participants"] = mapping
        cfg.payload = {"systems": systems}
        await s.commit()


async def _cfg_row(cfg_id: int) -> ExecConfig:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(ExecConfig).where(ExecConfig.id == cfg_id))).scalar_one()


async def _register_identity(alias: str) -> None:
    """直接登记一个身份条目(「后登记撞名」布景;default-ref)。"""
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).order_by(
            Environment.id.desc()).limit(1))).scalar_one()
        s.add(ServiceIdentity(alias_name=alias, base_service=SVC, env_id=env,
                              ref_mode="default", ref_username=""))
        await s.commit()


async def _preview(client, h: dict, sid: str, scheme_id: str,
                   exec_config_id: int | None = None):
    body = {"scenarioId": sid, "schemeId": scheme_id}
    if exec_config_id is not None:
        body["execConfigId"] = exec_config_id
    return await client.post("/api/runs/preview", headers=h, json=body)


async def _dispatch_error(client, h: dict, payload: dict) -> tuple[int, dict]:
    r = await client.post("/api/runs", headers=h, json=payload)
    assert r.status_code in (403, 404, 409, 422), r.text
    return r.status_code, r.json()["detail"]


async def _no_execution(sid: str) -> None:
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(Execution.id).where(
            Execution.scenario_id == sid))).scalar_one_or_none() is None


# ── 解析:显式配置与项目默认行 ──────────────────────────────────


async def test_explicit_config_resolves_the_participant(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """显式选定的配置里有映射:预检通过、发起成功;引擎拿到的 users 以
    声明标签为键、值是映射到的条目的账户;执行快照的 slotMap 是
    「标签 → 条目名」。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(client, "pr_exp", "sc-pr-exp")
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND})

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out
    assert out["participantGaps"] == []

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    users = cases[0]["config"]["users"]
    assert users[LABEL]["username"] == "pr_exp-t24-a"
    assert (await _last_cfg())["execSlotMap"] == {LABEL: BOUND}


async def test_project_default_row_resolves_too(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """不显式选定 → 项目默认行:参与者映射生效(Q05);批 1(统一换用)
    起同一行里的旧换用 bindings 也生效 —— slotMap = 参与者 ∪ 旧换用,
    步骤引用的 LABEL 先按参与者映射折到 BOUND,BOUND 不被步骤引用、
    其换用条目不进装载。"""
    plate_mock.behaviour = "echo"
    h, uid, sid, scheme_id = await _pair(client, "pr_def", "sc-pr-def")
    # 批 1 起默认行的旧换用也生效:pr_other 是参与装载的身份,须与 BOUND
    # 同环境并有账户(换用目标环境混拼 / 缺账户会被硬门拦)
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.name == "env-pr_def"))).scalar_one()
    async with db_module.SessionLocal() as s:
        # username-ref + 同环境(批 1:换用生效后 pr_other 是装载身份,
        # default-ref 没有默认账户会被硬门拦)
        s.add(ServiceIdentity(alias_name="pr_other", base_service=SVC,
                              env_id=env, ref_mode="username",
                              ref_username="pr_def-pr_other"))
        await s.commit()
    await _account(uid, env, "pr_def-pr_other")
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND},
                           circled=(BOUND, "pr_other"),
                           bindings={BOUND: "pr_other"})

    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert out["schemeValid"] is True, out

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert (await _last_cfg())["execSlotMap"] == {LABEL: BOUND}


# ── 缺口:预检未过、派发 409、补齐后可发起 ─────────────────────


async def test_gap_blocks_precheck_and_dispatch(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """没有映射:预检 participantGaps 点名、schemeValid=false、阻断原因
    participant_unmapped,缺口标签不再报成「条目未登记」;派发 409 同码
    (不建执行);补上映射之后同一条可发起。"""
    from app.routers.run_precheck import PrecheckResult, blocking_reasons

    h, _uid, sid, scheme_id = await _pair(client, "pr_gap", "sc-pr-gap")
    cfg_id = await _mk_config(client, h)            # 有配置、没映射

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False, out
    assert out["participantGaps"] == GAP
    assert out["missingAuths"] == []                 # 不报成「条目未登记」
    assert [c for c, _t in blocking_reasons(
        PrecheckResult.model_validate(out))] == ["participant_unmapped"]

    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "participant_unmapped")
    assert det["participants"] == GAP
    await _no_execution(sid)

    # 补上映射 → 同一条可发起
    await _patch_config(client, h, cfg_id, mapping={"maker": BOUND})
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True and out["participantGaps"] == [], out
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_no_config_at_all_is_a_gap_not_a_crash(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """没有任何执行配置行:同样是缺口(未过 / 409),不是 500。"""
    h, _uid, sid, scheme_id = await _pair(client, "pr_none", "sc-pr-none")
    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert out["schemeValid"] is False and out["participantGaps"] == GAP, out
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "participant_unmapped")


# ── 生效预览 ────────────────────────────────────────────────────


async def test_preview_lists_participants(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """预览带 participants:键 / 显示名 / 服务 / 标签 / 解析到的条目;缺口
    只展示(identity 为 null)不抛。没有参与者的场景不带这个键。
    每行另带步骤、来源、实际账户(第三步第三片):缺口这一行 source /
    account 为 null。"""
    h, _uid, sid, scheme_id = await _pair(client, "pr_pv", "sc-pr-pv")
    cfg_id = await _mk_config(client, h)
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text
    assert r.json()["participants"] == [
        {"key": "maker", "display": "制单人", "service": SVC,
         "label": LABEL, "identity": None,
         "steps": [1], "hooks": [], "source": None, "account": None}]

    await _patch_config(client, h, cfg_id, mapping={"maker": BOUND})
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text
    assert r.json()["participants"][0]["identity"] == BOUND

    # 没有参与者的场景:响应形状不变(不带 participants 键)
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=_draft(
        sid, [], label=None))
    assert r.status_code == 200, r.text
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 200, r.text
    assert "participants" not in r.json()


# ── 圈定按最终身份 ──────────────────────────────────────────────


async def test_circled_compares_the_final_identity(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """映射到的条目不在圈定集 → 预检 notCircled 与派发 409 点名的都是
    最终身份(条目名),不是声明标签;圈进去就过。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_circ", "sc-pr-circ", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": OTHER})   # 没圈 t24-b

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False and out["notCircled"] == [OTHER], out
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"], det["aliases"]) == (
        409, "identity_not_circled", [OTHER])

    await _patch_config(client, h, cfg_id, mapping={"maker": OTHER},
                        circled=(BOUND, OTHER))
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True and out["notCircled"] == [], out


# ── 环境标签按最终身份 ──────────────────────────────────────────


async def test_env_labels_compare_the_final_identity(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """映射到的条目与场景里另一个身份标签不一致 → 预检 envMixed 与派发
    409 env_mixed 点名的都是最终身份(条目名),不是声明标签:环境标签的
    判定在参与者映射并入换用表之后(解析稿 §2「四处」之一)。映射换到
    同标签的条目就过。"""
    other_tag = "pr-env-c"
    tag_b = await _env("env-pr-env-b")
    h, uid, sid, _stale = await _pair(client, "pr_env", "sc-pr-env", extra=(OTHER,))
    await _identity(other_tag, tag_b, "pr_env-c")
    await _account(uid, tag_b, "pr_env-c")
    # 场景里再加一步直引 t24-a(标签 A):与映射到的条目(标签 B)混拼
    body = make_draft(sid, steps=[_step(LABEL), _step(BOUND)])
    body["definition"]["config"]["participants"] = DECL
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text
    scheme_id = (await _mk_custom(client, h, sid, name="两步方案"))["schemeId"]
    cfg_id = await _mk_config(client, h, mapping={"maker": other_tag},
                              circled=(BOUND, other_tag))

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False and out["envMixed"] is True, out
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "env_mixed")
    assert set(det["identities"]) == {BOUND, other_tag}, det

    await _patch_config(client, h, cfg_id, mapping={"maker": OTHER},
                        circled=(BOUND, OTHER))
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True and out["envMixed"] is False, out


# ── 重跑回放 ────────────────────────────────────────────────────


async def test_rerun_replays_the_participant_mapping(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """首发后改映射 → 重跑仍按首发的条目注入(回放 execSlotMap)。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_rr", "sc-pr-rr", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][LABEL]["username"] == "pr_rr-t24-a"

    await _patch_config(client, h, cfg_id, mapping={"maker": OTHER},
                        circled=(BOUND, OTHER))
    r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    assert cases[1]["config"]["users"][LABEL]["username"] == "pr_rr-t24-a"


# ── 令牌范围按最终身份 ──────────────────────────────────────────


async def _token_fixture(client, user: str, decl: list | None = None):
    """令牌面布景。令牌能调用的场景,步骤的服务键是登记过的别名(令牌范围
    的别名有外键约束)—— 参与者按那个服务键声明(maker-entry),执行配置
    行按目录服务存。个人令牌的范围 = maker-entry 的条目与账户。
    ``decl`` = 参与者声明(缺省只有 maker;步骤引用的是 maker 的标签)。
    返回 (请求头, 场景 id, 方案 id, 项目 id)。"""
    await mk_user(user, role="admin")
    uid = await _user_id(user)
    env = await _env(f"env-{user}")
    for alias in ("maker-entry", "other-entry"):
        await _identity(alias, env, f"{user}-{alias}")
        await _account(uid, env, f"{user}-{alias}")
    await _deploy(env)
    await _instance(env)
    sid = f"sc-{user.replace('_', '-')}"
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(_draft(
                sid, decl if decl is not None else [
                    {"key": "maker", "services": {"maker-entry": ""}}],
                label=participants.label_for("maker", "maker-entry"),
                service="maker-entry")),
            owner=user, owner_id=uid)
    h = await _personal(client, user, scope_aliases=("maker-entry",),
                        cred_usernames=(f"{user}-maker-entry",))
    return (h, sid, await _default_scheme_id(sid),
            await _scenario_project_id(sid))


async def test_token_scope_compares_the_final_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """范围比对的是最终身份(解析时把别名式服务键折回它的基础服务去对
    执行配置行):参与者映射到 other-entry、而令牌范围里只有 maker-entry
    的账户 → 403(不折的话未登记的标签不参与范围比对,会被放行);映射回
    maker-entry → 201。"""
    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tok")
    await _project_default(pid, mapping={"maker": "other-entry"},
                           circled=("maker-entry", "other-entry"))

    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert status == 403, det
    assert det["missing"] == [{"kind": "auth", "name": "other-entry", "deleted": False}]

    await _set_project_default_mapping(pid, {"maker": "maker-entry"})
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_token_face_reports_gaps_before_the_scope_gate(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌面没有映射:409 participant_unmapped(与 JWT 面同码,先于范围闸
    与硬门),不建执行。"""
    h, sid, scheme_id, _pid = await _token_fixture(client, "pr_tokgap")
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "participant_unmapped")
    assert det["participants"] == [{
        "key": "maker", "display": "maker", "service": "maker-entry",
        "label": participants.label_for("maker", "maker-entry")}]
    await _no_execution(sid)


async def test_token_face_reports_the_clash_before_the_scope_gate(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌面撞名:409 participant_label_conflict(与 JWT 面同码,先于范围闸
    与硬门),不建执行。"""
    h, sid, scheme_id, _pid = await _token_fixture(client, "pr_tokclash")
    label = participants.label_for("maker", "maker-entry")
    await _register_identity(label)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "participant_label_conflict")
    assert det["labels"] == [label]
    await _no_execution(sid)


async def test_alias_style_service_key_resolves_through_its_base_service(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """JWT 面:步骤的服务键是别名式的时候(别名 = 登记条目 t24-b,基础服务
    b0-svc),参与者按那个服务键声明;执行配置行按目录服务一条 —— 解析时
    把别名折回它的基础服务再对。"""
    plate_mock.behaviour = "echo"
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_alias", "sc-pr-alias", extra=(OTHER,))
    label = participants.label_for("maker", OTHER)
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=_draft(
        sid, [{"key": "maker", "services": {OTHER: ""}}],
        label=label, service=OTHER))
    assert r.status_code == 200, r.text
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND},
                              circled=(BOUND, OTHER))

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out

    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][label]["username"] == "pr_alias-t24-a"
    assert (await _last_cfg())["execSlotMap"] == {label: BOUND}


# ── 后登记撞名 ──────────────────────────────────────────────────


async def test_label_clashing_with_a_registered_identity_is_blocked(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """场景先声明了标签,之后有人登记了同名的身份条目:预检 contextError
    / 派发与生效预览 409 participant_label_conflict —— 不猜是哪一个。"""
    h, _uid, sid, scheme_id = await _pair(client, "pr_clash", "sc-pr-clash")
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND})
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out

    await _register_identity(LABEL)

    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False, out
    assert out["contextError"]["code"] == "participant_label_conflict"
    assert out["contextError"]["labels"] == [LABEL]
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "participant_label_conflict")
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "participant_label_conflict"


async def test_unreferenced_declaration_is_neither_a_gap_nor_a_clash(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """声明了但没有任何步骤引用的标签:没有映射不算缺口(没有人会把它当
    凭证用),与登记条目同名也不算冲突 —— 撞名与缺口都只看被引用的标签。
    被引用的那个照常解析。"""
    h, _uid, sid, scheme_id = await _pair(client, "pr_unref", "sc-pr-unref")
    cfg_id = await _mk_config(client, h, mapping={"maker": BOUND})
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=_draft(
        sid, DECL + [{"key": "auditor", "services": {SVC + "-x": ""}}]))
    assert r.status_code == 200, r.text
    await _register_identity(participants.label_for("auditor", SVC + "-x"))
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out
    assert out["participantGaps"] == []


# ── 复制路径的码 ────────────────────────────────────────────────


async def test_copy_reports_the_participant_code(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """撞名后复制:422 participant_label_conflict(此前落进「其余
    ValueError」→ 409 scenario_id_exists,码不对)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pr_copy", "sc-pr-copy")
    await _register_identity(LABEL)
    pid = await http_default_space_id(client, h)
    r = await client.post(f"/api/projects/{pid}/scenarios/{sid}/copy",
                          headers=h, json={"targetProjectId": pid})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"


# ── 映射目标的当前归属(第七份评审 P1-02:绑定失效)────────────────


async def _repoint(alias: str, base: str | None) -> None:
    """直接改条目的基础服务(模拟管理员重指 external 条目);None = 删掉条目
    (执行配置里的绑定是 JSON,条目的引用计数管不到)。"""
    async with db_module.SessionLocal() as s:
        if base is None:
            await s.execute(sa.delete(ServiceIdentity).where(
                ServiceIdentity.alias_name == alias))
        else:
            await s.execute(sa.update(ServiceIdentity).where(
                ServiceIdentity.alias_name == alias).values(base_service=base))
        await s.commit()


async def test_repointed_target_is_a_stale_binding(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """执行配置保存时校验过「条目属于这个基础服务」,之后条目被重指到别的
    服务:预检 contextError、派发与生效预览 409 participant_binding_stale,
    点名参与者、声明服务、绑定的条目与它现在的服务,提示重新绑定;不建
    执行(不自动换用别的身份)。指回来就过。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_stale", "sc-pr-stale", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": OTHER},
                              circled=(BOUND, OTHER))
    item = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id}
    assert (await _precheck_item(client, h, item))["schemeValid"] is True

    await _repoint(OTHER, "t24-elsewhere")
    out = await _precheck_item(client, h, item)
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == "participant_binding_stale"
    assert "重新绑定" in err["message"] and OTHER in err["message"]
    assert err["bindings"] == [{
        "key": "maker", "display": "制单人", "service": SVC, "label": LABEL,
        "target": OTHER, "now": "t24-elsewhere"}]
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "participant_binding_stale")
    assert det["bindings"] == err["bindings"]
    r = await _preview(client, h, sid, scheme_id, cfg_id)
    assert (r.status_code, r.json()["detail"]["code"]) == (
        409, "participant_binding_stale")
    await _no_execution(sid)

    await _repoint(OTHER, SVC)
    assert (await _precheck_item(client, h, item))["schemeValid"] is True


async def test_deleted_target_is_a_stale_binding(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """绑定的条目被删:同一个码,说「已不存在」(now 为 null);不建执行。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_stale2", "sc-pr-stale2", extra=(OTHER,))
    cfg_id = await _mk_config(client, h, mapping={"maker": OTHER},
                              circled=(BOUND, OTHER))
    await _repoint(OTHER, None)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == "participant_binding_stale"
    assert "已不存在" in err["message"]
    assert err["bindings"][0]["target"] == OTHER
    assert err["bindings"][0]["now"] is None
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[], execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "participant_binding_stale")
    await _no_execution(sid)


async def test_token_face_reports_the_stale_binding_before_the_scope_gate(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌面:绑定失效同样先于范围闸报 409(范围比对那一面与派发走同一个
    解析)。"""
    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tokstale")
    await _project_default(pid, mapping={"maker": "other-entry"},
                           circled=("maker-entry", "other-entry"))
    await _repoint("other-entry", "t24-elsewhere")
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "participant_binding_stale"), det
    assert det["bindings"][0]["now"] == "t24-elsewhere"


# ── 范围比对与派发用同一份映射(第七份评审 P1-03)────────────────


async def test_token_scope_check_and_dispatch_consume_one_mapping(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """范围比对用的映射与派发装载的必须是同一份:范围比对通过之后、派发
    之前执行配置被改(映射从范围内的 maker-entry 换成范围外的
    other-entry)→ 409 exec_config_changed,不建执行。不钉住的话,派发重新
    读配置解析出的是另一个身份 —— 装载的就是没比对过的那个。"""
    from app.services import access_token as at

    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tokpin")
    await _project_default(pid, mapping={"maker": "maker-entry"},
                           circled=("maker-entry", "other-entry"))
    real = at.check_scope

    async def _flip_after_check(db, token, uid, used):
        missing = await real(db, token, uid, used)
        if not missing:
            await _set_project_default_mapping(pid, {"maker": "other-entry"})
        return missing

    monkeypatch.setattr(at, "check_scope", _flip_after_check)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "exec_config_changed"), det
    await _no_execution(sid)


async def test_unreferenced_stale_binding_does_not_block(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """没被步骤引用的参与者,它的映射失效了也不阻断(与缺口、撞名同一
    口径:没人会把它当凭证用);被引用的那个照常解析。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_unrefstale", "sc-pr-unrefstale", extra=(OTHER,))
    cfg_id = await _mk_config(
        client, h, mapping={"maker": BOUND, "auditor": OTHER},
        circled=(BOUND, OTHER))
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=_draft(
        sid, DECL + [{"key": "auditor", "services": {SVC: ""}}]))
    assert r.status_code == 200, r.text
    await _repoint(OTHER, "t24-elsewhere")
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out
    assert out["contextError"] is None


# ── 核对的范围与「比对过」的含义(第八份评审 P1-01 / P2-01)────────


async def test_mapping_added_after_the_scope_check_is_rejected(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """范围比对时还没有映射(空表),比对之后、派发之前配置被改成映射到
    范围外的 other-entry → 409 exec_config_changed,不建执行。空表也是
    「比对过」的结果(比对时没有这个身份);此前空表被当成「没比对过」,
    核对整段跳过 —— 装载的是没比对过的身份。"""
    from app.services import access_token as at

    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tokappear")
    await _project_default(pid, circled=("maker-entry", "other-entry"))
    real = at.check_scope

    async def _map_after_check(db, token, uid, used):
        missing = await real(db, token, uid, used)
        if not missing:
            await _set_project_default_mapping(pid, {"maker": "other-entry"})
        return missing

    monkeypatch.setattr(at, "check_scope", _map_after_check)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "exec_config_changed"), det
    assert det["slots"] == [{
        "label": participants.label_for("maker", "maker-entry"),
        "checked": None, "now": "other-entry"}]
    await _no_execution(sid)


async def test_unreferenced_mapping_changed_after_the_check_is_not_a_conflict(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """一致性核对只比生效映射(被步骤引用的标签):没被步骤引用的 auditor,
    它的映射在比对之后变了,不影响这次执行装载的身份 —— 照常发起,装载的
    仍是比对过的 maker-entry。此前配置行里的整份映射都进核对,这里会误报
    exec_config_changed。"""
    from app.services import access_token as at

    label = participants.label_for("maker", "maker-entry")
    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tokunref", [
        {"key": "maker", "services": {"maker-entry": ""}},
        {"key": "auditor", "services": {"maker-entry": ""}}])
    await _project_default(
        pid, mapping={"maker": "maker-entry", "auditor": "other-entry"},
        circled=("maker-entry", "other-entry"))
    real = at.check_scope

    async def _flip_unreferenced(db, token, uid, used):
        missing = await real(db, token, uid, used)
        if not missing:
            await _set_project_default_mapping(
                pid, {"maker": "maker-entry", "auditor": "maker-entry"})
        return missing

    monkeypatch.setattr(at, "check_scope", _flip_unreferenced)
    plate_mock.behaviour = "echo"
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][label]["username"] == (
        "pr_tokunref-maker-entry")


async def test_mapping_removed_after_the_scope_check_is_rejected(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """评审矩阵的另一头(A→空):范围比对时映射到范围内的 maker-entry,比对
    之后、派发之前映射被拿掉 → 409 exec_config_changed(核对先于缺口检查;
    明细里 checked 是比对过的那个、now 为空),不建执行。"""
    from app.services import access_token as at

    h, sid, scheme_id, pid = await _token_fixture(client, "pr_tokremove")
    await _project_default(pid, mapping={"maker": "maker-entry"},
                           circled=("maker-entry", "other-entry"))
    real = at.check_scope

    async def _remove_after_check(db, token, uid, used):
        missing = await real(db, token, uid, used)
        if not missing:
            await _set_project_default_mapping(pid, {})
        return missing

    monkeypatch.setattr(at, "check_scope", _remove_after_check)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[]))
    assert (status, det["code"]) == (409, "exec_config_changed"), det
    assert det["slots"] == [{
        "label": participants.label_for("maker", "maker-entry"),
        "checked": "maker-entry", "now": None}]
    await _no_execution(sid)


# ── 取数面(映射来源第二步第二片:取数先解析参与者,再判身份)────────


async def _ctx(sid: str, uid: int, **kw):
    """查询取数上下文(查询视图 rows 路由的前提)→ ("ok", ctx) /
    ("err", QueryContextError)。"""
    from app.services import query_context as qc

    async with db_module.SessionLocal() as s:
        user = type("U", (), {"id": uid})()
        try:
            return "ok", await qc.resolve_query_context(
                s, user=user, scenario_id=sid, step_index=0, **kw)
        except qc.QueryContextError as e:
            return "err", e
        finally:
            await s.rollback()


async def test_query_face_resolves_the_participant_before_the_identity(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """步骤的执行人是参与者:请求里的名字是认证标签,不是登记条目 —— 取数
    链按执行链同款把它解析成身份条目(query_alias = 映射到的条目),地址仍按
    步骤的服务键取。没有映射是 409 participant_unmapped(路由面同码),不报
    成「无部署地址」—— 此前标签被当成一个不存在的身份条目:环境链全空 →
    422 deployment_url_missing,指错了去处。"""
    h, uid, sid, _scheme_id = await _pair(client, "pr_query", "sc-pr-query")

    kind, err = await _ctx(sid, uid)
    assert (kind, err.code, err.status) == (
        "err", "participant_unmapped", 409), (kind, getattr(err, "code", None))
    assert "maker" in err.message and SVC in err.message
    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": sid, "stepIndex": 0}, headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_unmapped"

    # 项目默认行里有映射(取数面没有显式选配置的入参:生效的是默认链)→ 解析到条目
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND})
    kind, ctx = await _ctx(sid, uid)
    assert kind == "ok"
    assert ctx.query_alias == BOUND                # 不是标签 p-maker-b0-svc
    assert ctx.service == SVC
    assert ctx.service_url == "http://b0-deploy"


async def test_query_face_reports_clash_and_stale_binding(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """与执行链同一套规则、同一组码:映射到的条目被重指 / 删除 → 409
    participant_binding_stale;声明的标签与登记的身份条目同名 → 409
    participant_label_conflict(不猜是哪一个)。"""
    _h, uid, sid, _scheme_id = await _pair(
        client, "pr_qerr", "sc-pr-qerr", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": OTHER},
                           circled=(BOUND, OTHER))

    await _repoint(OTHER, "t24-elsewhere")
    kind, err = await _ctx(sid, uid)
    assert (kind, err.code, err.status) == (
        "err", "participant_binding_stale", 409)
    assert OTHER in err.message and "重新绑定" in err.message

    await _repoint(OTHER, SVC)
    kind, ctx = await _ctx(sid, uid)
    assert (kind, ctx.query_alias) == ("ok", OTHER)

    await _register_identity(LABEL)
    kind, err = await _ctx(sid, uid)
    assert (kind, err.code, err.status) == (
        "err", "participant_label_conflict", 409)


async def test_query_face_keeps_the_ambiguity_rule(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """参与者标签 + 另一个直接身份:仍然 422 query_identity_ambiguous(不取
    第一个);显式 query_alias 点名参与者标签 → 按映射解析(§7.1 的消歧通路
    对参与者同样开着)。"""
    h, uid, sid, _scheme_id = await _pair(
        client, "pr_qamb", "sc-pr-qamb", extra=(OTHER,))
    step = _step(LABEL)
    step["call"]["headers"]["X-Other"] = f"${{auth.{BOUND}.token}}"
    body = make_draft(sid, steps=[step])
    body["definition"]["config"]["participants"] = DECL
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text
    pid = await _scenario_project_id(sid)
    # 证明走的是映射。圈定要含 t24-b:取数面自台账 §3.154 起与执行同一道
    # 圈定门(圈定外的身份 409 identity_not_circled,见
    # test_query_face_debug_context.py),这里钉的只是消歧与映射
    await _project_default(pid, mapping={"maker": OTHER},
                           circled=(BOUND, OTHER))

    kind, err = await _ctx(sid, uid)
    assert (kind, err.code, err.status) == (
        "err", "query_identity_ambiguous", 422)
    kind, ctx = await _ctx(sid, uid, query_alias=LABEL)
    assert (kind, ctx.query_alias) == ("ok", OTHER)
    kind, ctx = await _ctx(sid, uid, query_alias=BOUND)
    assert (kind, ctx.query_alias) == ("ok", BOUND)


async def test_query_face_reports_an_unusable_default_config(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """项目归档后(第十七份评审 P2-01):项目默认执行配置行还在,但项目不再
    active → use 面拒(exec_config.load_choice 抛 ExecConfigNotFound)。执行
    面对这种情形是 exec_config_not_found(派发 404 / 预检 exec_config_error);
    取数面此前没人接这个异常 → 500。现在同码 404,**不降级**成「没有配置」
    去用别的身份取数。归档前同一条取数是通的(对照)。"""
    h, uid, _sid0, _scheme_id = await _pair(client, "pr_arch", "sc-pr-arch0")
    # 默认空间不可归档 —— 另建一个私有项目,场景建在它里面
    pid = (await client.post("/api/projects", headers=h, json={
        "name": "归档样本", "kind": "private", "description": ""})).json()["id"]
    sid = "sc-pr-arch"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h, json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    await _project_default(pid, mapping={"maker": BOUND})

    kind, ctx = await _ctx(sid, uid)                      # 归档前:映射解析得到
    assert (kind, ctx.query_alias) == ("ok", BOUND)

    r = await client.post(f"/api/projects/{pid}/archive", headers=h)
    assert r.status_code in (200, 201), r.text

    kind, err = await _ctx(sid, uid)
    assert (kind, err.code, err.status) == (
        "err", "exec_config_not_found", 404)
    assert LABEL in err.message and "默认执行配置不可用" in err.message
    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": sid, "stepIndex": 0}, headers=h)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"


async def test_early_returns_keep_the_resolved_config_coordinates(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """预检早退的结论也带「生效的是哪一行、由谁定」(2026-12-26 评审 P2-04):
    参与者缺口与绑定失效都在执行配置解析**之后**才定论 —— 此前早退发生在
    给 execConfigId / execConfigSource 赋值之前,两者皆空,P06 检查矩阵的
    修复入口只能退回个人配置页(打不到项目配置那一行的编辑器)。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "pr_coord", "sc-pr-coord", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    by_default = {"scenarioId": sid, "schemeId": scheme_id}

    # 项目默认行、没映射:缺口
    cfg_id = await _project_default(pid)
    out = await _precheck_item(client, h, by_default)
    assert out["participantGaps"] == GAP, out
    assert (out["execConfigId"], out["execConfigSource"]) == (cfg_id, "project_default")

    # 项目默认行有映射、目标条目被重指:绑定失效(上下文不可用)
    await _set_project_default_mapping(pid, {"maker": OTHER})
    await _repoint(OTHER, "t24-elsewhere")
    out = await _precheck_item(client, h, by_default)
    assert out["contextError"]["code"] == "participant_binding_stale", out
    assert (out["execConfigId"], out["execConfigSource"]) == (cfg_id, "project_default")

    # 显式选定的个人行:来源 personal
    own = await _mk_config(client, h)                 # 有配置、没映射
    out = await _precheck_item(client, h, {**by_default, "execConfigId": own})
    assert out["participantGaps"] == GAP, out
    assert (out["execConfigId"], out["execConfigSource"]) == (own, "personal")
