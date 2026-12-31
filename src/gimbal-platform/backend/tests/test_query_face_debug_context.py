"""取数面接画布的调试条件(第三步第三片 · 画布;台账 §3.154)。

``GET /api/query-views/{name}/rows`` 的上下文通道此前自有一小段链:参与者
只看项目默认行、标签只看这一个查询身份、不看圈定 —— 带显式执行配置时与执行
对不上。现在 ``query_context.resolve_query_context`` 走
``execution_context.resolve_effective_context``(预检 / 生效预览 / 派发的同一个
解析入口),入参也是同一组(``schemeId`` / ``credentialSource`` /
``execConfigId`` / ``execConfigMode`` / ``participantOverrides``):**相同入口
条件下取数、预览与执行是同一份结论**。

* 显式选定的配置决定查询身份:参与者的映射、直引条目的换用,与生效预览里
  那一格是同一个条目、同一个账户;
* Q04:方案固定的那一行不显式选也生效;``execConfigMode=project_default``
  固定不参与;显式选压过固定;
* 请求级的临时调整在取数面同样并进参与者映射(补缺口 / 换掉配置的映射),
  四道核同码拒绝;
* 圈定、环境是整个场景的那一份(与执行一样):圈定外的身份 409
  ``identity_not_circled``、有效身份标签混拼 409 ``environment_mixed``;
* 凭证池跟 ``credentialSource``;项目默认行用不了不降级(404,与执行同码);
* 形状与互斥在路由层先拦;显式 ``service_url`` 直连通道带了就拒,不静默丢弃。

runner 的 ``fetch_rows`` 整个换成桩:钉的是「交给 runner 的是哪个身份、哪个
池、哪个地址」,以及按那个身份装载得到的账户。
"""
from __future__ import annotations

import json

from app.core import db as db_module
from app.services import query_context as qc
from app.services import query_view_runner as run

from tests.helpers import make_draft, register_and_login, role_headers
from tests.test_authz_s8_project_credentials import _mk_project
from tests.test_participant_overrides import _candidates, _over
from tests.test_participant_resolution import (
    BOUND,
    DECL,
    LABEL,
    OTHER,
    _pair,
    _project_default,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _project_account,
    _scenario_project_id,
    _step,
)
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_exec_config_pin import _pin

UAT = "t24-uat"


def _capture(monkeypatch) -> list[dict]:
    """``fetch_rows`` 换成桩:记下身份 / 池 / 地址,并按那个身份装载一次
    账户(口令不出桩:只留账号)。"""
    calls: list[dict] = []

    async def fake_fetch(name, *, refresh, service_url, owner_id, query_alias,
                         load_credential, click_params=None, service=None,
                         cred_project_id=None, **_kw):
        cred = (await load_credential(owner_id, query_alias)
                if query_alias else None)
        calls.append({"alias": query_alias, "url": service_url,
                      "owner": owner_id, "pool": cred_project_id,
                      "service": service,
                      "username": getattr(cred, "username", None)})
        return run.RowsResult(name, [], False, "t", False, False)

    monkeypatch.setattr(run, "fetch_rows", fake_fetch)
    return calls


async def _query(client, h, sid, step_index=0, **params) -> tuple[int, dict | None]:
    """打一次取数;返回 (状态码, detail —— 200 时为 None)。"""
    r = await client.get("/api/query-views/v1/rows", headers=h, params={
        "scenarioId": sid, "stepIndex": step_index, **params})
    return r.status_code, (r.json().get("detail") if r.status_code != 200 else None)


async def _ctx(sid, uid, **kw):
    """直接调解析器:返回上下文,失败时返回错误。"""
    user = type("U", (), {"id": uid})()
    async with db_module.SessionLocal() as s:
        try:
            return await qc.resolve_query_context(
                s, user=user, scenario_id=sid, step_index=0, **kw)
        except qc.QueryContextError as e:
            return e
        finally:
            await s.rollback()


