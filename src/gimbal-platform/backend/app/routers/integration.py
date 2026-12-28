"""外部系统集成路由:功能(模板)CRUD + 手动执行 + 批量卡片 +
令牌注册面。

《GIMBAL-外部系统集成架构设计》§9 + webhook v4 §5.2:模板软删;
令牌注册的任务按 ``token_id`` 隔离(令牌只能管理本令牌注册的);
JWT 管理者可解绑令牌。模板的改与删读表 C ``integration.manage``
(授权体系切片 1f-①,见 :func:`_require_manage`);读面与订阅面读
``project.read`` / ``integration.subscribe`` / ``integration.subscription.manage``
(切片 1f-②,见 :func:`_require_readable`);平台凭证面随平台模式退役。
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import (
    lock_project_write,
    require_project,
    require_project_write,
)
from ..core.db import get_db
from ..core.deps import CurrentUser, principal_or_user
from ..models.composer_scenario import ComposerScenario
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from ..models.project import Project
from ..models.user import User
from ..services import access_token as at_svc
from ..services import audit as audit_svc
from ..services import integration_runner
from ..services.access_token import Principal
from ..services.cron_expr import CronError, describe_cron, parse_cron
from ..services.project_access import can_view_project
from ..services.run_semantics import working_preview
from ._ownership import can, has_capability

DbSession = Annotated[AsyncSession, Depends(get_db)]
PrincipalIn = Annotated[Principal, Depends(principal_or_user)]
router = APIRouter(prefix="/integration", tags=["integration"])


def _bad(code: str, message: str, status: int = 422,
         **extra) -> HTTPException:
    return HTTPException(status_code=status,
                         detail={"code": code, "message": message, **extra})


def _iso(dt: datetime | None) -> str | None:
    """UTC naive 归一后再拼 Z(asyncpg 读 timestamptz 回 aware,直接
    isoformat 会产出 "+00:00Z" 双后缀,前端解析失败显示空)。"""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt.isoformat() + "Z"


#: 公共库上改 / 删被行级挡下时的人话(公共模板人人可见,无权即 403)
_MANAGE_HINT = {
    "patch": "公共模板只有维护者能修改(平台模板:技术运营)",
    "delete": "公共模板只有维护者能删除(平台模板:技术运营)",
}


def _tpl_frozen(project_status: str) -> HTTPException:
    """生命周期冻结的 409(与项目面统一门同码 ``project_not_active``;文案
    沿用集成模板这一面的说法)。"""
    return _bad(
        "project_not_active",
        f"项目状态为 {project_status},归档起禁止修改或删除集成模板(§13.1)",
        409)


async def _require_manage(
    db, principal: Principal, tpl: IntegrationTask, *, face: str = "patch",
    shrink: bool = False,
) -> None:
    """模板管理门(授权体系切片 1f-①,方案 §4.4 / 附 A):改与删同门。

    * 令牌主体只认本令牌注册的行 —— 行事实「注册令牌」
      (:data:`app.authz.row_rules.ROW_FACTS`,由 :func:`_token_owns` 求值):
      不满足 404,不泄露存在性。令牌身份之外还要叠负责人在这个项目里的
      资格,表 C 的格照常判(§3.9:令牌匹配是收窄规则,不替代项目资格)。
    * 项目级上界 = 表 C ``integration.manage``:私有空间属主、普通项目
      可写角色(D4:属主不留特权)、公共库整格交给行级。改与删是扩张动作,
      归档 / 删除态 409。``shrink`` 给「只解绑令牌」用(停回调、实例暂停,
      收缩动作):键换成 ``integration.unbind`` —— 格与 ``integration.manage``
      相同,生命周期是收缩档,归档项目上照常可做,删除态 409。
    * 公共库的行级那一段紧随门后:表 B ``integration_template.write`` ——
      现任维护者,或平台模板 × Admin+(谓词 ``platform_admin``)。私有空间
      与普通项目的行级结论与项目级的格重合,门已经判过,不再判一遍。
    """
    if tpl.project_id is None or (
            principal.is_token and not _token_owns(principal, tpl)):
        raise _bad("not_found", "功能不存在", 404)
    # 两个键各写成调用里的字面量:拒绝提示的守卫按字面量追踪传给门的键
    if shrink:
        proj = await require_project_write(
            db, principal, tpl.project_id, "integration.unbind",
            frozen_as=_tpl_frozen, row_ok=True)
    else:
        proj = await require_project_write(
            db, principal, tpl.project_id, "integration.manage",
            frozen_as=_tpl_frozen, row_ok=True)
    if proj.kind == Project.KIND_PUBLIC and not await can(
            db, principal.user, "integration_template", "write", tpl):
        raise _bad("forbidden", _MANAGE_HINT[face], 403)


def _tpl_missing() -> HTTPException:
    """模板不存在的回答(这一面的 404 形状;不可见与不存在同形)。"""
    return _bad("not_found", "功能不存在", 404)


def _tpl_gone(principal, tpl: IntegrationTask) -> bool:
    """模板对这个人不存在:已软删、不在任何项目里,或者令牌主体不是它的
    注册方(行事实「注册令牌」)。"""
    return (tpl.removed_at is not None or tpl.project_id is None
            or (getattr(principal, "is_token", False)
                and not _token_owns(principal, tpl)))


def _own_404(e: HTTPException) -> None:
    """门自己的可见性 404 换成这一面的 404 形状(与不存在同形);端点登记的
    容器约束(``closed``)原样抛。"""
    if e.status_code == 404 and (
            not isinstance(e.detail, dict) or e.detail.get("code") == "not_found"):
        raise _tpl_missing() from None


async def _readable(db, user, tpl: IntegrationTask) -> bool:
    """模板对这个人可见吗(列表 / 卡片逐行过滤用;授权体系切片 1f-②):
    未软删,且所在项目他看得到 —— 与统一门的可见性步同源
    (:func:`app.services.project_access.can_view_project`:私有空间属主、
    公共库全员、普通项目成员,Admin+ 不旁路)。表 C ``project.read`` 的格与
    可见性逐一重合,逐行过滤不必再走一遍门。"""
    if tpl.removed_at is not None or tpl.project_id is None:
        return False
    proj = await db.get(Project, tpl.project_id)
    return proj is not None and await can_view_project(db, user.id, proj)


async def _require_readable(
    db, principal, tpl: IntegrationTask, *, key: str = "project.read",
    closed: Mapping[str, HTTPException] | None = None,
) -> Project:
    """单个模板面上的门(读;授权体系切片 1f-②):模板所在项目的统一门,按
    ``key`` 判可见性、容器约束、权限与生命周期。

    * 令牌主体只认本令牌注册的行(行事实「注册令牌」);已软删的行对谁都
      不可见。不可见沿用这一面的 404 形状(与不存在同形,不泄露存在性)。
    * ``key``:读面 ``project.read``(读档,任何状态可读);订阅面的扩张动作
      ``integration.subscribe``(确认、启动:仅活动);收缩动作
      ``integration.subscription.manage``(退订、自暂停:收缩档,活动与归档
      可做、删除态冻结)。生命周期一律按键自己的档判,不走不看生命周期的
      ``require_qualified`` —— 那只给「按写键判资格的读面」用。订阅面的
      行级那一段是「自己的订阅」,由随后的 ``_my_subscription`` 判,所以带
      ``row_ok``。
    * ``closed``:公共模板没有订阅这回事(AC-50),各端点自己的回答。

    写端点用 :func:`_require_writable`:同一道门,过门之后带锁内重验。读写
    各走各的函数 —— 写点锁内重验的守卫按调用链判定,合在一个函数里按形参
    分叉,读端点会被算成带了锁。"""
    if _tpl_gone(principal, tpl):
        raise _tpl_missing()
    try:
        return await require_project(
            db, principal, tpl.project_id, key, closed=closed, row_ok=True)
    except HTTPException as e:
        _own_404(e)
        raise


async def _require_writable(
    db, principal, tpl: IntegrationTask, *, key: str,
    closed: Mapping[str, HTTPException] | None = None,
) -> Project:
    """单个模板面上的门(写;写点锁内重验):与 :func:`_require_readable`
    同一道门,过门之后立刻锁内重验 —— 锁紧跟在门后,持有到请求的事务结束。
    ``key`` 由写端点给:扩张与收缩动作各自的键,生命周期按键自己的档判。"""
    if _tpl_gone(principal, tpl):
        raise _tpl_missing()
    try:
        return await require_project_write(
            db, principal, tpl.project_id, key, closed=closed, row_ok=True)
    except HTTPException as e:
        _own_404(e)
        raise


def _token_owns(principal: Principal, tpl: IntegrationTask) -> bool:
    """令牌面的可见/管理判定(§2.2):只认**本令牌**注册的模板,已软删
    的不出;不满足一律 404(不泄露存在性)。按项目可见性判的读门
    (``_readable`` / ``_require_readable``)不能用于令牌面。这就是行事实
    「注册令牌」的求值
    (:data:`app.authz.row_rules.ROW_FACTS`)。"""
    return (tpl.removed_at is None
            and tpl.token_id is not None
            and tpl.token_id == principal.token_id)


async def _my_subscription(db: AsyncSession, tpl: IntegrationTask, user):
    """当前用户的订阅(**只读**,W0a① 播种收口:订阅即确认,不建行)。"""
    return await integration_runner.get_subscription(db, tpl.id, user.id)


async def _managed_subscription(
    db: AsyncSession, tpl: IntegrationTask,
) -> IntegrationSubscription | None:
    """管理动作(解绑等)的目标订阅 —— 注册方(属主)自己的订阅
    (此前取「该模板 id 最小的实例」,只是靠创建顺序碰巧正确 ——
    订阅者订阅先建时暂停会落到别人头上的陷阱)。
    平台唯一实例分支随平台模式退役。"""
    holder = tpl.owner_id
    if holder is None:
        return None
    return await integration_runner.get_subscription(db, tpl.id, holder)


def _tpl_out(db_tpl: IntegrationTask, sub: IntegrationSubscription | None,
             current: User, *, token: Any = None,
             auth_aliases: list[str] | None = None,
             subscribed: bool | None = None) -> dict:
    out = {
        "id": db_tpl.id,
        "name": db_tpl.name,
        "ownerId": db_tpl.owner_id,
        "mine": db_tpl.owner_id == current.id,
        "visibility": ("public" if db_tpl.project_id is not None else "private"),
        # S7.0 三区:普通项目模板与公共模板在 visibility 里同为 "public",
        # projectId 让前端区分所属项目(项目页签徽标)
        "projectId": db_tpl.project_id,
        "targetType": db_tpl.target_type,
        "scenarioId": db_tpl.scenario_id,
        "suiteId": db_tpl.suite_id,
        # D8(1C):fork 来源快照 —— 永久保留 fork 时刻的公共源版本;
        # 非 fork 模板为 None。软引用不设 FK,源删除不级联。
        "sourceTemplateId": db_tpl.source_template_id,
        "sourceTemplateVersion": db_tpl.source_template_version,
        # 建议值(D7:模板只提供建议;确认值随订阅行,见 instance 确认面)
        "schemeId": db_tpl.scheme_id,
        "targetSystem": db_tpl.target_system,
        "triggerCron": db_tpl.trigger_cron,
        "cronText": describe_cron(db_tpl.trigger_cron),
        "resultPolicy": db_tpl.result_policy,
        "cardTemplate": db_tpl.card_template,
        "removed": db_tpl.removed_at is not None,
        "instance": _sub_out(sub) if sub else None,
    }
    if auth_aliases is not None:
        # W0b④:消费面字段(创建/列表/订阅回显供 W1/W2 前端)
        out["authAliases"] = auth_aliases
    if subscribed is not None:
        out["subscribed"] = subscribed
    # D12:公共模板对非属主隐藏 token/client_ref —— 注册方的集成关系
    # 不外泄;属主/ops.write(平台身份对象面,表 A 驱动)可见。
    if has_capability(current, "ops.write") or db_tpl.owner_id == current.id:
        out["tokenId"] = db_tpl.token_id
        if token is not None:
            out["tokenName"] = token.name
            out["tokenKind"] = token.kind
        out["clientRef"] = db_tpl.client_ref
    return out


async def _missing_credentials(
    db: AsyncSession, aliases: list[str], holder_id: int | None,
    *, project_id: int | None = None,
) -> list[str]:
    """持有人/项目池中未装载的身份条目全集(W0b④;与执行期暂停判定
    同口径 —— 重构:条目→ref→账户,取用单源 pick_bindings;§8.3 取用
    不校验标签 —— 不再解析环境,「缺」只取决于池内有无可用账户)。
    S8:``project_id`` 非空 = 实例用项目凭证 → 项目池。"""
    if not aliases or (holder_id is None and project_id is None):
        return [] if not aliases else list(aliases)
    from ..services.run_prepare import pick_bindings

    if project_id is not None:
        picked = await pick_bindings(db, None, aliases, cred_project_id=project_id)
    else:
        picked = await pick_bindings(db, holder_id, aliases)
    have = {p.slot for p in picked}
    return [a for a in aliases if a not in have]


async def _tpl_out_full(
    db: AsyncSession, tpl: IntegrationTask,
    sub: IntegrationSubscription | None, user: User,
    *, actor: Any = None, capabilities: dict[str, bool] | None = None,
) -> dict:
    """消费面组装:authAliases / missingCredentials / subscribed / 行能力位。
    missing 的持有人 = 当前查看者(「我缺什么」)。令牌面:tokenId/
    tokenName 一并回显。平台持有人口径随平台模式退役。

    ``capabilities``:行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
    ``integration_template``,十一个位),与各端点的门同一次登记。列表给批量
    求好的位;没给就现算(详情 / 写回包),``actor`` 是求值的主体 —— 入站分流
    的 ``Principal`` 要原样传(令牌身份留给主体类型收窄),缺省按 ``user``。"""
    from ..models.access_token import AccessToken
    aliases = await integration_runner.auth_aliases_view(db, tpl)
    holder = user.id
    missing = await _missing_credentials(
        db, aliases, holder,
        project_id=(await integration_runner.instance_cred_project_id(
            db, sub, tpl) if sub is not None else None))
    subscribed = sub is not None
    token = await db.get(AccessToken, tpl.token_id) if tpl.token_id else None
    out = _tpl_out(tpl, sub, user, token=token,
                   auth_aliases=aliases, subscribed=subscribed)
    # 管理权的旧投影 canManage 随授权体系切片 2c ⑥ 退役:前端的行动作
    # (改 / 删 / 解绑 / 订阅 …)一律读下面的行能力位,与各端点的门同一次登记。
    if capabilities is None:
        from ..services import row_caps

        capabilities = (await row_caps.for_row(
            db, actor if actor is not None else user,
            "integration_template", tpl)).capabilities
    out["capabilities"] = capabilities
    # S8:普通项目模板可选凭证来源(项目 / 个人)
    out["projectCredentialsAvailable"] = (
        await integration_runner.normal_project_of(db, tpl) is not None)
    if sub is not None:
        out["instance"] = _sub_out(sub, missing=missing)
    return out


def _sub_out(sub: IntegrationSubscription | None,
             *, missing: list[str] | None = None) -> dict:
    """订阅读面(0071):确认后的 cron/映射以订阅行为准;schemeUid
    一并返回(§11.5:Scheme 身份的比较一律用它)。"""
    if sub is None:
        return {"state": "none", "enabled": False,
                "lastRunAt": None, "lastError": "", "pausedReason": "",
                "nextRunAt": None, "failStreak": 0,
                "runStatus": "", "checkStatus": "", "checkMessage": "",
                "checkChangedAt": None, "missingCredentials": [],
                "schemeUid": None}
    return {
        "state": sub.state,
        "enabled": sub.enabled,
        "runStatus": sub.run_status or "",
        "checkStatus": sub.check_status or "",
        "checkMessage": sub.check_message or "",
        "checkChangedAt": _iso(sub.check_changed_at),
        "lastRunAt": _iso(sub.last_run_at),
        "lastError": sub.last_error,
        "pausedReason": sub.paused_reason,
        "nextRunAt": _iso(sub.next_run_at),
        "failStreak": sub.fail_streak,
        # W0b④:缺失别名全集(与暂停判定同口径 = 任一缺失即列)
        "missingCredentials": missing or [],
        # S8:订阅凭证来源(project = 项目凭证;personal = 持有人个人)
        "credentialSource": sub.credential_source or "personal",
        # 确认值(订阅行固化;模板建议变化不覆盖)
        "triggerCron": sub.trigger_cron,
        "cronText": describe_cron(sub.trigger_cron),
        "resultPolicy": sub.result_policy,
        "targetSystem": sub.target_system,
        # §11.5:固化身份;raw 无 UID
        "schemeUid": sub.scheme_uid,
        "schemeChoice": sub.scheme_choice,
        "schemeId": sub.scheme_id,
    }


# ── 模板 CRUD ───────────────────────────────────────────────────

class TaskIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    scenarioId: str = Field(min_length=1, max_length=128)
    schemeId: str | None = None
    # 兼容字段:平台模式退役、identity_mode 列删除(0039)后不再落库;
    # 只接受 personal(传 platform → 422),旧调用方带上也不报错
    identityMode: Literal["personal"] = "personal"
    triggerCron: str = "*/5 * * * *"
    resultPolicy: str = "latest"
    cardTemplate: str = "status"
    visibility: str = "private"
    # authz M2a S7.0:在该项目内新建(引用的场景须在同一项目;门 = 项目
    # 成员;与 visibility=public 互斥 —— 公共模板只走公共项目)
    projectId: int | None = Field(default=None, ge=1)
    targetSystem: str = ""
    # 令牌注册面(§2.2);JWT 调用可带但无回调语义
    clientRef: str | None = Field(default=None, max_length=128)
    callbackPath: str | None = Field(default=None, max_length=256)


class TaskPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    schemeId: str | None = None
    triggerCron: str | None = None
    resultPolicy: str | None = None
    visibility: str | None = None
    targetSystem: str | None = None
    # JWT 管理者解绑令牌(D26):显式 null = 解绑;令牌路径不能解绑。
    # ``tokenId`` 其他取值一律 422(绑定关系只在创建时定)。
    tokenId: int | None = None
    clientRef: str | None = Field(default=None, max_length=128)
    callbackPath: str | None = Field(default=None, max_length=256)


@router.get("/tasks")
async def list_tasks(principal: PrincipalIn, db: DbSession,
                     request: Request) -> dict:
    """可见模板(跨项目聚合保留面):我的私有 + 公共项目(全员)+
    我所在项目(S7.0 三区,``_readable`` 同口径;Admin+ 管理视图全见);
    软删的不出。令牌(§2.2):只回本令牌注册的模板。项目镜头(切片 12
    退役 ``?projectId=``)走项目路径 ``GET /projects/{id}/integration-tasks``;
    再带 ``projectId`` 一律 422 指路(不静默忽略)。

    P3.2(已知欠账,暂记不修):每行算 authAliases / missingCredentials
    要单独装载场景 + 方案并查凭证池(N+1);当前数据量小可接受,
    行数上去后按「场景/方案批量取 + 凭证池一次查」批量化。"""
    if request.query_params.get("projectId") is not None:
        raise HTTPException(
            422, detail={"code": "project_path_required",
                         "message": "项目镜头走项目路径 GET "
                                    "/projects/{id}/integration-tasks"
                                    "(projectId 查询参数已退役)"})
    return await _list_tasks_core(principal=principal, db=db,
                                  project_id=None)


async def _list_tasks_core(
    principal: PrincipalIn, db: DbSession, *, project_id: int | None,
) -> dict:
    """列表核心(全局聚合面 + 项目薄路由共用同一实现;``project_id``
    = 项目镜头,由项目路由显式传入)。"""
    user = principal.user
    q = select(IntegrationTask).where(
        IntegrationTask.removed_at.is_(None),
    )
    if principal.is_token:
        q = q.where(IntegrationTask.token_id == principal.token_id)
    if project_id is not None:
        # S7.0 项目详情「集成任务」页签
        q = q.where(IntegrationTask.project_id == project_id)
    rows = (await db.execute(q.order_by(IntegrationTask.id.desc()))).scalars().all()
    visible = [t for t in rows if principal.is_token
               or await _readable(db, user, t)]
    # 行能力位(授权体系切片 2b):批量求值(上下文、所属项目、我的订阅各一条
    # 查询);``principal`` 原样传,令牌身份留给主体类型收窄
    from ..services import row_caps

    caps = await row_caps.attach(db, principal, visible, "integration_template")
    out = []
    for t in visible:
        sub = await integration_runner.get_subscription(
            db, t.id, user.id)   # W0a①:列表只读不播种
        out.append(await _tpl_out_full(db, t, sub, user,
                                       capabilities=caps[t.id].capabilities))
    return {"items": out}


@router.post("/tasks", status_code=201)
async def create_task(body: TaskIn, principal: PrincipalIn,
                      db: DbSession) -> dict:
    """新建集成模板(UPC M4 切片 12 收敛后的保留面):

    - **个人区缺省归属面**:交互主体 + 私有模板 + 场景在本人默认私有
      空间(§11.5 同区闸不变);
    - **项目令牌注册面**(§2.2 M5):令牌主体 ``body.projectId`` 钉死
      本项目,zone 锁不泄露。

    交互主体的 ``body.projectId`` 与 ``visibility=public`` 翻转随项目
    路径退役 —— 一律 422 指路 ``POST /projects/{id}/integration-tasks``
    (公共模板走公共项目路径,`_create_task_core` 同一实现)。"""
    if not principal.is_token and (body.projectId is not None
                                   or body.visibility == "public"):
        raise _bad(
            "integration_task_project_path_required",
            "项目内/公共集成模板走项目路径创建:"
            "POST /projects/{id}/integration-tasks", 422)
    return await _create_task_core(body=body, principal=principal, db=db)


async def _create_task_core(body: TaskIn, principal: PrincipalIn,
                            db: DbSession) -> dict:
    """创建核心(全局保留面 + 项目薄路由共用同一实现;公共路径 =
    平台模板创建面由项目路由前置钉 visibility)。"""
    user = principal.user
    if body.callbackPath is not None \
            and not at_svc.valid_callback_path(body.callbackPath):
        raise _bad(
            "callback_path_invalid",
            "callbackPath 必须是以 / 开头的路径段(不含协议与主机)")
    try:
        parse_cron(body.triggerCron)
    except CronError as e:
        raise _bad("cron_invalid", str(e)) from None
    if body.resultPolicy not in ("latest", "on_change"):
        raise _bad("result_policy_invalid", "resultPolicy ∈ latest | on_change")
    if body.visibility not in ("private", "public"):
        raise _bad("visibility_invalid", "visibility ∈ private | public")
    if body.projectId is not None and body.visibility == "public":
        raise _bad("project_visibility_conflict",
                   "projectId 与 visibility=public 互斥(公共模板只走公共项目)")
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == body.scenarioId))).scalar()
    if scen is None:
        raise _bad("scenario_not_found", f"场景不存在: {body.scenarioId}", 404)
    if principal.project_id is not None:
        # M2b Q2 项目令牌注册(M5):模板只能落本项目、引用本项目场景
        # (区锁 404 不泄露存在性);公共模板不开放
        if body.visibility == "public":
            raise _bad("project_token_public_forbidden",
                       "项目令牌只能注册本项目的集成模板", 422)
        if body.projectId is None:
            body.projectId = principal.project_id
        if (body.projectId != principal.project_id
                or at_svc.zone_locked_out(principal, scen.project_id)):
            raise _bad("scenario_not_found",
                       f"场景不存在: {body.scenarioId}", 404)
    if body.projectId is not None:
        from ..services.zone import ProjectCreateDenied, ensure_can_create_in_project
        try:
            await ensure_can_create_in_project(
                db, user.id, body.projectId, key="integration.create")
        except ProjectCreateDenied as e:
            raise _bad(e.code, e.message, e.status) from None
        if scen.project_id != body.projectId:
            raise _bad("scenario_not_in_project",
                       "项目内的集成模板只能引用本项目的场景", 422)
    # S1.3 引用闸按模板可见性分流:私有/个人模板 = 可执行判(自己的 ∨
    # 项目内可跑的);公共模板 = 引用公共副本 ∧ 维护者(公共副本的
    # ``owner_id`` 就是维护者;表 B 的 write 不含维护者,公共副本不就地改,
    # 所以这里看维护者身份本身 —— 公共副本对谁都不可直接执行,公共内容
    # 走订阅而非直跑)
    from ._ownership import can_run_scenario, is_row_owner

    if body.visibility == "public":
        from ..services.zone import public_project_id

        if scen.project_id != await public_project_id(db):
            raise _bad("scenario_not_public",
                       "场景未发布到公共项目,先发布场景再公开模板", 422)
        if not is_row_owner(user, scen):
            raise _bad("scenario_not_owned", "只能引用你维护的公共场景")
    elif not await can_run_scenario(
            db, user, scenario_id=scen.scenario_id,
            owner_id=scen.owner_id, project_id=scen.project_id):
        raise _bad("scenario_not_owned",
                   "只能引用你可执行的场景(自己的 / 项目内的)")
    # §11.5(复核 P1):模板与实际执行目标**同区** —— 私有模板缺省落
    # 注册者默认私有空间;目标场景在普通/公共项目(可执行判放行的
    # 「项目内可跑」面)时必须显式指定 projectId 将模板落入同区,否则
    # 创建即拒绝。否则模板与目标分叉:派发成员门只看模板项目、指纹
    # 不含目标项目成员关系,持有人被移出场景项目后仍可调度。
    if body.visibility == "private" and body.projectId is None:
        from ..services.project_space import get_default_private_project
        _space = await get_default_private_project(db, user.id)
        if _space is None or scen.project_id != _space.id:
            raise _bad(
                "scenario_not_in_project",
                "模板与执行目标须同区(§11.5):普通项目场景须显式指定"
                " projectId 把模板落入同一项目;缺省只接受你私有空间内"
                "的场景", 422)
    # S0①(个人侧方案 G-A):方案必须属于该场景(run_precheck 同款
    # 场景限定);§20.3 schedule 创建面(§11.5 将生效配方):显式绑定
    # 查该行,未绑定 = 默认方案 —— 写点即核对,不再等订阅/派发闸。
    await _require_scheme_ready(db, scen, body.schemeId or None)
    if principal.is_token:
        # 令牌注册范围闸(§5.4:注册 422;按将生效的方案核对,未指定
        # → 运行期同源回落默认/首个)
        await _require_token_scope(
            db, principal, scen, body.schemeId, config_project_id=body.projectId)
    tpl = IntegrationTask(
        name=body.name, owner_id=user.id,
        target_type="scenario",
        scenario_id=body.scenarioId, scheme_id=body.schemeId,
        target_system=body.targetSystem or "", trigger_cron=body.triggerCron,
        result_policy=body.resultPolicy, card_template=body.cardTemplate,
        updated_by=user.id,
        # 令牌注册台账(§3.3;只落模板行):JWT 注册恒 None → 不回调;
        # 公共化不剥离 —— 仅注册方自己的实例写回调投递行
        token_id=principal.token_id if principal.is_token else None,
        client_ref=body.clientRef,
        callback_path_override=body.callbackPath)
    # S1.3 影子写(创建面):public ⇔ project_id 同步(与更新面同款;
    # 此前漏了创建路径,公共模板不落公共项目)
    if body.visibility == "public":
        from ..services.zone import apply_public, public_project_id
        apply_public(tpl, await public_project_id(db))
    elif body.projectId is not None:
        tpl.project_id = body.projectId
    else:
        # UPC M2:私有模板归属真实容器(缺省 = 注册者默认私有空间)
        from ..services.zone import apply_private_zone
        await apply_private_zone(db, tpl, user.id)
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    # W0a③(0071):创建面给属主播种确认订阅 —— DTO 取模板建议值,同意
    # 事实整组写入;场景缺失/解析失败是增强,不阻断创建(best-effort)
    sub = await _seed_first_subscription(
        db, tpl, scen, holder_id=tpl.owner_id, strict=False)
    await audit_svc.record_inbound(db, principal, "inbound.task.write", detail={
        "fn": "create", "task": tpl.id, "name": tpl.name,
        "scenario_id": tpl.scenario_id, "client_ref": tpl.client_ref})
    return await _tpl_out_full(db, tpl, sub, user, actor=principal)


async def _seed_first_subscription(
    db: AsyncSession, tpl: IntegrationTask, scen: ComposerScenario | None,
    *, holder_id: int, strict: bool,
) -> IntegrationSubscription | None:
    """首份订阅播种(W0a③,0071;1C 泛化):按模板建议值确认 —— 七项
    输入、同意指纹与 consented_at 整组一次写入(建议值缺省凭证来源
    与订阅确认同规则)。

    ``strict=False``(创建面):失败回滚不阻断创建(owner 播种是增强)。
    ``strict=True``(fork 面,D8):**依赖未就绪禁止启用** —— 解析失败
    (缺默认/建议方案失效)或方案 blocked(§20.3,与订阅确认闸同源)
    时订阅行仍落库但**不进调度**(paused,方案问题用 scheme_blocked、
    其余用 template_changed;enabled 保持 True —— 撤下语义留给模板
    消失路径,暂停即不被认领,与手动暂停同口径;暂存建议值、不落
    指纹),修复后经摘要重新确认(重确认清待确认暂停,同既有口径)。
    """
    if scen is None:
        return None
    # 快照先行:严格腿的 except 会 rollback(过期本会话全部 ORM 实例),
    # 之后同步读 tpl 属性 = 惰性加载炸 MissingGreenlet —— 落袋于 try 前
    tpl_id = tpl.id
    pre = integration_runner.subscription_confirmation_prefill(tpl)
    try:
        dto = await _apply_credential_default(db, tpl, dict(pre))
        shape = await integration_runner.resolve_confirmation_shape(
            db, tpl, scen, dto)
        if strict and shape.scheme is not None:
            from ..services import scheme_repair
            scheme_repair.require_ready(shape.scheme)
        # 指纹的执行配置 / 参与者两个组块按派发同一个解析取(台账
        # §3.159):播种出来的订阅与派发前重算同值,不会一出生就
        # template_changed(解析不出领域错误时照既有口径:不播种 / 暂停)
        sub_ctx = await _subscription_context(
            db, tpl, scen, holder_id=holder_id, exec_config_id=None,
            scheme=shape.scheme, bindings=shape.bindings)
        inputs = await integration_runner.confirmation_inputs(
            db, tpl, scen, shape, exec_config=sub_ctx.block,
            participants=sub_ctx.participants)
        fp = inputs.fingerprint()
        from ..services.integration_runner import _now as _ir_now
        now = _ir_now()
        sub = IntegrationSubscription(
            template_id=tpl_id, holder_id=holder_id,
            trigger_cron=shape.confirmation["triggerCron"],
            result_policy=shape.confirmation["resultPolicy"],
            target_system=shape.confirmation["targetSystem"],
            output_mapping=shape.confirmation["outputMapping"],
            state_mapping=shape.confirmation["stateMapping"],
            credential_source=shape.confirmation["credentialSource"],
            scheme_choice=shape.confirmation["schemeChoice"],
            scheme_id=shape.confirmation["schemeId"],
            scheme_uid=shape.confirmation["schemeUid"],
            consent_fingerprint=fp, consented_at=now,
            # 播种出来的订阅同样落确认记录(与指纹同一份输入)
            consent_blocks=inputs.consent_record(sub_ctx.exec_cfg),
            state="idle", enabled=True, next_run_at=now)
        db.add(sub)
        await db.commit()
        await db.refresh(sub)
        return sub
    except Exception as e:  # noqa: BLE001 — 见 docstring:非 strict 播种增强
        if not strict:
            logger.warning("integration: 订阅播种失败,创建面继续:{}", e)
            await db.rollback()
            return None
        # fork 严格腿(D8):依赖未就绪 —— 订阅落库但不启用;暂存
        # 建议值(未确认形态),指纹留空(run 面按未确认口径拒绝)
        from ..services import scheme_repair
        blocked = isinstance(e, scheme_repair.SchemeRepairRequired)
        reason = "scheme_blocked" if blocked else "template_changed"
        await db.rollback()
        from ..services.integration_runner import _now as _ir_now
        sub = IntegrationSubscription(
            template_id=tpl_id, holder_id=holder_id,
            trigger_cron=pre["triggerCron"],
            result_policy=pre["resultPolicy"],
            target_system=pre["targetSystem"],
            output_mapping=pre["outputMapping"],
            state_mapping=pre["stateMapping"],
            credential_source=pre["credentialSource"],
            scheme_choice=pre["schemeChoice"],
            scheme_id=pre["schemeId"], scheme_uid=None,
            consent_fingerprint=None, consented_at=None,
            state="paused", enabled=True,
            paused_reason=reason, last_error=f"fork 依赖未就绪: {e}")
        db.add(sub)
        await db.commit()
        await db.refresh(sub)
        return sub


async def _require_scheme_ready(
    db: AsyncSession, scen: "ComposerScenario", scheme_id: str | None,
) -> None:
    """§20.3 schedule 面创建/启用/绑定更新时点的修复闸(派发闸在
    ``integration_dispatch.parse_execution_context`` 同位已接,此处补写点
    —— blocked
    的方案不得新建模板绑定、不得换绑、不得订阅确认或恢复)。

    指定 id 须属该场景(与创建闸同码 ``scheme_not_owned``);未指定按
    **将生效**配方核对(§11.5:未指定 Scheme 按既定默认规则解析),
    无任何方案 → 放行(空配方面合法)。抛 :class:`SchemeRepairRequired`
    后统一映射 409 ``scheme_repair_required``,不透传内部原因。"""
    from ..services import scheme_repair, scheme_store
    scheme = None
    if scheme_id:
        try:
            scheme = await scheme_store.get_row(
                db, scen.scenario_id, scheme_id)
        except KeyError:
            raise _bad(
                "scheme_not_owned",
                f"执行方案不存在或不属于该场景: {scheme_id}") from None
    else:
        scheme = await scheme_store.resolve_for_run(
            db, scen.scenario_id, None)
    if scheme is None:
        return
    try:
        scheme_repair.require_ready(scheme)
    except scheme_repair.SchemeRepairRequired:
        raise _bad(
            "scheme_repair_required",
            "运行方案处于待修复状态(组合依赖受阻),请先在方案修复入口"
            "完成修复(§20.3)", 409) from None


async def _scheme_row_for(
    db: AsyncSession, scen: ComposerScenario, scheme_id: str | None,
):
    """注册/保存面**将生效**的方案行:指定 → 必须属该场景(否则 422
    ``scheme_not_owned``,与创建闸同码);未指定/清除 → 运行期同源
    回落(``resolve_for_run`` 默认/首个)—— 保存闸按生效配方核对,
    不能只看调用方传了什么。返回方案行(场景没有方案 = None);绑定由
    调用方经 ``integration_runner._scheme_bindings_of`` 取(合并账户
    组合,与派发同源)。"""
    from ..services import scheme_store
    if scheme_id:
        try:
            return await scheme_store.get_row(db, scen.scenario_id, scheme_id)
        except KeyError:
            raise _bad(
                "scheme_not_owned",
                f"执行方案不存在或不属于该场景: {scheme_id}") from None
    return await scheme_store.resolve_for_run(db, scen.scenario_id, None)


async def _require_token_scope(
    db: AsyncSession, principal: Principal, scen: ComposerScenario,
    scheme_id: str | None, *, tpl: IntegrationTask | None = None,
    config_project_id: int | None = None,
) -> None:
    """令牌注册/保存的范围闸(§5.4 状态码约定:注册与保存 422)。

    §3.2 单一实现(``used_sets_for_definition``),与 runs ⑤ /
    ``run_precheck`` / 定时复核 #6 同口径;运行期 #6 仍兜底(范围
    行之后被收紧的窗口)。

    ``tpl``:保存面传入(注册面还没有模板行)。有了它就按注册方自己的
    订阅**当前**绑定的执行配置折换算表、并沿用「订阅用项目凭证时个人
    令牌不比凭证集」的规则(``at_svc.registrant_scope_sets``,2026-12-19
    与复核 #6 同口径;此前只按声明名比,放行后派发按换用后的条目暂停)。
    方案变了订阅要重新确认,但绑定留在订阅行上、确认框预填的就是它 ——
    「将生效」的身份里包含这份换用。注册面没有订阅,按模板项目**默认行**的换算表比(显式的执行
    配置是订阅确认时才绑定的,这一刻无从折;没有默认行 = 没有映射,
    参与者标签不参与比对)—— 创建面给属主播种的那条订阅就是按它
    运行的(台账 §3.159)。

    方案绑定与派发同源(第十三份评审 P1-01,台账 §3.120):方案行经
    ``integration_runner._scheme_bindings_of`` 合并账户组合与方案绑定
    —— 此前读方案行的原始载荷,方案绑了账户组合时组合里的身份
    看不到(派发按它暂停 / 装载,这里却判在范围内)。"""
    from ..services import integration_context as _ic
    from ..services import integration_runner
    from ..services.scenario_store import definition_from_payload
    scheme = await _scheme_row_for(db, scen, scheme_id)
    bindings = await integration_runner._scheme_bindings_of(db, scheme)
    definition = definition_from_payload(scen.payload)
    if tpl is None:
        sub_ctx = await _ic.resolve_subscription_context(
            db, scen, holder_id=principal.user.id, exec_config_id=None,
            scheme=scheme, bindings=bindings,
            config_project_id=config_project_id)
        used = await at_svc.used_sets_for_definition(
            db, definition, bindings, project_id=scen.project_id,
            lookup=sub_ctx.slot_map)
    else:
        used = await at_svc.registrant_scope_sets(
            db, tpl, definition, bindings, project_id=scen.project_id,
            tok=principal.token, scen=scen, scheme=scheme)
    missing = await at_svc.check_scope(
        db, principal.token, principal.user.id, used)
    if missing:
        raise _bad(
            at_svc.ERR_RESOURCE_NOT_ALLOWED,
            "超出令牌授权范围:" + at_svc._missing_summary(missing)
            + ";" + at_svc.missing_hint(missing),
            missing=[{"kind": m.kind, "name": m.name, "deleted": m.deleted}
                     for m in missing])


async def get_task(task_id: int, principal: PrincipalIn, db: DbSession) -> dict:
    """模板详情核心(UPC M4 切片 12:全局 ``GET /integration/tasks/{id}``
    路由退役 —— 详情走项目路径 ``GET /projects/{id}/integration-tasks/
    {id}``;本函数保留为项目薄路由的实现)。"""
    user = principal.user
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _tpl_missing()
    await _require_readable(db, principal, tpl)
    sub = await integration_runner.get_subscription(
        db, tpl.id, user.id)   # W0a①:详情只读不播种
    return await _tpl_out_full(db, tpl, sub, user, actor=principal)


# patch 的请求字段 → 模板列(审计前值用;键与请求体、与审计里的 ``changed`` 同名)
_PATCH_FIELDS = {
    "name": "name", "schemeId": "scheme_id", "triggerCron": "trigger_cron",
    "resultPolicy": "result_policy", "clientRef": "client_ref",
    "callbackPath": "callback_path_override", "targetSystem": "target_system",
}


def _patch_before(tpl: IntegrationTask, touched: set[str]) -> dict:
    """patch 审计的前值:请求碰到的字段在模板上的现值。可见性是派生值
    (``project_id`` 非空即公共),按输出面同一算式取;解绑(tokenId)另有一条
    ``token.task.unbind``,不在这里。"""
    out = {field: getattr(tpl, attr) for field, attr in _PATCH_FIELDS.items()
           if field in touched}
    if "visibility" in touched:
        out["visibility"] = "public" if tpl.project_id is not None else "private"
    return out


@router.patch("/tasks/{task_id}")
async def patch_task(
    task_id: int, body: TaskPatch, principal: PrincipalIn, db: DbSession,
) -> dict:
    user = principal.user
    if body.callbackPath is not None \
            and not at_svc.valid_callback_path(body.callbackPath):
        raise _bad(
            "callback_path_invalid",
            "callbackPath 必须是以 / 开头的路径段(不含协议与主机)")
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None or tpl.removed_at is not None:
        raise _bad("not_found", "功能不存在", 404)
    # 管理门(切片 1f-①):令牌面只认本令牌注册的行(不满足 → 404);项目级
    # 上界 + 生命周期见 _require_manage。§4.1:被移出项目的属主对模板已不可
    # 见,凭已知 ID 修改 = 404(不泄露存在性),由门的可见性步回。
    # 「只解绑」是收缩类(停回调、实例暂停):表 C integration.unbind,收缩档
    # —— 归档项目上照常可做,删除态 409;与其它字段同批的 PATCH 仍按扩张
    # 冻结整体 409(其余字段本就不落库)。
    unbind_only = ("tokenId" in body.model_fields_set
                   and not (body.model_fields_set - {"tokenId"}))
    await _require_manage(db, principal, tpl, shrink=unbind_only)
    if principal.is_token and "tokenId" in body.model_fields_set:
        # 令牌不能解绑自己(D26:解绑 = 转 JWT 管理)
        raise _bad(
            "token_unbind_not_allowed",
            "令牌路径不能解绑任务;解绑请由 JWT 管理者在集成详情操作",
            403)
    if body.visibility == "private" and tpl.is_platform_template:
        # 资源约束,与主体种类无关:令牌注册的模板被公开 / 转为平台模板后
        # 令牌绑定并不剥离,此前这道闸只在 JWT 分支里有,令牌面能把平台模板
        # 转回私有(切片 1f-① 顺手补上)
        raise _bad("platform_template_public",
                   "平台模板恒为公共,不能转私有(不再需要可删除)",
                   409)
    if not principal.is_token and "tokenId" in body.model_fields_set:
        # 解绑:token_id 置空、停回调、按 §3.6 实例暂停规则处置
        # (钩子不再拉起,之后手动启动;平台任务仍受 #5 与只读闸)。
        # token_*/resource_not_allowed 暂停同样改 manual —— 否则
        # 恢复接口 409 提示「先解绑」,解绑后仍 409,死循环。
        if body.tokenId is not None:
            raise _bad(
                "token_rebind_not_allowed",
                "tokenId 只能解绑(传 null);绑定关系在创建时确定")
        if tpl.token_id is None:
            raise _bad("token_not_bound", "该任务未绑定令牌", 409)
        unbind_token_id = tpl.token_id
        tpl.token_id = None
        tpl.callback_path_override = None
        # 目标订阅显式定位:取注册方(属主)自己的订阅,不再取
        # 「id 最小的实例」(靠创建顺序)。
        sub = await _managed_subscription(db, tpl)
        _unbind_open_ids: list[int] = []
        if sub is not None:
            # UPC 3B 取消位接线:在飞执行保留 running_since、清 due,
            # 提交后经统一取消入口置取消位(撤销来源)
            from ..services.integration_dispatch import open_execution_ids
            _unbind_open_ids = await open_execution_ids(db, sub.id)
            at_svc.remap_detach_pause(
                sub, "令牌已解绑,任务转由账号管理;启动后恢复调度",
                keep_running_since=bool(_unbind_open_ids))
            if _unbind_open_ids:
                sub.next_run_at = None
        await db.commit()
        if _unbind_open_ids:
            from ..services.integration_dispatch import cancel_open_executions
            await cancel_open_executions(
                db, _unbind_open_ids, source="revocation")
        from ..models.access_token import AccessToken
        old_tok = await db.get(AccessToken, unbind_token_id)
        await audit_svc.record(
            db, actor_id=user.id,
            actor_name=user.display_name or user.username,
            action="token.task.unbind", resource_type="integration",
            resource_id=str(tpl.id), resource_name=tpl.name,
            detail={"task": tpl.id, "token": unbind_token_id,
                    "token_name": old_tok.name if old_tok else None})
        return await _tpl_out_full(db, tpl, sub, user, actor=principal)
    # 审计前值(授权体系切片 2e):令牌通道的 patch 审计给 ``changed`` 的每个
    # 字段记改之前的值(``before``,键与 ``changed`` 同名)。只对令牌求 ——
    # JWT 通道不发这条审计
    before = _patch_before(tpl, body.model_fields_set) if principal.is_token else {}
    if body.triggerCron is not None:
        try:
            parse_cron(body.triggerCron)
        except CronError as e:
            raise _bad("cron_invalid", str(e)) from None
        tpl.trigger_cron = body.triggerCron
    if body.name is not None:
        tpl.name = body.name
    if "clientRef" in body.model_fields_set:
        tpl.client_ref = body.clientRef
    if "callbackPath" in body.model_fields_set:
        tpl.callback_path_override = body.callbackPath
    # 令牌保存面范围闸(§5.4:PATCH 422):换方案 / 清除都按**将生效**
    # 配方核对 —— 清除后回落默认方案,默认也可能引入超范围引用。判的对象
    # 与下面的写入面同条件:``schemeId`` 为 null = 不改方案(与不传同义),
    # 不核对;空串 = 清除,核对默认方案;有值 = 切换,核对目标方案。
    # (第十四份评审 P2-02:此前按「字段出现」判,把 null 当成清除 —— 默认
    # 方案带范围外条目时,一次只改名的请求也被拒。)
    if body.schemeId is not None and principal.is_token:
        if tpl.scenario_id:
            from ..models.composer_scenario import ComposerScenario

            scen_row = (await db.execute(select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
            if scen_row is not None:
                await _require_token_scope(
                    db, principal, scen_row, body.schemeId or None, tpl=tpl,
                    config_project_id=tpl.project_id)
    if body.schemeId:
        # S0①(G-A):PATCH 同创建闸,方案必须属于模板场景;
        # §20.3 schedule 更新执行绑定面:blocked → 409。
        if not tpl.scenario_id:
            raise _bad("scheme_not_owned", "任务未绑定场景,不能设置执行方案")
        # 局部 import:本函数后段可见性块同名导入,模块级名在此不可用
        from ..models.composer_scenario import ComposerScenario
        scen_row = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
        if scen_row is None:
            raise _bad("scenario_not_found", "场景不存在", 404)
        await _require_scheme_ready(db, scen_row, body.schemeId)
        tpl.scheme_id = body.schemeId
    elif body.schemeId is not None:
        # 显式空串 = 清除(维持原语义)。§20.3 schedule 更新执行绑定面
        # (§11.5 将生效配方):清除后回落**默认方案** —— 写点同闸,
        # 不再等订阅/派发拦。
        if tpl.scenario_id:
            from ..models.composer_scenario import ComposerScenario
            scen_row = (await db.execute(select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
            if scen_row is not None:
                await _require_scheme_ready(db, scen_row, None)
        tpl.scheme_id = body.schemeId
    if body.resultPolicy in ("latest", "on_change"):
        tpl.result_policy = body.resultPolicy
    if body.visibility in ("private", "public"):
        # S1.3:模板公开 → 引用目标必须已在公共项目(与创建闸同款)
        if body.visibility == "public":
            from ..services.zone import public_project_id

            if tpl.target_type == "suite":
                from ..models.suite import Suite

                su = await db.get(Suite, tpl.suite_id)
                if su is None or su.project_id != await public_project_id(db):
                    raise _bad("scenario_not_public",
                               "套件未发布到公共项目,先发布套件再公开模板",
                               422)
            else:
                from ..models.composer_scenario import ComposerScenario

                scen = (await db.execute(select(ComposerScenario).where(
                    ComposerScenario.scenario_id == tpl.scenario_id))
                    ).scalar()
                if scen is None or scen.project_id != (
                        await public_project_id(db)):
                    raise _bad("scenario_not_public",
                               "场景未发布到公共项目,先发布场景再公开模板",
                               422)
        # 模板越区(实现评审):转私 = 模板迁回属主默认私有空间,引用的场景
        # 不随迁 —— 普通项目内的模板转私即更新面绕过 §11.5 同区闸(创建面
        # 有、更新面无),与创建闸同码拒绝(区锁只在创建时生效的缺口)
        elif tpl.project_id is not None:
            from ..models.project import Project as _TplProj

            _tpl_proj = await db.get(_TplProj, tpl.project_id)
            if _tpl_proj is not None and _tpl_proj.kind == _TplProj.KIND_NORMAL:
                raise _bad(
                    "scenario_not_in_project",
                    "模板与执行目标须同区(§11.5):普通项目内的集成模板不能"
                    "转为私有(引用的场景仍在项目里);私有模板请在私有空间"
                    "内基于同区场景新建", 422)
        # UPC M2:公开 = 公共项目;转私 = 维护者默认私有空间(真实容器)
        from ..services.zone import apply_private_zone, apply_public, public_project_id
        if body.visibility == "public":
            apply_public(tpl, await public_project_id(db))
        else:
            await apply_private_zone(db, tpl, tpl.owner_id)
    if body.targetSystem is not None:
        tpl.target_system = body.targetSystem
    tpl.updated_by = user.id
    await db.commit()
    # W0a⑤(G-C):public→private 联动 —— 非 owner 订阅实例暂停+通知;
    # 转回 public 不自动恢复,需订阅者重新确认(再订阅)
    if body.visibility == "private":
        await integration_runner.pause_subscriber_instances(
            tpl, paused_reason="made_private",
            message="模板已转为私有,执行已暂停;模板重新公开后请重新"
                    "确认订阅")
    await audit_svc.record_inbound(db, principal, "inbound.task.write", detail={
        "fn": "patch", "task": tpl.id, "name": tpl.name,
        "changed": sorted(body.model_fields_set), "before": before})
    sub = await integration_runner.get_subscription(db, tpl.id, user.id)
    return await _tpl_out_full(db, tpl, sub, user, actor=principal)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, principal: PrincipalIn, db: DbSession) -> dict:
    """软删:卡片走「已移除」态,订阅者可见可自行删卡。
    令牌(§2.2):只能删本令牌注册的,否则 404。管理门同 PATCH(切片
    1f-①):删是扩张动作,归档 / 删除态项目上 409。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None or tpl.removed_at is not None:
        raise _bad("not_found", "功能不存在", 404)
    await _require_manage(db, principal, tpl, face="delete")
    tpl.removed_at = datetime.now(UTC)
    await db.commit()
    # UPC 3B 取消位接线:软删的撤销面 —— 存量订阅(含 owner 自有)按
    # template_changed 暂停,名下非终态执行置取消位(撤销来源)
    await integration_runner.pause_retired_template_subscriptions(
        [tpl], message="模板已被创建者删除,订阅随之失效;"
                       "卡片会显示「已移除」,可自行删卡")
    # 模板删除通知持有人(卡片转「已移除」态,但按 cron 等
    # 结果的用户只见「过期」—— 发一条人话通知)
    await integration_runner.notify_subscribers(
        tpl,
        title=f"集成任务「{tpl.name}」已删除",
        message="模板已被创建者删除,你的订阅随之失效;"
                "卡片会显示「已移除」,可自行删卡")
    await audit_svc.record_inbound(db, principal, "inbound.task.write", detail={
        "fn": "delete", "task": tpl.id, "name": tpl.name})
    return {"removed": True}


class TransferIn(BaseModel):
    toUserId: int


@router.post("/tasks/{task_id}/platformize")
async def platformize_task(
    task_id: int, principal: PrincipalIn, db: DbSession,
) -> dict:
    """D9「转为平台模板」:公共库的治理动作 —— 表 C ``public.govern``
    (公共库 ∧ Admin+,授权体系切片 1f-③)。只对已在公共项目的模板成立
    (S1.3 起 platformize 的前置由公开闸保证,非公共 422:容器约束,登记给
    门,先于权限)。置 ``is_platform_template`` 显式标记(D10);幂等(已平台
    → 200 原样)。令牌绑定不剥离:平台模板由 Admin+ 维护,注册方回调照旧。

    r5-2.1:人工治理动作不开放给任何令牌 —— 个人 / 项目令牌一律 404
    (项目令牌映射到负责人的完整用户权限,不收口 = 机器身份越区操作
    他人维护的公共模板)。"""
    if principal.is_token:
        raise _tpl_missing()
    user = principal.user
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None or tpl.removed_at is not None or tpl.project_id is None:
        raise _tpl_missing()
    _not_public = _bad(
        "scenario_not_public",
        "模板未公开到公共项目,先公开模板再转为平台模板", 422)
    await require_project_write(
        db, user, tpl.project_id, "public.govern",
        closed={"private": _not_public, "normal": _not_public})
    if not tpl.is_platform_template:
        tpl.is_platform_template = True
        await db.commit()
    return {"taskId": task_id, "platformTemplate": True}


@router.post("/tasks/{task_id}/transfer")
async def transfer_task(
    task_id: int, principal: PrincipalIn, db: DbSession,
    body: TransferIn,
) -> dict:
    """S1-e 转移维护者(表 B integration_template.transfer = maintainer
    ∨ public_admin;仅公共项目模板)。连带:解绑注册令牌(回调停发)、
    删除原维护者自有实例;订阅实例不动(指纹不含属主)。

    r5-2.1:同 platformize —— 人工治理动作,令牌路径一律 404(转移的
    是维护者本人的公共维护权,更不能由机器身份代持)。"""
    if principal.is_token:
        raise _bad("not_found", "功能不存在", 404)
    from ..authz.grants import maintainer_assignable
    from ..services import maintenance_transfer as mt

    user = principal.user
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None or tpl.removed_at is not None or tpl.project_id is None:
        raise _tpl_missing()
    # 转移维护者(切片 1f-③):只对公共模板成立 —— 门判可见性与容器约束
    # (非公共与不存在同形:表 C ``content.transfer`` 在私有 / 普通项目没有
    # 内容),行级那一段紧随其后:表 B ``integration_template.transfer`` =
    # 现任维护者 ∨ Admin+
    await require_project_write(
        db, user, tpl.project_id, "content.transfer", row_ok=True,
        closed={"private": _tpl_missing(), "normal": _tpl_missing()})
    if not await can(db, user, "integration_template", "transfer", tpl):
        raise _bad("forbidden", "只有维护者(或 Admin+)能转移公共模板", 403)
    to_user = await db.get(User, body.toUserId)
    # 受让人的资格读表 D「公共行维护者 · 指定」(授权体系切片 2b:四种公共行
    # 的转移端点同走这一条规则;「非现任维护者」的属主比较在规则里经单点判)
    if not maintainer_assignable(to_user, tpl):
        raise _bad("transferee_invalid",
                   "受让人须为在职、非系统用户(且非当前维护者)", 422)
    await mt.transfer_maintenance(
        db, obj=tpl, obj_type="integration_template", to_user=to_user,
        actor=user, obj_name=tpl.name)
    return {"transferredTo": to_user.id, "taskId": task_id}


@router.post("/tasks/{task_id}/run", status_code=202)
async def run_task(task_id: int, principal: PrincipalIn, db: DbSession) -> dict:
    """立即执行(UPC 3B:改走队列,**不再同步等待运行结果**)。

    与调度认领同律,只是 CAS 条件沿用 ``state <> 'running'``:暂停中的
    订阅可以手动启动,暂停原因保留到本轮终态;与调度认领一样要求名下
    无非终态 Execution。返回 executionId(202),调用方按 executionId
    轮询执行详情(入站令牌契约变更,随契约快照与集成文档同提交);
    前端手动执行按钮随本片改为查看执行详情。

    平台模式任意可见者;个人模式订阅者各自的实例(方案 §3 操作表)。
    W0a① 起「点执行即订阅」收口:未订阅用户 409 引导走订阅确认。

    令牌(§2.2):只能触发本令牌注册的任务(否则 404),且身份须与
    注册时一致 —— 个人模式任务的令牌属主 = 任务属主。"""
    from ..services import integration_dispatch
    user = principal.user
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _tpl_missing()
    await _require_readable(db, principal, tpl)
    if principal.is_token:
        if tpl.owner_id != user.id:
            raise _bad(
                "token_owner_mismatch",
                "令牌属主与任务属主不一致,不能触发他人任务", 403)
    # D13(1C):Suite 模板启用面统一延期(先于公共闸 —— 更具体的答复)
    _suite_gate(tpl)
    # AC-50(复核 P1 终裁):公共模板对**属主和非属主**都禁止直接调度
    # —— 执行走「fork 到本域 → 确认订阅」后的模板;属主自有的公共模板
    # 实例同样不经手动触发/定时领取直接派发。手动触发是扩张动作(表 C
    # integration.subscribe,切片 1f-②):归档 / 删除态项目 409
    await _require_writable(
        db, principal, tpl, key="integration.subscribe",
        closed={"public": _bad(
            "public_template_dispatch_forbidden",
            "公共模板不能直接调度(AC-50):请先 fork 到你的普通项目或"
            "私有空间并确认订阅", 409)})
    # A-4/W6 手动面前置闸(版本模型 §6):working 预览场景 409 拒触发,
    # 在建实例/占冷却之前;调度路径由 integration_dispatch 解析段同款闸兜底。
    if tpl.scenario_id:
        scen_row = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
        if scen_row is not None and working_preview(scen_row.payload):
            raise _bad(
                "working_preview",
                "场景声明 working(预览执行),集成任务拒绝触发:"
                "请先在编排器钉定修订(外部服务不受影响)", 409)
    # W0a①(P-1=b 播种收口):不隐式建订阅 —— 未订阅(或未完成确认)409
    # 引导订阅确认,不建不跑。手动触发与调度认领同律:要求指纹非空。
    sub = await integration_runner.get_subscription(db, tpl.id, user.id)
    if sub is None or not sub.consent_fingerprint:
        raise _bad(
            "subscription_required",
            "尚未订阅该任务(或尚未完成确认),请先订阅确认后再执行", 409)
    # 认领事务(3B):锁订阅、复验名下无非终态 Execution、CAS、
    # INSERT queued Execution 与 queued 任务;worker 经队列认领驱动。
    try:
        execution_id = await integration_dispatch.claim_manual(db, sub)
    except integration_dispatch.IntegrationClaimError as e:
        raise _bad(e.code, e.message, 409) from None
    await audit_svc.record_inbound(db, principal, "inbound.task.write", detail={
        "fn": "run", "task": tpl.id, "name": tpl.name,
        "subscription": sub.id, "executionId": execution_id})
    await db.commit()
    from ..services import execution_queue
    execution_queue.ensure_workers()
    return {"executionId": execution_id, "subscription": _sub_out(sub)}


def _suite_gate(tpl: IntegrationTask) -> None:
    """D13(切片 1C):Integration 的 Suite 订阅延期 —— 启用面统一
    409,不预建逐成员订阅列(承接 = M5 切换完成后独立立项的领域切片,
    台账 §3.42 裁定,立项前无排期;Suite 编排执行本身不受影响)。
    早于公共模板闸:套件延期是更具体的终局答复。"""
    if tpl.target_type == "suite":
        raise _bad(
            "suite_subscription_deferred",
            "Integration 的 Suite 订阅暂未开放:"
            "暂不能订阅或启用套件模板", 409)


class ForkIn(BaseModel):
    """公共模板 fork 入参(D8,1C):目标项目缺省 = 本人默认私有空间;
    显式 = 有写入权限的普通项目(公共项目 422 —— 内容进公共项目只有
    「发布」一条路)。name 缺省沿用源模板名。"""

    projectId: int | None = None
    name: str | None = Field(default=None, max_length=128)


@router.post("/tasks/{task_id}/fork", status_code=201)
async def fork_task(
    task_id: int, user: CurrentUser, db: DbSession, body: ForkIn,
) -> dict:
    """公共模板 fork(计划 1C,D8):可读公共 scenario 模板 → 有写入和
    复制权限的目标项目,**确定性映射**生成新目标(scenario_store.
    copy_scenario 单点深拷场景+数据集+方案;跨属主副本不落内置凭证与
    数据集敏感列)与**本地模板**(指向本地副本,建议方案按 copy_schemes
    的新旧映射重挂;令牌注册台账不随 fork)+ 首份订阅。

    来源快照永久落 source_template_id/version:分别从 v1、v2 fork 的
    A、B 各自保留 fork 时刻的源版本,源模板后续演进不追溯;本地实际
    派发以**本地**模板 revision 入指纹目标身份(§11.5)。依赖未就绪
    (方案 blocked / 建议方案失效)→ 首份订阅落库但**不进调度**
    (paused,strict 播种,修好后摘要重新确认);公共源直接订阅/调度
    仍 409(AC-50)。
    """
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _tpl_missing()
    await _require_readable(db, user, tpl)
    _suite_gate(tpl)
    # fork 面 = 公共模板专属(§11.5):普通项目模板成员直接订阅、私有
    # 模板属主自有,无需 fork
    from ..services.zone import public_project_id
    if tpl.project_id != await public_project_id(db):
        raise _bad(
            "template_not_public",
            "只能 fork 公共项目里的模板(私有/普通项目模板可直接订阅)",
            422)
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
        if tpl.scenario_id else None
    if scen is None:
        raise _bad("scenario_not_found", "场景不存在", 404)
    # 目标写入 + 复制授权单点:缺省 = 本人默认私有空间;显式走创建门
    # (公共 422 / 归档 409 / 非成员 404 / 项目用户只读 403)
    if body.projectId is None:
        from ..services.project_space import get_default_private_project
        dest = await get_default_private_project(db, user.id)
        if dest is None:
            raise _bad("private_space_missing",
                       "默认私有空间不存在,请显式指定目标项目", 422)
    else:
        from ..services.zone import ProjectCreateDenied, ensure_can_create_in_project
        try:
            dest = await ensure_can_create_in_project(
                db, user.id, body.projectId, key="integration.create")
        except ProjectCreateDenied as e:
            raise _bad(e.code, e.message, e.status) from None
    # 写点锁内重验(目标项目):复制与建模板都落在 dest。显式目标刚在创建门
    # 薄壳里锁过;缺省的默认私有空间不过门,这里一并锁上
    await lock_project_write(db, user, dest, "integration.create")
    # 来源快照(D8):fork 时刻的源 revision —— 永久保留,不随源演进
    src_version = int(tpl.revision or 0)
    from uuid import uuid4 as _uuid4
    new_sid = f"{scen.scenario_id}-fork-{_uuid4().hex[:6]}"[:128]
    # 确定性映射(方案绑定恒剥、阻塞继承,§20.3;fork 出参收新旧映射)
    scheme_map: dict[str, str] = {}
    from ..services import scenario_store
    try:
        await scenario_store.copy_scenario(
            db, scen.scenario_id,
            new_owner=user.display_name or user.username,
            new_owner_id=user.id, new_sid=new_sid,
            project_id=dest.id, scheme_map_out=scheme_map)
    except KeyError as e:
        raise _bad("scenario_not_found",
                   f"场景不存在: {e}", 404) from None
    except ValueError as e:
        raise _bad("fork_copy_failed", f"复制失败: {e}", 409) from None
    # 建议方案重挂:源建议失效(删除后 fork)→ 置空走默认解析,不悬空
    new_tpl = IntegrationTask(
        name=(body.name or tpl.name), owner_id=user.id,
        target_type="scenario", scenario_id=new_sid,
        scheme_id=(scheme_map.get(tpl.scheme_id)
                   if tpl.scheme_id else None),
        target_system=tpl.target_system, trigger_cron=tpl.trigger_cron,
        result_policy=tpl.result_policy, card_template=tpl.card_template,
        output_mapping=dict(tpl.output_mapping or {}),
        state_mapping=dict(tpl.state_mapping or {}),
        updated_by=user.id,
        project_id=dest.id,
        # D8 来源快照(软引用,不设 FK):A/B 永久保留各自源版本
        source_template_id=tpl.id, source_template_version=src_version)
    # 复制场景时已提交过一次(提交即释放锁):建模板之前再锁一次
    await lock_project_write(db, user, dest, "integration.create")
    db.add(new_tpl)
    await db.commit()
    await db.refresh(new_tpl)
    # 快照落袋(严格腿 rollback 会过期本会话全部实例 —— 源模板
    # 不再刷新,时间线细节直接用快照值)
    src_tid = tpl.id
    new_scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == new_sid))).scalar()
    # 首份订阅(fork 严格腿):依赖未就绪 → 落库不启用(D8)
    sub = await _seed_first_subscription(
        db, new_tpl, new_scen, holder_id=user.id, strict=True)
    # 严格腿失败会 rollback(过期本会话全部实例;commit 不过期 ——
    # expire_on_commit=False);时间线与出参组装前把涉及实例刷新回来,
    # 否则同步属性读 = 惰性加载炸 MissingGreenlet
    await db.refresh(new_tpl)
    await db.refresh(user)
    # 时间线(订阅面同源 activity;场景副本事件由 copy_scenario 记)
    from ..services import activity as activity_svc
    await activity_svc.record(
        db, actor_id=user.id, kind="integration.forked",
        resource_type="integration", resource_id=str(new_tpl.id),
        detail={"name": new_tpl.name, "sourceTask": src_tid,
                "sourceVersion": src_version, "scenario_id": new_sid})
    return await _tpl_out_full(db, new_tpl, sub, user)


