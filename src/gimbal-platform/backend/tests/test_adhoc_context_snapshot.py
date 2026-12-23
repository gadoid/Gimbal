"""执行上下文快照 · 片 C(临时调用):派发时冻结、Worker 只消费
(执行上下文快照专项,台账 §3.147)。

临时调用(个人令牌,``source_type="ad_hoc"``)= 一个单元、无方案无默认层。
此前它被排除在冻结之外:Worker 装载时按条目名再解析一遍、查地址表、查
实例登录口、建 carry —— 入队之后换了账户、挪了部署地址、改了登录口,在途
的执行用的就是改后的那一份;取用的账户被删了,清单里静默少一份凭证照样
下发(执行期才步骤级报错)。派发段算的那一份地址只进了追溯块,不随配方走。

这里钉:

* 派发那一刻冻结的:账户引用(派发段自己取用一次 —— 临时调用不走预检
  硬门,硬门交回的取用结果它没有)、服务地址、登录口、环境;两处落库、
  同一份,里面没有明文;
* 入队之后换了默认账户、挪了部署地址、改了登录口:下发的仍是派发时那
  一份(修复前 Worker 执行时现查,用的是改后的);
* Worker 在快照在场时不解析条目名、不查地址表、不建 carry;
* 引用的账户行已经不在了:整单失败、不下发,原因点名账户;
* 派发窗口里账户解不到了(校验链刚过、派发时已没有):按硬门同码拒发,
  不带着缺一份的清单出门;
* 派发段查地址表失败照旧上抛、不建执行行(升级前的行为不变):临时调用的
  地址在路由层刚过了校验链,这里查不到是故障,不按空地址冻结;
* 带执行配置换用:换算表与生效的那一行(来源 personal)进快照。
"""
from __future__ import annotations

import json

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import AuthAccount, Deployment, Environment, SystemEnvInstance
from app.models.execution import Execution
from app.services import access_token as at_mod

from tests.test_access_tokens import _user_id
from tests.test_adhoc_exec_config_timing import UAT, UAT_USER, _swap_config, _swap_ready
from tests.test_adhoc_run import (
    BASE_URL,
    CRED,
    SERVICE,
    SVC,
    SYSTEM,
    PlateMock,
    _body,
    _patch_launch,
    _post,
    _wait_terminal,
    plate_mock,  # noqa: F401 — 夹具(按对象上的 fixture 标记注册)
    ready,  # noqa: F401 — 夹具
)
from tests.test_execution_context_snapshot import (  # noqa: F401 — 夹具
    _count_queries,
    _frozen,
    worker_gate,
)
from tests.test_precheck_dispatch_consistency import _env

NEW_URL = "https://settle.moved.local"
LOGIN = "https://settle.login.local"
LOGIN_MOVED = "https://settle.moved-login.local"


# ── 布景 ──────────────────────────────────────────────────────────


async def _set_login(url: str) -> None:
    """默认环境的实例登录口(临时调用的账户落在默认环境)。"""
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()
        await s.execute(sa.update(SystemEnvInstance).where(
            SystemEnvInstance.system == SYSTEM,
            SystemEnvInstance.env_id == env).values(login_url=url))
        await s.commit()


async def _move_address() -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(Deployment).where(
            Deployment.base_url == BASE_URL).values(base_url=NEW_URL))
        await s.commit()


async def _default_account_id(uid: int) -> int:
    """派发之前记下默认账户的 id(快照里的账户引用要指向它)。"""
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(AuthAccount.id).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == f"{CRED}-user"))).scalar_one()


async def _swap_default_account(uid: int) -> tuple[int, str]:
    """入队之后换掉默认账户:旧账户让出默认位,新账户顶上 —— 按条目名
    现解析会取到新的那一个。返回 (旧账户 id, 新账户名)。"""
    new_name = f"{CRED}-user-2"
    async with db_module.SessionLocal() as s:
        old = (await s.execute(sa.select(AuthAccount).where(
            AuthAccount.owner_id == uid,
            AuthAccount.username == f"{CRED}-user"))).scalar_one()
        old.is_default = False
        s.add(AuthAccount(
            owner_id=uid, system=SYSTEM, env_id=old.env_id, username=new_name,
            password_enc=fernet_encrypt(f"{CRED}-pass-2"), is_default=True))
        await s.commit()
        return old.id, new_name


async def _adhoc_executions() -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(sa.func.count()).select_from(
            Execution).where(Execution.source_type == "ad_hoc"))).scalar_one()


# ── 按冻结的跑 ─────────────────────────────────────────────────────


