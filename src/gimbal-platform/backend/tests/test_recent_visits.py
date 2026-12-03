"""recent-visits(DP-03 轻量版,2026-12-02)。

契约:
- 写可见性先决:不可见/不存在 404 且**不落行**(不泄露存在性);
- upsert:重复访问 visit_count 累加、visited_at 刷新;
- 读侧已删/失权对象**静默剔除**(撤权用例 = AC「撤权后不返回」);
- 每主体 200 条裁剪(写路径顺带);kind 过滤与 limit 钳制。

写点(P1)= App.vue 项目分支(kind=project);scenario/suite 等 kind
的端到端写点随消费页接入,此处用 ORM 直插构造读侧失权场景。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core import db as db_module
from app.models.recent_visit import RecentVisit
from app.services import visit_store

from .helpers import mk_normal_project, register_and_login, role_headers


async def test_visit_visible_project_and_upsert(client):
    h = await register_and_login(client, "rv_u1", "pw123456")
    other = await role_headers(client, "rv_o1", role="user")
    r = await client.post("/api/projects", headers=h,
                         json={"name": "rv-priv", "kind": "private"})
    pid = r.json()["id"]

    r = await client.post("/api/me/visits", headers=h,
                          json={"kind": "project", "objectId": str(pid)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["projectId"] == pid and body["visitCount"] == 1

    # 重复访问 = 累加(是统计不是错误;客户端 60s 去抖只是省请求)
    r = await client.post("/api/me/visits", headers=h,
                          json={"kind": "project", "objectId": str(pid)})
    assert r.status_code == 200 and r.json()["visitCount"] == 2

    # 非属主对私有空间 → 404 且不落行(不泄露存在性)
    r = await client.post("/api/me/visits", headers=other,
                          json={"kind": "project", "objectId": str(pid)})
    assert r.status_code == 404, r.text
    r = await client.get("/api/me/recent-visits", headers=other,
                         params={"kind": "project"})
    assert r.json() == []

    # 读面:标题与归属
    r = await client.get("/api/me/recent-visits", headers=h)
    assert r.status_code == 200, r.text
    items = r.json()
    assert items and items[0]["kind"] == "project"
    assert items[0]["objectId"] == str(pid)
    assert items[0]["title"] == "rv-priv"
    assert items[0]["projectId"] == pid


async def test_read_side_revoked_access_silently_dropped(client):
    """撤权后读面不返回该条目(可见性复核在 list 逐条)。"""
    # rv_a2 只需存在(mk_normal_project 的成员前置),其头不再使用
    await role_headers(client, "rv_a2", role="user")
    mem = await role_headers(client, "rv_m2", role="user")
    pid = await mk_normal_project(
        "rv-norm", {"rv_a2": "admin", "rv_m2": "member"})

    r = await client.post("/api/me/visits", headers=mem,
                         json={"kind": "project", "objectId": str(pid)})
    assert r.status_code == 200, r.text

    # 被移出成员 → 读面静默剔除(不 404 整表,也不透出失权对象)
    from app.models.project import ProjectMember
    from app.models.user import User
    from sqlalchemy import delete, select
    async with db_module.SessionLocal() as db:
        uid = (await db.execute(select(User.id).where(
            User.username == "rv_m2"))).scalar_one()
        await db.execute(delete(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == uid))
        await db.commit()

    r = await client.get("/api/me/recent-visits", headers=mem)
    assert r.status_code == 200, r.text
    assert all(i["objectId"] != str(pid) for i in r.json())


async def test_prune_keeps_latest_200(client):
    """每主体 200 条裁剪:直插 205 条 → 一次写触发 → 恰 200。"""
    h = await register_and_login(client, "rv_u3", "pw123456")
    async with db_module.SessionLocal() as db:
        from app.models.user import User
        from sqlalchemy import select
        uid = (await db.execute(select(User.id).where(
            User.username == "rv_u3"))).scalar_one()
        # 陈旧行(visited_at 递增,直插绕过应用层校验只为构造体量)。时间戳
        # 显式取自应用侧同一时钟(datetime.now(UTC)),与新访问行同源 ——
        # 混入库时钟(列的 server_default)时「最新一行」的判定取决于库与
        # 应用的钟差(可达数秒),新行会被当成最旧而首个被裁。
        base = datetime.now(UTC)
        db.add_all(RecentVisit(
            principal_id=uid, kind="project", object_id=f"old-{i}",
            project_id=None, visit_count=1,
            visited_at=base - timedelta(seconds=205 - i))
            for i in range(205))
        await db.commit()

    r = await client.post("/api/projects", headers=h,
                          json={"name": "rv-priv3", "kind": "private"})
    pid = r.json()["id"]
    r = await client.post("/api/me/visits", headers=h,
                          json={"kind": "project", "objectId": str(pid)})
    assert r.status_code == 200, r.text

    async with db_module.SessionLocal() as db:
        from sqlalchemy import func as sa_func
        n = (await db.execute(
            select(sa_func.count()).select_from(RecentVisit).where(
                RecentVisit.principal_id == uid))).scalar_one()
        objs = set((await db.execute(
            select(RecentVisit.object_id).where(
                RecentVisit.principal_id == uid))).scalars().all())
    assert n == visit_store.KEEP_PER_PRINCIPAL
    # 206 → 200:裁掉的是最旧的 6 行;新访问行在场
    assert str(pid) in objs
    assert "old-0" not in objs and "old-5" not in objs
    assert "old-6" in objs


async def test_orm_insert_without_timestamp_uses_app_clock(client):
    """ORM 直插不带 visited_at → 落应用时钟(与 record_visit 同源),不落
    库时钟:裁剪排序不因库 / 应用钟差而翻转。"""
    await register_and_login(client, "rv_u5", "pw123456")
    before = datetime.now(UTC)
    async with db_module.SessionLocal() as db:
        from app.models.user import User
        from sqlalchemy import select
        uid = (await db.execute(select(User.id).where(
            User.username == "rv_u5"))).scalar_one()
        db.add(RecentVisit(principal_id=uid, kind="project",
                           object_id="clk-1", project_id=None,
                           visit_count=1))
        await db.flush()
        after = datetime.now(UTC)
        got = (await db.execute(select(RecentVisit.visited_at).where(
            RecentVisit.object_id == "clk-1"))).scalar_one()
        await db.commit()
    assert before <= got <= after


async def test_kind_filter_limit_and_bad_kind(client):
    h = await register_and_login(client, "rv_u4", "pw123456")
    r = await client.post("/api/projects", headers=h,
                          json={"name": "rv-priv4", "kind": "private"})
    pid = r.json()["id"]
    assert (await client.post(
        "/api/me/visits", headers=h,
        json={"kind": "project", "objectId": str(pid)})).status_code == 200

    r = await client.get("/api/me/recent-visits", headers=h,
                         params={"kind": "scenario"})
    assert r.status_code == 200 and r.json() == []

    r = await client.get("/api/me/recent-visits", headers=h,
                         params={"limit": 1})
    assert len(r.json()) == 1

    r = await client.post("/api/me/visits", headers=h,
                          json={"kind": "widget", "objectId": "1"})
    assert r.status_code == 422, r.text
    r = await client.get("/api/me/recent-visits", headers=h,
                         params={"kind": "widget"})
    assert r.status_code == 422, r.text
