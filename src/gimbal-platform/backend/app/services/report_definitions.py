"""报告定义服务面(切片 7 服务抽取;计划 §切片 7)。

全局 ``/report-definitions`` 路由与项目作用域 ``/projects/{id}/
report-definitions`` 薄路由共用同一套读写核心(D6:项目作用域 API 是
唯一正式契约;全局写面随切片 12 调用方迁移退役)。本模块职责:

* **归属 = 路径项目**(创建时确定,三类项目同一路径):项目作用域下
  不存在 ``public`` 标志翻转归属的旧写法 —— 请求体带归属键一律 422
  (``path_body_conflict``),路径与源归属不符 404。
* **表 B 勘误后的谓词**:read = owner/member/public_reader(对齐场景
  /套件,Normal 项目成员可读);write/delete = owner/contributor/
  maintainer/public_admin(contributor 为切片 7 补齐)。求值统一走
  ``routers._ownership.can``,本模块不重复登记谓词。
* **错误契约**(项目作用域统一,计划 §切片 7):项目不可见/对象不属于
  路径项目 → 404 ``not_found``;能力门(Public 创建 = 治理面)→ 403
  ``capability_forbidden``;可见但无操作权 → 403(角色域码);归档/
  删除态写 → 409 ``project_not_active``。

公开定义的维护者转移沿用全局 ``/report-definitions/{id}/transfer`` 治理
入口(与场景、套件同列),本模块不设转移面。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.project import Project, ProjectMember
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


async def _assert_write_authority(
    db: AsyncSession, user: Any, proj: Project, *,
    creating: bool,
) -> None:
    """项目作用域写权(表 B write 谓词的容器面预检;行级谓词仍走
    ``can()``):私有 = 属主;普通 = 可写角色(贡献者,项目用户只读
    403);公共 = 治理面(Admin+ —— 新建没有维护者,创建即发布)。
    生命周期:非 active 一律 409(§13.1,创建闸同码)。"""
    if proj.status != Project.STATUS_ACTIVE:
        raise _err(
            409, "project_not_active",
            f"项目状态为 {proj.status},归档起禁止管理写入(§13.1)")
    if proj.kind == Project.KIND_PUBLIC:
        from ..routers._ownership import has_capability

        if not has_capability(user, "ops.write"):
            raise _err(
                403, "capability_forbidden",
                "公共项目报告定义由平台治理面维护(Admin+;§7 发布/维护"
                "权限)")
        return
    if proj.kind == Project.KIND_PRIVATE:
        from .project_access import relation_of_project

        if relation_of_project(proj, user.id) != "owner":
            # 他人私有空间在上游项目可见性闸已 404;此处为直调兜底
            raise _err(404, "not_found",
                       f"project not found: {proj.id}")
        return
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == proj.id,
        ProjectMember.user_id == user.id))).scalar_one_or_none()
    if role is None:
        raise _err(404, "not_found", f"project not found: {proj.id}")
    if role not in ProjectMember.WRITER_ROLES:
        raise _err(
            403, "project_role_readonly",
            "项目用户只能读和执行项目内容,不能维护报告定义")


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
    """项目内创建(归属 = 路径项目,创建时确定)。定义先过 M2 保存面
    校验;维护者(owner_id)= 创建者(公共定义同 W9-2:建维护者)。"""
    await _assert_write_authority(db, user, proj, creating=True)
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
    db: AsyncSession, user: Any, proj: Project, row: ReportDefinitionRow,
    *, verb: str, forbidden_code: str,
) -> None:
    """行级写判定:容器面预检(归档 409)+ 表 B 行谓词;可见但无操作权
    403(角色域码),不再以 404 掩盖(§21:已可见但无操作权 403)。"""
    if proj.status != Project.STATUS_ACTIVE:
        raise _err(
            409, "project_not_active",
            f"项目状态为 {proj.status},归档起禁止管理写入(§13.1)")
    from ..routers._ownership import can

    if await can(db, user, "report_definition", verb, row):
        return
    if proj.kind == Project.KIND_PUBLIC:
        raise _err(403, forbidden_code,
                   "公共定义的编辑/撤下属维护者与平台治理面(§6 维护授权)")
    raise _err(403, "project_role_readonly",
               "项目用户只能读和执行项目内容,不能维护报告定义")


async def update_in_project(
    db: AsyncSession, user: Any, proj: Project, definition_id: int, *,
    name: str | None, description: str | None, definition: dict | None,
) -> ReportDefinitionRow:
    """项目内更新(PUT):定义属于路径项目 + 表 B write(勘误后含
    contributor)。显式 None 语义与全局面一致(未传 = 不改)。"""
    row = await _load_in_project(db, user, proj, definition_id)
    await _require_row_write(db, user, proj, row, verb="write",
                             forbidden_code="not_maintainer")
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
    """项目内删除:表 B delete(owner/contributor/maintainer/public_admin;
    Admin+ 撤公共定义面保留)。"""
    row = await _load_in_project(db, user, proj, definition_id)
    await _require_row_write(db, user, proj, row, verb="delete",
                             forbidden_code="not_maintainer")
    await db.delete(row)
    await db.flush()
