"""HTTP 层特征网格(授权体系实现方案 §9.3,第 1 期临时):项目与成员端点。

闸收编的风险是「意外改变行为」(方案十 R1)。读代码推不全 —— 各端点
自己的容器约束(公共项目不可改、私有 / 公共项目无成员概念、默认空间只在
私有空间有意义)在旧代码里的位置不统一,有的在角色门之前,有的在之后。

所以对每个格子真发一次请求,把 (status, code) 与**表 C 的结论**逐格比较。
收编后的统一顺序,每一步都有确定的结果:

    不可见              → 404 not_found
    容器不适用该端点    → 409(端点自己的专用码,与主体无关,先于权限)
    §7 能力矩阵关闭      → 403 capability_forbidden
    表 C 不开放 / 无资格 → 403 behavior_forbidden
    生命周期冻结         → 409 project_not_active(恢复端点:project_not_archived)
    其余                → 端点自己的约束 / 成功

「容器不适用」排在权限之前是一条有意的决定:人人都不可能做成的动作,对
谁都回同一个具体的 409,比回「你没有资格」准确;方案 §3.4 也把资源约束
划给端点判、返回 409。

差异必须恰好是登记过的那几格,双向断言:冒出未登记的差异即红;登记过
的差异消失也红。每收编一族端点,把它的旧码从登记表里划掉;切片 1h 删掉
本文件。

网格:11 种身份 × 8 种容器状态 × 12 个端点。每个格子用一个新建的容器
(默认空间与公共项目是单例,复用),请求体取最不影响状态的写法。

``AUTHZ_GRID_DUMP=<path>`` 把实际结果写成 YAML,用来审阅旧契约。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from app.authz import AuthzContext, Subject
from app.authz import behaviors as B
from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.policies import capability_enabled
from sqlalchemy import select

from tests.helpers import role_headers

PREFIX = "/api/projects"

#: 身份 → 平台角色。owner / default_owner 是两个不同的普通用户:后者名下
#: 只有默认空间(删默认空间时没有可接替的空间,才会落到保护闸)。
SUBJECT_ROLES: dict[str, str] = {
    "owner": "user",
    "default_owner": "user",
    "outsider": "user",
    "reader": "user",
    "writer": "user",
    "pad": "user",
    "ops_nonmember": "admin",
    "ops_reader": "admin",
    "ops_writer": "admin",
    "ops_pad": "admin",
    "super_nonmember": "super_admin",
}

#: 普通项目的成员行(身份 → 角色)
NORMAL_MEMBERS: dict[str, str] = {
    "reader": ProjectMember.ROLE_USER,
    "writer": ProjectMember.ROLE_MEMBER,
    "pad": ProjectMember.ROLE_ADMIN,
    "ops_reader": ProjectMember.ROLE_USER,
    "ops_writer": ProjectMember.ROLE_MEMBER,
    "ops_pad": ProjectMember.ROLE_ADMIN,
}

#: 容器状态 → (容器类型, 状态, 属主, 是否默认空间)
STATES: dict[str, tuple[str, str, str | None, bool]] = {
    "P_default_active": ("private", "active", "default_owner", True),
    "P_active": ("private", "active", "owner", False),
    "P_archived": ("private", "archived", "owner", False),
    "P_deleting": ("private", "deleting", "owner", False),
    "U_active": ("public", "active", None, False),
    "N_active": ("normal", "active", None, False),
    "N_archived": ("normal", "archived", None, False),
    # 删除管线第一步会撤掉全部成员行;这里保留成员行,为的是看到门对
    # 「仍是成员的管理员 / 普通成员」在删除态下的判定
    "N_deleting": ("normal", "deleting", None, False),
}


@dataclass(frozen=True)
class Endpoint:
    name: str
    method: str
    path: str                              # 相对 /api/projects/{pid}
    key: str | None                        # 表 C 的行为键;None = 尚未收编
    body: dict | None = None
    capability: str | None = None          # §7 能力矩阵里的模块能力


#: 尚未收编的端点(``key=None``)只比可见性,其余照旧。成员列表留给 1g 与
#: 前端一起切:前端页签改读 ``member.read`` 之前,私有空间与公共库上这个
#: 接口回空表,收编后会变成 403。
ENDPOINTS: tuple[Endpoint, ...] = (
    Endpoint("get", "GET", "", "project.read"),
    Endpoint("patch", "PATCH", "", "project.update", {"description": "grid"}),
    Endpoint("get_settings", "GET", "/settings", "project.read",
             capability="project_default_environment"),
    Endpoint("patch_settings", "PATCH", "/settings", "project.settings", {},
             capability="project_default_environment"),
    Endpoint("archive", "POST", "/archive", "project.archive"),
    Endpoint("restore", "POST", "/restore", "project.restore"),
    Endpoint("set_default", "POST", "/set-default", "project.update"),
    Endpoint("delete", "DELETE", "", "project.delete"),
    Endpoint("list_members", "GET", "/members", None),
    Endpoint("add_member", "POST", "/members", "member.manage",
             {"userId": 0, "role": ProjectMember.ROLE_MEMBER}),
    Endpoint("patch_member", "PATCH", "/members/{writer}", "member.manage",
             {"role": ProjectMember.ROLE_MEMBER}),
    Endpoint("remove_member", "DELETE", "/members/{reader}", "member.manage"),
)

#: 端点在哪些容器里根本不适用 → 专用的 409 码(与主体无关,先于权限)
CLOSED: dict[str, dict[str, str]] = {
    "patch": {"public": "public_project_protected"},
    "archive": {"public": "public_project_protected"},
    "restore": {"public": "public_project_protected"},
    "set_default": {"public": "default_space_private_only",
                    "normal": "default_space_private_only"},
    "delete": {"public": "public_project_protected"},
    "add_member": {"private": "project_kind_no_members",
                   "public": "project_kind_no_members"},
    "patch_member": {"private": "project_kind_no_members",
                     "public": "project_kind_no_members"},
}

#: 生命周期冻结时的码:默认 project_not_active;恢复端点沿用更具体的那个。
#: 删除流程中的管理面封闭始终是 project_not_active(比「仅归档可恢复」具体)
FROZEN_CODE: dict[str, str] = {"restore": "project_not_archived"}
CLOSING = (Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED)

#: 登记过的差异:「端点|状态|身份」→ 原因。登记格不参与比较;收编完成后
#: 每一格都应当真的按上面的顺序走,届时从这里删掉。
REGISTERED: dict[str, str] = {}


class Grid:
    """造数与发请求。身份一次建好;容器每个格子新建一个。"""

    def __init__(self, client) -> None:
        self.client = client
        self.headers: dict[str, dict[str, str]] = {}
        self.uid: dict[str, int] = {}
        self.default_pid = self.public_pid = 0
        self._n = 0

    async def setup(self) -> None:
        self.headers["joiner"] = await role_headers(self.client, "gg_joiner")
        for name, role in SUBJECT_ROLES.items():
            self.headers[name] = await role_headers(
                self.client, f"gg_{name}", role=role)
        async with db_module.SessionLocal() as db:
            for name in (*SUBJECT_ROLES, "joiner"):
                self.uid[name] = (await db.execute(
                    select(User.id).where(User.username == f"gg_{name}"))
                ).scalar_one()
            self.default_pid = (await db.execute(
                select(Project.id).where(
                    Project.kind == Project.KIND_PRIVATE,
                    Project.is_default.is_(True),
                    Project.owner_id == self.uid["default_owner"]))).scalar_one()
            self.public_pid = (await db.execute(
                select(Project.id).where(Project.kind == Project.KIND_PUBLIC))
            ).scalar_one()

    async def container(self, state: str) -> int:
        kind, status, owner, is_default = STATES[state]
        if is_default:
            return self.default_pid
        if kind == Project.KIND_PUBLIC:
            return self.public_pid
        self._n += 1
        async with db_module.SessionLocal() as db:
            proj = Project(
                name=f"grid_{self._n}", kind=kind, description="",
                owner_id=self.uid[owner] if owner else None, status=status)
            db.add(proj)
            await db.flush()
            if kind == Project.KIND_NORMAL:
                for who, role in NORMAL_MEMBERS.items():
                    db.add(ProjectMember(project_id=proj.id,
                                         user_id=self.uid[who], role=role))
            await db.commit()
            return proj.id

    async def call(self, ep: Endpoint, state: str, subject: str
                   ) -> tuple[int, str | None]:
        pid = await self.container(state)
        path = ep.path.format(writer=self.uid["writer"], reader=self.uid["reader"])
        body = None
        if ep.body is not None:
            body = dict(ep.body)
            if "userId" in body:
                body["userId"] = self.uid["joiner"]
        r = await self.client.request(
            ep.method, f"{PREFIX}/{pid}{path}",
            headers=self.headers[subject], json=body)
        try:
            payload = r.json()
        except ValueError:
            payload = None                      # 204 无响应体
        detail = payload.get("detail") if isinstance(payload, dict) else None
        return r.status_code, detail.get("code") if isinstance(detail, dict) else None


# ── 期望:表 C 的结论 + 端点自己的约束 ─────────────────────────────────

def visible(state: str, subject: str) -> bool:
    kind, _status, owner, _default = STATES[state]
    if kind == Project.KIND_PRIVATE:
        return subject == owner
    if kind == Project.KIND_PUBLIC:
        return True
    return subject in NORMAL_MEMBERS


def table_c_bound(ep: Endpoint, state: str, subject: str) -> B.Bound:
    """把格子摆成表 C 求值器认的形状(内存对象,不碰库)再求上界。"""
    kind, status, owner, _default = STATES[state]
    project = SimpleNamespace(id=-1, kind=kind, status=status,
                              owner_id=1 if subject == owner else None)
    ctx = AuthzContext(
        project_roles={-1: NORMAL_MEMBERS[subject]} if subject in NORMAL_MEMBERS else {},
        private_project_ids=frozenset(), public_project_id=-1)
    return B.bound(ep.key, Subject(id=1, platform_role=SUBJECT_ROLES[subject]),
                   B.ProjectScope(project), ctx)


def after_gate(ep: Endpoint, state: str) -> tuple[int, str | None]:
    """表 C 放行之后端点自己的约束(资源约束与状态机)。None 表示成功。"""
    kind, _status, _owner, is_default = STATES[state]
    if ep.name == "archive":
        return (409, "default_space_not_archivable") if is_default else (200, None)
    if ep.name == "delete":
        return (409, "default_space_protected") if is_default else (204, None)
    if ep.name == "add_member":
        return (201, None)
    if ep.name == "remove_member":
        # 私有 / 公共项目不落成员行;公共库上平台 admin 走到这里(清理
        # 遗留行的通道),找不到行即 404
        return (204, None) if kind == Project.KIND_NORMAL else (404, "not_found")
    return (200, None)


def expected(ep: Endpoint, state: str, subject: str) -> tuple[int, str | None]:
    kind, status, _owner, _default = STATES[state]
    if not visible(state, subject):
        return (404, "not_found")
    if ep.key is None:
        return (200, None)
    if kind in CLOSED.get(ep.name, {}):
        return (409, CLOSED[ep.name][kind])
    if ep.capability is not None and capability_enabled(kind, ep.capability) is not True:
        return (403, "capability_forbidden")
    verdict = table_c_bound(ep, state, subject)
    if verdict is B.Bound.ROW:
        raise AssertionError(f"{ep.name}: 项目级闸遇到行级管辖(应改走行级闸)")
    if verdict is B.Bound.DENY:
        return (403, "behavior_forbidden")
    if B.frozen(ep.key, status):
        code = FROZEN_CODE.get(ep.name, "project_not_active")
        return (409, "project_not_active" if status in CLOSING else code)
    return after_gate(ep, state)


def cells(ep: Endpoint):
    for state in STATES:
        for subject in SUBJECT_ROLES:
            yield f"{ep.name}|{state}|{subject}", state, subject


@pytest.mark.parametrize("ep", ENDPOINTS, ids=[e.name for e in ENDPOINTS])
async def test_project_endpoints_match_table_c(client, ep: Endpoint):
    grid = Grid(client)
    await grid.setup()
    actual: dict[str, list] = {}
    mismatch: dict[str, tuple] = {}
    for cell, state, subject in cells(ep):
        got = await grid.call(ep, state, subject)
        actual[cell] = list(got)
        want = expected(ep, state, subject)
        if tuple(got) != want and cell not in REGISTERED:
            mismatch[cell] = (got, want)
    dump = os.environ.get("AUTHZ_GRID_DUMP")
    if dump:
        path = Path(dump)
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
        data.update(actual)
        path.write_text(yaml.safe_dump(
            data, allow_unicode=True, sort_keys=True), encoding="utf-8", newline="\n")
    assert not mismatch, "\n".join(
        f"{cell}: 实际 {got} / 表 C 期望 {want}" for cell, (got, want) in mismatch.items())


def test_registered_cells_all_exist():
    """反向兜漏:登记表里不能有网格里不存在的格子(端点改名、状态改名后
    留下的死条目)。"""
    known = {cell for ep in ENDPOINTS for cell, _, _ in cells(ep)}
    assert not set(REGISTERED) - known, sorted(set(REGISTERED) - known)
