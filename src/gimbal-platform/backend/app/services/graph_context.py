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

逐单元的请求级临时调整(第五步 5-3,Q08;台账 §3.185):单元自带的
``participantOverrides`` 在 :func:`resolve_unit_contexts` 交给同一次解析,派发前
判定、校验 / 预览面的物化与冻结共用那一份;被调整到的身份不得越过该单元的
圈定集。:func:`describe_units` 把逐单元的生效明细列给校验面。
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
    "describe_units",
    "env_mixed_error",
    "freeze_graph",
    "merge_unit_auths",
    "pre_dispatch_check",
    "resolve_unit_contexts",
    "unit_own_auths",
]


async def resolve_unit_contexts(
    db: AsyncSession, graph_req: dict, resolved: list[dict], owner_id: int,
    *, per_unit_errors: dict[str, GraphDispatchError] | None = None,
) -> list[EffectiveContext | None]:
    """逐单元的生效执行上下文(第三步开场:编排的单元与库场景走同一条
    解析链,execution_context 单源)—— 绑定校验、注入清单、参与者来源、
    标签在这里各解析一次;派发前判定(pre_dispatch_check)与校验 / 预览面的
    物化共用同一份,不再各写一遍。

    执行配置(批 2 口径):单元可带 ``execConfigId`` 请求显式选定(原
    「方案固定」随 0086 剥列退役);没带取**单元场景所属项目**的默认行。
    领域结论与库场景派发面同码,抛
    :class:`GraphDispatchError`(带 ``code`` 与单元 ref):执行配置不可用、
    绑定别名失效、参与者缺口 / 撞名 / 映射失效。参与者此前在这些入口上被
    整体拒绝(``participant_unsupported``),现在与库场景同一份结论。标签混拼
    不抛,带在上下文里(``env`` 为 None、``env_mixed``),由调用面按各自的
    位置判(派发前与校验 / 预览面的物化同一句;重放快照整图生效时不判)。

    逐单元的请求级临时调整(第五步 5-3,Q08;台账 §3.185):单元自带的
    ``participantOverrides`` 交给同一次解析 —— 并进该单元生效配置的参与者
    映射之后,取用、账户都按最终身份;四道核同码
    ``participant_override_invalid`` 并带单元。被调整到的身份须在该单元生效
    配置的圈定集内(需求稿 §5.2 第 3 条:临时输入不得越过身份圈定),否则
    ``identity_not_circled``(与硬门同码同明细);单元原有映射的圈定闸维持
    现状(编排链本就不设闸)。

    ``per_unit_errors``:给了就**逐单元收集**,不在第一条抛 —— 校验面要列出
    每个单元的结论(:func:`describe_units`);键 = 单元 ref,值 = 那个单元
    第一条领域结论,次序 = 解析的固定顺序(圈外先于缺口)。缺口与圈外这两条
    抛出时上下文已经解出来,对应位置仍带回上下文(明细照列);解析本身抛的
    (配置不可用 / 调整非法 / 别名失效 …)那一格为 None。None = 派发面与
    校验面的物化,第一条就抛。"""
    from .exec_config import ExecConfigNotFound
    from .execution_context import (
        CONTEXT_ERRORS,
        ExecChoiceCache,
        context_error_of,
        resolve_effective_context,
    )
    from .participants import unmapped_message
    from .run_gate import not_circled_message

    # 同一次派发里同一行执行配置只装载一次(第二十七轮评审 P1-01):逐单元各
    # 读一遍的话,管理员恰好在两个单元之间改了配置,冻结出来的就是两个版本拼
    # 起来的一套(制单人用旧映射、审核人用新映射)。缓存按行记、不按来源记
    # (第二十八轮评审 P1-01):一个单元的方案固定了这一行、另一个单元跟随项目
    # 默认,两个单元共用同一份内容与修订号,选择来源与显式语义各是各的。修订
    # 号与执行投影随解析结果带出,冻结点不再二次读。
    exec_cache = ExecChoiceCache()
    ctxs: list[EffectiveContext | None] = []
    for r in resolved:
        ref = r["unit"].get("ref")
        ctx: EffectiveContext | None = None
        error: GraphDispatchError | None = None
        try:
            _unit_cfg = r["unit"].get("execConfigId")
            ctx = await resolve_effective_context(
                db, user_id=owner_id,
                scenario_payload={"definition": r["composed"]},
                project_id=r["scenario_row"].project_id,
                scheme=r.get("scheme"),
                request_bindings=unit_merged_bindings(graph_req, r["unit"]),
                exec_config_id=int(_unit_cfg) if _unit_cfg is not None else None,
                exec_cache=exec_cache,
                participant_overrides=r["unit"].get("participantOverrides"))
        except CONTEXT_ERRORS as e:
            # 码 / 话 / 明细只有一处(execution_context.context_error_of,
            # 台账 §3.159);编排面在话前点出是哪个单元
            shape = context_error_of(e)
            msg = (f"单元 {ref} 执行配置不可用({shape.code}): {e}"
                   if isinstance(e, ExecConfigNotFound)
                   else f"{shape.code}: 单元 {ref}: {shape.message}")
            error = GraphDispatchError(
                msg, code=shape.code, unit=ref,
                **({"extra": shape.extra} if shape.extra else {}))
        else:
            # 临时调整指到圈外的条目:只判被调整到的那些(映射到圈外的
            # 照旧不设闸 —— 编排链的既有边界,随圈定专项另议)
            if ctx.circled and ctx.participant_overrides:
                outside = sorted(set(ctx.participant_overrides.values())
                                 - set(ctx.circled))
                if outside:
                    error = GraphDispatchError(
                        f"单元 {ref} {not_circled_message(outside)}",
                        code="identity_not_circled", unit=ref,
                        extra={"aliases": outside})
            # 步骤引用了参与者标签、所选取的配置行里没有映射:与派发同位
            # (上下文之后、凭证之前)报,不把缺口标签报成「条目未登记」
            if error is None and ctx.participant_gaps:
                error = GraphDispatchError(
                    f"participant_unmapped: 单元 {ref}: "
                    f"{unmapped_message(ctx.participant_gaps)}",
                    code="participant_unmapped", unit=ref,
                    extra={"participants": list(ctx.participant_gaps)})
        if error is not None:
            if per_unit_errors is None:
                raise error from None
            per_unit_errors[ref] = error
            if error.code not in ("identity_not_circled", "participant_unmapped"):
                ctx = None          # 解析本身抛的:这一格没有可列的上下文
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


