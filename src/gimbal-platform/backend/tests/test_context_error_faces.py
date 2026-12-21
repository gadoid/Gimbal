"""守卫:``resolve_effective_context`` 会抛的领域错误,四个面(预检 /
令牌 / 生效预览 / 派发)都要接住 —— 解析器新加一类错误时,哪一面漏接
就是那一面 500。四个面各自保留字面量码的 raise(契约清单按 raise 位点
登记,见 scripts/gen_api_contract.py;收成「码是变量」会掉出清单,见
台账 §3.135 的「没有做的」),所以这里按源码扫 except,不起运行时桩。
"""
import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

#: 四个面:预检的 contextError、令牌的换用表(吞三类的口径)、生效预览
#: 的 409、派发的 404/409。
FACES: dict[str, tuple[str, str]] = {
    "预检(run_precheck._resolve_context_for_precheck)":
        ("app/routers/run_precheck.py", "_resolve_context_for_precheck"),
    "令牌(runs._token_slot_map)":
        ("app/routers/runs.py", "_token_slot_map"),
    "生效预览(runs._resolve_preview_context)":
        ("app/routers/runs.py", "_resolve_preview_context"),
    "派发(run_dispatcher._resolve_dispatch_context)":
        ("app/services/run_dispatcher.py", "_resolve_dispatch_context"),
}

#: 解析器(execution_context.resolve_effective_context)会抛的五类:
#: 配置不可加载、绑定别名失效、组合缺失、参与者撞名、参与者绑定失效。
#: 新加一类时这里与四个面一起改(漏改本用例即红)。
EXPECTED = {"ExecConfigNotFound", "BindingAliasInvalid", "ComboMissing",
            "ParticipantLabelClash", "ParticipantBindingStale"}


def _handled_names(rel: str, func: str) -> set[str]:
    tree = ast.parse((BACKEND / rel).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) \
                and node.name == func:
            names: set[str] = set()
            for sub in ast.walk(node):
                if not isinstance(sub, ast.ExceptHandler) or sub.type is None:
                    continue
                types = sub.type.elts if isinstance(sub.type, ast.Tuple) \
                    else [sub.type]
                names.update(t.id for t in types if isinstance(t, ast.Name))
            return names
    raise AssertionError(f"{rel} 里找不到函数 {func}")


def test_every_face_handles_every_context_error():
    for label, (rel, func) in FACES.items():
        missing = EXPECTED - _handled_names(rel, func)
        assert not missing, f"{label} 漏接领域错误:{sorted(missing)}"
