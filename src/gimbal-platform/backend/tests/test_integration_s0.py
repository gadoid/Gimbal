"""S0 先修批(个人侧方案 v1.4 §2):①方案/数据集归属收口(G-A);
②任一别名缺凭证即暂停(G-G,共享 ``_resolve_exec_auths`` 行为不动)。

- 归属:create/PATCH 对不属于场景的 ``schemeId`` 422;runner 对跨场景
  ``scheme_id``(绕过路由闸的直改)忽略并回退本场景默认方案,跨场景
  数据集不注入;
- 缺凭证:两别名缺其一 → ``paused/missing_credential`` 且 last_error
  只列缺失别名;
- 共享解析函数:部分缺失仍返回已解析子集、不抛(常规测试执行链依赖)。
"""
from __future__ import annotations
import pytest  # noqa: E402

from sqlalchemy import select

from app.core import db as db_module
from app.models.composer_data_set import ComposerDataSet
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.integration_subscription import (
    IntegrationSubscription,
)
from app.models.integration_task import IntegrationTask
from app.models.user import User
from tests.helpers import make_draft, register_and_login
from tests.integration_3b import drive_integration_job
from tests.test_scenario_composer_plate_integration import (  # noqa: F401
    plate_mock,
)


async def _run_task(client, h, tid: int, monkeypatch):
    """手动派发(UPC 3B 契约):202 受理 → 同步驱动任务体
    (解析/预检闸移入 worker 段,暂停面不变)。"""
    from app.services import execution_queue as _eq
    monkeypatch.setattr(_eq, "ensure_workers", lambda: None)
    _eq.reset_worker_state()
    r = await client.post(f"/api/integration/tasks/{tid}/run", headers=h)
    assert r.status_code == 202, r.text
    await drive_integration_job()
    return r

PLAIN_STEPS = [{
    "kind": "step", "description": "探活",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]

TWO_AUTH_STEPS = [{
    "kind": "step", "description": "双凭证",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x",
             "headers": {"Authorization": "${auth.gitlab.token}",
                         "X-Jira": "${auth.jira.token}"}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}]


def _task_body(sid: str, **over) -> dict:
    body = {"name": "S0", "scenarioId": sid, "identityMode": "personal",
            "triggerCron": "*/5 * * * *", "resultPolicy": "latest",
            "visibility": "private"}
    body.update(over)
    return body


async def _mk_scenario(client, h, sid: str, steps: list,
                        *, declared: dict | None = None) -> None:
    draft = make_draft(sid, steps=steps)
    if declared is not None:
        # M3 §8.5:派发/装载硬门要求地址落点 —— 无标签布景走 ② 声明直连
        draft["definition"]["config"] = {"services": declared}
    r = await client.post("/api/scenarios", headers=h, json=draft)
    assert r.status_code in (200, 201), r.text


async def _insert_scheme(scenario_id: str, scheme_id: str, *, payload: dict,
                         is_default: bool = False) -> None:
    from tests.helpers import scenario_project_id

    async with db_module.SessionLocal() as db:
        db.add(ComposerRunScheme(
            scheme_id=scheme_id, scenario_id=scenario_id,
            project_id=await scenario_project_id(db, scenario_id),
            name=f"s0-{scheme_id}", is_default=is_default, payload=payload))
        await db.commit()


async def _insert_dataset(scenario_id: str, dataset_id: str,
                          rows: list) -> None:
    async with db_module.SessionLocal() as db:
        db.add(ComposerDataSet(
            dataset_id=dataset_id, scenario_id=scenario_id,
            name=f"s0-{dataset_id}", rows=rows))
        await db.commit()


async def _user_id(username: str) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(User).where(
            User.username == username))).scalars().one().id


async def test_create_and_patch_reject_foreign_scheme(client):
    """S0①:创建/PATCH 的方案归属闸 —— 他场景 rs-NNN 422 响亮拒绝。"""
    h = await register_and_login(client, "s0_alice", "pw123456")
    await _mk_scenario(client, h, "sc-s0a", PLAIN_STEPS)
    await _mk_scenario(client, h, "sc-s0b", PLAIN_STEPS)
    await _insert_scheme("sc-s0b", "rs-901", payload={})
    await _insert_scheme("sc-s0a", "rs-902", payload={})

    r = await client.post("/api/integration/tasks", headers=h, json=_task_body(
        "sc-s0a", schemeId="rs-901"))
    assert r.status_code == 422, r.text
    assert "scheme_not_owned" in r.text

    r = await client.post("/api/integration/tasks", headers=h, json=_task_body(
        "sc-s0a", schemeId="rs-902"))
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                           json={"schemeId": "rs-901"})
    assert r.status_code == 422, r.text
    assert "scheme_not_owned" in r.text
    # 显式空串 = 清除,维持原语义
    r = await client.patch(f"/api/integration/tasks/{tid}", headers=h,
                           json={"schemeId": ""})
    assert r.status_code == 200, r.text


