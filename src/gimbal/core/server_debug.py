"""core/server_debug.py — 异步 run + 调试会话 + SSE 事件流（v2.1 批次 E）。

挂在 create_app 产出的 FastAPI 应用上（server.py 调 register_debug_endpoints）：

  POST /runs                异步启动（单 run；立即返回 runId；C12 起支持
                            n_runs/parallel 乘法参数与 POST cancel；UPC 3B
                            起支持 executionId 按键去重）
  GET  /runs/{id}           状态与摘要（UPC 3B 起与 POST /runs 同一条鉴权）
  POST /runs/{id}/debug     调试命令（N6 结构化 DebugCommand：
                            continue/step/abort/read/write/patch/retry/skip）
  POST /runs/{id}/cancel    协作取消（C12：置位外层取消事件，步骤边界/
                            未启动单元生效；平台取消链的执行器侧端点）
  GET  /runs/{id}/events    SSE 事件流（id=序号；批次 F 补 Last-Event-ID 续传）
  GET  /runs/key/{execId}   按键查询（UPC 3B 执行器按键状态机）
  POST /runs/key/{execId}/seal 按键封口（幂等；未注册键写入已封口）

鉴权（S-6 + UPC 3B）：
  - POST /runs、GET /runs/{id}、按键查询/封口：GIMBAL_SERVER_TOKEN 已配置
    → Bearer/X-Gimbal-Token 匹配（401）；未配置 → 仅回环（127.0.0.1/::1/
    localhost），非回环 403。按键两端点鉴权失败 401 先于任何状态读写
    （不进 reg_lock、不读状态、不写封口标记）。
  - debug / cancel / events 端点：要求 GIMBAL_SERVER_TOKEN 已配置且匹配（403/401）。
  - debug 请求校验：目标必须单单元（与 CLI --debug 同一条校验），否则 422。
注册表回收（S-6）：run 终态后 _REAP_TTL_SEC（默认 600s）由后台 Timer
回收条目（GET /runs/{id} 此后 404）。

执行器按键状态机（UPC 3B「认领、派发与恢复」server 契约，随 0.2.0 发布）：
  - 键索引 ``key_index``（键 → {state, run_id, fingerprint, summary,
    debugEnabled}）是执行器进程内关于派发的唯一记录，保留到进程退出；
    600 秒回收只回收注册表条目与事件缓冲，**不删键索引** —— 否则按键
    查询会把跑完的 run 当成未注册，同键重发就产生第二个业务 run。
  - 每键两条单向迁移：未注册 → 运行中 → 已结束；未注册 → 已封口。无回退，
    无「已登记未分配 runId」中间态 —— 登记在 reg_lock 临界区内一次完成
    判定与分配（先校验后登记：鉴权与 M2/target/options 语义校验都在锁外，
    校验失败键保持未注册）。
  - run 收口只有 ``_finalize_run`` 一个函数：reg_lock 内一次写完键索引
    （状态+终态摘要）、注册表条目（状态+错误）、600 秒回收定时三处；正常
    结束、执行异常、登记后线程启动前的异常都经它。
  - 终态摘要有界、不含秘密与自由文本：结束状态三种（success/failed/
    cancelled）+ exit code 与计数 + 错误码 + run.finished 事件 data 原文的
    sha256；details/outputs/步骤/日志只进 SSE 与执行器日志。
  - 登记之后到线程成功启动之间的全部代码在同一异常保护里：出异常经
    _finalize_run 写成已结束（错误码 run_start_failed）并返回 503 —— 只捕
    Thread.start() 不够，中间导入/构造失败的后果一样（留下没人收口的
    running 会卡死 SSE、空闲退出与容量，直到实例重启）。
  - 按键查询与封口共用一组应答：unregistered / running（附 runId）/
    finished（附 runId+终态摘要）/ closed；running 与 finished 附登记时的
    请求指纹，请求指纹与登记指纹不一致按 execution_key_conflict（409）；
    unregistered 与 closed 没有登记事实，不带指纹也不比较。封口幂等。
  - 执行器只在进程内存里记住自己的 run，run 不活过进程 —— 不支持也不
    需要跨进程续接与跨进程幂等（默认单主机子进程、单平台进程）。
"""
from __future__ import annotations

