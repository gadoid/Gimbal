"""RecentVisit model — 本人最近访问(切换器「最近访问」/工作台数据源)。

DP-03 轻量版(2026-12-02):记录与读取都走**既有**可见性谓词,不新增
第二套授权 —— 不可见对象的写 404 且不落行;读侧已删/失权对象静默剔除
(项目删除经 FK CASCADE 连带清行,失权在读面过滤)。kind 枚举一次
写全 —— needs-attention 聚合将来挂本表,表不再动。每主体保留最近
200 条,写入时裁剪(低频裁剪,不设定时任务)。

写点(P1 范围)= App.vue 路由 watch 的项目分支(kind=project,
60s 去抖);scenario/suite/execution/integration_task 的写点随各自
消费页接入,API 现成。
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import UtcDateTime

BigIntPK = BigInteger()   # PG-only(ADR-0003 #18),无 SQLite 方言分支

#: kind 取值域(服务层常量单点;DB 再钉一道 CHECK)
VISIT_KINDS = ("scenario", "suite", "project", "execution",
               "integration_task")


class RecentVisit(Base):
    __tablename__ = "recent_visits"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('scenario', 'suite', 'project', 'execution', "
            "'integration_task')",
            name="ck_recent_visits_kind"),
        # upsert 键:同一主体对同一对象只一行,visit_count 累加
        UniqueConstraint("principal_id", "kind", "object_id",
                         name="uq_recent_visits_target"),
        # 读面按 (主体, 时间倒序) 取近况
        Index("ix_recent_visits_principal_visited",
              "principal_id", "visited_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    principal_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32))
    # 对象业务 id:project/suite/task/execution 存数字串,scenario 存 scenario_id
    object_id: Mapped[str] = mapped_column(String(64))
    # 归属项目(可空:私有空间对象也带;纯个人面留空)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    # 应用时钟(与 visit_store.record_visit 同源);server_default 仅兜底
    # 绕过 ORM 的直插 —— 两钟混用会让「最新一行」的判定随库 / 应用钟差翻转
    visited_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=lambda: datetime.now(UTC),
        server_default=func.now())
    visit_count: Mapped[int] = mapped_column(Integer, default=1)
