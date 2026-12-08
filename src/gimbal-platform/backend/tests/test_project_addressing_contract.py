"""§9 寻址契约守卫（DP-01，冻结稿 2026-12-02 勘误登记）。

R1：`/api/projects/{project_id}` 前缀路由必须过统一门 —— 可见性 404 →
    能力门 403 capability_forbidden → 生命周期写闸 409 project_not_active；
    不允许旁路自证归属。AST 静态检查 handler（含同模块委派 ``*_core``）。
R4：全局路由的 ``projectId`` 查询参数为封闭白名单，只减不增
    （executions 两处 + scenario-filter-groups 两处）。

纯静态：不触库、不发请求；``create_app()`` 路由表 + handler 源码 AST。
负例：同一检查器钉两条人为违例（不过门的项目路由 / 白名单外的
``projectId`` 参数）必红 —— 守卫自身失效时测试失败而非静默通过。
"""
from __future__ import annotations

import ast
import importlib
import inspect
from collections.abc import Iterator
from types import FunctionType

from app.main import create_app
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute, _EffectiveRouteContext, _IncludedRouter

# 统一门名（裸名匹配；attribute 调用按属性名匹配，如
# project_access.can_view_project）。
DOORS = frozenset({
    "_project",               # routers/project_scoped.py 统一门
    "require_project",        # authz/gates.py 统一门(可见性 → 容器不适用
                              # → 能力门 → 表 C 权限 → 生命周期;切片 1b 起
                              # 取代 projects.py 的 _require_manage 族,1e 起
                              # 取代 project_promotion 的 require_member,第 1 期
                              # 出口取代 projects.py 的 _load_visible_project)
    "require_qualified",      # authz/gates.py 三步闸(可见性 → 容器不适用 →
                              # 权限;预览 / 读面与收缩动作用)
    "_manage_gate",           # project_tokens / project_credentials
    "_pending_gate",          # project_tokens 负责人换绑三件的前置门
    "can_view_project",       # services/project_access.py 直呼
    "resolve_content_target", # services/project_access.py 创建目标门
    "resolve_import_target",  # services/asset_packages.py 导入目标门
})

# R1 存量豁免（逐条判定，带理由；新增豁免须随切片评审说明）：
R1_EXEMPT = frozenset({
    # 成员读面比统一门更严而非更松的一类：_load(_normal)_project +
    # 内联成员判定 404，Admin+ 非成员同 404（读面不因平台角色放宽，
    # 评审四/五轮 r5-2.2 / P2-2 投影）；归档起管理投影冻结。
    # （instance_credential_matches 已随 A5 判序族① 改走可见性门 ——
    # 可见性先行于类型判定，不再是豁免项）
    "list_project_credentials",
    # 控制面只读(授权体系第 3 期,行为稿 §8.3 第 ③ 块;台账 §3.82):超管按
    # id 读一个普通项目的授权画像。门是平台能力 users.manage(AdminUser)+
    # 仅普通项目 —— 私有空间 / 公共库 / 不存在一律 404,不泄露名称。不走
    # 成员可见性的统一门:看的人通常不是成员,读的也不是内容面;归档项目
    # 照样可读(治理元数据,不随生命周期冻结)。
    "project_profile",
})

# R4 跨项目聚合读过滤参数（冻结稿 §9；只减不增，增减须同步修订记录）。
R4_WHITELIST = frozenset({
    ("get", "/api/executions"),
    ("get", "/api/executions/summary"),
    ("get", "/api/scenario-filter-groups"),
    ("delete", "/api/scenario-filter-groups/{bucket}/{group_id}"),
})


def _local_import_targets(tree: ast.Module, func: FunctionType
                          ) -> dict[str, object]:
    """函数体内 ``from x import y as z`` 绑定的目标（按别名）。

    委派 ``*_core`` 的路由常在函数体内 import（如 ``from .scenarios
    import _scenario_facets_core as _core``），此时名字不在模块 globals,
    只解析 globals 会漏跟。模块均已被路由导入，importlib 只查
    sys.modules 缓存，无导入副作用；解析失败仅跳过该别名。
    """
    pkg = func.__module__.rsplit(".", 1)[0] if "." in func.__module__ else ""
    targets: dict[str, object] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.ImportFrom,)):
            continue
        try:
            if node.level:
                mod = importlib.import_module(
                    "." * node.level + (node.module or ""), package=pkg)
            else:
                mod = importlib.import_module(node.module or "")
        except (ImportError, AttributeError, TypeError):
            continue
        for alias in node.names:
            bound = alias.asname or alias.name
            obj = getattr(mod, alias.name, None)
            if obj is not None:
                targets[bound] = obj
    return targets


