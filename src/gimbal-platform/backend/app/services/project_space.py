"""UPC M1:项目容器生命周期服务(§4 私有空间 / §13 用户处置)。

私有空间是真实 Project 容器(UPC-01):每个非系统用户恰一个默认
空间(注册/建号/迁移三入口同事务创建,延迟约束触发器兜底),可另建
多个非默认空间(名称在所有者域内唯一)。所有权由 ``owner_id`` 表达,
不落成员行 —— Owner 是所有权关系,Admin 是授权角色(§6)。
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select
from sqlalchemy import select as sa_select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.project import Project, ProjectMember
from ..models.user import User

if TYPE_CHECKING:                     # 只为类型标注:运行期在函数内取
    from fastapi import HTTPException

# 默认空间名(所有者域内唯一,不与身份挂钩 —— 名称不是身份,§4)
DEFAULT_SPACE_NAME = "默认空间"


async def get_default_private_project(
    db: AsyncSession, user_id: int,
) -> Project | None:
    return (await db.execute(
        select(Project).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == user_id,
            Project.is_default.is_(True),
        ))).scalar_one_or_none()


async def ensure_default_private_project(
    db: AsyncSession, user_id: int, *, name: str = DEFAULT_SPACE_NAME,
) -> Project:
    """幂等保证该用户有默认私有空间(§4:并发幂等,失败事务回滚)。

    查先行挡住重复调用;真正的并发权威是部分唯一索引
    ``uq_projects_private_default``(AC-01)—— 违例在提交时以
    IntegrityError 拒绝,调用方整体回滚。
    """
    existing = await get_default_private_project(db, user_id)
    if existing is not None:
        return existing
    proj = Project(
        name=name, kind=Project.KIND_PRIVATE, owner_id=user_id,
        is_default=True, status=Project.STATUS_ACTIVE, description="",
    )
    db.add(proj)
    await db.flush()
    return proj


async def create_private_space(
    db: AsyncSession, *, owner_id: int, name: str, description: str = "",
) -> Project:
    """额外私有空间(非默认;授权创建 = 所有人可建自己的,§4)。"""
    proj = Project(
        name=name, kind=Project.KIND_PRIVATE, owner_id=owner_id,
        is_default=False, status=Project.STATUS_ACTIVE,
        description=description,
    )
    db.add(proj)
    await db.flush()
    return proj


async def dispose_private_assets(db: AsyncSession, project_ids: list[int]) -> None:
    """删除项目内容(FK 依赖序;§13「删除前生成依赖处置计划」的
    私有空间处置面):方案 → 套件成员 → 套件 → 组合 → 报告定义 →
    集成模板 → 场景(数据集/端点引用/收藏随场景显式收口)。只 flush,
    与调用方同一事务。
    评审二轮 P1-3:历史台账行(资产导入台账/晋升记录)引用项目且非
    级联,又无独立清理入口 —— 不随容器收口则含台账的私有空间在删
    Project 行时撞 NO ACTION FK,用户删除失败。"""
    from sqlalchemy import delete as sa_delete

    from ..models.account_combo import AccountCombo
    from ..models.composer_data_set import ComposerDataSet
    from ..models.composer_run_scheme import ComposerRunScheme
    from ..models.composer_scenario import ComposerScenario
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..models.project_promotion import ProjectPromotion
    from ..models.report_definition import ReportDefinitionRow
    from ..models.scenario_asset_import import ScenarioAssetImport
    from ..models.suite import Suite, SuiteMember
    from ..models.user import User as _U  # noqa: F401  user_stars CASCADE

    if not project_ids:
        return
    await db.execute(sa_delete(ComposerRunScheme).where(
        ComposerRunScheme.project_id.in_(project_ids)))
    await db.execute(sa_delete(SuiteMember).where(
        SuiteMember.project_id.in_(project_ids)))
    await db.execute(sa_delete(Suite).where(
        Suite.project_id.in_(project_ids)))
    # 第四步第一片:执行配置条目对参与者组合的引用
    # (exec_config_combo_refs,fk_exec_config_combo_refs_combo NO ACTION)
    # 先于组合收口 —— 配置行本身在后面才删,不先清关联行这里就撞外键、
    # 整笔处置回滚(引用闸只许引用本项目的组合,范围不会越出这几个空间)
    from ..models.exec_config import ExecConfigComboRef

    await db.execute(sa_delete(ExecConfigComboRef).where(
        ExecConfigComboRef.combo_id.in_(sa_select(AccountCombo.id).where(
            AccountCombo.project_id.in_(project_ids)))))
    await db.execute(sa_delete(AccountCombo).where(
        AccountCombo.project_id.in_(project_ids)))
    await db.execute(sa_delete(ReportDefinitionRow).where(
        ReportDefinitionRow.project_id.in_(project_ids)))
    await db.execute(sa_delete(IntegrationSubscription).where(
        IntegrationSubscription.template_id.in_(select(
            IntegrationTask.id).where(
            IntegrationTask.project_id.in_(project_ids)))))
    await db.execute(sa_delete(IntegrationTask).where(
        IntegrationTask.project_id.in_(project_ids)))
    # 历史台账行随容器显式收口(P1-3;项目没了,幂等键与晋升记录无意义)
    await db.execute(sa_delete(ScenarioAssetImport).where(
        ScenarioAssetImport.project_id.in_(project_ids)))
    await db.execute(sa_delete(ProjectPromotion).where(
        ProjectPromotion.project_id.in_(project_ids)))
    # v2.10 §5:项目执行配置 = 容器配置(project_id NO ACTION FK,
    # 0070 起)—— 随容器显式收口,个人行(principal_id)不受影响。
    # Q04:迁出本空间的场景(publicize / transfer)里可能还有方案固定着
    # 这里的配置 —— 先解离固定(NULL + revision + 1),再删配置行
    from ..models.exec_config import ExecConfig
    from ..services.exec_config import release_scheme_pins
    await release_scheme_pins(db, project_ids=project_ids)
    await db.execute(sa_delete(ExecConfig).where(
        ExecConfig.project_id.in_(project_ids)))
    # 场景的三个 NO ACTION 引用者先收口,再删场景本体
    from ..models.permission import UserStar
    from ..models.scenario_endpoint_ref import ScenarioEndpointRef

    scen_ids = sa_select(ComposerScenario.scenario_id).where(
        ComposerScenario.project_id.in_(project_ids)).scalar_subquery()
    await db.execute(sa_delete(ScenarioEndpointRef).where(
        ScenarioEndpointRef.scenario_id.in_(scen_ids)))
    await db.execute(sa_delete(ComposerDataSet).where(
        ComposerDataSet.scenario_id.in_(scen_ids)))
    # §20.2:方案行(含默认方案,场景创建即生)先于场景本体删除
    # —— fk_scheme_scenario_zone 为 NO ACTION
    from ..models.composer_run_scheme import ComposerRunScheme

    await db.execute(sa_delete(ComposerRunScheme).where(
        ComposerRunScheme.scenario_id.in_(scen_ids)))
    await db.execute(sa_delete(UserStar).where(
        UserStar.scenario_id.in_(scen_ids)))
    await db.execute(sa_delete(ComposerScenario).where(
        ComposerScenario.project_id.in_(project_ids)))


async def dispose_private_containers(db: AsyncSession, user_id: int) -> int:
    """用户删除处置(§13「仅处置其私有容器及主体资源」):先清空各私有
    空间内容(依赖处置计划),再删容器本身。成员行不可能存在(private
    不落成员行,触发器钉死)。"""
    pids = (await db.execute(
        select(Project.id).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == user_id))).scalars().all()
    if not pids:
        return 0
    await dispose_private_assets(db, list(pids))
    res = await db.execute(
        delete(Project).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == user_id))
    return int(res.rowcount or 0)


def _valid_admin_conds(
    project_id: int | None = None, exclude_user_id: int | None = None,
) -> list:
    """「有效项目管理员行」的口径(与触发器 project_member_admin_invariant
    同一条):role=admin ∧ 用户在场 ∧ is_active ∧ 非系统用户。``exclude_user_id``
    = 把这个人的 admin 行视作不存在(问的是「拿掉他之后还剩几名」)。"""
    conds = [
        ProjectMember.role == ProjectMember.ROLE_ADMIN,
        User.is_active.is_(True),
        User.is_system.is_(False),
    ]
    if project_id is not None:
        conds.append(ProjectMember.project_id == project_id)
    if exclude_user_id is not None:
        conds.append(ProjectMember.user_id != exclude_user_id)
    return conds


async def count_valid_admins(
    db: AsyncSession, project_id: int, *, exclude_user_id: int | None = None,
) -> int:
    """项目有效管理员数(口径见 :func:`_valid_admin_conds`)。"""
    conds = _valid_admin_conds(project_id, exclude_user_id)
    return (await db.execute(
        select(func.count()).select_from(ProjectMember)
        .join(User, User.id == ProjectMember.user_id)
        .where(*conds))).scalar_one()


async def valid_admin_ids_by_project(
    db: AsyncSession, project_ids: list[int],
) -> dict[int, set[int]]:
    """多个项目各自的有效管理员(用户 id;授权看板的用户 / 项目授权画像用)。

    口径同 :func:`count_valid_admins`,一条查询,不逐项目打库。给的是集合而
    不是计数:看板要标的是「**他**是不是唯一有效的项目管理员」—— 只数个数
    会把已停用的管理员行也标成末位(项目里恰好只剩一名有效管理员时)。
    没有有效管理员的项目不出现在结果里(调用方按空集取)。"""
    if not project_ids:
        return {}
    rows = await db.execute(
        select(ProjectMember.project_id, ProjectMember.user_id)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id.in_(project_ids),
               *_valid_admin_conds()))
    valid: dict[int, set[int]] = {}
    for project_id, user_id in rows:
        valid.setdefault(project_id, set()).add(user_id)
    return valid


async def projects_where_sole_valid_admin(
    db: AsyncSession, user_id: int,
) -> list[int]:
    """该用户是**唯一**有效 admin 的活跃 normal 项目(§13:最后一个
    有效管理员离职前必须交接或归档)。停用用户的 409 预检数据源 ——
    DB 侧延迟约束触发器(0067)是权威,这里负责把 IntegrityError 翻译成
    人话 409。只看活跃项目、只认「该用户本人仍是有效管理员」:停用可逆
    (重新启用该账号,项目自动恢复可管理),不必为归档项目拦停用。"""
    pids = (await db.execute(
        select(Project.id).where(
            Project.kind == Project.KIND_NORMAL,
            Project.status == Project.STATUS_ACTIVE,
            Project.id.in_(select(ProjectMember.project_id).where(
                ProjectMember.role == ProjectMember.ROLE_ADMIN,
                ProjectMember.user_id == user_id)),
        ))).scalars().all()
    return [pid for pid in pids
            if await count_valid_admins(db, pid) == 1]


async def projects_losing_last_admin(
    db: AsyncSession, user_id: int,
) -> tuple[list[int], list[int]]:
    """把该用户拿掉后不再有有效管理员的普通项目,``(活跃, 归档)`` 两份
    id。删除用户的 409 预检数据源。

    与 :func:`projects_where_sole_valid_admin` 的两点差别,都来自「删除
    不可逆、停用可逆」:

    * 归档项目也算。归档项目失去最后一名管理员后,没有人能恢复它
      (恢复要项目管理员),也没有人能删除它(平台 admin 对项目管理面无
      旁路),内容永久冻结在库里。修前删除与停用的预检都只看活跃项目,
      这是清理时补上的。
    * 该用户已停用时也算。他的 admin 行已不算「有效」,但只要人还在,
      重新启用他就还能把项目救回来;删掉就不能了。

    删除管线中的项目(deleting / delete_failed)不算 —— 它们正在消失。
    DB 触发器(0067)只覆盖活跃项目,归档项目全靠这里。"""
    pids = (await db.execute(
        select(Project.id, Project.status).where(
            Project.kind == Project.KIND_NORMAL,
            Project.status.in_((Project.STATUS_ACTIVE, Project.STATUS_ARCHIVED)),
            Project.id.in_(select(ProjectMember.project_id).where(
                ProjectMember.role == ProjectMember.ROLE_ADMIN,
                ProjectMember.user_id == user_id)),
        ))).all()
    active: list[int] = []
    archived: list[int] = []
    for pid, status in sorted(pids):
        if await count_valid_admins(db, pid, exclude_user_id=user_id) == 0:
            (archived if status == Project.STATUS_ARCHIVED else active).append(pid)
    return active, archived


# ── 私有空间转移(§4:所有权由 owner_id 表达;属主在位时唯一的换属主入口)──

#: 转移时原属主订阅的暂停原因:与成员移除 / 项目归档同一枚举 —— 原属主
#: 对模板已不可见,恢复路径同样是「重新确认」,而他已经做不了
TRANSFER_PAUSE_REASON = "made_private"
TRANSFER_PAUSE_MESSAGE = (
    "空间已转移给他人,执行已暂停;原属主不再持有这个空间的订阅")
#: 被作废的回调行、被解绑的令牌记在 last_error / 审计 detail 里的原因
TRANSFER_VOID_REASON = "space_transferred"
#: 默认位让位写进 ``project.default_switched`` 审计的原因
TRANSFER_DEFAULT_REASON = "space_transfer"

#: 转移的加锁次序(三步都排在前一步之后;与其它写端点之间靠项目行锁串行):
#:
#: 1. 操作者与受让人的用户行,按 id 升序 ``FOR NO KEY UPDATE``
#:    (:func:`lock_transfer_parties`)。挡的是这两行上的**写入**(停用、删除、
#:    改资料)—— 它们排在转移之后;不挡外键引用(别处往这两个人名下写内容
#:    不需要等)。操作者自己的行一并锁:删除用户的入口先锁目标行,两笔操作
#:    不会各拿一份转移前的清单往下做。
#: 2. 属主名下**全部**私有空间行,按 id 升序 ``FOR UPDATE``
#:    (:func:`lock_transfer_parties`)。接替的默认空间从这份锁住的集合里选;
#:    并发的设为默认 / 归档 / 删除空间先等这里放锁。管不到的是属主在转移
#:    期间新建空间 —— 新空间不是默认,不影响接替选择。
#: 3. 标准的写锁内重验(``lock_project_write``,端点自己调):锁内重读属主
#:    与状态。
#:
#: 空间名的唯一性以 ``uq_projects_name_private`` 为权威:受让人自己新建同名
#: 空间不受上面任何一把锁管,转移里的预检只为了给出友好的错误。


async def lock_transfer_parties(
    db: AsyncSession, proj: Project, actor: Any, to_user_id: int,
) -> User:
    """私有空间转移的加锁前半段:锁两边的用户行与属主的全部私有空间行,
    锁内复查受让人。返回受让人。

    调用方已过门(可见性 / 容器 / 权限 / 生命周期)。本函数只加锁与判定,
    不写任何行;随后的 :func:`transfer_private_space` 依赖这里持有的锁。"""
    from fastapi import HTTPException, status

    actor_id, target_id = int(actor.id), int(to_user_id)
    if target_id == actor_id:
        raise _transfer_to_invalid()

    # ── 1. 用户行(操作者 + 受让人,升序)──
    users = (await db.execute(
        select(User).where(User.id.in_((actor_id, target_id)))
        .order_by(User.id).with_for_update(key_share=True))).scalars().all()
    target = next((u for u in users if u.id == target_id), None)
    if target is None or not target.is_active or bool(target.is_system):
        raise _transfer_to_invalid()

    # ── 2. 属主名下全部私有空间行(升序)──
    spaces = (await db.execute(
        select(Project).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == actor_id)
        .order_by(Project.id).with_for_update())).scalars().all()
    if proj.id not in {p.id for p in spaces}:
        # 过门之后、锁到手之前被另一次转移转走:原属主已看不见它,与不可见同口径
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"project not found: {proj.id}"})
    return target


async def transfer_private_space(
    db: AsyncSession, proj: Project, actor: Any, target: User,
) -> dict[str, Any]:
    """把属主的一个私有空间整体转移给另一名用户(加锁次序见本段开头)。

    **一个事务,调用方提交**:下面每一步都只在调用方的事务里写,任何一步
    失败整体回滚,不留中间状态。前置:调用方已过门、已调
    :func:`lock_transfer_parties`(两边的用户行与属主的空间集合在本事务
    里锁着)、已调 ``lock_project_write``(锁内重读过属主与状态)。

    空间里的内容留在原地(项目不变),只把**原属主名下**的行改挂到受让人
    名下(场景连同属主显示名、场景集、报告定义、集成模板);原属主在这个
    空间里的运行面一并收口:模板上的令牌绑定与回调地址覆盖清掉、他的订阅
    暂停、名下非终态执行置取消位、没投递的回调行作废、他发起的、原件在此
    空间的未决加入申请撤回;他的最近访问记录删掉。

    返回摘要(各项计数,另带 ``openExecutionIds``):审计写它,调用方在提交
    失败时据它撤回取消提示。"""
    from fastapi import HTTPException, status
    from sqlalchemy import delete as sa_delete
    from sqlalchemy import update as sa_update

    from ..models.access_token import AccessToken
    from ..models.composer_scenario import ComposerScenario
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..models.permission import AuditLog
    from ..models.project_promotion import ProjectPromotion
    from ..models.recent_visit import RecentVisit
    from ..models.report_definition import ReportDefinitionRow
    from ..models.suite import Suite
    from .execution_queue import withdraw_cancel_hint
    from .integration_dispatch import open_execution_ids, request_execution_cancel_in_tx
    from .notifications import create_notification
    from .project_promotion import revoke_grants
    from .webhook_outbox import void_pending_of_subscriptions

    old_owner_id, target_id = int(proj.owner_id), int(target.id)
    target_label = target.display_name or target.username
    actor_label = actor.display_name or actor.username
    pid = proj.id

    # ── 端点自己的两项约束:先判后写(都在锁内,判完到写入之间不会变)──
    # 默认位排在前:它说的是属主自己名下的事(没有接替就怎么都转不成),
    # 名字冲突还要受让人去改名 —— 两条同时成立时先报属主自己能修的那条
    from .project_disposal import default_replacement_id, switch_default_away

    switching = bool(proj.is_default)
    if switching and await default_replacement_id(db, proj) is None:
        raise _default_space_protected()
    clash = (await db.execute(
        select(Project.id).where(
            Project.kind == Project.KIND_PRIVATE,
            Project.owner_id == target_id,
            Project.name == proj.name).limit(1))).first()
    if clash is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "project_name_taken",
                    "message": f"受让人名下已有同名的私有空间:{proj.name}"})

    # ── 默认位:转出的是默认空间 → 先切到接替空间(同一事务;之后任何
    #    一步失败整体回滚,默认位跟着回去)──
    replacement = None
    if switching:
        replacement = await switch_default_away(
            db, proj, actor, reason=TRANSFER_DEFAULT_REASON)
        if replacement is None:
            # 接替者取自本事务锁住的空间集合,上面判过就还在;真没了(锁管不到
            # 的新建 / 改状态之外的情形)仍按保护闸拒绝,不让属主失去默认空间
            raise _default_space_protected()

    # ── 空间属主与内容属主(内容留在原地;只改原属主名下的行)──
    proj.owner_id = target_id

    def _reassign(model):
        return sa_update(model).where(
            model.project_id == pid, model.owner_id == old_owner_id
        ).values(owner_id=target_id)

    n_scen = int((await db.execute(
        _reassign(ComposerScenario).values(owner_name=target_label))).rowcount or 0)
    n_suite = int((await db.execute(_reassign(Suite))).rowcount or 0)
    n_rd = int((await db.execute(_reassign(ReportDefinitionRow))).rowcount or 0)

    # ── 集成模板:改属主,清令牌绑定与回调地址覆盖(令牌是原属主的问责
    #    主体,不随空间走;受让人要用回调就自己绑)──
    tpls = (await db.execute(
        select(IntegrationTask).where(IntegrationTask.project_id == pid)
        .order_by(IntegrationTask.id))).scalars().all()
    tpl_ids = [t.id for t in tpls]
    unbound: list[tuple[int, int, str]] = []
    for tpl in tpls:
        if tpl.owner_id == old_owner_id:
            tpl.owner_id = target_id
        if tpl.token_id is not None:
            unbound.append((tpl.id, tpl.token_id, tpl.name))
            tpl.token_id = None
            tpl.callback_path_override = None

    # ── 原属主在这些模板上的订阅:暂停(已暂停的不覆盖真实成因),
    #    名下非终态执行收集起来 ──
    subs: list[IntegrationSubscription] = []
    if tpl_ids:
        subs = list((await db.execute(
            select(IntegrationSubscription)
            .where(IntegrationSubscription.template_id.in_(tpl_ids),
                   IntegrationSubscription.holder_id == old_owner_id)
            .order_by(IntegrationSubscription.id).with_for_update())
        ).scalars().all())
    paused = 0
    open_ids: list[int] = []
    for sub in subs:
        if sub.state in ("idle", "running"):
            sub.state = "paused"
            sub.paused_reason = TRANSFER_PAUSE_REASON
            sub.last_error = TRANSFER_PAUSE_MESSAGE[:500]
            paused += 1
        ids = await open_execution_ids(db, sub.id)
        if ids:
            # 在飞腿:清 due 不回调度;running_since 保留到收口
            sub.next_run_at = None
            open_ids.extend(ids)

    # ── 从置取消位起到返回都在 try 里:取消提示先于提交写进了进程,这一笔
    #    没成就把提示撤回去(提交本身失败由调用方据 openExecutionIds 撤)──
    try:
        canceled = 0
        for ex_id in open_ids:
            out = await request_execution_cancel_in_tx(
                db, ex_id, source="revocation")
            if out is not None and (out["cancel_requested"] or out["requeued"]):
                canceled += 1

        # ── 没投递的回调行:按这批模板的订阅作废(不按令牌;已领取未回写的
        #    那几条会照常发出,库里记为已作废,之后不再重试)──
        all_sub_ids: list[int] = []
        if tpl_ids:
            all_sub_ids = list((await db.execute(
                select(IntegrationSubscription.id).where(
                    IntegrationSubscription.template_id.in_(tpl_ids))
            )).scalars().all())
        voided = (await void_pending_of_subscriptions(
            db, all_sub_ids, reason=TRANSFER_VOID_REASON)
            if all_sub_ids else 0)

        # ── 原属主发起的、原件在此空间的未决加入申请:撤回。这里收掉的是
        #    已提交的那些;与转移同一瞬间创建的在途申请行锁拦不住,由批准
        #    时的复核兜住(execute_promotion_copy:原件须仍在申请人名下)──
        withdrawn = 0
        pendings = list((await db.execute(
            select(ProjectPromotion)
            .where(ProjectPromotion.applicant_id == old_owner_id,
                   ProjectPromotion.status == "pending")
            .order_by(ProjectPromotion.id).with_for_update())
        ).scalars().all())
        for promo in pendings:
            here = False
            if promo.kind == "scenario":
                here = (await db.execute(
                    select(ComposerScenario.id).where(
                        ComposerScenario.scenario_id == promo.source_id,
                        ComposerScenario.project_id == pid).limit(1))
                ).first() is not None
            elif promo.kind == "suite" and str(promo.source_id).isdigit():
                here = (await db.execute(
                    select(Suite.id).where(
                        Suite.id == int(promo.source_id),
                        Suite.project_id == pid).limit(1))).first() is not None
            if not here:
                continue
            promo.status = "withdrawn"
            await revoke_grants(db, promo.id)
            withdrawn += 1

        # ── 原属主对这个空间的最近访问 ──
        visits = int((await db.execute(
            sa_delete(RecentVisit).where(
                RecentVisit.principal_id == old_owner_id,
                RecentVisit.project_id == pid))).rowcount or 0)

        # ── 审计(严格:随事务一起成败)与通知(同事务落库,不提交)──
        token_names: dict[int, str] = {}
        if unbound:
            token_names = dict((await db.execute(
                select(AccessToken.id, AccessToken.name).where(
                    AccessToken.id.in_([k for _t, k, _n in unbound]))
            )).all())
        db.add(AuditLog(
            actor_id=old_owner_id, actor_name=actor_label,
            action="project.transferred", resource_type="project",
            resource_id=str(pid),
            detail={
                "name": proj.name, "fromUserId": old_owner_id,
                "toUserId": target_id, "toUserName": target_label,
                "defaultSwitchedTo": (replacement.id if replacement is not None
                                      else None),
                "scenarios": n_scen, "suites": n_suite,
                "reportDefinitions": n_rd, "templates": len(tpls),
                "unboundTokens": [{"templateId": t, "tokenId": k}
                                  for t, k, _name in unbound],
                "subscriptionsPaused": paused,
                "executionsCancelRequested": canceled,
                "callbacksVoided": voided, "promotionsWithdrawn": withdrawn,
                "recentVisitsDeleted": visits}))
        for tpl_id, token_id, tpl_name in unbound:
            db.add(AuditLog(
                actor_id=old_owner_id, actor_name=actor_label,
                action="token.task.unbind", resource_type="integration",
                resource_id=str(tpl_id),
                detail={"task": tpl_id, "task_name": tpl_name,
                        "token": token_id,
                        "token_name": token_names.get(token_id),
                        "reason": TRANSFER_VOID_REASON}))
        await create_notification(
            db, user_id=target_id, type_="resource_transferred",
            title=f"私有空间「{proj.name}」已转移给你",
            body=f"{actor_label} 把私有空间「{proj.name}」转移给了你,"
                 f"其中的内容归你所有;集成任务需要你重新确认订阅才会执行。",
            link=f"/projects/{pid}", resource_type="project",
            resource_id=str(pid),
            payload={"projectId": pid, "fromUserId": old_owner_id},
            commit=False)
        await db.flush()
    except BaseException:            # 没成:提示随权威位一起撤回(见上)
        for ex_id in open_ids:
            withdraw_cancel_hint(ex_id)
        raise
    return {
        "toUserId": target_id, "toUserName": target_label,
        "defaultSwitchedTo": replacement.id if replacement is not None else None,
        "scenarios": n_scen, "suites": n_suite, "reportDefinitions": n_rd,
        "templates": len(tpls), "unboundTokens": len(unbound),
        "subscriptionsPaused": paused, "executionsCancelRequested": canceled,
        "callbacksVoided": voided, "promotionsWithdrawn": withdrawn,
        "recentVisitsDeleted": visits, "openExecutionIds": list(open_ids),
    }


def _default_space_protected() -> HTTPException:
    from fastapi import HTTPException, status

    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "default_space_protected",
                "message": "默认私有空间不可转移:没有可接替的活跃"
                           "私有空间(§4 每用户须恰一默认);先把另一个"
                           "空间设为默认,或先创建一个"})


def _transfer_to_invalid() -> HTTPException:
    from fastapi import HTTPException, status

    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={"code": "transfer_to_invalid",
                "message": "受让人须为在职、非系统用户,且不能是本人"})
