"""authz M2b Q2:项目令牌(``kind='project'``)。

钉子:
* 管理面 ``/projects/{pid}/tokens``:仅项目管理员(r5-2.2 同口径,
  Admin+ 非成员不旁路);成员 403 / 非成员 404 / 公共项目 409;
  负责人须是项目管理员;个人令牌面看不到项目令牌;
* 调用:区锁(私有 / 他项目 404)+ 恒用项目凭证 + 范围按项目池;执行
  ``owner_id`` = 负责人、``project_id`` / ``token_id`` 落库;
* 负责人失格 → 401 ``token_holder_invalid``;换绑:本人立即 / 他人待确认
  (确认前按原负责人状态)/ 拒绝;项目删除吊销;
* 集成注册(M5):模板归项目、注册方实例项目源锁定;负责人失格 → 注册
  方实例 ``token_holder_invalid`` 暂停,换绑确认后模板 / 实例迁移并复活。
"""
from __future__ import annotations
import pytest  # noqa: E402

import sqlalchemy as sa

from app.core import db as db_module
from app.core.security import fernet_encrypt

from .helpers import login_user, make_draft, register_and_login, role_headers
from .test_authz_s8_project_credentials import (
    _STEP, _mk_project, _mk_project_credential, _seed_project_scenario, _uid,
)
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

from tests.test_cleanup_s13_live_path_gates import (
    arm_zero_dispatch,
    assert_gate_paused,
    assert_zero_dispatch,
    drive_live,
)


def _bearer(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


async def _issue(client, h, pid: int, *, auth_ids: list[int],
                 principal_id: int | None = None) -> tuple[int, str]:
    body = {"name": "ci", "scope": {"aliases": ["s8-alias"],
                                    "authIds": auth_ids}}
    if principal_id is not None:
        body["principalId"] = principal_id
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


async def _set_role(pid: int, username: str, role: str | None) -> None:
    from app.models.project import ProjectMember
    uid = await _uid(username)
    async with db_module.SessionLocal() as db:
        m = (await db.execute(sa.select(ProjectMember).where(
            ProjectMember.project_id == pid,
            ProjectMember.user_id == uid))).scalar_one_or_none()
        if role is None:
            if m is not None:
                await db.delete(m)
        elif m is None:
            db.add(ProjectMember(project_id=pid, user_id=uid, role=role))
        else:
            m.role = role
        await db.commit()


async def _set_status(pid: int, status: str) -> None:
    from app.models.project import Project
    async with db_module.SessionLocal() as db:
        await db.execute(sa.update(Project).where(
            Project.id == pid).values(status=status))
        await db.commit()


async def _issue_plain(client, h, pid: int) -> int:
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                          json={"name": "t"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


class TestManagement:
    async def test_gates_and_personal_face_hidden(self, client):
        h_a = await register_and_login(client, "q2_ga", "pw123456")
        h_m = await register_and_login(client, "q2_gm", "pw123456")
        h_x = await register_and_login(client, "q2_gx", "pw123456")
        pid = await _mk_project("q2-g", members={"q2_ga": "admin",
                                                 "q2_gm": "member"})
        base = f"/api/projects/{pid}/tokens"
        body = {"name": "t1"}
        assert (await client.post(base, headers=h_m, json=body)
                ).status_code == 403
        assert (await client.post(base, headers=h_x, json=body)
                ).status_code == 404
        # 负责人须是项目管理员
        r = await client.post(base, headers=h_a, json={
            "name": "t1", "principalId": await _uid("q2_gm")})
        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "holder_not_project_admin"
        r = await client.post(base, headers=h_a, json=body)
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        assert r.json()["token"].startswith("gtk_")
        out = (await client.get(base, headers=h_a)).json()
        assert out["items"][0]["principalId"] == await _uid("q2_ga")
        assert out["items"][0]["principalValid"] is True
        assert out["items"][0]["kind"] == "project"
        # 个人令牌面:列表不出现、按 id 404
        mine = (await client.get("/api/access-tokens", headers=h_a)).json()
        assert all(it["id"] != tid for it in mine["items"])
        assert (await client.get(f"/api/access-tokens/{tid}", headers=h_a)
                ).status_code == 404
        # Admin+ 非成员不旁路(2026-11-11 与 S8 凭证同口径收口:
        # 令牌是项目的,不是平台的;404 不泄露存在性)
        h_ops = await role_headers(client, "q2_ops", role="admin")
        assert (await client.get(base, headers=h_ops)).status_code == 404
        # 公共项目 409
        from .test_authz_s8_project_credentials import _public_project_id
        ppid = await _public_project_id()
        r = await client.post(f"/api/projects/{ppid}/tokens", headers=h_ops,
                              json=body)
        assert r.status_code == 409
        # 审计 project.token.write
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            acts = (await db.execute(sa.select(AuditLog.action).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid)))).scalars().all()
        assert "project.token.write" in acts
        # 项目删除最小闭环(0075):令牌行整行处置(行已删)+
        # token.dispose 严格审计同事务在案(不再是吊销留档)
        h_del = await role_headers(client, "q2_del", role="admin")
        pid2 = await _mk_project("q2-del", members={"q2_del": "admin"})
        r = await client.post(f"/api/projects/{pid2}/tokens", headers=h_del,
                              json={"name": "d"})
        tid2 = r.json()["id"]
        assert (await client.delete(f"/api/projects/{pid2}", headers=h_del)
                ).status_code == 204
        from app.models.access_token import AccessToken
        from app.models.permission import AuditLog
        async with db_module.SessionLocal() as db:
            assert await db.get(AccessToken, tid2) is None
            disp = (await db.execute(sa.select(AuditLog).where(
                AuditLog.action == "token.dispose",
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(pid2)))).scalars().all()
            assert len(disp) == 1 and disp[0].detail["count"] == 1


