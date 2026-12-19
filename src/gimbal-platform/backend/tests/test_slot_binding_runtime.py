"""旧换用(执行配置 ``systems[].bindings``)的运行期归属复核与令牌授权
(第八份外部评审,2026-12-17;台账 §3.111)。

写闸 ``validate_slot_overrides`` 只在保存时过一次:之后条目可以被重指
(``patch_alias``)或删掉(``delete_alias``;配置里的绑定是 JSON,引用计数
管不到),而 ``slot_lookup_overrides`` 照旧出表 —— 重指过的换用目标会带着
属于别的基础服务的身份去跑。现在 ``slot_lookup_overrides`` 出的每一份换用表
都过同一道闸(声明条目与换用目标都须存在、同基础服务),码沿用写闸的
``slot_alias_unknown`` / ``slot_alias_mismatch``:

* 库场景(统一执行上下文):预检 contextError、派发与生效预览 409;
* 临时调用:``prepare_adhoc`` 拒 409,不建执行行(见
  ``tests/test_adhoc_exec_config_timing.py``);
* 只看生效的换用 —— 没被步骤引用的声明条目不出表,它的绑定失效不阻断。

令牌范围比对的是最终身份:显式选定的执行配置把声明条目换成另一个条目
时,进范围比对的是换用后的那个。此前比对声明名、装载换用目标
(``access_token.used_sets_for_definition`` 注释里「令牌面不吃换用」自
0072 令牌面可选执行配置起已不成立)。范围比对用过的整份换算表(旧换用 +
参与者映射)钉给派发核对,两次不一致 409 ``exec_config_changed``。

存量检查:``scripts/audit_stale_exec_config_bindings.py``(只读;部署前
在目标库上跑,列出失效的换用与参与者绑定)。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import AuthAccount, ServiceIdentity
from app.models.exec_config import ExecConfig
from app.schemas.scenario_composer import ScenarioDraft
from app.services import scenario_store

from tests.helpers import (
    http_default_space_id,
    make_draft,
    register_and_login,
)
from tests.helpers import wait_until as _wait
from tests.inbound_fixtures import mk_user
from tests.test_access_tokens import _user_id
from tests.test_adhoc_run import _personal
from tests.test_participant_resolution import (
    _dispatch_error,
    _no_execution,
    _repoint,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _config,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _step,
)
from tests.test_run_m1_capabilities import _patch_launch_capture, _run_payload
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_revision_check import _mk_custom

A, B, C = "t24-a", "t24-b", "t24-c"


async def _swap_config(client, h: dict, bindings: dict,
                       *, circled: tuple) -> int:
    """个人执行配置行,走接口 —— 写闸要求声明条目与换用目标都已登记、
    同基础服务(所以「保存时合法、之后才失效」只能靠之后的重指 / 删除)。"""
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": "换用", "systems": [{
            "service": SVC, "aliases": list(circled), "bindings": bindings}]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _pair(client, username: str, sid: str, *,
                extra: tuple = ()) -> tuple[dict, str, str]:
    """用户 + 条目 A(+ ``extra``;同基础服务、各自账户)+ 登录口 + 场景
    (一步直引 A,服务键 = 基础服务)+ 自建方案(绑定 A)。
    返回 (请求头, 场景 id, 方案 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    env = await _env(f"env-{username}")
    for alias in (A, *extra):
        await _identity(alias, env, f"{username}-{alias}")
        await _account(uid, env, f"{username}-{alias}")
    await _deploy(env)
    await _instance(env)
    r = await client.post("/api/scenarios", headers=h, json=make_draft(
        sid, steps=[_step(A)]))
    assert r.status_code in (200, 201), r.text
    scheme = await _mk_custom(client, h, sid)
    return h, sid, scheme["schemeId"]


async def _token_pair(client, user: str, *,
                      extra: tuple = ()) -> tuple[int, str, str]:
    """令牌面布景:条目 A(+ ``extra``)+ 属主账户 + 部署 + 场景(一步直引
    A,服务键 = 条目名 —— 令牌范围的别名有外键约束,须是登记条目)。
    返回 (用户 id, 场景 id, 默认方案 id)。"""
    await mk_user(user, role="admin")
    uid = await _user_id(user)
    env = await _env(f"env-{user}")
    for alias in (A, *extra):
        await _identity(alias, env, f"{user}-{alias}")
        await _account(uid, env, f"{user}-{alias}")
    await _deploy(env)
    await _instance(env)
    sid = f"sc-{user.replace('_', '-')}"
    async with db_module.SessionLocal() as db:
        await scenario_store.create(
            db, ScenarioDraft.model_validate(
                make_draft(sid, steps=[_step(A, service=A)])),
            owner=user, owner_id=uid)
    return uid, sid, await _default_scheme_id(sid)


def _system(bindings: dict, circled: tuple) -> dict:
    return {"service": SVC, "aliases": list(circled), "bindings": bindings}


# ── 运行期归属复核(库场景)─────────────────────────────────────


async def test_repointed_swap_target_is_rejected_at_runtime(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """执行配置保存时校验过「同基础服务」,之后换用目标被重指到别的服务:
    预检 contextError、派发 409 slot_alias_mismatch、生效预览同码(与写闸
    同码,点名声明条目与换用条目),不建执行;指回来就过。"""
    h, sid, scheme_id = await _pair(client, "rt_repoint", "sc-rt-repoint",
                                    extra=(B,))
    cfg_id = await _swap_config(client, h, {A: B}, circled=(A, B))
    item = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id}
    assert (await _precheck_item(client, h, item))["schemeValid"] is True

    await _repoint(B, "t24-elsewhere")
    out = await _precheck_item(client, h, item)
    assert out["schemeValid"] is False, out
    err = out["contextError"]
    assert err["code"] == "slot_alias_mismatch"
    assert (err["service"], err["alias"]) == (A, B)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        serviceBindings={SVC: {"alias": A}}, execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "slot_alias_mismatch"), det
    assert (det["service"], det["alias"]) == (A, B)
    # 生效预览:409 同码同明细 —— 与派发、预检同一个答案(Runner 拆分第一
    # 步 S5,2026-12-19;此前这一面是 422,同一件事两个答案)
    r = await client.post("/api/runs/preview", headers=h, json=item)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "slot_alias_mismatch"
    assert (r.json()["detail"]["service"],
            r.json()["detail"]["alias"]) == (A, B)
    await _no_execution(sid)

    await _repoint(B, SVC)
    assert (await _precheck_item(client, h, item))["schemeValid"] is True


