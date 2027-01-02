"""剥离兼容层评审修复批(2026-12-31 第四份评审)—— 六项的后端验收面。

P1-01 聚合模式执行配置贯通:run 的 execConfigId 随各成员请求下发、
validate 聚合段的 PrecheckItem 带同一个值(校验与发起同一份解析)。
P1-02 失败重跑回放首发显式执行配置:_launch_exec_cfg 从留档 graph_spec
读回全图一致的那一份;重跑预检与提交都带它。
P1-04 角色影响预览按本项目:跨项目的订阅不进预览、本项目 running 的进。
P2-02 旧绑定字段两种命名形态同拒:snake_case 写法同样 422 指路。

复评批(2027-01-01,第五份评审):P1-02 单元级 execConfigId 装配贯通
(修前 _build_graph_spec 白名单漏、保存进 mode_config 的单元配置被
静默丢弃)+ P2-02 运行模型与预检模型同正整数约束(修前 ge=1 只在
validate 侧,run 侧 0/-1 → 500)。
"""
from __future__ import annotations

from app.services import run_dispatcher
from httpx import AsyncClient

from tests.helpers import (
    make_draft,
    mk_normal_project,
    register_and_login,
    role_headers,
)

STEPS = [{
    "call": {"view_hints": {"endpoint_id": "fin.order.add"}},
    "request": {"body": {"customer_id": "${var.customer_id}"}},
}]


async def _mk_scenario(client: AsyncClient, headers: dict, sid: str) -> None:
    draft = make_draft(sid, steps=STEPS)
    draft["definition"]["config"] = {
        "timePolicy": {"kind": "record"},
        "vars": {"customer_id": "261"},
    }
    r = await client.post("/api/scenarios", headers=headers, json=draft)
    assert r.status_code in (200, 201), r.text


async def _mk_suite(
    client: AsyncClient, headers: dict, name: str, sids: list[str],
) -> int:
    r = await client.post("/api/suites", headers=headers,
                          json={"name": name, "description": ""})
    assert r.status_code == 201, r.text
    sid = r.json()["suiteId"]
    r = await client.post(f"/api/suites/{sid}/members", headers=headers,
                          json={"scenarioIds": sids})
    assert r.status_code == 200, r.text
    return sid


# ── P1-01:聚合模式 execConfigId 贯通 ─────────────────────────────


async def test_aggregate_run_carries_exec_config_id(client: AsyncClient) -> None:
    """聚合 run 带 execConfigId → 各成员的 dispatch 请求带同一个值
    (评审 P1-01:修前只在编排模式生效,聚合静默丢)。

    复评六轮起成员输入在**核验段一次解析冻结**:配置行用不了的成员在
    冻结时就按预检同码归 skipped,不再进 dispatch_run —— 修前「先派发
    再由二次解析 404」的路径不复存在(那正是同批混用输入的窗口)。
    这里改用真实配置行验证「随各成员请求下发」;虚构 id 的对照断言
    换成冻结即拒(skipped 按预检同码,dispatch_run 一次都不该进)。"""
    await register_and_login(client, "pr_b_admin", "pr_b_admin_pass123")
    bob = await register_and_login(client, "pr_b_bob", "pr_b_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-ag-a")
    await _mk_scenario(client, bob, "sc-pr-ag-b")
    sid = await _mk_suite(client, bob, "聚合配置集",
                          ["sc-pr-ag-a", "sc-pr-ag-b"])

    # 一行真实配置(bob 的个人行;聚合成员显式选它)
    r = await client.post("/api/exec-configs", headers=bob,
                          json={"name": "聚合显式行"})
    assert r.status_code in (200, 201), r.text
    real_cfg = r.json()["id"]

    seen: list[object] = []
    real_dispatch = run_dispatcher.dispatch_run

    async def spy(db, user_id, req, **kw):
        seen.append(req)
        return await real_dispatch(db, user_id, req, **kw)

    import pytest as _pytest

    with _pytest.MonkeyPatch.context() as mp:
        mp.setattr(run_dispatcher, "dispatch_run", spy)
        r = await client.post(
            f"/api/suites/{sid}/run", headers=bob,
            json={"execConfigId": real_cfg})
    assert r.status_code == 201, r.text
    assert len(seen) == 2, "两个成员都该经 dispatch_run"
    assert all(req.exec_config_id == real_cfg for req in seen), \
        [req.exec_config_id for req in seen]

    # 虚构 id:冻结即拒(成员归 skipped、原因 = 预检同码
    # exec_config_not_found),dispatch_run 不进 —— 不再有「先入队路径
    # 才发现」的窗口。另起一个 suite:首跑的两条执行还在 queued,同
    # suite 直跑会撞防重窗口(§6.6 按 (suite, 发起人) 的未终态批次拦)
    sid2 = await _mk_suite(client, bob, "聚合配置集二",
                           ["sc-pr-ag-a", "sc-pr-ag-b"])
    seen.clear()
    with _pytest.MonkeyPatch.context() as mp:
        mp.setattr(run_dispatcher, "dispatch_run", spy)
        r = await client.post(
            f"/api/suites/{sid2}/run", headers=bob,
            json={"execConfigId": 999999})
    assert r.status_code == 201, r.text
    assert seen == [], seen
    assert {s["reason"] for s in r.json()["skipped"]} == {
        "exec_config_not_found"}, r.text


