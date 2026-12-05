"""清理包 a(适配与 Carry):S3 Carry 批挂场景 / 数据集 op + A3 Carry 面归档冻结。

S3(P0,附 E.2):carry 批的访问门对项目层批放行项目管理员(任意平台
角色),而 POST /batches/{id}/ops 收任意 opType —— 项目管理员可在自己开的
carry 批上挂 renameVar / 数据集 op 指向任意非私有场景(含他人项目),
apply 经 store 直写,全程不过表 B;数据集 op 的范围闸查调用方自选的
scenarioId,写目标却是 datasetId。修后:op 族须与批次 kind 对应,错挂要求
ops.write(create 与存量 op 的 apply 同闸);数据集 op 校验父场景。

A3(Carry 面):Carry 项目层写与 carry 批操作在归档项目上照写不误 ——
开批入口补生命周期闸,apply / 回滚落库前按写目标所属项目判状态,冻结 →
409 ``project_not_active``。(授权体系切片 1e:开批入口与批次访问门改读
表 C ``carry.batch.manage``,生命周期在 authz.gates.require_project 里判;
服务层按写目标判状态的那一道留作兜底)
"""
from __future__ import annotations

from copy import deepcopy

from app.core import db as db_module
from app.models import AdaptationOp, ComposerDataSet
from app.models.permission import Notification
from app.services import carry_store, data_set_store, scenario_store
from sqlalchemy import select

from .helpers import make_draft, mk_normal_project, role_headers

_EP = "fin.settlement.create"
_VARS = {"amount": 100, "flag": "a"}


def _step() -> dict:
    return {"kind": "step", "endpoint": _EP,
            "call": {"protocol": "http", "service": "fin-service",
                     "headers": {}},
            "request": {"kind": "request",
                        "body": {"amount": "${var.amount}",
                                 "flag": "${var.flag}"}},
            "strategy": []}


async def _project_scenario(client, headers, pid, sid, **draft_kw) -> str:
    """项目内建场景(1 步 + 两个标量变量:renameVar / 数据集列的落点)。"""
    r = await client.post(
        f"/api/projects/{pid}/scenarios", headers=headers,
        json=make_draft(sid, steps=[_step()], system=["fin"], vars_map=_VARS,
                        **draft_kw))
    assert r.status_code == 201, r.text
    return r.json()["meta"]["scenarioId"]


async def _open_batch(client, headers, *, scope: str | None = None,
                      project_id: int | None = None) -> str:
    """开 carry 值表批(缺省 = 公共层;scope=project = 项目层)。"""
    body: dict = {"service": None}
    if scope is not None:
        body.update(scope=scope, projectId=project_id)
    r = await client.post("/api/adaptations/carry-batches", headers=headers,
                          json=body)
    assert r.status_code == 201, r.text
    return r.json()["batchId"]


async def _add_op(client, headers, batch_id, body) -> dict:
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _scenario_payload(sid: str) -> dict:
    async with db_module.SessionLocal() as s:
        return deepcopy((await scenario_store.get_row(s, sid)).payload)


async def _notes(type_: str) -> list:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(Notification).where(
            Notification.type == type_))).scalars().all()


# ── S3: op 族须与批次 kind 对应(错挂要求 ops.write)─────────────────

async def test_project_admin_cannot_hang_scenario_op_on_carry_batch(client):
    """项目管理员(平台普通用户)开得了本项目层 carry 批,但挂载权只覆盖
    CARRY_OPS:场景 op 指向他人项目的场景 → 403 capability_forbidden
    (ops.write),不落 op 行;同批挂 carry 值表 op 照常。修复前 201,
    apply 即改写他人项目的场景。"""
    attacker = await role_headers(client, "ca_s3_atk", role="user")
    victim = await role_headers(client, "ca_s3_vic", role="user")
    atk_pid = await mk_normal_project("ca-s3-atk", {"ca_s3_atk": "admin"})
    vic_pid = await mk_normal_project("ca-s3-vic", {"ca_s3_vic": "admin"})
    sid = await _project_scenario(client, victim, vic_pid, "sc-ca-s3-victim")

    batch_id = await _open_batch(client, attacker, scope="project",
                                 project_id=atk_pid)
    r = await client.post(
        f"/api/adaptations/batches/{batch_id}/ops", headers=attacker,
        json={"opType": "renameVar", "scenarioId": sid,
              "payload": {"from": "amount", "to": "amt"}})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"
    assert r.json()["detail"]["capability"] == "ops.write"
    async with db_module.SessionLocal() as s:
        assert (await s.execute(select(AdaptationOp))).scalars().all() == []

    # 判序:op 族闸先于场景寻址 —— 指向他人私有场景不得走到「私有场景
    # 通知属主」分支(修复前 409 private_scenario_owner_only + 属主收通知)
    r = await client.post("/api/scenarios", headers=victim, json=make_draft(
        "sc-ca-s3-priv", steps=[_step()], system=["fin"], vars_map=_VARS))
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/api/adaptations/batches/{batch_id}/ops", headers=attacker,
        json={"opType": "renameVar", "scenarioId": "sc-ca-s3-priv",
              "payload": {"from": "amount", "to": "amt"}})
    assert r.status_code == 403, r.text
    assert await _notes("adaptation_pending") == []

    # 项目层批的项目管理员权限不被误伤:carry 值表 op 照常可挂
    op = await _add_op(client, attacker, batch_id, {
        "opType": "addCarryBinding",
        "payload": {"path": "$.token", "value": "t"}})
    assert op["opType"] == "addCarryBinding"