async def _mk_config_named(client, h, name, **kw) -> int:
    """个人执行配置行(名字可指定:同一人的配置名唯一)。``kw`` 同
    ``test_participant_resolution._system``。"""
    from tests.test_participant_resolution import _system

    r = await client.post("/api/exec-configs", headers=h, json={
        "name": name, "systems": [_system(**kw)]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _preview(client, h, sid, **extra):
    return await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, **extra})


# ── 显式配置决定查询身份(与生效预览同一份结论)─────────────────────


async def test_explicit_exec_config_decides_the_participant_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """没有项目默认行:不显式选 → 缺口 409(执行也跑不了);显式选一套有映射
    的 → 取数用映射到的条目。与生效预览里那一格的身份、账户逐项相同。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "qfd_exp", "sc-qfd-exp", extra=(OTHER,))
    calls = _capture(monkeypatch)
    code, d = await _query(client, h, sid, schemeId=scheme_id)
    assert (code, d["code"]) == (409, "participant_unmapped"), d

    cfg = await _mk_config_named(
        client, h, "显式配置", mapping={"maker": OTHER}, circled=(BOUND, OTHER))
    code, d = await _query(client, h, sid, schemeId=scheme_id,
                           execConfigId=cfg)
    assert (code, calls[-1]["alias"], calls[-1]["pool"]) == (200, OTHER, None), d
    ctx = await _ctx(sid, _uid, scheme_id=scheme_id, exec_config_id=cfg)
    assert (ctx.identity_source, ctx.declared_alias) == ("participant", LABEL)

    r = await _preview(client, h, sid, schemeId=scheme_id, execConfigId=cfg)
    assert r.status_code == 200, r.text
    row = r.json()["participants"][0]
    assert (row["identity"], row["account"]["username"]) == (
        OTHER, calls[-1]["username"])


async def test_explicit_config_swaps_a_direct_identity_like_execution(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """步骤直引条目 t24-a:不显式选配置 = 条目本身;显式选一套把它换用到
    t24-b 的配置 → 取数装载的是换用后的条目(注入标签不变、池内命中哪条
    换掉 —— 与执行同一个口径)。预览里这一格的账户 = 取数装载的账户。
    换用按「服务的生效别名」落:方案把服务绑到 t24-a(入参与预览都带这个
    方案),绑定的换用才落到步骤引的 t24-a 上 —— 与执行同一规则。"""
    h, uid, sid, scheme_id = await _pair(
        client, "qfd_swap", "sc-qfd-swap", extra=(OTHER,))
    r = await client.put(f"/api/scenarios/{sid}", headers=h,
                         json=make_draft(sid, steps=[_step(BOUND)]))
    assert r.status_code == 200, r.text
    calls = _capture(monkeypatch)

    code, d = await _query(client, h, sid, schemeId=scheme_id)
    assert (code, calls[-1]["alias"]) == (200, BOUND), d
    assert calls[-1]["username"] == f"qfd_swap-{BOUND}"

    cfg = await _mk_config_named(
        client, h, "换用", bindings={BOUND: OTHER}, circled=(BOUND, OTHER))
    code, d = await _query(client, h, sid, schemeId=scheme_id,
                           execConfigId=cfg)
    assert (code, calls[-1]["alias"], calls[-1]["username"]) == (
        200, OTHER, f"qfd_swap-{OTHER}"), d
    ctx = await _ctx(sid, uid, scheme_id=scheme_id, exec_config_id=cfg)
    assert (ctx.identity_source, ctx.declared_alias) == ("step_direct", BOUND)

    r = await _preview(client, h, sid, schemeId=scheme_id, execConfigId=cfg)
    assert r.status_code == 200, r.text
    assert r.json()["auths"][BOUND]["username"] == f"qfd_swap-{OTHER}"


async def test_scheme_pinned_config_and_follow_project_default(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """Q04:方案固定了执行配置 —— 取数不显式选也用固定的那一行;
    ``execConfigMode=project_default`` 明确跟项目默认;显式选压过一切。
    批 2(0086)起方案固定退役 ——「固定」腿改走请求显式。三种入参与
    预检的「生效配置由谁定」同一结论。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "qfd_pin", "sc-qfd-pin", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    default_id = await _project_default(pid, mapping={"maker": BOUND})   # 圈定 t24-a
    pinned_cfg = await _mk_config_named(
        client, h, "被固定", mapping={"maker": OTHER}, circled=(BOUND, OTHER))
    pinned = await _pin(client, h, sid, pinned_cfg)
    calls = _capture(monkeypatch)

    # 批 2(0086):方案固定退役 —— 该配置走请求显式(personal)
    code, d = await _query(client, h, sid, schemeId=pinned["schemeId"],
                           execConfigId=pinned_cfg)
    assert (code, calls[-1]["alias"]) == (200, OTHER), d
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": pinned["schemeId"],
        "execConfigId": pinned_cfg})
    assert (out["schemeValid"], out["execConfigId"], out["execConfigSource"]) == (
        True, pinned_cfg, "personal")

    code, d = await _query(client, h, sid, schemeId=pinned["schemeId"],
                           execConfigMode="project_default")
    assert (code, calls[-1]["alias"]) == (200, BOUND), d
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": pinned["schemeId"],
        "execConfigMode": "project_default"})
    assert (out["execConfigId"], out["execConfigSource"]) == (
        default_id, "project_default")

    own = await _mk_config_named(
        client, h, "显式压过固定", mapping={"maker": BOUND}, circled=(BOUND, OTHER))
    code, d = await _query(client, h, sid, schemeId=pinned["schemeId"],
                           execConfigId=own)
    assert (code, calls[-1]["alias"]) == (200, BOUND), d
    out = await _precheck_item(client, h, {
        "scenarioId": sid, "schemeId": pinned["schemeId"], "execConfigId": own})
    assert (out["execConfigId"], out["execConfigSource"]) == (own, "personal")


