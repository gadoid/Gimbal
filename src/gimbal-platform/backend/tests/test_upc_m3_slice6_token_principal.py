"""UPC M3 计划切片 6(0075)— AccessToken 问责主体 principal_id(AC-14)。

钉住(计划 §切片 6 + 验收 14):

* **0075 升级腿**:存量令牌审计条数(token.dispose)后清空(scopes
  随 CASCADE),integration_tasks / webhook_deliveries.token_id 引用
  置空;``user_id`` 直接改名 ``principal_id``(NOT NULL,FK NO ACTION,
  旧 FK 无残留)、``holder_id`` 删除、索引随列改名;``project_id`` 加
  FK RESTRICT;``ck_token_kind_shape`` 重定义 —— 两类令牌放行,错形
  (项目令牌无项目 / 个人令牌带项目 / 主体 NULL)拒绝;直接 SQL 删
  仍被引用的用户 / 项目整笔拒绝(NO ACTION / RESTRICT);downgrade
  形态还原(已清数据有损,不复活)。
* **fresh 链**:0075 整体空转(baseline 即终态),数据不动。
* **行为面**:换绑 = principal_id 改写 + 模板迁移 + **提交前**资格
  行锁复验 + 同事务严格审计一笔提交(复验失格 409 整笔回滚、审计在
  案);删用户先处置个人令牌 + 本人持有的项目令牌(strict 审计同
  事务);项目删除最小闭环 = 撤引用(pending 投递置 failed)→ 删全
  部令牌行 → strict 审计同事务 → 删项目,``project.deleted`` 维持
  提交后语义;审计失败注入整笔回滚(项目 / 令牌 / 审计全回位)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.access_token import AccessToken
from sqlalchemy import select, text, update

from .helpers import mk_normal_project, role_headers
from .test_migrations import _cfg, _head, _revision, _upgrade_to, temp_schema

_SHAPE_0074 = (
    "(kind = 'personal' AND user_id IS NOT NULL AND project_id IS NULL)"
    " OR (kind = 'project' AND user_id IS NULL AND project_id IS NOT NULL)")


def _to_0074_token_shape(eng) -> None:
    """create_all 是当前终态(principal_id / 无 holder / 双 FK);降形回
    0074 时代(= 0075 downgrade 同款 SQL),供真实 0075 腿重放。"""
    with eng.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens DROP CONSTRAINT"
            " IF EXISTS ck_token_kind_shape")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens DROP CONSTRAINT"
            " IF EXISTS fk_access_tokens_project")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens DROP CONSTRAINT"
            " IF EXISTS fk_access_tokens_principal")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens ALTER COLUMN principal_id"
            " DROP NOT NULL")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens RENAME COLUMN principal_id"
            " TO user_id")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens ADD CONSTRAINT"
            " access_tokens_user_id_fkey FOREIGN KEY (user_id)"
            " REFERENCES users(id) ON DELETE CASCADE")
        conn.exec_driver_sql(
            "ALTER TABLE access_tokens ADD COLUMN holder_id INTEGER"
            " REFERENCES users(id) ON DELETE SET NULL")
        conn.exec_driver_sql(
            "ALTER INDEX IF EXISTS ix_access_tokens_principal RENAME TO"
            " ix_access_tokens_user")
        conn.exec_driver_sql(
            f"ALTER TABLE access_tokens ADD CONSTRAINT ck_token_kind_shape"
            f" CHECK ({_SHAPE_0074})")


def _seed_0074_era(eng) -> dict:
    """0074 时代造数:两用户 / 一普通项目 / 个人 + 项目令牌 / 范围行 /
    注册模板 / pending 投递 —— 0075 后引用置空、行清空可逐一对账。"""
    import uuid

    with eng.begin() as conn:
        conn.execute(text(
            "INSERT INTO environments (name, description, is_default,"
            " created_at, updated_at)"
            " VALUES ('s6-env', '', true, now(), now())"))
        env = conn.execute(text(
            "SELECT id FROM environments WHERE name = 's6-env'")).scalar_one()
        conn.execute(text(
            "INSERT INTO service_identities (alias_name, base_service,"
            " env_id, created_at, updated_at)"
            " VALUES ('s6-alias', 's6-svc', :e, now(), now())"), {"e": env})
        for name in ("s6_u1", "s6_u2", "s6_u3"):
            conn.execute(text(
                "INSERT INTO users (username, display_name, password_hash,"
                " role, is_active, is_system, created_at, updated_at)"
                f" VALUES ('{name}', '{name}', 'x', 'user', true, false,"
                " now(), now())"))
            uid = conn.execute(text(
                f"SELECT id FROM users WHERE username = '{name}'"
            )).scalar_one()
            # 非系统用户须有默认私有空间(延迟触发器,提交时校验)
            conn.execute(text(
                "INSERT INTO projects (project_uid, name, kind,"
                " description, owner_id, is_default, status, created_at)"
                " VALUES (:pu, :nm, 'private', '', :u, true, 'active',"
                " now())"), {"pu": str(uuid.uuid4()), "nm": f"{name}-space",
                            "u": uid})
        u1 = conn.execute(text(
            "SELECT id FROM users WHERE username = 's6_u1'")).scalar_one()
        u3 = conn.execute(text(
            "SELECT id FROM users WHERE username = 's6_u3'")).scalar_one()
        conn.execute(text(
            "INSERT INTO projects (project_uid, name, kind, description,"
            " owner_id, is_default, status, created_at)"
            " VALUES (:u, 's6-p', 'normal', '', NULL, false, 'active',"
            " now())"), {"u": str(uuid.uuid4())})
        p1 = conn.execute(text(
            "SELECT id FROM projects WHERE name = 's6-p'")).scalar_one()
        # 活跃 normal ≥1 有效 admin(延迟约束触发器,提交时钉死)
        conn.execute(text(
            "INSERT INTO project_members (project_id, user_id, role,"
            " added_at) VALUES (:p, :u, 'admin', now())"), {"p": p1,
                                                           "u": u1})
        conn.execute(text(
            "INSERT INTO access_tokens (user_id, kind, name, token_hash,"
            " token_hint, expires_at) VALUES"
            " (:u, 'personal', 't-personal', 'hs6a', 'x', now()"
            " + interval '10 days')"), {"u": u1})
        conn.execute(text(
            "INSERT INTO access_tokens (user_id, kind, name, token_hash,"
            " token_hint, expires_at, project_id, holder_id) VALUES"
            " (NULL, 'project', 't-project', 'hs6b', 'x', now()"
            " + interval '10 days', :p, :u)"), {"p": p1, "u": u1})
        conn.execute(text(
            "INSERT INTO access_token_scopes (token_id, alias_name)"
            " SELECT id, 's6-alias' FROM access_tokens"
            " WHERE name = 't-personal'"))
        conn.execute(text(
            "INSERT INTO integration_tasks (name, owner_id, token_id,"
            " target_type, target_system, trigger_cron, result_policy,"
            " card_template, output_mapping, state_mapping, created_at,"
            " updated_at) VALUES ('tpl-s6', :u, (SELECT id FROM"
            " access_tokens WHERE name = 't-project'), 'scenario', '',"
            " '*/5 * * * *', 'latest', 'status', '{}'::jsonb,"
            " '{}'::jsonb, now(), now())"), {"u": u1})
        conn.execute(text(
            "INSERT INTO webhook_deliveries (token_id, token_name,"
            " event_type, url, body, status, attempts)"
            " SELECT id, 't-project', 'integration.run_finished',"
            " 'http://cb', '{}', 'pending', 0 FROM access_tokens"
            " WHERE name = 't-project'"))
        # u3:专供 NO ACTION 整笔拒绝腿(无其他引用)
        conn.execute(text(
            "INSERT INTO access_tokens (user_id, kind, name, token_hash,"
            " token_hint, expires_at) VALUES"
            f" ({u3}, 'personal', 't-u3', 'hs6c', 'x', now()"
            " + interval '10 days')"))
    return {}


# ── A. 0075 升级腿(0074 形存量 fixture)───────────────────────────
def test_migration_0075_purge_rekey_and_constraints():
    """存量令牌:审计条数 → 清空(引用置空);改名 / 删列 / 约束 /
    索引重定义;两类令牌放行、错形拒绝;NO ACTION / RESTRICT 整笔拒绝;
    downgrade 形态还原。"""
    from sqlalchemy import create_engine, inspect

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0074_carry_value_jsonb")
        eng = create_engine(sync_url)
        try:
            _to_0074_token_shape(eng)
            _seed_0074_era(eng)
        finally:
            eng.dispose()

        from alembic import command
        command.upgrade(_cfg(sync_url), "0075_token_principal")
        assert _revision(sync_url) == "0075_token_principal"

        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                # ① 存量清空 + 引用置空 + 审计条数在案
                assert conn.execute(text(
                    "SELECT count(*) FROM access_tokens")).scalar() == 0
                assert conn.execute(text(
                    "SELECT count(*) FROM access_token_scopes")).scalar() == 0
                assert conn.execute(text(
                    "SELECT token_id FROM integration_tasks"
                    " WHERE name = 'tpl-s6'")).scalar() is None
                assert conn.execute(text(
                    "SELECT token_id FROM webhook_deliveries"
                    " WHERE token_name = 't-project'")).scalar() is None
                audit = conn.execute(text(
                    "SELECT action, detail FROM audit_logs"
                    " WHERE action = 'token.dispose'"
                    " AND resource_type = 'access_token'")).all()
                assert len(audit) == 1
                assert audit[0][1]["count"] == 3       # 两类令牌 + u3
            insp = inspect(eng)
            cols = {c["name"] for c in insp.get_columns("access_tokens")}
            # ② 无 user_id / holder_id 残留;principal NOT NULL
            assert "user_id" not in cols and "holder_id" not in cols
            assert "principal_id" in cols and "holder_pending_id" in cols
            pid_col = next(c for c in insp.get_columns("access_tokens")
                           if c["name"] == "principal_id")
            assert pid_col["nullable"] is False
            # ③ FK:NO ACTION(删用户先处置)/ RESTRICT(删项目先处置);
            #    反射把动作收在 options 子字典里(NO ACTION 是默认值,缺席)
            def _del(table, col):
                for fk in insp.get_foreign_keys(table):
                    if fk["constrained_columns"] == [col]:
                        return (fk["referred_table"],
                                (fk.get("options") or {}).get("ondelete"))
                return None
            assert _del("access_tokens", "principal_id") == ("users", None)
            assert _del("access_tokens", "project_id") == ("projects",
                                                           "RESTRICT")
            assert _del("access_tokens", "user_id") is None
            assert not any("user_id" in (fk["name"] or "")
                           for fk in insp.get_foreign_keys("access_tokens"))
            # ④ 索引随列改名
            idx = {i["name"] for i in insp.get_indexes("access_tokens")}
            assert "ix_access_tokens_principal" in idx
            assert "ix_access_tokens_user" not in idx
        finally:
            eng.dispose()

        # ⑤ 形状约束与 FK 动作(独立连接,失败即回滚)
        import sqlalchemy.exc as _exc
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                u1 = conn.execute(text(
                    "SELECT id FROM users WHERE username='s6_u1'")).scalar_one()
                u2 = conn.execute(text(
                    "SELECT id FROM users WHERE username='s6_u2'")).scalar_one()
                u3 = conn.execute(text(
                    "SELECT id FROM users WHERE username='s6_u3'")).scalar_one()
                p1 = conn.execute(text(
                    "SELECT id FROM projects WHERE name='s6-p'")).scalar_one()
                conn.execute(text(
                    "SET CONSTRAINTS ALL IMMEDIATE"))
                # 两类令牌都放行
                conn.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at) VALUES"
                    " (:u, 'personal', 'np', 'hs6p', 'x', now())"),
                    {"u": u1})
                conn.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at, project_id)"
                    " VALUES (:u, 'project', 'pj', 'hs6q', 'x', now(), :p)"),
                    {"u": u2, "p": p1})
                # u3 重建一张(0075 形)供 NO ACTION 腿用:升级已把存量
                # 全数清空,拒绝腿必须用新造行
                conn.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at) VALUES"
                    " (:u, 'personal', 'np3', 'hs6x', 'x', now())"),
                    {"u": u3})
            with pytest.raises(_exc.IntegrityError), eng.begin() as c2:
                # 错形:项目令牌无项目 → CHECK 拒
                c2.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at) VALUES"
                    " (:u, 'project', 'bad1', 'hs6r', 'x', now())"),
                    {"u": u2})
            with pytest.raises(_exc.IntegrityError), eng.begin() as c3:
                # 错形:个人令牌带项目 → CHECK 拒
                c3.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at, project_id)"
                    " VALUES (:u, 'personal', 'bad2', 'hs6s', 'x',"
                    " now(), :p)"), {"u": u2, "p": p1})
            with pytest.raises(_exc.IntegrityError), eng.begin() as c4:
                # 错形:主体 NULL → NOT NULL 拒
                c4.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at, project_id)"
                    " VALUES (NULL, 'project', 'bad3', 'hs6t', 'x',"
                    " now(), :p)"), {"p": p1})
            with pytest.raises(_exc.IntegrityError), eng.begin() as c5:
                # project FK RESTRICT:令牌仍在,直接 SQL 删项目整笔拒绝
                c5.execute(text("DELETE FROM projects WHERE id = :p"),
                           {"p": p1})
            with pytest.raises(_exc.IntegrityError), eng.begin() as c6:
                # principal FK NO ACTION:u3 私有容器已先处置(§13),
                # 残留唯一引用 = 名下令牌,直接 SQL 删用户整笔拒绝
                # (旧 CASCADE 会先级联删令牌、约束检查不到任何行)
                c6.execute(text(
                    "DELETE FROM projects WHERE kind = 'private'"
                    " AND owner_id = :u"), {"u": u3})
                c6.execute(text("DELETE FROM users WHERE id = :u"), {"u": u3})
            with eng.begin() as c7:
                # 先处置令牌,再删用户 / 项目 —— 全链贯通
                c7.execute(text(
                    "DELETE FROM access_tokens WHERE principal_id = :u"),
                    {"u": u3})
                c7.execute(text(
                    "DELETE FROM projects WHERE kind = 'private'"
                    " AND owner_id = :u"), {"u": u3})
                c7.execute(text("DELETE FROM users WHERE id = :u"), {"u": u3})
                c7.execute(text(
                    "DELETE FROM access_tokens WHERE project_id = :p"),
                    {"p": p1})
                c7.execute(text(
                    "DELETE FROM integration_tasks WHERE name = 'tpl-s6'"))
                c7.execute(text("DELETE FROM projects WHERE id = :p"),
                           {"p": p1})
        finally:
            eng.dispose()

        # ⑥ downgrade:形态还原(已清数据有损,不复活)
        command.downgrade(_cfg(sync_url), "0074_carry_value_jsonb")
        eng = create_engine(sync_url)
        try:
            insp = inspect(eng)
            cols = {c["name"] for c in insp.get_columns("access_tokens")}
            assert {"user_id", "holder_id"} <= cols
            assert "principal_id" not in cols
            ucol = next(c for c in insp.get_columns("access_tokens")
                        if c["name"] == "user_id")
            assert ucol["nullable"] is True
            idx = {i["name"] for i in insp.get_indexes("access_tokens")}
            assert "ix_access_tokens_user" in idx
            u1 = None
            with eng.begin() as conn:
                u1 = conn.execute(text(
                    "SELECT id FROM users WHERE username='s6_u1'")).scalar()
                conn.execute(text(
                    "INSERT INTO access_tokens (user_id, kind, name,"
                    " token_hash, token_hint, expires_at) VALUES"
                    " (:u, 'personal', 'back', 'hs6u', 'x', now())"),
                    {"u": u1})
            import sqlalchemy.exc as _exc2
            with pytest.raises(_exc2.IntegrityError), eng.begin() as c2:
                # 旧 CHECK 还位:项目令牌带属主 → 拒
                c2.execute(text(
                    "INSERT INTO access_tokens (user_id, kind, name,"
                    " token_hash, token_hint, expires_at, project_id)"
                    f" VALUES ({u1}, 'project', 'bad4', 'hs6v', 'x',"
                    " now(), 424242)"))
        finally:
            eng.dispose()


def test_0075_fresh_chain_noop():
    """fresh 链(baseline create_all = 模型形态):stamp 0074 升 head,
    0075 整体空转 —— 形态不变、数据不动。"""
    from alembic import command
    from sqlalchemy import create_engine, inspect

    with temp_schema() as (_schema, sync_url):
        command.upgrade(_cfg(sync_url), "0001_baseline")
        command.stamp(_cfg(sync_url), "0074_carry_value_jsonb")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO users (username, display_name,"
                    " password_hash, role, is_active, is_system,"
                    " created_at, updated_at) VALUES ('s6f', 's6f', 'x',"
                    " 'user', true, false, now(), now())"))
                conn.execute(text(
                    "INSERT INTO access_tokens (principal_id, kind, name,"
                    " token_hash, token_hint, expires_at) SELECT id,"
                    " 'personal', 'fresh', 'hs6w', 'x', now() FROM users"
                    " WHERE username = 's6f'"))
        finally:
            eng.dispose()
        command.upgrade(_cfg(sync_url), "head")
        # 0076/0077 起 fresh 链 head 依次推进(项目删除进度表、M5 形状
        # 收敛……);本测的空转点仍看 0075:fresh baseline 即终态,数据
        # 不动、不写迁移审计。链头取计算值,新迁移加入后不过期
        assert _revision(sync_url) == _head()
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                # 数据不动(fresh 库无存量可清,也不写迁移审计)
                assert conn.execute(text(
                    "SELECT count(*) FROM access_tokens")).scalar() == 1
                assert conn.execute(text(
                    "SELECT count(*) FROM audit_logs WHERE action ="
                    " 'token.dispose'")).scalar() == 0
                # 0076 空 腿:fresh baseline 已按模型建进度表,迁移守卫空转
                insp2 = inspect(conn)
                assert insp2.has_table("project_disposal_steps")
            insp = inspect(eng)
            cols = {c["name"] for c in insp.get_columns("access_tokens")}
            assert "principal_id" in cols and "holder_id" not in cols
        finally:
            eng.dispose()


# ── B. 行为面(client)────────────────────────────────────────────
async def _issue_ptoken(client, h, pid: int, **body) -> tuple[int, str]:
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                          json={"name": "s6-t", **body})
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


class TestRebind:
    async def test_rebind_immediate_with_strict_same_tx_audit(
            self, client):
        """换给自己立即生效:principalId 改写 + 同事务严格审计在案。"""
        h_a = await role_headers(client, "s6_ra", role="user")
        h_b = await role_headers(client, "s6_rb", role="user")
        pid = await mk_normal_project("s6-rb", members={
            "s6_ra": "admin", "s6_rb": "admin"})
        tid, _plain = await _issue_ptoken(client, h_a, pid)
        uid_a = await _uid_of("s6_ra")
        uid_b = await _uid_of("s6_rb")
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            before = (await db.execute(select(AuditLog.id).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid),
                AuditLog.detail["op"].as_string() == "holder",
            ))).scalars().all()
        async with db_module.SessionLocal() as db:
            tok = await db.get(AccessToken, tid)
            assert tok.principal_id == uid_a       # 签发缺省 = 发起人
        r = await client.put(f"/api/projects/{pid}/tokens/{tid}/holder",
                             headers=h_b, json={"userId": uid_b})
        assert r.status_code == 200, r.text
        assert r.json()["principalId"] == uid_b
        assert r.json()["pending"] is False
        async with db_module.SessionLocal() as db:
            tok = await db.get(AccessToken, tid)
            assert tok.principal_id == uid_b
            after = (await db.execute(select(AuditLog).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid),
                AuditLog.detail["op"].as_string() == "holder",
                AuditLog.detail["toPrincipal"].as_string()
                == str(uid_b),
            ).order_by(AuditLog.id))).scalars().all()
        assert len(after) == len(before) + 1
        hit = after[-1]
        assert hit.detail["fromPrincipal"] == uid_a

    async def test_rebind_precommit_recheck_rejects_and_rolls_back(
            self, client, monkeypatch):
        """提交前资格复验:迁移钩子里失格(降级)→ 409,principal 改写 /
        模板迁移 / 审计整笔回滚,零部分写入。

        失格走请求自己的会话(同一事务)。写点锁内重验之后,换负责人从过门
        起持有项目行与本人成员行的锁(换给自己:新负责人就是操作者),另一
        事务的降级提交不进来 —— 只会排队等这笔记完;入口预检之后、提交之前
        还能失格的,只剩同一事务里的改写。"""
        from app.services import integration_runner as ir

        h_a = await role_headers(client, "s6_rc", role="user")
        h_b = await role_headers(client, "s6_rd", role="user")
        pid = await mk_normal_project("s6-rd", members={
            "s6_rc": "admin", "s6_rd": "admin"})
        tid, _plain = await _issue_ptoken(client, h_a, pid)
        uid_a, uid_b = await _uid_of("s6_rc"), await _uid_of("s6_rd")

        from app.models.project import ProjectMember

        async def _demote_midflight(db, token_id, new_holder):
            # 注入「复验前失格先赢」:迁移钩子返回前把新负责人降级
            await db.execute(update(ProjectMember).where(
                ProjectMember.project_id == pid,
                ProjectMember.user_id == new_holder).values(
                role=ProjectMember.ROLE_MEMBER))

        monkeypatch.setattr(ir, "rebind_token_templates",
                            _demote_midflight)
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            audits_before = (await db.execute(select(AuditLog.id).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid)))).scalars().all()
        r = await client.put(f"/api/projects/{pid}/tokens/{tid}/holder",
                             headers=h_b, json={"userId": uid_b})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "holder_not_project_admin"
        async with db_module.SessionLocal() as db:
            tok = await db.get(AccessToken, tid)
            assert tok.principal_id == uid_a       # 改写已回滚
            assert tok.holder_pending_id is None
            m = (await db.execute(select(ProjectMember.role).where(
                ProjectMember.project_id == pid,
                ProjectMember.user_id == uid_b))).scalar_one()
            assert m == ProjectMember.ROLE_ADMIN     # 同事务的降级随整笔回滚
            audits_after = (await db.execute(select(AuditLog.id).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid)))).scalars().all()
        assert audits_after == audits_before       # 审计零行


async def _uid_of(username: str) -> int:
    from app.models.user import User
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


class TestDisposal:
    async def test_delete_user_disposes_personal_and_held_project_tokens(
            self, client):
        """删用户先处置:个人令牌 + 本人持有的项目令牌一并删行,strict
        处置审计同事务在案;pending 投递显式 failed(token_deleted)。"""
        h_admin = await role_headers(client, "s6_da", role="super_admin")
        h_b = await role_headers(client, "s6_db", role="user")
        await role_headers(client, "s6_dc", role="user")
        pid = await mk_normal_project("s6-dp", members={
            "s6_db": "admin", "s6_dc": "admin"})   # 双管理员防 sole-admin 闸
        # b 的个人令牌(API 签发)
        r = await client.post("/api/access-tokens", headers=h_b,
                              json={"name": "s6-personal"})
        assert r.status_code == 201, r.text
        ptid = r.json()["id"]
        # b 持有的项目令牌(负责人缺省 = 发起人)
        ptid2, _plain = await _issue_ptoken(client, h_b, pid)
        # pending 投递挂个人令牌上
        async with db_module.SessionLocal() as db:
            from app.models.webhook_delivery import WebhookDelivery
            _d = WebhookDelivery(token_id=ptid, token_name="s6-personal",
                                 event_type="execution.finished",
                                 url="http://cb", body="{}",
                                 status="pending", attempts=0)
            db.add(_d)
            await db.commit()
            del_did = _d.id
        uid_b = await _uid_of("s6_db")
        r = await client.delete(f"/api/users/{uid_b}", headers=h_admin)
        assert r.status_code == 204, r.text
        async with db_module.SessionLocal() as db:
            assert await db.get(AccessToken, ptid) is None
            assert await db.get(AccessToken, ptid2) is None   # 项目令牌同处置
            from app.models.permission import AuditLog
            from app.models.webhook_delivery import WebhookDelivery
            disp = (await db.execute(select(AuditLog).where(
                AuditLog.action == "token.dispose",
                AuditLog.resource_type == "user",
                AuditLog.resource_id == str(uid_b)))).scalars().all()
            assert len(disp) == 1
            assert disp[0].detail["count"] == 2
            kinds = sorted(t["kind"] for t in disp[0].detail["tokens"])
            assert kinds == ["personal", "project"]
            # 投递台账保留(token_id FK SET NULL),显式 failed
            d = await db.get(WebhookDelivery, del_did)
            assert d.token_id is None
            assert d.status == "failed" and d.last_error == "token_deleted"

    async def test_project_delete_minimal_loop(self, client):
        """项目删除最小闭环:撤引用(pending 投递 failed)→ 删全部令牌
        行 → token.dispose 严格审计同事务 → 删项目 → project.deleted
        提交后审计。"""
        h_del = await role_headers(client, "s6_pa", role="admin")
        pid = await mk_normal_project("s6-pp", members={"s6_pa": "admin"})
        tid, _plain = await _issue_ptoken(client, h_del, pid)
        async with db_module.SessionLocal() as db:
            from app.models.webhook_delivery import WebhookDelivery
            _d = WebhookDelivery(token_id=tid, token_name="s6-t",
                                 event_type="integration.run_finished",
                                 url="http://cb", body="{}",
                                 status="pending", attempts=0)
            db.add(_d)
            await db.commit()
            del_did = _d.id
        r = await client.delete(f"/api/projects/{pid}", headers=h_del)
        assert r.status_code == 204, r.text
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            assert await db.get(AccessToken, tid) is None       # 行已删
            from app.models.project import Project
            assert await db.get(Project, pid) is None
            from app.models.webhook_delivery import WebhookDelivery
            d = await db.get(WebhookDelivery, del_did)
            assert d.token_id is None                # 引用 SET NULL 留台账
            assert d.status == "failed" and d.last_error == "token_deleted"
            disp = (await db.execute(select(AuditLog).where(
                AuditLog.action == "token.dispose",
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid)))).scalars().all()
            assert len(disp) == 1 and disp[0].detail["count"] == 1
            assert disp[0].detail["tokens"][0]["id"] == tid
            gone = (await db.execute(select(AuditLog).where(
                AuditLog.action == "project.deleted",
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid)))).scalars().all()
            assert len(gone) == 1                                # 提交后在案

    async def test_project_delete_audit_failure_rolls_back_everything(
            self, client, monkeypatch):
        """0076 管线口径重写:注入审计失败(dispose 步 db.add 塞入非
        ORM 对象 → 抛)→ dispose 步整笔回滚:令牌/投递回位、dispose
        审计缺席,断点留在进度行;入口已提交(deleting),修复注入后
        advance 按实态续跑 → 物理删除 + token.dispose/project.disposal/
        project.deleted 补账。"""
        import app.models.permission as perm_mod

        h_del = await role_headers(client, "s6_pf", role="admin")
        pid = await mk_normal_project("s6-pf", members={"s6_pf": "admin"})
        tid, _plain = await _issue_ptoken(client, h_del, pid)

        class _NotMapped:       # 非 ORM 对象:flush 必炸(UnmappedInstance)
            def __init__(self, **kw):
                self.kw = kw

        real_audit = perm_mod.AuditLog

        class _SelectivelyBroken:
            """入口/管线审计照常走真类;仅 token.dispose 处置审计给非
            ORM 对象 —— dispose 步 strict flush 必炸(精准注入点)。"""

            def __new__(cls, **kw):
                if kw.get("action") == "token.dispose":
                    return _NotMapped(**kw)
                return real_audit(**kw)

        monkeypatch.setattr(perm_mod, "AuditLog", _SelectivelyBroken)
        # 入口(模块级绑定的 AuditLog)不受补丁影响 → 204;内联推进的
        # dispose 步(函数内取补丁类)炸 → 端点吞为断点日志,worker 语义
        r = await client.delete(f"/api/projects/{pid}", headers=h_del)
        assert r.status_code == 204
        async with db_module.SessionLocal() as db:
            from app.models.project import Project
            from app.models.project_disposal import ProjectDisposalStep
            from app.models.webhook_delivery import WebhookDelivery
            proj = await db.get(Project, pid)
            assert proj is not None                    # 项目在(管线中)
            assert proj.status == "deleting"           # 入口事实;dispose 未及置败
            tok = await db.get(AccessToken, tid)
            assert tok is not None                     # 令牌回位(处置整笔回滚)
            n_del = (await db.execute(select(WebhookDelivery.token_id)
                                      .where(WebhookDelivery.token_id == tid)
                                      )).scalars().all()
            assert n_del == []      # 本用例未挂投递,占位防误配
            # 审计查询用补丁前留存的真类(monkeypatch 仍生效中)
            quiesce_actions = (await db.execute(select(real_audit.action)
                .where(real_audit.resource_type == "project",
                       real_audit.resource_id == str(pid),
                       real_audit.action.in_(("token.dispose",
                                              "project.deleted",
                                              "project.disposal")))
                )).scalars().all()
            # quiesce 步已成功在案(project.disposal);dispose 审计缺席
            assert quiesce_actions == ["project.disposal"]
            # 入口审计走模块级真类:project.delete_started 已在案
            n_started = (await db.execute(select(real_audit.id).where(
                real_audit.resource_type == "project",
                real_audit.resource_id == str(pid),
                real_audit.action == "project.delete_started",
            ))).scalars().all()
            assert len(n_started) == 1
            n_steps = (await db.execute(select(ProjectDisposalStep)
                                        .where(ProjectDisposalStep.project_id == pid)
                                        )).scalars().all()
            assert sorted(s.step for s in n_steps) == ["dispose", "quiesce",
                                                       "verify"]
        # 修复注入 → 实态续跑(advance 幂等重入):物理删除 + 补账
        monkeypatch.setattr(perm_mod, "AuditLog", real_audit)
        from app.services.project_disposal import advance_project
        st = await advance_project(db_module.SessionLocal, pid)
        assert st == "deleted"
        async with db_module.SessionLocal() as db:
            from app.models.project import Project
            assert await db.get(Project, pid) is None
            actions = (await db.execute(select(real_audit.action).where(
                real_audit.resource_type == "project",
                real_audit.resource_id == str(pid),
                real_audit.action.in_(("token.dispose", "project.disposal",
                                       "project.deleted")),
            ))).scalars().all()
            # quiesce/dispose 两条管线审计 + token.dispose + 主审计
            assert sorted(actions) == ["project.deleted", "project.disposal",
                                       "project.disposal", "token.dispose"]
