"""加入项目与加入申请的并发用例(真库两个连接 + 屏障;切片 3)。

与 ``tests/test_project_join.py`` 的分工:那边是单连接的目录、设置与状态机
逐行;这里是两笔操作同时发生时的终态。断言统一为三条:

* 终态等价于某个合法的串行顺序;
* 失败的一方不留副作用(没有它的成员行、审计行、通知行、申请行);
* 每次实际成功的加入 / 裁决只产生一份审计与通知;互相排斥的转换恰好一个成功。

**屏障写法**照 ``tests/test_project_space_transfer_concurrency.py``(工具从那里
导入):先到的请求在真函数返回之后挂起 —— 事务没提交、锁没放;后到者随后
进场,卡在它的锁上;放行之前先用 ``pg_blocking_pids`` 确认后到者真的排进了
锁队列。交错顺序由测试编排,不靠裸 gather 的巧合时序。失败分支先放行、等
在途请求走完再收尾(被取消的请求会把没提交的事务连同行锁留在库里,清库就
永远等它 —— 首次实跑卡在收尾的教训,``_drain`` 的注释里有)。

成员写全部先锁项目行,所以每一对都在项目行上串行;撤回只持申请行,批准
拿到项目行之后在申请行上等它。挂起点都是路由模块里的名字(路由按名导入
这些函数,补丁打在服务模块上拦不到)。
"""
from __future__ import annotations

import asyncio

import pytest
from app.routers import project_join_requests as join_mod
from app.routers import projects as projects_mod

from tests.test_project_join import (
    JOIN,
    _apply,
    _audits,
    _notified,
    _requests,
    _role_of,
    _scene,
    _uid,
)
from tests.test_project_space_transfer_concurrency import (
    _ABSENT,
    _drain,
    _outcome,
    _park_first,
    _start_and_let_block,
    _wait_blocked_by,
)

#: 后到者在哪里等先到者
INSIDE = "inside"   # 后到者也进被包装的函数,卡在它里面的加锁语句上
BEFORE = "before"   # 后到者还没走到被包装的函数就卡住(比如项目门之后的项目行锁)


async def _duel(monkeypatch, first, second, *, park, where):
    """固定顺序的两方并发:先到的在 ``park`` 的真函数返回后挂起(事务没提交、
    锁没放),后到的进场卡住,确认它真的排进了锁队列再放行。``where`` 见上面
    两个常量。返回 (先到的结果, 后到的结果)。

    失败分支先放行、等在途请求自己走完(见那边的 ``_drain``):被取消的请求
    会把没提交的事务连同行锁留在库里,清库就永远等它。"""
    parked, later, release, holder = _park_first(monkeypatch, *park)
    t1 = asyncio.ensure_future(_outcome(first))
    t2 = None
    try:
        await asyncio.wait_for(parked.wait(), 15)
        if where == INSIDE:
            t2 = asyncio.ensure_future(_outcome(second))
            await asyncio.wait_for(later.wait(), 15)
            await _wait_blocked_by(holder["pid"])
            assert not t2.done(), _ABSENT
        else:
            t2 = await _start_and_let_block(monkeypatch, second, holder["pid"])
        release.set()
        return await asyncio.wait_for(asyncio.gather(t1, t2), 60)
    finally:
        release.set()
        await _drain(t1, t2)

#: 挂起点(模块, 名字)
APPROVE = (join_mod, "approve")                    # 批准:已持项目行 + 申请行
REJECT = (join_mod, "reject")                      # 驳回:同上
WITHDRAW = (join_mod, "withdraw")                  # 撤回:只持申请行
ENTRY = (join_mod, "join_or_apply")                # 加入入口:已持项目行
MEMBER_ADDED = (projects_mod, "supersede_pending")  # 手动添加:成员行已落
PROJECT_LOCKED = (projects_mod, "lock_project_write")  # 设置 / 归档:刚拿到项目行


def _approve_url(s, rid: int) -> str:
    return f"/api/projects/{s.pid}/join-requests/{rid}/approve"


async def _pending_id(s) -> int:
    rows = await _requests(s.pid)
    assert [x[2] for x in rows] == ["pending"]
    return rows[0][0]


