"""graph_units.py — 编排单元 → 可物化的场景(suite 编排执行链的第一段)。

编排页产出 ``GraphRunRequest``(单元 = 平台场景 ref + 数据集/注入/绑定 +
乘法)。这里逐单元加载平台场景 → compose(行值合入 vars + 断言条目 patch)
→ 方案与单元级绑定合并,产出后面几段共用的「已解析单元」:逐单元执行
上下文的解析、派发前判定与冻结(``graph_context``)、物化与执行
(``graph_dispatch``)。校验 / 预览面也从这一段开始。

:class:`GraphDispatchError` 定义在这一层(最底层、不依赖同组的别的模块),
两个上层模块与路由层用的都是同一个类。
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import scenario_store, scheme_store
from .run_injection import compose_injection_scenario
from .run_prepare import compose_scenario, find_dataset_by_id, row_binding_refs

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = [
    "GraphDispatchError",
    "referenced_services_of",
    "resolve_graph_units",
    "unit_merged_bindings",
]


class GraphDispatchError(Exception):
    """编排物化失败(场景缺失/convert 拒绝);路由层 → 4xx。

    ``code``:与库场景派发面同码的领域结论(执行配置不可用、绑定别名
    失效、参与者缺口 / 撞名 / 映射失效、标签混拼)—— 调用方按它报码;
    ``execution_context_changed`` 只在 Worker 物化阶段出现(引用的账户行
    已不存在、或还在但所属系统 / 环境 / 凭证池变了;快照与图的单元对不上),
    不进 HTTP 面;None = 一般的物化失败。
    ``unit``:出问题的单元 ref;``extra``:随码带回的定位信息(与派发面
    同形状)。"""

    def __init__(self, message: str, *, code: str | None = None,
                 unit: str | None = None, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.unit = unit
        self.extra = extra or {}


async def resolve_graph_units(
    db: AsyncSession, units: list[dict], owner_id: int,
) -> list[dict]:
    """编排单元(ref)→ 物化后的 gimbal 场景 dict 列表。

    单元规格:{ref, scenarioId, schemeId?, row?, dataSetIds?,
    injectionEntryIds?, serviceBindings?, nRuns?, repeat?, needs?,
    shared?, inputs?, map?}。

    重构方案约束 5(单行内联):``schemeId``(空 = 默认方案)+ ``row``
    {datasetId, rowIndex}(空 = 裸基线)选定该单元唯一运行的一行;
    方案的服务绑定随行合入(单元级覆盖同名);row 为空 =
    ``compose_scenario(payload, {})`` 裸基线(run_prepare)。
    """
    resolved: list[dict] = []
    for u in units:
        scen = await scenario_store.get_row(db, u["scenarioId"])
        if scen is None:
            raise GraphDispatchError(
                f"unit {u['ref']!r}: scenario not found: {u['scenarioId']}")
        payload = dict(scen.payload or {})

        # ── 约束 5:方案 + 单行选择(评审四轮 P2-5:与预检共用
        #    resolve_unit_scheme 单源,单元选择语义不再两处漂移)─────
        scheme, scheme_err = await scheme_store.resolve_unit_scheme(
            db, u["scenarioId"], scheme_id=u.get("schemeId"),
            row_spec=u.get("row"))
        if scheme_err is not None:
            raise GraphDispatchError(f"unit {u['ref']!r}: {scheme_err}")
        if scheme is not None and scheme.get("repairStatus") == "blocked":
            # §20.3 装配闸(评审五轮 P1-1):blocked 方案不得进入执行
            # 物化 —— 本函数是 validate 预检 / 凭证清单(missing_auth_
            # aliases)/ materialize_graph 的共同单源,任一路径都在此拦下,
            # 预检与执行契约不再漂移
            raise GraphDispatchError(
                f"unit {u['ref']!r}: 方案 {scheme.get('schemeId')} 为 "
                f"blocked({scheme.get('repairReason') or '装配受阻'}),"
                "须先修复(§20.3 装配闸)")
        row_spec = u.get("row")      # 行选择语义归 resolve_unit_scheme,
                                     # 行内容仍在此处解析
        row_dict: dict = {}
        if row_spec:
            ds_id = row_spec.get("datasetId")
            try:
                ri = int(row_spec.get("rowIndex", 0))
            except (TypeError, ValueError) as e:
                # 评审五轮 P2-4:非法 rowIndex 是**用户输入错误**,归
                # GraphDispatchError(4xx 面)—— 普通 ValueError 会被
                # validate 的基础设施降级分支吞成 degraded warning,
                # 「预检通过 + 执行期失败」契约失信
                raise GraphDispatchError(
                    f"unit {u['ref']!r}: rowIndex 须为整数,收到 "
                    f"{row_spec.get('rowIndex')!r}") from e
            ds = await find_dataset_by_id(db, ds_id)
            if ds is None or ds.scenario_id != u["scenarioId"]:
                raise GraphDispatchError(
                    f"unit {u['ref']!r}: dataset not found: {ds_id}")
            rows = list(ds.rows or [])
            if ri < 0 or ri >= len(rows):
                raise GraphDispatchError(
                    f"unit {u['ref']!r}: rowIndex {ri} out of range for "
                    f"{ds_id} (0..{len(rows) - 1})")
            row_dict = rows[ri] or {}
            if row_binding_refs(row_dict):
                # M2b Q3:套件编排首版不支持行账号列(凭证全图解析一次)
                raise GraphDispatchError(
                    f"unit {u['ref']!r}: dataset_binding_unsupported —— "
                    "suite 编排暂不支持数据集账号列(@slot.<槽>)")
        if row_dict and scenario_store.is_foreign_viewer(
                owner_id, scen.owner_id):
            # authz W6:跑他人场景(引用/suite 成员)—— 数据集敏感列剥
            # (原件不动;内置凭证由 materialize 处属主规则当空)
            row_dict = scenario_store.strip_sensitive_columns([row_dict])[0]
        composed = compose_scenario(payload, row_dict)

        entries = u.get("injectionEntryIds") or []
        if entries:
            # 注入条目 patch 在 payload.assertion_registry 里取;编排页
            # 单元粒度注入沿用同一通道(重构方案:条目 id 来自 mode_config)
            registry = (composed.get("assertion_registry") or {}).get(
                "entries") or []
            for eid in entries:
                # isinstance 守卫(I-01 存量兜底):非对象条目(junk)在此
                # 会 e.get AttributeError → 500 掀掉整个编排物化。写侧闸
                # (validate_registry_shape)只管新写入;存量行由本过滤
                # 跳过(run_dispatcher 选中段同款)。
                entry = next(
                    (e for e in registry
                     if isinstance(e, dict) and e.get("id") == eid), None)
                if entry is not None:
                    composed = compose_injection_scenario(composed, entry)
        unit = u
        # M3 执行装配:组合垫底(Suite 图面,v4 §3.2「resolve_graph_units
        # 取方案处垫底,图/单元覆盖自然在上」)—— 方案 serviceBindings
        # 先垫组合条目(显式列 → 条目映射单源),再与单元级合并;
        # 组合行缺失近不可达(FK NO ACTION + in-use 409),垫底空即
        # 别名不解析 → 后续缺槽 fail-fast 兜底。
        if scheme and (scheme.get("serviceBindings")
                       or scheme.get("accountComboId") is not None):
            from ..schemas.scenario_composer import scrub_retired_bindings
            from .account_combo import combo_base, pad_bindings

            scheme_b = pad_bindings(
                scrub_retired_bindings(scheme.get("serviceBindings")),
                await combo_base(db, scheme.get("accountComboId")))
            unit = {**u, "serviceBindings": {
                **scheme_b, **(u.get("serviceBindings") or {})}}
        resolved.append({
            "unit": unit,
            "scenario_row": scen,
            "composed": composed,
            # 方案不携带环境链位(§8.2):环境解析走标签链单源。
            # 方案 wire(dict)随行带出:单元的生效执行上下文读它固定的执行
            # 配置(Q04 —— 与库场景同一个解析入口;组合已在上面的绑定里垫过,
            # 解析器对 dict 不再垫)
            "scheme": scheme,
        })
    return resolved


def unit_merged_bindings(graph_req: dict, unit: dict) -> dict[str, dict]:
    """单元生效服务绑定 = 图级 ∪ 方案级(resolve_graph_units 已随行合入
    unit)∪ 单元级(后者覆盖同名)—— 逐单元的生效执行上下文
    (resolve_unit_contexts)与物化(materialize_run_copy)共用同一份,
    清单/注入面不漂移。
    """
    return {**(graph_req.get("serviceBindings") or {}),
            **(unit.get("serviceBindings") or {})}


def referenced_services_of(resolved: list[dict]) -> list[str]:
    """已解析单元里步骤 ``call.service`` 引用的服务键(排序去重)。
    ``r["composed"]`` 是 compose_scenario 产物 = 已解包的 definition 本体,
    直接读 steps,勿再过 definition_from_payload(按容器调恒得 [])。"""
    out: set[str] = set()
    for r in resolved:
        steps = (r["composed"] or {}).get("steps") or []
        for st in (x for x in steps if isinstance(x, dict)):
            svc = (st.get("call") or {}).get("service")
            if svc:
                out.add(svc)
    return sorted(out)
