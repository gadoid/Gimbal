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

def _ref(cond, obj_type, user, row, ctx, loaded, direct=False) -> bool:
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
            "has_public_copy": lambda: loaded["has_public_copy"],
            "has_original": lambda: row.forked_from_id is not None,
            "unrevoked": lambda: row.revoked_at is None,
            "pending_holder_self": lambda: row.holder_pending_id == user.id,
            "pending": lambda: row.status == "pending",
            "applicant_self": lambda: _applicant(row) == user.id,
        }[rest[0]]()
    left = _ref(rest[0], obj_type, user, row, ctx, loaded, direct)
    if tag == "and":
        return left and _ref(rest[1], obj_type, user, row, ctx, loaded, direct)
    if tag == "either":
        return left or _ref(rest[1], obj_type, user, row, ctx, loaded, direct)
    if tag == "by_side":
        in_public = (ctx["public_project_id"] is not None
                     and row.project_id == ctx["public_project_id"])
        side = rest[0] if in_public else rest[1]
        return _ref(side, obj_type, user, row, ctx, loaded, direct)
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


class _Token:
    def __init__(self, project_id: int, *, revoked=False, pending=None) -> None:
        self.id, self.project_id = 1, project_id
        self.revoked_at = "2026-12-07T00:00:00Z" if revoked else None
        self.holder_pending_id = pending


def _content_states(pid: int, user):
    """场景 / 场景集:行属主是不是本人 × 有没有原件 × 原件有没有公共副本。"""
    for mine in (False, True):
        for forked in (None, "sc-orig"):
            row = _Row(pid, user.id if mine else STRANGER, forked_from_id=forked)
            for has_copy in (False, True):
                yield row, {"has_public_copy": has_copy}


def _token_states(pid: int, user):
    """项目令牌:有没有吊销 × 待接任人是谁。"""
    for revoked in (False, True):
        for pending in (None, user.id, STRANGER):
            yield _Token(pid, revoked=revoked, pending=pending), {}


class _Promotion:
    def __init__(self, project_id: int, *, status: str, applicant: int) -> None:
        self.id, self.project_id, self.status = 1, project_id, status
        self.applicant_id = self.user_id = applicant


def _applicant(row):
    """两类申请行的申请人列名不同(promotion:applicant_id;join_request:
    user_id),夹具两个名字都给同一个值。"""
    return row.applicant_id


def _request_states(pid: int, user):
    """两类申请:待审批与否 × 申请人是谁。"""
    for status in ("pending", "approved", "rejected", "withdrawn"):
        for applicant in (user.id, STRANGER):
            yield _Promotion(pid, status=status, applicant=applicant), {}


class _Plain:
    """没有行级授权条件的三类项目配置行:只有 id 与所属项目。"""

    def __init__(self, project_id: int) -> None:
        self.id, self.project_id = 1, project_id


def _plain_states(pid: int, user):
    yield _Plain(pid), {}


#: 类型 → 行状态生成器。每个登记了的类型都要在这里(产出 ``(行, 批量装载的
#: 跨行事实)``),守卫 ``test_every_row_type_has_row_states`` 兜漏。
_STATES = {"scenario": _content_states, "suite": _content_states,
           "project_token": _token_states,
           "promotion": _request_states, "join_request": _request_states,
           "project_credential": _plain_states, "exec_config": _plain_states,
           "account_combo": _plain_states}


def _states(obj_type: str, pid: int, user):
    return _STATES[obj_type](pid, user)


def _scope(kind: str, active: bool):
    """容器:私有空间的属主固定是 OWNER(与 ``_subjects`` 的私有空间集合
    同一个设定)。"""
    return SimpleNamespace(
        id=KINDS[kind], kind=kind,
        owner_id=OWNER if kind == "private" else None,
        status=(Project.STATUS_ACTIVE if active else Project.STATUS_ARCHIVED))


def _verdict(rule, user, kind, active, ctx):
    """上界三态(没有项目级上界的位算直接命中)。"""
    if rule.bound is None:
        return B.Bound.DIRECT
    return B.bound(rule.bound, Subject(id=user.id, platform_role=user.role),
                   B.ProjectScope(_scope(kind, active)),
                   AuthzContext(project_roles=ctx["project_roles"],
                                private_project_ids=ctx["private_project_ids"],
                                public_project_id=PUBLIC))


def _reference(obj_type, feature, user, kind, active, row, loaded, ctx) -> bool:
    """§3.6 的公式,按登记另算一遍:上界非拒绝 ∧ 不冻结 ∧ 类型开关 ∧ 行级
    授权条件。"""
    rule = R.ROW_RULES[obj_type][feature]
    verdict = _verdict(rule, user, kind, active, ctx)
    life_frozen = (False if rule.bound is None
                   else B.frozen(rule.bound, _scope(kind, active).status))
    return bool(
        verdict is not B.Bound.DENY
        and not life_frozen
        and row_feature_enabled(obj_type, feature, kind)
        and _ref(rule.row, obj_type, user, row, ctx, loaded,
                 direct=verdict is B.Bound.DIRECT))