# ══ 裁决 ════════════════════════════════════════════════════════════
class TestDecisions:

    async def test_two_admins_approve_together(self, client, monkeypatch):
        """两管理员同时批准:恰好一个成功;成员行、审计、通知各一份。"""
        s = await _scene(client, "cja")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        url = _approve_url(s, rid)
        a, b = await _duel(monkeypatch,
                           client.post(url, headers=s.h_pa, json={}),
                           client.post(url, headers=s.h_pb, json={}),
                           park=APPROVE, where=BEFORE)
        assert a == (200, None) and b == (409, "not_pending")
        assert await _role_of(s.pid, "cja_out") == "user"
        assert [x[2] for x in await _requests(s.pid)] == ["approved"]
        assert len(await _audits("project.member_added", s.pid,
                                 via="join_request")) == 1
        assert await _notified("cja_out", "project_join.approved") == 1

    @pytest.mark.parametrize("first", ["approve", "reject"])
    async def test_approve_vs_reject_exactly_one_transition(
            self, client, monkeypatch, first):
        """批准与驳回同时:恰好一个转换成功,落库的是先到的那一个。"""
        s = await _scene(client, f"cjb_{first}")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        url = _approve_url(s, rid)
        calls = {
            "approve": (client.post(url, headers=s.h_pa, json={}), APPROVE),
            "reject": (client.post(url.replace("approve", "reject"),
                                   headers=s.h_pb, json={"reason": "满了"}),
                       REJECT),
        }
        second = "reject" if first == "approve" else "approve"
        win, lose = await _duel(monkeypatch, calls[first][0], calls[second][0],
                                park=calls[first][1], where=BEFORE)
        assert win == (200, None) and lose == (409, "not_pending")
        statuses = await _requests(s.pid)
        assert [x[2] for x in statuses] == [
            "approved" if first == "approve" else "rejected"]
        assert await _role_of(s.pid, f"cjb_{first}_out") == (
            "user" if first == "approve" else None)
        assert await _notified(f"cjb_{first}_out", "project_join.approved") == (
            1 if first == "approve" else 0)
        assert await _notified(f"cjb_{first}_out", "project_join.rejected") == (
            0 if first == "approve" else 1)

    async def test_approve_in_flight_then_withdraw(self, client, monkeypatch):
        """批准先拿到锁:撤回等它提交,之后读到已批准 → 409。"""
        s = await _scene(client, "cjc")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        a, w = await _duel(monkeypatch,
                           client.post(_approve_url(s, rid), headers=s.h_pa,
                                       json={}),
                           client.post(f"{JOIN}/{rid}/withdraw", headers=s.h_out),
                           park=APPROVE, where=BEFORE)
        assert a == (200, None) and w == (409, "not_pending")
        assert await _role_of(s.pid, "cjc_out") == "user"
        assert [x[2] for x in await _requests(s.pid)] == ["approved"]

    async def test_withdraw_in_flight_then_approve(self, client, monkeypatch):
        """撤回先拿到申请行:批准过了项目门、拿到项目行,在申请行上等它;
        撤回提交后读到已撤回 → 409,不留成员行、审计与通知。"""
        s = await _scene(client, "cjd")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        w, a = await _duel(monkeypatch,
                           client.post(f"{JOIN}/{rid}/withdraw", headers=s.h_out),
                           client.post(_approve_url(s, rid), headers=s.h_pa,
                                       json={}),
                           park=WITHDRAW, where=BEFORE)
        assert w == (200, None) and a == (409, "not_pending")
        assert await _role_of(s.pid, "cjd_out") is None
        assert [x[2] for x in await _requests(s.pid)] == ["withdrawn"]
        assert await _audits("project.member_added", s.pid,
                             via="join_request") == []
        assert await _notified("cjd_out", "project_join.approved") == 0

    async def test_archive_in_flight_blocks_approve(self, client, monkeypatch):
        """归档先拿到项目行:批准等它提交,锁内重读到已归档 → 生命周期门
        409;申请保留,没有成员行。"""
        s = await _scene(client, "cje")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        arch, a = await _duel(monkeypatch,
                              client.post(f"/api/projects/{s.pid}/archive",
                                          headers=s.h_pa),
                              client.post(_approve_url(s, rid), headers=s.h_pb,
                                          json={}),
                              park=PROJECT_LOCKED, where=BEFORE)
        assert arch == (200, None) and a == (409, "project_not_active")
        assert await _role_of(s.pid, "cje_out") is None
        assert [x[2] for x in await _requests(s.pid)] == ["pending"]

    async def test_approve_in_flight_then_archive(self, client, monkeypatch):
        """批准先:归档等它提交;终态 = 先批准后归档。"""
        s = await _scene(client, "cjf")
        await _apply(client, s.h_out, s.pid)
        rid = await _pending_id(s)
        a, arch = await _duel(monkeypatch,
                              client.post(_approve_url(s, rid), headers=s.h_pa,
                                          json={}),
                              client.post(f"/api/projects/{s.pid}/archive",
                                          headers=s.h_pb),
                              park=APPROVE, where=BEFORE)
        assert a == (200, None) and arch == (200, None)
        assert await _role_of(s.pid, "cjf_out") == "user"
        assert [x[2] for x in await _requests(s.pid)] == ["approved"]


