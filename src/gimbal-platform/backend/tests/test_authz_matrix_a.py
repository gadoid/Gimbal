"""表 A 矩阵(authz W2):三角色 × /auth/me.capabilities × 人工快照对拍。

矩阵从表 A 生成只能证明代码与表一致(自证循环);tests/authz_expected.yaml
是人工审定的期望快照(R7)—— 表 A 变更必须同步改快照,快照即评审门。

9.2④(实现评审 2026-12-04,附 E.5「守卫」行):快照的 ``gates`` 段(具名门
→ 能力名)对代码求值。原先两行断言只拿快照与测试内的字符串常量比,
deps.py 把 MemberUser 换个能力也不会红,是死快照。现在用 AST 解析
``app/core/deps.py`` 的 ``X = Annotated[…, Depends(…)]`` 得到映射再对拍,
并按解析结果取到真实门函数,对其返回值断言。
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest
import yaml
from httpx import AsyncClient

_EXPECTED = yaml.safe_load(
    Path(__file__).with_name("authz_expected.yaml").read_text(encoding="utf-8"))

_DEPS_PY = Path(__file__).resolve().parents[1] / "app" / "core" / "deps.py"

# 表 A 单源在 deps.py 里的三个读法:能力名只以字符串常量实参出现
_CAP_SOURCES = ("roles_with", "capability_error", "require_capability")


class _Gate(NamedTuple):
    capability: str             # 把的能力(表 A 的键)
    dep_func: str               # Depends() 挂的函数:require_capability 或具名门函数
    dep_args: tuple[str, ...]   # 传给它的字符串常量实参


def _str_args(call: ast.Call) -> tuple[str, ...]:
    return tuple(a.value for a in call.args
                 if isinstance(a, ast.Constant) and isinstance(a.value, str))


def _gate_of(dep: ast.expr, fn_caps: dict[str, set[str]],
             alias: str) -> _Gate | None:
    """Depends() 的实参 → 能力门。``require_capability("x")`` 直接取 x;
    挂模块内定义的函数则看它经单源引用了哪个能力(引用两个 = 歧义);
    不碰任何能力的函数(get_current_user 一类,只认证)返回 None(非门)。
    其余形态解析不了,抛 ValueError —— 调用方记入 unresolved。"""
    if (isinstance(dep, ast.Call) and isinstance(dep.func, ast.Name)
            and dep.func.id == "require_capability"):
        args = _str_args(dep)
        if len(args) == 1:
            return _Gate(args[0], "require_capability", args)
    elif isinstance(dep, ast.Name) and dep.id in fn_caps:
        caps = fn_caps[dep.id]
        if len(caps) == 1:
            return _Gate(next(iter(caps)), dep.id, ())
        if not caps:
            return None
    raise ValueError(f"{alias}: Depends({ast.unparse(dep)}) 解析不出能力门")


def _named_gates(source: str) -> tuple[dict[str, _Gate], list[str]]:
    """AST 求值「具名门 → 能力」(9.2④:gates 快照对 core/deps.py 求值)。

    返回 (gates, unresolved)。gates 的键是顶层依赖别名
    ``X = Annotated[…, Depends(…)]`` 的名字。解析不了的别名进
    unresolved —— **不得静默当成非门**,否则新门可以从快照旁边绕过去。
    """
    tree = ast.parse(source)
    fn_caps: dict[str, set[str]] = {}
    for fn in tree.body:
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_caps[fn.name] = {
                a for n in ast.walk(fn) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id in _CAP_SOURCES
                for a in _str_args(n)}
    gates: dict[str, _Gate] = {}
    unresolved: list[str] = []
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        name = node.targets[0].id
        depends = [n.args[0] for n in ast.walk(node.value)
                   if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == "Depends" and n.args]
        if not depends:
            continue
        try:
            gate = _gate_of(depends[0], fn_caps, name)
        except ValueError:
            unresolved.append(name)
            continue
        if gate is not None:
            gates[name] = gate
    return gates, unresolved


def test_table_a_matches_reviewed_snapshot():
    """表 A 与人工快照对拍(独立于 /auth/me,防改表漏改快照)。"""
    from app.routers._ownership import capabilities_of, roles_with

    for role, caps in _EXPECTED["table_a"].items():
        assert capabilities_of(role) == caps, role
    for cap, roles in _EXPECTED["roles_with"].items():
        assert list(roles_with(cap)) == roles, cap
    # 9.2④: gates 段对代码求值 —— 「具名门 → 能力名」从 core/deps.py 的
    # 源码结构解析后与快照对拍(双向:门换能力、新增具名门、快照留陈旧
    # 条目都红);原先两行只拿快照与测试内的字符串常量比,是死快照
    gates, unresolved = _named_gates(_DEPS_PY.read_text(encoding="utf-8"))
    assert not unresolved, (
        "core/deps.py 有解析不了的依赖别名(须归类为能力门或非门):"
        f"{unresolved}")
    resolved = {name: g.capability for name, g in gates.items()}
    assert resolved == _EXPECTED["gates"]


def test_roles_with_unknown_capability_raises():
    """未登记的能力名是编码错误,即刻暴露(而非静默空集)。"""
    from app.routers._ownership import roles_with

    with pytest.raises(KeyError):
        roles_with("no.such.capability")


def test_has_capability_unknown_capability_raises():
    """同表同口径:``has_capability`` 对未登记能力同样即刻暴露(实现评审
    E.5 设计性一条:此前静默返回 False,拼错的能力名让闸悄悄全拒)。"""
    from app.routers._ownership import has_capability

    root = SimpleNamespace(role="super_admin")
    with pytest.raises(KeyError):
        has_capability(root, "no.such.capability")
    assert has_capability(root, "users.manage") is True
    assert has_capability(SimpleNamespace(role="user"), "ops.write") is False


def test_has_capability_call_sites_use_registered_names():
    """静态兜底:全仓 ``has_capability(主体, "能力名")`` 的字面量实参都在
    表 A 里;非常量实参运行时才暴露,须逐个改回字面量(这里列为空)。"""
    from app.routers._ownership import CAPABILITIES

    app_dir = _DEPS_PY.resolve().parents[1]
    unregistered: list[str] = []
    dynamic: list[str] = []
    for path in sorted(app_dir.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "has_capability"
                    and len(node.args) >= 2):
                arg = node.args[1]
                rel = path.relative_to(app_dir).as_posix()
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    if arg.value not in CAPABILITIES:
                        unregistered.append(f"{rel}:{node.lineno} {arg.value}")
                else:
                    dynamic.append(f"{rel}:{node.lineno}")
    assert not unregistered, unregistered
    assert not dynamic, dynamic


async def test_me_capabilities_per_role(client: AsyncClient) -> None:
    """/auth/me 的 capabilities 与表 A 求值一致(user 级为空列表)。"""
    from tests.helpers import role_headers

    for role in ("user", "admin", "super_admin"):
        h = await role_headers(client, f"mtx_{role}", role=role)
        r = await client.get("/api/auth/me", headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["role"] == role
        assert r.json()["capabilities"] == _EXPECTED["table_a"][role], role


async def test_capability_gate_contract(client: AsyncClient) -> None:
    """能力门 403 契约:{code: capability_forbidden, capability}(9.7)。"""
    from app.core.deps import require_admin, require_capability

    # AdminUser 面(users.manage):admin(原 member 级)与 user 都被拒
    with pytest.raises(Exception) as ei:
        await require_admin(SimpleNamespace(role="admin"))
    detail = ei.value.detail
    assert detail["code"] == "capability_forbidden"
    assert detail["capability"] == "users.manage"

    # MemberUser 面(ops.write):user 被拒;admin/super_admin 放行
    ops_gate = require_capability("ops.write")
    with pytest.raises(Exception) as ei2:
        await ops_gate(SimpleNamespace(role="user"))
    assert ei2.value.detail["capability"] == "ops.write"
    u = SimpleNamespace(role="admin")
    assert await ops_gate(u) is u
    u2 = SimpleNamespace(role="super_admin")
    assert await require_admin(u2) is u2


async def test_users_manage_endpoint_denies_admin_role(client: AsyncClient) -> None:
    """端到端钉一枪:开号端点(AdminUser)对 admin(原 member 级)403。"""
    from tests.helpers import role_headers

    h = await role_headers(client, "mtx_noupg", role="admin")
    r = await client.post(
        "/api/users", headers=h,
        json={"username": "mtx_x", "password": "Test2026!", "display_name": "x"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"
    assert r.json()["detail"]["capability"] == "users.manage"


# 9.2④: gates 求值器的自检(命中 / 不命中)与返回值对拍 ──────────────────
def test_named_gates_resolver_hits():
    """自检 · 命中:两种具名门写法都解析得出能力名与依赖形态;注释里的
    示例不算代码。"""
    gates, unresolved = _named_gates(
        'async def require_g2(user):\n'
        '    if user.role not in roles_with("a.b"):\n'
        '        raise capability_error("a.b")\n'
        '    return user\n'
        '# G0User = Annotated[User, Depends(require_capability("a.b"))]\n'
        'G1User = Annotated[User, Depends(require_capability("x.y"))]\n'
        'G2User = Annotated[User, Depends(require_g2)]\n')
    assert unresolved == []
    assert gates == {
        "G1User": _Gate("x.y", "require_capability", ("x.y",)),
        "G2User": _Gate("a.b", "require_g2", ()),
    }


def test_named_gates_resolver_ignores_non_gates():
    """自检 · 不命中:只认证的依赖别名、不带 Depends 的顶层赋值都不是门,
    也不算解析不了。"""
    gates, unresolved = _named_gates(
        'async def get_current_user(token):\n'
        '    return token\n'
        'CurrentUser = Annotated[User, Depends(get_current_user)]\n'
        'MAX = 1\n')
    assert (gates, unresolved) == ({}, [])


def test_named_gates_resolver_reports_unresolved():
    """自检 · 解析不了不得静默当成非门:模块内没定义的名字、一个函数引用
    两个能力,都进 unresolved。"""
    assert _named_gates('OddUser = Annotated[User, Depends(mystery)]\n') == (
        {}, ["OddUser"])
    assert _named_gates(
        'async def require_both(user):\n'
        '    roles_with("a.b")\n'
        '    roles_with("c.d")\n'
        'BothUser = Annotated[User, Depends(require_both)]\n') == (
        {}, ["BothUser"])


async def test_named_gates_admit_exactly_snapshot_roles() -> None:
    """gates 对返回值求值(9.2④):按源码解析出的依赖形态取到真实门函数
    —— 放行角色集恰为 roles_with(该能力),其余角色一律 403
    capability_forbidden 且点名同一能力。"""
    from app.core import deps
    from app.routers._ownership import ROLES, roles_with
    from fastapi import HTTPException

    gates, unresolved = _named_gates(_DEPS_PY.read_text(encoding="utf-8"))
    assert not unresolved, unresolved
    assert set(gates) == set(_EXPECTED["gates"])
    for name, gate in gates.items():
        # 工厂(require_capability("x"))调一次取到门;具名门函数(require_admin)
        # 本身就是门,不再调用 —— 否则等于零参调用它
        fn = getattr(deps, gate.dep_func)
        dep = fn(*gate.dep_args) if gate.dep_args else fn
        for role in ROLES:
            u = SimpleNamespace(role=role)
            if role in roles_with(gate.capability):
                assert await dep(u) is u, f"{name} 应放行 {role}"
                continue
            with pytest.raises(HTTPException) as ei:
                await dep(u)
            assert ei.value.status_code == 403, (name, role)
            assert ei.value.detail == {
                "code": "capability_forbidden",
                "capability": gate.capability,
                "message": f"requires capability: {gate.capability}"}
