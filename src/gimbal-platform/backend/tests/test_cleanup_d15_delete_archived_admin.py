"""D15(清理;按方案建议 A 先行落地,未经裁定 —— 撤销方式见方案文档附 F.4):
删除用户的预检扩到归档项目;停用路径不动。

修前:删除与停用的 409 预检都只看活跃项目。归档项目失去最后一名管理员
后,没有人能恢复它(恢复要项目管理员),也没有人能删除它(平台 admin 对
项目管理面无旁路)—— 内容永久冻结在库里。方案原建议两条路径都扩,但那
会把一种死局换成另一种:归档项目的唯一管理员若不配合交接,他的账号就
再也停用不了。取 A:删除不可逆,拦;停用可逆(重新启用该账号),不拦。

布景尽量走活路径:建项目 / 拉成员 / 归档 / 恢复 / 停用都是真实接口;
只有「删除管线中」这个状态没有接口能在测试里到达,直写库。
"""
import pytest
from sqlalchemy import update as sa_update

from app.core import db as db_module
from app.models.project import Project
from tests.helpers import login_user, mk_user_with_space

ROOT = "d15_root"


@pytest.fixture
async def root(client):
    """超管调用方:停用与删除用户都要 users.manage。"""
    await mk_user_with_space(ROOT, role="super_admin")
    return await login_user(client, ROOT, "x")


async def _user(client, username: str) -> dict[str, str]:
    """直插在职普通用户并登录 → Bearer 头。"""
    await mk_user_with_space(username, role="user")
    return await login_user(client, username, "x")


async def _uid_of(client, headers: dict) -> int:
    return (await client.get("/api/auth/me", headers=headers)).json()["user"]["id"]


async def _project(client, root_h: dict, name: str, admin_h: dict) -> int:
    """``admin_h`` 为首名(也是唯一一名)管理员的普通项目。"""
    r = await client.post("/api/projects", headers=root_h, json={
        "name": name, "kind": "normal",
        "firstAdminUserId": await _uid_of(client, admin_h)})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _add_member(client, admin_h: dict, pid: int, member_h: dict, role: str) -> None:
    r = await client.post(f"/api/projects/{pid}/members", headers=admin_h,
                          json={"userId": await _uid_of(client, member_h),
                                "role": role})
    assert r.status_code == 201, r.text


async def _archive(client, headers: dict, pid: int) -> None:
    r = await client.post(f"/api/projects/{pid}/archive", headers=headers)
    assert r.status_code == 200, r.text


async def _delete(client, root_h: dict, uid: int):
    return await client.delete(f"/api/users/{uid}", headers=root_h)


async def test_delete_blocked_when_sole_admin_of_archived_project(client, root):
    h_t = await _user(client, "d15_t1")
    pid = await _project(client, root, "归档·独管", h_t)
    await _archive(client, h_t, pid)
    t_id = await _uid_of(client, h_t)

    r = await _delete(client, root, t_id)
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "user_last_project_admin"
    assert det["projectIds"] == [pid]
    assert det["archivedProjectIds"] == [pid]
    assert "恢复" in det["message"]
    # 人还在:预检发生在任何处置写入之前
    assert (await client.get(f"/api/users/{t_id}", headers=root)).status_code == 200


async def test_delete_allowed_when_archived_project_has_another_admin(client, root):
    """归档项目另有一名有效管理员 → 删掉这个人不产生死局。"""
    h_t = await _user(client, "d15_t2")
    h_u = await _user(client, "d15_u2")
    pid = await _project(client, root, "归档·双管", h_t)
    await _add_member(client, h_t, pid, h_u, "admin")
    await _archive(client, h_t, pid)

    r = await _delete(client, root, await _uid_of(client, h_t))
    assert r.status_code == 204, r.text


async def test_plain_member_of_archived_project_is_not_blocked(client, root):
    """只看管理员行:归档项目里的普通成员删得掉。"""
    h_t = await _user(client, "d15_t3")
    h_m = await _user(client, "d15_m3")
    pid = await _project(client, root, "归档·有成员", h_t)
    await _add_member(client, h_t, pid, h_m, "member")
    await _archive(client, h_t, pid)

    r = await _delete(client, root, await _uid_of(client, h_m))
    assert r.status_code == 204, r.text


async def test_deactivate_still_allowed_when_sole_admin_of_archived_project(
        client, root):
    """A 的另一半:停用路径不扩。归档项目的唯一管理员照样能停用 ——
    停用可逆(重新启用该账号,项目自动恢复可管理)。"""
    h_t = await _user(client, "d15_t4")
    pid = await _project(client, root, "归档·可停用", h_t)
    await _archive(client, h_t, pid)
    t_id = await _uid_of(client, h_t)

    r = await client.patch(f"/api/users/{t_id}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text
    # 停用之后删除仍被拦:他的 admin 行虽已不算有效,但人还在就还有救
    # (重新启用他)—— 删掉就没有了
    r = await _delete(client, root, t_id)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["archivedProjectIds"] == [pid]


async def test_active_project_blocks_both_paths(client, root):
    """活跃项目:停用与删除照旧都拦(修前行为,回归钉)。"""
    h_t = await _user(client, "d15_t5")
    pid = await _project(client, root, "活跃·独管", h_t)
    t_id = await _uid_of(client, h_t)

    r = await client.patch(f"/api/users/{t_id}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["projectIds"] == [pid]

    r = await _delete(client, root, t_id)
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["projectIds"] == [pid]
    assert det["archivedProjectIds"] == []


async def test_mixed_active_and_archived_both_listed(client, root):
    h_t = await _user(client, "d15_t6")
    p_active = await _project(client, root, "混合·活跃", h_t)
    p_arch = await _project(client, root, "混合·归档", h_t)
    await _archive(client, h_t, p_arch)

    r = await _delete(client, root, await _uid_of(client, h_t))
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert sorted(det["projectIds"]) == sorted([p_active, p_arch])
    assert det["archivedProjectIds"] == [p_arch]


async def test_remedy_path_works(client, root):
    """409 给的出路走得通:恢复 → 补一名管理员 → 再次归档 → 删除放行。"""
    h_t = await _user(client, "d15_t7")
    h_u = await _user(client, "d15_u7")
    pid = await _project(client, root, "出路·归档", h_t)
    await _archive(client, h_t, pid)
    assert (await _delete(client, root, await _uid_of(client, h_t))).status_code == 409

    r = await client.post(f"/api/projects/{pid}/restore", headers=h_t)
    assert r.status_code == 200, r.text
    await _add_member(client, h_t, pid, h_u, "admin")
    await _archive(client, h_u, pid)

    r = await _delete(client, root, await _uid_of(client, h_t))
    assert r.status_code == 204, r.text
    # 项目还在,状态不变,且仍有有效管理员(换上的那位读得到)
    r = await client.get(f"/api/projects/{pid}", headers=h_u)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "archived"


async def test_project_in_delete_pipeline_does_not_block(client, root):
    """删除管线中的项目(deleting / delete_failed)正在消失,不算死局。"""
    h_t = await _user(client, "d15_t8")
    pid = await _project(client, root, "管线·删除中", h_t)
    async with db_module.SessionLocal() as s:
        await s.execute(sa_update(Project).where(Project.id == pid).values(
            status=Project.STATUS_DELETING))
        await s.commit()

    r = await _delete(client, root, await _uid_of(client, h_t))
    assert r.status_code == 204, r.text
