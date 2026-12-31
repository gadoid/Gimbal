"""User-management endpoints: list / create / patch / delete / reset-password.

Authorization (hardened):
* ``DELETE /{user_id}`` — admin only (a non-admin can never delete another
  account; self-delete is separately refused with 409/code 4091).
* ``PATCH /{user_id}``  — admin may patch anyone; a non-admin may only patch
  **themselves** and may NOT touch the ``role`` field (403/code 4032).
* ``reset-password``    — admin (for anyone) or the target user (for
  themselves); a non-admin resetting *someone else's* password is refused
  (403/code 4033) — this used to be a full account-takeover vector.
* All endpoints require a Bearer token; missing/invalid → 401 (handled by
  :func:`app.core.deps.get_current_user`).

Hard business constraints:
* DELETE /{user_id}: caller must NOT be the target → 409 / code 4091.
* DELETE /{user_id}: target admin may not be the last admin → 409 / code 4092.
* PATCH /{user_id}: demoting an admin to non-admin may not leave zero admins →
  409 / code 4092.
* Reset-password returns a fresh random 12-char plaintext password exactly
  once; only the bcrypt hash is persisted.

授权体系切片 2d(方案 §3.7 / §4.6 / §4.7):末位保护的三处判定(降级、停用、
删除)读表 D 的平台角色规则(``app/authz/grants.py``);用户列表与单行回包每行
下发 ``capabilities`` / ``grantableRoles`` / ``blockedReason``,与这两个写端点
是同一组函数的两次调用 —— 位为真端点必放行,位为假端点必拒绝。在职的用户
管理者数是全局一次查询(此前前端按当前页的行数估,跨页会误判)。平台末位
保护只有应用层这一道,没有数据库触发器(方案 §4.7 登记的已知差异)。
"""
from __future__ import annotations

import random
import string
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from loguru import logger
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.grants import (
    CHANGE,
    DEACTIVATE,
    DELETE,
    PLATFORM_ROLE,
    MemberFacts,
    grantable_roles,
    revoke_permits,
    user_actions,
)
from ..core.db import get_db
from ..core.deps import AdminUser, CurrentUser, MemberUser
from ..core.security import hash_password
from ..models.auth_account import AuthAccount
from ..models.constant_entry import ConstantEntry
from ..models.user import User
from ..schemas.user import (
    UserCapabilities,
    UserCreateIn,
    UserDeleteIn,
    UserListOut,
    UserOut,
    UserPatchIn,
)
from ..services import access_token as at_svc
from ._codes import (
    ADMIN_REQUIRED,
    LAST_ADMIN,
    MEMBER_PATCH_FORBIDDEN,
    NAME_TAKEN,
    RESET_OTHER_PASSWORD,
    SELF_DELETE,
    USER_NOT_FOUND,
    code_detail,
)
from ._name_checks import assert_name_available
from ._ownership import has_capability, roles_with

router = APIRouter(prefix="/users", tags=["users"])


# ── helpers ────────────────────────────────────────────────────────────
def _user_out(u: User) -> UserOut:
    return UserOut.model_validate(u)


def _gen_random_password(length: int = 12) -> str:
    """Cryptographically-strong random password (digits + letters)."""
    alphabet = string.ascii_letters + string.digits
    rng = random.SystemRandom()
    return "".join(rng.choice(alphabet) for _ in range(length))


async def _count_admins(db: AsyncSession) -> int:
    """末位管理员保护计数:按 ``super_admin`` 计(authz W1 更名后原
    admin 级 = super_admin;若仍按 admin 计,迁移后计数为 0、保护失效)。
    A4(②):只数在职(``is_active`` ∧ 非系统)—— 与项目级延迟触发器
    ``project_member_admin_invariant`` 的有效管理员口径同源;停用后残留
    的管理员行不计,否则末位在职管理员可被降级 / 停用到零。"""
    return (
        await db.execute(select(func.count()).select_from(User).where(
            User.role.in_(roles_with("users.manage")),
            User.is_active.is_(True),
            User.is_system.is_(False),
        ))
    ).scalar_one()


def _can_manage(caller: User) -> bool:
    """请求者持 ``users.manage``(表 A:超管)。"""
    return has_capability(caller, "users.manage")


def _facts(target: User, *, valid_admins: int,
           viewer_id: int | None = None) -> MemberFacts:
    """表 D 平台角色规则要的事实(纯函数):目标的角色、是否在职(在职 ∧ 非
    系统)、是不是请求者本人、全平台在职的用户管理者数(**含目标自己**)。
    已停用的超管不算有效:被降级或删除不减员,不得误拦(A4(②))。"""
    return MemberFacts(
        role=target.role,
        employed=bool(target.is_active) and not target.is_system,
        valid_admins=valid_admins,
        own_row=(target.id == viewer_id) if viewer_id is not None else None,
        system=bool(target.is_system))


async def _user_row(db: AsyncSession, viewer: User, target: User, *,
                    valid_admins: int | None = None) -> UserOut:
    """用户管理面的一行:基础字段 + 行能力位(与写端点同一组表 D 函数)。
    ``valid_admins`` 由列表每页算一次传入,行内不查库。"""
    if valid_admins is None:
        valid_admins = await _count_admins(db)
    acts = user_actions(
        _facts(target, valid_admins=valid_admins, viewer_id=viewer.id),
        can_manage=_can_manage(viewer))
    out = _user_out(target)
    out.capabilities = UserCapabilities(
        editProfile=acts.edit_profile, setRole=acts.set_role,
        deactivate=acts.deactivate, activate=acts.activate,
        delete=acts.delete, resetPassword=acts.reset_password)
    out.grantableRoles = list(acts.grantable_roles)
    out.blockedReason = acts.blocked_reason
    return out