async def test_deleted_swap_target_is_rejected_at_runtime(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """换用目标被删:同一个闸的 slot_alias_unknown,说「不存在」;不建执行。"""
    h, sid, scheme_id = await _pair(client, "rt_deleted", "sc-rt-deleted",
                                    extra=(B,))
    cfg_id = await _swap_config(client, h, {A: B}, circled=(A, B))
    await _repoint(B, None)
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False, out
    assert out["contextError"]["code"] == "slot_alias_unknown"
    assert "不存在" in out["contextError"]["message"]
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        serviceBindings={SVC: {"alias": A}}, execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "slot_alias_unknown"), det
    await _no_execution(sid)


async def test_unused_stale_swap_does_not_block(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """换用表只含被步骤引用的声明条目:配置里另一条换用(C → D)的目标
    之后失效了,而没有任何步骤引用 C —— 不出表、不阻断,执行照常用 A。"""
    D = "t24-d"
    h, sid, scheme_id = await _pair(
        client, "rt_unused", "sc-rt-unused", extra=(B, C, D))
    cfg_id = await _swap_config(client, h, {C: D}, circled=(A, B, C, D))
    await _repoint(D, "t24-elsewhere")
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is True, out
    plate_mock.behaviour = "echo"
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        serviceBindings={SVC: {"alias": A}}, execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][A]["username"] == f"rt_unused-{A}"


# ── 令牌范围按最终身份(库场景)────────────────────────────────


