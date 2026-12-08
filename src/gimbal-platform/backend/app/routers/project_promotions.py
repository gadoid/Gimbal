"""M2a S7.2 提升流程路由(加入项目 / 加入申请)。

* ``POST /projects/{pid}/promotions/analyze`` — 析出分析(成员发起;
  冲突清单 = 两区 carry 解析差;阻断项;装载提示)。
* ``POST /projects/{pid}/promotions`` — 无冲突立即复制;有冲突生成
  pending 申请 + 通知项目管理员。
* ``GET /projects/{pid}/promotions`` — 项目管理员见全部,成员见自己。
* ``GET|POST /project-promotions/{id}`` — 详情 / 批准(逐项裁决,
  以批准那一刻的原件内容复制)/ 驳回(须理由)/ 撤回(申请人)。

**门**(授权体系切片 1e,统一门读表 C):

* 析出分析与发起:资格同 ``promotion.request``(普通项目的可写角色)。
  分析是预览,不落库,归档项目上仍可看;发起是扩张动作,归档起 409。
* 列表:项目成员(``project.read``),项目管理员见全部,其余只见自己的。
* 批准与驳回:资格相同(项目管理员),键与生命周期档分开 —— 批准走
  ``promotion.approve``(扩张动作,归档起 409);驳回走 ``promotion.reject``
  (收缩动作:归档后仍可驳回,删除态 409)。
* 撤回:申请人本人,不看项目。
* 行能力位(授权体系切片 2b):列表与详情每行下发 ``capabilities{approve,
  reject, withdraw}``,登记在 ``authz/row_rules`` 的 ``promotion``,与上面三个
  端点的门同一次登记 —— 位为真端点必放行,为假必拒(待审批之外的申请没有
  对象,所以「待审批」在位里)。
* 平台 admin 不旁路(D1):非成员的平台 admin 看不到列表,也批准、驳回
  不了;以成员身份待在项目里但不是项目管理员时,与其余成员同。

「加入」只对普通项目成立:私有空间与公共项目是容器约束(见
``project_promotion.NO_JOIN``),对谁都回同一个结果,排在资格之前。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Query as _Q  # noqa: F401 — 保持与兄弟路由一致的可读性
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import (
    permits,
    require_project,
    require_project_write,
    require_qualified,
)
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..core.timeutil import iso_utc_z
from ..models.project_promotion import ProjectPromotion
from ..services import audit as audit_svc
from ..services import notifications as notify_svc
from ..services import row_caps
from ..services.project_promotion import (
    NO_JOIN,
    PromotionError,
    analyze_promotion,
    execute_promotion_copy,
    project_admin_ids,
    source_changed_since,
)

router = APIRouter(tags=["projects"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


class AnalyzeIn(BaseModel):
    kind: Literal["scenario", "suite"]
    sourceId: str = Field(min_length=1, max_length=128)


class CreateIn(AnalyzeIn):
    pass


class DecisionIn(BaseModel):
    service: str
    path: str
    # source = 采纳原件值(写入项目层);project = 保留项目层值
    use: Literal["source", "project"]
    # 计划切片 5:值为 JSON 分型(对象/数组/数字/布尔/null 原样);
    # sourceRemoved = 采纳原件的墓碑(源坐标已删除 → 项目层同写墓碑)
    sourceValue: Any | None = None
    removed: bool = False


class ApproveIn(BaseModel):
    decisions: list[DecisionIn] = Field(default_factory=list)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=512)


def _promo_out(promo: ProjectPromotion, *, changed: bool | None = None,
               copy: dict | None = None,
               capabilities: dict[str, bool] | None = None) -> dict:
    """申请行的回包。``capabilities`` 是行能力位(授权体系切片 2b,登记在
    ``authz/row_rules`` 的 ``promotion``):批准 / 驳回 / 撤回,与三个端点的门
    同一次登记 —— 列表与详情下发,裁决端点的回包不带(那时的申请已不是待
    审批,位全假)。"""
    out = {
        "id": promo.id,
        "projectId": promo.project_id,
        "kind": promo.kind,
        "sourceId": promo.source_id,
        "applicantId": promo.applicant_id,
        "status": promo.status,
        "conflicts": promo.conflicts or [],
        "resolution": promo.resolution,
        "note": promo.note or "",
        # 时区对齐:isoformat()+"Z" 在 aware 列(PG 读回
        # +00:00)上产出双后缀,前端 Invalid Date —— 走 iso_utc_z 归一
        "createdAt": iso_utc_z(promo.created_at),
        "updatedAt": iso_utc_z(promo.updated_at),
    }
    if changed is not None:
        out["sourceChangedSinceApplication"] = changed
    if copy is not None:
        out["copy"] = copy
    if capabilities is not None:
        out["capabilities"] = capabilities
    return out


def _promo_not_found(promo_id: int) -> HTTPException:
    return HTTPException(404, detail={
        "code": "not_found", "message": f"promotion not found: {promo_id}"})


async def _load_promo(db: AsyncSession, promo_id: int) -> ProjectPromotion:
    promo = await db.get(ProjectPromotion, promo_id)
    if promo is None:
        raise _promo_not_found(promo_id)
    return promo


def _frozen(status: str) -> HTTPException:
    """发起与批准在归档项目上的 409(A3:两者都是往项目里写内容 —— 场景
    副本 / Carry 采纳值 / 授权行 / 申请行,§13.1)。驳回与撤回是收缩类动作,
    不设此门。删除流程中的封闭由统一门给码,不看这个覆盖。"""
    return HTTPException(409, detail={
        "code": "project_not_active",
        "message": f"项目状态为 {status},归档起禁止发起或批准"
                   "加入项目申请"})


async def _hide_missing(gate, promo_id: int):
    """按申请 id 寻址的端点:项目对主体不可见时,回「申请不存在」—— 与
    ``_load_promo`` 同形,不借申请 id 探测项目的存在性。其余拒绝照常
    (无资格 403、归档 409)。返回门放行的项目。"""
    try:
        return await gate
    except HTTPException as e:
        if e.status_code == 404:
            raise _promo_not_found(promo_id) from None
        raise


@router.post("/projects/{project_id}/promotions/analyze")
async def analyze(
    user: CurrentUser, db: DbSession, project_id: int, body: AnalyzeIn,
) -> dict:
    """析出分析:发起前的预览。资格与发起相同(``promotion.request``),但
    预览不落库,归档项目上仍可看 —— 走不看生命周期的 ``require_qualified``。"""
    await require_qualified(db, user, project_id, "promotion.request",
                            closed=NO_JOIN)
    try:
        return await analyze_promotion(
            db, kind=body.kind, source_id=body.sourceId,
            project_id=project_id, user=user)
    except PromotionError as e:
        raise e from None


@router.post("/projects/{project_id}/promotions", status_code=201)
async def create_promotion(
    user: CurrentUser, db: DbSession, project_id: int, body: CreateIn,
) -> dict:
    """发起加入:无冲突 → 立即复制(copied);有冲突 → pending 申请。

    门 = ``promotion.request``(可见性 404 → 容器约束 → 可写角色 403 →
    归档 / 删除态 409):发起是往项目里写内容,直通复制与 pending 申请
    两条路径一并冻结(A3)。过门之后锁内重验(写点锁内重验)。"""
    await require_project_write(db, user, project_id, "promotion.request",
                                closed=NO_JOIN, frozen_as=_frozen)
    try:
        analysis = await analyze_promotion(
            db, kind=body.kind, source_id=body.sourceId,
            project_id=project_id, user=user)
    except PromotionError as e:
        raise e from None
    if analysis["blockers"]:
        raise HTTPException(422, detail={
            "code": "members_blocked",
            "message": "存在阻断项(成员场景不在本项目且不能随行),先处理再发起",
            "blockers": analysis["blockers"]})
    if not analysis["conflicts"]:
        # 直通路径:无冲突不落**申请**(pending)行,直接复制。approved
        # 行本身落库 —— 此前瞬态对象从不入
        # session,resolution(decidedBy/decidedAt)不持久化、
        # grants.source_promotion_id=NULL 与手工授权不可区分、
        # revoke_grants 按 promotion id 回收够不到这批 grant。
        direct = ProjectPromotion(
            project_id=project_id, kind=body.kind, source_id=body.sourceId,
            applicant_id=user.id, status="approved", conflicts=[],
            resolution={"decisions": [], "immediate": True,
                        "decidedBy": user.id,
                        "decidedAt": iso_utc_z(datetime.now(timezone.utc))})
        db.add(direct)
        await db.flush()               # promo.id 入库,grant 溯源挂得上
        copy = await execute_promotion_copy(db, direct, [], approver=user)
        await db.commit()
        return {"status": "copied", "copy": copy,
                "promotionId": direct.id}
    promo = ProjectPromotion(
        project_id=project_id, kind=body.kind, source_id=body.sourceId,
        applicant_id=user.id, conflicts=analysis["conflicts"])
    db.add(promo)
    await db.flush()
    # 通知项目管理员(无项目管理员的极边缘态静默 —— 创建仍成功)
    for uid in await project_admin_ids(db, project_id):
        await notify_svc.create_notification(
            db, user_id=uid, type_="project_promotion.pending",
            title="加入申请待审批",
            body=f"{user.display_name or user.username} 申请把"
                 f"{'场景' if body.kind == 'scenario' else '场景集'}"
                 f" {body.sourceId} 加入项目(待裁决冲突 "
                 f"{len(analysis['conflicts'])} 项)",
            link=f"/projects/{project_id}?tab=promotions",
            payload={"promotionId": promo.id}, commit=False)
    await db.commit()
    return {"status": "pending", "promotionId": promo.id,
            "conflicts": analysis["conflicts"]}


@router.get("/projects/{project_id}/promotions")
async def list_promotions(
    user: CurrentUser, db: DbSession, project_id: int,
    status: Annotated[str | None, _Q(pattern="^(pending|approved|rejected|"
                                              "withdrawn)$")] = None,
) -> dict:
    """项目成员可读(``project.read``,归档项目上仍可读);项目管理员见全部,
    其余成员只见自己的申请。平台 admin 不旁路(D1):非成员的平台 admin
    404;以成员身份待在项目里但不是项目管理员时,与其余成员同。"""
    proj = await require_project(db, user, project_id, "project.read",
                                 closed=NO_JOIN)
    sees_all = await permits(db, user, proj, "promotion.approve")
    stmt = select(ProjectPromotion).where(
        ProjectPromotion.project_id == project_id)

    if not sees_all:
        stmt = stmt.where(ProjectPromotion.applicant_id == user.id)
    if status:
        stmt = stmt.where(ProjectPromotion.status == status)
    rows = (await db.execute(stmt.order_by(
        ProjectPromotion.id.desc()))).scalars().all()
    # 行能力位(切片 2b):批量求值;位随行下发,前端不再按状态与申请人推断
    caps = await row_caps.attach(db, user, rows, "promotion")
    return {"items": [_promo_out(r, capabilities=caps[r.id].capabilities)
                      for r in rows]}


@router.get("/project-promotions/{promo_id}")
async def get_promotion(user: CurrentUser, db: DbSession, promo_id: int,
                        ) -> dict:
    """详情:申请人本人随时可看(不看项目 —— 被移出项目后仍看得到自己的
    申请);其余人须项目可见且有裁决资格(``promotion.approve``),否则与
    不存在同形(404)。读不冻结:归档项目上仍看得到。"""
    promo = await _load_promo(db, promo_id)
    if promo.applicant_id != user.id:
        proj = await _hide_missing(
            require_project(db, user, promo.project_id, "project.read"),
            promo_id)
        if not await permits(db, user, proj, "promotion.approve"):
            raise _promo_not_found(promo_id)
    caps = await row_caps.for_row(db, user, "promotion", promo)
    return _promo_out(
        promo, capabilities=caps.capabilities,
        changed=await source_changed_since(db, promo)
        if promo.status == "pending" else None)


@router.post("/project-promotions/{promo_id}/approve")
async def approve_promotion(
    user: CurrentUser, db: DbSession, promo_id: int, body: ApproveIn,
) -> dict:
    """批准:以**批准那一刻**的原件内容复制;use=source 的裁决先落
    项目层(合并写)。decisions 须覆盖全部冲突路径。

    门 = ``promotion.approve``(项目管理员;平台 admin 不旁路,D1):项目
    不可见 404、无资格 403;批准是扩张动作,归档 / 删除态 409(A3)。过门
    之后锁内重验(写点锁内重验):角色与状态在项目行锁内重读,申请行的裁决
    锁在其后。"""
    promo = await _load_promo(db, promo_id)
    await _hide_missing(
        require_project_write(db, user, promo.project_id, "promotion.approve",
                              frozen_as=_frozen), promo_id)
    # 行锁串行化裁决 —— 读-判-写在无锁下存在
    # TOCTOU(并发双批 → execute_promotion_copy 双份副本 + 双份 grants);
    # 同事务持锁至 commit,状态判定与复制原子化(先例 integration_runner
    # 实例行 with_for_update)。
    await db.refresh(promo, with_for_update=True)
    if promo.status != "pending":
        raise HTTPException(409, detail={
            "code": "not_pending",
            "message": f"申请当前状态 {promo.status},只有 pending 可批准"})
    conflicts = promo.conflicts or []
    want = {(d.service, d.path): d for d in body.decisions}
    missing = [c for c in conflicts if (c["service"], c["path"]) not in want]
    extra = [k for k in want if k not in {
        (c["service"], c["path"]) for c in conflicts}]
    if missing or extra:
        raise HTTPException(422, detail={
            "code": "decisions_mismatch",
            "message": "裁决须逐项覆盖冲突清单,不多不少",
            "missing": [{"service": c["service"], "path": c["path"]}
                        for c in missing],
            "extra": [{"service": s, "path": p} for s, p in extra]})
    copy = await execute_promotion_copy(
        db, promo, [d.model_dump() for d in body.decisions], approver=user)
    promo.status = "approved"
    promo.resolution = {
        "decisions": [d.model_dump() for d in body.decisions],
        "decidedBy": user.id,
        # 决策时间同直通路径口径(iso_utc_z;裸 isoformat 带本地偏移,
        # 双口径并存 = 同字段两种格式)
        "decidedAt": iso_utc_z(datetime.now(timezone.utc)),
    }
    await notify_svc.create_notification(
        db, user_id=promo.applicant_id, type_="project_promotion.approved",
        title="加入申请已批准",
        body=f"{'场景' if promo.kind == 'scenario' else '场景集'} "
             f"{promo.source_id} 已复制进项目(副本已就位)",
        link=f"/projects/{promo.project_id}",
        payload={"promotionId": promo.id}, commit=False)
    await db.commit()
    # 审批裁决入审计:best-effort,业务已提交;
    # 裁决明细在 promotion.resolution,审计只记动作与对象坐标。
    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action="promotion.approve",
        resource_type="project_promotion", resource_id=str(promo.id),
        # userId = 申请人:授权变更流水「按受影响的人筛」认这个键
        detail={"project_id": promo.project_id, "kind": promo.kind,
                "source_id": promo.source_id, "userId": promo.applicant_id,
                "conflicts": len(conflicts)},
    )
    return _promo_out(promo, copy=copy)


@router.post("/project-promotions/{promo_id}/reject")
async def reject_promotion(
    user: CurrentUser, db: DbSession, promo_id: int, body: RejectIn,
) -> dict:
    """驳回(收缩动作):门 = ``promotion.reject``(项目管理员,与批准同资格;
    平台 admin 不旁路,D1;收缩档):归档项目上仍可驳回,把申请清掉等恢复
    后再处理(A3),删除态 409。过门之后锁内重验(角色与状态都在锁内重读)。"""
    promo = await _load_promo(db, promo_id)
    await _hide_missing(
        require_project_write(db, user, promo.project_id, "promotion.reject"),
        promo_id)
    # C9:行锁串行化裁决(同 approve 口径)
    await db.refresh(promo, with_for_update=True)
    if promo.status != "pending":
        raise HTTPException(409, detail={
            "code": "not_pending",
            "message": f"申请当前状态 {promo.status},只有 pending 可驳回"})
    promo.status = "rejected"
    promo.note = body.reason
    promo.resolution = {
        "decisions": [], "decidedBy": user.id,
        "decidedAt": iso_utc_z(datetime.now(timezone.utc)),
        "reason": body.reason}
    await notify_svc.create_notification(
        db, user_id=promo.applicant_id, type_="project_promotion.rejected",
        title="加入申请被驳回",
        body=f"{'场景' if promo.kind == 'scenario' else '场景集'} "
             f"{promo.source_id}:{body.reason}",
        link=f"/projects/{promo.project_id}",
        payload={"promotionId": promo.id}, commit=False)
    # 共享回滚删授权(阶段 4 §5;pending 态本无授权 —— 幂等兜底)
    from ..services.project_promotion import revoke_grants
    await revoke_grants(db, promo.id)
    await db.commit()
    # 驳回入审计(同 approve 口径)
    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action="promotion.reject",
        resource_type="project_promotion", resource_id=str(promo.id),
        detail={"project_id": promo.project_id, "kind": promo.kind,
                "source_id": promo.source_id, "userId": promo.applicant_id,
                "conflicts": len(promo.conflicts or []),
                "reason": body.reason},
    )
    return _promo_out(promo)


@router.post("/project-promotions/{promo_id}/withdraw", status_code=200)
async def withdraw_promotion(
    user: CurrentUser, db: DbSession, promo_id: int,
) -> dict:
    promo = await _load_promo(db, promo_id)
    # 申请人本人:行事实,不看项目资格与状态(收缩动作,被移出项目后仍可撤回)
    if promo.applicant_id != user.id:
        raise _promo_not_found(promo_id)
    # C9:行锁串行化撤回(同 approve/reject 口径)
    await db.refresh(promo, with_for_update=True)
    if promo.status != "pending":
        raise HTTPException(409, detail={
            "code": "not_pending",
            "message": f"申请当前状态 {promo.status},只有 pending 可撤回"})
    promo.status = "withdrawn"
    # 共享回滚删授权(阶段 4 §5;pending 态本无授权 —— 幂等兜底)
    from ..services.project_promotion import revoke_grants
    await revoke_grants(db, promo.id)
    await db.commit()
    return _promo_out(promo)