# ── GET /roster — 成员选择器 ─────────────────
@router.get("/roster")
async def get_roster(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """分发对话框的成员选择器:CurrentUser 可调(分发是 user 级能力,
    现有 GET /users 是 member+ 且带管理字段,不能降级复用)。

    仅 ``is_active`` 用户、排除自己;User 表无 email 列,不为选人器
    加列 —— ``display_name (username)`` 对内部平台足够定位人。
    不分页、上限 200,前端本地过滤(团队规模下比搜索接口省事)。
    """
    rows = (await db.execute(
        select(User)
        .where(User.is_active.is_(True), User.id != user.id,
               User.is_system.is_(False))
        .order_by(User.display_name, User.username)
        .limit(200)
    )).scalars().all()
    return {"items": [
        {"id": u.id, "username": u.username,
         "display_name": u.display_name or ""}
        for u in rows
    ]}


# ── GET / ──────────────────────────────────────────────────────────────
@router.get("", response_model=UserListOut)
async def list_users(
    user: MemberUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    q: Annotated[str | None, Query(max_length=64)] = None,
    role: Annotated[str | None, Query(max_length=16)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> UserListOut:
    """List every user(M2.5 收紧:member+ 可见;原「任何登录用户全量
    可见」的 spec-1 遗留闭合 —— 权限方案 §5.3)。M4(§6.3):q
    (username/display_name 子串)+ role 精确 + Page 信封。"""
    base = select(User).where(User.is_system.is_(False))
    if q:
        base = base.where(or_(
            User.username.ilike(f"%{q}%"),
            User.display_name.ilike(f"%{q}%"),
        ))
    if role:
        base = base.where(User.role == role)
    total = (await db.execute(
        select(func.count()).select_from(base.subquery())
    )).scalar_one()
    rows = (await db.execute(
        base.order_by(User.id)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    # 在职的用户管理者数全局算一次(不分页):末位保护看的是全平台
    valid_admins = await _count_admins(db) if _can_manage(user) else 0
    return UserListOut(
        items=[await _user_row(db, user, u, valid_admins=valid_admins)
               for u in rows],
        total=total, page=page, page_size=page_size,
    )


# ── GET /{user_id} ─────────────────────────────────────────────────────
@router.get("/{user_id}", response_model=UserOut)
async def get_user(
    user_id: int,
    user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserOut:
    """管理面按 id 取单个用户(用户管理 → 该用户的访问令牌子页标题等)。

    users.manage 闸;系统用户与列表面同口径不可见。读操作不写审计
    (口径同 roster/list)。
    """
    target = (
        await db.execute(select(User).where(
            User.id == user_id, User.is_system.is_(False)))
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=code_detail(USER_NOT_FOUND, "用户不存在"),
        )
    return await _user_row(db, user, target)


# ── POST / ─────────────────────────────────────────────────────────────
@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    payload: UserCreateIn,
    user: AdminUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserOut:
    """Create a new user(M2.5 收紧:admin 开号 —— 创建账号是人事权,
    spec-1「任何登录用户可开号」的遗留闭合,权限方案 §5.3)。"""
    # Normalize display_name like patch_user: it doubles as composer
    # ownership identity, so " Bob " / "Bob" must not coexist.
    payload.display_name = (payload.display_name or "").strip()
    # 用户名/display_name 查重 + 双向冲突检查(见 _name_checks):
    # display_name 兼作归属标识,冒用他人显示名 = 提权接管其资源。
    await assert_name_available(
        db,
        username=payload.username,
        display_name=payload.display_name or None,
        code=NAME_TAKEN,
    )
    new_user = User(
        username=payload.username,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(new_user)
    await db.flush()
    # UPC §4 用户初始化事务:管理员开号同事务创建默认私有空间
    from ..services.project_space import ensure_default_private_project

    await ensure_default_private_project(db, new_user.id)
    await db.commit()
    await db.refresh(new_user)
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action="user.create", resource_type="user", resource_id=str(new_user.id),
        resource_name=new_user.display_name or new_user.username,
        detail={"username": new_user.username, "role": new_user.role},
    )
    return await _user_row(db, user, new_user)


# ── PATCH /{user_id} ───────────────────────────────────────────────────
@router.patch("/{user_id}", response_model=UserOut)
async def patch_user(
    user_id: int,
    payload: UserPatchIn,
    caller: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserOut:
    """Update ``display_name`` / ``is_admin`` / ``is_active`` / ``new_password``.

    Authorization:
    * admin caller — may patch any user, any field.
    * non-admin caller — may only patch **themselves** (403/4032 on other
      targets) and may never touch ``role`` (privilege-escalation fix).

    Constraint: demoting the last admin(``role`` 从 admin 降下)被 409 拒。
    """
    target = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=code_detail(USER_NOT_FOUND, "用户不存在"),
        )
    # D32 系统用户保护:按 id 直取的 PATCH 无防护 —— 一次调用就能停用
    # __platform__(全部平台令牌失效)。系统用户一律 409。
    if getattr(target, "is_system", False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "system_user_protected",
                    "message": "系统用户(__platform__)受保护,"
                               "不能停用或修改"},
        )

    data = payload.model_dump(exclude_unset=True)
    # 审计前值快照:role/is_active 的旧值在改写前留底(读侧渲染
    # 「从 X 改为 Y」,事后资源/记录不可追)
    prev_role, prev_active = target.role, target.is_active

    # ── authorization (privilege-escalation fix) ──
    if not _can_manage(caller):
        if target.id != caller.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=code_detail(MEMBER_PATCH_FORBIDDEN, "普通用户只能修改自己的资料"),
            )
        if "role" in data:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=code_detail(MEMBER_PATCH_FORBIDDEN, "只有管理员可以变更角色"),
            )

    # 末位保护读表 D 的平台角色规则(app/authz/grants.py,方案 §3.7):降级与
    # 停用之后,平台仍须有在职的用户管理者。计数只数在职、目标自身不计入
    # (A4(②))—— 已停用的超管被降级不减员,不拦。降级那一侧看可授角色:
    # 末位在职超管只能保持「超级管理员」。规则的另一半(目标非系统、停用不做
    # 本人)是上面的 system_user_protected 与下方「自改面」的 403。
    facts = _facts(target, valid_admins=await _count_admins(db),
                   viewer_id=caller.id)
    demoted = ("role" in data and data["role"] != target.role
               and data["role"] not in grantable_roles(
                   CHANGE, facts, grant_kind=PLATFORM_ROLE))
    if demoted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=code_detail(LAST_ADMIN, "不能降级最后一个管理员"),
        )

    # A4(②):末位保护覆盖停用轴(此前只有降级轴)—— 停用一名在职管理员
    # 后若再无在职管理员 → 409;否则平台降到零在职超管,此后无人能恢复
    deactivating = ("is_active" in data and prev_active
                    and not data["is_active"]
                    and not revoke_permits(PLATFORM_ROLE, DEACTIVATE, facts))
    if deactivating:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=code_detail(LAST_ADMIN, "不能停用最后一个管理员"),
        )

    # A4(①):自改面不得提权、不得绕过改密流程 —— 本人改本人时 is_active
    # 与 new_password 一律拒(有无 users.manage 同口径):停用不是自助动作
    # (令牌全失效、只能等他人恢复);改密只认 /auth/change-password(验旧
    # 密码)与 reset-password(强制改密三件套),裸写哈希两套流程都绕开。
    if target.id == caller.id and ("is_active" in data or "new_password" in data):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=code_detail(MEMBER_PATCH_FORBIDDEN,
                               "本人不能经此接口停用账号或修改密码"),
        )

    if "display_name" in data:
        new_name = (data["display_name"] or "").strip()
        if new_name and new_name != (target.display_name or ""):
            # Ownership-identity uniqueness (see _name_checks).
            await assert_name_available(
                db, display_name=new_name, code=NAME_TAKEN, exclude_id=target.id
            )
        target.display_name = new_name
    if "role" in data and data["role"] != target.role:
        old_role = target.role
        target.role = data["role"]
        # 通知接线(P1b,权限方案 §3.2):升降级即时告知本人
        from ..services import notifications as notify_svc
        try:
            await notify_svc.create_notification(
                db,
                user_id=target.id,
                type_="role_changed",
                title=f"角色已变更为 {data['role']}",
                body=f"管理员将你的角色从 {old_role} 调整为 {data['role']}。"
                     "权限即时生效。",
                link="/home",
                commit=False,
            )
        except Exception as e:  # noqa: BLE001 — 通知是增强,不阻断
            logger.warning("users: 角色变更通知失败,继续权限写面:{}", e)
    revoked_tokens = 0
    _deact_open_ids: list[int] = []   # 停用面在飞执行(提交后置取消位)
    if "is_active" in data:
        # UPC §13:停用用户前,若其为某些活跃普通项目的最后一个有效
        # 管理员 → 409(须先交接或归档;DB 延迟约束触发器兜底)
        if prev_active and not data["is_active"]:
            from ..services.project_space import projects_where_sole_valid_admin

            sole_admin_of = await projects_where_sole_valid_admin(
                db, target.id)
            if sole_admin_of:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "user_last_project_admin",
                            "message": "该用户是普通项目的最后一个有效"
                                       f"管理员(项目 {sole_admin_of}),"
                                       "须先交接管理员权限或归档项目",
                            "projectIds": sole_admin_of},
                )
        # UPC 3B 锁序:凡同时触及订阅与用户/令牌的写面,先在订阅锁下
        # 处置订阅(逐令牌暂停注册方实例),再改用户与令牌行 —— 同一
        # 事务一笔提交(旧顺序是先改用户与令牌、再暂停订阅,须调换);
        # 在飞执行收集后,提交后经统一取消入口置取消位(撤销来源)。
        if prev_active and not data["is_active"]:
            from ..models.access_token import AccessToken
            _deact_toks = (await db.execute(select(AccessToken).where(
                AccessToken.principal_id == target.id,
                AccessToken.kind == at_svc.PERSONAL_KIND,
                AccessToken.revoked_at.is_(None),
                AccessToken.invalidated_at.is_(None),
            ))).scalars().all()
            for tok in _deact_toks:
                _paused = await at_svc.pause_token_instances(
                    db, tok, at_svc.PAUSE_TOKEN_INVALIDATED,
                    "令牌因属主停用失效;属主重新启用后需重新生成令牌")
                _deact_open_ids.extend(_paused["open_executions"])
            # H3:停用同时按持有人暂停其名下 idle 集成订阅(订阅别人模板的
            # 订阅不经令牌面,此前停用后仍被认领建执行);排在令牌注册方
            # 实例之后 —— 已按 token_invalidated 暂停的不改写成因。失败与
            # 同分支令牌失效同等对待(不吞:半程停用即订阅无限重排的形态);
            # 函数内 import 避免与派发面循环导入。重新启用不自动恢复。
            from ..services.integration_dispatch import (
                pause_subscriptions_of_deactivated,
            )
            await pause_subscriptions_of_deactivated(db, target.id)
        target.is_active = data["is_active"]
        # webhook v4 §3.6(D13):停用 → 本人全部个人令牌落库失效
        # (原因 deactivated;平台令牌属 __platform__,不受影响)——
        # 本路由是唯一的停用入口。重新启用**不**恢复,需重新生成。
        if prev_active and not data["is_active"]:
            from sqlalchemy import update as _sa_update

            from ..models.access_token import AccessToken
        
            # RETURNING 只取本次 UPDATE 命中的行(按
            # invalidated_reason==deactivated 重取会把上一轮停用
            # 失效、尚未重新生成的历史令牌再通知一遍)
            res = await db.execute(_sa_update(AccessToken).where(
                AccessToken.principal_id == target.id,
                AccessToken.kind == at_svc.PERSONAL_KIND,
                AccessToken.revoked_at.is_(None),
                AccessToken.invalidated_at.is_(None),
            ).values(invalidated_at=at_svc.now_utc(),
                     invalidated_reason=at_svc.REASON_DEACTIVATED)
                .returning(AccessToken.id))
            hit_ids = list(res.scalars().all())
            revoked_tokens = len(hit_ids)
            # 订阅面已在上方锁序先行处置(逐令牌暂停+通知);此处仅落
            # 令牌行失效,不再重复暂停面
            # M2b Q2:停用者负责的项目令牌 —— 不落库失效(认证派生拒绝),
            # 提醒各项目其余管理员换绑负责人
            from .project_tokens import notify_holder_lost
            pids = (await db.execute(select(AccessToken.project_id).where(
                AccessToken.kind == at_svc.PROJECT_KIND,
                AccessToken.principal_id == target.id,
                AccessToken.revoked_at.is_(None)).distinct())).scalars().all()
            for _pid in pids:
                await notify_holder_lost(db, _pid, target.id)
    _reset_invalidated = 0
    _reset_project_invalidated = 0
    _reset_open_ids: list[int] = []   # 改密三件套在飞执行(提交后置取消位)
    if "new_password" in data:
        # A4(④):经 PATCH 改他人密码并入重置密码三件套(走 reset-password
        # 入口的同一实现)—— 此前只写哈希:不失效令牌、不踢会话、不置强制
        # 改密,等于一条静默接管通道。本人自改已在上方拒(①)。
        target.password_hash = hash_password(data["new_password"])
        (_reset_invalidated, _reset_project_invalidated, _reset_open_ids,
         ) = await _reset_password_effects(db, target)

    await db.commit()
    if _deact_open_ids:
        from ..services.integration_dispatch import cancel_open_executions
        await cancel_open_executions(
            db, _deact_open_ids, source="revocation")
    if "new_password" in data:
        await _finish_password_reset(
            db, caller, target,
            invalidated=_reset_invalidated, open_ids=_reset_open_ids,
            project_invalidated=_reset_project_invalidated)
    await db.refresh(target)
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=caller.id,
        actor_name=caller.display_name or caller.username,
        action="user.role_change", resource_type="user", resource_id=str(target.id),
        resource_name=target.display_name or target.username,
        detail={"username": target.username, "changed": sorted(data.keys()),
                "role": target.role, "is_active": target.is_active,
                "role_from": prev_role, "is_active_from": prev_active},
    )
    if revoked_tokens:
        # 停用连带令牌失效单独留痕(访问授权的收缩,取证面)
        await audit_svc.record(
            db, actor_id=caller.id,
            actor_name=caller.display_name or caller.username,
            action="token.invalidate", resource_type="user",
            resource_id=str(target.id),
            resource_name=target.display_name or target.username,
            detail={"reason": "deactivated", "count": revoked_tokens},
        )
    return await _user_row(db, caller, target)


