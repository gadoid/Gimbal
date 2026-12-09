"""写点锁内重验:经统一门的写端点在运行时确实加了锁(按路由族逐步登记)。

静态守卫(``test_authz_write_lock_guard.py``)盯的是「代码里接了没有」;这里
盯「请求跑起来真的锁了、锁的是哪个项目、用的哪个键」:把
``gates.lock_project_write`` 换成一个记录器(仍调用真实现),对每个写端点
发一次过得了门的请求,断言记录里有 (项目 id, 键)。锁紧跟在门后,所以
请求体可以是「过门之后被端点自己的约束挡下」的探针,不必真写成行。
"""
from __future__ import annotations

import sys

import pytest
from app.authz import gates as G
from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.services import zone
from app.services.project_space import get_default_private_project
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError

from tests.helpers import (
    make_draft,
    mk_normal_project,
    mk_user_with_space,
    role_headers,
)
from tests.test_authz_1f_integration_templates import (
    _MNT,
    _project_with_template,
    _seed_public_tpl,
    _uid,
)
from tests.test_authz_s17_platform import _mk_public_tpl

_ADMIN = ProjectMember.ROLE_ADMIN
_MEMBER = ProjectMember.ROLE_MEMBER
_READER = ProjectMember.ROLE_USER


@pytest.fixture
def lock_log(monkeypatch) -> list:
    """记录每次锁内重验的 (项目 id, 键, 公共库另取的键);真实现照常调用。

    路由模块有的在模块级直接导入 ``lock_project_write``(名字在导入时就绑定
    了),只换 ``gates`` 模块上的属性记不到它们 —— 把绑定了同一个函数对象的
    模块一并换掉。"""
    real = G.lock_project_write
    log: list[tuple[int, str, str | None]] = []

    async def spy(db, subject, project, key, **kw):
        log.append((project.id, key, kw.get("public_key")))
        return await real(db, subject, project, key, **kw)

    importers = [mod for name, mod in list(sys.modules.items())
                 if name.startswith("app.") and mod is not G
                 and getattr(mod, "lock_project_write", None) is real]
    for mod in (G, *importers):
        monkeypatch.setattr(mod, "lock_project_write", spy)
    return log


# ── 创建门薄壳:显式指定项目的创建路径都经它 ─────────────────────────

