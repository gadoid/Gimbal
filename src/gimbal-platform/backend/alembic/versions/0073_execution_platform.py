"""UPC M3 计划切片 3A(0073):执行平台结构。

单链 0072 → 0073。执行行升级为运行注册表(运行事实只在平台库一处,
不另建注册表/准入令牌表/代际 metadata):

* **改名**:`executions.kind` → `source_type`(值迁移为 scenario /
  suite / ad_hoc,原 suite_graph / adhoc),`project_id` →
  `project_id_snapshot`,并补 `project_uid_snapshot` 双键;
  `execution_snapshots.snapshot` → `source_snapshot`。
* **新列**:`source_id` / `source_revision`(来源定位与实际版本)、
  `principal_id_snapshot`(问责快照,列级 NOT NULL 无 FK)、Integration
  来源软引用五列(subscription_id / template_id / template_revision /
  exec_config_id / exec_config_revision)、派发协议列
  (dispatch_state NOT NULL DEFAULT 'pending' + launch_id /
  executor_instance_id / executor_instance_epoch / executor_run_id /
  accepted_at / dispatch_reason)+ `execution_snapshots.
  execution_context_snapshot`(3B 解析 DTO 持久化面)。`scenario_id`
  改可空 —— 只有 scenario 形态填(= source_id),停止 suite/adhoc
  占位写入。
* **约束与触发器**:八条 CHECK(文本单源 =
  `app.models.execution.EXECUTION_CHECK_CONSTRAINTS`,迁移与 create_all
  两路径同形)+ `trg_execution_once_written`(一经写入不可改不可清,
  只允许 NULL→值一次、同值重写放行;DDL 单源 =
  `EXECUTION_ONCE_WRITTEN_DDL`,与 0071/0072 同纪律)。
* **新表**:`executor_instances`(实例登记:进程标识/epoch/
  issued_count/心跳租约状态;运行时语义 3B 接入)、
  `integration_cancellation_outbox`(execution_id 唯一 + RESTRICT,
  首次取消来源/尝试/退避/状态)。
* **版本与凭证**:`composer_scenarios.revision`(payload 内容列变更
  触发器加一,DDL 单源 = `SCENARIO_REVISION_DDL`)、
  `auth_accounts.credential_version`(存量回填 0;写入口随本片收口到
  services/credential_store,个人池与项目池共用)。
* **存量执行不迁移(计划裁定)**:DELETE 全部存量 executions;rows/
  steps/events/evidence/snapshots/jobs 随既有 CASCADE 清空,
  webhook_deliveries.execution_id 按既有 FK 置空。不回填来源版本、占位
  或项目身份,也不设历史标记;磁盘案卷不随行删除(切片 15 清理)。

时代守卫(与 0069~0072 同纪律):fresh 链 baseline 按当前模型
create_all —— 新列/新约束/新表天然就位,本迁移逐项按存在性守卫空转
(触发器 DDL 幂等语句除外:fresh 腿 create_all 无触发器,两腿统一在此
挂)。链路径(旧形态:kind/project_id/snapshot 在)真实执行改名与
清空。不提供 downgrade(0066+ 同款):目标形态即权威。

配套:0014/0040/0062 三枚老迁移的存在性守卫随本片补认新列名/新索引名
(动作零改动,保持 fresh 腿空转语义)。
"""
import sqlalchemy as sa
from alembic import op
from app.models.composer_scenario import SCENARIO_REVISION_DDL
from app.models.execution import (
    EXECUTION_CHECK_CONSTRAINTS,
    EXECUTION_ONCE_WRITTEN_DDL,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0073_execution_platform"
down_revision = "0072_exec_config_revision"
branch_labels = None
depends_on = None


def _cols(insp, table: str) -> set[str]:
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # ── ① 存量执行清空(两腿同判:升到 0073 的库一律运行数据归零)────
    # 从属行随既有 CASCADE;webhook_deliveries.execution_id SET NULL。
    # 静态审计:D14「运行与凭据数据升级即清空」—— 计数留 upgrade 腿断言。
    op.execute(sa.text("DELETE FROM executions"))

    # ── ② 改名 + 新列 + 可空化(真实路径;fresh 腿守卫空转)──────────
    if "source_type" not in _cols(insp, "executions"):
        op.execute(sa.text(
            "ALTER TABLE executions RENAME COLUMN kind TO source_type"))
        op.execute(sa.text(
            "ALTER TABLE executions RENAME COLUMN project_id "
            "TO project_id_snapshot"))
        # 旧 project_id 单列索引(0062)沿列存活 —— 换名对齐模型侧
        op.execute(sa.text("DROP INDEX IF EXISTS ix_executions_project_id"))
        op.create_index("ix_executions_project_id_snapshot",
                        "executions", ["project_id_snapshot"])
        # 占位写入退役:scenario_id 只在 scenario 形态非空
        op.execute(sa.text(
            "ALTER TABLE executions ALTER COLUMN scenario_id DROP NOT NULL"))
        for col in (
            sa.Column("source_id", sa.String(128), nullable=False),
            sa.Column("source_revision", sa.String(128), nullable=True),
            sa.Column("principal_id_snapshot", sa.BigInteger(), nullable=False),
            sa.Column("project_uid_snapshot", UUID(), nullable=True),
            sa.Column("subscription_id", sa.BigInteger(), nullable=True),
            sa.Column("template_id", sa.Integer(), nullable=True),
            sa.Column("template_revision", sa.BigInteger(), nullable=True),
            sa.Column("exec_config_id", sa.BigInteger(), nullable=True),
            sa.Column("exec_config_revision", sa.BigInteger(), nullable=True),
            sa.Column("dispatch_state", sa.String(16), nullable=False,
                      server_default=sa.text("'pending'")),
            sa.Column("launch_id", sa.String(64), nullable=True),
            sa.Column("executor_instance_id", sa.BigInteger(), nullable=True),
            sa.Column("executor_instance_epoch", sa.BigInteger(), nullable=True),
            sa.Column("executor_run_id", sa.String(64), nullable=True),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("dispatch_reason", sa.String(32), nullable=True),
        ):
            op.add_column("executions", col)

    sn_cols = _cols(insp, "execution_snapshots")
    if "source_snapshot" not in sn_cols and "snapshot" in sn_cols:
        op.execute(sa.text(
            "ALTER TABLE execution_snapshots RENAME COLUMN snapshot "
            "TO source_snapshot"))
    if "execution_context_snapshot" not in sn_cols:
        op.add_column("execution_snapshots", sa.Column(
            "execution_context_snapshot", JSONB(), nullable=True))

    # ── ③ 八条 CHECK(守卫:create_all 腿已随 __table_args__ 建出)────
    insp = sa.inspect(bind)  # 改名/加列后重取
    ex_cks = {c["name"] for c in insp.get_check_constraints("executions")}
    for name, cond in EXECUTION_CHECK_CONSTRAINTS:
        if name not in ex_cks:
            op.create_check_constraint(name, "executions", cond)

    # ── ④ once-written 触发器(两腿统一挂;幂等语句)────────────────
    for stmt in EXECUTION_ONCE_WRITTEN_DDL:
        op.execute(sa.text(stmt))

    # ── ⑤ 新表(守卫:create_all 腿已建)────────────────────────────
    if not insp.has_table("executor_instances"):
        op.create_table(
            "executor_instances",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("instance_id", sa.String(64), nullable=False),
            sa.Column("endpoint", sa.String(512), nullable=False),
            sa.Column("auth_secret_enc", sa.Text(), nullable=False),
            sa.Column("platform_process", sa.String(128), nullable=False),
            sa.Column("pid", sa.Integer(), nullable=False),
            sa.Column("pid_started_at", sa.DateTime(timezone=True),
                      nullable=False),
            sa.Column("epoch", sa.BigInteger(), nullable=False,
                      server_default=sa.text("0")),
            sa.Column("issued_count", sa.BigInteger(), nullable=False,
                      server_default=sa.text("0")),
            sa.Column("heartbeat_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("lease_expires_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("status", sa.String(16), nullable=False,
                      server_default=sa.text("'active'")),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("instance_id", "epoch",
                                name="uq_executor_instance_generation"),
            sa.CheckConstraint("status IN ('active', 'retired')",
                               name="ck_executor_instance_status"),
        )
    if not insp.has_table("integration_cancellation_outbox"):
        op.create_table(
            "integration_cancellation_outbox",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("execution_id", sa.BigInteger(),
                      sa.ForeignKey("executions.id", ondelete="RESTRICT"),
                      unique=True, nullable=False),
            sa.Column("cancel_source", sa.String(16), nullable=False),
            sa.Column("request_snapshot", JSONB(), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False,
                      server_default=sa.text("0")),
            sa.Column("next_attempt_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("status", sa.String(16), nullable=False,
                      server_default=sa.text("'pending'")),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "status IN ('pending', 'delivered', 'unreachable')",
                name="ck_cancellation_outbox_status"),
            sa.CheckConstraint(
                "cancel_source IN ('user', 'timeout', 'revocation')",
                name="ck_cancellation_outbox_source"),
        )

    # ── ⑥ composer_scenarios.revision + 内容版本触发器 ───────────────
    if "revision" not in _cols(insp, "composer_scenarios"):
        op.add_column("composer_scenarios", sa.Column(
            "revision", sa.BigInteger(), nullable=False,
            server_default=sa.text("0")))
    for stmt in SCENARIO_REVISION_DDL:
        op.execute(sa.text(stmt))

    # ── ⑦ auth_accounts.credential_version(存量回填 0)───────────────
    if "credential_version" not in _cols(insp, "auth_accounts"):
        op.add_column("auth_accounts", sa.Column(
            "credential_version", sa.BigInteger(), nullable=False,
            server_default=sa.text("0")))
