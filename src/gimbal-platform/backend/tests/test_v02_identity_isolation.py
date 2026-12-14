"""V02 身份隔离(多用户执行改造第 0 批;真引擎端到端)。

「参与者只是标签、引擎不用改」在读码阶段是待验证假设:两个标签两个
会话,隔离靠一个引擎进程同时只跑一个执行,并行行各占一个实例。本文件
用真引擎实跑迁移稿 §1 的三项,判据一律取**服务端看到的认证上下文**
(请求头里的令牌 → 登录账户),不看平台侧的标签映射。

* V02① 短流程:同一服务按 A → B → A 调用 —— 每账户登录一次,三次调用的
  实际操作者依次是 A、B、A,第三步回到 A 的会话(T06 的前半);
* V02② 隔离:数据行 + 行级账号列 + 跨系统取数 —— 每行的操作者、系统与
  行变量一一对应;同一账户被两行使用时各登各的(不共用会话)。并行
  (parallel=3,一行一个实例)与串行(parallel=1,多行共用一个实例连续
  跑)各验一遍:引擎每次 /runs 重新 bootstrap,不沿用上一行的会话;
* V02③ 过期:令牌在执行中途失效后继续执行(T06 的后半「含过期
  刷新」,结论随载体分两种)——
  - 模板路径(``Authorization: ${auth.<标签>.token}``)只在预处理时读
    一次令牌,不刷新、不重放:用到失效令牌的那一步收到 401、按断言
    失败(标成认证类),场景到此为止。首期口径是默认有效期 2 小时、
    不做自动刷新,这里钉的是失效之后的失败形态;
  - 临时调用(``call.user``)401 → 单飞重登录 → 重发一次。

三项都另验:落库的事件、证据体、步骤三面搜不到令牌与口令(日志和报告
不存秘密值)。

桩 = 登录口 + 被测系统同一进程,路径首段是系统命名空间(令牌按系统
签发,一个系统的令牌打不到另一个系统)。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import uuid
from collections import Counter
from collections.abc import Awaitable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import (
    Deployment,
    Environment,
    Service,
    ServiceIdentity,
    SystemEnvInstance,
)
from app.models.execution import (
    Execution,
    ExecutionEvent,
    ExecutionEventEvidence,
    ExecutionStep,
)

from .conftest import seed_identity_fixture
from .helpers import make_draft, register_and_login
from .inbound_fixtures import mk_user
from .test_access_tokens import _user_id
from .test_adhoc_run import (
    CRED,
    EP,
    PLATE_FULL,
    SERVICE,
    SVC,
    SYSTEM,
    _personal,
    _seed_user_auth,
    _wait_terminal,
)
from .test_debug_console import _engine_available
from .test_p35_rollout_fixes import _wait_final
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

needs_engine = pytest.mark.skipif(
    not _engine_available(),
    reason="真 gimbal 引擎不可用(GIMBAL_BIN / importable gimbal)")

# 两个系统(主档服务同名)与三个身份条目(标签 = 条目名)
X, Y = "v02-erp", "v02-crm"
A, B, C = "v02-alice", "v02-bob", "v02-carol"
USERS = {A: ("alice", "pw-alice"), B: ("bob", "pw-bob"),
         C: ("carol", "pw-carol")}
ENV = "v02"


# ── 桩:登录口 + 被测系统 ──────────────────────────────────────────


class _Stub(BaseHTTPRequestHandler):
    """``POST /<系统>/login`` 签发令牌;其余 ``/<系统>/…`` 校验请求头里的
    令牌并回显实际操作者。状态挂类属性 ``st``(夹具每测换新)。"""

    protocol_version = "HTTP/1.1"
    st: dict

    def do_GET(self):
        self._route()

    def do_POST(self):
        self._route()

    def log_message(self, *a):
        pass

    def _route(self) -> None:
        sysname, _, rest = self.path.strip("/").partition("/")
        body = self._read_json()
        if rest.split("?")[0] == "login":
            self._login(sysname, body)
        else:
            self._echo(sysname, body)

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            out = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            out = {}
        return out if isinstance(out, dict) else {}

    def _reply(self, status: int, body: dict) -> None:
        out = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def _login(self, sysname: str, body: dict) -> None:
        st = self.st
        with st["lock"]:
            st["seq"] += 1
            tok = f"tk-{st['seq']:03d}"
            who = (body.get("username"),
                   st["channels"].get(body.get("password")))
            st["ever"][(sysname, tok)] = who
            st["valid"].add((sysname, tok))
            st["logins"].append({"system": sysname, "user": who[0],
                                 "channel": who[1], "token": tok})
        self._reply(200, {"token": tok, "expires_in": st["ttl"]})

    def _identify(self, sysname: str) -> tuple[str | None, str | None, str]:
        """请求头 → (登录账户, 通道, 令牌)。认不出 → (None, None, 原样)。

        两种载体:模板路径的 ``Authorization: Bearer``;``call.user`` 的
        遗留签名头(token = md5(令牌 + 时间戳))。已失效的令牌照样认出
        是哪一个 —— 用例据此判断有没有重登录、有没有重放。
        """
        ever = self.st["ever"]
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            tok = auth[len("Bearer "):]
            who = ever.get((sysname, tok))
            return (*who, tok) if who else (None, None, tok)
        signed, ts = self.headers.get("token"), self.headers.get("timestamp")
        if signed and ts:
            for (system, tok), who in ever.items():
                if system == sysname and hashlib.md5(
                        f"{tok}{ts}".encode()).hexdigest() == signed:
                    return (*who, tok)
        return (None, None, auth or signed or "")

    def _echo(self, sysname: str, body: dict) -> None:
        st = self.st
        # 行标识:场景步骤在请求体 row,临时调用(GET)在查询串 orderNo
        qs = parse_qs(urlparse(self.path).query)
        marks = [body.get("row"), body.get("orderNo"),
                 *(v for k in ("row", "orderNo") for v in qs.get(k) or ())]
        row = next((v for v in marks if v), None)
        user, channel, tok = self._identify(sysname)
        ok = user is not None and (sysname, tok) in st["valid"]
        with st["lock"]:
            st["hits"].append({"system": sysname, "row": row,
                               "user": user if ok else None,
                               "token": tok, "status": 200 if ok else 401})
            first = not st["hit_seen"].is_set()
            st["hit_seen"].set()
        if st["gate"] is not None and first:
            # 首个调用挡在这里(放行与否在到达时就已判定):用例趁这段
            # 时间让已签发的令牌失效,模拟执行中途过期
            st["gate"].wait(60)
        if ok:
            self._reply(200, {"code": 0, "data": {
                "operator": user, "channel": channel,
                "system": sysname, "row": row}})
        else:
            self._reply(401, {"code": 401, "msg": "unauthorized"})


@pytest.fixture
def stub():
    """独立桩(每测换端口、换状态)。返回状态字典,``gate`` 由用例按需置位。"""
    st = {"lock": threading.Lock(), "seq": 0, "ttl": 7200,
          "channels": {},            # 口令 → 通道标签(个人池 / 项目池)
          "ever": {}, "valid": set(), "logins": [], "hits": [],
          "hit_seen": threading.Event(), "gate": None}
    _Stub.st = st
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    st["url"] = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        yield st
    finally:
        if st["gate"] is not None:
            st["gate"].set()         # 用例半途失败也不留悬挂的调用
        srv.shutdown()
        srv.server_close()


# ── 布景与助手 ────────────────────────────────────────────────────


def _real_engine(mock: PlateMock) -> None:
    """真引擎会话 + plate 桩原样回灌(convert 不改步骤;置 None 略过代际门,
    r6 掩码用例同款)。"""
    mock.behaviour = "echo"
    mock.m2 = None


async def _seed(owner_id: int, url: str) -> None:
    """执行人个人池:两个系统、三个条目(登录口与部署地址都指向桩)。"""
    async with db_module.SessionLocal() as db:
        for alias, (user, pw) in USERS.items():
            svc = X if alias in (A, B) else Y
            await seed_identity_fixture(
                db, alias=alias, username=user, password=pw, service=svc,
                env_name=ENV, login_url=f"{url}/{svc}/login", base_url=url,
                owner_id=owner_id, is_default=False)


def _assert(target: str, expected: object) -> dict:
    return {"kind": "assertion", "target": target, "operator": "eq",
            "expected": expected}


def _call(system: str, alias: str, *, expect: str) -> dict:
    """调 ``system`` 的 ``/echo``,身份走模板路径(标签 = 条目名)。请求体的
    ``note`` 把令牌放进普通键(按值掩码的绕过面,r6 同款探针)。"""
    token = f"${{auth.{alias}.token}}"
    return {
        "kind": "step",
        "call": {"protocol": "http", "service": system, "method": "POST",
                 "path": f"/{system}/echo", "timeout": 60,
                 "headers": {"Authorization": f"Bearer {token}"}},
        "request": {"kind": "request",
                    "body": {"row": "${var.row}", "note": token}},
        "strategy": [
            _assert("$.call.response.status", 200),
            _assert("$.call.response.body.data.operator", expect),
            _assert("$.call.response.body.data.system", system),
            _assert("$.call.response.body.data.row", "${var.row}"),
        ],
    }


async def _scenario(client, h, sid: str, steps: list[dict]) -> None:
    r = await client.post("/api/scenarios", headers=h, json=make_draft(
        sid, steps=steps, vars_map={"row": "base", "want": "base"}))
    assert r.status_code in (200, 201), r.text


async def _dataset(client, h, sid: str, rows: list[dict]) -> str:
    r = await client.post(f"/api/scenarios/{sid}/data-sets", headers=h,
                          json={"name": "ds", "rows": rows})
    assert r.status_code in (200, 201), r.text
    return r.json()["datasetId"]


async def _run(client, h, sid: str, *, dataset_id: str | None = None,
               parallel: int = 1) -> Execution:
    body: dict = {"scenarioId": sid,
                  "dataSetIds": [dataset_id] if dataset_id else [],
                  "parallel": parallel}
    r = await client.post("/api/runs", headers=h, json=body)
    assert r.status_code == 201, r.text
    return await _wait_final(r.json()["executionId"])


async def _expire_issued_tokens(
        stub: dict, run: Awaitable[Execution]) -> Execution:
    """等首个调用到达桩 → 已签发令牌全部失效 → 放行,返回终态执行行。"""
    gate = threading.Event()
    stub["gate"] = gate
    task = asyncio.ensure_future(run)
    if not await asyncio.to_thread(stub["hit_seen"].wait, 30):
        task.cancel()                   # 不把在飞的执行留给下一个用例
        pytest.fail("首个调用 30s 内未到达桩")
    with stub["lock"]:
        stub["valid"].clear()
    gate.set()
    return await task


async def _steps(execution_id: int) -> list[ExecutionStep]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(sa.select(ExecutionStep).where(
            ExecutionStep.execution_id == execution_id)
            .order_by(ExecutionStep.id))).scalars())


async def _failed_step_kinds(execution_id: int) -> list[tuple[str, str]]:
    """run.finished 明细里失败步骤的 (error_kind, error_phase)。"""
    async with db_module.SessionLocal() as s:
        payloads = (await s.execute(sa.select(ExecutionEvent.payload).where(
            ExecutionEvent.execution_id == execution_id,
            ExecutionEvent.event_type == "run.finished"))).scalars().all()
    return [(st["error_kind"], st["error_phase"])
            for p in payloads for d in p.get("details") or []
            for st in d.get("steps") or [] if st.get("status") == "failed"]


async def _stored_text(execution_id: int) -> str:
    """落库三面(事件 / 证据体 / 步骤)的文本拼接(搜秘密值用)。"""
    async with db_module.SessionLocal() as s:
        events = (await s.execute(sa.select(
            ExecutionEvent.message, ExecutionEvent.payload).where(
            ExecutionEvent.execution_id == execution_id))).all()
        evidence = (await s.execute(sa.select(
            ExecutionEventEvidence.evidence).where(
            ExecutionEventEvidence.execution_id == execution_id))).scalars().all()
        steps = (await s.execute(sa.select(
            ExecutionStep.call_summary, ExecutionStep.error,
            ExecutionStep.assertions, ExecutionStep.failure_evidence).where(
            ExecutionStep.execution_id == execution_id))).all()
    return json.dumps([events, evidence, steps], ensure_ascii=False,
                      default=str)


async def _assert_no_secrets(execution_id: int, stub: dict,
                             passwords: list[str]) -> None:
    """落库三面搜不到令牌与口令;掩码确实启用(普通键 ``note`` 上的令牌
    被换成掩码,防「没带秘密跑了个空」)。"""
    blob = await _stored_text(execution_id)
    secrets = [x["token"] for x in stub["logins"]] + list(passwords)
    leaked = [x for x in secrets if x in blob]
    assert not leaked, f"落库面出现 {len(leaked)} 个秘密值"
    assert '"note": "***redacted***"' in blob


# ── V02①:同一服务 A → B → A ──────────────────────────────────────


@needs_engine
async def test_v02_1_same_service_a_b_a(
    client, plate_mock: PlateMock, real_engine_session, stub,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """三个步骤都打同一个服务,身份依次 A、B、A:服务端看到的操作者依次是
    alice、bob、alice,第三步用的是第一步那个会话的令牌;每个账户只登录
    一次(预处理期登录,不在步骤间反复登录)。"""
    _real_engine(plate_mock)
    h = await register_and_login(client, "v02_aba", "pw123456")
    uid = await _user_id("v02_aba")
    await _seed(uid, stub["url"])
    sid = "sc-v02-aba"
    await _scenario(client, h, sid, [
        _call(X, A, expect="alice"), _call(X, B, expect="bob"),
        _call(X, A, expect="alice")])

    ex = await _run(client, h, sid)
    assert (ex.status, ex.total_runs, ex.passed, ex.failed) == (
        "done", 1, 1, 0), str(ex.config_json)[:300]

    assert sorted(x["user"] for x in stub["logins"]) == ["alice", "bob"]
    assert all(x["system"] == X for x in stub["logins"])
    hits = stub["hits"]
    assert [x["user"] for x in hits] == ["alice", "bob", "alice"]
    assert [x["row"] for x in hits] == ["base"] * 3
    assert hits[0]["token"] != hits[1]["token"]      # 两个标签两个会话
    assert hits[2]["token"] == hits[0]["token"]      # 第三步回到 A 的会话
    assert {x["token"] for x in hits} == {
        x["token"] for x in stub["logins"]}          # 用到的都是本执行签发的

    assert [s.status for s in await _steps(ex.id)] == ["passed"] * 3
    await _assert_no_secrets(ex.id, stub,
                             [pw for _u, pw in USERS.values()])


# ── V02②:数据行 + 行级账号列 + 跨系统取数 ────────────────────────


@needs_engine
@pytest.mark.parametrize("parallel", [3, 1])
async def test_v02_2_rows_do_not_cross_accounts(
    client, plate_mock: PlateMock, real_engine_session, stub, parallel,  # noqa: F811 — 同上
):
    """三行数据,每行打两个系统:ERP 按行级账号列换人(A、B、A),CRM 固定
    carol。每行看到的操作者、系统、行变量一一对应;alice 被两行使用,
    两行各登各的(6 次登录、6 个不同令牌)—— 并行时一行一个引擎实例,
    串行时多行共用一个实例连续跑,都不沿用上一行的会话。"""
    _real_engine(plate_mock)
    h = await register_and_login(client, "v02_rows", "pw123456")
    uid = await _user_id("v02_rows")
    await _seed(uid, stub["url"])
    sid = "sc-v02-rows"
    await _scenario(client, h, sid, [
        _call(X, A, expect="${var.want}"),       # 行级账号列决定实际身份
        _call(Y, C, expect="carol"),             # 跨系统取数
    ])
    rows = [
        {"row": "r0", "want": "alice", f"@slot.{A}": A},
        {"row": "r1", "want": "bob", f"@slot.{A}": B},
        {"row": "r2", "want": "alice", f"@slot.{A}": A},
    ]
    ds = await _dataset(client, h, sid, rows)

    ex = await _run(client, h, sid, dataset_id=ds, parallel=parallel)
    assert (ex.status, ex.total_runs, ex.passed, ex.failed) == (
        "done", 3, 3, 0), str(ex.config_json)[:300]

    assert len(stub["hits"]) == 6                 # 3 行 × 2 系统,各一次
    got = {(x["row"], x["system"]): x["user"] for x in stub["hits"]}
    assert got == {
        **{(r["row"], X): USERS[r[f"@slot.{A}"]][0] for r in rows},
        **{(r["row"], Y): "carol" for r in rows}}

    assert Counter((x["system"], x["user"]) for x in stub["logins"]) == Counter(
        {(X, "alice"): 2, (X, "bob"): 1, (Y, "carol"): 3})
    for system in (X, Y):
        used = [x["token"] for x in stub["hits"] if x["system"] == system]
        assert len(set(used)) == 3                # 三行三份会话,互不共用
    await _assert_no_secrets(ex.id, stub,
                             [pw for _u, pw in USERS.values()])


# ── V02③:令牌失效后继续执行 ──────────────────────────────────────


@needs_engine
async def test_v02_3_template_path_expired_token_fails_without_replay(
    client, plate_mock: PlateMock, real_engine_session, stub,  # noqa: F811 — 同上
):
    """模板路径:首个调用在途时令牌全部失效 → 首步照常通过,第二步收到一次
    401、按断言失败,场景到此为止(第三步不再发出)。不重登录、不重放
    (失效的令牌不会再去打业务接口);失败标成认证类,断言信息带
    ``auth_status:401``。"""
    _real_engine(plate_mock)
    h = await register_and_login(client, "v02_exp", "pw123456")
    uid = await _user_id("v02_exp")
    await _seed(uid, stub["url"])
    sid = "sc-v02-exp"
    await _scenario(client, h, sid, [
        _call(X, A, expect="alice"), _call(X, B, expect="bob"),
        _call(X, A, expect="alice")])

    ex = await _expire_issued_tokens(stub, _run(client, h, sid))
    tokens = {x["user"]: x["token"] for x in stub["logins"]}
    assert sorted(tokens) == ["alice", "bob"]       # 失效前两个会话都已登录

    assert [(x["status"], x["token"]) for x in stub["hits"]] == [
        (200, tokens["alice"]), (401, tokens["bob"])]   # 各一次,没有重放
    assert len(stub["logins"]) == 2                   # 没有重登录

    assert (ex.status, ex.passed, ex.failed) == ("failed", 0, 1)
    steps = await _steps(ex.id)
    assert [s.status for s in steps] == ["passed", "failed"]
    assert "auth_status:401" in steps[1].error
    assert await _failed_step_kinds(ex.id) == [("auth", "verifying")]
    await _assert_no_secrets(ex.id, stub,
                             [pw for _u, pw in USERS.values()])


# ── V02③(另一载体):临时调用 call.user 重登录并重发一次 ─────────


async def _seed_adhoc_target(url: str) -> None:
    """临时调用布景:被调条目(username-ref)+ 默认环境实例(settle@2.1,
    登录口指向桩)+ 部署地址指向桩。账户由 ``_seed_user_auth`` 另种。"""
    async with db_module.SessionLocal() as s:
        env = Environment(name=f"env-{uuid.uuid4().hex[:6]}", is_default=True)
        s.add(env)
        await s.flush()
        s.add(Service(name=SERVICE, system=SYSTEM, kind="plate"))
        s.add(ServiceIdentity(
            alias_name=SVC, base_service=SERVICE, env_id=env.id,
            ref_mode="username", ref_username=f"{CRED}-user"))
        s.add(SystemEnvInstance(
            system=SYSTEM, env_id=env.id, line="2.1",
            login_url=f"{url}/{SYSTEM}/login"))
        s.add(Deployment(base_service=SERVICE, env_id=env.id, base_url=url))
        await s.commit()


@needs_engine
async def test_v02_3_call_user_relogins_and_resends_once(
    client, plate_mock: PlateMock, real_engine_session, stub,  # noqa: F811 — 同上
):
    """临时调用(``call.user``,遗留签名头)两步:首步在途时令牌失效 →
    第二步 401 → 引擎按标签重登录 → 用新令牌重发一次 → 通过。重发恰好
    一次;第二步首发的就是第一步那个令牌(没有偷偷换会话)。

    重登录的判据是会话**按时间**已过期或距到期不足 5 分钟
    (AuthManager.get_auth)—— 这之外收到 401 只会拿原令牌重发一次。
    这里把签发有效期压到 1 秒,落在判据之内。"""
    _real_engine(plate_mock)
    stub["ttl"] = 1            # 签发的会话 1 秒到期 → 引擎按「该刷新」处理
    await _seed_adhoc_target(stub["url"])
    await mk_user("v02_adhoc", role="admin")
    account_user = await _seed_user_auth("v02_adhoc")
    h = await _personal(client, "v02_adhoc", scope_aliases=(SVC,),
                        cred_usernames=(account_user,))
    plate_mock.fulls[EP] = {
        **PLATE_FULL,
        "binding": {**PLATE_FULL["binding"],
                    "path": f"/{SYSTEM}/orders/query"}}
    plate_mock.lines[SYSTEM] = [
        {"line": "2.1", "revisions": 3, "latest": "2.1#3"}]
    steps = [
        {"endpoint": EP, "service": SVC, "body": {"orderNo": order},
         "strategy": [_assert("$.call.response.body.data.operator",
                              account_user)]}
        for order in ("PO1", "PO2")
    ]

    async def _post() -> Execution:
        r = await client.post("/api/runs", headers=h, json={"steps": steps})
        assert r.status_code == 201, r.text
        return await _wait_terminal(r.json()["executionId"], timeout_s=90)

    ex = await _expire_issued_tokens(stub, _post())
    assert [x["user"] for x in stub["logins"]] == [account_user] * 2

    assert [(x["row"], x["status"], x["token"]) for x in stub["hits"]] == [
        ("PO1", 200, "tk-001"), ("PO2", 401, "tk-001"), ("PO2", 200, "tk-002")]
    assert (ex.status, ex.passed, ex.failed) == ("done", 1, 0)

    blob = await _stored_text(ex.id)
    assert "call.exchange" in blob             # 证据面确实落了库
    secrets = [x["token"] for x in stub["logins"]] + [f"{CRED}-pass"]
    assert not [x for x in secrets if x in blob]