# ── W0a(个人侧方案 §2):订阅知情同意 ────────────────────────────

async def _subscribable(
    db: AsyncSession, tpl: IntegrationTask, user, *, key: str = "project.read",
    on_public: HTTPException | None = None,
) -> None:
    """订阅面前置(授权体系切片 1f-②):模板所在项目的统一门。摘要与预览是
    读面(``project.read``,归档项目上照常可看);退订与自暂停是收缩动作
    (``integration.subscription.manage``:收缩档,活动与归档可做、删除态
    冻结);公共模板没有订阅这回事(AC-50),各端点自己的回答登记在
    ``on_public``。确认与「启动」是扩张动作,各端点在套件延期闸之后再过
    一次 ``integration.subscribe``(见 :func:`subscribe_task`)。"""
    await _require_readable(
        db, user, tpl, key=key,
        closed={"public": on_public} if on_public is not None else None)


async def _subscribable_write(
    db: AsyncSession, tpl: IntegrationTask, user, *, key: str,
    on_public: HTTPException | None = None,
) -> None:
    """同 :func:`_subscribable`,带锁内重验(自暂停、「启动」这两个写端点)。"""
    await _require_writable(
        db, user, tpl, key=key,
        closed={"public": on_public} if on_public is not None else None)


@router.get("/scenario-preview")
async def scenario_preview(
    user: CurrentUser, db: DbSession,
    scenarioId: str, schemeId: str | None = None,
) -> dict:
    """W1 创建前置提示:场景+方案(可选)的执行形态预览 —— 注入凭证
    别名、当前用户缺失清单、working 预览标记。只允许预览自己的场景
    (与创建闸同口径);指定方案须属该场景。"""
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == scenarioId))).scalar()
    if scen is None:
        raise _bad("scenario_not_found", f"场景不存在: {scenarioId}", 404)
    # S1.3:预览与创建闸同口径(可执行判 ∨ 公共副本维护者 = 副本的 owner_id)
    from ..services.zone import public_project_id
    from ._ownership import can_run_scenario, is_row_owner

    if not (await can_run_scenario(
                db, user, scenario_id=scen.scenario_id,
                owner_id=scen.owner_id, project_id=scen.project_id)
            or (scen.project_id == await public_project_id(db)
                and is_row_owner(user, scen))):
        raise _bad("scenario_not_owned",
                   "只能引用你可执行的场景(自己的 / 项目内的)")
    if schemeId:
        from ..services import scheme_store
        try:
            await scheme_store.get_row(db, scenarioId, schemeId)
        except KeyError:
            raise _bad(
                "scheme_not_owned",
                f"执行方案不存在或不属于该场景: {schemeId}") from None
    aliases = await integration_runner.scenario_aliases(db, scen, schemeId)
    return {
        "authAliases": aliases,
        "missingCredentials": await _missing_credentials(
            db, aliases, user.id),
        "workingPreview": bool(working_preview(scen.payload)),
    }


