"""适配中心路由(spec §5/§7 P3+P4 裁定):admin-only,唯 ``GET /batches?scope=mine``
member 可访问(C13 owner 知情视图)。

A-6 清理(2026-10-12):catalog/diff、impact、impact-bulk、
impact-summary、refs-drift 五个 working 全局目录口径的读面已删除
(影响提示由版本提示/生效修订口径承接);引用索引健康检查仅存
C10 unindexed-steps。

批次生命周期端点(batches / ops / apply / rollback)在本文件。

分权(授权体系切片 1e):Carry 批的开批与访问门读表 C ``carry.batch.manage``
(app/authz/gates.py —— 私有空间 = 属主,普通项目 = 项目管理员,公共层 =
Admin+;写受生命周期闸,归档起 409)。平台 admin 对批次只读可见、写不旁路。
批次列表 / 缺索引步骤清单仍是 ops.write 的平台运维面(方案 2.1)。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import (
    lock_project_write,
    require_project,
    require_project_write,
    require_qualified,
)
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.adaptation_op import AdaptationOp
from ..schemas.adaptations import (
    BatchDetail,
    BatchListOut,
    BatchOut,
    CarryBatchIn,
    OpCreateIn,
    OpOut,
    OpPatchIn,
    RollbackReport,
    UnindexedStepOut,
)
from ..services import adaptation_service, carry_store
from ..services.endpoint_ref_index import unindexed_steps as collect_unindexed
from ..services.plate_client import PlateUnavailableError
from ._error_mapping import _plate_502, key_error_404, value_error_http

router = APIRouter(prefix="/adaptations", tags=["adaptations"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _carry_frozen(project_status: str) -> HTTPException:
    """Carry 批写面的 409(A3:写批就是写那一层的 carry,与 Carry 项目层写同码
    同话)。删除流程中的封闭由统一门给码,不看这个覆盖。"""
    return HTTPException(409, detail={
        "code": "project_not_active",
        "message": f"项目状态为 {project_status},归档起禁止 carry 写入(§13.1)"})


def _batch_not_found(batch_id: str | None) -> HTTPException:
    return HTTPException(404, detail={
        "code": "not_found", "message": f"batch not found: {batch_id}"})


async def _batch_scope(
    db, user, batch_id: str | None, *, write: bool,
) -> tuple[bool, bool, int | None]:
    """批次访问的前置判定(不含门调用;读 / 写两个门共用)。返回(是不是平台
    Admin+, 要不要过项目门, 批的作用域项目 id)—— 该拒的在这里就拒,用不到
    项目门的直接放行。"""
    from ..core.deps import capability_error
    from ..models.adaptation_batch import AdaptationBatch
    from ._ownership import has_capability

    batch = await db.get(AdaptationBatch, batch_id) if batch_id else None
    is_ops = has_capability(user, "ops.write")
    if batch is None or batch.kind != "carry":
        if not is_ops:
            raise capability_error("ops.write")
        return is_ops, False, None
    if batch.carry_scope == "user":
        if batch.carry_scope_id == user.id or (is_ops and not write):
            return is_ops, False, None
        if is_ops:
            raise _batch_not_found(batch_id)      # 写个人层:不旁路,与不存在同形
        raise capability_error("ops.write")
    if is_ops and not write:
        return is_ops, False, None                # 批次对平台 admin 保持可见
    return is_ops, True, await adaptation_service.carry_scope_project_id(db, batch)


def _rethrow_unless_invisible(e: HTTPException, is_ops: bool) -> None:
    """门的可见性 404 对非 Admin+ 换成能力门 403 —— 与不存在的批同形(门在
    取数之前,不借批 / op 的 id 探测项目的存在性);其余照常抛。"""
    from ..core.deps import capability_error

    if e.status_code == 404 and not is_ops:
        raise capability_error("ops.write") from None
    raise e


async def _require_batch_read(db, user, batch_id: str | None) -> bool:
    """批次访问门(读;授权体系切片 1e:Carry 批读表 C ``carry.batch.manage``)。

    * carry 批按**批的作用域项目**判:私有空间 = 属主,普通项目 = 项目管理员,
      公共层 = Admin+。读 = 资格(不看生命周期:读归档项目的批次不 409)。
    * 个人层批(层已退役,只剩存量行):本人;Admin+ 读得到(与私有空间同口径)。
    * 批次与漂移对平台 admin 保持可见:Admin+ 的读不设限。
    * 其余(场景批、不存在的 id、对 carry 批无资格的非 Admin+):403
      ``capability_forbidden(ops.write)`` —— 运维面的既有契约,门在取数之前:
      普通用户对不存在的 id 也先 403,不借批 / op 的 id 探测项目与批次的存在性;
      Admin+ 过门后才是 404。

    返回主体是不是平台 Admin+。写端点走 :func:`_require_batch_write` ——
    读 / 写各走各的函数,不在一个函数里按形参分叉:写点锁内重验的静态守卫
    按路径看每个写端点的出口,分不清调用点的实参。"""
    is_ops, gate, scope_pid = await _batch_scope(db, user, batch_id, write=False)
    if not gate:
        return is_ops
    try:
        await require_qualified(db, user, scope_pid, "carry.batch.manage")
    except HTTPException as e:
        _rethrow_unless_invisible(e, is_ops)
    return is_ops


async def _target_project(db, pid: int):
    """目标项目的行;私有空间不由批次代改、项目已不在,都是 None。"""
    from ..models.project import Project

    proj = await db.get(Project, pid)
    return None if proj is None or proj.kind == Project.KIND_PRIVATE else proj


async def _lock_target(db, user, pid: int) -> None:
    """目标项目的锁(锁内重验权限与生命周期;可见性那一步在门里)。"""
    proj = await _target_project(db, pid)
    if proj is not None:
        await lock_project_write(db, user, proj, "content.write", row_ok=True)


async def _gate_target(db, user, pid: int) -> None:
    """目标项目的门(可见性 → 容器约束 → 能力 → 权限 → 生命周期)。"""
    proj = await _target_project(db, pid)
    if proj is not None:
        await require_project(db, user, pid, "content.write", row_ok=True)


async def _require_batch_write(db, user, batch_id: str | None, *,
                               targets=None) -> bool:
    """批次访问门(写;写点锁内重验):资格 + 生命周期(扩张档,归档 / 删除态
    409),过门之后立刻锁内重验。平台 admin 写不旁路 —— 写批就是写那一层的
    carry(D1 / 方案 F.1):不是属主、不是项目管理员的 Admin+ 与其余人同,项目
    不可见 404;个人层批 Admin+ 写不得(与不存在同形)。读的口径见
    :func:`_require_batch_read`。

    ``targets``:异步可调用,给出这次写触到的目标项目 id(场景 / 数据集 op 的
    目标项目上界,切片 1e-③,口径见 :func:`_require_targets_writable`)。只有
    平台 admin 走得到错挂的场景 op,所以只对 Admin+ 求值。

    取锁次序:有批所在项目的批,目标项目的锁与批所在项目的锁**一起按 id
    升序取** —— 先锁批所在项目、再锁目标项目的话,两个批互相把对方的项目当
    目标时,两笔并发会各持其一等对方。没有项目门的批(场景批 / 个人层批)
    只判目标项目上界。

    返回主体是不是平台 Admin+。"""
    from ..models.project import Project

    is_ops, gate, scope_pid = await _batch_scope(db, user, batch_id, write=True)
    target_ids = sorted(set(await targets())) if is_ops and targets else []
    if not gate:
        if target_ids:
            await _require_targets_writable(db, user, target_ids)
        return is_ops
    try:
        if scope_pid is None:
            raise _batch_not_found(batch_id)
        await require_project(db, user, scope_pid, "carry.batch.manage",
                              frozen_as=_carry_frozen)
    except HTTPException as e:
        _rethrow_unless_invisible(e, is_ops)
    for pid in (p for p in target_ids if p < scope_pid):    # 比批所在项目小的先锁
        await _lock_target(db, user, pid)
    await lock_project_write(
        db, user, await db.get(Project, scope_pid), "carry.batch.manage",
        frozen_as=_carry_frozen)
    for pid in (p for p in target_ids if p > scope_pid):
        await _lock_target(db, user, pid)
    for pid in target_ids:                                  # 目标项目的门(锁已在手)
        await _gate_target(db, user, pid)
    return is_ops


async def _require_targets_writable(db, user, project_ids) -> None:
    """场景 / 数据集 op 的目标项目上界(授权体系切片 1e-③,方案 §十 / 附 A):
    适配的 apply 与回滚要求是目标项目的可写成员 —— 表 C ``content.write``。

    * 普通项目:可写角色。非成员 404、项目用户 403、归档 / 删除态 409,由
      统一门按固定顺序回。
    * 公共库:那一格是行级管辖(``row_ok``),批次的运维面本就由 ops.write
      把门,这里不另判行级。
    * 私有空间:不由批次代改 —— 挂 op 由服务层的 D5 闸回 409 并通知属主,
      这里跳过,免得把那条回答改成 404。

    没有批所在项目要排次序的批(场景批 / 个人层批)在这里判:按 id 升序,每个
    目标项目先过门、再上锁。有批所在项目的批由 :func:`_require_batch_write`
    把目标项目的锁与批所在项目一起按 id 升序取,门还是 :func:`_gate_target`
    这一个。只对平台 admin 判:非 Admin+ 能过批次访问门的只有项目层 carry 批
    的项目管理员,他们挂错了族的场景 op 由服务层的 S3 闸回 403
    capability_forbidden,回答保持不变。五个写面(挂 op / 应用 / 跳过 / 改
    payload / 回滚)同门:挂上去的 op,别人一键应用就写进去了。"""
    for pid in sorted(set(project_ids)):
        await _gate_target(db, user, pid)
        await _lock_target(db, user, pid)


async def _require_op_access(
    db, user, op_id: int,
) -> None:
    """op 级端点的门(写):op → 所属批次 → ``_require_batch_write``;另判 op
    触到的场景所属项目的上界。op 级端点全是写(应用 / 跳过 / 改 payload)。
    op 不存在时非 Admin+ 仍按能力门 403(不泄露存在性),Admin+ 由取数路径
    404。"""
    op = (await db.execute(
        select(AdaptationOp).where(AdaptationOp.id == op_id)
    )).scalar_one_or_none()

    async def _targets() -> list[int]:
        if op is None:
            return []
        return await adaptation_service.op_target_project_ids(
            db, op_type=op.op_type, scenario_id=op.scenario_id)

    await _require_batch_write(
        db, user, op.batch_id if op is not None else None, targets=_targets)


@router.get("/unindexed-steps", response_model=list[UnindexedStepOut])
async def unindexed_steps(user: CurrentUser, db: DbSession) -> list[UnindexedStepOut]:
    """C10:缺 endpoint_id 的步骤清单(只读警示,不产生任何写)。

    Admin+ 能力门(ops.write,模块 admin-only
    约定同款,门在取数前)—— 此前 CurrentUser 裸门 + unindexed_steps
    全表扫无属主过滤,任何登录用户可枚举他人私有场景 id/步骤索引,
    违反「404 不泄露存在性」教义(模块 docstring 自称 admin-only,
    端点却无门)。"""
    from ..core.deps import capability_error
    from ._ownership import has_capability

    if not has_capability(user, "ops.write"):
        raise capability_error("ops.write")
    return [
        UnindexedStepOut.model_validate({
            "scenarioId": i["scenario_id"],
            "stepIndex": i["step_index"],
            "reason": i["reason"],
        })
        for i in await collect_unindexed(db)
    ]


@router.post("/carry-batches", response_model=BatchDetail, status_code=201)
async def open_carry_batch(
    user: CurrentUser, body: CarryBatchIn, db: DbSession,
) -> BatchDetail:
    """开 carry 值表批(漂移面板入口,spec §7);ops 经既有
    POST /batches/{id}/ops,apply/rollback 走既有逐条/整批端点。

    门 = 表 C ``carry.batch.manage``(授权体系切片 1e,与批次的访问门同一个
    键):``scope`` / ``projectId`` 选值表作用域 —— 缺省 / global = 公共层
    (Admin+),project = 项目层(私有空间 = 属主,普通项目 = 项目管理员);开批是
    扩张动作,归档 / 删除态 409(A3)。``scope=user`` 的个人层已收编为默认执行
    配置(决策 8):422 指路,这是作用域本身的约束,排在资格之前。"""
    if body.scope == "user":
        raise HTTPException(422, detail={
            "code": "carry_user_scope_retired",
            "message": "个人 carry 层已收编为默认执行配置 —— 请在"
                       "/exec-configs 的默认配置里维护覆盖值"})
    if body.scope == "project" and body.project_id is None:
        raise HTTPException(422, detail={
            "code": "project_id_required",
            "message": "scope=project 需要 projectId"})
    scope = (("project", body.project_id) if body.scope == "project"
             else await carry_store.public_scope(db))
    await require_project_write(db, user, scope[1], "carry.batch.manage",
                                frozen_as=_carry_frozen)
    detail = await adaptation_service.open_carry_batch(
        db, service=body.service, operator_id=user.id, scope=scope,
    )
    return BatchDetail.model_validate(detail)


@router.get("/batches", response_model=BatchListOut)
async def list_batches(
    user: CurrentUser, db: DbSession,
    scope: str | None = Query(default=None),
    status: str | None = Query(default=None, max_length=16),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> BatchListOut:
    """批次列表:ops.write(admin+)全量;user 仅 ``scope=mine``(C13
    owner 知情视图;技术运营权归 admin+ 级,权限方案 §1.2 —— 判定走
    表 A,authz W3 收编)。M4(§6.3): status 精确 + Page 信封。"""
    from ._ownership import has_capability

    if scope != "mine" and not has_capability(user, "ops.write"):
        from fastapi import status as http_status

        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="operator_only: members must use ?scope=mine",
        )
    rows, total = (
        await adaptation_service.list_batches_for_owner(
            db, user.id, status=status, page=page, page_size=page_size,
            viewer=user)
        if scope == "mine"
        else await adaptation_service.list_batches(
            db, status=status, page=page, page_size=page_size,
            viewer=user)
    )
    return BatchListOut(
        items=[BatchOut.model_validate(b) for b in rows],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batches/{batch_id}", response_model=BatchDetail)
async def get_batch(batch_id: str, user: CurrentUser, db: DbSession) -> BatchDetail:
    await _require_batch_read(db, user, batch_id)
    try:
        detail = await adaptation_service.get_batch_detail(
            db, batch_id, viewer=user)
    except KeyError as e:
        raise key_error_404(e) from e
    return BatchDetail.model_validate(detail)


@router.post("/batches/{batch_id}/ops", response_model=OpOut, status_code=201)
async def create_op(
    user: CurrentUser, batch_id: str, body: OpCreateIn, db: DbSession,
) -> OpOut:
    """人工补 op(renameVar / 数据集 op —— 自动草案之外,§5.4)。

    authz D5:场景批是 Admin+ 的运维面(ops.write,方案 2.1);场景 / 数据集
    op 只作用于公共场景(S1 后含项目场景),私有场景 409 并通知属主自行
    适配(私有区对任何平台角色不可写,方案 1.3)。S7.6:分层 carry 批的
    访问门 = carry 写面同口径(``_require_batch_write``)。S3(实现评审):
    场景 / 数据集 op 挂 carry 值表批须 ops.write —— 项目层批的项目管理员
    只有 CARRY_OPS 的挂载权(服务层判,含存量 op 的 apply)。切片 1e-③:平台
    admin 挂场景 / 数据集 op 另受目标项目上界约束(``content.write``)。"""
    await _require_batch_write(
        db, user, batch_id,
        targets=lambda: adaptation_service.op_target_project_ids(
            db, op_type=body.op_type, scenario_id=body.scenario_id))
    try:
        op = await adaptation_service.create_op(
            db, batch_id,
            op_type=body.op_type, scenario_id=body.scenario_id,
            dataset_id=body.dataset_id, payload=body.payload,
            operator=user,
        )
    except KeyError as e:
        raise key_error_404(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "batch_not_active": 409, "bad_op_type": 400,
            "op_needs_dataset": 400, "private_scenario_owner_only": 409,
        }) from e
    return OpOut.model_validate(op)


@router.post("/ops/{op_id}/apply", response_model=OpOut)
async def apply_op(user: CurrentUser, op_id: int, db: DbSession) -> OpOut:
    """逐条应用:幂等重放 / C5 冲突标 conflict / 末条完成推戳。"""
    await _require_op_access(db, user, op_id)
    # 冲突路径在服务层 rollback(会话内实例随之过期),返回后不能再碰 user
    # 的属性 —— 异步上下文里的惰性刷新即 MissingGreenlet,整笔请求 500
    # (清理时由 S3 的回归用例首次走到这条路径而暴露);审计用的请求人
    # 字段先取。
    actor_id, actor_name = user.id, user.display_name or user.username
    try:
        op = await adaptation_service.apply_op(db, op_id, operator=user)
    except KeyError as e:
        raise key_error_404(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "op_not_applicable": 409, "batch_not_active": 409,
            # A3(实现评审): 写目标所属项目归档 / 删除态 → 409(与 zone 创建闸同码)
            "project_not_active": 409,
        }) from e
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=actor_id,
        actor_name=actor_name,
        action="adaptation.op.apply", resource_type="adaptation_op",
        resource_id=str(op_id),
        # 上轮复核收口:apply_op 返回 dict 为 camelCase(_op_out)——
        # snake_case 键取值恒 None,审计 detail 恒 null。键对齐输出面;
        # resource_name 弃(服务面不含展示名,以 scenarioId 入 detail)。
        detail={"status": op.get("status"), "opType": op.get("opType"),
                "scenarioId": op.get("scenarioId")},
    )
    return OpOut.model_validate(op)


@router.post("/ops/{op_id}/skip", response_model=OpOut)
async def skip_op(user: CurrentUser, op_id: int, db: DbSession) -> OpOut:
    """跳过一条 pending op(末条跳过同样收敛 completed + 推戳)。"""
    await _require_op_access(db, user, op_id)
    try:
        op = await adaptation_service.skip_op(db, op_id)
    except KeyError as e:
        raise key_error_404(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "op_not_applicable": 409, "batch_not_active": 409,
        }) from e
    return OpOut.model_validate(op)


@router.patch("/ops/{op_id}", response_model=OpOut)
async def patch_op(
    user: CurrentUser, op_id: int, body: OpPatchIn, db: DbSession,
) -> OpOut:
    """仅 pending 可整包替换 payload(mapValue 骨架补值 / 参数修正)。"""
    await _require_op_access(db, user, op_id)
    try:
        op = await adaptation_service.update_op(db, op_id, body.payload)
    except KeyError as e:
        raise key_error_404(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={"op_not_applicable": 409}) from e
    return OpOut.model_validate(op)


@router.post("/batches/{batch_id}/rollback", response_model=RollbackReport)
async def rollback_batch(
    user: CurrentUser, batch_id: str, db: DbSession,
    force: bool = Query(default=False),
) -> RollbackReport:
    """整批回滚:before+重放乐观比对,冲突实体跳过不盲写。

    force(M4/R27):RS4a 批次提交后场景被编辑过时,编辑者确认放弃
    这些修改后带 force 还原快照。

    切片 1e-③:回滚要求是它触到的每一个项目的可写成员(表 C content.write),
    任一不满足整批拒;私有场景与公共库的口径见 ``_require_targets_writable``。
    """
    await _require_batch_write(
        db, user, batch_id,
        targets=lambda: adaptation_service.batch_target_project_ids(db, batch_id))
    try:
        report = await adaptation_service.rollback_batch(
            db, batch_id, force=force)
    except KeyError as e:
        raise key_error_404(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "batch_not_rollbackable": 409,
            "not_latest": 409,
            # A3(实现评审): 待还原实体所属项目归档 / 删除态 → 409(整批不还原)
            "project_not_active": 409,
        }) from e
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action="adaptation.batch.rollback", resource_type="adaptation_batch",
        resource_id=batch_id,
        # 上轮复核收口:report 是 dict(键 batchId/status/restored/
        # conflicts,无 skipped 字段)—— getattr(report, "skipped", [])
        # 恒空,审计计数恒 0。记真实键计数(pending ops 置 skipped 的
        # 数量不经本报告,以 restored/conflicts 为回滚范围口径)。
        detail={"restored": len(report.get("restored") or []),
                "conflicts": len(report.get("conflicts") or [])},
    )
    return RollbackReport.model_validate(report)


# ─── RS4a 新流程（Release v4.4 §5）：比较 → 保存检查 → 提交 ────────

@router.get("/compare")
async def compare_revisions(
    user: CurrentUser, db: DbSession,
    scenarioId: str = Query(..., min_length=3),
    target: str = Query(..., min_length=1),
    system: str | None = Query(default=None),
) -> dict:
    """RS4a 比较（§5.3）:场景起点修订 vs 目标修订的 plate 差异 + 三组影响。

    场景读闸 —— 「读面全员」旧口径与私有区
    教义(GET /scenarios/{id} 非可读 404 不泄露存在性)正面冲突,按
    GET 口径收窄:不可读 → 404 scenario_not_found。submit-suite 的
    逐成员内部 compare 不经此端点,其编辑权由 submit_adaptation
    逐成员闸(结果不回吐 compare 面)。
    """
    from ..services.scenario_store import get_row as _get_row
    from ._ownership import can_read_scenario_row

    row = await _get_row(db, scenarioId)
    if row is None or not await can_read_scenario_row(db, user, row):
        raise HTTPException(
            404, f"scenario_not_found: {scenarioId}")
    try:
        item = await adaptation_service.compare_scenario(
            db, scenario_id=scenarioId, target_revision=target,
            system=system)
    except PlateUnavailableError as e:
        raise _plate_502(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "scenario_not_found": 404,
            "multi_system_scenario": 422,
            "no_system_declared": 422,
            "release_not_found": 404,
        }) from e
    return {"item": item}


class SaveCheckIn(BaseModel):
    """RS4a 保存检查入参（§5.6）。"""

    scenarioId: str
    targetRevision: str
    system: str | None = None


@router.post("/save-check")
async def save_check(user: CurrentUser, db: DbSession,
                     body: SaveCheckIn) -> dict:
    """RS4a 保存检查:①目标修订试算（阻断）②引用检查 ③保存方式推荐。

    R14:review_items 非空时提示确认,未确认提交被拒。
    场景读闸同 compare(404 不泄露存在性)。
    """
    from ..services.scenario_store import get_row as _get_row
    from ._ownership import can_read_scenario_row

    row = await _get_row(db, body.scenarioId)
    if row is None or not await can_read_scenario_row(db, user, row):
        raise HTTPException(
            404, f"scenario_not_found: {body.scenarioId}")
    try:
        return await adaptation_service.save_check(
            db, scenario_id=body.scenarioId,
            target_revision=body.targetRevision, system=body.system)
    except PlateUnavailableError as e:
        raise _plate_502(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "scenario_not_found": 404,
            "multi_system_scenario": 422,
            "no_system_declared": 422,
        }) from e


class SubmitIn(BaseModel):
    """RS4a 提交入参（§5.7）。"""

    scenarioId: str
    ops: list[dict] = Field(default_factory=list)
    targetRevision: str
    saveMode: str = Field(pattern="^(direct|copy)$")
    system: str | None = None
    reviewConfirmed: bool = False
    # W22/RS4b:可展开的结构级 op(replaceEndpoint/removeStep/splitStep)
    # 按锚点端点应用到同场景内同类步骤(§5.4)
    applyToSimilar: bool = False


@router.post("/submit")
async def submit_adaptation(user: CurrentUser, db: DbSession,
                            body: SubmitIn) -> dict:
    """RS4a 提交:按场景单事务(快照 → 应用 op → meta.plate → 审计/通知)。

    R22:编辑权随场景(_ensure_edit_rights,属主单判 —— 表 B scenario.write)。
    """
    try:
        return await adaptation_service.submit_adaptation(
            db, scenario_id=body.scenarioId, ops=body.ops,
            target_revision=body.targetRevision, save_mode=body.saveMode,
            review_confirmed=body.reviewConfirmed, system=body.system,
            user=user, apply_to_similar=body.applyToSimilar)
    except PlateUnavailableError as e:
        raise _plate_502(e) from e
    except ValueError as e:
        raise value_error_http(e, codes={
            "scenario_not_found": 404,
            "save_check_failed": 409,
            "review_items_unconfirmed": 409,
            "multi_system_scenario": 422,
            "no_system_declared": 422,
        }) from e
    # not_scenario_owner 死分支与 except HTTPException: raise 空转均删
    # (_ensure_edit_rights 的 403 经 HTTPException
    # 自然传播,无需捕获形状)。


@router.get("/stale")
async def stale_scenarios(
    user: CurrentUser, db: DbSession,
    scope: str | None = Query(default=None),
) -> dict:
    """陈旧清单（§2.3）:预览/新线/已修正/已退役。scope=mine 只看
    自己;super_admin 全量分支删除,所有角色同镜头(仅自己)——
    他人场景的适配状态由属主自见,排查走审计。"""
    user_id = user.id
    try:
        items = await adaptation_service.stale_scenarios(db, user_id=user_id)
    except PlateUnavailableError as e:
        raise _plate_502(e) from e
    return {"items": items, "total": len(items)}

class BatchSubmitIn(BaseModel):
    """批量提交入参（§5.3 直接切换/字段级的多场景聚合）。"""

    scenarioIds: list[str] = Field(min_length=1)
    targetRevision: str
    system: str | None = None
    reviewConfirmed: bool = False


@router.post("/submit-batch")
async def submit_batch(user: CurrentUser, db: DbSession,
                       body: BatchSubmitIn) -> dict:
    """批量提交:逐场景走 submit_adaptation(单事务语义保持),聚合结果。

    §5.5「一次编辑作用于所有受影响场景」的最小落地:ops 起草按场景
    compare 差异各自生成(直接切换场景零 op);单场景失败不回滚已成的
    (结果按场景报告,失败项重试)。

    A5(判序族): 逐场景先过读闸再比较 —— compare 先判系统数 / 版本声明,
    不可读但存在的场景经失败文案可探;读闸与 compare / save-check 同源,
    不可读与不存在同形状(逐场景 ``scenario_not_found``)。
    """
    from ..services.scenario_store import get_row as _get_row
    from ._ownership import can_read_scenario_row

    results: list[dict] = []
    for sid in body.scenarioIds:
        try:
            # A5(判序族): 先过读闸 —— 不可读与不存在同形状,再进 compare
            row = await _get_row(db, sid)
            if row is None or not await can_read_scenario_row(db, user, row):
                results.append({"scenario_id": sid, "success": False,
                                "message": f"scenario_not_found: {sid}"})
                continue
            compare = await adaptation_service.compare_scenario(
                db, scenario_id=sid, target_revision=body.targetRevision,
                system=body.system)
            out = await adaptation_service.submit_adaptation(
                db, scenario_id=sid, ops=compare.get("drafted_ops") or [],
                target_revision=body.targetRevision, save_mode="direct",
                review_confirmed=body.reviewConfirmed,
                system=body.system, user=user)
            results.append({"scenario_id": sid, **out})
        except PlateUnavailableError as e:
            raise _plate_502(e) from e
        except ValueError as e:
            results.append({"scenario_id": sid, "success": False,
                            "message": str(e)})
        except HTTPException as e:
            results.append({"scenario_id": sid, "success": False,
                            "message": str(e.detail)})
    ok = sum(1 for r in results if r.get("success"))
    return {"total": len(results), "succeeded": ok,
            "failed": len(results) - ok, "items": results}


class SuiteSubmitIn(BaseModel):
    """Suite 整体适配入参（§5.8）。"""

    suiteId: int
    targetRevision: str
    saveMode: str = Field(pattern="^(direct|copy)$")
    system: str | None = None


@router.post("/submit-suite")
async def submit_suite(user: CurrentUser, db: DbSession,
                       body: SuiteSubmitIn) -> dict:
    """Suite 整体适配（§5.8/R25）:逐成员 compare→submit 聚合。

    R25 闸:direct 模式时同系统成员须一起提交(此处全量提交,天然满足);
    copy 模式时连 Suite 一起复制(deep_copy_suite + 各成员副本)。
    """
    from ..models.suite import Suite
    from ..services import suite_copy

    suite = await db.get(Suite, body.suiteId)
    if suite is None:
        raise HTTPException(404, f"suite_not_found: {body.suiteId}")
    # 读闸:表 B suite.read —— db.get 裸取会放过不可读套件,
    # 任意登录用户可对他人私有 Suite 触发聚合(compare 吐他人场景面)
    # 或 copy 深拷贝(签名错配恰以 500 挡住,见下);不可读 → 404 不泄露
    # 存在性(与 suites fork _require_read_async 同源 can())。
    from ._ownership import can

    if not await can(db, user, "suite", "read", suite):
        raise HTTPException(404, f"suite_not_found: {body.suiteId}")
    units = (suite.mode_config or {}).get("units") or {}
    scenario_ids = sorted(units.keys()) if isinstance(units, dict) else []
    if not scenario_ids:
        return {"total": 0, "succeeded": 0, "failed": 0, "items": [],
                "suite_id": body.suiteId}

    # copy 模式 = fork 同语义(内容深拷贝到操作者名下)→ fork 同款
    # 「公共项目 ∨ 属主」收窄:他人私有 Suite 即便可读(引用面)也不可
    # 复制,防借复制转内容(suites.py fork 同原则)。direct 模式不改
    # Suite 本体,成员编辑权由 submit_adaptation 逐成员闸。
    if body.saveMode == "copy":
        from ..services.zone import public_project_id
        from ._ownership import is_row_owner

        # 属主判定走单源 is_row_owner(行属主本人;此前写成「值在前」的
        # 等值比较以躲开属主比较冻结守卫,操作数反写同属冻结形状)
        if (suite.project_id != await public_project_id(db)
                and not is_row_owner(user, suite)):
            raise HTTPException(404, f"suite_not_found: {body.suiteId}")

    # R25 前置:版本线一致性检查(direct 模式)
    if body.saveMode == "direct":
        from ..services import scenario_store as ss
        from ..services.suite_version import check_and_resolve_suite_versions
        member_payloads = []
        for sid in scenario_ids:
            row = await ss.get_row(db, sid)
            member_payloads.append(row.payload or {} if row else {})
        try:
            await check_and_resolve_suite_versions(member_payloads)
        except Exception as e:
            raise HTTPException(409, detail={
                "code": "SUITE_VERSION_MISMATCH",
                "message": str(e)}) from e

    # copy 模式:先 fork Suite,再逐成员适配到副本
    new_suite_id = None
    if body.saveMode == "copy":
        # B2 修调用签名:deep_copy_suite(db, suite, target: User,
        # sharer_disp) → {suiteId, name, count, mode}(fork 同款位置
        # 传参;旧 owner_id=/owner_name= kwargs 必 TypeError → 500,
        # 即使侥幸通过,forked.id 对 dict 取 .id 亦 AttributeError)
        forked = await suite_copy.deep_copy_suite(
            db, suite, user,
            await suite_copy.suite_owner_display(db, suite))
        new_suite_id = forked["suiteId"]
        # 适配目标:新 Suite 的成员(副本场景)
        if new_suite_id:
            fork = await db.get(Suite, new_suite_id)
            funits = (fork.mode_config or {}).get("units") or {}
            scenario_ids = sorted(funits.keys()) if isinstance(funits, dict) else []

    results: list[dict] = []
    for sid in scenario_ids:
        try:
            compare = await adaptation_service.compare_scenario(
                db, scenario_id=sid, target_revision=body.targetRevision,
                system=body.system)
            out = await adaptation_service.submit_adaptation(
                db, scenario_id=sid, ops=compare.get("drafted_ops") or [],
                target_revision=body.targetRevision,
                save_mode="direct",   # Suite 内成员统一 direct(整体已选 copy)
                system=body.system, user=user)
            results.append({"scenario_id": sid, **out})
        except PlateUnavailableError as e:
            raise _plate_502(e) from e
        except (ValueError, HTTPException) as e:
            msg = str(e) if isinstance(e, ValueError) else str(e.detail)
            results.append({"scenario_id": sid, "success": False,
                            "message": msg})

    ok = sum(1 for r in results if r.get("success"))
    return {"total": len(results), "succeeded": ok,
            "failed": len(results) - ok, "items": results,
            "suite_id": body.suiteId,
            **({"new_suite_id": new_suite_id} if new_suite_id else {})}
