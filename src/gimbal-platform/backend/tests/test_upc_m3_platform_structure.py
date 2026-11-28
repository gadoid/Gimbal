"""切片 3A(计划 0073,验收 11):执行平台结构与现有创建/读取调用方。

- **schema 腿**:executions 的来源/问责/项目双快照/Integration 五列/
  派发列族、快照表列族、executor_instances 与 integration_cancellation_
  outbox、composer_scenarios.revision、auth_accounts.credential_version;
  kind/project_id 改名后无旧列;scenario_id 可空。
- **库级约束逐条(直接 SQL)**:NOT NULL 五列置 NULL、缺问责快照、半截
  项目快照、非 Integration 来源携带派发列/Integration 列、无签发标记的
  unknown、accepted 缺 runId、已签发而未写实际版本的终态行、终态而仍为
  unknown,均被拒;trg_execution_once_written:签发后改写/清除 launch_id、
  改写问责快照与配置快照被拒,同值重写放行。
- **source_revision 生命周期**:冻结前 failed(precheck/timeout)、
  canceled 可空;缺版本 queued→running 与直接 done+NULL 被拒;合法
  running→done 成功;scenario/suite 创建即带实际版本(场景 revision /
  suite.rev)。
- **场景版本并发递增**:composer_scenarios.revision 触发器(payload 实
  变更 +1,同值重写/时间戳不推进,并发串行递增)。
- **凭证写服务**:内容变更同一 UPDATE 递增 credential_version;设默认、
  同值重写不推进;创建从 0 起。
- **nullable 契约**:scenario_id 可空贯穿创建/读面(非 scenario 来源恒
  NULL,无占位写入)。

升级腿(存量执行及从属行清空 + 改名 + 未决谓词)在 test_migrations
的 0073 专用用例;fresh/升级双路径结构一致性由 test_upc_dual_path 与
迁移链测试钉住。
"""
from __future__ import annotations

import asyncio

import pytest
from app.core import db as db_module
from app.models import AuthAccount, Project
from app.models.composer_scenario import ComposerScenario
from app.models.suite import Suite
from app.services import run_dispatcher
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.helpers import login_user, mk_user_with_space, register_and_login

# ── 基座 ────────────────────────────────────────────────────────


async def _mk_user_project(s, username: str = "p3a_user") -> tuple[int, int, str]:
    """直插用户(带默认私有空间)+ 普通项目(admin 成员满足布景守卫)。

    返回原语 (uid, pid, project_uid):提交后属性访问会触发隐式 IO,
    约束/触发器腿全部按值直写 SQL,不碰 ORM 实例。"""
    from tests.helpers import mk_normal_project
    uid = await mk_user_with_space(username)
    pid = await mk_normal_project(f"p3a-proj-{username}",
                                  {username: "admin"})
    p = await s.get(Project, pid)
    puid = str(p.project_uid)
    s.expunge(p)
    return uid, pid, puid


async def _mk_scenario(s, pid: int, sid: str = "sc-p3a") -> ComposerScenario:
    scen = ComposerScenario(
        scenario_id=sid, project_id=pid,
        payload={"definition": {"kind": "scenario", "scenarioId": sid,
                                "meta": {"name": sid, "module": "",
                                         "priority": 0, "system": [],
                                         "plate": {}, "tags": []},
                                "config": {}, "resource": {}, "steps": []},
                 "orchestration": {"steps": [], "resourceMeta": {}}})
    s.add(scen)
    await s.flush()
    return scen


