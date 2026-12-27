"""query_view_runner:组装/提取/投影/漂移空分形 + 缓存/单飞/凭证/熔断(spec §4/§5/§6)。"""
import asyncio
import json
import threading

import httpx
import pytest

from app.services import jsonpath as jp
from app.services import query_view_runner as r


@pytest.fixture(autouse=True)
def _reset():
    r.reset_state_for_tests()
    yield
    r.reset_state_for_tests()


IDX = [{
    "name": "v1", "endpoint_id": "t.a", "system": "t", "service": "svc",
    "method": "GET", "path": "/api/a", "params": {"page": 1},
    "items": "$.data.list[*]", "label": "nm",
    "columns": ["nm", "id"], "query_safe": False, "missing_required": [],
    "auth": "none", "timeout_seconds": 5.0,
}, {
    "name": "v2", "endpoint_id": "t.b", "system": "t", "service": "svc",
    "method": "POST", "path": "/api/b", "params": {"k": "x"},
    "items": "$.rows[*]", "label": "code",
    "columns": ["code"], "query_safe": True, "missing_required": [],
    "auth": "bearer", "timeout_seconds": 5.0,
}]


@pytest.fixture
def index(monkeypatch):
    async def fake():
        return IDX
    monkeypatch.setattr(r, "fetch_query_view_index", fake)


class _FakeSession:
    """Duck-typed 查询凭证。契约面:.token(裸值注入,§13.8)/
    apply_token/clear_token 管理态 / .url。执行者对齐 app/auth 真实
    会话 API 时保持同形(runner 只依赖这四个面)。"""

    def __init__(self):
        self.token = None
        self.url = "https://sut-login"

    def apply_token(self, tok: str, ttl: int) -> None:
        self.token = tok

    def clear_token(self) -> None:
        self.token = None


class TestJsonpathMirror:
    """Step 0 镜像拷贝冒烟:get/get_all 的 $.data.list[*] 与过滤形态。"""

    def test_get_all_wildcard(self):
        payload = {"data": {"list": [{"id": 1}, {"id": 2}]}}
        assert jp.get_all(payload, "$.data.list[*]") == [{"id": 1}, {"id": 2}]

    def test_get_wildcard_is_first_match(self):
        payload = {"data": {"list": [{"id": 1}, {"id": 2}]}}
        assert jp.get(payload, "$.data.list[*]") == {"id": 1}   # 首匹配
        assert jp.get(payload, "$.data.list[-1].id") == 2       # 倒序下标

    def test_filter_form(self):
        payload = {"data": {"list": [{"s": 200}, {"s": 404}]}}
        assert jp.get_all(payload, "$.data.list[?(@.s==200)]") == [{"s": 200}]


class TestExtract:
    def test_empty_list_is_legal(self):
        assert r.extract_rows({"data": {"list": []}}, "$.data.list[*]") == []

    def test_shape_drift_missing_parent(self):
        with pytest.raises(r.QueryViewError, match="漂移"):
            r.extract_rows({"data": {}}, "$.data.list[*]")

    def test_shape_drift_not_a_list(self):
        with pytest.raises(r.QueryViewError):
            r.extract_rows({"data": {"list": {"a": 1}}}, "$.data.list[*]")


class TestProject:
    def test_keeps_only_present_columns(self):
        rows = [{"nm": "a", "id": 1, "junk": "x"}, {"nm": "b"}]
        assert r.project_rows(rows, ["nm", "id"]) == [
            {"nm": "a", "id": 1}, {"nm": "b"}]      # 缺列 = 键缺席


