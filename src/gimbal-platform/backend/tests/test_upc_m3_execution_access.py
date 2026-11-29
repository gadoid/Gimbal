"""切片 3C(AC-53 历史读取)读面矩阵:execution_access 双键门。

冻结设计 §13.2 / D12 / 验收 12 的直接证据:

* 前置门:双键(``project_uid_snapshot = projects.project_uid AND
  project_id_snapshot = projects.id``)定位 + 生命周期门(active/
  archived 可读,deleting / delete_failed / 物理删除拒绝);
* 当前主体读权:原执行人 / 原所有者 / 原成员身份不单独赋权 ——
  撤权即失读;Token 匹配也须过门(个人令牌随属主当前读权);
* ad_hoc 例外:principal_id_snapshot 定位,本人 / 本人个人令牌可读;
* 缺键 fail-closed:只在本文件做单元级验证(0073 约束下非 ad_hoc
  行落库即带双键,真实 PG 造不出缺键行);
* SSE 建流判定 + 每轮重验失权关流;rerun 双权(历史读权 + 目标
  执行权,归档项目禁止回放)。

生命周期状态在本片用直写验证(3C 口径);真实删除流转由切片 4
补齐(计划「3C 用直写生命周期状态验证读面,切片 4 补真实删除流转」)。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from app.core import db as db_module
from app.models.execution import Execution
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.services.access_token import Principal
from app.services.execution_access import can_view_execution
from httpx import AsyncClient
from sqlalchemy import delete as sa_delete
from sqlalchemy import insert as sa_insert
from sqlalchemy import select as sa_select
from sqlalchemy import update as sa_update

from tests.execution_seed import seed_execution
from tests.helpers import mk_normal_project, register_and_login

# ── 公共布景 ────────────────────────────────────────────────────


def _gtk(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa_select(User.id).where(
            User.username == username))).scalar_one()


async def _seed_proj_exec(
    *, owner_id: int, project_id: int, token_id: int | None = None,
    batch_id: str | None = None, scenario_id: str = "sc-m3c",
    status: str = "done",
) -> int:
    """项目内执行种子(真实双键 —— seed_execution 解析真实 project_uid)。"""
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(
            s, scenario_id=scenario_id, owner_id=owner_id,
            project_id=project_id, status=status, total_runs=1, passed=1,
            token_id=token_id, batch_id=batch_id, config_json={})
        s.add(ex)
        await s.commit()
        return ex.id


async def _seed_adhoc_exec(*, principal_id: int) -> int:
    """ad_hoc 种子:无项目、principal_id_snapshot 定位(0073 约束族)。"""
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(
            s,
            kind="ad_hoc", source_id="adhoc-m3c-run",
            owner_id=principal_id, principal_id_snapshot=principal_id,
            status="done", total_runs=1, passed=1, config_json={})
        s.add(ex)
        await s.commit()
        return ex.id


async def _set_project_status(project_id: int, status: str) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa_update(Project).where(
            Project.id == project_id).values(status=status))
        await s.commit()


async def _drop_project_row(project_id: int) -> None:
    """物理删除项目行(3C 直写布景:双键悬空的物理删除腿)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ProjectMember).where(
            ProjectMember.project_id == project_id))
        await s.execute(sa_delete(Project).where(Project.id == project_id))
        await s.commit()


async def _remove_member(project_id: int, user_id: int) -> None:
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id))
        await s.commit()


async def _mk_scenario(project_id: int, *, owner_id: int,
                       scenario_id: str) -> None:
    """项目内场景行(rerun 目标执行权腿的布景)。"""
    from app.models.composer_scenario import ComposerScenario

    async with db_module.SessionLocal() as s:
        s.add(ComposerScenario(
            scenario_id=scenario_id, owner_id=owner_id, owner_name="m3c",
            project_id=project_id, payload={},
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC)))
        await s.commit()


