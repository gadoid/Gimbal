"""逐版本迁移测试(authz T0.4,dev-plan §〇):stamp → upgrade → 断言 → downgrade。

P1-7 曾按「时代造形缺失」记档跳过;本批补齐造形机制(``_create_
retired_tables``:退役前三表 + environments.lines 按退役前最终形态幂等
补建)后全量恢复 —— 触碰旧表的历史增量重新可重放。空库产品面语义不变
(决策 8:upgrade baseline + stamp head,由 test_empty_db_bootstrap 覆盖)。

空库门(test_empty_db_bootstrap)只覆盖「空库一把升到 head」;增量升级与
回滚此前没有测试面。本模块补这个面:临时 schema 里造出旧版本形态 →
``command.stamp(旧)`` → ``command.upgrade`` / ``command.downgrade``
逐步断言。

直接用 ``alembic.command``,不走 ``ensure_schema_sync`` —— 它对「有版本
但落后」的库拒绝启动是产品语义(DDL 必须人工窗口执行),不是迁移本身的
语义;迁移测试要测的恰恰是人工窗口里跑的那条路径。
"""
from __future__ import annotations
import pytest  # noqa: E402

import asyncio
import os
import secrets as _secrets
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

_BACKEND = Path(__file__).resolve().parents[1]


@contextmanager
def temp_schema():
    """业务库内临时 schema(等价干净库;结束 DROP CASCADE)。

    与 test_empty_db_bootstrap 同口径:gimbal 用户通常无 CREATEDB 权限。
    yield (schema, sync_url) —— sync_url 是把 search_path 编进 options
    的 psycopg URL,可直接喂 alembic。
    """
    url = os.environ["TEST_DATABASE_URL"]  # conftest 已保证 PG 形状
    schema = f"t_mig_{_secrets.token_hex(4)}"

    async def _admin(stmt: str) -> None:
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy import text

        eng = create_async_engine(url, isolation_level="AUTOCOMMIT")
        try:
            async with eng.connect() as c:
                await c.execute(text(stmt))
        finally:
            await eng.dispose()

    asyncio.run(_admin(f'CREATE SCHEMA "{schema}"'))
    try:
        sync_url = (
            url.replace("postgresql+asyncpg://", "postgresql+psycopg://")
            + "?options=" + quote(f"-csearch_path={schema}")
        )
        yield schema, sync_url
    finally:
        asyncio.run(_admin(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))


def _cfg(sync_url: str):
    from app.core.migrations import _alembic_config

    return _alembic_config(sync_url)


def _revision(sync_url: str) -> str | None:
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import create_engine

    eng = create_engine(sync_url)
    try:
        with eng.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        eng.dispose()


def _head() -> str:
    """链头 revision(计算值:新迁移加入后旧用例的「升到头」断言不过期)。"""
    from alembic.script import ScriptDirectory

    return ScriptDirectory(str(_BACKEND / "alembic")).get_current_head()


def _add_legacy_visibility(eng) -> None:
    """S1.9(0043 删列后)迁移链兼容:补加 visibility 列(默认 private)。"""
    with eng.begin() as conn:
        for t in ("composer_scenarios", "suites",
                  "report_definitions", "integration_tasks"):
            conn.exec_driver_sql(
                f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS visibility "
                "VARCHAR(16) NOT NULL DEFAULT 'private'")


def _add_legacy_alias_columns(eng) -> None:
    """S6(0047 删列后)迁移链兼容:补回 service_aliases 的四个旧列,
    供 0044–0046 的存量回填用例按旧形态造数。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE service_aliases "
            "ADD COLUMN IF NOT EXISTS base_url VARCHAR(512), "
            "ADD COLUMN IF NOT EXISTS environment_id INTEGER "
            "REFERENCES environments(id), "
            "ADD COLUMN IF NOT EXISTS credential_alias VARCHAR(64), "
            "ADD COLUMN IF NOT EXISTS owner_user_id INTEGER "
            "REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED")


def _add_legacy_integration_tier(eng) -> None:
    """0071 拆表后的链兼容:补回拆表前两层形态的实例层列
    (integration_tasks)与投递关联旧列(webhook_deliveries.instance_
    id),供 ≤0070 时代的迁移语句(0030/0036–0041 等)按旧形态重放;
    0071 链腿按存在性守卫照常拆形(清空实例行 → 删列 → 换绑投递 FK)。
    仅测试造形用(与 _create_retired_tables 同纪律)。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE integration_tasks "
            "ADD COLUMN IF NOT EXISTS template_id INTEGER "
            "REFERENCES integration_tasks(id), "
            "ADD COLUMN IF NOT EXISTS holder_id INTEGER "
            "REFERENCES users(id), "
            "ADD COLUMN IF NOT EXISTS enabled BOOLEAN "
            "NOT NULL DEFAULT true, "
            "ADD COLUMN IF NOT EXISTS next_run_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS state VARCHAR(16) "
            "NOT NULL DEFAULT 'idle', "
            "ADD COLUMN IF NOT EXISTS paused_reason VARCHAR(32) "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS running_since TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS last_run_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS last_error TEXT NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS last_outputs JSONB "
            "NOT NULL DEFAULT '{}'::jsonb, "
            "ADD COLUMN IF NOT EXISTS state_vars JSONB "
            "NOT NULL DEFAULT '{}'::jsonb, "
            "ADD COLUMN IF NOT EXISTS last_manual_run_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS fail_streak INTEGER "
            "NOT NULL DEFAULT 0, "
            "ADD COLUMN IF NOT EXISTS run_status VARCHAR(16) "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS check_status VARCHAR(16) "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS check_message TEXT "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS check_changed_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS check_notified_status VARCHAR(16) "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS check_notified_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS consent_fingerprint VARCHAR(64) "
            "NOT NULL DEFAULT '', "
            "ADD COLUMN IF NOT EXISTS consented_at TIMESTAMPTZ, "
            "ADD COLUMN IF NOT EXISTS credential_source VARCHAR(16)")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_integration_instance "
            "ON integration_tasks (template_id, holder_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_integration_due "
            "ON integration_tasks (state, enabled, next_run_at)")
        conn.exec_driver_sql(
            "ALTER TABLE webhook_deliveries "
            "ADD COLUMN IF NOT EXISTS instance_id INTEGER "
            "REFERENCES integration_tasks(id) ON DELETE SET NULL")


def _relax_project_zone(eng) -> None:
    """时代造形(UPC M2/0068 后):对象表 ``project_id`` 放回可空、摘
    M2 新增形状 CHECK —— 旧「空 = 私有区」时代(≤0067)的造数直插
    需要;升级到 head 的链腿由 0068 回填后再钉 NOT NULL(不升到头的
    用例保持时代形态)。"""
    with eng.begin() as conn:
        for t in ("composer_scenarios", "suites", "report_definitions",
                  "suite_members", "composer_run_schemes"):
            conn.exec_driver_sql(
                f"ALTER TABLE {t} ALTER COLUMN project_id DROP NOT NULL")
        conn.exec_driver_sql(
            "ALTER TABLE integration_tasks "
            "ALTER COLUMN project_id DROP NOT NULL")
        conn.exec_driver_sql(
            "ALTER TABLE integration_tasks "
            "DROP CONSTRAINT IF EXISTS ck_integration_task_shape")
        conn.exec_driver_sql(
            "ALTER TABLE composer_run_schemes "
            "DROP CONSTRAINT IF EXISTS ck_scheme_combo_repair")
        # 0082:方案固定执行配置的外键(→ exec_configs,NO ACTION)会挡住链上
        # 0053 downgrade 的 drop_table(exec_configs)—— 不升到 head 的窗口
        # 用例走不到 0082 的降级腿,时代造形先摘外键(列留着:ORM 造数按
        # 当前模型写入);升到 head 时 0082 按存在性守卫真实补回
        conn.exec_driver_sql(
            "ALTER TABLE composer_run_schemes "
            "DROP CONSTRAINT IF EXISTS fk_scheme_exec_config")
        # 0083:执行配置条目 → 参与者组合的关联表(对 exec_configs 与
        # account_combos 各有一条外键)是 create_all 预建的「未来表」,同样挡
        # 链上 0053 / 0067 downgrade 的 drop_table;时代造形先整表摘除(升到
        # head 时 0083 按存在性守卫真实建回)
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS exec_config_combo_refs CASCADE")


def _strip_upc_shapes(eng) -> None:
    """时代造形(§20.4 双路径真实性收口):baseline 的 ``create_all`` 按
    **当前模型**建表,UPC 形状(0067/0068 负责新增的列与表)天然就位 ——
    不摘除则 ``upgrade head`` 链腿上两迁移的增量分支被存在性守卫全部
    空转,「迁移链 vs fresh」比较成为同义反复(假绿)。本助手按两迁移
    的 add/建表清单**逆**摘除,把链路径起点还原到 ≤0066 时代形态;后续
    ``upgrade head`` 真实执行回填/加列/建约束(§20.4 的被测对象)。

    摘除面冻结自 0067/0068 的增量分支(projects 四列 / run_schemes 六列
    / suite_members 一列 / 四张新表);已有列(scenarios/suites/
    report_definitions/integration_tasks 的 ``project_id``)是 0066 前的
    存量形状,不动。仅测试造形用 —— 产品面空库语义不变。
    """
    with eng.begin() as conn:
        # 列先于表:复合 FK(方案→组合)随列自动消亡,再 DROP TABLE 无挂碍
        for c in ("scheme_uid", "project_id", "account_combo_id",
                  "repair_status", "repair_reason", "revision"):
            conn.exec_driver_sql(
                f"ALTER TABLE composer_run_schemes "
                f"DROP COLUMN IF EXISTS {c} CASCADE")
        # 0082:方案固定执行配置的外键同样会挡 0053 downgrade 的
        # drop_table(exec_configs);随列一并摘除(升到 head 时 0082 补回)
        conn.exec_driver_sql(
            "ALTER TABLE composer_run_schemes "
            "DROP CONSTRAINT IF EXISTS fk_scheme_exec_config")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members DROP COLUMN IF EXISTS project_id CASCADE")
        for c in ("project_uid", "owner_id", "is_default", "status"):
            conn.exec_driver_sql(
                f"ALTER TABLE projects DROP COLUMN IF EXISTS {c} CASCADE")
        # 0083:执行配置条目 → 参与者组合的关联表先整表摘除(对 exec_configs
        # 与 account_combos 各有外键,不摘则下面两表的 CASCADE 只带掉外键、
        # 留下一张空壳,升到 head 时 0083 的建表分支被守卫空转)
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS exec_config_combo_refs CASCADE")
        for t in ("scenario_asset_imports", "scheme_repair_diagnosis",
                  "scheme_repair_events", "account_combos"):
            conn.exec_driver_sql(f"DROP TABLE IF EXISTS {t} CASCADE")
        # v2.10 §11.2(0070):exec_configs 回 0053 时代形状 —— 单表互斥
        # FK 的增量分支真实重放(XOR 换形/回填/旧列退役)
        _strip_exec_config_owner_shape(conn)


def _strip_exec_config_owner_shape(conn) -> None:
    """exec_configs 摘除 0070 新形状、放回 (scope, scope_id) 时代形态:
    新列(连带 FK/部分唯一索引 CASCADE)与新 CHECK 先摘,再补旧两列、
    旧复合唯一约束与旧默认部分唯一索引。仅测试造形用。"""
    # 0083 的关联表 exec_config_combo_refs 是「未来表」:FK 挂在 exec_configs.id
    # 上(下面的 DROP COLUMN CASCADE 带不掉它),不摘则 0069/0070 链腿继续往
    # 下降时 0053 downgrade 的 drop_table(exec_configs) 被它挡住
    conn.exec_driver_sql(
        "DROP TABLE IF EXISTS exec_config_combo_refs CASCADE")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs "
        "DROP CONSTRAINT IF EXISTS ck_exec_configs_owner_shape")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs DROP COLUMN IF EXISTS principal_id CASCADE")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs DROP COLUMN IF EXISTS project_id CASCADE")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs "
        "ADD COLUMN IF NOT EXISTS scope VARCHAR(16) NOT NULL DEFAULT 'user'")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs "
        "ADD COLUMN IF NOT EXISTS scope_id INTEGER NOT NULL DEFAULT 0")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs "
        "DROP CONSTRAINT IF EXISTS uq_exec_configs_scope_name")
    conn.exec_driver_sql(
        "ALTER TABLE exec_configs "
        "ADD CONSTRAINT uq_exec_configs_scope_name "
        "UNIQUE (scope, scope_id, name)")
    conn.exec_driver_sql(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_exec_configs_default "
        "ON exec_configs (scope, scope_id) WHERE is_default")


def _to_exec_config_era_shape(eng) -> None:
    """0069/0070 链腿的时代起点(独立于 _strip_upc_shapes 的局部造形):
    把 baseline(当前模型 = 0070 新形状)的 exec_configs 还原到
    0053 时代,使两迁移的真实增量可重放。"""
    with eng.begin() as conn:
        _strip_exec_config_owner_shape(conn)


