"""0081:项目加入申请与加入方式(私有空间与协作项目补全 · 切片 3)。

普通项目从此对全体登录用户列出目录(名称、描述、成员数);非成员经
申请加入,或按项目的加入方式直接成为成员。

* ``projects.join_mode``:`apply`(需申请,默认)| `direct`(可直接加入)
  —— NOT NULL + 库侧默认 ``'apply'`` + CHECK。默认值**留在库里**:回退
  本切片的代码而不降库时,旧代码 INSERT projects 不带这列也成立。
* ``project_join_requests`` 新表:状态 CHECK、每人每项目至多一条待审批
  (部分唯一索引,库层权威)、项目与申请人两级联删除。DDL 与模型同形
  (``app/models/project_join_request.py``)。

fresh 链(baseline 按当前模型 create_all)两样天然就位,守卫空转。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0081_project_join"
down_revision = "0080_server_default_converge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # ① projects.join_mode(时代守卫:fresh 链已有这列,空转)
    if "join_mode" not in {c["name"] for c in insp.get_columns("projects")}:
        op.add_column("projects", sa.Column(
            "join_mode", sa.String(16), nullable=False,
            server_default="apply"))
        op.create_check_constraint(
            "ck_projects_join_mode", "projects",
            "join_mode IN ('apply', 'direct')")

    # ② project_join_requests(时代守卫:fresh 链已有本表,空转)
    if insp.has_table("project_join_requests"):
        return
    op.create_table(
        "project_join_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        # server_default 给的是 SQL 表达式:字符串值写成带引号的字面量(与模型
        # 同写法)。直接给 "'pending'" 会落成「带引号的九个字符」,撞状态
        # CHECK —— 迁移用例在真库上实测
        sa.Column("status", sa.String(16), nullable=False,
                  server_default=sa.text("'pending'")),
        sa.Column("role", sa.String(16), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False,
                  server_default=sa.text("''")),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn',"
            " 'superseded')",
            name="ck_project_join_requests_status"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_project_join_requests_project",
                    "project_join_requests", ["project_id"])
    op.create_index("ix_project_join_requests_user",
                    "project_join_requests", ["user_id"])
    op.create_index(
        "uq_project_join_requests_pending", "project_join_requests",
        ["project_id", "user_id"], unique=True,
        postgresql_where=sa.text("status = 'pending'"))


def downgrade() -> None:
    """对称降级:申请记录随之丢失(方案:要降库则申请记录会丢)。"""
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("project_join_requests"):
        op.drop_index("uq_project_join_requests_pending",
                      table_name="project_join_requests")
        op.drop_index("ix_project_join_requests_user",
                      table_name="project_join_requests")
        op.drop_index("ix_project_join_requests_project",
                      table_name="project_join_requests")
        op.drop_table("project_join_requests")
    if "join_mode" in {c["name"] for c in insp.get_columns("projects")}:
        op.drop_constraint("ck_projects_join_mode", "projects",
                           type_="check")
        op.drop_column("projects", "join_mode")
