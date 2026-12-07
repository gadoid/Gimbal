"""表 C(授权体系实现方案 §3.4–§3.5,切片 1a):登记、快照对拍、三态求值。

矩阵从登记表生成只能证明「代码与表一致」(自证循环);tests/
authz_expected.yaml 的 ``table_c`` 段是照方案 §3.4 的表**手抄**的人工审定
期望,证明「表本身是对的」。两处不一致即红 —— 落地当天它就抓到一处:
``project.read`` 公共库列,单源与快照抄错了两处不同的格子,回方案
原文(§3.4 ``o | pr | mem``)才定下来。

求值测试全部用内存对象(主体 × 容器 × 关系),不碰库 —— 求值器是纯
函数,上下文由调用方注入。期望集合按方案 §3.4 逐格手数,不从登记表推。
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from app.authz import AuthzContext, Subject, project_behaviors, subject_of, subjects
from app.authz import behaviors as B
from app.models.project import Project
from app.models.project import ProjectMember as PM

_YAML = yaml.safe_load(
    Path(__file__).with_name("authz_expected.yaml").read_text(encoding="utf-8"))

_LIFE_LABELS = {
    "读": B.Life.READ,
    "扩张": B.Life.EXPAND,
    "收缩": B.Life.SHRINK,
    "仅 active": B.Life.ONLY_ACTIVE,
    "仅 archived": B.Life.ONLY_ARCHIVED,
    "active 与 archived": B.Life.ACTIVE_AND_ARCHIVED,
}
# 「无项目」列:快照写方案原话,单源记机器可判的标记
_NONE_ALIAS = {"仅个人令牌（主体类型表 §3.9）": "personal_token_only"}


# ── 快照对拍 ──────────────────────────────────────────────────────────

def _yaml_cell(value: list[str]) -> B.Cell:
    if value == [B.NONE]:
        return ()
    return tuple(
        tuple(t.strip() for t in alt.replace("(", " ").replace(")", " ").split("∧"))
        for alt in value)


def _yaml_life(key: str) -> B.Life:
    label = _YAML["table_c"][key]["life"]
    if label == "随 token.manage":            # token.hold 随 token.manage(扩张)
        label = _YAML["table_c"]["token.manage"]["life"]
    return _LIFE_LABELS[label]


def _yaml_none(key: str) -> str:
    (value,) = _YAML["table_c"][key]["none"]
    return B.NONE if value == B.NONE else _NONE_ALIAS.get(value, value)


def test_table_c_has_the_39_keys_of_the_plan():
    # 37 键为 2026-12-04 定稿;project.transfer 随「私有空间与协作项目补全」
    # 切片 2 加入(2026-12-06);member.leave 随授权体系切片 2a(自助退出,D9)
    assert len(B.TABLE_C) == 39
    assert set(B.TABLE_C) == set(_YAML["table_c"])


@pytest.mark.parametrize("key", sorted(B.TABLE_C))
def test_registry_matches_hand_transcribed_snapshot(key: str):
    row = _YAML["table_c"][key]
    behavior = B.TABLE_C[key]
    assert {col: _yaml_cell(row[col]) for col in ("private", "public", "normal")} \
        == behavior.cells, key
    assert _yaml_none(key) == behavior.no_project, key
    assert _yaml_life(key) == behavior.life, key


def test_platform_role_cells_are_exactly_the_registered_ones():
    """平台角色只以两种形态出现:project.delete 普通项目列的第二签,与
    公共库治理格里的 pa。单源算出的集合、快照登记的清单、快照表格自身
    推出的集合,三者相等。"""
    assert B.PLATFORM_ROLE_CELLS == set(_YAML["table_c_platform_role_cells"])
    assert len(B.PLATFORM_ROLE_CELLS) == 8
    from_snapshot = set()
    for key, row in _YAML["table_c"].items():
        for col in ("private", "public", "normal"):
            terms = {t for alt in _yaml_cell(row[col]) for t in alt}
            if "pa" in terms or terms & set(B.CAPABILITIES):
                from_snapshot.add(f"{key}.{col}")
    assert from_snapshot == B.PLATFORM_ROLE_CELLS


def test_no_project_column_holds_only_the_three_execution_keys():
    with_value = {k for k, b in B.TABLE_C.items() if b.no_project != B.NONE}
    assert with_value == {"execute", "execution.cancel", "execution.delete"}
    assert B.TABLE_C["execute"].no_project == "personal_token_only"
    assert B.TABLE_C["execution.cancel"].no_project == "row"
    assert B.TABLE_C["execution.delete"].no_project == "row"


#: 每个项目级谓词只登记在一种容器的格里 —— ``hit()`` 据此不判容器类型
PREDICATE_HOME = {
    "o": Project.KIND_PRIVATE,
    "mem": Project.KIND_NORMAL,
    "con": Project.KIND_NORMAL,
    "pad": Project.KIND_NORMAL,
    "pr": Project.KIND_PUBLIC,
    "pa": Project.KIND_PUBLIC,
}


def test_predicates_live_only_in_their_container_kind():
    """形状不变量:``o`` 只在私有空间的格,``mem`` / ``con`` / ``pad`` 只在
    普通项目的格,``pr`` / ``pa`` 只在公共库的格。``hit()`` 靠它省掉逐个
    谓词的容器判定(取格那一步已经定了容器)—— 往别的容器的格里加谓词,
    先在这里红,再谈语义。"""
    assert set(PREDICATE_HOME) == B.PREDICATES
    seen = {(t, kind) for b in B.TABLE_C.values()
            for kind, cell in b.cells.items() for alt in cell for t in alt}
    assert {t for t, _ in seen} >= B.PREDICATES          # 每个谓词都在用
    for term, kind in seen:
        assert term not in PREDICATE_HOME or PREDICATE_HOME[term] == kind, (term, kind)


# ── 登记表的编码错误即刻抛错 ─────────────────────────────────────────

def test_cell_parser_shapes():
    k = "k"
    assert B._cell(B.NONE, k) == ()
    assert B._cell("pad", k) == (("pad",),)
    assert B._cell("pad ∧ ops.write", k) == (("pad", "ops.write"),)
    assert B._cell("row ∨ pa", k) == (("row",), ("pa",))
    assert B._cell("pad ∨ (mem ∧ row)", k) == (("pad",), ("mem", "row"))


@pytest.mark.parametrize("text", ["pad ∧", "∧ pad", "bogus", "pad ∨", "", "row ∨ ()"])
def test_cell_parser_rejects_malformed_or_unknown(text):
    with pytest.raises(ValueError):
        B._cell(text, "k")


def test_duplicate_key_is_rejected(monkeypatch):
    spec = (("a", "o", "—", "mem", "—", "read"),
            ("a", "o", "—", "mem", "—", "read"))
    monkeypatch.setattr(B, "_SPEC", spec)
    with pytest.raises(ValueError, match="重复登记"):
        B._parse()


def test_unknown_key_or_container_raises():
    nobody = Subject(id=1, platform_role="user")
    scope = B.ProjectScope(SimpleNamespace(id=1, kind=Project.KIND_NORMAL))
    with pytest.raises(KeyError, match="表 C 未登记"):
        B.bound("project.bogus", nobody, scope, AuthzContext.empty())
    with pytest.raises(KeyError, match="容器类型"):
        B.cell_of("project.read", "galaxy")
    with pytest.raises(KeyError, match="合取项"):
        B.hit("bogus", nobody, scope, AuthzContext.empty())
    with pytest.raises(ValueError, match="项目状态"):
        B.frozen("project.read", "limbo")


# ── 固定网格(§9.3 点名的身份)────────────────────────────────────────────
# 普通项目 N 的三种成员角色 + 平台 admin 的四种身份;私有空间 P;公共库 U。

N, P, U = 102, 100, 101
EMPTY = AuthzContext.empty()


def _project(pid: int, kind: str, *, owner=None, status=Project.STATUS_ACTIVE):
    return SimpleNamespace(id=pid, kind=kind, owner_id=owner, status=status)


def _member(uid: int, role_in_n: str, platform_role="user"):
    return (Subject(id=uid, platform_role=platform_role),
            AuthzContext(project_roles={N: role_in_n}, private_project_ids=frozenset(),
                         public_project_id=U))


def _plain(uid: int, platform_role="user"):
    return Subject(id=uid, platform_role=platform_role), EMPTY


OWNER = (Subject(id=1, platform_role="user"),
         AuthzContext(project_roles={}, private_project_ids=frozenset({P}),
                      public_project_id=U))
OUTSIDER = _plain(2)
READER = _member(3, PM.ROLE_USER)
WRITER = _member(4, PM.ROLE_MEMBER)
PAD = _member(5, PM.ROLE_ADMIN)
OPS_NONMEMBER = _plain(6, "admin")
OPS_READER = _member(7, PM.ROLE_USER, "admin")
OPS_WRITER = _member(8, PM.ROLE_MEMBER, "admin")
OPS_PAD = _member(9, PM.ROLE_ADMIN, "admin")
SUPER_NONMEMBER = _plain(10, "super_admin")

NORMAL = _project(N, Project.KIND_NORMAL)
PRIVATE = _project(P, Project.KIND_PRIVATE, owner=1)
PUBLIC = _project(U, Project.KIND_PUBLIC)


def _true_keys(who: tuple[Subject, AuthzContext], project) -> set[str]:
    subject, ctx = who
    return {k for k, v in project_behaviors(subject, project, ctx).items() if v}


def test_project_admin_in_active_normal_project():
    assert _true_keys(PAD, NORMAL) == {
        "project.read", "project.update", "project.settings", "project.archive",
        "member.read", "member.manage", "member.leave",
        "promotion.request", "promotion.approve", "promotion.reject",
        "token.read", "token.manage", "token.revoke", "token.hold",
        "credential.read", "credential.manage",
        "carry.read", "carry.write", "carry.batch.manage", "exec_config.manage",
        "content.create", "content.write", "content.delete", "content.publish",
        "content.unpublish",
        "execute", "execution.cancel", "execution.delete",
        "integration.create", "integration.manage", "integration.unbind",
        "integration.subscribe"}


def test_writer_in_active_normal_project():
    assert _true_keys(WRITER, NORMAL) == {
        "project.read", "member.read", "member.leave", "promotion.request",
        "credential.read", "carry.read", "content.create", "content.write",
        "content.delete", "execute", "integration.create", "integration.manage",
        "integration.unbind", "integration.subscribe"}


def test_readonly_member_in_active_normal_project():
    assert _true_keys(READER, NORMAL) == {
        "project.read", "member.read", "member.leave", "credential.read",
        "carry.read", "execute", "integration.subscribe"}


def test_non_members_get_nothing_in_a_normal_project():
    for who in (OUTSIDER, OPS_NONMEMBER, SUPER_NONMEMBER):
        assert _true_keys(who, NORMAL) == set(), who[0].id


def test_relation_facts_of_the_wrong_container_kind_grant_nothing():
    """成员行与属主列只在自己的容器类型里算数。表 C 给公共库登记
    ``member.manage = pa``(仅清理遗留行),说明别的容器上确实出现过成员
    行 —— 遗留行不得按成员角色给行为。"""
    legacy_public_admin = (Subject(id=12, platform_role="user"),
                           AuthzContext(project_roles={U: PM.ROLE_ADMIN},
                                        private_project_ids=frozenset(),
                                        public_project_id=U))
    assert _true_keys(legacy_public_admin, PUBLIC) == {"project.read", "carry.read"}
    legacy_private_member = (Subject(id=13, platform_role="user"),
                             AuthzContext(project_roles={P: PM.ROLE_MEMBER},
                                          private_project_ids=frozenset(),
                                          public_project_id=U))
    assert _true_keys(legacy_private_member, PRIVATE) == set()
    # 普通项目 / 公共库行上残留的 owner_id 不构成所有权
    assert _true_keys(OUTSIDER, _project(N, Project.KIND_NORMAL, owner=2)) == set()
    assert _true_keys(OUTSIDER, _project(U, Project.KIND_PUBLIC, owner=2)) == {
        "project.read", "carry.read"}
    # 上下文里「我拥有的私有空间」集合不参与 o 的判定(它看容器的属主列)
    claimed = (Subject(id=2, platform_role="user"),
               AuthzContext(project_roles={}, private_project_ids=frozenset({P}),
                            public_project_id=U))
    assert _true_keys(claimed, PRIVATE) == set()


def test_platform_admin_who_is_also_project_admin_can_delete_the_project():
    assert _true_keys(OPS_PAD, NORMAL) == _true_keys(PAD, NORMAL) | {"project.delete"}
    # 平台角色不替成员角色补位:只读成员 + 平台 admin 仍是只读成员
    assert _true_keys(OPS_READER, NORMAL) == _true_keys(READER, NORMAL)
    assert _true_keys(OPS_WRITER, NORMAL) == _true_keys(WRITER, NORMAL)


def test_private_space_owner():
    expected = {
        "project.read", "project.update", "project.settings", "project.archive",
        "project.delete", "project.transfer", "promotion.request",
        "carry.read", "carry.write", "carry.batch.manage", "exec_config.manage",
        "content.create", "content.write", "content.delete", "content.publish",
        "content.unpublish",
        "execute", "execution.cancel", "execution.delete",
        "integration.create", "integration.manage", "integration.unbind",
        "integration.subscribe",
        "integration.subscription.manage"}
    assert _true_keys(OWNER, PRIVATE) == expected
    # 外人(含平台 admin、超管)对私有空间没有任何行为
    for who in (OUTSIDER, OPS_NONMEMBER, SUPER_NONMEMBER):
        assert _true_keys(who, PRIVATE) == set(), who[0].id
    # 属主判定看容器的 owner_id,不看上下文里的空间集合
    same_id_empty_ctx = (Subject(id=1, platform_role="user"), EMPTY)
    assert _true_keys(same_id_empty_ctx, PRIVATE) == expected
    # 属主跟着容器走:别人的私有空间对它的主人是全量的,对 id=1 什么都不是
    other_space = _project(P + 2, Project.KIND_PRIVATE, owner=2)
    assert _true_keys(OUTSIDER, other_space) == expected
    assert _true_keys(OWNER, other_space) == set()


def test_public_library_is_readable_by_everyone_and_governed_by_ops():
    # 行级管辖的格在投影里恒假:公共库普通读者只剩读
    assert _true_keys(OUTSIDER, PUBLIC) == {"project.read", "carry.read"}
    assert _true_keys(OUTSIDER, _project(999, Project.KIND_PUBLIC)) == {
        "project.read", "carry.read"}          # pr 不依赖上下文里的公共项目 id
    assert _true_keys(OPS_NONMEMBER, PUBLIC) == {
        "project.read", "carry.read", "member.manage", "carry.write",
        "carry.batch.manage", "content.delete", "content.unpublish",
        "content.transfer", "public.govern"}
    # 超管的平台能力同样经表 A 读取
    assert _true_keys(SUPER_NONMEMBER, PUBLIC) == _true_keys(OPS_NONMEMBER, PUBLIC)


# ── 三态 ─────────────────────────────────────────────────────────────

def test_row_governed_cells_yield_row_not_deny():
    public = B.ProjectScope(PUBLIC)
    assert B.bound("content.delete", OUTSIDER[0], public, OUTSIDER[1]) is B.Bound.ROW
    assert B.bound("content.delete", OPS_NONMEMBER[0], public, OPS_NONMEMBER[1]) \
        is B.Bound.DIRECT
    assert B.bound("content.write", OUTSIDER[0], public, OUTSIDER[1]) is B.Bound.ROW
    assert B.bound("execute", OUTSIDER[0], public, OUTSIDER[1]) is B.Bound.DENY
    # 前置谓词不满足时不进行级判断:非成员直接拒
    normal = B.ProjectScope(NORMAL)
    assert B.bound("execution.cancel", OUTSIDER[0], normal, OUTSIDER[1]) is B.Bound.DENY
    assert B.bound("execution.cancel", WRITER[0], normal, WRITER[1]) is B.Bound.ROW
    assert B.bound("execution.cancel", PAD[0], normal, PAD[1]) is B.Bound.DIRECT
    # 裸 row:能到达这里的主体都进行级判断,由行事实定
    assert B.bound("token.holder.decline", READER[0], normal, READER[1]) is B.Bound.ROW


def test_row_term_reads_the_row_owner_fact():
    scope, ctx = B.ProjectScope(NORMAL), WRITER[1]
    assert B.hit("row", WRITER[0], scope, ctx, row_owner_id=4) is True
    assert B.hit("row", WRITER[0], scope, ctx, row_owner_id=5) is False
    assert B.hit("row", WRITER[0], scope, ctx) is False        # 没有行事实


# ── 生命周期 ─────────────────────────────────────────────────────────

@pytest.mark.parametrize(("life", "allowed"), [
    (B.Life.READ, {"active", "archived", "deleting", "delete_failed"}),
    (B.Life.EXPAND, {"active"}),
    (B.Life.SHRINK, {"active", "archived"}),
    (B.Life.ONLY_ACTIVE, {"active"}),
    (B.Life.ONLY_ARCHIVED, {"archived"}),
    (B.Life.ACTIVE_AND_ARCHIVED, {"active", "archived"}),
])
def test_lifecycle_profiles(life, allowed):
    keys = [k for k, b in B.TABLE_C.items() if b.life is life]
    assert keys, life
    for key in keys:
        for status in Project.STATUSES:
            assert B.frozen(key, status) == (status not in allowed), (key, status)


def test_every_profile_is_in_use_and_each_has_its_meaning():
    assert {b.life for b in B.TABLE_C.values()} == set(B.Life)
    assert B.TABLE_C["project.restore"].life is B.Life.ONLY_ARCHIVED
    assert B.TABLE_C["project.archive"].life is B.Life.ONLY_ACTIVE
    assert B.TABLE_C["project.delete"].life is B.Life.ACTIVE_AND_ARCHIVED
    assert {k for k, b in B.TABLE_C.items() if b.life is B.Life.SHRINK} == {
        "token.revoke", "token.holder.decline", "execution.cancel",
        "promotion.reject", "integration.unbind",
        "integration.subscription.manage"}


def test_shrink_keys_share_qualification_with_their_expand_siblings():
    """成对拆开的键格值相同、只有生命周期档不同:批准 / 驳回都是项目管理员;
    管理 / 只解绑集成模板资格相同。差一格就是顺手改了授权,先在这里红。"""
    approve, reject = B.TABLE_C["promotion.approve"], B.TABLE_C["promotion.reject"]
    assert approve.cells == reject.cells == {
        Project.KIND_PRIVATE: (), Project.KIND_PUBLIC: (),
        Project.KIND_NORMAL: (("pad",),)}
    assert (approve.life, reject.life) == (B.Life.EXPAND, B.Life.SHRINK)
    manage, unbind = B.TABLE_C["integration.manage"], B.TABLE_C["integration.unbind"]
    assert manage.cells == unbind.cells
    assert (manage.life, unbind.life) == (B.Life.EXPAND, B.Life.SHRINK)


def test_public_library_unsubscribe_is_row_governed():
    """公共库上退订是行级(遗留订阅的持有人退得掉):项目级闸无从判起,带了
    ``row_ok`` 才放行;项目级投影里恒假,与「公共模板没有订阅这回事」不冲突。"""
    public = B.ProjectScope(PUBLIC)
    key = "integration.subscription.manage"
    for who in (OUTSIDER, READER, OPS_NONMEMBER):
        assert B.bound(key, who[0], public, who[1]) is B.Bound.ROW
        assert key not in _true_keys(who, PUBLIC)
        assert B.row_allowed(key, who[0], public, who[1], row_ok=False) is False
        assert B.row_allowed(key, who[0], public, who[1], row_ok=True) is True


def test_archived_project_keeps_reads_restore_and_shrink_actions_only():
    archived = _project(N, Project.KIND_NORMAL, status=Project.STATUS_ARCHIVED)
    assert _true_keys(PAD, archived) == {
        "project.read", "member.read", "token.read", "credential.read",
        "carry.read", "project.restore", "token.revoke", "execution.cancel",
        "promotion.reject", "integration.unbind"}
    # 私有空间同理:扩张全冻,删除与收缩类可做
    assert _true_keys(OWNER, _project(P, Project.KIND_PRIVATE, owner=1,
                                      status=Project.STATUS_ARCHIVED)) == {
        "project.read", "carry.read", "project.restore", "project.delete",
        "execution.cancel", "integration.unbind",
        "integration.subscription.manage"}


@pytest.mark.parametrize("status", [Project.STATUS_DELETING, Project.STATUS_DELETE_FAILED])
def test_deleting_states_close_the_management_face(status):
    """deleting / delete_failed 由删除管线接管:除读档外一律冻结。"""
    closing = _project(N, Project.KIND_NORMAL, status=status)
    assert _true_keys(PAD, closing) == {
        "project.read", "member.read", "token.read", "credential.read", "carry.read"}
    assert _true_keys(OPS_PAD, closing) == _true_keys(PAD, closing)


# ── 主体映射与上下文装载 ───────────────────────────────────────────────

def _token(kind, tid, project_id):
    return SimpleNamespace(id=tid, kind=kind, project_id=project_id)


def test_subject_of_user_and_principal():
    assert subject_of(SimpleNamespace(id=1, role="admin")) == Subject(
        id=1, platform_role="admin")
    assert subject_of(SimpleNamespace(id=2, role="user", is_system=True)) == Subject(
        id=2, platform_role="user", account_type="system")
    user = SimpleNamespace(id=3, role="user", is_system=False)
    jwt = SimpleNamespace(user=user, identity_mode="personal", token=None)
    assert subject_of(jwt) == Subject(id=3, platform_role="user")
    personal = SimpleNamespace(user=user, identity_mode="personal",
                               token=_token("personal", 7, None))
    assert subject_of(personal) == Subject(id=3, platform_role="user",
                                           kind="token_personal", token_id=7)
    project = SimpleNamespace(user=user, identity_mode="project",
                              token=_token("project", 8, 99))
    assert subject_of(project) == Subject(id=3, platform_role="user",
                                          kind="token_project", token_id=8,
                                          scope_project_id=99)


def test_subject_rejects_unknown_values():
    with pytest.raises(ValueError, match="platform role"):
        subject_of(SimpleNamespace(id=1, role="root"))
    with pytest.raises(ValueError, match="token kind"):
        subject_of(SimpleNamespace(user=SimpleNamespace(id=1, role="user"),
                                   identity_mode="platform",
                                   token=_token("platform", 1, None)))
    with pytest.raises(ValueError, match="subject kind"):
        Subject(id=1, platform_role="user", kind="robot")
    with pytest.raises(ValueError, match="account type"):
        Subject(id=1, platform_role="user", account_type="robot")


def test_token_identity_does_not_enter_table_c():
    """§3.2:令牌身份是行事实,不进表 C。同一用户以 JWT、个人令牌、项目令牌
    三种身份求值,项目级投影逐键相同;项目令牌的区锁由端点的令牌策略管
    (令牌端点快照),不在项目级求值里收窄。"""
    human, ctx = PAD
    expected = project_behaviors(human, NORMAL, ctx)
    for kind, token_id, scope in (
            (subjects.USER, None, None),
            (subjects.TOKEN_PERSONAL, 1, None),
            (subjects.TOKEN_PERSONAL, 2, None),          # 同一用户的两枚令牌
            (subjects.TOKEN_PROJECT, 3, N),
            (subjects.TOKEN_PROJECT, 4, P)):             # 区锁不参与项目级求值
        same_user = Subject(id=human.id, platform_role="user", kind=kind,
                            token_id=token_id, scope_project_id=scope)
        assert project_behaviors(same_user, NORMAL, ctx) == expected, (kind, token_id)


async def test_context_loads_the_three_relation_facts(client):
    from app.core import db as db_module

    from tests.helpers import mk_normal_project, mk_user_with_space

    uid = await mk_user_with_space("tc_ctx")
    pid = await mk_normal_project("tc-n", {"tc_ctx": PM.ROLE_MEMBER})
    async with db_module.SessionLocal() as db:
        ctx = await AuthzContext.load(db, Subject(id=uid, platform_role="user"))
    assert ctx.project_roles == {pid: PM.ROLE_MEMBER}
    assert len(ctx.private_project_ids) == 1                 # 注册即有的默认私有空间
    assert all(isinstance(i, int) for i in ctx.private_project_ids)
    assert isinstance(ctx.public_project_id, int)            # conftest 种下的公共库
