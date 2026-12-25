"""引用参与者的场景在各入口上都不再被拒(映射来源第一步,2026-12-17,
台账 §3.108;第三步最后一片放开,台账 §3.159)。

映射来源第一步时,还没有接统一执行上下文的入口对步骤引用了参与者标签
的场景显式拒绝 ``participant_unsupported`` —— 集成链(模板注册、订阅
确认)与场景集。此后逐个接入:场景集(聚合 / 编排,2026-12-21,见
test_participant_entries)、编排图,最后是集成链(派发 / 摘要 / 确认 /
恢复 / 收口重算 / 令牌范围共用 ``integration_context.resolve_subscription_
context``)。这里钉「全部入口都接了」:模板注册与订阅确认放行,后端不再有
``participant_unsupported`` 这个码(契约快照同步退出);接入后的行为
(映射生效、缺口 / 失效映射暂停 precheck_config、方案固定、指纹、令牌
范围)见 test_integration_participants。
"""
from __future__ import annotations

from tests.test_integration import _task_body
from tests.test_participant_resolution import _draft, _pair
from tests.test_precheck_dispatch_consistency import _default_scheme_id
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401


async def test_integration_registration_and_subscribe_accept_participants(
    client, plate_mock: PlateMock,  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
):
    """模板注册(场景引用参与者)放行;模板建好之后场景加了参与者 → 订阅
    确认同样放行(摘要照常渲染,提交按内容指纹)。此前两处 422
    ``participant_unsupported``。没有参与者的场景照常可以注册。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_int", "sc-pu-int")
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(sid, identityMode="personal"))
    assert r.status_code in (200, 201), r.text

    # 没有参与者的场景:照常注册
    plain = "sc-pu-plain"
    r = await client.post("/api/scenarios", headers=h, json=_draft(
        plain, [], label=None))
    assert r.status_code in (200, 201), r.text
    await _default_scheme_id(plain)
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(plain, identityMode="personal"))
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary", headers=h)).json()

    # 之后场景加了参与者 → 订阅确认放行(按新的内容重新取指纹)
    r = await client.put(f"/api/scenarios/{plain}", headers=h, json=_draft(plain))
    assert r.status_code == 200, r.text
    s = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary", headers=h)).json()
    assert s["fingerprint"]
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe", headers=h,
                          json={"confirmation": s["confirmation"],
                                "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 200, r.text


def test_the_retired_code_is_gone():
    """后端不再产出 ``participant_unsupported``:契约快照里没有这个码
    (前端生成物 errorCodes.ts 同步退出,别处再拿它判等会编译不过)。"""
    import json
    from pathlib import Path

    snapshot = (Path(__file__).resolve().parents[1]
                / "contract" / "error-codes.json")
    assert "participant_unsupported" not in json.loads(snapshot.read_text(
        encoding="utf-8"))["codes"]
