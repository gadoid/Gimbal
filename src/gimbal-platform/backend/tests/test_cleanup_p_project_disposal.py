"""清理包 p(实现评审第 0 期):项目删除管线 —— S4 / H5 + C11 回归。

* S4:执行配置进删除闸 —— 入口内容闸与 Verifying 依赖核实都数
  ``exec_configs``(project_id 外键 NO ACTION,修前两处都只数五张表);
  dispose 步在物理删除前清掉项目的执行配置(含默认位)与项目层 carry
  行(配置不是内容,不进内容闸)。带执行配置 / carry 行的空项目经管线
  可删至 deleted,不留孤儿行。
* H5 + C11:私有分支补生命周期闸 —— deleting / delete_failed 的私有
  空间重复 DELETE 得 409(修前再插三步进度行撞唯一索引 → 500);入口段
  进度行改幂等插入。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.carry_binding import CarryGlobalDefault, CarryServiceBinding
from app.models.exec_config import ExecConfig
from app.models.permission import AuditLog
from app.models.project import Project, ProjectMember
from app.models.project_disposal import (
    STEP_DISPOSE,
    STEP_VERIFY,
    ProjectDisposalStep,
)
from app.models.user import User
from app.services import carry_store
from app.services.project_disposal import (
    _run_dispose,
    _run_quiesce,
    advance_project,
    start_disposal,
)
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy import update as sa_update

from tests.execution_seed import seed_execution

from .helpers import mk_normal_project, role_headers


# ── 布景 / 观测助手 ────────────────────────────────────────────────
async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _proj_row(pid: int) -> Project | None:
    async with db_module.SessionLocal() as s:
        return await s.get(Project, pid)


async def _steps(pid: int) -> dict[str, ProjectDisposalStep]:
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(ProjectDisposalStep).where(
            ProjectDisposalStep.project_id == pid))).scalars().all()
        return {r.step: r for r in rows}


async def _disposal_detail(pid: int, step: str) -> dict:
    """管线步审计(``project.disposal``)的 detail,按 step 取。"""
    async with db_module.SessionLocal() as s:
        rows = (await s.execute(select(AuditLog.detail).where(
            AuditLog.action == "project.disposal",
            AuditLog.resource_type == "project",
            AuditLog.resource_id == str(pid)))).scalars().all()
    return next(d for d in rows if (d or {}).get("step") == step)


async def _n_exec_configs(pid: int) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(func.count()).select_from(
            ExecConfig).where(ExecConfig.project_id == pid))).scalar_one()


async def _n_carry(pid: int) -> tuple[int, int]:
    """项目层 carry 行数:(carry_service_bindings, carry_global_defaults)。
    存储形态同 carry 写面:scope = 'project'、scope_id = 项目 id。"""
    async with db_module.SessionLocal() as s:
        n_bind = (await s.execute(select(func.count()).select_from(
            CarryServiceBinding).where(
            CarryServiceBinding.scope == "project",
            CarryServiceBinding.scope_id == pid))).scalar_one()
        n_dflt = (await s.execute(select(func.count()).select_from(
            CarryGlobalDefault).where(
            CarryGlobalDefault.scope == "project",
            CarryGlobalDefault.scope_id == pid))).scalar_one()
    return n_bind, n_dflt


async def _carry_scope_ids() -> tuple[list[int], list[int]]:
    """全表 carry 行的 scope_id(绑定表 / 默认表各一列,升序)—— 哨兵用。"""
    async with db_module.SessionLocal() as s:
        b = (await s.execute(select(CarryServiceBinding.scope_id).order_by(
            CarryServiceBinding.scope_id))).scalars().all()
        d = (await s.execute(select(CarryGlobalDefault.scope_id).order_by(
            CarryGlobalDefault.scope_id))).scalars().all()
    return list(b), list(d)


async def _put_project_carry(pid: int, tag: str) -> None:
    """项目层 carry 布景(store 直写):服务绑定 + 层默认各一行。"""
    async with db_module.SessionLocal() as s:
        await carry_store.put_bindings(
            s, f"svc-{tag}", {"host": {"value": f"v-{tag}"}},
            updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await carry_store.put_defaults(
            s, {"token": {"value": f"t-{tag}"}},
            updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await s.commit()


async def _mk_project_exec_config(client, h: dict, pid: int, name: str,
                                  *, is_default: bool = False) -> int:
    """经项目路径建项目执行配置(项目管理员);返回行 id。"""
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=h,
                          json={"name": name, "isDefault": is_default})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _mk_private_space(client, h: dict, name: str) -> int:
    r = await client.post("/api/projects", headers=h,
                          json={"name": name, "kind": "private"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _seed_running_execution(username: str, pid: int,
                                  scenario_id: str) -> None:
    """真实双键执行种子(§13.2:project_id + project_uid 均指向真实行)。"""
    uid = await _uid(username)
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(
            s, scenario_id=scenario_id, owner_id=uid, project_id=pid,
            status="running", total_runs=1, config_json={})
        s.add(ex)
        await s.commit()


# ── S4:入口内容闸数执行配置 ───────────────────────────────────────
class TestS4EntryGate:
    async def test_normal_project_with_exec_config_rejected_then_deletable(
            self, client):
        """带执行配置的普通项目:DELETE 409 project_not_empty(修前放行
        → 物理删除撞外键、永久卡在 deleting);项目不被拉进管线;经执行
        配置面清掉后照常删至物理删除。"""
        h = await role_headers(client, "cp4_gate", role="admin")
        pid = await mk_normal_project("cp4-gate", {"cp4_gate": "admin"})
        cid = await _mk_project_exec_config(client, h, pid, "cfg-gate",
                                            is_default=True)

        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_empty"
        proj = await _proj_row(pid)
        assert proj is not None and proj.status == "active"
        assert await _steps(pid) == {}                 # 未进管线
        assert await _n_exec_configs(pid) == 1         # 闸不代删配置

        r = await client.delete(
            f"/api/projects/{pid}/exec-configs/{cid}", headers=h)
        assert r.status_code == 204, r.text
        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204, r.text
        assert await _proj_row(pid) is None

    async def test_private_space_with_exec_config_rejected_then_deletable(
            self, client):
        """私有空间同闸:带执行配置 → 409;清掉后删至物理删除。"""
        h = await role_headers(client, "cp4_spa", role="user")
        space = await _mk_private_space(client, h, "cp4-space")
        cid = await _mk_project_exec_config(client, h, space, "space-cfg")

        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_empty"
        assert (await _proj_row(space)).status == "active"
        assert await _steps(space) == {}

        r = await client.delete(
            f"/api/projects/{space}/exec-configs/{cid}", headers=h)
        assert r.status_code == 204, r.text
        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 204, r.text
        assert await _proj_row(space) is None


# ── S4:管线在物理删除前清执行配置与项目层 carry 行 ────────────────
class TestS4Pipeline:
    async def test_pipeline_clears_exec_configs_and_carry_rows(self, client):
        """带执行配置(含默认位)与项目层 carry 行的空项目:管线可删至
        deleted,不留孤儿行;dispose 步台账与审计记数;公共层 carry 哨兵
        不随本项目收口。入口段服务直调 —— 布景入口预检之后才出现的漏
        网行(修前 verify 物理删除撞外键、每 10 秒重试)。"""
        from app.models.environment import Environment

        h = await role_headers(client, "cp4_pipe", role="admin")
        pid = await mk_normal_project("cp4-pipe", {"cp4_pipe": "admin"})
        await _mk_project_exec_config(client, h, pid, "dft", is_default=True)
        await _mk_project_exec_config(client, h, pid, "plain")
        async with db_module.SessionLocal() as s:
            env = Environment(name="cp4-env", description="")
            s.add(env)
            await s.flush()
            # 项目层三类:服务绑定 / 实例档 / 层默认
            await carry_store.put_bindings(
                s, "svc-cp4", {"host": {"value": "prod"}},
                updated_by_id=None, updated_by_name="t",
                scope=("project", pid))
            await carry_store.put_instance_bindings(
                s, "sys-cp4", env.id, {"host": {"value": "uat"}},
                updated_by_id=None, updated_by_name="t",
                scope=("project", pid))
            await carry_store.put_defaults(
                s, {"token": {"value": "t1"}},
                updated_by_id=None, updated_by_name="t",
                scope=("project", pid))
            # 哨兵:公共项目层同键行(公共项目永不删,不随本项目收口)
            pub = await carry_store.public_scope(s)
            await carry_store.put_bindings(
                s, "svc-cp4", {"host": {"value": "pub"}},
                updated_by_id=None, updated_by_name="t", scope=pub)
            await carry_store.put_defaults(
                s, {"token": {"value": "pub"}},
                updated_by_id=None, updated_by_name="t", scope=pub)
            await s.commit()
            pub_id = pub[1]
        assert await _n_carry(pid) == (2, 1)
        assert await _n_exec_configs(pid) == 2

        async with db_module.SessionLocal() as s:
            actor = await s.get(User, await _uid("cp4_pipe"))
            await start_disposal(s, actor, await s.get(Project, pid))
            await s.commit()
        assert await _run_quiesce(db_module.SessionLocal, pid) == "done"
        assert await _run_dispose(db_module.SessionLocal, pid) == "done"
        dispose = (await _steps(pid))["dispose"]
        assert {"type": "exec_config", "count": 2} in dispose.objects
        assert {"type": "carry_binding", "count": 3} in dispose.objects
        detail = await _disposal_detail(pid, "dispose")
        assert detail["exec_configs"] == 2
        assert detail["carry_bindings"] == 3

        assert await advance_project(db_module.SessionLocal, pid) == "deleted"
        assert await _proj_row(pid) is None
        assert await _steps(pid) == {}
        assert await _n_exec_configs(pid) == 0       # 无孤儿执行配置
        assert await _n_carry(pid) == (0, 0)         # 无孤儿 carry 行
        # 清的是本项目的项目层,不是整张表:公共层哨兵仍在
        assert await _carry_scope_ids() == ([pub_id], [pub_id])

    async def test_empty_project_with_project_carry_rows_deletes_via_api(
            self, client):
        """S4 补充:项目层 carry 行是配置不是内容 —— 入口内容闸与依赖
        核实不计入,删除照常放行;删后这些行不存在,另一项目与公共层的
        行不受波及。"""
        h = await role_headers(client, "cp4_carry", role="admin")
        pid = await mk_normal_project("cp4-carry", {"cp4_carry": "admin"})
        pid2 = await mk_normal_project("cp4-carry2", {"cp4_carry": "admin"})
        await _put_project_carry(pid, "a")
        await _put_project_carry(pid2, "b")
        async with db_module.SessionLocal() as s:
            pub_id = (await carry_store.public_scope(s))[1]
        await _put_project_carry(pub_id, "pub")
        assert await _n_carry(pid) == (1, 1)

        r = await client.delete(f"/api/projects/{pid}", headers=h)
        assert r.status_code == 204, r.text          # 内容闸照常放行
        assert await _proj_row(pid) is None
        assert await _n_carry(pid) == (0, 0)         # 删后这些行不存在
        assert await _n_carry(pid2) == (1, 1)        # 另一项目不受波及
        assert await _n_carry(pub_id) == (1, 1)      # 公共层不受波及

    async def test_private_space_with_project_carry_rows_deletes_via_api(
            self, client):
        """S4 补充(私有空间腿):空间的项目层 carry 行随容器收口。"""
        h = await role_headers(client, "cp4_spc", role="user")
        space = await _mk_private_space(client, h, "cp4-carry-space")
        await _put_project_carry(space, "sp")
        assert await _n_carry(space) == (1, 1)

        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 204, r.text
        assert await _proj_row(space) is None
        assert await _n_carry(space) == (0, 0)

    async def test_verify_sweeps_leftover_config_of_stuck_project(self, client):
        """存量卡单自愈:修复上线前 dispose 步已跑完、而容器配置漏网的
        项目(= 当初永久卡在 deleting 的那一批)→ verify 先幂等重放容器
        配置清理再核实,一拍删至 deleted,不留孤儿行,并留一条
        swept_leftover_config 的管线审计。"""
        h = await role_headers(client, "cp4_vd", role="admin")
        pid = await mk_normal_project("cp4-vd", {"cp4_vd": "admin"})
        await _mk_project_exec_config(client, h, pid, "leftover")
        await _put_project_carry(pid, "vd")
        async with db_module.SessionLocal() as s:
            actor = await s.get(User, await _uid("cp4_vd"))
            await start_disposal(s, actor, await s.get(Project, pid))
            await s.commit()
            # 布景「quiesce / dispose 已在修复前跑完」:成员已撤、两步
            # 已 done,唯独容器配置漏网
            await s.execute(sa_delete(ProjectMember).where(
                ProjectMember.project_id == pid))
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid,
                ProjectDisposalStep.step != STEP_VERIFY)
                .values(status="done"))
            await s.commit()

        assert await _n_exec_configs(pid) == 1
        assert await _n_carry(pid) == (1, 1)
        assert await advance_project(
            db_module.SessionLocal, pid) == "deleted"
        assert await _proj_row(pid) is None
        assert await _n_exec_configs(pid) == 0     # 无孤儿执行配置
        assert await _n_carry(pid) == (0, 0)       # 无孤儿 carry 行
        detail = await _disposal_detail(pid, STEP_VERIFY)
        assert detail["outcome"] == "swept_leftover_config"
        assert (detail["exec_configs"], detail["carry_bindings"]) == (1, 2)

    async def test_verify_still_reports_other_deps_without_deleting(
            self, client):
        """对照:容器配置之外的依赖(此处留一名成员)verify 仍只核实、
        不代删 → deps:members 转 delete_failed,成员行原样。"""
        await role_headers(client, "cp4_vdm", role="admin")
        pid = await mk_normal_project("cp4-vdm", {"cp4_vdm": "admin"})
        async with db_module.SessionLocal() as s:
            actor = await s.get(User, await _uid("cp4_vdm"))
            await start_disposal(s, actor, await s.get(Project, pid))
            await s.commit()
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid,
                ProjectDisposalStep.step != STEP_VERIFY)
                .values(status="done"))
            await s.commit()

        assert await advance_project(
            db_module.SessionLocal, pid) == "delete_failed"
        verify = (await _steps(pid))["verify"]
        assert verify.status == "failed"
        assert verify.last_error == "deps:members"
        async with db_module.SessionLocal() as s:
            n_members = (await s.execute(select(func.count()).select_from(
                ProjectMember).where(
                ProjectMember.project_id == pid))).scalar_one()
        assert n_members == 1                       # 依赖核实不代删


# ── H5 + C11:私有分支生命周期闸 / 进度行幂等插入 ──────────────────
class TestH5C11:
    async def test_repeat_delete_of_delete_failed_private_space_is_409(
            self, client):
        """删除失败态的私有空间重复删除得 409 project_not_active(修前
        私有分支无状态闸:再插三步进度行撞 uq_project_disposal_step →
        500);项目与进度行原样(断点留给 worker 重试)。"""
        h = await role_headers(client, "cp5_df", role="user")
        space = await _mk_private_space(client, h, "cp5-df-space")
        await _seed_running_execution("cp5_df", space, "sc-cp5-df")
        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 204, r.text
        assert (await _proj_row(space)).status == "delete_failed"
        before = await _steps(space)
        assert sorted(before) == ["dispose", "quiesce", "verify"]

        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        assert (await _proj_row(space)).status == "delete_failed"
        after = await _steps(space)
        assert sorted(after) == ["dispose", "quiesce", "verify"]
        assert after["dispose"].status == "failed"      # 断点不被重置

    async def test_repeat_delete_of_deleting_private_space_is_409(
            self, client):
        """deleting 态(入口已提交、管线未推进)同闸 —— 直写布景。"""
        h = await role_headers(client, "cp5_dl", role="user")
        space = await _mk_private_space(client, h, "cp5-dl-space")
        async with db_module.SessionLocal() as s:
            actor = await s.get(User, await _uid("cp5_dl"))
            await start_disposal(s, actor, await s.get(Project, space))
            await s.commit()
        assert (await _proj_row(space)).status == "deleting"

        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "project_not_active"
        assert (await _proj_row(space)).status == "deleting"
        assert sorted(await _steps(space)) == [
            "dispose", "quiesce", "verify"]

    async def test_archived_private_space_still_deletable(self, client):
        """闸只封 deleting / delete_failed:归档的私有空间照常可删
        (§3.7 删除行:archived 可删),不被新闸误伤。"""
        h = await role_headers(client, "cp5_ar", role="user")
        space = await _mk_private_space(client, h, "cp5-ar-space")
        r = await client.post(f"/api/projects/{space}/archive", headers=h)
        assert r.status_code == 200, r.text

        r = await client.delete(f"/api/projects/{space}", headers=h)
        assert r.status_code == 204, r.text
        assert await _proj_row(space) is None

    async def test_start_disposal_progress_rows_are_idempotent(self, client):
        """入口段进度行幂等插入:重入不再撞唯一索引(修前 IntegrityError);
        已在案的步骤行原样保留 —— 断点与退避记账不归零、发起人不改写。"""
        await role_headers(client, "cp5_idem", role="user")
        await role_headers(client, "cp5_idem2", role="user")
        pid = await mk_normal_project("cp5-idem", {"cp5_idem": "admin"})
        uid, uid2 = await _uid("cp5_idem"), await _uid("cp5_idem2")
        async with db_module.SessionLocal() as s:
            await start_disposal(s, await s.get(User, uid),
                                 await s.get(Project, pid))
            await s.commit()
            # 在册断点:dispose 步失败、退避记账已推进
            await s.execute(sa_update(ProjectDisposalStep).where(
                ProjectDisposalStep.project_id == pid,
                ProjectDisposalStep.step == STEP_DISPOSE)
                .values(status="failed", attempts=3, last_error="x"))
            await s.commit()

        async with db_module.SessionLocal() as s:      # 修前:撞唯一索引
            await start_disposal(s, await s.get(User, uid2),
                                 await s.get(Project, pid))
            await s.commit()

        steps = await _steps(pid)
        assert sorted(steps) == ["dispose", "quiesce", "verify"]
        assert (steps["dispose"].status, steps["dispose"].attempts) == (
            "failed", 3)
        assert steps["dispose"].last_error == "x"
        assert steps["quiesce"].status == "pending"
        assert steps["quiesce"].attempts == 0
        assert {r.initiated_by for r in steps.values()} == {uid}
        assert (await _proj_row(pid)).status == "deleting"
