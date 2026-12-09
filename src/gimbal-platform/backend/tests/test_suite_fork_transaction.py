"""场景集深拷贝是单事务:新场景集、成员关系、成员场景副本、事件同成败。

``services/suite_copy.deep_copy_suite`` 的提交只在末尾一次,成员场景走
``copy_scenario(commit=False)``。修前 ``copy_scenario`` 内部一路提交
(场景行、默认方案、收尾、事件各一次),第二个成员失败、或处理到一半的
锁内重验拒绝时,已提交的新场景集与前几个成员的副本留在目标项目里。

这里盯三组事:

事务与回滚(按数据状态断言,不看函数被调用了几次)
* 成功时整次复制只提交一次(没有内层提交把半成品落库);
* 第二个成员复制失败 → 目标项目里什么都没多,行锁当场撤掉;
* 锁内重验真的拒绝了 → 同样什么都没多(用替身让重验抛 404:证明的是
  「拒绝之后会怎样」);
* 事件行随业务成败,但事件自己写不进去时不拖垮调用方的事务。

真实并发(两个会话、真的端点、真的锁函数,不替换任何东西)
* 复制进行中(已握着项目行锁)另一会话归档目标项目、或把接收人降级:
  对方排在锁上等,复制提交之后才生效 —— 落库的是完整的一份副本,随后
  才是归档 / 降级,谁也没把谁撞成半截;
* 归档 / 降级先落库、复制后到:门口即拒,一行都不写。
"""
from __future__ import annotations

import asyncio

import pytest
from app.authz import gates
from app.core import db as db_module
from app.models import (
    ActivityEvent,
    ComposerDataSet,
    ComposerRunScheme,
    ComposerScenario,
    Suite,
    SuiteMember,
    User,
)
from app.models.project import Project, ProjectMember
from app.services import activity, scenario_store, suite_copy
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import (
    default_space_id,
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
)

_MEMBER = ProjectMember.ROLE_MEMBER
_ADMIN = ProjectMember.ROLE_ADMIN
_USER_ROLE = ProjectMember.ROLE_USER


async def _uid(client: AsyncClient, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


async def _fixture(
    client: AsyncClient, tag: str, *, admin: str | None = None,
) -> tuple[dict, int, int]:
    """一个带两个成员场景的场景集;另建一个本人是成员(可写)的目标项目。
    给了 ``admin`` 就同时任命一名项目管理员(归档 / 改角色要用)。"""
    h = await role_headers(client, tag)
    members = {tag: _MEMBER}
    if admin:
        await mk_user_with_space(admin)
        members[admin] = _ADMIN
    dest = await mk_normal_project(f"{tag}-dest", members)
    sids = [f"sc-{tag}-1", f"sc-{tag}-2"]
    for sid in sids:
        r = await client.post("/api/scenarios", headers=h, json=make_draft(sid))
        assert r.status_code == 201, r.text
    r = await client.post("/api/suites", headers=h, json={"name": f"{tag}-src"})
    assert r.status_code == 201, r.text
    suite_id = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{suite_id}/members", headers=h,
                          json={"scenarioIds": sids})
    assert r.status_code == 200, r.text
    return h, dest, suite_id


async def _rows(project_id: int) -> dict[str, int]:
    """目标项目里与深拷贝相关的行数(场景集、成员关系、场景、方案、数据集、事件)。"""
    async with db_module.SessionLocal() as db:
        async def n(model, *where) -> int:
            return int((await db.execute(
                select(func.count()).select_from(model).where(*where))).scalar_one())
        scenarios = select(ComposerScenario.scenario_id).where(
            ComposerScenario.project_id == project_id)
        return {
            "suites": await n(Suite, Suite.project_id == project_id),
            "members": await n(SuiteMember, SuiteMember.project_id == project_id),
            "scenarios": await n(ComposerScenario,
                                 ComposerScenario.project_id == project_id),
            "schemes": await n(ComposerRunScheme,
                               ComposerRunScheme.project_id == project_id),
            "dataSets": await n(ComposerDataSet,
                                ComposerDataSet.scenario_id.in_(scenarios)),
            "events": await n(ActivityEvent,
                              ActivityEvent.kind == "scenario.share_copy",
                              ActivityEvent.resource_id.in_(scenarios)),
        }


