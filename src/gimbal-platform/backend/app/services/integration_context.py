"""订阅同意指纹的输入装载 —— 一处装齐,四个面共用(Runner 拆分第一步
S1,2026-12-18;台账 §3.117)。

同意指纹的输入(目标身份、模板环境、服务地址、凭证默认命中、行级绑定、
方案身份)此前在确认摘要、确认提交、派发前、收口重算四个面各装一遍,
摘要面内部还各装两遍(视图一遍、指纹一遍、跨环境判定第三遍解析环境)。
同一个事实有四个装法,输入就有四种漂移的可能 —— 第十二份评审的 P1-01
(派发段的模板环境读了另一份方案载荷)就是其中一例。这里只做装袋,
叶子各自的规则不变;顺序固定,四个面同此:

① 目标身份 → ② 模板环境 → ③ 服务地址 → ④ 凭证默认命中 →
⑤ 行级绑定 → ⑥ 方案身份 → :meth:`ConsentInputs.fingerprint`。

① 排第一是原 ``confirmation_fingerprint`` 的口径:别名 / 绑定查询可能
中途提交并使 ORM 行过期(过期属性的同步读 = MissingGreenlet),快照
必须落在任何内部 await 之前。

②③ 允许调用方传入:派发段自己解析这两步并给异常分类(环境
``EnvMixed`` → 暂停 precheck_config、其余 → 本轮失败;地址查询失败 →
本轮失败)—— 这两步留在派发段原位置,装袋只带结果;其余三个面不传,
在这里解析。查询异常一律向上抛,各面按自己的口径收口(摘要 / 确认
503,派发 channel,收口重算返回 None)。

调用一律走 ``integration_runner.<名字>`` 的模块属性 —— 既有用例在这些
名字上打桩,装袋之后打桩点不动。

订阅运行期的生效执行上下文(第三步最后一片,台账 §3.159)也在这里解析
一处::func:`resolve_subscription_context` —— 底层就是库场景 / 编排 /
临时调用同一个解析入口(``execution_context.resolve_effective_context``),
派发 / 确认摘要 / 确认提交 / 恢复 / 收口重算 / 令牌范围六个面共用。集成链
只定自己的三件事:执行主体 = 订阅人、生效配置「订阅显式 > 方案固定 >
模板项目默认」、指纹的参与者组块。
"""
from __future__ import annotations

from dataclasses import dataclass

from . import integration_runner as _ir
from .env_chain import EnvChoice
from .exec_config import (
    ExecConfigChoice,
    ExecConfigComboUnusable,
    ExecConfigNotFound,
    choice_fingerprint_block,
    load_choice,
)
from .execution_context import (
    CONTEXT_ERRORS,
    EffectiveContext,
    resolve_effective_context,
    scheme_pinned_exec_config,
)
from .scenario_store import definition_from_payload
from .service_aliases import credential_alias_hits, exec_auth_aliases_of_definition

__all__ = ["ConsentInputs", "SubscriptionContext", "consent_inputs",
           "consent_inputs_of_shape", "resolve_subscription_context"]


@dataclass(frozen=True)
class ConsentInputs:
    """一次同意指纹的全部输入(不含明文凭证)—— :meth:`fingerprint` 是
    唯一的哈希入口,与 :func:`integration_runner.consent_fingerprint_of`
    同一算法、同一组键:存量订阅的指纹存在库里,输入变一个字节全部要
    重新确认。"""

    # 内容的载体:场景载荷、生效方案载荷、数据集首行;七项确认投影
    # (cron 顶层键与 confirmation.triggerCron 同值)
    scen_payload: dict
    scheme_payload: dict
    row_dict: dict | None
    confirmation: dict
    # 执行配置组块(0072;未绑定 = None)
    exec_config: dict | None
    # 身份与环境的投影
    target_identity: dict | None
    template_env: EnvChoice
    alias_urls: dict[str, str]
    alias_creds: dict
    slot_bindings: dict
    scheme_identity: dict | None
    # 参与者组块(台账 §3.159 D3):被步骤引用的标签 → 映射后的身份条目。
    # None = 场景没有声明参与者 —— 投影不带这个键,存量指纹逐字节不变
    participants: dict | None = None

    def fingerprint(self) -> str:
        return _ir.consent_fingerprint_of(
            self.scen_payload, self.scheme_payload, self.row_dict,
            self.confirmation["triggerCron"], self.alias_urls,
            alias_creds=self.alias_creds, slot_bindings=self.slot_bindings,
            scheme_identity=self.scheme_identity,
            target_identity=self.target_identity,
            confirmation=self.confirmation, exec_config=self.exec_config,
            participants=self.participants)

    def projection(self) -> dict:
        """指纹的投影本体(顶层键 = 组块);与 :meth:`fingerprint` 同一装袋、
        同一个投影函数,两处不可能给出不同的输入。"""
        return _ir.consent_projection(
            self.scen_payload, self.scheme_payload, self.row_dict,
            self.confirmation["triggerCron"], self.alias_urls,
            alias_creds=self.alias_creds, slot_bindings=self.slot_bindings,
            scheme_identity=self.scheme_identity,
            target_identity=self.target_identity,
            confirmation=self.confirmation, exec_config=self.exec_config,
            participants=self.participants)

    def consent_record(self, exec_cfg=None) -> dict:
        """确认记录(页面稿 P14;迁移 0085 的 ``consent_blocks`` 列):每个组块
        一枚 sha256 + 身份类组块的可读小抄。``exec_cfg`` = 生效选择(执行配置
        的行 id / 名 / 修订从这里取,指纹组块本身不含)。"""
        projection = self.projection()
        return {"v": 1, "blocks": _ir.consent_blocks(projection),
                "summary": _ir.consent_summary(projection, exec_cfg=exec_cfg)}