async def test_aggregate_validate_rejects_bad_exec_config(
    client: AsyncClient,
) -> None:
    """聚合 validate 带 execConfigId → PrecheckItem 同一个值,配置不存在
    按预检面口径报(修前 validate 根本不收这个字段,校验与发起对不上)。"""
    await register_and_login(client, "pr_v_admin", "pr_v_admin_pass123")
    bob = await register_and_login(client, "pr_v_bob", "pr_v_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-val-a")
    sid = await _mk_suite(client, bob, "聚合校验集", ["sc-pr-val-a"])

    r = await client.post(
        f"/api/suites/{sid}/validate", headers=bob,
        json={"execConfigId": 999999})
    assert r.status_code == 200, r.text
    body = r.json()
    # 配置不存在:成员的预检结论带 configError(预检面 execConfigError
    # 同码),memberSources 点名 —— 修前这里静默按项目默认行检
    src = next(m for m in body["memberSources"]
               if m["scenarioId"] == "sc-pr-val-a")
    assert src["configError"] is True, body
    assert src["execConfigId"] is None


# ── P1-02:失败重跑回放首发显式执行配置 ──────────────────────────


async def test_rerun_launch_exec_cfg_from_graph_spec(client: AsyncClient) -> None:
    """_launch_exec_cfg(第三轮 P1-01 重修):首发独立留档
    ``launchExecConfigId``,重跑直读;旧执行(无该键)按合并后的
    graph_spec 反推兜底 —— 全图一致的那个值;单元各自显式 / 无配置 →
    None;形状不对 → None(重跑按当前编排解析,不再 409 阻断)。"""
    from app.routers.suites import _launch_exec_cfg

    # 新档:独立留档直读(与 graph_spec 的合并结果无关)
    assert _launch_exec_cfg({"launchExecConfigId": 7,
                             "graphSpec": {"units": [{"ref": "a"}]}}) == 7
    assert _launch_exec_cfg({"launchExecConfigId": 7,
                             "graphSpec": {"units": [
                                 {"ref": "a", "execConfigId": 1},
                                 {"ref": "b", "execConfigId": 2}]}}) == 7
    assert _launch_exec_cfg({"launchExecConfigId": "x"}) is None
    # 旧档(无键):反推兜底 —— 无配置
    assert _launch_exec_cfg({"graphSpec": {"units": [{"ref": "a"}]}}) is None
    # 旧档:全图一致
    spec = {"graphSpec": {"units": [{"ref": "a", "execConfigId": 7},
                                     {"ref": "b", "execConfigId": 7}]}}
    assert _launch_exec_cfg(spec) == 7
    # 旧档:单元各自显式(反推不出请求级单值)
    spec = {"graphSpec": {"units": [{"ref": "a", "execConfigId": 7},
                                     {"ref": "b", "execConfigId": 8}]}}
    assert _launch_exec_cfg(spec) is None
    # 旧档:形状不对 → None(不阻断)
    assert _launch_exec_cfg({"graphSpec": {
        "units": [{"ref": "a", "execConfigId": "7"}]}}) is None


