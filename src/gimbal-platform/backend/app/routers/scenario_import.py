"""场景导入流水线共享核心(供 ``project_scoped`` 项目导入薄路由调用)。

* 权限由调用方项目路由判定(预检 ``project.read`` / 落库 ``content.create``;
  ``decision=create`` 建新别名另需 ``alias.write`` 能力,services 层
  ``land()`` 拒 403 ``capability_forbidden``);
* 体积门在 ``scenario_import.read_bundle``(原始 Request +
  Content-Length 预检 + 限长读,json.loads 之前拒绝)。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ..services import scenario_import

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _http(e: scenario_import.ImportRejected) -> HTTPException:
    detail: dict = {"code": e.code, "message": e.message}
    if e.capability:                       # 9.7 能力门契约:附能力名
        detail["capability"] = e.capability
    return HTTPException(status_code=e.http, detail=detail)


async def _read(request: Request) -> dict:
    try:
        return await scenario_import.read_bundle(request)
    except scenario_import.ImportRejected as e:
        raise _http(e) from e


async def _precheck_core(
    db: DbSession, user: CurrentUser, request: Request,
) -> dict:
    """纯读预检核心:结论走 200 信封,fatal 作为字段返回。"""
    body = await _read(request)
    try:
        definition = scenario_import.bundle_definition(body)
        return await scenario_import.precheck(
            db, definition=definition, user=user)
    except scenario_import.ImportRejected as e:
        raise _http(e) from e


async def _land_core(
    db: AsyncSession, user: CurrentUser, request: Request, *, project_id: int,
) -> dict:
    """一次性落库核心:``{bundle, idMode?, newId?, mappings?}``;
    ``project_id`` = 路径项目,由项目路由显式传入(必填 —— 落库目标不由
    缺省推断),三 kind 创建门在 ``land()`` 内。"""
    body = await _read(request)
    try:
        definition = scenario_import.bundle_definition(body)
        return await scenario_import.land(
            db, definition=definition,
            mappings=body.get("mappings"),
            id_mode=body.get("idMode") or "keep",
            new_id=body.get("newId"),
            user=user, project_id=project_id)
    except scenario_import.ImportRejected as e:
        raise _http(e) from e