async def test_token_scope_compares_the_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """令牌范围里只有声明条目 A 的条目与账户:显式选定的执行配置把 A 换成
    B,装载的是 B → 403,点名 B(此前比对的是声明名 A、放行,装载的 B 没
    比对过)。范围里补上 B 的账户 → 201,装载的确实是 B。"""
    uid, sid, scheme_id = await _token_pair(client, "rt_tokswap", extra=(B,))
    cfg_id = await _config(uid, [_system({A: B}, (A, B))])
    payload = _run_payload(scenarioId=sid, schemeId=scheme_id,
                           dataSetIds=[], execConfigId=cfg_id)

    h = await _personal(client, "rt_tokswap", scope_aliases=(A,),
                        cred_usernames=(f"rt_tokswap-{A}",))
    status, det = await _dispatch_error(client, h, payload)
    assert status == 403, det
    assert det["missing"] == [{"kind": "auth", "name": B, "deleted": False}]
    await _no_execution(sid)

    h = await _personal(client, "rt_tokswap", scope_aliases=(A,),
                        cred_usernames=(f"rt_tokswap-{A}", f"rt_tokswap-{B}"))
    plate_mock.behaviour = "echo"
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=payload)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][A]["username"] == f"rt_tokswap-{B}"


async def test_token_scope_check_and_dispatch_consume_one_swap_map(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """范围比对之后、派发之前配置里的换用目标被改(B → C;C 不在范围内)
    → 409 exec_config_changed(带逐条目的 checked / now),不建执行。"""
    from app.services import access_token as at

    uid, sid, scheme_id = await _token_pair(
        client, "rt_tokpin", extra=(B, C))
    circled = (A, B, C)
    cfg_id = await _config(uid, [_system({A: B}, circled)])
    h = await _personal(
        client, "rt_tokpin", scope_aliases=(A,),
        cred_usernames=(f"rt_tokpin-{A}", f"rt_tokpin-{B}"))
    real = at.check_scope

    async def _flip_after_check(db, token, owner, used):
        missing = await real(db, token, owner, used)
        if not missing:
            async with db_module.SessionLocal() as s:
                row = await s.get(ExecConfig, cfg_id)
                row.payload = {"systems": [_system({A: C}, circled)]}
                await s.commit()
        return missing

    monkeypatch.setattr(at, "check_scope", _flip_after_check)
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "exec_config_changed"), det
    assert det["slots"] == [{"label": A, "checked": B, "now": C}]
    await _no_execution(sid)


# ── 存量检查脚本 ──────────────────────────────────────────────

_REPO = Path(__file__).resolve().parents[4]
_SCRIPT = _REPO / "scripts" / "audit_stale_exec_config_bindings.py"


