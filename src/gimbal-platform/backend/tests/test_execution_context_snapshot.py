"""执行上下文快照 · 片 A(库场景链):派发时冻结、Worker 只消费
(执行上下文快照专项,台账 §3.144)。

库场景链此前只有换用表随配方下发:账户按条目名在 Worker 里再解析一遍、
服务地址查表、登录口查实例、carry 建上下文 —— 入队之后改了条目、部署
地址、登录口或 carry,在途的执行静默换成另一套下发;取用的账户被删了,
清单里静默少一份凭证照样下发(执行期才步骤级报错)。

这里钉:

* 冻结的是派发那一刻的:账户引用、服务地址、登录口、carry 上下文 ——
  入队之后改了,在途的执行用的仍是派发时那一份;
* 引用的账户行已经不在了:整单失败、不下发,原因点名账户;
* 快照存两处、同一份(任务配方 ``args.context`` 与
  ``execution_snapshots.execution_context_snapshot``),里面没有明文;
* Worker 在快照在场时不解析条目名、不查地址表、不建 carry、不扫清单;
* 同一份布景下,派发时冻结的快照与派发之后**按请求**再算一遍(导出 / 预览 /
  集成三条链仍在用的 ``prepare_exec`` 解析入口)产物逐项相同 —— 冻结只改
  「什么时候算」,不改「算出来是什么」;
* 升级前入队的配方(没有执行上下文)不再回落到按条目名解析:明确失败、不下发
  (片 C;部署那一版时在途执行须为 0);
* Worker 重启(任务仍在队里、被重新认领)与行级续跑消费的是同一份快照
  (§3.144 验收 (e));
* 重跑:配置 / 换用取首发快照,账户与地址按重跑发起时的现状;
* 行级 ``@slot`` 取用同样冻结;没有取用结果就不出门(完整性守卫)。
"""
from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import (
    AuthAccount,
    Deployment,
    ExecConfig,
    Execution,
    ExecutionJob,
    ExecutionRow,
    ExecutionSnapshot,
    Service,
    ServiceIdentity,
    SystemEnvInstance,
)
from app.services import (
    carry_injection,
    carry_store,
    execution_context,
    execution_snapshot,
    run_dispatcher,
    service_aliases,
)
from app.services import run_prepare as rp
from app.services.env_chain import EnvChoice
from app.services.exec_config import execution_projection

from .helpers import make_draft as _draft
from .helpers import register_and_login
from .test_adhoc_run import _wait_terminal
from .test_authz_m2b_q3_dataset_accounts import _binding, _mk_ds, _seed_alias
from .test_authz_s8_project_credentials import _STEP as _ROW_STEP
from .test_exec_config_chain import _default_env_id, _mk_config, _uid
from .test_precheck_dispatch_consistency import (
    _env,
    _project_default_config,
    _scenario_project_id,
)
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 基础服务(系统同名)。行按用例建在「场景 id 去前缀」的服务上,不与别的
#: 用例共用 —— 改布景不串台。
_OLD_DEP = "https://{}.dep"
_OLD_LOGIN = "https://{}.login"
_NEW_DEP = "https://{}.moved"
_NEW_LOGIN = "https://{}.moved-login"


# ── 布景 ──────────────────────────────────────────────────────────


def _step(alias: str) -> dict:
    return {"kind": "step",
            "call": {"service": alias, "method": "GET", "path": "/x"},
            "request": {"kind": "request", "body": {}}, "strategy": []}


async def _seed(base: str, uid: int, alias: str, username: str) -> int:
    """条目 ``alias``(username-ref → 账户 ``username``;默认环境)+ 主档 /
    实例登录口 / 部署行(幂等)。返回账户 id。"""
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa.select(Service.id).where(
                Service.name == base))).scalar_one_or_none() is None:
            s.add(Service(name=base, system=base, kind="plate"))
            s.add(SystemEnvInstance(
                system=base, env_id=env, login_url=_OLD_LOGIN.format(base)))
            s.add(Deployment(
                base_service=base, env_id=env, base_url=_OLD_DEP.format(base)))
        s.add(ServiceIdentity(alias_name=alias, base_service=base,
                              env_id=env, ref_mode="username",
                              ref_username=username))
        acc = AuthAccount(
            owner_id=uid, system=base, env_id=env, username=username,
            password_enc=fernet_encrypt(f"pw-{username}"), is_default=False)
        s.add(acc)
        await s.commit()
        await s.refresh(acc)
        return acc.id


class _Scene:
    """一个用例的布景:基础服务 ``base``、条目 ``a`` / ``b``(各指一个账户)、
    场景 ``sid``(一步,调条目 ``a``)。"""

    def __init__(self, user: str, sid: str, h: dict, base: str,
                 a: str, b: str, u1: str, u2: str, id_a: int, id_b: int):
        self.user, self.sid, self.h = user, sid, h
        self.base, self.a, self.b, self.u1, self.u2 = base, a, b, u1, u2
        self.id_a, self.id_b = id_a, id_b

    @property
    def dep(self) -> str:
        return _OLD_DEP.format(self.base)

    @property
    def login(self) -> str:
        return _OLD_LOGIN.format(self.base)


async def _pair(client, user: str, sid: str, *, step: dict | None = None,
                vars_map: dict | None = None) -> _Scene:
    h = await register_and_login(client, user, "pw123456")
    uid = await _uid(user)
    tag = sid.removeprefix("sc-")
    base, a, b = f"{tag}-svc", f"{tag}-a", f"{tag}-b"
    u1, u2 = f"{tag}-u1", f"{tag}-u2"
    id_a = await _seed(base, uid, a, u1)
    id_b = await _seed(base, uid, b, u2)
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[step or _step(a)], vars_map=vars_map))
    assert r.status_code in (200, 201), r.text
    return _Scene(user, sid, h, base, a, b, u1, u2, id_a, id_b)


async def _launch(client, sc: _Scene, **extra) -> int:
    """经 POST /api/runs 发起这个场景,返回执行 id。"""
    r = await client.post("/api/runs", headers=sc.h, json=_run_payload(
        scenarioId=extra.pop("scenarioId", sc.sid), dataSetIds=[], **extra))
    assert r.status_code == 201, r.text
    return r.json()["executionId"]


class _Gate:
    """把 Worker 挡在 _fanout 之前:任务已入队、还没装载凭证。"""

    def __init__(self, monkeypatch) -> None:
        self.entered = asyncio.Event()
        self._release = asyncio.Event()
        self._left = asyncio.Event()
        self._closed = False
        orig = run_dispatcher._fanout

        async def _gated(**kw):
            self.entered.set()
            await self._release.wait()
            try:
                if self._closed:       # 用例已经结束:不再往下执行
                    raise RuntimeError("用例已结束,不再装载")
                return await orig(**kw)
            finally:
                self._left.set()

        monkeypatch.setattr(run_dispatcher, "_fanout", _gated)

    async def hold(self) -> None:
        await asyncio.wait_for(self.entered.wait(), 10)

    def open(self) -> None:
        self._release.set()

    async def close(self) -> None:
        self._closed = True
        self._release.set()
        if self.entered.is_set():
            await asyncio.wait_for(self._left.wait(), 10)


