"""切分守卫与三态不外泄(授权体系实现方案 §9.2)。

平台能力判定 ``has_capability(...)`` 只允许出现在三类位置:
``app/authz/``(求值器所在)、表 B 的 ``public_admin`` 谓词
(``_ownership.can_pure`` 里那一处)、一份**带计数的平台域文件清单**。
清单只减不增 —— 新增调用即红(新判定读表 C,不再新写平台角色判定),
收编一处就从清单删一行,清单里留着失效条目也红(收编后忘删)。

对代码(AST)求值:注释与文档串里提到 ``has_capability(`` 不算违规,
换行调用、模块属性调用(``_ownership.has_capability(...)``)都不漏。

三态不外泄:``Bound`` 只在 ``app/authz/`` 内出现。业务代码只该拿到
布尔投影(``project_behaviors()``),「待行级判断」这个中间态由门与行
能力位在包内消化 —— 它一旦漏到业务代码,就会有人拿 ``!= DENY`` 当放行。

守卫自检:扫描器的每种识别形状配「命中 / 不命中」样例,样例是本文件里
的字符串,不落在被扫目录。
"""
from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
AUTHZ = "app/authz/"
TABLE_B_EVALUATOR = "app/routers/_ownership.py"

# 平台域文件清单:文件 → ``has_capability(...)`` 调用数。只减不增。
PLATFORM_DOMAIN: dict[str, int] = {
    "app/routers/access_tokens.py": 4,
    "app/routers/adaptations.py": 3,
    "app/routers/carry.py": 2,
    "app/routers/exec_configs.py": 1,
    "app/routers/integration.py": 3,
    "app/routers/project_promotions.py": 2,
    "app/routers/project_scoped.py": 2,
    "app/routers/projects.py": 2,
    "app/routers/query_views.py": 1,
    "app/routers/users.py": 3,
    "app/services/access_token.py": 3,
    "app/services/adaptation_service.py": 1,
    "app/services/project_access.py": 1,
    "app/services/project_promotion.py": 1,
    "app/services/report_definitions.py": 1,
    "app/services/scenario_import.py": 1,
}


def capability_calls(tree: ast.AST) -> list[ast.Call]:
    """``has_capability(...)`` 的调用点:裸名调用与 ``x.has_capability(...)``
    两种写法都算;只读名字不带括号的不算。"""
    return [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and ((isinstance(node.func, ast.Name) and node.func.id == "has_capability")
             or (isinstance(node.func, ast.Attribute)
                 and node.func.attr == "has_capability"))
    ]


def bound_refs(tree: ast.AST) -> list[ast.AST]:
    """对 ``Bound`` 的引用:裸名、``x.Bound`` 属性、``from … import Bound``
    (含别名)。"""
    refs: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "Bound" or isinstance(node, ast.Attribute) and node.attr == "Bound":
            refs.append(node)
        elif isinstance(node, ast.ImportFrom):
            refs.extend(a for a in node.names if a.name == "Bound")
        elif isinstance(node, ast.alias) and node.name.endswith(".Bound"):
            refs.append(node)
    return refs


def enclosing_functions(tree: ast.AST, target: ast.AST) -> list[str]:
    return [
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(child is target for child in ast.walk(node))
    ]


def app_trees() -> list[tuple[str, ast.AST]]:
    return [
        (path.relative_to(BACKEND).as_posix(),
         ast.parse(path.read_text(encoding="utf-8")))
        for path in sorted(APP.rglob("*.py"))
    ]


def test_scanner_recognizes_each_shape():
    hits = capability_calls(ast.parse(
        "has_capability(u, 'ops.write')\n"
        "_ownership.has_capability(u, 'ops.write')\n"
        "has_capability\n"
        "has_capability(u)  # 换行调用也算\n"))
    assert len(hits) == 3
    assert capability_calls(ast.parse("f(1)\nHAS_CAPABILITY(u)\n")) == []
    refs = bound_refs(ast.parse(
        "from app.authz.behaviors import Bound, Bound as B\n"
        "x = Bound.DIRECT\nbehaviors.Bound\nBound\nimport os\n"))
    assert len(refs) == 5
    assert bound_refs(ast.parse("from x import Bounden\nx.Boundary\nos.path\n")) == []


def test_has_capability_lives_only_in_the_three_allowed_places():
    trees = app_trees()
    assert any(rel.startswith(AUTHZ) for rel, _ in trees), "app/authz/ 应已存在"

    found = {rel: len(capability_calls(tree))
             for rel, tree in trees if not rel.startswith(AUTHZ)}
    found = {rel: n for rel, n in found.items() if n}
    table_b = found.pop(TABLE_B_EVALUATOR, 0)

    # 一、表 B 的 public_admin 谓词:恰一处,且在求值器 can_pure 里
    tree = next(t for rel, t in trees if rel == TABLE_B_EVALUATOR)
    calls = capability_calls(tree)
    assert table_b == 1
    assert [enclosing_functions(tree, c) for c in calls] == [["can_pure"]]

    # 二、平台域清单:双向相等
    grew = {rel: n for rel, n in found.items() if n > PLATFORM_DOMAIN.get(rel, 0)}
    assert not grew, (
        f"has_capability(...) 新增了调用点:{grew} —— 新判定读表 C"
        f"(app/authz),不再新写平台角色判定")
    stale = {rel: (n, PLATFORM_DOMAIN[rel]) for rel, n in found.items()
             if rel in PLATFORM_DOMAIN and n < PLATFORM_DOMAIN[rel]}
    missing = sorted(set(PLATFORM_DOMAIN) - set(found))
    assert not stale and not missing, (
        f"收编后请同步下调清单(只减不增):{stale or missing}")


def test_bound_stays_inside_the_authz_package():
    leaks = [rel for rel, tree in app_trees()
             if not rel.startswith(AUTHZ) and bound_refs(tree)]
    assert not leaks, f"三态 Bound 泄漏到业务代码:{leaks}"
