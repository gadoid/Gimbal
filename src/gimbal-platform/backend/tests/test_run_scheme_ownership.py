"""运行方案的归属闸(多用户执行改造第 0 批)。

显式给出的 ``schemeId`` 必须属于目标场景。令牌面一直在路由层拦成 422
``scheme_not_owned``(给了错的 id 就明确拒绝 —— 静默回落默认方案会跑错
配方);JWT 面此前只有派发段 ``resolve_for_run`` 的回落(它服务集成链与
「模板上存了已删方案 id」的存量场景),页面用缓存的方案清单发起、方案
已被删除时会落到默认方案上执行。两面同码对齐;``resolve_for_run`` 的
回落语义本身不变(重跑 / 集成 / 取数仍走它)。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models import AuthAccount

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .helpers import register_and_login
from .test_access_tokens import _gtk, _user_id
from .test_adhoc_run import _wait_terminal
from .test_precheck_dispatch_consistency import (
    _account,
    _default_scheme_id,
    _deploy,
    _env,
    _identity,
    _instance,
    _step,
)
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

SID = "sc-b0-own"
OTHER = "sc-b0-other"
ALIAS = "own-a"


async def _scenario(client, h, sid: str) -> None:
    """服务键 = 条目名(令牌范围的别名外键指向身份条目)。"""
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_step(ALIAS, service=ALIAS)]))
    assert r.status_code in (200, 201), r.text


async def _token_headers(uid: int) -> dict:
    """属主个人令牌(范围 = 条目 ∪ 属主账户)→ 请求头。"""
    from .inbound_fixtures import mk_token

    async with db_module.SessionLocal() as s:
        auth_ids = (await s.execute(sa.select(AuthAccount.id).where(
            AuthAccount.owner_id == uid))).scalars().all()
    _, plain = await mk_token(principal_id=uid, scope_aliases=(ALIAS,),
                              scope_auths=list(auth_ids))
    return _gtk(plain)


async def _executions() -> int:
    from app.models.execution import Execution
    async with db_module.SessionLocal() as s:
        return len((await s.execute(sa.select(Execution))).scalars().all())


async def test_explicit_scheme_not_owned_rejected_on_both_faces(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """不存在 / 属于别的场景的方案 ID:JWT 与令牌两面都 422
    scheme_not_owned,不建执行行。未显式给方案、给了本场景的方案、raw
    保留字照常受理。"""
    cap = await _capture_fanout(monkeypatch)
    jwt = await register_and_login(client, "b0_own", "pw123456")
    uid = await _user_id("b0_own")
    env = await _env("b0-own")
    await _identity(ALIAS, env, "b0_own-a")
    await _account(uid, env, "b0_own-a")
    await _deploy(env)
    await _instance(env)
    await _scenario(client, jwt, SID)
    await _scenario(client, jwt, OTHER)
    own_scheme = await _default_scheme_id(SID)
    other_scheme = await _default_scheme_id(OTHER)
    tok = await _token_headers(uid)

    for headers in (jwt, tok):
        for bad in ("rs-missing", other_scheme):
            r = await client.post("/api/runs", headers=headers, json={
                "scenarioId": SID, "schemeId": bad})
            assert r.status_code == 422, (bad, r.text)
            assert r.json()["detail"]["code"] == "scheme_not_owned"
    assert await _executions() == 0

    for extra in ({}, {"schemeId": own_scheme}, {"schemeId": "raw"}):
        r = await client.post("/api/runs", headers=jwt, json={
            "scenarioId": SID, **extra})
        assert r.status_code == 201, r.text
        await _wait_terminal(r.json()["executionId"])
    assert len(cap) == 3
