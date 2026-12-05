"""清理包 n · 审计与通知词表一致性(对代码求值,不钉手写清单)。

AST 遍历 app/ 全部源码的发射点,与词表逐项对账:

* 审计 —— services/audit.py 的 record / record_inbound 的调用、把 action
  原样转交给它们的包装函数的调用、直接构造 AuditLog 行;
* 通知 —— create_notification 的 type_ 实参、转交 type_ 的包装函数的调用、
  直接构造 / INSERT Notification 行。

断言三件事:发射的每个动作 / 类型都在词表里(修前审计 19 个、通知 7 个
发射未登记);词表里每一项都有发射点,或在 AUDIT_ACTIONS_LEGACY 里显式
标了 legacy(修前审计 2 个登记未发射);发射实参必须静态求得出 —— 求不出、
发射函数被起别名当值传,一律判失败,不留「动态值免检」的口子。

词表从源码字面量取(不 import 被测模块);运行期口径另由接口用例钉住:
管理端 actions 列表 = 审计词表、偏好 PUT 与创建期过滤认得每一个已登记
类型。扫描器自带样例自检(TestScannerSelfCheck):空扫或漏形状先在那里
红。原始 SQL 写这两张表、execute(stmt, rows) 批量实参不在跟踪范围。
"""
from __future__ import annotations

import ast
import functools
import textwrap
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
APP_DIR = BACKEND_DIR / "app"
AUDIT, NOTIFICATION = "audit", "notification"

_Scope = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class _Ref:
    """全限定引用;attr 为 None 表示模块本身。"""

    module: str
    attr: str | None = None


@dataclass(frozen=True)
class Emit:
    """一个发射点;file 相对 backend/。"""

    kind: str
    value: str
    file: str
    line: int


class _Unresolved(Exception):
    """发射实参静态求不出(动态值 / 跟不上的调用形状)。"""


class _Forwarded(Exception):
    """发射实参是所在函数的形参:该函数是包装,要到它的调用点取值。"""

    def __init__(self, owner: ast.FunctionDef | ast.AsyncFunctionDef,
                 param: str):
        super().__init__(f"{owner.name}({param})")
        self.owner = owner
        self.param = param


_DYNAMIC = object()    # 绑定到非常量的右值(循环变量 / 调用结果 / 嵌套 def)
_AMBIGUOUS = object()  # 同一个本地名绑到了不同来源

_AUDIT_ROW = _Ref("app.models.permission", "AuditLog")
_NOTIFY_ROW = _Ref("app.models.permission", "Notification")
_ROWS = (_AUDIT_ROW, _NOTIFY_ROW)

# 发射面:被调方 → (面, 取值形参名, 形参位序;None = 只按关键字取)。前三项
# 是发射函数,后两项是绕过它们直接构造行
_FACES: dict[_Ref, tuple[str, str, int | None]] = {
    _Ref("app.services.audit", "record"): (AUDIT, "action", None),
    _Ref("app.services.audit", "record_inbound"): (AUDIT, "action", 2),
    _Ref("app.services.notifications", "create_notification"):
        (NOTIFICATION, "type_", None),
    _AUDIT_ROW: (AUDIT, "action", None),
    _NOTIFY_ROW: (NOTIFICATION, "type", None),
}
_EMIT_FUNCS = frozenset({"record", "record_inbound", "create_notification"})


def _walk(root: ast.AST) -> Iterator[tuple[ast.AST, _Scope | None]]:
    """先序遍历,沿途给出每个节点最近的外层作用域(模块层为 None)。"""
    stack = [(root, None)]
    while stack:
        node, scope = stack.pop()
        yield node, scope
        inner = node if isinstance(node, _SCOPES) else scope
        stack.extend((child, inner) for child in ast.iter_child_nodes(node))


def _last_name(func: ast.expr) -> str | None:
    """被调方的末段名:a.b.c(...) → c;其余形状 None。"""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _bound_names(target: ast.expr) -> Iterator[str]:
    """赋值目标绑定的本地名;a, b = ... 与 *rest 逐个展开。"""
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            yield from _bound_names(elt)
    elif isinstance(target, ast.Starred):
        yield from _bound_names(target.value)


