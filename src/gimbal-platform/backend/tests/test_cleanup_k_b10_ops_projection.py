"""B10(第 0 期):effective_permissions 的平台角色判定改走表 A 单源
(``has_capability(user, "ops.write")``),原先靠角色字面量元组算出的
is_ops 所给的行为保持不变 —— 本文件钉的就是「不变」:

* 普通项目管理员分支的 project.delete = ops.write:平台 admin / super_admin
  为真,平台普通用户为假;
* 平台 admin **非成员**不旁路:投影全假(接口面可见性在前,404);
* 公共项目的 project.govern = ops.write:非成员的 admin 同样为真;
* 私有空间只认所有者,平台角色不叠加;
* 逐格等价:与修复前的表达式 ``getattr(user, "role", None) in ("admin",
  "super_admin")`` 在「平台角色 × 容器 × 项目角色 × 状态 × 所有者」网格上
  同值。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from tests.helpers import role_headers

# 表 A 的三个权威角色(平台级)
_PLATFORM_ROLES = ("user", "admin", "super_admin")


def _project(kind: str, *, status: str = "active", owner_id: int = 1):
    return SimpleNamespace(id=10, kind=kind, status=status, is_default=False,
                           owner_id=owner_id)


def _perms(platform_role, project, my_role=None) -> dict[str, bool]:
    """effective_permissions 是纯函数(主体 × 容器 × 项目角色),不查库。"""
    from app.services.project_access import effective_permissions

    return effective_permissions(SimpleNamespace(id=7, role=platform_role),
                                 project, my_role)


@pytest.mark.parametrize("platform_role", ["admin", "super_admin"])
def test_project_admin_delete_projection_follows_ops_write(platform_role):
    """普通项目的项目管理员:平台 admin / super_admin 的 project.delete 为真。"""
    perms = _perms(platform_role, _project("normal"), my_role="admin")
    assert perms["project.delete"] is True


def test_project_admin_of_plain_user_cannot_delete():
    """对照:同一个项目管理员身份,平台普通用户的 project.delete 为假,
    其余管理员位不受影响。"""
    perms = _perms("user", _project("normal"), my_role="admin")
    assert perms["project.delete"] is False
    assert perms["project.read"] is True
    assert perms["project.member.manage"] is True
    assert perms["project.credential.manage"] is True


@pytest.mark.parametrize("platform_role", _PLATFORM_ROLES)
def test_platform_admin_non_member_has_empty_projection(platform_role):
    """平台 admin 非成员:普通项目上投影全假 —— 不因平台角色得到删除位。"""
    perms = _perms(platform_role, _project("normal"), my_role=None)
    assert not any(perms.values()), perms


@pytest.mark.parametrize("my_role", ["member", "user"])
def test_ops_write_does_not_grant_delete_below_project_admin(my_role):
    """ops.write 只在项目管理员分支生效:平台 admin 当开发者 / 只读成员,
    project.delete 仍为假。"""
    for platform_role in _PLATFORM_ROLES:
        perms = _perms(platform_role, _project("normal"), my_role=my_role)
        assert perms["project.delete"] is False, (platform_role, my_role)


def test_public_govern_follows_ops_write():
    """公共项目:project.govern = ops.write —— 非成员的 admin / super_admin
    同样为真;平台普通用户只读。"""
    for platform_role in ("admin", "super_admin"):
        perms = _perms(platform_role, _project("public"))
        assert perms == {"project.read": True, "project.govern": True,
                         "project.update": False, "project.delete": False,
                         "project.restore": False,
                         "project.member.manage": False,
                         "project.execute": False,
                         "project.content.write": False,
                         "project.credential.manage": False,
                         "project.token.manage": False}, platform_role
    perms = _perms("user", _project("public"))
    assert perms["project.read"] is True and perms["project.govern"] is False


@pytest.mark.parametrize("platform_role", _PLATFORM_ROLES)
def test_private_space_ignores_platform_role(platform_role):
    """私有空间只认所有者:平台 admin 不是所有者时投影全假;是所有者时
    不因平台角色多出任何位(与平台普通用户同值)。"""
    assert not any(_perms(platform_role, _project("private")).values())
    owner = _perms(platform_role, _project("private", owner_id=7))
    assert owner == _perms("user", _project("private", owner_id=7))


def test_equivalent_to_pre_fix_expression(monkeypatch):
    """逐格等价:把单源判定换成修复前的字面量元组表达式当参照,新旧实现
    在网格上同值(含表 A 未登记的角色取值 None / 空串)。"""
    from app.services import project_access as pa

    def pre_fix(user, cap: str) -> bool:
        return getattr(user, "role", None) in ("admin", "super_admin")

    cells = [(role, kind, my_role, status, owner_id)
             for role in (*_PLATFORM_ROLES, None, "")
             for kind in ("private", "public", "normal")
             for my_role in (None, "admin", "member", "user")
             for status in ("active", "archived", "deleting")
             for owner_id in (7, 1)]

    def at(cell):
        role, kind, my_role, status, owner_id = cell
        return _perms(role, _project(kind, status=status, owner_id=owner_id),
                      my_role)

    monkeypatch.setattr(pa, "has_capability", pre_fix)
    reference = {cell: at(cell) for cell in cells}
    monkeypatch.undo()
    # 参照不是空转:网格上两处 is_ops 消费点都取到过真
    assert any(p["project.delete"] for p in reference.values())
    assert any(p["project.govern"] for p in reference.values())
    for cell in cells:
        assert at(cell) == reference[cell], cell


async def test_delete_projection_through_context_endpoint(client: AsyncClient):
    """接口面:平台 admin 非成员看不到项目(context 404,投影无从旁路);
    进项目当项目管理员后 project.delete 为真,平台普通用户的项目管理员
    为假;平台 admin 只当开发者时为假。"""
    h_admin = await role_headers(client, "k_b10_adm", role="admin")
    h_super = await role_headers(client, "k_b10_sup", role="super_admin")
    h_dev = await role_headers(client, "k_b10_dev", role="admin")
    h_pa = await role_headers(client, "k_b10_pa", role="user")

    async def uid(h: dict) -> int:
        me = await client.get("/api/auth/me", headers=h)
        return me.json()["user"]["id"]

    r = await client.post("/api/projects", headers=h_admin, json={
        "name": "k-b10-proj", "description": "",
        "firstAdminUserId": await uid(h_pa)})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]

    # 平台 admin 非成员:可见性先行 —— 404,拿不到任何投影
    for h in (h_admin, h_super, h_dev):
        r = await client.get(f"/api/projects/{pid}/context", headers=h)
        assert r.status_code == 404, r.text

    for h, role in ((h_admin, "admin"), (h_super, "admin"), (h_dev, "member")):
        r = await client.post(f"/api/projects/{pid}/members", headers=h_pa,
                              json={"userId": await uid(h), "role": role})
        assert r.status_code == 201, r.text

    async def perms_of(h: dict) -> dict:
        r = await client.get(f"/api/projects/{pid}/context", headers=h)
        assert r.status_code == 200, r.text
        return r.json()["effectivePermissions"]

    perms_pa = await perms_of(h_pa)
    assert perms_pa["project.delete"] is False
    for h in (h_admin, h_super):
        assert await perms_of(h) == {**perms_pa, "project.delete": True}
    perms_dev = await perms_of(h_dev)
    assert perms_dev["project.delete"] is False
    assert perms_dev["project.content.write"] is True