# ── 重置密码三件套(reset-password 入口与 PATCH 改他人密码共用)────────
async def _reset_password_effects(
    db: AsyncSession, target: User,
) -> tuple[int, int, list[int]]:
    """authz W6(方案 10.1):重置不再是接管通道 —— 三件套:
    ① must_change_password(只能改密门,deps.CurrentUser 403
       password_change_required,白名单 /auth/me//auth/refresh/
       /auth/change-password);
    ② 本人全部个人令牌与其负责的项目令牌落库失效(REASON_PASSWORD,
       与自服务改密同款;项目令牌见下方 D14 一段);
    ③ token_version + 1(旧 JWT access/refresh 整体失效)。

    A4(④):三件套的唯一实现 —— ``POST /users/{id}/reset-password`` 与
    ``PATCH /users/{id}`` 的 ``new_password``(改他人)都经此,后者此前
    是一条只写哈希的独立改密路径。只写不提交(调用方同事务一笔提交);
    返回 ``(失效的个人令牌数, 失效的项目令牌数, 提交后待置取消位的在飞
    执行 id)``。
    """
    from datetime import UTC, datetime

    from sqlalchemy import update as _sa_update

    from ..models.access_token import AccessToken

    target.must_change_password = True
    target.token_version = int(target.token_version or 0) + 1
    # UPC 3B 锁序:先在订阅锁下处置订阅(逐令牌暂停注册方实例),再改
    # 令牌行 —— 同一事务一笔提交(旧顺序是先提交用户/令牌、再另开事务
    # 暂停订阅)。只取尚未失效的令牌(同文件停用面的教训:按
    # invalidated_reason 重取会把上一轮重置失效、尚未重新生成的历史令牌
    # 再暂停一遍)。与自服务改密、停用两个入口同序:先暂停,后落库。
    toks = (await db.execute(select(AccessToken).where(
        AccessToken.principal_id == target.id,
        AccessToken.kind == at_svc.PERSONAL_KIND,
        AccessToken.revoked_at.is_(None),
        AccessToken.invalidated_at.is_(None),
    ).order_by(AccessToken.id))).scalars().all()
    _open_ids: list[int] = []
    for tok in toks:
        _paused = await at_svc.pause_token_instances(
            db, tok, at_svc.PAUSE_TOKEN_INVALIDATED,
            "令牌因密码重置失效;重新生成后任务自动恢复")
        _open_ids.extend(_paused["open_executions"])
    if toks:
        await db.execute(_sa_update(AccessToken).where(
            AccessToken.id.in_([t.id for t in toks]),
            AccessToken.invalidated_at.is_(None),
        ).values(invalidated_at=datetime.now(UTC),
                 invalidated_reason=at_svc.REASON_PASSWORD))
    # D14(清理;按方案建议先行落地,未经裁定):本人负责的项目令牌同口径
    # 失效 —— 修前只失效个人令牌,持有旧密码的人注册的项目令牌照常可用
    from .project_tokens import invalidate_holder_tokens_on_password_change

    project_invalidated, _proj_open = (
        await invalidate_holder_tokens_on_password_change(db, target.id))
    _open_ids.extend(_proj_open)
    return len(toks), project_invalidated, _open_ids


