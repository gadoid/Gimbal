"""清理包 s13 · 活路径前置闸(认领 → 解析 → 收口)。

集成执行的运行前闸全部在 ``app/services/integration_dispatch.py`` 的
``parse_execution_context``(旧直驱管线已退役,其前置闸整体移植于此):
调度 / 手动触发 / 启动恢复都只走「认领 → 解析 → 失败按原因收口」这
一条路。
本文件是其中六道闸在活路径上的对号用例 —— ``token_revoked`` /
``token_invalidated`` / ``token_holder_invalid`` / ``token_expired`` /
``resource_not_allowed`` / ``public_template``(暂停原因常量见
``app.services.access_token.PAUSE_*``;public_template 是成员 / 可见性闸的
公共分支)。此前它们只有直调旧实现的断言。

驱动口径(与 test_upc_m3_dispatch_3b / boundary_3b2 同一套参照辅助):

* 认领:``claim_scheduled``(到期 idle 订阅)或 ``claim_manual``(路由层闸
  之后的同一步,暂停中的订阅同样可启动);
* worker 认领任务后同步驱动任务体 ``run_integration_job`` —— 闸在解析段
  ``_parse_or_finalize`` 命中:ParseFailure → ``finalize_execution`` 同一
  事务写 Execution failed + 订阅暂停,签发 / 握手段从不触达;
* 零派发:取槽(``_acquire_executor``)与 POST /runs 两个观测面都为零。
  闸用例与正控用例(同种子不触发任何闸 → 真的走到握手)用同一套透传桩,
  闸一旦失效 POST 就会真的发生,零派发断言不是空转。

本文件同时是旧直调用例迁移的共享驱动面:只依赖本清理包之外、且不反向
依赖被迁移文件的参照辅助(helpers / inbound_fixtures / integration_3b /
dispatch_3b / boundary_3b2);被迁移的文件 import 本文件,不构成循环。
种子因此在本文件内自包含(与 boundary_3b3 停用 / 吊销族的底座同形)。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import ActivityEvent, Notification
from app.models.access_token import AccessToken, AccessTokenScope
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.execution import Execution, ExecutionJob
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import access_token as at_svc
from app.services import execution_queue as _eq
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir
from app.services.zone import public_project_id

from tests.helpers import (
    default_space_id,
    make_draft,
    mk_normal_project,
    register_and_login,
    seed_service_runtime,
)
from tests.inbound_fixtures import publish_scenario, seed_platform_user
from tests.integration_3b import seed_executor_instance
from tests.test_upc_m3_boundary_3b2 import _ex_of, _sub_of, _uid_of
from tests.test_upc_m3_dispatch_3b import (
    _STEPS,
    FakeHandle,
    _claim_manual,
    _materialize_passthrough,
    _no_workers,
    _plate_passthrough,
)

#: 成员 / 可见性闸公共分支的暂停原因(解析段内是字面量、无常量;同值,
#: 漂移即红)
PAUSE_PUBLIC_TEMPLATE = "public_template"

#: 步骤别名(dispatch_3b ``_STEPS`` 调用的服务键;令牌范围 / 预检都按它算)
_ALIAS = "svc"


# ══ 共享驱动面(被迁移文件复用)═════════════════════════════════════

class DispatchProbe(NamedTuple):
    """零派发观测面(按 execution 记录)。"""
    handle: FakeHandle
    acquired: list[int]                 # 取槽时的 execution_id
    posted: list[tuple[int, dict]]      # (execution_id, POST /runs 载荷)


async def arm_zero_dispatch(monkeypatch) -> DispatchProbe:
    """装零派发观测面:登记假执行器实例,返回观测记录。

    取槽 ``_acquire_executor`` 是解析 / 冻结之后的第一步派发动作,前置闸
    命中时它一次都不该被调;POST /runs 是真正的外呼。plate convert /
    物化恒打桩成透传(与正控同款),让「闸没拦住」必然表现为一次 POST。
    同时关掉队列 worker —— 测试同步驱动任务体。"""
    epoch = await seed_executor_instance()
    handle = FakeHandle(epoch=epoch)
    probe = DispatchProbe(handle, acquired=[], posted=[])
    _no_workers(monkeypatch)
    _plate_passthrough(monkeypatch)
    _materialize_passthrough(monkeypatch)

    current: dict = {"ex": None}
    real_post = handle.post_run

    async def _post(body: dict, *, timeout: float = 30.0):
        probe.posted.append((current["ex"], body))
        return await real_post(body, timeout=timeout)

    async def _acquire(execution_id: int) -> FakeHandle:
        current["ex"] = execution_id
        probe.acquired.append(execution_id)
        return handle

    monkeypatch.setattr(handle, "post_run", _post)
    monkeypatch.setattr(_idp, "_acquire_executor", _acquire)
    return probe


def assert_zero_dispatch(probe: DispatchProbe, ex_id: int | None = None) -> None:
    """零派发:既没取槽(没进签发段),也没向执行器发 POST /runs。

    ``ex_id`` 给定时只看该执行 —— 调度认领一拍会带入多条到期订阅的
    任务(模板属主的自有实例等),它们与目标闸无关;缺省看全部。"""
    acquired, posted = probe.acquired, [e for e, _ in probe.posted]
    if ex_id is not None:
        acquired = [e for e in acquired if e == ex_id]
        posted = [e for e in posted if e == ex_id]
    assert acquired == [], f"前置闸未拦住:已取槽进入签发段 {acquired}"
    assert posted == [], f"前置闸未拦住:已向执行器发出 POST /runs {posted}"


async def claim_scheduled() -> list[tuple[int, int]]:
    """调度认领一拍(scheduler_tick 持锁段里的同一步;独立会话)。"""
    async with db_module.SessionLocal() as s:
        return await _idp.claim_scheduled(s)


async def claim_next_job() -> dict | None:
    """worker 认领下一个 integration 任务(attempts +1、租约起点;队列空
    返回 None)。直接驱动收口事务(finalize_execution)的用例先经这里拿到
    attempts —— 围栏放行、任务行随终态同事务置终态,不留陈旧的任务行。"""
    async with db_module.SessionLocal() as s:
        job = await _eq.claim_next(s, (_eq.INTEGRATION_KIND,))
        await s.commit()
    return job


async def drive_live(sub_id: int, *, scheduled: bool = False) -> tuple[int, dict]:
    """活路径驱动:真实认领 → worker 认领任务 → 同步驱动任务体。

    ``scheduled=True`` 走调度认领(到期 idle 订阅);缺省走手动认领(路由层
    可见性 / 预检闸之后的同一步 —— 绕过 HTTP 面的漏网路径用它)。调度
    认领一拍可能认领多条到期订阅(同模板属主的自有实例也是到期 idle):
    像 worker 池那样把本拍入队的任务逐个驱动到收口,不留尾巴。返回目标
    订阅的 (execution_id, job)。"""
    if scheduled:
        hits = [ex for sid, ex in await claim_scheduled() if sid == sub_id]
        assert len(hits) == 1, f"订阅 {sub_id} 未被调度认领"
        ex_id = hits[0]
    else:
        ex_id = await _claim_manual(sub_id)
    target: dict | None = None
    drained = False
    # 上限只防病态回队把测试挂死(正常每个任务体一轮即收口)
    for _ in range(50):
        job = await claim_next_job()
        if job is None:
            drained = True
            break
        if job["execution_id"] == ex_id:
            target = job
        await _idp.run_integration_job(job)
    assert drained, "integration 队列 50 轮仍未排空(任务体反复回队)"
    assert target is not None, f"执行 {ex_id} 的任务不在队列里"
    return ex_id, target


async def execution_ids_of(sub_id: int) -> list[int]:
    """订阅名下全部 Execution id(认领闸类断言:一条都不该建)。"""
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(Execution.id).where(
            Execution.subscription_id == sub_id))).scalars().all())


async def assert_gate_paused(
    ex_id: int, sub_id: int, *, reason: str,
) -> IntegrationSubscription:
    """前置闸收口的三面不变量:订阅 paused + 确切原因、租约清空;执行
    failed 且从未签发;任务行终态。返回订阅行(供 last_error 细断言)。"""
    sub = await _sub_of(sub_id)
    assert sub.state == "paused"
    assert sub.paused_reason == reason
    assert sub.running_since is None
    ex = await _ex_of(ex_id)
    assert ex.status == "failed"           # 解析段按原因收口:首发前 failed
    assert ex.launch_id is None            # 从未签发
    async with db_module.SessionLocal() as s:
        status = (await s.execute(sa.select(ExecutionJob.status).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()
    assert status == "done"
    return sub


async def paused_timeline_of(user_id: int, tpl_id: int) -> list:
    """时间线 ``integration.paused`` 的原因序列(收口后的独立会话落库)。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(sa.select(ActivityEvent).where(
            ActivityEvent.actor_id == user_id,
            ActivityEvent.kind == "integration.paused",
            ActivityEvent.resource_id == str(tpl_id)))).scalars().all()
        return [r.detail.get("reason") for r in rows]


