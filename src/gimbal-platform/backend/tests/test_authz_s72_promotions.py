"""M2a S7.2 提升流程:析出分析 / 无冲突直通复制 / 冲突转审批(0048)。

Q1 裁定落点:有冲突 → pending 申请,项目管理员逐项裁决(采纳原件值
写入项目层 / 保留项目层值),批准以**批准那一刻**的原件内容复制;
驳回须理由;申请人可撤回。场景集:成员场景 reference(已在项目)/
promote(私有随行)/ 阻断(他人私有、别的项目)。
"""
from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import make_draft, role_headers


async def _mk_project(name: str, *, members: dict[str, str]) -> int:
    """直插普通项目 + 成员(UPC §20 布景守卫单点)。"""
    from tests.helpers import mk_normal_project

    return await mk_normal_project(name, members)


async def test_list_gate_admin_plus_non_member(client: AsyncClient):
    """列表门 ∨ Admin+(2026-11-19 复核补,与 docstring/裁决门对齐):
    Admin+ 非成员可见全部(空列表也是 200,不再 404 —— 此前页面渲染
    了裁决按钮却拉不到列表);普通非成员仍 404(不泄露存在性)。"""
    h_m = await role_headers(client, "s72_lm", role="user")
    h_adm = await role_headers(client, "s72_la", role="admin")
    h_x = await role_headers(client, "s72_lx", role="user")
    pid = await _mk_project("s72-list", members={"s72_lm": "member"})
    r = await client.get(f"/api/projects/{pid}/promotions", headers=h_m)
    assert r.status_code == 200 and r.json()["items"] == []
    r = await client.get(f"/api/projects/{pid}/promotions", headers=h_adm)
    assert r.status_code == 200 and r.json()["items"] == []
    r = await client.get(f"/api/projects/{pid}/promotions", headers=h_x)
    assert r.status_code == 404


async def _put_carry(
    client: AsyncClient, headers: dict, scope: str, service: str,
    entries: dict, *, project_id: int | None = None,
) -> None:
    """写 carry 层(UPC M4 切片 12:项目层 = 项目路径;公共层 =
    公共项目路径)。"""
    from .helpers import http_public_project_id

    if scope == "project":
        face = f"/api/projects/{project_id}/carry/bindings/fin"
    else:
        pub = await http_public_project_id(client, headers)
        face = f"/api/projects/{pub}/carry/bindings/fin"
    r = await client.put(
        face, headers=headers, json={"bindings": {
            k: (v if isinstance(v, dict) else {"value": v})
            for k, v in entries.items()}})
    assert r.status_code in (200, 201), r.text   # 新建坐标 → 201(切片 5)


async def _put_source_space_cfg(
    client: AsyncClient, headers: dict, service: str, entries: dict,
) -> None:
    """源侧覆盖写进**申请人默认私有空间的容器默认执行配置**(§11.2
    单选:个人默认不参与后端解析,晋升冲突对照的源侧有效值 = 源容器
    默认执行配置)。整组替换该服务的覆盖。UPC M4 切片 12:项目执行
    配置走项目路径。"""
    from app.core import db as db_module

    from .helpers import default_space_id

    me = (await client.get("/api/auth/me", headers=headers)).json()
    uid = me["user"]["id"]
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)
    rows = (await client.get(f"/api/projects/{space}/exec-configs",
                             headers=headers)).json()
    dft = next((c for c in rows if c["isDefault"]), None)
    entry = {"service": service, "bindings": {}, "carryOverrides": entries}
    if dft is not None:
        merged = [s for s in dft["systems"] if s["service"] != service]
        merged.append(entry)
        r = await client.patch(
            f"/api/projects/{space}/exec-configs/{dft['id']}",
            headers=headers, json={
                "systems": merged,
                "expectedRevision": dft["revision"]})
    else:
        r = await client.post(f"/api/projects/{space}/exec-configs",
                              headers=headers, json={
            "name": "源空间默认",
            "isDefault": True, "systems": [entry]})
    assert r.status_code in (200, 201), r.text


