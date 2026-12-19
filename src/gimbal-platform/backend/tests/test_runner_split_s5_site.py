"""Runner 拆分第一步 S5:生效预览面对绑定类错误的状态码与派发、预检对齐
(2026-12-19;台账 §3.124)。

生效预览、预检、新鲜发起的派发三个入口共用同一个解析器
(``execution_context.resolve_effective_context``)。解析器抛的绑定类错误
(``BindingAliasInvalid``:请求绑定选了不存在的条目 / 别家基础服务的条目;
显式选定的执行配置里的换用目标已被删 / 重指)此前三个面的状态码不一致
—— 派发 409、预检进 ``contextError``、**预览 422**。422 说的是「请求的
形状不对」;这些错误说的是「这份配置现在跑不了」(保存 / 选择之后条目
变了),派发面对同一个错误就是 409。预览说 422、点启动却被 409 拒,两个
面对同一件事给了两个答案。现在预览也是 409,码与明细(``service`` /
``alias``)三面相同。

请求形状的错误(绑定不是对象、带退役字段、scenarioId 缺失……)不是
绑定类错误,预览照旧 422 —— 那是这一片改动的边界。

这里钉住:

* 四个绑定类错误码 × 三个面:预览 409、派发 409、预检 ``contextError``,
  码与明细逐键相同;
* 令牌身份调预览面:同上(预览面对两种身份是同一个映射);
* 边界:请求形状的错误仍是 422;
* 多错并存时的首错不变(配置 404 先于绑定)—— 由既有用例
  ``test_precheck_dispatch_consistency.test_t24_preview_same_resolver_same_order``
  钉着,这里不重复。
"""
from __future__ import annotations

import pytest

from tests.test_adhoc_run import _personal
from tests.test_participant_resolution import _dispatch_error, _repoint
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _config,
    _precheck_item,
)
from tests.test_run_m1_capabilities import _run_payload
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_slot_binding_runtime import (
    A,
    B,
    _pair,
    _swap_config,
    _system,
    _token_pair,
)

GHOST = "s5-ghost-alias"
ELSEWHERE = "s5-elsewhere"

#: 场景 → (错误码, 点名的 (service, alias))
EXPECTED = {
    # 请求绑定选了不存在的条目
    "binding_unknown": ("binding_alias_unknown", (SVC, GHOST)),
    # 请求绑定选了别家基础服务的条目(保存时合法,之后被重指)
    "binding_mismatch": ("binding_alias_mismatch", (SVC, B)),
    # 显式选定的执行配置:换用目标已被删
    "swap_deleted": ("slot_alias_unknown", (A, B)),
    # 显式选定的执行配置:换用目标被重指到别的基础服务
    "swap_repointed": ("slot_alias_mismatch", (A, B)),
}


async def _scene(client, scene: str) -> tuple[dict, str, str, dict, dict]:
    """一个「保存 / 选择时合法、现在跑不了」的布景。返回
    (请求头, 场景 id, 方案 id, 预览与预检的请求体, 派发的请求体)。"""
    extra = () if scene == "binding_unknown" else (B,)
    # 场景 id 只认小写字母、数字与连字符
    h, sid, scheme_id = await _pair(
        client, f"s5_{scene}", f"sc-s5-{scene}".replace("_", "-"),
        extra=extra)
    body: dict = {"scenarioId": sid, "schemeId": scheme_id}
    payload = _run_payload(scenarioId=sid, schemeId=scheme_id, dataSetIds=[])
    if scene.startswith("binding_"):
        bindings = {SVC: {"alias": GHOST if scene == "binding_unknown" else B}}
        if scene == "binding_mismatch":
            await _repoint(B, ELSEWHERE)
        body["serviceBindings"] = bindings
        payload["serviceBindings"] = bindings
    else:
        cfg_id = await _swap_config(client, h, {A: B}, circled=(A, B))
        await _repoint(B, None if scene == "swap_deleted" else ELSEWHERE)
        body["execConfigId"] = cfg_id
        payload["execConfigId"] = cfg_id
        payload["serviceBindings"] = {SVC: {"alias": A}}
    return h, sid, scheme_id, body, payload


# ── ① 三个面同一个答案 ──────────────────────────────────────────

@pytest.mark.parametrize("scene", sorted(EXPECTED))
async def test_three_faces_give_one_answer(
    client, plate_mock: PlateMock, scene,  # noqa: F811
):
    """同一个错误:预览 409、派发 409、预检 contextError —— 码、消息、
    点名的条目逐键相同(修复前只有预览是 422)。"""
    h, _sid, _scheme_id, body, payload = await _scene(client, scene)
    code, who = EXPECTED[scene]

    r = await client.post("/api/runs/preview", headers=h, json=body)
    assert r.status_code == 409, r.text
    preview = r.json()["detail"]

    status, dispatch = await _dispatch_error(client, h, payload)
    assert status == 409, dispatch

    out = await _precheck_item(client, h, body)
    assert out["schemeValid"] is False, out
    precheck = out["contextError"]
    assert precheck is not None

    for face in (preview, dispatch, precheck):
        assert face["code"] == code
        assert (face["service"], face["alias"]) == who
    assert preview == dispatch == precheck


async def test_token_caller_gets_409_on_the_preview_face_too(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """令牌身份调预览面:同一个映射(409 同码同明细);同一个令牌发起,
    派发面是同一个码。"""
    uid, sid, scheme_id = await _token_pair(client, "s5_tokstale", extra=(B,))
    cfg_id = await _config(uid, [_system({A: B}, (A, B))])
    await _repoint(B, ELSEWHERE)
    h = await _personal(client, "s5_tokstale", scope_aliases=(A,),
                        cred_usernames=(f"s5_tokstale-{A}",))

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, "execConfigId": cfg_id})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det == {
        "code": "slot_alias_mismatch", "message": det["message"],
        "service": A, "alias": B}

    status, dispatch = await _dispatch_error(client, h, _run_payload(
        scenarioId=sid, schemeId=scheme_id, dataSetIds=[],
        execConfigId=cfg_id))
    assert (status, dispatch) == (409, det)


# ── ② 边界:请求形状的错误照旧 422 ───────────────────────────────

@pytest.mark.parametrize("tag, extra, code", [
    ("sid", {"scenarioId": None}, "scenario_id_required"),
    ("list", {"serviceBindings": [{"alias": A}]}, "binding_invalid"),
    ("retired", {"serviceBindings": {SVC: {"alias": A, "url": "http://old"}}},
     "binding_invalid"),
    ("exec", {"execConfigId": "abc"}, "exec_config_invalid"),
    ("cred", {"credentialSource": "team"}, "credential_source_invalid"),
    ("rev", {"expectedRevision": "3"}, "expected_revision_invalid"),
])
async def test_request_shape_errors_stay_422(
    client, plate_mock: PlateMock, tag, extra, code,  # noqa: F811
):
    """绑定类错误改成 409 不连坐请求形状的错误:绑定不是对象 / 带退役
    字段、scenarioId 缺失、execConfigId 不是整数、凭证来源不认识、
    expectedRevision 不是整数 —— 预览照旧 422。"""
    h, sid, scheme_id = await _pair(
        client, f"s5_shape_{tag}", f"sc-s5-shape-{tag}")
    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": sid, "schemeId": scheme_id, **extra})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == code
