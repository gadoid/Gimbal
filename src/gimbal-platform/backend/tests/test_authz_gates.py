"""统一门(授权体系实现方案 §4.3):``require_project()``、
``permits()``、``require_qualified()`` 与 ``lock_project_write()``,以及写端点
的入口 ``require_project_write()``(过门之后立刻锁内重验;接入情况由
``test_authz_write_lock_guard.py`` 盯着)。

端点层面的行为由 HTTP 特征网格钉住(``test_authz_gates_grid.py``:11 种
身份 × 8 种容器状态,逐格对表 C)。这里钉门自己的机制 —— 网格够不到、
或者网格过了也不代表机制还在的几处:

* 顺序:容器不适用先于权限;能力门先于权限;权限先于生命周期;
* 资格:``permits`` 只答权限步;``require_qualified`` 没有能力门与生命周期
  两步,只给「按写键判资格的读面」用,使用处有允许清单(只减不增);
* 收缩动作:表 C 给它单列收缩档的键,同样从 ``require_project_write`` 进,
  归档不构成拒绝、删除态 409 —— 没有不看生命周期的写入口;
* 三态:落进行级管辖即刻 ``ValueError``(方案 9.6),不静默放行也不静默
  拒绝;
* 生命周期冻结的码:删除流程中的封闭优先于端点的专用码;
* 锁内重验读的是锁内的行,不是锁前读进会话缓存的角色与状态(P1-7 /
  P2-5 / R3-7 要堵的竞态)。

竞态用两个会话真造:会话 A 过门之后,会话 B 提交降级 / 移除 / 归档,
再看 A 的锁内重验。不改代码时全绿;把重验拿掉、或改读缓存,对应的
测试必须转红。
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.authz import Subject
from app.authz import behaviors as B
from app.authz import gates as G
from app.authz.gates import lock_project_write, require_project
from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.routers import projects
from app.services.access_token import Principal
from fastapi import HTTPException, status
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError

from tests.helpers import mk_normal_project, mk_user_with_space, role_headers


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(User.id).where(User.username == username))).scalar_one()


async def _public_pid() -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(Project.id).where(Project.kind == Project.KIND_PUBLIC))
        ).scalar_one()


def _codes(exc: pytest.ExceptionInfo[HTTPException]) -> tuple[int, str | None]:
    detail = exc.value.detail
    return exc.value.status_code, detail.get("code") if isinstance(detail, dict) else None


# ── 顺序 ─────────────────────────────────────────────────────────────

async def test_container_closed_is_answered_before_permission(client):
    """「公共项目不可修改」与主体无关:没有技术运营权限的人拿到的也是
    同一个 409,而不是「你没有资格」的 403。不登记容器约束时,同一个人
    才落到权限步。"""
    await role_headers(client, "gt_plain")
    pid = await _public_pid()
    closed = {Project.KIND_PUBLIC: HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "public_project_protected", "message": "公共项目不可修改"})}
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_plain"))
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, pid, "project.update", closed=closed)
        assert _codes(e) == (409, "public_project_protected")
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, pid, "project.update")
        assert _codes(e) == (403, "behavior_forbidden")
        assert e.value.detail["behavior"] == "project.update"
        assert "项目管理员" in e.value.detail["message"]      # 给人看的提示


async def test_capability_gate_precedes_permission(client):
    """§7 能力矩阵关闭的容器,任何人(含平台 admin)都是能力门的
    ``capability_forbidden`` —— 前端按这个码分支,不因主体而异。"""
    await role_headers(client, "gt_ops", role="admin")
    pid = await _public_pid()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_ops"))
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, pid, "project.settings",
                                  capability="project_default_environment")
        assert _codes(e) == (403, "capability_forbidden")


async def test_permission_precedes_lifecycle(client):
    """先判权限再判状态:没有资格的人拿到 403,即使项目同时处于冻结态。"""
    await mk_user_with_space("gt_reader")
    pid = await mk_normal_project("gt-perm-first", {"gt_reader": ProjectMember.ROLE_USER})
    async with db_module.SessionLocal() as db:
        await db.execute(update(Project).where(
            Project.id == pid).values(status=Project.STATUS_ARCHIVED))
        await db.commit()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_reader"))
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, pid, "project.update")
        assert _codes(e) == (403, "behavior_forbidden")
        # 同一个人命中谓词的键(``execute``:任意成员,扩张档)才走到生命
        # 周期步,拿到的是 409
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, pid, "execute")
        assert _codes(e) == (409, "project_not_active")


# ── 三态 ─────────────────────────────────────────────────────────────

async def test_row_governed_behavior_is_a_programming_error(client):
    """落进行级管辖的行为没有项目级门槛可判:即刻 ``ValueError``,不放行
    也不当成拒绝。主体直接命中谓词的(``pa``)照常放行。"""
    await role_headers(client, "gt_row_plain")
    await role_headers(client, "gt_row_ops", role="admin")
    pid = await _public_pid()
    async with db_module.SessionLocal() as db:
        plain = await db.get(User, await _uid("gt_row_plain"))
        with pytest.raises(ValueError, match="行级管辖"):
            await require_project(db, plain, pid, "content.delete")
        ops = await db.get(User, await _uid("gt_row_ops"))
        assert (await require_project(db, ops, pid, "content.delete")).id == pid


async def test_unknown_key_or_missing_project(client):
    await role_headers(client, "gt_missing")
    pid = await _public_pid()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_missing"))
        with pytest.raises(KeyError, match="表 C 未登记"):
            await require_project(db, user, pid, "project.teleport")
        with pytest.raises(HTTPException) as e:
            await require_project(db, user, 10 ** 9, "project.read")
        assert _codes(e) == (404, "not_found")


async def test_subject_accepts_user_principal_or_subject(client):
    """``User``、``Principal``、``Subject`` 三种入参同一个结论。"""
    uid = await mk_user_with_space("gt_three")
    pid = await mk_normal_project("gt-three", {"gt_three": ProjectMember.ROLE_ADMIN})
    async with db_module.SessionLocal() as db:
        user = await db.get(User, uid)
        principal = Principal(user=user, identity_mode="personal")
        subject = Subject(id=uid, platform_role="user")
        for who in (user, principal, subject):
            assert (await require_project(db, who, pid, "member.manage")).id == pid
        with pytest.raises(ValueError, match="platform role"):
            await require_project(db, SimpleNamespace(id=uid, role="root"),
                                  pid, "member.manage")


# ── 资格:permits 与 require_qualified ────────────────────────────────

async def test_permits_answers_the_permission_step_only(client):
    """``permits`` 只回答权限步:直接命中为真、拒绝为假;行级管辖看
    ``row_ok``(与 ``require_project`` 同义),不抛 ``ValueError``。可见性、
    容器约束与生命周期都不归它管 —— 归档的项目上照样只按表 C 回答。"""
    await mk_user_with_space("gt_q_user")
    await mk_user_with_space("gt_q_member")
    await mk_user_with_space("gt_q_admin")
    await role_headers(client, "gt_q_ops", role="admin")     # 平台 admin,非成员
    pid = await mk_normal_project("gt-permits", {
        "gt_q_user": ProjectMember.ROLE_USER,
        "gt_q_member": ProjectMember.ROLE_MEMBER,
        "gt_q_admin": ProjectMember.ROLE_ADMIN})
    pub = await _public_pid()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_q_user"))
        member = await db.get(User, await _uid("gt_q_member"))
        admin = await db.get(User, await _uid("gt_q_admin"))
        ops = await db.get(User, await _uid("gt_q_ops"))
        proj = await db.get(Project, pid)
        # 裁决键:项目管理员为真,其余成员为假
        assert await G.permits(db, admin, proj, "promotion.approve") is True
        assert await G.permits(db, member, proj, "promotion.approve") is False
        # 读键:成员为真;平台 admin 不是成员,为假(D1:不旁路)
        assert await G.permits(db, member, proj, "project.read") is True
        assert await G.permits(db, user, proj, "project.read") is True
        assert await G.permits(db, ops, proj, "project.read") is False
        # 行级管辖(普通项目上如 execution.delete:成员进行级,项目管理员直接
        # 命中):门里是编程错误,这里只看 row_ok;row_ok 救不回真正的拒绝
        assert await G.permits(db, admin, proj, "execution.delete") is True
        assert await G.permits(db, member, proj, "execution.delete") is False
        assert await G.permits(db, member, proj, "execution.delete",
                               row_ok=True) is True
        assert await G.permits(db, member, proj, "promotion.approve",
                               row_ok=True) is False
        # 容器约束不归它管:公共项目上「发起加入」无人有资格(表 C 的格是 —)
        assert await G.permits(db, ops, await db.get(Project, pub),
                               "promotion.request") is False
        # 生命周期不归它管:归档后资格不变
        await db.execute(update(Project).where(Project.id == pid).values(
            status=Project.STATUS_ARCHIVED))
        await db.commit()
        assert await G.permits(db, admin, proj, "promotion.approve") is True
        assert await G.permits(db, member, proj, "promotion.approve") is False


async def test_qualified_gate_has_no_capability_or_lifecycle_step(client):
    """``require_qualified`` = 可见性 404 → 容器不适用 → 权限 403,没有能力门
    与生命周期:归档项目上,有资格的人照样过(预览 / 收缩动作用的闸),
    同一个人走 ``require_project`` 是 409。没资格的成员 403、非成员 404
    (可见性先行,不泄露存在性);扩张动作不走它 —— 使用处另有允许清单
    (``test_qualified_gate_is_used_only_where_registered``)。"""
    await mk_user_with_space("gt_ql_user")
    await mk_user_with_space("gt_ql_member")
    await mk_user_with_space("gt_ql_admin")
    await role_headers(client, "gt_ql_out")
    pid = await mk_normal_project("gt-qualified", {
        "gt_ql_user": ProjectMember.ROLE_USER,
        "gt_ql_member": ProjectMember.ROLE_MEMBER,
        "gt_ql_admin": ProjectMember.ROLE_ADMIN})
    async with db_module.SessionLocal() as db:
        await db.execute(update(Project).where(Project.id == pid).values(
            status=Project.STATUS_ARCHIVED))
        await db.commit()
    pub = await _public_pid()
    async with db_module.SessionLocal() as db:
        admin = await db.get(User, await _uid("gt_ql_admin"))
        member = await db.get(User, await _uid("gt_ql_member"))
        user = await db.get(User, await _uid("gt_ql_user"))
        out = await db.get(User, await _uid("gt_ql_out"))
        assert (await G.require_qualified(
            db, admin, pid, "promotion.approve")).id == pid
        with pytest.raises(HTTPException) as e:
            await require_project(db, admin, pid, "promotion.approve")
        assert _codes(e) == (409, "project_not_active")
        with pytest.raises(HTTPException) as e:
            await G.require_qualified(db, member, pid, "promotion.approve")
        assert _codes(e) == (403, "behavior_forbidden")
        with pytest.raises(HTTPException) as e:
            await G.require_qualified(db, out, pid, "promotion.request")
        assert _codes(e) == (404, "not_found")
        # 行级管辖同样是编程错误,不因少了生命周期一步就放行(成员在
        # execution.delete 上进行级);项目用户在裁决键上是普通的 403
        with pytest.raises(ValueError, match="行级管辖"):
            await G.require_qualified(db, member, pid, "execution.delete")
        with pytest.raises(HTTPException) as e:
            await G.require_qualified(db, user, pid, "promotion.approve")
        assert _codes(e) == (403, "behavior_forbidden")
        # 容器不适用仍排在资格之前
        closed = {Project.KIND_PUBLIC: HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "public_project_promote_forbidden", "message": "—"})}
        with pytest.raises(HTTPException) as e:
            await G.require_qualified(db, admin, pub, "promotion.request",
                                      closed=closed)
        assert _codes(e) == (422, "public_project_promote_forbidden")
        # ``row_ok`` 与 require_project 同义(切片 1f-①):公共库上格是 row 的键,
        # 行级那一段没人负责时即刻 ValueError;带了 row_ok 才放行
        with pytest.raises(ValueError, match="行级管辖"):
            await G.require_qualified(db, member, pub, "integration.manage")
        assert (await G.require_qualified(
            db, member, pub, "integration.manage", row_ok=True)).id == pub


# ── 生命周期冻结的码 ──────────────────────────────────────────────────

def _restore_not_archived(project_status: str) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "project_not_archived",
                "message": f"项目状态为 {project_status},仅归档项目可恢复"})


def test_frozen_code_prefers_closing_over_endpoint_specific():
    """端点的专用码只在「删除流程之外」的冻结态生效;删除流程中的管理面
    封闭更具体,始终是 ``project_not_active``。"""
    active = SimpleNamespace(status=Project.STATUS_ACTIVE)
    archived = SimpleNamespace(status=Project.STATUS_ARCHIVED)
    for proj in (active, archived):
        exc = G._frozen(proj, _restore_not_archived)
        assert (exc.status_code, exc.detail["code"]) == (409, "project_not_archived")
        assert proj.status in exc.detail["message"]
    for status_value in (Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED):
        exc = G._frozen(SimpleNamespace(status=status_value), _restore_not_archived)
        assert (exc.status_code, exc.detail["code"]) == (409, "project_not_active")
        assert "删除流程" in exc.detail["message"]
    # 没有专用码的端点:通用的 project_not_active,文案带状态
    exc = G._frozen(archived)
    assert (exc.status_code, exc.detail["code"]) == (409, "project_not_active")
    assert "archived" in exc.detail["message"]


# ── 锁内重验:读锁内的行,不读会话缓存 ─────────────────────────────────

async def _gate_passed(username: str, pid: int, key: str):
    """会话 A 过门(角色 / 状态在这时读进会话缓存),返回 (会话, 用户,
    项目)。会话保持打开,由调用方关闭。"""
    a = db_module.SessionLocal()
    try:
        user = await a.get(User, await _uid(username))
        proj = await require_project(a, user, pid, key)
    except BaseException:
        await a.close()
        raise
    return a, user, proj


async def test_lock_accepts_when_nothing_changed(client):
    await mk_user_with_space("gt_keep")
    pid = await mk_normal_project("gt-keep", {"gt_keep": ProjectMember.ROLE_ADMIN})
    a, user, proj = await _gate_passed("gt_keep", pid, "member.manage")
    try:
        await lock_project_write(a, user, proj, "member.manage")
    finally:
        await a.close()


async def test_lock_rereads_role_committed_after_the_gate(client):
    """过门时是项目管理员(会话缓存里也是);提交前被降级 —— 锁内重读
    到的是降级后的角色,写点拒绝。读缓存就会放行。"""
    await mk_user_with_space("gt_demoted")
    await mk_user_with_space("gt_keep2")          # 末位管理员之外的另一名
    pid = await mk_normal_project("gt-demoted", {"gt_demoted": ProjectMember.ROLE_ADMIN,
                                                 "gt_keep2": ProjectMember.ROLE_ADMIN})
    a, user, proj = await _gate_passed("gt_demoted", pid, "member.manage")
    try:
        async with db_module.SessionLocal() as b:
            await b.execute(update(ProjectMember).where(
                ProjectMember.project_id == pid,
                ProjectMember.user_id == user.id,
            ).values(role=ProjectMember.ROLE_MEMBER))
            await b.commit()
        with pytest.raises(HTTPException) as e:
            await lock_project_write(a, user, proj, "member.manage")
        assert _codes(e) == (403, "behavior_forbidden")
    finally:
        await a.close()


async def test_lock_rejects_member_removed_after_the_gate(client):
    await mk_user_with_space("gt_removed")
    await mk_user_with_space("gt_keep3")          # 末位管理员之外的另一名
    pid = await mk_normal_project("gt-removed", {"gt_removed": ProjectMember.ROLE_ADMIN,
                                                 "gt_keep3": ProjectMember.ROLE_ADMIN})
    a, user, proj = await _gate_passed("gt_removed", pid, "member.manage")
    try:
        async with db_module.SessionLocal() as b:
            await b.execute(delete(ProjectMember).where(
                ProjectMember.project_id == pid,
                ProjectMember.user_id == user.id))
            await b.commit()
        with pytest.raises(HTTPException) as e:
            await lock_project_write(a, user, proj, "member.manage")
        assert _codes(e) == (404, "not_found")          # 与不可见同口径
    finally:
        await a.close()


async def test_lock_rereads_status_committed_after_the_gate(client):
    """过门时项目是 active;提交前被归档 —— 锁内重读到 archived,写点
    按生命周期档拒绝(归档起禁止管理写入)。"""
    await mk_user_with_space("gt_arch")
    pid = await mk_normal_project("gt-arch", {"gt_arch": ProjectMember.ROLE_ADMIN})
    a, user, proj = await _gate_passed("gt_arch", pid, "project.update")
    try:
        assert proj.status == Project.STATUS_ACTIVE
        async with db_module.SessionLocal() as b:
            await b.execute(update(Project).where(
                Project.id == pid).values(status=Project.STATUS_ARCHIVED))
            await b.commit()
        with pytest.raises(HTTPException) as e:
            await lock_project_write(a, user, proj, "project.update")
        assert _codes(e) == (409, "project_not_active")
    finally:
        await a.close()


# ── 锁内重验的三个口径,与写端点的入口 ──────────────────────────────

async def _assert_row_locked(pid: int):
    """另一个会话对项目行 NOWAIT 加锁必须失败 —— 被测会话确实持有这把锁。
    只看「没报错」证明不了锁在:去掉入口里的锁,这条会红。"""
    async with db_module.SessionLocal() as b:
        with pytest.raises(DBAPIError) as e:
            await b.execute(text(
                "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"), {"pid": pid})
        assert getattr(e.value.orig, "sqlstate", None) == "55P03"    # lock_not_available


async def _assert_row_not_locked(pid: int):
    async with db_module.SessionLocal() as b:
        await b.execute(text("SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                        {"pid": pid})


async def test_lock_passes_row_governed_key_only_with_row_ok(client):
    """公共库上格为行级的键(表 C ``content.write`` = row):锁内求值与门外同
    一个口径 —— 没人负责行级那一段就是编程错误,带了 ``row_ok`` 才放行。"""
    await role_headers(client, "gt_row_plain")
    pid = await _public_pid()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_row_plain"))
        proj = await db.get(Project, pid)
        with pytest.raises(ValueError, match="行级管辖"):
            await lock_project_write(db, user, proj, "content.write")
        await lock_project_write(db, user, proj, "content.write", row_ok=True)


async def test_lock_uses_the_public_key_on_the_public_library(client):
    """``public_key`` 与门外同义:报告定义在公共库另取 ``public.govern``。锁内
    不换键就是另一个结论(content.create 在公共库没有内容,谁都拒)。"""
    await role_headers(client, "gt_pk_plain")
    await role_headers(client, "gt_pk_ops", role="admin")
    pid = await _public_pid()
    async with db_module.SessionLocal() as db:
        plain = await db.get(User, await _uid("gt_pk_plain"))
        ops = await db.get(User, await _uid("gt_pk_ops"))
        proj = await db.get(Project, pid)
        with pytest.raises(HTTPException) as e:
            await lock_project_write(db, ops, proj, "content.create")
        assert _codes(e) == (403, "behavior_forbidden")
        await lock_project_write(db, ops, proj, "content.create",
                                 public_key="public.govern")
        with pytest.raises(HTTPException) as e:
            await lock_project_write(db, plain, proj, "content.create",
                                     public_key="public.govern")
        assert _codes(e) == (403, "behavior_forbidden")
        assert e.value.detail["behavior"] == "public.govern"


async def test_lock_reverifies_lifecycle_by_the_key_profile(client):
    """锁内重验的生命周期按键自己的档判:过门后项目被归档,扩张键
    (``promotion.approve``)锁内回 409;收缩键(``promotion.reject``)归档不
    构成拒绝,锁内照常过、照常持锁。没有「不看生命周期」的写入口 —— 收缩
    动作从同一个入口进,差别只在键的档。"""
    await mk_user_with_space("gt_shrink")
    pid = await mk_normal_project("gt-shrink", {"gt_shrink": ProjectMember.ROLE_ADMIN})
    a, user, proj = await _gate_passed("gt_shrink", pid, "promotion.approve")
    try:
        async with db_module.SessionLocal() as b:
            await b.execute(update(Project).where(
                Project.id == pid).values(status=Project.STATUS_ARCHIVED))
            await b.commit()
        with pytest.raises(HTTPException) as e:
            await lock_project_write(a, user, proj, "promotion.approve")
        assert _codes(e) == (409, "project_not_active")
        await lock_project_write(a, user, proj, "promotion.reject")
        await _assert_row_locked(pid)
    finally:
        await a.close()
    # 删除态管理面封闭:收缩键也冻结,码不换成端点的专用码
    b2, user, proj = await _gate_passed("gt_shrink", pid, "promotion.reject")
    try:
        async with db_module.SessionLocal() as c:
            await c.execute(update(Project).where(
                Project.id == pid).values(status=Project.STATUS_DELETING))
            await c.commit()
        with pytest.raises(HTTPException) as e:
            await lock_project_write(
                b2, user, proj, "promotion.reject",
                frozen_as=lambda s: HTTPException(409, detail={"code": "specific"}))
        assert _codes(e) == (409, "project_not_active")
    finally:
        await b2.close()


async def test_write_entry_gates_then_holds_the_project_row_lock(client):
    """``require_project_write`` = 过门 + 锁内重验:有资格的人拿到项目行,
    并且项目行确实被锁住;门外的拒绝不占锁(只读成员停在 403)。"""
    await mk_user_with_space("gt_writer")
    await mk_user_with_space("gt_w_reader")
    pid = await mk_normal_project("gt-writer", {
        "gt_writer": ProjectMember.ROLE_ADMIN,
        "gt_w_reader": ProjectMember.ROLE_USER})
    a = db_module.SessionLocal()
    try:
        user = await a.get(User, await _uid("gt_writer"))
        proj = await G.require_project_write(a, user, pid, "content.create")
        assert proj.id == pid
        await _assert_row_locked(pid)
    finally:
        await a.close()
    async with db_module.SessionLocal() as db:
        reader = await db.get(User, await _uid("gt_w_reader"))
        with pytest.raises(HTTPException) as e:
            await G.require_project_write(db, reader, pid, "content.create")
        assert _codes(e) == (403, "behavior_forbidden")
        await _assert_row_not_locked(pid)


async def test_shrink_key_write_entry_passes_on_archived_and_locks(client):
    """收缩档的键从同一个写入口进:归档项目上照常过(扩张键在同一状态下
    409),资格照判(只读成员 403),并且持有项目行的锁;删除态 409。"""
    await mk_user_with_space("gt_shrink_w")
    await mk_user_with_space("gt_shrink_reader")
    pid = await mk_normal_project("gt-shrink-write", {
        "gt_shrink_w": ProjectMember.ROLE_ADMIN,
        "gt_shrink_reader": ProjectMember.ROLE_USER})
    async with db_module.SessionLocal() as b:
        await b.execute(update(Project).where(
            Project.id == pid).values(status=Project.STATUS_ARCHIVED))
        await b.commit()
    a = db_module.SessionLocal()
    try:
        user = await a.get(User, await _uid("gt_shrink_w"))
        with pytest.raises(HTTPException) as e:
            await G.require_project_write(a, user, pid, "promotion.approve")
        assert _codes(e) == (409, "project_not_active")
        proj = await G.require_project_write(a, user, pid, "promotion.reject")
        assert proj.id == pid
        await _assert_row_locked(pid)
    finally:
        await a.close()
    async with db_module.SessionLocal() as db:
        reader = await db.get(User, await _uid("gt_shrink_reader"))
        with pytest.raises(HTTPException) as e:
            await G.require_project_write(db, reader, pid, "promotion.reject")
        assert _codes(e) == (403, "behavior_forbidden")
        assert e.value.detail["behavior"] == "promotion.reject"
        await _assert_row_not_locked(pid)
        await db.execute(update(Project).where(
            Project.id == pid).values(status=Project.STATUS_DELETING))
        await db.commit()
    async with db_module.SessionLocal() as db:
        user = await db.get(User, await _uid("gt_shrink_w"))
        # 删除管线第一步撤掉全部成员行;这里保留成员行,看的是门对「仍是
        # 管理员」在删除态下的结论(与特征网格同一布景)
        with pytest.raises(HTTPException) as e:
            await G.require_project_write(db, user, pid, "promotion.reject")
        assert _codes(e) == (409, "project_not_active")


# ── 静态守卫:写端点不得漏掉锁内重验 ───────────────────────────────────

def _http_methods(fn: ast.AsyncFunctionDef) -> set[str]:
    """装饰器 ``@router.patch(...)`` 里的 HTTP 方法(在属性名上,不在参数里)。"""
    return {
        deco.func.attr.upper()
        for deco in fn.decorator_list
        if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute)}


def test_every_project_write_endpoint_reverifies_inside_the_lock():
    """``routers/projects.py`` 里每个过 ``require_project`` 的写端点
    (PATCH / POST / DELETE)都必须接着调 ``lock_project_write``:锁外的
    判定只是预检,写点的授权以锁内重读的角色与状态为准(R3-7 / P1-7 /
    P2-5)。顺序上重验须在过门之后。"""
    tree = ast.parse(Path(projects.__file__).read_text(encoding="utf-8"))
    missing, out_of_order = [], []
    for fn in tree.body:
        if not isinstance(fn, ast.AsyncFunctionDef):
            continue
        if not _http_methods(fn) & {"PATCH", "POST", "DELETE"}:
            continue
        order = [n.func.id for n in ast.walk(fn)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id in ("require_project", "lock_project_write")]
        if order and order[0] == "require_project" and "lock_project_write" not in order:
            missing.append(fn.name)
        elif order and order[0] == "lock_project_write":
            out_of_order.append(fn.name)
    assert not missing, f"写端点没有锁内重验:{missing}"
    assert not out_of_order, f"锁内重验排在过门之前:{out_of_order}"
    checked = [fn.name for fn in tree.body if isinstance(fn, ast.AsyncFunctionDef)
               and _http_methods(fn) & {"PATCH", "POST", "DELETE"}]
    assert "patch_project" in checked and "remove_member" in checked   # 守卫自检:确实扫到了


_GATES = ("require_project", "require_qualified", "permits", "lock_project_write",
          "require_project_write")


def _gate_keys(tree: ast.AST) -> set[str]:
    """最终会传给门(``require_project`` / ``require_qualified`` / ``permits``
    / ``lock_project_write``)的表 C 键,三种写法都要追到:

    * 字面量实参;
    * 在本文件里被赋成表 C 键字面量的变量(``key = "a" if write else "b"``);
    * 经助手函数转发:助手把形参 ``key`` 原样传给门,调用点传给该形参的
      字面量(令牌面的 ``_manage_gate(db, user, pid, "token.read")``)。

    审计动作名等与键同名的字面量(``action="token.revoke"``)不传给门,不算。"""
    bound: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            keys = {n.value for n in ast.walk(node.value)
                    if isinstance(n, ast.Constant)
                    and isinstance(n.value, str) and n.value in B.TABLE_C}
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bound.setdefault(target.id, set()).update(keys)
    funcs = [n for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    used: set[str] = set()
    forward: dict[str, set[str]] = {}       # 助手函数名 → 被转发给门的形参名
    for fn in funcs:
        params = fn.args.args + fn.args.kwonlyargs
        names = [p.arg for p in params]
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in _GATES):
                continue
            args = [*node.args, *(kw.value for kw in node.keywords)]
            for arg in args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    used.add(arg.value)
                elif isinstance(arg, ast.Name):
                    used |= bound.get(arg.id, set())
                    if arg.id in names:
                        forward.setdefault(fn.name, set()).add(arg.id)
    for node in ast.walk(tree):             # 调用点:传给被转发形参的字面量
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in forward):
            continue
        callee = next(f for f in funcs if f.name == node.func.id)
        names = [p.arg for p in callee.args.args]
        for pname in forward[node.func.id]:
            i = names.index(pname) if pname in names else None
            if i is not None and i < len(node.args):
                arg = node.args[i]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    used.add(arg.value)
            for kw in node.keywords:
                if kw.arg == pname and isinstance(kw.value, ast.Constant) \
                        and isinstance(kw.value.value, str):
                    used.add(kw.value.value)
    return used & set(B.TABLE_C)


def test_every_behavior_used_by_routers_has_a_denial_hint():
    """传给门的每个表 C 键都得有人话。``behavior_forbidden`` 的
    ``message`` 是前端直接提示给用户的,缺了会露出「没有在这个项目里
    执行 credential.manage 的权限」这种给开发者看的话(切片 1c 的前两步
    就漏了)。"""
    used: set[str] = set()
    for py in sorted(Path(projects.__file__).parent.glob("*.py")):
        used |= _gate_keys(ast.parse(py.read_text(encoding="utf-8")))
    # 守卫自检:字面量实参、「先赋值再传」、「经助手函数转发」三种写法都扫到了;
    # 经 _hide_missing 包一层的调用(按申请 id 寻址的端点)、传给 permits
    # 分流用的键(列表 / 详情的「见全部」)、分支里各带字面量的键
    # (_require_manage 的解绑)也要扫到
    assert {"project.update", "exec_config.manage", "token.revoke",
            "promotion.request", "promotion.approve", "promotion.reject",
            "carry.batch.manage", "integration.unbind"} <= used
    missing = sorted(k for k in used if k not in G._DENIAL_HINTS)
    assert not missing, f"这些行为键的拒绝提示缺人话:{missing}"


#: ``require_qualified`` 不看生命周期,只能用在登记过的读面(写动作不论扩张
#: 还是收缩,一律走 ``require_project_write``,生命周期按键的档判)。新增一处
#: 须随切片评审说明;键是 (文件, 所在函数)。
_QUALIFIED_SITES: set[tuple[str, str]] = {
    ("project_promotions.py", "analyze"),           # 析出分析:发起前的预览,不落库
    ("adaptations.py", "_require_batch_read"),       # Carry 批的读:按写键判资格
}


def _qualified_sites(tree: ast.AST, rel: str) -> set[tuple[str, str]]:
    """文件里调用 ``require_qualified`` 的位置,记最内层的函数名。"""
    sites: set[tuple[str, str]] = set()

    def visit(node: ast.AST, fn: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn = node.name
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "require_qualified"):
            sites.add((rel, fn))
        for child in ast.iter_child_nodes(node):
            visit(child, fn)

    visit(tree, "<module>")
    return sites


def test_qualified_gate_is_used_only_where_registered():
    """不看生命周期的闸只许用在登记过的位置:按写键判资格的预览 / 读面。
    拿它做写动作是绕开生命周期,即红(收缩动作在表 C 里各有收缩档的键,
    从 ``require_project_write`` 走)。"""
    assert not hasattr(G, "require_qualified_write")   # 不看生命周期的写入口已删
    routers = Path(projects.__file__).parent
    found: set[tuple[str, str]] = set()
    for sub in (routers, routers.parent / "services"):
        for py in sorted(sub.glob("*.py")):
            found |= _qualified_sites(ast.parse(py.read_text(encoding="utf-8")), py.name)
    assert found == _QUALIFIED_SITES
    # 守卫自检:嵌套函数记最内层;属性调用(x.require_qualified)不算
    sample = ("async def outer():\n"
              "    async def inner():\n"
              "        require_qualified(db, u, 1, 'a')\n"
              "    g.require_qualified(db, u, 1, 'a')\n")
    assert _qualified_sites(ast.parse(sample), "s.py") == {("s.py", "inner")}