async def _m3c_stage(client: AsyncClient) -> tuple[int, int, int, int]:
    """(exec_id, peer_id, out_id, project_id):两成员 + 路人 + 普通项目。"""
    await register_and_login(client, "m3c_exec", "pw123456")
    await register_and_login(client, "m3c_peer", "pw123456")
    await register_and_login(client, "m3c_out", "pw123456")
    pid = await mk_normal_project("m3c-proj", members={
        "m3c_exec": "member", "m3c_peer": "member"})
    return (await _uid("m3c_exec"), await _uid("m3c_peer"),
            await _uid("m3c_out"), pid)


# ── 单元:缺键 fail-closed(不经 PG —— 0073 约束下造不出缺键行)──


class TestMissingKeysFailClosed:
    def _principal(self, uid: int = 1) -> Principal:
        return Principal(user=User(id=uid, username="u", role="user",
                                   is_active=True), identity_mode="personal")

    async def test_missing_keys_rejected(self):
        """非 ad_hoc 行双键全缺 → 一律拒绝(fail-closed;D12)。"""
        ex = Execution(source_type="scenario", source_id="sc-x",
                       scenario_id="sc-x", principal_id_snapshot=1,
                       status="done")
        # session 不被触碰:缺键在 locate_project 首行短路
        assert await can_view_execution(self._principal(), ex, None) is False

    async def test_half_key_rejected(self):
        ex = Execution(source_type="scenario", source_id="sc-x",
                       scenario_id="sc-x", principal_id_snapshot=1,
                       status="done", project_id_snapshot=7,
                       project_uid_snapshot=None)
        assert await can_view_execution(self._principal(), ex, None) is False

    async def test_adhoc_without_keys_readable_by_principal(self):
        """ad_hoc 是唯一合法缺键来源:principal 命中即读,无需项目。"""
        ex = Execution(source_type="ad_hoc", source_id="r-x",
                       principal_id_snapshot=1, status="done")
        assert await can_view_execution(self._principal(1), ex, None) is True
        assert await can_view_execution(self._principal(2), ex, None) is False


# ── §13.2 生命周期矩阵(直写状态;切片 4 补真实流转)────────────


