"""graph_dispatch.py — C5(P3-05):suite 编排执行链(平台 → 执行器 graph)。

编排页产出 ``GraphRunRequest``(单元 = 平台场景 ref + 数据集/注入/绑定 +
乘法),本服务把它物化成 gimbal ``SuiteGraph``:

  1. 逐单元加载平台场景 → compose(行值合入 vars + 断言条目 patch)
     —— :func:`graph_units.resolve_graph_units`;
  2. 逐场景经 plate ``/convert`` 得 gimbal 形态(call 步骤、剥平台视图);
  3. ``materialize_run_copy`` 物化 run 副本(users 合并 / services 物化
     /carry 注入 —— 与单场景链同语);
  4. 组装 ``SuiteGraph``(mode/before/after/needs/shared/repeat/
     policy_kwargs/parallel/gates/checks)+ N4 乘法参数;
  5. 落盘 case.json 后 ``gimbal run launch --n-runs/--parallel`` 单
     spawn 执行(乘法/并发全部在执行器;事件流经 _EventIngester 入库,
     台账按单元投影 —— 与 P2 链共用)。

判定门(gates)/横切断言(checks)随 graph 下发,由引擎 N1 消费。

这一组三个模块,本模块是物化与执行、也是对外面(路由层与 Worker 只认
这里;逐单元上下文的按请求解析 / 派发前判定 / 派发时冻结在
:mod:`graph_context`,单元 → 可物化场景在 :mod:`graph_units`,名字在这里
原位重导出)。

执行事实在派发那一刻算一次、冻结:``pre_dispatch_check`` → ``freeze_graph``
产出逐单元的执行上下文快照(单元场景定义、映射、账户引用、地址、carry),随
任务下发;``materialize_graph`` 有快照就**只消费**(不重读场景、不解析、不查
表),入队之后改了场景 / 映射 / 条目 / 配置 / 地址,在途的执行用的仍是派发
时那一份。没有快照的按请求解析只留给校验 / 预览面 —— Worker 没有快照在
调用面就明确失败,走不到这一面。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import db as db_module
from . import plate_client, run_prepare, service_aliases
from .graph_context import (
    auth_aliases_ambiguous_message,
    auth_aliases_missing_message,
    env_mixed_error,
    freeze_graph,
    merge_unit_auths,
    pre_dispatch_check,
    resolve_unit_contexts,
    unit_own_auths,
)
from .graph_units import (
    GraphDispatchError,
    referenced_services_of,
    resolve_graph_units,
    unit_merged_bindings,
)
from .run_materialize import materialize_run_copy

__all__ = [
    "GraphDispatchError",
    "auth_aliases_ambiguous_message",
    "auth_aliases_missing_message",
    "env_mixed_error",
    "execute_graph",
    "freeze_graph",
    "materialize_graph",
    "merge_unit_auths",
    "pre_dispatch_check",
    "referenced_services_of",
    "resolve_graph_units",
    "resolve_unit_contexts",
    "unit_merged_bindings",
    "unit_own_auths",
]

#: 「账户已不存在 / 已变化」文案最多点名的单元数(完整明细在 extra["changes"])
_GONE_TEXT_MAX_UNITS = 3


def _account_gone_error(refs: list[str], slot_maps: list[dict],
                        alias_lists: list[list],
                        gone: run_prepare.PickedAccountGone) -> GraphDispatchError:
    """装载凭证时发现派发时取用的账户不能再用:行已经不在(``PickedAccountGone``)
    或还在、所属系统 / 环境 / 凭证池变了(``PickedAccountMoved``,第二十七轮
    评审 P1-02)。同 ``execution_context_changed`` 的形状(``extra["changes"]``:
    逐单元「派发时落到的账户 → 已不存在 / 已变化」),逐个点名用到它的单元
    —— 不带着少了一份凭证的清单、或改后坐标对不上的凭证下发。文案最多点名
    3 个单元 —— dispatcherError 截断到 512 字,单元多时后面的单元进不了原因
    栏;完整明细在 extra 与日志。三个清单同序(单元 ref、换算表、注入清单)。"""
    moved = isinstance(gone, run_prepare.PickedAccountMoved)
    headline = ("派发时取用的账户所属系统、环境或凭证池已变化" if moved
                else "派发时取用的账户已不存在")
    per_account = ("的所属系统、环境或凭证池已变化" if moved else "已不存在")
    changes = [
        {"unit": ref, "field": "accounts",
         "was": gone.slots[slot_map.get(a, a)],
         "now": "moved" if moved else "missing"}
        for ref, slot_map, aliases in zip(refs, slot_maps, alias_lists)
        for a in dict.fromkeys(aliases) if slot_map.get(a, a) in gone.slots]
    by_unit: dict[str, list[int]] = {}
    for c in changes:
        by_unit.setdefault(c["unit"], []).append(c["was"])
    named = list(by_unit.items())[:_GONE_TEXT_MAX_UNITS]
    detail = ";".join(
        f"单元 {ref}:" + "、".join(f"取用的账户 #{a} {per_account}" for a in ids)
        for ref, ids in named)
    if len(by_unit) > _GONE_TEXT_MAX_UNITS:
        detail += f";等 {len(by_unit)} 个单元"
    return GraphDispatchError(
        f"{headline} —— {detail}",
        code="execution_context_changed", unit=changes[0]["unit"],
        extra={"changes": changes})


async def materialize_graph(
    db: AsyncSession,
    owner_id: int,
    graph_req: dict,
    *,
    full: bool = False,
    env: Any = None,
    cred_project_id: int | None = None,
    context: dict | None = None,
) -> dict:
    """GraphRunRequest dict → gimbal SuiteGraph dict(不执行)。

    ``cred_project_id``(S8 收口):非空 = 本次编排选用项目凭证 —— 全图
    凭证从该项目的项目凭证池取用(缺省 = 发起人个人池)。

    ``context``:派发时冻结的逐单元执行上下文(:func:`graph_context.
    freeze_graph`,Worker 认领的任务配方带来)。给了就**只消费** —— 单元场景
    定义、映射、账户引用、地址、carry 都取快照里的那一份,不重读场景、不解析
    上下文、不查地址、不建 carry;只做 plate 版本线(执行期事实)、convert、
    按引用装载凭证与物化。入队之后改了场景 / 映射 / 条目 / 配置 / 部署地址,
    在途的执行用的仍是派发时那一份。引用的账户行已经不在了、或还在但所属
    系统 / 环境 / 凭证池变了,抛 ``execution_context_changed``,不下发。

    没有快照 = 按请求解析,**只给校验 / 预览面**(``routers/suites`` 的
    validate / 预览):Worker 没有快照在调用面就明确失败,走不到这一面。

    graph_req:{mode, units:[{ref,scenarioId,...}], before?, after?,
    parallel?, gates?, checks?, nRuns?}。

    ``full=True`` 返回台账 bundle:
    ``{graph, m2_info, meta_plate, endpoints_used, unanchored_services}``
    —— 版本模型三件套(plate_pins/baseline_*/m2_hash)对 suite 执行
    与单场景同口径。
    """
    from . import execution_snapshot as _es

    mode = graph_req.get("mode") or "aggregate"
    if mode not in ("aggregate", "compose", "fanout", "chain"):
        raise GraphDispatchError(f"unknown mode: {mode!r}")

    all_units = [
        *graph_req.get("before", []),
        *graph_req["units"],
        *graph_req.get("after", []),
    ]
    refs_in_order = [u.get("ref") for u in all_units]
    frozen = _es.FrozenGraph(context) if context is not None else None
    resolved: list[dict] = []
    if frozen is not None:
        # 快照与图对不上(配方损坏 / 被改过)= 不猜,明确失败
        if frozen.refs() != refs_in_order:
            raise GraphDispatchError(
                "执行上下文快照与编排图的单元对不上",
                code="execution_context_changed")
        composed_list: list[dict] = frozen.definitions()
    else:
        resolved = await resolve_graph_units(db, all_units, owner_id)
        composed_list = [r["composed"] for r in resolved]

    # RS3 §6.3/R25:同一 Suite 内同一系统版本线必须一致,执行统一到
    # 可用集合交集的最新修订;不一致/无交集 → 拒绝(错误码随
    # GraphDispatchError 面 4xx)。plate 不可用时跳过检查(resolve 内
    # 部已按成员降级,与单场景执行同口径)。
    # composed 是 compose_scenario 的产物 —— 已解包的 definition 本体,
    # 不是容器;check_and_resolve_suite_versions 按容器形状读
    # definition.meta,调用侧须包一层 {"definition": composed}。
    # 版本线是执行期事实(用户 2026-12-22 定不冻结):有快照也在这里解析。
    from .suite_version import check_and_resolve_suite_versions
    suite_pins: dict[str, str] = {}
    if any(((c.get("meta") or {}).get("plate")) for c in composed_list):
        # check_and_resolve 按容器形状读 definition.meta —— 包一层
        try:
            suite_pins = await check_and_resolve_suite_versions(
                [{"definition": c} for c in composed_list])
        except Exception as exc:  # plate 不可达 → 与单场景一致地失败
            from .plate_client import PlateUnavailableError
            if isinstance(exc, PlateUnavailableError):
                raise
            raise GraphDispatchError(str(exc)) from exc
        for c in composed_list:
            meta_plate = (c.get("meta") or {}).get("plate") or {}
            for sys_, eff in suite_pins.items():
                if sys_ in meta_plate:
                    meta_plate[sys_] = eff

    unit_urls: list[dict[str, str]]
    unit_auths: list[list]
    carry_ctxs: list
    if frozen is not None:
        # 只消费:地址、凭证(按账户引用装载)、carry 都取快照里的那一份
        unit_urls = frozen.addresses()
        try:
            own = await frozen.load_unit_auths(db_module.SessionLocal)
        except run_prepare.PickedAccountGone as e:
            raise _account_gone_error(
                frozen.refs(), frozen.slot_maps(), frozen.alias_lists(),
                e) from None
        unit_auths = merge_unit_auths(frozen.alias_lists(), own)
        carry_ctxs = frozen.carry_contexts()
    else:
        # 按请求解析(校验 / 预览面):认证、绑定、参与者与标签逐单元,与库
        # 场景同一条解析链(resolve_unit_contexts → execution_context 单源)
        # —— 绑定校验、注入清单、参与者来源、标签各解析一次;派发前判定
        # (pre_dispatch_check)与这里共用同一份。逐单元而非按服务压平:两个
        # 单元给同一服务选不同别名(或同一声明名映射到不同条目)时,压平会
        # 后写覆盖先写。
        ctxs = await resolve_unit_contexts(db, graph_req, resolved, owner_id)
        # §8.2 标签解析逐单元(上下文里已按**自身有效身份集合**解析:身份 >
        # 该单元场景项目默认 > 平台默认)。重放(``env`` 非空)仍整图生效 ——
        # 那是当次执行的事实。混拼在单元内 → GraphDispatchError(派发前
        # pre_dispatch_check 已按同一句判过);查表失败该单元地址降级空表。
        urls_by_ref: dict[str, dict] = {}
        unit_envs: dict[str, int | None] = {}
        for r, ctx in zip(resolved, ctxs):
            ref = r["unit"]["ref"]
            if env is not None and env.env_id is not None:
                ue = env                  # 重放:整图生效
            elif ctx.env is None and ctx.env_mixed:
                raise env_mixed_error(ref, ctx)
            else:
                ue = ctx.env
            unit_envs[ref] = ue.env_id if ue is not None else None
            try:
                urls_by_ref[ref] = await service_aliases.base_urls_for(
                    db, referenced_services_of([r]), env=ue)
            except Exception:  # noqa: BLE001 — 降级必须可见(与 prepare_exec
                # 同位置 warning 口径对齐)
                logger.opt(exception=True).warning(
                    "graph_dispatch: 单元 {} 地址解析失败 → "
                    "env=None + 空地址表(该单元执行将缺地址)", ref)
                unit_envs[ref] = None
                urls_by_ref[ref] = {}
        # §8.3:取用不校验标签 —— 无环境位(取用解析按池资格,不按环境);
        # 每单元带自己的换算表(参与者标签 / 换用目标 → 取用条目)。本单元
        # 映射到的条目解不到账户(缺账户 / 歧义)时,这一格里就没有它的凭证,
        # 不让别的单元的同名标签补位(merge_unit_auths)。
        unit_auths = merge_unit_auths(
            [ctx.auth_aliases for ctx in ctxs],
            await unit_own_auths(db_module.SessionLocal, owner_id, ctxs,
                                 cred_project_id=cred_project_id))

        # 0072(计划切片 2):graph 单元自治 —— 各单元按**单元场景所属项目**的
        # 项目默认行(load_choice 单源,同手动执行;无默认行 = 无配置层);方案
        # 固定了执行配置的单元用固定的那一行(Q04,解析器已按「显式」处理)。
        # 默认行存在而发起人无 use 面 → 拒(fail-closed,「默认失权被拒」),
        # 编排面按 exec_config_not_found 失败。
        # 本片消费配置的 **carry 层**(覆盖/删除,验收 6 的 region/
        # timeout/locale 一致性)与参与者映射(并进换算表,随凭证装载);
        # 默认行的旧换用绑定与库场景同口径 —— 只在显式选定(或方案固定)配置
        # 时生效,否则不换用;圈定对编排单元不设闸(与此前一致)。
        from .exec_config import carry_overrides_for, carry_removals_for
        unit_exec: list[dict] = []
        for ctx in ctxs:
            _removals = carry_removals_for(ctx.exec_cfg)
            unit_exec.append({
                "exec_overrides": carry_overrides_for(ctx.exec_cfg),
                "exec_removals": ({k: list(v) for k, v in _removals.items()}
                                  if _removals else None)})

        # carry **按单元**构建(carry 上下文按步骤下标索引,不能跨
        # 单元共用);单单元失败降 None 不阻塞。
        # 逐单元 carry 作用域:单元场景项目(UPC M2 起 scenarios.project_id
        # NOT NULL —— 旧「project_id 空 = 私有区 → 执行人个人层」分支
        # 恒不走,评审登记为死分支,M3 清理:个人层 carry 由私有空间
        # project_id 天然承载,user_id 恒 None)。
        # §8.9 实例档:逐单元执行标签(env_mixed 已拦,单值)下传作实例键
        # 坐标;绑定选别名 → carry 别名键随之切换
        carry_ctxs = await run_prepare.unit_carry_contexts(
            db_module.SessionLocal, [r["composed"] for r in resolved],
            [{"project_id": r["scenario_row"].project_id,
              "user_id": None,
              "env_id": unit_envs.get(r["unit"]["ref"]),
              "bindings": unit_merged_bindings(graph_req, r["unit"]),
              **unit_exec[i]}
             for i, r in enumerate(resolved)])
        unit_urls = [urls_by_ref.get(ref, {}) for ref in refs_in_order]

    unit_payloads: dict[str, dict] = {}
    m2_info: dict | None = None
    for i, composed in enumerate(composed_list):
        # plate convert(gimbal 形态)
        convert = await plate_client.convert(composed)
        # M2 §5.1:/convert 响应附带构建身份(全部单元同源,取首个)
        if m2_info is None and convert.get("m2"):
            m2_info = convert["m2"]
        converted = (convert.get("converted") or {})
        materialized = materialize_run_copy(
            converted,
            resolved_auths=unit_auths[i],
            # v2.10 §11.1:执行链不吃内置凭证(禁止资产内嵌秘密,改
            # 授权凭证引用)—— users 唯一来源 = resolved_auths。
            carry_context=carry_ctxs[i],
            alias_base_urls=unit_urls[i],
        )
        unit_payloads[refs_in_order[i]] = materialized

    def _decl(u: dict) -> dict:
        d: dict[str, Any] = {
            "ref": u["ref"],
            "scenario": unit_payloads[u["ref"]],
        }
        if u.get("needs"):
            d["needs"] = u["needs"]
        if u.get("shared"):
            d["shared"] = u["shared"]
        if u.get("inputs"):
            d["inputs"] = u["inputs"]
        if u.get("map"):
            # 连线改名(重构方案第 6 处):_decl 手工挑键,须显式写出
            # 才能透到执行器 UnitDecl.map
            d["map"] = u["map"]
        if u.get("repeat"):
            d["repeat"] = u["repeat"]
        policy_kwargs: dict = {}
        if u.get("nRuns") and u["nRuns"] > 1:
            policy_kwargs["n_runs"] = u["nRuns"]
        if policy_kwargs:
            d["policy_kwargs"] = policy_kwargs
        return d

    graph: dict[str, Any] = {
        "kind": "graph",
        "mode": mode,
        "units": [_decl(u) for u in graph_req["units"]],
    }
    if graph_req.get("before"):
        graph["before"] = [_decl(u) for u in graph_req["before"]]
    if graph_req.get("after"):
        graph["after"] = [_decl(u) for u in graph_req["after"]]
    policy: dict = {}
    parallel = graph_req.get("parallel") or 1
    if parallel and parallel > 1:
        policy["parallel"] = parallel
    if graph_req.get("nRuns") and graph_req["nRuns"] > 1:
        # graph 级 nRuns = 逐单元同乘(N4 语义)
        for d in graph["units"]:
            d.setdefault("policy_kwargs", {}).setdefault(
                "n_runs", graph_req["nRuns"])
    if policy:
        graph["policy"] = policy
    if graph_req.get("gates"):
        graph["gates"] = graph_req["gates"]
    if graph_req.get("checks"):
        graph["checks"] = graph_req["checks"]
    # 控制透传(重构方案第 2 处):materialize 是手工挑键组装,control
    # 须显式写进产物 —— 只落 only / to_node(执行器 Control 键为
    # snake_case);fromNode 刻意不透传,错键在拼装侧直接拒绝
    ctrl = graph_req.get("control") or {}
    bad = [k for k in ctrl if k not in ("only", "toNode")]
    if bad:
        raise GraphDispatchError(
            f"control 不支持的字段: {bad}(不透传 fromNode)")
    only = [x for x in (ctrl.get("only") or []) if x]
    to_node = ctrl.get("toNode")
    if only or to_node:
        graph["control"] = {}
        if only:
            graph["control"]["only"] = only
        if to_node:
            graph["control"]["to_node"] = to_node
    if not full:
        return graph
    # 台账输入(与单场景 dispatcher 同口径):成员声明的合并 meta.plate
    # (suite_pins 改写后即生效修订;working 系统保持 working → 判定
    # block=working)+ 锚定接口集 + 无锚服务键集。
    meta_plate: dict[str, str] = {}
    endpoints_used: dict[str, set[str]] = {}
    unanchored_services: list[str] = []
    for defn in composed_list:
        meta_plate.update((defn.get("meta") or {}).get("plate") or {})
        for step in (defn.get("steps") or []):
            if not isinstance(step, dict):
                continue
            ep_id = step.get("endpoint")
            if ep_id:
                endpoints_used.setdefault(
                    str(ep_id).split(".")[0], set()).add(str(ep_id))
            else:
                call = step.get("call")
                svc = call.get("service") if isinstance(call, dict) else None
                if isinstance(svc, str) and svc:
                    unanchored_services.append(svc)
    return {
        "graph": graph,
        "m2_info": m2_info,
        "meta_plate": meta_plate,
        "endpoints_used": endpoints_used,
        "unanchored_services": unanchored_services,
    }


async def execute_graph(
    db_factory, execution_id: int, run_dir: Path, graph: dict,
    *, on_event=None, on_log=None, log_counters: dict | None = None,
    m2_info: dict | None = None,
    on_session=None,
) -> dict:
    """物化好的 SuiteGraph → 落盘 case.json → 执行器 server 实例单跑;
    返回 LaunchResult(行状态由事件投影 —— 与 _fanout 同语义)。

    执行器 server 实例(POST /runs + SSE 消费)。``on_session``
    (graph 单元级取消):启动后把 ServerSession 交给调用方,供其在
    取消位置位时下发 ``cancel(scope="unit")``。
    """
    case_dir = run_dir / "case-graph"
    case_dir.mkdir(parents=True, exist_ok=True)
    case_path = case_dir / "case.json"
    case_path.write_text(_json_dumps(graph), encoding="utf-8")
    n_runs = 1    # graph 内单元已带 policy_kwargs;spawn 级乘法不叠
    from .gimbal_server_session import ServerSession
    ss = ServerSession()
    # 日志入库接线(与 cases 链同面):on_log/log_counters 下传后,
    # graph 执行的引擎日志随 execution_events 入库(engine.log 文件
    # 照落)。顺序安全:ss.close() 在本函数 finally 收口
    # (泵排空后才返回),调用方 _fanout_graph 随后 finalize。
    await ss.start(engine_log_path=case_dir / "engine.log", cwd=run_dir,
                   on_log=on_log, log_counters=log_counters)
    if on_session is not None:
        try:
            on_session(ss)
        except Exception as e:  # noqa: BLE001 — 登记位是调用方的事:失败不掀执行,但要可见
            logger.warning("graph_dispatch: on_session 回调异常,已忽略: {}", e)
    try:
        return await ss.run_case(
            case_path, n_runs=n_runs, on_event=on_event,
            m2_info=m2_info)
    finally:
        await ss.close()


def _json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str)
