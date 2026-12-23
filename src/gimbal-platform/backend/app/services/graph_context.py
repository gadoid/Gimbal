"""graph_context.py — 编排链的逐单元执行上下文:按请求解析、派发前判定、
派发时冻结(执行上下文快照专项片 B / 片 C)。

一个执行事实只在派发那一刻算一次。``pre_dispatch_check``(场景集编排发起与
编排图入口共用)按单元解析生效执行上下文(``resolve_unit_contexts``)→ 判
单元内标签混拼与缺槽 → :func:`freeze_graph` 把逐单元的方案、生效配置、
映射、账户引用、地址、carry 与派发时 compose 好的单元场景定义冻结成纯值
快照,随任务下发、落快照行;Worker 只消费它(``graph_dispatch.materialize_graph
(context=…)``)。入队之后改了场景 / 映射 / 条目 / 配置 / 地址,在途的执行用的
仍是派发时那一份。

按请求解析这一面(``resolve_unit_contexts`` / ``unit_own_auths``)只留给校验 /
预览面:Worker 没有快照就明确失败,不再按请求物化。
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from . import run_prepare, service_aliases
from .graph_units import (
    GraphDispatchError,
    referenced_services_of,
    resolve_graph_units,
    unit_merged_bindings,
)

if TYPE_CHECKING:
    from .execution_context import EffectiveContext

__all__ = [
    "GraphDispatchError",
    "auth_aliases_ambiguous_message",
    "auth_aliases_missing_message",
    "env_mixed_error",
    "freeze_graph",
    "merge_unit_auths",
    "pre_dispatch_check",
    "resolve_unit_contexts",
    "unit_own_auths",
]


async def resolve_unit_contexts(
    db: AsyncSession, graph_req: dict, resolved: list[dict], owner_id: int,
) -> list[EffectiveContext]:
    """逐单元的生效执行上下文(第三步开场:编排的单元与库场景走同一条
    解析链,execution_context 单源)—— 绑定校验、注入清单、参与者来源、
    标签在这里各解析一次;派发前判定(pre_dispatch_check)与校验 / 预览面的
    物化共用同一份,不再各写一遍。

    执行配置:方案固定了就用固定的(Q04,按「显式」过 use 面 —— 固定的行
    发起人用不了照拒),没有固定取**单元场景所属项目**的默认行(单元没有
    请求显式选定的配置);方案显式绑定的账户组合已在 resolve_graph_units
    垫进单元绑定,这里不再垫。领域结论与库场景派发面同码,抛
    :class:`GraphDispatchError`(带 ``code`` 与单元 ref):执行配置不可用、
    绑定别名失效、参与者缺口 / 撞名 / 映射失效。参与者此前在这些入口上被
    整体拒绝(``participant_unsupported``),现在与库场景同一份结论。标签混拼
    不抛,带在上下文里(``env`` 为 None、``env_mixed``),由调用面按各自的
    位置判(派发前与校验 / 预览面的物化同一句;重放快照整图生效时不判)。"""
    from .exec_config import ExecConfigNotFound
    from .execution_context import (
        ExecChoiceCache,
        ParticipantBindingStale,
        ParticipantLabelClash,
        resolve_effective_context,
    )
    from .participants import unmapped_message
    from .service_aliases import BindingAliasInvalid

    # 同一次派发里同一行执行配置只装载一次(第二十七轮评审 P1-01):逐单元各
    # 读一遍的话,管理员恰好在两个单元之间改了配置,冻结出来的就是两个版本拼
    # 起来的一套(制单人用旧映射、审核人用新映射)。缓存按行记、不按来源记
    # (第二十八轮评审 P1-01):一个单元的方案固定了这一行、另一个单元跟随项目
    # 默认,两个单元共用同一份内容与修订号,选择来源与显式语义各是各的。修订
    # 号与执行投影随解析结果带出,冻结点不再二次读。
    exec_cache = ExecChoiceCache()
    ctxs: list[EffectiveContext] = []
    for r in resolved:
        ref = r["unit"].get("ref")
        try:
            ctx = await resolve_effective_context(
                db, user_id=owner_id,
                scenario_payload={"definition": r["composed"]},
                project_id=r["scenario_row"].project_id,
                scheme=r.get("scheme"),
                request_bindings=unit_merged_bindings(graph_req, r["unit"]),
                exec_cache=exec_cache)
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
    """逐单元**自己的**取用凭证(不合并;校验 / 预览面用):每单元按自己的
    注入清单与换算表装载(``resolve_exec_auths``;参与者标签 / 换用目标折成
    取用条目,注入标签保持声明名)。本单元映射到的条目解不到账户(缺账户 /
    歧义)时,这一格里就没有凭证 —— 校验面按这一份逐单元判缺槽,不取全图
    并集。"""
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


def env_mixed_error(ref: str, ctx: EffectiveContext) -> GraphDispatchError:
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
    与校验 / 预览面的物化同一份逐单元上下文(``resolve_graph_units`` →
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
            raise env_mixed_error(r["unit"]["ref"], ctx)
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
    (入队之后改场景不会漏进在途的编排;内置凭证基座 ``config.users`` 清空
    —— 执行链不吃内置凭证,存量场景里的历史明文不随新的快照再落两处):
    方案引用、生效配置行(哪一行生效就记哪一行;修订号与执行投影是
    :func:`resolve_unit_contexts` 解析时那一次读行带出来的,与单元实际
    消费的内容同出一版,这里不二次读)、生效绑定 / 换算表 / 参与者映射 /
    圈定 / 注入清单、执行标签、账户引用(调用方那一次取用的结果,不解析
    第二遍)、被引用服务的地址及来源、carry 上下文与配置层的覆盖 / 删除规则。

    地址查表失败该单元降级空表、carry 构建失败该单元降级为空 —— 与此前
    Worker 侧的降级同口径。完整性:每个单元引用的条目都得有账户引用,缺了
    当场抛、不出门(缺槽 / 歧义在 :func:`pre_dispatch_check` 已经拦了)。"""
    from . import execution_snapshot as _es
    from .carry_injection import build_carry_context
    from .exec_config import carry_overrides_for, carry_removals_for

    picks = list(picked or [])
    refs_by_name = await _es.annotate_picked(db, picks)
    units: list[dict] = []
    for r, ctx in zip(resolved, ctxs):
        ref = r["unit"]["ref"]
        if ctx.env is None and ctx.env_mixed:
            raise env_mixed_error(ref, ctx)
        accounts: dict[str, dict] = {}
        for a in sorted(set(ctx.auth_aliases)):
            name = ctx.slot_map.get(a, a)
            if name not in refs_by_name:
                raise RuntimeError(
                    f"执行上下文冻结不完整:单元 {ref} 取用结果缺条目 {name!r}")
            accounts[name] = refs_by_name[name]
        try:
            urls = await service_aliases.base_urls_for(
                db, referenced_services_of([r]), env=ctx.env)
        except Exception:  # noqa: BLE001 — 降级必须可见(与 prepare_exec
            # 同位置 warning 口径对齐)
            logger.opt(exception=True).warning(
                "graph_context: 单元 {} 地址解析失败 → 空地址表"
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
                "graph_context: 单元 {} carry 构建失败 → 该单元不带 carry", ref)
            carry_ctx = None
        cfg_id = _es.effective_config_id(ctx.exec_cfg, ctx.exec_config_id)
        revision, projection = (
            (ctx.exec_cfg.revision, ctx.exec_cfg.projection)
            if ctx.exec_cfg is not None else (None, None))
        units.append(_es.cases_snapshot(
            kind="unit", ref=ref,
            definition=_es.definition_for_snapshot(r["composed"]),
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
