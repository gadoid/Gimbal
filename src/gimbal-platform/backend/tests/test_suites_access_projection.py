"""01-03 §4.2 回归:套件能力投影按普通/公共项目分权。

普通项目非属主成员:行级能力位 ``capabilities`` 的 edit / run 随表 B
真值,share 恒 False(分享是行属主单判);公共读者只读不变量 7。详情
旧的 access / canEdit / canRun / canShare 投影随授权体系切片 1g 退役 ——
入口显隐一律读能力位(单源)。逐格矩阵在 tests/test_row_caps.py。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.models.user import User
from sqlalchemy import select

from tests.helpers import register_and_login, role_headers

#: 套件详情退役的旧投影键(授权体系切片 1g;入口显隐改读 capabilities)
RETIRED = ("access", "canEdit", "canRun", "canShare")


async def _mk_project(name: str, *, members: dict[str, str]) -> int:
    """直插普通项目 + 成员(UPC §20 布景守卫单点:无 admin 自动补
    守夜人 —— 活跃普通项目 ≥1 有效 admin 的库层不变量)。"""
    from tests.helpers import mk_normal_project

    return await mk_normal_project(name, members)


async def _mk_project_suite(client, *, project: str, owner: str) -> tuple[int, int]:
    owner_h = await register_and_login(client, owner, "pw123456")
    pid = await _mk_project(project, members={owner: "member"})
    # 切片 12(D6):项目内新建走项目路径(全局 body.projectId 已 422 指路)
    r = await client.post(f"/api/projects/{pid}/suites", headers=owner_h, json={
        "name": f"{project}-suite"})
    assert r.status_code in (200, 201), r.text
    sid = r.json()["suiteId"]
    return sid, pid


async def _detail(client, headers, sid: int) -> dict:
    r = await client.get(f"/api/suites/{sid}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def test_project_member_capability_matrix(client):
    """普通项目 admin/member/user 三角色 + 属主的能力位与表 B 一致。"""
    sid, pid = await _mk_project_suite(
        client, project="sp-m1", owner="sp_own1")
    # 三角色成员挂进项目(先注册,后补成员行)
    padm = await role_headers(client, "sp_padm1", role="user")
    mem = await role_headers(client, "sp_mem1", role="user")
    usr = await role_headers(client, "sp_usr1", role="user")
    async with db_module.SessionLocal() as db:
        for uname, role in (("sp_padm1", "admin"), ("sp_mem1", "member"),
                            ("sp_usr1", "user")):
            uid = (await db.execute(select(User.id).where(
                User.username == uname))).scalar_one()
            db.add(ProjectMember(project_id=pid, user_id=uid, role=role))
        await db.commit()

    def caps(d: dict) -> dict:
        """详情的能力位;顺带钉住旧投影的四个键不再下发(切片 1g)。"""
        for retired in RETIRED:
            assert retired not in d, retired
        return d["capabilities"]

    owner_h = await register_and_login(client, "sp_own1", "pw123456")
    c = caps(await _detail(client, owner_h, sid))
    # 属主可写可跑;协作项目不开放分享,属主的行也没有 share 位
    assert (c["edit"], c["run"], c["share"]) == (True, True, False), c

    # 项目管理员 / 项目成员(表 B contributor):可写可跑,无分享位
    for h in (padm, mem):
        c = caps(await _detail(client, h, sid))
        assert (c["edit"], c["run"], c["share"]) == (True, True, False), c

    # 项目只读用户(user 角色):可跑不可写(表 B run=member / write=contributor)
    c = caps(await _detail(client, usr, sid))
    assert (c["run"], c["edit"], c["share"]) == (True, False, False), c


async def test_project_member_fork_passes_read_gate(client):
    """普通项目非属主成员 fork:读闸即复制闸(与场景复制对齐)。空套件
    是资源约束(409 suite_empty),不是授权拒绝;详情给 copy 位、不给
    share 位(分享是行属主单判)。非成员仍 404(不泄露存在性)。"""
    sid, pid = await _mk_project_suite(
        client, project="sp-m2", owner="sp_own2")
    mem_h = await register_and_login(client, "sp_mem2", "pw123456")
    outsider = await register_and_login(client, "sp_out2", "pw123456")
    async with db_module.SessionLocal() as db:
        uid = (await db.execute(select(User.id).where(
            User.username == "sp_mem2"))).scalar_one()
        db.add(ProjectMember(project_id=pid, user_id=uid, role="member"))
        await db.commit()
    # 成员视角:详情可读(读闸表 B member)、可复制、无分享位
    d = await _detail(client, mem_h, sid)
    assert not set(RETIRED) & set(d)
    assert d["capabilities"]["copy"] is True
    assert d["capabilities"]["share"] is False
    # fork 过读闸;空套件 = 资源约束(非鉴权拒绝)
    r = await client.post(f"/api/suites/{sid}/fork", headers=mem_h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "suite_empty"
    # 非成员:不可见 → 404
    assert (await client.post(
        f"/api/suites/{sid}/fork", headers=outsider)).status_code == 404


async def test_detail_schema_dropped_retired_projection(client):
    """切片 1g:详情形态只带 capabilities —— OpenAPI 的 SuiteDetailOut
    不再有 access / canEdit / canRun / canShare(前端类型由同一份契约生成)。"""
    from app.main import app

    props = app.openapi()["components"]["schemas"]["SuiteDetailOut"]["properties"]
    assert not set(RETIRED) & set(props)
    assert "capabilities" in props


async def test_non_member_detail_404(client):
    """非成员对普通项目套件:详情 404(读闸表 B member;不泄露存在性)。"""
    sid, pid = await _mk_project_suite(
        project="sp-m3", owner="sp_own3", client=client)
    outsider = await register_and_login(client, "sp_out3", "pw123456")
    r = await client.get(f"/api/suites/{sid}", headers=outsider)
    assert r.status_code == 404, r.text
