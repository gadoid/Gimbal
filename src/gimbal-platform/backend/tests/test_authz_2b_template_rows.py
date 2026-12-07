"""授权体系切片 2b ⑤:集成模板(含订阅面)行能力位 ↔ 端点的一致性。

十一个位登记在 ``authz/row_rules`` 的 ``integration_template``:改 / 只解绑 / 删 /
立即执行 / 确认订阅 / fork / 转为平台模板 / 转移维护者 / 暂停 / 退订 / 启动。
列表、详情与写回包每行下发 ``capabilities``,与端点的门是同一次登记;两个方向
都真打端点 —— 位为真 ⇒ 放行(或停在资源态的 409),位为假 ⇒ 拒绝。

* 普通项目:改 / 只解绑 / 删跟可写角色走(D4,属主不留特权);订阅四位说的是
  「我的那份订阅」—— 没订阅的成员只有「确认订阅」为真,真订阅之后四位随即
  翻上来。被移出项目却还留着订阅行的人位全假:订阅面的键在普通项目是行级格,
  上界不判谁看得到,行条件里登记了表 B ``read``;
* 私有空间:属主一手包办,外人与平台 admin 全假;
* 生命周期:位按上界那个键的档冻结 —— 归档后只剩收缩类(只解绑 / 暂停 / 退订),
  删除态全冻;
* 公共库:fork 对所有读者成立;转为平台模板 = Admin+;改 / 删 / 转移 = 现任
  维护者(平台模板另开给 Admin+)。订阅五位里只有「退订」在公共库留着一格
  (第 1 期出口裁定 5)—— 建模板时给属主播的订阅行与历史遗留的订阅行,持有人
  退得掉;
* 令牌主体(个人 / 项目):只在本令牌注册的行上有位(改 / 删 / 立即执行),其余
  都是 JWT 专属位;位叠在负责人的项目资格之上;
* 四条转移端点的受让人资格同读表 D「公共行维护者 · 指定」。

资源态不进位:未完成确认的订阅、强制暂停原因、在飞执行、套件模板延期、
没绑令牌的「只解绑」—— 端点回 409,位不变。退订没有自己的订阅行时是幂等的
204 空操作(无状态变化,等价于拒绝)。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.authz import row_rules as R
from app.authz.grants import maintainer_assignable
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User
from app.routers._ownership import is_row_owner
from app.services import row_caps
from sqlalchemy import select

from tests.helpers import http_public_project_id, make_draft, role_headers
from tests.inbound_fixtures import publish_scenario
from tests.test_authz_1f_integration_templates import (
    _MNT,
    _SHORT,
    SUBJECTS,
    _outcome,
    _personal_token,
    _project_with_template,
    _seed_public_tpl,
    _set_role,
    _set_status,
    _token_scenario_project,
    _tpl,
    _uid,
    _uname,
)
from tests.test_authz_1f_template_reads import _CONFIRM, _face, _subscription_row

_MANAGE = ("edit", "unbind", "delete")
_SUBSCRIBED = ("run", "subscribe", "pause", "unsubscribe", "resume")
_WRITERS = {"writer", "pad", "ops_pad"}


def _want(*on: str) -> dict[str, bool]:
    """期望位:列出的为真,其余为假。"""
    return {bit: bit in on for bit in R.ROW_RULES["integration_template"]}


async def _detail(client, headers: dict, pid: int, tid: int) -> dict[str, bool]:
    r = await client.get(f"/api/projects/{pid}/integration-tasks/{tid}",
                         headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["capabilities"]


async def _listed(client, headers: dict, pid: int, tid: int) -> dict[str, bool]:
    """项目列表里这一行的位(``attach`` 批量求值)。"""
    r = await client.get(f"/api/projects/{pid}/integration-tasks", headers=headers)
    assert r.status_code == 200, r.text
    return next(it["capabilities"] for it in r.json()["items"] if it["id"] == tid)


async def _more(client, owner: dict, pid: int, tid: int, n: int) -> list[int]:
    """``owner`` 在同一项目里再建 ``n`` 个模板(引用同一场景)。"""
    sid = (await _tpl(tid)).scenario_id
    out = []
    for i in range(n):
        r = await client.post(f"/api/projects/{pid}/integration-tasks",
                              headers=owner,
                              json={"name": f"b5-模板{i}", "scenarioId": sid})
        assert r.status_code == 201, r.text
        out.append(r.json()["id"])
    return out


async def _bind_token(client, headers: dict, name: str, tids) -> None:
    """给这些模板绑一枚 ``headers`` 用户的个人令牌(「只解绑」要有对象)。"""
    await _personal_token(client, headers, name)
    async with db_module.SessionLocal() as s:
        tok_id = (await s.execute(select(AccessToken.id).where(
            AccessToken.name == name))).scalar_one()
        for tid in tids:
            (await s.get(IntegrationTask, tid)).token_id = tok_id
        await s.commit()


def _quiet_workers(monkeypatch) -> None:
    """手动触发只走到认领:不起 worker(排队的执行留在本用例的库里)。"""
    from app.services import execution_queue as eq

    monkeypatch.setattr(eq, "ensure_workers", lambda: None)
    eq.reset_worker_state()


async def _subscribe(client, headers: dict, tid: int):
    """走完确认面:摘要取 DTO,改用个人凭证来源(普通项目模板的缺省来源是项目
    凭证,要用得先有项目凭证池),带 DTO 预览重取指纹后单次提交。"""
    base = f"/api/integration/tasks/{tid}"
    s = await client.get(f"{base}/subscription-summary", headers=headers)
    assert s.status_code == 200, s.text
    dto = dict(s.json()["confirmation"], credentialSource="personal")
    p = await client.post(f"{base}/subscription/preview", headers=headers, json=dto)
    assert p.status_code == 200, p.text
    return await client.post(
        f"{base}/subscribe", headers=headers,
        json={"confirmation": dto, "expectedFingerprint": p.json()["fingerprint"]})


# ── 普通项目:改 / 只解绑 / 删 ───────────────────────────────────────

@pytest.mark.parametrize("subject", SUBJECTS)
async def test_manage_bits_agree_with_the_gates_on_a_normal_project(client, subject):
    """八个身份各看一行:位与三个管理端点同答 —— 可写角色(含非属主的项目
    管理员、平台 admin)三个位都真、端点放行;只读成员(含只读的属主)假、
    403 behavior_forbidden;非成员(含平台 admin)假、404。建模板时给属主播了
    一条确认订阅,所以属主另有订阅四位的真;其余成员只有「确认订阅」。"""
    tag = f"b5-{_SHORT[subject]}"
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    t_unbind, t_delete = await _more(client, headers["writer"], pid, tid, 2)
    await _bind_token(client, headers["outsider"], "b5-bound",
                      (tid, t_unbind, t_delete))
    _platform, role = SUBJECTS[subject]
    want = set(_MANAGE) if subject in _WRITERS else set()
    if subject == "writer":
        want |= set(_SUBSCRIBED)
    elif role is not None:
        want.add("subscribe")

    assert (await client.get(f"/api/projects/{pid}/integration-tasks/{tid}",
                             headers=headers[subject])).status_code == (200 if role else 404)
    if role is not None:                  # 列表(批量求值)与详情同一个位
        assert await _detail(client, headers[subject], pid, tid) == _want(*want)
        assert await _listed(client, headers[subject], pid, tid) == _want(*want)

    base = "/api/integration/tasks"
    edit = await client.patch(f"{base}/{tid}", headers=headers[subject],
                              json={"name": "b5-改名"})
    unbind = await client.patch(f"{base}/{t_unbind}", headers=headers[subject],
                                json={"tokenId": None})
    delete = await client.delete(f"{base}/{t_delete}", headers=headers[subject])
    for bit, r in zip(_MANAGE, (edit, unbind, delete)):
        if bit in want:
            assert r.status_code == 200, (bit, r.text)
        else:
            assert await _outcome(r) == ((403, "behavior_forbidden")
                                         if role == "user" else (404, "not_found")), (
                bit, r.text)


# ── 订阅四位 = 我的那份订阅 ─────────────────────────────────────────

async def test_subscription_bits_are_about_my_own_subscription(client, monkeypatch):
    """没订阅的项目管理员:订阅四位全假,「确认订阅」为真 —— 照着调,执行停在
    「尚未订阅」,暂停 / 启动 404,退订是空操作。真订阅之后回包的位随即翻上
    来,暂停 / 启动 / 立即执行真做成;列表与详情同一个位。"""
    _quiet_workers(monkeypatch)
    pid, headers, tid = await _project_with_template(client, "b5-sub", owner="writer")
    pad = headers["pad"]
    unsubscribed = _want("edit", "unbind", "delete", "subscribe")
    subscribed = _want(*_MANAGE, *_SUBSCRIBED)

    assert await _detail(client, pad, pid, tid) == unsubscribed
    assert await _outcome(await _face(client, pad, tid, "run")) == (409, "subscription_required")
    for face in ("pause", "resume"):
        assert await _outcome(await _face(client, pad, tid, face)) == (404, "subscription_not_found")
    assert (await _face(client, pad, tid, "unsubscribe")).status_code == 204   # 空操作

    r = await _subscribe(client, pad, tid)
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == subscribed
    assert await _detail(client, pad, pid, tid) == subscribed
    assert await _listed(client, pad, pid, tid) == subscribed

    r = await _face(client, pad, tid, "pause")
    assert r.status_code == 200 and r.json()["capabilities"] == subscribed
    assert (await _face(client, pad, tid, "resume")).status_code == 200
    assert (await _face(client, pad, tid, "run")).status_code == 202
    assert await _detail(client, pad, pid, tid) == subscribed


async def test_a_member_removed_from_the_project_keeps_no_bit_even_with_a_leftover_subscription(client):
    """被移出项目的人可能还留着订阅行(移出成员不清理订阅):订阅面的上界在
    普通项目是行级格,不判谁看得到 —— 行条件里的表 B ``read`` 拦住他。他看不
    到这一行(详情 404),照着旧订阅调端点一律 404;按引擎直接求这一行,位全假。"""
    tag = "b5-rmv"
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    who = _uname(tag, "reader")
    await _subscription_row(tid, who, state="idle", reason="")
    assert await _detail(client, headers["reader"], pid, tid) == _want(
        "subscribe", "run", "pause", "unsubscribe", "resume")

    await _set_role(pid, who, None)

    assert (await _face(client, headers["reader"], tid, "detail", pid)).status_code == 404
    for face in ("run", "pause", "resume", "unsubscribe"):
        assert await _outcome(await _face(client, headers["reader"], tid, face)) == (404, "not_found"), face
    async with db_module.SessionLocal() as s:
        caps = (await row_caps.for_row(
            s, await s.get(User, await _uid(who)), "integration_template",
            await s.get(IntegrationTask, tid))).capabilities
    assert caps == _want()


# ── 私有空间 ───────────────────────────────────────────────────────

async def test_private_space_owner_holds_every_bit_but_the_public_only_ones(client, monkeypatch):
    """私有空间:属主八位全真,端点真做成(退订之后订阅四位落下去,再订阅又
    回来);外人与平台 admin 看不到这一行。公共库专属的三位在私有模板上为假,
    端点各自拒绝。"""
    _quiet_workers(monkeypatch)
    owner = await role_headers(client, "b5_pv_own")
    r = await client.post("/api/projects", headers=owner, json={
        "name": "b5-pv", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    pid = r.json()["id"]
    sid = "sc-b5-pv"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks", headers=owner,
                          json={"name": "空间模板", "scenarioId": sid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    everything = _want(*_MANAGE, *_SUBSCRIBED)
    assert r.json()["capabilities"] == everything
    t_unbind, = await _more(client, owner, pid, tid, 1)
    await _bind_token(client, owner, "b5-pv-token", (t_unbind,))

    for stranger in (await role_headers(client, "b5_pv_oth"),
                     await role_headers(client, "b5_pv_ops", role="admin")):
        assert (await client.get(
            f"/api/projects/{pid}/integration-tasks/{tid}",
            headers=stranger)).status_code == 404

    base = f"/api/integration/tasks/{tid}"
    assert (await client.patch(f"/api/integration/tasks/{t_unbind}", headers=owner,
                               json={"tokenId": None})).status_code == 200
    r = await client.post(f"{base}/subscription/pause", headers=owner)
    assert r.status_code == 200 and r.json()["capabilities"] == everything
    assert (await client.post(f"{base}/subscription/resume", headers=owner)).status_code == 200
    assert (await client.delete(f"{base}/subscription", headers=owner)).status_code == 204
    assert await _detail(client, owner, pid, tid) == _want("edit", "unbind", "delete", "subscribe")

    r = await _subscribe(client, owner, tid)
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == everything
    assert (await client.post(f"{base}/run", headers=owner)).status_code == 202
    # 公共库专属的三位:私有模板上为假
    assert await _outcome(await client.post(f"{base}/fork", headers=owner, json={})) == (422, "template_not_public")
    assert await _outcome(await client.post(f"{base}/platformize", headers=owner)) == (422, "scenario_not_public")
    assert await _outcome(await client.post(
        f"{base}/transfer", headers=owner,
        json={"toUserId": await _uid("b5_pv_oth")})) == (404, "not_found")
    assert (await client.delete(base, headers=owner)).status_code == 200


# ── 生命周期 ───────────────────────────────────────────────────────

@pytest.mark.parametrize("status,kept", [
    ("archived", {"unbind", "pause", "unsubscribe"}),   # 归档:只剩收缩类
    ("deleting", set()),                                # 删除态:全冻
])
async def test_lifecycle_freezes_each_bit_by_the_tier_of_its_bound(client, status, kept):
    """位按上界那个键的档冻结:归档后改 / 删 / 立即执行 / 确认订阅 / 启动为假、
    端点 409 project_not_active;只解绑 / 暂停 / 退订(收缩档)照常可做。删除态
    下连收缩类也冻(管理面封闭)。"""
    pid, headers, tid = await _project_with_template(
        client, f"b5-lc-{status}", owner="writer")
    writer = headers["writer"]
    t_unbind, = await _more(client, writer, pid, tid, 1)
    await _bind_token(client, headers["outsider"], "b5-lc-token", (t_unbind,))
    await _set_status(pid, status)

    want = _want(*(set(_MANAGE + _SUBSCRIBED) & kept))
    assert await _detail(client, writer, pid, tid) == want
    assert await _listed(client, writer, pid, tid) == want

    base = f"/api/integration/tasks/{tid}"
    probes = {
        "edit": ("patch", base, {"name": "b5-改名"}),
        "delete": ("delete", base, None),
        "run": ("post", f"{base}/run", None),
        "subscribe": ("post", f"{base}/subscribe",
                      {"confirmation": _CONFIRM, "expectedFingerprint": "b5"}),
        "resume": ("post", f"{base}/subscription/resume", None),
        "pause": ("post", f"{base}/subscription/pause", None),
        "unbind": ("patch", f"/api/integration/tasks/{t_unbind}", {"tokenId": None}),
        "unsubscribe": ("delete", f"{base}/subscription", None),
    }
    for bit, (method, url, body) in probes.items():
        kwargs = {"json": body} if body is not None else {}
        r = await getattr(client, method)(url, headers=writer, **kwargs)
        if bit not in kept:
            assert await _outcome(r) == (409, "project_not_active"), (bit, r.text)
        elif bit == "unsubscribe":
            assert r.status_code == 204, r.text
        else:
            assert r.status_code == 200, (bit, r.text)


# ── 公共库 ─────────────────────────────────────────────────────────

async def test_public_library_governance_bits(client):
    """公共模板:fork 对所有读者成立(真 fork 出自己的副本,回包的位是新行的);
    转为平台模板 = Admin+(维护者自己也不能转);改 / 删 / 转移 = 现任维护者,
    平台模板另开给 Admin+。订阅五位在公共库全假 —— 建模板时给属主播了一条订阅
    (公共模板上不成调度),所以他的「退订」为真,这正是公共库那一格留着的用途;
    转移维护者连带删掉原维护者的订阅,位随之落下。"""
    mnt = await role_headers(client, "b5_pub_mnt")
    other = await role_headers(client, "b5_pub_oth")
    ops = await role_headers(client, "b5_pub_ops", role="admin")
    r = await client.post("/api/scenarios", headers=mnt, json=make_draft("sc-b5-pub"))
    assert r.status_code in (200, 201), r.text
    copy_sid = await publish_scenario("sc-b5-pub")
    pub = await http_public_project_id(client, mnt)
    r = await client.post(f"/api/projects/{pub}/integration-tasks", headers=mnt, json={
        "name": "b5-公共", "scenarioId": copy_sid, "visibility": "public"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    mine = _want(*_MANAGE, "fork", "transfer", "unsubscribe")
    assert r.json()["capabilities"] == mine
    assert await _detail(client, mnt, pub, tid) == mine
    assert await _detail(client, other, pub, tid) == _want("fork")
    assert await _detail(client, ops, pub, tid) == _want("fork", "platformize", "transfer")

    r = await client.post(f"/api/integration/tasks/{tid}/fork", headers=other, json={})
    assert r.status_code == 201, r.text
    mine = r.json()
    assert mine["ownerId"] == await _uid("b5_pub_oth") and mine["projectId"] != pub
    assert mine["capabilities"] == _want(*_MANAGE, *_SUBSCRIBED)    # fork 出的是自己私有空间里的行

    base = f"/api/integration/tasks/{tid}"
    assert await _outcome(await client.patch(base, headers=ops, json={"name": "b5-别人改"})) == (403, "forbidden")
    assert await _outcome(await client.post(f"{base}/platformize", headers=other)) == (403, "behavior_forbidden")
    assert await _outcome(await client.post(f"{base}/platformize", headers=mnt)) == (403, "behavior_forbidden")
    assert (await client.post(f"{base}/platformize", headers=ops)).status_code == 200
    assert await _detail(client, ops, pub, tid) == _want(*_MANAGE, "fork", "platformize", "transfer")

    assert await _outcome(await client.post(
        f"{base}/transfer", headers=other, json={"toUserId": await _uid("b5_pub_ops")})) == (403, "forbidden")
    r = await client.post(f"{base}/transfer", headers=mnt,
                          json={"toUserId": await _uid("b5_pub_oth")})
    assert r.status_code == 200, r.text
    # 换了维护者:位跟着行走
    assert await _detail(client, mnt, pub, tid) == _want("fork")
    assert await _detail(client, other, pub, tid) == _want(*_MANAGE, "fork", "transfer")


async def test_a_leftover_subscription_on_a_public_template_can_still_be_unsubscribed(client):
    """公共模板没有订阅这回事:订阅五位全假,立即执行 / 确认订阅 409,暂停 / 启动
    404。例外是历史遗留的订阅行(表 C 公共库那一格是行级,出口裁定 5):持有人
    的「退订」为真、端点真删;没有遗留行时退订是空操作。fork 对所有读者成立。"""
    await role_headers(client, _MNT)
    plain = await role_headers(client, "b5_pub_legacy")
    tid = await _seed_public_tpl(platform=False)
    pub = await http_public_project_id(client, plain)

    assert await _detail(client, plain, pub, tid) == _want("fork")
    for face, want in (("run", (409, "public_template_dispatch_forbidden")),
                       ("subscribe", (409, "public_template_subscribe_forbidden")),
                       ("pause", (404, "subscription_not_found")),
                       ("resume", (404, "subscription_not_found"))):
        assert await _outcome(await _face(client, plain, tid, face)) == want, face
    assert (await _face(client, plain, tid, "unsubscribe")).status_code == 204   # 空操作

    sid = await _subscription_row(tid, "b5_pub_legacy", state="idle", reason="")
    assert await _detail(client, plain, pub, tid) == _want("fork", "unsubscribe")
    r = await client.get("/api/integration/tasks", headers=plain)
    assert next(it["capabilities"] for it in r.json()["items"]
                if it["id"] == tid) == _want("fork", "unsubscribe")

    assert (await _face(client, plain, tid, "unsubscribe")).status_code == 204
    async with db_module.SessionLocal() as s:
        assert await s.get(IntegrationSubscription, sid) is None       # 真删了
    assert await _detail(client, plain, pub, tid) == _want("fork")


# ── 令牌主体 ───────────────────────────────────────────────────────

async def _mint(client, headers: dict, name: str, *, pid: int | None = None) -> dict:
    """个人令牌(``pid`` 为空)或本项目的项目令牌(负责人 = 签发的项目管理员)。"""
    if pid is None:
        return await _personal_token(client, headers, name)
    r = await client.post(f"/api/projects/{pid}/tokens", headers=headers,
                          json={"name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.mark.parametrize("kind", ("personal", "project"))
async def test_a_token_principal_only_gets_bits_on_the_rows_it_registered(client, monkeypatch, kind):
    """令牌(个人 / 项目)只在本令牌注册的行上有位:改 / 删 / 立即执行三个位,
    且叠在负责人的项目资格上;其余八位都是 JWT 专属位,位为假、令牌照着调必被
    拒。同一负责人的另一枚令牌看这一行与不存在同形。创建回包与列表的位按令牌
    身份求值(不按负责人本人的 JWT 身份)。"""
    _quiet_workers(monkeypatch)
    pid, h, sid = await _token_scenario_project(client, "b5-tk")   # holder: member; pad: admin
    who = h["holder"] if kind == "personal" else h["pad"]
    own = await _mint(client, who, "b5-own", pid=None if kind == "personal" else pid)
    sibling = await _mint(client, who, "b5-sibling")
    mine = _want("edit", "delete", "run")

    r = await client.post("/api/integration/tasks", headers=own, json={
        "name": "令牌注册", "scenarioId": sid, "projectId": pid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["capabilities"] == mine
    listed = {it["id"]: it["capabilities"] for it in (await client.get(
        "/api/integration/tasks", headers=own)).json()["items"]}
    assert listed == {tid: mine}                      # 列表只回本令牌注册的行

    base = f"/api/integration/tasks/{tid}"
    r = await client.patch(base, headers=own, json={"name": "b5-令牌改名"})
    assert r.status_code == 200 and r.json()["capabilities"] == mine
    assert (await client.post(f"{base}/run", headers=own)).status_code == 202
    # JWT 专属位:令牌没有这些入口
    assert await _outcome(await client.patch(base, headers=own, json={"tokenId": None})) == (403, "token_unbind_not_allowed")
    for face in ("subscribe", "pause", "resume"):
        assert (await _face(client, own, tid, face)).status_code == 401, face
    assert (await client.post(f"{base}/fork", headers=own, json={})).status_code == 401
    assert await _outcome(await client.post(f"{base}/platformize", headers=own)) == (404, "not_found")
    assert await _outcome(await client.post(
        f"{base}/transfer", headers=own, json={"toUserId": 1})) == (404, "not_found")
    # 同一负责人的另一枚令牌:这一行对它不存在
    assert tid not in {it["id"] for it in (await client.get(
        "/api/integration/tasks", headers=sibling)).json()["items"]}
    assert await _outcome(await client.patch(base, headers=sibling, json={"name": "b5-冒名"})) == (404, "not_found")
    # 负责人自己(JWT)看同一行:订阅四位与「只解绑」都在
    who_jwt = h["holder"] if kind == "personal" else h["pad"]
    assert await _detail(client, who_jwt, pid, tid) == _want(*_MANAGE, *_SUBSCRIBED)
    # 位为真 → 删:另注册一个来删
    r = await client.post("/api/integration/tasks", headers=own, json={
        "name": "待删", "scenarioId": sid, "projectId": pid})
    assert (await client.delete(f"/api/integration/tasks/{r.json()['id']}", headers=own)).status_code == 200


async def test_token_bits_are_stacked_on_the_holder_project_qualification(client):
    """令牌匹配是收窄规则,不替代项目资格:负责人被降成只读后,本令牌注册的行上
    改 / 删的位落下去(任一成员都有的立即执行留着),端点 403。"""
    pid, h, sid = await _token_scenario_project(client, "b5tk2")
    own = await _mint(client, h["holder"], "b5-tk2")
    r = await client.post("/api/integration/tasks", headers=own, json={
        "name": "令牌注册", "scenarioId": sid, "projectId": pid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    await _set_role(pid, "if1_b5tk2_holder", "user")

    listed = {it["id"]: it["capabilities"] for it in (await client.get(
        "/api/integration/tasks", headers=own)).json()["items"]}
    assert listed == {tid: _want("run")}
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=own,
                           json={"name": "b5-降级后改名"})
    assert await _outcome(r) == (403, "behavior_forbidden")


# ── 转移端点的受让人资格读表 D ─────────────────────────────────────

async def test_transfer_refuses_an_unassignable_transferee(client):
    """受让人的资格(表 D「公共行维护者 · 指定」):不存在、停用、系统账号、现任
    维护者 → 422 transferee_invalid,维护者不变;在职的非现任 → 放行。"""
    await role_headers(client, _MNT)
    mnt = await role_headers(client, _MNT)
    await role_headers(client, "b5_tr_gone")
    await role_headers(client, "b5_tr_robot")
    await role_headers(client, "b5_tr_ok")
    async with db_module.SessionLocal() as s:
        (await s.get(User, await _uid("b5_tr_gone"))).is_active = False
        (await s.get(User, await _uid("b5_tr_robot"))).is_system = True
        await s.commit()
    tid = await _seed_public_tpl(platform=False)
    base = f"/api/integration/tasks/{tid}/transfer"
    for to in (99999994, await _uid(_MNT), await _uid("b5_tr_gone"), await _uid("b5_tr_robot")):
        assert await _outcome(await client.post(base, headers=mnt, json={"toUserId": to})) == (422, "transferee_invalid"), to
    assert (await _tpl(tid)).owner_id == await _uid(_MNT)

    assert (await client.post(base, headers=mnt, json={"toUserId": await _uid("b5_tr_ok")})).status_code == 200
    assert (await _tpl(tid)).owner_id == await _uid("b5_tr_ok")


@pytest.mark.parametrize("exists,active,system,current", [
    (e, a, y, c) for e in (False, True) for a in (False, True)
    for y in (False, True) for c in (False, True)])
def test_maintainer_assignable_is_the_rule_the_four_endpoints_used_to_inline(
        exists, active, system, current):
    """表 D 这一行与四条转移端点原先各自内联的判定逐格等价(行为保持)。"""
    transferee = None
    if exists:
        transferee = type("U", (), {"id": 7, "is_active": active, "is_system": system})()
    row = type("Row", (), {"owner_id": 7 if current else 8})()
    inlined = (transferee is None or not transferee.is_active or transferee.is_system
               or is_row_owner(transferee, row))
    assert maintainer_assignable(transferee, row) is (not inlined)


@pytest.mark.parametrize("module, endpoint", [
    ("scenarios", "transfer_scenario"), ("suites", "transfer_suite"),
    ("report_definitions", "transfer_definition"), ("integration", "transfer_task"),
])
def test_every_transfer_endpoint_reads_the_transferee_rule_from_table_d(module, endpoint):
    """四条转移端点的受让人资格只从 ``maintainer_assignable`` 读:各调用恰好
    一次,不再在端点里内联属主比较。"""
    tree = ast.parse((Path(__file__).parents[1] / "app" / "routers" / f"{module}.py")
                     .read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.AsyncFunctionDef) and n.name == endpoint)
    called = [n.func.id for n in ast.walk(fn)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert called.count("maintainer_assignable") == 1
    assert "is_row_owner" not in called
