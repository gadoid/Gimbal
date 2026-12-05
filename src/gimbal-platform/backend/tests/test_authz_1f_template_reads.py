"""授权体系切片 1f-②:集成模板的读面与订阅面。

网格(``test_authz_gates_grid.py`` 的 tr_*)钉的是 HTTP 层逐格等于表 C;这里钉
网格里放不进去的几样:

* 扩张动作(立即执行 / 确认订阅 / 启动)在归档项目上 409,且一行没动 ——
  归档会把订阅按 made_private 暂停、文案就是「项目恢复后请重新确认」,此前
  归档项目上仍可重新确认 / 启动 / 手动触发(方案登记的缺口);
* 收缩动作(退订 / 自暂停)在归档项目上照常可做;
* 读面(详情 / 订阅摘要 / 预览)在归档项目上的回答与活动项目上一字不差;
* 公共模板:摘要 / 预览不拒(读面),立即执行 / 确认订阅是各自的 409,退订
  无事可做 204,暂停 / 启动 404 subscription_not_found;
* 列表 / 卡片的逐行过滤与门的可见性步同源(行为保持的钉子)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from sqlalchemy import select

from tests.helpers import role_headers
from tests.test_authz_1f_integration_templates import (
    _MNT,
    _outcome,
    _project_with_template,
    _seed_public_tpl,
    _set_status,
    _tpl,
    _uid,
    _uname,
)

_CONFIRM = {"triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "targetSystem": "", "outputMapping": {}, "stateMapping": {},
            "credentialSource": "personal", "schemeChoice": "default",
            "schemeId": None}


async def _subscription_row(tid: int, username: str, *, state: str = "paused",
                            reason: str = "manual") -> int:
    """让 ``username`` 在模板 ``tid`` 下有一条处于 ``state`` / ``reason`` 的订阅:
    项目路径建模板时已给属主播了一条确认订阅(idle),有就改,没有才插。"""
    async with db_module.SessionLocal() as s:
        row = (await s.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid,
            IntegrationSubscription.holder_id == await _uid(username))
        )).scalar_one_or_none()
        if row is None:
            row = IntegrationSubscription(
                template_id=tid, holder_id=await _uid(username),
                enabled=True, consent_fingerprint="if2",
                trigger_cron="*/5 * * * *", result_policy="latest")
            s.add(row)
        row.state, row.paused_reason = state, reason
        await s.commit()
        return row.id


async def _subscription_state(sid: int) -> tuple[str, str] | None:
    async with db_module.SessionLocal() as s:
        row = await s.get(IntegrationSubscription, sid)
        return None if row is None else (row.state, row.paused_reason)


async def _face(client, headers: dict, tid: int, face: str, pid: int = 0):
    """读面与订阅面的请求(``pid`` 只给项目路径的详情用)。"""
    b = f"/api/integration/tasks/{tid}"
    if face == "run":
        return await client.post(f"{b}/run", headers=headers)
    if face == "subscribe":
        return await client.post(
            f"{b}/subscribe", headers=headers,
            json={"confirmation": _CONFIRM, "expectedFingerprint": "if2"})
    if face == "resume":
        return await client.post(f"{b}/subscription/resume", headers=headers)
    if face == "pause":
        return await client.post(f"{b}/subscription/pause", headers=headers)
    if face == "unsubscribe":
        return await client.delete(f"{b}/subscription", headers=headers)
    if face == "summary":
        return await client.get(f"{b}/subscription-summary", headers=headers)
    if face == "preview":
        return await client.post(f"{b}/subscription/preview", headers=headers,
                                 json=_CONFIRM)
    if face == "detail":
        return await client.get(f"/api/projects/{pid}/integration-tasks/{tid}",
                                headers=headers)
    raise AssertionError(face)


_EXPANSION = ("run", "subscribe", "resume")


@pytest.mark.parametrize("face", _EXPANSION)
@pytest.mark.parametrize("status", ("archived", "deleting"))
async def test_expansion_faces_are_frozen_once_the_project_closes(client, status, face):
    """立即执行 / 确认订阅 / 启动是扩张动作(表 C integration.subscribe):归档 /
    删除态 409 project_not_active,订阅行原样(启动不会把归档项目的订阅拉回
    idle)。切换前:立即执行停在 409 subscription_required、确认订阅 404
    scenario_not_found(真场景则直接确认成功)、启动 200。"""
    tag = f"fz2-{status[:2]}-{face[:2]}"
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    if face == "resume":                     # 启动要先有自己的订阅(自暂停)
        sid = await _subscription_row(tid, _uname(tag, "writer"))
    await _set_status(pid, status)

    r = await _face(client, headers["writer"], tid, face)

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    if face == "resume":
        assert await _subscription_state(sid) == ("paused", "manual")   # 一行没动


async def test_run_answers_differ_between_active_and_archived(client):
    """正向对照:没有订阅的成员在活动项目上立即执行停在「尚未订阅」;归档
    项目上停在生命周期 —— 挡下它的是门,不是别的约束。"""
    _pid_a, h_a, tid_a = await _project_with_template(client, "if2-run-a", owner="writer")
    pid_b, h_b, tid_b = await _project_with_template(client, "if2-run-b", owner="writer")
    await _set_status(pid_b, "archived")

    active = await _outcome(await _face(client, h_a["pad"], tid_a, "run"))
    archived = await _outcome(await _face(client, h_b["pad"], tid_b, "run"))

    assert active == (409, "subscription_required")
    assert archived == (409, "project_not_active")


@pytest.mark.parametrize("face", ("pause", "unsubscribe"))
async def test_shrink_faces_still_work_on_archived_project(client, face):
    """退订 / 自暂停是收缩动作:归档项目上照常可做(不看生命周期)。"""
    pid, headers, tid = await _project_with_template(client, f"if2-sh-{face}", owner="writer")
    who = _uname(f"if2-sh-{face}", "writer")
    sid = await _subscription_row(tid, who)
    await _set_status(pid, "archived")

    r = await _face(client, headers["writer"], tid, face)

    assert r.status_code in (200, 204), r.text
    if face == "unsubscribe":
        assert await _subscription_state(sid) is None          # 真退订了
    else:
        assert await _subscription_state(sid) == ("paused", "manual")   # 幂等


@pytest.mark.parametrize("face", ("pause", "unsubscribe"))
async def test_shrink_faces_are_closed_once_the_project_is_deleting(client, face):
    """收缩档 = 活动与归档可做;删除流程中管理面封闭(表 C:删除态除读档外
    一律冻结)—— 退订 / 自暂停 409,订阅行原样。这一条把「收缩动作走不看
    生命周期的闸」那种写法挡在门外:那样写删除态也会放行。"""
    tag = f"if2-dl-{face}"
    pid, headers, tid = await _project_with_template(client, tag, owner="writer")
    sid = await _subscription_row(tid, _uname(tag, "writer"))
    await _set_status(pid, "deleting")

    r = await _face(client, headers["writer"], tid, face)

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    assert await _subscription_state(sid) == ("paused", "manual")   # 一行没动


@pytest.mark.parametrize("face", ("unsubscribe", "pause", "resume"))
async def test_invisible_subject_gets_404_on_subscription_faces(client, face):
    """非成员对订阅面的每个端点都是 404,整个回答与不存在一字不差(可见性
    先行;沿用这一面的 404 形状,不外露门自己的「project not found」)。"""
    _pid, headers, tid = await _project_with_template(client, f"if2-iv-{face}", owner="writer")

    ghost = await _face(client, headers["outsider"], 99999992, face)
    got = await _face(client, headers["outsider"], tid, face)

    assert got.status_code == 404
    assert got.json() == ghost.json()
    assert "功能不存在" in got.json()["detail"]["message"]


@pytest.mark.parametrize("stranger", ("same_user", "other_user"))
async def test_token_cannot_run_a_template_it_did_not_register(client, stranger):
    """令牌只能触发本令牌注册的模板(行事实「注册令牌」):同一用户的另一枚
    令牌、别人的令牌都是 404,与不存在同形。"""
    tag = f"if2-tr-{stranger[:3]}"
    pid, headers, jwt_tid = await _project_with_template(client, tag, owner="writer")

    async def mint(h: dict, name: str) -> dict:
        r = await client.post("/api/access-tokens", headers=h, json={
            "kind": "personal", "name": name, "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    tok_a = await mint(headers["writer"], f"if2-tr-a-{stranger[:3]}")
    r = await client.post("/api/integration/tasks", headers=tok_a, json={
        "name": "令牌注册", "scenarioId": (await _tpl(jwt_tid)).scenario_id,
        "projectId": pid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    if stranger == "same_user":
        tok_b = await mint(headers["writer"], f"if2-tr-b-{stranger[:3]}")
    else:
        tok_b = await mint(await role_headers(client, _uname(tag, "outsider")),
                           f"if2-tr-b-{stranger[:3]}")

    got = await _outcome(await _face(client, tok_b, tid, "run"))

    assert got == (404, "not_found"), stranger


@pytest.mark.parametrize("face", ("detail", "summary", "preview"))
async def test_read_faces_answer_the_same_on_archived_project(client, face):
    """读面不看生命周期:归档项目上的回答与活动项目上一字不差(同一个人、
    同样的模板)。"""
    pid_a, h_a, tid_a = await _project_with_template(client, f"if2-rd-a-{face}", owner="writer")
    pid_b, h_b, tid_b = await _project_with_template(client, f"if2-rd-b-{face}", owner="writer")
    await _set_status(pid_b, "archived")
    ua, ub = _uname(f"if2-rd-a-{face}", "writer"), _uname(f"if2-rd-b-{face}", "writer")

    active = await _outcome(await _face(client, h_a["writer"], tid_a, face, pid_a))
    archived = await _outcome(await _face(client, h_b["writer"], tid_b, face, pid_b))

    assert active[0] != 409, (active, ua, ub)        # 读面不会被生命周期挡
    assert active == archived


@pytest.mark.parametrize("who", ("user", "admin"))
@pytest.mark.parametrize("face", ("summary", "preview", "run", "subscribe",
                                  "unsubscribe", "pause", "resume"))
async def test_public_template_subscription_faces(client, who, face):
    """公共模板(人人可见):摘要 / 预览是读面,不拒(停在场景不存在);立即
    执行 / 确认订阅是各自的 409(AC-50);退订无事可做 204;暂停 / 启动
    404 subscription_not_found。平台 admin 与普通用户同答。切换前后不变。"""
    await role_headers(client, _MNT)
    headers = (await role_headers(client, f"if2_pub_{who}_{face}")
               if who == "user"
               else await role_headers(client, f"if2_pub_{who}_{face}", role="admin"))
    tid = await _seed_public_tpl(platform=False)

    got = await _outcome(await _face(client, headers, tid, face))

    assert got == {"summary": (404, "scenario_not_found"),
                   "preview": (404, "scenario_not_found"),
                   "run": (409, "public_template_dispatch_forbidden"),
                   "subscribe": (409, "public_template_subscribe_forbidden"),
                   "unsubscribe": (204, None),
                   "pause": (404, "subscription_not_found"),
                   "resume": (404, "subscription_not_found")}[face], (who, face)


async def test_removed_template_is_invisible_on_every_face(client):
    """已软删的模板对谁都不可见:读面与订阅面都是 404,与不存在同形。"""
    pid, headers, tid = await _project_with_template(client, "if2-rm", owner="writer")
    async with db_module.SessionLocal() as s:
        from datetime import UTC, datetime

        tpl = await s.get(IntegrationTask, tid)
        tpl.removed_at = datetime.now(UTC)
        await s.commit()

    for face in ("detail", "summary", "preview", "run", "subscribe", "pause",
                 "resume", "unsubscribe"):
        ghost = await _outcome(await _face(
            client, headers["writer"], 99999993, face, pid))
        got = await _outcome(await _face(client, headers["writer"], tid, face, pid))
        assert got == ghost == (404, "not_found"), face


async def test_lists_and_cards_filter_by_project_visibility(client):
    """列表 / 卡片的逐行过滤与门的可见性步同源:成员看得到,外人看不到;
    卡片对外人回「已移除」;已软删的模板不出现在任何人的列表里。"""
    pid, headers, tid = await _project_with_template(client, "if2-ls", owner="writer")
    gone = await _project_with_template(client, "if2-ls-gone", owner="writer")
    async with db_module.SessionLocal() as s:
        from datetime import UTC, datetime

        tpl = await s.get(IntegrationTask, gone[2])
        tpl.removed_at = datetime.now(UTC)
        await s.commit()

    async def global_ids(h: dict) -> set[int]:
        r = await client.get("/api/integration/tasks", headers=h)
        return {it["id"] for it in r.json()["items"]}

    async def project_ids(h: dict) -> set[int]:
        r = await client.get(f"/api/projects/{pid}/integration-tasks", headers=h)
        return {it["id"] for it in r.json()["items"]}

    async def card_state(h: dict, t: int) -> str:
        r = await client.post("/api/integration/cards", headers=h,
                              json={"ids": [f"fn:{t}"]})
        return next(it for it in r.json()["items"] if it["id"] == f"fn:{t}")["state"]

    for member in ("writer", "pad", "reader", "ops_pad", "ops_reader"):
        assert tid in await global_ids(headers[member]), member
        assert tid in await project_ids(headers[member]), member
        # 属主在建模板时有一条播种的确认订阅(idle);其余成员尚未订阅(none)
        assert await card_state(headers[member], tid) ==             ("idle" if member == "writer" else "none"), member
    for stranger in ("outsider", "ops_nonmember"):
        assert tid not in await global_ids(headers[stranger]), stranger
        assert await card_state(headers[stranger], tid) == "removed", stranger
    for h in (gone[1]["writer"], headers["outsider"]):    # 已软删:连属主也看不见
        assert gone[2] not in await global_ids(h)
        assert await card_state(h, gone[2]) == "removed"


async def test_token_list_only_returns_rows_registered_by_that_token(client):
    """列表可见性里的令牌过滤是同源 SQL 谓词(§4.8 保留在统一求值器之外):
    令牌的全局列表只回本令牌注册的模板,同一用户用 JWT 建的不在其中。"""
    tag = "if2-tk"
    pid, headers, jwt_tid = await _project_with_template(client, tag, owner="writer")
    owner = headers["writer"]
    r = await client.post("/api/access-tokens", headers=owner, json={
        "kind": "personal", "name": "if2-tk", "ttlDays": 30,
        "scope": {"aliases": [], "authIds": []}})
    assert r.status_code == 201, r.text
    tok = {"Authorization": f"Bearer {r.json()['token']}"}
    sid = (await _tpl(jwt_tid)).scenario_id
    r = await client.post("/api/integration/tasks", headers=tok, json={
        "name": "令牌注册", "scenarioId": sid, "projectId": pid})
    assert r.status_code == 201, r.text

    listed = {it["id"] for it in (await client.get(
        "/api/integration/tasks", headers=tok)).json()["items"]}

    assert r.json()["id"] in listed
    assert jwt_tid not in listed
