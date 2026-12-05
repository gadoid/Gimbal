"""Auth endpoints: register / login / refresh / me."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ..core.rate_limit import RateLimited, client_ip, check as _rl_check
from ..core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from ..models.user import User
from ._ownership import roles_with as _roles_with
from ..schemas.auth import (
    ChangePasswordIn,
    LoginIn,
    MeOut,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserPublic,
)
from ..core.config import settings
from ._codes import (
    ACCOUNT_DISABLED, AUTH_RATE_LIMITED, BAD_CREDENTIALS,
    NAME_TAKEN_ON_REGISTER, REGISTRATION_CLOSED, code_detail,
)
from ._name_checks import assert_name_available

router = APIRouter(prefix="/auth", tags=["auth"])


# ── auth 限流 ──────
def _enforce_rate_limit(
    action: str, request: Request, *, account: str | None = None,
) -> None:
    """双键滑动窗在耗尽面即 429(数值码 4291 + Retry-After);档位随
    settings 即时取值(测试可 monkeypatch),``AUTH_RATE_LIMIT_ENABLED=
    False`` 整面旁路(conftest 全套件默认旁路,见 tests/conftest)。"""
    if not settings.AUTH_RATE_LIMIT_ENABLED:
        return
    try:
        if action == "login":
            _rl_check(
                action, ip=client_ip(request), account=account,
                ip_max=settings.AUTH_LOGIN_IP_MAX,
                ip_window_s=settings.AUTH_LOGIN_IP_WINDOW_S,
                acct_max=settings.AUTH_LOGIN_ACCT_MAX,
                acct_window_s=settings.AUTH_LOGIN_ACCT_WINDOW_S)
        elif action == "register":
            _rl_check(
                action, ip=client_ip(request), account=account,
                ip_max=settings.AUTH_REGISTER_IP_MAX,
                ip_window_s=settings.AUTH_REGISTER_IP_WINDOW_S,
                acct_max=settings.AUTH_REGISTER_ACCT_MAX,
                acct_window_s=settings.AUTH_REGISTER_ACCT_WINDOW_S)
        else:  # refresh:body 是 token 非 username,只有 IP 面
            _rl_check(
                action, ip=client_ip(request),
                ip_max=settings.AUTH_REFRESH_IP_MAX,
                ip_window_s=settings.AUTH_REFRESH_IP_WINDOW_S)
    except RateLimited as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=code_detail(AUTH_RATE_LIMITED, "请求过于频繁,请稍后再试"),
            headers={"Retry-After": str(max(1, int(e.retry_after)))},
        ) from e



# ── helpers ──────────────────────────────────────────────────────
def _user_public(u: User) -> UserPublic:
    return UserPublic.model_validate(u)


def _token_out(u: User) -> TokenOut:
    # webhook v4 §3.6:access 与 refresh 都带 tv(= users.token_version),
    # 改密「退出其他会话」+1 后旧 JWT(含 refresh)整体失效
    access = create_access_token(subject=u.id, tv=u.token_version)
    refresh = create_refresh_token(subject=u.id, tv=u.token_version)
    return TokenOut(
        access_token=access,
        refresh_token=refresh,
        token_type="bearer",
        user=_user_public(u),
    )


# ── POST /register ───────────────────────────────────────────────
@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> TokenOut:
    _enforce_rate_limit("register", request, account=payload.username)
    # 首个真人用户判定 —— 只数 is_system=False(0015 迁移为集成平台
    # 模式种了 ``__platform__`` 系统用户,空库建库后 users 表恒有 1 行,
    # count()==0 永不成立 → 空库首个注册者拿不到 admin,且全站无 admin
    # 可开号的排障陷阱)。
    humans = (await db.execute(
        select(func.count()).select_from(User).where(
            User.is_system == False)  # noqa: E712
    )).scalar_one()
    first = humans == 0
    if not first and not settings.REGISTRATION_OPEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=code_detail(
                REGISTRATION_CLOSED, "自助注册已关闭,请联系管理员开通账号"),
        )
    # Normalize display_name the same way patch_user does: it doubles as
    # composer-ownership identity, so " Bob " / "Bob" must not coexist.
    payload.display_name = (payload.display_name or "").strip()
    # 用户名/display_name 查重 + 双向冲突检查(见 _name_checks)。
    await assert_name_available(
        db,
        username=payload.username,
        display_name=payload.display_name or None,
        code=NAME_TAKEN_ON_REGISTER,
    )
    user = User(
        username=payload.username,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role="super_admin" if first else "user",
    )
    db.add(user)
    await db.flush()
    if first:
        # 并发双管理员窗口自愈(仓内审计 P9):count-then-insert 竞态会让
        # 两个并发首注册都拿到 super_admin —— 插入后复检,若已有更早的
        # super_admin 在场,本单降级回 user。
        earlier = (await db.execute(
            select(func.count()).select_from(User).where(
                User.role.in_(_roles_with("users.manage")),
                User.id < user.id,
                User.is_system == False)  # noqa: E712
        )).scalar_one()
        if earlier:
            user.role = "user"
    # UPC §4 用户初始化事务:注册即创建默认私有空间(与用户行同一事务,
    # 延迟约束触发器在提交时校验「非系统用户至少一个默认空间」)
    from ..services.project_space import ensure_default_private_project

    await ensure_default_private_project(db, user.id)
    await db.commit()
    await db.refresh(user)
    return _token_out(user)


# ── POST /login ──────────────────────────────────────────────────
@router.post("/login", response_model=TokenOut)
async def login(
    payload: LoginIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> TokenOut:
    # 限流先于 bcrypt 验证 —— 爆破预算耗尽后连哈希都不算(成本面收口)
    _enforce_rate_limit("login", request, account=payload.username)
    user = (
        await db.execute(select(User).where(User.username == payload.username))
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=code_detail(BAD_CREDENTIALS, "用户名或密码错误"),
        )
    if getattr(user, "is_system", False):
        # 0015 平台系统用户:持有凭证池,不可登录平台
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=code_detail(BAD_CREDENTIALS, "用户名或密码错误"),
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=code_detail(ACCOUNT_DISABLED, "账号已停用"),
        )
    return _token_out(user)


# ── POST /refresh ────────────────────────────────────────────────
@router.post("/change-password", response_model=TokenOut)
async def change_password(
    payload: ChangePasswordIn, user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenOut:
    """自服务改密(webhook v4 §3.6):核验旧密码 → 写新哈希;两个可选
    动作默认勾选 —— ``invalidateTokens``:本人全部个人令牌与其负责的
    项目令牌落库失效(原因 password,平台令牌不受影响),N > 0 时发站内
    通知;
    ``logoutOthers``:token_version + 1 并返回新 JWT(其他会话的
    access/refresh 因 tv 过期全体 401)。审计按特权写口径不记(本人
    常规自管);令牌失效面走 token.invalidate 审计。"""
    from sqlalchemy import select as _select

    from ..services import access_token as at_svc

    row = (await db.execute(
        _select(User).where(User.id == user.id)
    )).scalar_one()
    if not verify_password(payload.old_password, row.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "bad_old_password", "msg": "旧密码不正确"},
        )
    # UPC 3B 锁序:凡同时触及订阅与用户/令牌的写面,先在订阅锁下处置
    # 订阅(暂停注册方实例),再改其余行 —— 旧顺序是先提交用户与令牌、
    # 再另开事务暂停订阅,撤销先提交会让在途握手按旧令牌放行。本处改
    # 为同一事务、订阅面先写,一笔提交;提交后走通知与审计。
    row.password_hash = hash_password(payload.new_password)
    row.must_change_password = False
    invalidated = 0
    _proj_n = 0
    _toks_to_pause = []
    if payload.invalidate_tokens:
        # 个人令牌全部落库失效(§3.6):停用/改密是仅有的两个失效入口;
        # 注册方实例按 §3.4 → token_invalidated 暂停并通知
        from ..models.access_token import AccessToken
        from sqlalchemy import update as _sa_update
        _toks_to_pause = (await db.execute(_select(AccessToken).where(
            AccessToken.principal_id == row.id,
            AccessToken.kind == at_svc.PERSONAL_KIND,
            AccessToken.revoked_at.is_(None),
            AccessToken.invalidated_at.is_(None),
        ))).scalars().all()
        # 订阅面先于令牌行处置(锁序 Subscription → 其余行);UPC 3B:
        # 收集在飞执行,提交后经统一取消入口置取消位
        _open_ids: list[int] = []
        for tok in _toks_to_pause:
            _paused = await at_svc.pause_token_instances(
                db, tok, at_svc.PAUSE_TOKEN_INVALIDATED,
                "令牌因改密失效;重新生成后任务自动恢复")
            _open_ids.extend(_paused["open_executions"])
        res = await db.execute(_sa_update(AccessToken).where(
            AccessToken.principal_id == row.id,
            AccessToken.kind == at_svc.PERSONAL_KIND,
            AccessToken.revoked_at.is_(None),
            AccessToken.invalidated_at.is_(None),
        ).values(invalidated_at=at_svc.now_utc(),
                 invalidated_reason=at_svc.REASON_PASSWORD))
        invalidated = int(res.rowcount or 0)
        # D14(清理;按方案建议先行落地,未经裁定):本人负责的项目令牌
        # 同口径失效(与个人令牌同一个开关)—— 修前只失效个人令牌,
        # 持有旧密码的人注册的项目令牌照常可用
        from .project_tokens import invalidate_holder_tokens_on_password_change

        _proj_n, _proj_open = await invalidate_holder_tokens_on_password_change(
            db, row.id)
        invalidated += _proj_n
        _open_ids.extend(_proj_open)
    if payload.logout_others:
        row.token_version = int(row.token_version or 0) + 1
    await db.commit()
    if payload.invalidate_tokens and _open_ids:
        from ..services.integration_dispatch import cancel_open_executions
        await cancel_open_executions(db, _open_ids, source="revocation")
    if invalidated:
        # §3.6:N 张访问令牌已因改密失效,需重新生成
        from ..services import audit as audit_svc
        await audit_svc.record(
            db, actor_id=row.id,
            actor_name=row.display_name or row.username,
            action="token.invalidate", resource_type="user",
            resource_id=str(row.id),
            detail={"reason": at_svc.REASON_PASSWORD, "count": invalidated})
        try:
            from ..services.notifications import create_notification
            await create_notification(
                db, user_id=row.id, type_="integration",
                title=f"{invalidated} 张访问令牌已因改密失效",
                body="经它们注册的任务已暂停;如需继续使用,请到"
                     "「个人设置 → 访问令牌」重新生成(完成后任务自动恢复)"
                     + (";你负责的项目令牌同理,到对应项目的「项目令牌」页"
                        "重新生成" if _proj_n else ""),
                link="/profile#tokens")
        except Exception as e:  # noqa: BLE001 — 通知是增强,失败不阻断
            logger.warning("auth: 改密令牌失效通知失败,继续暂停面:{}", e)
        await db.commit()
    return _token_out(await db.get(User, row.id))


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    payload: RefreshIn,
    db: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> TokenOut:
    _enforce_rate_limit("refresh", request)
    try:
        data = decode_token(payload.refresh_token)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
    if data.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="not a refresh token",
        )
    user = (
        await db.execute(select(User).where(User.id == int(data["sub"])))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="user not found or inactive",
        )
    # webhook v4 §3.6:refresh 同样带 tv —— 改密「退出其他会话」后,
    # 旧 refresh 不能再换新 access(auth.py:164 只查 is_active 的缺口)
    if int(data.get("tv") or 0) != int(user.token_version or 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "token_version_stale",
                    "message": "会话已被新密码或「退出其他会话」失效,"
                               "请重新登录"},
        )
    return _token_out(user)


# ── GET /me ──────────────────────────────────────────────────────
@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser,
             db: Annotated[AsyncSession, Depends(get_db)]) -> MeOut:
    # capabilities 按表 A 求值(前端 can() 的依据);
    # projects 与 GET /projects 同口径 —— UPC M1 统一可见性谓词
    # (services.project_access.visible_projects_clause):公共项目 +
    # 我所在的普通项目 + 我的私有空间;Admin+ 不旁路,平台管理员枚举
    # 不了他人私有空间(§6/AC-51)。
    from ._ownership import capabilities_of
    from ..models.project import Project, ProjectMember
    from ..services import project_access

    roles = {pid: role for pid, role in (await db.execute(
        select(ProjectMember.project_id, ProjectMember.role).where(
            ProjectMember.user_id == user.id))).all()}
    projs = (await db.execute(
        select(Project).where(
            project_access.visible_projects_clause(user.id))
        .order_by((Project.kind != Project.KIND_PUBLIC), Project.id))
    ).scalars().all()
    return MeOut(user=_user_public(user),
                 capabilities=capabilities_of(user.role),
                 must_change_password=bool(user.must_change_password),
                 projects=[{"id": p.id, "name": p.name, "kind": p.kind,
                            "role": roles.get(p.id),
                            "isDefault": p.is_default,
                            "status": p.status}
                           for p in projs])