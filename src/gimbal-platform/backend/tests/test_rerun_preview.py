"""重跑前说明(页面稿 P15;第五步 5-5):``GET /api/executions/{id}/rerun-preview``。

重跑回放的是配方终值,场景内容取当前版本(需求稿 §3「集成与重跑」一行、
H01)—— 点重跑之前先把「会沿用什么 / 会重新解析什么 / 不带什么」摆出来:
说明由 :func:`run_replay.describe_replay` 一处给出,与真正回放的
:func:`run_replay.replay_of` 读同一份 ``config_json``、同一套分叉(旧行缺键
= 按默认链重新解析,说明里如实写「未记录」),不在前端另抄一遍规则。

* 普通重跑(``replay``):沿用 = 数据集 / 选择 / 绑定 / 注入条目 / 运行选项 /
  方案 / 凭证来源 / 入站参数 / 执行配置终值 / 环境快照;重新解析 = 场景内容、
  系统版本、账户与凭证、服务地址、carry 上下文、数据集行;不带 = 批次键、
  clientRef、判定降级标记、请求级临时调整(已并进换用表)。
* 集成重跑(``integration``):不回放冻结配置,按订阅当前确认值与当前绑定。
* Suite / 临时调用(``unsupported``):给指路,不给重跑。
* 读权与详情同一道(ReadableExecution):不可见 404。
"""

from __future__ import annotations

from app.core import db as db_module
from app.models.user import User
from app.services import run_replay
from httpx import AsyncClient
from sqlalchemy import select

from tests.execution_seed import mk_execution, seed_execution
from tests.helpers import mk_normal_project, role_headers

_FULL = {
    "runId": "r-1", "scenarioId": "sc-rp",
    "dataSetIds": ["ds-a", "ds-b"],
    "dataSetSelection": [{"datasetId": "ds-a", "rowIndex": 0}],
    "serviceBindings": {"erp": {"alias": "erp-uat"}},
    "injectedAuths": ["maker"],
    "injectionEntryIds": [11, 12],
    "runOptions": {"step_to": 2, "n_runs": 3, "parallel": 2},
    "schemeId": "sch-7", "schemeName": "回归方案",
    "credentialSource": "project", "credentialProjectId": 4,
    "execSlotMap": {"maker": "maker-zhang"}, "execCarryOverrides": {"erp": {"region": "sh"}},
    "execCarryRemovals": {"erp": {"legacy": True}},
    "execCircledAliases": ["maker-zhang"],
    "participantOverrides": [{"key": "maker", "identity": "maker-zhang"}],
    "execConfigId": 12, "execConfigSource": "scheme",
    "environmentId": 3, "environmentSource": "identity",
    "batchId": "b-old", "judgeDegraded": True,
}


def _line(lines: list[dict], key: str) -> dict:
    return next(x for x in lines if x["key"] == key)


# ── 纯函数 ───────────────────────────────────────────────────────
def test_describe_replay_lists_carried_and_resolved() -> None:
    d = run_replay.describe_replay(_FULL, "scenario", client_ref="bill-9")
    assert d.mode == "replay" and d.note is None
    carried = {x.key: x for x in d.replayed}
    assert set(carried) == {
        "dataSets", "dataSetSelection", "serviceBindings", "injectionEntries",
        "runOptions", "scheme", "credentialSource", "execConfig", "environment"}
    assert all(x.recorded for x in d.replayed)
    assert carried["dataSets"].value == "ds-a、ds-b"
    assert carried["dataSetSelection"].value == "1 行"
    assert carried["serviceBindings"].value == "erp → erp-uat"
    assert carried["injectionEntries"].value == "2 个"
    assert carried["runOptions"].value == "每行 3 次 · 并发 2 · 停于第 3 步"
    assert carried["scheme"].value == "回归方案 · sch-7"
    assert carried["credentialSource"].value == "项目凭证池(项目 #4)"
    assert carried["execConfig"].value == (
        "配置 #12 · 换用 1 项 · carry 覆盖 1 项 · 删除 1 项 · 圈定 1 项")
    assert carried["environment"].value == "环境 #3 · identity"
    # 会重新解析:六样恒在,recorded 恒真
    assert [x.key for x in d.resolved] == [
        "scenarioContent", "plateVersions", "accounts", "addresses",
        "carryContext", "datasetRows"]
    assert all(x.recorded for x in d.resolved)
    # 不带过去
    dropped = {x.key: x for x in d.dropped}
    assert dropped["batchId"].value == "b-old" and dropped["batchId"].recorded
    assert dropped["clientRef"].value == "bill-9" and dropped["clientRef"].recorded
    assert dropped["judgeDegraded"].recorded and dropped["participantOverrides"].recorded