async def _finish_password_reset(
    db: AsyncSession, caller: User, target: User, *,
    invalidated: int, open_ids: list[int], project_invalidated: int = 0,
) -> None:
    """重置密码的提交后收尾(A4④:两个入口共用):在飞执行置取消位 +
    审计 ``user.reset_password`` + 通知本人。"""
    if open_ids:
        from ..services.integration_dispatch import cancel_open_executions
        await cancel_open_executions(db, open_ids, source="revocation")
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=caller.id,
        actor_name=caller.display_name or caller.username,
        action="user.reset_password", resource_type="user",
        resource_id=str(target.id),
        resource_name=target.display_name or target.username,
        detail={"username": target.username, "self": caller.id == target.id},
    )
    # 通知本人(强制改密 + 令牌失效两件事都说清)
    try:
        from ..services.notifications import create_notification

        await create_notification(
            db, user_id=target.id, type_="account",
            title="密码已被管理员重置",
            body=("管理员重置了你的密码,请使用临时密码登录后立即修改;"
                  f"你的 {invalidated} 张个人令牌已同步失效(经它们注册的"
                  "任务已暂停,改密后到「个人设置 → 访问令牌」重新生成)"
                  + (f";你负责的 {project_invalidated} 张项目令牌也已失效"
                     "(到对应项目的「项目令牌」页重新生成,或换绑负责人)"
                     if project_invalidated else "")),
            link="/profile#security")
    except Exception as e:  # noqa:BLE001 — 通知是增强,不阻断
        logger.warning("users: 密码重置通知失败,继续令牌失效面:{}", e)


