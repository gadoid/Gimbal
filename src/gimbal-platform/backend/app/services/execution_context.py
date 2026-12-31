"""生效执行上下文 —— 预检 / 生效预览 / 派发的唯一出处。

2026-12-15 第二轮外部评审 P1-03 与「执行配置解析分散」(台账 §3.100 ④):
「先方案与组合绑定、再取执行配置、再按有效绑定算换用、再解析环境标签、
再定凭证池」这条顺序,此前在预检(run_precheck._precheck_one)、生效预览
(runs.preview_effective_config)与派发(run_dispatcher.dispatch_target)里
各编排一遍,且各喂一套绑定来源 —— 预检只看方案原值,预览是「方案 + 请求」,
页面派发只认请求。右栏临时换绑后预检通过而派发 409,或方案原值跑不了、
右栏修好了预检仍判跑不了,就是这么漂出来的。

本模块只编排叶子(叶子各自的规则不变):``load_choice`` /
``validate_binding_aliases`` / ``combo_base`` + ``pad_bindings`` /
``slot_lookup_overrides`` / ``exec_auth_aliases_of_definition`` /
``resolve_execution_tag`` / ``can_use_project_credentials``。三个入口都从
这里取同一份上下文。

绑定来源由调用面决定、显式传入(规则只在这里写一遍):

* ``request_bindings`` 非 None = 请求自带绑定,**只认请求**(与页面派发
  同款;``{}`` 也是一份明确的不带);
* ``None`` = 请求不带,用调用面铺的 ``base_bindings``(预检的方案原值 /
  预览的方案原值;预览带了绑定的同样只认请求,2026-12-16 第四份评审 P1-02);
* 组合条目永远垫底(面内既有服务键胜出)。

错误口径:执行配置不可加载、绑定别名失效、组合缺失直接抛领域错误 ——
各面按自己的状态码映射,先后顺序即派发原有顺序。标签混拼与凭证来源
可用性**不抛**,带在上下文里由各面在自己原有的位置决定报不报:派发把
凭证来源的检查排在扇出计算之后,在这里抛会改变多错并存时的首错。

本轮只接三个入口(派发限新鲜发起的库场景路径);重跑回放、graph、adhoc
与集成链仍走各自既有的编排,留待第三步「编排与运行」开场收拢。

参与者(映射来源第一步,2026-12-17;台账 §3.108):场景声明的「键 ×
服务 → 标签」在这里按选定的执行配置行折成身份条目,作为 ``slot_map``
的第二个来源(第 ④ 步)。与换用表不同:项目默认行的参与者映射同样生效
(Q05),换用仍只在显式选定时效。步骤引用了却没有映射的标签是缺口
(``participant_gaps``),调用面在自己的位置报(预检未过 / 派发 409 /
预览只展示);声明的标签与登记条目同名直接抛 ``ParticipantLabelClash``
—— 那个名字无从判断是哪一个,下游任何一种猜法都可能跑成别人的身份。

引用组合(第四步第一片,台账 §3.177):配置条目可以引用参与者组合、只存
差异,``load_choice`` 装载时已展开成 ``participants`` —— 这里不吃「引用」
这个概念,解析链一行不动。本模块只补两处:缺口行上点名孤立差异
(``reason: override_orphaned``)与 ``resourceVersion`` 追加组合修订;组合
用不了由装载面抛 ``ExecConfigComboUnusable``,映射同在
:func:`context_error_of`。

请求级的临时调整(第三步第三片,台账 §3.152;Q05):一次发起把某个
「参与者 × 服务」临时指到另一个身份条目(``participant_overrides``),
在 ④b 并进参与者映射 —— 之后没有分叉:取用、圈定、令牌范围比的都是并
进去的最终身份,与执行配置的映射走同一道门;派发时随换算表冻结进快照,
重跑按首发快照回放。它与数据行 ``@slot`` 指到不同最终身份的冲突在派发段
拒(Q05 冲突规则,``run_dispatcher._resolve_row_bindings``)。令牌面与临时
调用不带(入口处拒),编排图逐单元取各自执行配置的映射。

每个事实的冻结时机(Runner 拆分第一步 S2,2026-12-19;台账 §3.118)——
「冻结」= 这一次执行里该事实的值从此不再变。新鲜发起的库场景(有上下
文)按派发请求里的先后:

* 生效方案行:派发段入口读一次(版本经 ``expectedRevision`` 校验),之后
  不再读;
* 执行配置、生效绑定、换用表、圈定、注入清单与最终身份、环境:都在
  :func:`resolve_effective_context` 里算一次(①～⑥),派发段、预检与生效
  预览取的是同一份;令牌面在路由层范围比对用过的换算表钉给派发核对,
  不一致即 409 —— 装载的身份 = 比对过的身份;
* 服务地址:**不在这里冻结**。派发时刻的那一份只进 ``config_json`` 追溯
  (:func:`resolve_service_addresses`);任务实际用的是 Worker 认领后
  ``_fanout → prepare_exec``(硬门)与物化(装载)各查的那一次。派发与
  装载之间部署地址可以变 —— 追溯与实际执行分叉的窗口属于地址快照专项
  (派发时冻结、随任务下发);
* 扇出、carry 覆盖与移除、凭证池:派发段各自解析一次,随任务下发;
* 修订(版本):Worker 认领后在 ``prepare_exec`` 里解析,不在派发请求内。

graph 没有上下文(逐单元物化),派发段不覆写:它的顶层追溯由路由层的
预计算(:func:`resolve_service_addresses_by_declared`)在派发之前按**声明
身份**算,只此一个调用方 —— 库场景新鲜发起不算这一份(算了也必然被
派发段按生效环境覆写,2026-12-19 起去掉;台账 §3.118)。
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from . import participants
from .account_combo import combo_base, pad_bindings
from .entry_flags import ENTRY_CONTRACT_V2, require_entry
from .env_chain import EnvChoice, EnvMixed, resolve_execution_tag
from .exec_config import (
    ExecConfigChoice,
    ExecConfigComboUnusable,
    ExecConfigNotFound,
    load_choice,
)
from .scenario_store import definition_from_payload, steps_from_payload
from .service_aliases import (
    BindingAliasInvalid,
    exec_auth_aliases_of_definition,
    fold_slot_names,
    slot_lookup_overrides,
    validate_binding_aliases,
    validate_slot_overrides,
)
from .zone import can_use_project_credentials

__all__ = [
    "CONTEXT_ERRORS",
    "BindingAliasInvalid",
    "ComboMissing",
    "ContextErrorShape",
    "EffectiveContext",
    "ExecChoiceCache",
    "ExecConfigComboUnusable",
    "ParticipantBindingStale",
    "ParticipantLabelClash",
    "ParticipantOverrideInvalid",
    "context_error_of",
    "resolve_effective_context",
    "resolve_service_addresses",
    "resolve_service_addresses_by_declared",
    "scheme_pinned_exec_config",
]

#: 新版交互契约标记(改造计划 S05,2026-12-29 用户裁决 ①):请求带
#: ``execConfigContract = "v2"`` 时,未显式选定而解析到的项目默认行按显式语义
#: 换用(「由谁定」仍报 project_default)。取值只有这一个;四面(取数 / 预检 /
#: 生效预览 / 发起)的入参模型都是 ``Literal["v2"]``,这里只认这一个常量。
CONTRACT_V2 = "v2"


class ComboMissing(Exception):
    """方案显式绑定的账户组合已不存在(派发面 409 identity_combo_missing)。"""

    def __init__(self, combo_id: int) -> None:
        super().__init__(
            f"方案绑定的账户组合 #{combo_id} 已不存在,请重新绑定组合(§3.2)")
        self.combo_id = combo_id


# 方案固定的执行配置失效时 ExecConfigNotFound 的统一话术(预检
# execConfigError / 派发、预览 404 exec_config_not_found 同一句)
SCHEME_PIN_UNUSABLE = ("方案固定的执行配置不可用(已不存在,或当前执行人无权使用):"
                       "请编辑方案,重新固定或取消固定")


class ParticipantLabelClash(Exception):
    """声明的参与者标签同时是登记的身份条目名(「后登记撞名」)。预检
    ``contextError`` / 派发与生效预览 409 ``participant_label_conflict``。"""

    def __init__(self, labels: list[str]) -> None:
        super().__init__(participants.clash_message(labels))
        self.labels = list(labels)


class ParticipantBindingStale(Exception):
    """参与者映射到的条目已不存在,或已改挂到别的基础服务(执行配置保存时
    校验过,之后条目被重指 / 删除重建)。预检 ``contextError`` / 派发、生效
    预览与令牌面 409 ``participant_binding_stale`` —— 提示重新绑定,不自动
    换用别的身份。"""

    def __init__(self, items: list[dict]) -> None:
        super().__init__(participants.stale_message(items))
        self.items = list(items)


class ParticipantOverrideInvalid(Exception):
    """请求级的临时调整(第三步第三片,Q05「仅本次使用」)不合法。``reason``:

    * ``undeclared`` —— 调的不是场景声明的「参与者 × 服务」;
    * ``duplicate`` —— 同一个位置调了两次(给了两个不同的条目);
    * ``unreferenced`` —— 声明了但没有步骤引用,调整不生效(不静默丢弃:
      页面只在被引用的参与者上给调整,走到这里是场景在选完之后被改了);
    * ``target`` —— 指定的身份条目已不存在,或已改挂到别的基础服务。

    预检 ``contextError`` / 生效预览、派发 409 ``participant_override_invalid``
    (同码,``reason`` 与明细随带)。"""

    def __init__(self, reason: str, message: str, **detail: object) -> None:
        super().__init__(message)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class ContextErrorShape:
    """``resolve_effective_context`` 会抛的领域错误的**对外形状**:码、话、
    HTTP 状态、随码带回的明细。映射只在这里写一遍(第三步最后一片「领域
    错误映射收成一处」,台账 §3.159;此前在预检 / 生效预览 / 派发 / 令牌 /
    取数 / 编排 / 临时调用七个面各手写一遍,同一个错误有七种写漂的可能)
    —— 各面只留自己的信封(HTTPException / 预检 contextError / 派发
    Conflict / 编排 GraphDispatchError / 集成暂停),不再各认各的码。"""

    code: str
    message: str
    status: int
    extra: dict


#: 解析器会抛的七类领域错误(各面 ``except`` 这一个元组,再交
#: :func:`context_error_of` 认形状;别的异常照旧各自处理)
CONTEXT_ERRORS = (ExecConfigNotFound, BindingAliasInvalid, ComboMissing,
                  ParticipantLabelClash, ParticipantBindingStale,
                  ParticipantOverrideInvalid, ExecConfigComboUnusable)


def context_error_of(e: Exception) -> ContextErrorShape | None:
    """七类领域错误 → 对外形状;不是这七类 → None。

    状态码是各面一直以来的口径:配置行用不了 404(「没找到 / 无权」),
    其余都是「这份配置 / 调整现在跑不了」的 409(请求形状的错在各面入
    口处 422,不在这里)。明细键与此前逐面手写的相同(``comboId`` /
    ``labels`` / ``bindings`` / ``service``+``alias`` / ``reason``+调整的
    明细),界面据它们定位。"""
    if isinstance(e, ExecConfigNotFound):
        return ContextErrorShape("exec_config_not_found", str(e), 404, {})
    if isinstance(e, BindingAliasInvalid):
        return ContextErrorShape(
            e.code, e.message, 409, {"service": e.service, "alias": e.alias})
    if isinstance(e, ComboMissing):
        return ContextErrorShape(
            "identity_combo_missing", str(e), 409, {"comboId": e.combo_id})
    if isinstance(e, ExecConfigComboUnusable):
        # 引用的参与者组合用不了(第四步第一片):坐标三件 —— 哪个服务的
        # 条目、引用的哪份组合、为什么(missing / kind)
        return ContextErrorShape(
            "exec_config_combo_unusable", str(e), 409,
            {"service": e.service, "comboId": e.combo_id,
             "reason": e.reason})
    if isinstance(e, ParticipantLabelClash):
        return ContextErrorShape(
            "participant_label_conflict", str(e), 409, {"labels": e.labels})
    if isinstance(e, ParticipantBindingStale):
        return ContextErrorShape(
            "participant_binding_stale", str(e), 409, {"bindings": e.items})
    if isinstance(e, ParticipantOverrideInvalid):
        return ContextErrorShape(
            "participant_override_invalid", str(e), 409,
            {"reason": e.reason, **e.detail})
    return None


@dataclass(frozen=True)
class EffectiveContext:
    """一次「用例 × 方案 × 请求」的生效执行上下文 —— 逐项都是终值,
    不含任何明文凭证。"""

    # 执行配置(§11.2 单选):生效的显式行 id(请求显式或方案固定;None =
    # 未显式 —— 跟项目默认或无配置)与生效选择
    exec_config_id: int | None
    exec_cfg: ExecConfigChoice | None
    # 生效绑定:服务键 → {alias}(已校验、组合垫底)
    bindings: dict[str, dict]
    # 换算表(声明名 → 实际取用的条目;仅显式配置):执行配置的旧换用 ∪
    # 参与者映射。只有被步骤引用的声明名在里面;令牌范围比对与派发核对
    # 用的都是这一份(装载的身份 = 比对过的身份)
    slot_map: dict[str, str]
    circled: frozenset[str]
    # 注入清单(按生效绑定)与换用后的取用集合
    auth_aliases: list[str]
    folded: list[str]
    # 标签:混拼时 env 为 None、env_mixed = 条目名 → 标签
    env: EnvChoice | None
    env_mixed: dict[str, int]
    # 凭证池:None = 执行人个人池;非空 = 该普通项目的项目池
    cred_project_id: int | None
    # 选了项目凭证而执行人用不了(非成员 / 场景不在普通项目):派发面 409
    credential_source_invalid: bool
    # 参与者(映射来源第一步):**生效**映射 —— 被步骤引用的声明标签 →
    # 映射到的条目(已并进 slot_map;第八份评审 P2-01:配置行里整份映射
    # 不在这里,没人引用的标签不算生效映射)与缺口(步骤引用了却没有
    # 映射的标签,契约形状 [{key, display, service, label}];孤立差异造成的
    # 那一格另带 reason: override_orphaned)
    participant_map: dict[str, str] = field(default_factory=dict)
    participant_gaps: list[dict] = field(default_factory=list)
    # 请求级的临时调整(第三步第三片,Q05):**生效**的那些 —— 标签 →
    # 条目(已并进 participant_map 与 slot_map,取用 / 圈定 / 令牌范围
    # 比的都是它);``participant_override_rows`` 是展示与留档用的那一份
    # ``[{key, display, service, label, identity, originalIdentity}]``
    # (originalIdentity = 执行配置行原来的映射,None = 原来是缺口)。没有
    # 调整 = 两个都空。派发段据它核数据行的行级 ``@slot`` 有没有指着别的
    # 最终身份(Q05 冲突规则)
    participant_overrides: dict[str, str] = field(default_factory=dict)
    participant_override_rows: list[dict] = field(default_factory=list)
    # 生效配置由谁定(Q04 方案固定;None = 无配置):scheme = 方案固定;
    # personal / project = 请求显式选的个人 / 项目配置;project_default =
    # 场景所属项目的默认行。预检结果、生效预览与执行快照原样回传
    exec_config_source: str | None = None
    combo_version: tuple[int, int] | None = None
    # 生效配置条目引用到的参与者组合 (id, revision)(第四步第一片;按 id
    # 排序去重):进 resourceVersion —— 预检到发起之间组合变过,按现有机制
    # 409 run_resources_changed 重新确认;历史执行靠快照
    exec_combo_versions: tuple[tuple[int, int], ...] = ()

    @property
    def resource_version(self) -> str:
        """预检和派发从装配实际消费的行取版本。无配置也有版本，防新增默认行。
        配置引用了参与者组合的在末尾逐份追加 ``+c{id}.{revision}``。"""
        cfg = self.exec_cfg
        config = f"{cfg.config_id}.{cfg.revision}" if cfg else "-"
        combo = ".".join(map(str, self.combo_version)) if self.combo_version else "-"
        refs = "".join(f"+c{i}.{r}" for i, r in self.exec_combo_versions)
        return f"{config}/{combo}{refs}"


def scheme_pinned_exec_config(scheme) -> int | None:
    """方案固定的执行配置行 id(Q04):方案行对象读 ``exec_config_id``,
    wire dict 读 ``execConfigId``;None / 无方案 / 未固定 → None。"""
    if scheme is None:
        return None
    if isinstance(scheme, dict):
        v = scheme.get("execConfigId")
        return v if isinstance(v, int) else None
    return getattr(scheme, "exec_config_id", None)


def exec_source_of(exec_cfg: ExecConfigChoice) -> str:
    """已装载的生效配置行「由谁定」(Q04)的推导单源:请求显式选定 → 该行
    所属池(personal / project);未显式 = 项目默认行。方案固定由调用面
    记 ``scheme``(固定的那一行也经 load_choice 装载,不看它的 explicit)。
    派发段没有上下文、却装载了配置行的路径(临时调用显式选了本人的
    个人行)与这里同一条推导。"""
    return exec_cfg.scope if exec_cfg.explicit else "project_default"


def _override_labels(declared: dict, overrides: list[dict]) -> dict[str, str]:
    """请求级的临时调整 ``[{key, service, identity}]`` → 标签 → 身份条目
    (纯函数,不查库)。不是场景声明的「参与者 × 服务」、同一个位置给了两个
    不同条目的抛 ``ParticipantOverrideInvalid``;同一个位置重复给同一个
    条目算一条。条目本身在不在、还属不属于这个服务,由
    :func:`_resolve_participants` 查库核。"""
    index = participants.label_index(declared)
    out: dict[str, str] = {}
    for o in overrides:
        key, service, identity = o["key"], o["service"], o["identity"]
        label = index.get((key, service))
        if label is None:
            raise ParticipantOverrideInvalid(
                "undeclared",
                f"临时调整的参与者 {key} 在服务 {service} 上不是场景声明的"
                f"参与者", key=key, service=service)
        if out.setdefault(label, identity) != identity:
            raise ParticipantOverrideInvalid(
                "duplicate",
                f"参与者 {key}({declared[label][1]})在服务 {service} 上临时"
                f"调整了两次,指向不同的身份条目",
                key=key, service=service)
    return out


async def _resolve_participants(
    db: AsyncSession, definition: dict, declared: dict,
    auth_aliases: list[str], exec_cfg: ExecConfigChoice | None,
    overrides: list[dict] | None = None,
) -> tuple[dict[str, str], list[dict], list[dict]]:
    """声明的标签落到哪个条目(第 ④ 步的参与者来源;令牌范围那一面走
    :func:`resolve_effective_context` 的整份 ``slot_map``):只看被步骤
    引用的标签 —— 撞名抛 ``ParticipantLabelClash``;映射 = 执行配置行
    (显式或项目默认)的 ``participants``;映射到的条目现在已不存在、或
    已改挂到别的基础服务的抛 ``ParticipantBindingStale``(保存时的校验
    管不到之后的重指 / 删除);没有映射的是缺口,不抛(调用面决定怎么
    报)。返回的映射只含被引用的标签(第八份评审 P2-01:生效映射 ——
    它并进 ``slot_map`` 参与装载、范围比对与派发核对;没人引用的标签
    不装载,它的映射变了也不算「装载的身份变了」)。

    ``overrides`` = 请求级的临时调整(第三步第三片,Q05;None / 空 = 没有)。
    调整并进映射之后,下游一律不动 —— 取用、圈定、令牌范围比的都是并进去
    的那个最终身份,与执行配置的映射走同一道门。调整本身的四道核
    (:class:`ParticipantOverrideInvalid`)在配置行的失效核对**之前**;被调整
    的位置这一次不再看配置行的映射 —— 配置里那一格失效了(条目被删 /
    重指),这一次用一个可用的条目顶上,是「仅本次使用」的本意,改配置是
    另一件事。返回 ``(生效映射, 缺口, 调整明细)``。"""
    referenced = participants.referenced_labels(declared, auth_aliases)
    over = _override_labels(declared, overrides) if overrides else {}
    if not referenced and not over:
        return {}, [], []
    clash = await participants.registered_clashes(db, referenced)
    if clash:
        raise ParticipantLabelClash(clash)
    bases = await participants.base_services_of(
        db, {service for _k, _d, service in declared.values()})
    mapping = participants.slot_map_for(
        declared, exec_cfg.participants if exec_cfg is not None else None, bases)
    originals = {label: mapping.get(label) for label in over}
    if over:
        # 声明了、但没有步骤引用:调整无从生效,也不静默丢掉(页面只在被引用
        # 的参与者上给调整 —— 走到这里是场景在选完之后被改了,重新预览)
        orphan = sorted(label for label in over if label not in referenced)
        if orphan:
            raise ParticipantOverrideInvalid(
                "unreferenced",
                "以下参与者没有被任何步骤引用,临时调整不生效;请重新预览: "
                + "、".join(declared[label][0] for label in orphan),
                participants=[
                    {"key": declared[label][0], "display": declared[label][1],
                     "service": declared[label][2], "label": label}
                    for label in orphan])
        # 指定的条目与配置行映射过的是同一道核对:已登记、仍是声明服务的基础服务
        bad = await participants.stale_targets(
            db, declared, over, bases, only=set(over))
        if bad:
            raise ParticipantOverrideInvalid(
                "target", participants.override_message(bad), bindings=bad)
        mapping = {**mapping, **over}
    # 配置行映射的失效核对看全部被引用的标签:被调整的位置在 mapping 里
    # 已经是调整后的条目(上一行并进去的),它的配置原值不再参与
    stale = await participants.stale_targets(
        db, declared, mapping, bases, only=referenced)
    if stale:
        raise ParticipantBindingStale(stale)
    effective = {label: target for label, target in mapping.items()
                 if label in referenced}
    rows = [
        {"key": declared[label][0], "display": declared[label][1],
         "service": declared[label][2], "label": label,
         "identity": over[label], "originalIdentity": originals[label]}
        for label in sorted(over)]
    gaps = participants.gaps_for(declared, referenced, mapping)
    # 孤立差异点名(第四步第一片):缺口的这一格,配置里恰好有一份因组合删掉
    # 该参与者而失效的覆盖 —— ``reason`` 标出来(界面据此指去组合或改配置)。
    # 临时调整顶上的那一格不在缺口里,不用管。位置按「参与者键 × 基础服务」
    # 对:场景声明的服务键可以是别名式的(别名 = 登记条目,基础服务才是配置
    # 条目的服务),缺口行的服务键折到基础服务再比(评审一轮)
    orphans = _orphan_positions(exec_cfg)
    for g in gaps:
        if (g["key"], bases.get(g["service"], g["service"])) in orphans:
            g["reason"] = "override_orphaned"
    return effective, gaps, rows


def _orphan_positions(
    exec_cfg: ExecConfigChoice | None,
) -> set[tuple[str, str]]:
    """生效配置里孤立差异的位置 ``(参与者键, 基础服务)``(``combo_refs`` 里
    每个服务各自的那几个键;没有引用 = 空集)。调用方把缺口行的声明服务键
    折到基础服务再来比(配置条目的服务键本来就是基础服务)。"""
    if exec_cfg is None:
        return set()
    return {(key, service)
            for service, info in exec_cfg.combo_refs.items()
            for key in info.orphans}


class ExecChoiceCache:
    """同一次派发里执行配置行的装载缓存(第二十七轮评审 P1-01;第二十八轮
    P1-01 改成两层)。两层:

    * **行** —— (执行主体, 行 id) → 那一行摊平后的内容(``explicit=False`` 的
      底本:绑定、carry、圈定、参与者映射、修订号、执行投影同出一次读行)。
      同一行经不同来源进入共用这一份:一个单元的方案固定了它、另一个单元跟
      随项目默认(第二十八轮评审 P1-01 —— 此前缓存键里带着「来源」,同一行经
      固定与默认各读一遍,管理员在两个单元之间改了它,制单与审核就拼成了
      两版);同一份个人行在不同项目的单元里被显式选中,也是同一份。
    * **默认行指向** —— (执行主体, 目标项目) → 该项目的默认行是哪一行
      (None = 没有默认行)。整次派发认第一次读到的:中途把默认换成别的行
      也不换。

    每个单元拿到的 :class:`ExecConfigChoice` 按本单元自己的来源定
    ``explicit``(显式 / 方案固定 = True,默认 = False)—— 旧换用只对显式
    选定的行生效,这条规则不随缓存走。行不属于当前项目(显式选到别的项目的
    项目行)不命中,照旧经 ``load_choice`` 拒;装载失败同样不缓存、逐单元照抛。
    ``load_choice`` 仍是唯一的读行入口(预检、预览与单次解析不给缓存)。"""

    def __init__(self) -> None:
        self._rows: dict[tuple[int, int], ExecConfigChoice] = {}
        self._defaults: dict[tuple[int, int | None], int | None] = {}

    async def load(
        self, db: AsyncSession, user_id: int, project_id: int | None,
        config_id: int | None,
    ) -> ExecConfigChoice | None:
        """:func:`exec_config.load_choice` 的缓存版,入参与返回同义。"""
        if config_id is not None:
            return dataclasses.replace(
                await self._row(db, user_id, project_id, config_id),
                explicit=True)
        key = (user_id, project_id)
        if key not in self._defaults:
            # 默认行是哪一行只查这一次;内容以行缓存里先到的那一版为准
            choice = await load_choice(db, user_id, project_id, None)
            self._defaults[key] = (choice.config_id if choice is not None
                                   else None)
            if choice is not None:
                self._rows.setdefault(
                    (user_id, choice.config_id),
                    dataclasses.replace(choice, explicit=False))
        row_id = self._defaults[key]
        if row_id is None:
            return None
        return dataclasses.replace(
            self._rows[(user_id, row_id)], explicit=False)

    async def _row(
        self, db: AsyncSession, user_id: int, project_id: int | None,
        row_id: int,
    ) -> ExecConfigChoice:
        key = (user_id, row_id)
        cached = self._rows.get(key)
        if (cached is not None
                and (cached.project_id is None
                     or cached.project_id == project_id)):
            return cached
        choice = dataclasses.replace(
            await load_choice(db, user_id, project_id, row_id), explicit=False)
        if cached is None:                 # 别的项目名下读到的同一行不入表
            self._rows[key] = choice
        return choice


async def resolve_effective_context(
    db: AsyncSession,
    *,
    user_id: int | None,
    scenario_payload: dict | None,
    project_id: int | None,
    scheme,
    base_bindings: dict | None = None,
    request_bindings: dict | None = None,
    exec_config_id: int | None = None,
    exec_config_mode: str | None = None,
    exec_choice_project_id: int | None = None,
    credential_source: str | None = None,
    load_exec_config: bool = True,
    exec_cache: ExecChoiceCache | None = None,
    participant_overrides: list[dict] | None = None,
    default_as_bound: bool = False,
    exec_choice_sink: list | None = None,
    project_token: bool = False,
    exec_config_contract: str | None = None,
) -> EffectiveContext:
    """解析生效执行上下文。顺序固定(= 派发原有顺序):

    ① 执行配置 ``load_choice``(请求显式 > 方案固定 > 项目默认;不可加载
    抛 ``ExecConfigNotFound``,不降级)→ ② 绑定合并与别名校验(失效抛
    ``BindingAliasInvalid``)→ ③ 组合垫底(组合行缺失抛 ``ComboMissing``,
    不静默缺身份)→ ④ 换用表与圈定(换用目标的归属在
    ``slot_lookup_overrides`` 出表前复核,失效同样抛
    ``BindingAliasInvalid``)→ ⑤ 注入清单,紧随其后的 ④b 参与者来源
    (撞名抛 ``ParticipantLabelClash``;缺口不抛,带在
    ``participant_gaps``)与换用后取用集合 → ⑥ 标签(混拼进
    ``env_mixed``)→ ⑦ 凭证池(不可用进 ``credential_source_invalid``)。

    ``scheme`` = 生效方案行(None = raw / 无方案:不取组合);方案固定了
    执行配置而请求没有显式选时用固定的(Q04 —— 优先级只在这里写一遍:
    预检 / 令牌槽位 / 预览 / 派发 / 编排单元同调);固定的行按「显式」
    过 use 面,执行主体用不了照抛 ``ExecConfigNotFound``(固定失效不回落)。
    ``exec_config_id`` = 请求显式选定的行;``exec_config_mode`` =
    ``"project_default"`` = 明确「跟随项目默认」,方案固定不参与;
    ``exec_choice_project_id`` = 执行配置解析的目标项目,仅项目令牌需要
    显式给(令牌所属项目),其余跟随 ``project_id``;``user_id`` 为 None
    (匿名调用面)= 不解析执行配置(显式选择同样落空);``load_exec_config``
    = False = 这一调用面不吃执行配置(场景集校验:逐单元派发不吃换用与
    圈定,见 graph_dispatch)—— 换用表与圈定为空。
    ``exec_cache`` = 同一次派发里执行配置行的装载缓存
    (:class:`ExecChoiceCache`;``graph_context.resolve_unit_contexts`` 逐单元
    解析时给):同一行只读一次,经「方案固定」与「项目默认」两个来源进入的
    也共用同一份内容与修订号,每个单元的选择来源与显式语义仍按自己的定;
    默认行是哪一行整次派发认第一次读到的。逐单元各读一遍的话,管理员恰好在
    两个单元之间改了配置,冻结出来的就是两个版本拼起来的一套(第二十七轮、
    第二十八轮评审的 P1-01)。None = 不缓存(预检、预览、库场景链与临时调用
    的单次解析)。
    ``participant_overrides`` = 请求级的临时调整 ``[{key, service, identity}]``
    (第三步第三片,Q05;None = 没有):在 ④b 并进参与者映射,不合法抛
    :class:`ParticipantOverrideInvalid`(四道核见 :func:`_resolve_participants`)。
    JWT 手动发起 / 预检 / 生效预览与**令牌面**(标准 / RAW;第五步 5-1 Q06
    起,此前令牌面禁带)给;临时调用与编排图入口处拒,编排图逐单元取各自
    执行配置的映射。
    ``default_as_bound`` = 未显式选定时解析到的项目默认行按「显式」语义
    (旧换用照常生效)—— 集成订阅用:订阅按同意指纹绑定了这一行的投影与
    版本,与显式绑定是同一件事(0072 起的既有口径,台账 §3.159 接入时
    保住);其余面 False(默认行不自动换用)。圈定与 carry 不看这个开关,
    显式与默认行本来就都吃。
    ``exec_config_contract``(改造计划 S05,2026-12-29 用户裁决 ①):新版交互
    契约标记 ``"v2"``(:data:`CONTRACT_V2`)—— 未显式选定时解析到的项目默认行
    同样按显式语义换用,「由谁定」仍是 project_default;与 ``default_as_bound``
    同一个效果、两个来源:那个是集成订阅的既有口径,这个是界面自己带的标记。
    四个请求面(取数 / 预检 / 生效预览 / 派发)按请求原样给;令牌面 / 集成面 /
    场景集不带 = 旧规则。取值合法性在入参模型(``Literal``),这里只比常量。
    ``exec_choice_sink`` = 调用面给的列表:取到执行配置后把
    ``(配置行 id, 由谁定)`` 追加进去 —— 后面的步骤抛领域错误时调用面仍
    知道该指去哪一行(预检的早退结论据此回传坐标;其余面不传)。
    ``project_token`` = 调用方是**项目令牌**(第五步 5-1 收紧,2026-12-28
    用户定):执行配置**只认项目行** —— 显式选的、方案固定的、未显式时取的
    默认行,装载出来是个人行(负责人本人的个人行:行解析对「本人」放行)
    同样抛 ``ExecConfigNotFound``,不降级(方案固定的那一个带固定失效的
    话)。与 ``exec_choice_project_id`` 分开给:集成链也传那个参数(订阅可以
    绑订阅者的个人配置,口径不同),不能按它一刀切。库场景面的三个调用处
    (令牌槽位 / 预览与预检 / 派发)都给;临时调用在 ``adhoc_run`` 与派发段
    各自收紧(同一规则)。
    """
    # ⓪ 新版交互契约的入口闸(改造计划 S15):四个请求面都经这里,带 v2 标记
    # 而本项目没开放(或已关闭)→ 403 exec_contract_not_open,不悄悄退回旧规则
    # (预检看到的是 B、发起跑成 A 是最坏的结果)。令牌面 / 集成面 / 场景集
    # 不带标记,不经过这道闸;关闭对它们没有影响(S14 对照过的旧入口)。
    if exec_config_contract == CONTRACT_V2:
        require_entry(ENTRY_CONTRACT_V2, project_id)
    # ① 执行配置:请求显式 > 方案固定 > 项目默认(项目默认行由
    # load_choice 在未显式时取)
    chosen_id = exec_config_id
    exec_source: str | None = None
    pinned = None if exec_config_mode == "project_default" \
        else scheme_pinned_exec_config(scheme)
    if chosen_id is None and pinned is not None:
        chosen_id = pinned
        exec_source = "scheme"
    exec_cfg: ExecConfigChoice | None = None
    if user_id is not None and load_exec_config:
        _proj = (exec_choice_project_id if exec_choice_project_id is not None
                 else project_id)
        try:
            exec_cfg = (await exec_cache.load(db, user_id, _proj, chosen_id)
                        if exec_cache is not None
                        else await load_choice(db, user_id, _proj, chosen_id))
        except ExecConfigNotFound as e:
            if exec_source == "scheme":
                # 固定失效不回落:配置已删 / 当前执行人用不了,给人话与处置指引
                raise ExecConfigNotFound(
                    e.config_id, SCHEME_PIN_UNUSABLE) from None
            raise
        if exec_cfg is not None and project_token \
                and exec_cfg.scope != "project":
            # 项目令牌的配置钉本项目:行解析对「本人个人行」放行,这里收紧
            # (显式 / 方案固定 / 默认行同一道;不降级)
            raise ExecConfigNotFound(
                exec_cfg.config_id,
                SCHEME_PIN_UNUSABLE if exec_source == "scheme" else None)
    if exec_cfg is not None and exec_source is None:
        exec_source = exec_source_of(exec_cfg)
    if (exec_cfg is not None and not exec_cfg.explicit and chosen_id is None
            and (default_as_bound or exec_config_contract == CONTRACT_V2)):
        # 「由谁定」仍是项目默认(上面已定),只把换用语义按绑定行算
        # (集成订阅 default_as_bound / 新版交互 v2 标记,同一个效果)
        exec_cfg = dataclasses.replace(exec_cfg, explicit=True)
    if exec_choice_sink is not None:
        exec_choice_sink.append(
            (exec_cfg.config_id if exec_cfg is not None else None, exec_source))

    # ② 绑定:只认请求,或用调用面铺的底;别名须存在且同基础服务
    bindings: dict[str, dict] = dict(
        request_bindings if request_bindings is not None
        else (base_bindings or {}))
    await validate_binding_aliases(db, bindings)

    # ③ 组合垫底(绑定唯一事实源 = 方案显式列 account_combo_id)
    combo_id = getattr(scheme, "account_combo_id", None)
    combo_version = None
    if combo_id is not None:
        combo = await combo_base(db, combo_id)
        if combo.missing:
            raise ComboMissing(combo_id)
        bindings = pad_bindings(bindings, combo)
        combo_version = (combo_id, combo.revision)

    # ④ 换用表(仅显式选定配置的绑定参与;默认行不自动换用 —— 新版交互 v2
    # 与集成订阅跟随时解析到的默认行在 ① 已按显式算)与圈定。
    # 服务别名换用由 slot_lookup_overrides 生成，v2 的模板直引在取到注入清单后补齐。
    # (2026-12-17 第八份评审:写面只在保存时校验,之后目标被重指 / 删掉
    # 的不再装载;BindingAliasInvalid 由调用面按原位置映射)
    definition = definition_from_payload(scenario_payload)
    slot_map: dict[str, str] = {}
    if exec_cfg is not None and exec_cfg.explicit and exec_cfg.bindings:
        slot_map = await slot_lookup_overrides(
            db, steps_from_payload(scenario_payload), bindings,
            exec_cfg.bindings)
    circled = exec_cfg.circled if exec_cfg is not None else frozenset()

    # ⑤ 注入清单(模板扫描 ∪ 生效别名声明条目)
    auth_aliases = await exec_auth_aliases_of_definition(
        db, definition, bindings)

    # ④b 参与者来源(映射来源第一步):排在注入清单之后 —— 缺口只算被步骤
    # 引用的标签。映射并进换用表(同一个形状:声明名 → 池取用条目),
    # 下游(标签、凭证池、硬门、resolve_exec_auths 改回声明标签、引擎的
    # config.users[<标签>])一律不动。请求级的临时调整(Q05)也在这一步并
    # 进去 —— 先于映射,之后没有分叉。
    declared = participants.resolve_labels(definition)
    # S12 新方案不绑服务，模板直引的身份可能根本不在服务别名表里。
    # 仅 v2 按声明身份匹配配置中的换用，排除参与者标签，不串联二次换用。
    if exec_config_contract == CONTRACT_V2 and exec_cfg is not None and exec_cfg.bindings:
        direct = {name: exec_cfg.bindings[name] for name in auth_aliases
                  if name not in declared and name not in slot_map
                  and name in exec_cfg.bindings and exec_cfg.bindings[name] != name}
        await validate_slot_overrides(db, direct)
        slot_map.update(direct)
    participant_map: dict[str, str] = {}
    participant_gaps: list[dict] = []
    participant_rows: list[dict] = []
    if declared or participant_overrides:
        (participant_map, participant_gaps,
         participant_rows) = await _resolve_participants(
            db, definition, declared, auth_aliases, exec_cfg,
            overrides=participant_overrides)
        if participant_map:
            slot_map = {**slot_map, **participant_map}

    # 换用后的取用集合(缺口标签映射不到,留在集合里也只是悬空名:标签
    # 解析与凭证解析都按「未登记」另有分类,不在这里连坐)
    folded = fold_slot_names(auth_aliases, slot_map)

    # ⑥ 标签:条目标签 > 项目默认 > 平台默认;混拼不抛,带在上下文里
    env: EnvChoice | None = None
    env_mixed: dict[str, int] = {}
    try:
        env = await resolve_execution_tag(
            db, identity_names=folded, project_id=project_id)
    except EnvMixed as e:
        env_mixed = e.entries

    # ⑦ 凭证池:'project' = 场景所属普通项目的项目池(执行人须是成员)
    cred_project_id: int | None = None
    source_invalid = False
    if credential_source == "project":
        if await can_use_project_credentials(db, user_id, project_id):
            cred_project_id = project_id
        else:
            source_invalid = True

    return EffectiveContext(
        exec_config_id=chosen_id, exec_cfg=exec_cfg,
        bindings=bindings, slot_map=slot_map, circled=circled,
        auth_aliases=auth_aliases, folded=folded,
        env=env, env_mixed=env_mixed,
        cred_project_id=cred_project_id,
        credential_source_invalid=source_invalid,
        participant_map=participant_map, participant_gaps=participant_gaps,
        exec_config_source=exec_source, combo_version=combo_version,
        exec_combo_versions=(exec_cfg.combo_versions
                             if exec_cfg is not None else ()),
        participant_overrides={
            row["label"]: row["identity"] for row in participant_rows},
        participant_override_rows=participant_rows)


async def resolve_service_addresses(
    db: AsyncSession, *, steps: list, env: EnvChoice | None,
) -> dict[str, dict]:
    """服务地址(§7.1 ``resolvedServices`` 的形状)的唯一计算位置(Runner
    拆分第一步 S2;台账 §3.118):被引用的服务键 → 本环境的部署地址(③
    层)→ ``{svc: {url, source, alias}}``;无 ③ 地址的键不返回(留缺口给
    引擎显式报错,与物化同口径)。此前派发段的追溯覆写、路由层的追溯预
    计算、生效预览各写一遍「``base_urls_for`` 接 ``resolve_service_sources``」
    —— 现在三处都调这里,叶子各自的规则不变。

    环境**由调用方给**(上下文里解析好的那一份,或路由层按声明身份推的
    那一份):这里不解析环境 —— 环境是另一个事实,有自己的计算位置
    (:func:`resolve_effective_context` 第 ⑥ 步)。``env`` 为 None 或无标签
    = 没有 ③ 层,返回空表;这个判断留在 ``base_urls_for`` 里,这里不抢。

    这里只算、不存:每次调用查一次部署表。库场景链派发时的那一次由
    :mod:`execution_snapshot` 冻结进执行上下文快照(Worker 只消费、不再
    查表;有追溯块时写的也是这同一份);临时调用没有快照,Worker 认领后
    ``prepare_exec`` 查的那一次才是任务用的。"""
    from . import run_materialize, service_aliases

    alias_base_urls = await service_aliases.base_urls_for(
        db, run_materialize.referenced_services(steps), env=env)
    return run_materialize.resolve_service_sources(
        steps, alias_base_urls=alias_base_urls)


async def resolve_service_addresses_by_declared(
    db: AsyncSession, *, definition: dict, project_id: int | None,
) -> dict[str, dict]:
    """graph 的追溯预计算(``/api/runs`` 的 ``_build_trace``,只此一个调用
    方):环境按顶层场景的**声明身份**推 —— 注入清单不折换用表(graph
    没有执行配置,也没有上下文);声明身份混拼时按「无环境」算出空表,
    不抢先报错(graph 的顶层本来就不定环境 —— 逐单元各算各的,见
    ``run_dispatcher._resolve_execution_env``)。然后走
    :func:`resolve_service_addresses`。

    这一份就是顶层 ``resolvedServices``(派发段不覆写)。库场景新鲜发起
    不走这里:那份按声明身份推的环境必然被派发段按生效环境覆写(第九份
    评审 P2-01),此前算了从不采用 —— 2026-12-19 起不再算(台账 §3.118)。"""
    from . import env_chain, service_aliases

    names = await service_aliases.exec_auth_aliases_of_definition(
        db, definition, {})
    try:
        env = await env_chain.resolve_execution_tag(
            db, identity_names=names, project_id=project_id)
    except env_chain.EnvMixed:
        env = None            # 追溯面不抢先报错(执行侧逐单元各自判)
    return await resolve_service_addresses(
        db, steps=definition.get("steps") or [], env=env)
