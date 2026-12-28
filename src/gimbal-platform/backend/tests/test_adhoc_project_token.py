"""项目令牌的临时调用(第五步 5-1 · Q07,2026-12-28 用户评审定)。

此前临时调用只对个人令牌开放(项目令牌 403 ``adhoc_personal_token_only``)。
本片起闸按 ``access_tokens.allow_adhoc`` 判:个人令牌签发即授予(存量由
迁移 0084 回填,行为不变);项目令牌缺省不授予,项目管理员显式开启
(签发时勾选,或 ``PUT /projects/{pid}/tokens/{tid}/adhoc``),写审计。

这里钉:

* **授予**:未授予 403 ``adhoc_not_granted``(先于结构校验,不建执行行);
  JWT 照旧 ``adhoc_personal_token_only``;闸是这一位不是令牌种类(个人令牌
  没被授予同样 403);开关幂等、值没变不写审计、已吊销 409 ``token_revoked``,
  能力位 ``setAdhoc`` 与签发类同档;
* **项目池**(T14):身份条目与账户只在项目池取用 —— 项目池没有、负责人
  个人池有同名账户时 422 ``identity_missing``,不回落;两池都有同名账户时
  执行器拿到的是项目池那一份(口令不同);令牌范围按项目池账户比;
* **执行配置钉本项目**:负责人本人的个人行、他项目的项目行都 404
  ``exec_config_not_found``;本项目的行 201,来源 ``project``;没显式选时
  取本项目默认行(来源 ``project_default``),圈定按它的圈定集判
  (409 ``identity_not_circled``);没有默认行只按令牌范围;
* **执行记录**:属主 = 负责人、不归属项目(``project_id`` 空,与个人令牌的
  临时调用同形)、``identityMode=project``、凭证来源记 project。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import AuthAccount, Environment, ExecConfig, Execution
from app.models.permission import AuditLog

from tests.helpers import mk_normal_project, role_headers
from tests.inbound_fixtures import mk_token
from tests.test_access_tokens import _user_id
from tests.test_adhoc_run import (
    BASE_URL,
    SERVICE,
    SVC,
    SYSTEM,
    PlateMock,
    _body,
    _patch_launch,
    _plate_ready,
    _post,
    _seed_target,
    _wait_terminal,
    plate_mock,  # noqa: F401 — 夹具(按对象上的 fixture 标记注册)
)
from tests.test_execution_context_snapshot import _frozen

PROJ_USER = "pt-proj-user"
PROJ_PASS = "pt-proj-pass"
PER_PASS = "pt-personal-pass"


# ── 布景 ──────────────────────────────────────────────────────────


async def _default_env() -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()


async def _project_account(pid: int, *, username: str = PROJ_USER,
                           is_default: bool = True) -> int:
    """项目池账户(默认位那一条是条目 ref=default 的取用行)。"""
    async with db_module.SessionLocal() as s:
        a = AuthAccount(
            owner_id=None, project_id=pid, system=SYSTEM,
            env_id=await _default_env(), username=username,
            password_enc=fernet_encrypt(PROJ_PASS), is_default=is_default)
        s.add(a)
        await s.commit()
        return a.id


async def _personal_account(username: str, *, account: str = PROJ_USER) -> None:
    """负责人个人池里的**同名**账户(口令不同)—— 证明取用的是项目池。"""
    async with db_module.SessionLocal() as s:
        s.add(AuthAccount(
            owner_id=await _user_id(username), system=SYSTEM,
            env_id=await _default_env(), username=account,
            password_enc=fernet_encrypt(PER_PASS), is_default=True))
        await s.commit()


def _bearer(plain: str) -> dict:
    return {"Authorization": f"Bearer {plain}"}


async def _issue(client, h: dict, pid: int, *, allow_adhoc: bool = False,
                 with_account: bool = True) -> tuple[int, str]:
    """签一枚项目令牌:范围 = 被调条目(+ 项目池账户)。"""
    auth_ids: list[int] = []
    if with_account:
        async with db_module.SessionLocal() as s:
            auth_ids = list((await s.execute(sa.select(AuthAccount.id).where(
                AuthAccount.project_id == pid,
                AuthAccount.username == PROJ_USER))).scalars().all())
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h, json={
        "name": "ci", "allowAdhoc": allow_adhoc,
        "scope": {"aliases": [SVC], "authIds": auth_ids}})
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


async def _grant(client, h: dict, pid: int, tid: int, allowed: bool = True):
    return await client.put(f"/api/projects/{pid}/tokens/{tid}/adhoc",
                            headers=h, json={"allowed": allowed})


@pytest.fixture
async def pt(client, plate_mock: PlateMock) -> dict:  # noqa: F811
    """被调条目(环境 / 实例线 / 部署)+ 普通项目(负责人 = 项目管理员)+
    项目池账户 + 负责人个人池同名账户 + 一枚**未授予**的项目令牌。
    返回 JWT 头、项目 id、令牌 id、明文。"""
    await _seed_target()
    h = await role_headers(client, "pt_hold")
    pid = await mk_normal_project("pt-adhoc", {"pt_hold": "admin"})
    aid = await _project_account(pid)
    await _personal_account("pt_hold")
    _plate_ready(plate_mock)
    tid, plain = await _issue(client, h, pid)
    return {"h": h, "pid": pid, "tid": tid, "plain": plain, "aid": aid}


async def _adhoc_executions() -> list[Execution]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(Execution).where(
            Execution.source_type == "ad_hoc"))).scalars().all())


async def _audits(action: str, *, tid: int | None = None) -> list[dict]:
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(sa.select(AuditLog).where(
            AuditLog.action == action))).scalars().all()
    return [dict(a.detail or {}) for a in rows
            if tid is None or str(tid) == a.resource_id]


# ── 授予 ──────────────────────────────────────────────────────────


class TestGrant:
    async def test_an_ungranted_project_token_is_refused(self, client, pt):
        """未授予 → 403 adhoc_not_granted,先于结构校验、不建执行行;
        JWT 照旧 adhoc_personal_token_only。"""
        r = await _post(client, _bearer(pt["plain"]), _body())
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "adhoc_not_granted"
        assert await _adhoc_executions() == []
        r = await _post(client, pt["h"], _body())
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "adhoc_personal_token_only"
        assert await _adhoc_executions() == []

    async def test_the_gate_is_the_bit_not_the_kind(self, client, pt):
        """闸是 allow_adhoc 这一位:个人令牌没被授予(直插)同样 403;
        存量个人令牌由迁移 0084 回填(迁移用例钉)。"""
        uid = await _user_id("pt_hold")
        _, plain = await mk_token(principal_id=uid, scope_aliases=(SVC,),
                                  scope_auths=[pt["aid"]], allow_adhoc=False)
        r = await _post(client, _bearer(plain), _body())
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "adhoc_not_granted"
        assert await _adhoc_executions() == []

    async def test_personal_tokens_are_granted_on_issue(self, client, pt):
        """个人令牌签发即授予:列表与详情都带 allowAdhoc=true,审计记一笔。"""
        r = await client.post("/api/access-tokens", headers=pt["h"],
                              json={"name": "mine"})
        assert r.status_code == 201, r.text
        tid = r.json()["id"]
        items = (await client.get("/api/access-tokens", headers=pt["h"])
                 ).json()["items"]
        assert [it["allowAdhoc"] for it in items if it["id"] == tid] == [True]
        detail = await client.get(f"/api/access-tokens/{tid}", headers=pt["h"])
        assert detail.json()["allowAdhoc"] is True
        assert [d for d in await _audits("token.create")
                if d.get("kind") == "personal"][-1]["allow_adhoc"] is True

    async def test_switch_audits_and_is_idempotent(self, client, pt):
        pid, tid, h = pt["pid"], pt["tid"], pt["h"]
        base = f"/api/projects/{pid}/tokens/{tid}"
        detail = (await client.get(base, headers=h)).json()
        assert detail["allowAdhoc"] is False
        assert detail["capabilities"]["setAdhoc"] is True
        # 签发审计记了缺省不授予
        assert [d["allow_adhoc"] for d in await _audits("token.create")
                ] == [False]

        r = await _grant(client, h, pid, tid, True)
        assert r.status_code == 200, r.text
        assert r.json() == {"id": tid, "allowAdhoc": True}
        items = (await client.get(f"/api/projects/{pid}/tokens", headers=h)
                 ).json()["items"]
        assert [it["allowAdhoc"] for it in items] == [True]
        writes = [d for d in await _audits("project.token.write")
                  if d.get("op") == "adhoc"]
        assert [(w["tokenId"], w["allowed"], w["tokenName"]) for w in writes] \
            == [(tid, True, "ci")]
        # 值没变:幂等返回,不写审计
        r = await _grant(client, h, pid, tid, True)
        assert (r.status_code, r.json()["allowAdhoc"]) == (200, True)
        assert len([d for d in await _audits("project.token.write")
                    if d.get("op") == "adhoc"]) == 1
        # 关回去:再记一笔
        r = await _grant(client, h, pid, tid, False)
        assert r.json()["allowAdhoc"] is False
        assert sorted(w["allowed"] for w in await _audits(
            "project.token.write") if w.get("op") == "adhoc") == [False, True]

        # 已吊销 = 终态只读;位随之为假
        assert (await client.delete(base, headers=h)).status_code == 200
        assert (await client.get(base, headers=h)).json(
        )["capabilities"]["setAdhoc"] is False
        r = await _grant(client, h, pid, tid, True)
        assert (r.status_code, r.json()["detail"]["code"]) \
            == (409, "token_revoked")

    async def test_create_with_grant_and_the_management_gate(self, client, pt):
        """签发时可勾选;开关是签发类写面:项目管理员可做、成员 403、非成员
        404(与不存在同形)。"""
        pid, h = pt["pid"], pt["h"]
        tid2, _ = await _issue(client, h, pid, allow_adhoc=True)
        assert (await client.get(f"/api/projects/{pid}/tokens/{tid2}",
                                 headers=h)).json()["allowAdhoc"] is True
        assert [d["allow_adhoc"] for d in await _audits("token.create")] \
            == [False, True]

        member = await role_headers(client, "pt_member")
        outsider = await role_headers(client, "pt_outsider")
        r = await client.post(f"/api/projects/{pid}/members", headers=h,
                              json={"userId": await _user_id("pt_member"),
                                    "role": "member"})
        assert r.status_code in (200, 201), r.text
        url = f"/api/projects/{pid}/tokens/{pt['tid']}/adhoc"
        r = await client.put(url, headers=member, json={"allowed": True})
        assert (r.status_code, r.json()["detail"]["code"]) \
            == (403, "behavior_forbidden")
        assert (await client.put(url, headers=outsider,
                                 json={"allowed": True})).status_code == 404
        assert (await client.get(f"/api/projects/{pid}/tokens/{pt['tid']}",
                                 headers=h)).json()["allowAdhoc"] is False


# ── 项目池 ────────────────────────────────────────────────────────


class TestProjectPool:
    async def test_the_holder_personal_pool_does_not_participate(
        self, client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
    ):
        """项目池没有这个账户、负责人个人池有**同名**账户 → 422
        identity_missing(文案指向项目凭证池),不回落个人池、不建执行行;
        项目池登记并纳入范围后放行。"""
        await _seed_target()
        h = await role_headers(client, "pt_pool")
        pid = await mk_normal_project("pt-pool", {"pt_pool": "admin"})
        await _personal_account("pt_pool")
        _plate_ready(plate_mock)
        tid, plain = await _issue(client, h, pid, allow_adhoc=True,
                                  with_account=False)
        r = await _post(client, _bearer(plain), _body())
        assert r.status_code == 422, r.text
        d = r.json()["detail"]
        assert d["code"] == "identity_missing" and d["aliases"] == [SVC]
        assert "项目凭证池" in d["message"] and "个人" not in d["message"]
        assert await _adhoc_executions() == []

        aid = await _project_account(pid)
        assert (await client.put(f"/api/projects/{pid}/tokens/{tid}/scope",
                                 headers=h,
                                 json={"aliases": [SVC], "authIds": [aid]})
                ).status_code == 200
        _patch_launch(monkeypatch, [])
        r = await _post(client, _bearer(plain), _body())
        assert r.status_code == 201, r.text

    async def test_granted_token_runs_on_the_project_pool(
        self, client, pt, monkeypatch,
    ):
        """两池都有同名账户(口令不同):执行器拿到的是项目池那一份;
        执行属主 = 负责人、不归属项目;凭证来源与快照都记项目池;
        没显式选配置 = 零配置(来源空),只按令牌范围。"""
        assert (await _grant(client, pt["h"], pt["pid"], pt["tid"])
                ).status_code == 200
        cases: list[dict] = []
        _patch_launch(monkeypatch, cases)
        r = await _post(client, _bearer(pt["plain"]), _body(clientRef="ci-1"))
        assert r.status_code == 201, r.text
        assert r.json()["identityMode"] == "project"
        ex_id = r.json()["executionId"]
        ex = await _adhoc_executions()
        assert [e.id for e in ex] == [ex_id]
        ex = ex[0]
        assert ex.source_type == "ad_hoc"
        assert ex.owner_id == await _user_id("pt_hold")
        assert ex.project_id_snapshot is None   # 临时调用不归属项目(ck 钉死)
        assert ex.token_id == pt["tid"]
        cfg = ex.config_json or {}
        assert cfg["token"]["kind"] == "project"
        assert cfg["credentialSource"] == "project"
        _, ctx = await _frozen(ex_id)
        assert ctx["credProjectId"] == pt["pid"]
        assert ctx["execConfig"] == {"id": None, "source": None,
                                     "revision": None, "projection": None}
        assert ctx["circled"] == []
        ex = await _wait_terminal(ex_id)
        assert ex.status == "done", str(ex.config_json)[:300]
        users = cases[0]["config"]["users"][SVC]
        assert (users["username"], users["password"]) == (PROJ_USER, PROJ_PASS)
        assert cases[0]["config"]["services"][SVC] == BASE_URL

    async def test_scope_compares_project_pool_accounts(self, client, pt):
        """令牌范围只有条目、没有项目池账户 → 403 resource_not_allowed
        (点名项目池那一个账户),记 inbound.denied;补上账户后放行。"""
        await _grant(client, pt["h"], pt["pid"], pt["tid"])
        await client.put(f"/api/projects/{pt['pid']}/tokens/{pt['tid']}/scope",
                         headers=pt["h"],
                         json={"aliases": [SVC], "authIds": []})
        r = await _post(client, _bearer(pt["plain"]), _body())
        assert r.status_code == 403, r.text
        det = r.json()["detail"]
        assert det["code"] == "resource_not_allowed"
        assert [m["kind"] for m in det["missing"]] == ["auth"]
        denied = [d for d in await _audits("inbound.denied")]
        assert denied and denied[-1]["reason"] == "resource_not_allowed"
        assert await _adhoc_executions() == []

        assert (await client.put(
            f"/api/projects/{pt['pid']}/tokens/{pt['tid']}/scope",
            headers=pt["h"],
            json={"aliases": [SVC], "authIds": [pt["aid"]]})).status_code == 200
        r = await _post(client, _bearer(pt["plain"]), _body())
        assert r.status_code == 201, r.text


# ── 执行配置 ──────────────────────────────────────────────────────


def _row(*, service: str = SERVICE, aliases: tuple = ()) -> dict:
    return {"service": service, "aliases": list(aliases), "bindings": {}}


async def _add_rows(*rows: ExecConfig) -> None:
    async with db_module.SessionLocal() as s:
        s.add_all(rows)
        await s.commit()


async def _set_aliases(row_id: int, aliases: tuple) -> None:
    async with db_module.SessionLocal() as s:
        cfg = await s.get(ExecConfig, row_id)
        systems = [dict(x) for x in (cfg.payload or {}).get("systems") or []]
        systems[0]["aliases"] = list(aliases)
        cfg.payload = {"systems": systems}
        await s.commit()


class TestExecConfig:
    async def test_pinned_to_the_token_project(self, client, pt, monkeypatch):
        """负责人本人的个人行、他项目的项目行 → 404 exec_config_not_found;
        本项目的行 → 201,快照记它的 id、来源 project。"""
        await _grant(client, pt["h"], pt["pid"], pt["tid"])
        uid = await _user_id("pt_hold")
        other = await mk_normal_project("pt-other", {"pt_hold": "admin"})
        mine = ExecConfig(principal_id=uid, name="我的", payload={"systems": []})
        theirs = ExecConfig(project_id=other, name="别项目的",
                            payload={"systems": []})
        ours = ExecConfig(project_id=pt["pid"], name="本项目",
                          payload={"systems": [_row()]})
        await _add_rows(mine, theirs, ours)
        for bad in (mine.id, theirs.id):
            r = await _post(client, _bearer(pt["plain"]),
                            {**_body(), "execConfigId": bad})
            assert r.status_code == 404, (bad, r.text)
            assert r.json()["detail"]["code"] == "exec_config_not_found"
        assert await _adhoc_executions() == []

        _patch_launch(monkeypatch, [])
        r = await _post(client, _bearer(pt["plain"]),
                        {**_body(), "execConfigId": ours.id})
        assert r.status_code == 201, r.text
        _, ctx = await _frozen(r.json()["executionId"])
        assert ctx["execConfig"]["id"] == ours.id
        assert ctx["execConfig"]["source"] == "project"

    async def test_circled_follows_the_project_default_row(
        self, client, pt, monkeypatch,
    ):
        """没显式选配置:取本项目默认行(来源 project_default);圈定集不含
        被调条目 → 409 identity_not_circled(与硬门同码同明细);纳入后放行,
        快照记圈定与那一行;显式选本项目另一行(无圈定)→ 只按令牌范围。"""
        await _grant(client, pt["h"], pt["pid"], pt["tid"])
        default = ExecConfig(project_id=pt["pid"], name="常设", is_default=True,
                             payload={"systems": [_row(aliases=("pt-other",))]})
        plain_row = ExecConfig(project_id=pt["pid"], name="无圈定",
                               payload={"systems": [_row()]})
        await _add_rows(default, plain_row)
        r = await _post(client, _bearer(pt["plain"]), _body())
        assert r.status_code == 409, r.text
        det = r.json()["detail"]
        assert (det["code"], det["aliases"]) == ("identity_not_circled", [SVC])
        assert await _adhoc_executions() == []

        # 显式选本项目的另一行:圈定为空,不设闸
        _patch_launch(monkeypatch, [])
        r = await _post(client, _bearer(pt["plain"]),
                        {**_body(), "execConfigId": plain_row.id})
        assert r.status_code == 201, r.text

        # 项目默认行把条目纳入:放行,快照记圈定与那一行
        await _set_aliases(default.id, (SVC, "pt-other"))
        r = await _post(client, _bearer(pt["plain"]), _body())
        assert r.status_code == 201, r.text
        _, ctx = await _frozen(r.json()["executionId"])
        assert ctx["execConfig"]["id"] == default.id
        assert ctx["execConfig"]["source"] == "project_default"
        assert ctx["circled"] == sorted([SVC, "pt-other"])
        assert ctx["slotMap"] == {}          # 默认行不自动换用