class SubscriptionConfirmation(BaseModel):
    """统一确认 DTO(D7,计划 1A+1B):七项确认输入。映射键序由服务端
    canonical JSON 兜底(「映射按规范排序」)。schemeChoice 为 default、
    explicit(带 schemeId)或 raw;schemeId 只用于请求寻址 —— 服务端
    在确认时解析出方案行并固化不可变 scheme_uid(default 必须解析到
    唯一合法默认,raw 无 UID;冻结设计「无唯一合法默认时禁止选第一条」)。"""
    triggerCron: str = Field(min_length=1, max_length=64)
    resultPolicy: str = "latest"
    targetSystem: str = Field(default="", max_length=64)
    outputMapping: dict = Field(default_factory=dict)
    stateMapping: dict = Field(default_factory=dict)
    # authz M2a S8:凭证来源(仅普通项目模板可选 project;缺省 = 新订阅
    # 按模板缺省 —— 普通项目模板 project,其余 personal;已有订阅
    # 从自身取值)
    credentialSource: Literal["personal", "project"] | None = None
    schemeChoice: Literal["default", "explicit", "raw"] = "default"
    schemeId: str | None = Field(default=None, max_length=128)
    # 0072(计划切片 2):执行配置绑定 —— 是绑定选择,不是七项确认输入
    # (不入确认投影;身份由指纹的 exec_config 组块 = 投影 + revision
    # 携带)。显式 = 本人个人行或模板项目行;缺省 = None,派发按模板
    # 项目默认解析(同样 use 面 fail-closed)。
    execConfigId: int | None = Field(default=None, ge=1)