async def describe_units(
    db: AsyncSession, graph_req: dict, resolved: list[dict], ctxs: list, *,
    user_id: int, cred_project_id: int | None = None,
    unit_errors: dict[str, GraphDispatchError] | None = None,
    own_auths: list[list] | None = None,
    names: dict[str, str] | None = None,
) -> list[dict]:
    """逐单元的生效明细(校验 / 预览面用;页面稿 P12「按前置、成员、后置
    逐单元列出环境、身份和缺项」,第五步 5-3):每单元一行 —— 角色(前置 /
    主体 / 后置)、执行标签、凭证池、生效配置由谁定与圈定集、步骤引用到的
    参与者逐个(身份 / 由谁定 / 实际账户,与单场景生效预览的参与者行同形)、
    参与者缺口、没取到账户的声明名,以及这一单元的领域结论(没有 = null)。

    纯展示、不抛:结论取 :func:`resolve_unit_contexts` 收集来的那一份
    (``unit_errors``),这里不另判;单元内环境混拼只写进 ``error``。账户只给
    id / 账号 / 环境 / 是否默认,没有任何明文凭证。``own_auths`` =
    :func:`unit_own_auths` 的产物,给了才判 ``missingAuths``(与校验面的
    ``auth_alias_unresolved`` 条目同一份);``names`` = scenarioId → 场景名
    (没有就回 scenarioId)。"""
    from sqlalchemy import select

    from ..models import AuthAccount
    from . import participants as participants_svc
    from . import run_prepare
    from .exec_config import carry_overrides_for, carry_removals_for

    role_by_ref: dict[str, str] = {}
    for role, section in (("before", "before"), ("main", "units"),
                          ("after", "after")):
        for u in graph_req.get(section) or []:
            role_by_ref.setdefault(u.get("ref"), role)
    errors = unit_errors or {}
    rows: list[dict] = []
    accounts: list[tuple[dict, dict]] = []      # (参与者行, 条目装载行)
    for i, (r, ctx) in enumerate(zip(resolved, ctxs)):
        unit = r["unit"]
        ref, sid = unit.get("ref"), unit.get("scenarioId")
        err = errors.get(ref)
        row: dict = {
            "ref": ref, "scenarioId": sid,
            "name": (names or {}).get(sid) or sid,
            "role": role_by_ref.get(ref, "main"),
            "env": None,
            "credentialSource": ("project" if cred_project_id is not None
                                 else "personal"),
            "execConfigId": None, "execConfigSource": None, "circled": [],
            "participants": [], "gaps": [], "missingAuths": [],
            "error": ({"code": err.code or "materialize_failed",
                       "message": str(err), **err.extra}
                      if err is not None else None),
        }
        rows.append(row)
        if ctx is None:
            continue                            # 解析本身抛的:只有结论
        row["env"] = ctx.env.snapshot() if ctx.env is not None else None
        row["execConfigId"] = (ctx.exec_cfg.config_id
                               if ctx.exec_cfg is not None else None)
        row["execConfigSource"] = ctx.exec_config_source
        row["circled"] = sorted(ctx.circled)
        row["gaps"] = [dict(g) for g in ctx.participant_gaps]
        if err is None and ctx.env is None and ctx.env_mixed:
            mixed = env_mixed_error(ref, ctx)
            row["error"] = {"code": mixed.code, "message": str(mixed),
                            **mixed.extra}
        if own_auths is not None and i < len(own_auths):
            got = {a.alias for a in own_auths[i]}
            row["missingAuths"] = sorted(
                a for a in ctx.auth_aliases if a not in got)
        definition = r["composed"]
        declared = participants_svc.resolve_labels(definition)
        if not declared:
            continue                            # 没有参与者声明的单元不带行
        # 条目装载行带上账号:与单场景生效预览同一个装配器(预览与执行同源)
        cfg = await run_prepare.resolve_effective_config(
            db, definition, bindings=ctx.bindings, user_id=user_id,
            project_id=r["scenario_row"].project_id, environment=ctx.env,
            cred_project_id=cred_project_id, slot_map=ctx.slot_map or None,
            exec_carry_overrides=carry_overrides_for(ctx.exec_cfg),
            exec_carry_removals=carry_removals_for(ctx.exec_cfg))
        locations = participants_svc.ref_locations(definition)
        originals = {o["label"]: o["originalIdentity"]
                     for o in ctx.participant_override_rows}
        gap_reason = {g["label"]: g["reason"] for g in ctx.participant_gaps
                      if g.get("reason")}
        for label, (key, display, service) in sorted(declared.items()):
            if label not in ctx.auth_aliases:
                continue                        # 声明了、没有步骤引用:不列
            identity = ctx.participant_map.get(label)
            auth = cfg.auths.get(label) or {}
            item: dict = {
                "key": key, "display": display, "service": service,
                "label": label, "identity": identity,
                "steps": list(locations.get(label, {}).get("steps", [])),
                "source": (None if identity is None else
                           "request_override" if label in originals
                           else "exec_config"),
                "account": None,
            }
            if label in originals:
                item["originalIdentity"] = originals[label]
            if label in gap_reason:
                item["reason"] = gap_reason[label]
            if auth.get("bindingId"):
                accounts.append((item, auth))
            row["participants"].append(item)
    # 账号只取账号这一列:口令与账号扩展字段不出读面
    ids = sorted({a["bindingId"] for _item, a in accounts})
    if ids:
        usernames = {rid: name for rid, name in (await db.execute(
            select(AuthAccount.id, AuthAccount.username).where(
                AuthAccount.id.in_(ids)))).all()}
        for item, a in accounts:
            if a["bindingId"] in usernames:
                item["account"] = {
                    "id": a["bindingId"], "username": usernames[a["bindingId"]],
                    "envId": a.get("envId"), "isDefault": a.get("isDefault")}
    return rows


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
    return await freeze_checked_units(db, graph_req, owner_id, resolved, ctxs,
                                      cred_project_id=cred_project_id)


async def freeze_checked_units(
    db: AsyncSession, graph_req: dict, owner_id: int, resolved: list[dict],
    ctxs: list[EffectiveContext], *, cred_project_id: int | None,
) -> tuple[list[str], list[str], dict | None]:
    """预检使用展示所依据的上下文，派发使用本次实际入队的快照。"""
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
            # 请求级的临时调整里生效的那些(第五步 5-3):条目已并进上面两份
            # 映射,这里留档 —— 哪些位置是临时指的、原来指的是谁
            participant_overrides=list(ctx.participant_override_rows),
            env_snapshot=(ctx.env.snapshot() if ctx.env is not None else {}),
            accounts=accounts, row_bindings=[], addresses=addresses,
            carry_ctx=carry_ctx, carry_overrides=overrides,
            carry_removals=removals, cred_project_id=cred_project_id,
            exec_combo_refs=_es.combo_refs_snapshot(ctx.exec_cfg)))
    return _es.graph_snapshot(units)
