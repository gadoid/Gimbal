"""授权体系第 3 期:授权看板只读(方案 §八;行为稿 §8)。

三个只读端点,各自有两类用例:

* **不越过数据面**(行为稿 §8.4):私有空间只给计数,不给名称;令牌只给名称、
  状态与提示码;项目画像仅普通项目,不含任何内容数据;
* **不是策略来源**:角色能力参照的每一块都等于既有单源 —— 表 A 与表 C 对着人工
  审定快照逐格比,主体矩阵对着在线求值(真实的人、真实的项目)逐格等价,能力
  开关对着登记表。

另有:查看他人的授权画像写审计(超管对超管也留痕);授权变更流水的筛选与
导出(审计读面)。
"""
from __future__ import annotations

import csv
import inspect
import io
import json
from datetime import UTC, datetime

import pytest
from app.authz import AuthzContext, profile_trail, project_behaviors, reference, subject_of
from app.authz import behaviors as B
from app.authz.row_rules import ROW_RULES
from app.core import db as db_module
from app.models.access_token import AccessToken
from app.models.environment import Environment
from app.models.permission import AuditLog
from app.models.project import Project, ProjectMember
from app.models.project_join_request import ProjectJoinRequest
from app.models.project_promotion import ProjectPromotion
from app.models.user import User
from app.policies import (
    CAPABILITY_MATRIX,
    ROW_FEATURES,
    ROW_TYPE_SWITCH,
    capabilities_of_kind,
    row_feature_enabled,
)
from app.routers._ownership import capabilities_of
from app.routers.authz_board import authz_reference
from app.services import audit as audit_svc
from app.services import project_space
from app.services.access_token import PROJECT_KIND, token_hint_of
from sqlalchemy import insert, select

from tests.helpers import default_space_id, make_draft, mk_normal_project, role_headers

# 快照对拍的读法与既有的表 C 用例同一份
from tests.test_authz_table_c import _YAML, _yaml_cell, _yaml_life, _yaml_none

_A, _M, _U = ProjectMember.ROLE_ADMIN, ProjectMember.ROLE_MEMBER, ProjectMember.ROLE_USER
BOARD = "/api/admin/authz"
LOGS = "/api/admin/audit-logs"
KINDS = ("private", "public", "normal")


# ── 读数 ─────────────────────────────────────────────────────────────

async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == username))).scalar_one()


async def _root(client) -> dict:
    return await role_headers(client, "b3_root", role="super_admin")


async def _reference(client) -> dict:
    r = await client.get(f"{BOARD}/reference", headers=await _root(client))
    assert r.status_code == 200, r.text
    return r.json()


def _code(r) -> tuple[int, str | None]:
    try:
        body = r.json()
    except ValueError:
        return r.status_code, None
    detail = body.get("detail") if isinstance(body, dict) else None
    return r.status_code, detail.get("code") if isinstance(detail, dict) else None


async def _page(client, h: dict, **params) -> dict:
    r = await client.get(LOGS, headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def _profile(client, viewer: dict, user_id: int):
    return await client.get(f"{BOARD}/users/{user_id}", headers=viewer)


async def _personal_token(client, h: dict, name: str) -> dict:
    r = await client.post("/api/access-tokens", headers=h, json={
        "kind": "personal", "name": name, "ttlDays": 30,
        "scope": {"aliases": [], "authIds": []}})
    assert r.status_code == 201, r.text
    return r.json()


async def _project_token(client, h: dict, pid: int, name: str) -> dict:
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h, json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def _mk_env(name: str) -> int:
    async with db_module.SessionLocal() as s:
        env = Environment(name=name, description="")
        s.add(env)
        await s.commit()
        return env.id


async def _add_member(client, h: dict, pid: int, uid: int, role: str = _M) -> None:
    r = await client.post(f"/api/projects/{pid}/members", headers=h,
                          json={"userId": uid, "role": role})
    assert r.status_code == 201, r.text


# ── ① 角色能力参照 ────────────────────────────────────────────────────

async def test_the_reference_is_the_reviewed_snapshot(client):
    """表 A 与表 C 的每一格 = 人工审定快照;冻结的状态 = 生命周期函数算出来的。"""
    ref = await _reference(client)
    platform = ref["platform"]
    assert platform["capabilities"] == [
        {"name": cap, "roles": list(roles)} for cap, roles in _YAML["roles_with"].items()]
    for role in platform["roles"]:
        assert role["capabilities"] == capabilities_of(role["role"])

    table = ref["behaviors"]["table"]
    assert [row["key"] for row in table] == list(_YAML["table_c"])
    for row in table:
        key = row["key"]
        snapshot = _YAML["table_c"][key]
        for kind in KINDS:
            shown = [list(alt) for alt in row["cells"][kind]["alternatives"]]
            assert shown == [list(alt) for alt in _yaml_cell(snapshot[kind])], (key, kind)
        assert row["life"] == _yaml_life(key).value, key
        assert row["noProject"] == _yaml_none(key), key
        assert row["frozenIn"] == [status for status in Project.STATUSES
                                   if B.frozen(key, status)], key
    # 合取项的说明跟着表走:每个谓词缩写都有说明
    assert set(ref["vocabulary"]) == set(B.PREDICATES) | {B.ROW}


def test_the_reference_endpoint_cannot_reach_any_data():
    """角色能力参照是纯求值:端点不依赖数据库会话,回包里不可能有任何人的
    任何数据(私有空间的名称与内容更是无从出现)。"""
    params = inspect.signature(authz_reference).parameters
    assert list(params) == ["user"]


async def test_the_matrix_says_what_the_live_verdict_says(client):
    """主体矩阵 + 冻结列 = 把真实的人放进真实的项目里、由在线求值给出的结论。

    矩阵回答的是「不计生命周期,谁能做」;在线求值按项目当前状态冻结。所以
    对拍要把项目逐个状态翻一遍:在每个状态下,「格说能做 ∧ 这个状态不冻结」
    当且仅当项目级投影为真。三个容器、六种主体形态、全部行为键、四个状态,
    两个方向。平台角色与那一列声明的相同。"""
    ref = await _reference(client)
    await role_headers(client, "b3_mx_pad")
    await role_headers(client, "b3_mx_dev")
    await role_headers(client, "b3_mx_ro")
    await role_headers(client, "b3_mx_ops", role="admin")
    pid = await mk_normal_project("b3-mx", {"b3_mx_pad": _A, "b3_mx_dev": _M,
                                            "b3_mx_ro": _U})
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, await _uid("b3_mx_dev"))
        public = (await s.execute(select(Project.id).where(
            Project.kind == Project.KIND_PUBLIC))).scalar_one()

    who = {
        ("normal", "role:admin"): ("b3_mx_pad", pid),
        ("normal", "role:member"): ("b3_mx_dev", pid),
        ("normal", "role:user"): ("b3_mx_ro", pid),
        ("private", "owner"): ("b3_mx_dev", space),        # dev 的默认私有空间
        ("public", "reader"): ("b3_mx_ro", public),
        ("public", "ops"): ("b3_mx_ops", public),
    }
    shown = ref["behaviors"]["matrices"]
    frozen_in = {row["key"]: row["frozenIn"] for row in ref["behaviors"]["table"]}
    reachable: set[tuple[str, str, str]] = set()
    for (kind, column), (username, project_id) in who.items():
        async with db_module.SessionLocal() as s:
            subject = subject_of(await s.get(User, await _uid(username)))
            project = await s.get(Project, project_id)
            assert project.kind == kind
            for status in Project.STATUSES:
                project.status = status            # 只在内存里翻,不落库
                live = project_behaviors(
                    subject, project, await AuthzContext.load(s, subject))
                reachable |= {(kind, column, key) for key, on in live.items() if on}
                cells = shown[kind]["cells"]
                wrong = {key: live[key] for key in live if live[key] != (
                    cells[key][column] == "yes" and status not in frozen_in[key])}
                assert not wrong, ((kind, column, status), wrong)
    # 矩阵 + 冻结列合起来没有多说的话:格说「能做」的,总有一个状态够得着
    yes_cells = {(kind, col["id"], key)
                 for kind, matrix in shown.items()
                 for col in matrix["columns"]
                 for key, cells in matrix["cells"].items()
                 if cells[col["id"]] == "yes"}
    assert yes_cells <= reachable
    # 「另需平台能力」只落在表 C 登记了平台角色条件的格上(表 A 的能力名,或
    # 公共库的 pa),且只落在「差的就是平台能力」的那一列:普通项目的管理员列、
    # 公共库的读者列
    platform_cells = {(kind, key, column["id"])
                      for kind, matrix in shown.items()
                      for key, cells in matrix["cells"].items()
                      for column in matrix["columns"]
                      if cells[column["id"]] == "platform"}

    def needs_platform(kind: str, key: str) -> bool:
        return any(t == "pa" or t in B.CAPABILITIES
                   for alt in B.TABLE_C[key].cells[kind] for t in alt)

    assert all(needs_platform(kind, key) for kind, key, _ in platform_cells)
    assert ("normal", "project.delete", "role:admin") in platform_cells
    assert {col for kind, _, col in platform_cells if kind == "normal"} == {"role:admin"}
    # 公共库两列只差平台角色:技术运营能直接做的,读者列不会是「不能」——
    # 要么自己也能做、要么看行(自己上传的内容)、要么标「另需平台能力」;
    # 标了「另需平台能力」的,技术运营必能直接做
    for key in B.TABLE_C:
        reader = shown["public"]["cells"][key]["reader"]
        ops = shown["public"]["cells"][key]["ops"]
        assert not (ops == "yes" and reader == "no"), key
        assert reader != "platform" or ops == "yes", key


