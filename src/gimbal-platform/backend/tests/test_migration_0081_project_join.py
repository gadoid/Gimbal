"""0081 项目加入申请与加入方式:存量路径终态 ↔ 模型形态(切片 3)。

钉住四件事:

* **存量形态上 upgrade 建表加列**:临时 schema 先到 baseline(模型形态),再
  反向造出「0080 真实存量路径终态」(没有 ``project_join_requests`` 表、
  ``projects`` 没有 ``join_mode``),stamp 0080 后升 head —— 表、列、CHECK、
  部分唯一索引、级联外键就位;存量项目的加入方式是 ``apply``;
  ``compare_server_default`` 口径比对 0 差异;
* **库层约束在升级后的库上执法**(真库):每人每项目至多一条待审批、状态
  CHECK、加入方式 CHECK、项目与申请人两级联删除;
* **downgrade 对称**(申请记录随之丢失)再升回复位;
* **fresh 链空转**:baseline create_all 即模型形态,stamp 0080 再升 head
  形状不变。

真实快照路径(0079 转储 → 0080 → head → 降回)的把守在
``scripts/check_migration_drift.py``,不在这里。
"""
from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from .test_migration_0080_server_defaults import _default_diffs
from .test_migrations import _cfg, _head, _revision, temp_schema

REV = "0081_project_join"
PREV = "0080_server_default_converge"

REQUEST_COLUMNS = {
    "id", "project_id", "user_id", "status", "role", "reason",
    "decided_by", "decided_at", "created_at",
}
REQUEST_INDEXES = {
    "uq_project_join_requests_pending",
    "ix_project_join_requests_project",
    "ix_project_join_requests_user",
}


def _to_0080_shape(conn) -> None:
    """模型形态 → 0080 存量路径终态(0081 升级腿的输入)。"""
    conn.exec_driver_sql("DROP TABLE project_join_requests")
    conn.exec_driver_sql(
        "ALTER TABLE projects DROP CONSTRAINT ck_projects_join_mode")
    conn.exec_driver_sql("ALTER TABLE projects DROP COLUMN join_mode")


def _seed_legacy_rows(conn) -> None:
    """0080 时代的存量:一个用户(带默认私有空间)和一个普通项目。"""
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
        "INSERT INTO projects (project_uid, name, kind, status)"
        " VALUES (gen_random_uuid(), '旧项目', 'normal', 'active')"))


def _shape(eng) -> dict:
    """与加入相关的库形态快照(列、CHECK、索引、外键的删除规则)。"""
    insp = inspect(eng)
    return {
        "request_columns": {c["name"] for c in insp.get_columns(
            "project_join_requests")},
        "request_checks": {c["name"] for c in insp.get_check_constraints(
            "project_join_requests")},
        "request_indexes": {i["name"] for i in insp.get_indexes(
            "project_join_requests")},
        "request_fks": {fk["constrained_columns"][0]: (
            fk["referred_table"],
            (fk.get("options") or {}).get("ondelete"))
            for fk in insp.get_foreign_keys("project_join_requests")},
        "project_checks": {c["name"] for c in insp.get_check_constraints(
            "projects")},
        "project_columns": {c["name"] for c in insp.get_columns("projects")},
    }


def _assert_model_shape(eng) -> None:
    got = _shape(eng)
    assert got["request_columns"] == REQUEST_COLUMNS
    assert "ck_project_join_requests_status" in got["request_checks"]
    assert REQUEST_INDEXES <= got["request_indexes"]
    # 级联:项目物理删除、申请人删除都不留孤儿行;裁决人被删只清坐标
    assert got["request_fks"] == {
        "project_id": ("projects", "CASCADE"),
        "user_id": ("users", "CASCADE"),
        "decided_by": ("users", "SET NULL"),
    }
    assert "ck_projects_join_mode" in got["project_checks"]
    assert "join_mode" in got["project_columns"]


def _request_count(eng, table: str, row_id: int) -> int:
    with eng.connect() as c:
        return c.execute(text(
            f"SELECT count(*) FROM project_join_requests WHERE {table} = :i"),
            {"i": row_id}).scalar_one()


