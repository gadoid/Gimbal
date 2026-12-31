"""0082 运行方案固定执行配置:存量路径终态 ↔ 模型形态(第三步第二片,Q04)。

**批 2(0086)后重写**:``exec_config_id`` 列已随剥离兼容层退役(0086
剥列 / FK / 索引;台账 §3.210)。本文件钉住两件事:

* **0082 升级腿的历史形态**:存量形态(0081 终态,无列)上 stamp 0081
  升到 **0082** —— 可空列、FK ``fk_scheme_exec_config``(ON DELETE
  NO ACTION)、索引 ``ix_scheme_exec_config`` 就位;存量方案一律
  NULL(= 不固定,旧行为不变);
* **批 2 退役现实**:同一路径升到 **head(0086)** —— 列 / FK / 索引
  俱已不在(固定语义由请求面 ``execConfigId`` 承接;方案不再持绑定)。

链上不再对「0082 终态 == 模型形态」做整表比对(模型随 0086 前移,
历史窗口的形态断言只对当时窗口生效);真实快照路径(0081 转储 →
0082)的把守在 ``scripts/check_migration_drift.py``,不在这里。
"""
from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from .test_migration_0080_server_defaults import _default_diffs
from .test_migrations import _cfg, _head, _revision, temp_schema

REV = "0082_run_scheme_exec_config"
PREV = "0081_project_join"


def _to_0081_shape(conn) -> None:
    """模型形态 → 0081 存量路径终态(0082 升级腿的输入)。

    批 2 后模型本身已无这三件(列 / FK / 索引随 0086 退役):baseline
    create_all 不再生成它们 → 这里按 0082 形态**补回**再摘列,复刻
    「0081 库 + 待补的 0082 升级腿」输入。"""
    cols = {c["name"] for c in inspect(conn).get_columns(
        "composer_run_schemes")}
    if "exec_config_id" not in cols:
        conn.exec_driver_sql(
            "ALTER TABLE composer_run_schemes"
            " ADD COLUMN exec_config_id INTEGER")
    # FK / 索引:0082 升级腿自带存在性守卫(缺则补),输入形态无需预制
    conn.exec_driver_sql(
        "ALTER TABLE composer_run_schemes DROP COLUMN exec_config_id")


def _seed_legacy_rows(conn) -> None:
    """0081 时代的存量:一个用户(带默认私有空间)、一个场景、它的默认
    方案、用户的一份个人执行配置 —— 互不相干(方案还不认识配置)。"""
    conn.execute(text(
        "INSERT INTO users (username, display_name, password_hash,"
        " role, is_active, is_system)"
        " VALUES ('legacy_u', '旧用户', 'x', 'user', true, false)"))
    conn.execute(text(
        "INSERT INTO projects (project_uid, name, kind, owner_id,"
        " is_default, status) SELECT gen_random_uuid(), '旧私有空间',"
        " 'private', id, true, 'active' FROM users"
        " WHERE username = 'legacy_u'"))
    conn.execute(text(
        "INSERT INTO composer_scenarios (scenario_id, owner_name, owner_id,"
        " project_id, payload, created_at, updated_at)"
        " SELECT 'sc-legacy', '旧用户', u.id, p.id, '{}'::jsonb,"
        " now(), now() FROM users u, projects p"
        " WHERE u.username = 'legacy_u' AND p.name = '旧私有空间'"))
    conn.execute(text(
        "INSERT INTO composer_run_schemes (scheme_id, scenario_id,"
        " project_id, name, is_default, payload)"
        " SELECT 'rs-legacy', 'sc-legacy', p.id, '默认方案', true,"
        " '{\"dataSetSelection\": [], \"injectionEntryIds\": [],"
        " \"options\": {}}'"
        " FROM projects p WHERE p.name = '旧私有空间'"))
    conn.execute(text(
        "INSERT INTO exec_configs (principal_id, name, payload)"
        " SELECT id, '旧配置', '{\"systems\": []}' FROM users"
        " WHERE username = 'legacy_u'"))


def _shape(eng) -> dict:
    """与固定相关的库形态快照(方案表的列、索引,指向配置表的外键)。"""
    insp = inspect(eng)
    return {
        "columns": {c["name"] for c in insp.get_columns(
            "composer_run_schemes")},
        "indexes": {i["name"] for i in insp.get_indexes(
            "composer_run_schemes")},
        "exec_fks": {
            tuple(fk["constrained_columns"]): (
                fk["referred_table"], (fk.get("options") or {}).get("ondelete"))
            for fk in insp.get_foreign_keys("composer_run_schemes")
            if fk["referred_table"] == "exec_configs"},
    }


