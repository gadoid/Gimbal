"""定时任务令牌复核(§3.3 #1–#6)、恢复入口、自动恢复、解绑(D26)。

复核闸本体在 ``integration_dispatch.parse_execution_context``(旧直驱管线
的前置闸已整体移植于此):用例把订阅置回到期 idle,走真实调度认领 →
worker 任务体,闸在解析段命中并按原因收口(Execution failed + 订阅暂停);
暂停断言落库面,并断言零派发。驱动与观测面见
tests/test_cleanup_s13_live_path_gates.py(六道闸的对号用例也在那里)。
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest  # noqa: E402
import sqlalchemy as sa
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.composer_scenario import ComposerScenario
from app.models.integration_subscription import (
    IntegrationSubscription,
)
from app.models.integration_task import IntegrationTask
from app.models.user import User
from app.services import access_token as at_svc
from app.services import integration_dispatch as _idp

from tests.test_cleanup_s13_live_path_gates import (
    arm_zero_dispatch,
    assert_zero_dispatch,
    claim_scheduled,
    drive_live,
    execution_ids_of,
    seed_bound_case,
)

from .helpers import wait_until as _wait
from .inbound_fixtures import mk_task_pair, mk_token


async def _pause_reason(inst_id: int) -> str:
    async with db_module.SessionLocal() as s:
        inst = await s.get(IntegrationSubscription, inst_id)
        return f"{inst.paused_reason}" if inst.paused_reason else ""


async def _result_of(inst_id: int):
    async with db_module.SessionLocal() as s:
        inst = await s.get(IntegrationSubscription, inst_id)
        return inst.run_status, (inst.last_error or "")


class TestPreRunChecks:
    """定时任务令牌复核(§3.3 #1–#6)在活路径上的落库面。

    种子沿用 legacy 形态(raw + 占位指纹,越过方案 / 同意闸,让复核闸正
    面对决)。旧种子行是 running 态(旧实现「认领后直驱」的形态);活路径
    的入口是认领 —— ``_run`` 先把行置回到期 idle,再走真实调度认领 →
    worker 任务体:闸在解析段命中、按原因收口,签发 / 握手从不触达。
    """

    async def _to_idle(self, inst_id: int) -> None:
        """running 态的 legacy 种子行 → 到期 idle(调度认领的入口形态)。"""
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.state = "idle"
            inst.running_since = None
            inst.next_run_at = datetime.now(UTC)
            await s.commit()

    async def _run(self, monkeypatch, inst_id: int):
        """活路径驱动一轮;返回 (execution_id, 零派发观测记录)。"""
        await self._to_idle(inst_id)
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(inst_id, scheduled=True)
        return ex_id, probe

    async def _scenario(self, scenario_id="sc-w",
                        owner_id=1):
        from app.models.composer_scenario import ComposerScenario
        from tests.helpers import default_space_id
        async with db_module.SessionLocal() as s:
            row = ComposerScenario(
                scenario_id=scenario_id,
                owner_id=owner_id,
                project_id=await default_space_id(s, owner_id),
                payload={"definition": {"steps": [], "config": {},
                                        "meta": {"name": scenario_id}}})
            s.add(row)
            await s.commit()
            return row.scenario_id

    async def test_token_revoked_pauses(self, client, monkeypatch):
        uid_owner = await _uid("tr_owner")
        await self._scenario(owner_id=uid_owner)
        tid, _ = await mk_token(principal_id=uid_owner)
        _tpl_id, inst_id, _ = await mk_task_pair(token_id=tid,
                                                 owner_id=uid_owner)
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            tok.revoked_at = at_svc.now_utc()
            await s.commit()
        _ex_id, probe = await self._run(monkeypatch, inst_id)
        assert await _pause_reason(inst_id) == "token_revoked"
        assert (await _result_of(inst_id))[0] == "auth"
        assert_zero_dispatch(probe)

    async def test_token_invalidated_pauses(self, client, monkeypatch):
        uid = await _uid("ti_owner")
        await self._scenario(owner_id=uid)
        tid, _ = await mk_token(principal_id=uid)
        _tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, tid)
            tok.invalidated_at = at_svc.now_utc()
            tok.invalidated_reason = "password"
            await s.commit()
        _ex_id, probe = await self._run(monkeypatch, inst_id)
        assert await _pause_reason(inst_id) == "token_invalidated"
        assert (await _result_of(inst_id))[0] == "auth"
        assert_zero_dispatch(probe)

    async def test_token_expired_pauses(self, client, monkeypatch):
        uid = await _uid("te_owner")
        await self._scenario(owner_id=uid)
        tid, _ = await mk_token(principal_id=uid, days=-1)
        _tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        _ex_id, probe = await self._run(monkeypatch, inst_id)
        assert await _pause_reason(inst_id) == "token_expired"
        assert (await _result_of(inst_id))[0] == "auth"
        assert_zero_dispatch(probe)

    async def test_owner_role_demoted_no_longer_pauses(self, client,
                                                       monkeypatch):
        """authz W5:「属主角色低于 admin」暂停原因不再产生 —— user 角色
        属主的个人令牌任务照常进入执行链(不再 auth 暂停;0036 已把
        存量该原因实例恢复)。活路径上「照常进入执行链」= 认领后一路走
        到握手(POST 恰一次)并正常收口,全程不产生任何暂停。"""
        case = await seed_bound_case(client, "demote")
        async with db_module.SessionLocal() as s:
            u = await s.get(User, case.holder)
            u.role = "user"
            await s.commit()
        probe = await arm_zero_dispatch(monkeypatch)

        ex_id, _ = await drive_live(case.sub, scheduled=True)

        assert probe.acquired == [ex_id]          # 取槽一次
        assert [e for e, _ in probe.posted] == [ex_id]   # POST 恰一次
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, case.sub)
            assert inst.state == "idle"
            assert inst.paused_reason != "token_owner_ineligible"
            assert (inst.run_status, inst.fail_streak) == ("ok", 0)

    async def test_owner_deactivated_pauses(self, client, monkeypatch):
        """属主停用 → token_invalidated(#2「属主未启用为派生拒绝」)。

        活路径闸序:持有人(= 属主)停用的到期 idle 订阅先被认领闸按
        holder_inactive 暂停 —— 不建 Execution、零派发,解析段复核经认领
        到不了(设计内闸序:停用入口本就把令牌置失效并按 token_invalidated
        暂停注册方订阅,见 routers/users)。解析段复核作为第二道防线仍在:
        直接解析同一组行即命中 token_invalidated。"""
        uid = await _uid("td_owner")
        await self._scenario(owner_id=uid)
        tid, _ = await mk_token(principal_id=uid)
        _tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            u = await s.get(User, uid)
            u.is_active = False
            await s.commit()
        await self._to_idle(inst_id)
        probe = await arm_zero_dispatch(monkeypatch)

        # ① 真实认领路径:认领闸先行
        assert await claim_scheduled() == []
        assert await _pause_reason(inst_id) == "holder_inactive"
        assert await execution_ids_of(inst_id) == []
        assert_zero_dispatch(probe)

        # ② 解析段复核(第二道防线):同一组行直接解析
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            tpl = await s.get(IntegrationTask, inst.template_id)
            scen = (await s.execute(sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == tpl.scenario_id))).scalar_one()
            with pytest.raises(_idp.ParseFailure) as ei:
                await _idp.parse_execution_context(s, inst, tpl, scen)
        assert ei.value.run_status == "auth"
        assert ei.value.pause_reason == at_svc.PAUSE_TOKEN_INVALIDATED
        assert "属主已停用" in ei.value.error

    async def test_scope_exceeded_pauses_resource_not_allowed(self, client,
                                                              monkeypatch):
        """#6:超范围暂停;订阅者实例不受注册令牌影响(D19)。"""
        from .test_access_tokens import GET_STEP
        scen_payload = {"definition": {
            "meta": {"name": "sc-sx"},
            "config": {},
            "steps": [dict(GET_STEP, call=dict(GET_STEP["call"],
                                               service="sx-alias"))]}}
        from app.models import Environment, Service, ServiceIdentity
        from app.models.composer_scenario import ComposerScenario
        uid = await _uid("sx_owner")
        async with db_module.SessionLocal() as s:
            s.add(Environment(name="测试", is_default=True))
            await s.flush()
            env = (await s.execute(sa.select(Environment.id).where(
                Environment.is_default.is_(True)))).scalar()
            s.add(Service(name="pay", system="pay", kind="plate"))
            s.add(ServiceIdentity(alias_name="sx-alias", base_service="pay",
                                  env_id=env, ref_mode="default"))
            from .helpers import seed_deployment
            await seed_deployment(s, "pay", "https://sx.local")
            from tests.helpers import default_space_id

            s.add(ComposerScenario(scenario_id="sc-sx",
                                   owner_id=uid,
                                   project_id=await default_space_id(s, uid),
                                   payload=scen_payload))
            await s.commit()
        tid, _ = await mk_token(principal_id=uid)      # 空范围
        tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid,
                                                name="sx")
        # 场景 id 对齐(sc-w → sc-sx)
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tpl_id)
            tpl.scenario_id = "sc-sx"
            await s.commit()
        _ex_id, probe = await self._run(monkeypatch, inst_id)
        reason = await _pause_reason(inst_id)
        assert reason == "resource_not_allowed"
        assert_zero_dispatch(probe)
        _, err = await _result_of(inst_id)
        assert "sx-alias" in err


