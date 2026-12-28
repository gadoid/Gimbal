"""Schemas for executions (V3 — exec_runs 每-run 明细已退场,ADR-0003 #14)。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExecutionCapabilities(BaseModel):
    """执行记录三个动作的资格(授权体系实现方案 §4.6,切片 1g-③):由后端
    求值,前端据此显隐按钮,不再按发起人或状态自推。

    只回答资格,不含状态类的资源约束:``cancel`` 还要行上的 ``cancelable``
    (执行处于可取消的状态);``delete`` 要求执行已收口(端点 409
    ``execution_not_terminal``)。``rerun`` 是「按这条记录重新发起」的资格:
    场景来源 = 对目标场景有当前执行权且其项目 active,不限发起人;集成来源 =
    订阅持有人本人且已确认;Suite 编排与入站临时调用不支持重跑,恒假。
    """

    cancel: bool = False
    delete: bool = False
    rerun: bool = False


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # 0073:只有 scenario 来源非空(其余来源恒 None,无占位)
    scenario_id: str | None
    status: str
    total_runs: int
    passed: int
    failed: int
    # S5:run.finished 携带的跳过计数(引擎 blocked/skip 口径)
    skipped: int = 0
    started_at: datetime | None
    finished_at: datetime | None
    config: dict
    # 执行时场景快照是否存在(存量行 False → 前端"导出场景"置灰)。
    has_scenario_snapshot: bool = False
    # 批次键(执行设计 §1.2):队列逐条发起的 N 条共用;单条发起/历史行
    # 为 None。列表据此渲染批徽标 + 按批筛。
    batch_id: str | None = None
    # 连续第 N 次失败(§3.2 信号列;同 owner 同 scenario 失败链长,失败单
    # 自身计入)。仅 list 端点计算填充;detail/其他消费方恒 0。
    consecutive_failures: int = 0
    # P2-2:归属台账快照(注销后带「已注销」后缀)
    owner_name: str | None = Field(default=None, alias="ownerName")
    # G1 读侧投影:展示名 = 可读活名 → 执行时快照 → 裸 id;
    # deleted = 场景行已删(快照仍是审计权威,不随删消失)。
    scenario_display_name: str = ""
    scenario_deleted: bool = False
    # Suite 重构(0073 改名):来源标记(suite = 编排执行;聚合成员
    # 执行仍是 scenario、只多记 suite_id;ad_hoc = 入站临时调用)。
    # 读侧据此区分展示与重跑语义。
    source_type: str = "scenario"
    # 来源实际版本(冻结后始终保留):scenario/suite = 十进制版本串;
    # ad_hoc 恒 None
    source_revision: str | None = None
    suite_id: int | None = None
    # RS3 §6.3(Release v4.4):版本台账面 —— 当时的生效修订表与构建
    # 身份;重跑将使用的修订由场景当前 meta.plate 决定,前端比对提示。
    plate_pins: dict | None = None
    m2_hash: str | None = None
    # W21 修订台账:场景当前声明的 meta.plate(重跑将使用;场景删 = None)
    current_plate: dict | None = None
    # 入库标准台账(版本模型 4.3 / A-3):严格门 + 首要阻塞原因
    # (working|unreviewed|external;external 按桶单独统计,不入基线
    # 分母)+ 多因证据(阻塞短路时为已收集部分)。
    baseline_eligible: bool = False
    baseline_block: str | None = None
    baseline_evidence: dict | None = None
    # 失败原因提到顶层 —— 此前只藏在 config.dispatcherError,
    # 详情页首屏看不到。终态失败单 = dispatcherError;reconcile 收敛单
    # 由 config.reconciled 表达(前端已有专项提示);成功/运行中为 None。
    error: str | None = None
    # graph 单元级取消方案:可取消标志由服务端给
    # (前端不再按 status 自推)。False 的情形:已请求取消(取消中)、legacy 链
    # graph 已认领(无单元级信号,cancel 端点 409)、终态。server 链 graph 可
    # 取消 —— 执行器跑完在飞单元后停,期间 cancel_requested=True 表示「取消中
    # (等待当前单元完成)」。Suite 编排与 POST /api/runs 带 graph 都按任务体
    # kind/链判断(后者执行 kind 仍是 scenario)。
    # 这是**状态事实**,不看主体:取消按钮 = capabilities.cancel(资格)∧ 本位。
    cancelable: bool = False
    cancel_requested: bool = False
    # 取消说明文案(服务端给,前端原样显示):取消中 → 等待的是在飞单元(graph)
    # 还是当前行(cases);终态且 config.cancelIgnored → 解释为何点了取消仍按
    # 真实结果收口。按任务体形态而非 Execution.kind 区分(同 cancelable 注释)。
    cancel_note: str | None = None
    # 取消 / 删除 / 重跑的资格(同 ExecutionCapabilities 注释)
    capabilities: ExecutionCapabilities = Field(default_factory=ExecutionCapabilities)
    # webhook v4 §7.1:令牌只读投影 —— 经哪张令牌(token_id/tokenName,
    # config.token 快照)、以谁身份(personal=属主 / platform=平台)、
    # 对账键。JWT 发起的执行皆 None;令牌面板按 tokenId 过滤。
    token_id: int | None = None
    identity_mode: str | None = None
    token_name: str | None = None
    client_ref: str | None = None


class ExecutionListItemOut(BaseModel):
    """列表行形态(M1 响应投影,PG迁移方案 §2.2 债 4 补刀):去 ``config``
    —— ``config_json`` 是凭证引用面(injectedAuths/serviceBindings),整列
    随每行列表下发是敏感面泄漏;详情页保留完整 ``config``。

    ``config_summary`` 是列表 UI 既有的四个非敏感展示字段的窄投影
    (schemeName/nRuns/parallel/stepTo/authFailFast),不携带凭证引用。"""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    # 0073:只有 scenario 来源非空(其余来源恒 None,无占位)
    scenario_id: str | None
    status: str
    total_runs: int
    passed: int
    failed: int
    skipped: int = 0
    started_at: datetime | None
    finished_at: datetime | None
    # P2-2 发起者台账快照(同 ExecutionOut.owner_name;owner 注销后由
    # serializer 附「(已注销)」)。此前 serializer 已计算但本模型未声明,
    # pydantic v2 默认忽略多余入参 → 出参静默丢弃;概览动态时间线
    # (docs/project_view/项目概览设计方案-V1.2.md §3.2)按行消费。
    owner_name: str = ""
    config_summary: dict = Field(default_factory=dict, alias="configSummary")
    has_scenario_snapshot: bool = False
    batch_id: str | None = None
    consecutive_failures: int = 0
    # G1 读侧投影(同 ExecutionOut 注释)
    scenario_display_name: str = ""
    scenario_deleted: bool = False
    # Suite 重构(0073 改名,同 ExecutionOut 注释;前端据此显示
    # 「Suite 运行」并把重跑转去运行 Suite)
    source_type: str = "scenario"
    suite_id: int | None = None
    # RS3 §6.3(Release v4.4):版本台账面 —— 当时的生效修订表与构建
    # 身份;重跑将使用的修订由场景当前 meta.plate 决定,前端比对提示。
    plate_pins: dict | None = None
    m2_hash: str | None = None
    # 入库标准台账(同 ExecutionOut;evidence 不随列表行下发,详情取)。
    baseline_eligible: bool = False
    baseline_block: str | None = None
    # 可取消标志 / 取消中 / 取消说明(同 ExecutionOut 注释)
    cancelable: bool = False
    cancel_requested: bool = False
    cancel_note: str | None = None
    # 取消 / 删除 / 重跑的资格(同 ExecutionOut 注释)
    capabilities: ExecutionCapabilities = Field(default_factory=ExecutionCapabilities)


class ExecutionListOut(BaseModel):
    """Page 信封(§4.1):既有 {items,total} 补齐 page/pageSize 即向后兼容。

    ``failedTotal``:与 ``total`` 同筛选口径的失败单数 —— 前端
    筛选行的「共 N 条 · 失败 M 条」原先 N 是全量、M 却只数当前页,分页后
    口径打架;由服务端一次 count 给全口径值。"""

    model_config = ConfigDict(populate_by_name=True)

    items: list[ExecutionListItemOut]
    total: int
    page: int = 1
    page_size: int = Field(default=200, alias="pageSize")
    failed_total: int = Field(default=0, alias="failedTotal")


class ExecutionSummaryOut(BaseModel):
    """执行记录顶部 KPI 带(执行设计 §3.5/§4.1):Execution 计数器/时间戳
    就能算的那部分 — 行级分布(耗时分布/失败原因构成)不落库,不在本
    响应里(§0 纪律 3:跨执行聚合不出来,等行级落库)。口径 = 查询者自己
    的执行(§5.1:执行的可见范围只有自己跑的,owner 隔离不因聚合放开)。"""

    model_config = ConfigDict(populate_by_name=True)

    # 统计窗(天);窗口只作用于「已完成」的量,进行中的单不受窗约束
    window_days: int = Field(default=7, alias="windowDays", ge=1, le=90)
    total_executions: int = Field(default=0, alias="totalExecutions")
    total_runs: int = Field(default=0, alias="totalRuns")
    passed_runs: int = Field(default=0, alias="passedRuns")
    failed_runs: int = Field(default=0, alias="failedRuns")
    # 运行级通过率 = passed / (passed + failed);分母 0 → None(前端显「—」)
    pass_rate: float | None = Field(default=None, alias="passRate")
    # execution 级平均时长(秒;有 started_at 与 finished_at 的终态单)。
    # 行级耗时分布不可得(不落库),只给 execution 级(§3.4 第 3 条)。
    avg_duration_sec: float | None = Field(default=None, alias="avgDurationSec")
    # 反复失败:窗内终态单里,同 scenario 连续失败 ≥3 次的 scenario 个数
    repeat_failure_scenarios: int = Field(default=0, alias="repeatFailureScenarios")
    # 进行中(queued/running)— 不受窗约束,发起中的单必须可见
    active_executions: int = Field(default=0, alias="activeExecutions")
    # 今日执行次数:活动量口径 —— 自然日
    # 锚 created_at(服务器时区零点),含进行中单,与 windowDays 的
    # 「已完成统计窗」相互独立。
    today_executions: int = Field(default=0, alias="todayExecutions")


class ExecutionRowOut(BaseModel):
    """行级状态(spec §9.1)— registry(asdict 的 snake_case)与 JSONL
    回放(camelCase 键)两种输入都收(populate_by_name),响应按别名
    序列化为 camelCase。"""

    model_config = ConfigDict(populate_by_name=True)

    seq: int
    dataset_id: str | None = Field(default=None, alias="datasetId")
    # 注入族行的条目 id(spec v2 §8);数据集行/旧 JSONL 回放缺键 → None。
    injection_id: str | None = Field(default=None, alias="injectionId")
    row_index: int = Field(default=0, alias="rowIndex")
    rep: int = 0
    # G1:数据集名投影(场景可读时;已删/不可读回落 datasetId 本身)
    dataset_name: str | None = Field(default=None, alias="datasetName")
    status: str
    case_dir: str = Field(default="", alias="caseDir")
    started_at: str | None = Field(default=None, alias="startedAt")
    finished_at: str | None = Field(default=None, alias="finishedAt")
    # B6(R11 轻量版):server 链槽位号(引擎日志 = server-engine[-N].log);
    # launch 链 / 存量行 None
    server_slot: int | None = Field(default=None, alias="serverSlot")
    # B3:行级失败原因(引擎结果错误/派发层异常;passed/canceled None)
    run_error: str | None = Field(default=None, alias="runError")


class ExecutionRowsOut(BaseModel):
    """M6(债 5):行级分页信封 —— {items,total,page,pageSize}。"""

    model_config = ConfigDict(populate_by_name=True)

    items: list[ExecutionRowOut]
    total: int = 0
    page: int = 1
    page_size: int = Field(default=200, alias="pageSize")


# ── 重跑前说明(页面稿 P15;第五步 5-5)──────────────────────────

class ReplayLineOut(BaseModel):
    """说明里的一行:``recorded`` 假 = 快照里没有这个键(旧行),前端写
    「未记录」,不拿现值补历史。"""

    key: str
    label: str
    value: str
    recorded: bool = True


class RerunPreviewOut(BaseModel):
    """``GET /executions/{id}/rerun-preview``:会沿用 / 会重新解析 / 不带过去。
    ``mode`` = replay(按配方回放)/ integration(按订阅当前确认值)/
    unsupported(Suite 编排与临时调用:只给指路,``suiteId`` / ``link`` 指向
    要重新运行的 Suite)。"""

    model_config = ConfigDict(populate_by_name=True)

    mode: str
    replayed: list[ReplayLineOut] = Field(default_factory=list)
    resolved: list[ReplayLineOut] = Field(default_factory=list)
    dropped: list[ReplayLineOut] = Field(default_factory=list)
    note: str | None = None
    suite_id: int | None = Field(default=None, alias="suiteId")
    link: str | None = None


# ── 执行上下文快照的脱敏读面(页面稿 P15;第五步 5-5)────────────

class ContextAccountOut(BaseModel):
    """一条账户引用的读面:条目名 + 账号名(``masked`` = 账号名对这位读者
    隐去;``exists`` 假 = 账户行已删)。系统 / 环境取自快照里的引用,不拿
    账户行的现值补;``envLabel`` 是环境现名(只为好认)。不出 account_id /
    credential_version / 口令。"""

    entry: str
    username: str | None = None
    masked: bool = False
    exists: bool = True
    system: str | None = None
    env_id: int | None = Field(default=None, alias="envId")
    env_label: str | None = Field(default=None, alias="envLabel")
    is_default: bool = Field(default=False, alias="isDefault")
    login_url: str | None = Field(default=None, alias="loginUrl")


class ContextAddressOut(BaseModel):
    service: str
    url: str | None = None
    source: str | None = None
    alias: str | None = None


class ContextRowBindingOut(BaseModel):
    """行级 ``@slot`` 覆盖:槽 → 条目 → 账户(按数据行注入的那一份)。"""

    slot: str
    entry: str
    username: str | None = None
    masked: bool = False
    exists: bool = True
    system: str | None = None
    env_id: int | None = Field(default=None, alias="envId")
    env_label: str | None = Field(default=None, alias="envLabel")


class ContextCarryStepOut(BaseModel):
    """按步骤的 carry 面:第几步(0-based)→ 可 carry 的字段与契约类型。"""

    step: int
    fields: dict[str, str] = Field(default_factory=dict)


class ContextExecConfigOut(BaseModel):
    id: int | None = None
    source: str | None = None
    revision: int | None = None


class ExecutionContextOut(BaseModel):
    """``GET /executions/{id}/context``:派发时冻结的执行上下文的脱敏投影。
    ``recorded`` 假 = 这条执行没有快照(旧行);``shape`` = none / cases /
    unit / integration / unknown。"""

    model_config = ConfigDict(populate_by_name=True)

    recorded: bool
    shape: str
    exec_config: ContextExecConfigOut | None = Field(default=None, alias="execConfig")
    env: dict | None = None
    slot_map: dict[str, str] = Field(default_factory=dict, alias="slotMap")
    circled: list[str] = Field(default_factory=list)
    participant_overrides: list[dict] = Field(
        default_factory=list, alias="participantOverrides")
    accounts: list[ContextAccountOut] = Field(default_factory=list)
    addresses: list[ContextAddressOut] = Field(default_factory=list)
    row_bindings: list[ContextRowBindingOut] = Field(
        default_factory=list, alias="rowBindings")
    carry_steps: list[ContextCarryStepOut] = Field(
        default_factory=list, alias="carrySteps")
    carry_rules: dict = Field(default_factory=dict, alias="carryRules")
    cred_project_id: int | None = Field(default=None, alias="credProjectId")
