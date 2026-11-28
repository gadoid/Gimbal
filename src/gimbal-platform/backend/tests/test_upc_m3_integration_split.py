"""0071 拆表(Integration 模板/订阅分家)升级腿验收(计划 1A+1B,验收 1)。

真实升级(≤0070 两层形态 → 0071)必须验证:
- 存量订阅与投递**不迁移**:审计条数后清空(D14),audit_logs 落
  ``integration.split_clear`` 报告行;
- 投递 FK 换绑:``fk_webhook_deliveries_subscription_id`` 落位、旧
  ``instance_id`` 列退役;
- 模板层收编:实例层 22 列退役,``revision`` 列就位且行级触发器在
  **升级后的库**上推进内容版本(同意指纹的目标身份取它);
- 订阅表建齐(空表)。

fresh 链腿与双路径结构一致性由 test_upc_dual_path 覆盖;新订阅创建/
认领/投递查询/行级鉴权的实走由 integration 测试族覆盖(0071 新契约)。
"""
from __future__ import annotations

from alembic import command
from sqlalchemy import create_engine, inspect, text

from .test_migrations import (
    _cfg,
    _upgrade_to,
    temp_schema,
)


def _seed_two_tier(conn) -> tuple[int, int, int]:
    """≤0070 时代造数:两个在职用户 + 公共项目 + 模板行 + 两个实例行
    + 两行投递(instance_id 关联)。返回 (tpl_id, inst_ids, delivery_ids)。"""
    for u in ("u71a", "u71b"):
        conn.execute(text(
            "INSERT INTO users (username, display_name, password_hash, "
            "role, is_active, is_system, created_at, updated_at) "
            "VALUES (:u, :u, 'x', 'user', true, false, now(), now())"
        ).bindparams(u=u))
    holder_ids = [conn.execute(text(
        "SELECT id FROM users WHERE username = :u"
    ).bindparams(u=u)).scalar_one() for u in ("u71a", "u71b")]
    # 容器不变量(延迟触发器):每个非系统用户须有默认私有空间
    for uid_ in holder_ids:
        conn.execute(text(
            "INSERT INTO projects (name, kind, is_default, owner_id) "
            "VALUES (:n, 'private', true, :o)"
        ).bindparams(n=f"sp-{uid_}", o=uid_))
    owner_id = holder_ids[0]
    # 公共项目全局唯一,链上已由 0040 种出 —— 直接复用
    pid = conn.execute(text(
        "SELECT id FROM projects WHERE kind = 'public'")).scalar_one()
    conn.execute(text(
        "INSERT INTO integration_tasks "
        "(name, owner_id, project_id, target_type, scenario_id, "
        " trigger_cron, result_policy, target_system, card_template, "
        " output_mapping, state_mapping) "
        "VALUES ('tpl-71', :o, :pid, 'scenario', 'sc-71', "
        "        '*/5 * * * *', 'latest', '', 'status', "
        "        '{}'::jsonb, '{}'::jsonb)"
    ).bindparams(o=owner_id, pid=pid))
    tpl_id = conn.execute(text(
        "SELECT id FROM integration_tasks WHERE name = 'tpl-71'"
    )).scalar_one()
    inst_ids = []
    for h in holder_ids:
        inst_ids.append(conn.execute(text(
            "INSERT INTO integration_tasks "
            "(name, owner_id, template_id, holder_id, target_type, "
            " trigger_cron, result_policy, target_system, card_template, "
            " state, enabled, next_run_at, output_mapping, state_mapping) "
            "VALUES ('i', :o, :t, :h, 'scenario', '*/5 * * * *', "
            "        'latest', '', 'status', 'idle', true, now(), "
            "        '{}'::jsonb, '{}'::jsonb) "
            "RETURNING id").bindparams(o=owner_id, t=tpl_id, h=h)
        ).scalar_one())
    delivery_ids = []
    for i in inst_ids:
        delivery_ids.append(conn.execute(text(
            "INSERT INTO webhook_deliveries "
            "(token_name, event_type, url, body, status, attempts) "
            "VALUES ('t', 'integration.run_finished', "
            "        'https://cb.example.local/x', '{}', 'pending', 0) "
            "RETURNING id")).scalar_one())
        # 时代形态的投递行挂实例(instance_id 由时代造形补回)
        conn.execute(text(
            "UPDATE webhook_deliveries SET instance_id = :i "
            "WHERE id = :d").bindparams(i=i, d=delivery_ids[-1]))
    return tpl_id, inst_ids, delivery_ids


