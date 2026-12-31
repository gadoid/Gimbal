"""改造计划 S09 的后端一侧(2026-12-30;台账 §3.200):候选读面认执行配置。

``GET /runs/participant-candidates`` 此前只按凭证池把每个条目取用一次(取不到标
``account_missing`` / ``account_ambiguous``),不知道这次生效的是哪一套配置 ——
基础配置圈定了条目(决策 1「圈定即承诺」)时,圈外的条目在抽屉里显示成可用,
选上了要到预检 / 派发才被 ``identity_not_circled`` 拦下。改造计划 S09「圈定外
有负例」:读面接受与生效预览同一组配置选择(``execConfigId`` / ``execConfigMode``
/ ``schemeId``),按「请求显式 > 方案固定 > 项目默认」取到那一行,圈外的条目标
``not_circled``、不可选;回包带 ``circled`` 与 ``execConfigId`` / ``execConfigSource``。
不带配置选择的请求:没有圈定可比,候选与此前相同(只多出这三个键)。

这里钉的口径:
* 圈定来自生效的那一行 —— 显式选的 / 方案固定的 / 项目默认的,三条链各一;
  ``execConfigMode=project_default`` 压过方案固定(与执行、预览同一条规则);
* 互斥与取值 422 ``exec_config_invalid``(与预览同码);别人的个人配置、别的
  项目的项目配置 404 ``exec_config_not_found``(跨人 / 跨项目的负例,不降级成
  「没有配置」—— 降级就会把圈定悄悄放开);
* 圈内条目原有的原因照旧(``account_missing`` 仍是 ``account_missing``);圈外且
  没账户的条目报 ``not_circled``(圈定是更硬的一道,补账户也救不回来);
* 不带配置选择:回包的 ``circled`` 为空、两个配置键为 null,候选逐字节同此前。
"""
from __future__ import annotations

from tests.helpers import register_and_login
from tests.test_access_tokens import _user_id
from tests.test_authz_s8_project_credentials import _mk_project
from tests.test_participant_overrides import NO_ACCOUNT, _candidates, _env_id
from tests.test_participant_resolution import (
    BOUND,
    OTHER,
    _draft,
    _mk_config,
    _pair,
    _patch_config,
    _project_default,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _deploy,
    _env,
    _identity,
    _instance,
)
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scheme_exec_config_pin import _pin


async def _get(client, h: dict, sid: str, **params):
    return await client.get("/api/runs/participant-candidates", headers=h,
                            params={"scenarioId": sid, "key": "maker",
                                    "service": SVC, **params})


def _problems(out: dict) -> dict[str, str | None]:
    return {c["aliasName"]: c["problem"] for c in out["candidates"]}


async def test_candidates_follow_the_explicitly_chosen_config(
        client, plate_mock):  # noqa: F811
    """显式选了一套圈定了 t24-a 的个人配置:圈外的 t24-b 标 not_circled;
    放开圈定后照旧;不带配置选择 = 没有圈定可比。圈内没账户的条目仍报
    account_missing;圈外且没账户的报 not_circled。"""
    h, _uid, sid, _scheme_id = await _pair(client, "s09_x", "sc-s09-x", extra=(OTHER,))
    env = await _env_id("env-s09_x")
    await _identity(NO_ACCOUNT, env, "s09_x-ghost")
    cfg = await _mk_config(client, h, circled=(BOUND,))        # 没圈 t24-b

    out = await _candidates(client, h, sid, execConfigId=cfg)
    assert (out["execConfigId"], out["execConfigSource"]) == (cfg, "personal")
    assert out["circled"] == [BOUND]
    assert _problems(out) == {BOUND: None, OTHER: "not_circled",
                              NO_ACCOUNT: "not_circled"}   # 圈外且没账户:圈定先说
    off = next(c for c in out["candidates"] if c["aliasName"] == OTHER)
    assert off["account"]["username"] == "s09_x-t24-b"   # 账户照给:拦它的是圈定,不是池

    await _patch_config(client, h, cfg, circled=(BOUND, OTHER))
    out = await _candidates(client, h, sid, execConfigId=cfg)
    assert _problems(out) == {BOUND: None, OTHER: None, NO_ACCOUNT: "not_circled"}

    await _patch_config(client, h, cfg, circled=(BOUND, OTHER, NO_ACCOUNT))
    out = await _candidates(client, h, sid, execConfigId=cfg)
    assert _problems(out)[NO_ACCOUNT] == "account_missing"     # 圈内了,才轮到池说话

    plain = await _candidates(client, h, sid)
    assert plain["circled"] == [] and plain["execConfigId"] is None \
        and plain["execConfigSource"] is None
    assert _problems(plain) == {BOUND: None, OTHER: None, NO_ACCOUNT: "account_missing"}


