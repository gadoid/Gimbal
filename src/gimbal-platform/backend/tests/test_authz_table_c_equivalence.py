"""新旧投影等价性(授权体系实现方案 §9.3):切片 1a 的临时对拍。

旧:``services/project_access.effective_permissions()`` —— 10 个键,每个键
各自手写一段 if;它是前端 ``effectivePermissions`` 现在读的东西。
新:``app/authz.project_behaviors()`` —— 表 C 的 35 个键,按登记求值。

在一个固定的「主体 × 容器 × 状态」网格上逐键比较。差异**只允许是登记
过的那几处** —— 双向断言:冒出未登记的差异即红(改闸之前就知道会动到
谁);登记过的差异消失也红(说明旧行为被悄悄改了,或该撤登记了)。

本文件随 ``effective_permissions()`` 一起退役(切片 1g 删函数时删文件)。
"""
from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace

from app.authz import AuthzContext, Subject, project_behaviors
from app.models.project import Project
from app.models.project import ProjectMember as PM
from app.services.project_access import effective_permissions

# 旧键 → 表 C 的键(族名对得上,语义见方案 §3.4)
OLD_TO_NEW = {
    "project.read": "project.read",
    "project.update": "project.update",
    "project.delete": "project.delete",
    "project.restore": "project.restore",
    "project.member.manage": "member.manage",
    "project.execute": "execute",
    "project.content.write": "content.write",
    "project.credential.manage": "credential.manage",
    "project.token.manage": "token.manage",
    "project.govern": "public.govern",
}

# 登记过的差异:旧的 10 键投影把两条**资源 / 状态机约束**烤进了权限位,
# 表 C 把它们挪回该在的地方。除此之外两套投影必须逐格一致。
REGISTERED = {
    # 默认私有空间不可直接删 —— 这是资源约束,由端点判 409(§3.4「不进
    # 表 C 的三样东西」);权限位只回答「有没有资格」。
    ("owner", "P_default_active", "project.delete"): "旧假 → 新真",
    ("owner", "P_default_archived", "project.delete"): "旧假 → 新真",
    # deleting / delete_failed 管理面封闭(§3.5):删除由删除管线接管,
    # 旧行为在这两种状态下仍把删除位给成真。
    ("owner", "P_deleting", "project.delete"): "旧真 → 新假",
    ("owner", "P_delete_failed", "project.delete"): "旧真 → 新假",
    ("ops_pad", "N_deleting", "project.delete"): "旧真 → 新假",
    ("ops_pad", "N_delete_failed", "project.delete"): "旧真 → 新假",
    # 表 C 给公共库登记了 member.manage = pa(「仅清理遗留行」);旧的 10 键
    # 投影没有这一位。切换投影(1g)时须核对:平台 admin 的公共库页面不得
    # 因此多出常规的成员管理入口 —— 该格的语义是清理,不是管理。
    ("ops_nonmember", "U_active", "project.member.manage"): "旧假 → 新真",
    ("ops_reader", "U_active", "project.member.manage"): "旧假 → 新真",
    ("ops_pad", "U_active", "project.member.manage"): "旧假 → 新真",
    ("super_nonmember", "U_active", "project.member.manage"): "旧假 → 新真",
}

N, P, U = 102, 100, 101


def _project(pid: int, kind: str, *, owner=None, status=Project.STATUS_ACTIVE,
             is_default=False):
    return SimpleNamespace(id=pid, kind=kind, owner_id=owner, status=status,
                           is_default=is_default)


