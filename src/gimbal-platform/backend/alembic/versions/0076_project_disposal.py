"""UPC 阶段 4 切片 4(0076):项目删除内部进度表 ``project_disposal_steps``。

§13.1 删除状态机的内部管线落地:外部状态沿用 ``projects.status``
(0067 已落列与 CHECK —— ``deleting`` / ``delete_failed`` 取值从此
真用),本版只新增进度表:步骤(quiesce/dispose/verify)、对象台账、
幂等重试(attempts/next_retry_at 指数退避)与恢复点(objects)。
写入纪律与恢复语义的权威登记在
``app.models.project_disposal`` 模块 docstring(同 PROJECT_CONTAINER_DDL
单源纪律,迁移 / fresh 路径 / 测试共用)。

fresh 链(baseline 按当前模型 create_all)本表天然就位,守卫空转。
downgrade 对称删表:管线行随物理删除在 verify 步清零,运行期表内
只可能有进行中管线的行(应用态回退场景),随表删不复活。
"""
import sqlalchemy as sa
from alembic import op

revision = "0076_project_disposal"
down_revision = "0075_token_principal"
branch_labels = None
depends_on = None

JSONB = sa.dialects.postgresql.JSONB


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    # 时代守卫:fresh 链 baseline 已按当前模型 create_all,空转
    if insp.has_table("project_disposal_steps"):
        return
    op.create_table(
        "project_disposal_steps",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        # RESTRICT:进度行先于项目行删除(verify 步同事务清表删项目)
        sa.Column("project_id", sa.Integer(), nullable=False),
        # 发起人(project.deleted 主审计归属;用户先行删除 → SET NULL)
        sa.Column("initiated_by", sa.Integer(), nullable=True),
        sa.Column("step", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("objects", JSONB(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "step IN ('quiesce', 'dispose', 'verify')",
            name="ck_project_disposal_step"),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'failed')",
            name="ck_project_disposal_status"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"],
            name="fk_project_disposal_steps_project", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["initiated_by"], ["users.id"],
            name="fk_project_disposal_steps_initiator", ondelete="SET NULL"),
    )
    op.create_index("uq_project_disposal_step", "project_disposal_steps",
                    ["project_id", "step"], unique=True)
    op.create_index("ix_project_disposal_due", "project_disposal_steps",
                    ["status", "next_retry_at"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("project_disposal_steps"):
        return
    op.drop_index("ix_project_disposal_due",
                  table_name="project_disposal_steps")
    op.drop_index("uq_project_disposal_step",
                  table_name="project_disposal_steps")
    op.drop_table("project_disposal_steps")
