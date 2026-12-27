"""0083 执行配置引用组合:存量路径终态 ↔ 模型形态(第四步第一片,台账 §3.177)。

钉住四件事:

* **存量形态上 upgrade**:``account_combos`` 没有 ``kind``(0082 真实存量路径
  终态),stamp 0082 后升 head —— ``kind`` 列(非空,server_default
  ``service_alias``)与 CHECK ``ck_account_combos_kind`` 就位,存量组合一律
  原有组合;关联表 ``exec_config_combo_refs`` 建出来(配置行外键 CASCADE、
  组合外键 NO ACTION、组合列索引);``compare_server_default`` 口径 0 差异;
* **FK 在升级后的库上执法**(真库):引用不存在的组合被拒;被配置引用的组合
  删不掉;删配置行,关联行跟着走;
* **downgrade 对称**(关联表、CHECK、kind 列都没了)再升回复位;
* **fresh 链空转**:baseline create_all 即模型形态,stamp 0082 再升 head
  形状不变。
"""
from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from .test_migration_0080_server_defaults import _default_diffs
from .test_migrations import _cfg, _head, _revision, temp_schema

REV = "0083_exec_config_combo_refs"
PREV = "0082_run_scheme_exec_config"
TABLE = "exec_config_combo_refs"


def _to_0082_shape(conn) -> None:
    """模型形态 → 0082 存量路径终态(0083 升级腿的输入)。"""
    conn.exec_driver_sql(f"DROP TABLE {TABLE}")
    conn.exec_driver_sql(
        "ALTER TABLE account_combos DROP CONSTRAINT ck_account_combos_kind")
    conn.exec_driver_sql("ALTER TABLE account_combos DROP COLUMN kind")


def _seed_legacy_rows(conn) -> None:
    """0082 时代的存量:一个用户(带默认私有空间)、该空间里一个原有组合、
    用户的一份个人执行配置 —— 互不相干(配置还不认识组合)。"""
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
        "INSERT INTO account_combos (project_id, name, description,"
        " is_default, payload, revision)"
        " SELECT p.id, '旧组合', '', false,"
        " '{\"entries\": [{\"service\": \"svc\", \"alias\": \"a\"}]}'::jsonb, 1"
        " FROM projects p WHERE p.name = '旧私有空间'"))
    conn.execute(text(
        "INSERT INTO exec_configs (principal_id, name, payload)"
        " SELECT id, '旧配置', '{\"systems\": []}' FROM users"
        " WHERE username = 'legacy_u'"))


def _shape(eng) -> dict:
    """与引用相关的库形态快照。"""
    insp = inspect(eng)
    combos = {
        "columns": {c["name"] for c in insp.get_columns("account_combos")},
        "checks": {c["name"] for c in insp.get_check_constraints(
            "account_combos")},
    }
    if TABLE not in insp.get_table_names():
        return {"combos": combos, "refs": None}
    return {
        "combos": combos,
        "refs": {
            "columns": {c["name"] for c in insp.get_columns(TABLE)},
            "indexes": {i["name"] for i in insp.get_indexes(TABLE)},
            "fks": {
                tuple(fk["constrained_columns"]): (
                    fk["referred_table"], (fk.get("options") or {}).get("ondelete"))
                for fk in insp.get_foreign_keys(TABLE)},
        },
    }


def _assert_model_shape(eng) -> None:
    got = _shape(eng)
    assert "kind" in got["combos"]["columns"]
    assert "ck_account_combos_kind" in got["combos"]["checks"]
    refs = got["refs"]
    assert refs["columns"] == {"exec_config_id", "service", "combo_id"}
    # 配置行删了,关联行跟着走(CASCADE);组合被引用时删不掉(NO ACTION ——
    # PG 把「没声明删除规则」与显式 NO ACTION 都反射成缺省 None;真执法在
    # test_0083_fks_bite_on_the_upgraded_schema)
    assert refs["fks"][("exec_config_id",)][0] == "exec_configs"
    assert refs["fks"][("exec_config_id",)][1] == "CASCADE"
    assert refs["fks"][("combo_id",)][0] == "account_combos"
    assert refs["fks"][("combo_id",)][1] in (None, "NO ACTION")
    assert "ix_exec_config_combo_refs_combo" in refs["indexes"]


