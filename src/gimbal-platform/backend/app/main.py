"""FastAPI app factory.

Exposes ``create_app()`` for tests + ASGI servers, plus a ``uvicorn``-friendly
``app`` module-level instance.  Wires CORS, the lifespan that runs ``init_db``
on startup, and the V3 router set (auth/scenarios/runs/executions/…).
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from sqlalchemy import text as sa_text

from .core.config import settings
from .routers import (
    account_combos,
    activity,
    adaptations,
    admin,
    asset_packages,
    auth,
    auth_sessions,
    authz_board,
    carry,
    catalog,
    constants,
    data_sets,
    deployments,
    endpoint_catalog,
    environments,
    exec_configs,
    executions,
    generator_catalog,
    integration,
    notifications,
    project_credentials,
    project_join_requests,
    project_promotions,
    project_scoped,
    project_tokens,
    projects,
    query_views,
    run_precheck,
    run_schemes,
    runs,
    scenario_filter_groups,
    scenarios,
    service_aliases,
    service_profile,
    services,
    shares,
    strategy_catalog,
    suites,
    user_preferences,
    users,
    webhook_deliveries,
)
from .routers.report_definitions import router as report_definitions_router


def check_crypto_secrets() -> None:
    """持久化密钥前置校验(与 DATABASE_URL 必填同级)。

    JWT_SECRET / FERNET_KEY 未配置时 settings 会生成**仅本进程有效**的
    随机密钥 —— 重启即使全部会话失效、全部 Fernet 密文(凭证池/平台凭
    证)不可解密,且不可恢复。服务进程默认拒绝以临时密钥启动;仅当
    ``ALLOW_EPHEMERAL_SECRETS=1``(测试/一次性本地环境)时降级为告警。
    """
    missing = [name for name, eph in (
        ("JWT_SECRET", settings.JWT_SECRET_EPHEMERAL),
        ("FERNET_KEY", settings.FERNET_KEY_EPHEMERAL)) if eph]
    if not missing:
        return
    if not settings.ALLOW_EPHEMERAL_SECRETS:
        raise RuntimeError(
            f"secrets_missing: {', '.join(missing)} 未配置 —— 临时随机密钥会在"
            "重启后使全部会话失效、全部已存凭证不可解密。请在 backend/.env "
            "配置并与库备份同级保管;仅测试/一次性环境可设 "
            "ALLOW_EPHEMERAL_SECRETS=1 放行")
    logger.warning(
        "{} 未配置 —— 本进程使用临时随机密钥(ALLOW_EPHEMERAL_SECRETS=1)。"
        "重启后全部会话失效、已存 Fernet 密文不可解密", ", ".join(missing))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: run schema policy (alembic 启动分叉,create_all 退役)
    and warn on ephemeral crypto secrets.
    Shutdown: drain in-flight dispatches and close the shared Plate /
    Gimbal httpx clients."""
    # 密钥前置:放在建库/迁移之前,缺密钥的进程不触碰库。
    check_crypto_secrets()
    from .core import db as db_module
    from .core.migrations import ensure_schema
    await ensure_schema(db_module.engine.url.render_as_string(hide_password=False))
    # user_stars 吸收 data/stars.json(一次性,幂等:吸收后改名)
    try:
        from .services.user_stars import absorb_legacy_stars

        async with db_module.SessionLocal() as session:
            await absorb_legacy_stars(session)
    except Exception as e:  # noqa: BLE001  吸收失败不阻塞启动
        logger.warning("lifespan: legacy stars absorb failed: {}", e)
    # (runSchemes → composer_run_schemes 一次性迁移已随阶段④清理下线 —
    #  迁移窗口已过,方案读写唯一面是 /run-schemes CRUD。)
    from .services import plate_client as plate_client_module
    from .services.run_dispatcher import (
        drain_in_flight_dispatches,
        reset_shutdown_state,
        startup_recovery,
    )

    # Same-process app reuse (tests) needs the shutdown flag cleared,
    # or dispatches silently skip their fan-out.
    reset_shutdown_state()
    # DB 门在 core/db.py import 期(PG-only,ADR-0003 #18):非
    # postgresql URL/空值在引擎构造即 RuntimeError 指路 .env ——
    # 到达 lifespan 的进程必然已持 PG 引擎,此处不再重复检查。
    # 重启后把丢失 _fanout 的 queued 僵尸单收敛为 failed。
    try:
        n_stale, _swept = await startup_recovery()
        if n_stale:
            logger.warning("lifespan: reconciled {} stale execution(s)", n_stale)
    except Exception as e:  # noqa: BLE001
        logger.error("lifespan: startup recovery failed: {}", e)
    # UPC 3B 启动顺序:先处置旧实例、确认进程退出后才换代,并收口它们
    # 名下的执行 —— 处置完才启动 Integration worker 池并开放调度;重启
    # 前已签发的执行全部按 interrupted 收口,订阅按正常恢复规则重算 due。
    try:
        from .services import executor_registry, integration_dispatch
        async with db_module.SessionLocal() as session:
            disposed = await executor_registry.dispose_foreign_instances(session)
            await session.commit()
        for row in disposed:
            n = await integration_dispatch.closeout_stale_instance_executions(
                db_module.SessionLocal, row.id)
            if n:
                logger.warning(
                    "lifespan: 实例 {} epoch={} 换代收口 {} 条执行",
                    row.instance_id, row.epoch, n)
    except Exception as e:  # noqa: BLE001
        logger.error("lifespan: 旧执行器实例处置失败: {}", e)
    # 启动执行队列 worker(场景/graph 池 + Integration 独立池;POST
    # /api/runs 只入队,worker 经 FOR UPDATE SKIP LOCKED 认领驱动执行
    # ——重启后 queued 任务继续跑)。
    try:
        from .services import execution_queue
        execution_queue.reset_worker_state()
        execution_queue.start_workers()
    except Exception as e:  # noqa: BLE001
        logger.error("lifespan: execution queue workers failed to start: {}", e)
    # 协作取消投递循环(UPC 3B:租约 CAS 认领 + 退避重试)
    try:
        from .services import integration_dispatch
        integration_dispatch.start_cancellation_worker()
    except Exception as e:  # noqa: BLE001
        logger.error("lifespan: cancellation worker failed to start: {}", e)
    # 外部系统集成:后台任务注册表(草稿巡检并入)+ 集成
    # 调度循环 + 保留期维护 —— 注册集中在 register_background_tasks
    from .services import background_tasks
    register_background_tasks()
    background_tasks.start_all()
    # 回调投递循环(webhook 设计 v3 §5.2)—— 独立任务而非注册表
    # (10s 周期 + 写行提交后的事件立即唤醒;注册表的 sleep 间隔切不开)。
    from .services import webhook_outbox
    webhook_outbox.start_worker()
    try:
        yield
    finally:
        webhook_outbox.stop_worker()
        background_tasks.stop_all()
        # 协作取消投递循环(UPC 3B)
        try:
            from .services import integration_dispatch
            integration_dispatch.stop_cancellation_worker()
        except Exception as e:  # noqa: BLE001
            logger.debug("lifespan: cancellation worker stop raised {}", e)
        # 优雅停止 worker(当前任务回队;等收口后清 plate 客户端)。
        n_dispatched = await drain_in_flight_dispatches()
        if n_dispatched:
            logger.info("lifespan: drained {} in-flight dispatcher(s)", n_dispatched)
        # 集成半常驻通道收口
        try:
            from .services.integration_runner import channels as _ich
            await _ich.close_all()
        except Exception as e:  # noqa: BLE001
            logger.debug("lifespan: integration channels close raised {}", e)
        # Close the shared Plate httpx client (graceful socket close).
        try:
            await plate_client_module.aclose()
        except Exception as e:  # noqa: BLE001
            logger.debug("lifespan: plate_client.aclose raised {}", e)


