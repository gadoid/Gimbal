"""ProjectDisposalStep — 项目删除内部进度表(计划 §切片 4 / 验收 13;§13.1)。

外部状态在 ``projects.status``(active / archived / deleting /
delete_failed,0067 已落列与 CHECK);本表记录**内部管线**,每
``(project, step)`` 恰一行,step ∈ quiesce(Quiescing:撤权 + 停调度
+ 处置运行任务)/ dispose(Disposing:停订阅 + 清秘密引用 + 处置
0075 Token)/ verify(Verifying:依赖清零核实 + 物理删除)。

**写入纪律**(计划:每步业务写入、进度和需要发送的 outbox 行同事务):

- 步骤的业务写入、本行进度推进、通知 outbox 行、严格审计同一事务,
  提交前任何一环失败整笔回滚,不留半截事实;
- **事实源 = 实际系统状态,不是本表**:恢复(advance)一律先按实态
  对账(订阅是否已 paused、令牌/秘密引用是否已清、执行是否已终态),
  本行只做断点定位与重试记账 —— 外部副作用(统一取消入口、webhook
  发送)不可假定事务可回滚,重复执行必须无害(避免重复删除或撤权);
- ``status``:pending(未做)/ done(完成)/ failed(失败 —— 对应
  projects.status = delete_failed;重试把项目拨回 deleting);
- ``attempts`` / ``next_retry_at``:指数退避(30s 起、封顶 30min),
  不设次数上限 —— 删除终会收口(非终态 Execution 收口即续跑),人工
  介入面暂无,台账登记此限制;
- ``objects``:本步骤已处置/观察到的对象台账 ``[{type, id}]``,恢复点
  输入(对账参考,不做事实源);审计与通知**不含秘密**(只记 id/计数)。

通知稳定键 = ``(projectId, step, 对象标识)``,随 outbox 行下发
(``project.disposal`` 事件;``deliveryId`` = 行 id,重发不变,是
接收方的去重键 —— webhook v4 §6 同款)。无去重能力的接收方以可查询
通道(GET /projects/{id} 外部状态)对账;接收方侧不去重的限制在
实施台账登记。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime

# 步骤全集(权威;DB 侧由 ck_project_disposal_step 钉死)
STEP_QUIESCE = "quiesce"
STEP_DISPOSE = "dispose"
STEP_VERIFY = "verify"
STEPS = (STEP_QUIESCE, STEP_DISPOSE, STEP_VERIFY)

# 行状态全集(权威;failed ↔ projects.status = delete_failed)
STATUS_PENDING = "pending"
STATUS_DONE = "done"
STATUS_FAILED = "failed"


class ProjectDisposalStep(Base):
    """项目删除管线单步进度(§13.1 内部状态;外部状态在 projects)。"""

    __tablename__ = "project_disposal_steps"
    __table_args__ = (
        # 每 (project, step) 恰一行(管线固定三步,恢复按行推进)
        Index("uq_project_disposal_step", "project_id", "step", unique=True),
        # worker 领取面:pending 或退避到期(组合索引)
        Index("ix_project_disposal_due", "status", "next_retry_at"),
        CheckConstraint(
            "step IN ('quiesce', 'dispose', 'verify')",
            name="ck_project_disposal_step"),
        CheckConstraint(
            "status IN ('pending', 'done', 'failed')",
            name="ck_project_disposal_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT:管线行先于项目行删除(verify 步同事务清表 + 删项目),
    # 库层禁止孤儿进度行 —— 恢复读不到半截项目
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT",
                   name="fk_project_disposal_steps_project"),
        nullable=False)
    # 发起人(删除入口的用户;物理删除后 project.deleted 主审计沿用
    # 此归属 —— 用户先行删除时 SET NULL,审计回落 project-disposal;
    # 查找恒走 (project_id, step) 前缀,不另立索引)
    initiated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL",
                   name="fk_project_disposal_steps_initiator"),
        nullable=True)
    step: Mapped[str] = mapped_column(String(16), default=STEP_QUIESCE)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_PENDING)
    # 重试记账(指数退避;事实对账不读它,读实际系统状态)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    # 已处置/观察对象台账 [{type, id}](恢复点参考;不含秘密)
    objects: Mapped[list] = mapped_column(JsonVar, default=list)
    last_error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())

    def as_object(self) -> dict[str, Any]:
        return {"id": self.id, "project_id": self.project_id,
                "step": self.step, "status": self.status,
                "attempts": self.attempts, "objects": self.objects}