class TestUnifiedGate:
    """授权体系 1c(项目令牌改读表 C)之后的生命周期与被邀请人门。HTTP 特征
    网格(tests/test_authz_gates_grid.py)逐格钉着;这里是本文件自己的钉子。"""

    @pytest.mark.parametrize("status", ["archived", "deleting"])
    async def test_issue_face_frozen_read_and_revoke_stay(self, client, status):
        """签发类(token.manage,扩张)归档起 409 project_not_active —— 修前
        归档项目上签发、续期、换绑、接任都能做(令牌门只封删除中)。吊销
        (token.revoke)是收缩:归档后仍可,删除流程中封闭。查看(token.read)
        与拒绝接任(token.holder.decline,收缩)不冻结。"""
        h_a = await register_and_login(client, "q2l_a", "pw123456")
        h_c = await register_and_login(client, "q2l_c", "pw123456")
        pid = await _mk_project("q2-life", members={
            "q2l_a": "admin", "q2l_c": "admin"})
        base = f"/api/projects/{pid}/tokens"
        tid = await _issue_plain(client, h_a, pid)
        # 归档前发起换绑给另一位管理员 → 待确认(接任面布景)
        r = await client.put(f"{base}/{tid}/holder", headers=h_a,
                             json={"userId": await _uid("q2l_c")})
        assert r.status_code == 200 and r.json()["pending"] is True, r.text
        await _set_status(pid, status)

        frozen = [("POST", "", {"name": "t2"}),
                  ("POST", f"/{tid}/renew", {"ttlDays": 30}),
                  ("POST", f"/{tid}/regenerate", None),
                  ("PUT", f"/{tid}/holder", {"userId": await _uid("q2l_c")})]
        for method, path, body in frozen:
            r = await client.request(method, base + path, headers=h_a, json=body)
            assert r.status_code == 409, (path, r.text)
            assert r.json()["detail"]["code"] == "project_not_active", path
        # 接任是扩张:被邀请人现任项目管理员,项目不 active → 409
        r = await client.post(f"{base}/{tid}/holder/accept", headers=h_c)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        # 查看不冻结
        assert (await client.get(base, headers=h_a)).status_code == 200
        # 吊销:归档后仍可(收缩);删除流程中封闭
        r = await client.delete(f"{base}/{tid}", headers=h_a)
        if status == "archived":
            assert r.status_code == 200, r.text
        else:
            assert r.status_code == 409, r.text
            assert r.json()["detail"]["code"] == "project_not_active"
        # 拒绝接任是收缩:归档后仍可;删除流程中封闭
        r = await client.post(f"{base}/{tid}/holder/decline", headers=h_c)
        assert r.status_code == (200 if status == "archived" else 409), r.text

    async def test_holder_invite_visible_to_invitee_who_must_stay_member(
            self, client):
        """接任 / 拒绝接任的旧门没有任何可见性判定:被移出项目的被邀请人
        照样能拒绝接任(改了令牌行),接任则 409 暴露令牌存在。现在:不是被
        邀请人 404;被邀请人已被移出项目 404;被邀请人还在项目里但已降级
        → 接任 403 behavior_forbidden(上界 token.hold),拒绝 200(不要求
        任何资格)。"""
        h_a = await register_and_login(client, "q2h_a", "pw123456")
        h_b = await register_and_login(client, "q2h_b", "pw123456")
        h_x = await register_and_login(client, "q2h_x", "pw123456")
        pid = await _mk_project("q2-hold", members={"q2h_a": "admin",
                                                    "q2h_b": "admin"})
        base = f"/api/projects/{pid}/tokens"
        tid = await _issue_plain(client, h_a, pid)
        r = await client.put(f"{base}/{tid}/holder", headers=h_a,
                             json={"userId": await _uid("q2h_b")})
        assert r.status_code == 200 and r.json()["pending"] is True, r.text
        not_invitee = [(f"{base}/{tid}/holder/accept", h_a),
                       (f"{base}/{tid}/holder/decline", h_a),
                       (f"{base}/{tid}/holder/accept", h_x),
                       (f"{base}/{tid}/holder/decline", h_x)]
        for url, h in not_invitee:
            r = await client.post(url, headers=h)
            assert r.status_code == 404, r.text
            assert r.json()["detail"]["code"] == "token_not_found"

        # 被邀请后遭降级:接任 403(此前 409 holder_not_project_admin),拒绝仍可
        await _set_role(pid, "q2h_b", "member")
        r = await client.post(f"{base}/{tid}/holder/accept", headers=h_b)
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "behavior_forbidden"
        assert r.json()["detail"]["behavior"] == "token.hold"
        r = await client.post(f"{base}/{tid}/holder/decline", headers=h_b)
        assert r.status_code == 200, r.text

        # 被邀请后遭移出:邀请随项目的可见性一起消失,两个动作都 404
        await _set_role(pid, "q2h_b", "admin")
        r = await client.put(f"{base}/{tid}/holder", headers=h_a,
                             json={"userId": await _uid("q2h_b")})
        assert r.status_code == 200 and r.json()["pending"] is True, r.text
        await _set_role(pid, "q2h_b", None)
        for url in (f"{base}/{tid}/holder/accept", f"{base}/{tid}/holder/decline"):
            r = await client.post(url, headers=h_b)
            assert r.status_code == 404, r.text
            assert r.json()["detail"]["code"] == "not_found"
        from app.models.access_token import AccessToken
        async with db_module.SessionLocal() as db:
            row = await db.get(AccessToken, tid)
            assert row.holder_pending_id == await _uid("q2h_b")   # 待定标记没被改动


