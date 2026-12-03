"""0080:服务端默认值收敛 —— 存量库 ↔ 模型的 54 处默认值漂移。

Alembic ``compare_metadata`` 默认不比对服务端默认值(``compare_server_
default``),漂移门 / 空库门对这一类一直是盲的;M7 重转储 schema 快照时,
以 dev 真实存量路径终态一次性测得 54 处。本迁移把库收敛回模型形态
(模型不动,口径同 0077),纯元数据变更、零数据读写:

* **52 处「库有、模型只有 ORM 侧 default」**:存量路径上为回填旧行而
  加的 DEFAULT(``ADD COLUMN … NOT NULL DEFAULT x``),ORM 写入恒显式
  带值,库侧默认值多余;``users.role`` 的库默认 ``'member'`` 更与模型
  默认 ``'user'`` 相左(0036 角色改名遗留)。测试库走 create_all 本就
  没有这些默认值 —— 全量测试即「应用代码不依赖它们」的证据。逐列
  DROP DEFAULT。
* **2 处反向 —— ``exec_configs.created_at / updated_at``**:模型声明
  ``server_default=func.now()`` 且无 ORM 侧 default,存量库却没有默认值;
  ORM 因此不带这两列 INSERT,在真实存量库上新建执行配置撞 NOT NULL
  (测试库 create_all 有默认值,看不见)。SET DEFAULT now()。

守卫:每列先看目录再动 —— fresh / create_all 路径恒空转,已收敛的库
空转。downgrade 形状级对称:放回 52 个默认值(表达式取自 dev 库目录)、
摘掉 2 个。

闸:``check_migration_drift.py`` 自本迁移起打开 ``compare_server_default``
—— 快照 0079 → head 终态与模型(含默认值)0 漂移。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0080_server_default_converge"
down_revision = "0079_project_bindings"

#: (表, 列, 存量库上的默认值表达式)—— 模型侧只有 ORM default 的 52 列。
#: 表达式取自 dev 库目录(``pg_get_expr``),downgrade 原样放回。
LEGACY_DEFAULTS: tuple[tuple[str, str, str], ...] = (
    ("access_tokens", "name", "''::character varying"),
    ("access_tokens", "token_hint", "''::character varying"),
    ("activity_events", "detail", "'{}'::jsonb"),
    ("adaptation_batches", "kind", "'carry'::character varying"),
    ("environments", "created_at", "now()"),
    ("environments", "updated_at", "now()"),
    ("execution_jobs", "attempts", "0"),
    ("execution_jobs", "cancel_requested", "false"),
    ("execution_jobs", "kind", "'cases'::character varying"),
    ("execution_jobs", "status", "'queued'::character varying"),
    ("execution_rows", "attempts", "1"),
    ("execution_rows", "branch", "'main'::character varying"),
    ("execution_rows", "unit_id", "''::character varying"),
    ("execution_steps", "assertion_count", "0"),
    ("execution_steps", "assertion_passed", "0"),
    ("execution_steps", "assertions", "'[]'::jsonb"),
    ("execution_steps", "attempt", "''::character varying"),
    ("execution_steps", "call_summary", "''::character varying"),
    ("execution_steps", "duration_ms", "'0'::double precision"),
    ("execution_steps", "event_seq", "0"),
    ("execution_steps", "extracts", "'[]'::jsonb"),
    ("execution_steps", "row_seq", "'-1'::integer"),
    ("execution_steps", "step_name", "''::character varying"),
    ("execution_steps", "unit", "''::character varying"),
    ("executions", "skipped", "0"),
    ("executions", "source_type", "'scenario'::character varying"),
    ("executor_instances", "epoch", "0"),
    ("integration_tasks", "card_template", "'status'::character varying"),
    ("integration_tasks", "output_mapping", "'{}'::json"),
    ("integration_tasks", "result_policy", "'latest'::character varying"),
    ("integration_tasks", "state_mapping", "'{}'::json"),
    ("integration_tasks", "target_system", "''::character varying"),
    ("integration_tasks", "target_type", "'scenario'::character varying"),
    ("integration_tasks", "trigger_cron", "'*/5 * * * *'::character varying"),
    ("project_promotions", "status", "'pending'::character varying"),
    ("recent_visits", "visit_count", "1"),
    ("service_identities", "created_at", "now()"),
    ("service_identities", "updated_at", "now()"),
    ("services", "created_at", "now()"),
    ("services", "updated_at", "now()"),
    ("suite_members", "role", "'main'::character varying"),
    ("suite_members", "sort", "0"),
    ("suites", "description", "''::character varying"),
    ("suites", "mode", "'aggregate'::character varying"),
    ("suites", "rev", "0"),
    ("system_env_instances", "created_at", "now()"),
    ("system_env_instances", "updated_at", "now()"),
    ("users", "is_system", "false"),
    ("users", "role", "'member'::character varying"),
    ("webhook_deliveries", "attempts", "0"),
    ("webhook_deliveries", "status", "'pending'::character varying"),
    ("webhook_deliveries", "token_name", "''::character varying"),
)

#: 模型声明 ``server_default=func.now()`` 而存量库缺失的两列。
MODEL_NOW_COLUMNS: tuple[tuple[str, str], ...] = (
    ("exec_configs", "created_at"),
    ("exec_configs", "updated_at"),
)


def _defaulted(insp, table: str) -> set[str]:
    """表上带服务端默认值的列名(反射 ``default`` 有值即带)。"""
    return {c["name"] for c in insp.get_columns(table)
            if c.get("default") is not None}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # ① 摘 52 个存量默认值(守卫:列无默认值则空转;fresh 路径恒空转)
    for table, column, _ in LEGACY_DEFAULTS:
        if insp.has_table(table) and column in _defaulted(insp, table):
            op.alter_column(table, column, server_default=None)

    # ② exec_configs 两时间戳补 now()(守卫:已有默认值则空转)
    for table, column in MODEL_NOW_COLUMNS:
        if insp.has_table(table) and column not in _defaulted(insp, table):
            op.alter_column(table, column, server_default=sa.func.now())


def downgrade() -> None:
    # 形状级反转(无数据损失):默认值放回 / 摘除
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for table, column, expr in LEGACY_DEFAULTS:
        if insp.has_table(table) and column not in _defaulted(insp, table):
            op.alter_column(table, column, server_default=sa.text(expr))
    for table, column in MODEL_NOW_COLUMNS:
        if insp.has_table(table) and column in _defaulted(insp, table):
            op.alter_column(table, column, server_default=None)