def _argument(call: ast.Call, param: str,
              index: int | None) -> ast.expr | None:
    """调用里传给形参 ``param`` 的实参节点;没传返回 None(用默认值)。"""
    for keyword in call.keywords:
        if keyword.arg == param:
            return keyword.value
        if keyword.arg is None:
            raise _Unresolved("**kwargs 展开的实参取不到")
    if index is None or len(call.args) <= index:
        return None
    if any(isinstance(a, ast.Starred) for a in call.args[:index + 1]):
        raise _Unresolved("*args 展开的实参取不到")
    return call.args[index]


def _default(owner, param: str, index: int | None) -> ast.expr:
    """包装函数 ``owner`` 的形参 ``param`` 的默认值节点;没有则判失败。"""
    args = owner.args
    if index is None:    # 仅关键字形参:kw_defaults 与 kwonlyargs 对齐
        names = [a.arg for a in args.kwonlyargs]
        default = args.kw_defaults[names.index(param)]
    else:                # 位置形参:defaults 对齐位置形参的末尾一段
        positional = args.posonlyargs + args.args
        first = len(positional) - len(args.defaults)
        default = args.defaults[index - first] if index >= first else None
    if default is None:
        raise _Unresolved(
            f"调用 {owner.name}() 没传 {param},而它没有默认值")
    return default