async def test_the_switches_are_the_registries(client):
    """三类项目的能力开关 = 能力矩阵;行级功能开关逐位 = 开关函数的求值。"""
    switches = (await _reference(client))["switches"]
    assert switches["kinds"] == list(KINDS)
    assert switches["capabilities"] == [
        {"name": cap, "kinds": {kind: row[kind] for kind in KINDS}}
        for cap, row in CAPABILITY_MATRIX.items()]
    assert switches["rowFeatures"] == [
        {"objectType": obj, "feature": feature,
         "kinds": {kind: on[kind] for kind in KINDS}}
        for obj, features in ROW_FEATURES.items() for feature, on in features.items()]
    assert switches["rowTypes"] == [
        {"objectType": obj, "capability": cap}
        for obj, cap in ROW_TYPE_SWITCH.items()]
    # 逐位开关与开关函数一致;整类随模块开关的类型,键集就是行能力位的登记
    for row in switches["rowFeatures"]:
        for kind in KINDS:
            assert row["kinds"][kind] == row_feature_enabled(
                row["objectType"], row["feature"], kind), (row, kind)
    for obj, feature in ((o, f) for o, feats in ROW_RULES.items() for f in feats):
        assert obj in ROW_FEATURES or obj in ROW_TYPE_SWITCH, (obj, feature)
    # 项目画像带的逐位开关 = 开关函数在那一类容器上的求值(三类都对一遍)
    for kind in KINDS:
        assert reference.row_features_of(kind) == [
            {"objectType": obj, "feature": feature,
             "enabled": row_feature_enabled(obj, feature, kind)}
            for obj, features in ROW_RULES.items() for feature in features]


async def test_the_row_capabilities_match_registry_and_six_column_matrix(client):
    """行能力参照:全对象类型与 ROW_RULES 逐位对齐;场景 / 场景集对着
    tests/test_row_caps.EXPECTED 的六列矩阵逐格对拍。"""
    from app.authz.row_rules import JWT_ONLY, TOKEN_NARROWING

    from tests.test_row_caps import EXPECTED

    rc = (await _reference(client))["rowCapabilities"]
    col_ids = [c["id"] for c in rc["columns"]]
    assert col_ids == [
        "private:owner", "normal:admin", "normal:member", "normal:user",
        "public:reader", "public:maintainer", "public:ops"]
    assert [o["objectType"] for o in rc["objects"]] == list(ROW_RULES)

    by_obj = {o["objectType"]: o for o in rc["objects"]}
    fact_labels = rc["factLabels"]
    for obj_type, bits in ROW_RULES.items():
        obj = by_obj[obj_type]
        assert obj["tokenNarrowing"] == TOKEN_NARROWING.get(obj_type)
        if obj["tokenNarrowing"] is not None:
            assert obj["tokenNarrowing"] in fact_labels
        assert [b["feature"] for b in obj["bits"]] == list(bits)
        for bit in obj["bits"]:
            rule = bits[bit["feature"]]
            assert bit["bound"] == rule.bound
            assert bit["life"] == (B.TABLE_C[rule.bound].life.value
                                   if rule.bound else None)
            assert bit["jwtOnly"] == (bit["feature"] in JWT_ONLY.get(obj_type, frozenset()))
            assert set(bit["cells"]) == set(col_ids)
            assert set(bit["cells"].values()) <= {"yes", "cond", "no"}
            if "cond" in bit["cells"].values():
                assert bit["conditions"], (obj_type, bit["feature"])
                assert set(bit["conditions"]) <= set(fact_labels)
            else:
                assert bit["conditions"] == []

    # 场景 / 场景集逐格对拍六列矩阵(tests/test_row_caps.EXPECTED)
    for obj_type in ("scenario", "suite"):
        exp = EXPECTED[obj_type]
        bits_map = {b["feature"]: b for b in by_obj[obj_type]["bits"]}
        for feat, bit in bits_map.items():
            cells = bit["cells"]
            # 私有空间:未发布(False)与已发布(True)的组合决定 yes / cond / no
            p0, p1 = exp["private_owner"][feat], exp["private_owner_published"][feat]
            assert cells["private:owner"] == ("yes" if p0 else ("cond" if p1 else "no")), (obj_type, feat)
            # 普通项目:开发者与只读无条件行状态;项目管理员仅 unpublish 看 has_public_copy
            assert cells["normal:member"] == ("yes" if exp["normal_member"][feat] else "no"), (obj_type, feat)
            assert cells["normal:user"] == ("yes" if exp["normal_user"][feat] else "no"), (obj_type, feat)
            if feat == "unpublish":
                assert cells["normal:admin"] == "cond"
            else:
                assert cells["normal:admin"] == ("yes" if exp["normal_padmin"][feat] else "no"), (obj_type, feat)
            # 公共库:普通读者;维护者按有/无原件分 yes / cond / no;技术运营同维护者
            assert cells["public:reader"] == ("yes" if exp["public_reader"][feat] else "no"), (obj_type, feat)
            m0 = exp["public_maintainer_no_original"][feat]
            m1 = exp["public_maintainer"][feat]
            assert cells["public:maintainer"] == ("yes" if m0 else ("cond" if m1 else "no")), (obj_type, feat)
            assert cells["public:ops"] == ("yes" if m0 else ("cond" if exp["public_admin"][feat] else "no")), (obj_type, feat)
        # 关键兜底:公共副本删除在 ROW_FEATURES 里关闭,这里直接求值为 no
        assert bits_map["delete"]["cells"]["public:maintainer"] == "no"
        assert bits_map["delete"]["cells"]["public:ops"] == "no"

    # 典型跨行 / 平台条件位
    tpl_bits = {b["feature"]: b for b in by_obj["integration_template"]["bits"]}
    assert tpl_bits["edit"]["cells"]["public:ops"] == "cond"
    assert tpl_bits["edit"]["conditions"] == ["platform_template"]
    exec_bits = {b["feature"]: b for b in by_obj["execution"]["bits"]}
    assert exec_bits["cancel"]["cells"]["normal:admin"] == "yes"
    assert exec_bits["cancel"]["cells"]["normal:member"] == "cond"
    assert exec_bits["cancel"]["conditions"] == ["initiator_self"]