def _load_script():
    path = list(sys.path)
    spec = importlib.util.spec_from_file_location(
        "audit_stale_exec_config_bindings", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path          # 脚本会把 backend 目录插到 sys.path,撤掉
        sys.modules.pop(spec.name, None)
    return module


async def _seed_config(*, principal_id: int | None = None,
                       project_id: int | None = None,
                       systems: list[dict], tag: str = "") -> int:
    """直插一行执行配置(个人行与项目行恰一非空;同侧名称唯一,``tag``
    区分同一归属下的多行)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=principal_id, project_id=project_id,
                         name=f"存量-{principal_id or project_id}{tag}",
                         is_default=False, payload={"systems": systems})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def test_audit_script_lists_stale_bindings_and_participants(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """脚本只读、按注册表现状逐条判:换用与参与者绑定各列失效的条目
    (目标不存在 / 与声明侧不同基础服务),别名式的声明服务折回它的基础
    服务再比;没失效的不列。"""
    mod = _load_script()
    h = await register_and_login(client, "rt_audit", "pw123456")
    uid = await _user_id("rt_audit")
    env = await _env("env-audit")
    for alias in (A, B, C):
        await _identity(alias, env, f"audit-{alias}")
    await _repoint(C, "t24-elsewhere")
    ok = await _seed_config(principal_id=uid, systems=[_system({A: B}, (A, B))])
    pid = await http_default_space_id(client, h)     # 个人空间的默认项目
    # 别名式的服务键(登记条目 A,基础服务 SVC):参与者映射到同基础服务的 B
    # —— 折回基础服务之后是合法的,不列
    alias_ok = await _seed_config(project_id=pid, tag="-别名", systems=[
        {"service": A, "aliases": [A], "participants": {"maker": B}}])
    bad = await _seed_config(project_id=pid, systems=[
        {"service": SVC, "aliases": [A], "bindings": {A: C}},
        {"service": SVC, "aliases": [A], "participants": {"maker": C}},
    ])

    def _key(item: dict) -> tuple:
        return (item["type"], item["declared"], item["target"],
                item["reason"])

    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    hits = (*out["staleBindings"], *out["staleParticipants"])
    assert ok not in {i["configId"] for i in hits}       # 没失效的不列
    assert alias_ok not in {i["configId"] for i in hits}
    assert [_key(i) for i in out["staleBindings"]] == [
        ("binding", A, C, "base_mismatch")]
    assert [_key(i) for i in out["staleParticipants"]] == [
        ("participant", "maker", C, "base_mismatch")]
    assert {i["configId"] for i in hits} == {bad}
    assert {(i["scope"], i["projectId"]) for i in hits} == {("project", pid)}
    assert out["configsWithIssues"] == 1 and out["configs"] >= 3

    # 目标被删:reason = target_missing(换用与参与者同一口径;别名式那一行的
    # 映射目标 B 也被删了,这时才列进来)
    await _repoint(B, None)
    await _repoint(C, None)
    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert [_key(i) for i in out["staleBindings"]] == [
        ("binding", A, B, "target_missing"),
        ("binding", A, C, "target_missing")]
    assert [_key(i) for i in out["staleParticipants"]] == [
        ("participant", "maker", B, "target_missing"),       # 别名式那一行
        ("participant", "maker", C, "target_missing")]
    assert out["configsWithIssues"] == 3


async def test_token_face_reports_the_stale_swap_before_the_scope_gate(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌面:换用目标失效 → 409 slot_alias_mismatch(与 JWT 面同码,先于范围
    闸),不建执行 —— 路由层算换算表时不把这类错误抢在范围闸之前抛成
    裸异常,派发段以同一个码拒。"""
    uid, sid, scheme_id = await _token_pair(client, "rt_tokstale", extra=(B,))
    cfg_id = await _config(uid, [_system({A: B}, (A, B))])
    await _repoint(B, "t24-elsewhere")
    h = await _personal(client, "rt_tokstale", scope_aliases=(A,),
                        cred_usernames=(f"rt_tokstale-{A}",))
    status, det = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id))
    assert (status, det["code"]) == (409, "slot_alias_mismatch"), det
    assert (det["service"], det["alias"]) == (A, B)
    await _no_execution(sid)


