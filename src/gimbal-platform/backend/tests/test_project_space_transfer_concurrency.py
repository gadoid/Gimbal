"""私有空间转移的并发用例(真库两个连接 + 屏障;切片 2)。

与 ``tests/test_project_space_transfer.py`` 的分工:那边是单线程的门、错误码、
按 ID 验证与回滚;这里是两笔操作同时发生时的终态。断言统一为三条:

* 终态等价于某个合法的串行顺序;
* 失败的一方不留副作用(没有它的审计行、通知行、默认位改动);
* 每次实际成功的转移只产生一份通知;互相排斥的操作恰好一个成功。

**屏障写法**(照 ``tests/test_upc_review4.py``):把一个函数包起来,先到的调用者
在真函数返回之后挂起 —— 它的事务没提交、锁没放;后到者随后进场,卡在锁上;
再放行。交错顺序由测试编排,不靠裸 gather 的巧合时序。

另有四种交错顺序的屏障用例(执行与回调的分界 = 解析闸):认领先拿到订阅锁、
转移先于认领提交、解析闸先冻结上下文、回调线程先领取。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.execution import Execution
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.permission import Notification
from app.models.project import Project
from app.models.user import User
from app.models.webhook_delivery import WebhookDelivery
from app.routers import projects as projects_mod
from app.services import execution_queue as _eq
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir
from app.services import project_disposal, webhook_outbox
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from tests.helpers import (
    default_space_id,
    make_draft,
    role_headers,
    seed_service_runtime,
)
from tests.inbound_fixtures import mk_token
from tests.integration_3b import seed_executor_instance
from tests.test_project_space_transfer import (
    _CB,
    _STEPS,
    _audit_rows,
    _cancel_bit,
    _mk_space,
    _row,
    _transfer,
    _uid,
)
from tests.test_upc_m3_dispatch_3b import (
    FakeHandle,
    _claim_job,
    _materialize_passthrough,
    _no_workers,
    _plate_passthrough,
)


# ── 屏障与并发探针 ──────────────────────────────────────────────────
def _park_first(monkeypatch, module, attr):
    """包装 ``module.attr``:第 1 个调用者在真函数返回后挂起(它的事务没提交、
    锁没放),并报出它所在的数据库会话 pid;之后每个调用者入场即上报,随即在
    真函数里排队等锁。被包装的函数第一个位置参数都是会话。

    返回 (parked, later, release, holder):前三个是事件,挂起的那一刻
    ``holder["pid"]`` 可用。"""
    real = getattr(module, attr)
    calls = {"n": 0}
    holder: dict[str, int] = {}
    parked = asyncio.Event()
    later = asyncio.Event()
    release = asyncio.Event()

    async def wrapper(*args, **kwargs):
        calls["n"] += 1
        n = calls["n"]
        if n > 1:
            later.set()
        out = await real(*args, **kwargs)
        if n == 1:
            holder["pid"] = (await args[0].execute(
                text("SELECT pg_backend_pid()"))).scalar_one()
            parked.set()
            await asyncio.wait_for(release.wait(), 30)
        return out

    monkeypatch.setattr(module, attr, wrapper)
    return parked, later, release, holder


def _probe_next_request(monkeypatch) -> asyncio.Event:
    """下一个请求开会话时报到(每个请求的 get_db 都取 db_module.SessionLocal)。"""
    real = db_module.SessionLocal
    seen = asyncio.Event()

    def factory(*args, **kwargs):
        seen.set()
        return real(*args, **kwargs)

    monkeypatch.setattr(db_module, "SessionLocal", factory)
    return seen


async def _outcome(coro):
    """并发探针:返回 (状态码, detail.code);ASGI 直抛的异常(死锁等)归一为
    异常类名。"""
    try:
        r = await coro
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, None
    detail = r.json().get("detail") if r.content else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _settle(coro):
    """非 HTTP 的并发探针:返回值;异常归一为异常类名。"""
    try:
        return await coro
    except Exception as e:  # noqa: BLE001
        return type(e).__name__


_ABSENT = "后到者没有卡在前者的锁上(交错没命中)"


async def _drain(*tasks) -> None:
    """让在途请求自己走完:先放行、再等,等不完才取消。

    直接 ``cancel()`` 挂起中的请求,它的数据库会话关不掉 —— 没提交的事务连同
    行锁一起留在库里,用例失败之后清库(DROP SCHEMA)就永远等它,整个运行卡死
    在收尾(切片 3 的并发用例第一次跑时实测)。失败分支必须走这里。"""
    pending = [t for t in tasks if t is not None and not t.done()]
    if not pending:
        return
    _, still = await asyncio.wait(pending, timeout=60)
    for task in still:
        task.cancel()
    await asyncio.gather(*still, return_exceptions=True)


async def _wait_blocked_by(pid: int, timeout: float = 20.0) -> None:
    """等到有别的会话卡在 ``pid`` 持有的锁上。

    用 ``pg_blocking_pids`` 逐会话问,与表无关:等行锁的会话在 ``pg_locks`` 里
    的样子随语句而异(``SELECT … FOR UPDATE`` 的等者带 tuple 锁,``UPDATE`` 的
    不带),按表名查会漏。放行前先确认后到者真的排进了锁队列 —— 不靠固定
    等待:机器忙时它可能还没走到加锁语句,放行早了交错就不是要测的那一个。"""
    deadline = asyncio.get_running_loop().time() + timeout
    stmt = text(
        "SELECT count(*) FROM pg_stat_activity a"
        " WHERE a.wait_event_type = 'Lock' AND :p = ANY(pg_blocking_pids(a.pid))")
    while asyncio.get_running_loop().time() < deadline:
        async with db_module.SessionLocal() as s:
            n = (await s.execute(stmt, {"p": pid})).scalar_one()
        if n:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(_ABSENT)


async def _start_and_let_block(monkeypatch, coro, pid):
    """启动后到者(一个请求):等它开了会话,再等它真的卡在 ``pid`` 的锁上。"""
    seen = _probe_next_request(monkeypatch)
    task = asyncio.ensure_future(_outcome(coro))
    await asyncio.wait_for(seen.wait(), 15)
    await _wait_blocked_by(pid)
    assert not task.done(), _ABSENT
    return task


async def _duel(monkeypatch, first, second, *, park, second_waits=False, via=False):
    """固定顺序的两方并发。``first`` 先进场,在 ``park`` 的真函数返回后挂起;
    ``second`` 随后进场。

    ``second_waits``:后到者碰前者的锁 —— 等它真的排进锁队列再放行。它也走
    ``park`` 时给 ``via=True``,用屏障的入场信号代替会话探针;否则等它开了会话
    (见 :func:`_start_and_let_block`)。不给:后到者不碰前者的锁,等它整个走完
    再放行。返回 (first 的结果, second 的结果)。"""
    parked, later, release, holder = _park_first(monkeypatch, *park)
    t1 = asyncio.ensure_future(_outcome(first))
    t2 = None
    try:
        await asyncio.wait_for(parked.wait(), 15)
        if via:
            t2 = asyncio.ensure_future(_outcome(second))
            await asyncio.wait_for(later.wait(), 15)
            await _wait_blocked_by(holder["pid"])
            assert not t2.done(), _ABSENT
        elif second_waits:
            t2 = await _start_and_let_block(monkeypatch, second, holder["pid"])
        else:
            t2 = asyncio.ensure_future(_outcome(second))
            await asyncio.wait_for(asyncio.shield(t2), 60)
        release.set()
        return await asyncio.wait_for(asyncio.gather(t1, t2), 60)
    finally:
        release.set()
        await _drain(t1, t2)


# ── 布景助手 ────────────────────────────────────────────────────────
async def _trio(client, tag):
    """属主、受让人、另一名受让人,加属主名下一个可转移的空间(非默认)。"""
    h_o = await role_headers(client, f"{tag}_o")
    h_t = await role_headers(client, f"{tag}_t")
    h_u = await role_headers(client, f"{tag}_u")
    return (h_o, h_t, h_u, await _uid(f"{tag}_o"), await _uid(f"{tag}_t"),
            await _uid(f"{tag}_u"), await _mk_space(client, h_o, f"空间-{tag}"))


async def _default_and_replacement(client, h_owner, owner, replacement_name):
    """属主的默认空间(改了名:受让人名下也有一个叫「默认空间」的)加一个
    可以接替的空间。返回 (默认空间 id, 接替空间 id)。"""
    async with db_module.SessionLocal() as s:
        d = await default_space_id(s, owner)
    r = await client.patch(f"/api/projects/{d}", headers=h_owner,
                           json={"name": "要让位的"})
    assert r.status_code == 200, r.text
    return d, await _mk_space(client, h_owner, replacement_name)


async def _transferred_notes() -> list:
    """库里全部 resource_transferred 通知:(收件人, 资源 id),按 id 升序。"""
    async with db_module.SessionLocal() as s:
        rows = await s.execute(
            select(Notification.user_id, Notification.resource_id).where(
                Notification.type == "resource_transferred")
            .order_by(Notification.id))
        return [tuple(r) for r in rows.all()]


async def _is_gone(pid: int) -> bool:
    """空间已被删除流程收走(空项目由内联推进当场物理删除;没走完的在外部
    状态上)。"""
    row = await _row(Project, pid)
    return row is None or row.status in (
        Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED)


async def _seed_subscription(client, tag, *, gate_ready=False, bind_token=False,
                             deliveries=0):
    """带一条可认领订阅的私有空间(非默认,可转移)。

    ``gate_ready``:场景带默认方案行、订阅指纹经 refresh 归一 —— 过得了
    解析闸。``bind_token``:模板绑令牌与回调地址覆盖;``deliveries``:在它的
    订阅上挂几条待投递的回调行。"""
    owner, target = f"bi_{tag}_o", f"bi_{tag}_t"
    h_owner = await role_headers(client, owner)
    await role_headers(client, target)
    uid_owner, uid_target = await _uid(owner), await _uid(target)
    await seed_service_runtime("svc")
    pid = await _mk_space(client, h_owner, f"空间-{tag}")
    sid = f"sc-{tag}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_owner,
                          json=make_draft(sid, steps=_STEPS))
    assert r.status_code == 201, r.text
    tid = None
    async with db_module.SessionLocal() as s:
        tpl_kw = {}
        if bind_token:
            tid, _ = await mk_token(principal_id=uid_owner, name=f"tok-{tag}",
                                    callback_url=_CB, callback_secret="s" * 32)
            tpl_kw = {"token_id": tid, "callback_path_override": "/hook"}
        tpl = IntegrationTask(
            name=f"任务-{tag}", owner_id=uid_owner, project_id=pid,
            scenario_id=sid, trigger_cron="*/5 * * * *", result_policy="latest",
            **tpl_kw)
        s.add(tpl)
        await s.flush()
        sub_kw = {}
        if gate_ready:
            scheme = (await s.execute(select(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == sid,
                ComposerRunScheme.is_default.is_(True)))).scalars().first()
            if scheme is None:
                scheme = ComposerRunScheme(
                    scheme_id=f"rs-{tag}", scenario_id=sid, project_id=pid,
                    name="默认", is_default=True, payload={})
                s.add(scheme)
                await s.flush()
            sub_kw = {"scheme_choice": "default",
                      "scheme_uid": str(scheme.scheme_uid)}
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=uid_owner, enabled=True, state="idle",
            consent_fingerprint=f"fp-{tag}", next_run_at=datetime.now(UTC),
            **sub_kw)
        s.add(sub)
        await s.flush()
        if gate_ready:
            scen = (await s.execute(select(ComposerScenario).where(
                ComposerScenario.scenario_id == sid))).scalar_one()
            await _ir.refresh_consent_fingerprint(s, tpl, scen, sub)
        for _ in range(deliveries):
            s.add(WebhookDelivery(
                token_id=tid, token_name=f"tok-{tag}",
                event_type="integration.run_finished", subscription_id=sub.id,
                url=_CB, body="{}", status="pending", attempts=0))
        await s.commit()
        return {"pid": pid, "sid": sid, "tpl": tpl.id, "sub": sub.id,
                "tid": tid, "owner": uid_owner, "target": uid_target,
                "h_owner": h_owner}


async def _claim(sub_id: int):
    async with db_module.SessionLocal() as s:
        sub = await s.get(IntegrationSubscription, sub_id)
        return await _idp.claim_manual(s, sub)


async def _claim_scheduled():
    async with db_module.SessionLocal() as s:
        return await _idp.claim_scheduled(s)


# ══ 互斥:恰好一个成功,或终态是串行结果之一 ════════════════════════
class TestMutualExclusion:
    async def test_two_transfers_of_one_space_exactly_one_wins(
            self, client, monkeypatch):
        h_o, _h_t, _h_u, _o, t, u, pid = await _trio(client, "cc_two")
        to_t, to_u = await _duel(
            monkeypatch, _transfer(client, h_o, pid, t),
            _transfer(client, h_o, pid, u),
            park=(projects_mod, "lock_transfer_parties"), second_waits=True, via=True)
        assert (to_t, to_u) == ((204, None), (404, "not_found"))
        assert (await _row(Project, pid)).owner_id == t
        # 一次成功的转移:一份审计、一份通知(给真正接到的那个人)
        assert len(await _audit_rows("project.transferred", pid)) == 1
        assert (await _audit_rows("project.transferred", pid))[0].detail[
            "toUserId"] == t
        assert await _transferred_notes() == [(t, str(pid))]

    @pytest.mark.parametrize("first", ["transfer", "archive"])
    async def test_transfer_vs_archive_exactly_one_wins(
            self, client, monkeypatch, first):
        h_o, _h_t, _h_u, o, t, _u, pid = await _trio(client, f"cc_ar_{first}")
        transfer = _transfer(client, h_o, pid, t)
        archive = client.post(f"/api/projects/{pid}/archive", headers=h_o)
        if first == "transfer":
            # 转移先持锁:归档在锁内重验时空间已不归他(权限 403)
            r_tr, r_ar = await _duel(
                monkeypatch, transfer, archive,
                park=(projects_mod, "lock_project_write"), second_waits=True, via=True)
            assert (r_tr, r_ar) == ((204, None), (403, "behavior_forbidden"))
            row = await _row(Project, pid)
            assert (row.owner_id, row.status) == (t, "active")
            assert len(await _audit_rows("project.transferred", pid)) == 1
            assert await _audit_rows("project.archived", pid) == []
            assert await _transferred_notes() == [(t, str(pid))]
        else:
            # 归档先持锁:转移在锁内重验时生命周期已冻结(409)
            r_ar, r_tr = await _duel(
                monkeypatch, archive, transfer,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            assert (r_ar, r_tr) == ((200, None), (409, "project_not_active"))
            row = await _row(Project, pid)
            assert (row.owner_id, row.status) == (o, "archived")
            assert await _audit_rows("project.transferred", pid) == []
            assert await _transferred_notes() == []

    @pytest.mark.parametrize("first", ["transfer", "delete"])
    async def test_transfer_default_vs_delete_of_the_replacement(
            self, client, monkeypatch, first):
        """转出默认空间要把默认位切到接替空间;接替空间此时不能删(删了属主
        就没有默认空间)。两个次序下都恰好一个成功。"""
        h_o = await role_headers(client, f"cc_dr_{first}_o")
        await role_headers(client, f"cc_dr_{first}_t")
        o, t = await _uid(f"cc_dr_{first}_o"), await _uid(f"cc_dr_{first}_t")
        d, repl = await _default_and_replacement(
            client, h_o, o, "接替者")
        transfer = _transfer(client, h_o, d, t)
        delete = client.delete(f"/api/projects/{repl}", headers=h_o)
        if first == "transfer":
            r_tr, r_de = await _duel(
                monkeypatch, transfer, delete,
                park=(projects_mod, "lock_project_write"), second_waits=True, via=True)
            assert (r_tr, r_de) == ((204, None), (409, "default_space_protected"))
            assert (await _row(Project, d)).owner_id == t
            assert (await _row(Project, d)).is_default is False
            assert (await _row(Project, repl)).owner_id == o
            assert (await _row(Project, repl)).is_default is True
            assert len(await _audit_rows("project.transferred", d)) == 1
        else:
            r_de, r_tr = await _duel(
                monkeypatch, delete, transfer,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            assert (r_de, r_tr) == ((204, None), (409, "default_space_protected"))
            assert await _is_gone(repl)
            assert (await _row(Project, d)).owner_id == o
            assert (await _row(Project, d)).is_default is True
            assert await _audit_rows("project.transferred", d) == []
            assert await _audit_rows("project.default_switched", d) == []
        async with db_module.SessionLocal() as s:
            defaults = (await s.execute(select(Project.id).where(
                Project.kind == Project.KIND_PRIVATE,
                Project.owner_id == o, Project.is_default.is_(True))
            )).scalars().all()
        assert defaults == [repl if first == "transfer" else d]

    @pytest.mark.parametrize("first", ["transfer", "deactivate"])
    async def test_transfer_vs_transferee_deactivated(
            self, client, monkeypatch, first):
        """受让人的用户行在转移的事务里锁着:停用排在转移之后;停用先提交,
        转移在锁内复查受让人时拒绝。"""
        tag = f"cc_da_{first}"
        h_o, _h_t, _h_u, o, t, _u, pid = await _trio(client, tag)
        h_super = await role_headers(client, f"{tag}_adm", role="super_admin")
        transfer = _transfer(client, h_o, pid, t)
        deactivate = client.patch(f"/api/users/{t}", headers=h_super,
                                  json={"is_active": False})
        if first == "transfer":
            r_tr, r_da = await _duel(
                monkeypatch, transfer, deactivate,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            assert (r_tr, r_da) == ((204, None), (200, None))
            # 串行结果:先转移、后停用 —— 空间归受让人(账号已停用)
            assert (await _row(Project, pid)).owner_id == t
            assert (await _row(User, t)).is_active is False
            assert len(await _audit_rows("project.transferred", pid)) == 1
            assert await _transferred_notes() == [(t, str(pid))]
        else:
            r_tr, r_da = await _duel(
                monkeypatch, transfer, deactivate,
                park=(projects_mod, "require_project"))
            assert (r_tr, r_da) == ((422, "transfer_to_invalid"), (200, None))
            assert (await _row(Project, pid)).owner_id == o
            assert await _audit_rows("project.transferred", pid) == []
            assert await _transferred_notes() == []

    @pytest.mark.parametrize("first", ["transfer", "delete"])
    async def test_transfer_vs_transferee_deleted_leaves_no_orphan_space(
            self, client, monkeypatch, first):
        """删除用户的入口先锁目标用户行,再读空间清单:两个次序下都不会出现
        属主已不存在的私有空间。"""
        tag = f"cc_dl_{first}"
        h_o, _h_t, _h_u, o, t, _u, pid = await _trio(client, tag)
        h_super = await role_headers(client, f"{tag}_adm", role="super_admin")
        transfer = _transfer(client, h_o, pid, t)
        delete = client.request("DELETE", f"/api/users/{t}",
                                headers=h_super, json={"disposal": "purge"})
        if first == "transfer":
            r_tr, r_de = await _duel(
                monkeypatch, transfer, delete,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            assert (r_tr, r_de) == ((204, None), (204, None))
        else:
            r_tr, r_de = await _duel(
                monkeypatch, transfer, delete,
                park=(projects_mod, "require_project"))
            assert (r_tr, r_de) == ((422, "transfer_to_invalid"), (204, None))
            assert (await _row(Project, pid)).owner_id == o
            assert await _audit_rows("project.transferred", pid) == []
        async with db_module.SessionLocal() as s:
            assert await s.get(User, t) is None
            left = (await s.execute(select(func.count()).select_from(
                Project).where(Project.kind == Project.KIND_PRIVATE,
                               Project.owner_id == t))).scalar_one()
        assert left == 0

    async def test_transfer_default_vs_transferee_creating_a_same_name_space(
            self, client, monkeypatch):
        """受让人自己新建空间不受转移的锁管:预检过了之后他建出同名空间,
        由唯一索引兜住 —— 映射 409,默认位与审计都是原样。"""
        h_o = await role_headers(client, "cc_nm_o")
        h_t = await role_headers(client, "cc_nm_t")
        o, t = await _uid("cc_nm_o"), await _uid("cc_nm_t")
        d, repl = await _default_and_replacement(client, h_o, o, "接替者")
        create = client.post("/api/projects", headers=h_t,
                             json={"name": "要让位的", "kind": "private"})
        r_tr, r_cr = await _duel(
            monkeypatch, _transfer(client, h_o, d, t), create,
            park=(project_disposal, "switch_default_away"))
        assert (r_tr, r_cr) == ((409, "project_name_taken"), (201, None))
        async with db_module.SessionLocal() as s:
            same_name = (await s.execute(
                select(Project.owner_id, Project.is_default).where(
                    Project.name == "要让位的").order_by(Project.id))).all()
        # 库里叫这个名字的还是两个:原属主的默认空间、受让人新建的那个
        assert [tuple(x) for x in same_name] == [(o, True), (t, False)]
        assert await _audit_rows("project.transferred", d) == []
        assert await _audit_rows("project.default_switched", repl) == []
        assert await _transferred_notes() == []

    @pytest.mark.parametrize("first", ["transfer", "rename"])
    async def test_transfer_vs_rename_is_serial_equivalent(
            self, client, monkeypatch, first):
        h_o, _h_t, _h_u, _o, t, _u, pid = await _trio(client, f"cc_rn_{first}")
        transfer = _transfer(client, h_o, pid, t)
        rename = client.patch(f"/api/projects/{pid}", headers=h_o,
                              json={"name": "并发改名"})
        if first == "transfer":
            r_tr, r_rn = await _duel(
                monkeypatch, transfer, rename,
                park=(projects_mod, "lock_project_write"), second_waits=True, via=True)
            assert (r_tr, r_rn) == ((204, None), (403, "behavior_forbidden"))
            row = await _row(Project, pid)
            assert (row.owner_id, row.name) == (t, f"空间-cc_rn_{first}")
        else:
            r_rn, r_tr = await _duel(
                monkeypatch, rename, transfer,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            assert (r_rn, r_tr) == ((200, None), (204, None))
            row = await _row(Project, pid)
            assert (row.owner_id, row.name) == (t, "并发改名")
            # 转移用的是锁内重读的名字(审计里记的是新名)
            assert (await _audit_rows("project.transferred", pid))[0].detail[
                "name"] == "并发改名"

    @pytest.mark.parametrize("first", ["transfer", "set_default"])
    async def test_transfer_default_vs_set_default_of_the_replacement(
            self, client, monkeypatch, first):
        """并发切换默认空间可能在转移取锁之前提交:转移认的是锁内重读的
        默认位 —— 已经不是默认空间就不再切;仍是默认空间才切。转移先持锁
        时设为默认在它之后落空(幂等 200,不再切一次)。两个次序下属主名下
        恰有一个默认空间。"""
        h_o = await role_headers(client, f"cc_sd_{first}_o")
        await role_headers(client, f"cc_sd_{first}_t")
        o, t = await _uid(f"cc_sd_{first}_o"), await _uid(f"cc_sd_{first}_t")
        d, repl = await _default_and_replacement(client, h_o, o, "接替者")
        transfer = _transfer(client, h_o, d, t)
        set_default = client.post(f"/api/projects/{repl}/set-default",
                                  headers=h_o)
        if first == "transfer":
            r_tr, r_sd = await _duel(
                monkeypatch, transfer, set_default,
                park=(projects_mod, "lock_project_write"), second_waits=True, via=True)
        else:
            # 设为默认先持锁:它是「先锁接替空间、再清旧默认」,转移是按 id
            # 升序「先旧默认、再接替空间」—— 已知残留的锁序相反(方案
            # 「加锁次序、约束与并发」)。两边各持对方要的行,数据库中止其中一个
            # (PG 只在开始等待后的第一个超时点检测一次,所以通常是后开始等的
            # 那个):转移被中止 → 409、不留改动,重试即成功;设为默认被中止
            # → 转移照常提交、由它来切默认。
            r_sd, r_tr = await _duel(
                monkeypatch, set_default, transfer,
                park=(projects_mod, "lock_project_write"), second_waits=True)
            switched_by_transfer = False
            if r_tr == (409, "transfer_conflict"):
                assert r_sd == (200, None), (r_sd, r_tr)
                assert await _audit_rows("project.transferred", d) == []
                assert await _transferred_notes() == []
                r_tr = await _outcome(_transfer(client, h_o, d, t))
            else:
                assert r_tr == (204, None), (r_sd, r_tr)
                assert r_sd[0] in (500, "OperationalError", "DBAPIError"), (r_sd, r_tr)
                switched_by_transfer = True
        assert ((await _row(Project, d)).owner_id,
                (await _row(Project, d)).is_default) == (t, False)
        assert ((await _row(Project, repl)).owner_id,
                (await _row(Project, repl)).is_default) == (o, True)
        assert r_tr == (204, None)
        # 切默认只发生一次:转移切的带原因;设为默认切的不带原因(此时转移
        # 认锁内重读的默认位、不再切)
        rows = await _audit_rows("project.default_switched", repl)
        assert len(rows) == 1
        assert rows[0].detail.get("reason") == ("space_transfer" if (
            first == "transfer" or switched_by_transfer) else None)
        async with db_module.SessionLocal() as s:
            defaults = (await s.execute(select(Project.id).where(
                Project.kind == Project.KIND_PRIVATE,
                Project.owner_id == o, Project.is_default.is_(True))
            )).scalars().all()
        assert defaults == [repl]

    async def test_real_deadlock_on_the_lock_statements_is_mapped_to_409(
            self, client, monkeypatch):
        """已知残留的兜底(方案「加锁次序、约束与并发」):转移**接替空间**
        (id 小)按 id 升序取锁,删除**默认空间**(id 大)是先锁自己、再把默认位
        写到接替空间上 —— 两边各持对方要的行,数据库中止其中一个(PG 只在
        开始等待后的第一个超时点检测一次:这里转移先开始等,成环在它检测
        之前,被中止的是它)。取锁语句上的死锁同样映射 409
        ``transfer_conflict``,不留任何改动;删除照常走完。"""
        h_o = await role_headers(client, "cc_dead_o")
        await role_headers(client, "cc_dead_t")
        o, t = await _uid("cc_dead_o"), await _uid("cc_dead_t")
        async with db_module.SessionLocal() as s:
            first = await default_space_id(s, o)       # id 最小:将来的接替者
        r = await client.patch(f"/api/projects/{first}", headers=h_o,
                               json={"name": "接替者"})
        assert r.status_code == 200, r.text
        default = await _mk_space(client, h_o, "要删的默认空间")   # id 更大
        r = await client.post(f"/api/projects/{default}/set-default",
                              headers=h_o)
        assert r.status_code == 200, r.text
        delete = client.delete(f"/api/projects/{default}", headers=h_o)
        r_de, r_tr = await _duel(
            monkeypatch, delete, _transfer(client, h_o, first, t),
            park=(projects_mod, "lock_project_write"), second_waits=True)
        assert r_tr in ((409, "transfer_conflict"), (204, None)), (r_tr, r_de)
        if r_tr[0] == 409:
            assert r_de == (204, None), (r_tr, r_de)
            assert await _is_gone(default)
            row = await _row(Project, first)
            assert (row.owner_id, row.is_default) == (o, True)
            assert await _audit_rows("project.transferred", first) == []
            assert await _transferred_notes() == []
        else:
            # 极慢的机器上成环晚于转移的检测点:被中止的是删除(报错,重试即可)
            assert r_de[0] in (500, "OperationalError", "DBAPIError"), (r_tr, r_de)
            row = await _row(Project, default)
            assert (row.owner_id, row.is_default, row.status) == (o, True, "active")
            assert (await _row(Project, first)).owner_id == t
            assert len(await _audit_rows("project.transferred", first)) == 1

    async def test_deadlock_with_a_worker_holding_the_execution_maps_to_409(
            self, client, monkeypatch):
        """已知残留的兜底:转移按「订阅行 → 执行行」取锁,执行器一侧的签发 /
        收口事务是「执行行 → 订阅行」—— 两边各持对方要的行。这里让执行器
        一侧先持执行行:转移先开始等,成环在它的检测点之前,被中止的是它。
        写入语句上的死锁同样映射 409,整体回滚,先于提交写进进程的取消提示
        一并撤回。"""
        v = await _seed_subscription(client, "dlx")
        ex_id = await _claim(v["sub"])
        sub_before = await _row(IntegrationSubscription, v["sub"])
        worker_aborted = False
        async with db_module.SessionLocal() as worker:
            await worker.get(Execution, ex_id, with_for_update=True)
            wpid = (await worker.execute(text("SELECT pg_backend_pid()"))).scalar_one()
            tr = await _start_and_let_block(
                monkeypatch,
                _transfer(client, v["h_owner"], v["pid"], v["target"]), wpid)
            # 转移此刻卡在执行行上;执行器一侧再要订阅行 → 死锁,数据库中止其中一个
            try:
                await asyncio.wait_for(worker.get(
                    IntegrationSubscription, v["sub"], with_for_update=True), 60)
            except DBAPIError:
                worker_aborted = True
            await worker.rollback()
        r = await asyncio.wait_for(tr, 60)
        assert r in ((409, "transfer_conflict"), (204, None)), r
        if worker_aborted:
            # 极慢的机器上:被中止的是执行器那一侧(任务按既有机制重试),转移
            # 照常提交
            assert r == (204, None)
            sub_after = await _row(IntegrationSubscription, v["sub"])
            assert (sub_after.state, sub_after.paused_reason) == (
                "paused", "made_private")
            assert await _cancel_bit(ex_id) is True
            return
        assert r == (409, "transfer_conflict")
        assert (await _row(Project, v["pid"])).owner_id == v["owner"]
        sub_after = await _row(IntegrationSubscription, v["sub"])
        assert (sub_after.state, sub_after.paused_reason) == (
            sub_before.state, sub_before.paused_reason)
        assert await _cancel_bit(ex_id) is False
        assert ex_id not in _eq._cancel_hint        # 提示随权威位一起撤回
        assert await _audit_rows("project.transferred", v["pid"]) == []
        assert await _transferred_notes() == []

    async def test_deadlock_with_the_owner_being_deactivated_leaves_a_serial_state(
            self, client, monkeypatch):
        """已知残留的兜底:转移按「用户行 → 订阅行」取锁,停用入口是「订阅行
        → 用户行」(先在订阅锁下处置订阅,再改用户行 —— UPC 3B 锁序)。属主
        本人正在转移时被停用,两边各持对方要的行,数据库中止其中一个:这里
        停用先开始等,成环在它的检测点之前,被中止的是它(停用一侧报错,重试
        即可),转移照常提交;换成转移被中止就是 409(不 500),停用照常生效。
        两个结局下都不留中间状态。"""
        v = await _seed_subscription(client, "dlo")
        h_super = await role_headers(client, "cc_dlo_adm", role="super_admin")
        deactivate = client.patch(f"/api/users/{v['owner']}",
                                  headers=h_super, json={"is_active": False})
        r_tr, r_da = await _duel(
            monkeypatch,
            _transfer(client, v["h_owner"], v["pid"], v["target"]),
            deactivate, park=(projects_mod, "lock_project_write"), second_waits=True)
        assert r_tr in ((204, None), (409, "transfer_conflict")), (r_tr, r_da)
        row = await _row(Project, v["pid"])
        owner = await _row(User, v["owner"])
        if r_tr == (204, None):
            assert r_da[0] in (500, "OperationalError", "DBAPIError"), (r_tr, r_da)
            assert (row.owner_id, owner.is_active) == (v["target"], True)
            assert len(await _audit_rows("project.transferred", v["pid"])) == 1
        else:
            assert r_da == (200, None), (r_tr, r_da)
            assert (row.owner_id, owner.is_active) == (v["owner"], False)
            assert await _audit_rows("project.transferred", v["pid"]) == []


# ══ 交错顺序:执行与回调的分界(解析闸)══════════════════════════════
class TestBoundaryInterleavings:
    async def test_claim_committed_first_then_the_transfer_marks_the_execution(
            self, client, monkeypatch):
        """认领先持有订阅行锁、转移等待:认领提交后执行行已经在库里,转移
        看得见它 —— 置取消位、订阅暂停。"""
        v = await _seed_subscription(client, "a")
        parked, _later, release, holder = _park_first(monkeypatch, _idp, "_claim_run")
        claim = asyncio.ensure_future(_settle(_claim(v["sub"])))
        tr = None
        try:
            await asyncio.wait_for(parked.wait(), 15)
            tr = await _start_and_let_block(
                monkeypatch,
                _transfer(client, v["h_owner"], v["pid"], v["target"]),
                holder["pid"])
            release.set()
            ex_id = await asyncio.wait_for(claim, 60)
            assert await asyncio.wait_for(tr, 60) == (204, None)
        finally:
            release.set()
            for task in (claim, tr):
                if task is not None and not task.done():
                    task.cancel()
        assert isinstance(ex_id, int) and ex_id > 0
        assert await _cancel_bit(ex_id) is True
        sub = await _row(IntegrationSubscription, v["sub"])
        assert (sub.state, sub.paused_reason) == ("paused", "made_private")

    async def test_transfer_committed_first_then_the_claim_creates_nothing(
            self, client, monkeypatch):
        """转移先锁住订阅行(还没写暂停)、认领随后排队:转移提交后认领拿到
        锁,锁内复查到订阅已暂停 —— 不建执行行。"""
        v = await _seed_subscription(client, "b")
        parked, _later, release, holder = _park_first(
            monkeypatch, _idp, "open_execution_ids")
        tr = asyncio.ensure_future(_outcome(
            _transfer(client, v["h_owner"], v["pid"], v["target"])))
        claim = None
        try:
            await asyncio.wait_for(parked.wait(), 15)
            claim = asyncio.ensure_future(_settle(_claim_scheduled()))
            await _wait_blocked_by(holder["pid"])
            assert not claim.done(), _ABSENT
            release.set()
            assert await asyncio.wait_for(tr, 60) == (204, None)
            assert await asyncio.wait_for(claim, 60) == []
        finally:
            release.set()
            for task in (claim, tr):
                if task is not None and not task.done():
                    task.cancel()
        async with db_module.SessionLocal() as s:
            n_exec = (await s.execute(select(func.count()).select_from(
                Execution).where(Execution.subscription_id == v["sub"]))
            ).scalar_one()
        assert n_exec == 0
        sub = await _row(IntegrationSubscription, v["sub"])
        assert (sub.state, sub.paused_reason) == ("paused", "made_private")

    async def test_context_frozen_before_the_transfer_then_nothing_is_issued(
            self, client, monkeypatch):
        """解析闸先冻结上下文(转移前的授权),转移在执行器启动之前提交:
        签发事务里复验到取消位,零签发。"""
        _no_workers(monkeypatch)
        _plate_passthrough(monkeypatch)
        _materialize_passthrough(monkeypatch)
        v = await _seed_subscription(client, "c", gate_ready=True)
        handle = FakeHandle(epoch=await seed_executor_instance())
        reached = asyncio.Event()
        release = asyncio.Event()

        async def acquire(execution_id):
            # 解析与冻结都已提交,停在取槽:转移在这个窗口里提交
            reached.set()
            await asyncio.wait_for(release.wait(), 15)
            return handle

        monkeypatch.setattr(_idp, "_acquire_executor", acquire)
        ex_id = await _claim(v["sub"])
        job = await _claim_job()
        run = asyncio.ensure_future(_settle(_idp.run_integration_job(job)))
        try:
            await asyncio.wait_for(reached.wait(), 15)
            r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
            assert r.status_code == 204, r.text
            release.set()
            await asyncio.wait_for(run, 60)
        finally:
            release.set()
            if not run.done():
                run.cancel()
        assert handle.post_calls == []                     # 零签发
        ex = await _row(Execution, ex_id)
        assert (ex.status, ex.launch_id) == ("canceled", None)
        sub = await _row(IntegrationSubscription, v["sub"])
        assert (sub.state, sub.paused_reason) == ("paused", "made_private")

    async def test_claimed_callbacks_still_go_out_once_and_are_never_retried(
            self, client, monkeypatch):
        """回调线程先领取(租约已推后并提交),转移作废,线程照常发出:回写
        看到行已不是 pending,不覆盖、不再计次;之后不再重试,别的行不受
        影响。"""
        v = await _seed_subscription(client, "d", bind_token=True, deliveries=2)
        late_tid, _ = await mk_token(principal_id=v["target"], name="tok-late",
                                     callback_url=_CB, callback_secret="s" * 32)
        async with db_module.SessionLocal() as s:
            late = WebhookDelivery(
                token_id=late_tid, token_name="tok-late",
                event_type="integration.run_finished", url=_CB, body="{}",
                status="pending", attempts=0)
            s.add(late)
            await s.commit()
            late_id = late.id
        jobs = await webhook_outbox._claim(db_module.SessionLocal)
        assert sorted(j.id for j in jobs) == sorted(
            [*(await _deliveries_on(v["sub"])), late_id])
        r = await _transfer(client, v["h_owner"], v["pid"], v["target"])
        assert r.status_code == 204, r.text

        async def snapshot():
            async with db_module.SessionLocal() as s:
                return [(d.id, d.status, d.last_error, d.attempts,
                         d.delivered_at) for d in (await s.execute(
                    select(WebhookDelivery).order_by(WebhookDelivery.id)))
                    .scalars().all()]

        voided = await snapshot()
        on_sub = {x[0] for x in voided if x[0] in await _deliveries_on(v["sub"])}
        assert all(x[1:4] == ("failed", "space_transferred", 0)
                   for x in voided if x[0] in on_sub)
        sent: list[int] = []

        async def fake_send(_client, job, _secret):
            sent.append(job.id)
            return True, None

        monkeypatch.setattr(webhook_outbox, "_send_one", fake_send)
        for job in jobs:                    # 线程接着走完:发送、逐行回写
            ok, err = await webhook_outbox._send_one(None, job, job.secret)
            await webhook_outbox._writeback(db_module.SessionLocal, job, ok, err)
        after = await snapshot()
        assert sorted(sent) == sorted(j.id for j in jobs)
        for before, now in zip(voided, after, strict=True):
            if before[0] in on_sub:
                assert now == before       # 作废行不被回写覆盖
            else:
                assert (now[1], now[4] is not None) == ("delivered", True)
        assert await webhook_outbox.delivery_once(db_module.SessionLocal) == 0


async def _deliveries_on(sub_id: int) -> list[int]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(select(WebhookDelivery.id).where(
            WebhookDelivery.subscription_id == sub_id))).scalars().all())
