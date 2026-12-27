"""项目凭证的被引用反查(2026-12-23 维护动线收尾,页面稿 P02「查看引用」;台账 §3.150)。

* ``GET /projects/{pid}/credentials/{cid}/references`` —— 与个人池同一实现
  (``auth_references.references``,与池无关):ref 到该账户的身份条目 + 经条目
  取到凭据的场景(模板 = 真依赖;快照只展示);场景名按查看权限过滤,不可见
  的只计数。回包只有条目与场景坐标,没有口令 / 账号扩展字段。
* 门:任意成员可读(表 C ``credential.read``);非成员 404;公共项目 409;别的
  项目的账户 404。
* 列表随行带引用计数(``identityRefCount`` / ``scenarioRefCount``),口径同个人
  池列表(条目按 system + ref 匹配、不看池 —— 「可能取到」的超集;快照不进
  计数);成员视图照给计数。

布景:项目一(admin s8_ra / member s8_rm)有两个账户 u1(该 system 默认)、
u2;项目二(admin s8_r2)。条目 qa1 / s8-alias 是 ref=default(取该 system 的
默认账户 → u1),qa2 是 ref=username u2。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models import ServiceIdentity
from app.models.composer_scenario import ComposerScenario

from .helpers import role_headers
from .test_authz_s8_project_credentials import _env_id, _mk_project, _seed_registry_base

_PW = "p1x2y3z"      # u1 的口令:反查回包里不得出现


def _step(token_expr: str) -> dict:
    return {"kind": "step",
            "call": {"service": "fin-svc", "method": "GET", "path": "/x"},
            "request": {"kind": "request", "body": {"tok": token_expr}},
            "strategy": []}


async def _mk_scenario(client, h, pid: int, sid: str, token_expr: str) -> None:
    from .helpers import make_draft

    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, steps=[_step(token_expr)],
                                          name=sid))
    assert r.status_code in (200, 201), r.text


async def _setup(client):
    h_admin = await role_headers(client, "s8_ra", role="user")
    h_member = await role_headers(client, "s8_rm", role="user")
    h_out = await role_headers(client, "s8_rx", role="user")
    h_p2 = await role_headers(client, "s8_r2", role="user")
    p1 = await _mk_project("s8-ref1", members={"s8_ra": "admin", "s8_rm": "member"})
    p2 = await _mk_project("s8-ref2", members={"s8_r2": "admin"})
    env = await _seed_registry_base()
    base = f"/api/projects/{p1}/credentials"
    # u1:该 (system, env) 首账户即默认 → ref=default 的条目(qa1 / s8-alias)取到它
    r = await client.post(base, headers=h_admin, json={
        "system": "fin", "envId": env, "username": "u1", "password": _PW})
    assert r.status_code == 201, r.text
    u1 = r.json()["id"]
    r = await client.post(base, headers=h_admin, json={
        "system": "fin", "envId": env, "username": "u2", "password": "p2x3y4z"})
    assert r.status_code == 201, r.text
    u2 = r.json()["id"]
    # qa2:ref=username u2
    async with db_module.SessionLocal() as db:
        db.add(ServiceIdentity(alias_name="qa2", base_service="fin-svc",
                               env_id=env, ref_mode="username",
                               ref_username="u2"))
        await db.commit()
    # 场景:项目一里一条模板引用 qa1、一条只有 config.users 快照;项目二里一条模板引用 qa2
    await _mk_scenario(client, h_admin, p1, "sc-ref-tpl", "${auth.qa1.token}")
    await _mk_scenario(client, h_admin, p1, "sc-ref-snap", "static")
    await _mk_scenario(client, h_p2, p2, "sc-ref2-tpl", "${auth.qa2.token}")
    async with db_module.SessionLocal() as db:
        row = (await db.execute(sa.select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-ref-snap"))).scalar_one()
        payload = dict(row.payload or {})
        defn = dict(payload.get("definition") or {})
        cfg = dict(defn.get("config") or {})
        cfg["users"] = {"qa1": {"username": "legacy-u", "password": "legacy-p",
                                "token_type": "Bearer"}}
        defn["config"] = cfg
        payload["definition"] = defn
        row.payload = payload
        await db.commit()
    return {"h_admin": h_admin, "h_member": h_member, "h_out": h_out,
            "p1": p1, "p2": p2, "u1": u1, "u2": u2, "base": base}


class TestReferencesEndpoint:
    async def test_admin_sees_identities_and_readable_scenarios(self, client):
        t = await _setup(client)
        r = await client.get(f"{t['base']}/{t['u1']}/references", headers=t["h_admin"])
        assert r.status_code == 200, r.text
        out = r.json()
        env = await _env_id()
        by_alias = {e["aliasName"]: e for e in out["identityRefs"]}
        assert set(by_alias) == {"qa1", "s8-alias"}
        for e in by_alias.values():
            assert (e["baseService"] == "fin-svc" and e["envId"] == env
                    and e["refMode"] == "default" and e["refUsername"] is None)
        # P02 批量换绑(v0.43):条目行带自己的场景影响 —— qa1 两条可见
        # (模板 + 快照),s8-alias 零引用;聚合口径不变
        qa_vis = {v["scenarioId"]: v["kinds"]
                  for v in by_alias["qa1"]["scenarioRefs"]["visible"]}
        assert qa_vis == {"sc-ref-snap": ["snapshot"],
                          "sc-ref-tpl": ["template"]}
        assert by_alias["qa1"]["scenarioRefs"]["hidden_count"] == 0
        assert by_alias["s8-alias"]["scenarioRefs"] == {
            "visible": [], "hidden_count": 0}
        vis = out["scenarioRefs"]["visible"]
        assert [(v["scenarioId"], v["kinds"]) for v in vis] == [
            ("sc-ref-snap", ["snapshot"]), ("sc-ref-tpl", ["template"])]
        assert out["scenarioRefs"]["hidden_count"] == 0

    async def test_member_can_read_but_not_names_of_other_projects(self, client):
        """成员可读(credential.read);项目二的场景读不到 → 只计数不显名。
        项目一的管理员同样不是项目二的成员 —— 可见性看人,不看池。"""
        t = await _setup(client)
        for h in (t["h_member"], t["h_admin"]):
            r = await client.get(f"{t['base']}/{t['u2']}/references", headers=h)
            assert r.status_code == 200, r.text
            out = r.json()
            assert [i["aliasName"] for i in out["identityRefs"]] == ["qa2"]
            assert out["identityRefs"][0]["refMode"] == "username"
            assert out["identityRefs"][0]["refUsername"] == "u2"
            assert out["scenarioRefs"]["visible"] == []
            assert out["scenarioRefs"]["hidden_count"] == 1

    async def test_response_carries_no_secrets(self, client):
        t = await _setup(client)
        r = await client.get(f"{t['base']}/{t['u1']}/references", headers=t["h_member"])
        assert r.status_code == 200, r.text
        assert _PW not in r.text
        assert "password" not in r.text and "accountFields" not in r.text

    async def test_gates(self, client):
        t = await _setup(client)
        url = f"{t['base']}/{t['u1']}/references"
        # 非成员 404
        r = await client.get(url, headers=t["h_out"])
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
        # 公共项目 409(与列表同一个 closed 答案)
        from app.models.project import Project

        async with db_module.SessionLocal() as db:
            pub = (await db.execute(sa.select(Project.id).where(
                Project.kind == "public"))).scalar_one()
        r = await client.get(f"/api/projects/{pub}/credentials/{t['u1']}/references",
                             headers=t["h_admin"])
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "public_project_no_credentials"
        # 别的项目的账户挂在项目一的路径下 → 404(不暴露存在性)
        async with db_module.SessionLocal() as db:
            from app.core.security import fernet_encrypt
            from app.models.auth_account import AuthAccount

            other = AuthAccount(owner_id=None, project_id=t["p2"], system="fin",
                                env_id=await _env_id(), username="p2-u",
                                password_enc=fernet_encrypt("p3x4y5z"),
                                account_fields={}, is_default=True)
            db.add(other)
            await db.commit()
            other_id = other.id
        r = await client.get(f"{t['base']}/{other_id}/references", headers=t["h_admin"])
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


class TestListCounts:
    async def test_counts_follow_the_personal_list_semantics(self, client):
        """u1:默认账户 → ref=default 的两条目;模板引用 1 个场景(快照不进计数)。
        u2:ref=username 的一条目;项目二的场景照计(计数不看可见性,与个人池同)。"""
        t = await _setup(client)
        for h in (t["h_admin"], t["h_member"]):
            items = {it["id"]: it for it in
                     (await client.get(t["base"], headers=h)).json()["items"]}
            assert items[t["u1"]]["identityRefCount"] == 2
            assert items[t["u1"]]["scenarioRefCount"] == 1
            assert items[t["u2"]]["identityRefCount"] == 1
            assert items[t["u2"]]["scenarioRefCount"] == 1

    async def test_write_responses_do_not_carry_counts(self, client):
        """新建 / 改 / 设默认的回包不是列表,计数恒 0(与个人池写回包同)。"""
        t = await _setup(client)
        r = await client.post(t["base"], headers=t["h_admin"], json={
            "system": "fin", "envId": await _env_id(), "username": "u3",
            "password": "p4x5y6z"})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        assert r.json()["identityRefCount"] == 0
        r = await client.patch(f"{t['base']}/{cid}", headers=t["h_admin"],
                               json={"password": "p5x6y7z"})
        assert r.status_code == 200
        assert r.json()["identityRefCount"] == 0 and r.json()["scenarioRefCount"] == 0
        r = await client.post(f"{t['base']}/{cid}/default", headers=t["h_admin"])
        assert r.status_code == 200 and r.json()["identityRefCount"] == 0