# ── 请求级的临时调整 ──────────────────────────────────────────────


async def test_request_overrides_apply_to_the_query_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """调整补上缺口、换掉配置行的映射;取数用的是调整后的最终身份,与
    预览里那一格(source = request_override)同一个条目、同一个账户。"""
    h, uid, sid, scheme_id = await _pair(
        client, "qfd_ov", "sc-qfd-ov", extra=(OTHER,))
    calls = _capture(monkeypatch)
    over = json.dumps([_over(BOUND)])

    # 没有项目默认行:缺口 → 调整顶上
    code, d = await _query(client, h, sid, schemeId=scheme_id,
                           participantOverrides=over)
    assert (code, calls[-1]["alias"]) == (200, BOUND), d
    ctx = await _ctx(sid, uid, scheme_id=scheme_id,
                     participant_overrides=[_over(BOUND)])
    assert (ctx.identity_source, ctx.query_alias) == ("request_override", BOUND)

    # 项目默认行把 maker 映射到 t24-a:调整换成 t24-b
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND}, circled=(BOUND, OTHER))
    code, d = await _query(client, h, sid, schemeId=scheme_id,
                           participantOverrides=json.dumps([_over(OTHER)]))
    assert (code, calls[-1]["alias"]) == (200, OTHER), d
    r = await _preview(client, h, sid, schemeId=scheme_id,
                       participantOverrides=[_over(OTHER)])
    assert r.status_code == 200, r.text
    row = r.json()["participants"][0]
    assert (row["identity"], row["source"], row["originalIdentity"],
            row["account"]["username"]) == (
        OTHER, "request_override", BOUND, calls[-1]["username"])


