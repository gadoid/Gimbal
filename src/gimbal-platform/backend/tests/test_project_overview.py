"""概览属性 / 只读绑定面(0079;docs/project_view/项目概览设计方案-V1.2.md)。

* ``GET /projects/{id}/bindings``:读门 = 项目可见(成员可读,外人
  统一 404 不泄露);平铺 items,前端按 category 分组渲染右栏三区块。
* ``GET /projects/{id}`` 详情补 ``createdAt`` / ``createdBy``:
  ``__platform__`` 哨兵归一「平台」;直插项目 created_by 空 → 空串。
"""
from __future__ import annotations

from httpx import AsyncClient

from .helpers import (
    http_public_project_id,
    mk_normal_project,
    register_and_login,
)


async def _seed_bindings(project_id: int) -> None:
    from app.core import db as db_module
    from app.models.project_binding import ProjectBinding

    async with db_module.SessionLocal() as db:
        db.add_all([
            ProjectBinding(
                project_id=project_id, category="service", name="Outline",
                detail="项目知识库 · Collection",
                url="https://example.com/outline", sort_order=0),
            ProjectBinding(
                project_id=project_id, category="document",
                name="接入指南", detail="Outline · Document",
                url="https://example.com/guide", sort_order=0),
            ProjectBinding(
                project_id=project_id, category="link", name="联调环境",
                detail=None, url="http://example.com/staging",
                sort_order=1),
        ])
        await db.commit()


async def test_bindings_member_read_and_outsider_404(
        client: AsyncClient):
    h = await register_and_login(client, "ov_admin")
    pid = await mk_normal_project("ov-bind", {"ov_admin": "admin"})
    await _seed_bindings(pid)

    r = await client.get(f"/api/projects/{pid}/bindings", headers=h)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    # 排序 = (category, sort_order, id):文档/链接/服务三区块各自整序
    assert [i["category"] for i in items] == [
        "document", "link", "service"]
    svc = next(i for i in items if i["category"] == "service")
    assert svc["name"] == "Outline"
    assert svc["url"] == "https://example.com/outline"
    assert svc["sortOrder"] == 0

    # 外人:统一 404,不泄露项目存在性(§6 与成员列表同口径)
    h_out = await register_and_login(client, "ov_outsider")
    r = await client.get(f"/api/projects/{pid}/bindings", headers=h_out)
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "not_found"


async def test_bindings_empty_project_returns_empty_list(
        client: AsyncClient):
    h = await register_and_login(client, "ov_admin2")
    pid = await mk_normal_project("ov-bind-empty", {"ov_admin2": "admin"})

    r = await client.get(f"/api/projects/{pid}/bindings", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["items"] == []


async def test_detail_created_fields_and_platform_label(
        client: AsyncClient):
    from sqlalchemy import select, update

    from app.core import db as db_module
    from app.models.project import Project
    from app.models.user import User

    h = await register_and_login(client, "ov_viewer")
    # 公共项目:created_by 指到 __platform__ 系统用户 → 归一「平台」
    # (该行生产由 0015 迁移种子;测试 fresh 链走 create_all,缺行自补)
    pub = await http_public_project_id(client, h)
    async with db_module.SessionLocal() as db:
        plat = (await db.execute(
            select(User).where(User.username == "__platform__")
        )).scalar_one_or_none()
        if plat is None:
            db.add(User(username="__platform__", display_name="__platform__",
                        password_hash="!", is_system=True))
            await db.flush()
            plat = (await db.execute(
                select(User).where(User.username == "__platform__")
            )).scalar_one()
        await db.execute(
            update(Project).where(Project.id == pub)
            .values(created_by=plat.id))
        await db.commit()

    r = await client.get(f"/api/projects/{pub}", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["createdAt"], "详情应返回 createdAt"
    assert body["createdBy"] == "平台"

    # 直插普通项目(无 created_by)→ createdBy 空串(前端显示「未知」)
    pid = await mk_normal_project("ov-plain", {"ov_viewer": "member"})
    r = await client.get(f"/api/projects/{pid}", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["createdAt"]
    assert body["createdBy"] == ""

    # created_by 指向真实用户 → 显示名(display_name 缺省回落 username)
    async with db_module.SessionLocal() as db:
        viewer_id = (await db.execute(
            select(User.id).where(User.username == "ov_viewer")
        )).scalar_one()
        await db.execute(
            update(Project).where(Project.id == pid)
            .values(created_by=viewer_id))
        await db.commit()
    r = await client.get(f"/api/projects/{pid}", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["createdBy"] == "ov_viewer"
