"""grep 守卫(authz W2,方案 §2.3):routers / services / core / schemas /
models 禁止**新增**角色字面量比较。

W1 两轮补扫的教训:角色字面量有三种形状,漏一种就漏一片 ——
  1. 属性比较  ``.role == "admin"`` / ``.role != "member"``
  2. SQL 集合  ``.role.in_((...))``
  3. 列比较    ``User.role == "admin"``(SQLAlchemy where)

规则来源是表 A(``_ownership.CAPABILITIES``)与表 B;新判定应收编查表,
不再写字面量。存量行内比较随表 B / W3-W9 逐批收编,**收编一处就从
ALLOWLIST 删一行**;白名单只减不增 —— 双断言:新增即红(增量禁止),
白名单出现失效条目也红(收编后忘删)。

豁免:``_ownership.py``(表 A / 表 B 所在)。``suite`` 成员角色
``m.role == "main"`` 等非用户角色不在角色字面集,天然不误报。

9.2①(实现评审 2026-12-04,附 E.5「守卫」行):前五种是逐行正则,B10 的
``getattr(user, "role", None) in ("admin", "super_admin")`` 与 routers
下 8 处 ``my_role == "admin"`` 都从缝里漏过。补三种形状,**对代码
(AST)求值** —— 注释与文档串里的示例不算违规,跨行比较也不漏:

  6. 集合成员   取值表达式 ``in`` / ``not in`` 含角色字面量的集合字面量
     (元组 / 列表 / 集合,含 ``frozenset({...})`` 一类的包装)
  7. 裸变量比较 取值表达式与角色字面量 ``==`` / ``!=``,操作数两序
     (``my_role == "admin"`` / ``"admin" != role``)
     取值写法(⑥⑦ 同一口):裸变量(名含 role)/ ``x.role`` /
     ``x["role"]`` / ``x.get("role")`` / ``getattr(x, "role", …)``
  8. 别名布尔   ``is_ops`` / ``is_admin`` 这类布尔只能直接取自单源判定
     (``has_capability`` / ``capabilities_of`` / ``roles_with``);取值
     来源看不见(集合来自别的变量、自定义谓词)同样红

``admin`` / ``member`` / ``user`` 同时是项目角色、Carry 作用域名与键名,
⑥⑦ 须另一侧是取值写法才算;``super_admin`` 只有一种含义,单独出现即红。

扫描范围(9.2③):``routers`` / ``services`` 加 ``core`` / ``schemas`` /
``models``,第 1 期(授权体系实现方案)起加 ``authz`` —— 表 C 求值器
同样只读表 A,不许写角色字面量。守卫自检:每个新形状配「命中 / 不命中」
样例,样例是本文件里的字符串,不落在被扫目录。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

_APP = Path(__file__).resolve().parents[1] / "app"

# 9.2③: 扫描范围由 routers / services 扩到 core / schemas / models;授权
# 体系第 1 期加 authz(表 C 求值器)。范围外显式登记:auth(被测系统的
# 登录认证器,无判权代码)、policies(能力矩阵单源)、main.py(装配)——
# app/ 下新增顶层包时范围自检会红,须显式归类
_SCAN_DIRS = ("routers", "services", "core", "schemas", "models", "authz")
_OUT_OF_SCOPE = ("auth", "policies", "main.py")

_ROLE_LIT = r'["\'](user|admin|super_admin|member)["\']'
_SHAPES = (
    # ① 属性比较 ② SQL 集合 ③ SQLAlchemy 列比较(角色字面四种)
    re.compile(r'\.role\s*[=!]=\s*' + _ROLE_LIT),
    re.compile(r'\.role\.in_\(\s*\('),
    re.compile(r'\bUser\.role\s*[=!]=\s*' + _ROLE_LIT),
    # ④ getattr 形态(收尾补扫:adaptation_service 的 super_admin 旁路
    #    正是以 getattr(user, 'role', '') == 'super_admin' 漏过前三种)
    re.compile(r'getattr\([^)]*["\']role["\'][^)]*\)\s*[=!]=\s*' + _ROLE_LIT),
    # ⑤ 元组/列表成员 role in ("admin", ...) / role not in [...]
    re.compile(r'\brole\s+(not\s+)?in\s*[(\[]\s*' + _ROLE_LIT),
)

# 9.2①: ⑥⑦⑧ 对代码(AST)求值 ─────────────────────────────────────────
_ROLE_NAMES = frozenset({"user", "admin", "super_admin", "member"})
# super_admin 只是平台角色;其余三个同时是项目角色 / Carry 作用域名 / 键名
_UNAMBIGUOUS = frozenset({"super_admin"})
# 取值写法之「裸变量」:变量名含 role(my_role / role_here / memberRole)
_ROLE_VAR = re.compile(r"role", re.IGNORECASE)
# 别名布尔的命名族:is_ops / is_admin / is_super_admin / is_platform_admin…
# (不含 member / user —— is_member 是项目成员关系,不是平台角色)
_ALIAS_BOOL = re.compile(
    r"^is_(platform_)?(ops|admin|super_?admin|super_?user)s?(_\w+)?$")
# 表 A 单源的三个读法:别名布尔只能从它们派生
_SINGLE_SOURCE = frozenset({"has_capability", "capabilities_of", "roles_with"})


def _is_role_lit(node: ast.AST) -> bool:
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and node.value in _ROLE_NAMES)


def _const_is(node: ast.AST, value: str) -> bool:
    return isinstance(node, ast.Constant) and node.value == value


def _role_container(node: ast.AST) -> list[str]:
    """集合字面量(元组 / 列表 / 集合,或 frozenset / set / tuple / list
    对它们的包装)里的角色字面量;不是这种容器返回空表。"""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in ("frozenset", "set", "tuple", "list")
            and len(node.args) == 1):
        node = node.args[0]
    if not isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return []
    return [e.value for e in node.elts if _is_role_lit(e)]


def _is_role_value(node: ast.AST) -> bool:
    """role 取值写法:裸变量 / x.role / x["role"] / x.get("role") /
    getattr(x, "role", …)。"""
    if isinstance(node, ast.Name):
        return bool(_ROLE_VAR.search(node.id))
    if isinstance(node, ast.Attribute):
        return node.attr == "role"
    if isinstance(node, ast.Subscript):
        return _const_is(node.slice, "role")
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            return bool(node.args) and _const_is(node.args[0], "role")
        return (isinstance(node.func, ast.Name) and node.func.id == "getattr"
                and len(node.args) >= 2 and _const_is(node.args[1], "role"))
    return False


def _compare_shapes(node: ast.Compare) -> set[str]:
    """一个比较表达式命中的形状号:⑥ 集合成员 / ⑦ 裸变量比较。"""
    shapes: set[str] = set()
    sides = [node.left] + node.comparators
    for i, op in enumerate(node.ops):
        lhs, rhs = sides[i], sides[i + 1]
        if isinstance(op, (ast.In, ast.NotIn)):
            # ⑥ x.role / my_role in ("admin", …):集合字面量含角色字面量
            lits = _role_container(rhs)
            if lits and (_is_role_value(lhs) or _UNAMBIGUOUS & set(lits)):
                shapes.add("6")
        elif isinstance(op, (ast.Eq, ast.NotEq)):
            # ⑦ my_role == "admin" / "admin" != role(操作数两序)
            lit = (lhs if _is_role_lit(lhs)
                   else rhs if _is_role_lit(rhs) else None)
            other = rhs if lit is lhs else lhs
            if lit is not None and (_is_role_value(other)
                                    or lit.value in _UNAMBIGUOUS):
                shapes.add("7")
    return shapes


def _alias_bool_hit(node: ast.AST) -> bool:
    """⑧ is_ops / is_admin = …:右值不经表 A 单源即红。"""
    if isinstance(node, ast.Assign):
        targets, value = node.targets, node.value
    elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)):
        targets, value = [node.target], node.value
    else:
        return False
    if value is None:
        return False
    if not any(isinstance(t, ast.Name) and _ALIAS_BOOL.match(t.id)
               for t in targets):
        return False
    return not any(
        isinstance(c, ast.Call)
        and (c.func.attr if isinstance(c.func, ast.Attribute)
             else getattr(c.func, "id", None)) in _SINGLE_SOURCE
        for c in ast.walk(value))


def _ast_hits(tree: ast.AST) -> list[tuple[int, str]]:
    """⑥⑦⑧ 对代码求值的结果:[(行号, 形状号)]。"""
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            out.extend((node.lineno, s) for s in _compare_shapes(node))
        elif _alias_bool_hit(node):
            out.append((node.lineno, "8"))
    return out


def _scan_text(source: str, rel: str) -> set[str]:
    """一段源码的全部命中(键 = 路径:行号:行内容);自检样例也走这里。"""
    lines = source.splitlines()
    hits: set[str] = set()
    for i, line in enumerate(lines, 1):
        if any(rx.search(line) for rx in _SHAPES):
            hits.add(f"{rel}:{i}:{line.strip()}")
    for lineno, _shape in _ast_hits(ast.parse(source, filename=rel)):
        hits.add(f"{rel}:{lineno}:{lines[lineno - 1].strip()}")
    return hits

# 存量冻结(2026-11-07,W3 收编 26 处 + W4 执行可见收编 4 处 + W5 令牌
# 收编 5 处后剩余 12 处;W6-W9/C1 随各模块收编逐行删除 —— 全部删空
# 即本守卫的终点)。
# W5 已收编:access_tokens _require_manage 三处 + all=1/强制失效
# users.manage 面、签发/scope 候选门删除与平台 410、
# services/access_token 使用门、runner #4 暂停产生逻辑、
# integration 创建平台门 → has_capability / 410 / 删除。
# W3 已收编:suites 60/66/76/163/255/433/1569/1595/1637、scenarios
# 643/718/736/904、shares 206/268/319/348/359、integration 68/82/
# 147/149、data_sets 92、adaptations 78/324、report_definitions
# 139/166/192 → 表 B can()/can_pure()/has_capability()。
# W4 已收编:webhook_deliveries 117/154、access_token.can_view 440/443
# → 执行可见单点 can_view_execution / can_view(属主 ∨ 本令牌)。
# 收尾(2026-11-07):users.py 用户管理 6 处、service_aliases.py 个人别名
# 3 处收编为 has_capability("users.manage") / roles_with —— 白名单清零,
# 守卫进入终态(任何角色字面量比较一律红)。
_ALLOWLIST: frozenset[str] = frozenset()


def _scan() -> set[str]:
    hits: set[str] = set()
    # 9.2③: 扫描范围见 _SCAN_DIRS(core / schemas / models 一并求值)
    for sub in _SCAN_DIRS:
        for py in sorted((_APP / sub).rglob("*.py")):
            if py.name == "_ownership.py":
                continue
            hits |= _scan_text(py.read_text(encoding="utf-8"),
                               py.relative_to(_APP).as_posix())
    return hits


def test_no_new_role_literal_comparisons():
    """增量禁止:出现白名单之外的角色字面量比较即失败。"""
    unknown = _scan() - _ALLOWLIST
    assert not unknown, (
        "新增角色字面量比较(应收编表 A/表 B 查表,不得写字面量):\n  "
        + "\n  ".join(sorted(unknown)))


def test_allowlist_has_no_stale_entries():
    """白名单不腐化:收编后忘删的条目同样失败(白名单只减不增)。"""
    stale = _ALLOWLIST - _scan()
    assert not stale, (
        "白名单条目已不存在(收编后请同步删除):\n  "
        + "\n  ".join(sorted(stale)))


# 9.2①: 守卫自检 —— 每个新形状的「命中 / 不命中」样例。样例只是本文件的
# 字符串,不落在被扫目录:命中样例钉「守卫抓得到」并指明形状,不命中样例钉
# 「合规写法与同形异义不被误伤」─────────────────────────────────────────
def _if(cond: str) -> str:
    """样例只关心比较本身:把条件补成可解析的 if 语句。"""
    return f"if {cond}:\n    pass"


_HIT_SAMPLES = [
    # ⑥ 集合成员(B10 原形:getattr 取值 + 元组成员)
    ("6", 'is_ops = getattr(user, "role", None) in ("admin", "super_admin")'),
    ("6", _if('user.role in ["admin", "super_admin"]')),
    ("6", _if('my_role not in {"member"}')),
    ("6", _if('getattr(u, "role", "") not in frozenset({"super_admin"})')),
    # 左侧不是取值写法,但集合里有只当平台角色讲的 super_admin
    ("6", _if('flag in ("admin", "super_admin")')),
    # ⑦ 裸变量比较(操作数两序;getattr 取值在运算符右侧是形状 ④ 看不到的)
    ("7", _if('my_role == "admin"')),
    ("7", _if('"admin" != role')),
    ("7", _if('"super_admin" == getattr(user, "role", None)')),
    ("7", _if('kind == "super_admin"')),
    ("7", _if('payload["role"] == "admin"')),
    ("7", _if('body.get("role") != "user"')),
    # ⑧ 别名布尔:右值里的角色集合 / 谓词来自别处,看不见取值来源
    ("8", 'is_ops = user.role in _OPS_ROLES'),
    ("8", 'is_admin: bool = _platform_admin(user)'),
    ("8", 'if (is_super_admin := role in OPS):\n    pass'),
    # 跨行:逐行正则看不到,AST 看得到
    ("6", _if('(getattr(user, "role", None)\n'
              '        in ("admin", "super_admin"))')),
    ("7", _if('my_role == (\n'
              '        "admin")')),
]
_MISS_SAMPLES = [
    # 取值来源不是角色:Carry 作用域名 / 键名清单 / 套件成员角色
    _if('scope == "user"'),
    _if('batch.carry_scope == "user"'),
    _if('k in ("kind", "service", "headers", "path_params", "user")'),
    _if('m.role == "main"'),
    # 合规写法:模型常量 / 表 A 表 B 查表
    _if('my_role == ProjectMember.ROLE_ADMIN'),
    _if('my_role not in ProjectMember.WRITER_ROLES'),
    _if('user.role not in roles_with("users.manage")'),
    _if('has_capability(user, "ops.write")'),
    'is_ops = has_capability(user, "ops.write")',
    # 赋值与类型注解里的字面量不是比较
    'user.role = "user"',
    'role: Literal["user", "admin", "super_admin"] = "user"',
    'ROLES: tuple[str, ...] = ("user", "admin", "super_admin")',
    # 别名布尔的命名族不含 member(项目成员关系不是平台角色)
    'is_member = pid in my_roles',
    # 注释与文档串里的示例:新形状对代码求值,不对注释求值
    '# if my_role == "admin":',
    '"""别写 is_ops = my_role == "admin" 这类比较"""',
]


@pytest.mark.parametrize(("shape", "sample"), _HIT_SAMPLES,
                         ids=[f"shape{s}-{i}" for i, (s, _) in
                              enumerate(_HIT_SAMPLES)])
def test_self_check_new_shapes_hit(shape: str, sample: str):
    """自检 · 命中:刻意违规的样例必须被抓到,且是登记的那个形状。"""
    shapes = {s for _lineno, s in _ast_hits(ast.parse(sample))}
    assert shape in shapes, f"形状 {shape} 漏报:{sample!r}"


@pytest.mark.parametrize("sample", _MISS_SAMPLES)
def test_self_check_new_shapes_ignore(sample: str):
    """自检 · 不命中:合规写法与同形异义(非角色取值)不得被误伤 ——
    既有五种正则在同一段样例上也须静默。"""
    assert _scan_text(sample, "<sample>.py") == set(), sample


def test_self_check_b10_original_line_is_caught():
    """自检 · B10 原形端到端:修复前 project_access.py:124 那一行(函数体内
    缩进)必须进命中集,键与既有五种形状同形(路径:行号:行内容)。"""
    line = 'is_ops = getattr(user, "role", None) in ("admin", "super_admin")'
    src = ("def effective_permissions(user, project, my_role):\n"
           f"    {line}\n"
           "    return is_ops\n")
    assert _scan_text(src, "services/project_access.py") == {
        "services/project_access.py:2:" + line}


def test_scan_scope_covers_every_app_package():
    """范围自检(9.2③):app/ 下每个顶层包与模块要么在扫描范围内,要么
    显式登记为范围外 —— 新增顶层包(如第 1 期的 app/authz/)不得静默
    逃过守卫。"""
    top = {p.name for p in _APP.iterdir()
           if p.name not in ("__pycache__", "__init__.py")
           and (p.is_dir() or p.suffix == ".py")}
    declared = set(_SCAN_DIRS) | set(_OUT_OF_SCOPE)
    assert top == declared, (
        "扫描范围与 app/ 顶层内容不一致(新增包请归类进 _SCAN_DIRS 或 "
        f"_OUT_OF_SCOPE):未归类 {sorted(top - declared)},"
        f" 已登记但不存在 {sorted(declared - top)}")
