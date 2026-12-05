"""授权体系切片 1f-③:集成模板的创建面与治理面。

* 项目路径新建读表 C ``integration.create``:先权限后状态 —— 归档项目上
  只读成员 403(切换前状态闸在角色闸之前,回 409),可写成员照旧 409;
  公共库整格交给行级(引用的公共场景的维护者,由创建核心判);
* 转为平台模板读 ``public.govern``:可见性 404 → 非公共 422(容器约束,
  先于权限)→ 公共库 ∧ Admin+。切换前平台角色判定在最前面:别人私有
  空间里的模板,外人 403、平台 admin 422 —— 都泄露了存在性;
* 转移维护者读 ``content.transfer`` + 表 B:回答不变(网格 0 格差异),
  这里钉行级与「仅公共模板」;
* 旧形态 ``project_scoped._project`` 与零调用的 ``_ownership.ensure_owner``
  随之退役。

网格(``test_authz_gates_grid.py`` 的 tc_create / tz_platformize /
tt_transfer)钉的是 HTTP 层逐格等于表 C;这里钉网格里放不进去的几样。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.integration_task import IntegrationTask
from sqlalchemy import func, select

from tests.helpers import http_public_project_id, make_draft, role_headers
from tests.inbound_fixtures import publish_scenario
from tests.test_authz_1f_integration_templates import (
    _MNT,
    _SHORT,
    SUBJECTS,
    _outcome,
    _project_with_template,
    _seed_public_tpl,
    _set_status,
    _tpl,
    _uid,
    _uname,
)

_PLATFORMIZE = "/api/integration/tasks/{tid}/platformize"
_TRANSFER = "/api/integration/tasks/{tid}/transfer"


async def _same_as_ghost(r, client, headers: dict, url: str, **kw) -> bool:
    """「与不存在同形」:整个响应体与打在不存在的 id 上的一字不差。"""
    ghost = await client.request(r.request.method, url.format(tid=99999993),
                                 headers=headers, **kw)
    return (r.status_code, r.json()) == (ghost.status_code, ghost.json())


# ── 转为平台模板:表 C public.govern ────────────────────────────────

@pytest.mark.parametrize("subject", SUBJECTS)
async def test_platformize_judges_the_container_before_the_platform_role(client, subject):
    """普通项目里的模板:成员(不论项目角色、不论平台身份)422
    scenario_not_public —— 人人都做不成的事,对谁都回同一个具体的回答;
    非成员 404。切换前平台角色判定在最前面:非 Admin+ 一律 403 forbidden,
    非成员的平台 admin 反而 422(看得见别人项目里的模板)。"""
    _pid, headers, tid = await _project_with_template(
        client, f"pz3-{_SHORT[subject]}", owner="writer")

    r = await client.post(_PLATFORMIZE.format(tid=tid), headers=headers[subject])

    _platform, role = SUBJECTS[subject]
    assert await _outcome(r) == (
        (422, "scenario_not_public") if role is not None else (404, "not_found"))
    assert (await _tpl(tid)).is_platform_template is False


async def test_private_space_template_stays_invisible_on_platformize(client):
    """私有空间里的模板:属主 422(未公开到公共项目);外人与平台 admin 都是
    404 —— 平台身份不旁路私有空间。切换前属主 / 外人 403、平台 admin 422。"""
    owner = await role_headers(client, "if1_pz3_own")
    r = await client.post("/api/projects", headers=owner, json={
        "name": "if1-pz3-own", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    pid = r.json()["id"]
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft("sc-if1-pz3-own"))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks", headers=owner,
                          json={"name": "空间模板", "scenarioId": "sc-if1-pz3-own"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    other = await role_headers(client, "if1_pz3_oth")
    ops = await role_headers(client, "if1_pz3_ops", role="admin")
    url = _PLATFORMIZE.format(tid=tid)

    got_owner = await _outcome(await client.post(url, headers=owner))
    got_other = await _outcome(await client.post(url, headers=other))
    got_ops = await _outcome(await client.post(url, headers=ops))

    assert got_owner == (422, "scenario_not_public")
    assert got_other == got_ops == (404, "not_found")
    assert (await _tpl(tid)).is_platform_template is False


@pytest.mark.parametrize("who", ("maintainer", "other", "admin", "super"))
async def test_platformize_is_public_library_governance(client, who):
    """公共库:Admin+ 放行并真置标记(幂等);其余 403 behavior_forbidden ——
    表 C 的拒绝(切换前 403 forbidden),维护者本人不是 Admin+ 也不能自己转。"""
    headers = {
        "maintainer": await role_headers(client, _MNT),
        "other": await role_headers(client, "if1_pz3_pub2"),
        "admin": await role_headers(client, "if1_pz3_adm", role="admin"),
        "super": await role_headers(client, "if1_pz3_sup", role="super_admin"),
    }[who]
    await role_headers(client, _MNT)             # 造数的维护者:不依赖用例顺序
    tid = await _seed_public_tpl(platform=False)
    url = _PLATFORMIZE.format(tid=tid)

    first = await _outcome(await client.post(url, headers=headers))
    again = await _outcome(await client.post(url, headers=headers))

    want = (200, None) if who in ("admin", "super") else (403, "behavior_forbidden")
    assert first == again == want, (who, first, again)
    assert (await _tpl(tid)).is_platform_template is (want[0] == 200)


async def test_removed_template_is_invisible_on_the_governance_faces(client):
    """软删的公共模板:转平台模板、转移都与不存在同形(整个响应体),不会
    借治理面复活。"""
    mnt = await role_headers(client, _MNT)
    ops = await role_headers(client, "if1_rm3_ops", role="admin")
    tid = await _seed_public_tpl(platform=False)
    r = await client.delete(f"/api/integration/tasks/{tid}", headers=mnt)
    assert r.status_code == 200, r.text

    plat = await client.post(_PLATFORMIZE.format(tid=tid), headers=ops)
    move = await client.post(_TRANSFER.format(tid=tid), headers=ops,
                             json={"toUserId": await _uid("if1_rm3_ops")})

    assert await _same_as_ghost(plat, client, ops, _PLATFORMIZE)
    assert await _same_as_ghost(move, client, ops, _TRANSFER,
                                json={"toUserId": await _uid("if1_rm3_ops")})
    row = await _tpl(tid)
    assert row.removed_at is not None and row.is_platform_template is False


async def test_template_outside_any_project_is_missing_on_the_governance_faces(client):
    """不在任何项目里的遗留行:没有容器可判,对谁都与不存在同形。"""
    await role_headers(client, _MNT)
    ops = await role_headers(client, "if1_go3_ops", role="admin")
    async with db_module.SessionLocal() as s:
        row = IntegrationTask(
            name="if1-go3-孤儿", owner_id=await _uid(_MNT), target_type="scenario",
            scenario_id=None, project_id=None, is_platform_template=False)
        s.add(row)
        await s.commit()
        tid = row.id

    plat = await client.post(_PLATFORMIZE.format(tid=tid), headers=ops)
    move = await client.post(_TRANSFER.format(tid=tid), headers=ops,
                             json={"toUserId": await _uid("if1_go3_ops")})

    assert await _same_as_ghost(plat, client, ops, _PLATFORMIZE)
    assert await _same_as_ghost(move, client, ops, _TRANSFER,
                                json={"toUserId": await _uid("if1_go3_ops")})
    assert (await _tpl(tid)).is_platform_template is False


# ── 转移维护者:表 C content.transfer + 表 B(行为保持)────────────────

@pytest.mark.parametrize("who", ("maintainer", "other", "admin"))
async def test_transfer_answers_are_unchanged(client, who):
    """转移维护者:公共模板上行级 = 现任维护者 ∨ Admin+(表 B),其余 403
    forbidden;放行就真转移。切换前后同答(行为保持的钉子)。"""
    await role_headers(client, "if1_tr3_dne")    # 受让人:在职普通用户
    await role_headers(client, _MNT)             # 造数的维护者:不依赖用例顺序
    headers = {
        "maintainer": await role_headers(client, _MNT),
        "other": await role_headers(client, "if1_tr3_oth"),
        "admin": await role_headers(client, "if1_tr3_ops", role="admin"),
    }[who]
    tid = await _seed_public_tpl(platform=False)

    got = await _outcome(await client.post(
        _TRANSFER.format(tid=tid), headers=headers,
        json={"toUserId": await _uid("if1_tr3_dne")}))

    want = (403, "forbidden") if who == "other" else (200, None)
    assert got == want
    assert ((await _tpl(tid)).owner_id == await _uid("if1_tr3_dne")) is (want[0] == 200)


@pytest.mark.parametrize("who", ("writer", "pad", "ops_pad", "ops_nonmember", "outsider"))
async def test_transfer_is_only_for_public_templates(client, who):
    """普通项目里的模板没有「转移维护者」这回事(表 C content.transfer 在
    普通项目没有内容):对谁都 404,项目里的平台 admin 也是;属主不变。"""
    tag = f"tr3-{_SHORT[who]}"
    _pid, headers, tid = await _project_with_template(client, tag, owner="writer")

    got = await _outcome(await client.post(
        _TRANSFER.format(tid=tid), headers=headers[who],
        json={"toUserId": await _uid(_uname(tag, "outsider"))}))

    assert got == (404, "not_found")
    assert (await _tpl(tid)).owner_id == await _uid(_uname(tag, "writer"))


# ── 新建:表 C integration.create ───────────────────────────────────

@pytest.mark.parametrize("subject", ("reader", "ops_reader", "writer", "pad", "outsider"))
async def test_create_answers_permission_before_lifecycle(client, subject):
    """归档项目上新建模板:只读成员 403 behavior_forbidden(切换前状态闸在
    角色闸之前,回 409),可写成员 409 project_not_active,非成员 404;一行没建。"""
    tag = f"cr3-{_SHORT[subject]}"
    pid, headers, _tid = await _project_with_template(client, tag, owner="writer")
    await _set_status(pid, "archived")

    got = await _outcome(await client.post(
        f"/api/projects/{pid}/integration-tasks", headers=headers[subject],
        json={"name": "归档后新建", "scenarioId": f"sc-if1-{tag}"}))

    _platform, role = SUBJECTS[subject]
    assert got == ((404, "not_found") if role is None
                   else (409, "project_not_active") if role != "user"
                   else (403, "behavior_forbidden")), subject
    async with db_module.SessionLocal() as s:
        assert (await s.execute(
            select(func.count()).select_from(IntegrationTask).where(
                IntegrationTask.project_id == pid,
                IntegrationTask.name == "归档后新建"))).scalar_one() == 0


async def test_public_create_leaves_the_row_to_the_scenario_maintainer(client):
    """公共库的创建格是行级:门放行之后由创建核心判「引用的公共场景的
    维护者」(表 B scenario.write)—— 维护者 201,别人 422 scenario_not_owned
    (创建核心自己的回答,与切换前相同)。"""
    mnt = await role_headers(client, "if1_pc3_mnt")
    other = await role_headers(client, "if1_pc3_oth")
    r = await client.post("/api/scenarios", headers=mnt,
                          json=make_draft("sc-if1-pc3"))
    assert r.status_code in (200, 201), r.text
    copy_sid = await publish_scenario("sc-if1-pc3")
    pid = await http_public_project_id(client, mnt)
    body = {"name": "pc3-公共模板", "scenarioId": copy_sid, "visibility": "public"}

    got = await _outcome(await client.post(
        f"/api/projects/{pid}/integration-tasks", headers=other, json=body))

    assert got == (422, "scenario_not_owned")
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=mnt, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["projectId"] == pid


# ── 旧形态退役 ─────────────────────────────────────────────────────

def test_legacy_gate_shapes_are_gone():
    """``project_scoped._project``(不带行为键的项目面门:切片 1d 之后只剩
    集成模板新建一处)与 ``_ownership.ensure_owner``(属主单判,零调用)
    随本步退役 —— 项目面的门只此一处(``authz.gates``)。"""
    from app.routers import _ownership, project_scoped

    assert not hasattr(project_scoped, "_project")
    assert not hasattr(project_scoped, "_nf")
    assert not hasattr(_ownership, "ensure_owner")
