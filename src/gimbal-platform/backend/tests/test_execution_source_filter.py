"""执行记录列表的「执行来源」筛选(页面稿 P15;第五步 5-5)。

``GET /api/executions?sourceType=``:四个来源各筛各的(scenario / suite /
integration_subscription / ad_hoc),叠加在可见性与其它筛选之上,``total`` /
``failedTotal`` 同口径;非法值 422 ``bad_source_filter``(与 ``bad_status_filter``
同形)。项目令牌的临时调用不归属项目(台账 §3.183 自评审 ④)—— 来源筛
「临时调用」在没有项目键的行上照样命中。
"""

from __future__ import annotations

from app.core import db as db_module
from app.models.execution import Execution
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.project import Project
from app.models.user import User
from httpx import AsyncClient
from sqlalchemy import select

from tests.execution_seed import mk_execution, seed_execution
from tests.helpers import mk_normal_project, role_headers

_OWNER = "srcflt_owner"
_ADMIN = "srcflt_admin"
_SOURCES = ("scenario", "suite", "integration_subscription", "ad_hoc")


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _seed_four() -> dict[str, int]:
    """同一发起人的四条执行,四个来源各一;场景那条是 failed(叠加筛用)。"""
    pid = await mk_normal_project("srcflt-proj", {_OWNER: "member",
                                                  _ADMIN: "admin"})
    owner = await _uid(_OWNER)
    admin = await _uid(_ADMIN)
    ids: dict[str, int] = {}
    async with db_module.SessionLocal() as s:
        puid = (await s.execute(select(Project.project_uid).where(
            Project.id == pid))).scalar_one()
        scen = await seed_execution(
            s, project_id=pid, owner_id=owner, status="failed",
            scenario_id="sc-srcflt", passed=0)
        suite = mk_execution(kind="suite_graph", suite_id=1, owner_id=owner,
                             owner_name=_OWNER, status="done",
                             project_id_snapshot=pid, project_uid_snapshot=puid)
        adhoc = mk_execution(kind="adhoc", owner_id=owner, owner_name=_OWNER,
                             status="done", token_id=None)
        tpl = IntegrationTask(name="srcflt-tpl", owner_id=admin,
                              scenario_id="sc-srcflt-none", project_id=pid)
        s.add(tpl)
        await s.flush()
        sub = IntegrationSubscription(template_id=tpl.id, holder_id=owner,
                                      scheme_choice="raw", consent_fingerprint="fp")
        s.add(sub)
        await s.flush()
        integ = Execution(
            source_type="integration_subscription", source_id=str(sub.id),
            scenario_id=None, subscription_id=sub.id, template_id=tpl.id,
            source_revision="tpl:0:fp:seed", principal_id_snapshot=owner,
            project_id_snapshot=pid, project_uid_snapshot=puid,
            owner_id=owner, owner_name=_OWNER, status="done",
            total_runs=1, passed=1, config_json={})
        s.add_all([scen, suite, adhoc, integ])
        await s.commit()
        ids.update(scenario=scen.id, suite=suite.id,
                   integration_subscription=integ.id, ad_hoc=adhoc.id)
    return ids


async def test_list_filters_by_source_type(client: AsyncClient) -> None:
    """四个来源各筛各的;不带 = 全部;与 status 叠加;failedTotal 同口径。"""
    headers = await role_headers(client, _OWNER)
    await role_headers(client, _ADMIN)
    ids = await _seed_four()

    r = await client.get("/api/executions", params={"page_size": 50},
                         headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == len(_SOURCES)

    for source in _SOURCES:
        r = await client.get("/api/executions",
                             params={"sourceType": source, "page_size": 50},
                             headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == 1, source
        assert [it["id"] for it in body["items"]] == [ids[source]]
        assert body["items"][0]["source_type"] == source
        assert body["failedTotal"] == (1 if source == "scenario" else 0)

    # 与状态筛叠加:场景来源里只有那一条 failed
    r = await client.get("/api/executions",
                         params={"sourceType": "suite", "status": "failed"},
                         headers=headers)
    assert r.json()["total"] == 0
    r = await client.get("/api/executions",
                         params={"sourceType": "scenario", "status": "failed"},
                         headers=headers)
    assert [it["id"] for it in r.json()["items"]] == [ids["scenario"]]


async def test_list_rejects_unknown_source_type(client: AsyncClient) -> None:
    """非法来源 → 422 bad_source_filter,明细点名合法取值;不筛掉任何行。"""
    headers = await role_headers(client, "srcflt_bad")
    r = await client.get("/api/executions", params={"sourceType": "weird"},
                         headers=headers)
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "bad_source_filter"
    assert "scenario" in detail["message"] and "ad_hoc" in detail["message"]