async def notes_of(user_id: int) -> list[tuple[str, str]]:
    """用户名下的集成通知 (title, body)。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(sa.select(Notification).where(
            Notification.user_id == user_id,
            Notification.type == "integration"))).scalars().all()
        return [(n.title or "", n.body or "") for n in rows]


async def assert_gate_notified(
    holder: int, tpl_id: int, *, reason: str, title: str,
) -> None:
    """收口后持有人侧:时间线一条(原因确切)+ 通知一条(标题关键字)。"""
    assert await paused_timeline_of(holder, tpl_id) == [reason]
    notes = await notes_of(holder)
    assert len(notes) == 1, notes
    assert title in notes[0][0], notes


# ══ 种子(自包含:不依赖被迁移文件)══════════════════════════════════

async def register_step_identity(owner: int) -> int:
    """步骤别名 ``svc`` 登记为身份条目,并在持有人名下放唯一默认账户
    (令牌路径的预检要求:引用别名 ∈ 令牌范围且条目已装载;地址由
    ``seed_service_runtime("svc")`` 的部署行提供)。返回账户 id。"""
    from app.core.security import fernet_encrypt
    from app.models import AuthAccount, Environment, Service, ServiceIdentity

    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()
        have_svc = (await s.execute(sa.select(Service.id).where(
            Service.name == _ALIAS))).scalar_one_or_none()
        if have_svc is None:
            s.add(Service(name=_ALIAS, system=_ALIAS, kind="plate"))
        have_ident = (await s.execute(sa.select(ServiceIdentity.id).where(
            ServiceIdentity.alias_name == _ALIAS))).scalar_one_or_none()
        if have_ident is None:
            s.add(ServiceIdentity(
                alias_name=_ALIAS, base_service=_ALIAS, env_id=env,
                ref_mode="username", ref_username=_ALIAS))
        acc = AuthAccount(
            owner_id=owner, system=_ALIAS, env_id=env, username=_ALIAS,
            password_enc=fernet_encrypt("p"),
            account_fields={"orgNo": "acct-s13"}, is_default=True)
        s.add(acc)
        await s.commit()
        return acc.id


async def seed_case(name: str, *, owner: int) -> tuple[int, int]:
    """库级种子:场景(默认方案)+ 模板 + 属主订阅(指纹经 refresh 归一;
    与 boundary_3b3 ``_seed_p`` 同形)。订阅是到期 idle。
    返回 (template_id, subscription_id)。"""
    sid = f"sc-{name}"
    await seed_service_runtime(_ALIAS)
    async with db_module.SessionLocal() as s:
        pid = await default_space_id(s, owner)
        s.add(ComposerScenario(
            scenario_id=sid, owner_id=owner, owner_name="seed",
            project_id=pid, payload=make_draft(sid, steps=_STEPS)))
        await s.flush()        # 方案行对场景有 FK,先落场景
        scheme = ComposerRunScheme(
            scheme_id=f"rs-{name}", scenario_id=sid, project_id=pid,
            name="默认", is_default=True, payload={})
        s.add(scheme)
        tpl = IntegrationTask(
            name=f"task-{name}", owner_id=owner, project_id=pid,
            scenario_id=sid, trigger_cron="*/5 * * * *",
            result_policy="latest")
        s.add(tpl)
        await s.flush()
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=owner, enabled=True, state="idle",
            next_run_at=datetime.now(UTC), scheme_choice="default",
            scheme_uid=str(scheme.scheme_uid), consent_fingerprint="")
        s.add(sub)
        await s.commit()
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        tpl = await s.get(IntegrationTask, tpl.id)
        await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        await s.commit()
        return tpl.id, sub.id


async def bind_personal_token(
    client, h: dict, tpl_id: int, *, owner: int,
) -> int:
    """API 签发范围覆盖步骤别名的个人令牌 → 模板绑定该令牌并重算同意
    指纹(与重确认同款,否则解析按指纹失配暂停)。返回令牌 id。"""
    acc_id = await register_step_identity(owner)
    r = await client.post("/api/access-tokens", headers=h, json={
        "kind": "personal", "name": f"tk-{tpl_id}", "ttlDays": 30,
        "scope": {"aliases": [_ALIAS], "authIds": [acc_id]}})
    assert r.status_code == 201, r.text
    tok_id = int(r.json()["id"])
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE integration_tasks SET token_id = :t WHERE id = :i"),
            {"t": tok_id, "i": tpl_id})
        tpl = await s.get(IntegrationTask, tpl_id)
        sub = (await s.execute(sa.select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl_id))).scalar_one()
        scen = (await s.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
        await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        await s.commit()
    return tok_id


class BoundCase(NamedTuple):
    """个人令牌注册方种子:模板 / 订阅 / 令牌 / 属主(= 持有人)。"""
    tpl: int
    sub: int
    token: int
    holder: int


async def seed_bound_case(client, name: str) -> BoundCase:
    """个人令牌注册方的活路径种子。

    场景(默认方案)+ 模板 + 属主订阅(指纹经 refresh 归一)→ API 签发范围
    覆盖步骤别名 ``svc`` 的个人令牌 → 模板绑定该令牌并重算指纹。与
    boundary_3b3 停用 / 吊销族同一底座(已知可走到握手:见正控用例);
    订阅是到期 idle —— 调度认领的入口形态。"""
    uname = f"s13_{name}"
    h = await register_and_login(client, uname, "pw123456")
    uid = await _uid_of(uname)
    tpl_id, sub_id = await seed_case(name, owner=uid)
    tok_id = await bind_personal_token(client, h, tpl_id, owner=uid)
    return BoundCase(tpl_id, sub_id, tok_id, uid)


class ProjectTokenCase(NamedTuple):
    """项目令牌注册方种子:模板 / 订阅 / 令牌 / 负责人 / 项目。"""
    tpl: int
    sub: int
    token: int
    holder: int
    project: int


async def seed_project_token_case(client, name: str) -> ProjectTokenCase:
    """项目令牌注册方(M2b Q2):普通项目 + 项目内场景 + 项目令牌(API 签发,
    范围含步骤别名 —— 签发面要求别名是已登记条目)→ 令牌注册的模板(API;
    创建面自动播种注册方订阅 = 负责人本人)。订阅随创建即为到期 idle。
    项目配两名管理员:负责人的降级触发条件才不撞库层不变量「活跃普通
    项目须至少一名有效管理员」。"""
    a = f"s13_{name}_a"
    b = f"s13_{name}_b"
    h_a = await register_and_login(client, a, "pw123456")
    await register_and_login(client, b, "pw123456")
    uid_a = await _uid_of(a)
    pid = await mk_normal_project(f"np-s13-{name}", {a: "admin", b: "admin"})
    sid = f"sc-{name}"
    await seed_service_runtime(_ALIAS)
    await register_step_identity(uid_a)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_a,
                          json=make_draft(sid, steps=_STEPS))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h_a, json={
        "name": f"tk-{name}", "scope": {"aliases": [_ALIAS], "authIds": []}})
    assert r.status_code == 201, r.text
    tok_id = int(r.json()["id"])
    r = await client.post("/api/integration/tasks", headers={
        "Authorization": f"Bearer {r.json()['token']}"}, json={
        "name": f"task-{name}", "scenarioId": sid,
        "triggerCron": "*/5 * * * *"})
    assert r.status_code == 201, r.text
    tpl_id = r.json()["id"]
    async with db_module.SessionLocal() as s:
        sub_id = (await s.execute(sa.select(IntegrationSubscription.id).where(
            IntegrationSubscription.template_id == tpl_id))).scalar_one()
    return ProjectTokenCase(tpl_id, sub_id, tok_id, uid_a, pid)


class PublicCase(NamedTuple):
    """公共模板种子:模板 / 订阅 / 持有人。"""
    tpl: int
    sub: int
    holder: int


async def seed_public_template_case(
    client, name: str, *, holder_kind: str,
) -> PublicCase:
    """公共项目里的模板 + 直插的 legacy 订阅行(AC-50 起公共模板无订阅面;
    raw + 非空指纹,越过方案 UID / 同意闸,让公共分支正面对决)。

    ``holder_kind``:``subscriber`` = 非属主;``owner`` = 模板属主(平台系统
    账号)自己的存量实例 —— AC-50 终裁:属主与非属主都禁止直接调度。"""
    owner_h = await register_and_login(client, f"s13_{name}_o", "pw123456")
    await register_and_login(client, f"s13_{name}_s", "pw123456")
    sid = f"sc-{name}"
    r = await client.post("/api/scenarios", headers=owner_h, json=make_draft(
        sid, steps=_STEPS, plate={"fin": "1.0#1"}))
    assert r.status_code in (200, 201), r.text
    public_sid = await publish_scenario(sid)
    plat_uid = await seed_platform_user()
    holder = (plat_uid if holder_kind == "owner"
              else await _uid_of(f"s13_{name}_s"))
    async with db_module.SessionLocal() as s:
        tpl = IntegrationTask(
            name=f"task-{name}", owner_id=plat_uid,
            project_id=await public_project_id(s), is_platform_template=True,
            scenario_id=public_sid, target_system="fin",
            trigger_cron="*/5 * * * *", result_policy="latest",
            card_template="status")
        s.add(tpl)
        await s.flush()
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=holder, scheme_choice="raw",
            consent_fingerprint="legacy-fp", state="idle", enabled=True,
            next_run_at=datetime.now(UTC))
        s.add(sub)
        await s.commit()
        return PublicCase(tpl.id, sub.id, holder)


async def mutate_token(tok_id: int, **values) -> None:
    """直写令牌状态(吊销 / 失效 / 到期的触发条件;不经写面 —— 写面会先
    行暂停订阅,这里要的是解析段复核闸正面对决)。"""
    async with db_module.SessionLocal() as s:
        tok = await s.get(AccessToken, tok_id)
        for k, v in values.items():
            setattr(tok, k, v)
        await s.commit()


async def set_member_role(pid: int, user_id: int, role: str) -> None:
    """直写项目成员角色(负责人降级的触发条件;绕过成员管理面的联动)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE project_members SET role = :r"
            " WHERE project_id = :p AND user_id = :u"),
            {"r": role, "p": pid, "u": user_id})
        await s.commit()