def _create_retired_tables(eng) -> None:
    """时代造形(P2-A 裁定的恢复机制,本批落地):0057 退役
    ``service_aliases`` / ``auth_sessions`` / ``service_meta`` 与
    ``environments.lines`` 后,baseline 的 ``create_all``(当前模型)不再
    产出它们 —— 触碰旧表的历史增量(0006/0016/0038/0057 等)在空库上
    无法重放。本助手按**退役前最终形态**幂等补建,使逐版本重放回到
    0057 之前时代的测试环境:护栏型迁移(0006/0019/0044–0047,内省后
    空转)照旧,0057 读空表后照常退役(数据转换零行 = 零副作用)。

    仅测试造形用 —— 产品面空库语义不变(决策 8:upgrade baseline +
    stamp head,不走本机制)。形态冻结自 git 历史(5ee3874a~1 的
    ServiceAlias/AuthSession/ServiceMeta 模型 + c918a78f~1 的
    environments.lines),退役表不会再演化。
    """
    with eng.begin() as conn:
        # 0072(计划切片 2):create_all 预建的「未来表」integration_
        # subscriptions 对 exec_configs 有 FK(NO ACTION),会挡住链上
        # 0053 downgrade 的 drop_table(exec_configs)。时代造形一并
        # 摘除(CASCADE 只带掉 FK);升回 0071 时守卫式建表重建。
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS integration_subscriptions CASCADE")
        # 0083:同款「未来表」exec_config_combo_refs(对 exec_configs /
        # account_combos 各有外键)一并摘除;升回 0083 时守卫式建表重建
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS exec_config_combo_refs CASCADE")
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS service_aliases ("
            " alias_name VARCHAR(128) PRIMARY KEY,"
            " base_service VARCHAR(128) NOT NULL,"
            " slot VARCHAR(64),"
            " kind VARCHAR(16) NOT NULL DEFAULT 'plate',"
            " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
            " updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_service_alias_base "
            "ON service_aliases (base_service)")
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS auth_sessions ("
            " id SERIAL PRIMARY KEY,"
            " owner_id INTEGER REFERENCES users(id)"
            "   ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED,"
            " project_id INTEGER,"
            " alias VARCHAR(64) NOT NULL,"
            " system VARCHAR(128) NOT NULL DEFAULT '',"
            " env_id INTEGER REFERENCES environments(id)"
            "   ON DELETE SET NULL,"
            " slot VARCHAR(64) NOT NULL DEFAULT '',"
            " account_fields JSONB NOT NULL DEFAULT '{}',"
            " is_default BOOLEAN NOT NULL DEFAULT false,"
            " url TEXT NOT NULL,"
            " username_enc TEXT NOT NULL,"
            " password_enc TEXT NOT NULL,"
            " token_type VARCHAR(32) NOT NULL DEFAULT 'Bearer',"
            " expires_in INTEGER NOT NULL DEFAULT 7200,"
            " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
            " updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
            " CONSTRAINT uq_auth_owner_system_env_slot UNIQUE"
            "   NULLS NOT DISTINCT"
            "   (owner_id, project_id, system, env_id, slot),"
            " CONSTRAINT ck_auth_owner_xor_project CHECK"
            "   ((owner_id IS NULL) <> (project_id IS NULL)))")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_auth_sessions_owner_id "
            "ON auth_sessions (owner_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_auth_sessions_project_id "
            "ON auth_sessions (project_id)")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_auth_slot_default "
            "ON auth_sessions (owner_id, project_id, slot)"
            " NULLS NOT DISTINCT WHERE is_default")
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS service_meta ("
            " service_name VARCHAR(128) PRIMARY KEY,"
            " description VARCHAR(512) NOT NULL DEFAULT '',"
            " updated_by INTEGER,"
            " created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
            " updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        # environments.lines(0057 退役):0016 只在**建表**时带它,不会
        # 给已存在的表补列 —— 造形统一管;建为 jsonb(0022 后终态)
        conn.exec_driver_sql(
            "ALTER TABLE environments ADD COLUMN IF NOT EXISTS lines "
            "JSONB NOT NULL DEFAULT '{}'")
        # carry_service_bindings 坐标回退(0057 §⑧改列,均无护栏):
        # service_name→config_key、+env_id、唯一键 NND 重建 —— 0046 的
        # 去重/回填与 0054 的搬迁都按 service_name 引用。唯一键不用手动
        # 回退:0046 按名 drop 后重建旧四列形态,0057 再重建终态。
        from sqlalchemy import inspect as _inspect
        _cols = {c["name"] for c in _inspect(eng).get_columns(
            "carry_service_bindings")}
        if "config_key" in _cols and "service_name" not in _cols:
            conn.exec_driver_sql(
                "ALTER TABLE carry_service_bindings "
                "RENAME COLUMN config_key TO service_name")
        if "env_id" in _cols:
            conn.exec_driver_sql(
                "ALTER TABLE carry_service_bindings DROP COLUMN env_id")
        # 0057 的四张新表(services/system_env_instances/service_
        # identities/auth_accounts)create_all 已建出,但重放跨 0057 时
        # 由迁移自建(§①create_table 无护栏)→ 造形撤掉。引用它们的
        # access_token_scopes 两枚 FK 先换成 0033 旧指向(0057 §⑨ 按
        # **名** drop 后重建回新表 —— 名字沿用 PG 默认,create_all 与
        # 0033 一致)。
        if _inspect(eng).has_table("service_identities"):
            conn.exec_driver_sql(
                "ALTER TABLE access_token_scopes DROP CONSTRAINT IF EXISTS "
                "access_token_scopes_alias_name_fkey")
            conn.exec_driver_sql(
                "ALTER TABLE access_token_scopes DROP CONSTRAINT IF EXISTS "
                "access_token_scopes_auth_id_fkey")
            # 0064 的授权表(create_all 产出)同属未来表 —— 其 FK 压在
            # project_promotions/service_identities 上,不撤会挡老迁移
            # 的 drop/recreate(0040–0042 区划系)。
            conn.exec_driver_sql(
                "DROP TABLE IF EXISTS identity_project_grants CASCADE")
            conn.exec_driver_sql(
                "DROP TABLE IF EXISTS service_identities CASCADE")
            conn.exec_driver_sql(
                "DROP TABLE IF EXISTS auth_accounts CASCADE")
            conn.exec_driver_sql("DROP TABLE IF EXISTS system_env_instances")
            conn.exec_driver_sql("DROP TABLE IF EXISTS services")
            conn.exec_driver_sql(
                "ALTER TABLE access_token_scopes ADD CONSTRAINT "
                "access_token_scopes_alias_name_fkey "
                "FOREIGN KEY (alias_name) "
                "REFERENCES service_aliases (alias_name)")
            conn.exec_driver_sql(
                "ALTER TABLE access_token_scopes ADD CONSTRAINT "
                "access_token_scopes_auth_id_fkey "
                "FOREIGN KEY (auth_id) REFERENCES auth_sessions (id) "
                "ON DELETE CASCADE")


def _to_0072_execution_shape(eng) -> None:
    """时代造形(0073 前执行面):executions/快照表/两张新表/场景版本列/
    凭证版本列回 0072 时代形态 —— fresh 链 baseline 按当前模型建出终态,
    不回退则 0073 的改名/清空/建约束增量全部被守卫空转(假绿)。仅测试
    造形用 —— 产品面空库语义不变。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "DROP TRIGGER IF EXISTS trg_execution_once_written ON executions")
        conn.exec_driver_sql(
            "DROP TRIGGER IF EXISTS trg_composer_scenarios_revision "
            "ON composer_scenarios")
        for ck in ("ck_execution_source", "ck_execution_project_snapshot",
                   "ck_execution_source_revision",
                   "ck_execution_integration_columns",
                   "ck_execution_dispatch_state",
                   "ck_execution_dispatch_reason", "ck_execution_accepted",
                   "ck_execution_signing_status"):
            conn.exec_driver_sql(
                f"ALTER TABLE executions DROP CONSTRAINT IF EXISTS {ck}")
        conn.exec_driver_sql(
            "ALTER TABLE executions RENAME COLUMN source_type TO kind")
        conn.exec_driver_sql(
            "ALTER TABLE executions RENAME COLUMN project_id_snapshot "
            "TO project_id")
        conn.exec_driver_sql(
            "DROP INDEX IF EXISTS ix_executions_project_id_snapshot")
        for col in ("source_id", "source_revision", "principal_id_snapshot",
                    "project_uid_snapshot", "subscription_id", "template_id",
                    "template_revision", "exec_config_id",
                    "exec_config_revision", "dispatch_state", "launch_id",
                    "executor_instance_id", "executor_instance_epoch",
                    "executor_run_id", "accepted_at", "dispatch_reason"):
            conn.exec_driver_sql(
                f"ALTER TABLE executions DROP COLUMN IF EXISTS {col} CASCADE")
        conn.exec_driver_sql(
            "ALTER TABLE executions ALTER COLUMN scenario_id SET NOT NULL")
        conn.exec_driver_sql(
            "ALTER TABLE execution_snapshots RENAME COLUMN source_snapshot "
            "TO snapshot")
        conn.exec_driver_sql(
            "ALTER TABLE execution_snapshots DROP COLUMN IF EXISTS "
            "execution_context_snapshot")
        # 0073 新表(future-table 先例:同 integration_subscriptions)
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS integration_cancellation_outbox CASCADE")
        conn.exec_driver_sql("DROP TABLE IF EXISTS executor_instances CASCADE")
        conn.exec_driver_sql(
            "ALTER TABLE composer_scenarios DROP COLUMN IF EXISTS revision"
            " CASCADE")
        conn.exec_driver_sql(
            "ALTER TABLE auth_accounts DROP COLUMN IF EXISTS "
            "credential_version CASCADE")


def _upgrade_to(sync_url: str, rev: str) -> None:
    """空 schema → baseline → 时代造形 → 续升 ``rev``。

    等价于旧「单段 ``command.upgrade(cfg, rev)``」—— 那时 baseline 的
    create_all 还产出退役表,如今须在 baseline 后插入造形才能继续重放。
    """
    from alembic import command
    from sqlalchemy import create_engine

    command.upgrade(_cfg(sync_url), "0001_baseline")
    _eng = create_engine(sync_url)
    try:
        _create_retired_tables(_eng)
        # 0071 拆表后:≤0070 时代的链腿需要两层形态的实例层列
        if not rev.startswith("0071") and rev != _head():
            _add_legacy_integration_tier(_eng)
        # UPC M2(0068 收口 NOT NULL 后):升到 0068 之前的 revision 时,
        # 对象表仍处「空 = 私有区」时代 —— 放回可空 + 摘 M2 形状
        # CHECK,后续迁移腿与时代造数才能按旧形态重放
        if not rev.startswith("0068") and rev != _head():
            _relax_project_zone(_eng)
    finally:
        _eng.dispose()
    command.upgrade(_cfg(sync_url), rev)


def test_full_chain_from_empty():
    """空 schema → ``upgrade head``:全链从零可跑(空库门的产品面等价物,
    新迁移加入后自动纳入覆盖)。"""
    from alembic import command
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, inspect, text

    with temp_schema() as (_schema, sync_url):
        # S1.9:baseline 无 visibility 列,旧迁移引用 → stamp + 补列 + 升链
        # 先跑到 baseline(建表),补 visibility 列 + 退役前三表(时代造形),
        # 再升到 head
        command.upgrade(_cfg(sync_url), "0001_baseline")
        from sqlalchemy import create_engine as _ce
        _eng = _ce(sync_url)
        try:
            _add_legacy_visibility(_eng)
            _create_retired_tables(_eng)
            _add_legacy_integration_tier(_eng)
        finally:
            _eng.dispose()
        command.upgrade(_cfg(sync_url), "head")

        head = ScriptDirectory(str(_BACKEND / "alembic")).get_current_head()
        assert _revision(sync_url) == head

        eng = create_engine(sync_url)
        try:
            with eng.connect() as conn:
                names = set(inspect(conn).get_table_names())
                # 0040:fresh 链上两表由 baseline 建出、公共项目由 0040 种
                public_n = conn.execute(text(
                    "SELECT count(*) FROM projects "
                    "WHERE kind = 'public'")).scalar()
        finally:
            eng.dispose()
        for required in ("users", "integration_tasks", "access_tokens",
                         "projects", "project_members"):
            assert required in names, f"缺表 {required}"
        assert public_n == 1  # 公共项目恰一行(种子对 fresh 链同样生效)


# ── 0036_role_rename(authz W1)─────────────────────────────────────
# 三件事(更名/加列/恢复)分别断言(dev-plan 评审 R10);恢复 SQL 的字段
# 口径对照 revive_paused_instances(评审 N10),范围仅实例、模板行不动
# (评审 E4)。

from datetime import UTC, datetime, timedelta  # noqa: E402

import pytest  # noqa: E402

_ROLE_MAP = {"admin": "super_admin", "member": "admin", "user": "user"}

_ROLE_FORMS = [
    pytest.param([("root", "admin"), ("worker", "user")], id="only_admin"),
    pytest.param(
        [("root", "admin"), ("op", "member"), ("worker", "user")], id="mixed"),
    pytest.param([("__platform__", "admin", True)], id="only_platform"),
]


def _add_legacy_identity_mode(eng) -> None:
    """create_all 是当前模型(identity_mode 列已随 0039 删除);0039 之前
    的存量库带该列 —— 补回,供 0036–0038 的迁移语句操作。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE integration_tasks ADD COLUMN identity_mode "
            "VARCHAR(16) NOT NULL DEFAULT 'personal'")


