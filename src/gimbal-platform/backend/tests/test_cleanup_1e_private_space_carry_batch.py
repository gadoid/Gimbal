"""清理包 1e · 私有空间的项目层 carry 批不再是孤儿。

DP-04 把私有空间的 carry 值层开放给属主时只改了开批门
(``carry._resolve_scope(write=True)`` 对私有空间判属主),批次访问门与
「我的批次」镜头仍查成员行里的管理员 —— 私有空间不落成员行,属主自己开
的批自己 403、``?scope=mine`` 也看不到。界面上踩得到:执行配置页签的漂移
面板对私有空间可见,「生成批」之后跳批次详情即 403。

修后访问门与开批门同口径(表 C ``carry.batch.manage`` 私有空间格 = 属主;
授权体系切片 1e 起两道闸是 authz.gates.require_project 上的同一个键)。
不扩权:非属主照旧 403 且不泄露存在性;场景 op 挂 carry 批仍要 ops.write
(S3);归档空间的写冻结仍由服务层 A3 判。

修 1e 时探针实测的另一处:这道访问门对 ops.write 无条件放行,平台 admin 能
给属主开的批挂 op 再应用,值写进他人私有空间的 carry 层 —— 而直接写同一张
表是 404。Admin+ 对批次保持可见(读不设限,W3/D5),但写不旁路私有(方案
1.3):写私有空间的批走 carry 写面的同一道门。
"""
from __future__ import annotations

from app.authz.gates import permits, require_project
from app.core import db as db_module
from app.models import AdaptationOp, User
from app.routers.adaptations import _require_batch_read, _require_batch_write
from app.services import carry_store as cs
from fastapi import HTTPException
from sqlalchemy import select, text

from .helpers import make_draft, mk_normal_project, role_headers

_SERVICE = "fin-service"


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(text(
            "SELECT id FROM users WHERE username = :u"),
            {"u": username})).scalar_one()


async def _space_of(username: str) -> int:
    """该用户的默认私有空间(直插用户入口必然带一个)。"""
    from .helpers import default_space_id

    async with db_module.SessionLocal() as s:
        return await default_space_id(s, await _uid(username))


async def _open_batch(client, headers, scope_id: int) -> str:
    """在 scope_id(私有空间或普通项目)的项目层开 carry 批。"""
    r = await client.post("/api/adaptations/carry-batches", headers=headers,
                          json={"service": _SERVICE, "scope": "project",
                                "projectId": scope_id})
    assert r.status_code == 201, r.text
    return r.json()["batchId"]


async def _add_op(client, headers, batch_id: str, body: dict) -> dict:
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _bindings(scope_id: int) -> dict:
    async with db_module.SessionLocal() as s:
        return await cs.get_bindings(s, _SERVICE, ("project", scope_id))


async def _mine_ids(client, headers) -> set[str]:
    r = await client.get("/api/adaptations/batches", headers=headers,
                         params={"scope": "mine"})
    assert r.status_code == 200, r.text
    return {b["batchId"] for b in r.json()["items"]}


async def _passes(coro) -> bool:
    """闸放行 = 不抛;抛 HTTPException(任何状态码)= 拒。"""
    try:
        await coro
    except HTTPException:
        return False
    return True


# ── 属主:开得了就读得到、列得出 ───────────────────────────────────

async def test_owner_reads_and_lists_own_space_batch(client):
    h = await role_headers(client, "pe_owner", role="user")
    space = await _space_of("pe_owner")
    detail_batch = await _open_batch(client, h, space)

    r = await client.get(f"/api/adaptations/batches/{detail_batch}",
                         headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["carryScope"] == "project"
    assert body["carryScopeId"] == space
    assert detail_batch in await _mine_ids(client, h)


# ── 属主:carry op 挂得上、应用落到本空间的项目层、回滚还原 ─────────

async def test_owner_applies_and_rolls_back_carry_op_in_space(client):
    h = await role_headers(client, "pe_applier", role="user")
    space = await _space_of("pe_applier")
    async with db_module.SessionLocal() as s:
        await cs.put_bindings(
            s, _SERVICE, {"$.old": "space"}, updated_by_id=None,
            updated_by_name="t", scope=("project", space))
        await s.commit()

    batch_id = await _open_batch(client, h, space)
    rename = await _add_op(client, h, batch_id, {
        "opType": "renameCarryPath",
        "payload": {"service": _SERVICE, "from": "$.old", "to": "$.new"}})
    # 留一条 pending:单 op 批应用完即 completed,回滚只接受 open/applying
    await _add_op(client, h, batch_id, {
        "opType": "addCarryBinding",
        "payload": {"service": _SERVICE, "path": "$.keep", "value": "pending"}})
    r = await client.post(
        f"/api/adaptations/ops/{rename['id']}/apply", headers=h)
    assert r.status_code == 200, r.text
    assert await _bindings(space) == {"$.new": {"value": "space"}}
    async with db_module.SessionLocal() as s:
        public = await cs.public_scope(s)
        # 公共层未被触碰
        assert await cs.get_bindings(s, _SERVICE, public) == {}

    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=h)
    assert r.status_code == 200, r.text
    assert await _bindings(space) == {"$.old": {"value": "space"}}


