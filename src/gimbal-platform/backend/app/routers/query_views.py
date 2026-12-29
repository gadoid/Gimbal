"""query-views rows 路由 —— 组合期取数解释器入口(spec §4.1)。

CurrentUser 鉴权(查询身份是场景执行账号,不是平台用户自己)。

地址来源双通道二选一:
* **上下文通道**(推荐,前端默认):``scenarioId + stepIndex`` →
  ``query_context.resolve_query_context`` 服务端按执行链同款解析
  (步骤服务 → 生效身份 → 标签链 → 部署表);前提「service_url 由
  前端按 authored config.services 求值传入」已不成立(ADR-0003
  #13;新场景 config.services 恒空 ⇒ 恒 service_url_required);
* **显式覆盖通道**:`service_url` 直传保留(调试/私有 SUT 直连),
  给定时跳过上下文解析。两通道都缺 → ``query_context_required``。
  这条通道要 ``ops.write``:四条「让后端向某台主机发请求」的路径里,只有
  它的目标地址由调用方自己填;其余三条(上下文通道取数、部署测速、登录
  拨测)的目标都来自登记表,而登记地址的入口一律要 ``ops.write``。

上下文通道的入参与发起 / 预检 / 生效预览是同一组(第三步第三片 · 画布
调试条件,台账 §3.154):``schemeId``、``credentialSource``、
``execConfigId`` / ``execConfigMode``、``participantOverrides``(JSON 串)
→ ``query_context.resolve_query_context`` 走 ``execution_context`` 的同
一个解析入口。相同入口条件下取数、预览与执行是同一份结论。
"""
from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthSession
from app.core.db import get_db
from app.core.deps import CurrentUser, capability_error
from app.services import query_context, query_view_runner
from app.services.run_prepare import _materialize_identities, _resolve_identities

from ._ownership import has_capability

