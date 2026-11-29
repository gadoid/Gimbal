"""services/gimbal_server_session.py — C12（P3-02）：执行器 server 进程模型。

每次执行持有一次的 ``gimbal run server`` 实例：平台生成并独占 token，
spawn 到随机空闲端口，逐 case ``POST /runs`` + SSE 消费事件（→ 平台
_EventIngester 同一入库面），取消走执行器 cancel 端点（协作取消），
结束 terminate 进程树（Windows/Linux 无残留）。

子进程泄漏防线：本进程被硬杀（SIGKILL/超时/带会话
退出）时 close() 永不执行，旧执行器以 PPID=1 空转数日。spawn 现带双守卫，
执行器侧另有 stdin EOF/空闲 TTL 自退（见 gimbal core/server.py 模块
docstring），本模块不再单靠协作式回收：
  - ``stdin=PIPE``：父进程死亡 → 内核关写端 → 执行器读到 EOF 自退
    （跨平台；也是 close() 的首选优雅通道）；
  - ``PR_SET_PDEATHSIG=SIGINT``（preexec_fn，非 Windows）：父进程死亡
    → 内核递 SIGINT，uvicorn 对 SIGINT/SIGTERM 同一条优雅收口路（不
    依赖执行器版本；SIGINT 要求协作取消，本链两信号等价）。
    助手实现在 ``gimbal_launcher._arm_pdeathsig``（两链共用）。

本模块为**唯一执行链**(ADR-0003 #23,登记册 B6③):legacy
``gimbal_launcher.launch()``(run launch 子进程 stdout jsonl)已退场,
``settings.EXEC_CHAIN`` 键与执行配方 ``chain`` 选择随之删除(台账
``chain`` 键存量 legacy 值仅历史可读)。
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import secrets
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from loguru import logger

from ..core.config import settings

# PDEATHSIG 助手实现在 gimbal_launcher(进程原语+LaunchResult 共用件;
# 方向:本模块已依赖 launcher,反向放这里会循环导入)
from .gimbal_launcher import LaunchResult, _arm_pdeathsig, _base_argv

# 入库级别序(与 execution_store.query_events 的 level_min 同一序;泵处
# 只做门槛比较,读侧序表独立维护)
_LOG_LEVEL_ORDER = ("TRACE", "DEBUG", "INFO", "SUCCESS",
                    "WARNING", "ERROR", "CRITICAL")

# close() 先关 stdin 后等执行器优雅退出的宽限(秒):空闲执行器 uvicorn
# should_exit 收口 < 1s;在飞 run 的收尾由随后的 terminate 兜底,不在这里等。
_STDIN_GRACE_SEC = 2.0


async def _pump_stderr(stderr, log, on_log: Callable[[dict], None] | None,
                       min_level: str,
                       counters: dict | None = None) -> None:
    """stderr 泵:逐行落文件(全量原始字节) + 解析 JSON 行回调 on_log。

    结构化日志设计 AD2/AD3:
    - 文件面:所有行原样写入(审计兜底,含未入库级别与非 JSON 行);
    - 入库面:仅 JsonSink 的 JSON 行且级别 ≥ min_level 才回调;非 JSON
      (早期彩色/uvicorn/reporter 汇总等)与低于门槛的行不入库;
    - 回调异常捕获记日志,不阻断泵(on_event 同惯例)。

    S9 泵侧计数(对账公式的两个丢弃项,这些行不进 ingester 缓冲):
    ``counters['logs_dropped_unparsable']``(非 JSON/解析失败/无有效
    级别)与 ``counters['logs_below_level']``(低于门槛)——调用方把
    同一 dict 交给 ingester 做快照落库(尾部只剩丢弃行时计数脏即写)。
    可独立单测(fake stderr 的 readline)。
    """
    if stderr is None:
        return
    min_idx = (_LOG_LEVEL_ORDER.index(min_level.upper())
               if min_level.upper() in _LOG_LEVEL_ORDER else 2)
    while True:
        raw = await stderr.readline()
        if not raw:
            break
        text = raw.decode("utf-8", errors="replace")
        if log:
            log.write(text)
        if on_log is None:
            continue
        line = text.strip()
        if not line.startswith("{"):
            if counters is not None:
                counters["logs_dropped_unparsable"] += 1
            continue
        try:
            d = json.loads(line)
        except ValueError:
            if counters is not None:
                counters["logs_dropped_unparsable"] += 1
            continue
        lv = str(d.get("level") or "").upper()
        if lv not in _LOG_LEVEL_ORDER:
            if counters is not None:
                counters["logs_dropped_unparsable"] += 1
            continue
        if _LOG_LEVEL_ORDER.index(lv) < min_idx:
            if counters is not None:
                counters["logs_below_level"] += 1
            continue
        try:
            on_log(d)
        except Exception:
            logger.warning("ServerSession: on_log 回调异常(已忽略)")
    if log:
        log.close()


class ServerSession:
    """一次执行一个执行器 server 实例（总案决策 15）。"""

    START_TIMEOUT_SEC = 20.0

    def __init__(self) -> None:
        self.token = secrets.token_urlsafe(24)
        self._proc: asyncio.subprocess.Process | None = None
        self._port: int | None = None
        self._base: str | None = None
        self._run_id: str | None = None      # 当前(最近)run
        self._stderr_task: asyncio.Task | None = None
        # 执行器能力(healthz 上报;单元级取消方案 §6「可」项):旧执行器
        # body 无这些键 = 空版本/空能力,调用方按「不可单元级取消」处理 ——
        # 旧执行器会把 cancel scope=unit 当 step 执行且带 A0 缺陷。
        self.server_version: str | None = None
        self.cancel_scopes: tuple[str, ...] = ()

    # ── 进程生命周期 ────────────────────────────────────────

    async def start(self, *, engine_log_path: Path | None = None,
                    cwd: Path | str | None = None,
                    on_log: Callable[[dict], None] | None = None,
                    log_counters: dict | None = None) -> None:
        import socket as _s
        with _s.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            self._port = sk.getsockname()[1]
        argv = [*_base_argv(), "run", "server",
                "--host", "127.0.0.1", "--port", str(self._port)]
        # NO_COLOR=1(AD8):引擎两条日志初始化路径由 gimbal 配置层自读该
        # 环境变量(与 loguru 版本无关)——stderr 文件面的 ANSI 乱码源头
        env = {**os.environ, "PYTHONIOENCODING": "utf-8",
               "GIMBAL_SERVER_TOKEN": self.token, "NO_COLOR": "1"}
        creationflags = 0x08000000 if sys.platform == "win32" else 0
        log_fh = (engine_log_path.open("w", encoding="utf-8", newline="")
                  if engine_log_path else None)

        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                # 泄漏防线(模块 docstring):stdin 管道 = 父死子亡的跨平台
                # 通道;执行器读到 EOF 自退,close() 也先关它做优雅收口。
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(cwd) if cwd else None,
                env=env, creationflags=creationflags,
                # PDEATHSIG:Linux 内核级父死子亡,旧执行器(无 stdin 守卫)
                # 也被覆盖;Windows 无此机制,preexec_fn 留 None。
                preexec_fn=_arm_pdeathsig if sys.platform != "win32" else None,
            )
        except OSError as e:
            if log_fh:
                log_fh.close()
            raise RuntimeError(f"server spawn failed: {e}") from e
        self._proc = proc

        # 泵闭包捕获本地 proc/stderr —— 不触碰
        # self._proc(close() 置空后泵仍能收尾,engine.log 尾部不丢)。
        self._stderr_task = asyncio.get_event_loop().create_task(
            _pump_stderr(proc.stderr, log_fh, on_log,
                         settings.EXEC_INGEST_LOG_LEVEL, log_counters))
        self._base = f"http://127.0.0.1:{self._port}"

        deadline = time.monotonic() + self.START_TIMEOUT_SEC
        async with httpx.AsyncClient(timeout=2.0) as c:
            while time.monotonic() < deadline:
                if self._proc.returncode is not None:
                    if log_fh:
                        log_fh.close()
                    raise RuntimeError(
                        f"server exited early rc={self._proc.returncode}")
                try:
                    r = await c.get(f"{self._base}/healthz")
                    if r.status_code == 200:
                        # 能力探测:此前只看状态码丢弃 body。读版本与 cancel
                        # 能力位;畸形 body 按空能力(保守)。
                        try:
                            info = r.json()
                        except Exception:
                            info = {}
                        if isinstance(info, dict):
                            v = info.get("version")
                            if isinstance(v, str):
                                self.server_version = v
                            scopes = info.get("cancel_scopes")
                            if isinstance(scopes, list):
                                self.cancel_scopes = tuple(
                                    s for s in scopes if isinstance(s, str))
                        return
                except Exception:
                    await asyncio.sleep(0.15)
        await self.close()
        raise RuntimeError("server not ready within timeout")

    async def close(self) -> None:
        """终止进程树（stdin EOF 优雅 → terminate → kill；无残留）。

        先收 stderr 泵任务再置空 _proc —— 顺序反过来时
        ``self._proc = None`` 先落,泵的 ``assert self._proc`` 随即 AttributeError,
        每次关会话记一条 "Task exception was never retrieved",engine.log
        尾部(进程终止前的 stderr 突发)可能丢、log 句柄不关。

        泄漏防线随行:先关 stdin 给执行器一个 EOF 优雅出口
        (uvicorn should_exit:在飞 run/SSE 收尾后再退)。Windows 的
        terminate() 是硬杀(TerminateProcess),这个优雅窗口在 Windows
        上是唯一体面路径;超时或旧执行器无守卫 → 下方 terminate 兜底,
        行为与此前一致。
        """
        proc = self._proc
        task, self._stderr_task = self._stderr_task, None
        self._proc = None
        if proc is None:
            if task is not None:
                await _quiet(task)
            return
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except Exception:
                pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=_STDIN_GRACE_SEC)
            except asyncio.TimeoutError:
                pass
        if proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), timeout=5.0)
            except Exception:
                try:
                    proc.kill()
                    await proc.wait()
                except Exception:
                    pass
        if task is not None:
            await _quiet(task)


    @property
    def run_id(self) -> str | None:
        return self._run_id

    # ── 执行 / 取消 / 调试 ──────────────────────────────────

    async def run_case(
        self,
        case_path: Path | str,
        *,
        halt_at: int | None = None,
        n_runs: int = 1,
        parallel: int = 1,
        debug: dict | None = None,
        m2_info: dict | None = None,
        timeout: float | None = None,
        on_event: Callable[[dict], None] | None = None,
    ) -> LaunchResult:
        """一个 case：POST /runs → SSE 消费到 run.finished → LaunchResult。

        timeout：单 case 墙钟上限；超时 POST cancel 后给 3s 宽限再收口
        ``launch_status="timeout"``（在飞请求至多跑满协议超时）。
        """
        if self._proc is None:
            raise RuntimeError("ServerSession not started")
        target = json.loads(Path(case_path).read_text(encoding="utf-8"))
        # M10 改形(M2 §2.3):执行参数收进 options
        options: dict[str, Any] = {"n_runs": n_runs, "parallel": parallel}
        if halt_at is not None:
            options["step_to"] = halt_at     # halt_at 并入 step_to
        if debug is not None:
            options["debug"] = debug
        body: dict[str, Any] = {"target": target, "options": options}
        if m2_info is not None:
            body["m2"] = m2_info            # M2 §5.1 代际门
        to = timeout if timeout is not None else settings.GIMBAL_TIMEOUT_SEC
        counts: dict[str, Any] | None = None
        error_text = ""
        try:
            async with httpx.AsyncClient(
                base_url=self._base,
                timeout=httpx.Timeout(15.0, read=to + 90.0),
                headers=self._headers(),
            ) as c:
                r = await c.post("/runs", json=body)
                if r.status_code != 200:
                    return LaunchResult(
                        launch_status="ok", exit_code=2,
                        error=r.text[:400])
                self._run_id = r.json().get("runId")
                counts = await self._consume_events(
                    c, self._run_id, on_event=on_event, timeout=to)
        except Exception as e:
            error_text = f"{type(e).__name__}: {e}"
        if counts is None:
            try:
                await self.cancel()
                await asyncio.sleep(3.0)
            except Exception:
                pass
            return LaunchResult(launch_status="timeout", exit_code=None,
                                error=error_text or "no run.finished")
        return LaunchResult(
            launch_status="ok",
            exit_code=int(counts.get("exit_code") or 0),
            total=int(counts.get("total") or 0),
            passed=int(counts.get("passed") or 0),
            failed=int(counts.get("failed") or 0),
            skipped=int(counts.get("skipped") or 0),
            attempts=int(counts.get("attempts") or 0),
            details=counts.get("details") or [],
        )

    async def _consume_events(self, client: httpx.AsyncClient, run_id: str, *,
                              on_event: Callable[[dict], None] | None,
                              timeout: float) -> dict:
        """SSE 消费到流终；run.finished 的计数返回，事件逐条回调。

        aiter_text 产出的是**任意边界 chunk**（不是行）——缓冲区按 \\n
        切行后再做 SSE 帧解析（data: 前缀 + 空行分帧）。
        """
        deadline = time.monotonic() + timeout + 30.0
        buf = ""
        data_line: str | None = None
        async with client.stream(
            "GET", f"/runs/{run_id}/events",
            headers={"Accept": "text/event-stream"},
        ) as resp:
            resp.raise_for_status()
            async for chunk in resp.aiter_text():
                if time.monotonic() > deadline:
                    raise TimeoutError("sse stream deadline exceeded")
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.rstrip("\r")
                    if line.startswith("data:"):
                        data_line = line[5:].strip()
                        continue
                    if line.startswith("event:"):
                        continue          # done 信号随其 data 帧到达
                    if not line and data_line is not None:
                        try:
                            ev = json.loads(data_line)
                        except ValueError:
                            ev = {"event_type": "_unparsed", "raw": data_line}
                        data_line = None
                        if on_event is not None:
                            try:
                                on_event(ev)
                            except Exception:
                                logger.warning(
                                    "ServerSession: on_event 回调异常(已忽略)")
                        if ev.get("event_type") == "run.finished":
                            return ev
        raise RuntimeError("sse stream ended without run.finished")

    def _headers(self) -> dict[str, str]:
        return {"X-Gimbal-Token": self.token}

    async def cancel(self, *, scope: str = "step") -> bool:
        """协作取消当前 run。

        ``scope="step"``（缺省,超时路径/cases 链）:步骤边界/未启动单元生效;
        ``scope="unit"``（graph 单元级取消方案 2026-11-02）:执行器只停
        调度,在飞单元跑完,未启动主体记 cancelled,after 照常。POST /runs
        尚未返回 runId 时返回 False,调用方按节拍重试。
        """
        if self._run_id is None or self._proc is None:
            return False
        try:
            async with httpx.AsyncClient(base_url=self._base, timeout=5.0,
                                         headers=self._headers()) as c:
                r = await c.post(f"/runs/{self._run_id}/cancel",
                                 json={"scope": scope})
                return r.status_code == 200 and bool(r.json().get("accepted"))
        except Exception:
            return False

    async def debug_command(self, command: dict) -> dict:
        """C6：代理结构化调试命令；返回 {accepted, output[]}。"""
        if self._run_id is None:
            return {"accepted": False, "output": []}
        async with httpx.AsyncClient(base_url=self._base, timeout=15.0,
                                     headers=self._headers()) as c:
            r = await c.post(f"/runs/{self._run_id}/debug",
                             json={"command": command})
            if r.status_code == 404:
                return {"accepted": False, "output": []}
            r.raise_for_status()
            return r.json()

    async def debug_output(self) -> list[str]:
        """C6：取回（并清空）调试会话输出缓冲。"""
        if self._run_id is None:
            return []
        async with httpx.AsyncClient(base_url=self._base, timeout=5.0,
                                     headers=self._headers()) as c:
            r = await c.get(f"/runs/{self._run_id}/debug/output")
            if r.status_code == 404:
                return []
            r.raise_for_status()
            return r.json().get("output") or []

    # ── UPC 3B:Integration 握手 / 按键对账 / 续流(有界超时)─────────

    @property
    def pid(self) -> int | None:
        """执行器子进程 PID(实例登记用;未启动为 None)。"""
        return self._proc.pid if self._proc is not None else None

    @property
    def base_url(self) -> str | None:
        return self._base

    def is_alive(self) -> bool:
        """进程句柄判活(本平台进程拉起的实例以句柄为准,不经探活)。"""
        return self._proc is not None and self._proc.returncode is None

    async def keyed_post_run(self, body: dict, *, timeout: float = 30.0
                             ) -> httpx.Response:
        """握手 POST /runs(UPC 3B:executionId + canonical 指纹按键去重)。

        与 ``run_case`` 的差别:**不做非 200 即失败的包装、不跟随 SSE、
        不做超时即取消的兜底** —— 握手分类(200/409 各型/422/503/401/
        无响应)由 integration_dispatch 按计划口径处置;等待上限收敛到
        远小于任务租约(持锁期间心跳和取消请求都会被阻塞)。
        """
        if self._proc is None:
            raise RuntimeError("ServerSession not started")
        target = body.get("target")
        async with httpx.AsyncClient(
                base_url=self._base,
                timeout=httpx.Timeout(15.0, read=float(timeout)),
                headers=self._headers()) as c:
            return await c.post("/runs", json={
                "target": target,
                "options": body.get("options") or {},
                "executionId": body.get("executionId"),
                "fingerprint": body.get("fingerprint"),
            })

    async def key_query(self, execution_key: str,
                        fingerprint: str | None = None
                        ) -> httpx.Response:
        """按键查询(UPC 3B 契约 GET /runs/key/{executionId})。"""
        if self._proc is None:
            raise RuntimeError("ServerSession not started")
        params = {}
        if fingerprint is not None:
            params["fingerprint"] = fingerprint
        async with httpx.AsyncClient(base_url=self._base, timeout=10.0,
                                     headers=self._headers()) as c:
            return await c.get(f"/runs/key/{execution_key}", params=params)

    async def seal_key(self, execution_key: str) -> httpx.Response:
        """按键封口(UPC 3B 契约 POST /runs/key/{executionId}/seal,
        幂等;封口应答的 closed/unregistered/登记结果由调用方分类)。"""
        if self._proc is None:
            raise RuntimeError("ServerSession not started")
        async with httpx.AsyncClient(base_url=self._base, timeout=10.0,
                                     headers=self._headers()) as c:
            return await c.post(f"/runs/key/{execution_key}/seal",
                                json={})

    async def iter_run_events(self, run_id: str | None = None,
                              last_event_id: int | None = None):
        """SSE 事件迭代器(续流;Last-Event-ID 从库内 max(seq) 续接)。

        逐事件 yield 已解析的 dict(与 _consume_events 同帧解析);流结束
        (缓冲回收/无 run.finished)自然收尾 —— 由调用方转按键摘要。
        """
        if self._proc is None:
            raise RuntimeError("ServerSession not started")
        rid = run_id if run_id is not None else self._run_id
        if rid is None:
            return
        headers = {"Accept": "text/event-stream"}
        if last_event_id is not None:
            headers["Last-Event-ID"] = str(last_event_id)
        async with httpx.AsyncClient(
                base_url=self._base, timeout=httpx.Timeout(15.0, read=None),
                headers=self._headers()) as c, c.stream("GET", f"/runs/{rid}/events",
                            headers=headers) as resp:
            resp.raise_for_status()
            buf = ""
            async for chunk in resp.aiter_text():
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.rstrip("\r")
                    if line.startswith("data:"):
                        payload = line[len("data:"):].strip()
                        try:
                            yield json.loads(payload)
                        except Exception:
                            yield {"event_type": "_unparsed",
                                   "raw": payload[:400]}

    async def cancel_run(self, run_id: str, *, scope: str = "step") -> bool:
        """按 runId 协作取消(取消投递 outbox 用;与 cancel 同协议)。"""
        saved = self._run_id
        try:
            self._run_id = str(run_id)
            return await self.cancel(scope=scope)
        finally:
            self._run_id = saved


async def _quiet(task: asyncio.Task) -> None:
    """等 stderr 泵收尾并吞掉已预期的异常(管道 EOF/取消)。"""
    try:
        await asyncio.wait_for(task, timeout=3.0)
    except Exception:
        pass


class ServerSessionPool:
    """P3.5-1（方案 A）：并发槽位实例池。

    引擎 ``/runs`` 是单 run 设计（并发第二个 POST 直接 409），多行执行
    且 parallel>1 时每个并发槽位各持一个 server 实例：``start`` 冷启动
    槽位 0（沿用 C12 的 fanout 期 fail-fast 语义），``run_case`` 借出
    空闲实例（无则按需冷启动至 size 上限，锁外并行），用毕归还；
    单行/调试（size=1）退化为旧的单实例语义。``close`` 收口全部实例。
    """

    def __init__(self, *, size: int) -> None:
        self._size = max(1, int(size))
        self._idle: asyncio.Queue[ServerSession] = asyncio.Queue()
        self._live: list[ServerSession] = []
        self._started = 0            # 已冷启动槽位数（含失败回退）
        self._engine_log_path: Path | None = None
        self._cwd: Path | str | None = None
        # 结构化日志 AD2:池生命周期=执行生命周期(决策 15),回调绑定本执行
        # 的 ingester 不存在跨执行路由错配;懒启动槽位在 _spawn 透传
        self._on_log: Callable[[dict], None] | None = None
        self._log_counters: dict | None = None
        self._lock = asyncio.Lock()

    @property
    def first(self) -> ServerSession | None:
        """槽位 0 实例（调试会话注册用；``start`` 之后必有）。"""
        return self._live[0] if self._live else None

    def _log_path(self, slot: int) -> Path | None:
        if self._engine_log_path is None:
            return None
        # 槽位 0 沿用 server-engine.log（单实例/调试的历史名），其余加序号
        if slot == 0:
            return self._engine_log_path
        return self._engine_log_path.parent / (
            f"{self._engine_log_path.stem}-{slot}{self._engine_log_path.suffix}")

    async def start(self, *, engine_log_path: Path | None = None,
                    cwd: Path | str | None = None,
                    on_log: Callable[[dict], None] | None = None,
                    log_counters: dict | None = None) -> None:
        """冷启动槽位 0（引擎不可用在此 fail-fast，与 C12 行为一致）。

        占位 ``_started=1`` —— 不占位的话首个 ``_acquire`` 会再起一个
        slot 0 实例,两个实例同写 server-engine.log("w" 互截)。
        ``on_log``(AD2)在池启动处传入(绑定本执行 ingester),懒启动
        槽位经 ``_spawn`` 透传。
        """
        self._engine_log_path = engine_log_path
        self._cwd = cwd
        self._on_log = on_log
        self._log_counters = log_counters
        async with self._lock:
            if self._started > 0:
                return                    # 已预热(幂等)
            self._started = 1             # 槽位 0 由本方法占用
        try:
            s = await self._spawn(0)
        except Exception:
            async with self._lock:
                self._started -= 1        # 归还槽位,后续 acquire 重试
            raise
        self._idle.put_nowait(s)

    async def _spawn(self, slot: int) -> ServerSession:
        s = ServerSession()
        # B6:槽位号随实例走,run_case 回填到 LaunchResult.server_slot
        s.slot = slot
        await s.start(engine_log_path=self._log_path(slot), cwd=self._cwd,
                      on_log=self._on_log, log_counters=self._log_counters)
        self._live.append(s)
        return s

    async def _acquire(self) -> ServerSession:
        spawn_slot: int | None = None
        async with self._lock:
            if not self._idle.empty():
                return self._idle.get_nowait()
            if self._started < self._size:
                spawn_slot = self._started
                self._started += 1     # 预占槽位，冷启动放锁外并行
        if spawn_slot is None:
            return await self._idle.get()   # 池满 → 等归还
        try:
            return await self._spawn(spawn_slot)
        except Exception:
            async with self._lock:
                self._started -= 1     # 归还槽位，后续行重试冷启动
            raise

    async def run_case(self, case_path: Path | str, **kwargs: Any) -> LaunchResult:
        """借槽位实例执行一个 case（借出 → run_case → 归还）。"""
        s = await self._acquire()
        try:
            result = await s.run_case(case_path, **kwargs)
            slot = getattr(s, "slot", None)
            if slot is not None and dataclasses.is_dataclass(result):
                result = dataclasses.replace(result, server_slot=slot)
            return result
        finally:
            self._idle.put_nowait(s)

    async def close(self) -> None:
        """收口全部实例（terminate → kill；无残留）。"""
        for s in self._live:
            try:
                await s.close()
            except Exception:
                pass
        self._live.clear()
