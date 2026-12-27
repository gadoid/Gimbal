"""守卫:``resolve_effective_context`` 会抛的七类领域错误,六个面(预检 /
令牌 / 生效预览 / 派发 / 取数 / 编排)都要接住,对外形状(码 / 状态 / 话 /
明细)只出自 ``execution_context.context_error_of`` 一处(第三步最后一片
「领域错误映射收一处」,台账 §3.159)—— 解析器新加一类错误时,哪一面漏接
就是那一面 500;哪一面自己再写一遍码 / 状态,就是写漂的开始(此前七个面
各手写一遍,编排面与令牌面就各漏接了一类)。第七类(执行配置引用的参与者
组合用不了)随第四步第一片加入(台账 §3.177),令牌面按配置装载类降级。

* 静态:按源码扫各面的 except(异常组 ``CONTEXT_ERRORS`` 按成员展开,不起
  运行时桩),并查各面不再手写这六个码;
* 形状函数:逐类给出码与状态,别的不认;
* 行为:四个不起库的面(生效预览 / 令牌 / 编排 / 临时调用)逐类跑一遍,
  信封里的码 / 状态 / 明细与形状函数给的逐项相等。预检 / 派发 / 取数三面
  要库与请求模型,由各自的用例钉(test_precheck_dispatch_consistency /
  test_runner_split_s5_site / test_query_face_debug_context)。

契约清单(scripts/gen_api_contract.py)认得 ``shape = context_error_of(e)``
这一种写法:码不写在 raise 位点也逐码登记,哪几支到得了哪个位点按控制流
收窄 —— 台账 §3.135 记的「码是变量会掉出清单」自这一片起不再成立。
"""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.services import execution_context as ec
from app.services import graph_context
from app.services.adhoc_run import AdhocRejected
from app.services.execution_context import CONTEXT_ERRORS, context_error_of
from app.services.graph_units import GraphDispatchError
from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]

#: 六个面:预检的 contextError、令牌的换用表(吞三类的口径)、生效预览的
#: 404/409、派发的 404/409、取数的 QueryContextError、编排的
#: GraphDispatchError。
FACES: dict[str, tuple[str, str]] = {
    "预检(run_precheck._resolve_context_for_precheck)":
        ("app/routers/run_precheck.py", "_resolve_context_for_precheck"),
    "令牌(runs._token_slot_map)":
        ("app/routers/runs.py", "_token_slot_map"),
    "生效预览(runs._resolve_preview_context)":
        ("app/routers/runs.py", "_resolve_preview_context"),
    "派发(run_dispatcher._resolve_dispatch_context)":
        ("app/services/run_dispatcher.py", "_resolve_dispatch_context"),
    "取数(query_context.resolve_query_context)":
        ("app/services/query_context.py", "resolve_query_context"),
    "编排(graph_context.resolve_unit_contexts)":
        ("app/services/graph_context.py", "resolve_unit_contexts"),
}

#: 解析器会抛的七类:配置不可加载、绑定别名失效、组合缺失、参与者撞名、
#: 参与者绑定失效、请求级临时调整不合法、配置引用的参与者组合用不了。
#: 新加一类时这里与六个面一起改(``CONTEXT_ERRORS`` 少一类、哪一面漏接,
#: 本文件即红)。
EXPECTED = {"ExecConfigNotFound", "BindingAliasInvalid", "ComboMissing",
            "ParticipantLabelClash", "ParticipantBindingStale",
            "ParticipantOverrideInvalid", "ExecConfigComboUnusable"}

#: 令牌面不抢先报、降级成空表的四类(配置装载面的错,派发段按自己的口径收口)
TOKEN_DEGRADED = ("ExecConfigNotFound", "BindingAliasInvalid", "ComboMissing",
                  "ExecConfigComboUnusable")


def samples() -> dict[str, Exception]:
    """七类各一个样本(按类名索引)。"""
    return {
        "ExecConfigNotFound": ec.ExecConfigNotFound(77),
        "BindingAliasInvalid": ec.BindingAliasInvalid(
            "binding_code_from_exception", "绑定选择的别名不存在",
            service="svc", alias="a1"),
        "ComboMissing": ec.ComboMissing(9),
        "ParticipantLabelClash": ec.ParticipantLabelClash(["p-buyer-svc"]),
        "ParticipantBindingStale": ec.ParticipantBindingStale([{
            "key": "buyer", "display": "采购", "service": "svc",
            "target": "a1", "now": None}]),
        "ParticipantOverrideInvalid": ec.ParticipantOverrideInvalid(
            "undeclared", "调的不是场景声明的参与者 × 服务", label="p-x-svc"),
        "ExecConfigComboUnusable": ec.ExecConfigComboUnusable(
            77, "svc", 9, "missing", "配置名"),
    }