async def _subscription_context(
    db: AsyncSession, tpl: IntegrationTask, scen, *, holder_id: int,
    exec_config_id: int | None, scheme, bindings: dict,
):
    """确认面(摘要 / 确认提交 / 播种 / 恢复)的订阅生效执行上下文 ——
    与派发同一解析(integration_context.resolve_subscription_context,
    台账 §3.159):订阅显式 > 方案固定(Q04)> 模板项目默认;同意指纹的
    执行配置与参与者两个组块从它取。解析器的领域错误带在结果里,由调用方
    按各自的口径处理(摘要面照常渲染,确认提交面交
    :func:`_reject_context`);基础设施故障向上抛,各面按 503 收口。"""
    from ..services import integration_context as _ic

    return await _ic.resolve_subscription_context(
        db, scen, holder_id=holder_id, exec_config_id=exec_config_id,
        scheme=scheme, bindings=bindings, config_project_id=tpl.project_id)


def _reject_context(sub_ctx) -> None:
    """订阅上下文解析出了领域错误 → 按订阅面的信封拒(码 / 状态 / 明细
    只有一处:execution_context.context_error_of):配置行用不了 404
    ``exec_config_not_found``(手动访问返回 404,不降级),其余是「这份
    配置 / 方案现在跑不了」的 409 —— 不让用户确认出一份必然无法运行的
    订阅(此前只有前一类在这里报,其余的要等派发段暂停)。"""
    from ..services.execution_context import context_error_of

    if sub_ctx.error is None:
        return
    shape = context_error_of(sub_ctx.error)
    raise _bad(shape.code, shape.message, shape.status, **shape.extra)


