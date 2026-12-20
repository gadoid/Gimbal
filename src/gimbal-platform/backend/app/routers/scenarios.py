"""Scenario endpoints (V3 composer).

Path layout (per docs/PLATFORM-SCENARIO-COMPOSER-API.md §4.1–4.7):

* ``POST /api/scenarios/preview-plate``  — Plate ``/convert`` preview
* ``POST /api/scenarios``                 — create
* ``GET  /api/scenarios?q&system&module&priority&…`` — list(Page 信封,M1)
* ``POST /api/scenarios/{id}/star``       — toggle star
* ``GET  /api/scenarios/{id}``            — detail
* ``PUT  /api/scenarios/{id}``            — replace
* ``DELETE /api/scenarios/{id}``          — cascade

**Order matters** (FastAPI matches top-to-bottom).  Static suffixes
(``preview-plate`` / ``/{id}/star``) must precede the catch-all
``/{scenario_id}`` routes, or the ``:path`` converter would capture
their suffix and the static handler would never fire.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi import Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ._error_mapping import key_error_404, not_found_404, value_error_http
from ..models.composer_scenario import ComposerScenario
from ..schemas.scenario_composer import (
    ExportOverlay,
    PreviewPlateError,
    PreviewPlateIn,
    PreviewPlateResponse,
    Scenario,
    ScenarioDraft,
    ScenarioListOut,
    ScenarioOptionsItem,
    ScenarioOptionsOut,
    StarIn,
)
from ..services import plate_client, run_dispatcher, scheme_store, scenario_store
from ..services import run_prepare
from ..services.run_materialize import materialize_run_copy


router = APIRouter(prefix="/scenarios", tags=["scenarios"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


# ── helpers ────────────────────────────────────────────────────────
async def _load_row(
    db: AsyncSession, scenario_id: str
) -> ComposerScenario:
    row = await scenario_store.get_row(db, scenario_id)
    if row is None:
        raise not_found_404("scenario", scenario_id)
    return row


async def _require_owner(
    db, user: CurrentUser, row: ComposerScenario, *, verb: str = "write",
) -> None:
    """写闸(表 B scenario.{write,delete},S1.2 区感知):读判先行
    (不可见 → 404 不泄露存在性);可读但无写权 → 403。write = owner(私有区)
    ∨ contributor(项目可写角色);delete 另含 maintainer(公共副本)与
    public_admin。公共副本不就地改,维护者改原件后重新发布。"""
    # owner_id (int user.id) is the single ownership authority
    # (canonical rule in _ownership;表 B write/delete = 属主单判,W3 起
    # admin 无旁路 —— 私有区归属主)。读判含 ref:被引用者可读 ⇒ 403
    # 而非 404(不与可读性自相矛盾);完全不可见才 404(不泄露存在性)。
    from ._ownership import can_read_scenario_row

    if not await can_read_scenario_row(db, user, row):
        raise HTTPException(
            status_code=404,
            detail=f"scenario_not_found: {row.scenario_id}")
    from ._ownership import can

    if not await can(db, user, "scenario", verb, row):
        raise HTTPException(
            403,
            detail="not_owner: only the scenario's owner (or a project "
                   "writer; for deleting a public copy, its maintainer) "
                   "can do this",
        )


async def _require_visibility_actor(
    db, user: CurrentUser, row: ComposerScenario, *, verb: str,
) -> None:
    """发布/下架闸(表 B scenario.{publish,unpublish},authz W3):
    私有区 owner / 公共项目维护者(maintainer)可发布与下架;Admin+
    仅对公共项目对象有下架权(public_admin,R6 —— admin 对他人对象
    没有发布权)。完全不可见(含 ref 不达)
    → 404(不泄露存在性);可读但无权 → 403。"""
    from ._ownership import can, can_read_scenario_row

    if not await can_read_scenario_row(db, user, row):
        raise HTTPException(
            status_code=404,
            detail=f"scenario_not_found: {row.scenario_id}")
    # S1.1:谓词含项目维度(padmin / maintainer),走 async can
    if not await can(db, user, "scenario", verb, row):
        raise HTTPException(
            status_code=403,
            detail="not_owner: only the owner (or an operator, for "
                   "already-public scenarios) can change visibility",
        )


async def _require_reader_async(
    db, user: CurrentUser, row: ComposerScenario
) -> None:
    """读闸(完整判定 §7.6,表 B scenario.read):public ∨ 属主 ∨ 引用。"""
    from ._ownership import can_read_scenario_row
    if not await can_read_scenario_row(db, user, row):
        raise HTTPException(
            status_code=404, detail=f"scenario_not_found: {row.scenario_id}"
        )


def _draft_to_full_scenario_dict(
    draft: ScenarioDraft, owner: str
) -> dict:
    """Build a plate-boundary Scenario dict from the platform container.

    definition is already plate-shaped (it's the authoritative structure);
    M2 步骤 4(Q18)起定义即纯 M2 —— 不再补 plate 默认值,且与存储同规
    剥离平台元数据(meta.scenarioId/updateTime/owner 只在行的列上),
    保证导出产物与执行 case 同形(overlay 黄金等价)。
    orchestration 是平台侧投影,绝不外发。
    """
    from ..services.scenario_store import _strip_platform_meta
    definition = dict(draft.definition)
    meta = definition.get("meta")
    if isinstance(meta, dict):
        definition["meta"] = _strip_platform_meta(meta)
    return definition


async def _materialized_executable(
    db: AsyncSession,
    *,
    definition: dict,
    ui: dict | None,
    owner_id: int,
    overlay: ExportOverlay | None = None,
    scenario_owner_id: int | None = None,
    scenario_id: str | None = None,
    project_id: int | None = None,
) -> dict:
    """plate /convert + 执行同源物化 —— preview-plate 与 /export 共用(W1)。

    §8.2:地址 ③ 层按标签链(有效身份标签 > 场景项目默认 > 平台默认;
    草稿无 ``scenario_id`` 时无项目档)。
    r3二.3:``project_id`` 非空 = 项目/公共区场景 —— 原 5 区规则与
    执行链同口径(内置凭证当空、``config.services`` 直连地址不生效,
    属主本人也一样;私有区属主导出仍带本人明文,Q3 口径)。

    输入任意来源的 definition(草稿或落库行;平台 meta 剥离幂等),输出
    gimbal 可执行形态:overlay=None(默认导出)时凭证/服务绑定零注入,
    carry 无条件物化(spec §4.3);overlay 携带 serviceBindings 时按 spec
    §8 注入凭证。plate 拒收/不可达原样上抛,由调用方映射 422/502。

    装载准备统一走 run_prepare.prepare_exec(N1 归一 + 评审 §3.1A):
    凭证清单/解析(仅 overlay;AuthResolveError → 422)、别名地址、
    carry、内置 users 基座与执行链同一实现;resolve_mode="none" ——
    导出按定义原样 convert(不做修订解析),payload 以容器形状包裹
    definition(definition_from_payload 解包)。
    """
    from ..services.scenario_store import _strip_platform_meta as _spm

    clean = dict(definition)
    _meta = clean.get("meta")
    if isinstance(_meta, dict):
        clean["meta"] = _spm(_meta)
    data = await plate_client.convert(clean)
    converted = (data or {}).get("converted") or {}
    # Optional export overlay (spec §8): convert 之后、返回之前物化
    # (POST-convert 位点,明文绑定/凭证不过 plate)。物化语义与
    # run 执行链(run_dispatcher._fanout)同源 — 黄金等价:同场景同
    # overlay 下产物 ≡ 基线单行 case.json,逐字段相等。
    if overlay is not None:
        # 注入清单与 dispatch 同构(spec §7.3 矩阵:导出侧 = 执行侧):
        # exec_auth_aliases 唯一实现(模板扫描 ∪ 步骤服务条目)在
        # prepare_exec 内消费绑定(S6:绑定 = 服务键 → 别名)。
        service_bindings = {k: b.model_dump(by_alias=True)
                            for k, b in overlay.service_bindings.items()}
        from ..services.service_aliases import (BindingAliasInvalid,
                                                validate_binding_aliases)
        try:
            await validate_binding_aliases(db, service_bindings)
        except BindingAliasInvalid as e:
            raise HTTPException(status_code=422, detail={
                "code": e.code, "message": e.message,
                "service": e.service, "alias": e.alias})
    else:
        # 默认导出(无 overlay):凭证/服务绑定零注入 — overlay 是它们
        # 的唯一开关(with_auth=False 跳过清单+解析);carry 见下方
        # (prepare_exec 内无条件构建)。
        service_bindings = {}
    # §8.2(ADR-0003 #21):显式 environmentId 不承载 —— 导出
    # 地址按 有效身份标签 > 项目默认 > 平台默认 解析
    from ..services.env_chain import EnvMixed, resolve_execution_tag
    from ..services.scenario_store import definition_from_payload as _dfp
    from ..services.service_aliases import exec_auth_aliases_of_definition
    _scen_row = (await scenario_store.get_row(db, scenario_id)
                 if scenario_id else None)
    try:
        _env = await resolve_execution_tag(
            db,
            identity_names=await exec_auth_aliases_of_definition(
                db, _dfp({"definition": clean}), service_bindings),
            project_id=_scen_row.project_id if _scen_row is not None else None)
    except EnvMixed as e:
        raise HTTPException(
            status_code=409,
            detail={"code": "env_mixed", "message": str(e),
                    "identities": e.entries})
    try:
        prep = await run_prepare.prepare_exec(
            run_dispatcher.session_factory, {"definition": clean},
            owner_id=owner_id, bindings=service_bindings,
            ui_field_states=(ui or {}).get("fieldStates") or {},
            resolve_mode="none", with_auth=overlay is not None,
            # authz W6 主规则:落库行的导出走 owner_id(执行人)≠ 属主
            # ⇒ 内置 users 当空(fail-closed:None 同样当空);preview-plate
            # 的草稿由本人即席提供,调用方显式传 scenario_owner_id=本人
            scenario_owner_id=scenario_owner_id, environment=_env,
            # r3二.3:区规则(原 5)—— 与执行链同口径
            project_id=project_id)
    except run_prepare.AuthResolveError as e:
        # 凭证路径 fail-fast(dispatch 整单失败同语义;导出无执行
        # 副作用,直接拒答 422 而非 500)。
        raise HTTPException(
            status_code=422,
            detail={"code": "auth_resolve_failed", "message": str(e)},
        )
    return materialize_run_copy(
        converted,
        resolved_auths=prep.resolved_auths,
        # users 唯一来源 = 属主规则裁定后的内置凭证(属主导出照旧带
        # 明文 —— 10-14 口径;非属主为空)+ overlay 解析的凭证
        built_in_users=prep.built_in_users,
        carry_context=prep.carry_ctx,
        alias_base_urls=prep.alias_base_urls,
    )


# ── 1) POST /preview-plate (static — must precede /{scenario_id}) ──
@router.post(
    "/preview-plate", response_model=PreviewPlateResponse
)
async def preview_plate(
    user: CurrentUser, db: DbSession, body: PreviewPlateIn
) -> PreviewPlateResponse:
    """Forward the draft to Plate's ``/convert`` and return the verdict.

    Does NOT persist anything — the draft is treated as ephemeral so the
    user can preview before saving.  The converted payload (Plate
    /convert 的归一化结果) 也一并返回,前端导出按钮直接用它作为
    "GIMBAL 可执行" 的场景 JSON/YAML。
    """
    scenario_dict = _draft_to_full_scenario_dict(
        body, owner=user.display_name or user.username
    )
    try:
        converted = await _materialized_executable(
            db, definition=scenario_dict, ui=body.ui,
            owner_id=user.id, overlay=body.overlay,
            scenario_owner_id=user.id,   # 草稿:执行人即作者
            # S2.1:草稿若对应已存场景,项目默认环境按该行取
            scenario_id=(scenario_dict.get("meta") or {}).get("scenarioId"))
    except plate_client.PlateInvalidResponseError as e:
        # 200-ok 坏信封(convert 回包缺 converted)= plate 侧契约违约,
        # 专码与 endpoint_catalog 的 plate_invalid_envelope 对齐(J-1)。
        raise HTTPException(
            status_code=502,
            detail={"code": "plate_invalid_response", "message": e.message},
        )
    except plate_client.PlateUnavailableError as e:
        raise HTTPException(
            status_code=502,
            detail={"code": "plate_unavailable", "message": e.message},
        )
    except plate_client.PlateRejectedError as e:
        # The upstream 4xx is a verdict on the *client's draft*, not a
        # gateway failure — surface it as 422 (input rejected) instead of
        # 502 so operators don't chase a phantom Plate outage.
        raise HTTPException(
            status_code=422,
            detail={
                "code": "plate_rejected",
                "message": e.message,
                "errors": list(e.errors or []),
            },
        )
    # ``errors[]`` inside ``converted`` = 字段级问题,原样透传;
    # ``converted`` 即 "gimbal-executable" 结构(W1 起与 /export 同源,
    # 组装收敛在 _materialized_executable)。
    inner_errors = converted.get("errors") or []
    return PreviewPlateResponse(
        ok=True,
        errors=[PreviewPlateError(**e) for e in inner_errors if isinstance(e, dict)],
        converted=converted if isinstance(converted, dict) else None,
    )


# ── 2) POST / (create) ─────────────────────────────────────────────
async def _draft_base_overrides(db: AsyncSession, drafts) -> dict:
    """手配草稿名 → 落池后条目的 base(auth_drafts.base_overrides 单源;
    闸 extra_bases 叠层用 —— 与 materialize 同款 system→代表服务派生)。"""
    from ..services.auth_drafts import base_overrides
    return await base_overrides(db, list(drafts or []))


async def _registry_gates(
    db: AsyncSession, definition: dict, response: Response,
    *, extra_known: "set[str] | None" = None,
    extra_bases: "dict[str, str] | None" = None,
) -> None:
    """决策 1「引用即登记」保存闸(identity-registry §2)+
    声明侧同 base 闸(声明面收口)+ 服务引用注册化闸
    (架构终态 2026-11-21)—— 判定单源:三态解析与
    判定分支在 ``service_aliases.registry_gate_outcome``(导入面共用,
    此前 import 侧重实现且未知取值静默放行);本函数只做**载体映射**:

    * identity:enforce 422 ``identity_not_registered`` /
      ``identity_base_mismatch``;audit ``X-Identity-Warnings`` /
      ``X-Identity-Base-Warnings`` 头(前端黄条随阶段 2 选取器接入)。
    * service:enforce 422 ``service_not_registered`` /
      ``service_url_declared``(按根本性先报);audit
      ``X-Service-Warnings`` 头(unregistered / declaredUrls 两组)。

    ``extra_bases`` = 手配草稿名→base 叠层(auth_drafts.base_overrides,
    同落池派生):闸在 materialize 之前跑,草稿名未入库、不叠层会整体
    漏裁同 base 比对(评审 P2-2:同主档 ≠ 同步骤服务,首次保存就要拦)。
    挂路由层而非 store:copy/share 等复制路径不走本闸 —— enforce 前提
    下库内已清账,直写与副本漏网由执行闸白名单(§4 两闸关系)兜底,
    口径闭环。"""
    import json

    from ..services.service_aliases import registry_gate_outcome

    out = await registry_gate_outcome(
        db, definition, extra_known=extra_known, extra_bases=extra_bases)
    # ── identity 载体 ─────────────────────────────────────────────
    if out.unregistered:
        if out.identity_mode == "enforce":
            raise HTTPException(status_code=422, detail={
                "code": "identity_not_registered",
                "message": "引用的身份条目未登记:"
                           + "、".join(out.unregistered)
                           + " —— 去服务注册页登记,或改绑已有条目",
                "identities": out.unregistered})
        response.headers["X-Identity-Warnings"] = json.dumps(
            {"code": "identity_not_registered",
             "identities": out.unregistered},
            ensure_ascii=False)
        logger.warning(
            "registry gate(audit) identity_not_registered: %s",
            out.unregistered)
    if out.base_violations:
        if out.identity_mode == "enforce":
            raise HTTPException(status_code=422, detail={
                "code": "identity_base_mismatch",
                "message": "身份条目与所在步骤服务不同源:" + "、".join(
                    f"{r['identity']}({r['identityBase']})"
                    f"@步骤{r['index'] + 1}"
                    f"[{r['service']}/{r['serviceBase']}]"
                    for r in out.base_violations)
                           + " —— 改绑同源条目,或去服务注册页核对条目归属",
                "refs": out.base_violations})
        response.headers["X-Identity-Base-Warnings"] = json.dumps(
            {"code": "identity_base_mismatch", "refs": out.base_violations},
            ensure_ascii=False)
        logger.warning(
            "registry gate(audit) identity_base_mismatch: %s",
            out.base_violations)
    # ── service 载体 ──────────────────────────────────────────────
    if out.service_mode not in ("audit", "enforce"):
        return
    unreg, with_url = out.service_unregistered, out.service_authored_urls
    if not unreg and not with_url:
        return
    if out.service_mode == "enforce":
        if unreg:
            raise HTTPException(status_code=422, detail={
                "code": "service_not_registered",
                "message": "服务键未注册:" + "、".join(unreg)
                           + " —— 去服务注册页登记(或同步目录到主档)"
                             "后引用;地址由部署表按环境给出",
                "keys": unreg})
        raise HTTPException(status_code=422, detail={
            "code": "service_url_declared",
            "message": "场景不再接受内嵌服务地址:" + "、".join(with_url)
                       + " —— 地址请配置到「服务注册」的部署表"
                         "(按环境),场景只存服务引用",
            "keys": with_url})
    response.headers["X-Service-Warnings"] = json.dumps(
        {"unregistered": unreg, "declaredUrls": with_url},
        ensure_ascii=False)
    logger.warning(
        "service gate(audit) unregistered=%s declaredUrls=%s",
        unreg, with_url)


async def _service_scope_gate(db: DbSession, definition: dict) -> None:
    """范围形状/环境严格校验(与注册化闸开关无关 —— 形状错误恒拒)。

    保存/导入都必须在写库前跑:旧 ``string[]`` 形态由一次性迁移脚本
    转换,新写面只接受 ``{service, envId}`` 对象(envId 必填 —— 服务级
    引用已退役)。
    """
    from ..services.service_scope import validate_service_scope
    try:
        await validate_service_scope(db, definition)
    except ValueError as e:
        raise value_error_http(e, {
            "invalid_service_scope": 422,
            "service_scope_env_not_found": 422,
        }) from None


@router.post("", response_model=Scenario, status_code=status.HTTP_201_CREATED)
async def create_scenario(
    user: CurrentUser, db: DbSession, body: ScenarioDraft,
    response: Response, request: Request,
) -> Scenario:
    """新建场景(缺省归属面):落创建者的**默认私有空间**(契约规则,
    非猜测 —— §4 每用户恰一个)。项目内新建走项目路径
    ``POST /projects/{id}/scenarios``(切片 12:旧 ``?projectId=``
    查询参数退役,再带 422 指路 —— 不静默忽略)。"""
    _reject_retired_project_param(request)
    return await _create_scenario_core(user=user, db=db, body=body,
                                       response=response)


def _reject_retired_project_param(request: Request) -> None:
    """切片 12:全局面 ``?projectId=`` 退役 —— 带参一律 422 指路项目
    路径(FastAPI 对未声明查询参数默认静默忽略;缺省归属面静默忽略
    会把「项目内新建」悄悄落进私有空间,D6 不留这种并行期陷阱)。"""
    if request.query_params.get("projectId") is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "project_path_required",
                    "message": "项目镜头/项目内创建走项目路径 "
                               "/projects/{id}/...(projectId 查询参数"
                               "已退役)"})


async def _create_scenario_core(
    user: CurrentUser, db: DbSession, body: ScenarioDraft,
    response: Response, project_id: int | None = None,
) -> Scenario:
    """创建核心(全局缺省归属面 + 项目薄路由共用同一实现;
    ``project_id`` = 路径项目,由项目路由显式传入)。"""
    owner = user.display_name or user.username
    from ..services.project_access import resolve_content_target
    from ..services.zone import ProjectCreateDenied
    try:
        target = await resolve_content_target(db, user.id, project_id)
    except ProjectCreateDenied as e:
        raise HTTPException(status_code=e.status, detail={
            "code": e.code, "message": e.message}) from None
    project_id = target.id
    # 决策 1 引用即登记(阶段 0):定义侧身份存在性闸(audit 头 /
    # enforce 422;项目门之后、store 之前 —— 不动事务,纯读)。
    # extra_bases = 手配草稿叠层(P2-2:首存即裁同 base,不漏时序缝)。
    # 服务引用注册化(架构终态)同批:判定单源 + 载体映射(_registry_gates)。
    await _service_scope_gate(db, body.definition)
    await _registry_gates(
        db, body.definition, response,
        extra_known={d.name for d in (body.auth_drafts or [])},
        extra_bases=await _draft_base_overrides(db, body.auth_drafts))
    # 手配落池(§3.3 阶段 2)触发的暂停实例复活:保存成功后 best-effort
    # (与 /auths create 的 _revive 同款;失败不回滚业务)。
    _made_auths = bool(body.auth_drafts)
    try:
        out = await scenario_store.create(
            db, body, owner=owner, owner_id=user.id, project_id=project_id,
            viewer=user)
    except ValueError as e:
        # Pydantic validation errors already translated to 422 by FastAPI.
        raise value_error_http(e, {
            "scenario_id_exists": 409,
            # 断言注册表写侧形状闸(I-01):非对象 entries 直写 → 422
            "assertion_registry_invalid": 422,
            # ⑥:store 级版本声明闸的两种裁定 → 422(输入被拒)
            "meta_plate_missing_system": 422,
            "meta_plate_invalid_ref": 422,
            # 凭证治理 §3.5:明文快照直写 → 422
            "plaintext_users_rejected": 422,
            # 手配落池(§3.3 阶段 2,auth_drafts.materialize 单源):
            # 环境/系统/重名 422,同名条目/账户冲突 409,属主闸 403
            "auth_draft_env_not_found": 422,
            "auth_draft_service_unknown": 422,
            "auth_draft_name_duplicated": 422,
            "auth_draft_account_not_found": 422,
            "auth_draft_alias_taken": 409,
            # 引用名是场景声明的参与者标签(本次保存的 / 存量场景的;第二步
            # 第二片,auth_drafts.materialize):同属名字被占,409
            "auth_draft_alias_is_participant_label": 409,
            "auth_draft_owner_required": 403,
            # 参与者声明(映射来源第一步):形状 / 撞名 / 步骤服务不符 → 422
            "participant_invalid": 422,
            "participant_label_conflict": 422,
            "participant_service_mismatch": 422,
        })
    if _made_auths:
        try:
            from ..services.integration_runner import revive_paused_instances
            await revive_paused_instances(user.id)
        except Exception:  # noqa: BLE001 — 复活是 best-effort,不炸保存
            logger.warning("revive after save failed (best-effort)")
    # 挂路由层而非 store.create —— copy_scenario 内部也调 create,
    # 挂 store 会与 save_as/share_copy 双记。
    from ..services import activity as activity_svc
    await activity_svc.record(
        db, actor_id=user.id, kind="scenario.created",
        resource_type="scenario", resource_id=out.meta.scenario_id,
        detail={"name": out.meta.name, "source": "manual"})
    return out


# ── 3a0) GET /signals(M5,债 12:关注页 N+1 消除)─────────────────────
@router.get("/signals")
async def scenario_signals(
    user: CurrentUser,
    db: DbSession,
    ids: str = Query(min_length=1, max_length=2048),
) -> dict:
    """批量健康趋势(M5,§7 M5-2):``?ids=a,b,c``(≤20,对齐关注上限)
    → 每场景 {trend(近5,旧→新), lastRun}。

    口径与前端 useScenarioRuns.trend 逐字对齐:我的来源锁**默认方案**
    的执行;公共原件锁自身全部(验证执行);执行池 = 调用者自己的
    (owner 隔离,同 GET /executions)。一次 SQL 圈全集,替换关注页
    每对象一次 listExecutions 的 N+1。
    """
    from sqlalchemy import select

    from ..models.execution import Execution
    from ..models.composer_run_scheme import ComposerRunScheme as RunScheme

    sid_list = [x.strip() for x in ids.split(",") if x.strip()][:20]
    if not sid_list:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="ids required",
        )

    # 场景可见性 + public 判定(follows 页的数据源,但口径仍守读侧纪律)
    scen_rows = (await db.execute(
        select(ComposerScenario.scenario_id, ComposerScenario.project_id,
               ComposerScenario.owner_id)
        .where(ComposerScenario.scenario_id.in_(sid_list))
    )).all()
    by_sid = {r.scenario_id: r for r in scen_rows}

    # 方案面(默认方案 id + 名称 + 计数;非属主读不到方案 —— 对齐
    # listRunSchemes 的属主隔离,public 关注对象给 0/None)
    scheme_rows = (await db.execute(
        select(RunScheme.scenario_id, RunScheme.scheme_id,
               RunScheme.name, RunScheme.is_default)
        .where(RunScheme.scenario_id.in_(sid_list))
    )).all()
    default_scheme: dict[str, str] = {}
    scheme_count: dict[str, int] = {}
    default_scheme_name: dict[str, str | None] = {}
    for r in scheme_rows:
        scheme_count[r.scenario_id] = scheme_count.get(r.scenario_id, 0) + 1
        if r.is_default:
            default_scheme[r.scenario_id] = r.scheme_id
            default_scheme_name[r.scenario_id] = r.name

    # 我的近期执行(一次圈回,按场景分组)
    exec_rows = (await db.execute(
        select(Execution)
        .where(Execution.owner_id == user.id,
               Execution.scenario_id.in_(sid_list))
        .order_by(Execution.id.desc())
    )).scalars().all()
    by_sid_execs: dict[str, list[Execution]] = {}
    for e in exec_rows:
        by_sid_execs.setdefault(e.scenario_id, []).append(e)

    def _scheme_of(e: Execution) -> str | None:
        cfg = e.config_json or {}
        v = cfg.get("schemeId")
        return v if isinstance(v, str) else None

    from ..services.zone import public_project_id
    public_project_id_cache = await public_project_id(db)
    from ._ownership import can

    out: dict[str, dict] = {}
    for sid in sid_list:
        row = by_sid.get(sid)
        # A5④: 可见性先于 public / 状态判定(表 B scenario.read)—— 不可见
        # 的场景与不存在同形状,键集与执行状态都不外泄(被移出成员同此)
        if row is None or not await can(db, user, "scenario", "read", row):
            out[sid] = {"trend": [], "lastRun": None}
            continue
        # 公共判定对齐公共项目单源 —— 旧
        # 「project_id 非空 = public」宽口径令普通项目场景免默认方案锁,
        # SignalDots 混入非默认执行。
        is_public = row.project_id == public_project_id_cache
        execs = by_sid_execs.get(sid, [])
        if not is_public:
            lock = default_scheme.get(sid)
            execs = [e for e in execs if lock and _scheme_of(e) == lock]
        trend = [e.status for e in execs[:5]][::-1]
        # W21 趋势切换点:与 trend 同序的修订钉定签名(未钉 = None),
        # SignalDots 在相邻签名不同处标「修订切换」
        trend_pins = [
            ",".join(f"{k}#{v}" for k, v in sorted(
                (e.plate_pins or {}).items())) or None
            for e in execs[:5]
        ][::-1]
        last = execs[0] if execs else None
        own = row.owner_id == user.id
        out[sid] = {
            "trend": trend,
            "trendPins": trend_pins,
            "lastRun": ({
                "status": last.status,
                "at": (last.finished_at or last.started_at or None),
            } if last else None),
            "schemeCount": scheme_count.get(sid, 0) if own else 0,
            "defaultSchemeName": default_scheme_name.get(sid) if own else None,
        }
    return {"signals": out}


# ── 3a) GET /facets(M3,§4.1)────────────────────────────────────────
@router.get("/facets")
async def scenario_facets(
    user: CurrentUser,
    db: DbSession,
    request: Request,
    q: str | None = None,
    visibility: str | None = None,
    scope: Literal["mine", "all"] = "all",
) -> dict:
    """五维 facets:modules/systems/tags/authors/priorities 可选值+计数。

    替代前端「全量拉回 FilterPopover unique」的 M1 过渡形态。PG 走
    GROUP BY + jsonb unnest;SQLite Python 兜底(方言分派同 list)。
    scope 与 list 同口径(§5.1):mine 只统计自己创建的;visibility=public
    时 scope 不叠加。项目口径走项目路径
    ``GET /projects/{id}/scenarios/facets``(切片 12:旧 ``?projectId=``
    查询参数退役,再带 422 指路)。
    """
    _reject_retired_project_param(request)
    return await _scenario_facets_core(user=user, db=db, q=q,
                                       visibility=visibility, scope=scope)


async def _scenario_facets_core(
    user: CurrentUser,
    db: DbSession,
    q: str | None,
    visibility: str | None,
    scope: Literal["mine", "all"],
    project_id: int | None = None,
) -> dict:
    """facets 核心(全局 mine/all 桶 + 项目薄路由共用同一实现;
    ``project_id`` = 项目口径,读门与 GET /projects/{id} **同源谓词**
    (``can_view_project``:成员 ∨ 公共 ∨ 私有属主;评审 P2-13:修前
    残留「Admin+ 旁路」已修)。facets 是 list 的派生面,门不得松于 list。
    """
    if project_id is not None:
        from ..models.project import Project

        from ..services import project_access as _pa

        proj = await db.get(Project, project_id)
        if proj is None or not await _pa.can_view_project(db, user.id, proj):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "not_found",
                        "message": f"project not found: {project_id}"})
    if visibility == "public":
        scope = "all"
    is_pg = db.bind.dialect.name == "postgresql"
    if is_pg:
        from ..services import scenario_query
        out = await scenario_query.facets(
            db, user=user, viewer_id=user.id, q=q, visibility=visibility,
            scope=scope, project_id=project_id)
        return {
            dim: [{"value": k, "count": n} for k, n in pairs]
            for dim, pairs in out.items()
        }

    # (PG 分支无条件 return,ADR-0003 #18)

# ── 3) GET / (list) ────────────────────────────────────────────────
@router.get("", response_model=ScenarioListOut | ScenarioOptionsOut)
async def list_scenarios(
    user: CurrentUser,
    db: DbSession,
    request: Request,
    q: str | None = None,
    system: str | None = None,
    module: str | None = None,
    priority: str | None = None,
    tag: str | None = None,
    author: str | None = None,
    visibility: str | None = None,
    scope: Literal["mine", "all", "private"] = "all",
    # 按所属 Suite 筛选:suite_members
    # 反查成员 scenario_id 集下推;空集恒假(筛选语义,不 404)
    suite_id: Annotated[int | None, Query(alias="suiteId", ge=1)] = None,
    updated_within: Literal["24h", "7d", "30d"] | None = None,
    starred: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    fields: Literal["options"] | None = None,
) -> ScenarioListOut | ScenarioOptionsOut:
    """列表(Page 信封 + M1 响应投影,PG迁移方案 §4.1/§7 M1)。

    读侧收紧(authz W3 后全角色同镜头):public + 自己的 + 被引用的。可选
    ``visibility=public|private`` 再过滤一层,供前端"公共 / 我的"分组
    标签使用。

    属主过滤直接在 store 已加载的行上做(此前为 readable_ids 再跑
    一趟全表投影,单请求双全表扫描)。

    ``scope=private``(authz M2a S7.0/UPC M2)= 我的私有空间内容
    (「我的场景」口径,真实容器)。

    浏览镜头(《Suite成员层、引用分享与浏览镜头-设计方案》§5.1):
    ``scope=mine`` = 只看自己创建的(含已发布),对 admin 同样生效——
    镜头是查询偏好不动权限边界;API 默认 ``all`` 与现行行为完全一致,
    前端负责默认传 mine。``visibility=public`` 是公共页专用口径,
    scope 不叠加(公共页行为不变)。

    多值筛选参数(system/module/priority/tag/author)收逗号联合字符串,
    语义与前端 ``utils/filters.ts`` 对齐(system/tag=OR 携带,其余精确
    命中其一);``updated_within`` 锚 DB 行 updated_at。排序服务端定死
    ``updated_at DESC``(§4.1,不接受任意 sort)。分页在 Python 侧切片
    ——M1 的服务端查询仍全表加载 payload,SQL 端过滤/排序是 M3 的事。
    ``fields=options`` 返回轻量元数据形态(选择器/名称映射专用)。

    项目镜头(切片 12 退役 ``?projectId=``)走项目路径
    ``GET /projects/{id}/scenarios``(同一实现,路径钉死项目域);
    再带 ``projectId`` 一律 422 指路。
    """
    _reject_retired_project_param(request)
    return await _list_scenarios_core(
        user=user, db=db, q=q, system=system, module=module,
        priority=priority, tag=tag, author=author, visibility=visibility,
        scope=scope, suite_id=suite_id, updated_within=updated_within,
        starred=starred, page=page, page_size=page_size, fields=fields,
        project_id=None)


async def _list_scenarios_core(
    user: CurrentUser,
    db: DbSession,
    *,
    q: str | None,
    system: str | None,
    module: str | None,
    priority: str | None,
    tag: str | None,
    author: str | None,
    visibility: str | None,
    scope: Literal["mine", "all", "private"],
    suite_id: int | None,
    updated_within: Literal["24h", "7d", "30d"] | None,
    starred: bool | None,
    page: int,
    page_size: int,
    fields: Literal["options"] | None,
    project_id: int | None,
) -> ScenarioListOut | ScenarioOptionsOut:
    """列表核心(全局跨项目聚合面 + 项目薄路由共用同一实现;
    ``project_id`` = 项目镜头,由项目路由显式传入 —— 读门
    ``can_view_project``,facets 是其派生面)。"""
    # ── M3 方言分派(PG迁移方案 §7 M3)───────────────────────────────
    # PG:过滤/排序/分页全 SQL(生成列承载 WHERE,债 3 消除);
    # SQLite:Python 兜底(本地量小,正确性优先)。
    # starred=true → 收藏集(≤20,cap 兜底)下推 SQL IN;
    # starred=false(排除收藏)走 Python 兜底分支(量小,不值得 NOT IN 分支)
    # 收藏源 = UserStar 表(ADR-0003 #22)
    from ..services import user_stars as user_stars_svc

    # 镜头参数归一(§5.1):公共页口径优先,scope 不叠加。
    if visibility == "public":
        scope = "all"

    user_star_ids = await user_stars_svc.star_ids(db, user.id)
    starred_ids = sorted(user_star_ids) if starred is True else None
    suite_member_ids: list[str] | None = None
    if suite_id is not None:
        from sqlalchemy import select as _sa_select

        from ..models.suite import SuiteMember as _SuiteMember

        suite_member_ids = sorted(
            (await db.execute(_sa_select(_SuiteMember.scenario_id).where(
                _SuiteMember.suite_id == suite_id))).scalars().all())
    is_pg = db.bind.dialect.name == "postgresql"
    if is_pg and starred is not False:
        from ..services import scenario_query
        page_rows, total = await scenario_query.list_page(
            db, user=user, viewer_id=user.id, q=q,
            systems=scenario_query.split_csv(system),
            modules=scenario_query.split_csv(module),
            priorities=scenario_query.split_ints(priority),
            tags=scenario_query.split_csv(tag),
            authors=scenario_query.split_csv(author),
            cutoff=scenario_query.updated_cutoff(updated_within),
            visibility=visibility, scope=scope,
            project_id=project_id, starred_ids=starred_ids,
            suite_member_ids=suite_member_ids,
            page=page, page_size=page_size,
        )
        if fields == "options":
            from ..services.zone import public_project_id as _ppid_opts

            _pub_pid_list = await _ppid_opts(db)
            items = [
                ScenarioOptionsItem(
                    scenarioId=r.scenario_id,
                    name=scenario_store._meta_from_row(r).name,
                    visibility=("public" if r.project_id == _pub_pid_list
                                else "private"),
                    owner=r.owner_name or "",
                )
                for r in page_rows
            ]
            return ScenarioOptionsOut(
                items=items, total=total, page=page, pageSize=page_size
            )
        ds_counts = await scenario_store.dataset_counts(db)
        sch_counts = await scheme_store.scheme_counts(db)
        from ..services.zone import derive_visibility
        items = [
            scenario_store.to_list_item_shape(
                r, starred_ids=user_star_ids,
                data_set_count=ds_counts.get(r.scenario_id, 0),
                scheme_count=sch_counts.get(r.scenario_id, 0),
                visibility=await derive_visibility(db, r.project_id),
            )
            for r in page_rows
        ]
        await _attach_row_caps(db, user, page_rows, items, project_id)
        return ScenarioListOut(
            items=items, total=total, page=page, pageSize=page_size)

    rows = await scenario_store.list_rows(
        db, q=q, system=system, module=module, priority=priority,
        tag=tag, author=author, updated_within=updated_within,
    )
    # 可见性纯判(表 B scenario.read + 项目上下文,谓词单点 can_pure;
    # 引用复核分支不复存在,ADR-0003 #20)。本分支仅
    # starred=false(排除收藏)走 Python 侧,其余走 SQL 分支。
    from ._ownership import can_pure
    from ..services.zone import (my_private_projects, my_project_roles,
                                 public_project_id)
    _ctx = dict(
        public_project_id=await public_project_id(db),
        project_roles=await my_project_roles(db, user.id),
        private_project_ids=await my_private_projects(db, user.id))
    readable = [r for r in rows
                if can_pure(user, "scenario", "read", r, **_ctx)]
    if scope == "mine":
        readable = [r for r in readable if r.owner_id == user.id]
    elif scope == "private":
        # UPC M2:私有域 = 主体拥有的私有空间内容(空间内场景即私有)
        _priv = await my_private_projects(db, user.id)
        readable = [r for r in readable if r.project_id in _priv]
    if project_id is not None:
        readable = [r for r in readable if r.project_id == project_id]
    if visibility:
        # UPC M2:visibility 桶 = 公共项目内容(真实容器;私有空间内容
        # 归 private 桶,与响应派生同口径)
        _pub_pid_v = _ctx["public_project_id"]
        readable = [r for r in readable
                    if ("public" if r.project_id == _pub_pid_v
                        else "private") == visibility]
    # 关注页/关注卡的服务端数据源(store 退位后前端不再持有全量可过滤,
    # PG迁移方案 §7 M5 的 ?starred=true 端点提前随 M1 到位)。
    if starred is not None:
        readable = [
            r for r in readable
            if (r.scenario_id in user_star_ids) == starred
        ]
    # 按所属 Suite 筛选(Python 兜底分支;PG 分支已下推 IN)
    if suite_member_ids is not None:
        readable = [r for r in readable
                    if r.scenario_id in suite_member_ids]

    total = len(readable)
    start = (page - 1) * page_size
    page_rows = readable[start : start + page_size]

    if fields == "options":
        # UPC M2:visibility 桶按公共项目判定(私有空间内容 = private)
        _pub_pid_opts = _ctx["public_project_id"]
        items = [
            ScenarioOptionsItem(
                scenarioId=r.scenario_id,
                name=scenario_store._meta_from_row(r).name,
                visibility=("public" if r.project_id == _pub_pid_opts
                            else "private"),
                owner=r.owner_name or "",
            )
            for r in page_rows
        ]
        return ScenarioOptionsOut(
            items=items, total=total, page=page, pageSize=page_size
        )

    ds_counts = await scenario_store.dataset_counts(db)
    sch_counts = await scheme_store.scheme_counts(db)
    from ..services.zone import derive_visibility
    items = [
        scenario_store.to_list_item_shape(
            r,
            starred_ids=user_star_ids,
            data_set_count=ds_counts.get(r.scenario_id, 0),
            scheme_count=sch_counts.get(r.scenario_id, 0),
            visibility=await derive_visibility(db, r.project_id),
        )
        for r in page_rows
    ]
    await _attach_row_caps(db, user, page_rows, items, project_id)
    return ScenarioListOut(items=items, total=total, page=page, pageSize=page_size)


async def _attach_row_caps(
    db: DbSession, user: CurrentUser, page_rows: list, items: list,
    project_id: int | None,
) -> None:
    """项目镜头列表挂行级能力位(services/row_caps 批量求值);全局聚合
    面保持 null —— 行菜单只在项目镜头渲染,不在聚合面二次推导角色。"""
    if project_id is None or not page_rows:
        return
    from ..services import row_caps

    caps = await row_caps.attach(db, user, page_rows, "scenario")
    for item, r in zip(items, page_rows, strict=True):
        item.capabilities = caps[r.scenario_id].capabilities
        item.hasPublicCopy = caps[r.scenario_id].has_public_copy


# ── 4) POST /{id}/star (static suffix — before /{id}) ──────────────
@router.post(
    "/{scenario_id}/star", status_code=status.HTTP_204_NO_CONTENT
)
async def star_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str, body: StarIn
) -> None:
    # Verify the scenario exists AND is readable (404 instead of a
    # silent no-op — and no starring other users' private scenarios).
    row = await _load_row(db, scenario_id)
    await _require_reader_async(db, user, row)
    from ..services.user_stars import STAR_CAP, StarCapExceeded
    from ..services import user_stars as user_stars_svc

    try:
        await user_stars_svc.set_star(db, user.id, scenario_id, body.starred)
    except StarCapExceeded:
        # 关注上限 20 服务端兜底(M6-2;客户端先拦不变)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "star_cap_exceeded",
                "message": f"关注上限 {STAR_CAP} 个:请先取消部分关注再试",
            },
        )


# ── 4.1) POST /{id}/publish | /unpublish — 发布 / 下架 ─────────────
def _axis_actor(user, row) -> tuple[int | None, dict]:
    """时间线归属人:admin 代操作落在**受影响人**(资源属主)轴上,
    detail.by 记操作者;本人操作 = 本人轴。activity.actor_id 语义本是
    「时间线归属人」(handoff 的 actor 即接收方),不是动作发起者。"""
    from ._ownership import is_row_owner

    if is_row_owner(user, row):
        return user.id, {}
    return row.owner_id, {"by": user.display_name or user.username}


async def _record_admin_visibility_audit(
    db, user, row, scenario_id: str, action: str,
) -> None:
    """Admin+ 越属主的可见性变更入审计(属主自发布/自下架不记 —— 与
    suite.admin_unpublish 同口径,只记越属主那一半)。W3 后越属主
    只剩 public_admin 下架公共项目对象一条路,入口闸已保证主体是
    Admin+。"""
    from ._ownership import is_row_owner

    if is_row_owner(user, row):
        return
    from ..services import audit as audit_svc
    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action=action,
        resource_type="scenario", resource_id=scenario_id,
        resource_name=row.name,
        detail={"ownerId": row.owner_id, "name": row.name})


async def _notify_copy_maintainer(
    db, user, row, *, scenario_id: str, original_id: str | None,
) -> None:
    """S10(实现评审): 越属主撤下公共副本 → 通知维护者(本人操作不通知;
    下架端点与 DELETE 端点共用)。``original_id`` 为空 = 存量迁入的无原件
    公共行,按副本自身指称且不提原件。"""
    if row.owner_id is not None and row.owner_id != user.id:
        from ..services import notifications as notify_svc

        target = original_id or scenario_id
        try:
            await notify_svc.create_notification(
                db, user_id=row.owner_id,
                type_="scenario_unpublished",
                title=f"你的公共场景已被下架:{target}",
                body=f"管理员 {user.display_name or user.username} "
                     f"下架了 {target} 的公共副本"
                     + ("(原件仍在你的私有区)。" if original_id else "。"),
                link=f"/scenarios/{target}/detail")
        except Exception as e:  # noqa: BLE001 — 通知是 best-effort
            logger.warning("scenarios: 属主下架通知失败(下架面继续):{}", e)


async def _take_down_public_copy(
    db, user, *, copy_row, original_id: str | None,
) -> None:
    """下架公共副本(S1.3):删副本(delete 全级联)+ 连带 —— 引用它的
    公共模板软删(卡片「已移除」,通知持有人)、含它的公共套件副本
    一并下架(通知维护者;本人操作不通知)。下架端点与直接 DELETE
    端点共用(S10):审计 / 维护者通知归调用方。"""
    from sqlalchemy import select as _sel

    from ..models.suite import Suite as _Suite, SuiteMember as _SM
    from ..services import integration_runner as _ir

    copy_sid = copy_row.scenario_id
    # ① 引用副本的公共模板 → 软删(随 delete 的事务一并提交)
    tpls = await _ir.retire_templates_for_public_target(
        db, scenario_id=copy_sid)
    # ② 含副本的公共套件副本 → 一并下架(成员随 FK CASCADE;引用
    #    套件的公共模板同样软删)
    hit = (await db.execute(
        _sel(_Suite).join(_SM, _SM.suite_id == _Suite.id)
        .where(_SM.scenario_id == copy_sid,
               _Suite.project_id.is_not(None)))).scalars().all()
    suite_tpls = []
    for su in hit:
        suite_tpls += await _ir.retire_templates_for_public_target(
            db, suite_id=su.id)
    # ③ 删副本(内部提交;模板软删骑同一事务)
    await scenario_store.unpublish_public_copy(db, copy_sid)
    for su in hit:
        await db.delete(su)
        await db.commit()
    # UPC 3B 取消位接线:下架的撤销面 —— 软删模板的存量订阅按
    # template_changed 暂停,名下非终态执行置取消位(撤销来源)
    if tpls or suite_tpls:
        await _ir.pause_retired_template_subscriptions(
            tpls + suite_tpls,
            message="引用的公共内容已下架,模板已移除,订阅随之失效;"
                    "卡片会显示「已移除」,可自行删卡")
    # ④ 人话通知(best-effort,提交后)
    for tpl in tpls + suite_tpls:
        try:
            await _ir.notify_subscribers(
                tpl,
                title=f"集成任务「{tpl.name}」已移除",
                message="引用的公共内容已下架,订阅随之失效;"
                        "卡片会显示「已移除」,可自行删卡")
        except Exception as e:  # noqa: BLE001 — 通知是 best-effort
            logger.warning("scenarios: 下架订阅者通知失败(继续下架面):{}", e)
    for su in hit:
        if su.owner_id is not None and su.owner_id != user.id:
            from ..services import notifications as _ns
            try:
                await _ns.create_notification(
                    db, user_id=su.owner_id,
                    type_="scenario_unpublished",
                    title="你的公共 Suite 已连带下架",
                    body=f"成员场景 {original_id or copy_sid} 下架,"
                         f"其所属公共 Suite 副本已一并下架。",
                    link=f"/suites/{su.id}")
            except Exception as e:  # noqa: BLE001 — 通知是 best-effort
                logger.warning("scenarios: suite 成员下架通知失败:{}", e)


@router.post("/{scenario_id}/publish", response_model=Scenario)
async def publish_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str
) -> Scenario:
    """发布 = 复制到公共项目(S1.3,s1-detail §五):

    * 公共副本 id = ``<原 id>-public``,**恒剥离**内置凭证与数据集
      敏感列(同属主也剥 —— 公共副本不落明文,原件仍在属主手里);
      ``forked_from_id`` = 原件 id;owner_id 不动(= 维护者)。
    * 原件不动:恒 private(可继续执行/维护);重发布 = 同 id 覆盖
      副本内容(订阅者经指纹闸在下次执行暂停待确认)。
    * 已在公共项目上的行(存量迁入的无原件公共内容)再发布为空操作。
    * 表 B scenario.publish = owner ∨ padmin ∨ maintainer(R6:Admin+
      对他人对象无发布权)。
    """
    from ..services.zone import public_project_id

    row = await _load_row(db, scenario_id)
    pid = await public_project_id(db)
    if pid is not None and row.project_id == pid:
        # 已在公共项目(存量迁移行 / 副本本体):无原件可复制 → 空操作
        await _require_visibility_actor(db, user, row, verb="publish")
        return await scenario_store.get(
            db, scenario_id, user_id=user.id, viewer=user)
    await _require_visibility_actor(db, user, row, verb="publish")
    republished = (await scenario_store.find_public_copy(
        db, scenario_id)) is not None
    try:
        out, _created = await scenario_store.publish_copy(db, scenario_id)
    except KeyError as e:
        raise key_error_404(e)
    # 时间线:发布/重发布记在原件轴(副本自身时间线随复制已有事件)
    from ..services import activity as activity_svc

    actor_id, extra = _axis_actor(user, row)
    await activity_svc.record(
        db, actor_id=actor_id, kind="scenario.published",
        resource_type="scenario", resource_id=scenario_id,
        detail={"name": row.name, "publicCopyId": out.meta.scenario_id,
                "republished": republished, **extra})
    return out


@router.post("/{scenario_id}/unpublish", response_model=Scenario)
async def unpublish_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str
) -> Scenario:
    """下架 = 删除公共副本(S1.3)。三条路径:

    * 私有原件上调用:找到其公共副本删除(属主动作);
    * 公共副本上调用:maintainer ∨ public_admin 直接删;
    * 存量迁入的无原件公共行(forked_from_id 为空)409 —— 只有这一
      份内容,先「复制到私有区」留底再下架。

    连带:引用副本的公共模板转「已移除」(软删 + 通知持有人);含
    副本的公共套件副本一并下架。回包 = 原件的读形态(下架后回到
    私有态;无原件路径不可能走到回包)。
    """
    from ..services.zone import public_project_id

    from ._ownership import can

    row = await _load_row(db, scenario_id)
    pid = await public_project_id(db)

    if row.project_id != pid:
        # 私有空间 / 普通项目的原件(UPC M2:真实容器,旧「project_id 空」
        # 分支退役):删它的公共副本。下架权 = 发布权(D3,授权体系 1d):
        # 此前按 write 判 —— 普通项目里可写角色发不了却能下架。没有公共
        # 副本 → 常规闸 403,行为同旧
        copy_row = await scenario_store.find_public_copy(db, scenario_id)
        if copy_row is None:
            await _require_visibility_actor(
                db, user, row, verb="unpublish")
            raise HTTPException(  # pragma: no cover — 闸必拒
                403, detail="not_owner")
        if not await can(db, user, "scenario", "publish", row):
            raise HTTPException(
                403,
                detail="not_owner: unpublishing the public copy takes the "
                       "same right as publishing it")
        await _take_down_public_copy(
            db, user, copy_row=copy_row, original_id=scenario_id)
        from ..services import activity as activity_svc

        actor_id, extra = _axis_actor(user, row)
        await activity_svc.record(
            db, actor_id=actor_id, kind="scenario.unpublished",
            resource_type="scenario", resource_id=scenario_id,
            detail={"name": row.name,
                    "publicCopyId": copy_row.scenario_id, **extra})
        return await scenario_store.get(
            db, scenario_id, user_id=user.id, viewer=user)

    if pid is not None and row.project_id == pid:
        # 公共行:维护者撤下 / Admin+ 治理下架
        await _require_visibility_actor(db, user, row, verb="unpublish")
        if row.forked_from_id is None:
            raise HTTPException(status_code=409, detail={
                "code": "public_copy_is_original",
                "message": "这份公共内容没有私有原件(存量迁入),"
                           "先「复制到私有区」留底再下架"})
        original_id = row.forked_from_id
        await _take_down_public_copy(
            db, user, copy_row=row, original_id=original_id)
        from ..services import activity as activity_svc

        orig = await scenario_store.get_row(db, original_id)
        actor_id, extra = _axis_actor(
            user, orig if orig is not None else row)
        await activity_svc.record(
            db, actor_id=actor_id, kind="scenario.unpublished",
            resource_type="scenario", resource_id=original_id,
            detail={"name": row.name, "publicCopyId": scenario_id,
                    **extra})
        # 越属主下架(Admin+ 治理):入审计 + 通知维护者
        await _record_admin_visibility_audit(
            db, user, row, scenario_id, "scenario.admin_unpublish")
        await _notify_copy_maintainer(
            db, user, row, scenario_id=scenario_id, original_id=original_id)
        return await scenario_store.get(
            db, original_id, user_id=user.id, viewer=user)

    # 普通项目场景:无下架语义(不在公共项目)→ 常规闸 403
    await _require_visibility_actor(db, user, row, verb="unpublish")
    raise HTTPException(  # pragma: no cover — 闸必拒
        403, detail="not_owner")


# ── 5) GET /{id} ───────────────────────────────────────────────────
@router.get("/{scenario_id}", response_model=Scenario)
async def get_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str
) -> Scenario:
    row = await _load_row(db, scenario_id)
    await _require_reader_async(db, user, row)
    try:
        return await scenario_store.get(
            db, scenario_id, user_id=user.id, viewer=user)
    except KeyError as e:
        raise key_error_404(e)


# ── 5.05) GET /{id}/service-resolution — 服务引用解析预览(架构终态)──
# 场景 = 纯引用容器:本端点把「引用键 → 注册事实 → 逐环境部署地址 →
# 执行标签链结果 → 缺口」一次给全(只读,编排器配置页/步骤侧消费)。
@router.get("/{scenario_id}/service-resolution")
async def get_service_resolution(
    user: CurrentUser, db: DbSession, scenario_id: str,
) -> dict:
    """服务引用解析预览(架构终态 2026-11-21;只读):

    * ``environment`` —— 执行标签链结果(``resolve_execution_tag``:
      身份条目标签 > 项目默认 > 平台默认;混拼此处不炸,返回 null +
      ``envMixed`` 名单,派发侧另有 409 硬拦;混拼判定保持步骤口径,
      预选范围不掺入 —— 预告的是派发 409,派发只看步骤);
    * ``services[]`` —— 引用键(步骤引用 ∪ ``config.service_scope``
      范围实例派生出的身份条目/服务级键)逐键:注册态(主档 ∪ 条目表)、
      base/系统、身份面事实(键为条目名时)、(system, 执行标签)实例
      (登录口/版本线,``SystemEnvInstance``)、部署表**逐环境**地址、
      当前标签地址与缺口、``stepRefs`` 步骤引用计数(0 = 仅范围预选)。
    """
    from ..models.deployment import Deployment
    from ..models.environment import Environment
    from ..models.service import Service
    from ..models.service_identity import ServiceIdentity
    from ..models.system_env_instance import SystemEnvInstance
    from ..services.env_chain import EnvMixed, resolve_execution_tag
    from ..services.run_materialize import referenced_services
    from ..services.scenario_store import definition_from_payload
    from ..services.service_aliases import exec_auth_aliases_of_definition
    from ..services.service_scope import iter_scope_refs, scope_identity_keys

    from sqlalchemy import select as _sel

    row = await _load_row(db, scenario_id)
    await _require_reader_async(db, user, row)
    definition = definition_from_payload(row.payload)
    # stepRefs = 逐键步骤计数(在用/仅预选的判别面);键集 = 步骤 ∪
    # 范围实例派生键(实例 → 身份条目;服务级 → 服务键)。
    step_refs: dict[str, int] = {}
    for _s in definition.get("steps") or []:
        if not isinstance(_s, dict):
            continue
        _call = _s.get("call")
        _svc = _call.get("service") if isinstance(_call, dict) else None
        if isinstance(_svc, str) and _svc:
            step_refs[_svc] = step_refs.get(_svc, 0) + 1
    scope_refs = iter_scope_refs(definition)
    scope_keys = await scope_identity_keys(db, scope_refs)
    keys = sorted(set(step_refs) | set(scope_keys))

    ident_rows = (await db.execute(
        _sel(ServiceIdentity.alias_name, ServiceIdentity.base_service,
               ServiceIdentity.env_id, ServiceIdentity.ref_mode,
               ServiceIdentity.ref_username)
        .where(ServiceIdentity.alias_name.in_(keys or ["__none__"]))
    )).all()
    entry_of = {r[0]: r for r in ident_rows}
    bases = {r[1] for r in ident_rows} | (set(keys) - set(entry_of))
    system_of = dict((await db.execute(
        _sel(Service.name, Service.system).where(
            Service.name.in_(bases or {"__none__"})))).all())
    deps = (await db.execute(
        _sel(Deployment.base_service, Deployment.env_id,
               Deployment.base_url).where(
            Deployment.base_service.in_(bases or {"__none__"})))).all()
    envs = {eid: name for eid, name in (await db.execute(
        _sel(Environment.id, Environment.name))).all()}

    env_mixed: list[str] | None = None
    environment: dict | None = None
    env_id: int | None = None
    try:
        names = await exec_auth_aliases_of_definition(db, definition)
        tag = await resolve_execution_tag(
            db, identity_names=names, project_id=row.project_id)
        env_id = tag.env_id
        environment = ({"envId": tag.env_id, "source": tag.source,
                        "envName": envs.get(tag.env_id, "")}
                       if tag.env_id is not None else None)
    except EnvMixed as e:
        env_mixed = sorted(e.entries)

    instances = {(r.system, r.env_id): r for r in (await db.execute(
        _sel(SystemEnvInstance).where(
            SystemEnvInstance.system.in_(
                {s for s in system_of.values() if s}
                or {"__none__"})))).scalars()}

    out_services: list[dict] = []
    for key in keys:
        entry = entry_of.get(key)
        base = entry[1] if entry else key
        system = system_of.get(base)
        urls = [{"envId": d_env, "envName": envs.get(d_env, ""),
                 "url": url}
                for b, d_env, url in deps if b == base]
        current = next((u["url"] for u in urls if u["envId"] == env_id),
                       None)
        inst = instances.get((system, env_id)) if system else None
        out_services.append({
            "key": key,
            "registered": key in entry_of or base in system_of,
            "base": base, "system": system or "",
            "identityEntry": ({
                "aliasName": entry[0], "refMode": entry[3],
                "refUsername": entry[4], "envId": entry[2],
            } if entry else None),
            "instance": ({"loginUrl": inst.login_url, "line": inst.line}
                         if inst else None),
            "urls": urls, "currentUrl": current,
            "gap": current is None,
            "stepRefs": step_refs.get(key, 0),
        })
    return {"environment": environment, "envMixed": env_mixed,
            "services": out_services}


# ── 5.1) GET /{id}/draft — 返回完整 ScenarioDraft (含 config/resource) ───
# 用于"从场景库行级导出已保存场景":普通 GET 不带 config/resource 因为
# 列表场景里这份数据量大;draft 是按需调用的。
@router.get("/{scenario_id}/draft", response_model=ScenarioDraft)
async def get_scenario_draft(
    user: CurrentUser, db: DbSession, scenario_id: str
) -> ScenarioDraft:
    row = await _load_row(db, scenario_id)
    await _require_reader_async(db, user, row)
    # 方案读写唯一面 = /run-schemes CRUD(阶段④:V1 sidecar 读侧回填下线,
    # draft 不再携带 runSchemes 键;存量 payload 中的同键被 extra=ignore
    # 静默忽略)。authz W6:非属主读不带内置凭证(原件不动)。
    payload = scenario_store.payload_for_viewer(
        row.payload, viewer_id=user.id, owner_id=row.owner_id)
    try:
        return ScenarioDraft.model_validate(payload)
    except Exception as e:  # noqa: BLE001
        # 内部错误信息只记到日志,对外只暴露最小可读描述
        logger.exception(
            "get_scenario_draft: scenario_id=%s payload corrupted", scenario_id,
        )
        raise HTTPException(
            status_code=500,
            detail="draft_corrupt: 存储的 ScenarioDraft 与 schema 不一致",
        )


# ── 6) PUT /{id} ───────────────────────────────────────────────────
@router.put("/{scenario_id}", response_model=Scenario)
async def put_scenario(
    user: CurrentUser,
    db: DbSession,
    scenario_id: str,
    body: ScenarioDraft,
    response: Response,
) -> Scenario:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    # 决策 1 引用即登记(阶段 0):与 create 同一道闸(存量的「只对新建
    # 生效」口径属本案 config.users 422,不适用于登记闸 —— 存量未登记
    # 引用正是 audit 态要观测的对象,update 同拦/同警示)。
    await _service_scope_gate(db, body.definition)
    await _registry_gates(
        db, body.definition, response,
        extra_known={d.name for d in (body.auth_drafts or [])},
        extra_bases=await _draft_base_overrides(db, body.auth_drafts))
    try:
        out = await scenario_store.update(
            db,
            scenario_id,
            body,
            user_id=user.id,
            new_owner=user.display_name or user.username,
            viewer=user,
        )
    except KeyError as e:
        raise key_error_404(e)
    except ValueError as e:
        raise value_error_http(e, {
            "scenario_id_changed": 409,
            # 断言注册表写侧形状闸(I-01):PUT 同闸(整包替换语义)
            "assertion_registry_invalid": 422,
            "meta_plate_missing_system": 422,
            "meta_plate_invalid_ref": 422,
            # 凭证治理 §3.5:旧行无明文而本次带 → 422(存量照旧放行)
            "plaintext_users_rejected": 422,
            # 手配落池(§3.3 阶段 2)同 create 一组码
            "auth_draft_env_not_found": 422,
            "auth_draft_service_unknown": 422,
            "auth_draft_name_duplicated": 422,
            "auth_draft_account_not_found": 422,
            "auth_draft_alias_taken": 409,
            "auth_draft_alias_is_participant_label": 409,
            "auth_draft_owner_required": 403,
            # 参与者声明(映射来源第一步)同 create 一组码
            "participant_invalid": 422,
            "participant_label_conflict": 422,
            "participant_service_mismatch": 422,
        })
    if body.auth_drafts:
        try:
            from ..services.integration_runner import revive_paused_instances
            await revive_paused_instances(user.id)
        except Exception:  # noqa: BLE001 — 复活是 best-effort,不炸保存
            logger.warning("revive after save failed (best-effort)")
    return out


class TransferIn(BaseModel):
    toUserId: int


@router.post("/{scenario_id}/transfer")
async def transfer_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str,
    body: TransferIn,
) -> dict:
    """S1-e 转移维护者:仅公共项目副本(表 B scenario.transfer =
    maintainer ∨ public_admin;私有原件不适用 —— 走「另存为/分发」)。
    受让人在职非系统;新旧维护者都收通知,动态流记 from/to。"""
    from ._ownership import can

    from ..authz.grants import maintainer_assignable
    from ..models.user import User
    from ..services import maintenance_transfer as mt
    from ..services.zone import public_project_id

    row = await _load_row(db, scenario_id)
    if row.project_id != await public_project_id(db):
        raise HTTPException(404, detail=f"scenario_not_found: {scenario_id}")
    if not await can(db, user, "scenario", "transfer", row):
        raise HTTPException(403, detail={
            "code": "not_maintainer",
            "message": "只有维护者(或 Admin+)能转移公共内容的维护者"})

    # 受让人的资格读表 D「公共行维护者 · 指定」(授权体系切片 2b)
    to_user = await db.get(User, body.toUserId)
    if not maintainer_assignable(to_user, row):
        raise HTTPException(422, detail={
            "code": "transferee_invalid",
            "message": "受让人须为在职、非系统用户(且非当前维护者)"})
    await mt.transfer_maintenance(
        db, obj=row, obj_type="scenario", to_user=to_user, actor=user,
        obj_name=row.name or scenario_id)
    return {"transferredTo": to_user.id, "scenarioId": scenario_id}


# ── 7) DELETE /{id} ────────────────────────────────────────────────
@router.delete(
    "/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str
) -> None:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row, verb="delete")
    owner_id, name = row.owner_id, row.name
    # S10(实现评审): 公共项目里的副本被直接 DELETE 曾绕过下架级联(模板
    # 软删 / 订阅暂停 / 通知 / 审计全无)—— 与下架端点同一撤销面
    from ..services.zone import public_project_id

    pid = await public_project_id(db)
    if pid is not None and row.project_id == pid:
        forked_from = row.forked_from_id
        await _take_down_public_copy(
            db, user, copy_row=row, original_id=forked_from)
        # 越属主(Admin+ 治理):与下架端点同款 —— 入审计 + 通知维护者
        await _record_admin_visibility_audit(
            db, user, row, scenario_id, "scenario.admin_unpublish")
        await _notify_copy_maintainer(
            db, user, row, scenario_id=scenario_id, original_id=forked_from)
    else:
        # share_refs 退场(ADR-0003 #20;引用失效通知随之移除,表已删)
        try:
            await scenario_store.delete(db, scenario_id)
        except KeyError as e:
            raise key_error_404(e)
    # 时间线:删除事件(既有条目从此变孤儿深链,补事件让消失可解释)
    from ..services import activity as activity_svc

    actor_id, extra = _axis_actor(user, row)
    await activity_svc.record(
        db, actor_id=actor_id, kind="scenario.deleted",
        resource_type="scenario", resource_id=scenario_id,
        detail={"name": name, **extra})
    # (W3 删除收敛为属主单判:scenario.admin_delete 审计随 admin 越属主
    # 旁路一并消亡 —— 私有/项目区越属主删除在入口闸就 403/404,到不了
    # 这里;公共副本那支的越属主删除语义是「下架」,审计记
    # scenario.admin_unpublish,见上方 S10 分支)


# ── R19（Release v4.4 §6.5）:导入导出以 meta.plate 为契约 ──────────

@router.get("/{scenario_id}/export")
async def export_scenario(
    scenario_id: str, user: CurrentUser, db: DbSession,
) -> dict:
    """导出**可执行形态**(W1,场景导入 v2.3 方案):plate 转换 + carry/
    别名 URL 无条件物化,与 preview-plate 默认导出同源(overlay 黄金
    等价)——Gimbal CLI 可直接执行,亦是导入流水线的唯一文件格式。
    带方案导出(凭证注入)走 preview-plate 的 overlay。r3二.3:区规则
    (原 5)—— 项目/公共区场景导出不带内置凭证明文与直连地址(属主
    同样;私有区属主导出仍带本人明文,Q3 口径)。"""
    row = await scenario_store.get_row(db, scenario_id)
    if row is None:
        raise HTTPException(404, f"scenario_not_found: {scenario_id}")
    # 读闸同详情页:public ∨ 属主 ∨ 引用(404 不泄露存在性)。
    # (以三参形态调 can_read_scenario 即 500 —— 签名已收紧)
    await _require_reader_async(db, user, row)
    from ..services.scenario_store import definition_from_payload
    payload = row.payload or {}
    try:
        return await _materialized_executable(
            db,
            definition=definition_from_payload(payload),
            ui=payload.get("ui") or {},
            owner_id=user.id,
            scenario_owner_id=row.owner_id,
            scenario_id=row.scenario_id,
            project_id=row.project_id,
        )
    except plate_client.PlateInvalidResponseError as e:
        # 200-ok 坏信封 = plate 侧契约违约,专码对齐 preview-plate
        # (J-1;子类先于基类捕获)。
        raise HTTPException(
            status_code=502,
            detail={"code": "plate_invalid_response", "message": e.message},
        )
    except plate_client.PlateUnavailableError as e:
        raise HTTPException(
            status_code=502,
            detail={"code": "plate_unavailable", "message": e.message},
        )
    except plate_client.PlateRejectedError as e:
        # 落库行的定义被拒 = 数据与声明修订不匹配(存量漂移),422 指向
        # 数据问题而非网关故障,与 preview-plate 的裁定口径一致。
        raise HTTPException(
            status_code=422,
            detail={
                "code": "plate_rejected",
                "message": e.message,
                "errors": list(e.errors or []),
            },
        )


# ── R19 导入端点已退役(W3/W4,场景导入 v2.3 方案):可执行形态 +
# 析出映射 + 单事务落库的新端点在 routers/scenario_import.py
# (CurrentUser + precheck 两阶段,create 建名另需 alias.write
# 能力),注册先于本模块的 /{scenario_id}。
