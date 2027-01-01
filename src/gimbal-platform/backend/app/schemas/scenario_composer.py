"""Pydantic schemas for the V3 Scenario Composer API.

Mirrors the frontend TypeScript shapes in
``frontend/src/types/scenario-composer.ts`` (camelCase wire format) and
the document ``docs/PLATFORM-SCENARIO-COMPOSER-API.md`` §2.

Key conventions:
* All request/response fields use camelCase on the wire (frontend reads
  ``meta.scenarioId`` etc.).  Pydantic ``Field(alias=...)`` +
  ``populate_by_name=True`` lets Python code use snake_case identifiers
  while still emitting/receiving camelCase JSON.
* The DB layer uses snake_case; the routers transform to/from the
  camelCase DTOs defined here.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import (BaseModel, ConfigDict, Field, field_validator,
                      model_validator)

from ._m2 import CheckDecl, DebugSpec, GateDecl, RunOptions


# ─── helpers ────────────────────────────────────────────────────────
# `populate_by_name` + alias lets us write `ScenarioMeta(scenario_id="...")`
# in Python while still emitting `"scenarioId": "..."` in JSON.  Both
# `by_alias=True` (the default in `.model_dump(by_alias=True)`) and
# plain attribute access work.
_CAMEL = ConfigDict(populate_by_name=True, str_strip_whitespace=True)


# ─── enums / small refs ─────────────────────────────────────────────
# NOTE: 运行级 retry 已按设计决策移除(PLATFORM_REQUIREMENTS.md #13:
# "N 次之间不做重试"——step 级重试由场景 Config.retry 承担,平台不叠加
# 重试层)。


# ─── scenario meta + steps ─────────────────────────────────────────
class ScenarioMeta(BaseModel):
    """Scenario metadata; one Scenario has exactly one Meta.

    M2 ``Meta`` 的**超集读投影**:声明的字段做校验与别名,其余字段
    (``requirementRef`` 及 M2 后续新增)经 ``extra="allow"`` 原样透传。
    读侧由 ``_meta_from_row`` 从 payload.definition.meta 组装 —— 此前
    手写字段清单对未知键静默丢弃,requirementRef 读侧被剥、编排器水合
    再保存即丢字段;M2 Meta 每加一个字段都会重演。
    ``module``/``system`` 对齐 M2 空值语义('' / []):旧库存量空值
    原样保留,不再注入伪系统/模块 "default"(M11:meta.system 每个
    系统必须有 plate 声明,"default" 永远不合法)。
    """

    model_config = ConfigDict(
        populate_by_name=True, str_strip_whitespace=True, extra="allow")

    scenario_id: str = Field(
        alias="scenarioId",
        pattern=r"^sc-[a-z0-9-]+$",
        min_length=3,
        max_length=128,
    )
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=2048)
    module: str = Field(default="", max_length=64)
    priority: int = Field(ge=0, le=3)
    author: str = Field(default="", max_length=128)
    owner: str = Field(default="", max_length=128)
    tags: list[str] = Field(default_factory=list, max_length=32)
    system: list[str] = Field(default_factory=list)
    version: str = Field(default="v0.1.0", max_length=32)
    expire: bool = False
    create_time: datetime | None = Field(default=None, alias="createTime")
    # 「最后编辑」— 服务端权威:读侧由 to_read_shape 以 DB 行 updated_at
    # 覆盖(_meta_from_row),draft 里客户端传的值不采信。
    update_time: datetime | None = Field(default=None, alias="updateTime")
    # 版本声明(Release 4.4):{系统: '<line>#<n>' | 'working'}。读侧必须
    # 透传 —— 编排器水合靠它保留版本声明;此前本模型缺此字段,普通 GET
    # 的响应序列化静默剥掉 plate,编排器导出/保存的草稿即失去重投影
    # 依据(锚点步骤的 call 直通校验必炸 —— 导出失效根因之二)。
    plate: dict[str, str] | None = Field(default=None, alias="plate")

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for t in v:
            t = (t or "").strip()
            if not t:
                continue
            if len(t) > 20:
                t = t[:20]
            if t in seen:
                continue
            seen.add(t)
            out.append(t)
        return out

    @field_validator("system")
    @classmethod
    def _validate_system(cls, v: list[str]) -> list[str]:
        # 空表 = 未声明系统,对齐 M2 Meta(List[str] = [])原样放行
        # ——「至少一个」不由读模型强制(旧兜底注入的伪系统 "default"
        # 与 M11 每系统须有 plate 声明冲突,已随兜底一并删除)。
        if not v:
            return []
        cleaned: list[str] = []
        for s in v:
            s = (s or "").strip()
            if not s:
                raise ValueError("system tag must be non-empty")
            cleaned.append(s)
        return cleaned


# ─── draft (request body) ──────────────────────────────────────────
class StepOrchestration(BaseModel):
    """Platform-side fields for one step, index-aligned with definition.steps[i]."""
    model_config = _CAMEL

    enabled: bool = True
    name: str = ""


class Orchestration(BaseModel):
    """Platform rendering/orchestration container.

    steps is index-aligned with definition.steps (same order, same length).
    resourceMeta is name-aligned with definition.resource keys.
    (runSchemes sidecar 键已随阶段④下线 — 方案不经场景 payload,唯一
    读写面是 /run-schemes CRUD;存量 payload 中的同键被 extra=ignore
    静默忽略。)
    """
    model_config = _CAMEL

    steps: list[StepOrchestration] = Field(default_factory=list)
    resourceMeta: dict[str, str] = Field(default_factory=dict)


class ParamSlot(BaseModel):
    """入站参数槽位(入站执行参数设计 2026-11-13 §2.1)。

    契约上移场景级(assertion_registry 同款先例):「这个场景允许外部
    填什么」是场景的属性。``name`` 必须命中 definition.config.vars 的
    已声明标量键(写时校验,scenario_store create/PUT 双跑;生成式
    spec 变量不可指 —— data_set_store._scalar_vars 调色板口径)。
    ``pattern`` 是作者约束值格式的工具,对外部可达槽位建议必配
    (路径注入缓解,设计 §4);平台不强制。
    """
    model_config = _CAMEL

    name: str = Field(min_length=1, max_length=64,
                      pattern=r"^[A-Za-z0-9_]+$")
    type: Literal["string", "number", "boolean"] = Field(default="string")
    required: bool = Field(default=False)
    # 仅 type=string 合法(写时校验);≤256
    pattern: str | None = Field(default=None, max_length=256)
    max_length: int = Field(default=256, ge=1, le=4096, alias="maxLength")
    description: str = Field(default="", max_length=512)


class AuthDraftIn(BaseModel):
    """调用身份草稿(保存期通道;架构一致性收窄)。

    只建 **username-ref 身份条目**,不创建账户、不碰密码 —— 凭证是
    独立资产,由 ``POST /auths`` 即时写入本人池/项目池;身份是全局
    声明,Admin 走 ``POST /service-aliases``,非 Admin 随场景保存
    同事务建 username-ref 条目(本通道)。

    ``baseService`` 是服务实例的服务锚(不再是 ``system``)——
    同系统多服务时由用户选中的实例决定,不再取字典序第一个服务。
    账户校验覆盖本人池 + 场景项目池(``owner_id`` / ``project_id``),
    env 只作执行偏好,不作账户门槛(§8.3)。"""
    model_config = _CAMEL

    name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$",
                      description="引用名(条目名,全局唯一)")
    base_service: str = Field(
        min_length=1, max_length=128, alias="baseService",
        description="服务实例的服务锚(须已在主档登记)")
    env_id: int = Field(ge=1, alias="envId")
    username: str = Field(min_length=1, max_length=128)
    display: str = Field(default="", max_length=128)


class ScenarioDraft(BaseModel):
    """Platform draft container.

    definition: the plate Scenario structure as a free-form dict. Backend does
                not model plate's internal types — plate /convert is the single
                validation authority ("plate outputs a neutral dict; consumers
                model it themselves").
    orchestration: platform-only rendering/orchestration fields, never sent
                   to plate (plate doesn't know about them).
    assertion_registry: 断言管理注册表(spec v2 §3)— 平台侧偏离注入条目,
                与 orchestration 同级;引擎不感知,不进 plate convert。自由 dict,
                条目形状权威在前端 types/assertion-registry.ts 与运行时物化函数。
    param_slots / params_strict: 入站参数契约(设计 2026-11-13 决策 1/2)
                —— 与 assertion_registry 同层平台侧字段,不进 plate;槽位
                校验(≤64、name ⊆ vars 标量键、pattern 仅 string)在
                scenario_store 写时双跑(create/PUT)。
    """
    model_config = _CAMEL

    definition: dict[str, Any]
    orchestration: Orchestration = Field(default_factory=Orchestration)
    # 槽位上限 64 与 RunOptions 上限口径同源(设计 §2.1)
    param_slots: list[ParamSlot] = Field(default_factory=list,
                                         alias="paramSlots", max_length=64)
    # strict = 平台验证的完备性(决策 7):派发前扫描 steps + setup/
    # teardown 的 ${var.*} 占位,每个占位须 params 给值或基线非空
    params_strict: bool = Field(default=False, alias="paramsStrict")
    # 默认形状对齐前端权威契约(types/assertion-registry.ts:{ entries: [] })—
    # V2 之前的存量 draft 无此键,default 补 {} 曾让前端 ?? 归一失效
    # (truthy 无 entries)。前端水化已统一 normalizeRegistry,这里补形状
    # 只是把同一契约立在后端出参上(防御纵深,非唯一防线)。
    assertion_registry: dict[str, Any] = Field(
        default_factory=lambda: {"entries": []}
    )
    # M4/Q18:编辑器状态(UI 侧投影)放定义之外 —— ui.fieldStates 按步骤
    # 位置索引({"<stepIndex>": {path: state}});与 orchestration 同级,
    # plate /convert 不感知(定义即纯 M2,Step 不再含 field_states)。
    ui: dict[str, Any] = Field(default_factory=dict)
    # 凭证治理 §3.3 手配(阶段 2):随保存同事务落池的凭证清单。仅
    # 保存者 == 属主可携带(§3.8 拍板:admin/维护者改他人场景不带手配,
    # 只能手填名字);None/[] = 无手配。不进 definition(定义即纯 M2,
    # plate /convert 不感知)。``exclude`` = 保存期通道,不进存储容器
    #(payload 不带 authDrafts 键,读面/副本恒干净)。
    auth_drafts: list[AuthDraftIn] | None = Field(
        default=None, alias="authDrafts", max_length=16, exclude=True)


# ─── data-set ──────────────────────────────────────────────────────
class DataSet(BaseModel):
    model_config = _CAMEL

    dataset_id: str = Field(
        alias="datasetId", pattern=r"^ds-[a-z0-9-]+$", min_length=3, max_length=128
    )
    scenario_id: str = Field(
        alias="scenarioId",
        pattern=r"^sc-[a-z0-9-]+$",
        min_length=3,
        max_length=128,
    )
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2048)
    row_count: int = Field(default=0, ge=0, alias="rowCount")
    rows: list[dict[str, Any]] = Field(default_factory=list)
    var_unlocks: list[str] = Field(default_factory=list, alias="varUnlocks")


class DataSetSummary(BaseModel):
    """Lightweight view used in list endpoints (preview[0:3])."""

    model_config = _CAMEL

    dataset_id: str = Field(alias="datasetId", min_length=1)
    scenario_id: str = Field(
        alias="scenarioId",
        pattern=r"^sc-[a-z0-9-]+$",
        min_length=3,
        max_length=128,
    )
    name: str = Field(min_length=1, max_length=128)
    row_count: int = Field(default=0, ge=0, alias="rowCount")
    preview: list[dict[str, Any]] = Field(default_factory=list, max_length=3)


class DataSetDraft(BaseModel):
    """Request body for POST /scenarios/{scenarioId}/data-sets and PUT /data-sets/{id}."""

    model_config = _CAMEL

    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2048)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    var_unlocks: list[str] = Field(default_factory=list, alias="varUnlocks")


# ─── runs ───────────────────────────────────────────────────────────
# 绑定里退役的两个字段(地址 = 环境 → 部署表;凭证 =
# 条目绑定)。带它们的请求 422,不静默丢弃 —— 调用方以为生效了更糟。
RETIRED_BINDING_FIELDS = ("url", "authAlias", "auth_alias")


class ServiceBinding(BaseModel):
    """服务键 → 别名(authz M2a S6,consolidated §4.1「方案只做选择,
    不存值」):``{"alias": "fin-maker"}`` = 服务键 ``fin`` 用别名
    ``fin-maker`` —— 条目默认与 carry 别名键随之切换;地址只由环境
    决定(同基础服务校验在 ``service_aliases.validate_binding_aliases``)。

    ``url`` / ``authAlias`` 已退役 → 422 ``binding_field_retired``;
    其它未知键 422(extra=forbid)。"""
    model_config = ConfigDict(populate_by_name=True,
                              str_strip_whitespace=True, extra="forbid")

    alias: str = Field(min_length=1, max_length=128)

    @model_validator(mode="before")
    @classmethod
    def _reject_retired(cls, data: Any) -> Any:
        if isinstance(data, dict):
            hit = [k for k in RETIRED_BINDING_FIELDS if k in data]
            if hit:
                raise ValueError(
                    f"binding_field_retired: serviceBindings 不再接受 "
                    f"{', '.join(hit)}(地址由环境的部署地址给出,凭证由"
                    "条目绑定给出;绑定只能选择别名 alias)")
        return data


def scrub_retired_bindings(raw: Any) -> dict[str, dict]:
    """历史形态(归档 config_json / 升级前入队的配方)→ 现行形态:剥离
    退役字段(url/authAlias),无 alias 的条目丢弃。只用于**回放历史
    数据**;新请求带退役字段一律 422(:class:`ServiceBinding`)。"""
    out: dict[str, dict] = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        alias = v.get("alias") if isinstance(v, dict) else None
        if isinstance(alias, str) and alias.strip():
            out[str(k)] = {"alias": alias.strip()}
    return out


class DataSetSelection(BaseModel):
    """行级数据集选择(spec v3 §4):datasetId + rowIndexes(0-based,
    与编辑器行号一致;缺省/空 = 整库)。RunRequest/RunScheme 的权威
    选择键;旧 dataSetIds 保留为兼容读(两键同发本键优先)。"""
    model_config = _CAMEL

    dataset_id: str = Field(alias="datasetId", min_length=1, max_length=128)
    row_indexes: list[int] = Field(default_factory=list, alias="rowIndexes")


class RunScheme(BaseModel):
    """场景级运行方案(工作台一等实体,plate 零感知,spec §4)。

    /run-schemes CRUD(方案唯一读写面)的请求/响应 wire 契约;
    isDefault/options(M10 RunOptions)为工作台键。批 2 起旧绑定三字段
    退役,带字面 → 422 指路。
    """
    model_config = _CAMEL

    @model_validator(mode="before")
    @classmethod
    def _reject_retired_bindings(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # 评审 P2-02:两种命名形态同拒 —— camelCase 是 alias 命中的,
            # snake_case 靠字段名(model_config populate_by_name);只拒
            # camelCase 时旧客户端换写法就被静默丢弃,误以为保存成功
            hit = [k for k in (
                "serviceBindings", "service_bindings",
                "accountComboId", "account_combo_id",
                "execConfigId", "exec_config_id") if k in data]
            if hit:
                raise ValueError(
                    f"binding_field_retired: 方案不再收 {', '.join(hit)}"
                    "(参与者与映射由执行配置承载;方案固定/直绑组合/服务"
                    "绑定已随剥离兼容层批 2 退役,绑定请写在执行配置行)")
        return data

    name: str = Field(min_length=1, max_length=64)
    is_default: bool = Field(default=False, alias="isDefault")
    data_set_ids: list[str] = Field(default_factory=list, alias="dataSetIds")
    # 断言注入条目(spec v2 §5):RunDialog 异常组多选,选中的条目与数据集
    # 行并列生成 case;default 空 = 旧方案缺键不炸。
    injection_entry_ids: list[str] = Field(default_factory=list,
                                           alias="injectionEntryIds")
    # 行级数据集选择(spec v3 §4)— 权威键;旧方案无此键 = 整库回读。
    data_set_selection: list[DataSetSelection] = Field(
        default_factory=list, alias="dataSetSelection"
    )
    # 剥离兼容层批 2(0086):方案旧绑定三件套(serviceBindings /
    # accountComboId / execConfigId)退役 —— 参与者与映射全部由执行配置
    # 承载,方案只是数据与参数。字面带进写面 422 ``binding_field_retired``
    # 指路(不静默忽略,不留第二个写面)。
    expected_revision: int | None = Field(default=None,
                                          alias="expectedRevision", ge=1)
    # §8.2(ADR-0003 #21):方案环境链位退役 —— 存量 payload
    # 里的 environmentId 键不再消费(数据保留,读侧忽略)。
    # RunOptions 形状(迁移完成,不再收旧平铺键)
    options: dict[str, Any] = Field(default_factory=lambda: {
        "step_from": None, "step_to": None,
        "n_runs": 1, "parallel": 1, "subscribe": None,
    })
    log_sub: Any = Field(default=None, alias="logSub")  # 预埋,同上


class ExportOverlay(BaseModel):
    """导出/预览的运行方案覆盖层(spec §8)。dataSetIds 有意不收 —
    导出是场景级产物,行级展开是非目标。环境显式位已随 §8.2 退役
    (导出地址按身份标签 > 项目默认 > 平台默认解析)。"""
    model_config = _CAMEL

    service_bindings: dict[str, ServiceBinding] = Field(default_factory=dict,
                                                        alias="serviceBindings")


class ParticipantOverride(BaseModel):
    """请求级的临时调整(第三步第三片,Q05「仅本次使用」):场景声明的一个
    「参与者 × 服务」这一次用哪个身份条目。``key`` / ``service`` = 场景
    ``config.participants`` 里的键与声明服务(二者定位到标签
    ``p-<键>-<服务>``);``identity`` = 登记的身份条目名(``aliasName``,与
    生效预览参与者行的 ``identity`` 同一个名字)。解析与校验只在
    ``execution_context.resolve_effective_context`` 一处,三个入口
    (发起 / 预检 / 生效预览)同调。

    挂在哪一层由入口定(第五步 5-3,Q08):单场景的请求顶层
    (``RunRequest.participantOverrides``);编排图与场景集**逐单元**给
    (``GraphUnitSpec.participantOverrides`` / 场景集发起与校验请求体里按
    单元键的那一份)—— 顶层的那一份与 graph 同发照旧 409。"""

    model_config = ConfigDict(populate_by_name=True,
                              str_strip_whitespace=True, extra="forbid")

    key: str = Field(min_length=1, max_length=32)
    service: str = Field(min_length=1, max_length=128)
    identity: str = Field(min_length=1, max_length=128)


class GraphControlSpec(BaseModel):
    """编排裁剪控制(重构方案):only = 试跑选中段(所选单元 + 传递
    上游,make 语义);toNode = 串联只跑到某一步。fromNode 刻意不收 ——
    执行器 from_node 切片要求被跳过的上游输出由外部提供,平台无从提供。"""

    model_config = _CAMEL

    only: list[str] = Field(default_factory=list)
    to_node: str | None = Field(default=None, alias="toNode")


class GraphUnitSpec(BaseModel):
    """C5:编排单元 —— 一个平台场景在 graph 里的一个节点。"""
    model_config = _CAMEL

    ref: str = Field(..., min_length=1, max_length=128)
    scenario_id: str = Field(alias="scenarioId",
                             pattern=r"^sc-[a-z0-9-]+$")
    needs: list[str] = Field(default_factory=list)
    shared: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    repeat: int = Field(default=1, ge=1, le=64)
    n_runs: int = Field(default=1, ge=1, le=64, alias="nRuns")
    # 单元粒度注入(条目 id 取自该场景的 assertion_registry)
    injection_entry_ids: list[str] = Field(default_factory=list,
                                           alias="injectionEntryIds")
    # 单元粒度服务绑定(与 graph 级合并,单元覆盖同名)。值收紧为
    # ServiceBinding(此前 Any —— 字符串别名会被
    # exec_auth_aliases 的 isinstance(dict) 分支静默跳过,清单/注入
    # 双漏;入站 API 上线前在 wire 面拒掉,不留给运行时静默丢弃)
    service_bindings: dict[str, ServiceBinding] = Field(default_factory=dict,
                                                        alias="serviceBindings")
    # ── 重构方案约束 5/第 6 处(单行内联 + 连线改名)──
    # 运行方案:空 = 该场景的默认方案
    scheme_id: str | None = Field(default=None, alias="schemeId")
    # 选定该单元唯一运行的一行;空 = 裸基线(不带数据集行)
    row: dict[str, Any] | None = Field(default=None, description=(
        "{datasetId, rowIndex}(0-based,与编辑器一致;缺省=裸基线)"))
    # 连线改名(上游输出名 → 本地输入名),对应执行器 UnitDecl.map
    map: dict[str, str] = Field(default_factory=dict)
    # 请求级显式执行配置(批 2:方案固定退役后的单元显式入口)——
    # 单元生效配置 = 这一行;缺省取该单元场景所属项目的默认行
    exec_config_id: int | None = Field(default=None, alias="execConfigId")
    # 逐单元的请求级临时调整(第五步 5-3,Q08 2026-12-28 用户评审定):这一个
    # 单元里「参与者 × 服务」这一次用哪个身份条目,形状与单场景请求顶层的
    # 那一份相同;units / before / after 的单元各自带各自的。并进该单元生效
    # 执行配置的参与者映射之后取用、账户都按最终身份(与库场景同一条解析,
    # graph_context.resolve_unit_contexts);四道核同码
    # participant_override_invalid 并带 unit。缺省 None / 空 = 没有。
    participant_overrides: list[ParticipantOverride] | None = Field(
        default=None, alias="participantOverrides")


class GraphSpec(BaseModel):
    """C5:suite 编排执行规格(D-6 保留横切面:gates/checks 可选)。"""
    model_config = _CAMEL

    mode: Literal["aggregate", "compose", "fanout", "chain"] = "aggregate"
    units: list[GraphUnitSpec] = Field(..., min_length=1)
    before: list[GraphUnitSpec] = Field(default_factory=list)
    after: list[GraphUnitSpec] = Field(default_factory=list)
    parallel: int = Field(default=1, ge=1, le=64)
    n_runs: int = Field(default=1, ge=1, le=64, alias="nRuns")
    # N1 横切面(D-6 保留):与引擎 GateDecl/CheckDecl 同形
    # M2 §9.6(W20):gates/checks 均改用生成物(镜像清零;wire 键
    # 单词无驼峰差,CheckDecl extra=forbid 即保存时校验)
    gates: list[GateDecl] = Field(default_factory=list)
    checks: list[CheckDecl] = Field(default_factory=list)
    # graph 级服务绑定(单元可覆盖);值收紧为 ServiceBinding(理由同
    # GraphUnitSpec.service_bindings:字符串别名在 wire 面 422,不静默跳过)
    service_bindings: dict[str, ServiceBinding] = Field(default_factory=dict,
                                                        alias="serviceBindings")
    # §8.2(ADR-0003 #21):图级环境显式位不承载 —— 逐单元按
    # 各自身份集合解析标签(身份 > 项目默认 > 平台默认),不整图拉平。
    # 裁剪控制(重构方案第 2 处:only / toNode;fromNode 不开放)
    control: GraphControlSpec | None = None


SCHEME_PAIR_REQUIRED_MESSAGE = (
    "expectedRevision 与 expectedSchemeUid 须同时提供(方案版本 = "
    "实体 + 修订;只比修订拦不住删除后同号重建)")


def scheme_version_pair_missing(expected_revision: int | None,
                                expected_scheme_uid: str | None) -> bool:
    """请求是否只带了方案版本两样里的一样。版本 = 实体 + 修订(方案编号
    删了会被复用、修订从 1 起,只比修订拦不住删除后同号重建)—— 预检、
    生效预览、发起三个入口都在解析入参时问这一句。"""
    return (expected_revision is None) != (expected_scheme_uid is None)


def require_scheme_version_pair(expected_revision: int | None,
                                expected_scheme_uid: str | None) -> None:
    """只带一样 → ``ValueError``;入参模型的原样转成 422。"""
    if scheme_version_pair_missing(expected_revision, expected_scheme_uid):
        raise ValueError(SCHEME_PAIR_REQUIRED_MESSAGE)


class RunRequest(BaseModel):
    """一次执行的配方(recipe):数据集/认证等全是纯值。

    Case 层已解散 — RunRequest 即配方本身,直接挂在 scenario 上。
    旧 ``env`` 字段已随 D2 退役;``environmentId``(authz M2a S2.1)后随
    §8.2 环境降级轮退役 — 旧客户端多发的这两类键被 pydantic 静默忽略,
    仅失效、不 422(重跑的环境回放走 dispatch 的 ``env_replay`` 参数,
    不经请求体)。
    """

    model_config = _CAMEL

    # P3 临时调用(设计 2026-11-02 §三):``scenarioId`` 与 ``steps`` 二选一
    # —— 同时出现或都缺失由路由判 422 ``run_target_ambiguous``(pydantic
    # 层只放宽为可选,互斥与错误码在入口统一给)。
    scenario_id: str | None = Field(
        default=None,
        alias="scenarioId",
        pattern=r"^sc-[a-z0-9-]+$",
        min_length=3,
        max_length=128,
    )
    # 临时调用的步骤(只对入站个人模式开放):平铺形状 {endpoint, service,
    # body?, strategy?},字段白名单/步数(1..10)/策略白名单在
    # services.adhoc_run 校验(错误码 adhoc_*),这里不建模 —— 与
    # ScenarioDraft.definition 同口径:plate /convert 是结构的最终权威。
    steps: list[dict[str, Any]] | None = Field(default=None)
    # 临时调用的版本覆盖 {系统: "<线>#<修订>"};缺省按别名所属环境版本线
    # 取线内最新修订(P3-D6)。
    release: dict[str, str] | None = Field(default=None)
    # D12:空列表 = 基线执行(一个隐式空覆盖行),不再强制 min_length=1
    data_set_ids: list[str] = Field(alias="dataSetIds", default_factory=list)
    # 行级数据集选择(spec v3 §4)— 权威键;两键同发时本键优先,dataSetIds 忽略
    data_set_selection: list[DataSetSelection] = Field(
        default_factory=list, alias="dataSetSelection"
    )
    # 服务键 → 别名(authz M2a S6;url/authAlias 退役 → 422)。旧凭证
    # 策略四字段(auths / inject_credentials / prefix / merge 策略)已
    # 退役(spec §6)— 旧客户端多发的顶层键被静默忽略,仅失效、不 422。
    service_bindings: dict[str, ServiceBinding] = Field(
        default_factory=dict, alias="serviceBindings"
    )
    # §8.2(ADR-0003 #21):environmentId 显式位全链不承载(UI/
    # API/webhook 均不再接受,旧键发送被静默忽略);执行标签按
    # 身份 > 项目默认 > 平台默认 自动解析。
    # 执行配置分层②(设计方案 §5):显式选定执行配置 —— 条目绑定换池
    # 取用、carry 覆盖区规则生效(项目区「默认不吃、显式吃」,决策 9)。
    # 缺省 None = 默认链(默认配置只吃私有区 carry;绑定不吃)。
    # 0072 起令牌与临时调用可携带(令牌只能显式选本人个人行或所属项目的
    # 行;临时调用只能选发起主体本人的个人行);编排图携带 → 409
    # exec_config_unsupported(单元自治);不属本人 → 404。
    exec_config_id: int | None = Field(default=None, ge=1,
                                       alias="execConfigId")
    # Q04(2026-12-22):执行配置的选取方式。"project_default" = 明确跟随
    # 场景所属项目的默认行(方案固定了也不用);缺省 None = 请求显式
    # execConfigId 优先,其次方案固定,再次项目默认(规则只在
    # execution_context.resolve_effective_context 一处)。与 execConfigId
    # 同发 422 exec_config_invalid(入口统一给)。
    exec_config_mode: Literal["project_default"] | None = Field(
        default=None, alias="execConfigMode")
    # authz M2a S8:凭证来源 —— 'personal'(缺省 None 同义)= 执行人个人
    # 条目装载;'project' = 场景所属普通项目的项目凭证(须是项目成员;
    # suite 编排暂不支持 → 409)。令牌调用禁止携带(_INBOUND_FORBIDDEN)。
    credential_source: Literal["personal", "project"] | None = Field(
        default=None, alias="credentialSource")
    # 请求级的临时调整(第三步第三片,Q05):[{key, service, identity}] ——
    # 场景声明的某个「参与者 × 服务」这一次用哪个身份条目,随发起清除、
    # 不改执行配置。并进参与者映射后与配置的映射走同一道门,派发时随
    # 换算表冻结。缺省 None / 空 = 没有。JWT 手动发起与令牌面(标准 / RAW,
    # 预检 / 预览 / 发起)同一条解析(第五步 5-1,Q06:令牌范围按调整后的
    # 最终身份比);临时调用携带 409 participant_overrides_unsupported(入口
    # 统一给);编排图与 graph 同发同样 409 —— 编排的调整逐单元给
    # (GraphUnitSpec.participantOverrides,第五步 5-3,Q08)。
    participant_overrides: list[ParticipantOverride] | None = Field(
        default=None, alias="participantOverrides")
    # 断言注入条目(spec v2 §5/§8):选中条目在 dispatch 时物化为注入族
    # (payload.assertion_registry → 基线 vars 覆写 + asserts patch),
    # 与数据集行并列生成 case;空 = 不注入。
    injection_entry_ids: list[str] = Field(default_factory=list,
                                           alias="injectionEntryIds")
    # ── M2 RunOptions 生成物形状(W19/B-4;Q4 结论:上限对齐 64)──
    # 执行参数不再平铺 — ``stepTo``/``nRuns``/``parallel``/``debug``
    # 四个顶层键退役,统一收进 ``runOptions``(内层键 snake_case,
    # 与生成物/执行器 ``POST /runs`` options 同形;RunScheme.options
    # 自 M10 起已是同一形状)。旧客户端多发的平铺键被 pydantic
    # 静默忽略,仅失效、不 422。
    # step_from/subscribe 在生成物形状里存在但平台派发链未接
    # (前者需要被跳过上游的输出由外部提供,后者无消费面)——
    # dispatch 侧显式 409,不静默丢弃。
    run_options: RunOptions | None = Field(
        default=None, alias="runOptions",
        description="执行指令(M2 RunOptions 生成物;缺省全默认)")
    # C5(P3-05):suite 编排执行 —— 非空时走 graph 链(单元 = 平台场景),
    # 数据集/注入在单元粒度声明;graph 链忽略顶层 dataSetIds/selection。
    graph: "GraphSpec | None" = Field(default=None, description="编排执行规格(C5)")
    # P3-07/C7:执行时选择报告定义 → 引擎 definition reporter 产出工件
    report_definition_id: int | None = Field(
        default=None, alias="reportDefinitionId",
        description="报告定义 id(P3-07;None = 默认报告)")
    # 方案溯源(spec §5,阶段③):config_json 快照语义 — 记录本次执行
    # 来自哪个方案(改名不断链:schemeId 权威,name 仅展示)。可选 —
    # 基线/旧客户端不传;纯记录,不参与任何分发语义。
    scheme_id: str | None = Field(default=None, alias="schemeId", max_length=128)
    scheme_name: str | None = Field(default=None, alias="schemeName", max_length=64)
    # 方案版本校验(2026-12-16 第五份评审):调用方看到的方案 revision。
    # 带了就与库里的当前版本比(与后续装配消费同一份方案行),不一致
    # 409 scheme_revision_conflict —— 入队快照锁得住随请求下发的绑定与
    # 参数,锁不住账户组合(派发时按方案现读)。缺省 None = 旧客户端,
    # 不校验;raw 裸配方不参与;重跑回放走首发快照,不校验。令牌调用
    # 可带(不在禁带清单里),同样校验,不静默忽略。
    expected_revision: int | None = Field(default=None, ge=1,
                                           alias="expectedRevision")
    # 2026-12-17 第六份评审 P1-01:方案编号取最小未用(删了会被复用),新
    # 方案的修订又从 1 起 —— 只比修订,「删除后同号同版重建」会被放行。
    # 版本 = 实体(schemeUid,库生成、不复用)+ 修订,两样须成对:只带
    # 一样 422(见 _expected_scheme_pair)。
    expected_scheme_uid: str | None = Field(
        default=None, alias="expectedSchemeUid", max_length=64)
    # 预检解析的执行配置与账户组合版本。缺省兼容旧客户端。
    expected_resource_version: str | None = Field(
        default=None, alias="expectedResourceVersion", max_length=128)
    # 改造计划 S05(2026-12-29 用户裁决 ①;剥离兼容层批 1,2026-12-31
    # 口径更新):新版交互契约标记。批 1 起换用语义已统一 —— 未显式选定
    # 时解析到的项目默认行对所有入口都按显式语义换用(来源仍报
    # project_default),不再随本标记分叉;本标记现在只启用**预检证据链**
    # (场景版本 + 输入凭据 + 409 precheck_input_changed)。与 execConfigMode
    # 并用不冲突。只配库场景的发起:令牌面禁带(_INBOUND_FORBIDDEN),
    # 临时调用 / 编排图携带 422 exec_config_invalid(入口给)。
    exec_config_contract: Literal["v2"] | None = Field(
        default=None, alias="execConfigContract")
    # v2 发起的预检证据(改造计划 S05;两样成对,缺一 422
    # precheck_evidence_missing,入口给):调用方在预检回包里看到的场景版本;
    # 预检签发的本次输入凭据(inputCredential,HMAC 签名、无状态)。服务端按
    # 实际派发输入逐项复核,变了 409 precheck_input_changed(并列 changed);
    # 凭据签名 / 主体不对 422 precheck_input_invalid。令牌面禁带。
    expected_scenario_revision: int | None = Field(
        default=None, ge=0, alias="expectedScenarioRevision")
    input_credential: str | None = Field(
        default=None, alias="inputCredential", max_length=4096)
    # 批次键(执行设计 §1.2/§6):前端队列逐条顺序发起时共用一个客户端
    # 生成的 batch_id,Execution.batch_id 落列、执行记录据此归并。可选 —
    # 单条发起(运行对话框/重跑)不传;纯归并键,不参与任何分发语义(每条
    # 仍是独立 Execution,批级执行策略本期不存在)。
    batch_id: str | None = Field(default=None, alias="batchId", max_length=64)
    # ── 入站调用面(webhook 设计 v3 P1 §4.4;JWT 调用可带但无回调语义)──
    # 调用方自定义引用键(回调原样带回,调用方对账用)
    client_ref: str | None = Field(
        default=None, alias="clientRef", max_length=128)
    # 回调路径覆盖(只允许路径段;空 = 用别名 callback_path)。路径段
    # 判定在入口路由(valid_callback_path,含协议/主机即 422)。
    callback_path: str | None = Field(
        default=None, alias="callbackPath", max_length=256)
    # ── 入站执行参数(设计 2026-11-13 决策 1)─────────────────────
    # 值字典:键须命中场景 paramSlots 白名单,值 string|number|boolean
    # (null 拒 —— 要表达空用空串)。键值合法性不入 pydantic(422 code/
    # fields 风格对齐 _reject_inbound_recipe),统一在路由入口
    # validate_inbound_params 五道闸校验(设计 §2.3)。空 dict = 缺省
    # (不入校验、不触 strict)。派发段合成为单虚行走数据集行既有通路
    # (决策 5)。M1 禁令表不含 params —— 新键天然放行(设计 §9)。
    params: dict[str, Any] | None = Field(
        default=None, alias="params",
        description="入站执行参数(须命中场景 paramSlots 契约)")

    # ── 派生读取面(W19):调用方按习惯属性读执行参数 ─────────────
    # 值的唯一权威 = run_options(缺省 = RunOptions() 全默认);
    # 这些 property 只是薄投影,不另立状态。
    @property
    def opts(self) -> RunOptions:
        return self.run_options if self.run_options is not None else RunOptions()

    @property
    def n_runs(self) -> int:
        return self.opts.n_runs

    @property
    def parallel(self) -> int:
        return self.opts.parallel

    @property
    def step_to(self) -> int | None:
        return self.opts.step_to

    @property
    def debug(self) -> DebugSpec | None:
        return self.opts.debug

    @model_validator(mode="after")
    def _expected_scheme_pair(self) -> RunRequest:
        """``expectedRevision`` 与 ``expectedSchemeUid`` 要么都带、要么都不带。"""
        require_scheme_version_pair(
            self.expected_revision, self.expected_scheme_uid)
        return self


class RunResponse(BaseModel):
    model_config = _CAMEL

    run_id: str = Field(alias="runId", min_length=1)
    # Numeric Execution row backing this dispatch — lets the frontend jump
    # straight to /executions/{id} (the string runId alone has no route).
    execution_id: int = Field(alias="executionId")
    # 执行身份模式(webhook v4 §4.4):personal = 个人 gtk_ 令牌属主,
    # platform = 平台令牌(__platform__ 系统用户)。JWT 前端恒
    # personal —— 字段为入站调用方而设,前端可忽略。
    identity_mode: str = Field(default="personal", alias="identityMode")


# ─── preview-plate ─────────────────────────────────────────────────
class PreviewPlateIn(ScenarioDraft):
    """POST /scenarios/preview-plate 请求体:ScenarioDraft + 可选 overlay。

    ``overlay`` 不传 → 与旧 ScenarioDraft 行为完全一致(向后兼容,
    spec §8);传入则 convert 产物经 materialize_run_copy 物化(明文
    绑定/凭证注入 POST-convert 位点,不过 plate)。
    """

    overlay: ExportOverlay | None = None


class PreviewPlateError(BaseModel):
    model_config = _CAMEL

    path: str = Field(min_length=1, max_length=512)
    message: str = Field(min_length=1, max_length=1024)


class PreviewPlateResponse(BaseModel):
    """Return shape for POST /scenarios/preview-plate.

    导出场景时前端用 ``converted`` 字段拿 Plate 转换后的"可执行"用例结构
    (已合并 config/services/setup/teardown,字段归一化) — 这就是 GIMBAL
    实际运行时的输入。``errors`` 是 Plate 返回的字段级校验错。
    """

    model_config = _CAMEL

    ok: bool
    errors: list[PreviewPlateError] = Field(default_factory=list)
    # Plate /convert 转换后的场景 dict (consumer="platform")
    converted: dict[str, Any] | None = None


# ─── star ──────────────────────────────────────────────────────────
class StarIn(BaseModel):
    model_config = _CAMEL

    starred: bool


# ─── composite read-side shapes ────────────────────────────────────
class ScenarioCapabilities(BaseModel):
    """行级能力位(DP-08 一期;services/row_caps 单源求值):类型开关
    (§7 L3)∧ 表 B 授权谓词 ∧ 行状态。True = 对应入口对当前主体开放,
    端点仍各自把关;False 的格前端隐藏入口。``copy`` 只说源侧(这一行能不能
    复制走),目标项目由目标侧的创建门另判。"""

    model_config = _CAMEL

    edit: bool
    schemes: bool
    run: bool
    export: bool
    exportByScheme: bool
    # ``copy`` 与 BaseModel.copy 同名,字段名加下划线、线上名保持 copy
    copy_: bool = Field(alias="copy")
    share: bool
    promote: bool
    publish: bool
    unpublish: bool
    transfer: bool
    delete: bool


class Scenario(BaseModel):
    """Read shape for a Scenario (list / detail / create response)."""

    model_config = _CAMEL

    meta: ScenarioMeta
    steps: list[dict[str, Any]] = Field(default_factory=list)  # plate step dicts
    # Optional round-trip of the persisted sub-structure for composer reload.
    # Absent → frontend rebuilds defaults; present on rows saved by the
    # container schema (definition/orchestration).
    config: dict[str, Any] | None = None
    resource: dict[str, Any] | None = None
    orchestration: Orchestration | None = None
    data_set_count: int = Field(default=0, ge=0, alias="dataSetCount")
    scheme_count: int = Field(default=0, ge=0, alias="schemeCount")
    step_count: int = Field(default=0, ge=0, alias="stepCount")
    tags: list[str] = Field(default_factory=list)
    starred: bool = False
    # private(默认,仅 owner/admin 可读)| public(所有登录用户可读)
    visibility: str = Field(default="private")
    # S7.1:所属项目 id(项目徽标;None = 私有)
    projectId: int | None = None
    # 行级能力位 + 公共副本存在性:带 viewer 的读形态(详情 / 保存 / 新建 /
    # 复制回包)恒带全 —— 前端以回包替换详情对象时不被覆盖成空;系统管道
    # 调用(无主体)为 None。
    capabilities: ScenarioCapabilities | None = None
    hasPublicCopy: bool | None = None
    # 凭证治理行为规则④(阶段 2):本次保存手配新建的凭证引用名清单
    #(连带触发暂停集成实例复活);无新建 = None。读面(列表/详情)
    # 恒 None,只在 create/PUT 响应上出现。
    new_auths: list[str] | None = Field(default=None, alias="newAuths")


# ─── M1 列表响应投影(PG迁移方案 §7 M1 / §4.1)────────────────────────
class ScenarioListItem(BaseModel):
    """列表行形态 — 响应投影:不含 steps/config/resource/orchestration
    (payload 重的字段),列表页只消费 meta 摘要 + 计数 + starred。

    服务端查询仍是全表加载 payload + Python 过滤(M1 不假装拿到 SQL 端
    过滤——那是 M3 生成列上线后的事);本形态砍的是**响应体**,不是查询。
    """

    model_config = _CAMEL

    meta: ScenarioMeta
    data_set_count: int = Field(default=0, ge=0, alias="dataSetCount")
    scheme_count: int = Field(default=0, ge=0, alias="schemeCount")
    step_count: int = Field(default=0, ge=0, alias="stepCount")
    # 声明变量数(列表「变量」列;count only,config 本体不出列表)
    var_count: int = Field(default=0, ge=0, alias="varCount")
    tags: list[str] = Field(default_factory=list)
    starred: bool = False
    visibility: str = Field(default="private")
    # S7.1:所属项目 id(项目徽标;null = 私有)
    projectId: int | None = None
    # 行级能力位(项目镜头列表恒带;全局聚合列表为 null)+ 公共副本存在性
    capabilities: ScenarioCapabilities | None = None
    hasPublicCopy: bool | None = None


class ScenarioOptionsItem(BaseModel):
    """``?fields=options`` 轻量元数据形态(§4.2)——选择器与名称映射专用,
    砍掉四处「为拿名字拉全量场景表」。可见性口径与列表一致(member =
    自己 + public / admin = 全量,由路由层保证)。"""

    model_config = _CAMEL

    scenario_id: str = Field(alias="scenarioId")
    name: str
    visibility: str = Field(default="private")
    owner: str = Field(default="")
    # 所属项目(改造计划 S15):执行器入队时按它取该项目的新入口开放状态
    # (跟随项目默认的换用按项目开放);私有空间 / 公共库也是项目 id
    project_id: int | None = Field(default=None, alias="projectId")


class ScenarioListOut(BaseModel):
    """Page 信封(§4.1 统一列表契约):{items, total, page, pageSize}。"""

    model_config = _CAMEL

    items: list[ScenarioListItem]
    total: int
    page: int
    page_size: int = Field(alias="pageSize")


class ScenarioOptionsOut(BaseModel):
    """options 形态共用同一 Page 信封(§4.1)。"""

    model_config = _CAMEL

    items: list[ScenarioOptionsItem]
    total: int
    page: int
    page_size: int = Field(alias="pageSize")


__all__ = [
    "DataSet",
    "DataSetDraft",
    "DataSetSelection",
    "DataSetSummary",
    "ExportOverlay",
    "Orchestration",
    "PreviewPlateError",
    "PreviewPlateIn",
    "PreviewPlateResponse",
    "RunRequest",
    "RunResponse",
    "RunScheme",
    "Scenario",
    "ScenarioCapabilities",
    "ScenarioDraft",
    "ScenarioListItem",
    "ScenarioListOut",
    "ScenarioMeta",
    "ScenarioOptionsItem",
    "ScenarioOptionsOut",
    "ServiceBinding",
    "StarIn",
    "StepOrchestration",
]