@pytest.fixture
async def worker_gate(monkeypatch) -> _Gate:
    gate = _Gate(monkeypatch)
    yield gate
    await gate.close()


async def _frozen(ex_id: int) -> tuple[dict, dict]:
    """(任务配方, 快照行里的执行上下文)。"""
    async with db_module.SessionLocal() as s:
        job = (await s.execute(sa.select(ExecutionJob).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()
        row = (await s.execute(sa.select(
            ExecutionSnapshot.execution_context_snapshot).where(
            ExecutionSnapshot.execution_id == ex_id))).scalar_one()
    return job.payload, row


async def _repoint(alias: str, username: str) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == alias).values(ref_username=username))
        await s.commit()


async def _move_address_and_login(base: str) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(Deployment).where(
            Deployment.base_service == base).values(
            base_url=_NEW_DEP.format(base)))
        await s.execute(sa.update(SystemEnvInstance).where(
            SystemEnvInstance.system == base).values(
            login_url=_NEW_LOGIN.format(base)))
        await s.commit()


def _strip_context_from_payload(monkeypatch) -> None:
    """模拟升级前入队的配方:快照行照落,任务里不带执行上下文。"""
    orig = run_dispatcher._dispatch_job_payload

    def _no_ctx(*a, **kw):
        kw["context"] = None
        return orig(*a, **kw)

    monkeypatch.setattr(run_dispatcher, "_dispatch_job_payload", _no_ctx)


def _silence_claims(monkeypatch):
    """认领通道关着(模拟后端重启:任务入队、还没有 Worker 认领)。返回原认领
    函数,恢复时装回去。"""
    from app.services import execution_queue as eq

    async def _no_claim(db, kinds=eq.TASK_KINDS):
        return None

    real = eq.claim_next
    monkeypatch.setattr(eq, "claim_next", _no_claim)
    return real


def _count_queries(monkeypatch) -> dict[str, int]:
    """Worker 侧「按现状再算一遍」的四个入口各被调了几次。"""
    hits: dict[str, int] = {}
    for mod, name in ((rp, "_resolve_identities"),
                      (service_aliases, "base_urls_for"),
                      (service_aliases, "exec_auth_aliases_of_definition"),
                      (carry_injection, "build_carry_context")):
        orig = getattr(mod, name)

        async def _wrapped(*a, _orig=orig, _name=name, **kw):
            hits[_name] = hits.get(_name, 0) + 1
            return await _orig(*a, **kw)

        monkeypatch.setattr(mod, name, _wrapped)
    return hits


def _record_preps(monkeypatch, sink: list) -> None:
    orig = run_dispatcher.prepare_exec

    async def _rec(*a, **kw):
        prep = await orig(*a, **kw)
        sink.append(prep)
        return prep

    monkeypatch.setattr(run_dispatcher, "prepare_exec", _rec)


def _prep_view(prep) -> dict:
    """装载准备里由「解析 / 查表 / 构建」得来的那几项(纯值)。"""
    return {"aliases": list(prep.aliases),
            "addresses": dict(prep.alias_base_urls),
            "carry": execution_snapshot.carry_snapshot(prep.carry_ctx)}


def _auth_view(auths) -> list:
    """凭证的可比形态(明文只留在用例进程内,不落盘、不进断言消息之外)。"""
    return [(a.alias, a.username, a.password, a.url, dict(a.account_fields),
             a.binding_id) for a in auths]


def _case_view(case: dict) -> dict:
    return {"users": case["config"]["users"],
            "services": case["config"]["services"],
            "bodies": [st["request"]["body"] for st in case["steps"]]}


# ── 入队之后改布景 ─────────────────────────────────────────────────


async def test_identity_repointed_after_enqueue_keeps_dispatched_account(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """条目 a 派发时落到账户 u1;入队之后改指 u2。修复前 Worker 按条目名再
    解析一遍 —— 同一次执行换成 u2 的凭证下发。现在按快照里的账户引用装载,
    下发的仍是 u1。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snprepoint", "sc-snp-repoint")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()

    await _repoint(sc.a, sc.u2)
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u1
    assert cases[0]["config"]["users"][sc.a]["password"] == f"pw-{sc.u1}"

    _, ctx = await _frozen(ex_id)
    assert ctx["accounts"][sc.a]["account_id"] == sc.id_a
    assert ctx["accounts"][sc.a]["entry"] == sc.a


async def test_address_and_login_url_frozen_at_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """入队之后部署地址与实例登录口都改了:下发的 case 里仍是派发时那两个
    (修复前 Worker 执行时查表,用的是改后的)。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpaddr", "sc-snp-addr")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()

    await _move_address_and_login(sc.base)
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert cases[0]["config"]["services"][sc.a] == sc.dep
    assert cases[0]["config"]["users"][sc.a]["url"] == sc.login

    _, ctx = await _frozen(ex_id)
    assert ctx["addresses"][sc.a]["url"] == sc.dep
    assert ctx["addresses"][sc.a]["source"] == "alias"
    assert ctx["accounts"][sc.a]["login_url"] == sc.login


async def test_carry_context_frozen_at_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """carry 上下文在派发时构建:入队之后改了 carry 库,在途的执行用的仍是
    派发时那一份(修复前 Worker 执行时才构建)。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpcarry", "sc-snp-carry")

    async def _put(value: str) -> None:
        async with db_module.SessionLocal() as s:
            pub = await carry_store.public_scope(s)
            await carry_store.put_bindings(
                s, sc.base, {"grade": value}, updated_by_id=None,
                updated_by_name="t", scope=pub)
            await s.commit()

    await _put("at-dispatch")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    preps: list = []
    _record_preps(monkeypatch, preps)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()

    await _put("after-enqueue")
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    _, ctx = await _frozen(ex_id)
    carried = json.dumps(ctx["carry"], ensure_ascii=False)
    assert "at-dispatch" in carried and "after-enqueue" not in carried, carried
    assert ctx["carry"], "carry 快照不该是空的"
    assert len(preps) == 1, preps
    assert _prep_view(preps[0])["carry"] == ctx["carry"]


async def test_account_deleted_after_enqueue_fails_without_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """派发时取用的账户在入队之后被删了:不下发,整单失败,原因点名账户。
    修复前装载时静默跳过这一条 —— 带着少了一份凭证的清单下发,到执行期
    才步骤级报错,原因也说不清。原因走本链既有的认证快速失败通道(执行
    列表首屏「认证快速失败」处显示),处置指引与编排链同一句。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpgone", "sc-snp-gone")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()

    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(AuthAccount.id == sc.id_a))
        await s.commit()
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    assert cases == [], f"账户已不存在,不得下发执行器(实际下发:{len(cases)})"
    reason = ((ex.config_json or {}).get("authFailFast") or {}).get("error") or ""
    assert reason == (f"执行未下发,请处理后重新发起:快照引用的账户 #{sc.id_a} 已不存在"), reason
    assert (ex.passed, ex.failed) == (0, 1), (ex.passed, ex.failed)


