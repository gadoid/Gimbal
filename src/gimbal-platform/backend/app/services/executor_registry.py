"""executor_registry — UPC 3B:执行器实例登记、判活、终止与换代。

0073 只建了 ``executor_instances`` 结构;本模块接入运行时语义
(计划「切片 3B · 换代判据」):

* **进程标识 = PID + 进程创建时刻**。判活与终止都要求两者与实例行
  一致;PID 还在而创建时刻不同 = PID 已被别的进程复用,按已退出
  处理,不得终止它。本平台进程拉起的实例直接用进程句柄终止
  (:meth:`gimbal_server_session.ServerSession.close`);平台重启后
  接手的旧实例才按标识寻址(跨进程终止仅默认单主机可做)。
* **epoch 只在旧进程确认退出后随实例重建原子加一**。加一本身不是
  终止证据;进程仍存活时要换代,先按标识终止并等它退出,确认之前
  不推进 epoch、不自动收口。每次重建一行(``uq(instance_id, epoch)``),
  旧行置 retired。
* **issued_count** 签发事务在实例行锁内先判后加、实例重建归零、不随
  执行删除下降 —— 键索引规模上限的单调判定量,阈值判定在
  integration_dispatch 的签发事务里,不在本模块。
* 心跳由平台自己写(``touch_heartbeat``),只登记、不作失联判据。
"""
from __future__ import annotations

import ctypes
import logging
import os
import socket
import sys
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from ..core.security import fernet_decrypt, fernet_encrypt
from ..models.execution_runtime import ExecutorInstance

logger = logging.getLogger(__name__)

# 本平台进程标识(默认单平台进程;多副本部署须另行验证)
PLATFORM_PROCESS = f"{socket.gethostname()}:{os.getpid()}"

# 创建时刻比对容差:跨 API 取数精度(Windows FILETIME ~16ms,
# Linux /proc 节拍 ~10ms),2 秒足够宽且远小于进程生命周期
_IDENTITY_TOLERANCE = timedelta(seconds=2.0)


def utc_now() -> datetime:
    return datetime.now(UTC)


# ── 进程标识(PID + 创建时刻,跨平台无新依赖)───────────────────

