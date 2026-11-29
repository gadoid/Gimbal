"""UPC M5 切片 15(0077):存量路径终态收敛 —— 升级演练暴露的 7 项漂移。

演练(15432 实例另建库恢复 dev 真实转储,0066 一次升到本链 head)暴露
窗口迁移的守卫路径与 fresh 路径终态分叉 7 项;本迁移把存量路径收敛回
模型形态。fresh 基线 create_all 已是终态,各守卫空转(stamp head 不
经过本迁移;存量库经增量链到达同一形态,双路径一致):

* **四列可空收紧**:environments.description/created_at/updated_at 与
  users.role 是 0015 时代可空列,模型恒 NOT NULL;fixture 路径经旧
  迁移治愈、真实存量路径无人认领。补 SET NOT NULL(演练实测四列
  0 NULL,零回填)。
* **executor_instances 换形**:0073 ``create_table`` 用 UniqueConstraint
  建了 ``uq_executor_instance_generation``,模型声明的是同名唯一
  Index —— 约束换唯一索引。演练与切换时点该表均空,零数据风险。
* **摘旧索引**:integration_tasks 的 ``ix_integration_templates``
  (owner_id, removed_at)是 0015 旧索引,模型早已不声明;0071 拆表
  守卫路径未摘。摘除。

闸:``check_migration_drift.py`` 喂 dev 真实 schema0066 快照,窗口
0067..head 终态与模型 0 漂移(本迁移入链后复跑;此前白名单外 7 项
拦截)。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0077_m5_shape_converge"
down_revision = "0076_project_disposal"


def _cols(insp, table: str) -> dict[str, dict]:
    return {c["name"]: c for c in insp.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # ① 四列可空收紧(守卫:已是 NOT NULL 则空转;fresh 路径恒空转)
    if _cols(insp, "users")["role"]["nullable"]:
        op.alter_column("users", "role",
                        existing_type=sa.String(16), nullable=False)
    env_c = _cols(insp, "environments")
    if env_c["description"]["nullable"]:
        op.alter_column("environments", "description",
                        existing_type=sa.String(256), nullable=False)
    if env_c["created_at"]["nullable"]:
        op.alter_column("environments", "created_at",
                        existing_type=sa.DateTime(timezone=True),
                        nullable=False)
    if env_c["updated_at"]["nullable"]:
        op.alter_column("environments", "updated_at",
                        existing_type=sa.DateTime(timezone=True),
                        nullable=False)

    # ② executor_instances:唯一约束 → 同名唯一索引(模型形态)。
    # 注意:约束底层索引与约束同名,反射 get_indexes 会把它一并报出
    # —— 存在性检查必须在删约束之后重反射,否则建索引被误跳过
    if insp.has_table("executor_instances"):
        uqs = {u["name"] for u in insp.get_unique_constraints(
            "executor_instances")}
        if "uq_executor_instance_generation" in uqs:
            op.drop_constraint("uq_executor_instance_generation",
                               "executor_instances", type_="unique")
        ixs = {i["name"] for i in insp.get_indexes("executor_instances")}
        if "uq_executor_instance_generation" not in ixs:
            op.create_index("uq_executor_instance_generation",
                            "executor_instances",
                            ["instance_id", "epoch"], unique=True)

    # ③ 摘 0015 旧索引(模型不声明;0071 拆表守卫路径漏摘)
    if "integration_tasks" in insp.get_table_names():
        ixs = {i["name"] for i in insp.get_indexes("integration_tasks")}
        if "ix_integration_templates" in ixs:
            op.drop_index("ix_integration_templates",
                          table_name="integration_tasks")


def downgrade() -> None:
    # 形状级反转(无数据损失):可空放回、索引换回约束、旧索引重建
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not _cols(insp, "users")["role"]["nullable"]:
        op.alter_column("users", "role",
                        existing_type=sa.String(16), nullable=True)
    env_c = _cols(insp, "environments")
    if not env_c["description"]["nullable"]:
        op.alter_column("environments", "description",
                        existing_type=sa.String(256), nullable=True)
    if not env_c["created_at"]["nullable"]:
        op.alter_column("environments", "created_at",
                        existing_type=sa.DateTime(timezone=True),
                        nullable=True)
    if not env_c["updated_at"]["nullable"]:
        op.alter_column("environments", "updated_at",
                        existing_type=sa.DateTime(timezone=True),
                        nullable=True)

    if insp.has_table("executor_instances"):
        ixs = {i["name"] for i in insp.get_indexes("executor_instances")}
        if "uq_executor_instance_generation" in ixs:
            op.drop_index("uq_executor_instance_generation",
                          table_name="executor_instances")
        uqs = {u["name"] for u in insp.get_unique_constraints(
            "executor_instances")}
        if "uq_executor_instance_generation" not in uqs:
            op.create_unique_constraint(
                "uq_executor_instance_generation", "executor_instances",
                ["instance_id", "epoch"])

    if "integration_tasks" in insp.get_table_names():
        ixs = {i["name"] for i in insp.get_indexes("integration_tasks")}
        if "ix_integration_templates" not in ixs:
            op.create_index("ix_integration_templates",
                            "integration_tasks",
                            ["owner_id", "removed_at"])
