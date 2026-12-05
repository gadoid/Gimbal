"""授权体系切片 1e-②:Carry 批的开批入口与访问门读表 C ``carry.batch.manage``。

全叉积由特征网格钉过(tests/test_authz_gates_grid.py 的 cb_* / cbp_*;切片 1h
删除)。这里留下的是切片结束后仍要成立的专项:

* 平台 admin 不旁路(D1):不是项目管理员的平台 admin 开不了批、写不了批;对
  批次保持可见(读不设限)—— 非成员 404,成员身份但非项目管理员 403;
* 公共层 = Admin+:其余人开批、读批、写批都是 403 behavior_forbidden(此前
  开批 403 capability_required、读批 403 capability_forbidden,两处口径不一);
* 非 Admin+ 看不到作用域项目时与不存在的批同形(403 capability_forbidden,门
  在取数之前,不借批 / op 的 id 探测存在性);看得到项目但没资格的成员是
  403 behavior_forbidden;
* 归档项目:读得到批次,写 409 project_not_active(生命周期进门,先于状态机);
* 个人层存量批:本人;平台 admin 读得到、写不得(404,与私有空间的批同口径)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models import AdaptationOp, User
from app.models.adaptation_batch import AdaptationBatch
from fastapi import HTTPException
from sqlalchemy import select

from .helpers import mk_normal_project, role_headers

_SERVICE = "cb-authz-svc"
_OP = {"opType": "addCarryBinding",
       "payload": {"service": _SERVICE, "path": "$.a", "value": "v"}}


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _outcome(r) -> tuple[int, str | None]:
    """(状态码, detail.code);成功响应 code 为 None。"""
    try:
        body = r.json()
    except ValueError:            # 204
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _open(client, headers, *, project_id: int | None = None):
    """开 carry 批:不传 project_id = 公共层。"""
    body: dict = {"service": _SERVICE}
    if project_id is not None:
        body.update(scope="project", projectId=project_id)
    return await client.post("/api/adaptations/carry-batches", headers=headers,
                             json=body)


async def _open_project_batch(client, headers, pid: int) -> str:
    r = await _open(client, headers, project_id=pid)
    assert r.status_code == 201, r.text
    return r.json()["batchId"]


async def _add_op(client, headers, batch_id: str, path: str = "$.a") -> int:
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=headers, json={
        "opType": "addCarryBinding",
        "payload": {"service": _SERVICE, "path": path, "value": "v"}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


_FACES = ("create_op", "apply", "skip", "patch", "rollback")


async def _write_faces(client, headers, batch_id: str, op_id: int) -> dict[str, tuple]:
    """批次的五个写面:挂 op / 应用 / 跳过 / 改 payload / 回滚。"""
    return {
        "create_op": await _outcome(await client.post(
            f"/api/adaptations/batches/{batch_id}/ops", headers=headers,
            json={"opType": "addCarryBinding", "payload": {"path": "$.zz"}})),
        "apply": await _outcome(await client.post(
            f"/api/adaptations/ops/{op_id}/apply", headers=headers)),
        "skip": await _outcome(await client.post(
            f"/api/adaptations/ops/{op_id}/skip", headers=headers)),
        "patch": await _outcome(await client.patch(
            f"/api/adaptations/ops/{op_id}", headers=headers,
            json={"payload": {}})),
        "rollback": await _outcome(await client.post(
            f"/api/adaptations/batches/{batch_id}/rollback", headers=headers)),
    }


async def _ops_of(batch_id: str) -> dict[int, str]:
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(AdaptationOp.id, AdaptationOp.status).where(
            AdaptationOp.batch_id == batch_id))).all()
        return dict(rows)


async def test_platform_admin_does_not_bypass_project_batches(client):
    """D1:平台 admin 不是项目管理员时,开批与批的五个写面都做不成 —— 非成员
    404(项目不可见),成员身份但非项目管理员 403;批次对平台 admin 保持可见。
    修前两路人都能开批、挂 op、应用、回滚(ops.write 无条件放行)。"""
    h_pad = await role_headers(client, "cb_pad", role="user")
    h_mem = await role_headers(client, "cb_mem", role="user")
    h_ops_out = await role_headers(client, "cb_ops_out", role="admin")
    h_ops_mem = await role_headers(client, "cb_ops_mem", role="admin")
    pid = await mk_normal_project("cb-bypass", {
        "cb_pad": "admin", "cb_mem": "member", "cb_ops_mem": "member"})

    # 开批:资格 = carry.batch.manage(普通项目 = 项目管理员)
    assert await _outcome(await _open(
        client, h_pad, project_id=pid)) == (201, None)
    assert await _outcome(await _open(
        client, h_ops_out, project_id=pid)) == (404, "not_found")
    denied = await _open(client, h_ops_mem, project_id=pid)
    assert await _outcome(denied) == (403, "behavior_forbidden")
    assert denied.json()["detail"]["behavior"] == "carry.batch.manage"

    # 两条 op:应用一条后批次不 completed,后面还能挂
    batch_id = await _open_project_batch(client, h_pad, pid)
    op_a = await _add_op(client, h_pad, batch_id, "$.a")
    op_b = await _add_op(client, h_pad, batch_id, "$.b")
    # 读不设限:平台 admin 看得到别人的批
    for h in (h_ops_out, h_ops_mem):
        assert (await client.get(
            f"/api/adaptations/batches/{batch_id}", headers=h)
        ).status_code == 200
    # 写不旁路
    assert await _write_faces(client, h_ops_out, batch_id, op_a) == {
        k: (404, "not_found") for k in _FACES}
    assert await _write_faces(client, h_ops_mem, batch_id, op_a) == {
        k: (403, "behavior_forbidden") for k in _FACES}
    assert set((await _ops_of(batch_id)).values()) == {"pending"}

    # 项目管理员照常;普通成员仍做不成(403,项目对他不是秘密)
    r = await client.post(f"/api/adaptations/ops/{op_a}/apply", headers=h_pad)
    assert r.status_code == 200, r.text
    got = await _write_faces(client, h_mem, batch_id, op_b)
    assert set(got.values()) == {(403, "behavior_forbidden")}, got
    assert (await _ops_of(batch_id))[op_b] == "pending"


async def test_public_layer_is_admin_only_with_one_answer(client):
    """公共层批 = Admin+(表 C 的 pa):其余人开批、读批、写批都是 403
    behavior_forbidden —— 公共库人人可见,不存在「看不见」这一说。"""
    h_user = await role_headers(client, "cb_pub_u", role="user")
    h_adm = await role_headers(client, "cb_pub_a", role="admin")
    denied = await _open(client, h_user)
    assert await _outcome(denied) == (403, "behavior_forbidden")
    assert denied.json()["detail"]["behavior"] == "carry.batch.manage"

    r = await _open(client, h_adm)
    assert r.status_code == 201, r.text
    batch_id = r.json()["batchId"]
    op_id = await _add_op(client, h_adm, batch_id)
    assert await _outcome(await client.get(
        f"/api/adaptations/batches/{batch_id}", headers=h_user)
    ) == (403, "behavior_forbidden")
    got = await _write_faces(client, h_user, batch_id, op_id)
    assert set(got.values()) == {(403, "behavior_forbidden")}, got

    # 存量公共层批(作用域 NULL,开批入口出现之前落的行):与经入口落的同口径
    async with db_module.SessionLocal() as s:
        s.add(AdaptationBatch(
            batch_id="cb-legacy-public", kind="carry", carry_scope=None,
            carry_scope_id=None, endpoint_id=f"carry:{_SERVICE}",
            from_version="-", to_version="-", status="open",
            operator_id=await _uid("cb_pub_a"), operator_name="cb_pub_a"))
        await s.commit()
    assert (await client.get(
        "/api/adaptations/batches/cb-legacy-public", headers=h_adm)
    ).status_code == 200
    assert (await client.post(
        "/api/adaptations/batches/cb-legacy-public/ops", headers=h_adm,
        json={"opType": "addCarryBinding", "payload": {"path": "$.a"}})
    ).status_code == 201
    assert await _outcome(await client.get(
        "/api/adaptations/batches/cb-legacy-public", headers=h_user)
    ) == (403, "behavior_forbidden")


async def test_invisible_project_is_indistinguishable_from_missing_batch(client):
    """门在取数之前:看不到作用域项目的非 Admin+,对真批与不存在的批拿到同一个
    回答(403 capability_forbidden),不借批 / op 的 id 探测存在性;看得到项目
    但没资格的成员是 403 behavior_forbidden。"""
    h_pad = await role_headers(client, "cb_hide_pad", role="user")
    h_mem = await role_headers(client, "cb_hide_mem", role="user")
    h_out = await role_headers(client, "cb_hide_out", role="user")
    pid = await mk_normal_project("cb-hide", {
        "cb_hide_pad": "admin", "cb_hide_mem": "member"})
    batch_id = await _open_project_batch(client, h_pad, pid)
    op_id = await _add_op(client, h_pad, batch_id)

    async def faces(batch: str, op: int, headers: dict) -> list[tuple]:
        return [
            await _outcome(await client.get(
                f"/api/adaptations/batches/{batch}", headers=headers)),
            *(await _write_faces(client, headers, batch, op)).values(),
        ]

    ghost = await faces("no-such-batch", 999999, h_out)
    assert set(ghost) == {(403, "capability_forbidden")}, ghost
    assert await faces(batch_id, op_id, h_out) == ghost
    got = await faces(batch_id, op_id, h_mem)
    assert set(got) == {(403, "behavior_forbidden")}, got


async def test_archived_project_batch_readable_but_writes_frozen_at_the_gate(
        client):
    """归档项目:读得到批次(不看生命周期);开批与五个写面在门口就是 409
    project_not_active(生命周期进门,先于批次状态机)。恢复后照常。"""
    h_pad = await role_headers(client, "cb_arch_pad", role="user")
    pid = await mk_normal_project("cb-arch", {"cb_arch_pad": "admin"})
    batch_id = await _open_project_batch(client, h_pad, pid)
    op_id = await _add_op(client, h_pad, batch_id)
    r = await client.post(f"/api/projects/{pid}/archive", headers=h_pad)
    assert r.status_code == 200, r.text

    assert (await client.get(
        f"/api/adaptations/batches/{batch_id}", headers=h_pad)
    ).status_code == 200
    opened = await _open(client, h_pad, project_id=pid)
    assert await _outcome(opened) == (409, "project_not_active")
    assert "carry 写入" in opened.json()["detail"]["message"]
    got = await _write_faces(client, h_pad, batch_id, op_id)
    assert set(got.values()) == {(409, "project_not_active")}, got
    assert (await _ops_of(batch_id))[op_id] == "pending"

    r = await client.post(f"/api/projects/{pid}/restore", headers=h_pad)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/adaptations/ops/{op_id}/apply", headers=h_pad)
    assert r.status_code == 200, r.text


async def test_personal_layer_legacy_batch_is_owner_only(client):
    """个人层 carry 批的层已收编为默认执行配置,开批 422 指路;存量行仍在:
    本人可读可挂 op;平台 admin 读得到、写不得(404,不旁路私有,与私有空间
    的批同口径 —— 方案 F.1 的原则,个人层这一条是本切片按同一原则对齐的);
    其余人与不存在同形(403 capability_forbidden)。"""
    h_owner = await role_headers(client, "cb_per_own", role="user")
    h_other = await role_headers(client, "cb_per_oth", role="user")
    h_adm = await role_headers(client, "cb_per_adm", role="admin")
    owner_id = await _uid("cb_per_own")
    async with db_module.SessionLocal() as s:
        s.add(AdaptationBatch(
            batch_id="cb-personal", kind="carry", carry_scope="user",
            carry_scope_id=owner_id, endpoint_id=f"carry:{_SERVICE}",
            from_version="-", to_version="-", status="open",
            operator_id=owner_id, operator_name="cb_per_own"))
        op = AdaptationOp(batch_id="cb-personal", op_type="addCarryBinding",
                          payload={"path": "$.a", "value": "v"},
                          status="pending")
        s.add(op)
        await s.commit()
        op_id = op.id

    for h in (h_owner, h_adm):
        assert (await client.get(
            "/api/adaptations/batches/cb-personal", headers=h)
        ).status_code == 200
    # 本人照常
    r = await client.post("/api/adaptations/batches/cb-personal/ops",
                          headers=h_owner, json={
        "opType": "addCarryBinding", "payload": {"path": "$.b"}})
    assert r.status_code == 201, r.text
    # 平台 admin:读得到、写不得
    assert await _write_faces(client, h_adm, "cb-personal", op_id) == {
        k: (404, "not_found") for k in _FACES}
    # 其余人与不存在同形
    got = await _write_faces(client, h_other, "cb-personal", op_id)
    assert set(got.values()) == {(403, "capability_forbidden")}, got
    assert await _outcome(await client.get(
        "/api/adaptations/batches/cb-personal", headers=h_other)
    ) == (403, "capability_forbidden")


async def test_scope_constraints_precede_qualification(client):
    """作用域本身的约束排在资格之前:scope=user 422 指路(人人一样,含平台
    admin);scope=project 缺 projectId 422。"""
    h_user = await role_headers(client, "cb_scope_u", role="user")
    h_adm = await role_headers(client, "cb_scope_a", role="admin")
    for h in (h_user, h_adm):
        r = await client.post("/api/adaptations/carry-batches", headers=h,
                              json={"service": _SERVICE, "scope": "user"})
        assert (r.status_code, r.json()["detail"]["code"]) == (
            422, "carry_user_scope_retired"), r.text
        r = await client.post("/api/adaptations/carry-batches", headers=h,
                              json={"service": _SERVICE, "scope": "project"})
        assert (r.status_code, r.json()["detail"]["code"]) == (
            422, "project_id_required"), r.text


async def test_access_gate_shape_without_http(client):
    """访问门自己的形状(不起 HTTP):场景批与不存在的 id 是运维面的 ops.write
    —— 非 Admin+ 403 capability_forbidden,Admin+ 过门(取数路径再 404)。"""
    from app.routers.adaptations import _require_batch_access

    await role_headers(client, "cb_gate_u", role="user")
    await role_headers(client, "cb_gate_a", role="admin")
    async with db_module.SessionLocal() as db:
        anyone = await db.get(User, await _uid("cb_gate_u"))
        admin = await db.get(User, await _uid("cb_gate_a"))
        for batch_id in ("no-such-batch", None):
            with pytest.raises(HTTPException) as e:
                await _require_batch_access(db, anyone, batch_id, write=True)
            assert e.value.status_code == 403
            assert e.value.detail["code"] == "capability_forbidden"
            assert e.value.detail["capability"] == "ops.write"
            await _require_batch_access(db, admin, batch_id, write=True)