async def test_candidates_follow_the_scheme_pin_and_the_project_default(
        client, plate_mock):  # noqa: F811
    """批 2 改口径:方案固定退役 —— 请求显式选了 → 按那一套圈;``execConfigMode=
    project_default`` 按项目默认那一套;什么都不带 = 项目默认。"""
    h = await register_and_login(client, "s09_p", "pw123456")
    uid = await _user_id("s09_p")
    pid = await _mk_project("s09-proj", members={"s09_p": "admin"})
    env = await _env("env-s09_p")
    for alias in (BOUND, OTHER):
        await _identity(alias, env, f"s09_p-{alias}")
        await _account(uid, env, f"s09_p-{alias}")
    await _deploy(env)
    await _instance(env)
    sid = "sc-s09-p"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h, json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    # 批 2(0086):方案固定退役 —— 「固定的那一套圈」改由请求显式承接;
    # 其余两态(project_default / 不带 = 默认)不变
    default_id = await _project_default(pid, circled=(BOUND, OTHER))
    pinned_id = await _mk_config(client, h, circled=(BOUND,))
    pinned = await _pin(client, h, sid, pinned_id)

    out = await _candidates(client, h, sid)
    assert (out["execConfigId"], out["execConfigSource"]) == (default_id, "project_default")
    assert _problems(out) == {BOUND: None, OTHER: None}

    out = await _candidates(client, h, sid, schemeId=pinned["schemeId"],
                            execConfigId=pinned_id)
    assert (out["execConfigId"], out["execConfigSource"]) == (pinned_id, "personal")
    assert _problems(out)[OTHER] == "not_circled"

    out = await _candidates(client, h, sid, schemeId=pinned["schemeId"],
                            execConfigMode="project_default")
    assert (out["execConfigId"], out["execConfigSource"]) == (default_id, "project_default")
    assert _problems(out)[OTHER] is None


async def test_candidates_reject_bad_config_choices(
        client, plate_mock):  # noqa: F811
    """互斥与取值 422(与预览同码);别人的个人配置、别的项目的项目配置 404
    exec_config_not_found —— 不降级成「没有配置」(降级 = 悄悄放开圈定)。"""
    h, _uid, sid, _scheme_id = await _pair(client, "s09_n", "sc-s09-n", extra=(OTHER,))
    mine = await _mk_config(client, h, circled=(BOUND,))

    for params in ({"execConfigId": mine, "execConfigMode": "project_default"},
                   {"execConfigMode": "follow"}, {"execConfigId": "abc"}):
        r = await _get(client, h, sid, **params)
        assert r.status_code == 422, (params, r.text)
        assert r.json()["detail"]["code"] == "exec_config_invalid", params

    # 别人的个人配置
    await register_and_login(client, "s09_other", "pw123456")
    h_other = await register_and_login(client, "s09_other", "pw123456")
    theirs = await _mk_config(client, h_other, circled=(BOUND,))
    r = await _get(client, h, sid, execConfigId=theirs)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"

    # 别的项目的项目配置(s09_n 的场景不在那个项目里)
    pid2 = await _mk_project("s09-proj2", members={"s09_n": "admin"})
    r = await client.post(f"/api/projects/{pid2}/exec-configs", headers=h,
                          json={"name": "别的项目", "systems": [
                              {"service": SVC, "aliases": [BOUND], "bindings": {}}]})
    assert r.status_code == 201, r.text
    r = await _get(client, h, sid, execConfigId=r.json()["id"])
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "exec_config_not_found"
