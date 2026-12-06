"""清理包 p(实现评审第 0 期):A5 判序族 —— 不可见项目恒 404。

三处状态 / 类型判定先于可见性判定的存在性探针,调整为可见性先行:

* ① routers/projects.py instance-credential-matches:类型判定(409
  project_kind_no_credentials)之前先过可见性门(授权体系第 1 期起是统一门
  的 project.read,当时叫 _load_visible_project);
* ② services/zone.py ensure_can_create_in_project:创建闸的状态 409 挪到
  可见性 404 之后(9 处调用一并收口,其中 5 个入口不经 _project 门);
* ③ routers/project_tokens.py 管理门:状态 409 挪到成员判定之后(授权
  体系 1c 起走统一门,再改为先权限后状态:可见的非管理员成员是 403)。

可见主体的判定结果不变(类型冲突 409 / 状态 409 先于角色 403;③ 除外,
见上)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.project import Project
from app.services.project_space import create_private_space
from app.services.zone import ProjectCreateDenied, ensure_can_create_in_project
from sqlalchemy import select
from sqlalchemy import update as sa_update

from .helpers import mk_normal_project, mk_user_with_space, role_headers


# ── 布景助手 ──────────────────────────────────────────────────────
async def _set_status(pid: int, status: str) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa_update(Project).where(
            Project.id == pid).values(status=status))
        await s.commit()


async def _public_pid() -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(Project.id).where(
            Project.kind == Project.KIND_PUBLIC))).scalar_one()


async def _mk_private_space(client, h: dict, name: str) -> int:
    r = await client.post("/api/projects", headers=h,
                          json={"name": name, "kind": "private"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ── ① instance-credential-matches:可见性先于类型判定 ──────────────
class TestInstanceCredentialMatchesOrder:
    async def test_invisible_private_space_is_404_not_kind_conflict(
            self, client):
        """他人私有空间恒 404(修前先判类型 → 409 project_kind_no_
        credentials,私有空间 id 可被枚举);属主本人可见,类型冲突照旧
        409 —— 可见性先行不改变可见者的判定。"""
        h_own = await role_headers(client, "cp7_own", role="user")
        h_out = await role_headers(client, "cp7_out", role="user")
        space = await _mk_private_space(client, h_own, "cp7-probe-space")
        url = f"/api/projects/{space}/instance-credential-matches"

        r = await client.get(url, params={"envId": 1}, headers=h_out)
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "not_found"

        r = await client.get(url, params={"envId": 1}, headers=h_own)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_kind_no_credentials"

    async def test_public_project_still_409_for_everyone(self, client):
        """公共项目对全员可见:可见性先行后类型冲突照旧 409(不变)。"""
        h = await role_headers(client, "cp7_pub", role="user")
        pub = await _public_pid()
        r = await client.get(
            f"/api/projects/{pub}/instance-credential-matches",
            params={"envId": 1}, headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_kind_no_credentials"

    @pytest.mark.parametrize(
        "status", ["active", "archived", "deleting", "delete_failed"])
    async def test_non_member_is_404_regardless_of_status(
            self, client, status):
        """普通项目非成员(含 Admin+ 非成员,读面不因平台角色放宽)任何
        状态恒 404。"""
        await role_headers(client, "cp7_adm", role="user")
        h_ops = await role_headers(client, "cp7_ops", role="admin")
        pid = await mk_normal_project("cp7-norm", {"cp7_adm": "admin"})
        if status != "active":
            await _set_status(pid, status)

        r = await client.get(
            f"/api/projects/{pid}/instance-credential-matches",
            params={"envId": 1}, headers=h_ops)
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "not_found"


# ── ② services/zone.py 创建闸(9 处调用的单点;授权体系 1d 起是统一门
#    content.create 的薄壳,判序 = 可见性 → 容器约束 → 权限 → 状态)─────
class TestCreateGateOrder:
    @pytest.mark.parametrize(
        "status", ["archived", "deleting", "delete_failed"])
    async def test_invisible_project_is_404_regardless_of_status(
            self, fresh_db, status):
        """非成员 / 非属主 → 404(修前 409 project_not_active);可见且有
        资格的成员 / 属主 → 状态 409;可见但无资格的成员(项目用户)→
        403 —— 先权限后状态,授权体系 1d 起不再回 409。"""
        adm = await mk_user_with_space("cp2_adm")
        ro = await mk_user_with_space("cp2_ro")
        out = await mk_user_with_space("cp2_out")
        pid = await mk_normal_project(
            "cp2-gate", {"cp2_adm": "admin", "cp2_ro": "user"})
        async with db_module.SessionLocal() as s:
            space = await create_private_space(
                s, owner_id=adm, name="cp2-gate-space")
            await s.commit()
            space_id = space.id
        await _set_status(pid, status)
        await _set_status(space_id, status)

        async with db_module.SessionLocal() as s:
            for target in (pid, space_id):
                with pytest.raises(ProjectCreateDenied) as ei:
                    await ensure_can_create_in_project(s, out, target)
                assert (ei.value.status, ei.value.code) == (404, "not_found")
            with pytest.raises(ProjectCreateDenied) as ei:
                await ensure_can_create_in_project(s, adm, pid)
            assert (ei.value.status, ei.value.code) == (
                409, "project_not_active")
            with pytest.raises(ProjectCreateDenied) as ei:
                await ensure_can_create_in_project(s, ro, pid)
            assert (ei.value.status, ei.value.code) == (
                403, "behavior_forbidden")
            with pytest.raises(ProjectCreateDenied) as ei:
                await ensure_can_create_in_project(s, adm, space_id)
            assert (ei.value.status, ei.value.code) == (
                409, "project_not_active")

    async def test_active_project_outcomes_unchanged(self, fresh_db):
        """判序调整不动 active 面的判定:公共 422 / 非成员与非属主 404 /
        只读成员 403(授权体系 1d 起码是 behavior_forbidden)/ 可写成员与
        属主放行。"""
        adm = await mk_user_with_space("cp2_badm")
        dev = await mk_user_with_space("cp2_bdev")
        ro = await mk_user_with_space("cp2_bro")
        out = await mk_user_with_space("cp2_bout")
        pid = await mk_normal_project("cp2-base", {
            "cp2_badm": "admin", "cp2_bdev": "member", "cp2_bro": "user"})
        async with db_module.SessionLocal() as s:
            space = await create_private_space(
                s, owner_id=adm, name="cp2-base-space")
            await s.commit()
            space_id = space.id
        pub = await _public_pid()

        async with db_module.SessionLocal() as s:
            with pytest.raises(ProjectCreateDenied) as ei:
                await ensure_can_create_in_project(s, out, pub)
            assert (ei.value.status, ei.value.code) == (
                422, "public_project_create_forbidden")
            for viewer, target in ((out, pid), (out, space_id)):
                with pytest.raises(ProjectCreateDenied) as ei:
                    await ensure_can_create_in_project(s, viewer, target)
                assert (ei.value.status, ei.value.code) == (404, "not_found")
            with pytest.raises(ProjectCreateDenied) as ei:
                await ensure_can_create_in_project(s, ro, pid)
            assert (ei.value.status, ei.value.code) == (
                403, "behavior_forbidden")
            for viewer in (dev, adm):
                assert (await ensure_can_create_in_project(
                    s, viewer, pid)).id == pid
            assert (await ensure_can_create_in_project(
                s, adm, space_id)).id == space_id

    async def test_account_combo_entry_invisible_archived_project_is_404(
            self, client):
        """不经 _project 门的入口(account-combos 创建 → resolve_content_
        target):非成员 / 非属主探测归档项目 → 404(修前 409 project_not_
        active);可见的项目管理员照旧 409;可见的项目用户 403(先权限后
        状态,授权体系 1d 起)。"""
        h_adm = await role_headers(client, "cp2_hadm", role="user")
        h_out = await role_headers(client, "cp2_hout", role="user")
        h_ro = await role_headers(client, "cp2_hro", role="user")
        pid = await mk_normal_project("cp2-combo", {"cp2_hadm": "admin",
                                                    "cp2_hro": "user"})
        space = await _mk_private_space(client, h_adm, "cp2-combo-space")
        for target in (pid, space):
            r = await client.post(f"/api/projects/{target}/archive",
                                  headers=h_adm)
            assert r.status_code == 200, r.text
        body = {"name": "cp2-combo", "entries": []}

        for target in (pid, space):
            r = await client.post(f"/api/projects/{target}/account-combos",
                                  headers=h_out, json=body)
            assert r.status_code == 404, r.text
            assert r.json()["detail"]["code"] == "not_found"
        r = await client.post(f"/api/projects/{pid}/account-combos",
                              headers=h_ro, json=body)
        assert (r.status_code, r.json()["detail"]["code"]) == (
            403, "behavior_forbidden"), r.text
        # 可见的项目管理员:归档闸照旧(与创建闸同码 409)
        r = await client.post(f"/api/projects/{pid}/account-combos",
                              headers=h_adm, json=body)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"


# ── ③ routers/project_tokens.py 管理门 ───────────────────────────
class TestProjectTokensGateOrder:
    @pytest.mark.parametrize("status", ["deleting", "delete_failed"])
    async def test_non_member_is_404_member_still_409(self, client, status):
        """直写布景「入口已提交、撤权未落」的窗口(成员行仍在):非成员
        (含 Admin+ 非成员)→ 404(修前 409 project_not_active,生命周期
        探针);项目管理员 → 状态闸 409 不变。授权体系 1c 起门走统一门,
        判序是先权限后状态:非管理员成员拿到的是 403 behavior_forbidden,
        不再是 409 —— 状态对可见成员也不再是探针。撤权后的原成员经真实
        删除流转 → 404,见
        test_upc_m3_slice4_project_disposal.TestDeletingBlocksFaces。"""
        h_adm = await role_headers(client, "cp9_adm", role="user")
        h_mem = await role_headers(client, "cp9_mem", role="user")
        h_ro = await role_headers(client, "cp9_ro", role="user")
        h_ops = await role_headers(client, "cp9_ops", role="admin")
        pid = await mk_normal_project("cp9-tok", {
            "cp9_adm": "admin", "cp9_mem": "member", "cp9_ro": "user"})
        await _set_status(pid, status)
        url = f"/api/projects/{pid}/tokens"
        body = {"name": "probe"}

        r = await client.post(url, headers=h_ops, json=body)
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "not_found"
        for h in (h_mem, h_ro):
            r = await client.post(url, headers=h, json=body)
            assert r.status_code == 403, r.text
            assert r.json()["detail"]["code"] == "behavior_forbidden"
        r = await client.post(url, headers=h_adm, json=body)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"

    async def test_active_project_outcomes_unchanged(self, client):
        """判序调整不动 active 面的判定:非成员 404 / 成员非管理员 403
        (授权体系 1c 起码是 behavior_forbidden,带行为键)/ 项目管理员 200。"""
        h_adm = await role_headers(client, "cp9_badm", role="user")
        h_mem = await role_headers(client, "cp9_bmem", role="user")
        h_out = await role_headers(client, "cp9_bout", role="user")
        pid = await mk_normal_project("cp9-base", {
            "cp9_badm": "admin", "cp9_bmem": "member"})
        url = f"/api/projects/{pid}/tokens"

        r = await client.get(url, headers=h_out)
        assert r.status_code == 404, r.text
        r = await client.get(url, headers=h_mem)
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "behavior_forbidden"
        assert r.json()["detail"]["behavior"] == "token.read"
        r = await client.get(url, headers=h_adm)
        assert r.status_code == 200, r.text