# ── 非属主:照旧 403,不泄露存在性,镜头里看不到 ────────────────────

async def test_non_owner_is_still_locked_out(client):
    h_owner = await role_headers(client, "pe_own2", role="user")
    h_other = await role_headers(client, "pe_other", role="user")
    space = await _space_of("pe_own2")
    batch_id = await _open_batch(client, h_owner, space)

    r = await client.get(f"/api/adaptations/batches/{batch_id}",
                         headers=h_other)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=h_other,
                          json={"opType": "addCarryBinding",
                                "payload": {"path": "$.x", "value": "1"}})
    assert r.status_code == 403, r.text
    assert batch_id not in await _mine_ids(client, h_other)


# ── 不扩权:场景 op 挂 carry 批仍要 ops.write(S3)──────────────────

async def test_scenario_op_on_space_batch_still_requires_ops_write(client):
    h = await role_headers(client, "pe_s3", role="user")
    space = await _space_of("pe_s3")
    r = await client.post("/api/scenarios", headers=h, json=make_draft(
        "sc-pe-s3", steps=[{"kind": "step", "endpoint": "fin.settlement.create",
                            "call": {"protocol": "http",
                                     "service": _SERVICE, "headers": {}},
                            "request": {"kind": "request", "body": {
                                "amount": "${var.amount}"}},
                            "strategy": []}],
        system=["fin"], vars_map={"amount": 100}))
    assert r.status_code == 201, r.text
    sid = r.json()["meta"]["scenarioId"]

    batch_id = await _open_batch(client, h, space)
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=h,
                          json={"opType": "renameVar", "scenarioId": sid,
                                "payload": {"from": "amount", "to": "amt"}})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["capability"] == "ops.write"
    async with db_module.SessionLocal() as s:
        assert (await s.execute(select(AdaptationOp))).scalars().all() == []


# ── 生命周期:读归档空间的批次不 409,写仍冻结(A3)──────────────────

async def test_archived_space_batch_readable_but_writes_frozen(client):
    h = await role_headers(client, "pe_frozen", role="user")
    space = await _space_of("pe_frozen")
    batch_id = await _open_batch(client, h, space)
    op = await _add_op(client, h, batch_id, {
        "opType": "addCarryBinding",
        "payload": {"service": _SERVICE, "path": "$.token", "value": "t"}})
    async with db_module.SessionLocal() as s:
        await s.execute(text(
            "UPDATE projects SET status = 'archived' WHERE id = :p"),
            {"p": space})
        await s.commit()

    # 访问门只判资格:归档后仍读得到批次
    r = await client.get(f"/api/adaptations/batches/{batch_id}", headers=h)
    assert r.status_code == 200, r.text
    # 写的冻结在服务层按写目标所属项目判
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply", headers=h)
    assert r.status_code == 409, r.text
    assert "project_not_active" in r.text
    assert await _bindings(space) == {}
    # 开批入口的生命周期闸照旧
    r = await client.post("/api/adaptations/carry-batches", headers=h,
                          json={"service": _SERVICE, "scope": "project",
                                "projectId": space})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"


# ── 两道闸同口径(对账,防再漂移)──────────────────────────────────