async def test_legacy_scenario_op_on_carry_batch_rejects_project_admin(client):
    """S3 应用时同闸(D5 同款):修复前已挂上 carry 批的场景 op(直插模拟
    存量行),项目层批的项目管理员 apply → 403,他人项目场景零变化。"""
    attacker = await role_headers(client, "ca_s3_latk", role="user")
    victim = await role_headers(client, "ca_s3_lvic", role="user")
    atk_pid = await mk_normal_project("ca-s3-latk", {"ca_s3_latk": "admin"})
    vic_pid = await mk_normal_project("ca-s3-lvic", {"ca_s3_lvic": "admin"})
    sid = await _project_scenario(client, victim, vic_pid, "sc-ca-s3-legacy")
    batch_id = await _open_batch(client, attacker, scope="project",
                                 project_id=atk_pid)

    async with db_module.SessionLocal() as s:
        op = AdaptationOp(batch_id=batch_id, scenario_id=sid,
                          op_type="renameVar",
                          payload={"from": "amount", "to": "amt"},
                          status="pending")
        s.add(op)
        await s.commit()
        op_id = op.id
    before = await _scenario_payload(sid)

    r = await client.post(f"/api/adaptations/ops/{op_id}/apply",
                          headers=attacker)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["capability"] == "ops.write"
    assert await _scenario_payload(sid) == before
    async with db_module.SessionLocal() as s:
        assert (await s.get(AdaptationOp, op_id)).status == "pending"


