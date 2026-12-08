"""角色能力参照(授权体系第 3 期;行为稿 §8.3 第 ① 块)。

把既有单源投影成授权看板读的形状。看板不是策略来源 —— 这里不新增任何
判定:表 A、表 C、能力开关、行级功能开关是什么样,交出去就是什么样,界面
不可能与代码漂移。上界求值的三态(``Bound``)不出授权包(守卫
``test_bound_stays_inside_the_authz_package``),所以投影放在这里,对外只给
四个词:能做、看行、另需平台能力、不能。

「项目三角色 × 行为」没有现成的表:表 C 是「主体 × 容器 → 行为」,格子里
是谓词(属主 / 任意成员 / 可写角色 / 项目管理员……)。这里把各容器的主体
形态各代进去求值一遍,得到看板要的那张矩阵:

* 普通项目:三种成员角色,平台角色取最低的一档(``user``)—— 格子里另有
  表 A 能力名的(今天只有 ``project.delete``),换成持全部平台能力的主体再问
  一次,命中就记「另需平台能力」;
* 私有空间:属主(私有空间没有成员);
* 公共库:没有项目关系的普通用户,与技术运营。

矩阵都按进行中的项目求值。归档之后哪些行为冻结,每个行为键另给一列
(``frozen_in``)。
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from ..models.project import Project, ProjectMember
from ..policies import CAPABILITY_MATRIX, ROW_FEATURES, ROW_TYPE_SWITCH
from ..routers._ownership import CAPABILITIES, ROLES, capabilities_of, roles_with
from .behaviors import ROW, TABLE_C, Bound, Cell, ProjectScope, bound, frozen
from .context import AuthzContext
from .subjects import USER, Subject

YES = "yes"                # 直接命中:能做
BY_ROW = "row"             # 落进行级管辖:看行(行上的资格由行能力位判)
NEEDS_PLATFORM = "platform"  # 格里有表 A 的能力名:另需平台能力
NO = "no"                  # 不能
VERDICTS: tuple[str, ...] = (YES, BY_ROW, NEEDS_PLATFORM, NO)

#: 三类容器,投影里的固定顺序
KINDS: tuple[str, ...] = (Project.KIND_PRIVATE, Project.KIND_PUBLIC,
                          Project.KIND_NORMAL)

#: 表 C 格里合取项的人话。谓词缩写是表 B / 表 C 的既定记法,这里是它唯一的
#: 说明出口;表 A 的能力名不在其中 —— 那是表 A 的事,看板按能力名另给标签
TERM_LABELS: dict[str, str] = {
    "o": "私有空间属主",
    "mem": "任意成员",
    "con": "可写角色",
    "pad": "项目管理员",
    "pr": "公共库读者(人人)",
    "pa": "公共库里的技术运营",
    ROW: "行属主本人(行上的资格另判)",
}

#: 普通项目的三种成员角色(矩阵的列序)
MEMBER_ROLES: tuple[str, ...] = (ProjectMember.ROLE_ADMIN,
                                 ProjectMember.ROLE_MEMBER,
                                 ProjectMember.ROLE_USER)

#: 代进去求值用的「最强」平台角色:表 A 的每一项它都持有(从表 A 求,不写死
#: 角色名;没有这样的角色即刻 ``StopIteration`` —— 表 A 改坏了不该静默)
_STRONGEST_ROLE = next(
    role for role in ROLES
    if all(role in allowed for allowed in CAPABILITIES.values()))


def platform() -> dict[str, Any]:
    """平台三角色 × 能力面(表 A 原样)。"""
    return {
        "roles": [{"role": role, "capabilities": capabilities_of(role)}
                  for role in ROLES],
        "capabilities": [{"name": cap, "roles": list(roles_with(cap))}
                         for cap in CAPABILITIES],
    }


def _terms(cell: Cell) -> list[list[str]]:
    return [list(alternative) for alternative in cell]


def behaviors() -> dict[str, Any]:
    """表 C 原样(格 = 备选项的列表,备选项 = 合取项的列表)+ 各容器的主体矩阵。"""
    table = [{
        "key": behavior.key,
        "life": behavior.life.value,
        "frozenIn": [status for status in Project.STATUSES
                     if frozen(behavior.key, status)],
        "noProject": behavior.no_project,
        "cells": {kind: {"alternatives": _terms(cell)}
                  for kind, cell in behavior.cells.items()},
    } for behavior in TABLE_C.values()]
    return {"keys": list(TABLE_C), "table": table,
            "matrices": {kind: matrix(kind) for kind in KINDS}}


def matrix(kind: str) -> dict[str, Any]:
    """某一类容器的主体矩阵:列是主体形态,格是四个词之一。"""
    columns = _columns(kind)
    return {
        "columns": [{"id": column_id, "role": role, "owner": owner,
                     "platformRole": platform_role}
                    for column_id, role, owner, platform_role in columns],
        "cells": {key: {column_id: _verdict(key, kind, role, owner, platform_role)
                        for column_id, role, owner, platform_role in columns}
                  for key in TABLE_C},
    }


def _columns(kind: str) -> list[tuple[str, str | None, bool, str]]:
    """(列 id, 成员角色, 是不是属主, 平台角色)。"""
    if kind == Project.KIND_NORMAL:
        return [(f"role:{role}", role, False, "user") for role in MEMBER_ROLES]
    if kind == Project.KIND_PRIVATE:
        return [("owner", None, True, "user")]
    assert kind == Project.KIND_PUBLIC, kind
    return [("reader", None, False, "user"), ("ops", None, False, "admin")]


def _verdict(key: str, kind: str, role: str | None, owner: bool,
             platform_role: str) -> str:
    project = SimpleNamespace(id=1, kind=kind, owner_id=1 if owner else None,
                              status=Project.STATUS_ACTIVE)
    context = AuthzContext(
        project_roles={1: role} if role is not None else {},
        private_project_ids=frozenset(), public_project_id=None)
    subject = Subject(id=1, platform_role=platform_role, kind=USER)
    verdict = bound(key, subject, ProjectScope(project), context)
    if verdict is Bound.DIRECT:
        return YES
    if verdict is Bound.ROW:
        return BY_ROW
    stronger = Subject(id=1, platform_role=_STRONGEST_ROLE, kind=USER)
    if bound(key, stronger, ProjectScope(project), context) is Bound.DIRECT:
        return NEEDS_PLATFORM
    return NO


def switches() -> dict[str, Any]:
    """三类项目 × 能力开关与行级功能开关(能力矩阵与 policies 的两张登记表原样)。

    能力开关是三值的:``True`` 开、``False`` 关、``None`` = 这类容器不适用。
    行级功能开关只有开 / 关;整类随模块开关的对象类型只给出它跟着哪一个
    能力(``row_types``),逐位开关在 ``row_features``。"""
    return {
        "kinds": list(KINDS),
        "capabilities": [
            {"name": cap, "kinds": {kind: row[kind] for kind in KINDS}}
            for cap, row in CAPABILITY_MATRIX.items()],
        "row_features": [
            {"objectType": obj_type, "feature": feature,
             "kinds": {kind: on_off[kind] for kind in KINDS}}
            for obj_type, features in ROW_FEATURES.items()
            for feature, on_off in features.items()],
        "row_types": [{"objectType": obj_type, "capability": capability}
                      for obj_type, capability in ROW_TYPE_SWITCH.items()],
    }


def row_features_of(kind: str) -> list[dict[str, Any]]:
    """某一类容器下逐位的行级功能开关(项目授权画像用)。两种登记表(逐位的
    ``ROW_FEATURES`` 与整类随模块开关的 ``ROW_TYPE_SWITCH``)的并集就是行能力位
    登记表的键集,按它逐位求值;``kind`` 不是已登记的容器类型即刻 ``KeyError``
    (同 ``row_feature_enabled``)。"""
    from ..policies import row_feature_enabled
    from .row_rules import ROW_RULES

    return [{"objectType": obj_type, "feature": feature,
             "enabled": row_feature_enabled(obj_type, feature, kind)}
            for obj_type, features in ROW_RULES.items()
            for feature in features]


def reference() -> dict[str, Any]:
    """看板第 ① 块的全部内容。"""
    return {"platform": platform(), "behaviors": behaviors(),
            "switches": switches(), "vocabulary": dict(TERM_LABELS)}
