"""清理包 t · 集成任务 —— H3(含 S5):已停用用户作为订阅者的订阅不再被认领。

实现评审升级后的现状(附 E.4):认领事务不判订阅者是否在职,停用账号名下
的订阅按计划被认领、建执行,到握手段才被拒,随后按 interrupted 收口且不计
失败,订阅回 idle 无限重排 —— 每个调度周期多一条 failed 执行,不暂停、不
通知。

钉子:

* 认领闸:持有人已停用的到期 idle 订阅不被认领、不建 Execution,按
  ``holder_inactive`` 暂停并提交;时间线与通知到达持有人;之后每拍认领
  零新增执行(S5 空转闭环);
* 系统账号豁免:``is_system`` 持有人即使 ``is_active`` 为假也照常认领;
* 停用入口 ``pause_subscriptions_of_deactivated``:只暂停本人名下 idle
  订阅、不覆盖已暂停原因、不动 running 与他人订阅、系统账号 0 条;写入
  留在调用方事务(调用方回滚即整笔作废);
* 手动认领:持有人已停用 → ``subscription_holder_inactive``,已暂停的订阅
  不改写原因;
* 恢复面:``holder_inactive`` 在「启动」放行集内(重新启用不自动复活,本人
  恢复);token_* 专属路径不代偿的既有口径不变。
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import ActivityEvent, Notification
from app.models.composer_scenario import ComposerScenario
from app.models.execution import Execution
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import integration_dispatch as _idp

from tests.helpers import (
    default_space_id,
    make_draft,
    register_and_login,
    seed_service_runtime,
)
from tests.inbound_fixtures import seed_platform_user
from tests.test_upc_m3_boundary_3b2 import _sub_of, _uid_of
from tests.test_upc_m3_dispatch_3b import _STEPS


async def _seed_sub(
    name: str, *, owner: int, holder: int, state: str = "idle",
    reason: str = "", due: bool = True,
) -> tuple[int, int, int]:
    """库级种子:owner 默认私有空间里的场景 + 默认方案 + 模板 + holder 的
    订阅。指纹用非空字面量(认领面只要求非空;本文件不跑解析段)。
    返回 (template_id, subscription_id, project_id)。"""
    from app.models.composer_run_scheme import ComposerRunScheme
    await seed_service_runtime("svc")
    async with db_module.SessionLocal() as s:
        pid = await default_space_id(s, owner)
        s.add(ComposerScenario(
            scenario_id=f"sc-{name}", owner_id=owner, owner_name="seed",
            project_id=pid, payload=make_draft(f"sc-{name}", steps=_STEPS)))
        await s.flush()
        scheme = ComposerRunScheme(
            scheme_id=f"rs-{name}", scenario_id=f"sc-{name}",
            project_id=pid, name="默认", is_default=True, payload={})
        s.add(scheme)
        await s.flush()
        s.add(IntegrationTask(
            name=f"task-{name}", owner_id=owner, project_id=pid,
            scenario_id=f"sc-{name}", trigger_cron="*/5 * * * *",
            result_policy="latest"))
        await s.flush()
        tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
            IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=holder, enabled=True,
            state=state, paused_reason=reason,
            running_since=(datetime.now(UTC) if state == "running" else None),
            next_run_at=(datetime.now(UTC) if due else None),
            scheme_choice="default", scheme_uid=str(scheme.scheme_uid),
            consent_fingerprint="seeded-fp"))
        await s.commit()
        sub_id = (await s.execute(sa.select(IntegrationSubscription.id).where(
            IntegrationSubscription.template_id == tpl_id))).scalars().one()
        return tpl_id, sub_id, pid


async def _set_active(user_id: int, active: bool) -> None:
    """直写在职位(认领闸本体的单测腿:不经停用入口,避开其连带处置)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE users SET is_active = :a WHERE id = :i"),
            {"a": active, "i": user_id})
        await s.commit()


async def _execution_ids(sub_id: int) -> list[int]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(Execution.id).where(
            Execution.subscription_id == sub_id))).scalars().all())


async def _paused_timeline(actor_id: int, tpl_id: int) -> list[ActivityEvent]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(ActivityEvent).where(
            ActivityEvent.actor_id == actor_id,
            ActivityEvent.kind == "integration.paused",
            ActivityEvent.resource_id == str(tpl_id)))).scalars().all())


async def _notifications(user_id: int) -> list[Notification]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == "integration"))).scalars().all())


async def _claim_scheduled() -> list[tuple[int, int]]:
    async with db_module.SessionLocal() as s:
        return await _idp.claim_scheduled(s)


