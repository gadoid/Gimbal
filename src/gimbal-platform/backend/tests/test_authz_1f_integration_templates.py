"""授权体系切片 1f-①:集成模板的管理面(改 / 删)读表 C ``integration.manage``。

方案 §4.4 / D4 / 附 A:管理权从属主制改为角色制 —— 普通项目里可写角色的
成员都能改、删,属主不留特权;私有空间仍是属主;公共库整格交给行级(表 B
``integration_template.write``:现任维护者,或平台模板 × Admin+)。改与删都是
扩张动作,归档 / 删除态 409(删此前不过状态门)。

网格(``test_authz_gates_grid.py`` 的 tp_* / tpp_*)钉的是 HTTP 层逐格等于
表 C;这里钉网格里放不进去的几样:只读的属主、被移出项目的属主、令牌面
(行事实「注册令牌」叠在负责人的项目资格之上)、「只解绑」在归档项目上的
收缩通道、行能力位 ``edit`` 与门一致(管理权的旧投影 ``canManage`` 随第 2 期
切片 2c ⑥ 退役,三个面都不再下发)。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.authz.row_rules import ROW_FACTS
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.integration_task import IntegrationTask
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.routers._ownership import can_pure
from app.routers.integration import _token_owns
from sqlalchemy import select, update

from tests.helpers import make_draft, mk_normal_project, role_headers

#: 身份 → (平台角色, 普通项目里的成员行;None = 不是成员)。``ro_owner`` 在
#: 造数时是可写角色(建模板要可写),建完再降成只读
SUBJECTS: dict[str, tuple[str, str | None]] = {
    "ro_owner": ("user", "user"),
    "writer": ("user", "member"),
    "pad": ("user", "admin"),
    "reader": ("user", "user"),
    "ops_pad": ("admin", "admin"),
    "ops_reader": ("admin", "user"),
    "outsider": ("user", None),
    "ops_nonmember": ("admin", None),
}
_FACES = ("patch", "delete")
#: 身份 → 用例标签里的短码(不含下划线:标签会进场景 id)
_SHORT = {"ro_owner": "roo", "writer": "wri", "pad": "pad", "reader": "rea",
          "ops_pad": "opa", "ops_reader": "opr", "outsider": "out",
          "ops_nonmember": "opn"}


async def _outcome(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


def _uname(tag: str, name: str) -> str:
    """用例里的用户名:标签里的连字符换成下划线(用户名不带连字符)。"""
    return f"if1_{tag.replace('-', '_')}_{name}"


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _set_role(pid: int, username: str, role: str | None) -> None:
    uid = await _uid(username)
    async with db_module.SessionLocal() as s:
        m = (await s.execute(select(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == uid))).scalar_one_or_none()
        if role is None:
            await s.delete(m)
        else:
            m.role = role
        await s.commit()


async def _set_status(pid: int, status: str) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(
            Project.id == pid).values(status=status))
        await s.commit()


async def _face(client, headers: dict, tid: int, face: str):
    """两个管理面。改带一个真字段(过门就真改),删真软删。"""
    if face == "patch":
        return await client.patch(f"/api/integration/tasks/{tid}",
                                  headers=headers, json={"name": "if1-改名"})
    return await client.delete(f"/api/integration/tasks/{tid}", headers=headers)


async def _tpl(tid: int) -> IntegrationTask:
    async with db_module.SessionLocal() as s:
        return await s.get(IntegrationTask, tid)


async def _project_with_template(client, tag: str, *, owner: str, ro_owner="user"
                                 ) -> tuple[int, dict[str, dict], int]:
    """普通项目(八个身份按 SUBJECTS 入成员,``ro_owner`` 的角色可指定)+
    项目内场景 + ``owner`` 建的一个模板(走项目路径,真行)。返回
    (项目 id, 各身份的请求头, 模板 id)。"""
    names = {name: _uname(tag, name) for name in SUBJECTS}
    roles = {name: role for name, (_platform, role) in SUBJECTS.items()}
    roles["ro_owner"] = ro_owner
    headers = {name: await role_headers(client, names[name], role=role)
               for name, (role, _r) in SUBJECTS.items()}
    pid = await mk_normal_project(f"if1-{tag}", {
        names[name]: role for name, role in roles.items() if role is not None})
    sid = f"sc-if1-{tag}"
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=headers["pad"], json=make_draft(sid))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=headers[owner],
                          json={"name": "if1-模板", "scenarioId": sid})
    assert r.status_code == 201, r.text
    return pid, headers, r.json()["id"]


async def _personal_token(client, headers: dict, name: str) -> dict:
    """给 ``headers`` 的用户签一枚个人令牌,返回带这枚令牌的请求头。"""
    r = await client.post("/api/access-tokens", headers=headers, json={
        "kind": "personal", "name": name, "ttlDays": 30,
        "scope": {"aliases": [], "authIds": []}})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _token_row_id(name: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(AccessToken.id).where(
            AccessToken.name == name))).scalar_one()


# ── 普通项目:角色制 ────────────────────────────────────────────────

def _expected(subject: str) -> tuple[int, str | None]:
    """表 C integration.manage 在普通项目上的格 = 可写角色(与是不是属主无关)。"""
    _platform, role = SUBJECTS[subject]
    if role is None:
        return (404, "not_found")               # 非成员:项目不可见
    if role == "user":
        return (403, "behavior_forbidden")      # 只读成员:可见、不可写
    return (200, None)                          # 可写角色


@pytest.mark.parametrize("face", _FACES)
@pytest.mark.parametrize("owner", ("ro_owner", "writer"))
@pytest.mark.parametrize("subject", SUBJECTS)
async def test_manage_faces_follow_writable_roles(client, subject, owner, face):
    """D4:普通项目里改、删模板 = 可写角色 —— 非属主的项目管理员、开发者放行;
    只读的属主改、删自己的模板 403;非成员 404。切换前是属主制:非属主一律
    403, 只读的属主反而放行。"""
    tag = f"{_SHORT[subject]}-{_SHORT[owner]}-{face[:2]}"   # 场景 id 只许连字符
    pid, headers, tid = await _project_with_template(
        client, tag, owner=owner, ro_owner="member")
    await _set_role(pid, _uname(tag, "ro_owner"), "user")    # 建完模板再降成只读

    got = await _outcome(await _face(client, headers[subject], tid, face))

    assert got == _expected(subject), (subject, owner, face)
    row = await _tpl(tid)
    if got[0] == 200:
        assert (row.removed_at is not None) if face == "delete" \
            else (row.name == "if1-改名")                      # 过门就真做(正向对照)
    else:
        assert row.removed_at is None and row.name == "if1-模板"   # 被挡下时一行没动


@pytest.mark.parametrize("face", _FACES)
async def test_removed_owner_gets_the_same_answer_as_a_missing_id(client, face):
    """被移出项目的属主:对原项目的模板不可见,改、删与不存在同形。"""
    tag = f"rmv-{face}"
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    await _set_role(pid, _uname(tag, "writer"), None)

    ghost = await _outcome(await _face(client, headers["writer"], 99999991, face))
    got = await _outcome(await _face(client, headers["writer"], tid, face))

    assert got == ghost == (404, "not_found")
    assert (await _tpl(tid)).removed_at is None


@pytest.mark.parametrize("face", _FACES)
async def test_denial_carries_the_behavior_and_a_human_hint(client, face):
    """项目级上界的拒绝:403 behavior_forbidden,带 behavior 键与人话。"""
    _pid, headers, tid = await _project_with_template(
        client, f"hint-{face}", owner="writer")

    r = await _face(client, headers["reader"], tid, face)

    assert r.status_code == 403, r.text
    assert r.json()["detail"]["behavior"] == "integration.manage"
    assert "可写角色" in r.json()["detail"]["message"]


# ── 私有空间 ───────────────────────────────────────────────────────

@pytest.mark.parametrize("face", _FACES)
async def test_private_space_template_is_managed_by_its_owner_only(client, face):
    """私有空间不变:属主放行;外人、平台 admin 都是 404(不旁路)。"""
    owner = await role_headers(client, f"if1_pv_{face}_own")
    r = await client.post("/api/projects", headers=owner, json={
        "name": f"if1-pv-{face}", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    pid = r.json()["id"]
    sid = f"sc-if1-pv-{face}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks", headers=owner,
                          json={"name": "空间模板", "scenarioId": sid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    other = await role_headers(client, f"if1_pv_{face}_oth")
    ops = await role_headers(client, f"if1_pv_{face}_ops", role="admin")

    assert await _outcome(await _face(client, other, tid, face)) == (404, "not_found")
    assert await _outcome(await _face(client, ops, tid, face)) == (404, "not_found")
    assert await _outcome(await _face(client, owner, tid, face)) == (200, None)


# ── 公共库:行级管辖 ────────────────────────────────────────────────

_MNT = "if1_pub_mnt"                 # 公共模板的维护者(普通用户)


async def _seed_public_tpl(*, platform: bool, token_id: int | None = None
                           ) -> int:
    """公共项目里造一个模板(维护者 = _MNT),返回模板 id。"""
    from app.services.zone import public_project_id

    async with db_module.SessionLocal() as s:
        row = IntegrationTask(
            name="if1-公共", owner_id=await _uid(_MNT), target_type="scenario",
            scenario_id=None, project_id=await public_project_id(s),
            is_platform_template=platform, token_id=token_id)
        s.add(row)
        await s.commit()
        return row.id


@pytest.mark.parametrize("face", _FACES)
@pytest.mark.parametrize("who", ("maintainer", "other", "ops"))
async def test_public_library_leaves_the_whole_cell_to_the_row_level(client, who, face):
    """公共库:非平台的公共模板只有维护者能改、删(平台 admin 也是 403);
    平台模板的维护者与平台 admin 都放行;其余 403。切换前后的答案相同。"""
    mnt = await role_headers(client, _MNT)
    other = await role_headers(client, f"if1_pub_{face}_oth")
    ops = await role_headers(client, f"if1_pub_{face}_ops", role="admin")
    headers = {"maintainer": mnt, "other": other, "ops": ops}[who]

    plain = await _seed_public_tpl(platform=False)
    got_plain = await _outcome(await _face(client, headers, plain, face))
    plat = await _seed_public_tpl(platform=True)
    got_plat = await _outcome(await _face(client, headers, plat, face))

    assert got_plain == ((200, None) if who == "maintainer" else (403, "forbidden")), (who, face)
    assert got_plat == ((403, "forbidden") if who == "other" else (200, None)), (who, face)


# ── 生命周期 ───────────────────────────────────────────────────────

@pytest.mark.parametrize("face", _FACES)
@pytest.mark.parametrize("status", ("archived", "deleting"))
async def test_manage_faces_are_frozen_once_the_project_closes(client, status, face):
    """改与删都是扩张动作:归档 / 删除态 409 project_not_active(删此前不过
    状态门 —— 归档项目里属主照删不误)。删除流程中是管理面封闭的文案。"""
    pid, headers, tid = await _project_with_template(
        client, f"fz-{status[:2]}-{face[:2]}", owner="writer")
    await _set_status(pid, status)

    r = await _face(client, headers["writer"], tid, face)

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    assert ("删除流程" in r.json()["detail"]["message"]) == (status == "deleting")
    assert ("集成模板" in r.json()["detail"]["message"]) == (status == "archived")
    assert (await _tpl(tid)).removed_at is None


async def test_unbind_alone_still_checks_qualification_on_archived_project(client):
    """「只解绑」是收缩动作:归档项目上照常可做,但不看生命周期不等于不看
    资格 —— 只读成员 403、非成员 404,资格步与扩张动作相同。"""
    pid, headers, tid = await _project_with_template(client, "ub-ql", owner="writer")
    tok_owner = await role_headers(client, "if1_ub_ql_tk")
    await _personal_token(client, tok_owner, "if1-ub-ql")
    tok_id = await _token_row_id("if1-ub-ql")
    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, tid)
        tpl.token_id = tok_id
        await s.commit()
    await _set_status(pid, "archived")

    got_reader = await _outcome(await client.patch(
        f"/api/integration/tasks/{tid}", headers=headers["reader"], json={"tokenId": None}))
    got_outsider = await _outcome(await client.patch(
        f"/api/integration/tasks/{tid}", headers=headers["outsider"], json={"tokenId": None}))

    assert got_reader == (403, "behavior_forbidden")
    assert got_outsider == (404, "not_found")
    assert (await _tpl(tid)).token_id is not None             # 没被解绑


async def _template_with_bound_token(client, tag: str):
    """项目里的一个模板,绑着一枚个人令牌;返回 (项目 id, 各身份的请求头, 模板 id,
    令牌 id)。"""
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    await _personal_token(client, await role_headers(client, f"if1_{tag}_tk"),
                          f"if1-{tag}")
    tok_id = await _token_row_id(f"if1-{tag}")
    async with db_module.SessionLocal() as s:
        tpl = await s.get(IntegrationTask, tid)
        tpl.token_id = tok_id
        await s.commit()
    return pid, headers, tid, tok_id


async def test_unbind_alone_works_on_archived_project(client):
    """正向对照:归档项目上,有资格的人(可写角色)「只解绑」做成 —— 收缩档
    的键在归档项目上不冻结(表 C ``integration.unbind``)。"""
    pid, headers, tid, _tok = await _template_with_bound_token(client, "ub-ok")
    await _set_status(pid, "archived")

    got = await _outcome(await client.patch(
        f"/api/integration/tasks/{tid}", headers=headers["writer"],
        json={"tokenId": None}))

    assert got == (200, None)
    assert (await _tpl(tid)).token_id is None


async def test_unbind_alone_is_closed_once_the_project_is_deleting(client):
    """「只解绑」是收缩档:活动与归档可做,删除态 409 —— 管理面封闭对它同样
    成立。此前它借写键的资格、走不看生命周期的闸,删除中的项目上仍可解绑。"""
    pid, headers, tid, tok_id = await _template_with_bound_token(client, "ub-dl")
    await _set_status(pid, "deleting")

    got = await _outcome(await client.patch(
        f"/api/integration/tasks/{tid}", headers=headers["writer"],
        json={"tokenId": None}))

    assert got == (409, "project_not_active")
    assert (await _tpl(tid)).token_id == tok_id             # 没被解绑


# ── 令牌面 ─────────────────────────────────────────────────────────

async def _token_scenario_project(client, tag: str) -> tuple[int, dict[str, dict], str]:
    """普通项目(注册人 = 可写成员)+ 项目内场景,给令牌注册模板用。"""
    holder = await role_headers(client, f"if1_{tag}_holder")
    pad = await role_headers(client, f"if1_{tag}_pad")
    pid = await mk_normal_project(f"if1-{tag}", {
        f"if1_{tag}_holder": "member", f"if1_{tag}_pad": "admin"})
    sid = f"sc-if1-{tag}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=pad,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    return pid, {"holder": holder, "pad": pad}, sid


async def _register_with_token(client, tok_headers: dict, pid: int, sid: str) -> int:
    r = await client.post("/api/integration/tasks", headers=tok_headers, json={
        "name": "令牌注册", "scenarioId": sid, "projectId": pid})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.parametrize("face", _FACES)
async def test_token_manages_only_the_rows_it_registered(client, face):
    """行事实「注册令牌」:令牌只能改、删本令牌注册的模板;同一用户的另一枚
    令牌、别人的令牌都是 404(不泄露存在性)。"""
    pid, h, sid = await _token_scenario_project(client, f"tk1-{face}")
    tok_a = await _personal_token(client, h["holder"], f"if1-tk1a-{face}")
    tok_b = await _personal_token(client, h["holder"], f"if1-tk1b-{face}")
    other_h = await role_headers(client, f"if1_tk1_{face}_oth")
    tok_c = await _personal_token(client, other_h, f"if1-tk1c-{face}")
    tid = await _register_with_token(client, tok_a, pid, sid)

    for stranger in (tok_b, tok_c):
        assert await _outcome(
            await _face(client, stranger, tid, face)) == (404, "not_found"), face
    assert await _outcome(await _face(client, tok_a, tid, face)) == (200, None)


async def test_token_cannot_unbind_itself(client):
    """D26:解绑 = 转由 JWT 管理,令牌路径不能解绑自己 —— 本令牌注册的模板
    403 token_unbind_not_allowed;别的令牌注册的模板先按行事实 404(不泄露
    存在性,判序同切换前);JWT 管理者(可写成员)照常解绑。"""
    pid, h, sid = await _token_scenario_project(client, "tk4")
    tok_a = await _personal_token(client, h["holder"], "if1-tk4a")
    tok_b = await _personal_token(client, h["holder"], "if1-tk4b")
    tid = await _register_with_token(client, tok_a, pid, sid)
    url = f"/api/integration/tasks/{tid}"

    own = await _outcome(await client.patch(url, headers=tok_a, json={"tokenId": None}))
    stranger = await _outcome(await client.patch(url, headers=tok_b, json={"tokenId": None}))
    jwt = await _outcome(await client.patch(url, headers=h["pad"], json={"tokenId": None}))

    assert own == (403, "token_unbind_not_allowed")
    assert stranger == (404, "not_found")
    assert jwt == (200, None)
    assert (await _tpl(tid)).token_id is None


async def test_token_face_is_stacked_on_the_holder_project_qualification(client):
    """令牌匹配是收窄规则,叠在负责人的项目资格之上(§3.9):负责人被降成
    只读后,本令牌注册的模板也改不了 —— 403 behavior_forbidden(切换前令牌
    面不看项目角色,照样能改)。"""
    pid, h, sid = await _token_scenario_project(client, "tk2")
    tok_a = await _personal_token(client, h["holder"], "if1-tk2")
    tid = await _register_with_token(client, tok_a, pid, sid)
    await _set_role(pid, "if1_tk2_holder", "user")

    got = await _outcome(await _face(client, tok_a, tid, "patch"))

    assert got == (403, "behavior_forbidden")
    assert (await _tpl(tid)).name == "令牌注册"                # 一行没动


async def test_token_cannot_turn_a_platform_template_private(client):
    """资源约束与主体种类无关:令牌注册的模板被公开 / 转为平台模板后,令牌
    绑定并不剥离 —— 此前「平台模板恒为公共」这道闸只在 JWT 分支里有,令牌
    面能把平台模板转回私有(切片 1f-① 顺手补上)。维护者本人的令牌、平台
    模板:资格与行级都过,停在资源约束 409。"""
    mnt = await role_headers(client, _MNT)
    tok = await _personal_token(client, mnt, "if1-tk3")
    tid = await _seed_public_tpl(platform=True, token_id=await _token_row_id("if1-tk3"))

    r = await client.patch(f"/api/integration/tasks/{tid}", headers=tok,
                           json={"visibility": "private"})

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "platform_template_public"
    from app.services.zone import public_project_id

    async with db_module.SessionLocal() as s:
        row = await s.get(IntegrationTask, tid)
        assert row.is_platform_template
        assert row.project_id == await public_project_id(s)     # 仍是公共行


# ── 投影 ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("who,demote,want", [
    ("writer", False, True),      # 属主(可写角色)
    ("pad", False, True),         # 非属主的项目管理员(D4:切换前 False)
    ("ops_pad", False, True),
    ("reader", False, False),
    ("writer", True, False),      # 只读的属主(D4:切换前 True)
    ("pad", True, True),          # 属主降成只读,不影响别的可写角色
])
async def test_edit_capability_agrees_with_the_gate(client, who, demote, want):
    """列表 / 详情的行能力位 ``edit`` 与门同一口径(权限步 + 公共库的行级
    那一段;项目活跃时与改面之前的旧投影取值一致)。管理权的旧投影
    ``canManage``(不看生命周期的那一位)随授权体系切片 2c ⑥ 退役:详情、
    列表、卡片三个面都不再下发,前端只读行能力位。"""
    pid, headers, tid = await _project_with_template(
        client, f"pj-{who[:3]}-{'d' if demote else 'w'}", owner="writer")
    if demote:
        await _set_role(pid, _uname(f"pj-{who[:3]}-d", "writer"), "user")

    detail = await client.get(
        f"/api/projects/{pid}/integration-tasks/{tid}", headers=headers[who])
    listed = await client.get(
        f"/api/projects/{pid}/integration-tasks", headers=headers[who])
    cards = await client.post("/api/integration/cards", headers=headers[who],
                              json={"ids": [f"fn:{tid}"]})

    assert detail.status_code == 200, detail.text
    assert "canManage" not in detail.json()
    assert detail.json()["capabilities"]["edit"] is want
    rows = [it for it in listed.json()["items"] if it["id"] == tid]
    assert [it["capabilities"]["edit"] for it in rows] == [want]
    assert all("canManage" not in it for it in listed.json()["items"])
    card_rows = [it for it in cards.json()["items"] if it["id"] == f"fn:{tid}"]
    assert len(card_rows) == 1 and "canManage" not in card_rows[0]
    # 「与门一致」按字面验:改模板的那扇门对同一个主体给出同样的结论
    gate = await client.patch(f"/api/integration/tasks/{tid}",
                              headers=headers[who], json={"name": "改一下"})
    assert gate.status_code == (200 if want else 403), gate.text


async def test_edit_capability_in_the_public_library(client):
    """公共库整格交给行级:现任维护者能改自己的(平台)模板;平台 admin 对
    没有平台标记的行不命中,对平台模板命中(表 B 谓词 platform_admin)。"""
    await role_headers(client, _MNT)
    mnt = await role_headers(client, _MNT)
    ops = await role_headers(client, "if1_pj_pub_ops", role="admin")
    plain = await _seed_public_tpl(platform=False)
    plat = await _seed_public_tpl(platform=True)

    async def flag(headers: dict, tid: int) -> bool:
        listed = await client.get("/api/integration/tasks", headers=headers)
        row = next(it for it in listed.json()["items"] if it["id"] == tid)
        assert "canManage" not in row            # 旧投影退役(切片 2c ⑥)
        return row["capabilities"]["edit"]

    assert await flag(mnt, plain) and await flag(mnt, plat)
    assert not await flag(ops, plain) and await flag(ops, plat)


# ── 登记 ───────────────────────────────────────────────────────────

def test_platform_admin_predicate_needs_the_platform_mark():
    """表 B 谓词 platform_admin:公共项目 ∧ 平台模板标记 ∧ ops.write,缺一
    不可;没有标记的行上平台 admin 不命中(那是维护者的事)。"""
    admin = SimpleNamespace(role="admin", id=2)

    def hit(row) -> bool:
        return can_pure(admin, "integration_template", "write", row,
                        public_project_id=900, project_roles={},
                        private_project_ids=frozenset())

    assert hit(SimpleNamespace(owner_id=1, project_id=900, is_platform_template=True))
    assert not hit(SimpleNamespace(owner_id=1, project_id=900, is_platform_template=False))
    assert not hit(SimpleNamespace(owner_id=1, project_id=900))          # 没有标记列


def test_registered_token_is_a_row_fact_evaluated_by_token_owns():
    """令牌隔离登记为行事实「注册令牌」,求值在 _token_owns:行的 token_id
    等于主体的 token_id,且行未软删。"""
    assert "registered_token" in ROW_FACTS
    tok = SimpleNamespace(token_id=7)
    assert _token_owns(tok, SimpleNamespace(token_id=7, removed_at=None))
    assert not _token_owns(SimpleNamespace(token_id=8),
                           SimpleNamespace(token_id=7, removed_at=None))    # 别的令牌
    assert not _token_owns(tok, SimpleNamespace(token_id=None, removed_at=None))   # JWT 注册的行
    assert not _token_owns(tok, SimpleNamespace(token_id=7, removed_at="x"))       # 已软删
