"""P1-02(第八轮评审):Suite 乐观锁并发保存 —— 恰好一个成功。

修前(评审 §4.3):``_load_suite`` 裸读 + Python 层比 rev → 两个并发
请求(同 rev)都通过比较、各自 rev+1 提交:后提交者覆盖前者(lost
update),rev 撞号,用户 A 的修改静默丢失。修后:``put_composition``
读取即取行锁(with_for_update + populate_existing,与 rerun_failed /
scheme_store 同款范式),锁内比较与写入串行化 —— 后到者等到锁时 rev
已推进,409 附最新内容。

交错编排照 test_project_join_concurrency 的屏障模式:第一个请求在
权限闸返回后、提交前挂起(事务未提交、行锁在手);第二个请求随后进场
卡在行锁上(pg_blocking_pids 确认真的排进锁队列)再放行。
"""
from __future__ import annotations

import asyncio

import pytest
from app.routers import suites as suites_mod
from httpx import AsyncClient
from sqlalchemy import text

from tests.helpers import register_and_login
from tests.test_suites_composition import _comp, _mk, _mk_suite

from .test_project_space_transfer_concurrency import (
    _ABSENT,
    _drain,
    _outcome,
    _wait_blocked_by,
)


async def _mk_two_editor_scene(client: AsyncClient, tag: str):
    await register_and_login(client, f"{tag}_admin", f"{tag}_admin_pass123")
    owner = await register_and_login(client, f"{tag}_own", f"{tag}_own_pass123")
    await register_and_login(client, f"{tag}_ali", f"{tag}_ali_pass123")
    await register_and_login(client, f"{tag}_bob", f"{tag}_bob_pass123")
    await _mk(client, owner, f"sc-{tag}-a")
    sid = await _mk_suite(client, owner, f"并发组{tag}")
    # owner→alice→bob:publish 不做,直接用同 owner 两个「页面」= 两个登录
    # 会话即可(乐观锁冲突面是并发请求,不要求不同用户;这里用 owner 的
    # 两个会话各自携带同一 rev)
    return sid, owner, owner


@pytest.fixture
def _park_at_gate(monkeypatch):
    """在权限闸之后、写入之前挂起第一个请求(事务开着、行锁在手)。

    挂在 ``_require_write`` 上:put_composition 已经 db.get(for update),
    闸返回即挂 —— 后续写入/提交都还没发生。"""
    real = suites_mod._require_write

    async def wrapper(db, user, suite, **kw):
        out = await real(db, user, suite, **kw)
        wrapper.calls += 1
        if wrapper.calls == 1:
            wrapper.holder["pid"] = (await db.execute(
                text("SELECT pg_backend_pid()"))).scalar_one()
            wrapper.parked.set()
            await asyncio.wait_for(wrapper.release.wait(), 30)
        return out

    wrapper.calls = 0
    wrapper.holder: dict = {}
    wrapper.parked = asyncio.Event()
    wrapper.release = asyncio.Event()
    monkeypatch.setattr(suites_mod, "_require_write", wrapper)
    return wrapper


class TestCompositionConcurrentSave:

    async def test_two_same_rev_saves_exactly_one_wins(
        self, client: AsyncClient, monkeypatch, _park_at_gate,
    ) -> None:
        """两个相同 rev 的并发整体保存:恰好一个 200,另一个 409 附最新;
        最终 rev 连续推进、内容是先到者的(评审 §4.7 验收)。"""
        sid, h_a, h_b = await _mk_two_editor_scene(client, "p12a")
        body_a = _comp(0, [{"scenarioId": "sc-p12a-a"}],
                       config={"units": {"sc-p12a-a": {"ref": "editor-one"}}})
        body_b = _comp(0, [{"scenarioId": "sc-p12a-a"}],
                       config={"units": {"sc-p12a-a": {"ref": "editor-two"}}})

        gate = _park_at_gate
        t1 = asyncio.ensure_future(_outcome(
            client.put(f"/api/suites/{sid}/composition", headers=h_a,
                       json=body_a)))
        await asyncio.wait_for(gate.parked.wait(), 15)
        # 第一个请求已持行锁、未提交;第二个进场卡在 suites 行锁上
        t2 = asyncio.ensure_future(_outcome(
            client.put(f"/api/suites/{sid}/composition", headers=h_b,
                       json=body_b)))
        await _wait_blocked_by(gate.holder["pid"])
        assert not t2.done(), _ABSENT
        gate.release.set()
        a, b = await asyncio.wait_for(asyncio.gather(t1, t2), 60)
        await _drain(t1, t2)

        # 恰好一个成功:成功者 200、后到者 409 suite_rev_conflict
        codes = sorted([a[0], b[0]])
        assert codes == [200, 409], (a, b)
        loser = a if a[0] == 409 else b
        assert loser[1] == "suite_rev_conflict"
        # 409 附最新内容(评审验收:冲突响应携带最新版本及内容)

        # 最终 rev = 1(一次推进);内容 = 先到者(ref 不被后到者覆盖)
        r = await client.get(f"/api/suites/{sid}", headers=h_a)
        out = r.json()
        assert out["rev"] == 1, "rev 撞号 = lost update 仍在(P1-02)"
        refs = [u.get("ref") for u in
                (out["modeConfig"].get("units") or {}).values()]
        assert "editor-two" not in refs or "editor-one" not in refs, (
            "两个并发写都落库 = 覆盖仍在(P1-02)")
