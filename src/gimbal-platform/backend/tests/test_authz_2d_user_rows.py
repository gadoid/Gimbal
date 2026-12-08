"""授权体系切片 2d:平台用户行能力位 ↔ 用户管理端点的一致性,表 D 的平台角色规则。

用户列表与单行回包每行下发 ``capabilities`` / ``grantableRoles`` / ``blockedReason``,
与 ``PATCH /users/{id}``、``DELETE /users/{id}`` 在应用层判的是同一组表 D 函数
(``app.authz.grants`` 的平台角色三行)。同源不能只靠读代码,两个方向都要真打端点:

* **位为真 ⇒ 端点放行**:列表说能改角色、能停用、能删、能重置的,照着做不得被拒;
* **位为假 ⇒ 端点拒绝**:列表说不能的,照着做必被拒(409 / 403,不会悄悄成功)。

末位保护按**在职**的用户管理者数,而且是全平台一次查询、不分页 —— 前端此前按
当前页的行数估,跨页会误判(A4(②):停用的超管不占名额、也拦不住别人)。
资源约束(该用户是某些普通项目的最后一个有效项目管理员)不进位,由端点回 409
``user_last_project_admin``,在 test_cleanup_u_user_disposal 等处有自己的用例。
"""
from __future__ import annotations

import ast
import inspect
import textwrap
from pathlib import Path
from typing import get_args

from app.authz import grants as G
from app.core import db as db_module
from app.models.user import User
from app.routers import users as users_router
from app.schemas.user import UserCapabilities, UserPatchIn
from sqlalchemy import select

from tests.helpers import role_headers

_SUPER, _OPS, _USER = "super_admin", "admin", "user"
_ALL_ROLES = [_USER, _OPS, _SUPER]
_BITS = ("editProfile", "setRole", "deactivate", "activate", "delete",
         "resetPassword")


def _bits(**on) -> dict[str, bool]:
    out = dict.fromkeys(_BITS, False)
    out.update(on)
    return out


def _manage(**on) -> dict[str, bool]:
    """超管看别人那一行:除「启用」外的管理位全真(目标在职时没有启用)。"""
    out = _bits(editProfile=True, setRole=True, deactivate=True, delete=True,
                resetPassword=True)
    out.update(on)
    return out


def _code(r) -> tuple[int, int | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _ids(*names: str) -> tuple[int, ...]:
    async with db_module.SessionLocal() as s:
        out = []
        for name in names:
            out.append((await s.execute(select(User.id).where(
                User.username == name))).scalar_one())
        return tuple(out)


async def _rows(client, h: dict, **params) -> dict[int, dict]:
    r = await client.get("/api/users", headers=h, params=params or None)
    assert r.status_code == 200, r.text
    return {row["id"]: row for row in r.json()["items"]}


async def _role_of(uid: int) -> str:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.role).where(User.id == uid))).scalar_one()


# ── 能力位 ↔ 端点 ─────────────────────────────────────────────────────

async def test_the_lone_super_admin_sees_per_row_bits_and_the_endpoints_agree(
        client):
    """唯一的在职超管看列表:自己那一行改不了角色、停用不了、删除不了,可授角色
    只剩现角色并给出原因;别人的行全部可做。位为假的三个动作端点全拒,位为真的
    每个位各真打一次;单行回包与详情同形。"""
    root = await role_headers(client, "d2_lone_root", role=_SUPER)
    await role_headers(client, "d2_lone_ops", role=_OPS)
    await role_headers(client, "d2_lone_user")
    root_id, ops_id, user_id = await _ids("d2_lone_root", "d2_lone_ops", "d2_lone_user")

    rows = await _rows(client, root)
    assert set(rows) == {root_id, ops_id, user_id}, "系统账号不出现在列表里"
    mine = rows[root_id]
    assert mine["capabilities"] == _bits(editProfile=True, resetPassword=True)
    assert mine["grantableRoles"] == [_SUPER]
    assert mine["blockedReason"] == G.BLOCKED_REASONS["valid_manager_remains"]
    for uid in (ops_id, user_id):
        assert rows[uid]["capabilities"] == _manage(), rows[uid]
        assert rows[uid]["grantableRoles"] == _ALL_ROLES
        assert rows[uid]["blockedReason"] is None

    base = f"/api/users/{root_id}"
    # 位为假 → 拒绝:降级自己 409(末位)、停用自己 409(判序:末位保护先于
    # 「自改面」的 403)、删除自己 409
    assert _code(await client.patch(base, headers=root,
                                    json={"role": _OPS})) == (409, 4092)
    assert _code(await client.patch(base, headers=root,
                                    json={"is_active": False})) == (409, 4092)
    assert _code(await client.delete(base, headers=root)) == (409, 4091)
    assert await _role_of(root_id) == _SUPER
    # 把末位改成现角色:可授角色里有它,照旧放行(与改前一致)
    r = await client.patch(base, headers=root, json={"role": _SUPER})
    assert r.status_code == 200, r.text

    # 位为真 → 放行:六个位各真打一次
    r = await client.patch(f"/api/users/{ops_id}", headers=root,
                           json={"display_name": "运营甲"})
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == _manage()          # 单行回包同形
    assert r.json()["grantableRoles"] == _ALL_ROLES
    r = await client.patch(f"/api/users/{user_id}", headers=root,
                           json={"role": _SUPER})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/users/{user_id}/reset-password", headers=root)
    assert r.status_code == 200 and r.json()["new_password"], r.text
    r = await client.patch(f"/api/users/{ops_id}", headers=root,
                           json={"is_active": False})    # deactivate
    assert r.status_code == 200 and r.json()["is_active"] is False, r.text
    assert r.json()["capabilities"] == {**_manage(), "deactivate": False,
                                        "activate": True}
    r = await client.patch(f"/api/users/{ops_id}", headers=root,
                           json={"is_active": True})     # activate
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"]["activate"] is False
    r = await client.get(f"/api/users/{ops_id}", headers=root)   # 详情同形
    assert r.status_code == 200 and r.json()["capabilities"] == _manage()
    assert (await client.delete(f"/api/users/{ops_id}", headers=root)).status_code == 204

    # 另有一名在职超管之后,原先被末位保护挡住的位回来
    rows = await _rows(client, root)
    assert rows[root_id]["capabilities"] == _bits(
        editProfile=True, setRole=True, resetPassword=True)
    assert rows[root_id]["grantableRoles"] == _ALL_ROLES
    assert rows[root_id]["blockedReason"] is None