async def test_creation_shell_holds_the_project_row_lock(client):
    """薄壳过门之后锁内重验:有资格的人拿到项目行,并且项目行被锁住;
    无资格的人停在门外(404),不留锁。"""
    uid = await mk_user_with_space("wl_shell")
    outsider = await mk_user_with_space("wl_shell_out")
    pid = await mk_normal_project("wl-shell", {"wl_shell": _MEMBER})
    a = db_module.SessionLocal()
    try:
        proj = await zone.ensure_can_create_in_project(a, uid, pid)
        assert proj.id == pid
        async with db_module.SessionLocal() as b:
            with pytest.raises(DBAPIError) as e:
                await b.execute(text(
                    "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                    {"pid": pid})
            assert getattr(e.value.orig, "sqlstate", None) == "55P03"
    finally:
        await a.close()
    async with db_module.SessionLocal() as db:
        with pytest.raises(zone.ProjectCreateDenied) as e:
            await zone.ensure_can_create_in_project(db, outsider, pid)
        assert (e.value.status, e.value.code) == (404, "not_found")
        async with db_module.SessionLocal() as b:        # 门外的拒绝不占锁
            await b.execute(text(
                "SELECT id FROM projects WHERE id = :pid FOR UPDATE NOWAIT"),
                {"pid": pid})


# ── project_scoped 的写端点 ─────────────────────────────────────────

#: (标签, 方法, 相对 /api/projects/{pid} 的路径, 请求体, 键, 公共库另取的键)
_SCOPED = [
    ("sc-create", "POST", "/scenarios", "draft", "content.create", None),
    ("sc-import", "POST", "/scenarios/import", {}, "content.create", None),
    ("sc-execute", "POST", "/scenarios/999993/execute", {}, "execute", None),
    ("su-create", "POST", "/suites", {"name": "wl-suite-x"}, "content.create", None),
    ("cy-defaults", "PUT", "/carry/defaults",
     {"defaults": {"/a.b": {"value": "g"}}}, "carry.write", None),
    ("cy-bindings", "PUT", "/carry/bindings/gridsvc",
     {"bindings": {"/a.b": {"value": "g"}}}, "carry.write", None),
    ("cy-instances", "PUT", "/carry/bindings/gridsys/instances/999993",
     {"bindings": {}}, "carry.write", None),
    ("it-create", "POST", "/integration-tasks",
     {"name": "wl", "scenarioId": "sc-wl-none"}, "integration.create", None),
    ("rd-create", "POST", "/report-definitions", {"name": "wl"}, "content.create",
     "public.govern"),
    ("rd-put", "PUT", "/report-definitions/999993", {}, "content.write", None),
    ("rd-delete", "DELETE", "/report-definitions/999993", None, "content.delete", None),
    ("xc-create", "POST", "/exec-configs", {"name": "wl-xc"},
     "exec_config.manage", None),
    # 第四步:令牌 / 凭证 / 账户组合。按 id 寻址的写面用不存在的行做探针 ——
    # 门与锁在取行之前,锁之后才 404
    ("tk-create", "POST", "/tokens", {"name": "wl-tok"}, "token.manage", None),
    ("tk-renew", "POST", "/tokens/999993/renew", {"ttlDays": 30},
     "token.manage", None),
    ("tk-regenerate", "POST", "/tokens/999993/regenerate", None,
     "token.manage", None),
    ("tk-scope", "PUT", "/tokens/999993/scope", {}, "token.manage", None),
    ("tk-callback", "PUT", "/tokens/999993/callback", {}, "token.manage", None),
    ("tk-rotate", "POST", "/tokens/999993/callback-secret/rotate", None,
     "token.manage", None),
    ("tk-revoke", "DELETE", "/tokens/999993", None, "token.revoke", None),
    ("tk-rebind", "PUT", "/tokens/999993/holder", {"userId": 1},
     "token.manage", None),
    ("cred-create", "POST", "/credentials",
     {"system": "wl", "envId": 999993, "username": "wl", "password": "wl-pass"},
     "credential.manage", None),
    ("cred-default", "POST", "/credentials/999993/default", None,
     "credential.manage", None),
    ("cred-patch", "PATCH", "/credentials/999993", {}, "credential.manage", None),
    ("cred-delete", "DELETE", "/credentials/999993", None,
     "credential.manage", None),
    ("ac-patch", "PATCH", "/account-combos/999993", {"description": "wl"},
     "content.write", None),
    ("ac-default", "POST", "/account-combos/999993/set-default", None,
     "content.write", None),
    ("ac-delete", "DELETE", "/account-combos/999993", None, "content.delete",
     None),
    # 第五步:加入申请(发起;不存在的来源场景做探针,过门后 404)
    ("pm-create", "POST", "/promotions",
     {"kind": "scenario", "sourceId": "sc-wl-none"}, "promotion.request", None),
]


@pytest.mark.parametrize("tag,method,path,body,key,public_key", _SCOPED,
                         ids=[row[0] for row in _SCOPED])
async def test_scoped_write_endpoints_lock_their_project(
        client, lock_log, tag, method, path, body, key, public_key):
    """每个写端点过门之后都锁本项目、用自己的键(探针在锁之后才被挡下)。"""
    who = f"wl_{tag.replace('-', '_')}"
    headers = await role_headers(client, who)          # 先建用户,再建项目(成员行要用户 id)
    pid = await mk_normal_project(f"wl-{tag}", {who: _ADMIN})
    if body == "draft":
        body = make_draft(f"sc-wl-{tag}")

    r = await client.request(method, f"/api/projects/{pid}{path}",
                             headers=headers, json=body)

    assert r.status_code < 500, r.text
    assert (pid, key, public_key) in lock_log, (r.status_code, r.text, lock_log)
    assert {entry[0] for entry in lock_log} == {pid}      # 只锁本项目


@pytest.mark.parametrize("who,role,code", [
    ("member", _MEMBER, "content.create"),       # 目标上的可写成员:复制成功
    ("reader", _READER, None),                   # 目标上的只读成员:停在创建门
])
async def test_copy_locks_the_target_project_only_when_qualified(
        client, lock_log, who, role, code):
    """复制的写落在目标项目:锁的是目标(不是路径上的来源项目);目标上没有
    资格的人停在创建门,不留锁。"""
    maker = await role_headers(client, "wl_copy_maker")
    requester = f"wl_copy_{who}"
    headers = await role_headers(client, requester)
    pid = await mk_normal_project(f"wl-copy-src-{who}", {
        "wl_copy_maker": _ADMIN, requester: _MEMBER})     # 请求者看得见来源
    sid = f"sc-wl-copy-{who}"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=maker,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    target = await mk_normal_project(f"wl-copy-dst-{who}", {requester: role})
    lock_log.clear()                                    # 建来源场景的锁不算

    r = await client.post(f"/api/projects/{pid}/scenarios/{sid}/copy",
                          headers=headers, json={"targetProjectId": target})

    if code:
        assert r.status_code == 201, r.text
        assert (target, "content.create", None) in lock_log
    else:
        assert r.status_code == 403, r.text
        assert lock_log == []
    assert all(entry[0] != pid for entry in lock_log)    # 来源只读,不锁


#: (标签, 方法, 相对 /exec-configs/{xc} 的路径, 请求体)—— 按行寻址的四个面
_XC_ROWS = [
    ("patch", "PATCH", "", {"expectedRevision": 0}),
    ("default", "POST", "/default", None),
    ("copy", "POST", "/copy", {"name": "wl-xc-copy"}),
    ("delete", "DELETE", "", None),
]


@pytest.mark.parametrize("tag,method,suffix,body", _XC_ROWS,
                         ids=[row[0] for row in _XC_ROWS])
async def test_exec_config_row_writes_lock_their_project(
        client, lock_log, tag, method, suffix, body):
    """执行配置按行寻址的写面(项目变体):薄路由先过读门核对行归属,写门与
    锁在写核心里(行是项目行才过门)。先造一行,探针落在锁之后。"""
    who = f"wl_xc_{tag}"
    headers = await role_headers(client, who)
    pid = await mk_normal_project(f"wl-xc-{tag}", {who: _ADMIN})
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=headers,
                          json={"name": f"wl-xc-{tag}"})
    assert r.status_code == 201, r.text
    lock_log.clear()                                # 新建那一次锁不算

    r = await client.request(
        method, f"/api/projects/{pid}/exec-configs/{r.json()['id']}{suffix}",
        headers=headers, json=body)

    assert r.status_code < 500, r.text
    assert (pid, "exec_config.manage", None) in lock_log, (r.status_code, r.text,
                                                           lock_log)


async def _seed_pending_token(pid: int, principal_name: str,
                              pending_uid: int) -> int:
    """在项目里造一枚项目令牌:负责人 = principal_name,待接任 = pending_uid。"""
    from datetime import UTC, datetime, timedelta

    from app.models.access_token import AccessToken
    from app.services import access_token as at

    plain = at.generate_plaintext()
    async with db_module.SessionLocal() as db:
        tok = AccessToken(
            principal_id=await _uid(principal_name), kind=at.PROJECT_KIND,
            project_id=pid, name="wl-pending",
            token_hash=at.sha256_hex(plain), token_hint=at.token_hint_of(plain),
            expires_at=datetime.now(UTC) + timedelta(days=30),
            holder_pending_id=pending_uid)
        db.add(tok)
        await db.commit()
        return tok.id


@pytest.mark.parametrize("face,key", [
    ("accept", "token.hold"),               # 接任:现任项目管理员(扩张)
    ("decline", "token.holder.decline"),    # 拒绝:待接任本人即可(收缩)
])
async def test_pending_holder_faces_lock_their_project(client, lock_log, face, key):
    """待接任的两个面:行事实(待接任本人)先于门;过门之后锁内重验。"""
    await role_headers(client, "wl_hold_principal")              # 造数的负责人
    holder = await role_headers(client, f"wl_hold_{face}")       # 接任人:项目管理员
    pid = await mk_normal_project(f"wl-hold-{face}", {f"wl_hold_{face}": _ADMIN})
    tid = await _seed_pending_token(pid, "wl_hold_principal",
                                    await _uid(f"wl_hold_{face}"))
    lock_log.clear()

    r = await client.post(f"/api/projects/{pid}/tokens/{tid}/holder/{face}",
                          headers=holder)

    assert r.status_code == 200, r.text
    assert (pid, key, None) in lock_log, (r.status_code, r.text, lock_log)


async def test_credential_probe_does_not_lock(client, lock_log):
    """拨测是纯读(用项目凭据探实例登录口,不落库):过管理位的门,不上锁。"""
    headers = await role_headers(client, "wl_cred_probe")
    pid = await mk_normal_project("wl-cred-probe", {"wl_cred_probe": _ADMIN})

    r = await client.post(f"/api/projects/{pid}/credentials/999993/test",
                          headers=headers)

    assert r.status_code == 404, r.text                     # 探针:不存在的凭证
    assert lock_log == []


# ── 加入申请与适配批(写点锁内重验第五步)─────────────────────────────

#: 适配中心挂 op 的请求体
_CARRY_BODY = {"opType": "addCarryBinding", "payload": {"path": "$.a", "value": "g"}}
#: (标签, 方法, 相对 /api/adaptations 的路径)
_CARRY_FACES = [
    ("create-op", "POST", "/batches/{cb}/ops"),
    ("rollback", "POST", "/batches/{cb}/rollback"),
    ("apply", "POST", "/ops/{op}/apply"),
    ("skip", "POST", "/ops/{op}/skip"),
    ("patch-op", "PATCH", "/ops/{op}"),
]


async def _drop_batch(batch_id: str) -> None:
    """用完即删:op、快照、批次行(别的用例数批次的清单,不能给它添行)。"""
    from app.models.adaptation_batch import AdaptationBatch
    from app.models.adaptation_op import AdaptationOp
    from app.models.adaptation_snapshot import AdaptationSnapshot

    async with db_module.SessionLocal() as db:
        await db.execute(delete(AdaptationOp).where(
            AdaptationOp.batch_id == batch_id))
        await db.execute(delete(AdaptationSnapshot).where(
            AdaptationSnapshot.batch_id == batch_id))
        await db.execute(delete(AdaptationBatch).where(
            AdaptationBatch.batch_id == batch_id))
        await db.commit()


async def _seed_carry_batch(pid: int, operator: str) -> str:
    """在项目层造一个 carry 批:状态 rolled_back,带一条 conflict 的 op —— 过门
    之后每个写面都停在状态机,不写任何行。"""
    from uuid import uuid4

    from app.models.adaptation_batch import AdaptationBatch
    from app.models.adaptation_op import AdaptationOp

    batch_id = f"wlb-{uuid4().hex[:12]}"
    async with db_module.SessionLocal() as db:
        db.add(AdaptationBatch(
            batch_id=batch_id, kind="carry", carry_scope="project",
            carry_scope_id=pid, endpoint_id="carry:wl", from_version="-",
            to_version="-", status="rolled_back",
            operator_id=await _uid(operator), operator_name="wl"))
        db.add(AdaptationOp(batch_id=batch_id, op_type="addCarryBinding",
                            payload={"path": "$.a", "value": "wl"},
                            status="conflict"))
        await db.commit()
        return batch_id


@pytest.mark.parametrize("face,status,key,body", [
    ("approve", "pending", "promotion.approve", {"decisions": []}),   # 空裁决:422
    ("reject", "approved", "promotion.reject", {"reason": "wl"}),     # 非待裁决:409
])
async def test_promotion_decisions_lock_their_project(
        client, lock_log, face, status, key, body):
    """裁决面:批准与驳回各用自己的键(扩张档 / 收缩档),都在过门之后锁内
    重验;探针落在锁之后。驳回用一条非待裁决的申请 —— 真驳回会写审计与
    通知,别的用例在数。"""
    from app.models.project_promotion import ProjectPromotion

    await role_headers(client, "wl_pm_applicant")             # 申请人:不在被测身份里
    who = f"wl_pm_{face}"
    headers = await role_headers(client, who)
    pid = await mk_normal_project(f"wl-pm-{face}", {who: _ADMIN})
    async with db_module.SessionLocal() as db:
        row = ProjectPromotion(
            project_id=pid, kind="scenario", source_id=f"sc-wl-pm-{pid}",
            applicant_id=await _uid("wl_pm_applicant"), status=status,
            conflicts=[{"service": "wl", "path": "$.a",
                        "sourceValue": "s", "projectValue": "p"}])
        db.add(row)
        await db.commit()
        pmid = row.id
    lock_log.clear()

    r = await client.post(f"/api/project-promotions/{pmid}/{face}",
                          headers=headers, json=body)

    assert r.status_code in (409, 422), r.text
    assert (pid, key, None) in lock_log, (r.status_code, r.text, lock_log)
    async with db_module.SessionLocal() as db:                # 用完即删
        await db.execute(delete(ProjectPromotion).where(ProjectPromotion.id == pmid))
        await db.commit()


@pytest.mark.parametrize("face,method,suffix", _CARRY_FACES,
                         ids=[row[0] for row in _CARRY_FACES])
async def test_carry_batch_writes_lock_their_scope_project(
        client, lock_log, face, method, suffix):
    """carry 批的写面(运维面,按批 / op 的 id 寻址):门与锁落在批的作用域
    项目上;探针停在锁之后的状态机。"""
    from app.models.adaptation_op import AdaptationOp

    await role_headers(client, "wl_cb_operator")             # 开批人:不在被测身份里
    who = f"wl_cb_{face.replace('-', '_')}"
    headers = await role_headers(client, who)
    pid = await mk_normal_project(f"wl-cb-{face}", {who: _ADMIN})
    batch_id = await _seed_carry_batch(pid, "wl_cb_operator")
    async with db_module.SessionLocal() as db:
        op_id = (await db.execute(select(AdaptationOp.id).where(
            AdaptationOp.batch_id == batch_id))).scalar_one()
    lock_log.clear()

    body = (_CARRY_BODY if face == "create-op"
            else {"payload": {}} if face == "patch-op" else None)
    r = await client.request(
        method, f"/api/adaptations{suffix.format(cb=batch_id, op=op_id)}",
        headers=headers, json=body)

    assert r.status_code == 409, r.text
    assert (pid, "carry.batch.manage", None) in lock_log, (r.status_code, r.text,
                                                           lock_log)
    await _drop_batch(batch_id)


async def test_opening_a_project_carry_batch_locks_the_project(client, lock_log):
    """开项目层 carry 批:过门之后锁内重验;批真的建出来,用完即删。"""
    headers = await role_headers(client, "wl_cb_opening")
    pid = await mk_normal_project("wl-cb-opening", {"wl_cb_opening": _ADMIN})

    r = await client.post("/api/adaptations/carry-batches", headers=headers,
                          json={"service": "wl-cb-opening", "scope": "project",
                                "projectId": pid})

    assert r.status_code == 201, r.text
    assert (pid, "carry.batch.manage", None) in lock_log, (r.status_code, r.text,
                                                           lock_log)
    await _drop_batch(r.json()["batchId"])


async def test_reading_a_carry_batch_does_not_lock(client, lock_log):
    """读批是读面:过资格门,不上锁。"""
    await role_headers(client, "wl_cb_reader_op")
    reader = await role_headers(client, "wl_cb_reader")
    pid = await mk_normal_project("wl-cb-read", {"wl_cb_reader": _ADMIN})
    batch_id = await _seed_carry_batch(pid, "wl_cb_reader_op")
    lock_log.clear()

    r = await client.get(f"/api/adaptations/batches/{batch_id}", headers=reader)

    assert r.status_code == 200, r.text
    assert lock_log == []
    await _drop_batch(batch_id)


async def _seed_mismatched_scenario_op(
        pid: int, operator: str, scenario_id: str) -> tuple[str, int]:
    """在项目层 carry 批上造一条错挂的场景 op(状态 conflict):应用停在状态机,
    不写任何行;门与锁落在这条 op 触到的目标项目与批所在项目上。"""
    from uuid import uuid4

    from app.models.adaptation_batch import AdaptationBatch
    from app.models.adaptation_op import AdaptationOp

    batch_id = f"wlb-{uuid4().hex[:12]}"
    async with db_module.SessionLocal() as db:
        db.add(AdaptationBatch(
            batch_id=batch_id, kind="carry", carry_scope="project",
            carry_scope_id=pid, endpoint_id="carry:wl", from_version="-",
            to_version="-", status="rolled_back",
            operator_id=await _uid(operator), operator_name="wl"))
        op = AdaptationOp(batch_id=batch_id, op_type="renameVar",
                          scenario_id=scenario_id,
                          payload={"path": "$.a", "value": "wl"},
                          status="conflict")
        db.add(op)
        await db.flush()
        op_id = op.id
        await db.commit()
        return batch_id, op_id


@pytest.mark.parametrize("where", ["lower", "higher"])
async def test_carry_batch_locks_scope_and_targets_in_id_order(
        client, lock_log, where):
    """取锁次序:批所在项目与目标项目一起按 id 升序取。场景 op 错挂在 carry 批
    上时,这次写同时落在批所在项目与 op 触到的目标项目上 —— 目标项目的 id 比
    批所在项目小就先锁它,大就后锁它。先锁批所在项目、再锁目标项目的话,两个
    批互相把对方的项目当目标时,两笔并发会各持其一等对方。探针是一条 conflict
    的错挂 op:应用停在状态机,不写任何行。"""
    who = f"wl_lo_{where}"
    headers = await role_headers(client, who, role="admin")    # 走得到错挂的 op
    ids = {}
    for name in ("wl-lo-first", "wl-lo-scope", "wl-lo-last"):   # 依次建:id 递增
        ids[name] = await mk_normal_project(name, {who: _ADMIN})
    scope = ids["wl-lo-scope"]
    target = ids["wl-lo-first" if where == "lower" else "wl-lo-last"]
    sid = f"sc-wl-lo-{where}"
    r = await client.post(f"/api/projects/{target}/scenarios", headers=headers,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    batch_id, op_id = await _seed_mismatched_scenario_op(scope, who, sid)
    lock_log.clear()                                 # 建场景的锁不算

    r = await client.post(f"/api/adaptations/ops/{op_id}/apply", headers=headers)

    assert r.status_code == 409, r.text
    scope_lock = (scope, "carry.batch.manage", None)
    target_lock = (target, "content.write", None)
    want = ([target_lock, scope_lock] if where == "lower"
            else [scope_lock, target_lock])
    assert lock_log == want, (r.status_code, r.text, lock_log)
    await _drop_batch(batch_id)


# ── 集成模板的写端点(写点锁内重验第三步)─────────────────────────────

_CONFIRM = {"triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "targetSystem": "", "outputMapping": {}, "stateMapping": {},
            "credentialSource": "personal", "schemeChoice": "default",
            "schemeId": None}
#: 只对公共模板成立的面(操作者用平台 admin,公共库里没有成员角色)
_PUBLIC_FACES = ("platformize", "transfer", "unsubscribe_public")

#: (标签, 方法, 相对 /api/integration/tasks/{tid} 的路径, 请求体, 键)
_TEMPLATE = [
    ("patch", "PATCH", "", {"triggerCron": "grid"}, "integration.manage"),
    ("unbind", "PATCH", "", {"tokenId": None}, "integration.unbind"),
    ("delete", "DELETE", "", None, "integration.manage"),
    ("platformize", "POST", "/platformize", None, "public.govern"),
    ("transfer", "POST", "/transfer", {"toUserId": 0}, "content.transfer"),
    ("run", "POST", "/run", None, "integration.subscribe"),
    ("subscribe", "POST", "/subscribe",
     {"confirmation": _CONFIRM, "expectedFingerprint": "wl"},
     "integration.subscribe"),
    ("unsubscribe", "DELETE", "/subscription", None,
     "integration.subscription.manage"),
    # 公共库上退订是行级(表 C 那一格 = row):与自暂停同门同锁,锁在公共库上
    ("unsubscribe_public", "DELETE", "/subscription", None,
     "integration.subscription.manage"),
    ("pause", "POST", "/subscription/pause", None,
     "integration.subscription.manage"),
    ("resume", "POST", "/subscription/resume", None, "integration.subscribe"),
]


async def _public_pid() -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(Project.id).where(
            Project.kind == Project.KIND_PUBLIC))).scalar_one()


