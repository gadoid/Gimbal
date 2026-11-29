"""carry API 请求/响应模型(spec §3.2;计划切片 5 严格 union)。

值表条目 = ``{"value": <JSON>}`` | ``{"removed": true}`` 两形严格 union:

* ``{"value": null}`` —— 显式覆盖为空值(JSONB null,removed=false);
* ``{"removed": true}`` —— 墓碑(SQL NULL + removed=true)= 删除此
  坐标,细粒度层仍可重新定义;
* ``{"value": <字符串/数字/布尔/对象/数组>}`` —— 值行。

键缺席 = 未配置(spec §3.1)。坐标键写法:JSON Pointer(``/a/b``,
``~0``/``~1`` 转义)或点分(存量形态);指针段内字面点拒绝
(``/a.b`` → 422,值表键点分定段无法区分)—— 归一在
``carry_store.normalize_path_key``。"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class _CarryEntryValue(BaseModel):
    """值行:``{"value": <JSON>}``(removed 显式 false 或缺省)。"""

    model_config = ConfigDict(extra="forbid")

    value: Any
    removed: Literal[False] = False


class _CarryEntryRemoved(BaseModel):
    """墓碑:``{"removed": true}``(计划切片 5 请求形状表)。"""

    model_config = ConfigDict(extra="forbid")

    removed: Literal[True]


# 严格 union(smart union,非判别式 —— {"value": null} 无判别键也须命中
# 值行):{"value":1,"removed":true} / {} / 裸串 都不得通过(extra=forbid)。
CarryEntry = Union[_CarryEntryValue, _CarryEntryRemoved]


class CarryMapIn(BaseModel):
    bindings: dict[str, CarryEntry] = Field(default_factory=dict)


class DefaultsIn(BaseModel):
    defaults: dict[str, CarryEntry] = Field(default_factory=dict)


class CarryEntryValueOut(BaseModel):
    value: Any
    removed: Literal[False] = False


class CarryEntryRemovedOut(BaseModel):
    removed: Literal[True]


CarryEntryOut = Union[CarryEntryValueOut, CarryEntryRemovedOut]


class DefaultsOut(BaseModel):
    defaults: dict[str, CarryEntryOut] = Field(default_factory=dict)
    # authz M2a S4:响应层标签(global 请求时 = 公共项目层)
    scope: str | None = None
    scopeId: int | None = None


class BindingRowOut(BaseModel):
    """S4 列表行级层标签(flat bindings 之外的可见层明细)。
    ``serviceName`` = config_key(键域三级:条目/服务/系统,字段名沿
    旧兼容);环境覆盖维已退役(§8.4,2026-11-17)。计划切片 5:墓碑行
    removed=true(值 SQL NULL;value 字段恒 None)。"""
    scope: str
    scopeId: int
    serviceName: str
    fieldPath: str
    value: Any | None = None
    removed: bool = False


class BindingsOut(BaseModel):
    bindings: dict[str, dict[str, CarryEntryOut]] = Field(default_factory=dict)
    rows: list[BindingRowOut] = Field(default_factory=list)


class ServiceBindingsOut(BaseModel):
    bindings: dict[str, CarryEntryOut] = Field(default_factory=dict)
    scope: str | None = None
    scopeId: int | None = None


class CarryEndpointMini(BaseModel):
    """face 行的贡献端点上下文(G6):字段属于服务内哪个接口。"""

    id: str
    name: str = ""
    method: str = ""
    path: str = ""


class CarryFieldFace(BaseModel):
    path: str
    type: str = "string"
    description: str = ""
    # G6:声明此字段的服务内端点集合(按 path 跨端点归并时保留贡献者;
    # 绑定行是 service 级,一个字段可被多端点声明,单行覆盖它们)。
    endpoints: list[CarryEndpointMini] = Field(default_factory=list)


class ServiceFieldsOut(BaseModel):
    fields: list[CarryFieldFace] = Field(default_factory=list)
    # True = 任一端点 /full 失败,面不完整:配置页整表替换保存会
    # 不可逆删除不可见端点的绑定值,必须禁存直到恢复。
    degraded: bool = False


class ServiceDrift(BaseModel):
    service: str
    # 别名键归一后的 base 服务(键不是目录服务时标注,面板显示
    # 「别名 → base」);目录服务键为 None
    baseService: str | None = None
    # §8.9 实例行:非空 = 实例键 (system, instanceEnvId) 的 diff 行
    # (face = 系统成员服务声明并集);基线行为 None
    instanceEnvId: int | None = None
    orphaned: list[str] = Field(default_factory=list)
    uncovered: list[str] = Field(default_factory=list)
    renamedSuggestions: list[dict[str, str]] = Field(default_factory=list)


class DriftReport(BaseModel):
    services: list[ServiceDrift] = Field(default_factory=list)
    plateReachable: bool = True
    # authz M2a S7.6:漂移报告的层标签(与 DefaultsOut 同款;global 请求
    # 时 = 公共项目层)
    scope: str | None = None
    scopeId: int | None = None