# ══ 认领闸(H3a / S5)═══════════════════════════════════════════════

class TestClaimGate:

    async def test_deactivated_holder_not_claimed_and_paused(self, client):
        """S5 闭环:停用订阅者的到期订阅不被认领、不建 Execution,按
        holder_inactive 暂停并提交(运维态暂停:不计失败、不改运行结论);
        时间线与通知到达持有人;再拍零新增。"""
        await register_and_login(client, "t3_owner", "pw123456")
        await register_and_login(client, "t3_sub", "pw123456")
        owner = await _uid_of("t3_owner")
        holder = await _uid_of("t3_sub")
        tpl, sub_id, _ = await _seed_sub(
            "t3gate", owner=owner, holder=holder)
        await _set_active(holder, False)

        assert await _claim_scheduled() == []

        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "holder_inactive"
        assert sub.paused_reason == _idp.PAUSE_HOLDER_INACTIVE
        assert "已停用" in (sub.last_error or "")
        assert sub.running_since is None
        # 不建 Execution、不计失败 —— 没有运行发生
        assert await _execution_ids(sub_id) == []
        assert int(sub.fail_streak or 0) == 0
        assert (sub.run_status or "") == ""
        # 收口:时间线 + 通知(S5「不暂停、不通知」的反面)
        timeline = await _paused_timeline(holder, tpl)
        assert [t.detail.get("reason") for t in timeline] == [
            "holder_inactive"]
        notes = await _notifications(holder)
        assert len(notes) == 1
        assert "已暂停" in notes[0].title
        assert "已停用" in (notes[0].body or "")
        # 下一拍:已暂停不再到期,零新增执行(不再每拍多一条 failed)
        assert await _claim_scheduled() == []
        assert await _execution_ids(sub_id) == []

    async def test_paused_once_then_stays_paused(self, client):
        """重复到拍不重复暂停、不重复通知(已 paused 不再进到期筛选)。"""
        await register_and_login(client, "t3_once_o", "pw123456")
        await register_and_login(client, "t3_once_s", "pw123456")
        owner = await _uid_of("t3_once_o")
        holder = await _uid_of("t3_once_s")
        tpl, sub_id, _ = await _seed_sub(
            "t3once", owner=owner, holder=holder)
        await _set_active(holder, False)
        for _ in range(3):
            assert await _claim_scheduled() == []
        assert len(await _paused_timeline(holder, tpl)) == 1
        assert len(await _notifications(holder)) == 1
        assert (await _sub_of(sub_id)).state == "paused"

    async def test_active_holder_still_claimed(self, client):
        """对照:在职持有人不受在职闸影响,照常认领。"""
        await register_and_login(client, "t3_live", "pw123456")
        uid = await _uid_of("t3_live")
        _tpl, sub_id, _ = await _seed_sub("t3live", owner=uid, holder=uid)

        claimed = await _claim_scheduled()

        assert [sid for sid, _ in claimed] == [sub_id]
        sub = await _sub_of(sub_id)
        assert sub.state == "running"
        assert sub.paused_reason == ""
        assert await _notifications(uid) == []

    async def test_mixed_batch_claims_active_and_pauses_inactive(
            self, client):
        """同一拍:在职的照常认领、停用的暂停,两种结果同一事务提交
        (有暂停的拍不会因「无认领不提交」把暂停丢掉)。"""
        await register_and_login(client, "t3_mix_o", "pw123456")
        await register_and_login(client, "t3_mix_live", "pw123456")
        await register_and_login(client, "t3_mix_off", "pw123456")
        owner = await _uid_of("t3_mix_o")
        live = await _uid_of("t3_mix_live")
        off = await _uid_of("t3_mix_off")
        await _seed_sub("t3mixlive", owner=owner, holder=live)
        _tpl, off_sub, _ = await _seed_sub(
            "t3mixoff", owner=owner, holder=off)
        await _set_active(off, False)

        claimed = await _claim_scheduled()

        assert len(claimed) == 1
        claimed_sub = claimed[0][0]
        assert claimed_sub != off_sub
        assert (await _sub_of(claimed_sub)).state == "running"
        paused = await _sub_of(off_sub)
        assert paused.state == "paused"
        assert paused.paused_reason == "holder_inactive"
        assert await _execution_ids(off_sub) == []

    async def test_system_holder_exempt(self, client):
        """系统账号豁免:is_system 持有人即使 is_active 为假也照常认领,
        不被按 holder_inactive 暂停(平台订阅不受影响)。"""
        sys_uid = await seed_platform_user()
        await register_and_login(client, "t3_sys_o", "pw123456")
        owner = await _uid_of("t3_sys_o")
        _tpl, sub_id, _ = await _seed_sub(
            "t3sys", owner=owner, holder=sys_uid)
        # 系统用户受停用面保护(API 一律 409),直写布景
        await _set_active(sys_uid, False)

        claimed = await _claim_scheduled()

        assert [sid for sid, _ in claimed] == [sub_id]
        sub = await _sub_of(sub_id)
        assert sub.state == "running"
        assert sub.paused_reason == ""
        assert await _paused_timeline(sys_uid, _tpl) == []

    async def test_api_deactivation_then_no_claim(self, client):
        """经停用入口停用后,下一拍调度不认领该订阅:订阅最终
        paused/holder_inactive、名下零执行(停用入口是否已先行暂停不影响
        结论)。"""
        from tests.helpers import role_headers
        await register_and_login(client, "t3_api_s", "pw123456")
        holder = await _uid_of("t3_api_s")
        _tpl, sub_id, _ = await _seed_sub(
            "t3api", owner=holder, holder=holder)
        h_admin = await role_headers(client, "t3_api_adm", role="super_admin")
        r = await client.patch(f"/api/users/{holder}", headers=h_admin,
                               json={"is_active": False})
        assert r.status_code == 200, r.text

        assert await _claim_scheduled() == []

        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "holder_inactive"
        assert await _execution_ids(sub_id) == []