# ── 引擎与参考求值器 ──────────────────────────────────────────────────

def test_every_row_type_has_row_states():
    """每一个登记了的类型都有行状态生成器(新类型登记进 ``ROW_RULES`` 时
    在这里补;没有的话下面两条网格用例对它无从验起)。"""
    assert not (set(R.ROW_RULES) - set(_STATES)), sorted(
        set(R.ROW_RULES) - set(_STATES))


@pytest.mark.parametrize("obj_type", sorted(R.ROW_RULES))
def test_engine_matches_the_reference_evaluator(obj_type):
    """三类容器 × 活动 / 归档 × 全部主体 × 全部行状态:``row_caps.evaluate``
    与参考求值器逐格一致(含归档;归档那几格同时钉住「生命周期读表 C」)。"""
    problems = []
    for kind, pid in KINDS.items():
        for active in (True, False):
            for user, _role, ctx in _subjects(kind):
                for row, loaded in _states(obj_type, pid, user):
                    got = row_caps.evaluate(
                        user, obj_type, row, project=_scope(kind, active),
                        ctx=AuthzContext(**ctx), loaded=loaded)
                    for feature in R.ROW_RULES[obj_type]:
                        want = _reference(obj_type, feature, user, kind, active,
                                          row, loaded, ctx)
                        if got[feature] != want:
                            problems.append((kind, active, user.role, feature,
                                             got[feature], want))
    assert not problems, "\n".join(map(str, problems[:8]))


# ── 上界与行级授权条件对齐 ────────────────────────────────────────────

def _leaves(cond) -> list:
    if cond is None:
        return []
    tag, *rest = cond
    if tag in ("and", "by_side", "either"):
        return _leaves(rest[0]) + _leaves(rest[1])
    return [cond]


def _mirrors_the_bound(rule) -> bool:
    """行级授权条件是不是上界在行上的镜像:含表 B 谓词(表 B 与表 C 的谓词
    同名同义),或上界含行级管辖(那一格把「谁」交给行条件判)。这两种位上,
    上界与行条件该同宽。其余的位(未吊销、待接任本人这类行事实)与上界各管
    一轴,只要求上界不比行条件窄。"""
    if rule.row is None:
        # 行级授权条件留空的位(上界不含行级管辖的三类项目配置行):资格由
        # 上界判尽,行条件是空的,没有东西可与上界互为镜像 —— 反方向无从比起
        return False
    if any(leaf[0] == "table_b" for leaf in _leaves(rule.row)):
        return True
    return rule.bound is not None and any(
        B.ROW in alt
        for cell in B.TABLE_C[rule.bound].cells.values() for alt in cell)


def test_upper_bound_and_row_condition_agree_on_who_can_qualify():
    """类型开关打开的容器上,对每个主体:上界不拒绝 ⇒ 存在该主体能满足的行
    状态(上界比行条件窄会收回现有合法权限)。行级授权条件是上界的镜像的位
    (表 B 谓词,或上界含行级管辖)再加反方向:上界不拒绝 ⇔ 存在可满足的行
    状态(上界比行条件宽说明键登记错了)。其余的位上界与行条件各管一轴,
    上界可以有意比行条件窄 —— 接任是例子(方案 §4.6):行条件「待接任本人」
    被降级的人也满足,拦他的是上界 ``token.hold``。``ROW``(待行级判断)算
    不拒绝 —— 它的意思正是「看行」。"""
    problems = []
    for obj_type, bits in R.ROW_RULES.items():
        for feature, rule in bits.items():
            for kind, pid in KINDS.items():
                if not row_feature_enabled(obj_type, feature, kind):
                    continue
                for user, role, ctx in _subjects(kind):
                    verdict = _verdict(rule, user, kind, active=True, ctx=ctx)
                    reachable = any(
                        _ref(rule.row, obj_type, user, row, ctx, loaded,
                             direct=verdict is B.Bound.DIRECT)
                        for row, loaded in _states(obj_type, pid, user))
                    not_denied = verdict is not B.Bound.DENY
                    if not_denied and not reachable:
                        problems.append(
                            (obj_type, feature, kind, user.role, role,
                             verdict.value, reachable, "上界放行却没有可满足的行状态"))
                    if (_mirrors_the_bound(rule)
                            and not not_denied and reachable):
                        problems.append(
                            (obj_type, feature, kind, user.role, role,
                             verdict.value, reachable, "上界拒绝而行条件可满足"))
    assert not problems, "\n".join(map(str, problems[:8]))