class TestFetchRows:
    async def test_get_querystring_and_projection(self, index, monkeypatch):
        seen = {}
        def fake_request(method, url, **kw):
            seen.update(kw, method=method, url=url)
            return httpx.Response(200, json={"data": {"list": [
                {"nm": "a", "id": 1, "junk": 0}, {"nm": "b", "id": 2}]}})
        monkeypatch.setattr(httpx, "request", fake_request)
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert seen["method"] == "GET" and seen["params"] == {"page": 1}
        assert res.rows == [{"nm": "a", "id": 1}, {"nm": "b", "id": 2}]
        assert not res.cached and not res.stale and not res.truncated

    async def test_post_body_and_bare_token(self, index, monkeypatch):
        seen = {}
        class _S:  # 假 AuthSession(契约面:.token 裸值)
            token = "tok"
        def fake_request(method, url, **kw):
            seen.update(kw, method=method, url=url)
            return httpx.Response(200, json={"rows": [{"code": "c1"}]})
        monkeypatch.setattr(httpx, "request", fake_request)
        res = await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias="qa",
                                 load_credential=lambda o, a: _S())
        assert seen["method"] == "POST" and seen["json"] == {"k": "x"}
        # 裸 token 注入,与认证部分的控制一致(执行侧 ${auth.<tag>.token}
        # 模板同源,§13.8 实证);token_type 不参与拼头
        assert seen["headers"]["Authorization"] == "tok"
        assert res.rows == [{"code": "c1"}]

    async def test_async_load_credential_awaited(self, index, monkeypatch):
        """路由 _loader 是 async 闭包(异步 DB 会话)—— 凭证闸须 await
        coroutine-function 装载器(与 httpx.request seam 同款双形态);
        同步装载器路径由其余各例锁定。"""
        def fake_auth(session, why):
            session.apply_token("tok-1", 3600)
        monkeypatch.setattr(r, "_AUTHENTICATE", fake_auth)
        monkeypatch.setattr(httpx, "request", lambda m, u, **kw: httpx.Response(
            200, json={"rows": [{"code": "c1"}]}))

        async def load(o, a):
            assert (o, a) == (1, "qa")
            return _FakeSession()

        res = await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias="qa", load_credential=load)
        assert res.rows == [{"code": "c1"}]

    async def test_unknown_view_404(self, index):
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("nope", refresh=False, service_url="http://s",
                               owner_id=1, query_alias=None, load_credential=None)
        assert e.value.status == 404

    async def test_deep_defense_422(self, monkeypatch):
        bad = [dict(IDX[1], query_safe=False)]
        async def fake(): return bad
        monkeypatch.setattr(r, "fetch_query_view_index", fake)
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("v2", refresh=False, service_url="http://s",
                               owner_id=1, query_alias=None, load_credential=None)
        assert e.value.status == 422 and e.value.code == "query_not_safe"

    async def test_max_rows_truncate(self, index, monkeypatch):
        monkeypatch.setattr(httpx, "request", lambda m, u, **kw: httpx.Response(
            200, json={"data": {"list": [{"nm": i, "id": i} for i in range(250)]}}))
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert len(res.rows) == 200 and res.truncated
        # §5.1 截断标记随行集入缓存:TTL 内二开(命中)仍透出 truncated
        cached = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                    owner_id=1, query_alias=None, load_credential=None)
        assert cached.cached and cached.truncated and len(cached.rows) == 200

    async def test_l1_cache_and_refresh_bypass(self, index, monkeypatch):
        calls = {"n": 0}
        def fake_request(method, url, **kw):
            calls["n"] += 1
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", fake_request)
        a = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        b = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        assert calls["n"] == 1 and b.cached and b.rows == a.rows
        c = await r.fetch_rows("v1", refresh=True, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        assert calls["n"] == 2 and not c.cached

    async def test_error_never_cached(self, index, monkeypatch):
        state = {"fail": True}
        def fake_request(method, url, **kw):
            if state["fail"]:
                raise httpx.ConnectError("down")
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", fake_request)
        with pytest.raises(r.QueryViewError):
            await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        state["fail"] = False
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert res.rows == [{"nm": "x", "id": 1}]     # 失败没被缓存,重取成功

    async def test_non_json_200_shape_drift_and_not_cached(self, index, monkeypatch):
        state = {"bad": True}
        def fake_request(method, url, **kw):
            if state["bad"]:
                return httpx.Response(200, text="<html>gateway</html>")
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", fake_request)
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        assert e.value.code == "shape_drift"    # 2xx 非 JSON 体 ≠ 未处理异常
        state["bad"] = False
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert res.rows == [{"nm": "x", "id": 1}]   # 错误没被缓存,好响应即恢复

    async def test_stale_while_error(self, index, monkeypatch):
        def ok(m, u, **kw):
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", ok)
        first = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                   owner_id=1, query_alias=None, load_credential=None)
        # 修订 11:L1 键 = (view, 凭证);v1 auth=none → 凭证分量 None
        r._cache._data[("v1", None, None)].fetched_mono -= 400.0   # 人工老化过 TTL(仍在 stale 窗)
        async def boom(m, u, **kw):
            raise httpx.ConnectError("down")
        monkeypatch.setattr(httpx, "request", boom)
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert res.stale and res.rows == first.rows
        assert res.fetched_at == first.fetched_at      # fetched_at 照实显示

    async def test_single_flight(self, index, monkeypatch):
        calls = {"n": 0}
        # to_thread 包装的是同步 httpx.request —— 单飞测试用同步慢函数即可
        def slow_sync(method, url, **kw):
            import time as _t; _t.sleep(0.05); calls["n"] += 1
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", slow_sync)
        rs = await asyncio.gather(*[
            r.fetch_rows("v1", refresh=False, service_url="http://sut",
                         owner_id=1, query_alias=None, load_credential=None)
            for _ in range(4)])
        assert calls["n"] == 1                           # 同视图并发单飞
        assert all(x.rows == rs[0].rows for x in rs)

    async def test_circuit_breaker(self, index, monkeypatch):
        def boom(m, u, **kw):
            raise httpx.ConnectError("down")
        monkeypatch.setattr(httpx, "request", boom)
        for _ in range(3):
            with pytest.raises(r.QueryViewError):
                await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                   owner_id=1, query_alias=None, load_credential=None)
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("v1", refresh=True, service_url="http://sut",
                               owner_id=1, query_alias=None, load_credential=None)
        assert e.value.code == "circuit_open"            # 熔断窗内 refresh 也拒

    async def test_sut_401_degrade_no_relogin(self, index, monkeypatch):
        logins = {"n": 0}
        def fake_auth(session, why):
            logins["n"] += 1
            session.apply_token("tok-1", 3600)
        def fake_request(method, url, **kw):
            if kw.get("headers", {}).get("Authorization") == "tok-1":
                return httpx.Response(401, json={"msg": "expired"})
            raise AssertionError("未经凭证直接请求 auth=bearer 视图")
        monkeypatch.setattr(httpx, "request", fake_request)
        monkeypatch.setattr(r, "_AUTHENTICATE", fake_auth)
        sess = _FakeSession()
        load = lambda o, a: sess
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias="qa", load_credential=load)
        assert e.value.code == "sut_auth_expired"
        with pytest.raises(r.QueryViewError) as e2:
            await r.fetch_rows("v2", refresh=True, service_url="http://sut",
                               owner_id=1, query_alias="qa", load_credential=load)
        assert e2.value.code == "sut_auth_expired"   # 拉黑后直接降级,不打 SUT
        assert logins["n"] == 1      # 冷启一次;401 后绝不自动重登录(§6.2)

    @pytest.mark.parametrize("bc", [401, 407])
    async def test_business_auth_codes_degrade_blacklists(
            self, index, monkeypatch, bc):
        """§13.8 首连测实证:fin SUT 凭证失效在业务码层应答(HTTP 200 +
        code=401/407 + 空 data;407 msg="登录已过期")—— HTTP 401 检测
        不可见;死/坏凭证必须降级拉黑,不得静默当"合法空行集"缓存/供数。"""
        sess = _FakeSession()
        sess.apply_token("tok-1", 3600)
        calls = {"n": 0}

        def fake_request(method, url, **kw):
            calls["n"] += 1
            return httpx.Response(200, json={"code": bc, "msg": "未登录",
                                             "rows": []})
        monkeypatch.setattr(httpx, "request", fake_request)
        with pytest.raises(r.QueryViewError) as e:
            await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias="qa",
                               load_credential=lambda o, a: sess)
        assert e.value.code == "sut_auth_expired"
        assert sess.token is None                    # 清 token(拉黑硬动作)
        with pytest.raises(r.QueryViewError) as e2:  # 拉黑后不再打 SUT
            await r.fetch_rows("v2", refresh=True, service_url="http://sut",
                               owner_id=1, query_alias="qa",
                               load_credential=lambda o, a: sess)
        assert e2.value.code == "sut_auth_expired" and calls["n"] == 1

    async def test_business_code_non_200_is_sut_error(self, index, monkeypatch):
        """其余非成功业务码 → sut_error 诚实透出;错误不写缓存(重查仍打 SUT)。"""
        calls = {"n": 0}

        def fake_request(method, url, **kw):
            calls["n"] += 1
            return httpx.Response(200, json={"code": 500, "msg": "服务异常",
                                             "data": {"list": []}})
        monkeypatch.setattr(httpx, "request", fake_request)
        for _ in range(2):
            with pytest.raises(r.QueryViewError) as e:
                await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                   owner_id=1, query_alias=None, load_credential=None)
            assert e.value.code == "sut_error" and "500" in e.value.message
        assert calls["n"] == 2                       # 失败没被缓存

    async def test_business_code_envelope_success_passes(self, index, monkeypatch):
        """携 code=200 成功信封的正常响应不受影响(fin SUT 全域此形状)。"""
        monkeypatch.setattr(httpx, "request", lambda m, u, **kw: httpx.Response(
            200, json={"code": 200, "msg": "成功",
                       "data": {"list": [{"nm": "a", "id": 1}]}}))
        res = await r.fetch_rows("v1", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias=None, load_credential=None)
        assert res.rows == [{"nm": "a", "id": 1}]

    async def test_drop_credential_revives_blacklist(self, index, monkeypatch):
        """§7.5 复活钩子:认证页重存凭证(patch/delete 触发)→ 清拉黑与缓存
        会话 → 下次查询重装凭证冷启登录,降级态有真实恢复路径。"""
        sess = _FakeSession()
        sess.apply_token("tok-1", 3600)
        seq = [{"code": 401, "msg": "x", "rows": []},
               {"code": 200, "rows": [{"code": "c1"}]}]
        monkeypatch.setattr(httpx, "request",
                            lambda m, u, **kw: httpx.Response(200, json=seq.pop(0)))
        with pytest.raises(r.QueryViewError):
            await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                               owner_id=1, query_alias="qa",
                               load_credential=lambda o, a: sess)
        sess.apply_token("tok-2", 3600)              # 重存后冷启登录得新 token
        r.drop_credential(1, "qa")
        res = await r.fetch_rows("v2", refresh=False, service_url="http://sut",
                                 owner_id=1, query_alias="qa",
                                 load_credential=lambda o, a: sess)
        assert res.rows == [{"code": "c1"}]