async def test_rerun_failed_replays_launch_exec_config(
    client: AsyncClient, monkeypatch,
) -> None:
    """rerun-failed 从首发 graph_spec 恢复请求级显式配置 —— 重跑的
    _run_orchestration 收到同一个 exec_config_id(评审 P1-02:修前恒
    None,重跑悄悄换回默认链)。"""
    from app.routers import suites

    calls: list[dict] = []

    async def fake_run_orchestration(db, user, suite, members, **kw):
        calls.append(dict(kw))
        from app.core import db as db_module
        async with db_module.SessionLocal() as s:
            await s.rollback()
        return {"executionId": 424242, "batchId": "x", "units": 1}

    monkeypatch.setattr(suites, "_run_orchestration", fake_run_orchestration)

    await register_and_login(client, "pr_r_admin", "pr_r_admin_pass123")
    owner = await register_and_login(client, "pr_r_owner", "pr_r_owner_pass123")
    sid, _ = await _mk_compose_suite_rr(client, owner)

    # 首发执行行:graph_spec 里全图一致的显式配置 313
    from app.core import db as db_module

    from .execution_seed import seed_execution
    async with db_module.SessionLocal() as s:
        s.add(await seed_execution(
            s, id=900001, kind="suite", suite_id=sid,
            owner_id=await _uid_of(s, "pr_r_owner"), status="failed",
            total_runs=1, passed=0, failed=1, skipped=0,
            batch_id="b-pr-rr",
            config_json={"rev": 1, "credentialSource": "personal",
                         "graphSpec": {
                             "units": [
                                 {"ref": "auth", "scenarioId": "sc-pr-rr-a",
                                  "execConfigId": 313},
                                 {"ref": "order", "scenarioId": "sc-pr-rr-b",
                                  "execConfigId": 313}]}}))
        # 失败单元行(rerun-failed 的控制面:没有失败行 → 409 no_failed_units)
        from app.models.execution import ExecutionRow
        s.add(ExecutionRow(
            execution_id=900001, seq=1, unit_id="order", status="failed"))
        await s.commit()

    r = await client.post(
        f"/api/suites/{sid}/runs/900001/rerun-failed", headers=owner)
    assert r.status_code == 201, r.text
    assert calls, "应走到 _run_orchestration"
    assert calls[0]["exec_config_id"] == 313, calls[0]


# ── 第三轮 P1-01:混合配置重跑不换身份 ───────────────────────────