async def test_open_gate_and_access_gate_agree(client):
    """对非 Admin+ 的每个身份:能开某项目层的批 ⇔ 能过该层批次的访问门。
    两道闸各写一份判定是漂移的根源。授权体系切片 1e 起它们是同一个
    ``require_project(…, "carry.batch.manage")``,这里改成钉「三处读同一个
    键」:开批入口的门、表 C 的资格、批次访问门的读与写。"""
    from app.models.project import Project, ProjectMember

    owner = await role_headers(client, "pe_ag_own", role="user")
    await role_headers(client, "pe_ag_adm", role="user")
    await role_headers(client, "pe_ag_mem", role="user")
    await role_headers(client, "pe_ag_out", role="user")
    space = await _space_of("pe_ag_own")
    pid = await mk_normal_project("pe-agree", {"pe_ag_adm": "admin",
                                               "pe_ag_mem": "member"})
    space_batch = await _open_batch(client, owner, space)
    proj_batch = await _open_batch(
        client, await role_headers(client, "pe_ag_adm", role="user"), pid)

    async with db_module.SessionLocal() as db:
        # 布景自检:私有空间确实没有成员行(否则本用例钉不住漂移)
        assert (await db.execute(select(ProjectMember.project_id).where(
            ProjectMember.project_id == space))).scalars().all() == []
        assert (await db.get(Project, space)).kind == Project.KIND_PRIVATE
        users = {name: await db.get(User, await _uid(name)) for name in (
            "pe_ag_own", "pe_ag_adm", "pe_ag_mem", "pe_ag_out")}
        cases = [
            (space_batch, space, {"pe_ag_own": True, "pe_ag_adm": False,
                                  "pe_ag_mem": False, "pe_ag_out": False}),
            (proj_batch, pid, {"pe_ag_own": False, "pe_ag_adm": True,
                               "pe_ag_mem": False, "pe_ag_out": False}),
        ]
        for batch_id, scope_id, expected in cases:
            for name, want in expected.items():
                opened = await _passes(require_project(
                    db, users[name], scope_id, "carry.batch.manage"))
                qualified = await permits(
                    db, users[name], await db.get(Project, scope_id),
                    "carry.batch.manage")
                read = await _passes(_require_batch_read(
                    db, users[name], batch_id))
                written = await _passes(_require_batch_write(
                    db, users[name], batch_id))
                assert opened is want, (name, scope_id, "开批入口的门")
                assert qualified is want, (name, scope_id, "表 C 的资格")
                assert read is want, (name, scope_id, "访问门(读)")
                assert written is want, (name, scope_id, "访问门(写)")


async def test_platform_admin_sees_but_cannot_write_private_space_batch(client):
    """Admin+ 对批次保持可见;写私有空间的批 = 写该空间的 carry 层,走 carry
    写面的同一道门:非属主 404,与平台 admin 直接写该空间 carry 层同码。
    修前挂 op 201、应用 200,值落进属主私有空间的 carry 层。"""
    h_owner = await role_headers(client, "pe_adm_own", role="user")
    h_admin = await role_headers(client, "pe_adm_ops", role="admin")
    space = await _space_of("pe_adm_own")
    batch_id = await _open_batch(client, h_owner, space)

    # 可见:读不设限
    r = await client.get(f"/api/adaptations/batches/{batch_id}",
                         headers=h_admin)
    assert r.status_code == 200, r.text

    # 不可写:挂 op 的拒绝与「直接写该空间 carry 层」同码同形
    direct = await client.put(
        f"/api/projects/{space}/carry/bindings/{_SERVICE}", headers=h_admin,
        json={"bindings": {"$.direct": {"value": "x"}}})
    assert direct.status_code == 404, direct.text
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=h_admin,
                          json={"opType": "addCarryBinding",
                                "payload": {"service": _SERVICE,
                                            "path": "$.viaBatch",
                                            "value": "y"}})
    assert r.status_code == 404, r.text
    assert (r.json()["detail"]["code"]
            == direct.json()["detail"]["code"] == "not_found")

    # 属主自己挂的 op,平台 admin 应用不了;回滚同样拒
    op = await _add_op(client, h_owner, batch_id, {
        "opType": "addCarryBinding",
        "payload": {"service": _SERVICE, "path": "$.own", "value": "z"}})
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=h_admin)
    assert r.status_code == 404, r.text
    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=h_admin)
    assert r.status_code == 404, r.text
    assert await _bindings(space) == {}

    # 属主照常
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=h_owner)
    assert r.status_code == 200, r.text
    assert await _bindings(space) == {"$.own": {"value": "z"}}