def test_describe_replay_old_row_says_unrecorded_and_resolves_config() -> None:
    """旧行缺键:沿用的各项写「未记录」(recorded=False),执行配置与环境转到
    「会重新解析」—— 与 replay_of 的回落(exec_replay / env_replay 为 None)一致。"""
    d = run_replay.describe_replay({"scenarioId": "sc-old"}, "scenario")
    assert d.mode == "replay"
    carried = {x.key: x for x in d.replayed}
    assert "execConfig" not in carried and "environment" not in carried
    assert carried["dataSets"].recorded is False
    assert carried["dataSets"].value == "未记录"
    resolved = {x.key: x for x in d.resolved}
    assert resolved["execConfig"].recorded is False
    assert "未记录" in resolved["execConfig"].value
    assert resolved["environment"].recorded is False
    assert dropped_all_recorded_false(d.dropped)


def test_describe_replay_personal_pool_row_is_recorded() -> None:
    """个人凭证池的行没有 ``credentialSource`` 键(写入方约定:项目池才写键,
    ``run_dispatcher._dispatch_config_json``)—— 回放确定性地走个人池
    (``replay_of`` 给 None,派发段按个人池),说明里要写「个人凭证池」且
    ``recorded`` 真;此前按「键在不在」判成「未记录」,与详情页「当时如何执行」
    的「个人凭证池」打架(第五步收尾,台账 §3.189)。"""
    cfg = {k: v for k, v in _FULL.items()
           if k not in ("credentialSource", "credentialProjectId")}
    assert "credentialSource" not in cfg
    d = run_replay.describe_replay(cfg, "scenario")
    carried = {x.key: x for x in d.replayed}
    assert carried["credentialSource"].value == "个人凭证池"
    assert carried["credentialSource"].recorded is True
    # 真正的回放确实按个人池:与说明同一份 config_json
    assert run_replay.replay_of(cfg).request.get("credentialSource") != "project"


def dropped_all_recorded_false(lines) -> bool:
    return not any(x.recorded for x in lines)


def test_describe_replay_inbound_params_mode() -> None:
    """入站参数(虚行)模式:不用数据集 / 注入,沿用入站参数。"""
    cfg = {**_FULL, "dataSetIds": [], "dataSetSelection": [], "injectionEntryIds": [],
           "inboundParams": {"orderNo": "X1"}}
    d = run_replay.describe_replay(cfg, "scenario")
    carried = {x.key: x for x in d.replayed}
    assert carried["inboundParams"].value == "orderNo"
    assert carried["dataSets"].value == "按入站参数(虚行),不用数据集"
    assert carried["injectionEntries"].value == "0 个"


