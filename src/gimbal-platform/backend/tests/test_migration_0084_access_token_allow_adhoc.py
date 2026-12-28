"""0084 访问令牌的临时调用授予位:存量路径终态 ↔ 模型形态(第五步 5-1,Q07)。

钉住四件事:

* **存量形态上 upgrade 加列并回填**:`access_tokens` 没有 ``allow_adhoc``
  (0083 真实存量路径终态),stamp 0083 后升 head —— NOT NULL、库默认 false、
  ``compare_server_default`` 口径比对 0 差异;存量**个人令牌回填 true**
  (临时调用此前只对个人令牌开放,行为不变)、**项目令牌仍是 false**(存量
  项目令牌不因此新增权限);
* **回填幂等**:再跑一遍只把个人令牌置 true,不动已授予 / 未授予的项目令牌;
* **downgrade 对称**(授予位随之丢失)再升回:列回来、个人令牌重新回填;
* **fresh 链空转**:baseline create_all 即模型形态(列天然就位),stamp 0083
  再升 head 不撞「已存在」、形状不变。

真实快照路径的把守在 ``scripts/check_migration_drift.py``,不在这里。
"""
from __future__ import annotations

from alembic import command
from sqlalchemy import create_engine, inspect, text

from .test_migration_0080_server_defaults import _default_diffs
from .test_migrations import _cfg, _head, _revision, temp_schema

REV = "0084_access_token_allow_adhoc"
PREV = "0083_exec_config_combo_refs"


def _to_0083_shape(conn) -> None:
    """模型形态 → 0083 存量路径终态(0084 升级腿的输入)。"""
    conn.exec_driver_sql("ALTER TABLE access_tokens DROP COLUMN allow_adhoc")


def _seed_legacy_rows(conn) -> None:
    """0083 时代的存量:一个用户、一个普通项目;他名下一枚个人令牌、
    一枚挂在项目上的项目令牌(那时还没有「可否临时调用」这回事)。"""
    conn.execute(text(
        "INSERT INTO users (username, display_name, password_hash,"
        " role, is_active, is_system)"
        " VALUES ('legacy_u84', '旧用户', 'x', 'user', true, false)"))
    uid = conn.execute(text(
        "SELECT id FROM users WHERE username = 'legacy_u84'")).scalar_one()
    conn.execute(text(
        "INSERT INTO projects (project_uid, name, kind, created_by,"
        " status) VALUES (gen_random_uuid(), '旧项目', 'normal', :u,"
        " 'active')"), {"u": uid})
    pid = conn.execute(text(
        "SELECT id FROM projects WHERE name = '旧项目'")).scalar_one()
    conn.execute(text(
        "INSERT INTO access_tokens (principal_id, kind, name, token_hash,"
        " token_hint, expires_at) VALUES (:u, 'personal', '个人令牌',"
        " 'h84p', 'x', now())"), {"u": uid})
    conn.execute(text(
        "INSERT INTO access_tokens (principal_id, project_id, kind, name,"
        " token_hash, token_hint, expires_at) VALUES"
        " (:u, :p, 'project', '项目令牌', 'h84q', 'x', now())"),
        {"u": uid, "p": pid})


def _grants(eng) -> dict[str, bool | None]:
    """令牌名 → 授予位(列不在 = None)。"""
    with eng.connect() as c:
        cols = {col["name"] for col in inspect(c).get_columns(
            "access_tokens")}
        if "allow_adhoc" not in cols:
            return {}
        return dict(c.execute(text(
            "SELECT name, allow_adhoc FROM access_tokens"
            " ORDER BY name")).all())


def _shape(eng) -> set[str]:
    insp = inspect(eng)
    return {c["name"] for c in insp.get_columns("access_tokens")}


def test_0084_legacy_shape_converges_to_model_and_backfills():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            # baseline create_all = 模型形态:记下来,迁移跑完与之逐项比对
            model_shape = _shape(eng)
            with eng.begin() as conn:
                _to_0083_shape(conn)
                _seed_legacy_rows(conn)
            assert _grants(eng) == {}

            # 0083 → head:0084 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                col = {c["name"]: c for c in inspect(conn).get_columns(
                    "access_tokens")}["allow_adhoc"]
                assert col["nullable"] is False
                assert _default_diffs(conn) == []
            # 回填:个人 true(行为不变)、项目 false(不新增权限)
            assert _grants(eng) == {"个人令牌": True, "项目令牌": False}
        finally:
            eng.dispose()


def test_0084_downgrade_is_symmetric_and_reupgrade_backfills_again():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0083_shape(conn)
                _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            # 升级后有人把项目令牌显式授予了
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE access_tokens SET allow_adhoc = true"
                    " WHERE name = '项目令牌'"))
            assert _grants(eng) == {"个人令牌": True, "项目令牌": True}

            # downgrade 对称:列没了,降回 0083;授予位随之丢失
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            assert _grants(eng) == {}
            # 令牌行本身还在
            with eng.connect() as c:
                assert c.execute(text(
                    "SELECT count(*) FROM access_tokens")).scalar_one() == 2

            # 再升回:列回来,个人令牌重新回填;项目令牌回到缺省(降级丢了的
            # 授予不复原 —— 要重新授予)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _grants(eng) == {"个人令牌": True, "项目令牌": False}
        finally:
            eng.dispose()


def test_0084_fresh_chain_noop():
    """fresh 链:baseline create_all 即模型形态(列天然就位),stamp 0083 再升
    head —— 加列被存在性守卫空转、回填无行可填,形状不变。"""
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            model_shape = _shape(eng)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                assert _default_diffs(conn) == []
        finally:
            eng.dispose()