def _to_0035_shape(eng) -> None:
    """create_all 是当前模型(已含新列);撤掉新列模拟 0035 存量库。"""
    _add_legacy_visibility(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE users DROP COLUMN must_change_password")
    _add_legacy_identity_mode(eng)
    # 0071 拆表后:≤0035 时代两层实例列随造形补回(0036–0041 引用)
    _add_legacy_integration_tier(eng)


@pytest.mark.parametrize("seed", _ROLE_FORMS)
def test_0036_role_rename(seed):
    """① 角色更名(三数据形态)+ ② must_change_password 列;downgrade 回填。"""
    from alembic import command
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.user import User

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            with Session(eng) as s:
                for row in seed:
                    s.add(User(
                        username=row[0], display_name="", password_hash="x",
                        role=row[1],
                        is_system=(len(row) > 2 and row[2]),
                        updated_at=(datetime.now(UTC)
                                    - timedelta(hours=1)),
                    ))
                s.commit()
            _to_0035_shape(eng)
            command.stamp(_cfg(sync_url), "0035_execution_steps")

            # ── ① 角色更名 ──(帽 0056:0057 无回滚,下文降级腿不得跨)
            command.upgrade(_cfg(sync_url), "0056_client_ref_unique")
            assert _revision(sync_url) == "0056_client_ref_unique"
            with eng.connect() as conn:
                rows = {
                    u: (role, ts) for u, role, ts in conn.exec_driver_sql(
                        "select username, role, updated_at from users"
                    ).fetchall()}
            expect = {
                row[0]: (row[1] if len(row) > 2 and row[2]
                         else _ROLE_MAP[row[1]])
                for row in seed}
            assert {u: r for u, (r, _) in rows.items()} == expect, rows
            # updated_at 只在角色被改写的行上刷新;user 行与 is_system
            # 行不在 UPDATE 范围,必须保持原值(钉「不动」语义)。
            cutoff = datetime.now(UTC) - timedelta(minutes=30)
            for row in seed:
                name, touched = row[0], row[1] in ("admin", "member") and not (
                    len(row) > 2 and row[2])
                ts = rows[name][1]
                if touched:
                    assert ts > cutoff, f"{name} 的 updated_at 未被迁移刷新"
                else:
                    assert ts < cutoff, f"{name} 不应被迁移触碰: {ts}"

            # ── ② must_change_password 列(与 ① 分开断言) ──
            with eng.connect() as conn:
                col = conn.exec_driver_sql(
                    "select data_type, column_default"
                    " from information_schema.columns"
                    f" where table_schema = '{_schema}'"
                    "   and table_name = 'users'"
                    "   and column_name = 'must_change_password'"
                ).first()
                assert col is not None, "列未加回"
                assert col[0] == "boolean"
                assert col[1] and "false" in col[1]
                flagged = conn.exec_driver_sql(
                    "select count(*) from users"
                    " where must_change_password").scalar_one()
                assert flagged == 0

            # ── downgrade:角色回填(反序)+ 删列 ──
            command.downgrade(_cfg(sync_url), "0035_execution_steps")
            with eng.connect() as conn:
                back = {u: r for u, r in conn.exec_driver_sql(
                    "select username, role from users").fetchall()}
                assert back == {row[0]: row[1] for row in seed}, back
                # schema 过滤不可省:库里可能有其他测试残留的 t_* schema
                # (information_schema 不过滤会数到别人的 users 表)
                has = conn.exec_driver_sql(
                    "select count(*) from information_schema.columns"
                    f" where table_schema = '{_schema}'"
                    "   and table_name = 'users'"
                    "   and column_name = 'must_change_password'"
                ).scalar_one()
                assert has == 0
        finally:
            eng.dispose()


def test_0036_revives_token_owner_ineligible():
    """③ 恢复 SQL:仅 ``template_id IS NOT NULL`` 且原因匹配的实例被恢复
    (state='idle' + paused_reason 清空 + next_run_at 刷新);其他暂停
    原因与模板行不动。SQL 恢复不发恢复通知 —— 与函数恢复的这一差异
    可接受(评审 N10),此处只钉数据口径。"""
    from alembic import command
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.integration_task import IntegrationTask
    from app.models.user import User

    def _tpl(name: str, owner: int) -> IntegrationTask:
        # 0071 拆表:模板行只有目录/建议列;实例层字段随两层形态由
        # 裸 SQL 落(见下方 _inst_sql)
        return IntegrationTask(
            name=name, owner_id=owner,
            target_type="scenario",
            scenario_id="sc-1", target_system="fin",
            trigger_cron="*/5 * * * *", result_policy="latest",
            card_template="status")

    def _inst_sql(s, name, owner, tpl_id, holder, reason, next_at):
        # ≤0035 两层形态的实例行裸 SQL(ORM 模型已无实例列)
        from sqlalchemy import text
        s.execute(text(
            "INSERT INTO integration_tasks "
            "(name, owner_id, target_type, scenario_id, "
            " trigger_cron, result_policy, target_system, "
            " card_template, output_mapping, state_mapping, "
            " state, paused_reason, next_run_at) "
            "VALUES (:n, :o, 'scenario', 'sc-1', '*/5 * * * *', "
            "        'latest', 'fin', 'status', "
            "        '{}'::jsonb, '{}'::jsonb, 'paused', :pr, :nr)"
        ).bindparams(n=name, o=owner, pr=reason, nr=next_at))

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            # 0071 拆表:两层实例列先于种子补回(裸 SQL 种实例行)
            _add_legacy_integration_tier(eng)
            with Session(eng) as s:
                root = User(username="root", display_name="",
                            password_hash="x", role="admin")
                op = User(username="op", display_name="",
                          password_hash="x", role="member")
                worker = User(username="worker", display_name="",
                              password_hash="x", role="user")
                s.add_all([root, op, worker])
                s.flush()
                tpl = _tpl("tpl", root.id)  # 模板行:同款暂停,必须不动
                s.add(tpl)
                s.flush()
                # 模板行也带同款暂停(两层时代模板行有 state 列;
                # ORM 模型已无该列 —— 裸 SQL 补)
                from sqlalchemy import text as _t
                s.execute(_t(
                    "UPDATE integration_tasks SET state = 'paused', "
                    "paused_reason = 'token_owner_ineligible' "
                    "WHERE id = :i").bindparams(i=tpl.id))
                past = datetime.now(UTC) - timedelta(hours=2)
                # 两个实例行(uq:(template_id, holder_id) 唯一 ——
                # 换 holder 保持并存);裸 SQL 按两层形态落
                _inst_sql(s, "inst_target", root.id, tpl.id,
                          op.id, "token_owner_ineligible", past)
                _inst_sql(s, "inst_other", root.id, tpl.id,
                          worker.id, "missing_credential", past)
                # 实例行归属模板(裸 SQL 补外键位)
                s.execute(_t(
                    "UPDATE integration_tasks SET template_id = :t, "
                    "holder_id = :h WHERE name = :n")
                    .bindparams(t=tpl.id, h=op.id, n="inst_target"))
                s.execute(_t(
                    "UPDATE integration_tasks SET template_id = :t, "
                    "holder_id = :h WHERE name = :n")
                    .bindparams(t=tpl.id, h=worker.id, n="inst_other"))
                s.commit()
            _to_0035_shape(eng)
            command.stamp(_cfg(sync_url), "0035_execution_steps")
            command.upgrade(_cfg(sync_url), "0056_client_ref_unique")

            with eng.connect() as conn:
                rows = {n: (st, pr, nr) for n, st, pr, nr in conn.exec_driver_sql(
                    "select name, state, paused_reason, next_run_at"
                    " from integration_tasks").fetchall()}
            # 目标实例:三字段全恢复
            st, pr, nr = rows["inst_target"]
            assert (st, pr) == ("idle", "")
            assert nr > past + timedelta(hours=1), "next_run_at 未刷新"
            # 其他暂停原因 / 模板行:不动
            assert rows["inst_other"][:2] == ("paused", "missing_credential")
            assert rows["tpl"][:2] == ("paused", "token_owner_ineligible")
        finally:
            eng.dispose()



# ── 0037_report_def_maintainer(authz W9-2)─────────────────────────
def test_0037_report_def_visibility_backfill():
    """公共态从 owner_id IS NULL 改为 visibility 列:存量无主行回填
    public(owner 保持 NULL);有主行保持 private;downgrade drop 列
    即回旧口径(无主 = 公共)。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.report_definition import ReportDefinitionRow

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            # S1.9:create_all 已无 visibility 列(0043 删列后模型),
            # 天然即 0036 形态(无 visibility 列的 report_definitions)
            with eng.begin() as c:
                # 造数据:无主 = 旧公共态;有主 = 私有
                c.execute(text(
                    "INSERT INTO report_definitions "
                    "(name, description, definition, owner_id) VALUES "
                    "('legacy-pub', '', '{}', NULL), "
                    "('owned', '', '{}', 7)"))
            command.stamp(_cfg(sync_url), "0036_role_rename")
            command.upgrade(_cfg(sync_url), "0037_report_def_maintainer")

            with eng.connect() as c:
                rows = {r: (v, o) for r, v, o in c.execute(text(
                    "SELECT name, visibility, owner_id "
                    "FROM report_definitions"))}
            # 无主 → public(owner 不动);有主 → private
            assert rows["legacy-pub"] == ("public", None)
            assert rows["owned"] == ("private", 7)

            command.downgrade(_cfg(sync_url), "0036_role_rename")
            cols = {c["name"] for c in inspect(eng).get_columns(
                "report_definitions")}
            assert "visibility" not in cols
        finally:
            eng.dispose()


# ── 0038_platform_retire(authz C1)─────────────────────────────────
def test_0038_platform_retire():
    """四步各断言:① __platform__ 自持实例删;② 模板 personal ∧ public
    ∧ 属主 __platform__(实例行同改,个人模板不动);③ 系统用户会话与
    平台令牌删;④ 约束生效(写 platform 即拒)。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.integration_task import IntegrationTask
    from app.models.user import User

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            # 0071 拆表:两层实例列先于种子补回
            _add_legacy_integration_tier(eng)
            with eng.begin() as c:
                # 0052 CHECK(kind 形状)按当前模型建表即在 —— 模拟 0038 前
                # 存量库(含平台令牌行)先摘掉
                c.execute(text("ALTER TABLE access_tokens DROP CONSTRAINT"
                               " IF EXISTS ck_token_kind_shape"))
            with Session(eng) as s:
                plat = User(username="__platform__", display_name="",
                            password_hash="x", role="user", is_system=True)
                root = User(username="root", display_name="",
                            password_hash="x", role="admin")
                sub = User(username="sub", display_name="",
                           password_hash="x", role="user")
                s.add_all([plat, root, sub])
                s.flush()
                # 平台模板(私有)+ 平台唯一实例 + 订阅者实例
                tpl = IntegrationTask(
                    name="plat-tpl", owner_id=root.id,
                    target_type="scenario",
                    scenario_id="sc-1", target_system="fin",
                    trigger_cron="*/5 * * * *", result_policy="latest",
                    card_template="status")
                s.add(tpl)
                s.flush()
                # 0071: instance rows via raw SQL (two-tier era shape)
                for _holder in (plat.id, sub.id):
                    s.execute(text(
                        "INSERT INTO integration_tasks "
                        "(name, owner_id, template_id, holder_id, "
                        " target_type, trigger_cron, result_policy, "
                        " target_system, card_template, "
                        " output_mapping, state_mapping, state) "
                        "VALUES ('plat-tpl', :o, :t, :h, 'scenario', "
                        "        '*/5 * * * *', 'latest', 'fin', "
                        "        'status', '{}'::jsonb, '{}'::jsonb, "
                        "        'idle')"
                    ).bindparams(o=root.id, t=tpl.id, h=_holder))
                # 对照:root 的个人公共模板 —— 属主不随平台模板改
                own = IntegrationTask(
                    name="own-tpl", owner_id=root.id,
                    target_type="scenario",
                    scenario_id="sc-2", target_system="fin",
                    trigger_cron="*/5 * * * *", result_policy="latest",
                    card_template="status")
                s.add(own)
                # 平台凭证池(系统用户会话)与平台令牌。会话行走裸 SQL
                # (AuthSession 模型已随 0057 退役,造形表在;别名=槽位
                # 兼容期同值)。
                from app.models.access_token import AccessToken
                s.execute(text(
                    "INSERT INTO auth_sessions (owner_id, project_id,"
                    " alias, system, slot, url, username_enc, password_enc,"
                    " token_type, expires_in, account_fields, is_default)"
                    " VALUES (:o, NULL, 'gitlab', '', 'gitlab',"
                    " 'https://git', 'u', 'p', 'Bearer', 7200, '{}', true)"),
                    {"o": plat.id})
                from datetime import UTC, datetime, timedelta
                s.add(AccessToken(kind="platform", name="pt",
                                  token_hash="x" * 64, token_hint="gtk-pt",
                                  principal_id=plat.id, created_by=root.id,
                                  expires_at=datetime.now(UTC)
                                  + timedelta(days=1)))
                s.commit()
                plat_id, sub_id, root_id = plat.id, sub.id, root.id
            # 0039 前的存量形态:补回 identity_mode 列,平台模板行置 platform
            _add_legacy_identity_mode(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "UPDATE integration_tasks SET identity_mode='platform' "
                    "WHERE name = 'plat-tpl' AND template_id IS NULL")
            _add_legacy_visibility(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "UPDATE integration_tasks SET visibility='public' "
                    "WHERE template_id IS NULL AND name='plat-tpl'")

            command.stamp(_cfg(sync_url), "0037_report_def_maintainer")
            command.upgrade(_cfg(sync_url), "0038_platform_retire")

            with eng.connect() as c:
                # ① 平台实例删;订阅者实例保留
                holders = [r for r in c.execute(text(
                    "SELECT holder_id FROM integration_tasks "
                    "WHERE template_id IS NOT NULL"))]
                assert holders == [(sub_id,)], holders
                # ② 模板 personal ∧ public ∧ 属主 __platform__
                row = c.execute(text(
                    "SELECT identity_mode, visibility, owner_id "
                    "FROM integration_tasks "
                    "WHERE template_id IS NULL AND name = 'plat-tpl'")).one()
                assert row == ("personal", "public", plat_id)
                # 订阅实例 owner_id 镜像模板属主;个人模板属主不动
                assert c.execute(text(
                    "SELECT owner_id FROM integration_tasks "
                    "WHERE template_id IS NOT NULL")).scalar() == plat_id
                assert c.execute(text(
                    "SELECT owner_id FROM integration_tasks "
                    "WHERE name = 'own-tpl'")).scalar() == root_id
                # ③ 会话/令牌删空
                assert c.execute(text(
                    "SELECT count(*) FROM auth_sessions")).scalar() == 0
                assert c.execute(text(
                    "SELECT count(*) FROM access_tokens")).scalar() == 0
            # ④ 约束:写 platform 即拒(独立连接,失败即回滚)
            import pytest
            import sqlalchemy as sa_exc
            with pytest.raises(sa_exc.exc.IntegrityError):
                with eng.connect() as c2:
                    with c2.begin():
                        c2.execute(text(
                            "UPDATE integration_tasks "
                            "SET identity_mode='platform' "
                            "WHERE template_id IS NULL AND name = 'plat-tpl'"))
            command.downgrade(_cfg(sync_url), "0037_report_def_maintainer")
            with eng.connect() as c:
                # connamespace 限定当前 schema(与 0039 _ck 同口径):
                # xdist 并行时其他 worker 的 0038 态同名约束会被全库扫
                # 数进来 —— 既有缺陷,UPC 链路加大并发窗口后暴露
                assert c.execute(text(
                    "SELECT count(*) FROM pg_constraint "
                    "WHERE conname = "
                    "'ck_integration_identity_personal' "
                    "AND connamespace = "
                    "current_schema()::regnamespace")).scalar() == 0
        finally:
            eng.dispose()


# ── 0039_drop_identity_mode(authz 收尾)───────────────────────────
def test_0039_drop_identity_mode():
    """0038 终态(列 + CHECK)→ 0039 删约束与列;downgrade 还原列(回填
    personal)与约束。"""
    from alembic import command
    from sqlalchemy import create_engine, text

    import app.models  # noqa: F401
    from app.core.db import Base

    def _cols(c) -> set[str]:
        return {r[0] for r in c.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'integration_tasks' "
            "AND table_schema = current_schema()"))}

    def _ck(c) -> int:
        # connamespace 限定当前 schema:xdist 并行时其他 worker 的临时
        # schema 同名约束会串数(全库扫是既有缺陷,UPC 链路加大了并发
        # 窗口才暴露;与 _cols 的 current_schema() 口径对齐)
        return c.execute(text(
            "SELECT count(*) FROM pg_constraint "
            "WHERE conname = 'ck_integration_identity_personal' "
            "AND connamespace = current_schema()::regnamespace")).scalar()

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _add_legacy_identity_mode(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE integration_tasks ADD CONSTRAINT "
                    "ck_integration_identity_personal "
                    "CHECK (identity_mode = 'personal')")
            command.stamp(_cfg(sync_url), "0038_platform_retire")
            command.upgrade(_cfg(sync_url), "0039_drop_identity_mode")
            with eng.connect() as c:
                assert "identity_mode" not in _cols(c)
                assert _ck(c) == 0
            command.downgrade(_cfg(sync_url), "0038_platform_retire")
            with eng.connect() as c:
                assert "identity_mode" in _cols(c)
                assert _ck(c) == 1
        finally:
            eng.dispose()


# ── 0040_project_zone(authz M2a S1.0)───────────────────────────────
def _to_0039_shape(eng) -> None:
    """create_all 是当前模型(已含 project_id / is_platform_template 与
    projects 两表);撤掉这些模拟 0039 存量库(PG 删列连带删索引与 FK,
    成员表先于项目表删)。UPC M2 形态回退:suite_members.project_id 与
    composer_run_schemes 的 M2 列(0039 时代不存在)CASCADE 卸除 ——
    复合 FK/候选键随列退场;project_id 列同用 CASCADE(复合边依赖它)。"""
    _add_legacy_visibility(eng)
    # 0071 拆表:≤0039 时代两层实例列随造形补回(0040/0041 引用)
    _add_legacy_integration_tier(eng)
    with eng.begin() as conn:
        # M2 列先卸(依赖 suite/scenario 的 project_id 复合边随 CASCADE 收)
        conn.exec_driver_sql(
            "ALTER TABLE suite_members DROP COLUMN IF EXISTS project_id"
            " CASCADE")
        for col in ("account_combo_id", "repair_status", "repair_reason",
                    "revision", "scheme_uid", "project_id"):
            conn.exec_driver_sql(
                f"ALTER TABLE composer_run_schemes DROP COLUMN IF EXISTS"
                f" {col} CASCADE")
        for t in ("composer_scenarios", "suites", "integration_tasks",
                  "report_definitions"):
            conn.exec_driver_sql(
                f"ALTER TABLE {t} DROP COLUMN project_id CASCADE")
        # executions 不参与:0073 起 project_id 改名 project_id_snapshot 且
        # 模型形状固定 —— 0040 的执行列动作在 fresh 腿守卫空转,断言随列
        # 名改读快照列(见 test_0040)。
        # 0039 形态:run_schemes 挂旧单列 scenario FK(复合边已随列退场)
        conn.exec_driver_sql(
            "ALTER TABLE composer_run_schemes ADD CONSTRAINT"
            " composer_run_schemes_scenario_id_fkey FOREIGN KEY"
            " (scenario_id) REFERENCES composer_scenarios (scenario_id)"
            " ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED")
        conn.exec_driver_sql(
            "ALTER TABLE integration_tasks "
            "DROP COLUMN is_platform_template")
        conn.exec_driver_sql("DROP TABLE project_members")
        # S7.2:project_promotions FK 挡 DROP projects —— 先卸(重塑
        # 0039 形态,该表本不存在);UPC M2 表同理先卸;0070 起
        # exec_configs.project_id FK 同样挡 DROP —— 一并先卸;0083 的关联表
        # exec_config_combo_refs 先于它引用的两表整表卸(CASCADE 只带掉外键)
        for t in ("project_promotions", "scenario_asset_imports",
                  "scheme_repair_diagnosis", "scheme_repair_events",
                  "exec_config_combo_refs", "account_combos", "exec_configs"):
            conn.exec_driver_sql(f"DROP TABLE IF EXISTS {t} CASCADE")
        # 0075 起 access_tokens.project_id FK 挂 projects —— 0039 时代
        # 无此 FK,CASCADE 摘除(令牌侧残留无 FK 的 project_id 列,该时代
        # 腿的种子与断言不触及)
        conn.exec_driver_sql("DROP TABLE projects CASCADE")