class _AppSource:
    """app/ 全部模块的 AST 与名字绑定表 —— 只解析源码,不 import 被扫包。"""

    def __init__(self, root: Path) -> None:
        self.trees: dict[str, ast.Module] = {}
        self.files: dict[str, str] = {}      # 模块 → 相对 backend 的路径
        self.pkg_inits: set[str] = set()
        # 按被调方末段名索引的全部调用:名 → [(模块, 作用域, Call)]
        self.calls: dict[str, list[tuple[str, _Scope | None, ast.Call]]] = (
            defaultdict(list))
        # 名字像发射函数、却没被当被调方的 Name / Attribute
        # (起别名、当回调传)
        self.uncalled: list[tuple[str, _Scope | None, ast.expr]] = []
        self._callees: set[int] = set()
        # 名字表:(模块, 本地名) → (来源模块, 来源名)。导入不分作用域登记,
        # 同名不同来源记 _AMBIGUOUS(当作解析不出);模块级 def 的名字同表
        self._names: dict[tuple[str, str], object] = {}
        self._reexports: dict[tuple[str, str], tuple[str, str]] = {}
        # 赋值:(模块, 作用域, 本地名) → 绑定它的右值
        self._values: dict[tuple[str, _Scope | None, str], list[object]] = (
            defaultdict(list))
        self._params: dict[_Scope, frozenset[str]] = {}
        self._outer: dict[_Scope, _Scope | None] = {}
        for path in sorted(root.rglob("*.py")):
            self._load(root, path)

    def _load(self, root: Path, path: Path) -> None:
        parts = list(path.relative_to(root.parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
            self.pkg_inits.add(".".join(parts))
        module = ".".join(parts)
        tree = ast.parse(path.read_bytes(), filename=str(path))
        self.trees[module] = tree
        self.files[module] = path.relative_to(root.parent).as_posix()
        for node, scope in _walk(tree):
            if isinstance(node, _SCOPES):
                self._outer[node] = scope
            handler = _HANDLERS.get(type(node))
            if handler is not None:
                getattr(self, handler)(module, scope, node)

    # ── 建表(遍历回调)────────────────────────────────────────────

    def _on_import_from(self, module: str, scope,
                        node: ast.ImportFrom) -> None:
        if node.level == 0:
            base = node.module or ""
        else:
            # 相对导入的基准是所在包;包 __init__ 自己就是那个包,不再上溯
            parts = module.split(".")
            if module not in self.pkg_inits:
                parts.pop()
            base = ".".join(parts[:len(parts) - (node.level - 1)])
            if node.module:
                base = f"{base}.{node.module}" if base else node.module
        for alias in node.names:
            if alias.name != "*":
                self._bind(module, scope, alias.asname or alias.name,
                           (base, alias.name), reexport=True)

    def _on_import(self, module: str, scope, node: ast.Import) -> None:
        for alias in node.names:
            # import a.b 绑定顶层名 a;import a.b as x 绑定整个 a.b
            target = alias.name if alias.asname else alias.name.split(".")[0]
            self._bind(module, scope, alias.asname or target, ("", target),
                       reexport=True)

    def _bind(self, module: str, scope, local: str,
              target: tuple[str, str], *, reexport: bool = False) -> None:
        key = (module, local)
        if self._names.setdefault(key, target) != target:
            self._names[key] = _AMBIGUOUS
        if reexport and scope is None:   # 模块级导入才是再导出
            self._reexports.setdefault(key, target)

    def _on_def(self, module: str, scope, node) -> None:
        if not isinstance(node, ast.ClassDef):
            args = node.args
            names = [a.arg for a in (*args.posonlyargs, *args.args,
                                     *args.kwonlyargs)]
            self._params[node] = frozenset(
                names + [a.arg for a in (args.vararg, args.kwarg) if a])
        if isinstance(node, ast.Lambda):
            return
        if scope is None:   # 模块级 def:名字解析到本模块的同名属性
            self._bind(module, scope, node.name, (module, node.name))
        else:               # 嵌套 def:名字在,但跟不到它的调用点
            self._values[(module, scope, node.name)].append(_DYNAMIC)

    def _on_assign(self, module: str, scope, node: ast.Assign) -> None:
        for target in node.targets:
            # 解包赋值的每个名字取不到自己那一份右值
            whole = isinstance(target, ast.Name)
            for name in _bound_names(target):
                rhs = node.value if whole else _DYNAMIC
                self._values[(module, scope, name)].append(rhs)

    def _on_ann_assign(self, module: str, scope,
                       node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name) and node.value is not None:
            self._values[(module, scope, node.target.id)].append(node.value)

    def _on_named_expr(self, module: str, scope, node: ast.NamedExpr) -> None:
        self._values[(module, scope, node.target.id)].append(node.value)

    def _on_dynamic(self, module: str, scope, node) -> None:
        """右值取不到常量的绑定:增强赋值 / 循环目标 / with-as / except-as。"""
        target = getattr(node, _DYNAMIC_BINDINGS[type(node)])
        names = ([target] if isinstance(target, str)
                 else _bound_names(target) if target is not None else ())
        for name in names:
            self._values[(module, scope, name)].append(_DYNAMIC)

    def _on_call(self, module: str, scope, node: ast.Call) -> None:
        name = _last_name(node.func)
        if name is not None:
            self.calls[name].append((module, scope, node))
            self._callees.add(id(node.func))

    def _on_attribute(self, module: str, scope, node: ast.Attribute) -> None:
        if node.attr in _EMIT_FUNCS:
            self.uncalled.append((module, scope, node))

    def _on_name(self, module: str, scope, node: ast.Name) -> None:
        if node.id in _EMIT_FUNCS and isinstance(node.ctx, ast.Load):
            self.uncalled.append((module, scope, node))

    # ── 查表 ────────────────────────────────────────────────────

    def target(self, base: str, origin: str, _seen: tuple = ()) -> _Ref:
        """``base.origin`` 指向什么:模块级再导出跟到底,子模块归一成模块。"""
        key = (base, origin)
        reexport = self._reexports.get(key)
        if base and reexport is not None and key not in _seen:
            return self.target(*reexport, (*_seen, key))
        full = f"{base}.{origin}" if base else origin
        return _Ref(full) if full in self.trees else _Ref(base, origin)

    def name_ref(self, module: str, name: str) -> _Ref | None:
        """模块里 ``name`` 绑到的全限定引用;没绑定、绑到歧义都不算数。"""
        bound = self._names.get((module, name))
        if bound is None or bound is _AMBIGUOUS:
            return None
        return self.target(*bound)

    def expr_ref(self, module: str, scope,
                 expr: ast.expr) -> _Ref | None:
        """``f`` / ``pkg.mod.f`` 这类名字表达式的全限定引用;跟不上的为 None。"""
        if isinstance(expr, ast.Name):
            return self.name_ref(module, expr.id)
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            owner = self.name_ref(module, expr.value.id)
            if owner is not None and owner.attr is None:
                return self.target(owner.module, expr.attr)
        return None

    def is_parameter(self, name: str, scope) -> bool:
        while scope is not None:
            if name in self._params.get(scope, ()):
                return True
            scope = self._outer[scope]
        return False

    def in_class_with_method(self, scope, name: str) -> bool:
        """scope 外层最近的类里是否自己定义了同名方法(self.f() 是方法调用)。"""
        while scope is not None:
            if isinstance(scope, ast.ClassDef):
                return any(isinstance(n, _FUNCS) and n.name == name
                           for n in scope.body)
            scope = self._outer[scope]
        return False

    def value_of(self, arg: ast.expr, module: str, scope,
                 _seen: frozenset = frozenset()) -> set[str]:
        """发射实参能静态求出的全部字符串值;求不出抛 _Unresolved。"""
        if isinstance(arg, ast.Constant):
            if isinstance(arg.value, str):
                return {arg.value}
        elif isinstance(arg, ast.Name):
            return self._name_values(arg.id, module, scope, _seen)
        elif isinstance(arg, ast.JoinedStr):   # f"..." 各段都是常量才算得出
            parts = [self.value_of(v, module, scope, _seen) for v in arg.values]
            return {"".join(p) for p in product(*parts)}
        elif isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add):
            left = self.value_of(arg.left, module, scope, _seen)
            right = self.value_of(arg.right, module, scope, _seen)
            return {a + b for a in left for b in right}
        elif isinstance(arg, ast.IfExp):       # 三元:两支都算发射
            return (self.value_of(arg.body, module, scope, _seen)
                    | self.value_of(arg.orelse, module, scope, _seen))
        raise _Unresolved(f"{type(arg).__name__} 不是常量")

    def _name_values(self, name: str, module: str, scope,
                     seen: frozenset) -> set[str]:
        key = (module, id(scope), name)
        if key in seen:
            raise _Unresolved(f"{name} 自引用")
        seen = seen | {key}
        while scope is not None:   # 函数 / lambda / 类体:由内向外找第一层绑定
            param = name in self._params.get(scope, ())
            rhs = self._values.get((module, scope, name))
            if param and rhs:
                raise _Unresolved(f"{name} 既是形参又被重新赋值")
            if param:
                if not isinstance(scope, _DEFS):
                    raise _Unresolved(f"{name} 是 lambda 形参,跟不到调用点")
                raise _Forwarded(scope, name)
            if rhs:
                return self._rhs_values(rhs, module, scope, seen)
            scope = self._outer[scope]
        rhs = self._values.get((module, None, name))
        ref = self.name_ref(module, name)
        if rhs and ref is not None:
            raise _Unresolved(f"模块级 {name} 既导入又赋值")
        if rhs:
            return self._rhs_values(rhs, module, None, seen)
        if ref is not None and ref.attr is not None:   # 导入的常量:到来源模块取
            imported = self._values.get((ref.module, None, ref.attr), ())
            return self._rhs_values(imported, ref.module, None, seen)
        raise _Unresolved(f"{name} 没绑到常量")

    def _rhs_values(self, rhs: list[object], module: str, scope,
                    seen: frozenset) -> set[str]:
        if not rhs:
            raise _Unresolved("没有可取的常量绑定")
        out: set[str] = set()
        for node in rhs:
            if node is _DYNAMIC:
                raise _Unresolved(
                    "绑定到非常量(循环变量 / 调用结果 / 嵌套 def)")
            assert isinstance(node, ast.expr)   # 其余都是右值节点
            out |= self.value_of(node, module, scope, seen)
        return out


_HANDLERS: dict[type, str] = {
    ast.ImportFrom: "_on_import_from", ast.Import: "_on_import",
    ast.FunctionDef: "_on_def", ast.AsyncFunctionDef: "_on_def",
    ast.Lambda: "_on_def", ast.ClassDef: "_on_def",
    ast.Assign: "_on_assign", ast.AnnAssign: "_on_ann_assign",
    ast.NamedExpr: "_on_named_expr",
    ast.AugAssign: "_on_dynamic", ast.For: "_on_dynamic",
    ast.AsyncFor: "_on_dynamic", ast.withitem: "_on_dynamic",
    ast.ExceptHandler: "_on_dynamic",
    ast.Call: "_on_call", ast.Attribute: "_on_attribute", ast.Name: "_on_name",
}
# 右值取不到常量的绑定:节点类型 → 存放目标的属性名(except-as 是 str)
_DYNAMIC_BINDINGS: dict[type, str] = {
    ast.AugAssign: "target", ast.For: "target", ast.AsyncFor: "target",
    ast.withitem: "optional_vars", ast.ExceptHandler: "name",
}


def _scan(root: Path) -> tuple[list[Emit], list[str]]:
    """扫 ``root`` 下全部发射点 → (发射点, 跟不上的说明);后者非空即不成立。"""
    src = _AppSource(root)
    emits: list[Emit] = []
    unresolved: list[str] = []
    handled: set[int] = set()             # 每个调用点只按一条路径取值
    expanded: set[tuple[str, int]] = set()

    def fail(module: str, node: ast.AST, why: str) -> None:
        unresolved.append(f"{src.files[module]}:{node.lineno} {why}")

    def untrackable(module: str, scope, call: ast.Call, name: str) -> bool:
        """被调方解析不出,又不是 self.f() 这类方法调用 —— 可能是别名。

        self.f() 只有在所在类自己定义了 f 时才算方法调用:类里没有的
        self.f 只能是绑上去的函数,同样跟不到。
        """
        func = call.func
        if src.expr_ref(module, scope, func) is not None:
            return False
        return not (isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and src.is_parameter(func.value.id, scope)
                    and src.in_class_with_method(scope, name))

    def take(kind: str, arg: ast.expr, module: str, scope,
             site: ast.Call) -> None:
        try:
            for value in src.value_of(arg, module, scope):
                emits.append(Emit(kind, value, src.files[module], arg.lineno))
        except _Forwarded as fw:
            expand(kind, fw, module)
        except _Unresolved as e:
            fail(module, site, f"发射实参求不出:{e}")

    def expand(kind: str, fw: _Forwarded, module: str) -> None:
        """包装函数的每个调用点才是发射点:在那里取转交的实参。"""
        owner = fw.owner
        if (module, id(owner)) in expanded:
            return
        expanded.add((module, id(owner)))
        positional = [a.arg for a in (*owner.args.posonlyargs,
                                      *owner.args.args)]
        index = positional.index(fw.param) if fw.param in positional else None
        for caller, caller_scope, call in src.calls.get(owner.name, ()):
            if id(call) in handled:
                continue
            if src.expr_ref(caller, caller_scope, call.func) != _Ref(
                    module, owner.name):
                if untrackable(caller, caller_scope, call, owner.name):
                    fail(caller, call,
                         f"{owner.name}() 的被调方解析不出,可能是别名")
                continue
            handled.add(id(call))
            try:
                arg = _argument(call, fw.param, index)
                take(kind, arg or _default(owner, fw.param, index),
                     caller, caller_scope, call)
            except _Unresolved as e:
                fail(caller, call, str(e))

    for module, scope, expr in src.uncalled:
        if (id(expr) not in src._callees
                and src.expr_ref(module, scope, expr) in _FACES):
            fail(module, expr, "发射函数被起别名或当回调传递,扫描器跟不上")

    for name in sorted(_EMIT_FUNCS | {r.attr for r in _ROWS}):
        for module, scope, call in src.calls.get(name, ()):
            if id(call) in handled:
                continue
            face = _FACES.get(src.expr_ref(module, scope, call.func))
            if face is None:
                if untrackable(module, scope, call, name):
                    fail(module, call,
                         f"{name}() 的被调方解析不出,可能是别名")
                continue
            handled.add(id(call))
            kind, param, index = face
            try:
                arg = _argument(call, param, index)
            except _Unresolved as e:
                fail(module, call, str(e))
                continue
            if arg is None:
                fail(module, call, f"没传 {param}")
                continue
            take(kind, arg, module, scope, call)

    # 不经构造函数的 INSERT:insert(Model).values(col=...) —— 列值取自外层
    # .values 的关键字;.values([...]) 批量形态取不到,判失败
    values_of = {
        id(call.func.value): call
        for _, _, call in src.calls.get("values", ())
        if isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Call)
    }
    for name, entries in src.calls.items():
        if "insert" not in name.lower():
            continue
        for module, scope, call in entries:
            for passed in call.args:
                if isinstance(passed, ast.Starred):
                    continue
                ref = src.expr_ref(module, scope, passed)
                if ref not in _ROWS:
                    continue
                kind, column, _ = _FACES[ref]
                try:
                    arg = _argument(values_of.get(id(call), call),
                                    column, None)
                except _Unresolved as e:
                    fail(module, call, str(e))
                    continue
                if arg is None:
                    fail(module, call,
                         f"INSERT 没带 {column} 列(批量实参取不到)")
                    continue
                take(kind, arg, module, scope, call)
    return emits, unresolved