async def _project_row_is_free(project_id: int) -> bool:
    """项目行现在能不能被另一个会话 FOR UPDATE NOWAIT 拿到(True = 没有
    会话握着它的行锁;55P03 = 有人握着)。别的数据库错误照旧抛。"""
    async with db_module.SessionLocal() as db:
        try:
            await db.execute(text(
                "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                {"pid": project_id})
        except DBAPIError as e:
            if getattr(e.orig, "sqlstate", None) != "55P03":
                raise
            return False
        await db.rollback()
    return True


async def _row_lock_waiters_on_projects() -> int:
    """正排着队等 projects 表上某个行锁的会话数。PostgreSQL 只在有争执时
    才给等待者记一把 tuple 锁(等待者先拿到它、再等持锁的事务),持锁的
    那一方不记 —— 所以这个数 > 0 就说明「有人卡在等这把行锁」。
    ``'projects'::regclass`` 按本测试的 search_path 解析,只看本测试的表。"""
    async with db_module.SessionLocal() as db:
        return (await db.execute(text(
            "SELECT count(*) FROM pg_locks "
            "WHERE locktype = 'tuple' AND relation = 'projects'::regclass"
        ))).scalar_one()


def _plus_one_copy(before: dict[str, int]) -> dict[str, int]:
    """两个成员的场景集复制完之后,目标项目里应多出的行。"""
    return {**before,
            "suites": before["suites"] + 1,
            "members": before["members"] + 2,
            "scenarios": before["scenarios"] + 2,
            "schemes": before["schemes"] + 2,       # 每个副本一个默认方案
            "events": before["events"] + 2}


async def _project_status(project_id: int) -> str:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(Project.status).where(Project.id == project_id))).scalar_one()


async def _member_role(project_id: int, user_id: int) -> str:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(ProjectMember.role).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id))).scalar_one()


async def test_fork_of_a_suite_commits_once_at_the_end(
        client, monkeypatch) -> None:
    """整次复制只有末尾那一次提交;落库的是完整的一份。"""
    h, dest, suite_id = await _fixture(client, "tx-once")
    before = await _rows(dest)
    uid = await _uid(client, h)

    real = AsyncSession.commit
    commits: list[int] = []

    async def spy(self) -> None:
        commits.append(1)
        await real(self)

    monkeypatch.setattr(AsyncSession, "commit", spy)
    async with db_module.SessionLocal() as db:
        out = await suite_copy.deep_copy_suite(
            db, await db.get(Suite, suite_id), await db.get(User, uid),
            "someone", target_project=await db.get(Project, dest))
    assert out["count"] == 2
    assert len(commits) == 1, "深拷贝应只在末尾提交一次"

    assert await _rows(dest) == _plus_one_copy(before)


async def test_second_member_failing_leaves_nothing_behind(
        client, monkeypatch) -> None:
    """第二个成员复制失败:新场景集、成员关系、两个成员的副本与事件全部回滚。"""
    h, dest, suite_id = await _fixture(client, "tx-fail")
    before = await _rows(dest)

    real = scenario_store.copy_scenario
    copied: list[str] = []

    async def second_copy_fails(db, sid: str, **kw):
        out = await real(db, sid, **kw)          # 副本的行都已入队
        copied.append(sid)
        if len(copied) == 2:
            raise RuntimeError("second member: copy failed")
        return out

    monkeypatch.setattr(scenario_store, "copy_scenario", second_copy_fails)
    with pytest.raises(RuntimeError, match="second member"):
        await client.post(f"/api/suites/{suite_id}/fork", headers=h,
                          json={"targetProjectId": dest})
    assert len(copied) == 2, "两个成员都试过了,失败点在第二个"
    assert await _rows(dest) == before
    assert await _project_row_is_free(dest)


async def test_recheck_refusal_after_first_member_rolls_everything_back(
        client, monkeypatch) -> None:
    """缺省目标(本人默认私有空间):第一个成员复制完、写下一行之前的锁内
    重验拒绝 —— 404 回给调用方,目标空间里什么都没多。这里的拒绝是替身
    抛出来的(让 ``lock_project_write`` 第二次调用直接抛它真实会抛的 404):
    证明的是「重验一旦拒绝,入队的行全部撤掉」这一半;归档 / 降级真的发生
    时对方被行锁挡在复制之外,见文件末尾的真实并发用例。"""
    tag = "tx-recheck"
    h, _, suite_id = await _fixture(client, tag)
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, await _uid(client, h))
    before = await _rows(space)

    copied: list[str] = []
    real_copy = scenario_store.copy_scenario

    async def count_copies(db, sid: str, **kw):
        copied.append(sid)
        return await real_copy(db, sid, **kw)

    monkeypatch.setattr(scenario_store, "copy_scenario", count_copies)

    real_lock = gates.lock_project_write
    checks: list[str] = []

    async def refused_midway(db, subject, project, key, **kw):
        checks.append(key)
        if len(checks) == 2:          # 初始锁之后、第一个成员之后的那一验
            raise gates._not_found(project.id)
        return await real_lock(db, subject, project, key, **kw)

    monkeypatch.setattr(gates, "lock_project_write", refused_midway)

    r = await client.post(f"/api/suites/{suite_id}/fork", headers=h, json={})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "not_found"
    assert copied == [f"sc-{tag}-1"], "第一个成员的副本已入队,随后被拒"
    assert checks == ["content.create", "content.create"]
    assert await _rows(space) == before
    assert await _project_row_is_free(space)