# ══ 手动认领同闸(H3a)═════════════════════════════════════════════

class TestManualClaim:

    async def test_inactive_holder_pauses_and_raises(self, client):
        await register_and_login(client, "t3_m", "pw123456")
        uid = await _uid_of("t3_m")
        _tpl, sub_id, _ = await _seed_sub("t3m", owner=uid, holder=uid)
        await _set_active(uid, False)

        with pytest.raises(_idp.IntegrationClaimError) as ei:
            async with db_module.SessionLocal() as s:
                sub = await s.get(IntegrationSubscription, sub_id)
                await _idp.claim_manual(s, sub)

        assert ei.value.code == "subscription_holder_inactive"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "holder_inactive"
        assert await _execution_ids(sub_id) == []

    async def test_existing_pause_reason_not_overwritten(self, client):
        """已暂停(真实成因)的订阅:持有人停用后手动触发同样被拒,但
        暂停原因不被 holder_inactive 改写。"""
        await register_and_login(client, "t3_mp", "pw123456")
        uid = await _uid_of("t3_mp")
        _tpl, sub_id, _ = await _seed_sub(
            "t3mp", owner=uid, holder=uid, state="paused",
            reason="token_revoked")
        await _set_active(uid, False)

        with pytest.raises(_idp.IntegrationClaimError) as ei:
            async with db_module.SessionLocal() as s:
                sub = await s.get(IntegrationSubscription, sub_id)
                await _idp.claim_manual(s, sub)

        assert ei.value.code == "subscription_holder_inactive"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "token_revoked"


# ══ 停用入口(H3b)══════════════════════════════════════════════════

