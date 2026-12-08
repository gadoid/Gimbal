"""授权体系切片 2e:留痕三件事(方案 §六)。

审计词表 / 通知词表与「授权类通知不可关闭」已随第 0 期落地(对账在
``test_cleanup_n_audit_notification_vocab.py``);这里补行为稿里还没动的三项:

* **审计前值**(§6.2):六个写点的审计行记「改后值 + 改之前」。改之前在落库前
  取 —— 提交之后行上只剩新值;
* **敏感写补审计**(§6.3):此前零审计的六面各留一条。行里只有坐标与改动面:
  凭证口令、拨测回话里的令牌预览、执行配置的载荷值都不落;
* **成员变更通知当事人**(§6.4 第四条,D10):被添加、被改角色、被移出的人各收
  一条,与成员行同一事务;三型是授权类,本人关不掉。

每条都真打端点,再读库里的审计行 / 通知行对。
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from app.core import db as db_module
from app.models.environment import Environment
from app.models.integration_task import IntegrationTask
from app.models.permission import AuditLog, Notification
from app.models.project import ProjectMember
from app.models.project_join_request import ProjectJoinRequest
from app.models.user import User
from app.routers import projects as projects_router
from app.schemas.scenario_composer import RunResponse
from app.services import auth_probe, run_dispatcher
from app.services import notifications as notify_svc
from sqlalchemy import select

from tests.conftest import seed_identity_fixture
from tests.helpers import default_space_id, make_draft, mk_normal_project, role_headers
from tests.inbound_fixtures import mk_task_pair, mk_token, mk_user
from tests.test_adaptation_flow import _patch_flow_ok
from tests.test_adaptation_flow import _seed as _seed_scenario
from tests.test_authz_1g_execution_actions import _seed as _seed_execution

# 夹具按模块命名空间收;用 usefixtures 取,不写同名形参
from tests.test_scenario_composer_plate_integration import plate_mock  # noqa: F401

_A, _M, _U = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER, ProjectMember.ROLE_USER
JOIN = "/api/project-join-requests"


# ── 读数 ─────────────────────────────────────────────────────────────

async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _audits(action: str, resource: str | None = None, **want) -> list[dict]:
    """该动作的审计行(id 升序)→ ``{actor, resource, **detail}``。名称快照在
    detail 的 ``resource_name`` 里(record 统一补的)。``resource`` 按资源列筛,
    ``want`` 按 detail 里的项筛。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(AuditLog).where(
            AuditLog.action == action).order_by(AuditLog.id))).scalars().all()
    return [{"actor": a.actor_id, "resource": a.resource_id, **(a.detail or {})}
            for a in rows
            if (resource is None or a.resource_id == resource)
            and all((a.detail or {}).get(k) == v for k, v in want.items())]