def _assert_0082_shape(eng) -> None:
    """0082 窗口的固定三件套形态(列 / FK / 索引就位)。"""
    got = _shape(eng)
    assert "exec_config_id" in got["columns"]
    assert "ix_scheme_exec_config" in got["indexes"]
    # NO ACTION:被固定的配置行删不掉(删除面先查 409,库层兜底)。PG 把
    # 「没声明删除规则」与显式 NO ACTION 都反射成缺省(None),两者在库里
    # 同义;真执法在 test_0082_fk_bites_on_the_upgraded_schema
    assert set(got["exec_fks"]) == {("exec_config_id",)}
    assert got["exec_fks"][("exec_config_id",)][0] == "exec_configs"
    assert got["exec_fks"][("exec_config_id",)][1] in (None, "NO ACTION")


def _assert_head_shape(eng) -> None:
    """批 2(0086)后 head 的形态:固定三件套退役(方案不再持绑定)。"""
    got = _shape(eng)
    assert "exec_config_id" not in got["columns"]
    assert "ix_scheme_exec_config" not in got["indexes"]
    assert ("exec_config_id",) not in got["exec_fks"]


def _pin_of(eng) -> int | None:
    with eng.connect() as c:
        return c.execute(text(
            "SELECT exec_config_id FROM composer_run_schemes"
            " WHERE scheme_id = 'rs-legacy'")).scalar_one()


def _cfg_id(eng) -> int:
    with eng.connect() as c:
        return c.execute(text(
            "SELECT id FROM exec_configs WHERE name = '旧配置'")).scalar_one()


def test_0082_legacy_shape_converges_then_0086_retires():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0081_shape(conn)
                _seed_legacy_rows(conn)
            with eng.connect() as conn:
                assert "exec_config_id" not in {
                    c["name"] for c in inspect(conn).get_columns(
                        "composer_run_schemes")}

            # 0081 → 0082 真实执行:固定三件套就位
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            _assert_0082_shape(eng)
            with eng.connect() as conn:
                col = {c["name"]: c for c in inspect(conn).get_columns(
                    "composer_run_schemes")}["exec_config_id"]
                assert col["nullable"] is True
                assert _default_diffs(conn) == []
            # 存量方案一律不固定(旧行为不变)
            assert _pin_of(eng) is None

            # 0082 → head(0086):固定三件套退役(绑定迁去执行配置/
            # 请求面;列已不在)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            _assert_head_shape(eng)
            with eng.connect() as conn:
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()


def test_0082_fk_bites_then_0086_stops_asking():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0081_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            cfg = _cfg_id(eng)
            # 固定到不存在的配置行:拒
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    "UPDATE composer_run_schemes SET exec_config_id = 999999"
                    " WHERE scheme_id = 'rs-legacy'"))
            # 固定到真实行:成;随后配置行删不掉(不会静默变成「不固定」)
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE composer_run_schemes SET exec_config_id = :c"
                    " WHERE scheme_id = 'rs-legacy'"), {"c": cfg})
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text("DELETE FROM exec_configs WHERE id = :c"),
                             {"c": cfg})
            assert _pin_of(eng) == cfg

            # 0086 升级腿:存量防护点名非零固定行 → 迁移中止
            import pytest as _pytest
            with _pytest.raises(RuntimeError, match="exec_config_id"):
                command.upgrade(_cfg(sync_url), "head")

            # 取消固定(应用面该做的事)→ 升过 0086:列没了,配置行可删
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE composer_run_schemes SET exec_config_id = NULL"
                    " WHERE scheme_id = 'rs-legacy'"))
            command.upgrade(_cfg(sync_url), "head")
            _assert_head_shape(eng)
            with eng.begin() as conn:
                conn.execute(text("DELETE FROM exec_configs WHERE id = :c"),
                             {"c": cfg})
        finally:
            eng.dispose()


def test_0082_downgrade_is_symmetric():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0081_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE composer_run_schemes SET exec_config_id ="
                    " (SELECT id FROM exec_configs WHERE name = '旧配置')"
                    " WHERE scheme_id = 'rs-legacy'"))
            # downgrade 对称:列、索引、外键都没了,降回 0081;固定关系丢失
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            with eng.connect() as conn:
                cols = {c["name"] for c in inspect(conn).get_columns(
                    "composer_run_schemes")}
                assert "exec_config_id" not in cols
                assert "ix_scheme_exec_config" not in {
                    i["name"] for i in inspect(conn).get_indexes(
                        "composer_run_schemes")}
                assert "fk_scheme_exec_config" not in {
                    fk["name"] for fk in inspect(conn).get_foreign_keys(
                        "composer_run_schemes")}
            # 再升回 0082 复位(方案、配置与配置内容不动,固定不复原)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            _assert_0082_shape(eng)
            assert _pin_of(eng) is None
            with eng.connect() as conn:
                assert conn.execute(text(
                    "SELECT name FROM exec_configs")).scalars().all() == ["旧配置"]
        finally:
            eng.dispose()


def test_0082_fresh_chain_noop():
    """fresh 链(baseline create_all = 当前模型形态,批 2 后列已不在):
    stamp 0081 再升 head —— 0082 补列 / 0086 剥列沿途空转,形状不变。"""
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            before = _shape(eng)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _shape(eng) == before
            _assert_head_shape(eng)
            with eng.connect() as conn:
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()