class TestCredentialKeyedCache:
    """修订 11(2026-09-10 同域多用户):L1/单飞键 = (view, 查询凭证)——
    同视图异凭证各自缓存/单飞,权限视角不在缓存层串台(A 先查、B 不吃 A 的
    行集);auth=none 视图可见性与凭证无关,跨别名共享;drop_credential
    逐凭证清 L1(他凭证不误伤)。"""

    def _tok_factory(self, monkeypatch):
        """fake SUT:按 Authorization 头回带 token 印记的行集(权限视角显形)。"""
        def fake_request(method, url, **kw):
            tok = kw["headers"]["Authorization"]
            return httpx.Response(200, json={"rows": [{"code": f"r-{tok}"}]})
        monkeypatch.setattr(httpx, "request", fake_request)

    def _sess(self, tok: str) -> _FakeSession:
        s = _FakeSession()
        s.apply_token(tok, 3600)
        return s

    async def test_l1_keyed_by_credential(self, index, monkeypatch):
        self._tok_factory(monkeypatch)
        s1, s2 = self._sess("tokA"), self._sess("tokB")
        a1 = await r.fetch_rows("v2", refresh=False, service_url="http://s",
                                owner_id=1, query_alias="qa1",
                                load_credential=lambda o, a: s1)
        a2 = await r.fetch_rows("v2", refresh=False, service_url="http://s",
                                owner_id=1, query_alias="qa2",
                                load_credential=lambda o, a: s2)
        assert a1.rows == [{"code": "r-tokA"}] and not a1.cached
        assert a2.rows == [{"code": "r-tokB"}] and not a2.cached  # 不吃 A 的缓存
        again = await r.fetch_rows("v2", refresh=False, service_url="http://s",
                                   owner_id=1, query_alias="qa1",
                                   load_credential=lambda o, a: s1)
        assert again.cached and again.rows == a1.rows             # 各自命中

    async def test_auth_none_view_shared_across_aliases(self, index, monkeypatch):
        calls = {"n": 0}

        def fake_request(method, url, **kw):
            calls["n"] += 1
            return httpx.Response(200, json={"data": {"list": [{"nm": "x", "id": 1}]}})
        monkeypatch.setattr(httpx, "request", fake_request)
        for alias in ("qa1", "qa2"):
            res = await r.fetch_rows("v1", refresh=False, service_url="http://s",
                                     owner_id=1, query_alias=alias,
                                     load_credential=None)
            assert res.rows == [{"nm": "x", "id": 1}]
        assert calls["n"] == 1    # auth=none:可见性与凭证无关,缓存全局共享

    async def test_drop_credential_evicts_only_that_credential_l1(
            self, index, monkeypatch):
        self._tok_factory(monkeypatch)
        s1, s2 = self._sess("tokA"), self._sess("tokB")
        await r.fetch_rows("v2", refresh=False, service_url="http://s",
                           owner_id=1, query_alias="qa1",
                           load_credential=lambda o, a: s1)
        await r.fetch_rows("v2", refresh=False, service_url="http://s",
                           owner_id=1, query_alias="qa2",
                           load_credential=lambda o, a: s2)
        r.drop_credential(1, "qa1")   # 重存 qa1 → 其 L1 作废(可能是不同 SUT 账号)
        res1 = await r.fetch_rows("v2", refresh=False, service_url="http://s",
                                  owner_id=1, query_alias="qa1",
                                  load_credential=lambda o, a: s1)
        assert not res1.cached        # qa1 行集已清
        res2 = await r.fetch_rows("v2", refresh=False, service_url="http://s",
                                  owner_id=1, query_alias="qa2",
                                  load_credential=lambda o, a: s2)
        assert res2.cached            # qa2 不误伤

    async def test_single_flight_keyed_by_credential(self, index, monkeypatch):
        seen = []

        def slow_sync(method, url, **kw):
            import time as _t
            _t.sleep(0.05)
            seen.append(kw["headers"]["Authorization"])
            return httpx.Response(200, json={"rows": [{"code": "c"}]})
        monkeypatch.setattr(httpx, "request", slow_sync)
        s1, s2 = self._sess("tokA"), self._sess("tokB")
        rs = await asyncio.gather(*[
            r.fetch_rows("v2", refresh=False, service_url="http://s",
                         owner_id=1, query_alias=al, load_credential=lambda o, a, _s=s: _s)
            for al, s in (("qa1", s1), ("qa1", s1), ("qa2", s2))])
        assert sorted(seen) == ["tokA", "tokB"]   # 同凭证合一发,异凭证各一发
        assert all(x.rows == [{"code": "c"}] for x in rs)


