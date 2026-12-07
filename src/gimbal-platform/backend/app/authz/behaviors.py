"""表 C:项目级上界(授权体系实现方案 §3.4–§3.5)。

回答的是「这个主体在这个项目里,有没有资格做这一类事」。每个行为键 ×
三类容器登记一组备选项,备选项是谓词的合取,格是备选项的析取。格值是
2026-12-04 拍板后的终值(§十二),**改一格就是一次产品决定**:先改方案
§3.4 的表并评审,再同步这里与 ``tests/authz_expected.yaml`` 的
``table_c`` 段(人工审定快照),两边对拍不一致即红。

谓词(缩写同表 B):``o`` 私有空间属主、``mem`` 普通项目任意成员、``con``
可写角色、``pad`` 项目管理员、``pr`` 公共库读者、``pa`` 公共库 ∧ 平台
能力 ``ops.write``。另有两类合取项:``row`` 行级管辖(前置谓词命中后交
给行级授权条件;在项目级投影里恒假),以及表 A 的能力名(平台角色只经
表 A 读取,只出现在 ``project.delete`` 普通项目列)。

**上界求值返回三态,不返回布尔**:纯 ``row`` 格在投影里为假,在行上是
「待行级判断」;``pa ∨ row`` 格要区分「直接命中 ``pa``」与「落进行级
判断」。三态只在求值器与几个生成函数之间流转(``project_behaviors``、
:func:`row_allowed`、:func:`upper`、门里的 ``permits``),业务代码不接触它
(守卫 ``test_bound_stays_inside_the_authz_package``)。

生命周期(§3.5)按动作逐个登记:读档不冻结;扩张档仅 active;收缩档
active 与 archived。``deleting`` / ``delete_failed`` 两态管理面封闭,
由删除管线接管,矩阵不逐行重复 —— 这两态下除读档外一律冻结。
``project_behaviors()`` 算投影、``require_project()`` 做闸,读的是同一
份登记。

「无项目」列(§3.4 第四列,只放执行键)在此登记、随快照审定;求值见
:func:`bound` 的个人域分支(授权体系切片 2b ⑥):无项目的执行没有项目生命
周期,也没有项目管理员这一层,上界只读这一列。
"""
from __future__ import annotations

from enum import Enum
from typing import Any, NamedTuple

from ..models.project import Project, ProjectMember
from ..routers._ownership import CAPABILITIES, is_row_owner_id
from .subjects import TOKEN_PERSONAL

# 谓词 → 判定依据(只看关系事实;容器类型由取格那一步定);``row`` 与表 A
# 能力名另算
PREDICATES: frozenset[str] = frozenset({"o", "mem", "con", "pad", "pr", "pa"})
ROW = "row"
PLATFORM_CAPABILITY_IN_PA = "ops.write"     # ``pa`` 读的那一个表 A 能力

NONE = "—"                                  # 该容器不开放此行为
#: 「无项目」列的取值(§3.4 第四列):交给行级授权条件 / 仅个人令牌 / 不开放
PERSONAL_TOKEN_ONLY = "personal_token_only"
_NO_PROJECT_TERMS = frozenset({NONE, ROW, PERSONAL_TOKEN_ONLY})


class Life(Enum):
    """生命周期档(§3.5):值即「可做的状态」的口径。"""

    READ = "read"
    EXPAND = "expand"
    SHRINK = "shrink"
    ONLY_ACTIVE = "only_active"
    ONLY_ARCHIVED = "only_archived"
    ACTIVE_AND_ARCHIVED = "active_and_archived"


_ACTIVE, _ARCHIVED = Project.STATUS_ACTIVE, Project.STATUS_ARCHIVED
_LIFE_OK: dict[Life, frozenset[str]] = {
    Life.READ: frozenset(Project.STATUSES),
    Life.EXPAND: frozenset({_ACTIVE}),
    Life.SHRINK: frozenset({_ACTIVE, _ARCHIVED}),
    Life.ONLY_ACTIVE: frozenset({_ACTIVE}),
    Life.ONLY_ARCHIVED: frozenset({_ARCHIVED}),
    Life.ACTIVE_AND_ARCHIVED: frozenset({_ACTIVE, _ARCHIVED}),
}


class Bound(Enum):
    DIRECT = "direct"     # 主体命中某个谓词合取项
    ROW = "row"           # 未命中谓词,但格里有行级管辖且前置谓词命中
    DENY = "deny"         # 两者皆否