def test_describe_replay_other_modes() -> None:
    d = run_replay.describe_replay(_FULL, "integration_subscription")
    assert d.mode == "integration" and d.replayed == [] and d.dropped == []
    assert [x.key for x in d.resolved] == [
        "subscriptionConsent", "configBinding", "scenarioContent", "accounts"]
    assert d.note is not None and "订阅当前确认值" in d.note

    d = run_replay.describe_replay(_FULL, "suite", suite_id=9)
    assert d.mode == "unsupported" and d.suite_id == 9 and d.link == "/suites/9"
    assert d.replayed == d.resolved == d.dropped == []
    assert d.note is not None and "重新运行" in d.note

    d = run_replay.describe_replay(_FULL, "ad_hoc")
    assert d.mode == "unsupported" and d.suite_id is None and d.link is None


# ── 端点 ─────────────────────────────────────────────────────────
async def _seed(owner: int, pid: int, source: str, config: dict,
                **extra) -> int:
    async with db_module.SessionLocal() as s:
        if source == "scenario":
            ex = await seed_execution(s, project_id=pid, owner_id=owner,
                                      scenario_id="sc-rp", **extra)
        elif source == "ad_hoc":
            ex = mk_execution(kind="adhoc", owner_id=owner, **extra)
        else:
            from app.models.project import Project
            puid = (await s.execute(select(Project.project_uid).where(
                Project.id == pid))).scalar_one()
            ex = mk_execution(kind="suite_graph", suite_id=9, owner_id=owner,
                              project_id_snapshot=pid, project_uid_snapshot=puid,
                              **extra)
        ex.config_json = config
        s.add(ex)
        await s.commit()
        await s.refresh(ex)
        return ex.id


async def test_rerun_preview_endpoint(client: AsyncClient) -> None:
    headers = await role_headers(client, "rp_owner")
    await role_headers(client, "rp_admin")
    pid = await mk_normal_project("rp-proj", {"rp_owner": "member",
                                              "rp_admin": "admin"})
    async with db_module.SessionLocal() as s:
        owner = (await s.execute(select(User.id).where(
            User.username == "rp_owner"))).scalar_one()
    scen = await _seed(owner, pid, "scenario", {**_FULL, "batchId": None},
                       status="done", client_ref="bill-9")
    old = await _seed(owner, pid, "scenario", {"scenarioId": "sc-rp"},
                      status="failed")
    adhoc = await _seed(owner, pid, "ad_hoc", _FULL, status="done")
    suite = await _seed(owner, pid, "suite", _FULL, status="done")

    r = await client.get(f"/api/executions/{scen}/rerun-preview", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "replay" and body["note"] is None
    assert body["suiteId"] is None and body["link"] is None
    carried = {x["key"]: x for x in body["replayed"]}
    assert carried["scheme"] == {"key": "scheme", "label": "执行方案",
                                 "value": "回归方案 · sch-7", "recorded": True}
    assert carried["execConfig"]["value"].startswith("配置 #12")
    assert dropped_value(body, "clientRef") == "bill-9"
    assert not dropped_value(body, "batchId")
    assert [x["key"] for x in body["resolved"]] == [
        "scenarioContent", "plateVersions", "accounts", "addresses",
        "carryContext", "datasetRows"]

    r = await client.get(f"/api/executions/{old}/rerun-preview", headers=headers)
    carried = {x["key"]: x for x in r.json()["replayed"]}
    assert carried["dataSets"]["recorded"] is False
    assert "execConfig" in {x["key"] for x in r.json()["resolved"]}

    r = await client.get(f"/api/executions/{adhoc}/rerun-preview", headers=headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "unsupported" and r.json()["replayed"] == []

    r = await client.get(f"/api/executions/{suite}/rerun-preview", headers=headers)
    assert r.json()["mode"] == "unsupported"
    assert r.json()["suiteId"] == 9 and r.json()["link"] == "/suites/9"

    # 读权与详情同一道:别人看不见的单 404
    other = await role_headers(client, "rp_other")
    r = await client.get(f"/api/executions/{scen}/rerun-preview", headers=other)
    assert r.status_code == 404, r.text


def dropped_value(body: dict, key: str) -> str | None:
    line = _line(body["dropped"], key)
    return line["value"] if line["recorded"] else None
