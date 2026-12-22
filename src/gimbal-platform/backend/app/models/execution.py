"""Execution model(V3)+ 执行快照/行级明细拆表(M2)+ 平台结构(0073)。

Execution 是用户触发的场景执行:run_dispatcher 逐行 fan-out 经
执行器 server 实例(``gimbal_server_session``,POST /runs + SSE;
B6③ 后恒此链),只更新本表计数器;
每-run 明细自 M2 起入 ``execution_rows``(吸收 JSONL,M6 转正为读写面)。

M2(PG迁移方案 §2.2):
* **拆表**:scenario_snapshot 大 JSON 移入 ``execution_snapshots``
  (1:1,整删语义 CASCADE)—— 列表查询天然不碰快照;rerun 不依赖快照
  (用 config_json 重建配方 + 现查场景),快照唯一消费方是
  ``GET /executions/{id}/scenario-snapshot`` 端点。
* **台账三件套**:owner_id FK SET NULL + owner_name 快照(执行记录是
  审计级数据,必须比用户活得久,列表对孤儿行显示「已注销」)+
  scenario_name 快照(场景删了执行仍可读)。

UPC M3 0073(计划切片 3A):执行行升级为运行注册表 —— ``kind`` 改名
``source_type``(值 scenario/suite/integration_subscription/ad_hoc,原
suite_graph/adhoc),``project_id`` 改名 ``project_id_snapshot`` 并补
``project_uid_snapshot`` 双键;新增来源(source_id/source_revision)、
问责(``principal_id_snapshot``,列级 NOT NULL 无 FK)、Integration
软引用五列与派发协议列(dispatch_state 族)。八条 CHECK 与
``trg_execution_once_written`` 触发器在迁移与 create_all 两路径同形:
约束文本单源 = :data:`EXECUTION_CHECK_CONSTRAINTS`,触发器 DDL 单源 =
:data:`EXECUTION_ONCE_WRITTEN_DDL`(迁移 / ensure_schema_sync fresh
路径 / 测试 conftest 三处共用,与 0071/0072 同纪律)。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Float, ForeignKey, Index, Integer,
    String, Text, Uuid, false, func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime

# Execution.status values (V3 dispatcher lifecycle)
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
STATUS_CANCELED = "canceled"

# ── 0073:source_type 取值(原 kind;suite_graph→suite、adhoc→ad_hoc)──
SOURCE_SCENARIO = "scenario"
SOURCE_SUITE = "suite"
SOURCE_INTEGRATION = "integration_subscription"
SOURCE_ADHOC = "ad_hoc"

# ── 0073:库级约束(迁移与 create_all 同形;条件全部 NULL 安全)──────
# 守住的不变量见计划「执行行约束」表:来源必填可验证、项目双快照不半截、
# 冻结后始终有实际版本、只有 Integration 进派发协议、签发标记三列同进
# 同出、unknown 只落已签发行、accepted 必有 runId、先冻结后签发。
EXECUTION_CHECK_CONSTRAINTS: tuple[tuple[str, str], ...] = (
    ("ck_execution_source",
     ("source_type IN ('scenario', 'suite', 'integration_subscription', 'ad_hoc') "
     "AND ((source_type = 'scenario') = (scenario_id IS NOT NULL)) "
     "AND (source_type <> 'scenario' OR scenario_id = source_id)")),
    ("ck_execution_project_snapshot",
     ("((project_id_snapshot IS NULL) = (project_uid_snapshot IS NULL)) "
     "AND ((source_type = 'ad_hoc') = (project_id_snapshot IS NULL))")),
    ("ck_execution_source_revision",
     ("(source_type = 'ad_hoc' OR status IN ('queued', 'failed', 'canceled') "
     "OR source_revision IS NOT NULL)")),
    ("ck_execution_integration_columns",
     ("((source_type = 'integration_subscription' "
     "AND subscription_id IS NOT NULL AND template_id IS NOT NULL) "
     "OR (source_type <> 'integration_subscription' "
     "AND subscription_id IS NULL AND template_id IS NULL "
     "AND template_revision IS NULL AND exec_config_id IS NULL "
     "AND exec_config_revision IS NULL AND launch_id IS NULL "
     "AND executor_instance_id IS NULL AND executor_instance_epoch IS NULL "
     "AND executor_run_id IS NULL AND accepted_at IS NULL "
     "AND dispatch_reason IS NULL AND dispatch_state = 'pending'))")),
    ("ck_execution_dispatch_state",
     ("dispatch_state IN ('pending', 'accepted', 'unknown') "
     "AND ((launch_id IS NULL) = (executor_instance_id IS NULL)) "
     "AND ((launch_id IS NULL) = (executor_instance_epoch IS NULL)) "
     "AND (dispatch_state = 'pending' OR launch_id IS NOT NULL) "
     "AND (status IN ('queued', 'running') OR dispatch_state <> 'unknown')")),
    ("ck_execution_dispatch_reason",
     ("(dispatch_reason IS NULL OR dispatch_reason IN "
     "('response_lost', 'reconcile_unavailable', 'unknown_outcome')) "
     "AND ((dispatch_state = 'unknown') = (dispatch_reason IS NOT NULL))")),
    ("ck_execution_accepted",
     ("((executor_run_id IS NULL) = (accepted_at IS NULL)) "
     "AND (dispatch_state <> 'accepted' OR executor_run_id IS NOT NULL) "
     "AND (executor_run_id IS NULL OR dispatch_state IN ('accepted', 'unknown'))")),
    ("ck_execution_signing_status",
     ("(launch_id IS NULL OR (status IS DISTINCT FROM 'queued' "
     "AND (source_type = 'ad_hoc' OR source_revision IS NOT NULL)))")),
)

# ── 0073:一经写入不可改、不可清(只允许从 NULL 写入一次,同值重写放行)──
# 覆盖列 = 签发标记(launch_id/executor_instance_id/executor_instance_
# epoch)、问责快照、来源与项目快照、冻结的配置快照与实际版本 —— 收口门
# 与 3C 读权矩阵都建立在它们之上,任何写面不得抹掉。
EXECUTION_ONCE_WRITTEN_COLUMNS: tuple[str, ...] = (
    "source_type", "source_id", "scenario_id",
    "project_id_snapshot", "project_uid_snapshot", "principal_id_snapshot",
    "subscription_id", "template_id", "template_revision",
    "exec_config_id", "exec_config_revision", "source_revision",
    "launch_id", "executor_instance_id", "executor_instance_epoch",
    "executor_run_id", "accepted_at",
)

EXECUTION_ONCE_WRITTEN_DDL: tuple[str, ...] = (
    "CREATE OR REPLACE FUNCTION execution_guard_once_written() "
    "RETURNS trigger AS $fn$ "
    "BEGIN "
    "IF "
    + " OR ".join(
        f"(OLD.{c} IS NOT NULL AND NEW.{c} IS DISTINCT FROM OLD.{c})"
        for c in EXECUTION_ONCE_WRITTEN_COLUMNS)
    + " THEN "
    "RAISE EXCEPTION 'execution_once_written: once-written column of "
    "execution % cannot be changed or cleared', OLD.id "
    "USING ERRCODE = '23514'; "
    "END IF; "
    "RETURN NEW; "
    "END; $fn$ LANGUAGE plpgsql",
    "DROP TRIGGER IF EXISTS trg_execution_once_written ON executions",
    ("CREATE TRIGGER trg_execution_once_written BEFORE UPDATE ON executions "
    "FOR EACH ROW EXECUTE FUNCTION execution_guard_once_written()"),
)


class Execution(Base):
    __tablename__ = "executions"

    # RS3（Release v4.4 §6.3）：生效修订表与构建身份
    plate_pins: Mapped[dict | None] = mapped_column(JsonVar, nullable=True)
    m2_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 入库标准(版本模型 4.3 / A-3,0020):执行的定义侧可信度台账。
    # eligible = 严格门(自举指标分子):无受管系统 working ∧ 钉定修订
    # 下用到的接口全已评审 ∧ 无 external 服务;block = 首要阻塞原因
    # working | unreviewed | external(external 按桶单独统计,不入基线
    # 分母);evidence = 多因全量证据(阻塞短路时为已收集部分)。
    # 平台侧合成判定,与执行器事件流(execution_events)无关。
    baseline_eligible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false())
    baseline_block: Mapped[str | None] = mapped_column(String(16), nullable=True)
    baseline_evidence: Mapped[dict | None] = mapped_column(JsonVar, nullable=True)
    # (owner_id, id) 复合(0005 升级原单列 owner 索引):列表/汇总/streak
    # 均为 owner 过滤 + id 倒序,前缀吃过滤、后缀吃倒序扫
    __table_args__ = (
        Index("ix_executions_owner_id", "owner_id", "id"),
        # suite 归属查询索引:0014 迁移建,模型侧补声明
        Index("ix_executions_suite", "suite_id"),
        # 入站调用排查面(webhook v4 §7.1):令牌按本列查「经由我令牌的
        # 执行」;JWT 发起的执行恒 NULL
        Index("ix_executions_caller", "token_id"),
        # clientRef 幂等(入站执行参数设计 2026-11-13 决策 8;0056 建):
        # 外部投递天然 at-least-once,(身份, client_ref) 部分唯一 ——
        # 令牌维度与 JWT(user)维度各一条;派发侧预查 + IntegrityError
        # 兜底映射 409 duplicate_client_ref。rerun 不回放 clientRef
        # (与 batchId 同口径),不与索引冲突。
        Index("uq_executions_token_client_ref", "token_id", "client_ref",
              unique=True,
              postgresql_where=sa_text(
                  "token_id IS NOT NULL AND client_ref IS NOT NULL"),
              sqlite_where=sa_text(
                  "token_id IS NOT NULL AND client_ref IS NOT NULL")),
        Index("uq_executions_user_client_ref", "owner_id", "client_ref",
              unique=True,
              postgresql_where=sa_text(
                  "token_id IS NULL AND client_ref IS NOT NULL"),
              sqlite_where=sa_text(
                  "token_id IS NULL AND client_ref IS NOT NULL")),
        # 0073 约束族(文本单源 EXECUTION_CHECK_CONSTRAINTS,迁移与
        # create_all 同形)
        *(CheckConstraint(cond, name=name)
          for name, cond in EXECUTION_CHECK_CONSTRAINTS),
    )

    # BIGINT:执行面所有外键的根
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # ── 来源(0073:占位写入退役,scenario_id 只在 scenario 形态非空)──
    # 库场景的业务 ID;suite/ad_hoc/integration 一律 NULL(ck_execution_
    # source 钉死)。列表按场景筛选/重跳场景链接只看 scenario 形态。
    scenario_id: Mapped[str | None] = mapped_column(
        String(128), index=True, nullable=True)
    # 台账快照:场景删除后仍可读(空串 = 场景已删且名字不可考)
    scenario_name: Mapped[str] = mapped_column(String(255), default="")
    # 执行来源(0073,原 kind 列改名):scenario = 单场景/聚合批次成员;
    # suite = 编排执行(原 suite_graph);integration_subscription =
    # 订阅调度(3B 接入);ad_hoc = 临时调用(原 adhoc)。与队列层
    # execution_jobs.kind(cases/graph/debug)同名不同层、值域互斥。
    source_type: Mapped[str] = mapped_column(String(32), default=SOURCE_SCENARIO)
    # 来源定位(0073,列级 NOT NULL):scenario 写场景业务 ID(与
    # scenario_id 同值,ck_execution_source 钉死);suite 写 Suite 数字
    # 主键;integration_subscription 写订阅数字主键;ad_hoc 写本次调用
    # 的 runId。来源必填、可验证,不再有占位写入。
    source_id: Mapped[str] = mapped_column(String(128))
    # 来源实际版本(冻结后始终保留;trg_execution_once_written 护住):
    # scenario/suite 用十进制版本(composer_scenarios.revision / suite.
    # rev);Integration 用 ``tpl:<template_revision>:fp:<指纹>``;ad_hoc
    # 恒 NULL(ck_execution_source_revision 放行)。
    source_revision: Mapped[str | None] = mapped_column(
        String(128), nullable=True)
    # 编排执行的归属 Suite(聚合成员执行同样落 suite_id 供 21 页归并)。
    # 有意不加 FK:执行台账归执行人,历史不随 Suite 删除消失(21 页
    # 对已删 Suite 降级为纯文本名)。
    suite_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ── 问责快照(0073)──────────────────────────────────────────
    # 台账语义:人走执行留(SET NULL + 姓名快照;权限方案 §4.3)
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    owner_name: Mapped[str] = mapped_column(String(128), default="")
    # 实际发起主体(0073,列级 NOT NULL、无 FK):用户发起写本人、令牌
    # 发起写令牌的问责主体(0075 起即 principal_id)、订阅调度写订阅
    # 当时的 holder;owner_id 置空或用户删除都不触碰它,3C 的 ad_hoc
    # 读权以它定位。由共用创建服务在 INSERT 时写入,trg_execution_
    # once_written 禁止事后改写。
    principal_id_snapshot: Mapped[int] = mapped_column(BigInteger)
    # ── 项目双快照(0073,原 project_id 列改名;ad_hoc 双键为空)────
    # 3C 的 AC-53 双键定位 = project_uid_snapshot = projects.project_uid
    # AND project_id_snapshot = projects.id(同数字 ID 重建不复活)。
    project_id_snapshot: Mapped[int | None] = mapped_column(
        Integer, nullable=True, index=True)
    project_uid_snapshot: Mapped[str | None] = mapped_column(
        Uuid, nullable=True)
    # ── Integration 来源快照(0073,软引用不设 FK;活跃外键只在订阅行)──
    # 只有 source_type='integration_subscription' 非空(ck_execution_
    # integration_columns);exec_config_id/exec_config_revision 冻结派发
    # 时实际解析到的配置与版本(订阅行上的绑定/快照是活跃面)。
    subscription_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    template_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    template_revision: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    exec_config_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    exec_config_revision: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    # ── 派发协议(0073;M3 只有 Integration 接入,scenario/suite/ad_hoc
    # 恒 pending、launch_id 与 dispatch_reason 为空,不满足未决谓词)───
    # pending / accepted / unknown;列级 NOT NULL —— IN (...) 才判得出
    # 真假,未决谓词(unknown ∨ (pending ∧ launch_id 非空))才落得住。
    dispatch_state: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending",
        server_default=sa_text("'pending'"))
    # 签发标记:签发短事务在 POST 之前提交写入,同时写入目标实例两列,
    # 此后不可改、不可清(trg_execution_once_written);非空即表示可能
    # 已向该实例发出请求 —— 收口门按它判定。
    launch_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    executor_instance_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    executor_instance_epoch: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    # accepted 再写 runId 与墙钟起点;转 unknown 保留两者
    executor_run_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    # response_lost / reconcile_unavailable / unknown_outcome;只在
    # dispatch_state='unknown' 时非空,离开 unknown 即清空
    dispatch_reason: Mapped[str | None] = mapped_column(
        String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_QUEUED)
    # queued / running(认证解析通过、行分发开始)/ done / failed / canceled
    # 批次键(执行设计 §1.2/§6):前端队列一次挑 N 条逐条发起时共用一个
    # batch_id,执行记录据此归并展示。平台一次只发一条的语义不变 —— 批
    # 只是归并键,没有批级执行策略(串行/并行/失败即停)。单条发起(运行
    # 对话框/重跑)为 NULL,记录页按无批单条渲染。历史行 NULL = 批功能
    # 上线前,合法状态不迁移。
    batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    # run.finished 携带的 skipped 计数落库(此前只留在 result.json
    # 工件,台账列缺失)。存量行 0 = 无跳过口径,不回填。
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    # V3 dispatcher recipe: {runId, scenarioId, dataSetIds,
    # injectedAuths, serviceBindings, stepTo, nRuns, parallel}
    # (执行环境键不再写入,ADR-0003 #13;存量历史行仍含旧键,读侧按键驱动渲染)
    #
    # **outputs 是唯一例外键**(webhook 设计 v3 §5.5/D10):单 case 执行
    # (total_runs==1)在行完成处把脱敏后的提取产物写进
    # ``config_json.outputs``,供终态回调组装;多行执行不写。config_json
    # 本是纯值配方(凭证引用面)—— 除 outputs 外**禁止**再把运行产物
    # 塞进配方(新产物面找自己的列/表)。
    config_json: Mapped[dict] = mapped_column(JsonVar, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True
    )
    # ── 入站调用台账(webhook v4 §7.1)──────────────────────────
    # token_id = 发起本次执行的访问令牌;JWT(前端)发起的执行为
    # NULL → 不写投递行、不回调。FK SET NULL:令牌随用户删除后执行
    # 台账保留,追溯靠 config_json.token 快照。
    token_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("access_tokens.id", ondelete="SET NULL",
                               name="fk_executions_token_id"),
        nullable=True)
    # 调用方自定义引用键(≤128,回调原样带回,调用方对账用)
    client_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 本执行的回调路径覆盖(只允许路径段);空 = 令牌 callback_url 根路径
    callback_path_override: Mapped[str | None] = mapped_column(
        String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now()
    )


class ExecutionSnapshot(Base):
    """执行时来源快照(M2 拆表;0073 列随主表改名/扩列)。

    ``source_snapshot``:dispatch 同拍复制的 payload 容器(场景/编排/
    临时调用组装产物)—— 来源后改不影响历史单"当时跑了什么"的导出;
    敏感度与 composer_scenarios.payload 同级(读侧同按 owner 收紧),
    随执行整删。
    ``execution_context_snapshot``:派发时冻结的执行上下文(纯值、无
    明文)—— 集成订阅链是解析 DTO(恢复期同键重建直接取它,不再调
    plate),库场景链是账户引用 / 地址 / carry / 映射(Worker 只消费);
    0073 只建列,写面随 3B 与执行上下文快照专项接入。
    一对一放本表 = 列表不加载大 JSON。
    """

    __tablename__ = "execution_snapshots"

    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_snapshot: Mapped[dict] = mapped_column(JsonVar, default=dict)
    execution_context_snapshot: Mapped[dict | None] = mapped_column(
        JsonVar, nullable=True)


class ExecutionRow(Base):
    """单元级明细台账（行级建表；单元化）。

    此前 = 行级（dataset/injection × row_index × rep）；现
    ``unit_id``（别名+展开序号，与执行器事件标签一致）、``branch``
    （分支维度）、``attempts``（乘法执行次数）成为主键面，dataset/
    injection/row_index 保留为单元属性。写入点 = 每单元终态即 upsert
    （由执行器事件投影，平台不自行写行状态）。行级时代的
    空.unit_id 存量行已随 pre-M6 执行清除下线（开发期数据直接改造，
    不留读侧兼容）。
    """

    __tablename__ = "execution_rows"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE")
    )
    seq: Mapped[int] = mapped_column(Integer)
    # 单元标识(与执行器 unit 标签一致;恒非空)
    unit_id: Mapped[str] = mapped_column(String(255), default="")
    # 分支维度(graph 括号/主体;单场景恒 main)
    branch: Mapped[str] = mapped_column(String(16), default="main")
    # P2-01:乘法执行次数(n_runs run 数 + 各 run 内重试数)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    dataset_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 注入族行的条目 id;数据集行缺省 None
    injection_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    row_index: Mapped[int] = mapped_column(Integer, default=0)
    rep: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24))
    # 软引用:工件按 CASE_RETENTION_DAYS 周期清扫,行长期保留 ——
    # 前端对已清扫工件显示「已过期清扫」而非死链(M1)。
    case_dir: Mapped[str] = mapped_column(String(255), default="")
    started_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True
    )
    # server 链执行本行的槽位号
    # ——对应 run 目录下 server-engine.log(槽位 0)/ server-engine-N.log。
    # launch 链与旧行为 None(引擎日志在 case 目录自带)。
    server_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 行级失败原因入库 —— 此前仅
    # 存于工件(两击可达),顶层 error 只覆盖 dispatcher 级。两类来源:
    # 引擎结果错误(runError)与派发层异常(error,plate/熔断/未知)。
    # passed/canceled 行为 None;TEXT 不截断(写入口统一 [:2000] 防超长)。
    run_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 事件流折叠的终态键:同 (execution_id, seq) 后行覆盖前行
    __table_args__ = (
        # 事件流折叠的终态键:同 (execution_id, seq) 后行覆盖前行;
        # upsert 冲突面,M6 写路径依赖
        Index("uq_execution_row_seq", "execution_id", "seq", unique=True),
    )


class ExecutionStep(Base):
    """步骤结果:每个 ``step.end`` 一行。

    报告从本表渲染(不读文本日志);保留期随执行行——没有独立清扫,
    执行删除 CASCADE。事件 / 证据表 14 天清扫后,失败步骤的请求与
    响应摘要仍在 ``failure_evidence``(引擎侧已脱敏 + 16K 截断)。

    唯一键 (execution_id, row_seq, unit, attempt, step_id):
    * ``row_seq``:逐行链(数据集行 × 注入)的行号,与 execution_rows.seq
      同值;graph 链一次执行多单元,无行号,记 -1,按 ``unit`` 归属。
    * ``attempt``:执行器 attempt 标签("1.1"、"1.2"……)。重试 / 乘法
      执行的每次尝试各占一行,后一次不覆盖前一次的失败现场。
    """

    __tablename__ = "execution_steps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True,
                                    autoincrement=True)
    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE")
    )
    row_seq: Mapped[int] = mapped_column(Integer, default=-1)
    unit: Mapped[str] = mapped_column(String(255), default="")
    attempt: Mapped[str] = mapped_column(String(16), default="")
    step_id: Mapped[str] = mapped_column(String(64))
    # 引擎事件 seq(执行域单调,ingester 重映射后):同一单元内步骤排序
    event_seq: Mapped[int] = mapped_column(Integer, default=0)
    step_name: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    call_summary: Mapped[str] = mapped_column(String(1024), default="")
    status: Mapped[str] = mapped_column(String(16))
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    assertion_count: Mapped[int] = mapped_column(Integer, default=0)
    assertion_passed: Mapped[int] = mapped_column(Integer, default=0)
    assertions: Mapped[list] = mapped_column(JsonVar, default=list)
    extracts: Mapped[list] = mapped_column(JsonVar, default=list)
    failure_evidence: Mapped[dict | None] = mapped_column(JsonVar, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    __table_args__ = (
        Index("uq_execution_step_key", "execution_id", "row_seq", "unit",
              "attempt", "step_id", unique=True),
    )


class ExecutionEvent(Base):
    """执行事件/日志统一落库面（P2-02/C2）。

    执行器 jsonl 事件流（kind='event'）与结构化日志（kind='log'）共用
    一张表：标签列（category/module/service/protocol/unit/attempt/step）
    建索引支撑日志分析页（P2-07）组合筛选；``payload`` 存原始内容
    （事件 model_dump / 日志行 JSON）。``call.exchange`` 的证据体拆
    ``ExecutionEventEvidence``，主表 message 只留摘要。
    """

    __tablename__ = "execution_events"

    # BIGINT:每条事件/日志行消耗一个号,是
    # int4(约 21 亿)上限最先用尽的列;保留期清扫只删数据不回收号
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True,
                                    autoincrement=True)
    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE")
    )
    # event:执行域单调语义序(SSE 续传锚);log:负数轴跨批递减,仅为
    # (execution_id, seq) 唯一性令牌 + 恢复重跑续接,**无序语义** ——
    # 日志排序读侧一律用 (ts, id),勿再按 seq 排(结构化日志设计 AD4)
    seq: Mapped[int] = mapped_column(Integer)
    ts: Mapped[datetime] = mapped_column(UtcDateTime)
    kind: Mapped[str] = mapped_column(String(8))          # event | log
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    category: Mapped[str | None] = mapped_column(String(24), nullable=True)
    module: Mapped[str | None] = mapped_column(String(128), nullable=True)
    service: Mapped[str | None] = mapped_column(String(128), nullable=True)
    protocol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 调用边界端点标识（P3 收尾信封完整：view_hints.endpoint_id 或
    # service/method/path 推导），0010 迁移补列
    endpoint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempt: Mapped[str | None] = mapped_column(String(16), nullable=True)
    step: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JsonVar, default=dict)

    __table_args__ = (
        Index("uq_execution_event_seq", "execution_id", "seq", unique=True),
        Index("ix_execution_events_labels", "execution_id", "category", "unit"),
        Index("ix_execution_events_type", "execution_id", "event_type"),
        Index("ix_execution_events_ts", "ts"),
    )


class ExecutionEventEvidence(Base):
    """``call.exchange`` 证据体（P2-02/C2：大字段单独存，主表留摘要与引用）。"""

    __tablename__ = "execution_event_evidence"

    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    evidence: Mapped[dict] = mapped_column(JsonVar, default=dict)


class ExecutionJob(Base):
    """执行任务持久化队列。

    POST /api/runs 只入队（Execution 行 + 本表一行）；worker 经
    ``FOR UPDATE SKIP LOCKED`` 认领（PG；SQLite 测试链退化为普通子查询
    ——单连接测试无并发抢占面）。取消是 DB 位（``cancel_requested``），
    worker 在行边界查询；取消不依赖进程内注册表/信号量
    （ADR-0003 #23）。

    - attempts：认领次数。认领即 +1；超上限的僵尸回收直接失败收口
      （执行链不可假设幂等——重复下单面）。
    - heartbeat_at：运行中 worker 周期续租；超过租约未续视为孤儿。
    - payload：执行配方（dispatch_run 已完成校验/物化参数的快照，
      worker 不再回查请求上下文）。
    """

    __tablename__ = "execution_jobs"

    # Integer(PK):SQLite 仅对 INTEGER 主键生成 rowid 自增（同 execution_rows）
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True,
                                    autoincrement=True)
    execution_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("executions.id", ondelete="CASCADE"),
        unique=True)
    # queued / running / done / failed / canceled
    status: Mapped[str] = mapped_column(String(16), default="queued")
    # cases / graph / debug（debug = cases + debug 段，强制 server 链）
    kind: Mapped[str] = mapped_column(String(16), default="cases")
    payload: Mapped[dict] = mapped_column(JsonVar, default=dict)
    claimed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    claimed_at: Mapped["datetime | None"] = mapped_column(
        UtcDateTime, nullable=True)
    heartbeat_at: Mapped["datetime | None"] = mapped_column(
        UtcDateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_execution_jobs_status_id", "status", "id"),
    )


# 不挂在真实场景上的执行来源集合(N3;0073 起读 source_type):suite =
# Suite 编排(原 suite_graph);ad_hoc = 临时调用(原 adhoc);
# integration_subscription = 订阅调度(3B 接入)。0073 起 scenario_id
# 不再有占位写入 —— 非场景来源一律 NULL。
#
# 语义边界(修复方案 2026-11-01 §3.2 拆判定):本集合只回答「执行是否
# 挂在真实场景上」(可否按场景筛选/按配方重跑),**不回答**「是不是
# Suite 编排」—— Suite 专属视图(routers/suites 的最近运行/混排/
# rerun-failed、前端 SuiteRunsTab)只认 source_type == "suite" 直接
# 比较:那是 Suite 自身的展示语义,把其他来源并入会让
# Suite 页把临时调用当 Suite 运行展示、执行列表重跳 Suite 链接。
NON_SCENARIO_KINDS = frozenset({"suite", "ad_hoc", "integration_subscription"})


def is_scenario_backed(source_type: str | None) -> bool:
    """执行是否挂在**真实场景**上(缺省 source_type 视为 "scenario")
    —— 决定按场景筛选是否包含、能否按配方重跑、详情页是否链
    到场景。执行列表(routers/executions.py)的筛选与重跑守卫消费本
    判定;后续新来源加入 :data:`NON_SCENARIO_KINDS` 后自动获得
    「不可按配方重跑」语义。

    与 execution_jobs.kind(cases/graph,队列分派轴)同名不同层的
    两条轴,勿混用。
    """
    return (source_type or SOURCE_SCENARIO) not in NON_SCENARIO_KINDS
