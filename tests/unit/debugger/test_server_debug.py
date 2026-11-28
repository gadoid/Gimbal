"""批次 E server 测试：/runs 异步启动 + 调试命令（token 硬前置）+ SSE 事件流。

验收门（v2.1 批次 E）：经 server 单步调试一个运行中场景。
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))

import pytest

fastapi_testclient = pytest.importorskip("fastapi.testclient")

from gimbal.cli.context import CLIContext
from gimbal.core.server import create_app


def _scenario_dict(sid="srv-sc", bad=False) -> dict:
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


@pytest.fixture()
def client(monkeypatch):
    # echo 协议注册：monkeypatch build_default_dispatcher 太重 —— server 每 run
    # 全新 bootstrap；这里直接向默认注册表补 echo（进程内共享，幂等）
    from gimbal.protocols.registry import build_default_protocol_registry
    from debugger.test_batch_e import ProgEcho
    import gimbal.protocols.registry as _preg
    _capture_orig()
    monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "unit-test")
    monkeypatch.setattr(
        _preg, "build_default_protocol_registry",
        lambda **kw: _registry_with_echo(**kw),
    )
    app = create_app(CLIContext())
    # S-6:POST /runs 无 token 时仅回环可用 —— TestClient 模拟回环来源
    return fastapi_testclient.TestClient(app, client=("127.0.0.1", 50000))


_ORIG_BUILD = None


def _registry_with_echo(**kw):
    from debugger.test_batch_e import ProgEcho
    reg = _ORIG_BUILD(**kw)
    if "echo" not in reg:
        reg.register(ProgEcho())
    return reg


def _capture_orig():
    global _ORIG_BUILD
    import gimbal.protocols.registry as preg
    if _ORIG_BUILD is None:
        _ORIG_BUILD = preg.build_default_protocol_registry


def _wait_finished(client, run_id, timeout=15.0):
    # UPC 3B:状态端点与 POST /runs 同一条鉴权 —— 环境配了 token 就带上
    tok = os.environ.get("GIMBAL_SERVER_TOKEN")
    headers = {"X-Gimbal-Token": tok} if tok else None
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get(f"/runs/{run_id}", headers=headers).json()
        if st["status"] != "running":
            return st
        time.sleep(0.1)
    raise AssertionError("run 未在限时内结束")


class TestServerAuth:

    def test_debug_endpoint_forbidden_without_token_env(self, client, monkeypatch):
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        r = client.post("/runs/xxx/debug", json={"command": {"kind": "continue"}})
        assert r.status_code == 403
        assert "GIMBAL_SERVER_TOKEN" in r.json()["detail"]

    def test_debug_endpoint_rejects_wrong_token(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "s3cret")
        r = client.post("/runs/xxx/debug", json={"command": {"kind": "continue"}},
                        headers={"X-Gimbal-Token": "wrong"})
        assert r.status_code == 401
        r2 = client.post(
            "/runs/xxx/debug", json={"command": {"kind": "continue"}},
            headers={"Authorization": "Bearer s3cret"})
        assert r2.status_code in (404, 409)   # 鉴权过了，卡在 run 不存在

    def test_events_requires_token(self, client, monkeypatch):
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        assert client.get("/runs/xxx/events").status_code == 403


class TestAsyncRun:

    def test_run_lifecycle_and_status(self, client):
        r = client.post("/runs", headers={"X-Gimbal-Token": "unit-test"},
                        json={"target": _scenario_dict()})
        assert r.status_code == 200
        run_id = r.json()["runId"]
        st = _wait_finished(client, run_id)
        assert st["summary"]["exitCode"] == 0
        assert st["summary"]["passed"] == 1

    def test_second_run_rejected_while_running(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t")
        # 用 debug 暂停卡住第一个 run（every_step 暂停 + 不给命令）
        r = client.post("/runs", json={
            "target": _scenario_dict(),
            "options": {"debug": {"pause": "every_step", "wait_timeout": 8}},
        }, headers={"X-Gimbal-Token": "t"})
        assert r.status_code == 200
        rid = r.json()["runId"]
        try:
            r2 = client.post("/runs", json={"target": _scenario_dict()},
                             headers={"X-Gimbal-Token": "t"})
            assert r2.status_code == 409
        finally:
            # 下发 continue 让其结束
            client.post(f"/runs/{rid}/debug", json={"command": {"kind": "continue"}},
                        headers={"X-Gimbal-Token": "t"})
            _wait_finished(client, rid, timeout=15)

    def test_unknown_run_404(self, client):
        # UPC 3B:状态端点与 POST /runs 同鉴权 —— fixture 配了 token,
        # 无头/错头 401,带头才见 404
        assert client.get("/runs/nope").status_code == 401
        assert client.get(
            "/runs/nope", headers={"X-Gimbal-Token": "wrong"}).status_code == 401
        assert client.get(
            "/runs/nope", headers={"X-Gimbal-Token": "unit-test"}).status_code == 404


class TestDebugOverServer:

    def test_single_step_debug_via_server(self, client, monkeypatch):
        """验收门：经 server 单步调试一个运行中场景（every_step + continue）。"""
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "tok-1")
        r = client.post("/runs", json={
            "target": _scenario_dict("dbg-sc"),
            "options": {"debug": {"pause": "every_step", "wait_timeout": 10}},
        }, headers={"X-Gimbal-Token": "tok-1"})
        assert r.status_code == 200
        rid = r.json()["runId"]
        assert r.json()["debugEnabled"] is True

        # 等待进入暂停（debug.session 事件出现 / 状态仍 running）
        deadline = time.time() + 10
        paused = False
        while time.time() < deadline:
            # UPC 3B:状态端点同鉴权 —— 带 tok-1
            st = client.get(f"/runs/{rid}",
                            headers={"X-Gimbal-Token": "tok-1"}).json()
            if st["status"] == "running":
                # 有暂停输出即可下发 continue
                r2 = client.post(f"/runs/{rid}/debug",
                                 json={"command": {"kind": "continue"}},
                                 headers={"X-Gimbal-Token": "tok-1"})
                if r2.status_code == 200 and r2.json()["accepted"]:
                    paused = True
                    break
            else:
                break
            time.sleep(0.1)
        assert paused, "未能进入调试暂停"

        st = _wait_finished(client, rid, timeout=15)
        assert st["summary"]["exitCode"] == 0

    def test_sse_stream_emits_events(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "tok-2")
        r = client.post("/runs", json={"target": _scenario_dict("sse-sc")},
                        headers={"X-Gimbal-Token": "tok-2"})
        rid = r.json()["runId"]
        _wait_finished(client, rid)

        with client.stream("GET", f"/runs/{rid}/events",
                           headers={"X-Gimbal-Token": "tok-2"}) as resp:
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("text/event-stream")
            body = "".join(resp.iter_text())
        assert "run.start" in body or "run.end" in body
        assert "event: done" in body


def test_sse_id_is_seq(client, monkeypatch):
    """S-5：SSE id = 事件 seq（单调递增,从 1 起）。"""
    monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "tok-seq")
    r = client.post("/runs", json={"target": _scenario_dict("sse-seq-sc")},
                    headers={"X-Gimbal-Token": "tok-seq"})
    rid = r.json()["runId"]
    _wait_finished(client, rid)

    with client.stream("GET", f"/runs/{rid}/events",
                       headers={"X-Gimbal-Token": "tok-seq"}) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    ids = [int(line[3:]) for line in body.splitlines()
           if line.startswith("id: ")]
    assert ids, "SSE 流无 id 行"
    assert ids == sorted(ids) and ids[0] >= 1
    # 末事件 run.finished 也应带 seq id(S-5 终线事件化)
    assert "run.finished" in body


# ── S-6: server 保护 ─────────────────────────────────────────


class TestServerProtection:

    def test_post_runs_requires_token_when_configured(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "s3cret")
        r = client.post("/runs", json={"target": _scenario_dict("auth-sc")})
        assert r.status_code == 401
        r2 = client.post("/runs", json={"target": _scenario_dict("auth-sc")},
                         headers={"X-Gimbal-Token": "s3cret"})
        assert r2.status_code == 200

    def test_post_runs_loopback_only_without_token(self, monkeypatch):
        """无 token 时非回环来源 403(回环 fixture 的对照见其余测试)。"""
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        from gimbal.core.server import create_app
        import fastapi.testclient as ftc
        from gimbal.cli.context import CLIContext
        remote = ftc.TestClient(create_app(CLIContext()),
                                client=("10.0.0.5", 12345))
        r = remote.post("/runs", json={"target": _scenario_dict("remote-sc")})
        assert r.status_code == 403
        assert "loopback" in r.json()["detail"]

    def test_debug_rejects_multi_unit(self, client, monkeypatch):
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        from gimbal.schema import SuiteGraph

        def _unit(ref):
            return {"ref": ref, "scenario": _scenario_dict(ref)}

        graph = {
            "kind": "graph", "mode": "aggregate",
            "units": [_unit("a"), _unit("b")],
        }
        r = client.post("/runs", json={
            "target": graph, "options": {"debug": {"pause": "every_step"}},
        })
        assert r.status_code == 422
        assert "single-unit" in r.json()["detail"]

    def test_registry_reaped_after_ttl(self, client, monkeypatch):
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        monkeypatch.setattr("gimbal.core.server_debug._REAP_TTL_SEC", 0.05)
        r = client.post("/runs", json={"target": _scenario_dict("reap-sc")})
        rid = r.json()["runId"]
        # 直接等待 404(reap 本身就是被测行为;run 完成快于轮询间隔时
        # 首询可能已过 TTL,不能再先 _wait_finished——那条路径会读到 404 体)
        import time as _t
        deadline = _t.time() + 5
        code = None
        while _t.time() < deadline:
            code = client.get(f"/runs/{rid}").status_code
            if code == 404:
                break
            _t.sleep(0.05)
        assert code == 404


class TestCancelAndMultiplication:
    """C12（P3-02）：cancel 端点 + n_runs 乘法 + debug output 端点。"""

    def test_cancel_requires_token(self, client, monkeypatch):
        monkeypatch.delenv("GIMBAL_SERVER_TOKEN", raising=False)
        r = client.post("/runs/xxx/cancel")
        assert r.status_code == 403

    def test_cancel_unknown_run_404(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t1")
        r = client.post("/runs/xxx/cancel",
                        headers={"X-Gimbal-Token": "t1"})
        assert r.status_code == 404

    def test_cancel_accepted_for_running_and_rejected_after_finish(
        self, client, monkeypatch,
    ):
        """慢场景运行中 cancel 被受理；终态后再 cancel 拒绝。"""
        import threading
        from debugger.test_batch_e import ProgEcho
        gate = threading.Event()
        release = threading.Event()

        class _Gated(ProgEcho):
            protocol = "echo"

            def send(self, spec, view):
                gate.set()
                release.wait(timeout=10.0)
                return super().send(spec, view)

        import gimbal.protocols.registry as preg
        monkeypatch.setattr(
            preg, "build_default_protocol_registry",
            lambda **kw: _registry_with_gated(**kw))

        reg_holder = {}

        def _registry_with_gated(**kw):
            reg = _ORIG_BUILD(**kw)
            reg.register(_Gated())
            reg_holder["reg"] = reg
            return reg

        # 两步场景:取消落在 step1 完成后的步骤边界(单步场景在飞即终态,
        # 边界检查没有落点)
        two_step = _scenario_dict("srv-cancel")
        two_step["steps"].append({"kind": "step",
                                  "call": {"protocol": "echo", "message": "s2"},
                                  "strategy": []})
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t2")
        h = {"X-Gimbal-Token": "t2"}
        r = client.post("/runs", json={"target": two_step}, headers=h)
        assert r.status_code == 200, r.text
        rid = r.json()["runId"]
        assert gate.wait(timeout=10.0), "run 未进入发送"

        rc = client.post(f"/runs/{rid}/cancel", headers=h)
        assert rc.status_code == 200 and rc.json()["accepted"] is True
        release.set()
        st = _wait_finished(client, rid)
        # 协作取消:执行以 halted/canceled 口径收口(exit 非 0)
        assert st["summary"]["exitCode"] != 0

        rc2 = client.post(f"/runs/{rid}/cancel", headers=h)
        assert rc2.status_code == 200 and rc2.json()["accepted"] is False

    def _gated_registry(self, monkeypatch, gate, release):
        """首次发送在 gate 处放行信号、等待 release 的 echo 注册表。"""
        from debugger.test_batch_e import ProgEcho

        class _Gated(ProgEcho):
            protocol = "echo"

            def send(self, spec, view):
                gate.set()
                release.wait(timeout=10.0)
                return super().send(spec, view)

        import gimbal.protocols.registry as preg

        def _registry_with_gated(**kw):
            reg = _ORIG_BUILD(**kw)
            reg.register(_Gated())
            return reg
        monkeypatch.setattr(preg, "build_default_protocol_registry",
                            _registry_with_gated)

    @staticmethod
    def _graph_dict(*sids: str) -> dict:
        return {"kind": "graph", "mode": "aggregate",
                "units": [{"ref": sid, "scenario": _scenario_dict(sid)}
                          for sid in sids]}

    def test_cancel_without_body_is_step_scope(self, client, monkeypatch):
        """E1 兼容:不带 body = scope=step(C12 既有行为),响应回显 scope。"""
        import threading
        gate, release = threading.Event(), threading.Event()
        self._gated_registry(monkeypatch, gate, release)
        two_step = _scenario_dict("srv-scope-default")
        two_step["steps"].append({"kind": "step",
                                  "call": {"protocol": "echo", "message": "s2"},
                                  "strategy": []})
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t5")
        h = {"X-Gimbal-Token": "t5"}
        rid = client.post("/runs", json={"target": two_step}, headers=h).json()["runId"]
        assert gate.wait(timeout=10.0)
        rc = client.post(f"/runs/{rid}/cancel", headers=h)
        assert rc.json() == {"accepted": True, "runId": rid, "scope": "step"}
        release.set()
        st = _wait_finished(client, rid)
        assert st["summary"]["exitCode"] != 0      # 步骤边界截断 → halted

    def test_cancel_scope_unit_finishes_inflight_cancels_rest(
            self, client, monkeypatch):
        """E1/E3:scope=unit —— 在飞单元 a 跑完(passed),未启动的 b 记 cancelled。"""
        import threading
        gate, release = threading.Event(), threading.Event()
        self._gated_registry(monkeypatch, gate, release)
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t6")
        h = {"X-Gimbal-Token": "t6"}
        rid = client.post("/runs", json={"target": self._graph_dict("ga", "gb")},
                          headers=h).json()["runId"]
        assert gate.wait(timeout=10.0)
        rc = client.post(f"/runs/{rid}/cancel", json={"scope": "unit"}, headers=h)
        assert rc.json() == {"accepted": True, "runId": rid, "scope": "unit"}
        release.set()
        st = _wait_finished(client, rid)
        by_id = {d["scenario_id"]: d["status"] for d in st["details"]}
        assert by_id == {"ga": "passed", "gb": "cancelled"}

    def test_cancel_unit_then_step_upgrades(self, client, monkeypatch):
        """先 unit 后 step → 升级为 step(在飞场景在步骤边界停);反向忽略。"""
        import threading
        gate, release = threading.Event(), threading.Event()
        self._gated_registry(monkeypatch, gate, release)
        two_step = _scenario_dict("srv-upgrade")
        two_step["steps"].append({"kind": "step",
                                  "call": {"protocol": "echo", "message": "s2"},
                                  "strategy": []})
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t7")
        h = {"X-Gimbal-Token": "t7"}
        rid = client.post("/runs", json={"target": two_step}, headers=h).json()["runId"]
        assert gate.wait(timeout=10.0)
        r1 = client.post(f"/runs/{rid}/cancel", json={"scope": "unit"}, headers=h)
        assert r1.json()["scope"] == "unit"
        r2 = client.post(f"/runs/{rid}/cancel", json={"scope": "step"}, headers=h)
        assert r2.json()["scope"] == "step"
        r3 = client.post(f"/runs/{rid}/cancel", json={"scope": "unit"}, headers=h)
        assert r3.json()["scope"] == "step"          # 不降级
        release.set()
        st = _wait_finished(client, rid)
        assert st["summary"]["exitCode"] != 0

    def test_n_runs_multiplication_via_server(self, client, monkeypatch):
        """n_runs=3 → attempts=3、total 按单元计数（=1）。"""
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t3")
        h = {"X-Gimbal-Token": "t3"}
        r = client.post("/runs", json={
            "target": _scenario_dict("srv-nruns"), "options": {"n_runs": 3},
        }, headers=h)
        assert r.status_code == 200, r.text
        rid = r.json()["runId"]
        st = _wait_finished(client, rid)
        assert st["summary"]["exitCode"] == 0
        assert st["summary"]["passed"] == 1
        assert st["summary"]["attempts"] == 3

    def test_debug_with_multiplication_rejected(self, client, monkeypatch):
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t4")
        h = {"X-Gimbal-Token": "t4"}
        r = client.post("/runs", json={
            "target": _scenario_dict(), "options": {"n_runs": 3, "debug": {"pause": "every_step"}},
        }, headers=h)
        assert r.status_code == 422

    def test_debug_output_endpoint(self, client, monkeypatch):
        """every_step 暂停产出提示 → GET /debug/output 取回。"""
        from gimbal.core.debugger import QueueSession
        monkeypatch.setenv("GIMBAL_SERVER_TOKEN", "t5")
        h = {"X-Gimbal-Token": "t5"}
        r = client.post("/runs", json={
            "target": _scenario_dict(), "options": {"debug": {"pause": "every_step"}},
        }, headers=h)
        rid = r.json()["runId"]
        # 暂停提示出现在 output（轮询等待 debugger 装载）
        import time as _t
        deadline = _t.time() + 10
        got: list[str] = []
        while _t.time() < deadline:
            ro = client.get(f"/runs/{rid}/debug/output", headers=h)
            if ro.status_code == 200:
                got = ro.json().get("output") or []
                if any("暂停" in line for line in got):
                    break
            _t.sleep(0.1)
        assert any("暂停" in line for line in got), got
        # 放行收尾
        rd = client.post(f"/runs/{rid}/debug",
                         json={"command": {"kind": "continue"}}, headers=h)
        assert rd.status_code == 200
        _wait_finished(client, rid)


class TestHealthzCapability:
    def test_healthz_reports_version_and_cancel_scopes(self):
        """能力上报(单元级取消方案 §6「可」项):平台 ServerSession.start 建连
        轮询 healthz 并读 body,据 cancel_scopes 判定能否下发 scope=unit ——
        旧执行器 body 无这些键 = 空能力,平台按不可单元级取消处理。"""
        from gimbal.core.server import SERVER_CANCEL_SCOPES
        from gimbal.version import __version__
        app = create_app(CLIContext())
        c = fastapi_testclient.TestClient(app, client=("127.0.0.1", 50000))
        r = c.get("/healthz")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert body["version"] == __version__
        assert body["cancel_scopes"] == list(SERVER_CANCEL_SCOPES) == ["step", "unit"]
        # openapi 版本面同源(不再硬编码)
        assert c.get("/openapi.json").json()["info"]["version"] == __version__