def register_background_tasks() -> None:
    """lifespan 的后台周期任务注册(可单测:注册表即契约)。"""
    from .services import background_tasks
    from .services.integration_runner import scheduler_tick
    from .services.run_dispatcher import (
        periodic_reconcile_once,
        run_retention_maintenance,
    )

    async def _draft_sweep_once() -> None:
        from .services.suite_maintenance import sweep_stale_drafts
        n = await sweep_stale_drafts()
        if n:
            logger.info("draft sweeper: removed {} stale draft(s)", n)

    background_tasks.register("draft-sweeper", 3600, _draft_sweep_once)
    # 集成调度循环(15s:半常驻通道收口(未消费 run 不回收)→ 墙钟登记
    # → 短持锁认领到期实例入队;执行由 Integration worker 池驱动)
    background_tasks.register("integration-scheduler", 15, scheduler_tick)
    # UPC 3B:任务租约的周期 sweep —— 先只覆盖 Integration 任务(场景
    # 任务的任务体尚未按 attempt 围栏,扩围前置见计划);回队/失败 UPDATE
    # 带 status 与 heartbeat_at 条件,已续租或已完成的任务不被改回队列。
    async def _integration_sweep_once() -> None:
        from .core import db as db_module
        from .services import execution_queue as _eq
        async with db_module.SessionLocal() as session:
            n = await _eq.sweep_stale(session, kinds=("integration",))
            await session.commit()
        if n:
            logger.info("integration sweep: requeued {} stale job(s)", n)
    background_tasks.register(
        "integration-sweep",
        max(10, int(getattr(settings, "EXEC_SWEEP_INTERVAL_S", 30))),
        _integration_sweep_once)
    # 保留期维护:事件面分批清扫 + case 案卷
    # (含明文凭证)+ 按日 JSONL —— 此前事件面零调用点、case 仅启动期一次
    background_tasks.register(
        "retention-maintenance",
        max(60, settings.RETENTION_MAINTENANCE_INTERVAL_S),
        run_retention_maintenance)
    # 周期对账(webhook 设计 v3):僵尸执行(job 已终态/不存在
    # 而执行仍 queued/running)每 5 分钟收口一次,宽限 10 分钟内的单
    # 不动 —— 启动期对账不再是唯一兜底,卡住的执行最迟 ≈15 分钟有终态
    background_tasks.register(
        "execution-reconcile",
        max(30, settings.EXEC_RECONCILE_INTERVAL_S),
        periodic_reconcile_once)
    # 项目删除管线(0076,计划 §切片 4):deleting / delete_failed 项目的
    # 到期步骤推进(断点守卫 + 实态对账,恢复幂等)—— 入口内联推进是
    # 快路径,本循环是崩溃恢复与 DeleteFailed 重试的唯一驱动
    async def _project_disposal_once() -> None:
        from .services.project_disposal import disposal_tick_once
        n = await disposal_tick_once()
        if n:
            logger.debug("project-disposal: advanced {} project(s)", n)
    background_tasks.register("project-disposal", 10, _project_disposal_once)


