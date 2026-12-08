"""表 D(授予规则,授权体系实现方案 §3.7,切片 2a):登记、快照对拍、求值。

登记从表生成只能证明「代码与表一致」;``tests/authz_expected.yaml`` 的
``table_d`` 段是照方案 §3.7 的表**手抄**的人工审定期望,两边不一致即红。

求值全部用内存事实,不碰库。期望按方案 §3.7 的三条后果逐格手数,不从登记表
推(参考求值器写在本文件里,只看角色、在职与有效管理员数,不复用被测代码)。

端点与能力位同源的那一半(成员列表下发的位 ↔ 成员写端点真打的结果)在
``tests/test_authz_2a_member_rows.py``。
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
import yaml
from app.authz import grants as G
from app.authz.behaviors import TABLE_C
from app.routers._ownership import CAPABILITIES, roles_with

_YAML = yaml.safe_load(
    Path(__file__).with_name("authz_expected.yaml").read_text(encoding="utf-8"))

_A, _M, _U = "admin", "member", "user"
_LAST_ADMIN_WHY = ("最后一名有效项目管理员,不能降级、移除或退出;"
                   "请先指定另一名项目管理员")


# ── 登记与快照 ────────────────────────────────────────────────────────

def test_registry_matches_hand_transcribed_snapshot():
    snapshot = _YAML["table_d"]
    assert {f"{kind}.{action}" for kind, action in G.TABLE_D} \
        == {f"{kind}.{action}" for kind, rows in snapshot.items() for action in rows}
    for (kind, action), rule in G.TABLE_D.items():
        row = snapshot[kind][action]
        assert row["grantor"] == rule.grantor, (kind, action)
        assert tuple(row["roles"]) == rule.roles, (kind, action)
        assert tuple(row["grant_if"]) == rule.grant_if, (kind, action)
        assert tuple(row["revoke_if"]) == rule.revoke_if, (kind, action)


def test_table_d_holds_exactly_the_registered_grant_kinds_and_actions():
    """项目角色四个动作(方案 §3.7 的三行 + D9 的自助退出,切片 2a),切片 2b
    的两种「只授某个位置」的授予物,平台角色三个动作(切片 2d)—— 多登记
    一行就得有读它的端点。开号没有登记行:新建的账号不可能是系统账号。"""
    assert set(G.TABLE_D) == {
        (G.PROJECT_ROLE, G.ADD), (G.PROJECT_ROLE, G.CHANGE),
        (G.PROJECT_ROLE, G.REMOVE), (G.PROJECT_ROLE, G.LEAVE),
        (G.TOKEN_HOLDER, G.ASSIGN), (G.PUBLIC_MAINTAINER, G.ASSIGN),
        (G.PLATFORM_ROLE, G.CHANGE), (G.PLATFORM_ROLE, G.DEACTIVATE),
        (G.PLATFORM_ROLE, G.DELETE)}


def test_the_two_positions_grant_no_role_and_qualify_the_target():
    """两种「位置」授予物不授角色,只登记目标须满足的条件(方案 §3.7):
    项目令牌负责人 = 现任项目管理员;公共行维护者 = 在职 ∧ 非系统 ∧ 非现任。
    发起 / 转移那一侧的资格不在这里 —— 是各自端点的门(表 C 的键)。"""
    holder = G.rule(G.TOKEN_HOLDER, G.ASSIGN)
    maintainer = G.rule(G.PUBLIC_MAINTAINER, G.ASSIGN)
    assert holder.roles == () and maintainer.roles == ()
    assert holder.grantor == "token.manage"
    assert holder.grant_if == ("target_project_admin",) and holder.revoke_if == ()
    # 「现任维护者,或持公共治理资格」= content.transfer 公共库格的 row ∨ pa
    assert maintainer.grantor == "content.transfer"
    assert maintainer.grant_if == ("target_employed", "target_not_current")
    assert maintainer.revoke_if == ()


def test_target_facts_fail_closed_and_follow_the_registered_conditions():
    """目标侧的事实没给就是 None,条件按不成立算(默认拒绝);给了确凿值
    才按值判。负责人只看「是不是项目管理员」,受让人三个条件都要。"""
    admin = G.TargetFacts(project_admin=True)
    writer = G.TargetFacts(project_admin=False)
    assert G.grant_permits(G.TOKEN_HOLDER, G.ASSIGN, admin) is True
    assert G.grant_permits(G.TOKEN_HOLDER, G.ASSIGN, writer) is False
    assert G.grant_permits(G.TOKEN_HOLDER, G.ASSIGN, G.TargetFacts()) is False

    def maintainer(*, employed=True, current=False):
        return G.TargetFacts(employed=employed, current=current)

    assert G.grant_permits(G.PUBLIC_MAINTAINER, G.ASSIGN, maintainer()) is True
    # 三种不合格的受让人:已停用 / 系统账号(都算不在职)、现任维护者
    assert G.grant_permits(
        G.PUBLIC_MAINTAINER, G.ASSIGN, maintainer(employed=False)) is False
    assert G.grant_permits(
        G.PUBLIC_MAINTAINER, G.ASSIGN, maintainer(current=True)) is False
    # 没查在职就当不合格
    assert G.grant_permits(G.PUBLIC_MAINTAINER, G.ASSIGN, G.TargetFacts()) is False
    assert G.grant_permits(G.PUBLIC_MAINTAINER, G.ASSIGN,
                           G.TargetFacts(employed=True)) is False   # 现任没查


def test_roles_come_from_the_model_constants_in_the_authoritative_order():
    from app.models.project import ProjectMember as PM

    assert G.ROLES == (PM.ROLE_ADMIN, PM.ROLE_MEMBER, PM.ROLE_USER)
    assert set(G.ROLES) == set(PM.WRITER_ROLES) | {PM.ROLE_USER}


def test_grant_qualification_and_revocation_qualification_are_registered_apart():
    """授予资格与撤销资格分开(方案 §3.7):「在职、非系统」只是加人的门槛;
    改角色与移除不看目标在职,只看操作之后项目是否仍有有效管理员。"""
    add, change = G.rule(G.PROJECT_ROLE, G.ADD), G.rule(G.PROJECT_ROLE, G.CHANGE)
    assert add.grant_if == ("target_employed",) and add.revoke_if == ()
    assert change.grant_if == () and change.revoke_if == ("valid_admin_remains",)
    # 三条撤销规则登记的是同一个条件 —— 成员行只下发一个 blockedReason
    assert {G.rule(G.PROJECT_ROLE, a).revoke_if
            for a in (G.CHANGE, G.REMOVE, G.LEAVE)} \
        == {("valid_admin_remains",)}


def test_leave_is_open_to_the_member_and_not_to_the_admin_gate():
    """自助退出(D9)的授予人是成员本人:上界 member.leave,不是 member.manage;
    移除 / 改角色仍是 member.manage。"""
    assert G.rule(G.PROJECT_ROLE, G.LEAVE).grantor == "member.leave"
    assert G.rule(G.PROJECT_ROLE, G.LEAVE).grantor != G.rule(
        G.PROJECT_ROLE, G.REMOVE).grantor
    assert {G.rule(G.PROJECT_ROLE, a).grantor
            for a in (G.ADD, G.CHANGE, G.REMOVE)} == {"member.manage"}


@pytest.mark.parametrize("bad, message", [
    ({("project_role", "add"): G.Grant("member.manag", G.ROLES, (), ())},
     "表 C / 表 A 未登记:member.manag"),
    ({("project_role", "add"): G.Grant("member.manage", ("owner",), (), ())},
     "未登记的可授角色"),
    ({("project_role", "add"): G.Grant("member.manage", G.ROLES, ("target_emplyed",), ())},
     "未登记的条件:'target_emplyed'"),
])
def test_validator_rejects_bad_registrations(bad, message):
    with pytest.raises(ValueError, match=message):
        G._validate(bad)


def test_validator_rejects_a_revocation_qualification_nobody_can_explain(monkeypatch):
    """撤销资格不成立时端点回 409、列表给 blockedReason,两处都要有话可说:
    登记了一个求得出、却没登记人话的条件,导入即红。"""
    monkeypatch.setitem(G.QUALIFICATIONS, "silent", lambda facts: True)
    with pytest.raises(ValueError, match="撤销资格 silent 不成立时没有话可说"):
        G._validate({("project_role", "remove"): G.Grant(
            "member.manage", (), (), ("silent",))})


def test_validator_passes_the_registry():
    """导入时已对 TABLE_D 执行过一次;显式再跑一遍,不抛错。"""
    G._validate(G.TABLE_D)


@pytest.mark.parametrize("kind, action", [
    ("project_role", "promote"), ("token_holder", G.ADD), ("platform_role", "add")])
def test_unknown_rule_raises_at_once(kind, action):
    with pytest.raises(KeyError, match="表 D 未登记"):
        G.rule(kind, action)


# ── 参考求值器:按方案 §3.7 的字面写,不复用被测代码 ────────────────────

def _last_admin(role: str, is_on: bool, admins: int) -> bool:
    """末位有效管理员:自己是有效管理员(在职 ∧ 非系统),且项目里只剩他一个。"""
    return role == _A and is_on and admins <= 1


def _expected(role, is_on, admins, *, can_manage, may_leave, own_row):
    last = _last_admin(role, is_on, admins)
    return {
        "changeRole": can_manage and not last,
        "remove": can_manage and not last,
        "leave": own_row and may_leave and not last,
        "grantableRoles": (() if not can_manage
                           else ((_A,) if last else (_A, _M, _U))),
        "blockedReason": _LAST_ADMIN_WHY
        if last and (can_manage or (own_row and may_leave)) else None,
    }


def _got(role, is_on, admins, **flags):
    acts = G.member_actions(
        G.MemberFacts(role=role, employed=is_on, valid_admins=admins), **flags)
    return {"changeRole": acts.change_role, "remove": acts.remove,
            "leave": acts.leave, "grantableRoles": acts.grantable_roles,
            "blockedReason": acts.blocked_reason}


ROLES, ON_OFF, ADMINS = (_A, _M, _U), (False, True), (0, 1, 2, 3)


def test_member_actions_match_the_reference_on_the_full_grid():
    """角色 × 在职 × 有效管理员数 ×(管得了成员、可退出、是不是本人的行)全叉积。"""
    bad = []
    for role in ROLES:
        for is_on in ON_OFF:
            for admins in ADMINS:
                for manage in (False, True):
                    for may_leave in (False, True):
                        for mine in (False, True):
                            flags = {"can_manage": manage, "may_leave": may_leave,
                                     "own_row": mine}
                            got, want = (_got(role, is_on, admins, **flags),
                                         _expected(role, is_on, admins, **flags))
                            if got != want:
                                bad.append((role, is_on, admins, flags, got, want))
    assert not bad, "\n".join(map(str, bad[:6]))


# ── 方案 §3.7 的三条后果,逐条 ─────────────────────────────────────────

def test_grant_qualification_is_employment_and_non_system():
    facts = G.MemberFacts(role=_M, employed=True)
    assert G.grant_permits(G.PROJECT_ROLE, G.ADD, facts) is True
    assert G.revoke_permits(G.PROJECT_ROLE, G.ADD, facts) is True     # 新增不设撤销资格
    for role in ROLES:                                                 # 角色不影响授予资格
        assert G.grant_permits(
            G.PROJECT_ROLE, G.ADD, G.MemberFacts(role=role, employed=False)) is False


def test_revocation_does_not_require_the_target_to_be_employed():
    """已经在项目里的停用账号可以被移除、改角色,前提是操作之后项目仍有
    有效管理员。"""
    off_admin = G.MemberFacts(role=_A, employed=False, valid_admins=2)
    for action in (G.CHANGE, G.REMOVE, G.LEAVE):
        assert G.revoke_permits(G.PROJECT_ROLE, action, off_admin) is True
    assert G.grantable_roles(G.CHANGE, off_admin) == G.ROLES
    assert G.blocked_reason(G.PROJECT_ROLE, G.REMOVE, off_admin) is None


def test_promoting_an_inactive_account_adds_no_valid_admin():
    """把停用账号升为管理员不增加有效管理员数:他那一行永远不算末位保护
    的对象 —— 另有一名有效管理员时,升上去的停用管理员照样降得回来。"""
    ghost = G.MemberFacts(role=_A, employed=False, valid_admins=1)
    assert G.is_valid_admin(ghost) is False
    assert G.revoke_permits(G.PROJECT_ROLE, G.CHANGE, ghost) is True


def test_the_last_valid_admin_cannot_be_demoted_removed_or_leave():
    last = G.MemberFacts(role=_A, employed=True, valid_admins=1)
    for action in (G.CHANGE, G.REMOVE, G.LEAVE):
        assert G.revoke_permits(G.PROJECT_ROLE, action, last) is False, action
        assert G.blocked_reason(G.PROJECT_ROLE, action, last) == _LAST_ADMIN_WHY
    # 下拉里只剩现角色:别的角色一律落不下去
    assert G.grantable_roles(G.CHANGE, last) == (_A,)
    # 列表下发的位与之同源
    acts = G.member_actions(last, can_manage=True, may_leave=True, own_row=True)
    assert (acts.change_role, acts.remove, acts.leave) == (False, False, False)
    assert acts.grantable_roles == (_A,) and acts.blocked_reason == _LAST_ADMIN_WHY


def test_admins_stay_peers_while_another_valid_admin_remains():
    """管理员之间对等(D7):另有一名有效管理员时,降级、移除、自降、退出都行。"""
    two = G.MemberFacts(role=_A, employed=True, valid_admins=2)
    acts = G.member_actions(two, can_manage=True, may_leave=True, own_row=True)
    assert (acts.change_role, acts.remove, acts.leave) == (True, True, True)
    assert acts.grantable_roles == G.ROLES and acts.blocked_reason is None


def test_members_who_cannot_manage_get_nothing_and_no_reason():
    """管不了成员的请求者:两个管理位为假、可授角色为空,也不给原因(管理
    控件本就不为他渲染)。"""
    row = G.MemberFacts(role=_M, employed=True, valid_admins=1)
    acts = G.member_actions(row, can_manage=False, may_leave=True, own_row=True)
    assert (acts.change_role, acts.remove, acts.leave) == (False, False, True)
    assert acts.grantable_roles == () and acts.blocked_reason is None


def test_leave_is_only_on_ones_own_row():
    row = G.MemberFacts(role=_M, employed=True, valid_admins=1)
    assert G.member_actions(
        row, can_manage=True, may_leave=True, own_row=False).leave is False
    assert G.member_actions(
        row, can_manage=False, may_leave=True, own_row=True).leave is True


# ── 与表 C 的接缝 ─────────────────────────────────────────────────────

def test_every_grantor_is_a_table_c_key_or_a_table_a_capability():
    """授予人是表 C 的键(导入时已校验,这里钉住取值);平台域的授予(平台
    角色)以表 A 的能力名为授予人 —— 平台能力判定只在平台域(方案 §3.8),
    今天只有 users.manage 一种。"""
    for (kind, _action), r in G.TABLE_D.items():
        assert r.grantor in TABLE_C or r.grantor in CAPABILITIES, (kind, r)
        assert (r.grantor in CAPABILITIES) == (kind == G.PLATFORM_ROLE), kind
    assert {r.grantor for (k, _), r in G.TABLE_D.items()
            if k == G.PLATFORM_ROLE} == {"users.manage"}


def test_platform_role_rules_mirror_the_project_role_shape():
    """平台角色(方案 §3.7 首行,切片 2d):持 ``users.manage``(超管)才能改;能
    改成三种平台角色(顺序同表 A);降级不要求目标在职;末位在职超管不可降、
    不可停用、不可删除;停用与删除不能对本人做、不能对系统账号做。"""
    change = G.rule(G.PLATFORM_ROLE, G.CHANGE)
    assert change.grantor == "users.manage"
    assert change.roles == ("user", "admin", "super_admin") == G.PLATFORM_ROLES
    assert change.grant_if == ("target_not_system",)
    assert change.revoke_if == ("valid_manager_remains",)
    for action in (G.DEACTIVATE, G.DELETE):
        rule = G.rule(G.PLATFORM_ROLE, action)
        assert rule.grantor == "users.manage" and rule.roles == ()
        assert rule.grant_if == ("target_not_system", "target_not_self")
        assert rule.revoke_if == ("valid_manager_remains",)
    # 「用户管理者」= 表 A 里持 users.manage 的角色;今天只有超管
    assert set(roles_with("users.manage")) == {"super_admin"}


def test_the_last_valid_manager_cannot_be_demoted_deactivated_or_deleted():
    """末位保护按**在职**的用户管理者数:停用的超管不占名额、也拦不住别人;
    项目那一侧的同款口径(A4(②))。"""
    def facts(role="super_admin", active=True, count=1):
        return G.MemberFacts(role=role, employed=active, valid_admins=count,
                             own_row=False, system=False)

    actions = (G.CHANGE, G.DEACTIVATE, G.DELETE)
    last = facts()
    assert all(G.revoke_permits(G.PLATFORM_ROLE, a, last) is False for a in actions)
    why = "最后一名在职的超级管理员,不能降级、停用或删除;请先指定另一名超级管理员"
    assert all(G.blocked_reason(G.PLATFORM_ROLE, a, last) == why for a in actions)
    # 已停用的超管:降级、删除不减员,不拦
    for off in (facts(active=False, count=0), facts(active=False, count=1)):
        assert all(G.revoke_permits(G.PLATFORM_ROLE, a, off) is True for a in actions)
    # 另有一名在职超管;或目标本来就不是超管
    for free in (facts(count=2), facts(role="admin", count=1), facts(role="user", count=0)):
        assert all(G.revoke_permits(G.PLATFORM_ROLE, a, free) is True for a in actions)
    # 可授角色:末位在职超管只能保持现角色
    assert G.grantable_roles(G.CHANGE, last, grant_kind=G.PLATFORM_ROLE) \
        == ("super_admin",)
    assert G.grantable_roles(G.CHANGE, facts(count=2), grant_kind=G.PLATFORM_ROLE) \
        == G.PLATFORM_ROLES


def test_self_and_system_targets_fail_closed():
    """停用与删除的授予资格:非系统、非本人。两项事实没给按不成立算(默认
    拒绝);改角色不看本人(超管可以降自己,只要不是末位)。"""
    base = {"role": "admin", "employed": True, "valid_admins": 5}
    both = G.MemberFacts(**base, own_row=False, system=False)
    assert G.grant_permits(G.PLATFORM_ROLE, G.DEACTIVATE, both) is True
    assert G.grant_permits(G.PLATFORM_ROLE, G.DELETE, both) is True
    for facts in (G.MemberFacts(**base),                        # 两项都没给
                  G.MemberFacts(**base, system=False),          # 本人没给
                  G.MemberFacts(**base, own_row=False),         # 系统没给
                  G.MemberFacts(**base, own_row=True, system=False),
                  G.MemberFacts(**base, own_row=False, system=True)):
        assert G.grant_permits(G.PLATFORM_ROLE, G.DEACTIVATE, facts) is False
        assert G.grant_permits(G.PLATFORM_ROLE, G.DELETE, facts) is False
    assert G.grant_permits(G.PLATFORM_ROLE, G.CHANGE,
                           G.MemberFacts(**base, own_row=True, system=False)) is True
    assert G.grant_permits(G.PLATFORM_ROLE, G.CHANGE,
                           G.MemberFacts(**base, system=True)) is False


def test_user_actions_match_a_hand_written_table():
    """用户行的能力位,按方案 §4.6「平台用户」逐格手数(不从登记表推)。"""
    def row(*, role="admin", active=True, count=2, own=False, manage=True):
        out = dataclasses.asdict(G.user_actions(G.MemberFacts(
            role=role, employed=active, valid_admins=count, own_row=own,
            system=False), can_manage=manage))
        return {**out, "grantable_roles": list(out["grantable_roles"])}

    ALL = ["user", "admin", "super_admin"]
    SELF_ONLY = {"edit_profile": True, "set_role": False, "grantable_roles": [],
                 "deactivate": False, "activate": False, "delete": False,
                 "reset_password": True, "blocked_reason": None}
    # 管不了用户的请求者(技术运营看列表):只有本人那一行的两个自助位
    assert row(manage=False, own=True) == SELF_ONLY
    assert row(manage=False) == {**SELF_ONLY, "edit_profile": False,
                                 "reset_password": False}
    # 超管看别人:全部可做,三种角色都可授
    assert row(own=False) == {**SELF_ONLY, "set_role": True, "grantable_roles": ALL,
                              "deactivate": True, "delete": True,
                              "edit_profile": True}
    # 超管看自己(另有一名在职超管):可以降自己、重置密码;不能停用、删除自己
    assert row(role="super_admin", own=True) == {
        **SELF_ONLY, "set_role": True, "grantable_roles": ALL}
    # 末位在职超管:那一行只能保持现角色,不出停用与删除,给出原因
    why = G.BLOCKED_REASONS["valid_manager_remains"]
    for own in (False, True):
        assert row(role="super_admin", count=1, own=own) == {
            **SELF_ONLY, "grantable_roles": ["super_admin"], "blocked_reason": why}
    # 已停用的行:只有「启用」,没有「停用」;已停用的超管可以降、可以删
    OFF = {**SELF_ONLY, "set_role": True, "grantable_roles": ALL,
           "activate": True, "delete": True}
    assert row(active=False) == OFF
    assert row(role="super_admin", active=False, count=0) == OFF
    assert TABLE_C["member.manage"].life is TABLE_C["member.leave"].life
    assert {k for k, c in TABLE_C["member.leave"].cells.items() if c} \
        == {"normal"}


def test_request_role_whitelists_are_the_grantable_roles_of_the_add_rule():
    """请求体的角色取值白名单与表 D「新增」的可授角色是同一组:三个入口
    (手动添加、改角色、批准加入申请)各写了一个 Literal,靠这条钉着不漂。
    收窄可授角色时,先改表 D 与方案 §3.7,这里红了再改 Literal。"""
    from typing import get_args

    from app.routers.project_join_requests import ApproveIn
    from app.routers.projects import MemberIn, MemberPatchIn

    def values(annotation) -> set[str]:
        args = get_args(annotation)
        if type(None) in args:                      # Optional[Literal[…]](批准可不传)
            args = get_args(args[0])
        return set(args)

    for model in (MemberIn, MemberPatchIn, ApproveIn):
        assert values(model.model_fields["role"].annotation) == set(G.ROLES)
    assert G.rule(G.PROJECT_ROLE, G.ADD).roles == G.ROLES
    assert G.rule(G.PROJECT_ROLE, G.CHANGE).roles == G.ROLES
