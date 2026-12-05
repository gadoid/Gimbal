"""清理包 s13 · 收口记账的两处回归(迁移旧用例时发现)。

旧实现的收口分两条通道:运行结果走 ``_finish``(写 last_run_at / run_status、
累加 fail_streak),同意闸暂停走 ``_pause_consent_changed``(运维态写入:只写
state / paused_reason / last_error,不动运行结论)。活路径把两路并进了同一个
终态事务 ``_apply_subscription_outcome``,但没保留这个区分:

* 同意闸族(template_changed / scheme_blocked / public_template / made_private)
  被按运行失败记账 —— fail_streak 加一、run_status 改 auth、last_run_at 前移。
  重新确认不清零,之后会提前触发连续失败告警与自动暂停;
* 从 paused 手动启动的订阅,暂停原因在本轮终态没被消费(认领事务的说明写的
  是「保留到本轮终态」):行回到 idle 仍带原因,接口回显 pausedReason,且
  每次成功收口都多记一条 ``integration.paused`` 时间线。

对照口径:持有人停用的认领闸(PAUSE_HOLDER_INACTIVE)在活路径上就是按
「运维态暂停、不计失败、不改运行结论」处理的;鉴权类失败(token_* / auth)
仍是运行失败,照旧记账。
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.services import integration_dispatch as _idp

from tests.helpers import register_and_login
from tests.test_cleanup_s13_finish_semantics import (
    arm_dispatch_counter,
    bump_template_revision,
    claim_and_drive,
    execution_of,
    fake_executor,
    finish_with,
    finished_pass,
    integration_notifications,
    seed_runnable,
    subscription_of,
    uid_of,
)
from tests.test_cleanup_s13_live_path_gates import paused_timeline_of
from tests.test_upc_m3_dispatch_3b import _claim_job, _claim_manual

CONSENT_FAMILY = ("template_changed", "scheme_blocked", "public_template",
                  "made_private")
PAST = datetime(2026, 1, 1, tzinfo=UTC)


async def _preset(sub_id: int, **values) -> None:
    """直写订阅行的运行结论位(预置「上一轮」的状态)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(IntegrationSubscription).where(
            IntegrationSubscription.id == sub_id).values(**values))
        await s.commit()


class Seeded(NamedTuple):
    tpl: int          # template_id
    sub: int          # subscription_id
    holder: int
    project: int      # 模板所在项目(私有空间;详情走项目路径)
    headers: dict


async def _seed_streak(client, name: str) -> Seeded:
    """持有人注册 + 可运行种子,订阅预置成「上一轮 ok、已累计 2 次失败、
    上次运行在今年 1 月」。"""
    uname = f"s13k_{name}"
    h = await register_and_login(client, uname, "pw123456")
    uid = await uid_of(uname)
    tpl, sub_id, pid = await seed_runnable(name, owner=uid)
    await _preset(sub_id, fail_streak=2, run_status="ok", last_run_at=PAST)
    return Seeded(tpl, sub_id, uid, pid, h)


# ══ 同意闸暂停不是运行失败 ═══════════════════════════════════════════