def _face_fn(rel: str, func: str) -> ast.AsyncFunctionDef | ast.FunctionDef:
    tree = ast.parse((BACKEND / rel).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) \
                and node.name == func:
            return node
    raise AssertionError(f"{rel} 里找不到函数 {func}")


def _handled_classes(rel: str, func: str) -> set[str]:
    """函数体里各 except 接住的异常类名(``CONTEXT_ERRORS`` 按成员展开)。"""
    names: set[str] = set()
    for sub in ast.walk(_face_fn(rel, func)):
        if not isinstance(sub, ast.ExceptHandler) or sub.type is None:
            continue
        types = sub.type.elts if isinstance(sub.type, ast.Tuple) \
            else [sub.type]
        for t in types:
            if isinstance(t, ast.Name):
                names |= ({c.__name__ for c in CONTEXT_ERRORS}
                          if t.id == "CONTEXT_ERRORS" else {t.id})
    return names


def test_context_errors_tuple_lists_every_domain_error():
    assert {c.__name__ for c in CONTEXT_ERRORS} == EXPECTED


def test_every_face_handles_every_context_error():
    for label, (rel, func) in FACES.items():
        missing = EXPECTED - _handled_classes(rel, func)
        assert not missing, f"{label} 漏接领域错误:{sorted(missing)}"


def test_shape_function_covers_exactly_the_six():
    """七类各给出码与状态(配置 404,其余 409);绑定失效的码取自异常
    自身;七类之外不认;明细键与此前逐面手写的相同。"""
    codes = set()
    for name, e in samples().items():
        shape = context_error_of(e)
        assert shape is not None, name
        assert shape.message, name
        assert shape.status == (404 if name == "ExecConfigNotFound" else 409), name
        codes.add(shape.code)
    assert context_error_of(ValueError("不是领域错误")) is None
    assert codes == {"exec_config_not_found", "binding_code_from_exception",
                     "identity_combo_missing", "participant_label_conflict",
                     "participant_binding_stale", "participant_override_invalid",
                     "exec_config_combo_unusable"}
    # 明细键:界面据它们定位到要修的那一条
    assert context_error_of(samples()["ComboMissing"]).extra == {"comboId": 9}
    assert context_error_of(samples()["ParticipantLabelClash"]).extra == {
        "labels": ["p-buyer-svc"]}
    assert context_error_of(samples()["BindingAliasInvalid"]).extra == {
        "service": "svc", "alias": "a1"}
    assert context_error_of(samples()["ParticipantOverrideInvalid"]).extra == {
        "reason": "undeclared", "label": "p-x-svc"}
    assert context_error_of(samples()["ExecConfigComboUnusable"]).extra == {
        "service": "svc", "comboId": 9, "reason": "missing"}


def _shape_calls(fn) -> list[ast.Call]:
    """函数体里交形状函数认形状的调用。"""
    return [n for n in ast.walk(fn) if isinstance(n, ast.Call) and (
        (isinstance(n.func, ast.Name) and n.func.id == "context_error_of")
        or (isinstance(n.func, ast.Attribute)
            and n.func.attr == "context_error_of"))]


def _handwritten_codes(fn) -> set[str]:
    """函数体里手写的码:dict 的 ``"code"`` 键、``code=`` 关键字实参。"""
    written: set[str] = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Dict):
            written |= {v.value for k, v in zip(n.keys, n.values)
                        if isinstance(k, ast.Constant) and k.value == "code"
                        and isinstance(v, ast.Constant)}
        if isinstance(n, ast.Call):
            written |= {kw.value.value for kw in n.keywords
                        if kw.arg == "code"
                        and isinstance(kw.value, ast.Constant)}
    return written


def test_faces_take_the_shape_from_one_place():
    """六个面(另加不经解析器的临时调用面)都交形状函数认码,自己不再手写
    这六个码。"""
    six = {context_error_of(e).code for e in samples().values()}
    faces = {**FACES, "临时调用(adhoc_run._exec_slot_map)":
             ("app/services/adhoc_run.py", "_exec_slot_map")}
    for label, (rel, func) in faces.items():
        fn = _face_fn(rel, func)
        assert _shape_calls(fn), f"{label} 没交 context_error_of 认形状"
        written = _handwritten_codes(fn) & six
        assert not written, f"{label} 又手写了领域错误的码:{written}"