# ── §13.3 点击期参数面 ────────────────────────────────────────────

_POLICY_VIEW = {
    "name": "customer_policy", "endpoint_id": "fin.customer.policy",
    "method": "POST", "path": "/api/Customer/Policy/getCustomerPolicy",
    "params": {"status": "2"}, "query_params": ["customer_id"],
    "items": "$.data[*]", "label": "policy_name",
    "columns": ["policy_name", "policy_id"], "query_safe": True,
    "missing_required": ["customer_id"], "auth": "none", "timeout_seconds": 5.0,
}


def _patch_view(monkeypatch, view):
    async def fake_index():
        return [view]
    monkeypatch.setattr(r, "fetch_query_view_index", fake_index)


@pytest.mark.asyncio
async def test_click_params_overlay_static_and_exemption(monkeypatch):
    """点击期 ▸ 索引静态 params(已含 view.params▸default▸example);缺键被点击期豁免。"""
    _patch_view(monkeypatch, dict(_POLICY_VIEW))
    sent = {}

    def fake_request(method, url, **kw):
        sent.update(kw)
        return httpx.Response(200, json={"data": [{"policy_name": "P1", "policy_id": "32"}]})

    monkeypatch.setattr(r.httpx, "request", fake_request)
    res = await r.fetch_rows(
        "customer_policy", refresh=True, service_url="http://sut",
        owner_id=1, query_alias=None, load_credential=None,
        click_params={"customer_id": "1"})
    assert sent["json"] == {"status": "2", "customer_id": "1"}   # 合并链:点击期最高
    assert res.rows == [{"policy_name": "P1", "policy_id": "32"}]
    assert res.cached is False


@pytest.mark.asyncio
async def test_click_param_absent_still_422(monkeypatch):
    """query_param 未供给 → missing_required 不豁免 → 422。"""
    _patch_view(monkeypatch, dict(_POLICY_VIEW))
    with pytest.raises(r.QueryViewError) as ei:
        await r.fetch_rows(
            "customer_policy", refresh=True, service_url="http://sut",
            owner_id=1, query_alias=None, load_credential=None)
    assert ei.value.status == 422


