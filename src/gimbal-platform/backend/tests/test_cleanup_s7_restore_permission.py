"""清理包 S7(补全)· ``project.restore`` 能力位。

authz 实现评审 S7:归档项目无法从界面恢复。第一轮让恢复按钮改读
``project.delete`` 位 —— 但普通项目上该位还要求 ops.write,不带运维权限的
项目管理员归档了自己的项目后,接口允许恢复、界面没有入口。表 C 对
``project.restore`` 的定义是终值(私有空间属主 / 普通项目管理员,仅 archived
为真);本文件钉住后端投影按此求值,且与 restore 端点的管理门同判。
"""
from __future__ import annotations

from app.core import db as db_module
from sqlalchemy import text

from .helpers import mk_normal_project, role_headers


async def _perms(client, headers, pid: int) -> dict:
    r = await client.get(f"/api/projects/{pid}/context", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["effectivePermissions"]


async def test_project_admin_without_ops_write_gets_restore_only_when_archived(
    client,
):
    padm = await role_headers(client, "s7_padm", role="user")   # 无 ops.write
    await role_headers(client, "s7_pmem", role="user")
    await role_headers(client, "s7_pops", role="admin")        # 平台 admin,非成员管理员
    pid = await mk_normal_project("s7-restore", {
        "s7_padm": "admin", "s7_pmem": "member", "s7_pops": "member"})
    pmem = await role_headers(client, "s7_pmem", role="user")
    pops = await role_headers(client, "s7_pops", role="admin")

    before = await _perms(client, padm, pid)
    assert before["project.restore"] is False      # 活跃时无恢复可言
    assert before["project.delete"] is False       # 不带运维权限:delete 位为假

    r = await client.post(f"/api/projects/{pid}/archive", headers=padm)
    assert r.status_code == 200, r.text

    after = await _perms(client, padm, pid)
    assert after["project.restore"] is True
    assert after["project.update"] is False
    assert after["project.delete"] is False        # 前端此前借的位:仍为假
    # 成员没有恢复权,平台 admin 身份不加旁路 —— 与 restore 端点的管理门同判
    assert (await _perms(client, pmem, pid))["project.restore"] is False
    assert (await _perms(client, pops, pid))["project.restore"] is False
    r = await client.post(f"/api/projects/{pid}/restore", headers=pops)
    assert r.status_code == 403, r.text

    r = await client.post(f"/api/projects/{pid}/restore", headers=padm)
    assert r.status_code == 200, r.text
    assert (await _perms(client, padm, pid))["project.restore"] is False


async def test_private_space_owner_gets_restore_only_when_archived(client):
    h = await role_headers(client, "s7_owner", role="user")
    async with db_module.SessionLocal() as s:
        space = (await s.execute(text(
            "SELECT id FROM projects WHERE kind = 'private' AND is_default "
            "AND owner_id = (SELECT id FROM users WHERE username = 's7_owner')"
        ))).scalar_one()
    assert (await _perms(client, h, space))["project.restore"] is False

    # 默认空间不可经接口归档(它是新建场景的缺省落点),这里直接置归档态
    async with db_module.SessionLocal() as s:
        await s.execute(text(
            "UPDATE projects SET status = 'archived' WHERE id = :p"),
            {"p": space})
        await s.commit()

    perms = await _perms(client, h, space)
    assert perms["project.restore"] is True
    assert perms["project.update"] is False

    r = await client.post(f"/api/projects/{space}/restore", headers=h)
    assert r.status_code == 200, r.text
    assert (await _perms(client, h, space))["project.restore"] is False
