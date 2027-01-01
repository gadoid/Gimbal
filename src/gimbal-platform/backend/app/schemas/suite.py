"""Suite 域请求/响应形态(权限域二期 P1,《Suite成员层、引用分享与
浏览镜头-设计方案》§9)。

P1 口径:无发布(P2)、无引用(P2)—— publish/share 相关形态留后续
迭代再入本模块。分页信封与字段投影按 M4 既有口径(list 用 Page 形态)。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SuiteCreateIn(BaseModel):
    """name 可省略:服务端生成不重名的草稿名(「未命名 Suite N」,
    重构方案:画布首次拖入创建草稿);带 name 的创建不是草稿。
    UPC M4 切片 12(D6):全局 POST = 缺省归属面(创建者默认私有空间);
    ``projectId`` 字段随项目路径退役 —— 请求体再带一律 422 指路
    (不静默忽略,ProjectPatchIn._reject_default_env 同款)。"""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str = Field(default="", max_length=512)

    @model_validator(mode="before")
    @classmethod
    def _reject_project_id(cls, data: Any) -> Any:
        if isinstance(data, dict) and "projectId" in data:
            raise ValueError(
                "projectId 已退役:项目内新建走 "
                "POST /projects/{id}/suites(路径 = 唯一归属)")
        return data


class SuitePatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    # 完成编排时清除草稿标记(重构方案:正式名称在此填、草稿在此清)
    clearDraft: bool = False


class CompositionMemberIn(BaseModel):
    """composition 的成员行:顺序即列表顺序(聚合发起序/串联链路序/
    扇出源在首位);role 见 suite_members.role。"""

    scenarioId: str = Field(min_length=1, max_length=128)
    role: Literal["main", "before", "after"] = "main"


class SuiteCompositionIn(BaseModel):
    """整体保存(重构方案 PUT /suites/{id}/composition):模式、成员
    及顺序、编排配置一次落库;rev 乐观锁,冲突 409 附最新内容。"""

    rev: int
    mode: Literal["aggregate", "chain", "fanout", "compose"] = "aggregate"
    members: list[CompositionMemberIn] = Field(max_length=100)
    modeConfig: dict = Field(default_factory=dict)


class SuiteMembersAddIn(BaseModel):
    scenarioIds: list[str] = Field(..., min_length=1)


class SuiteMembersOrderIn(BaseModel):
    """整表排序:按列表顺序重编 sort(0..n-1)。"""

    scenarioIds: list[str] = Field(..., min_length=1)


class SuiteCapabilities(BaseModel):
    """套件行级能力位(DP-08 一期;services/row_caps 单源求值):类型开关
    (§7 L3)∧ 表 B 授权谓词 ∧ 行状态。True = 入口对当前主体开放,端点仍
    各自把关;False 的格前端隐藏入口。``copy`` 只说源侧,目标项目由目标侧
    的创建门另判。"""

    edit: bool
    run: bool
    # ``copy`` 与 BaseModel.copy 同名,字段名加下划线、线上名保持 copy
    copy_: bool = Field(alias="copy")
    share: bool
    promote: bool
    publish: bool
    unpublish: bool
    transfer: bool
    delete: bool


class SuiteSummaryOut(BaseModel):
    suiteId: int
    name: str
    description: str
    visibility: str
    # 所属项目 id(第六轮 P1-01:创建回包要能直接同步真实归属 —— 新建画布
    # 直接运行同套工作配置;null = 私有空间,与详情面同口径)
    projectId: int | None = None
    mode: str
    memberCount: int
    rev: int = 0
    isDraft: bool = False          # mode_config.draft 投影(列表「草稿」标记)
    createdAt: str | None = None
    updatedAt: str | None = None
    # 最近运行摘要(重构方案 02 列):**只算本人发起**(不变量 2),
    # kind = suite_graph(编排)/ batch(聚合批次);无本人发起 = None。
    latestRun: dict | None = None
    # 发布者名(display_name 优先;仅列表端点填充)—— 公共场景集页
    # 「发布者」列,其余端点为 None 不受影响。
    ownerName: str | None = None
    # publish 回执:本次级联发布的成员(数据集一并公开,§7.9)
    publishedMembers: list[str] | None = None
    # 行级能力位 + 公共副本存在性(项目镜头列表 / 详情 / 保存回包恒带;
    # 全局聚合列表为 None)
    capabilities: SuiteCapabilities | None = None
    hasPublicCopy: bool | None = None


class SuitePageOut(BaseModel):
    items: list[SuiteSummaryOut]
    total: int
    page: int
    pageSize: int


class SuiteMemberOut(BaseModel):
    scenarioId: str
    name: str
    module: str
    visibility: str
    role: Literal["main", "before", "after"] = "main"
    sort: int
    addedAt: str | None = None


class SuiteDetailOut(BaseModel):
    suiteId: int
    name: str
    description: str
    visibility: str
    # S7.1:所属项目 id(第五轮评审 P1-01 补齐详情面 —— 列表面已有、
    # 详情漏了;私有空间 = 真实容器行 id,null 仅理论上存在(套件恒挂
    # 归属行)。前端管理 / 编排页据此确定执行配置的工作选择上下文:
    # 修前拿不到 → 弹窗不显选择器,同一套工作配置从不同入口运行得到
    # 不同的执行参数)
    projectId: int | None = None
    mode: str
    memberCount: int
    rev: int = 0
    isDraft: bool = False
    modeConfig: dict | None = None
    createdAt: str | None = None
    updatedAt: str | None = None
    members: list[SuiteMemberOut]
    # 行级能力位(详情恒带)+ 公共副本存在性。入口显隐一律读能力位;
    # 旧的 access / canEdit / canRun / canShare 投影已退役(授权体系切片 1g)
    capabilities: SuiteCapabilities | None = None
    hasPublicCopy: bool | None = None


class SuiteLookupItem(BaseModel):
    """场景反查所属 suite(GET /api/scenarios/{id}/suites)。"""

    suiteId: int
    name: str
    memberCount: int
    ownerName: str = ""