# ── ② 用户授权画像 ────────────────────────────────────────────────────

async def test_user_profile_shows_the_authorization_facts_and_nothing_private(client):
    root = await _root(client)
    target = await role_headers(client, "b3_up_target")
    await role_headers(client, "b3_up_mate")
    await role_headers(client, "b3_up_dev")
    tuid, muid, duid = (await _uid("b3_up_target"), await _uid("b3_up_mate"),
                        await _uid("b3_up_dev"))
    sole = await mk_normal_project("b3-up-sole", {"b3_up_target": _A, "b3_up_mate": _A})
    other = await mk_normal_project("b3-up-other", {"b3_up_target": _M})
    third = await mk_normal_project("b3-up-third", {"b3_up_mate": _A, "b3_up_dev": _A})
    # 落到他身上的第一条授权变更:被加进第三个项目
    await _add_member(client, await role_headers(client, "b3_up_dev"), third, tuid)
    # 另一名管理员停用之后,target 成了 sole 唯一有效的项目管理员
    assert (await client.patch(f"/api/users/{muid}", headers=root,
                               json={"is_active": False})).status_code == 200
    async with db_module.SessionLocal() as s:
        await project_space.create_private_space(s, owner_id=tuid, name="b3-秘密空间-甲")
        await project_space.create_private_space(s, owner_id=tuid, name="b3-秘密空间-乙")
        own_space_name = (await s.get(Project, await default_space_id(s, tuid))).name
        await s.commit()
    personal = await _personal_token(client, target, "b3-个人令牌")
    held = await _project_token(client, target, sole, "b3-项目令牌")
    # 另一个项目里等他确认接任的一枚(种子行;只看画像怎么读它)
    async with db_module.SessionLocal() as s:
        token = AccessToken(
            principal_id=duid, project_id=other, kind=PROJECT_KIND, name="b3-待接任",
            token_hash="b3-hash-not-a-real-one", token_hint="b3-hint",
            expires_at=datetime(2099, 1, 1, tzinfo=UTC))
        s.add(token)
        await s.flush()
        token.holder_pending_id = tuid
        waiting_id = token.id
        await s.commit()
    # 第二条落到他身上的授权变更:被改了显示名
    assert (await client.patch(f"/api/users/{tuid}", headers=root,
                               json={"display_name": "改名"})).status_code == 200

    # 超管先看过一次他的画像:访问留痕(authz.profile.read,资源列就是他)
    # 不是授权变更,不进这条流水
    assert (await _profile(client, root, tuid)).status_code == 200
    r = await _profile(client, root, tuid)
    assert r.status_code == 200, r.text
    body = r.json()
    dump = json.dumps(body, ensure_ascii=False)

    assert (body["id"], body["role"], body["isActive"]) == (tuid, "user", True)
    assert body["displayName"] == "改名"
    assert body["capabilities"] == capabilities_of("user")
    added = [member.pop("addedAt") for member in body["memberships"]]
    assert all(isinstance(value, str) and "T" in value for value in added)
    assert body["memberships"] == [
        {"projectId": other, "projectName": "b3-up-other", "status": "active",
         "role": _M, "soleAdmin": False},
        {"projectId": sole, "projectName": "b3-up-sole", "status": "active",
         "role": _A, "soleAdmin": True},
        {"projectId": third, "projectName": "b3-up-third", "status": "active",
         "role": _M, "soleAdmin": False}]

    # 私有空间只给计数(默认的那个 + 另建的两个):三个名称都不出现
    assert body["privateSpaceCount"] == 3
    # 令牌只给名称、状态与提示码:明文与哈希都不出现
    assert [t["id"] for t in body["personalTokens"]] == [personal["id"]]
    assert [t["id"] for t in body["projectTokens"]] == [held["id"]]
    assert body["projectTokens"][0]["projectName"] == "b3-up-sole"
    assert body["projectTokens"][0]["hint"] == token_hint_of(held["token"])
    assert [t["id"] for t in body["pendingTokens"]] == [waiting_id]
    assert body["pendingTokens"][0]["projectName"] == "b3-up-other"
    for secret in ("b3-秘密空间-甲", "b3-秘密空间-乙", own_space_name,
                   personal["token"], held["token"], "b3-hash-not-a-real-one",
                   "tokenHash", "token_hash", "callbackSecret", "callbackUrl"):
        assert secret not in dump, secret

    # 授权变更流水:最新在前,四条都是落到他身上的 —— 含两枚令牌的签发
    # (资源是令牌,事件发生时的负责人记在 detail.userId,归到他名下)
    assert body["trailTotal"] == 4
    assert [(row["action"], row["resourceId"]) for row in body["trail"]] == [
        ("user.role_change", str(tuid)),
        ("token.create", str(held["id"])),
        ("token.create", str(personal["id"])),
        ("project.member_added", str(third))]
    assert body["trail"][0]["detail"]["role_from"] == "user"
    assert body["trail"][-1]["detail"]["userId"] == tuid
    assert all(row["action"] != "authz.profile.read" for row in body["trail"])

    # 已停用的管理员不标末位:他在 sole 与 third 都还挂着 admin 行,但有效的
    # 管理员集合里已经没有他 —— sole 的末位是 target,不是他
    r = await _profile(client, root, muid)
    assert r.status_code == 200, r.text
    stopped = r.json()
    assert stopped["isActive"] is False
    for member in stopped["memberships"]:
        member.pop("addedAt")
    assert stopped["memberships"] == [
        {"projectId": sole, "projectName": "b3-up-sole", "status": "active",
         "role": _A, "soleAdmin": False},
        {"projectId": third, "projectName": "b3-up-third", "status": "active",
         "role": _A, "soleAdmin": False}]


