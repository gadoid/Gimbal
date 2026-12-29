"""Executions API — 读侧 + 删除(V3)。

V3 场景执行的创建入口是 ``POST /api/runs``
(run_dispatcher → gimbal_server_session 执行器 server 实例);
V1 链路(POST /executions / rerun / exec_runs 表)退场记录见
ADR-0003 #14。

V3 运行的可观测面是 Execution 计数器 + ``data/runs/*.jsonl``
调度日志(无 API 消费,运维直读文件)。

列表含 status/发起时间/批次筛选、``GET /summary`` KPI 带、
``POST /{id}/rerun`` 按 config_json 重建配方。
**路由顺序**:``/summary`` 必须声明在 ``/{execution_id}`` 之前 —
后者带 ``Path(ge=1)`` 的 int 转换,字面量 ``summary`` 会被它吃掉并 422。
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import (
    CurrentUser,
    get_owned_execution,
    get_readable_execution,
    get_visible_execution,
    principal_or_user,
)
from ..core.timeutil import ensure_aware, utcnow
from ..models import Execution
from ..models.execution import (
    SOURCE_ADHOC,
    SOURCE_INTEGRATION,
    SOURCE_SCENARIO,
    SOURCE_SUITE,
    STATUS_CANCELED,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    is_scenario_backed,
)
from ..schemas._debug_command import DebugCommand
from ..schemas.execution import (
    ExecutionCapabilities,
    ExecutionContextOut,
    ExecutionListOut,
    ExecutionOut,
    ExecutionRowsOut,
    ExecutionSummaryOut,
    ReplayLineOut,
    RerunPreviewOut,
)
from ..schemas.scenario_composer import RunRequest, RunResponse
from ..services import (
    execution_access,
    execution_store,
    run_dispatcher,
    run_replay,
    scenario_store,
)
from ..services.access_token import Principal
from ..services.run_dispatcher import Conflict, NotFound

router = APIRouter(prefix="/executions", tags=["executions"])


DbSession = Annotated[AsyncSession, Depends(get_db)]
# owner 闸:调试台代理(执行器 token 不出后端)仍只认发起人本人
OwnedExecution = Annotated[Execution, Depends(get_owned_execution)]
# 入站分流版可见性(D8,webhook 设计 v3 §5.6):detail/rows/events 等只读
# 查询端点与取消用;资格(取消 / 删除)在处理函数里由
# execution_access.require_execution_action 判(授权体系实现方案 §4.6),写点的
# 锁也在那里取。删除与重跑只认 JWT(ReadableExecution)。
def _can_view_token(user, tok) -> bool:
    from ..services.access_token import can_view
    return can_view(user, tok)


VisibleExecution = Annotated[Execution, Depends(get_visible_execution)]
ReadableExecution = Annotated[Execution, Depends(get_readable_execution)]
PrincipalIn = Annotated[Principal, Depends(principal_or_user)]

_KNOWN_STATUSES = frozenset({
    STATUS_QUEUED, STATUS_RUNNING, STATUS_DONE, STATUS_FAILED, STATUS_CANCELED,
})
# 执行来源筛的合法取值(与库级约束 ck_execution_source 同一组;新增来源
# 时那里、NON_SCENARIO_KINDS 与这里一并改)
EXECUTION_SOURCE_TYPES = frozenset({
    SOURCE_SCENARIO, SOURCE_SUITE, SOURCE_INTEGRATION, SOURCE_ADHOC,
})


# ── summary(KPI 带;必须在 /{execution_id} 之前声明)────────────
@router.get("/summary", response_model=ExecutionSummaryOut)
async def executions_summary(
    user: CurrentUser,
    session: DbSession,
    window_days: Annotated[int, Query(ge=1, le=90)] = 7,
    project_id: Annotated[int | None, Query(alias="projectId", ge=1)] = None,
) -> ExecutionSummaryOut:
    """顶部 KPI 带(执行设计 §3.5):Execution 计数器/时间戳就能算的量。

    口径 = 查询者自己的执行(owner 隔离,§5.1 — 聚合不得突破个体);
    窗口锚 ``created_at``(发起时间;queued/running 单 started_at 可空)。
    行级分布(耗时/失败原因)不落库,这里给不了(§0 纪律 3)。

    ``projectId`` = 项目维度聚合:
    行集 = executions 双键快照列(全员发起,跨 owner);门 =
    :func:`can_view_project` 统一谓词(项目成员 ∨ 公共项目 ∨ 私有
    属主 —— AC-05/AC-51 同源,Admin+ 无旁路,平台管理员不因平台
    角色看见他人私有/普通项目执行面)+ §13.2 生命周期门(active/
    archived 可读,deleting/delete_failed 404)与双键精确匹配
    (同数字 ID 重建的旧快照行不计入),不可见 404(不泄露存在性)。
    个人口径(无 projectId):自己的执行 **且** 过 §13.2 前置门 ——
    死项目/悬空双键的行不再计数(AC-53:聚合不得绕门)。"""
    from ..services.execution_access import (
        READABLE_PROJECT_STATUSES,
        readable_project_exists_clause,
    )

    gate = readable_project_exists_clause(user.id)
    if project_id is not None:
        from ..models.project import Project
        from ..services.project_access import can_view_project

        proj = await session.get(Project, project_id)
        if (proj is None or proj.status not in READABLE_PROJECT_STATUSES
                or not await can_view_project(session, user.id, proj)):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "not_found",
                        "message": f"project not found: {project_id}"})
        # 双键精确匹配:只算「这个」项目实例的行(同 id 前任项目的
        # 旧快照 uid 不符,天然排除)
        scope = and_(Execution.project_id_snapshot == project_id,
                     Execution.project_uid_snapshot == proj.project_uid)
    else:
        scope = and_(Execution.owner_id == user.id, gate)
    since = utcnow() - timedelta(days=window_days)

    window_rows = (
        (
            await session.execute(
                select(
                    Execution.id,
                    Execution.scenario_id,
                    Execution.status,
                    Execution.total_runs,
                    Execution.passed,
                    Execution.failed,
                    Execution.started_at,
                    Execution.finished_at,
                ).where(
                    scope,
                    Execution.created_at >= since,
                )
            )
        )
        .all()
    )
    active = (
        await session.execute(
            select(func.count())
            .select_from(Execution)
            .where(
                scope,
                Execution.status.in_((STATUS_QUEUED, STATUS_RUNNING)),
            )
        )
    ).scalar_one()
    # 今日执行次数:活动量口径 —— 自然日
    # 锚 created_at,服务器时区零点起算(astimezone 把 naive 本地时刻
    # 携带上时区,与 timestamptz 列可比较),含进行中单,不受窗约束。
    today_start = datetime.now().astimezone().replace(
        hour=0, minute=0, second=0, microsecond=0)
    today_count = (
        await session.execute(
            select(func.count())
            .select_from(Execution)
            .where(scope, Execution.created_at >= today_start)
        )
    ).scalar_one()

    total_runs = passed = failed = 0
    durations: list[float] = []
    failed_scenario_ids: set[str] = set()
    for row in window_rows:
        total_runs += row.total_runs
        passed += row.passed
        failed += row.failed
        if row.started_at is not None and row.finished_at is not None:
            durations.append((row.finished_at - row.started_at).total_seconds())
        if row.status == STATUS_FAILED and row.scenario_id is not None:
            # 0073:非 scenario 来源 scenario_id 恒空,不进「按场景」统计
            failed_scenario_ids.add(row.scenario_id)
    streaks = await execution_store.consecutive_failure_streaks(
        session,
        owner_id=None if project_id is not None else user.id,
        project_id=project_id,
        extra=None if project_id is not None else gate,
    )
    # 反复失败:窗内失败单里,所处失败链 ≥3 的 scenario(「反复」的阈值;
    # 计数去重到 scenario — 执行记录页的信号列才逐单展开)。
    repeat_scenarios = {
        row.scenario_id
        for row in window_rows
        if (row.status == STATUS_FAILED and row.scenario_id is not None
            and streaks.get(row.id, 0) >= 3)
    }
    denom = passed + failed
    return ExecutionSummaryOut(
        window_days=window_days,
        total_executions=len(window_rows),
        total_runs=total_runs,
        passed_runs=passed,
        failed_runs=failed,
        pass_rate=(passed / denom) if denom else None,
        avg_duration_sec=(sum(durations) / len(durations)) if durations else None,
        repeat_failure_scenarios=len(repeat_scenarios),
        active_executions=int(active),
        today_executions=int(today_count),
    )


# ── list ────────────────────────────────────────────────────────
# ── 批次汇总 ────────────────────────────────────────────────────
# 必须声明在 /{execution_id} 之前(否则路径参数先匹配)。新接口按 v4
# §2.2「新增接口默认不接令牌」只认 JWT。
@router.get("/batch-summary")
async def get_batch_summary(
    user: CurrentUser, session: DbSession,
    batch_id: Annotated[str, Query(alias="batchId", min_length=1, max_length=64)],
) -> dict:
    """批次(队列逐条发起 / suite 聚合运行)成员清单 + 状态计数 + 时间跨度。

    成员逐个过执行可读判定,不可见的剔除;一个都不可见 → 404。
    """
    out = await execution_store.batch_summary(
        session, Principal(user=user, identity_mode="personal"), batch_id)
    if out["total"] == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "batch_not_found", "message": batch_id})
    return out


@router.get("", response_model=ExecutionListOut)
async def list_executions(
    principal: PrincipalIn,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    page: Annotated[int, Query(ge=1)] | None = None,
    page_size: Annotated[int, Query(ge=1, le=500)] | None = None,
    q: Annotated[str | None, Query(max_length=128)] = None,
    scenario_id: Annotated[str | None, Query(max_length=64)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=16)] = None,
    batch_id: Annotated[str | None, Query(max_length=64)] = None,
    created_from: Annotated[datetime | None, Query()] = None,
    created_to: Annotated[datetime | None, Query()] = None,
    token_id: Annotated[int | None, Query(alias="tokenId", ge=1)] = None,
    client_ref: Annotated[str | None, Query(alias="clientRef",
                                            max_length=128)] = None,
    project_id: Annotated[int | None, Query(alias="projectId", ge=1)] = None,
    source_type: Annotated[str | None, Query(alias="sourceType",
                                             max_length=32)] = None,
) -> ExecutionListOut:
    """分页列表(默认 200,防无界全量)。与前端现状兼容。

    M1(§4.1):``page``/``page_size`` 是 Page 信封的正参(limit/offset
    保留为旧调用兼容;两者并传时 page 优先),信封补齐 page/pageSize。
    列表行形态去 ``config``(凭证引用面不随行下发,详情页保留),
    只带窄投影 ``configSummary``。

    ``scenario_id`` 叠加在 owner 过滤之上(前端「上次运行」数据源)。
    执行设计 §3.4 增补:``status`` / 发起时间范围(锚 ``created_at``,
    queued 单 started_at 可空不作锚)/ ``batch_id``(队列归并视图)筛选。
    M4(§6.3):``q`` 下推(scenario_name ILIKE / id 前缀)——列表页
    检索框不再拉全量在客户端过滤。

    令牌(webhook v4 §2.2):过滤面从「owner 本人」换成「token_id
    等于当前令牌」—— 只看本令牌发起的执行;JWT 调用行为不变。

    ``tokenId``(JWT 面,§2.2):令牌属主按令牌列出经它发起的执行;
    平台令牌 member+ 可查;无权 404。令牌路径忽略该参数(恒按本令牌)。

    3C(§13.2/D12):基础谓词换 :func:`execution_access.
    visible_executions_clause` —— 双键 + 生命周期门 + 当前主体读权
    (ad_hoc 以 principal_id_snapshot 定位;原执行人 owner 旁路退役,
    撤权/死项目/悬空双键行从列表与计数排除)。

    ``sourceType``(页面稿 P15):执行来源筛 —— 四个 ``source_type`` 各筛
    各的,叠加在可见性与其它筛选之上(临时调用不归属项目:不带 ``projectId``
    时没有项目键的行照样命中,带 ``projectId`` 时与它叠加必为空 —— 列表页对
    这个组合有提示);非法值 422 ``bad_source_filter``,与 ``bad_status_filter``
    同形。
    """
    from ..services.execution_access import visible_executions_clause

    user = principal.user
    if page is not None:
        page_size = page_size or 200
        limit = page_size
        offset = (page - 1) * page_size
    visibility = visible_executions_clause(principal)
    if getattr(principal, "is_token", False):
        base = select(Execution).where(visibility)
    elif token_id is not None:
        from ..models.access_token import AccessToken
        tok = await session.get(AccessToken, token_id)
        if tok is None or not _can_view_token(user, tok):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "not_found",
                        "message": f"token not found: {token_id}"})
        # JWT 查他方令牌:token_id 过滤叠加**调用方**读权(§13.2
        # 当前授权 —— 撤权属主的令牌执行不再对失权调用方可见)
        base = select(Execution).where(
            and_(Execution.token_id == token_id, visibility))
    else:
        base = select(Execution).where(visibility)
    # 项目过滤:叠加在可见性之上 —— 可见性含
    # 「我所在项目」口径,显式 projectId 只是把集合收敛到单项目(JWT 面
    # 消费;令牌/ tokenId 面照旧个人口径,忽略该参数)。
    project_scoped = (
        project_id is not None
        and not getattr(principal, "is_token", False)
        and token_id is None)
    if project_scoped:
        base = base.where(Execution.project_id_snapshot == project_id)
    if source_type:
        if source_type not in EXECUTION_SOURCE_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "bad_source_filter",
                    "message": f"sourceType ∈ {sorted(EXECUTION_SOURCE_TYPES)}",
                },
            )
        base = base.where(Execution.source_type == source_type)
    if q:
        # G1 扩口径:快照名/活名都可命中(改名后旧名仍可搜到历史执行);
        # 活名子查询套可见性谓词(吃 trgm),与展示投影同口径。
        from ..models.composer_scenario import ComposerScenario
        from ..services.scenario_query import visibility_clause

        live_names = select(ComposerScenario.scenario_id).where(
            ComposerScenario.name.ilike(f"%{q}%"))
        vis = visibility_clause(user)
        if vis is not None:
            live_names = live_names.where(vis)
        base = base.where(or_(
            Execution.scenario_name.ilike(f"%{q}%"),
            Execution.scenario_id.ilike(f"%{q}%"),
            cast(Execution.id, String).like(f"{q}%"),
            Execution.scenario_id.in_(live_names.scalar_subquery()),
        ))
    if scenario_id:
        # 重构方案:非场景形态的 scenario_id 是占位 <前缀>-<id>,
        # 理论上永不命中真实场景;显式排除兜底任何前缀/模糊查询遗漏
        # (N3:形态集合单源 NON_SCENARIO_KINDS,新增形态只改一处)
        from ..models.execution import NON_SCENARIO_KINDS
        base = base.where(Execution.scenario_id == scenario_id,
                          Execution.source_type.notin_(NON_SCENARIO_KINDS))
    if status_filter:
        if status_filter not in _KNOWN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "bad_status_filter",
                    "message": f"status ∈ {sorted(_KNOWN_STATUSES)}",
                },
            )
        base = base.where(Execution.status == status_filter)
    if batch_id:
        base = base.where(Execution.batch_id == batch_id)
    if client_ref:
        # clientRef 对账过滤(入站执行参数设计 决策 8):
        # 可见性口径内按幂等键查执行(调用方对账「这笔业务单据跑了没」)。
        base = base.where(Execution.client_ref == client_ref)
    # M2 timestamptz:查询串解析出的 naive 时间一律按 UTC 补 aware
    # (asyncpg 对 timestamptz 绑定要求 aware)
    if created_from is not None:
        base = base.where(Execution.created_at >= ensure_aware(created_from))
    if created_to is not None:
        base = base.where(Execution.created_at < ensure_aware(created_to))
    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    # 失败单数(与 total 同筛选口径):筛选行「共 N · 失败 M」要全口径,
    # 客户端只数得出当前页。status 已筛时按筛后集合计。
    failed_total = (
        await session.execute(
            select(func.count()).select_from(
                base.where(Execution.status == STATUS_FAILED).subquery()))
    ).scalar_one()
    rows = (
        (
            await session.execute(
                base.order_by(Execution.id.desc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    # 「连续第 N 次失败」信号(§3.2):一次轻行扫描算好全量失败链,
    # 逐单映射进列表行;detail 不带该字段(它是列表层的"值不值得点开")。
    # 项目过滤时链按项目行集算(跨 owner 同 scenario 连败),与行集同口径。
    # 3C:链与行集同过 §13.2 门 —— 死项目/悬空双键行不进失败链。
    from ..services.execution_access import readable_project_exists_clause
    streaks = await execution_store.consecutive_failure_streaks(
        session,
        owner_id=None if project_scoped else user.id,
        project_id=project_id if project_scoped else None,
        extra=None if project_scoped
        else readable_project_exists_clause(user.id),
    )
    # 快照存在性一次批量查(拆表设计:大 JSON 列不随行加载)
    with_snap = await execution_store.snapshot_ids(session, [e.id for e in rows])
    # G1:展示名一次批量查(可读活名;否则回落行上快照)
    disp = await execution_store.scenario_display_map(
        session, user, [e.scenario_id for e in rows])
    # 可取消标志 / 取消中(#1 + 单元级取消方案 P3/P4):只对活跃行查任务体
    active_ids = [e.id for e in rows if e.status in (STATUS_QUEUED, STATUS_RUNNING)]
    uncancelable = await execution_store.uncancelable_graph_ids(session, active_ids)
    cancel_req = await execution_store.cancel_requested_ids(session, active_ids)
    forms = await execution_store.active_job_forms(session, list(cancel_req))
    # 取消 / 删除 / 重跑的资格(§4.6):按当前主体逐行求值,批量定域
    caps = await execution_access.action_capabilities(session, principal, rows)
    items = [
        execution_store.execution_list_item(
            e,
            consecutive_failures=streaks.get(e.id, 0) if e.status == STATUS_FAILED else 0,
            has_scenario_snapshot=e.id in with_snap,
            uncancelable_graph=e.id in uncancelable,
            cancel_requested=e.id in cancel_req,
            job_form=forms.get(e.id, "cases"),
            capabilities=ExecutionCapabilities(**caps[e.id]),
            **execution_store.display_kwargs(e, disp),
        )
        for e in rows
    ]
    effective_page = (offset // limit) + 1 if limit else 1
    return ExecutionListOut(
        items=items,
        total=total,
        page=effective_page,
        pageSize=limit,
        failedTotal=failed_total,
    )


# ── detail ─────────────────────────────────────────────────────
@router.get("/{execution_id}", response_model=ExecutionOut)
async def get_execution(
    ex: VisibleExecution, session: DbSession, principal: PrincipalIn
) -> ExecutionOut:
    user = principal.user
    disp = await execution_store.scenario_display_map(
        session, user, [ex.scenario_id])
    active = ex.status in (STATUS_QUEUED, STATUS_RUNNING)
    uncancelable = (await execution_store.uncancelable_graph_ids(session, [ex.id])
                    if active else set())
    cancel_req = (await execution_store.cancel_requested_ids(session, [ex.id])
                  if active else set())
    forms = (await execution_store.active_job_forms(session, [ex.id])
             if cancel_req else {})
    # 取消 / 删除 / 重跑的资格(§4.6;与列表同一求值)
    caps = (await execution_access.action_capabilities(session, principal, [ex]))[ex.id]
    out = execution_store.execution_out(
        ex,
        has_scenario_snapshot=await execution_store.has_snapshot(session, ex.id),
        uncancelable_graph=ex.id in uncancelable,
        cancel_requested=ex.id in cancel_req,
        job_form=forms.get(ex.id, "cases"),
        capabilities=ExecutionCapabilities(**caps),
        **execution_store.display_kwargs(ex, disp),
    )
    # 修订台账:重跑将使用哪套修订 = 场景**当前**声明的 meta.plate
    # (rerun 按现库场景重建配方);场景已删/不可读 → None(前端只显
    # 当时修订)。读失败不阻塞详情(台账性质)。
    try:
        from ..services import scenario_store as _ss
        row = await _ss.get_row(session, ex.scenario_id)
        if row is not None:
            out.current_plate = ((row.payload or {}).get("definition")
                                 or {}).get("meta", {}).get("plate") or None
    except Exception as e:
        logger.warning("executions: current_plate 台账读失败,降级为空:{}", e)
        out.current_plate = None
    return out


# ── 当时如何执行:重跑前说明 / 执行上下文快照(页面稿 P15;第五步 5-5)──
@router.get("/{execution_id}/rerun-preview", response_model=RerunPreviewOut)
async def rerun_preview(
    ex: ReadableExecution, user: CurrentUser, session: DbSession
) -> RerunPreviewOut:
    """重跑前说明(只读;需求稿「运行后诊断」第 7 条、T20):会沿用什么 /
    会重新解析什么 / 不带什么。普通重跑按可回放字段解释,集成重跑按当前
    已确认订阅解释 —— 文案由 :func:`run_replay.describe_replay` 一处给出,
    与 ``POST /{id}/rerun`` 真正回放的 :func:`run_replay.replay_of` 同一份
    分叉。这里不判资格也不查现库:能不能重跑仍以发起那一刻的检查为准
    (行能力位 ``capabilities.rerun`` 与 POST 的 403/409)。"""
    d = run_replay.describe_replay(ex.config_json, ex.source_type,
                                   suite_id=ex.suite_id,
                                   client_ref=ex.client_ref)
    return RerunPreviewOut(
        mode=d.mode, note=d.note, suiteId=d.suite_id, link=d.link,
        replayed=[ReplayLineOut(**vars(x)) for x in d.replayed],
        resolved=[ReplayLineOut(**vars(x)) for x in d.resolved],
        dropped=[ReplayLineOut(**vars(x)) for x in d.dropped],
    )


@router.get("/{execution_id}/context", response_model=ExecutionContextOut)
async def get_execution_context(
    ex: ReadableExecution, user: CurrentUser, session: DbSession
) -> ExecutionContextOut:
    """执行上下文快照的脱敏读面(只读):派发时冻结的账户引用、服务地址、
    行级覆盖、按步骤的 carry 面、配置层的覆盖 / 删除规则。账号名只给发起人
    本人 —— 执行记录的属主,或没记属主的行上派发时的主体(集成执行记当时的
    订阅持有人);别人看是 ``masked``。不出账户 id 与凭证版本;旧行没有快照 =
    ``recorded`` 假,不拿现值补历史。Suite 编排执行的快照按单元冻结,这里只点名
    ``shape=graph``、不逐单元展开。"""
    from ..models.auth_account import AuthAccount
    from ..models.environment import Environment
    from ..services import execution_context_read as ecr
    from ._ownership import is_dispatch_principal, is_row_owner

    data = await execution_store.context_snapshot_of(session, ex.id)
    acc_ids = ecr.referenced_account_ids(data)
    env_ids = ecr.referenced_env_ids(data)
    account_rows: dict[int, dict] = {}
    env_names: dict[int, str] = {}
    if acc_ids:
        account_rows = {int(aid): {"username": name} for aid, name in (
            await session.execute(select(AuthAccount.id, AuthAccount.username)
                                  .where(AuthAccount.id.in_(acc_ids)))).all()}
    if env_ids:
        env_names = {int(eid): name for eid, name in (
            await session.execute(select(Environment.id, Environment.name)
                                  .where(Environment.id.in_(env_ids)))).all()}
    # 账号名只给发起人本人:属主判定走 _ownership.is_row_owner 这一口(grep 守卫);
    # 没记属主的行(集成执行)按派发时的主体认(同一处的发起主体形态)
    out = ecr.project_context(
        data, mask_usernames=not (is_row_owner(user, ex)
                                  or is_dispatch_principal(user, ex)),
        account_rows=account_rows, env_names=env_names)
    return ExecutionContextOut(**out)


# ── 执行报告 ────────────────────────────────────────────────────
@router.get("/{execution_id}/report")
async def get_execution_report(
    execution_id: Annotated[int, Path(ge=1)],
    user: CurrentUser, session: DbSession,
) -> dict:
    """执行报告:概览 / 行(单元)分组步骤表 / 失败聚焦。

    打开时从 execution_steps 渲染(不读文本日志与事件表——事件 14 天
    清扫后报告不变)。可见性与执行详情同一判定(execution_access.
    can_view_execution,§13.2);新接口按 v4 §2.2 默认只认 JWT,
    不接访问令牌。
    """
    from ..services.execution_access import can_view_execution
    ex = await session.get(Execution, execution_id)
    if ex is None or not await can_view_execution(
            Principal(user=user, identity_mode="personal"), ex, session):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"execution not found: {execution_id}")
    return await execution_store.build_report(session, ex)


# ── rows(行级可观测,spec §9.1)─────────────────────────────────
@router.get("/{execution_id}/rows", response_model=ExecutionRowsOut)
async def get_execution_rows(
    ex: VisibleExecution, session: DbSession, principal: PrincipalIn,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 200,
) -> ExecutionRowsOut:
    """行级状态:活跃执行读 dispatcher 内存
    registry;历史执行读 execution_rows DB 分页;存量单回放
    JSONL(只读归档)兜底。信封 {items,total,page,pageSize}。"""
    user = principal.user
    items, total = await run_dispatcher.execution_rows_page(
        session, ex.id, page=page, page_size=page_size)
    # G1:datasetName 批量投影(随场景可见性;已删/不可读 = None,
    # 前端回落 datasetId)
    # 活跃行走 registry asdict(snake_case),历史/回放行走 camelCase —— 两种键都认
    def _ds_id(it: dict) -> str | None:
        return it.get("datasetId") or it.get("dataset_id")

    ds_ids = sorted({d for it in items if (d := _ds_id(it))})
    if ds_ids:
        from ..models.composer_data_set import ComposerDataSet
        from ..models.composer_scenario import ComposerScenario
        from ..services.scenario_query import visibility_clause

        stmt = select(ComposerDataSet.dataset_id, ComposerDataSet.name).where(
            ComposerDataSet.dataset_id.in_(ds_ids))
        vis = visibility_clause(user)
        if vis is not None:
            stmt = stmt.join(
                ComposerScenario,
                ComposerScenario.scenario_id == ComposerDataSet.scenario_id,
            ).where(vis)
        names = dict((await session.execute(stmt)).all())
    else:
        names = {}
    for it in items:
        dsid = _ds_id(it)
        it["datasetName"] = names.get(dsid) if dsid else None
    return ExecutionRowsOut(
        items=items, total=total, page=page, page_size=page_size)


# ── case-artifact(白名单工件,spec §9.1)────────────────────────
# 白名单只有两个文件;case.json 刻意不在列(含明文凭证,无前端消费
# 场景)。stem 严格式校验(无路径分隔符 + 显式拒 `.`/`..`),run 目录
# 按 runId 定位 —— 跨执行读不可能(runId 唯一)。
_CASE_STEM_RE = re.compile(r"[A-Za-z0-9._-]+")
_ARTIFACTS = {"engine-log": "engine.log", "result": "result.json"}


# ── 事件流 SSE + 事件/日志查询 ──────────────────────────────────

def _event_sse_line(ev) -> str:
    """ExecutionEvent → SSE 帧(id=seq 续传锚;data=行投影)。

    帧分隔符必须是真换行(AD6):写成字面量 ``\\n`` 两字符会让前端按
    真 ``\\n\\n`` 切帧永远失败,SSE 帧路径静默失效,页面更新全靠兜底轮询。
    """
    import json as _json
    payload = {
        "id": ev.id, "seq": ev.seq, "ts": ev.ts.isoformat(),
        "kind": ev.kind, "level": ev.level, "category": ev.category,
        "module": ev.module, "service": ev.service, "protocol": ev.protocol,
        "unit": ev.unit, "attempt": ev.attempt, "step": ev.step,
        "event_type": ev.event_type, "message": ev.message,
    }
    return ("id: " + str(ev.seq) + "\n" + "event: ev" + "\n" +
            "data: " + _json.dumps(payload, ensure_ascii=False, default=str)
            + "\n" + "\n")


@router.get("/{execution_id}/events/stream")
async def stream_execution_events(
    ex: ReadableExecution,
    request: Request,
    user: CurrentUser,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """SSE 推送已入库事件(替代执行页轮询)。

    * ``Last-Event-ID`` 请求头续传(断线重连不重复不丢失);
    * 事件到达即推;无事件时 ~15s 心跳注释帧保活;
    * 终态 + run.finished 已推(或终态但本就无事件流的存量执行)
      → 发 ``event: done`` 后关流;客户端断开即停;
    * 3C(§13.2/D12):建流即判历史读权(原 owner 闸退役),且
      **每轮循环重验** —— 撤权/项目转入删除态/物理删除当场失权,
      流静默关闭(重连会因同一判定 404)。
    """
    import asyncio as _asyncio

    from ..core import db as db_module
    from ..models.execution import STATUS_CANCELED, STATUS_DONE, STATUS_FAILED
    from ..services import execution_store
    from ..services.access_token import Principal
    from ..services.execution_access import can_view_execution

    try:
        cursor = int(last_event_id) if last_event_id else 0
    except ValueError:
        cursor = 0
    execution_id = ex.id
    terminal = (STATUS_DONE, STATUS_FAILED, STATUS_CANCELED)
    viewer = Principal(user=user, identity_mode="personal")

    async def _gen():
        nonlocal cursor
        idle_ticks = 0
        finished_seen = cursor > 0   # 续传流:已消费过事件的按已见处理
        deadline = 3600.0
        waited = 0.0
        while waited < deadline:
            if await request.is_disconnected():
                return
            async with db_module.SessionLocal() as session:
                # 显式 kind=event —— 语义不依赖 after_seq 恒正的巧合过滤,
                # 日志走 /logs/stream
                events = await execution_store.query_events(
                    session, execution_id, kind="event",
                    after_seq=cursor, limit=500)
                ex_row = await session.get(Execution, execution_id)
                # 每轮重验读权(§13.2):失权即关流,不再推任何帧
                if ex_row is None or not await can_view_execution(
                        viewer, ex_row, session):
                    return
                ex_status = ex_row.status
            if events:
                idle_ticks = 0
                for ev in events:
                    cursor = ev.seq
                    if ev.event_type == "run.finished":
                        finished_seen = True
                    yield _event_sse_line(ev)
            else:
                idle_ticks += 1
                if idle_ticks >= 15:
                    idle_ticks = 0
                    yield ": ping\n"
            # 终态收敛:run.finished 已推(新链)或终态执行本就无事件(存量)
            if ex_status in terminal and (finished_seen or not events):
                import json as _json
                yield ("event: done\n" + "data: " + _json.dumps(
                    {"status": ex_status, "lastSeq": cursor}) + "\n" + "\n")
                return
            await _asyncio.sleep(1.0)
            waited += 1.0

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _log_sse_line(ev) -> str:
    """日志行 → SSE 帧(AD5/§7:tail 游标=入库 id;展示序由前端 (ts,id) 排)。"""
    import json as _json
    payload = {
        "id": ev.id, "ts": ev.ts.isoformat(), "kind": "log",
        "level": ev.level, "category": ev.category,
        "module": ev.module, "service": ev.service,
        "unit": ev.unit, "attempt": ev.attempt, "step": ev.step,
        "message": ev.message,
    }
    return ("id: " + str(ev.id) + "\n" + "event: log" + "\n" +
            "data: " + _json.dumps(payload, ensure_ascii=False, default=str)
            + "\n" + "\n")


@router.get("/{execution_id}/logs/stream")
async def stream_execution_logs(
    ex: ReadableExecution,
    request: Request,
    user: CurrentUser,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    backfill: Annotated[int, Query(ge=0, le=2000)] = 200,
    level: str | None = None,
    level_min: Annotated[str | None, Query(
        description="最低日志级别(warning 以上口径)")] = None,
    category: str | None = None,
    module: str | None = None,
    service: str | None = None,
    unit: str | None = None,
    step: str | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> StreamingResponse:
    """日志行 SSE 流(结构化日志设计 AD5/§7)。

    * **tail 游标 = 入库序 ``id``**(Last-Event-ID 精确续传,不丢不重;
      不用 (ts,id) —— ts 与入库先后不一致会稳态漏行);
    * ``backfill`` 仅服务**首次打开回看**(无 Last-Event-ID 时先推最近
      N 行,0 关闭);重连不走 backfill;
    * 服务端筛选参数(与 /events 同面)——tail 只收过滤后的行;
    * 无新行 ~15s 心跳注释帧;终态且已排空 → ``event: done`` 收口
      (§7 四步协议保证终态前日志已全部落库,done 后不会再有行);
    * 权限跟随执行可见性(§4 权限总则);3C(§13.2/D12):建流即判
      历史读权(原 owner 闸退役),每轮 tail 重验 —— 失权静默关流。
    """
    import asyncio as _asyncio

    from ..core import db as db_module
    from ..models.execution import STATUS_CANCELED, STATUS_DONE, STATUS_FAILED
    from ..services import execution_store
    from ..services.access_token import Principal
    from ..services.execution_access import can_view_execution

    try:
        cursor = int(last_event_id) if last_event_id else 0
    except ValueError:
        cursor = 0
    execution_id = ex.id
    terminal = (STATUS_DONE, STATUS_FAILED, STATUS_CANCELED)
    filters = dict(level=level, level_min=level_min, category=category,
                   module=module, service=service, unit=unit, step=step,
                   search=search)
    viewer = Principal(user=user, identity_mode="personal")

    async def _tail(after_id: int, limit: int):
        async with db_module.SessionLocal() as session:
            rows = await execution_store.query_events(
                session, execution_id, kind="log", after_id=after_id,
                order="id", limit=limit, **filters)
            ex_row = await session.get(Execution, execution_id)
            if ex_row is None or not await can_view_execution(
                    viewer, ex_row, session):
                return rows, None    # 失权信号:调用方直接关流
            return rows, ex_row.status

    async def _gen():
        nonlocal cursor
        idle_ticks = 0
        waited = 0.0
        # 首连 backfill:最近 N 行(id 倒取再正放),游标推进到最大 id
        if not last_event_id and backfill > 0:
            async with db_module.SessionLocal() as session:
                recent = await execution_store.query_events(
                    session, execution_id, kind="log", order="id_desc",
                    limit=backfill, **filters)
                recent.reverse()          # id 升序输出
            for ev in recent:
                cursor = ev.id
                yield _log_sse_line(ev)
        while waited < 3600.0:
            if await request.is_disconnected():
                return
            rows, ex_status = await _tail(cursor, 500)
            if ex_status is None:
                return    # §13.2 每轮重验失权:静默关流
            if rows:
                idle_ticks = 0
                for ev in rows:
                    cursor = ev.id
                    yield _log_sse_line(ev)
            else:
                idle_ticks += 1
                if idle_ticks >= 15:
                    idle_ticks = 0
                    yield ": ping\n"
            # 终态收敛:§7 四步协议 —— 日志全量落库先于终态状态,
            # 终态且本轮排空即 done(之后不会再有行)
            if ex_status in terminal and not rows:
                import json as _json
                yield ("event: done\n" + "data: " + _json.dumps(
                    {"status": ex_status, "lastCursor": str(cursor)})
                    + "\n" + "\n")
                return
            await _asyncio.sleep(1.0)
            waited += 1.0

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{execution_id}/events")
async def get_execution_events(
    ex: VisibleExecution,
    session: DbSession,
    kind: Annotated[str | None, Query(description="event | log")] = None,
    level: str | None = None,
    level_min: Annotated[str | None, Query(description="最低日志级别(warning 以上口径)")] = None,
    category: str | None = None,
    module: str | None = None,
    service: str | None = None,
    unit: str | None = None,
    step: str | None = None,
    event_type: str | None = None,
    search: Annotated[str | None, Query(description="message 全文搜索")] = None,
    after_seq: Annotated[int | None, Query(ge=None)] = None,
    after_ts: Annotated[str | None, Query(
        description="(ts,id) 时间轴翻页锚(ISO 时间,与 after_id 成对)")] = None,
    after_id: Annotated[int | None, Query(
        description="(ts,id) 时间轴翻页锚(行 id,与 after_ts 成对)")] = None,
    around_ts: Annotated[str | None, Query(
        description="S2 上下文窗口锚(ISO 时间,与 around_id 成对;失败事件"
                    "的 (ts,id))")] = None,
    around_id: Annotated[int | None, Query(
        description="S2 上下文窗口锚(行 id,与 around_ts 成对)")] = None,
    n_before: Annotated[int, Query(ge=1, le=500)] = 50,
    n_after: Annotated[int, Query(ge=1, le=500)] = 50,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
) -> dict:
    """事件/日志组合筛选查询(日志分析页的读面)。

    ``after_ts``+``after_id``:静态时间轴翻页锚(严格大于该 (ts,id));
    ``after_seq``:事件轴续传锚(seq > ?);``around_ts``+``around_id``:
    S2 失败上下文窗口(锚行 + 前后各 N 行,混合时间轴)。
    """
    from ..services import execution_store

    ts_anchor: datetime | None = None
    around_anchor: tuple[datetime, int] | None = None
    for prefix, holder in (("after", "ts"), ("around", "around")):
        ts_raw = after_ts if prefix == "after" else around_ts
        id_raw = after_id if prefix == "after" else around_id
        if ts_raw is None and id_raw is None:
            continue
        if ts_raw is None or id_raw is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": f"bad_{prefix}_pair",
                        "message": f"{prefix}_ts 与 {prefix}_id 须成对提供"})
        from datetime import datetime as _dt
        try:
            parsed = _dt.fromisoformat(ts_raw.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": f"bad_{prefix}_ts",
                        "message": f"{prefix}_ts 须为 ISO 时间"})
        if holder == "ts":
            ts_anchor = parsed
        else:
            around_anchor = (parsed, id_raw)
    rows = await execution_store.query_events(
        session, ex.id, kind=kind, level=level, level_min=level_min,
        category=category,
        module=module, service=service, unit=unit, step=step,
        event_type=event_type, search=search, after_seq=after_seq,
        ts_after=(ts_anchor, after_id)
            if ts_anchor is not None and after_id is not None else None,
        around=around_anchor, n_before=n_before, n_after=n_after,
        limit=limit)
    import json as _json

    def _row(ev) -> dict:
        return {
            "id": ev.id, "seq": ev.seq, "ts": ev.ts.isoformat(),
            "kind": ev.kind, "level": ev.level, "category": ev.category,
            "module": ev.module, "service": ev.service,
            "protocol": ev.protocol, "unit": ev.unit, "attempt": ev.attempt,
            "step": ev.step, "event_type": ev.event_type,
            "message": ev.message,
            "payload": ev.payload if _json.dumps(ev.payload, default=str) else ev.payload,
        }
    return {"items": [_row(ev) for ev in rows], "count": len(rows)}


@router.get("/{execution_id}/events/counts")
async def get_execution_event_counts(ex: ReadableExecution, session: DbSession) -> dict:
    """按 category 聚合计数(日志分析页按类别分道的展示面)。

    3C:计数是聚合面 —— 与列表同过 §13.2 门(原 owner 闸退役,
    撤权/死项目行的计数不可见,AC-53「计数分别断言」)。"""
    from ..services import execution_store

    return {"byCategory": await execution_store.event_counts_by_category(session, ex.id)}


@router.get("/{execution_id}/case-artifact", response_class=PlainTextResponse)
async def get_case_artifact(
    ex: ReadableExecution,
    session: DbSession,
    case: Annotated[str, Query(max_length=128)],
    file: Annotated[str, Query(max_length=32)],
) -> PlainTextResponse:
    """白名单工件:engine.log(引擎日志)/ result.json(步骤级明细)。
    case.json 刻意不暴露 — 含明文凭证,无前端消费场景。Task 13 前端消费。

    3C(§13.2):实际下载在取件时鉴权 —— 原 owner 闸退役,历史读权
    与 detail 同源;归档保留当前授权读取,撤权/删除态/物理删除拒绝。

    engine.log 按存在性回溯:先 case 目录(legacy 期执行写在 case 目录),
    缺失则回退 run 级 server-engine.log(server 链每执行一份,非
    per-case;B6③ 后新执行恒此形态),不 404(否则新执行也被前端判为
    「已过期清扫」,误导)。"""
    name = _ARTIFACTS.get(file)
    if name is None or case in {".", ".."} or not _CASE_STEM_RE.fullmatch(case):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "bad_artifact_kind",
                "message": f"file ∈ {sorted(_ARTIFACTS)}",
            },
        )
    run_id = (ex.config_json or {}).get("runId")
    if not run_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "artifact_not_found", "message": name},
        )
    rdir = run_dispatcher.run_dir(str(run_id))
    path = rdir / case / name
    if not path.is_file() and file == "engine-log":
        # R11:server 链各槽位写 run 级 server-engine-N.log(槽位 0 沿用
        # 无序号名)。执行行记录了槽位号 → 按槽位精确
        # 路由。槽位日志是该槽位上所有 case 的合并日志(引擎侧按 case
        # 拆分留待后续),但至少是**本 case 所在 worker** 的那一份。
        # 无槽位记录的存量行:仅单 worker 日志时回落,多 worker → 404。
        from ..models.execution import ExecutionRow
        slot = (await session.execute(
            select(ExecutionRow.server_slot).where(
                ExecutionRow.execution_id == ex.id,
                ExecutionRow.case_dir == case))).scalars().first()
        if slot is not None:
            slot_log = rdir / ("server-engine.log" if slot == 0
                               else f"server-engine-{slot}.log")
            if slot_log.is_file():
                path = slot_log
        else:
            worker_logs = sorted(rdir.glob("server-engine*.log"))
            if len(worker_logs) <= 1:
                fallback = rdir / "server-engine.log"
                if fallback.is_file():
                    path = fallback
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "artifact_not_found", "message": name},
        )
    return PlainTextResponse(path.read_text(encoding="utf-8"))


# ── scenario-snapshot(执行时场景快照,P-review)────────────────
@router.get("/{execution_id}/scenario-snapshot")
async def get_scenario_snapshot(
    ex: ReadableExecution, session: DbSession, user: CurrentUser,
) -> dict:
    """执行时的场景 draft 容器({definition, orchestration})返回。

    3C(§13.2):读面与 detail 同源(历史读权);原 owner 闸退役。

    dispatch 同拍快照(见 run_dispatcher._create_execution)— 场景此后
    被编辑不影响本端点内容。原样透传、不经 ScenarioDraft 重校验:快照是
    历史事实,schema 漂移不应让旧快照不可读(与 GET /scenarios/{id}/draft
    的校验语义不同,那是对"活草稿"的校验)。存量行无快照 → 404 带明确
    code(前端据此区分"无快照"与"无权限",两者对用户都呈现为不可导出)。
    唯一例外:存量明文凭证只回显给发起人本人(读面与 draft 同单源,
    非发起人再剥一层,S9③)。"""
    snap = await execution_store.snapshot_of(session, ex.id)
    if not snap:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "scenario_snapshot_not_found",
                "message": "该执行早于快照功能上线,无场景快照",
            },
        )
    # S9③(实现评审):快照里的存量明文凭证(config.users)只回显给发起人
    # 本人 —— 而本端点对项目成员开放:非发起人再剥一层(读面同单源)。
    # 写入侧自第二十八轮评审 P1-02 起不分属主一律不带(run_dispatcher.
    # _payload_for_storage);这一层留给存量执行行里已经落下的副本。
    return scenario_store.payload_for_viewer(
        snap, viewer_id=user.id, owner_id=ex.owner_id)


# ── 留痕(授权体系切片 2e):删除 / 重跑 / JWT 取消此前没有审计 ──────────

async def _audit_execution(
    session: AsyncSession, user, action: str, ex: Execution, detail: dict,
) -> None:
    """执行面三个动作(删除 / 重跑 / 取消)的审计行;资源 = 执行。``ex`` 上只
    读 id、场景与来源 —— 删除的调用方在删之前读好再传(``_execution_trail``)。"""
    await _audit_trail(session, user, action, _execution_trail(ex), detail)


def _execution_trail(ex: Execution) -> dict:
    """一条执行在审计里的坐标。整单删除之后行上什么都查不到,调用方删前取。"""
    return {"id": ex.id, "name": ex.scenario_name or ex.scenario_id or "",
            "scenario_id": ex.scenario_id, "source_type": ex.source_type}


async def _audit_trail(
    session: AsyncSession, user, action: str, trail: dict, detail: dict,
) -> None:
    from ..services import audit as audit_svc

    await audit_svc.record(
        session, actor_id=user.id, actor_name=user.display_name or user.username,
        action=action, resource_type="execution", resource_id=str(trail["id"]),
        resource_name=trail["name"],
        detail={"execution": trail["id"], "scenario_id": trail["scenario_id"],
                "source_type": trail["source_type"], **detail})


@router.delete("/{execution_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_execution(
    ex: ReadableExecution,
    user: CurrentUser,
    session: DbSession,
) -> None:
    """删除一条已收口的执行(授权体系实现方案 §4.6,切片 1g-③):先定域 ——
    个人域(入站临时调用)= 发起人本人;项目域 = 表 C 的 ``execution.delete``
    (项目管理员,或发起人本人的成员;D5),由 :func:`require_execution_action`
    过统一门并锁内重验。只认 JWT。不可见 / 定位失败 / 项目在删除流程中 404,
    可见但无资格 403。

    UPC 3B:非终态 Execution 一律不可删除(409)—— 带取消 outbox 行的执行另有
    库级 RESTRICT 兜底;终态执行名下恒无 outbox 行,删除不需要连带处理。"""
    await execution_access.require_execution_action(
        session, Principal(user=user, identity_mode="personal"), ex, "delete")
    if ex.status in (STATUS_QUEUED, STATUS_RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "execution_not_terminal",
                "message": "执行未收口(queued/running),不可删除;"
                          "待收口或先取消",
            },
        )
    # 审计要的坐标删前取:整单删除之后,这条执行是什么就查不到了
    trail, status_at_delete = _execution_trail(ex), ex.status
    await execution_store.delete_execution(session, ex)
    await _audit_trail(session, user, "execution.delete", trail,
                       {"status": status_at_delete})


# ── rerun(同配置重跑,执行设计 §3.4/§3.5)───────────────────────

async def _audit_rerun(
    session: AsyncSession, user, source: Execution, execution_id: int,
) -> None:
    """重跑留痕:重跑是另一次发起,记「从哪条重跑出哪条」。"""
    await _audit_execution(session, user, "execution.rerun", source,
                           {"rerun_as": execution_id})


async def _rerun_integration(
        ex: Execution, user, session) -> JSONResponse:
    """Integration 执行的重跑分流(UPC 3B):走手动触发同律 —— 按当前
    持有人的订阅当前确认值与当前配置绑定重新解析(重确认之后重跑旧执行
    不触发指纹失配;改绑配置之后重跑旧执行用的是新绑定),返回 202 +
    executionId,不回放原执行冻结快照。"""
    from ..models.integration_subscription import IntegrationSubscription
    from ..models.integration_task import IntegrationTask
    from ..services import execution_queue, integration_dispatch
    if ex.template_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "rerun_unsupported",
                    "message": "该执行不挂集成模板,不能按 Integration 重跑"})
    tpl = await session.get(IntegrationTask, ex.template_id)
    if tpl is None or tpl.removed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": "功能不存在"})
    sub = (await session.execute(
        select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tpl.id,
            IntegrationSubscription.holder_id == user.id))).scalar_one_or_none()
    if sub is None or not sub.consent_fingerprint:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "subscription_required",
                    "message": "尚未订阅该任务(或尚未完成确认),"
                               "请先订阅确认后再执行"})
    # 重跑 = 再发起一次执行:上界是表 C 的 ``execute``,读模板**当前所在的
    # 项目**(与能力位的登记同一条,授权体系切片 2b ⑥)。项目不在 active →
    # 409(扩张动作;此前停在认领的「订阅正在执行中」);调用人对它没有发起
    # 执行的关系(私有空间属主 ∨ 普通项目成员;公共模板不派发,AC-50)→ 403。
    # 此前这两样都不判:模板迁去公共库之后,残留的已确认订阅照样认领
    from ..models.project import Project
    from ._ownership import run_relation

    proj = (await session.get(Project, tpl.project_id)
            if tpl.project_id is not None else None)
    if proj is None or proj.status != Project.STATUS_ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "project_not_active",
                "message": (f"项目状态为 {proj.status if proj else '已删除'},"
                            "禁止重跑(§13.1)"),
            })
    if not await run_relation(session, user, project_id=tpl.project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "not_owner",
                "message": "只有模板所在项目的成员(或私有空间属主)能重跑该任务",
            })
    try:
        execution_id = await integration_dispatch.claim_manual(session, sub)
    except integration_dispatch.IntegrationClaimError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": e.code, "message": e.message}) from None
    await _audit_rerun(session, user, ex, execution_id)
    execution_queue.ensure_workers()
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={
        "executionId": execution_id})


@router.post("/{execution_id}/rerun", response_model=RunResponse,
             status_code=status.HTTP_201_CREATED)
async def rerun_execution(
    ex: ReadableExecution,
    user: CurrentUser,
    session: DbSession,
) -> RunResponse:
    """按 ``config_json`` 里的完整配方重建一次发起(设计 §3.4:配方已存,
    重建即可)。语义与 ``POST /api/runs`` 完全同链(dispatch_run):同样过
    owner 闸、总量闸、数据集存在性 — 场景已删 / 数据集已删 / 方案参数
    越界分别 404/409,与新鲜发起一致。

    3C(§13.2)双权:历史读权(ReadableExecution,原 owner 闸退役)
    + 实际目标的当前执行权(can_run_scenario ∧ 场景所在项目 active
    —— 归档/删除态/删除后禁止回放,撤权成员两权皆失)。

    重跑是**新的一次独立发起**:不带原单批次键(原批归并视图不被新单
    混入),也不带 judgeDegraded 等上次运行的审计标记(那些描述上一次,
    不描述这一次)。注入条目 id 随配方一并重放(dispatch 侧悬空 skip 兜
    底 — 上次以后条目被删的重跑会少注入,JSONL/告警可见)。

    UPC 3B rerun 分流:Integration 执行不走 config 重放 —— 等同手动
    触发(202 + executionId),用**订阅当前确认值与当前配置绑定**重新
    解析并照常比较指纹(冻结设计 §11.5:每次派发均比较指纹),不沿用
    原执行冻结的配置与同意;改绑配置之后重跑旧执行用的是新绑定。
    """
    _source_type = ex.source_type
    if _source_type == "integration_subscription":
        return await _rerun_integration(ex, user, session)
    # 重构方案:不挂真实场景的执行不按 config 重放(否则会只重跑第一个
    # 场景)。判定拆两问(§3.2):守卫问「是否挂在真实场景上」
    # (is_scenario_backed);409 的错误码与 Suite 链接是 suite 来源
    # 专属 —— 其他非场景来源(ad_hoc 等)走通用错误码,不吃 Suite
    # 链接(带 suiteId: null 的链接是错页)。
    if not is_scenario_backed(_source_type):
        if _source_type == "suite":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "suite_graph_rerun_unsupported",
                    "message": "Suite 编排执行不能按配方重放,请重新运行该 Suite",
                    "suiteId": ex.suite_id,
                    "link": f"/suites/{ex.suite_id}"})
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "rerun_unsupported",
                "message": "该执行形态不支持按配方重放"})
    # 快照 → 回放输入只有一个读取入口(Runner 拆分 S4):哪些键回放、各键
    # 怎么回放(旧行缺键的回落、入站参数的剥离、运行选项的平铺映射、
    # 退役绑定的剥离)只在 run_replay.replay_of 里写一遍;此前路由函数
    # 自己逐键读 config_json。
    replay = run_replay.replay_of(ex.config_json)
    req = RunRequest(scenarioId=ex.scenario_id, **replay.request)
    scen = await scenario_store.get_row(session, ex.scenario_id)
    if scen is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "scenario_not_found",
                "message": f"scenario not found: {ex.scenario_id}",
            },
        )
    # §8.2:rerun 的场景检查 ensure_owner → can_run_scenario(§7.6:
    # 被分享人可 rerun 自己发起的执行;历史读权闸由 ReadableExecution 承担)。
    # §13.2:回放的目标执行权含项目态 —— 归档起禁止新执行,删除态/
    # 物理删除同拒(与 zone 创建门同形 409 project_not_active)。先于
    # can_run_scenario 判:归档/死项目给出精确错误码而非笼统 not_owner。
    from ..models.project import Project
    target_proj = await session.get(Project, scen.project_id)
    if target_proj is None or target_proj.status != Project.STATUS_ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "project_not_active",
                "message": (f"项目状态为 {target_proj.status if target_proj else '已删除'},"
                            "禁止回放(§13.1)"),
            })
    from ._ownership import can_run_scenario
    if not await can_run_scenario(
            session, user, scenario_id=scen.scenario_id,
            owner_id=scen.owner_id, project_id=scen.project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "not_owner",
                "message": ("only the scenario's owner (or admin, or a "
                            "share reference) can run this scenario"),
            })
    try:
        # 分层④(执行配置终值)与 §8.2(环境快照)的回放:分叉(哪些旧行
        # 回落默认链解析)在 run_replay.replay_of 里,这里只往下传。
        # fresh_launch=False(2026-12-17 第六份评审):重跑不套新鲜发起的
        # 严格读取 —— 首发用的方案后来被删,照旧按 resolve_for_run 的回落
        # 重跑(新鲜发起读不到显式方案是 404,不回落)。
        out = await run_dispatcher.dispatch_run(
            session, user_id=user.id, req=req, preloaded_scenario=scen,
            exec_replay=replay.exec_replay, env_replay=replay.env_replay,
            fresh_launch=False,
        )
        await _audit_rerun(session, user, ex, out.execution_id)
        return out
    except NotFound as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": e.code, "message": e.message},
        )
    except Conflict as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": e.code, "message": e.message},
        )


# ── cancel ──────────────────────────────────────────────────────
@router.post("/{execution_id}/cancel", response_model=ExecutionOut)
async def cancel_execution(
    ex: VisibleExecution,
    session: DbSession,
    principal: PrincipalIn,
) -> ExecutionOut:
    """C11 协作式取消：写 execution_jobs.cancel_requested 位。

    资格(授权体系实现方案 §4.6,切片 1g-③)由
    :func:`execution_access.require_execution_action` 判,写点的锁也在那里取:
    个人域(入站临时调用)= 发起人本人或发起的那枚令牌(D25:
    ``execution.token_id == 当前令牌``);项目域 = 表 C 的 ``execution.cancel``
    (项目管理员,或发起人本人的成员;D5)。不可见 / 定位失败 / 项目在删除
    流程中 404,可见但无资格 403。取消后照常回调 ``execution.finished
    (status=canceled)``。

    可取消态 = queued | running（worker 在任务起点/行边界消费 DB 位，
    收敛为 canceled）；无活任务（job 终态或无 job 行——重启僵尸）的
    queued/running 立即终态化。终态单 409。server 链的在飞 run 由
    worker 侧 cancel 端点协作收口（步骤边界生效）。

    graph(Suite 编排 / ``POST /api/runs`` 带 graph;单元级取消方案 2026-11-02
    + §6「可」项能力门禁 2026-11-03):
    写取消位后由 ``_fanout_graph`` 下发单元级取消 —— server 链向执行器发
    ``cancel(scope=unit)``、legacy 链写 ``--cancel-file`` 信号文件 —— 在飞
    单元跑完、未启动主体记 cancelled、after 照常,最终 canceled;
    主体已全部启动则按真实结果收口并留 ``config.cancelIgnored``。
    **无单元级取消能力**的 graph 已认领(job running)仍 409
    ``not_cancelable`` —— 能力位 ``job payload["unit_cancel"]`` 由 spawn 期
    探测(server 链读 healthz cancel_scopes,旧执行器空能力;legacy 链读
    本地 gimbal FEATURES,GIMBAL_BIN 外部安装保守 False);按 job 状态而非
    执行状态判断(物化窗口执行仍 queued)。job 仍
    queued 的 graph 两条链都照常取消。
    """
    await execution_access.require_execution_action(session, principal, ex, "cancel")
    if ex.status not in (STATUS_QUEUED, STATUS_RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "not_cancelable",
                "message": f"execution already {ex.status}",
            },
        )
    if ex.id in await execution_store.uncancelable_graph_ids(session, [ex.id]):
        # 文案按链/能力位区分(§6「可」项):legacy 无通道 vs server 旧执行器
        payload = (await execution_store.graph_job_payload(session, ex.id)) or {}
        if (payload.get("chain") or "legacy") == "server":
            message = ("执行器版本过低(不支持单元级取消 cancel scope=unit),"
                       "已认领的编排执行不可中途取消;请先升级执行器,"
                       "排队中的可取消")
        else:
            message = ("legacy 链的编排执行(graph)不支持中途取消:取消位"
                       "不会被消费,执行会跑完并按结果收口;排队中的可取消")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "not_cancelable", "message": message},
        )
    # 审计要的「取消时的状态」在收口之前取:僵尸单下面会立即终态化
    status_at_cancel = ex.status
    live = await run_dispatcher.request_cancel(session, ex.id)
    # 单元级取消方案 P4 顺带修:此前取消位只 execute 不 commit,DB 位从未
    # 落库,全靠进程内 _cancel_hint 快速通道兜着(单进程下无感;重启/多实例
    # 即丢,cancel_requested 投影也读不到)。
    #
    # UPC 3B:Integration 执行改经统一取消入口 —— 已 accepted 的同事务
    # 登记 cancellation outbox(投递协作取消);任务不在队列的已签发未
    # 登记 unknown_outcome 的同事务回队,由 worker 按键收口;无签发标记
    # 且无活任务的走带订阅状态的终态事务。对已签发 Execution 一律不写
    # 终态 —— 终态由 worker 消费实际结束写入。
    if ex.source_type == "integration_subscription":
        from ..services import integration_dispatch
        out = await integration_dispatch.request_execution_cancel(
            session, ex.id, source="user",
            snapshot={"via": "execution_cancel_endpoint"})
        live = bool(out.get("cancel_requested") or out.get("requeued"))
        if not live and not out.get("accepted") and not ex.launch_id:
            # 无签发标记、无活任务:按 canceled 收口(带订阅状态),
            # 不留半程 running 订阅
            await integration_dispatch.finalize_execution(
                run_dispatcher.session_factory, ex.id,
                run_status="canceled",
                error="取消请求先于派发,零业务 run",
                cancel_source="user")
            await session.refresh(ex)
        await session.commit()
    else:
        await session.commit()
        if not live:
            # N2:无活任务(job 终态或无 job 行)的僵尸单也走唯一终态迁移
            # (原子守卫;取消不发通知,与另两处 canceled 收口同口径);
            # P0-3.2:改带重试版(写失败重试一次)
            await run_dispatcher.transition_with_retry(
                run_dispatcher.session_factory, ex.id, STATUS_CANCELED)
            await session.refresh(ex)
    from ..services import audit as audit_svc
    await audit_svc.record_inbound(session, principal, "inbound.run", detail={
        "fn": "cancel", "execution": ex.id})
    if not principal.is_token:
        # JWT 取消此前没有审计(授权体系切片 2e)。令牌通道只记上面那条
        # inbound.run —— 两个通道各一条,不重复
        await _audit_execution(session, principal.user, "execution.cancel", ex,
                               {"status_at_cancel": status_at_cancel})
    disp = await execution_store.scenario_display_map(
        session, principal.user, [ex.scenario_id])
    # 取消位已写(live)→ 响应即呈「取消中」+ 说明文案(等在飞单元还是当前行,
    # 前端 toast 原样显示);僵尸单已终态化,无取消中态
    forms = (await execution_store.active_job_forms(session, [ex.id])
             if live else {})
    caps = (await execution_access.action_capabilities(session, principal, [ex]))[ex.id]
    return execution_store.execution_out(
        ex, cancel_requested=bool(live),
        job_form=forms.get(ex.id, "cases"),
        capabilities=ExecutionCapabilities(**caps),
        **execution_store.display_kwargs(ex, disp))


# ── C6(P3-04):调试台代理(执行器 token 不出后端)────────────────

# W20(B-5):手写镜像退役 —— 字段形状生成自执行器 DebugCommand 快照
# (app/schemas/_debug_command.py,gen_m2 dbgcmd 目标;write/patch 成对
# 红线是行为语义,生成物内手写子类补回,gimbal server_debug 422 兜底)。
DebugCommandIn = DebugCommand


class DebugCommandOut(BaseModel):
    accepted: bool
    output: list[str] = Field(default_factory=list)


def _debug_ctx(ex: Execution) -> dict:
    ctx = run_dispatcher.debug_sessions.get(ex.id)
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "no_debug_session",
                    "message": "execution is not an active debug run"},
        )
    return ctx


@router.get("/{execution_id}/debug")
async def debug_session_info(ex: OwnedExecution) -> dict:
    """调试会话元信息（前端据此渲染调试台入口与命令可用态）。"""
    ctx = run_dispatcher.debug_sessions.get(ex.id)
    return {"executionId": ex.id, "status": ex.status,
            "active": ctx is not None,
            "runId": (ctx or {}).get("session").run_id
            if ctx is not None else None}


@router.get("/{execution_id}/debug/output")
async def debug_session_output(ex: OwnedExecution) -> dict:
    """取回（并清空）调试会话输出（暂停提示等）；前端轮询。"""
    ctx = _debug_ctx(ex)
    session = ctx["session"]
    return {"output": await session.debug_output()}


@router.post("/{execution_id}/debug/command", response_model=DebugCommandOut)
async def debug_session_command(
    ex: OwnedExecution, body: DebugCommandIn,
) -> DebugCommandOut:
    """代理结构化调试命令（N6：与引擎 DebugCommand 同形）。"""
    ctx = _debug_ctx(ex)
    session = ctx["session"]
    result = await session.debug_command(body.model_dump(mode="json"))
    return DebugCommandOut(accepted=bool(result.get("accepted")),
                           output=list(result.get("output") or []))
