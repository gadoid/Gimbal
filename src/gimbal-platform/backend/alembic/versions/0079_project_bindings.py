"""project_bindings — 项目资源绑定(概览右栏,0079,2026-12-03)。

单表:概览右栏服务集成 / 关联文档 / 快捷链接三个区块的只读数据源
(docs/project_view/项目概览设计方案-V1.2.md §3.1)。首版只有读面,
写入由种子 / 脚本带入,维护面后置立项;授权零新增 —— 读门与成员列表
同源(项目可见即可读),见 ``app/models/project_binding.py`` 的模块
docstring(DDL 单源纪律:模型 / 本迁移 / fresh create_all 同形)。

fresh 链(baseline 按当前模型 create_all)本表天然就位,守卫空转。
"""
import sqlalchemy as sa
from alembic import op

revision = "0079_project_bindings"
down_revision = "0078_recent_visits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    # 时代守卫:fresh 链 baseline 已按当前模型 create_all,空转
    if insp.has_table("project_bindings"):
        return
    op.create_table(
        "project_bindings",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("detail", sa.String(255), nullable=True),
        sa.Column("url", sa.String(512), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint(
            "category IN ('service', 'document', 'link')",
            name="ck_project_bindings_category"),
        sa.CheckConstraint(
            "url LIKE 'http://%' OR url LIKE 'https://%'",
            name="ck_project_bindings_url_scheme"),
        sa.UniqueConstraint("project_id", "category", "url",
                            name="uq_project_bindings_target"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_project_bindings_scope",
                    "project_bindings", ["project_id", "category",
                                         "sort_order"])


def downgrade() -> None:
    op.drop_index("ix_project_bindings_scope",
                 table_name="project_bindings")
    op.drop_table("project_bindings")
