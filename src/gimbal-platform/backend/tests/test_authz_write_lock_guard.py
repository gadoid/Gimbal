"""写点锁内重验的静态守卫(授权体系实现方案 §4.3「写点的并发保护」)。

经统一门的**写**端点(PATCH / POST / PUT / DELETE)必须在锁内重验角色与状态:
锁外的判定只是预检,写点的授权以锁内重读的为准(R3-7 / P1-7 / P2-5)。接入
方式两种 —— 走 ``authz.gates.require_project_write`` / ``require_qualified_write``
(过门之后立刻锁),或在处理函数自己调 ``lock_project_write``。

两条规则,合起来才完整:

1. **链上要有锁**。判定沿调用链走:薄路由把活委托给核心函数,门与锁可能在
   好几层之外、在别的模块里。函数内的导入按各自的作用域解析 —— 同一个别名
   ``_g`` 在不同函数里指向不同的核心函数,按模块级映射解析会走错(本守卫的
   第一版就这样漏判过执行配置的四个写端点)。
2. **每条过了门的路径都要跟上锁**。链上出现过锁不算数:同一个辅助函数里
   一个分支带锁、另一个分支只过门,或者按布尔形参分叉读写门
   (``if write: lock``),都会让只过门的那一侧被算成带锁。所以按路径看每个
   被算成带锁的写端点:它的出口状态里不许有「过了门没上锁」,也不许在这种
   状态下直接写库(提交 / 落库)。这就是读写门要拆成两个函数、不加 lock 形参
   的原因。

规则 2 的口径(按路径的出口摘要;每个函数的摘要 = 它的出口状态集合):

* 出口 = ``return`` 与顺序走完;``raise`` 不算 —— 异常退出其后没有写。
* 过了门(裸门,或只过门的被调函数)之后没再上锁就返回,是「过了门没上锁」;
  锁是粘性的,上了锁之后的调用不把它降级。
* 调用 = 顺序复合:当前各路径的状态 × 被调函数的各出口。出口只有「没过门」
  与「持锁」的被调函数是自带门与锁的写核心 —— 它自己保证过门就上锁,调用
  之后视为持锁,调用方之前的读步骤不单独算(项目薄路由先过读门核对行归属、
  再委托写核心,就是这个形状)。
* 看不见的:被调函数内部提交再写(提交即释放锁;fork 那种中途提交的靠显式
  再锁一次与运行时专项),``db.execute(update(...) / delete(...)`` 这类不按
  方法名认的写。

三张清单:

* ``UNLOCKED``:尚未接入锁内重验的写端点(规则 1)。只减不增:接入一处删一行;
  新出现的未接入端点、清里留着已接入的条目,都红。
* ``UNLOCKED_PATHS``:被算成带锁、但仍有「过了门没上锁」路径的写端点(规则
  2)。每条都是一个已知的缺口,登记是为了让它显眼;只减不增。
* ``READ_LIKE``:以写方法暴露、实际纯读的端点(预览 / 探针 / 预检),不锁。

守卫自检:两种引擎的每种识别形状配「命中 / 不命中」样例,样例是本文件里的
字符串,落在合成模块上,不碰被扫目录。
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

#: 出口状态:没过门 / 过了门没上锁 / 过了门并持锁(锁是粘性的)
_FRESH, _PASSED, _HELD = "fresh", "passed", "held"
_ONLY_FRESH = frozenset({_FRESH})
_ONLY_HELD = frozenset({_HELD})
#: 会话的写操作(提交 / 落库):在「过了门没上锁」的状态下出现,就是写点没在锁内
_WRITE_OPS = frozenset({"commit", "flush", "add", "add_all", "delete", "merge"})
_SESSIONS = frozenset({"db", "session", "sess", "tx", "conn", "async_session"})
_TRY = (ast.Try, getattr(ast, "TryStar", ast.Try))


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


def _callee(modules: dict, mod: str, func, call) -> tuple[str, object] | None:
    """一个调用节点解析到的 app 内 (模块, 函数):``fn(...)`` 按调用名,
    ``xmod.fn(...)`` 按模块别名;解析不到(标准库 / 第三方 / 对象的方法)是 None。"""
    fn = call.func
    if isinstance(fn, ast.Attribute):
        if not isinstance(fn.value, ast.Name):
            return None
        info = modules[mod]
        alias = (info["local"].get(func.name, {}).get(fn.value.id)
                 or info["imports"].get(fn.value.id))
        return _def_in(modules, f"{alias}.{fn.attr}") if alias else None
    if isinstance(fn, ast.Name):
        return _target(modules, mod, func, fn.id)
    return None


def reach(modules: dict, mod: str, func) -> set[str]:
    """规则 1:从 (模块, 函数) 出发、沿调用链能到达的门与锁的调用名。"""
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


def _seq(states: frozenset, effect: frozenset) -> frozenset:
    """顺序复合:当前各路径的状态 × 这一步的效果(被调函数的出口集合)。"""
    out = set()
    for s in states:
        for e in effect:
            if e == _FRESH:
                out.add(s)
            elif e == _HELD or s == _HELD:
                out.add(_HELD)
            else:
                out.add(_PASSED)
    return frozenset(out)


def _calls(node):
    """先序遍历一个表达式里的调用,不进 lambda。"""
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, ast.Lambda):
            continue
        if isinstance(n, ast.Call):
            yield n
        stack.extend(reversed(list(ast.iter_child_nodes(n))))


class _Flow:
    """规则 2 的引擎:按路径看一个函数 —— 出口状态集合,以及有没有在
    「过了门没上锁」的状态下直接写库。"""

    def __init__(self, modules: dict):
        self.modules = modules
        self.exits: dict[tuple, frozenset] = {}
        self.dirty: dict[tuple, bool] = {}
        self._prev: dict[tuple, frozenset] = {}     # 上一轮的值(递归环用它)
        self._prev_dirty: dict[tuple, bool] = {}
        self._stack: list[tuple] = []

    def of(self, mod: str, func) -> frozenset:
        key = (mod, func.name, func.lineno)
        if key in self.exits:
            return self.exits[key]
        if key in self._stack:                      # 递归环:先按上一轮的值
            return self._prev.get(key, _ONLY_FRESH)
        self._stack.append(key)
        out: set = set()
        try:
            last = self._block(func.body, _ONLY_FRESH, mod, func, out)
        finally:
            self._stack.pop()
        self.exits[key] = last | frozenset(out)     # 顺序走完也是一个出口
        return self.exits[key]

    def _effect(self, key: tuple) -> frozenset:
        """被调函数的效果 = 它的出口集合;它自己有「过了门没上锁就写」的路径时,
        把那条路径算成「过了门没上锁」的出口。"""
        found = self.exits.get(key) or self._prev.get(key, _ONLY_FRESH)
        if self.dirty.get(key, self._prev_dirty.get(key, False)):
            return found | {_PASSED}
        return found

    def _call(self, call, states: frozenset, mod: str, func) -> frozenset:
        fn = call.func
        name = (fn.attr if isinstance(fn, ast.Attribute)
                else fn.id if isinstance(fn, ast.Name) else None)
        if name == LOCK or name in WRITE_ENTRIES:
            return _seq(states, {_HELD})
        if name in GATES:                           # 裸门:已持锁的话锁还在
            return _seq(states, {_PASSED})
        found = _callee(self.modules, mod, func, call)
        if found is None:
            return states
        effect = self._effect((found[0], found[1].name, found[1].lineno))
        if effect == _ONLY_FRESH:
            return states                           # 不过门的被调函数:状态照旧
        if _PASSED not in effect:
            # 自带门与锁的写核心(出口只有「没过门」与「持锁」):调用之后视为持锁
            return _ONLY_HELD if states else states
        return _seq(states, effect)

    def _expr(self, node, states: frozenset, mod: str, func) -> frozenset:
        for call in _calls(node):
            fn = call.func
            if (_PASSED in states and isinstance(fn, ast.Attribute)
                    and fn.attr in _WRITE_OPS and isinstance(fn.value, ast.Name)
                    and fn.value.id in _SESSIONS):
                self.dirty[(mod, func.name, func.lineno)] = True
            states = self._call(call, states, mod, func)
        return states

    def _block(self, stmts, states, mod, func, out, touched=None) -> frozenset:
        for stmt in stmts:
            if touched is not None:
                touched |= states                  # 异常可能发生在任何一条语句之前
            states = self._stmt(stmt, states, mod, func, out)
        return states

    def _stmt(self, node, states, mod, func, out) -> frozenset:
        if isinstance(node, ast.Return):
            if node.value is not None:
                states = self._expr(node.value, states, mod, func)
            out |= states
            return frozenset()                     # 这条路径到此为止
        if isinstance(node, ast.Raise):
            return frozenset()                     # 异常退出:其后没有写
        if isinstance(node, ast.If):
            states = self._expr(node.test, states, mod, func)
            return (self._block(node.body, states, mod, func, out)
                    | self._block(node.orelse, states, mod, func, out))
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            states = self._expr(getattr(node, "test", None) or node.iter,
                                states, mod, func)
            first = states | self._block(node.body, states, mod, func, out)
            again = self._block(node.body, first, mod, func, out)   # 第二轮起
            return states | self._block(node.orelse, again, mod, func, out)
        if isinstance(node, _TRY):
            inner: set = set()
            after = self._block(node.body, states, mod, func, out, inner)
            merged = after
            for handler in node.handlers:
                merged = merged | self._block(
                    handler.body, frozenset(inner) | after, mod, func, out)
            merged = merged | self._block(node.orelse, after, mod, func, out)
            return self._block(node.finalbody, merged, mod, func, out)
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                states = self._expr(item.context_expr, states, mod, func)
            return self._block(node.body, states, mod, func, out)
        if isinstance(node, getattr(ast, "Match", ())):
            states = self._expr(node.subject, states, mod, func)
            merged = frozenset()
            for case in node.cases:
                guard = (self._expr(case.guard, states, mod, func)
                         if case.guard else states)
                merged = merged | self._block(case.body, guard, mod, func, out)
            return merged
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return states                           # 嵌套定义:调用时才执行
        return self._expr(node, states, mod, func)


def flow(modules: dict) -> tuple[dict, dict]:
    """全部函数的出口摘要(规则 2)。递归环先按上一轮的值算,算到不再变为止;
    算不完就报错 —— 宁可守卫红,不给一个没收敛的结果。"""
    f = _Flow(modules)
    funcs = [(m, fn) for m, info in modules.items() for fn in info["defs"].values()]
    for _pass in range(len(funcs) + 1):
        f._prev, f.exits = f.exits, {}
        f._prev_dirty, f.dirty = f.dirty, {}
        for m, fn in funcs:
            f.of(m, fn)
        if f.exits == f._prev and f.dirty == f._prev_dirty:
            return f.exits, f.dirty
    raise AssertionError("出口摘要没有收敛(调用图里有环让状态来回变)")


FLOW, DIRTY = flow(MODULES)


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


def _half_locked(modules: dict | None = None) -> list[str]:
    """规则 2 抓到的:被算成带锁、但有「过了门没上锁」路径的写端点
    (模块短名.处理函数名)。"""
    modules = modules if modules is not None else MODULES
    exits, dirty = ((FLOW, DIRTY) if modules is MODULES else flow(modules))
    out = []
    for (mod, name), (hit, _method) in _gated_writes(modules).items():
        if LOCK not in hit:
            continue
        full = next(m for m in modules if _short(m) == mod)
        key = (full, name, modules[full]["defs"][name].lineno)
        if _PASSED in exits[key] or dirty.get(key):
            out.append(f"{mod}.{name}")
    return sorted(out)


#: 尚未接入锁内重验的写端点:模块短名 → 处理函数名。接入一处删一行。
#: (写点锁内重验第二步:project_scoped 的薄路由与创建门薄壳;第三步:集成模板)
UNLOCKED: dict[str, set[str]] = {
    "account_combos": {"update_account_combo", "set_default_account_combo",
                       "delete_account_combo"},
    "adaptations": {"open_carry_batch", "create_op", "apply_op", "skip_op",
                    "patch_op", "rollback_batch"},
    "project_credentials": {"create_project_credential",
                            "set_default_project_credential",
                            "patch_project_credential",
                            "delete_project_credential",
                            "test_project_credential"},
    "project_promotions": {"create_promotion", "approve_promotion",
                           "reject_promotion"},
    "project_tokens": {"create_project_token", "renew_project_token",
                       "regenerate_project_token", "put_project_token_scope",
                       "put_project_token_callback",
                       "rotate_project_token_secret", "revoke_project_token",
                       "rebind_holder", "accept_holder", "decline_holder"},
}

#: 被算成带锁、但仍有「过了门没上锁」路径的写端点:(模块短名, 处理函数名) →
#: 为什么留着。每条都是一个已知的缺口,登记是为了让它显眼;补上之后删一行。
UNLOCKED_PATHS: dict[tuple[str, str], str] = {
    ("integration", "unsubscribe_task"): (
        "公共模板上不过写门:表 C 的 integration.subscription.manage 在公共库那一格"
        "是「—」,而模板由私有转公开时既有订阅行留着,持有人仍可退掉自己那行 ——"
        "这条路只凭可见性(读门),不上锁。删的是调用者自己的订阅行。"
        "表 C 是否把这一格改成 row,待定(台账 3.65 决定 ⑥)"),
}

#: 以写方法暴露、实际纯读的端点:(模块短名, 处理函数名) → 为什么不锁。
READ_LIKE: dict[tuple[str, str], str] = {
    ("account_combos", "probe_account_combo_context"): "账户组合的上下文探针:纯读",
    ("integration", "subscription_preview"): "订阅确认前的预览:纯读",
    ("project_promotions", "analyze"): "析出分析:发起加入前的预览,不落库",
    ("project_scoped", "import_project_scenario_precheck"): "导入预检:纯读",
}


def test_every_write_endpoint_through_the_gate_reverifies_inside_the_lock():
    """规则 1:经统一门的写端点,要么沿调用链到达锁,要么在 ``UNLOCKED`` /
    ``READ_LIKE`` 里登记过。"""
    gated = _gated_writes(MODULES)
    locked = {k for k, (hit, _m) in gated.items() if LOCK in hit}
    # 守卫自检:确实扫到了 —— 项目面九个写端点与执行配置的项目路径都带锁;
    # 项目薄路由的写端点(场景新建 / carry 默认值 / 报告定义删除)也带锁
    assert {"patch_project", "remove_member", "archive_project",
            "create_project_scenario", "put_project_carry_defaults",
            "delete_project_report_definition"} <= {name for _mod, name in locked}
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


def test_locked_write_endpoints_hold_the_lock_on_every_path():
    """规则 2:链上出现过锁不算数 —— 每条过了门的路径都要跟上锁。同一个辅助
    函数里一个分支带锁、另一个分支只过门,或者按布尔形参分叉读写门,都在这里
    红:把读 / 写拆成两个函数,各走各的门。已知缺口在 ``UNLOCKED_PATHS`` 登记。"""
    bad = [name for name in _half_locked()
           if tuple(name.split(".")) not in UNLOCKED_PATHS]
    assert not bad, (
        "被算成带锁的写端点仍有「过了门没上锁」的路径(半锁的辅助函数 / 按形参"
        f"分叉的读写门;拆成读写两个函数,或走 require_project_write):{bad}")


def test_unlocked_paths_only_shrinks():
    """``UNLOCKED_PATHS`` 只减不增:缺口补上之后忘删、端点改名留下的死条目都红。"""
    live = set(_half_locked())
    stale = sorted(f"{mod}.{name}" for mod, name in UNLOCKED_PATHS
                   if f"{mod}.{name}" not in live)
    assert not stale, f"UNLOCKED_PATHS 里有已经不成立的条目(补上之后请删):{stale}"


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

#: 规则 2 的样例:半锁的四种形状,与四种合规的形状
_D1 = '''
from ..authz.gates import require_project, require_project_write, lock_project_write

async def read_step():
    return await require_project(db, u, pid, "project.read")

async def half_locked(shrink):
    if shrink:
        return await require_project_write(db, u, pid, "content.write")
    return await require_project(db, u, pid, "content.write")

async def via_flag(write):
    await require_project(db, u, pid, "content.write")
    if write:
        await lock_project_write(db, u, p, "content.write")

async def gate_then_lock():
    await require_project(db, u, pid, "content.write")
    await lock_project_write(db, u, p, "content.write")

async def core_write(own):
    if own:
        return row                        # 个人行:不过门
    await require_project_write(db, u, pid, "content.write")
    await db.commit()
    return row

async def plain_write():
    await db.commit()                     # 没有门,也没有锁
    return row

@router.post("/half")
async def ep_half():
    return await half_locked(True)

@router.post("/flag")
async def ep_flag():
    await via_flag(write=True)

@router.post("/read-then-write")
async def ep_read_then_write():
    await read_step()
    return await require_project_write(db, u, pid, "content.write")

@router.post("/straight")
async def ep_straight():
    await gate_then_lock()

@router.post("/delegating")
async def ep_delegating():
    await read_step()
    return await core_write(True)

@router.post("/unprotected")
async def ep_unprotected():
    await read_step()
    return await plain_write()

@router.post("/early-return")
async def ep_early_return():
    if not rows:
        return []
    await require_project_write(db, u, pid, "content.write")
    return rows

@router.post("/commit-then-raise")
async def ep_commit_then_raise():
    await require_project(db, u, pid, "content.write")
    await db.commit()
    raise HTTPException(409)
'''


def _sandbox():
    return {"app.zz.a": parse_module("app.zz.a", _A1),
            "app.zz.b": parse_module("app.zz.b", _A2),
            "app.zz.c": parse_module("app.zz.c", _C1),
            "app.zz.d": parse_module("app.zz.d", _D1)}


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
    """规则 1 只看链上有没有锁:只过门、不接锁的端点不会被算成已接入 ——
    包括那个「模块级同名别名被最后一个覆盖」的形状:``ep_two`` 走的是只过门的
    核心函数。GET 端点不在写端点之列,即使它调了门。"""
    mods = _sandbox()
    assert reach(mods, "app.zz.a", _endpoint(mods, "app.zz.a", "ep_gate_only")) == {
        "require_project"}
    assert reach(mods, "app.zz.b", _endpoint(mods, "app.zz.b", "ep_two")) == {
        "require_project"}
    names = {n for _m, n in _gated_writes(mods)}
    assert "ep_read" not in names
    assert {"ep_via_helper", "ep_gate_only", "ep_two", "ep_qualified_write"} <= names


def test_self_check_flow_sees_half_locked_paths_and_accepts_protected_ones():
    """规则 2 分得清:同一个函数里一个分支带锁另一个只过门、按布尔形参分叉
    (实参传的是 True 也一样红 —— 静态分析不看实参)、读步骤之后调用不带门的
    写函数、过了门没上锁就提交(之后抛异常、没有出口,也算);而读步骤之后
    紧跟写门、直线式门后锁、没过门的早返回、读步骤之后调用自带门与锁的写核心
    (个人行那条路不过门),都算合规。"""
    mods = _sandbox()
    exits, dirty = flow(mods)

    def of(name):
        fn = mods["app.zz.d"]["defs"][name]
        key = ("app.zz.d", name, fn.lineno)
        return exits[key], dirty.get(key, False)

    assert _PASSED in of("ep_half")[0]
    assert _PASSED in of("ep_flag")[0]
    assert of("ep_unprotected") == ({_PASSED}, False)
    assert of("ep_commit_then_raise") == (frozenset(), True)
    assert of("ep_read_then_write") == ({_HELD}, False)
    assert of("ep_straight") == ({_HELD}, False)
    assert of("ep_early_return") == ({_FRESH, _HELD}, False)
    assert of("ep_delegating") == ({_HELD}, False)
    # 规则 2 只看规则 1 已经算成带锁的端点:样例里链上有锁、路径却没锁的
    # 是那两个半锁的(ep_unprotected / ep_commit_then_raise 链上没有锁,
    # 归规则 1 管);其余带锁的样例路径上都持锁
    assert set(_half_locked(mods)) == {"d.ep_half", "d.ep_flag"}