async def _apply_credential_default(
    db: AsyncSession, tpl: IntegrationTask, dto: dict,
) -> dict:
    """凭证来源缺省规则(S8):未显式给 source 的确认按模板缺省 ——
    普通项目模板 → project,其余 personal;缺省**进指纹**(预览/确认/
    派发同值)。返回新 dict,不改调用方原值。"""
    if dto.get("credentialSource"):
        return dict(dto)
    out = dict(dto)
    out["credentialSource"] = (
        "project" if await integration_runner.normal_project_of(db, tpl)
        else "personal")
    return out


async def _cross_env_swap_note(
    db: AsyncSession, scen, scheme_payload: dict,
    bindings: dict, slot_map: dict, participants: dict | None = None, *,
    face: str = "confirm", template_env=None,
) -> str | None:
    """跨环境换用的不支持原因 —— 摘要、确认提交、恢复与派发同一判定
    (``integration_dispatch.cross_env_swap_of``):订阅生效的执行配置把
    声明条目换到模板所在环境之外时不支持,摘要阶段就把原因给出来。
    ``slot_map`` = 订阅生效上下文的换算表(旧换用 ∪ 参与者映射);空表 =
    没有换用,或上下文解析出了领域错误(失效的换用 / 映射不在这里报:
    确认提交面由上下文那一步按码拒,派发段按 precheck_config 暂停并
    点名)。环境解析的基础设施故障向上抛,调用方按订阅面 503 收口。

    ``template_env``:摘要与确认提交面把指纹输入里那一份模板环境传进来
    (同一次请求里不解析第二遍);恢复面不传,在这里解析(``participants``
    = 同一份里的参与者组块,模板环境按映射后的条目计)。"""
    from ..services import integration_dispatch as _idp
    from ..services.scenario_store import definition_from_payload

    if not slot_map:
        return None
    definition = definition_from_payload(scen.payload)
    if template_env is None:
        from ..services.service_aliases import exec_auth_aliases_of_definition
        template_env = await integration_runner._template_env(
            db, scen, scheme_payload, identity_names=(
                [participants.get(a, a) for a in
                 await exec_auth_aliases_of_definition(
                     db, definition, scheme_payload.get("serviceBindings") or {})]
                if participants else None))
    hit = await _idp.cross_env_swap_of(
        db, scen, definition, bindings, slot_map, template_env)
    return (None if hit is None
            else _idp.cross_env_swap_message(*hit, face=face))