import hashlib
import threading
import time
import uuid
from typing import Any

from fastapi import Request

from gimbal.log import get_logger

logger = get_logger(__name__)


from gimbal.events.types import M2HashMismatchEvent  # noqa: E402

# 类型注解需模块级可见（FastAPI get_type_hints 按函数所在模块的全局名解析；
# server.py 在 create_app() 内延迟导入本模块，此时 server 模块已初始化完毕）
from gimbal.core.server import (  # noqa: E402
    RunsRequest, RunsCreated, SealKeyRequest, ExecutionKeyResult,
    DebugCommandRequest, DebugCommandResponse,
    CancelResponse, CancelRequest,
)

NL = chr(10)

# run 终态后的注册表/事件缓冲回收时限（S-6;测试可 patch）。
# UPC 3B:回收只删注册表条目与事件缓冲,键索引不随它删(见模块 docstring)。
_REAP_TTL_SEC = 600.0




# M2HashMismatchEvent 已移入 gimbal/events/types.py(B-6/W23:事件类型
# 定义归 events/,进 ext 事件表供报告定义检索);本模块经上方导入使用。


def _m2_generation_gate(m2_info) -> "M2HashMismatchEvent | None":
    """M2 §5.1 代际门：三档处理。

    - hash 相同 → 放行
    - hash 不同、代际相同 → 放行，返回 m2.hash_mismatch 警告事件实例
      （分开部署、版本错开但兼容——读方先升级原则）。事件**不在这里发**:
      本函数在 run 执行线程 bootstrap 之前跑,真实总线(event_bus 及其
      SSE 订阅)那时还不存在 —— 实例由调用方在总线建好、订阅挂上后
      发布,订阅方(平台 SSE/事件缓冲)才收得到。
    - 代际不同 → 409 M2_GENERATION_MISMATCH
    - 未携带 m2 信息（本地文件、开发调试）→ 不做门检查
    """
    if m2_info is None or not m2_info.hash:
        return None
    from gimbal.schema import M2_GENERATION, M2_HASH
    from fastapi import HTTPException

    if m2_info.hash == M2_HASH:
        return None
    if m2_info.generation == M2_GENERATION:
        logger.warning(
            "[M2] hash_mismatch: request={} built={} gen={} "
            "(兼容——放行,读方先升级原则)",
            m2_info.hash[:12], M2_HASH[:12], M2_GENERATION)
        # §5.1:hash 不同代际相同 → 放行 + m2.hash_mismatch 警告事件
        return M2HashMismatchEvent(
            request_hash=m2_info.hash,
            built_hash=M2_HASH,
            generation=m2_info.generation,
        )
    raise HTTPException(
        status_code=409,
        detail=f"M2_GENERATION_MISMATCH: request gen={m2_info.generation} "
               f"vs built gen={M2_GENERATION} "
               f"(hash {m2_info.hash[:12]} vs {M2_HASH[:12]})")


