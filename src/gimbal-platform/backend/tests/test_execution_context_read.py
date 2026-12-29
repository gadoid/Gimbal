"""执行上下文快照的读面(页面稿 P15;第五步 5-5):``GET /api/executions/{id}/context``。

派发时冻结的执行上下文(``execution_snapshots.execution_context_snapshot``,
纯值、无秘密)此前只有 Worker 消费;这里按读权(ReadableExecution)给出
**脱敏**投影:账户只给账号名,且只给发起人本人 —— 别的读者看到
``masked``,不出 ``account_id`` / ``credential_version``;地址、行级覆盖、
按步骤的 carry 面、配置层的覆盖 / 删除规则、生效配置与环境照实。旧行没有
快照 = ``recorded`` 假,前端写「未记录」,不拿现值补历史。

三种形状:库场景 / 编排单元(``cases_snapshot`` 的 ``v=1``)、集成的解析 DTO
(账户是 ``[{alias, account_id, …}]`` 列表,换用叫 ``slotOverrides``,地址叫
``aliasUrls``)、认不出的(按「记了什么给什么」兜底成空表,不抛)。
"""

from __future__ import annotations

from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models.auth_account import AuthAccount
from app.models.execution import ExecutionSnapshot
from app.models.user import User
from app.services import execution_context_read
from app.services import execution_snapshot as es
from httpx import AsyncClient
from sqlalchemy import delete, select

from tests.execution_seed import seed_execution
from tests.helpers import mk_normal_project, role_headers
from tests.test_exec_config_chain import _default_env_id

_OWNER = "ctx_owner"
_READER = "ctx_reader"
_ADMIN = "ctx_admin"
_SYSTEM = "ctx-erp"
_ENTRY = "maker-zhang"
_LOGIN = "https://login.ctx.example"
_URL = "https://erp.ctx.example"


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _account(uid: int, env: int, username: str) -> int:
    async with db_module.SessionLocal() as s:
        acc = AuthAccount(owner_id=uid, system=_SYSTEM, env_id=env,
                          username=username,
                          password_enc=fernet_encrypt(f"pw-{username}"))
        s.add(acc)
        await s.commit()
        await s.refresh(acc)
        return acc.id


async def _world(client: AsyncClient) -> dict:
    """建人(发起人 / 同项目只读成员 / 项目管理员)、普通项目、环境、账户。"""
    owner_h = await role_headers(client, _OWNER)
    reader_h = await role_headers(client, _READER)
    await role_headers(client, _ADMIN)
    env = await _default_env_id()
    pid = await mk_normal_project("ctx-proj", {_OWNER: "member",
                                              _READER: "user",
                                              _ADMIN: "admin"})
    owner = await _uid(_OWNER)
    return {"owner": owner_h, "reader": reader_h, "env": env, "pid": pid,
            "owner_id": owner, "acc": await _account(owner, env, "zhang.ctx")}


async def _seed(w: dict, snap: dict | None) -> int:
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(s, project_id=w["pid"], owner_id=w["owner_id"],
                                  scenario_id="sc-ctx", status="done")
        s.add(ex)
        await s.flush()
        if snap is not None:
            s.add(ExecutionSnapshot(execution_id=ex.id, source_snapshot={},
                                    execution_context_snapshot=snap))
        await s.commit()
        return ex.id


def _ref(account_id: int, env: int) -> dict:
    return {"account_id": account_id, "credential_version": 1, "entry": _ENTRY,
            "env_id": env, "system": _SYSTEM, "base_service": "erp",
            "identity_env_id": env, "is_default": False, "login_url": _LOGIN}


