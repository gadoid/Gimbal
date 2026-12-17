"""执行配置条目的参与者绑定(映射来源第一步,2026-12-17;台账 §3.108)。

``systems[].participants`` = {参与者键: 身份条目名},基础服务 = 该条的
``service`` —— 绑定落到「参与者 × 基础服务」(Q02)。

* 写闸:键的字符集(``participant_key_invalid``);身份条目须已登记且与
  该条 ``service`` 同基础服务(``slot_alias_unknown`` / ``slot_alias_mismatch``,
  与换用的写闸同款);
* 展平进 ``ExecConfigChoice.participants``(服务 → {键: 条目名});
* 订阅指纹投影**只在非空时**带键 —— 存量配置的投影逐字节不变,已绑定
  的订阅不会被追着重新确认。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import db as db_module
from app.services import exec_config as exec_config_svc
from httpx import AsyncClient
from sqlalchemy import text

from tests.conftest import seed_identity_fixture
from tests.helpers import register_and_login

SVC = "fin.order"
OTHER = "fin.stock"
MAKER = "fin-maker"          # base = fin.order
KEEPER = "stock-keeper"      # base = fin.stock


async def _seed(owner: str) -> None:
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(text(
            "SELECT id FROM users WHERE username = :u"), {"u": owner})).scalar()
        for alias, user, service in ((MAKER, "maker-u", SVC),
                                     (KEEPER, "keeper-u", OTHER)):
            await seed_identity_fixture(
                s, alias=alias, username=user, password="pw123456",
                service=service, owner_id=uid, is_default=True)


async def _create(client: AsyncClient, h: dict, systems: list, name="SIT 订单回归"):
    return await client.post("/api/exec-configs", headers=h, json={
        "name": name, "systems": systems})


async def test_participants_roundtrip_and_flatten(client, fresh_db):
    h = await register_and_login(client, "pcfg_u1", "pw123456")
    await _seed("pcfg_u1")
    r = await _create(client, h, [
        {"service": SVC, "participants": {"maker": MAKER}, "bindings": {}},
        {"service": OTHER, "bindings": {}}])
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["systems"][0]["participants"] == {"maker": MAKER}
    assert "participants" not in row["systems"][1]        # 没给的不凭空出现

    async with db_module.SessionLocal() as s:
        uid = (await s.execute(text(
            "SELECT id FROM users WHERE username = :u"), {"u": "pcfg_u1"})).scalar_one()
        choice = await exec_config_svc.load_choice(s, uid, None, row["id"])
    assert choice.participants == {SVC: {"maker": MAKER}}
    # 旧的换用表不受影响
    assert choice.bindings == {}


@pytest.mark.parametrize("participants, code", [
    ({"maker": "ghost-entry"}, "slot_alias_unknown"),
    ({"maker": KEEPER}, "slot_alias_mismatch"),          # fin.stock 的条目挂到 fin.order
    ({"bad-key": MAKER}, "participant_key_invalid"),
    ({"1abc": MAKER}, "participant_key_invalid"),
])
async def test_write_gate_rejects(client, fresh_db, participants, code):
    h = await register_and_login(client, "pcfg_rej", "pw123456")
    await _seed("pcfg_rej")
    r = await _create(client, h, [{"service": SVC, "participants": participants}])
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == code


async def test_patch_replaces_participants_and_bumps_revision(client, fresh_db):
    h = await register_and_login(client, "pcfg_pat", "pw123456")
    await _seed("pcfg_pat")
    r = await _create(client, h, [{"service": SVC, "participants": {"maker": MAKER}}])
    assert r.status_code == 201, r.text
    row = r.json()
    # PATCH 给了 systems 就是整包替换:参与者绑定随之换掉;修订推进
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=h, json={
        "expectedRevision": row["revision"],
        "systems": [{"service": SVC, "participants": {"auditor": MAKER}}]})
    assert r.status_code == 200, r.text
    assert r.json()["systems"][0]["participants"] == {"auditor": MAKER}
    assert r.json()["revision"] == row["revision"] + 1
    # PATCH 不带 systems:保持
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=h, json={
        "expectedRevision": r.json()["revision"], "name": "改名"})
    assert r.status_code == 200, r.text
    assert r.json()["systems"][0]["participants"] == {"auditor": MAKER}
    # PATCH 里塞进非法绑定同样被写闸拦
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=h, json={
        "expectedRevision": r.json()["revision"],
        "systems": [{"service": SVC, "participants": {"maker": "ghost-entry"}}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "slot_alias_unknown"


_LEGACY_SYSTEMS = [{
    "service": "fin-service",
    "aliases": ["fin-service.merchant-b", "fin-service.sit"],
    "bindings": {"fin-service.merchant-b": "merchant-b"},
    "carryOverrides": {"merchant.grade": "B", "flag.null": None},
    "carryRemovals": ["/merchant.grade"],
}]


def test_projection_of_existing_configs_is_unchanged():
    """新键只在非空时进投影:没有参与者绑定的存量配置,投影与加键之前
    逐项相同(订阅的确认指纹不会因为这次改动失效)。"""
    out = exec_config_svc.execution_projection(
        SimpleNamespace(payload={"systems": _LEGACY_SYSTEMS}))
    assert out == {"systems": [{
        "service": "fin-service",
        "aliases": ["fin-service.merchant-b", "fin-service.sit"],
        "bindings": {"fin-service.merchant-b": "merchant-b"},
        "carryOverrides": {"merchant.grade": "B", "flag.null": None},
        "carryRemovals": ["/merchant.grade"],
    }]}
    assert "participants" not in out["systems"][0]


def test_projection_carries_participants_when_present():
    systems = [{**_LEGACY_SYSTEMS[0], "participants": {"auditor": "b", "maker": "a"}}]
    out = exec_config_svc.execution_projection(SimpleNamespace(payload={"systems": systems}))
    assert out["systems"][0]["participants"] == {"auditor": "b", "maker": "a"}
    # 空的 participants 与没有一样,不进投影
    systems = [{**_LEGACY_SYSTEMS[0], "participants": {}}]
    out = exec_config_svc.execution_projection(SimpleNamespace(payload={"systems": systems}))
    assert "participants" not in out["systems"][0]


async def test_meta_only_patch_and_copy_keep_participants(client, fresh_db):
    """编辑器保真所依赖的两条后端契约(第七份评审 P1-01):PATCH 不带
    ``systems``(只改名称 / 说明 / 标签)= 条目原样,连形状都不变;复制把
    ``participants`` 一并带走。"""
    h = await register_and_login(client, "pcfg_keep", "pw123456")
    await _seed("pcfg_keep")
    r = await _create(client, h, [
        {"service": SVC, "participants": {"maker": MAKER}, "bindings": {}}])
    assert r.status_code == 201, r.text
    row = r.json()
    before = row["systems"]
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=h, json={
        "expectedRevision": row["revision"], "description": "只改说明"})
    assert r.status_code == 200, r.text
    assert r.json()["systems"] == before
    r = await client.post(f"/api/exec-configs/{row['id']}/copy", headers=h,
                          json={"name": "副本"})
    assert r.status_code == 201, r.text
    assert r.json()["systems"][0]["participants"] == {"maker": MAKER}
