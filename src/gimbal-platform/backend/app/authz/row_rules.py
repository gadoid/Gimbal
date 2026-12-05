"""行能力位的登记(授权体系实现方案 §3.6):上界与行级授权条件分开登记。

    行能力位 = 上界非拒绝(表 C:DIRECT 或 ROW)
            ∧ 行级授权条件(该动作的完整条件,始终求值)
            ∧ 主体类型收窄(令牌只操作本令牌注册或发起的行)
            ∧ 类型开关(policies.ROW_FEATURES)

这里按对象类型、按位登记前两项。**改一格就是一次产品决定**:先改方案
§3.6 的表并评审,再同步这里与 ``tests/authz_expected.yaml`` 的
``row_rules`` 段(人工审定快照),两边对拍不一致即红。

登记先行,不改求值:``services/row_caps.evaluate`` 今天仍按手写谓词算,
上界并入求值是第 2 期的事。在此之前登记是否属实由
``tests/test_authz_row_rules.py`` 钉住 —— 行级授权条件与现行求值逐格
一致;类型开关打开的容器上,上界不拒绝的主体恰是能被某个行状态满足的
主体。

行级授权条件只有三种来源:表 B 谓词(:func:`table_b`)、行事实
(:func:`fact`,清单见 :data:`ROW_FACTS`)、两者的合取(:func:`both`)。
:func:`by_side` 按行所在的那一侧取条件(公共副本 / 原件),每一侧仍是这
三种来源。

按对象类型分别登记:位名相同,条件可以不同 —— 场景集没有 ``copy`` 动词,
复制过读闸。引用的表 B 动词必须在该对象类型下已登记,否则导入即抛错
(求值器今天遇到未登记的动词同样是即刻 ``KeyError``,不会静默拒绝)。
"""
from __future__ import annotations

from typing import Any, NamedTuple

from ..routers._ownership import TABLE_B
from .behaviors import TABLE_C

#: 行事实(方案 §3.6 行事实清单 —— 全仓只此一张)。场景 / 场景集这一族用到
#: 前三个;``has_original`` 是对清单的补充:无原件的存量公共行,下架无对象可回。
#: ``registered_token`` 是令牌主体的行归属(§3.9 / §4.8:令牌身份不进表 C,以
#: 行事实进入行级授权条件,叠在人或负责人的项目资格之上)—— 集成模板上今天
#: 由 ``routers/integration._token_owns`` 求值;行能力位的求值器
#: (``services/row_caps``)还没接这一类对象,随第 2 期扩展。
ROW_FACTS: dict[str, str] = {
    "row_owner": "行属主本人(owner_id 等于主体 id)",
    "has_public_copy": "原件已有公共副本",
    "has_original": "公共行有原件(forked_from_id 非空)",
    "registered_token": "行由主体的这枚令牌注册(行的 token_id 等于主体的 "
                        "token_id;已软删的行不算)",
}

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


def by_side(public_copy: Cond, original: Cond) -> Cond:
    """按行所在的那一侧取条件:行本身是公共副本(在公共项目里)用
    ``public_copy``,原件用 ``original``。"""
    return ("by_side", public_copy, original)


class RowRule(NamedTuple):
    bound: str      # 项目级上界:表 C 的行为键
    row: Cond       # 行级授权条件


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


def _validate(rules: dict[str, dict[str, RowRule]]) -> None:
    """登记的引用完整性:上界是表 C 的键,表 B 动词在该对象类型下已登记,
    行事实在清单里,条件的形状认得。任何一处不成立即刻 ``ValueError``
    (导入时对 :data:`ROW_RULES` 执行一次)。"""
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
        elif tag in ("and", "by_side") and len(rest) == 2:
            check(obj_type, rest[0])
            check(obj_type, rest[1])
        else:
            raise ValueError(f"行能力位 {obj_type}: 无法识别的行级授权条件:{cond!r}")

    for obj_type, bits in rules.items():
        for feature, rule in bits.items():
            if rule.bound not in TABLE_C:
                raise ValueError(
                    f"行能力位 {obj_type}.{feature}: 表 C 未登记:{rule.bound}")
            check(obj_type, rule.row)


_validate(ROW_RULES)