async def test_a_private_space_transfer_shows_in_both_profiles_without_the_space(
        client):
    """一次真实的私有空间转移:转出人、转入人两侧画像都说明「私有空间从谁
    转给了谁」,但只带这个页面允许展示的字段 —— 审计行里的空间名、场景 /
    场景集 / 报告定义 / 集成模板数量、解绑的令牌都不进画像。全量仍在审计页。"""
    root = await _root(client)
    alice = await role_headers(client, "b3_ps_alice")
    await role_headers(client, "b3_ps_bob")
    alice_id, bob_id = await _uid("b3_ps_alice"), await _uid("b3_ps_bob")

    # alice 的第二个私有空间:里面有内容,改过名,然后整体转给 bob
    r = await client.post("/api/projects", headers=alice, json={
        "name": "b3-机密空间-原", "kind": "private", "description": "b3-机密简介"})
    assert r.status_code == 201, r.text
    space = r.json()["id"]
    assert (await client.post(f"/api/projects/{space}/scenarios", headers=alice,
                              json=make_draft("sc-b3-ps"))).status_code == 201
    assert (await client.post(f"/api/projects/{space}/suites", headers=alice,
                              json={"name": "b3-机密套件"})).status_code == 201
    assert (await client.patch(f"/api/projects/{space}", headers=alice,
                               json={"name": "b3-机密空间-新"})).status_code == 200
    r = await client.post(f"/api/projects/{space}/transfer", headers=alice,
                          json={"toUserId": bob_id})
    assert r.status_code == 204, r.text

    # 审计页上这条转移行是全量的(取证面不变):空间名与各项计数都在
    full = (await _page(client, root, action="project.transferred"))["items"]
    assert [(row["resourceType"], row["resourceId"]) for row in full] == [
        ("project", str(space))]
    assert full[0]["detail"]["name"] == "b3-机密空间-新"
    assert (full[0]["detail"]["scenarios"], full[0]["detail"]["suites"]) == (1, 1)
    assert full[0]["detail"]["fromUserId"] == alice_id

    async def space_rows(user_id: int) -> list[dict]:
        body = (await _profile(client, root, user_id)).json()
        for secret in ("b3-机密空间-原", "b3-机密空间-新", "b3-机密套件",
                       "b3-机密简介", "scenarios", "suites", "reportDefinitions",
                       "templates", "unboundTokens", "defaultSwitchedTo"):
            assert secret not in json.dumps(body, ensure_ascii=False), secret
        # 画像里每一行的 detail 都在白名单里(动作没登记就一个键都没有)
        for row in body["trail"]:
            assert set(row["detail"]) <= {
                "resource_name", *profile_trail.PROFILE_DETAIL_KEYS.get(row["action"], ())}
        return [row for row in body["trail"] if row["resourceId"] == str(space)]

    # 转出人一侧:这条转移只称「私有空间」,给的是前后两位
    alice_rows = await space_rows(alice_id)
    assert [(row["action"], row["resourceType"], row["detail"]) for row in alice_rows] == [
        ("project.transferred", "private_space",
         {"fromUserId": alice_id, "toUserId": bob_id, "toUserName": "b3_ps_bob"})]
    # 转入人一侧:同一条转移
    bob_rows = await space_rows(bob_id)
    assert [(row["action"], row["resourceType"], row["detail"]) for row in bob_rows] == [
        ("project.transferred", "private_space",
         {"fromUserId": alice_id, "toUserId": bob_id, "toUserName": "b3_ps_bob"})]


def test_the_profile_allowlist_covers_every_change_action():
    """白名单覆盖全部授权变更类动作(新增动作时必须在这里定画像给什么);
    私有空间仍给的键是同动作白名单的子集。"""
    from app.authz import profile_trail as P

    assert set(P.PROFILE_DETAIL_KEYS) == set(audit_svc.AUTHZ_CHANGE_ACTIONS)
    for action, keys in P.PRIVATE_SPACE_KEYS.items():
        assert set(keys) <= set(P.PROFILE_DETAIL_KEYS[action]), action


def test_a_row_the_profile_does_not_know_gives_nothing():
    """没登记的动作:detail 一个键都不给;资源是项目而认不出类型(项目已删、
    又没有「发起删除」那一行)的,按私有空间处理 —— 名称不给。普通项目的行
    名称照给。"""
    from datetime import UTC as _UTC

    from app.authz import profile_trail as P
    from app.models.permission import AuditLog as _Log

    def row(action: str, rtype: str, rid: str, detail: dict) -> _Log:
        return _Log(id=1, actor_id=None, actor_name="x", action=action,
                    resource_type=rtype, resource_id=rid, detail=detail,
                    created_at=datetime(2026, 1, 1, tzinfo=_UTC))

    assert P.trail_row(row("x.y", "user", "1", {"a": 1, "resource_name": "n"}),
                       {}).detail == {"resource_name": "n"}
    assert P.trail_row(
        row("project.patched", "project", "7", {"name": "秘密", "name_from": "旧"}),
        {}).resource_type == "private_space"
    assert P.trail_row(
        row("project.patched", "project", "7", {"name": "秘密", "name_from": "旧"}),
        {}).detail == {}
    named = P.trail_row(
        row("project.patched", "project", "7",
            {"name": "可见", "name_from": "旧", "description": "d"}),
        {7: "normal"})
    assert (named.resource_type, named.detail) == (
        "project", {"name": "可见", "name_from": "旧", "description": "d"})