def test_0071_upgrade_clears_and_rewires() -> None:
    with temp_schema() as (_schema, sync_url):
        # ≤0070 时代起点:共享链重放入口(退役表/visibility/两层实例列
        # 全套时代造形随 rev 自动补齐)
        _upgrade_to(sync_url, "0070_exec_config_owner_fk")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                # 计数不在此断言(升级后按条数审计),实例/投递 id 不回用
                tpl_id, _inst_ids, _delivery_ids = _seed_two_tier(conn)
        finally:
            eng.dispose()

        # 真实升级腿:0071 在两层形态上执行拆形
        command.upgrade(_cfg(sync_url), "0071_integration_split")

        eng = create_engine(sync_url)
        try:
            insp = inspect(eng)
            it_cols = {c["name"] for c in insp.get_columns("integration_tasks")}
            wd_cols = {c["name"]
                       for c in insp.get_columns("webhook_deliveries")}
            # ① 存量清空(不迁移,D14):实例行与投递行归零
            with eng.begin() as conn:
                inst_n = conn.execute(text(
                    "SELECT count(*) FROM integration_tasks")).scalar_one()
                del_n = conn.execute(text(
                    "SELECT count(*) FROM webhook_deliveries")).scalar_one()
                assert inst_n == 1, "模板行保留、实例行清空"
                assert del_n == 0, "投递行清空(用户重新订阅)"
                # ② 审计报告行:条数与口径
                audit = conn.execute(text(
                    "SELECT actor_name, action, detail FROM audit_logs "
                    "WHERE action = 'integration.split_clear'")).one()
                detail = audit[2]   # jsonb 由驱动解码为 dict
                assert audit[0] == "migration"
                assert detail["clearedSubscriptions"] == 2
                assert detail["clearedDeliveries"] == 2
                # ③ 订阅表就位(空表,主键自 1)
                sub_n = conn.execute(text(
                    "SELECT count(*) FROM integration_subscriptions"
                )).scalar_one()
                assert sub_n == 0
                # ④ 投递 FK 换绑:命名 FK 落位、旧列退役
                wd_fks = {fk["name"] for fk in
                          insp.get_foreign_keys("webhook_deliveries")}
            assert "fk_webhook_deliveries_subscription_id" in wd_fks
            assert "instance_id" not in wd_cols
            assert "subscription_id" in wd_cols
            # ⑤ 模板层收编:实例列退役、revision 就位
            for col in ("template_id", "holder_id", "state", "enabled",
                        "next_run_at", "consent_fingerprint",
                        "running_since", "fail_streak", "run_status",
                        "check_status", "credential_source"):
                assert col not in it_cols, f"实例列 {col} 应退役"
            assert "revision" in it_cols
            assert "source_template_id" in it_cols
            assert "source_template_version" in it_cols
            # ⑥ 内容版本触发器在升级后的库上推进(指纹目标身份取它)
            with eng.begin() as conn:
                rev0 = conn.execute(text(
                    "SELECT revision FROM integration_tasks "
                    "WHERE id = :i").bindparams(i=tpl_id)).scalar_one()
                assert rev0 == 0
                conn.execute(text(
                    "UPDATE integration_tasks SET name = 'tpl-71b' "
                    "WHERE id = :i").bindparams(i=tpl_id))
                rev1 = conn.execute(text(
                    "SELECT revision FROM integration_tasks "
                    "WHERE id = :i").bindparams(i=tpl_id)).scalar_one()
                assert rev1 == 1, "内容列变化必须推进 revision"
                # 非内容列不推进(updated_by 属审计面,不在内容列登记)
                conn.execute(text(
                    "UPDATE integration_tasks SET updated_by = 9 "
                    "WHERE id = :i").bindparams(i=tpl_id))
                rev2 = conn.execute(text(
                    "SELECT revision FROM integration_tasks "
                    "WHERE id = :i").bindparams(i=tpl_id)).scalar_one()
                assert rev2 == 1, "非内容列不得推进版本"
        finally:
            eng.dispose()
