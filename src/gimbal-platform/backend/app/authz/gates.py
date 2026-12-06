"""统一门(授权体系实现方案 §4.3):项目级闸只此一处。

``require_project()`` 是项目面上带行为键的端点的入口,顺序固定:

    可见性 404 → 容器不适用 409 → 能力门 403 → 权限 403 → 生命周期 409

* 可见性与列表同源(``project_access.can_view_project``),不可见统一 404,
  不泄露私有空间的存在性。
* 「容器不适用」是端点自己登记的资源约束(公共项目不可修改、私有 / 公共
  项目没有成员……)。它与主体无关 —— 人人都不可能做成,所以排在权限之前,
  对谁都回同一个 409(方案 §3.4:资源约束由端点判,返回 409)。
* 能力门沿用 ``capability_forbidden`` 契约(§7 矩阵,模块关闭)。
* 权限步读表 C:直接命中放行;拒绝回 403 ``behavior_forbidden``,带
  ``behavior`` 键,与 ``capability_forbidden`` 同形。落进行级管辖
  (``ROW``)是调用方的编程错误,即刻 ``ValueError`` —— 行级管辖的主体没有
  项目级门槛可判,放过去等于没判;行上的操作权由行级谓词(表 B)判。
  例外是调用方带着 ``row_ok=True`` 来,表示行级那一段有人负责,门只管
  可见性、容器约束与生命周期。两种来法:行事实在调用前已核对(「待接任
  本人」);或行闸紧随其后(公共库的报告定义改 / 删:门放行后由表 B 判
  维护者,非维护者 403 ``not_maintainer``)。
* 生命周期步读表 C 该键的档:冻结回 409 ``project_not_active``。端点可以
  给一个更具体的码(恢复端点:``project_not_archived``);删除流程中的
  管理面封闭不看这个覆盖,始终是 ``project_not_active``。

与收编前的一处顺序差异(方案 §4.3):旧管理门对删除中的项目先回 409 再
判角色,这里先判权限。效果相同 —— 删除管线第一步已撤掉全部成员行,前
成员本来就 404。

写点的并发保护由 ``lock_project_write()`` 承担:沿用既有锁序(项目行 →
成员行升序),锁内重读角色与状态,再过一遍权限与生命周期。写端点的入口是
:func:`require_project_write`(过门之后立刻锁内重验,选项与 ``require_project``
一一对应);不看生命周期的收缩动作用 :func:`require_qualified_write`。

两样配套,都不是完整的门::func:`permits` 只回答资格(权限步会不会放行,
不抛错),给过了可见性门的读面按资格分流;:func:`require_qualified` 是去掉
能力门与生命周期的三步闸,只给「按写键判资格的预览 / 读面」与收缩动作用,
使用处有允许清单。扩张动作一律走 :func:`require_project`。

本模块不经 ``app.authz`` 包级导出:它依赖 ``services.project_access``,
而后续切片里 ``project_access`` 的投影要反过来读表 C —— 两头都从包级
拿就会成环。调用方直接 ``from ..authz.gates import require_project``。
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.project import Project, ProjectMember
from ..services.project_access import can_view_project
from .behaviors import Bound, ProjectScope, bound, frozen, row_allowed
from .context import AuthzContext
from .subjects import Subject, subject_of

#: 权限步拒绝时的人话。前端把 ``message`` 直接提示给用户,所以不写成
#: 「行为 project.update 不可用」这种给开发者看的话。用语按方案 D11:
#: 项目管理员 / 技术运营,不出现裸的「管理员」。随收编的键补齐。
_DENIAL_HINTS: dict[str, str] = {
    "project.read": "只有项目成员可以查看这个项目",
    "project.update": "只有项目管理员可以修改项目(私有空间为属主)",
    "project.settings": "只有项目管理员可以修改项目设置(私有空间为属主)",
    "project.archive": "只有项目管理员可以归档项目(私有空间为属主)",
    "project.restore": "只有项目管理员可以恢复项目(私有空间为属主)",
    "project.delete": "只有项目管理员且具备技术运营权限(Admin+)可以删除项目"
                      "(私有空间为属主)",
    "member.manage": "只有项目管理员可以管理成员",
    "member.read": "只有项目成员可以查看成员列表",
    "credential.read": "只有项目成员可以查看项目凭证",
    "credential.manage": "只有项目管理员可以维护项目凭证",
    "exec_config.manage": "只有项目管理员可以修改项目执行配置(私有空间为属主)",
    "carry.read": "只有项目成员可以查看项目层 carry",
    "carry.write": "只有项目管理员可以修改项目层 carry(私有空间为属主;"
                   "公共层为技术运营 Admin+)",
    "token.read": "只有项目管理员可以查看项目令牌",
    "token.manage": "只有项目管理员可以维护项目令牌",
    "token.revoke": "只有项目管理员可以吊销项目令牌",
    "token.hold": "只有现任项目管理员可以接任项目令牌负责人",
    "token.holder.decline": "只有被邀请接任的人可以处理这条邀请",
    "public.govern": "公共库的这一面由技术运营(Admin+)维护",
    "promotion.request": "只有项目管理员和项目成员可以发起加入项目",
    "promotion.approve": "只有项目管理员可以裁决加入申请",
    "carry.batch.manage": "只有项目管理员可以管理这个项目的 carry 批"
                          "(私有空间为属主;公共层为技术运营 Admin+)",
    "integration.manage": "只有项目里可写角色的成员可以管理这个项目的"
                          "集成模板(私有空间为属主;公共库为模板维护者)",
    "integration.create": "只有项目里可写角色的成员可以在这个项目里新建"
                          "集成模板(私有空间为属主)",
    "integration.subscribe": "只有项目成员可以订阅、确认或启动这个项目的"
                             "集成模板(私有空间为属主)",
    "integration.subscription.manage": "只有订阅本人可以暂停或退订自己的订阅",
    "content.transfer": "只有维护者(或技术运营 Admin+)能转移公共模板的维护权",
    "content.create": "只有项目管理员和项目成员可以在这里新建内容",
    "content.write": "只有项目管理员和项目成员可以修改这里的内容",
    "content.delete": "只有项目管理员和项目成员可以删除这里的内容",
    "execute": "只有项目成员可以执行",
    "execution.cancel": "只有项目管理员或发起这条执行的成员可以取消它(私有空间为属主)",
    "execution.delete": "只有项目管理员或发起这条执行的成员可以删除它(私有空间为属主)",
}

_CLOSING = (Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED)


def _not_found(project_id: int) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found", "message": f"project not found: {project_id}"})


def behavior_forbidden(behavior: str) -> HTTPException:
    """权限步拒绝的 403。门自己抛;执行记录的取消 / 删除在门外先核对行事实,
    落进行级管辖却不是发起人本人时也用它 —— 同一个码、同一句提示。"""
    return HTTPException(
        status.HTTP_403_FORBIDDEN,
        detail={"code": "behavior_forbidden", "behavior": behavior,
                "message": _DENIAL_HINTS.get(
                    behavior, f"没有在这个项目里执行 {behavior} 的权限")})


def _frozen(project: Project,
            specific: Callable[[str], HTTPException] | None = None) -> HTTPException:
    """生命周期冻结的 409。删除流程中的管理面封闭最具体,不看端点的专用
    码;``specific`` 是端点自己的异常工厂(入参为项目状态),没有就用通用
    的 ``project_not_active``。"""
    if project.status in _CLOSING:
        return HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "project_not_active",
                    "message": "项目正在删除流程中,管理面已封闭"})
    if specific is not None:
        return specific(project.status)
    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "project_not_active",
                "message": f"项目状态为 {project.status},"
                           "归档起禁止管理写入(§13.1)"})


def _who(subject: Any) -> Subject:
    return subject if isinstance(subject, Subject) else subject_of(subject)


def _check_permission(key: str, who: Subject, project: Project,
                      ctx: AuthzContext, *, row_ok: bool = False) -> None:
    verdict = bound(key, who, ProjectScope(project), ctx)
    if verdict is Bound.ROW and not row_ok:
        raise ValueError(
            f"行为 {key} 在{project.kind}项目上由行级管辖,项目级闸无从判起;"
            "行上的操作权由行级谓词判,或核对行事实后传 row_ok=True")
    if verdict is Bound.DENY:
        raise behavior_forbidden(key)


async def require_project(
    db: AsyncSession, subject: Any, project_id: int, key: str, *,
    capability: str | None = None,
    closed: Mapping[str, HTTPException] | None = None,
    frozen_as: Callable[[str], HTTPException] | None = None,
    row_ok: bool = False,
    public_key: str | None = None,
) -> Project:
    """可见性 404 → 容器不适用 409 → 能力门 403 → 权限 403 → 生命周期 409。

    ``subject`` 是 ``User``、``Principal`` 或 :class:`Subject`。
    ``capability`` 是 §7 矩阵里的模块能力名,``None`` 表示不设能力门。
    ``closed`` 是「容器类型 → 异常」:端点在这些容器里根本不适用。
    ``frozen_as`` 是生命周期冻结时的专用异常工厂(入参为项目状态);
    端点在工厂里写字面量的 ``code``,错误码契约扫描才看得见。
    ``row_ok`` 表示键的行级那一段由调用方负责(表 C 的格是 ``row``):
    行事实已在调用前核对,或行闸紧随其后;之后仍过生命周期。
    ``public_key`` 是端点在公共库上另取的键(权限与生命周期两步用它):
    只给表 C 的内容键罩不住的面用 —— 例如报告定义在公共库没有「发布」
    这条路,由平台治理面直接维护,上界是 ``public.govern``。
    """
    who = _who(subject)
    proj = await db.get(Project, project_id)
    if proj is None or not await can_view_project(db, who.id, proj):
        raise _not_found(project_id)
    if closed and proj.kind in closed:
        raise closed[proj.kind]
    if capability is not None:
        from ..policies import capability_enabled

        if capability_enabled(proj.kind, capability) is not True:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail={"code": "capability_forbidden",
                        "message": f"项目类别 {proj.kind} 未开放能力 "
                                   f"{capability}(§7 能力矩阵;模块关闭)"})
    effective = (public_key if public_key is not None
                 and proj.kind == Project.KIND_PUBLIC else key)
    _check_permission(effective, who, proj, await AuthzContext.load(db, who),
                      row_ok=row_ok)
    if frozen(effective, proj.status):
        raise _frozen(proj, frozen_as)
    return proj


async def permits(
    db: AsyncSession, subject: Any, project: Project, key: str, *,
    row_ok: bool = False,
) -> bool:
    """权限步会不会放行:表 C 直接命中为真,拒绝为假。``row_ok`` 与
    :func:`require_project` 同义 —— 行级那一段另有负责时,行级管辖也算放行。

    只回答资格,不看可见性、容器约束、能力门与生命周期,也不抛错。给已经
    过了可见性门、只按资格分流的读面用(列表里谁见全部、详情给谁看)。"""
    who = _who(subject)
    return row_allowed(key, who, ProjectScope(project),
                       await AuthzContext.load(db, who), row_ok=row_ok)


async def require_qualified(
    db: AsyncSession, subject: Any, project_id: int, key: str, *,
    closed: Mapping[str, HTTPException] | None = None,
    row_ok: bool = False,
) -> Project:
    """可见性 404 → 容器不适用 → 权限 403。不看能力门与生命周期。

    给两类端点用,不拿它绕开生命周期做扩张动作:

    * **按写键判资格的读面 / 预览**:析出分析是发起加入前的预览,资格与
      发起相同(可写成员),但预览不落库,归档项目上仍可看;Carry 批的
      详情只有管得了这层 carry 的人读得到,读归档项目的批次不因此 409。
    * **收缩动作**:表 C 还没给它单列「收缩」档的键 —— 加入申请的驳回,
      资格同裁决键 ``promotion.approve``,归档后仍可驳回;集成模板的
      「只解绑令牌」,资格同 ``integration.manage``,归档项目上照常可做。

    ``row_ok`` 与 :func:`require_project` 同义(公共库的格是 ``row`` 的键,
    行级那一段另有负责时才放行)。

    使用处登记在 ``tests/test_authz_gates.py`` 的允许清单里(只减不增)。"""
    who = _who(subject)
    proj = await db.get(Project, project_id)
    if proj is None or not await can_view_project(db, who.id, proj):
        raise _not_found(project_id)
    if closed and proj.kind in closed:
        raise closed[proj.kind]
    _check_permission(key, who, proj, await AuthzContext.load(db, who),
                      row_ok=row_ok)
    return proj


async def lock_project_write(
    db: AsyncSession, subject: Any, project: Project, key: str, *,
    target_user_id: int | None = None,
    frozen_as: Callable[[str], HTTPException] | None = None,
    row_ok: bool = False, public_key: str | None = None,
    lifecycle: bool = True,
) -> None:
    """写点的锁内重验:先锁项目行,再按 ``user_id`` 升序锁操作者与目标
    成员行;锁内重读角色与状态,重新过权限与生命周期两步。

    评审二轮 P1-7:操作者自己的成员行加行锁,与并发的降级 / 移除串行 ——
    锁前读到的角色在写入点可能已经作废。P2-8:带上目标行并按 id 排序,
    两名管理员互改时不会各持己行等对方行(锁环)。P2-5:先锁项目行,把
    同项目的成员写全序化,并发自降级不会双双越过末位管理员保护。

    会话缓存的角色表是锁前读的,这里不能用;角色一律取锁内的行。表 C 的
    ``o`` 读项目行上的属主、``pa`` 读主体的平台角色,锁内的这份最小上下文
    只为角色类谓词(``mem`` / ``con`` / ``pad`` / ``pr``)给角色。

    ``row_ok`` 与 ``public_key`` 跟 :func:`require_project` 同义:锁内求值
    的必须是门外那一次的同一个有效键、同一副行级口径。``lifecycle=False``
    只重验资格、不看状态 —— 给不看生命周期的收缩动作用(与
    :func:`require_qualified` 配对)。"""
    who = _who(subject)
    await db.refresh(project, with_for_update=True)
    roles: dict[int, str] = {}
    if project.kind == Project.KIND_NORMAL:
        ids = {who.id} | ({target_user_id} if target_user_id else set())
        rows = (await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project.id,
                ProjectMember.user_id.in_(ids)).order_by(
                ProjectMember.user_id).with_for_update())).scalars().all()
        mine = next((r for r in rows if r.user_id == who.id), None)
        if mine is None:
            raise _not_found(project.id)     # 锁前锁后之间被移出:与不可见同口径
        roles[project.id] = mine.role
    effective = (public_key if public_key is not None
                 and project.kind == Project.KIND_PUBLIC else key)
    _check_permission(effective, who, project, AuthzContext(
        project_roles=roles, private_project_ids=frozenset(), public_project_id=None),
        row_ok=row_ok)
    if lifecycle and frozen(effective, project.status):
        raise _frozen(project, frozen_as)


async def require_project_write(
    db: AsyncSession, subject: Any, project_id: int, key: str, *,
    capability: str | None = None,
    closed: Mapping[str, HTTPException] | None = None,
    frozen_as: Callable[[str], HTTPException] | None = None,
    row_ok: bool = False,
    public_key: str | None = None,
    target_user_id: int | None = None,
) -> Project:
    """写端点的入口::func:`require_project` 过门之后立刻
    :func:`lock_project_write`(同一组选项)。锁外的判定只是预检,写点的
    授权以锁内重读的角色与状态为准;锁持有到请求的事务结束,处理函数在
    这之后才装载行、判端点自己的约束、写。

    锁排在过门之后、其余判定之前:门外的拒绝不占锁;过了门就算之后被
    端点自己的约束挡下,也只多持有一小会儿。处理函数若中途 ``commit``
    (提交即释放锁),落库那次写之前要再调一次 :func:`lock_project_write`。

    使用处由 ``tests/test_authz_write_lock_guard.py`` 盯着:经统一门的写
    端点要么到这里(或自己接锁),要么在尚未覆盖的清单里,清单只减不增。"""
    proj = await require_project(
        db, subject, project_id, key, capability=capability, closed=closed,
        frozen_as=frozen_as, row_ok=row_ok, public_key=public_key)
    await lock_project_write(
        db, subject, proj, key, target_user_id=target_user_id,
        frozen_as=frozen_as, row_ok=row_ok, public_key=public_key)
    return proj


async def require_qualified_write(
    db: AsyncSession, subject: Any, project_id: int, key: str, *,
    closed: Mapping[str, HTTPException] | None = None,
    row_ok: bool = False,
) -> Project:
    """:func:`require_qualified` + 锁内重验(只重验资格,不看生命周期)。
    给收缩动作用:表 C 还没给它单列收缩档的键。与 ``require_qualified``
    一样,使用处登记在 ``tests/test_authz_gates.py`` 的允许清单里
    (只减不增)。"""
    proj = await require_qualified(
        db, subject, project_id, key, closed=closed, row_ok=row_ok)
    await lock_project_write(
        db, subject, proj, key, row_ok=row_ok, lifecycle=False)
    return proj
