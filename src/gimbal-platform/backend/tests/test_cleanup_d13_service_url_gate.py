"""D13(清理;按方案建议先行落地,未经裁定 —— 撤销方式见方案文档附 F.4):
查询面显式 ``service_url`` 通道要 ``ops.write``。

修前:任何登录用户都能让后端向自己填的 http(s) 地址发请求 —— 四条「让
后端向某台主机发请求」的路径里,只有这一条的目标地址由调用方自己填;其余
三条的目标都来自登记表,而登记地址的入口一律要 ``ops.write``。显式通道
此前只校验 ``http(s)://`` 前缀,≥400 的响应回显前 200 字,连接错误原样回显。

本模块钉:
* 普通用户走显式通道 → 403 ``capability_forbidden``(ops.write),runner
  一次都不被调用(在解析之前就拒,不是「取完数再拒」);
* 带 ``ops.write`` 的两个角色照常可用(正控:403 不是别的故障);
* 上下文通道(``scenarioId + stepIndex``)不受影响,普通用户照常可走;
* 能力门在参数组合校验之前:普通用户「显式 + credentialSource=project」
  看到 403,运维身份同一组合看到 409 ``credential_source_invalid``。
"""
import httpx
import pytest
from app.services import query_view_runner as run

from tests.helpers import role_headers
from tests.test_query_views_route import _IDX, _install_plate


@pytest.fixture(autouse=True)
def _reset_runner():
    """runner 的索引 memo / 缓存是模块级状态 —— 逐例隔离。"""
    run.reset_state_for_tests()
    yield
    run.reset_state_for_tests()


def _stub_sut(monkeypatch):
    monkeypatch.setattr(httpx, "request", lambda m, u, **kw: httpx.Response(
        200, json={"d": [{"nm": "x"}]}))


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:9/admin",      # 回环
    "http://169.254.169.254/latest",  # 云元数据地址
    "gopher://x",                    # 非 http(s):修前会走到 runner 才 422
])
async def test_plain_user_explicit_service_url_forbidden(client, monkeypatch, url):
    _install_plate(monkeypatch, _IDX)
    _stub_sut(monkeypatch)
    called = []
    real = run.fetch_rows

    async def spy(*args, **kwargs):
        called.append(kwargs.get("service_url"))
        return await real(*args, **kwargs)

    monkeypatch.setattr(run, "fetch_rows", spy)
    h = await role_headers(client, "d13_plain", role="user")
    r = await client.get("/api/query-views/v1/rows",
                         params={"service_url": url}, headers=h)
    assert r.status_code == 403, r.text
    det = r.json()["detail"]
    assert det["code"] == "capability_forbidden"
    assert det["capability"] == "ops.write"
    assert called == []


@pytest.mark.parametrize("role", ["admin", "super_admin"])
async def test_ops_roles_keep_explicit_channel(client, monkeypatch, role):
    _install_plate(monkeypatch, _IDX)
    _stub_sut(monkeypatch)
    h = await role_headers(client, f"d13_{role}", role=role)
    r = await client.get("/api/query-views/v1/rows",
                         params={"service_url": "http://sut"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["rows"] == [{"nm": "x"}]


async def test_context_channel_unaffected_for_plain_user(client, monkeypatch):
    """上下文通道的目标来自登记表:普通用户照常可走。场景不存在 → 404
    ``scenario_not_found``,不是 403(能力门只挂在显式通道上)。"""
    _install_plate(monkeypatch, _IDX)
    h = await role_headers(client, "d13_ctx", role="user")
    r = await client.get("/api/query-views/v1/rows",
                         params={"scenarioId": "sc-d13-nope", "stepIndex": 0},
                         headers=h)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "scenario_not_found"


async def test_capability_gate_precedes_param_combination_check(client, monkeypatch):
    """普通用户「显式 + credentialSource=project」:先被能力门拒(403);
    运维身份同一组合才走到组合校验(409 credential_source_invalid)。"""
    _install_plate(monkeypatch, _IDX)
    params = {"service_url": "http://sut", "credentialSource": "project"}
    h = await role_headers(client, "d13_combo_plain", role="user")
    r = await client.get("/api/query-views/v1/rows", params=params, headers=h)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"

    h_ops = await role_headers(client, "d13_combo_ops", role="admin")
    r = await client.get("/api/query-views/v1/rows", params=params, headers=h_ops)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "credential_source_invalid"