async def consent_inputs(
    db, tpl, scen, *, scheme, scheme_payload: dict, bindings: dict,
    row_dict: dict | None, confirmation: dict,
    exec_config: dict | None = None, template_env=None, alias_urls=None,
    participants: dict | None = None,
) -> ConsentInputs:
    """装齐一次同意指纹的输入(调用方已经装载了方案形态:派发前与收口
    重算按订阅行自己的确认值;确认面经 :func:`consent_inputs_of_shape`)。
    ``template_env`` / ``alias_urls`` 传入即用,不重算。``participants`` =
    订阅上下文里的参与者组块(:attr:`SubscriptionContext.participants`)。"""
    target_identity = await _ir._target_identity_of(db, tpl, scen)
    if template_env is None:
        if participants:
            # 模板环境按声明身份解析(台账 §3.159 D4):直引身份的换用不计;
            # 参与者标签没有环境可解 —— 映射后的条目计入(缺口留在标签本身)
            template_env = await _ir._template_env(
                db, scen, scheme_payload, identity_names=[
                    participants.get(a, a) for a in
                    await exec_auth_aliases_of_definition(
                        db, definition_from_payload(scen.payload),
                        scheme_payload.get("serviceBindings") or {})])
        else:
            template_env = await _ir._template_env(db, scen, scheme_payload)
    if alias_urls is None:
        alias_urls = await _ir._alias_urls_of(db, scen.payload, template_env)
    steps = definition_from_payload(scen.payload).get("steps") or []
    alias_creds = await credential_alias_hits(db, steps, bindings)
    slot_bindings = await _ir._slot_bindings_of(
        db, tpl, scen, scheme_payload, row_dict)
    scheme_identity = await _ir._scheme_identity_of(db, scheme)
    return ConsentInputs(
        scen_payload=scen.payload, scheme_payload=scheme_payload,
        row_dict=row_dict, confirmation=confirmation, exec_config=exec_config,
        target_identity=target_identity, template_env=template_env,
        alias_urls=alias_urls, alias_creds=alias_creds,
        slot_bindings=slot_bindings, scheme_identity=scheme_identity,
        participants=participants)


async def consent_inputs_of_shape(
    db, tpl, scen, shape, *, exec_config: dict | None = None,
    participants: dict | None = None,
) -> ConsentInputs:
    """确认形态已经装载的面(确认摘要、确认提交、按订阅行重封):七项
    确认输入取形态的规范化投影。"""
    return await consent_inputs(
        db, tpl, scen, scheme=shape.scheme,
        scheme_payload=shape.scheme_payload, bindings=shape.bindings,
        row_dict=shape.row_dict, confirmation=shape.confirmation,
        exec_config=exec_config, participants=participants)


@dataclass(frozen=True)
class SubscriptionContext:
    """订阅运行期会用的生效执行上下文 —— 一次解析,**不抛**:解析器的
    领域错误原样带着(``error``),各面在原来的位置按自己的口径收口(派发
    段的配置闸 / 换用闸、确认面的 404 / 409、令牌范围面的不折),闸序与
    多错并存时的首错都不变。基础设施故障不在这里接,向上抛、各面按失败
    口径收口(本轮失败 / 503,不暂停、不吞)。

    ``ctx`` = :class:`EffectiveContext`(失败 = None)。失败出在配置行之后
    的几步(绑定 / 组合 / 换用 / 参与者)时 ``exec_cfg`` 照常装载得出 ——
    同意指纹的两个组块(执行配置、参与者)按「配置里写的」算得出,派发段
    的同意闸排在换用闸之前、比的就是它们;``slot_map`` 在失败时是空表。"""

    ctx: EffectiveContext | None = None
    error: Exception | None = None
    exec_cfg: ExecConfigChoice | None = None
    #: 同意指纹的参与者组块(D3):被步骤引用的标签 → 映射后的身份条目
    #: (缺口留在标签本身);None = 场景没有声明参与者,指纹不带这个键
    participants: dict | None = None

    @property
    def block(self) -> dict | None:
        """同意指纹的执行配置组块(0072:投影 + revision;无配置 = None)。"""
        return (choice_fingerprint_block(self.exec_cfg)
                if self.exec_cfg is not None else None)

    @property
    def slot_map(self) -> dict[str, str]:
        """最终身份的换算表(声明名 → 实际取用的条目:执行配置的旧换用 ∪
        参与者映射)。解析失败 = 空表:令牌范围复核退回按声明名比(与此前
        相同 —— 这些情形走不到装载,配置闸 / 换用闸先收口)。"""
        return dict(self.ctx.slot_map) if self.ctx is not None else {}