def test_0040_project_zone():
    """六步分别断言(s1-detail §二):① 两表 + 公共项目种子(created_by
    = __platform__,成员行恒空);② 加列;③ visibility='public' 迁入公共
    项目 —— 私有不动、集成实例行不迁、executions 不回填、无主公共报告
    定义照迁(0037 遗留);④ 平台模板标记仅限 removed_at IS NULL;
    ⑤ 软删挂靠模板连同实例删(订阅实例/软删的平台模板保留);⑥ visibility
    列仍在。downgrade 还原 schema 且公开行 visibility 未动。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.user import User
    from app.models.composer_scenario import ComposerScenario
    from app.models.suite import Suite
    from app.models.report_definition import ReportDefinitionRow
    from app.models.integration_task import IntegrationTask
    from app.models.execution import Execution

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            # 0071 拆表:两层实例列先于种子补回
            _add_legacy_integration_tier(eng)
            with eng.begin() as c:
                # 0052 CHECK(kind 形状)按当前模型建表即在 —— 模拟 0038 前
                # 存量库(含平台令牌行)先摘掉
                c.execute(text("ALTER TABLE access_tokens DROP CONSTRAINT"
                               " IF EXISTS ck_token_kind_shape"))
            with Session(eng) as s:
                plat = User(username="__platform__", display_name="",
                            password_hash="x", role="user", is_system=True)
                author = User(username="author", display_name="作者",
                              password_hash="x", role="user")
                other = User(username="other", display_name="路人",
                             password_hash="x", role="user")
                s.add_all([plat, author, other])
                s.flush()
                s.add_all([
                    ComposerScenario(scenario_id="sc-pub",
                                     owner_id=author.id, payload={}),
                    ComposerScenario(scenario_id="sc-priv",
                                     owner_id=author.id, payload={}),
                    Suite(name="套件-公开", owner_id=author.id),
                    Suite(name="套件-私有", owner_id=author.id),
                    # 0037 遗留:无主公共报告定义(编辑面冻结)
                    ReportDefinitionRow(name="rd-orphan", owner_id=None),
                    ReportDefinitionRow(name="rd-pub", owner_id=author.id),
                    ReportDefinitionRow(name="rd-priv", owner_id=author.id),
                ])
                tpl_pub = IntegrationTask(  # 个人公共模板(维护者=创建人)
                    name="个人公共", owner_id=author.id,
                    target_type="scenario", scenario_id="sc-pub",
                    target_system="fin", trigger_cron="*/5 * * * *",
                    result_policy="latest", card_template="status")
                tpl_priv = IntegrationTask(  # 个人私有模板 —— 留在私有区
                    name="个人私有", owner_id=author.id,
                    target_type="scenario", scenario_id="sc-priv",
                    target_system="fin", trigger_cron="*/5 * * * *",
                    result_policy="latest", card_template="status")
                tpl_platform = IntegrationTask(  # 平台模板(0038 归属形态)
                    name="平台模板", owner_id=plat.id,
                    target_type="scenario", scenario_id="sc-pub",
                    target_system="fin", trigger_cron="*/5 * * * *",
                    result_policy="latest", card_template="status")
                tpl_refugee = IntegrationTask(  # 删用户软删后挂靠的模板
                    name="挂靠", owner_id=plat.id,
                    target_type="scenario", scenario_id="sc-pub",
                    target_system="fin", trigger_cron="*/5 * * * *",
                    result_policy="latest", card_template="status",
                    removed_at=datetime.now(UTC))
                s.add_all([tpl_pub, tpl_priv, tpl_platform, tpl_refugee])
                s.flush()
                # 0071:实例行按两层形态裸 SQL 落(挂靠/公共/平台三条)
                for _t, _o, _n in (
                        (tpl_refugee.id, plat.id, "挂靠"),
                        (tpl_pub.id, author.id, "个人公共"),
                        (tpl_platform.id, plat.id, "平台模板")):
                    s.execute(text(
                        "INSERT INTO integration_tasks "
                        "(name, owner_id, template_id, holder_id, "
                        " target_type, trigger_cron, result_policy, "
                        " target_system, card_template, "
                        " output_mapping, state_mapping, state) "
                        "VALUES (:n, :o, :t, :h, 'scenario', "
                        "        '*/5 * * * *', 'latest', 'fin', "
                        "        'status', '{}'::jsonb, '{}'::jsonb, "
                        "        'idle')"
                    ).bindparams(n=_n, o=_o, t=_t, h=other.id))
                # 存量执行:project_id 不回填(可见性保持仅发起人)。
                # 0073:种子走当前模型(来源/问责快照必填);projectless
                # 场景执行是 0040 时代语义,先摘 ck_execution_project_
                # snapshot 时代松绑(临时 schema 随测试销毁)
                s.execute(text(
                    "ALTER TABLE executions DROP CONSTRAINT IF EXISTS "
                    "ck_execution_project_snapshot"))
                s.add(Execution(scenario_id="sc-pub", source_id="sc-pub",
                                source_type="scenario",
                                principal_id_snapshot=author.id,
                                owner_id=author.id))
                s.commit()
                plat_id, author_id = plat.id, author.id
            _to_0039_shape(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "UPDATE composer_scenarios SET visibility='public' "
                    "WHERE scenario_id='sc-pub'")
                conn.exec_driver_sql(
                    "UPDATE integration_tasks SET visibility='public' "
                    "WHERE template_id IS NULL AND removed_at IS NULL "
                    "AND name IN ('个人公共', '平台模板')")
                conn.exec_driver_sql(
                    "UPDATE suites SET visibility='public' "
                    "WHERE name = '套件-公开'")
                conn.exec_driver_sql(
                    "UPDATE report_definitions SET visibility='public' "
                    "WHERE name IN ('rd-pub', 'rd-orphan')")

            command.stamp(_cfg(sync_url), "0039_drop_identity_mode")
            command.upgrade(_cfg(sync_url), "0040_project_zone")

            def _cols(c, table: str) -> set[str]:
                return {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    f"WHERE table_name = '{table}' "
                    "AND table_schema = current_schema()"))}

            with eng.connect() as c:
                # ① 公共项目恰一行:名称「公共」、created_by=__platform__;
                #    成员行恒空(公共项目不落成员行)
                pid = c.execute(text(
                    "SELECT id FROM projects WHERE kind = 'public'"
                )).scalar()
                assert pid is not None
                assert c.execute(text(
                    "SELECT count(*), min(name), min(created_by) "
                    "FROM projects")).one() == (1, "公共", plat_id)
                assert c.execute(text(
                    "SELECT count(*) FROM project_members")).scalar() == 0
                # ② 加列(对象表 + 执行快照)
                for t in ("composer_scenarios", "suites", "integration_tasks",
                          "report_definitions"):
                    assert "project_id" in _cols(c, t), t
                # 0073:执行侧改读快照列(fresh 腿 0040 对 executions 守卫
                # 空转,列自模型带来)
                assert "project_id_snapshot" in _cols(c, "executions")
                assert "is_platform_template" in _cols(c, "integration_tasks")
                # ③ 公开内容迁入公共项目;私有不动;无主公共定义照迁
                assert c.execute(text(
                    "SELECT project_id FROM composer_scenarios "
                    "WHERE scenario_id = 'sc-pub'")).scalar() == pid
                assert c.execute(text(
                    "SELECT project_id FROM composer_scenarios "
                    "WHERE scenario_id = 'sc-priv'")).scalar() is None
                assert c.execute(text(
                    "SELECT project_id FROM suites "
                    "WHERE name = '套件-公开'")).scalar() == pid
                assert c.execute(text(
                    "SELECT project_id FROM suites "
                    "WHERE name = '套件-私有'")).scalar() is None
                for rd, want in (("rd-pub", pid), ("rd-orphan", pid),
                                 ("rd-priv", None)):
                    assert c.execute(text(
                        "SELECT project_id FROM report_definitions "
                        f"WHERE name = '{rd}'")).scalar() == want, rd
                # 集成:模板行迁入、实例行不迁(实例归持有人)
                for name, want in (("个人公共", pid), ("个人私有", None),
                                   ("平台模板", pid)):
                    assert c.execute(text(
                        "SELECT project_id FROM integration_tasks "
                        f"WHERE name = '{name}' "
                        "AND template_id IS NULL")).scalar() == want, name
                assert c.execute(text(
                    "SELECT count(*) FROM integration_tasks "
                    "WHERE template_id IS NOT NULL "
                    "AND project_id IS NOT NULL")).scalar() == 0
                # executions 不回填(0073:改读快照列,0040 不触碰它)
                assert c.execute(text(
                    "SELECT count(*) FROM executions "
                    "WHERE project_id_snapshot IS NOT NULL")).scalar() == 0
                # ④ 平台模板标记:仅 live 平台属主行;个人公共模板不标
                assert c.execute(text(
                    "SELECT is_platform_template FROM integration_tasks "
                    "WHERE name = '平台模板' "
                    "AND template_id IS NULL")).scalar() is True
                assert c.execute(text(
                    "SELECT is_platform_template FROM integration_tasks "
                    "WHERE name = '个人公共' "
                    "AND template_id IS NULL")).scalar() is False
                # ⑤ 挂靠模板连同其实例删除;订阅实例保留
                assert c.execute(text(
                    "SELECT count(*) FROM integration_tasks "
                    "WHERE name = '挂靠'")).scalar() == 0
                inst = c.execute(text(
                    "SELECT name, count(*) FROM integration_tasks "
                    "WHERE template_id IS NOT NULL "
                    "GROUP BY name ORDER BY name")).all()
                assert inst == [("个人公共", 1), ("平台模板", 1)], inst
                # ⑥ visibility 影子未删
                assert "visibility" in _cols(c, "composer_scenarios")
                # 公共项目恰一行:部分唯一索引拦第二个 public
                # (独立连接,失败即回滚 —— 0038 约束检查同款)
                import sqlalchemy as sa_exc
                with pytest.raises(sa_exc.exc.IntegrityError):
                    with eng.connect() as c2:
                        with c2.begin():
                            c2.execute(text(
                                "INSERT INTO projects (name, kind, "
                                "created_at) VALUES ("
                                "'又一个公共', 'public', now())"))

            command.downgrade(_cfg(sync_url), "0039_drop_identity_mode")
            with eng.connect() as c:
                # schema 还原;公开行 visibility 未动(读法回到 0039 代码)
                for t in ("composer_scenarios", "suites", "integration_tasks",
                          "report_definitions", "executions"):
                    assert "project_id" not in _cols(c, t), t
                assert "is_platform_template" not in _cols(
                    c, "integration_tasks")
                assert "projects" not in {
                    r[0] for r in c.execute(text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = current_schema()"))}
                assert c.execute(text(
                    "SELECT visibility FROM composer_scenarios "
                    "WHERE scenario_id = 'sc-pub'")).scalar() == "public"
                assert c.execute(text(
                    "SELECT count(*) FROM report_definitions "
                    "WHERE name = 'rd-orphan'")).scalar() == 1
        finally:
            eng.dispose()


# ── 0041_public_shadow_backfill(authz M2a S1.1)────────────────────
def test_0041_public_shadow_backfill():
    """0040→S1.1 发版窗口期里「发布」只翻 visibility 的漏网行,由 0041
    回填进公共项目(幂等;对象四表 + 集成模板行;私有行不动)。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.composer_scenario import ComposerScenario
    from app.models.integration_task import IntegrationTask
    from app.models.user import User

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            # 真实时序:create_all(0040+ 形态)→ 撤列回 0039 → stamp →
            # upgrade 0040(种子 + 空表迁移)→ **再造窗口期漏网行** →
            # upgrade head(0041 回填)
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _to_0039_shape(eng)
            command.stamp(_cfg(sync_url), "0039_drop_identity_mode")
            command.upgrade(_cfg(sync_url), "0040_project_zone")
            with Session(eng) as s:
                author = User(username="author", display_name="",
                              password_hash="x", role="user")
                s.add(author)
                s.flush()
                # 窗口期发布形态:visibility=public ∧ project_id NULL
                # (0040 已跑完,不会被步③迁走)
                s.add_all([
                    ComposerScenario(scenario_id="sc-win", owner_id=author.id, payload={}),
                    ComposerScenario(scenario_id="sc-keep", owner_id=author.id,
                                     payload={}),
                    IntegrationTask(name="tpl-win", owner_id=author.id,
                                    target_type="scenario",
                                    scenario_id="sc-win",
                                    target_system="fin",
                                    trigger_cron="*/5 * * * *",
                                    result_policy="latest",
                                    card_template="status"),
                ])
                s.commit()
            # S1.9:ORM 构造不再传 visibility → SQL 设窗口期公共形态
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "UPDATE composer_scenarios SET visibility='public' "
                    "WHERE scenario_id='sc-win'")
                conn.exec_driver_sql(
                    "UPDATE integration_tasks SET visibility='public' "
                    "WHERE template_id IS NULL AND name='tpl-win'")
            with eng.connect() as c:
                # 回填前:漏网行 project_id 为空
                assert c.execute(text(
                    "SELECT count(*) FROM composer_scenarios "
                    "WHERE visibility='public' "
                    "AND project_id IS NULL")).scalar() == 1
            command.upgrade(_cfg(sync_url), "0056_client_ref_unique")
            assert _revision(sync_url) == "0056_client_ref_unique"

            with eng.connect() as c:
                pid = c.execute(text(
                    "SELECT id FROM projects WHERE kind='public'")).scalar()
                assert pid is not None
                assert c.execute(text(
                    "SELECT project_id FROM composer_scenarios "
                    "WHERE scenario_id='sc-win'")).scalar() == pid
                assert c.execute(text(
                    "SELECT project_id FROM composer_scenarios "
                    "WHERE scenario_id='sc-keep'")).scalar() is None
                assert c.execute(text(
                    "SELECT project_id FROM integration_tasks "
                    "WHERE name='tpl-win' "
                    "AND template_id IS NULL")).scalar() == pid
            # 幂等:重复跑 0041 不重复改(种子仍恰一行);0043 列已删
            # → 先补列再设值(重复跑 0041 的 UPDATE 需要它)
            _add_legacy_visibility(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "UPDATE composer_scenarios SET visibility='public' "
                    "WHERE scenario_id='sc-win'")
                conn.exec_driver_sql(
                    "UPDATE integration_tasks SET visibility='public' "
                    "WHERE template_id IS NULL AND name='tpl-win'")

            command.stamp(_cfg(sync_url), "0040_project_zone")
            command.upgrade(_cfg(sync_url), "0056_client_ref_unique")
            with eng.connect() as c:
                assert c.execute(text(
                    "SELECT count(*) FROM projects "
                    "WHERE kind='public'")).scalar() == 1
        finally:
            eng.dispose()


# ── 0042_suite_member_zone(authz M2a S1.5)─────────────────────────
def _to_0041_shape(eng) -> None:
    """create_all 是当前模型(无 owner_id / 简化 FK / 无触发器);补回
    0041 形态:owner_id 列 + 组合外键 + 目标唯一索引,删简化 FK。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE suite_members ADD COLUMN owner_id INTEGER")
        conn.exec_driver_sql(
            "UPDATE suite_members sm SET owner_id = cs.owner_id "
            "FROM composer_scenarios cs "
            "WHERE cs.scenario_id = sm.scenario_id")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members "
            "ALTER COLUMN owner_id SET NOT NULL")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members DROP CONSTRAINT "
            "IF EXISTS fk_suite_members_suite_id")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members DROP CONSTRAINT "
            "IF EXISTS fk_suite_members_scenario_id")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_suites_id_owner "
            "ON suites (id, owner_id)")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_composer_sid_owner "
            "ON composer_scenarios (scenario_id, owner_id)")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members ADD CONSTRAINT fk_suite_members_suite "
            "FOREIGN KEY (suite_id, owner_id) "
            "REFERENCES suites (id, owner_id) ON DELETE CASCADE")
        conn.exec_driver_sql(
            "ALTER TABLE suite_members ADD CONSTRAINT "
            "fk_suite_members_scenario "
            "FOREIGN KEY (scenario_id, owner_id) "
            "REFERENCES composer_scenarios (scenario_id, owner_id) "
            "ON DELETE CASCADE")


def test_0042_suite_member_zone():
    """① 拆旧(列/组合 FK/uq 索引)② 简化 FK ③ 同区触发器;存量成员
    行不变;直插违例被触发器拒;downgrade 还原组合外键形态。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.composer_scenario import ComposerScenario
    from app.models.suite import Suite, SuiteMember
    from app.models.user import User

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            with Session(eng) as s:
                alice = User(username="alice", display_name="",
                             password_hash="x", role="user")
                bob = User(username="bob", display_name="",
                           password_hash="x", role="user")
                s.add_all([alice, bob])
                s.flush()
                s.add_all([
                    ComposerScenario(scenario_id="sc-a", owner_id=alice.id,
                                     payload={}),
                    ComposerScenario(scenario_id="sc-b", owner_id=bob.id,
                                     payload={}),
                    Suite(name="s", owner_id=alice.id),
                ])
                s.commit()
            _to_0041_shape(eng)
            with eng.begin() as conn:
                conn.exec_driver_sql(
                    "INSERT INTO suite_members "
                    "(suite_id, scenario_id, owner_id, role, sort, added_at) "
                    "SELECT s.id, 'sc-a', cs.owner_id, 'main', 0, now() "
                    "FROM suites s, composer_scenarios cs "
                    "WHERE cs.scenario_id = 'sc-a'")
            command.stamp(_cfg(sync_url), "0041_public_shadow_backfill")
            command.upgrade(_cfg(sync_url), "0056_client_ref_unique")
            assert _revision(sync_url) == "0056_client_ref_unique"

            with eng.connect() as c:
                cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'suite_members' "
                    "AND table_schema = current_schema()"))}
                assert "owner_id" not in cols
                fks = {r[0] for r in c.execute(text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'suite_members'::regclass "
                    "AND contype = 'f'"))}
                assert "fk_suite_members_suite" not in fks
                assert "fk_suite_members_scenario" not in fks
                assert {"fk_suite_members_suite_id",
                        "fk_suite_members_scenario_id"} <= fks
                # 触发器在;存量成员行不变(同属主对 → 同区合法)
                # pg_trigger 不按 schema 过滤 —— 同库其它 schema 的同名
                # 触发器会被数进来(调试/残留 schema),join 到当前 schema
                assert c.execute(text(
                    "SELECT count(*) FROM pg_trigger t "
                    "JOIN pg_class cl ON cl.oid = t.tgrelid "
                    "JOIN pg_namespace n ON n.oid = cl.relnamespace "
                    "WHERE t.tgname = 'trg_suite_member_same_zone' "
                    "AND n.nspname = current_schema()")).scalar() == 1
                assert c.execute(text(
                    "SELECT suite_id, scenario_id, sort FROM suite_members "
                    "ORDER BY sort")).all() == [(1, "sc-a", 0)]
                # 直插违例(私有套件 + 他人场景)被触发器拒
                import pytest as _pytest
                import sqlalchemy as _sa
                with _pytest.raises(Exception):
                    with c.begin():
                        c.execute(text(
                            "INSERT INTO suite_members "
                            "(suite_id, scenario_id, role, sort, added_at) "
                            "VALUES (1, 'sc-b', 'main', 1, now())"))

            command.downgrade(_cfg(sync_url), "0041_public_shadow_backfill")
            with eng.connect() as c:
                cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'suite_members' "
                    "AND table_schema = current_schema()"))}
                assert "owner_id" in cols
                # owner_id 按场景属主回填
                assert c.execute(text(
                    "SELECT sm.owner_id FROM suite_members sm "
                    "JOIN composer_scenarios cs "
                    "ON cs.scenario_id = sm.scenario_id "
                    "WHERE sm.scenario_id = 'sc-a'")).scalar() == (
                    c.execute(text(
                        "SELECT owner_id FROM composer_scenarios "
                        "WHERE scenario_id = 'sc-a'")).scalar())
        finally:
            eng.dispose()