async def test_invalid_overrides_are_refused_with_the_resolver_reasons(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """四道核与发起 / 预检同码 409 participant_override_invalid,话里说清是
    哪一道;不静默丢掉调整去用配置行的映射。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "qfd_bad", "sc-qfd-bad", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": BOUND}, circled=(BOUND, OTHER))
    body = make_draft(sid, steps=[_step(LABEL)])
    body["definition"]["config"]["participants"] = DECL + [{
        "key": "checker", "display": "审核人", "services": {SVC: ""}}]
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert r.status_code == 200, r.text

    cases = [
        ([_over(BOUND, key="ghost")], "不是场景声明的"),
        ([_over(BOUND), _over(OTHER)], "临时调整了两次"),
        ([_over("no-such-entry")], "换一个身份条目"),
        ([_over(BOUND, key="checker")], "没有被任何步骤引用"),
    ]
    for overrides, text in cases:
        code, d = await _query(
            client, h, sid, schemeId=scheme_id,
            participantOverrides=json.dumps(overrides))
        assert (code, d["code"]) == (409, "participant_override_invalid"), d
        assert text in d["msg"], d


# ── 圈定与环境:整个场景的那一份,与执行同口径 ─────────────────────


async def test_circled_identity_is_refused_like_dispatch(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目默认行把 maker 映射到 t24-b、圈定却只有 t24-a:预检 notCircled、
    派发 409 —— 取数同码 409 identity_not_circled(此前照取不误)。临时调整
    到圈内的条目就能取:被调整的位置这一次不看配置行。"""
    h, _uid, sid, scheme_id = await _pair(
        client, "qfd_circ", "sc-qfd-circ", extra=(OTHER,))
    pid = await _scenario_project_id(sid)
    await _project_default(pid, mapping={"maker": OTHER})      # 圈定 (t24-a,)
    calls = _capture(monkeypatch)

    code, d = await _query(client, h, sid, schemeId=scheme_id)
    assert (code, d["code"]) == (409, "identity_not_circled"), d
    assert OTHER in d["msg"] and "执行配置" in d["msg"]
    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert (out["schemeValid"], out["notCircled"]) == (False, [OTHER])

    code, d = await _query(client, h, sid, schemeId=scheme_id,
                           participantOverrides=json.dumps([_over(BOUND)]))
    assert (code, calls[-1]["alias"]) == (200, BOUND), d


async def test_environment_is_the_whole_scenario_like_execution(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """两步各引一个身份、标签不同:单看第 1 步的身份环境是齐的,但整个场景
    的有效身份标签混拼 —— 执行拒(预览 409 env_mixed)。取数此前只看这一个
    查询身份、照样能取;现在同口径 409 environment_mixed。"""
    h, uid, sid, scheme_id = await _pair(client, "qfd_env", "sc-qfd-env")
    env_b = await _env("env-qfd-env-b")
    await _identity(UAT, env_b, "qfd_env-uat")
    await _account(uid, env_b, "qfd_env-uat")
    await _deploy(env_b)
    await _instance(env_b)
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=make_draft(
        sid, steps=[_step(BOUND), _step(UAT)]))
    assert r.status_code == 200, r.text

    code, d = await _query(client, h, sid, step_index=0, schemeId=scheme_id)
    assert (code, d["code"]) == (409, "environment_mixed"), d
    assert BOUND in d["msg"] and UAT in d["msg"]
    r = await _preview(client, h, sid, schemeId=scheme_id)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "env_mixed")