async def _uid(username: str, *, role: str = "admin") -> int:
    from .inbound_fixtures import mk_user
    return await mk_user(username, role=role)


class TestResumeAndRevive:
    async def test_resume_allow_list_and_409s(self, client):
        """§3.3 恢复入口:token_revoked 409 提示解绑;expired/invalidated
        409 提示续期或重新生成;resource_not_allowed / owner_ineligible
        / scope_denied 放行。"""
        from .test_access_tokens import _register_role
        h = await _register_role(client, "rv_m", "admin")
        uid = await _uid("rv_owner")
        tid, _ = await mk_token(principal_id=uid)
        tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        # 以属主身份操作(订阅面)
        login = await client.post("/api/auth/login", json={
            "username": "rv_owner", "password": "x"})
        h_owner = {"Authorization": f"Bearer {login.json()['access_token']}"}

        async def _set(reason: str):
            async with db_module.SessionLocal() as s:
                inst = await s.get(IntegrationSubscription, inst_id)
                inst.state = "paused"
                inst.paused_reason = reason
                await s.commit()

        for reason, expect in (
                ("token_revoked", 409),
                ("token_expired", 409),
                ("token_invalidated", 409),
                ("manual", 200),
        ):
            await _set(reason)
            r = await client.post(
                f"/api/integration/tasks/{tpl_id}/subscription/resume",
                headers=h_owner)
            assert r.status_code == expect, (reason, r.text)
            if expect == 409:
                assert r.json()["detail"]["code"] == "resume_not_allowed"

    async def test_regenerate_auto_revives(self, client):
        """重新生成 → token_invalidated/token_expired 暂停自动恢复。"""
        from .test_access_tokens import _api_token, _register_role
        h = await _register_role(client, "gr_m", "admin")
        out = await _api_token(client, h, {
            "kind": "personal", "name": "gr", "ttlDays": 30,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "gr_m"))).scalar_one()
        _, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.state = "paused"
            inst.paused_reason = "token_expired"
            await s.commit()
        r = await client.post(f"/api/access-tokens/{tid}/regenerate",
                              headers=h)
        assert r.status_code == 200
        # revive 在端点内同步完成(§3.3 自动恢复,复活钩子同一机制)
        assert await _state_of(inst_id) == "idle"

    async def test_renew_revives_expired_instance(self, client):
        """续期 → token_expired 暂停自动恢复(§3.4)。"""
        from .test_access_tokens import _api_token, _register_role
        h = await _register_role(client, "rn_m", "admin")
        await _api_token(client, h, {
            "kind": "personal", "name": "rn", "ttlDays": 1,
            "scope": {"aliases": [], "authIds": []}})
        tid = (await client.get("/api/access-tokens", headers=h)
               ).json()["items"][0]["id"]
        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa.select(User.id).where(
                User.username == "rn_m"))).scalar_one()
        _, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.state = "paused"
            inst.paused_reason = "token_expired"
            await s.commit()
        r = await client.post(f"/api/access-tokens/{tid}/renew",
                              headers=h, json={"ttlDays": 30})
        assert r.status_code == 200
        assert await _state_of(inst_id) == "idle"


