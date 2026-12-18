"""UPC M3 切片 3B 后续收口面:运行时边界补验(计划 M4 阶段表,主项
10 的边界用例四组;台账 §3.34 停点)。

* 组1 凭证轮换中的派发:模板 revision 解析前/冻结提交后两腿(前者指纹
  失配暂停零派发,后者请求体与快照保持冻结值);DTO 后秘密装载前轮换
  → 旧版本装载零行;装载之后、握手之前轮换 → 账户行锁下复验失配零外
  呼,按键封口后 ``credential_changed_during_dispatch`` 失败收口、订阅
  不停;仅密码轮换指纹不变;账户删除重建指纹翻转(暂停要求重新确认);
* 组2 收口信号:复活钩子在飞只置 ``resume_requested``;手动恢复对在飞
  执行被拒;在飞期间重确认整组写事实 + ``reconfirmed_pending``(调度
  字段不动),收口事务按当前内容重算比较(一致恢复 / 失配按
  template_changed 暂停);resume 信号遇本次收口新增失败原因作废;
  无在飞执行的 running 重确认 409(原指纹保持);
* 组3 重跑腿:rerun 用订阅当前确认值按当前绑定重新解析 —— 重确认之后
  重跑旧执行不触发指纹失配,配置修订重确认后重跑用的是新绑定版本;
* 组4 执行器契约运行时检查(平台侧):422 校验拒绝 failed 零业务 run、
  503 受理未启动 failed 记本轮失败、容量 409 同键退避重试后成功、
  ``reap_idle`` 对名下有未消费 run 的实例不回收(收口后才可回收)。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.exec_config import ExecConfig
from app.models.execution import Execution, ExecutionSnapshot
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir

from tests.helpers import (
    default_space_id,
    ensure_fk_users,
    make_draft,
    register_and_login,
    seed_service_runtime,
)
from tests.integration_3b import seed_executor_instance
from tests.test_upc_m3_dispatch_3b import (
    _STEPS,
    FakeHandle,
    _claim_job,
    _claim_manual,
    _materialize_passthrough,
    _no_workers,
    _plate_passthrough,
    _Resp,
    _use_handle,
)

# 带登录口的步骤(S8 布景同款):${auth.qa1.token} 让 prepare_exec 解析
# 出 ResolvedAuth → DTO accounts 非空(握手装载/版本复验的注入面)
_AUTH_STEPS = [{
    "kind": "step",
    "call": {"service": "s8-alias", "method": "GET", "path": "/x"},
    "request": {"kind": "request", "body": {
        "tok": "${auth.qa1.token}", "org": "${slot.qa1.orgNo}"}},
    "strategy": [],
}]


async def _uid_of(username: str) -> int:
    from app.models.user import User
    async with db_module.SessionLocal() as db:
        return (await db.execute(sa.select(User.id).where(
            User.username == username))).scalars().one()


async def _seed_case(monkeypatch, name: str, *, owner: int,
                     steps: list | None = None) -> tuple[int, int, int]:
    """库级种子(所有者参数化):场景 + 默认方案 + 模板 + 订阅(指纹经
    refresh 归一)。返回 (template_id, subscription_id, project_id)。"""
    from app.models.composer_run_scheme import ComposerRunScheme
    await seed_service_runtime("svc")
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, owner)
        proj_id = await default_space_id(s, owner)
        draft = make_draft(f"sc-{name}", steps=steps or _STEPS)
        s.add(ComposerScenario(
            scenario_id=f"sc-{name}", owner_id=owner, owner_name="seed",
            project_id=proj_id, payload=draft))
        await s.flush()
        scheme = ComposerRunScheme(
            scheme_id=f"rs-{name}", scenario_id=f"sc-{name}",
            project_id=proj_id, name="默认", is_default=True, payload={})
        s.add(scheme)
        await s.flush()
        s.add(IntegrationTask(
            name=f"task-{name}", owner_id=owner, project_id=proj_id,
            scenario_id=f"sc-{name}", trigger_cron="*/5 * * * *",
            result_policy="latest"))
        await s.flush()
        tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
            IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=owner, enabled=True,
            state="idle", next_run_at=datetime.now(UTC),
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
        return tpl_id, sub.id, proj_id


async def _seed_auth_case(monkeypatch, name: str, *,
                          owner: int) -> tuple[int, int, int, int]:
    """带账户引用的种子(S8 注册底座 + 默认绑定账户):预检两条目
    (步骤服务键 s8-alias 与引用键 qa1,同基座 fin-svc)都解析到持有人
    池内唯一默认账户 —— DTO accounts 非空、指纹 slot_bindings 含绑定
    id。返回 (tpl, sub, proj, account_id)。"""
    from tests.test_authz_m2b_q3_dataset_accounts import _binding
    from tests.test_authz_s8_project_credentials import _seed_registry_base
    await _seed_registry_base()
    acc_id = await _binding(owner=owner, alias="qa1", org="acct-a",
                            default=True)
    tpl, sub, proj = await _seed_case(
        monkeypatch, name, owner=owner, steps=_AUTH_STEPS)
    return tpl, sub, proj, acc_id


async def _bump_template_revision(tpl_id: int) -> None:
    """直推模板内容版本(0071 行级触发器同款效果:revision+1)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE integration_tasks SET revision = revision + 1,"
            " updated_at = now() WHERE id = :i"), {"i": tpl_id})
        await s.commit()