# ── 行为:四个不起库的面 × 六类 ──────────────────────────────────
async def _preview_face(monkeypatch, exc: Exception):
    from app.routers import runs

    async def _raise(*_a, **_k):
        raise exc

    monkeypatch.setattr(ec, "resolve_effective_context", _raise)
    return await runs._resolve_preview_context(
        None, principal=SimpleNamespace(project_id=None),
        user=SimpleNamespace(id=1),
        scen=SimpleNamespace(payload={}, project_id=None),
        sch=None, bindings_raw={}, has_request_bindings=False, scheme_b={},
        req_exec=None, exec_mode=None, cred_src=None, req_overrides=None)


async def _token_face(monkeypatch, exc: Exception):
    from app.routers import runs

    async def _raise(*_a, **_k):
        raise exc

    monkeypatch.setattr(ec, "resolve_effective_context", _raise)
    return await runs._token_slot_map(
        None, 1, SimpleNamespace(payload={}, project_id=None),
        SimpleNamespace(service_bindings={}),
        SimpleNamespace(token=SimpleNamespace(kind="personal")), scheme=None)


async def _graph_face(monkeypatch, exc: Exception):
    async def _raise(*_a, **_k):
        raise exc

    monkeypatch.setattr(ec, "resolve_effective_context", _raise)
    return await graph_context.resolve_unit_contexts(
        None, {}, [{"unit": {"ref": "u1"}, "composed": {"steps": []},
                    "scenario_row": SimpleNamespace(project_id=None),
                    "scheme": None}], 1)


async def test_preview_face_envelope_is_the_shape(monkeypatch):
    for name, exc in samples().items():
        shape = context_error_of(exc)
        with pytest.raises(HTTPException) as ei:
            await _preview_face(monkeypatch, exc)
        assert ei.value.status_code == shape.status, name
        assert ei.value.detail == {"code": shape.code, "message": shape.message,
                                   **shape.extra}, name


async def test_token_face_degrades_three_and_raises_the_rest(monkeypatch):
    """四类配置装载面的错降级成空表(不抢在范围闸之前报,派发段收口);三类
    参与者错误 409 同码带明细。"""
    for name, exc in samples().items():
        if name in TOKEN_DEGRADED:
            assert await _token_face(monkeypatch, exc) == {}, name
            continue
        shape = context_error_of(exc)
        with pytest.raises(HTTPException) as ei:
            await _token_face(monkeypatch, exc)
        assert ei.value.status_code == shape.status == 409, name
        assert ei.value.detail == {"code": shape.code,
                                   "message": shape.message, **shape.extra}, name


async def test_graph_face_envelope_is_the_shape(monkeypatch):
    """编排面在话前点出是哪个单元;码与明细同形状函数。"""
    for name, exc in samples().items():
        shape = context_error_of(exc)
        with pytest.raises(GraphDispatchError) as ei:
            await _graph_face(monkeypatch, exc)
        assert ei.value.code == shape.code, name
        assert ei.value.extra == shape.extra, name
        assert ei.value.unit == "u1", name


async def _adhoc_face(monkeypatch, exc: Exception, *, at: str):
    """临时调用的取用换条目映射(``adhoc_run._exec_slot_map``):不走
    ``resolve_effective_context``,自己两处会抛 —— 显式配置行装载、换用目标
    复核;码 / 状态 / 明细同样交形状函数。"""
    from app.services import adhoc_run, exec_config, service_aliases

    async def _load(*_a, **_k):
        if at == "load":
            raise exc
        return SimpleNamespace(explicit=True, bindings={"svc": {"alias": "a1"}})

    async def _lookup(*_a, **_k):
        raise exc

    monkeypatch.setattr(exec_config, "load_choice", _load)
    monkeypatch.setattr(service_aliases, "slot_lookup_overrides", _lookup)
    return await adhoc_run._exec_slot_map(
        None, SimpleNamespace(exec_config_id=5), 1, ["svc"])


async def test_adhoc_face_envelope_is_the_shape(monkeypatch):
    """配置行用不了 404(不带明细);换用目标失效 409 带服务与别名 —— 界面
    据 service / alias 定位到写坏的那条绑定。"""
    for name, at in (("ExecConfigNotFound", "load"),
                     ("BindingAliasInvalid", "lookup")):
        exc = samples()[name]
        shape = context_error_of(exc)
        with pytest.raises(AdhocRejected) as ei:
            await _adhoc_face(monkeypatch, exc, at=at)
        assert ei.value.code == shape.code, name
        assert ei.value.status == shape.status, name
        assert ei.value.extra == shape.extra, name
