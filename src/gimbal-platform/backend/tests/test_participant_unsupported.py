"""还没接统一执行上下文的入口显式拒绝参与者(映射来源第一步,2026-12-17;
台账 §3.108):``participant_unsupported``。

集成链(模板注册、订阅确认)有自己的派发链,没有统一执行上下文 ——
步骤引用了参与者标签的场景在这些入口上显式拒绝;不拦会落到运行期
「条目未登记 / 引用了未声明的标签」。留待第三步接入后放开。场景集
(聚合 / 编排)与编排图入口已接进统一的生效执行上下文,见
test_participant_entries(2026-12-21)。没有引用参与者的场景在这些
入口上的行为不变。
"""
from __future__ import annotations

from tests.test_integration import _task_body
from tests.test_participant_resolution import _draft, _pair
from tests.test_precheck_dispatch_consistency import _default_scheme_id
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401


async def test_integration_registration_and_subscribe_are_refused(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """模板注册(场景引用参与者)422;模板建好之后场景加了参与者 →
    订阅确认同样 422。没有参与者的场景照常可以注册。"""
    h, _uid, sid, _scheme_id = await _pair(client, "pu_int", "sc-pu-int")
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(sid, identityMode="personal"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"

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

    # 之后场景加了参与者 → 订阅确认拒绝
    r = await client.put(f"/api/scenarios/{plain}", headers=h, json=_draft(plain))
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe", headers=h,
                          json={"confirmation": s["confirmation"],
                                "expectedFingerprint": s["fingerprint"]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_unsupported"