#: 一个格:备选项的元组;每个备选项是合取项(谓词名 / ``row`` / 表 A 能力名)的元组
Cell = tuple[tuple[str, ...], ...]


class Behavior(NamedTuple):
    key: str
    cells: dict[str, Cell]        # 容器类型(kind)→ 格
    no_project: str               # 「无项目」列的登记原文(只放执行键)
    life: Life


class ProjectScope(NamedTuple):
    """一个定位成功的项目。求值只读容器的 ``id`` / ``kind`` / ``owner_id``
    (以及投影步的 ``status``),不要求是 ORM 实例。"""

    project: Any


class PersonalScope(NamedTuple):
    """无项目的执行(个人域,§4.6):没有项目,也就没有项目生命周期与项目管理员
    这一层,上界读表 C 的「无项目」列。只能由执行定域函数在确认是临时调用且
    项目双键为空之后给出 —— 「项目为空」既可能是临时调用,也可能是定位失败,
    不能由空值推断。"""


#: 个人域的作用域(单例:它没有字段)
PERSONAL = PersonalScope()


# 登记表:键 | 私有空间 | 公共库 | 普通项目 | 无项目 | 生命周期。
# 与方案 §3.4 的表逐行对应(那边的 `pad D1` 等标记是裁定出处,格值即此处)。
_SPEC: tuple[tuple[str, str, str, str, str, str], ...] = (
    # ── 容器 ──
    ("project.read",             "o",    "pr",             "mem",               "—",                     "read"),
    ("project.update",           "o",    "—",              "pad",               "—",                     "expand"),
    ("project.settings",         "o",    "—",              "pad",               "—",                     "expand"),
    ("project.archive",          "o",    "—",              "pad",               "—",                     "only_active"),
    ("project.restore",          "o",    "—",              "pad",               "—",                     "only_archived"),
    ("project.delete",           "o",    "—",              "pad ∧ ops.write",   "—",                     "active_and_archived"),
    ("project.transfer",         "o",    "—",              "—",                 "—",                     "only_active"),
    # ── 授权 ──
    ("member.read",              "—",    "—",              "mem",               "—",                     "read"),
    ("member.manage",            "—",    "pa",             "pad",               "—",                     "expand"),
    # 自助退出(方案 §十二 D9,授权体系切片 2a):成员本人可退,不要求
    # member.manage;末位保护是行级的事,登记在表 D。成员移除维持扩张档
    # (§3.5:归档是可完整恢复的快照,人员离开靠停用账号处置)
    ("member.leave",              "—",    "—",              "mem",               "—",                     "expand"),
    ("promotion.request",        "o",    "—",              "con",               "—",                     "expand"),
    ("promotion.approve",        "—",    "—",              "pad",               "—",                     "expand"),
    ("promotion.reject",         "—",    "—",              "pad",               "—",                     "shrink"),
    # ── 秘密 ──
    ("token.read",               "—",    "—",              "pad",               "—",                     "read"),
    ("token.manage",             "—",    "—",              "pad",               "—",                     "expand"),
    ("token.revoke",             "—",    "—",              "pad",               "—",                     "shrink"),
    ("token.hold",               "—",    "—",              "pad",               "—",                     "expand"),
    ("token.holder.decline",     "—",    "—",              "row",               "—",                     "shrink"),
    ("credential.read",          "—",    "—",              "mem",               "—",                     "read"),
    ("credential.manage",        "—",    "—",              "pad",               "—",                     "expand"),
    # ── 配置 ──
    ("carry.read",               "o",    "pr",             "mem",               "—",                     "read"),
    ("carry.write",              "o",    "pa",             "pad",               "—",                     "expand"),
    ("carry.batch.manage",       "o",    "pa",             "pad",               "—",                     "expand"),
    ("exec_config.manage",       "o",    "—",              "pad",               "—",                     "expand"),
    # ── 内容 ──
    ("content.create",           "o",    "—",              "con",               "—",                     "expand"),
    ("content.write",            "o",    "row",            "con",               "—",                     "expand"),
    ("content.delete",           "o",    "row ∨ pa",       "con",               "—",                     "expand"),
    ("content.publish",          "o",    "row",            "pad",               "—",                     "expand"),
    ("content.unpublish",        "o",    "row ∨ pa",       "pad",               "—",                     "expand"),
    ("content.transfer",         "—",    "row ∨ pa",       "—",                 "—",                     "read"),
    # ── 执行 ──(无项目列见 §3.4 第四列;发起规则由主体类型表 §3.9 规定)
    ("execute",                  "o",    "—",              "mem",               "personal_token_only",   "expand"),
    ("execution.cancel",         "o",    "—",              "pad ∨ (mem ∧ row)", "row",                   "shrink"),
    ("execution.delete",         "o",    "—",              "pad ∨ (mem ∧ row)", "row",                   "expand"),
    # ── 集成 ──
    ("integration.create",       "o",    "row",            "con",               "—",                     "expand"),
    ("integration.manage",       "o",    "row",            "con",               "—",                     "expand"),
    ("integration.unbind",       "o",    "row",            "con",               "—",                     "shrink"),
    ("integration.subscribe",    "o",    "—",              "mem",               "—",                     "expand"),
    ("integration.subscription.manage", "o", "row",       "row",               "—",                     "shrink"),
    # ── 平台 ──
    ("public.govern",            "—",    "pa",             "—",                 "—",                     "read"),
)


