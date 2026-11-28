"""UPC 3B 核心包 server 契约测试:执行器按键状态机(随 0.2.0 发布)。

覆盖计划「切片 3B · 认领、派发与恢复」开工依赖段与执行器按键状态机:

  - POST /runs 按 executionId 去重:同键同指纹幂等应答(200 + 原
    runId,已结束附终态摘要),同键异指纹 409 execution_key_conflict
    (带原 runId 与状态),已封口 409 execution_key_closed,容量占用
    409 one_run_at_a_time;不带 executionId 的场景执行行为不变;
  - 按键查询/按键封口端点:unregistered/running/finished/closed 同组
    应答,running/finished 附登记指纹、不一致 409,封口幂等、已登记键
    不改状态原样返回登记结果;
  - 键索引常驻到进程退出:600s 终态回收只回收注册表条目与事件缓冲
    (GET /runs/{id} 404 后按键查询仍 finished,同键重发不产生第二个
    业务 run);
  - 终态摘要:有界定长字段(结束状态三种/exit code 与计数/错误码/
    run.finished data 原文 sha256),不含自由文本与秘密;
  - 登记之后到线程成功启动之间的同一异常保护 → 503 run_start_failed,
    键收口为已结束(无卡死 running,容量随即释放);
  - 按键两端点鉴权先于一切(401 不读状态不写封口标记)。

GET /runs/{id} 与 POST /runs 同鉴权的断言在 test_server_debug.py
(test_unknown_run_404 三腿)。
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

import pytest

fastapi_testclient = pytest.importorskip("fastapi.testclient")

from gimbal.cli.context import CLIContext
from gimbal.core.scenario_runner import RuntimeControl as _RealRC  # 503 用例恢复段用
from gimbal.core.server import create_app


def _scenario_dict(sid="key-sc") -> dict:
    return {
        "kind": "scenario", "scenarioId": sid,
        "meta": {"name": "t", "description": "d", "module": "m", "priority": 1,
                 "author": "a", "owner": "o", "tags": [], "version": "1.0",
                 "createTime": "2026-09-27T00:00:00Z", "expire": False,
                 "requirementRef": []},
        "config": {}, "resource": {},
        "steps": [{"kind": "step",
                   "call": {"protocol": "echo", "message": sid},
                   "strategy": []}],
    }


_ORIG_BUILD = None


def _capture_orig():
    global _ORIG_BUILD
    import gimbal.protocols.registry as preg
    if _ORIG_BUILD is None:
        _ORIG_BUILD = preg.build_default_protocol_registry


@pytest.fixture()
def client(monkeypatch):
    import gimbal.protocols.registry as _preg
    from debugger.test_batch_e import ProgEcho
    _capture_orig()

    def _registry_with_echo(**kw):
        reg = _ORIG_BUILD(**kw)
        if "echo" not in reg:
            reg.register(ProgEcho())
        return reg

    monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "unit-test")
    monkeypatch.setattr(
        _preg, "build_default_protocol_registry",
        lambda **kw: _registry_with_echo(**kw),
    )
    app = create_app(CLIContext())
    return fastapi_testclient.TestClient(app, client=("127.0.0.1", 50000))


H = {"X-Gimbal-Token": "unit-test"}

# 终态摘要的定长字段集(计划:结束状态三种 + exit code 与计数(沿用状态
# 端点 summary 的那组字段)+ 错误码 + run.finished data 原文哈希)
SUMMARY_FIELDS = {"status", "exitCode", "total", "passed", "failed", "skipped",
                  "halted", "blocked", "repaired", "attempts", "errorCode",
                  "finishedHash"}


def _wait_finished(client, run_id, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get(f"/runs/{run_id}", headers=H).json()
        if st["status"] != "running":
            return st
        time.sleep(0.1)
    raise AssertionError("run 未在限时内结束")


def _key_query(client, key, fingerprint=None):
    params = {"fingerprint": fingerprint} if fingerprint is not None else None
    return client.get(f"/runs/key/{key}", headers=H, params=params)


def _seal(client, key, fingerprint=None):
    return client.post(f"/runs/key/{key}/seal", headers=H,
                       json={"fingerprint": fingerprint})


def _post_run(client, body):
    return client.post("/runs", headers=H, json=body)


def _paused_keyed_run(client, key, fp):
    """debug 暂停卡住一个带键 run(测试后须 continue 放行)。"""
    r = client.post("/runs", headers=H, json={
        "target": _scenario_dict("hold-sc"),
        "options": {"debug": {"pause": "every_step", "wait_timeout": 8}},
        "executionId": key, "fingerprint": fp,
    })
    assert r.status_code == 200, r.text
    rid = r.json()["runId"]
    return rid


def _release_paused_run(client, rid):
    client.post(f"/runs/{rid}/debug", headers=H,
                json={"command": {"kind": "continue"}})
    return _wait_finished(client, rid, timeout=15.0)


# ── POST /runs 按键去重 ────────────────────────────────────────────


class TestKeyedPost:

    def test_register_then_replay_finished(self, client):
        r1 = _post_run(client, {"target": _scenario_dict("k1"),
                                 "executionId": "exec-k1",
                                 "fingerprint": "fp-k1"})
        assert r1.status_code == 200, r1.text
        body = r1.json()
        rid = body["runId"]
        # 首发:重发字段为空(首发不是重发命中)
        assert body["status"] is None
        assert body["summary"] is None
        _wait_finished(client, rid)

        # 同键同指纹重发:200 + 原 runId + finished + 终态摘要
        r2 = _post_run(client, {"target": _scenario_dict("k1"),
                                "executionId": "exec-k1",
                                "fingerprint": "fp-k1"})
        assert r2.status_code == 200, r2.text
        replay = r2.json()
        assert replay["runId"] == rid
        assert replay["status"] == "finished"
        summary = replay["summary"]
        assert summary["status"] == "success"
        assert summary["exitCode"] == 0
        assert summary["errorCode"] is None
        assert len(summary["finishedHash"]) == 64

    def test_replay_while_running(self, client):
        rid = _paused_keyed_run(client, "exec-k2", "fp-k2")
        try:
            r2 = _post_run(client, {"target": _scenario_dict("k2"),
                                    "executionId": "exec-k2",
                                    "fingerprint": "fp-k2"})
            assert r2.status_code == 200, r2.text
            replay = r2.json()
            assert replay["runId"] == rid
            assert replay["status"] == "running"
            assert replay["summary"] is None
        finally:
            _release_paused_run(client, rid)

    def test_same_key_diff_fingerprint_409(self, client):
        rid = _paused_keyed_run(client, "exec-k3", "fp-a")
        try:
            r = _post_run(client, {"target": _scenario_dict("k3"),
                                   "executionId": "exec-k3",
                                   "fingerprint": "fp-b"})
            assert r.status_code == 409
            detail = r.json()["detail"]
            assert detail["code"] == "execution_key_conflict"
            assert detail["runId"] == rid
            assert detail["status"] == "running"
        finally:
            _release_paused_run(client, rid)
        # 已结束键的异指纹重发同样 409,状态带 finished
        r = _post_run(client, {"target": _scenario_dict("k3"),
                               "executionId": "exec-k3",
                               "fingerprint": "fp-c"})
        assert r.status_code == 409
        detail = r.json()["detail"]
        assert detail["code"] == "execution_key_conflict"
        assert detail["status"] == "finished"

    def test_closed_key_post_409(self, client):
        seal = _seal(client, "exec-k4")
        assert seal.status_code == 200 and seal.json()["result"] == "closed"
        r = _post_run(client, {"target": _scenario_dict("k4"),
                               "executionId": "exec-k4",
                               "fingerprint": "fp-k4"})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "execution_key_closed"

    def test_capacity_409_one_run_at_a_time(self, client):
        rid = _paused_keyed_run(client, "exec-k5", "fp-k5")
        try:
            r = _post_run(client, {"target": _scenario_dict("k5b"),
                                   "executionId": "exec-k5b",
                                   "fingerprint": "fp-k5b"})
            assert r.status_code == 409
            assert r.json()["detail"]["code"] == "one_run_at_a_time"
        finally:
            _release_paused_run(client, rid)
        # 收口后容量释放,新键可登记
        r = _post_run(client, {"target": _scenario_dict("k5b"),
                               "executionId": "exec-k5b",
                               "fingerprint": "fp-k5b"})
        assert r.status_code == 200

    def test_unkeyed_behavior_unchanged(self, client):
        """不带 executionId(场景执行)行为不变:不去重、状态面同旧。"""
        r1 = _post_run(client, {"target": _scenario_dict("u1")})
        assert r1.status_code == 200
        rid1 = r1.json()["runId"]
        _wait_finished(client, rid1)
        r2 = _post_run(client, {"target": _scenario_dict("u1")})
        assert r2.status_code == 200
        assert r2.json()["runId"] != rid1


# ── 按键查询 / 按键封口 ────────────────────────────────────────────


class TestKeyQueryAndSeal:

    def test_query_unregistered(self, client):
        r = _key_query(client, "exec-nope")
        assert r.status_code == 200
        body = r.json()
        assert body["result"] == "unregistered"
        # 无登记事实:不带 runId 与指纹
        assert body["runId"] is None and body["fingerprint"] is None

    def test_query_running_finished_and_fingerprint_legs(self, client):
        rid = _paused_keyed_run(client, "exec-q1", "fp-q1")
        try:
            r = _key_query(client, "exec-q1", fingerprint="fp-q1")
            assert r.status_code == 200
            body = r.json()
            assert body["result"] == "running"
            assert body["runId"] == rid
            assert body["fingerprint"] == "fp-q1"
            assert body["summary"] is None
            # 异指纹 → execution_key_conflict(带原 runId 与状态)
            r = _key_query(client, "exec-q1", fingerprint="fp-OTHER")
            assert r.status_code == 409
            detail = r.json()["detail"]
            assert detail["code"] == "execution_key_conflict"
            assert detail["runId"] == rid
            assert detail["status"] == "running"
            # 缺省指纹 → 不比较
            r = _key_query(client, "exec-q1")
            assert r.status_code == 200 and r.json()["result"] == "running"
        finally:
            _release_paused_run(client, rid)
        r = _key_query(client, "exec-q1", fingerprint="fp-q1")
        assert r.json()["result"] == "finished"
        assert r.json()["summary"]["status"] == "success"

    def test_key_index_survives_registry_reap(self, client, monkeypatch):
        """600s 回收只回收注册表条目;键索引常驻,重发不产生第二个 run。"""
        monkeypatch.setattr("gimbal.core.server_debug._REAP_TTL_SEC", 0.05)
        r = _post_run(client, {"target": _scenario_dict("reap-key"),
                               "executionId": "exec-reap",
                               "fingerprint": "fp-reap"})
        rid = r.json()["runId"]
        # TTL 0.05s:注册表条目在状态轮询开始前就可能已回收,等终态
        # 不能走 /runs/{id}(旧用例同款坑)—— 改等键索引转 finished
        deadline = time.time() + 10
        while time.time() < deadline:
            if _key_query(client, "exec-reap").json()["result"] == "finished":
                break
            time.sleep(0.05)
        assert _key_query(client, "exec-reap").json()["result"] == "finished"
        # 等注册表条目回收(状态端点 404)
        deadline = time.time() + 5
        while time.time() < deadline:
            if client.get(f"/runs/{rid}", headers=H).status_code == 404:
                break
            time.sleep(0.05)
        assert client.get(f"/runs/{rid}", headers=H).status_code == 404
        # 键查询仍 finished(键索引没随回收删除)
        q = _key_query(client, "exec-reap")
        assert q.status_code == 200
        body = q.json()
        assert body["result"] == "finished"
        assert body["runId"] == rid
        assert body["summary"]["status"] == "success"
        # 同键同指纹重发:幂等应答仍是原 runId,不开第二个业务 run
        r2 = _post_run(client, {"target": _scenario_dict("reap-key"),
                                "executionId": "exec-reap",
                                "fingerprint": "fp-reap"})
        assert r2.status_code == 200
        assert r2.json()["runId"] == rid
        assert r2.json()["status"] == "finished"

    def test_seal_unknown_idempotent(self, client):
        r = _seal(client, "exec-seal1")
        assert r.status_code == 200 and r.json()["result"] == "closed"
        # 封口幂等:对已封口的键再次封口仍返回 closed
        r = _seal(client, "exec-seal1")
        assert r.status_code == 200 and r.json()["result"] == "closed"
        # 封口后同键 POST 被拒
        r = _post_run(client, {"target": _scenario_dict("s1"),
                               "executionId": "exec-seal1",
                               "fingerprint": "fp-s1"})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "execution_key_closed"
        # 封口键查询 → closed,不带指纹
        q = _key_query(client, "exec-seal1")
        assert q.json()["result"] == "closed"
        assert q.json()["runId"] is None

    def test_seal_registered_returns_registration(self, client):
        """键已登记:封口不改状态,原样返回登记结果。"""
        rid = _paused_keyed_run(client, "exec-seal2", "fp-s2")
        try:
            r = _seal(client, "exec-seal2", fingerprint="fp-s2")
            assert r.status_code == 200
            body = r.json()
            assert body["result"] == "running"
            assert body["runId"] == rid
            # 状态未被改写:查询仍 running
            assert _key_query(client, "exec-seal2").json()["result"] == "running"
            # 封口请求异指纹 → 同样按 execution_key_conflict 处理
            r = _seal(client, "exec-seal2", fingerprint="fp-OTHER")
            assert r.status_code == 409
            assert r.json()["detail"]["code"] == "execution_key_conflict"
        finally:
            _release_paused_run(client, rid)
        # 已结束键封口:原样返回 finished + 终态摘要
        r = _seal(client, "exec-seal2", fingerprint="fp-s2")
        assert r.json()["result"] == "finished"
        assert r.json()["summary"]["status"] == "success"

    def test_query_seal_auth_before_state(self, client, monkeypatch):
        """鉴权失败 401:不进 reg_lock、不读状态、不写封口标记。"""
        r = client.get("/runs/key/exec-auth")
        assert r.status_code == 401
        r = client.post("/runs/key/exec-auth/seal", json={})
        assert r.status_code == 401
        r = client.get("/runs/key/exec-auth",
                       headers={"X-Gimbal-Token": "wrong"})
        assert r.status_code == 401
        # 鉴权失败路径没写封口标记:带对 token 查询仍是 unregistered
        assert _key_query(client, "exec-auth").json()["result"] == "unregistered"
        # 未配置凭据的实例只允许回环
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        remote = fastapi_testclient.TestClient(
            create_app(CLIContext()), client=("10.0.0.5", 50001))
        assert remote.get("/runs/key/x").status_code == 403
        assert remote.post("/runs/key/x/seal", json={}).status_code == 403


# ── 登记后启动段异常 → 503 ──────────────────────────────────────────


class TestStartupFailure503:

    def test_start_segment_failure_503(self, client, monkeypatch):
        """登记之后到线程启动之前出异常 → 503,键收口已结束,容量释放。"""
        import gimbal.core.scenario_runner as _sr

        class _Boom(Exception):
            pass

        def _raising_rc(*a, **kw):
            raise _Boom("rc construction failed")

        monkeypatch.setattr(_sr, "RuntimeControl", _raising_rc)
        r = _post_run(client, {"target": _scenario_dict("rc-boom"),
                               "executionId": "exec-rc1",
                               "fingerprint": "fp-rc1"})
        assert r.status_code == 503, r.text
        assert r.json()["detail"]["code"] == "run_start_failed"

        # 键已收口为已结束,附终态摘要(错误码 = 启动失败)
        q = _key_query(client, "exec-rc1", fingerprint="fp-rc1")
        assert q.status_code == 200
        body = q.json()
        assert body["result"] == "finished"
        assert body["runId"] is not None
        summary = body["summary"]
        assert summary["status"] == "failed"
        assert summary["errorCode"] == "run_start_failed"
        assert summary["exitCode"] != 0
        assert summary["finishedHash"] is None  # 从未起 run,无 run.finished
        # 注册表条目同一次写成终态(无卡死 running:状态可查、容量可释放)
        rid = body["runId"]
        st = client.get(f"/runs/{rid}", headers=H).json()
        assert st["status"] == "finished"
        assert st["error"] == "run_start_failed"
        # 503 重发(同键同指纹):幂等应答 finished + 终态摘要
        r2 = _post_run(client, {"target": _scenario_dict("rc-boom"),
                                "executionId": "exec-rc1",
                                "fingerprint": "fp-rc1"})
        assert r2.status_code == 200
        assert r2.json()["status"] == "finished"
        assert r2.json()["summary"]["errorCode"] == "run_start_failed"

        # 容量随即释放:新键可正常登记执行
        monkeypatch.setattr(_sr, "RuntimeControl", _RealRC)
        r3 = _post_run(client, {"target": _scenario_dict("rc-ok"),
                                "executionId": "exec-rc2",
                                "fingerprint": "fp-rc2"})
        assert r3.status_code == 200, r3.text
        _wait_finished(client, r3.json()["runId"])
        assert _key_query(client, "exec-rc2").json()[
            "summary"]["status"] == "success"



# ── 终态摘要形态 ───────────────────────────────────────────────────


class TestSummaryShape:

    def test_success_summary_field_set(self, client):
        r = _post_run(client, {"target": _scenario_dict("sum-ok"),
                               "executionId": "exec-sum1",
                               "fingerprint": "fp-sum1"})
        rid = r.json()["runId"]
        _wait_finished(client, rid)
        summary = _key_query(client, "exec-sum1").json()["summary"]
        assert set(summary) == SUMMARY_FIELDS
        assert summary["status"] == "success"
        assert summary["exitCode"] == 0
        assert summary["errorCode"] is None
        # run.finished 事件 data 原文的 sha256
        assert len(summary["finishedHash"]) == 64
        int(summary["finishedHash"], 16)

    def test_cancelled_summary(self, client, monkeypatch):
        """协作取消以 halted 收尾 → 摘要结束状态 = cancelled。"""
        import threading

        import gimbal.protocols.registry as preg
        from debugger.test_batch_e import ProgEcho
        _capture_orig()

        gate = threading.Event()
        release = threading.Event()

        class _Gated(ProgEcho):
            protocol = "echo"

            def send(self, spec, view):
                gate.set()
                release.wait(timeout=10.0)
                return super().send(spec, view)

        def _registry_with_gated(**kw):
            reg = _ORIG_BUILD(**kw)
            reg.register(_Gated())
            return reg

        monkeypatch.setattr(
            preg, "build_default_protocol_registry", _registry_with_gated)
        two_step = _scenario_dict("sum-cancel")
        two_step["steps"].append({"kind": "step",
                                  "call": {"protocol": "echo",
                                           "message": "s2"},
                                  "strategy": []})
        r = _post_run(client, {"target": two_step,
                               "executionId": "exec-sum2",
                               "fingerprint": "fp-sum2"})
        rid = r.json()["runId"]
        assert gate.wait(timeout=10.0), "run 未进入发送"
        rc = client.post(f"/runs/{rid}/cancel", headers=H)
        assert rc.status_code == 200 and rc.json()["accepted"] is True
        release.set()
        _wait_finished(client, rid)
        summary = _key_query(client, "exec-sum2").json()["summary"]
        assert summary["status"] == "cancelled"
        # 单场景取消收口:error=1、halted=0 —— 判定来自
        # __scenario_cancelled__ 步骤行,不靠计数
        assert summary["exitCode"] != 0
        assert summary["halted"] == 0
