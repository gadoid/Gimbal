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

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from . import participants
from .account_combo import combo_base, pad_bindings
from .env_chain import EnvChoice, EnvMixed, resolve_execution_tag
from .exec_config import ExecConfigChoice, ExecConfigNotFound, load_choice
from .scenario_store import definition_from_payload, steps_from_payload
from .service_aliases import (
    BindingAliasInvalid,
    exec_auth_aliases_of_definition,
    fold_slot_names,
    slot_lookup_overrides,
    validate_binding_aliases,
)
from .zone import can_use_project_credentials

__all__ = [
    "BindingAliasInvalid",
    "ComboMissing",
    "EffectiveContext",
    "ParticipantBindingStale",
    "ParticipantLabelClash",
    "resolve_effective_context",
    "resolve_service_addresses",
    "resolve_service_addresses_by_declared",
    "scheme_pinned_exec_config",
]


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
    # 映射的标签,契约形状 [{key, display, service, label}])
    participant_map: dict[str, str] = field(default_factory=dict)
    participant_gaps: list[dict] = field(default_factory=list)
    # 生效配置由谁定(Q04 方案固定;None = 无配置):scheme = 方案固定;
    # personal / project = 请求显式选的个人 / 项目配置;project_default =
    # 场景所属项目的默认行。预检结果、生效预览与执行快照原样回传
    exec_config_source: str | None = None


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


async def _resolve_participants(
    db: AsyncSession, definition: dict, declared: dict,
    auth_aliases: list[str], exec_cfg: ExecConfigChoice | None,
) -> tuple[dict[str, str], list[dict]]:
    """声明的标签落到哪个条目(第 ④ 步的参与者来源;令牌范围那一面走
    :func:`resolve_effective_context` 的整份 ``slot_map``):只看被步骤
    引用的标签 —— 撞名抛 ``ParticipantLabelClash``;映射 = 执行配置行
    (显式或项目默认)的 ``participants``;映射到的条目现在已不存在、或
    已改挂到别的基础服务的抛 ``ParticipantBindingStale``(保存时的校验
    管不到之后的重指 / 删除);没有映射的是缺口,不抛(调用面决定怎么
    报)。返回的映射只含被引用的标签(第八份评审 P2-01:生效映射 ——
    它并进 ``slot_map`` 参与装载、范围比对与派发核对;没人引用的标签
    不装载,它的映射变了也不算「装载的身份变了」)。"""
    referenced = participants.referenced_labels(declared, auth_aliases)
    if not referenced:
        return {}, []
    clash = await participants.registered_clashes(db, referenced)
    if clash:
        raise ParticipantLabelClash(clash)
    bases = await participants.base_services_of(
        db, {service for _k, _d, service in declared.values()})
    mapping = participants.slot_map_for(
        declared, exec_cfg.participants if exec_cfg is not None else None, bases)
    stale = await participants.stale_targets(
        db, declared, mapping, bases, only=referenced)
    if stale:
        raise ParticipantBindingStale(stale)
    effective = {label: target for label, target in mapping.items()
                 if label in referenced}
    return effective, participants.gaps_for(declared, referenced, mapping)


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
    exec_cache: dict | None = None,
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
    ``exec_cache`` = 同一次派发里执行配置行的装载缓存(``graph_context.
    resolve_unit_contexts`` 逐单元解析时给;键 = (执行主体, 目标项目,
    显式 / 固定的行 id),行 id 为空 = 该项目的默认行 —— 整次派发认第一次
    读到的那一行,中途把默认换成别的行也不换):同一份配置在一次派发里
    只读一次。逐单元各读一遍的话,管理员恰好在两个单元之间改了配置,冻结
    出来的就是两个版本拼起来的一套(第二十七轮评审 P1-01)。没有行(无默认
    行)同样记一次。None = 不缓存(预检、预览、库场景链与临时调用的单次
    解析)。
    """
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
        _key = (user_id, _proj, chosen_id)
        if exec_cache is not None and _key in exec_cache:
            exec_cfg = exec_cache[_key]
        else:
            try:
                exec_cfg = await load_choice(db, user_id, _proj, chosen_id)
            except ExecConfigNotFound as e:
                if exec_source == "scheme":
                    # 固定失效不回落:配置已删 / 当前执行人用不了,给人话与处置指引
                    raise ExecConfigNotFound(
                        e.config_id, SCHEME_PIN_UNUSABLE) from None
                raise
            if exec_cache is not None:
                exec_cache[_key] = exec_cfg
    if exec_cfg is not None and exec_source is None:
        exec_source = exec_source_of(exec_cfg)

    # ② 绑定:只认请求,或用调用面铺的底;别名须存在且同基础服务
    bindings: dict[str, dict] = dict(
        request_bindings if request_bindings is not None
        else (base_bindings or {}))
    await validate_binding_aliases(db, bindings)

    # ③ 组合垫底(绑定唯一事实源 = 方案显式列 account_combo_id)
    combo_id = getattr(scheme, "account_combo_id", None)
    if combo_id is not None:
        combo = await combo_base(db, combo_id)
        if combo.missing:
            raise ComboMissing(combo_id)
        bindings = pad_bindings(bindings, combo)

    # ④ 换用表(仅显式选定配置的绑定参与;默认行不自动换用)与圈定。
    # 换用表只从 slot_lookup_overrides 出 —— 出表前复核换用目标的归属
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
    # config.users[<标签>])一律不动。
    declared = participants.resolve_labels(definition)
    participant_map: dict[str, str] = {}
    participant_gaps: list[dict] = []
    if declared:
        participant_map, participant_gaps = await _resolve_participants(
            db, definition, declared, auth_aliases, exec_cfg)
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
        exec_config_source=exec_source)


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
