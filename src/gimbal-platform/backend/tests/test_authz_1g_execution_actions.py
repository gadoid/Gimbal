"""授权体系切片 1g-③:执行记录的取消 / 删除 / 重跑(实现方案 §4.6)。

执行记录先**定域**再求值,四个域各有各的规则:

* 项目域(双键定位到存活项目):表 C 的 ``execution.cancel`` / ``execution.delete``
  —— 私有空间属主;普通项目 = 项目管理员 ∨(成员 ∧ 发起人本人)(D5);生命周期
  各按自己的档(取消收缩:归档项目上仍可取消;删除扩张:归档起 409)。不可见
  404,可见但无资格 403 ``behavior_forbidden``。
* 个人域(入站临时调用,没有项目):取消 = 发起人本人或发起的那枚令牌;删除 =
  发起人本人(端点只认 JWT);重跑不支持。
* 拒绝(定位失败:项目已物理删除 / 同数字 ID 重建后的旧快照 / 缺键)与冻结(项目
  在删除流程中):读、取消、删除、重跑一律 404。

切换前取消与删除只看属主:发起人对自己的执行在**任何**容器状态下都能操作,包括
别人看不见他的私有空间、删除流程中的项目、公共库(B17);项目管理员对别人的
执行无能为力;可见但无资格与不存在同形。资格随列表行与详情下发
(``capabilities``),前端据此显隐按钮 —— 位与写点必须是同一次求值,这里两头都钉。

HTTP 层特征网格(``test_authz_gates_grid.py``)从接口面逐格钉取消与删除;这里
再从服务层钉写点自己那道门、能力位与写点同一次求值、锁内重验。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.execution import Execution, ExecutionJob
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.services import access_token as at_svc
from app.services import execution_access
from app.services.access_token import Principal
from app.services.execution_access import ExecutionDomain
from fastapi import HTTPException
from sqlalchemy import delete, select, text, update

from tests.execution_seed import mk_execution, seed_execution
from tests.helpers import make_draft, mk_normal_project, role_headers
from tests.inbound_fixtures import mk_token

# 两个夹具从别的测试模块借来(pytest 按模块命名空间收夹具)。用 usefixtures 取,
# 不写同名形参 —— 形参会遮蔽这个名字的导入(F811)
from tests.test_authz_write_locks import lock_log  # noqa: F401
from tests.test_run_m1_capabilities import _patch_launch_capture
from tests.test_scenario_composer_plate_integration import plate_mock  # noqa: F401

_ADMIN = ProjectMember.ROLE_ADMIN
_MEMBER = ProjectMember.ROLE_MEMBER
_READER = ProjectMember.ROLE_USER

#: 身份 → (平台角色, 普通项目里的成员行;None = 不是成员)。「平台 Admin+ 不旁路」
#: 由 ops_* 与 super_* 两组身份钉:平台角色不给任何项目关系。
SUBJECTS: dict[str, tuple[str, str | None]] = {
    "owner": ("user", None),            # 私有空间的属主(不在普通项目里)
    "outsider": ("user", None),
    "reader": ("user", _READER),
    "writer": ("user", _MEMBER),
    "pad": ("user", _ADMIN),
    "ops_reader": ("admin", _READER),
    "ops_writer": ("admin", _MEMBER),
    "ops_pad": ("admin", _ADMIN),
    "super_nonmember": ("super_admin", None),
}
TARGETS = ("normal_active", "normal_archived", "normal_deleting",
           "private_active", "private_archived", "private_deleting",
           "public_active")


# ── 造数与发请求 ────────────────────────────────────────────────────

async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _gtk(plain: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {plain}"}


async def _outcome(r) -> tuple[int, str | None]:
    """(状态码, detail.code)。成功响应的 code 为 None;执行端点的 404 沿用纯
    字符串 detail(没有 code),也是 None —— 与项目面的 not_found 不同形状。"""
    try:
        body = r.json()
    except ValueError:            # 204
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _fire(client, action: str, eid: int, headers: dict):
    """取消 / 删除端点。重跑在专项里直接打(它不在这两个动作的求值里)。"""
    if action == "cancel":
        return await client.post(f"/api/executions/{eid}/cancel", headers=headers)
    assert action == "delete", action
    return await client.delete(f"/api/executions/{eid}", headers=headers)


async def _seed(
    owner: str, *, pid: int | None = None, status: str = "done",
    token_id: int | None = None, scenario_id: str | None = None,
    source: str = "scenario", config: dict | None = None,
    integration: tuple[int, int] | None = None,
) -> int:
    """造一条执行行(真实双键),返回 id。

    ``source=adhoc`` 是个人域(没有项目键);其余来源落在 ``pid``(不给会报错:
    本文件的项目域用例都显式给项目)。``running`` 的行带一条活的 cases 任务行 ——
    取消只写取消位,不走僵尸收口(那条路另开会话)。``integration`` = (模板 id,
    订阅 id)。
    """
    uid = await _uid(owner)
    async with db_module.SessionLocal() as s:
        common = {"owner_id": uid, "owner_name": owner, "status": status,
                  "total_runs": 1, "passed": 0 if status == "running" else 1,
                  "token_id": token_id, "config_json": config or {}}
        if source == "adhoc":
            ex = mk_execution(kind="adhoc", **common)
        else:
            assert pid is not None
            puid = (await s.execute(select(Project.project_uid).where(
                Project.id == pid))).scalar_one()
            if source == "integration":
                tpl, sub = integration
                ex = Execution(
                    source_type="integration_subscription", source_id=str(sub),
                    scenario_id=None, subscription_id=sub, template_id=tpl,
                    source_revision="tpl:0:fp:seed",
                    principal_id_snapshot=uid,
                    project_id_snapshot=pid, project_uid_snapshot=puid, **common)
            elif source == "suite":
                ex = mk_execution(
                    kind="suite_graph", suite_id=1,
                    project_id_snapshot=pid, project_uid_snapshot=puid, **common)
            else:
                ex = await seed_execution(
                    s, project_id=pid,
                    scenario_id=scenario_id or f"sc-ex-{uuid4().hex[:8]}", **common)
        s.add(ex)
        await s.flush()
        if status == "running":
            s.add(ExecutionJob(execution_id=ex.id, status="running", kind="cases",
                               payload={}))
        await s.commit()
        return ex.id


async def _target_project(target: str, owner_uid: int) -> int:
    """矩阵里的一格容器:普通项目(成员表见 SUBJECTS)/ 私有空间(owner 的第二个
    空间)/ 公共库,状态按 ``target``。删除态直接改状态列、保留成员行 —— 为的是
    看到门对「仍是成员的人」在删除态下的判定。"""
    kind, status = target.split("_")
    if kind == "normal":
        pid = await mk_normal_project("ex-target", {
            f"ex_{name}": role for name, (_platform, role) in SUBJECTS.items()
            if role is not None})
    elif kind == "private":
        async with db_module.SessionLocal() as s:
            p = Project(name=f"ex_{uuid4().hex[:8]}", kind=Project.KIND_PRIVATE,
                        description="", owner_id=owner_uid, status=status)
            s.add(p)
            await s.commit()
            return p.id
    else:
        async with db_module.SessionLocal() as s:
            pid = (await s.execute(select(Project.id).where(
                Project.kind == Project.KIND_PUBLIC))).scalar_one()
    if status != Project.STATUS_ACTIVE:
        async with db_module.SessionLocal() as s:
            await s.execute(update(Project).where(Project.id == pid).values(
                status=status))
            await s.commit()
    return pid


async def _rerun_bit(client, headers: dict, eid: int) -> tuple[tuple, bool | None]:
    """(详情的状态码, 重跑位);不可见时位为 None。"""
    d = await client.get(f"/api/executions/{eid}", headers=headers)
    if d.status_code != 200:
        return await _outcome(d), None
    return await _outcome(d), d.json()["capabilities"]["rerun"]


# ── 矩阵:定域 → 表 C → 生命周期 ─────────────────────────────────────

def expected(action: str, target: str, subject: str, initiator: str) -> tuple[int, str | None]:
    """一格的结论。``initiator`` 是这条执行的发起人(发起人本人那一腿只对它成立,
    项目管理员那一腿是 D5)。"""
    _platform_role, project_role = SUBJECTS[subject]
    kind, status = target.split("_")
    if status == Project.STATUS_DELETING:
        return (404, None)                      # 冻结:与不存在同形
    if kind == "public":
        return (403, "behavior_forbidden")      # 人人可见,谁都没有执行动作
    if kind == "private":
        if subject != "owner":
            return (404, None)                  # 不可见(含发起人:别人的私有空间)
    else:
        if project_role is None:
            return (404, None)                  # 不可见:平台角色不给项目关系
        if project_role != _ADMIN and subject != initiator:
            return (403, "behavior_forbidden")  # 可见、无资格
    if action == "delete" and status == Project.STATUS_ARCHIVED:
        return (409, "project_not_active")      # 删除是扩张动作;取消收缩,归档可做
    return (200, None) if action == "cancel" else (204, None)


def _bit(outcome: tuple[int, str | None]) -> bool:
    """能力位 = 端点的资格步会不会放行(403 / 404 / 生命周期 409 都是不放行)。"""
    return outcome[0] not in (403, 404, 409)


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("subject", SUBJECTS)
async def test_cancel_and_delete_follow_the_domain(client, target, subject):
    """9 个身份 × 7 种容器,各打取消与删除;资格位(详情与列表行)与写点同一结论。
    两条执行:writer 发起的(发起人本人那一腿)与 pad 发起的(只剩管理员那一腿)。"""
    headers = {name: await role_headers(client, f"ex_{name}", role=role)
               for name, (role, _project_role) in SUBJECTS.items()}
    pid = await _target_project(target, await _uid("ex_owner"))
    rows = {"writer": (await _seed("ex_writer", pid=pid, status="running"),
                       await _seed("ex_writer", pid=pid)),
            "pad": (await _seed("ex_pad", pid=pid, status="running"),
                    await _seed("ex_pad", pid=pid))}
    h = headers[subject]

    listed = {row["id"]: row for row in (await client.get(
        f"/api/executions?projectId={pid}", headers=h)).json()["items"]}
    for initiator, (run_id, done_id) in rows.items():
        for action, eid in (("cancel", run_id), ("delete", done_id)):
            want = expected(action, target, subject, initiator)
            d = await client.get(f"/api/executions/{eid}", headers=h)
            if want[0] == 404:
                assert d.status_code == 404, (action, initiator, d.text)
                assert eid not in listed, (action, initiator)     # 不可见的不进列表
            else:
                assert d.status_code == 200, (action, initiator, d.text)
                caps = d.json()["capabilities"]
                assert caps[action] is _bit(want), (action, initiator, caps)
                assert listed[eid]["capabilities"] == caps        # 列表行 = 详情
            got = await _outcome(await _fire(client, action, eid, h))
            assert got == want, (action, initiator, got, want)


async def test_delete_requires_a_finished_execution(client):
    """删除的状态条件留在端点(409 execution_not_terminal),不进能力位:有资格的人对
    在飞的单位仍为真,点下去 409,行不动。"""
    me = await role_headers(client, "ex_nt")
    pid = await mk_normal_project("ex-not-terminal", {"ex_nt": _MEMBER})
    run_id = await _seed("ex_nt", pid=pid, status="running")
    d = await client.get(f"/api/executions/{run_id}", headers=me)
    assert d.status_code == 200 and d.json()["capabilities"]["delete"] is True
    got = await _outcome(await _fire(client, "delete", run_id, me))
    assert got == (409, "execution_not_terminal")
    async with db_module.SessionLocal() as s:
        assert await s.get(Execution, run_id) is not None


# ── 个人域(入站临时调用)───────────────────────────────────────────

async def test_personal_domain_initiator_and_the_initiating_token(client):
    """没有项目,也就没有项目上界:取消 = 发起人本人或发起的那枚令牌;删除 =
    发起人本人(端点只认 JWT);重跑不支持。"""
    me = await role_headers(client, "ex_me")
    peer = await role_headers(client, "ex_peer")
    my_uid = await _uid("ex_me")
    tok_a, plain_a = await mk_token(principal_id=my_uid)
    _b, plain_b = await mk_token(principal_id=my_uid, name="b")
    gtk_a, gtk_b = await _gtk(plain_a), await _gtk(plain_b)
    # 两种发起:JWT、A 令牌;各有 running(取消)与 done(删除)两条
    jwt_run, jwt_done, jwt_kept = (await _seed("ex_me", source="adhoc", status="running"),
                                   await _seed("ex_me", source="adhoc"),
                                   await _seed("ex_me", source="adhoc"))
    tok_run, tok_done = (await _seed("ex_me", source="adhoc", status="running",
                                     token_id=tok_a),
                         await _seed("ex_me", source="adhoc", token_id=tok_a))

    for eid, caps in ((jwt_run, {"cancel": True, "delete": True, "rerun": False}),
                      (tok_run, {"cancel": True, "delete": True, "rerun": False})):
        d = await client.get(f"/api/executions/{eid}", headers=me)
        assert d.status_code == 200 and d.json()["capabilities"] == caps
    assert (await _outcome(await _fire(client, "cancel", jwt_run, me))) == (200, None)
    assert (await _outcome(await _fire(client, "cancel", tok_run, me))) == (200, None)
    assert (await _outcome(await _fire(client, "delete", jwt_done, me))) == (204, None)
    assert (await _outcome(await _fire(client, "delete", tok_done, me))) == (204, None)

    # 发起的那枚令牌:取消得了;删除端点只认 JWT,停在认证层
    tok_run2 = await _seed("ex_me", source="adhoc", status="running", token_id=tok_a)
    tok_done2 = await _seed("ex_me", source="adhoc", token_id=tok_a)
    d = await client.get(f"/api/executions/{tok_run2}", headers=gtk_a)
    assert d.status_code == 200 and d.json()["capabilities"] == {
        "cancel": True, "delete": False, "rerun": False}
    assert (await _outcome(await _fire(client, "cancel", tok_run2, gtk_a))) == (200, None)
    r = await _fire(client, "delete", tok_done2, gtk_a)
    assert r.status_code == 401, r.text

    # 同属主的另一枚令牌:读得到(属主当前读权),但不是发起的那一枚 —— 取消不了
    d = await client.get(f"/api/executions/{tok_done2}", headers=gtk_b)
    assert d.status_code == 200 and d.json()["capabilities"]["cancel"] is False
    assert (await _outcome(await _fire(client, "cancel", tok_done2, gtk_b)))[0] == 404
    # 令牌取消不了属主经 JWT 发起的调用(发起的那枚不是它;读得到,取消位为假)
    d = await client.get(f"/api/executions/{jwt_kept}", headers=gtk_a)
    assert d.status_code == 200 and d.json()["capabilities"]["cancel"] is False
    assert (await _outcome(await _fire(client, "cancel", jwt_kept, gtk_a)))[0] == 404

    # 别人:与不存在同形
    assert (await client.get(f"/api/executions/{jwt_run}", headers=peer)).status_code == 404
    assert (await _outcome(await _fire(client, "cancel", jwt_run, peer)))[0] == 404
    assert (await _outcome(await _fire(client, "delete", jwt_done, peer)))[0] == 404
    assert (await client.get("/api/executions", headers=peer)).json()["items"] == []

    # 重跑:个人域不支持
    assert (await _rerun_bit(client, me, jwt_kept)) == ((200, None), False)
    got = await _outcome(await client.post(f"/api/executions/{jwt_kept}/rerun",
                                           headers=me))
    assert got == (409, "rerun_unsupported")


async def test_personal_domain_refuses_platform_admins_and_project_tokens(client):
    """个人域没有项目,也就没有平台角色与项目令牌的位置:平台 admin 与项目令牌对别人的
    临时调用都是 404(与不存在同形)。"""
    await role_headers(client, "ex_pa")
    ops = await role_headers(client, "ex_ops", role="admin")
    await role_headers(client, "ex_ph")
    pid = await mk_normal_project("ex-pt", {"ex_ph": _ADMIN})
    _ptok, plain = await _project_token(pid, await _uid("ex_ph"))
    gtk = await _gtk(plain)
    run_id = await _seed("ex_pa", source="adhoc", status="running")
    done_id = await _seed("ex_pa", source="adhoc")
    for h in (ops, gtk):
        assert (await client.get(f"/api/executions/{done_id}", headers=h)).status_code == 404
        assert (await _outcome(await _fire(client, "cancel", run_id, h)))[0] == 404
        assert (await client.get("/api/executions", headers=h)).json()["items"] == []
    # 删除端点只认 JWT:平台 admin 404,令牌停在认证层
    assert (await _outcome(await _fire(client, "delete", done_id, ops)))[0] == 404
    assert (await _fire(client, "delete", done_id, gtk)).status_code == 401


# ── 令牌主体(项目域)───────────────────────────────────────────────

async def _project_token(pid: int, principal_id: int) -> tuple[int, str]:
    """项目令牌(负责人 = ``principal_id``,须是该项目的项目管理员)。"""
    plain = at_svc.generate_plaintext()
    async with db_module.SessionLocal() as s:
        tok = AccessToken(
            principal_id=principal_id, kind=at_svc.PROJECT_KIND, project_id=pid,
            name="ex-ptok", token_hash=at_svc.sha256_hex(plain),
            token_hint=at_svc.token_hint_of(plain),
            expires_at=datetime.now(UTC) + timedelta(days=30))
        s.add(tok)
        await s.commit()
        return tok.id, plain


async def test_tokens_cancel_only_what_they_initiated(client):
    """令牌只操作本令牌发起的行(D25):发起的那枚取消得了,属主经 JWT 也是发起人;
    别人的令牌连看都看不到。删除只认 JWT。"""
    writer = await role_headers(client, "ex_tw")
    pad = await role_headers(client, "ex_tp")
    reader = await role_headers(client, "ex_tr")
    pid = await mk_normal_project("ex-tok", {
        "ex_tw": _MEMBER, "ex_tp": _ADMIN, "ex_tr": _READER})
    w_uid, p_uid, r_uid = (await _uid("ex_tw"), await _uid("ex_tp"),
                           await _uid("ex_tr"))
    tok_w, plain_w = await mk_token(principal_id=w_uid)
    _tok_r, plain_r = await mk_token(principal_id=r_uid)
    ptok, plain_p = await _project_token(pid, p_uid)
    gtk_w, gtk_r, gtk_p = (await _gtk(plain_w), await _gtk(plain_r),
                           await _gtk(plain_p))

    async def by_token(owner: str, token_id: int, status: str = "running") -> int:
        return await _seed(owner, pid=pid, status=status, token_id=token_id)

    # 成员的个人令牌发起:这枚令牌取消得了;属主经 JWT 也是发起人(owner_id 本人)
    d = await client.get(f"/api/executions/{await by_token('ex_tw', tok_w)}",
                         headers=gtk_w)
    assert d.status_code == 200 and d.json()["capabilities"] == {
        "cancel": True, "delete": False, "rerun": False}
    assert (await _outcome(await _fire(
        client, "cancel", await by_token("ex_tw", tok_w), gtk_w))) == (200, None)
    assert (await _outcome(await _fire(
        client, "cancel", await by_token("ex_tw", tok_w), writer))) == (200, None)
    assert (await _outcome(await _fire(
        client, "delete", await by_token("ex_tw", tok_w, "done"), writer))) == (204, None)
    assert (await _fire(client, "delete", await by_token("ex_tw", tok_w, "done"),
                        gtk_w)).status_code == 401

    # 项目令牌发起(负责人 = pad):这枚令牌取消得了,负责人经 JWT 也是发起人
    assert (await _outcome(await _fire(
        client, "cancel", await by_token("ex_tp", ptok), gtk_p))) == (200, None)
    assert (await _outcome(await _fire(
        client, "cancel", await by_token("ex_tp", ptok), pad))) == (200, None)

    # 别人的令牌够不着(令牌只看本令牌发起的行 → 与不存在同形)
    other = await by_token("ex_tp", ptok)
    for h in (gtk_w, gtk_r):
        assert (await client.get(f"/api/executions/{other}", headers=h)).status_code == 404
        assert (await _outcome(await _fire(client, "cancel", other, h)))[0] == 404

    # 不是发起人的成员:JWT 发起的执行,成员可见但没有取消位(403);令牌不可见
    by_jwt = await _seed("ex_tw", pid=pid, status="running")
    d = await client.get(f"/api/executions/{by_jwt}", headers=reader)
    assert d.status_code == 200 and d.json()["capabilities"] == {
        "cancel": False, "delete": False, "rerun": False}
    got = await _outcome(await _fire(client, "cancel", by_jwt, reader))
    assert got == (403, "behavior_forbidden")
    assert (await _outcome(await _fire(client, "cancel", by_jwt, gtk_r)))[0] == 404
    # 项目管理员持有的项目令牌取消不了别人发起的执行(方案 §9.6「令牌隔离」)
    assert (await _outcome(await _fire(client, "cancel", by_jwt, gtk_p)))[0] == 404


# ── 拒绝域:定位失败(B17)───────────────────────────────────────────

async def test_unlocatable_rows_are_refused_even_for_the_initiator(client):
    """定位失败的两副样子:种子项目 id 上没有项目行;同数字 ID 重建(uid 已不是
    执行落库时的那个)。发起人本人也读不到、取消不了、删不掉、重跑不了 —— 此前
    取消与删除没有这道前置门(B17)。"""
    me = await role_headers(client, "ex_b17")
    uid = await _uid("ex_b17")
    async with db_module.SessionLocal() as s:
        space = (await s.execute(select(Project.id, Project.project_uid).where(
            Project.kind == Project.KIND_PRIVATE, Project.owner_id == uid))).first()
        ghost = mk_execution(owner_id=uid, owner_name="ex_b17", status="done",
                             total_runs=1, passed=1)
        rebuilt = mk_execution(
            owner_id=uid, owner_name="ex_b17", status="done", total_runs=1, passed=1,
            project_id_snapshot=space.id, project_uid_snapshot=uuid4())
        s.add_all([ghost, rebuilt])
        await s.commit()
        ids = [ghost.id, rebuilt.id]

    for eid in ids:
        assert (await client.get(f"/api/executions/{eid}", headers=me)).status_code == 404
        for action in ("cancel", "delete"):
            r = await _fire(client, action, eid, me)
            assert r.status_code == 404, (action, r.text)
        assert (await client.post(f"/api/executions/{eid}/rerun", headers=me)
                ).status_code == 404
    assert (await client.get("/api/executions", headers=me)).json()["items"] == []
    async with db_module.SessionLocal() as s:
        left = (await s.execute(select(Execution.id).where(
            Execution.id.in_(ids)))).scalars().all()
    assert sorted(left) == sorted(ids)              # 拒绝不是删除:行都还在


# ── 重跑位 ─────────────────────────────────────────────────────────

@pytest.mark.usefixtures("plate_mock")
async def test_rerun_bit_scenario_sources(client, monkeypatch):
    """场景来源:对目标场景有当前执行权 ∧ 目标项目 active,不限发起人;场景已删 /
    项目归档 / Suite 编排 / 入站临时调用恒假。位为真 ⇒ 端点过资格步真的发起。"""
    writer = await role_headers(client, "ex_rw")
    reader = await role_headers(client, "ex_rr")
    pid = await mk_normal_project("ex-rerun", {"ex_rw": _MEMBER, "ex_rr": _READER})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=writer,
                          json=make_draft("sc-ex-live", steps=[{"id": "s1"}]))
    assert r.status_code == 201, r.text

    def recipe(sid: str) -> dict:
        return {"runId": f"r-{sid}", "scenarioId": sid}

    live = await _seed("ex_rw", pid=pid, scenario_id="sc-ex-live",
                       config=recipe("sc-ex-live"))
    gone = await _seed("ex_rw", pid=pid, scenario_id="sc-ex-gone",
                       config=recipe("sc-ex-gone"))
    suite = await _seed("ex_rw", pid=pid, source="suite")
    adhoc = await _seed("ex_rw", source="adhoc")

    for h in (writer, reader):                      # 成员不限发起人
        assert (await _rerun_bit(client, h, live)) == ((200, None), True)
    assert (await _rerun_bit(client, reader, gone))[1] is False
    assert (await _rerun_bit(client, writer, suite))[1] is False
    assert (await _rerun_bit(client, writer, adhoc)) == ((200, None), False)
    # 位为假 ⇒ 重跑端点回 403 / 404 / 409,不会真发起
    got = await _outcome(await client.post(f"/api/executions/{gone}/rerun",
                                           headers=reader))
    assert got == (404, "scenario_not_found")
    got = await _outcome(await client.post(f"/api/executions/{suite}/rerun",
                                           headers=writer))
    assert got == (409, "suite_graph_rerun_unsupported")
    got = await _outcome(await client.post(f"/api/executions/{adhoc}/rerun",
                                           headers=writer))
    assert got == (409, "rerun_unsupported")

    # 位为真 ⇒ 端点过资格步,真的发起新的一次(发起人之外的成员)
    calls: list[dict] = []
    _patch_launch_capture(monkeypatch, calls)
    r = await client.post(f"/api/executions/{live}/rerun", headers=reader)
    assert r.status_code == 201, r.text

    # 归档起目标项目不再 active:位下翻,端点 409
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(Project.id == pid).values(
            status=Project.STATUS_ARCHIVED))
        await s.commit()
    assert (await _rerun_bit(client, reader, live))[1] is False
    got = await _outcome(await client.post(f"/api/executions/{live}/rerun",
                                           headers=reader))
    assert got == (409, "project_not_active")


async def test_rerun_bit_integration_source(client):
    """集成来源:订阅持有人本人 ∧ 已确认 ∧ 模板仍在 ∧ 项目 active(扩张动作)。位按
    **模板**算 —— 重跑用的是持有人对同一模板的当前确认值,不看原执行当初挂的是
    哪条订阅。"""
    writer = await role_headers(client, "ex_iw")
    reader = await role_headers(client, "ex_ir")
    pad = await role_headers(client, "ex_ip")
    pid = await mk_normal_project("ex-rerun-i", {
        "ex_iw": _MEMBER, "ex_ir": _READER, "ex_ip": _ADMIN})
    pad_uid = await _uid("ex_ip")
    async with db_module.SessionLocal() as s:
        tpl_a = IntegrationTask(name="ex-tpl-a", owner_id=pad_uid,
                                scenario_id="sc-ex-none", project_id=pid)
        tpl_b = IntegrationTask(name="ex-tpl-b", owner_id=pad_uid,
                                scenario_id="sc-ex-none", project_id=pid)
        s.add_all([tpl_a, tpl_b])
        await s.flush()
        confirmed = IntegrationSubscription(
            template_id=tpl_a.id, holder_id=await _uid("ex_iw"),
            scheme_choice="raw", consent_fingerprint="fp")
        # 空指纹 = 未确认(0071 起不派发)
        pending = IntegrationSubscription(
            template_id=tpl_b.id, holder_id=await _uid("ex_ir"),
            scheme_choice="raw", consent_fingerprint="")
        s.add_all([confirmed, pending])
        await s.commit()
        tpl_a_id, confirmed_id = tpl_a.id, confirmed.id
        tpl_b_id, pending_id = tpl_b.id, pending.id

    by_confirmed = await _seed("ex_iw", pid=pid, source="integration",
                               integration=(tpl_a_id, confirmed_id))
    by_pending = await _seed("ex_ir", pid=pid, source="integration",
                             integration=(tpl_b_id, pending_id))
    assert (await _rerun_bit(client, writer, by_confirmed)) == ((200, None), True)
    assert (await _rerun_bit(client, reader, by_pending))[1] is False      # 未确认
    assert (await _rerun_bit(client, pad, by_confirmed))[1] is False       # 没订阅
    assert (await _rerun_bit(client, writer, by_pending))[1] is False      # 没订阅这个模板
    assert (await _rerun_bit(client, reader, by_confirmed))[1] is False    # 没订阅这个模板
    for eid, h in ((by_pending, reader), (by_confirmed, pad), (by_pending, writer)):
        got = await _outcome(await client.post(f"/api/executions/{eid}/rerun",
                                               headers=h))
        assert got == (409, "subscription_required"), (eid, got)

    # 重跑是扩张动作:项目归档起位下翻
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(Project.id == pid).values(
            status=Project.STATUS_ARCHIVED))
        await s.commit()
    assert (await _rerun_bit(client, writer, by_confirmed))[1] is False
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(Project.id == pid).values(
            status=Project.STATUS_ACTIVE))
        await s.commit()
    assert (await _rerun_bit(client, writer, by_confirmed))[1] is True

    # 模板下架:位下翻,端点 404
    async with db_module.SessionLocal() as s:
        await s.execute(update(IntegrationTask).where(
            IntegrationTask.id == tpl_a_id).values(removed_at=datetime.now(UTC)))
        await s.commit()
    assert (await _rerun_bit(client, writer, by_confirmed))[1] is False
    got = await _outcome(await client.post(f"/api/executions/{by_confirmed}/rerun",
                                           headers=writer))
    assert got == (404, "not_found")


# ── 定域是纯函数;写点自带这道门 ────────────────────────────────────
#
# 接口面上读门(``get_visible_execution``)先把冻结与拒绝的行挡成 404,走不到写点
# —— 上面的矩阵因此分不出「写点自己有没有定域」。这里绕过读门直接打定域函数、
# 写点与求值:它们不靠读门兜着。

def _ex(source: str = "scenario", pid: int | None = 7,
        puid: object = uuid4()) -> Execution:
    """不入库的执行行(定域只读 ``source_type`` 与项目双键)。"""
    return Execution(source_type=source, project_id_snapshot=pid,
                     project_uid_snapshot=puid)


def _proj(status: str) -> Project:
    return Project(kind=Project.KIND_NORMAL, status=status)      # 不入库


@pytest.mark.parametrize("ex,project,want", [
    (_ex("ad_hoc", None, None), None, ExecutionDomain.PERSONAL),
    (_ex("ad_hoc"), None, ExecutionDomain.REFUSED),            # ad_hoc 却带项目键
    (_ex(), None, ExecutionDomain.REFUSED),                    # 项目已删 / 同数字 ID 重建
    (_ex(pid=None, puid=None), None, ExecutionDomain.REFUSED),  # 缺键
    (_ex(), _proj(Project.STATUS_ACTIVE), ExecutionDomain.PROJECT),
    (_ex(), _proj(Project.STATUS_ARCHIVED), ExecutionDomain.PROJECT),
    (_ex(), _proj(Project.STATUS_DELETING), ExecutionDomain.FROZEN),
    (_ex(), _proj(Project.STATUS_DELETE_FAILED), ExecutionDomain.FROZEN),
], ids=["adhoc", "adhoc-keyed", "gone", "no-keys", "active", "archived",
        "deleting", "delete-failed"])
def test_scope_of_has_four_conclusions(ex, project, want):
    """``project is None`` 不等于个人域:按 ``source_type`` 分流(方案 §4.6)。"""
    assert execution_access.scope_of(ex, project).domain is want


async def _denied_everywhere(s, ex: Execution, actors: list[int]) -> None:
    """每个主体直接调写点:取消与删除都 404;三个能力位全假。"""
    for uid in actors:
        who = Principal(user=await s.get(User, uid), identity_mode="personal")
        for action in ("cancel", "delete"):
            with pytest.raises(HTTPException) as e:
                await execution_access.require_execution_action(s, who, ex, action)
            assert e.value.status_code == 404, (uid, action, e.value.detail)
        assert await execution_access.action_capabilities(s, who, [ex]) == {
            ex.id: {"cancel": False, "delete": False, "rerun": False}}


@pytest.mark.parametrize("status", [Project.STATUS_DELETING,
                                    Project.STATUS_DELETE_FAILED])
async def test_write_point_refuses_a_frozen_project_on_its_own(client, status):
    """冻结:发起人本人与项目管理员都是 404(不是生命周期 409)。"""
    await role_headers(client, "ex_fz")
    await role_headers(client, "ex_fz_pad")
    fz, pad = await _uid("ex_fz"), await _uid("ex_fz_pad")
    pid = await mk_normal_project("ex-frozen", {"ex_fz": _MEMBER, "ex_fz_pad": _ADMIN})
    run_id = await _seed("ex_fz", pid=pid, status="running")
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(Project.id == pid).values(status=status))
        await s.commit()
    async with db_module.SessionLocal() as s:
        await _denied_everywhere(s, await s.get(Execution, run_id), [fz, pad])


async def test_write_point_refuses_an_unlocatable_row_on_its_own(client):
    """拒绝:定位失败的两种样子,发起人本人直接调写点也是 404。"""
    await role_headers(client, "ex_rf")
    uid = await _uid("ex_rf")
    async with db_module.SessionLocal() as s:
        ghost = mk_execution(owner_id=uid, owner_name="ex_rf", status="done",
                             total_runs=1, passed=1)
        space = (await s.execute(select(Project.id, Project.project_uid).where(
            Project.kind == Project.KIND_PRIVATE, Project.owner_id == uid))).first()
        rebuilt = mk_execution(
            owner_id=uid, owner_name="ex_rf", status="done", total_runs=1, passed=1,
            project_id_snapshot=space.id, project_uid_snapshot=uuid4())
        s.add_all([ghost, rebuilt])
        await s.commit()
        ids = [ghost.id, rebuilt.id]
    async with db_module.SessionLocal() as s:
        for eid in ids:
            await _denied_everywhere(s, await s.get(Execution, eid), [uid])


# ── 写点的锁 ───────────────────────────────────────────────────────

@pytest.mark.usefixtures("lock_log")
@pytest.mark.parametrize("action,key", [("cancel", "execution.cancel"),
                                        ("delete", "execution.delete")])
async def test_write_points_lock_the_scope_project(client, request, action, key):
    """锁的是执行定域到的那个项目,键是这一个动作的;可见但无资格停在门外的行事实
    核对,不占锁。"""
    log = request.getfixturevalue("lock_log")
    await role_headers(client, "ex_w")
    pad = await role_headers(client, "ex_p")
    reader = await role_headers(client, "ex_r")
    pid = await mk_normal_project("ex-lock", {
        "ex_w": _MEMBER, "ex_p": _ADMIN, "ex_r": _READER})
    status = "running" if action == "cancel" else "done"

    mine = await _seed("ex_w", pid=pid, status=status)
    assert (await _outcome(await _fire(client, action, mine, reader))) == (
        403, "behavior_forbidden")
    assert log == []

    theirs = await _seed("ex_w", pid=pid, status=status)
    assert (await _outcome(await _fire(client, action, theirs, pad)))[0] in (200, 204)
    assert log == [(pid, key, None)]


@pytest.mark.usefixtures("lock_log")
async def test_personal_domain_writes_do_not_lock(client, request):
    """个人域没有项目可锁。"""
    log = request.getfixturevalue("lock_log")
    me = await role_headers(client, "ex_pl")
    eid = await _seed("ex_pl", source="adhoc", status="running")
    assert (await _outcome(await _fire(client, "cancel", eid, me))) == (200, None)
    assert log == []


async def _backend_pid(db) -> int:
    return (await db.execute(text("SELECT pg_backend_pid()"))).scalar_one()


async def _wait_until_blocked_on_lock(backend_pid: int) -> None:
    """等这个后端在锁上等 —— 请求已走到锁内重验那一步,预检已经通过。"""
    async with db_module.SessionLocal() as probe:
        for _ in range(200):
            wait = (await probe.execute(text(
                "SELECT wait_event_type FROM pg_stat_activity WHERE pid = :pid"),
                {"pid": backend_pid})).scalar_one_or_none()
            if wait == "Lock":
                return
            await asyncio.sleep(0.05)
    raise AssertionError("请求没有停在项目行锁上")


@pytest.mark.parametrize("race,want", [
    ("removed", (404, "not_found")),
    ("archived", (409, "project_not_active")),
])
async def test_write_point_reverifies_inside_the_lock(client, race, want):
    """锁外的判定只是预检:预检通过之后、拿到项目行之前,发起人被移出项目 / 项目
    被归档 —— 以锁内重读的角色与状态为准。"""
    await role_headers(client, "ex_lv")
    await role_headers(client, "ex_lv_pad")
    lv = await _uid("ex_lv")
    pid = await mk_normal_project("ex-lv", {"ex_lv": _MEMBER, "ex_lv_pad": _ADMIN})
    run_id = await _seed("ex_lv", pid=pid, status="running")
    done_id = await _seed("ex_lv", pid=pid)
    # 被移出:成员取消自己发起的执行(发起人本人那一腿);归档:管理员删除别人的
    # 执行(扩张动作,归档起冻结)—— 两条路在预检时都还过得了
    actor, action, eid = (("ex_lv", "cancel", run_id) if race == "removed"
                          else ("ex_lv_pad", "delete", done_id))

    async with db_module.SessionLocal() as a:
        who = Principal(user=await a.get(User, await _uid(actor)),
                        identity_mode="personal")
        ex = await a.get(Execution, eid)
        apid = await _backend_pid(a)
        async with db_module.SessionLocal() as b:
            await b.execute(text(
                "SELECT id FROM projects WHERE id = :p FOR UPDATE"), {"p": pid})
            task = asyncio.create_task(execution_access.require_execution_action(
                a, who, ex, action))
            await _wait_until_blocked_on_lock(apid)
            if race == "removed":
                await b.execute(delete(ProjectMember).where(
                    ProjectMember.project_id == pid, ProjectMember.user_id == lv))
            else:
                await b.execute(update(Project).where(Project.id == pid).values(
                    status=Project.STATUS_ARCHIVED))
            await b.commit()
        with pytest.raises(HTTPException) as e:
            await asyncio.wait_for(task, 15)
        assert (e.value.status_code, e.value.detail.get("code")) == want
