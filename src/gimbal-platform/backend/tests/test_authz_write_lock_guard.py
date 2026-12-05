"""写点锁内重验的静态守卫(授权体系实现方案 §4.3「写点的并发保护」)。

经统一门的**写**端点(PATCH / POST / PUT / DELETE)必须在锁内重验角色与状态:
锁外的判定只是预检,写点的授权以锁内重读的为准(R3-7 / P1-7 / P2-5)。接入
方式两种 —— 走 ``authz.gates.require_project_write`` / ``require_qualified_write``
(过门之后立刻锁),或在处理函数自己调 ``lock_project_write``。

判定沿调用链走:薄路由把活委托给核心函数,门与锁可能在好几层之外、在别的
模块里。函数内的导入按各自的作用域解析 —— 同一个别名 ``_g`` 在不同函数里
指向不同的核心函数,按模块级映射解析会走错(本守卫的第一版就这样漏判过
执行配置的四个写端点)。

两张清单,都只减不增:

* ``UNLOCKED``:尚未接入锁内重验的写端点。接入一处删一行;新出现的未接入
  端点、清里留着已接入的条目,都红。
* ``READ_LIKE``:以写方法暴露、实际纯读的端点(预览 / 探针 / 预检),不锁。

守卫自检:引擎的每种识别形状配「命中 / 不命中」样例,样例是本文件里的字符串,
落在合成模块上,不碰被扫目录。
"""
from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
WRITE = {"post", "put", "patch", "delete"}
GATES = {"require_project", "require_qualified"}
#: 过门 + 锁内重验的固定搭配:既是门,也带了锁
WRITE_ENTRIES = {"require_project_write", "require_qualified_write"}
LOCK = "lock_project_write"


def _imports(module: str, nodes) -> dict[str, str]:
    """一组语句里的导入:本地名 → 被导入的限定名(``x.y`` 是模块名,其余是
    ``x.y.z`` 的函数 / 类名)。app 之外的不记。"""
    out: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import):            # import app.x.y as alias
            out.update({a.asname or a.name: a.name for a in node.names
                        if a.name == "app" or a.name.startswith("app.")})
            continue
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.module and not node.level:
            base = node.module                       # 绝对导入
        else:
            pkg = module.split(".")[:-1]             # 模块所在的包
            for _ in range(node.level - 1):          # level=1 → 当前包
                pkg.pop()
            base = ".".join(pkg + ([node.module] if node.module else []))
        if base == "app" or base.startswith("app."):
            out.update({a.asname or a.name: f"{base}.{a.name}" for a in node.names})
    return out


def parse_module(module: str, source: str) -> dict:
    """一个模块的静态信息:顶层函数、写端点、模块级导入、各函数内的导入。"""
    tree = ast.parse(source)
    funcs = [n for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    endpoints = []
    for node in funcs:
        for deco in node.decorator_list:
            if (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute)
                    and deco.func.attr in WRITE):
                endpoints.append((deco.func.attr.upper(), node))
    local = {f.name: _imports(module, [n for n in ast.walk(f)
                                       if isinstance(n, (ast.Import, ast.ImportFrom))])
             for f in funcs}
    return {"defs": {f.name: f for f in funcs}, "endpoints": endpoints,
            "imports": _imports(module, tree.body), "local": local}


def _def_in(modules: dict, qname: str):
    """限定名 → (模块, 函数);模块部分从长到短试(包名里可能带点)。"""
    parts = qname.split(".")
    for i in range(len(parts) - 1, 0, -1):
        mod = ".".join(parts[:i])
        if mod in modules and parts[i] in modules[mod]["defs"]:
            return mod, modules[mod]["defs"][parts[i]]
    return None


def _target(modules: dict, mod: str, func, name: str):
    """调用名 → (模块, 函数节点)。先看这个函数里的导入(同名别名各归各的),
    再看本模块的函数,最后看模块级导入。"""
    info = modules[mod]
    qname = info["local"].get(func.name, {}).get(name)
    if qname and "." in qname:
        found = _def_in(modules, qname)
        if found:
            return found
    if name in info["defs"]:
        return mod, info["defs"][name]
    qname = info["imports"].get(name)
    return _def_in(modules, qname) if qname and "." in qname else None