def _cell(text: str, key: str) -> Cell:
    """格的写法 → 结构:备选项以「∨」分隔,合取项以「∧」分隔;括号只是
    可读性(析取优先级本就低于合取)。未登记的谓词名是编码错误,即刻抛错。"""
    text = text.strip()
    if text == NONE:
        return ()
    allowed = PREDICATES | {ROW} | set(CAPABILITIES)
    alternatives = []
    for alt in text.split("∨"):
        terms = tuple(t.strip() for t in
                      alt.replace("(", " ").replace(")", " ").split("∧"))
        if not terms or any(not t for t in terms):
            raise ValueError(f"表 C {key}: 格的写法不完整:{text!r}")
        unknown = [t for t in terms if t not in allowed]
        if unknown:
            raise ValueError(f"表 C {key}: 未登记的合取项 {unknown}")
        alternatives.append(terms)
    return tuple(alternatives)


def _parse() -> dict[str, Behavior]:
    table: dict[str, Behavior] = {}
    for key, private, public, normal, no_project, life in _SPEC:
        if key in table:
            raise ValueError(f"表 C 重复登记:{key}")
        if no_project.strip() not in _NO_PROJECT_TERMS:
            raise ValueError(f"表 C {key}: 无项目列只认 {sorted(_NO_PROJECT_TERMS)}")
        table[key] = Behavior(
            key=key,
            cells={Project.KIND_PRIVATE: _cell(private, key),
                   Project.KIND_PUBLIC: _cell(public, key),
                   Project.KIND_NORMAL: _cell(normal, key)},
            no_project=no_project.strip(),
            life=Life(life))
    return table


TABLE_C: dict[str, Behavior] = _parse()

#: 含平台角色的格(``pa`` 或表 A 能力名):「键.容器」的集合
PLATFORM_ROLE_CELLS: frozenset[str] = frozenset(
    f"{b.key}.{kind}"
    for b in TABLE_C.values() for kind, cell in b.cells.items()
    if any(t == "pa" or t in CAPABILITIES for alt in cell for t in alt))


def cell_of(key: str, kind: str) -> Cell:
    """键 × 容器类型的格。未登记的键或容器类型即刻 ``KeyError``(与
    ``roles_with`` 同口径),不静默当成「不开放」。"""
    behavior = TABLE_C.get(key)
    if behavior is None:
        raise KeyError(f"表 C 未登记:{key}")
    if kind not in behavior.cells:
        raise KeyError(f"表 C 未登记的容器类型:{kind!r}")
    return behavior.cells[kind]


def hit(term: str, subject: Any, scope: ProjectScope, ctx: Any, *,
        row_owner_id: int | None = None) -> bool:
    """单个合取项是否命中。项目级谓词只看关系事实,行级谓词看属主,
    表 A 能力名看主体的平台角色。

    这里不判容器类型:每个谓词只登记在自己容器的格里(形状不变量,
    ``test_predicates_live_only_in_their_container_kind`` 钉死),取格那
    一步(``cell_of(key, kind)``)已经定了容器。要往别的容器的格里加
    谓词,先在这里给该谓词补上容器判定。"""
    project = scope.project
    if term == "o":
        # 属主比较走 _ownership 的单点(属主比较冻结守卫),不在这里重写
        return is_row_owner_id(subject.id, project)
    if term == "mem":
        return project.id in ctx.project_roles
    if term == "con":
        return ctx.project_roles.get(project.id) in ProjectMember.WRITER_ROLES
    if term == "pad":
        return ctx.project_roles.get(project.id) == ProjectMember.ROLE_ADMIN
    if term == "pr":
        return True                 # 人人都是公共库读者
    if term == "pa":
        return subject.platform_role in CAPABILITIES[PLATFORM_CAPABILITY_IN_PA]
    if term == ROW:
        return row_owner_id is not None and row_owner_id == subject.id
    if term in CAPABILITIES:
        return subject.platform_role in CAPABILITIES[term]
    raise KeyError(f"表 C 未登记的合取项:{term!r}")