async def test_frozen_at_dispatch_and_worker_runs_the_frozen_one(
    client, plate_mock: PlateMock, ready, worker_gate, monkeypatch,  # noqa: F811
):
    """临时调用在派发时冻结账户引用 / 地址 / 登录口,两处同一份;入队之后
    换了默认账户、挪了部署地址、改了登录口,下发的仍是派发时那一份。
    修复前配方里没有执行上下文,Worker 执行时现查,用的是改后的。"""
    await _set_login(LOGIN)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    uid = await _user_id("ad_user")
    old_id = (await _default_account_id(uid))
    r = await _post(client, ready, _body())
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    payload, ctx = await _frozen(ex_id)

    assert ctx is not None, "临时调用的配方里要有执行上下文快照"
    assert ctx == payload["args"]["context"], "任务配方与快照行必须是同一份"
    assert (ctx["v"], ctx["kind"]) == (1, "cases")
    assert ctx["scheme"] is None                       # 没有方案
    assert ctx["execConfig"] == {"id": None, "source": None,
                                 "revision": None, "projection": None}
    assert ctx["env"] == payload["args"]["env_snapshot"]
    assert ctx["aliases"] == [SVC]
    assert ctx["slotMap"] == {} and ctx["bindings"] == {}
    assert ctx["circled"] == [] and ctx["participantMap"] == {}
    assert ctx["rowBindings"] == []
    # 库场景链 / 临时调用的快照不带场景定义(编排单元才带):Worker 用的是
    # 配方里派发时那一份 —— 临时调用没有库存场景,定义只此一份
    assert "definition" not in ctx
    assert payload["args"]["scenario_payload"]["definition"]["meta"]["tags"] == ["adhoc"]
    assert "projectId" not in ctx and "ref" not in ctx
    assert ctx["credProjectId"] is None
    assert ctx["addresses"] == {SVC: {"url": BASE_URL, "source": "alias",
                                      "alias": SVC}}
    ref = ctx["accounts"][SVC]
    assert set(ref) == {"account_id", "credential_version", "entry", "env_id",
                        "system", "base_service", "identity_env_id",
                        "is_default", "login_url"}
    assert ref["account_id"] == old_id
    assert (ref["entry"], ref["system"], ref["base_service"]) == (
        SVC, SYSTEM, SERVICE)
    assert ref["is_default"] is True
    assert ref["login_url"] == LOGIN
    assert isinstance(ref["credential_version"], int)
    # 两处都没有明文:账户用户名、口令、秘密键一律不出现
    for where, blob in (("配方", payload), ("快照行", ctx)):
        text = json.dumps(blob, ensure_ascii=False)
        assert f"{CRED}-user" not in text and f"{CRED}-pass" not in text, where

    _, _new = await _swap_default_account(uid)
    await _move_address()
    await _set_login(LOGIN_MOVED)
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert cases[0]["config"]["services"][SVC] == BASE_URL
    assert cases[0]["config"]["users"][SVC]["username"] == f"{CRED}-user"
    assert cases[0]["config"]["users"][SVC]["password"] == f"{CRED}-pass"
    assert cases[0]["config"]["users"][SVC]["url"] == LOGIN


async def test_worker_does_not_requery_when_frozen(
    client, plate_mock: PlateMock, ready, worker_gate, monkeypatch,  # noqa: F811
):
    """快照在场:Worker 不解析条目名、不查地址表、不建 carry、不扫清单
    (修复前临时调用这四样都在 Worker 里再算一遍)。计数器在 Worker 被挡住
    之后才装上 —— 派发段自己那几次不算。"""
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    r = await _post(client, ready, _body())
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    hits = _count_queries(monkeypatch)
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert hits == {}, f"快照在场时 Worker 不该再解析 / 查表:{hits}"
    assert cases[0]["config"]["users"][SVC]["username"] == f"{CRED}-user"
    assert cases[0]["config"]["services"][SVC] == BASE_URL


async def test_account_deleted_after_enqueue_fails_without_dispatch(
    client, plate_mock: PlateMock, ready, worker_gate, monkeypatch,  # noqa: F811
):
    """派发时取用的账户在入队之后被删了:不下发,整单失败,原因点名账户。
    修复前装载时静默跳过这一条 —— 带着空凭证清单下发,到执行期才步骤级
    报错(这里假引擎照样回通过,收成 done)。"""
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    uid = await _user_id("ad_user")
    acc_id = await _default_account_id(uid)
    r = await _post(client, ready, _body())
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(AuthAccount.id == acc_id))
        await s.commit()
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    assert cases == [], f"账户已不存在,不得下发执行器(实际下发:{len(cases)})"
    reason = ((ex.config_json or {}).get("authFailFast") or {}).get("error") or ""
    assert reason == f"执行未下发,请处理后重新发起:快照引用的账户 #{acc_id} 已不存在", reason
    assert (ex.passed, ex.failed) == (0, 1), (ex.passed, ex.failed)


