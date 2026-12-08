"""项目加入申请(私有空间与协作项目补全 · 切片 3)。

普通项目对全体登录用户列出目录(名称、描述、成员数);非成员经本表
申请加入,或按项目的加入方式(``Project.join_mode``)直接成为成员。
一条申请的状态只走一遍::

    pending → approved | rejected | withdrawn | superseded

* ``pending``:同一人在同一项目至多一条(部分唯一索引,库层权威);
* ``approved``:成了成员,``role`` 记批准时定的角色;
* ``rejected``:驳回,``reason`` 记理由,本人可以重新申请(落新行);项目
  进入删除流程时的系统关闭也是这一态(理由写明原因,没有裁决人);
* ``withdrawn``:本人撤回;
* ``superseded``:待审批期间本人经别的路成了成员(手动添加、可直接
  加入),申请随之关闭。

库层约束:状态 CHECK;项目与申请人两级联删除 —— 项目物理删除、用户
删除都不留孤儿行。DDL 单源纪律:模型 / 迁移 0081 / fresh create_all
同形。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import UtcDateTime


class ProjectJoinRequest(Base):
    __tablename__ = "project_join_requests"

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_WITHDRAWN = "withdrawn"
    STATUS_SUPERSEDED = "superseded"
    STATUSES = (STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED,
                STATUS_WITHDRAWN, STATUS_SUPERSEDED)

    __table_args__ = (
        # 每人每项目至多一条待审批(重复提交的库层权威)
        Index("uq_project_join_requests_pending", "project_id", "user_id",
              unique=True, postgresql_where=text("status = 'pending'")),
        # 「我的申请」按人取;项目管理员的待处理清单按项目取
        Index("ix_project_join_requests_user", "user_id"),
        Index("ix_project_join_requests_project", "project_id"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn',"
            " 'superseded')",
            name="ck_project_join_requests_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=STATUS_PENDING,
        server_default=text("'pending'"))
    # 批准时定的成员角色(仅 approved)
    role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 驳回理由(仅 rejected;申请人看得到)
    reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''"))
    # 裁决人(批准 / 驳回;撤回时是申请人本人)
    decided_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, server_default=func.now())
