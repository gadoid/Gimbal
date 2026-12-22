"""graph_dispatch.py — C5(P3-05):suite 编排执行链(平台 → 执行器 graph)。

编排页产出 ``GraphRunRequest``(单元 = 平台场景 ref + 数据集/注入/绑定 +
乘法),本服务把它物化成 gimbal ``SuiteGraph``:

  1. 逐单元加载平台场景 → compose(行值合入 vars + 断言条目 patch);
  2. 逐场景经 plate ``/convert`` 得 gimbal 形态(call 步骤、剥平台视图);
  3. ``materialize_run_copy`` 物化 run 副本(users 合并 / services 物化
     /carry 注入 —— 与单场景链同语);
  4. 组装 ``SuiteGraph``(mode/before/after/needs/shared/repeat/
     policy_kwargs/parallel/gates/checks)+ N4 乘法参数;
  5. 落盘 case.json 后 ``gimbal run launch --n-runs/--parallel`` 单
     spawn 执行(乘法/并发全部在执行器;事件流经 _EventIngester 入库,
     台账按单元投影 —— 与 P2 链共用)。

判定门(gates)/横切断言(checks)随 graph 下发,由引擎 N1 消费。

执行事实在派发那一刻算一次、冻结:``pre_dispatch_check`` → ``freeze_graph``
产出逐单元的执行上下文快照(单元场景定义、映射、账户引用、地址、carry),随
任务下发;``materialize_graph`` 有快照就只消费(不重读场景、不解析、不查
表),入队之后改了场景 / 映射 / 条目 / 配置 / 地址,在途的执行用的仍是派发
时那一份。按请求解析(校验 / 预览面)与升级前任务的上下文钉核对仍在,后者
随后片删。
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from loguru import logger

from ..core.config import settings
from ..core import db as db_module
from ..models.composer_scenario import ComposerScenario
from . import plate_client, run_prepare, scenario_store
from .run_injection import compose_injection_scenario
from . import service_aliases
from . import carry_store
from .run_materialize import materialize_run_copy, referenced_services

if TYPE_CHECKING:
    from .execution_context import EffectiveContext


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
    from .run_prepare import compose_scenario, find_dataset_by_id
    from . import scheme_store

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
            # aliases)/ materialize_graph(含 worker 侧重物化)的共同
            # 单源,任一路径都在此拦下,预检与执行契约不再漂移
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
            from .run_prepare import row_binding_refs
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


async def resolve_unit_contexts(
    db: AsyncSession, graph_req: dict, resolved: list[dict], owner_id: int,
) -> list[EffectiveContext]:
    """逐单元的生效执行上下文(第三步开场:编排的单元与库场景走同一条
    解析链,execution_context 单源)—— 绑定校验、注入清单、参与者来源、
    标签在这里各解析一次;派发前判定(pre_dispatch_check)与物化共用
    同一份,不再各写一遍。

    执行配置:方案固定了就用固定的(Q04,按「显式」过 use 面 —— 固定的行
    发起人用不了照拒),没有固定取**单元场景所属项目**的默认行(单元没有
    请求显式选定的配置);方案显式绑定的账户组合已在 resolve_graph_units
    垫进单元绑定,这里不再垫。领域结论与库场景派发面同码,抛
    :class:`GraphDispatchError`(带 ``code`` 与单元 ref):执行配置不可用、
    绑定别名失效、参与者缺口 / 撞名 / 映射失效。参与者此前在这些入口上被
    整体拒绝(``participant_unsupported``),现在与库场景同一份结论。标签混拼
    不抛,带在上下文里(``env`` 为 None、``env_mixed``),由调用面按各自的
    位置判(派发前与物化时同一句;重放快照整图生效时不判)。"""
    from .exec_config import ExecConfigNotFound
    from .execution_context import (
        ParticipantBindingStale,
        ParticipantLabelClash,
        resolve_effective_context,
    )
    from .participants import unmapped_message
    from .service_aliases import BindingAliasInvalid

    ctxs: list[EffectiveContext] = []
    for r in resolved:
        ref = r["unit"].get("ref")
        try:
            ctx = await resolve_effective_context(
                db, user_id=owner_id,
                scenario_payload={"definition": r["composed"]},
                project_id=r["scenario_row"].project_id,
                scheme=r.get("scheme"),
                request_bindings=unit_merged_bindings(graph_req, r["unit"]))
        except ExecConfigNotFound as e:
            raise GraphDispatchError(
                f"单元 {ref} 执行配置不可用(exec_config_not_found): {e}",
                code="exec_config_not_found", unit=ref) from None
        except BindingAliasInvalid as e:
            raise GraphDispatchError(
                f"{e.code}: 单元 {ref}: {e.message}", code=e.code, unit=ref,
                extra={"service": e.service, "alias": e.alias}) from None
        except ParticipantLabelClash as e:
            raise GraphDispatchError(
                f"participant_label_conflict: 单元 {ref}: {e}",
                code="participant_label_conflict", unit=ref,
                extra={"labels": e.labels}) from None
        except ParticipantBindingStale as e:
            raise GraphDispatchError(
                f"participant_binding_stale: 单元 {ref}: {e}",
                code="participant_binding_stale", unit=ref,
                extra={"bindings": e.items}) from None
        # 步骤引用了参与者标签、所选取的配置行里没有映射:与派发同位
        # (上下文之后、凭证之前)报,不把缺口标签报成「条目未登记」
        if ctx.participant_gaps:
            raise GraphDispatchError(
                f"participant_unmapped: 单元 {ref}: "
                f"{unmapped_message(ctx.participant_gaps)}",
                code="participant_unmapped", unit=ref,
                extra={"participants": list(ctx.participant_gaps)})
        ctxs.append(ctx)
    return ctxs


async def unit_own_auths(db_factory, owner_id: int, ctxs: list,
                         *, cred_project_id: int | None = None) -> list[list]:
    """逐单元**自己的**取用凭证(不合并):每单元按自己的注入清单与换算表
    装载(``resolve_exec_auths``;参与者标签 / 换用目标折成取用条目,注入标签
    保持声明名)。本单元映射到的条目解不到账户(缺账户 / 歧义)时,这一格里
    就没有凭证 —— 校验面按这一份逐单元判缺槽,不取全图并集。"""
    own: list[list] = []
    for ctx in ctxs:
        own.append(
            await run_prepare.resolve_exec_auths(
                db_factory, owner_id, ctx.auth_aliases,
                cred_project_id=cred_project_id, slot_map=ctx.slot_map)
            if ctx.auth_aliases else [])
    return own


def merge_unit_auths(alias_lists: list[list], own: list[list]) -> list[list]:
    """整图并集:单元之间的凭证互相可见(与此前「全图凭证一次解析」同一
    口径),但**本单元声明的注入标签只能由它自己的解析结果满足** —— 自己
    解不到就空着,不让别的单元的同名标签补位(第二十四轮评审 P1-01:此前
    所有权按「成功装载的凭证」判,单元 b 映射到的条目没有账户时,单元 a 的
    同名标签被补进 b,b 用 a 的账户执行)。不同声明名之间的共享照旧;同一
    声明名的条目以本单元自己的为准(参与者映射可以逐单元不同,全图一张表
    表达不了)。``alias_lists``:逐单元的注入清单(声明名),与 ``own`` 同序。"""
    out: list[list] = []
    for aliases, mine in zip(alias_lists, own):
        seen = set(aliases)
        merged = list(mine)
        for other in own:
            for a in other:
                if a.alias not in seen:
                    seen.add(a.alias)
                    merged.append(a)
        out.append(merged)
    return out


def fold_declared(ctxs: list,
                 by_pick: dict[str, run_prepare.ResolvedAuth]) -> list[list]:
    """装载好的凭证折回声明名:每单元按自己的换算表,把键为取用条目的那份
    (:func:`run_prepare.load_picked_auths` 的结果)换成注入标签(声明名)。
    本单元映射到的条目不在装载结果里,这一格里就没有 —— 与
    :func:`unit_own_auths` 同一口径(校验面按这一份逐单元判缺槽)。"""
    out: list[list] = []
    for ctx in ctxs:
        out.append([
            dataclasses.replace(by_pick[ctx.slot_map.get(a, a)], alias=a)
            for a in dict.fromkeys(ctx.auth_aliases)
            if ctx.slot_map.get(a, a) in by_pick] if ctx.auth_aliases else [])
    return out


async def unit_exec_auths(db_factory, ctxs: list, *,
                          picked: dict[str, run_prepare.PickedIdentity],
) -> list[list]:
    """逐单元的取用凭证(Worker 物化用):按**核对过的取用结果**装载
    (:func:`run_prepare.load_picked_auths` —— 不再按条目名解析第二遍:取用
    与装载之间条目改指了账户,装载到的仍是核对时落到的那个),折回声明名
    (:func:`fold_declared`)后取整图并集(:func:`merge_unit_auths`)。"""
    own = fold_declared(
        ctxs, await run_prepare.load_picked_auths(
            db_factory, list(picked.values())))
    return merge_unit_auths([ctx.auth_aliases for ctx in ctxs], own)


def auth_aliases_ambiguous_message(names: list[str]) -> str:
    """缺槽清单的歧义文案(场景集发起与编排图入口共用一份)。"""
    return ("以下身份条目命中多个候选账户(同引用多行且无同标签唯一命中),"
            "请调整条目环境标签或清理同名账户:" + "、".join(names))


def auth_aliases_missing_message(names: list[str], *,
                                 cred_project_id: int | None) -> str:
    """缺槽清单的未登记文案:项目池指向项目凭证,个人池指向「凭证管理」。"""
    if cred_project_id is not None:
        return ("以下身份条目项目凭证未登记,请项目管理员在项目配置页登记,"
                "或改用个人凭证:" + "、".join(names))
    return ("以下身份条目在你的个人凭证池未登记,请先在「凭证管理」登记后"
            "再发起编排:" + "、".join(names))


def _env_mixed_error(ref: str, ctx: EffectiveContext) -> GraphDispatchError:
    """单元内有效身份的标签不一致(混拼):与库场景派发面同码、同形状
    (``identities`` = 条目名 → 标签),另带单元 ref。"""
    from .env_chain import env_mixed_message
    return GraphDispatchError(
        f"单元 {ref} {env_mixed_message(ctx.env_mixed)}",
        code="env_mixed", unit=ref, extra={"identities": dict(ctx.env_mixed)})


async def pre_dispatch_check(
    db: AsyncSession, graph_req: dict, owner_id: int, *,
    cred_project_id: int | None = None,
) -> tuple[list[str], list[str], dict | None]:
    """编排的派发前判定(两个入口共用:场景集编排发起、编排图入口):
    与 materialize_graph 同一份逐单元上下文(``resolve_graph_units`` →
    ``resolve_unit_contexts``)。返回 ``(missing, ambiguous, snapshot)``。

    * 环境逐单元判:单元内有效身份的标签不一致 → ``env_mixed``(带单元
      ref 与 ``identities``)。此前派发前不解析标签,混拼要到 Worker 物化
      才判 —— 校验面报错、发起却受理,最后收成 plate_rejected、领域原因
      丢失(第二十四轮评审 P2-01)。
    * 缺槽清单:每单元的注入清单按自己的换算表折成取用条目后取并集,再对
      取用池(``cred_project_id`` 非空 = 项目池,否则发起人个人池)求差集
      —— 参与者标签、换用目标不是登记的条目名,按声明名去池里找会误报
      「未登记」。缺槽 / 歧义按声明名回报。空清单 = 全部可取用。
    * ``snapshot``:这一刻逐单元的执行上下文快照(:func:`freeze_graph`)——
      单元场景定义、生效配置、映射、账户引用、地址、carry;随任务下发、落
      快照行,Worker 按它物化,不再重读场景、不再解析。缺槽 / 歧义非空时
      调用方本来就要拒,``snapshot`` 为 None。"""
    all_units = [*graph_req.get("before", []), *graph_req["units"],
                 *graph_req.get("after", [])]
    resolved = await resolve_graph_units(db, all_units, owner_id)
    ctxs = await resolve_unit_contexts(db, graph_req, resolved, owner_id)
    for r, ctx in zip(resolved, ctxs):
        if ctx.env is None and ctx.env_mixed:
            raise _env_mixed_error(r["unit"]["ref"], ctx)
    pick_names: dict[str, str] = {}          # 取用条目 → 一个引用它的声明名
    for ctx in ctxs:
        for a in ctx.auth_aliases:
            pick_names.setdefault(ctx.slot_map.get(a, a), a)
    if not pick_names:
        return [], [], await freeze_graph(
            db, graph_req, resolved, ctxs,
            cred_project_id=cred_project_id, picked=[])
    # §8.3:取用不校验标签 —— 无环境位(取用解析按池资格,不按环境)
    # D3:带回 (missing, ambiguous) 分类,消费方按
    # 类分道报错(歧义 ≠ 未登记)。missing/ambiguous 恒为请求槽位
    # 子集,直接回传。
    picked, missing, ambiguous = await run_prepare.pick_bindings_full(
        db, owner_id, list(pick_names), cred_project_id=cred_project_id)
    if missing or ambiguous:
        return (sorted(pick_names.get(m, m) for m in missing),
                sorted(pick_names.get(a, a) for a in ambiguous), None)
    snapshot = await freeze_graph(
        db, graph_req, resolved, ctxs,
        cred_project_id=cred_project_id, picked=picked)
    return [], [], snapshot


async def freeze_graph(
    db: AsyncSession, graph_req: dict, resolved: list[dict],
    ctxs: list[EffectiveContext], *, cred_project_id: int | None = None,
    picked: list,
) -> dict:
    """编排链派发时的冻结点(每项事实在这里只算这一次;两个入口共用)。

    逐单元一份,与库场景链的快照同形,另带派发时 compose 好的单元场景定义
    (入队之后改场景不会漏进在途的编排):方案引用、生效配置行(哪一行生效
    就记哪一行,带执行投影与修订号)、生效绑定 / 换算表 / 参与者映射 / 圈定 /
    注入清单、执行标签、账户引用(调用方那一次取用的结果,不解析第二遍)、
    被引用服务的地址及来源、carry 上下文与配置层的覆盖 / 删除规则。

    地址查表失败该单元降级空表、carry 构建失败该单元降级为空 —— 与 Worker
    此前的降级同口径。完整性:每个单元引用的条目都得有账户引用,缺了当场
    抛、不出门(缺槽 / 歧义在 :func:`pre_dispatch_check` 已经拦了)。"""
    from . import execution_snapshot as _es
    from .carry_injection import build_carry_context
    from .exec_config import carry_overrides_for, carry_removals_for

    picks = list(picked or [])
    refs_by_name = await _es.annotate_picked(db, picks)
    cfg_ids = [_es.effective_config_id(c.exec_cfg, c.exec_config_id)
               for c in ctxs]
    rows = await _es.exec_rows(db, cfg_ids)
    units: list[dict] = []
    for r, ctx, cfg_id in zip(resolved, ctxs, cfg_ids):
        ref = r["unit"]["ref"]
        if ctx.env is None and ctx.env_mixed:
            raise _env_mixed_error(ref, ctx)
        accounts: dict[str, dict] = {}
        for a in sorted(set(ctx.auth_aliases)):
            name = ctx.slot_map.get(a, a)
            if name not in refs_by_name:
                raise RuntimeError(
                    f"执行上下文冻结不完整:单元 {ref} 取用结果缺条目 {name!r}")
            accounts[name] = refs_by_name[name]
        try:
            urls = await service_aliases.base_urls_for(
                db, _all_referenced_services([r]), env=ctx.env)
        except Exception:  # noqa: BLE001 — 降级必须可见(与 prepare_exec
            # 同位置 warning 口径对齐)
            logger.opt(exception=True).warning(
                "graph_dispatch: 单元 {} 地址解析失败 → 空地址表"
                "(该单元执行将缺地址)", ref)
            urls = {}
        addresses = {svc: {"url": url, "source": "alias", "alias": svc}
                     for svc, url in (urls or {}).items() if url}
        bindings = unit_merged_bindings(graph_req, r["unit"])
        overrides = carry_overrides_for(ctx.exec_cfg)
        _removals = carry_removals_for(ctx.exec_cfg)
        removals = ({k: list(v) for k, v in _removals.items()}
                    if _removals else None)
        carry_ctx = None
        try:
            # 入参与 Worker 此前逐单元构建的逐项相同(carry 按步骤下标
            # 索引,不能跨单元共用)
            carry_ctx = await build_carry_context(
                db, r["composed"], ui_field_states=None,
                project_id=r["scenario_row"].project_id, user_id=None,
                bindings=bindings, exec_overrides=overrides,
                exec_removals=removals,
                env_id=(ctx.env.env_id if ctx.env is not None else None))
        except Exception:  # noqa: BLE001 — carry 绝不阻塞执行
            logger.opt(exception=True).warning(
                "graph_dispatch: 单元 {} carry 构建失败 → 该单元不带 carry", ref)
            carry_ctx = None
        revision, projection = rows.get(cfg_id, (None, None))
        units.append(_es.cases_snapshot(
            kind="unit", ref=ref, definition=r["composed"],
            project_id=r["scenario_row"].project_id,
            scheme=_es.scheme_ref(r.get("scheme")),
            exec_config_id=cfg_id, exec_revision=revision,
            exec_projection=projection, exec_source=ctx.exec_config_source,
            bindings=bindings, slot_map=ctx.slot_map, circled=ctx.circled,
            aliases=list(ctx.auth_aliases),
            participant_map=ctx.participant_map,
            env_snapshot=(ctx.env.snapshot() if ctx.env is not None else {}),
            accounts=accounts, row_bindings=[], addresses=addresses,
            carry_ctx=carry_ctx, carry_overrides=overrides,
            carry_removals=removals, cred_project_id=cred_project_id))
    return _es.graph_snapshot(units)


async def context_pin(
    db: AsyncSession, resolved: list[dict], ctxs: list[EffectiveContext],
    owner_id: int, *, cred_project_id: int | None = None,
    picked: list | None = None,
) -> dict:
    """逐单元钉住的生效执行上下文(JSON 安全;派发时算一次,随任务下发,
    Worker 物化前再算一次比对)。**升级前入队的存量任务用** —— 新任务带
    :func:`freeze_graph` 的快照、按冻结的跑;这一套随后片随回落分支一起删。

    * ``configs``:生效配置行 id → 执行投影(``exec_config.execution_projection``,
      与订阅确认的指纹同一份 —— 只含执行消费的内容,改说明 / 改名字不进
      投影);
    * ``units``:单元 ref → 生效配置行、注入清单、换算表(声明名 → 条目)、
      每个声明名落到的账户(取用解析的 ``account_id``;解不到的不在里面)、
      执行标签。

    ``picked``:调用方已做过的取用解析(``pick_bindings_full`` 的结果),
    传入就不重复解析。"""
    from sqlalchemy import select

    from ..models.exec_config import ExecConfig
    from .exec_config import execution_projection

    ids = sorted({c.config_id for c in (x.exec_cfg for x in ctxs)
                  if c is not None and c.config_id})
    configs: dict[str, dict] = {}
    if ids:
        rows = (await db.execute(
            select(ExecConfig).where(ExecConfig.id.in_(ids)))).scalars()
        configs = {str(r.id): execution_projection(r) for r in rows}
    if picked is None:
        picked, _missing, _ambiguous = await run_prepare.pick_bindings_full(
            db, owner_id, sorted({ctx.slot_map.get(a, a) for ctx in ctxs
                                  for a in ctx.auth_aliases}),
            cred_project_id=cred_project_id)
    by_slot = {p.slot: p.account_id for p in picked}
    units: dict[str, dict] = {}
    for r, ctx in zip(resolved, ctxs):
        names = sorted(set(ctx.auth_aliases))
        cfg = ctx.exec_cfg
        units[r["unit"]["ref"]] = {
            "execConfigId": (cfg.config_id or None) if cfg is not None else None,
            "aliases": names,
            "slotMap": dict(sorted(ctx.slot_map.items())),
            "accounts": {a: by_slot[ctx.slot_map.get(a, a)] for a in names
                         if ctx.slot_map.get(a, a) in by_slot},
            "env": ctx.env.env_id if ctx.env is not None else None,
        }
    return {"configs": configs, "units": units}


#: 上下文变化的文案最多点名的单元数(完整明细在 extra["changes"])
_PIN_TEXT_MAX_UNITS = 3


def _pin_change_text(change: dict) -> str:
    """一条上下文变化的人话(``field`` 见 :func:`pin_drift`)。"""
    field, was, now = change["field"], change["was"], change["now"]
    if field == "unit":
        return "单元不在图里了"
    if field == "execConfigId":
        if was and now:
            return f"生效的执行配置换了(#{was} → #{now})"
        return "生效的执行配置变了"
    if field == "execConfig":
        return f"执行配置 #{now} 的内容变了"
    if field == "aliases":
        return "注入清单变了"
    if field == "slotMap":
        moved = [f"{k} {was.get(k) or '—'} → {now.get(k) or '—'}"
                 for k in sorted(set(was) | set(now)) if was.get(k) != now.get(k)]
        return "身份映射变了(" + "、".join(moved) + ")"
    if field == "accounts":
        if now == "missing":
            return f"取用的账户 #{was} 已不存在"
        return "取用的账户变了"
    return "执行标签变了"


def _context_changed_error(changes: list[dict], *,
                           headline: str = "入队之后执行上下文发生了变化",
                           ) -> GraphDispatchError:
    """``execution_context_changed``:``unit`` = 首个变化的单元,
    ``extra["changes"]`` = 逐单元的变化明细(``unit`` / ``field`` / ``was`` /
    ``now``)。文案最多点名 3 个单元 —— dispatcherError 截断到 512 字,单元多时
    后面的单元进不了原因栏;完整明细在 extra 与日志。"""
    by_unit: dict[str, list[str]] = {}
    for c in changes:
        by_unit.setdefault(c["unit"], []).append(_pin_change_text(c))
    named = list(by_unit.items())[:_PIN_TEXT_MAX_UNITS]
    detail = ";".join(f"单元 {ref}:{'、'.join(texts)}" for ref, texts in named)
    if len(by_unit) > _PIN_TEXT_MAX_UNITS:
        detail += f";等 {len(by_unit)} 个单元"
    return GraphDispatchError(
        f"{headline} —— {detail}",
        code="execution_context_changed", unit=changes[0]["unit"],
        extra={"changes": changes})


async def resolve_context_now(
    db: AsyncSession, resolved: list[dict], ctxs: list[EffectiveContext],
    owner_id: int, *, cred_project_id: int | None = None,
) -> tuple[dict, dict[str, run_prepare.PickedIdentity]]:
    """这一刻重新解析的逐单元执行上下文:上下文钉(:func:`context_pin`)与
    取用结果(取用条目名 → 落到的账户),出自**同一次**取用解析 —— 核对
    (:func:`context_pin_drift`)与随后的凭证装载(:func:`unit_exec_auths`)
    共用这一份,装载不按条目名再解析一遍。"""
    picked, _missing, _ambiguous = await run_prepare.pick_bindings_full(
        db, owner_id,
        sorted({ctx.slot_map.get(a, a) for ctx in ctxs for a in ctx.auth_aliases}),
        cred_project_id=cred_project_id)
    pin = await context_pin(db, resolved, ctxs, owner_id,
                            cred_project_id=cred_project_id, picked=picked)
    return pin, {p.slot: p for p in picked}


def pin_drift(pin: dict | None, now: dict) -> GraphDispatchError | None:
    """派发时钉住的上下文(``pin``)与这一刻重新解析的(``now``,
    :func:`resolve_context_now` 的产物)比对。

    * ``pin`` 为空(升级前入队的存量任务没有这个键)= 不核对;
    * 一致 → None;
    * 不一致 → ``execution_context_changed``。配置行按执行投影比:投影相同
      (只改了说明 / 名字)不算变化。"""
    was_units = (pin or {}).get("units") or {}
    if not was_units:
        return None
    was_configs = pin.get("configs") or {}
    changes: list[dict] = []
    for ref, was in was_units.items():
        is_ = now["units"].get(ref)
        if is_ is None:
            changes.append({"unit": ref, "field": "unit",
                            "was": "present", "now": "missing"})
            continue
        cfg_id = is_["execConfigId"]
        if was.get("execConfigId") != cfg_id:
            changes.append({"unit": ref, "field": "execConfigId",
                            "was": was.get("execConfigId"), "now": cfg_id})
        elif cfg_id is not None and (was_configs.get(str(cfg_id))
                                     != now["configs"].get(str(cfg_id))):
            changes.append({"unit": ref, "field": "execConfig",
                            "was": cfg_id, "now": cfg_id})
        for field in ("aliases", "slotMap", "accounts", "env"):
            if was.get(field) != is_[field]:
                changes.append({"unit": ref, "field": field,
                                "was": was.get(field), "now": is_[field]})
    return _context_changed_error(changes) if changes else None


async def context_pin_drift(
    db: AsyncSession, resolved: list[dict], ctxs: list[EffectiveContext],
    owner_id: int, *, pin: dict | None, cred_project_id: int | None = None,
) -> tuple[GraphDispatchError | None, dict[str, run_prepare.PickedIdentity]]:
    """Worker 物化前核对:派发时钉住的上下文(``pin``)与现在重新解析的是
    不是同一份。返回 ``(结论, 这一刻的取用结果)`` —— 一致时取用结果交给
    凭证装载直接消费(:func:`unit_exec_auths`),核对与装载之间不再有第二次
    按条目名的解析(此前装载自己再解析一遍:核对通过之后条目改指了账户,
    下发的就是新账户)。调用面不下发、按失败收口 —— 入队之后改了映射、
    条目改指了账户,同一次执行不能静默换成另一套账户。"""
    now, picked = await resolve_context_now(
        db, resolved, ctxs, owner_id, cred_project_id=cred_project_id)
    return pin_drift(pin, now), picked


def _account_gone_error(refs: list[str], slot_maps: list[dict],
                        alias_lists: list[list],
                        gone: run_prepare.PickedAccountGone) -> GraphDispatchError:
    """装载凭证时发现派发时取用的账户被删了:同 ``execution_context_changed``
    的形状(``accounts`` 一栏:派发时落到的账户 → 已不存在),逐个点名用到
    它的单元 —— 不带着少了一份凭证的清单下发。三个清单同序(单元 ref、
    换算表、注入清单)。"""
    changes = [
        {"unit": ref, "field": "accounts",
         "was": gone.slots[slot_map.get(a, a)], "now": "missing"}
        for ref, slot_map, aliases in zip(refs, slot_maps, alias_lists)
        for a in dict.fromkeys(aliases) if slot_map.get(a, a) in gone.slots]
    return _context_changed_error(
        changes, headline="派发时取用的账户已不存在")


class GraphDispatchError(Exception):
    """编排物化失败(场景缺失/convert 拒绝);路由层 → 4xx。

    ``code``:与库场景派发面同码的领域结论(执行配置不可用、绑定别名
    失效、参与者缺口 / 撞名 / 映射失效、标签混拼)—— 调用方按它报码;
    ``execution_context_changed`` 只在 Worker 物化阶段出现(引用的账户行
    已不存在;存量任务的 ``context_pin_drift`` 核对不上),不进 HTTP 面;
    None = 一般的物化失败。
    ``unit``:出问题的单元 ref;``extra``:随码带回的定位信息(与派发面
    同形状)。"""

    def __init__(self, message: str, *, code: str | None = None,
                 unit: str | None = None, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.unit = unit
        self.extra = extra or {}


async def materialize_graph(
    db: AsyncSession,
    owner_id: int,
    graph_req: dict,
    *,
    full: bool = False,
    env: "Any" = None,
    cred_project_id: int | None = None,
    context: dict | None = None,
    context_pin: dict | None = None,
) -> dict:
    """GraphRunRequest dict → gimbal SuiteGraph dict(不执行)。

    ``cred_project_id``(S8 收口):非空 = 本次编排选用项目凭证 —— 全图
    凭证从该项目的项目凭证池取用(缺省 = 发起人个人池)。

    ``context``:派发时冻结的逐单元执行上下文(:func:`freeze_graph`,Worker
    认领的任务配方带来)。给了就**只消费** —— 单元场景定义、映射、账户引用、
    地址、carry 都取快照里的那一份,不重读场景、不解析上下文、不查地址、
    不建 carry;只做 plate 版本线(执行期事实)、convert、按引用装载凭证与
    物化。入队之后改了场景 / 映射 / 条目 / 配置 / 部署地址,在途的执行用的
    仍是派发时那一份。引用的账户行已经不在了抛 ``execution_context_changed``,
    不下发。

    ``context_pin``:升级前入队的存量任务带的上下文钉(没有 ``context``)——
    物化前核对,入队之后变了抛 ``execution_context_changed``、不下发。
    两者都没有(校验与预览面)= 按请求解析。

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
    from .suite_version import (
        check_and_resolve_suite_versions,)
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
        # 认证、绑定、参与者与标签(逐单元):与库场景同一条解析链
        # (resolve_unit_contexts → execution_context 单源)—— 绑定校验、注入
        # 清单、参与者来源、标签各解析一次;派发前判定(pre_dispatch_check)与
        # 这里共用同一份。逐单元而非按服务压平:两个单元给同一服务选不同别名
        # (或同一声明名映射到不同条目)时,压平会后写覆盖先写。
        ctxs = await resolve_unit_contexts(db, graph_req, resolved, owner_id)
        # 存量任务的上下文钉:入队之后、物化之前上下文变了(改映射 / 条目改指
        # 账户 / 配置行内容变了):任务里钉住的那份与现在重新解析的对不上 →
        # 不下发、明确终止。核对过的取用结果留给下面的凭证装载直接消费。
        drift, picked = await context_pin_drift(
            db, resolved, ctxs, owner_id, pin=context_pin,
            cred_project_id=cred_project_id)
        if drift is not None:
            raise drift
        # §8.2 标签解析逐单元(上下文里已按**自身有效身份集合**解析:身份 >
        # 该单元场景项目默认 > 平台默认)。重放快照(``env`` 非空)仍整图
        # 生效 —— 快照就是当次执行的事实。混拼在单元内 → GraphDispatchError
        # (派发前 pre_dispatch_check 已按同一句判过;这里是派发到执行之间
        # 配置又变了的那一道);查表失败该单元地址降级空表。
        urls_by_ref: dict[str, dict] = {}
        unit_envs: dict[str, int | None] = {}
        for r, ctx in zip(resolved, ctxs):
            ref = r["unit"]["ref"]
            if env is not None and env.env_id is not None:
                ue = env                  # 重放:快照整图生效
            elif ctx.env is None and ctx.env_mixed:
                raise _env_mixed_error(ref, ctx)
            else:
                ue = ctx.env
            unit_envs[ref] = ue.env_id if ue is not None else None
            try:
                urls_by_ref[ref] = await service_aliases.base_urls_for(
                    db, _all_referenced_services([r]), env=ue)
            except Exception:  # noqa: BLE001 — 降级必须可见(与 prepare_exec
                # 同位置 warning 口径对齐)
                logger.opt(exception=True).warning(
                    "graph_dispatch: 单元 {} 地址解析失败 → "
                    "env=None + 空地址表(该单元执行将缺地址)", ref)
                unit_envs[ref] = None
                urls_by_ref[ref] = {}
        # §8.3:取用不校验标签 —— 无环境位(取用解析按池资格,不按环境);
        # 每单元带自己的换算表(参与者标签 / 换用目标 → 取用条目)。装载按
        # 上面核对过的取用结果取账户,不按条目名再解析一遍;核对通过之后账户
        # 被删了,不下发。
        try:
            unit_auths = await unit_exec_auths(
                db_module.SessionLocal, ctxs, picked=picked)
        except run_prepare.PickedAccountGone as e:
            raise _account_gone_error(
                [r["unit"]["ref"] for r in resolved],
                [ctx.slot_map for ctx in ctxs],
                [ctx.auth_aliases for ctx in ctxs], e) from None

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
        # §8.9 实例档:逐单元执行标签(env_mixed 已派发前拦,单值)下传
        # 作实例键坐标;绑定选别名 → carry 别名键随之切换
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


def _all_referenced_services(resolved: list[dict]) -> list[str]:
    # r["composed"] 是 compose_scenario 产物 = 已解包的 definition 本体,
    # 直接读 steps,勿再过 definition_from_payload(按容器调恒得 [])
    out: set[str] = set()
    for r in resolved:
        steps = (r["composed"] or {}).get("steps") or []
        for st in (x for x in steps if isinstance(x, dict)):
            svc = (st.get("call") or {}).get("service")
            if svc:
                out.add(svc)
    return sorted(out)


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
        except Exception:  # noqa: BLE001
            pass
    try:
        return await ss.run_case(
            case_path, n_runs=n_runs, on_event=on_event,
            m2_info=m2_info)
    finally:
        await ss.close()


def _json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str)