@functools.cache
def scan_emits() -> tuple[list[Emit], list[str]]:
    """扫 app/ 全部发射点;一次会话只扫一遍。"""
    return _scan(APP_DIR)


def vocab(rel: str, name: str) -> tuple[str, ...]:
    """源码里模块级 ``NAME = (字面量)`` 的取值 —— 不 import 被测模块。"""
    tree = ast.parse((APP_DIR / rel).read_bytes())
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            # AnnAssign 没有 targets,只有单个 target
            targets = getattr(node, "targets", None) or [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return tuple(ast.literal_eval(node.value))
    raise AssertionError(f"app/{rel} 里找不到模块级字面量 {name}")


def _actions(name: str = "AUDIT_ACTIONS") -> tuple[str, ...]:
    """services/audit.py 的词表;默认 AUDIT_ACTIONS,也可取 LEGACY 那份。"""
    return vocab("services/audit.py", name)


def _types() -> tuple[str, ...]:
    """services/notifications.py 的 NOTIFICATION_TYPES。"""
    return vocab("services/notifications.py", "NOTIFICATION_TYPES")


def _emitted(kind: str) -> tuple[set[str], list[Emit]]:
    emits, unresolved = scan_emits()
    assert not unresolved, (
        "有发射点扫描器跟不上(动态值 / 别名),词表一致性无从谈起:\n"
        + "\n".join(unresolved))
    return {e.value for e in emits if e.kind == kind}, emits


def _points(emits: list[Emit], kind: str, wanted: set[str]) -> str:
    listed = sorted((e.value, e.file, e.line) for e in emits
                    if e.kind == kind and e.value in wanted)
    return "\n".join(f"  {v}  {f}:{line}" for v, f, line in listed)


# ── 守卫自检样例:本文件里的字符串,铺到 tmp_path 下的最小包树 ──────────
_SCANNER_TREE = {
    "app/__init__.py": "",
    "app/models/__init__.py":
        "from .permission import AuditLog, Notification\n",
    "app/models/permission.py":
        "class AuditLog: ...\nclass Notification: ...\n",
    "app/services/__init__.py": "",
    "app/services/audit.py": textwrap.dedent("""\
        from ..models.permission import AuditLog


        async def record(db, *, actor_id, actor_name, action, detail=None):
            db.add(AuditLog(action=action))


        async def record_inbound(db, principal, action, *, detail=None):
            await record(db, actor_id=1, actor_name="a", action=action)
        """),
    "app/services/notifications.py": textwrap.dedent("""\
        from ..models.permission import Notification


        async def create_notification(db, *, user_id, type_, title):
            db.add(Notification(type=type_))
        """),
    "app/routers/__init__.py": "",
    "app/routers/const.py": "ACT = 'a.const'\n",
}
_SAMPLE_HELPERS = textwrap.dedent('''\
    from ..services import audit as audit_svc
    from ..services.notifications import create_notification


    async def wrap(db, action: str, *, quiet: bool = False):
        await audit_svc.record(db, actor_id=1, actor_name="a", action=action)


    async def notify(db, user_id, type_: str):
        await create_notification(db, user_id=user_id, type_=type_, title="t")


    ''')
_CLEAN_BODY = textwrap.dedent('''\
    from ..models.permission import AuditLog
    from .const import ACT


    async def go(db, p, cond):
        await audit_svc.record(db, actor_id=1, actor_name="a",
                               action="a.direct")
        await audit_svc.record_inbound(db, p, "a.inbound")
        await audit_svc.record(db, actor_id=1, actor_name="a",
                               action="a.then" if cond else "a.else")
        db.add(AuditLog(actor_id=1, actor_name="a", action="a.row"))
        await audit_svc.record(db, actor_id=1, actor_name="a", action=ACT)
        await wrap(db, "a.wrap")
        await wrap(db, action="a.kw")
        await notify(db, 1, "n.wrap")
    ''')
# 跟不上的发射形状:标签 → (接在 _SAMPLE_HELPERS 后的源码, unresolved 须含的片段)
_BROKEN_SAMPLES = {
    "f-string 动作": (
        ('async def go(db, a):\n'
        '    await audit_svc.record(db, actor_id=1, actor_name="a",'
        ' action=f"x.{a}")\n'), "不是常量"),
    "循环变量当动作": (
        ('async def go(db):\n'
        '    for action in ("x.1", "x.2"):\n'
        '        await audit_svc.record(db, actor_id=1, actor_name="a",'
        ' action=action)\n'), "非常量"),
    "发射函数起别名": (
        ('async def go(db):\n'
        '    rec = audit_svc.record\n'
        '    await rec(db, actor_id=1, actor_name="a", action="x.alias")\n'),
        "起别名"),
    "包装函数绑在 self 上": (
        ('async def go(self, db):\n'
        '    await self.wrap(db, "x.bound")\n'), "解析不出"),
    "**kwargs 展开的实参": (
        ('async def go(db, **kw):\n'
        '    await audit_svc.record(db, **kw)\n'), "**kwargs"),
    "批量 INSERT 取不到列值": (
        ('from sqlalchemy.dialects.postgresql import insert as pg_insert\n\n'
        'from ..models.permission import Notification\n\n'
        'async def go(db):\n'
        '    stmt = pg_insert(Notification).values([{"type": "n.bulk"}])\n'),
        "INSERT 没带"),
}


class TestScannerSelfCheck:
    """守卫自检:扫描器在最小样例上的取值逐项符合预期。

    样例是本文件里的字符串;空扫、漏掉某种调用形状都会先在这里红,
    不至于让上面的对账空转通过。
    """

    @staticmethod
    def _run(tmp_path: Path, body: str) -> tuple[list[Emit], list[str]]:
        for rel, text in _SCANNER_TREE.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (tmp_path / "app" / "routers" / "x.py").write_text(
            body, encoding="utf-8")
        return _scan(tmp_path / "app")

    def test_clean_sample_yields_exactly_the_expected_emits(self, tmp_path):
        emits, unresolved = self._run(tmp_path, _SAMPLE_HELPERS + _CLEAN_BODY)
        assert unresolved == []
        assert sorted((e.kind, e.value) for e in emits) == [
            ("audit", "a.const"), ("audit", "a.direct"), ("audit", "a.else"),
            ("audit", "a.inbound"), ("audit", "a.kw"), ("audit", "a.row"),
            ("audit", "a.then"), ("audit", "a.wrap"),
            ("notification", "n.wrap"),
        ]

    def test_shapes_the_scanner_cannot_follow_are_flagged(self, tmp_path):
        for label, (source, expected) in _BROKEN_SAMPLES.items():
            _, unresolved = self._run(tmp_path, _SAMPLE_HELPERS + source)
            assert any(expected in u for u in unresolved), (
                f"{label}:扫描器没标记这类发射点\n" + "\n".join(unresolved))


class TestAuditVocabularyConsistency:
    """审计:发射点 ↔ services/audit.py 的 AUDIT_ACTIONS,双向对账。"""

    def test_every_emitted_action_is_registered(self):
        emitted, emits = _emitted(AUDIT)
        stray = emitted - set(_actions())
        assert not stray, (
            "发射但未登记的审计动作:\n" + _points(emits, AUDIT, stray))

    def test_every_registered_action_is_emitted_or_legacy(self):
        emitted, emits = _emitted(AUDIT)
        registered = set(_actions())
        legacy = set(_actions("AUDIT_ACTIONS_LEGACY"))
        assert legacy <= registered, "legacy 标注里有词表之外的动作"
        silent = registered - legacy - emitted
        assert not silent, (
            "登记但全仓无人发射的审计动作"
            " —— 摘除,或进 AUDIT_ACTIONS_LEGACY 并写明退役出处:\n"
            + "\n".join(f"  {a}" for a in sorted(silent)))
        revived = legacy & emitted
        assert not revived, (
            "已重新有发射点,不再是 legacy —— 从 AUDIT_ACTIONS_LEGACY 移除:\n"
            + _points(emits, AUDIT, revived))

    def test_vocabulary_is_well_formed(self):
        actions = _actions()
        assert len(set(actions)) == len(actions), (
            "审计词表有重复项(过滤 chip 会重复)")
        assert all(0 < a.find(".") < len(a) - 1 for a in actions), (
            "动作名须是 域.动作")
        # 审计页的过滤 chip 把动作名原样回传成 action 查询参数(routers/admin.py
        # 上限 64,与 audit_logs.action 列同宽):超长的 chip 点了就是 422
        bad = [a for a in actions if len(a) > 64 or " " in a]
        assert not bad, f"动作名超 64 字符或含空白: {bad}"


class TestNotificationVocabularyConsistency:
    """通知:发射点 ↔ NOTIFICATION_TYPES,双向对账。"""

    def test_every_emitted_type_is_registered(self):
        emitted, emits = _emitted(NOTIFICATION)
        stray = emitted - set(_types())
        assert not stray, (
            "发射但未登记的通知类型:\n" + _points(emits, NOTIFICATION, stray))

    def test_every_registered_type_is_emitted(self):
        # 通知词表没有 legacy 一说:它管的是创建期过滤与偏好开关,退役即摘除
        # (先例 share_ref_* 四型,历史通知行照常展示)
        emitted, _ = _emitted(NOTIFICATION)
        silent = set(_types()) - emitted
        assert not silent, (
            "登记但全仓无人发射的通知类型:\n"
            + "\n".join(f"  {t}" for t in sorted(silent)))

    def test_vocabulary_is_well_formed(self):
        types = _types()
        assert len(set(types)) == len(types), "通知词表有重复项"
        # notifications.type 列宽 32:超长的类型根本落不了库
        bad = [t for t in types if not 0 < len(t) <= 32 or " " in t]
        assert not bad, f"通知类型须为 1–32 字符且不含空白: {bad}"


class TestVocabularyAtRuntime:
    """接口面:运行期用到的词表就是上面静态对账的那一份。"""

    async def test_audit_page_serves_whole_vocabulary(self, client):
        from tests.helpers import register_and_login_as

        # 全新 schema 的首位注册用户即 admin
        admin = await register_and_login_as(client, "vocab_admin", "pw123456", role="super_admin")
        actions = list(_actions())
        r = await client.get("/api/admin/audit-logs", headers=admin)
        assert r.status_code == 200, r.text
        assert r.json()["actions"] == actions
        # 每个动作都能当过滤 chip 用:原样回传成 action 查询参数,不被 422 拒
        for action in actions:
            r = await client.get("/api/admin/audit-logs", headers=admin,
                                 params={"action": action})
            assert r.status_code == 200, (action, r.text)

    async def test_every_switchable_type_can_be_switched_off(self, client):
        """偏好 PUT 不滤掉任何**可关闭**类型(词表 − 授权类);关掉后
        创建期过滤逐型生效。"""
        from app.core import db as db_module
        from app.services import notifications as svc

        from tests.helpers import register_and_login

        user = await register_and_login(client, "vocab_user", "pw123456")
        types = list(svc.switchable_types())
        r = await client.put("/api/notifications/preferences", headers=user,
                             json={"off": types})
        assert r.status_code == 200, r.text
        assert r.json()["off"] == types, "PUT 滤掉了可关闭的类型"
        me = await client.get("/api/auth/me", headers=user)
        uid = me.json()["user"]["id"]
        async with db_module.SessionLocal() as s:
            for type_ in types:
                got = await svc.create_notification(
                    s, user_id=uid, type_=type_, title="不应入库")
                assert got is None, f"{type_} 关了仍然入库"

    async def test_authorization_types_cannot_be_switched_off(self, client):
        """授权类通知不可被本人关闭(议题 16):PUT 带上即静默滤除、
        不入偏好;存量偏好里残留的授权类不生效 —— GET 不回显、创建期
        照常入库(当事人不能对授权变化毫无感知)。"""
        import sqlalchemy as sa
        from app.core import db as db_module
        from app.models.permission import UserPref
        from app.services import notifications as svc

        from tests.helpers import register_and_login

        user = await register_and_login(client, "vocab_authz", "pw123456")
        always_on = list(svc.NOTIFICATION_ALWAYS_ON)
        assert set(always_on) <= set(_types()), "授权类必须登记在词表里"
        assert "role_changed" in always_on

        # PUT 带上授权类:不 422(旧前端可回存),静默滤除
        r = await client.put("/api/notifications/preferences", headers=user,
                             json={"off": [*always_on, "execution_finished"]})
        assert r.status_code == 200, r.text
        assert r.json()["off"] == ["execution_finished"]

        me = await client.get("/api/auth/me", headers=user)
        uid = me.json()["user"]["id"]
        # 模拟存量偏好(本次之前 role_changed 等可被关掉):直接写回授权类
        async with db_module.SessionLocal() as s:
            await s.execute(sa.update(UserPref).where(
                UserPref.user_id == uid,
                UserPref.key == "notification_types").values(
                value={"off": always_on}))
            await s.commit()
        r = await client.get("/api/notifications/preferences", headers=user)
        assert r.json()["off"] == [], "存量偏好里的授权类不应回显为已关"
        async with db_module.SessionLocal() as s:
            for type_ in always_on:
                got = await svc.create_notification(
                    s, user_id=uid, type_=type_, title="授权类照常入库")
                assert got is not None, f"{type_} 是授权类,存量偏好不该拦它"

    def test_always_on_partitions_the_vocabulary(self):
        """授权类 ⊆ 词表,且词表 = 可关闭 ∪ 授权类(不重不漏)。"""
        from app.services import notifications as svc

        always_on = set(svc.NOTIFICATION_ALWAYS_ON)
        assert always_on and always_on <= set(_types())
        switchable = set(svc.switchable_types())
        assert switchable.isdisjoint(always_on)
        assert switchable | always_on == set(_types())