def _cases(w: dict) -> dict:
    env, acc = w["env"], w["acc"]
    return es.cases_snapshot(
        scheme={"schemeId": "sch-1", "schemeUid": "u-1", "revision": 3},
        exec_config_id=12, exec_revision=4, exec_projection=None,
        exec_source="scheme", bindings={"erp": {"alias": "erp-uat"}},
        slot_map={"maker": _ENTRY}, circled=[_ENTRY], aliases=["maker"],
        participant_map={"maker": _ENTRY},
        env_snapshot={"environmentId": env},
        accounts={_ENTRY: _ref(acc, env)},
        row_bindings=[("maker", _ENTRY, _ref(acc, env))],
        addresses={"erp": {"url": _URL, "source": "deployment",
                           "alias": "erp-prod"}},
        carry_ctx={"step_fields": {2: {"amount": "number"},
                                   1: {"orderNo": "string"}},
                   "service_bindings": {}, "global_defaults": {}},
        carry_overrides={"erp": {"region": "sh"}},
        carry_removals={"erp": {"legacy": True}},
        cred_project_id=5,
        participant_overrides=[{"key": "maker", "display": "制单人",
                                "service": "erp", "label": "maker",
                                "identity": _ENTRY, "originalIdentity": None}])


# ── 没有快照 / 读权 ───────────────────────────────────────────────
async def test_context_not_recorded(client: AsyncClient) -> None:
    """旧行没有快照:recorded 假、shape none、各表为空 —— 不拿现值补。"""
    w = await _world(client)
    ex_id = await _seed(w, None)
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recorded"] is False and body["shape"] == "none"
    assert body["accounts"] == [] and body["addresses"] == []
    assert body["rowBindings"] == [] and body["carrySteps"] == []
    assert body["execConfig"] is None and body["slotMap"] == {}


async def test_context_requires_read_access(client: AsyncClient) -> None:
    """读权与详情同一道:无关的人 404。"""
    w = await _world(client)
    ex_id = await _seed(w, None)
    other = await role_headers(client, "ctx_outsider")
    r = await client.get(f"/api/executions/{ex_id}/context", headers=other)
    assert r.status_code == 404, r.text


async def _env_name(env_id: int) -> str | None:
    from app.models import Environment
    async with db_module.SessionLocal() as s:
        env = await s.get(Environment, env_id)
        return env.name if env is not None else None


# ── 库场景 / 编排单元形状 ─────────────────────────────────────────
async def test_context_cases_shape_for_owner(client: AsyncClient) -> None:
    """发起人本人:账户给账号名;引用 id 与凭证版本不出;步骤按序。"""
    w = await _world(client)
    ex_id = await _seed(w, _cases(w))
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    text = r.text
    body = r.json()
    assert body["recorded"] is True and body["shape"] == "cases"
    # 脱敏:引用 id / 凭证版本 / 口令一个都不出
    assert "account_id" not in text and "credential_version" not in text
    assert "password" not in text
    env_label = await _env_name(w["env"])
    assert body["accounts"] == [{
        "entry": _ENTRY, "username": "zhang.ctx", "masked": False,
        "exists": True, "system": _SYSTEM, "envId": w["env"],
        "envLabel": env_label, "isDefault": False, "loginUrl": _LOGIN}]
    assert body["addresses"] == [{"service": "erp", "url": _URL,
                                 "source": "deployment", "alias": "erp-prod"}]
    assert body["rowBindings"] == [{"slot": "maker", "entry": _ENTRY,
                                    "username": "zhang.ctx", "masked": False,
                                    "exists": True, "system": _SYSTEM,
                                    "envId": w["env"], "envLabel": env_label}]
    assert [s["step"] for s in body["carrySteps"]] == [1, 2]
    assert body["carrySteps"][0]["fields"] == {"orderNo": "string"}
    assert body["carryRules"] == {"overrides": {"erp": {"region": "sh"}},
                                  "removals": {"erp": {"legacy": True}}}
    assert body["execConfig"] == {"id": 12, "source": "scheme", "revision": 4}
    assert body["slotMap"] == {"maker": _ENTRY}
    assert body["circled"] == [_ENTRY]
    assert body["env"] == {"environmentId": w["env"]}
    assert body["credProjectId"] == 5
    assert body["participantOverrides"][0]["key"] == "maker"