async def _resume_cross_env_note(db: AsyncSession, tpl: IntegrationTask,
                                 scen, sub, user) -> str | None:
    """恢复前的跨环境换用校验:按订阅行自己的方案选择与执行配置绑定
    装载(与派发同一解析,台账 §3.159)。上下文解析出了领域错误 →
    交给派发段收口(返回 None);其余异常按订阅面 503。"""
    try:
        scheme = await integration_runner._scheme_of_subscription(
            db, scen, sub)
        scheme_payload, bindings, _row_dict, _ = \
            await integration_runner._exec_shape_of_scheme(db, scen, scheme)
        sub_ctx = await _subscription_context(
            db, tpl, scen, holder_id=sub.holder_id,
            exec_config_id=sub.exec_config_id, scheme=scheme,
            bindings=bindings)
        return await _cross_env_swap_note(
            db, scen, scheme_payload, bindings, sub_ctx.slot_map,
            sub_ctx.participants, face="resume")
    except Exception as e:  # noqa: BLE001 — 订阅面失败口径:503
        raise _bad("alias_unavailable",
                   f"服务地址解析失败,暂不能恢复: {e}", 503) from None


async def _summary_for(
    db: AsyncSession, tpl: IntegrationTask, user: User, dto: dict,
) -> dict:
    """摘要装载单一实现(GET summary 与 POST preview 共用):
    cron/resultPolicy 校验 → 确认形态装载 → 订阅生效执行上下文(0072
    执行配置绑定;方案固定)→ subscription_view(指纹含 exec_config 与
    participants 组块)→ 回显绑定与可选项。"""
    try:
        parse_cron(dto.get("triggerCron") or "")
    except CronError as e:
        raise _bad("cron_invalid", str(e)) from None
    if dto.get("resultPolicy") not in ("latest", "on_change"):
        raise _bad("result_policy_invalid", "resultPolicy ∈ latest | on_change")
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
        if tpl.scenario_id else None
    if scen is None:
        raise _bad("scenario_not_found", "场景不存在", 404)
    from ..services.exec_config import ExecConfigNotFound
    from ..services.plate_client import PlateUnavailableError
    try:
        shape = await integration_runner.resolve_confirmation_shape(
            db, tpl, scen, dto)
    except integration_runner.IntegrationRunError as e:
        raise _bad(e.code, e.message,
                   404 if e.code == "scenario_not_found" else 422) from None
    try:
        # 生效执行上下文(与确认提交、派发同一解析;台账 §3.159):方案
        # 固定的执行配置在这里生效,指纹的执行配置 / 参与者两个组块从它取。
        # 配置行用不了 404(预览与执行同一解析,不降级);其余领域错误
        # 摘要照常渲染 —— 组块按「配置里写的」算得出,确认提交时再按码拒
        sub_ctx = await _subscription_context(
            db, tpl, scen, holder_id=user.id,
            exec_config_id=dto.get("execConfigId"), scheme=shape.scheme,
            bindings=shape.bindings)
        if isinstance(sub_ctx.error, ExecConfigNotFound):
            _reject_context(sub_ctx)
        out, inputs = await integration_runner.subscription_view(
            db, tpl, scen, shape, exec_config=sub_ctx.block,
            participants=sub_ctx.participants)
        # 跨环境换用:摘要阶段就给出不支持的原因(前端据此提示并禁用
        # 确认;与确认提交、恢复、派发同一判定)。模板环境取指纹输入里
        # 那一份 —— 同一次请求里不解析第二遍。
        out["crossEnvSwap"] = await _cross_env_swap_note(
            db, scen, shape.scheme_payload, shape.bindings, sub_ctx.slot_map,
            sub_ctx.participants, template_env=inputs.template_env)
    except PlateUnavailableError as e:
        raise _bad("plate_unavailable",
                   f"接口定义暂不可得,稍后再试: {e}", 502) from None
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 — 别名查询失败 → 503(订阅面口径)
        raise _bad("alias_unavailable",
                   f"服务地址解析失败,暂不能订阅: {e}", 503) from None
    # 回显(0072):绑定随 DTO 原样往返(前端编辑选择后带新值重取
    # 摘要);resolved = 本次解析到的行(None = 无配置层);
    # options = 可绑定清单(本人个人行 + 模板项目行)。
    out["confirmation"]["execConfigId"] = dto.get("execConfigId")
    _cfg = sub_ctx.exec_cfg
    out["execConfig"] = (
        {"id": _cfg.config_id, "name": _cfg.name,
         "revision": int(_cfg.revision or 0)}
        if _cfg is not None else None)
    from ..services.exec_config import bindable_options
    out["execConfigOptions"] = await bindable_options(
        db, user.id, tpl.project_id)
    return out


@router.get("/tasks/{task_id}/subscription-summary")
async def subscription_summary(
    task_id: int, user: CurrentUser, db: DbSession,
) -> dict:
    """订阅确认摘要(W0a③ + 0071):步骤系统·方法·只读标记、所需凭证
    别名、服务地址、数据集名、cron —— 结构信息 only。

    缺省输入 = 已有订阅值;无订阅 = 模板建议值(首次预览从 Template
    取建议,即便模板尚无订阅也可完成确认)。返回规范化 ``confirmation``
    与 ``schemeUid`` —— 前端编辑后带 DTO 重取摘要(POST preview),
    提交时回带 expectedFingerprint。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    await _subscribable(db, tpl, user)
    _suite_gate(tpl)
    sub = await integration_runner.get_subscription(db, tpl.id, user.id)
    dto = await _apply_credential_default(
        db, tpl,
        integration_runner.subscription_confirmation_prefill(tpl, sub))
    return await _summary_for(db, tpl, user, dto)


@router.post("/tasks/{task_id}/subscription/preview")
async def subscription_preview(
    task_id: int, user: CurrentUser, db: DbSession,
    body: SubscriptionConfirmation,
) -> dict:
    """编辑后带 DTO 重取摘要(计划 1A+1B):按提交的确认输入装载执行
    形态并重算指纹 —— 摘要、确认与派发指纹同一实现。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    await _subscribable(db, tpl, user)
    _suite_gate(tpl)
    dto = await _apply_credential_default(db, tpl, body.model_dump())
    return await _summary_for(db, tpl, user, dto)


async def _holder_line(db: AsyncSession, sub: IntegrationSubscription) -> dict:
    """负责人一行(页面稿 P14):当前持有人 + 0085 的换绑留痕(项目令牌换绑
    前的持有人与时刻;没有换绑过 = None)。前任按 id 软引用(列无外键),
    人不在了名字给 None。"""
    ids = {sub.holder_id, sub.holder_prev_id} - {None}
    names: dict[int, str] = {}
    if ids:
        names = {u.id: (u.display_name or u.username) for u in (await db.execute(
            select(User).where(User.id.in_(ids)))).scalars()}
    return {"id": sub.holder_id, "name": names.get(sub.holder_id),
            "prevId": sub.holder_prev_id,
            "prevName": names.get(sub.holder_prev_id),
            "movedAt": sub.holder_moved_at}


async def _latest_execution_line(db: AsyncSession, sub: IntegrationSubscription) -> dict | None:
    """本订阅最近一条执行(派发时冻结的模板 / 配置版本,0073):三栏比较的
    「最近执行」一栏 —— 已确认的版本 / 当前条件 / 上次真跑的版本摆在一起;
    没有执行过 = None。"""
    from ..models.execution import SOURCE_INTEGRATION, Execution

    ex = (await db.execute(
        select(Execution).where(
            Execution.subscription_id == sub.id,
            Execution.source_type == SOURCE_INTEGRATION)
        .order_by(Execution.id.desc()).limit(1))).scalar_one_or_none()
    if ex is None:
        return None
    return {"id": ex.id, "status": ex.status, "startedAt": ex.started_at,
            "finishedAt": ex.finished_at,
            "templateRevision": ex.template_revision,
            "execConfigId": ex.exec_config_id,
            "execConfigRevision": ex.exec_config_revision}


