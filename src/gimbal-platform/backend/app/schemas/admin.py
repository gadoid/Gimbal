"""Admin 查询面的回包形状(P2-3 审计日志;授权体系第 3 期起授权看板复用)。

``AuditLogOut`` 原先定义在 ``routers/admin.py``;授权看板的用户授权画像要带
一页本人的授权变更流水,回包形状从这里取,组件名不变(契约里仍叫
``AuditLogOut``)。
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .page import PageOut


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    actor_id: int | None = Field(default=None, alias="actorId")
    actor_name: str = Field(default="", alias="actorName")
    action: str
    resource_type: str | None = Field(default=None, alias="resourceType")
    resource_id: str | None = Field(default=None, alias="resourceId")
    detail: dict = Field(default_factory=dict)
    created_at: datetime = Field(alias="createdAt")


class AuditLogPage(PageOut[AuditLogOut]):
    """M4 Page 信封(§6.3)+ 可过滤动作词表 + 授权变更类动作(看板的流水
    按「授权变更」筛时,前端据此给 chip;授权体系第 3 期)。"""

    actions: list[str] = Field(default_factory=list)
    authz_actions: list[str] = Field(default_factory=list, alias="authzActions")