def _kinds(eng) -> list[str]:
    with eng.connect() as c:
        return [r[0] for r in c.execute(text(
            "SELECT kind FROM account_combos ORDER BY id"))]


def _ids(eng) -> tuple[int, int]:
    with eng.connect() as c:
        combo = c.execute(text(
            "SELECT id FROM account_combos WHERE name = '旧组合'")).scalar_one()
        cfg = c.execute(text(
            "SELECT id FROM exec_configs WHERE name = '旧配置'")).scalar_one()
        return combo, cfg


def _ref_rows(eng) -> list[tuple]:
    with eng.connect() as c:
        return [tuple(r) for r in c.execute(text(
            f"SELECT exec_config_id, service, combo_id FROM {TABLE}"))]


def test_0083_legacy_shape_converges_to_model():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            # baseline create_all = 模型形态:记下来,迁移跑完与之逐项比对
            model_shape = _shape(eng)
            with eng.begin() as conn:
                _to_0082_shape(conn)
                _seed_legacy_rows(conn)
            insp = inspect(eng)
            assert "kind" not in {
                c["name"] for c in insp.get_columns("account_combos")}
            assert TABLE not in insp.get_table_names()

            # 0082 → head:0083 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            _assert_model_shape(eng)
            # 单源纪律:迁移建出来的形状与模型建出来的一致
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                col = {c["name"]: c for c in inspect(conn).get_columns(
                    "account_combos")}["kind"]
                assert col["nullable"] is False
                assert _default_diffs(conn) == []
            # 存量组合一律原有组合;还没有任何引用
            assert _kinds(eng) == ["service_alias"]
            assert _ref_rows(eng) == []
        finally:
            eng.dispose()


def test_0083_fks_bite_on_the_upgraded_schema():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0082_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            combo, cfg = _ids(eng)
            # 引用不存在的组合:拒
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    f"INSERT INTO {TABLE} (exec_config_id, service, combo_id)"
                    " VALUES (:c, 'svc', 999999)"), {"c": cfg})
            # 引用真实组合:成;随后组合删不掉(不会静默留下悬空引用)
            with eng.begin() as conn:
                conn.execute(text(
                    f"INSERT INTO {TABLE} (exec_config_id, service, combo_id)"
                    " VALUES (:c, 'svc', :m)"), {"c": cfg, "m": combo})
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    "DELETE FROM account_combos WHERE id = :m"), {"m": combo})
            # 删配置行:关联行跟着走,组合随后可删
            with eng.begin() as conn:
                conn.execute(text(
                    "DELETE FROM exec_configs WHERE id = :c"), {"c": cfg})
                conn.execute(text(
                    "DELETE FROM account_combos WHERE id = :m"), {"m": combo})
            assert _ref_rows(eng) == []
        finally:
            eng.dispose()


def test_0083_downgrade_is_symmetric():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0082_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            combo, cfg = _ids(eng)
            with eng.begin() as conn:
                conn.execute(text(
                    f"INSERT INTO {TABLE} (exec_config_id, service, combo_id)"
                    " VALUES (:c, 'svc', :m)"), {"c": cfg, "m": combo})
            # downgrade 对称:关联表、CHECK、kind 列都没了,降回 0082
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            got = _shape(eng)
            assert got["refs"] is None
            assert "kind" not in got["combos"]["columns"]
            assert "ck_account_combos_kind" not in got["combos"]["checks"]
            # 再升回复位(组合与配置不动;引用关系已随表丢失)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            _assert_model_shape(eng)
            assert _kinds(eng) == ["service_alias"]
            assert _ref_rows(eng) == []
            with eng.connect() as conn:
                assert conn.execute(text(
                    "SELECT name FROM exec_configs")).scalars().all() == ["旧配置"]
        finally:
            eng.dispose()


def test_0083_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0082 再升 head,
    0083 整体空转 —— 形状不变、不报错。"""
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
