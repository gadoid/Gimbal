"""执行运行时注册表(UPC M3 0073,计划切片 3A)。

两张 0073 平台结构表,运行事实只在平台库一处:

* :class:`ExecutorInstance` —— 半常驻通道执行器实例登记。只有半常驻
  通道的实例登记本表,单次场景执行的短生命周期执行器不登记。存活性
  以进程标识(PID + 进程创建时刻,不是裸 PID)为准,带实例凭据的
  探活只作旁证;心跳由平台自己写,只登记、不作失联判据。epoch 只在
  旧进程确认退出后随实例重建原子加一;``issued_count`` 签发事务递增、
  实例重建归零、不随执行删除下降(键索引规模上限的判定量)。运行时
  语义(换代/终止/签发)随 3B 接入,0073 只建结构。
* :class:`IntegrationCancellationOutbox` —— 取消投递 outbox。以
  execution_id 唯一,保存请求快照(含首次取消的来源:user / timeout /
  revocation)、尝试次数、退避时刻与 pending/delivered/unreachable
  状态;对 executions 的外键 RESTRICT —— 未决执行的取消证据不随执行
  删除消失,与非终态执行不可删的 409 规则互为表里。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime


class ExecutorInstance(Base):
    """执行器实例登记(0073;运行时接入见 3B)。"""

    __tablename__ = "executor_instances"
    __table_args__ = (
        # 同一稳定 instance_id 的每次重建是一行,epoch 单调区分代际
        Index("uq_executor_instance_generation", "instance_id", "epoch",
              unique=True),
        CheckConstraint(
            "status IN ('active', 'retired')", name="ck_executor_instance_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # 稳定实例标识(半常驻通道的执行器自报名;重建不换名、换代际)
    instance_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 可达端点(签发与取消投递按本表解析,不另存配置)
    endpoint: Mapped[str] = mapped_column(String(512), nullable=False)
    # 实例认证凭据的加密引用(实例进程启动时生成、随进程消亡,与
    # epoch 一一对应;陈旧请求因凭据不符被拒)
    auth_secret_enc: Mapped[str] = mapped_column(Text, nullable=False)
    # 所属平台进程标识(多副本/跨主机须另行验证,默认单平台进程)
    platform_process: Mapped[str] = mapped_column(String(128), nullable=False)
    # 进程标识 = PID + 进程创建时刻(判活与终止都要求两者一致;PID 被
    # 复用而创建时刻不同 = 已退出,不得终止它)
    pid: Mapped[int] = mapped_column(Integer, nullable=False)
    pid_started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 代际:只在旧进程确认退出后随实例重建原子加一(3B 换代判据)
    epoch: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # 签发计数:签发事务在实例行锁内先判后加;实例重建归零,不随执行
    # 删除下降(键索引规模上限的单调判定量)
    issued_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa_text("0"))
    # 平台侧心跳登记(只登记,不作失联判据)
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    # 实例租约(3B:worker 存活只看心跳租约)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active",
        server_default=sa_text("'active'"))
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now())


class IntegrationCancellationOutbox(Base):
    """协作取消投递 outbox(0073;worker 消费面见 3B)。"""

    __tablename__ = "integration_cancellation_outbox"
    __table_args__ = (
        # 一条未决执行至多一行待投递取消;收口事务同删不论状态
        CheckConstraint(
            "status IN ('pending', 'delivered', 'unreachable')",
            name="ck_cancellation_outbox_status"),
        CheckConstraint(
            "cancel_source IN ('user', 'timeout', 'revocation')",
            name="ck_cancellation_outbox_source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # RESTRICT:带 outbox 行的执行不可删(库级不变量);终态执行名下
    # 恒无 outbox 行(收口同事务清理),删除执行不需要连带处理
    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="RESTRICT"),
        unique=True, nullable=False)
    # 首次取消的来源(收口分类:canceled(user/revocation) vs timeout)
    cancel_source: Mapped[str] = mapped_column(String(16), nullable=False)
    # 请求快照(取消意图的全部上下文;与 cancel_source 同拍写入)
    request_snapshot: Mapped[dict] = mapped_column(JsonVar, default=dict)
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sa_text("0"))
    # 退避时刻(outbox worker 以租约 CAS 认领、退避重试)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending",
        server_default=sa_text("'pending'"))
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now())