async def test_event_failure_does_not_rollback_the_callers_transaction(
        fresh_db) -> None:
    """``activity.record(commit=False)`` 是旁路:事件行写不进去只记日志,
    调用方在同一事务里的业务写照常提交。"""
    uid = await mk_user_with_space("tx_event")
    async with db_module.SessionLocal() as db:
        user = await db.get(User, uid)
        user.display_name = "调用方的业务写"
        await activity.record(
            db, actor_id=uid, kind=activity.KIND_SAVE_AS,
            resource_type="scenario", resource_id="sc-tx-event",
            detail={"unserializable": object()},      # JSON 列写不进去
            commit=False)
        await db.commit()

    async with db_module.SessionLocal() as db:
        assert (await db.get(User, uid)).display_name == "调用方的业务写"
        assert (await db.execute(
            select(func.count()).select_from(ActivityEvent).where(
                ActivityEvent.resource_id == "sc-tx-event"))).scalar_one() == 0


# ── 真实并发:另一会话在复制进行中归档 / 降级 / 往同一个空间写 ──────────
# 两个会话、真的端点、真的锁函数,不替换任何东西。复制停在第一个成员之后
# (副本的行已入队、项目行锁还握着),另一边发归档、改角色或新建场景。
#
# 行锁是谁握着的:显式目标在入口的创建门就锁了项目行(单事务之后一路握到
# 提交),deep_copy_suite 自己的初始锁在这条路径上是重复保险;缺省目标
# (本人默认私有空间)不过创建门,只靠 deep_copy_suite 自己的初始锁。

async def _paused_fork(client: AsyncClient, monkeypatch, h: dict, dest: int,
                       suite_id: int, *,
                       body: dict | None = None) -> tuple[asyncio.Task, asyncio.Event]:
    """发起一次停在第一个成员之后的复制(目标缺省为显式的 ``dest``)。
    返回 (复制请求的任务, 放行事件)。"""
    reached, go = asyncio.Event(), asyncio.Event()
    real = scenario_store.copy_scenario
    copied = 0

    async def copy_then_pause(db, sid: str, **kw):
        nonlocal copied
        out = await real(db, sid, **kw)
        copied += 1
        if copied == 1:
            reached.set()
            await go.wait()
        return out

    monkeypatch.setattr(scenario_store, "copy_scenario", copy_then_pause)
    fork = asyncio.create_task(client.post(
        f"/api/suites/{suite_id}/fork", headers=h,
        json=body if body is not None else {"targetProjectId": dest}))
    await asyncio.wait_for(reached.wait(), 15)
    return fork, go


async def _queued_on_the_project_row_lock(request) -> asyncio.Task:
    """发出另一会话的写请求,等它排到项目行锁上(或者已经做完)。"""
    task = asyncio.create_task(request)
    deadline = asyncio.get_running_loop().time() + 15
    while not task.done() and not await _row_lock_waiters_on_projects():
        assert asyncio.get_running_loop().time() < deadline, \
            "另一会话的请求没有排到项目行锁上"
        await asyncio.sleep(0.05)
    return task


async def test_archive_during_the_copy_waits_for_it(client, monkeypatch) -> None:
    """复制进行中(项目行锁还握着),项目管理员归档目标项目:归档排在锁上
    等,复制提交之后才生效。落库的是完整的一份副本,项目随后才是归档态
    —— 两件事串行,谁也没把谁撞成半截。"""
    tag = "tx-conc-arch"
    admin = f"{tag}-admin"
    h, dest, suite_id = await _fixture(client, tag, admin=admin)
    h_admin = await role_headers(client, admin)
    before = await _rows(dest)
    fork, go = await _paused_fork(client, monkeypatch, h, dest, suite_id)
    archive = None
    try:
        # 第一个成员之后:副本的行都已入队但一行未落库;项目行被复制的事务锁着
        assert await _rows(dest) == before
        assert not await _project_row_is_free(dest)

        archive = await _queued_on_the_project_row_lock(
            client.post(f"/api/projects/{dest}/archive", headers=h_admin))
        assert not archive.done(), "归档在等复制放锁"
        assert await _rows(dest) == before
    finally:
        go.set()
        done = await asyncio.wait_for(asyncio.gather(
            fork, *([archive] if archive is not None else []),
            return_exceptions=True), 30)

    assert getattr(done[0], "status_code", None) == 201, done
    assert getattr(done[1], "status_code", None) == 200, done
    assert await _rows(dest) == _plus_one_copy(before)
    assert await _project_status(dest) == Project.STATUS_ARCHIVED
    assert await _project_row_is_free(dest)