# ── POST /{user_id}/reset-password ─────────────────────────────────────
@router.post(
    "/{user_id}/reset-password",
    response_model=dict,
    status_code=status.HTTP_200_OK,
)
async def reset_password(
    user_id: int,
    caller: CurrentUser,  # noqa: ARG001 — bearer required
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Generate a fresh random password for ``user_id`` and persist its hash.

    Authorization: admin (any target) or the target user themselves
    (account-takeover fix: a non-admin can no longer reset *someone else's*
    password and receive the plaintext).  The plaintext password is
    returned **once** in the response and is never stored on the server.
    """
    target = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=code_detail(USER_NOT_FOUND, "用户不存在"),
        )
    if not _can_manage(caller) and caller.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=code_detail(RESET_OTHER_PASSWORD, "只有管理员或本人可以重置该密码"),
        )

    new_pw = _gen_random_password(12)
    target.password_hash = hash_password(new_pw)
    # 三件套见 _reset_password_effects,提交后收尾(审计 + 通知本人)见
    # _finish_password_reset。临时密码仍返回给管理员一次(R8 定死:当前
    # 没有其他通道交给用户,方案接受「能接管、做不到悄悄接管」—— 审计 +
    # 通知 + 强制改密在)。
    invalidated, project_invalidated, _open_ids = await _reset_password_effects(
        db, target)
    await db.commit()
    await _finish_password_reset(
        db, caller, target, invalidated=invalidated, open_ids=_open_ids,
        project_invalidated=project_invalidated)
    await db.commit()
    return {
        "user_id": target.id,
        "username": target.username,
        "new_password": new_pw,
    }


# ── DELETE /{user_id} ──────────────────────────────────────────────────
@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_user(
    user_id: int,
    caller: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    body: UserDeleteIn | None = None,
):
    """Delete ``user_id``(P2-2:资源处置三选一)。

    Authorization: admin only — a non-admin can never delete another account
    (403/4031).  Self-delete is separately refused below (409/code 4091),
    so effectively "admin deleting someone else".

    Constraints (both 409):
    * caller cannot delete themselves (code 4091).
    * cannot delete the last remaining admin (code 4092).
    * cannot delete someone who is the last admin of a normal project,
      archived projects included (``user_last_project_admin``): an
      archived project with no admin can never be restored or deleted.

    处置(权限方案 §4.3):``publicize`` 私有场景转公共库(默认,署名
    保留 owner_name 快照)/ ``transfer`` 转让给指定成员(数据集/方案
    随场景走,个人别名转共享,受让人收 resource_transferred 通知)/
    ``purge`` 一并删除。执行台账恒保留(outlive 用户:owner_id 置空 +
    owner_name 快照,展示「已注销」);case 目录按 owner 定位 runId
    当场清扫(case.json 含注入后明文凭证,不等 14 天周期)。
    """
    disposal = body.disposal if body is not None else "publicize"
    # 先锁目标用户行(NO KEY UPDATE:挡这一行上的写入与删除,不挡别人引用
    # 它的外键)。私有空间转移的加锁次序也从用户行起 —— 两边都先锁这一行,
    # 删除用户不会拿着转移前的空间 / 模板清单往下处置,转移也不会把空间
    # 交给一个正在消失的受让人。
    target = (await db.execute(
        select(User).where(User.id == user_id).with_for_update(key_share=True)
    )).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=code_detail(USER_NOT_FOUND, "用户不存在"),
        )

    if target.id == caller.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=code_detail(SELF_DELETE, "不能删除自己"),
        )

    # D32 系统用户保护:删除 __platform__ 会把平台令牌级联清零
    if getattr(target, "is_system", False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "system_user_protected",
                    "message": "系统用户(__platform__)受保护,不能删除"},
        )

    if not _can_manage(caller):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=code_detail(ADMIN_REQUIRED, "需要管理员权限"),
        )

    # 末位保护读表 D「平台角色 · 删除」(与降级、停用同一个条件):操作之后
    # 平台仍须有在职的用户管理者
    facts = _facts(target, valid_admins=await _count_admins(db),
                   viewer_id=caller.id)
    if not revoke_permits(PLATFORM_ROLE, DELETE, facts):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=code_detail(LAST_ADMIN, "不能删除最后一个管理员"),
        )

    # UPC §13:普通项目最后一个有效管理员离职前必须交接管理员权限
    # 或归档 —— DB 延迟约束触发器兜底,这里先给人话 409。
    # D15(清理;按方案建议 A 先行落地,未经裁定):删除路径的预检扩到
    # 归档项目 —— 归档项目失去最后一名管理员后没人能恢复、也没人能
    # 删除(两件事都要项目管理员),内容永久冻结。停用路径不扩:停用
    # 可逆(重新启用该账号,项目自动恢复可管理),见上方 is_active 分支。
    from ..services.project_space import projects_losing_last_admin

    _blocked_active, _blocked_archived = await projects_losing_last_admin(
        db, target.id)
    if _blocked_active or _blocked_archived:
        _blocked = _blocked_active + _blocked_archived
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "user_last_project_admin",
                    "message": "该用户是普通项目的最后一个管理员"
                               f"(项目 {_blocked}),删除前须先交接管理员权限"
                               + (";其中已归档的项目须先恢复再交接"
                                  "(该用户已停用时先重新启用),否则删除后"
                                  "它们将无法恢复或删除"
                                  if _blocked_archived else ""),
                    "projectIds": _blocked,
                    "archivedProjectIds": _blocked_archived},
        )

    # 受让人校验(transfer):在场且非目标本人
    transferee = None
    if disposal == "transfer":
        if body is None or body.transfer_to is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="disposal=transfer 需要 transfer_to",
            )
        transferee = (await db.execute(
            select(User).where(User.id == body.transfer_to)
        )).scalar_one_or_none()
        if transferee is None or transferee.id == target.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="transfer_to 用户不存在(或与被删用户相同)",
            )
        # S1-e:公共项目内容默认受让人 = 执行删除的 Admin(可改选);
        # 校验同款(在场、非目标本人)
        public_transferee = None
        pub_tid = (getattr(body, "public_transfer_to", None)
                   or caller.id)
        if pub_tid == caller.id:
            public_transferee = caller
        else:
            public_transferee = (await db.execute(
                select(User).where(User.id == pub_tid)
            )).scalar_one_or_none()
        if (public_transferee is None
                or public_transferee.id == target.id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="public_transfer_to 用户不存在(或与被删用户相同)",
            )

    from sqlalchemy import update as sa_update

    from ..models.board_card import BoardCard
    from ..models.composer_run_scheme import ComposerRunScheme
    from ..models.composer_scenario import ComposerScenario
    from ..models.execution import Execution
    from ..models.permission import UserStar
    from ..services import audit as audit_svc
    from ..services import scenario_store
    from ..services.notifications import create_notification
    from ..services.run_dispatcher import purge_case_dir

    caller_label = caller.display_name or caller.username

    # ── UPC M2(§13/§20):处置按**区**收敛 ─────────────────────────
    # 私有容器内容随人处置(迁移到受让人空间 / 公共项目 / 删除);普通
    # 项目资产**不迁移不删除**,只改 owner_id 审计/维护者列(AC-17:
    # 不误移动普通项目资产);公共内容走维护者位交接。复合 FK
    # (§20.2/§20.6)在本处置事务内显式延迟 —— 场景/套件/成员/方案
    # 一并挪动,提交时统一校验,拆分提交被整体拒绝。
    from sqlalchemy import text as sa_text

    await db.execute(sa_text(
        "SET CONSTRAINTS fk_suite_members_suite_zone, "
        "fk_suite_members_scenario_zone, "
        "fk_scheme_scenario_zone, fk_scheme_combo_zone DEFERRED"))
    from ..models.project import Project as _Proj

    priv_ids = list((await db.execute(
        select(_Proj.id).where(
            _Proj.kind == "private", _Proj.owner_id == user_id))).scalars())
    transfee_space_id = None
    if disposal == "transfer":
        from ..services.project_space import get_default_private_project

        _ts = await get_default_private_project(db, transferee.id)
        if _ts is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="transfer_to 用户没有默认私有空间,无法承接私有内容")
        transfee_space_id = _ts.id

    # ── suite 处置(权限域二期 P1,《Suite成员层、引用分享与浏览镜头-
    #    设计方案》§7.10;必须在场景处置之前)────────────────────────
    # publicize:先删该用户全部 suite(成员行随组合外键 CASCADE;SQLite
    #   不强制 FK,显式删成员行兜底),再置空场景属主 —— suite_members
    #   的组合外键 (scenario_id, owner_id) 在 owner 置 NULL 时失配,
    #   顺序不可倒;无主公共资源上也不该挂「可执行」的组语义。
    # transfer:suite/成员/场景三处 owner_id 同一事务改写 —— 组合外键
    #   DEFERRED 到提交时校验,「只转场景不转 suite」的拆分会被整体
    #   拒绝,处置不可拆分即由库层保证。
    # purge:suite 删除(成员行级联),场景照旧走 scenario_store.delete。
    from ..models.suite import Suite, SuiteMember

    # 引用处理不复存在(ADR-0003 #20:存量已转私有副本;
    # 引用失效/属主变更通知不再有数据源)

    # suite id 删前物化:publicize/purge 都会删掉本用户全部 suite,
    # 删后再查恒空 —— 下方「引用已删 suite 的模板兜底删」(§3.6 通用
    # 约束)需要这份清单。
    own_suite_ids = set((await db.execute(
        select(Suite.id).where(Suite.owner_id == user_id))).scalars())

    from ..services.zone import public_project_id as _ppid_suite

    _pub_pid_s = await _ppid_suite(db)
    if disposal == "publicize":
        # §13:私有空间套件删除(成员行随复合 FK CASCADE 收);
        # 公共套件随维护者退场一并删除(无主公共资源不挂组语义);
        # 普通项目套件是项目资产 —— 仅审计列接管,不删(AC-17)
        await db.execute(
            sa_delete(Suite).where(
                Suite.owner_id == user_id,
                Suite.project_id.in_(priv_ids + [_pub_pid_s])))
        await db.execute(
            sa_update(Suite).where(Suite.owner_id == user_id)
            .values(owner_id=caller.id))
    elif disposal == "transfer":
        # S1-e:公共项目套件默认转给执行 Admin;私有套件整体迁入
        # 受让人空间(成员行随迁,复合 FK 延迟到提交);普通项目套件
        # 只动审计列
        _moved = list((await db.execute(
            select(Suite.id).where(
                Suite.owner_id == user_id,
                Suite.project_id.in_(priv_ids)))).scalars())
        await db.execute(
            sa_update(Suite).where(
                Suite.owner_id == user_id,
                Suite.project_id == _pub_pid_s)
            .values(owner_id=public_transferee.id))
        if _moved:
            await db.execute(
                sa_update(Suite).where(Suite.id.in_(_moved))
                .values(owner_id=transferee.id,
                        project_id=transfee_space_id))
            await db.execute(
                sa_update(SuiteMember).where(SuiteMember.suite_id.in_(_moved))
                .values(project_id=transfee_space_id))
        await db.execute(
            sa_update(Suite).where(
                Suite.owner_id == user_id,
                Suite.project_id.not_in(priv_ids + [_pub_pid_s]))
            .values(owner_id=transferee.id))
    else:  # purge
        await db.execute(
            sa_delete(Suite).where(
                Suite.owner_id == user_id,
                Suite.project_id.in_(priv_ids + [_pub_pid_s])))
        await db.execute(
            sa_update(Suite).where(Suite.owner_id == user_id)
            .values(owner_id=caller.id))

    # ── 场景处置(三选一)─────────────────────────────────────────
    _blocked_scheme_uids: list[str] = []   # blocked 方案 UID(提交后撤销面)

    async def _sever_combo_bindings(sids: list[str]) -> None:
        """组合绑定解离(UPC M2 §20.2/§13):迁出私有空间的方案,其绑定
        组合留在随容器处置删除的旧私有区 —— 不解离则 fk_scheme_combo_
        zone 在提交时拒绝(跨区失配/组合已删),管理员删除用户直接 500。
        按 §20.3 状态机置 blocked(combo_missing)+ 行级修复事件,与
        处置同事务;不猜测替代组合(受让人空间的重建走资产恢复通道)。"""
        from ..models.scheme_repair import ACTION_DISPOSAL_BLOCKED, REASON_COMBO_MISSING
        from ..services import scheme_repair as _repair

        rows = (await db.execute(
            select(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id.in_(sids),
                ComposerRunScheme.account_combo_id.is_not(None))
        )).scalars().all()
        for _s in rows:
            await _repair.mark_blocked(
                db, _s, reason=REASON_COMBO_MISSING,
                # §20.3 状态机边名与常量同源(处置动作码漂移收口)
                action=ACTION_DISPOSAL_BLOCKED,
                request_id=f"user-disposal:{target.id}",
                actor_id=caller.id, actor_name=caller_label,
                note=f"user disposal {disposal}: 私有区组合随容器处置,"
                     "绑定解离待修复")
            _blocked_scheme_uids.append(str(_s.scheme_uid))

    scenario_ids = list((await db.execute(
        select(ComposerScenario.scenario_id)
        .where(ComposerScenario.owner_id == user_id)
    )).scalars())

    from ..services.zone import public_project_id as _ppid_scen

    _pub_pid_c = await _ppid_scen(db)
    # §13 分区:私有空间场景(随人处置)/ 公共(维护者位交接)/
    # 普通项目(项目资产,只动审计列 —— FK SET NULL 语义)
    _priv_sids = list((await db.execute(
        select(ComposerScenario.scenario_id).where(
            ComposerScenario.owner_id == user_id,
            ComposerScenario.project_id.in_(priv_ids)))).scalars())
    _pub_sids = list((await db.execute(
        select(ComposerScenario.scenario_id).where(
            ComposerScenario.owner_id == user_id,
            ComposerScenario.project_id == _pub_pid_c))).scalars())
    _normal_sids = [s_ for s_ in scenario_ids
                    if s_ not in set(_priv_sids) | set(_pub_sids)]
    # S1.7 purge 拦截闸(D8):被**平台模板**引用的场景不能随 purge 删除
    # —— 列出受影响模板,先转移/下架模板再删。S1.3 起平台模板只引用
    # 公共项目场景,此闸主要拦迁移前遗留与平台模板引用公共副本的形态。
    if disposal == "purge" and _priv_sids:
        from ..models.integration_task import IntegrationTask as _IT

        _refs = (await db.execute(select(_IT).where(
            _IT.removed_at.is_(None),
            _IT.is_platform_template.is_(True),
            _IT.scenario_id.in_(scenario_ids)))
        ).scalars().all()
        if _refs:
            # rollback 会过期 ORM 实例(属性访问触发懒加载)→ 先物化
            refs_payload = [{"id": t.id, "name": t.name,
                             "scenarioId": t.scenario_id} for t in _refs]
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "platform_template_references",
                        "message": "部分场景被平台模板引用,"
                                   "先转移或删除这些模板再 purge",
                        "templates": refs_payload})

    if disposal == "publicize":
        if _priv_sids:
            # §13:私有场景迁入公共项目(owner_id 置空,署名保留
            # owner_name 快照);方案行随迁(复合 FK 延迟到提交)。
            # 迁移前先解离组合绑定:绑定组合留旧私有区,不解离则
            # fk_scheme_combo_zone 提交即拒(H2 处置收口)
            await _sever_combo_bindings(_priv_sids)
            await db.execute(
                sa_update(ComposerScenario)
                .where(ComposerScenario.scenario_id.in_(_priv_sids))
                .values(owner_id=None, project_id=_pub_pid_c))
            await db.execute(
                sa_update(ComposerRunScheme)
                .where(ComposerRunScheme.scenario_id.in_(_priv_sids))
                .values(project_id=_pub_pid_c))
        if _pub_sids:
            await db.execute(
                sa_update(ComposerScenario)
                .where(ComposerScenario.scenario_id.in_(_pub_sids))
                .values(owner_id=None))
    elif disposal == "transfer":
        # S1-e:公共内容(维护者位)默认转给执行删除的 Admin
        # (public_transfer_to 可改选);私有内容整体迁入受让人空间
        # (方案随迁);普通项目内容只动审计列(AC-17)
        pub_label = (public_transferee.display_name
                     or public_transferee.username)
        transferee_label = transferee.display_name or transferee.username
        if _priv_sids:
            # 同 publicize:迁移前解离组合绑定(组合随旧私有区删除,
            # 不解离则 fk_scheme_combo_zone 提交即拒)
            await _sever_combo_bindings(_priv_sids)
            await db.execute(
                sa_update(ComposerScenario)
                .where(ComposerScenario.scenario_id.in_(_priv_sids))
                .values(owner_id=transferee.id, owner_name=transferee_label,
                        project_id=transfee_space_id))
            await db.execute(
                sa_update(ComposerRunScheme)
                .where(ComposerRunScheme.scenario_id.in_(_priv_sids))
                .values(project_id=transfee_space_id))
        if _pub_sids:
            await db.execute(
                sa_update(ComposerScenario)
                .where(ComposerScenario.scenario_id.in_(_pub_sids))
                .values(owner_id=public_transferee.id,
                        owner_name=pub_label))
        if _normal_sids:
            await db.execute(
                sa_update(ComposerScenario)
                .where(ComposerScenario.scenario_id.in_(_normal_sids))
                .values(owner_id=transferee.id,
                        owner_name=transferee_label))
    else:  # purge:私有场景删除(方案/数据集随 store 收);公共/普通
        # 项目内容不删 —— 用户删除时 owner_id 经 FK SET NULL 归档审计。
        # commit=False(评审 P1-3):删除并入处置事务,中途失败整体回滚,
        # 不留「资源已删、用户仍在」的半程状态
        for sid in _priv_sids:
            await scenario_store.delete(db, sid, commit=False)

    # ── 报告定义处置(S1.6 + UPC §13 分区)────────────────────────
    from ..models.report_definition import ReportDefinitionRow

    if disposal == "transfer":
        await db.execute(
            sa_update(ReportDefinitionRow).where(
                ReportDefinitionRow.owner_id == user_id,
                ReportDefinitionRow.project_id == _pub_pid_c)
            .values(owner_id=public_transferee.id))
        # 私有报告定义迁入受让人空间;普通项目报告定义只动审计列
        await db.execute(
            sa_update(ReportDefinitionRow).where(
                ReportDefinitionRow.owner_id == user_id,
                ReportDefinitionRow.project_id.in_(priv_ids))
            .values(owner_id=transferee.id,
                    project_id=transfee_space_id))
        await db.execute(
            sa_update(ReportDefinitionRow).where(
                ReportDefinitionRow.owner_id == user_id)
            .values(owner_id=transferee.id))
    else:
        # publicize:私有迁入公共项目(§13 表);purge:私有删除;
        # 公共/普通项目行只置空维护者(编辑面冻结,维护者位待接管)
        if disposal == "publicize":
            await db.execute(
                sa_update(ReportDefinitionRow).where(
                    ReportDefinitionRow.owner_id == user_id,
                    ReportDefinitionRow.project_id.in_(priv_ids))
                .values(owner_id=None, project_id=_pub_pid_c))
        else:
            from sqlalchemy import delete as _rd_del

            await db.execute(_rd_del(ReportDefinitionRow).where(
                ReportDefinitionRow.owner_id == user_id,
                ReportDefinitionRow.project_id.in_(priv_ids)))
        await db.execute(
            sa_update(ReportDefinitionRow).where(
                ReportDefinitionRow.owner_id == user_id)
            .values(owner_id=None))

    # ── 访问令牌 + 集成任务处置(webhook v4 §3.6)──────────────────
    # 修现存外键缺陷:此前 delete_user 对 integration_tasks 零处理,
    # owner_id/holder_id 外键无 ON DELETE —— 删除任何拥有模板或实例的
    # 用户都会违反外键而失败。处置沿用三选一,受让人沿用同一 transferee。
    from ..models.access_token import AccessToken
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..models.permission import AuditLog
    from ..services.webhook_outbox import fail_pending_of_token

    # 令牌处置(0075 问责主体):个人令牌 + 本人持有的项目令牌
    # (principal_id = 本人)一并处置 —— principal FK NO ACTION,不先
    # 处置则删用户整笔拒绝;pending 投递显式置 failed(token_deleted),
    # executions.token_id 等引用 SET NULL,追溯靠快照。处置审计同事务
    # strict(db.add,flush 失败随整笔删除回滚,不留假事实)

    user_tokens = (await db.execute(select(AccessToken).where(
        AccessToken.principal_id == user_id))).scalars().all()
    for tok in user_tokens:
        await fail_pending_of_token(db, tok.id, "token_deleted")
    await db.execute(
        sa_delete(AccessToken).where(AccessToken.principal_id == user_id))
    if user_tokens:
        db.add(AuditLog(
            actor_id=caller.id,
            actor_name=caller.display_name or caller.username,
            action="token.dispose", resource_type="user",
            resource_id=str(user_id),
            detail={"reason": "user_deleted", "count": len(user_tokens),
                    "tokens": [{"id": t.id, "name": t.name, "kind": t.kind}
                               for t in user_tokens]}))

    own_tpls = (await db.execute(select(IntegrationTask).where(
        IntegrationTask.removed_at.is_(None),
        IntegrationTask.owner_id == user_id))).scalars().all()
    disposed_tasks: list[tuple[IntegrationTask, str]] = []

    from ..services import maintenance_transfer as _mt
    from ..services.zone import public_project_id as _ppid2

    _pub_pid = await _ppid2(db)
    for tpl in own_tpls:
        if disposal == "transfer":
            # S1-e:公共项目模板默认转给执行 Admin(维护者位),连带
            # 走共用服务(令牌解绑 + 原属主自有实例删除);私有模板
            # 转给 transfer_to(同款连带,处置口径不变)
            _to = (public_transferee if tpl.project_id == _pub_pid
                   else transferee)
            tpl.owner_id = _to.id
            # UPC §13:私有模板整体迁入受让人空间(普通项目模板是项目
            # 资产,只动审计位)
            if tpl.project_id in priv_ids:
                tpl.project_id = transfee_space_id
            tpl.token_id = None
            await db.execute(sa_delete(IntegrationSubscription).where(
                IntegrationSubscription.template_id == tpl.id,
                IntegrationSubscription.holder_id == user_id))
            disposed_tasks.append((tpl, "transfer"))
        elif disposal == "publicize":
            # UPC §13:普通项目模板是项目资产,不删 —— 审计位接管
            # (AC-17 不误删普通项目资产);私有/公共模板连同全部实例
            # 删除,通知受影响订阅者
            if (tpl.project_id not in priv_ids
                    and tpl.project_id != _pub_pid):
                tpl.owner_id = caller.id
                tpl.token_id = None
                await db.execute(sa_delete(IntegrationSubscription).where(
                    IntegrationSubscription.template_id == tpl.id,
                    IntegrationSubscription.holder_id == user_id))
                disposed_tasks.append((tpl, "transfer"))
                continue
            holders = (await db.execute(
                select(IntegrationSubscription.holder_id).where(
                    IntegrationSubscription.template_id == tpl.id,
                    IntegrationSubscription.holder_id != user_id))).scalars().all()
            for uid in holders:
                try:
                    # commit=False(评审三轮 R3-1):处置内通知并入最终
                    # 事务 —— 修前即时提交会把此前的场景迁移/模板删除
                    # 提前落库,处置失败时留「用户仍在、资源已部分处置」
                    await create_notification(
                        db, user_id=uid, type_="integration",
                        title=f"集成任务「{tpl.name}」已删除",
                        body="任务属主账号已注销,模板随之删除;"
                             "卡片会显示「已移除」,可自行删卡",
                        commit=False)
                except Exception as e:  # noqa: BLE001
                    logger.warning("users: 注销公示通知失败,处置面继续:{}", e)
                    # 公示是增强,不阻断处置(与 reset_password 通知同
                    # 语义)。**不得 rollback()**:此处回滚会把此前已
                    # 完成的处置写入(transfer/删除/更属主)整批吞掉,
                    # 循环继续 + 末尾照常 commit = 半处置状态落库。
                    # 通知失败按非 DB 错误吞掉继续;若确为 DB 级错误,
                    # 事务已中止,后续语句自然失败 → 整端点 500、零提交
                    # (连贯 fail-closed,无半处置残留)。
            await db.execute(sa_delete(IntegrationSubscription).where(
                IntegrationSubscription.template_id == tpl.id))
            # 模板行本身也删(方案 §3.6:漏删会
            # 被下方 owner_id 统一更新挂到 __platform__ 名下,留下
            # 属主为系统用户的僵尸模板)
            await db.delete(tpl)
            disposed_tasks.append((tpl, "publicize"))
        else:  # purge
            # UPC §13:普通项目模板接管不删;私有/公共模板连同实例删
            # 除(purge 删除私有场景;scenario_id 无外键,保留只会留
            # 下僵尸任务)
            if (tpl.project_id not in priv_ids
                    and tpl.project_id != _pub_pid):
                tpl.owner_id = caller.id
                tpl.token_id = None
                await db.execute(sa_delete(IntegrationSubscription).where(
                    IntegrationSubscription.template_id == tpl.id,
                    IntegrationSubscription.holder_id == user_id))
                disposed_tasks.append((tpl, "transfer"))
                continue
            await db.execute(sa_delete(IntegrationSubscription).where(
                IntegrationSubscription.template_id == tpl.id))
            await db.delete(tpl)
            disposed_tasks.append((tpl, "purge"))

    # 软删模板**直接删除** —— 不兜底挂到 __platform__
    #(挂靠行会污染平台模板的属主判定;平台模板改 is_platform_template
    # 显式标记,0040 已迁移存量)。连带其订阅行(卡片本就「已移除」)。
    await db.execute(sa_delete(IntegrationSubscription).where(
        IntegrationSubscription.template_id.in_(select(IntegrationTask.id).where(
            IntegrationTask.owner_id == user_id,
            IntegrationTask.removed_at.is_not(None)))))
    await db.execute(sa_delete(IntegrationTask).where(
        IntegrationTask.owner_id == user_id,
        IntegrationTask.removed_at.is_not(None)))
    # 剩余**活**模板及其实例的 owner_id 跟随新属主(transfer → 受让人
    # /公共分流入循环内;publicize/purge 的活模板已在处置循环删净,
    # 此处仅为外键兜底),否则删除用户行违反 owner_id 外键。
    new_owner_id = (transferee.id if disposal == "transfer" else None)
    if new_owner_id is not None:
        await db.execute(sa_update(IntegrationTask).where(
            IntegrationTask.owner_id == user_id,
        ).values(owner_id=new_owner_id))

    # 该用户持有的订阅行:三种处置一律删除
    await db.execute(sa_delete(IntegrationSubscription).where(
        IntegrationSubscription.holder_id == user_id))

    # 通用约束:凡是会删除场景或 suite 的处置,同时删除引用它们的模板
    # (publicize 场景转公共不删;suite 删除发生在 publicize/purge 两处置,
    # 引用已删 suite 的模板 —— 含其他用户保留的模板 —— 一并兜底删)
    if disposal != "transfer":
        removed_scen = set(scenario_ids) if disposal == "purge" else set()
        removed_suites = own_suite_ids
        cond = None
        from sqlalchemy import or_ as _or
        if removed_scen:
            cond = IntegrationTask.scenario_id.in_(removed_scen)
        if removed_suites:
            suite_cond = IntegrationTask.suite_id.in_(removed_suites)
            cond = _or(cond, suite_cond) if cond is not None else suite_cond
        if cond is not None:
            # publicize 上面已删全部本用户模板;suite/场景引用的模板兜底删
            dangling = (await db.execute(select(IntegrationTask).where(
                IntegrationTask.removed_at.is_(None),
                cond))).scalars().all()
            for tpl in dangling:
                await db.execute(sa_delete(IntegrationSubscription).where(
                    IntegrationSubscription.template_id == tpl.id))
                await db.delete(tpl)

    for tpl, how in disposed_tasks:
        # commit=False(评审 P1-3):处置中的审计与业务写入同一最终事务
        # —— 中途失败随处置整体回滚,不留「已提交审计但用户仍在」
        await audit_svc.record(
            db, actor_id=caller.id, actor_name=caller_label,
            action="integration.task.dispose",
            resource_type="integration", resource_id=str(tpl.id),
            resource_name=tpl.name,
            detail={"disposal": how,
                    "new_owner": (transferee.id if how == "transfer"
                                  and disposal == "transfer" else None),
                    },
            commit=False)

    # 受让人通知(§3.6):并入 resource_transferred —— 场景或集成任务
    # 任一非空即发;正文逐个列出任务及当前状态
    transfer_tasks = [(t, h) for t, h in disposed_tasks if h == "transfer"]
    transfer_notify_detail: list[str] = []
    for tpl, _ in transfer_tasks:
        transfer_notify_detail.append(f"「{tpl.name}」需启动以建立实例")

    # ── 台账/线索板 SET NULL(显式:SQLite 方言 FK 不强制)─────────
    user_execs = list((await db.execute(
        select(Execution).where(Execution.owner_id == user_id)
    )).scalars())
    await db.execute(
        sa_update(Execution).where(Execution.owner_id == user_id)
        .values(owner_id=None))
    await db.execute(
        sa_update(BoardCard).where(BoardCard.author_id == user_id)
        .values(author_id=None))
    # H1:环境行的 owner_id(建环境者,审计位)FK NO ACTION 且无级联 ——
    # 处置清单漏了这张表,建过环境的用户(技术运营以上)删用户行撞外键、
    # 整笔处置回滚。环境是平台共享字典行:行保留,只置空属主位。
    from ..models.environment import Environment
    await db.execute(
        sa_update(Environment).where(Environment.owner_id == user_id)
        .values(owner_id=None))
    await db.execute(
        sa_delete(UserStar).where(UserStar.user_id == user_id))

    # ── P1a 最小显式级联(NO ACTION 两表;个人别名随 S6 退役)──
    await db.execute(
        sa_delete(AuthAccount).where(AuthAccount.owner_id == user_id))
    await db.execute(
        sa_delete(ConstantEntry).where(ConstantEntry.owner_id == user_id))
    # v2.10 §5:个人执行配置 = 主体资源( principal_id NO ACTION,
    # 与旧凭证行同口径)—— 用户删除显式收口。
    # Q04(2026-12-22):被运行方案固定的个人配置随主体删除 —— 存活场景
    # (publicize / transfer 迁走的、公共的、普通项目的)上的固定先解离
    # (NULL = 不固定 + revision + 1),否则 fk_scheme_exec_config NO ACTION
    # 拒绝、整笔处置回滚(与上面组合绑定解离同位;配置本身不复存在,没有
    # 「待修复」可置,处置后跟场景所属项目的默认行)
    from ..models.exec_config import ExecConfig
    from ..services.exec_config import release_scheme_pins
    _released_pins = await release_scheme_pins(db, principal_id=user_id)
    await db.execute(sa_delete(ExecConfig).where(
        ExecConfig.principal_id == user_id))
    # 评审三轮 R3-3:普通项目的晋升申请行(applicant_id NO ACTION,不随
    # 私有容器处置 —— 项目是别人的)按申请人显式收口,覆盖全部状态
    from ..models.project_promotion import ProjectPromotion
    await db.execute(sa_delete(ProjectPromotion).where(
        ProjectPromotion.applicant_id == user_id))

    # UPC §13 用户处置:私有容器随账号一并处置(M1 期为空容器;对象
    # 资源迁入 project_id 后升级为依赖处置计划)。owner_id 无 ON DELETE
    # —— 不处置则删用户行被 FK 拒绝,顺序不可倒。
    from ..services.project_space import dispose_private_containers

    await dispose_private_containers(db, user_id)

    await db.delete(target)
    await db.commit()

    # case 目录立即清扫:按 owner 的执行定位 runId 当场清(case.json
    # 含注入后明文凭证,不等 14 天保留周期 —— 权限方案 §4.3)。
    # P1-1(评审 2026-12-31):purge 是不可回滚的文件系统副作用,必须
    # 在处置事务 **commit 之后**执行 —— 放在 commit 前时,事务中途失败
    # (FK 拒绝/处置管线抛错)整笔回滚、用户与执行行仍在,而含明文凭证
    # 的 case 目录已被物理删除;与单条删除 execution_store.delete_execution
    # 的「先 commit 再 purge」同一顺序。runId 在事务内物化(user_execs
    # 在 SET NULL 前装载),commit 后只读 config_json 快照。
    for ex in user_execs:
        run_id = (ex.config_json or {}).get("runId")
        if run_id:
            purge_case_dir(str(run_id))
    if _blocked_scheme_uids:
        # UPC 3B 取消位接线:处置置 blocked 的方案,引用它们的存量订阅
        # 暂停 scheme_blocked 并对名下非终态执行置取消位(撤销来源)
        from ..core import db as _dbm
        from ..services.integration_dispatch import pause_scheme_blocked_subscriptions
        await pause_scheme_blocked_subscriptions(
            _dbm.SessionLocal, _blocked_scheme_uids)

    # 处置后动作:转让通知 + 审计(特权写,权限方案 §6)
    # §3.6:场景**或集成任务**任一非空即发;任务逐个列出当前状态
    if disposal == "transfer" and (scenario_ids or transfer_notify_detail):
        parts = []
        if scenario_ids:
            parts.append(f"{len(scenario_ids)} 个场景")
        if transfer_notify_detail:
            parts.append(f"{len(transfer_notify_detail)} 个集成任务"
                         + (";" + ";".join(transfer_notify_detail)
                            if transfer_notify_detail else ""))
        await create_notification(
            db,
            user_id=transferee.id,
            type_="resource_transferred",
            title="、".join(parts) + "已转让给你",
            body=f"管理员将 {target.display_name or target.username} 的 "
                 + "、".join(parts)
                 + ("转让给你,请查收。"
                    + ("集成任务在集成中心接管。" if transfer_notify_detail
                       else "")),
            commit=False,
        )
    await audit_svc.record(
        db,
        actor_id=caller.id, actor_name=caller_label,
        action="user.delete",
        resource_type="user", resource_id=str(user_id),
        resource_name=target.display_name or target.username,
        detail={
            "username": target.username,
            "disposal": disposal,
            "transfer_to": transferee.id if transferee else None,
            "transfer_to_name": (
                transferee.display_name or transferee.username
            ) if transferee else None,
            "scenarios": len(scenario_ids),
            # Q04:解离过的方案固定数(没有解离就不带这个键)
            **({"released_scheme_pins": _released_pins}
               if _released_pins else {}),
        },
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)