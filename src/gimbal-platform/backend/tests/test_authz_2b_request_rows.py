"""授权体系切片 2b ③:两类「申请」行能力位 ↔ 端点的一致性。

* 加入项目申请(``promotion``):批准 / 驳回 / 撤回 —— 方案 §4.6「加入申请」;
* 加入方式申请(``join_request``):同形,「私有空间与协作项目补全 · 切片 3」
  加的面,随本切片一并登记。

两份清单(与加入项目申请的详情)每行下发 ``capabilities``,与端点的门是同一次
登记。两个方向都真打端点:位为真 ⇒ 放行,位为假 ⇒ 拒绝(403 / 404 /
409 ``not_pending`` / ``project_not_active``);外加结构守卫:端点的门 = 位的
上界,撤回端点不过项目门(登记里没有项目级上界)。

「待审批」在位里:已裁决的申请没有对象。目标侧的授予资格不在位里 —— 申请人
停用后批准位仍为真,端点回 422 ``member_invalid``(资源态,不是请求者的资格)。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.authz import row_rules as R
from app.models.project import ProjectMember
from app.routers import project_join_requests as join_router
from app.routers import project_promotions as promo_router

from tests import test_authz_s72_promotions as promotion_fixture
from tests.helpers import mk_normal_project, role_headers

_A, _M = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER


def _bits(approve: bool, reject: bool, withdraw: bool) -> dict[str, bool]:
    return {"approve": approve, "reject": reject, "withdraw": withdraw}


_NONE = _bits(False, False, False)


def _code(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _my_id(client, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


# ── 加入项目申请 ──────────────────────────────────────────────────────

#: 逐项覆盖冲突清单的裁决(采纳 host 原件值、token 保留项目层)
_APPROVE = {"decisions": [
    {"service": "fin", "path": "host", "use": "source", "sourceValue": "prod"},
    {"service": "fin", "path": "token", "use": "project", "sourceValue": "t1"}]}


async def _pending_promotion(client) -> tuple[dict, dict, int, int]:
    """一份待审批的加入项目申请(与 test_authz_s72_promotions 同一款布景:
    源空间与项目层的 carry 同路径不同值)。返回申请人、项目管理员、项目、申请。"""
    applicant, pad, pid, out = await (
        promotion_fixture.TestApprovalFlow()._apply_with_conflict(client))
    return applicant, pad, pid, out["promotionId"]


async def _promotions(client, h: dict, pid: int) -> dict[int, dict]:
    """项目里的加入申请,按 id 索引(只取位)。"""
    r = await client.get(f"/api/projects/{pid}/promotions", headers=h)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()["items"]}


async def _detail(client, h: dict, promo_id: int) -> dict:
    r = await client.get(f"/api/project-promotions/{promo_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def test_the_applicant_withdraws_and_nobody_else_can(client):
    applicant, pad, pid, promo = await _pending_promotion(client)
    pad_bits, own_bits = _bits(True, True, False), _bits(False, False, True)
    assert (await _promotions(client, pad, pid))[promo] == pad_bits
    assert (await _detail(client, pad, promo))["capabilities"] == pad_bits
    # 申请人只看得到自己的申请:撤回位为真,两个裁决位为假
    assert (await _promotions(client, applicant, pid)) == {promo: own_bits}
    assert (await _detail(client, applicant, promo))["capabilities"] == own_bits

    base = f"/api/project-promotions/{promo}"
    # 位为假 → 拒绝
    assert _code(await client.post(f"{base}/approve", headers=applicant,
                                   json=_APPROVE)) == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/reject", headers=applicant,
                                   json={"reason": "不要了"})) \
        == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/withdraw", headers=pad)) \
        == (404, "not_found")
    # 位为真 → 放行
    r = await client.post(f"{base}/withdraw", headers=applicant)
    assert r.status_code == 200 and r.json()["status"] == "withdrawn", r.text
    assert "capabilities" not in r.json()      # 裁决类回包不带这个键(不是 null)
    # 已撤回:位全假;再撤回、再裁决都是 409
    assert (await _promotions(client, pad, pid))[promo] == _NONE
    assert (await _detail(client, applicant, promo))["capabilities"] == _NONE
    assert _code(await client.post(f"{base}/withdraw", headers=applicant)) \
        == (409, "not_pending")
    assert _code(await client.post(f"{base}/approve", headers=pad,
                                   json=_APPROVE)) == (409, "not_pending")
    assert _code(await client.post(f"{base}/reject", headers=pad,
                                   json={"reason": "晚了"})) == (409, "not_pending")


async def test_the_project_admin_approves_when_the_bit_is_true(client):
    _applicant, pad, pid, promo = await _pending_promotion(client)
    r = await client.post(f"/api/project-promotions/{promo}/approve",
                          headers=pad, json=_APPROVE)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert "capabilities" not in r.json()      # 裁决类回包不带这个键(不是 null)
    assert (await _promotions(client, pad, pid))[promo] == _NONE
    assert _code(await client.post(f"/api/project-promotions/{promo}/approve",
                                   headers=pad, json=_APPROVE)) \
        == (409, "not_pending")


async def test_the_project_admin_rejects_when_the_bit_is_true(client):
    _applicant, pad, pid, promo = await _pending_promotion(client)
    r = await client.post(f"/api/project-promotions/{promo}/reject",
                          headers=pad, json={"reason": "重复了"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rejected" and r.json()["note"] == "重复了"
    assert "capabilities" not in r.json()      # 裁决类回包不带这个键(不是 null)
    assert (await _promotions(client, pad, pid))[promo] == _NONE


async def test_an_archived_project_freezes_approve_but_not_reject(client):
    """批准是扩张动作,归档起 409;驳回与撤回是收缩类动作,位照常为真。"""
    applicant, pad, pid, promo = await _pending_promotion(client)
    base = f"/api/project-promotions/{promo}"
    assert (await client.post(f"/api/projects/{pid}/archive",
                              headers=pad)).status_code == 200
    assert (await _promotions(client, pad, pid))[promo] == _bits(False, True, False)
    assert (await _detail(client, applicant, promo))["capabilities"] \
        == _bits(False, False, True)
    assert _code(await client.post(f"{base}/approve", headers=pad,
                                   json=_APPROVE)) == (409, "project_not_active")
    r = await client.post(f"{base}/reject", headers=pad, json={"reason": "归档"})
    assert r.status_code == 200, r.text


async def test_an_applicant_removed_from_the_project_can_still_withdraw(client):
    """撤回不看项目:被移出项目后详情仍可读(申请人本人),撤回位为真。"""
    applicant, pad, pid, promo = await _pending_promotion(client)
    uid = await _my_id(client, applicant)
    assert (await client.delete(f"/api/projects/{pid}/members/{uid}",
                                headers=pad)).status_code == 204
    assert (await _detail(client, applicant, promo))["capabilities"] \
        == _bits(False, False, True)
    r = await client.post(f"/api/project-promotions/{promo}/withdraw",
                          headers=applicant)
    assert r.status_code == 200 and r.json()["status"] == "withdrawn", r.text


# ── 加入方式申请 ──────────────────────────────────────────────────────

async def _apply(client, applicant: dict, pid: int) -> None:
    r = await client.post("/api/project-join-requests", headers=applicant,
                          json={"projectId": pid})
    assert r.status_code == 201 and r.json()["outcome"] == "pending", r.text


async def _mine(client, h: dict) -> list[dict]:
    """「我的申请」:每个项目只回最新一条,按 id 倒序。"""
    r = await client.get("/api/project-join-requests", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _inbox(client, pad: dict, pid: int) -> dict[int, dict]:
    """裁决清单(待审批的加入申请),按 id 索引(只取位)。"""
    r = await client.get(f"/api/projects/{pid}/join-requests", headers=pad)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()}


async def test_inbox_bits_match_the_decide_endpoints(client):
    pad = await role_headers(client, "b3j_pad")
    dev = await role_headers(client, "b3j_dev")
    a1 = await role_headers(client, "b3j_a1")
    a2 = await role_headers(client, "b3j_a2")
    pid = await mk_normal_project("b3j-main", {"b3j_pad": _A, "b3j_dev": _M})
    await _apply(client, a1, pid)
    await _apply(client, a2, pid)
    inbox = await _inbox(client, pad, pid)
    # 裁决清单:项目管理员两位为真;不是申请人,撤回位为假
    assert len(inbox) == 2
    assert [row for row in inbox.values()] == [_bits(True, True, False)] * 2
    # 「我的申请」:申请人自己的待审批申请,撤回位为真,裁决位为假
    mine = await _mine(client, a1)
    assert len(mine) == 1 and mine[0]["projectId"] == pid
    assert mine[0]["capabilities"] == _bits(False, False, True)

    rid1 = mine[0]["id"]
    base = f"/api/projects/{pid}/join-requests"
    # 位为假 → 拒绝:成员非管理员 403;申请人(非成员) 404;别人替他撤回 404
    assert _code(await client.post(f"{base}/{rid1}/approve", headers=dev,
                                   json={})) == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/{rid1}/reject", headers=dev,
                                   json={"reason": "x"})) \
        == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/{rid1}/approve", headers=a1,
                                   json={})) == (404, "not_found")
    assert _code(await client.post(
        f"/api/project-join-requests/{rid1}/withdraw", headers=pad)) \
        == (404, "not_found")
    # 位为真 → 放行:本人撤回
    r = await client.post(f"/api/project-join-requests/{rid1}/withdraw",
                          headers=a1)
    assert r.status_code == 200 and r.json()["status"] == "withdrawn", r.text
    assert (await _mine(client, a1))[0]["capabilities"] == _NONE
    assert _code(await client.post(
        f"/api/project-join-requests/{rid1}/withdraw", headers=a1)) \
        == (409, "not_pending")
    assert [row for row in (await _inbox(client, pad, pid)).values()] \
        == [_bits(True, True, False)]

    # 位为真 → 放行:批准另一位,申请人成了只读成员
    rid2 = (await _mine(client, a2))[0]["id"]
    r = await client.post(f"{base}/{rid2}/approve", headers=pad, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved", r.text
    assert (await _mine(client, a2))[0]["capabilities"] == _NONE
    assert await _inbox(client, pad, pid) == {}
    assert _code(await client.post(f"{base}/{rid2}/approve", headers=pad,
                                   json={})) == (409, "not_pending")


async def test_a_deactivated_applicant_can_still_be_rejected_but_not_approved(client):
    """目标侧的授予资格不进位:申请人停用后批准位仍为真(请求者的资格没变),
    端点按表 D「项目角色 · 新增」回 422 ``member_invalid``,并指路驳回。"""
    root = await role_headers(client, "b3j_root", role="super_admin")
    pad = await role_headers(client, "b3j_dpad")
    applicant = await role_headers(client, "b3j_dapp")
    pid = await mk_normal_project("b3j-dead", {"b3j_dpad": _A})
    await _apply(client, applicant, pid)
    rid = (await _mine(client, applicant))[0]["id"]
    assert (await client.patch(f"/api/users/{await _my_id(client, applicant)}",
                               headers=root, json={"is_active": False})
            ).status_code == 200

    assert (await _inbox(client, pad, pid))[rid] == _bits(True, True, False)
    base = f"/api/projects/{pid}/join-requests"
    assert _code(await client.post(f"{base}/{rid}/approve", headers=pad,
                                   json={})) == (422, "member_invalid")
    r = await client.post(f"{base}/{rid}/reject", headers=pad,
                          json={"reason": "账号已停用"})
    assert r.status_code == 200 and r.json()["status"] == "rejected", r.text


async def test_an_archived_project_closes_the_inbox_but_not_withdrawal(client):
    """批准与驳回都走 ``member.manage``(扩张档):归档起裁决清单本身就 409
    (管理面整体关闭,自然没有位可看),裁决端点同样 409;撤回不看项目。"""
    pad = await role_headers(client, "b3j_fpad")
    applicant = await role_headers(client, "b3j_fapp")
    pid = await mk_normal_project("b3j-frozen", {"b3j_fpad": _A})
    await _apply(client, applicant, pid)
    rid = (await _mine(client, applicant))[0]["id"]
    assert (await client.post(f"/api/projects/{pid}/archive",
                              headers=pad)).status_code == 200

    base = f"/api/projects/{pid}/join-requests"
    assert _code(await client.get(base, headers=pad)) == (409, "project_not_active")
    assert _code(await client.post(f"{base}/{rid}/approve", headers=pad,
                                   json={})) == (409, "project_not_active")
    assert _code(await client.post(f"{base}/{rid}/reject", headers=pad,
                                   json={"reason": "x"})) \
        == (409, "project_not_active")
    r = await client.post(f"/api/project-join-requests/{rid}/withdraw",
                          headers=applicant)
    assert r.status_code == 200 and r.json()["status"] == "withdrawn", r.text


# ── 静态守卫:端点的门 = 位的上界 ──────────────────────────────────────

_GATE_CALLS = ("require_project", "require_project_write", "lock_project_write",
               "require_qualified", "permits")


def _gate_keys(fn: ast.AsyncFunctionDef) -> set[str]:
    """函数里以字面量传给门的键。"""
    return {
        arg.value
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id in _GATE_CALLS
        for arg in (*node.args, *(kw.value for kw in node.keywords))
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}


def _fn(module, name: str) -> ast.AsyncFunctionDef:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    return next(n for n in tree.body
                if isinstance(n, ast.AsyncFunctionDef) and n.name == name)


@pytest.mark.parametrize("module, fn_name, obj_type, feature", [
    (promo_router, "approve_promotion", "promotion", "approve"),
    (promo_router, "reject_promotion", "promotion", "reject"),
    (join_router, "approve_join_request", "join_request", "approve"),
    (join_router, "reject_join_request", "join_request", "reject"),
    # 撤回:登记里没有项目级上界,端点不过项目门(被移出项目、项目归档后仍可撤回)
    (promo_router, "withdraw_promotion", "promotion", "withdraw"),
    (join_router, "withdraw_join_request", "join_request", "withdraw"),
])
def test_each_request_endpoint_gates_on_the_registered_upper_bound(
        module, fn_name, obj_type, feature):
    bound = R.ROW_RULES[obj_type][feature].bound
    assert _gate_keys(_fn(module, fn_name)) == ({bound} if bound else set())