# ── 快照的形状与存放 ───────────────────────────────────────────────


async def test_snapshot_stored_twice_without_secrets(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """快照在任务配方与快照行里是同一份;带方案 / 生效配置 / 换用表 / 账户
    引用 / 地址 / carry 规则;账户只有引用 —— 口令与用户名都不在里面。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpshape", "sc-snp-shape")
    # 生效配置:条目换用 + carry 覆盖(两项都进快照)
    cid = await _mk_config(await _uid(sc.user), "套", bindings={sc.a: sc.b},
                           carry={"grade": "B"}, service=sc.base)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc, execConfigId=cid)
    await worker_gate.hold()
    payload, row = await _frozen(ex_id)

    ctx = payload["args"]["context"]
    assert ctx == row, "任务配方与快照行必须是同一份"
    assert payload["kind"] == "cases"
    assert (ctx["v"], ctx["kind"]) == (execution_snapshot.SNAPSHOT_VERSION,
                                       "cases")
    assert ctx["execConfig"]["id"] == cid
    assert ctx["execConfig"]["source"] == "personal"
    assert isinstance(ctx["execConfig"]["revision"], int)
    assert ctx["execConfig"]["projection"], "生效配置的执行投影要进快照"
    assert ctx["scheme"]["schemeId"] and ctx["scheme"]["schemeUid"]
    assert ctx["scheme"]["revision"] >= 1
    assert ctx["slotMap"] == {sc.a: sc.b}
    assert ctx["bindings"] == {}
    assert ctx["circled"] == []
    assert ctx["aliases"] == [sc.a]
    assert ctx["addresses"][sc.a]["url"] == sc.dep
    assert set(ctx["addresses"]) == {sc.a}
    assert ctx["carryRules"]["overrides"] == {sc.base: {"grade": "B"}}
    assert not ctx["carryRules"]["removals"]
    assert ctx["credProjectId"] is None
    assert ctx["env"] == payload["args"]["env_snapshot"]

    # 账户引用:取用的是 b 的那一行,注入标签仍是声明名 a
    ref = ctx["accounts"][sc.b]
    assert set(ref) == {"account_id", "credential_version", "entry", "env_id",
                        "system", "base_service", "identity_env_id",
                        "is_default", "login_url"}
    assert ref["account_id"] == sc.id_b
    assert (ref["entry"], ref["system"], ref["base_service"]) == (
        sc.b, sc.base, sc.base)
    assert ref["env_id"] == ref["identity_env_id"]
    assert ref["is_default"] is False
    assert ref["login_url"] == sc.login
    assert isinstance(ref["credential_version"], int)
    assert ctx["rowBindings"] == []
    execution_snapshot.assert_no_secrets(ctx)

    # 两处都没有明文:口令、用户名、秘密键一律不出现
    for where, blob in (("配方", payload), ("快照行", row)):
        text = json.dumps(blob, ensure_ascii=False)
        assert f"pw-{sc.u1}" not in text and f"pw-{sc.u2}" not in text, where
        assert sc.u1 not in text and sc.u2 not in text, where
    text = json.dumps(ctx, ensure_ascii=False)
    for key in execution_snapshot.FORBIDDEN_REF_KEYS:
        assert f'"{key}"' not in text, key

    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u2   # 换用生效


async def test_project_default_row_is_the_recorded_config(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """没有显式选配置、项目默认行生效:快照里记的就是这一行(id / 来源 /
    执行投影 / 修订号)—— 生效的是哪一行就记哪一行。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpdefault", "sc-snp-default")
    pid = await _scenario_project_id(sc.sid)
    default_id = await _project_default_config(pid, [sc.a])
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    _, ctx = await _frozen(ex_id)
    assert ctx["execConfig"] == {
        "id": default_id, "source": "project_default",
        "revision": ctx["execConfig"]["revision"],
        "projection": ctx["execConfig"]["projection"]}
    assert isinstance(ctx["execConfig"]["revision"], int)
    assert ctx["execConfig"]["projection"], ctx["execConfig"]
    assert ctx["circled"] == [sc.a]
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u1


async def test_worker_does_not_requery_when_frozen(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """快照在场:Worker 不解析条目名、不查地址表、不建 carry(三条路径都不
    扫清单 —— 清单派发时扫好随配方下发)。计数器在 Worker 被挡住之后才
    装上 —— 派发段自己那几次不算。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpnoquery", "sc-snp-noquery")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    hits = _count_queries(monkeypatch)
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert hits == {}, f"快照在场时 Worker 不该再解析 / 查表:{hits}"
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u1


async def test_legacy_payload_without_context_fails_undispatched(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """升级前入队的配方(没有执行上下文)不再回落到按条目名解析 —— 片 C 起
    Worker 只有一条路:按快照装载。没有快照的旧配方明确失败、不下发,原因写明
    「升级前入队的任务,请重新发起」(部署片 C 那一版时在途执行须为 0)。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snplegacy", "sc-snp-legacy")
    _strip_context_from_payload(monkeypatch)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    _, row = await _frozen(ex_id)
    assert row is not None and row["kind"] == "cases"   # 快照行照落
    hits = _count_queries(monkeypatch)

    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    assert cases == [], f"没有快照的旧配方不得下发执行器(实际下发:{len(cases)})"
    assert hits == {}, f"旧配方不该再按条目名解析:{hits}"
    reason = ((ex.config_json or {}).get("authFailFast") or {}).get("error") or ""
    assert reason == ("执行未下发,请处理后重新发起:任务配方里没有执行上下文快照"
                      "(升级前入队的任务),请重新发起"), reason
    assert (ex.passed, ex.failed) == (0, 1), (ex.passed, ex.failed)


async def test_queued_job_survives_backend_restart_and_runs_the_frozen_one(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """验收 (e) · Worker 重启:快照落在任务里,不靠进程内状态。任务入队时没有
    Worker 认领(认领通道关着 = 后端重启);入队之后改了条目指向、挪了部署
    地址与登录口;认领通道恢复(重启后的 Worker 从库里认领同一条任务),
    下发的仍是派发时那一份。"""
    plate_mock.behaviour = "echo"
    real_claim = _silence_claims(monkeypatch)
    sc = await _pair(client, "snprestart", "sc-snp-restart")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await asyncio.sleep(0.6)
    async with db_module.SessionLocal() as s:
        status = (await s.execute(sa.select(ExecutionJob.status).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()
    assert status == "queued" and cases == [], "重启前任务该还在队里"

    await _repoint(sc.a, sc.u2)
    await _move_address_and_login(sc.base)
    from app.services import execution_queue as eq
    monkeypatch.setattr(eq, "claim_next", real_claim)
    eq.ensure_workers()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u1
    assert cases[0]["config"]["services"][sc.a] == sc.dep
    assert cases[0]["config"]["users"][sc.a]["url"] == sc.login


async def test_row_level_resume_consumes_the_same_snapshot(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """验收 (e) · 行级续跑:两行的一单首轮都跑完;模拟崩溃残留(第二行回退成
    未执行 —— 行与计数复位、执行置回 queued、同一条任务回队),续跑之前改了
    条目指向与部署地址;重跑只补第二行,用的仍是派发时冻结的那一份,任务配方
    与快照行原样未动。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpresume", "sc-snp-resume", vars_map={"x": "0"})
    r = await _mk_ds(client, sc.h, sc.sid, [{"x": "1"}, {"x": "2"}])
    assert r.status_code == 201, r.text
    ds_id = r.json()["datasetId"]
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=sc.h, json=_run_payload(
        scenarioId=sc.sid, dataSetIds=[ds_id]))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done" and len(cases) == 2, (ex.status, len(cases))
    payload, ctx = await _frozen(ex_id)

    async with db_module.SessionLocal() as s:
        ex = await s.get(Execution, ex_id)
        ex.status, ex.finished_at = "queued", None
        ex.passed -= 1                       # seq=1 的计数随行一起回退
        await s.execute(sa.delete(ExecutionRow).where(
            ExecutionRow.execution_id == ex_id, ExecutionRow.seq == 1))
        job = (await s.execute(sa.select(ExecutionJob).where(
            ExecutionJob.execution_id == ex_id))).scalar_one()
        job.status, job.claimed_by = "queued", None
        job.claimed_at = job.heartbeat_at = None
        await s.commit()
    await _repoint(sc.a, sc.u2)
    await _move_address_and_login(sc.base)
    from app.services import execution_queue as eq
    eq.ensure_workers()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert (ex.passed, ex.failed) == (2, 0), (ex.passed, ex.failed)
    assert len(cases) == 3, "只重跑了 seq=1 一行"
    for case in cases:                       # 续跑的那一行也是派发时那一份
        assert case["config"]["users"][sc.a]["username"] == sc.u1
        assert case["config"]["services"][sc.a] == sc.dep
        assert case["config"]["users"][sc.a]["url"] == sc.login
    assert await _frozen(ex_id) == (payload, ctx), "同一条任务、同一份快照"


async def test_frozen_and_by_request_preparations_agree(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """同一份布景(配置换用 + carry 覆盖 + 公共层 carry + 部署 + 登录口):派发时
    冻结的快照,与派发之后按请求再算一遍(导出 / 预览 / 集成三条链仍在用的
    ``prepare_exec`` 解析入口 + 按名解析凭证)逐项相同 —— 装载准备里的地址与
    carry、按引用装载与按名解析的凭证(账户、口令、登录口、条目账号字段);
    冻结只改「什么时候算」。步骤带锚点、plate 给声明面:carry 面经 JSON 往返后
    步骤下标要还原成整数 —— 不还原,有锚点的步骤会被当成无锚点走降级门控
    (原值透传、不转换)。登录口有与没有(实例行删掉,静态令牌形态不硬拦)
    两种形态下也相同。"""
    plate_mock.behaviour = "echo"
    plate_mock.services = [{"name": "snp-equiv-svc"}]
    endpoint = "snp-equiv.face.call"
    plate_mock.fulls = {endpoint: {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string"},
        {"path": "$.supplier", "state": "carry", "type": "array"}]}}}
    sc = await _pair(client, "snpequiv", "sc-snp-equiv", step={
        "kind": "step",
        "call": {"service": "snp-equiv-a", "method": "GET", "path": "/x",
                 "view_hints": {"endpoint_id": endpoint}},
        "request": {"kind": "request", "body": {"order_id": "o-1"}},
        "strategy": []})
    cid = await _mk_config(await _uid(sc.user), "套", bindings={sc.a: sc.b},
                           carry={"grade": "B"}, service=sc.base)
    async with db_module.SessionLocal() as s:
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, sc.base, {"grade": "pub", "$.keep": "k"}, updated_by_id=None,
            updated_by_name="t", scope=pub)
        await carry_store.put_bindings(
            s, sc.a, {"$.remark": "R-1",
                      "$.supplier": '[{"id": "S-9"}]'},
            updated_by_id=None, updated_by_name="t", scope=pub)
        await s.commit()
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    preps: list = []
    _record_preps(monkeypatch, preps)
    uid = await _uid(sc.user)

    async def _both() -> tuple[dict, list, dict, list, dict]:
        """跑一遍冻结路径(记下 Worker 的装载准备与按快照装载的凭证),再把
        同一份布景按请求算一遍。返回 (冻结的准备, 冻结的凭证, 按请求的准备,
        按请求的凭证, 下发的 case)。"""
        preps.clear()
        ex_id = await _launch(client, sc, execConfigId=cid)
        await _wait_terminal(ex_id)
        payload, ctx = await _frozen(ex_id)
        args = payload["args"]
        frozen_auths, _rows = await execution_snapshot.load_auths(
            db_module.SessionLocal, ctx)
        by_req = await rp.prepare_exec(
            db_module.SessionLocal, copy.deepcopy(args["scenario_payload"]),
            owner_id=uid,
            ui_field_states=((args["scenario_payload"].get("ui") or {})
                             .get("fieldStates") or {}),
            auth_policy="strict", scenario_owner_id=args["scenario_owner_id"],
            environment=EnvChoice.from_snapshot(args["env_snapshot"]),
            project_id=args["scenario_project_id"],
            cred_project_id=args["cred_project_id"],
            bindings=args["service_bindings"], slot_map=args["slot_map"],
            exec_carry_overrides=args["exec_carry_overrides"],
            exec_carry_removals=args["exec_carry_removals"],
            skip_carry=args["skip_carry"])
        return (_prep_view(preps[-1]), _auth_view(frozen_auths),
                _prep_view(by_req), _auth_view(by_req.resolved_auths),
                _case_view(cases[-1]))

    def _without_aliases(view: dict) -> dict:
        return {k: v for k, v in view.items() if k != "aliases"}

    frozen_prep, frozen_auths, req_prep, req_auths, case = await _both()
    assert _without_aliases(frozen_prep) == _without_aliases(req_prep), (
        frozen_prep, req_prep)
    assert frozen_prep["aliases"] == []            # Worker 不扫清单
    assert frozen_auths == req_auths, (frozen_auths, req_auths)
    assert frozen_auths[0][:2] == (sc.a, sc.u2)    # 换用生效:取用的是 b 的那一行
    assert frozen_auths[0][3] == sc.login
    assert frozen_prep["addresses"] == {sc.a: sc.dep}
    assert frozen_prep["carry"]["service_bindings"], frozen_prep["carry"]
    assert case["services"] == {sc.a: sc.dep}
    # 声明面生效:按面注入,容器字面量按声明类型还原(不是原值透传)
    assert case["bodies"] == [{"order_id": "o-1", "remark": "R-1",
                               "supplier": [{"id": "S-9"}]}], case

    # 声明面为空(目录拉不到 / 合法空声明)时 fail-closed、不注入:由
    # tests/test_run_carry_injection.py 的两条在冻结路径上钉着;这里不换面
    # 再跑 —— plate 声明面按锚点缓存,同一个锚点换面不会再取

    # 登录口:实例行没有(冻结时记的就是 "" —— 静态令牌形态不硬拦;按请求
    # 现查也是 "")
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(SystemEnvInstance).where(
            SystemEnvInstance.system == sc.base))
        await s.commit()
    frozen_prep, frozen_auths, req_prep, req_auths, case = await _both()
    assert _without_aliases(frozen_prep) == _without_aliases(req_prep), (
        frozen_prep, req_prep)
    assert frozen_auths == req_auths, (frozen_auths, req_auths)
    assert frozen_auths[0][3] == ""
    assert case["users"][sc.a]["url"] == ""
    assert len(cases) == 2, len(cases)


async def test_rerun_replays_rules_and_freezes_current_accounts_and_addresses(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """重跑:生效配置 / 换用表取首发快照(回放);账户与地址按重跑发起时的
    现状取、再冻结一次 —— 首发之后改了部署地址,重跑用的是改后的;重跑
    入队之后再改条目指向,重跑这一单不受影响。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snprerun", "sc-snp-rerun")
    cid = await _mk_config(await _uid(sc.user), "套", bindings={sc.a: sc.b},
                           service=sc.base)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    first = await _launch(client, sc, execConfigId=cid)
    await _wait_terminal(first)
    _, ctx1 = await _frozen(first)
    assert ctx1["execConfig"]["id"] == cid
    assert ctx1["slotMap"] == {sc.a: sc.b}
    assert ctx1["addresses"][sc.a]["url"] == sc.dep

    # 首发之后:部署地址挪走(重跑跟现状)
    await _move_address_and_login(sc.base)
    worker_gate = _Gate(monkeypatch)          # 只挡重跑这一单
    r = await client.post(f"/api/executions/{first}/rerun", headers=sc.h)
    assert r.status_code == 201, r.text
    again = r.json()["executionId"]
    await worker_gate.hold()
    _, ctx2 = await _frozen(again)
    assert ctx2["execConfig"]["id"] == cid
    assert ctx2["execConfig"]["projection"] is None           # 不回查配置行
    assert ctx2["slotMap"] == {sc.a: sc.b}, ctx2["slotMap"]   # 回放首发
    assert ctx2["addresses"][sc.a]["url"] == _NEW_DEP.format(sc.base)
    assert ctx2["accounts"][sc.b]["account_id"] == sc.id_b

    # 重跑入队之后再改:这一单不受影响
    await _repoint(sc.b, sc.u1)
    worker_gate.open()
    ex = await _wait_terminal(again)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 2, len(cases)
    assert cases[1]["config"]["users"][sc.a]["username"] == sc.u2
    assert cases[1]["config"]["services"][sc.a] == _NEW_DEP.format(sc.base)
    assert cases[1]["config"]["users"][sc.a]["url"] == _NEW_LOGIN.format(sc.base)
    await worker_gate.close()


# ── 行级取用 / 守卫 / 不冻结的路径 ─────────────────────────────────


async def test_row_binding_pick_frozen_at_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """数据集行的 ``@slot.qa1`` 绑定同样冻结:入队之后条目改指别的账户,
    该行下发的仍是派发时落到的那个(行 0 不覆盖,走执行级默认账户)。"""
    plate_mock.behaviour = "echo"
    user, sid = "snprow", "sc-snp-row"
    h = await register_and_login(client, user, "pw123456")
    uid = await _uid(user)
    await _seed_alias()
    await _binding(owner=uid, alias="snp-ra", system="fin", org="A",
                   default=True)
    id_b = await _binding(owner=uid, alias="snp-rb", system="fin-b", org="B")
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        sid, steps=[_ROW_STEP], vars_map={"amount": "1"}))
    assert r.status_code in (200, 201), r.text
    ds_id = (await _mk_ds(client, h, sid, [
        {"amount": "1"}, {"amount": "2", "@slot.qa1": "snp-rb"}
    ])).json()["datasetId"]
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[ds_id]))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"]
    await worker_gate.hold()
    _, ctx = await _frozen(ex_id)
    assert [(x["slot"], x["entry"], x["account_id"])
            for x in ctx["rowBindings"]] == [("qa1", "snp-rb", id_b)], ctx

    await _repoint("snp-rb", "snp-ra")
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 2, len(cases)
    users = {c["steps"][0]["request"]["body"]["org"]:
             c["config"]["users"]["qa1"]["username"] for c in cases}
    assert users == {"A": "snp-ra", "B": "snp-rb"}, users


async def test_incomplete_pick_set_never_leaves_dispatch(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """完整性守卫:门交回的取用结果缺了场景引用的条目(硬门通过时不可能
    —— 这里把门换掉来模拟),冻结当场抛,执行行与任务都不落。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpincomplete", "sc-snp-incomplete")

    async def _no_pick(*a, **kw):
        return {}

    monkeypatch.setattr(run_dispatcher, "_dispatch_precheck_gate", _no_pick)
    with pytest.raises(RuntimeError, match="执行上下文冻结不完整"):
        await _launch(client, sc)
    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(sa.func.count()).select_from(
            Execution).where(Execution.scenario_id == sc.sid))
                ).scalar_one() == 0


async def test_address_lookup_failure_freezes_empty_and_still_dispatches(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """派发时地址查表失败:不阻塞派发,快照按空地址冻结(与 Worker 此前
    「查不到不拦执行」同口径);地址缺口留给引擎显式报错。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpaddrfail", "sc-snp-addrfail")

    async def _boom(*a, **kw):
        raise RuntimeError("地址表不可用")

    monkeypatch.setattr(execution_context, "resolve_service_addresses", _boom)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    _, ctx = await _frozen(ex_id)
    assert ctx["addresses"] == {}
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert sc.a not in cases[0]["config"]["services"], cases[0]["config"]


async def test_carry_build_failure_freezes_empty_carry(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """carry 是增强不是前置条件:派发时构建失败,快照记空、派发照常
    (与 Worker 此前的降级同口径)。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpcarryfail", "sc-snp-carryfail")

    async def _boom(*a, **kw):
        raise RuntimeError("carry 库不可用")

    monkeypatch.setattr(carry_injection, "build_carry_context", _boom)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    _, ctx = await _frozen(ex_id)
    assert ctx["carry"] == {}
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert len(cases) == 1, len(cases)


def test_payload_carries_the_frozen_context_verbatim():
    """两种配方都带派发时冻结的执行上下文(库场景与临时调用 = cases 形态;
    编排图 = graph 形态,逐单元一份),原样下发、不再有 ``context_pin``。"""
    env = SimpleNamespace(snapshot=dict)
    common = {"chain": "server", "execution_id": 1, "run_id": "r",
              "user_id": 1, "scenario_payload": {}, "fanout_datasets": [],
              "selected_entries": [], "scen_owner_id": 1,
              "scen_project_id": None, "cred_project_id": None,
              "auth_aliases": [], "bindings": {}, "slot_map": {},
              "exec_carry": None, "exec_removals": None, "skip_carry": False,
              "env_choice": env}
    cases_req = SimpleNamespace(graph=None, debug=None, step_to=None,
                                n_runs=1, parallel=1)
    ctx = {"v": 1, "kind": "cases", "accounts": {}}
    p = run_dispatcher._dispatch_job_payload(
        req=cases_req, context=ctx, **common)
    assert p["kind"] == "cases" and p["args"]["context"] == ctx
    assert "context_pin" not in p["args"]

    graph = SimpleNamespace(graph=SimpleNamespace(
        model_dump=lambda by_alias: {"mode": "aggregate"}), n_runs=1,
        step_to=None)
    g_ctx = {"v": 1, "kind": "graph", "units": []}
    p = run_dispatcher._dispatch_job_payload(req=graph, context=g_ctx, **common)
    assert p["kind"] == "graph" and p["args"]["context"] == g_ctx
    assert "context_pin" not in p["args"]


@pytest.mark.parametrize("bad, needle", [
    ({"v": 99, "accounts": {}, "rowBindings": []}, "未知的执行上下文快照版本"),
    ({"v": 1, "aliases": ["snp-a"], "slotMap": {}, "accounts": {},
      "rowBindings": []}, "不完整"),
])
async def test_load_auths_rejects_broken_snapshot(bad: dict, needle: str):
    """装载面只认完整的快照:版本不认识、引用的条目没有账户引用都抛
    (Worker 据此整单失败,不静默少一份凭证)。"""
    with pytest.raises(ValueError, match=needle):
        await execution_snapshot.load_auths(db_module.SessionLocal, bad)


def test_carry_snapshot_round_trip_restores_step_indexes():
    """carry 快照经 JSON 往返后步骤下标是字符串键,还原成整数 —— 物化按下标
    取面,键缺席 = 无锚点。集成链的恢复读同一个形状,走同一个还原。"""
    from app.services import integration_dispatch
    from app.services.run_materialize import CarryContext

    ctx = CarryContext(step_fields={0: {"$.a": "string"}, 2: {}},
                       service_bindings={"snp-a": {"$.a": "v"}},
                       global_defaults={"$.g": 1})
    # 落盘形态(JSON 往返):步骤下标成了字符串键
    snap = json.loads(json.dumps(execution_snapshot.carry_snapshot(ctx)))
    assert list(snap["step_fields"]) == ["0", "2"], snap
    back = execution_snapshot.carry_of_snapshot(snap)
    assert back == ctx, back
    assert execution_snapshot.carry_of_snapshot({}) is None
    assert execution_snapshot.carry_of_snapshot(None) is None
    # 集成链恢复期:同一个还原(此前字符串键原样重建,有锚点的步骤被当成
    # 无锚点、按原值透传)
    dto = {"carry": snap}
    assert integration_dispatch._carry_of_dto(dto) == ctx
    assert integration_dispatch._carry_of_dto({}) is None


def test_context_load_error_names_the_gone_accounts():
    """整单失败的原因:账户不在了点名账户 id;别的原样。"""
    e = run_dispatcher._context_load_error(rp.PickedAccountGone({"a": 7, "b": 3}))
    assert e == "执行未下发,请处理后重新发起:快照引用的账户 #3、#7 已不存在"
    assert run_dispatcher._context_load_error(ValueError("x")) == "x"


def test_assert_no_secrets_catches_plain_keys():
    """构建守卫:账户引用里出现秘密键当场抛(构建写错了不许出门)。"""
    ref = {"account_id": 1, "entry": "snp-a", "env_id": 1, "system": "s",
           "base_service": "s", "identity_env_id": 1, "is_default": False,
           "login_url": None}
    execution_snapshot.assert_no_secrets({"accounts": {"snp-a": ref}})
    with pytest.raises(ValueError, match="不得携带秘密键"):
        execution_snapshot.assert_no_secrets(
            {"accounts": {"snp-a": {**ref, "password": "x"}}})
    with pytest.raises(ValueError, match="不得携带秘密键"):
        execution_snapshot.assert_no_secrets(
            {"rowBindings": [{"slot": "qa1", "entry": "snp-b",
                              **ref, "username": "u"}]})


# ── 第二十七轮评审整改(2026-12-22,台账 §3.148)─────────────────────
#
# 派发期间的一致性收进快照专项的验收口径:同一次派发里执行配置只装载一次、
# 冻结记的就是装载时读到的那一版(P1-01);按账户引用装载时核坐标 —— 所属
# 系统 / 环境 / 凭证池变了不下发,口令轮换照旧(P1-02);编排单元的场景定义
# 进快照前清空内置凭证基座(P1-03)。评审给的回归用例在 test_review_local.py,
# 这里钉各条的边界与原因文案。


async def test_config_edited_between_load_and_freeze_records_the_loaded_one(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch,  # noqa: F811
):
    """装载之后、冻结之前配置行被改了(库场景链):快照记的修订号 / 执行投影是
    装载时读到的那一版,换算表也是那一版的 —— 冻结点不二次读行。此前冻结时
    再读一遍:记下的是改后的修订 / 投影,这次执行实际消费的却是装载时那一
    版,追溯看到的版本与跑的内容对不上。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snponce", "sc-snp-once")
    cid = await _mk_config(await _uid(sc.user), "套", bindings={sc.a: sc.b},
                           service=sc.base)
    loaded: dict = {}
    real = execution_context.resolve_effective_context

    async def _edit_after_load(*a, **kw):
        ctx = await real(*a, **kw)
        if not loaded and ctx.exec_cfg is not None and ctx.exec_cfg.config_id == cid:
            loaded["revision"] = ctx.exec_cfg.revision
            loaded["projection"] = ctx.exec_cfg.projection
            async with db_module.SessionLocal() as s:
                row = await s.get(ExecConfig, cid)
                payload = copy.deepcopy(row.payload)
                for system in payload["systems"]:
                    system["bindings"] = {}          # 换用被去掉
                row.payload = payload
                await s.commit()
        return ctx

    monkeypatch.setattr(execution_context, "resolve_effective_context",
                        _edit_after_load)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc, execConfigId=cid)
    await worker_gate.hold()
    assert loaded["projection"]["systems"][0]["bindings"] == {sc.a: sc.b}
    _, ctx = await _frozen(ex_id)
    assert ctx["execConfig"] == {"id": cid, "source": "personal", **loaded}, (
        ctx["execConfig"], loaded)
    assert ctx["slotMap"] == {sc.a: sc.b}      # 装载时那一版的换用照常生效
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.id == cid))).scalar_one()
    assert row.revision == loaded["revision"] + 1      # 改动确实落在行上
    assert execution_projection(row) != loaded["projection"]
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "done", (ex.status, ex.config_json)
    assert cases[0]["config"]["users"][sc.a]["username"] == sc.u2