async def _raw_exec(s, **cols) -> int:
    """绕过创建服务的直插(约束/触发器腿用):只给最小集。"""
    base = {
        "source_type": "scenario", "source_id": "sc-p3a",
        "scenario_id": "sc-p3a", "status": "queued",
        "total_runs": 1, "passed": 0, "failed": 0, "skipped": 0,
        "config_json": "{}", "scenario_name": "p3a", "owner_name": "p3a",
    }
    base.update(cols)
    keys = ",".join(base)
    marks = ",".join(f":{k}" for k in base)
    eid = (await s.execute(
        text(f"INSERT INTO executions ({keys}) VALUES ({marks}) RETURNING id"),
        base)).scalar_one()
    await s.commit()  # 立即提交:后续 _rejects 的回滚只吞掉它自己的语句
    return eid


async def _rejects(s, sql: str, params: dict | None = None) -> None:
    with pytest.raises(IntegrityError):
        await s.execute(text(sql), params or {})
    await s.rollback()


async def _ok(s, sql: str, params: dict | None = None):
    await s.execute(text(sql), params or {})
    await s.commit()


# ── schema 腿 ───────────────────────────────────────────────────


async def test_0073_schema_shape(client):
    """列族/新表/改名后无旧列;scenario_id 可空。"""
    async with db_module.SessionLocal() as s:
        def _table_cols(sync_s, table):
            insp = sa_inspect(sync_s.get_bind())
            return {c["name"]: c for c in insp.get_columns(table)}

        cols = await s.run_sync(_table_cols, "executions")
        for c in ("source_type", "source_id", "source_revision",
                  "project_id_snapshot", "project_uid_snapshot",
                  "principal_id_snapshot", "subscription_id", "template_id",
                  "template_revision", "exec_config_id", "exec_config_revision",
                  "dispatch_state", "launch_id", "executor_instance_id",
                  "executor_instance_epoch", "executor_run_id", "accepted_at",
                  "dispatch_reason"):
            assert c in cols, c
        for gone in ("kind", "project_id"):
            assert gone not in cols, gone
        # scenario_id 可空(约束族之外直接验信息形态)
        assert cols["scenario_id"]["nullable"] is True
        assert cols["source_id"]["nullable"] is False
        assert cols["principal_id_snapshot"]["nullable"] is False
        assert cols["dispatch_state"]["nullable"] is False
        # 快照表列族
        snap = await s.run_sync(_table_cols, "execution_snapshots")
        assert {"source_snapshot", "execution_context_snapshot"} <= set(snap)
        assert "snapshot" not in snap
        # 约束族与触发器(模型 + ensure 同源的落地形态)
        def _cks(sync_s):
            insp = sa_inspect(sync_s.get_bind())
            return {c["name"] for c in insp.get_check_constraints("executions")}
        cks = await s.run_sync(_cks)
        for name in ("ck_execution_source", "ck_execution_project_snapshot",
                     "ck_execution_source_revision",
                     "ck_execution_integration_columns",
                     "ck_execution_dispatch_state",
                     "ck_execution_dispatch_reason", "ck_execution_accepted",
                     "ck_execution_signing_status"):
            assert name in cks, name
        trg = (await s.execute(text(
            "SELECT tgname FROM pg_trigger WHERE tgrelid = 'executions'::regclass"
            " AND NOT tgisinternal"))).scalars().all()
        assert "trg_execution_once_written" in trg
        # 两张新表
        ei_cols = await s.run_sync(_table_cols, "executor_instances")
        assert {"instance_id", "endpoint", "auth_secret_enc",
                "platform_process", "pid", "pid_started_at", "epoch",
                "issued_count", "heartbeat_at", "lease_expires_at",
                "status"} <= set(ei_cols)
        ob_cols = await s.run_sync(_table_cols,
                                   "integration_cancellation_outbox")
        assert {"execution_id", "cancel_source", "request_snapshot",
                "attempts", "next_attempt_at", "status"} <= set(ob_cols)
        # 版本/凭证列
        assert "revision" in await s.run_sync(_table_cols,
                                              "composer_scenarios")
        assert "credential_version" in await s.run_sync(_table_cols,
                                                        "auth_accounts")


# ── 约束族逐条(直接 SQL) ────────────────────────────────────────


