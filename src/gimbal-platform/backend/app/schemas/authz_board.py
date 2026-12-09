"""授权看板只读的回包形状(授权体系第 3 期;行为稿 §8.3)。

三个只读端点:角色能力参照、用户授权画像、项目授权画像。回包里只有治理
元数据 —— 私有空间只给计数,令牌只给名称、状态与提示码,没有任何内容
数据(行为稿 §8.4「不越过数据面」)。
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .admin import AuditLogOut

_CAMEL = ConfigDict(populate_by_name=True)


# ── ① 角色能力参照 ──────────────────────────────────────────────────

class RefRole(BaseModel):
    model_config = _CAMEL

    role: str
    capabilities: list[str]


class RefCapability(BaseModel):
    """表 A 的一项:哪几个平台角色持有它。"""

    model_config = _CAMEL

    name: str
    roles: list[str]


class RefPlatform(BaseModel):
    model_config = _CAMEL

    roles: list[RefRole]
    capabilities: list[RefCapability]


class RefCell(BaseModel):
    """表 C 的一格:备选项的列表,备选项之间是「或」;每个备选项是一串
    合取项(「且」)。合取项是谓词缩写、``row`` 或表 A 的能力名。"""

    model_config = _CAMEL

    alternatives: list[list[str]]


class RefBehavior(BaseModel):
    model_config = _CAMEL

    key: str
    life: str
    frozen_in: list[str] = Field(alias="frozenIn")
    no_project: str = Field(alias="noProject")
    cells: dict[str, RefCell]


class RefColumn(BaseModel):
    """主体矩阵的一列:代进去求值的主体形态。"""

    model_config = _CAMEL

    id: str
    role: str | None
    owner: bool
    platform_role: str = Field(alias="platformRole")


class RefMatrix(BaseModel):
    """某一类容器的主体矩阵:格是 yes / row / platform / no 之一。"""

    model_config = _CAMEL

    columns: list[RefColumn]
    cells: dict[str, dict[str, str]]


class RefBehaviors(BaseModel):
    model_config = _CAMEL

    keys: list[str]
    table: list[RefBehavior]
    matrices: dict[str, RefMatrix]


class RefCapabilitySwitch(BaseModel):
    """能力开关:三类容器各是开(True)/ 关(False)/ 不适用(None)。"""

    model_config = _CAMEL

    name: str
    kinds: dict[str, bool | None]


class RefRowFeature(BaseModel):
    model_config = _CAMEL

    object_type: str = Field(alias="objectType")
    feature: str
    kinds: dict[str, bool]


class RefRowType(BaseModel):
    """整类随模块开关的对象类型:它的每个位跟着哪一个能力开关。"""

    model_config = _CAMEL

    object_type: str = Field(alias="objectType")
    capability: str


class RefSwitches(BaseModel):
    model_config = _CAMEL

    kinds: list[str]
    capabilities: list[RefCapabilitySwitch]
    row_features: list[RefRowFeature] = Field(alias="rowFeatures")
    row_types: list[RefRowType] = Field(alias="rowTypes")


class RefRowColumn(BaseModel):
    """行能力参照矩阵的一列:容器 × 主体形态(JWT 用户)。"""

    model_config = _CAMEL

    id: str
    kind: str
    role: str | None
    owner: bool
    maintainer: bool
    platform_role: str = Field(alias="platformRole")


class RefRowBit(BaseModel):
    """行能力参照的一行:某一对象类型上的某一位在各主体下的求值结果。"""

    model_config = _CAMEL

    feature: str
    bound: str | None
    life: str | None
    frozen_in: list[str] = Field(alias="frozenIn")
    jwt_only: bool = Field(alias="jwtOnly")
    cells: dict[str, str]
    conditions: list[str]


class RefRowObject(BaseModel):
    """某一对象类型的行能力参照矩阵。"""

    model_config = _CAMEL

    object_type: str = Field(alias="objectType")
    token_narrowing: str | None = Field(alias="tokenNarrowing")
    bits: list[RefRowBit]


class RefRowCapabilities(BaseModel):
    """行能力参照:全对象类型 × 七种主体形态(直接调 row_caps.bit 纯求值)。"""

    model_config = _CAMEL

    columns: list[RefRowColumn]
    objects: list[RefRowObject]
    fact_labels: dict[str, str] = Field(alias="factLabels")


class AuthzReferenceOut(BaseModel):
    """角色能力参照:平台三角色 × 能力面、表 C 与各容器的主体矩阵、行能力
    参照(全对象类型 × 七种主体形态)、三类项目 × 能力开关与行级功能开关。
    ``vocabulary`` 是合取项缩写的人话。"""

    model_config = _CAMEL

    platform: RefPlatform
    behaviors: RefBehaviors
    switches: RefSwitches
    vocabulary: dict[str, str]
    row_capabilities: RefRowCapabilities = Field(alias="rowCapabilities")


# ── ② 用户授权画像 ──────────────────────────────────────────────────

class TokenBrief(BaseModel):
    """令牌概要:名称、状态、提示码 —— 提示码以外没有任何标识符。"""

    model_config = _CAMEL

    id: int
    name: str
    kind: str
    status: str
    hint: str
    expires_at: datetime = Field(alias="expiresAt")
    last_used_at: datetime | None = Field(default=None, alias="lastUsedAt")
    created_at: datetime = Field(alias="createdAt")


class ProjectTokenBrief(TokenBrief):
    model_config = _CAMEL

    project_id: int = Field(alias="projectId")
    project_name: str = Field(alias="projectName")


class Membership(BaseModel):
    """所在的一个普通项目与在其中的角色。``soleAdmin`` = 他是这个项目唯一
    有效的项目管理员(停用或删除他之前要知道的事)。"""

    model_config = _CAMEL

    project_id: int = Field(alias="projectId")
    project_name: str = Field(alias="projectName")
    status: str
    role: str
    sole_admin: bool = Field(alias="soleAdmin")
    added_at: datetime | None = Field(default=None, alias="addedAt")


class UserProfileOut(BaseModel):
    """用户授权画像。``privateSpaceCount`` 只给计数:私有空间的名称与内容
    不出现。``trail`` 是落到这个人身上的授权变更流水,最新在前;每行只带
    这个页面允许展示的字段 —— ``detail`` 按动作走白名单,私有空间上的写
    不给名称与内容(对象列的资源类型是 ``private_space``,见
    ``authz/profile_trail``)。"""

    model_config = _CAMEL

    id: int
    username: str
    display_name: str | None = Field(default=None, alias="displayName")
    role: str
    is_active: bool = Field(alias="isActive")
    created_at: datetime = Field(alias="createdAt")
    capabilities: list[str]
    memberships: list[Membership]
    private_space_count: int = Field(alias="privateSpaceCount")
    personal_tokens: list[TokenBrief] = Field(alias="personalTokens")
    project_tokens: list[ProjectTokenBrief] = Field(alias="projectTokens")
    pending_tokens: list[ProjectTokenBrief] = Field(alias="pendingTokens")
    trail_total: int = Field(alias="trailTotal")
    trail: list[AuditLogOut]


# ── ③ 项目授权画像 ──────────────────────────────────────────────────

class RowFeatureState(BaseModel):
    """这个项目类型下的一个行级功能开关。"""

    model_config = _CAMEL

    object_type: str = Field(alias="objectType")
    feature: str
    enabled: bool


class MemberRow(BaseModel):
    model_config = _CAMEL

    user_id: int = Field(alias="userId")
    username: str
    display_name: str | None = Field(default=None, alias="displayName")
    is_active: bool = Field(alias="isActive")
    role: str
    sole_admin: bool = Field(alias="soleAdmin")
    added_at: datetime | None = Field(default=None, alias="addedAt")


class PendingJoin(BaseModel):
    model_config = _CAMEL

    id: int
    user_id: int = Field(alias="userId")
    username: str
    display_name: str | None = Field(default=None, alias="displayName")
    created_at: datetime = Field(alias="createdAt")


class PendingPromotion(BaseModel):
    model_config = _CAMEL

    id: int
    applicant_id: int = Field(alias="applicantId")
    applicant_name: str = Field(alias="applicantName")
    kind: str
    source_id: str = Field(alias="sourceId")
    created_at: datetime = Field(alias="createdAt")


class ProjectTokenRow(BaseModel):
    """项目令牌与它的负责人(现任;待确认的接任人另给)。"""

    model_config = _CAMEL

    id: int
    name: str
    status: str
    hint: str
    expires_at: datetime = Field(alias="expiresAt")
    holder_id: int = Field(alias="holderId")
    holder_name: str = Field(alias="holderName")
    pending_holder_id: int | None = Field(default=None, alias="pendingHolderId")
    pending_holder_name: str | None = Field(default=None, alias="pendingHolderName")


class ProjectProfileOut(BaseModel):
    """项目授权画像:仅普通项目,不含任何内容数据。``capabilities`` 是这类
    容器的能力开关;``rowFeatures`` 是逐位的行级功能开关。"""

    model_config = _CAMEL

    id: int
    name: str
    status: str
    join_mode: str | None = Field(default=None, alias="joinMode")
    created_at: datetime = Field(alias="createdAt")
    capabilities: dict[str, bool]
    row_features: list[RowFeatureState] = Field(alias="rowFeatures")
    members: list[MemberRow]
    join_requests: list[PendingJoin] = Field(alias="joinRequests")
    promotions: list[PendingPromotion]
    tokens: list[ProjectTokenRow]