async def _bump_credential_version(account_id: int) -> None:
    """密码轮换同款:同账户行 credential_version+1(account_id 不变)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE auth_accounts SET credential_version ="
            " credential_version + 1 WHERE id = :i"), {"i": account_id})
        await s.commit()


async def _sub_of(sub_id: int) -> IntegrationSubscription:
    async with db_module.SessionLocal() as s:
        return await s.get(IntegrationSubscription, sub_id)


async def _ex_of(execution_id: int) -> Execution:
    async with db_module.SessionLocal() as s:
        return await s.get(Execution, execution_id)


async def _dto_of(execution_id: int) -> dict:
    async with db_module.SessionLocal() as s:
        snap = (await s.execute(sa.select(ExecutionSnapshot).where(
            ExecutionSnapshot.execution_id == execution_id))).scalar_one()
        return dict(snap.execution_context_snapshot)


async def _manual_advance(ex_id: int, job: dict, handle: FakeHandle) -> dict:
    """手工推进到已签发未接受(解析 → 冻结 → 签发;握手留给测试注入)。
    返回冻结 DTO(断言请求体/快照用)。"""
    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, ex_id)
        sub = await s.get(IntegrationSubscription, ex.subscription_id)
        tpl = await s.get(IntegrationTask, ex.template_id)
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        dto = await _idp.parse_execution_context(s, sub, tpl, scen)
        await _idp.freeze_execution(s, ex_id, job["attempts"], dto)
        out = await _idp.issue_on_instance(
            s, ex_id, job["attempts"], handle)
        await s.commit()
        assert out == _idp.IssueOutcome.ISSUED
    return dto


async def _summary_fp(client, h, tid: int) -> tuple[str, dict]:
    """订阅摘要:指纹 + confirmation DTO(重确认提交面同源)。"""
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    return s["fingerprint"], s["confirmation"]


async def _subscribe(client, h, tid: int, *, conf=None):
    """摘要 → subscribe(0071 单次提交 DTO 与指纹)。"""
    fp, confirmation = await _summary_fp(client, h, tid)
    return await client.post(
        f"/api/integration/tasks/{tid}/subscribe", headers=h,
        json={"confirmation": conf or confirmation,
              "expectedFingerprint": fp})


async def _preview_subscribe(client, h, tid: int, conf: dict):
    """preview 重取指纹 → subscribe(带确认输入变化的提交面)。"""
    pv = await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=h, json=conf)
    assert pv.status_code == 200, pv.text
    return await client.post(
        f"/api/integration/tasks/{tid}/subscribe", headers=h,
        json={"confirmation": conf,
              "expectedFingerprint": pv.json()["fingerprint"]})


async def _run202(client, h, tid: int) -> int:
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202, r.text
    return r.json()["executionId"]


async def _cancel(ex_id: int, *, source: str = "user") -> None:
    async with db_module.SessionLocal() as s:
        await _idp.request_execution_cancel(s, ex_id, source=source)
        await s.commit()


async def _last_epoch() -> int:
    from app.models.execution_runtime import ExecutorInstance
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecutorInstance).where(
            ExecutorInstance.instance_id == "integration-ch-0")
        )).scalar_one()
        return int(row.epoch)


def _ok_handle(epoch: int, **kw) -> FakeHandle:
    h = FakeHandle(**kw)
    h.epoch = epoch
    return h


# ══ 组1:凭证轮换中的派发 ════════════════════════════════════════

class TestCredentialRotation:

    async def test_revision_bump_before_parse_pauses(
            self, client, monkeypatch):
        """模板 revision 解析前推进:指纹失配 → 暂停 template_changed,
        本轮零派发(POST 零次)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_revpre", "pw123456")
        uid = await _uid_of("b2_revpre")
        tpl, sub_id, _ = await _seed_case(monkeypatch, "b2revpre", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        await _bump_template_revision(tpl)
        job = await _claim_job()
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "template_changed"
        assert handle.post_calls == []          # 零外呼

    async def test_revision_bump_after_freeze_keeps_frozen(
            self, client, monkeypatch):
        """模板 revision 冻结提交后推进:请求体与快照均保持冻结值
        (POST 指纹 = 冻结 DTO 指纹;source_revision 锚旧版本),执行照常
        成功。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_revpost", "pw123456")
        uid = await _uid_of("b2_revpost")
        tpl, sub_id, _ = await _seed_case(monkeypatch, "b2revpost", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        dto = await _manual_advance(ex_id, job, handle)
        rev_before = (await _ex_of(ex_id)).source_revision
        await _bump_template_revision(tpl)
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"               # 冻结值照常派发
        assert ex.source_revision == rev_before  # 版本锚保持冻结值
        assert handle.post_calls[0]["fingerprint"] == \
            _idp.request_fingerprint(dto)
        assert (await _dto_of(ex_id))["fingerprintSource"] \
            == dto["fingerprintSource"]

    async def test_rotation_before_post_seals_failed(
            self, client, monkeypatch):
        """DTO 后、秘密装载前轮换凭证:旧版本装载零行 → 握手零外呼,
        按键封口后按 ``credential_changed_during_dispatch`` 失败收口;
        订阅不停(回 idle、重算 due),下一次到期重新解析。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_rot1", "pw123456")
        uid = await _uid_of("b2_rot1")
        _tpl, sub_id, _, acc = await _seed_auth_case(
            monkeypatch, "b2rot1", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _manual_advance(ex_id, job, handle)
        await _bump_credential_version(acc)
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert "credential_changed_during_dispatch" in (sub.last_error or "")
        assert handle.post_calls == []           # 零外呼
        assert handle.seal_calls == [ex.launch_id]   # 先封口后写终态
        assert sub.state == "idle"               # 订阅不停
        assert sub.next_run_at is not None       # 下一次到期重新解析

    async def test_inlock_version_recheck_zero_post(
            self, client, monkeypatch):
        """装载之后、握手之前轮换:装载按旧版本命中(打桩绕开版本过
        滤),握手持锁在账户行 FOR SHARE 复验出版本失配 → 零外呼。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_rot2", "pw123456")
        uid = await _uid_of("b2_rot2")
        _tpl, sub_id, _, acc = await _seed_auth_case(
            monkeypatch, "b2rot2", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _manual_advance(ex_id, job, handle)
        # 装载按 id+版本命中是第一道闸;此处绕开它,单验锁内复验这道
        async def _stale_load(db, accounts):
            return [object()] * len(accounts or [])
        monkeypatch.setattr(_idp, "load_secrets", _stale_load)
        await _bump_credential_version(acc)
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert "credential_changed_during_dispatch" in (sub.last_error or "")
        assert handle.post_calls == []           # 复验失配 = 零发送
        assert handle.seal_calls == [ex.launch_id]

    async def test_password_rotation_fingerprint_stable(
            self, client, monkeypatch):
        """仅密码轮换(account_id 不变、credential_version+1):同意指纹
        不变、不要求重新确认(摘要指纹同值)。"""
        _plate_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_pwr", "pw123456")
        uid = await _uid_of("b2_pwr")
        tpl, sub_id, _, acc = await _seed_auth_case(
            monkeypatch, "b2pwr", owner=uid)
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 200, r.text
        fp0 = (await _sub_of(sub_id)).consent_fingerprint
        await _bump_credential_version(acc)
        fp1, _conf = await _summary_fp(client, h, tpl)
        assert fp1 == fp0, "密码轮换不得翻转同意指纹"

    async def test_account_rebuild_flips_fingerprint_pauses(
            self, client, monkeypatch):
        """账户删除重建(同名、新 account_id):取用绑定 id 变化 → 指纹
        翻转,派发闸按 template_changed 暂停并要求重新确认(零外呼)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_reb", "pw123456")
        uid = await _uid_of("b2_reb")
        tpl, sub_id, _, acc = await _seed_auth_case(
            monkeypatch, "b2reb", owner=uid)
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 200, r.text
        fp0 = (await _sub_of(sub_id)).consent_fingerprint
        async with db_module.SessionLocal() as s:
            await s.execute(sa.text(
                "DELETE FROM auth_accounts WHERE id = :i"), {"i": acc})
            await s.commit()
        from tests.test_authz_m2b_q3_dataset_accounts import _binding
        await _binding(owner=uid, alias="qa1", org="acct-a")  # 同名重建
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        await _idp.run_integration_job(await _claim_job())
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "template_changed"   # 指纹翻转 → 重确认
        assert sub.consent_fingerprint == fp0            # 原指纹保持
        assert handle.post_calls == []                   # 零外呼


# ══ 组2:收口信号(resume_requested / reconfirmed_pending)════════

class TestCloseoutSignals:

    async def _paused_open_case(self, monkeypatch, client, name,
                                *, reason="missing_credential"):
        """名下在飞执行 + 执行中段落下的暂停写面(claim 先行 idle→running,
        暂停在其后写入并置取消位 —— 计划口径:待对账执行遇暂停只置取消
        位,订阅暂停、清 due、保留 running_since)。返回
        (h, tpl, sub_id, ex_id, job, handle)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, name, "pw123456")
        uid = await _uid_of(name)
        tpl, sub_id, _ = await _seed_case(monkeypatch, name, owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                state="paused", paused_reason=reason, next_run_at=None))
            await s.commit()
        await _cancel(ex_id)   # 暂停写面的取消位(在飞执行待对账收口)
        job = await _claim_job()
        return h, tpl, sub_id, ex_id, job, handle

    async def test_revive_during_open_execution_sets_signal(
            self, client, monkeypatch):
        """复活钩子对名下有非终态执行的暂停订阅只置 resume_requested
        (暂停原因、空 due 不动);收口消费信号后才恢复 idle 并重算 due。"""
        _h, _tpl, sub_id, ex_id, job, _handle = await self._paused_open_case(
            monkeypatch, client, "b2_sig1")
        await _ir.revive_paused_instances(user_id=await _uid_of("b2_sig1"))
        sub = await _sub_of(sub_id)
        assert sub.resume_requested is True
        assert sub.state == "paused"
        assert sub.paused_reason == "missing_credential"
        assert sub.next_run_at is None
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "canceled"        # 取消位收口(暂停写面语义)
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"            # 信号消费 → 恢复调度
        assert sub.resume_requested is False
        assert sub.next_run_at is not None

    async def test_revive_signal_voided_by_failure_closeout(
            self, client, monkeypatch):
        """信号作废腿:本次收口新增失败类暂停原因(直接经终态事务收口
        auth_failed)的,resume_requested 清除但不恢复 —— 用户处理原因
        后再恢复。"""
        _h, _tpl, sub_id, ex_id, job, _handle = await self._paused_open_case(
            monkeypatch, client, "b2_sig2")
        await _ir.revive_paused_instances(user_id=await _uid_of("b2_sig2"))
        assert (await _sub_of(sub_id)).resume_requested is True
        # 本次收口自带失败类暂停原因(auth_failed)→ ③ 信号作废
        await _idp.finalize_execution(
            db_module.SessionLocal, ex_id, attempts=job["attempts"],
            run_status="auth", error="凭证解析失败: x",
            pause_reason="auth_failed")
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        sub = await _sub_of(sub_id)
        assert sub.resume_requested is False   # 信号已消费(作废)
        assert sub.state == "paused"           # 新增失败类暂停,不恢复
        assert sub.paused_reason == "auth_failed"
        assert sub.next_run_at is None

    async def test_manual_resume_rejected_with_open_execution(
            self, client, monkeypatch):
        """暂停中的订阅可手动启动,名下有非终态 Execution 时恢复被拒;
        收口后同一入口放行(manual 暂停属「启动」放行家族)。"""
        h, tpl, sub_id, _ex_id, job, _handle = await self._paused_open_case(
            monkeypatch, client, "b2_sig3", reason="manual")
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/resume", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == \
            "subscription_has_open_execution"
        assert (await _sub_of(sub_id)).state == "paused"
        await _idp.run_integration_job(job)     # 收口(取消位 → canceled)
        r = await client.post(
            f"/api/integration/tasks/{tpl}/subscription/resume", headers=h)
        assert r.status_code == 200, r.text
        assert (await _sub_of(sub_id)).state == "idle"

    async def test_reconfirm_during_open_execution_writes_facts(
            self, client, monkeypatch):
        """名下有非终态 Execution 时的重确认:整组写入同意事实并置
        reconfirmed_pending,state 与 due 不动;收口按当前内容重算一致
        → 确认值与指纹保持、清信号、恢复 idle。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_sig4", "pw123456")
        uid = await _uid_of("b2_sig4")
        tpl, sub_id, _ = await _seed_case(monkeypatch, "b2sig4", owner=uid)
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 200, r.text
        consented_before = (await _sub_of(sub_id)).consented_at
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _run202(client, h, tpl)
        job = await _claim_job()
        due_before = (await _sub_of(sub_id)).next_run_at
        r = await _subscribe(client, h, tpl)   # 在飞期间重确认
        assert r.status_code == 200, r.text
        sub = await _sub_of(sub_id)
        assert sub.state == "running"          # 调度字段不动
        assert sub.next_run_at == due_before   # due 不动(不立即排期)
        assert sub.reconfirmed_pending is True
        assert sub.consented_at != consented_before   # 同意事实整组照写
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        sub = await _sub_of(sub_id)
        assert sub.state == "idle"             # ②一致 → 保持并恢复
        assert sub.reconfirmed_pending is False

    async def test_reconfirm_signal_mismatch_pauses(
            self, client, monkeypatch):
        """②失配腿:重确认之后内容又变 → 收口按当前内容重算比较失配,
        按 template_changed 暂停并清信号(确认值已落库,须再确认)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_sig5", "pw123456")
        uid = await _uid_of("b2_sig5")
        tpl, sub_id, _ = await _seed_case(monkeypatch, "b2sig5", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        # 手工推进到已签发(解析闸已过),再置信号 + 推进模板版本:
        # 收口 ② 用当前内容重算 → 与订阅行指纹失配
        await _manual_advance(ex_id, job, handle)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                reconfirmed_pending=True))
            await s.commit()
        await _bump_template_revision(tpl)
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"             # 执行本身按冻结值成功
        sub = await _sub_of(sub_id)
        assert sub.state == "paused"
        assert sub.paused_reason == "template_changed"
        assert sub.reconfirmed_pending is False
        assert sub.next_run_at is None

    async def test_reconfirm_signal_recompute_failure_pauses_honestly(
            self, client, monkeypatch):
        """②重算失败腿(第十二份评审 P2-01 点名的指纹重算路径):收口重算
        指纹时模板环境查询出一次故障 —— 这条路径本就 fail-closed(算不出
        来不恢复),但此前故障被降级成「无环境」硬算,失配之后说成「内容
        又变了」,指认用户改了东西。现在不降级:按「指纹没有算出来」暂停
        template_changed,文案不指认内容变化;执行本身按冻结值成功。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        await register_and_login(client, "b2_sig7", "pw123456")
        uid = await _uid_of("b2_sig7")
        _tpl, sub_id, _ = await _seed_case(monkeypatch, "b2sig7", owner=uid)
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _claim_manual(sub_id)
        job = await _claim_job()
        await _manual_advance(ex_id, job, handle)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                reconfirmed_pending=True))
            await s.commit()
        calls = {"n": 0}

        async def _flaky(*a, **kw):
            calls["n"] += 1
            raise RuntimeError("db down once")

        monkeypatch.setattr(_ir, "_template_env", _flaky)   # 只影响收口重算
        await _idp.run_integration_job(job)
        ex = await _ex_of(ex_id)
        assert ex.status == "done"             # 执行本身按冻结值成功
        sub = await _sub_of(sub_id)
        assert (sub.state, sub.paused_reason) == ("paused", "template_changed")
        assert sub.reconfirmed_pending is False
        assert sub.next_run_at is None
        assert "没有算出来" in (sub.last_error or ""), sub.last_error
        assert "又变了" not in (sub.last_error or ""), sub.last_error
        assert calls["n"] == 1                 # 只有收口重算那一次

    async def test_stale_running_reconfirm_409(self, client, monkeypatch):
        """无在飞执行的 running(认领并发竞争腿,直推残留态):重确认
        409 subscription_running,原指纹保持。"""
        _plate_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_sig6", "pw123456")
        uid = await _uid_of("b2_sig6")
        tpl, sub_id, _ = await _seed_case(monkeypatch, "b2sig6", owner=uid)
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 200, r.text
        fp_before = (await _sub_of(sub_id)).consent_fingerprint
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(IntegrationSubscription).where(
                IntegrationSubscription.id == sub_id).values(
                state="running", next_run_at=None))
            await s.commit()
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "subscription_running"
        sub = await _sub_of(sub_id)
        assert sub.consent_fingerprint == fp_before   # 原指纹保持
        assert sub.reconfirmed_pending is False