router = APIRouter(prefix="/query-views", tags=["query-views"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


def _loader(db: DbSession, cred_project_id: int | None = None):
    """凭证装载闭包:runner 在凭证闸内按需调用(黑名单键在它之前
    已降级 —— 绝不急切装载,保持"401 拉黑不打 DB"语义)。

    重构 + §8.3:``alias`` = 身份条目名 → 条目 ref → 账户(取用不
    校验标签 —— 同标签优先 → system 唯一;解不到 = None,与旧缺行
    同语义)。组合 v4 §7.1 点 4(随 UPC M3):``cred_project_id`` 通道
    —— 非空 = 项目池取用(与执行面同池同序),缺省 = owner 个人池;
    L1/单飞键在 runner 侧带池维度,个人/项目池不串缓存。"""
    async def load(owner_id: int, alias: str) -> AuthSession | None:
        picked, _miss, _amb = await _resolve_identities(
            db, owner_id, [alias], cred_project_id=cred_project_id)
        if not picked:
            return None
        resolved = await _materialize_identities(db, picked)
        r = resolved.get(alias)
        if r is None:
            return None
        return AuthSession(
            url=r.url,
            username=r.username,
            password=r.password,
        )
    return load


@router.get("")
async def list_views(user: CurrentUser) -> dict:
    """索引代理(§13.3):前端参数段消费 query_params;复用 runner 的
    plate memo + 熔断,零新增状态。"""
    items = await query_view_runner.fetch_query_view_index()
    return {"items": items}


def _query_overrides(raw: str | None) -> list[dict] | None:
    """``participantOverrides`` 查询参数(JSON 字符串)→ 解析入口要的那一份
    (``[{key, service, identity}]``;None = 没带)。GET 没有请求体,调整列表
    以 JSON 串传;形状不对 422 ``participant_override_invalid``,与生效预览
    的手写 dict 入口同码(第三步第三片 · 画布调试条件,台账 §3.154)。"""
    if raw is None or raw == "":
        return None
    bad = "participantOverrides 须是 [{key, service, identity}] 的 JSON 列表"
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise HTTPException(
            status_code=422, detail={"code": "participant_override_invalid",
                                     "msg": bad}) from e
    if not isinstance(data, list):
        raise HTTPException(
            status_code=422, detail={"code": "participant_override_invalid",
                                     "msg": bad})
    from pydantic import ValidationError

    from app.schemas.scenario_composer import ParticipantOverride

    out: list[dict] = []
    for i, o in enumerate(data):
        try:
            m = ParticipantOverride.model_validate(o)
        except ValidationError as e:
            raise HTTPException(
                status_code=422,
                detail={"code": "participant_override_invalid",
                        "msg": f"participantOverrides[{i}] 形状不对: 须为 "
                               f"{{key, service, identity}}",
                        "fields": sorted({x["loc"][-1] for x in e.errors()
                                          if x.get("loc")})}) from None
        out.append(m.model_dump())
    return out


@router.get("/{name}/rows")
async def get_rows(
    name: str,
    user: CurrentUser,
    db: DbSession,
    refresh: bool = False,
    service_url: str = "",
    query_alias: str | None = None,
    service: str | None = None,
    params: str = "",
    # 01-04 上下文通道:已保存场景 + 步骤位(与 service_url 显式覆盖
    # 二选一;都不给 → query_context_required)
    scenario_id: Annotated[str | None, Query(alias="scenarioId")] = None,
    step_index: Annotated[int | None, Query(alias="stepIndex", ge=0)] = None,
    # 组合 v4 §7.1(随 UPC M3):方案感知(当前生效方案;显式指定严格核对
    # 不回落 —— 与预览 / 预检 / 发起同码 run_scheme_not_found;缺省回落默认)
    scheme_id: Annotated[str | None, Query(alias="schemeId")] = None,
    # §7.1 点 4:凭证池通道(personal 缺省;project 须项目成员资格,
    # 与执行面 credentialSource 同口径)
    credential_source: Annotated[str | None, Query(
        alias="credentialSource", pattern="^(personal|project)$")] = None,
    # 第三步第三片 · 画布调试条件(台账 §3.154):与发起 / 预检 / 生效预览
    # 同一组入参,取数走同一个解析入口 —— 相同入口条件下取数、预览与执行
    # 是同一份结论。不带 = 执行面未显式选配置时的那一条链。
    exec_config_id: Annotated[int | None, Query(alias="execConfigId")] = None,
    exec_config_mode: Annotated[str | None, Query(
        alias="execConfigMode")] = None,
    # 改造计划 S05(2026-12-29 用户裁决 ①):新版交互契约标记。"v2" = 不显式
    # 选定时解析到的项目默认行按显式语义换用,与预检 / 生效预览 / 发起同一份
    # 解析;不带 = 旧规则。只认这一个值(Literal → 422)。
    exec_config_contract: Annotated[Literal["v2"] | None, Query(
        alias="execConfigContract")] = None,
    participant_overrides: Annotated[str | None, Query(
        alias="participantOverrides")] = None,
) -> dict:
    # ── 地址来源(01-04):显式覆盖优先,上下文解析兜底,双缺拒绝 ──
    cred_owner_id, ctx_service = user.id, service   # 凭证装载身份 = 请求人(S2)
    cred_project_id: int | None = None
    if service_url and not has_capability(user, "ops.write"):
        # 显式地址 = 调用方自填出站目标,与登记地址的入口同口径(模块 docstring);
        # 判在参数组合校验之前:无权用这条通道的主体,先看到的是「无权」
        raise capability_error("ops.write")
    if exec_config_mode not in (None, "project_default"):
        # Q04:「跟随项目默认」与显式选配置互斥(预检、预览、派发同码)
        raise HTTPException(status_code=422, detail={
            "code": "exec_config_invalid",
            "msg": "execConfigMode 只能是 project_default"})
    if exec_config_id is not None and exec_config_mode is not None:
        raise HTTPException(status_code=422, detail={
            "code": "exec_config_invalid",
            "msg": "execConfigMode=project_default 与 execConfigId 不能同时提供"})
    req_overrides = _query_overrides(participant_overrides)
    if not service_url:
        if scenario_id is None or step_index is None:
            raise HTTPException(status_code=422, detail={
                "code": "query_context_required",
                "msg": "缺少查询上下文:请传 scenarioId + stepIndex"
                       "(前端已保存场景),或显式 service_url(直连覆盖)"})
        try:
            ctx = await query_context.resolve_query_context(
                db, user=user, scenario_id=scenario_id,
                step_index=step_index, scheme_id=scheme_id,
                query_alias=query_alias, exec_config_id=exec_config_id,
                exec_config_mode=exec_config_mode,
                exec_config_contract=exec_config_contract,
                credential_source=credential_source,
                participant_overrides=req_overrides)
        except query_context.QueryContextError as e:
            raise HTTPException(
                status_code=e.status,
                detail={"code": e.code, "msg": e.message}) from e
        service_url = ctx.service_url
        # S2(实现评审):装载身份恒为请求人 —— 不取场景行属主(公共副本 = 维护者)
        ctx_service = ctx.service
        # 查询身份单源解析(显式 query_alias > 步骤直接身份 > 生效别名
        # —— 显式别名同时是 §7.1 多直接身份的消歧手段,在上下文内短路)
        query_alias = ctx.query_alias
        # §7.1 点 4:凭证池按解析器第 ⑦ 步定下的那一个(项目池资格与执行面
        # can_use_project_credentials 同判;选了项目凭证而用不了在解析器里
        # 已 409 credential_source_invalid)
        cred_project_id = ctx.cred_project_id
    else:
        # 显式直连通道没有场景语境:执行配置与临时调整都无从解析 —— 带了
        # 就拒,不静默丢弃(静默丢弃会制造「看似生效」的假象)
        if (exec_config_id is not None or exec_config_mode is not None
                or exec_config_contract is not None):
            raise HTTPException(status_code=422, detail={
                "code": "exec_config_invalid",
                "msg": "显式 service_url 直连通道不解析执行配置,不能带 "
                       "execConfigId / execConfigMode / execConfigContract"})
        if req_overrides:
            raise HTTPException(status_code=409, detail={
                "code": "participant_overrides_unsupported",
                "msg": "显式 service_url 直连通道没有场景语境,不接受临时调整"
                       "(participantOverrides)"})
        if credential_source == "project":
            raise HTTPException(status_code=409, detail={
                "code": "credential_source_invalid",
                "msg": "显式 service_url 直连通道无项目语境,项目凭证不可用"})
    click: dict[str, Any] | None = None
    if params:
        try:
            parsed = json.loads(params)
        except ValueError as e:
            raise HTTPException(
                status_code=422,
                detail={"code": "bad_params", "msg": "params 非合法 JSON"}) from e
        if not isinstance(parsed, dict):
            raise HTTPException(
                status_code=422,
                detail={"code": "bad_params", "msg": "params 须为 JSON 对象"})
        # §13.7 手工逃生口:参数值须为标量 —— dict/list/null 会污染下游序列化
        # (httpx 在 GET 上会把非标量 repr 字符串化)。
        if any(not isinstance(v, (str, int, float, bool))
               for v in parsed.values()):
            raise HTTPException(
                status_code=422,
                detail={"code": "bad_params",
                        "msg": "params 值须为标量(str/int/float/bool)"})
        click = {str(k): v for k, v in parsed.items()}
    try:
        r = await query_view_runner.fetch_rows(
            name, refresh=refresh, service_url=service_url,
            owner_id=cred_owner_id, query_alias=query_alias,
            service=ctx_service, cred_project_id=cred_project_id,
            load_credential=_loader(db, cred_project_id), click_params=click)
    except query_view_runner.QueryViewError as e:
        raise HTTPException(status_code=e.status,
                            detail={"code": e.code, "msg": e.message}) from e
    return {"view": r.view, "rows": r.rows, "truncated": r.truncated,
            "fetched_at": r.fetched_at, "cached": r.cached, "stale": r.stale}