async def test_token_precheck_scope_follows_the_swapped_identity(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌路径的预检:范围预检同样按换用后的身份比(与派发同一个结论 ——
    预检说能过、派发却 403 的漂移不允许)。"""
    uid, sid, scheme_id = await _token_pair(client, "rt_tokpre", extra=(B,))
    cfg_id = await _config(uid, [_system({A: B}, (A, B))])
    h = await _personal(client, "rt_tokpre", scope_aliases=(A,),
                        cred_usernames=(f"rt_tokpre-{A}",))
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert out["schemeValid"] is False, out
    assert out["contextError"] is None
    assert out["scopeMissing"] == [
        {"kind": "auth", "name": B, "deleted": False}]


async def test_dispatch_without_context_rejects_a_stale_swap(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """派发侧的兜底:没有上下文的路径(临时调用)自己解析换用表时,目标失效
    同样映射成 409 —— 路由层的校验链已经先拦,这里直接调解析函数,守的是
    「不把领域异常裸抛成 500」。"""
    import pytest
    from app.services import run_dispatcher, scenario_store
    from app.services.exec_config import load_choice

    uid, _sid, _scheme_id = await _token_pair(client, "rt_dispatch", extra=(B,))
    cfg_id = await _config(uid, [_system({A: B}, (A, B))])
    await _repoint(B, "t24-elsewhere")
    steps = scenario_store.steps_from_payload(make_draft(
        "sc-rt-dispatch", steps=[_step(A, service=A)]))
    async with db_module.SessionLocal() as s:
        cfg = await load_choice(s, uid, None, cfg_id)
        with pytest.raises(run_dispatcher.Conflict) as ei:
            await run_dispatcher._resolve_slot_and_circled(
                s, steps=steps, bindings={}, exec_cfg=cfg,
                exec_replay=None, ctx=None)
    assert ei.value.code == "slot_alias_mismatch"
    assert ei.value.extra == {"service": A, "alias": B}


async def test_trace_resolved_services_follow_the_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """库场景的追溯与执行同源(第九份评审 P2-01):换用跨环境时,
    config_json 的 resolvedServices 必须记实际执行环境的地址 —— 此前
    路由层按声明身份自己推环境,换用到别的环境时记录的是原环境地址。"""
    from app.models import Deployment, SystemEnvInstance
    from app.models.execution import Execution

    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "rt_trace", "pw123456")
    uid = await _user_id("rt_trace")
    env1, env2 = await _env("env-rt-trace1"), await _env("env-rt-trace2")
    await _identity(A, env1, "rt_trace-a")
    await _identity(B, env2, "rt_trace-b")
    await _account(uid, env1, "rt_trace-a")
    await _account(uid, env2, "rt_trace-b")
    async with db_module.SessionLocal() as s:
        for e, url in ((env1, "http://trace-sit"), (env2, "http://trace-uat")):
            s.add(Deployment(base_service=SVC, env_id=e, base_url=url))
            s.add(SystemEnvInstance(system=SVC, env_id=e, line="1.0",
                                    login_url="http://trace-login"))
        await s.commit()
    r = await client.post("/api/scenarios", headers=h, json=make_draft(
        "sc-rt-trace", steps=[_step(A)]))
    assert r.status_code in (200, 201), r.text
    scheme_id = (await _mk_custom(client, h, "sc-rt-trace"))["schemeId"]
    cfg_id = await _swap_config(client, h, {A: B}, circled=(A, B))
    _patch_launch_capture(monkeypatch, [])
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-rt-trace", schemeId=scheme_id, dataSetIds=[],
        serviceBindings={SVC: {"alias": A}}, execConfigId=cfg_id))
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as s:
        cfg = (await s.execute(sa.select(Execution.config_json).where(
            Execution.scenario_id == "sc-rt-trace"))).scalar_one()
    assert cfg["resolvedServices"][SVC]["url"] == "http://trace-uat"


async def test_prepare_exec_consumes_the_precomputed_swap_map(client):
    """装载消费调用方解析好的那一份换用表(第九份评审 P1-02 的第 4 点):
    集成链在圈定检查时解析过一次,prepare_exec 不再自己解析、也没有
    「解析失败按无换用」的静默回退 —— 换用表就是装载的换用表。"""
    from app.models import Service
    from app.services import run_prepare
    from sqlalchemy import select as sa_select

    A2, B2 = "t24-pa", "t24-pb"
    await register_and_login(client, "rt_prep", "pw123456")
    uid = await _user_id("rt_prep")
    env = await _env("env-rt-prep")
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa_select(Service.id).where(
                Service.name == SVC))).scalar_one_or_none() is None:
            s.add(Service(name=SVC, system=SVC, kind="plate"))
        for alias, user in ((A2, "rt_prep-a"), (B2, "rt_prep-b")):
            s.add(ServiceIdentity(alias_name=alias, base_service=SVC,
                                  env_id=env, ref_mode="username",
                                  ref_username=user))
        for user in ("rt_prep-a", "rt_prep-b"):
            s.add(AuthAccount(owner_id=uid, system=SVC, env_id=env,
                              username=user,
                              password_enc=fernet_encrypt("p"),
                              is_default=False))
        await s.commit()

    async def _usernames(slot_map):
        prep = await run_prepare.prepare_exec(
            db_module.SessionLocal, make_draft(
                "sc-rt-prep", steps=[_step(A2)]),
            owner_id=uid, resolve_mode="none", with_auth=True,
            slot_map=slot_map)
        return {r.alias: r.username for r in prep.resolved_auths}

    assert (await _usernames({A2: B2}))[A2] == "rt_prep-b"     # 换用生效
    assert (await _usernames(None))[A2] == "rt_prep-a"         # 对照:声明条目
