"""表 D:授予规则(授权体系实现方案 §3.7)。

回答的是「谁能把什么授给谁」。表 C 回答的是主体在项目里有没有资格做某一
类事;到了「授予」这一步还有第二层 —— 同样持 ``member.manage`` 的项目管理员,
面对不同的目标行,能授的角色与能做的撤销并不相同:末位有效管理员不能被降级、
移除,也不能自己退出。这一层按目标行的事实登记在这里,同时回答两件事:后端
「这次授予放不放行」,前端「这个目标能改成哪些角色、能不能移除」。

**授予资格与撤销资格分开登记**。「在职、非系统」只是新增成员的门槛
(``target_employed``);改角色与移除不要求目标在职,只看操作之后项目是否仍有
有效管理员(``valid_admin_remains``)。后果:停用的账号加不进项目,但已经在
项目里的停用账号可以被移除、改角色;把停用账号升为管理员不增加有效管理员数。

「零有效管理员」是异常态,不在这里处理:停用、删除、移除、降级四条路都有末位
保护(应用层预检 + 提交期延迟触发器 ``trg_project_member_admin_invariant``,双
保险),正常到不了。

**改一格就是一次产品决定**:先改方案 §3.7 的表并评审,再同步这里与
``tests/authz_expected.yaml`` 的 ``table_d`` 段,两边对拍不一致即红。

登记范围:项目角色四种动作(切片 2a);项目令牌负责人、公共行维护者各一行
(切片 2b)—— 这两种不授角色,只授「某个位置」,表里登记的是**目标须满足的
条件**(签发 / 换绑时指定的负责人须是现任项目管理员;公共行的受让人须在职、
非系统、非现任维护者),由各自的端点读(:func:`maintainer_assignable`);
平台角色三种动作(切片 2d:改角色 / 停用 / 删除),由用户管理的两个写端点读
(:func:`user_actions` 同时给出用户列表每行的能力位)—— 一行登记就得有读它
的端点和一致性用例,先登记后消费等于写一份没人对的声明。开号(新增)没有
登记行:新建的账号不可能是系统账号,能开成哪些角色由请求体的白名单把守
(守卫对拍 :data:`PLATFORM_ROLES`)。

端点与能力位同源:成员三个写端点、自助退出端点在锁内判的,与成员列表每行
下发的 ``capabilities`` / ``grantableRoles`` / ``blockedReason``,是这里同一组
函数的两次调用 —— 位为真端点必放行,位为假端点必拒绝。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from ..models.project import ProjectMember
from ..routers._ownership import (
    CAPABILITIES,
    is_row_owner_id,
    roles_with,
)
from ..routers._ownership import (
    ROLES as PLATFORM_ROLES,
)
from .behaviors import TABLE_C

#: 授予物:项目角色 / 平台角色 / 项目令牌的负责人(问责主体)/ 公共行的维护者
PROJECT_ROLE = "project_role"
PLATFORM_ROLE = "platform_role"
TOKEN_HOLDER = "token_holder"
PUBLIC_MAINTAINER = "public_maintainer"

#: 平台的三种角色,权威顺序同表 A(低 → 高);单源是 ``_ownership.ROLES``

#: 项目的三种角色,按权威顺序(下拉、快照与可授角色都按它排);单源是
#: ``ProjectMember`` 的三个常量
ROLES: tuple[str, ...] = (
    ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER, ProjectMember.ROLE_USER)

#: 动作:新增成员(含批准加入申请、可直接加入)/ 改角色 / 移除 / 自助退出 /
#: 停用 / 删除(平台用户的两个撤销动作);指定(签发或发起换绑时指定负责人、
#: 转移公共行的维护者)
ADD, CHANGE, REMOVE, LEAVE, ASSIGN = "add", "change", "remove", "leave", "assign"
DEACTIVATE, DELETE = "deactivate", "delete"

#: 哪些角色持有「用户管理者」资格(表 A 的 users.manage:超管)
MANAGE_USERS = "users.manage"


@dataclass(frozen=True)
class MemberFacts:
    """求值用的事实:目标行的角色、目标是否在职(在职 ∧ 非系统)、容器当前
    有效管理员数(**含目标自己**;项目角色数的是项目的有效项目管理员,平台
    角色数的是全平台在职的用户管理者)。``valid_admins`` 缺省 0 —— 不给这个
    事实的调用方(新增成员)用不到它,万一用到也落在「末位」的保守一侧。

    ``own_row``(这一行是不是请求者本人)与 ``system``(目标是不是系统账号)
    只有平台规则读;没给是 ``None``,按不成立算(默认拒绝)。"""

    role: str
    employed: bool
    valid_admins: int = 0
    own_row: bool | None = None
    system: bool | None = None


def employed(user: Any) -> bool:
    """授予资格的行事实:在职 ∧ 非系统(与 ``count_valid_admins`` 的 SQL
    条件、触发器 ``project_member_admin_invariant`` 同口径)。"""
    return user is not None and bool(user.is_active) and not user.is_system


def is_valid_admin(facts: MemberFacts) -> bool:
    """这一行算不算有效管理员。"""
    return facts.role == ProjectMember.ROLE_ADMIN and facts.employed


@dataclass(frozen=True)
class TargetFacts:
    """授予目标的事实(不授角色、只授「某个位置」的两种授予物用):目标是否
    在职(在职 ∧ 非系统)、是否现任(现任负责人 / 现任维护者)、是否现任项目
    管理员。调用方只给它查得到的那几项;没给的是 ``None``,条件按不成立算
    (默认拒绝)—— 目标侧的条件只认确凿的 True / False。"""

    employed: bool | None = None
    current: bool | None = None
    project_admin: bool | None = None


# ── 条件:授予资格 / 撤销资格 ──────────────────────────────────────────

def _target_employed(facts: Any) -> bool:
    return facts.employed is True


def _remains(facts: MemberFacts, is_valid: Any) -> bool:
    """拿掉目标这一行之后还剩几名 = 现有数减去目标自己(他得是有效的才减);
    剩下的为零即末位。已停用的管理员行被降级或删除不减员,不得误拦。"""
    return not (is_valid(facts) and facts.valid_admins <= 1)


def _valid_admin_remains(facts: MemberFacts) -> bool:
    """操作之后项目仍有有效项目管理员。"""
    return _remains(facts, is_valid_admin)


def is_valid_manager(facts: MemberFacts) -> bool:
    """这一行算不算有效的用户管理者:持 ``users.manage`` 的角色 ∧ 在职。"""
    return facts.role in roles_with(MANAGE_USERS) and facts.employed is True


def _valid_manager_remains(facts: MemberFacts) -> bool:
    """操作之后平台仍有在职的用户管理者。降级、停用、删除三条路共用 ——
    平台降到零在职超管,此后无人能恢复(停用可逆的那条路也一并封死)。
    只有应用层这一道,没有数据库触发器(方案 §4.7 登记的已知差异)。"""
    return _remains(facts, is_valid_manager)


def _target_not_system(facts: MemberFacts) -> bool:
    return facts.system is False


def _target_not_self(facts: MemberFacts) -> bool:
    return facts.own_row is False


def _target_not_current(facts: TargetFacts) -> bool:
    return facts.current is False


def maintainer_assignable(transferee: Any, row: Any) -> bool:
    """这位能不能被指定为公共行的维护者:表 D「公共行维护者 · 指定」的授予
    资格(在职、非系统、非现任)。场景、场景集、报告定义、集成模板四条转移
    端点都从这里判 —— 同一条规则只写这一遍。受让人不存在时各项事实都不
    成立(默认拒绝)。"""
    return grant_permits(PUBLIC_MAINTAINER, ASSIGN, TargetFacts(
        employed=employed(transferee),
        current=transferee is not None
        and is_row_owner_id(transferee.id, row)))


def _target_project_admin(facts: TargetFacts) -> bool:
    return facts.project_admin is True


#: 条件名 → 求值。登记里只能引用这里的名字(导入时校验)
# target_employed 两种授予物共用:看事实上的 employed(MemberFacts 与
# TargetFacts 都有)
QUALIFICATIONS: dict[str, Any] = {
    "target_employed": _target_employed,
    "valid_admin_remains": _valid_admin_remains,
    "valid_manager_remains": _valid_manager_remains,
    "target_not_system": _target_not_system,
    "target_not_self": _target_not_self,
    "target_not_current": _target_not_current,
    "target_project_admin": _target_project_admin,
}

#: 条件不成立时给用户看的人话(D11:项目管理员,不出现裸的「管理员」)
BLOCKED_REASONS: dict[str, str] = {
    "valid_admin_remains": "最后一名有效项目管理员,不能降级、移除或退出;"
                           "请先指定另一名项目管理员",
    "valid_manager_remains": "最后一名在职的超级管理员,不能降级、停用或删除;"
                             "请先指定另一名超级管理员",
}


class Grant(NamedTuple):
    """表 D 的一行:一种授予物在一个动作上的规则。"""

    grantor: str                   # 谁能授:表 C 的行为键(门按它判)
    roles: tuple[str, ...]         # 能授给谁:可授的角色;空 = 这条规则不授角色
    grant_if: tuple[str, ...]      # 授予资格:目标须满足的条件
    revoke_if: tuple[str, ...]     # 撤销资格:改动之后须仍成立的条件


#: (授予物, 动作) → 规则。与方案 §3.7 的表逐行对应。
# 自助退出(D9)是方案成稿后补的一条:谁能做 = 成员本人(上界 member.leave,
# 不要求 member.manage),约束沿用移除的末位保护。
TABLE_D: dict[tuple[str, str], Grant] = {
    (PROJECT_ROLE, ADD):    Grant("member.manage", ROLES, ("target_employed",), ()),
    (PROJECT_ROLE, CHANGE): Grant("member.manage", ROLES, (), ("valid_admin_remains",)),
    (PROJECT_ROLE, REMOVE): Grant("member.manage", (), (), ("valid_admin_remains",)),
    (PROJECT_ROLE, LEAVE):  Grant("member.leave", (), (), ("valid_admin_remains",)),
    # 项目令牌负责人(切片 2b):签发与发起换绑时指定的负责人须是现任项目管理员
    # (422 holder_not_project_admin)。接任与拒绝不在这里 —— 它们是令牌行上的
    # 动作,上界与行条件登记在 authz/row_rules 的 project_token 位里。
    (TOKEN_HOLDER, ASSIGN): Grant("token.manage", (), ("target_project_admin",), ()),
    # 公共行维护者(切片 2b):「现任维护者,或持公共治理资格」就是表 C
    # content.transfer 公共库格的 row ∨ pa;受让人须在职、非系统、非现任
    # (422 transferee_invalid)。
    (PUBLIC_MAINTAINER, ASSIGN): Grant(
        "content.transfer", (), ("target_employed", "target_not_current"), ()),
    # 平台角色(切片 2d):与项目角色同形。降级不要求目标在职(已停用的超管
    # 可以降、可以删);停用与删除不能对本人做;三条路都有末位保护 —— 判的
    # 是「操作之后平台仍有在职的用户管理者」。授予人是表 A 的能力名(平台域,
    # 不在表 C 里):持 users.manage 的是超管。
    (PLATFORM_ROLE, CHANGE):     Grant(MANAGE_USERS, PLATFORM_ROLES,
                                       ("target_not_system",), ("valid_manager_remains",)),
    (PLATFORM_ROLE, DEACTIVATE): Grant(MANAGE_USERS, (),
                                       ("target_not_system", "target_not_self"),
                                       ("valid_manager_remains",)),
    (PLATFORM_ROLE, DELETE):     Grant(MANAGE_USERS, (),
                                       ("target_not_system", "target_not_self"),
                                       ("valid_manager_remains",)),
}

#: 每种授予物能授的角色;不授角色的授予物是空
_ROLE_POOLS: dict[str, tuple[str, ...]] = {
    PROJECT_ROLE: ROLES, PLATFORM_ROLE: PLATFORM_ROLES,
}


def _validate(table: dict[tuple[str, str], Grant]) -> None:
    """登记的引用完整性:授予人是表 C 的键,角色在三种角色里,条件在
    :data:`QUALIFICATIONS` 里且不成立时有话可说。任何一处不成立即刻
    ``ValueError``(导入时对 :data:`TABLE_D` 执行一次)。"""
    for (kind, action), rule in table.items():
        where = f"表 D {kind}.{action}"
        # 授予人是表 C 的键,或(平台域的授予)表 A 的能力名
        if rule.grantor not in TABLE_C and rule.grantor not in CAPABILITIES:
            raise ValueError(f"{where}: 表 C / 表 A 未登记:{rule.grantor}")
        unknown = [r for r in rule.roles if r not in _ROLE_POOLS.get(kind, ())]
        if unknown:
            raise ValueError(f"{where}: 未登记的可授角色:{unknown}")
        for cond in (*rule.grant_if, *rule.revoke_if):
            if cond not in QUALIFICATIONS:
                raise ValueError(f"{where}: 未登记的条件:{cond!r}")
        for cond in rule.revoke_if:
            if cond not in BLOCKED_REASONS:
                raise ValueError(f"{where}: 撤销资格 {cond} 不成立时没有话可说")


_validate(TABLE_D)


def rule(grant_kind: str, action: str) -> Grant:
    """取一行。未登记的(授予物, 动作)即刻 ``KeyError``(与 ``cell_of``
    同口径),不静默当成「不设约束」。"""
    try:
        return TABLE_D[(grant_kind, action)]
    except KeyError:
        raise KeyError(f"表 D 未登记:{grant_kind}.{action}") from None


def failed_qualification(grant_kind: str, action: str, facts: MemberFacts,
                         *, side: str) -> str | None:
    """``side``(``grant_if`` / ``revoke_if``)里第一个不成立的条件名;都成立
    返回 ``None``。按登记顺序判,前端拿到的 ``blockedReason`` 与端点回的
    码出自同一次判定。"""
    for cond in getattr(rule(grant_kind, action), side):
        if not QUALIFICATIONS[cond](facts):
            return cond
    return None


def grant_permits(grant_kind: str, action: str, facts: MemberFacts) -> bool:
    """授予资格:目标满足这条规则登记的全部条件。"""
    return failed_qualification(
        grant_kind, action, facts, side="grant_if") is None


def revoke_permits(grant_kind: str, action: str, facts: MemberFacts) -> bool:
    """撤销资格:改了之后这条规则登记的条件仍然全部成立。"""
    return failed_qualification(
        grant_kind, action, facts, side="revoke_if") is None


def blocked_reason(grant_kind: str, action: str, facts: MemberFacts) -> str | None:
    """撤销资格不成立的人话;成立返回 ``None``。"""
    failed = failed_qualification(grant_kind, action, facts, side="revoke_if")
    return None if failed is None else BLOCKED_REASONS[failed]


def grantable_roles(action: str, facts: MemberFacts, *,
                    grant_kind: str = PROJECT_ROLE) -> tuple[str, ...]:
    """这次授予能落的角色。撤销资格不成立时只能保持现角色(末位有效管理员
    的下拉里只剩「项目管理员」一项,末位在职超管只剩「超级管理员」),否则是
    规则登记的全部角色。"""
    if not revoke_permits(grant_kind, action, facts):
        return (facts.role,)
    return rule(grant_kind, action).roles


@dataclass(frozen=True)
class MemberActions:
    """成员行上,请求者对这一行能做什么。"""

    change_role: bool
    remove: bool
    leave: bool
    grantable_roles: tuple[str, ...]
    blocked_reason: str | None


def member_actions(facts: MemberFacts, *, can_manage: bool, may_leave: bool,
                   own_row: bool) -> MemberActions:
    """成员行的能力位(方案 §4.6「项目成员」)。

    ``can_manage``:请求者在这个项目里有 ``member.manage``(已按生命周期冻结);
    ``may_leave``:请求者有 ``member.leave``(同上);``own_row``:这一行是请求者
    本人。三个写端点与退出端点在锁内调的是同一组 ``revoke_permits`` /
    :func:`grantable_roles` —— 列表说能做的,端点一定放行;说不行的,一定拒绝。

    管不了成员的请求者:两个管理位为假、可授角色为空,也不给原因(管理控件
    本就不为他渲染)。"""
    if can_manage:
        roles = grantable_roles(CHANGE, facts)
        change_role = any(r != facts.role for r in roles)
        remove = revoke_permits(PROJECT_ROLE, REMOVE, facts)
    else:
        roles, change_role, remove = (), False, False
    leave = own_row and may_leave and revoke_permits(PROJECT_ROLE, LEAVE, facts)
    reason = None
    if can_manage or (own_row and may_leave):
        for action in (CHANGE, REMOVE, LEAVE):
            reason = blocked_reason(PROJECT_ROLE, action, facts)
            if reason is not None:
                break
    return MemberActions(
        change_role=change_role, remove=remove, leave=leave,
        grantable_roles=roles, blocked_reason=reason)


@dataclass(frozen=True)
class UserActions:
    """平台用户行上,请求者对这一行能做什么(方案 §4.6「平台用户」)。"""

    edit_profile: bool
    set_role: bool
    grantable_roles: tuple[str, ...]
    deactivate: bool
    activate: bool
    delete: bool
    reset_password: bool
    blocked_reason: str | None


def user_actions(facts: MemberFacts, *, can_manage: bool) -> UserActions:
    """平台用户行的能力位。``can_manage``:请求者持 ``users.manage``;行条件读
    表 D 的平台角色规则 —— 改角色看可授角色,停用与删除不能对本人做、且操作
    之后平台仍有在职的用户管理者。两个写端点在应用层判的是同一组
    ``grantable_roles`` / ``revoke_permits``:列表说能做的,端点一定放行;
    说不行的,一定拒绝。

    本人那一行:改资料与重置密码是自助动作(端点放行);停用与删除端点拒绝
    (403 / 409)。「启用」与「停用」同一条授予资格(非系统、非本人),末位保护
    只在停用那一侧。资源约束不进位:该用户是某些普通项目的最后一个有效项目
    管理员时,停用与删除由端点回 409 ``user_last_project_admin``。
    管不了用户的请求者:管理位一律为假、可授角色为空,也不给原因。"""
    own = facts.own_row is True
    if not can_manage:
        return UserActions(
            edit_profile=own, set_role=False, grantable_roles=(),
            deactivate=False, activate=False, delete=False,
            reset_password=own, blocked_reason=None)
    roles = grantable_roles(CHANGE, facts, grant_kind=PLATFORM_ROLE)
    reason = next((r for r in (
        blocked_reason(PLATFORM_ROLE, action, facts)
        for action in (CHANGE, DEACTIVATE, DELETE)) if r is not None), None)
    may_toggle = grant_permits(PLATFORM_ROLE, DEACTIVATE, facts)
    return UserActions(
        edit_profile=True,
        set_role=any(r != facts.role for r in roles),
        grantable_roles=roles,
        deactivate=(facts.employed is True and may_toggle
                    and revoke_permits(PLATFORM_ROLE, DEACTIVATE, facts)),
        activate=facts.employed is False and may_toggle,
        delete=(grant_permits(PLATFORM_ROLE, DELETE, facts)
                and revoke_permits(PLATFORM_ROLE, DELETE, facts)),
        reset_password=True,
        blocked_reason=reason)