@pytest.mark.parametrize("tag,method,path,body,key", _TEMPLATE,
                         ids=[row[0] for row in _TEMPLATE])
async def test_template_write_endpoints_lock_their_project(
        client, lock_log, tag, method, path, body, key):
    """集成模板的写端点过门之后锁模板所在的项目、用自己的键;「只解绑令牌」
    用收缩档的键(锁内重验的生命周期也按它的档判)。探针在锁之后才被挡下
    (或真做成)。

    操作者用非属主的项目管理员:属主在建模板时被播了一条确认订阅,「立即
    执行」会真的跑起来;非属主停在「尚未订阅」,同样在锁之后。"""
    if tag in _PUBLIC_FACES:
        await role_headers(client, _MNT)             # 造数的维护者
        ops = await role_headers(client, f"wl_tp_{tag}", role="admin")
        tid = await _seed_public_tpl(platform=False)
        pid, headers = await _public_pid(), ops
    else:
        pid, heads, tid = await _project_with_template(
            client, f"wl-tp-{tag}", owner="writer")
        headers = heads["pad"]
    lock_log.clear()                                # 建模板那一次锁不算

    r = await client.request(method, f"/api/integration/tasks/{tid}{path}",
                             headers=headers, json=body)

    assert r.status_code < 500, r.text
    assert (pid, key, None) in lock_log, (r.status_code, r.text, lock_log)


