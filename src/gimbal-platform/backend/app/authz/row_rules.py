"""行能力位的登记(授权体系实现方案 §3.6):上界与行级授权条件分开登记。

    行能力位 = 上界非拒绝(表 C:DIRECT 或 ROW)
            ∧ 行级授权条件(该动作的完整条件,始终求值)
            ∧ 主体类型收窄(令牌只操作本令牌注册或发起的行)
            ∧ 只收 JWT 的位(JWT_ONLY:令牌主体恒假)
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

执行记录(方案 §4.6)与别的类型同形地登记在这里,但**先定域,再求值**:上界
所读的项目由定域函数给(个人域没有项目,读表 C 的「无项目」列;重跑读目标
当前所在的项目),所以它不走 ``services/row_caps.attach``,而由
``services/execution_access`` 按域调同一个位的求值(``services/row_caps.bit``)。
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
#: ``bound_direct`` / ``project_admin`` 是内置事实(主体 × 项目的关系,不是行上
#: 的列):前者 = 主体直接命中该位的上界、非经行级管辖;后者 = 主体是项目管理员。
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
    "not_removed": "集成模板未软删(removed_at 为空;已软删的行对谁都不存在)",
    "holder_subscribed": "主体对这枚集成模板有一份自己的订阅"
                         "(订阅行的 holder_id 等于主体 id)",
    "initiated_token": "这条执行由主体的这枚令牌发起(行的 token_id 等于主体的 "
                       "token_id;只对令牌主体有意义)",
    "initiator_self": "主体是这条执行的发起人:令牌 = 发起的那一枚(token_id 相等);"
                      "JWT = 行的 owner_id 是本人(发起时写入的就是令牌的属主)",
    "target_scenario_exists": "场景来源的执行:目标场景仍在(跨行事实,由执行面"
                              "批量装载 —— 重跑按目标当前所在的项目求上界,"
                              "场景已删就无处可判)",
    "subscription_confirmed": "集成来源的执行:主体对这条执行所指的模板有一份"
                              "已确认的订阅(持有人本人,指纹非空;跨行事实,"
                              "由执行面批量装载)",
    "config_unreferenced": "账户组合没有被任何执行配置引用(configReferenceCount 为 0;"
                           "跨行事实,由组合面批量装载 —— 改造计划 S09 评审项,"
                           "用户 2026-12-30 拍板:被配置引用的组合归配置管理)",
    "project_admin": "主体是行所属项目的项目管理员(表 B 谓词 pad;私有空间 = 属主)—— "
                     "内置事实,给上界那一格不是 pad 的键写「或是项目管理员」备选用",
}

#: 对着行区分主体的行事实(方案 §3.6 行事实清单:属主、令牌、发起人、持有人、
#: 申请人)。方案 9.2「行级授权条件不得留空」的后半句:含行级管辖的位须引用
#: 其一,或引用表 B 谓词。
SUBJECT_FACTS: frozenset[str] = frozenset({
    "row_owner",
    "registered_token",
    "pending_holder_self",
    "applicant_self",
    "holder_subscribed",
    "initiated_token",
    "initiator_self",
    "subscription_confirmed",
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
_ALIVE = fact("not_removed")
#: 「我的那份订阅」上的动作(立即执行、暂停、退订、启动):未软删,模板对我
#: 可见,我在它下面有一份自己的订阅。可见性一并写进来 —— 这两个键在普通项目
#: 是行级格,上界不判谁看得到(被移出项目的人可能还留着订阅行)
_MY_SUBSCRIPTION = both(_ALIVE, both(table_b("read"), fact("holder_subscribed")))
#: 账户组合的「改 / 换默认」(改造计划 S09 评审项;用户 2026-12-30 拍板收紧;
#: 台账 §3.201):参与者组合只给项目配置引用,跟着项目默认配置进所有人的生效
#: 映射 —— 被执行配置引用之后,改它等于改配置,归项目管理员。上界 ``content.write``
#: 不动(没被引用的照旧可写角色可改),行级条件写「没被引用 ∨ 项目管理员」:
#: 成员改得了组合却改不了配置,是 S07(§3.198)留下的不对称
_COMBO_EDIT = either(fact("config_unreferenced"), fact("project_admin"))

#: 主体类型收窄(方案 §3.6 公式的第三项):令牌主体只能操作本令牌注册或发起
#: 的行。对象类型 → 行事实;非用户主体在该类型的**每一位**上另加这个事实
#: (用户主体不加)。求值在 ``services/row_caps``。
TOKEN_NARROWING: dict[str, str] = {
    "integration_template": "registered_token",
    "execution": "initiated_token",
}

#: 只收 JWT 的动作(端点入口就不收令牌,或令牌调了必 403):对象类型 → 位名。
#: 令牌主体在这些位上恒假 —— 否则位为真而端点拒绝。订阅面是 ``CurrentUser``
#: 入口;fork / 转为平台模板 / 转移维护者是人工治理动作,令牌一律 404;解绑
#: 令牌必须由 JWT 管理者做(令牌解绑自己 403)。执行的删除与重跑端点只认 JWT。
JWT_ONLY: dict[str, frozenset[str]] = {
    "integration_template": frozenset({
        "unbind", "subscribe", "fork", "platformize", "transfer",
        "pause", "unsubscribe", "resume"}),
    "execution": frozenset({"delete", "rerun"}),
}


#: 对象类型 → 位 → 登记(与 ``policies.ROW_FEATURES`` 的键逐一对应)
ROW_RULES: dict[str, dict[str, RowRule]] = {
    "scenario": {
        "edit":           RowRule("content.write", table_b("write")),
        "schemes":        RowRule("project.read", _READ),
        "run":            RowRule("execute", table_b("run")),
        "export":         RowRule("project.read", _READ),
        "exportByScheme": RowRule("project.read", _READ),
        # 复制的源侧只看 copy;目标侧另算目标项目(创建门),不设
        # 「在本项目复制」位 —— 候选目标由目标项目的 content.create 列出
        "copy":           RowRule("project.read", table_b("copy")),
        # 分享:私有空间属主直接命中 project.read,但仍须是行属主本人;
        # 协作项目由类型开关关闭(内容随项目授权)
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
    # setAdhoc(第五步 5-1):临时调用授予开关,签发类同档。
    "project_token": {
        "renew":        RowRule("token.manage", fact("unrevoked")),
        "regenerate":   RowRule("token.manage", fact("unrevoked")),
        "rescope":      RowRule("token.manage", fact("unrevoked")),
        "setCallback":  RowRule("token.manage", fact("unrevoked")),
        "rotateSecret": RowRule("token.manage", fact("unrevoked")),
        "setAdhoc":     RowRule("token.manage", fact("unrevoked")),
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
    # 账户组合:改 / 换默认看有没有被配置引用(``_COMBO_EDIT``);删除照旧 ——
    # 被方案 / 配置引用的组合删不掉是资源态,不进位(位仍为真,端点回 409)
    "account_combo": {
        "edit":       RowRule("content.write", _COMBO_EDIT),
        "delete":     RowRule("content.delete", None),
        "setDefault": RowRule("content.write", _COMBO_EDIT),
    },
    # 集成模板(方案 §4.6,授权体系切片 2b)。逐位的容器开关在
    # ``policies.ROW_FEATURES``:执行 / 订阅与暂停、启动只在私有空间和普通项目
    # (公共模板是纯目录,禁直跑、禁订阅;退订在公共库另开一格 —— 建模板时
    # 播的与历史遗留的订阅行,持有人退得掉);fork、转为平台模板、转移维护者只对
    # 公共模板成立。四个订阅面的位说的是「我的那份订阅」(跨行事实
    # holder_subscribed,由 attach 批量装载),并带可见性与未软删 ——
    # ``integration.subscription.manage`` 在普通项目是裸的行级格,上界不判
    # 「谁看得到」:被移出项目却还留着订阅行的人,端点的读门回 404,位不能
    # 为真。强制暂停原因、在飞执行、尚未完成确认是资源态,不进位(端点回
    # 409 / 幂等)。「只解绑」是第 1 期出口裁定补的收缩键
    # ``integration.unbind``(归档后仍可做),单列一位。
    "integration_template": {
        "edit":        RowRule("integration.manage", both(_ALIVE, table_b("write"))),
        "unbind":      RowRule("integration.unbind", both(_ALIVE, table_b("write"))),
        "delete":      RowRule("integration.manage", both(_ALIVE, table_b("delete"))),
        "run":         RowRule("integration.subscribe", _MY_SUBSCRIPTION),
        "subscribe":   RowRule("integration.subscribe", _ALIVE),
        "fork":        RowRule("project.read", _ALIVE),
        "platformize": RowRule("public.govern", _ALIVE),
        "transfer":    RowRule("content.transfer",
                               both(_ALIVE, table_b("transfer"))),
        "pause":       RowRule("integration.subscription.manage", _MY_SUBSCRIPTION),
        "unsubscribe": RowRule("integration.subscription.manage", _MY_SUBSCRIPTION),
        "resume":      RowRule("integration.subscribe", _MY_SUBSCRIPTION),
    },
    # 执行记录(方案 §4.6「执行记录」,授权体系切片 2b ⑥)。求值与写点在
    # services/execution_access —— **先定域,再求值**,上界所读的项目由定域给:
    # 项目域 = 原执行所在的项目;个人域(无项目的执行)没有项目,读表 C 的
    # 「无项目」列;定位失败、项目在删除流程中一律为假。取消 / 删除的完整条件
    # =「发起人本人 ∨ 直接命中上界」:普通项目的格是「项目管理员 ∨ 成员且发起人
    # 本人」(D5)—— 项目管理员直接命中,成员落进行级管辖、须是发起人本人;私有
    # 空间属主直接命中。个人域的格是裸的 ``row``,直接命中恒假,只剩「发起人
    # 本人」。重跑按**目标当前所在的项目**求上界(上界 = 发起执行:对目标有
    # 当前执行权 ∧ 目标项目 active),不按原执行当初所在的项目:场景来源 = 目标
    # 场景仍在;集成来源 = 我对模板有一份已确认的订阅。状态的前置(未收口才可
    # 取消、终态才可删)是资源态,不进位。
    "execution": {
        "cancel": RowRule("execution.cancel",
                          either(fact("bound_direct"), fact("initiator_self"))),
        "delete":  RowRule("execution.delete",
                           either(fact("bound_direct"), fact("initiator_self"))),
        "rerun":   RowRule("execute", either(fact("target_scenario_exists"),
                                             fact("subscription_confirmed"))),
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
        (有项目级上界时)「直接命中上界」/「项目管理员」那两个内置事实 ——
        没有上界时它们恒真,不算数。"""
        return any(
            leaf[0] == "table_b"
            or (leaf[0] == "fact" and leaf[1] in SUBJECT_FACTS)
            or (leaf[0] == "fact" and leaf[1] in ("bound_direct", "project_admin")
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

    # 主体类型收窄与 JWT 专属位:引用的类型与行事实要存在;令牌收窄的事实要能
    # 对着行认出令牌(它就是收窄的全部依据),JWT 专属位要是登记了的位。
    # ``rules`` 可能是一张部分的登记表(守卫拿它试单个位),没出现的类型跳过;
    # 「全表里两份登记的类型集合一致」由 tests/test_authz_row_rules 钉
    for obj_type, name in TOKEN_NARROWING.items():
        if obj_type not in rules:
            continue
        if name not in ROW_FACTS:
            raise ValueError(f"主体类型收窄 {obj_type}: 未登记的行事实:{name!r}")
        if name not in SUBJECT_FACTS:
            raise ValueError(
                f"主体类型收窄 {obj_type}: 行事实 {name!r} 不对着行区分主体")
    for obj_type, features in JWT_ONLY.items():
        if obj_type not in rules:
            continue
        unknown = features - rules[obj_type].keys()
        if unknown:
            raise ValueError(f"JWT 专属位 {obj_type}: 未登记的位:{sorted(unknown)}")
    # 收窄与 JWT 专属不能互相抵消:登记了令牌收窄的类型,位不能全是 JWT 专属
    # —— 那样令牌主体在这个类型上没有任何位可落,收窄成了空话
    for obj_type in TOKEN_NARROWING:
        if obj_type in rules and JWT_ONLY.get(obj_type, frozenset()) >= rules[obj_type].keys():
            raise ValueError(
                f"主体类型收窄 {obj_type}: 位全是 JWT 专属,令牌没有位可落")


_validate(ROW_RULES)