class TestLifecycleMatrix:
    async def test_archived_keeps_current_auth_read(self, client):
        """归档:当前授权读取保留;回放被拒(归档项目禁止新执行)。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        await _mk_scenario(pid, owner_id=exec_id, scenario_id="sc-m3c")
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)
        await _set_project_status(pid, Project.STATUS_ARCHIVED)

        h_peer = await register_and_login(client, "m3c_peer", "pw123456")
        assert (await client.get(
            f"/api/executions/{eid}", headers=h_peer)).status_code == 200
        # 列表/summary/计数照常(聚合不绕门也不误伤归档)
        body = (await client.get("/api/executions", headers=h_peer)).json()
        assert any(e["id"] == eid for e in body["items"])
        r = await client.get("/api/executions/summary",
                             params={"projectId": pid}, headers=h_peer)
        assert r.status_code == 200 and r.json()["totalExecutions"] == 1
        assert (await client.get(
            f"/api/executions/{eid}/events/counts",
            headers=h_peer)).status_code == 200
        # rerun:历史读权过、目标执行权因项目态被拒(§13.2 回放禁令)
        h_exec = await register_and_login(client, "m3c_exec", "pw123456")
        r = await client.post(f"/api/executions/{eid}/rerun", headers=h_exec)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "project_not_active"

    @pytest.mark.parametrize("status", ["deleting", "delete_failed"])
    async def test_disposal_states_reject_everybody(self, client, status):
        """删除态/删除失败:所有普通数据面主体均拒绝(直接寻址 404,
        列表/计数/聚合排除 —— AC-53「分别断言」)。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)
        await _set_project_status(pid, status)

        # 原执行人本人(JWT)与成员同样拒绝:身份不单独赋权
        for who in ("m3c_exec", "m3c_peer"):
            h = await register_and_login(client, who, "pw123456")
            assert (await client.get(
                f"/api/executions/{eid}", headers=h)).status_code == 404, who
            assert (await client.get(
                f"/api/executions/{eid}/rows", headers=h)).status_code == 404
            assert (await client.get(
                f"/api/executions/{eid}/events", headers=h)).status_code == 404
            assert (await client.get(
                f"/api/executions/{eid}/report", headers=h)).status_code == 404
            assert (await client.get(
                f"/api/executions/{eid}/events/counts",
                headers=h)).status_code == 404
            assert (await client.get(
                f"/api/executions/{eid}/scenario-snapshot",
                headers=h)).status_code == 404
            body = (await client.get(
                "/api/executions", headers=h)).json()
            assert not any(e["id"] == eid for e in body["items"]), who
        # summary 项目面 404(不泄露)
        h = await register_and_login(client, "m3c_exec", "pw123456")
        assert (await client.get(
            "/api/executions/summary", params={"projectId": pid},
            headers=h)).status_code == 404

    async def test_physically_deleted_project_rejected(self, client):
        """物理删除:双键在库里已无匹配项目行 → 一律拒绝。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)
        await _drop_project_row(pid)

        h = await register_and_login(client, "m3c_exec", "pw123456")
        assert (await client.get(
            f"/api/executions/{eid}", headers=h)).status_code == 404
        body = (await client.get("/api/executions", headers=h)).json()
        assert not any(e["id"] == eid for e in body["items"])

    async def test_same_numeric_id_rebuild_no_inheritance(self, client):
        """同数字 ID 重建:新项目(uid 不同)不继承旧历史(§13.2 项目
        身份不可复用)。"""
        exec_id, _, out_id, pid = await _m3c_stage(client)
        old_uid = None
        async with db_module.SessionLocal() as s:
            old_uid = (await s.execute(sa_select(Project.project_uid).where(
                Project.id == pid))).scalar_one()
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)
        await _drop_project_row(pid)

        # 同数字 ID 重建为 outsider 的私有空间(uid 必然不同)
        import uuid as _uuid
        async with db_module.SessionLocal() as s:
            await s.execute(sa_insert(Project).values(
                id=pid, project_uid=_uuid.uuid4(), name="m3c-rebuilt",
                kind=Project.KIND_PRIVATE, owner_id=out_id,
                status=Project.STATUS_ACTIVE, description=""))
            await s.commit()
            new_uid = (await s.execute(sa_select(Project.project_uid).where(
                Project.id == pid))).scalar_one()
        assert new_uid != old_uid

        # 原执行人(已无项目)与重建后的属主都读不到旧执行
        for who in ("m3c_exec", "m3c_out"):
            h = await register_and_login(client, who, "pw123456")
            assert (await client.get(
                f"/api/executions/{eid}", headers=h)).status_code == 404, who
        # 新项目里新发起的执行照常可读(不因同 ID 受牵连)
        eid2 = await _seed_proj_exec(owner_id=out_id, project_id=pid,
                                     scenario_id="sc-m3c-new")
        h = await register_and_login(client, "m3c_out", "pw123456")
        assert (await client.get(
            f"/api/executions/{eid2}", headers=h)).status_code == 200


# ── 撤权与令牌 ──────────────────────────────────────────────────


class TestRevocationAndTokens:
    async def test_executor_removed_loses_read(self, client):
        """原执行人撤权:立即不可见(§13.2 矩阵列「已移出成员、失权
        执行人」)—— detail/列表/计数/rerun 全读面。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        await _mk_scenario(pid, owner_id=exec_id, scenario_id="sc-m3c")
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)
        h_exec = await register_and_login(client, "m3c_exec", "pw123456")
        assert (await client.get(
            f"/api/executions/{eid}", headers=h_exec)).status_code == 200

        await _remove_member(pid, exec_id)
        assert (await client.get(
            f"/api/executions/{eid}", headers=h_exec)).status_code == 404
        body = (await client.get("/api/executions", headers=h_exec)).json()
        assert not any(e["id"] == eid for e in body["items"])
        assert (await client.get(
            f"/api/executions/{eid}/events/counts",
            headers=h_exec)).status_code == 404
        # rerun 第一权(历史读权)即失 → 404,轮不到目标执行权
        assert (await client.post(
            f"/api/executions/{eid}/rerun", headers=h_exec)).status_code == 404

    async def test_token_match_still_gated(self, client):
        """Token 匹配也须过前置门:项目删除态下,恰好是发起令牌也 404。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        from tests.inbound_fixtures import mk_token
        tid, plain = await mk_token(principal_id=exec_id, name="m3c-tok")
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid,
                                    token_id=tid)
        # 门内:令牌照常读本令牌发起的执行
        assert (await client.get(
            f"/api/executions/{eid}", headers=_gtk(plain))).status_code == 200
        await _set_project_status(pid, Project.STATUS_DELETING)
        assert (await client.get(
            f"/api/executions/{eid}", headers=_gtk(plain))).status_code == 404
        body = (await client.get("/api/executions", headers=_gtk(plain))).json()
        assert not any(e["id"] == eid for e in body["items"])

    async def test_removed_owner_token_loses_read(self, client):
        """个人令牌随属主当前读权:属主撤权 → 令牌连带失读。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        from tests.inbound_fixtures import mk_token
        tid, plain = await mk_token(principal_id=exec_id, name="m3c-tok2")
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid,
                                    token_id=tid)
        await _remove_member(pid, exec_id)
        assert (await client.get(
            f"/api/executions/{eid}", headers=_gtk(plain))).status_code == 404