async def set_active(user_id: int, active: bool) -> None:
    """直写在职位(绕过停用入口的连带处置)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.text(
            "UPDATE users SET is_active = :a WHERE id = :i"),
            {"a": active, "i": user_id})
        await s.commit()


# ══ 令牌复核闸(#1 吊销 / #2 失效 / 负责人失格 / #3 到期 / #6 超范围)═══

class TestTokenGates:

    async def _armed(
        self, client, monkeypatch, name: str,
    ) -> tuple[BoundCase, DispatchProbe]:
        case = await seed_bound_case(client, name)
        return case, await arm_zero_dispatch(monkeypatch)

    async def test_token_revoked(self, client, monkeypatch):
        """#1 令牌已吊销 → 暂停 token_revoked;通知指向「解绑令牌」。"""
        case, probe = await self._armed(client, monkeypatch, "rvk")
        await mutate_token(case.token, revoked_at=datetime.now(UTC))

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=at_svc.PAUSE_TOKEN_REVOKED)
        assert_zero_dispatch(probe)
        assert sub.run_status == "auth"
        assert "已吊销" in (sub.last_error or "")
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=at_svc.PAUSE_TOKEN_REVOKED, title="授权已失效")

    async def test_token_invalidated(self, client, monkeypatch):
        """#2 令牌已失效(改密 / 停用 / admin)→ 暂停 token_invalidated。"""
        case, probe = await self._armed(client, monkeypatch, "inv")
        now = datetime.now(UTC)
        await mutate_token(case.token, invalidated_at=now,
                           invalidated_reason=at_svc.REASON_PASSWORD)

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=at_svc.PAUSE_TOKEN_INVALIDATED)
        assert_zero_dispatch(probe)
        assert sub.run_status == "auth"
        assert at_svc.REASON_PASSWORD in (sub.last_error or "")
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=at_svc.PAUSE_TOKEN_INVALIDATED, title="授权已失效")

    async def test_token_expired(self, client, monkeypatch):
        """#3 令牌已到期 → 暂停 token_expired(到期是时间事实,没有写面
        先行暂停 —— 定时复核是这条闸唯一的生产入口)。"""
        case, probe = await self._armed(client, monkeypatch, "exp")
        await mutate_token(
            case.token,
            expires_at=datetime.now(UTC) - timedelta(days=1))

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=at_svc.PAUSE_TOKEN_EXPIRED)
        assert_zero_dispatch(probe)
        assert sub.run_status == "auth"
        assert "已到期" in (sub.last_error or "")
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=at_svc.PAUSE_TOKEN_EXPIRED, title="授权已失效")

    async def test_resource_not_allowed(self, client, monkeypatch):
        """#6 超出令牌授权范围 → 暂停 resource_not_allowed(注册之后范围被
        收紧的窗口:删掉覆盖步骤别名的范围行)。"""
        case, probe = await self._armed(client, monkeypatch, "scp")
        async with db_module.SessionLocal() as s:
            await s.execute(sa.delete(AccessTokenScope).where(
                AccessTokenScope.token_id == case.token,
                AccessTokenScope.alias_name == _ALIAS))
            await s.commit()

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=at_svc.PAUSE_RESOURCE_NOT_ALLOWED)
        assert_zero_dispatch(probe)
        assert sub.run_status == "auth"
        assert _ALIAS in (sub.last_error or "")
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=at_svc.PAUSE_RESOURCE_NOT_ALLOWED, title="授权已失效")

    async def test_healthy_token_still_dispatches(self, client, monkeypatch):
        """正控:同种子不触发任何闸 → 真的走到握手(取槽一次、POST 恰一
        次),本轮 ok。上面四道闸用例的零派发由此不是空转。"""
        case, probe = await self._armed(client, monkeypatch, "ok")

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        assert probe.acquired == [ex_id]
        assert [e for e, _ in probe.posted] == [ex_id]
        sub = await _sub_of(case.sub)
        assert (sub.state, sub.paused_reason, sub.run_status) == (
            "idle", "", "ok")
        ex = await _ex_of(ex_id)
        assert (ex.status, ex.dispatch_state) == ("done", "accepted")
        assert await paused_timeline_of(case.holder, case.tpl) == []


