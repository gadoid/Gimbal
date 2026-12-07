"""行能力位登记的守卫(授权体系实现方案 §3.6)。

``app.authz.row_rules`` 给每个位登记两项:项目级上界(表 C 键)与行级授权
条件;``services/row_caps`` 按登记求值(授权体系切片 2b 起,登记是求值的
全部依据)。所以这里要证明两件事:

* **引擎与参考求值器逐格一致**:参考求值器写在本文件里,按 §3.6 的公式
  另写一遍(上界 → 生命周期 → 类型开关 → 行级授权条件),只走 ``bound`` /
  ``frozen`` / ``can_pure`` 与行事实,不复用引擎与 ``eval_cond`` 的代码;
  含归档与「直接命中上界」那个内置事实。行为本身由 tests/test_row_caps 的
  期望矩阵钉住(换引擎前后一字未改);
* **上界与行级授权条件对齐**:在类型开关打开的容器上,上界不拒绝的主体恰
  是能被某个行状态满足行级授权条件的主体。上界比行条件宽,说明键登记错
  了;窄,说明会收回现有合法权限。

外加形状守卫:每个位在类型开关里有登记(逐位的 ``ROW_FEATURES`` 或整类
随模块的 ``ROW_TYPE_SWITCH``);登记与 ``authz_expected.yaml`` 的
``row_rules`` 段(照方案 §3.6 / §4.6 手抄)一致;导入时自检拒绝未登记的
键 / 动词 / 行事实、留空与不分主体的行级授权条件。

全部用内存对象,不碰库。
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from app.authz import AuthzContext, Subject
from app.authz import behaviors as B
from app.authz import row_rules as R
from app.models.project import Project
from app.policies import ROW_FEATURES, ROW_TYPE_SWITCH, row_feature_enabled
from app.routers._ownership import can_pure, is_row_owner
from app.services import row_caps

from tests.test_row_caps import (
    ADMIN_U,
    NORMAL,
    OTHER_U,
    OWNER,
    OWNER_U,
    PLAIN_U,
    PRIV,
    PUBLIC,
    SUPER_U,
    _Row,
)

_YAML = yaml.safe_load(
    Path(__file__).with_name("authz_expected.yaml").read_text(encoding="utf-8"))

KINDS = {"private": PRIV, "normal": NORMAL, "public": PUBLIC}
USERS = (OWNER_U, OTHER_U, PLAIN_U, ADMIN_U, SUPER_U)      # 平台角色 user ×3 / admin / super_admin
ROLES = (None, "user", "member", "admin")                 # 普通项目里的项目角色
STRANGER = 999                                            # 从不是被测主体的行属主


# ── 形状 ──────────────────────────────────────────────────────────────

def _tup(value):
    return tuple(_tup(item) for item in value) if isinstance(value, list) else value


def test_row_rules_cover_exactly_the_type_switch_bits():
    """场景 13 位、场景集 9 位(方案 §3.6);逐位登记开关的类型与
    ``ROW_FEATURES`` 的键逐一对应,整类随模块的类型与 ``ROW_TYPE_SWITCH``
    的键逐一对应 —— 多一位、少一位、多一类、少一类都红。"""
    assert [len(R.ROW_RULES["scenario"]), len(R.ROW_RULES["suite"])] == [13, 9]
    assert not (set(ROW_FEATURES) & set(ROW_TYPE_SWITCH)), "一个类型两种开关"
    assert set(R.ROW_RULES) == set(ROW_FEATURES) | set(ROW_TYPE_SWITCH)
    for obj_type in ROW_FEATURES:
        assert set(R.ROW_RULES[obj_type]) == set(ROW_FEATURES[obj_type])


@pytest.mark.parametrize("obj_type", sorted(R.ROW_RULES))
def test_registry_matches_hand_transcribed_snapshot(obj_type):
    snapshot = _YAML["row_rules"][obj_type]
    assert set(snapshot) == set(R.ROW_RULES[obj_type])
    for feature, rule in R.ROW_RULES[obj_type].items():
        assert snapshot[feature]["bound"] == rule.bound, (obj_type, feature)
        assert _tup(snapshot[feature]["row"]) == rule.row, (obj_type, feature)


@pytest.mark.parametrize("bad, message", [
    ({"scenario": {"edit": R.RowRule("content.wrte", R.table_b("write"))}},
     "表 C 未登记:content.wrte"),
    # 方案点名的坑:场景集照场景登记成表 B copy,求值器会即刻 KeyError
    ({"suite": {"copy": R.RowRule("project.read", R.table_b("copy"))}},
     "表 B 未登记:suite.copy"),
    ({"scenario": {"share": R.RowRule(
        "project.read", R.both(R.table_b("read"), R.fact("owner")))}},
     "未登记的行事实:'owner'"),
    ({"scenario": {"edit": R.RowRule(
        "content.write", ("not", R.table_b("read")))}},
     "无法识别的行级授权条件"),
    ({"scenario": {"edit": R.RowRule(
        "content.write", ("and", R.table_b("write")))}},
     "无法识别的行级授权条件"),
    # 方案 9.2:行级授权条件不得留空,且须含能区分主体的条件
    ({"scenario": {"transfer": R.RowRule("content.transfer", None)}},
     "含行级管辖,行级授权条件不得留空"),
    ({"scenario": {"unpublish": R.RowRule("content.unpublish", R.fact("has_original"))}},
     "须含能区分主体的条件"),
    ({"scenario": {"copy": R.RowRule("project.read", None)}},
     None),                                       # 上界只有读档:留空合法
    ({"scenario": {"share": R.RowRule(None, R.fact("bound_direct"))}},
     "没有项目级上界"),                            # 条件恒真不算区分主体
    ({"scenario": {"share": R.RowRule(None, None)}}, "没有项目级上界"),
    ({"scenario": {"transfer": R.RowRule(
        "content.transfer", R.either(R.table_b("transfer"), R.fact("has_original")))}},
     None),                                       # 析取:一侧能区分即可
])

def test_validator_rejects_bad_registrations(bad, message):
    if message is None:
        R._validate(bad)          # 合法的登记:对照用,证明上面各条不是见谁拦谁
        return
    with pytest.raises(ValueError, match=message):
        R._validate(bad)


def test_validator_passes_the_registry():
    """导入时已对 ROW_RULES 执行过一次;显式再跑一遍,不抛错。"""
    R._validate(R.ROW_RULES)


# ── 参考求值器与网格 ──────────────────────────────────────────────────

def _ref(cond, obj_type, user, row, ctx, has_copy, direct=False) -> bool:
    """行级授权条件,按登记的形状另写一遍(不走 ``eval_cond``)。"""
    if cond is None:
        return True
    tag, *rest = cond
    if tag == "table_b":
        return can_pure(user, obj_type, rest[0], row, **ctx)
    if tag == "fact":
        if rest[0] == "bound_direct":
            return direct
        return {
            "row_owner": lambda: is_row_owner(user, row),
            "has_public_copy": lambda: has_copy,
            "has_original": lambda: row.forked_from_id is not None,
        }[rest[0]]()
    left = _ref(rest[0], obj_type, user, row, ctx, has_copy, direct)
    if tag == "and":
        return left and _ref(rest[1], obj_type, user, row, ctx, has_copy, direct)
    if tag == "either":
        return left or _ref(rest[1], obj_type, user, row, ctx, has_copy, direct)
    if tag == "by_side":
        in_public = (ctx["public_project_id"] is not None
                     and row.project_id == ctx["public_project_id"])
        side = rest[0] if in_public else rest[1]
        return _ref(side, obj_type, user, row, ctx, has_copy, direct)
    raise AssertionError(f"参考求值器不认识的条件:{cond!r}")


def _subjects(kind: str):
    """该容器里的主体:平台角色 ×(普通项目的)项目角色 → 表 B 求值上下文。"""
    for user in USERS:
        for role in (ROLES if kind == "normal" else (None,)):
            yield user, role, {
                "public_project_id": PUBLIC,
                "project_roles": {NORMAL: role} if role else {},
                "private_project_ids": frozenset(
                    {PRIV} if user is OWNER_U else set()),
            }


def _row_states(pid: int, user):
    """行状态:行属主是不是本人 × 有没有原件 × 原件有没有公共副本。"""
    for mine in (False, True):
        for forked in (None, "sc-orig"):
            row = _Row(pid, user.id if mine else STRANGER, forked_from_id=forked)
            for has_copy in (False, True):
                yield row, has_copy


def _scope(kind: str, active: bool):
    """容器:私有空间的属主固定是 OWNER(与 ``_subjects`` 的私有空间集合
    同一个设定)。"""
    return SimpleNamespace(
        id=KINDS[kind], kind=kind,
        owner_id=OWNER if kind == "private" else None,
        status=(Project.STATUS_ACTIVE if active else Project.STATUS_ARCHIVED))


def _reference(obj_type, feature, user, kind, active, row, has_copy, ctx) -> bool:
    """§3.6 的公式,按登记另算一遍:上界非拒绝 ∧ 不冻结 ∧ 类型开关 ∧ 行级
    授权条件。``ctx`` 是这个主体在该容器里的表 B 上下文(由 ``_subjects`` 给)。"""
    rule = R.ROW_RULES[obj_type][feature]
    if rule.bound is None:
        verdict, life_frozen, direct = B.Bound.DIRECT, False, True
    else:
        scope = _scope(kind, active)
        verdict = B.bound(rule.bound, Subject(id=user.id, platform_role=user.role),
                          B.ProjectScope(scope),
                          AuthzContext(project_roles=ctx["project_roles"],
                                       private_project_ids=ctx["private_project_ids"],
                                       public_project_id=PUBLIC))
        life_frozen = B.frozen(rule.bound, scope.status)
        direct = verdict is B.Bound.DIRECT
    return bool(
        verdict is not B.Bound.DENY
        and not life_frozen
        and row_feature_enabled(obj_type, feature, kind)
        and _ref(rule.row, obj_type, user, row, ctx, has_copy, direct))


# ── 引擎与参考求值器 ──────────────────────────────────────────────────

@pytest.mark.parametrize("obj_type", sorted(R.ROW_RULES))
def test_engine_matches_the_reference_evaluator(obj_type):
    """三类容器 × 活动 / 归档 × 全部主体 × 全部行状态:``row_caps.evaluate``
    与参考求值器逐格一致(含归档;归档那几格同时钉住「生命周期读表 C」)。"""
    problems = []
    for kind, pid in KINDS.items():
        for active in (True, False):
            for user, _role, ctx in _subjects(kind):
                for row, has_copy in _row_states(pid, user):
                    got = row_caps.evaluate(
                        user, obj_type, row, project=_scope(kind, active),
                        ctx=AuthzContext(**ctx),
                        loaded={"has_public_copy": has_copy})
                    for feature in ROW_FEATURES[obj_type]:
                        want = _reference(obj_type, feature, user, kind, active,
                                          row, has_copy, ctx)
                        if got[feature] != want:
                            problems.append((kind, active, user.role, row.owner_id,
                                             has_copy, feature, got[feature], want))
    assert not problems, "\n".join(map(str, problems[:8]))


# ── 上界与行级授权条件对齐 ────────────────────────────────────────────

def test_upper_bound_and_row_condition_agree_on_who_can_qualify():
    """类型开关打开的容器上,对每个主体:上界不拒绝 ⇔ 存在该主体能满足的
    行状态。``ROW``(待行级判断)算不拒绝 —— 它的意思正是「看行」。"""
    problems = []
    for obj_type, features in ROW_FEATURES.items():
        for feature, switches in features.items():
            rule = R.ROW_RULES[obj_type][feature]
            for kind, on in switches.items():
                if not on:
                    continue
                project = _scope(kind, active=True)
                for user, role, ctx in _subjects(kind):
                    verdict = B.bound(
                        rule.bound, Subject(id=user.id, platform_role=user.role),
                        B.ProjectScope(project),
                        AuthzContext(project_roles=ctx["project_roles"],
                                     private_project_ids=ctx["private_project_ids"],
                                     public_project_id=PUBLIC))
                    reachable = any(
                        _ref(rule.row, obj_type, user, row, ctx, has_copy)
                        for row, has_copy in _row_states(project.id, user))
                    if (verdict is not B.Bound.DENY) != reachable:
                        problems.append(
                            (obj_type, feature, kind, user.role, role,
                             verdict.value, reachable))
    assert not problems, "\n".join(map(str, problems[:8]))