# ── 0044_deployments_env_chain(authz M2a S2.0)──────────────────────
def _to_0043_shape(eng) -> None:
    """create_all 是当前模型(deployments 表 / is_default / 项目默认环境 /
    无 visibility);撤回到 0043 形态。"""
    _add_legacy_alias_columns(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql("DROP TABLE deployments")
        conn.exec_driver_sql("DROP INDEX IF EXISTS uq_environments_default")
        conn.exec_driver_sql("ALTER TABLE environments DROP COLUMN is_default")
        conn.exec_driver_sql(
            "ALTER TABLE projects DROP COLUMN default_environment_id")
        conn.exec_driver_sql(
            "ALTER TABLE environments ADD COLUMN visibility "
            "VARCHAR(16) DEFAULT 'private'")


_DEPLOY_FORMS = [
    # 恰 1 个环境:置默认;挂环境的别名按 (基础服务, 环境) 落行;没挂
    # 环境的别名落默认环境,与挂环境的同键同址 → 聚合成一行;无地址的
    # 别名不落;同键地址不一致(hr)→ 不落行(冲突留 Admin 裁定)
    pytest.param(
        ["dev"],
        [("a1", "fin", "dev", "http://fin-dev"),
         ("a4", "fin", None, "http://fin-dev"),
         ("a2", "crm", None, "http://crm"),
         ("a3", "pay", "dev", None),
         ("h1", "hr", "dev", "http://hr-1"),
         ("h2", "hr", None, "http://hr-2")],
        "dev",
        {("fin", "dev"): "http://fin-dev", ("crm", "dev"): "http://crm"},
        id="single_env"),
    # 多环境无默认:同键冲突(fin@dev)不落行;没挂环境的别名跳过
    #(运行时各别名回退自带地址,S2.1)
    pytest.param(
        ["dev", "sit"],
        [("b2", "fin", "dev", "http://fin-dev-b2"),
         ("b1", "fin", "dev", "http://fin-dev-b1"),
         ("c1", "fin", "sit", "http://fin-sit"),
         ("d1", "crm", None, "http://crm")],
        None,
        {("fin", "sit"): "http://fin-sit"},
        id="multi_env_no_default"),
    # 无环境:无默认、无部署行(别名地址全靠运行时回退)
    pytest.param(
        [],
        [("e1", "fin", None, "http://fin")],
        None,
        {},
        id="no_env"),
]


@pytest.mark.parametrize("envs,aliases,want_default,want_deploy",
                         _DEPLOY_FORMS)
def test_0044_deployments_env_chain(envs, aliases, want_default,
                                    want_deploy):
    """① 建表/加列/删 visibility ② 单环境置默认 ③ 别名地址聚合回填
    部署行(一致落一行、冲突不落、无环境落默认、无默认跳过)
    ④ downgrade 往返。"""
    from alembic import command
    from sqlalchemy import create_engine, text

    import app.models  # noqa: F401
    from app.core.db import Base

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _to_0043_shape(eng)
            with eng.begin() as conn:
                for name in envs:
                    conn.execute(text(
                        "INSERT INTO environments (name, description, "
                        "lines, created_at, updated_at) "
                        "VALUES (:n, '', '{}', now(), now())"), {"n": name})
                for alias, base, env, url in aliases:
                    conn.execute(text(
                        "INSERT INTO service_aliases (alias_name, "
                        "base_service, base_url, environment_id, kind, "
                        "created_at, updated_at) VALUES (:a, :b, :u, "
                        "(SELECT id FROM environments WHERE name = :e), "
                        "'plate', now(), now())"),
                        {"a": alias, "b": base, "u": url, "e": env})
            command.stamp(_cfg(sync_url), "0043_drop_visibility")
            command.upgrade(_cfg(sync_url), "0044_deployments_env_chain")

            with eng.connect() as c:
                env_cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'environments' "
                    "AND table_schema = current_schema()"))}
                assert "visibility" not in env_cols
                assert "is_default" in env_cols
                defaults = [r[0] for r in c.execute(text(
                    "SELECT name FROM environments WHERE is_default"))]
                assert defaults == ([want_default] if want_default else [])
                got = {(r[0], r[1]): r[2] for r in c.execute(text(
                    "SELECT d.base_service, e.name, d.base_url "
                    "FROM deployments d "
                    "JOIN environments e ON e.id = d.env_id"))}
                assert got == want_deploy
                assert c.execute(text(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_name = 'projects' "
                    "AND column_name = 'default_environment_id' "
                    "AND table_schema = current_schema()")).scalar() == 1
            # 默认环境至多一行(部分唯一索引)
            if len(envs) >= 2:
                import pytest as _pytest
                with _pytest.raises(Exception):
                    with eng.begin() as conn:
                        conn.exec_driver_sql(
                            "UPDATE environments SET is_default = true")

            command.downgrade(_cfg(sync_url), "0043_drop_visibility")
            with eng.connect() as c:
                tables = {r[0] for r in c.execute(text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema()"))}
                assert "deployments" not in tables
                env_cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'environments' "
                    "AND table_schema = current_schema()"))}
                assert "visibility" in env_cols
                assert "is_default" not in env_cols
                # 别名地址原样(回填只读别名表)
                assert c.execute(text(
                    "SELECT count(*) FROM service_aliases "
                    "WHERE base_url IS NOT NULL")).scalar() == sum(
                        1 for a in aliases if a[3])
        finally:
            eng.dispose()


# ── 0045_auth_slot_bindings(authz M2a S3.0)──────────────────────────
def _to_0044_shape(eng) -> None:
    """create_all 是当前模型(槽位列与四元组键已存在);撤回到 0044
    形态:删 auth_sessions 五列 + 换回旧唯一键;删别名 slot 列。"""
    _add_legacy_alias_columns(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql("DROP INDEX IF EXISTS uq_auth_slot_default")
        conn.exec_driver_sql(
            "ALTER TABLE auth_sessions DROP CONSTRAINT IF EXISTS "
            "uq_auth_owner_system_env_slot")
        for col in ("is_default", "account_fields", "slot", "env_id",
                    "system"):
            conn.exec_driver_sql(
                f"ALTER TABLE auth_sessions DROP COLUMN {col}")
        conn.exec_driver_sql(
            "ALTER TABLE auth_sessions ADD CONSTRAINT "
            "uq_auth_owner_alias UNIQUE (owner_id, alias)")
        conn.exec_driver_sql(
            "ALTER TABLE service_aliases DROP COLUMN slot")


_SLOT_FORMS = [
    # 可推断:唯一引用别名 → system = base_service;无引用 → 未归类
    pytest.param(
        [("cred-a", "svc-a", "cred-a"),          # 引用 cred-a → svc-a
         ("cred-x", None, None)],                # 无引用 → ''
        {"cred-a": "svc-a", "cred-x": ""},
        id="inferable"),
    # 引用冲突:两个别名不同 base_service 引用同名凭证 → 未归类
    pytest.param(
        [("c1", "svc-a", "dup"), ("c2", "svc-b", "dup"),
         ("solo", "svc-a", "solo")],
        {"dup": "", "solo": "svc-a"},
        id="conflict_unassigned"),
]


@pytest.mark.parametrize("aliases,want_systems", _SLOT_FORMS)
def test_0045_auth_slot_bindings(aliases, want_systems):
    """① 五列 + 四元组键(NULLS NOT DISTINCT)+ 默认槽部分唯一索引
    ② slot=alias、system 推断、is_default=true ③ 别名 slot=credential_
    alias ④ 令牌范围行存活(id 稳定,F7)⑤ downgrade 往返。"""
    from alembic import command
    from sqlalchemy import create_engine, text

    import app.models  # noqa: F401
    from app.core.db import Base

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _to_0044_shape(eng)
            with eng.begin() as conn:
                # 两个 owner(u1/u2)各有 want_systems 里的凭证
                uids = {}
                for i, u in enumerate(("u1", "u2")):
                    conn.execute(text(
                        "INSERT INTO users (username, display_name, "
                        "password_hash, role, is_active, is_system, created_at, "
                        "updated_at) VALUES (:u, :u, 'x', 'user', true, "
                        "false, now(), now())"), {"u": u})
                    uids[u] = i + 1
                for alias in want_systems:
                    conn.execute(text(
                        "INSERT INTO auth_sessions "
                        "(owner_id, alias, url, username_enc, password_enc, "
                        " token_type, expires_in, created_at, updated_at) "
                        "VALUES (:o, :a, 'http://x', 'enc', 'enc', "
                        "'Bearer', 7200, now(), now())"),
                        {"o": uids["u1"], "a": alias})
                for alias_name, base, cred in aliases:
                    conn.execute(text(
                        "INSERT INTO service_aliases "
                        "(alias_name, base_service, credential_alias, kind, "
                        " created_at, updated_at) "
                        "VALUES (:a, :b, :c, 'plate', now(), now())"),
                        {"a": alias_name, "b": base or "svc-any",
                         "c": cred})
                # 令牌 + 范围行(auth_id → 某 auth_session id)
                conn.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, "
                    "name, token_hash, token_hint, expires_at, created_at) "
                    "VALUES (:u, 'personal', 'tk', 'h1', 'h…', "
                    "now() + interval '7 days', now())"),
                    {"u": uids["u1"]})
                conn.execute(text(
                    "INSERT INTO access_token_scopes "
                    "(token_id, auth_id) "
                    "SELECT t.id, a.id FROM access_tokens t, auth_sessions a "
                    "WHERE a.alias = :alias"),
                    {"alias": next(iter(want_systems))})

            command.stamp(_cfg(sync_url), "0044_deployments_env_chain")
            command.upgrade(_cfg(sync_url), "0045_auth_slot_bindings")

            with eng.connect() as c:
                rows = {r[0]: r for r in c.execute(text(
                    "SELECT alias, system, env_id, slot, is_default "
                    "FROM auth_sessions ORDER BY id"))}
                for alias, want_sys in want_systems.items():
                    _, sys_, env, slot, dflt = rows[alias]
                    assert (sys_, env, slot, dflt) == (
                        want_sys, None, alias, True)
                # 四元组键:同 owner 同键重复被拒(NULL env 参与判重)
                import pytest as _pytest
                with _pytest.raises(Exception):
                    with c.begin():
                        c.execute(text(
                            "INSERT INTO auth_sessions "
                            "(owner_id, alias, url, username_enc, "
                            "password_enc, system, env_id, slot, "
                            "is_default, created_at, updated_at) "
                            "SELECT owner_id, alias, url, username_enc, "
                            "password_enc, system, env_id, slot, false, "
                            "now(), now() FROM auth_sessions LIMIT 1"))
                # 默认槽唯一:同 owner 同 slot 二次置默认被拒
                with _pytest.raises(Exception):
                    with c.begin():
                        c.execute(text(
                            "INSERT INTO auth_sessions "
                            "(owner_id, alias, url, username_enc, "
                            "password_enc, system, slot, is_default, "
                            "created_at, updated_at) VALUES "
                            "(1, 'other', 'http://x', 'e', 'e', '', "
                            "'dup', true, now(), now())"))
                # 别名 slot 回填
                got = {r[0]: r[1] for r in c.execute(text(
                    "SELECT alias_name, slot FROM service_aliases"))}
                assert got == {a: (cred if cred else None)
                               for a, _, cred in aliases}
                # 令牌范围行存活(id 未变,F7)
                assert c.execute(text(
                    "SELECT count(*) FROM access_token_scopes "
                    "WHERE auth_id IS NOT NULL")).scalar() == 1

            command.downgrade(_cfg(sync_url), "0044_deployments_env_chain")
            with eng.connect() as c:
                cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'auth_sessions' "
                    "AND table_schema = current_schema()"))}
                assert not ({"system", "env_id", "slot", "account_fields",
                             "is_default"} & cols)
                assert c.execute(text(
                    "SELECT count(*) FROM access_token_scopes "
                    "WHERE auth_id IS NOT NULL")).scalar() == 1
                assert c.execute(text(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_name = 'service_aliases' "
                    "AND column_name = 'slot' "
                    "AND table_schema = current_schema()")).scalar() == 0
        finally:
            eng.dispose()


# ── 0046_carry_scope(authz M2a S4.0)──────────────────────────────────
def _to_0045_shape(eng) -> None:
    """create_all 是当前模型(scope 列与四元组键已存在);撤回到 0045
    形态:删两表 scope/scope_id 列,还原旧二元/一元唯一键。"""
    _add_legacy_alias_columns(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE carry_service_bindings DROP CONSTRAINT IF EXISTS "
            "uq_carry_svc_path")
        conn.exec_driver_sql(
            "ALTER TABLE carry_service_bindings ADD CONSTRAINT "
            "uq_carry_svc_path UNIQUE (service_name, field_path)")
        conn.exec_driver_sql(
            "ALTER TABLE carry_global_defaults DROP CONSTRAINT IF EXISTS "
            "uq_carry_default_path")
        conn.exec_driver_sql(
            "ALTER TABLE carry_global_defaults ADD CONSTRAINT "
            "uq_carry_default_path UNIQUE (field_path)")
        for t in ("carry_service_bindings", "carry_global_defaults"):
            conn.exec_driver_sql(
                f"ALTER TABLE {t} DROP COLUMN IF EXISTS scope_id")
            conn.exec_driver_sql(
                f"ALTER TABLE {t} DROP COLUMN IF EXISTS scope")


