"""Admin 查询端点(P2-3:审计日志,admin only)。

授权体系第 3 期(行为稿 §8.3 第 ④ 块):审计读面补筛选 —— 按操作者、受影响的
人、项目、时间、动作类别筛,并可导出。「授权变更流水」就是这里按类别
``authz``(授权变更类动作)筛出来的那一部分,不另开端点。
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import AdminUser
from ..core.timeutil import ensure_aware
from ..schemas.admin import AuditLogOut, AuditLogPage
from ..services import audit as audit_svc

router = APIRouter(prefix="/admin", tags=["admin"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

#: 流水的时间下界 / 上界(ISO 8601;不带时区按 UTC)
_Since = Annotated[datetime | None, Query()]
_Until = Annotated[datetime | None, Query()]


def _filters(
    *,
    action: str | None,
    actor_id: int | None,
    user_id: int | None,
    project_id: int | None,
    since: datetime | None,
    until: datetime | None,
    category: str | None,
) -> dict:
    """查询参数 → ``audit_svc`` 的筛选入参(时间归一到带时区)。"""
    return {
        "action": action, "actor_id": actor_id, "user_id": user_id,
        "project_id": project_id,
        "since": ensure_aware(since), "until": ensure_aware(until),
        "category": category,
    }


@router.get("/audit-logs", response_model=AuditLogPage)
async def list_audit_logs(
    user: AdminUser,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=64)] = None,
    category: Annotated[Literal["authz"] | None, Query()] = None,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
    project_id: Annotated[int | None, Query(ge=1)] = None,
    since: _Since = None,
    until: _Until = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditLogPage:
    """特权写审计(权限方案 §6):新→旧分页。``action`` 精确过滤;``category``
    按动作类别筛(``authz`` = 授权变更类动作,即授权变更流水);``actor_id``
    操作者;``user_id`` 受影响的人;``project_id`` 项目;``since`` / ``until``
    时间段。``actions`` 带回词表供前端过滤 chip,``authzActions`` 是授权变更
    类动作(行为稿 §8.3 第 ④ 块)。"""
    rows, total = await audit_svc.list_page(
        db, page=page, page_size=page_size,
        **_filters(action=action, category=category, actor_id=actor_id,
                   user_id=user_id, project_id=project_id,
                   since=since, until=until))
    return AuditLogPage(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total, page=page, page_size=page_size,
        actions=list(audit_svc.AUDIT_ACTIONS),
        authz_actions=list(audit_svc.AUTHZ_CHANGE_ACTIONS),
    )


#: 电子表格会把以这些开头的单元格当公式执行(OWASP「CSV Injection」):
#: ``= + - @``,以及制表 / 回车 / 换行 —— 后三种让表格跳到下一个字符再
#: 判断。前面垫了空白的同样算(表格先吃掉前导空白)。
_FORMULA_HEADS = ("=", "+", "-", "@", "\t", "\r", "\n")


def spreadsheet_text(value: str) -> str:
    """可控文本列的导出形态:会被表格当成公式的单元格前置一个单引号
    (表格按文本显示,内容不丢);其余原样 —— 中文、逗号、引号由 csv 模块
    照常加引号往返。"""
    return f"'{value}" if value.lstrip(" ").startswith(_FORMULA_HEADS) else value


@router.get("/audit-logs/export")
async def export_audit_logs(
    user: AdminUser,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=64)] = None,
    category: Annotated[Literal["authz"] | None, Query()] = None,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
    project_id: Annotated[int | None, Query(ge=1)] = None,
    since: _Since = None,
    until: _Until = None,
) -> Response:
    """导出筛选后的审计行(CSV,UTF-8 带 BOM,Excel 可直接打开;至多
    ``audit_svc.EXPORT_LIMIT`` 条,截断时响应头 ``X-Audit-Truncated: 1``)。
    筛选参数与分页读面相同。detail 是原始 JSON;可读文案在界面上。

    操作者名、资源名这类可控文本逐列过 :func:`spreadsheet_text`:以公式
    前缀开头的单元格前置单引号,表格打开时按文本显示、不当公式执行。"""
    rows = await audit_svc.export_rows(
        db, **_filters(action=action, category=category, actor_id=actor_id,
                       user_id=user_id, project_id=project_id,
                       since=since, until=until))
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "时间", "操作者", "动作", "资源类型", "资源",
                     "名称", "详情"])
    for row in rows:
        detail = {k: v for k, v in (row.detail or {}).items()
                  if k != "resource_name"}
        actor = row.actor_name or ""
        if row.actor_id is not None:
            actor = f"{actor}(#{row.actor_id})" if actor else f"#{row.actor_id}"
        writer.writerow([
            row.id, ensure_aware(row.created_at).isoformat(),
            spreadsheet_text(actor),
            spreadsheet_text(row.action),
            spreadsheet_text(row.resource_type or ""),
            spreadsheet_text(row.resource_id or ""),
            spreadsheet_text((row.detail or {}).get("resource_name") or ""),
            spreadsheet_text(json.dumps(
                detail, ensure_ascii=False, sort_keys=True, default=str)),
        ])
    return Response(
        content=buffer.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="audit-logs.csv"',
            "X-Audit-Truncated": "1" if len(rows) >= audit_svc.EXPORT_LIMIT else "0",
        })