class TestCalls:
    async def test_zone_lock_project_pool_and_record(
            self, client, plate_mock: PlateMock, monkeypatch):
        plate_mock.behaviour = "echo"
        h_a = await register_and_login(client, "q2_ca", "pw123456")
        pid = await _mk_project("q2-call", members={"q2_ca": "admin"})
        other = await _mk_project("q2-other", members={"q2_ca": "admin"})
        await _seed_project_scenario(client, h_a, pid, sid="sc-q2")
        await _seed_project_scenario(client, h_a, other, sid="sc-q2-other")
        await client.post("/api/scenarios", headers=h_a,
                          json=make_draft("sc-q2-priv", steps=[_STEP]))
        # 负责人个人池也有 qa1(验证不被取用)
        from app.core.security import fernet_encrypt as _fe
        from app.models import AuthAccount, Environment
        from sqlalchemy import select as _sel
        async with db_module.SessionLocal() as s:
            env = (await s.execute(_sel(Environment.id).where(
                Environment.is_default.is_(True)))).scalar_one()
            s.add(AuthAccount(
                owner_id=await _uid("q2_ca"), system="fin", env_id=env,
                username="me", password_enc=_fe("me"),
                account_fields={"orgNo": "ME"}, is_default=True))
            await s.commit()
        cid = await _mk_project_credential(pid)
        tid, plain = await _issue(client, h_a, pid, auth_ids=[cid])
        hb = _bearer(plain)
        cases: list[dict] = []
        _patch_launch_capture(monkeypatch, cases)
        # 区锁:私有 / 他项目 404
        for sid in ("sc-q2-priv", "sc-q2-other"):
            r = await client.post("/api/runs", headers=hb,
                                  json={"scenarioId": sid})
            assert r.status_code == 404, (sid, r.text)
        # 预览同锁 + 恒项目源
        r = await client.post("/api/runs/preview", headers=hb,
                              json={"scenarioId": "sc-q2"})
        assert r.status_code == 200, r.text
        assert r.json()["auths"]["qa1"]["source"] == "project"
        # 本项目:200,项目凭证注入
        r = await client.post("/api/runs", headers=hb,
                              json={"scenarioId": "sc-q2"})
        assert r.status_code == 201, r.text
        ex_id = r.json()["executionId"]
        from .helpers import wait_until
        await wait_until(lambda: len(cases) >= 1)
        assert cases[0]["config"]["users"]["qa1"]["url"] == "http://proj-auth"
        from app.models.execution import Execution
        async with db_module.SessionLocal() as db:
            ex = await db.get(Execution, ex_id)
        assert ex.owner_id == await _uid("q2_ca")
        assert ex.token_id == tid and ex.project_id_snapshot == pid
        assert ex.config_json["credentialSource"] == "project"
        assert ex.config_json["token"]["projectId"] == pid
        # 请求体带 credentialSource → 422(配方禁令不变)
        r = await client.post("/api/runs", headers=hb, json={
            "scenarioId": "sc-q2", "credentialSource": "personal"})
        assert r.status_code == 422
        # 范围外:范围不含项目凭证 → 403 resource_not_allowed
        tid2, plain2 = await _issue(client, h_a, pid, auth_ids=[])
        r = await client.post("/api/runs", headers=_bearer(plain2),
                              json={"scenarioId": "sc-q2"})
        assert r.status_code == 403, r.text
        # adhoc 仍限个人令牌
        r = await client.post("/api/runs", headers=hb, json={
            "steps": [{"service": "s8-alias", "endpoint": "GET /x"}]})
        assert r.status_code == 403

    async def test_holder_invalid_and_rebind(self, client, plate_mock):
        plate_mock.behaviour = "echo"
        h_a = await register_and_login(client, "q2_ha", "pw123456")
        h_b = await register_and_login(client, "q2_hb", "pw123456")
        pid = await _mk_project("q2-hold", members={"q2_ha": "admin",
                                                    "q2_hb": "admin"})
        await _seed_project_scenario(client, h_a, pid, sid="sc-q2h")
        cid = await _mk_project_credential(pid)
        tid, plain = await _issue(client, h_a, pid, auth_ids=[cid])
        hb = _bearer(plain)
        base = f"/api/projects/{pid}/tokens/{tid}"
        ok = await client.post("/api/runs/preview", headers=hb,
                               json={"scenarioId": "sc-q2h"})
        assert ok.status_code == 200
        # 换绑给乙:待确认;确认前仍按甲(有效)
        r = await client.put(f"{base}/holder", headers=h_a,
                             json={"userId": await _uid("q2_hb")})
        assert r.status_code == 200 and r.json()["pending"] is True
        assert (await client.post("/api/runs/preview", headers=hb, json={
            "scenarioId": "sc-q2h"})).status_code == 200
        # 拒绝 → 清 pending
        r = await client.post(f"{base}/holder/decline", headers=h_b)
        assert r.status_code == 200 and r.json()["holderPendingId"] is None
        # 甲降级 → 401 token_holder_invalid
        await _set_role(pid, "q2_ha", "member")
        r = await client.post("/api/runs/preview", headers=hb,
                              json={"scenarioId": "sc-q2h"})
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_holder_invalid"
        # 乙自己接任:立即生效
        r = await client.put(f"{base}/holder", headers=h_b,
                             json={"userId": await _uid("q2_hb")})
        assert r.status_code == 200 and r.json()["pending"] is False
        assert (await client.post("/api/runs/preview", headers=hb, json={
            "scenarioId": "sc-q2h"})).status_code == 200
        # 非待确认人 accept → 404
        assert (await client.post(f"{base}/holder/accept", headers=h_a)
                ).status_code == 404
        # 负责人改密与项目令牌(D14,清理;按方案建议先行落地,未经裁定)。
        # 修前的规则是「不影响」:持有旧密码的人注册的令牌绕过改密继续
        # 可用。现在与个人令牌同一个开关 —— 默认失效(401
        # token_invalidated),``invalidateTokens`` 关掉才不动;失效后由
        # 项目管理员重新生成即恢复。专项用例见
        # test_cleanup_d14_project_tokens_on_password_change.py。
        r = await client.post("/api/auth/change-password", headers=h_b, json={
            "old_password": "pw123456", "new_password": "Pw654321!x",
            "invalidateTokens": False})
        assert r.status_code == 200, r.text
        assert (await client.post("/api/runs/preview", headers=hb, json={
            "scenarioId": "sc-q2h"})).status_code == 200
        h_b = await login_user(client, "q2_hb", "Pw654321!x")   # logoutOthers 默认开
        r = await client.post("/api/auth/change-password", headers=h_b, json={
            "old_password": "Pw654321!x", "new_password": "Pw123456!x"})
        assert r.status_code == 200, r.text
        r = await client.post("/api/runs/preview", headers=hb,
                              json={"scenarioId": "sc-q2h"})
        assert r.status_code == 401
        assert r.json()["detail"]["code"] == "token_invalidated"