@pytest.mark.parametrize("change", ["env_id", "system"])
async def test_account_moved_after_enqueue_fails_without_dispatch(
    client, plate_mock: PlateMock, ready, worker_gate, monkeypatch, change,  # noqa: F811
):
    """入队之后取用的账户改挂到别的环境 / 别的系统(第二十七轮评审 P1-02,
    临时调用与库场景链同一个装载面):登录口是派发时冻结的旧坐标,改后的凭证
    不能往那儿发 —— 不下发,整单失败,原因说清是坐标变了。"""
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    uid = await _user_id("ad_user")
    acc_id = await _default_account_id(uid)
    r = await _post(client, ready, _body())
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    values = ({"env_id": await _env(f"adhoc-moved-{change}")}
              if change == "env_id" else {"system": f"{SYSTEM}-moved"})
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(AuthAccount).where(
            AuthAccount.id == acc_id).values(**values))
        await s.commit()
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    assert cases == [], f"账户坐标变了,不得下发执行器(实际下发:{len(cases)})"
    reason = ((ex.config_json or {}).get("authFailFast") or {}).get("error") or ""
    assert reason == (f"执行未下发,请处理后重新发起:快照引用的账户 #{acc_id} "
                      "的所属系统、环境或凭证池已变化"), reason
    assert (ex.passed, ex.failed) == (0, 1), (ex.passed, ex.failed)


# ── 派发段取用一次 ─────────────────────────────────────────────────


async def test_account_gone_in_dispatch_window_is_rejected(
    client, plate_mock: PlateMock, ready, monkeypatch,  # noqa: F811
):
    """校验链刚放行、派发时账户已经解不到(默认位让给了别人、又没有新的默认
    账户):按预检硬门同码 409 ``account_missing`` 拒发,不建执行行 ——
    冻结不许带着缺一份的取用结果出门。修复前这一段不查,任务照常入队,
    Worker 装载时静默少一份凭证下发。"""
    orig = at_mod.check_scope

    async def _drop_then_check(db, token, user_id, used):
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(AuthAccount).where(
                AuthAccount.username == f"{CRED}-user").values(is_default=False))
            await s.commit()
        return await orig(db, token, user_id, used)

    monkeypatch.setattr(at_mod, "check_scope", _drop_then_check)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    r = await _post(client, ready, _body())
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "account_missing", detail
    assert detail["aliases"] == [SVC] and detail["credentialSource"] == "personal"
    assert "凭证管理" in detail["message"], detail
    assert await _adhoc_executions() == 0
    assert cases == []


async def test_address_lookup_failure_at_dispatch_still_raises(
    client, plate_mock: PlateMock, ready, monkeypatch,  # noqa: F811
):
    """派发段查地址表失败照旧上抛(升级前的行为不变):冻结用的是同一次查表,
    这份地址随后就是 Worker 落地址的唯一来源 —— 按空表冻结等于让执行到
    执行器才落不了地址。库场景链照旧降级空表(它的 Worker 此前也是查不到
    不拦执行);临时调用不降级。不建执行行。"""
    from app.services import execution_context as _xc

    async def _boom(_db, *, steps, env):
        raise RuntimeError("address table unavailable")

    monkeypatch.setattr(_xc, "resolve_service_addresses", _boom)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    with pytest.raises(RuntimeError, match="address table unavailable"):
        await _post(client, ready, _body())
    assert await _adhoc_executions() == 0
    assert cases == []


async def test_exec_config_swap_is_frozen(
    client, plate_mock: PlateMock, worker_gate, monkeypatch,  # noqa: F811
):
    """带执行配置换用:换算表与生效的那一行(来源 personal,带执行投影与
    修订号)进快照;账户引用键是换用后的取用条目,注入标签仍是声明名。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_ctx_swap")
    cfg_id = await _swap_config(uid)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    payload, ctx = await _frozen(ex_id)
    assert ctx is not None and ctx == payload["args"]["context"]
    assert ctx["execConfig"]["id"] == cfg_id
    assert ctx["execConfig"]["source"] == "personal"
    assert isinstance(ctx["execConfig"]["revision"], int)
    assert ctx["execConfig"]["projection"], ctx["execConfig"]
    assert ctx["slotMap"] == {SVC: UAT}
    assert ctx["accounts"][UAT]["entry"] == UAT
    assert set(ctx["accounts"]) == {UAT}
    text = json.dumps(ctx, ensure_ascii=False)
    assert UAT_USER not in text and "uat-pass" not in text
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert cases[0]["config"]["users"][SVC]["username"] == UAT_USER   # 换用生效


# ── 冻结前核地址完整性(第二十八轮评审 P2-01)────────────────────────


def test_frozen_address_check_names_only_the_missing():
    """``adhoc_run.check_frozen_addresses``:被引用的服务里没有落到地址的才
    点名;全有地址、没有引用都不抛;错误与校验链的 ``check_addresses`` 同码、
    同文案、同明细。"""
    from app.services import adhoc_run

    one = {SVC: {"url": BASE_URL, "source": "alias", "alias": SVC}}
    adhoc_run.check_frozen_addresses([SVC], one)          # 全有地址:不抛
    adhoc_run.check_frozen_addresses([], {})               # 没有引用:不抛
    with pytest.raises(adhoc_run.AdhocRejected) as e:
        adhoc_run.check_frozen_addresses([SVC, "settle-service-uat"], one)
    assert (e.value.code, e.value.status, e.value.extra) == (
        "adhoc_service_unresolved", 422, {"services": ["settle-service-uat"]})
    assert "settle-service-uat" in e.value.message and SVC not in e.value.message
