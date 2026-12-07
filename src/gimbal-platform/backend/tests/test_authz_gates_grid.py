"""HTTP 层特征网格:项目面上的端点,逐格等于表 C 的结论。

闸收编的风险是「意外改变行为」(方案十 R1)。读代码推不全 —— 各端点自己的容器
约束在旧代码里的位置不统一,有的在角色门之前,有的在之后。所以对每个格子真发
一次请求,把 (status, code) 与**表 C 的结论**逐格比较。统一顺序下每一步都有
确定的结果:

    不可见              → 404(项目面带 not_found;执行端点是纯字符串 detail)
    容器不适用该端点    → 端点登记的结果(与主体无关,先于权限)
    §7 能力矩阵关闭      → 403 capability_forbidden
    表 C 不开放 / 无资格 → 403 behavior_forbidden
    生命周期冻结         → 409 project_not_active(端点可给更具体的码)
    其余                → 端点自己的约束 / 成功(或探针未命中)

「容器不适用」排在权限之前是一条有意的决定:人人都不可能做成的动作,对谁都回
同一个具体的回答,比回「你没有资格」准确;方案 §3.4 也把资源约束划给端点判。

**沿革**。切片 1a–1g 收编期间,本文件是「旧契约 → 表 C」的等价性证据:先用
``AUTHZ_GRID_DUMP`` 录下旧契约、登记将变的格子,切换后重录,两份实测的差异必须
恰好是登记过的那些。切片 1h 起等价性机制删除(录制、登记表、登记格的用例),
留下这张一致性网 —— 110 个端点 × 8 种容器状态 × 11 个身份,约 9000 格。方案
§9.3 原定 1h 删掉整个文件;实现时盘点,1b / 1c / 1d 三片没有自己的专项测试
文件,这里是它们唯一的接口层一致网,所以保留(台账 §3.67)。

网格:若干身份 × 8 种容器状态 × ``ENDPOINTS``。每个格子用一个新建的容器(默认
空间与公共项目是单例,复用),请求体取最不影响状态的写法 —— 写端点尽量用
「过门之后必然 404」的探针(不存在的子资源),只测门。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.authz import AuthzContext, Subject
from app.authz import behaviors as B
from app.core import db as db_module
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.policies import capability_enabled
from sqlalchemy import delete, select

from tests.helpers import make_draft, role_headers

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
    key: str                                # 表 C 的行为键:每个端点都登记(第 1 期出口起没有「尚未收编」的格)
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
    #: 发请求前在容器里造一行,行的 id 以 {xc} / {tok} / {rd} / {ac} 代入路径(用完即清)
    seed: str | None = None
    #: 键由行级管辖(表 C 的格是 row):行事实由造数保证,门只判可见性与生命周期
    row: bool = False
    #: ``row`` 的行事实只对这些身份成立(造数的行属主);其余落进 ROW 的可见
    #: 身份无资格 —— 403。不设 = 行事实对落进 ROW 的身份都成立
    row_subjects: tuple[str, ...] | None = None
    #: 公共库上另取的键(端点在公共库上没有表 C 的内容键可用的场合,如报告
    #: 定义:没有发布这条路,由平台治理面直接维护)
    public_key: str | None = None
    #: 请求体里要换成每格唯一的串的占位(新建类探针会真建行,键不能撞)
    unique: str | None = None
    #: 门不看生命周期:按写键判资格的预览 / 读面走 require_qualified
    qualified: bool = False
    #: 无资格与不存在同形(按行 id 寻址的端点不借行 id 探测项目的存在性)
    hidden: bool = False
    #: 不可见 / 定位失败的 404 带的码。项目面统一是 not_found;执行端点沿用纯
    #: 字符串 detail(没有 code),记 None —— 形状是既有的,本切片不改
    miss_code: str | None = "not_found"
    #: 只在这些容器状态上跑(与容器状态无关的面:公共层开批、个人层存量批)
    only: tuple[str, ...] = ()
    #: 运维面(适配中心,按批 / op 的 id 寻址,不在项目前缀下):平台 Admin+ 读
    #: 不设限(批次与漂移对其保持可见);非 Admin+ 的无资格与不存在同形 ——
    #: 403 capability_forbidden,门在取数之前
    ops_face: bool = False
    #: 个人层的批(层已退役,只剩存量行;造数的属主不在被测身份里):本人以外
    #: 无资格;Admin+ 读得到、写不得
    personal: bool = False


_PUBLIC_PROTECTED = (409, "public_project_protected")
_NO_MEMBERS = (409, "project_kind_no_members")
_NO_CREDENTIALS = {"public": (409, "public_project_no_credentials"),
                   "private": (404, "not_found")}
_NO_TOKENS = {"public": (409, "public_project_no_tokens"),
              "private": (404, "not_found")}
#: 内容进公共项目只有「发布」一条路:公共项目路径上直接新建一律 422
_NO_DIRECT_CREATE = {"public": (422, "public_project_create_forbidden")}
#: §7 能力矩阵对公共项目关闭账户组合(容器约束,回 422)
_NO_COMBOS = {"public": (422, "account_combo_capability_disabled")}
#: 「加入项目」只对普通项目成立:私有空间(对属主也是 404)、公共项目(422)
_NO_JOIN = {"private": (404, "not_found"),
            "public": (422, "public_project_promote_forbidden")}
#: 私有 / 公共容器里没有加入申请这回事:按申请 id 寻址的端点先装载申请,
#: 装不到即 404(与主体无关)
_NO_PROMOTIONS = {"private": (404, "not_found"), "public": (404, "not_found")}
_MISS = (404, "not_found")                 # 探针:不存在的子资源
_TOK_MISS = (404, "token_not_found")       # 探针:不存在的令牌(过门之后)
#: 开批探针用的 carry 服务名:网格自己建的批展示锚是 ``carry:<它>``,按它清
_CB_OPEN_SERVICE = "grid-cb-open"
#: 适配批写端点过门后被状态机挡下的结果:``value_error_http`` 的 detail 是纯字符串
#: (没有 code 字段),所以是 (409, None)
_STATE_409 = (409, None)

#: 项目面上的端点。每个都登记表 C 的行为键,逐格等于表 C 的结论。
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
    # 私有空间转移(私有空间与协作项目补全 · 切片 2):只有私有空间属主。
    # 探针的受让人不存在 → 过了门在端点自己的约束处 422(先于默认空间保护闸)
    Endpoint("transfer", "POST", "/transfer", "project.transfer",
             {"toUserId": 999999},
             closed={"public": (409, "project_kind_not_transferable"),
                     "normal": (409, "project_kind_not_transferable")},
             passes=(422, "transfer_to_invalid")),
    Endpoint("delete", "DELETE", "", "project.delete",
             closed={"public": _PUBLIC_PROTECTED}),
    # 成员列表读 member.read(第 1 期出口补上 1g 漏掉的后端一半;前端页签已在
    # 1g 改读 member.read):私有空间与公共库不开放成员读,与写面三端点同口径 ——
    # 此前这两类容器回空表。
    Endpoint("list_members", "GET", "/members", "member.read",
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS}),
    Endpoint("add_member", "POST", "/members", "member.manage",
             {"userId": 0, "role": ProjectMember.ROLE_MEMBER},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS},
             passes=(201, None)),
    Endpoint("patch_member", "PATCH", "/members/{writer}", "member.manage",
             {"role": ProjectMember.ROLE_MEMBER},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS}),
    Endpoint("remove_member", "DELETE", "/members/{reader}", "member.manage"),
    # 自助退出(授权体系切片 2a,D9):门 = member.leave(普通项目任意成员;私有
    # 空间与公共库没有成员概念,容器不适用 409);扩张档,归档起 409。每格的
    # 容器里有两名项目管理员(pad、ops_pad),被测身份都不是末位,过了门即 204
    Endpoint("leave", "POST", "/members/leave", "member.leave",
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS},
             passes=(204, None)),
    # 加入申请的裁决面(私有空间与协作项目补全 · 切片 3):与手动添加成员
    # 同键(member.manage)。写端点用不存在的申请做探针 —— 过了门在端点
    # 自己的约束处 404(不借申请 id 探测项目的存在性)
    Endpoint("jr_list", "GET", "/join-requests", "member.manage",
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS}),
    Endpoint("jr_approve", "POST", "/join-requests/999999/approve",
             "member.manage", {},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS},
             passes=_MISS),
    Endpoint("jr_reject", "POST", "/join-requests/999999/reject",
             "member.manage", {"reason": "grid"},
             closed={"private": _NO_MEMBERS, "public": _NO_MEMBERS},
             passes=_MISS),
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
    # ── 切片 1d:内容门(project_scoped 的场景 / 场景集 / 执行 / 报告定义 /
    # 绑定清单端点改走统一门;集成任务的创建留到 1f)。场景 / 场景集 / 导入的
    # 新建:公共项目不能直接新建(422,内容进公共项目只有发布一条路)登记为
    # closed;按行寻址的用不存在的行做探针。报告定义在公共库上由平台治理面
    # 直接维护(Admin+),没有发布这条路 —— 公共库格另取 public.govern ──
    Endpoint("sc_list", "GET", "/scenarios", "project.read"),
    Endpoint("sc_facets", "GET", "/scenarios/facets", "project.read"),
    Endpoint("sc_create", "POST", "/scenarios", "content.create",
             make_draft("sc-grid-x"), closed=_NO_DIRECT_CREATE,
             unique="sc-grid-x", passes=(201, None)),
    # 导入两个端点的探针体是空对象:过门之后在文件校验处 422 invalid_file
    Endpoint("sc_import_precheck", "POST", "/scenarios/import/precheck",
             "project.read", {}, passes=(422, "invalid_file")),
    Endpoint("sc_import", "POST", "/scenarios/import", "content.create", {},
             closed=_NO_DIRECT_CREATE, passes=(422, "invalid_file")),
    Endpoint("sc_copy", "POST", "/scenarios/999999/copy", "project.read",
             passes=_MISS),
    Endpoint("sc_execute", "POST", "/scenarios/999999/execute", "execute", {},
             capability="execution", passes=_MISS),
    Endpoint("su_list", "GET", "/suites", "project.read"),
    Endpoint("su_create", "POST", "/suites", "content.create",
             {"name": "su-grid-x"}, closed=_NO_DIRECT_CREATE, unique="su-grid-x",
             passes=(201, None)),
    Endpoint("it_list", "GET", "/integration-tasks", "project.read"),
    Endpoint("it_get", "GET", "/integration-tasks/999999", "project.read",
             passes=_MISS),
    Endpoint("bind_list", "GET", "/bindings", "project.read"),
    Endpoint("rd_list", "GET", "/report-definitions", "project.read"),
    Endpoint("rd_create", "POST", "/report-definitions", "content.create",
             {"name": "grid"}, public_key="public.govern", passes=(201, None)),
    Endpoint("rd_get", "GET", "/report-definitions/999999", "project.read",
             passes=_MISS),
    # 改 / 删按行寻址,探针用**真行**(seed="rd",维护者 = writer):旧代码先
    # 装载行再判角色,不存在的行会让读者在角色闸之前 404,量出来的「放行」
    # 只是「走到了行装载」。行级结论(表 B report_definition)写在 after_gate
    Endpoint("rd_put", "PUT", "/report-definitions/{rd}", "content.write",
             {}, row=True, seed="rd"),
    Endpoint("rd_delete", "DELETE", "/report-definitions/{rd}",
             "content.delete", row=True, seed="rd", passes=(204, None)),
    # ── 切片 1d-③:账户组合。§7 能力矩阵对公共项目关闭 account_combo —— 容器
    # 约束,登记为 closed(回 422 account_combo_capability_disabled);新建走
    # 创建门(公共库上回 422 public_project_create_forbidden)。改 / 换默认 /
    # 删的探针用真行(seed="ac");详情 / 诊断用不存在的行 ──
    Endpoint("ac_list", "GET", "/account-combos", "project.read",
             closed=_NO_COMBOS),
    Endpoint("ac_create", "POST", "/account-combos", "content.create",
             {"name": "grid"}, closed=_NO_DIRECT_CREATE, passes=(201, None)),
    Endpoint("ac_get", "GET", "/account-combos/999999", "project.read",
             closed=_NO_COMBOS, passes=(404, "account_combo_not_found")),
    Endpoint("ac_patch", "PATCH", "/account-combos/{ac}", "content.write",
             {"description": "grid"}, closed=_NO_COMBOS, seed="ac"),
    Endpoint("ac_set_default", "POST", "/account-combos/{ac}/set-default",
             "content.write", closed=_NO_COMBOS, seed="ac"),
    Endpoint("ac_delete", "DELETE", "/account-combos/{ac}", "content.delete",
             closed=_NO_COMBOS, seed="ac", passes=(204, None)),
    Endpoint("ac_probe", "POST", "/account-combos/probe-context",
             "project.read", {}, closed=_NO_COMBOS),
    Endpoint("ac_diagnosis", "GET", "/account-combos/999999/diagnosis",
             "project.read", closed=_NO_COMBOS,
             passes=(404, "account_combo_not_found")),
    # ── 切片 1e:加入申请。析出分析与发起:资格同 promotion.request(可写角色)——
    # 分析是预览,不看生命周期;发起是扩张,归档起 409。探针用不存在的来源场景
    # (过门后 404)。按申请 id 寻址的端点在普通项目里造一条待裁决申请
    # (seed="pm";申请人 = joiner,不在被测身份里,所以走的都是「非申请人」那条
    # 路)。详情:无资格与不存在同形(404);批准 / 驳回:可见但无资格的成员
    # 403(成员本来就知道申请存在),项目不可见 404。批准带一项冲突、空裁决 → 过门后 422
    # decisions_mismatch;驳回走收缩档的 promotion.reject:归档后仍可,删除态 409 ──
    Endpoint("pm_analyze", "POST", "/promotions/analyze", "promotion.request",
             {"kind": "scenario", "sourceId": "sc-grid-none"}, closed=_NO_JOIN,
             qualified=True, passes=_MISS),
    Endpoint("pm_create", "POST", "/promotions", "promotion.request",
             {"kind": "scenario", "sourceId": "sc-grid-none"}, closed=_NO_JOIN,
             passes=_MISS),
    Endpoint("pm_list", "GET", "/promotions", "project.read", closed=_NO_JOIN),
    Endpoint("pm_get", "GET", "", "promotion.approve", seed="pm",
             closed=_NO_PROMOTIONS, qualified=True, hidden=True,
             query="/project-promotions/{pm}"),
    Endpoint("pm_approve", "POST", "", "promotion.approve",
             {"decisions": []}, seed="pm", closed=_NO_PROMOTIONS,
             query="/project-promotions/{pm}/approve",
             passes=(422, "decisions_mismatch")),
    Endpoint("pm_reject", "POST", "", "promotion.reject", {"reason": "grid"},
             seed="pm", closed=_NO_PROMOTIONS,
             query="/project-promotions/{pm}/reject"),
    # ── 切片 1e-②:Carry 批(适配中心,不在项目前缀下)。资格 = 表 C
    # carry.batch.manage,按批的作用域项目判:私有空间 = 属主、普通项目 = 项目
    # 管理员、公共层 = Admin+。开批是扩张动作(归档起 409);批次的读不看生命
    # 周期(读归档项目的批次不 409),写看。造数(seed="cb"):在容器的作用域上放
    # 一个 rolled_back 的批 + 一条 conflict 的 op —— 过门之后每个写端点都在状态机
    # 处被挡,不写任何行。开批端点真建批,展示锚固定,用完即清 ──
    Endpoint("cb_open_project", "POST", "", "carry.batch.manage",
             {"service": _CB_OPEN_SERVICE, "scope": "project", "projectId": 0},
             query="/adaptations/carry-batches", passes=(201, None)),
    Endpoint("cb_open_global", "POST", "", "carry.batch.manage",
             {"service": _CB_OPEN_SERVICE}, query="/adaptations/carry-batches",
             only=("U_active",), passes=(201, None)),
    Endpoint("cb_get", "GET", "", "carry.batch.manage", seed="cb",
             query="/adaptations/batches/{cb}", ops_face=True, qualified=True),
    Endpoint("cb_create_op", "POST", "", "carry.batch.manage",
             {"opType": "addCarryBinding", "payload": {"path": "$.a", "value": "g"}},
             seed="cb", query="/adaptations/batches/{cb}/ops", ops_face=True,
             passes=_STATE_409),
    Endpoint("cb_apply", "POST", "", "carry.batch.manage", seed="cb",
             query="/adaptations/ops/{op}/apply", ops_face=True,
             passes=_STATE_409),
    Endpoint("cb_skip", "POST", "", "carry.batch.manage", seed="cb",
             query="/adaptations/ops/{op}/skip", ops_face=True,
             passes=_STATE_409),
    Endpoint("cb_patch", "PATCH", "", "carry.batch.manage", {"payload": {}},
             seed="cb", query="/adaptations/ops/{op}", ops_face=True,
             passes=_STATE_409),
    Endpoint("cb_rollback", "POST", "", "carry.batch.manage", seed="cb",
             query="/adaptations/batches/{cb}/rollback", ops_face=True,
             passes=_STATE_409),
    Endpoint("cbp_get", "GET", "", "carry.batch.manage", seed="cbp",
             query="/adaptations/batches/{cbp}", only=("N_active",),
             personal=True),
    Endpoint("cbp_create_op", "POST", "", "carry.batch.manage",
             {"opType": "addCarryBinding", "payload": {"path": "$.a", "value": "g"}},
             seed="cbp", query="/adaptations/batches/{cbp}/ops",
             only=("N_active",), personal=True, passes=_STATE_409),
    # ── 切片 1f-①:集成模板的改 / 删(按模板 id 寻址,不在项目前缀下)。资格 =
    # 表 C integration.manage,按模板所在的项目判:私有空间 = 属主、普通项目 =
    # 可写角色(D4:属主不留特权)、公共库 = 行级管辖(表 B integration_template.
    # write:维护者 ∨ 平台模板的 Admin+),写在 after_gate。改与删都是扩张动作,
    # 归档起 409(删此前不过状态门)。造数(seed="it"):容器里一个模板,属主 =
    # writer(私有容器 = 容器属主,不在被测身份之外);公共库另有一个平台模板
    # (seed="itp",只在 U_active)。改的探针带一个非法 cron —— 过门之后 422
    # cron_invalid,不写任何行;删真软删,用完即清 ──
    Endpoint("tp_patch", "PATCH", "", "integration.manage", {"triggerCron": "grid"},
             seed="it", row=True, query="/integration/tasks/{it}",
             passes=(422, "cron_invalid")),
    Endpoint("tp_delete", "DELETE", "", "integration.manage", seed="it", row=True,
             query="/integration/tasks/{it}", passes=(200, None)),
    # 「只解绑令牌」:收缩档的 integration.unbind(格同 integration.manage;归档后
    # 仍可,删除态 409)。造数的模板没绑令牌,过门之后停在 409 token_not_bound
    Endpoint("tp_unbind", "PATCH", "", "integration.unbind", {"tokenId": None},
             seed="it", row=True, query="/integration/tasks/{it}",
             passes=(409, "token_not_bound")),
    Endpoint("tpp_patch", "PATCH", "", "integration.manage",
             {"triggerCron": "grid"}, seed="itp", row=True,
             query="/integration/tasks/{itp}", only=("U_active",),
             passes=(422, "cron_invalid")),
    Endpoint("tpp_delete", "DELETE", "", "integration.manage", seed="itp",
             row=True, query="/integration/tasks/{itp}", only=("U_active",),
             passes=(200, None)),
    # ── 切片 1f-②:集成模板的读面与订阅面(按模板 id 寻址)。读面 = 表 C
    # project.read(详情 / 订阅摘要 / 预览 / fork 的来源侧;归档项目上照常可看);
    # 立即执行 / 确认订阅 / 启动是扩张动作 integration.subscribe(归档起 409);
    # 退订 / 自暂停是收缩动作 integration.subscription.manage(收缩档:活动与
    # 归档可做,删除态 409;行级 = 自己的订阅)。公共模板没有订阅这回事:立即
    # 执行 / 确认订阅是各自的 409(登记为容器约束),暂停 / 启动是 404
    # subscription_not_found;退订在公共库那一格是行级 —— 过门上锁,没有订阅行
    # 无事可做(204),遗留订阅的持有人退得掉。
    # 造数同 seed="it"(场景 id 不存在):过门之后摘要 / 预览 / 确认 / fork(公共库)
    # 停在 404 scenario_not_found,立即执行停在 409 subscription_required,
    # 退订 / 暂停 / 启动停在 404 subscription_not_found,fork(非公共)停在
    # 422 template_not_public —— 都不写任何行。退订没有订阅行时无事可做
    # (204,幂等),公共模板上也一样 ──
    Endpoint("tr_get", "GET", "", "project.read", seed="it",
             query="/projects/{pid}/integration-tasks/{it}"),
    Endpoint("tr_summary", "GET", "", "project.read", seed="it",
             query="/integration/tasks/{it}/subscription-summary",
             passes=(404, "scenario_not_found")),
    Endpoint("tr_preview", "POST", "", "project.read",
             {"triggerCron": "*/5 * * * *"}, seed="it",
             query="/integration/tasks/{it}/subscription/preview",
             passes=(404, "scenario_not_found")),
    Endpoint("tr_run", "POST", "", "integration.subscribe", seed="it",
             query="/integration/tasks/{it}/run",
             closed={"public": (409, "public_template_dispatch_forbidden")},
             passes=(409, "subscription_required")),
    Endpoint("tr_subscribe", "POST", "", "integration.subscribe",
             {"confirmation": {"triggerCron": "*/5 * * * *"},
              "expectedFingerprint": "grid"}, seed="it",
             query="/integration/tasks/{it}/subscribe",
             closed={"public": (409, "public_template_subscribe_forbidden")},
             passes=(404, "scenario_not_found")),
    Endpoint("tr_unsubscribe", "DELETE", "", "integration.subscription.manage",
             seed="it", row=True,
             query="/integration/tasks/{it}/subscription", passes=(204, None)),
    Endpoint("tr_pause", "POST", "", "integration.subscription.manage",
             seed="it", row=True,
             query="/integration/tasks/{it}/subscription/pause",
             closed={"public": (404, "subscription_not_found")},
             passes=(404, "subscription_not_found")),
    Endpoint("tr_resume", "POST", "", "integration.subscribe", seed="it",
             query="/integration/tasks/{it}/subscription/resume",
             closed={"public": (404, "subscription_not_found")},
             passes=(404, "subscription_not_found")),
    Endpoint("tr_fork", "POST", "", "project.read", {}, seed="it",
             query="/integration/tasks/{it}/fork"),
    # ── 切片 1f-③:集成模板的创建面与治理面。项目路径新建 = 表 C
    # integration.create(私有空间属主、普通项目可写角色;公共库整格交给
    # 行级 —— 引用的公共场景的维护者,由创建核心判),扩张动作,归档起 409。
    # 探针体 visibility=public:私有 / 普通项目上过了门停在 422
    # path_body_conflict,公共库上引用的场景不存在,停在 404
    # scenario_not_found —— 都不建行。转为平台模板 = public.govern(公共库 ∧
    # Admin+,读档:不看生命周期):只对已在公共项目的模板成立,其余 422
    # (容器约束,先于权限);Admin+ 真置标记(幂等),用完即清。转移维护者 =
    # content.transfer(公共库 row ∨ Admin+;仅公共模板,其余与不存在同形):
    # 行级 = 现任维护者 ∨ Admin+,受让人用不存在的 id —— 过门之后 422
    # transferee_invalid,不写任何行 ──
    Endpoint("tc_create", "POST", "/integration-tasks", "integration.create",
             {"name": "grid", "scenarioId": "sc-grid-none",
              "visibility": "public"}, row=True),
    Endpoint("tz_platformize", "POST", "", "public.govern", seed="it",
             query="/integration/tasks/{it}/platformize",
             closed={"private": (422, "scenario_not_public"),
                     "normal": (422, "scenario_not_public")}),
    Endpoint("tt_transfer", "POST", "", "content.transfer", {"toUserId": 0},
             seed="it", row=True,
             query="/integration/tasks/{it}/transfer",
             closed={"private": (404, "not_found"),
                     "normal": (404, "not_found")},
             passes=(422, "transferee_invalid")),
    # 执行记录的取消 / 删除(授权体系切片 1g-③):按执行 id 寻址,不在项目前缀下。
    # 先定域再求值 —— 执行双键定位到的项目就是这一格的容器;项目在删除流程中
    # 定域为冻结,读、取消、删除一律拒绝(对谁都 404,见 expected)。造数:容器里
    # 别人(writer)发起的一条场景执行 —— 取消用 running(带一条活的 cases 任务行,
    # 取消只写取消位,不触发僵尸收口),删除用终态;发起人本人那一腿只对 writer
    # 成立(row_subjects),项目管理员那一腿是 D5。个人域(ad_hoc)与令牌主体由专项
    # 用例钉(tests/test_authz_1g_execution_actions.py)──
    Endpoint("ex_cancel", "POST", "", "execution.cancel", seed="ex_run",
             row=True, row_subjects=("writer",), miss_code=None,
             query="/executions/{ex_run}/cancel"),
    Endpoint("ex_delete", "DELETE", "", "execution.delete", seed="ex_done",
             row=True, row_subjects=("writer",), miss_code=None,
             query="/executions/{ex_done}", passes=(204, None)),
)

class Grid:
    """造数与发请求。身份一次建好;容器每个格子新建一个。"""

    def __init__(self, client) -> None:
        self.client = client
        self.headers: dict[str, dict[str, str]] = {}
        self.uid: dict[str, int] = {}
        self.default_pid = self.public_pid = 0
        self._n = 0
        self._seq = 0
        self._run = uuid4().hex[:8]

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

    async def _seed_rd(self, pid: int) -> int:
        """在容器里造一条报告定义(维护者 = writer;单例容器先清后造)。"""
        from app.models.report_definition import ReportDefinitionRow

        async with db_module.SessionLocal() as db:
            await self._delete_rd(db, pid)
            row = ReportDefinitionRow(project_id=pid, name="grid",
                                      owner_id=self.uid["writer"])
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_rd(self, pid: int) -> None:
        async with db_module.SessionLocal() as db:
            await self._delete_rd(db, pid)
            await db.commit()

    @staticmethod
    async def _delete_rd(db, pid: int) -> None:
        from app.models.report_definition import ReportDefinitionRow

        await db.execute(delete(ReportDefinitionRow).where(
            ReportDefinitionRow.project_id == pid,
            ReportDefinitionRow.name == "grid"))

    async def _seed_ac(self, pid: int) -> int:
        """在容器里造一条账户组合(名字 grid、无条目、非默认;单例容器先清后造)。"""
        from app.models.account_combo import AccountCombo

        async with db_module.SessionLocal() as db:
            await self._delete_ac(db, pid)
            row = AccountCombo(project_id=pid, name="grid", description="",
                               payload={"entries": []})
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_ac(self, pid: int) -> None:
        async with db_module.SessionLocal() as db:
            await self._delete_ac(db, pid)
            await db.commit()

    @staticmethod
    async def _delete_ac(db, pid: int) -> None:
        from app.models.account_combo import AccountCombo

        await db.execute(delete(AccountCombo).where(
            AccountCombo.project_id == pid, AccountCombo.name == "grid"))

    async def _seed_pm(self, pid: int, kind: str) -> int:
        """在普通项目里造一条待裁决的加入申请(申请人 = joiner,不在被测身份
        里;带一项冲突,空裁决必 422 decisions_mismatch)。私有 / 公共容器
        没有加入申请:不造,路径上的 id 用不存在的值(先装载申请即 404)。"""
        if kind != Project.KIND_NORMAL:
            return 999999
        from app.models.project_promotion import ProjectPromotion

        async with db_module.SessionLocal() as db:
            await self._delete_pm(db, pid)
            row = ProjectPromotion(
                project_id=pid, kind="scenario", source_id="sc-grid-pm",
                applicant_id=self.uid["joiner"], status="pending",
                conflicts=[{"service": "gridsvc", "path": "$.a",
                            "sourceValue": "s", "projectValue": "p"}])
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_pm(self, pid: int) -> None:
        async with db_module.SessionLocal() as db:
            await self._delete_pm(db, pid)
            await db.commit()

    async def _delete_pm(self, db, pid: int) -> None:
        """连带清掉驳回留下的通知与审计行 —— 别的用例数「全部驳回审计恰好
        一条」,网格不能给它添行。"""
        from app.models.permission import AuditLog, Notification
        from app.models.project_promotion import ProjectPromotion

        promo_ids = [str(i) for i in (await db.execute(
            select(ProjectPromotion.id).where(
                ProjectPromotion.project_id == pid,
                ProjectPromotion.source_id == "sc-grid-pm"))).scalars().all()]
        if promo_ids:
            await db.execute(delete(AuditLog).where(
                AuditLog.action == "promotion.reject",
                AuditLog.resource_id.in_(promo_ids)))
        await db.execute(delete(Notification).where(
            Notification.user_id == self.uid["joiner"],
            Notification.type.in_(["project_promotion.rejected",
                                   "project_promotion.approved"])))
        await db.execute(delete(ProjectPromotion).where(
            ProjectPromotion.id.in_([int(i) for i in promo_ids])))

    async def _seed_cb(self, pid: int) -> tuple[str, int]:
        """在容器的作用域上造一个 carry 批:状态 rolled_back,带一条 conflict 的
        op —— 过门之后每个写端点都在状态机处被挡,不写任何行。"""
        return await self._seed_batch("project", pid, "gridcb")

    async def _seed_cbp(self) -> tuple[str, int]:
        """个人层 carry 批(层已退役,只剩存量行;属主 = joiner,不在被测身份里)。"""
        return await self._seed_batch("user", self.uid["joiner"], "gridcbp")

    async def _seed_batch(self, scope: str, scope_id: int, tag: str
                          ) -> tuple[str, int]:
        from app.models.adaptation_batch import AdaptationBatch
        from app.models.adaptation_op import AdaptationOp

        batch_id = f"{tag}-{uuid4().hex[:12]}"
        async with db_module.SessionLocal() as db:
            db.add(AdaptationBatch(
                batch_id=batch_id, kind="carry", carry_scope=scope,
                carry_scope_id=scope_id, endpoint_id=f"carry:{tag}",
                from_version="-", to_version="-", status="rolled_back",
                # 详情响应的 operatorId 必填:开批人 = joiner(不在被测身份里)
                operator_id=self.uid["joiner"], operator_name="grid"))
            op = AdaptationOp(batch_id=batch_id, op_type="addCarryBinding",
                              payload={"path": "$.a", "value": "grid"},
                              status="conflict")
            db.add(op)
            await db.commit()
            return batch_id, op.id

    @staticmethod
    async def _delete_batches(db, *where) -> None:
        """按批删干净:op、快照、批次行。"""
        from app.models.adaptation_batch import AdaptationBatch
        from app.models.adaptation_op import AdaptationOp
        from app.models.adaptation_snapshot import AdaptationSnapshot

        ids = select(AdaptationBatch.batch_id).where(*where)
        await db.execute(delete(AdaptationOp).where(
            AdaptationOp.batch_id.in_(ids)))
        await db.execute(delete(AdaptationSnapshot).where(
            AdaptationSnapshot.batch_id.in_(ids)))
        await db.execute(delete(AdaptationBatch).where(*where))

    async def _clear_cb(self, batch_id: str | None) -> None:
        if batch_id is None:
            return
        from app.models.adaptation_batch import AdaptationBatch

        async with db_module.SessionLocal() as db:
            await self._delete_batches(
                db, AdaptationBatch.batch_id == batch_id)
            await db.commit()

    async def _seed_it(self, pid: int, owner: str, *, platform: bool = False
                       ) -> int:
        """在容器里造一个集成模板(属主 = ``owner``;``platform`` = 平台模板
        标记,公共库上行级管辖的第二个入口)。订阅与执行都不造:删的探针
        真软删,暂停订阅 / 通知订阅者两步无事可做。"""
        from app.models.integration_task import IntegrationTask

        async with db_module.SessionLocal() as db:
            row = IntegrationTask(
                name="grid", owner_id=self.uid[owner], target_type="scenario",
                scenario_id="sc-grid-none", project_id=pid,
                is_platform_template=platform)
            db.add(row)
            await db.commit()
            return row.id

    async def _clear_it(self, tid: int | None) -> None:
        from app.models.integration_task import IntegrationTask

        async with db_module.SessionLocal() as db:
            await db.execute(delete(IntegrationTask).where(
                IntegrationTask.id == tid))
            await db.commit()

    async def _seed_ex(self, pid: int, *, running: bool) -> int:
        """在容器里造一条 writer 发起的场景执行(双键 = 容器)。``running``:
        带一条活的 cases 任务行 —— 取消只写取消位,不触发僵尸收口(那条路
        走另一个会话工厂,不在本格的事务里);False:终态(删除要求终态)。"""
        from app.models.execution import ExecutionJob

        from tests.execution_seed import seed_execution

        async with db_module.SessionLocal() as db:
            self._n += 1
            ex = await seed_execution(
                db, owner_id=self.uid["writer"], project_id=pid,
                scenario_id=f"sc-grid-ex-{self._n}", owner_name="grid",
                status="running" if running else "done",
                total_runs=1, passed=0 if running else 1)
            db.add(ex)
            await db.flush()
            if running:
                db.add(ExecutionJob(execution_id=ex.id, status="running",
                                    kind="cases", payload={}))
            await db.commit()
            return ex.id

    async def _clear_ex(self, eid: int | None) -> None:
        from app.models.execution import Execution, ExecutionJob

        async with db_module.SessionLocal() as db:
            await db.execute(delete(ExecutionJob).where(
                ExecutionJob.execution_id == eid))
            await db.execute(delete(Execution).where(Execution.id == eid))
            await db.commit()

    async def _clear_opened(self) -> None:
        """开批探针会真建批(默认空间与公共项目是单例),用完即清。"""
        from app.models.adaptation_batch import AdaptationBatch

        async with db_module.SessionLocal() as db:
            await self._delete_batches(
                db, AdaptationBatch.endpoint_id == f"carry:{_CB_OPEN_SERVICE}")
            await db.commit()

    async def call(self, ep: Endpoint, state: str, subject: str
                   ) -> tuple[int, str | None]:
        pid = await self.container(state)
        ids: dict[str, int | str] = {}
        if ep.seed == "xc":
            ids["xc"] = await self._seed_xc(pid)
        elif ep.seed == "tok":
            ids["tok"] = await self._seed_tok(pid, self.uid[subject])
        elif ep.seed == "rd":
            ids["rd"] = await self._seed_rd(pid)
        elif ep.seed == "ac":
            ids["ac"] = await self._seed_ac(pid)
        elif ep.seed == "pm":
            ids["pm"] = await self._seed_pm(pid, STATES[state][0])
        elif ep.seed == "cb":
            ids["cb"], ids["op"] = await self._seed_cb(pid)
        elif ep.seed == "cbp":
            ids["cbp"], ids["op"] = await self._seed_cbp()
        elif ep.seed == "it":
            # 模板属主 = writer(可写成员);私有容器 = 容器属主(别人不可见)
            ids["it"] = await self._seed_it(
                pid, STATES[state][2] or "writer")
        elif ep.seed == "itp":
            ids["itp"] = await self._seed_it(pid, "writer", platform=True)
        elif ep.seed == "ex_run":
            ids["ex_run"] = await self._seed_ex(pid, running=True)
        elif ep.seed == "ex_done":
            ids["ex_done"] = await self._seed_ex(pid, running=False)
        path = ep.path.format(writer=self.uid["writer"], reader=self.uid["reader"],
                              **ids)
        body = None
        if ep.body is not None:
            body = dict(ep.body)
            if "userId" in body:
                body["userId"] = self.uid["joiner"]
            if "projectId" in body:
                body["projectId"] = pid          # 开批探针:项目层 = 本格的容器
            if ep.unique is not None:
                self._seq += 1
                body = json.loads(json.dumps(body).replace(
                    ep.unique, f"{ep.unique[:-2]}-{self._run}{self._seq}"))
        url = (f"/api{ep.query.format(pid=pid, **ids)}"
               if ep.query is not None else f"{PREFIX}/{pid}{path}")
        try:
            r = await self.client.request(
                ep.method, url, headers=self.headers[subject], json=body)
        finally:
            if ep.seed == "xc":
                await self._clear_xc(pid)
            elif ep.seed == "tok":
                await self._clear_tok(pid)
            elif ep.seed == "rd" or ep.name == "rd_create":
                # 新建探针会真建行;默认空间与公共项目是单例,用完即清
                await self._clear_rd(pid)
            elif ep.seed == "ac" or ep.name == "ac_create":
                await self._clear_ac(pid)
            elif ep.seed == "pm":
                await self._clear_pm(pid)
            elif ep.seed in ("cb", "cbp"):
                await self._clear_cb(ids.get(ep.seed))
            elif ep.seed in ("it", "itp"):
                await self._clear_it(ids.get(ep.seed))
            elif ep.seed in ("ex_run", "ex_done"):
                await self._clear_ex(ids.get(ep.seed))
            elif ep.name in ("cb_open_project", "cb_open_global"):
                await self._clear_opened()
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


def effective_key(ep: Endpoint, kind: str) -> str:
    """端点在这种容器上实际取的键(公共库可另取 ``public_key``)。"""
    if ep.public_key is not None and kind == Project.KIND_PUBLIC:
        return ep.public_key
    assert ep.key is not None
    return ep.key


def table_c_bound(ep: Endpoint, state: str, subject: str) -> B.Bound:
    """把格子摆成表 C 求值器认的形状(内存对象,不碰库)再求上界。"""
    kind, status, owner, _default = STATES[state]
    project = SimpleNamespace(id=-1, kind=kind, status=status,
                              owner_id=1 if subject == owner else None)
    ctx = AuthzContext(
        project_roles={-1: NORMAL_MEMBERS[subject]} if subject in NORMAL_MEMBERS else {},
        private_project_ids=frozenset(), public_project_id=-1)
    return B.bound(effective_key(ep, kind), Subject(id=1, platform_role=SUBJECT_ROLES[subject]),
                   B.ProjectScope(project), ctx)


#: 报告定义真行探针的行级结论(表 B report_definition;随行判,不随状态):
#: 行维护者(造数 = writer)在三类容器都可写;普通项目的可写角色是贡献者
#: (只在普通项目);公共库上 Admin+ 可下架(steward),不可编辑
_RD_CONTRIBUTORS = frozenset({"writer", "pad", "ops_writer", "ops_pad"})
#: 平台 Admin+(表 A 的 ops.write:admin 与 super_admin)。报告定义的下架面
#: (steward)与集成平台模板的管理面(表 B 谓词 platform_admin)都读它
_OPS_ADMINS = frozenset(name for name, role in SUBJECT_ROLES.items()
                        if role != "user")
_RD_STEWARDS = _OPS_ADMINS


def after_gate(ep: Endpoint, state: str, subject: str) -> tuple[int, str | None]:
    """表 C 放行之后端点自己的、随容器状态或身份而变的结果(资源约束、
    状态机、行级谓词);不随状态变的用 ``ep.passes``。"""
    kind, _status, owner, is_default = STATES[state]
    if ep.name == "archive":
        return (409, "default_space_not_archivable") if is_default else (200, None)
    if ep.name == "delete":
        return (409, "default_space_protected") if is_default else (204, None)
    if ep.name == "remove_member":
        # 私有 / 公共项目不落成员行;公共库上平台 admin 走到这里(清理
        # 遗留行的通道),找不到行即 404
        return (204, None) if kind == Project.KIND_NORMAL else (404, "not_found")
    if ep.seed == "rd":
        allowed = ({owner} if kind == "private"
                   else {"writer"} if kind == "public" else _RD_CONTRIBUTORS)
        if ep.name == "rd_delete" and kind == "public":
            allowed = allowed | _RD_STEWARDS
        return ep.passes if subject in allowed else (403, "not_maintainer")
    if ep.name == "tr_fork":
        # fork 只对公共模板成立(422 指路);公共库里造数的场景不存在,停在 404
        return ((404, "scenario_not_found") if kind == Project.KIND_PUBLIC
                else (422, "template_not_public"))
    if ep.name == "tc_create":
        # 路径与请求体的归属闸:私有 / 普通项目路径下 visibility 须非 public;
        # 公共库里造数引用的场景不存在,停在 404
        return ((404, "scenario_not_found") if kind == Project.KIND_PUBLIC
                else (422, "path_body_conflict"))
    if ep.name == "tt_transfer" and kind == Project.KIND_PUBLIC:
        # 行级 = 表 B integration_template.transfer:现任维护者(造数 =
        # writer)∨ Admin+
        allowed = {"writer"} | _OPS_ADMINS
        return ep.passes if subject in allowed else (403, "forbidden")
    if ep.name in ("tp_patch", "tp_delete", "tp_unbind", "tpp_patch", "tpp_delete") \
            and kind == Project.KIND_PUBLIC:
        # 集成模板在公共库整格交给行级(表 B integration_template.write):
        # 维护者(造数 = writer),或平台模板 ∧ Admin+(谓词 platform_admin)。
        # 私有空间与普通项目的行级结论与项目级的格重合,门已经判过
        allowed = {"writer"} | (_OPS_ADMINS if ep.seed == "itp" else set())
        return ep.passes if subject in allowed else (403, "forbidden")
    return ep.passes


def expected(ep: Endpoint, state: str, subject: str) -> tuple[int, str | None]:
    kind, status, _owner, _default = STATES[state]
    is_ops = SUBJECT_ROLES[subject] != "user"
    if ep.personal:
        # 个人层的批没有项目可判:本人以外无资格(与不存在同形);Admin+ 读
        # 得到、写不得(不旁路私有,与私有空间的批同口径)
        if not is_ops:
            return (403, "capability_forbidden")
        if ep.method == "GET":
            return after_gate(ep, state, subject)
        return (404, "not_found")
    if ep.ops_face:
        if is_ops and ep.method == "GET":
            # 批次与漂移对平台 admin 保持可见:读不设限
            return after_gate(ep, state, subject)
        if not is_ops and not visible(state, subject):
            # 运维面「门在取数之前」:非 Admin+ 的无资格与不存在同形,不借批 / op
            # 的 id 探测项目与批次的存在性
            return (403, "capability_forbidden")
    if ep.seed in ("ex_run", "ex_done") and status in CLOSING:
        # 执行先定域:项目在删除流程中 → 冻结,读、取消、删除一律拒绝(与不
        # 存在同形;可见性这一步就已经不过)
        return (404, ep.miss_code)
    if not visible(state, subject):
        return (404, ep.miss_code)
    if kind in ep.closed:
        return ep.closed[kind]
    if ep.capability is not None and capability_enabled(kind, ep.capability) is not True:
        return (403, "capability_forbidden")
    verdict = table_c_bound(ep, state, subject)
    if verdict is B.Bound.ROW and not ep.row:
        raise AssertionError(f"{ep.name}: 项目级闸遇到行级管辖(应改走行级闸)")
    if verdict is B.Bound.ROW and ep.row_subjects is not None \
            and subject not in ep.row_subjects:
        # 行事实(发起人本人)只对造数的属主成立;其余落进 ROW 的可见身份无资格
        return (403, "behavior_forbidden")
    if verdict is B.Bound.DENY:
        return (404, ep.miss_code) if ep.hidden else (403, "behavior_forbidden")
    if not ep.qualified and B.frozen(effective_key(ep, kind), status):
        # 删除流程中的管理面封闭始终是 project_not_active(比端点的专用码具体)
        return (409, "project_not_active" if status in CLOSING else ep.frozen_code)
    return after_gate(ep, state, subject)


def cells(ep: Endpoint):
    for state in STATES:
        if ep.only and state not in ep.only:
            continue
        for subject in SUBJECT_ROLES:
            yield f"{ep.name}|{state}|{subject}", state, subject


@pytest.mark.parametrize("ep", ENDPOINTS, ids=[e.name for e in ENDPOINTS])
async def test_project_endpoints_match_table_c(client, ep: Endpoint):
    grid = Grid(client)
    await grid.setup()
    mismatch: dict[str, tuple] = {}
    for cell, state, subject in cells(ep):
        got = await grid.call(ep, state, subject)
        want = expected(ep, state, subject)
        if tuple(got) != want:
            mismatch[cell] = (got, want)
    assert not mismatch, "\n".join(
        f"{cell}: 实际 {got} / 表 C 期望 {want}" for cell, (got, want) in mismatch.items())