async def _participants_block(db, definition: dict, bindings: dict | None,
                              exec_cfg: ExecConfigChoice | None) -> dict | None:
    """同意指纹的参与者组块:场景声明了参与者才有(否则 None,投影不带
    键)。被步骤引用的标签 → 配置行里映射到的条目,没有映射的留在标签
    本身 —— 按**配置里写的**算,不核条目现在还在不在:条目失效由派发闸
    暂停 ``precheck_config``,指纹比的是「订阅人同意过的那个身份」,解析
    失败的那一路也算得出同一份。"""
    from . import participants as _pa

    declared = _pa.resolve_labels(definition)
    if not declared:
        return None
    auth_aliases = await exec_auth_aliases_of_definition(
        db, definition, bindings or {})
    referenced = _pa.referenced_labels(declared, list(auth_aliases))
    bases = await _pa.base_services_of(
        db, {service for _key, _display, service in declared.values()})
    mapping = _pa.slot_map_for(
        declared, exec_cfg.participants if exec_cfg is not None else None,
        bases)
    return {label: mapping.get(label, label) for label in sorted(referenced)}


async def resolve_subscription_context(
    db, scen, *, holder_id: int | None, exec_config_id: int | None,
    scheme, bindings: dict | None, config_project_id: int | None,
) -> SubscriptionContext:
    """订阅运行期会用的生效执行上下文 —— 与库场景的派发面同一个解析入口
    (第三步最后一片,台账 §3.159)。

    * 执行配置:订阅显式绑定 > 方案固定(Q04,D1)> 模板所属项目的默认行
      (``config_project_id`` = 模板项目,use 面 fail-closed;注册面还没有
      模板行,给模板将落入的项目)。未显式时解析到的默认行按绑定行算
      (批 1 起对**所有**入口无条件生效,不再要 default_as_bound ——
      0072 起的订阅既有口径从「专属开关」变成了全局规则);
    * 绑定底 = 方案的生效绑定(组合垫底;``bindings`` 由调用方装载后给 ——
      六个面都已经有这一份,不在这里取数据集首行);
    * 换算表 = 旧换用 ∪ 参与者映射(声明名 → 最终身份):圈定、令牌范围、
      预检硬门、装载都按它;
    * 凭证池不在这里定:集成链按模板定池(``instance_cred_project_id``)。

    ``scheme`` = 订阅派发用的方案行(raw / 无方案 = None)。组合垫底由解析器
    自己做,组合行缺失抛 ``ComboMissing``(此前集成链静默按「无组合」继续)。"""
    definition = definition_from_payload(scen.payload)
    try:
        ctx = await resolve_effective_context(
            db, user_id=holder_id, scenario_payload=scen.payload,
            project_id=scen.project_id, scheme=scheme,
            base_bindings=bindings, exec_config_id=exec_config_id,
            exec_choice_project_id=config_project_id)
    except CONTEXT_ERRORS as e:
        exec_cfg = None
        if not isinstance(e, ExecConfigNotFound) and holder_id is not None:
            # 配置行本身装载得出(错误出在后面几步):指纹组块照常给。
            # 引用的参与者组合用不了(ExecConfigComboUnusable)的行装载必再
            # 抛同一个错 —— 那就给不出组块(同意闸按指纹变了收口:重新确认
            # 时确认面报这个码并带坐标),不让它从处理器里二次抛出去
            try:
                exec_cfg = await load_choice(
                    db, holder_id,
                    config_project_id if config_project_id is not None
                    else scen.project_id,
                    exec_config_id if exec_config_id is not None
                    else scheme_pinned_exec_config(scheme))
            except ExecConfigComboUnusable:
                exec_cfg = None
        return SubscriptionContext(
            error=e, exec_cfg=exec_cfg,
            participants=await _participants_block(
                db, definition, bindings, exec_cfg))
    return SubscriptionContext(
        ctx=ctx, exec_cfg=ctx.exec_cfg,
        participants=await _participants_block(
            db, definition, bindings, ctx.exec_cfg))
