"""写点锁内重验:经统一门的写端点在运行时确实加了锁(按路由族逐步登记)。

静态守卫(``test_authz_write_lock_guard.py``)盯的是「代码里接了没有」;这里
盯「请求跑起来真的锁了、锁的是哪个项目、用的哪个键」:把
``gates.lock_project_write`` 换成一个记录器(仍调用真实现),对每个写端点
发一次过得了门的请求,断言记录里有 (项目 id, 键)。锁紧跟在门后,所以
请求体可以是「过门之后被端点自己的约束挡下」的探针,不必真写成行。
"""
from __future__ import annotations

import pytest
from app.authz import gates as G
from app.core import db as db_module
from app.models.project import ProjectMember
from app.services import zone
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.helpers import (
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
)

_ADMIN = ProjectMember.ROLE_ADMIN
_MEMBER = ProjectMember.ROLE_MEMBER
_READER = ProjectMember.ROLE_USER


@pytest.fixture
def lock_log(monkeypatch) -> list:
    """记录每次锁内重验的 (项目 id, 键, 公共库另取的键);真实现照常调用。"""
    real = G.lock_project_write
    log: list[tuple[int, str, str | None]] = []

    async def spy(db, subject, project, key, **kw):
        log.append((project.id, key, kw.get("public_key")))
        return await real(db, subject, project, key, **kw)

    monkeypatch.setattr(G, "lock_project_write", spy)
    return log


# ── 创建门薄壳:显式指定项目的创建路径都经它 ─────────────────────────

async def test_creation_shell_holds_the_project_row_lock(client):
    """薄壳过门之后锁内重验:有资格的人拿到项目行,并且项目行被锁住;
    无资格的人停在门外(404),不留锁。"""
    uid = await mk_user_with_space("wl_shell")
    outsider = await mk_user_with_space("wl_shell_out")
    pid = await mk_normal_project("wl-shell", {"wl_shell": _MEMBER})
    a = db_module.SessionLocal()
    try:
        proj = await zone.ensure_can_create_in_project(a, uid, pid)
        assert proj.id == pid
        async with db_module.SessionLocal() as b:
            with pytest.raises(DBAPIError) as e:
                await b.execute(text(
                    "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                    {"pid": pid})
            assert getattr(e.value.orig, "sqlstate", None) == "55P03"
    finally:
        await a.close()
    async with db_module.SessionLocal() as db:
        with pytest.raises(zone.ProjectCreateDenied) as e:
            await zone.ensure_can_create_in_project(db, outsider, pid)
        assert (e.value.status, e.value.code) == (404, "not_found")
        async with db_module.SessionLocal() as b:        # 门外的拒绝不占锁
            await b.execute(text(
                "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                {"pid": pid})


# ── project_scoped 的写端点 ─────────────────────────────────────────

#: (标签, 方法, 相对 /api/projects/{pid} 的路径, 请求体, 键, 公共库另取的键)
_SCOPED = [
    ("sc-create", "POST", "/scenarios", "draft", "content.create", None),
    ("sc-import", "POST", "/scenarios/import", {}, "content.create", None),
    ("sc-execute", "POST", "/scenarios/999993/execute", {}, "execute", None),
    ("su-create", "POST", "/suites", {"name": "wl-suite-x"}, "content.create", None),
    ("cy-defaults", "PUT", "/carry/defaults",
     {"defaults": {"/a.b": {"value": "g"}}}, "carry.write", None),
    ("cy-bindings", "PUT", "/carry/bindings/gridsvc",
     {"bindings": {"/a.b": {"value": "g"}}}, "carry.write", None),
    ("cy-instances", "PUT", "/carry/bindings/gridsys/instances/999993",
     {"bindings": {}}, "carry.write", None),
    ("it-create", "POST", "/integration-tasks",
     {"name": "wl", "scenarioId": "sc-wl-none"}, "integration.create", None),
    ("rd-create", "POST", "/report-definitions", {"name": "wl"}, "content.create",
     "public.govern"),
    ("rd-put", "PUT", "/report-definitions/999993", {}, "content.write", None),
    ("rd-delete", "DELETE", "/report-definitions/999993", None, "content.delete", None),
]


@pytest.mark.parametrize("tag,method,path,body,key,public_key", _SCOPED,
                         ids=[row[0] for row in _SCOPED])
async def test_scoped_write_endpoints_lock_their_project(
        client, lock_log, tag, method, path, body, key, public_key):
    """每个写端点过门之后都锁本项目、用自己的键(探针在锁之后才被挡下)。"""
    who = f"wl_{tag.replace('-', '_')}"
    headers = await role_headers(client, who)          # 先建用户,再建项目(成员行要用户 id)
    pid = await mk_normal_project(f"wl-{tag}", {who: _ADMIN})
    if body == "draft":
        body = make_draft(f"sc-wl-{tag}")

    r = await client.request(method, f"/api/projects/{pid}{path}",
                             headers=headers, json=body)

    assert r.status_code < 500, r.text
    assert (pid, key, public_key) in lock_log, (r.status_code, r.text, lock_log)
    assert {entry[0] for entry in lock_log} == {pid}      # 只锁本项目


@pytest.mark.parametrize("who,role,code", [
    ("member", _MEMBER, "content.create"),       # 目标上的可写成员:复制成功
    ("reader", _READER, None),                   # 目标上的只读成员:停在创建门
])
async def test_copy_locks_the_target_project_only_when_qualified(
        client, lock_log, who, role, code):
    """复制的写落在目标项目:锁的是目标(不是路径上的来源项目);目标上没有
    资格的人停在创建门,不留锁。"""
    maker = await role_headers(client, "wl_copy_maker")
    requester = f"wl_copy_{who}"
    headers = await role_headers(client, requester)
    pid = await mk_normal_project(f"wl-copy-src-{who}", {
        "wl_copy_maker": _ADMIN, requester: _MEMBER})     # 请求者看得见来源
    sid = f"sc-wl-copy-{who}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=maker,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    target = await mk_normal_project(f"wl-copy-dst-{who}", {requester: role})
    lock_log.clear()                                    # 建来源场景的锁不算

    r = await client.post(f"/api/projects/{pid}/scenarios/{sid}/copy",
                          headers=headers, json={"targetProjectId": target})

    if code:
        assert r.status_code == 201, r.text
        assert (target, "content.create", None) in lock_log
    else:
        assert r.status_code == 403, r.text
        assert lock_log == []
    assert all(entry[0] != pid for entry in lock_log)    # 来源只读,不锁