async def _notes(uid: int, type_: str) -> list[dict]:
    """某人收到的某一型通知(id 升序):标题、正文、链接。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(Notification).where(
            Notification.user_id == uid, Notification.type == type_)
            .order_by(Notification.id))).scalars().all()
    return [{"title": n.title, "body": n.body, "link": n.link} for n in rows]


async def _count(action: str, actor: int) -> int:
    """某人名下该动作的审计行数(同一个库里还有别的用例的行)。"""
    async with db_module.SessionLocal() as s:
        return len((await s.execute(select(AuditLog.id).where(
            AuditLog.action == action, AuditLog.actor_id == actor))).scalars().all())


async def _mk_env(name: str) -> int:
    async with db_module.SessionLocal() as s:
        env = Environment(name=name, description="")
        s.add(env)
        await s.commit()
        return env.id


# ── 审计前值(§6.2)───────────────────────────────────────────────────

async def test_member_role_change_records_the_role_before(client):
    pad = await role_headers(client, "e2e_mp_pad")
    await role_headers(client, "e2e_mp_dev")
    pid = await mk_normal_project("e2e-mp", {"e2e_mp_pad": _A, "e2e_mp_dev": _M})
    dev = await _uid("e2e_mp_dev")
    r = await client.patch(f"/api/projects/{pid}/members/{dev}", headers=pad,
                           json={"role": _U})
    assert r.status_code == 200, r.text
    assert await _audits("project.member_role_changed", resource=str(pid)) == [{
        "actor": await _uid("e2e_mp_pad"), "resource": str(pid),
        "resource_name": "e2e-mp", "userId": dev,
        "role": _U, "role_from": _M}]


async def test_project_patch_records_name_and_description_before(client):
    pad = await role_headers(client, "e2e_pp_pad")
    pid = await mk_normal_project("e2e-pp", {"e2e_pp_pad": _A})
    pad_uid = await _uid("e2e_pp_pad")
    base = f"/api/projects/{pid}"
    r = await client.patch(base, headers=pad,
                           json={"name": "e2e-改名后", "description": "新简介"})
    assert r.status_code == 200, r.text
    assert await _audits("project.patched", resource=str(pid)) == [{
        "actor": pad_uid, "resource": str(pid), "resource_name": "e2e-改名后",
        "name": "e2e-改名后", "name_from": "e2e-pp",
        "description": "新简介", "description_from": ""}]
    # 只碰简介的请求:名称那一对不出现,简介的前值是上一次改成的
    r = await client.patch(base, headers=pad, json={"description": "再改"})
    assert r.status_code == 200, r.text
    assert await _audits("project.patched", resource=str(pid),
                         description="再改") == [{
        "actor": pad_uid, "resource": str(pid),
        "resource_name": "e2e-改名后",
        "description": "再改", "description_from": "新简介"}]


async def test_default_environment_change_records_the_one_before(client):
    pad = await role_headers(client, "e2e_de_pad")
    pid = await mk_normal_project("e2e-de", {"e2e_de_pad": _A})
    pad_uid = await _uid("e2e_de_pad")
    first, second = await _mk_env("e2e-env-a"), await _mk_env("e2e-env-b")
    url = f"/api/projects/{pid}/settings"

    async def set_default(body: dict, **expect) -> None:
        r = await client.patch(url, headers=pad, json=body)
        assert r.status_code == 200, r.text
        assert await _audits("project.settings_patched", resource=str(pid),
                             **expect) == [{
            "actor": pad_uid, "resource": str(pid), "resource_name": "e2e-de",
            **expect}]

    await set_default({"defaultEnvironmentId": first},
                      defaultEnvironmentId=first, defaultEnvironmentId_from=None)
    await set_default({"defaultEnvironmentId": second},
                      defaultEnvironmentId=second, defaultEnvironmentId_from=first)
    # 清空:前值是清空之前的那一个 —— 换错了要能查到换之前是哪个
    await set_default({"defaultEnvironmentId": None},
                      defaultEnvironmentId=None, defaultEnvironmentId_from=second)


async def test_credential_writes_record_the_values_before_never_the_password(client):
    pad = await role_headers(client, "e2e_cr_pad")
    pid = await mk_normal_project("e2e-cr", {"e2e_cr_pad": _A})
    pad_uid = await _uid("e2e_cr_pad")
    env = await _mk_env("e2e-env-cr")

    async def create(name: str, system: str = "e2e-sys") -> int:
        r = await client.post(f"/api/projects/{pid}/credentials", headers=pad, json={
            "system": system, "envId": env, "username": name,
            "password": "e2e-pw-before"})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def default_from(cid: int) -> int | None:
        """把这条设为默认,回这一行记的前值(原默认凭证;没有 → None)。"""
        r = await client.post(f"/api/projects/{pid}/credentials/{cid}/default",
                              headers=pad)
        assert r.status_code == 200, r.text
        rows = await _audits("project.credential.write", resource=str(pid),
                             op="default", credentialId=cid)
        return rows[-1]["default_from"]     # 同一条可以设多次:取最新一行

    first, second = await create("ca"), await create("cb")
    r = await client.patch(f"/api/projects/{pid}/credentials/{second}", headers=pad,
                           json={"system": "e2e-sys-2",
                                 "password": "e2e-pw-after",
                                 "accountFields": {"tenant": "t9"}})
    assert r.status_code == 200, r.text
    # 改:碰到的字段全在 changed 里;前值 / 后值只有不敏感的那几列
    (row,) = await _audits("project.credential.write", resource=str(pid), op="update")
    assert (row["actor"], row["credentialId"], row["system"], row["username"]) == (
        pad_uid, second, "e2e-sys-2", "cb")
    assert row["changed"] == ["account_fields", "password", "system"]
    assert row["before"] == {"system": "e2e-sys"}
    assert row["after"] == {"system": "e2e-sys-2"}

    # 设默认:前值是被换下的那一条。默认按 system 分组 —— 刚迁到新 system 的
    # 这一条是头一个,没有前任;再设另一条时,前任就是它
    assert await default_from(second) is None
    third = await create("cc", system="e2e-sys-2")
    assert await default_from(third) == second
    assert await default_from(second) == third
    # 没动过的那个 system 里,原来的默认还在
    assert await default_from(first) is None

    # 口令与 accountFields 的值不进审计行(改前改后都不进)
    dump = json.dumps(await _audits("project.credential.write", resource=str(pid)),
                      ensure_ascii=False)
    for secret in ("e2e-pw-before", "e2e-pw-after", "t9"):
        assert secret not in dump, secret


async def test_combo_update_records_the_values_before(client):
    me = await role_headers(client, "e2e_cb_me")
    uid = await _uid("e2e_cb_me")
    async with db_module.SessionLocal() as s:
        await seed_identity_fixture(
            s, alias="e2e-cb-a", username="u", password="p",
            service="e2e-svc", owner_id=uid)
        await seed_identity_fixture(
            s, alias="e2e-cb-b", username="u2", password="p",
            service="e2e-svc", owner_id=uid, is_default=False)
        space = await default_space_id(s, uid)
    r = await client.post(f"/api/projects/{space}/account-combos", headers=me,
                          json={"name": "c1", "description": "d1", "entries": []})
    assert r.status_code == 201, r.text
    combo = r.json()["id"]
    assert r.json()["revision"] == 1
    combo = r.json()["id"]
    entry_a = {"service": "e2e-svc", "alias": "e2e-cb-a"}
    entry_b = {"service": "e2e-svc", "alias": "e2e-cb-b"}

    r = await client.patch(f"/api/projects/{space}/account-combos/{combo}",
                           headers=me, json={"name": "c2", "description": "d2",
                                             "entries": [entry_a]})
    assert r.status_code == 200 and r.json()["revision"] == 2, r.text
    assert await _audits("account_combo.update", resource=str(combo)) == [{
        "actor": uid, "resource": str(combo), "resource_name": "c2",
        "project_id": space, "name": "c2", "name_from": "c1",
        "description": "d2", "description_from": "d1",
        "entries": [entry_a], "entries_from": [],
        "revision": 2, "revision_from": 1}]
    # 只换条目:名称、说明不出现;版本的前值是上一次的
    r = await client.patch(f"/api/projects/{space}/account-combos/{combo}",
                           headers=me, json={"entries": [entry_b]})
    assert r.status_code == 200 and r.json()["revision"] == 3, r.text
    assert await _audits("account_combo.update", resource=str(combo),
                         revision=3) == [{
        "actor": uid, "resource": str(combo), "resource_name": "c2",
        "project_id": space, "entries": [entry_b], "entries_from": [entry_a],
        "revision": 3, "revision_from": 2}]


async def test_template_patch_by_token_records_the_values_before(client):
    owner = await mk_user("e2e_tok_owner", role="user")
    tid, plain = await mk_token(principal_id=owner, name="e2e-tok")
    tpl, _inst, _owner = await mk_task_pair(
        name="e2e-task", token_id=tid, owner_id=owner)
    # 前值的对照:改之前模板行上的现值
    async with db_module.SessionLocal() as s:
        row = await s.get(IntegrationTask, tpl)
        on_row = {"name": row.name, "triggerCron": row.trigger_cron,
                  "clientRef": row.client_ref}
    r = await client.patch(
        f"/api/integration/tasks/{tpl}",
        headers={"Authorization": f"Bearer {plain}"},
        json={"name": "e2e-renamed", "triggerCron": "0 3 * * *", "clientRef": "ref-2"})
    assert r.status_code == 200, r.text
    # before 的键与 changed 同名:changed 里每个字段都查得到改之前是什么
    (row,) = await _audits("inbound.task.write", task=tpl)
    assert (row["actor"], row["resource"], row["fn"]) == (owner, str(tid), "patch")
    assert row["name"] == "e2e-renamed"
    assert row["changed"] == ["clientRef", "name", "triggerCron"]
    assert on_row["name"] == "e2e-task"
    assert row["before"] == on_row


# ── 敏感写补审计(§6.3)───────────────────────────────────────────────

async def test_project_exec_config_writes_leave_a_row_without_the_payload(client):
    """项目面五个写面各留一条:前值、改动面、从哪条复制、换下的是哪条默认、
    删前的名称;载荷值不落;被拒的写不记。"""
    pad = await role_headers(client, "e2e_ec_pad")
    uid = await _uid("e2e_ec_pad")
    secret = "e2e-carry-s3cr3t"
    # carryOverrides 的值是业务参数,可能内联敏感值:配置行照存,审计行不存
    systems = [{"service": "crm", "bindings": {}, "carryOverrides": {"apiKey": secret}}]
    # me 是项目里的开发者:写项目配置会被拒(见文末)
    me = await role_headers(client, "e2e_ec_me")
    pid = await mk_normal_project("e2e-ec", {"e2e_ec_pad": _A, "e2e_ec_me": _M})
    base = f"/api/projects/{pid}/exec-configs"

    def mine(row: dict, **extra) -> dict:
        return {"actor": uid, "resource": str(row["id"]),
                "resource_name": row["name"], "scope": "project",
                "project_id": pid, **extra}

    async def create(name: str) -> dict:
        r = await client.post(base, headers=pad,
                              json={"name": name, "systems": systems})
        assert r.status_code == 201, r.text
        return r.json()

    main = await create("mine")
    assert await _audits("exec_config.write", resource=str(main["id"])) == [
        mine(main, op="create")]

    # 改:名称与版本的前值 + 碰到的内容面
    r = await client.patch(f"{base}/{main['id']}", headers=pad, json={
        "expectedRevision": 0, "name": "renamed", "description": "d"})
    assert r.status_code == 200, r.text
    renamed = r.json()
    assert await _audits("exec_config.write", resource=str(main["id"]), op="update") == [
        mine(renamed, op="update", name_from="mine", revision_from=0,
             revision=renamed["revision"], changed=["name", "description"])]
    # 空写(只带版本号)不记:什么都没改
    r = await client.patch(f"{base}/{main['id']}", headers=pad, json={
        "expectedRevision": renamed["revision"]})
    assert r.status_code == 200, r.text
    assert len(await _audits("exec_config.write", resource=str(main["id"]))) == 2

    # 复制:记从哪一条复制
    r = await client.post(f"{base}/{main['id']}/copy", headers=pad,
                          json={"name": "copy-of-renamed"})
    assert r.status_code == 201, r.text
    copy = r.json()
    assert await _audits("exec_config.write", resource=str(copy["id"])) == [
        mine(copy, op="copy", source_id=main["id"], source_name="renamed")]

    # 设默认:前值是被换下的那一条(第一次没有默认,前值为空)
    assert (await client.post(f"{base}/{copy['id']}/default",
                              headers=pad)).status_code == 200
    assert (await client.post(f"{base}/{main['id']}/default",
                              headers=pad)).status_code == 200
    (first,) = await _audits("exec_config.write", resource=str(copy["id"]),
                             op="set_default")
    (second,) = await _audits("exec_config.write", resource=str(main["id"]),
                              op="set_default")
    assert (first["default_from"], second["default_from"]) == (None, copy["id"])

    # 删:行已经不在,名称是删前取的
    assert (await client.delete(f"{base}/{copy['id']}",
                                headers=pad)).status_code == 204
    assert await _audits("exec_config.write", resource=str(copy["id"]),
                         op="delete") == [mine(copy, op="delete")]

    # 被拒的写不记:成员动不了项目配置,403 之后没有它的行
    r = await client.post(base, headers=me,
                          json={"name": "theirs", "systems": systems})
    assert r.status_code == 403, r.text
    assert [row for row in await _audits("exec_config.write")
            if row["actor"] == await _uid("e2e_ec_me")] == []

    # 载荷值一条都不落
    dump = json.dumps(await _audits("exec_config.write"), ensure_ascii=False)
    assert secret not in dump
    assert "carryOverrides" not in dump


async def test_personal_exec_config_writes_leave_no_audit_row(client):
    """个人面的执行配置是每个用户自己的常用操作:建、改、复制、设默认、删
    都不记审计,只记项目面(授权体系收尾,台账 §3.83 ③)。"""
    me = await role_headers(client, "e2e_ec_prs")
    uid = await _uid("e2e_ec_prs")
    systems = [{"service": "crm", "bindings": {}, "carryOverrides": {"k": "v"}}]
    base = "/api/exec-configs"

    r = await client.post(base, headers=me, json={"name": "mine", "systems": systems})
    assert r.status_code == 201, r.text
    main = r.json()
    r = await client.patch(f"{base}/{main['id']}", headers=me, json={
        "expectedRevision": 0, "name": "renamed"})
    assert r.status_code == 200, r.text
    r = await client.post(f"{base}/{main['id']}/copy", headers=me,
                          json={"name": "copy-of-renamed"})
    assert r.status_code == 201, r.text
    copy = r.json()
    assert (await client.post(f"{base}/{copy['id']}/default",
                              headers=me)).status_code == 200
    assert (await client.delete(f"{base}/{copy['id']}",
                                headers=me)).status_code == 204

    # 五个写面都打成了,一行都没有:按人没有,按资源也没有
    rows = await _audits("exec_config.write")
    assert [row for row in rows if row["actor"] == uid] == []
    assert [row for row in rows
            if row["resource"] in {str(main["id"]), str(copy["id"])}] == []


async def test_a_probe_leaves_a_row_with_the_outcome_not_the_secret(
        client, monkeypatch):
    me = await role_headers(client, "e2e_pb_me")
    uid = await _uid("e2e_pb_me")
    pad = await role_headers(client, "e2e_pb_pad")
    pid = await mk_normal_project("e2e-pb", {"e2e_pb_pad": _A})
    async with db_module.SessionLocal() as s:
        personal = await seed_identity_fixture(
            s, alias="e2e-pb-a", username="pu", password="e2e-pw-personal",
            service="e2e-svc", system="e2e-sys",
            login_url="http://127.0.0.1:9/login", owner_id=uid)
        project = await seed_identity_fixture(
            s, alias="e2e-pb-b", username="qu", password="e2e-pw-project",
            service="e2e-svc", system="e2e-sys",
            login_url="http://127.0.0.1:9/login", project_id=pid)
        # 没配登录口的系统:拨测在解密之前就返回,不出口,不留痕
        silent = await seed_identity_fixture(
            s, alias="e2e-pb-c", username="su", password="e2e-pw-silent",
            service="e2e-svc-2", system="e2e-sys-2", login_url=None,
            base_url=None, owner_id=uid)
        env = (await s.execute(select(Environment.id).where(
            Environment.name == "测试"))).scalar_one()

    handed: list[tuple] = []

    async def fake_probe(url, username, password):
        handed.append((url, username, password))
        return True, 200, "连通成功,已提取 token(前 12 字符:tok123456789…)"

    monkeypatch.setattr(auth_probe, "probe", fake_probe)
    r = await client.post(f"/api/auths/{personal}/test", headers=me)
    assert r.status_code == 200 and r.json()["ok"] is True
    r = await client.post(f"/api/projects/{pid}/credentials/{project}/test",
                          headers=pad)
    assert r.status_code == 200 and r.json()["ok"] is True
    # 拨测确实把解密后的口令交给了登录口 —— 所以每一次都要留痕
    assert [hand[2] for hand in handed] == ["e2e-pw-personal", "e2e-pw-project"]

    common = {"system": "e2e-sys", "env_id": env, "ok": True, "status_code": 200}
    assert await _audits("credential.probe", resource=str(personal)) == [{
        "actor": uid, "resource": str(personal), "resource_name": "pu",
        "pool": "personal", "project_id": None, **common}]
    assert await _audits("credential.probe", resource=str(project)) == [{
        "actor": await _uid("e2e_pb_pad"), "resource": str(project),
        "resource_name": "qu", "pool": "project", "project_id": pid, **common}]

    # 口令与回话(带令牌预览)不进行
    dump = json.dumps(await _audits("credential.probe"), ensure_ascii=False)
    assert "e2e-pw" not in dump and "tok123456789" not in dump

    # 没配登录口:不出网、不解密,也就没有审计行
    r = await client.post(f"/api/auths/{silent}/test", headers=me)
    assert r.status_code == 200 and r.json()["ok"] is False
    assert len(handed) == 2
    assert await _audits("credential.probe", resource=str(silent)) == []


async def test_execution_cancel_and_delete_leave_a_row(client):
    me = await role_headers(client, "e2e_ex_me")
    uid = await _uid("e2e_ex_me")
    # 排着没人领的僵尸单:取消立即终态化,然后可以删
    eid = await _seed_execution("e2e_ex_me", source="adhoc", status="queued")
    trail = {"actor": uid, "resource": str(eid), "execution": eid,
             "scenario_id": None, "source_type": "ad_hoc"}

    r = await client.post(f"/api/executions/{eid}/cancel", headers=me)
    assert r.status_code == 200 and r.json()["status"] == "canceled", r.text
    assert await _audits("execution.cancel", resource=str(eid)) == [
        {**trail, "status_at_cancel": "queued"}]
    assert (await client.delete(f"/api/executions/{eid}", headers=me)).status_code == 204
    # 整单删了之后这条执行是什么就查不到:坐标是删前取的
    assert await _audits("execution.delete", resource=str(eid)) == [
        {**trail, "status": "canceled"}]

    # 终态单不可取消:409 之后没有新的取消行
    done_id = await _seed_execution("e2e_ex_me", source="adhoc", status="done")
    r = await client.post(f"/api/executions/{done_id}/cancel", headers=me)
    assert r.status_code == 409, r.text
    assert await _audits("execution.cancel", resource=str(done_id)) == []

    # 令牌通道照旧只记 inbound.run 那一条,不再叠一条 execution.cancel
    tid, plain = await mk_token(principal_id=uid, name="e2e-ex-tok")
    tok_eid = await _seed_execution("e2e_ex_me", source="adhoc", status="queued",
                                    token_id=tid)
    r = await client.post(f"/api/executions/{tok_eid}/cancel", headers={
        "Authorization": f"Bearer {plain}"})
    assert r.status_code == 200, r.text
    assert await _audits("execution.cancel", resource=str(tok_eid)) == []
    assert len(await _audits("inbound.run", fn="cancel", execution=tok_eid)) == 1


@pytest.mark.usefixtures("plate_mock")
async def test_a_rerun_records_which_execution_came_out_of_which(
        client, monkeypatch):
    me = await role_headers(client, "e2e_rr_me")
    uid = await _uid("e2e_rr_me")
    pid = await mk_normal_project("e2e-rr", {"e2e_rr_me": _M})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=me,
                          json=make_draft("sc-e2e-rr", steps=[{"id": "s1"}]))
    assert r.status_code == 201, r.text
    eid = await _seed_execution(
        "e2e_rr_me", pid=pid, scenario_id="sc-e2e-rr", status="done",
        config={"runId": "r-1", "scenarioId": "sc-e2e-rr"})

    # 发起本身不在这里验(它有自己的用例):只看新执行 id 有没有进审计行
    async def fake_dispatch(session, *, user_id, req, **kw):
        return RunResponse(runId="r-2", execution_id=424242)

    monkeypatch.setattr(run_dispatcher, "dispatch_run", fake_dispatch)
    r = await client.post(f"/api/executions/{eid}/rerun", headers=me)
    assert r.status_code == 201 and r.json()["executionId"] == 424242, r.text
    assert await _audits("execution.rerun", resource=str(eid)) == [{
        "actor": uid, "resource": str(eid), "resource_name": "sc-e2e-rr",
        "execution": eid, "scenario_id": "sc-e2e-rr", "source_type": "scenario",
        "rerun_as": 424242}]
    # 看不见这条执行的人重跑不了:404 之后没有第二行
    outsider = await role_headers(client, "e2e_rr_out")
    r = await client.post(f"/api/executions/{eid}/rerun", headers=outsider)
    assert r.status_code == 404, r.text
    assert len(await _audits("execution.rerun", resource=str(eid))) == 1


async def test_an_adaptation_submit_leaves_a_row_only_when_it_lands(client, monkeypatch):
    me = await role_headers(client, "e2e_af_me")
    uid = await _uid("e2e_af_me")
    await _seed_scenario("sc-e2e-af", owner_id=uid)
    await _seed_scenario("sc-e2e-af2", owner_id=uid)
    _patch_flow_ok(monkeypatch)
    submit = {"scenarioId": "sc-e2e-af", "ops": [],
              "targetRevision": "1.0#2", "saveMode": "direct"}

    r = await client.post("/api/adaptations/submit", headers=me, json=submit)
    assert r.status_code == 200, r.text
    direct = r.json()
    common = {"actor": uid, "system": "fin", "from": "1.0#1", "to": "1.0#2",
              "ops": 0, "kind": "correction"}
    assert await _audits("adaptation.submit", resource="sc-e2e-af") == [{
        **common, "resource": "sc-e2e-af", "save_mode": "direct",
        "batch_id": direct["batch_id"]}]

    r = await client.post("/api/adaptations/submit", headers=me, json={
        **submit, "scenarioId": "sc-e2e-af2", "saveMode": "copy"})
    assert r.status_code == 200, r.text
    copy = r.json()
    assert await _audits("adaptation.submit", resource="sc-e2e-af2") == [{
        **common, "resource": "sc-e2e-af2", "save_mode": "copy",
        "batch_id": copy["batch_id"], "copy_scenario_id": copy["new_scenario_id"]}]

    # 没写成的提交不记:场景不存在(R22 编辑权先判,不可读与不存在同形 403)
    r = await client.post("/api/adaptations/submit", headers=me, json={
        **submit, "scenarioId": "sc-e2e-no-such"})
    assert r.status_code == 403, r.text
    assert await _count("adaptation.submit", uid) == 2

    # 被保存检查挡下的也不记(R14:评审项没确认)
    from copy import deepcopy

    from app.services import scenario_store
    async with db_module.SessionLocal() as s:
        row = await scenario_store.get_row(s, "sc-e2e-af2")
        payload = deepcopy(row.payload)
        payload["assertion_registry"] = {"entries": [{
            "id": "r1", "name": "n",
            "path": {"stepIndex": 0, "source": "response",
                     "jsonpath": "$.gone"}, "value": 1, "asserts": []}]}
        row.payload = payload
        await s.commit()
    body = {**submit, "scenarioId": "sc-e2e-af2", "saveMode": "direct"}
    r = await client.post("/api/adaptations/submit", headers=me, json=body)
    assert r.status_code == 409, r.text
    assert await _count("adaptation.submit", uid) == 2
    r = await client.post("/api/adaptations/submit", headers=me,
                          json={**body, "reviewConfirmed": True})
    assert r.status_code == 200, r.text
    assert await _count("adaptation.submit", uid) == 3


# ── 成员变更通知当事人(§6.4 第四条,D10)────────────────────────────────

async def test_member_changes_notify_the_party_and_nobody_else(client):
    pad = await role_headers(client, "e2e_nt_pad")
    await role_headers(client, "e2e_nt_dev")
    ro_h = await role_headers(client, "e2e_nt_ro")
    pid = await mk_normal_project("e2e-nt", {"e2e_nt_pad": _A})
    dev, ro = await _uid("e2e_nt_dev"), await _uid("e2e_nt_ro")
    base = f"/api/projects/{pid}/members"
    link = f"/projects/{pid}"

    # 添加:当事人收一条,写明是谁加的、成了什么角色
    r = await client.post(base, headers=pad, json={"userId": dev, "role": _M})
    assert r.status_code == 201, r.text
    assert await _notes(dev, "project_member.added") == [{
        "title": "你已被添加为项目成员",
        "body": "e2e_nt_pad 把你添加为项目「e2e-nt」的开发者", "link": link}]

    # 改角色:从什么改成什么
    r = await client.patch(f"{base}/{dev}", headers=pad, json={"role": _U})
    assert r.status_code == 200, r.text
    assert await _notes(dev, "project_member.role_changed") == [{
        "title": "项目角色已变更",
        "body": "e2e_nt_pad 把你在项目「e2e-nt」的角色从开发者改为只读成员",
        "link": link}]
    # 改成原角色是空操作:不再发
    r = await client.patch(f"{base}/{dev}", headers=pad, json={"role": _U})
    assert r.status_code == 200, r.text
    assert len(await _notes(dev, "project_member.role_changed")) == 1

    # 移出:当事人收一条;之后不再是成员
    assert (await client.delete(f"{base}/{dev}", headers=pad)).status_code == 204
    assert await _notes(dev, "project_member.removed") == [{
        "title": "你已被移出项目",
        "body": "e2e_nt_pad 把你移出了项目「e2e-nt」", "link": "/projects"}]

    # 操作者与旁观者一条都不收
    for type_ in ("project_member.added", "project_member.role_changed",
                  "project_member.removed"):
        assert await _notes(await _uid("e2e_nt_pad"), type_) == []
        assert await _notes(ro, type_) == []

    # 自助退出不发:当事人就是操作者,自己刚做过的事不用再通知自己
    assert (await client.post(base, headers=pad,
                              json={"userId": ro, "role": _U})).status_code == 201
    assert len(await _notes(ro, "project_member.added")) == 1
    assert (await client.post(f"{base}/leave", headers=ro_h)).status_code == 204
    assert await _notes(ro, "project_member.removed") == []


async def test_member_notifications_cannot_be_switched_off(client):
    """三型都是授权类:偏好里存不上,创建期过滤也拦不住 —— 成员资格变了,
    当事人必须知道。"""
    me = await role_headers(client, "e2e_nt_off")
    uid = await _uid("e2e_nt_off")
    types = ["project_member.added", "project_member.role_changed",
             "project_member.removed"]
    assert set(types) <= set(notify_svc.NOTIFICATION_ALWAYS_ON)
    r = await client.put("/api/notifications/preferences", headers=me,
                         json={"off": [*types, "announcement"]})
    assert r.status_code == 200, r.text
    assert r.json()["off"] == ["announcement"]
    async with db_module.SessionLocal() as s:
        for type_ in types:
            got = await notify_svc.create_notification(
                s, user_id=uid, type_=type_, title="授权类照常入库")
            assert got is not None, type_


async def test_the_approval_path_keeps_its_own_single_notification(client):
    """申请被批准那条路早已通知申请人(``project_join.approved``):批准落
    成员行时不经手动添加的端点,不会再发一条「你已被添加」。"""
    pad = await role_headers(client, "e2e_jn_pad")
    out = await role_headers(client, "e2e_jn_out")
    pid = await mk_normal_project("e2e-jn", {"e2e_jn_pad": _A})
    out_uid = await _uid("e2e_jn_out")
    r = await client.post(JOIN, headers=out, json={"projectId": pid})
    assert r.status_code == 201 and r.json()["outcome"] == "pending", r.text
    async with db_module.SessionLocal() as s:
        rid = (await s.execute(select(ProjectJoinRequest.id).where(
            ProjectJoinRequest.project_id == pid,
            ProjectJoinRequest.user_id == out_uid))).scalar_one()
    r = await client.post(f"/api/projects/{pid}/join-requests/{rid}/approve",
                          headers=pad, json={})
    assert r.status_code == 200, r.text
    assert len(await _notes(out_uid, "project_join.approved")) == 1
    assert await _notes(out_uid, "project_member.added") == []


# ── 结构守卫 ──────────────────────────────────────────────────────────

def test_member_notifications_are_written_in_the_member_transaction():
    """三条通知都在成员行的事务里(commit=False)。写成默认的即时提交,会在写点
    中途提交、放掉刚锁的项目行(评审四轮 P2-8 抓过的那一类),成员写回滚时
    通知也撤不掉。逐个数调用:只遍历找到的调用,三条被删光时循环体一次都不跑。"""
    tree = ast.parse(Path(projects_router.__file__).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and getattr(n.func, "attr", None) == "create_notification"]
    assert len(calls) == 3
    types = set()
    for call in calls:
        kw = {k.arg: k.value for k in call.keywords}
        assert isinstance(kw["commit"], ast.Constant), "commit 须是字面量"
        assert kw["commit"].value is False
        assert isinstance(kw["type_"], ast.Constant), "类型须是字面量"
        types.add(kw["type_"].value)
    assert types == {"project_member.added", "project_member.role_changed",
                     "project_member.removed"}
