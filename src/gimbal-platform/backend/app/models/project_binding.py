"""ProjectBinding model — 项目资源绑定(概览右栏只读数据源,0079)。

V1.2 契约(docs/project_view/项目概览设计方案-V1.2.md §3.1):服务集成/
关联文档/快捷链接三个区块共用一张绑定表,**首版只有读面** —— 写入
(POST/PATCH/DELETE 与维护 UI)后置立项,示例数据由种子或脚本带入。
读门与成员列表同源:项目可见即可读(非成员 404 不泄露),见
``app/routers/project_scoped.py`` 的 ``GET /projects/{id}/bindings``。

url 仅收 http(s)(CHECK 钉死,前端新页签 + noopener,不托管凭据);
归属随项目生命周期(project FK CASCADE,项目删除连带清行)。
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
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import UtcDateTime

BigIntPK = BigInteger()   # PG-only(ADR-0003 #18),无 SQLite 方言分支

#: category 取值域(服务层常量单点;DB 再钉一道 CHECK)
BINDING_CATEGORIES = ("service", "document", "link")


class ProjectBinding(Base):
    __tablename__ = "project_bindings"
    __table_args__ = (
        CheckConstraint(
            "category IN ('service', 'document', 'link')",
            name="ck_project_bindings_category"),
        CheckConstraint(
            "url LIKE 'http://%' OR url LIKE 'https://%'",
            name="ck_project_bindings_url_scheme"),
        # 同区块内同地址只一行(种子重复导入幂等)
        UniqueConstraint("project_id", "category", "url",
                         name="uq_project_bindings_target"),
        # 读面按 (项目, 区块, 排序) 整序一次取出
        Index("ix_project_bindings_scope",
              "project_id", "category", "sort_order"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(128))
    # 类型说明(如「Outline · Document」),可空
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    url: Mapped[str] = mapped_column(String(512))
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