async def test_consent_gate_pause_keeps_run_conclusion(client, monkeypatch):
    """端到端:认领之后模板内容版本变了 → 解析段同意闸暂停
    template_changed。这是运维态暂停:失败计数、运行结论、上次运行时刻
    原样不动;持有人收到「需要重新确认」,时间线一条;零派发。"""
    c = await _seed_streak(client, "consent")
    tpl, sub_id, holder = c.tpl, c.sub, c.holder
    calls = arm_dispatch_counter(monkeypatch)

    ex_id = await _claim_manual(sub_id)
    job = await _claim_job()
    assert job["execution_id"] == ex_id
    await bump_template_revision(tpl)      # 认领之后、解析之前
    await _idp.run_integration_job(job)

    sub = await subscription_of(sub_id)
    assert (sub.state, sub.paused_reason) == ("paused", "template_changed")
    assert calls["n"] == 0
    assert sub.fail_streak == 2
    assert sub.run_status == "ok"
    assert sub.last_run_at == PAST
    assert await paused_timeline_of(holder, tpl) == ["template_changed"]
    titles = [t for t, _b in await integration_notifications(holder)]
    assert sum("需要重新确认" in t for t in titles) == 1, titles
    # 执行行:从未签发、没有运行发生 —— 认领时预置的 total_runs=1 归零,
    # 内核不再按「计数对不上」打 counterDrift 对账标记(修前每次解析段
    # 闸暂停都记一条 ERROR 日志)
    ex = await execution_of(ex_id)
    assert ex.status == "failed" and ex.launch_id is None
    assert (ex.total_runs, ex.passed, ex.failed, ex.skipped) == (0, 0, 0, 0)
    assert not (ex.config_json or {}).get("counterDrift")


@pytest.mark.parametrize("reason", CONSENT_FAMILY)
async def test_consent_family_closeout_does_not_count_as_failure(
        client, reason):
    """整个同意闸族经终态事务收口:不写运行结论、不累加 fail_streak;
    「需要重新确认」通知不依赖 run_status 是否为 auth。"""
    c = await _seed_streak(client, f"fam{CONSENT_FAMILY.index(reason)}")
    tpl, sub_id, holder = c.tpl, c.sub, c.holder
    await _preset(sub_id, fail_streak=2, run_status="ok", last_run_at=PAST)

    assert await finish_with(
        sub_id, "auth", "请重新确认订阅", pause_reason=reason) == "moved"

    sub = await subscription_of(sub_id)
    assert (sub.state, sub.paused_reason) == ("paused", reason)
    assert (sub.fail_streak, sub.run_status, sub.last_run_at) == (2, "ok", PAST)
    titles = [t for t, _b in await integration_notifications(holder)]
    assert sum("需要重新确认" in t for t in titles) == 1, titles
    assert await paused_timeline_of(holder, tpl) == [reason]


async def test_auth_failure_closeout_still_counts(client):
    """对照:鉴权类失败是运行失败 —— 照旧累加 fail_streak、改写运行结论、
    前移上次运行时刻。"""
    sub_id = (await _seed_streak(client, "authfail")).sub

    assert await finish_with(sub_id, "auth", "401 unauthorized") == "moved"

    sub = await subscription_of(sub_id)
    assert (sub.state, sub.paused_reason) == ("paused", "auth_failed")
    assert sub.fail_streak == 3
    assert sub.run_status == "auth"
    assert sub.last_run_at > PAST


# ══ 手动启动消费暂停原因 ═════════════════════════════════════════════

async def test_manual_start_from_paused_consumes_reason(client, monkeypatch):
    """从 paused 手动启动:暂停原因保留到本轮终态,收口回 idle 时清掉 ——
    行上不再挂着过期原因,接口回显为空,成功收口不再多记
    ``integration.paused`` 时间线。连跑三轮验证不会累计。"""
    c = await _seed_streak(client, "stale")
    tpl, sub_id, holder = c.tpl, c.sub, c.holder
    await _preset(sub_id, state="paused", paused_reason="manual")

    for _ in range(3):
        await fake_executor(monkeypatch, finished_pass())
        await claim_and_drive(sub_id)
        sub = await subscription_of(sub_id)
        assert sub.state == "idle", sub.state

    assert sub.paused_reason == ""
    assert sub.run_status == "ok"
    assert await paused_timeline_of(holder, tpl) == []
    # 详情走项目路径(全局 GET /integration/tasks/{id} 已退役)
    r = await client.get(
        f"/api/projects/{c.project}/integration-tasks/{tpl}", headers=c.headers)
    assert r.status_code == 200, r.text
    assert r.json()["instance"]["pausedReason"] == ""