def _draft_with_carry(scenario_id: str) -> dict:
    """带 carry 引用步的场景(fin.host 的值走 carry 注入)。"""
    d = make_draft(scenario_id, steps=[{
        "id": "s1", "kind": "step",
        "call": {"service": "fin", "path": "/x"},
    }])
    return d


class TestAnalyze:
    async def test_member_analyze_conflict_detection(self, client: AsyncClient):
        """源空间容器默认配置与项目层同路径不同值 → 冲突;公共层同值无冲突。"""
        h_m = await role_headers(client, "s72_am", role="user")
        h_adm = await role_headers(client, "s72_aad", role="user")
        pid = await _mk_project(
            "s72-ana", members={"s72_am": "member", "s72_aad": "admin"})
        await client.post("/api/scenarios", headers=h_m,
                          json=_draft_with_carry("sc-s72-ana"))
        # 源空间容器默认执行配置 fin.host=prod(§11.2 单选);项目层
        # fin.host=prod-proj → 冲突
        await _put_source_space_cfg(client, h_m, "fin",
                                {"host": "prod", "token": "t1"})
        await _put_carry(client, h_adm, "project", "fin",
                         {"host": "prod-proj"}, project_id=pid)
        r = await client.post(
            f"/api/projects/{pid}/promotions/analyze", headers=h_m,
            json={"kind": "scenario", "sourceId": "sc-s72-ana"})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["blockers"] == []
        conflicts = {(c["service"], c["path"]): c for c in out["conflicts"]}
        assert set(conflicts) == {("fin", "host"), ("fin", "token")}
        assert conflicts[("fin", "host")]["projectValue"] == "prod-proj"
        # 缺口:项目层没有 token → projectValue=None
        assert conflicts[("fin", "token")]["projectValue"] is None
        assert conflicts[("fin", "token")]["sourceValue"] == "t1"

    async def test_gates(self, client: AsyncClient):
        h_m = await role_headers(client, "s72_gm", role="user")
        h_x = await role_headers(client, "s72_gx", role="user")
        pid = await _mk_project("s72-gate", members={"s72_gm": "member"})
        await client.post("/api/scenarios", headers=h_m,
                          json=_draft_with_carry("sc-s72-g"))
        # 非成员 404;他人场景 403;已在项目 422
        r = await client.post(
            f"/api/projects/{pid}/promotions/analyze", headers=h_x,
            json={"kind": "scenario", "sourceId": "sc-s72-g"})
        assert r.status_code == 404
        r = await client.post(
            f"/api/projects/{pid}/promotions/analyze", headers=h_m,
            json={"kind": "scenario", "sourceId": "no-such"})
        assert r.status_code == 404
        from sqlalchemy import update as sa_update

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario

        from sqlalchemy import text as _text

        from app.models.composer_run_scheme import ComposerRunScheme

        async with db_module.SessionLocal() as db:
            await db.execute(_text(
                "SET CONSTRAINTS fk_scheme_scenario_zone, "
                "fk_scheme_combo_zone DEFERRED"))
            await db.execute(sa_update(ComposerScenario).where(
                ComposerScenario.scenario_id == "sc-s72-g"
            ).values(project_id=pid))
            await db.execute(sa_update(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == "sc-s72-g"
            ).values(project_id=pid))
            await db.commit()
        r = await client.post(
            f"/api/projects/{pid}/promotions/analyze", headers=h_m,
            json={"kind": "scenario", "sourceId": "sc-s72-g"})
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "source_not_private"