async def test_dispatch_scoped_config_cache(monkeypatch):
    """派发内的装载缓存(``ExecChoiceCache``)按行记、不按来源记:同一行第二次
    解析不再读 —— 经「显式 / 固定」与「项目默认」两个来源进入的同一行也共用
    一份内容(第二十八轮评审 P1-01;默认行是哪一行另查一次,内容以先读到的
    那一版为准),每个单元的 ``explicit`` 仍按自己的来源定;同一份个人行换项目
    选也是同一份;换项目 / 换执行主体 / 换行各读各的;没有行(无默认行)同样
    只读一次;显式选到别的项目的项目行不命中、照旧拒;不给缓存就每次都读。
    不连库:会查库的三个协作者换成桩,``db`` 给 None —— 解析走到任何一个真
    查询都会在这里炸。"""
    calls: list[tuple] = []

    async def _fake(db, user_id, project_id, config_id):
        calls.append((user_id, project_id, config_id))
        if project_id == 930 and config_id is None:
            return None                        # 该项目没有默认行
        if config_id == 5 and project_id == 920:
            raise execution_context.ExecConfigNotFound(5)   # 别的项目的项目行
        return execution_context.ExecConfigChoice(
            config_id=(config_id if config_id is not None
                       else (8 if project_id == 920 else 7)),
            name="", is_default=config_id is None,
            explicit=config_id is not None, revision=3,
            project_id=(None if config_id == 6 else project_id))   # 6 = 个人行

    async def _no_aliases(*a, **kw):
        return []

    async def _none(*a, **kw):
        return None

    monkeypatch.setattr(execution_context, "load_choice", _fake)
    monkeypatch.setattr(execution_context, "validate_binding_aliases", _none)
    monkeypatch.setattr(execution_context, "exec_auth_aliases_of_definition",
                        _no_aliases)
    monkeypatch.setattr(execution_context, "resolve_execution_tag", _none)
    cache = execution_context.ExecChoiceCache()

    async def go(**kw):
        return await execution_context.resolve_effective_context(
            None, scenario_payload={"definition": {"steps": []}}, scheme=None, **kw)

    first = await go(user_id=1, project_id=910, exec_cache=cache)       # 默认行
    again = await go(user_id=1, project_id=910, exec_cache=cache)       # 不再读
    # 批 1(统一换用语义):默认行一律抬显式(explicit=True),「由谁定」
    # 仍报 project_default;同一行经两个来源进入共用缓存里的同一份内容
    assert again.exec_cfg == first.exec_cfg and first.exec_cfg.explicit is True
    assert first.exec_config_source == "project_default"
    pinned = await go(user_id=1, project_id=910, exec_config_id=7,      # 同一行、显式
                      exec_cache=cache)
    assert pinned.exec_cfg == first.exec_cfg                            # 同一份(显式位相同)
    await go(user_id=1, project_id=920, exec_cache=cache)               # 别的项目的默认行
    await go(user_id=2, project_id=910, exec_cache=cache)               # 别的执行主体
    await go(user_id=1, project_id=910, exec_config_id=5,               # 显式行
             exec_cache=cache)
    assert (await go(user_id=1, project_id=930, exec_cache=cache)).exec_cfg is None
    assert (await go(user_id=1, project_id=930, exec_cache=cache)).exec_cfg is None
    mine = await go(user_id=1, project_id=910, exec_config_id=6,        # 个人行
                    exec_cache=cache)
    elsewhere = await go(user_id=1, project_id=920, exec_config_id=6,   # 换项目选它
                         exec_cache=cache)
    assert elsewhere.exec_cfg == mine.exec_cfg and mine.exec_cfg.explicit is True
    # 显式选到别的项目的项目行:这一行在项目 910 名下读过、内容已在缓存里,
    # 在项目 920 名下选它仍不命中、照旧拒
    with pytest.raises(execution_context.ExecConfigNotFound):
        await go(user_id=1, project_id=920, exec_config_id=5, exec_cache=cache)
    assert (await go(user_id=1, project_id=910)).exec_cfg is not None    # 不给缓存
    assert calls == [(1, 910, None), (1, 920, None), (2, 910, None), (1, 910, 5),
                     (1, 930, None), (1, 910, 6), (1, 920, 5), (1, 910, None)], calls


