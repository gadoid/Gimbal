"""授权体系切片 1e-③:场景 / 数据集 op 的目标项目上界。

方案 §十:适配的 apply 与回滚要求是目标项目的可写成员。本切片取最小读法 ——
ops.write 运维面不变(非 Admin+ 照旧 403 capability_forbidden),平台 admin 另受
目标项目上界(表 C content.write):

* 普通项目的场景:平台 admin 须是该项目的可写角色 —— 非成员 404,项目用户 403,
  归档 / 删除态 409;
* 公共库的场景:那一格是行级管辖,批次的运维面本就由 ops.write 把门,照旧;
* 私有场景不由批次代改:沿用 D5(挂 op 409 并通知属主),这里不另判。

五个写面(挂 op / 应用 / 跳过 / 改 payload / 回滚)同门:它们动的是将要落到场景
上的东西 —— 挂上去的 op,别人一键应用就写进去了。矩阵 = 五个写面 × 五种目标 ×
八种身份 = 200 格。切换前的代码上平台 admin 不论是不是项目成员都「过门」,矩阵里
因此有 65 格不同;切换后逐格等于这里的期望。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models import AdaptationOp, User
from app.models.adaptation_batch import AdaptationBatch
from app.models.adaptation_snapshot import AdaptationSnapshot
from app.models.project import Project
from sqlalchemy import select, update

from tests.helpers import make_draft, mk_normal_project, role_headers
from tests.inbound_fixtures import publish_scenario

_BATCH = "sb-matrix"
_OP = {"opType": "renameVar", "payload": {"from": "amount", "to": "amt"}}
_FACES = ("create_op", "apply", "skip", "patch", "rollback")

#: 身份 → (平台角色, 普通项目里的成员行;None = 不是成员)
SUBJECTS: dict[str, tuple[str, str | None]] = {
    "ops_nonmember": ("admin", None),
    "super_nonmember": ("super_admin", None),
    "ops_reader": ("admin", "user"),
    "ops_writer": ("admin", "member"),
    "ops_pad": ("admin", "admin"),
    "reader": ("user", "user"),
    "writer": ("user", "member"),
    "pad": ("user", "admin"),
}
TARGETS = ("normal_active", "normal_archived", "normal_deleting",
           "private", "public")


def expected(face: str, target: str, subject: str) -> tuple[int, str | None]:
    """表 C 的结论 + 运维面的既有契约。"""
    platform_role, project_role = SUBJECTS[subject]
    if platform_role == "user":
        return (403, "capability_forbidden")         # 运维面不变:ops.write
    if target in ("private", "public"):
        return (409, None)                           # 不在本步的上界内
    if project_role in ("member", "admin"):          # 可写角色:过门
        return (409, "project_not_active") if target != "normal_active" \
            else (409, None)
    if project_role == "user":                       # 项目用户:可见、不可写
        return (403, "behavior_forbidden")
    return (404, "not_found")                        # 非成员:项目不可见


async def _outcome(r) -> tuple[int, str | None]:
    """(状态码, detail.code);成功响应 code 为 None。"""
    try:
        body = r.json()
    except ValueError:            # 204
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _faces(client, headers: dict, batch_id: str, sid: str, op_id: int
                 ) -> dict[str, tuple]:
    """五个写面。批是 rolled_back、op 是 conflict:过门之后每个写面都在状态机处
    被挡,不写任何行。"""
    b = f"/api/adaptations/batches/{batch_id}"
    return {
        "create_op": await _outcome(await client.post(
            f"{b}/ops", headers=headers, json={"scenarioId": sid, **_OP})),
        "apply": await _outcome(await client.post(
            f"/api/adaptations/ops/{op_id}/apply", headers=headers)),
        "skip": await _outcome(await client.post(
            f"/api/adaptations/ops/{op_id}/skip", headers=headers)),
        "patch": await _outcome(await client.patch(
            f"/api/adaptations/ops/{op_id}", headers=headers,
            json={"payload": {}})),
        "rollback": await _outcome(await client.post(
            f"{b}/rollback", headers=headers)),
    }


@pytest.mark.parametrize("face", _FACES)
@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("subject", SUBJECTS)
async def test_scenario_ops_require_writable_member_of_target_project(
        client, face, target, subject):
    headers = {name: await role_headers(client, f"sb_{name}", role=role)
               for name, (role, _project_role) in SUBJECTS.items()}
    pid = await mk_normal_project("sb-target", {
        f"sb_{name}": role for name, (_platform, role) in SUBJECTS.items()
        if role is not None})

    # 目标场景:普通项目(成员建)/ 私有空间(普通用户建)/ 公共库(发布 = 复制)
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=headers["writer"], json=make_draft("sc-sb-n"))
    assert r.status_code == 201, r.text
    sid = r.json()["meta"]["scenarioId"]
    if target == "normal_archived":
        r = await client.post(f"/api/projects/{pid}/archive",
                              headers=headers["pad"])
        assert r.status_code == 200, r.text
    elif target == "normal_deleting":
        async with db_module.SessionLocal() as s:
            await s.execute(update(Project).where(Project.id == pid).values(
                status=Project.STATUS_DELETING))
            await s.commit()
    elif target in ("private", "public"):
        r = await client.post("/api/scenarios", headers=headers["pad"],
                              json=make_draft("sc-sb-p"))
        assert r.status_code in (200, 201), r.text
        sid = "sc-sb-p"
        if target == "public":
            sid = await publish_scenario("sc-sb-p")

    # 场景批 + 一条指向该场景的 op + 一张快照(回滚的目标面)
    async with db_module.SessionLocal() as s:
        operator = (await s.execute(select(User.id).where(
            User.username == "sb_ops_pad"))).scalar_one()
        s.add(AdaptationBatch(
            batch_id=_BATCH, kind="correction", endpoint_id="fin.ep",
            from_version="-", to_version="-", status="rolled_back",
            operator_id=operator, operator_name="sb_ops_pad", scope=[sid]))
        op = AdaptationOp(batch_id=_BATCH, scenario_id=sid,
                          op_type=_OP["opType"], payload=_OP["payload"],
                          status="conflict")
        s.add(op)
        s.add(AdaptationSnapshot(
            batch_id=_BATCH, entity_type="scenario", entity_id=sid,
            before_json={"entries": {}}))
        await s.commit()
        op_id = op.id

    got = (await _faces(client, headers[subject], _BATCH, sid, op_id))[face]
    assert got == expected(face, target, subject), (face, target, subject)


@pytest.mark.parametrize("face", _FACES)
@pytest.mark.parametrize("subject,want", [
    ("ops_nonmember", (404, "not_found")),          # 非成员:项目不可见
    ("ops_reader", (403, "behavior_forbidden")),    # 项目用户:可见、不可写
    ("ops_writer", (409, None)),                    # 可写成员:过门
])
async def test_scenario_op_hung_on_carry_batch_gets_the_same_bound(
        client, face, subject, want):
    """载体是 carry 批(公共层,Admin+ 开)时,挂在它上面的场景 op 受同一个目标项目
    上界。矩阵用的是场景批;carry 批过完访问门走的是函数末尾的返回路径 —— 修
    1e-③ 时补丁漏了那里的返回值,这条路径上的上界整个没接上,由四个既有用例
    (平台 admin 把场景 op 挂在公共层 carry 批上、应用到别的项目)报的警。"""
    names = ("ops_nonmember", "ops_reader", "ops_writer", "ops_pad", "writer")
    headers = {name: await role_headers(client, f"sbc_{name}", role=SUBJECTS[name][0])
               for name in names}
    pid = await mk_normal_project("sbc-target", {
        f"sbc_{name}": SUBJECTS[name][1] for name in names
        if SUBJECTS[name][1] is not None})
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=headers["writer"], json=make_draft("sc-sbc"))
    assert r.status_code == 201, r.text
    sid = r.json()["meta"]["scenarioId"]
    r = await client.post("/api/adaptations/carry-batches",
                          headers=headers["ops_pad"], json={"service": "sbc"})
    assert r.status_code == 201, r.text
    batch_id = r.json()["batchId"]
    async with db_module.SessionLocal() as s:
        batch = await s.get(AdaptationBatch, batch_id)
        batch.status = "rolled_back"
        op = AdaptationOp(batch_id=batch_id, scenario_id=sid,
                          op_type=_OP["opType"], payload=_OP["payload"],
                          status="conflict")
        s.add(op)
        s.add(AdaptationSnapshot(
            batch_id=batch_id, entity_type="scenario", entity_id=sid,
            before_json={"entries": {}}))
        await s.commit()
        op_id = op.id

    got = (await _faces(client, headers[subject], batch_id, sid, op_id))[face]
    assert got == want, (face, subject)


async def test_project_admin_keeps_s3_answer_for_mismatched_op(client):
    """上界只对平台 admin 判:项目层 carry 批的项目管理员(非 Admin+)挂错了族的
    场景 op,仍是服务层 S3 闸的 403 capability_forbidden(ops.write),不被上界
    改成 404(目标在别人项目时)。"""
    pad = await role_headers(client, "sbx_pad", role="user")
    other = await role_headers(client, "sbx_other", role="user")
    own = await mk_normal_project("sbx-own", {"sbx_pad": "admin"})
    theirs = await mk_normal_project("sbx-theirs", {"sbx_other": "admin"})
    r = await client.post(f"/api/projects/{theirs}/scenarios", headers=other,
                          json=make_draft("sc-sbx"))
    assert r.status_code == 201, r.text
    r = await client.post("/api/adaptations/carry-batches", headers=pad,
                          json={"service": "sbx", "scope": "project",
                                "projectId": own})
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/api/adaptations/batches/{r.json()['batchId']}/ops", headers=pad,
        json={"scenarioId": "sc-sbx", **_OP})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["capability"] == "ops.write"


async def test_writable_member_admin_applies_and_rolls_back_as_before(client):
    """上界之内照旧:是项目可写成员的平台 admin 挂 op、应用、回滚一路通;
    值真落进场景(正向对照,免得上界把所有人一起挡了)。"""
    adm = await role_headers(client, "sb_ok_adm", role="admin")
    pid = await mk_normal_project("sb-ok", {"sb_ok_adm": "member"})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=adm,
                          json=make_draft("sc-sb-ok", vars_map={"amount": 1}))
    assert r.status_code == 201, r.text
    sid = r.json()["meta"]["scenarioId"]
    r = await client.post("/api/adaptations/carry-batches", headers=adm,
                          json={"service": "sb-ok"})
    assert r.status_code == 201, r.text
    batch_id = r.json()["batchId"]
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=adm, json={"scenarioId": sid, **_OP})
    assert r.status_code == 201, r.text
    op_id = r.json()["id"]
    r = await client.post(f"/api/adaptations/ops/{op_id}/apply", headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    r = await client.post(f"/api/adaptations/batches/{batch_id}/rollback",
                          headers=adm)
    assert r.status_code == 200, r.text


async def test_private_scenario_keeps_d5_answer_for_platform_admin(client):
    """私有场景不由批次代改(D5):非属主的平台 admin 挂 op 仍是 409 并通知属主,
    不被上界改成 404 —— 判序与回答都和切换前一样。"""
    from app.models.permission import Notification

    owner = await role_headers(client, "sb_d5_own", role="user")
    adm = await role_headers(client, "sb_d5_adm", role="admin")
    r = await client.post("/api/scenarios", headers=owner,
                          json=make_draft("sc-sb-d5"))
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/adaptations/carry-batches", headers=adm,
                          json={"service": "sb-d5"})
    batch_id = r.json()["batchId"]
    r = await client.post(f"/api/adaptations/batches/{batch_id}/ops",
                          headers=adm, json={"scenarioId": "sc-sb-d5",
                                             "opType": "renameField",
                                             "payload": {"from": "$.a", "to": "$.b"}})
    assert r.status_code == 409, r.text
    assert "private_scenario_owner_only" in r.text
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(select(User.id).where(
            User.username == "sb_d5_own"))).scalar_one()
        notes = (await s.execute(select(Notification).where(
            Notification.user_id == uid,
            Notification.type == "adaptation_pending"))).scalars().all()
    assert notes and notes[0].link == "/adaptations?scenario=sc-sb-d5"


async def test_rollback_touching_several_projects_needs_every_one(client):
    """回滚触到多个项目的场景时,须在每一个项目上都是可写成员:任一不满足整批
    拒,不部分还原。"""
    adm = await role_headers(client, "sb_rb_adm", role="admin")
    other = await role_headers(client, "sb_rb_pad", role="user")
    p_ok = await mk_normal_project("sb-rb-ok", {"sb_rb_adm": "member"})
    p_no = await mk_normal_project("sb-rb-no", {"sb_rb_pad": "admin"})
    sids = {}
    for pid, who in ((p_ok, adm), (p_no, other)):
        r = await client.post(f"/api/projects/{pid}/scenarios", headers=who,
                              json=make_draft(f"sc-sb-rb-{pid}"))
        assert r.status_code == 201, r.text
        sids[pid] = r.json()["meta"]["scenarioId"]
    async with db_module.SessionLocal() as s:
        s.add(AdaptationBatch(
            batch_id="sb-rb", kind="correction", endpoint_id="fin.ep",
            from_version="-", to_version="-", status="completed"))
        for pid, sid in sids.items():
            s.add(AdaptationSnapshot(
                batch_id="sb-rb", entity_type="scenario", entity_id=sid,
                before_json={"entries": {}}))
        await s.commit()
    r = await client.post("/api/adaptations/batches/sb-rb/rollback", headers=adm)
    assert (r.status_code, r.json()["detail"]["code"]) == (404, "not_found"), r.text
