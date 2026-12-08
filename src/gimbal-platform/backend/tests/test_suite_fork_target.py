"""POST /suites/{id}/fork 的复制目标(``targetProjectId``)。

读闸即复制闸不变;目标 = ``targetProjectId`` 时过目标项目的创建门
(``content.create``,与场景复制 ``POST /projects/{id}/scenarios/{sid}/copy``
同一口径):副本与成员场景一起落进目标项目、归接收人;缺省仍落接收人的
默认私有空间。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.permission import AuditLog
from app.models.suite import Suite, SuiteMember
from httpx import AsyncClient
from sqlalchemy import select

from tests.helpers import default_space_id, make_draft, mk_normal_project, role_headers


async def _uid(client: AsyncClient, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


async def _space(client: AsyncClient, h: dict) -> int:
    async with db_module.SessionLocal() as db:
        return await default_space_id(db, await _uid(client, h))


async def _mk_sc(client: AsyncClient, pid: int, h: dict, sid: str, *,
                 name: str | None = None) -> None:
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, name=name or sid))
    assert r.status_code == 201, r.text


async def _mk_suite(client: AsyncClient, pid: int, h: dict, name: str,
                    member_sids: list[str]) -> int:
    r = await client.post(f"/api/projects/{pid}/suites", headers=h,
                          json={"name": name})
    assert r.status_code == 201, r.text
    sid = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{sid}/members", headers=h,
                          json={"scenarioIds": member_sids})
    assert r.status_code == 200, r.text
    return sid


async def _landing(suite_id: int) -> tuple[int, list[tuple]]:
    """副本落在哪个项目;成员副本各是什么(场景 id、名称、项目、属主)。"""
    async with db_module.SessionLocal() as db:
        project_id = (await db.get(Suite, suite_id)).project_id
        sids = (await db.execute(select(SuiteMember.scenario_id).where(
            SuiteMember.suite_id == suite_id))).scalars().all()
        rows = (await db.execute(select(
            ComposerScenario.scenario_id, ComposerScenario.name,
            ComposerScenario.project_id, ComposerScenario.owner_id).where(
            ComposerScenario.scenario_id.in_(sids)).order_by(
            ComposerScenario.scenario_id))).all()
    return project_id, [tuple(r) for r in rows]


A, B, C = "sc-ftk-a", "sc-ftk-b", "sc-ftk-c"


async def test_fork_into_another_private_space(client: AsyncClient) -> None:
    """私有空间里复制可以落到自己的另一个私有空间:副本与成员场景一起
    落进去、属主是自己;不带目标时仍落默认私有空间。"""
    owner = await role_headers(client, "ftk_o1", role="user")
    uid = await _uid(client, owner)
    home = await _space(client, owner)
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "ftk-space-2", "kind": "private"})
    assert r.status_code == 201, r.text
    other = r.json()["id"]
    await _mk_sc(client, home, owner, A)
    await _mk_sc(client, home, owner, B)
    sid = await _mk_suite(client, home, owner, "ftk-suite", member_sids=[A, B])

    r = await client.post(f"/api/suites/{sid}/fork", headers=owner,
                          json={"targetProjectId": other})
    assert r.status_code == 201, r.text
    assert r.json()["memberCount"] == 2
    project_id, members = await _landing(r.json()["suiteId"])
    assert project_id == other
    assert [(p, o) for _, _, p, o in members] == [(other, uid)] * 2
    assert [s.rsplit("-copy-", 1)[0] for s, _, _, _ in members] == [A, B]
    # 原件不动
    assert (await _landing(sid))[0] == home

    r = await client.post(f"/api/suites/{sid}/fork", headers=owner)
    assert r.status_code == 201, r.text
    assert (await _landing(r.json()["suiteId"]))[0] == home


async def test_fork_target_passes_the_target_creation_gate(
    client: AsyncClient,
) -> None:
    """目标过创建门(与场景复制同一口径):可写成员能把场景集复制进另一个
    自己可写的项目,副本与成员场景落目标项目、归自己;自己在目标项目是
    只读成员 → 403 behavior_forbidden;公共库 → 422;不是成员的项目 → 404。"""
    owner = await role_headers(client, "ftk_o2", role="user")
    dev = await role_headers(client, "ftk_d2", role="user")
    reader = await role_headers(client, "ftk_r2", role="user")
    src = await mk_normal_project("ftk-src", {"ftk_o2": "member",
                                              "ftk_d2": "user",
                                              "ftk_r2": "user"})
    dst = await mk_normal_project("ftk-dst", {"ftk_d2": "member",
                                              "ftk_r2": "user"})
    outsider = await mk_normal_project("ftk-out", {"ftk_r2": "user"})
    await _mk_sc(client, src, owner, A, name="ftk-n-a")
    sid = await _mk_suite(client, src, owner, "ftk-suite-n", member_sids=[A])
    dev_uid = await _uid(client, dev)

    r = await client.post(f"/api/suites/{sid}/fork", headers=dev,
                          json={"targetProjectId": dst})
    assert r.status_code == 201, r.text
    copy_id = r.json()["suiteId"]
    project_id, members = await _landing(copy_id)
    assert project_id == dst
    assert [(n, p, o) for _, n, p, o in members] == [("ftk-n-a", dst, dev_uid)]
    assert members[0][0].startswith(f"{A}-copy-")
    # 副本在目标项目里归自己:可改
    r = await client.patch(f"/api/suites/{copy_id}", headers=dev,
                           json={"name": "ftk-suite-n-copy"})
    assert r.status_code == 200, r.text
    # 审计记下目标项目
    async with db_module.SessionLocal() as db:
        detail = (await db.execute(select(AuditLog.detail).where(
            AuditLog.resource_type == "suite",
            AuditLog.action == "suite.project_fork"))).scalar_one()
    assert detail["targetProjectId"] == dst

    # 自己在源项目只是只读成员:复制回本项目同样过不了创建门
    r = await client.post(f"/api/suites/{sid}/fork", headers=dev,
                          json={"targetProjectId": src})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    # 目标项目里自己只是只读成员
    r = await client.post(f"/api/suites/{sid}/fork", headers=reader,
                          json={"targetProjectId": dst})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    # 不是成员的项目:不可见,404
    r = await client.post(f"/api/suites/{sid}/fork", headers=dev,
                          json={"targetProjectId": outsider})
    assert r.status_code == 404, r.text
    # 公共库不能直接落内容
    r = await client.get("/api/projects", headers=dev)
    pub = next(int(p["id"]) for p in r.json() if p["kind"] == "public")
    r = await client.post(f"/api/suites/{sid}/fork", headers=dev,
                          json={"targetProjectId": pub})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "public_project_create_forbidden"


async def test_fork_target_member_names_resolve_in_the_target_project(
    client: AsyncClient,
) -> None:
    """显式目标时成员场景的重名软校验按目标项目域:目标项目里(别人名下)
    已有同名场景,副本加计数后缀;源项目那一侧的名字不变。"""
    owner = await role_headers(client, "ftk_o3", role="user")
    dev = await role_headers(client, "ftk_d3", role="user")
    src = await mk_normal_project("ftk-src3", {"ftk_o3": "member",
                                               "ftk_d3": "user"})
    dst = await mk_normal_project("ftk-dst3", {"ftk_o3": "member",
                                               "ftk_d3": "member"})
    await _mk_sc(client, src, owner, C, name="ftk-s3")
    await _mk_sc(client, dst, owner, A, name="ftk-s3")   # 目标项目里的同名场景
    sid = await _mk_suite(client, src, owner, "ftk-suite-3", member_sids=[C])

    r = await client.post(f"/api/suites/{sid}/fork", headers=dev,
                          json={"targetProjectId": dst})
    assert r.status_code == 201, r.text
    _, members = await _landing(r.json()["suiteId"])
    assert [n for _, n, _, _ in members] == ["ftk-s3 (2)"]
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ComposerScenario.name).where(
            ComposerScenario.scenario_id == C))).scalar_one() == "ftk-s3"
