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
from app.authz.subjects import TOKEN_PERSONAL, TOKEN_PROJECT, USER
from app.models.project import Project, ProjectMember
from app.policies import ROW_FEATURES, ROW_TYPE_SWITCH, row_feature_enabled
from app.routers._ownership import TABLE_B, can_pure, is_row_owner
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
    """场景 12 位、场景集 9 位(方案 §3.6;复制只有源侧一位,「在本项目复制」
    已并入);逐位登记开关的类型与
    ``ROW_FEATURES`` 的键逐一对应,整类随模块的类型与 ``ROW_TYPE_SWITCH``
    的键逐一对应 —— 多一位、少一位、多一类、少一类都红。"""
    assert [len(R.ROW_RULES["scenario"]), len(R.ROW_RULES["suite"])] == [12, 9]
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

#: 主体的令牌形态:None = JWT;两种令牌各一枚(同一个 id,靠 kind 区分)
_TOKEN_ID = 77
_TOKENS = {
    "personal": SimpleNamespace(id=_TOKEN_ID, kind="personal"),
    "project": SimpleNamespace(id=_TOKEN_ID, kind="project", project_id=NORMAL),
}


def _as_actor(user, token):
    """``token`` 为空就是 ``User``;否则包成入站分流的 ``Principal``。"""
    if token is None:
        return user
    return SimpleNamespace(identity_mode="personal", user=user, token=token,
                           is_token=True)


def _ref(cond, obj_type, user, row, ctx, loaded, direct=False, token=None) -> bool:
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
            "not_removed": lambda: row.removed_at is None,
            "holder_subscribed": lambda: loaded["holder_subscribed"],
            "registered_token": lambda: (
                token is not None and row.token_id == token.id),
            "initiated_token": lambda: (
                token is not None and row.token_id == token.id),
            "initiator_self": lambda: (
                row.token_id == token.id if token is not None
                else row.owner_id == user.id),
            "target_scenario_exists": lambda: loaded["target_scenario_exists"],
            "subscription_confirmed": lambda: loaded["subscription_confirmed"],
            # 账户组合:被配置引用与否(跨行事实)+ 内置的「项目管理员」(普通项目 =
            # 项目角色 admin;私有空间 = 属主;公共库没有)
            "config_unreferenced": lambda: loaded["config_unreferenced"],
            "project_admin": lambda: (
                ctx["project_roles"].get(row.project_id) == ProjectMember.ROLE_ADMIN
                or (row.project_id == PRIV and user is OWNER_U)),
        }[rest[0]]()
    left = _ref(rest[0], obj_type, user, row, ctx, loaded, direct, token)
    if tag == "and":
        return left and _ref(rest[1], obj_type, user, row, ctx, loaded, direct, token)
    if tag == "either":
        return left or _ref(rest[1], obj_type, user, row, ctx, loaded, direct, token)
    if tag == "by_side":
        in_public = (ctx["public_project_id"] is not None
                     and row.project_id == ctx["public_project_id"])
        side = rest[0] if in_public else rest[1]
        return _ref(side, obj_type, user, row, ctx, loaded, direct, token)
    raise AssertionError(f"参考求值器不认识的条件:{cond!r}")