def test_0081_legacy_shape_converges_to_model():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            # baseline create_all = 模型形态:记下来,迁移跑完与之逐项比对
            model_shape = _shape(eng)
            with eng.begin() as conn:
                _to_0080_shape(conn)
                _seed_legacy_rows(conn)
            with eng.connect() as conn:
                assert not inspect(conn).has_table("project_join_requests")
                assert "join_mode" not in {
                    c["name"] for c in inspect(conn).get_columns("projects")}

            # 0080 → head:0081 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), REV)
            assert _revision(sync_url) == REV
            _assert_model_shape(eng)
            # 单源纪律:迁移建出来的形状与模型建出来的一致 —— 模型少建索引、
            # 少建约束、外键删除规则不同,或者两边不同名,都在这里红(只比
            # 「升级前后相等」拦不住:fresh 链两边都是模型建的)
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                # 存量项目的加入方式 = 库侧默认值;默认值留在库里
                assert conn.execute(text(
                    "SELECT DISTINCT join_mode FROM projects"
                )).scalars().all() == ["apply"]
                projects = inspect(conn).get_columns("projects")
                col = {c["name"]: c for c in projects}["join_mode"]
                assert col["nullable"] is False
                # schema 过滤不可省:库里可能有其他测试残留的 t_* schema
                assert conn.execute(text(
                    "SELECT pg_get_expr(d.adbin, d.adrelid) FROM pg_attrdef d"
                    " JOIN pg_class c ON c.oid = d.adrelid"
                    " JOIN pg_namespace n ON n.oid = c.relnamespace"
                    " AND n.nspname = current_schema()"
                    " JOIN pg_attribute a ON a.attrelid = d.adrelid"
                    " AND a.attnum = d.adnum"
                    " WHERE c.relname = 'projects'"
                    " AND a.attname = 'join_mode'"
                )).scalar_one() == "'apply'::character varying"
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()


def test_0081_constraints_bite_on_the_upgraded_schema():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0080_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            ids = {}
            with eng.begin() as conn:
                ids["u"] = conn.execute(text(
                    "SELECT id FROM users WHERE username = 'legacy_u'"
                )).scalar_one()
                ids["p"] = conn.execute(text(
                    "SELECT id FROM projects WHERE name = '旧项目'"
                )).scalar_one()
            # 加入方式 CHECK
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    "UPDATE projects SET join_mode = 'open' WHERE id = :p"),
                    {"p": ids["p"]})
            # 状态 CHECK
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO project_join_requests (project_id, user_id,"
                    " status) VALUES (:p, :u, 'weird')"), ids)
            # 每人每项目至多一条待审批;旧行不再是待审批后可以再申请
            with eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO project_join_requests (project_id, user_id)"
                    " VALUES (:p, :u)"), ids)
            with pytest.raises(IntegrityError), eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO project_join_requests (project_id, user_id)"
                    " VALUES (:p, :u)"), ids)
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE project_join_requests SET status = 'rejected'"))
                conn.execute(text(
                    "INSERT INTO project_join_requests (project_id, user_id)"
                    " VALUES (:p, :u)"), ids)
            assert _request_count(eng, "project_id", ids["p"]) == 2
            # 申请人删除 → 申请行级联删除(先清名下私有空间:属主外键不级联)
            with eng.begin() as conn:
                conn.execute(text(
                    "DELETE FROM projects WHERE owner_id = :u"), ids)
                conn.execute(text("DELETE FROM users WHERE id = :u"), ids)
            assert _request_count(eng, "project_id", ids["p"]) == 0
        finally:
            eng.dispose()


def test_0081_project_delete_cascades_and_downgrade_is_symmetric():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0080_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            with eng.begin() as conn:
                uid = conn.execute(text(
                    "SELECT id FROM users WHERE username = 'legacy_u'"
                )).scalar_one()
                pid = conn.execute(text(
                    "SELECT id FROM projects WHERE name = '旧项目'"
                )).scalar_one()
                conn.execute(text(
                    "INSERT INTO project_join_requests (project_id, user_id)"
                    " VALUES (:p, :u)"), {"p": pid, "u": uid})
            # 项目物理删除 → 申请行随之消失
            with eng.begin() as conn:
                conn.execute(text("DELETE FROM projects WHERE id = :p"),
                             {"p": pid})
            assert _request_count(eng, "project_id", pid) == 0

            # downgrade 对称:表与列都没了,降回 0080
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            with eng.connect() as conn:
                assert not inspect(conn).has_table("project_join_requests")
                cols = {c["name"] for c in inspect(conn).get_columns("projects")}
                assert "join_mode" not in cols
                assert "ck_projects_join_mode" not in {
                    c["name"] for c in inspect(conn).get_check_constraints("projects")}
            # 再升回复位(存量数据不动)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            _assert_model_shape(eng)
            with eng.connect() as conn:
                assert conn.execute(text(
                    "SELECT count(*) FROM users WHERE username = 'legacy_u'"
                )).scalar_one() == 1
        finally:
            eng.dispose()


def test_0081_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0080 再升 head,
    0081 整体空转 —— 形状不变、不报错。模型形态自己也得带着表、列、CHECK、
    索引与级联外键(fresh 安装只有这一份)。"""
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