class TestProjectTokenHolderGate:

    async def test_token_holder_invalid(self, client, monkeypatch):
        """M2b Q2:项目令牌负责人已非项目管理员 → 暂停 token_holder_invalid。"""
        case = await seed_project_token_case(client, "hold")
        probe = await arm_zero_dispatch(monkeypatch)
        await set_member_role(case.project, case.holder, "member")

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=at_svc.PAUSE_TOKEN_HOLDER_INVALID)
        assert_zero_dispatch(probe)
        assert sub.run_status == "auth"
        assert "项目管理员" in (sub.last_error or "")
        # 通知面:该原因不在「授权已失效」文案族内,走 auth 面的通用标题
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=at_svc.PAUSE_TOKEN_HOLDER_INVALID, title="凭证失效")


# ══ 成员 / 可见性闸:公共分支 ══════════════════════════════════════

class TestPublicTemplateGate:

    @pytest.mark.parametrize("holder_kind", ["subscriber", "owner"])
    async def test_public_template(self, client, monkeypatch, holder_kind):
        """AC-50:公共模板对属主和非属主都禁止直接调度 → 暂停
        public_template(通知「需要重新确认」);不误判成转私 / 内容变更。"""
        case = await seed_public_template_case(
            client, "pub", holder_kind=holder_kind)
        probe = await arm_zero_dispatch(monkeypatch)

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        sub = await assert_gate_paused(
            ex_id, case.sub, reason=PAUSE_PUBLIC_TEMPLATE)
        assert_zero_dispatch(probe)
        assert sub.paused_reason not in ("made_private", "template_changed")
        assert "公共模板不能直接调度" in (sub.last_error or "")
        await assert_gate_notified(
            case.holder, case.tpl,
            reason=PAUSE_PUBLIC_TEMPLATE, title="需要重新确认")