def _subjects(kind: str, obj_type: str):
    """该容器里的主体:平台角色 ×(普通项目的)项目角色 → 表 B 求值上下文。
    登记了令牌收窄的类型再加两种令牌形态(个人 / 项目);其余类型只有 JWT
    (收窄与那些类型无关,网格不必翻倍)。产出 ``(用户, 项目角色, 令牌,
    表 B 上下文)``。"""
    tokens = ((None, *_TOKENS.values()) if obj_type in R.TOKEN_NARROWING
              else (None,))
    for user in USERS:
        for role in (ROLES if kind == "normal" else (None,)):
            for token in tokens:
                yield user, role, token, {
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


def _combo_states(pid: int, user):
    """账户组合:有没有被执行配置引用 —— 改 / 换默认的位看它(改造计划 S09
    评审项:被配置引用的组合归配置管理;项目管理员的内置事实按主体算)。"""
    for referenced in (False, True):
        yield _Plain(pid), {"config_unreferenced": not referenced}


class _Template:
    def __init__(self, project_id: int, user, *, removed: bool, mine: bool,
                 platform: bool, token_id: int | None) -> None:
        self.id, self.project_id = 1, project_id
        self.removed_at = "2026-12-07T00:00:00Z" if removed else None
        self.owner_id = user.id if mine else STRANGER
        self.is_platform_template = platform
        self.token_id = token_id


def _template_states(pid: int, user):
    """集成模板:软删与否 × 维护者是不是本人 × 是不是平台模板 × 哪枚令牌注册
    的(没有 / 主体的那枚 / 别人的)× 我有没有订阅。"""
    for removed in (False, True):
        for mine in (False, True):
            for platform in (False, True):
                for token_id in (None, _TOKEN_ID, _TOKEN_ID + 1):
                    row = _Template(pid, user, removed=removed, mine=mine,
                                    platform=platform, token_id=token_id)
                    for mine_sub in (False, True):
                        yield row, {"holder_subscribed": mine_sub}


class _Execution:
    """项目域的执行行:发起人是谁 × 哪枚令牌发起的 × 来源。"""

    def __init__(self, project_id: int, owner: int, *, token_id: int | None,
                 source: str) -> None:
        self.id, self.project_id_snapshot = 1, project_id
        self.owner_id, self.token_id, self.source_type = owner, token_id, source
        self.scenario_id = "sc-1" if source != "integration_subscription" else None
        self.template_id = 7 if source == "integration_subscription" else None


def _execution_states(pid: int, user):
    """执行记录:发起人是谁 × 哪枚令牌发起的(没有 / 主体的那枚 / 别人的)× 来源
    × 重跑的两个跨行事实(执行面按来源只给其一为真)。"""
    for mine in (False, True):
        for token_id in (None, _TOKEN_ID, _TOKEN_ID + 1):
            for source in ("scenario", "suite_graph", "integration_subscription"):
                row = _Execution(pid, user.id if mine else STRANGER,
                                 token_id=token_id, source=source)
                for target in (False, True):
                    for confirmed in (False, True):
                        yield row, {"target_scenario_exists": target,
                                    "subscription_confirmed": confirmed}


#: 类型 → 行状态生成器。每个登记了的类型都要在这里(产出 ``(行, 批量装载的
#: 跨行事实)``),守卫 ``test_every_row_type_has_row_states`` 兜漏。
_STATES = {"scenario": _content_states, "suite": _content_states,
           "project_token": _token_states,
           "promotion": _request_states, "join_request": _request_states,
           "project_credential": _plain_states, "exec_config": _plain_states,
           "account_combo": _combo_states,
           "integration_template": _template_states,
           "execution": _execution_states}


def _states(obj_type: str, pid: int, user):
    return _STATES[obj_type](pid, user)


def _scope(kind: str, active: bool):
    """容器:私有空间的属主固定是 OWNER(与 ``_subjects`` 的私有空间集合
    同一个设定)。"""
    return SimpleNamespace(
        id=KINDS[kind], kind=kind,
        owner_id=OWNER if kind == "private" else None,
        status=(Project.STATUS_ACTIVE if active else Project.STATUS_ARCHIVED))


def _verdict(rule, user, kind, active, ctx, token=None):
    """上界三态(没有项目级上界的位算直接命中)。"""
    if rule.bound is None:
        return B.Bound.DIRECT
    kind_of_subject = USER if token is None else (
        TOKEN_PROJECT if token.kind == "project" else TOKEN_PERSONAL)
    return B.bound(rule.bound, Subject(
        id=user.id, platform_role=user.role, kind=kind_of_subject,
        token_id=None if token is None else token.id),
        B.ProjectScope(_scope(kind, active)),
        AuthzContext(project_roles=ctx["project_roles"],
                     private_project_ids=ctx["private_project_ids"],
                     public_project_id=PUBLIC))


def _reference(obj_type, feature, user, kind, active, row, loaded, ctx,
               token=None) -> bool:
    """§3.6 的公式,按登记另算一遍:上界非拒绝 ∧ 不冻结 ∧ 类型开关 ∧ 行级
    授权条件,外加主体类型收窄与 JWT 专属位(两项只对令牌主体起作用)。"""
    if token is not None:
        if feature in R.JWT_ONLY.get(obj_type, ()):
            return False
        narrowing = R.TOKEN_NARROWING.get(obj_type)
        if narrowing is not None and not _ref(
                R.fact(narrowing), obj_type, user, row, ctx, loaded, token=token):
            return False
    rule = R.ROW_RULES[obj_type][feature]
    verdict = _verdict(rule, user, kind, active, ctx, token)
    life_frozen = (False if rule.bound is None
                   else B.frozen(rule.bound, _scope(kind, active).status))
    return bool(
        verdict is not B.Bound.DENY
        and not life_frozen
        and row_feature_enabled(obj_type, feature, kind)
        and _ref(rule.row, obj_type, user, row, ctx, loaded,
                 direct=verdict is B.Bound.DIRECT, token=token))


# ── 引擎与参考求值器 ──────────────────────────────────────────────────

def test_every_row_type_has_row_states():
    """每一个登记了的类型都有行状态生成器(新类型登记进 ``ROW_RULES`` 时
    在这里补;没有的话下面两条网格用例对它无从验起)。"""
    assert not (set(R.ROW_RULES) - set(_STATES)), sorted(
        set(R.ROW_RULES) - set(_STATES))


@pytest.mark.parametrize("obj_type", sorted(R.ROW_RULES))
def test_engine_matches_the_reference_evaluator(obj_type):
    """三类容器 × 活动 / 归档 × 全部主体(JWT 与两种令牌形态)× 全部行状态:
    ``row_caps.evaluate`` 与参考求值器逐格一致(含归档;归档那几格同时钉住
    「生命周期读表 C」,令牌那几格钉住主体类型收窄与 JWT 专属位)。"""
    problems = []
    for kind, pid in KINDS.items():
        for active in (True, False):
            for user, _role, token, ctx in _subjects(kind, obj_type):
                for row, loaded in _states(obj_type, pid, user):
                    got = row_caps.evaluate(
                        _as_actor(user, token), obj_type, row,
                        project=_scope(kind, active),
                        ctx=AuthzContext(**ctx), loaded=loaded)
                    for feature in R.ROW_RULES[obj_type]:
                        want = _reference(obj_type, feature, user, kind, active,
                                          row, loaded, ctx, token)
                        if got[feature] != want:
                            problems.append((kind, active, user.role,
                                             bool(token), feature,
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


def _mirrors_the_bound(rule, kind: str) -> bool:
    """行级授权条件是不是上界在这个容器里那一格的镜像:含表 B 谓词(表 B 与
    表 C 的谓词同名同义),或**该格**里有裸的行级管辖(整个备选项只有 ``row``:
    那一格把「谁」整个交给行条件判)。这两种位上,上界与行条件该同宽。其余的位
    (未吊销、待接任本人这类纯行事实的条件)与上界各管一轴,只要求上界不比行
    条件窄。

    按**容器逐格**看,不看「任一容器含行级管辖」:同一个键在不同容器的格型
    可以不同(``integration.subscription.manage``:私有空间 ``o``、普通项目
    ``row``),行条件只是行级那一段的求值,不负责复述纯谓词格里的「谁」。带
    前置谓词的行级备选项(``execution.cancel`` 普通项目的 ``mem ∧ row``)同理:
    格里另有一层项目级的「谁」,与行条件各管一轴 —— 发起人被移出项目后仍满足
    「发起人本人」,拦他的是上界。"""
    if rule.row is None:
        # 行级授权条件留空的位(上界不含行级管辖的三类项目配置行):资格由
        # 上界判尽,行条件是空的,没有东西可与上界互为镜像 —— 反方向无从比起
        return False
    if any(leaf[0] == "table_b" for leaf in _leaves(rule.row)):
        return True
    return rule.bound is not None and any(
        alt == (B.ROW,) for alt in B.TABLE_C[rule.bound].cells[kind])


def _sees(obj_type: str, user, kind: str, ctx) -> bool:
    """主体看得到这个容器里的行吗:表 B 的 ``read`` 谓词(与统一门的可见性步
    同源 —— 私有空间属主、公共库全员、普通项目成员)。可见性是每道门的第一步,
    不在表 C 的格里;没有登记 ``read`` 动词的类型(令牌、申请、项目配置行)
    不看这一步。``read`` 的三个谓词都不看行上是谁,拿任一行判即可。"""
    if "read" not in TABLE_B.get(obj_type, {}):
        return True
    return can_pure(user, obj_type, "read", _Row(KINDS[kind], user.id), **ctx)


def test_upper_bound_and_row_condition_agree_on_who_can_qualify():
    """类型开关打开的容器上,对每个主体:上界不拒绝(且看得到行)⇒ 存在该主体能
    满足的行状态(上界比行条件窄会收回现有合法权限)。行级授权条件是上界的
    镜像的位(表 B 谓词,或上界含行级管辖)再加反方向:不拒绝 ⇔ 存在可满足的
    行状态(上界比行条件宽说明键登记错了)。其余的位上界与行条件各管一轴,
    上界可以有意比行条件窄 —— 接任是例子(方案 §4.6):行条件「待接任本人」
    被降级的人也满足,拦他的是上界 ``token.hold``。``ROW``(待行级判断)算
    不拒绝 —— 它的意思正是「看行」。

    上界那一侧先按「看得到这一行」收一遍:行级格本就不判谁看得到(被移出
    项目的人对订阅面的上界不拒绝,可他连行都看不到,端点的读门回 404)——
    不收这一遍,行条件里登记的可见性(表 B ``read``)会被误报成「上界放行却
    没有可满足的行状态」。"""
    problems = []
    for obj_type, bits in R.ROW_RULES.items():
        for feature, rule in bits.items():
            for kind, pid in KINDS.items():
                if not row_feature_enabled(obj_type, feature, kind):
                    continue
                # 只看 JWT:令牌主体另有一层收窄,与上界 / 行条件的对齐无关
                for user, role, _token, ctx in _subjects(kind, obj_type):
                    if _token is not None:
                        continue
                    verdict = _verdict(rule, user, kind, active=True, ctx=ctx)
                    reachable = any(
                        _ref(rule.row, obj_type, user, row, ctx, loaded,
                             direct=verdict is B.Bound.DIRECT)
                        for row, loaded in _states(obj_type, pid, user))
                    not_denied = (verdict is not B.Bound.DENY
                                  and _sees(obj_type, user, kind, ctx))
                    if not_denied and not reachable:
                        problems.append(
                            (obj_type, feature, kind, user.role, role,
                             verdict.value, reachable, "上界放行却没有可满足的行状态"))
                    if (_mirrors_the_bound(rule, kind)
                            and not not_denied and reachable):
                        problems.append(
                            (obj_type, feature, kind, user.role, role,
                             verdict.value, reachable, "上界拒绝而行条件可满足"))
    assert not problems, "\n".join(map(str, problems[:8]))


# ── 主体类型收窄与 JWT 专属位 ─────────────────────────────────────────

def test_token_narrowing_and_jwt_only_name_registered_types_and_bits():
    """两份登记引用的类型与位都要在 :data:`ROW_RULES` 里(校验器对部分的登记
    表跳过没出现的类型,全表的一致性由这里钉)。收窄的事实要对着行认出令牌
    —— 它就是收窄的全部依据。"""
    assert set(R.TOKEN_NARROWING) <= set(R.ROW_RULES)
    assert set(R.JWT_ONLY) <= set(R.ROW_RULES)
    for obj_type, features in R.JWT_ONLY.items():
        assert features <= set(R.ROW_RULES[obj_type]), (obj_type, features)
    for obj_type, name in R.TOKEN_NARROWING.items():
        # 收窄的事实要能只看行就认出令牌(它是收窄的全部依据)
        assert name in R.SUBJECT_FACTS, (obj_type, name)
        assert name in row_caps._FACT_READERS[obj_type], (obj_type, name)
        assert R.ROW_RULES[obj_type].keys() - R.JWT_ONLY.get(obj_type, frozenset()), (
            obj_type, "位全是 JWT 专属,令牌没有位可落")


@pytest.mark.parametrize("obj_type, feature", sorted(
    (obj_type, feature)
    for obj_type, features in R.JWT_ONLY.items() for feature in features))
def test_a_token_principal_never_gets_a_jwt_only_bit(obj_type, feature):
    """只收 JWT 的位:即使令牌注册了这一行(收窄放行),位仍是假。"""
    user = PLAIN_U
    token = _TOKENS["personal"]
    for kind, pid in KINDS.items():
        if not row_feature_enabled(obj_type, feature, kind):
            continue
        for row, loaded in _states(obj_type, pid, user):
            if row.token_id != token.id or getattr(row, "removed_at", None) is not None:
                continue
            ctx = AuthzContext(project_roles={NORMAL: "admin"},
                               private_project_ids=frozenset({pid}),
                               public_project_id=PUBLIC)
            got = row_caps.evaluate(_as_actor(user, token), obj_type, row,
                                    project=_scope(kind, True), ctx=ctx,
                                    loaded=loaded)
            assert got[feature] is False, (kind, row, got)


def test_a_token_principal_only_sees_rows_it_registered():
    """令牌收窄:不是本令牌注册的模板,位整体为假;注册的那一枚上只有改 / 删 /
    执行三个位可能为真(其余都是 JWT 专属位,收窄放行了也恒假)。"""
    token = _TOKENS["personal"]
    ctx = AuthzContext(project_roles={NORMAL: "member"},
                       private_project_ids=frozenset(), public_project_id=PUBLIC)
    foreign = _Template(NORMAL, PLAIN_U, removed=False, mine=True,
                        platform=False, token_id=token.id + 1)
    own = _Template(NORMAL, PLAIN_U, removed=False, mine=True,
                    platform=False, token_id=token.id)
    stranger = row_caps.evaluate(_as_actor(PLAIN_U, token), "integration_template",
                                 foreign, project=_scope("normal", True), ctx=ctx)
    assert stranger == dict.fromkeys(R.ROW_RULES["integration_template"], False)
    got = row_caps.evaluate(_as_actor(PLAIN_U, token), "integration_template",
                            own, project=_scope("normal", True), ctx=ctx,
                            loaded={"holder_subscribed": True})
    assert {f for f, on in got.items() if on} == {"edit", "delete", "run"}
    assert not set(R.ROW_RULES["integration_template"]) - R.JWT_ONLY[
        "integration_template"] - {"edit", "delete", "run"}
    # 令牌的属主自己(JWT)看同一行:订阅面的位与「只解绑」也在,收窄对他不适用
    mine = row_caps.evaluate(PLAIN_U, "integration_template", own,
                             project=_scope("normal", True), ctx=ctx,
                             loaded={"holder_subscribed": True})
    assert {f for f, on in mine.items() if on} == {
        "edit", "unbind", "delete", "run", "subscribe", "pause", "unsubscribe",
        "resume"}
