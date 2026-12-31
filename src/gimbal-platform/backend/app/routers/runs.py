"""POST /api/runs — trigger a Scenario run (V3 composer).

Thin wrapper around :func:`app.services.run_dispatcher.dispatch_run`
(which creates the Execution row and spawns the per-(dataset × row)
fan-out: compose → Plate /convert → case 落盘 → ``gimbal run launch``
子进程执行).

认证(webhook v4 §3.1):``principal_or_user`` 分流 —— JWT 行为不变;
``Bearer gtk_…`` 个人访问令牌进站(平台令牌随 authz C1 退役)。
判定链:① 认证(deps)→ ② M1 不带配方 → ③ 方案物化 → ④ 场景前提
(个人 = can_run_scenario;平台 = 公共 + 只读闸 + 非临时调用)→
⑤ 令牌范围(别名集 ⊆ 范围别名 ∧ 凭证集 ⊆ 范围凭证,缺项分类)→
⑥ 追溯计算(resolvedServices / builtinAuths / outOfScope)→ 派发。

Error mapping (per the agreed run-failure semantics):
* scenario / data_set missing → 404
* 没有执行权 → 403 ``not_owner``;有执行权但目标项目不在 active → 409
  ``project_not_active``(与项目路径同码,见 :func:`_require_can_run`)
* empty dataSetIds is legal (D12 baseline run: one implicit empty
  override row — direct-fill values + shared-var defaults)
* plate / launcher 故障 mid-fan-out → the Execution row is marked
  ``status='failed'`` and the JSONL log records the error, but the
  response is **201 with runId** (so the UI can navigate to
  ``/executions`` and see what happened).
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser, principal_or_user
from ..schemas.scenario_composer import (
    DataSetSelection,
    ParticipantOverride,
    RunOptions,
    RunRequest,
    RunResponse,
    ServiceBinding,
    scheme_version_pair_missing,
)
from ..services import access_token as at
from ..services import (
    run_dispatcher,
    run_params,
    scenario_store,
    scheme_store,
)
from ..services.access_token import Principal
from ..services.entry_flags import ENTRY_CONTRACT_V2, ENTRY_SCHEME_BATCH, require_entry

router = APIRouter(prefix="/runs", tags=["runs"])


DbSession = Annotated[AsyncSession, Depends(get_db)]
PrincipalIn = Annotated[Principal, Depends(principal_or_user)]


# 修复方案 2026-11-01 §1:入站调用**只能选择平台上已有的配方,
# 不能携带配方** —— 服务地址/凭证别名/数据集/注入条目一律由服务端按
# 运行方案读取(方案由场景属主在平台维护,是可信来源)。否则
# serviceBindings.url 可以改写被测地址、把注入的凭证发到任意主机。
# v4 口径不变(§3.1 ②);graph 为 JWT 专属 —— 令牌带 graph 由
# 本清单一并拒(422)。
# 改造计划 S05:v2 发起的预检证据两样,按「带了」判(场景版本 0 是合法值,
# 不能按真值)—— 禁带清单与入口的「缺一 422 precheck_evidence_missing」
# 共用这一份。
_PRECHECK_EVIDENCE_FIELDS = (
    ("expected_scenario_revision", "expectedScenarioRevision"),
    ("input_credential", "inputCredential"),
)
_INBOUND_FORBIDDEN_FIELDS = (
    ("service_bindings", "serviceBindings"),
    ("data_set_ids", "dataSetIds"),
    ("data_set_selection", "dataSetSelection"),
    ("injection_entry_ids", "injectionEntryIds"),
    ("graph", "graph"),
    # S8:项目凭证只对 JWT 手动执行开放(令牌范围只覆盖个人池)
    ("credential_source", "credentialSource"),
    # 0072(计划切片 2):执行配置对令牌入口开放 —— 个人 Token 可显式
    # 选本人个人行或当前项目行,项目 Token 只能显式选令牌所属项目的
    # 行(派发面 _resolve_dispatch_exec_cfg fail-closed 校验);故
    # execConfigId 不再列入令牌禁带清单。
    # 第五步 5-1(Q06,2026-12-28 用户评审定):请求级的临时调整
    # (participantOverrides)同样对令牌面开放 —— 标准 / RAW / 预检 / 预览
    # 四处与 JWT 手动发起同一条解析、同一道门:并进参与者映射之后取用、
    # 圈定、令牌范围比的都是调整后的最终身份(_token_slot_map 把它带进
    # 换算表;范围外照 403 + inbound.denied 审计);随发起清除、不落配置。
    # 编排图与 graph 同发的顶层调整仍是 409 participant_overrides_unsupported
    # —— 编排的调整逐单元给(GraphUnitSpec.participantOverrides,5-3 Q08);
    # 临时调用携带同样 409。
    # 改造计划 S05(2026-12-29 用户裁决 ① ②):新版交互契约标记
    # (execConfigContract)与 v2 发起的预检证据两样(expectedScenarioRevision /
    # inputCredential)只给 JWT 面 —— 令牌发起不带标记(旧规则),证据是
    # JWT 预检签给本人的凭据,令牌面没有这一步;三样同样 422 拒收。
    ("exec_config_contract", "execConfigContract"),
    *_PRECHECK_EVIDENCE_FIELDS,
)
# runOptions 只开放 stepTo(截断执行,无地址/凭证语义);其余键任何
# 非缺省值都拒 —— 尤其 nRuns/parallel(资源面)与 debug(强制 server 链)。
_INBOUND_OPTIONS_DENIED = (
    ("debug", "runOptions.debug"),
    ("step_from", "runOptions.stepFrom"),
    ("subscribe", "runOptions.subscribe"),
)


def _reject_inbound_recipe(body: RunRequest) -> None:
    offenders: list[str] = [
        label for attr, label in _INBOUND_FORBIDDEN_FIELDS
        if getattr(body, attr)
    ]
    # 证据两样按「带了」判:expectedScenarioRevision=0 / inputCredential="" 是
    # 真值判不到的合法值(上面真值已收的非空值这里不重复)
    offenders.extend(
        label for attr, label in _PRECHECK_EVIDENCE_FIELDS
        if getattr(body, attr) is not None and not getattr(body, attr))
    opts = body.run_options
    if opts is not None:
        offenders.extend(
            label for attr, label in _INBOUND_OPTIONS_DENIED
            if getattr(opts, attr) is not None)
        if int(opts.n_runs or 1) != 1:
            offenders.append("runOptions.nRuns")
        if int(opts.parallel or 1) != 1:
            offenders.append("runOptions.parallel")
    if offenders:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "inbound_field_not_allowed",
                "message": ("令牌调用不能携带执行配方,以下字段由服务端按"
                            "运行方案读取(graph 为 JWT 专属): "
                            + "、".join(offenders)),
                "fields": offenders,
            })


def _scheme_not_owned(scheme_id: str) -> HTTPException:
    """显式给出的方案不属于目标场景 —— 422 ``scheme_not_owned``(令牌面
    ``_apply_scheme_recipe`` 与 JWT 手动发起同码)。"""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "scheme_not_owned",
            "message": f"执行方案不存在或不属于该场景: {scheme_id}",
        })


async def _apply_scheme_recipe(
    db: AsyncSession, scen, body: RunRequest,
):
    """M1:按方案覆盖请求配方(令牌分支专用,见模块注释)。

    - ``schemeId == "raw"``:保留字虚拟裸方案(设计 2026-11-13 决策 3)
      —— 零存储零迁移,不取任何方案配方,直接返回 None;carry 由派发
      段 skip_carry 关闭。真实方案 id 是 rs-NNN 命名空间,与保留字无冲突;
    - ``schemeId`` 显式给出:必须属于本场景,否则 422 ``scheme_not_owned``
      (调用方给了错的 id 就明确拒绝 —— 静默回落默认方案会跑错配方);
    - 未给:默认方案(``scheme_store.resolve_for_run`` 同一实现,与集成
      链的选择段不漂移),无方案 = 空配方(基线执行口径);
    - 覆盖 serviceBindings / dataSetIds / dataSetSelection /
      injectionEntryIds,runOptions 以方案 options 为底、仅用请求的
      ``stepTo`` 覆盖;``schemeId`` / ``schemeName`` 写方案真值(溯源);
    - 2026-12-17:调用方没带 ``expectedRevision`` / ``expectedSchemeUid``
      时,把读到的这一对写进请求(派发段照它核对,见下)。

    返回所应用的方案行(无方案/raw = None;§7-③,唯一调用方)。
    """
    from ..services import scheme_store
    from ..services.run_params import RAW_SCHEME_ID

    scheme = None
    if body.scheme_id == RAW_SCHEME_ID:
        # 决策 3:raw 保留字 —— 跳过方案应用,配方字段保持请求原样
        # (M1 下 = 空);schemeId 留 "raw" 供 config_json 溯源与 rerun 回放
        body.scheme_name = None
        return None
    if body.scheme_id:
        try:
            scheme = await scheme_store.get_row(
                db, scen.scenario_id, body.scheme_id)
        except KeyError:
            raise _scheme_not_owned(body.scheme_id) from None
    else:
        scheme = await scheme_store.resolve_for_run(
            db, scen.scenario_id, None)
    # ── §20.3 统一装配闸(UPC M3 令牌执行面)───────────────────────
    # 方案待修复(blocked)不进入配方应用 —— 先于绑定/数据集/注入装配
    # 与后续任何凭证解析;投影原因走 GENERIC(不透传内部 reason)。
    if scheme is not None:
        from ..services.scheme_repair import (
            SchemeRepairRequired,
            require_ready,
        )
        try:
            require_ready(scheme)
        except SchemeRepairRequired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "scheme_repair_required",
                    "message": ("运行方案处于待修复状态(组合依赖受阻),"
                                "请先在方案修复入口完成修复(§20.3)"),
                }) from None
    # 方案版本校验(2026-12-16 第五份评审):令牌调用可带 expectedRevision
    # (不在禁带清单里),不静默忽略 —— 判定只在派发段做一处(令牌调用同样
    # 经 dispatch_target:带了就与装配消费的那一行比,不一致 409 同码)。
    # 此前这里另写了一份;变异核对发现拿掉它 0 红(派发段先于装配落地就
    # 拒了),冗余的一份删掉。
    # 方案版本盖章(2026-12-17 第六份评审):配方取自这一行,把读到的
    # 「实体 + 修订」写进请求 —— 派发段照它核对,这里与派发段之间方案变了
    # (同号重建 / 改过)就拒,不会「配方取自旧版、组合取自新版」。调用方
    # 自己带了的不动(新旧由派发段判)。
    if (scheme is not None and body.expected_revision is None
            and body.expected_scheme_uid is None):
        body.expected_revision = int(scheme.revision or 0)
        body.expected_scheme_uid = str(scheme.scheme_uid)
    payload = (scheme.payload if scheme is not None else {}) or {}
    from ..schemas.scenario_composer import scrub_retired_bindings
    # ── M3 执行装配:组合垫底(令牌面,v4 §3.2「覆写源 = {**组合,
    #    **方案} —— 装载时合并,覆写前垫请求会被整体覆写冲掉」)────
    # scheme_bindings_with_combo 单源读取(显式列 → 条目映射);
    # 请求级配方已被 M1 配方禁令拒绝,此处就是完整覆写源。
    if scheme is not None:
        from ..services.account_combo import scheme_bindings_with_combo
        _merged_bindings = await scheme_bindings_with_combo(db, scheme)
    else:
        _merged_bindings = scrub_retired_bindings(
            payload.get("serviceBindings"))
    body.service_bindings = {
        k: ServiceBinding(**v) for k, v in _merged_bindings.items()
    }
    body.data_set_ids = [str(x) for x in (payload.get("dataSetIds") or [])]
    body.data_set_selection = [
        DataSetSelection(**s)
        for s in (payload.get("dataSetSelection") or [])
        if isinstance(s, dict)
    ]
    body.injection_entry_ids = [
        str(x) for x in (payload.get("injectionEntryIds") or [])]
    opts = {
        k: v for k, v in (payload.get("options") or {}).items()
        if k in RunOptions.model_fields
    }
    requested_step_to = (body.run_options.step_to
                         if body.run_options is not None else None)
    if requested_step_to is not None:
        opts["step_to"] = requested_step_to
    body.run_options = RunOptions(**opts) if opts else None
    body.scheme_id = scheme.scheme_id if scheme is not None else None
    body.scheme_name = scheme.name if scheme is not None else None
    return scheme


async def _record_inbound_activity(
    db: AsyncSession, principal: Principal, resp: RunResponse,
    *, body: RunRequest, scen=None,
) -> None:
    """令牌触发写一条时间线事件(§7.3):actor = 令牌属主。JWT 调用
    no-op(与 audit.record_inbound 同口径)。best-effort,失败不阻断
    业务。authz C1:平台令牌分支随平台模式退役删除。"""
    if not principal.is_token:
        return
    from ..services import activity as activity_svc
    detail: dict = {
        "fn": "adhoc" if body.steps is not None else "scenario",
        "execution_id": resp.execution_id, "run_id": resp.run_id,
        "scenario_id": scen.scenario_id if scen is not None else None,
        "scenario_name": scen.name if scen is not None else None,
        "client_ref": body.client_ref,
        "identity_mode": principal.identity_mode,
        "token_id": principal.token_id,
        "token_name": principal.token.name,
    }
    if body.steps is not None:
        # 临时调用:全量请求信息(与审计同源)
        detail["steps"] = body.steps
        detail["release"] = body.release
    await activity_svc.record(
        db, actor_id=principal.user.id, kind=activity_svc.KIND_INBOUND_RUN,
        resource_type="inbound", resource_id=str(principal.token_id),
        detail=detail)


def _deny_token_scope(missing: list[at.ScopeMissing]) -> HTTPException:
    return HTTPException(
        status_code=403,
        detail={
            "code": at.ERR_RESOURCE_NOT_ALLOWED,
            "message": ("超出令牌授权范围:" + at._missing_summary(missing)
                        + ";" + at.missing_hint(missing)),
            "missing": [{"kind": m.kind, "name": m.name, "deleted": m.deleted}
                        for m in missing],
        })


async def _token_slot_map(db, user_id: int, scen, body, principal, *,
                           scheme) -> dict:
    """令牌范围比对用的换算表(声明名 → 实际取用的条目)= 生效执行上下文
    的整份 ``slot_map``:执行配置的旧换用 ∪ 参与者映射(映射来源第一步,
    2026-12-17;第八份评审扩到旧换用)。范围比对的是最终身份 —— 不折的
    话,参与者标签(未登记名)不参与比对、映射到范围外的条目会被放行;
    旧换用则是比对声明名、装载换用目标(access_token.py 注释「令牌面不吃
    换用」自 0072 起已不成立)。

    输入与派发段 ``_resolve_dispatch_context`` 逐项相同(方案行 = 路由层
    刚应用的那一张、请求绑定、显式配置 id、令牌所属项目),所以这里
    比对的与派发装载的是同一份解析;返回的表由派发段核对(第七份评审
    P1-03),两次不一致 → 409 exec_config_changed。

    解析里的领域错误:撞名 / 绑定失效 / 临时调整不合法 → 409 同码,在范围闸
    之前报;执行配置不可加载、绑定别名失效、组合缺失、配置引用的参与者组合
    用不了(第四步第一片)→ **不抢在范围闸之前报**,当作空表(没有可比对的
    身份)继续 —— 派发段会以同一个错误拒(404 exec_config_not_found / 409
    同码),装载不会发生;空表也在核对之列,两次之间配置变出来的换用
    同样会被 409 拦下。"""
    from ..services.exec_config import ExecConfigComboUnusable, ExecConfigNotFound
    from ..services.execution_context import (
        CONTEXT_ERRORS,
        ComboMissing,
        context_error_of,
        resolve_effective_context,
    )
    from ..services.service_aliases import BindingAliasInvalid

    _tok = principal.token
    try:
        ctx = await resolve_effective_context(
            db, user_id=user_id, scenario_payload=scen.payload,
            project_id=scen.project_id, scheme=scheme,
            request_bindings={
                k: b.model_dump(by_alias=True)
                for k, b in (body.service_bindings or {}).items()},
            exec_config_id=getattr(body, "exec_config_id", None),
            exec_config_mode=getattr(body, "exec_config_mode", None),
            exec_choice_project_id=(
                getattr(_tok, "project_id", None)
                if getattr(_tok, "kind", None) == "project" else None),
            # 项目令牌的配置只认项目行(第五步 5-1 收紧):负责人本人的个人行
            # 同样装不到 —— 在这里降级成空表,派发段以 404 拒
            project_token=getattr(_tok, "kind", None) == "project",
            credential_source=getattr(body, "credential_source", None),
            # 请求级的临时调整(第五步 5-1,Q06):令牌面与 JWT 面同一份解析 ——
            # 调整并进映射之后再折,范围比对的是调整后的最终身份
            participant_overrides=(
                [o.model_dump() for o in body.participant_overrides]
                if getattr(body, "participant_overrides", None) else None))
    except (ExecConfigNotFound, BindingAliasInvalid, ComboMissing,
            ExecConfigComboUnusable):
        # 这四类在这里降级成空表(派发段按自己的口径收口,这里不抢先报)——
        # 都是配置装载面的错;下面几类是场景声明 / 请求本身的毛病,409 带明细
        return {}
    except CONTEXT_ERRORS as e:
        shape = context_error_of(e)
        raise HTTPException(shape.status, detail={
            "code": shape.code, "message": shape.message,
            **shape.extra}) from None
    return dict(ctx.slot_map)


def _scope_missing_detail(missing: list[at.ScopeMissing],
                          **extra) -> dict:
    """§7.2 ``inbound.denied`` 的范围拒绝 detail(拒绝原因与缺项;
    令牌只记 hint 由 record_inbound 资源列承担)。"""
    return {
        "reason": at.ERR_RESOURCE_NOT_ALLOWED,
        "missing": [{"kind": m.kind, "name": m.name, "deleted": m.deleted}
                    for m in missing],
        **extra,
    }


def _builtin_auths(scen) -> list[str]:
    """场景内置认证的用户名列表(§7.1:不含密码)。"""
    from ..services.run_prepare import built_in_user_aliases
    return built_in_user_aliases(scen.payload)


async def _require_can_run(db, user, scen, *, what: str) -> None:
    """发起执行的资格(个人模式):没有执行权 403 ``not_owner``(既有码);有执行权
    但目标项目不在 active 409 ``project_not_active`` —— 与项目路径
    (``POST /projects/{pid}/scenarios/{sid}/execute``)同码。此前全局路径把
    「项目冻结」也说成「不是属主」,两侧不一致(切片 1d 遗留,授权体系 1h 对齐)。
    ``what`` 进错误文案(场景本身,或编排里的哪个单元)。"""
    from ._ownership import can_run_scenario, frozen_for_run

    if await can_run_scenario(
            db, user, scenario_id=scen.scenario_id,
            owner_id=scen.owner_id, project_id=scen.project_id):
        return
    frozen = await frozen_for_run(db, user, project_id=scen.project_id)
    if frozen is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "project_not_active",
                    "message": f"项目状态为 {frozen},归档起禁止发起执行(§13.1)"})
    raise HTTPException(
        status_code=403,
        detail={
            "code": "not_owner",
            "message": ("only the scenario's owner (or admin, or a "
                        "share reference) can run " + what),
        })


async def _post_adhoc_run(
    principal: Principal, db: AsyncSession, body: RunRequest,
) -> RunResponse:
    """P3 临时调用分支:身份闸 → 配方字段禁令 → :func:`adhoc_run.
    prepare_adhoc` → :func:`run_dispatcher.dispatch_target`(source_type='ad_hoc',
    占位 id)。全部校验在建执行行之前,不通过即 4xx。

    发起身份:v4 §3.1 ④ / D20 只对**个人令牌**;第五步 5-1(Q07,2026-12-28
    用户评审定)起闸改按 ``access_tokens.allow_adhoc`` —— 个人令牌签发即
    授予(存量由迁移 0084 回填,行为不变),**项目令牌缺省不授予**,须项目
    管理员显式开启;未授予 403 ``adhoc_not_granted``。JWT 仍 403
    ``adhoc_personal_token_only``。

    项目令牌发起:恒用所属项目的凭证池(服务端写点,与库场景同款)、执行
    配置只认该项目的行、执行属主 = 负责人;执行记录**不归属项目**(临时调用
    没有场景,与个人令牌同形)。"""
    from ..services import adhoc_run, plate_client, run_prepare

    if not principal.is_token:
        raise HTTPException(
            status_code=403,
            detail={"code": at.ERR_ADHOC_PERSONAL_ONLY,
                    "message": "临时调用只对个人访问令牌开放"})
    if not principal.token.allow_adhoc:
        raise HTTPException(
            status_code=403,
            detail={"code": at.ERR_ADHOC_NOT_GRANTED,
                    "message": "该令牌未获授予临时调用(项目令牌须由项目管理员"
                               "在令牌管理里开启)"})
    # §三:除 steps / release / clientRef / callbackPath 外的配方字段一律拒
    offenders = adhoc_run.recipe_fields_present(body)
    if offenders:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "adhoc_field_not_allowed",
                "message": "临时调用不接受以下字段(没有数据集/注入/编排/"
                           "方案/runOptions 语义): " + "、".join(offenders),
                "fields": offenders,
            })
    # 项目令牌恒用所属项目的凭证池(M3;credentialSource 已被 M1 配方禁令
    # 拒 → 这里是服务端唯一写点)。身份与账户只在项目池解析、执行配置只认
    # 该项目的行(adhoc_run.prepare_adhoc 带项目参数)
    _adhoc_pid = principal.project_id
    if _adhoc_pid is not None:
        body.credential_source = "project"
    run_id = run_dispatcher.new_run_id()   # 占位 id 先于派发用到
    try:
        payload, _slot_map = await adhoc_run.prepare_adhoc(
            db, body, run_id=run_id, user_id=principal.user.id,
            project_id=_adhoc_pid)
    except adhoc_run.AdhocRejected as e:
        raise HTTPException(
            status_code=e.status,
            detail={"code": e.code, "message": e.message, **e.extra}) from None
    except plate_client.PlateUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "plate_unavailable",
                    "message": f"临时调用派发前校验需要 plate: {e}"}) from None
    # ⑤ 令牌范围:别名集 = steps[].service;凭证集 = 别名表凭证默认,
    # 按校验链解析出的换用表折成最终身份(第八份评审:此前比对的是声明
    # 名,装载的是换用目标 —— 范围外的账户照常被装载)
    used = await at.used_sets_for_adhoc(db, body.steps, lookup=_slot_map)
    missing = await at.check_scope(db, principal.token,
                                   principal.user.id, used)
    if missing:
        from ..services import audit as _audit
        await _audit.record_inbound(
            db, principal, "inbound.denied",
            detail=_scope_missing_detail(
                missing, fn="adhoc",
                endpoints=[str(dict(st).get("endpoint"))
                           for st in body.steps]))
        raise _deny_token_scope(missing)
    target = run_dispatcher.RunTarget(
        scenario_id=run_prepare.adhoc_placeholder_id(run_id),
        payload=payload, source_type="ad_hoc")
    # §7.1 追溯:临时调用地址全部经 ③(标签部署地址;§8.2 链 =
    # 身份标签 > 平台默认);无内置认证、无范围外目标。服务地址与环境
    # 不在这里算(2026-12-18 第十份评审 P1-01):此前路由层按**声明身份**
    # 自己推一次环境做 env_mixed 兜底与地址预计算 —— 换用后的最终身份
    # 都在同一环境时,声明身份 SIT + UAT 会被误判混拼 409,合法请求到不了
    # 派发段。现在 resolvedServices 只由派发段按生效环境生成(同一份换算
    # 表折出的最终身份);混环境由 prepare_adhoc 的校验链按最终身份先报
    # (check_addresses / resolve_versions,同码 409、同 identities 明细),
    # 派发段的环境解析同样按最终身份,是装载前的第二道 —— 这一层不再有
    # 独立的环境判定。
    trace = {
        "builtinAuths": [],
        "token": {"id": principal.token.id, "name": principal.token.name,
                  "kind": principal.token.kind},
        "outOfScope": {"targets": [], "builtinAuths": [],
                       "strategyEntries": []},
    }
    try:
        resp = await run_dispatcher.dispatch_target(
            db, principal.user.id, body, target, run_id=run_id,
            token=principal.token, trace=trace,
            # 范围比对用过的换用表钉给派发核对(与库场景同一道)
            checked_slot_map=_slot_map)
    except run_dispatcher.NotFound as e:
        raise HTTPException(status_code=404, detail={"code": e.code, "message": e.message})
    except run_dispatcher.Conflict as e:
        raise HTTPException(status_code=409, detail={"code": e.code, "message": e.message, **e.extra})
    except adhoc_run.AdhocRejected as e:
        # 派发段冻结前的核验与校验链同一通道(第二十八轮评审 P2-01:地址被撤
        # → 422 adhoc_service_unresolved,不建执行行)
        raise HTTPException(
            status_code=e.status,
            detail={"code": e.code, "message": e.message, **e.extra}) from None
    from ..services import audit as audit_svc
    await audit_svc.record_inbound(db, principal, "inbound.run", detail={
        "fn": "adhoc",
        # G4 增强:临时调用记**全量请求信息**(steps 原样 + 版本覆盖)
        # ——端点串只是索引,取证需要调用方到底发了什么。
        "steps": body.steps,
        "release": body.release,
        "endpoints": [str(dict(st).get("endpoint")) for st in body.steps],
        "execution": resp.execution_id, "run_id": resp.run_id,
        "client_ref": body.client_ref,
        "scope_aliases": used.aliases,
        "scope_auths": used.auths,
        # §7.2 resolvedServices 摘要(临时调用全走别名 ③层,§7.1)
        "resolvedServices": trace["resolvedServices"]})
    await _record_inbound_activity(db, principal, resp, body=body)
    return resp


async def _preview_scenario(db: DbSession, principal: Principal,
                            body: dict):
    """预览的目标场景:sid 必填、行存在、可读(区锁与属主闸,404 不泄露
    存在性)。"""
    sid = body.get("scenarioId")
    if not sid:
        raise HTTPException(422, detail={"code": "scenario_id_required",
                                         "message": "scenarioId 必填"})
    scen = await scenario_store.get_row(db, sid)
    if scen is None:
        raise HTTPException(404, detail={"code": "scenario_not_found",
                                         "message": f"scenario not found: {sid}"})
    from ._ownership import can_read_scenario_row
    user = principal.user
    if at.zone_locked_out(principal, scen.project_id) \
            or not await can_read_scenario_row(db, user, scen):
        raise HTTPException(404, detail={"code": "scenario_not_found",
                                         "message": f"scenario not found: {sid}"})
    return scen


def _preview_request_bindings(body: dict) -> tuple[dict, bool]:
    """手写 dict 入口的形状门 —— serviceBindings
    非 dict 形态(如 list)此前 .items() 直接 AttributeError → 500,
    应 422(fail-fast 不晚崩)。返回 (绑定原值, 请求带没带):带没带决定
    绑定来源(请求优先)。"""
    from pydantic import ValidationError

    from ..schemas.scenario_composer import ServiceBinding
    _raw_bindings = body.get("serviceBindings")
    if _raw_bindings is not None and not isinstance(_raw_bindings, dict):
        raise HTTPException(422, detail={
            "code": "binding_invalid",
            "message": "serviceBindings 必须是对象(服务键 → 绑定)"})
    try:
        bindings_raw = {
            str(k): ServiceBinding.model_validate(v).model_dump()
            for k, v in (_raw_bindings or {}).items()}
    except ValidationError as e:
        raise HTTPException(422, detail={
            "code": "binding_invalid",
            "message": e.errors()[0].get("msg", str(e))}) from None
    return bindings_raw, _raw_bindings is not None


async def _preview_scheme(db: DbSession, sid: str,
                          body: dict) -> tuple[object | None, dict, bool]:
    """方案面:方案行(修复闸 + 版本闸)+ 它自带的绑定原值。raw 保留字:
    零方案的虚拟裸配方(与派发同款)—— 不查方案、不取方案与组合绑定、
    carry 关闭。执行可用而预览 404,就没有可比的基准。"""
    from ..schemas.scenario_composer import scrub_retired_bindings
    from ..services import scheme_store
    scheme_id = body.get("schemeId")
    _raw = scheme_id == run_params.RAW_SCHEME_ID
    if not (scheme_id and not _raw):
        return None, {}, _raw
    sch = None
    _scheme_b: dict = {}
    # 预览面的绑定来源与派发同一条规则(2026-12-16 第四份评审 P1-02):请求
    # 带了 serviceBindings 就只认请求 —— 用户清空的绑定不被方案原值合并
    # 回来,``{}`` 是一份明确的不带;没带才以方案原值铺底,省略绑定的调用
    # 方看到的仍是「按方案跑」。此前一律「方案铺底、请求覆盖」:执行器
    # 右栏对默认方案补传 schemeId 之后,右栏里清空的绑定会在预览里被合并
    # 回来,派发却按清空后的发。组合垫底在解析器里做,与绑定来源无关。
    try:
        sch = await scheme_store.get_row(db, sid, scheme_id)
        # §20.3 统一装配闸(UPC M3 预览装配面):blocked 方案不进入
        # 生效配置装配 —— 预览会解析别名/凭证终值,与执行同一受控
        # 面;先于任何装配解析拒绝(错误码与执行面同源)。
        from ..services.scheme_repair import (
            SchemeRepairRequired,
            require_ready,
        )
        try:
            require_ready(sch)
        except SchemeRepairRequired:
            raise HTTPException(409, detail={
                "code": "scheme_repair_required",
                "message": ("运行方案处于待修复状态(组合依赖受阻),"
                            "请先在方案修复入口完成修复(§20.3)")})
        # 方案版本校验:预览带 expectedRevision 与 expectedSchemeUid 时与
        # 刚取到的这一行比,不一致与派发同码 409 —— 三个入口对「哪个版本
        # 的方案」给同一个答案;实体不同是「删除后重建」,另带 schemeRecreated。
        from ..services.scheme_store import SchemeRevisionConflict, check_scheme_version
        _expected_rev = body.get("expectedRevision")
        _expected_uid = body.get("expectedSchemeUid")
        if _expected_rev is not None and not isinstance(_expected_rev, int):
            raise HTTPException(422, detail={
                "code": "expected_revision_invalid",
                "message": "expectedRevision 须是整数"})
        if scheme_version_pair_missing(_expected_rev, _expected_uid):
            raise HTTPException(422, detail={
                "code": "expected_revision_invalid",
                "message": "expectedRevision 与 expectedSchemeUid 须同时提供"})
        try:
            check_scheme_version(sch, _expected_rev, _expected_uid)
        except SchemeRevisionConflict as e:
            raise HTTPException(409, detail={
                "code": "scheme_revision_conflict", "message": str(e),
                "expectedRevision": e.expected,
                "currentRevision": e.actual,
                **({"schemeRecreated": True} if e.recreated else {})}) from None
        # §8.2:方案不携带环境链位(ADR-0003 #21)—— 存量 payload 键不再消费
        _scheme_b = scrub_retired_bindings(
            (sch.payload or {}).get("serviceBindings"))
    except KeyError:
        raise HTTPException(404, detail={
            "code": "run_scheme_not_found",
            "message": f"run scheme {scheme_id} not found"}) from None
    return sch, _scheme_b, _raw


def _preview_exec_choice(principal: Principal,
                         body: dict) -> tuple[int | None, str | None, str | None]:
    """分层②:执行配置(§11.2 单选 —— 显式 = 本人个人行或当前项目行,
    未显式 = 项目默认行;个人默认不参与后端解析;预览与执行同源)。
    Q04:``execConfigMode=project_default``(跟随项目默认,方案固定不参与)
    与 ``execConfigId`` 互斥;其余取值 422。
    S8:凭证来源(同执行请求 credentialSource;项目凭证须是项目成员;
    项目令牌恒用项目凭证,M2b Q2)。"""
    _req_exec = body.get("execConfigId")
    if _req_exec is not None and not isinstance(_req_exec, int):
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigId 须是整数"})
    _mode = body.get("execConfigMode")
    if _mode is not None and _mode != "project_default":
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigMode 只能是 project_default"})
    if _mode is not None and _req_exec is not None:
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigMode=project_default 与 execConfigId 不能同时提供"})
    cred_src = body.get("credentialSource")
    if principal.project_id is not None:
        cred_src = "project"          # M2b Q2:项目令牌恒用项目凭证
    if cred_src not in (None, "personal", "project"):
        raise HTTPException(422, detail={
            "code": "credential_source_invalid",
            "message": "credentialSource 只能是 personal / project"})
    return _req_exec, cred_src, _mode


def _preview_contract(principal: Principal, body: dict) -> str | None:
    """改造计划 S05:``execConfigContract`` 只认 ``v2``(其余 422,与
    execConfigMode 同码);令牌面带了就拒(与派发 / 预检同码 —— 令牌发起不
    带标记,预览若认了它,看到的就不是令牌发起会得到的那一份)。"""
    raw = body.get("execConfigContract")
    if raw is None:
        return None
    if principal.is_token:
        raise HTTPException(422, detail={
            "code": "inbound_field_not_allowed",
            "message": ("令牌调用不能携带执行配方,以下字段由服务端按"
                        "运行方案读取: execConfigContract"),
            "fields": ["execConfigContract"]})
    if raw != "v2":
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigContract 只能是 v2"})
    return raw


async def _resolve_preview_context(db: DbSession, *, principal: Principal,
                                   user, scen, sch, bindings_raw: dict,
                                   has_request_bindings: bool, scheme_b: dict,
                                   req_exec: int | None,
                                   exec_mode: str | None,
                                   cred_src,
                                   req_overrides: list[dict] | None = None,
                                   exec_contract: str | None = None,
                                   ) -> object:
    """生效执行上下文(execution_context 单源,2026-12-15 第二轮评审 P1-03):
    绑定 / 换用 / 圈定 / 标签 / 凭证池与预检、派发取同一份,「先绑定、
    再取配置、再算换用、再解标签」的顺序只在那里写一遍。领域错误在此映射
    成状态码,先后 = 解析器的固定顺序,状态码与派发面相同(配置 404 →
    绑定 409 → 组合 409);标签混拼与凭证来源可用性带在上下文里,各面在
    自己的位置报。"""
    from ..services.execution_context import (
        CONTEXT_ERRORS,
        context_error_of,
        resolve_effective_context,
    )
    try:
        return await resolve_effective_context(
            db, user_id=user.id, scenario_payload=scen.payload or {},
            project_id=scen.project_id, scheme=sch,
            request_bindings=(bindings_raw if has_request_bindings else None),
            base_bindings=scheme_b,
            exec_config_id=req_exec, exec_config_mode=exec_mode,
            credential_source=cred_src,
            exec_choice_project_id=principal.project_id,
            # 项目令牌的配置只认项目行(第五步 5-1 收紧):预览 / 预检与派发
            # 同一个答案(配置行用不了 404)
            project_token=principal.project_id is not None,
            participant_overrides=req_overrides,
            # 改造计划 S05:新版交互契约标记(跟随项目默认也换用)
            exec_config_contract=exec_contract)
    except CONTEXT_ERRORS as e:
        # 领域错误的码 / 状态 / 话 / 明细只有一处(execution_context.
        # context_error_of,台账 §3.159):预览、预检、派发、编排、取数同一个
        # 答案 —— 配置行用不了 404,其余是「这份配置 / 调整现在跑不了」的
        # 409(请求形状的错在前面,照旧 422)
        shape = context_error_of(e)
        raise HTTPException(shape.status, detail={
            "code": shape.code, "message": shape.message,
            **shape.extra}) from None


def _preview_participant_overrides(principal: Principal,
                                   body: dict) -> list[dict] | None:
    """预览 body 里的 ``participantOverrides`` → 解析入口要的那一份
    (``[{key, service, identity}]``;None = 没带)。令牌面与 JWT 面同款
    (第五步 5-1,Q06):预览、预检、发起认同一份调整,「先预览再发起」
    两步看到的才是同一份;形状不对 422 ``participant_override_invalid``
    (手写 dict 入口,与 serviceBindings 同款 fail-fast,不留到解析里
    AttributeError)。"""
    raw = body.get("participantOverrides")
    if raw is None:
        return None
    if not isinstance(raw, list):
        raise HTTPException(422, detail={
            "code": "participant_override_invalid",
            "message": "participantOverrides 须是 [{key, service, identity}] 列表"})
    from pydantic import ValidationError

    out: list[dict] = []
    for i, o in enumerate(raw):
        try:
            m = ParticipantOverride.model_validate(o)
        except ValidationError as e:
            raise HTTPException(422, detail={
                "code": "participant_override_invalid",
                "message": f"participantOverrides[{i}] 形状不对: 须为 "
                           f"{{key, service, identity}}",
                "fields": sorted({x["loc"][-1] for x in e.errors()
                                  if x.get("loc")})}) from None
        out.append(m.model_dump())
    return out


async def _account_usernames(db: DbSession, auths: dict[str, dict]) -> dict[int, str]:
    """预览的条目装载行 → ``{账户 id: 账号}``。只取账号这一列:口令与账号
    扩展字段不出预览面(执行人看的是「实际用哪个账户」,不是凭证)。"""
    ids = sorted({a["bindingId"] for a in auths.values() if a.get("bindingId")})
    if not ids:
        return {}
    from sqlalchemy import select

    from ..models import AuthAccount
    rows = (await db.execute(
        select(AuthAccount.id, AuthAccount.username).where(
            AuthAccount.id.in_(ids)))).all()
    return {rid: name for rid, name in rows}


async def _preview_response(db: DbSession, *, user, scen, ctx,
                            raw: bool) -> dict:
    """预览响应:生效配置逐值(env / services / auths / carry,来源见
    run_prepare)+ 参与者面(缺口只展示不抛;真拒在派发
    participant_unmapped;每行带步骤、来源、原条目与实际账户 —— 第三步
    第三片,运行弹窗的参与者明细表据它画)+ raw 的 carrySkipped。标签混拼
    与凭证来源可用性在这里按预览面口径报。"""
    from ..services import participants as participants_svc
    from ..services import run_prepare
    from ..services.exec_config import carry_overrides_for, carry_removals_for
    from ..services.scenario_store import definition_from_payload
    bindings = ctx.bindings
    _exec_cfg = ctx.exec_cfg
    _slot_map = ctx.slot_map
    # §8.2:标签 = 有效身份(绑定 + 执行配置换用后)标签 > 项目 > 平台
    if ctx.env is None:
        from ..services.env_chain import env_mixed_message
        raise HTTPException(409, detail={
            "code": "env_mixed", "message": env_mixed_message(ctx.env_mixed),
            "identities": ctx.env_mixed}) from None
    env = ctx.env
    cred_project_id = ctx.cred_project_id
    if ctx.credential_source_invalid:
        raise HTTPException(409, detail={
            "code": "credential_source_invalid",
            "message": "项目凭证只能用于你所在普通项目的场景"})
    # §11.2 单选:选定配置的 carry 覆盖 = 「选定执行配置层」;项目 Carry
    # 资源层在 env/carry 链内正交参与,不再合并项目默认配置层(单选已含)
    _exec_carry = carry_overrides_for(_exec_cfg)
    _exec_removals = carry_removals_for(_exec_cfg)
    cfg = await run_prepare.resolve_effective_config(
        db, definition_from_payload(scen.payload or {}),
        bindings=bindings, user_id=user.id,
        project_id=scen.project_id, environment=env,
        cred_project_id=cred_project_id,
        slot_map=_slot_map or None, exec_carry_overrides=_exec_carry,
        exec_carry_removals=_exec_removals, skip_carry=raw)
    # 条目装载行带上账号(第三步第三片):预览面给执行人看「实际用的是哪个
    # 账户」—— 账号是其本人个人池或所在项目池的,与检索面同一个口径
    _names = await _account_usernames(db, cfg.auths)
    out = {
        "env": cfg.env,
        "services": cfg.services,
        "auths": {
            label: {**row, **({"username": _names[row["bindingId"]]}
                              if row.get("bindingId") in _names else {})}
            for label, row in cfg.auths.items()},
        "missingAuths": cfg.missing_auths,
        "carry": cfg.carry,
        "carryDefaults": cfg.carry_defaults,
        # Q04:生效配置是哪一行、由谁定(形状同预检结果)
        "execConfigId": (_exec_cfg.config_id if _exec_cfg is not None else None),
        "execConfigSource": ctx.exec_config_source,
    }
    # 参与者(映射来源第一步):步骤引用到的声明标签逐个列出 —— 解析到的
    # 条目,或 null(缺口只展示不抛;真拒在派发 participant_unmapped)。
    # 没有参与者的场景不带这个键(响应形状不变)。
    # 第三步第三片:每行另带 —— 哪几步用到(steps / hooks)、这一格的身份由
    # 谁定(source:exec_config = 生效执行配置行的映射 / request_override =
    # 本次请求的临时调整;缺口为 null)、调整前执行配置里的原条目
    # (originalIdentity,只有调整过的行带;null = 原来是缺口)、这一格实际
    # 取到的账户(account;取不到为 null —— 缺口或所选池里没有)。第四步
    # 第一片:孤立差异造成的缺口行另带 reason(override_orphaned;预检的
    # participantGaps 同款),没有这个原因的行不带这个键。
    _defn = definition_from_payload(scen.payload or {})
    _declared = participants_svc.resolve_labels(_defn)
    _locations = participants_svc.ref_locations(_defn)
    _originals = {row["label"]: row["originalIdentity"]
                  for row in ctx.participant_override_rows}
    _gap_reason = {g["label"]: g["reason"] for g in ctx.participant_gaps
                   if g.get("reason")}
    _refs = set(ctx.auth_aliases)
    _participants = []
    for label, (key, display, service) in sorted(_declared.items()):
        if label not in _refs:
            continue
        identity = ctx.participant_map.get(label)
        _auth = cfg.auths.get(label) or {}
        _row = {
            "key": key, "display": display, "service": service, "label": label,
            "identity": identity,
            "steps": list(_locations.get(label, {}).get("steps", [])),
            "hooks": list(_locations.get(label, {}).get("hooks", [])),
            "source": (None if identity is None else
                       "request_override" if label in _originals
                       else "exec_config"),
            "account": ({"id": _auth["bindingId"],
                         "username": _names.get(_auth["bindingId"]),
                         "envId": _auth["envId"],
                         "isDefault": _auth["isDefault"]}
                        if _auth.get("bindingId") in _names else None)}
        if label in _originals:
            _row["originalIdentity"] = _originals[label]
        if label in _gap_reason:
            _row["reason"] = _gap_reason[label]
        _participants.append(_row)
    if _participants:
        out["participants"] = _participants
    if raw:
        # carry 关闭要显式可辨:空对象不等于「未配置 carry」
        out["carrySkipped"] = True
    return out


@router.get("/participant-candidates")
async def participant_candidates(
    user: CurrentUser, db: DbSession,
    scenario_id: Annotated[str, Query(alias="scenarioId", min_length=3,
                                      max_length=128)],
    key: Annotated[str, Query(min_length=1, max_length=32)],
    service: Annotated[str, Query(min_length=1, max_length=128)],
    credential_source: Annotated[
        Literal["personal", "project"] | None,
        Query(alias="credentialSource")] = None,
    exec_config_id: Annotated[int | str | None,
                              Query(alias="execConfigId")] = None,
    exec_config_mode: Annotated[str | None,
                                Query(alias="execConfigMode")] = None,
    scheme_id: Annotated[str | None,
                         Query(alias="schemeId", min_length=1,
                               max_length=128)] = None,
) -> dict:
    """一个「参与者 × 服务」这一次能选哪些身份条目(第三步第三片,Q05;
    实现 ``participants.candidates``):运行弹窗「补齐」抽屉与画布「检查此步」
    取数。

    候选 = 同基础服务上的全部登记条目,每个按**这次执行的凭证池**取用一次
    (取得到带账户与登录口;取不到标 account_missing / account_ambiguous);
    ``poolAccounts`` = 这个系统下所选池里的全部账户(候选为空而它不为空 =
    「账户登记好了、还没有身份条目指向它」)。JWT 专属(令牌面没有这个交互
    面);读闸同生效预览(读不到 404,不泄露存在性)。``credentialSource=
    project`` 同执行:须是场景所属普通项目的成员,否则 409
    ``credential_source_invalid``。声明的「参与者 × 服务」不在场景里 404
    ``participant_not_declared``。不带口令、不带账号扩展字段。

    ``execConfigId`` / ``execConfigMode=project_default`` / ``schemeId``
    (改造计划 S09,2026-12-30;台账 §3.200):与生效预览同一组配置选择,
    按「请求显式 > 方案固定 > 项目默认」(``load_choice``,与执行、预览同源)
    取到这次生效的那一行,圈外的条目标 ``not_circled``、回包带 ``circled`` 与
    ``execConfigId`` / ``execConfigSource``。两个配置键互斥、取值不对 422
    ``exec_config_invalid``(与预览同码);方案不存在 404
    ``run_scheme_not_found``;配置行用不了(不存在 / 别人的个人配置 / 别的
    项目的项目配置)404 ``exec_config_not_found``、引用的组合用不了 409 ——
    与预览同码,不降级成「没有配置」(降级 = 悄悄放开圈定)。三个键都不带 =
    与此前逐字节相同(只多出三个取空值的键)。"""
    from ..services import exec_config as exec_config_svc
    from ..services import participants as participants_svc
    from ..services import scheme_store
    from ..services.execution_context import (
        CONTEXT_ERRORS,
        can_use_project_credentials,
        context_error_of,
        exec_source_of,
        scheme_pinned_exec_config,
    )
    from ..services.run_dispatcher import definition_from_payload
    from ._ownership import can_read_scenario_row

    scen = await scenario_store.get_row(db, scenario_id)
    if scen is None or not await can_read_scenario_row(db, user, scen):
        raise HTTPException(404, detail={"code": "scenario_not_found",
                                         "message": f"scenario not found: {scenario_id}"})
    cred_project_id = None
    if credential_source == "project":
        if await can_use_project_credentials(db, user.id, scen.project_id):
            cred_project_id = scen.project_id
        else:
            raise HTTPException(409, detail={
                "code": "credential_source_invalid",
                "message": "项目凭证只能用于你所在普通项目的场景"})
    # 配置选择:形状先拒(与 _preview_exec_choice 同码同一组规则)
    chosen_id: int | None = None
    if exec_config_id is not None:
        if isinstance(exec_config_id, bool) or not str(exec_config_id).isdigit():
            raise HTTPException(422, detail={
                "code": "exec_config_invalid",
                "message": "execConfigId 须是整数"})
        chosen_id = int(exec_config_id)
    if exec_config_mode is not None and exec_config_mode != "project_default":
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigMode 只能是 project_default"})
    if exec_config_mode is not None and chosen_id is not None:
        raise HTTPException(422, detail={
            "code": "exec_config_invalid",
            "message": "execConfigMode=project_default 与 execConfigId 不能同时提供"})
    scheme = None
    if scheme_id is not None and scheme_id != run_params.RAW_SCHEME_ID:
        try:
            scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
        except KeyError:
            raise HTTPException(404, detail={
                "code": "run_scheme_not_found",
                "message": f"run scheme {scheme_id} not found"}) from None
    pinned = (None if exec_config_mode == "project_default"
              else scheme_pinned_exec_config(scheme))
    exec_source = None
    if chosen_id is None and pinned is not None:
        chosen_id = pinned
        exec_source = "scheme"
    try:
        choice = await exec_config_svc.load_choice(
            db, user.id, scen.project_id, chosen_id)
    except CONTEXT_ERRORS as e:
        shape = context_error_of(e)
        assert shape is not None
        raise HTTPException(shape.status, detail={
            "code": shape.code, "message": shape.message, **shape.extra}) from None
    if choice is not None and exec_source is None:
        exec_source = exec_source_of(choice)
    try:
        return await participants_svc.candidates(
            db, definition=definition_from_payload(scen.payload or {}),
            key=key, service=service, user_id=user.id,
            cred_project_id=cred_project_id,
            circled=choice.circled if choice is not None else None,
            exec_config_id=choice.config_id if choice is not None else None,
            exec_source=exec_source)
    except KeyError:
        raise HTTPException(404, detail={
            "code": "participant_not_declared",
            "message": (f"参与者 {key} 在服务 {service} 上不是该场景声明的"
                        f"参与者")}) from None


@router.post("/preview")
async def preview_effective_config(
    principal: PrincipalIn, db: DbSession, body: dict,
) -> dict:
    """S5 生效预览:本次执行将生效的 地址/条目装载/carry(逐值带来源,
    不含明文凭证)。读闸同预检(can_read_scenario_row)。

    body:{scenarioId 必填, schemeId?/serviceBindings?/
    credentialSource?/execConfigId?(分层②)}
    —— 标签链同执行(§8.2):**有效调用身份标签 > 项目默认 > 平台
    默认**(显式链位不承载,ADR-0003 #21)。
    绑定形态同执行请求(服务键 → {alias};url/authAlias 422)。
    ``participantOverrides``(第三步第三片,Q05)= 请求级的临时调整
    ``[{key, service, identity}]``,与发起、预检同一个字段、同一次解析;
    令牌面同款(第五步 5-1,Q06),不合法 409 ``participant_override_invalid``。
    解析出的绑定类错误(别名不存在、换用目标被删 / 重指)409,与派发、
    预检同码同明细。
    执行配置:显式选定才携带绑定与 carry 覆盖(项目区仅显式,决策 9)。
    ``schemeId="raw"``:零方案裸配方(与执行同款),carry 关闭并带
    ``carrySkipped: true``。
    ``execConfigContract="v2"``(改造计划 S05):新版交互契约标记 —— 不显式
    选定时解析到的项目默认行按显式语义换用,与预检 / 取数 / 发起同一份解析;
    不带 = 旧规则;令牌面带了 422。"""
    scen = await _preview_scenario(db, principal, body)
    user = principal.user
    bindings_raw, has_request_bindings = _preview_request_bindings(body)
    sch, scheme_b, raw = await _preview_scheme(db, scen.scenario_id, body)
    req_exec, cred_src, exec_mode = _preview_exec_choice(principal, body)
    exec_contract = _preview_contract(principal, body)
    req_overrides = _preview_participant_overrides(principal, body)
    ctx = await _resolve_preview_context(
        db, principal=principal, user=user, scen=scen, sch=sch,
        bindings_raw=bindings_raw, has_request_bindings=has_request_bindings,
        scheme_b=scheme_b, req_exec=req_exec, exec_mode=exec_mode,
        cred_src=cred_src, req_overrides=req_overrides,
        exec_contract=exec_contract)
    return await _preview_response(db, user=user, scen=scen, ctx=ctx, raw=raw)




def _post_run_entry_gates(principal: Principal, body: RunRequest) -> None:
    """入站形状的先拒(callback 路径、令牌配方、目标二选一、params
    互斥)—— 都不依赖场景行,尽早失败。"""
    if body.callback_path is not None \
            and not at.valid_callback_path(body.callback_path):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "callback_path_invalid",
                "message": "callbackPath 必须是以 / 开头的路径段(不含协议与主机)",
            })
    # Q04:「跟随项目默认」与显式选配置互斥(预检、预览同码)
    if (body.exec_config_id is not None
            and body.exec_config_mode is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "exec_config_invalid",
                "message": "execConfigMode=project_default 与 execConfigId "
                           "不能同时提供",
            })
    if principal.is_token:
        # M1:先拒「携带配方」(不依赖场景/方案,尽早失败;graph 一并拒,
        # D20:令牌请求带 graph 一律 422)
        _reject_inbound_recipe(body)
    # 改造计划 S05(2026-12-29 用户裁决 ① ②):新版交互契约(v2)只配库场景
    # 的新鲜发起 —— 临时调用没有场景行 / 编排图逐单元各取各的输入,都说不出
    # 「这一次预检看的是哪一份」(与 participantOverrides 同一个先例:静默丢弃
    # 会制造「看似生效」的假象);带了标记就必带预检证据两样,缺哪样点哪样
    if body.exec_config_contract is not None:
        if body.steps is not None or body.graph is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "exec_config_invalid",
                    "message": "execConfigContract 只配库场景的发起"
                               "(临时调用 / 编排图不支持)",
                })
        missing = [label for attr, label in _PRECHECK_EVIDENCE_FIELDS
                   if getattr(body, attr) is None]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "precheck_evidence_missing",
                    "message": "按新版交互契约发起须带预检证据(重新预检取"
                               " expectedScenarioRevision 与 inputCredential): "
                               + "、".join(missing),
                    "missing": missing,
                })
    # 请求级的临时调整(第三步第三片):单场景路径在顶层解析它;临时调用
    # 没有场景声明的参与者;编排图的调整**逐单元**给(第五步 5-3,Q08:
    # graph.units / before / after 各自的 participantOverrides),顶层这一份
    # 说不出是哪个单元的 —— 两种情况都在这里拒(与 graph 显式携带执行配置
    # 409 exec_config_unsupported 同一个先例:静默丢弃会制造「看似生效」的假象)
    if body.participant_overrides:
        if body.steps is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "participant_overrides_unsupported",
                    "message": "临时调用(steps)没有场景声明的参与者,不接受"
                               "临时调整(participantOverrides)",
                })
        if body.graph is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "participant_overrides_unsupported",
                    "message": "编排(graph)的临时调整按单元给(graph 的 units / "
                               "before / after 里每个单元各自的 participantOverrides),"
                               "顶层带的 participantOverrides 说不出是哪个单元的,不接受",
                })
    # P3 临时调用:scenarioId 与 steps 二选一
    if (body.scenario_id is None) == (body.steps is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "run_target_ambiguous",
                "message": "scenarioId 与 steps 必须且只能提供一个",
            })
    # ── 入站 params 互斥族(设计 2026-11-13 §2.4)──────────────────
    # params 只配场景执行(scenarioId);steps(graph 同理)是另一条
    # 目标链。空 dict 等价缺省(不入校验)。
    if body.params:
        if body.steps is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "run_target_ambiguous",
                    "message": "steps 与 params 互斥;params 需搭配 scenarioId",
                })
        if body.graph is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "param_graph_conflict",
                    "message": "graph 编排与 params 互斥;params 只配单元场景执行",
                })


async def _gate_graph_units(db: DbSession, user, graph) -> None:
    """graph 链 unit 授权(§8.2):请求侧逐个过属主闸。rerun 不重放 graph,
    此处即唯一入口(令牌路径已被 M1 拒)。参与者在派发段逐单元的生效执行
    上下文里解析(graph_dispatch.resolve_unit_contexts,与库场景同一条链;
    第三步开场,台账 §3.138)—— 这里只管授权,排在属主闸之后,不向无权者
    透露场景内容。"""
    seen_unit_ids: set[str] = set()
    for unit in [
        *graph.units,
        *graph.before,
        *graph.after,
    ]:
        if unit.scenario_id in seen_unit_ids:
            continue
        seen_unit_ids.add(unit.scenario_id)
        unit_scen = await scenario_store.get_row(
            db, unit.scenario_id)
        if unit_scen is None:
            raise run_dispatcher.NotFound(
                "scenario_not_found",
                f"scenario not found: {unit.scenario_id}",
            )
        await _require_can_run(db, user, unit_scen,
                               what=f"graph unit: {unit.scenario_id}")


async def _gate_token_scope(db: DbSession, principal: Principal, user,
                            scen, body: RunRequest, tok_scheme,
) -> tuple[dict | None, object]:
    """⑤ 令牌范围:别名集 ⊆ 范围别名 ∧ 凭证集 ⊆ 范围凭证
    (场景执行面:方案绑定 + 场景定义;§3.2)。凭证集按换算表折成最终
    身份再比(旧换用 ∪ 参与者映射)。返回 (范围比对用过的换算表,
    范围集合)—— 换算表钉给派发(第七份评审 P1-03)。"""
    from ..services.scenario_store import definition_from_payload
    extra_nodes = _injection_nodes(scen, body)
    definition = definition_from_payload(scen.payload)
    checked_slot_map = await _token_slot_map(
        db, user.id, scen, body, principal, scheme=tok_scheme)
    used = await at.used_sets_for_definition(
        db, definition,
        {k: b.model_dump()
         for k, b in (body.service_bindings or {}).items()},
        project_id=scen.project_id,
        extra_scan_nodes=extra_nodes,
        lookup=checked_slot_map)
    missing = await at.check_scope(
        db, principal.token, user.id, used)
    if missing:
        from ..services import audit as _audit
        await _audit.record_inbound(
            db, principal, "inbound.denied",
            detail=_scope_missing_detail(
                missing, fn="scenario",
                scenario_id=scen.scenario_id,
                scheme_id=body.scheme_id))
        raise _deny_token_scope(missing)
    return checked_slot_map, used


async def _record_token_inbound_run(db: DbSession, principal: Principal,
                                    scen, resp, body: RunRequest,
                                    used, trace) -> None:
    """§7.2 inbound.run:资源列 = access_token/令牌 id(最近调用面);
    detail 带范围与目标摘要 + outOfScope 标记面。"""
    from ..services import audit as audit_svc
    await audit_svc.record_inbound(db, principal, "inbound.run", detail={
        "fn": "scenario", "scenario_id": scen.scenario_id,
        "scenario_name": scen.name,
        "execution": resp.execution_id, "run_id": resp.run_id,
        "client_ref": body.client_ref,
        "scheme_id": body.scheme_id,
        "scope_aliases": used.aliases if used else [],
        "scope_auths": used.auths if used else [],
        # §7.2 resolvedServices 摘要(与 config_json §7.1 同源)
        "resolvedServices": trace["resolvedServices"],
        "outOfScope": used.out_of_scope if used else {},
    })


@router.post("", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
async def post_run(
    principal: PrincipalIn,
    db: DbSession,
    body: RunRequest,
) -> RunResponse:
    user = principal.user
    _post_run_entry_gates(principal, body)
    if body.steps is not None:
        return await _post_adhoc_run(principal, db, body)
    # Access check (mirrors V1 executions create / composer ownership):
    # dispatching a run has real side effects (subprocesses hitting the
    # bound services), so it must not be open to every member —
    # only the scenario's owner (or an admin) may run it.
    try:
        scen = await scenario_store.get_row(db, body.scenario_id)
        if scen is None:
            raise run_dispatcher.NotFound(
                "scenario_not_found", f"scenario not found: {body.scenario_id}"
            )
        used: at.ScopeSets | None = None
        if at.zone_locked_out(principal, scen.project_id):
            # M2b Q2 区锁:项目令牌只能跑本项目场景(404 不泄露存在性)
            raise run_dispatcher.NotFound(
                "scenario_not_found", f"scenario not found: {body.scenario_id}")
        # 改造计划 S15:新版交互契约的入口闸 —— 本项目没开放(或已关闭)403,
        # 先于证据核对(入口都关了先说入口;证据那两道 422 留给开着的入口)。
        # 解析器里还有同一道(四个请求面共用),这里只是把它提到前面
        if body.exec_config_contract is not None:
            require_entry(ENTRY_CONTRACT_V2, scen.project_id)
        if principal.project_id is not None:
            # 项目令牌恒用项目凭证(M3;请求体 credentialSource 已被 M1
            # 配方禁令拒绝 → 这里是服务端唯一写点)
            body.credential_source = "project"
        # ── params 配方互斥(设计 §2.4;请求侧组合)─────────────────
        # 令牌侧携带 dataSets/injectionEntryIds 已被 M1 拒;方案配方带入
        # 的数据集与 params 共存(虚行路径不消费 —— 评审 ①「砍掉比缝合
        # 便宜」)。raw + dataSets 即使无 params 也拒(裸配方无数据集语义)。
        if body.params and (
                body.data_set_ids or body.data_set_selection
                or body.injection_entry_ids):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "run_source_conflict",
                    "message": ("params 与 dataSetIds/dataSetSelection/"
                                "injectionEntryIds 互斥(虚行路径不消费"
                                "数据集行与注入条目)"),
                })
        if (body.scheme_id == run_params.RAW_SCHEME_ID
                and (body.data_set_ids or body.data_set_selection)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "run_source_conflict",
                    "message": 'schemeId:"raw" 是裸配方,无数据集语义',
                })
        _tok_scheme = None
        if principal.is_token:
            # M1:配方一律取服务端方案(方案由场景属主维护,可信来源)。
            # 记下应用的方案行:令牌范围的换算表要按派发段同一组输入解析
            _tok_scheme = await _apply_scheme_recipe(db, scen, body)
        elif body.scheme_id and body.scheme_id != run_params.RAW_SCHEME_ID:
            # JWT 面与令牌面同闸:显式给出的方案必须属于本场景。派发段
            # resolve_for_run 的回落服务重跑 / 集成链与「模板上存了已删
            # 方案 id」的存量场景;页面用缓存的方案清单发起,方案已被删除
            # 时静默落到默认方案会跑错配方。
            try:
                await scheme_store.get_row(
                    db, scen.scenario_id, body.scheme_id)
            except KeyError:
                raise _scheme_not_owned(body.scheme_id) from None
        # ④ 个人模式(JWT 或个人令牌):资格见 _require_can_run(属主 ∨ admin ∨
        # 引用,§7.6;public 不开执行 —— 公共资源跑需先 fork,不变量 7)
        await _require_can_run(db, user, scen, what="this scenario")
        if body.graph is not None:
            await _gate_graph_units(db, user, body.graph)
        _checked_slot_map: dict | None = None
        if principal.is_token:
            _checked_slot_map, used = await _gate_token_scope(
                db, principal, user, scen, body, _tok_scheme)
        # ── 入站参数五道闸(设计 2026-11-13 §2.3)────────────────────
        # 契约自场景行(scen.payload):raw 与真实方案两态同源(闸 5)。
        # 令牌/JWT 都过;顺序在 M1/互斥/归属/范围之后,派发之前。
        try:
            run_params.validate_inbound_params(scen.payload, body.params)
        except run_params.ParamsError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": e.code,
                    "message": e.message,
                    **({"fields": e.fields} if e.fields else {}),
                }) from None
        # ⑥ 追溯计算(§7.1):resolvedServices / builtinAuths / outOfScope
        # —— JWT 执行同样写前两者;令牌另带 token 快照
        trace = await _build_trace(db, scen, body, principal, used)
        # 改造计划 S05(用户裁决 ② 无状态签名令牌):v2 发起带回的预检凭据先核
        # 签名与主体(用户 + 场景)—— 不对 422 precheck_input_invalid,与「输入
        # 变了」(派发段逐项复核 409 precheck_input_changed)分开;核过的载荷交
        # 给派发段比
        _precheck_claims = None
        if body.exec_config_contract is not None:
            from ..services import precheck_input
            try:
                _precheck_claims = precheck_input.verify(
                    body.input_credential, user_id=user.id,
                    scenario_id=scen.scenario_id)
                # 批次由多条独立请求组成，逐条按签发入口复核，不能依赖页面缓存。
                if _precheck_claims["schemeBatch"]:
                    require_entry(ENTRY_SCHEME_BATCH, scen.project_id)
            except precheck_input.InputCredentialInvalid as e:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "precheck_input_invalid",
                            "message": f"预检凭据无效,请重新预检: {e}"}) from None
        resp = await run_dispatcher.dispatch_run(
            db,
            user_id=user.id,
            req=body,
            preloaded_scenario=scen,  # 已为归属检查加载,不再二次查询
            token=principal.token if principal.is_token else None,
            trace=trace,
            # 范围比对用过的那份换算表钉给派发(第七次评审 P1-03)
            checked_slot_map=_checked_slot_map,
            precheck_input_claims=_precheck_claims,
        )
    except run_dispatcher.NotFound as e:
        raise HTTPException(status_code=404, detail={"code": e.code, "message": e.message})
    except run_dispatcher.Conflict as e:
        raise HTTPException(status_code=409, detail={"code": e.code, "message": e.message, **e.extra})
    if principal.is_token:
        await _record_token_inbound_run(db, principal, scen, resp, body, used, trace)
    await _record_inbound_activity(db, principal, resp, body=body,
                                   scen=scen)
    return resp




def _injection_nodes(scen, body: RunRequest) -> list | None:
    """§3.2 注入条目物化:选中注入条目的值面并入凭证扫描源。"""
    ids = set(body.injection_entry_ids or [])
    if not ids:
        return None
    registry = (scen.payload or {}).get("assertion_registry") or {}
    entries = registry.get("entries") or []
    return [e for e in entries
            if isinstance(e, dict) and e.get("id") in ids]


async def _resolved_services(db, scen) -> dict:
    """§7.1 ``resolvedServices``:每个被引用服务的 {url, source, alias?}
    (地址链解析只读版,与物化同一裁决;③ 按执行同链的环境)。计算只在
    ``execution_context`` 一处(Runner 拆分第一步 S2):这里按**声明身份**
    推环境 —— graph 没有执行上下文,派发段不覆写,这一份就是顶层追溯。

    只有 graph 请求走到这里(:func:`_build_trace`)。此前库场景新鲜发起
    也算一遍,但那份必然被派发段按生效环境覆写(有上下文就覆写;声明身份
    与换用后的环境不一致时必须覆写,第九份评审 P2-01)—— 从不被采用,
    多一次环境解析与地址查询。请求的顶层 ``serviceBindings`` 不取:
    此前传进来也不生效(值是 pydantic 模型,``effective_alias`` 只认
    dict),graph 执行用的是 ``graph.serviceBindings`` ∪ 单元绑定,与这里
    的声明身份本就同口径。"""
    from ..services import execution_context
    from ..services.scenario_store import definition_from_payload

    if scen is None:
        return {}
    return await execution_context.resolve_service_addresses_by_declared(
        db, definition=definition_from_payload(scen.payload),
        project_id=scen.project_id)


async def _build_trace(
    db, scen, body: RunRequest, principal: Principal,
    used: at.ScopeSets | None,
) -> dict:
    """§7.1 执行 config_json 追溯块;dispatch 原样并入 config_json。"""
    trace: dict = {
        # resolvedServices:只有 graph(没有执行上下文)在这里预计算;
        # 库场景留空表,由派发段按生效环境生成(库场景经 /api/runs 必有
        # 上下文 → 必覆写;重跑回放没有追溯块,键缺席,与此前相同)
        "resolvedServices": (await _resolved_services(db, scen)
                             if body.graph is not None else {}),
        "builtinAuths": _builtin_auths(scen) if scen is not None else [],
    }
    if principal.is_token:
        trace["token"] = {"id": principal.token.id,
                          "name": principal.token.name,
                          "kind": principal.token.kind}
        if principal.project_id is not None:
            trace["token"]["projectId"] = principal.project_id
        trace["outOfScope"] = (used.out_of_scope if used
                               else {"targets": [], "builtinAuths": [],
                                     "strategyEntries": []})
    return trace