@pytest.mark.parametrize("change", ["envId", "system"])
async def test_account_moved_after_enqueue_fails_without_dispatch(
    client, plate_mock: PlateMock, worker_gate: _Gate, monkeypatch, change,  # noqa: F811
):
    """入队之后账户改挂到别的环境 / 别的系统(第二十七轮评审 P1-02):登录口与
    地址是派发时冻结的旧坐标,改后的凭证不能往那儿发 —— 不下发,整单失败,
    原因点名账户、说清是坐标变了(不是「已不存在」)。修复前只按账户 id 装载,
    改后的凭证照常发往旧登录口。"""
    plate_mock.behaviour = "echo"
    sc = await _pair(client, "snpmoved", "sc-snp-moved")
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)
    ex_id = await _launch(client, sc)
    await worker_gate.hold()
    patch = {"password": "rotated-pass"}
    if change == "envId":
        patch[change] = await _env(f"snp-moved-{change}")
    else:
        patch[change] = f"{sc.base}-moved"
    r = await client.patch(f"/api/auths/{sc.id_a}", headers=sc.h, json=patch)
    assert r.status_code == 200, r.text
    worker_gate.open()
    ex = await _wait_terminal(ex_id)
    assert ex.status == "failed", (ex.status, ex.config_json)
    assert cases == [], f"账户坐标变了,不得下发执行器(实际下发:{len(cases)})"
    reason = ((ex.config_json or {}).get("authFailFast") or {}).get("error") or ""
    assert reason == (f"执行未下发,请处理后重新发起:快照引用的账户 #{sc.id_a} "
                      "的所属系统、环境或凭证池已变化"), reason
    assert (ex.passed, ex.failed) == (0, 1), (ex.passed, ex.failed)


