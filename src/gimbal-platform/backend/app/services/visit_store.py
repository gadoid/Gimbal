"""visit_store — 本人最近访问的写/读(可见性复用既有谓词,零新增授权)。

写(``POST /api/me/visits``):先按 kind 校验对象可见(不可见/不存在
404 且不落行)→ upsert(``visit_count`` +1、``visited_at`` 刷新)→
每主体裁剪至 200 条。读(``GET /api/me/recent-visits``):倒序取行,
逐条复核可见并解析标题/归属;已删/失权对象**静默剔除**(不 404 整表)。

kind 取值域与列语义见 ``app/models/recent_visit.py``(枚举一次写全,
needs-attention 将来挂本表)。事务边界沿用仓库惯例:本模块只
flush/execute,commit 由路由 handler 收口。
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.composer_scenario import ComposerScenario
from ..models.execution import Execution
from ..models.integration_task import IntegrationTask
from ..models.project import Project
from ..models.recent_visit import VISIT_KINDS, RecentVisit
from ..models.suite import Suite
from .execution_access import READABLE_PROJECT_STATUSES, locate_project
from .project_access import can_view_project
from .zone import zone_read_clause

#: 每主体保留条数(写入时裁剪;低频,不设定时任务)
KEEP_PER_PRINCIPAL = 200


class VisitNotFound(HTTPException):
    """对象不存在或不可见 —— 写 404 且不落行(不泄露存在性)。"""

    def __init__(self, kind: str, object_id: str) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"{kind} not found: {object_id}"})


async def _resolve(db: AsyncSession, user, kind: str, object_id: str
                   ) -> tuple[str, int | None] | None:
    """对象 → (标题, 归属项目);不可见/不存在 → None。

    可见性全部复用既有单点:project = ``can_view_project``;场景 /
    套件 / 集成任务 = ``zone_read_clause``(对象级,AC-51 同口径);
    执行 = ``can_view_execution`` 的 JWT 用户腿(§13.2)。
    """
    if kind == "project":
        proj = await db.get(Project, int(object_id))
        if proj is None or not await can_view_project(db, user.id, proj):
            return None
        return proj.name, proj.id
    if kind == "scenario":
        row = (await db.execute(
            select(ComposerScenario)
            .where(ComposerScenario.scenario_id == object_id,
                   zone_read_clause(ComposerScenario, user.id))
        )).scalar_one_or_none()
        if row is None:
            return None
        return row.name or object_id, row.project_id
    if kind == "suite":
        row = (await db.execute(
            select(Suite).where(Suite.id == int(object_id),
                                zone_read_clause(Suite, user.id))
        )).scalar_one_or_none()
        if row is None:
            return None
        return row.name, row.project_id
    if kind == "execution":
        ex = await db.get(Execution, int(object_id))
        if ex is None:
            return None
        # §13.2 JWT 用户腿:READABLE 前置门 + 项目可见(ad_hoc = 本人快照)
        if ex.source_type == "ad_hoc":
            if ex.principal_id_snapshot != user.id:
                return None
            return f"执行 #{ex.id}", None
        proj = await locate_project(db, ex)
        if (proj is None or proj.status not in READABLE_PROJECT_STATUSES
                or not await can_view_project(db, user.id, proj)):
            return None
        return f"执行 #{ex.id}", proj.id
    if kind == "integration_task":
        row = (await db.execute(
            select(IntegrationTask).where(
                IntegrationTask.id == int(object_id),
                zone_read_clause(IntegrationTask, user.id))
        )).scalar_one_or_none()
        if row is None:
            return None
        return row.name, row.project_id
    return None


async def _prune(db: AsyncSession, principal_id: int) -> None:
    """保留最近 KEEP_PER_PRINCIPAL 条,其余删除(写路径顺带)。"""
    keep_ids = (await db.execute(
        select(RecentVisit.id)
        .where(RecentVisit.principal_id == principal_id)
        .order_by(RecentVisit.visited_at.desc(), RecentVisit.id.desc())
        .limit(KEEP_PER_PRINCIPAL))).scalars().all()
    if not keep_ids:
        return
    await db.execute(delete(RecentVisit).where(
        RecentVisit.principal_id == principal_id,
        ~RecentVisit.id.in_(keep_ids)))


async def record_visit(db: AsyncSession, user, kind: str,
                       object_id: str) -> dict[str, Any]:
    """记录一次访问(可见性先决;404 不落行)。返回行投影。"""
    if kind not in VISIT_KINDS:
        raise HTTPException(
            status_code=422,
            detail={"code": "bad_visit_kind",
                    "message": f"kind ∈ {' | '.join(VISIT_KINDS)}"})
    resolved = await _resolve(db, user, kind, object_id)
    if resolved is None:
        raise VisitNotFound(kind, object_id)
    _, project_id = resolved

    row = (await db.execute(select(RecentVisit).where(
        RecentVisit.principal_id == user.id,
        RecentVisit.kind == kind,
        RecentVisit.object_id == object_id))).scalar_one_or_none()
    now = datetime.now(UTC)
    if row is None:
        row = RecentVisit(principal_id=user.id, kind=kind,
                         object_id=object_id, project_id=project_id,
                         visited_at=now, visit_count=1)
        db.add(row)
    else:
        row.visit_count += 1
        row.visited_at = now
        row.project_id = project_id
    await db.flush()
    await _prune(db, user.id)
    return {"kind": kind, "objectId": object_id, "projectId": project_id,
            "visitedAt": row.visited_at, "visitCount": row.visit_count}


async def list_recent(db: AsyncSession, user, kind: str | None, limit: int
                      ) -> list[dict[str, Any]]:
    """最近访问(倒序);已删/失权对象静默剔除,不 404 整表。"""
    stmt = (select(RecentVisit)
            .where(RecentVisit.principal_id == user.id)
            .order_by(RecentVisit.visited_at.desc(), RecentVisit.id.desc())
            .limit(limit))
    if kind is not None:
        stmt = stmt.where(RecentVisit.kind == kind)
    rows = (await db.execute(stmt)).scalars().all()

    out: list[dict[str, Any]] = []
    for r in rows:
        resolved = await _resolve(db, user, r.kind, r.object_id)
        if resolved is None:
            continue          # 撤权/已删:静默剔除(契约:读不抛 404)
        title, project_id = resolved
        out.append({"kind": r.kind, "objectId": r.object_id,
                    "title": title, "projectId": project_id,
                    "visitedAt": r.visited_at,
                    "visitCount": r.visit_count})
    return out