async def test_rerun_mixed_exec_config_replays_request_level(
    client: AsyncClient, monkeypatch,
) -> None:
    """首发「单元显式 + 请求级并进其余」的混合形态:重跑的请求级值
    从独立留档 ``launchExecConfigId`` 直读,不再从合并后的 graph_spec
    反推(第三轮 P1-01:修前「单元 1 + 跟随请求 2」的合并结果 [1, 2]
    被反推成 1 或 None,重跑换身份)。三种形态各验一发。"""
    from app.routers import suites

    calls: list[dict] = []

    async def fake_run_orchestration(db, user, suite, members, **kw):
        calls.append(dict(kw))
        from app.core import db as db_module
        async with db_module.SessionLocal() as s:
            await s.rollback()
        return {"executionId": 424242, "batchId": "x", "units": 1}

    monkeypatch.setattr(suites, "_run_orchestration", fake_run_orchestration)

    await register_and_login(client, "pr_mx_admin", "pr_mx_admin_pass123")
    owner = await register_and_login(client, "pr_mx_bob", "pr_mx_bob_pass123")

    from app.core import db as db_module
    from app.models.execution import ExecutionRow
    from app.models.user import User
    from sqlalchemy import select

    from .execution_seed import seed_execution

    # (首发 graph_spec 单元配置, 留档的请求级, 重跑该收到的 exec_config_id)
    # ① 单元显式 + 其余跟随请求级(修前反推得 1 → 换身份)
    # ② 单元显式 + 无请求级 —— 旧档形态(无 launchExecConfigId 键):
    #    反推兜底得 1(全图唯一显式值);新档会直读留档,这里的 None 留档
    #    表示「首发没带请求级」→ 重跑也不带,单元 1 按当前编排生效
    # ③ 全部请求级(留档 2,直读)
    # ② 期望 None:模拟旧档(无 launchExecConfigId 键)但 graph_spec
    # 单元显式 1 —— 反推兜底本会得 1;这里显式写 ``launchExecConfigId:
    # null`` 钉「首发明确没带请求级」的新档语义(键在、值为 null = 首发
    # 没带,直读 null,不反推)—— 与「无键的旧档」区分开
    cases = [
        ({"auth": 1, "order": None}, 2, 2),
        ({"auth": 1, "order": None}, "explicit-null", None),
        ({"auth": 2, "order": 2}, 2, 2),
    ]
    for i, (unit_cfgs, launch_cfg, expected) in enumerate(cases):
        sid, _ = await _mk_compose_suite_rr(client, owner, suffix=str(i))
        # ② 模拟旧档:launch_cfg 为 None 时不写键(反推兜底路径);
        # 其余写显式键(可能为 None 表示「首发没带请求级」)
        # —— 这里 None 就是「不写键」,与真实留档一致
        async with db_module.SessionLocal() as s:
            owner_id = (await s.execute(select(User.id).where(
                User.username == "pr_mx_bob"))).scalar_one()
            # graphSpec 的 scenarioId 必须与 suite 当前成员对上
            # (_check_replay_units 的 ref→sid 核对)
            units = [
                {"ref": "auth", "scenarioId": f"sc-pr-rr-a{i}"},
                {"ref": "order", "scenarioId": f"sc-pr-rr-b{i}"},
            ]
            for u in units:
                v = unit_cfgs[u["ref"]]
                if v is not None:
                    u["execConfigId"] = v
            cfg = {"rev": 1, "credentialSource": "personal",
                   "graphSpec": {"units": units}}
            if launch_cfg == "explicit-null":
                cfg["launchExecConfigId"] = None
            elif launch_cfg is not None:
                cfg["launchExecConfigId"] = launch_cfg
            ex_id = 900100 + i
            s.add(await seed_execution(
                s, id=ex_id, kind="suite", suite_id=sid,
                owner_id=owner_id, status="failed",
                total_runs=1, passed=0, failed=1, skipped=0,
                batch_id=f"b-pr-mx-{i}", config_json=cfg))
            s.add(ExecutionRow(
                execution_id=ex_id, seq=1, unit_id="order", status="failed"))
            await s.commit()

        calls.clear()
        r = await client.post(
            f"/api/suites/{sid}/runs/{ex_id}/rerun-failed", headers=owner)
        assert r.status_code == 201, (i, r.status_code, r.text)
        assert calls[0]["exec_config_id"] == expected, (i, calls[0])


# ── 第三轮 P2-02:跨域副本摘除不可迁移的单元配置引用 ─────────────