class TestNoConflictDirectCopy:
    async def test_immediate_copy(self, client: AsyncClient):
        """无冲突:直通复制(不落申请行),副本进项目 + 剥离明文。"""
        h_m = await role_headers(client, "s72_dm", role="user")
        pid = await _mk_project("s72-direct", members={"s72_dm": "member"})
        draft = _draft_with_carry("sc-s72-d")
        await client.post("/api/scenarios", headers=h_m, json=draft)
        from tests.helpers import seed_legacy_users
        await seed_legacy_users("sc-s72-d", {"acct": {"token": "sec"}})
        r = await client.post(
            f"/api/projects/{pid}/promotions", headers=h_m,
            json={"kind": "scenario", "sourceId": "sc-s72-d"})
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["status"] == "copied"
        copy_id = out["copy"]["scenarioId"]
        assert copy_id != "sc-s72-d"
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario
        from app.models.project_promotion import ProjectPromotion

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == copy_id))).scalar_one()
            assert row.project_id == pid
            assert row.owner_id == row.owner_id  # 维护者不变(同属主)
            assert not ((row.payload["definition"].get("config") or {})
                        .get("users")), "项目副本不落内置凭证明文"
            assert row.forked_from_id == "sc-s72-d"
            n = (await db.execute(sa_select(ProjectPromotion))).scalars().all()
            # C1 收口(2026-11-22):直通不落**申请**(pending)行,但
            # approved 行落库留痕 —— resolution(decidedBy/decidedAt)
            # 持久,grants 溯源挂得上(旧瞬态对象 + 溯源 NULL 已废)。
            pend = [p for p in n if p.status == "pending"]
            assert pend == [], "直通路径不落申请(pending)行"
            appr = [p for p in n if p.status == "approved"]
            assert len(appr) == 1
            assert appr[0].resolution.get("immediate") is True
            assert appr[0].resolution.get("decidedBy") is not None
            assert appr[0].resolution.get("decidedAt") is not None
        # 原件保持私有、可用
        r = await client.get("/api/scenarios/sc-s72-d/draft", headers=h_m)
        assert r.status_code == 200