@router.get("/tasks/{task_id}/subscription/compare")
async def subscription_compare(
    task_id: int, user: CurrentUser, db: DbSession,
) -> dict:
    """「已确认版本 vs 当前有效条件 vs 最近执行」的分块比对(页面稿 P14;
    迁移 0085)。

    看的是**本人**在这模板上的订阅:确认记录(``consent_blocks`` = 分块
    摘要 + 身份小抄)对当前条件重算的投影逐块给 same / changed / unrecorded
    / unresolved,附当前指纹与订阅行上的是否一致(``matches`` —— 与派发
    同意闸同一个判定)、负责人一行与最近一条执行派发时冻结的版本。当前
    条件与收口信号的重确认复核同源装袋(:func:`integration_dispatch.
    _current_consent_inputs`):算不出来时 ``current.resolvable`` 为假、全部
    组块 unresolved,**不把「算不出」说成「内容变了」**。只读 —— 不回填、
    不改订阅行;没有订阅 = ``subscribed`` 假、组块空表。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    await _subscribable(db, tpl, user)
    _suite_gate(tpl)
    sub = await integration_runner.get_subscription(db, tpl.id, user.id)
    if sub is None:
        return {"subscribed": False, "recorded": False, "matches": False,
                "current": None, "consentedAt": None, "holder": None,
                "latestExecution": None, "blocks": []}
    from ..services import integration_dispatch as _idp
    inputs, sub_ctx, reason = await _idp._current_consent_inputs(db, sub, tpl)
    projection = inputs.projection() if inputs is not None else None
    fp_now = inputs.fingerprint() if inputs is not None else None
    blocks = integration_runner.consent_compare(
        sub.consent_blocks, projection,
        integration_runner.consent_summary(
            projection,
            exec_cfg=sub_ctx.exec_cfg if sub_ctx is not None else None)
        if projection is not None else None)
    return {
        "subscribed": True,
        "recorded": sub.consent_blocks is not None,
        "matches": fp_now is not None
        and fp_now == (sub.consent_fingerprint or ""),
        "current": {"resolvable": inputs is not None, "fingerprint": fp_now,
                    "reason": reason},
        "consentedAt": sub.consented_at,
        "holder": await _holder_line(db, sub),
        "latestExecution": await _latest_execution_line(db, sub),
        "blocks": blocks,
    }


class SubscribeIn(BaseModel):
    """确认提交(0071):单次提交确认 DTO 与 ``expectedFingerprint``
    —— 服务端按 DTO 重算指纹,失配 409(摘要之后内容又变,不得沿用
    旧摘要确认;并发修改 state_mapping 同律)。"""
    confirmation: SubscriptionConfirmation
    expectedFingerprint: str = Field(min_length=1)


async def _registrant_locked(db: AsyncSession, tpl: IntegrationTask,
                             user) -> bool:
    """注册方实例来源锁(M2b Q2):模板由项目令牌注册 ∧ 订阅人 = 模板
    属主(= 令牌当前负责人,§2.7 不变量)。"""
    if tpl.token_id is None or tpl.owner_id != user.id:
        return False
    from ..models.access_token import AccessToken
    tok = await db.get(AccessToken, tpl.token_id)
    return at_svc.is_project_token(tok)


async def _subscribe_target(db: DbSession, tpl, user: CurrentUser):
    """订阅的目标面:可订阅闸、Suite 延期、公共模板拒订、场景存在、
    同区闸(§11.5)—— 都在确认形态装载之前。"""
    await _subscribable(db, tpl, user)
    # D13(1C):Suite 模板启用面统一延期(先于公共闸 —— 更具体的答复)
    _suite_gate(tpl)
    # AC-50(复核 P2):公共模板**统一拒绝订阅**(属主也不例外)——
    # 属主自订阅新建后只会被运行闸暂停成 public_template(死循环:
    # 重确认恢复 → 派发闸再暂停);公共模板 = 纯目录面,执行走「fork
    # 到本域 → 确认订阅」后的本域模板。确认(新订阅 / 重新确认)是扩张动作
    # (表 C integration.subscribe,切片 1f-②):归档 / 删除态项目 409
    await _require_writable(
        db, user, tpl, key="integration.subscribe",
        closed={"public": _bad(
            "public_template_subscribe_forbidden",
            "公共模板不能直接订阅:请先 fork 到你的普通项目或"
            "私有空间,复制、映射并确认后订阅(AC-50)", 409)})
    scen = (await db.execute(select(ComposerScenario).where(
        ComposerScenario.scenario_id == tpl.scenario_id))).scalar() \
        if tpl.scenario_id else None
    if scen is None:
        raise _bad("scenario_not_found", "场景不存在", 404)
    # §11.5(复核 P1):确认面同区闸 —— 模板与实际执行目标必须落在同
    # 一执行项目(存量分叉行在此拦下;目标迁项目后旧订阅不可再确认)
    if tpl.project_id is not None and scen.project_id != tpl.project_id:
        raise _bad(
            "target_zone_mismatch",
            "模板与执行目标不在同一项目(§11.5):请将模板迁入目标项目"
            "或重建模板后再确认订阅", 409)
    return scen


async def _subscribe_confirmation(db: DbSession, tpl, user: CurrentUser,
                                  scen, body: SubscribeIn):
    """确认形态装载 + 指纹(摘要/确认/派发同一实现;0071:方案由确认
    DTO 解析并固化 UID,不再是模板建议绑定;0072:指纹含 exec_config
    组块 = 投影 + revision,绑定行内容变化即失配)。返回
    (DTO, 订阅生效上下文, 确认形态, 指纹)。"""
    dto = await _apply_credential_default(
        db, tpl, body.confirmation.model_dump())
    try:
        parse_cron(dto.get("triggerCron") or "")
    except CronError as e:
        raise _bad("cron_invalid", str(e)) from None
    if dto.get("resultPolicy") not in ("latest", "on_change"):
        raise _bad("result_policy_invalid", "resultPolicy ∈ latest | on_change")
    try:
        shape = await integration_runner.resolve_confirmation_shape(
            db, tpl, scen, dto)
    except integration_runner.IntegrationRunError as e:
        raise _bad(e.code, e.message, 422) from None
    # §20.3 schedule 启用/重新确认面:解析出的方案 blocked → 409 ——
    # 不把阻塞方案确认成可派发订阅(既有阻塞订阅由派发闸暂停,不自动
    # 恢复)。排在执行配置之前:阻塞方案缺失的组合先按它报。
    if shape.scheme is not None:
        from ..services import scheme_repair
        try:
            scheme_repair.require_ready(shape.scheme)
        except scheme_repair.SchemeRepairRequired:
            raise _bad(
                "scheme_repair_required",
                "运行方案处于待修复状态(组合依赖受阻),请先在方案修复"
                "入口完成修复(§20.3)", 409) from None
    # 生效执行上下文(与摘要/派发同一解析;台账 §3.159):个人行归本人、
    # 项目行归模板项目且当前有 use 面,默认行同样 fail-closed;方案固定
    # 的执行配置在这里生效。领域错误按订阅面的信封拒(配置行用不了 404,
    # 其余 409)—— 失败即拒,不降级
    sub_ctx = await _subscription_context(
        db, tpl, scen, holder_id=user.id,
        exec_config_id=dto.get("execConfigId"), scheme=shape.scheme,
        bindings=shape.bindings)
    _reject_context(sub_ctx)
    from ..services.plate_client import PlateUnavailableError
    _cross_env = None
    try:
        # 指纹输入装一次:指纹与下面的跨环境判定共用同一份模板环境
        inputs = await integration_runner.confirmation_inputs(
            db, tpl, scen, shape, exec_config=sub_ctx.block,
            participants=sub_ctx.participants)
        fp = inputs.fingerprint()
        # 确认记录(页面稿 P14):分块摘要 + 身份小抄,与指纹同一份输入
        record = inputs.consent_record(sub_ctx.exec_cfg)
        # 跨环境换用:服务端校验(摘要已提示并禁用确认,这里是最终保护)
        _cross_env = await _cross_env_swap_note(
            db, scen, shape.scheme_payload, shape.bindings, sub_ctx.slot_map,
            sub_ctx.participants, template_env=inputs.template_env)
    except PlateUnavailableError as e:
        raise _bad("plate_unavailable",
                   f"接口定义暂不可得,稍后再试: {e}", 502) from None
    except Exception as e:  # noqa: BLE001 — 订阅面失败口径:503
        raise _bad("alias_unavailable",
                   f"服务地址解析失败,暂不能订阅: {e}", 503) from None
    if _cross_env:
        raise _bad("exec_config_cross_env", _cross_env, 409)
    return dto, sub_ctx, shape, fp, record


async def _subscribe_consent_gates(db: DbSession, tpl, user: CurrentUser,
                                   dto: dict, body: SubscribeIn,
                                   fp: str) -> None:
    """确认比对与凭证来源闸:指纹失配 409(保存的即已通过比对的那次指纹,
    不再二次重算,无「比对后、入库前」窗口);项目凭证须是模板普通项目
    成员,项目令牌注册的模板恒用项目凭证。"""
    # P2.2:按 DTO 重算的指纹与回传值比对 —— 失配 409(保存的即已
    # 通过比对的那次指纹,不再二次重算,无「比对后、入库前」窗口)
    if body.expectedFingerprint != fp:
        raise _bad(
            "consent_stale",
            "模板内容或执行配置已变更,请重新查看执行内容摘要后确认",
            409)
    # 凭证来源按 **DTO 形态**判定(personal|project;投影内部已归一
    # 为存储语义 personal→NULL,不能拿投影值比对 —— 锁定腿会漏)
    cred_dto = (dto.get("credentialSource") or "personal")
    if cred_dto == "project":
        # S8:项目凭证只给普通项目模板的项目成员
        from ..services.zone import can_use_project_credentials
        if (await integration_runner.normal_project_of(db, tpl) is None
                or not await can_use_project_credentials(
                    db, user.id, tpl.project_id)):
            raise _bad("credential_source_invalid",
                       "项目凭证只能用于你所在普通项目的集成模板", 409)
    if (cred_dto == "personal"
            and await _registrant_locked(db, tpl, user)):
        # M2b Q2:项目令牌注册模板的注册方订阅恒用项目凭证(M3)
        raise _bad("credential_source_locked",
                   "项目令牌注册的任务恒用项目凭证,不能切换为个人凭证", 409)


def _consent_fields(shape, dto: dict, cfg, fp: str, now, record: dict) -> dict:
    """同意事实(整组四项)+ 调度字段 + 绑定(0072)+ 确认记录(0085):确认
    成功即同一事务一次写入;绑定时固化「绑定点看到的版本」快照(exec_
    config_revision)—— 之后绑定行内容变化由指纹的组块失配暂停,快照不
    随行漂移(验收 9:旧快照保持原值,重确认才落新值)。``record`` = 分块
    摘要 + 身份小抄(:meth:`ConsentInputs.consent_record`,与 ``fp`` 同一份输入)。"""
    # 凭证来源按 **DTO 形态**判定(personal|project;投影内部已归一
    # 为存储语义 personal→NULL,不能拿投影值比对 —— 锁定腿会漏)
    cred_dto = (dto.get("credentialSource") or "personal")
    return {
        "trigger_cron": shape.confirmation["triggerCron"],
        "result_policy": shape.confirmation["resultPolicy"],
        "target_system": shape.confirmation["targetSystem"],
        "output_mapping": shape.confirmation["outputMapping"],
        "state_mapping": shape.confirmation["stateMapping"],
        "credential_source": (None if cred_dto == "personal" else "project"),
        "scheme_choice": shape.confirmation["schemeChoice"],
        "scheme_id": shape.confirmation["schemeId"],
        "scheme_uid": shape.confirmation["schemeUid"],
        # 0072:显式绑定 = 行 + 当时版本;未显式 = None(派发按模板
        # 项目默认解析,默认漂移 C1→C2 由指纹组块收口 —— 解析到的默认
        # 行只进指纹,不落绑定列)
        "exec_config_id": (cfg.config_id
                           if cfg is not None
                           and dto.get("execConfigId") is not None
                           else None),
        "exec_config_revision": (int(cfg.revision or 0)
                                 if cfg is not None
                                 and dto.get("execConfigId") is not None
                                 else 0),
        "consent_fingerprint": fp, "consented_at": now,
        "consent_blocks": record}


async def _upsert_subscription(db: DbSession, tpl, user: CurrentUser,
                               fields: dict, now):
    """写入订阅行:新建直插;既有行走条件更新(WHERE … RETURNING)——
    运行竞争失败 409,原指纹与凭证来源保持。返回
    (订阅行, 是否重新确认, 是否重绑, 原绑定行)。"""
    sub = await integration_runner.get_subscription(db, tpl.id, user.id)
    # 0072:重绑审计 —— 绑定行(含 None→显式/显式→None)变化即记
    # 时间线;投影与版本均相同的重绑指纹不变,闸面无事发生,只落这条
    # 审计(计划:「重绑到投影和版本均相同的行只记审计」)。
    prev_cfg_id = (sub.exec_config_id if sub is not None else None)
    rebound_cfg = (prev_cfg_id != fields["exec_config_id"])
    was_reconfirm = False
    if sub is None:
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=user.id,
            enabled=True, state="idle", next_run_at=now, **fields)
        db.add(sub)
    else:
        # 0071:确认写面条件更新(WHERE … RETURNING)—— 运行竞争失败
        # 409,原指纹与凭证来源保持。3B 订阅状态门细化(计划「重确认与
        # 调度」):名下有非终态 Execution 的 running 同样放行 —— 同意
        # 事实整组照写(与有没有非终态执行无关),但调度字段不动并置
        # ``reconfirmed_pending``,由执行收口事务按当前内容重算比较;
        # 仅无在飞执行的 running(认领并发竞争 / 残留态)落 409。
        from sqlalchemy import or_ as sa_or
        from sqlalchemy import update as sa_update

        from ..models.execution import Execution
        from ..services.integration_dispatch import has_open_execution
        claimed = (await db.execute(
            sa_update(IntegrationSubscription)
            .where(
                IntegrationSubscription.id == sub.id,
                sa_or(
                    IntegrationSubscription.state != "running",
                    IntegrationSubscription.id.in_(select(Execution.id).where(
                        Execution.subscription_id
                        == IntegrationSubscription.id,
                        Execution.status.in_(("queued", "running"))))))
            .values(**fields)
            .returning(IntegrationSubscription.id))).scalar()
        if claimed is None:
            raise _bad(
                "subscription_running",
                "该订阅正在执行,请在运行结束后重新确认", 409)
        await db.refresh(sub)
        if await has_open_execution(db, sub.id):
            # 状态门:在飞执行期间的确认只落事实与信号,state、暂停
            # 原因、due 全部不动(收口事务消费信号时再决定恢复与否)
            sub.reconfirmed_pending = True
        else:
            was_reconfirm = (sub.state == "paused" and sub.paused_reason in (
                "template_changed", "made_private", "scheme_blocked"))
            if was_reconfirm:
                # 重新确认 = 恢复调度(待确认类暂停清干净,立即排期)
                sub.state = "idle"
                sub.paused_reason = ""
                sub.last_error = ""
                sub.next_run_at = now
            elif sub.state == "paused" and sub.paused_reason in (
                    "missing_credential", "auth_failed"):
                # 换凭证来源 = 补齐信号:凭证类暂停随之恢复(下拍重试)
                sub.state = "idle"
                sub.paused_reason = ""
                sub.next_run_at = now
    return sub, was_reconfirm, rebound_cfg, prev_cfg_id


async def _record_subscription_activity(db: DbSession, tpl,
                                        user: CurrentUser, sub,
                                        was_reconfirm: bool,
                                        rebound_cfg: bool,
                                        prev_cfg_id, fields: dict) -> None:
    """时间线:订阅(重新确认解除待确认暂停时,补记一条 resumed 配对;
    绑定行变化另记重绑审计,from/to = 绑定行 id,None = 未显式绑定走
    默认)。"""
    from ..services import activity as activity_svc
    await activity_svc.record(
        db, actor_id=user.id, kind="integration.subscribed",
        resource_type="integration", resource_id=str(tpl.id),
        detail={"name": tpl.name}, coalesce=False)
    if was_reconfirm:
        await activity_svc.record(
            db, actor_id=user.id, kind="integration.resumed",
            resource_type="integration", resource_id=str(tpl.id),
            detail={"name": tpl.name, "via": "reconfirm"},
            coalesce=False)
    if rebound_cfg:
        # 0072:重绑审计(from/to = 绑定行 id,None = 未显式绑定走默认)
        await activity_svc.record(
            db, actor_id=user.id, kind="integration.exec_config_rebound",
            resource_type="integration", resource_id=str(tpl.id),
            detail={"name": tpl.name, "from": prev_cfg_id,
                    "to": fields["exec_config_id"]},
            coalesce=False)


@router.post("/tasks/{task_id}/subscribe")
async def subscribe_task(
    task_id: int, user: CurrentUser, db: DbSession,
    body: SubscribeIn,
) -> dict:
    """显式订阅/重新确认(W0a① + 0071):按确认 DTO **整组写入**同意事实
    (确认值、凭证来源、同意指纹、consented_at)与调度字段;对
    template_changed/made_private/scheme_blocked 暂停的订阅 = 重新确认
    (恢复调度)。运行中的订阅竞争失败返回 409 ``subscription_running``,
    原指纹与凭证来源保持(条件更新零行即未写)。幂等。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    scen = await _subscribe_target(db, tpl, user)
    dto, sub_ctx, shape, fp, record = await _subscribe_confirmation(
        db, tpl, user, scen, body)
    await _subscribe_consent_gates(db, tpl, user, dto, body, fp)
    from ..services.integration_runner import _now as _ir_now
    now = _ir_now()
    fields = _consent_fields(shape, dto, sub_ctx.exec_cfg, fp, now, record)
    sub, was_reconfirm, rebound_cfg, prev_cfg_id = await _upsert_subscription(
        db, tpl, user, fields, now)
    await db.commit()
    await db.refresh(sub)
    await _record_subscription_activity(
        db, tpl, user, sub, was_reconfirm, rebound_cfg, prev_cfg_id, fields)
    return await _tpl_out_full(db, tpl, sub, user)




