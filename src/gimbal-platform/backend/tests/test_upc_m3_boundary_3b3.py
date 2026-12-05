"""UPC M3 切片 3B 暂停类写面取消位接线 + 撤销先赢/握手先赢屏障时序
矩阵(计划「锁序与启动授权」「暂停与清理」「订阅状态不变量」;台账
§3.35 停点残余)。

九类暂停/撤销写面:自暂停、成员移除、用户停用、Token 换绑(解绑)、
Token 吊销、模板转私、模板软删、目标下架、Scheme blocked —— 统一经
取消位接线(暂停态照常置、清 due、保留 running_since;名下非终态执行
经统一取消入口置取消位,已 accepted 的同事务登记 cancellation outbox,
来源 user/revocation)后,各跑两种屏障时序:

* 撤销先赢(撤销提交在解析/握手前):本次零发送(POST 零次),执行按
  canceled 收口,订阅暂停保留到收口之后;
* 握手先赢(POST 已 accepted 后撤销):取消位 + cancellation outbox
  (来源 first-writer-wins),worker 消费协作取消到终态,订阅暂停
  保留、不计 fail_streak、due 保持清空。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir

from tests.helpers import (
    default_space_id,
    ensure_fk_users,
    make_draft,
    mk_normal_project,
    register_and_login,
    register_and_login_as,
    seed_service_runtime,
)
from tests.integration_3b import seed_executor_instance
from tests.test_upc_m3_boundary_3b2 import (
    _STEPS,
    _ex_of,
    _manual_advance,
    _sub_of,
    _uid_of,
)
from tests.test_upc_m3_dispatch_3b import (
    FakeHandle,
    _claim_job,
    _claim_manual,
    _materialize_passthrough,
    _no_workers,
    _plate_passthrough,
    _use_handle,
)

# ══ 种子与断言助手 ═══════════════════════════════════════════════

async def _seed_p(
    monkeypatch, name: str, *, owner: int, holder: int,
    project_id: int | None = None,
) -> tuple[int, int, str]:
    """库级参数化种子:场景 + 默认方案 + 模板 + holder 的订阅(指纹经
    refresh 归一)。project_id 缺省 = owner 默认私有空间。返回
    (template_id, subscription_id, scheme_uid)。"""
    await seed_service_runtime("svc")
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, owner)
        await ensure_fk_users(s, holder)
        pid = project_id if project_id is not None \
            else await default_space_id(s, owner)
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
            state="idle", next_run_at=None,
            scheme_choice="default", scheme_uid=str(scheme.scheme_uid),
            consent_fingerprint=""))
        await s.commit()
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == f"sc-{name}"))).scalar_one()
        sub = (await s.execute(sa.select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id))).scalar_one()
        tpl = await s.get(IntegrationTask, tpl_id)
        await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        await s.commit()
        return tpl_id, sub.id, str(scheme.scheme_uid)


async def _bind_token(client, h, tpl_id: int, *, owner: int) -> int:
    """模板绑定持有人个人令牌(停用/吊销/解绑三族的订阅联动入口):
    S8 注册底座 + 步骤别名 "svc" 的默认账户绑定(令牌路径派发的预检
    要求引用别名 ∈ 令牌范围且条目已装载),API 签发后直写
    tpl.token_id 并重算同意指纹(绑定改变指纹输入)。返回令牌 id。"""
    from tests.test_authz_m2b_q3_dataset_accounts import _binding
    from tests.test_authz_s8_project_credentials import _seed_registry_base
    await _seed_registry_base()
    acc_id = await _binding(
        owner=owner, alias="svc", org="acct-b3", default=True)
    r = await client.post("/api/access-tokens", headers=h, json={
        "kind": "personal", "name": f"tk-{tpl_id}", "ttlDays": 30,
        "scope": {"aliases": ["svc"], "authIds": [acc_id]}})
    assert r.status_code == 201, r.text
    tok_id = r.json()["id"]
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE integration_tasks SET token_id = :t WHERE id = :i"),
            {"t": tok_id, "i": tpl_id})
        # 重算订阅同意指纹(与重确认同款),否则后续解析按指纹失配暂停
        tpl = await s.get(IntegrationTask, tpl_id)
        sub = (await s.execute(sa.select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id))).scalar_one()
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        await s.commit()
    return tok_id


async def _cancel_bit(ex_id: int) -> bool:
    from app.models.execution import ExecutionJob
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecutionJob.cancel_requested)
                               .where(ExecutionJob.execution_id == ex_id))
               ).scalar()
        return bool(row)


async def _outbox_of(ex_id: int) -> str | None:
    from app.models.execution_runtime import IntegrationCancellationOutbox
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(IntegrationCancellationOutbox.cancel_source).where(
                IntegrationCancellationOutbox.execution_id == ex_id))
        ).scalar()


async def _assert_paused_open(
    sub_id: int, ex_id: int, *, reason: str,
    outbox: str | None,
) -> None:
    """撤销写面落定后的在飞不变量:订阅暂停(原因保留)、清 due、
    保留 running_since;执行不写终态、取消位已置;outbox 按是否
    accepted 断言来源(无则 None)。"""
    sub = await _sub_of(sub_id)
    assert sub.state == "paused", sub.state
    assert sub.paused_reason == reason
    assert sub.next_run_at is None          # 清 due,不回调度
    assert sub.running_since is not None    # 待对账执行保留 running_since
    ex = await _ex_of(ex_id)
    assert ex.status in ("queued", "running")   # 撤销不写终态
    assert await _cancel_bit(ex_id)
    assert await _outbox_of(ex_id) == outbox


async def _assert_closed_canceled(
    sub_id: int, ex_id: int, *, reason: str,
) -> None:
    """协作取消收口后:执行 canceled、outbox 同事务清理、订阅暂停
    保留(原因不变)、不计 fail_streak、due 保持清空。"""
    ex = await _ex_of(ex_id)
    assert ex.status == "canceled"
    assert await _outbox_of(ex_id) is None
    sub = await _sub_of(sub_id)
    assert sub.state == "paused" and sub.paused_reason == reason
    assert sub.next_run_at is None
    assert int(sub.fail_streak or 0) == 0    # canceled 不计失败


def _patched(monkeypatch, epoch: int, *, post=None) -> FakeHandle:
    _no_workers(monkeypatch)
    _plate_passthrough(monkeypatch)
    _materialize_passthrough(monkeypatch)
    handle = FakeHandle(post=post) if post else FakeHandle()
    handle.epoch = epoch
    _use_handle(monkeypatch, handle)
    return handle


async def _archive_space(client, h, name: str) -> int:
    """第二私有空间(默认空间不可归档)→ 归档族布景。"""
    r = await client.post("/api/projects", headers=h, json={
        "name": f"arch-{name}", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def _legacy_private_face(tpl_id: int) -> None:
    """模板转私写面 · 存量路径(路由同款两步):清理包 t 起项目内模板转私的
    请求面按模板越区修复 422(§11.5 同区闸补到更新面),不再经 HTTP 可达
    —— 这里直接造出「模板已转私」的存量行并触发原 PATCH 提交后的同一
    撤销写面:模板落回属主默认私有空间(zone.apply_private_zone,原端点
    写点)→ 非属主订阅按 made_private 暂停(pause_subscriber_instances)。"""
    from app.services.zone import apply_private_zone
    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, tpl_id)
        await apply_private_zone(s, tpl, tpl.owner_id)
        await s.commit()
    await _ir.pause_subscriber_instances(
        tpl, paused_reason="made_private",
        message="模板已转为私有,执行已暂停;模板重新公开后请重新确认订阅")


# ══ 写面取消位接线的细节面 ════════════════════════════════════════

class TestWriteFaceWiring:

    async def test_self_pause_idle_face_unchanged(
            self, client, monkeypatch):
        """idle 订阅自暂停(无在飞):照旧 paused/manual,不产生取消位
        或 outbox 副作用。"""
        h = await register_and_login(client, "b3_idle", "pw123456")
        uid = await _uid_of("b3_idle")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3idle", owner=uid, holder=uid)
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/pause", headers=h)
        assert r.status_code == 200, r.text
        sub = await _sub_of(sub_id)
        assert sub.state == "paused" and sub.paused_reason == "manual"

    async def test_self_pause_accepted_registers_user_outbox(
            self, client, monkeypatch):
        """已 accepted 的执行自暂停:取消位 + cancellation outbox 恰一
        行,来源 user(与撤销族的 revocation 区分)。"""
        h = await register_and_login(client, "b3_pu", "pw123456")
        uid = await _uid_of("b3_pu")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3pu", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        fh = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        dto = await _manual_advance(ex_id, job, fh)
        res, _ = await _idp.handshake(
            db_module.SessionLocal, ex_id, job["attempts"], fh, dto)
        assert res == _idp.HandshakeResult.ACCEPTED
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/pause", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="manual", outbox="user")
        assert len(fh.post_calls) == 1       # 撤销前恰一次 POST

    async def test_archive_pauses_idle_subscriptions(
            self, client, monkeypatch):
        """项目归档的基本暂停面:idle 订阅(无在飞)按 made_private
        暂停(恢复路径 = 项目恢复后重新确认)。"""
        h = await register_and_login(client, "b3_ar", "pw123456")
        uid = await _uid_of("b3_ar")
        proj = await _archive_space(client, h, "b3ar")
        _tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3ar", owner=uid, holder=uid, project_id=proj)
        r = await client.post(f"/api/projects/{proj}/archive", headers=h)
        assert r.status_code == 200, r.text
        sub = await _sub_of(sub_id)
        assert sub.state == "paused" and sub.paused_reason == "made_private"


# ══ 撤销先赢:撤销提交在解析/握手前 → 本次零发送 ═════════════════

class TestBarrierRevocationFirst:

    async def test_self_pause(self, client, monkeypatch):
        h = await register_and_login(client, "b3_r1", "pw123456")
        uid = await _uid_of("b3_r1")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3r1", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/pause", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="manual", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []       # 撤销先提交 → 零发送
        await _assert_closed_canceled(sub_id, ex_id, reason="manual")

    async def test_member_removal(self, client, monkeypatch):
        owner_h = await register_and_login(client, "b3_mro", "pw123456")
        await register_and_login(client, "b3_mrm", "pw123456")
        owner = await _uid_of("b3_mro")
        member = await _uid_of("b3_mrm")
        pid = await mk_normal_project(
            "np-b3mrem", {"b3_mro": "admin", "b3_mrm": "member"})
        _tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3mrem", owner=owner, holder=member,
            project_id=pid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.delete(
            f"/api/projects/{pid}/members/{member}", headers=owner_h)
        assert r.status_code in (200, 204), r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="made_private", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(sub_id, ex_id, reason="made_private")

    async def test_user_deactivation(self, client, monkeypatch):
        admin_h = await register_and_login_as(client, "b3_adm", "pw123456", role="super_admin")
        await register_and_login(client, "b3_deact", "pw123456")
        uid = await _uid_of("b3_deact")
        h = await register_and_login(client, "b3_deact", "pw123456")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3deact", owner=uid, holder=uid)
        await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.patch(
            f"/api/users/{uid}", headers=admin_h,
            json={"is_active": False})
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="token_invalidated", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(
            sub_id, ex_id, reason="token_invalidated")

    async def test_token_unbind(self, client, monkeypatch):
        h = await register_and_login(client, "b3_unb", "pw123456")
        uid = await _uid_of("b3_unb")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3unb", owner=uid, holder=uid)
        await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.patch(
            f"/api/integration/tasks/{tpl}", headers=h,
            json={"tokenId": None})
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="manual", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(sub_id, ex_id, reason="manual")

    async def test_token_revoke(self, client, monkeypatch):
        h = await register_and_login(client, "b3_rvk", "pw123456")
        uid = await _uid_of("b3_rvk")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3rvk", owner=uid, holder=uid)
        tok_id = await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.delete(f"/api/access-tokens/{tok_id}", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="token_revoked", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(
            sub_id, ex_id, reason="token_revoked")

    async def test_template_private(self, client, monkeypatch):
        owner_h = await register_and_login(client, "b3_tpo", "pw123456")
        await register_and_login(client, "b3_tpm", "pw123456")
        owner = await _uid_of("b3_tpo")
        member = await _uid_of("b3_tpm")
        pid = await mk_normal_project(
            "np-b3priv", {"b3_tpo": "admin", "b3_tpm": "member"})
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3priv", owner=owner, holder=member,
            project_id=pid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        # 请求面:项目内模板转私 422(模板越区修复),在飞执行与订阅零副作用
        r = await client.patch(
            f"/api/integration/tasks/{tpl}", headers=owner_h,
            json={"visibility": "private"})
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "scenario_not_in_project"
        assert await _cancel_bit(ex_id) is False
        assert (await _sub_of(sub_id)).state == "running"
        # 存量转私行走同一撤销写面
        await _legacy_private_face(tpl)
        await _assert_paused_open(
            sub_id, ex_id, reason="made_private", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(sub_id, ex_id, reason="made_private")

    async def test_template_delete(self, client, monkeypatch):
        h = await register_and_login(client, "b3_del", "pw123456")
        uid = await _uid_of("b3_del")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3del", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        r = await client.delete(f"/api/integration/tasks/{tpl}", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="template_changed", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(
            sub_id, ex_id, reason="template_changed")

    async def test_target_delisting(self, client, monkeypatch):
        """公共内容下架(路由同款两步:retire 软删 + 撤销面暂停)。"""
        _h = await register_and_login(client, "b3_tdl", "pw123456")
        uid = await _uid_of("b3_tdl")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3tdl", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        from app.services.zone import public_project_id
        async with db_module.SessionLocal() as s:
            pub = await public_project_id(s)
            await s.execute(sa.text(
                "UPDATE integration_tasks SET project_id = :p"
                " WHERE id = :i"), {"p": pub, "i": tpl})
            await s.commit()
            tpls = await _ir.retire_templates_for_public_target(
                s, scenario_id="sc-b3tdl")
            await s.commit()
        assert [t.id for t in tpls] == [tpl]
        await _ir.pause_retired_template_subscriptions(
            tpls, message="引用的公共内容已下架,模板已移除")
        await _assert_paused_open(
            sub_id, ex_id, reason="template_changed", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(
            sub_id, ex_id, reason="template_changed")

    async def test_scheme_blocked(self, client, monkeypatch):
        """Scheme blocked 写面(用户处置同款:置 blocked 后撤销面暂停)。"""
        _h = await register_and_login(client, "b3_sch", "pw123456")
        uid = await _uid_of("b3_sch")
        tpl, sub_id, scheme_uid = await _seed_p(
            monkeypatch, "b3sch", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        handle = _patched(monkeypatch, epoch)
        ex_id = await _claim_manual(sub_id)
        from app.models.scheme_repair import ACTION_DISPOSAL_BLOCKED, REASON_COMBO_MISSING
        from app.services import scheme_repair as _repair
        async with db_module.SessionLocal() as s:
            scheme = (await s.execute(sa.select(ComposerRunScheme).where(
                ComposerRunScheme.scheme_id == "rs-b3sch"))).scalar_one()
            await _repair.mark_blocked(
                s, scheme, reason=REASON_COMBO_MISSING,
                action=ACTION_DISPOSAL_BLOCKED,
                request_id=f"b3-test:{tpl}", actor_id=uid,
                actor_name="b3_sch",
                note="屏障测试:组合绑定解离")
            await s.commit()
        await _idp.pause_scheme_blocked_subscriptions(
            db_module.SessionLocal, [scheme_uid])
        await _assert_paused_open(
            sub_id, ex_id, reason="scheme_blocked", outbox=None)
        await _idp.run_integration_job(await _claim_job())
        assert handle.post_calls == []
        await _assert_closed_canceled(
            sub_id, ex_id, reason="scheme_blocked")


# ══ 握手先赢:POST 已 accepted 后撤销 → 协作取消收口 ═════════════

class TestBarrierHandshakeFirst:

    async def _accepted(
        self, monkeypatch, sub_id: int, epoch: int,
    ) -> tuple[int, dict, FakeHandle]:
        """推进到已 accepted(认领 → 解析 → 冻结 → 签发 → 握手 200),
        返回 (execution_id, job, handle)。"""
        ex_id = await _claim_manual(sub_id)
        fh = FakeHandle()
        fh.epoch = epoch
        _use_handle(monkeypatch, fh)
        job = await _claim_job()
        dto = await _manual_advance(ex_id, job, fh)
        res, _ = await _idp.handshake(
            db_module.SessionLocal, ex_id, job["attempts"], fh, dto)
        assert res == _idp.HandshakeResult.ACCEPTED
        return ex_id, job, fh

    async def _close_cooperative(self, sub_id, ex_id, job, reason):
        """worker 消费协作取消到终态(对端 run 以取消收尾)。"""
        moved = await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=job["attempts"],
            run_status="canceled", error="协作取消收尾(canceled)")
        assert moved == "moved"
        await _assert_closed_canceled(sub_id, ex_id, reason=reason)

    async def test_self_pause(self, client, monkeypatch):
        h = await register_and_login(client, "b3_h1", "pw123456")
        uid = await _uid_of("b3_h1")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3h1", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, fh = await self._accepted(monkeypatch, sub_id, epoch)
        assert len(fh.post_calls) == 1
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/pause", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="manual", outbox="user")
        await self._close_cooperative(sub_id, ex_id, job, "manual")

    async def test_member_removal(self, client, monkeypatch):
        owner_h = await register_and_login(client, "b3_hmo", "pw123456")
        await register_and_login(client, "b3_hmm", "pw123456")
        owner = await _uid_of("b3_hmo")
        member = await _uid_of("b3_hmm")
        pid = await mk_normal_project(
            "np-b3hrem", {"b3_hmo": "admin", "b3_hmm": "member"})
        _tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hrem", owner=owner, holder=member,
            project_id=pid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        r = await client.delete(
            f"/api/projects/{pid}/members/{member}", headers=owner_h)
        assert r.status_code in (200, 204), r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="made_private", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "made_private")

    async def test_user_deactivation(self, client, monkeypatch):
        admin_h = await register_and_login_as(client, "b3_hadm", "pw123456", role="super_admin")
        h = await register_and_login(client, "b3_hdeact", "pw123456")
        uid = await _uid_of("b3_hdeact")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hdeact", owner=uid, holder=uid)
        await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        r = await client.patch(
            f"/api/users/{uid}", headers=admin_h,
            json={"is_active": False})
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="token_invalidated", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "token_invalidated")

    async def test_token_unbind(self, client, monkeypatch):
        h = await register_and_login(client, "b3_hunb", "pw123456")
        uid = await _uid_of("b3_hunb")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hunb", owner=uid, holder=uid)
        await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        r = await client.patch(
            f"/api/integration/tasks/{tpl}", headers=h,
            json={"tokenId": None})
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="manual", outbox="revocation")
        await self._close_cooperative(sub_id, ex_id, job, "manual")

    async def test_token_revoke(self, client, monkeypatch):
        h = await register_and_login(client, "b3_hrvk", "pw123456")
        uid = await _uid_of("b3_hrvk")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hrvk", owner=uid, holder=uid)
        tok_id = await _bind_token(client, h, tpl, owner=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        r = await client.delete(f"/api/access-tokens/{tok_id}", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="token_revoked", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "token_revoked")

    async def test_template_private(self, client, monkeypatch):
        owner_h = await register_and_login(client, "b3_htpo", "pw123456")
        await register_and_login(client, "b3_htpm", "pw123456")
        owner = await _uid_of("b3_htpo")
        member = await _uid_of("b3_htpm")
        pid = await mk_normal_project(
            "np-b3hpriv", {"b3_htpo": "admin", "b3_htpm": "member"})
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hpriv", owner=owner, holder=member,
            project_id=pid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        # 请求面:项目内模板转私 422(模板越区修复)—— 已 accepted 的执行
        # 与订阅零副作用(无取消位、无 outbox)
        r = await client.patch(
            f"/api/integration/tasks/{tpl}", headers=owner_h,
            json={"visibility": "private"})
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "scenario_not_in_project"
        assert await _cancel_bit(ex_id) is False
        assert await _outbox_of(ex_id) is None
        assert (await _sub_of(sub_id)).state == "running"
        # 存量转私行走同一撤销写面
        await _legacy_private_face(tpl)
        await _assert_paused_open(
            sub_id, ex_id, reason="made_private", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "made_private")

    async def test_template_delete(self, client, monkeypatch):
        h = await register_and_login(client, "b3_hdel", "pw123456")
        uid = await _uid_of("b3_hdel")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3hdel", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        r = await client.delete(f"/api/integration/tasks/{tpl}", headers=h)
        assert r.status_code == 200, r.text
        await _assert_paused_open(
            sub_id, ex_id, reason="template_changed", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "template_changed")

    async def test_target_delisting(self, client, monkeypatch):
        _h = await register_and_login(client, "b3_htdl", "pw123456")
        uid = await _uid_of("b3_htdl")
        tpl, sub_id, _ = await _seed_p(
            monkeypatch, "b3htdl", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        from app.services.zone import public_project_id
        async with db_module.SessionLocal() as s:
            pub = await public_project_id(s)
            await s.execute(sa.text(
                "UPDATE integration_tasks SET project_id = :p"
                " WHERE id = :i"), {"p": pub, "i": tpl})
            await s.commit()
            tpls = await _ir.retire_templates_for_public_target(
                s, scenario_id="sc-b3htdl")
            await s.commit()
        await _ir.pause_retired_template_subscriptions(
            tpls, message="引用的公共内容已下架,模板已移除")
        await _assert_paused_open(
            sub_id, ex_id, reason="template_changed", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "template_changed")

    async def test_scheme_blocked(self, client, monkeypatch):
        _h = await register_and_login(client, "b3_hsch", "pw123456")
        uid = await _uid_of("b3_hsch")
        tpl, sub_id, scheme_uid = await _seed_p(
            monkeypatch, "b3hsch", owner=uid, holder=uid)
        epoch = await seed_executor_instance()
        _patched(monkeypatch, epoch)
        ex_id, job, _fh = await self._accepted(monkeypatch, sub_id, epoch)
        from app.models.scheme_repair import ACTION_DISPOSAL_BLOCKED, REASON_COMBO_MISSING
        from app.services import scheme_repair as _repair
        async with db_module.SessionLocal() as s:
            scheme = (await s.execute(sa.select(ComposerRunScheme).where(
                ComposerRunScheme.scheme_id == "rs-b3hsch"))).scalar_one()
            await _repair.mark_blocked(
                s, scheme, reason=REASON_COMBO_MISSING,
                action=ACTION_DISPOSAL_BLOCKED,
                request_id=f"b3-test:{tpl}", actor_id=uid,
                actor_name="b3_hsch",
                note="屏障测试:组合绑定解离")
            await s.commit()
        await _idp.pause_scheme_blocked_subscriptions(
            db_module.SessionLocal, [scheme_uid])
        await _assert_paused_open(
            sub_id, ex_id, reason="scheme_blocked", outbox="revocation")
        await self._close_cooperative(
            sub_id, ex_id, job, "scheme_blocked")
