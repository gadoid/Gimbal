"""GET /api/me/summary — 工作台身份卡一次取数(webhook v4 §5.3/P3)。

身份卡(D17)按 ``identity.card`` 偏好渲染:常驻统计(≤ 4)、告警
(按类开关,最多显示 3 条)、快捷入口(纯前端路由,无服务端数据)。
本端点把统计与告警一次取回,前端按偏好挑选 —— 不为每个小数字各开
一个端点。

``items`` = 统计 id 白名单(缺省全部);告警恒随行返回(前端按开关
过滤)。统计 id 是前端注册表口径,后端只产出自己算得出的项。
"""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.access_token import AccessToken
from ..models.auth_account import AuthAccount
from ..models.composer_scenario import ComposerScenario
from ..models.execution import Execution
from ..models.integration_subscription import IntegrationSubscription
from ..models.integration_task import IntegrationTask
from ..models.permission import Notification
from ..models.recent_visit import VISIT_KINDS
from ..services import access_token as at_svc

router = APIRouter(prefix="/me", tags=["me"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

#: 告警即将到期窗口(§5.1/D17 口径:7 天内到期)
EXPIRING_WINDOW_DAYS = 7


async def _stat_private_scenarios(db, user) -> int:
    """UPC M2:私有场景 = 我的私有空间内容(真实容器;旧「project_id
    空」计数面随资源迁移退役)。"""
    from ..models.project import Project

    from ..services.zone import my_private_projects

    priv = await my_private_projects(db, user.id)
    if not priv:
        return 0
    return int((await db.execute(select(func.count()).select_from(
        ComposerScenario).where(
            ComposerScenario.owner_id == user.id,
            ComposerScenario.project_id.in_(priv)))).scalar_one())


async def _stat_follows(db, user) -> int:
    from ..models.permission import UserStar
    return int((await db.execute(select(func.count()).select_from(
        UserStar).where(UserStar.user_id == user.id))).scalar_one())


async def _stat_tokens(db, user) -> int:
    return int((await db.execute(select(func.count()).select_from(
        AccessToken).where(
            AccessToken.principal_id == user.id,
            AccessToken.kind == at_svc.PERSONAL_KIND,
            AccessToken.revoked_at.is_(None)))).scalar_one())


async def _stat_today_failed(db, user, *, since) -> int:
    return int((await db.execute(select(func.count()).select_from(
        Execution).where(
            Execution.owner_id == user.id,
            Execution.status == "failed",
            Execution.created_at >= since))).scalar_one())


async def _stat_subscribed_integrations(db, user) -> int:
    return int((await db.execute(select(func.count()).select_from(
        IntegrationSubscription).where(
            IntegrationSubscription.holder_id == user.id))).scalar_one())


async def _stat_auths(db, user) -> int:
    return int((await db.execute(select(func.count()).select_from(
        AuthAccount).where(AuthAccount.owner_id == user.id))).scalar_one())


async def _stat_unread(db, user) -> int:
    return int((await db.execute(select(func.count()).select_from(
        Notification).where(
            Notification.user_id == user.id,
            Notification.read_at.is_(None)))).scalar_one())


@router.get("/summary")
async def me_summary(
    user: CurrentUser, db: DbSession,
    items: Annotated[list[str] | None, Query(max_length=16)] = None,
) -> dict:
    """身份卡统计与告警(§5.3)。``items`` 过滤统计项;告警恒返回。

    告警按类聚合(前端按 ``identity.card.alerts`` 开关过滤、按严重度
    排序取前 3):``token_invalidated`` / ``integration_paused`` /
    ``token_expiring`` / ``execution_failures``。"""
    from ..core.timeutil import ensure_aware
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    today_start = (now - timedelta(
        hours=now.hour, minutes=now.minute, seconds=now.second,
        microseconds=now.microsecond))
    window24 = now - timedelta(hours=24)

    makers = {
        "private_scenarios": lambda: _stat_private_scenarios(db, user),
        "follows": lambda: _stat_follows(db, user),
        "tokens": lambda: _stat_tokens(db, user),
        "today_failed": lambda: _stat_today_failed(
            db, user, since=today_start),
        "subscribed_integrations": lambda: _stat_subscribed_integrations(
            db, user),
        "auths": lambda: _stat_auths(db, user),
        "unread": lambda: _stat_unread(db, user),
    }
    wanted = set(items) if items else set(makers)
    stats: dict[str, int] = {}
    for key in wanted:
        maker = makers.get(key)
        if maker is not None:
            stats[key] = await maker()

    alerts: list[dict] = []

    # ── 访问令牌失效(error)──────────────────────────────────────
    invalidated = (await db.execute(select(AccessToken).where(
        AccessToken.principal_id == user.id,
        AccessToken.kind == at_svc.PERSONAL_KIND,
        AccessToken.invalidated_at.is_not(None),
        AccessToken.revoked_at.is_(None)))).scalars().all()
    for tok in invalidated:
        paused_n = 0
        if tok.kind == at_svc.PERSONAL_KIND:
            paused_n = int((await db.execute(select(func.count())
                .select_from(IntegrationSubscription).where(
                    IntegrationSubscription.state == "paused",
                    IntegrationSubscription.paused_reason.in_(
                        (at_svc.PAUSE_TOKEN_INVALIDATED,)),
                    IntegrationSubscription.template_id.in_(select(
                        IntegrationTask.id).where(
                        IntegrationTask.token_id == tok.id)),
                ))).scalar_one())
        reason_label = {"password": "改密失效", "deactivated": "停用失效",
                        "admin": "管理员强制失效"}.get(
                            tok.invalidated_reason or "", "已失效")
        title = f"{tok.name} {reason_label}"
        if paused_n:
            title += f" · {paused_n} 个任务已暂停"
        alerts.append({
            "id": f"token_invalidated:{tok.id}",
            "class": "token_invalidated", "severity": "error",
            "title": title, "action": "重新生成",
            "link": "/profile#tokens"})

    # ── 集成任务暂停(error;token/范围类成因)────────────────────
    # 注意先 await execute 再 .scalars():写成 `await db.execute(...).scalars()`
    # 会把整条链一起 await(对 coroutine 调 .scalars → 500 的陷阱)
    # 告警直接深链到集成详情页(此前统一跳列表页),
    # 并补上凭证认证失败(auth_failed)。详情页路由参数是模板 id(GET
    # /integration/tasks/{id} 对实例 id 404),链接取 inst.template_id
    # 而非 inst.id。平台模板暂停对
    # admin+ 全员可见的并集分支随平台模式退役 —— 恒按本人持有过滤。
    _paused_rows = await db.execute(select(IntegrationSubscription).where(
        IntegrationSubscription.state == "paused",
        IntegrationSubscription.holder_id == user.id))
    paused_insts = _paused_rows.scalars().all()
    # holder_inactive(H3):账号停用期间被暂停的订阅 —— 重新启用后不自动
    # 复活,告警要讲清成因并指去恢复(本人「启动」即恢复)
    from ..services.integration_dispatch import PAUSE_HOLDER_INACTIVE

    task_alert_reasons = (
        at_svc.PAUSE_TOKEN_REVOKED, at_svc.PAUSE_TOKEN_INVALIDATED,
        at_svc.PAUSE_TOKEN_EXPIRED,
        at_svc.PAUSE_RESOURCE_NOT_ALLOWED, at_svc.PAUSE_SCOPE_DENIED,
        "missing_credential", "fail_streak", "auth_failed",
        PAUSE_HOLDER_INACTIVE)
    reason_labels = {
        at_svc.PAUSE_TOKEN_REVOKED: "令牌已吊销",
        at_svc.PAUSE_TOKEN_INVALIDATED: "令牌已失效",
        at_svc.PAUSE_TOKEN_EXPIRED: "令牌已到期",
        at_svc.PAUSE_RESOURCE_NOT_ALLOWED: "超出令牌范围",
        at_svc.PAUSE_SCOPE_DENIED: "场景非公共",
        "missing_credential": "缺少凭证",
        "fail_streak": "连续失败",
        "auth_failed": "凭证认证失败",
        PAUSE_HOLDER_INACTIVE: "账号停用期间已暂停",
    }
    for sub in paused_insts:
        if sub.paused_reason not in task_alert_reasons:
            continue
        tpl = await db.get(IntegrationTask, sub.template_id)
        name = tpl.name if tpl is not None else f"#{sub.template_id}"
        pause_label = reason_labels.get(sub.paused_reason, "已暂停")
        alerts.append({
            "id": f"integration_paused:{sub.id}",
            "class": "integration_paused", "severity": "error",
            "title": f"{name} {pause_label}",
            "action": "查看", "link": f"/integrations/{sub.template_id}"})

    # ── 访问令牌即将到期(warn;7 天内)──────────────────────────
    expiring = (await db.execute(select(AccessToken).where(
        AccessToken.principal_id == user.id,
        AccessToken.kind == at_svc.PERSONAL_KIND,
        AccessToken.revoked_at.is_(None),
        AccessToken.invalidated_at.is_(None),
        AccessToken.expires_at <= now + timedelta(
            days=EXPIRING_WINDOW_DAYS)))).scalars().all()
    for tok in expiring:
        days = max(0, (ensure_aware(tok.expires_at) - now).days)
        alerts.append({
            "id": f"token_expiring:{tok.id}",
            "class": "token_expiring", "severity": "warn",
            "title": f"{tok.name} {days} 天后到期",
            "action": "续期", "link": "/profile#tokens"})

    # ── 近 24 小时执行失败(warn)────────────────────────────────
    failed24 = int((await db.execute(select(func.count()).select_from(
        Execution).where(
            Execution.owner_id == user.id,
            Execution.status == "failed",
            Execution.created_at >= window24))).scalar_one())
    if failed24:
        alerts.append({
            "id": "execution_failures", "class": "execution_failures",
            "severity": "warn",
            "title": f"近 24 小时 {failed24} 次执行失败",
            "action": "查看", "link": "/executions?status=failed"})

    severity_rank = {"error": 0, "warn": 1, "info": 2}
    alerts.sort(key=lambda a: severity_rank.get(a["severity"], 9))
    return {"stats": stats, "alerts": alerts}


# ══ recent-visits(DP-03 轻量版,2026-12-02)══════════════════════

class VisitIn(BaseModel):
    kind: Literal["scenario", "suite", "project", "execution",
                  "integration_task"]
    objectId: str = Field(min_length=1, max_length=64)


@router.post("/visits")
async def record_visit(body: VisitIn, user: CurrentUser,
                       db: DbSession) -> dict:
    """记录一次访问(工作台/切换器「最近访问」数据源)。

    可见性先决(visit_store._resolve 复用既有谓词):不可见/不存在
    404 且**不落行**;前端同对象 60s 去抖(App.vue),此处不做窗口
    —— 重复访问即 visit_count 累加,是统计不是错误。
    """
    from ..services import visit_store

    out = await visit_store.record_visit(db, user, body.kind, body.objectId)
    await db.commit()
    return out


@router.get("/recent-visits")
async def recent_visits(
    user: CurrentUser, db: DbSession,
    kind: str | None = Query(default=None),
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[dict]:
    """本人最近访问(倒序);已删/失权对象静默剔除,不 404 整表。

    ``kind`` 过滤当前消费者 = 切换器「最近访问」分组(kind=project);
    其余 kind 的写点随各自消费页接入,API 现成。
    """
    from ..services import visit_store

    if kind is not None and kind not in VISIT_KINDS:
        raise HTTPException(
            status_code=422,
            detail={"code": "bad_visit_kind",
                    "message": f"kind ∈ {' | '.join(VISIT_KINDS)}"})
    return await visit_store.list_recent(db, user, kind, limit)
