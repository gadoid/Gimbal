"""authz W6:公共内容不带作者凭证(dev-plan W6 测试项①–⑤)。

主规则(评审 R3):``run_prepare.built_in_users`` 只在执行人 == 场景
属主时生效 —— 一条规则覆盖 share_ref 引用执行 / 订阅执行 / 平台身份
/ 存量公开场景,不需要数据迁移。
原件不动(修订):发布不再剥离 —— 作者自己执行照常带内置凭证与敏感
列,下架无损。凡交到非属主手里的形态各自脱敏:读(详情/draft/数据集,
含引用闭包)、跨属主拷贝(copy_scenario 单点;同属主另存为保留)、
执行(属主规则 + 非属主数据集剥敏感列 + 快照/任务参数去 config.users)。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.core import db as db_module
from tests.helpers import (
    default_space_id, make_draft, register_and_login, role_headers,
    scenario_project_id,
)

_GET_STEP = {
    "kind": "step", "description": "查单",
    "call": {"protocol": "http", "service": "svc",
             "method": "GET", "path": "/x", "headers": {}},
    "request": {"kind": "request", "body": {}}, "strategy": [],
}
_USERS = {"gitlab": {"username": "u", "password": "p", "token": "t"}}


def _draft_with_users(sid: str, *, users: dict | None = None) -> dict:
    """干净草稿(§3.5 闸 2026-11-20 落地后,新建不再收明文 users;名字
    保留历史)。存量行铺底走 ``_inject_users`` 直写行 payload。"""
    return make_draft(sid, steps=[_GET_STEP])


def _draft_with_vars(sid: str) -> dict:
    """声明 amount/password 两个变量(数据集行列须已声明)。"""
    draft = _draft_with_users(sid)
    draft["definition"]["config"]["vars"] = {"amount": 1, "password": ""}
    return draft


async def _inject_users(sid: str, users: dict | None = None) -> None:
    """直写行 payload 注入明文 users —— 模拟 §7 存量行(带明文快照
    基座的老场景:保存闸放行存量、W6 属主基座语义照常覆盖)。"""
    from sqlalchemy import select as sa_select

    from app.models.composer_scenario import ComposerScenario
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa_select(ComposerScenario).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        payload = dict(row.payload or {})
        defn = dict(payload.get("definition") or {})
        cfg = dict(defn.get("config") or {})
        cfg["users"] = users if users is not None else dict(_USERS)
        defn["config"] = cfg
        payload["definition"] = defn
        row.payload = payload
        await s.commit()


# ── ① 主规则:谓词矩阵(built_in_users / prepare_exec 两层)────────
@pytest.mark.parametrize("executor,owner,kind,expect_kept", [
    (1, 1, "private", True),   # 私有空间 + 执行人 = 属主 → 生效(UPC M2)
    (2, 1, "private", False),  # 引用执行 / 订阅执行 / 非属主导出 → 当空
    (None, 1, "private", False),  # fail-closed:执行人未知 → 当空
    (1, None, "private", False),  # fail-closed:孤儿场景(属主已删)→ 当空
    (None, None, "private", False),
    (1, 1, "normal", False),   # 普通项目/公共区 → 属主本人也当空
    (1, 1, None, False),       # fail-closed:归属未知 → 当空(旧 None=私有退役)
])
def test_built_in_users_main_rule(executor, owner, kind, expect_kept):
    from app.services.run_prepare import built_in_users

    payload = {"definition": {"config": {"users": dict(_USERS)}}}
    out = built_in_users(payload, executor_id=executor,
                         scenario_owner_id=owner, project_kind=kind)
    assert bool(out) is expect_kept
    if expect_kept:
        assert out == _USERS


async def test_prepare_exec_main_rule_wired(client):
    """prepare_exec 透传主规则(dispatcher/graph/runner/export 四链的
    共同装配点;executor ≠ owner ⇒ prep.built_in_users 当空)。
    UPC M2:私有区轴 = 真实私有空间(kind 判定)。"""
    from app.core import db as db_module
    from app.services import run_prepare
    from tests.helpers import ensure_fk_users

    # 属主(id=1)与其默认空间 —— 私有区轴的 kind 解析数据源
    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
    async with db_module.SessionLocal() as s:
        from sqlalchemy import select as _sel

        from app.models.project import Project as _Proj

        priv_pid = (await s.execute(_sel(_Proj.id).where(
            _Proj.kind == "private", _Proj.is_default.is_(True),
            _Proj.owner_id == 1))).scalar_one()
    payload = {"definition": {"config": {"users": dict(_USERS)}}}
    prep = await run_prepare.prepare_exec(
        db_module.SessionLocal, payload, owner_id=2,
        scenario_owner_id=1, project_id=priv_pid, with_auth=False)
    assert prep.built_in_users == {}
    prep_own = await run_prepare.prepare_exec(
        db_module.SessionLocal, payload, owner_id=1,
        scenario_owner_id=1, project_id=priv_pid, with_auth=False)
    assert prep_own.built_in_users == _USERS


# ── ② 附加清理:公开与拷贝入口后 payload 无 config.users ────────────
class TestStripping:
    async def test_publish_keeps_original_readers_desensitized(
            self, client: AsyncClient):
        """发布不改原件(作者自己照常用凭证与敏感列,下架无损);非属主
        读面(详情 / draft / 数据集详情 / 数据集列表预览)各自脱敏。"""
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_data_set import ComposerDataSet
        from app.models.composer_scenario import ComposerScenario

        draft = _draft_with_users("sc-w6-pub")
        draft["definition"]["config"]["vars"] = {
            "amount": 1, "api_key": "k", "userToken": "t", "note": "n"}
        h = await role_headers(client, "sc_own")
        await client.post("/api/scenarios", headers=h, json=draft)
        await _inject_users("sc-w6-pub")
        r = await client.post(
            "/api/scenarios/sc-w6-pub/data-sets", headers=h,
            json={"name": "ds", "rows": [
                {"amount": 1, "api_key": "k", "userToken": "t", "note": "n"}]})
        ds_id = r.json()["datasetId"]
        r = await client.post("/api/scenarios/sc-w6-pub/publish", headers=h)
        assert r.status_code == 200
        # S1.3 发布 = 复制:回包是公共副本,凭证/敏感列**落库即无**
        assert r.json()["meta"]["scenarioId"] == "sc-w6-pub-public"
        assert not r.json()["config"].get("users")

        # 原件不动
        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == "sc-w6-pub"))).scalar_one()
            assert row.payload["definition"]["config"]["users"] == _USERS
            ds = (await s.execute(sa_select(ComposerDataSet).where(
                ComposerDataSet.scenario_id == "sc-w6-pub"))).scalar_one()
            assert set(ds.rows[0]) == {"amount", "api_key", "userToken", "note"}

        # 属主读:原样
        r = await client.get("/api/scenarios/sc-w6-pub", headers=h)
        assert r.json()["config"]["users"] == _USERS
        r = await client.get(f"/api/data-sets/{ds_id}", headers=h)
        assert set(r.json()["rows"][0]) == {"amount", "api_key", "userToken", "note"}

        # 非属主读**公共副本**:落库即无凭证、数据集敏感列剥
        h_o = await role_headers(client, "sc_rdr", role="user")
        copy_sid = "sc-w6-pub-public"
        r = await client.get(f"/api/scenarios/{copy_sid}", headers=h_o)
        assert r.status_code == 200 and not r.json()["config"].get("users")
        r = await client.get(f"/api/scenarios/{copy_sid}/draft", headers=h_o)
        assert not r.json()["definition"]["config"].get("users")
        from sqlalchemy import select as _sel

        from app.models.composer_data_set import ComposerDataSet as _DS
        async with db_module.SessionLocal() as s2:
            copy_ds = (await s2.execute(_sel(_DS.dataset_id).where(
                _DS.scenario_id == copy_sid))).scalar_one()
        r = await client.get(f"/api/data-sets/{copy_ds}", headers=h_o)
        assert r.status_code == 200
        assert r.json()["rows"] == [{"amount": 1, "note": "n"}]

        # 下架后属主数据完好(此前发布即删列,下架恢复不了)
        await client.post("/api/scenarios/sc-w6-pub/unpublish", headers=h)
        r = await client.get(f"/api/data-sets/{ds_id}", headers=h)
        assert set(r.json()["rows"][0]) == {"amount", "api_key", "userToken", "note"}

    async def test_ref_reader_dataset_list_preview_redacted(
            self, client: AsyncClient):
        """引用闭包读者的数据集列表预览剥敏感列(属主原样)。"""
        h_owner = await role_headers(client, "sc_lpo")
        await client.post("/api/scenarios", headers=h_owner,
                          json=_draft_with_vars("sc-w6-lp"))
        await _inject_users("sc-w6-lp")
        await client.post(
            "/api/scenarios/sc-w6-lp/data-sets", headers=h_owner,
            json={"name": "ds", "rows": [{"amount": 1, "password": "pw"}]})
        # S7.4:引用闭包退役 —— copy 副本的数据集敏感列在拷贝时已剥,
        # 属主读原件仍见明文
        await role_headers(client, "sc_lpr", role="user")
        roster = (await client.get(
            "/api/users/roster", headers=h_owner)).json()["items"]
        rid = next(u["id"] for u in roster if u["username"] == "sc_lpr")
        r = await client.post("/api/shares", headers=h_owner, json={
            "resourceType": "scenario", "resourceId": "sc-w6-lp",
            "granteeUserId": rid, "mode": "copy"})
        assert r.status_code == 201, r.text
        copy_sid = r.json()["scenarioId"]
        h_r = await role_headers(client, "sc_lpr", role="user")
        r = await client.get(f"/api/data-sets?scenarioId={copy_sid}",
                             headers=h_r)
        assert r.json()[0]["preview"] == [{"amount": 1}]
        r = await client.get("/api/data-sets?scenarioId=sc-w6-lp",
                             headers=h_owner)
        assert r.json()[0]["preview"] == [{"amount": 1, "password": "pw"}]

    async def test_copy_strips_users(self, client: AsyncClient):
        """「复制到我的」剥离(引用转副本/分享拷贝/suite fork 全走
        copy_scenario 同一单点)。"""
        h_owner = await role_headers(client, "sc_cpo")
        await client.post("/api/scenarios", headers=h_owner,
                          json=_draft_with_users("sc-w6-cp"))
        await _inject_users("sc-w6-cp")
        h_other = await role_headers(client, "sc_cpc", role="user")
        # S7.4:副本分享(跨属主拷贝,源头凭证在场 —— 拷贝剥离正是为这条路径)
        roster = (await client.get(
            "/api/users/roster", headers=h_owner)).json()["items"]
        other_id = next(u["id"] for u in roster
                        if u["username"] == "sc_cpc")
        r = await client.post("/api/shares", headers=h_owner, json={
            "resourceType": "scenario", "resourceId": "sc-w6-cp",
            "granteeUserId": other_id, "mode": "copy"})
        assert r.status_code == 201, r.text
        new_sid = r.json()["scenarioId"]
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario

        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == new_sid))).scalar_one()
            cfg = (row.payload or {}).get("definition", {}).get("config", {})
            assert not cfg.get("users")

    async def test_self_save_as_strips_users_keeps_dataset(
            self, client: AsyncClient):
        """拍板 #5(2026-11-20):同属主「另存为」同样清空 config.users
        (副本 = 新建,验收口径「新场景 users 恒空」全局一致);数据集
        敏感列同属主保留(拍板只覆盖 users 面,原件含存量明文基座仍在
        属主手里)。"""
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_data_set import ComposerDataSet
        from app.models.composer_scenario import ComposerScenario

        h = await role_headers(client, "sc_sav")
        await client.post("/api/scenarios", headers=h,
                          json=_draft_with_vars("sc-w6-sav"))
        await _inject_users("sc-w6-sav")
        await client.post(
            "/api/scenarios/sc-w6-sav/data-sets", headers=h,
            json={"name": "ds", "rows": [{"amount": 1, "password": "pw"}]})
        # 切片 12(D5):另存为走项目路径复制 —— 源在本人默认私有空间,
        # srcPid = target = 该空间(复制到我的的目标)
        from app.models.user import User

        async with db_module.SessionLocal() as s:
            uid = (await s.execute(sa_select(User.id).where(
                User.username == "sc_sav"))).scalar_one()
            space = await default_space_id(s, uid)
            src_pid = await scenario_project_id(s, "sc-w6-sav")
        r = await client.post(
            f"/api/projects/{src_pid}/scenarios/sc-w6-sav/copy",
            headers=h, json={"name": "my copy", "targetProjectId": space})
        assert r.status_code == 201, r.text
        new_sid = r.json()["meta"]["scenarioId"]

        async with db_module.SessionLocal() as s:
            row = (await s.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id == new_sid))).scalar_one()
            cfg = (row.payload or {}).get("definition", {}).get("config", {})
            assert not cfg.get("users")
            ds = (await s.execute(sa_select(ComposerDataSet).where(
                ComposerDataSet.scenario_id == new_sid))).scalar_one()
            assert ds.rows == [{"amount": 1, "password": "pw"}]

    async def test_cross_owner_copy_strips_dataset_columns(
            self, client: AsyncClient):
        """跨属主拷贝(引用转副本)数据集敏感列剥、非敏感列保留。"""
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_data_set import ComposerDataSet

        h_owner = await role_headers(client, "sc_cdo")
        await client.post("/api/scenarios", headers=h_owner,
                          json=_draft_with_vars("sc-w6-cd"))
        await _inject_users("sc-w6-cd")
        await client.post(
            "/api/scenarios/sc-w6-cd/data-sets", headers=h_owner,
            json={"name": "ds", "rows": [{"amount": 1, "password": "pw"}]})
        await role_headers(client, "sc_cdc", role="user")
        roster = (await client.get(
            "/api/users/roster", headers=h_owner)).json()["items"]
        other_id = next(u["id"] for u in roster if u["username"] == "sc_cdc")
        r = await client.post("/api/shares", headers=h_owner, json={
            "resourceType": "scenario", "resourceId": "sc-w6-cd",
            "granteeUserId": other_id, "mode": "copy"})
        assert r.status_code == 201, r.text
        new_sid = r.json()["scenarioId"]
        async with db_module.SessionLocal() as s:
            ds = (await s.execute(sa_select(ComposerDataSet).where(
                ComposerDataSet.scenario_id == new_sid))).scalar_one()
            assert ds.rows == [{"amount": 1}]

    async def test_suite_fork_members_stripped(self, client: AsyncClient):
        """suite fork(deep_copy_suite 三入口之一)成员副本剥离。"""
        h_owner = await role_headers(client, "sc_spo")
        await client.post("/api/scenarios", headers=h_owner,
                          json=_draft_with_users("sc-w6-su"))
        await _inject_users("sc-w6-su")
        r = await client.post("/api/suites", headers=h_owner,
                              json={"name": "w6-suite", "description": ""})
        sid = r.json()["suiteId"]
        await client.post(f"/api/suites/{sid}/members", headers=h_owner,
                          json={"scenarioIds": ["sc-w6-su"],})
        h_other = await role_headers(client, "sc_spc", role="user")
        # 私有 suite + 引用分享 → 被分享人深拷贝(三入口之一;
        # 公共路径的成员在级联发布时已剥,这里钉私有源头不外带)
        roster = (await client.get(
            "/api/users/roster", headers=h_owner)).json()["items"]
        other_id = next(u["id"] for u in roster
                        if u["username"] == "sc_spc")
        r = await client.post("/api/shares", headers=h_owner, json={
            "resourceType": "suite", "resourceId": str(sid),
            "granteeUserId": other_id, "mode": "copy"})
        assert r.status_code == 201, r.text
        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.composer_scenario import ComposerScenario

        async with db_module.SessionLocal() as s:
            rows = (await s.execute(sa_select(ComposerScenario).where(
                ComposerScenario.scenario_id.like("sc-w6-su-copy-%"))
            )).scalars().all()
            assert rows, "副本成员应在"
            for row in rows:
                cfg = (row.payload or {}).get(
                    "definition", {}).get("config", {})
                assert not cfg.get("users")

    async def test_import_strips_users_regression(self):
        """④ 导入路径既有剥离(P2:config.users 不落库)的回归钉。"""
        from app.services import scenario_import, scenario_store
        from app.services.scenario_store import strip_builtin_credentials

        # 敏感启发单源钉(W6 review):导入的敏感路径正则与数据集
        # 敏感列正则是同一对象,防两张表漂移
        assert (scenario_import._SENSITIVE_RE
                is scenario_store.SENSITIVE_COLUMN_RE)

        payload = {"definition": {"config": {
            "users": dict(_USERS), "timePolicy": {}}}}
        out = strip_builtin_credentials(payload)
        assert not out["definition"]["config"].get("users")
        # 幂等 + 无 users 时不动
        assert strip_builtin_credentials(out) is out
        assert strip_builtin_credentials(
            {"definition": {"config": {}}})["definition"]["config"] == {}


# ── ⑤ 预检三条件告警(钉「不吵」)──────────────────────────────────
class TestPrecheckAlarm:
    async def _mk_private_with_users(self, client, owner_h,
                                     member_uname: str | None = None,
                                     owner_uname: str = "al_own") -> None:
        """S7.4:非属主通道改项目成员(member_uname 给出时建项目场景)。"""
        if member_uname is None:
            await client.post("/api/scenarios", headers=owner_h,
                              json=_draft_with_users("sc-w6-al"))
            await _inject_users("sc-w6-al")
            return
        await _project_scenario(
            client, owner_h, owner_uname, member_uname,
            _draft_with_users("sc-w6-al"))
        await _inject_users("sc-w6-al")

    async def _precheck(self, client, h, sid: str) -> dict:
        r = await client.post("/api/run/precheck", headers=h,
                              json=[{"scenarioId": sid, "schemeId": "default"}])
        assert r.status_code == 200, r.text
        return r.json()[0]

    async def test_all_three_conditions_alarm(self, client: AsyncClient):
        """① 执行人≠属主 + ② 场景有内置凭证 + ③ 执行人自己解析不到
        → builtinAuthShadowed 列出别名。"""
        h_owner = await role_headers(client, "al_own")
        await self._mk_private_with_users(client, h_owner, "al_bob")
        # S7.4:bob 经项目成员通道(执行人 ≠ 属主成立)
        h_bob = await role_headers(client, "al_bob", role="user")
        out = await self._precheck(client, h_bob, "sc-w6-al")
        assert out["builtinAuthShadowed"] == ["gitlab"]

    async def test_no_alarm_when_owner_self(self, client: AsyncClient):
        """条件①不满足(属主自查):场景有凭证、别名也缺 → 仍不告警
        (属主执行内置凭证生效,不构成「会被当空」的预警)。"""
        h_owner = await role_headers(client, "al_ow2")
        await self._mk_private_with_users(client, h_owner)
        out = await self._precheck(client, h_owner, "sc-w6-al")
        assert out["builtinAuthShadowed"] == []

    async def test_no_alarm_when_no_builtin_users(self, client: AsyncClient):
        """条件②不满足(场景无内置凭证)。"""
        h_owner = await role_headers(client, "al_ow3")
        await client.post("/api/scenarios", headers=h_owner,
                          json=make_draft("sc-w6-al", steps=[_GET_STEP]))
        h_other = await register_and_login(client, "al_o3", "alpass12345")
        # 公共场景保证 other 可读
        from tests.inbound_fixtures import publish_scenario

        await publish_scenario("sc-w6-al")
        out = await self._precheck(client, h_other, "sc-w6-al")
        assert out["builtinAuthShadowed"] == []

    async def test_no_alarm_when_executor_has_own_credentials(
            self, client: AsyncClient):
        """条件③不满足(执行人自己的认证会话里有同名别名)。"""
        h_owner = await role_headers(client, "al_ow4")
        await self._mk_private_with_users(client, h_owner, "al_ex4",
                                          owner_uname="al_ow4")
        h_exec = await role_headers(client, "al_ex4", role="user")
        # 执行人自有可解账户(条目 gitlab → 本人池)
        from sqlalchemy import text as _txt

        from .conftest import seed_identity_fixture
        async with db_module.SessionLocal() as db:
            uid = (await db.execute(_txt(
                "SELECT id FROM users WHERE username = :u"),
                {"u": "al_ex4"})).scalar()
            await seed_identity_fixture(
                db, alias="gitlab", username="u", password="p",
                service="sc-w6-al-svc", owner_id=uid)
        out = await self._precheck(client, h_exec, "sc-w6-al")
        assert out["builtinAuthShadowed"] == []


# ── ⑥ 执行侧非属主脱敏(原件不剥之后的执行兜底)──────────────────────
class TestForeignExecutionDesensitized:
    async def _run_capture(self, client, monkeypatch, h, ds_id) -> tuple:
        import asyncio

        from app.core import db as db_module
        from app.models.execution import ExecutionSnapshot
        from app.services import run_dispatcher as rd

        cap: list[dict] = []

        async def _fake_fanout(*, db_factory, execution_id, **kw):
            cap.append(kw)
            await rd.transition_with_retry(
                db_factory, execution_id, rd.STATUS_DONE)

        monkeypatch.setattr(rd, "_fanout", _fake_fanout)
        r = await client.post("/api/runs", headers=h, json={
            "scenarioId": "sc-w6-ex", "dataSetIds": [ds_id]})
        assert r.status_code == 201, r.text
        eid = r.json()["executionId"]
        for _ in range(200):
            if cap:
                break
            await asyncio.sleep(0.05)
        assert cap, "fanout 未被调度"
        async with db_module.SessionLocal() as s:
            snap = (await s.get(ExecutionSnapshot, eid)).source_snapshot
        return cap[-1], snap

    async def test_member_executor_gets_desensitized_shapes(
            self, client: AsyncClient, monkeypatch):
        """S7.4:非属主执行人经项目成员通道(W6:非属主 = 内置凭证当空)。"""
        from .helpers import seed_service_runtime
        await seed_service_runtime("svc")   # M3 §8.5:派发硬门地址落点
        h_owner = await role_headers(client, "ex_own")
        # 场景建在项目内(凭证源头保留),ex_ref 拉为成员
        await _project_scenario(client, h_owner, "ex_own", "ex_ref",
                                _draft_with_vars("sc-w6-ex"))
        await _inject_users("sc-w6-ex")
        r = await client.post(
            "/api/scenarios/sc-w6-ex/data-sets", headers=h_owner,
            json={"name": "ds", "rows": [{"amount": 1, "password": "pw"}]})
        ds_id = r.json()["datasetId"]

        # 属主自跑:落库的两份副本(快照 / 任务参数)也不带 config.users
        # (第二十八轮评审 P1-02:落库的场景载荷副本不分属主一律不带历史
        # 明文;执行链自 v2.10 §11.1 起不吃它);数据集敏感列照旧原样进执行
        kw, snap = await self._run_capture(client, monkeypatch, h_owner, ds_id)
        assert not snap["definition"]["config"].get("users")
        assert not kw["scenario_payload"]["definition"]["config"].get("users")
        assert kw["datasets"][0]["rows"][0][1] == {"amount": 1, "password": "pw"}

        # 成员执行人:config.users 同样没有,数据集敏感列剥
        h_ref = await role_headers(client, "ex_ref", role="user")
        kw, snap = await self._run_capture(client, monkeypatch, h_ref, ds_id)
        assert not snap["definition"]["config"].get("users")
        assert not kw["scenario_payload"]["definition"]["config"].get("users")
        assert kw["datasets"][0]["rows"][0][1] == {"amount": 1}
        # 剥的是副本:场景原件不动(属主导出面照旧带自有明文)
        r = await client.get("/api/scenarios/sc-w6-ex/draft", headers=h_owner)
        assert r.status_code == 200, r.text
        assert r.json()["definition"]["config"]["users"] == _USERS


async def test_graph_units_strip_rows_for_foreign_runner(
        client: AsyncClient):
    """graph 编排单元:执行人 ≠ 场景属主 → 选中行的敏感列不进合成
    场景;属主自跑原样。"""
    import json

    from app.core import db as db_module
    from app.services import graph_dispatch

    h = await role_headers(client, "gx_own")
    await client.post("/api/scenarios", headers=h,
                      json=_draft_with_vars("sc-w6-gx"))
    await _inject_users("sc-w6-gx")
    r = await client.post(
        "/api/scenarios/sc-w6-gx/data-sets", headers=h,
        json={"name": "ds", "rows": [{"amount": 7, "password": "pw-secret"}]})
    ds_id = r.json()["datasetId"]
    from sqlalchemy import select as sa_select

    from app.models.user import User

    async with db_module.SessionLocal() as s:
        owner_id = (await s.execute(sa_select(User.id).where(
            User.username == "gx_own"))).scalar_one()
    unit = {"ref": "u1", "scenarioId": "sc-w6-gx",
            "row": {"datasetId": ds_id, "rowIndex": 0}}

    async with db_module.SessionLocal() as s:
        own = await graph_dispatch.resolve_graph_units(s, [unit], owner_id)
        foreign = await graph_dispatch.resolve_graph_units(
            s, [unit], owner_id + 999)
    assert "pw-secret" in json.dumps(own[0]["composed"], default=str)
    assert "pw-secret" not in json.dumps(foreign[0]["composed"], default=str)


# ── ⑦ suite 预检同算内置凭证告警(此前只有单场景预检算)──────────────
async def test_suite_validate_reports_builtin_auth_shadowed(
        client: AsyncClient):
    h_owner = await role_headers(client, "sv_own")
    # S7.4:场景/套件建在项目内,sv_bob 拉为成员(非属主执行人)
    await role_headers(client, "sv_bob", role="user")   # 先注册再查 roster
    h_admin = await role_headers(client, "sv_padm", role="admin")
    roster = (await client.get(
        "/api/users/roster", headers=h_admin)).json()["items"]
    own_id = next(u["id"] for u in roster if u["username"] == "sv_own")
    bob_id = next(u["id"] for u in roster if u["username"] == "sv_bob")
    r = await client.post("/api/projects", headers=h_admin, json={
        "name": "p-sv", "firstAdminUserId": own_id})
    pid = r.json()["id"]
    await client.post(f"/api/projects/{pid}/members", headers=h_owner,
                      json={"userId": bob_id, "role": "member"})
    # 切片 12(D6):项目内创建走项目路径(场景与套件)
    await client.post(
        f"/api/projects/{pid}/scenarios", headers=h_owner,
        json=_draft_with_users("sc-w6-sv"))
    await _inject_users("sc-w6-sv")
    r = await client.post(f"/api/projects/{pid}/suites", headers=h_owner,
                          json={"name": "w6-sv", "description": ""})
    sid = r.json()["suiteId"]
    await client.post(f"/api/suites/{sid}/members", headers=h_owner,
                      json={"scenarioIds": ["sc-w6-sv"],})

    # 属主自查:不告警
    r = await client.post(f"/api/suites/{sid}/validate", headers=h_owner)
    assert r.status_code == 200, r.text
    assert not [i for i in r.json()["items"]
                if i["code"] == "builtin_auth_shadowed"]

    # 成员 bob 预检列出缺的别名
    h_bob = await role_headers(client, "sv_bob", role="user")
    r = await client.post(f"/api/suites/{sid}/validate", headers=h_bob)
    assert r.status_code == 200, r.text
    hits = [i for i in r.json()["items"]
            if i["code"] == "builtin_auth_shadowed"]
    assert hits and hits[0]["units"] == ["sc-w6-sv"]
    assert "gitlab" in hits[0]["message"]


# ── ⑧ 最终产物零作者凭证(断言产物,不断言中间层)───────────────────
# 此前用例只钉 prep.built_in_users 与数据集行(中间层);materialize 以
# converted.config.users 为合并基座,作者明文照样进产物 —— 这里逐条链
# 断言**最终产物**(导出回包 / suite 编排单元 / 订阅执行 case / 单场景
# case.json)。plate convert 用 echo:converted 原样带回 config.users,
# 与真实 plate 同形(泄漏正是经由这里)。
_SECRET = "author-secret-pw-9f3"
_SECRET_USERS = {"gitlab": {"url": "https://git.example", "username": "author-acct",
                            "password": _SECRET, "token_type": "Bearer",
                            "expires_in": 7200}}


async def _project_scenario(client, h_owner, owner_uname: str,
                            member_uname: str, draft: dict) -> None:
    """S7.4 后构造「执行人 ≠ 属主」的正规通道:场景建在项目内
    (凭证源头保留 —— 脱敏/告警用例的前提),member_uname 拉进项目。"""
    await role_headers(client, member_uname, role="user")  # 先注册再查 roster
    h_admin = await role_headers(client, f"pa_{member_uname}", role="admin")
    roster = (await client.get(
        "/api/users/roster", headers=h_admin)).json()["items"]
    owner_id = next(u["id"] for u in roster
                    if u["username"] == owner_uname)
    member_id = next(u["id"] for u in roster
                     if u["username"] == member_uname)
    r = await client.post("/api/projects", headers=h_admin, json={
        "name": f"p-{member_uname}", "firstAdminUserId": owner_id})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    # 切片 12(D6):项目内创建走项目路径
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=h_owner, json=draft)
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/members", headers=h_owner,
                          json={"userId": member_id, "role": "member"})
    assert r.status_code == 201, r.text


def _echo_convert(monkeypatch):
    from app.services import plate_client as pc

    async def _fake_convert(scenario):
        return {"consumer": "platform", "converted": dict(scenario)}
    monkeypatch.setattr(pc, "convert", _fake_convert)


async def _mk_secret_scenario(client, h, sid: str, *, public: bool = False,
                               project_id: int | None = None):
    """§3.5 闸落地后铺底走「干净 POST + 直写行注入」(模拟存量行)。
    切片 12:项目内创建走项目路径(全局 ?projectId= 已退役)。"""
    draft = make_draft(sid, steps=[_GET_STEP])
    if project_id is None:
        r = await client.post("/api/scenarios", headers=h, json=draft)
    else:
        r = await client.post(f"/api/projects/{project_id}/scenarios",
                              headers=h, json=draft)
    assert r.status_code in (200, 201), r.text
    await _inject_users(sid, dict(_SECRET_USERS))
    if public:
        from tests.inbound_fixtures import publish_scenario

        await publish_scenario(sid)


class TestFinalProductsNoAuthorCredentials:
    async def test_export_by_non_owner(self, client: AsyncClient, monkeypatch):
        """导出:任何登录用户导出他人公共场景 —— 产物无作者明文;属主
        导出照旧带(10-14 口径,行为不变)。"""
        _echo_convert(monkeypatch)
        h_owner = await role_headers(client, "fp_exo")
        await _mk_secret_scenario(client, h_owner, "sc-fp-ex", public=True)
        h_o = await role_headers(client, "fp_exr", role="user")
        # S1.3:非属主只能读公共副本(原件恒私有);副本落库即无明文
        r = await client.get(
            "/api/scenarios/sc-fp-ex-public/export", headers=h_o)
        assert r.status_code == 200, r.text
        assert _SECRET not in r.text and "author-acct" not in r.text
        r = await client.get("/api/scenarios/sc-fp-ex/export", headers=h_owner)
        assert r.status_code == 200, r.text
        assert r.json()["config"]["users"] == _SECRET_USERS

    async def test_suite_graph_unit_for_non_owner(
            self, client: AsyncClient, monkeypatch):
        """suite graph 编排:非属主组装出的单元场景无作者 config.users;
        属主组装同样无 —— v2.10 §11.1 起执行链不吃内置凭证(禁止资产
        内嵌秘密,改授权凭证引用),属主执行也一样走凭证池;明文仅剩
        导出面携带(10-14 口径,见 test_export_owner)。"""
        import json

        from sqlalchemy import select as sa_select

        from app.core import db as db_module
        from app.models.user import User
        from app.services import graph_dispatch

        _echo_convert(monkeypatch)
        h_owner = await role_headers(client, "fp_gro")
        await _mk_secret_scenario(client, h_owner, "sc-fp-gr")
        await role_headers(client, "fp_grr", role="user")
        async with db_module.SessionLocal() as s:
            ids = dict((await s.execute(sa_select(User.username, User.id).where(
                User.username.in_(["fp_gro", "fp_grr"])))).all())
        spec = {"mode": "chain",
                "units": [{"ref": "a", "scenarioId": "sc-fp-gr"}]}
        async with db_module.SessionLocal() as s:
            foreign = await graph_dispatch.materialize_graph(
                s, ids["fp_grr"], spec)
        assert _SECRET not in json.dumps(foreign, default=str)
        async with db_module.SessionLocal() as s:
            own = await graph_dispatch.materialize_graph(s, ids["fp_gro"], spec)
        # 新契约(§11.1):属主执行的编排单元同样不带内嵌基座
        assert own["units"][0]["scenario"]["config"]["users"] == {}

    async def test_single_run_case_file_for_ref_executor(
            self, client: AsyncClient, monkeypatch):
        """单场景执行:引用执行人落盘的 case.json 无作者明文。"""
        import asyncio
        from pathlib import Path

        from tests import _fake_engine as fe  # B6③:假引擎缝(legacy 链退役)
        from tests.helpers import launch_ok

        _echo_convert(monkeypatch)
        cases: list[str] = []

        async def _fake_launch(case_path, **kw):
            cases.append(Path(case_path).read_text(encoding="utf-8"))
            return launch_ok()
        monkeypatch.setattr(fe, "launch", _fake_launch)

        from .helpers import seed_service_runtime
        await seed_service_runtime("svc")   # M3 §8.5:派发硬门地址落点
        h_owner = await role_headers(client, "fp_sro")
        # S7.4:项目成员执行人(场景建在项目内,凭证源头保留)
        await role_headers(client, "fp_srr", role="user")  # 先注册再查 roster
        h_admin = await role_headers(client, "fp_padm", role="admin")
        roster = (await client.get(
            "/api/users/roster", headers=h_admin)).json()["items"]
        own_id = next(u["id"] for u in roster if u["username"] == "fp_sro")
        rid = next(u["id"] for u in roster if u["username"] == "fp_srr")
        r = await client.post("/api/projects", headers=h_admin, json={
            "name": "p-fp", "firstAdminUserId": own_id})
        pid = r.json()["id"]
        await client.post(f"/api/projects/{pid}/members", headers=h_owner,
                          json={"userId": rid, "role": "member"})
        await _mk_secret_scenario(client, h_owner, "sc-fp-sr",
                                  project_id=pid)
        h_ref = await role_headers(client, "fp_srr", role="user")
        r = await client.post("/api/runs", headers=h_ref, json={
            "scenarioId": "sc-fp-sr", "dataSetIds": []})
        assert r.status_code == 201, r.text
        for _ in range(200):
            if cases:
                break
            await asyncio.sleep(0.05)
        assert cases, "case.json 未落盘"
        assert _SECRET not in cases[-1] and "author-acct" not in cases[-1]