@pytest.mark.parametrize("face,method,suffix,body", [
    ("detail", "GET", "", None),
    ("summary", "GET", "/subscription-summary", None),
    ("preview", "POST", "/subscription/preview", _CONFIRM),
])
async def test_template_read_faces_do_not_lock(client, lock_log, face, method,
                                               suffix, body):
    """读面(详情 / 订阅摘要 / 预览)不加锁:锁只跟写端点走。"""
    pid, heads, tid = await _project_with_template(
        client, f"wl-rd-{face}", owner="writer")
    path = (f"/api/projects/{pid}/integration-tasks/{tid}" if face == "detail"
            else f"/api/integration/tasks/{tid}{suffix}")
    lock_log.clear()                                # 建模板那一次锁不算

    r = await client.request(method, path, headers=heads["writer"], json=body)

    assert r.status_code in (200, 404), r.text          # 摘要 / 预览停在场景缺失
    assert lock_log == []


async def test_fork_locks_the_destination_before_the_copy_and_before_the_template(
        client, lock_log):
    """fork 的写落在目标项目:复制之前锁一次;复制场景在末尾提交一次(提交即
    释放锁),建模板之前再锁一次。缺省目标是本人的默认私有空间(不过门),也锁。"""
    owner = await role_headers(client, "wl_fork_owner")
    tid = await _mk_public_tpl(client, owner, "sc-wl-fork", "wl-fork-tpl")
    user = await role_headers(client, "wl_fork_user")
    lock_log.clear()                                # 建公共模板那一次锁不算

    r = await client.post(f"/api/integration/tasks/{tid}/fork",
                          headers=user, json={})

    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as db:
        space = await get_default_private_project(db, await _uid("wl_fork_user"))
    assert lock_log.count((space.id, "integration.create", None)) == 2, lock_log