async def test_suite_copy_strips_unit_exec_config(client: AsyncClient) -> None:
    """深拷贝(转副本)与发布副本:units.{sid}.execConfigId 摘除 ——
    执行配置行是项目域资产,跨域带不走(修前副本预检
    exec_config_not_found)。纯函数面直接验。"""
    from app.routers.suites import _strip_unit_exec_configs
    from app.services.suite_copy import remap_config_references

    cfg = {"units": {
        "sc-src-a": {"ref": "auth", "execConfigId": 1, "needs": []},
        "sc-src-b": {"ref": "order", "execConfigId": 2,
                     "needs": ["sc-src-a"]}}}
    out = remap_config_references(cfg, {
        "sc-src-a": "sc-dst-a", "sc-src-b": "sc-dst-b"}, set())
    # 引用重铸 + execConfigId 摘除(其余单元配置保留)
    assert out["units"]["sc-dst-a"] == {"ref": "auth", "needs": []}, out
    assert "execConfigId" not in out["units"]["sc-dst-a"], out
    assert out["units"]["sc-dst-b"]["needs"] == ["sc-dst-a"], out
    assert "execConfigId" not in out["units"]["sc-dst-b"], out

    out2 = _strip_unit_exec_configs({"units": {
        "sc-a": {"ref": "auth", "execConfigId": 1}}})
    assert "execConfigId" not in out2["units"]["sc-a"], out2


# ── 第三轮 P2-03:预览边界(旧客户端 / member→user)────────────────


async def test_role_impact_legacy_client_and_no_new_effect(client: AsyncClient) -> None:
    """旧客户端(不带 action):按原角色判 —— 原角色 member 的令牌本就
    不可用,不虚报失格;member→user 也不列(没有**新增**影响)。
    复用 role_impact 项目的夹具环境走 API。"""
    root = await role_headers(client, "pr_lc_root")
    await role_headers(client, "pr_lc_plain")
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select
    async with db_module.SessionLocal() as s:
        plain_uid = (await s.execute(select(User.id).where(
            User.username == "pr_lc_plain"))).scalar_one()
    pid = await mk_normal_project("pr-lc-proj", {
        "pr_lc_root": "admin", "pr_lc_plain": "member"})
    # 旧客户端形态:不带任何参数
    r = await client.get(
        f"/api/projects/{pid}/members/{plain_uid}/role-impact", headers=root)
    assert r.status_code == 200, r.text
    assert r.json()["tokens"] == []
    assert r.json()["subscriptions"] == []
    # member → user:原角色非 admin,无新增令牌影响
    r = await client.get(
        f"/api/projects/{pid}/members/{plain_uid}/role-impact",
        headers=root, params={"action": "change_role", "targetRole": "user"})
    assert r.status_code == 200, r.text
    assert r.json()["tokens"] == []
    assert r.json()["subscriptions"] == []


# ── 第五轮 P1-01:详情面下发真实归属项目 id ──────────────────────


async def test_suite_detail_carries_project_id(client: AsyncClient) -> None:
    """GET /suites/{id} 带 projectId(真实归属,私有空间 = 默认空间行):
    修前详情面没这个键(SuiteSummary 有、DetailOut 漏),管理/编排页
    拿不到执行配置的工作选择上下文 —— 同一套工作配置从列表入口带 9、
    从管理/编排入口变 undefined。"""
    await register_and_login(client, "pr_pi_admin", "pr_pi_admin_pass123")
    bob = await register_and_login(client, "pr_pi_bob", "pr_pi_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-pi")
    sid = await _mk_suite(client, bob, "归属项目集", ["sc-pr-pi"])

    # 全局创建的套件落默认私有空间:projectId = 默认空间的容器行 id
    from app.core import db as db_module
    from app.models.project import Project
    from sqlalchemy import select
    async with db_module.SessionLocal() as s:
        default_space = (await s.execute(
            select(Project.id).where(Project.owner_id == (
                await _uid_of(s, "pr_pi_bob")),
                Project.kind == "private", Project.is_default.is_(True),
            ))).scalar_one()
    r = await client.get(f"/api/suites/{sid}", headers=bob)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["projectId"] == default_space, body.get("projectId")