async def test_0073_not_null_five_columns(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s)
        await s.commit()
        eid = await _raw_exec(
            s, source_id="sc-p3a", principal_id_snapshot=uid,
            project_id_snapshot=pid,
            project_uid_snapshot=puid)
        for col in ("status", "source_type", "source_id",
                    "principal_id_snapshot", "dispatch_state"):
            await _rejects(s, f"UPDATE executions SET {col} = NULL"
                              " WHERE id = :i", {"i": eid})


async def test_0073_missing_principal_and_half_project_snapshot(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_b")
        await s.commit()
        # 缺问责快照
        with pytest.raises(IntegrityError):
            await _raw_exec(s, principal_id_snapshot=None,
                            project_id_snapshot=pid,
                            project_uid_snapshot=puid)
        await s.rollback()
        # 半截项目快照(有 id 无 uid;反之同理 —— 约束双称)
        with pytest.raises(IntegrityError):
            await _raw_exec(s, principal_id_snapshot=uid,
                            project_id_snapshot=pid,
                            project_uid_snapshot=None)
        await s.rollback()
        # ad_hoc 项目双快照必须为空
        with pytest.raises(IntegrityError):
            await _raw_exec(
                s, source_type="ad_hoc", source_id="run-x",
                scenario_id=None, principal_id_snapshot=uid,
                project_id_snapshot=pid,
                project_uid_snapshot=puid)
        await s.rollback()


async def test_0073_source_shape_rules(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_c")
        await s.commit()
        # 非 scenario 来源带 scenario_id 被拒
        with pytest.raises(IntegrityError):
            await _raw_exec(s, source_type="suite", source_id="1",
                            scenario_id="sc-p3a",
                            principal_id_snapshot=uid,
                            project_id_snapshot=pid,
                            project_uid_snapshot=puid)
        await s.rollback()
        # scenario 来源 scenario_id ≠ source_id 被拒
        with pytest.raises(IntegrityError):
            await _raw_exec(s, source_id="sc-other",
                            principal_id_snapshot=uid,
                            project_id_snapshot=pid,
                            project_uid_snapshot=puid)
        await s.rollback()
        # 未知 source_type 被拒
        with pytest.raises(IntegrityError):
            await _raw_exec(s, source_type="mystery", source_id="x",
                            principal_id_snapshot=uid,
                            project_id_snapshot=pid,
                            project_uid_snapshot=puid)
        await s.rollback()


async def test_0073_non_integration_cannot_carry_dispatch_or_integration(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_d")
        await s.commit()
        # 派发列:scenario 来源写 launch_id 被拒
        await _rejects(
            s,
            "INSERT INTO executions (source_type, source_id, scenario_id,"
            " principal_id_snapshot, project_id_snapshot, project_uid_snapshot,"
            " status, total_runs, passed, failed, skipped, config_json,"
            " scenario_name, launch_id)"
            " VALUES ('scenario','sc-x','sc-x',:u,:p,:pu,'queued',1,0,0,0,"
            "'{}','x','l-1')",
            {"u": uid, "p": pid, "pu": puid})
        # dispatch_state 离开 pending 同拒(先备一行合法 scenario 行)
        ok_id = await _raw_exec(
            s, source_id="sc-ok", scenario_id="sc-ok",
            principal_id_snapshot=uid, project_id_snapshot=pid,
            project_uid_snapshot=puid)
        await _rejects(
            s, "UPDATE executions SET dispatch_state = 'accepted'"
               " WHERE id = :i", {"i": ok_id})
        # Integration 列:scenario 来源携带 subscription_id 被拒
        await _rejects(
            s,
            "INSERT INTO executions (source_type, source_id, scenario_id,"
            " principal_id_snapshot, project_id_snapshot, project_uid_snapshot,"
            " status, total_runs, passed, failed, skipped, config_json,"
            " scenario_name, subscription_id)"
            " VALUES ('scenario','sc-x2','sc-x2',:u,:p,:pu,'queued',1,0,0,0,"
            "'{}','x',1)",
            {"u": uid, "p": pid, "pu": puid})
        # integration_subscription 来源缺 subscription/template 被拒
        await _rejects(
            s,
            "INSERT INTO executions (source_type, source_id,"
            " principal_id_snapshot, project_id_snapshot, project_uid_snapshot,"
            " status, total_runs, passed, failed, skipped, config_json,"
            " scenario_name)"
            " VALUES ('integration_subscription','7',:u,:p,:pu,'queued',"
            "1,0,0,0,'{}','x')",
            {"u": uid, "p": pid, "pu": puid})


async def _mk_integration_exec(s, uid: int, pid: int, puid: str, **extra) -> int:
    """签发腿基座:integration_subscription 来源 + 实际版本 + running。"""
    cols = {
        "source_type": "integration_subscription", "source_id": "7",
        "scenario_id": None, "subscription_id": 7, "template_id": 3,
        "source_revision": "tpl:2:fp:abc",
        "principal_id_snapshot": uid,
        "project_id_snapshot": pid,
        "project_uid_snapshot": puid,
        "status": "queued", "total_runs": 1, "passed": 0, "failed": 0,
        "skipped": 0, "config_json": "{}", "scenario_name": "",
        "owner_name": "p3a",
    }
    cols.update(extra)
    keys = ",".join(cols)
    marks = ",".join(f":{k}" for k in cols)
    eid = (await s.execute(
        text(f"INSERT INTO executions ({keys}) VALUES ({marks}) RETURNING id"),
        cols)).scalar_one()
    await s.commit()
    return eid


async def test_0073_dispatch_state_machine_constraints(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_e")
        await s.commit()
        eid = await _mk_integration_exec(s, uid, pid, puid)
        # 无签发标记的 unknown 被拒(unknown 只落在已签发执行上)
        await _rejects(s, "UPDATE executions SET dispatch_state='unknown',"
                          " dispatch_reason='response_lost' WHERE id=:i",
                       {"i": eid})
        # accepted 缺 runId 被拒
        await _rejects(s, "UPDATE executions SET dispatch_state='accepted'"
                          " WHERE id=:i", {"i": eid})
        # 签发前提:先冻结(离开 queued)再写签发三列
        await _ok(s, "UPDATE executions SET status='running' WHERE id=:i",
                  {"i": eid})
        await _ok(s,
                  "UPDATE executions SET launch_id='l-1',"
                  " executor_instance_id=1, executor_instance_epoch=0"
                  " WHERE id=:i", {"i": eid})
        # 签发三列必须同进同出:清掉 epoch 被拒
        await _rejects(s, "UPDATE executions SET executor_instance_epoch=NULL"
                          " WHERE id=:i", {"i": eid})
        # 已签发 pending → unknown(response_lost)合法;终态仍 unknown 被拒
        await _ok(s, "UPDATE executions SET dispatch_state='unknown',"
                     " dispatch_reason='response_lost' WHERE id=:i", {"i": eid})
        await _rejects(s, "UPDATE executions SET status='done' WHERE id=:i",
                       {"i": eid})
        # 回 accepted 需带 runId;带 runId + accepted_at 合法
        await _ok(s, "UPDATE executions SET dispatch_state='pending',"
                     " dispatch_reason=NULL WHERE id=:i", {"i": eid})
        await _rejects(s, "UPDATE executions SET dispatch_state='accepted',"
                          " executor_run_id='r-1' WHERE id=:i", {"i": eid})
        await _ok(s, "UPDATE executions SET dispatch_state='accepted',"
                     " executor_run_id='r-1', accepted_at=now() WHERE id=:i",
                  {"i": eid})
        # 非法 dispatch_reason / 与状态脱钩的 reason 均拒
        eid2 = await _mk_integration_exec(s, uid, pid, puid,
                                          subscription_id=8,
                                          source_id="8")
        await _ok(s, "UPDATE executions SET status='running' WHERE id=:i",
                  {"i": eid2})
        await _ok(s,
                  "UPDATE executions SET launch_id='l-2',"
                  " executor_instance_id=1, executor_instance_epoch=0"
                  " WHERE id=:i", {"i": eid2})
        await _rejects(s, "UPDATE executions SET dispatch_state='unknown',"
                          " dispatch_reason='mystery' WHERE id=:i", {"i": eid2})
        await _rejects(s, "UPDATE executions SET dispatch_reason="
                          "'response_lost' WHERE id=:i", {"i": eid2})


async def test_0073_signing_requires_frozen_revision(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_f")
        await s.commit()
        # 未写实际版本的 integration 行:冻结(→running)即被拒 ——
        # 已签发而无版本的运行/终态行在库级不可达
        bare = await _mk_integration_exec(s, uid, pid, puid,
                                          source_revision=None,
                                          subscription_id=9,
                                          source_id="9")
        await _rejects(s, "UPDATE executions SET status='running'"
                          " WHERE id=:i", {"i": bare})
        # 有实际版本但仍在 queued:签发被拒(签发前提 = 已离开 queued)
        eid = await _mk_integration_exec(s, uid, pid, puid)
        await _rejects(s,
                       "UPDATE executions SET launch_id='l-9',"
                       " executor_instance_id=1, executor_instance_epoch=0"
                       " WHERE id=:i", {"i": eid})
        await _ok(s, "UPDATE executions SET status='running' WHERE id=:i",
                  {"i": eid})
        await _ok(s,
                  "UPDATE executions SET launch_id='l-9',"
                  " executor_instance_id=1, executor_instance_epoch=0"
                  " WHERE id=:i", {"i": eid})
        # ad_hoc 在 M3 不接入派发协议:ck_execution_integration_columns
        # 对非 integration 来源一律钉死派发列 —— 签发腿只有 integration
        # 一种(先冻结后签发的 ad_hoc 例外留给后续切片放开时再验)。


async def test_0073_once_written_trigger(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_g")
        await s.commit()
        eid = await _mk_integration_exec(s, uid, pid, puid,
                                         exec_config_id=5,
                                         exec_config_revision=2)
        await _ok(s, "UPDATE executions SET status='running' WHERE id=:i",
                  {"i": eid})
        await _ok(s,
                  "UPDATE executions SET launch_id='l-3',"
                  " executor_instance_id=1, executor_instance_epoch=0"
                  " WHERE id=:i", {"i": eid})
        # 改写/清除签发标记被拒;同值重写放行
        await _rejects(s, "UPDATE executions SET launch_id='l-x'"
                          " WHERE id=:i", {"i": eid})
        await _rejects(s, "UPDATE executions SET launch_id=NULL"
                          " WHERE id=:i", {"i": eid})
        await _ok(s, "UPDATE executions SET launch_id='l-3' WHERE id=:i",
                  {"i": eid})
        # 问责快照不可改写
        await _rejects(s, "UPDATE executions SET principal_id_snapshot="
                          ":x WHERE id=:i", {"i": eid, "x": uid + 1})
        # 配置快照(两列)不可改写/清空;同值重写放行
        await _rejects(s, "UPDATE executions SET exec_config_id=6"
                          " WHERE id=:i", {"i": eid})
        await _rejects(s, "UPDATE executions SET exec_config_id=NULL,"
                          " exec_config_revision=NULL WHERE id=:i",
                       {"i": eid})
        await _ok(s, "UPDATE executions SET exec_config_id=5,"
                     " exec_config_revision=2 WHERE id=:i", {"i": eid})
        # 来源/项目快照同律(改写被拒)
        await _rejects(s, "UPDATE executions SET source_id='8'"
                          " WHERE id=:i", {"i": eid})
        await _rejects(s, "UPDATE executions SET project_id_snapshot=NULL,"
                          " project_uid_snapshot=NULL WHERE id=:i",
                       {"i": eid})
        # 非 Immutable 列照常可写(状态/计数)
        await _ok(s, "UPDATE executions SET status='done', passed=1"
                     " WHERE id=:i", {"i": eid})


# ── source_revision 生命周期 ────────────────────────────────────


async def test_0073_source_revision_lifecycle(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_h")
        await s.commit()
        # 冻结前 failed(precheck/timeout)与 canceled 可空
        e1 = await _raw_exec(s, principal_id_snapshot=uid,
                             project_id_snapshot=pid,
                             project_uid_snapshot=puid)
        await _ok(s, "UPDATE executions SET status='failed' WHERE id=:i",
                  {"i": e1})
        e2 = await _raw_exec(s, principal_id_snapshot=uid,
                             source_id="sc-p3a2", scenario_id="sc-p3a2",
                             project_id_snapshot=pid,
                             project_uid_snapshot=puid)
        await _ok(s, "UPDATE executions SET status='canceled' WHERE id=:i",
                  {"i": e2})
        # 缺版本 queued→running 与直接 done+NULL 被拒
        e3 = await _raw_exec(s, principal_id_snapshot=uid,
                             source_id="sc-p3a3", scenario_id="sc-p3a3",
                             project_id_snapshot=pid,
                             project_uid_snapshot=puid)
        await _rejects(s, "UPDATE executions SET status='running'"
                          " WHERE id=:i", {"i": e3})
        await _rejects(s, "UPDATE executions SET status='done' WHERE id=:i",
                       {"i": e3})
        # 合法 running→done 成功(先写实际版本)
        await _ok(s, "UPDATE executions SET source_revision='4' WHERE id=:i",
                  {"i": e3})
        await _ok(s, "UPDATE executions SET status='running' WHERE id=:i",
                  {"i": e3})
        await _ok(s, "UPDATE executions SET status='done', passed=1"
                     " WHERE id=:i", {"i": e3})
        # ad_hoc 全程可空(终态也无版本要求)
        ah = await _raw_exec(
            s, source_type="ad_hoc", source_id="run-l", scenario_id=None,
            principal_id_snapshot=uid, status="queued")
        await _ok(s, "UPDATE executions SET status='done' WHERE id=:i",
                  {"i": ah})


# ── 创建服务:唯一 INSERT 入口 + scenario_id 可空贯穿 ────────────


async def test_0073_create_service_contract(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_i")
        scen = await _mk_scenario(s, pid)
        await s.commit()
        # 场景来源:scenario_id = source_id,项目双快照,版本取场景 revision
        ex = await run_dispatcher._create_execution(
            s, source_type="scenario", source_id=scen.scenario_id,
            principal_id=uid, owner_id=uid, total_runs=1,
            config_json={}, scenario_snapshot={"definition": {}},
            scenario_name="p3a", project_id=pid,
            source_revision=str(scen.revision))
        assert ex.scenario_id == scen.scenario_id
        assert ex.project_id_snapshot == pid
        assert str(ex.project_uid_snapshot) == puid
        assert ex.source_revision == str(scen.revision)
        assert ex.dispatch_state == "pending" and ex.launch_id is None
        # 唯一入口的入口校验
        with pytest.raises(ValueError):
            await run_dispatcher._create_execution(
                s, source_type="scenario", source_id="",
                principal_id=uid, owner_id=uid, total_runs=1,
                config_json={})
        with pytest.raises(ValueError):
            await run_dispatcher._create_execution(
                s, source_type="scenario", source_id="sc-x",
                principal_id=uid, owner_id=uid, total_runs=1,
                config_json={}, project_id=None)
        with pytest.raises(ValueError):
            await run_dispatcher._create_execution(
                s, source_type="ad_hoc", source_id="run-1",
                principal_id=uid, owner_id=uid, total_runs=1,
                config_json={}, project_id=pid)
        with pytest.raises(ValueError):
            await run_dispatcher._create_execution(
                s, source_type="suite", source_id="1",
                principal_id=uid, owner_id=uid, total_runs=1,
                config_json={}, project_id=pid)
        await s.rollback()
        # ad_hoc:scenario_id 恒空、无项目、无版本
        ah = await run_dispatcher._create_execution(
            s, source_type="ad_hoc", source_id="run-2",
            principal_id=uid, owner_id=uid, total_runs=1, config_json={})
        assert ah.scenario_id is None
        assert ah.project_id_snapshot is None and ah.project_uid_snapshot is None
        assert ah.source_revision is None


async def test_0073_suite_execution_records_suite_rev(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_j")
        suite = Suite(name="p3a-suite", owner_id=uid, project_id=pid,
                      mode="compose", rev=3)
        s.add(suite)
        await s.flush()
        s_rev, s_id, s_name = str(suite.rev), suite.id, suite.name
        await s.commit()
        ex = await run_dispatcher.create_execution(
            s, source_type="suite", source_id=str(s_id),
            source_revision=s_rev, principal_id=uid,
            owner_id=uid, total_runs=1, scenario_name=s_name,
            suite_id=s_id, project_id=pid,
            config_json={"kind": "graph"})
        assert ex.source_type == "suite" and ex.scenario_id is None
        assert ex.source_id == str(suite.id)
        assert ex.source_revision == "3"
        assert ex.suite_id == suite.id
        # 未决谓词恒不满足:无签发标记
        assert not (ex.dispatch_state == "unknown"
                    or (ex.dispatch_state == "pending" and ex.launch_id))


# ── 场景版本并发递增(composer_scenarios.revision) ───────────────


async def test_0073_scenario_revision_trigger(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_k")
        scen = await _mk_scenario(s, pid, "sc-p3a-rev")
        await s.commit()
        assert scen.revision == 0
        # payload 实变更 +1
        await _ok(s, "UPDATE composer_scenarios SET payload ="
                     " jsonb_set(payload, '{definition,meta,name}',"
                     " to_jsonb('改名'::text))"
                     " WHERE scenario_id=:i", {"i": scen.scenario_id})
        rev1 = (await s.execute(text(
            "SELECT revision FROM composer_scenarios"
            " WHERE scenario_id=:i"), {"i": scen.scenario_id})).scalar_one()
        assert rev1 == 1
        # 同值重写不推进;纯时间戳写不推进
        await _ok(s, "UPDATE composer_scenarios SET updated_at = now()"
                     " WHERE scenario_id=:i", {"i": scen.scenario_id})
        rev2 = (await s.execute(text(
            "SELECT revision FROM composer_scenarios"
            " WHERE scenario_id=:i"), {"i": scen.scenario_id})).scalar_one()
        assert rev2 == 1


async def test_0073_scenario_revision_concurrent(client):
    async with db_module.SessionLocal() as s:
        uid, pid, puid = await _mk_user_project(s, "p3a_l")
        scen = await _mk_scenario(s, pid, "sc-p3a-conc")
        await s.commit()

        async def bump(i: int) -> None:
            async with db_module.SessionLocal() as ss:
                await ss.execute(text(
                    "UPDATE composer_scenarios SET payload = jsonb_set("
                    "payload, '{definition,meta,name}',"
                    f" to_jsonb('并发{i}'::text)) WHERE scenario_id=:i"),
                    {"i": scen.scenario_id})
                await ss.commit()

        await asyncio.gather(*(bump(i) for i in range(8)))
        final = (await s.execute(text(
            "SELECT revision FROM composer_scenarios"
            " WHERE scenario_id=:i"), {"i": scen.scenario_id})).scalar_one()
        assert final == 8


# ── 凭证写服务:credential_version ──────────────────────────────


async def test_0073_credential_version_bumps(client):
    from app.models import Environment
    h = await register_and_login(client, "p3a_cred")
    async with db_module.SessionLocal() as s:
        s.add(Environment(name="p3a-default", is_default=True))
        await s.commit()
        env_id = (await s.execute(select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()
    # 创建从 0 起
    r = await client.post("/api/auths", headers=h, json={
        "system": "svc-a", "envId": env_id, "username": "u1",
        "password": "secret1", "accountFields": {"k": "v"}})
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    async with db_module.SessionLocal() as s:
        v0 = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": aid})).scalar_one()
        assert v0 == 0
    # 内容变更(password)→ 同一 UPDATE 递增
    r = await client.patch(f"/api/auths/{aid}", headers=h,
                           json={"password": "secret2"})
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        v1 = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": aid})).scalar_one()
        assert v1 == 1
        # 同值重写与设默认不推进(服务级)
        row = await s.get(AuthAccount, aid)
        row.token_type = row.token_type  # 同值重写
        from app.services import credential_store
        credential_store.stage_update(row)
        await s.commit()
        v2 = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": aid})).scalar_one()
        assert v2 == 1
        await credential_store.set_default(s, row)
        await s.commit()
        v3 = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": aid})).scalar_one()
        assert v3 == 1
        # 内容变更(account_fields)→ 递增
        row = await s.get(AuthAccount, aid)
        row.account_fields = {"k": "v2"}
        credential_store.stage_update(row)
        await s.commit()
        v4 = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": aid})).scalar_one()
        assert v4 == 2


async def test_0073_project_credential_version_bumps(client):
    from tests.helpers import mk_normal_project
    await register_and_login(client, "p3a_pcMember")
    pid = await mk_normal_project("p3a-proj-cred",
                                  {"p3a_pcMember": "admin"})
    h = await login_user(client, "p3a_pcMember", "alicepass123")
    async with db_module.SessionLocal() as s:
        from app.models import Environment
        s.add(Environment(name="p3a-proj-default", is_default=True))
        await s.commit()
        env_id = (await s.execute(select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()
    r = await client.post(f"/api/projects/{pid}/credentials", headers=h,
                          json={"system": "svc-b", "envId": env_id,
                                "username": "pu", "password": "secret1"})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = await client.patch(f"/api/projects/{pid}/credentials/{cid}",
                           headers=h, json={"password": "secret2"})
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as s:
        v = (await s.execute(text(
            "SELECT credential_version FROM auth_accounts WHERE id=:i"),
            {"i": cid})).scalar_one()
        assert v == 1


# ── nullable 契约:scenario_id 可空贯穿读面 ──────────────────────


async def test_0073_scenario_id_nullable_through_read_face(client):
    # mk_user 直插用户口令 = "x"(免注册接口的 admin 提权副作用)
    uid = await mk_user_with_space("p3a_null2")
    h = await login_user(client, "p3a_null2", "x")
    async with db_module.SessionLocal() as s:
        ah = await run_dispatcher._create_execution(
            s, source_type="ad_hoc", source_id="run-n",
            principal_id=uid, owner_id=uid, total_runs=1, config_json={},
            scenario_name="临时调用 · a · anchor")
        await s.commit()
        eid = ah.id
    # 列表与详情:非 scenario 来源 scenario_id = null、source_type 如实
    lst = (await client.get("/api/executions", headers=h)).json()
    row = next(i for i in lst["items"] if i["id"] == eid)
    assert row["scenario_id"] is None
    assert row["source_type"] == "ad_hoc"
    assert "kind" not in row
    d = (await client.get(f"/api/executions/{eid}", headers=h)).json()
    assert d["scenario_id"] is None
    assert d["source_type"] == "ad_hoc"
    assert d["source_revision"] is None