# ── ad_hoc 例外 ────────────────────────────────────────────────


class TestAdhocPrincipalGate:
    async def test_adhoc_readable_by_principal_and_personal_tokens(
            self, client):
        """ad_hoc 无项目:本人(JWT)与本人个人令牌可读,其余拒绝。"""
        await register_and_login(client, "m3c_exec", "pw123456")
        await register_and_login(client, "m3c_peer", "pw123456")
        exec_id = await _uid("m3c_exec")
        peer_id = await _uid("m3c_peer")
        eid = await _seed_adhoc_exec(principal_id=exec_id)

        h_exec = await register_and_login(client, "m3c_exec", "pw123456")
        h_peer = await register_and_login(client, "m3c_peer", "pw123456")
        assert (await client.get(
            f"/api/executions/{eid}", headers=h_exec)).status_code == 200
        assert (await client.get(
            f"/api/executions/{eid}", headers=h_peer)).status_code == 404

        from tests.inbound_fixtures import mk_token
        _, mine = await mk_token(principal_id=exec_id, name="m3c-mine")
        _, theirs = await mk_token(principal_id=peer_id, name="m3c-theirs")
        assert (await client.get(
            f"/api/executions/{eid}", headers=_gtk(mine))).status_code == 200
        assert (await client.get(
            f"/api/executions/{eid}", headers=_gtk(theirs))).status_code == 404
        # 列表:本人含、他人不含
        body = (await client.get("/api/executions", headers=h_exec)).json()
        assert any(e["id"] == eid for e in body["items"])
        body = (await client.get("/api/executions", headers=h_peer)).json()
        assert not any(e["id"] == eid for e in body["items"])


# ── SSE 每轮重验 ────────────────────────────────────────────────