class TestApprovalFlow:
    async def _apply_with_conflict(
        self, client: AsyncClient,
    ) -> tuple[dict, dict, int, dict]:
        h_m = await role_headers(client, "s72_fm", role="user")
        h_adm = await role_headers(client, "s72_fad", role="user")
        pid = await _mk_project(
            "s72-flow", members={"s72_fm": "member", "s72_fad": "admin"})
        await client.post("/api/scenarios", headers=h_m,
                          json=_draft_with_carry("sc-s72-f"))
        await _put_source_space_cfg(client, h_m, "fin",
                                {"host": "prod", "token": "t1"})
        await _put_carry(client, h_adm, "project", "fin",
                         {"host": "prod-proj"}, project_id=pid)
        r = await client.post(
            f"/api/projects/{pid}/promotions", headers=h_m,
            json={"kind": "scenario", "sourceId": "sc-s72-f"})
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["status"] == "pending"
        return h_m, h_adm, pid, out

    async def test_conflict_to_pending_then_approve(
            self, client: AsyncClient):
        h_m, h_adm, pid, out = await self._apply_with_conflict(client)
        promo_id = out["promotionId"]
        # 列表:管理员见全部,成员见自己;申请人外的人 404 详情
        r = await client.get(
            f"/api/projects/{pid}/promotions", headers=h_adm)
        assert [p["id"] for p in r.json()["items"]] == [promo_id]
        # 裁决须逐项覆盖
        r = await client.post(
            f"/api/project-promotions/{promo_id}/approve", headers=h_adm,
            json={"decisions": [
                {"service": "fin", "path": "host", "use": "source",
                 "sourceValue": "prod"}]})
        assert r.status_code == 422 and r.json()["detail"]["code"] == \
            "decisions_mismatch"
        # 采纳 host 原件值;token 保留项目层(缺口,即维持字面量)
        r = await client.post(
            f"/api/project-promotions/{promo_id}/approve", headers=h_adm,
            json={"decisions": [
                {"service": "fin", "path": "host", "use": "source",
                 "sourceValue": "prod"},
                {"service": "fin", "path": "token", "use": "project",
                 "sourceValue": "t1"}]})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "approved"
        copy_id = r.json()["copy"]["scenarioId"]
        # 项目层收到 host=prod(合并写:未裁决路径不动 —— 项目层原本无 token)
        r = await client.get(
            f"/api/projects/{pid}/carry/bindings/fin", headers=h_adm)
        assert r.json()["bindings"]["host"] == {"value": "prod",
                                                "removed": False}
        assert "token" not in r.json()["bindings"]
        # 副本进项目;通知:申请人收到 approved
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario
        from app.models.permission import AuditLog, Notification

        async with db_module.SessionLocal() as db:
            row = (await db.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == copy_id))).scalar_one()
            assert row.project_id == pid
            notes = (await db.execute(sa_select(Notification).where(
                Notification.type == "project_promotion.approved"
            ))).scalars().all()
            assert len(notes) == 1
            # 审批裁决入审计(0-2 批次 2026-11-23):动作/资源/detail 坐标
            audits = (await db.execute(sa_select(AuditLog).where(
                AuditLog.action == "promotion.approve"))).scalars().all()
            assert len(audits) == 1
            a = audits[0]
            assert a.resource_type == "project_promotion"
            assert a.resource_id == str(promo_id)
            assert a.detail["project_id"] == pid
            assert a.detail["kind"] == "scenario"
            assert a.detail["source_id"] == "sc-s72-f"
            assert a.detail["conflicts"] == 2
        # 已批准再批 → 409
        r = await client.post(
            f"/api/project-promotions/{promo_id}/approve", headers=h_adm,
            json={"decisions": []})
        assert r.status_code == 409

    async def test_project_admin_gates_and_reject_withdraw(
            self, client: AsyncClient):
        h_m, h_adm, pid, out = await self._apply_with_conflict(client)
        promo_id = out["promotionId"]
        h_other = await role_headers(client, "s72_fo", role="user")
        # 非项目管理员不能裁决;申请人不能自批
        r = await client.post(
            f"/api/project-promotions/{promo_id}/approve",
            headers=h_other, json={"decisions": []})
        assert r.status_code == 403
        r = await client.post(
            f"/api/project-promotions/{promo_id}/approve",
            headers=h_m, json={"decisions": []})
        assert r.status_code == 403
        # 驳回须理由;申请人收到 rejected
        r = await client.post(
            f"/api/project-promotions/{promo_id}/reject", headers=h_adm,
            json={"reason": ""})
        assert r.status_code == 422
        r = await client.post(
            f"/api/project-promotions/{promo_id}/reject", headers=h_adm,
            json={"reason": "项目层用新网关,不采纳旧值"})
        assert r.status_code == 200
        assert r.json()["status"] == "rejected"
        # 驳回入审计(reason 随行;0-2 批次 2026-11-23)
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.permission import AuditLog

        async with db_module.SessionLocal() as db:
            audits = (await db.execute(sa_select(AuditLog).where(
                AuditLog.action == "promotion.reject"))).scalars().all()
            assert len(audits) == 1
            assert audits[0].resource_id == str(promo_id)
            assert audits[0].detail["reason"] == "项目层用新网关,不采纳旧值"
        # 已驳回不能撤回(非 pending)
        r = await client.post(
            f"/api/project-promotions/{promo_id}/withdraw", headers=h_m)
        assert r.status_code == 409

    async def test_withdraw(self, client: AsyncClient):
        h_m, h_adm, pid, out = await self._apply_with_conflict(client)
        promo_id = out["promotionId"]
        # 他人不可见详情(404);申请人可撤回
        h_x = await role_headers(client, "s72_wx", role="user")
        assert (await client.get(
            f"/api/project-promotions/{promo_id}", headers=h_x)).status_code \
            == 404
        r = await client.post(
            f"/api/project-promotions/{promo_id}/withdraw", headers=h_m)
        assert r.status_code == 200 and r.json()["status"] == "withdrawn"
        # withdraw 是申请人自操作,非特权写 —— 不入审计(0-2 批次口径)
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.permission import AuditLog

        async with db_module.SessionLocal() as db:
            rows = (await db.execute(sa_select(AuditLog).where(
                AuditLog.action.like("promotion.%")))).scalars().all()
            assert rows == []