async def test_unusable_default_config_blocks_a_scenario_without_participants(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目归档后项目默认行用不了:此前只有参与者场景会撞到(404),不引
    参与者的场景照常取数 —— 而执行面对它是 exec_config_not_found(预检
    execConfigError)。现在不引参与者的场景同码 404,不降级成「没有配置」
    去用别的身份;归档前同一条取数是通的(对照)。"""
    h = await register_and_login(client, "qfd_arch", "pw123456")
    pid = (await client.post("/api/projects", headers=h, json={
        "name": "归档样本", "kind": "private", "description": ""})).json()["id"]
    sid = "sc-qfd-arch"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, steps=[_step(BOUND)]))
    assert r.status_code in (200, 201), r.text
    scheme_id = await _default_scheme_id(sid)
    env = await _env("env-qfd-arch")
    await _identity(BOUND, env, "qfd_arch-a")
    await _account((await client.get("/api/auth/me", headers=h)).json()["user"]["id"],
                   env, "qfd_arch-a")
    await _deploy(env)
    await _instance(env)
    await _project_default(pid)                              # 圈定 t24-a
    calls = _capture(monkeypatch)

    code, d = await _query(client, h, sid)
    assert (code, calls[-1]["alias"], calls[-1]["username"]) == (
        200, BOUND, "qfd_arch-a"), d

    r = await client.post(f"/api/projects/{pid}/archive", headers=h)
    assert r.status_code in (200, 201), r.text
    code, d = await _query(client, h, sid)
    assert (code, d["code"]) == (404, "exec_config_not_found"), d
    assert "默认执行配置不可用" in d["msg"]
    out = await _precheck_item(client, h, {"scenarioId": sid, "schemeId": scheme_id})
    assert out["execConfigError"]["code"] == "exec_config_not_found"


# ── 凭证池与入参形状 ──────────────────────────────────────────────


async def test_credential_pool_follows_the_credential_source(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """项目场景:``credentialSource=project`` 按项目池取用(执行人个人池里
    没有这个账户),交给 runner 的池 = 场景所属项目;不选 = 个人池,取不到
    账户。与候选读面、发起同一个池。"""
    h = await register_and_login(client, "qfd_proj", "pw123456")
    pid = await _mk_project("qfd-proj", members={"qfd_proj": "member"})
    env = await _env("env-qfd-proj")
    await _identity(BOUND, env, "qfd_proj-pa")
    await _deploy(env)
    await _instance(env)
    await _project_account(pid, env, "qfd_proj-pa")
    sid = "sc-qfd-proj"
    body = make_draft(sid, steps=[_step(LABEL)])
    body["definition"]["config"]["participants"] = DECL
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    await _project_default(pid, mapping={"maker": BOUND})       # 圈定 t24-a
    calls = _capture(monkeypatch)

    code, d = await _query(client, h, sid, credentialSource="project")
    assert (code, calls[-1]["pool"], calls[-1]["username"]) == (
        200, pid, "qfd_proj-pa"), d
    out = await _candidates(client, h, sid, credentialSource="project")
    assert out["candidates"][0]["account"]["username"] == "qfd_proj-pa"

    code, d = await _query(client, h, sid)
    assert (code, calls[-1]["pool"], calls[-1]["username"]) == (200, None, None), d


async def test_malformed_debug_inputs_are_refused(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """形状与互斥在路由层先拦(与预检、预览同码):JSON 不合法 / 不是列表 /
    元素形状不对 422 participant_override_invalid;execConfigMode 取值不对、
    与 execConfigId 并给 422 exec_config_invalid。"""
    h, _uid, sid, _scheme_id = await _pair(
        client, "qfd_shape", "sc-qfd-shape", extra=(OTHER,))
    cases = [
        ({"participantOverrides": "not-json"}, "participant_override_invalid"),
        ({"participantOverrides": json.dumps({"key": "maker"})},
         "participant_override_invalid"),
        ({"participantOverrides": json.dumps([{"key": "maker"}])},
         "participant_override_invalid"),
        ({"execConfigMode": "follow"}, "exec_config_invalid"),
        ({"execConfigId": "7", "execConfigMode": "project_default"},
         "exec_config_invalid"),
    ]
    for params, code in cases:
        status, d = await _query(client, h, sid, **params)
        assert (status, d["code"]) == (422, code), (params, d)


async def test_explicit_url_channel_refuses_context_inputs(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """显式 service_url 直连通道没有场景语境:带了执行配置 / 临时调整就拒,
    不静默丢弃(静默丢弃会制造「看似生效」的假象)。"""
    h = await role_headers(client, "qfd_ops", role="admin")
    base = {"service_url": "http://sut"}
    for params, status, code in [
        ({"execConfigId": "7"}, 422, "exec_config_invalid"),
        ({"execConfigMode": "project_default"}, 422, "exec_config_invalid"),
        ({"participantOverrides": json.dumps([_over(BOUND)])}, 409,
         "participant_overrides_unsupported"),
    ]:
        r = await client.get("/api/query-views/v1/rows", headers=h,
                             params={**base, **params})
        assert (r.status_code, r.json()["detail"]["code"]) == (status, code)