# ══ 闸序:认领闸先于解析段复核 ═════════════════════════════════════

class TestClaimGateOrder:

    async def test_deactivated_owner_stopped_at_claim(
            self, client, monkeypatch):
        """令牌属主停用:活路径上先撞认领闸(H3)—— 不建 Execution、按
        holder_inactive 暂停,零派发;解析段的「属主已停用 →
        token_invalidated」复核经认领到不了(设计内闸序:停用入口本就把
        令牌置失效并按 token_invalidated 暂停注册方订阅,见 routers/users)。
        解析段复核作为第二道防线仍在:直接解析同一组行即命中。"""
        case = await seed_bound_case(client, "order")
        probe = await arm_zero_dispatch(monkeypatch)
        await set_active(case.holder, False)

        assert await claim_scheduled() == []

        sub = await _sub_of(case.sub)
        assert (sub.state, sub.paused_reason) == (
            "paused", _idp.PAUSE_HOLDER_INACTIVE)
        assert await execution_ids_of(case.sub) == []
        assert_zero_dispatch(probe)

        async with db_module.SessionLocal() as s:
            sub = await s.get(IntegrationSubscription, case.sub)
            tpl = await s.get(IntegrationTask, case.tpl)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            with pytest.raises(_idp.ParseFailure) as ei:
                await _idp.parse_execution_context(s, sub, tpl, scen)
        assert ei.value.run_status == "auth"
        assert ei.value.pause_reason == at_svc.PAUSE_TOKEN_INVALIDATED
