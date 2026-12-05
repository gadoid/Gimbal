"""集成线 v2 / I2 验收(方案 §5 I2 行):

- 分类函数表驱动单测(§2.2 全部分支):timeout 与 transport 分立两格、
  error_phase=timeout/cancelled → run=timeout、halted → channel、
  软失败 → pass、launch/exit2 面、auth 优先于 verifying;
- 断言失败(run=ok, check=fail)不累加 fail_streak、不暂停;
- 运行失败保留 outputs 与上次结论;
- 边沿合并(D9):初始 ''/unknown 静默回写零通知;被节流的翻转下次
  执行补发;none↔有结论不发;check_notified_at 为空按已满足间隔
  (静默回写后的首拍翻转即发);
- 双触发过期(D10):临近触发不闪烁、错过两次触发才过期、*/1 与每天
  两种 cron、cron 坏回退 1 小时;
- I3.5:旧 last_status 列/出参已删 —— cards 无 lastStatus 键;运行面与
  检查结论分立回显(订阅 runStatus / checkStatus);
- 迁移映射(R-A):auth_failed 暂停实例 → run=auth(执行 LEGACY_MAP_SQL
  原文,不复制口径;测试库 ALTER 补回旧列模拟生产形状)。

收口语义一律落在 UPC 3B 活路径上:假执行器 run.finished →
``consume_to_finish`` → ``_finalize_from_event`` 分类 → 终态事务
``finalize_execution``;或结果值直接给定时经同一终态事务收口
(``finish_with``)。驱动面见 tests/test_cleanup_s13_finish_semantics.py。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from app.core import db as db_module
from app.models import Notification
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import integration_runner as ir

from tests.helpers import ensure_fk_users, register_and_login
from tests.integration_3b import drive_integration_job
from tests.test_cleanup_s13_finish_semantics import (
    ASSERT_STEPS,
    claim_and_drive,
    close_out,
    fake_executor,
    finished_check_fail,
    finished_pass,
    finished_timeout,
    finished_transport,
    seed_runnable,
    subscription_of,
    uid_of,
)

# ── §2.2 分类算法(纯函数)────────────────────────────────────────

def _step(**over) -> dict:
    row = {"step_id": "s1", "status": "failed", "error": "",
           "error_phase": None, "error_kind": "", "duration_ms": 1}
    row.update(over)
    return row


def _detail(steps=None, outputs=None, halted=False) -> dict:
    return {"scenario_id": "sc", "status": "failed", "halted": halted,
            "steps": steps if steps is not None else [], "outputs": outputs or {}}


def _classify(steps=None, *, launch="ok", exit_code=0, has_assertions=True,
              halted=False):
    return ir.classify_outcome(
        launch_status=launch, exit_code=exit_code,
        details=[_detail(steps, halted=halted)], has_assertions=has_assertions)


class TestClassifyOutcome:
    def test_launch_faces(self):
        # 墙钟超时是真实的「超时」;launch error → channel
        assert _classify(launch="timeout") == ("timeout", "unknown", "")
        assert _classify(launch="error") == ("channel", "unknown", "")

    def test_exit2_rejected_is_channel(self):
        # M2 校验拒绝 = case 形态问题(平台面),不是被检系统的契约
        assert _classify(exit_code=2) == ("channel", "unknown", "")

    def test_halted_debug_chain_is_channel(self):
        assert _classify(halted=True) == ("channel", "unknown", "")

    def test_auth_beats_verifying(self):
        # 响应 401 的状态断言([auth_status:] 标记)归 auth 面 → 暂停
        assert _classify([_step(
            error="FAIL: 200 eq 401 [auth_status:401]",
            error_phase="verifying", error_kind="auth")]) \
            == ("auth", "unknown", "")

    def test_timeout_and_transport_separate(self):
        """v1.3 分立两格(不可再合并):并入 timeout 会让角标「网络异常」
        永远出不来。"""
        assert _classify([_step(
            error="[calling] Request timeout", error_phase="calling",
            error_kind="timeout")]) == ("timeout", "unknown", "")
        assert _classify([_step(
            error="[calling] connection refused", error_phase="calling",
            error_kind="transport")]) == ("transport", "unknown", "")

    def test_timeout_phase_markers_without_typed_kind(self):
        # Q1:单元超时标记不经 calling 类型化(kind=logic)
        assert _classify([_step(
            error="unit timeout", error_phase="timeout",
            error_kind="logic")]) == ("timeout", "unknown", "")
        # UPC 3B 拆分:协作取消不再一并归 timeout —— 取消位未命中的按
        # 实际结果落账(带取消位的 canceled/timeout 分类在
        # integration_dispatch._finalize_from_event,按 outbox 来源判)
        run, check, _msg = _classify([_step(
            error="cancelled", error_phase="cancelled",
            error_kind="logic")])
        assert (run, check) != ("timeout", "unknown")

    def test_contract_preparing_extracting(self):
        # 依赖 I1 执行器修复;双拼写兼容
        assert _classify([_step(
            error="[preparing] $.cfg.token 提取失败",
            error_phase="preparing")])[0] == "contract"
        assert _classify([_step(
            error="[extracting] $.data.list 提取失败",
            error_phase="extracting")])[0] == "contract"
        assert _classify([_step(
            error="提取失败", error_phase="after_request")])[0] == "contract"

    def test_verifying_fail_is_run_ok_check_fail(self):
        run, check, msg = _classify([_step(
            error="FAIL: expected SUCCESS eq FAILED",
            error_phase="verifying", error_kind="logic")])
        assert (run, check) == ("ok", "fail")
        assert "SUCCESS" in msg

    def test_all_passed_with_or_without_assertions(self):
        ok = [_step(status="passed", error=None, error_kind="none")]
        assert _classify(ok, exit_code=0, has_assertions=True) \
            == ("ok", "pass", "")
        assert _classify(ok, exit_code=0, has_assertions=False) \
            == ("ok", "none", "")

    def test_soft_failure_counts_as_pass(self):
        # D6:引擎 #9 软失败不设 error、不算 failed → 按通过计
        soft = [_step(status="passed", error=None, error_kind="none")]
        assert _classify(soft, exit_code=0, has_assertions=True) \
            == ("ok", "pass", "")

    def test_fallback_logic_is_contract(self):
        # 规则 7:兜底宁报运行异常,不误报检查不通过
        assert _classify([_step(
            error="boom", error_phase=None, error_kind="logic")],
            exit_code=1) == ("contract", "unknown", "")


# ── 收口状态推进(§2.3;活路径终态事务)─────────────────────────────

async def _seed_pair(*, holder=1, owner=1,
                     cron="*/5 * * * *") -> tuple[int, int]:
    """模板 + 实例行;返回 (tpl_id, inst_id)。

    裸行(无场景/方案行):只用于不经解析段的收口用例 —— 结果值直接
    给定,经认领 → 任务行 → 终态事务落账(驱动面 ``close_out``)。"""
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, owner, holder)
        from tests.helpers import default_space_id

        s.add(IntegrationTask(
            name="v2用例", owner_id=owner,
            project_id=await default_space_id(s, owner),
            scenario_id="sc-v2", target_system="fin",
            trigger_cron=cron, result_policy="latest"))
        await s.flush()
        tpl_id = (await s.execute(sa.select(IntegrationTask.id).order_by(
            IntegrationTask.id.desc()))).scalars().first()
        s.add(IntegrationSubscription(
            template_id=tpl_id, holder_id=holder, enabled=True,
            state="idle", trigger_cron=cron,
            next_run_at=datetime(2026, 1, 1, tzinfo=UTC)))
        await s.commit()
        inst_id = (await s.execute(sa.select(IntegrationSubscription.id).where(
            IntegrationSubscription.template_id == tpl_id,
            IntegrationSubscription.holder_id == holder))).scalars().first()
    return tpl_id, inst_id


async def _notify_count() -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(sa.func.count()).select_from(
            Notification).where(Notification.type == "integration"))
        ).scalar() or 0


class TestFinishSemantics:
    """假执行器的 run.finished 经活路径(消费 → §2.2 分类 → 终态事务)
    落账后的订阅状态。"""

    async def test_assertion_failure_no_streak_no_pause(self, client,
                                                        monkeypatch):
        """D2:断言失败 = run=ok、check=fail —— 不累加 fail_streak、不
        暂停;结论照写(check_changed_at 记翻转时刻),fail 的输出本身
        是证据,照常落 last_outputs。"""
        await register_and_login(client, "v2_af", "pw123456")
        _tpl_id, inst_id, _pid = await seed_runnable(
            "v2af", owner=await uid_of("v2_af"), steps=ASSERT_STEPS)
        await fake_executor(monkeypatch, finished_check_fail(
            "期望 A 实际 B", outputs={"mr_count": 3}))
        await claim_and_drive(inst_id)
        inst = await subscription_of(inst_id)
        assert inst.fail_streak == 0            # D2:check=fail 不累加
        assert inst.state == "idle"             # 不暂停
        assert inst.run_status == "ok"
        assert inst.check_status == "fail"
        assert inst.check_message == "期望 A 实际 B"
        assert inst.check_changed_at is not None
        assert inst.last_outputs == {"mr_count": 3}   # fail 输出是证据

    async def test_run_failure_keeps_outputs_and_last_check(self, client,
                                                           monkeypatch):
        """run≠ok 不覆盖 outputs(卡片继续显示上次数据)、保留上次结论;
        run≠ok 才累加 fail_streak。"""
        await register_and_login(client, "v2_kp", "pw123456")
        _tpl_id, inst_id, _pid = await seed_runnable(
            "v2kp", owner=await uid_of("v2_kp"), steps=ASSERT_STEPS)
        await fake_executor(monkeypatch, finished_pass(outputs={"mr_count": 3}))
        await claim_and_drive(inst_id)
        await fake_executor(monkeypatch, finished_transport(
            "connection refused", outputs={"mr_count": 99}))   # 抖动的部分输出
        await claim_and_drive(inst_id)
        inst = await subscription_of(inst_id)
        assert inst.run_status == "transport"
        assert inst.last_outputs == {"mr_count": 3}   # 不被清空/覆盖
        assert inst.check_status == "pass"            # 结论保留
        assert inst.fail_streak == 1                  # run≠ok 累加

    async def test_manual_echo_status_simplified(self, client, monkeypatch):
        """I3.5:投影列已删,运行面与检查结论分立回显。3B 起手动触发
        不同步等结果(202 + executionId),持有人看到的回显面是订阅的
        runStatus / checkStatus:run=ok 哪怕 check=fail 也答「跑完了」
        (runStatus=ok,检查不通过不改写成运行失败),检查结论另在
        checkStatus;timeout 才是运行面失败。"""
        h = await register_and_login(client, "v2_pm", "pw123456")
        uid = await uid_of("v2_pm")
        tid, _inst_id, pid = await seed_runnable(
            "v2pm", owner=uid, steps=ASSERT_STEPS)

        async def echo() -> dict:
            r = await client.get(
                f"/api/projects/{pid}/integration-tasks/{tid}", headers=h)
            assert r.status_code == 200, r.text
            return r.json()["instance"]

        async def run_once():
            r = await client.post(f"/api/integration/tasks/{tid}/run",
                                  headers=h)
            assert r.status_code == 202, r.text
            await drive_integration_job()

        await fake_executor(monkeypatch, finished_check_fail(
            "期望 SUCCESS 实际 FAILED"))
        await run_once()
        inst = await echo()
        assert inst["runStatus"] == "ok"      # run=ok,哪怕 check=fail
        assert inst["checkStatus"] == "fail"
        assert "SUCCESS" in inst["checkMessage"]
        await fake_executor(monkeypatch, finished_timeout())
        await run_once()
        inst = await echo()
        assert inst["runStatus"] == "timeout"
        assert inst["checkStatus"] == "fail"  # run≠ok:结论保留


class TestEdgeMergeNotifications:
    """结论变化通知 = 边沿合并(D9):状态机在终态事务里算,发送在提交后。
    结果值直接给定(check 状态的迁移本身是被测对象,分类面另有锚点)。"""

    async def test_initial_silent_backfill_zero_notifications(self, client):
        """D9 初始化静默:check_notified_status ∈ {'', unknown} 只回写不发
        —— 迁移/新建首跑不产生全量通知风暴。"""
        await register_and_login(client, "v2_silent", "pw123456")
        _tpl_id, inst_id = await _seed_pair()
        before = await _notify_count()
        await close_out(inst_id, "ok", "", check_status="fail",
                         check_message="boom")
        inst = await subscription_of(inst_id)
        assert inst.check_notified_status == "fail"   # 回写
        assert inst.check_notified_at is None         # 不落通知时间
        assert await _notify_count() == before            # 零通知

    async def test_flip_after_backfill_notifies_immediately(self, client):
        """定稿小项:check_notified_at 为空 = 间隔已满足 —— 静默回写后的
        首拍真翻转即发,不被节流挡。"""
        await register_and_login(client, "v2_flip", "pw123456")
        _tpl_id, inst_id = await _seed_pair()
        await close_out(inst_id, "ok", "", check_status="fail")
        before = await _notify_count()
        await close_out(inst_id, "ok", "", check_status="pass")
        inst = await subscription_of(inst_id)
        assert inst.check_notified_status == "pass"
        assert inst.check_notified_at is not None
        assert await _notify_count() == before + 1       # 恢复通知发出

    async def test_throttled_flip_backfilled_next_run(self, client):
        """D9:周期内翻转被节流(不发、状态差一拍);间隔过后下次执行
        自动补发恢复通知,不吞。"""
        await register_and_login(client, "v2_thr", "pw123456")
        _tpl_id, inst_id = await _seed_pair(cron="*/5 * * * *")
        # 通知位:failing(已发),时间 = 刚刚 → 周期内
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.check_notified_status = "fail"
            inst.check_notified_at = datetime.now(UTC)
            inst.check_status = "fail"
            await s.commit()
        before = await _notify_count()
        await close_out(inst_id, "ok", "", check_status="pass")
        inst = await subscription_of(inst_id)
        assert inst.check_notified_status == "fail"   # 差一拍:不回写
        assert await _notify_count() == before        # 节流:不发
        # 间隔已过(>5min 周期):下次执行补发
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.check_notified_at = datetime.now(UTC) - timedelta(minutes=10)
            await s.commit()
        await close_out(inst_id, "ok", "", check_status="pass")
        inst = await subscription_of(inst_id)
        assert inst.check_notified_status == "pass"
        assert await _notify_count() == before + 1        # 补发

    async def test_none_transition_never_notifies(self, client):
        """D9:none↔有结论(场景加/删断言)不发,两个方向都不发。"""
        await register_and_login(client, "v2_none", "pw123456")
        _tpl_id, inst_id = await _seed_pair()
        await close_out(inst_id, "ok", "", check_status="fail")
        before = await _notify_count()
        # fail → none(删了断言):不发,也不动通知位
        await close_out(inst_id, "ok", "", check_status="none")
        inst = await subscription_of(inst_id)
        assert inst.check_notified_status == "fail"
        # none → fail(又加回断言):与通知位同态,仍不发
        await close_out(inst_id, "ok", "", check_status="fail")
        assert await _notify_count() == before


class TestDualTriggerStaleness:
    """D10:now > next_fire(cron, next_fire(cron, last_run)) + 2min。"""

    def test_per_minute_cron(self):
        lr = datetime(2026, 10, 14, 10, 0, tzinfo=UTC)
        # 临近触发不闪烁:10:00:30 远未错过两次(10:01/10:02)
        assert not ir.is_stale("*/1 * * * *", lr,
                               now=datetime(2026, 10, 14, 10, 0, 30, tzinfo=UTC))
        # 错过两次 + 宽限:10:04:01 > 10:02 + 2min
        assert ir.is_stale("*/1 * * * *", lr,
                           now=datetime(2026, 10, 14, 10, 4, 1, tzinfo=UTC))
        # 宽限内(= 10:04 整):不算
        assert not ir.is_stale("*/1 * * * *", lr,
                               now=datetime(2026, 10, 14, 10, 4, 0, tzinfo=UTC))

    def test_daily_cron_no_false_stale(self):
        """每天 00:00 的任务,当天 12:00 查看:旧口径(>1h)每天误报;
        双触发只在错过第二天 00:02 后过期。"""
        lr = datetime(2026, 10, 13, tzinfo=UTC)
        assert not ir.is_stale("0 0 * * *", lr,
                               now=datetime(2026, 10, 14, 12, 0, tzinfo=UTC))
        assert ir.is_stale("0 0 * * *", lr,
                           now=datetime(2026, 10, 15, 0, 3, tzinfo=UTC))

    def test_weekday_cron_over_weekend(self):
        """仅工作日 9 点:周五跑完,周末不误报;到周二 09:30(错过周一
        之外的第二次)才过期。"""
        lr = datetime(2026, 10, 9, 9, 0, tzinfo=UTC)   # 周五
        assert not ir.is_stale("0 9 * * 1-5", lr,
                               now=datetime(2026, 10, 12, 9, 30, tzinfo=UTC))
        assert ir.is_stale("0 9 * * 1-5", lr,
                           now=datetime(2026, 10, 13, 9, 30, tzinfo=UTC))

    def test_broken_cron_falls_back_to_one_hour(self):
        lr = datetime(2026, 10, 14, 10, 0, tzinfo=UTC)
        assert not ir.is_stale("bad cron", lr, now=lr + timedelta(minutes=30))
        assert ir.is_stale("bad cron", lr, now=lr + timedelta(hours=2))

    def test_never_ran_is_not_stale(self):
        assert not ir.is_stale("*/5 * * * *", None)


# ── /cards 双出(I2:新旧字段并存 + stale 双触发)──────────────────

class TestCardsDualOutput:
    async def test_cards_emit_new_fields(self, client):
        h = await register_and_login(client, "v2_cards", "pw123456")
        tpl_id, inst_id = await _seed_pair(cron="0 0 * * *")
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.run_status = "ok"
            inst.check_status = "fail"
            inst.check_message = "期望 SUCCESS 实际 FAILED"
            inst.last_run_at = datetime.now(UTC) - timedelta(hours=12)
            await s.commit()
        r = await client.post("/api/integration/cards", headers=h,
                              json={"ids": [f"fn:{tpl_id}"]})
        assert r.status_code == 200, r.text
        item = r.json()["items"][0]
        # 新字段
        assert item["runStatus"] == "ok"
        assert item["checkStatus"] == "fail"
        assert "SUCCESS" in item["checkMessage"]
        assert item["checkChangedAt"] is None or \
            isinstance(item["checkChangedAt"], str)
        # 每天 cron,12h 前跑的:双触发不过期(旧口径 1h 会误报)
        assert item["stale"] is False


# ── R-A 存量映射(执行迁移原文 SQL)────────────────────────────────

class TestLegacyMapSql:
    async def test_legacy_rows_mapped(self, client):
        """0024 的 last_status→run/check 映射在**旧两层形状**上验证:
        0071 拆表后 integration_tasks 不再有实例行 —— 在一次性 scratch
        schema 里复刻 0024 时代的表形(列含 template_id/holder_id/
        paused_reason/last_status),执行迁移的 LEGACY_MAP_SQL 断言映射
        语义不变;fresh/链腿的形状一致性由 0071 迁移自身保证。"""
        import importlib.util
        from pathlib import Path

        mig_path = (Path(__file__).resolve().parents[1] / "alembic" /
                    "versions" / "0024_integration_run_check_split.py")
        spec = importlib.util.spec_from_file_location("mig0024", mig_path)
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        legacy = [
            ("passed", "", "ok"),
            ("failed", "auth_failed", "auth"),
            ("failed", "", "channel"),
            ("failed", "missing_credential", "channel"),
            ("timeout", "", "timeout"),
        ]
        async with db_module.SessionLocal() as s:
            conn = await s.connection()
            await conn.execute(sa.text("DROP SCHEMA IF EXISTS lg0024 CASCADE"))
            await conn.execute(sa.text("CREATE SCHEMA lg0024"))
            await conn.execute(sa.text(
                "CREATE TABLE lg0024.integration_tasks ("
                "id serial PRIMARY KEY, template_id int, holder_id int,"
                " state varchar(16) DEFAULT 'idle',"
                " paused_reason varchar(32) DEFAULT '',"
                " run_status varchar(16) DEFAULT '',"
                " check_status varchar(16) DEFAULT '',"
                " last_status varchar(16) DEFAULT '')"))
            await conn.execute(sa.text(
                "INSERT INTO lg0024.integration_tasks "
                "(template_id, holder_id) VALUES (NULL, NULL)"))
            for i, (_, pr, _) in enumerate(legacy):
                await conn.execute(sa.text(
                    "INSERT INTO lg0024.integration_tasks "
                    "(template_id, holder_id, paused_reason, last_status) "
                    "VALUES (:t, :h, :pr, :ls)").bindparams(
                    t=1, h=i + 1, pr=pr, ls=legacy[i][0]))
            # 映射语句按 0024 原文(非限定表名)—— 钉 search_path 执行
            await conn.execute(sa.text("SET search_path = lg0024"))
            for stmt in mig.LEGACY_MAP_SQL:
                await conn.execute(sa.text(stmt))
            await conn.execute(
                sa.text("SET search_path = DEFAULT"))
            mapped = (await conn.execute(sa.text(
                "SELECT holder_id, run_status, check_status, last_status "
                "FROM lg0024.integration_tasks "
                "WHERE template_id IS NOT NULL"))).all()
            by_holder = {r[0]: (r[1], r[2], r[3]) for r in mapped}
            for i, (ls, _, run) in enumerate(legacy):
                got_run, got_check, _ = by_holder[i + 1]
                assert got_run == run, (ls, got_run)
                assert got_check == "unknown"
            # 模板行不映射(run 空)
            tpl_row = (await conn.execute(sa.text(
                "SELECT run_status FROM lg0024.integration_tasks "
                "WHERE template_id IS NULL"))).scalar()
            assert tpl_row == ""
            await conn.execute(sa.text("DROP SCHEMA lg0024 CASCADE"))


# ── 节流周期口径(合入评估 §3-4:nf2-nf1,与过期判定双触发法同口径)──


class TestPeriodSeconds:
    def test_manual_run_mid_interval_not_shortened(self):
        """手动执行落在周期尾部不再把周期算短:整点 cron 前两分钟跑,
        旧「nf - 锚点」口径得 2 分钟(节流偏松),nf2 - nf1 恒为真实周期。"""
        anchor = datetime(2026, 10, 15, 10, 58, tzinfo=UTC)
        assert ir._period_seconds("0 * * * *", anchor) == 3600.0
        # 锚点恰在触发点上:两种口径等价,不回归
        on_fire = datetime(2026, 10, 15, 11, 0, tzinfo=UTC)
        assert ir._period_seconds("0 * * * *", on_fire) == 3600.0

    def test_daily_and_fallback(self):
        anchor = datetime(2026, 10, 15, 15, 30, tzinfo=UTC)
        assert ir._period_seconds("0 3 * * *", anchor) == 86400.0
        assert ir._period_seconds("bogus-cron", anchor) == 3600.0   # 回退
        assert ir._period_seconds("0 * * * *", None) >= 60.0
