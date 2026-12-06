"""授权体系切片 1h:全局 ``POST /api/runs`` 在归档项目上的回码对齐(台账 §3.62 遗留 4)。

发起执行的两条路径此前回码不一致:项目路径(``POST /projects/{pid}/scenarios/{sid}/
execute``)经统一门,有资格的人遇到归档项目回 409 ``project_not_active``;全局路径
把「没有执行权」与「项目不在 active」并在一个布尔里(``can_run_scenario``),一律
回 403 ``not_owner`` —— 把「项目冻结」说成了「不是属主」。

对齐后两侧同码,顺序与统一门一致(权限在前,生命周期在后):

* 对目标项目有发起执行的关系(私有空间属主 ∨ 普通项目成员)、项目不在 active
  → 409 ``project_not_active``;
* 没有关系(非成员;平台 Admin+ 不旁路)→ 照旧 403 ``not_owner``,不泄露项目状态。

编排(graph)里的单元场景同一条判定。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.models.user import User
from sqlalchemy import select, update

from tests.helpers import make_draft, mk_normal_project, role_headers

_MEMBER, _READER = ProjectMember.ROLE_MEMBER, ProjectMember.ROLE_USER


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _code(r) -> tuple[int, str | None]:
    """(状态码, detail.code)。"""
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


@pytest.fixture
async def hdr(client) -> dict[str, dict[str, str]]:
    return {name: await role_headers(client, f"rh_{name}", role=role)
            for name, role in (("writer", "user"), ("reader", "user"),
                               ("pad", "user"), ("outsider", "user"),
                               ("ops_nonmember", "admin"))}


async def _project_with_scenario(client, hdr, name: str, members: dict[str, str],
                                 scenario: str, *, status: str | None = None) -> int:
    """普通项目 + 一条场景,需要时把项目置成 ``status``。返回项目 id。"""
    pid = await mk_normal_project(name, members)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=hdr["writer"],
                          json=make_draft(scenario))
    assert r.status_code == 201, r.text
    if status is not None:
        async with db_module.SessionLocal() as s:
            await s.execute(update(Project).where(Project.id == pid).values(
                status=status))
            await s.commit()
    return pid


_FROZEN = {"rh_writer": _MEMBER, "rh_reader": _READER,
           "rh_pad": ProjectMember.ROLE_ADMIN}


@pytest.mark.parametrize("status", [Project.STATUS_ARCHIVED, Project.STATUS_DELETING])
@pytest.mark.parametrize("who,want", [
    ("writer", (409, "project_not_active")),      # 成员:有执行权,项目冻结
    ("reader", (409, "project_not_active")),      # 任一成员角色都有发起执行的关系
    ("pad", (409, "project_not_active")),
    ("outsider", (403, "not_owner")),             # 非成员:照旧,不泄露项目状态
    ("ops_nonmember", (403, "not_owner")),        # 平台 Admin+ 不旁路
])
async def test_global_runs_report_a_frozen_project_like_the_project_path(
        client, hdr, status, who, want):
    pid = await _project_with_scenario(client, hdr, "rh-target", _FROZEN, "sc-rh-target",
                                       status=status)
    got = await _code(await client.post("/api/runs", headers=hdr[who],
                                        json={"scenarioId": "sc-rh-target"}))
    assert got == want, (who, got)

    # 项目路径同一结论(统一门):有资格的 409;非成员不可见 404
    url = f"/api/projects/{pid}/scenarios/sc-rh-target/execute"
    via_project = await _code(await client.post(url, headers=hdr[who], json={}))
    assert via_project == ((404, "not_found") if who in ("outsider", "ops_nonmember")
                           else (409, "project_not_active")), (who, via_project)


async def test_a_private_space_owner_gets_the_same_code_when_archived(client, hdr):
    """私有空间同口径:属主有执行权,空间归档后 409;外人 403。"""
    me = await role_headers(client, "rh_priv")
    r = await client.post("/api/scenarios", headers=me, json=make_draft("sc-rh-priv"))
    assert r.status_code in (200, 201), r.text
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == await _uid("rh_priv")).values(
            status=Project.STATUS_ARCHIVED))
        await s.commit()
    got = await _code(await client.post("/api/runs", headers=me,
                                        json={"scenarioId": "sc-rh-priv"}))
    assert got == (409, "project_not_active")
    got = await _code(await client.post("/api/runs", headers=hdr["outsider"],
                                        json={"scenarioId": "sc-rh-priv"}))
    assert got == (403, "not_owner")


async def test_graph_unit_in_a_frozen_project_is_reported_the_same_way(client, hdr):
    """编排里引用了归档项目的场景:主场景可跑,单元那条判定同样回 409。"""
    await _project_with_scenario(client, hdr, "rh-active", {"rh_writer": _MEMBER},
                                 "sc-rh-main")
    await _project_with_scenario(client, hdr, "sc-rh-unit", _FROZEN, "sc-rh-unit",
                                 status=Project.STATUS_ARCHIVED)
    got = await _code(await client.post("/api/runs", headers=hdr["writer"], json={
        "scenarioId": "sc-rh-main",
        "graph": {"mode": "aggregate",
                  "units": [{"ref": "u", "scenarioId": "sc-rh-unit"}]}}))
    assert got == (409, "project_not_active")


async def test_an_active_project_still_runs_the_relation_check(client, hdr):
    """对齐只动「项目不在 active」那一支:active 项目上没有执行权的人照旧 403。"""
    await _project_with_scenario(client, hdr, "rh-live", {"rh_writer": _MEMBER},
                                 "sc-rh-live")
    got = await _code(await client.post("/api/runs", headers=hdr["outsider"],
                                        json={"scenarioId": "sc-rh-live"}))
    assert got == (403, "not_owner")