class TestIntegrationRegistration:
    async def test_register_lock_pause_and_rebind_migrate(
            self, client, plate_mock, monkeypatch):
        plate_mock.behaviour = "echo"
        h_a = await register_and_login(client, "q2_ia", "pw123456")
        h_b = await register_and_login(client, "q2_ib", "pw123456")
        pid = await _mk_project("q2-int", members={"q2_ia": "admin",
                                                   "q2_ib": "admin"})
        await _seed_project_scenario(client, h_a, pid, sid="sc-q2i")
        await client.post("/api/scenarios", headers=h_a,
                          json=make_draft("sc-q2i-priv", steps=[_STEP]))
        cid = await _mk_project_credential(pid)
        tid, plain = await _issue(client, h_a, pid, auth_ids=[cid])
        hb = _bearer(plain)
        # 私有场景注册 → 404
        r = await client.post("/api/integration/tasks", headers=hb, json={
            "name": "x", "scenarioId": "sc-q2i-priv",
            "triggerCron": "0 3 * * *"})
        assert r.status_code == 404, r.text
        r = await client.post("/api/integration/tasks", headers=hb, json={
            "name": "q2-tpl", "scenarioId": "sc-q2i",
            "triggerCron": "0 3 * * *"})
        assert r.status_code == 201, r.text
        tpl_id = r.json()["id"]
        from app.models.integration_subscription import (
            IntegrationSubscription,
        )
        from app.models.integration_task import IntegrationTask
        uid_a, uid_b = await _uid("q2_ia"), await _uid("q2_ib")
        async with db_module.SessionLocal() as db:
            tpl = await db.get(IntegrationTask, tpl_id)
            assert tpl.project_id == pid and tpl.owner_id == uid_a
            assert tpl.token_id == tid
            inst = (await db.execute(sa.select(
                IntegrationSubscription).where(
                IntegrationSubscription.template_id == tpl_id))).scalar_one()
            assert inst.holder_id == uid_a
            assert inst.credential_source == "project"
            inst_id = inst.id
        # 注册方实例切个人来源 → 409 credential_source_locked
        # 0071:改选来源 → 带 DTO 预览再提交(锁定腿按 409 收口)
        _sm_a = (await client.get(
            f"/api/integration/tasks/{tpl_id}/subscription-summary",
            headers=h_a)).json()
        _conf_a = dict(_sm_a["confirmation"], credentialSource="personal")
        _pv_a = (await client.post(
            f"/api/integration/tasks/{tpl_id}/subscription/preview",
            headers=h_a, json=_conf_a)).json()
        r = await client.post(f"/api/integration/tasks/{tpl_id}/subscribe",
                              headers=h_a, json={
                                  "confirmation": _conf_a,
                                  "expectedFingerprint":
                                      _pv_a["fingerprint"]})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "credential_source_locked"
        # 负责人(甲)移出项目 → 运行前复核暂停 token_holder_invalid。
        # 活路径:到期的注册方实例被调度认领 → worker 任务体,解析段撞
        # 项目令牌负责人闸、按原因收口(Execution failed + 订阅暂停),
        # 签发 / 握手从不触达(零派发)
        await _set_role(pid, "q2_ia", None)
        probe = await arm_zero_dispatch(monkeypatch)
        ex_id, _ = await drive_live(inst_id, scheduled=True)
        await assert_gate_paused(
            ex_id, inst_id, reason="token_holder_invalid")
        assert_zero_dispatch(probe, ex_id)
        async with db_module.SessionLocal() as db:
            inst = await db.get(IntegrationSubscription, inst_id)
            assert inst.state == "paused"
            assert inst.paused_reason == "token_holder_invalid"
        # 乙接任(本人立即生效)→ 模板 / 实例迁到乙 + 复活
        r = await client.put(f"/api/projects/{pid}/tokens/{tid}/holder",
                             headers=h_b, json={"userId": uid_b})
        assert r.status_code == 200, r.text
        async with db_module.SessionLocal() as db:
            tpl = await db.get(IntegrationTask, tpl_id)
            inst = await db.get(IntegrationSubscription, inst_id)
        assert tpl.owner_id == uid_b
        assert inst.holder_id == uid_b
        assert inst.credential_source == "project"
        assert inst.state == "idle"