class TestSseReverify:
    async def test_events_stream_closes_on_revocation(self, client):
        """SSE:建流判定 + 每轮循环重验 —— 撤权后流静默关闭(无 done 帧;
        D12「失权关流」)。"""
        from app.routers.executions import stream_execution_events

        exec_id, _, _, pid = await _m3c_stage(client)
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid,
                                    status="running")

        class _FakeRequest:
            async def is_disconnected(self) -> bool:
                return False

        async def _run() -> list[str]:
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, eid)
                user = await s.get(User, exec_id)
                resp = await stream_execution_events(
                    ex=ex, request=_FakeRequest(), user=user)
                chunks: list[str] = []
                async for chunk in resp.body_iterator:
                    chunks.append(chunk)
                return chunks

        async def _revoke_soon() -> None:
            await asyncio.sleep(1.5)     # 首轮循环(1s 节拍)之后撤权
            await _remove_member(pid, exec_id)

        chunks = (await asyncio.wait_for(
            asyncio.gather(_run(), _revoke_soon()), timeout=30.0))[0]
        # 失权关流:不推 done(终态才推),只可能有心跳注释帧
        assert not any("event: done" in c for c in chunks)

    async def test_logs_stream_reverify_rejects_after_revoke(self, client):
        """日志流 tail 的每轮重验:撤权后返回 None 状态 → 关流。"""
        from app.routers.executions import stream_execution_logs

        exec_id, _, _, pid = await _m3c_stage(client)
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid,
                                    status="running")

        class _FakeRequest:
            async def is_disconnected(self) -> bool:
                return False

        async def _run() -> list[str]:
            async with db_module.SessionLocal() as s:
                ex = await s.get(Execution, eid)
                user = await s.get(User, exec_id)
                resp = await stream_execution_logs(
                    ex=ex, request=_FakeRequest(), user=user,
                    backfill=0)
                chunks: list[str] = []
                async for chunk in resp.body_iterator:
                    chunks.append(chunk)
                return chunks

        async def _revoke_soon() -> None:
            await asyncio.sleep(1.5)
            await _remove_member(pid, exec_id)

        both = await asyncio.wait_for(
            asyncio.gather(_run(), _revoke_soon()), timeout=30.0)
        chunks = both[0]
        assert not any("event: done" in c for c in chunks)


# ── rerun 双权分解 ──────────────────────────────────────────────


class TestRerunDualGate:
    async def test_member_rerun_passes_both_gates(
            self, client, monkeypatch: pytest.MonkeyPatch):
        """双权齐过腿:项目成员(表 B scenario.run = 项目关系)历史读权
        与目标执行权都过 → 到达派发(§13.2「回放须同时具备两权」的正
        向边;两权各自的失权腿见撤权/归档用例)。dispatch_run 打桩 ——
        本片断言的是闸序,真实派发链由既有 rerun 用例覆盖。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        await _mk_scenario(pid, owner_id=exec_id, scenario_id="sc-m3c")
        eid = await _seed_proj_exec(owner_id=exec_id, project_id=pid)

        calls: list[dict] = []

        async def _stub_dispatch(session, *, user_id, req, **kw):
            calls.append({"user_id": user_id, "scenario": req.scenario_id})
            from app.schemas.scenario_composer import RunResponse
            return RunResponse(runId="r-m3c", executionId=eid + 10_000)

        from app.services import run_dispatcher as _rd
        monkeypatch.setattr(_rd, "dispatch_run", _stub_dispatch)

        h_peer = await register_and_login(client, "m3c_peer", "pw123456")
        r = await client.post(f"/api/executions/{eid}/rerun", headers=h_peer)
        assert r.status_code == 201, r.text
        assert calls and calls[0]["user_id"] == await _uid("m3c_peer")

    async def test_batch_summary_excludes_revoked_rows(self, client):
        """批次聚合排除失权行:同批两单,一单死项目 → 只计活单。"""
        exec_id, _, _, pid = await _m3c_stage(client)
        dead_pid = await mk_normal_project(
            "m3c-dead", members={"m3c_exec": "member"})
        live = await _seed_proj_exec(owner_id=exec_id, project_id=pid,
                                     batch_id="m3c-b1")
        dead = await _seed_proj_exec(owner_id=exec_id, project_id=dead_pid,
                                     batch_id="m3c-b1",
                                     scenario_id="sc-m3c-dead")
        await _set_project_status(dead_pid, Project.STATUS_DELETING)

        h = await register_and_login(client, "m3c_exec", "pw123456")
        r = await client.get("/api/executions/batch-summary",
                             params={"batchId": "m3c-b1"}, headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == 1
        assert [m["id"] for m in body["members"]] == [live]
        assert dead not in [m["id"] for m in body["members"]]