def _called_names(fn: FunctionType) -> set[str]:
    """handler（含同模块委派）中出现过的被调名。

    AST 遍历不执行代码；裸名调用跟随一层及更深（委派 ``*_core`` 的
    路由同样能查到门，含函数体局部 import 的委派），已访问函数按 id
    去环。源码不可得（内置/装饰包装）时只跳过该层，不影响其余遍历。
    """
    visited: set[int] = set()
    names: set[str] = set()

    def walk(func: FunctionType) -> None:
        if id(func) in visited:
            return
        visited.add(id(func))
        try:
            tree = ast.parse(inspect.getsource(func))
        except (OSError, TypeError, IndentationError, SyntaxError):
            return
        local = _local_import_targets(tree, func)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name):
                callee = node.func.id
                names.add(callee)
                nxt = func.__globals__.get(callee, local.get(callee))
                if isinstance(nxt, FunctionType):
                    walk(nxt)
            elif isinstance(node.func, ast.Attribute):
                names.add(node.func.attr)

    walk(fn)
    return names


def _iter_endpoints(app: FastAPI) -> Iterator[tuple[str, FunctionType]]:
    """平铺路由表为 (path, endpoint)。

    FastAPI ≥0.143 的 ``include_router`` 是惰性 ``_IncludedRouter`` 包装,
    ``app.routes`` 不平铺(直接遍历会漏掉全部注册路由 → 守卫假绿);
    ``effective_candidates()`` 递归展开(嵌套 include 同样覆盖),候选
    ``_EffectiveRouteContext`` 的 ``path`` 已含前端缀、``endpoint`` 为
    原 handler。
    """
    def expand(routes) -> Iterator[tuple[str, FunctionType]]:
        for route in routes:
            if isinstance(route, _IncludedRouter):
                yield from expand(route.effective_candidates())
            elif isinstance(route, _EffectiveRouteContext):
                if route.endpoint is not None and route.path:
                    yield route.path, route.endpoint
            elif isinstance(route, APIRoute):
                yield route.path, route.endpoint

    yield from expand(app.routes)


def r1_violations(app: FastAPI) -> list[str]:
    """项目前缀路由未过统一门的清单（空 = 守卫绿）。"""
    out: list[str] = []
    for path, endpoint in _iter_endpoints(app):
        if "{project_id}" not in path:
            continue
        if endpoint.__name__ in R1_EXEMPT:
            continue
        if not (_called_names(endpoint) & DOORS):
            out.append(f"GET/PATCH/… {path} -> {endpoint.__name__} "
                       "未过统一门(§9 R1:可见性 404 → 能力 403 → 生命周期 409)")
    return out


def r4_global_projectid_params(app: FastAPI) -> set[tuple[str, str]]:
    """全局路由（非 /api/projects*）声明的 `projectId` 查询参数位置。"""
    spec = app.openapi()
    found: set[tuple[str, str]] = set()
    for path, item in spec["paths"].items():
        if path.startswith("/api/projects"):
            continue
        for method, op in item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            for param in op.get("parameters", []):
                if param.get("name") == "projectId" and param.get("in") == "query":
                    found.add((method, path))
    return found


def test_r1_project_prefixed_routes_all_pass_door() -> None:
    """存量预期零违例：新路由未过门时此测试给出具名清单。"""
    assert r1_violations(create_app()) == []


def test_r4_global_projectid_query_params_closed() -> None:
    """白名单封闭：多出必红；白名单条目失效（路由退役/改名）也必红。"""
    found = r4_global_projectid_params(create_app())
    unexpected = found - R4_WHITELIST
    assert not unexpected, (
        f"全局路由新增 projectId 查询参数(§9 R4 白名单只减不增): {sorted(unexpected)}")
    missing = R4_WHITELIST - found
    assert not missing, (
        f"R4 白名单条目已失效,请同步冻结稿 §9 与本守卫: {sorted(missing)}")


def test_negative_violations_must_be_flagged() -> None:
    """守卫自检：人为违例（不过门的项目路由 + 白名单外 projectId）必被点名。"""
    router = APIRouter()

    @router.get("/projects/{project_id}/things")
    async def list_things(project_id: int) -> list:
        return []  # 不过任何门(静态样本)

    @router.get("/widgets")
    async def list_widgets(projectId: int | None = None) -> list:
        return []  # 声明了全局 projectId 查询参数(静态样本)

    rogue = FastAPI()
    rogue.include_router(router, prefix="/api")

    r1 = r1_violations(rogue)
    assert any("/api/projects/{project_id}/things" in line for line in r1), r1
    r4 = r4_global_projectid_params(rogue)
    assert ("get", "/api/widgets") in r4, r4