# ══ 加入入口 ════════════════════════════════════════════════════════
class TestEntry:

    async def test_double_submit_leaves_one_pending(self, client, monkeypatch):
        """重复提交:后到的在项目行上等前一个提交,随后撞部分唯一索引 →
        409;库里只有一条待审批,管理员各收一份通知。"""
        s = await _scene(client, "cjg")
        a, b = await _duel(monkeypatch, _apply(client, s.h_out, s.pid),
                           _apply(client, s.h_out, s.pid),
                           park=ENTRY, where=INSIDE)
        assert a == (201, None) and b == (409, "join_request_exists")
        assert [x[2] for x in await _requests(s.pid)] == ["pending"]
        for admin in ("pa", "pb"):
            assert await _notified(f"cjg_{admin}", "project_join.pending") == 1

    async def test_two_applicants_both_land(self, client, monkeypatch):
        """两个人同时申请互不冲突:两条待审批,管理员各收两份。"""
        s = await _scene(client, "cjh")
        a, b = await _duel(monkeypatch, _apply(client, s.h_out, s.pid),
                           _apply(client, s.h_out2, s.pid),
                           park=ENTRY, where=INSIDE)
        assert a == (201, None) and b == (201, None)
        assert [x[2] for x in await _requests(s.pid)] == ["pending", "pending"]
        assert {x[1] for x in await _requests(s.pid)} == {
            await _uid("cjh_out"), await _uid("cjh_out2")}
        assert await _notified("cjh_pa", "project_join.pending") == 2

    async def test_double_direct_join_leaves_one_member(self, client, monkeypatch):
        """重复点直接加入:后到的读到成员行 → 409(成员行主键兜底)。"""
        s = await _scene(client, "cji", mode="direct")
        a, b = await _duel(monkeypatch, _apply(client, s.h_out, s.pid),
                           _apply(client, s.h_out, s.pid),
                           park=ENTRY, where=INSIDE)
        assert a == (201, None) and b == (409, "member_exists")
        assert await _role_of(s.pid, "cji_out") == "user"
        assert len(await _audits("project.member_added", s.pid, via="join")) == 1
        assert await _notified("cji_pa", "project_join.joined") == 1

    async def test_manual_add_in_flight_then_direct_join(
            self, client, monkeypatch):
        """手动添加先拿到项目行:直接加入等它提交,读到成员行 → 409;
        手动定的角色不被覆盖。"""
        s = await _scene(client, "cjj", mode="direct")
        out_uid = await _uid("cjj_out")
        add = client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                          json={"userId": out_uid, "role": "member"})
        a, j = await _duel(monkeypatch, add, _apply(client, s.h_out, s.pid),
                           park=MEMBER_ADDED, where=BEFORE)
        assert a == (201, None) and j == (409, "member_exists")
        assert await _role_of(s.pid, "cjj_out") == "member"
        assert len(await _audits("project.member_added", s.pid,
                                 userId=out_uid)) == 1

    async def test_direct_join_in_flight_then_manual_add(
            self, client, monkeypatch):
        """直接加入先:手动添加等它提交,读到成员行 → 409。"""
        s = await _scene(client, "cjk", mode="direct")
        out_uid = await _uid("cjk_out")
        add = client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                          json={"userId": out_uid, "role": "member"})
        j, a = await _duel(monkeypatch, _apply(client, s.h_out, s.pid), add,
                           park=ENTRY, where=BEFORE)
        assert j == (201, None) and a == (409, "member_exists")
        assert await _role_of(s.pid, "cjk_out") == "user"
        assert len(await _audits("project.member_added", s.pid,
                                 userId=out_uid)) == 1

    async def test_manual_add_closes_request_being_submitted(
            self, client, monkeypatch):
        """申请先拿到项目行:手动添加等它提交,添加的同一事务里把刚落地的
        待审批申请关闭。"""
        s = await _scene(client, "cjl")
        out_uid = await _uid("cjl_out")
        add = client.post(f"/api/projects/{s.pid}/members", headers=s.h_pa,
                          json={"userId": out_uid, "role": "member"})
        ap, a = await _duel(monkeypatch, _apply(client, s.h_out, s.pid), add,
                            park=ENTRY, where=BEFORE)
        assert ap == (201, None) and a == (201, None)
        assert await _role_of(s.pid, "cjl_out") == "member"
        assert [x[2] for x in await _requests(s.pid)] == ["superseded"]
        assert await _notified("cjl_pa", "project_join.pending") == 1

    @pytest.mark.parametrize("start, new", [("apply", "direct"),
                                            ("direct", "apply")])
    async def test_join_reads_the_mode_at_lock_time(
            self, client, monkeypatch, start, new):
        """改加入方式先拿到项目行:加入等它提交,按**锁内读到的**新设置
        走 —— 页面停在旧设置上点按钮也不会错。"""
        s = await _scene(client, f"cjm_{new}", mode=start)
        patch = client.patch(f"/api/projects/{s.pid}/settings",
                             headers=s.h_pa, json={"joinMode": new})
        p, j = await _duel(monkeypatch, patch, _apply(client, s.h_out, s.pid),
                           park=PROJECT_LOCKED, where=BEFORE)
        assert p == (200, None) and j == (201, None)
        if new == "direct":
            assert await _role_of(s.pid, f"cjm_{new}_out") == "user"
            assert await _requests(s.pid) == []
        else:
            assert await _role_of(s.pid, f"cjm_{new}_out") is None
            assert [x[2] for x in await _requests(s.pid)] == ["pending"]
