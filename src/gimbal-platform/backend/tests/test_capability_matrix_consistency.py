"""§7 能力矩阵一致性守卫(DP-04 方案 A,2026-12-02)。

矩阵声明 ``True`` 的格子,代表端点用对应授权主体打一次,断言**不**
返回 403 ``capability_forbidden`` —— 抓「矩阵说开、API 关」的矛盾
(先例 G3:``project_carry[private] = True`` 而私有空间 carry 面 403,
DP-04 前长期存在)。

- 探针映射 ``CAPABILITY_PROBES`` 在本文件(方案 A:``policies`` 保持
  纯数据);反向断言兜漏 —— 矩阵新键无探针必红,新能力须来此补一行。
- 探针代表该能力的模块面(能力门所在或代表读/写端点)。True 格允许
  业务错(如 execution 探针的 404 场景缺失),唯一不允许 =
  ``capability_forbidden``;读面同时钉 200,防探针悄悄烂掉。
- ``None``(不适用)与 ``False`` 格不打:False 的「关」由各域测试
  (如公共执行 403)钉,不进本守卫。
"""
from __future__ import annotations

from app.policies import CAPABILITY_MATRIX
from httpx import AsyncClient

from .helpers import (
    http_public_project_id,
    mk_normal_project,
    register_and_login,
    role_headers,
)

# 探针口径:capability → (kind → (method, path 模板, 主体, 期望状态))。
# 主体:'owner' 私有属主 / 'member' 普通成员 / 'admin' 普通项目管理员 /
#       'public' 任意用户;特殊探针(lifecycle/member)自带说明。
CAPABILITY_PROBES: dict[str, dict[str, tuple[str, str, str, int]]] = {
    "scenario": {
        "private": ("GET", "/projects/{pid}/scenarios", "owner", 200),
        "public": ("GET", "/projects/{pid}/scenarios", "public", 200),
        "normal": ("GET", "/projects/{pid}/scenarios", "member", 200),
    },
    "suite": {
        "private": ("GET", "/projects/{pid}/suites", "owner", 200),
        "public": ("GET", "/projects/{pid}/suites", "public", 200),
        "normal": ("GET", "/projects/{pid}/suites", "member", 200),
    },
    "report_definition": {
        "private": ("GET", "/projects/{pid}/report-definitions", "owner", 200),
        "public": ("GET", "/projects/{pid}/report-definitions", "public", 200),
        "normal": ("GET", "/projects/{pid}/report-definitions", "member", 200),
    },
    "integration_template": {
        "private": ("GET", "/projects/{pid}/integration-tasks", "owner", 200),
        "public": ("GET", "/projects/{pid}/integration-tasks", "public", 200),
        "normal": ("GET", "/projects/{pid}/integration-tasks", "member", 200),
    },
    "account_combo": {
        "private": ("GET", "/projects/{pid}/account-combos", "owner", 200),
        "normal": ("GET", "/projects/{pid}/account-combos", "member", 200),
    },
    # DP-04 主角:私有空间 carry 值层开放后,属主读 200。
    "project_carry": {
        "private": ("GET", "/projects/{pid}/carry/defaults", "owner", 200),
        "public": ("GET", "/projects/{pid}/carry/defaults", "public", 200),
        "normal": ("GET", "/projects/{pid}/carry/defaults", "member", 200),
    },
    "project_default_environment": {
        "private": ("GET", "/projects/{pid}/settings", "owner", 200),
        "normal": ("GET", "/projects/{pid}/settings", "member", 200),
    },
    "project_exec_config": {
        "private": ("GET", "/projects/{pid}/exec-configs", "owner", 200),
        "normal": ("GET", "/projects/{pid}/exec-configs", "member", 200),
    },
    # 凭证池/令牌仅 normal;tokens 列表挂管理门 → admin 主体。
    "project_credential_pool": {
        "normal": ("GET", "/projects/{pid}/credentials", "member", 200),
    },
    "project_token": {
        "normal": ("GET", "/projects/{pid}/tokens", "admin", 200),
    },
    # 执行能力门在 handler 首行(_project(capability=...));场景缺失的
    # 404 = 已过能力门,恰好证明门不挡 True 格。
    "execution": {
        "private": ("POST", "/projects/{pid}/scenarios/sc-none/execute",
                    "owner", 404),
        "normal": ("POST", "/projects/{pid}/scenarios/sc-none/execute",
                   "member", 404),
    },
    "member_management": {
        "normal": ("POST", "/projects/{pid}/members", "admin", 201),
    },
    "project_lifecycle": {
        # 一次性容器(归档后不动主容器):主体须是**该**容器的管理员
        "private": ("POST", "/projects/{pid}/archive", "owner", 200),
        "normal": ("POST", "/projects/{pid}/archive", "admin2", 200),
    },
}


