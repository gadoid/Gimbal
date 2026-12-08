"""行级能力位(DP-08 一期,services/row_caps)—— 类型开关表逐格矩阵 + 跨表守卫。

能力位 = 上界非拒绝(表 C)∧ 行级授权条件(表 B 谓词、行事实)∧ 类型开关
(policies.ROW_FEATURES)∧ 生命周期(表 C 的档)。求值读 ``app.authz.row_rules``
的登记(授权体系切片 2b 起);本文件用纯函数 ``row_caps.evaluate`` 逐格钉住
期望矩阵(主体列:私有属主 / 协作 admin·member·user / 公共读者·维护者·
Admin+ / 归档)—— 换引擎前后这张表一字未改,它就是「行为等价」的判据。
端点层「每个 True 格真打一次」在 tests/test_row_capabilities_consistency.py。

期望表(EXPECTED_*)被两个文件共用:那里用它对照列表 / 详情的实际下发,
这里对照纯函数求值。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.authz import AuthzContext
from app.authz import behaviors as B
from app.authz.row_rules import ROW_RULES
from app.models.project import Project
from app.policies import (
    CAPABILITY_MATRIX,
    ROW_FEATURES,
    ROW_TYPE_SWITCH,
    row_feature_enabled,
)
from app.services import row_caps

SCENARIO_FEATURES = tuple(ROW_FEATURES["scenario"])
SUITE_FEATURES = tuple(ROW_FEATURES["suite"])


def sc(**on) -> dict[str, bool]:
    """场景期望位:未列出的功能恒 False。"""
    out = dict.fromkeys(SCENARIO_FEATURES, False)
    out.update(on)
    return out


def su(**on) -> dict[str, bool]:
    out = dict.fromkeys(SUITE_FEATURES, False)
    out.update(on)
    return out


# ── 期望矩阵(与 claude/project-scenario-suite-regression §5.1 同表)────
EXPECTED = {
    "scenario": {
        # 私有空间属主(unpublish 仅在已有公共副本后为 True)
        "private_owner": sc(edit=1, schemes=1, run=1, export=1,
                            exportByScheme=1, copy=1, share=1, promote=1,
                            publish=1, delete=1),
        "private_owner_published": sc(edit=1, schemes=1, run=1, export=1,
                                     exportByScheme=1, copy=1, share=1,
                                     promote=1, publish=1, unpublish=1,
                                     delete=1),
        # 协作项目管理员 / 开发者,看他人行:写 / 跑 / 复制 / 删;发布仅项目
        # 管理员;分享不开放(内容随项目授权,自己的行也不开);晋升不开放。
        # 复制只有源侧一个位:复制到本项目还是别的项目,由目标项目的创建门判
        "normal_padmin": sc(edit=1, schemes=1, run=1, export=1,
                            exportByScheme=1, copy=1, publish=1, delete=1),
        "normal_member": sc(edit=1, schemes=1, run=1, export=1,
                            exportByScheme=1, copy=1, delete=1),
        # 只读成员:看 / 跑 / 复制(edit 与 run 是独立位)
        "normal_user": sc(schemes=1, run=1, export=1, exportByScheme=1,
                          copy=1),
        # 公共项目:只读 + 复制到我的;维护者 / Admin+ 另有下架 / 转移
        "public_reader": sc(export=1, copy=1),
        "public_maintainer": sc(export=1, copy=1, unpublish=1, transfer=1),
        "public_admin": sc(export=1, copy=1, unpublish=1, transfer=1),
        # 无原件的存量公共行:下架无对象可删(资源态并入位)
        "public_maintainer_no_original": sc(export=1, copy=1, transfer=1),
        # 归档(协作项目):写 / 执行 / 发布 / 删除冻结;查看 / 导出 / 复制保留
        "archived_writer": sc(schemes=1, export=1, exportByScheme=1, copy=1),
    },
    "suite": {
        "private_owner": su(edit=1, run=1, copy=1, share=1, promote=1,
                            publish=1, delete=1),
        "private_owner_published": su(edit=1, run=1, copy=1, share=1,
                                     promote=1, publish=1, unpublish=1,
                                     delete=1),
        "normal_padmin": su(edit=1, run=1, copy=1, publish=1, delete=1),
        "normal_member": su(edit=1, run=1, copy=1, delete=1),
        "normal_user": su(run=1, copy=1),
        "public_reader": su(copy=1),
        "public_maintainer": su(copy=1, unpublish=1, transfer=1),
        "public_admin": su(copy=1, unpublish=1, transfer=1),
        "public_maintainer_no_original": su(copy=1, transfer=1),
        "archived_writer": su(copy=1),
    },
}

PRIV, NORMAL, PUBLIC = 11, 22, 33


class _U:
    def __init__(self, id: int, role: str = "user") -> None:
        self.id, self.role = id, role


class _Row:
    def __init__(self, project_id: int, owner_id: int, *,
                 forked_from_id=None, scenario_id: str = "sc-x",
                 id: int = 1) -> None:
        self.project_id, self.owner_id = project_id, owner_id
        self.forked_from_id = forked_from_id
        self.scenario_id, self.id = scenario_id, id


OWNER, OTHER = 1, 2
OWNER_U, OTHER_U = _U(OWNER), _U(OTHER)
ADMIN_U, SUPER_U = _U(3, "admin"), _U(4, "super_admin")
PLAIN_U = _U(5)


def _ctx(*, public=PUBLIC, roles=None, priv=frozenset()):
    return {"public_project_id": public, "project_roles": roles or {},
            "private_project_ids": frozenset(priv)}


def _ev(obj_type, user, row, *, kind, active=True, has_copy=False, **ctx):
    """按注入的上下文求值:``kind=None`` = 项目行缺失的悬空对象。私有空间的
    属主由「主体的私有空间集合」反推(集合里有这个项目 = 主体是它的属主)。"""
    private = frozenset(ctx.get("priv", ()))
    project = None
    if kind is not None:
        project = SimpleNamespace(
            id=row.project_id, kind=kind,
            owner_id=user.id if row.project_id in private else None,
            status=Project.STATUS_ACTIVE if active else Project.STATUS_ARCHIVED)
    return row_caps.evaluate(
        user, obj_type, row, project=project, ctx=AuthzContext(**_ctx(**ctx)),
        loaded={"has_public_copy": has_copy})


def test_dangling_project_denies_all_at_the_engine():
    """项目行缺失:全 False(默认拒绝),不 KeyError。"""
    row = _Row(999, OWNER)
    for obj_type in ("scenario", "suite"):
        out = row_caps.evaluate(
            OWNER_U, obj_type, row, project=None, ctx=AuthzContext.empty())
        assert out == dict.fromkeys(ROW_FEATURES[obj_type], False)


# ── 注册表自洽 ──────────────────────────────────────────────────────

def test_cross_table_guard_row_features_bounded_by_capability_matrix():
    """ROW_FEATURES 是 §7 L3 的行上投影,不是第二套开关:每个开格都必须
    以 CAPABILITY_MATRIX 为上界 —— run 以该类 execution 为界,其余以该类
    scenario / suite 为界。"""
    for obj_type, features in ROW_FEATURES.items():
        assert CAPABILITY_MATRIX[obj_type]["private"] is True
        for feature, switches in features.items():
            bound = "execution" if feature == "run" else obj_type
            for kind, on in switches.items():
                if on:
                    assert CAPABILITY_MATRIX[bound][kind] is True, (
                        obj_type, feature, kind, bound)


def test_cross_table_guard_module_switch_is_the_capability_matrix():
    """整类随模块开关走的行类型:开关就是 §7 矩阵那一格本身(不适用按关闭
    算),没有任何逐位的第二套开关。"""
    for obj_type, capability in ROW_TYPE_SWITCH.items():
        for kind in ("private", "public", "normal"):
            assert row_feature_enabled(obj_type, "<any bit>", kind) is (
                CAPABILITY_MATRIX[capability][kind] is True), (obj_type, kind)


def test_feature_keys_are_stable():
    assert SCENARIO_FEATURES == (
        "edit", "schemes", "run", "export", "exportByScheme", "copy",
        "share", "promote", "publish", "unpublish", "transfer", "delete")
    assert SUITE_FEATURES == (
        "edit", "run", "copy", "share", "promote", "publish", "unpublish",
        "transfer", "delete")


@pytest.mark.parametrize("obj_type,feature,kind", [
    ("widget", "edit", "private"),
    ("scenario", "teleport", "private"),
    ("scenario", "edit", "galaxy"),
])
def test_row_feature_enabled_unknown_raises(obj_type, feature, kind):
    with pytest.raises(KeyError):
        row_feature_enabled(obj_type, feature, kind)


@pytest.mark.parametrize("obj_type", ["scenario", "suite"])
def test_evaluate_returns_exactly_registered_features(obj_type):
    row = _Row(PRIV, OWNER)
    out = _ev(obj_type, OWNER_U, row, kind="private", priv=[PRIV])
    assert set(out) == set(ROW_FEATURES[obj_type])


def test_evaluate_dangling_project_denies_all():
    """项目行缺失的悬空对象:全 False(默认拒绝),不 KeyError。"""
    out = _ev("scenario", OWNER_U, _Row(999, OWNER), kind=None)
    assert out == dict.fromkeys(SCENARIO_FEATURES, False)
    assert _ev("scenario", ADMIN_U, _Row(999, OWNER), kind=None) == sc()


# ── 场景矩阵 ────────────────────────────────────────────────────────

def test_scenario_private_owner():
    row = _Row(PRIV, OWNER, scenario_id="sc-p")
    E = EXPECTED["scenario"]
    assert _ev("scenario", OWNER_U, row, kind="private",
               priv=[PRIV]) == E["private_owner"]
    # 额外私有空间同样是 owner 谓词(全部私有空间,非仅默认)
    extra = _Row(12, OWNER)
    assert _ev("scenario", OWNER_U, extra, kind="private",
               priv=[PRIV, 12]) == E["private_owner"]
    # 已有公共副本 → 下架开(对原件的写动作);位与 has_public_copy 分列
    assert _ev("scenario", OWNER_U, row, kind="private", priv=[PRIV],
               has_copy=True) == E["private_owner_published"]


def test_scenario_private_owner_cannot_be_seen_by_others():
    """他人对私有空间内容不可见(不进列表),纯函数层等价于全 False。"""
    row = _Row(PRIV, OWNER)
    for u in (OTHER_U, ADMIN_U, SUPER_U):
        assert _ev("scenario", u, row, kind="private") == sc()


def test_scenario_normal_roles_on_another_users_row():
    row = _Row(NORMAL, OWNER)
    E = EXPECTED["scenario"]
    base = {"roles": {NORMAL: "admin"}}
    assert _ev("scenario", OTHER_U, row, kind="normal",
               **base) == E["normal_padmin"]
    assert _ev("scenario", OTHER_U, row, kind="normal",
               roles={NORMAL: "member"}) == E["normal_member"]
    assert _ev("scenario", OTHER_U, row, kind="normal",
               roles={NORMAL: "user"}) == E["normal_user"]
    # 非成员:全 False(不可见)
    assert _ev("scenario", OTHER_U, row, kind="normal") == sc()
    # 平台 Admin+ 不旁路项目成员资格
    assert _ev("scenario", SUPER_U, row, kind="normal") == sc()


def test_scenario_share_only_in_private_space():
    """分享只在私有空间成立(类型开关 share 的 normal / public 列关闭):
    协作项目里自己的行也不开 —— 内容随项目授权,要给谁用就把 TA 加进项目。
    私有空间里仍须是行属主本人。"""
    mine = _Row(NORMAL, OTHER, scenario_id="sc-mine")
    theirs = _Row(NORMAL, OWNER, scenario_id="sc-theirs")
    roles = {"roles": {NORMAL: "member"}}
    for row in (mine, theirs):
        assert not _ev("scenario", OTHER_U, row, kind="normal", **roles)["share"]
    assert not _ev("scenario", OTHER_U, mine, kind="normal",
                   roles={NORMAL: "admin"})["share"]
    # 私有空间:属主本人(行 owner_id = 主体)可分享;同空间的他人行不可见
    own = _Row(PRIV, OTHER, scenario_id="sc-own")
    assert _ev("scenario", OTHER_U, own, kind="private", priv=[PRIV])["share"]
    assert not _ev("scenario", OWNER_U, own, kind="private", priv=[PRIV])["share"]


def test_scenario_public_cells():
    E = EXPECTED["scenario"]
    copy_row = _Row(PUBLIC, OWNER, forked_from_id="sc-orig",
                    scenario_id="sc-orig-public")
    assert _ev("scenario", PLAIN_U, copy_row, kind="public") == E["public_reader"]
    m = _ev("scenario", OWNER_U, copy_row, kind="public")
    assert m == E["public_maintainer"]
    a = _ev("scenario", SUPER_U, copy_row, kind="public")
    assert a == E["public_admin"]
    # 维护者与 Admin+ 分离:两者都有下架 / 转移,但普通读者没有
    assert m["unpublish"] and a["unpublish"]
    assert not _ev("scenario", PLAIN_U, copy_row, kind="public")["unpublish"]
    # 平台 admin(非 super)同样是 public_admin(ops.write)
    assert _ev("scenario", ADMIN_U, copy_row, kind="public") == E["public_admin"]
    # 无原件的存量公共行:下架无对象可删
    legacy = _Row(PUBLIC, OWNER, scenario_id="sc-legacy")
    assert _ev("scenario", OWNER_U, legacy,
               kind="public") == E["public_maintainer_no_original"]
    # 公共库只读:就地写 / 删不在位上(类型开关)。写端点同样拒绝(表 B write
    # 不含维护者);删除端点对维护者仍放行(与下架同效),见一致性守卫
    assert not a["edit"] and not a["delete"]
    assert not m["edit"]


def test_scenario_archived_writer_frozen():
    row = _Row(NORMAL, OTHER, scenario_id="sc-arch")
    out = _ev("scenario", OTHER_U, row, kind="normal", active=False,
              roles={NORMAL: "member"})
    assert out == EXPECTED["scenario"]["archived_writer"]
    # 归档前本来有权的格:冻结后为 False,恢复 active 后回来
    live = _ev("scenario", OTHER_U, row, kind="normal",
               roles={NORMAL: "member"})
    for feature in ("edit", "run", "publish", "promote", "delete", "unpublish"):
        if live[feature]:
            assert not out[feature], feature
    assert live["edit"] and live["delete"] and not out["edit"] and not out["delete"]
    # 归档私有空间:同样冻结
    prow = _Row(PRIV, OWNER)
    pout = _ev("scenario", OWNER_U, prow, kind="private", active=False,
               priv=[PRIV])
    assert not pout["edit"] and not pout["run"] and not pout["delete"]
    assert pout["export"] and pout["copy"] and pout["share"]


# ── 套件矩阵 ────────────────────────────────────────────────────────

def test_suite_matrix_cells():
    E = EXPECTED["suite"]
    priv = _Row(PRIV, OWNER, id=1)
    assert _ev("suite", OWNER_U, priv, kind="private", priv=[PRIV]) == E["private_owner"]
    assert _ev("suite", OWNER_U, priv, kind="private", priv=[PRIV],
               has_copy=True) == E["private_owner_published"]
    norm = _Row(NORMAL, OWNER, id=2)
    assert _ev("suite", OTHER_U, norm, kind="normal",
               roles={NORMAL: "admin"}) == E["normal_padmin"]
    assert _ev("suite", OTHER_U, norm, kind="normal",
               roles={NORMAL: "member"}) == E["normal_member"]
    assert _ev("suite", OTHER_U, norm, kind="normal",
               roles={NORMAL: "user"}) == E["normal_user"]
    pub = _Row(PUBLIC, OWNER, forked_from_id=7, id=8)
    assert _ev("suite", PLAIN_U, pub, kind="public") == E["public_reader"]
    assert _ev("suite", OWNER_U, pub, kind="public") == E["public_maintainer"]
    assert _ev("suite", SUPER_U, pub, kind="public") == E["public_admin"]
    legacy = _Row(PUBLIC, OWNER, id=9)
    assert _ev("suite", OWNER_U, legacy,
               kind="public") == E["public_maintainer_no_original"]
    assert _ev("suite", OTHER_U, norm, kind="normal", active=False,
               roles={NORMAL: "member"}) == E["archived_writer"]
    # 他人私有套件 / 非成员 / 平台 Admin+ 不旁路
    assert _ev("suite", SUPER_U, priv, kind="private") == su()
    assert _ev("suite", SUPER_U, norm, kind="normal") == su()


def test_suite_share_only_in_private_space():
    """与场景同形:协作项目里自己的套件也不开(类型开关),私有空间属主本人可分享。"""
    mine = _Row(NORMAL, OTHER, id=3)
    theirs = _Row(NORMAL, OWNER, id=2)
    roles = {"roles": {NORMAL: "member"}}
    for row in (mine, theirs):
        assert not _ev("suite", OTHER_U, row, kind="normal", **roles)["share"]
    own = _Row(PRIV, OTHER, id=4)
    assert _ev("suite", OTHER_U, own, kind="private", priv=[PRIV])["share"]
    assert not _ev("suite", OWNER_U, own, kind="private", priv=[PRIV])["share"]


@pytest.mark.parametrize("obj_type, read_bits", [
    ("scenario", {"copy", "share", "schemes", "export", "exportByScheme"}),
    ("suite", {"copy", "share"}),
])
def test_archive_freezes_exactly_the_expanding_bits(obj_type, read_bits):
    """归档冻结读表 C 该位的生命周期档(第 1 期出口裁定 12 / 附 F.4:不再有
    手写的冻结集):归档后由真变假的位,恰是上界那个键在表 C 里非读档的位;
    读档的位归档不变。"""
    cells = [
        (_Row(NORMAL, OTHER, id=2), OTHER_U, "normal", {"roles": {NORMAL: "member"}}, False),
        (_Row(NORMAL, OTHER, id=2), OTHER_U, "normal", {"roles": {NORMAL: "admin"}}, False),
        (_Row(NORMAL, OTHER, id=2), OTHER_U, "normal", {"roles": {NORMAL: "admin"}}, True),
        (_Row(PRIV, OWNER, id=1), OWNER_U, "private", {"priv": [PRIV]}, False),
        (_Row(PRIV, OWNER, id=1), OWNER_U, "private", {"priv": [PRIV]}, True),
    ]
    checked = set()
    for row, user, kind, ctx, has_copy in cells:
        live = _ev(obj_type, user, row, kind=kind, has_copy=has_copy, **ctx)
        archived = _ev(obj_type, user, row, kind=kind, active=False,
                       has_copy=has_copy, **ctx)
        assert set(archived) == set(live)
        for feature, was in live.items():
            key = ROW_RULES[obj_type][feature].bound
            assert archived[feature] == (
                was and not B.frozen(key, Project.STATUS_ARCHIVED)), (
                obj_type, kind, user.id, has_copy, feature)
            if was:
                checked.add((feature, B.TABLE_C[key].life))
    # 矩阵两边都碰到了:扩张档的位(含原件侧的下架)与读档的位都有「归档前
    # 为真」的格
    assert {life for _, life in checked} == {B.Life.READ, B.Life.EXPAND}
    assert {f for f, life in checked if life is B.Life.EXPAND} >= {
        "edit", "run", "promote", "delete", "unpublish"}
    assert {f for f, life in checked if life is B.Life.READ} == read_bits