async def test_downgrade_during_the_copy_waits_for_it(client, monkeypatch) -> None:
    """复制进行中把接收人从成员降成项目用户(不再有新建权):降级排在锁上
    等,复制提交之后才生效 —— 副本完整,随后角色才是降后的。"""
    tag = "tx-conc-role"
    admin = f"{tag}-admin"
    h, dest, suite_id = await _fixture(client, tag, admin=admin)
    h_admin = await role_headers(client, admin)
    uid = await _uid(client, h)
    before = await _rows(dest)
    fork, go = await _paused_fork(client, monkeypatch, h, dest, suite_id)
    downgrade = None
    try:
        assert not await _project_row_is_free(dest)

        downgrade = await _queued_on_the_project_row_lock(client.patch(
            f"/api/projects/{dest}/members/{uid}", headers=h_admin,
            json={"role": _USER_ROLE}))
        assert not downgrade.done(), "降级在等复制放锁"
        assert await _rows(dest) == before
        assert await _member_role(dest, uid) == _MEMBER, "降级还没生效"
    finally:
        go.set()
        done = await asyncio.wait_for(asyncio.gather(
            fork, *([downgrade] if downgrade is not None else []),
            return_exceptions=True), 30)

    assert getattr(done[0], "status_code", None) == 201, done
    assert getattr(done[1], "status_code", None) == 200, done
    assert await _rows(dest) == _plus_one_copy(before)
    assert await _member_role(dest, uid) == _USER_ROLE
    assert await _project_row_is_free(dest)


async def test_a_write_to_the_default_target_during_the_copy_waits_for_it(
        client, monkeypatch) -> None:
    """缺省目标(本人默认私有空间)不过创建门:复制进行中,本人往同一个空间
    再建一个场景(同样要锁项目行)也得等复制提交。落库 = 完整的一份副本,
    随后才是新建的那个场景。"""
    tag = "tx-conc-default"
    h, _, suite_id = await _fixture(client, tag)
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, await _uid(client, h))
    before = await _rows(space)
    fork, go = await _paused_fork(client, monkeypatch, h, space, suite_id, body={})
    create = None
    try:
        assert await _rows(space) == before
        assert not await _project_row_is_free(space)

        create = await _queued_on_the_project_row_lock(client.post(
            f"/api/projects/{space}/scenarios", headers=h,
            json=make_draft(f"sc-{tag}-late")))
        assert not create.done(), "新建在等复制放锁"
        assert await _rows(space) == before
    finally:
        go.set()
        done = await asyncio.wait_for(asyncio.gather(
            fork, *([create] if create is not None else []),
            return_exceptions=True), 30)

    assert getattr(done[0], "status_code", None) == 201, done
    assert getattr(done[1], "status_code", None) == 201, done
    # 副本的一份(2 个场景 + 2 个默认方案)+ 随后新建的那一个场景及其默认方案
    assert await _rows(space) == {
        **_plus_one_copy(before),
        "scenarios": before["scenarios"] + 3,
        "schemes": before["schemes"] + 3}


@pytest.mark.parametrize("change", ["archive", "downgrade"])
async def test_a_change_that_lands_first_refuses_the_copy_at_the_door(
        client, change: str) -> None:
    """归档 / 降级先落库、复制后到:复制在入口的创建门就被拒(归档 409、
    无新建权 403),目标项目里一行都不写。"""
    tag = f"tx-first-{change}"
    admin = f"{tag}-admin"
    h, dest, suite_id = await _fixture(client, tag, admin=admin)
    h_admin = await role_headers(client, admin)
    uid = await _uid(client, h)
    before = await _rows(dest)

    if change == "archive":
        landed = await client.post(f"/api/projects/{dest}/archive", headers=h_admin)
        expected = 409
    else:
        landed = await client.patch(
            f"/api/projects/{dest}/members/{uid}", headers=h_admin,
            json={"role": _USER_ROLE})
        expected = 403
    assert landed.status_code == 200, landed.text

    r = await client.post(f"/api/suites/{suite_id}/fork", headers=h,
                          json={"targetProjectId": dest})
    assert r.status_code == expected, r.text
    assert await _rows(dest) == before
    assert await _project_row_is_free(dest)
