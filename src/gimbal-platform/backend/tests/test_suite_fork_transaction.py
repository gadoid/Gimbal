"""场景集深拷贝是单事务:新场景集、成员关系、成员场景副本、事件同成败。

``services/suite_copy.deep_copy_suite`` 的提交只在末尾一次,成员场景走
``copy_scenario(commit=False)``。修前 ``copy_scenario`` 内部一路提交
(场景行、默认方案、收尾、事件各一次),第二个成员失败、或处理到一半的
锁内重验拒绝时,已提交的新场景集与前几个成员的副本留在目标项目里。

这里盯四件事:
* 成功时整次复制只提交一次(没有内层提交把半成品落库);
* 第二个成员复制失败 → 目标项目里什么都没多,行锁当场撤掉;
* 第一个成员复制完、下一行写之前的锁内重验拒绝 → 同样什么都没多;
* 事件行随业务成败,但事件自己写不进去时不拖垮调用方的事务。
"""
from __future__ import annotations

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
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import (
    default_space_id,
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
)

_MEMBER = ProjectMember.ROLE_MEMBER


async def _uid(client: AsyncClient, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


async def _fixture(client: AsyncClient, tag: str) -> tuple[dict, int, int]:
    """一个带两个成员场景的场景集;另建一个本人是开发者(可写)的目标项目。"""
    h = await role_headers(client, tag)
    dest = await mk_normal_project(f"{tag}-dest", {tag: _MEMBER})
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
    """项目行现在能不能被另一个会话 FOR UPDATE NOWAIT 拿到(= 没有残留的行锁)。"""
    async with db_module.SessionLocal() as db:
        await db.execute(text(
            "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
            {"pid": project_id})
        await db.rollback()
    return True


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

    after = await _rows(dest)
    assert after == {
        "suites": before["suites"] + 1,
        "members": before["members"] + 2,
        "scenarios": before["scenarios"] + 2,
        "schemes": before["schemes"] + 2,      # 每个副本一个默认方案
        "dataSets": before["dataSets"],
        "events": before["events"] + 2,
    }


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
    重验拒绝(处理中途被移出项目时,``lock_project_write`` 抛的就是这个
    404)—— 404 回给调用方,目标空间里什么都没多。"""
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