async def test_strict_load_checks_coordinates_not_credentials(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """按账户引用装载(库场景链 / 编排链 / 临时调用的 Worker 共用同一个装载
    面):口令轮换照旧用新的(凭证版本只记录);所属环境 / 系统变了、所在凭证池
    与快照指的不是同一个 → ``PickedAccountMoved``,行级 ``@slot`` 引用同样核;
    行不在了 → ``PickedAccountGone``。按条目名解析的路径(校验 / 预览面)不核
    坐标:取用与装载是同一次查询,坐标自洽。"""
    sc = await _pair(client, "snpstrict", "sc-snp-strict")
    env = await _default_env_id()

    def _snap(entry: str, acc: dict) -> dict:
        return {"v": 1, "kind": "cases", "aliases": [entry], "slotMap": {},
                "accounts": {entry: acc}, "rowBindings": [], "credProjectId": None}

    async def _patch(acc_id: int, **values) -> None:
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(AuthAccount).where(
                AuthAccount.id == acc_id).values(**values))
            await s.commit()

    load = execution_snapshot.load_auths
    ref = {"account_id": sc.id_a, "credential_version": 1, "entry": sc.a,
           "env_id": env, "system": sc.base, "base_service": sc.base,
           "identity_env_id": env, "is_default": False, "login_url": sc.login}
    snap = _snap(sc.a, ref)
    auths, _ = await load(db_module.SessionLocal, snap)
    assert _auth_view(auths) == [(sc.a, sc.u1, f"pw-{sc.u1}", sc.login, {}, sc.id_a)]

    # 口令轮换(凭证版本随之推进):照旧装载,用的是新口令
    await _patch(sc.id_a, password_enc=fernet_encrypt("rotated-pass"),
                 credential_version=2)
    auths, _ = await load(db_module.SessionLocal, snap)
    assert auths[0].password == "rotated-pass" and auths[0].url == sc.login

    # 坐标变了:环境 / 系统
    other = await _env("snp-strict-other")
    for values in ({"env_id": other}, {"system": f"{sc.base}-moved"}):
        await _patch(sc.id_a, **values)
        with pytest.raises(rp.PickedAccountMoved) as e:
            await load(db_module.SessionLocal, snap)
        assert e.value.slots == {sc.a: sc.id_a}
        assert isinstance(e.value, rp.PickedAccountGone)   # 子类:既有调用面照接
    # 按条目名解析的路径不核坐标(非 strict)
    async with db_module.SessionLocal() as s:
        out = await rp._materialize_identities(s, {sc.a: rp.PickedIdentity(
            slot=sc.a, account_id=sc.id_a, env_id=env, system=sc.base,
            base_service=sc.base, identity_env_id=env)})
    assert out[sc.a].username == sc.u1

    # 坐标复原、换池:行挪进了项目池,快照记的是个人池 —— 同样不发
    pid = await _scenario_project_id(sc.sid)
    await _patch(sc.id_a, env_id=env, system=sc.base, owner_id=None, project_id=pid)
    with pytest.raises(rp.PickedAccountMoved) as e:
        await load(db_module.SessionLocal, snap)
    assert e.value.slots == {sc.a: sc.id_a}
    auths, _ = await load(db_module.SessionLocal, {**snap, "credProjectId": pid})
    assert auths[0].username == sc.u1                   # 快照指的就是这个池:照常

    # 行级 @slot 引用:同一道核对
    rows = {"v": 1, "kind": "cases", "aliases": [], "slotMap": {}, "accounts": {},
            "rowBindings": [{"slot": "qa1", **ref, "account_id": sc.id_b,
                             "entry": sc.b}], "credProjectId": None}
    _, row_map = await load(db_module.SessionLocal, rows)
    assert row_map[("qa1", sc.b)].username == sc.u2
    await _patch(sc.id_b, env_id=other)
    with pytest.raises(rp.PickedAccountMoved) as e:
        await load(db_module.SessionLocal, rows)
    assert e.value.slots == {sc.b: sc.id_b}
    async with db_module.SessionLocal() as s:
        await s.execute(sa.delete(AuthAccount).where(AuthAccount.id == sc.id_b))
        await s.commit()
    with pytest.raises(rp.PickedAccountGone) as e:
        await load(db_module.SessionLocal, rows)
    assert not isinstance(e.value, rp.PickedAccountMoved)


