"""临时调用组装产物的形状(多用户执行改造第 0 批顺带修复)。

``build_adhoc_payload`` 给每个步骤写了 ``id``(s1、s2…),而 Plate 与引擎
的 Step 模型都是 ``extra="forbid"`` 且没有 ``id`` 字段:真实 plate 的
convert 在 ``Scenario.model_validate`` 处拒绝(400 invalid_action → 平台
422 adhoc_invalid),临时调用在真实 plate 下从未跑通。现有临时调用用例
用的是回声桩(convert 原样回灌、不校验),所以一直是绿的。

钉子:组装产物经真实 ``_merge_call`` 投影之后,过得了 Plate 与引擎的
Scenario 校验 —— 两侧的模型直接取真实实现,不另写一份形状断言。
"""
from __future__ import annotations

import pytest
from app.services.run_prepare import build_adhoc_payload

from .test_adhoc_run import EP, SERVICE, SVC, SYSTEM, _step

#: ``release.release._call_projection`` 对 http 绑定的产出形状
PROJECTION = {"protocol": "http", "service": SERVICE, "timeout": 30,
              "method": "GET", "path": "/orders/query"}


def _definition() -> dict:
    return build_adhoc_payload(
        [_step(), _step(body={"orderNo": "PO2"})],
        run_id="run-shape", meta_plate={SYSTEM: "2.1#3"},
        credential_by_service={SVC: SVC}, name="形状")["definition"]


def _after_reproject(definition: dict) -> dict:
    """同 ``release.reproject.reproject_raw``:锚点步骤合并绑定投影、
    剥 ``endpoint``,其余键原样带过。"""
    steps = []
    for st in definition["steps"]:
        st = {k: v for k, v in st.items() if k != "endpoint"}
        st["call"] = _merge_call(dict(st["call"]), PROJECTION, EP)
        steps.append(st)
    return {**definition, "steps": steps}


_merge_call = pytest.importorskip(
    "gimbal_plate.release.reproject")._merge_call


def test_assembled_steps_pass_plate_and_engine_schema():
    """两步组装产物:Plate 与引擎的 Scenario 校验都通过。"""
    plate_scenario = pytest.importorskip(
        "gimbal_plate.schema.scenario").Scenario
    engine_scenario = pytest.importorskip("gimbal.schema").Scenario
    after = _after_reproject(_definition())

    for model in (plate_scenario, engine_scenario):
        validated = model.model_validate(after)
        assert len(validated.steps) == 2
    assert [st.call.user for st in validated.steps] == [SVC, SVC]