async def test_dataset_op_rejects_dataset_outside_addressed_scenario(client):
    """数据集 op 的范围闸只查调用方自选的 scenarioId:寻址一个非私有场景
    即可建 op,写目标却可以是他人私有场景的数据集。修后 apply 时校验
    数据集父场景与 op.scenario_id 一致 —— 不一致标 conflict、数据集零
    变化;父场景一致的 op 照常应用(正向对照)。"""
    adm = await role_headers(client, "ca_s3_dsa", role="admin")
    victim = await role_headers(client, "ca_s3_dsv", role="user")
    member = await role_headers(client, "ca_s3_dsm", role="user")
    r = await client.post("/api/scenarios", headers=victim, json=make_draft(
        "sc-ca-s3-private", steps=[_step()], system=["fin"], vars_map=_VARS))
    assert r.status_code == 201, r.text
    # adm 同是项目的可写成员(1e-③:平台 admin 须是目标项目的可写成员,
    # 否则在这道门就被拒,走不到本用例要测的数据集校验)
    pid = await mk_normal_project(
        "ca-s3-ds", {"ca_s3_dsm": "member", "ca_s3_dsa": "member"})
    sid = await _project_scenario(client, member, pid, "sc-ca-s3-ds")
    async with db_module.SessionLocal() as s:
        s.add(ComposerDataSet(dataset_id="ds-ca-own", scenario_id=sid,
                              name="项目数据集", description="",
                              rows=[{"amount": 1, "flag": "a"}], var_unlocks=[]))
        s.add(ComposerDataSet(dataset_id="ds-ca-private",
                              scenario_id="sc-ca-s3-private",
                              name="他人私有数据集", description="",
                              rows=[{"amount": 2, "flag": "a"}], var_unlocks=[]))
        await s.commit()

    batch_id = await _open_batch(client, adm)
    mapping = {"column": "flag", "map": {"a": "b"}}

    # 他人私有数据集:建 op 放行(寻址场景非私有),应用被拒
    foreign = await _add_op(client, adm, batch_id, {
        "opType": "mapDatasetValues", "scenarioId": sid,
        "datasetId": "ds-ca-private", "payload": mapping})
    r = await client.post(f"/api/adaptations/ops/{foreign['id']}/apply",
                          headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "conflict"
    assert "dataset_scenario_mismatch" in r.json()["note"]
    async with db_module.SessionLocal() as s:
        assert (await data_set_store.get_row(s, "ds-ca-private")).rows == [
            {"amount": 2, "flag": "a"}]

    # 正向对照:数据集属于寻址场景 → 照常应用
    own = await _add_op(client, adm, batch_id, {
        "opType": "mapDatasetValues", "scenarioId": sid,
        "datasetId": "ds-ca-own", "payload": mapping})
    r = await client.post(f"/api/adaptations/ops/{own['id']}/apply",
                          headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    async with db_module.SessionLocal() as s:
        assert (await data_set_store.get_row(s, "ds-ca-own")).rows == [
            {"amount": 1, "flag": "b"}]


# ── A3(Carry 面): 归档项目冻结 Carry 项目层写与 carry 批操作 ─────────

async def test_carry_layer_write_frozen_on_archived_project(client):
    """Carry 项目层写:归档项目的 PUT → 409 project_not_active;存活的无
    状态门入口(开项目层 carry 批)同码。判序:非成员恒 404、成员非管理员
    403 —— 归档态不作存在性探针;读面不冻结。"""
    pad = await role_headers(client, "ca_a3_pad", role="user")
    mem = await role_headers(client, "ca_a3_mem", role="user")
    out = await role_headers(client, "ca_a3_out", role="user")
    pid = await mk_normal_project("ca-a3-carry", {"ca_a3_pad": "admin",
                                                  "ca_a3_mem": "member"})
    r = await client.post(f"/api/projects/{pid}/archive", headers=pad)
    assert r.status_code == 200, r.text

    r = await client.put(f"/api/projects/{pid}/carry/defaults", headers=pad,
                         json={"defaults": {"$.a": {"value": "1"}}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"

    body = {"service": None, "scope": "project", "projectId": pid}
    r = await client.post("/api/adaptations/carry-batches", headers=pad,
                          json=body)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    r = await client.post("/api/adaptations/carry-batches", headers=out,
                          json=body)
    assert r.status_code == 404, r.text
    r = await client.post("/api/adaptations/carry-batches", headers=mem,
                          json=body)
    assert r.status_code == 403, r.text

    r = await client.get(f"/api/projects/{pid}/carry/defaults", headers=pad)
    assert r.status_code == 200, r.text


async def test_carry_batch_ops_frozen_on_archived_project(client):
    """Carry 批操作:归档前开好的项目层批,归档后 apply / rollback 均 409
    project_not_active,值表与 op 状态零变化;恢复后同一 op 放行。"""
    pad = await role_headers(client, "ca_a3_bpad", role="user")
    pid = await mk_normal_project("ca-a3-cbatch", {"ca_a3_bpad": "admin"})
    async with db_module.SessionLocal() as s:
        await carry_store.put_bindings(
            s, "fin-service", {"$.old": {"value": "v1"}},
            updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await s.commit()

    batch_id = await _open_batch(client, pad, scope="project", project_id=pid)
    # 批不带 service(全局默认表快照);op 的 payload.service 触服务绑定表,
    # 建 op 时现场补 before 像
    op = await _add_op(client, pad, batch_id, {
        "opType": "renameCarryPath",
        "payload": {"service": "fin-service", "from": "$.old", "to": "$.new"}})
    r = await client.post(f"/api/projects/{pid}/archive", headers=pad)
    assert r.status_code == 200, r.text

    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=pad)
    assert r.status_code == 409, r.text
    assert "project_not_active" in r.text
    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=pad)
    assert r.status_code == 409, r.text
    assert "project_not_active" in r.text
    async with db_module.SessionLocal() as s:
        assert await carry_store.get_bindings(
            s, "fin-service", ("project", pid)) == {"$.old": {"value": "v1"}}
        assert (await s.get(AdaptationOp, op["id"])).status == "pending"

    # 恢复解冻:同一 op 放行,落项目层
    r = await client.post(f"/api/projects/{pid}/restore", headers=pad)
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/adaptations/ops/{op['id']}/apply",
                          headers=pad)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    async with db_module.SessionLocal() as s:
        assert await carry_store.get_bindings(
            s, "fin-service", ("project", pid)) == {"$.new": {"value": "v1"}}