# ── 场景集深拷贝:建副本前锁一次,每个成员复制完、下一行写之前再验一次 ─────
# 这里数的是锁内重验被调用了几次(协议的形状)。「复制中途没有提交、失败
# 整体回滚」与「另一会话真的在复制进行中归档 / 降级时,数据状态如何」
# 按数据状态断言,在 tests/test_suite_fork_transaction.py。

async def test_suite_fork_locks_destination_initially_and_after_each_member_copy(
        client, lock_log):
    """POST /suites/{id}/fork 写全部落在目标项目:建副本前锁一次;每个成员
    场景复制完、插 SuiteMember 之前再验一次(单事务,锁持有到末尾的提交;
    这一验读的是锁内的角色与状态)。显式目标另加入口创建门里的那一次锁;
    缺省目标(本人默认私有空间)不过创建门,靠 deep_copy_suite 的初始锁 +
    每成员后的重验。"""
    owner = await role_headers(client, "wl_sf_owner")
    dest_pid = await mk_normal_project("wl-sf-dest", {"wl_sf_owner": _MEMBER})
    for sid in ("sc-wl-sf-1", "sc-wl-sf-2"):
        r = await client.post("/api/scenarios", headers=owner, json=make_draft(sid))
        assert r.status_code == 201, r.text
    r = await client.post("/api/suites", headers=owner,
                          json={"name": "wl-sf-src", "description": ""})
    assert r.status_code == 201, r.text
    suite_id = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{suite_id}/members", headers=owner,
                          json={"scenarioIds": ["sc-wl-sf-1", "sc-wl-sf-2"]})
    assert r.status_code == 200, r.text

    # 1) 显式指定目标项目:创建门 1 + deep_copy_suite 初始 1 + 2 个成员各 1 = 4
    lock_log.clear()
    r = await client.post(f"/api/suites/{suite_id}/fork", headers=owner,
                          json={"targetProjectId": dest_pid})
    assert r.status_code == 201, r.text
    assert lock_log.count((dest_pid, "content.create", None)) == 4, lock_log

    # 2) 缺省目标(默认私有空间):初始 1 + 2 个成员各 1 = 3
    lock_log.clear()
    r = await client.post(f"/api/suites/{suite_id}/fork", headers=owner, json={})
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as db:
        space = await get_default_private_project(db, await _uid("wl_sf_owner"))
    assert lock_log.count((space.id, "content.create", None)) == 3, lock_log