async def test_looking_at_someone_elses_profile_leaves_an_audit_row(client):
    """访问留痕:看别人的画像写一条,超管看超管也写;看自己的不写。"""
    root_a = await role_headers(client, "b3_av_a", role="super_admin")
    await role_headers(client, "b3_av_b", role="super_admin")
    ops = await role_headers(client, "b3_av_ops", role="admin")
    a, b = await _uid("b3_av_a"), await _uid("b3_av_b")

    async def reads() -> list[dict]:
        async with db_module.SessionLocal() as s:
            rows = (await s.execute(select(AuditLog).where(
                AuditLog.action == "authz.profile.read").order_by(AuditLog.id))).scalars().all()
        return [{"actor": row.actor_id, "resource": row.resource_id,
                 "name": (row.detail or {}).get("resource_name"),
                 **{k: v for k, v in (row.detail or {}).items()
                    if k != "resource_name"}} for row in rows]

    assert (await _profile(client, root_a, a)).status_code == 200
    assert await reads() == [], "看自己的不记"
    assert (await _profile(client, root_a, b)).status_code == 200
    assert await reads() == [{"actor": a, "resource": str(b), "name": "b3_av_b",
                              "username": "b3_av_b", "role": "super_admin"}]

    # 与用户管理同一能力门:技术运营读不了;不存在与系统账号都是 404
    assert _code(await _profile(client, ops, b)) == (403, "capability_forbidden")
    assert _code(await _profile(client, root_a, 999_999_999)) == (404, "not_found")
    async with db_module.SessionLocal() as s:
        (await s.get(User, await _uid("b3_av_ops"))).is_system = True
        await s.commit()
    system_id = await _uid("b3_av_ops")
    assert _code(await _profile(client, root_a, system_id)) == (404, "not_found")
    assert len(await reads()) == 1


# ── ③ 项目授权画像 ────────────────────────────────────────────────────

async def test_project_profile_lists_members_requests_and_tokens_only(client):
    root = await _root(client)
    pad = await role_headers(client, "b3_pp_pad")
    await role_headers(client, "b3_pp_mate")
    await role_headers(client, "b3_pp_dev")
    out = await role_headers(client, "b3_pp_out")
    puid, muid, duid, ouid = (await _uid("b3_pp_pad"), await _uid("b3_pp_mate"),
                              await _uid("b3_pp_dev"), await _uid("b3_pp_out"))
    pid = await mk_normal_project("b3-pp", {"b3_pp_pad": _A, "b3_pp_mate": _A,
                                           "b3_pp_dev": _M})
    # 另一名管理员停用之后,pad 成了唯一有效的项目管理员(标出来)
    assert (await client.patch(f"/api/users/{muid}", headers=root,
                               json={"is_active": False})).status_code == 200
    r = await client.post("/api/project-join-requests", headers=out,
                          json={"projectId": pid})
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as s:
        promo = ProjectPromotion(project_id=pid, kind="scenario",
                                 source_id="b3-sc-src", applicant_id=duid,
                                 status="pending", conflicts=[])
        s.add(promo)
        await s.flush()
        promo_id = promo.id
        # 已驳回的加入申请、已批准的内容加入申请:都裁决过了,不在待办里
        await role_headers(client, "b3_pp_gone")
        s.add(ProjectJoinRequest(
            project_id=pid, user_id=await _uid("b3_pp_gone"),
            status=ProjectJoinRequest.STATUS_REJECTED))
        s.add(ProjectPromotion(project_id=pid, kind="suite", source_id="b3-su-done",
                               applicant_id=duid, status="approved", conflicts=[]))
        await s.commit()
    token = await _project_token(client, pad, pid, "b3-pp-令牌")
    async with db_module.SessionLocal() as s:
        (await s.get(AccessToken, token["id"])).holder_pending_id = duid
        await s.commit()
    # 项目里放一个场景:画像里不得出现它的任何痕迹
    sid = "sc-b3-pp"
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=pad,
                          json=make_draft(sid, steps=[{"id": "s1"}]))
    assert r.status_code == 201, r.text

    r = await client.get(f"{BOARD}/projects/{pid}", headers=root)
    assert r.status_code == 200, r.text
    body = r.json()
    dump = json.dumps(body, ensure_ascii=False)
    assert (body["id"], body["name"], body["status"], body["joinMode"]) == (
        pid, "b3-pp", "active", "apply")
    assert body["capabilities"] == capabilities_of_kind("normal")
    assert body["rowFeatures"] == [
        {"objectType": obj, "feature": feature,
         "enabled": row_feature_enabled(obj, feature, "normal")}
        for obj, features in ROW_RULES.items() for feature in features]
    for member in body["members"]:
        member.pop("addedAt")
    assert body["members"] == [
        {"userId": puid, "username": "b3_pp_pad", "displayName": "b3_pp_pad",
         "isActive": True, "role": _A, "soleAdmin": True},
        {"userId": muid, "username": "b3_pp_mate", "displayName": "b3_pp_mate",
         "isActive": False, "role": _A, "soleAdmin": False},
        {"userId": duid, "username": "b3_pp_dev", "displayName": "b3_pp_dev",
         "isActive": True, "role": _M, "soleAdmin": False}]
    (join,) = body["joinRequests"]
    assert {"userId": join["userId"], "username": join["username"],
            "displayName": join["displayName"]} == {
        "userId": ouid, "username": "b3_pp_out", "displayName": "b3_pp_out"}
    (promotion,) = body["promotions"]          # 只有待裁决的那一条
    assert {"id": promotion["id"], "applicantId": promotion["applicantId"],
            "applicantName": promotion["applicantName"], "kind": promotion["kind"],
            "sourceId": promotion["sourceId"]} == {
        "id": promo_id, "applicantId": duid, "applicantName": "b3_pp_dev",
        "kind": "scenario", "sourceId": "b3-sc-src"}
    (shown,) = body["tokens"]
    expires = shown.pop("expiresAt")
    assert shown == {"id": token["id"], "name": "b3-pp-令牌", "status": "active",
                     "hint": token_hint_of(token["token"]),
                     "holderId": puid, "holderName": "b3_pp_pad",
                     "pendingHolderId": duid, "pendingHolderName": "b3_pp_dev"}
    assert isinstance(expires, str) and expires.startswith("20")
    for content in (sid, "b3-pp-sc", token["token"], "steps"):
        assert content not in dump, content


@pytest.mark.parametrize("kind", ["private", "public", "missing"])
async def test_only_normal_projects_have_a_profile(client, kind):
    """仅普通项目:私有空间按不存在回答(名称不泄露),公共库与不存在的同形。"""
    root = await _root(client)
    if kind == "missing":
        r = await client.get(f"{BOARD}/projects/999_999_999", headers=root)
        assert _code(r) == (404, "not_found")
        return
    if kind == "private":
        await role_headers(client, "b3_only_owner")
        async with db_module.SessionLocal() as s:
            project = await s.get(Project, await default_space_id(
                s, await _uid("b3_only_owner")))
    else:
        async with db_module.SessionLocal() as s:
            project = await s.get(Project, (await s.execute(select(Project.id).where(
                Project.kind == Project.KIND_PUBLIC))).scalar_one())
    r = await client.get(f"{BOARD}/projects/{project.id}", headers=root)
    assert _code(r) == (404, "not_found")
    assert project.name not in r.text