def reach(modules: dict, mod: str, func) -> set[str]:
    """从 (模块, 函数) 出发、沿调用链能到达的门与锁的调用名。"""
    stack, seen, hit = [(mod, func)], set(), set()
    while stack:
        m, f = stack.pop()
        if (m, f.name, f.lineno) in seen:
            continue
        seen.add((m, f.name, f.lineno))
        for node in ast.walk(f):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Attribute):
                name = node.func.attr
                base = node.func.value
                if isinstance(base, ast.Name):      # xmod.fn(...):模块别名的属性调用
                    alias = (modules[m]["local"].get(f.name, {}).get(base.id)
                             or modules[m]["imports"].get(base.id))
                    found = _def_in(modules, f"{alias}.{name}") if alias else None
                    if found:
                        stack.append(found)
                    continue
            elif isinstance(node.func, ast.Name):
                name = node.func.id
            else:
                continue
            if name in GATES or name in WRITE_ENTRIES:
                hit.add("require_qualified" if name == "require_qualified_write"
                        else "require_project")
            if name == LOCK or name in WRITE_ENTRIES:
                hit.add(LOCK)
            found = _target(modules, m, f, name)
            if found:
                stack.append(found)
    return hit


def load_app() -> dict[str, dict]:
    modules: dict[str, dict] = {}
    for py in sorted(APP.rglob("*.py")):
        mod = ".".join(py.relative_to(BACKEND).with_suffix("").parts)
        modules[mod] = parse_module(mod, py.read_text(encoding="utf-8"))
    return modules


MODULES = load_app()


def _short(mod: str) -> str:
    return mod.rsplit(".", 1)[-1]


def _gated_writes(modules: dict) -> dict[tuple[str, str], tuple[set[str], str]]:
    """(模块短名, 处理函数名) → (沿调用链到达的门与锁, HTTP 方法)。只收经统一门
    的写端点。"""
    out: dict[tuple[str, str], tuple[set[str], str]] = {}
    for mod, info in modules.items():
        for method, fn in info["endpoints"]:
            hit = reach(modules, mod, fn)
            if hit & GATES:
                out[(_short(mod), fn.name)] = (hit, method)
    return out


#: 尚未接入锁内重验的写端点:模块短名 → 处理函数名。接入一处删一行。
UNLOCKED: dict[str, set[str]] = {
    "account_combos": {"create_account_combo", "update_account_combo",
                       "set_default_account_combo", "delete_account_combo"},
    "adaptations": {"open_carry_batch", "create_op", "apply_op", "skip_op",
                    "patch_op", "rollback_batch"},
    "asset_packages": {"restore_asset_bundle"},
    "integration": {"create_task", "patch_task", "delete_task", "platformize_task",
                    "transfer_task", "run_task", "fork_task", "subscribe_task",
                    "unsubscribe_task", "pause_my_subscription",
                    "resume_my_subscription"},
    "project_credentials": {"create_project_credential",
                            "set_default_project_credential",
                            "patch_project_credential",
                            "delete_project_credential",
                            "test_project_credential"},
    "project_promotions": {"create_promotion", "approve_promotion",
                           "reject_promotion"},
    "project_scoped": {"create_project_scenario", "import_project_scenario",
                       "copy_project_scenario", "execute_project_scenario",
                       "create_project_suite", "put_project_carry_defaults",
                       "put_project_carry_bindings",
                       "put_project_carry_instance_bindings",
                       "create_project_integration_task",
                       "create_project_report_definition",
                       "put_project_report_definition",
                       "delete_project_report_definition"},
    "project_tokens": {"create_project_token", "renew_project_token",
                       "regenerate_project_token", "put_project_token_scope",
                       "put_project_token_callback",
                       "rotate_project_token_secret", "revoke_project_token",
                       "rebind_holder", "accept_holder", "decline_holder"},
    "scenario_import": {"import_scenario"},
    "scenarios": {"create_scenario"},
    "suites": {"create_suite"},
}

#: 以写方法暴露、实际纯读的端点:(模块短名, 处理函数名) → 为什么不锁。
READ_LIKE: dict[tuple[str, str], str] = {
    ("account_combos", "probe_account_combo_context"): "账户组合的上下文探针:纯读",
    ("integration", "subscription_preview"): "订阅确认前的预览:纯读",
    ("project_promotions", "analyze"): "析出分析:发起加入前的预览,不落库",
    ("project_scoped", "import_project_scenario_precheck"): "导入预检:纯读",
}


def test_every_write_endpoint_through_the_gate_reverifies_inside_the_lock():
    """经统一门的写端点:要么沿调用链到达锁,要么在 ``UNLOCKED`` / ``READ_LIKE``
    里登记过。"""
    gated = _gated_writes(MODULES)
    locked = {k for k, (hit, _m) in gated.items() if LOCK in hit}
    # 守卫自检:确实扫到了 —— 项目面九个写端点与执行配置的项目路径都带锁
    assert {"patch_project", "remove_member", "archive_project"} <= {
        name for _mod, name in locked}
    assert sum(1 for mod, _n in locked if mod == "exec_configs") == 4
    missing = sorted(
        f"{mod}.{name}" for (mod, name), (hit, _m) in gated.items()
        if LOCK not in hit and name not in UNLOCKED.get(mod, set())
        and (mod, name) not in READ_LIKE)
    assert not missing, (
        "经统一门的写端点没有锁内重验(改走 authz.gates.require_project_write / "
        f"require_qualified_write,或在写点自己调 lock_project_write):{missing}")


