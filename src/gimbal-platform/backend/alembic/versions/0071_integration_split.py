"""UPC M3 计划 1A+1B(0071):Integration 拆表 + 模板 revision 触发器。

单表两层(``integration_tasks`` 模板/实例同表)自本版拆分:
* ``integration_tasks`` 只留模板行(目录 + 建议值 + 令牌注册台账),
  新增 ``revision``(内容版本,同意指纹的目标身份投影取它 —— 拆表前
  取 ``updated_at``,任何写入都推进、非内容写入也推进,不能作版本)
  与 ``source_template_id/source_template_version``(公共模板 fork 的
  来源快照,软引用;启用闸随切片 1C);
* 新建 ``integration_subscriptions``:订阅保存 holder、七项确认输入
  (D7)、同意事实与调度状态;``scheme_uid`` 固化 Scheme 选择的不可变
  身份;``resume_requested``/``reconfirmed_pending`` 两信号列供 3B 的
  订阅状态门消费;
* **存量订阅与投递不迁移**(D14):审计条数后清空实例行与
  ``webhook_deliveries``,用户重新订阅;调度认领和手动触发均要求指纹
  非空;
* ``webhook_deliveries.instance_id`` 外键替换为
  ``fk_webhook_deliveries_subscription_id``,指向新表并保留 ON DELETE
  SET NULL —— 验证新 FK 落位后才清旧实例列、``uq_integration_instance``
  /``ix_integration_due`` 两索引与 ``ck_integration_task_shape``。

模板 ``revision`` 的推进机制(计划切片 2,三种资产通用):行级触发器
``trg_integration_tasks_revision`` 在内容列(建议值 + 目录列)变化时
加一,UPDATE 语句不自行写 revision;时间戳、updated_by、软删、令牌
注册三列与 fork 溯源不推进。触发器 DDL 单源 =
``app.models.integration_task.INTEGRATION_TEMPLATE_REVISION_DDL``
(迁移 / ensure_schema_sync fresh 路径 / 测试 conftest 三处共用,与
0067 的 PROJECT_CONTAINER_DDL 同纪律)。

时代守卫(与 0069/0070 同纪律):fresh 链 baseline 按当前模型
create_all —— 新表/新列/新约束天然就位,本迁移逐项按存在性守卫空转;
链路径(0015 两层建表形态)真实执行拆形。

不提供 downgrade(0066+ 同款):目标形态即权威。
"""
import json

import sqlalchemy as sa
from alembic import op
from app.models.integration_task import (
    INTEGRATION_TEMPLATE_REVISION_DDL,
)
from sqlalchemy.dialects.postgresql import JSONB

revision = "0071_integration_split"
down_revision = "0070_exec_config_owner_fk"
branch_labels = None
depends_on = None

