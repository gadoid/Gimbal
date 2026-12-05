"""HTTP 层特征网格(授权体系实现方案 §9.3,第 1 期临时):项目面上的端点。

闸收编的风险是「意外改变行为」(方案十 R1)。读代码推不全 —— 各端点
自己的容器约束在旧代码里的位置不统一,有的在角色门之前,有的在之后。

所以对每个格子真发一次请求,把 (status, code) 与**表 C 的结论**逐格比较。
收编后的统一顺序,每一步都有确定的结果:

    不可见              → 404 not_found
    容器不适用该端点    → 端点登记的结果(与主体无关,先于权限)
    §7 能力矩阵关闭      → 403 capability_forbidden
    表 C 不开放 / 无资格 → 403 behavior_forbidden
    生命周期冻结         → 409 project_not_active(端点可给更具体的码)
    其余                → 端点自己的约束 / 成功(或探针未命中)

「容器不适用」排在权限之前是一条有意的决定:人人都不可能做成的动作,对
谁都回同一个具体的回答,比回「你没有资格」准确;方案 §3.4 也把资源约束
划给端点判。

每收编一族端点:先在 ``ENDPOINTS`` 里登记它(带旧的容器约束与过门后的
结果),用 ``AUTHZ_GRID_DUMP`` 录下旧契约,算出并登记将变的格子;切换后
再录一次,两份实测的差异必须恰好是登记过的那些。差异双向断言:冒出未
登记的差异即红;登记过的差异消失也红。切片 1h 删掉本文件。

网格:若干身份 × 8 种容器状态 × ``ENDPOINTS``。每个格子用一个新建的容器
(默认空间与公共项目是单例,复用),请求体取最不影响状态的写法 —— 写
端点尽量用「过门之后必然 404」的探针(不存在的子资源),只测门。

``AUTHZ_GRID_DUMP=<path>`` 把实际结果写成 YAML。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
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
from sqlalchemy import delete, select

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

CLOSING = (Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED)


@dataclass(frozen=True)
class Endpoint:
    name: str
    method: str
    path: str                              # 相对 /api/projects/{pid}
    key: str | None                        # 表 C 的行为键;None = 尚未收编
    body: dict | None = None
    capability: str | None = None          # §7 能力矩阵里的模块能力
    #: 容器类型 → 该端点在这种容器里根本不适用时的结果(与主体无关)
    closed: dict[str, tuple[int, str | None]] = field(default_factory=dict)
    #: 过门之后的结果:成功,或「探针未命中」的 404
    passes: tuple[int, str | None] = (200, None)
    #: 生命周期冻结时的码(默认通用的 project_not_active)
    frozen_code: str = "project_not_active"
    #: 以查询参数寻址项目的端点(不在 /projects/{pid} 前缀下):带 {pid} 占位
    query: str | None = None
    #: 发请求前在容器里造一行,行的 id 以 {xc} / {tok} 代入路径(用完即清)
    seed: str | None = None
    #: 键由行级管辖(表 C 的格是 row):行事实由造数保证,门只判可见性与生命周期
    row: bool = False


_PUBLIC_PROTECTED = (409, "public_project_protected")
_NO_MEMBERS = (409, "project_kind_no_members")
_NO_CREDENTIALS = {"public": (409, "public_project_no_credentials"),
                   "private": (404, "not_found")}
_NO_TOKENS = {"public": (409, "public_project_no_tokens"),
              "private": (404, "not_found")}
_MISS = (404, "not_found")                 # 探针:不存在的子资源
_TOK_MISS = (404, "token_not_found")       # 探针:不存在的令牌(过门之后)

#: 尚未收编的端点(``key=None``)只比可见性,其余照旧。
ENDPOINTS: tuple[Endpoint, ...] = (
    # ── 切片 1b:项目与成员 ──
    Endpoint("get", "GET", "", "project.read"),
    Endpoint("patch", "PATCH", "", "project.update", {"description": "grid"},
             closed={"public": _PUBLIC_PROTECTED}),
    Endpoint("get_settings", "GET", "/settings", "project.read",
             capability="project_default_environment"),
    Endpoint("patch_settings", "PATCH", "/settings", "project.settings", {},
             capability="project_default_environment"),
    Endpoint("archive", "POST", "/archive", "project.archive",
             closed={"public": _PUBLIC_PROTECTED}),
    Endpoint("restore", "POST", "/restore", "project.restore",
             closed={"public": _PUBLIC_PROTECTED}, frozen_code="project_not_archived"),
    Endpoint("set_default", "POST", "/set-default", "project.update",
             closed={"public": (409, "default_space_private_only"),
                     "normal": (409, "default_space_private_only")}),
    Endpoint("delete", "DELETE", "", "project.delete",
             closed={"public": _PUBLIC_PROTECTED}),
    # 成员列表留给 1g 与前端一起切:前端页签改读 member.read 之前,私有空间
    # 与公共库上这个接口回空表,收编后会变成 403。
    Endpoint("list_members", "GET", "/members", None),
    Endpoint("add_member", "POST", "/members", "member.manage",
             {"userId": 0, "role": ProjectMember.ROLE_MEMBER},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS},
             passes=(201, None)),
    Endpoint("patch_member", "PATCH", "/members/{writer}", "member.manage",
             {"role": ProjectMember.ROLE_MEMBER},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS}),
    Endpoint("remove_member", "DELETE", "/members/{reader}", "member.manage"),
    # ── 切片 1c:项目凭证(写端点用不存在的凭证做探针)──
    Endpoint("cred_list", "GET", "/credentials", "credential.read",
             closed=_NO_CREDENTIALS),
    Endpoint("cred_default", "POST", "/credentials/999999/default",
             "credential.manage", closed=_NO_CREDENTIALS, passes=_MISS),
    Endpoint("cred_patch", "PATCH", "/credentials/999999", "credential.manage",
             {}, closed=_NO_CREDENTIALS, passes=_MISS),
    Endpoint("cred_delete", "DELETE", "/credentials/999999", "credential.manage",
             closed=_NO_CREDENTIALS, passes=(404, "not_found")),
    Endpoint("cred_test", "POST", "/credentials/999999/test", "credential.manage",
             closed=_NO_CREDENTIALS, passes=_MISS),
    # 检索面(GET /auth?source=project):门与凭证列表同源
    # ── 切片 1c:执行配置(项目路径;写探针要一条真行,用不存在的行会在
    # 写闸之前就 404)。§7 能力 project_exec_config 对公共项目关闭 ──
    Endpoint("xc_list", "GET", "/exec-configs", "project.read",
             capability="project_exec_config"),
    Endpoint("xc_get", "GET", "/exec-configs/{xc}", "project.read",
             capability="project_exec_config", seed="xc"),
    Endpoint("xc_drift", "GET", "/exec-configs/{xc}/drift", "project.read",
             capability="project_exec_config", seed="xc"),
    Endpoint("xc_create", "POST", "/exec-configs", "exec_config.manage",
             {"name": "grid-new"}, capability="project_exec_config",
             passes=(201, None)),
    Endpoint("xc_patch", "PATCH", "/exec-configs/{xc}", "exec_config.manage",
             {"expectedRevision": 0}, capability="project_exec_config", seed="xc"),
    Endpoint("xc_default", "POST", "/exec-configs/{xc}/default", "exec_config.manage",
             capability="project_exec_config", seed="xc"),
    Endpoint("xc_copy", "POST", "/exec-configs/{xc}/copy", "exec_config.manage",
             {"name": "grid-copy"}, capability="project_exec_config", seed="xc",
             passes=(201, None)),
    Endpoint("xc_delete", "DELETE", "/exec-configs/{xc}", "exec_config.manage",
             capability="project_exec_config", seed="xc", passes=(204, None)),
    Endpoint("auth_source_project", "GET", "", "credential.read",
             closed=_NO_CREDENTIALS,
             query="/auths?source=project&project_id={pid}"),
    # ── 切片 1c:Carry(项目路径)。§7 能力 project_carry 对三类容器都开。
    # 写探针:默认值 / 服务档用过门后在落库前才 422 的非法坐标键(指针段含
    # 字面点),不写任何行;实例档用主档里没有的系统 → 过门后 404。
    # B5(动线稿议题 7):字段表与漂移是只读接口,读 carry.read ──
    Endpoint("cy_defaults", "GET", "/carry/defaults", "carry.read",
             capability="project_carry"),
    Endpoint("cy_put_defaults", "PUT", "/carry/defaults", "carry.write",
             {"defaults": {"/a.b": {"value": "grid"}}}, capability="project_carry",
             passes=(422, "carry_pointer_invalid")),
    Endpoint("cy_bindings", "GET", "/carry/bindings/gridsvc", "carry.read",
             capability="project_carry"),
    Endpoint("cy_put_bindings", "PUT", "/carry/bindings/gridsvc", "carry.write",
             {"bindings": {"/a.b": {"value": "grid"}}}, capability="project_carry",
             passes=(422, "carry_pointer_invalid")),
    Endpoint("cy_instances", "GET", "/carry/bindings/gridsys/instances/999999",
             "carry.read", capability="project_carry", passes=_MISS),
    Endpoint("cy_put_instances", "PUT",
             "/carry/bindings/gridsys/instances/999999", "carry.write",
             {"bindings": {}}, capability="project_carry", passes=_MISS),
    Endpoint("cy_fields", "GET", "/carry/bindings/gridsvc/fields", "carry.read",
             capability="project_carry"),
    Endpoint("cy_drift", "GET", "/carry/drift", "carry.read",
             capability="project_carry"),
    # ── 切片 1c:项目令牌(只在普通项目上有意义:公共 409、私有 404 登记为
    # closed)。按令牌寻址的写端点用不存在的令牌做探针(过门后 404
    # token_not_found);接任 / 拒绝接任的行事实是「待接任本人」,所以先造
    # 一枚待接任 = 被测身份的令牌(seed="tok"),行事实成立后再看项目级的门 ──
    Endpoint("tk_list", "GET", "/tokens", "token.read", closed=_NO_TOKENS),
    Endpoint("tk_candidates", "GET", "/tokens/scope-candidates", "token.read",
             closed=_NO_TOKENS),
    Endpoint("tk_create", "POST", "/tokens", "token.manage", {"name": "grid"},
             closed=_NO_TOKENS, passes=(201, None)),
    Endpoint("tk_get", "GET", "/tokens/999999", "token.read",
             closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_renew", "POST", "/tokens/999999/renew", "token.manage",
             {"ttlDays": 30}, closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_regenerate", "POST", "/tokens/999999/regenerate", "token.manage",
             closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_scope", "PUT", "/tokens/999999/scope", "token.manage", {},
             closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_callback", "PUT", "/tokens/999999/callback", "token.manage", {},
             closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_rotate_secret", "POST", "/tokens/999999/callback-secret/rotate",
             "token.manage", closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_revoke", "DELETE", "/tokens/999999", "token.revoke",
             closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_rebind", "PUT", "/tokens/999999/holder", "token.manage",
             {"userId": 1}, closed=_NO_TOKENS, passes=_TOK_MISS),
    Endpoint("tk_accept", "POST", "/tokens/{tok}/holder/accept", "token.hold",
             closed=_NO_TOKENS, seed="tok"),
    Endpoint("tk_decline", "POST", "/tokens/{tok}/holder/decline",
             "token.holder.decline", closed=_NO_TOKENS, seed="tok", row=True),
)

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

    async def _seed_xc(self, pid: int) -> int:
        """在容器里造一条项目执行配置(默认空间与公共项目是单例,先清后造)。"""
        from app.models.exec_config import ExecConfig

        async with db_module.SessionLocal() as db:
            await db.execute(delete(ExecConfig).where(ExecConfig.project_id == pid))
            row = ExecConfig(project_id=pid, name="grid")
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_xc(self, pid: int) -> None:
        from app.models.exec_config import ExecConfig

        async with db_module.SessionLocal() as db:
            await db.execute(delete(ExecConfig).where(ExecConfig.project_id == pid))
            await db.commit()

    async def _seed_tok(self, pid: int, pending_uid: int) -> int:
        """在容器里造一枚项目令牌:负责人 = pad,待接任 = 被测身份(单例容器
        先清后造)。只认名字 ``grid`` 的行,免得误删别的用例留在单例里的数据。"""
        from datetime import UTC, datetime, timedelta

        from app.models.access_token import AccessToken
        from app.services import access_token as at

        plain = at.generate_plaintext()
        async with db_module.SessionLocal() as db:
            await self._delete_tok(db, pid)
            row = AccessToken(
                principal_id=self.uid["pad"], kind=at.PROJECT_KIND,
                project_id=pid, name="grid",
                token_hash=at.sha256_hex(plain),
                token_hint=at.token_hint_of(plain),
                expires_at=datetime.now(UTC) + timedelta(days=30),
                holder_pending_id=pending_uid)
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_tok(self, pid: int) -> None:
        async with db_module.SessionLocal() as db:
            await self._delete_tok(db, pid)
            await db.commit()

    @staticmethod
    async def _delete_tok(db, pid: int) -> None:
        from app.models.access_token import AccessToken, AccessTokenScope

        mine = select(AccessToken.id).where(
            AccessToken.project_id == pid,
            AccessToken.kind == "project", AccessToken.name == "grid")
        await db.execute(delete(AccessTokenScope).where(
            AccessTokenScope.token_id.in_(mine)))
        await db.execute(delete(AccessToken).where(
            AccessToken.project_id == pid,
            AccessToken.kind == "project", AccessToken.name == "grid"))

    async def call(self, ep: Endpoint, state: str, subject: str
                   ) -> tuple[int, str | None]:
        pid = await self.container(state)
        ids: dict[str, int] = {}
        if ep.seed == "xc":
            ids["xc"] = await self._seed_xc(pid)
        elif ep.seed == "tok":
            ids["tok"] = await self._seed_tok(pid, self.uid[subject])
        path = ep.path.format(writer=self.uid["writer"], reader=self.uid["reader"],
                              **ids)
        body = None
        if ep.body is not None:
            body = dict(ep.body)
            if "userId" in body:
                body["userId"] = self.uid["joiner"]
        url = (f"/api{ep.query.format(pid=pid)}" if ep.query is not None
               else f"{PREFIX}/{pid}{path}")
        try:
            r = await self.client.request(
                ep.method, url, headers=self.headers[subject], json=body)
        finally:
            if ep.seed == "xc":
                await self._clear_xc(pid)
            elif ep.seed == "tok":
                await self._clear_tok(pid)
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
    """表 C 放行之后端点自己的、随容器状态而变的结果(资源约束与状态
    机);不随状态变的用 ``ep.passes``。"""
    kind, _status, _owner, is_default = STATES[state]
    if ep.name == "archive":
        return (409, "default_space_not_archivable") if is_default else (200, None)
    if ep.name == "delete":
        return (409, "default_space_protected") if is_default else (204, None)
    if ep.name == "remove_member":
        # 私有 / 公共项目不落成员行;公共库上平台 admin 走到这里(清理
        # 遗留行的通道),找不到行即 404
        return (204, None) if kind == Project.KIND_NORMAL else (404, "not_found")
    return ep.passes


def expected(ep: Endpoint, state: str, subject: str) -> tuple[int, str | None]:
    kind, status, _owner, _default = STATES[state]
    if not visible(state, subject):
        return (404, "not_found")
    if ep.key is None:
        return (200, None)
    if kind in ep.closed:
        return ep.closed[kind]
    if ep.capability is not None and capability_enabled(kind, ep.capability) is not True:
        return (403, "capability_forbidden")
    verdict = table_c_bound(ep, state, subject)
    if verdict is B.Bound.ROW and not ep.row:
        raise AssertionError(f"{ep.name}: 项目级闸遇到行级管辖(应改走行级闸)")
    if verdict is B.Bound.DENY:
        return (403, "behavior_forbidden")
    if B.frozen(ep.key, status):
        # 删除流程中的管理面封闭始终是 project_not_active(比端点的专用码具体)
        return (409, "project_not_active" if status in CLOSING else ep.frozen_code)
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
