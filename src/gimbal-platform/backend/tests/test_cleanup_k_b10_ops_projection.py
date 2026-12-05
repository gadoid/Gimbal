"""B10(第 0 期):项目级投影里的平台角色只经表 A 读取。第 0 期修的是
``effective_permissions`` 里手写的 is_ops;授权体系切片 1g 起投影改读表 C
(``authz.project_behaviors()``,旧函数退役),本文件跟着换被测对象,钉的
仍是「不变」:

* 普通项目管理员分支的 project.delete = 项目管理员 ∧ ops.write:平台 admin /
  super_admin 为真,平台普通用户为假;
* 平台 admin **非成员**不旁路:投影全假(接口面可见性在前,404);
* 公共库上含平台角色的格(public.govern 等)对非成员的 admin 同样为真;
* 私有空间只认所有者,平台角色不叠加;
* 平台角色只在表 C 登记了平台能力的格上生效,能力清单只在表 A。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.authz import AuthzContext, Subject, project_behaviors
from httpx import AsyncClient

from tests.helpers import role_headers

# 表 A 的三个权威角色(平台级)
_PLATFORM_ROLES = ("user", "admin", "super_admin")
#: 公共库上直接命中平台角色的格(表 C 公共库列写 ``pa`` 或 ``row ∨ pa`` 的键):
#: 非成员的 admin 在这些键上为真;只写 ``row`` 的格在项目级投影里仍为假
_PUBLIC_PLATFORM_KEYS = frozenset({
    "member.manage", "carry.write", "carry.batch.manage", "content.delete",
    "content.unpublish", "content.transfer", "public.govern"})
#: 公共库的全员基线:可读 + 公共 Carry 只读(表 C 公共库列不带角色的格)
_PUBLIC_BASELINE = frozenset({"project.read", "carry.read"})


def _project(kind: str, *, status: str = "active", owner_id: int = 1):
    return SimpleNamespace(id=10, kind=kind, status=status, is_default=False,
                           owner_id=owner_id)


def _perms(platform_role, project, my_role=None) -> dict[str, bool]:
    """项目级投影是纯函数(主体 × 容器 × 项目角色),不查库。"""
    return project_behaviors(
        Subject(id=7, platform_role=platform_role), project,
        AuthzContext(project_roles={project.id: my_role} if my_role else {},
                     private_project_ids=frozenset(), public_project_id=None))


@pytest.mark.parametrize("platform_role", ["admin", "super_admin"])
def test_project_admin_delete_projection_needs_ops_write(platform_role):
    """普通项目的项目管理员:平台 admin / super_admin 的 project.delete 为真。"""
    perms = _perms(platform_role, _project("normal"), my_role="admin")
    assert perms["project.delete"] is True


def test_project_admin_of_plain_user_cannot_delete():
    """对照:同一个项目管理员身份,平台普通用户的 project.delete 为假,
    其余管理员位不受影响。"""
    perms = _perms("user", _project("normal"), my_role="admin")
    assert perms["project.delete"] is False
    assert perms["project.read"] is True
    assert perms["member.manage"] is True
    assert perms["credential.manage"] is True


@pytest.mark.parametrize("platform_role", _PLATFORM_ROLES)
def test_platform_admin_non_member_has_empty_projection(platform_role):
    """平台 admin 非成员:普通项目上投影全假 —— 不因平台角色得到任何位。"""
    perms = _perms(platform_role, _project("normal"), my_role=None)
    assert not any(perms.values()), perms


@pytest.mark.parametrize("my_role", ["member", "user"])
def test_ops_write_does_not_grant_delete_below_project_admin(my_role):
    """ops.write 只在项目管理员那一格生效:平台 admin 当开发者 / 只读成员,
    project.delete 仍为假。"""
    for platform_role in _PLATFORM_ROLES:
        perms = _perms(platform_role, _project("normal"), my_role=my_role)
        assert perms["project.delete"] is False, (platform_role, my_role)


def test_public_platform_cells_follow_ops_write():
    """公共库:含平台角色的格(public.govern 等)= ops.write —— 非成员的
    admin / super_admin 同样为真;平台普通用户只剩全员基线位。"""
    want = _PUBLIC_BASELINE | _PUBLIC_PLATFORM_KEYS
    for platform_role in ("admin", "super_admin"):
        perms = _perms(platform_role, _project("public"))
        assert {k for k, v in perms.items() if v} == want, platform_role
    plain = _perms("user", _project("public"))
    assert {k for k, v in plain.items() if v} == _PUBLIC_BASELINE, plain


@pytest.mark.parametrize("platform_role", _PLATFORM_ROLES)
def test_private_space_ignores_platform_role(platform_role):
    """私有空间只认所有者:平台 admin 不是所有者时投影全假;是所有者时
    不因平台角色多出任何位(与平台普通用户同值)。"""
    assert not any(_perms(platform_role, _project("private")).values())
    owner = _perms(platform_role, _project("private", owner_id=7))
    assert owner == _perms("user", _project("private", owner_id=7))


def test_platform_role_only_grants_registered_platform_cells():
    """平台角色只在表 C 登记了平台能力的格上生效:同一个项目成员身份,
    把平台角色从普通用户换成 admin / super_admin,变真的键必须都是该容器
    「含平台角色的格」(PLATFORM_ROLE_CELLS,另与人工审定的快照对拍)。"""
    from app.authz.behaviors import PLATFORM_ROLE_CELLS

    cells = [(kind, my_role, status, owner_id)
             for kind in ("private", "public", "normal")
             for my_role in (None, "admin", "member", "user")
             for status in ("active", "archived", "deleting")
             for owner_id in (7, 1)]
    for kind, my_role, status, owner_id in cells:
        proj = _project(kind, status=status, owner_id=owner_id)
        base = _perms("user", proj, my_role)
        registered = {c.rsplit(".", 1)[0] for c in PLATFORM_ROLE_CELLS
                      if c.endswith(f".{kind}")}
        for role in ("admin", "super_admin"):
            gained = {k for k, v in _perms(role, proj, my_role).items()
                      if v and not base[k]}
            assert gained <= registered, (kind, my_role, status, owner_id,
                                          role, gained)


def test_platform_role_is_read_through_table_a(monkeypatch):
    """能力清单只在表 A:把表 A 的 ops.write 收窄到 super_admin,admin 在
    平台格上的位随之消失,super_admin 不受影响(实现里没有角色字面量)。"""
    from app.authz import behaviors

    monkeypatch.setattr(behaviors, "CAPABILITIES", {
        **behaviors.CAPABILITIES, "ops.write": frozenset({"super_admin"})})
    assert _perms("admin", _project("normal"), my_role="admin")["project.delete"] is False
    assert _perms("super_admin", _project("normal"),
                  my_role="admin")["project.delete"] is True
    assert _perms("admin", _project("public"))["public.govern"] is False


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
    assert perms_dev["content.write"] is True