class TestUnbind:
    async def _paused_then_unbind_then_resume(self, client, *, reason: str):
        """P0 回归主链(评审 2026-11-05):吊销/到期暂停 → 解绑 → 手动
        启动。解绑须按 §3.6 实例暂停规则把 token_* 改 manual —— 此前
        解绑只处理未暂停实例,token_* 原样保留,恢复接口 409 提示
        「先解绑」,解绑后仍 409,死循环。"""
        from .test_access_tokens import _register_role
        await _register_role(client, "ub2_m", "admin")
        uid = await _uid("ub2_owner")
        tid, _ = await mk_token(principal_id=uid)
        tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.state = "paused"
            inst.paused_reason = reason
            await s.commit()
        login = await client.post("/api/auth/login", json={
            "username": "ub2_owner", "password": "x"})
        h_owner = {"Authorization": f"Bearer {login.json()['access_token']}"}
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers=h_owner, json={"tokenId": None})
        assert r.status_code == 200, r.text
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tpl_id)
            assert tpl.token_id is None
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.paused_reason == "manual"
        # 解绑后可手动启动(死循环修复的判据)
        r2 = await client.post(
            f"/api/integration/tasks/{tpl_id}/subscription/resume",
            headers=h_owner)
        assert r2.status_code == 200, r2.text
        assert await _state_of(inst_id) == "idle"

    async def test_revoked_then_unbind_then_resume(self, client):
        """吊销 → 解绑 → 启动。"""
        await self._paused_then_unbind_then_resume(
            client, reason="token_revoked")

    async def test_expired_then_unbind_then_resume(self, client):
        """到期 → 解绑 → 启动(token_id 已空无法重生,同 P0)。"""
        await self._paused_then_unbind_then_resume(
            client, reason="token_expired")

    async def test_scope_denied_pause_survives_unbind(self, client):
        """§3.6:其余暂停原因(scope_denied)解绑后原样保留,不被
        manual 覆盖掉真实成因。"""
        uid = await _uid("ub3_owner")
        tid, _ = await mk_token(principal_id=uid)
        tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            inst.state = "paused"
            inst.paused_reason = "scope_denied"
            await s.commit()
        login = await client.post("/api/auth/login", json={
            "username": "ub3_owner", "password": "x"})
        h_owner = {"Authorization": f"Bearer {login.json()['access_token']}"}
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers=h_owner, json={"tokenId": None})
        assert r.status_code == 200, r.text
        async with db_module.SessionLocal() as s:
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.paused_reason == "scope_denied"

    async def test_jwt_unbind_d26(self, client):
        """JWT 管理者 PATCH {tokenId: null}:token_id 置空、manual 暂停、
        停回调;令牌路径不能解绑。"""
        from .test_access_tokens import _register_role
        h = await _register_role(client, "ub_m", "admin")
        uid = await _uid("ub_owner")
        tid, plain = await mk_token(principal_id=uid)
        tpl_id, inst_id, _ = await mk_task_pair(token_id=tid, owner_id=uid)
        # 属主 JWT 解绑(个人任务属主)
        login = await client.post("/api/auth/login", json={
            "username": "ub_owner", "password": "x"})
        h_owner = {"Authorization": f"Bearer {login.json()['access_token']}"}
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers=h_owner, json={"tokenId": None})
        assert r.status_code == 200, r.text
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tpl_id)
            assert tpl.token_id is None
            assert tpl.callback_path_override is None
            inst = await s.get(IntegrationSubscription, inst_id)
            assert inst.paused_reason == "manual"
        # 令牌路径解绑 → 403
        tid2, plain2 = await mk_token(principal_id=uid)
        async with db_module.SessionLocal() as s:
            tpl = await s.get(IntegrationTask, tpl_id)
            tpl.token_id = tid2
            tpl.removed_at = None
            await s.commit()
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers={"Authorization": f"Bearer {plain2}"},
                               json={"tokenId": None})
        assert r.status_code == 403
        # 绑定值非 null → 422
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers=h_owner, json={"tokenId": 123})
        assert r.status_code == 422

    async def test_unbind_pauses_owner_instance_not_min_id(self, client):
        """解绑目标实例显式定位(评审 2026-11-05 P2):个人模板存在
        id 更小的订阅者实例时,解绑暂停必须仍落属主(注册方)实例 ——
        旧实现取「该模板 id 最小的实例」,正确只是靠创建顺序。"""
        uid = await _uid("ub5_owner")
        sub_id = await _uid("ub5_sub", role="user")
        tid, _ = await mk_token(principal_id=uid)
        from tests.helpers import default_space_id

        async with db_module.SessionLocal() as s:
            tpl = IntegrationTask(name="w-sub", owner_id=uid,
                                  project_id=await default_space_id(s, uid),
                                  scenario_id="sc-w", token_id=tid)
            s.add(tpl)
            await s.flush()
            # 订阅者实例先建(id 更小)—— 旧实现会错拿到它
            sub = IntegrationSubscription(
                template_id=tpl.id, holder_id=sub_id, state="idle")
            s.add(sub)
            await s.flush()
            own = IntegrationSubscription(
                template_id=tpl.id, holder_id=uid, state="idle")
            s.add(own)
            await s.commit()
            tpl_id, sub_iid, own_iid = tpl.id, sub.id, own.id
        assert sub_iid < own_iid
        login = await client.post("/api/auth/login", json={
            "username": "ub5_owner", "password": "x"})
        h_owner = {"Authorization": f"Bearer {login.json()['access_token']}"}
        r = await client.patch(f"/api/integration/tasks/{tpl_id}",
                               headers=h_owner, json={"tokenId": None})
        assert r.status_code == 200, r.text
        async with db_module.SessionLocal() as s:
            own_inst = await s.get(IntegrationSubscription, own_iid)
            assert own_inst.state == "paused"
            assert own_inst.paused_reason == "manual"
            # 订阅者实例不受解绑影响(订阅者自己的凭证与令牌无关)
            sub_inst = await s.get(IntegrationSubscription, sub_iid)
            assert sub_inst.state == "idle"
            assert not sub_inst.paused_reason


async def _state_of(inst_id: int) -> str:
    async with db_module.SessionLocal() as s:
        inst = await s.get(IntegrationSubscription, inst_id)
        return inst.state if inst else ""
