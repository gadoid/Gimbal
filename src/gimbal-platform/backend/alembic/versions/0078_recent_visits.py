"""recent_visits — 本人最近访问(DP-03 轻量版,0078,2026-12-02)。

单表:upsert 键 (principal_id, kind, object_id),visit_count 累加、
visited_at 刷新;project FK CASCADE(项目删除连带清行);kind 枚举
一次写全(needs-attention 将来挂本表,表不再动)。授权零新增 ——
可见性校验复用既有谓词(写 404 不落行;读侧失权静默剔除),见
``app/services/visit_store.py`` 与 ``app/models/recent_visit.py`` 的
模块 docstring(DDL 单源纪律:模型 / 本迁移 / fresh create_all 同形)。

fresh 链(baseline 按当前模型 create_all)本表天然就位,守卫空转。
"""
import sqlalchemy as sa
from alembic import op

revision = "0078_recent_visits"
down_revision = "0077_m5_shape_converge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    # 时代守卫:fresh 链 baseline 已按当前模型 create_all,空转
    if insp.has_table("recent_visits"):
        return
    op.create_table(
        "recent_visits",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("principal_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("object_id", sa.String(64), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("visited_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("visit_count", sa.Integer(), nullable=False,
                  server_default="1"),
        sa.CheckConstraint(
            "kind IN ('scenario', 'suite', 'project', 'execution', "
            "'integration_task')",
            name="ck_recent_visits_kind"),
        sa.UniqueConstraint("principal_id", "kind", "object_id",
                            name="uq_recent_visits_target"),
        sa.ForeignKeyConstraint(
            ["principal_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_recent_visits_principal_visited",
                    "recent_visits", ["principal_id", "visited_at"])


def downgrade() -> None:
    op.drop_index("ix_recent_visits_principal_visited",
                 table_name="recent_visits")
    op.drop_table("recent_visits")
