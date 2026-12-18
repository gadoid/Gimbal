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
"""
from __future__ import annotations

from dataclasses import dataclass

from . import integration_runner as _ir
from .env_chain import EnvChoice
from .scenario_store import definition_from_payload
from .service_aliases import credential_alias_hits

__all__ = ["ConsentInputs", "consent_inputs", "consent_inputs_of_shape"]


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

    def fingerprint(self) -> str:
        return _ir.consent_fingerprint_of(
            self.scen_payload, self.scheme_payload, self.row_dict,
            self.confirmation["triggerCron"], self.alias_urls,
            alias_creds=self.alias_creds, slot_bindings=self.slot_bindings,
            scheme_identity=self.scheme_identity,
            target_identity=self.target_identity,
            confirmation=self.confirmation, exec_config=self.exec_config)


async def consent_inputs(
    db, tpl, scen, *, scheme, scheme_payload: dict, bindings: dict,
    row_dict: dict | None, confirmation: dict,
    exec_config: dict | None = None, template_env=None, alias_urls=None,
) -> ConsentInputs:
    """装齐一次同意指纹的输入(调用方已经装载了方案形态:派发前与收口
    重算按订阅行自己的确认值;确认面经 :func:`consent_inputs_of_shape`)。
    ``template_env`` / ``alias_urls`` 传入即用,不重算。"""
    target_identity = await _ir._target_identity_of(db, tpl, scen)
    if template_env is None:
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
        slot_bindings=slot_bindings, scheme_identity=scheme_identity)


async def consent_inputs_of_shape(
    db, tpl, scen, shape, *, exec_config: dict | None = None,
) -> ConsentInputs:
    """确认形态已经装载的面(确认摘要、确认提交、按订阅行重封):七项
    确认输入取形态的规范化投影。"""
    return await consent_inputs(
        db, tpl, scen, scheme=shape.scheme,
        scheme_payload=shape.scheme_payload, bindings=shape.bindings,
        row_dict=shape.row_dict, confirmation=shape.confirmation,
        exec_config=exec_config)