def test_context_load_error_names_the_moved_accounts():
    """整单失败的原因:账户坐标变了点名账户 id、说「已变化」—— 不说「已不
    存在」(用户要去查的方向不一样:一个是补账户,一个是看账户被挪到哪了)。"""
    moved = run_dispatcher._context_load_error(rp.PickedAccountMoved({"a": 7, "b": 3}))
    assert moved == ("执行未下发,请处理后重新发起:快照引用的账户 #3、#7 "
                     "的所属系统、环境或凭证池已变化")
    assert "已不存在" not in moved


def test_assert_no_secrets_catches_builtin_users():
    """构建守卫(第二十七轮评审 P1-03):编排单元的场景定义带着内置凭证基座
    (``config.users`` 非空)不许进快照 —— ``cases_snapshot`` 这一道就拦。
    键在、值是空表(冻结前清空的产物)放行。"""
    users = {"old": {"username": "u", "password": "snp-legacy-sentinel"}}

    def _unit(definition: dict) -> dict:
        return execution_snapshot.cases_snapshot(
            scheme=None, exec_config_id=None, exec_revision=None,
            exec_projection=None, exec_source=None, bindings={}, slot_map={},
            circled=[], aliases=[], participant_map={}, env_snapshot={},
            accounts={}, row_bindings=[], addresses={}, carry_ctx=None,
            carry_overrides=None, carry_removals=None, cred_project_id=None,
            kind="unit", ref="a", definition=definition)

    with pytest.raises(ValueError, match="不得携带场景内置凭证"):
        _unit({"steps": [], "config": {"users": users}})
    assert _unit({"steps": [], "config": {"users": {}}})["definition"] == {
        "steps": [], "config": {"users": {}}}
    assert _unit({"steps": []})["definition"] == {"steps": []}


