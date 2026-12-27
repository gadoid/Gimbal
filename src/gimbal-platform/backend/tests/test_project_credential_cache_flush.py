"""项目凭证写面的缓存失效时机(2026-12-26 第四轮评审 P2-01)。

个人凭证的新建 / 设默认 / 修改 / 删除都在「提交前后各同步清一次」;项目凭证
此前是 提交 → refresh → _after_write → 清缓存 —— refresh 等待期间发起的查询,
数据库里默认账户已经是新的那一行,用的还是旧账户的登录态,接口完整返回才恢复。
创建 / 修改 / 设默认 / 删除都改成提交前后各清一次(都先于 refresh 与审计)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models import Environment
from app.services import query_view_runner as run
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .helpers import role_headers


async def _project_with_admin(client, name: str) -> tuple[dict[str, str], int]:
    from tests.helpers import mk_normal_project

    headers = await role_headers(client, name, role="user")
    return headers, await mk_normal_project(name, members={name: "admin"})


async def _default_env() -> int:
    async with db_module.SessionLocal() as db:
        env = (await db.execute(
            select(Environment.id).where(Environment.name == "测试"))
        ).scalar_one_or_none()
        if env is None:
            db.add(Environment(name="测试", is_default=True))
            await db.commit()
            env = (await db.execute(
                select(Environment.id).where(Environment.name == "测试"))
            ).scalar_one()
        return env


def _pool_cache_left(pid: int) -> set:
    """项目池键 (请求人, 条目名, 池) 上还留着的:登录态 / 401 名单 / 行集。"""
    live = {k for k in run._cred_sessions
            if isinstance(k, tuple) and len(k) == 3 and k[2] == pid}
    dead = {f"dead:{k}" for k in run._cred_dead
            if isinstance(k, tuple) and len(k) == 3 and k[2] == pid}
    rows = {f"rows:{k}" for k in run._cache._data
            if isinstance(k, tuple) and len(k) == 3
            and isinstance(k[2], tuple) and len(k[2]) == 3 and k[2][2] == pid}
    return live | dead | rows


def _seed_pool_cache(pid: int) -> None:
    key = (1, "qa", pid)

    class _S:
        token = "tok"

    run._cred_sessions[key] = _S()
    run._cred_dead.add(key)
    run._cache.put(("v", None, key), ([{"a": 1}], False), run._now_iso())


async def test_project_credential_writes_flush_pool_cache_before_refresh(
    client, monkeypatch,
) -> None:
    """提交后的行 refresh 之时,项目池的查询面缓存必须已经清空(四路写面)。
    写入提交之前的 refresh(过门 / 取行)看到旧缓存是正常的,断言只看提交后那一次。"""
    headers, pid = await _project_with_admin(client, "pc_flush")
    env = await _default_env()
    run.reset_state_for_tests()
    seen: list[set] = []
    orig_refresh = AsyncSession.refresh

    async def spy_refresh(self, instance, *a, **kw):
        seen.append(_pool_cache_left(pid))
        return await orig_refresh(self, instance, *a, **kw)

    monkeypatch.setattr(AsyncSession, "refresh", spy_refresh)
    base = f"/api/projects/{pid}/credentials"
    try:
        ops: list[tuple[str, object]] = []
        _seed_pool_cache(pid)
        seen.clear()
        r = await client.post(base, headers=headers, json={
            "system": "fin", "envId": env, "username": "pf-u1",
            "password": "pw123456"})
        assert r.status_code == 201, r.text
        first = r.json()["id"]
        # 写入提交之前的 refresh(过门 / 取行时)看到旧缓存是正常的;看的是提交后那一次
        assert seen and not seen[-1], "新建:提交后那一次行 refresh 之时缓存应已清空"

        r = await client.post(base, headers=headers, json={
            "system": "fin", "envId": env, "username": "pf-u2",
            "password": "pw123456"})
        assert r.status_code == 201, r.text
        second = r.json()["id"]

        async def patch():
            return await client.patch(
                f"{base}/{second}", headers=headers,
                json={"accountFields": {"orgNo": "X-2"}})

        async def set_default():
            return await client.post(
                f"{base}/{second}/default", headers=headers)

        async def delete():
            return await client.delete(f"{base}/{first}", headers=headers)

        ops = [("修改", patch), ("设默认", set_default), ("删除", delete)]
        for label, call in ops:
            _seed_pool_cache(pid)
            seen.clear()
            resp = await call()
            assert resp.status_code in (200, 204), resp.text
            if label == "删除":
                continue        # 删除不 refresh 行;缓存为空由 finally 之后的断言兜
            assert seen, f"{label}:提交后 refresh 过行"
            assert not seen[-1], f"{label}:提交后那一次行 refresh 之时缓存应已清空"
        assert not _pool_cache_left(pid), "删除:接口返回后缓存清空"
    finally:
        run.reset_state_for_tests()