# ══ 组3:重跑腿当前绑定复核 ══════════════════════════════════════

class TestRerunCurrentBindings:

    async def test_rerun_after_reconfirm_uses_current_consent(
            self, client, monkeypatch):
        """重新确认之后重跑旧执行:按订阅当前确认值解析,不触发指纹
        失配(E2 的确认面 = 新确认值)。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_rr1", "pw123456")
        uid = await _uid_of("b2_rr1")
        tpl, _sub_id, _ = await _seed_case(monkeypatch, "b2rr1", owner=uid)
        r = await _subscribe(client, h, tpl)
        assert r.status_code == 200, r.text
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        e1 = await _run202(client, h, tpl)
        await _idp.run_integration_job(await _claim_job())
        assert (await _ex_of(e1)).status == "done"
        # 改 cron → 重确认(新确认值落订阅行)
        _fp, conf = await _summary_fp(client, h, tpl)
        r = await _preview_subscribe(
            client, h, tpl, {**conf, "triggerCron": "*/7 * * * *"})
        assert r.status_code == 200, r.text
        # 重跑 E1:按当前确认值解析,202 → 成功(零指纹失配)
        r = await client.post(f"/api/executions/{e1}/rerun", headers=h)
        assert r.status_code == 202, r.text
        e2 = r.json()["executionId"]
        await _idp.run_integration_job(await _claim_job())
        assert (await _ex_of(e2)).status == "done"
        dto = await _dto_of(e2)
        assert dto["confirmation"]["triggerCron"] == "*/7 * * * *"

    async def test_rerun_after_config_revision_uses_new_binding(
            self, client, monkeypatch):
        """改绑(配置修订)之后重跑旧执行:按当前绑定重新解析 —— E2
        冻结的 execConfig.revision 是修订后的新版本。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, "b2_rr2", "pw123456")
        uid = await _uid_of("b2_rr2")
        tpl, _sub_id, _ = await _seed_case(monkeypatch, "b2rr2", owner=uid)
        async with db_module.SessionLocal() as s:
            cfg = ExecConfig(principal_id=uid, name="b2-cfg",
                             payload={"systems": []})
            s.add(cfg)
            await s.flush()
            cfg_id = cfg.id
            await s.commit()
        # 绑定确认(摘要 → preview 带绑定 → subscribe)
        _fp, conf = await _summary_fp(client, h, tpl)
        r = await _preview_subscribe(
            client, h, tpl, {**conf, "execConfigId": cfg_id})
        assert r.status_code == 200, r.text
        epoch = await seed_executor_instance()
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        e1 = await _run202(client, h, tpl)
        await _idp.run_integration_job(await _claim_job())
        assert (await _ex_of(e1)).status == "done"
        rev1 = (await _dto_of(e1))["execConfig"]["revision"]
        # 配置内容修订(触发器推进 revision)
        async with db_module.SessionLocal() as s:
            await s.execute(sa.text(
                "UPDATE exec_configs SET payload = CAST(:p AS jsonb)"
                " WHERE id = :i"),
                {"p": '{"systems":[],"touched":1}', "i": cfg_id})
            await s.commit()
        # 修订使指纹失配 → 重确认(同意新版本)后重跑
        _fp2, conf2 = await _summary_fp(client, h, tpl)
        r = await _preview_subscribe(client, h, tpl, conf2)
        assert r.status_code == 200, r.text
        r = await client.post(f"/api/executions/{e1}/rerun", headers=h)
        assert r.status_code == 202, r.text
        e2 = r.json()["executionId"]
        await _idp.run_integration_job(await _claim_job())
        assert (await _ex_of(e2)).status == "done"
        dto = await _dto_of(e2)
        assert dto["execConfig"]["revision"] == rev1 + 1   # 新绑定版本
        assert dto["execConfig"]["id"] == cfg_id