def test_0046_carry_scope():
    """① 两表加 scope/scope_id + 换键 ② 存量 → 公共项目层;个人别名键
    下的行 → 属主个人层 ③ 新键冲突被拒 ④ downgrade 公共层优先去重。"""
    from alembic import command
    from sqlalchemy import create_engine, text

    import app.models  # noqa: F401
    from app.core.db import Base

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _to_0045_shape(eng)
            with eng.begin() as conn:
                # 公共项目 id=1(conftest 同款种子口径:手工插)
                conn.execute(text(
                    "INSERT INTO projects (name, kind, description, "
                    "created_at) VALUES ('__public__', 'public', '', "
                    "now())"))
                for u in ("u1", "u2"):
                    conn.execute(text(
                        "INSERT INTO users (username, display_name, "
                        "password_hash, role, is_active, is_system, "
                        "created_at, updated_at) VALUES (:u, :u, 'x', "
                        "'user', true, false, now(), now())"), {"u": u})
                # 别名:fin(共享)、qa-alias(个人 = u2)
                conn.execute(text(
                    "INSERT INTO service_aliases (alias_name, "
                    "base_service, owner_user_id, kind, created_at, "
                    "updated_at) VALUES ('fin', 'fin', NULL, 'plate', "
                    "now(), now())"))
                conn.execute(text(
                    "INSERT INTO service_aliases (alias_name, "
                    "base_service, owner_user_id, kind, created_at, "
                    "updated_at) VALUES ('qa-alias', 'fin', 2, 'plate', "
                    "now(), now())"))
                # carry 行:共享键 / 个人别名键 / 全局默认
                for svc, path in (("fin", "$.a"), ("qa-alias", "$.b"),
                                  ("fin", "$.c")):
                    conn.execute(text(
                        "INSERT INTO carry_service_bindings (service_name, "
                        "field_path, value, updated_by_name, updated_at) "
                        "VALUES (:s, :p, '\"v\"', 'seed', now())"),
                        {"s": svc, "p": path})
                conn.execute(text(
                    "INSERT INTO carry_global_defaults (field_path, value, "
                    "updated_by_name, updated_at) "
                    "VALUES ('$.d', '\"v\"', 'seed', now())"))

            command.stamp(_cfg(sync_url), "0045_auth_slot_bindings")
            command.upgrade(_cfg(sync_url), "0046_carry_scope")

            with eng.connect() as c:
                got = {tuple(r) for r in c.execute(text(
                    "SELECT scope, scope_id, service_name, field_path "
                    "FROM carry_service_bindings"))}
                assert got == {
                    ("project", 1, "fin", "$.a"),
                    ("project", 1, "fin", "$.c"),
                    # 个人别名键 → 属主(u2)个人层
                    ("user", 2, "qa-alias", "$.b"),
                }
                assert [tuple(r) for r in c.execute(text(
                    "SELECT scope, scope_id, field_path "
                    "FROM carry_global_defaults"))] == [("project", 1,
                                                         "$.d")]
                # 新键:同 scope 同键重复被拒;不同 scope 同键可并存
                import pytest as _pytest
                with _pytest.raises(Exception):
                    with eng.connect() as c2:
                        with c2.begin():
                            c2.execute(text(
                                "INSERT INTO carry_service_bindings "
                                "(scope, scope_id, service_name, "
                                "field_path, value, updated_by_name, "
                                "updated_at) VALUES ('project', 1, 'fin', "
                                "'$.a', '\"x\"', 't', now())"))
                with eng.connect() as c2:
                    with c2.begin():
                        c2.execute(text(
                            "INSERT INTO carry_service_bindings "
                            "(scope, scope_id, service_name, field_path, "
                            "value, updated_by_name, updated_at) VALUES "
                            "('user', 1, 'fin', '$.a', '\"mine\"', 't', "
                            "now())"))

            command.downgrade(_cfg(sync_url), "0045_auth_slot_bindings")
            with eng.connect() as c:
                cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'carry_service_bindings' "
                    "AND table_schema = current_schema()"))}
                assert not ({"scope", "scope_id"} & cols)
                # 公共层优先:个人层/他层同键行被丢弃
                assert [tuple(r) for r in c.execute(text(
                    "SELECT service_name, field_path FROM "
                    "carry_service_bindings ORDER BY 1, 2"))] == [
                    ("fin", "$.a"), ("fin", "$.c"), ("qa-alias", "$.b")]
        finally:
            eng.dispose()


# ── 0047_alias_slimming(authz M2a S6)──────────────────────────────────
def test_0047_alias_slimming():
    """① slot 兜底回填 ② 无默认环境 + 无环境别名地址 → 建默认环境
    ③ 地址回落部署表(无环境:别名胜;挂环境:部署表已有不覆盖;冲突不落)
    ④ 方案 payload 剥 url/authAlias ⑤ 审计报告 + 属主/Admin 通知
    ⑥ 删四列 ⑦ downgrade 回加列(credential_alias = slot,base_url 取默认
    环境部署地址)。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.models.composer_run_scheme import ComposerRunScheme
    from app.models.composer_scenario import ComposerScenario
    from app.models.user import User

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            Base.metadata.create_all(eng)
            _create_retired_tables(eng)
            _relax_project_zone(eng)
            _add_legacy_alias_columns(eng)
            with Session(eng) as s:
                u1 = User(username="u1", display_name="u1",
                          password_hash="x", role="user")
                adm = User(username="adm", display_name="adm",
                           password_hash="x", role="admin")
                plat = User(username="__platform__", display_name="",
                            password_hash="x", role="admin", is_system=True)
                s.add_all([u1, adm, plat])
                s.flush()
                s.add(ComposerScenario(scenario_id="sc-a", owner_id=u1.id,
                                       payload={}))
                s.flush()
                s.add_all([
                    ComposerRunScheme(
                        scheme_id="rs-dirty", scenario_id="sc-a",
                        name="脏方案", payload={"serviceBindings": {
                            "fin": {"url": "http://x", "authAlias": "qa1"},
                            "crm": {"alias": "crm", "url": "http://y"},
                            "probe": {"url": "http://probe"}}}),
                    ComposerRunScheme(
                        scheme_id="rs-clean", scenario_id="sc-a",
                        name="干净", payload={"serviceBindings": {
                            "crm": {"alias": "crm"}}}),
                ])
                s.commit()
                u1_id, adm_id = u1.id, adm.id
            with eng.begin() as conn:
                # 两个环境、无默认 → 迁移建默认环境
                for name in ("dev", "sit"):
                    conn.execute(text(
                        "INSERT INTO environments (name, description, "
                        "lines, created_at, updated_at) "
                        "VALUES (:n, '', '{}', now(), now())"), {"n": name})
                dev = conn.execute(text(
                    "SELECT id FROM environments WHERE name='dev'")).scalar()
                conn.execute(text(
                    "INSERT INTO deployments (base_service, env_id, "
                    "base_url, created_at, updated_at) VALUES "
                    "('pay', :d, 'http://pay-dep', now(), now())"),
                    {"d": dev})
                for alias, base, env, url, cred, owner in (
                        ("fin-a", "fin", None, "http://fin", None, None),
                        ("fin-b", "fin", None, "http://fin", "qa1", None),
                        ("hr-1", "hr", None, "http://hr-1", None, None),
                        ("hr-2", "hr", None, "http://hr-2", None, None),
                        ("fin-dev", "fin", dev, "http://fin-dev", None, None),
                        ("pay-dev", "pay", dev, "http://pay-alias", None,
                         None),
                        ("mine", "fin", None, None, None, u1_id)):
                    conn.execute(text(
                        "INSERT INTO service_aliases (alias_name, "
                        "base_service, base_url, environment_id, "
                        "credential_alias, owner_user_id, kind, "
                        "created_at, updated_at) VALUES (:a, :b, :u, :e, "
                        ":c, :o, 'plate', now(), now())"),
                        {"a": alias, "b": base, "u": url, "e": env,
                         "c": cred, "o": owner})

            command.stamp(_cfg(sync_url), "0046_carry_scope")
            command.upgrade(_cfg(sync_url), "0047_alias_slimming")

            with eng.connect() as c:
                cols = {r[0] for r in c.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'service_aliases' "
                    "AND table_schema = current_schema()"))}
                assert not ({"base_url", "environment_id", "owner_user_id",
                             "credential_alias"} & cols)
                # ① slot 兜底
                assert c.execute(text(
                    "SELECT slot FROM service_aliases "
                    "WHERE alias_name='fin-b'")).scalar() == "qa1"
                # ② 默认环境新建
                default = c.execute(text(
                    "SELECT name FROM environments WHERE is_default")).all()
                assert [r[0] for r in default] == ["默认环境"]
                # ③ 部署表
                got = {(r[0], r[1]): r[2] for r in c.execute(text(
                    "SELECT d.base_service, e.name, d.base_url "
                    "FROM deployments d JOIN environments e "
                    "ON e.id = d.env_id"))}
                assert got == {
                    ("fin", "默认环境"): "http://fin",
                    ("fin", "dev"): "http://fin-dev",
                    ("pay", "dev"): "http://pay-dep",   # 部署表已有不覆盖
                    # ④b 方案绑定 url 补缺落默认环境(fin 已有行 → 不落)
                    ("crm", "默认环境"): "http://y",
                    ("probe", "默认环境"): "http://probe",
                }                                       # hr 冲突不落
                # ④ 方案清洗
                pl = {r[0]: r[1] for r in c.execute(text(
                    "SELECT scheme_id, payload FROM composer_run_schemes"))}
                assert pl["rs-dirty"]["serviceBindings"] == {
                    "crm": {"alias": "crm"}}
                assert pl["rs-clean"]["serviceBindings"] == {
                    "crm": {"alias": "crm"}}
                # ⑤ 报告 + 通知
                detail = c.execute(text(
                    "SELECT detail FROM audit_logs "
                    "WHERE action = 'migration.alias_slimming'")).scalar()
                assert [g["baseService"] for g in detail["conflicts"]] == [
                    "hr"]
                assert {x["alias"] for x in detail["superseded"]} >= {
                    "pay-dev", "hr-1", "hr-2"}
                assert {x["alias"] for x in detail["envSelectors"]} == {
                    "fin-dev", "pay-dev"}
                assert {x["baseService"] for x in
                        detail["schemeUrlsLanded"]} == {"crm", "probe"}
                assert [x["baseService"] for x in
                        detail["schemeUrlsSkipped"]] == ["fin"]
                assert detail["personalAliasesShared"] == [
                    {"alias": "mine", "ownerId": u1_id}]
                assert [x["schemeId"] for x in detail["schemesCleansed"]] \
                    == ["rs-dirty"]
                notes = {(r[0], r[1]) for r in c.execute(text(
                    "SELECT user_id, link FROM notifications"))}
                assert (u1_id, "/auths") in notes          # 方案属主
                assert (adm_id, "/admin/deployments") in notes   # Admin+
                assert all(uid in (u1_id, adm_id) for uid, _ in notes)

            command.downgrade(_cfg(sync_url), "0046_carry_scope")
            with eng.connect() as c:
                rows = {r[0]: (r[1], r[2]) for r in c.execute(text(
                    "SELECT alias_name, credential_alias, base_url "
                    "FROM service_aliases"))}
                assert rows["fin-b"] == ("qa1", "http://fin")
                assert rows["pay-dev"][1] is None    # 非默认环境不回填
        finally:
            eng.dispose()


def test_0049_drop_share_refs():
    """S7.4:表非空拒绝(防漏跑转换命令);空表 drop;downgrade 还原
    schema(数据不随 downgrade 恢复 —— 一次性决策)。"""
    from alembic import command
    from sqlalchemy import create_engine, text

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            # 从基线建到 0048(share_refs 已在链上;先 baseline 造形)
            _upgrade_to(sync_url, "0048_project_promotions")
            with eng.begin() as c:
                uid = c.execute(text(
                    "SELECT id FROM users LIMIT 1")).scalar()
                if uid is None:      # 链上无人则造一个(grantee FK)
                    c.execute(text(
                        "INSERT INTO users (username, password_hash,"
                        " display_name, is_active) VALUES"
                        " ('s749', 'x', 'S749', true)"))
                    uid = c.execute(text(
                        "SELECT id FROM users LIMIT 1")).scalar()
                # CHECK 恰好一键:造最小场景行挂 scenario 引用
                # name 是生成列(payload->>meta.name),不显式给
                c.execute(text(
                    "INSERT INTO composer_scenarios (scenario_id,"
                    " owner_id, owner_name, payload)"
                    " VALUES ('sc-749', :u, 'S749',"
                    " '{\"meta\":{\"name\":\"S749\"}}'::jsonb)"),
                    {"u": uid})
                c.execute(text(
                    "INSERT INTO share_refs (grantee_user_id,"
                    " scenario_id, granted_by_name)"
                    " VALUES (:u, 'sc-749', 'x')"), {"u": uid})

            # 非空 → RuntimeError 拒绝迁移
            with __import__("pytest").raises(RuntimeError, match="retire_share_refs"):
                command.upgrade(_cfg(sync_url), "0049_drop_share_refs")

            # 清空后 → drop 成功
            with eng.begin() as c:
                c.execute(text("DELETE FROM share_refs"))
            command.upgrade(_cfg(sync_url), "0049_drop_share_refs")
            assert _revision(sync_url) == "0049_drop_share_refs"
            with eng.connect() as c:
                assert not c.execute(text(
                    "SELECT to_regclass('share_refs') IS NOT NULL")).scalar()

            # downgrade:schema 还原(0013 原始定义)
            command.downgrade(_cfg(sync_url), "0048_project_promotions")
            with eng.connect() as c:
                assert c.execute(text(
                    "SELECT to_regclass('share_refs') IS NOT NULL")).scalar()
        finally:
            eng.dispose()


def test_0050_carry_batch_scope():
    """S7.6:adaptation_batches 加 carry_scope/carry_scope_id(NULL = 公共层,
    无回填);fresh 链(baseline create_all 已含两列)空转;downgrade 删两列。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect, text

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            # 建到 0049;baseline 按当前模型建表 → 两列已在,手动摘列
            # 模拟 0049 时代的存量库(先 baseline 造形)
            _upgrade_to(sync_url, "0049_drop_share_refs")
            with eng.begin() as c:
                c.execute(text(
                    "ALTER TABLE adaptation_batches"
                    " DROP COLUMN carry_scope"))
                c.execute(text(
                    "ALTER TABLE adaptation_batches"
                    " DROP COLUMN carry_scope_id"))
            cols = {c["name"] for c in inspect(eng).get_columns(
                "adaptation_batches")}
            assert "carry_scope" not in cols

            command.upgrade(_cfg(sync_url), "0050_carry_batch_scope")
            assert _revision(sync_url) == "0050_carry_batch_scope"
            cols = {c["name"] for c in inspect(eng).get_columns(
                "adaptation_batches")}
            assert {"carry_scope", "carry_scope_id"} <= cols

            # downgrade:两列移除(分层批的层标记丢失,批次回落公共层解析)
            command.downgrade(_cfg(sync_url), "0049_drop_share_refs")
            cols = {c["name"] for c in inspect(eng).get_columns(
                "adaptation_batches")}
            assert "carry_scope" not in cols and "carry_scope_id" not in cols
        finally:
            eng.dispose()