def bound(key: str, subject: Any, scope: ProjectScope | PersonalScope,
          ctx: Any) -> Bound:
    """键 × 主体 × 容器的上界求值(三态)。含 ``row`` 的备选项只看前置
    谓词;没有前置谓词的裸 ``row`` 对任何能到达这里的主体都成立。

    个人域(:data:`PERSONAL`,无项目的执行)读「无项目」列:``row`` 交给行级
    授权条件,``personal_token_only`` 只认个人令牌,``—`` 拒绝。"""
    if isinstance(scope, PersonalScope):
        term = TABLE_C[key].no_project
        if term == ROW:
            return Bound.ROW
        if term == PERSONAL_TOKEN_ONLY:
            return (Bound.DIRECT
                    if getattr(subject, "kind", None) == TOKEN_PERSONAL
                    else Bound.DENY)
        return Bound.DENY
    direct = row = False
    for alt in cell_of(key, scope.project.kind):
        if ROW in alt:
            if all(hit(t, subject, scope, ctx) for t in alt if t != ROW):
                row = True
        elif all(hit(t, subject, scope, ctx) for t in alt):
            direct = True
    if direct:
        return Bound.DIRECT
    return Bound.ROW if row else Bound.DENY


def row_allowed(key: str, subject: Any, scope: ProjectScope, ctx: Any, *,
                row_ok: bool) -> bool:
    """行能力位的公式(§3.6):上界非拒绝 ∧ 行级授权条件。

    ``row_ok`` 是行级授权条件求值之后的结果(由调用方按行事实求,这里不看
    行):直接命中上界的不受它约束;落进行级管辖(``ROW``)的看它;拒绝
    (``DENY``)为假。带行级管辖的格 —— 项目级闸无从判起的那一类 —— 要判
    行上的资格就走这里,业务代码不自己解释三态。"""
    verdict = bound(key, subject, scope, ctx)
    if verdict is Bound.DIRECT:
        return True
    return verdict is Bound.ROW and row_ok


def frozen(key: str, status: str) -> bool:
    """生命周期档:该行为键在这个项目状态下是否冻结。状态值不在
    ``Project.STATUSES`` 里是编码错误,即刻抛错。"""
    if status not in Project.STATUSES:
        raise ValueError(f"未知的项目状态:{status!r}")
    return status not in _LIFE_OK[TABLE_C[key].life]


def upper(bound_key: str | None, subject: Any, project: Any,
          ctx: Any) -> tuple[bool, bool, bool]:
    """行能力位的上界那一项,布尔形态(三态不外泄,方案 9.2):依次返回
    「上界非拒绝」「生命周期冻结」「主体直接命中」。第三个是给行级授权条件里
    「或是项目管理员」那个备选用的(内置事实 ``bound_direct``,登记在
    ``row_rules``)。没有项目级上界的位(``bound_key`` 为 ``None``:端点不过
    项目门的动作)恒不拒绝、不冻结、算直接命中。个人域(无项目的执行)上界读
    「无项目」列,没有生命周期,恒不冻结。"""
    if bound_key is None:
        return True, False, True
    if isinstance(project, PersonalScope):
        verdict = bound(bound_key, subject, project, ctx)
        return verdict is not Bound.DENY, False, verdict is Bound.DIRECT
    verdict = bound(bound_key, subject, ProjectScope(project), ctx)
    return (verdict is not Bound.DENY,
            frozen(bound_key, project.status),
            verdict is Bound.DIRECT)


def project_behaviors(subject: Any, project: Any, ctx: Any) -> dict[str, bool]:
    """项目级投影(§3.3):主体在该项目里有资格做的行为键。``DIRECT``
    为真,再按生命周期档冻结;``ROW``(行级管辖)与 ``DENY`` 在这份投影
    里恒假 —— 行上的按钮一律读行能力位。"""
    scope = ProjectScope(project)
    return {
        key: bound(key, subject, scope, ctx) is Bound.DIRECT
        and not frozen(key, project.status)
        for key in TABLE_C}
