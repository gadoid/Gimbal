"""授权体系切片 2b ②:项目令牌行能力位 ↔ 令牌端点的一致性。

列表与详情每枚下发 ``capabilities``(九个位,登记在 ``app.authz.row_rules`` 的
``project_token``),与各端点的门是同一次登记。同源不能只靠读代码,两个方向
都要真打端点:

* **位为真 ⇒ 端点放行**:列表说能做的,照着做不得回 403 / 404;
* **位为假 ⇒ 端点拒绝**:列表说不能的,照着做必被拒(404 ``token_not_found``、
  403 ``behavior_forbidden``、409 ``token_revoked`` / ``project_not_active``),
  不会悄悄生效;
* **列表位 = 详情位**:同一主体、同一枚,两处下发的位相同;
* **端点的门 = 位的上界**:结构守卫(键写成调用里的字面量,靠这条钉着它与
  登记一致)。

本文件的第一遍抓到一处缺口:已吊销的令牌再吊销回 200(经 ``revoke_core`` 的
幂等分支),却照样记一条吊销审计 —— 位为假而端点放行,审计还记了一件没发生的
事。项目令牌面已收口为 409 ``token_revoked``(与同行其余写端点同一个码);
个人令牌面的再吊销幂等不变(它的幂等分支在审计之前就返回,且不在行能力位的
登记范围里)。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.authz import row_rules as R
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.permission import AuditLog
from app.models.project import ProjectMember
from app.models.user import User
from app.routers import project_tokens as tokens_router
from app.services import access_token as at
from app.services import row_caps
from sqlalchemy import select

from tests.helpers import mk_normal_project, role_headers

_A, _M = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER
_MANAGE = ("renew", "regenerate", "rescope", "setCallback", "rotateSecret",
            "setAdhoc", "rebind")
_EVERY = (*_MANAGE, "revoke", "accept", "decline")


def _bits(manage: bool = False, *, revoke: bool = False, accept: bool = False,
          decline: bool = False) -> dict[str, bool]:
    """十个位的期望值:七个签发类同真同假,吊销 / 接任 / 拒绝各算各的。"""
    return {**dict.fromkeys(_MANAGE, manage), "revoke": revoke,
            "accept": accept, "decline": decline}


def _code(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _issue(client, h: dict, pid: int) -> int:
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                          json={"name": "t"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _list_bits(client, h: dict, pid: int) -> dict[int, dict]:
    """列表的位,按令牌 id 索引。"""
    r = await client.get(f"/api/projects/{pid}/tokens", headers=h)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()["items"]}


async def _detail(client, h: dict, pid: int, tid: int) -> dict:
    r = await client.get(f"/api/projects/{pid}/tokens/{tid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _row_bits(h_uid: int, tid: int) -> dict[str, bool]:
    """经求值函数直接取位 —— 给读不到令牌管理面的主体用(被降级的接任人:
    管理面只对项目管理员开放,列表回 403,位无从经接口看)。端点在门后判的
    与这里下发的,是 ``row_caps`` 同一次求值。"""
    async with db_module.SessionLocal() as s:
        caps = await row_caps.for_row(
            s, await s.get(User, h_uid), "project_token",
            await s.get(AccessToken, tid))
    return caps.capabilities


async def _audit_count(action: str, tid: int) -> int:
    async with db_module.SessionLocal() as s:
        audits = (await s.execute(select(AuditLog).where(
            AuditLog.action == "project.token.write"))).scalars().all()
    return sum(1 for a in audits if (a.detail or {}).get("tokenId") == tid
               and (a.detail or {}).get("op") == action)


# ── 签发类 / 吊销:未吊销时都能做,吊销之后都收口 ──────────────────────

async def test_a_live_token_shows_its_manage_bits_and_the_endpoints_agree(client):
    pad = await role_headers(client, "b2_live_pad")
    pid = await mk_normal_project("b2-live", {"b2_live_pad": _A})
    tid = await _issue(client, pad, pid)
    base = f"/api/projects/{pid}/tokens/{tid}"
    live = _bits(manage=True, revoke=True)
    assert set(live) == set(_EVERY)
    assert (await _list_bits(client, pad, pid))[tid] == live
    detail = await _detail(client, pad, pid, tid)
    assert detail["capabilities"] == live and detail["holderPendingId"] is None

    calls = {
        "renew": ("post", "renew", {"ttlDays": 30}),
        "regenerate": ("post", "regenerate", None),
        "rescope": ("put", "scope", {"aliases": [], "authIds": []}),
        "setCallback": ("put", "callback", {"url": None}),
        "rotateSecret": ("post", "callback-secret/rotate", None),
        "setAdhoc": ("put", "adhoc", {"allowed": True}),
    }
    # 位为真 → 放行;六个动作做完位不变(都没有吊销它)
    for method, path, body in calls.values():
        r = await getattr(client, method)(f"{base}/{path}", headers=pad,
                                           json=body)
        assert r.status_code == 200, (path, r.text)
    assert (await _list_bits(client, pad, pid))[tid] == live
    # 接任 / 拒绝位为假(不是待接任本人)→ 与不存在同形
    for path in ("holder/accept", "holder/decline"):
        assert _code(await client.post(f"{base}/{path}", headers=pad)) \
            == (404, "token_not_found")

    assert (await client.delete(base, headers=pad)).status_code == 200
    dead = dict.fromkeys(_EVERY, False)
    assert (await _list_bits(client, pad, pid))[tid] == dead
    assert (await _detail(client, pad, pid, tid))["capabilities"] == dead
    # 位为假 → 拒绝:签发类与发起换绑都是「令牌已吊销」
    for method, path, body in calls.values():
        assert _code(await getattr(client, method)(
            f"{base}/{path}", headers=pad, json=body)) \
            == (409, at.ERR_TOKEN_REVOKED), path
    assert _code(await client.put(
        f"{base}/holder", headers=pad, json={"userId": await _uid("b2_live_pad")})) \
        == (409, at.ERR_TOKEN_REVOKED)
    for path in ("holder/accept", "holder/decline"):
        assert _code(await client.post(f"{base}/{path}", headers=pad)) \
            == (404, "token_not_found")

    # 吊销位也为假:再吊销 409,不再多记一条吊销审计
    before = await _audit_count("revoke", tid)
    assert _code(await client.delete(base, headers=pad)) \
        == (409, at.ERR_TOKEN_REVOKED)
    assert await _audit_count("revoke", tid) == before
    assert (await _list_bits(client, pad, pid))[tid] == dead


# ── 接任 / 拒绝:跟着「待接任本人」走 ─────────────────────────────────

async def _invite(client, a: dict, pid: int, tid: int, to: str) -> int:
    to_uid = await _uid(to)
    r = await client.put(f"/api/projects/{pid}/tokens/{tid}/holder",
                         headers=a, json={"userId": to_uid})
    assert r.status_code == 200 and r.json()["pending"] is True, r.text
    assert r.json()["holderPendingId"] == to_uid
    return to_uid


async def test_the_handover_bits_follow_the_invitation(client):
    a = await role_headers(client, "b2_hand_a")
    b = await role_headers(client, "b2_hand_b")
    c = await role_headers(client, "b2_hand_c")
    pid = await mk_normal_project("b2-hand", {
        "b2_hand_a": _A, "b2_hand_b": _A, "b2_hand_c": _A})
    a_uid, b_uid, c_uid = (await _uid("b2_hand_a"), await _uid("b2_hand_b"),
                           await _uid("b2_hand_c"))
    tid = await _issue(client, a, pid)
    base = f"/api/projects/{pid}/tokens/{tid}"

    await _invite(client, a, pid, tid, "b2_hand_b")
    # 待接任本人两位为真;另外两名项目管理员两位为假。三位都能改主意(换绑位)
    for h, uid in ((a, a_uid), (b, b_uid), (c, c_uid)):
        mine = uid == b_uid
        want = _bits(manage=True, revoke=True, accept=mine, decline=mine)
        assert (await _list_bits(client, h, pid))[tid] == want, h
        assert (await _detail(client, h, pid, tid))["capabilities"] == want
        assert (await _detail(client, h, pid, tid))["holderPendingId"] == b_uid
        if mine:
            continue              # 本人那两下在下面按顺序真做
        for path in ("holder/accept", "holder/decline"):
            r = await client.post(f"{base}/{path}", headers=h)
            assert _code(r) == (404, "token_not_found"), (path, h)

    # 被邀请人拒绝:清掉待定标记,负责人不变;之后谁都没有这两位
    r = await client.post(f"{base}/holder/decline", headers=b)
    assert r.status_code == 200 and r.json()["principalId"] == a_uid, r.text
    for h in (a, b, c):
        assert (await _list_bits(client, h, pid))[tid] \
            == _bits(manage=True, revoke=True)
    assert _code(await client.post(f"{base}/holder/accept", headers=b)) \
        == (404, "token_not_found")

    # 再邀请一次,这次接任:负责人换人。管理位不随负责人走 —— 管理员之间
    # 对等,原负责人照旧能管理这一枚
    await _invite(client, a, pid, tid, "b2_hand_b")
    r = await client.post(f"{base}/holder/accept", headers=b)
    assert r.status_code == 200 and r.json()["principalId"] == b_uid, r.text
    for h in (a, b, c):
        assert (await _list_bits(client, h, pid))[tid] \
            == _bits(manage=True, revoke=True)
    assert (await _detail(client, a, pid, tid))["principalId"] == b_uid

    # 换回发起人自己:立即生效,不进待确认
    r = await client.put(f"{base}/holder", headers=a, json={"userId": a_uid})
    assert r.status_code == 200 and r.json()["pending"] is False, r.text
    assert r.json()["principalId"] == a_uid


async def test_a_demoted_invitee_cannot_accept_but_can_still_decline(client):
    """被邀请后遭降级:接任的上界 ``token.hold``(现任项目管理员)不命中,403
    ``behavior_forbidden``;拒绝是行级管辖的收缩动作,照常可做 —— 被降级的人
    仍应能拒绝。他读不到令牌管理面(列表 403),位经求值函数看。"""
    a = await role_headers(client, "b2_demo_a")
    b = await role_headers(client, "b2_demo_b")
    pid = await mk_normal_project("b2-demo", {
        "b2_demo_a": _A, "b2_demo_b": _A})
    a_uid, b_uid = await _uid("b2_demo_a"), await _uid("b2_demo_b")
    tid = await _issue(client, a, pid)
    await _invite(client, a, pid, tid, "b2_demo_b")
    base = f"/api/projects/{pid}/tokens/{tid}"
    r = await client.patch(f"/api/projects/{pid}/members/{b_uid}",
                           headers=a, json={"role": _M})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/projects/{pid}/tokens",
                             headers=b)).status_code == 403

    want = {**dict.fromkeys(_MANAGE, False), "revoke": False,
            "accept": False, "decline": True}
    assert await _row_bits(b_uid, tid) == want
    assert _code(await client.post(f"{base}/holder/accept", headers=b)) \
        == (403, "behavior_forbidden")
    r = await client.post(f"{base}/holder/decline", headers=b)
    assert r.status_code == 200 and r.json()["principalId"] == a_uid, r.text


async def test_an_archived_project_freezes_accept_but_not_decline(client):
    """归档起扩张动作冻结、收缩动作照常:接任 / 签发类 409 ``project_not_active``,
    拒绝与吊销放行。"""
    a = await role_headers(client, "b2_arch_a")
    b = await role_headers(client, "b2_arch_b")
    pid = await mk_normal_project("b2-arch", {
        "b2_arch_a": _A, "b2_arch_b": _A})
    tid = await _issue(client, a, pid)
    await _invite(client, a, pid, tid, "b2_arch_b")
    base = f"/api/projects/{pid}/tokens/{tid}"
    assert (await client.post(f"/api/projects/{pid}/archive",
                              headers=a)).status_code == 200

    want = _bits(revoke=True, decline=True)          # 待接任本人
    assert (await _list_bits(client, b, pid))[tid] == want
    assert (await _list_bits(client, a, pid))[tid] == _bits(revoke=True)
    assert _code(await client.post(f"{base}/holder/accept", headers=b)) \
        == (409, "project_not_active")
    assert _code(await client.post(f"{base}/renew", headers=a,
                                   json={"ttlDays": 30})) \
        == (409, "project_not_active")
    assert _code(await client.put(f"{base}/holder", headers=a,
                                  json={"userId": await _uid("b2_arch_b")})) \
        == (409, "project_not_active")
    assert (await client.post(f"{base}/holder/decline", headers=b)
            ).status_code == 200
    assert (await client.delete(base, headers=a)).status_code == 200


async def test_a_revoked_token_still_lets_the_invitee_decline(client):
    """令牌已吊销:接任没有对象(409 ``token_revoked``);拒绝无害,照常放行
    (只是清掉待定标记)。"""
    a = await role_headers(client, "b2_revo_a")
    b = await role_headers(client, "b2_revo_b")
    pid = await mk_normal_project("b2-revo", {
        "b2_revo_a": _A, "b2_revo_b": _A})
    tid = await _issue(client, a, pid)
    await _invite(client, a, pid, tid, "b2_revo_b")
    base = f"/api/projects/{pid}/tokens/{tid}"
    assert (await client.delete(base, headers=a)).status_code == 200

    assert (await _list_bits(client, b, pid))[tid] \
        == {**dict.fromkeys(_MANAGE, False), "revoke": False,
            "accept": False, "decline": True}
    assert _code(await client.post(f"{base}/holder/accept", headers=b)) \
        == (409, at.ERR_TOKEN_REVOKED)
    r = await client.post(f"{base}/holder/decline", headers=b)
    assert r.status_code == 200 and r.json()["holderPendingId"] is None, r.text


async def test_a_member_who_is_not_an_admin_sees_nothing_to_do(client):
    """开发者与只读成员读不到令牌管理面(表 C ``token.read``:项目管理员),
    照着调每个端点都 403;非成员与不存在同形 404。待接任面例外:它行事实
    先行 —— 不是待接任本人一律 404(邀请只对被邀请人可见),先于门的角色判定。"""
    pad = await role_headers(client, "b2_view_pad")
    dev = await role_headers(client, "b2_view_dev")
    ro = await role_headers(client, "b2_view_ro")
    out = await role_headers(client, "b2_view_out")
    ops = await role_headers(client, "b2_view_ops", role="admin")
    pid = await mk_normal_project("b2-view", {
        "b2_view_pad": _A, "b2_view_dev": _M,
        "b2_view_ro": ProjectMember.ROLE_USER})
    tid = await _issue(client, pad, pid)
    base = f"/api/projects/{pid}/tokens"
    gated = (
        ("get", base, None), ("get", f"{base}/scope-candidates", None),
        ("get", f"{base}/{tid}", None),
        ("post", f"{base}/{tid}/renew", {"ttlDays": 30}),
        ("post", f"{base}/{tid}/regenerate", None),
        ("put", f"{base}/{tid}/scope", {"aliases": [], "authIds": []}),
        ("put", f"{base}/{tid}/callback", {"url": None}),
        ("post", f"{base}/{tid}/callback-secret/rotate", None),
        ("put", f"{base}/{tid}/adhoc", {"allowed": True}),
        ("put", f"{base}/{tid}/holder", {"userId": 1}),
        ("delete", f"{base}/{tid}", None),
    )
    pending_face = (("post", f"{base}/{tid}/holder/accept", None),
                    ("post", f"{base}/{tid}/holder/decline", None))

    async def call(method, url, body, headers):
        kwargs = {"json": body} if body is not None else {}
        return await getattr(client, method)(url, headers=headers, **kwargs)

    for method, url, body in gated:
        r = await call(method, url, body, dev)
        assert (r.status_code, _code(r)[1]) == (403, "behavior_forbidden"), (url, r.text)
        assert (await call(method, url, body, ro)).status_code == 403, url
        assert (await call(method, url, body, out)).status_code == 404, url
        assert (await call(method, url, body, ops)).status_code == 404, url
    for method, url, body in pending_face:
        for h in (dev, ro, out, ops):
            assert _code(await call(method, url, body, h)) \
                == (404, "token_not_found"), (url, h)
    # 谁都没动它
    assert (await _list_bits(client, pad, pid))[tid] == _bits(manage=True, revoke=True)


# ── 静态守卫:端点的门 = 位的上界 ──────────────────────────────────────

#: 端点 → 它那个位(键写成调用里的字面量,靠这条钉着它与登记一致)
_ENDPOINTS = {
    "renew_project_token": "renew",
    "regenerate_project_token": "regenerate",
    "put_project_token_scope": "rescope",
    "put_project_token_callback": "setCallback",
    "rotate_project_token_secret": "rotateSecret",
    "put_project_token_adhoc": "setAdhoc",
    "rebind_holder": "rebind",
    "revoke_project_token": "revoke",
    "accept_holder": "accept",
    "decline_holder": "decline",
}


def _gate_keys(fn: ast.AsyncFunctionDef) -> set[str]:
    """函数里以字面量传给门的键:过门 / 锁内重验的两个本地门(第 4 个位置
    实参),与待接任面的门(``key=`` 关键字)。"""
    keys: set[str] = set()
    for node in ast.walk(fn):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)):
            continue
        if node.func.id in ("_manage_gate", "_manage_gate_write"):
            keys.update(arg.value for arg in node.args
                        if isinstance(arg, ast.Constant)
                        and isinstance(arg.value, str))
        if node.func.id == "_pending_gate":
            keys.update(kw.value.value for kw in node.keywords
                        if kw.arg == "key" and isinstance(kw.value, ast.Constant)
                        and isinstance(kw.value.value, str))
    return keys


@pytest.mark.parametrize("fn_name, feature", sorted(_ENDPOINTS.items()))
def test_each_token_endpoint_gates_on_the_registered_upper_bound(fn_name, feature):
    tree = ast.parse(Path(tokens_router.__file__).read_text(encoding="utf-8"))
    fn = next(n for n in tree.body
              if isinstance(n, ast.AsyncFunctionDef) and n.name == fn_name)
    assert _gate_keys(fn) == {R.ROW_RULES["project_token"][feature].bound}