async def test_suite_create_summary_carries_project_id(
    client: AsyncClient,
) -> None:
    """POST /api/suites(创建摘要面)同样带 projectId(第六轮 P1-01):
    修前 SuiteSummaryOut 没有这个键、_summary() 也不填 —— 新建画布的
    前端只能等保存回包(详情面)才知道归属,「完成编排 → 立即运行」的
    预检拿不到执行配置的工作选择上下文。摘要面与详情面同口径:真实归属
    (全局创建 = 默认私有空间行 id)。"""
    bob = await register_and_login(client, "pr_pi_bob", "pr_pi_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-pi2")
    r = await client.post("/api/suites", headers=bob, json={"name": "创建带归属集"})
    assert r.status_code == 201, r.text
    assert r.json()["projectId"] is not None, r.json()

    from app.core import db as db_module
    from app.models.project import Project
    from sqlalchemy import select
    async with db_module.SessionLocal() as s:
        default_space = (await s.execute(
            select(Project.id).where(Project.owner_id == (
                await _uid_of(s, "pr_pi_bob")),
                Project.kind == "private", Project.is_default.is_(True),
            ))).scalar_one()
    assert r.json()["projectId"] == default_space, r.json().get("projectId")


async def _mk_compose_suite_rr(
    client: AsyncClient, h: dict, *, suffix: str = "",
) -> tuple[int, dict]:
    await _mk_scenario(client, h, f"sc-pr-rr-a{suffix}")
    await _mk_scenario(client, h, f"sc-pr-rr-b{suffix}")
    r = await client.post("/api/suites", headers=h,
                          json={"name": f"重跑配置集{suffix}", "description": ""})
    sid = r.json()["suiteId"]
    cfg = {"units": {
        f"sc-pr-rr-a{suffix}": {"ref": "auth"},
        f"sc-pr-rr-b{suffix}": {"ref": "order",
                                "needs": [f"sc-pr-rr-a{suffix}"]},
    }}
    r = await client.put(f"/api/suites/{sid}/composition", headers=h, json={
        "rev": 0, "mode": "compose",
        "members": [{"scenarioId": f"sc-pr-rr-a{suffix}"},
                    {"scenarioId": f"sc-pr-rr-b{suffix}"}],
        "modeConfig": cfg})
    assert r.status_code == 200, r.text
    return sid, r.json()


async def _uid_of(session, username: str) -> int:
    from app.models.user import User
    from sqlalchemy import select
    return (await session.execute(
        select(User.id).where(User.username == username))).scalar_one()


# ── P1-04:角色影响预览按本项目模板 ────────────────────────────────


async def test_role_impact_scoped_to_project(client: AsyncClient) -> None:
    """影响预览的订阅 = 本项目模板上该成员的 idle+running(写侧
    pause_instances_of_removed_member 同一谓词):跨项目的不列、本项目
    running 的列(评审 P1-04:修前按 holder 全局读 idle)。"""
    await register_and_login(client, "pr_i_boot", "pr_i_boot_pass123")  # 首注册=超管,别当操作者
    admin = await register_and_login(client, "pr_i_admin", "pr_i_admin_pass123")
    await register_and_login(client, "pr_i_admin2", "pr_i_admin2_pass123")
    await register_and_login(client, "pr_i_bob", "pr_i_bob_pass123")
    # 两成员进项目 7 面(通过项目成员)…… 直接造库:两个项目的模板
    # + bob 在两个项目各一条订阅,一条 running 在本项目、一条 idle 在别项目
    from app.core import db as db_module
    from app.models.integration_subscription import IntegrationSubscription
    from app.models.integration_task import IntegrationTask
    from app.models.project import Project, ProjectMember

    async with db_module.SessionLocal() as s:
        # normal 项目无 owner(归属形状约束),成员资格走 ProjectMember;
        # 活跃普通项目须至少一名有效管理员(触发器),两个项目各配一名
        p_this = Project(name="本项目", kind="normal")
        p_other = Project(name="别项目", kind="normal")
        s.add_all([p_this, p_other])
        await s.flush()
        bob_id = await _uid_of(s, "pr_i_bob")
        admin_id = await _uid_of(s, "pr_i_admin")
        admin2_id = await _uid_of(s, "pr_i_admin2")
        s.add_all([
            ProjectMember(project_id=p_this.id, user_id=admin_id, role="admin"),
            ProjectMember(project_id=p_this.id, user_id=bob_id, role="member"),
            ProjectMember(project_id=p_other.id, user_id=admin2_id, role="admin"),
        ])
        t_this = IntegrationTask(project_id=p_this.id, name="本模板",
                                 owner_id=admin_id)
        t_other = IntegrationTask(project_id=p_other.id, name="别模板",
                                  owner_id=admin2_id)
        s.add_all([t_this, t_other])
        await s.flush()
        s.add_all([
            # 本项目 running:写侧移除联动会暂停 → 预览必须列(修前漏)
            IntegrationSubscription(
                template_id=t_this.id, holder_id=bob_id, state="running"),
            # 别项目 idle:实际不动 → 预览不得列(修前列了)
            IntegrationSubscription(
                template_id=t_other.id, holder_id=bob_id, state="idle"),
        ])
        pid = p_this.id
        await s.commit()

    r = await client.get(f"/api/projects/{pid}/members/{bob_id}/role-impact",
                         headers=admin, params={"action": "remove"})
    assert r.status_code == 200, r.text
    subs = r.json()["subscriptions"]
    assert len(subs) == 1, subs


