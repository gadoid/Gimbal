"""单个场景的复制是一次事务:场景行、默认方案、数据集、方案同成败。

``scenario_store.copy_scenario`` 是所有单场景复制的写入点(复制到项目、
分享拷贝、引入到项目、另存为副本、集成模板 fork、发布公共副本都走它)。
修前它分步提交:``create()`` 先把场景行提交落库,再拷数据集与方案、再
提交 —— 之后任何一步失败,库里留下一个没有数据集和方案的副本行(评审
意见「可能留下部分场景」在非套件路径上的样子)。

现在副本的写入关在一个 SAVEPOINT 里、末尾一次提交。这里盯四件事:
* 成功时业务只提交一次,落库的是完整的一份(场景行、默认方案、数据集、方案);
* 场景行写完之后失败 → 目标项目里什么都没多;
* 失败只撤副本自己的行:调用方事务里此前的写入不受牵连,之后谁来提交都
  不会把半份副本带进库;
* 副本 id 撞库仍是冲突(ValueError),照旧什么都不写。

重发布(``scenario_store.publish_copy``)= 删旧公共副本 + 复制:修前是
「删旧(提交)→ 复制(提交)」两步,中间失败公共副本会消失。现在删旧与
复制在同一次事务里(同一个主键先删后插:删除先刷下去再插):
* 重发布业务只提交一次,公共副本换上新内容;
* 复制中途失败 → 旧公共副本原样还在,随后再发布一次能成。

套件深拷贝走本函数的 ``commit=False`` 路径,见
``tests/test_suite_fork_transaction.py``。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models import ComposerDataSet, ComposerRunScheme, ComposerScenario, User
from sqlalchemy.exc import IntegrityError
from app.services import activity, scenario_store, scheme_store
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import default_space_id, make_draft, mk_normal_project, role_headers
from tests.test_suite_fork_transaction import _project_row_is_free

_MEMBER_ROLE = "member"


async def _uid(client: AsyncClient, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


async def _source(client: AsyncClient, tag: str) -> tuple[dict, int, int, str]:
    """私有空间里一个带数据集的场景;另建一个本人是成员的目标项目。
    返回 (请求头, 源所在的空间, 目标项目, 源场景 id)。"""
    h = await role_headers(client, tag)
    dest = await mk_normal_project(f"{tag}-dest", {tag: _MEMBER_ROLE})
    sid = f"sc-{tag}-src"
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft(sid, vars_map={"a": "1"}))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/scenarios/{sid}/data-sets", headers=h,
                          json={"name": "ds", "rows": [{"a": "1"}]})
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, await _uid(client, h))
    return h, space, dest, sid


async def _rows(project_id: int) -> dict[str, int]:
    """项目里的场景行、方案行、数据集行各多少。"""
    async with db_module.SessionLocal() as db:

        async def n(model, *where) -> int:
            return int((await db.execute(
                select(func.count()).select_from(model).where(*where))).scalar_one())

        in_project = select(ComposerScenario.scenario_id).where(
            ComposerScenario.project_id == project_id)
        return {
            "scenarios": await n(
                ComposerScenario, ComposerScenario.project_id == project_id),
            "schemes": await n(
                ComposerRunScheme, ComposerRunScheme.project_id == project_id),
            "dataSets": await n(
                ComposerDataSet, ComposerDataSet.scenario_id.in_(in_project)),
        }


async def _disk_full(*args, **kwargs):
    """替身:拷方案这一步失败(磁盘满、连接断之类的落库错误)。"""
    raise RuntimeError("disk full")


async def _names(db, model, column, scenario_id: str) -> list:
    """某个场景名下某一类行的名字,按名字排序。"""
    return (await db.execute(
        select(column).where(model.scenario_id == scenario_id)
        .order_by(column))).scalars().all()


async def _public_copy(copy_sid: str) -> dict | None:
    """公共副本此刻在库里的样子(场景名、方案名、数据集名);不在了 → None。"""
    async with db_module.SessionLocal() as db:
        row = await scenario_store.get_row(db, copy_sid)
        if row is None:
            return None
        return {
            "name": row.name,
            "schemes": await _names(
                db, ComposerRunScheme, ComposerRunScheme.name, copy_sid),
            "dataSets": await _names(
                db, ComposerDataSet, ComposerDataSet.name, copy_sid),
        }


async def test_copy_commits_its_writes_once(client, monkeypatch) -> None:
    """场景行、默认方案、数据集、方案并成一次提交;落库的是完整的一份。"""
    h, _space, dest, sid = await _source(client, "sctx-once")
    uid = await _uid(client, h)
    commits: list[int] = []
    real_commit = AsyncSession.commit

    async def count_commits(self) -> None:
        commits.append(1)
        await real_commit(self)

    business_commits: list[int] = []
    real_record = activity.record

    async def note_commits_so_far(*args, **kwargs):
        business_commits.append(len(commits))   # 事件落账之前,业务提交了几次
        return await real_record(*args, **kwargs)

    monkeypatch.setattr(AsyncSession, "commit", count_commits)
    monkeypatch.setattr(activity, "record", note_commits_so_far)

    async with db_module.SessionLocal() as db:
        out = await scenario_store.copy_scenario(
            db, sid, new_owner="someone", new_owner_id=uid, project_id=dest)
        copy_id = out.meta.scenario_id

    assert business_commits == [1], "场景行、默认方案、数据集、方案应并成一次提交"

    async with db_module.SessionLocal() as db:
        src_schemes = await _names(db, ComposerRunScheme, ComposerRunScheme.name, sid)
        assert await _names(db, ComposerRunScheme, ComposerRunScheme.name, copy_id) == src_schemes
        assert await _names(db, ComposerDataSet, ComposerDataSet.name, copy_id) == ["ds"]


async def test_failing_after_the_scenario_row_leaves_no_copy_behind(
        client, monkeypatch) -> None:
    """场景行写完之后、拷方案时失败:目标项目里一行都没多。"""
    h, space, dest, sid = await _source(client, "sctx-fail")
    before = await _rows(dest)
    monkeypatch.setattr(scheme_store, "copy_schemes", _disk_full)

    with pytest.raises(RuntimeError, match="disk full"):
        await client.post(f"/api/projects/{space}/scenarios/{sid}/copy",
                          headers=h, json={"targetProjectId": dest})
    assert await _rows(dest) == before
    assert await _project_row_is_free(dest)


async def test_a_failed_copy_spares_the_callers_earlier_writes(
        client, monkeypatch) -> None:
    """调用方在复制之前自己有未提交的写入:复制失败后它照常提交自己的那
    部分 —— 写入还在,半份副本没有被这次提交带进库。"""
    h, _space, dest, sid = await _source(client, "sctx-spare")
    uid = await _uid(client, h)
    monkeypatch.setattr(scheme_store, "copy_schemes", _disk_full)
    before = await _rows(dest)

    async with db_module.SessionLocal() as db:
        me = await db.get(User, uid)
        me.display_name = "调用方此前的写入"           # 还没提交
        with pytest.raises(RuntimeError, match="disk full"):
            await scenario_store.copy_scenario(
                db, sid, new_owner="someone", new_owner_id=uid,
                project_id=dest)
        await db.commit()                            # 调用方照常提交自己那部分

    assert await _rows(dest) == before
    async with db_module.SessionLocal() as db:
        assert (await db.get(User, uid)).display_name == "调用方此前的写入"


async def test_a_duplicate_copy_id_is_still_a_conflict_and_nothing_is_written(
        client) -> None:
    """副本 id 撞库:照旧映射成冲突(ValueError),什么都不写。"""
    h, _space, dest, sid = await _source(client, "sctx-dup")
    uid = await _uid(client, h)
    taken = "sc-sctx-dup-taken"
    r = await client.post("/api/scenarios", headers=h, json=make_draft(taken))
    assert r.status_code == 201, r.text
    before = await _rows(dest)

    async with db_module.SessionLocal() as db:
        with pytest.raises(ValueError, match="scenario_id_exists"):
            await scenario_store.copy_scenario(
                db, sid, new_owner="someone", new_owner_id=uid,
                new_sid=taken, project_id=dest)
    assert await _rows(dest) == before


async def test_a_constraint_failure_spares_the_callers_earlier_writes(
        client, monkeypatch) -> None:
    """数据集 / 方案上的约束失败(裸 IntegrityError,场景行已插进去):
    只撤副本自己的行;调用方此前未提交的写入不受牵连 —— commit=False 路径,
    调用方随后照常提交自己那部分。

    修前 ``except IntegrityError`` 里还有一句 ``db.rollback()`` —— SAVEPOINT
    退出时已把副本的行撤干净、外层事务还是活的,这一句把调用方的事务一并
    撤掉。既有「保留调用方写入」用例只注入 RuntimeError(走 SAVEPOINT 的
    自动回滚),盖不到这条分支(评审意见)。"""
    h, _space, dest, sid = await _source(client, "sctx-spare-c")
    uid = await _uid(client, h)
    before = await _rows(dest)

    async def constraint_blowup(*args, **kwargs):
        raise IntegrityError(
            "INSERT INTO run_schemes …", {}, Exception("uq_run_scheme_default"))

    monkeypatch.setattr(scheme_store, "copy_schemes", constraint_blowup)

    async with db_module.SessionLocal() as db:
        me = await db.get(User, uid)
        me.display_name = "调用方此前的写入"           # 还没提交
        with pytest.raises(IntegrityError, match="uq_run_scheme_default"):
            await scenario_store.copy_scenario(
                db, sid, new_owner="someone", new_owner_id=uid,
                project_id=dest, commit=False)
        await db.commit()                            # 调用方照常提交自己那部分

    assert await _rows(dest) == before, "约束失败不该给目标项目留下半份副本"
    async with db_module.SessionLocal() as db:
        assert (await db.get(User, uid)).display_name == "调用方此前的写入"


async def test_a_duplicate_copy_id_spares_the_callers_earlier_writes(
        client) -> None:
    """副本 id 撞库(ValueError 分支,场景行没插进去):调用方的写入同样
    不受牵连 —— 复制的默认路径(commit=True),撞库的 IntegrityError 由
    真实数据库抛出,不是注入的。"""
    h, _space, dest, sid = await _source(client, "sctx-spare-dup")
    uid = await _uid(client, h)
    taken = "sc-sctx-spare-dup-taken"
    r = await client.post("/api/scenarios", headers=h, json=make_draft(taken))
    assert r.status_code == 201, r.text
    before = await _rows(dest)

    async with db_module.SessionLocal() as db:
        me = await db.get(User, uid)
        me.display_name = "调用方此前的写入"
        with pytest.raises(ValueError, match="scenario_id_exists"):
            await scenario_store.copy_scenario(
                db, sid, new_owner="someone", new_owner_id=uid,
                new_sid=taken, project_id=dest)
        await db.commit()

    assert await _rows(dest) == before
    async with db_module.SessionLocal() as db:
        assert (await db.get(User, uid)).display_name == "调用方此前的写入"


# ── 重发布:删旧公共副本 + 复制 ──────────────────────────────────────

async def _add_data_set(client: AsyncClient, h: dict, sid: str, name: str) -> None:
    r = await client.post(f"/api/scenarios/{sid}/data-sets", headers=h,
                          json={"name": name, "rows": [{"a": name}]})
    assert r.status_code == 201, r.text


async def test_republish_is_one_transaction_and_replaces_the_content(
        client, monkeypatch) -> None:
    """重发布 = 删旧 + 复制在同一次事务里:业务只提交一次,公共副本换上新内容。"""
    h, _space, _dest, sid = await _source(client, "sctx-repub")
    r = await client.post(f"/api/scenarios/{sid}/publish", headers=h)
    assert r.status_code == 200, r.text
    copy_sid = scenario_store.public_copy_id(sid)
    old = await _public_copy(copy_sid)
    assert old is not None and old["dataSets"] == ["ds"]
    await _add_data_set(client, h, sid, "ds2")

    commits: list[int] = []
    real_commit = AsyncSession.commit

    async def count_commits(self) -> None:
        commits.append(1)
        await real_commit(self)

    # (这次事件落账带不带提交, 那时业务已经提交了几次)
    notes: list[tuple[bool, int]] = []
    real_record = activity.record

    async def note_commits_so_far(*args, **kwargs) -> None:
        notes.append((kwargs.get("commit", True), len(commits)))
        return await real_record(*args, **kwargs)

    monkeypatch.setattr(AsyncSession, "commit", count_commits)
    monkeypatch.setattr(activity, "record", note_commits_so_far)

    r = await client.post(f"/api/scenarios/{sid}/publish", headers=h)
    assert r.status_code == 200, r.text
    # 副本自己的事件(不带提交)之前,删旧与复制一行都没提交;
    # 路由记在原件轴上的事件(自带提交)之前,业务恰好提交了一次
    assert notes == [(False, 0), (True, 1)], notes
    assert await _public_copy(copy_sid) == {**old, "dataSets": ["ds", "ds2"]}


async def test_a_failed_republish_keeps_the_old_public_copy(
        client, monkeypatch) -> None:
    """重发布时复制中途失败:旧公共副本原样还在、不消失;随后再发布一次能成。"""
    h, _space, _dest, sid = await _source(client, "sctx-repub-fail")
    r = await client.post(f"/api/scenarios/{sid}/publish", headers=h)
    assert r.status_code == 200, r.text
    copy_sid = scenario_store.public_copy_id(sid)
    old = await _public_copy(copy_sid)
    assert old is not None and old["dataSets"] == ["ds"]
    await _add_data_set(client, h, sid, "ds2")
    real_copy_schemes = scheme_store.copy_schemes
    monkeypatch.setattr(scheme_store, "copy_schemes", _disk_full)

    with pytest.raises(RuntimeError, match="disk full"):
        await client.post(f"/api/scenarios/{sid}/publish", headers=h)
    assert await _public_copy(copy_sid) == old, "旧公共副本应原样还在"

    # 只把替身换回来(不要 monkeypatch.undo():框架给引擎换库用的也是
    # 同一个 monkeypatch,一并撤掉会让后续请求指到空 schema 上)
    monkeypatch.setattr(scheme_store, "copy_schemes", real_copy_schemes)
    r = await client.post(f"/api/scenarios/{sid}/publish", headers=h)
    assert r.status_code == 200, r.text
    assert (await _public_copy(copy_sid))["dataSets"] == ["ds", "ds2"]
