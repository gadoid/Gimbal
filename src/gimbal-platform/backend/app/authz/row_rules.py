"""行能力位的登记(授权体系实现方案 §3.6):上界与行级授权条件分开登记。

    行能力位 = 上界非拒绝(表 C:DIRECT 或 ROW)
            ∧ 行级授权条件(该动作的完整条件,始终求值)
            ∧ 主体类型收窄(令牌只操作本令牌注册或发起的行)
            ∧ 类型开关(policies.ROW_FEATURES)
            ∧ 生命周期(上界那个键在表 C 的档,§3.5)

这里按对象类型、按位登记前两项;求值在 ``services/row_caps.evaluate`` ——
登记就是求值的全部依据(授权体系切片 2b 起上界并入求值,此前只登记、由守卫
对拍手写谓词)。**改一格就是一次产品决定**:先改方案 §3.6 / §4.6 的表并
评审,再同步这里与 ``tests/authz_expected.yaml`` 的 ``row_rules`` 段(人工
审定快照),两边对拍不一致即红。

行级授权条件只有三种来源:表 B 谓词(:func:`table_b`)、行事实
(:func:`fact`,清单见 :data:`ROW_FACTS`)、两者的组合:合取(:func:`both`)
与析取(:func:`either`)。:func:`by_side` 按行所在的那一侧取条件(公共
副本 / 原件),每一侧仍是这三种来源。

**行级授权条件始终求值**,与主体走哪条路到达上界无关:直接命中上界的
(平台 admin 的 ``pa``)一样要过它 —— 只是它的条件本来就为真。所以它是
该动作的**完整**条件,「或是项目管理员」这类备选要写进去:内置事实
``bound_direct``(主体直接命中上界、非经行级管辖)就是给这种备选用的,
例:取消执行的「发起人本人 ∨ 项目管理员」。

**不得留空**(方案 9.2):上界在类型开关打开的容器里含行级管辖的位,行级
授权条件不得留空,且须含能区分主体的条件(表 B 谓词,或
:data:`SUBJECT_FACTS` 里的行事实)—— 否则公共库的任何读者都能转移任意
公共模板。上界在这些容器里不含行级管辖的位留空(``None``):资格已由
上界判尽,位 = 上界。端点不过项目门的动作(撤回自己的申请)没有项目级
上界,``bound`` 记 ``None``:资格全在行级授权条件里,同样不得留空,也
不受项目生命周期约束(端点本来就不看)。两类都在导入时校验。

按对象类型分别登记:位名相同,条件可以不同 —— 场景集没有 ``copy`` 动词,
复制过读闸。引用的表 B 动词必须在该对象类型下已登记,否则导入即抛错。
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from ..models.project import Project
from ..policies import row_feature_enabled
from ..routers._ownership import TABLE_B
from .behaviors import ROW, TABLE_C, Cell

#: 行事实(方案 §3.6 行事实清单 —— 全仓只此一张)。只写名字与含义;求值在
#: ``services/row_caps``(读行的读取器,或 ``attach`` 批量装载的跨行事实)。
#: ``has_original`` 是对清单的补充:无原件的存量公共行,下架无对象可回。
#: ``bound_direct`` 是内置事实(主体 × 项目的关系,不是行上的列):主体直接
#: 命中该位的上界、非经行级管辖。
ROW_FACTS: dict[str, str] = {
    "bound_direct": "主体直接命中该位的上界(命中谓词合取项,非经行级管辖)",
    "row_owner": "行属主本人(owner_id 等于主体 id)",
    "has_public_copy": "原件已有公共副本",
    "has_original": "公共行有原件(forked_from_id 非空)",
    "registered_token": "行由主体的这枚令牌注册(行的 token_id 等于主体的 "
                        "token_id;已软删的行不算)",
    "unrevoked": "令牌未吊销(revoked_at 为空)",
    "pending_holder_self": "主体是这枚项目令牌的待接任负责人"
                           "(holder_pending_id 等于主体 id)",
    "pending": "申请还在待审批(status 等于 pending)",
    "applicant_self": "主体是这份申请的申请人(promotion 的 applicant_id、"
                      "join_request 的 user_id 等于主体 id)",
}

#: 对着行区分主体的行事实(方案 §3.6 行事实清单:属主、令牌、发起人、持有人、
#: 申请人)。方案 9.2「行级授权条件不得留空」的后半句:含行级管辖的位须引用
#: 其一,或引用表 B 谓词。
SUBJECT_FACTS: frozenset[str] = frozenset({
    "row_owner",
    "registered_token",
    "pending_holder_self",
    "applicant_self",
})

#: 行级授权条件:嵌套元组,首项是来源(``table_b`` / ``fact`` / ``and`` /
#: ``by_side``)
Cond = tuple[Any, ...]


def table_b(verb: str) -> Cond:
    """表 B 谓词:在该对象类型下求 ``verb``。"""
    return ("table_b", verb)


def fact(name: str) -> Cond:
    """行事实:名字须在 :data:`ROW_FACTS` 里。"""
    return ("fact", name)


def both(left: Cond, right: Cond) -> Cond:
    """两个条件的合取。"""
    return ("and", left, right)


def either(left: Cond, right: Cond) -> Cond:
    """两个条件的析取:该动作的完整条件里的备选(「发起人本人 ∨ 项目管理
    员」)。"""
    return ("either", left, right)


def by_side(public_copy: Cond, original: Cond) -> Cond:
    """按行所在的那一侧取条件:行本身是公共副本(在公共项目里)用
    ``public_copy``,原件用 ``original``。"""
    return ("by_side", public_copy, original)


class RowRule(NamedTuple):
    bound: str | None   # 项目级上界:表 C 的行为键;None = 端点不过项目门
    row: Cond | None    # 行级授权条件;None = 上界不含行级管辖,资格由上界判尽


def eval_cond(cond: Cond | None, *, table_b: Callable[[str], bool],
              fact: Callable[[str], bool], in_public: bool) -> bool:
    """行级授权条件求值:表 B 谓词与行事实由调用方注入(``services/row_caps``
    按行装载事实后求),这里只解释条件的形状。"""
    if cond is None:
        return True
    tag, *rest = cond
    if tag == "either":
        return (eval_cond(rest[0], table_b=table_b, fact=fact, in_public=in_public)
                or eval_cond(rest[1], table_b=table_b, fact=fact, in_public=in_public))
    if tag == "table_b":
        return bool(table_b(rest[0]))
    if tag == "fact":
        return bool(fact(rest[0]))
    if tag == "and":
        return (eval_cond(rest[0], table_b=table_b, fact=fact, in_public=in_public)
                and eval_cond(rest[1], table_b=table_b, fact=fact, in_public=in_public))
    if tag == "by_side":
        side = rest[0] if in_public else rest[1]
        return eval_cond(side, table_b=table_b, fact=fact, in_public=in_public)
    raise KeyError(f"无法识别的行级授权条件:{cond!r}")


_READ = table_b("read")
_UNPUBLISH = by_side(
    both(fact("has_original"), table_b("unpublish")),          # 公共副本侧
    both(fact("has_public_copy"), table_b("publish")))         # 原件侧


#: 对象类型 → 位 → 登记(与 ``policies.ROW_FEATURES`` 的键逐一对应)
ROW_RULES: dict[str, dict[str, RowRule]] = {
    "scenario": {
        "edit":           RowRule("content.write", table_b("write")),
        "schemes":        RowRule("project.read", _READ),
        "run":            RowRule("execute", table_b("run")),
        "export":         RowRule("project.read", _READ),
        "exportByScheme": RowRule("project.read", _READ),
        "copy":           RowRule("project.read", table_b("copy")),
        "copyInProject":  RowRule("content.write",
                                  both(table_b("copy"), table_b("write"))),
        # 分享:任何成员都直接命中 project.read,但仍须是行属主本人
        "share":          RowRule("project.read",
                                  both(_READ, fact("row_owner"))),
        "promote":        RowRule("promotion.request", _READ),
        "publish":        RowRule("content.publish", table_b("publish")),
        "unpublish":      RowRule("content.unpublish", _UNPUBLISH),
        "transfer":       RowRule("content.transfer", table_b("transfer")),
        "delete":         RowRule("content.delete", table_b("delete")),
    },
    # 项目令牌(方案 §4.6):签发类是扩张、吊销是收缩、接任是扩张、拒绝是收缩,
    # 生命周期各读上界那个键的档。行条件里的「未吊销」是方案点名并进位的状态
    # (已吊销的行上这些动作都没有对象);「待接任本人」是行级管辖的资格本身。
    # 接任的上界必须是 token.hold(现任项目管理员),不能写成「待确认负责人
    # 本人」—— 后者是行事实,没有这一层上界,被邀请后遭降级的人也能接任。
    "project_token": {
        "renew":        RowRule("token.manage", fact("unrevoked")),
        "regenerate":   RowRule("token.manage", fact("unrevoked")),
        "rescope":      RowRule("token.manage", fact("unrevoked")),
        "setCallback":  RowRule("token.manage", fact("unrevoked")),
        "rotateSecret": RowRule("token.manage", fact("unrevoked")),
        "rebind":       RowRule("token.manage", fact("unrevoked")),
        "revoke":       RowRule("token.revoke", fact("unrevoked")),
        "accept":       RowRule("token.hold",
                                both(fact("pending_holder_self"), fact("unrevoked"))),
        "decline":      RowRule("token.holder.decline", fact("pending_holder_self")),
    },
    # 两类「申请」行(方案 §4.6「加入申请」= 加入项目申请;加入方式申请是
    # 「私有空间与协作项目补全 · 切片 3」加的同形面,随本切片一并登记)。裁决
    # (批准 / 驳回)的上界是各自的键,批准扩张、驳回收缩,生命周期各读它的档;
    # 撤回 = 申请人本人,端点不过项目门 —— 被移出项目、项目归档之后仍可撤回,
    # 所以没有项目级上界,资格全在行级条件里。「待审批」是方案点名并进位的状态
    # (row_caps 模块说明):已裁决的申请没有对象。
    "promotion": {
        "approve":  RowRule("promotion.approve", fact("pending")),
        "reject":   RowRule("promotion.reject", fact("pending")),
        "withdraw": RowRule(None, both(fact("applicant_self"), fact("pending"))),
    },
    "join_request": {
        # 门 = member.manage(与手动添加成员同键同序),不是 promotion.approve
        "approve":  RowRule("member.manage", fact("pending")),
        "reject":   RowRule("member.manage", fact("pending")),
        "withdraw": RowRule(None, both(fact("applicant_self"), fact("pending"))),
    },
    # 三类「项目配置」行(方案 §4.6):行级授权条件留空 —— 上界在类型开关打开的
    # 容器里不含行级管辖,资格由上界判尽(导入时校验;方案 9.2)。资源态的禁用
    # (账户组合被方案引用、执行配置被绑定)不进位:由端点回 409,前端按行字段
    # 置灰 —— 方案点名「被引用时删除返回 409,位仍为真」。
    "project_credential": {
        "edit":       RowRule("credential.manage", None),
        "delete":     RowRule("credential.manage", None),
        "setDefault": RowRule("credential.manage", None),
        "probe":      RowRule("credential.manage", None),
    },
    "exec_config": {
        "edit":       RowRule("exec_config.manage", None),
        "delete":     RowRule("exec_config.manage", None),
        "setDefault": RowRule("exec_config.manage", None),
    },
    "account_combo": {
        "edit":       RowRule("content.write", None),
        "delete":     RowRule("content.delete", None),
        "setDefault": RowRule("content.write", None),
    },
    "suite": {
        "edit":       RowRule("content.write", table_b("write")),
        "run":        RowRule("execute", table_b("run")),
        # 场景集没有 copy 动词:复制(fork)过读闸
        "copy":       RowRule("project.read", _READ),
        "share":      RowRule("project.read",
                              both(_READ, fact("row_owner"))),
        "promote":    RowRule("promotion.request", _READ),
        "publish":    RowRule("content.publish", table_b("publish")),
        "unpublish":  RowRule("content.unpublish", _UNPUBLISH),
        "transfer":   RowRule("content.transfer", table_b("transfer")),
        "delete":     RowRule("content.delete", table_b("delete")),
    },
}


#: 三类容器(与表 C 的格一一对应)
_KINDS = (Project.KIND_PRIVATE, Project.KIND_PUBLIC, Project.KIND_NORMAL)


def _validate(rules: dict[str, dict[str, RowRule]]) -> None:
    """登记的引用完整性:上界是表 C 的键,表 B 动词在该对象类型下已登记,
    行事实在清单里,条件的形状认得;含行级管辖的位行级授权条件不得留空。
    任何一处不成立即刻 ``ValueError``(导入时对 :data:`ROW_RULES` 执行一次)。"""
    def leaves(cond: Cond) -> list[Cond]:
        tag, *rest = cond
        if tag in ("and", "by_side", "either"):
            return leaves(rest[0]) + leaves(rest[1])
        return [cond]

    def check(obj_type: str, cond: Cond) -> None:
        tag, *rest = cond
        if tag == "table_b" and len(rest) == 1:
            if rest[0] not in TABLE_B.get(obj_type, {}):
                raise ValueError(
                    f"行能力位 {obj_type}: 表 B 未登记:{obj_type}.{rest[0]}")
        elif tag == "fact" and len(rest) == 1:
            if rest[0] not in ROW_FACTS:
                raise ValueError(
                    f"行能力位 {obj_type}: 未登记的行事实:{rest[0]!r}")
        elif tag in ("and", "by_side", "either") and len(rest) == 2:
            check(obj_type, rest[0])
            check(obj_type, rest[1])
        else:
            raise ValueError(f"行能力位 {obj_type}: 无法识别的行级授权条件:{cond!r}")

    def distinguishes(cond: Cond, *, unbounded: bool = False) -> bool:
        """条件里有没有能区分主体的东西:表 B 谓词、对行区分主体的事实,或
        (有项目级上界时)「直接命中上界」那个备选 —— 没有上界时它恒真,
        不算数。"""
        return any(
            leaf[0] == "table_b"
            or (leaf[0] == "fact" and leaf[1] in SUBJECT_FACTS)
            or (leaf[0] == "fact" and leaf[1] == "bound_direct"
                and not unbounded)
            for leaf in leaves(cond))

    def row_governed(cell: Cell) -> bool:
        return any(ROW in alt for alt in cell)

    for obj_type, bits in rules.items():
        for feature, rule in bits.items():
            where = f"行能力位 {obj_type}.{feature}"
            if rule.row is not None:
                check(obj_type, rule.row)
            if rule.bound is None:
                # 端点不过项目门的动作:资格全在行级授权条件里
                if rule.row is None or not distinguishes(rule.row, unbounded=True):
                    raise ValueError(
                        f"{where}: 没有项目级上界,行级授权条件须含能区分主体的条件")
                continue
            if rule.bound not in TABLE_C:
                raise ValueError(f"{where}: 表 C 未登记:{rule.bound}")
            if rule.row is None:
                # 留空只许用在上界不含行级管辖的位上(方案 9.2):看类型开关
                # 打开的那些容器
                open_kinds = [k for k in _KINDS
                              if row_feature_enabled(obj_type, feature, k)]
                if any(row_governed(TABLE_C[rule.bound].cells[k])
                       for k in open_kinds):
                    raise ValueError(
                        f"{where}: 上界 {rule.bound} 含行级管辖,行级授权条件不得留空")
                continue
            governed = any(row_governed(TABLE_C[rule.bound].cells[k])
                           for k in _KINDS)
            if governed and not distinguishes(rule.row):
                raise ValueError(
                    f"{where}: 上界 {rule.bound} 含行级管辖,"
                    "行级授权条件须含能区分主体的条件")


_validate(ROW_RULES)