class TestExecConfigScope:
    """第五步 5-1 收紧(2026-12-28 用户定):库场景面上项目令牌的执行配置
    **只认令牌所属项目的行** —— 此前行解析对「负责人本人的个人行」放行,
    负责人的个人配置(换用 / 圈定 / carry)会作用到项目池的执行上。"""

    async def test_project_token_cannot_use_the_holders_personal_row(
            self, client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
        from app.models import ComposerRunScheme, ExecConfig

        plate_mock.behaviour = "echo"
        h_a = await register_and_login(client, "q2_cfg", "pw123456")
        pid = await _mk_project("q2-cfg", members={"q2_cfg": "admin"})
        sid = "sc-q2cfg"
        await _seed_project_scenario(client, h_a, pid, sid=sid)
        cid = await _mk_project_credential(pid)
        tid, plain = await _issue(client, h_a, pid, auth_ids=[cid])
        hb = _bearer(plain)
        uid = await _uid("q2_cfg")
        mine = ExecConfig(principal_id=uid, name="我的", payload={"systems": []})
        ours = ExecConfig(project_id=pid, name="本项目", payload={"systems": []})
        async with db_module.SessionLocal() as db:
            db.add_all([mine, ours])
            await db.commit()
            scheme_id = (await db.execute(sa.select(ComposerRunScheme.scheme_id).where(
                ComposerRunScheme.scenario_id == sid,
                ComposerRunScheme.is_default.is_(True)))).scalar_one()
        cases: list[dict] = []
        _patch_launch_capture(monkeypatch, cases)

        # 显式选负责人本人的个人行:发起 404,预览同锁(与派发同一个答案)
        body = {"scenarioId": sid, "execConfigId": mine.id}
        r = await client.post("/api/runs", headers=hb, json=body)
        assert (r.status_code, r.json()["detail"]["code"]) \
            == (404, "exec_config_not_found"), r.text
        r = await client.post("/api/runs/preview", headers=hb, json=body)
        assert (r.status_code, r.json()["detail"]["code"]) \
            == (404, "exec_config_not_found"), r.text
        # 预检:令牌路径、JWT 按这枚令牌的范围(?tokenId)都报配置不可用 ——
        # 结论才是这枚令牌发起会得到的那一个
        item = {"scenarioId": sid, "schemeId": scheme_id, "execConfigId": mine.id}
        r = await client.post("/api/run/precheck", headers=hb, json=[item])
        assert r.status_code == 200, r.text
        assert r.json()[0]["execConfigError"]["code"] == "exec_config_not_found"
        r = await client.post(f"/api/run/precheck?tokenId={tid}", headers=h_a,
                              json=[item])
        assert r.status_code == 200, r.text
        assert r.json()[0]["execConfigError"]["code"] == "exec_config_not_found"
        # JWT 本人(不按令牌)照旧可用自己的个人行 —— JWT 面不变
        r = await client.post("/api/run/precheck", headers=h_a, json=[item])
        assert r.status_code == 200, r.text
        assert r.json()[0]["execConfigError"] is None
        assert r.json()[0]["execConfigId"] == mine.id

        # 本项目的行:照旧放行
        r = await client.post("/api/runs", headers=hb,
                              json={"scenarioId": sid, "execConfigId": ours.id})
        assert r.status_code == 201, r.text

        # 方案固定了负责人本人的个人行:项目令牌发起同样 404(固定失效不回落,
        # 话指向方案)
        async with db_module.SessionLocal() as db:
            await db.execute(sa.update(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == sid,
                ComposerRunScheme.scheme_id == scheme_id)
                .values(exec_config_id=mine.id))
            await db.commit()
        r = await client.post("/api/runs", headers=hb, json={"scenarioId": sid})
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "exec_config_not_found"
        assert "方案固定" in r.json()["detail"]["message"]
