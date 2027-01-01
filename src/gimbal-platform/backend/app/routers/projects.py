"""项目区管理面(UPC M1:v2.10 §4、§6、§9)。

* **创建**:private = 所有人可建自己的空间(§4 额外空间授权创建);
  normal = Admin+(``ops.write``,§4 授权创建)并指定首个项目管理员
  (受让人须在职、非系统用户);public 不可建(部分唯一索引钉死)。
* **可见性**:列表/详情/context 与对象读取共用
  ``services.project_access.visible_projects_clause`` —— 私有空间仅
  所有者可见,**Admin+ 不旁路**(AC-51;§6「Private 其他用户(含
  平台管理员)」全否)。不可见统一 404,不泄露存在性。
* **管理面**(§6/AC-51:与可见性同源,无普通项目旁路):规则在表 C
  (``app/authz/behaviors.py``,授权体系实现方案 §3.4),端点只声明行为键,
  门走 ``authz.gates.require_project`` —— 可见性 404 → 容器不适用 409 →
  能力门 403 → 权限 403 → 生命周期 409。private = 所有者(owner_id,无
  成员行;Admin+ 不旁路);normal = 项目成员管理员(D1:Admin+ 非成员不
  旁路 —— 看不到的项目管理面同样 404);公共项目的治理格只登记给平台
  admin。项目管理员(role=admin)管理本项目成员;**末位项目管理员保护**
  —— 最后一个有效 admin 不能被移除或降级(与 DB 触发器同口径:在职 ∧
  非系统;API 预检同源,不再撞 500)。
* **删除**:private = 所有者,默认空间受专门闸保护(§4);normal =
  项目成员管理员 ∧ Admin+(表 C ``project.delete`` 普通项目列的两个签),
  有内容 409 ``project_not_empty``(不做级联删除);历史台账行(资产
  导入台账/晋升记录)随项目显式清理;公共项目不可删不可改 kind。
* **成员关系**:private/public 不落成员行(触发器钉死);普通成员行
  只增不改权限边界:读面由表 B / zone_read_clause 派生。审计:建/删/
  成员变更入审计(admin 面)。
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz import AuthzContext, project_behaviors, subject_of
from ..authz.gates import lock_project_write, require_project
from ..authz.grants import (
    ADD,
    CHANGE,
    LEAVE,
    PROJECT_ROLE,
    REMOVE,
    MemberActions,
    MemberFacts,
    employed,
    grant_permits,
    grantable_roles,
    member_actions,
    revoke_permits,
)
from ..core.db import get_db
from ..core.deps import CurrentUser, MemberUser
from ..models.project import Project, ProjectMember
from ..models.user import User
from ..policies import capabilities_of_kind
from ..services import notifications as notify_svc
from ..services import project_access
from ..services.entry_flags import entries_of
from ..services.project_join import ROLE_LABELS, supersede_pending
from ..services.project_space import (
    count_valid_admins,
    create_private_space,
    dispose_private_containers,
    lock_transfer_parties,
    transfer_private_space,
)
from ._ownership import has_capability

router = APIRouter(prefix="/projects", tags=["projects"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


class ProjectCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    # UPC §4:private(自己的空间,所有人可建)| normal(Admin+)
    kind: Literal["private", "normal"] = "normal"
    # normal 必填:首个项目管理员;private 不适用(所有者即治理者)
    firstAdminUserId: int | None = Field(default=None, ge=1)


class ProjectPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="before")
    @classmethod
    def _reject_default_env(cls, data: Any) -> Any:
        """切片 7(计划 §切片 7):``defaultEnvironmentId`` 随旧 PATCH
        退役 —— 默认环境唯一写面 = ``PATCH /projects/{id}/settings``。
        旧客户端再带该字段 422 指路,**不静默忽略**(留第二个写面)。"""
        if isinstance(data, dict) and "defaultEnvironmentId" in data:
            raise ValueError(
                "defaultEnvironmentId 已退役:默认环境唯一写面 = "
                "PATCH /projects/{id}/settings(切片 7 契约增量)")
        return data


class MemberIn(BaseModel):
    userId: int = Field(ge=1)
    # M2b Q1:user = 项目用户(只读 + 执行)
    role: Literal["admin", "member", "user"] = "member"


class MemberPatchIn(BaseModel):
    role: Literal["admin", "member", "user"]


class RoleImpactTokenOut(BaseModel):
    id: int
    name: str
    kind: str


class RoleImpactOut(BaseModel):
    """动线评审高#2:角色调整(降级/移除/停用)前的只读影响预览。

    事实来源与写路径同源:令牌 = ``principal_id ∧ kind=project ∧ 未吊销``
    (写侧 notify_holder_lost 同一集合);订阅 = **本项目模板**上该成员的
    ``idle ∧ running``(写侧 pause_instances_of_removed_member 同一谓词
    —— 评审 P1-04 修:此前按用户全局读 idle,跨项目的订阅也被列进来
    (实际不会动),本项目 running 的反而漏掉(移除联动会暂停)。效果按
    ``action`` 算:只有移除才触发订阅联动暂停(评审 P2-01 复评修:修前
    预览不知道操作者要干什么,降级/提升也提示「订阅将暂停」,与写侧
    不符 —— patch 只在令牌负责人失格时提醒换绑,不动订阅);令牌失格
    同理只在离开成员关系(移除)或降出 admin 时成立,提升/改同为
    member 是空影响。效果语义在字段里固定为提示语键,不在此重演写侧
    逻辑。"""
    userId: int
    # 按 action 过滤后的受影响面(动作不触发的不列 —— 空清单 = 无影响)
    tokens: list[RoleImpactTokenOut] = []
    subscriptions: list[int] = []
    # 效果键(枚举留给前端文案):令牌 = 负责人失格,暂不可用,须换绑;
    # 订阅 = 移除/停用的联动暂停(重新加入/启用后本人可重新确认恢复)
    tokenEffect: str = "holder_ineligible"
    subscriptionEffect: str = "paused"


class ProjectOut(BaseModel):
    id: int
    uid: str = ""
    name: str
    kind: str
    description: str
    # UPC §4:默认私有空间标记(仅 private)
    isDefault: bool = False
    status: str = Project.STATUS_ACTIVE
    memberCount: int = 0
    # 请求者在本项目的角色(admin = 项目管理员;None = 非成员 ——
    # 私有空间所有者不是成员行,治理由 owner_id 表达)
    myRole: str | None = None
    # 请求者在本项目有资格做的行为(表 C 的完整键集,已按生命周期冻结)——
    # 前端据此显隐入口,与 context 的 effectivePermissions 同源;行上的按钮
    # 读行能力位,后端仍是权威。角色只用于展示,不再由前端拿角色判权
    behaviors: dict[str, bool]
    # S2.2:项目默认环境(环境链第二位;None = 未设置)
    defaultEnvironmentId: int | None = None
    # S7.0 读面:默认环境名 + 各类内容计数(页签徽标数据源)。
    # 列表端点也批量补齐(项目卡片统计行;待审批计数仅详情端点填)
    defaultEnvironmentName: str | None = None
    scenarioCount: int = 0
    suiteCount: int = 0
    taskCount: int = 0
    pendingPromotions: int = 0
    # V1.2 概览属性区(docs/project_view/项目概览设计方案-V1.2.md §3):
    # 创建时间/创建人 —— 仅详情端点填,列表口径默认空(与
    # pendingPromotions 同一先例)。createdBy 为显示名,平台哨兵
    # (__platform__ 系统用户)归一为「平台」。
    createdAt: datetime | None = None
    createdBy: str = ""
    # 加入方式(私有空间与协作项目补全 · 切片 3):apply 需申请 | direct
    # 可直接加入;私有空间与公共库不落成员行,恒 None
    joinMode: str | None = None


class ProjectCatalogEntry(BaseModel):
    """项目目录里给非成员的行(切片 3):普通项目对全体登录用户列出名称、
    描述、成员数 —— 列得出不等于进得去,详情与内容仍按成员关系拒绝,所以
    这一行没有 behaviors、内容计数与配置。显式构造,键集固定(测试断言
    完整键集合)。"""

    id: int
    name: str
    kind: str
    description: str
    status: str
    memberCount: int = 0
    joinMode: str
    myRole: str | None = None


class ProjectConfigurationSummary(BaseModel):
    """§9 ProjectConfigurationSummary:非秘密配置摘要(不返回秘密)。"""

    defaultEnvironmentId: int | None = None
    defaultEnvironmentName: str | None = None


class ProjectEntriesOut(BaseModel):
    """新入口按本项目的开放状态(改造计划 S15;``services/entry_flags``):不是
    授权,只决定界面走哪套规则、后端认不认新请求面。

    contractV2 = 新工作选择(新版交互契约 v2:跟随项目默认时完整换用 + 预检
    证据链);schemeBatch = 同场景多方案的批量发起(要求 v2 也开,否则恒假);
    schemeEdit = 新方案编辑(新界面 + 新编辑命令 PATCH;关 = 兼容区整稿保存)。"""

    contractV2: bool
    schemeBatch: bool
    schemeEdit: bool


class ProjectContextOut(BaseModel):
    """§9 ProjectContext:前端 ProjectLayout 的统一上下文入口。

    effectivePermissions = 表 C 的项目级行为投影(``project_behaviors()``,
    已按生命周期冻结)—— 项目内动作的唯一出口;capabilities = 容器能力
    矩阵(§7)。不返回秘密或全部对象级权限;行上的按钮读行能力位,对象
    状态约束由资源接口及后端实时判断。``myRole`` 只用于展示与筛选文案。
    ``entries`` = 新入口在本项目的开放状态(S15;与 capabilities 分开:
    那个是容器能做什么,这个是本次放量开到哪)。
    """

    id: int
    uid: str
    kind: str
    name: str
    isDefault: bool
    status: str
    myRole: str | None = None
    effectivePermissions: dict[str, bool]
    capabilities: dict[str, bool]
    configuration: ProjectConfigurationSummary
    entries: ProjectEntriesOut


class MemberCapabilities(BaseModel):
    """成员行上请求者能做的动作(授权体系实现方案 §4.6,切片 2a):后端按
    表 D 求值下发,前端据此渲染改角色下拉、移除与退出入口,不再由前端拿
    「管得了成员」一刀切。``changeRole`` / ``remove`` = 请求者管得了成员,且
    目标不是末位有效项目管理员;``leave`` 只在本人的行上为真(任意成员可
    自助退出,末位有效项目管理员除外)。"""

    changeRole: bool = False
    remove: bool = False
    leave: bool = False


class MemberOut(BaseModel):
    userId: int
    username: str
    displayName: str
    role: str
    addedAt: str | None = None
    # 成员在本项目的资产数(按 owner 归属聚合);
    # add/patch 单行返回不带计数(默认 0,列表口径才消费)
    scenarioCount: int = 0
    suiteCount: int = 0
    # 行能力位与可授角色(授权体系切片 2a,方案 §4.6 / §4.7):按表 D 求值,
    # 与成员写端点在锁内判的是同一组函数。grantableRoles = 这一行的目标能被
    # 改成哪些角色(末位有效项目管理员只能保持现角色;管不了成员的请求者
    # 拿到空表);blockedReason = 行上的管理动作为什么被挡下,能做、或与请求者
    # 无关时为 None
    capabilities: MemberCapabilities = Field(default_factory=MemberCapabilities)
    grantableRoles: list[str] = Field(default_factory=list)
    blockedReason: str | None = None


async def _my_role(db: AsyncSession, user, project_id: int) -> str | None:
    """主体在这个项目里的成员角色(私有空间与公共库不落成员行 → None)。详情与
    context 下发 ``myRole`` 用;判定本身走统一门,不读它。"""
    return (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id))).scalar_one_or_none()


def _public_protected(message: str) -> dict[str, HTTPException]:
    """公共项目是平台治理对象:恒 active、不可修改 / 归档 / 恢复 / 删除。
    这是不进表 C 的资源约束(方案 §3.4),由端点判、返回 409;与主体无关,
    所以登记为「容器不适用」排在权限之前 —— 平台 admin 与普通用户拿到
    同一个回答。"""
    return {Project.KIND_PUBLIC: HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "public_project_protected", "message": message})}


def _no_members(message: str) -> dict[str, HTTPException]:
    """「private / public 不落成员行」(§4/§20,库层触发器兜底直写)——
    只有 normal 有成员概念。同样是与主体无关的资源约束,先于权限。"""
    return {kind: HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "project_kind_no_members", "message": message})
        for kind in (Project.KIND_PRIVATE, Project.KIND_PUBLIC)}


def _restore_not_archived(project_status: str) -> HTTPException:
    """恢复端点在生命周期冻结时的专用码:比 ``project_not_active`` 具体。
    ``code`` 写成字面量,错误码契约扫描才看得见。"""
    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "project_not_archived",
                "message": f"项目状态为 {project_status},仅归档项目可恢复"})


async def _member_count(db: AsyncSession, project_id: int) -> int:
    return (await db.execute(select(func.count()).select_from(
        ProjectMember).where(
            ProjectMember.project_id == project_id))).scalar_one()


def _is_admin_invariant(e: IntegrityError) -> bool:
    """提交期 ``IntegrityError`` 是否为 §20 末位有效管理员触发器
    (``trg_project_member_admin_invariant``,延迟约束触发器 ERRCODE
    23514)。SQLAlchemy 2.0 无 CheckViolation 专类 —— 按驱动异常类名
    (asyncpg ``CheckViolationError`` / psycopg ``CheckViolation``)+
    触发器消息双信号识别。"""
    orig = getattr(e, "orig", None)
    if type(orig).__name__ in ("CheckViolationError", "CheckViolation"):
        return True
    return "project_admin_required" in str(orig or e)


async def _audit(db, user, action: str, project: Project, detail: dict,
                 *, commit: bool = True):
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action=action, resource_type="project",
        resource_id=str(project.id), resource_name=project.name,
        detail=detail, commit=commit)


async def _env_name(db: AsyncSession, env_id: int | None) -> str | None:
    if env_id is None:
        return None
    from ..models.environment import Environment

    row = await db.get(Environment, env_id)
    return row.name if row is not None else None


# ── 项目 CRUD ──────────────────────────────────────────────────────
@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    user: CurrentUser, db: DbSession, body: ProjectCreateIn,
) -> ProjectOut:
    """建项目(§4):private = 自己的空间(所有人);normal = Admin+,
    指定首个项目管理员;public 不可建(uq_projects_public_kind 钉死)。"""
    if body.kind == Project.KIND_PRIVATE:
        if body.firstAdminUserId is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "private_space_no_admin_member",
                        "message": "私有空间不落成员行,无需指定管理员"
                                   "(所有者即治理者)"})
        # 名称所有者域内唯一(uq_projects_name_private):flush 与 commit
        # 任一阶段的违例都归一为 409
        try:
            proj = await create_private_space(
                db, owner_id=user.id, name=body.name,
                description=body.description)
            await db.commit()
        except IntegrityError as e:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "project_name_taken",
                        "message": f"空间名已被使用:{body.name}"}) from e
        await db.refresh(proj)
        return ProjectOut(
            id=proj.id, uid=str(proj.project_uid), name=proj.name,
            kind=proj.kind, description=proj.description,
            isDefault=proj.is_default, status=proj.status,
            defaultEnvironmentId=proj.default_environment_id,
            myRole=None,
            behaviors=await _project_behaviors(db, user, proj),
            joinMode=_join_mode_of(proj))

    # normal:Admin+(§4 授权创建)
    if not has_capability(user, "ops.write"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "capability_forbidden",
                    "message": "需要技术运营权限(Admin+)"})
    if body.firstAdminUserId is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "first_admin_required",
                    "message": "普通项目须指定首个项目管理员"})
    admin = await db.get(User, body.firstAdminUserId)
    if (admin is None or not admin.is_active or admin.is_system):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "first_admin_invalid",
                    "message": "首个项目管理员须为在职、非系统用户"})
    proj = Project(name=body.name, description=body.description,
                   kind="normal", created_by=user.id)
    db.add(proj)
    try:
        await db.flush()
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "project_name_taken",
                    "message": f"项目名已被使用:{body.name}"}) from e
    db.add(ProjectMember(project_id=proj.id, user_id=admin.id,
                         role=ProjectMember.ROLE_ADMIN, added_by=user.id))
    await db.commit()
    await db.refresh(proj)
    await _audit(db, user, "project.created", proj,
                 {"name": proj.name, "firstAdminId": admin.id})
    return ProjectOut(id=proj.id, uid=str(proj.project_uid), name=proj.name,
                      kind=proj.kind, description=proj.description,
                      isDefault=proj.is_default, status=proj.status,
                      memberCount=1,
                      myRole=(await _my_role(db, user, proj.id)),
                      behaviors=await _project_behaviors(db, user, proj),
                      defaultEnvironmentId=proj.default_environment_id,
                      joinMode=_join_mode_of(proj))


def _behaviors_of(user, proj: Project, ctx: AuthzContext) -> dict[str, bool]:
    """请求者在 proj 上的表 C 投影(``project_behaviors``,已按生命周期
    冻结):``ProjectOut.behaviors`` 与 context 的 ``effectivePermissions``
    同源。求值是纯函数,上下文由调用方装载。"""
    return project_behaviors(subject_of(user), proj, ctx)


def _ctx_of(roles: dict[int, str]) -> AuthzContext:
    """求值用的最小上下文:表 C 的谓词只查主体在角色表里的项、容器的
    kind / owner_id / status 与主体的平台角色,用不到私有空间集合与公共
    项目 id(已经取到角色表的调用点走这里,不另起查询)。"""
    return AuthzContext(project_roles=roles, private_project_ids=frozenset(),
                       public_project_id=None)


async def _project_behaviors(
    db: AsyncSession, user, proj: Project,
) -> dict[str, bool]:
    """单个项目的投影:装载一次上下文(角色表、私有空间集合、公共项目 id
    都有会话级缓存,同一请求里不重复查)。"""
    who = subject_of(user)
    return _behaviors_of(user, proj, await AuthzContext.load(db, who))


async def _detail_counts(db: AsyncSession, proj: Project) -> dict:
    """S7.0 详情读面:默认环境名 + 场景 / 场景集 / 集成模板计数
    (集成只数模板行,软删不计)+ 待审批加入申请数(页签徽标)。"""
    from ..models.composer_scenario import ComposerScenario
    from ..models.environment import Environment
    from ..models.integration_task import IntegrationTask
    from ..models.project_promotion import ProjectPromotion
    from ..models.suite import Suite

    async def _count(stmt) -> int:
        return (await db.execute(
            stmt.with_only_columns(func.count()).order_by(None))).scalar()

    env_name = None
    if proj.default_environment_id is not None:
        env_row = await db.get(Environment, proj.default_environment_id)
        env_name = env_row.name if env_row is not None else None
    return {
        "defaultEnvironmentName": env_name,
        "scenarioCount": await _count(select(ComposerScenario).where(
            ComposerScenario.project_id == proj.id)),
        "suiteCount": await _count(select(Suite).where(
            Suite.project_id == proj.id)),
        "taskCount": await _count(select(IntegrationTask).where(
            IntegrationTask.project_id == proj.id,
            IntegrationTask.removed_at.is_(None))),
        "pendingPromotions": await _count(select(ProjectPromotion).where(
            ProjectPromotion.project_id == proj.id,
            ProjectPromotion.status == "pending")),
    }


@router.get("/{project_id}/slot-status")
async def project_slot_status(
    user: CurrentUser, db: DbSession, project_id: int,
) -> dict:
    """身份条目装载状态(重构:槽位 → 条目;S7.3 项目配置页签,只读
    不落库):项目场景引用的身份条目 × 成员是否已装载(条目 ref 能在
    该成员池解析到账户即算;不给任何账号信息);S8 每条目另给
    ``projectBound``(项目池已覆盖)。门 = 项目成员(仅普通项目 ——
    公共项目内容走订阅,凭证是订阅者自己的事,本端点 422)。"""
    from ..models.auth_account import AuthAccount
    from ..models.composer_scenario import ComposerScenario
    from ..models.service import Service
    from ..models.service_identity import ServiceIdentity
    from ..models.user import User
    from ..services.project_promotion import NO_JOIN

    # 门 = project.read(授权体系 1e:成员门 require_member 退役;容器约束
    # 与加入申请面同一条 —— 私有空间 404、公共项目 422)
    await require_project(db, user, project_id, "project.read",
                          closed=NO_JOIN)
    scen_rows = (await db.execute(select(ComposerScenario.scenario_id,
                                         ComposerScenario.payload).where(
        ComposerScenario.project_id == project_id))).all()
    from ..services.project_promotion import _referenced_slots

    slot_scenarios: dict[str, list[str]] = {}
    for sid, payload in scen_rows:
        for slot in await _referenced_slots(db, payload):
            slot_scenarios.setdefault(slot, []).append(sid)
    members = (await db.execute(
        select(ProjectMember.user_id, User.username, User.display_name)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.user_id))).all()
    slots = sorted(slot_scenarios)

    # 条目装载判定(与 run_prepare._resolve_identities 的 ref 语义同构,
    # 批量内存匹配:条目 → (system, env, ref) → 池内账户命中)
    idents = {i.alias_name: i for i in (await db.execute(
        select(ServiceIdentity).where(
            ServiceIdentity.alias_name.in_(slots)))).scalars().all()} \
        if slots else {}
    system_of = dict((await db.execute(
        select(Service.name, Service.system).where(
            Service.name.in_({i.base_service for i in idents.values()}))
    )).all()) if idents else {}

    def _loaded(accounts: list) -> set[str]:
        """池内账户 → 已装载条目名集合(ref 匹配;§8.3 不校验标签)。"""
        out: set[str] = set()
        by_key: set[tuple[str, str]] = {
            (a.system, a.username) for a in accounts}
        default_hit: set[str] = set()
        for a in accounts:
            if a.is_default:
                default_hit.add(a.system)
        for name, ident in idents.items():
            sysname = system_of.get(ident.base_service)
            if not sysname:
                continue
            if ident.ref_mode == "username":
                if (sysname, ident.ref_username) in by_key:
                    out.add(name)
            elif sysname in default_hit:
                out.add(name)
        return out

    member_ids = [m[0] for m in members]
    bound: dict[int, set[str]] = {uid: set() for uid in member_ids}
    if slots and member_ids:
        accs = (await db.execute(
            select(AuthAccount).where(
                AuthAccount.owner_id.in_(member_ids)))).scalars().all()
        by_owner: dict[int, list] = {}
        for a in accs:
            by_owner.setdefault(a.owner_id, []).append(a)
        bound = {uid: _loaded(by_owner.get(uid, [])) for uid in member_ids}
    # S8:项目池是否覆盖该条目(成员可切换为项目账户执行)
    project_bound: set[str] = set()
    if slots:
        proj_accs = (await db.execute(
            select(AuthAccount).where(
                AuthAccount.project_id == project_id))).scalars().all()
        project_bound = _loaded(proj_accs)
    return {"slots": [{
        "slot": slot,
        "scenarios": sorted(slot_scenarios[slot]),
        "projectBound": slot in project_bound,
        "members": [{"userId": uid, "username": uname,
                     "displayName": disp or uname,
                     "bound": slot in bound.get(uid, set())}
                    for uid, uname, disp in members],
    } for slot in slots]}


def _join_mode_of(proj: Project) -> str | None:
    """加入方式只对普通项目有意义(私有空间 / 公共库不落成员行)。"""
    return proj.join_mode if proj.kind == Project.KIND_NORMAL else None


@router.get("", response_model=list[ProjectOut | ProjectCatalogEntry])
async def list_projects(
    user: CurrentUser, db: DbSession,
) -> list[ProjectOut | ProjectCatalogEntry]:
    """项目列表 = **我看得见内容的**(统一可见性谓词,AC-51 与 /auth/me、
    详情、context 同源:公共项目 + 我所在的普通项目 + 我的私有空间;Admin+
    不旁路,平台管理员看不见他人私有空间,§6 授权矩阵)+ **项目目录**
    (切片 3:进行中的普通项目对全体登录用户列出名称、描述、成员数,我
    不是成员的那些各一行 ``ProjectCatalogEntry``)。

    目录行是另一种行:``/auth/me``、详情、context 与对象读取都不认它 ——
    非成员读详情仍是 404,进项目只有「申请加入」与「直接加入」两条路。"""
    roles = {pid: role for pid, role in (await db.execute(
        select(ProjectMember.project_id, ProjectMember.role).where(
            ProjectMember.user_id == user.id))).all()}
    projs = (await db.execute(
        select(Project).where(
            project_access.visible_projects_clause(user.id))
        .order_by((Project.kind != Project.KIND_PUBLIC), Project.id))
    ).scalars().all()
    # 项目目录:进行中的普通项目里我不是成员的(归档的不列 —— 也加入不了)
    catalog = (await db.execute(
        select(Project).where(
            Project.kind == Project.KIND_NORMAL,
            Project.status == Project.STATUS_ACTIVE,
            Project.id.not_in(roles))
        .order_by(Project.id))).scalars().all()
    counts = {pid: n for pid, n in (await db.execute(
        select(ProjectMember.project_id, func.count()).group_by(
            ProjectMember.project_id))).all()}

    # 批量统计(可见项目集合一次 group_by;空集合跳过)
    scenario_n: dict[int, int] = {}
    suite_n: dict[int, int] = {}
    task_n: dict[int, int] = {}
    env_names: dict[int, str] = {}
    if projs:
        from ..models.composer_scenario import ComposerScenario
        from ..models.environment import Environment
        from ..models.integration_task import IntegrationTask
        from ..models.suite import Suite

        pids = [p.id for p in projs]

        async def _group_n(stmt) -> dict[int, int]:
            return {pid: n for pid, n in (await db.execute(stmt)).all()}

        scenario_n = await _group_n(
            select(ComposerScenario.project_id, func.count())
            .where(ComposerScenario.project_id.in_(pids))
            .group_by(ComposerScenario.project_id))
        suite_n = await _group_n(
            select(Suite.project_id, func.count())
            .where(Suite.project_id.in_(pids))
            .group_by(Suite.project_id))
        task_n = await _group_n(
            select(IntegrationTask.project_id, func.count())
            .where(IntegrationTask.project_id.in_(pids),
                              IntegrationTask.removed_at.is_(None))
            .group_by(IntegrationTask.project_id))
        env_ids = {p.default_environment_id for p in projs
                   if p.default_environment_id is not None}
        if env_ids:
            env_names = {eid: name for eid, name in (await db.execute(
                select(Environment.id, Environment.name)
                .where(Environment.id.in_(env_ids)))).all()}

    # 表 C 投影:求值是纯函数,上下文直接用上面取到的角色表(不逐行打库;
    # 谓词只读角色表、容器的 kind / owner_id / status 与主体的平台角色)
    ctx = AuthzContext(project_roles=roles, private_project_ids=frozenset(),
                       public_project_id=None)
    return [ProjectOut(
        id=p.id, uid=str(p.project_uid), name=p.name, kind=p.kind,
        description=p.description, isDefault=p.is_default, status=p.status,
        memberCount=counts.get(p.id, 0),
        myRole=roles.get(p.id),
        behaviors=_behaviors_of(user, p, ctx),
        defaultEnvironmentId=p.default_environment_id,
        defaultEnvironmentName=env_names.get(p.default_environment_id)
        if p.default_environment_id is not None else None,
        scenarioCount=scenario_n.get(p.id, 0),
        suiteCount=suite_n.get(p.id, 0),
        taskCount=task_n.get(p.id, 0),
        joinMode=_join_mode_of(p)) for p in projs] + [ProjectCatalogEntry(
        id=p.id, name=p.name, kind=p.kind, description=p.description,
        status=p.status, memberCount=counts.get(p.id, 0),
        joinMode=p.join_mode, myRole=None) for p in catalog]


@router.get("/{project_id}/context", response_model=ProjectContextOut)
async def project_context(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectContextOut:
    """§9 ProjectContext:ProjectLayout 的统一上下文。门 = 表 C ``project.read``
    (不可见 404;与列表同源);不返回秘密与全部对象级权限。"""
    proj = await require_project(db, user, project_id, "project.read")
    return ProjectContextOut(
        id=proj.id, uid=str(proj.project_uid), kind=proj.kind,
        name=proj.name, isDefault=proj.is_default, status=proj.status,
        myRole=await _my_role(db, user, project_id),
        effectivePermissions=await _project_behaviors(db, user, proj),
        capabilities=capabilities_of_kind(proj.kind),
        configuration=ProjectConfigurationSummary(
            defaultEnvironmentId=proj.default_environment_id,
            defaultEnvironmentName=await _env_name(
                db, proj.default_environment_id)),
        entries=ProjectEntriesOut(**entries_of(proj.id)))


async def _creator_label(db: AsyncSession, proj: Project) -> str:
    """V1.2 概览属性区:创建人显示名(created_by 仅审计定位、不赋权,
    见 ``models/project.py`` 列注释)。平台哨兵归一为「平台」;行被
    SET NULL 清空或用户已删时返回空串,前端显示「未知」。"""
    if proj.created_by is None:
        return ""
    row = (await db.execute(
        select(User.username, User.display_name)
        .where(User.id == proj.created_by))).first()
    if row is None:
        return ""
    if row.username == "__platform__":
        return "平台"
    return row.display_name or row.username


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectOut:
    """项目详情(不可见统一 404,AC-51):私有空间对他者(含 Admin+)不存在;
    公共项目全员可读。门 = 表 C ``project.read``。"""
    proj = await require_project(db, user, project_id, "project.read")
    return ProjectOut(
        id=proj.id, uid=str(proj.project_uid), name=proj.name,
        kind=proj.kind, description=proj.description,
        isDefault=proj.is_default, status=proj.status,
        memberCount=await _member_count(db, project_id),
        myRole=await _my_role(db, user, project_id),
        defaultEnvironmentId=proj.default_environment_id,
        behaviors=await _project_behaviors(db, user, proj),
        createdAt=proj.created_at,
        createdBy=await _creator_label(db, proj),
        joinMode=_join_mode_of(proj),
        **await _detail_counts(db, proj))


@router.patch("/{project_id}", response_model=ProjectOut)
async def patch_project(
    user: CurrentUser, db: DbSession, project_id: int, body: ProjectPatchIn,
) -> ProjectOut:
    proj = await require_project(db, user, project_id, "project.update",
                                 closed=_public_protected("公共项目不可修改"))
    await lock_project_write(db, user, proj, "project.update")   # R3-7 写点重验
    # 审计前值(授权体系切片 2e):提交之后行上只剩新值,改之前先取
    name_from, description_from = proj.name, proj.description
    if body.name is not None and body.name != proj.name:
        proj.name = body.name
        try:
            await db.flush()
        except IntegrityError as e:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "project_name_taken",
                        "message": f"项目名已被使用:{body.name}"}) from e
    if body.description is not None:
        proj.description = body.description
    await db.commit()
    await db.refresh(proj)
    # 请求碰到的字段各记「改后值 + _from 前值」;没碰的不出现
    detail: dict[str, Any] = {}
    if body.name is not None:
        detail["name"], detail["name_from"] = proj.name, name_from
    if body.description is not None:
        detail["description"] = proj.description
        detail["description_from"] = description_from
    await _audit(db, user, "project.patched", proj, detail)
    return ProjectOut(
        id=proj.id, uid=str(proj.project_uid), name=proj.name,
        kind=proj.kind, description=proj.description,
        isDefault=proj.is_default, status=proj.status,
        memberCount=await _member_count(db, project_id),
        myRole=await _my_role(db, user, project_id),
        behaviors=await _project_behaviors(db, user, proj),
        defaultEnvironmentId=proj.default_environment_id,
        createdAt=proj.created_at,
        createdBy=await _creator_label(db, proj),
        joinMode=_join_mode_of(proj))


# ── 项目设置(切片 7 契约增量;冻结设计 §9 之外)──────────────────────
class ProjectSettingsOut(BaseModel):
    """§9 ProjectConfigurationSummary 的可写面(默认环境唯一写面)。
    名称/描述等元数据仍走 ``PATCH /projects/{id}``(切片 7 裁定)。"""

    projectId: int
    defaultEnvironmentId: int | None = None
    defaultEnvironmentName: str | None = None
    # 加入方式(切片 3):只有普通项目有 —— 私有空间与公共库为 None
    joinMode: Literal["apply", "direct"] | None = None


async def _settings_out(db: AsyncSession, proj: Project) -> ProjectSettingsOut:
    return ProjectSettingsOut(
        projectId=proj.id,
        defaultEnvironmentId=proj.default_environment_id,
        defaultEnvironmentName=await _env_name(
            db, proj.default_environment_id),
        joinMode=_join_mode_of(proj))


class ProjectSettingsPatchIn(BaseModel):
    """默认环境(§11 环境链第二位):显式传 null = 清空,未传 = 不动。
    写门 = 项目设置的行为键 ``project.settings`` + §7 能力门的
    ``project_default_environment``(Public 关闭,显式 403
    ``capability_forbidden``,不给治理旁路)。"""

    defaultEnvironmentId: int | None = Field(default=None, ge=1)
    # 加入方式(切片 3):不传或传 null = 不动。只有普通项目有成员概念,
    # 请求里带了它才对私有空间 / 公共库回 409 project_kind_no_members ——
    # 不带它的请求(只改默认环境)照旧
    joinMode: Literal["apply", "direct"] | None = None


_SETTINGS_CAPABILITY = "project_default_environment"


@router.get("/{project_id}/settings", response_model=ProjectSettingsOut)
async def get_project_settings(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectSettingsOut:
    """聚合设置读面(切片 7 新增契约):默认环境唯一权威。项目不可见
    404 ``not_found``;能力门(Public)403 ``capability_forbidden``。"""
    proj = await require_project(db, user, project_id, "project.read",
                                 capability=_SETTINGS_CAPABILITY)
    return await _settings_out(db, proj)


@router.patch("/{project_id}/settings", response_model=ProjectSettingsOut)
async def patch_project_settings(
    user: CurrentUser, db: DbSession, project_id: int,
    body: ProjectSettingsPatchIn,
) -> ProjectSettingsOut:
    """默认环境唯一写面(切片 7):管理面门(与改名同键族,归档/deleting
    封闭)+ §7 能力门;环境不存在 422 ``environment_not_found``。

    加入方式(切片 3)同一写面、同一道门(项目管理员才改得了):只带
    ``joinMode`` 的请求不设默认环境的能力门 —— 容器约束先行,私有空间 /
    公共库回 409 ``project_kind_no_members``。两个都带的请求,能力门照旧。"""
    touch_env = "defaultEnvironmentId" in body.model_fields_set
    touch_join = "joinMode" in body.model_fields_set and body.joinMode is not None
    proj = await require_project(
        db, user, project_id, "project.settings",
        capability=(None if touch_join and not touch_env
                    else _SETTINGS_CAPABILITY),
        closed=_no_members("私有/公共项目没有成员,不设加入方式")
        if touch_join else None)
    await lock_project_write(db, user, proj, "project.settings")   # R3-7 写点重验
    # 审计前值(授权体系切片 2e):原默认环境 —— 清空(传 null)时是它,换错
    # 了要能查到换之前是哪个
    env_from = proj.default_environment_id
    if touch_join:
        proj.join_mode = body.joinMode
    if touch_env:
        env_id = body.defaultEnvironmentId
        if env_id is not None:
            from ..models.environment import Environment
            if await db.get(Environment, env_id) is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "environment_not_found",
                            "message": f"environment not found: {env_id}"})
        proj.default_environment_id = env_id
    await db.commit()
    await db.refresh(proj)
    detail: dict[str, Any] = {}
    if touch_env:
        detail["defaultEnvironmentId"] = proj.default_environment_id
        detail["defaultEnvironmentId_from"] = env_from
    if touch_join:
        detail["joinMode"] = proj.join_mode
    await _audit(db, user, "project.settings_patched", proj, detail)
    return await _settings_out(db, proj)


# ── 生命周期(§13.1 状态机;M1 落列,流程随本里程碑交付)─────────────

async def _project_out(db, user, proj: Project) -> "ProjectOut":
    """生命周期端点共用的输出装配(纯值读,锁外)。"""
    return ProjectOut(
        id=proj.id, uid=str(proj.project_uid), name=proj.name,
        kind=proj.kind, description=proj.description,
        isDefault=proj.is_default, status=proj.status,
        memberCount=await _member_count(db, proj.id),
        myRole=await _my_role(db, user, proj.id),
        behaviors=await _project_behaviors(db, user, proj),
        defaultEnvironmentId=proj.default_environment_id,
        joinMode=_join_mode_of(proj))


@router.post("/{project_id}/archive", response_model=ProjectOut)
async def archive_project(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectOut:
    """归档(§13.1:active → archived,归档起冻结新写入/新执行 —— 各
    写入/执行入口的 ``project_not_active`` 闸已在 R3-6/评审四轮收口)。

    门(表 C ``project.archive``):normal = 项目管理员(锁内重验,与成员写
    同序);private = 所有者;public 恒 active 不可归档。**默认私有空间
    不可归档**(trg_user_default_space_invariant 只保存在性;默认空间是
    场景创建的缺省落点,归档会让该用户所有缺省写入面冻结 —— 须先
    set-default 换默认再归档)。"""
    proj = await require_project(
        db, user, project_id, "project.archive",
        closed=_public_protected("公共项目不可归档(平台治理对象恒可用)"))
    # P2-5/P2-8 锁内重验;私有空间无成员行,锁项目行即串行化生命周期写
    await lock_project_write(db, user, proj, "project.archive")
    if proj.kind == Project.KIND_PRIVATE and proj.is_default:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "default_space_not_archivable",
                    "message": "默认私有空间不可归档(它是新建场景等"
                               "缺省写入的落点);请先切换默认空间"
                               "(set-default)再归档本空间"})
    proj.status = Project.STATUS_ARCHIVED
    await db.commit()
    await _audit(db, user, "project.archived", proj, {})
    # UPC 3B 取消位接线:归档的撤销面 —— 项目内存活模板的订阅按
    # made_private 暂停(恢复路径 = 项目恢复后重新确认,与成员移除
    # 同枚举),名下非终态执行置取消位(撤销来源)、清 due、保留
    # running_since(在飞的按撤销协作取消收口)
    from ..core import db as _dbm
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..services.integration_dispatch import pause_subscriptions_for_revocation
    _arch_sub_ids = list((await db.execute(
        select(IntegrationSubscription.id).join(
            IntegrationTask,
            IntegrationTask.id == IntegrationSubscription.template_id)
        .where(IntegrationTask.project_id == proj.id,
               IntegrationTask.removed_at.is_(None),
               IntegrationSubscription.state.in_(("idle", "running")))
        .order_by(IntegrationSubscription.id))).scalars().all())
    if _arch_sub_ids:
        await pause_subscriptions_for_revocation(
            _dbm.SessionLocal, _arch_sub_ids, reason="made_private",
            message="模板所属项目已归档,执行已暂停;项目恢复后请重新"
                    "确认订阅")
    return await _project_out(db, user, proj)


@router.post("/{project_id}/restore", response_model=ProjectOut)
async def restore_project(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectOut:
    """恢复归档(§13.1:archived → active)。门 = 表 C ``project.restore``
    (私有空间属主 / 项目管理员,仅 archived 可做 —— 未归档时回 409
    ``project_not_archived``,比通用的 ``project_not_active`` 具体)。

    恢复后活跃 normal 须仍有有效管理员 —— API 面(调用者 = 在职 admin)
    恒满足;直写/竞态由库层延迟触发器 ``trg_project_admin_invariant``
    (④)在提交期兜底,冲突映射 409 ``project_admin_required``。public
    不可归档故无恢复面。"""
    proj = await require_project(
        db, user, project_id, "project.restore",
        closed=_public_protected("公共项目恒 active,无恢复面"),
        frozen_as=_restore_not_archived)
    await lock_project_write(db, user, proj, "project.restore",
                             frozen_as=_restore_not_archived)
    if proj.kind == Project.KIND_NORMAL:
        # 人话前置检(与触发器④同口径);提交期触发器兜并发竞态
        if await count_valid_admins(db, project_id) < 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "project_admin_required",
                        "message": "恢复后须至少一名有效管理员"
                                   "(在职、非系统用户)"})
    proj.status = Project.STATUS_ACTIVE
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        if _is_admin_invariant(e):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "project_admin_required",
                        "message": "恢复后须至少一名有效管理员"
                                   "(提交期校验未过,请先补管理员)"}) from e
        raise
    await _audit(db, user, "project.restored", proj, {})
    return await _project_out(db, user, proj)


@router.post("/{project_id}/set-default", response_model=ProjectOut)
async def set_default_space(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectOut:
    """切换默认私有空间(§4:每用户恰一个默认;唯一权威 =
    ``uq_projects_private_default`` 部分唯一索引,AC-01)。

    原子换:旧默认先清标记、目标后置(索引即时校验,同事务两步换);
    目标须为本人 active 私有空间 —— 归档空间不可成为默认(新写入
    面会全被 ``project_not_active`` 冻结)。非 private(公共项目、
    普通项目)无默认语义 → 409。"""
    proj = await require_project(
        db, user, project_id, "project.update",
        closed={kind: HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "default_space_private_only",
                    "message": "默认空间语义仅适用于私有空间"
                               "(普通/公共项目无默认概念)"})
            for kind in (Project.KIND_PUBLIC, Project.KIND_NORMAL)})
    # 锁项目行串行化并发切换;锁内复查生命周期 —— 归档可在预检与加锁
    # 之间提交(§4),锁前读到的状态在写入点可能已经作废
    await lock_project_write(db, user, proj, "project.update")
    if proj.is_default:
        return await _project_out(db, user, proj)        # 幂等:已是默认
    from ..services.project_space import get_default_private_project
    old = await get_default_private_project(db, user.id)
    if old is not None:
        old.is_default = False       # 先清旧(即时唯一索引,序敏感)
    proj.is_default = True
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "default_space_switch_conflict",
                    "message": "并发切换默认空间冲突(唯一索引竞态),"
                               "请重试"}) from e
    await _audit(db, user, "project.default_switched", proj,
                 {"fromProjectId": old.id if old is not None else None})
    return await _project_out(db, user, proj)


# ── 私有空间转移(§4:所有权由 owner_id 表达;属主在位时唯一的换属主入口)──
class ProjectTransferIn(BaseModel):
    # 受让人:须为在职、非系统用户,且不是本人(锁外锁内各判一次)
    toUserId: int = Field(ge=1)


def _not_transferable() -> dict[str, HTTPException]:
    """只有私有空间可以转移:协作项目没有属主(资产属于项目本身,成员管理
    另有入口),公共库是平台治理对象。与主体无关的资源约束,排在权限之前。"""
    return {kind: HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "project_kind_not_transferable",
                "message": "只有私有空间可以转移给他人(协作项目没有属主,"
                           "公共库是平台治理对象)"})
        for kind in (Project.KIND_PUBLIC, Project.KIND_NORMAL)}


def _transfer_conflict() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "transfer_conflict",
                "message": "转移与另一笔操作撞上了(并发的切换默认 / 新建空间 /"
                           "删除用户),没有留下任何改动;请重试"})


def _is_deadlock_or_serialization(e: Exception) -> bool:
    """数据库中止了这一笔:死锁(40P01)或序列化失败(40001)。"""
    orig = getattr(e, "orig", None)
    return getattr(orig, "sqlstate", None) in ("40P01", "40001")


@router.post("/{project_id}/transfer", status_code=status.HTTP_204_NO_CONTENT)
async def transfer_project(
    user: CurrentUser, db: DbSession, project_id: int, body: ProjectTransferIn,
) -> None:
    """把私有空间整体转移给另一名用户(§4):空间里的内容留在原地,属主换成
    受让人;原属主的订阅暂停、执行置取消位、未投递的回调作废、在途的加入
    申请撤回;转出的是默认空间时先把默认位切到接替空间。

    门(表 C ``project.transfer``,只有私有空间属主):不可见 404(他人与
    平台 Admin+ 同)→ 协作项目 / 公共库 409 ``project_kind_not_transferable``
    → 已归档、删除流程中 409 ``project_not_active``。

    端点自己的约束依次是:转的是默认空间且没有别的活跃空间 → 409
    ``default_space_protected``;受让人名下已有同名空间 → 409
    ``project_name_taken``(唯一索引是权威);受让人不存在、已停用、系统
    账号、本人 → 422 ``transfer_to_invalid``(锁用户行之后立刻判)。

    **一个事务**:服务里的每一步都只在本事务写,这里提交一次;任何一步失败
    整体回滚。取锁也在这个事务里:库层的死锁与序列化冲突、空间名唯一索引
    的竞态,不管落在取锁还是写入,一律映射为 409(``transfer_conflict`` /
    ``project_name_taken``)。204 = 已转移 —— 不回项目体:原属主此刻已经
    看不见这个空间。"""
    # 函数内取:调度 / 队列模块重,路由模块不在导入期依赖它们
    from ..services.execution_queue import withdraw_cancel_hint
    from ..services.integration_dispatch import wake_cancellation

    proj = await require_project(db, user, project_id, "project.transfer",
                                 closed=_not_transferable())
    name = ""
    summary: dict | None = None
    committed = False
    try:
        # 加锁次序:两边的用户行 → 属主的全部私有空间行(锁内复查受让人)→
        # 写锁内重验(锁内重读属主与状态);之后才是端点自己的约束与写入
        target = await lock_transfer_parties(db, proj, user, body.toUserId)
        await lock_project_write(db, user, proj, "project.transfer")   # R3-7 写点重验
        name = proj.name            # 回滚后实例失效:文案要用的值在锁内先取
        summary = await transfer_private_space(db, proj, user, target)
        await db.commit()
        committed = True
    except HTTPException:
        await db.rollback()         # 端点自己的约束:没有提交,锁随事务释放
        raise
    except IntegrityError as e:
        await db.rollback()
        if "uq_projects_name_private" in str(getattr(e, "orig", None) or e):
            # 受让人并发新建了同名空间(他那一侧不受转移的锁管):索引是权威
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "project_name_taken",
                        "message": f"受让人名下已有同名的私有空间:{name}"}
            ) from e
        raise _transfer_conflict() from e
    except DBAPIError as e:
        await db.rollback()
        if not _is_deadlock_or_serialization(e):
            raise
        raise _transfer_conflict() from e
    except BaseException:
        await db.rollback()
        raise
    finally:
        # 没提交成真:取消提示(先于提交写进进程的快速通道)随权威位一起撤回
        if not committed and summary is not None:
            for ex_id in summary["openExecutionIds"]:
                withdraw_cancel_hint(ex_id)
    if committed and summary is not None and summary["openExecutionIds"]:
        wake_cancellation()


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    user: CurrentUser, db: DbSession, project_id: int,
) -> None:
    """删项目(§4/§13.1 删除状态机,0076)。门 = 表 C ``project.delete``:
    private = 所有者,默认空间先原子切换默认项(无活跃接替空间 → 409
    default_space_protected,§4 每用户恰一默认);normal = 项目成员管理员 ∧
    Admin+(普通项目列的两个签;可见性先行,Admin+ 非成员 404 不旁路);
    公共项目 409。有内容 409(project_not_empty,不做级联删除,先清空
    或迁走);历史台账行(资产导入台账/晋升记录)随入口显式收口。

    入口事务 = 外部状态 → deleting + 三步内部进度行 + 严格审计;
    外部处置(Quiescing 撤权停调度 / Disposing 停订阅、清秘密引用、
    处置 0075 Token / Verifying 核实后物理删除)由管线步收口
    (services.project_disposal,每步业务写入、进度、outbox 行同事务,
    恢复按实态对账)。204 = 删除已受理:清空项目由内联推进当场物理
    删除(与 M2 快路径等价);名下有非终态 Execution 等阻塞时项目转
    delete_failed,worker 收口后自动重试。Deleting 起禁止新写入/授权/
    执行/调度(表 B 单源 + 各管理面闸 + _claim_run 调度门)。"""
    proj = await require_project(db, user, project_id, "project.delete",
                                 closed=_public_protected("公共项目不可删除"))
    # 锁内重验,两件事都要看锁后重读的值:默认位(并发 set-default 可在
    # 预检后提交,§4 每用户恰一默认)与生命周期(deleting / delete_failed
    # 的重复 DELETE 一律 409 —— 修前私有分支无状态闸,重复删除再插三步
    # 进度行撞唯一索引 uq_project_disposal_step → 500;archived 仍可删)
    await lock_project_write(db, user, proj, "project.delete")   # R3-7 写点重验
    if proj.kind == Project.KIND_PRIVATE and proj.is_default:
        # 默认私有空间先原子切换默认项(§13.1):接替者 = 同主另一
        # 活跃私有空间(最早创建优先,确定性);无接替 → 保护闸
        from ..services.project_disposal import switch_default_away
        if await switch_default_away(db, proj, user) is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "default_space_protected",
                        "message": "默认私有空间不可删除:没有可接替"
                                   "的活跃私有空间(§4 每用户须恰一"
                                   "默认);先创建另一个私有空间或走"
                                   "用户处置流程"})
    # 内容闸:六张对象表任一挂靠即拒(UPC M2:账户组合进闸,AC-22)
    from sqlalchemy import select as _sel

    from ..models.account_combo import AccountCombo
    from ..models.composer_scenario import ComposerScenario
    from ..models.exec_config import ExecConfig
    from ..models.integration_task import IntegrationTask
    from ..models.report_definition import ReportDefinitionRow
    from ..models.suite import Suite

    occupied = (await db.execute(_sel(ComposerScenario.id).where(
        ComposerScenario.project_id == project_id).limit(1))
    ).scalar_one_or_none()
    if occupied is None:
        occupied = (await db.execute(_sel(Suite.id).where(
            Suite.project_id == project_id).limit(1))).scalar_one_or_none()
    if occupied is None:
        occupied = (await db.execute(_sel(AccountCombo.id).where(
            AccountCombo.project_id == project_id).limit(1))
        ).scalar_one_or_none()
    if occupied is None:
        occupied = (await db.execute(_sel(IntegrationTask.id).where(
            IntegrationTask.project_id == project_id).limit(1))
        ).scalar_one_or_none()
    if occupied is None:
        occupied = (await db.execute(_sel(ReportDefinitionRow.id).where(
            ReportDefinitionRow.project_id == project_id).limit(1))
        ).scalar_one_or_none()
    # S4(实现评审): 执行配置进闸 —— exec_configs.project_id 外键 NO ACTION
    # 且修前管线处置面零引用,带执行配置的项目进了管线即物理删除撞外键、
    # 永久卡在 deleting(先经执行配置面清空再删)
    if occupied is None:
        occupied = (await db.execute(_sel(ExecConfig.id).where(
            ExecConfig.project_id == project_id).limit(1))
        ).scalar_one_or_none()
    if occupied is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "project_not_empty",
                    "message": "项目内仍有内容(场景/套件/组合/集成模板"
                               "/报告定义/执行配置),需先清空或迁走再删除"})
    # 历史台账行随项目显式收口(§14.2 恢复台账 / §7.2 晋升记录):二者
    # 都 FK 引用项目且非级联,又没有独立清理入口 —— 留在库里会让
    # Verifying 的依赖清零核实永不通过(M2 删除闸收口)
    from sqlalchemy import delete as _del

    from ..models.project_promotion import ProjectPromotion
    from ..models.scenario_asset_import import ScenarioAssetImport

    await db.execute(_del(ScenarioAssetImport).where(
        ScenarioAssetImport.project_id == project_id))
    await db.execute(_del(ProjectPromotion).where(
        ProjectPromotion.project_id == project_id))
    # ── 0076 删除管线入口:状态 → deleting + 进度行 + 严格审计(同
    # 事务);提交后内联推进 = 快路径(当场物理删除),失败不回滚入口
    # —— 断点留在进度行,worker(10s)按实态对账续跑/DeleteFailed 重试
    from ..core import db as _dbm
    from ..services.project_disposal import advance_project, start_disposal

    await start_disposal(db, user, proj)
    await db.commit()
    from loguru import logger
    try:
        await advance_project(_dbm.SessionLocal, project_id)
    except Exception:  # noqa: BLE001 — 推进断点交还 worker,不吞入口事实
        logger.opt(exception=True).warning(
            "project delete: 内联推进失败,项目 {} 由删除管线 worker 续跑",
            project_id)


# ── 实例 × 凭证匹配 ────────────────────────
class MatchAddrOut(BaseModel):
    service: str
    baseUrl: str


class MatchCredOut(BaseModel):
    id: int
    # 成员视图脱敏(username='',与项目凭证列表同口径)
    username: str
    isDefault: bool


class MatchInstanceOut(BaseModel):
    system: str
    tags: list[str] = Field(default_factory=list)
    loginUrl: str | None = None
    line: str | None = None
    addresses: list[MatchAddrOut] = Field(default_factory=list)
    projectCredentials: list[MatchCredOut] = Field(default_factory=list)
    personalCount: int = 0


class InstanceCredentialMatchOut(BaseModel):
    envId: int
    instances: list[MatchInstanceOut] = Field(default_factory=list)


@router.get("/{project_id}/instance-credential-matches",
            response_model=InstanceCredentialMatchOut)
async def instance_credential_matches(
    user: CurrentUser, db: DbSession, project_id: int,
    env_id: Annotated[int, Query(alias="envId", ge=1)],
) -> InstanceCredentialMatchOut:
    """服务实例 × 凭证匹配聚合(A 级批次):配置页「实例×凭证匹配」分区
    原由前端拼 5 路端点(instances/deployments/services/项目凭证/个人
    凭证),此处一次拉齐。行 = 环境下注册簿实例,按 (system, env) 拼
    部署地址与两池凭证 —— 与前端 MatchRow 形状对齐。

    门与项目凭证列表同口径:普通项目成员(Admin+ 非成员同 404);
    非管理员成员的 username 脱敏(_member_view 同款)。"""
    from ..models.auth_account import AuthAccount
    from ..models.deployment import Deployment
    from ..models.environment import Environment as Env
    from ..models.service import Service
    from ..models.system_env_instance import SystemEnvInstance

    # A5(判序族①): 可见性判定提到类型判定之前 —— 不可见项目恒 404。修前
    # 先判类型,探测他人私有空间 id 得 409 project_kind_no_credentials
    # 而非 404(存在性探针)。门 = 表 C project.read(与列表同源,AC-51;
    # Admin+ 非成员同 404);账号名脱敏另看本人在这项目里的成员角色
    proj = await require_project(db, user, project_id, "project.read")
    role = await _my_role(db, user, project_id)
    # §7 矩阵:项目凭证池仅 normal 开放(private/public API 同样拒绝)
    if proj.kind != Project.KIND_NORMAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "project_kind_no_credentials",
                    "message": "私有/公共项目没有项目凭证池"
                               "(公共内容由订阅者用自己的凭证执行;私有"
                               "空间凭证为个人池)"})
    # 评审五轮 P2-2:与 list_project_credentials 同一口径 —— 归档项目
    # 管理面冻结(§13.1),管不了凭证就看不到账号名(username 脱敏),不再向
    # 归档管理员暴露管理能力与账号名。管不管得了读表 C 的 credential.manage
    # (与凭证写门同一个键;前端读 context 的同一个投影,这里不再下发)
    can_manage = _behaviors_of(
        user, proj, _ctx_of({project_id: role} if role else {}))["credential.manage"]

    inst_rows = (await db.execute(
        select(SystemEnvInstance).where(
            SystemEnvInstance.env_id == env_id)
        .order_by(SystemEnvInstance.system))).scalars().all()
    # 同组标签集(一实例多标签;与 services.list_instances 同口径)
    from .services import _tags_by_group

    tags_by_group = await _tags_by_group(
        db, {inst.group_id for inst in inst_rows})
    # 部署地址(按 env 收敛;服务名→系统名经主档翻译)
    dep_rows = (await db.execute(
        select(Deployment).where(Deployment.env_id == env_id))).scalars().all()
    svc_system = dict((await db.execute(
        select(Service.name, Service.system))).all())
    # 项目凭证(按 env 过滤;非管理员脱敏 username)
    proj_creds = (await db.execute(
        select(AuthAccount).where(
            AuthAccount.project_id == project_id,
            AuthAccount.env_id == env_id))).scalars().all()
    # 个人池只数计数(本人在该 (system, env) 的凭证数)
    mine_counts = dict((await db.execute(
        select(AuthAccount.system, func.count())
        .where(AuthAccount.owner_id == user.id,
               AuthAccount.env_id == env_id)
        .group_by(AuthAccount.system))).all())

    instances = [
        MatchInstanceOut(
            system=inst.system,
            tags=tags_by_group.get(inst.group_id, []),
            loginUrl=inst.login_url, line=inst.line,
            addresses=[
                MatchAddrOut(service=d.base_service, baseUrl=d.base_url)
                for d in dep_rows
                if svc_system.get(d.base_service) == inst.system],
            projectCredentials=[
                MatchCredOut(
                    id=c.id,
                    username=c.username if can_manage else "",
                    isDefault=bool(c.is_default))
                for c in proj_creds if c.system == inst.system],
            personalCount=mine_counts.get(inst.system, 0),
        )
        for inst in inst_rows]
    return InstanceCredentialMatchOut(envId=env_id, instances=instances)


# ── 成员管理 ───────────────────────────────────────────────────────
# 成员的增、改角色、移除、自助退出都读表 D(app/authz/grants.py,方案 §3.7 /
# §4.7):门按键判「谁能授」,授予资格与撤销资格按键之外的行事实判;成员列表
# 每行下发的能力位与这几个端点在锁内判的是同一次求值。应用层预检与提交期
# 延迟触发器 trg_project_member_admin_invariant 的双保险不变。


async def _member_facts(db: AsyncSession, m: ProjectMember) -> MemberFacts:
    """目标行的求值事实:角色、是否在职、项目有效管理员数(每行一次查询 ——
    列表走批量口径,不在这里)。"""
    return MemberFacts(
        role=m.role, employed=employed(await db.get(User, m.user_id)),
        valid_admins=await count_valid_admins(db, m.project_id))


async def _viewer_actions(db: AsyncSession, user, proj: Project) -> tuple[dict, int]:
    """请求者在 proj 上的管理资格(member.manage / member.leave 的项目级投影,
    已按生命周期冻结)与项目有效管理员数。列表每项目算一次,行内是纯函数。"""
    return (await _project_behaviors(db, user, proj),
            await count_valid_admins(db, proj.id))


def _actions_for(m: ProjectMember, target: User | None, viewer_id: int, *,
                 behaviors: dict, valid_admins: int) -> MemberActions:
    return member_actions(
        MemberFacts(role=m.role, employed=employed(target), valid_admins=valid_admins),
        can_manage=behaviors["member.manage"], may_leave=behaviors["member.leave"],
        own_row=m.user_id == viewer_id)


def _member_row(m: ProjectMember, target: User | None, actions: MemberActions,
                **counts) -> MemberOut:
    return MemberOut(
        userId=m.user_id,
        username=target.username if target else "",
        displayName=((target.display_name if target else "")
                     or (target.username if target else "")),
        role=m.role,
        addedAt=m.added_at.isoformat() if m.added_at else None,
        capabilities=MemberCapabilities(
            changeRole=actions.change_role, remove=actions.remove,
            leave=actions.leave),
        grantableRoles=list(actions.grantable_roles),
        blockedReason=actions.blocked_reason,
        **counts)


def _last_admin_blocked(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": "last_project_admin", "message": message})


@router.get("/{project_id}/members", response_model=list[MemberOut])
async def list_members(
    user: CurrentUser, db: DbSession, project_id: int,
) -> list[MemberOut]:
    # DP-05:成员列表对成员开放只读(成员需要知道找谁审批;待拍板①
    # 2026-12-02 裁定开放)。门 = 表 C ``member.read``(方案 §5.3;授权体系
    # 1g 的后端一半,与前端页签同一次上线):普通项目成员可读,非成员 404
    # 不泄露;私有空间与公共库不开放成员读 —— 表 C 那两格是「—」,容器不适用
    # (409 project_kind_no_members),与写面三端点(添加/改角色/移除,
    # ``member.manage``)同一口径。public 项目无成员行(§4 不变量)。
    proj = await require_project(
        db, user, project_id, "member.read",
        closed=_no_members("私有/公共项目无成员概念,没有成员列表"))
    rows = (await db.execute(
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.user_id))).all()
    # 成员 × 本项目资产数(A 级批次):owner 归属权威,按 (project_id,
    # owner_id) 一次 GROUP BY(照 list_projects 的 _group_n 模板)。
    from ..models.composer_scenario import ComposerScenario
    from ..models.suite import Suite

    async def _owner_n(stmt) -> dict[int, int]:
        return {uid: n for uid, n in (await db.execute(stmt)).all()}

    scenario_n = await _owner_n(
        select(ComposerScenario.owner_id, func.count())
        .where(ComposerScenario.project_id == project_id)
        .group_by(ComposerScenario.owner_id))
    suite_n = await _owner_n(
        select(Suite.owner_id, func.count())
        .where(Suite.project_id == project_id)
        .group_by(Suite.owner_id))
    # 行能力位(授权体系切片 2a,方案 §4.7):管理动作的资格与写面同键;末位
    # 有效管理员数每项目算一次,行内是纯函数(表 D)
    behaviors, valid_admins = await _viewer_actions(db, user, proj)
    return [_member_row(
        m, u, _actions_for(m, u, user.id, behaviors=behaviors,
                           valid_admins=valid_admins),
        scenarioCount=scenario_n.get(m.user_id, 0),
        suiteCount=suite_n.get(m.user_id, 0)) for m, u in rows]


@router.post("/{project_id}/members", response_model=MemberOut,
             status_code=status.HTTP_201_CREATED)
async def add_member(
    user: CurrentUser, db: DbSession, project_id: int, body: MemberIn,
) -> MemberOut:
    proj = await require_project(
        db, user, project_id, "member.manage",
        closed=_no_members("私有/公共项目无成员概念,不可添加成员"))
    await lock_project_write(db, user, proj, "member.manage",   # P1-7 + P2-8
                             target_user_id=body.userId)
    target = await db.get(User, body.userId)
    # 表 D「项目角色 · 新增」:授予资格 = 目标在职且非系统。可授的角色是
    # 三种全部(规则登记在表 D;请求体的取值白名单由测试钉着与它一致)
    if not grant_permits(PROJECT_ROLE, ADD,
                         MemberFacts(role=body.role, employed=employed(target))):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "member_invalid",
                    "message": "成员须为在职、非系统用户"})
    existing = (await db.execute(select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == body.userId))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "member_exists",
                    "message": f"用户已是项目成员:{target.username}"})
    m = ProjectMember(project_id=project_id, user_id=body.userId,
                      role=body.role, added_by=user.id)
    db.add(m)
    # 切片 3:这个人若有待审批的加入申请,随这次添加一并关闭(同一事务;
    # 申请行在成员行之后锁,与批准、直接加入同一锁序)
    await supersede_pending(db, project_id, body.userId, actor_id=user.id)
    # D10(授权体系切片 2e):通知当事人 —— 与成员行同一事务,添加回滚时通知
    # 一并撤销。申请被批准那条路另发 project_join.approved,这里不发第二次
    await notify_svc.create_notification(
        db, user_id=body.userId, type_="project_member.added",
        title="你已被添加为项目成员",
        body=f"{user.display_name or user.username} 把你添加为项目"
             f"「{proj.name}」的{ROLE_LABELS.get(body.role, body.role)}",
        link=f"/projects/{project_id}", commit=False)
    await db.commit()
    await _audit(db, user, "project.member_added", proj,
                 {"userId": m.user_id, "role": m.role})
    behaviors, valid_admins = await _viewer_actions(db, user, proj)
    return _member_row(m, target, _actions_for(
        m, target, user.id, behaviors=behaviors, valid_admins=valid_admins))


@router.get("/{project_id}/members/{member_user_id}/role-impact",
             response_model=RoleImpactOut)
async def get_role_impact(
    user: CurrentUser, db: DbSession, project_id: int, member_user_id: int,
    action: Literal["change_role", "remove", "leave", "disable"]
    = "change_role",
    targetRole: Literal["admin", "member", "user"] | None = None,
) -> RoleImpactOut:
    """动线评审高#2:改角色 / 移除前的只读影响预览(降级/移除/停用共面)。

    权限同写面 member.manage(只提示操作者有权知道的明细);紧急移除仍可
    直接执行,预览不是闸。查询集与写侧同源(见 RoleImpactOut 文档串)。
    ``action``(第三轮 P2-03)= 即将执行的动作,与对应写操作的影响判定
    同口径:change_role 按 ``targetRole`` 对**原角色**算(降出 admin →
    令牌失格;降入/同级 → 无新增影响 —— member→user 令牌本就不可用,
    不重复提示;patch 写侧不动订阅);remove / leave → 令牌失格 + 本项目
    idle+running 订阅联动暂停(写侧 ``_after_member_left`` 同一集合);
    disable → 令牌失格 + **只 idle** 订阅暂停(写侧
    pause_subscriptions_of_deactivated 只动 idle,running 由认领闸兜底
    —— 修前借了移除的谓词,虚报 running 暂停)。旧客户端不带参数 =
    change_role 不带 targetRole:按「原角色是 admin 才可能降出」判
    (member/user 原角色不会新增失格,不虚报)。"""
    await require_project(
        db, user, project_id, "member.manage",
        closed=_no_members("私有/公共项目无成员概念,没有角色影响可看"))
    m = (await db.execute(select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == member_user_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"member not found: {member_user_id}"})
    from ..models.access_token import AccessToken
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..services.access_token import PROJECT_KIND

    toks = (await db.execute(
        select(AccessToken.id, AccessToken.name).where(
            AccessToken.kind == PROJECT_KIND,
            AccessToken.project_id == project_id,
            AccessToken.principal_id == member_user_id,
            AccessToken.revoked_at.is_(None)).order_by(
                AccessToken.id))).all()
    # 评审 P1-04 修:与写侧 pause_instances_of_removed_member 同一谓词 ——
    # 本项目未移除模板上、该成员的订阅;此前按 holder 全局读,跨项目信息
    # 进预览、本项目的反而漏列。第三轮 P2-03:状态域按动作分 —— remove/
    # leave 联动动 idle+running;disable(pause_subscriptions_of_deactivated)
    # 只动 idle,running 不列(写侧在飞的由认领闸兜底,预览不虚报)
    tpl_ids = (await db.execute(select(IntegrationTask.id).where(
        IntegrationTask.project_id == project_id,
        IntegrationTask.removed_at.is_(None)))).scalars().all()
    sub_ids: list[int] = []
    if tpl_ids and action in ("remove", "leave", "disable"):
        sub_ids = list((await db.execute(
            select(IntegrationSubscription.id).where(
                IntegrationSubscription.template_id.in_(tpl_ids),
                IntegrationSubscription.holder_id == member_user_id,
                IntegrationSubscription.state.in_(
                    ("idle",) if action == "disable" else ("idle", "running")),
            ).order_by(IntegrationSubscription.id))).scalars().all())
    # 令牌失格:离开成员关系(remove/leave/disable),或降出 admin
    # (change_role:原角色 admin ∧ targetRole 非 admin —— 写侧
    # notify_holder_lost 的调用条件 = demoted 或离场)。member→user 不列:
    # 令牌本就不可用,没有**新增**影响(修前只看目标角色,虚报)。
    # targetRole 未带(旧客户端)按原角色判:admin 才可能降出(保守但不
    # 虚报 —— member/user 的令牌此刻就不可用,与本次操作无关)
    demote = (action == "change_role"
              and m.role == ProjectMember.ROLE_ADMIN
              and (targetRole is None or targetRole != ProjectMember.ROLE_ADMIN))
    tok_matters = action in ("remove", "leave", "disable") or demote
    return RoleImpactOut(
        userId=member_user_id,
        tokens=[RoleImpactTokenOut(id=tid, name=name, kind="project")
                for tid, name in (toks if tok_matters else [])],
        subscriptions=sub_ids)


@router.patch("/{project_id}/members/{member_user_id}",
              response_model=MemberOut)
async def patch_member(
    user: CurrentUser, db: DbSession, project_id: int,
    member_user_id: int, body: MemberPatchIn,
) -> MemberOut:
    proj = await require_project(
        db, user, project_id, "member.manage",
        closed=_no_members("私有/公共项目无成员概念,不可修改成员"))
    await lock_project_write(db, user, proj, "member.manage",   # P1-7 + P2-8
                             target_user_id=member_user_id)
    m = (await db.execute(select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == member_user_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"member not found: {member_user_id}"})
    # 表 D「项目角色 · 改角色」:撤销资格 = 操作之后项目仍有有效管理员(与 DB
    # 触发器 project_member_admin_invariant 同口径:在职 ∧ 非系统;M5 收口:
    # 统计全部 admin 行会在存在非活跃 admin 时误判,API 放行、提交撞触发器
    # 500)。目标不要求在职;能落的角色只有现角色时,别的角色一律 409
    facts = await _member_facts(db, m)
    if body.role not in grantable_roles(CHANGE, facts):
        raise _last_admin_blocked("最后一个项目管理员不能降级(项目不能无人可管)")
    demoted = (m.role == ProjectMember.ROLE_ADMIN
               and body.role != ProjectMember.ROLE_ADMIN)
    # 审计前值(授权体系切片 2e):改之前的角色
    role_from = m.role
    m.role = body.role
    if role_from != body.role:
        # D10(授权体系切片 2e):角色真的变了才通知当事人;改成原角色的空操作
        # 不发。与成员行同一事务 —— 提交撞末位约束回滚时通知一并撤销
        await notify_svc.create_notification(
            db, user_id=member_user_id, type_="project_member.role_changed",
            title="项目角色已变更",
            body=f"{user.display_name or user.username} 把你在项目"
                 f"「{proj.name}」的角色从{ROLE_LABELS.get(role_from, role_from)}"
                 f"改为{ROLE_LABELS.get(body.role, body.role)}",
            link=f"/projects/{project_id}", commit=False)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        # 评审五轮 P2-5:延迟约束触发器在**提交期**发火 —— 兜底映射
        # 409(项目行锁已把 API 并发面收掉,此映射覆盖绕过应用预检的
        # 直写/存量路径),不再以未映射 500 收场
        if _is_admin_invariant(e):
            raise _last_admin_blocked(
                "最后一个项目管理员不能降级(项目不能无人可管)") from e
        raise
    if demoted:
        # M2b Q2:降级的管理员若是项目令牌负责人 → 提醒其余管理员换绑
        from .project_tokens import notify_holder_lost
        await notify_holder_lost(db, project_id, member_user_id)
    await _audit(db, user, "project.member_role_changed", proj,
                 {"userId": member_user_id, "role": body.role,
                  "role_from": role_from})
    behaviors, valid_admins = await _viewer_actions(db, user, proj)
    target = await db.get(User, member_user_id)
    return _member_row(m, target, _actions_for(
        m, target, user.id, behaviors=behaviors, valid_admins=valid_admins))


@router.delete("/{project_id}/members/{member_user_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user: CurrentUser, db: DbSession, project_id: int, member_user_id: int,
) -> None:
    proj = await require_project(db, user, project_id, "member.manage")
    await lock_project_write(db, user, proj, "member.manage",   # P1-7 + P2-8
                             target_user_id=member_user_id)
    # 评审四轮 P1-1:remove 同样受归档闸(与 add/patch 同口径,由表 C
    # ``member.manage`` 的扩张档管)—— 公共项目恒 active(恰一行、不可删
    # 不可改),B1 遗留行清理通道不受影响;归档 normal 项目撤销成员访问 =
    # 管理写,冻结。
    #
    # 公共项目**不设** add/patch 同款的「容器不适用」409:
    # remove 是 B1 窗口期遗留成员行的唯一 API 补救通道 —— 全闸会把病害
    # 锁进库(can_run_scenario 纯查成员表,残留行即活越权面)。表 C 给公共库
    # 的 ``member.manage`` 登记的就是这一格(pa,「仅清理遗留行」)。放行
    # 删除 = 朝「公共项目无成员行」不变量收敛;存量行当前为 0,语义不变。
    m = (await db.execute(select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == member_user_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"member not found: {member_user_id}"})
    # 表 D「项目角色 · 移除」:末位有效管理员不可移(撤销资格,与 DB 触发器
    # 同口径;目标不要求在职 —— 停用的成员可移除)
    if not revoke_permits(PROJECT_ROLE, REMOVE, await _member_facts(db, m)):
        raise _last_admin_blocked("最后一个项目管理员不能移除(项目不能无人可管)")
    # 评审四轮 P2-8:审计**并入最终事务**(commit=False)—— 修前
    # audit.record 自带 commit 在写点中途提交,释放刚锁定的成员行:
    # 固定序锁形同虚设,末位管理员预检退化回 TOCTOU(并发交错下以
    # CheckViolation 500 收场)
    await _audit(db, user, "project.member_removed", proj,
                 {"userId": member_user_id}, commit=False)
    # D10(授权体系切片 2e):通知被移出的当事人,与删除同一事务。自助退出
    # 不发 —— 当事人就是操作者
    await notify_svc.create_notification(
        db, user_id=member_user_id, type_="project_member.removed",
        title="你已被移出项目",
        body=f"{user.display_name or user.username} 把你移出了项目"
             f"「{proj.name}」",
        link="/projects", commit=False)
    await db.delete(m)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        # 评审五轮 P2-5:同 patch —— 提交期延迟约束触发器兜底映射 409
        if _is_admin_invariant(e):
            raise _last_admin_blocked(
                "最后一个项目管理员不能移除(项目不能无人可管)") from e
        raise
    await _after_member_left(db, project_id, member_user_id)


@router.post("/{project_id}/members/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_project(
    user: CurrentUser, db: DbSession, project_id: int,
) -> None:
    """自助退出(D9,授权体系切片 2a):成员本人退出项目。

    门 = 表 C ``member.leave``(普通项目任意成员;非成员与不存在同形 404;
    归档起 409)。末位保护沿用移除的(表 D「项目角色 · 自助退出」):最后
    一名有效项目管理员退不了 —— 先指定另一名项目管理员。离场后的连带与被
    移除相同(令牌负责人失格提醒、本人订阅的模板实例暂停)。"""
    proj = await require_project(
        db, user, project_id, "member.leave",
        closed=_no_members("私有/公共项目无成员概念,无退出可言"))
    await lock_project_write(db, user, proj, "member.leave",   # P1-7:锁本人的成员行
                             target_user_id=user.id)
    m = (await db.execute(select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id))).scalar_one_or_none()
    if m is None:
        # 锁前锁后之间被移出:与不可见同口径
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"project not found: {project_id}"})
    if not revoke_permits(PROJECT_ROLE, LEAVE, await _member_facts(db, m)):
        raise _last_admin_blocked("最后一个项目管理员不能退出(项目不能无人可管)")
    # 与手动添加同一动作入审计:project.member_removed,detail.via 区分来源
    await _audit(db, user, "project.member_removed", proj,
                 {"userId": user.id, "via": "leave"}, commit=False)
    await db.delete(m)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        # 同移除 / 改角色(评审五轮 P2-5):预检过了、提交期延迟约束触发器才
        # 发火的路径(锁外的并发改变了有效管理员数)兜底映射 409,不以 500 收场;
        # 审计写在同一事务里,随回滚一并撤销
        if _is_admin_invariant(e):
            raise _last_admin_blocked(
                "最后一个项目管理员不能退出(项目不能无人可管)") from e
        raise
    await _after_member_left(db, project_id, user.id)


async def _after_member_left(db: AsyncSession, project_id: int,
                             member_user_id: int) -> None:
    """成员离场(被移除 / 自助退出)之后的连带,提交之后做:被移出成员若是
    项目令牌负责人 → 提醒其余管理员换绑(M2b Q2);其在本项目模板上的持有
    实例(含自建的 owner 实例)联动暂停(01-03 §4.1)—— 执行前成员闸是权威,
    这里是即时收口 + 人话通知。"""
    from ..services import integration_runner as _ir
    from .project_tokens import notify_holder_lost

    await notify_holder_lost(db, project_id, member_user_id)
    await _ir.pause_instances_of_removed_member(project_id, member_user_id)