class TestDeactivationEntry:

    async def test_pauses_only_idle_subscriptions_of_holder(self, client):
        await register_and_login(client, "t3_e_o", "pw123456")
        await register_and_login(client, "t3_e_h", "pw123456")
        await register_and_login(client, "t3_e_x", "pw123456")
        owner = await _uid_of("t3_e_o")
        holder = await _uid_of("t3_e_h")
        other = await _uid_of("t3_e_x")
        tpl, idle_sub, _ = await _seed_sub(
            "t3eidle", owner=owner, holder=holder)
        _t2, manual_sub, _ = await _seed_sub(
            "t3emanual", owner=owner, holder=holder, state="paused",
            reason="manual")
        _t3, running_sub, _ = await _seed_sub(
            "t3erunning", owner=owner, holder=holder, state="running")
        _t4, other_sub, _ = await _seed_sub(
            "t3eother", owner=owner, holder=other)

        async with db_module.SessionLocal() as s:
            n = await _idp.pause_subscriptions_of_deactivated(s, holder)
            assert n == 1
            await s.commit()

        paused = await _sub_of(idle_sub)
        assert paused.state == "paused"
        assert paused.paused_reason == "holder_inactive"
        assert "已停用" in (paused.last_error or "")
        # 已暂停的不覆盖真实成因;running 的与他人的不动
        manual = await _sub_of(manual_sub)
        assert (manual.state, manual.paused_reason) == ("paused", "manual")
        running = await _sub_of(running_sub)
        assert running.state == "running"
        assert running.running_since is not None
        assert (await _sub_of(other_sub)).state == "idle"
        # 收口:时间线 + 一条汇总通知,随调用方事务落库
        timeline = await _paused_timeline(holder, tpl)
        assert [t.detail.get("reason") for t in timeline] == [
            "holder_inactive"]
        notes = await _notifications(holder)
        assert len(notes) == 1
        assert "1 个集成任务已暂停" in notes[0].title

    async def test_writes_stay_in_caller_transaction(self, client):
        """不提交:调用方回滚即整笔作废(与停用同一事务一笔提交)。"""
        await register_and_login(client, "t3_tx", "pw123456")
        uid = await _uid_of("t3_tx")
        tpl, sub_id, _ = await _seed_sub("t3tx", owner=uid, holder=uid)

        async with db_module.SessionLocal() as s:
            assert await _idp.pause_subscriptions_of_deactivated(s, uid) == 1
            await s.rollback()

        sub = await _sub_of(sub_id)
        assert sub.state == "idle"
        assert sub.paused_reason == ""
        assert await _paused_timeline(uid, tpl) == []
        assert await _notifications(uid) == []

    async def test_system_user_exempt(self, client):
        """系统账号豁免:0 条,名下订阅不动。"""
        sys_uid = await seed_platform_user()
        await register_and_login(client, "t3_e_so", "pw123456")
        owner = await _uid_of("t3_e_so")
        _tpl, sub_id, _ = await _seed_sub(
            "t3esys", owner=owner, holder=sys_uid)
        await _set_active(sys_uid, False)

        async with db_module.SessionLocal() as s:
            n = await _idp.pause_subscriptions_of_deactivated(s, sys_uid)
            await s.commit()

        assert n == 0
        assert (await _sub_of(sub_id)).state == "idle"

    async def test_nothing_to_pause_returns_zero(self, client):
        await register_and_login(client, "t3_e_none", "pw123456")
        uid = await _uid_of("t3_e_none")

        async with db_module.SessionLocal() as s:
            n = await _idp.pause_subscriptions_of_deactivated(s, uid)
            await s.commit()

        assert n == 0
        assert await _notifications(uid) == []


# ══ 恢复面(H3c)════════════════════════════════════════════════════

class TestResumeAllowed:

    async def test_holder_inactive_resumable_by_holder(self, client):
        """holder_inactive 在「启动」放行集内:账号重新启用后本人恢复
        (重新启用不自动复活 —— 行为模型 §2.1)。"""
        from app.routers.integration import _RESUMABLE
        h = await register_and_login(client, "t3_r", "pw123456")
        uid = await _uid_of("t3_r")
        tpl, sub_id, _ = await _seed_sub(
            "t3resume", owner=uid, holder=uid, state="paused",
            reason="holder_inactive", due=False)
        # 原因常量与放行集同源(字面量漂移即红)
        assert _idp.PAUSE_HOLDER_INACTIVE in _RESUMABLE

        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/resume", headers=h)

        assert r.status_code == 200, r.text
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"
        assert sub.paused_reason == ""
        assert sub.next_run_at is not None
        assert r.json()["instance"]["state"] == "idle"

    async def test_token_invalidated_still_dedicated_path(self, client):
        """对照:token_invalidated 仍不在放行集(续期 / 重新生成后自动
        恢复,「启动」不代偿)—— 本次只放行 holder_inactive 一个原因。"""
        h = await register_and_login(client, "t3_r2", "pw123456")
        uid = await _uid_of("t3_r2")
        tpl, sub_id, _ = await _seed_sub(
            "t3resume2", owner=uid, holder=uid, state="paused",
            reason="token_invalidated", due=False)

        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/resume", headers=h)

        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "resume_not_allowed"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "token_invalidated"

    async def test_me_alert_names_holder_inactive_pause(self, client):
        """账号停用期间被暂停的订阅在 /me/summary 告警里有成因标签(重新
        启用后不自动复活,用户要看得懂「为什么停、去哪恢复」)。"""
        h = await register_and_login(client, "t3_r4", "pw123456")
        uid = await _uid_of("t3_r4")
        tpl, sub_id, _ = await _seed_sub(
            "t3resume4", owner=uid, holder=uid, state="paused",
            reason=_idp.PAUSE_HOLDER_INACTIVE, due=False)

        r = await client.get("/api/me/summary", headers=h)

        assert r.status_code == 200, r.text
        hits = [a for a in r.json()["alerts"]
                if a["id"] == f"integration_paused:{sub_id}"]
        assert len(hits) == 1, r.json()["alerts"]
        assert hits[0]["title"].endswith("账号停用期间已暂停")
        assert hits[0]["link"] == f"/integrations/{tpl}"