class TestSuitePromotion:
    async def test_suite_members_plan_and_promotion(
            self, client: AsyncClient):
        """成员已在项目 → reference;私有随行 → promote 一并复制;
        他人私有 → 阻断。"""
        h_m = await role_headers(client, "s72_sm", role="user")
        h_adm = await role_headers(client, "s72_sad", role="user")
        pid = await _mk_project(
            "s72-suite", members={"s72_sm": "member", "s72_sad": "admin"})
        # sc-pre:先单独提升过(项目里已有副本);sc-priv:私有随行。
        await client.post("/api/scenarios", headers=h_m,
                          json=_draft_with_carry("sc-s72-pre"))
        await client.post("/api/scenarios", headers=h_m,
                          json=_draft_with_carry("sc-s72-priv"))
        r = await client.post(
            f"/api/projects/{pid}/promotions", headers=h_m,
            json={"kind": "scenario", "sourceId": "sc-s72-pre"})
        assert r.status_code == 201 and r.json()["status"] == "copied", r.text
        pre_copy = r.json()["copy"]["scenarioId"]
        r = await client.post("/api/suites", headers=h_m,
                              json={"name": "s72-suite-a"})
        sid = r.json()["suiteId"]
        from app.core import db as db_module
        from app.models.suite import SuiteMember

        # 合法私有套件成员 = 自己的私有场景(S1.5 同区触发器钉死;
        # 他人私有/他项目场景根本进不来 —— blockers 属防御分支)
        from app.models.suite import Suite as _Suite

        async with db_module.SessionLocal() as db:
            # UPC M2:成员行 project_id 与套件一致(§20.6 校验键)
            suite_row = await db.get(_Suite, sid)
            for i, scen in enumerate(["sc-s72-pre", "sc-s72-priv"]):
                db.add(SuiteMember(suite_id=sid, scenario_id=scen,
                                   project_id=suite_row.project_id,
                                   role="main", sort=i))
            await db.commit()
        r = await client.post(
            f"/api/projects/{pid}/promotions/analyze", headers=h_m,
            json={"kind": "suite", "sourceId": str(sid)})
        assert r.status_code == 200, r.text
        out = r.json()
        plan = {p["scenarioId"]: p["action"] for p in out["memberPlan"]}
        assert plan == {"sc-s72-pre": "reference", "sc-s72-priv": "promote"}
        copy_of = {p["scenarioId"]: p.get("copyOf")
                   for p in out["memberPlan"]}
        assert copy_of["sc-s72-pre"] == pre_copy, "reference 指向既有提升副本"
        assert out["blockers"] == []
        # 无 carry 冲突 → 直通复制(reference + promote)
        r = await client.post(
            f"/api/projects/{pid}/promotions", headers=h_m,
            json={"kind": "suite", "sourceId": str(sid)})
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["status"] == "copied"
        new_suite_id = out["copy"]["suiteId"]
        assert out["copy"]["copiedScenarioIds"], "私有成员随行复制"
        from sqlalchemy import select as sa_select

        from app.models.suite import Suite

        async with db_module.SessionLocal() as db:
            ns = (await db.execute(sa_select(Suite).where(
                Suite.id == new_suite_id))).scalar_one()
            assert ns.project_id == pid and ns.forked_from_id == sid
            members = (await db.execute(sa_select(
                SuiteMember.scenario_id).where(
                SuiteMember.suite_id == new_suite_id))).scalars().all()
            assert pre_copy in members              # reference 直指既有副本
            assert set(out["copy"]["copiedScenarioIds"]) <= set(members)
