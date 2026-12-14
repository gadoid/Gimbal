"""T15 / V03 归属边界:个人令牌运行有权限的项目场景(多用户执行改造第 0 批)。

池由入口确定:个人令牌 → 发起人个人凭证池,项目池的同名账户不参与;
项目的默认执行配置照常对令牌执行生效(圈定落档),但不改变凭证归属。
此前没有个人令牌跑项目场景的用例。

* 正例(真引擎):项目成员用个人令牌跑本项目场景。项目池与本人池各有
  一个同名账户(口令不同),服务端看到的是**本人**账户登录的会话;执行
  行记下项目默认配置的圈定集、不带 credentialSource。随后经接口改本人
  账户的口令(原 ID),同一张令牌再跑一次照常通过、用的是新口令 ——
  改口令不要求重签令牌;
* 反例:本人池没有该账户、只有项目池有 —— 409 account_missing,不建
  执行行、不发生登录;令牌请求带 ``credentialSource=project`` 被拒
  (令牌面不带这个字段,个人令牌够不到项目池)。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import AuthAccount, Environment
from app.models.exec_config import ExecConfig
from app.models.execution import Execution

from .conftest import seed_identity_fixture
from .helpers import make_draft, register_and_login_as
from .inbound_fixtures import mk_token
from .test_access_tokens import _gtk, _user_id
from .test_authz_s8_project_credentials import _mk_project
from .test_p35_rollout_fixes import _wait_final
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from .test_v02_identity_isolation import (  # noqa: F401 — stub 是夹具
    _real_engine,
    _stored_text,
    needs_engine,
    stub,
)

SVC = "t15-erp"          # 系统 = 基础服务(桩按路径首段分命名空间)
ALIAS = "t15-ops"        # 身份条目(username-ref)
USER = "ops-user"        # 两个池里同名的账户
ENV = "t15"
PW_PROJECT = "pw-project"
PW_PERSONAL = "pw-personal"
PW_PERSONAL_V2 = "pw-personal-v2"
SID = "sc-t15"


async def _seed(stub_url: str, pid: int, *,
                personal_owner: int | None) -> int | None:
    """条目 + 登录口 + 部署地址 + 项目池账户(口令 = 项目通道);
    ``personal_owner`` 非空时再补本人池账户(口令 = 个人通道),返回其 id。"""
    async with db_module.SessionLocal() as db:
        await seed_identity_fixture(
            db, alias=ALIAS, username=USER, password=PW_PROJECT, service=SVC,
            env_name=ENV, login_url=f"{stub_url}/{SVC}/login",
            base_url=stub_url, project_id=pid, is_default=True)
        if personal_owner is None:
            return None
        env = (await db.execute(sa.select(Environment.id).where(
            Environment.name == ENV))).scalar_one()
        acc = AuthAccount(
            owner_id=personal_owner, system=SVC, env_id=env, username=USER,
            password_enc=fernet_encrypt(PW_PERSONAL), is_default=True)
        db.add(acc)
        await db.commit()
        return acc.id


def _call() -> dict:
    """步骤的服务键写条目名:令牌范围的别名行外键指向身份条目,写基础
    服务名的话令牌永远够不着范围(服务键即别名,地址经条目的基础服务落
    到部署表)。"""
    token = f"${{auth.{ALIAS}.token}}"
    return {
        "kind": "step",
        "call": {"protocol": "http", "service": ALIAS, "method": "POST",
                 "path": f"/{SVC}/echo", "timeout": 60,
                 "headers": {"Authorization": f"Bearer {token}"}},
        "request": {"kind": "request", "body": {"row": "${var.row}"}},
        "strategy": [{"kind": "assertion",
                      "target": "$.call.response.body.data.operator",
                      "operator": "eq", "expected": USER}],
    }


async def _project_default(pid: int) -> None:
    """项目默认执行配置:圈定集 = 条目。"""
    async with db_module.SessionLocal() as db:
        db.add(ExecConfig(
            project_id=pid, name="常设", is_default=True,
            payload={"systems": [{"service": SVC, "aliases": [ALIAS]}]}))
        await db.commit()


async def _token(runner_id: int, account_id: int | None) -> dict:
    """执行人的个人令牌(范围 = 条目 ∪ 本人账户)→ 请求头。"""
    _, plain = await mk_token(
        principal_id=runner_id, scope_aliases=(ALIAS,),
        scope_auths=[account_id] if account_id is not None else [])
    return _gtk(plain)


async def _run(client, headers: dict) -> Execution:
    r = await client.post("/api/runs", headers=headers,
                          json={"scenarioId": SID, "dataSetIds": []})
    assert r.status_code == 201, r.text
    return await _wait_final(r.json()["executionId"])


async def _executions() -> int:
    async with db_module.SessionLocal() as db:
        return len((await db.execute(sa.select(Execution))).scalars().all())


# ── 正例:本人池执行,项目默认配置照常生效 ────────────────────────


@needs_engine
async def test_t15_personal_token_runs_project_scenario_on_own_pool(
    client, plate_mock: PlateMock, real_engine_session, stub,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    _real_engine(plate_mock)
    stub["channels"] = {PW_PERSONAL: "personal", PW_PROJECT: "project",
                        PW_PERSONAL_V2: "personal-v2"}
    owner = await register_and_login_as(client, "t15_own", "pw123456",
                                        role="user")
    runner = await register_and_login_as(client, "t15_run", "pw123456",
                                         role="user")
    pid = await _mk_project("t15", members={"t15_own": "admin",
                                            "t15_run": "member"})
    acc_id = await _seed(stub["url"], pid,
                         personal_owner=await _user_id("t15_run"))
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft(SID, steps=[_call()],
                                          vars_map={"row": "base"}))
    assert r.status_code in (200, 201), r.text
    await _project_default(pid)
    tok = await _token(await _user_id("t15_run"), acc_id)

    ex = await _run(client, tok)
    assert (ex.status, ex.total_runs, ex.passed, ex.failed) == (
        "done", 1, 1, 0), str(ex.config_json)[:300]
    # 项目默认配置对个人令牌执行生效(圈集落档);凭证仍是个人池
    assert ex.config_json["execCircledAliases"] == [ALIAS]
    assert "credentialSource" not in ex.config_json
    assert [(x["user"], x["channel"]) for x in stub["logins"]] == [
        (USER, "personal")]                 # 服务端看到的是本人账户
    assert [x["status"] for x in stub["hits"]] == [200]

    # 改本人账户口令(原 ID):同一张令牌不重签,再跑一次用的是新口令
    r = await client.patch(f"/api/auths/{acc_id}", headers=runner,
                           json={"password": PW_PERSONAL_V2})
    assert r.status_code == 200, r.text
    ex = await _run(client, tok)
    assert (ex.status, ex.passed, ex.failed) == ("done", 1, 0)
    assert [x["channel"] for x in stub["logins"]] == [
        "personal", "personal-v2"]         # 项目池账户始终没被登录过

    blob = await _stored_text(ex.id)
    secrets = [x["token"] for x in stub["logins"]]
    secrets += [PW_PERSONAL, PW_PERSONAL_V2, PW_PROJECT]
    assert not [x for x in secrets if x in blob]
    assert '"Authorization": "***redacted***"' in blob   # 掩码确实启用


# ── 反例:够不到项目池 ─────────────────────────────────────────────


async def test_t15_project_pool_account_is_not_reachable(
    client, plate_mock: PlateMock, stub,  # noqa: F811 — 同上
):
    """本人池没有该账户、项目池有:409 account_missing 点名条目,不建执行
    行、不发生登录(项目池的同名账户不顶上)。令牌请求带
    ``credentialSource=project`` 被拒 —— 个人令牌没有换池的入口。"""
    owner = await register_and_login_as(client, "t15_ownx", "pw123456",
                                        role="user")
    await register_and_login_as(client, "t15_runx", "pw123456", role="user")
    pid = await _mk_project("t15x", members={"t15_ownx": "admin",
                                             "t15_runx": "member"})
    await _seed(stub["url"], pid, personal_owner=None)
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=owner,
                          json=make_draft(SID, steps=[_call()],
                                          vars_map={"row": "base"}))
    assert r.status_code in (200, 201), r.text
    tok = await _token(await _user_id("t15_runx"), None)

    r = await client.post("/api/runs", headers=tok, json={
        "scenarioId": SID, "dataSetIds": []})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "account_missing"
    assert det["aliases"] == [ALIAS]

    r = await client.post("/api/runs", headers=tok, json={
        "scenarioId": SID, "dataSetIds": [], "credentialSource": "project"})
    assert r.status_code == 422, r.text
    det = r.json()["detail"]
    assert det["code"] == "inbound_field_not_allowed"
    assert "credentialSource" in det["fields"]

    assert await _executions() == 0
    assert stub["logins"] == [] and stub["hits"] == []