def test_0051_project_credentials():
    """S8:auth_sessions 归属维度(owner 可空 + project_id + CHECK + 键并入)
    与 integration_tasks.credential_source;fresh 链空转;downgrade 删项目行
    后还原(令牌范围行存活 —— 个人行 id 不动)。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect, text

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            # 建到 0050;baseline 按当前模型建表 → 新列已在,手动摘列/
            # 还原旧键模拟 0050 时代的存量库(先 baseline 造形)
            _upgrade_to(sync_url, "0050_carry_batch_scope")
            with eng.begin() as c:
                c.execute(text(
                    "ALTER TABLE auth_sessions"
                    " DROP COLUMN project_id"))
                c.execute(text(
                    "ALTER TABLE integration_tasks"
                    " DROP COLUMN credential_source"))
                c.execute(text(
                    "ALTER TABLE auth_sessions DROP CONSTRAINT IF EXISTS"
                    " uq_auth_owner_system_env_slot"))
                c.execute(text(
                    "ALTER TABLE auth_sessions ADD CONSTRAINT"
                    " uq_auth_owner_system_env_slot"
                    " UNIQUE NULLS NOT DISTINCT"
                    " (owner_id, system, env_id, slot)"))
                c.execute(text(
                    "DROP INDEX IF EXISTS uq_auth_slot_default"))
                c.execute(text(
                    "CREATE UNIQUE INDEX uq_auth_slot_default"
                    " ON auth_sessions (owner_id, slot) WHERE is_default"))
            # 存量个人行 + 令牌范围行(范围存活证据)
            with eng.begin() as c:
                c.execute(text(
                    "INSERT INTO users (username, display_name, "
                    "password_hash, role, is_active, is_system, created_at, "
                    "updated_at) VALUES ('u51','u51','x','user',true,false,"
                    "now(),now())"))
                c.execute(text(
                    "INSERT INTO auth_sessions (owner_id, alias, url,"
                    " username_enc, password_enc, token_type, expires_in,"
                    " system, env_id, slot, is_default)"
                    " VALUES (1,'a1','http://u','x','y','Bearer',7200,'',"
                    "NULL,'a1',true)"))

            command.upgrade(_cfg(sync_url), "0051_project_credentials")
            assert _revision(sync_url) == "0051_project_credentials"
            cols = {c["name"] for c in inspect(eng).get_columns(
                "auth_sessions")}
            assert "project_id" in cols
            it_cols = {c["name"] for c in inspect(eng).get_columns(
                "integration_tasks")}
            assert "credential_source" in it_cols
            with eng.connect() as c:
                # 唯一键并入归属维度;插入项目行 OK,CHECK 拦双空行
                c.execute(text(
                    "INSERT INTO projects (name, kind, description) VALUES"
                    " ('p51','normal','')"))
                c.execute(text(
                    "INSERT INTO auth_sessions (owner_id, project_id,"
                    " alias, url, username_enc, password_enc, token_type,"
                    " expires_in, system, env_id, slot, is_default)"
                    " VALUES (NULL, 1,'a1','http://p','x','y','Bearer',"
                    "7200,'',NULL,'a1',true)"))
                c.commit()
                import pytest
                with pytest.raises(Exception):
                    c.execute(text(
                        "INSERT INTO auth_sessions (owner_id, project_id,"
                        " alias, url, username_enc, password_enc,"
                        " token_type, expires_in, system, env_id, slot,"
                        " is_default) VALUES (NULL, NULL,'bad','','x','y',"
                        "'Bearer',0,'',NULL,'bad',false)"))
                    c.commit()

            # downgrade:项目行先删,键还原;个人行仍在
            command.downgrade(_cfg(sync_url), "0050_carry_batch_scope")
            with eng.connect() as c:
                n = c.execute(text(
                    "SELECT count(*) FROM auth_sessions")).scalar_one()
                assert n == 1
                cks = {x["name"] for x in inspect(eng).get_check_constraints(
                    "auth_sessions")}
                assert "ck_auth_owner_xor_project" not in cks
        finally:
            eng.dispose()


def test_0052_project_tokens():
    """M2b Q2:access_tokens 项目 / 负责人维度 + CHECK;fresh 链空转;
    downgrade 删项目令牌后还原 user_id NOT NULL(个人令牌行不动)。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect, text

    with temp_schema() as (_schema, sync_url):
        eng = create_engine(sync_url)
        try:
            _upgrade_to(sync_url, "0051_project_credentials")
            with eng.begin() as c:
                # baseline 是当前模型(0075 形):先逆 0075 腿回 0074 形,
                # 再落 0051 时代形态(无项目列 / holder 列 / CHECK)
                c.execute(text("ALTER TABLE access_tokens DROP CONSTRAINT"
                               " IF EXISTS ck_token_kind_shape"))
                c.execute(text("ALTER TABLE access_tokens DROP CONSTRAINT"
                               " IF EXISTS fk_access_tokens_project"))
                c.execute(text("ALTER TABLE access_tokens DROP CONSTRAINT"
                               " IF EXISTS fk_access_tokens_principal"))
                c.execute(text("ALTER TABLE access_tokens"
                               " ALTER COLUMN principal_id DROP NOT NULL"))
                c.execute(text("ALTER TABLE access_tokens"
                               " RENAME COLUMN principal_id TO user_id"))
                c.execute(text(
                    "ALTER TABLE access_tokens ADD CONSTRAINT"
                    " access_tokens_user_id_fkey FOREIGN KEY (user_id)"
                    " REFERENCES users(id) ON DELETE CASCADE"))
                c.execute(text("ALTER TABLE access_tokens"
                               " DROP COLUMN IF EXISTS holder_pending_id"))
                c.execute(text(
                    "ALTER INDEX IF EXISTS ix_access_tokens_principal"
                    " RENAME TO ix_access_tokens_user"))
                for col in ("project_id", "holder_id"):
                    c.execute(text(
                        "ALTER TABLE access_tokens DROP COLUMN IF EXISTS"
                        f" {col}"))
                c.execute(text("ALTER TABLE access_tokens"
                               " ALTER COLUMN user_id SET NOT NULL"))
                c.execute(text(
                    "INSERT INTO users (username, display_name, "
                    "password_hash, role, is_active, is_system, created_at, "
                    "updated_at) VALUES ('u52','u52','x','user',true,false,"
                    "now(),now())"))
                uid = c.execute(text(
                    "SELECT id FROM users WHERE username='u52'")).scalar_one()
                c.execute(text(
                    "INSERT INTO access_tokens (user_id, kind, name,"
                    " token_hash, token_hint, expires_at) VALUES"
                    f" ({uid}, 'personal', 't', 'h52', 'x', now())"))

            command.upgrade(_cfg(sync_url), "0052_project_tokens")
            assert _revision(sync_url) == "0052_project_tokens"
            cols = {c["name"] for c in inspect(eng).get_columns(
                "access_tokens")}
            assert {"project_id", "holder_id", "holder_pending_id"} <= cols
            import pytest
            with eng.connect() as c:
                c.execute(text(
                    "INSERT INTO access_tokens (user_id, kind, name,"
                    " token_hash, token_hint, expires_at, project_id,"
                    f" holder_id) VALUES (NULL, 'project', 'p', 'hp52',"
                    f" 'x', now(), 7, {uid})"))
                c.commit()
                # 错形:项目令牌带属主 → CHECK 拦
                with pytest.raises(Exception):
                    c.execute(text(
                        "INSERT INTO access_tokens (user_id, kind, name,"
                        " token_hash, token_hint, expires_at, project_id)"
                        f" VALUES ({uid}, 'project', 'b', 'hb52', 'x',"
                        " now(), 7)"))
                    c.commit()

            command.downgrade(_cfg(sync_url), "0051_project_credentials")
            with eng.connect() as c:
                kinds = c.execute(text(
                    "SELECT kind FROM access_tokens")).scalars().all()
                assert kinds == ["personal"]
            ucol = [c for c in inspect(eng).get_columns("access_tokens")
                    if c["name"] == "user_id"][0]
            assert ucol["nullable"] is False
        finally:
            eng.dispose()


# ── 0066_incremental_model_align(增量升级门首跑钉出的漂移)────────────
# plate-ci「增量升级门」(scripts/check_migration_drift.py)此前从未在 PG 面
# 实跑;接通后首跑钉出迁移链终态与模型 21 项漂移,0066 一次收敛。本组造出
# 增量库的 0065 终态再升到 head:链重放到 0065 时注册四表与
# access_token_scopes 两枚 FK 由 0057 自建,漂移天然复现;deployments/
# exec_configs/project_promotions 三表在重放里被 baseline create_all
# 抢先建出模型形态,须手工改回 0044/0048/0053 的建表形态。

def _scope_fk_options(c) -> dict:
    """access_token_scopes 单列 FK → {列: options}(0066 关心的两枚)。"""
    from sqlalchemy import inspect

    out = {}
    for fk in inspect(c).get_foreign_keys("access_token_scopes"):
        cols = fk["constrained_columns"]
        if len(cols) == 1 and cols[0] in ("alias_name", "auth_id"):
            out[cols[0]] = fk.get("options") or {}
    return out


def _loose_columns(c) -> list:
    """本组关心的列里仍可空的 (table, column)。"""
    from sqlalchemy import text

    return [tuple(r) for r in c.execute(text(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND is_nullable = 'YES' AND ("
        " (column_name IN ('created_at', 'updated_at') AND table_name IN "
        "  ('auth_accounts', 'deployments', 'exec_configs', "
        "  'project_promotions', 'service_identities', 'services', "
        "  'system_env_instances'))"
        " OR (table_name = 'project_promotions'"
        "     AND column_name IN ('conflicts', 'note')))")).fetchall()]


def _payload_udt(c) -> str:
    from sqlalchemy import text

    return c.execute(text(
        "SELECT udt_name FROM information_schema.columns WHERE "
        "table_schema = current_schema() AND table_name = 'exec_configs' "
        "AND column_name = 'payload'")).scalar()


def test_0066_incremental_model_align():
    """增量库 0065 终态 → head:FK 级联 / NOT NULL / jsonb 三类收敛,回填
    生效,被引用条目可删(级联恢复)。终态与模型的**全量**零漂移归
    scripts/check_migration_drift.py(真实增量路径;重放造形不回退 0063 的
    carry 唯一键,全量比对在重放终态上不成立)。"""
    from alembic import command
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import IntegrityError

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0065_execution_row_run_error")
        eng = create_engine(sync_url)
        try:
            # 时代造形:baseline 按当前模型(0070 新形状)建表 —— 0065
            # 时代造数(era 列直插)需先回 (scope, scope_id) 形态
            _to_exec_config_era_shape(eng)
            with eng.begin() as c:
                # baseline 抢先建出的三表 → 改回迁移建表形态
                c.exec_driver_sql(
                    "ALTER TABLE deployments ALTER COLUMN created_at "
                    "DROP NOT NULL, ALTER COLUMN updated_at DROP NOT NULL")
                c.exec_driver_sql(
                    "ALTER TABLE exec_configs ALTER COLUMN created_at "
                    "DROP NOT NULL, ALTER COLUMN updated_at DROP NOT NULL,"
                    " ALTER COLUMN payload TYPE json USING payload::json")
                c.exec_driver_sql(
                    "ALTER TABLE project_promotions"
                    " ALTER COLUMN conflicts DROP NOT NULL,"
                    " ALTER COLUMN note DROP NOT NULL,"
                    " ALTER COLUMN created_at DROP NOT NULL,"
                    " ALTER COLUMN updated_at DROP NOT NULL")
                # 回填样本:时间戳均缺 / 仅缺 created_at / JSONB·TEXT 的 NULL
                uid = c.execute(text(
                    "SELECT id FROM users LIMIT 1")).scalar()
                if uid is None:
                    c.execute(text(
                        "INSERT INTO users (username, password_hash,"
                        " display_name, is_active) VALUES"
                        " ('t66', 'x', 'T66', true)"))
                    uid = c.execute(text(
                        "SELECT id FROM users LIMIT 1")).scalar()
                pid = c.execute(text(
                    "SELECT id FROM projects WHERE kind = 'public' "
                    "LIMIT 1")).scalar()
                c.execute(text(
                    "INSERT INTO environments (name, description,"
                    " created_at, updated_at) VALUES"
                    " ('t66', '', now(), now())"))
                env = c.execute(text(
                    "SELECT id FROM environments "
                    "WHERE name = 't66'")).scalar()
                c.execute(text(
                    "INSERT INTO services (name, system) "
                    "VALUES ('t66', 't66')"))
                c.execute(text(
                    "UPDATE services SET created_at = NULL, "
                    "updated_at = NULL WHERE name = 't66'"))
                c.execute(text(
                    "INSERT INTO exec_configs (scope, scope_id, name, payload,"
                    " created_at, updated_at) VALUES"
                    " ('user', 1, 't66', '{\"a\": 1}'::json, NULL, now())"))
                c.execute(text(
                    "INSERT INTO project_promotions (project_id, kind,"
                    " source_id, applicant_id, status, conflicts, note,"
                    " created_at, updated_at) VALUES"
                    " (:p, 'scenario', 't66', :u, 'pending', NULL, NULL,"
                    " NULL, NULL)"),
                    {"p": pid, "u": uid})
                c.execute(text(
                    "INSERT INTO service_identities (alias_name,"
                    " base_service, env_id) VALUES ('t66-ident', 't66', :e)"),
                    {"e": env})
                c.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, "
                    "name, token_hash, token_hint, expires_at) VALUES"
                    " (:u, 'personal', 't66', 'h66', 'x',"
                    " now() + interval '1 day')"), {"u": uid})
                c.execute(text(
                    "INSERT INTO access_token_scopes (token_id, alias_name)"
                    " SELECT id, 't66-ident' FROM access_tokens"
                    " WHERE name = 't66'"))

            # 造形自检:漂移在位;FK 无级联 → 删被引用条目即外键违例
            with eng.connect() as c:
                assert len(_loose_columns(c)) == 16
                assert _payload_udt(c) == "json"
                assert _scope_fk_options(c) == {
                    "alias_name": {}, "auth_id": {}}
            with pytest.raises(IntegrityError), eng.begin() as c:
                c.execute(text(
                    "DELETE FROM service_identities "
                    "WHERE alias_name = 't66-ident'"))

            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()

            with eng.connect() as c:
                assert _scope_fk_options(c) == {
                    "alias_name": {"onupdate": "CASCADE",
                                   "ondelete": "CASCADE"},
                    "auth_id": {"ondelete": "CASCADE"}}
                assert _loose_columns(c) == []
                assert _payload_udt(c) == "jsonb"
                # 回填:均缺 → 同一 now();仅缺 created_at → 取 updated_at
                svc = c.execute(text(
                    "SELECT created_at, updated_at FROM services "
                    "WHERE name = 't66'")).one()
                assert svc.updated_at == svc.created_at
                ec = c.execute(text(
                    "SELECT created_at, updated_at FROM exec_configs "
                    "WHERE name = 't66'")).one()
                assert ec.created_at == ec.updated_at
                pr = c.execute(text(
                    "SELECT conflicts, note FROM project_promotions "
                    "WHERE source_id = 't66'")).one()
                assert pr.conflicts == [] and pr.note == ""
            # 级联恢复:删条目 → 范围行随之消失,不再外键违例
            with eng.begin() as c:
                c.execute(text(
                    "DELETE FROM service_identities "
                    "WHERE alias_name = 't66-ident'"))
            with eng.connect() as c:
                assert c.execute(text(
                    "SELECT count(*) FROM access_token_scopes "
                    "WHERE alias_name = 't66-ident'")).scalar() == 0
        finally:
            eng.dispose()