async def test_the_board_shuts_out_anyone_without_users_manage(client):
    """三个端点与审计导出是同一道门。"""
    ops = await role_headers(client, "b3_gate_ops", role="admin")
    plain = await role_headers(client, "b3_gate_user")
    plain_id = await _uid("b3_gate_user")
    for h in (ops, plain):
        assert _code(await client.get(f"{BOARD}/reference", headers=h)) \
            == (403, "capability_forbidden")
        assert _code(await _profile(client, h, plain_id)) == (403, "capability_forbidden")
        assert _code(await client.get(f"{BOARD}/projects/1", headers=h)) \
            == (403, "capability_forbidden")
        assert (await client.get(f"{LOGS}/export", headers=h)).status_code == 403


# ── ④ 授权变更流水:筛选与导出 ─────────────────────────────────────────

def test_the_change_actions_are_registered_audit_actions():
    assert set(audit_svc.AUTHZ_CHANGE_ACTIONS) <= set(audit_svc.AUDIT_ACTIONS)
    assert set(audit_svc.AUTHZ_CHANGE_ACTIONS) == set(audit_svc.AUDIT_CATEGORIES["authz"])


async def test_the_trail_can_be_filtered_by_person_project_time_and_category(client):
    root = await _root(client)
    pad = await role_headers(client, "b3_tr_pad")
    await role_headers(client, "b3_tr_member")
    await role_headers(client, "b3_tr_dev")
    muid, duid = await _uid("b3_tr_member"), await _uid("b3_tr_dev")
    pid = await mk_normal_project("b3-tr", {"b3_tr_pad": _A})
    # 三类事实:落到 member 身上的成员添加、落在项目上的非授权写(凭证)、
    # 落到别人身上的资源列为用户的写
    await _add_member(client, pad, pid, muid)
    r = await client.post(f"/api/projects/{pid}/credentials", headers=pad, json={
        "system": "b3-sys", "envId": await _mk_env("b3-env-trail"),
        "username": "u", "password": "p1x2y3z"})
    assert r.status_code == 201, r.text
    assert (await client.patch(f"/api/users/{duid}", headers=root,
                               json={"role": "admin"})).status_code == 200

    # 类别:只出授权变更类动作 —— 项目上的凭证写不在其中
    page = await _page(client, root, category="authz", project_id=pid)
    assert page["authzActions"] == list(audit_svc.AUTHZ_CHANGE_ACTIONS)
    assert set(page["authzActions"]) <= set(page["actions"])
    assert page["items"]
    for row in page["items"]:
        assert row["action"] in audit_svc.AUTHZ_CHANGE_ACTIONS
        assert row["resourceId"] == str(pid) or row["detail"].get("project_id") == pid
    assert any(row["action"] == "project.member_added" for row in page["items"])
    assert all(row["action"] != "project.credential.write" for row in page["items"])

    # 受影响的人:成员添加记在 detail.userId 上;人事写的资源列就是这个人
    page = await _page(client, root, user_id=muid)
    assert page["items"]
    for row in page["items"]:
        assert (row["detail"].get("userId") == muid
                or (row["resourceType"] == "user" and row["resourceId"] == str(muid)))
    assert any(row["action"] == "project.member_added" for row in page["items"])
    page = await _page(client, root, user_id=duid, action="user.role_change")
    assert [row["resourceId"] for row in page["items"]] == [str(duid)]
    assert "role_from" in page["items"][0]["detail"]

    # 令牌写(签发 / 续期 / 改范围 / 吊销 / 强制失效)资源是令牌,事件发生时的
    # 负责人记在 detail.userId:按它归回去 —— 别人对他的令牌做的处置
    # 出现在他本人的流水里
    theirs = await _personal_token(client, await role_headers(client, "b3_tr_member"), "b3-tr-令牌")
    r = await client.post(f"/api/access-tokens/{theirs['id']}/invalidate",
                          headers=root, json={"note": "b3 处置"})
    assert r.status_code == 200, r.text
    page = await _page(client, root, user_id=muid, action="token.invalidate")
    assert [(row["resourceId"], row["actorId"]) for row in page["items"]] == [
        (str(theirs["id"]), await _uid("b3_root"))]
    ours = await _project_token(client, pad, pid, "b3-tr-项目令牌")
    assert (await client.delete(f"/api/projects/{pid}/tokens/{ours['id']}",
                                headers=pad)).status_code == 200
    page = await _page(client, root, category="authz", project_id=pid,
                       action="token.revoke")
    assert [row["resourceId"] for row in page["items"]] == [str(ours["id"])]

    # 资源既不是项目、也不是令牌的行:加入申请的裁决(资源是申请,项目只记在
    # detail 里)—— 按项目筛靠的是 detail.project_id
    async with db_module.SessionLocal() as s:
        promo = ProjectPromotion(project_id=pid, kind="scenario", source_id="b3-tr-src",
                                 applicant_id=muid, status="pending", conflicts=[])
        s.add(promo)
        await s.flush()
        promo_id = promo.id
        await s.commit()
    r = await client.post(f"/api/project-promotions/{promo_id}/reject",
                          headers=pad, json={"reason": "b3 驳回"})
    assert r.status_code == 200, r.text
    page = await _page(client, root, project_id=pid, action="promotion.reject")
    assert [(row["resourceId"], row["detail"]["project_id"]) for row in page["items"]] == [
        (str(promo_id), pid)]

    # 三个筛选取交集:类别 + 项目 + 受影响的人 → 成员添加与那条被驳回的申请
    # (promotion.reject 补了 applicant 的 userId 后,按申请人也能查到)
    page = await _page(client, root, category="authz", project_id=pid, user_id=muid)
    assert [row["action"] for row in page["items"]] == [
        "promotion.reject", "project.member_added"]

    # 操作者;时间段(未来起、过去止都为空)
    pad_id = await _uid("b3_tr_pad")
    page = await _page(client, root, actor_id=pad_id)
    assert page["items"] and all(row["actorId"] == pad_id for row in page["items"])
    assert (await _page(client, root, since="2100-01-01T00:00:00Z"))["total"] == 0
    assert (await _page(client, root, until="2000-01-01T00:00:00Z"))["total"] == 0
    assert (await _page(client, root, since="2000-01-01T00:00:00Z"))["total"] > 0