def create_app() -> FastAPI:
    """Build a fresh FastAPI app.  Safe to call multiple times (e.g. in tests)."""
    app = FastAPI(title="Gimbal Platform", version="0.1.0", lifespan=lifespan)

    # ── CORS ─────────────────────────────────────────────────────
    # Origins come from .env (CORS_ORIGINS, comma-separated); the
    # Vite dev server (5173) is allowed by default.  JWT rides the
    # Authorization header, not cookies, so ``allow_credentials`` is
    # kept False — Starlette rejects ``origins=["*"]`` together with
    # ``credentials=True`` and we never need cookie-mode CORS here.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router, prefix="/api")
    app.include_router(auth_sessions.router, prefix="/api")
    app.include_router(executions.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    # New V3 composer routers (registered in order so static suffixes
    # precede ``/{id}`` catch-alls).
    app.include_router(runs.router, prefix="/api")
    # 执行器预检(执行设计 §1.6):失效判定的服务端唯一实现入口
    app.include_router(run_precheck.router, prefix="/api")
    app.include_router(data_sets.router, prefix="/api")
    # Dataset-create lives on a scenario-nested path but in the
    # data_sets module; register BEFORE scenarios' /{scenario_id}
    # catch-all.
    app.include_router(data_sets.create_router, prefix="/api")
    # 权限域:suite 成员层(lookup_router 挂 /scenarios/{id}/suites,
    # 必须先于 scenarios 的 /{scenario_id} catch-all 注册)
    app.include_router(suites.router, prefix="/api")
    app.include_router(suites.lookup_router, prefix="/api")
    app.include_router(shares.router, prefix="/api")
    app.include_router(endpoint_catalog.router, prefix="/api")
    app.include_router(strategy_catalog.router, prefix="/api")
    app.include_router(constants.router, prefix="/api")
    app.include_router(projects.router, prefix="/api")
    # 私有空间与协作项目补全 · 切片 3:加入入口 / 我的申请 / 撤回(项目门之外)
    # 与加入申请的裁决面(member.manage);紧跟 projects,先于作用域薄路由
    app.include_router(project_join_requests.router, prefix="/api")
    # 切片 7(D6):项目作用域 API —— 唯一正式契约的项目薄路由
    # (scenarios/suites/exec-configs/carry/integration-tasks/
    #  report-definitions;被替代全局面清单见台账 §3.41)
    app.include_router(project_scoped.router, prefix="/api")
    # 提升流程(加入项目 / 加入申请)
    app.include_router(project_promotions.router, prefix="/api")
    # M2a S8:项目凭证(项目管理员维护,成员选用不见明文)
    app.include_router(project_credentials.router, prefix="/api")
    app.include_router(project_tokens.router, prefix="/api")
    # UPC M2:账户组合(§5/§9 项目作用域资源;方案绑定经 run-schemes)
    app.include_router(account_combos.router, prefix="/api")
    # UPC M2:场景资产包(§14.2;须在 scenarios catch-all 之前注册)
    app.include_router(asset_packages.router, prefix="/api")
    app.include_router(generator_catalog.router, prefix="/api")
    app.include_router(adaptations.router, prefix="/api")
    # 通知中心:三接口 + 偏好 + 公告
    app.include_router(notifications.router, prefix="/api")
    # 外部系统集成:功能(模板/实例)+ 批量卡片 + 平台凭证
    app.include_router(integration.router, prefix="/api")
    # 用户偏好通用读写(工作台布局/常驻席/时间线配色 → user_prefs)
    app.include_router(user_preferences.router, prefix="/api")
    app.include_router(carry.router, prefix="/api")
    # query-views rows 路由:注册在 scenarios 之前只为维持既有稳定注册
    # 序(scenarios prefix 是 /scenarios,与 /query-views 无实际路由
    # 冲突)。
    app.include_router(query_views.router, prefix="/api")
    # 服务画像(热力网格 + 线索板 + 自建卡):纯读派生层 + 作者权限的卡片写面
    app.include_router(service_profile.router, prefix="/api")
    app.include_router(service_profile.board_router, prefix="/api")
    app.include_router(service_profile.cards_router, prefix="/api")
    # 服务别名基础层(§4.1):读全员 / 写 admin;读侧挂 carry/凭证两条解析链
    app.include_router(service_aliases.router, prefix="/api")
    # 服务级元数据(服务注册页「说明」列):读全员 / 写 Admin+(ops.write)
    app.include_router(services.router, prefix="/api")
    # 回调投递排查面(webhook 设计 v3)
    app.include_router(webhook_deliveries.router, prefix="/api")
    # 访问令牌(webhook v4 §5.1)
    from .routers import access_tokens
    app.include_router(access_tokens.router, prefix="/api")
    from .routers import me
    app.include_router(me.router, prefix="/api")
    app.include_router(environments.router, prefix="/api")
    # 执行配置(执行配置分层①:个人面,user scope 行)
    app.include_router(exec_configs.router, prefix="/api")
    # 部署表((基础服务, 环境) → 地址)
    app.include_router(deployments.router, prefix="/api")
    # 服务目录聚合:plate 目录代理 + 30s TTL,前端三处收编
    app.include_router(catalog.router, prefix="/api")
    # 活动时间线服务端合流:三源一次请求
    app.include_router(activity.router, prefix="/api")
    # 审计日志查询(admin only;授权体系第 3 期起带流水筛选与导出)
    app.include_router(admin.router, prefix="/api")
    # 授权看板只读(授权体系第 3 期):角色能力参照、用户 / 项目授权画像。
    # 与用户管理同一能力门(users.manage)
    app.include_router(authz_board.router, prefix="/api")
    # run-schemes CRUD lives on scenario-nested paths; register BEFORE
    # scenarios' /{scenario_id} catch-all.
    app.include_router(run_schemes.router, prefix="/api")
    # 场景库筛选分组(存 user_prefs,零迁移):命名的搜索/筛选条件入口
    app.include_router(scenario_filter_groups.router, prefix="/api")
    app.include_router(scenarios.router, prefix="/api")  # MUST be last — has /{scenario_id}
    app.include_router(report_definitions_router, prefix="/api")

    @app.get("/api/health")
    async def health() -> dict:
        """存活探针(P1-2,评审 2026-12-31)。

        修前恒 ``{"status": "ok"}``——worker 池/取消循环起不来时
        (lifespan 里 ``except → logger.error`` 后照常起服)服务看起来
        完全健康,入队的执行无人消费。修后带四项轻量探针:

        * database — 短会话 ``SELECT 1``(1s 超时,best-effort);
        * execWorkers / integrationWorkers — execution_queue 两池
          存活任务数(同事件循环;池未启用 = 0 不是故障,只有
          「起过但全死了」才 degraded —— 用 stop 起停判断不可靠,
          这里只如实报数,判 degraded 交给 database 与 cancelWorker);
        * cancelWorker — 取消投递循环存活(未启用同样只报 False
          不降级,与 worker 池同口径)。

        响应恒 200(runbook 各轮冒烟口径不变);任一**硬探针**
        (database)失败 → ``status: "degraded"`` 并在 checks 点名。
        """
        return await _health_body()

    return app


async def _db_probe() -> None:
    """DB 探针:开短会话跑 SELECT 1。独立函数便于测试注入故障。"""
    from .core import db as db_module

    async with asyncio.timeout(1.0):
        async with db_module.SessionLocal() as session:
            await session.execute(sa_text("SELECT 1"))


async def _health_body() -> dict:
    from .services import execution_queue as eq
    from .services import integration_dispatch as idisp

    db_ok = True
    try:
        await _db_probe()
    except Exception:  # noqa: BLE001 — 探针best-effort,点名不放大
        db_ok = False

    try:
        loop = asyncio.get_running_loop()
        live = eq._live_workers_on_loop(loop)
    except Exception:  # noqa: BLE001
        live = set()
    exec_workers = sum(
        1 for t in live if (t.get_name() or "").startswith("exec-worker"))
    integration_workers = sum(
        1 for t in live if (t.get_name() or "").startswith("integration-worker"))
    cancel_task = getattr(idisp, "_cancellation_worker", None)
    cancel_alive = bool(cancel_task is not None and not cancel_task.done())

    return {
        "status": "ok" if db_ok else "degraded",
        "checks": {
            "database": db_ok,
            "execWorkers": exec_workers,
            "integrationWorkers": integration_workers,
            "cancelWorker": cancel_alive,
        },
    }


# Module-level instance for ``uvicorn app.main:app`` style runners.
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)

