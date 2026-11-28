"""UPC M3 计划切片 2(0072):订阅 ExecConfig 绑定 + 配置内容版本。

三件事(单链 0071 → 0072):
* ``exec_configs.revision``(内容版本,触发器推进;订阅绑定与 PATCH
  CAS 都吃它)—— 触发器 DDL 单源 = ``app.models.exec_config.
  EXEC_CONFIG_REVISION_DDL``,迁移 / ensure_schema_sync fresh 路径 /
  测试 conftest 三处共用(与 0071 的 INTEGRATION_TEMPLATE_REVISION_DDL
  同纪律)。内容列 = name + payload;``is_default`` 与时间戳不推进
  (设默认不能让同项目其他配置的订阅因版本失配被迫重新确认)。
* ``integration_subscriptions.exec_config_id`` 真实 FK(ON DELETE NO
  ACTION)+ ``exec_config_revision``(绑定时看到的版本快照):显式
  绑定可空,未绑定时派发按模板项目默认解析;绑定行内容变化 → 投影
  失配 → 暂停重确认;重绑到投影与版本均相同的行只记审计。
* 存量回填:无 —— 新列默认 0 / 可空,存量订阅(0071 已清空重订)
  不携带绑定即走默认解析路径。

时代守卫(与 0069/0070/0071 同纪律):fresh 链 baseline 按当前模型
create_all —— 新列/新约束天然就位,本迁移逐项按存在性守卫空转;
链路径真实执行。不提供 downgrade(0066+ 同款):目标形态即权威。
"""
import sqlalchemy as sa
from alembic import op
from app.models.exec_config import EXEC_CONFIG_REVISION_DDL

revision = "0072_exec_config_revision"
down_revision = "0071_integration_split"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # ── ① exec_configs.revision + 内容版本触发器 ───────────────────
    ec_cols = {c["name"] for c in insp.get_columns("exec_configs")}
    if "revision" not in ec_cols:
        op.add_column("exec_configs",
                      sa.Column("revision", sa.BigInteger(), nullable=False,
                                server_default=sa.text("0")))
    # 触发器(fresh 链腿 baseline 无触发器,链/升级两腿在此统一挂;
    # CREATE OR REPLACE + DROP IF EXISTS 幂等)
    for stmt in EXEC_CONFIG_REVISION_DDL:
        op.execute(sa.text(stmt))

    # ── ② 订阅绑定两列 + FK(fresh 腿守卫空转)──────────────────────
    sub_cols = {c["name"] for c in insp.get_columns(
        "integration_subscriptions")}
    if "exec_config_id" not in sub_cols:
        op.add_column("integration_subscriptions",
                      sa.Column("exec_config_id", sa.Integer(),
                                nullable=True))
    if "exec_config_revision" not in sub_cols:
        op.add_column("integration_subscriptions",
                      sa.Column("exec_config_revision", sa.BigInteger(),
                                nullable=False, server_default=sa.text("0")))
    sub_fks = {fk["name"] for fk in insp.get_foreign_keys(
        "integration_subscriptions")}
    if "fk_integration_subscription_exec_config" not in sub_fks:
        op.create_foreign_key(
            "fk_integration_subscription_exec_config",
            "integration_subscriptions", "exec_configs",
            ["exec_config_id"], ["id"], ondelete="NO ACTION")
    sub_idx = {i["name"] for i in insp.get_indexes(
        "integration_subscriptions")}
    if "ix_integration_subscriptions_exec_config_id" not in sub_idx:
        op.create_index(
            "ix_integration_subscriptions_exec_config_id",
            "integration_subscriptions", ["exec_config_id"])