async def test_context_masks_usernames_for_other_readers(
    client: AsyncClient,
) -> None:
    """同项目的只读成员看得见执行、看不见账号名(masked);结构照给。"""
    w = await _world(client)
    ex_id = await _seed(w, _cases(w))
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["reader"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recorded"] is True
    acc = body["accounts"][0]
    assert acc["username"] is None and acc["masked"] is True
    assert acc["entry"] == _ENTRY and acc["system"] == _SYSTEM
    assert body["rowBindings"][0]["username"] is None
    assert body["rowBindings"][0]["masked"] is True


async def test_context_account_deleted(client: AsyncClient) -> None:
    """引用的账户行已删:exists 假、账号名空,其余照给(不抛)。"""
    w = await _world(client)
    ex_id = await _seed(w, _cases(w))
    async with db_module.SessionLocal() as s:
        await s.execute(delete(AuthAccount).where(AuthAccount.id == w["acc"]))
        await s.commit()
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    acc = r.json()["accounts"][0]
    assert acc["exists"] is False and acc["username"] is None
    assert acc["masked"] is False and acc["system"] == _SYSTEM


async def test_context_env_label(client: AsyncClient) -> None:
    """环境名按现值带出(envLabel),查不到为空。"""
    w = await _world(client)
    ex_id = await _seed(w, _cases(w))
    async with db_module.SessionLocal() as s:
        from app.models import Environment
        env = await s.get(Environment, w["env"])
        env.name = "上海"
        await s.commit()
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.json()["accounts"][0]["envLabel"] == "上海"


# ── 集成 DTO / 认不出的形状 ───────────────────────────────────────
async def test_context_integration_shape(client: AsyncClient) -> None:
    """集成的解析 DTO:账户按 alias 给账号名,换用读 slotOverrides,地址读
    aliasUrls,生效配置读 execConfig。"""
    w = await _world(client)
    li = await _account(w["owner_id"], w["env"], "li.ctx")
    dto = {"confirmation": "c", "execConfig": {"id": 3, "revision": 2},
           "aliasUrls": {"erp": _URL},
           "accounts": [{"alias": "maker", "account_id": li,
                         "credential_version": 1, "url": None,
                         "token_type": None, "expires_in": None}],
           "slotOverrides": {"maker": "li-entry"}, "credProjectId": None}
    ex_id = await _seed(w, dto)
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["shape"] == "integration" and body["recorded"] is True
    assert body["accounts"] == [{"entry": "maker", "username": "li.ctx",
                                 "masked": False, "exists": True,
                                 "system": None, "envId": None, "envLabel": None,
                                 "isDefault": False, "loginUrl": None}]
    assert body["slotMap"] == {"maker": "li-entry"}
    assert body["execConfig"] == {"id": 3, "source": None, "revision": 2}
    assert body["addresses"] == [{"service": "erp", "url": _URL,
                                 "source": None, "alias": None}]
    assert body["rowBindings"] == [] and body["carrySteps"] == []
    assert "account_id" not in r.text


async def test_context_unknown_shape(client: AsyncClient) -> None:
    """认不出的形状:recorded 真、shape unknown、各表为空,不抛。"""
    w = await _world(client)
    ex_id = await _seed(w, {"v": 99, "foo": 1})
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recorded"] is True and body["shape"] == "unknown"
    assert body["accounts"] == [] and body["slotMap"] == {}


async def test_context_graph_shape_is_named(client: AsyncClient) -> None:
    """Suite 编排执行:快照是按单元冻结的外壳(``kind=graph``、``units`` 列表,每个
    单元一份 cases 形)—— 不是「认不出」。读面点名 shape=graph(这一面不逐单元
    展开,各表为空),前端据实说,不出「快照形状认不出」(第五步收尾,台账 §3.189)。"""
    w = await _world(client)
    ex_id = await _seed(w, es.graph_snapshot([_cases(w)]))
    r = await client.get(f"/api/executions/{ex_id}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recorded"] is True and body["shape"] == "graph"
    assert body["accounts"] == [] and body["slotMap"] == {}
    assert body["addresses"] == [] and body["carrySteps"] == []


async def test_context_integration_rows_show_names_to_dispatch_principal(
    client: AsyncClient,
) -> None:
    """与生产同形的集成执行行:``integration_dispatch`` 建行时不写 ``owner_id``
    (订阅持有人记在 ``principal_id_snapshot``)。2026-12-29 用户裁决:持有人能看
    自身执行的账号名 —— 「发起人本人」在这类行上按**派发时的主体**认;别的读者
    仍是 ``masked``;换绑后的新持有人看换绑前派发的执行也 ``masked``(那不是以其
    为主体派发的)。只改读面的脱敏判定,不动读权与任何能力位(上面那条集成用例
    的种子带 ``owner_id``,与生产不同形)。"""
    w = await _world(client)
    reader_id = await _uid(_READER)
    li = await _account(w["owner_id"], w["env"], "li.ctx")
    dto = {"confirmation": "c",
           "accounts": [{"alias": "maker", "account_id": li,
                         "credential_version": 1, "url": None,
                         "token_type": None, "expires_in": None}],
           "slotOverrides": {}, "aliasUrls": {}, "credProjectId": None}

    async def seed(principal: int, source_id: str) -> int:
        async with db_module.SessionLocal() as s:
            ex = await seed_execution(
                s, project_id=w["pid"], owner_id=None, status="done",
                source_type="integration_subscription", source_id=source_id,
                principal_id_snapshot=principal)
            s.add(ex)
            await s.flush()
            s.add(ExecutionSnapshot(execution_id=ex.id, source_snapshot={},
                                    execution_context_snapshot=dto))
            await s.commit()
            return ex.id

    mine = await seed(w["owner_id"], "7")      # 以持有人为主体派发
    theirs = await seed(reader_id, "8")        # 换绑前以另一位为主体派发

    def account(body: dict) -> dict:
        assert body["shape"] == "integration", body
        return body["accounts"][0]

    r = await client.get(f"/api/executions/{mine}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    assert account(r.json()) == {"entry": "maker", "username": "li.ctx",
                                 "masked": False, "exists": True,
                                 "system": None, "envId": None, "envLabel": None,
                                 "isDefault": False, "loginUrl": None}
    # 同项目的别的成员:照旧隐去
    r = await client.get(f"/api/executions/{mine}/context", headers=w["reader"])
    assert r.status_code == 200, r.text
    assert account(r.json())["masked"] is True
    assert account(r.json())["username"] is None
    # 换绑前以另一位为主体派发的执行:当时的主体看得见,现在的持有人看不见
    r = await client.get(f"/api/executions/{theirs}/context", headers=w["reader"])
    assert r.status_code == 200, r.text
    assert account(r.json())["username"] == "li.ctx"
    r = await client.get(f"/api/executions/{theirs}/context", headers=w["owner"])
    assert r.status_code == 200, r.text
    assert account(r.json())["masked"] is True


# ── 纯函数:按步骤排序 ────────────────────────────────────────────
def test_carry_steps_sorted_numerically() -> None:
    """``carry.step_fields`` 的下标经 JSON 往返是字符串,字典序会把 10 排在 2 前
    —— 读面按数值升序给;认不出的下标跳过。"""
    snap = {"v": 1, "kind": "cases", "accounts": {},
            "carry": {"step_fields": {"10": {"a": "int"}, "2": {"b": "int"},
                                      "1": {"c": "int"}, "x": {"d": "int"}}}}
    out = execution_context_read.project_context(
        snap, mask_usernames=False, account_rows={}, env_names={})
    assert [s["step"] for s in out["carrySteps"]] == [1, 2, 10]
    assert out["carrySteps"][2] == {"step": 10, "fields": {"a": "int"}}