def process_create_time(pid: int) -> datetime | None:
    """进程创建时刻(UTC);进程不存在/不可查返回 None。

    Windows 走 ``GetProcessTimes``(PROCESS_QUERY_LIMITED_INFORMATION,
    无需完全访问权);Linux 读 ``/proc/<pid>/stat`` 的 starttime 字段
    (自 boot 的时钟节拍)加上 ``btime``。其他平台返回 None ——
    判活退化为「查不到即按已退出」,与默认单主机部署一致。
    """
    if sys.platform == "win32":
        try:
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, int(pid))
            if not h:
                return None
            try:
                class _FT(ctypes.Structure):
                    _fields_ = [("dwLowDateTime", ctypes.c_uint32),
                                ("dwHighDateTime", ctypes.c_uint32)]
                ft_create, ft_exit = _FT(), _FT()
                ft_kernel, ft_user = _FT(), _FT()
                if not k32.GetProcessTimes(
                        h, ctypes.byref(ft_create), ctypes.byref(ft_exit),
                        ctypes.byref(ft_kernel), ctypes.byref(ft_user)):
                    return None
                raw = (ft_create.dwHighDateTime << 32) | ft_create.dwLowDateTime
                # FILETIME:1601-01-01 起 100ns 单位
                epoch1601 = datetime(1601, 1, 1, tzinfo=UTC)
                return epoch1601 + timedelta(microseconds=raw // 10)
            finally:
                k32.CloseHandle(h)
        except Exception as e:  # noqa: BLE001
            logger.debug("executor_registry: 进程创建时刻读取失败(windows): %s", e)
            return None
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{pid}/stat", "rb") as fh:
                stat = fh.read().decode("utf-8", "replace")
            # 字段 22(自 1 起)= 自 boot 的节拍数;comm 含空格,取最后
            # 一个 ')' 之后按空格切,第 20 个 token(0 起)是 starttime
            after_comm = stat[stat.rindex(")") + 2:].split()
            ticks = int(after_comm[19])
            with open("/proc/stat", "rb") as fh:
                for line in fh:
                    if line.startswith(b"btime:"):
                        boot = int(line.split()[1])
                        break
                else:
                    return None
            hz = os.sysconf("SC_CLK_TCK")
            return datetime.fromtimestamp(boot + ticks / hz, UTC)
        except Exception as e:  # noqa: BLE001
            logger.debug("executor_registry: 进程创建时刻读取失败(linux): %s", e)
            return None
    return None


def identity_matches(pid: int, pid_started_at: datetime) -> bool:
    """进程标识比对:PID 存在且创建时刻与记录一致才算同一进程。"""
    now_ct = process_create_time(pid)
    if now_ct is None:
        return False
    recorded = pid_started_at if pid_started_at.tzinfo else \
        pid_started_at.replace(tzinfo=UTC)
    return abs(now_ct - recorded) <= _IDENTITY_TOLERANCE


def terminate_by_identity(pid: int, pid_started_at: datetime) -> bool:
    """按进程标识强终止(仅标识匹配才动手);返回是否已发出终止。

    本平台进程拉起的实例不走这里(进程句柄优雅收口);这是平台重启
    后接手旧实例、以及换代前置终止的按标识寻址路径。
    """
    if not identity_matches(pid, pid_started_at):
        return False
    try:
        if sys.platform == "win32":
            k32 = ctypes.windll.kernel32
            # PROCESS_TERMINATE(0x1)
            h = k32.OpenProcess(0x1, False, int(pid))
            if not h:
                return False
            try:
                k32.TerminateProcess(h, 1)
                k32.WaitForSingleObject(h, 5000)
            finally:
                k32.CloseHandle(h)
        else:
            import signal
            os.kill(pid, signal.SIGKILL)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning("executor_registry: 终止 %s 失败: %s", pid, e)
        return False


def identity_exited(pid: int, pid_started_at: datetime) -> bool:
    """进程确认退出(查无此 PID,或 PID 已被别的进程复用)。"""
    return not identity_matches(pid, pid_started_at)


# ── 实例行登记 / 查询 ─────────────────────────────────────────

def auth_token_of(row: ExecutorInstance) -> str:
    """实例凭据解密(签发/取消/按键查询带 ``X-Gimbal-Token``)。"""
    return fernet_decrypt(row.auth_secret_enc)


async def register_instance(db, *, instance_id: str, endpoint: str,
                            token: str, pid: int,
                            pid_started_at: datetime | None = None,
                            ) -> ExecutorInstance:
    """新代际实例登记(调用前提:旧进程已确认退出)。

    epoch = 同 instance_id 旧行最大 epoch + 1;旧 active 行同事务置
    retired;凭据 Fernet 加密入 ``auth_secret_enc``。每代一行,
    ``uq(instance_id, epoch)`` 是库级唯一。
    """
    started = pid_started_at or process_create_time(pid) or utc_now()
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    max_epoch = (await db.execute(
        select(func.max(ExecutorInstance.epoch))
        .where(ExecutorInstance.instance_id == instance_id))).scalar() or 0
    await db.execute(
        update(ExecutorInstance)
        .where(ExecutorInstance.instance_id == instance_id,
               ExecutorInstance.status == "active")
        .values(status="retired"))
    row = ExecutorInstance(
        instance_id=instance_id, endpoint=endpoint,
        auth_secret_enc=fernet_encrypt(token),
        platform_process=PLATFORM_PROCESS,
        pid=pid, pid_started_at=started,
        epoch=int(max_epoch) + 1, issued_count=0,
        heartbeat_at=utc_now(), status="active")
    db.add(row)
    await db.flush()
    logger.info("executor_registry: 实例 %s 注册 epoch=%s pid=%s",
                instance_id, int(max_epoch) + 1, pid)
    return row


async def active_instance(db, instance_id: str,
                          epoch: int | None = None) -> ExecutorInstance | None:
    """按稳定实例标识取 active 行;epoch 给出时要求精确匹配(换代判定)。"""
    stmt = select(ExecutorInstance).where(
        ExecutorInstance.instance_id == instance_id,
        ExecutorInstance.status == "active")
    if epoch is not None:
        stmt = stmt.where(ExecutorInstance.epoch == epoch)
    return (await db.execute(stmt)).scalar_one_or_none()


async def instance_by_row_id(db, row_id: int) -> ExecutorInstance | None:
    return await db.get(ExecutorInstance, row_id)


async def touch_heartbeat(db, row: ExecutorInstance) -> None:
    """平台侧心跳登记(只登记,不作失联判据)。"""
    row.heartbeat_at = utc_now()


# ── 启动处置 / 换代 ─────────────────────────────────────────

async def dispose_foreign_instances(db, *, wait_exit_s: float = 10.0
                                   ) -> list[ExecutorInstance]:
    """平台启动期处置旧实例(lifespan 先于 worker 池与调度调用)。

    只处理 active 行里非本平台进程的(本进程名下实例归通道自管):
    进程已确认退出的直接换代(置 retired);仍在退出的按标识终止并等
    它退出,确认之前不推进换代 —— 返回待自动收口的实例行列表,由
    调用方在收口事务里按 interrupted 收口它们名下的执行。
    """
    rows = (await db.execute(
        select(ExecutorInstance).where(
            ExecutorInstance.status == "active",
            ExecutorInstance.platform_process != PLATFORM_PROCESS))).scalars().all()
    disposed: list[ExecutorInstance] = []
    for row in rows:
        if not identity_matches(row.pid, row.pid_started_at):
            await db.execute(
                update(ExecutorInstance).where(ExecutorInstance.id == row.id)
                .values(status="retired"))
            disposed.append(row)
            logger.info("executor_registry: 旧实例 %s epoch=%s 进程已退出,换代收口",
                        row.instance_id, row.epoch)
            continue
        # 仍存活:按标识终止(句柄不可得,只能按标识寻址),等退出
        terminate_by_identity(row.pid, row.pid_started_at)
        deadline = time.monotonic() + wait_exit_s
        while time.monotonic() < deadline:
            if identity_exited(row.pid, row.pid_started_at):
                break
            await _async_sleep(0.5)
        if identity_exited(row.pid, row.pid_started_at):
            await db.execute(
                update(ExecutorInstance).where(ExecutorInstance.id == row.id)
                .values(status="retired"))
            disposed.append(row)
            logger.info("executor_registry: 旧实例 %s epoch=%s 终止后确认退出,换代收口",
                        row.instance_id, row.epoch)
        else:
            # 终止不了也等不到退出:不推进换代、不收口,名下执行保持
            # 未决由恢复窗口按实例不可达分支处置(默认同主机不期望出现)
            logger.error("executor_registry: 旧实例 %s pid=%s 无法确认退出,"
                         "保持 active,执行照常续接", row.instance_id, row.pid)
    return disposed


async def retire_row(db, row_id: int) -> None:
    await db.execute(
        update(ExecutorInstance).where(ExecutorInstance.id == row_id)
        .values(status="retired"))


async def epoch_invalidated(db, instance_id: str, epoch: int) -> bool:
    """换代判定:同实例 active 行的 epoch 已越过给定值即失效。"""
    cur = (await db.execute(
        select(ExecutorInstance.epoch).where(
            ExecutorInstance.instance_id == instance_id,
            ExecutorInstance.status == "active"))).scalar()
    return cur is None or int(cur) != int(epoch)


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)
