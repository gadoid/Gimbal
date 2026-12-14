"""RAW 的生效预览(多用户执行改造第 0 批)。

``schemeId="raw"`` 是零方案的裸配方:执行可用(carry 关闭、不取方案与
组合),预览此前仍按真实方案 ID 查库,返回 404 run_scheme_not_found ——
同一请求执行可用、预览不可用,没有可比的基准。

* raw 预览 200:地址/条目装载/环境照常解析,carry 不装配并显式标注
  (``carrySkipped``;空对象不等于「未配置 carry」);
* 执行配置在 raw 下照常生效(换用取用;失效配置 404 同码,与派发一致),
  配置的 carry 覆盖随 carry 关闭不生效;
* raw 之外不放宽:方案不存在 / 拼写变体仍 404 run_scheme_not_found。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models import Deployment
from app.services import carry_store

from .helpers import register_and_login
from .test_exec_config_chain import (
    _ALIAS,
    _BASE,
    _default_env_id,
    _mk_config,
    _seed_default_account,
    _seed_entry,
    _seed_scene,
    _uid,
)
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

DEPLOY_URL = f"https://{_BASE}.dep"


async def _preview(client, h, body: dict):
    return await client.post("/api/runs/preview", headers=h, json=body)


async def _raw_pair(client, username: str, sid: str) -> tuple[dict, int, int]:
    """场景(条目 fin-dev,default-ref)+ 属主默认账户 + 基础服务部署行 +
    公共层 carry 值。返回 (请求头, uid, env)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _uid(username)
    env = await _default_env_id()
    await _seed_scene(client, h, sid, env_id=env)
    await _seed_default_account(uid, "default-u", env_id=env)
    async with db_module.SessionLocal() as s:
        s.add(Deployment(base_service=_BASE, env_id=env, base_url=DEPLOY_URL))
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, _BASE, {"grade": "pub"}, updated_by_id=None,
            updated_by_name="t", scope=pub)
        await s.commit()
    return h, uid, env


async def test_raw_preview_assembles_without_scheme(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """raw 预览与执行同一口径:地址/装载/环境照常,carry 关闭。参照组是
    不带 schemeId 的预览 —— 同一场景带 carry,说明空 carry 不是「没配」。"""
    h, _, _ = await _raw_pair(client, "ec_rawpv", "sc-raw-pv")

    plain = await _preview(client, h, {"scenarioId": "sc-raw-pv"})
    assert plain.status_code == 200, plain.text
    assert plain.json()["carry"][_ALIAS]["grade"]["value"] == "pub"

    r = await _preview(client, h, {"scenarioId": "sc-raw-pv",
                                   "schemeId": "raw"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["carrySkipped"] is True
    assert body["carry"] == {}
    assert body["carryDefaults"] == {}
    assert body["missingAuths"] == []
    assert body["auths"][_ALIAS]["bindingId"] is not None
    assert body["env"]["environmentSource"] == "identity"
    assert body["services"][_ALIAS] == {"url": DEPLOY_URL, "source": "deployment",
                                        "alias": _ALIAS}

    # raw 之外不放宽:方案不存在 / 拼写变体仍按真实方案 ID 查库
    for bad in ("rs-404", "Raw"):
        r = await _preview(client, h, {"scenarioId": "sc-raw-pv",
                                       "schemeId": bad})
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "run_scheme_not_found"


async def test_raw_preview_keeps_exec_config_semantics(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """执行配置在 raw 下与派发一致:换用照常取用(slotSource 明示偏离),
    失效配置 404 exec_config_not_found(派发面同码);配置的 carry 覆盖
    随 carry 关闭不生效。"""
    h, uid, env = await _raw_pair(client, "ec_rawpvcfg", "sc-raw-pv-cfg")
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=env)
    cid = await _mk_config(
        uid, "raw套", env_id=env, bindings={_ALIAS: "merchant-b"},
        carry={"grade": "B"})

    r = await _preview(client, h, {"scenarioId": "sc-raw-pv-cfg",
                                   "schemeId": "raw", "execConfigId": cid})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["carrySkipped"] is True
    assert body["carry"] == {}
    assert body["auths"][_ALIAS]["slotSource"] == "exec_config"
    assert body["auths"][_ALIAS]["configuredSlot"] == "merchant-b"

    r = await _preview(client, h, {"scenarioId": "sc-raw-pv-cfg",
                                   "schemeId": "raw", "execConfigId": 999999})
    assert r.status_code == 404, r.text
    preview_code = r.json()["detail"]["code"]

    r = await client.post("/api/runs", headers=h, json={
        "scenarioId": "sc-raw-pv-cfg", "schemeId": "raw",
        "execConfigId": 999999})
    assert r.status_code == 404, r.text
    assert preview_code == r.json()["detail"]["code"] == "exec_config_not_found"