PROJECTS = {
    "P_default_active": _project(P, Project.KIND_PRIVATE, owner=1, is_default=True),
    "P_default_archived": _project(P, Project.KIND_PRIVATE, owner=1, is_default=True,
                                   status=Project.STATUS_ARCHIVED),
    "P_active": _project(P + 1, Project.KIND_PRIVATE, owner=1),
    "P_archived": _project(P + 1, Project.KIND_PRIVATE, owner=1,
                           status=Project.STATUS_ARCHIVED),
    "P_deleting": _project(P + 1, Project.KIND_PRIVATE, owner=1,
                           status=Project.STATUS_DELETING),
    "P_delete_failed": _project(P + 1, Project.KIND_PRIVATE, owner=1,
                                status=Project.STATUS_DELETE_FAILED),
    "U_active": _project(U, Project.KIND_PUBLIC),
    "U_archived": _project(U, Project.KIND_PUBLIC, status=Project.STATUS_ARCHIVED),
    "N_active": _project(N, Project.KIND_NORMAL),
    "N_archived": _project(N, Project.KIND_NORMAL, status=Project.STATUS_ARCHIVED),
    "N_deleting": _project(N, Project.KIND_NORMAL, status=Project.STATUS_DELETING),
    "N_delete_failed": _project(N, Project.KIND_NORMAL,
                                status=Project.STATUS_DELETE_FAILED),
}

# 主体:名字 → (旧 user 对象, 在 N 的成员角色或 None)
SUBJECTS = {
    "owner": (SimpleNamespace(id=1, role="user", is_system=False), None),
    "outsider": (SimpleNamespace(id=2, role="user", is_system=False), None),
    "reader": (SimpleNamespace(id=3, role="user", is_system=False), PM.ROLE_USER),
    "writer": (SimpleNamespace(id=4, role="user", is_system=False), PM.ROLE_MEMBER),
    "pad": (SimpleNamespace(id=5, role="user", is_system=False), PM.ROLE_ADMIN),
    "ops_nonmember": (SimpleNamespace(id=6, role="admin", is_system=False), None),
    "ops_reader": (SimpleNamespace(id=7, role="admin", is_system=False), PM.ROLE_USER),
    "ops_pad": (SimpleNamespace(id=9, role="admin", is_system=False), PM.ROLE_ADMIN),
    "super_nonmember": (SimpleNamespace(id=10, role="super_admin", is_system=False),
                        None),
}


def _compare() -> Iterator[tuple[str, str, str, bool, bool]]:
    """逐格产出:(主体, 容器, 旧键, 旧值, 新值)。"""
    for who, (user, role_in_n) in SUBJECTS.items():
        ctx = AuthzContext(project_roles={N: role_in_n} if role_in_n else {},
                           private_project_ids=frozenset(), public_project_id=U)
        subject = Subject(id=user.id, platform_role=user.role)
        for pname, project in PROJECTS.items():
            my_role = role_in_n if project.kind == Project.KIND_NORMAL else None
            old = effective_permissions(user, project, my_role)
            new = project_behaviors(subject, project, ctx)
            for old_key, new_key in OLD_TO_NEW.items():
                yield who, pname, old_key, old[old_key], new[new_key]


def _diffs() -> dict[tuple[str, str, str], str]:
    return {
        (who, pname, key): f"旧{'真' if old else '假'} → 新{'真' if new else '假'}"
        for who, pname, key, old, new in _compare() if old != new}


def test_grid_covers_every_cell_and_both_values():
    """反向兜漏:网格的每一格都真的比过(主体数 × 容器数 × 键数),且
    每个旧键在网格里既取过真也取过假 —— 否则某个键可能根本没被比到。"""
    cells = list(_compare())
    assert len(cells) == len(SUBJECTS) * len(PROJECTS) * len(OLD_TO_NEW)
    for key in OLD_TO_NEW:
        values = {old for _, _, k, old, _ in cells if k == key}
        assert values == {True, False}, key


def test_old_projection_still_exposes_exactly_the_ten_keys():
    user, role_in_n = SUBJECTS["pad"]
    assert set(effective_permissions(user, PROJECTS["N_active"], role_in_n)) \
        == set(OLD_TO_NEW)


def test_registered_differences_match_their_directions():
    diffs = _diffs()
    for key, direction in REGISTERED.items():
        assert diffs.get(key, "一致") == direction, (key, diffs.get(key))


def test_projection_change_is_exactly_the_registered_differences():
    diffs = _diffs()
    unexpected = {k: v for k, v in diffs.items() if k not in REGISTERED}
    assert not unexpected, f"未登记的投影变化:{unexpected}"
    gone = sorted(set(REGISTERED) - set(diffs))
    assert not gone, f"登记过的差异消失了,请撤登记:{gone}"
