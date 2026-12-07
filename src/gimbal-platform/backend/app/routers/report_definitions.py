"""Report Definitions API — P3-07/C7。

报告定义(选择+投影+呈现)按用户/团队存储;执行时选择定义
(RunRequest.reportDefinitionId → 引擎 definition reporter 产出工件,
平台从工件目录读取供下载)。

UPC M4 切片 12(D6):全局写面 POST/PUT/DELETE(含 ``public`` 旗标
翻转归属)已退役 —— 定义写面 = 项目路径
``/projects/{id}/report-definitions``(归属由路径项目在创建时确定;
三 kind 同路径,``report_definition`` 能力 + 表 B 谓词)。全局保留:
GET 列表(三区并集,跨项目聚合保留清单)+ GET 详情 +
POST /{id}/transfer(公共维护者治理面)。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.report_definition import ReportDefinitionRow

router = APIRouter(prefix="/report-definitions", tags=["report-definitions"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


class ReportDefinitionOut(BaseModel):
    id: int
    name: str
    description: str
    definition: dict
    ownerId: int | None
    # authz W9-2:公共态看 visibility(公共定义有维护者 ownerId ≠ None)
    isPublic: bool
    createdAt: str | None = None

    model_config = {"from_attributes": True}
    # alias 映射
    def __init__(self, **kw):
        kw.setdefault("isPublic",
                      kw.pop("visibility", "private") == "public")
        kw.setdefault("ownerId", kw.pop("owner_id", None))
        kw.setdefault("createdAt", str(kw.pop("created_at", "") or ""))
        super().__init__(**kw)


def _to_out(row: ReportDefinitionRow, public_pid: int | None) -> ReportDefinitionOut:
    # UPC M2:visibility 由项目 kind 派生(私有空间内容 ≠ public;
    # 旧「project_id 非空即 public」口径随真实容器退役)
    is_public = row.project_id == public_pid
    return ReportDefinitionOut(
        id=row.id, name=row.name, description=row.description,
        definition=row.definition, owner_id=row.owner_id,
        visibility=("public" if is_public else "private"),
        isPublic=is_public,
        createdAt=str(row.created_at) if row.created_at else None,
    )


@router.get("")
async def list_definitions(
    user: CurrentUser, db: DbSession,
) -> dict:
    # S1.2:列表三区(私有区属主 ∨ 我所在项目 ∨ 公共项目;无引用分支)
    from ..services.zone import zone_read_clause

    rows = (await db.execute(
        select(ReportDefinitionRow)
        .where(zone_read_clause(ReportDefinitionRow, user.id))
        .order_by(ReportDefinitionRow.id.desc())
    )).scalars().all()
    from ..services.zone import public_project_id as _ppid_rd

    _pub = await _ppid_rd(db)
    return {"items": [_to_out(r, _pub).model_dump() for r in rows]}


async def _get_owned(db: AsyncSession, user, did: int) -> ReportDefinitionRow:
    # 表 B report_definition.read:owner ∨ public_reader(S1.1 项目维度
    # 谓词,async can;修改 = 维护者 / 删除的 public_admin 面在写端点另判)。
    from ._ownership import can

    row = await db.get(ReportDefinitionRow, did)
    if row is None:
        raise HTTPException(404, detail={"code": "not_found",
                                         "message": f"definition not found: {did}"})
    if await can(db, user, "report_definition", "read", row):
        return row
    raise HTTPException(404, detail={"code": "not_found",
                                     "message": f"definition not found: {did}"})


@router.get("/{definition_id}")
async def get_definition(
    user: CurrentUser, db: DbSession, definition_id: int,
) -> dict:
    row = await _get_owned(db, user, definition_id)
    from ..services.zone import public_project_id as _ppid_rd

    return _to_out(row, await _ppid_rd(db)).model_dump()


class TransferIn(BaseModel):
    toUserId: int


@router.post("/{definition_id}/transfer")
async def transfer_definition(
    user: CurrentUser, db: DbSession, definition_id: int,
    body: TransferIn,
) -> dict:
    """S1-e 转移维护者(表 B report_definition.transfer = maintainer ∨
    public_admin;仅公共项目定义,私有定义不适用)。"""
    from ..authz.grants import maintainer_assignable
    from ._ownership import can

    from ..models.user import User
    from ..services import maintenance_transfer as mt
    from ..services.zone import public_project_id

    row = await db.get(ReportDefinitionRow, definition_id)
    if row is None or row.project_id != await public_project_id(db):
        raise HTTPException(404, detail={"code": "not_found",
                                         "message": f"definition not found: {definition_id}"})
    if not await can(db, user, "report_definition", "transfer", row):
        raise HTTPException(404, detail={"code": "not_found",
                                         "message": "not found"})
    # 受让人的资格读表 D「公共行维护者 · 指定」(授权体系切片 2b)
    to_user = await db.get(User, body.toUserId)
    if not maintainer_assignable(to_user, row):
        raise HTTPException(422, detail={
            "code": "transferee_invalid",
            "message": "受让人须为在职、非系统用户(且非当前维护者)"})
    await mt.transfer_maintenance(
        db, obj=row, obj_type="report_definition", to_user=to_user,
        actor=user, obj_name=row.name)
    return {"transferredTo": to_user.id, "definitionId": definition_id}
