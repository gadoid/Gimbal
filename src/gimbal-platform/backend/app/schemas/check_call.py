"""令牌「检查调用」的请求 / 回包模型(页面稿 P13;第五步 5-2)。

只读面:入参是一次**临时**选择(种类 + 场景 / 方案 / 执行配置 / 可选调整),
不落任何对象。字段名与 ``POST /api/runs`` 同名,调用方在弹窗里选好什么、
示例里就是什么;令牌面禁带的字段(临时绑定 / 凭证来源 / 数据集 / 编排…)
这里也不收 —— 收了也给不出「令牌发起会得到的那一个」结论。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .scenario_composer import ParticipantOverride

#: 三种调用种类:标准(按场景 + 方案)/ RAW(零方案裸配方)/ Adhoc(临时调用)
CheckCallKind = Literal["standard", "raw", "adhoc"]


class CheckCallIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True,
                              extra="forbid")

    kind: CheckCallKind = "standard"
    # 标准 / RAW 的场景;缺省 = 只给字段清单与占位示例,不做预检
    scenarioId: str | None = Field(default=None, min_length=3, max_length=128)
    # 标准:执行方案编号;缺省 = 该场景的默认方案。RAW 忽略(恒 "raw")
    schemeId: str | None = Field(default=None, max_length=128)
    execConfigId: int | None = Field(default=None, ge=1)
    execConfigMode: Literal["project_default"] | None = None
    participantOverrides: list[ParticipantOverride] | None = None
    # runOptions 只开放 stepTo(与发起面同口径)
    stepTo: int | None = Field(default=None, ge=0)


class CheckCallField(BaseModel):
    """一个当前受支持的请求字段:名、类型、是否必带、一句说明。"""
    name: str
    type: str
    required: bool = False
    description: str = ""


class CheckCallBlocking(BaseModel):
    """不可跑的一条原因:码 = 派发面会拒的那个码,话与预检行同一句。"""
    code: str
    message: str


class CheckCallOut(BaseModel):
    kind: CheckCallKind
    #: 发到哪:三种都是 POST /api/runs(主机由界面按当前站点补)
    path: str
    tokenKind: str
    #: 这枚令牌可否发起临时调用(项目令牌须显式授予)
    allowAdhoc: bool
    #: 该种类当前受支持的请求字段(白名单,顺序固定)
    fields: list[CheckCallField]
    #: 脱敏示例的请求体:所选场景 / 方案 / 执行配置的真值,其余是占位符;
    #: 没有任何凭证,令牌明文不在其中
    example: dict
    #: 示例的几句说明(RAW:无方案、无组合、Carry 关闭;Adhoc:步骤字段
    #: 白名单、步数、与 params 互斥 …)
    notes: list[str]
    #: 选了场景时:按这枚令牌范围的预检结论(与 POST /api/run/precheck
    #: 的单条回包同形);没选场景 = None
    precheck: dict | None = None
    #: 预检结论:可跑 / 不可跑;没选场景 = None
    runnable: bool | None = None
    #: 不可跑的原因(blocking_reasons 的那一份;可跑 = 空清单)
    blocking: list[CheckCallBlocking] = Field(default_factory=list)
    #: 令牌范围缺项 ``[{kind, name, deleted}]``(预检的 scopeMissing)
    scopeMissing: list[dict] = Field(default_factory=list)