def test_unlocked_list_only_shrinks():
    """``UNLOCKED`` 只减不增:接入之后忘删、端点改名留下的死条目都红。"""
    gated = _gated_writes(MODULES)
    stale = sorted(
        f"{mod}.{name}" for mod, names in UNLOCKED.items() for name in names
        if (mod, name) not in gated or LOCK in gated[(mod, name)][0]
        or (mod, name) in READ_LIKE)
    assert not stale, f"UNLOCKED 里有已接入 / 已不存在的条目(接入后请删):{stale}"


def test_read_like_entries_are_still_read_only_and_unlocked():
    """``READ_LIKE`` 的条目必须还存在、仍经统一门、仍未接锁(接了锁说明它不再是
    纯读,豁免失效,要挪出这张表)。"""
    gated = _gated_writes(MODULES)
    bad = sorted(
        f"{mod}.{name}" for mod, name in READ_LIKE
        if (mod, name) not in gated or LOCK in gated[(mod, name)][0])
    assert not bad, f"READ_LIKE 里的失效条目:{bad}"


# ── 守卫自检 ─────────────────────────────────────────────────────────

_C1 = '''
from ..authz.gates import require_project, lock_project_write, require_qualified_write


async def core_locked():
    await require_project(db, u, pid, "content.create")
    await lock_project_write(db, u, p, "content.create")


async def core_gate_only():
    await require_project(db, u, pid, "content.create")
'''

_A1 = '''
from .c import core_locked as _g
from ..authz.gates import require_project, require_project_write

@router.post("/locked")
async def ep_via_helper():
    return await _g()

@router.post("/entry")
async def ep_via_entry():
    return await require_project_write(db, u, pid, "content.create")

@router.post("/gate-only")
async def ep_gate_only():
    await require_project(db, u, pid, "content.create")

@router.get("/read")
async def ep_read():
    await require_project(db, u, pid, "project.read")
'''

_A2 = '''
from .c import core_locked as _g
from .c import core_gate_only as _g      # 模块级:最后一个赢(故意写错的样子)

@router.post("/one")
async def ep_one():
    from .c import core_locked as _g     # 函数内导入:各归各的
    return await _g()

@router.post("/two")
async def ep_two():
    from .c import core_gate_only as _g
    return await _g()

@router.post("/three")
async def ep_via_module_alias():
    import app.zz.c as cmod
    return await cmod.core_locked()

@router.post("/four")
async def ep_qualified_write():
    return await require_qualified_write(db, u, pid, "promotion.approve")
'''


def _sandbox():
    return {"app.zz.a": parse_module("app.zz.a", _A1),
            "app.zz.b": parse_module("app.zz.b", _A2),
            "app.zz.c": parse_module("app.zz.c", _C1)}


def _endpoint(modules: dict, mod: str, name: str):
    return next(fn for _m, fn in modules[mod]["endpoints"] if fn.name == name)


def test_self_check_engine_sees_lock_through_helpers_entries_and_scoped_imports():
    mods = _sandbox()
    assert reach(mods, "app.zz.a", _endpoint(mods, "app.zz.a", "ep_via_helper")) == {
        "require_project", LOCK}
    assert reach(mods, "app.zz.a", _endpoint(mods, "app.zz.a", "ep_via_entry")) == {
        "require_project", LOCK}
    assert reach(mods, "app.zz.b", _endpoint(mods, "app.zz.b", "ep_one")) == {
        "require_project", LOCK}
    assert reach(mods, "app.zz.b", _endpoint(mods, "app.zz.b", "ep_via_module_alias")) == {
        "require_project", LOCK}
    assert reach(mods, "app.zz.b",
                 _endpoint(mods, "app.zz.b", "ep_qualified_write")) == {
        "require_qualified", LOCK}


def test_self_check_engine_does_not_invent_a_lock():
    """只过门、不接锁的端点不会被算成已接入 —— 包括那个「模块级同名别名被
    最后一个覆盖」的形状:``ep_two`` 走的是只过门的核心函数。"""
    mods = _sandbox()
    assert reach(mods, "app.zz.a", _endpoint(mods, "app.zz.a", "ep_gate_only")) == {
        "require_project"}
    assert reach(mods, "app.zz.b", _endpoint(mods, "app.zz.b", "ep_two")) == {
        "require_project"}
    # GET 端点不在写端点之列,即使它调了门
    names = {n for _m, n in _gated_writes(mods)}
    assert "ep_read" not in names
    assert {"ep_via_helper", "ep_gate_only", "ep_two", "ep_qualified_write"} <= names
