"""清理包 u:用户处置(impl-plan 附 B「H1」「H3」的停用入口侧)。

* H1:删除用户时把 ``environments.owner_id`` 置空(FK NO ACTION 且无级联,
  处置清单此前漏表 → 建过环境的用户删不掉);
* H3:停用用户时同时按持有人暂停其名下 idle 集成订阅
  (``integration_dispatch.pause_subscriptions_of_deactivated``,暂停原因
  ``holder_inactive``;重新启用不自动恢复)。

全部经 HTTP 面驱动(client fixture);直插只用于布景。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.user import User

from tests.helpers import default_space_id, register_and_login, register_and_login_as, role_headers


async def _uid_of(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(User.id).where(
            User.username == username))).scalar_one()


async def _mk_idle_subscription(*, name: str, owner_uid: int,
                                holder_uid: int) -> int:
    """直插「持有人 = holder_uid 的 idle 订阅」(模板挂属主默认私有空间;
    订阅行即创建,与 inbound_fixtures.mk_task_pair 同形),返回订阅 id。"""
    async with db_module.SessionLocal() as s:
        tpl = IntegrationTask(
            name=name, owner_id=owner_uid,
            project_id=await default_space_id(s, owner_uid),
            card_template="status")
        s.add(tpl)
        await s.flush()
        sub = IntegrationSubscription(
            template_id=tpl.id, holder_id=holder_uid, state="idle",
            consent_fingerprint="seeded-fp")
        s.add(sub)
        await s.commit()
        return sub.id


async def _subscription_state(sub_id: int) -> tuple[str, str]:
    async with db_module.SessionLocal() as s:
        row = await s.get(IntegrationSubscription, sub_id)
        assert row is not None, "订阅行须保留(暂停不删行)"
        return row.state, row.paused_reason


# ── H1 删用户撞环境表外键 ────────────────────────────────────────────
async def test_delete_user_nulls_environment_owner_and_keeps_rows(client):
    """H1 回归:删除建过环境的用户 → 204;其环境行保留、owner_id 置空,他人
    建的环境不受影响(修前删用户行撞 environments_owner_id 外键、整笔处置
    回滚)。"""
    from app.models import Environment

    h_root = await register_and_login_as(client, "u_h1_root", "pw123456", role="super_admin")
    root_uid = await _uid_of("u_h1_root")
    h_ops = await role_headers(client, "u_h1_ops", role="admin")   # ops.write
    ops_uid = await _uid_of("u_h1_ops")

    # 两处写入点各建一行:环境创建 / 标签解析登记
    r = await client.post("/api/environments", headers=h_ops,
                          json={"name": "u-h1-create"})
    assert r.status_code == 201, r.text
    created = r.json()["id"]
    assert r.json()["owner_id"] == ops_uid
    r = await client.post("/api/environments/resolve", headers=h_ops,
                          json={"name": "u-h1-resolve"})
    assert r.status_code == 200, r.text
    resolved = r.json()["id"]
    # 对照:他人建的环境
    r = await client.post("/api/environments", headers=h_root,
                          json={"name": "u-h1-root"})
    assert r.status_code == 201, r.text
    root_env = r.json()["id"]

    r = await client.delete(f"/api/users/{ops_uid}", headers=h_root)
    assert r.status_code == 204, r.text

    async with db_module.SessionLocal() as s:
        assert await s.get(User, ops_uid) is None
        by_id = {e.id: e for e in (await s.execute(
            sa.select(Environment))).scalars()}
        for env_id in (created, resolved):
            assert env_id in by_id                    # 环境行仍在
            assert by_id[env_id].owner_id is None     # 属主位置空
        assert by_id[root_env].owner_id == root_uid   # 他人环境不受影响
    # 读面同口径
    r = await client.get(f"/api/environments/{created}", headers=h_root)
    assert r.status_code == 200, r.text
    assert r.json()["owner_id"] is None


# ── H3 停用入口:按持有人暂停订阅 ──────────────────────────────────────
async def test_deactivation_pauses_holders_idle_subscriptions(client):
    """H3 回归(停用入口):停用用户 → 其名下 idle 集成订阅按持有人暂停
    (state=paused / paused_reason=holder_inactive);重新启用不自动恢复。"""
    h_root = await register_and_login_as(client, "u_h3_root", "pw123456", role="super_admin")
    await register_and_login(client, "u_h3_holder", "pw123456")
    root_uid = await _uid_of("u_h3_root")
    holder_uid = await _uid_of("u_h3_holder")
    sub_id = await _mk_idle_subscription(
        name="u-h3-tpl", owner_uid=root_uid, holder_uid=holder_uid)
    assert await _subscription_state(sub_id) == ("idle", "")

    r = await client.patch(f"/api/users/{holder_uid}", headers=h_root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text
    assert await _subscription_state(sub_id) == ("paused", "holder_inactive")

    # 重新启用:订阅不自动恢复
    r = await client.patch(f"/api/users/{holder_uid}", headers=h_root,
                           json={"is_active": True})
    assert r.status_code == 200, r.text
    assert await _subscription_state(sub_id) == ("paused", "holder_inactive")


async def test_deactivation_keeps_token_pause_reason_for_token_instance(
    client,
):
    """排序回归:令牌注册方实例仍按 token_invalidated 暂停(停用令牌失效面
    的既有成因与通知不被 holder_inactive 覆盖);按持有人暂停只收其余 idle
    订阅。"""
    from tests.inbound_fixtures import mk_task_pair, mk_token

    h_root = await register_and_login_as(client, "u_h3tk_root", "pw123456", role="super_admin")
    await register_and_login(client, "u_h3tk_holder", "pw123456")
    holder_uid = await _uid_of("u_h3tk_holder")
    tok_id, _plain = await mk_token(principal_id=holder_uid)
    _tpl_id, sub_id, _ = await mk_task_pair(
        token_id=tok_id, owner_id=holder_uid, name="u-h3-token-task")
    async with db_module.SessionLocal() as s:
        inst = await s.get(IntegrationSubscription, sub_id)
        inst.state = "idle"                # 未被认领的注册方实例
        inst.running_since = None
        await s.commit()
    other_sub_id = await _mk_idle_subscription(
        name="u-h3tk-other-tpl", owner_uid=holder_uid,
        holder_uid=holder_uid)

    r = await client.patch(f"/api/users/{holder_uid}", headers=h_root,
                           json={"is_active": False})
    assert r.status_code == 200, r.text

    assert await _subscription_state(sub_id) == ("paused", "token_invalidated")
    assert await _subscription_state(other_sub_id) == (
        "paused", "holder_inactive")


async def test_deactivation_fails_closed_when_holder_pause_fails(
    client, monkeypatch,
):
    """失败口径:按持有人暂停与同分支的令牌失效同等对待(不吞)—— 抛错则
    整笔停用不落库,账号仍在职、订阅仍 idle(不留「账号已停用、订阅照排」
    的半程状态)。"""
    from app.services import integration_dispatch as dispatch

    async def _boom(db, user_id: int) -> int:
        raise RuntimeError("holder pause backend down")

    monkeypatch.setattr(dispatch, "pause_subscriptions_of_deactivated",
                        _boom, raising=False)

    h_root = await register_and_login_as(client, "u_h3ff_root", "pw123456", role="super_admin")
    await register_and_login(client, "u_h3ff_holder", "pw123456")
    root_uid = await _uid_of("u_h3ff_root")
    holder_uid = await _uid_of("u_h3ff_holder")
    sub_id = await _mk_idle_subscription(
        name="u-h3ff-tpl", owner_uid=root_uid, holder_uid=holder_uid)

    with pytest.raises(RuntimeError, match="holder pause backend down"):
        await client.patch(f"/api/users/{holder_uid}", headers=h_root,
                           json={"is_active": False})

    async with db_module.SessionLocal() as s:
        assert (await s.get(User, holder_uid)).is_active is True
    assert await _subscription_state(sub_id) == ("idle", "")


# ── P1-1 处置事务未提交前不得删 case 案卷 ──────────────────────────────
async def test_delete_user_purges_case_dirs_only_after_commit(
        client, monkeypatch, tmp_path):
    """评审 P1-1 回归:purge_case_dir 是不可回滚的文件系统副作用,必须
    发生在处置事务 ``commit`` **之后**——修前它位于 db.delete/commit 之前,
    事务中途失败(FK 拒绝/处置管线抛错)整笔回滚、用户与执行行仍在,而含
    明文凭证的 case 目录已被物理删除(与单条删除 execution_store.
    delete_execution 先 commit 再 purge 的正确顺序相反)。

    注入点:dispose_private_containers 在 db.delete(target) 之前抛错,
    模拟「事务中途失败」。断言:端点 5xx、用户行仍在(回滚生效)、
    case 目录仍在(文件副作用未发生)。对照组:不注入故障时 204 且
    目录被清(commit 后的 purge 照常工作)。"""
    from app.core.config import settings

    from .execution_seed import seed_execution

    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)

    h_root = await register_and_login_as(
        client, "u_p11_root", "pw123456", role="super_admin")
    await _uid_of("u_p11_root")
    await register_and_login(client, "u_p11_victim", "pw123456")
    victim_uid = await _uid_of("u_p11_victim")

    # 受害者名下一条带 case 案卷的执行:目录手工布景(purge 只认
    # config_json.runId → data/runs/cases/<runId>/,与 dispatch 同构)
    run_id = "u-p11-run-1"
    case_dir = tmp_path / "runs" / "cases" / run_id
    case_dir.mkdir(parents=True)
    (case_dir / "case.json").write_text("{}", encoding="utf-8")
    async with db_module.SessionLocal() as s:
        pid = await default_space_id(s, victim_uid)
        ex = await seed_execution(
            s, project_id=pid, owner_id=victim_uid, scenario_id="sc-u-p11",
            owner_name="u_p11_victim", status="done", total_runs=1, passed=1)
        ex.config_json = {"runId": run_id, "scenarioId": "sc-u-p11"}
        s.add(ex)
        await s.commit()

    # 故障注入:处置管线在 commit 之前炸(私有容器处置在 db.delete 之前)
    from app.services import project_space as _ps

    async def _boom(db, user_id: int) -> int:
        raise RuntimeError("disposal pipeline down")

    monkeypatch.setattr(_ps, "dispose_private_containers", _boom)

    import httpx
    with pytest.raises((httpx.HTTPError, RuntimeError)):
        await client.delete(f"/api/users/{victim_uid}", headers=h_root)

    # 事务回滚:用户行仍在;文件副作用不得先于 commit 发生
    async with db_module.SessionLocal() as s:
        assert await s.get(User, victim_uid) is not None
    assert (case_dir / "case.json").exists(), (
        "处置事务失败回滚后,case 案卷(含明文凭证)不得已被删除(P1-1)")


async def test_delete_user_purges_case_dirs_after_commit_happy_path(
        client, monkeypatch, tmp_path):
    """P1-1 对照:正常处置(204)→ commit 之后 purge 照常清扫 case 案卷。
    (与上一条拆开:故障注入和对照各自起独立会话,互不沾 monkeypatch。)"""
    from app.core.config import settings

    from .execution_seed import seed_execution

    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)

    h_root = await register_and_login_as(
        client, "u_p11c_root", "pw123456", role="super_admin")
    await register_and_login(client, "u_p11c_victim", "pw123456")
    victim_uid = await _uid_of("u_p11c_victim")

    run_id = "u-p11c-run-1"
    case_dir = tmp_path / "runs" / "cases" / run_id
    case_dir.mkdir(parents=True)
    (case_dir / "case.json").write_text("{}", encoding="utf-8")
    async with db_module.SessionLocal() as s:
        pid = await default_space_id(s, victim_uid)
        ex = await seed_execution(
            s, project_id=pid, owner_id=victim_uid, scenario_id="sc-u-p11c",
            owner_name="u_p11c_victim", status="done", total_runs=1, passed=1)
        ex.config_json = {"runId": run_id, "scenarioId": "sc-u-p11c"}
        s.add(ex)
        await s.commit()

    r = await client.request("DELETE", f"/api/users/{victim_uid}",
                             headers=h_root,
                             json={"disposal": "publicize"})
    assert r.status_code == 204, r.text
    assert not case_dir.exists(), "正常处置(204)后 case 案卷应被清(P1-1 对照)"
    async with db_module.SessionLocal() as s:
        assert await s.get(User, victim_uid) is None
