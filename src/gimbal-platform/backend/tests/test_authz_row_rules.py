"""行能力位登记的守卫(授权体系实现方案 §3.6)。

``app.authz.row_rules`` 给每个位登记两项:项目级上界(表 C 键)与行级授权
条件。登记先行、不改求值 —— 所以这里要证明两件事:

* **登记属实**:行级授权条件与 ``services/row_caps.evaluate`` 今天算出来的
  逐格一致(求值器仍按手写谓词算;改了一边没改另一边即红);
* **上界与行级授权条件对齐**:在类型开关打开的容器上,上界不拒绝的主体恰
  是能被某个行状态满足行级授权条件的主体。上界比行条件宽,说明键登记错
  了;窄,说明会收回现有合法权限。

外加三道形状守卫:每个类型开关的位恰有一条登记;登记与
``authz_expected.yaml`` 的 ``row_rules`` 段(照方案 §3.6 手抄)一致;登记
自检在导入时拒绝未登记的键 / 动词 / 行事实。

参考求值器写在本文件里,只走 ``can_pure`` 与行事实,不复用求值器的代码。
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
from app.policies import ROW_FEATURES, row_feature_enabled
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
    """场景 13 位、场景集 9 位(方案 §3.6);与 ``ROW_FEATURES`` 的键逐一对应,
    多一位少一位都红。"""
    assert sum(len(bits) for bits in R.ROW_RULES.values()) == 22
    assert {t: set(bits) for t, bits in R.ROW_RULES.items()} \
        == {t: set(bits) for t, bits in ROW_FEATURES.items()}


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
])

def test_validator_rejects_bad_registrations(bad, message):
    with pytest.raises(ValueError, match=message):
        R._validate(bad)


def test_validator_passes_the_registry():
    """导入时已对 ROW_RULES 执行过一次;显式再跑一遍,不抛错。"""
    R._validate(R.ROW_RULES)


# ── 参考求值器与网格 ──────────────────────────────────────────────────

def _ref(cond, obj_type, user, row, ctx, has_copy) -> bool:
    tag, *rest = cond
    if tag == "table_b":
        return can_pure(user, obj_type, rest[0], row, **ctx)
    if tag == "fact":
        return {
            "row_owner": lambda: is_row_owner(user, row),
            "has_public_copy": lambda: has_copy,
            "has_original": lambda: row.forked_from_id is not None,
        }[rest[0]]()
    if tag == "and":
        return (_ref(rest[0], obj_type, user, row, ctx, has_copy)
                and _ref(rest[1], obj_type, user, row, ctx, has_copy))
    if tag == "by_side":
        in_public = (ctx["public_project_id"] is not None
                     and row.project_id == ctx["public_project_id"])
        side = rest[0] if in_public else rest[1]
        return _ref(side, obj_type, user, row, ctx, has_copy)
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


# ── 登记属实 ──────────────────────────────────────────────────────────

def test_row_condition_is_what_the_evaluator_computes_today():
    """active 容器上的全叉积:类型开关 ∧ 登记的行级授权条件 == 现行求值。
    (归档冻结是生命周期,不在 §3.6 的登记范围内,由 test_row_caps 钉住。)"""
    problems = []
    for obj_type in ROW_FEATURES:
        for kind, pid in KINDS.items():
            for user, role, ctx in _subjects(kind):
                for row, has_copy in _row_states(pid, user):
                    got = row_caps.evaluate(
                        user, obj_type, row, kind=kind, active=True,
                        has_public_copy=has_copy, **ctx)
                    want = {
                        feature: bool(
                            row_feature_enabled(obj_type, feature, kind)
                            and _ref(R.ROW_RULES[obj_type][feature].row,
                                     obj_type, user, row, ctx, has_copy))
                        for feature in ROW_FEATURES[obj_type]}
                    diff = {f: (got[f], want[f]) for f in got if got[f] != want[f]}
                    if diff:
                        problems.append((obj_type, kind, user.role, role,
                                         row.owner_id == user.id,
                                         row.forked_from_id, has_copy, diff))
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
                project = SimpleNamespace(
                    id=KINDS[kind], kind=kind,
                    owner_id=OWNER if kind == "private" else None)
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