async def test_runner_scopes_scheme_and_dataset_to_scenario(
        client, monkeypatch):
    """S0①:runner 纵深防御 —— 直改 scheme_id 指向他场景方案(枚举
    rs-NNN 的利用形态)→ 方案被忽略回退本场景默认方案:幽灵别名
    authAlias 不进注入清单(否则在 compose 前就暂停)、他场景数据集
    首行不注入;对照组:本场景方案选自有数据集 → 正常注入。"""
    from app.services import integration_runner as ir

    h = await register_and_login(client, "s0_runner", "pw123456")
    _declared = {"svc": "http://s0-direct"}
    await _mk_scenario(client, h, "sc-s0r", PLAIN_STEPS, declared=_declared)
    await _mk_scenario(client, h, "sc-s0v", PLAIN_STEPS,
                       declared=_declared)   # "他人"场景
    # 架构终态(2026-11-21):authored 声明不再供地址 —— (svc, 默认
    # 环境) 落部署行,集成链地址走 ③。
    from app.models import Environment
    from app.models.deployment import Deployment
    from sqlalchemy import select as _sel
    async with db_module.SessionLocal() as db:
        _env = (await db.execute(_sel(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one_or_none()
        if _env is None:
            db.add(Environment(name="测试", is_default=True))
            await db.flush()
            _env = (await db.execute(_sel(Environment.id).where(
                Environment.is_default.is_(True)))).scalar_one()
        db.add(Deployment(base_service="svc", env_id=_env,
                          base_url="http://s0-direct"))
        await db.commit()
    # sc-s0r 回退落点 = 场景创建时自动生成的默认方案(不另插,
    # uq_run_scheme_default 唯一)
    await _insert_dataset("sc-s0r", "ds-own", [{"who": "me"}])
    await _insert_scheme("sc-s0r", "rs-own", payload={
        "dataSetSelection": [{"datasetId": "ds-own"}]})
    await _insert_dataset("sc-s0v", "ds-foreign", [{"who": "victim"}])
    await _insert_scheme("sc-s0v", "rs-foreign", payload={
        "serviceBindings": {"svc": {"alias": "ghost"}},
        "dataSetSelection": [{"datasetId": "ds-foreign"}]})

    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body("sc-s0r"))
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    from app.services import run_prepare

    captured: list[dict] = []

    def _fake_compose(payload, vars_):
        captured.append(dict(vars_))
        raise RuntimeError("stop-before-convert")

    # compose_scenario 是 run_instance 内的函数级导入(N1 起源自
    # run_prepare),打桩须落在源模块 run_prepare 上
    monkeypatch.setattr(run_prepare, "compose_scenario", _fake_compose)

    async def _point_scheme(scheme_id: str) -> None:
        # 直改模板行(id == tid 且 template_id IS NULL;此前误选实例行)
        async with db_module.SessionLocal() as db:
            row = await db.get(IntegrationTask, tid)
            assert row is not None
            row.scheme_id = scheme_id
            await db.commit()

    # ── 腿 A:显式 Scheme 失效(指向他场景)→ 暂停,零派发(§11.5
    # 复核 P1:「显式 Scheme 缺失、已移动、跨场景或 blocked 时暂停,
    # 禁止改跑默认方案」—— 此前该腿按回落默认断言,属被禁行为)
    from .test_integration_w0a import _arm_dispatch_counter
    calls = _arm_dispatch_counter(monkeypatch)
    await _point_scheme("rs-foreign")
    await _run_task(client, h, tid, monkeypatch)
    async with db_module.SessionLocal() as db:
        inst_row = (await db.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
    assert inst_row.state == "paused"
    assert inst_row.paused_reason == "template_changed"
    assert len(captured) == 0, "跨场景显式 Scheme 不得回落默认方案执行"
    assert calls["n"] == 0, "跨场景显式 Scheme 派发次数必须为零"

    # ── 腿 B:未绑定 → 既定默认选择规则照常回落(§11.5 只禁显式
    # 失效回落;模板行写 = 版本推进,同会话重确认)
    from app.models.composer_scenario import ComposerScenario as _CS
    await _point_scheme("")
    async with db_module.SessionLocal() as db:
        tpl_row = await db.get(IntegrationTask, tid)
        scen = (await db.execute(_sel(_CS).where(
            _CS.scenario_id == tpl_row.scenario_id))).scalar_one()
        inst = (await db.execute(_sel(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        await ir.refresh_consent_fingerprint(db, tpl_row, scen, inst)
        await db.commit()
    await _run_task(client, h, tid, monkeypatch)
    # compose 被调到 = 没有因幽灵别名停在凭证段;注入变量为空 =
    # 默认方案(无数据集)未注入他场景数据集
    assert len(captured) == 1
    assert captured[0] == {}

    await _point_scheme("rs-own")
    # AC-50:owner 自有实例同受指纹闸 —— 换绑本场景方案 = 确认过的
    # 内容变更,重确认后再验注入
    # 0071:模板建议(换绑 rs-own)不覆盖已确认订阅 —— 显式选 rs-own
    # 重新确认(编辑后带 DTO 预览),数据集行随方案注入
    _sm = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    _conf = dict(_sm["confirmation"],
                 schemeChoice="explicit", schemeId="rs-own")
    _pv = (await client.post(
        f"/api/integration/tasks/{tid}/subscription/preview",
        headers=h, json=_conf)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=h, json={
                              "confirmation": _conf,
                              "expectedFingerprint": _pv["fingerprint"]})
    assert r.status_code == 200, r.text
    await _run_task(client, h, tid, monkeypatch)
    assert captured[-1] == {"who": "me"}


async def test_partial_missing_credential_pauses(client, monkeypatch):
    """S0②:两别名缺其一 → paused/missing_credential,一步不执行;
    last_error 只列缺失别名(S0 前此场景会照跑到步骤级报错)。"""
    h = await register_and_login(client, "s0_partial", "pw123456")
    await _mk_scenario(client, h, "sc-s0p", TWO_AUTH_STEPS)
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body("sc-s0p"))
    assert r.status_code == 201, r.text
    tid = r.json()["id"]

    uid = await _user_id("s0_partial")
    from .conftest import seed_identity_fixture
    async with db_module.SessionLocal() as db:
        # 四件套:条目 gitlab + 本人池账户(jira 条目缺 → missing 只列 jira)
        await seed_identity_fixture(
            db, alias="gitlab", username="u", password="p",
            service="svc", owner_id=uid)
        await db.commit()

    # AC-50:owner 自有实例同受指纹闸 —— 凭证布景晚于创建面指纹
    # (别名凭证默认命中集入指纹),重确认后验 missing_credential
    _sm = (await client.get(
        f"/api/integration/tasks/{tid}/subscription-summary",
        headers=h)).json()
    r = await client.post(f"/api/integration/tasks/{tid}/subscribe",
                          headers=h, json={
                              "confirmation": _sm["confirmation"],
                              "expectedFingerprint": _sm["fingerprint"]})
    assert r.status_code == 200, r.text
    await _run_task(client, h, tid, monkeypatch)

    async with db_module.SessionLocal() as db:
        inst = (await db.execute(select(IntegrationSubscription).where(
            IntegrationSubscription.template_id == tid))).scalars().one()
        assert inst.state == "paused"
        assert inst.paused_reason == "missing_credential"
        assert "jira" in (inst.last_error or "")
        assert "gitlab" not in (inst.last_error or "")


async def test_resolve_exec_auths_stays_lenient_on_partial(client):
    """S0② 验收:共享解析函数行为不变 —— 部分缺失不抛不少给,返回
    已解析子集(常规测试执行链依赖的宽松语义)。"""
    from app.services.run_prepare import resolve_exec_auths

    h = await register_and_login(client, "s0_shared", "pw123456")
    uid = await _user_id("s0_shared")
    from .conftest import seed_identity_fixture
    from app.models import Environment
    async with db_module.SessionLocal() as db:
        await seed_identity_fixture(
            db, alias="only-one", username="u", password="p",
            service="svc", owner_id=uid)
        env_id = (await db.execute(select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()

    resolved = await resolve_exec_auths(
        db_module.SessionLocal, uid, ["only-one", "not-there"])
    assert [a.alias for a in resolved] == ["only-one"]