async def test_a_deactivated_manager_takes_no_seat_and_blocks_nobody(client):
    """停用的超管不占名额:可以降、可以删;他挡不住别人。降级不要求目标在职。"""
    root = await role_headers(client, "d2_off_root", role=_SUPER)
    await role_headers(client, "d2_off_ghost", role=_SUPER)
    root_id, ghost_id = await _ids("d2_off_root", "d2_off_ghost")
    # 两名在职超管:互相都动得了
    rows = await _rows(client, root)
    assert rows[root_id]["capabilities"] == _bits(
        editProfile=True, setRole=True, resetPassword=True)
    assert rows[ghost_id]["capabilities"] == _manage()
    # 不是末位了,停用自己轮到「自改面」拒:位为假 → 403
    assert _code(await client.patch(f"/api/users/{root_id}", headers=root,
                                    json={"is_active": False})) == (403, 4032)

    r = await client.patch(f"/api/users/{ghost_id}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text
    ghost = (await _rows(client, root))[ghost_id]
    # 已停用的行:只有「启用」,没有「停用」;仍可降、可删(不减员)
    assert ghost["capabilities"] == _manage(deactivate=False, activate=True)
    assert ghost["grantableRoles"] == _ALL_ROLES and ghost["blockedReason"] is None

    assert (await client.patch(f"/api/users/{ghost_id}", headers=root,
                               json={"role": _USER})).status_code == 200
    assert await _role_of(ghost_id) == _USER
    # 停用的普通用户:可删
    assert (await client.delete(f"/api/users/{ghost_id}",
                                headers=root)).status_code == 204
    # 此后 root 又是末位在职超管
    assert (await _rows(client, root))[root_id]["capabilities"]["setRole"] is False


async def test_the_manager_count_is_global_not_per_page(client):
    """末位计数不分页:另一名在职超管在别的页上,这一页的行照样按「有两名」
    下发;反之在只有自己一名时,后面几页的行也都带着自己的位。"""
    root = await role_headers(client, "d2_page_root", role=_SUPER)
    for i in range(5):
        await role_headers(client, f"d2_page_u{i}")
    others = await _ids(*(f"d2_page_u{i}" for i in range(5)))
    root_id = (await _ids("d2_page_root"))[0]
    # 只有 root 一名在职超管:三页里别人的行全部可管
    pages = [await _rows(client, root, page=p, page_size=3) for p in (1, 2, 3)]
    seen = {uid for page in pages for uid in page}
    assert seen == set(others) | {root_id}
    for page in pages:
        for uid, row in page.items():
            if uid in others:
                assert row["capabilities"] == _manage(), (uid, row)

    # 第二名在职超管落在最后一页
    await role_headers(client, "d2_page_late", role=_SUPER)
    late_id = (await _ids("d2_page_late"))[0]
    first = await _rows(client, root, page=1, page_size=3)
    last = await _rows(client, root, page=3, page_size=3)
    assert root_id in first and late_id not in first and late_id in last
    # 第一页上 root 自己那一行:另一名在别的页,位按全平台计数回来
    assert first[root_id]["capabilities"]["setRole"] is True
    assert first[root_id]["grantableRoles"] == _ALL_ROLES
    assert first[root_id]["blockedReason"] is None
    assert last[late_id]["capabilities"] == _manage()
    assert (await client.patch(f"/api/users/{root_id}", headers=root,
                               json={"role": _OPS})).status_code == 200


async def test_managers_without_users_manage_get_only_self_service(client):
    """技术运营(admin)看得到列表但管不了用户:别人的行一个位都没有、不给原因;
    本人那一行只有改资料与重置密码两个自助位。端点逐条对上。"""
    await role_headers(client, "d2_ops_root", role=_SUPER)
    ops = await role_headers(client, "d2_ops_me", role=_OPS)
    await role_headers(client, "d2_ops_user")
    root_id, ops_id, user_id = await _ids("d2_ops_root", "d2_ops_me", "d2_ops_user")

    rows = await _rows(client, ops)
    for uid in (root_id, user_id):
        assert rows[uid]["capabilities"] == _bits()
        assert rows[uid]["grantableRoles"] == [] and rows[uid]["blockedReason"] is None
    assert rows[ops_id]["capabilities"] == _bits(editProfile=True,
                                                 resetPassword=True)

    # 位为假 → 拒绝
    assert _code(await client.patch(f"/api/users/{user_id}", headers=ops,
                                    json={"display_name": "x"})) == (403, 4032)
    assert _code(await client.patch(f"/api/users/{ops_id}", headers=ops,
                                    json={"role": _SUPER})) == (403, 4032)
    assert _code(await client.patch(f"/api/users/{ops_id}", headers=ops,
                                    json={"is_active": False})) == (403, 4032)
    assert _code(await client.post(f"/api/users/{user_id}/reset-password",
                                   headers=ops)) == (403, 4033)
    assert _code(await client.delete(f"/api/users/{user_id}", headers=ops)) \
        == (403, 4031)
    assert await _role_of(ops_id) == _OPS
    # 位为真 → 放行:两个自助位
    r = await client.patch(f"/api/users/{ops_id}", headers=ops,
                           json={"display_name": "运营乙"})
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == _bits(editProfile=True, resetPassword=True)
    assert (await client.post(f"/api/users/{ops_id}/reset-password",
                              headers=ops)).status_code == 200


# ── 结构守卫:端点读表 D,位出自同一组函数 ──────────────────────────────

def _calls(func, name: str) -> list[ast.Call]:
    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)
            and getattr(n.func, "id", getattr(n.func, "attr", None)) == name]


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def test_the_two_write_endpoints_read_the_platform_rules():
    """改角色 / 停用在 patch_user、删除在 delete_user:判的都是表 D 平台角色规则
    里登记的那个动作;模块里不再有第二份末位计数。"""
    patch, delete = users_router.patch_user, users_router.delete_user
    # 逐个数调用:断言「恰有一次」—— 只遍历找到的调用,调用被整个删掉时循环体
    # 一次都不执行,守卫就成了空话(变异 B11 抓到的洞)
    (demote,) = _calls(patch, "grantable_roles")
    assert {kw.arg for kw in demote.keywords} == {"grant_kind"}
    assert _names(demote) >= {"CHANGE", "PLATFORM_ROLE"}
    (stop,) = _calls(patch, "revoke_permits")
    assert _names(stop) >= {"PLATFORM_ROLE", "DEACTIVATE"}
    (remove,) = _calls(delete, "revoke_permits")
    assert _names(remove) >= {"PLATFORM_ROLE", "DELETE"}
    source = Path(users_router.__file__).read_text(encoding="utf-8")
    assert "_remaining_admins" not in source, "末位计数只留表 D 那一份"
    assert "roles_with" not in textwrap.dedent(
        inspect.getsource(patch)), "端点里不再自己判「谁算用户管理者」"
    # 「谁管得了用户」只在 _can_manage 一处判(切分守卫的计数只减不增)
    tree = ast.parse(source)
    gate_calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                  and getattr(n.func, "id", None) == "has_capability"]
    assert len(gate_calls) == 1
    assert [getattr(n.args[1], "value", None) for n in gate_calls] == ["users.manage"]


def test_every_user_face_builds_its_row_through_the_same_function():
    """列表、详情、创建、修改四个回包都经 ``_user_row``:位与端点出自同一组
    表 D 函数,没有哪一处自己拼。"""
    for func in (users_router.list_users, users_router.get_user,
                 users_router.create_user, users_router.patch_user):
        assert _calls(func, "_user_row"), func.__name__
    row = inspect.getsource(users_router._user_row)
    assert "user_actions(" in row and "grantable_roles" in row


def test_bits_and_role_whitelists_are_what_the_registry_says():
    """下发的位名 == 文档登记的六个;请求体能写的角色 == 表 D 平台角色规则的可授
    角色 == 表 A 的三种平台角色(前端按位名对拍,见 rowCaps.test.ts)。"""
    assert tuple(UserCapabilities.model_fields) == _BITS
    role_type = UserPatchIn.model_fields["role"].annotation      # Optional[Literal]
    literal = next(a for a in get_args(role_type) if a is not type(None))
    allowed = get_args(literal)
    assert allowed == G.PLATFORM_ROLES
    assert set(allowed) == set(G.rule(G.PLATFORM_ROLE, G.CHANGE).roles)