@pytest.mark.asyncio
async def test_param_face_view_never_enters_l1(monkeypatch):
    """带参数面视图不进 L1:同参数重查再发上游(无缓存命中)。"""
    _patch_view(monkeypatch, dict(_POLICY_VIEW))
    calls = []

    def fake_request(method, url, **kw):
        calls.append(kw.get("json"))
        return httpx.Response(200, json={"data": [{"policy_name": "P", "policy_id": "1"}]})

    monkeypatch.setattr(r.httpx, "request", fake_request)
    for _ in range(2):
        res = await r.fetch_rows(
            "customer_policy", refresh=False, service_url="http://sut",
            owner_id=1, query_alias=None, load_credential=None,
            click_params={"customer_id": "1"})
        assert res.cached is False
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_param_face_single_flight_keyed_by_params(monkeypatch):
    """单飞键 = (view, 点击期 params):并发同参 1 发,异参各 1 发 → 共 2 发。"""
    _patch_view(monkeypatch, dict(_POLICY_VIEW))
    calls = []

    async def slow_request(method, url, **kw):
        calls.append(kw.get("json"))
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"data": [{"policy_name": "P", "policy_id": "1"}]})

    monkeypatch.setattr(r.httpx, "request", slow_request)
    await asyncio.gather(
        r.fetch_rows("customer_policy", refresh=False,
                     service_url="http://sut", owner_id=1,
                     query_alias=None, load_credential=None,
                     click_params={"customer_id": "1"}),
        r.fetch_rows("customer_policy", refresh=False,
                     service_url="http://sut", owner_id=1,
                     query_alias=None, load_credential=None,
                     click_params={"customer_id": "1"}),
        r.fetch_rows("customer_policy", refresh=False,
                     service_url="http://sut", owner_id=1,
                     query_alias=None, load_credential=None,
                     click_params={"customer_id": "2"}),
    )
    assert len(calls) == 2


def test_project_rows_dotted_columns():
    """§13.4 点路径列:逐段下钻;缺列(含中途非 dict)= 键缺席。"""
    rows = [{"handover_form": {"client_expand_id": "E1"},
             "customer_service": {"user_name": "庞燕"},
             "finance": [{"chinese_header": "X"}]}]
    out = r.project_rows(
        rows, ["customer_service.user_name", "handover_form.client_expand_id",
               "finance.chinese_header", "absent.col"])
    # finance 是数组 → finance.chinese_header 不可导航 = 缺席(不脏写 '--')
    assert out == [{"customer_service.user_name": "庞燕",
                    "handover_form.client_expand_id": "E1"}]


def test_extract_rows_single_object_wraps_one_row():
    """§13.4 单对象型:$.data 命中对象 → 包一行(extract_rows 既有分支的显式钉)。"""
    assert r.extract_rows({"data": {"a": 1}}, "$.data") == [{"a": 1}]


_NO_FACE_VIEW = {
    "name": "cost_list", "endpoint_id": "fin.cost.list",
    "method": "POST", "path": "/api/cost/list",
    "params": {"page": 1}, "query_params": [],
    "items": "$.data[*]", "label": "cost_name",
    "columns": ["cost_name"], "query_safe": True,
    "missing_required": [], "auth": "none", "timeout_seconds": 5.0,
}


@pytest.mark.asyncio
async def test_carried_params_on_non_param_face_view_bypass_l1(monkeypatch):
    """§13.7 手工携参调用非参数面视图:合并发送,但按携参口径旁路 L1 —
    携参结果不得回填裸名键,否则无参调用吃到污染行集(TTL 300s)。"""
    _patch_view(monkeypatch, dict(_NO_FACE_VIEW))
    calls = []

    def fake_request(method, url, **kw):
        calls.append(kw.get("json"))
        return httpx.Response(200, json={"data": [{"cost_name": "c"}]})

    monkeypatch.setattr(r.httpx, "request", fake_request)
    res = await r.fetch_rows(
        "cost_list", refresh=False, service_url="http://sut",
        owner_id=1, query_alias=None, load_credential=None,
        click_params={"x": "1"})
    assert calls[0] == {"page": 1, "x": "1"}    # 合并链仍生效(携参语义照发)
    assert res.cached is False
    res2 = await r.fetch_rows(
        "cost_list", refresh=False, service_url="http://sut",
        owner_id=1, query_alias=None, load_credential=None)
    assert len(calls) == 2                       # 无参调用未吃到携参结果 = L1 未被污染
    assert res2.cached is False


