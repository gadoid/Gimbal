"""主体(授权体系实现方案 §3.2):「谁在做事」的最小事实。

平台角色不在主体上直接比较,只经表 A(``routers/_ownership.CAPABILITIES``)
与表 C 里登记了平台能力的格子读取。``kind`` / ``token_id`` /
``scope_project_id`` 由现有 ``Principal`` 映射:没有令牌即 ``user``,有
令牌按个人令牌与项目令牌分两种;同一个用户的两枚令牌靠 ``token_id``
区分。令牌身份不进表 C,它以行事实的形式进入行级授权条件(§3.6)。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

USER = "user"
TOKEN_PERSONAL = "token_personal"
TOKEN_PROJECT = "token_project"
SYSTEM = "system"
KINDS: tuple[str, ...] = (USER, TOKEN_PERSONAL, TOKEN_PROJECT, SYSTEM)

HUMAN = "human"
ACCOUNT_TYPES: tuple[str, ...] = (HUMAN, SYSTEM)


@dataclass(frozen=True)
class Subject:
    id: int                                  # 操作者;令牌主体时是其属主或负责人
    platform_role: str                       # user | admin | super_admin
    kind: str = USER                         # user | token_personal | token_project | system
    token_id: int | None = None              # 令牌身份;None 即人
    scope_project_id: int | None = None      # 项目令牌的区锁
    account_type: str = HUMAN                # human | system(服务账号类型只预留枚举值)

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown subject kind: {self.kind!r}")
        if self.account_type not in ACCOUNT_TYPES:
            raise ValueError(f"unknown account type: {self.account_type!r}")


def subject_of(principal: Any) -> Subject:
    """从 ``User`` 或 ``services.access_token.Principal`` 映射主体。

    认 ``identity_mode`` 属性区分两者。平台角色的合法值由表 A 把关
    (未登记的角色在任何能力判定里都不命中),这里不另写一份角色表。
    """
    from ..routers._ownership import ROLES

    if hasattr(principal, "identity_mode"):          # Principal
        user = principal.user
        token = principal.token
    else:                                            # User
        user, token = principal, None
    if token is None:
        kind, token_id, scope = USER, None, None
    else:
        from ..services.access_token import PERSONAL_KIND, PROJECT_KIND

        token_id = token.id
        if token.kind == PROJECT_KIND:
            kind, scope = TOKEN_PROJECT, token.project_id
        elif token.kind == PERSONAL_KIND:
            kind, scope = TOKEN_PERSONAL, None
        else:
            raise ValueError(f"unknown token kind: {token.kind!r}")
    role = user.role
    if role not in ROLES:
        raise ValueError(f"unknown platform role: {role!r}(表 A 未登记)")
    return Subject(
        id=user.id, platform_role=role, kind=kind, token_id=token_id,
        scope_project_id=scope,
        account_type=SYSTEM if getattr(user, "is_system", False) else HUMAN)
