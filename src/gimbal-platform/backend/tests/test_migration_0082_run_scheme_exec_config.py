"""0082 运行方案固定执行配置:存量路径终态 ↔ 模型形态(第三步第二片,Q04)。

钉住四件事:

* **存量形态上 upgrade 加列**:`composer_run_schemes` 没有 ``exec_config_id``
  (0081 真实存量路径终态),stamp 0081 后升 head —— 可空列、FK ``fk_scheme_
  exec_config``(ON DELETE NO ACTION)、索引 ``ix_scheme_exec_config`` 就位;
  存量方案一律 NULL(= 不固定,旧行为不变);``compare_server_default``
  口径比对 0 差异;
* **FK 在升级后的库上执法**(真库):固定到不存在的配置行被拒、被固定的
  配置行删不掉 ——「固定」不会静默变成「不固定」;
* **downgrade 对称**(固定关系随之丢失)再升回复位;
* **fresh 链空转**:baseline create_all 即模型形态,stamp 0081 再升 head
  形状不变。

真实快照路径(0081 转储 → 0082)的把守在 ``scripts/check_migration_drift.py``,
不在这里。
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
    """模型形态 → 0081 存量路径终态(0082 升级腿的输入)。"""
    conn.exec_driver_sql("DROP INDEX ix_scheme_exec_config")
    conn.exec_driver_sql(
        "ALTER TABLE composer_run_schemes DROP CONSTRAINT "
        "fk_scheme_exec_config")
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
        " \"serviceBindings\": {}, \"options\": {}}'"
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


def _assert_model_shape(eng) -> None:
    got = _shape(eng)
    assert "exec_config_id" in got["columns"]
    assert "ix_scheme_exec_config" in got["indexes"]
    # NO ACTION:被固定的配置行删不掉(删除面先查 409,库层兜底)。PG 把
    # 「没声明删除规则」与显式 NO ACTION 都反射成缺省(None),两者在库里
    # 同义;真执法在 test_0082_fk_bites_on_the_upgraded_schema
    assert set(got["exec_fks"]) == {("exec_config_id",)}
    assert got["exec_fks"][("exec_config_id",)][0] == "exec_configs"
    assert got["exec_fks"][("exec_config_id",)][1] in (None, "NO ACTION")


def _pin_of(eng) -> int | None:
    with eng.connect() as c:
        return c.execute(text(
            "SELECT exec_config_id FROM composer_run_schemes"
            " WHERE scheme_id = 'rs-legacy'")).scalar_one()


def _cfg_id(eng) -> int:
    with eng.connect() as c:
        return c.execute(text(
            "SELECT id FROM exec_configs WHERE name = '旧配置'")).scalar_one()


def test_0082_legacy_shape_converges_to_model():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            # baseline create_all = 模型形态:记下来,迁移跑完与之逐项比对
            model_shape = _shape(eng)
            with eng.begin() as conn:
                _to_0081_shape(conn)
                _seed_legacy_rows(conn)
            with eng.connect() as conn:
                assert "exec_config_id" not in {
                    c["name"] for c in inspect(conn).get_columns(
                        "composer_run_schemes")}

            # 0081 → head:0082 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            _assert_model_shape(eng)
            # 单源纪律:迁移建出来的形状与模型建出来的一致
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                col = {c["name"]: c for c in inspect(conn).get_columns(
                    "composer_run_schemes")}["exec_config_id"]
                assert col["nullable"] is True
                assert _default_diffs(conn) == []
            # 存量方案一律不固定(旧行为不变)
            assert _pin_of(eng) is None
        finally:
            eng.dispose()


def test_0082_fk_bites_on_the_upgraded_schema():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0081_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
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
            # 取消固定后配置行可删
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE composer_run_schemes SET exec_config_id = NULL"
                    " WHERE scheme_id = 'rs-legacy'"))
                conn.execute(text("DELETE FROM exec_configs WHERE id = :c"),
                             {"c": cfg})
            assert _pin_of(eng) is None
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
            command.upgrade(_cfg(sync_url), "head")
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
            # 再升回复位(方案、配置与配置内容不动,固定不复原)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            _assert_model_shape(eng)
            assert _pin_of(eng) is None
            with eng.connect() as conn:
                assert conn.execute(text(
                    "SELECT name FROM exec_configs")).scalars().all() == ["旧配置"]
        finally:
            eng.dispose()


def test_0082_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0081 再升 head,
    0082 整体空转 —— 形状不变、不报错。"""
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            before = _shape(eng)
            _assert_model_shape(eng)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _shape(eng) == before
            with eng.connect() as conn:
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()