class TestCredentialEventDuringFlight:
    """凭证事件纪元(2026-12-26 评审 P1-03):换绑 / 重存 / 删除发生在一次查询
    **在途期间** —— 按旧口径取到的登录态、行集、stale 回退、401 结论都不得
    写回缓存。失效钩子只清「已经缓存的」,此前拦不住「正在装载、装载完才写回」
    的那一路:旧账户的登录态会在换绑之后重新进缓存,下一次查询照旧用它。"""

    KEY = (1, "qa", None)

    @pytest.fixture(autouse=True)
    def _no_real_login(self, monkeypatch):
        """假会话都带 token;真走到登录说明用例布景错了 —— 立刻判失败,
        不出网(第一版用例没带 token,卡在真实登录上)。"""
        def boom(session, why):
            pytest.fail("不应走到登录:假会话应当带 token")
        monkeypatch.setattr(r, "_AUTHENTICATE", boom)

    @staticmethod
    def _tok(token="tok"):
        s = _FakeSession()
        s.token = token
        return s

    async def _run(self, monkeypatch, *, load, request, refresh=False,
                   params=None):
        monkeypatch.setattr(httpx, "request", request)
        return await asyncio.wait_for(r.fetch_rows(
            "v2", refresh=refresh, service_url="http://sut", owner_id=1,
            query_alias="qa", load_credential=load,
            click_params=params), timeout=5)

    async def _reach(self, task, started):
        """让任务跑到在途点(装载器 / 请求被调到);到不了就报错,不死等。"""
        for _ in range(1000):
            if started:
                return
            await asyncio.sleep(0)
        pytest.fail("请求没有到达在途点: "
                    + (repr(task.exception()) if task.done() else "仍在跑"))

    async def test_rebind_during_credential_load_does_not_repopulate_session(
            self, index, monkeypatch):
        """装载器在途时换绑:旧账户的会话不写回缓存、也不拿去登录(单会话
        SUT 会把新账户踢掉)—— 这一次查询作废,重新发起即按新口径取。"""
        started, gate = [], asyncio.Event()

        async def load(o, a):
            started.append((o, a))
            await gate.wait()
            return self._tok("tok-old")
        task = asyncio.create_task(self._run(
            monkeypatch, load=load,
            request=lambda m, u, **kw: httpx.Response(
                200, json={"rows": [{"code": "c1"}]})))
        await self._reach(task, started)
        r.drop_credential_alias("qa")          # 批量换绑提交:失效钩子
        gate.set()
        with pytest.raises(r.QueryViewError) as ei:
            await asyncio.wait_for(task, timeout=5)
        assert ei.value.code == "query_credential_changed"
        assert self.KEY not in r._cred_sessions, "旧账户的登录态不得写回缓存"
        assert self.KEY not in r._cred_dead

    async def test_rebind_during_request_does_not_cache_rows(
            self, index, monkeypatch):
        """SUT 请求在途时换绑:回来的行集是旧账户的,不进 L1;下一次查询
        重新取(不是 cached)。"""
        started, gate = [], asyncio.Event()
        calls = []

        async def request(m, u, **kw):
            calls.append(u)
            if len(calls) == 1:
                started.append(1)
                await gate.wait()
            return httpx.Response(200, json={"rows": [{"code": "c1"}]})
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: self._tok(), request=request))
        await self._reach(task, started)
        r.drop_credential_alias("qa")
        gate.set()
        assert (await asyncio.wait_for(task, timeout=5)).rows == [{"code": "c1"}]
        again = await self._run(monkeypatch, load=lambda o, a: self._tok(),
                                request=request)
        assert again.cached is False, "旧账户的行集不得回填 L1"
        assert len(calls) == 2, "下一次查询要重新取"

    async def test_stale_rows_of_old_account_not_served_after_rebind(
            self, index, monkeypatch):
        """先按旧账户查成功(进 L1);带 refresh 重查的请求在途时换绑、随后
        失败 —— 不得把旧账户的 stale 行集当结果交出去。"""
        def ok(m, u, **kw):
            return httpx.Response(200, json={"rows": [{"code": "old"}]})
        first = await self._run(monkeypatch, load=lambda o, a: self._tok(),
                                request=ok)
        assert first.rows == [{"code": "old"}]

        started, gate = [], asyncio.Event()

        async def failing(m, u, **kw):
            started.append(1)
            await gate.wait()
            return httpx.Response(500, text="boom")
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: self._tok(), request=failing,
            refresh=True))
        await self._reach(task, started)
        r.drop_credential_alias("qa")
        gate.set()
        with pytest.raises(r.QueryViewError):
            await asyncio.wait_for(task, timeout=5)

    async def test_401_of_old_account_does_not_blacklist_after_rebind(
            self, index, monkeypatch):
        """旧账户的请求在途时换了账户,旧请求回来是 401 —— 不替新口径拉黑
        (否则新账户的查询一上来就被判「已失效」);新账户照常可用。"""
        started, gate = [], asyncio.Event()

        async def request(m, u, **kw):
            started.append(1)
            await gate.wait()
            return httpx.Response(401, text="expired")
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: self._tok(), request=request))
        await self._reach(task, started)
        r.drop_credential_alias("qa")
        gate.set()
        with pytest.raises(r.QueryViewError):
            await asyncio.wait_for(task, timeout=5)
        assert self.KEY not in r._cred_dead, "旧口径的 401 不得拉黑新口径"

    async def test_rebind_landing_between_flight_release_and_waiter_resume(
            self, index, monkeypatch):
        """在飞共享的读取侧也核版本(P1-01 的另一半):同参的新请求排在旧航班
        后面等锁;旧航班完成、登记进在飞表并放锁 —— 换绑恰好落在这之后、新
        请求恢复之前。这时在飞表里躺着一条版本已旧的结果:不得复用,也不按
        旧 token 再打;按「凭证已变」作废。"""
        started, gate, calls = [], asyncio.Event(), []

        async def request(m, u, **kw):
            tok = (kw.get("headers") or {}).get("Authorization")
            calls.append(tok)
            if tok == "tok-old":
                started.append(1)
                await gate.wait()
            return httpx.Response(200, json={"rows": [{"code": tok}]})
        monkeypatch.setattr(httpx, "request", request)
        params = {"x": "1"}
        lock_key = (f"v2::{(1, 'qa', None)!r}::"
                    + json.dumps(params, sort_keys=True, ensure_ascii=False))

        class GapLock(asyncio.Lock):
            """放锁之后立刻跑别的任务 —— 模拟「换绑恰好落在这个缝里」"""

            def release(self):
                super().release()
                r.drop_credential_alias("qa")

        r._view_locks[lock_key] = GapLock()
        try:
            async def run():
                return await asyncio.wait_for(r.fetch_rows(
                    "v2", refresh=False, service_url="http://sut", owner_id=1,
                    query_alias="qa",
                    load_credential=lambda o, a: self._tok("tok-old"),
                    click_params=params), timeout=5)

            old = asyncio.create_task(run())
            await self._reach(old, started)
            new = asyncio.create_task(run())
            for _ in range(100):
                await asyncio.sleep(0)             # 让它排到锁上
            gate.set()
            first = await asyncio.wait_for(old, timeout=5)
            assert first.rows == [{"code": "tok-old"}]
            assert lock_key in r._param_flights, \
                "旧航班完成时版本还没变:照常登记"
            with pytest.raises(r.QueryViewError) as ei:
                await asyncio.wait_for(new, timeout=5)
            assert ei.value.code == "query_credential_changed"
            assert calls == ["tok-old"], "不得拿旧版本的在飞结果,也不按旧 token 再打"
        finally:
            r._view_locks.pop(lock_key, None)

    async def test_param_flight_of_old_account_not_shared_after_rebind(
            self, index, monkeypatch):
        """参数面在飞共享(§13.3)带凭证版本(第二轮评审 P1-01):旧账户的同参
        航班在换绑之后才完成 —— 结果不得登记进在飞表,新账户的同参查询也
        不得复用它(此前直接拿到旧账户的数据,下游只打了一次)。"""
        started, gate, calls = [], asyncio.Event(), []

        async def request(m, u, **kw):
            tok = (kw.get("headers") or {}).get("Authorization")
            calls.append(tok)
            if tok == "tok-old":
                started.append(1)
                await gate.wait()
            return httpx.Response(200, json={"rows": [
                {"code": "old" if tok == "tok-old" else "new"}]})
        monkeypatch.setattr(httpx, "request", request)

        async def run(tok):
            return await asyncio.wait_for(r.fetch_rows(
                "v2", refresh=False, service_url="http://sut", owner_id=1,
                query_alias="qa", load_credential=lambda o, a: self._tok(tok),
                click_params={"x": "1"}), timeout=5)

        old = asyncio.create_task(run("tok-old"))
        await self._reach(old, started)
        r.drop_credential_alias("qa")              # 换绑提交:失效钩子
        new = asyncio.create_task(run("tok-new"))  # 同参查询:等旧航班放锁
        for _ in range(100):
            await asyncio.sleep(0)                 # 让它排到锁上
        gate.set()
        new_rows = await asyncio.wait_for(new, timeout=5)
        assert new_rows.rows == [{"code": "new"}], \
            "新账户不得复用旧账户的在飞结果"
        old_rows = await asyncio.wait_for(old, timeout=5)
        assert old_rows.rows == [{"code": "old"}]
        assert calls == ["tok-old", "tok-new"], "新账户自己再打一次 SUT"

    async def test_rebind_during_login_aborts_before_downstream(
            self, index, monkeypatch):
        """登录在途时换绑(第二轮评审 P1-02):登录是异步等待,等它结束手里
        是旧账户的 token —— 这时下游业务查询还没发出,来得及拦:返回
        query_credential_changed,不打 SUT,登录态也不留。"""
        login_started, release, calls = [], threading.Event(), []

        def auth(session, why):
            login_started.append(1)
            release.wait(5)
            session.apply_token("tok-old", 3600)
        monkeypatch.setattr(r, "_AUTHENTICATE", auth)

        async def request(m, u, **kw):
            calls.append(u)
            return httpx.Response(200, json={"rows": [{"code": "c"}]})
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: _FakeSession(), request=request))
        for _ in range(500):                   # 登录跑在线程里:等它真的开始
            if login_started:
                break
            await asyncio.sleep(0.01)
        assert login_started, "登录没有开始"
        r.drop_credential_alias("qa")          # 换绑提交:失效钩子
        release.set()
        with pytest.raises(r.QueryViewError) as ei:
            await asyncio.wait_for(task, timeout=5)
        assert ei.value.code == "query_credential_changed"
        assert calls == [], "凭证已变:下游查询不得再按旧 token 发出"
        assert self.KEY not in r._cred_sessions, "旧账户的登录态不得留下"

    async def test_unrelated_credential_event_keeps_401_blacklist(
            self, index, monkeypatch):
        """凭证版本分作用域(第二轮评审第五节):别的条目换绑,不得让这个
        账户的在途 401 结论作废 —— 死 token 照常清、照常拉黑(第一轮的全局
        纪元会压掉它:失效 token 留在缓存里,黑名单也没建)。"""
        started, gate = [], asyncio.Event()

        async def request(m, u, **kw):
            started.append(1)
            await gate.wait()
            return httpx.Response(401, text="expired")
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: self._tok("tok-a"),
            request=request))
        await self._reach(task, started)
        r.drop_credential_alias("other")       # 无关条目的换绑
        gate.set()
        with pytest.raises(r.QueryViewError) as ei:
            await asyncio.wait_for(task, timeout=5)
        assert ei.value.code == "sut_auth_expired"
        assert self.KEY in r._cred_dead, "本账户的 401 照常拉黑"
        assert r._cred_sessions[self.KEY].token is None, "死 token 照常清"

    async def test_unrelated_credential_event_keeps_rows_cacheable(
            self, index, monkeypatch):
        """同上:无关的凭证事件之后,本账户取到的行集照常进 L1(不白取一次)。"""
        started, gate = [], asyncio.Event()

        async def request(m, u, **kw):
            if not started:
                started.append(1)
                await gate.wait()
            return httpx.Response(200, json={"rows": [{"code": "c"}]})
        task = asyncio.create_task(self._run(
            monkeypatch, load=lambda o, a: self._tok(), request=request))
        await self._reach(task, started)
        r.drop_credential_alias("other")
        gate.set()
        first = await asyncio.wait_for(task, timeout=5)
        assert first.rows == [{"code": "c"}] and not first.cached
        again = await self._run(monkeypatch, load=lambda o, a: self._tok(),
                                request=request)
        assert again.cached is True

    def test_version_scopes(self):
        """四个钩子各推各的作用域:条目名 / (请求人, 条目) 的全部池变体 / 池 / 单个凭证键。"""
        ka, kb = (1, "qa", None), (1, "qb", None)
        kc, kd, ke = (2, "qa", None), (1, "qa", 5), (1, "qb", 5)
        keys = (ka, kb, kc, kd, ke)
        base = {k: r._cred_version(k) for k in keys}

        def moved() -> set:
            return {k for k in keys if r._cred_version(k) != base[k]}

        r.drop_credential(1, "qa")       # 个人凭证重存 / 删除:(人, 条目) 全部池
        assert moved() == {ka, kd}
        base.update({k: r._cred_version(k) for k in keys})
        r.drop_project_pool(5)          # 项目池写面:整池
        assert moved() == {kd, ke}
        base.update({k: r._cred_version(k) for k in keys})
        r.drop_credential_alias("qa")   # 条目改指:全局,不分请求人与池
        assert moved() == {ka, kc, kd}
        base.update({k: r._cred_version(k) for k in keys})
        r.drop_credential_key(1, "qa", None)   # 设默认账户:只动这一个凭证键
        assert moved() == {ka}

    async def test_waiter_queued_before_rebind_is_voided_not_run_on_new_account(
            self, index, monkeypatch):
        """取到锁先核版本(第三轮评审 P1-01):B 在换绑前排在 A 后面等视图锁;
        换绑后 C(不同参数)先用到新账户、把它的登录态放进了缓存;A 放锁后 B
        拿到锁 —— 此前直接拿缓存里新账户的 token 把查询发出去(成功就把新
        账户的数据交给换绑前发起的请求;401 又被算成「凭证已变」不拉黑,
        死 token 留在缓存里)。"""
        started, gate, calls = [], asyncio.Event(), []

        async def request(m, u, **kw):
            tok = (kw.get("headers") or {}).get("Authorization")
            calls.append(tok)
            if tok == "tok-old":
                started.append(1)
                await gate.wait()
            return httpx.Response(200, json={"rows": [{"code": tok}]})
        monkeypatch.setattr(httpx, "request", request)

        async def run(tok, params):
            return await asyncio.wait_for(r.fetch_rows(
                "v2", refresh=False, service_url="http://sut", owner_id=1,
                query_alias="qa", load_credential=lambda o, a: self._tok(tok),
                click_params=params), timeout=5)

        a = asyncio.create_task(run("tok-old", {"x": "1"}))
        await self._reach(a, started)
        b = asyncio.create_task(run("tok-old", {"x": "1"}))   # 同参:排在 A 后
        for _ in range(100):
            await asyncio.sleep(0)
        r.drop_credential_alias("qa")                         # 换绑提交
        c = await run("tok-new", {"x": "2"})                  # 不同参数:另一把锁
        assert c.rows == [{"code": "tok-new"}]
        assert r._cred_sessions[self.KEY].token == "tok-new"
        gate.set()
        assert (await asyncio.wait_for(a, timeout=5)).rows == \
            [{"code": "tok-old"}]
        with pytest.raises(r.QueryViewError) as ei:
            await asyncio.wait_for(b, timeout=5)
        assert ei.value.code == "query_credential_changed"
        assert calls == ["tok-old", "tok-new"], "B 不得拿新账户的 token 再发"

    async def test_credential_gate_checks_version_before_cached_token(
            self, index):
        """凭证闸拿到锁先核版本,命中「已有 token 的缓存会话」那条路也一样
        (不装载、不登录、不交出 header)。"""
        def never(o, a):
            pytest.fail("版本已变:不该走到装载")
        stale = r._cred_version(self.KEY)
        r.drop_credential_alias("qa")                         # 换绑
        r._cred_sessions[self.KEY] = self._tok("tok-new")     # 换绑后的查询填回
        with pytest.raises(r.QueryViewError) as ei:
            await r._resolve_auth_header(
                IDX[1], 1, "qa", never, version=stale)
        assert ei.value.code == "query_credential_changed"