# ══ 组4:执行器契约运行时检查(平台侧)══════════════════════════

class TestExecutorContractRuntime:

    async def _ok_case(self, monkeypatch, client, name):
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        h = await register_and_login(client, name, "pw123456")
        uid = await _uid_of(name)
        tpl, sub_id, _ = await _seed_case(monkeypatch, name, owner=uid)
        epoch = await seed_executor_instance()
        return h, tpl, sub_id, epoch

    async def test_handshake_422_invalid_fails_zero_run(
            self, client, monkeypatch):
        """422 校验失败:Execution failed 且零业务 run,订阅记本轮失败
        (fail_streak 递增,未到暂停阈值保持 idle)。"""
        h, tpl, sub_id, epoch = await self._ok_case(
            monkeypatch, client, "b2_c422")
        handle = FakeHandle(
            post=lambda body: _Resp(422, {"detail": "target invalid"}))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _run202(client, h, tpl)
        await _idp.run_integration_job(await _claim_job())
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert handle.post_calls, "握手已发出"
        sub = await _sub_of(sub_id)
        assert sub.fail_streak == 1
        assert sub.state == "idle"

    async def test_handshake_503_fails_records_round(
            self, client, monkeypatch):
        """503(受理后未能启动 run):failed 收口、订阅记本轮失败,
        不重试(POST 恰一次)。"""
        h, tpl, sub_id, epoch = await self._ok_case(
            monkeypatch, client, "b2_c503")
        handle = FakeHandle(post=lambda body: _Resp(503))
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _run202(client, h, tpl)
        await _idp.run_integration_job(await _claim_job())
        ex = await _ex_of(ex_id)
        assert ex.status == "failed"
        assert len(handle.post_calls) == 1     # 不重试
        sub = await _sub_of(sub_id)
        assert sub.fail_streak == 1
        assert sub.state == "idle"

    async def test_capacity_409_retries_same_key_then_succeeds(
            self, client, monkeypatch):
        """容量占用(409 one_run_at_a_time):回滚释放槽位、同键退避重试
        —— 重发 POST 携带同一 executionId 与指纹,至多一个业务 run。"""
        h, tpl, _sub_id, epoch = await self._ok_case(
            monkeypatch, client, "b2_ccap")
        calls = {"n": 0}

        def _post(body):
            calls["n"] += 1
            if calls["n"] == 1:
                return _Resp(409, {"detail": {"code": "one_run_at_a_time"}})
            return _Resp(200, {"runId": "rk-cap"})
        handle = FakeHandle(post=_post)
        handle.epoch = epoch
        _use_handle(monkeypatch, handle)
        ex_id = await _run202(client, h, tpl)
        await _idp.run_integration_job(await _claim_job())
        ex = await _ex_of(ex_id)
        assert ex.status == "done"
        assert calls["n"] == 2                 # 同键重试恰一次
        first, second = handle.post_calls
        assert first["executionId"] == second["executionId"] == ex.launch_id
        assert first["fingerprint"] == second["fingerprint"]
        assert ex.executor_run_id == "rk-cap"  # 至多一个业务 run

    async def test_reap_idle_spares_instance_with_open_run(
            self, client, monkeypatch):
        """worker 死亡后槽位空闲超时,但实例名下还有未消费 run(非终态
        执行)→ ``reap_idle`` 不回收该会话;执行收口后才可回收。"""
        h, tpl, _sub_id, epoch = await self._ok_case(
            monkeypatch, client, "b2_reap")
        handle = _ok_handle(epoch)
        _use_handle(monkeypatch, handle)
        ex_id = await _run202(client, h, tpl)
        job = await _claim_job()
        # 手工推进到已签发(launch_id 已写;槽位视角 = 实例有未消费 run)
        await _manual_advance(ex_id, job, handle)

        from app.models.execution_runtime import ExecutorInstance
        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa.select(ExecutorInstance).where(
                ExecutorInstance.instance_id == "integration-ch-0")
            )).scalar_one()

        class _Sess:
            closed = False

            async def close(self):
                self.closed = True
        fake = _Sess()
        pool = _ir.IntegrationChannels(size=1)
        slot = pool.slots[0]
        slot.session = fake
        slot.instance_row_id = row.id
        slot.busy = False
        slot.last_used = datetime.now(UTC) - timedelta(
            seconds=_ir.CHANNEL_IDLE_SECONDS + 120)
        n = await pool.reap_idle()
        assert n == 0 and fake.closed is False   # 有未消费 run:不回收
        await _idp.run_integration_job(job)      # 收口(消费完毕)
        n = await pool.reap_idle()
        assert n == 1 and fake.closed is True    # 收口后照常回收