def register_debug_endpoints(app, cli_ctx, models=None) -> dict:
    """注册 /runs 家族端点；返回运行注册表（测试可注入/检查）。"""
    from fastapi import HTTPException, Header
    from fastapi.responses import StreamingResponse
    import os


    registry: dict[str, dict[str, Any]] = {}
    # 执行器按键索引(UPC 3B):executionId → {state, run_id, fingerprint,
    # summary, debugEnabled}。保留到进程退出;全部读写与容量判定共用
    # reg_lock(登记/查询/封口两两互斥)。
    key_index: dict[str, dict[str, Any]] = {}
    reg_lock = threading.Lock()

    # 空闲 TTL 自退(server.py 模块 docstring「进程自守卫」)的状态面:
    # 注册表 + 锁 + 最近活动时刻(run 启动/收口各刷新一次)挂 app.state,
    # _idle_should_exit 只读不写。起始值 = app 创建时刻 —— 从未被调用的
    # 执行器到点也退(spawn 而不用的泄漏同样有界)。
    app.state.runs_registry = registry
    app.state.runs_lock = reg_lock
    app.state.runs_last_activity = time.monotonic()

    def _touch_activity() -> None:
        app.state.runs_last_activity = time.monotonic()

    # ── UPC 3B 执行器按键状态机:终态摘要与唯一收口函数 ──────────────

    def _run_finished_hash(entry: dict) -> str | None:
        """run.finished 那条事件 data 原文的 sha256(有界终态摘要的一格)。

        取与 SSE ``data:`` 行完全相同的 JSON 序列化原文做哈希 —— 平台用
        事件存储里的 data 原文核对摘要哈希时两边口径一致。run 结束是唯一
        事件,倒序找第一条即命中;没有(启动失败路径)返回 None。
        """
        import json as _json
        for ev in reversed(entry["events"]):
            if ev.get("event_type") == "run.finished":
                raw = _json.dumps(ev, ensure_ascii=False, default=str)
                return hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return None

    def _cancelled_from_details(result: Any) -> bool:
        """协作取消的判定扫描(details 只用于判定,不进摘要)。

        单场景取消落在步骤行(__scenario_cancelled__ 标记,
        error_phase=cancelled),graph 取消落在单元行(status=halted/
        cancelled)—— 两种形态都查;计数里的 halted 只覆盖 graph 口
        径,单场景取消收口是 error=1、halted=0,只看计数会把取消误
        判成失败。
        """
        for d in getattr(result, "details", None) or []:
            if not isinstance(d, dict):
                continue
            if d.get("status") in ("halted", "cancelled"):
                return True
            for step in d.get("steps") or []:
                if isinstance(step, dict) and step.get("error_phase") == "cancelled":
                    return True
        return False

    def _build_summary(result: Any, *, error_code: str | None,
                       entry: dict) -> dict:
        """终态摘要(UPC 3B):定长有界,不含秘密与自由文本。

        结束状态三种:success(exit_code==0)/ cancelled(协作取消收
        尾 —— 单场景经 __scenario_cancelled__ 步骤行、graph 经
        halted/cancelled 单元行)/ failed(其余,含执行异常与启动失败
        —— 错误只记错误码,排障细节留在执行器日志)。计数沿用状态端
        点 summary 的那组字段。取消位未命中而 run 照常跑完的按实际结
        果落账(无取消标记),不因取消请求改判。
        """
        names = ("total", "passed", "failed", "skipped",
                 "halted", "blocked", "repaired", "attempts")
        if result is not None:
            exit_code = int(getattr(result, "exit_code", 0) or 0)
            counts = {n: int(getattr(result, n, 0) or 0) for n in names}
            if error_code is not None:
                status = "failed"
            elif exit_code == 0:
                status = "success"
            elif counts["halted"] or _cancelled_from_details(result):
                status = "cancelled"
            else:
                status = "failed"
        else:
            # 启动失败/执行异常:无引擎结果 —— 非零 exit + 零计数照实记
            exit_code = 1
            counts = {n: 0 for n in names}
            status = "failed"
        return {"status": status, "exitCode": exit_code, **counts,
                "errorCode": error_code,
                "finishedHash": _run_finished_hash(entry)}

    def _finalize_run(run_id: str, *, error_code: str | None = None) -> None:
        """run 的唯一收口函数(UPC 3B):reg_lock 内一次写完三处 ——
        键索引的状态与终态摘要、注册表条目(registry[runId])的状态与
        错误、600 秒后的回收定时。正常结束、执行异常、登记之后到线程
        成功启动之间的任何异常都经它,不许只写其一(分头写会分叉:状态
        端点/SSE/空闲看门狗读注册表,容量判定与按键面读键索引)。

        幂等:条目已非 running 时 no-op(503 保护段与线程 finally 竞争
        时后到者直接放过,不会二次起回收定时)。
        """
        with reg_lock:
            entry = registry.get(run_id)
            if entry is None or entry["status"] != "running":
                return
            summary = _build_summary(entry.get("result"),
                                     error_code=error_code, entry=entry)
            # 空闲 TTL:先刷时刻再置终态(顺序理由见 _watch 原注释 ——
            # 反了会开出「看门狗见 finished 但读到旧时刻」的误判窗口)
            _touch_activity()
            if error_code is not None and entry.get("error") is None:
                entry["error"] = error_code
            entry["status"] = "finished"
            key = entry.get("key")
            if key is not None:
                kent = key_index.get(key)
                if (kent is not None and kent.get("run_id") == run_id
                        and kent["state"] == "running"):
                    kent["state"] = "finished"
                    kent["summary"] = summary
            timer = threading.Timer(_REAP_TTL_SEC, _reap, args=(run_id,))
            timer.daemon = True
            timer.start()

    def _require_token(authorization: str | None, x_token: str | None) -> None:
        token = os.environ.get("GIMBAL_SERVER_TOKEN") or None
        if token is None:
            raise HTTPException(
                status_code=403,
                detail="debug endpoints require GIMBAL_SERVER_TOKEN to be set",
            )
        supplied = x_token or (
            authorization[7:]
            if authorization and authorization.startswith("Bearer ")
            else None
        )
        if supplied != token:
            raise HTTPException(status_code=401, detail="invalid debug token")

    def _require_start_auth(request: "Any", authorization: str | None,
                            x_token: str | None) -> None:
        """POST /runs 鉴权（S-6）：token 配置 → 校验;未配置 → 仅回环。

        UPC 3B:GET /runs/{id} 状态查询与按键查询/封口端点同用本规则
        （实例配置了凭据就必须匹配，否则 401；未配置凭据只允许回环）
        —— 旧状态端点裸奔,会把状态/错误/details/outputs 给任何知道
        runId 的人;Integration 实例恒有凭据,平台也从不无凭据调用。
        """
        token = os.environ.get("GIMBAL_SERVER_TOKEN") or None
        if token is not None:
            supplied = x_token or (
                authorization[7:]
                if authorization and authorization.startswith("Bearer ")
                else None
            )
            if supplied != token:
                raise HTTPException(status_code=401, detail="invalid server token")
            return
        host = (request.client.host if request.client else "") or ""
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise HTTPException(
                status_code=403,
                detail="POST /runs without GIMBAL_SERVER_TOKEN is loopback-only",
            )

    def _reap(rid: str) -> None:
        """终态 TTL 后回收注册表条目与事件缓冲（S-6）。

        UPC 3B:只回收注册表条目,键索引不随它删(跑完的 run 按键查询
        仍须报 finished,否则同键重发会产生第二个业务 run)。
        """
        with reg_lock:
            e = registry.get(rid)
            if e is not None and e["status"] != "running":
                del registry[rid]
                logger.info("[Server] run 注册表回收: {}", rid)

    @app.post("/runs", response_model=RunsCreated)
    async def start_run(
        req: RunsRequest,
        request: Request,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        from pydantic import TypeAdapter
        from gimbal.schema import RunUnion

        _require_start_auth(request, authorization, x_gimbal_token)

        # M2 §5.1 代际门：请求携带 m2 信息时比对构建身份。
        # 失配载荷(兼容放行档)由 _execute 在真实总线上发布。
        m2_mismatch = _m2_generation_gate(req.m2)

        try:
            target = TypeAdapter(RunUnion).validate_python(req.target)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=422, detail=f"target validation failed: {exc}"
            ) from exc

        # M10（M2 §2.3）：执行参数从 options 取——缺省全默认
        opts = req.options
        debug = opts.debug if opts is not None else None
        n_runs = opts.n_runs if opts is not None else 1
        parallel = opts.parallel if opts is not None else 1
        halt_at = opts.step_to if opts is not None else None    # halt_at 并入 step_to
        step_from = opts.step_from if opts is not None else None
        subscribe_raw = opts.subscribe if opts is not None else None

        # C12：乘法参数（N4 同款目标变换；debug 与乘法互斥——单单元且 n_runs=1）
        if n_runs > 1 or parallel > 1:
            if debug is not None:
                raise HTTPException(
                    status_code=422,
                    detail="debug requires n_runs=1 and parallel=1",
                )
            from gimbal.cli.commands.run_launch import apply_multiplication
            try:
                target = apply_multiplication(
                    target, n_runs=n_runs, parallel=parallel)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(
                    status_code=422,
                    detail=f"multiplication transform failed: {exc}") from exc

        # debug 单单元校验（S-6:与 CLI --debug 同一条校验函数）
        if debug is not None:
            from gimbal.core.debugger import debug_unit_count
            if debug_unit_count(target) != 1:
                raise HTTPException(
                    status_code=422,
                    detail="debug requires a single-unit target "
                           "(suite-level debug is not supported)",
                )

        # P1-04：订阅规格请求期编译校验（非法 422），执行线程内挂载
        subscribe_spec = None
        if subscribe_raw is not None:
            from gimbal.compiler.errors import CompileError
            from gimbal.events.subscribe import compile_subscribe
            try:
                subscribe_spec = compile_subscribe(
                    [r if isinstance(r, dict) else r.model_dump()
                     for r in subscribe_raw])
            except CompileError as exc:
                raise HTTPException(status_code=422, detail=exc.to_json()) from exc

        # UPC 3B:锁外备好登记后的全部对象(会话/取消事件都是纯内存构造,
        # 不依赖 runId)—— 临界区内只剩「判定 + 一次写完」,登记成为单调
        # 事实:平台一旦查到已登记,就确定会有 runId。
        from gimbal.core.debugger import QueueSession
        # 调试会话在启动时就创建（不等 run 线程装载 debugger）：
        # 调用方可立即 POST debug 命令，命令入队等暂停点消费
        session = QueueSession(
            timeout=debug.wait_timeout or 300.0) if debug else None
        # C12：外层取消事件 —— POST /runs/{id}/cancel 置位，
        # 经 RuntimeControl.cancel_event 在步骤边界/未启动单元生效
        cancel_event = threading.Event()
        # 单元级取消(E2):只停调度、不打断在飞单元 —— 与 cancel_event
        # 分开,后者的消费点在步骤边界/单元短路,一置位就会截断在飞单元
        drain_event = threading.Event()

        # UPC 3B 执行器按键状态机:进锁一次完成「未封口、未登记或同键
        # 同指纹、容量允许」的判定与登记(先校验后登记 —— 鉴权与上面的
        # M2/target/options 语义校验全在锁外,校验失败键保持未注册)。
        with reg_lock:
            if req.executionId is not None:
                kent = key_index.get(req.executionId)
                if kent is not None:
                    if kent["state"] == "closed":
                        raise HTTPException(
                            status_code=409,
                            detail={"code": "execution_key_closed",
                                    "message": "execution key sealed by platform; "
                                               "not registered, no run started"})
                    if (req.fingerprint is not None
                            and req.fingerprint != kent["fingerprint"]):
                        raise HTTPException(
                            status_code=409,
                            detail={"code": "execution_key_conflict",
                                    "runId": kent["run_id"],
                                    "status": kent["state"]})
                    # 同键同指纹 → 幂等应答:200 + 原 runId;已结束附终态
                    # 摘要;事件缓冲仍在(registry 条目未回收)时可续流。
                    return RunsCreated(
                        runId=kent["run_id"],
                        debugEnabled=bool(kent.get("debugEnabled")),
                        status=kent["state"],
                        summary=kent.get("summary")
                        if kent["state"] == "finished" else None)
            # 容量判定:键索引里运行中的键为主(派发事实的常驻权威),
            # 注册表兜底覆盖不带 executionId 的场景执行(它们不进键索引)。
            if (any(k["state"] == "running" for k in key_index.values())
                    or any(e["status"] == "running"
                           for e in registry.values())):
                raise HTTPException(
                    status_code=409,
                    detail={"code": "one_run_at_a_time",
                            "message": "single-run server: another key is "
                                       "running; retry with backoff"})
            run_id = str(uuid.uuid4())
            # 空闲 TTL:run 启动即活动(注册成功才会走到这,409 路径不刷)
            _touch_activity()
            if req.executionId is not None:
                key_index[req.executionId] = {
                    "state": "running", "run_id": run_id,
                    "fingerprint": req.fingerprint, "summary": None,
                    "debugEnabled": debug is not None}
            registry[run_id] = {"status": "running", "result": None, "error": None,
                                "debugger": None, "session": session, "events": [],
                                "cancel": cancel_event, "drain": drain_event,
                                "key": req.executionId}

        # UPC 3B:登记之后到线程成功启动之间的全部代码进同一异常保护 ——
        # 这段里任何异常(导入/构造/Thread.start)都经 _finalize_run 把该键
        # 写成已结束并附终态摘要(run_start_failed)、注册表条目写成终态,
        # 再返回 503。只捕获 Thread.start() 不够:留下没人收口的 running
        # 会卡死 SSE、空闲退出与容量,直到实例重启。
        try:
            from gimbal.core.scenario_runner import RuntimeControl
            # C12 起恒建 RC（cancel 通道恒在）；其余字段按请求
            runtime_control = RuntimeControl(
                halt_at=halt_at,
                halt_reason="server-request",
                step_from=step_from,
                debug_mode=debug is not None,   # 调试挂起不计 scenario 超时
                cancel_event=cancel_event,
                drain_event=drain_event,
            )

            entry = registry[run_id]

            def _execute():
                from gimbal.core.bootstrap import bootstrap, shutdown
                from gimbal.core.runner import Engine
                from gimbal.core.debugger import DebuggerPlugin, QueueSession

                configuration = bootstrap(cli_ctx)
                debugger = None
                attached_subscribe = None
                try:
                    # 事件缓冲：订阅全部事件到注册表（SSE 推流源）
                    sub_id = configuration.event_bus.subscribe(
                        lambda e: entry["events"].append(_event_dict(e))
                    )
                    # M2 §5.1:代际门的兼容档警告事件 —— 总线与订阅就绪后
                    # 才发布(门检查时总线还不存在,事件实例经闭包带到这里)。
                    # 发事件对象本体:bus 靠 object.__setattr__ 盖 seq、事件
                    # 缓冲靠 model_dump 序列化 —— 转 dict 两头都会失联。
                    if m2_mismatch is not None:
                        try:
                            configuration.event_bus.publish(m2_mismatch)
                        except Exception:  # noqa: BLE001 — 事件失败不影响执行
                            pass
                    if subscribe_spec is not None:
                        from gimbal.events.subscribe import attach as _attach_sub
                        attached_subscribe = _attach_sub(
                            subscribe_spec, configuration.event_bus)
                    try:
                        if debug is not None:
                            debugger = DebuggerPlugin(
                                pause=debug.pause,
                                breakpoints=debug.breakpoints,
                                session=entry["session"],
                                event_bus=configuration.event_bus,
                                wait_timeout=debug.wait_timeout,
                            )
                            debugger.activate(configuration.hook_registry)
                            entry["debugger"] = debugger
                        engine = Engine(configuration)
                        entry["result"] = engine.run(
                            target, runtime_control=runtime_control)
                    finally:
                        configuration.event_bus.unsubscribe(sub_id)
                        if attached_subscribe is not None:
                            attached_subscribe.detach()
                finally:
                    if debugger is not None:
                        debugger.deactivate(configuration.hook_registry)
                    shutdown(configuration)

            def _watch():
                # UPC 3B:执行异常的错误码只记异常类名(有界摘要),自由
                # 文本留在注册表条目(600s 后回收)与执行器日志里。
                error_code: str | None = None
                try:
                    _execute()
                except Exception as exc:  # noqa: BLE001
                    logger.exception("[Server] run 执行异常")
                    entry["error"] = str(exc)
                    error_code = type(exc).__name__
                finally:
                    # 唯一收口:reg_lock 内一次写完键索引+注册表+回收定时
                    # (空闲 TTL 的「先刷时刻再置终态」在 _finalize_run 里,
                    # 顺序理由同原注释 —— 反了会开出长 run 收口瞬间的
                    # 误判闲置窗口)。
                    _finalize_run(run_id, error_code=error_code)

            threading.Thread(target=_watch, daemon=True,
                             name=f"gimbal-run-{run_id[:8]}").start()
        except Exception as exc:  # 启动段的任何异常统一收口
            logger.exception("[Server] run 启动段异常(登记将收口为已结束)")
            _finalize_run(run_id, error_code="run_start_failed")
            raise HTTPException(
                status_code=503,
                detail={"code": "run_start_failed",
                        "message": "executor accepted the key but failed "
                                   "to start the run; key recorded finished "
                                   "with errorCode run_start_failed"},
            ) from exc
        return RunsCreated(runId=run_id, debugEnabled=debug is not None)

    @app.get("/runs/{run_id}")
    async def run_status(
        run_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> dict:
        # UPC 3B:状态查询与 POST /runs 同一条鉴权规则(旧端点不鉴权,
        # 会把状态/错误/details/outputs 给任何知道 runId 的人)。
        _require_start_auth(request, authorization, x_gimbal_token)
        entry = registry.get(run_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="unknown run")
        result = entry.get("result")
        return {
            "runId": run_id,
            "status": entry["status"],
            "error": entry.get("error"),
            "summary": None if result is None else {
                "exitCode": result.exit_code, "total": result.total,
                "passed": result.passed, "failed": result.failed,
                "skipped": getattr(result, "skipped", 0),
                "halted": getattr(result, "halted", 0),
                "blocked": getattr(result, "blocked", 0),
                "repaired": getattr(result, "repaired", 0),
                # C12:P2-05 口径 —— 乘法执行次数单列(平台台账投影源)
                "attempts": getattr(result, "attempts", 0),
            },
            # G2/G7(集成 P2/Y2):明细行随 run 暴露 —— 每步 error_kind
            # (auth 类失败 = 凭证失效信号)+ 每单元 outputs(已脱敏)。
            # 平台集成链据此暂停实例/续游标,不另起事件消费面。
            "details": None if result is None else list(
                getattr(result, "details", []) or []),
        }

    @app.post("/runs/{run_id}/debug", response_model=DebugCommandResponse)
    async def debug_command(
        run_id: str,
        req: DebugCommandRequest,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        _require_token(authorization, x_gimbal_token)   # 改值是特权面
        entry = registry.get(run_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="unknown run")
        session = entry.get("session")
        if session is None:
            raise HTTPException(status_code=409, detail="run not started with debug")
        if entry["status"] != "running":
            return DebugCommandResponse(accepted=False, output=session.drain_output())
        session.submit(req.command)   # N6：结构化命令（请求体已校验）
        import asyncio
        await asyncio.sleep(0.05)   # 给执行线程一点时间产出输出(S-6:不阻塞事件循环)
        return DebugCommandResponse(accepted=True, output=session.drain_output())

    @app.get("/runs/{run_id}/debug/output")
    async def debug_output(
        run_id: str,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        """C6（P3-04）：取回（并清空）调试会话输出缓冲。

        平台调试台轮询此端点转发暂停提示；与命令响应的 output 同源
        （后取者得增量，消费即清）。
        """
        _require_token(authorization, x_gimbal_token)
        entry = registry.get(run_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="unknown run")
        session = entry.get("session")
        if session is None:
            return {"output": []}
        return {"output": session.drain_output()}

    # ── UPC 3B:按键查询 / 按键封口(共用一组应答,同一临界区) ────────

    def _key_result_payload(kent: dict, fingerprint: str | None) -> Any:
        """running/finished 的登记结果原样返回;指纹不一致 409。

        请求带指纹才比较(缺省视为不比较 —— unregistered/closed 没有
        登记事实本就不带指纹,登记态缺省指纹同样无比较对象)。
        """
        if (fingerprint is not None
                and fingerprint != kent["fingerprint"]):
            raise HTTPException(
                status_code=409,
                detail={"code": "execution_key_conflict",
                        "runId": kent["run_id"],
                        "status": kent["state"]})
        return ExecutionKeyResult(
            result=kent["state"], runId=kent["run_id"],
            fingerprint=kent["fingerprint"],
            summary=kent.get("summary") if kent["state"] == "finished"
            else None)

    @app.get("/runs/key/{execution_id}", response_model=ExecutionKeyResult)
    async def key_query(
        execution_id: str,
        request: Request,
        fingerprint: str | None = None,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        """按键查询(UPC 3B):unregistered/running/finished/closed 四态。

        鉴权先于一切(失败 401,不进 reg_lock、不读状态)。查询结果
        不是终态依据 —— unregistered 只说明查询那一刻没有登记,封口
        才是(平台侧口径,见计划恢复窗口)。
        """
        _require_start_auth(request, authorization, x_gimbal_token)
        with reg_lock:
            kent = key_index.get(execution_id)
            if kent is None:
                return ExecutionKeyResult(result="unregistered")
            if kent["state"] == "closed":
                return ExecutionKeyResult(result="closed")
            return _key_result_payload(kent, fingerprint)

    @app.post("/runs/key/{execution_id}/seal", response_model=ExecutionKeyResult)
    async def key_seal(
        execution_id: str,
        req: SealKeyRequest,
        request: Request,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        """按键封口(UPC 3B):键未注册才写入已封口;幂等(再封仍 closed)。

        键已登记的不改状态,原样返回登记结果(与按键查询同组应答)。
        鉴权失败 401,不进 reg_lock、不读状态、不写封口标记。
        """
        _require_start_auth(request, authorization, x_gimbal_token)
        with reg_lock:
            kent = key_index.get(execution_id)
            if kent is None:
                # 未注册 → 已封口:单向迁移,同键 POST 此后 409
                # execution_key_closed
                key_index[execution_id] = {
                    "state": "closed", "run_id": None,
                    "fingerprint": None, "summary": None,
                    "debugEnabled": False}
                logger.info("[Server] 执行键封口(unregistered→closed)")
                return ExecutionKeyResult(result="closed")
            if kent["state"] == "closed":
                return ExecutionKeyResult(result="closed")
            return _key_result_payload(kent, req.fingerprint)

    @app.post("/runs/{run_id}/cancel", response_model=CancelResponse)
    async def cancel_run(
        run_id: str,
        body: CancelRequest | None = None,
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ) -> Any:
        """C12（P3-02）：协作取消。

        scope=step（缺省）置位外层取消事件 —— 在飞步骤完成后的步骤边界、未
        启动单元的调度边界生效；在飞的单笔请求不中断（至多跑满协议超时）。
        scope=unit（E1,2026-11-02）只置位 drain：调度器不再提交新主体单元，
        在飞单元跑完（含 n_runs × retry），after 括号照常。step 同时置位
        drain（调度也停）；先 unit 后 step 升级，反向忽略。响应回显生效的
        scope（cancel 已置位 → step）。
        """
        _require_token(authorization, x_gimbal_token)
        entry = registry.get(run_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="unknown run")
        cancel = entry.get("cancel")
        drain = entry.get("drain")
        scope = body.scope if body is not None else "step"
        if entry["status"] != "running" or cancel is None:
            return CancelResponse(accepted=False, runId=run_id, scope=scope)
        if drain is not None:
            drain.set()
        if scope == "step":
            cancel.set()
        effective = "step" if cancel.is_set() else "unit"
        logger.info("[Server] 协作取消已请求: {} scope={}", run_id, effective)
        return CancelResponse(accepted=True, runId=run_id, scope=effective)

    @app.get("/runs/{run_id}/events")
    async def run_events(
        run_id: str,
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
        authorization: str | None = Header(default=None),
        x_gimbal_token: str | None = Header(default=None, alias="X-Gimbal-Token"),
    ):
        """SSE 事件流：id = 事件 seq（S-5）；Last-Event-ID 续传从 seq+1 起。"""
        _require_token(authorization, x_gimbal_token)
        entry = registry.get(run_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="unknown run")

        resume_seq = 0
        if last_event_id:
            try:
                resume_seq = int(last_event_id)
            except ValueError:
                resume_seq = 0

        async def stream():
            nonlocal resume_seq
            import asyncio
            import json
            while True:
                events = [e for e in entry["events"]
                          if int(e.get("seq") or 0) > resume_seq]
                for ev in events:
                    payload = json.dumps(ev, ensure_ascii=False, default=str)
                    yield ("id: " + str(ev.get("seq", 0)) + NL
                           + "data: " + payload + NL + NL)
                    resume_seq = max(resume_seq, int(ev.get("seq") or 0))
                if entry["status"] != "running" and not [
                        e for e in entry["events"]
                        if int(e.get("seq") or 0) > resume_seq]:
                    yield ("event: done" + NL + "data: {}" + NL + NL)
                    return
                await asyncio.sleep(0.2)

        return StreamingResponse(stream(), media_type="text/event-stream")

    return registry


def _event_dict(event: Any) -> dict:
    """事件 → 可 JSON 化 dict（取 event_type 与顶层标量字段）。"""
    try:
        if hasattr(event, "model_dump"):
            return event.model_dump(mode="json")
    except Exception as e:  # noqa: BLE001 — 序列化失败降级可见(仅剩 event_type)
        logger.warning(
            "[Server] 事件序列化失败,降级为仅 event_type 字典(SSE 侧字段缺失): {}",
            e)
    return {"event_type": getattr(event, "event_type", type(event).__name__)}