async def test_the_trail_affected_person_covers_transfer_unpublish_and_project_token(
        client):
    """「受影响的人」筛选不只认 detail.userId:还认转移维护者的前后两位
    (fromUserId / toUserId)、越属主下架的属主(ownerId)、以及项目令牌换绑的
    前后负责人(fromPrincipal / toPrincipal)—— 新行与历史行都能被按人筛出。"""
    root = await _root(client)
    alice = await role_headers(client, "b3_af_alice")
    bob = await role_headers(client, "b3_af_bob")
    alice_id, bob_id = await _uid("b3_af_alice"), await _uid("b3_af_bob")

    # 1) 维护者转移(content.transfer):属授权变更类,且前后两位都能按受影响的人筛到
    assert (await client.post("/api/scenarios", headers=alice,
                              json=make_draft("sc-b3-af"))).status_code == 201
    assert (await client.post("/api/scenarios/sc-b3-af/publish",
                              headers=alice)).status_code == 200
    assert (await client.post("/api/scenarios/sc-b3-af-public/transfer",
                              headers=alice,
                              json={"toUserId": bob_id})).status_code == 200
    for uid in (alice_id, bob_id):
        page = await _page(client, root, category="authz", user_id=uid,
                           action="content.transfer")
        assert [(r["resourceType"], r["resourceId"]) for r in page["items"]] == [
            ("scenario", "sc-b3-af-public")]

    # 2) 越属主下架(scenario.admin_unpublish):detail 记 ownerId = bob(现任维护者)
    assert (await client.post("/api/scenarios/sc-b3-af-public/unpublish",
                              headers=root)).status_code == 200
    page = await _page(client, root, category="authz", user_id=bob_id,
                       action="scenario.admin_unpublish")
    assert [r["resourceId"] for r in page["items"]] == ["sc-b3-af-public"]

    # 3) 项目令牌换绑(project.token.write op=holder):资源是项目,新旧负责人记在
    # fromPrincipal / toPrincipal —— 两人都能按受影响的人筛到
    pid = await mk_normal_project(
        "b3-af-pt", {"b3_af_alice": _A, "b3_af_bob": _A})
    tok = await _project_token(client, alice, pid, "b3-af-tok")
    r = await client.put(
        f"/api/projects/{pid}/tokens/{tok['id']}/holder",
        headers=bob, json={"userId": bob_id})
    assert r.status_code == 200, r.text
    for uid in (alice_id, bob_id):
        page = await _page(client, root, category="authz", user_id=uid,
                           action="project.token.write")
        assert any(r["detail"].get("op") == "holder"
                   and r["detail"].get("tokenId") == tok["id"]
                   for r in page["items"])


async def test_token_trail_belongs_to_the_holder_at_the_time(client):
    """令牌类流水的归属以事件发生时的负责人为准(资源是令牌,负责人记在
    detail.userId):项目令牌从 alice 换绑给 bob 之后,换绑前的签发 / 续期
    仍归 alice、不出现在 bob 名下,换绑后的归 bob;令牌随项目删除(令牌行
    没了)之后这些行照常归在各自名下 —— 不再靠令牌行现查。"""
    root = await _root(client)
    alice = await role_headers(client, "b3_th_alice")
    bob = await role_headers(client, "b3_th_bob", role="admin")   # 删项目要平台管理员
    alice_id, bob_id = await _uid("b3_th_alice"), await _uid("b3_th_bob")
    pid = await mk_normal_project(
        "b3-th", {"b3_th_alice": _A, "b3_th_bob": _A})
    tok = await _project_token(client, alice, pid, "b3-th-令牌")   # 负责人 = alice
    assert (await client.post(
        f"/api/projects/{pid}/tokens/{tok['id']}/renew", headers=alice,
        json={"ttlDays": 30})).status_code == 200

    async def token_rows(user_id: int) -> list[tuple[str, int | None]]:
        """这个人名下资源是令牌的授权变更行:(动作, detail.userId),新→旧。"""
        return [(row["action"], row["detail"].get("userId"))
                for row in (await _page(client, root, category="authz",
                                        user_id=user_id))["items"]
                if row["resourceType"] == "access_token"]

    alice_era = [("token.renew", alice_id), ("token.create", alice_id)]
    assert await token_rows(alice_id) == alice_era
    assert await token_rows(bob_id) == []

    # 换绑:alice 发起,bob 确认接任
    assert (await client.put(
        f"/api/projects/{pid}/tokens/{tok['id']}/holder", headers=alice,
        json={"userId": bob_id})).status_code == 200
    assert (await client.post(
        f"/api/projects/{pid}/tokens/{tok['id']}/holder/accept",
        headers=bob)).status_code == 200
    # 换绑之后的写归 bob
    assert (await client.post(
        f"/api/projects/{pid}/tokens/{tok['id']}/regenerate",
        headers=bob)).status_code == 200
    assert await token_rows(alice_id) == alice_era            # 换绑前的行没挪走
    assert await token_rows(bob_id) == [("token.regenerate", bob_id)]   # 也没多出来

    # 令牌随项目删除(令牌行物理删除):行照常归在事件时的负责人名下
    assert (await client.delete(f"/api/projects/{pid}", headers=bob)).status_code == 204
    assert await token_rows(alice_id) == alice_era
    assert await token_rows(bob_id) == [("token.regenerate", bob_id)]


async def test_token_trail_for_rows_written_before_the_holder_was_recorded(client):
    """旧数据的兜底口径:事件时负责人没记进 detail 的令牌行,令牌行还在就
    按**现**负责人归(换绑过的跟着现负责人走 —— 旧数据还原不了的部分);
    当时就记着负责人的(项目令牌签发的 ``principal_id``)按事件时归;令牌行
    删了就不再归到任何人名下,只在审计页不按人筛时可见。"""
    root = await _root(client)
    alice = await role_headers(client, "b3_lg_alice")
    bob = await role_headers(client, "b3_lg_bob", role="admin")   # 删项目要平台管理员
    alice_id, bob_id = await _uid("b3_lg_alice"), await _uid("b3_lg_bob")
    pid = await mk_normal_project(
        "b3-lg", {"b3_lg_alice": _A, "b3_lg_bob": _A})
    tok = await _project_token(client, alice, pid, "b3-lg-令牌")
    async with db_module.SessionLocal() as s:
        await s.execute(insert(AuditLog), [
            {"actor_id": alice_id, "actor_name": "alice",
             "action": "token.renew", "resource_type": "access_token",
             "resource_id": str(tok["id"]), "detail": {"ttl_days": 30},
             "created_at": datetime(2026, 1, 1, tzinfo=UTC)},
            {"actor_id": alice_id, "actor_name": "alice",
             "action": "token.create", "resource_type": "access_token",
             "resource_id": str(tok["id"]), "detail": {"principal_id": alice_id},
             "created_at": datetime(2025, 12, 31, tzinfo=UTC)}])
        await s.commit()

    async def legacy(uid: int | None, action: str) -> list[str]:
        """按人筛(不传 = 不按人筛)出来的、没记事件时负责人的那一类行。"""
        params = {"action": action, **({"user_id": uid} if uid else {})}
        return [row["resourceId"]
                for row in (await _page(client, root, **params))["items"]
                if row["resourceType"] == "access_token"
                and "userId" not in row["detail"]]

    # 换绑前:两条旧行都归现任负责人 alice
    assert await legacy(alice_id, "token.renew") == [str(tok["id"])]
    assert await legacy(alice_id, "token.create") == [str(tok["id"])]
    assert await legacy(bob_id, "token.renew") == []
    assert await legacy(bob_id, "token.create") == []

    # 换绑给 bob(本人发起换给自己,立即生效)
    assert (await client.put(
        f"/api/projects/{pid}/tokens/{tok['id']}/holder", headers=bob,
        json={"userId": bob_id})).status_code == 200
    # 没记人的续期行跟着现负责人走;记了 principal_id 的签发行不动
    assert await legacy(alice_id, "token.renew") == []
    assert await legacy(bob_id, "token.renew") == [str(tok["id"])]
    assert await legacy(alice_id, "token.create") == [str(tok["id"])]
    assert await legacy(bob_id, "token.create") == []

    # 令牌随项目删除:没记人的那行查不回负责人,不再归到任何人名下;
    # 审计页不按人筛时它还在
    assert (await client.delete(f"/api/projects/{pid}", headers=bob)).status_code == 204
    assert await legacy(bob_id, "token.renew") == []
    assert await legacy(alice_id, "token.create") == [str(tok["id"])]
    assert await legacy(None, "token.renew") == [str(tok["id"])]


