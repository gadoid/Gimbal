"""0080 服务端默认值收敛:存量路径终态 ↔ 模型形态(台账 §3.58)。

钉住三件事:

* **存量形态上 upgrade 摘 52 补 2**:临时 schema 先到 baseline(模型
  形态),再用迁移自带的存量清单反向造出「0079 真实存量路径终态」
  (52 列带库默认值、exec_configs 两时间戳无默认值),stamp 0079 后升
  head —— 终态带默认值的列 == 模型声明 server_default 的列,且
  ``compare_server_default`` 比对 0 差异;
* **downgrade 形状级对称**:52 个默认值按原表达式放回、2 个摘除;再升
  回 head 复位;
* **fresh 链空转**:baseline create_all 即模型形态,stamp 0079 再升 head
  默认值集合不变。

``compare_server_default`` 此前在漂移门 / 空库门都是关着的 —— 本模块
是它第一次进测试面;真实快照路径的把守在 ``check_migration_drift.py``。
"""
from __future__ import annotations

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.schema import DefaultClause

from .test_migrations import _BACKEND, _cfg, _head, _revision, temp_schema

# Alembic 对生成列(Computed)只做粗比对、恒告警「cannot be modified」且不产出
# 差异项 —— compare_server_default 打开后的固定噪音
pytestmark = pytest.mark.filterwarnings(
    "ignore:Computed default on .* cannot be modified:UserWarning")

REV = "0080_server_default_converge"
PREV = "0079_project_bindings"


def _legacy_defaults() -> dict[tuple[str, str], str]:
    """0080 自带的存量默认值清单:(表, 列) → 存量库上的表达式。"""
    mod = ScriptDirectory(str(_BACKEND / "alembic")).get_revision(REV).module
    return {(t, c): e for t, c, e in mod.LEGACY_DEFAULTS}


def _defaulted(conn) -> dict[tuple[str, str], str]:
    """当前 schema 下带服务端默认值的 (表, 列) → 目录表达式。

    序列默认值(SERIAL 主键的 ``nextval``)与生成列(表达式同样存放在
    ``pg_attrdef``)都不算 —— 前者是自增机制,后者是模型里的 Computed,
    均不在模型 / 存量路径的默认值漂移面上。
    """
    rows = conn.execute(text(
        "SELECT c.relname, a.attname, pg_get_expr(d.adbin, d.adrelid) "
        "FROM pg_attrdef d "
        "JOIN pg_class c ON c.oid = d.adrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace"
        " AND n.nspname = current_schema() "
        "JOIN pg_attribute a ON a.attrelid = d.adrelid AND a.attnum = d.adnum "
        "WHERE a.attgenerated = '' "
        "AND pg_get_expr(d.adbin, d.adrelid) NOT LIKE 'nextval(%'"))
    return {(r[0], r[1]): r[2] for r in rows}


def _model_default_columns() -> set[tuple[str, str]]:
    import app.models  # noqa: F401  注册元数据
    from app.core.db import Base

    # DefaultClause = server_default=… 落的形态;Computed(生成列)同挂在
    # server_default 上但不是默认值
    return {(t.name, c.name) for t in Base.metadata.tables.values()
            for c in t.columns
            if isinstance(c.server_default, DefaultClause)}


def _default_diffs(conn) -> list[tuple]:
    """``compare_server_default`` 口径下的默认值差异(只留 modify_default)。"""
    import app.models  # noqa: F401  注册元数据
    from app.core.db import Base

    ctx = MigrationContext.configure(
        conn, opts={"compare_server_default": True})
    out: list[tuple] = []
    for d in compare_metadata(ctx, Base.metadata):
        for item in (d if isinstance(d, list) else [d]):
            if isinstance(item, tuple) and item[0] == "modify_default":
                out.append(item)
    return out


def _to_legacy_shape(conn, legacy: dict[tuple[str, str], str]) -> None:
    """模型形态 → 0079 真实存量路径终态(0080 存量腿的输入)。"""
    for (table, column), expr in legacy.items():
        conn.exec_driver_sql(
            f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {expr}")
    for column in ("created_at", "updated_at"):
        conn.exec_driver_sql(
            f"ALTER TABLE exec_configs ALTER COLUMN {column} DROP DEFAULT")


def test_0080_legacy_shape_converges_to_model():
    legacy = _legacy_defaults()
    model_cols = _model_default_columns()
    # 清单自检:52 处都是模型只有 ORM 侧 default 的列,与模型 server_default
    # 列零交集;反向 2 列确在模型里
    assert len(legacy) == 52
    assert not (set(legacy) & model_cols)
    assert {("exec_configs", "created_at"),
            ("exec_configs", "updated_at")} <= model_cols

    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_legacy_shape(conn, legacy)
            with eng.connect() as conn:
                before = _defaulted(conn)
            # 造形自检:存量形态 = 模型默认值列 ∪ 52 − exec_configs 两列
            assert set(before) == (
                (model_cols - {("exec_configs", "created_at"),
                               ("exec_configs", "updated_at")})
                | set(legacy))
            assert before[("users", "role")] == "'member'::character varying"

            # 0079 → 0080 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            with eng.connect() as conn:
                after = _defaulted(conn)
                assert set(after) == model_cols
                assert after[("exec_configs", "created_at")] == "now()"
                assert after[("exec_configs", "updated_at")] == "now()"
                assert ("users", "role") not in after
                assert ("recent_visits", "visit_count") not in after

            # downgrade:形状级对称(表达式原样放回),再升回复位。只降到
            # 0080 的前一格再升回 0080 —— 往下的腿属于各自迁移的用例
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            with eng.connect() as conn:
                assert _defaulted(conn) == before
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            with eng.connect() as conn:
                assert _defaulted(conn) == after

            # 之后的迁移(0081 起)就位后库才与模型同形:整体比对放在升到头之后
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            with eng.connect() as conn:
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()


def test_0080_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0079 再升 head,
    0080 整体空转 —— 默认值集合不变、不报错。"""
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.connect() as conn:
                before = _defaulted(conn)
            assert set(before) == _model_default_columns()

            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            with eng.connect() as conn:
                assert _defaulted(conn) == before
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()
