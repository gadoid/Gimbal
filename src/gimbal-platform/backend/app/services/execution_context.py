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
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from .account_combo import combo_base, pad_bindings
from .env_chain import EnvChoice, EnvMixed, resolve_execution_tag
from .exec_config import ExecConfigChoice, load_choice
from .scenario_store import definition_from_payload, steps_from_payload
from .service_aliases import (
    BindingAliasInvalid,
    exec_auth_aliases_of_definition,
    slot_lookup_overrides,
    validate_binding_aliases,
)
from .zone import can_use_project_credentials

__all__ = [
    "BindingAliasInvalid",
    "ComboMissing",
    "EffectiveContext",
    "resolve_effective_context",
]


class ComboMissing(Exception):
    """方案显式绑定的账户组合已不存在(派发面 409 identity_combo_missing)。"""

    def __init__(self, combo_id: int) -> None:
        super().__init__(
            f"方案绑定的账户组合 #{combo_id} 已不存在,请重新绑定组合(§3.2)")
        self.combo_id = combo_id


@dataclass(frozen=True)
class EffectiveContext:
    """一次「用例 × 方案 × 请求」的生效执行上下文 —— 逐项都是终值,
    不含任何明文凭证。"""

    # 执行配置(§11.2 单选):显式选定的行 id(None = 未显式)与生效选择
    exec_config_id: int | None
    exec_cfg: ExecConfigChoice | None
    # 生效绑定:服务键 → {alias}(已校验、组合垫底)
    bindings: dict[str, dict]
    # 执行配置换用表(声明条目 → 池取用条目;仅显式配置)与圈定集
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
    exec_choice_project_id: int | None = None,
    credential_source: str | None = None,
    load_exec_config: bool = True,
) -> EffectiveContext:
    """解析生效执行上下文。顺序固定(= 派发原有顺序):

    ① 执行配置 ``load_choice``(显式 > 项目默认;不可加载抛
    ``ExecConfigNotFound``,不降级)→ ② 绑定合并与别名校验(失效抛
    ``BindingAliasInvalid``)→ ③ 组合垫底(组合行缺失抛 ``ComboMissing``,
    不静默缺身份)→ ④ 换用表与圈定 → ⑤ 注入清单与换用后取用集合 →
    ⑥ 标签(混拼进 ``env_mixed``)→ ⑦ 凭证池(不可用进
    ``credential_source_invalid``)。

    ``scheme`` = 生效方案行(None = raw / 无方案:不取组合);
    ``exec_choice_project_id`` = 执行配置解析的目标项目,仅项目令牌需要
    显式给(令牌所属项目),其余跟随 ``project_id``;``user_id`` 为 None
    (匿名调用面)= 不解析执行配置(显式选择同样落空);``load_exec_config``
    = False = 这一调用面不吃执行配置(场景集校验:逐单元派发不吃换用与
    圈定,见 graph_dispatch)—— 换用表与圈定为空。
    """
    # ① 执行配置
    exec_cfg: ExecConfigChoice | None = None
    if user_id is not None and load_exec_config:
        exec_cfg = await load_choice(
            db, user_id,
            exec_choice_project_id if exec_choice_project_id is not None
            else project_id,
            exec_config_id)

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

    # ④ 换用表(仅显式选定配置的绑定参与;默认行不自动换用)与圈定
    definition = definition_from_payload(scenario_payload)
    slot_map: dict[str, str] = {}
    if exec_cfg is not None and exec_cfg.explicit and exec_cfg.bindings:
        slot_map = await slot_lookup_overrides(
            db, steps_from_payload(scenario_payload), bindings,
            exec_cfg.bindings)
    circled = exec_cfg.circled if exec_cfg is not None else frozenset()

    # ⑤ 注入清单(模板扫描 ∪ 生效别名声明条目)与换用后的取用集合
    auth_aliases = await exec_auth_aliases_of_definition(
        db, definition, bindings)
    lookup = slot_map or {}
    folded = [n for n in (lookup.get(a, a) for a in auth_aliases) if n]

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
        exec_config_id=exec_config_id, exec_cfg=exec_cfg,
        bindings=bindings, slot_map=slot_map, circled=circled,
        auth_aliases=auth_aliases, folded=folded,
        env=env, env_mixed=env_mixed,
        cred_project_id=cred_project_id,
        credential_source_invalid=source_invalid)
