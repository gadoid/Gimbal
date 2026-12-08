"""User-management Pydantic schemas (request/response DTOs)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# 字段约束与 RegisterIn 同源(auth.py 是唯一权威)。
from .auth import DisplayNameField, PasswordField, UsernameField
from .page import PageOut


# 三级单角色:user | admin | super_admin;
# 原 member→admin、原 admin→super_admin,权限边界不变。
Role = Literal["user", "admin", "super_admin"]


class UserCreateIn(BaseModel):
    """Payload for POST /users(admin 开号,M2.5 收紧:任何登录用户都能
    自行开号的 spec-1 遗留已闭合 —— 用户管理页是唯一开号入口)。"""

    username: str = UsernameField
    password: str = PasswordField
    display_name: str = DisplayNameField
    role: Role = "user"


class UserDeleteIn(BaseModel):
    """DELETE /users/{id} 处置入参(P2-2 三选一,默认转公共库)。

    * ``publicize``:私有场景转公共库(署名保留原作者字符串快照);
    * ``transfer``:场景转让给 ``transfer_to`` 指定成员(数据集/方案
      随场景走;个人别名一并转共享);
    * ``purge``:场景一并删除(前端明示二次确认)。
    """

    disposal: Literal["publicize", "transfer", "purge"] = "publicize"
    transfer_to: int | None = None
    # S1-e 删用户联动:**公共项目内容**的默认受让人 = 执行删除的
    # Admin(处置对话框可改选;私有区内容仍走 transfer_to)
    public_transfer_to: int | None = None


class UserPatchIn(BaseModel):
    """Payload for PATCH /users/{user_id}.  All fields optional.

    ``role``(M2.5)取代 is_admin 成为人事权威字段;末位 admin 保护
    按角色判定(不可降级最后一个 admin)。"""

    display_name: str | None = Field(default=None, max_length=128)
    role: Role | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


# UserOut 曾是 UserPublic 的逐字段拷贝("独立演化"从未发生,只留下双份漂移
# 风险)— 基础字段收敛为同一 schema;用户管理面在自己这边加行能力位(授权体系
# 切片 2d,方案 §4.6「平台用户」):只在 /users 的列表与单行回包上下发,
# /auth/me 的形状不变。位与 grantableRoles / blockedReason 读表 D 的平台角色
# 规则(app/authz/grants.py),与两个写端点同一次判定。
from .auth import UserPublic  # noqa: E402


class UserCapabilities(BaseModel):
    """平台用户行的能力位(缺位一律只读:旧后端 / /auth/me 不带)。

    * ``editProfile`` / ``resetPassword``:持 ``users.manage`` 对任何一行,或本人
      对自己那一行(自助);
    * ``setRole``:持 ``users.manage``,且这一行还有别的角色可落(末位在职超管
      只能保持「超级管理员」);可选的角色另见 ``grantableRoles``;
    * ``deactivate`` / ``activate``:持 ``users.manage``、不是本人;停用另须操作
      之后平台仍有在职的用户管理者。已是目标状态时为假(停用只对在职的行,
      启用只对已停用的行);
    * ``delete``:持 ``users.manage``、不是本人,且操作之后平台仍有在职的用户
      管理者。

    资源约束不进位:该用户是某些普通项目的最后一个有效项目管理员时,停用与
    删除由端点回 409 ``user_last_project_admin``。
    """

    editProfile: bool
    setRole: bool
    deactivate: bool
    activate: bool
    delete: bool
    resetPassword: bool


class UserOut(UserPublic):
    """用户管理面的一行。"""

    capabilities: UserCapabilities | None = None
    # 这次能落的角色(末位在职超管只剩现角色;管不了用户的请求者为空)
    grantableRoles: list[Role] | None = None
    # 撤销资格不成立时的人话(与请求者无关或能做时为空)
    blockedReason: str | None = None

class UserListOut(PageOut[UserOut]):
    """Page 信封(§6.3):用户列表分页(接口收紧已随 M2.5 落地)。"""