#: 旧实例层列(0015 两层形态)—— 退役清单;FK 验证后逐列删除。
_INSTANCE_COLUMNS = (
    "template_id", "holder_id", "enabled", "next_run_at", "state",
    "paused_reason", "running_since", "last_run_at", "last_error",
    "last_outputs", "state_vars", "last_manual_run_at", "fail_streak",
    "run_status", "check_status", "check_message", "check_changed_at",
    "check_notified_status", "check_notified_at", "consent_fingerprint",
    "consented_at", "credential_source",
)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    it_cols = {c["name"] for c in insp.get_columns("integration_tasks")}
    legacy = "template_id" in it_cols

    # ── ① 订阅表(空表;fresh 链腿天然就位,守卫空转)───────────────
    if not insp.has_table("integration_subscriptions"):
        op.create_table(
            "integration_subscriptions",
            sa.Column("id", sa.Integer(), autoincrement=True,
                      primary_key=True),
            sa.Column("template_id", sa.Integer(), nullable=False),
            sa.Column("holder_id", sa.Integer(), nullable=False),
            # 七项确认输入(D7;确认时固化,模板建议变化不覆盖)
            sa.Column("trigger_cron", sa.String(length=64), nullable=False),
            sa.Column("result_policy", sa.String(length=16), nullable=False),
            sa.Column("target_system", sa.String(length=64), nullable=False),
            sa.Column("output_mapping", JSONB(), nullable=False),
            sa.Column("state_mapping", JSONB(), nullable=False),
            sa.Column("credential_source", sa.String(length=16),
                      nullable=True),
            sa.Column("scheme_choice", sa.String(length=16), nullable=False),
            sa.Column("scheme_id", sa.String(length=128), nullable=True),
            sa.Column("scheme_uid", sa.String(length=64), nullable=True),
            # 同意事实(整组四项随重确认事务一次写入)
            sa.Column("consent_fingerprint", sa.String(length=64),
                      nullable=False),
            sa.Column("consented_at", sa.DateTime(timezone=True),
                      nullable=True),
            # 调度状态(与拆表前实例层同列同语义)
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("next_run_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("state", sa.String(length=16), nullable=False),
            sa.Column("paused_reason", sa.String(length=32), nullable=False),
            sa.Column("running_since", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("last_run_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("last_error", sa.Text(), nullable=False),
            sa.Column("last_outputs", JSONB(), nullable=False),
            sa.Column("state_vars", JSONB(), nullable=False),
            sa.Column("last_manual_run_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("fail_streak", sa.Integer(), nullable=False),
            sa.Column("run_status", sa.String(length=16), nullable=False),
            sa.Column("check_status", sa.String(length=16), nullable=False),
            sa.Column("check_message", sa.Text(), nullable=False),
            sa.Column("check_changed_at", sa.DateTime(timezone=True),
                      nullable=True),
            sa.Column("check_notified_status", sa.String(length=16),
                      nullable=False),
            sa.Column("check_notified_at", sa.DateTime(timezone=True),
                      nullable=True),
            # 3B 信号列(建列先行;写入点随订阅状态门接入)
            sa.Column("resume_requested", sa.Boolean(), nullable=False,
                      server_default=sa.false()),
            sa.Column("reconfirmed_pending", sa.Boolean(), nullable=False,
                      server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(
                ["template_id"], ["integration_tasks.id"],
                name="fk_integration_subscription_template"),
            sa.ForeignKeyConstraint(
                ["holder_id"], ["users.id"],
                name="fk_integration_subscription_holder"),
        )
    idx = {i["name"] for i in insp.get_indexes("integration_subscriptions")}
    for name, cols, unique in (
        ("uq_integration_subscription", ["template_id", "holder_id"], True),
        ("ix_integration_subscription_due",
         ["state", "enabled", "next_run_at"], False),
    ):
        if name not in idx:
            op.create_index(name, "integration_subscriptions", cols,
                            unique=unique)

    # ── ② 存量清空(仅旧形状链腿;审计条数,不迁移 D14)──────────────
    if legacy:
        inst_n = bind.execute(sa.text(
            "SELECT count(*) FROM integration_tasks "
            "WHERE template_id IS NOT NULL")).scalar()
        del_n = bind.execute(sa.text(
            "SELECT count(*) FROM webhook_deliveries")).scalar()
        # 投递行先清:旧 instance_id 外键还指着实例行,先删子行
        op.execute("DELETE FROM webhook_deliveries")
        op.execute("DELETE FROM integration_tasks "
                   "WHERE template_id IS NOT NULL")
        bind.execute(sa.text(
            "INSERT INTO audit_logs "
            "(actor_id, actor_name, action, resource_type, resource_id, "
            " detail, created_at) "
            "VALUES (NULL, 'migration', 'integration.split_clear', "
            "'integration', '0071_integration_split', "
            "CAST(:d AS jsonb), now())"),
            {"d": json.dumps(
                {"clearedSubscriptions": int(inst_n or 0),
                 "clearedDeliveries": int(del_n or 0),
                 "policy": "存量订阅与投递不迁移,用户重新订阅(D14)"},
                ensure_ascii=False)})

    # ── ③ 投递 FK 换绑:subscription_id + 命名 FK(旧列保留至此)──────
    wd_cols = {c["name"] for c in insp.get_columns("webhook_deliveries")}
    if "subscription_id" not in wd_cols:
        op.add_column("webhook_deliveries",
                      sa.Column("subscription_id", sa.Integer(),
                                nullable=True))
    wd_fks = {fk["name"]
              for fk in insp.get_foreign_keys("webhook_deliveries")}
    if "fk_webhook_deliveries_subscription_id" not in wd_fks:
        op.create_foreign_key(
            "fk_webhook_deliveries_subscription_id", "webhook_deliveries",
            "integration_subscriptions", ["subscription_id"], ["id"],
            ondelete="SET NULL")

    # ── ④ 旧实例层退役(仅旧形状;新 FK 已落位并验证)────────────────
    if legacy:
        idx_it = {i["name"] for i in insp.get_indexes("integration_tasks")}
        if "uq_integration_instance" in idx_it:
            op.drop_index("uq_integration_instance",
                          table_name="integration_tasks")
        if "ix_integration_due" in idx_it:
            op.drop_index("ix_integration_due", table_name="integration_tasks")
        checks = {c["name"]
                  for c in insp.get_check_constraints("integration_tasks")}
        if "ck_integration_task_shape" in checks:
            op.drop_constraint("ck_integration_task_shape",
                               "integration_tasks", type_="check")
        for col in _INSTANCE_COLUMNS:
            op.drop_column("integration_tasks", col)
        # 旧投递关联列(行已清,关联语义由 subscription_id 承接)
        op.drop_column("webhook_deliveries", "instance_id")

    # ── ⑤ 模板 revision + fork 溯源列 + 内容版本触发器 ────────────────
    if "revision" not in it_cols:
        op.add_column("integration_tasks",
                      sa.Column("revision", sa.BigInteger(), nullable=False,
                                server_default=sa.text("0")))
    if "source_template_id" not in it_cols:
        op.add_column("integration_tasks",
                      sa.Column("source_template_id", sa.Integer(),
                                nullable=True))
    if "source_template_version" not in it_cols:
        op.add_column("integration_tasks",
                      sa.Column("source_template_version", sa.BigInteger(),
                                nullable=True))
    # 触发器(fresh 链腿 baseline 无触发器,链/升级两腿在此统一挂;
    # CREATE OR REPLACE + DROP IF EXISTS 幂等)
    for stmt in INTEGRATION_TEMPLATE_REVISION_DDL:
        op.execute(sa.text(stmt))