@router.delete("/tasks/{task_id}/subscription", status_code=204)
async def unsubscribe_task(
    task_id: int, user: CurrentUser, db: DbSession,
) -> None:
    """退订(P-3):删持有人订阅行(模板不动;重订 = 重新确认重建)。

    UPC 3B:一切删除订阅行的写面都在订阅锁下复核 —— 存在非终态
    Execution 则 409 ``subscription_has_open_execution`` 并列出执行,
    收口后才删除。"""
    from ..models.execution import Execution
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    # 退订是收缩动作(表 C integration.subscription.manage:活动与归档可做,
    # 删除态冻结),与自暂停同门同锁。公共库那一格是行级:公共模板早已不开
    # 新订阅,只剩历史遗留的订阅行,持有人退得掉;没有订阅行无事可做(204)
    await _require_writable(db, user, tpl, key="integration.subscription.manage")
    row = await integration_runner.get_subscription(db, tpl.id, user.id)
    if row is None:
        return          # 没有自己的订阅行:无事可做(幂等)
    open_ids = (await db.execute(
        select(Execution.id).where(
            Execution.subscription_id == row.id,
            Execution.status.in_(("queued", "running"))))).scalars().all()
    if open_ids:
        raise _bad(
            "subscription_has_open_execution",
            "订阅名下存在未收口的执行,收口后才可退订",
            409, executionIds=[int(i) for i in open_ids])
    await db.delete(row)
    await db.commit()
    # 时间线:退订(与 subscribed 成对)
    from ..services import activity as activity_svc
    await activity_svc.record(
        db, actor_id=user.id, kind="integration.unsubscribed",
        resource_type="integration", resource_id=str(tpl.id),
        detail={"name": tpl.name}, coalesce=False)


async def _my_subscription(
    db: AsyncSession, tpl: IntegrationTask, user: User,
) -> IntegrationSubscription:
    row = await integration_runner.get_subscription(db, tpl.id, user.id)
    if row is None:
        raise _bad("subscription_not_found", "尚未订阅该任务", 404)
    return row


async def _resume_subscription(db: AsyncSession, tpl: IntegrationTask,
                               sub: IntegrationSubscription, *, actor_id: int,
                               via: str) -> None:
    """「启动」的恢复逻辑(唯一实现):暂停订阅回 idle、立即排期;
    fail_streak 恢复即清零(重启失败阶梯);写时间线
    ``integration.resumed``(``via`` 记恢复路径)。"""
    if sub.paused_reason == "fail_streak":
        sub.fail_streak = 0   # W4:启动即重置连续失败计数
    sub.state = "idle"
    sub.paused_reason = ""
    sub.next_run_at = datetime.now(UTC)
    await db.commit()
    from ..services import activity as activity_svc
    await activity_svc.record(
        db, actor_id=actor_id, kind="integration.resumed",
        resource_type="integration", resource_id=str(tpl.id),
        detail={"name": tpl.name, "via": via}, coalesce=False)


#: 「启动」放行的暂停原因(§3.3 恢复入口):manual/fail_streak 可直接
#: 恢复;scope_denied(场景公开后)/ resource_not_allowed(缺项处置后)
#: 条件由管理者满足后启动,下次运行再过复核闸。§8.5:
#: precheck_config = 定时路径预检硬门的标签/地址域暂停码 —— 修正
#: 环境/地址/条目标签配置后人工恢复(凭证域命中沿用 missing_credential,
#: 复活钩子自动恢复,不走本码)。token_* 三类各有专属路径,不由
#: 「启动」代偿。authz C1:token_owner_ineligible 随 W5/0036 退役
#: (存量已由迁移恢复,不再产生)。
#: H3:holder_inactive = 订阅持有人账号停用(认领闸 / 停用入口的运维态
#: 暂停,services.integration_dispatch.PAUSE_HOLDER_INACTIVE)—— 重新启用
#: 不自动复活(行为模型 §2.1),由本人经「启动」恢复;仍停用的账号调不到
#: 本面,订阅即便被拉回 idle 也会被下一拍认领闸再次暂停
_RESUMABLE = ("manual", "fail_streak", "scope_denied",
              "resource_not_allowed", "precheck_config", "holder_inactive")


@router.post("/tasks/{task_id}/subscription/pause")
async def pause_my_subscription(
    task_id: int, user: CurrentUser, db: DbSession,
) -> dict:
    """W0b⑥(G-D):订阅者自暂停 —— paused/manual(凭证复活钩子不覆盖
    manual,只有本人 resume 可恢复)。幂等;调度面只认 idle,暂停即
    不再被认领。W4:owner 自有订阅同走此口。"""
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    # 自暂停是收缩动作:活动与归档项目上照常可做,删除态冻结;公共模板没有
    # 订阅这回事
    await _subscribable_write(
        db, tpl, user, key="integration.subscription.manage",
        on_public=_bad("subscription_not_found", "尚未订阅该任务", 404))
    sub = await _my_subscription(db, tpl, user)
    # 复核 P1:已处于强制暂停(非 _RESUMABLE 家族:scheme_blocked /
    # template_changed / made_private / public_template / token_* /
    # missing_credential)的订阅**不得被手动暂停改写原因** —— 否则
    # 方案修复后原因已是 manual,普通恢复入口(方案已 ready)即可回
    # idle,绕过重新确认;指纹同值时派发前比对也补不回这次确认。
    # 幂等保持原原因返回(本就暂停,无写面)。
    if sub.state == "paused" and sub.paused_reason not in _RESUMABLE:
        return await _tpl_out_full(db, tpl, sub, user)
    if sub.state != "paused" or sub.paused_reason != "manual":
        sub.state = "paused"
        sub.paused_reason = "manual"
        # 清掉上一轮运行的失败说明:manual 横幅/快照的 lastError 面只该
        # 出解绑与处置写入的备注(remap_detach_pause),陈旧运行错误当
        # 暂停说明展示会误导;与重新确认
        # 解除暂停时的清空同口径。
        sub.last_error = ""
        # UPC 3B 取消位接线:名下有非终态 Execution 的(在飞/待对账)
        # 清 due、保留 running_since,提交后经统一取消入口置取消位
        # (用户来源);已 accepted 的登记 cancellation outbox 走协作取消
        from ..services.integration_dispatch import open_execution_ids
        _open_ids = await open_execution_ids(db, sub.id)
        if _open_ids:
            sub.next_run_at = None
        await db.commit()
        if _open_ids:
            from ..services.integration_dispatch import cancel_open_executions
            await cancel_open_executions(db, _open_ids, source="user")
        # 时间线:自暂停(状态确变才记,幂等重按不刷屏)
        from ..services import activity as activity_svc
        await activity_svc.record(
            db, actor_id=user.id, kind="integration.paused",
            resource_type="integration", resource_id=str(tpl.id),
            detail={"name": tpl.name, "reason": "manual"},
            coalesce=False)
    return await _tpl_out_full(db, tpl, sub, user)


@router.post("/tasks/{task_id}/subscription/resume")
async def resume_my_subscription(
    task_id: int, user: CurrentUser, db: DbSession,
) -> dict:
    """W0b⑥:恢复(§3.3 恢复入口)。放行 ``_RESUMABLE`` 六类;其余暂停
    原因各有专属路径,恢复操作不代偿:

    * ``token_revoked`` → 409 提示先解绑(吊销是终态);
    * ``token_expired`` / ``token_invalidated`` → 409 提示续期或重新
      生成(完成后自动恢复);
    * template_changed/made_private → 重新订阅确认;
    * missing_credential → 补配凭证(复活钩子自动恢复)。

    ``holder_inactive``(H3)在放行列:账号重新启用后本人「启动」即恢复。
    """
    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None:
        raise _bad("not_found", "功能不存在", 404)
    # 「启动」重新开启调度,是扩张动作:归档 / 删除态项目 409(表 C
    # integration.subscribe);公共模板没有订阅这回事
    await _subscribable_write(
        db, tpl, user, key="integration.subscribe",
        on_public=_bad("subscription_not_found", "尚未订阅该任务", 404))
    sub = await _my_subscription(db, tpl, user)
    reason = sub.paused_reason or ""
    if sub.state == "paused" and reason not in _RESUMABLE:
        if reason == at_svc.PAUSE_TOKEN_REVOKED:
            hint = ("该暂停(token_revoked)不能由恢复操作解除:令牌已吊销"
                    "(终态),请先在集成详情「解绑令牌」转由账号管理")
        elif reason == at_svc.PAUSE_TOKEN_EXPIRED:
            hint = ("该暂停(token_expired)请在个人设置对令牌续期或"
                    "重新生成,完成后任务自动恢复")
        elif reason == at_svc.PAUSE_TOKEN_INVALIDATED:
            hint = ("该暂停(token_invalidated)请在个人设置重新生成令牌,"
                    "完成后任务自动恢复")
        else:
            hint = ("该暂停(" + reason + ")不能由恢复操作解除:"
                    "template_changed/made_private/scheme_blocked/"
                    "public_template 请重新订阅确认,"
                    "missing_credential 请补配凭证,"
                    "precheck_config 请先修正环境/地址/条目标签配置")
        raise _bad("resume_not_allowed", hint, 409)
    # §20.3 schedule 启用面:恢复前核对**订阅确认的方案**(0071:按
    # 固化 UID 取行,不再是模板建议绑定)—— blocked → 409(方案阻塞
    # 的订阅由派发闸收口为 channel failed,不在 _RESUMABLE 列)。
    if tpl.scenario_id and sub.scheme_choice != "raw":
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
        if scen is not None:
            scheme = await integration_runner._scheme_of_subscription(
                db, scen, sub)
            if scheme is not None:
                from ..services import scheme_repair
                try:
                    scheme_repair.require_ready(scheme)
                except scheme_repair.SchemeRepairRequired:
                    raise _bad(
                        "scheme_repair_required",
                        "运行方案处于待修复状态(组合依赖受阻),请先在"
                        "方案修复入口完成修复(§20.3)", 409) from None
    # 跨环境换用:恢复时再校验(第十二份评审)—— 仍带着跨环境换用的订阅
    # 恢复后下一次运行还会被派发段拦下,在这里直接说清楚怎么改
    if tpl.scenario_id:
        _scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
        if _scen is not None:
            _cross_env = await _resume_cross_env_note(
                db, tpl, _scen, sub, user)
            if _cross_env:
                raise _bad("exec_config_cross_env", _cross_env, 409)
    if sub.state == "paused":
        # UPC 3B 订阅状态门(运行时边界用例):名下有非终态 Execution 时
        # 恢复被拒 —— 收口后再启动;自动复活钩子同场景只置
        # ``resume_requested`` 由收口事务消费,手动面给显式答复。
        from ..services.integration_dispatch import has_open_execution
        if await has_open_execution(db, sub.id):
            raise _bad(
                "subscription_has_open_execution",
                "订阅名下存在未收口的执行,收口后才可恢复", 409)
        via = (reason if reason in ("fail_streak", "scope_denied",
                                    "resource_not_allowed")
               else "manual")
        await _resume_subscription(db, tpl, sub, actor_id=user.id, via=via)
    return await _tpl_out_full(db, tpl, sub, user)


# ── 批量卡片接口(方案 §7 取数契约)─────────────────────────────

class CardsIn(BaseModel):
    ids: list[str] = Field(max_length=50)


@router.post("/cards")
async def cards(body: CardsIn, user: CurrentUser, db: DbSession) -> dict:
    """工作台把布局里的 fn:<id> 一次发出;只回状态/时间/摘要,不回整行。"""
    out: list[dict] = []
    for raw in body.ids:
        if not raw.startswith("fn:"):
            continue
        try:
            tid = int(raw[3:])
        except ValueError:
            continue
        tpl = await db.get(IntegrationTask, tid)
        if tpl is None:
            out.append({"id": raw, "state": "removed"})
            continue
        if not await _readable(db, user, tpl):
            out.append({"id": raw, "state": "removed"})
            continue
        sub = await integration_runner.get_subscription(db, tpl.id, user.id)
        io = _sub_out(sub)   # W0a①:只读不播种,未订阅 → state none
        # W0b④:消费面字段(W3 凭证引导用:角标定位缺失别名)
        card_aliases = await integration_runner.auth_aliases_view(db, tpl)
        card_missing = await _missing_credentials(
            db, card_aliases, user.id,
            project_id=(await integration_runner.instance_cred_project_id(
                db, sub, tpl) if sub is not None else None))
        # Y4/方案 §7:卡片输出投影(0071:映射与 cron 都是订阅确认值)
        raw_outputs = (getattr(sub, "last_outputs", None) or {}) \
            if sub is not None else {}
        om = (sub.output_mapping
              if sub is not None and isinstance(sub.output_mapping, dict)
              else {})
        card_outputs = {dst: raw_outputs[src]
                        for src, dst in om.items()
                        if isinstance(dst, str) and dst and src in raw_outputs} \
            if om else dict(raw_outputs)
        stale = False
        if io["lastRunAt"]:
            # I2 双触发过期(D10)
            stale = integration_runner.is_stale(
                sub.trigger_cron, sub.last_run_at)
        out.append({
            "id": raw, "name": tpl.name, "state": io["state"],
            "enabled": io["enabled"],
            "runStatus": io["runStatus"], "checkStatus": io["checkStatus"],
            "checkMessage": io["checkMessage"],
            "checkChangedAt": io["checkChangedAt"],
            "pausedReason": io["pausedReason"],
            "failStreak": io["failStreak"],
            "lastRunAt": io["lastRunAt"], "lastError": io["lastError"],
            "cronText": describe_cron(
                sub.trigger_cron if sub is not None else tpl.trigger_cron),
            "stale": stale,
            "authAliases": card_aliases,
            "missingCredentials": card_missing,
            "outputs": card_outputs,
            "cardTemplate": tpl.card_template or "status",
        })
    return {"items": out}