# ── P2-02:旧绑定字段两种命名形态同拒 ─────────────────────────────


async def test_run_scheme_rejects_snake_case_retired_fields(
    client: AsyncClient,
) -> None:
    """snake_case 写法(service_bindings / account_combo_id /
    exec_config_id)同样 422 binding_field_retired(评审 P2-02:修前
    pydantic 按 populate_by_name 吃进再静默丢,旧客户端误以为保存成功)。"""
    await register_and_login(client, "pr_s_admin", "pr_s_admin_pass123")
    bob = await register_and_login(client, "pr_s_bob", "pr_s_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-sn")
    for key, val in (("service_bindings", {"svc": {"alias": "a"}}),
                     ("account_combo_id", 3),
                     ("exec_config_id", 5)):
        r = await client.post(
            "/api/scenarios/sc-pr-sn/run-schemes", headers=bob,
            json={"name": f"方案-{key}", key: val})
        assert r.status_code == 422, (key, r.status_code, r.text)
        assert "binding_field_retired" in r.text, (key, r.text)


# ── 复评 P1-02:单元级执行配置装配贯通 ───────────────────────────


async def test_compose_unit_level_exec_config_flows(
    client: AsyncClient,
) -> None:
    """编排单元各自存显式 execConfigId:装配进 graph_spec(修前
    _build_graph_spec 白名单没这个键,API 保存成功、运行时静默丢弃);
    请求级只并进未显式选定的单元(单元级优先)。"""
    from app.routers.suites import _build_graph_spec

    await register_and_login(client, "pr_u_admin", "pr_u_admin_pass123")
    owner = await register_and_login(client, "pr_u_bob", "pr_u_bob_pass123")
    await _mk_scenario(client, owner, "sc-pr-uc-a")
    await _mk_scenario(client, owner, "sc-pr-uc-b")
    r = await client.post("/api/suites", headers=owner,
                          json={"name": "单元配置集", "description": ""})
    sid = r.json()["suiteId"]
    # 两行真实配置(P2-01 复评四轮起保存面对 units 引用的配置行做
    # 存在性检查,虚构 id 会 404;修前用字面量 1/2,写入面不校验)
    cfgs = []
    for name in ("单元配置甲", "单元配置乙"):
        r = await client.post("/api/exec-configs", headers=owner,
                              json={"name": name})
        assert r.status_code in (200, 201), r.text
        cfgs.append(r.json()["id"])
    # 保存:auth 单元显式 cfgs[0]、order 显式 cfgs[1](请求级与单元级的
    # 关系由并进逻辑表达:显式的单元不动,未显式的吃请求级)
    r = await client.put(f"/api/suites/{sid}/composition", headers=owner, json={
        "rev": 0, "mode": "compose",
        "members": [{"scenarioId": "sc-pr-uc-a"},
                    {"scenarioId": "sc-pr-uc-b"}],
        "modeConfig": {"units": {
            "sc-pr-uc-a": {"ref": "auth", "execConfigId": cfgs[0]},
            "sc-pr-uc-b": {"ref": "order", "execConfigId": cfgs[1],
                           "needs": ["sc-pr-uc-a"]}}}})
    assert r.status_code == 200, r.text

    # 保存后读面带得回(写入面没把这个键拒掉)
    detail = r.json()
    units = (detail["modeConfig"] or {}).get("units") or {}
    assert units["sc-pr-uc-a"]["execConfigId"] == cfgs[0], units
    assert units["sc-pr-uc-b"]["execConfigId"] == cfgs[1], units

    # 装配:graph_spec 的单元带同一个值(修前静默丢弃 → 预检/首发
    # 回落请求级或默认链,保存的语义变了)
    from app.core import db as db_module
    from app.models.suite import Suite
    from app.routers import suites as suites_router
    async with db_module.SessionLocal() as s:
        suite = await s.get(Suite, sid)
        members = await suites_router._ordered_members(s, sid)
        gs = _build_graph_spec(suite, members)
    by_ref = {u["ref"]: u for u in gs["units"]}
    assert by_ref["auth"]["execConfigId"] == cfgs[0], gs
    assert by_ref["order"]["execConfigId"] == cfgs[1], gs

    # 请求级并进:未显式选定的单元吃请求级,显式的不动(单元级优先)
    gs2 = _build_graph_spec(suite, members)
    suites_router._merge_unit_overrides(gs2, None)
    for u in gs2["units"]:
        if u["execConfigId"] is None:
            u["execConfigId"] = 99
    by_ref2 = {u["ref"]: u for u in gs2["units"]}
    assert by_ref2["auth"]["execConfigId"] == cfgs[0]
    assert by_ref2["order"]["execConfigId"] == cfgs[1]