def test_0066_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0065 再升 head,
    0066 整体空转 —— 形态不变、不报错。"""
    from alembic import command
    from sqlalchemy import create_engine

    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        command.stamp(_cfg(sync_url), "0065_execution_row_run_error")
        command.upgrade(_cfg(sync_url), "head")
        assert _revision(sync_url) == _head()
        eng = create_engine(sync_url)
        try:
            with eng.connect() as c:
                assert _scope_fk_options(c) == {
                    "alias_name": {"onupdate": "CASCADE",
                                   "ondelete": "CASCADE"},
                    "auth_id": {"ondelete": "CASCADE"}}
                assert _loose_columns(c) == []
                assert _payload_udt(c) == "jsonb"
        finally:
            eng.dispose()


def _seed_0072_legacy_execution_rows(c) -> None:
    """0072 时代存量数据(直写,免 ORM 模型口径):用户/项目/场景/凭证/
    两形态执行 + 五张从属表 + 投递引用。"""
    from sqlalchemy import text as _text
    c.execute(_text(
        "INSERT INTO users (username, display_name, password_hash,"
        " role, is_active, is_system) VALUES ('legacy_u', '旧用户', 'x',"
        " 'user', true, false)"))
    c.execute(_text(
        "INSERT INTO projects (project_uid, name, kind, owner_id,"
        " is_default, status)"
        " SELECT gen_random_uuid(), '旧私有空间', 'private', id, true,"
        " 'active' FROM users WHERE username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO projects (project_uid, name, kind, status)"
        " VALUES (gen_random_uuid(), '旧项目', 'normal', 'active')"))
    c.execute(_text(
        "INSERT INTO project_members (project_id, user_id, role)"
        " SELECT p.id, u.id, 'admin' FROM projects p, users u"
        " WHERE p.name = '旧项目' AND u.username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO composer_scenarios (scenario_id, owner_name,"
        " owner_id, project_id, payload, created_at, updated_at)"
        " SELECT 'sc-legacy', '旧用户', u.id,"
        " (SELECT id FROM projects WHERE name = '旧项目'), '{}'::jsonb,"
        " now(), now() FROM users u WHERE u.username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO environments (name, description, is_default,"
        " created_at, updated_at)"
        " VALUES ('旧环境', '', true, now(), now())"))
    c.execute(_text(
        "INSERT INTO auth_accounts (owner_id, system, env_id,"
        " username, password_enc) SELECT u.id, 'svc',"
        " (SELECT id FROM environments), 'u', 'x'"
        " FROM users u WHERE u.username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO executions (scenario_id, scenario_name, kind,"
        " owner_id, owner_name, project_id, status, total_runs,"
        " passed, failed, skipped, config_json)"
        " SELECT 'sc-legacy', '旧执行', 'scenario', u.id, '旧用户',"
        " (SELECT id FROM projects WHERE name = '旧项目'),"
        " 'running', 1, 0, 0, 0, '{}'::jsonb"
        " FROM users u WHERE u.username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO executions (scenario_id, scenario_name, kind,"
        " suite_id, owner_id, owner_name, project_id, status,"
        " total_runs, passed, failed, skipped, config_json)"
        " SELECT 'suite-9', '旧编排', 'suite_graph', 9, u.id,"
        " '旧用户', (SELECT id FROM projects WHERE name = '旧项目'),"
        " 'done', 2, 2, 0, 0, '{}'::jsonb"
        " FROM users u WHERE u.username = 'legacy_u'"))
    c.execute(_text(
        "INSERT INTO execution_rows (execution_id, seq, unit_id, branch,"
        " attempts, row_index, rep, status, case_dir)"
        " SELECT id, 1, 'u', 'main', 1, 0, 0, 'passed', ''"
        " FROM executions"))
    c.execute(_text(
        "INSERT INTO execution_events (execution_id, seq, ts, kind, payload)"
        " SELECT id, 1, now(), 'event', '{}'::jsonb FROM executions"))
    c.execute(_text(
        "INSERT INTO execution_event_evidence (execution_id, seq, evidence)"
        " SELECT id, 1, '{}'::jsonb FROM executions"))
    c.execute(_text(
        "INSERT INTO execution_snapshots (execution_id, snapshot)"
        " SELECT id, '{}'::jsonb FROM executions"))
    c.execute(_text(
        "INSERT INTO execution_jobs (execution_id, status, kind, payload,"
        " attempts, cancel_requested)"
        " SELECT id, 'queued', 'cases', '{}'::jsonb, 0, false"
        " FROM executions"))
    c.execute(_text(
        "INSERT INTO webhook_deliveries (token_id, token_name, event_type,"
        " execution_id, url, body, status, attempts)"
        " SELECT NULL, 't', 'execution.finished', id, 'http://x', '{}',"
        " 'delivered', 0 FROM executions WHERE kind = 'scenario'"))


def test_0073_execution_platform_upgrade():
    """切片 3A(0073)升级腿:存量执行及从属行清空、kind/project_id 改名、
    约束族 + once-written 触发器就位、新表/版本列落地、场景来源行不满足
    未决谓词。fresh 双路径一致性由全量链腿与模型 create_all 钉住。"""
    from alembic import command as _command
    from sqlalchemy import create_engine as _create_engine
    from sqlalchemy import inspect as _inspect
    from sqlalchemy import text as _text

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0072_exec_config_revision")
        _eng = _create_engine(sync_url)
        try:
            _to_0072_execution_shape(_eng)
            with _eng.begin() as c:
                _seed_0072_legacy_execution_rows(c)
        finally:
            _eng.dispose()
        # 0073 真实执行
        _command.upgrade(_cfg(sync_url), "head")

        _eng = _create_engine(sync_url)
        try:
            insp = _inspect(_eng)
            with _eng.connect() as c:
                # ① 存量执行及从属行清空;投递引用按既有 FK 置空
                for t in ("executions", "execution_rows", "execution_events",
                          "execution_event_evidence",
                          "execution_snapshots", "execution_jobs"):
                    assert c.execute(_text(
                        f"SELECT count(*) FROM {t}")).scalar_one() == 0, t
                assert c.execute(_text(
                    "SELECT count(*) FROM webhook_deliveries"
                    " WHERE execution_id IS NOT NULL")).scalar_one() == 0
                # ② 改名落位 + 可空化
                cols = {r["name"] for r in insp.get_columns("executions")}
                assert "source_type" in cols and "kind" not in cols
                assert "project_id_snapshot" in cols
                assert "project_id" not in cols
                scn = {r["name"]: r for r in insp.get_columns("executions")}
                assert scn["scenario_id"]["nullable"] is True
                snap = {r["name"] for r in insp.get_columns(
                    "execution_snapshots")}
                assert "source_snapshot" in snap and "snapshot" not in snap
                # ③ 约束族 + 新表
                cks = {r["name"] for r in insp.get_check_constraints(
                    "executions")}
                assert {"ck_execution_source",
                        "ck_execution_project_snapshot",
                        "ck_execution_source_revision",
                        "ck_execution_integration_columns",
                        "ck_execution_dispatch_state",
                        "ck_execution_dispatch_reason",
                        "ck_execution_accepted",
                        "ck_execution_signing_status"} <= cks
                assert insp.has_table("executor_instances")
                assert insp.has_table("integration_cancellation_outbox")
                # ④ 版本/凭证列回填
                assert c.execute(_text(
                    "SELECT count(*) FROM composer_scenarios"
                    " WHERE revision = 0")).scalar_one() == 1
                assert c.execute(_text(
                    "SELECT count(*) FROM auth_accounts"
                    " WHERE credential_version = 0")).scalar_one() == 1
                # ⑤ 场景触发器在升级后的库上推进
                c.execute(_text(
                    # 注:存量 payload 为 '{}',多级缺失路径 jsonb_set
                    # 不建中间层 —— 用单级键验内容变更即可
                    "UPDATE composer_scenarios SET payload ="
                    " jsonb_set(payload, '{t}', to_jsonb('改名'::text))"))
                assert c.execute(_text(
                    "SELECT revision FROM composer_scenarios")
                    ).scalar_one() == 1
                # ⑥ scenario 来源的 running 行不满足未决谓词、launch_id 恒空
                pu = c.execute(_text(
                    "SELECT project_uid FROM projects"
                    " WHERE name = '旧项目'")).scalar_one()
                c.execute(_text(
                    "INSERT INTO executions (source_type, source_id,"
                    " scenario_id, principal_id_snapshot, project_id_snapshot,"
                    " project_uid_snapshot, source_revision, status,"
                    " total_runs, passed, failed, skipped, config_json,"
                    " scenario_name, owner_name)"
                    " VALUES ('scenario','sc-legacy','sc-legacy',1,1,:pu,"
                    "'1','running',1,0,0,0,'{}'::jsonb,'新','新')"),
                    {"pu": pu})
                row = c.execute(_text(
                    "SELECT dispatch_state, launch_id,"
                    " (dispatch_state = 'unknown' OR"
                    "  (dispatch_state = 'pending' AND"
                    "   launch_id IS NOT NULL)) FROM executions")).one()
                assert row == ("pending", None, False)
                # ⑦ once-written 触发器在升级后的库上执法
                import pytest as _pytest
                from sqlalchemy.exc import IntegrityError as _IE
                with _pytest.raises(_IE):
                    c.execute(_text(
                        "UPDATE executions SET principal_id_snapshot = 999"))
                c.rollback()
        finally:
            _eng.dispose()


def test_0086_drop_scheme_legacy_bindings():
    """剥离兼容层批 2(0086)升级腿:方案旧绑定三件套退役 ——
    ``account_combo_id`` / ``exec_config_id`` 列 + FK + 索引 + 旧
    ``ck_scheme_combo_repair`` CHECK 约束一并摘除,payload 的
    ``serviceBindings`` 键剥掉。存量防护:三类绑定非零 → 迁移中止并报数
    (两台开发库均为零,:8188 部署前先跑盘点脚本确认)。"""
    from alembic import command as _command
    from sqlalchemy import create_engine as _create_engine
    from sqlalchemy import inspect as _inspect
    from sqlalchemy import text as _text
    from sqlalchemy.exc import IntegrityError as _IntegrityError

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0085_integration_consent_blocks")
        # 造一行带三类绑定的方案:迁移必须拒(存量防护)
        _eng = _create_engine(sync_url)
        try:
            with _eng.begin() as c:
                c.execute(_text(
                    "INSERT INTO users (username, display_name,"
                    " password_hash, role, is_active, is_system)"
                    " VALUES ('u86', 'U86', 'x', 'user', true, false)"
                    " RETURNING id"))
                uid = c.execute(_text(
                    "SELECT id FROM users WHERE username = 'u86'")).scalar_one()
                c.execute(_text(
                    "INSERT INTO projects (name, kind, description,"
                    " status, created_at)"
                    " VALUES ('p86', 'normal', '', 'active', now())"
                    " RETURNING id"))
                pid = c.execute(_text(
                    "SELECT id FROM projects WHERE name = 'p86'")).scalar_one()
                # §4:非系统用户须至少一个默认私有空间
                c.execute(_text(
                    "INSERT INTO projects (name, kind, is_default,"
                    " owner_id, status, created_at)"
                    " VALUES ('p86-home', 'private', true, :uid,"
                    " 'active', now())"),
                    {"uid": uid})
                # §20 延迟约束:活跃普通项目须至少一名有效 admin
                c.execute(_text(
                    "INSERT INTO project_members (project_id, user_id,"
                    " role) VALUES (:pid, :uid, 'admin')"),
                    {"pid": pid, "uid": uid})
                # name 是生成列(payload->>meta.name),不显式给
                c.execute(_text(
                    "INSERT INTO composer_scenarios (scenario_id, project_id,"
                    " owner_name, payload, created_at)"
                    " VALUES ('sc-86', :pid, 'S86',"
                    " '{\"meta\":{\"name\":\"S86\"}}'::jsonb, now())"),
                    {"pid": pid})
                c.execute(_text("""
                    INSERT INTO exec_configs (project_id, name, is_default,
                                              payload, revision)
                    VALUES (:pid, 'c86', false, '{}'::jsonb, 1)
                    RETURNING id
                """), {"pid": pid})
                cid = c.execute(_text(
                    "SELECT id FROM exec_configs WHERE name = 'c86'"
                )).scalar_one()
                c.execute(_text("""
                    INSERT INTO composer_run_schemes
                      (scheme_id, project_id, scenario_id, name, is_default,
                       payload, exec_config_id, account_combo_id)
                    VALUES ('rs-86', :pid, 'sc-86', 'n', false,
                            '{"serviceBindings": {"svc": {"alias": "a"}}}'::jsonb,
                            :cid, NULL)
                """), {"pid": pid, "cid": cid})
        finally:
            _eng.dispose()

        import pytest as _pytest  # 批 2:函数内独立引入
        with _pytest.raises(RuntimeError, match="exec_config_id"):
            _command.upgrade(_cfg(sync_url), "head")

        # 清掉存量绑定(应用面该做的事)→ 升级成功,三件套真实退役
        _eng = _create_engine(sync_url)
        try:
            with _eng.begin() as c:
                c.execute(_text(
                    "UPDATE composer_run_schemes SET exec_config_id = NULL"
                    " WHERE scheme_id = 'rs-86'"))
                c.execute(_text(
                    "UPDATE composer_run_schemes SET payload ="
                    " payload - 'serviceBindings' WHERE scheme_id = 'rs-86'"))
        finally:
            _eng.dispose()
        _command.upgrade(_cfg(sync_url), "head")
        _eng = _create_engine(sync_url)
        try:
            insp = _inspect(_eng)
            rs_cols = {c["name"] for c in insp.get_columns("composer_run_schemes")}
            rs_fks = {fk["name"] for fk in
                      insp.get_foreign_keys("composer_run_schemes")}
            rs_ix = {i["name"] for i in
                     insp.get_indexes("composer_run_schemes")}
            assert "account_combo_id" not in rs_cols
            assert "exec_config_id" not in rs_cols
            assert "fk_scheme_combo_zone" not in rs_fks
            assert "fk_scheme_exec_config" not in rs_fks
            assert "ix_scheme_combo_zone" not in rs_ix
            assert "ix_scheme_exec_config" not in rs_ix
            with _eng.connect() as c:
                # payload 的 serviceBindings 键剥掉;修复状态自洽
                row = c.execute(_text(
                    "SELECT payload ? 'serviceBindings', repair_status,"
                    " repair_reason FROM composer_run_schemes"
                    " WHERE scheme_id = 'rs-86'")).one()
                assert row == (False, "ready", None)
                # 新 CHECK:blocked 仍须带原因(历史成因清掉了,但形状约束在)
                with _pytest.raises(_IntegrityError):
                    c.execute(_text(
                        "UPDATE composer_run_schemes SET repair_status"
                        " = 'blocked' WHERE scheme_id = 'rs-86'"))
                    _eng.commit()
        finally:
            _eng.dispose()


def test_0086_blocked_rows_guard():
    """评审 P2-01:历史 blocked 行是状态变化(升级清 ready、降级恢复
    不了)—— 非零即中止,人工先解绑组合让修复链路自愈;不在迁移里
    代改状态。本测:清掉三类绑定但留一行 blocked → 升级 RuntimeError
    点名;再把 blocked 行自愈为 ready → 升级过。"""
    from alembic import command as _command
    from sqlalchemy import create_engine as _create_engine
    from sqlalchemy import text as _text

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0085_integration_consent_blocks")
        _eng = _create_engine(sync_url)
        try:
            with _eng.begin() as c:
                c.execute(_text(
                    "INSERT INTO users (username, display_name,"
                    " password_hash, role, is_active, is_system)"
                    " VALUES ('u86b', 'U86B', 'x', 'user', true, false)"
                    " RETURNING id"))
                uid = c.execute(_text(
                    "SELECT id FROM users WHERE username = 'u86b'")).scalar_one()
                c.execute(_text(
                    "INSERT INTO projects (name, kind, description,"
                    " status, created_at)"
                    " VALUES ('p86b', 'normal', '', 'active', now())"
                    " RETURNING id"))
                pid = c.execute(_text(
                    "SELECT id FROM projects WHERE name = 'p86b'")).scalar_one()
                c.execute(_text(
                    "INSERT INTO projects (name, kind, is_default,"
                    " owner_id, status, created_at)"
                    " VALUES ('p86b-home', 'private', true, :uid,"
                    " 'active', now())"),
                    {"uid": uid})
                c.execute(_text(
                    "INSERT INTO project_members (project_id, user_id,"
                    " role) VALUES (:pid, :uid, 'admin')"),
                    {"pid": pid, "uid": uid})
                c.execute(_text(
                    "INSERT INTO composer_scenarios (scenario_id, project_id,"
                    " owner_name, payload, created_at)"
                    " VALUES ('sc-86b', :pid, 'S86B',"
                    " '{\"meta\":{\"name\":\"S86B\"}}'::jsonb, now())"),
                    {"pid": pid})
                # blocked 行:无三类绑定,但修复状态是 blocked(组合绑定受阻
                # 的历史残留)—— 升级必须拒
                c.execute(_text(
                    "INSERT INTO composer_run_schemes"
                    " (scheme_id, project_id, scenario_id, name, is_default,"
                    "  payload, repair_status, repair_reason)"
                    " VALUES ('rs-86b', :pid, 'sc-86b', 'n', false,"
                    "  '{}'::jsonb, 'blocked', 'combo_missing')"),
                    {"pid": pid})
        finally:
            _eng.dispose()

        with pytest.raises(RuntimeError, match="blocked"):
            _command.upgrade(_cfg(sync_url), "head")

        # 人工处置(应用面解绑后修复链路自愈)→ 升级过
        _eng = _create_engine(sync_url)
        try:
            with _eng.begin() as c:
                c.execute(_text(
                    "UPDATE composer_run_schemes SET repair_status = 'ready',"
                    " repair_reason = NULL WHERE scheme_id = 'rs-86b'"))
        finally:
            _eng.dispose()
        _command.upgrade(_cfg(sync_url), "head")
