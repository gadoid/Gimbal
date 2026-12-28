"""0085 集成订阅的确认记录与负责人变化:存量路径终态 ↔ 模型形态(第五步 5-6,P14)。

钉住四件事:

* **存量形态上 upgrade 加三列、不回填不改行**:`integration_subscriptions` 没有
  ``consent_blocks`` / ``holder_prev_id`` / ``holder_moved_at``(0084 真实存量路径
  终态),stamp 0084 后升 head —— 三列可空、无库默认(``compare_server_default``
  口径比对 0 差异);存量订阅行三列都是 NULL(**未记录**,旧记录不拿现值补),
  同意指纹与确认时刻原样;
* **downgrade 对称**(确认记录与换绑留痕随之丢失)再升回:列回来、值不复原;
* **fresh 链空转**:baseline create_all 即模型形态(列天然就位),stamp 0084 再升
  head 不撞「已存在」、形状不变。

真实快照路径的把守在 ``scripts/check_migration_drift.py``,不在这里。
"""
from __future__ import annotations

from alembic import command
from sqlalchemy import create_engine, inspect, text

from .test_migration_0080_server_defaults import _default_diffs
from .test_migrations import _cfg, _head, _revision, temp_schema

REV = "0085_integration_consent_blocks"
PREV = "0084_access_token_allow_adhoc"
NEW_COLUMNS = ("consent_blocks", "holder_prev_id", "holder_moved_at")


def _to_0084_shape(conn) -> None:
    """模型形态 → 0084 存量路径终态(0085 升级腿的输入)。"""
    for name in NEW_COLUMNS:
        conn.exec_driver_sql(
            f"ALTER TABLE integration_subscriptions DROP COLUMN {name}")


def _seed_legacy_rows(conn) -> tuple[int, int]:
    """0084 时代的存量:一个用户、他名下一个集成模板与一条已确认的订阅
    (那时指纹只有一个整份的 sha256,没有分块记录,也没换绑过负责人)。
    返回 (模板 id, 订阅 id)。"""
    conn.execute(text(
        "INSERT INTO users (username, display_name, password_hash,"
        " role, is_active, is_system)"
        " VALUES ('legacy_u85', '旧用户', 'x', 'user', true, false)"))
    uid = conn.execute(text(
        "SELECT id FROM users WHERE username = 'legacy_u85'")).scalar_one()
    conn.execute(text(
        "INSERT INTO integration_tasks (name, owner_id, target_type,"
        " scenario_id, trigger_cron, result_policy, target_system,"
        " card_template, output_mapping, state_mapping)"
        " VALUES ('tpl-85', :u, 'scenario', 'sc-85', '*/5 * * * *',"
        " 'latest', '', 'status', '{}'::jsonb, '{}'::jsonb)"), {"u": uid})
    tid = conn.execute(text(
        "SELECT id FROM integration_tasks WHERE name = 'tpl-85'")).scalar_one()
    conn.execute(text(
        "INSERT INTO integration_subscriptions (template_id, holder_id,"
        " trigger_cron, result_policy, target_system, output_mapping,"
        " state_mapping, scheme_choice, consent_fingerprint, consented_at,"
        " enabled, next_run_at, state, paused_reason, last_error,"
        " last_outputs, state_vars, fail_streak, run_status, check_status,"
        " check_message, check_notified_status)"
        " VALUES (:t, :u, '*/5 * * * *', 'latest', '', '{}'::jsonb,"
        " '{}'::jsonb, 'default', 'fp85-legacy', now(), true, now(),"
        " 'idle', '', '', '{}'::jsonb, '{}'::jsonb, 0, '', '', '', '')"),
        {"t": tid, "u": uid})
    sid = conn.execute(text(
        "SELECT id FROM integration_subscriptions WHERE template_id = :t"
    ), {"t": tid}).scalar_one()
    return tid, sid


def _shape(eng) -> set[str]:
    insp = inspect(eng)
    return {c["name"] for c in insp.get_columns("integration_subscriptions")}


def _row(eng, sub_id: int) -> dict:
    """订阅行上与 0085 相关的几列(列不在 = None)。"""
    with eng.connect() as c:
        cols = {col["name"] for col in inspect(c).get_columns(
            "integration_subscriptions")}
        wanted = [x for x in ("consent_fingerprint", "consented_at",
                              *NEW_COLUMNS) if x in cols]
        row = c.execute(text(
            "SELECT " + ", ".join(wanted)
            + " FROM integration_subscriptions WHERE id = :s"), {"s": sub_id}).one()
        return dict(zip(wanted, row, strict=True))


def test_0085_legacy_shape_converges_to_model_without_backfill():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            model_shape = _shape(eng)
            with eng.begin() as conn:
                _to_0084_shape(conn)
                _tid, sid = _seed_legacy_rows(conn)
            assert _shape(eng) == model_shape - set(NEW_COLUMNS)

            # 0084 → head:0085 真实执行
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            assert _shape(eng) == model_shape
            with eng.connect() as conn:
                cols = {c["name"]: c for c in inspect(conn).get_columns(
                    "integration_subscriptions")}
                for name in NEW_COLUMNS:
                    assert cols[name]["nullable"] is True, name
                assert str(cols["consent_blocks"]["type"]).upper() == "JSONB"
                assert _default_diffs(conn) == []
            # 不回填不改行:存量订阅三列都是 NULL,指纹与确认时刻原样
            row = _row(eng, sid)
            assert row["consent_fingerprint"] == "fp85-legacy"
            assert row["consented_at"] is not None
            assert all(row[name] is None for name in NEW_COLUMNS)
        finally:
            eng.dispose()


def test_0085_downgrade_is_symmetric_and_reupgrade_does_not_restore_values():
    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                _to_0084_shape(conn)
                _tid, sid = _seed_legacy_rows(conn)
            command.stamp(_cfg(sync_url), PREV)
            command.upgrade(_cfg(sync_url), "head")
            # 升级后有人重新确认了、令牌也换绑过负责人
            with eng.begin() as conn:
                conn.execute(text(
                    "UPDATE integration_subscriptions SET consent_blocks ="
                    " jsonb_build_object('v', 1), holder_prev_id = 7,"
                    " holder_moved_at = now() WHERE id = :s"), {"s": sid})
            row = _row(eng, sid)
            assert row["consent_blocks"] == {"v": 1} and row["holder_prev_id"] == 7

            # downgrade 对称:三列没了,降回 0084;记录随之丢失
            command.downgrade(_cfg(sync_url), PREV)
            assert _revision(sync_url) == PREV
            assert not (set(NEW_COLUMNS) & _shape(eng))
            row = _row(eng, sid)
            assert set(row) == {"consent_fingerprint", "consented_at"}
            assert row["consent_fingerprint"] == "fp85-legacy"

            # 再升回:列回来,值不复原(未记录)
            command.upgrade(_cfg(sync_url), "head")
            assert _revision(sync_url) == _head()
            row = _row(eng, sid)
            assert all(row[name] is None for name in NEW_COLUMNS)
        finally:
            eng.dispose()


def test_0085_fresh_chain_noop():
    """fresh 链:baseline create_all 即模型形态(列天然就位),stamp 0084 再升
    head —— 三次加列被存在性守卫空转,形状不变。"""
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