async def test_compose_rejects_bad_unit_exec_config(
    client: AsyncClient,
) -> None:
    """写入面:units.{sid}.execConfigId 非正整数 → 422(白名单开了
    这个键,垃圾值同时挡在库外 —— repeat/nRuns 同款口径)。"""
    await register_and_login(client, "pr_bc_admin", "pr_bc_admin_pass123")
    owner = await register_and_login(client, "pr_bc_bob", "pr_bc_bob_pass123")
    await _mk_scenario(client, owner, "sc-pr-bc")
    r = await client.post("/api/suites", headers=owner,
                          json={"name": "坏配置集", "description": ""})
    sid = r.json()["suiteId"]
    for bad in (0, -1, "x", True, 1.5):
        r = await client.put(f"/api/suites/{sid}/composition", headers=owner, json={
            "rev": 0, "mode": "compose",
            "members": [{"scenarioId": "sc-pr-bc"}],
            "modeConfig": {"units": {
                "sc-pr-bc": {"ref": "u", "execConfigId": bad}}}})
        assert r.status_code == 422, (bad, r.status_code, r.text)
        assert "mode_config_invalid" in r.text or "execConfigId" in r.text, (
            bad, r.text)


# ── 复评 P2-02:run 模型与 validate 同正整数约束 ──────────────────


async def test_aggregate_run_rejects_non_positive_exec_config(
    client: AsyncClient,
) -> None:
    """run 带 execConfigId=0 / -1 → 422(修前:validate 的 _SuiteValidateIn
    有 ge=1、run 的 _SuiteRunIn 没有 → 内部 RunRequest 校验炸 500)。"""
    await register_and_login(client, "pr_np_admin", "pr_np_admin_pass123")
    bob = await register_and_login(client, "pr_np_bob", "pr_np_bob_pass123")
    await _mk_scenario(client, bob, "sc-pr-np")
    sid = await _mk_suite(client, bob, "非正配置集", ["sc-pr-np"])
    for bad in (0, -1):
        r = await client.post(
            f"/api/suites/{sid}/run", headers=bob,
            json={"execConfigId": bad})
        assert r.status_code == 422, (bad, r.status_code, r.text)
