"""授权体系切片 2b ④:三类「项目配置」行能力位 ↔ 端点的一致性。

* 项目凭证(``project_credential``):edit / delete / setDefault / probe;
* 执行配置(``exec_config``,项目行):edit / delete / setDefault;
* 账户组合(``account_combo``):edit / delete / setDefault。

三类的上界都不含行级管辖,行级授权条件留空 —— 位 = 上界 ∧ 生命周期。列表、
详情与写回包每行下发 ``capabilities``,与端点的门是同一次登记。两个方向都真打
端点:位为真 ⇒ 放行,位为假 ⇒ 拒绝(成员 403 ``behavior_forbidden``、归档 409
``project_not_active``、非成员 404)。外加结构守卫:端点的门 = 位的上界。

资源态不进位(方案 §4.6「被引用时删除返回 409,位仍为真」):这里不重复搭被
引用 / 被绑定的布景,那两条 409 由各自的既有用例钉着。

执行配置的个人行(全局 ``/exec-configs``)没有项目上界,不在登记范围里:回包
不带 ``capabilities`` 这个键(不是 null)。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.authz import row_rules as R
from app.core import db as db_module
from app.models.environment import Environment
from app.models.project import ProjectMember
from app.routers import account_combos as combo_router
from app.routers import exec_configs as config_router
from app.routers import project_credentials as credential_router
from sqlalchemy import select

from tests.helpers import default_space_id, mk_normal_project, role_headers

_A, _M = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER


def _bits(obj_type: str, value: bool) -> dict[str, bool]:
    return dict.fromkeys(R.ROW_RULES[obj_type], value)


def _code(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _my_space(client, h: dict) -> int:
    uid = (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]
    async with db_module.SessionLocal() as s:
        return await default_space_id(s, uid)


async def _archived(client, pad: dict, pid: int) -> None:
    r = await client.post(f"/api/projects/{pid}/archive", headers=pad)
    assert r.status_code == 200, r.text


# ── 项目凭证 ──────────────────────────────────────────────────────────

async def _env() -> int:
    """一个环境 id(凭证行要它);不配实例登录口 —— 拨测回「实例未配置登录口」,
    不出网。"""
    async with db_module.SessionLocal() as s:
        env = (await s.execute(select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one_or_none()
        if env is None:
            s.add(Environment(name="测试", is_default=True))
            await s.commit()
            env = (await s.execute(select(Environment.id).where(
                Environment.is_default.is_(True)))).scalar_one()
        return env


async def _credential(client, pad: dict, pid: int, name: str = "u1") -> int:
    r = await client.post(f"/api/projects/{pid}/credentials", headers=pad,
                          json={"system": "fin", "envId": await _env(),
                                "username": name, "password": "p1x2y3z"})
    assert r.status_code == 201, r.text
    assert r.json()["capabilities"] == _bits("project_credential", True)
    return r.json()["id"]


async def _credentials(client, h: dict, pid: int) -> dict[int, dict]:
    r = await client.get(f"/api/projects/{pid}/credentials", headers=h)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()["items"]}


async def test_credential_bits_match_the_manage_endpoints(client):
    pad = await role_headers(client, "b4c_pad")
    pid = await mk_normal_project("b4c-main", {"b4c_pad": _A})
    cid = await _credential(client, pad, pid)
    base = f"/api/projects/{pid}/credentials/{cid}"
    assert (await _credentials(client, pad, pid))[cid] == _bits("project_credential", True)
    # 位为真 → 放行
    assert (await client.patch(base, headers=pad,
                               json={"password": "p2x3y4z"})).status_code == 200
    assert (await client.post(f"{base}/default", headers=pad)).status_code == 200
    r = await client.post(f"{base}/test", headers=pad)
    assert r.status_code == 200 and r.json()["ok"] is False   # 实例未配置登录口
    assert (await _credentials(client, pad, pid))[cid] == _bits("project_credential", True)
    assert (await client.delete(base, headers=pad)).status_code == 204
    assert await _credentials(client, pad, pid) == {}


async def test_members_see_no_credential_bits_and_cannot_manage(client):
    pad = await role_headers(client, "b4cv_pad")
    dev = await role_headers(client, "b4cv_dev")
    out = await role_headers(client, "b4cv_out")
    pid = await mk_normal_project("b4cv", {"b4cv_pad": _A, "b4cv_dev": _M})
    cid = await _credential(client, pad, pid)
    base = f"/api/projects/{pid}/credentials/{cid}"
    # 成员读得到列表(用户名掩码),四个位全假;照着调端点必 403
    assert (await _credentials(client, dev, pid))[cid] == _bits("project_credential", False)
    probes = (("patch", base, {"password": "p2x3y4z"}),
              ("post", f"{base}/default", None), ("post", f"{base}/test", None),
              ("delete", base, None))
    for method, url, body in probes:
        kwargs = {"json": body} if body is not None else {}
        r = await getattr(client, method)(url, headers=dev, **kwargs)
        assert _code(r) == (403, "behavior_forbidden"), (method, url, r.text)
        assert (await getattr(client, method)(url, headers=out, **kwargs)
                ).status_code == 404
    assert (await client.get(f"/api/projects/{pid}/credentials",
                             headers=out)).status_code == 404


async def test_an_archived_project_freezes_every_credential_bit(client):
    pad = await role_headers(client, "b4cf_pad")
    pid = await mk_normal_project("b4cf", {"b4cf_pad": _A})
    cid = await _credential(client, pad, pid)
    base = f"/api/projects/{pid}/credentials/{cid}"
    await _archived(client, pad, pid)
    # 读面不冻结:列表照看得到,四个位全假;拨测是管理位,归档起同样 409
    assert (await _credentials(client, pad, pid))[cid] == _bits("project_credential", False)
    assert _code(await client.patch(base, headers=pad,
                                    json={"password": "p2x3y4z"})) \
        == (409, "project_not_active")
    assert _code(await client.post(f"{base}/default", headers=pad)) \
        == (409, "project_not_active")
    assert _code(await client.post(f"{base}/test", headers=pad)) \
        == (409, "project_not_active")
    assert _code(await client.delete(base, headers=pad)) == (409, "project_not_active")


# ── 执行配置(项目行)────────────────────────────────────────────────

_SYSTEMS = [{"service": "crm", "bindings": {}, "carryOverrides": {}}]


async def _config(client, h: dict, pid: int, name: str = "cfg") -> dict:
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=h,
                          json={"name": name, "systems": _SYSTEMS})
    assert r.status_code == 201, r.text
    return r.json()


async def _configs(client, h: dict, pid: int) -> dict[int, dict]:
    r = await client.get(f"/api/projects/{pid}/exec-configs", headers=h)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()}


async def test_exec_config_bits_match_the_manage_endpoints(client):
    pad = await role_headers(client, "b4e_pad")
    pid = await mk_normal_project("b4e-main", {"b4e_pad": _A})
    view = await _config(client, pad, pid)
    cid = view["id"]
    assert view["capabilities"] == _bits("exec_config", True)
    base = f"/api/projects/{pid}/exec-configs/{cid}"
    assert (await _configs(client, pad, pid))[cid] == _bits("exec_config", True)
    r = await client.get(base, headers=pad)
    assert r.status_code == 200 and r.json()["capabilities"] == _bits("exec_config", True)
    # 位为真 → 放行(改要带版本;设默认;删)
    r = await client.patch(base, headers=pad, json={
        "expectedRevision": view["revision"], "name": "cfg@uat"})
    assert r.status_code == 200 and r.json()["name"] == "cfg@uat", r.text
    assert r.json()["capabilities"] == _bits("exec_config", True)
    assert (await client.post(f"{base}/default", headers=pad)).status_code == 200
    assert (await client.delete(base, headers=pad)).status_code == 204
    assert await _configs(client, pad, pid) == {}


async def test_exec_config_bits_follow_the_project(client):
    pad = await role_headers(client, "b4ef_pad")
    dev = await role_headers(client, "b4ef_dev")
    pid = await mk_normal_project("b4ef", {"b4ef_pad": _A, "b4ef_dev": _M})
    cid = (await _config(client, pad, pid))["id"]
    base = f"/api/projects/{pid}/exec-configs/{cid}"
    # 成员读得到列表,位全假 → 403
    assert (await _configs(client, dev, pid))[cid] == _bits("exec_config", False)
    assert _code(await client.patch(base, headers=dev, json={
        "expectedRevision": 0, "name": "x"})) == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/default", headers=dev)) \
        == (403, "behavior_forbidden")
    assert _code(await client.delete(base, headers=dev)) == (403, "behavior_forbidden")
    # 归档:扩张档,位全假 → 409
    await _archived(client, pad, pid)
    assert (await _configs(client, pad, pid))[cid] == _bits("exec_config", False)
    assert _code(await client.patch(base, headers=pad, json={
        "expectedRevision": 0, "name": "x"})) == (409, "project_not_active")
    assert _code(await client.delete(base, headers=pad)) == (409, "project_not_active")
    # 私有空间:属主一人,位为真
    space = await _my_space(client, dev)
    view = await _config(client, dev, space, name="mine")
    assert view["capabilities"] == _bits("exec_config", True)
    assert (await _configs(client, dev, space))[view["id"]] == _bits("exec_config", True)


async def test_personal_exec_configs_carry_no_capabilities(client):
    """个人行没有项目上界,不在行能力位的登记范围里:回包没有这个键。"""
    u = await role_headers(client, "b4ep_u")
    r = await client.post("/api/exec-configs", headers=u,
                          json={"name": "个人", "systems": _SYSTEMS})
    assert r.status_code == 201, r.text
    assert "capabilities" not in r.json()
    rows = (await client.get("/api/exec-configs", headers=u)).json()
    assert len(rows) == 1 and "capabilities" not in rows[0]
    detail = await client.get(f"/api/exec-configs/{r.json()['id']}", headers=u)
    assert "capabilities" not in detail.json()


# ── 账户组合 ──────────────────────────────────────────────────────────

async def _combo(client, h: dict, pid: int, name: str = "c") -> dict:
    r = await client.post(f"/api/projects/{pid}/account-combos", headers=h,
                          json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def _combos(client, h: dict, pid: int) -> dict[int, dict]:
    r = await client.get(f"/api/projects/{pid}/account-combos", headers=h)
    assert r.status_code == 200, r.text
    return {row["id"]: row["capabilities"] for row in r.json()}


async def test_account_combo_bits_match_the_manage_endpoints(client):
    pad = await role_headers(client, "b4a_pad")
    pid = await mk_normal_project("b4a-main", {"b4a_pad": _A})
    view = await _combo(client, pad, pid)
    cid = view["id"]
    assert view["capabilities"] == _bits("account_combo", True)
    base = f"/api/projects/{pid}/account-combos/{cid}"
    assert (await _combos(client, pad, pid))[cid] == _bits("account_combo", True)
    r = await client.get(base, headers=pad)
    assert r.status_code == 200 and r.json()["capabilities"] == _bits("account_combo", True)
    # 位为真 → 放行
    r = await client.patch(base, headers=pad, json={"name": "c@uat"})
    assert r.status_code == 200 and r.json()["name"] == "c@uat", r.text
    assert r.json()["capabilities"] == _bits("account_combo", True)
    assert (await client.post(f"{base}/set-default", headers=pad)).status_code == 200
    assert (await client.delete(base, headers=pad)).status_code == 204
    assert await _combos(client, pad, pid) == {}


async def test_account_combo_bits_follow_the_project(client):
    """账户组合的上界是 ``content.write`` / ``content.delete``:普通项目里是可写
    角色 —— 项目成员(dev)也改得了,只读成员才不行(与场景 / 场景集同口径)。"""
    pad = await role_headers(client, "b4af_pad")
    dev = await role_headers(client, "b4af_dev")
    ro = await role_headers(client, "b4af_ro")
    pid = await mk_normal_project("b4af", {
        "b4af_pad": _A, "b4af_dev": _M,
        "b4af_ro": ProjectMember.ROLE_USER})
    cid = (await _combo(client, pad, pid))["id"]
    base = f"/api/projects/{pid}/account-combos/{cid}"
    assert (await _combos(client, dev, pid))[cid] == _bits("account_combo", True)
    r = await client.patch(base, headers=dev, json={"name": "dev 改的"})
    assert r.status_code == 200 and r.json()["name"] == "dev 改的", r.text
    assert (await _combos(client, ro, pid))[cid] == _bits("account_combo", False)
    assert _code(await client.patch(base, headers=ro, json={"name": "x"})) \
        == (403, "behavior_forbidden")
    assert _code(await client.post(f"{base}/set-default", headers=ro)) \
        == (403, "behavior_forbidden")
    assert _code(await client.delete(base, headers=ro)) == (403, "behavior_forbidden")
    await _archived(client, pad, pid)
    assert (await _combos(client, pad, pid))[cid] == _bits("account_combo", False)
    assert _code(await client.patch(base, headers=pad, json={"name": "x"})) \
        == (409, "project_not_active")
    assert _code(await client.delete(base, headers=pad)) == (409, "project_not_active")
    space = await _my_space(client, dev)
    view = await _combo(client, dev, space, name="mine")
    assert view["capabilities"] == _bits("account_combo", True)
    assert (await _combos(client, dev, space))[view["id"]] == _bits("account_combo", True)


# ── 静态守卫:端点的门 = 位的上界 ──────────────────────────────────────

_GATE_CALLS = ("require_project", "require_project_write", "lock_project_write",
               "require_qualified", "permits")


def _fn(module, name: str) -> ast.AsyncFunctionDef:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    return next(n for n in tree.body
                if isinstance(n, ast.AsyncFunctionDef) and n.name == name)


def _gate_keys(fn) -> set[str]:
    """函数里以字面量传给门的键。"""
    return {
        arg.value
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id in _GATE_CALLS
        for arg in (*node.args, *(kw.value for kw in node.keywords))
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}


def _calls(fn, name: str) -> bool:
    return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
               and node.func.id == name for node in ast.walk(fn))


@pytest.mark.parametrize("module, fn_name, obj_type, feature", [
    # 账户组合:键写在端点的调用里
    (combo_router, "update_account_combo", "account_combo", "edit"),
    (combo_router, "set_default_account_combo", "account_combo", "setDefault"),
    (combo_router, "delete_account_combo", "account_combo", "delete"),
])
def test_each_combo_endpoint_gates_on_the_registered_upper_bound(
        module, fn_name, obj_type, feature):
    """组合面的键写在端点调用 ``_load_project_write`` 的 ``key=`` 里;这个本地
    门把它原样交给统一门(锁内重验)。"""
    fn = _fn(module, fn_name)
    keys = {kw.value.value for node in ast.walk(fn)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "_load_project_write"
            for kw in node.keywords if kw.arg == "key"}
    assert keys == {R.ROW_RULES[obj_type][feature].bound}
    assert _calls(_fn(module, "_load_project_write"), "require_project_write")


@pytest.mark.parametrize("helper, bound_of", [
    ("_manage_gate_write", "edit"), ("_manage_gate", "probe")])
def test_credential_gates_are_the_registered_upper_bound(helper, bound_of):
    """凭证面的门在两个本地门函数里:写门管改 / 删 / 设默认,读门管拨测;
    两个门里的键 = 登记的上界(四个位同一个键)。"""
    assert _gate_keys(_fn(credential_router, helper)) == {
        R.ROW_RULES["project_credential"][bound_of].bound}


@pytest.mark.parametrize("fn_name, helper", [
    ("create_project_credential", "_manage_gate_write"),
    ("set_default_project_credential", "_manage_gate_write"),
    ("patch_project_credential", "_manage_gate_write"),
    ("delete_project_credential", "_manage_gate_write"),
    ("test_project_credential", "_manage_gate")])
def test_each_credential_endpoint_goes_through_its_gate(fn_name, helper):
    """四个管理端点走写门(锁内重验),拨测走读门(不带上锁)。"""
    assert _calls(_fn(credential_router, fn_name), helper)


@pytest.mark.parametrize("core", [
    "patch_exec_config_core", "set_default_exec_config_core",
    "delete_exec_config_core"])
def test_each_exec_config_write_core_goes_through_the_registered_gate(core):
    """执行配置的写核心经 ``_access_write`` → ``_project_gate_write`` 过门,
    门里的键 = 登记的上界(三个位同一个键)。"""
    assert _calls(_fn(config_router, core), "_access_write")
    assert _calls(_fn(config_router, "_access_write"), "_project_gate_write")
    assert _gate_keys(_fn(config_router, "_project_gate_write")) == {
        R.ROW_RULES["exec_config"][f].bound
        for f in ("edit", "delete", "setDefault")}
