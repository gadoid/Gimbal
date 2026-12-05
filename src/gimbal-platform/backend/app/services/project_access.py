"""UPC-03(M1):项目可见性与授权关系解析(v2.10 §6)。

项目列表(GET /projects)、/auth/me、详情与 context、对象读取全部同源,
AC-51 对照的就是这里:

* :func:`visible_projects_clause` —— SQL 可见性谓词(单点):
  private 属主 ∨ normal 成员 ∨ public。**无 Admin+ 全量旁路** —— 平台
  管理员不因平台角色看见他人私有空间(§6 授权矩阵:「Private 其他
  用户(含平台管理员)」全否;§15 /auth/me、/projects 按授权过滤)。
* :func:`can_view_project` —— 逐项目的可见判定,与上面的谓词同口径。
* :func:`relation_of_project` —— 免查成员表的关系投影(私有空间所有权 /
  公共库读者);表 B 的 owner 谓词与私有空间创建门共用本判定。

主体 × 容器的有效权限(§9 ProjectContext.effectivePermissions、
``ProjectOut.behaviors``)不再在这里手写:授权体系切片 1g 起读表 C 的
项目级投影 ``authz.project_behaviors()``,与各端点的门是同一份登记。

对象级权限(场景/套件 CRUD)仍走 routers/_ownership.py 表 B 与行能力位。
"""
from __future__ import annotations

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..models.project import Project, ProjectMember
from . import zone


def relation_of_project(project: Project, user_id: int) -> str | None:
    """免查成员表的同步关系投影(private 所有权 / public_reader);normal
    的成员关系须查角色表,不走这里。表 B owner 谓词与私有空间创建门共用
    本判定(所有权比较单点)。"""
    if project.kind == Project.KIND_PRIVATE:
        return "owner" if project.owner_id == user_id else None
    if project.kind == Project.KIND_PUBLIC:
        return "public_reader"
    return None


async def resolve_content_target(
    db: AsyncSession, user_id: int, project_id: int | None,
) -> Project:
    """内容创建目标解析(UPC M2 归属写入点收敛,§8/§21):所有容器
    资源(场景/套件/报告/集成模板/组合/资产导入)的创建路径统一经此
    解析目标项目 —— 缺省 = 用户**默认私有空间**(§4:每用户恰一个,
    缺省归属是契约规则,不是猜测);显式 id 则经
    ``zone.ensure_can_create_in_project`` 三 kind 统一校验(存在 /
    active / 公共 422 / private 属主 / normal 可写成员)。"""
    if project_id is not None:
        return await zone.ensure_can_create_in_project(db, user_id, project_id)
    from .project_space import get_default_private_project

    proj = await get_default_private_project(db, user_id)
    if proj is None:
        raise zone.ProjectCreateDenied(
            404, "default_space_missing",
            "用户没有默认私有空间(用户初始化未完成或处置中)")
    return proj


def visible_projects_clause(viewer_id: int) -> ColumnElement[bool]:
    """项目可见性 SQL 谓词 —— 列表、/auth/me、详情与对象可见性同源。

    private: 仅所有者可见(默认拒绝;委托授权是未来扩展,§4 可见性行);
    normal:  成员可见(角色任一);
    public:  全员可见(平台授权范围,§6)。
    """
    my_memberships = select(ProjectMember.project_id).where(
        ProjectMember.user_id == viewer_id)
    return or_(
        and_(Project.kind == Project.KIND_PRIVATE,
             Project.owner_id == viewer_id),
        Project.id.in_(my_memberships),
        Project.kind == Project.KIND_PUBLIC,
    )


async def can_view_project(
    db: AsyncSession, user_id: int, project: Project,
) -> bool:
    """对象级可见判定 —— 与 :func:`visible_projects_clause` 同口径(AC-51:
    列表返回的 ID 集合与逐项目读取结果一致;不可见统一 404)。"""
    if project.kind == Project.KIND_PRIVATE:
        return project.owner_id == user_id
    if project.kind == Project.KIND_PUBLIC:
        return True
    return project.id in await zone.my_project_roles(db, user_id)