async def test_the_trail_exports_as_csv_with_the_same_filters(client):
    root = await _root(client)
    pad = await role_headers(client, "b3_ex_pad")
    await role_headers(client, "b3_ex_member")
    muid = await _uid("b3_ex_member")
    pid = await mk_normal_project("b3-ex", {"b3_ex_pad": _A})
    await _add_member(client, pad, pid, muid)
    # 再落一条类别不同的行(超管看了他的授权画像):按类别筛时不在其中
    assert (await _profile(client, root, muid)).status_code == 200
    params = {"category": "authz", "project_id": pid, "user_id": muid}
    r = await client.get(f"{LOGS}/export", headers=root, params=params)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["x-audit-truncated"] == "0"
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeff")                    # Excel 认 UTF-8
    rows = list(csv.reader(io.StringIO(text[1:])))     # 读的时候剥掉 BOM
    assert rows[0] == ["id", "时间", "操作者", "动作", "资源类型", "资源", "名称", "详情"]
    assert len(rows) == 2, rows                        # 表头 + 那一条成员添加
    assert rows[1][3] == "project.member_added" and rows[1][5] == str(pid)
    assert f"#{await _uid('b3_ex_pad')}" in rows[1][2]
    detail = json.loads(rows[1][7])
    assert detail["userId"] == muid and "resource_name" not in detail  # 名称单列
    # 与分页读面同一套筛选:两边的条数对得上
    assert len(rows) - 1 == (await _page(client, root, **params))["total"]
    # 不筛类别时两条都在;导出按新→旧
    everything = list(csv.reader(io.StringIO(
        (await client.get(f"{LOGS}/export", headers=root)).content.decode("utf-8")[1:])))
    ids = [int(row[0]) for row in everything[1:]]
    assert len(ids) == 2 and ids == sorted(ids, reverse=True)
    assert everything[1][3] == "authz.profile.read"
    empty = await client.get(f"{LOGS}/export", headers=root,
                             params={"since": "2100-01-01T00:00:00Z"})
    assert empty.content.decode("utf-8").count("\n") == 1   # 只剩表头


async def test_export_is_capped_and_says_so(client):
    """导出有上限(一万条):超了只导前面的,响应头说被截断;分页读面照常全量。"""
    root = await _root(client)
    async with db_module.SessionLocal() as s:
        await s.execute(insert(AuditLog), [
            {"actor_id": None, "action": "user.create", "resource_type": "user",
             "resource_id": "1", "detail": {},
             "created_at": datetime(2026, 1, 1, tzinfo=UTC)}
            for _ in range(audit_svc.EXPORT_LIMIT + 5)])
        await s.commit()
    r = await client.get(f"{LOGS}/export", headers=root, params={"action": "user.create"})
    assert r.status_code == 200, r.text
    assert r.headers["x-audit-truncated"] == "1"
    # 表头 + 上限那么多个数据行
    assert r.content.decode("utf-8").count("\n") == audit_svc.EXPORT_LIMIT + 1
    assert (await _page(client, root, action="user.create"))["total"] == audit_svc.EXPORT_LIMIT + 5


async def test_export_neutralizes_formula_like_text_and_keeps_the_rest_intact(client):
    """操作者名、资源名、资源 id 是用户可控文本:以 ``= + - @`` 开头(含前面
    垫空白、以制表符起头)的单元格导出时前置单引号 —— 表格打开时按文本
    显示,不当公式执行;不以这些开头的中文、逗号、引号原样往返。"""
    root = await _root(client)
    root_id = await _uid("b3_root")
    hostile = [
        "=cmd|' /C calc'!A0",     # DDE 载荷(带逗号、单引号、感叹号)
        "+8613800000000",         # 加号起头:表格会当成算式
        "-1+1",
        "@SUM(A1:A2)",
        "\t=1+1",                 # 制表符起头:表格跳到下一个字符再判断
        "  =1+1",                 # 前导空白
    ]
    plain = '张三, 「队长」"引号"'
    names = hostile + [plain, ""]
    async with db_module.SessionLocal() as s:
        await s.execute(insert(AuditLog), [
            {"actor_id": root_id, "actor_name": name, "action": "project.patched",
             "resource_type": "scenario", "resource_id": f"=id-{i}",
             "detail": {"resource_name": name, "name": "=1+1"},
             "created_at": datetime(2026, 1, 1, tzinfo=UTC)}
            for i, name in enumerate(names)])
        await s.commit()
    r = await client.get(f"{LOGS}/export", headers=root,
                         params={"action": "project.patched"})
    assert r.status_code == 200, r.text
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == 1 + len(names)
    assert rows[0] == ["id", "时间", "操作者", "动作", "资源类型", "资源", "名称", "详情"]
    by_name = {row[6].lstrip("'"): row for row in rows[1:]}

    for name in hostile:
        row = by_name[name]
        # 名称列与操作者列都按文本导出:前置一个单引号,其余逐字符不变
        assert row[6] == f"'{name}"
        assert row[2] == f"'{name}(#{root_id})"
    # 不以公式前缀开头的:一个字符都不动(中文、逗号、引号往返后原样)
    row = by_name[plain]
    assert (row[2], row[6]) == (f"{plain}(#{root_id})", plain)
    # 只有编号的操作者(名字为空)照旧
    row = by_name[""]
    assert (row[2], row[6]) == (f"#{root_id}", "")
    # 资源列同样处理;详情列以 { 起头不是公式,内容照旧能解析回原对象
    for row in rows[1:]:
        assert row[5].startswith("'=id-")
        assert json.loads(row[7]) == {"name": "=1+1"}