def test_definition_for_snapshot_clears_builtin_users_only():
    """单元定义进快照前清空 ``config.users``:键留着、值是空表(与
    ``strip_builtin_credentials`` 同一份语义);别的配置键与步骤原样;入参不改
    (原件里作者自己的东西不因冻结而丢,返回的也不与入参共用那一层);没有
    内置凭证的定义原样返回。"""
    users = {"old": {"username": "u", "password": "snp-legacy-sentinel"}}
    composed = {"meta": {"tags": ["a"]},
                "steps": [{"kind": "step", "call": {"path": "/x"}}],
                "config": {"users": users, "retries": 1,
                           "participants": [{"key": "maker", "display": "制单人",
                                             "services": {"s": "shared-maker"}}]}}
    out = execution_snapshot.definition_for_snapshot(composed)
    assert out["config"]["users"] == {} and out["config"] is not composed["config"]
    assert out["config"]["retries"] == 1
    assert out["config"]["participants"] == composed["config"]["participants"]
    assert out["steps"] == composed["steps"] and out["meta"] == composed["meta"]
    assert "snp-legacy-sentinel" not in json.dumps(out, ensure_ascii=False)
    assert composed["config"]["users"] == users            # 入参没被改
    clean = {"steps": [], "config": {"retries": 2}}
    assert execution_snapshot.definition_for_snapshot(clean) == clean
    assert execution_snapshot.definition_for_snapshot({"steps": []}) == {"steps": []}
