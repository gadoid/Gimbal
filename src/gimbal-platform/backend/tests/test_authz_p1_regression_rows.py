"""授权体系第 1 期出口:方案 §9.6「回归用例」里此前没有接口层用例的格。

出口核对时把 §9.6 的十六行逐格对了一遍(回执见方案附 G)。多数已由各切片的
专项与网格钉住;这里补的是对下来缺的几样,钉的都是**现行**行为 —— 第 1 期
没有改这些格的结论:

* 公共库三行(风险表 R6 点名要防「维护者的权限被误收」):非维护者且非平台
  admin 删公共副本 403;公共场景集的转移(平台 admin 放行、路人 403);平台
  admin 编辑公共副本 403、下架放行;
* 集成模板转移的受让人三条件(不在职 / 系统账号 / 现任 → 422);
* 令牌邀请后被吊销:接任 409、拒绝放行;接任路径的提交前资格复验;
* 停用成员:加不进项目、不进选人名录;另有有效管理员时停用的管理员行可以
  改角色、可以移除。

§9.6「停用成员」里「项目已无有效管理员时移除或降级唯一的停用管理员行:409」
一格没有用例,也补不了:活跃普通项目由库层延迟约束保证至少一名有效管理员
(§20),没有有效管理员就没人过得了 ``member.manage`` 门;归档项目的成员写先被
生命周期门回 409。它是逻辑层的防御分支,同口径的可达一格(降级唯一有效管理员、
另有停用的管理员行 → 409)由 ``test_authz_s14_projects.py`` 钉着。
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.composer_scenario import ComposerScenario
from app.models.integration_task import IntegrationTask
from app.models.project import ProjectMember
from app.models.suite import Suite
from app.models.user import User
from sqlalchemy import select, update

from tests.helpers import make_draft, mk_normal_project, role_headers

_ADMIN, _MEMBER = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


def _tag() -> str:
    """用例内唯一的小写标签(进场景 id、套件名)。"""
    return uuid4().hex[:8]


def _code(r) -> tuple[int, str | None]:
    """(状态码, detail.code);detail 是纯字符串时码为 None。"""
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


# ── 公共库:场景 / 场景集的公共副本 ───────────────────────────────────

def _url(kind: str, ident) -> str:
    return f"/api/scenarios/{ident}" if kind == "scenario" else f"/api/suites/{ident}"


async def _public_copy(client, h: dict, kind: str, tag: str):
    """维护者 ``h`` 名下的一件公共副本,返回它的 id(场景:字符串;场景集:整数)。"""
    sid = f"sc-p1-{tag}"
    r = await client.post("/api/scenarios", headers=h, json=make_draft(sid))
    assert r.status_code in (200, 201), r.text
    assert (await client.post(f"/api/scenarios/{sid}/publish",
                              headers=h)).status_code == 200
    if kind == "scenario":
        return f"{sid}-public"
    r = await client.post("/api/suites", headers=h,
                          json={"name": f"p1-{tag}", "description": ""})
    assert r.status_code == 201, r.text
    suite_id = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{suite_id}/members", headers=h,
                          json={"scenarioIds": [sid]})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/suites/{suite_id}/publish", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["suiteId"]


async def _edit(client, kind: str, ident, h: dict):
    """就地编辑公共副本:场景整体保存草稿;场景集改描述。"""
    if kind == "scenario":
        draft = (await client.get(f"/api/scenarios/{ident}/draft",
                                  headers=h)).json()
        return await client.put(f"/api/scenarios/{ident}", headers=h, json=draft)
    return await client.patch(f"/api/suites/{ident}", headers=h,
                              json={"description": "p1 编辑"})


async def _unpublish(client, kind: str, ident, h: dict):
    if kind == "scenario":
        return await client.post(f"/api/scenarios/{ident}/unpublish", headers=h)
    return await client.delete(f"/api/suites/{ident}/publish", headers=h)


async def _copy_owner(kind: str, ident) -> int:
    async with db_module.SessionLocal() as s:
        if kind == "scenario":
            return (await s.execute(select(ComposerScenario.owner_id).where(
                ComposerScenario.scenario_id == ident))).scalar_one()
        return (await s.get(Suite, ident)).owner_id


@pytest.mark.parametrize("kind", ("scenario", "suite"))
async def test_public_copy_delete_takes_the_maintainer_or_a_platform_admin(
        client, kind):
    """非维护者且非平台 admin 删公共副本:403,副本还在;平台 admin(非维护者):204。"""
    maintainer = await role_headers(client, "p1_del_mnt")
    reader = await role_headers(client, "p1_del_rdr")
    admin = await role_headers(client, "p1_del_adm", role="admin")
    ident = await _public_copy(client, maintainer, kind, _tag())

    r = await client.delete(_url(kind, ident), headers=reader)
    assert r.status_code == 403, r.text
    assert (await client.get(_url(kind, ident), headers=reader)).status_code == 200
    assert (await client.delete(_url(kind, ident), headers=admin)).status_code == 204


@pytest.mark.parametrize("kind", ("scenario", "suite"))
async def test_public_copy_transfer_takes_the_maintainer_or_a_platform_admin(
        client, kind):
    """其余人转移公共副本:403 not_maintainer,维护者不变;平台 admin:放行就真转移。
    (现任维护者放行、原维护者转移后即 403 由 test_authz_s16_transfer.py 钉着。)"""
    maintainer = await role_headers(client, "p1_tr_mnt")
    outsider = await role_headers(client, "p1_tr_out")
    admin = await role_headers(client, "p1_tr_adm", role="admin")
    await role_headers(client, "p1_tr_done")            # 受让人:在职普通用户
    done_uid = await _uid("p1_tr_done")
    ident = await _public_copy(client, maintainer, kind, _tag())
    url = f"{_url(kind, ident)}/transfer"

    r = await client.post(url, headers=outsider, json={"toUserId": done_uid})
    assert _code(r) == (403, "not_maintainer"), r.text
    assert await _copy_owner(kind, ident) == await _uid("p1_tr_mnt")
    r = await client.post(url, headers=admin, json={"toUserId": done_uid})
    assert r.status_code == 200, r.text
    assert await _copy_owner(kind, ident) == done_uid


@pytest.mark.parametrize("kind", ("scenario", "suite"))
async def test_public_copy_cannot_be_edited_in_place_while_ops_can_unpublish(
        client, kind):
    """D3(2026-12-08):公共副本是只读快照 —— 平台 admin 与维护者就地编辑均
    403(要改公共版须改原件后重新发布);平台 admin 下架仍放行。"""
    maintainer = await role_headers(client, "p1_ed_mnt")
    admin = await role_headers(client, "p1_ed_adm", role="admin")
    ident = await _public_copy(client, maintainer, kind, _tag())

    assert (await _edit(client, kind, ident, admin)).status_code == 403
    assert (await _edit(client, kind, ident, maintainer)).status_code == 403
    assert (await _unpublish(client, kind, ident, admin)).status_code == 200


# ── 集成模板转移:受让人 ──────────────────────────────────────────────

@pytest.mark.parametrize("bad", ("inactive", "system", "current"))
async def test_template_transfer_rejects_an_invalid_transferee(client, bad):
    """受让人不在职、是系统账号、就是现任维护者:422 transferee_invalid,维护者
    不变;同一枚模板转给在职普通用户放行(正向对照)。"""
    await role_headers(client, "p1_tt_mnt")            # 现任维护者(普通用户)
    admin = await role_headers(client, "p1_tt_adm", role="admin")
    await role_headers(client, "p1_tt_ok")
    await role_headers(client, "p1_tt_off")
    mnt_uid, ok_uid, off_uid = (await _uid("p1_tt_mnt"), await _uid("p1_tt_ok"),
                                await _uid("p1_tt_off"))
    from app.services.zone import public_project_id

    async with db_module.SessionLocal() as s:
        system = User(username="p1_tt_sys", display_name="", password_hash="!",
                      role="user", is_system=True)
        s.add(system)
        await s.execute(update(User).where(User.id == off_uid).values(is_active=False))
        await s.flush()
        tpl = IntegrationTask(name="p1-公共", owner_id=mnt_uid, target_type="scenario",
                              scenario_id=None, project_id=await public_project_id(s))
        s.add(tpl)
        await s.commit()
        tid, sys_uid = tpl.id, system.id
    url = f"/api/integration/tasks/{tid}/transfer"
    to = {"inactive": off_uid, "system": sys_uid, "current": mnt_uid}[bad]

    r = await client.post(url, headers=admin, json={"toUserId": to})
    assert _code(r) == (422, "transferee_invalid"), r.text
    async with db_module.SessionLocal() as s:
        assert (await s.get(IntegrationTask, tid)).owner_id == mnt_uid
    r = await client.post(url, headers=admin, json={"toUserId": ok_uid})
    assert r.status_code == 200, r.text


# ── 项目令牌:邀请之后 ────────────────────────────────────────────────

async def _invited_token(client, names: str):
    """甲在项目里签一枚项目令牌并邀请乙接任(待确认)。返回
    (项目 id, 令牌 id, 甲的头, 乙的头, 甲的 uid, 乙的 uid)。"""
    a_name, c_name = f"p1_{names}_a", f"p1_{names}_c"
    a = await role_headers(client, a_name)
    c = await role_headers(client, c_name)
    pid = await mk_normal_project(f"p1-{names}", {a_name: _ADMIN, c_name: _ADMIN})
    base = f"/api/projects/{pid}/tokens"
    r = await client.post(base, headers=a, json={"name": names})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    c_uid = await _uid(c_name)
    r = await client.put(f"{base}/{tid}/holder", headers=a, json={"userId": c_uid})
    assert r.status_code == 200 and r.json()["pending"] is True, r.text
    return pid, tid, a, c, await _uid(a_name), c_uid


async def test_a_revoked_token_can_still_be_declined_but_not_accepted(client):
    """邀请后令牌被吊销:接任 409 token_revoked(终态只读),负责人与待定标记原样;
    拒绝放行 —— 清掉待定标记,无害。"""
    pid, tid, a, c, a_uid, c_uid = await _invited_token(client, "rv")
    base = f"/api/projects/{pid}/tokens"
    assert (await client.delete(f"{base}/{tid}", headers=a)).status_code == 200

    r = await client.post(f"{base}/{tid}/holder/accept", headers=c)
    assert _code(r) == (409, "token_revoked"), r.text
    async with db_module.SessionLocal() as s:
        tok = await s.get(AccessToken, tid)
        assert tok.principal_id == a_uid and tok.holder_pending_id == c_uid
    r = await client.post(f"{base}/{tid}/holder/decline", headers=c)
    assert r.status_code == 200, r.text
    assert r.json()["holderPendingId"] is None


async def test_takeover_rechecks_qualification_before_commit(client, monkeypatch):
    """接任路径的提交前复验:过门之后、提交之前接任人失格 → 409
    holder_not_project_admin,负责人与待定标记都不变(整笔回滚)。写点锁内重验
    之后,入口预检后还能失格的只剩同一事务里的改写。"""
    pid, tid, _a, c, a_uid, c_uid = await _invited_token(client, "tk")
    from app.services import integration_runner as ir

    async def _demote_midflight(db, token_id, new_holder):
        # 迁移钩子返回前把接任人降级(走请求自己的会话)
        await db.execute(update(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == new_holder).values(role=_MEMBER))

    monkeypatch.setattr(ir, "rebind_token_templates", _demote_midflight)
    r = await client.post(f"/api/projects/{pid}/tokens/{tid}/holder/accept",
                          headers=c)
    assert _code(r) == (409, "holder_not_project_admin"), r.text
    async with db_module.SessionLocal() as s:
        tok = await s.get(AccessToken, tid)
        assert tok.principal_id == a_uid and tok.holder_pending_id == c_uid
        role = (await s.execute(select(ProjectMember.role).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == c_uid))).scalar_one()
    assert role == _ADMIN                  # 同一事务里的降级一并回滚


# ── 停用成员 ─────────────────────────────────────────────────────────

async def test_an_inactive_account_cannot_join_and_stays_out_of_the_roster(client):
    """停用账号加不进项目(422 member_invalid),也不出现在选人名录。"""
    root = await role_headers(client, "p1_im_root", role="super_admin")
    pad = await role_headers(client, "p1_im_pad")
    await role_headers(client, "p1_im_off")
    pid = await mk_normal_project("p1-inactive", {"p1_im_pad": _ADMIN})
    off_uid = await _uid("p1_im_off")

    async def roster() -> set[int]:
        r = await client.get("/api/users/roster", headers=pad)
        assert r.status_code == 200, r.text
        return {u["id"] for u in r.json()["items"]}

    assert off_uid in await roster()                  # 在职时在名录里(对照)
    r = await client.patch(f"/api/users/{off_uid}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text
    assert off_uid not in await roster()
    r = await client.post(f"/api/projects/{pid}/members", headers=pad,
                          json={"userId": off_uid})
    assert _code(r) == (422, "member_invalid"), r.text
    async with db_module.SessionLocal() as s:
        assert (await s.execute(select(ProjectMember.user_id).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == off_uid))).scalar_one_or_none() is None


async def test_an_inactive_admin_row_can_be_retrained_or_removed_while_another_valid_admin_remains(
        client):
    """另有有效管理员时:改已停用管理员行的角色放行,升回去也不增加有效管理员数,
    移除同样放行(末位保护数的是有效管理员)。"""
    root = await role_headers(client, "p1_ga_root", role="super_admin")
    pad = await role_headers(client, "p1_ga_pad")
    await role_headers(client, "p1_ga_ghost")
    pid = await mk_normal_project("p1-ghost-admin", {"p1_ga_pad": _ADMIN})
    ghost_uid = await _uid("p1_ga_ghost")
    base = f"/api/projects/{pid}/members"
    r = await client.post(base, headers=pad, json={"userId": ghost_uid})
    assert r.status_code == 201, r.text
    r = await client.patch(f"{base}/{ghost_uid}", headers=pad, json={"role": _ADMIN})
    assert r.status_code == 200, r.text
    r = await client.patch(f"/api/users/{ghost_uid}", headers=root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text

    r = await client.patch(f"{base}/{ghost_uid}", headers=pad, json={"role": _MEMBER})
    assert r.status_code == 200, r.text
    r = await client.patch(f"{base}/{ghost_uid}", headers=pad, json={"role": _ADMIN})
    assert r.status_code == 200, r.text
    r = await client.delete(f"{base}/{ghost_uid}", headers=pad)
    assert r.status_code == 204, r.text
