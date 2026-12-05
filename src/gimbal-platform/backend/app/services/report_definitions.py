"""报告定义服务面(切片 7 服务抽取;计划 §切片 7)。

全局 ``/report-definitions`` 路由与项目作用域 ``/projects/{id}/
report-definitions`` 薄路由共用同一套读写核心(D6:项目作用域 API 是
唯一正式契约;全局写面随切片 12 调用方迁移退役)。本模块职责:

* **归属 = 路径项目**(创建时确定,三类项目同一路径):项目作用域下
  不存在 ``public`` 标志翻转归属的旧写法 —— 请求体带归属键一律 422
  (``path_body_conflict``),路径与源归属不符 404。
* **项目级的事实不在本模块判**(授权体系切片 1d):主体在这个容器里
  有没有资格做这一类事(表 C 的 ``content.create`` / ``content.write`` /
  ``content.delete``;公共库上创建另取 ``public.govern``)与生命周期由
  路由层的统一门 ``authz.gates.require_project`` 判过,三个写核心只由
  它调用 —— 此前的容器面预检(公共 = Admin+ / 私有 = 属主 / 普通 =
  可写角色 + 状态 409)随之退役。
* **行级谓词**仍在本模块:公共库的编辑 / 撤下由维护者承担(下架另有
  Admin+ steward),求值统一走 ``routers._ownership.can``,本模块不重复
  登记谓词。
* **错误契约**(项目作用域统一,计划 §切片 7):对象不存在或不属于
  路径项目 → 404 ``not_found``;公共库上非维护者改 / 删 → 403
  ``not_maintainer``;定义不符合 M2 → 422 ``report_definition_invalid``。
  项目级的拒绝码(``behavior_forbidden`` / ``project_not_active`` /
  ``capability_forbidden``)由统一门给。

公开定义的维护者转移沿用全局 ``/report-definitions/{id}/transfer`` 治理
入口(与场景、套件同列),本模块不设转移面。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.project import Project
from ..models.report_definition import ReportDefinitionRow


class ReportFaceError(Exception):
    """报告定义域业务违例(路由层映射 HTTP;``status`` + ``code``)。"""

    def __init__(self, status: int, code: str, message: str,
                 detail: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail or {}


def _err(status: int, code: str, message: str,
         detail: dict | None = None) -> ReportFaceError:
    return ReportFaceError(status, code, message, detail)


def validate_m2(definition: dict, name: str) -> None:
    """M2 §6:保存时按平台生成物(app/schemas/_m2)校验报告定义。

    name 是 M2 必填但存在行的列上 —— 校验时补入,不回写定义。
    (自 routers.report_definitions 抽取;全局写面同源。)"""
    from pydantic import ValidationError

    from ..schemas._m2 import ReportDefinition
    try:
        ReportDefinition.model_validate({**definition, "name": name})
    except ValidationError as e:
        raise _err(
            422, "report_definition_invalid",
            f"报告定义不符合 M2 ReportDefinition: {e}") from e


async def list_in_project(
    db: AsyncSession, user: Any, proj: Project,
) -> list[ReportDefinitionRow]:
    """项目内定义列表(读面 = 表 B read 谓词 ≡ 项目可见性:私有属主 /
    普通成员 / 公共全员;上游项目可见性闸已 404 不可见者)。"""
    return list((await db.execute(
        select(ReportDefinitionRow)
        .where(ReportDefinitionRow.project_id == proj.id)
        .order_by(ReportDefinitionRow.id.desc())
    )).scalars().all())


async def create_in_project(
    db: AsyncSession, user: Any, proj: Project, *,
    name: str, description: str, definition: dict,
) -> ReportDefinitionRow:
    """项目内创建(归属 = 路径项目,创建时确定)。资格由统一门判过(表 C
    content.create;公共库 public.govern)。定义先过 M2 保存面校验;
    维护者(owner_id)= 创建者(公共定义同 W9-2:建维护者)。"""
    validate_m2(definition, name)
    row = ReportDefinitionRow(
        name=name, description=description, definition=definition,
        owner_id=user.id, project_id=proj.id)
    db.add(row)
    await db.flush()
    return row


async def _load_in_project(
    db: AsyncSession, user: Any, proj: Project, definition_id: int,
) -> ReportDefinitionRow:
    """行装载 + 路径归属一致性:不存在或**不属于路径项目**统一 404
    (§9 路由规则:路径与源归属不符拒绝;不泄露他项目行存在性)。"""
    row = await db.get(ReportDefinitionRow, definition_id)
    if row is None or row.project_id != proj.id:
        raise _err(404, "not_found",
                   f"definition not found: {definition_id}")
    return row


async def get_in_project(
    db: AsyncSession, user: Any, proj: Project, definition_id: int,
) -> ReportDefinitionRow:
    """详情(读面):路径项目可见 ⇒ 表 B read 必命中(owner/member/
    public_reader 与可见性谓词同集),行装载即判。"""
    return await _load_in_project(db, user, proj, definition_id)


async def _require_row_write(
    db: AsyncSession, user: Any, row: ReportDefinitionRow, *, verb: str,
) -> None:
    """行级写判定(表 B ``report_definition`` 的 write / delete):公共库上
    由维护者承担,下架另有 Admin+(steward);其余 403 ``not_maintainer``
    (§21:行可见但无操作权 403,不以 404 掩盖)。项目级的事实(容器
    类型、可写角色、生命周期)由路由层的统一门判过,这里不重复。"""
    from ..routers._ownership import can

    if not await can(db, user, "report_definition", verb, row):
        raise _err(403, "not_maintainer",
                   "公共定义的编辑/撤下属维护者与平台治理面(§6 维护授权)")


async def update_in_project(
    db: AsyncSession, user: Any, proj: Project, definition_id: int, *,
    name: str | None, description: str | None, definition: dict | None,
) -> ReportDefinitionRow:
    """项目内更新(PUT):定义属于路径项目 + 表 B write。显式 None 语义与
    全局面一致(未传 = 不改)。"""
    row = await _load_in_project(db, user, proj, definition_id)
    await _require_row_write(db, user, row, verb="write")
    if name is not None:
        row.name = name
    if description is not None:
        row.description = description
    if definition is not None:
        validate_m2(definition, row.name)
        row.definition = definition
    await db.flush()
    return row


async def delete_in_project(
    db: AsyncSession, user: Any, proj: Project, definition_id: int,
) -> None:
    """项目内删除:表 B delete(维护者与 Admin+ 可撤下;普通项目可写
    角色与私有空间属主的资格由统一门判过)。"""
    row = await _load_in_project(db, user, proj, definition_id)
    await _require_row_write(db, user, row, verb="delete")
    await db.delete(row)
    await db.flush()