async def _mk_scene(client: AsyncClient) -> dict:
    """三类空间 + 四类主体 + 生命周期用的两座一次性容器。"""
    owner = await register_and_login(client, "mxc_po", "pw123456")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "mxc-priv", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    priv = r.json()["id"]
    # 生命周期探针的一次性私有容器(归档后不影响其余探针)
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "mxc-priv-arch", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    priv_arch = r.json()["id"]

    # 直插用户先于建项目(mk_normal_project 按用户名查成员)
    norm_adm = await role_headers(client, "mxc_adm", role="user")
    norm_mem = await role_headers(client, "mxc_mem", role="user")
    norm_adm2 = await role_headers(client, "mxc_a2", role="user")
    norm = await mk_normal_project(
        "mxc-norm", {"mxc_adm": "admin", "mxc_mem": "member"})
    norm_arch = await mk_normal_project("mxc-norm-arch", {"mxc_a2": "admin"})

    pub = await http_public_project_id(client, owner)
    # 成员管理探针的入参用户(先注册好,拿 id 走 ORM)
    joiner = await register_and_login(client, "mxc_joiner", "pw123456")
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select
    async with db_module.SessionLocal() as db:
        joiner_id = (await db.execute(select(User.id).where(
            User.username == "mxc_joiner"))).scalar_one()

    return {
        "pids": {"private": priv, "normal": norm, "public": pub,
                 "private-arch": priv_arch, "normal-arch": norm_arch},
        "heads": {"owner": owner, "member": norm_mem, "admin": norm_adm,
                  "admin2": norm_adm2, "public": joiner},
        "joiner_id": joiner_id,
    }


async def _probe(client: AsyncClient, ctx: dict, cap: str, kind: str
                 ) -> tuple[int, str | None]:
    """True 格代表端点一发;返回 (status, detail.code)。"""
    method, path_tpl, principal, _ = CAPABILITY_PROBES[cap][kind]
    pid = ctx["pids"]["private-arch" if cap == "project_lifecycle"
                     and kind == "private" else
                     "normal-arch" if cap == "project_lifecycle"
                     and kind == "normal" else kind]
    headers = ctx["heads"][principal]
    body: dict | None = None
    if cap == "execution":
        body = {}
    elif cap == "member_management":
        body = {"userId": ctx["joiner_id"], "role": "member"}
    r = await client.request(method, f"/api{path_tpl.format(pid=pid)}",
                            headers=headers, json=body)
    code = None
    try:
        code = r.json()["detail"]["code"]
    except (KeyError, ValueError, TypeError):
        pass
    return r.status_code, code


async def test_capability_matrix_true_cells_not_forbidden(client) -> None:
    ctx = await _mk_scene(client)
    for cap, kinds in CAPABILITY_MATRIX.items():
        for kind, enabled in kinds.items():
            if enabled is not True:
                continue
            status, code = await _probe(client, ctx, cap, kind)
            expected = CAPABILITY_PROBES[cap][kind][3]
            assert code != "capability_forbidden", (
                f"§7 矩阵 {cap}[{kind}] = True,但代表端点返回 "
                f"capability_forbidden(status {status})—— 矩阵与实现矛盾")
            assert status == expected, (
                f"{cap}[{kind}] 探针期望 {expected},实得 {status} "
                f"(code={code})—— 探针烂掉或行为漂移,须同步本守卫")


async def test_probe_map_covers_every_matrix_key() -> None:
    """反向兜漏:矩阵新键无探针必红(方案 A 的补行机制)。"""
    missing = set(CAPABILITY_MATRIX) - set(CAPABILITY_PROBES)
    assert not missing, (
        f"CAPABILITY_MATRIX 新增能力键无探针,须在 CAPABILITY_PROBES 补行: "
        f"{sorted(missing)}")
    extra = set(CAPABILITY_PROBES) - set(CAPABILITY_MATRIX)
    assert not extra, f"探针键不在矩阵里: {sorted(extra)}"
    # True 格无探针行同样红(逐 kind 核对)
    for cap, kinds in CAPABILITY_MATRIX.items():
        for kind, enabled in kinds.items():
            if enabled is True:
                assert kind in CAPABILITY_PROBES[cap], (
                    f"{cap}[{kind}] = True 但探针表缺该 kind 行")
