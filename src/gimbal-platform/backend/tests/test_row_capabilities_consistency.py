"""行级能力位一致性守卫(DP-08 一期):每个 True 格用对应主体真打端点。

能力位为 True 的格 = 入口对主体开放;对应端点以同一主体调用**不得返回
403 / 404 鉴权类错误**(抓「位说开、端点关」的假入口)。只测 True 格发现
不了误隐藏,所以反向也钉,且分三类、不把所有 False 等同端点拒绝:

* **授权拒绝**:位 False 且端点明确 403 / 404(如只读成员保存、他人行分享、
  协作项目里自己的行分享、维护者就地改公共副本);
* **产品隐藏**:位 False(类型开关)但端点放行(如协作项目原件下架、维护者
  删除公共副本)—— 前端不渲染,授权未收紧;
* **资源约束**:授权为真,对象态不满足(空套件 fork / 草稿发布 409、成员
  未发布的套件发布 422、无原件公共行下架 409)。

期望矩阵与 tests/test_row_caps.py 共用(EXPECTED)。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.permission import AuditLog
from app.models.project import Project
from app.models.user import User
from sqlalchemy import select

from .helpers import default_space_id, make_draft, mk_normal_project, role_headers
from .test_row_caps import EXPECTED
from .test_run_m1_capabilities import _patch_launch_capture
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

AUTHZ_REJECTED = (403, 404)
_STEP = {"kind": "step",
         "call": {"service": "svc-a", "method": "GET", "path": "/x"},
         "request": {"kind": "request", "body": {}}, "strategy": []}


async def _uid(client, h: dict) -> int:
    return (await client.get("/api/auth/me", headers=h)).json()["user"]["id"]


async def _space(client, h: dict) -> int:
    async with db_module.SessionLocal() as db:
        return await default_space_id(db, await _uid(client, h))


async def _mk_sc(client, pid: int, h: dict, sid: str, *, steps=None) -> None:
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h,
                          json=make_draft(sid, steps=steps))
    assert r.status_code == 201, r.text


async def _mk_suite(client, pid: int, h: dict, name: str, *,
                    member_sids: list[str] = ()) -> int:
    r = await client.post(f"/api/projects/{pid}/suites", headers=h,
                          json={"name": name})
    assert r.status_code == 201, r.text
    sid = r.json()["suiteId"]
    if member_sids:
        r = await client.post(f"/api/suites/{sid}/members", headers=h,
                              json={"scenarioIds": member_sids})
        assert r.status_code == 200, r.text
    return sid


async def _caps(client, h: dict, pid: int, sid: str) -> dict:
    """项目镜头列表行上的能力位(下发的正式面)。"""
    r = await client.get(f"/api/projects/{pid}/scenarios", headers=h)
    assert r.status_code == 200, r.text
    hit = next(i for i in r.json()["items"]
               if i["meta"]["scenarioId"] == sid)
    return {**hit["capabilities"], "hasPublicCopy": hit["hasPublicCopy"]}


def _check(got: dict, expected: dict) -> None:
    assert {k: v for k, v in got.items() if k != "hasPublicCopy"} == expected, got


async def _pub_pid(client, h: dict) -> int:
    r = await client.get("/api/projects", headers=h)
    return next(int(p["id"]) for p in r.json() if p["kind"] == "public")


# ══ A · 私有空间属主:全部 True 格真打 ══════════════════════════════

async def test_private_owner_true_cells_reachable(client):
    E = EXPECTED["scenario"]["private_owner"]
    owner = await role_headers(client, "rc_po", role="user")
    reader = await role_headers(client, "rc_po_r", role="user")
    space = await _space(client, owner)
    # 晋升目标:属主自己也在的协作项目
    npid = await mk_normal_project("sc-rc-po-n", {"rc_po": "member"})
    await _mk_sc(client, space, owner, "sc-rc-po-src")

    # 下发:列表项 / 详情 / 全局聚合面(null)/ 保存回包
    got = await _caps(client, owner, space, "sc-rc-po-src")
    _check(got, E)
    assert got["hasPublicCopy"] is False
    d = (await client.get("/api/scenarios/sc-rc-po-src", headers=owner)).json()
    _check(d["capabilities"], E)
    glob = (await client.get("/api/scenarios", headers=owner)).json()["items"]
    assert all(i["capabilities"] is None for i in glob)

    # edit:保存回包带能力位(前端以回包替换详情对象)
    draft = (await client.get("/api/scenarios/sc-rc-po-src/draft",
                              headers=owner)).json()
    r = await client.put("/api/scenarios/sc-rc-po-src", headers=owner, json=draft)
    assert r.status_code == 200, r.text
    _check(r.json()["capabilities"], E)
    # schemes / export / exportByScheme
    assert (await client.get("/api/scenarios/sc-rc-po-src/run-schemes",
                             headers=owner)).status_code == 200
    assert (await client.get("/api/scenarios/sc-rc-po-src/draft",
                             headers=owner)).status_code == 200
    # copy:私有空间 = 创建副本(目标 = 同一空间);回包带能力位
    r = await client.post(f"/api/projects/{space}/scenarios/sc-rc-po-src/copy",
                          headers=owner, json={"targetProjectId": space})
    assert r.status_code == 201, r.text
    _check(r.json()["capabilities"], E)
    # share:行属主本人
    r = await client.post("/api/shares", headers=owner, json={
        "resourceType": "scenario", "resourceId": "sc-rc-po-src",
        "granteeUserId": await _uid(client, reader)})
    assert r.status_code == 201, r.text
    # promote:私有 → 协作项目
    r = await client.post(f"/api/projects/{npid}/promotions", headers=owner,
                          json={"kind": "scenario", "sourceId": "sc-rc-po-src"})
    assert r.status_code == 201, r.text
    # publish → 已有公共副本:位翻 unpublish,端点下架放行
    assert (await client.post("/api/scenarios/sc-rc-po-src/publish",
                              headers=owner)).status_code == 200
    got = await _caps(client, owner, space, "sc-rc-po-src")
    _check(got, EXPECTED["scenario"]["private_owner_published"])
    assert got["hasPublicCopy"] is True
    r = await client.post("/api/scenarios/sc-rc-po-src/unpublish", headers=owner)
    assert r.status_code == 200, r.text
    _check(r.json()["capabilities"], E)
    # delete
    assert (await client.delete("/api/scenarios/sc-rc-po-src",
                                headers=owner)).status_code == 204


# ══ B · 协作项目管理员 / 开发者:发布位分离 ══════════════════════════

async def test_normal_writer_cells_publish_separates_admin(client):
    E = EXPECTED["scenario"]
    owner = await role_headers(client, "rc_nw_o", role="user")
    padm = await role_headers(client, "rc_nw_a", role="user")
    pmem = await role_headers(client, "rc_nw_m", role="user")
    reader = await role_headers(client, "rc_nw_r", role="user")
    pid = await mk_normal_project("sc-rc-nw", {"rc_nw_o": "member",
                                            "rc_nw_a": "admin",
                                            "rc_nw_m": "member"})
    for sid in ("sc-rc-nw-a1", "sc-rc-nw-a2", "sc-rc-nw-m1", "sc-rc-nw-m2"):
        await _mk_sc(client, pid, owner, sid)

    for h, sid, expected in ((padm, "sc-rc-nw-a1", E["normal_padmin"]),
                             (pmem, "sc-rc-nw-m1", E["normal_member"])):
        got = await _caps(client, h, pid, sid)
        _check(got, expected)
        assert got["hasPublicCopy"] is False
        # edit / copy(目标 = 本项目,以及到我的)/ delete
        draft = (await client.get(f"/api/scenarios/{sid}/draft",
                                  headers=h)).json()
        assert (await client.put(f"/api/scenarios/{sid}", headers=h,
                                 json=draft)).status_code == 200
        r = await client.post(f"/api/projects/{pid}/scenarios/{sid}/copy",
                              headers=h, json={"targetProjectId": pid})
        assert r.status_code == 201, r.text
        r = await client.post(f"/api/projects/{pid}/scenarios/{sid}/copy",
                              headers=h, json={
                                  "targetProjectId": await _space(client, h)})
        assert r.status_code == 201, r.text
        # share = False:他人行,端点授权拒绝(403 not_owner)
        r = await client.post("/api/shares", headers=h, json={
            "resourceType": "scenario", "resourceId": sid,
            "granteeUserId": await _uid(client, reader)})
        assert r.status_code == 403, r.text
        # promote = False(非私有空间源):端点授权拒绝
        r = await client.post(f"/api/projects/{pid}/promotions", headers=h,
                              json={"kind": "scenario", "sourceId": sid})
        assert r.status_code in (403, 422), r.text

    # 自己的行:share 位仍是 False(协作项目不开放分享),端点同拒 —— 不泄露
    # 给「位假端点放行」;拒绝码与文案指路「加为项目成员」
    maker = await role_headers(client, "rc_nw_o2", role="user")
    pid2 = await mk_normal_project("sc-rc-nw2", {"rc_nw_o2": "member"})
    await _mk_sc(client, pid2, maker, "sc-rc-nw2-mine")
    assert (await _caps(client, maker, pid2, "sc-rc-nw2-mine"))["share"] is False
    r = await client.post("/api/shares", headers=maker, json={
        "resourceType": "scenario", "resourceId": "sc-rc-nw2-mine",
        "granteeUserId": await _uid(client, reader)})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "normal_project_share_forbidden"
    sid2 = await _mk_suite(client, pid2, maker, "sc-rc-nw2-suite")
    assert (await _suite_list_caps(client, maker, pid2,
                                   sid2))["share"] is False
    r = await client.post("/api/shares", headers=maker, json={
        "resourceType": "suite", "resourceId": str(sid2),
        "granteeUserId": await _uid(client, reader)})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "normal_project_share_forbidden"

    # 发布:项目管理员 True → 200;开发者 False → 403(表 B publish = padmin)
    assert (await client.post("/api/scenarios/sc-rc-nw-a2/publish",
                              headers=padm)).status_code == 200
    r = await client.post("/api/scenarios/sc-rc-nw-m2/publish", headers=pmem)
    assert r.status_code == 403, r.text
    # 各自删除位
    for h, sid in ((padm, "sc-rc-nw-a2"), (pmem, "sc-rc-nw-m2")):
        assert (await client.delete(f"/api/scenarios/{sid}",
                                    headers=h)).status_code == 204


async def test_normal_readonly_member_edit_false_run_true(client):
    """edit=false、run=true 是合法组合(只读 + 执行):保存 403、运行放行、
    方案与导出可读、复制到我的放行、项目内复制 403(目标创建门)。"""
    E = EXPECTED["scenario"]["normal_user"]
    owner = await role_headers(client, "rc_nu_o", role="user")
    usr = await role_headers(client, "rc_nu_u", role="user")
    pid = await mk_normal_project("sc-rc-nu", {"rc_nu_o": "member",
                                            "rc_nu_u": "user"})
    await _mk_sc(client, pid, owner, "sc-rc-nu-src", steps=[_STEP])
    _check(await _caps(client, usr, pid, "sc-rc-nu-src"), E)

    draft = (await client.get("/api/scenarios/sc-rc-nu-src/draft",
                              headers=usr)).json()
    r = await client.put("/api/scenarios/sc-rc-nu-src", headers=usr, json=draft)
    assert r.status_code == 403, r.text
    assert (await client.get("/api/scenarios/sc-rc-nu-src/run-schemes",
                             headers=usr)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-rc-nu-src/copy",
                          headers=usr, json={
                              "targetProjectId": await _space(client, usr)})
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{pid}/scenarios/sc-rc-nu-src/copy",
                          headers=usr, json={"targetProjectId": pid})
    assert r.status_code == 403, r.text
    # 目标创建门(授权体系 1d:统一门 content.create 的薄壳 → behavior_forbidden)
    assert r.json()["detail"]["code"] == "behavior_forbidden"


# ══ C · 公共项目:读者只读;维护者与 Admin+ 分离 ══════════════════════

async def test_public_reader_and_maintainer_vs_admin(client):
    E = EXPECTED["scenario"]
    owner = await role_headers(client, "rc_pb_o", role="user")
    reader = await role_headers(client, "rc_pb_r", role="user")
    admin = await role_headers(client, "rc_pb_a", role="admin")
    space = await _space(client, owner)
    for sid in ("sc-rc-pb-1", "sc-rc-pb-2", "sc-rc-pb-3"):
        await _mk_sc(client, space, owner, sid)
        assert (await client.post(f"/api/scenarios/{sid}/publish",
                                  headers=owner)).status_code == 200
    pub = await _pub_pid(client, reader)

    # 读者:导出 / 复制到我的 True → 放行;其余 False → 端点授权拒绝
    _check(await _caps(client, reader, pub, "sc-rc-pb-1-public"),
           E["public_reader"])
    assert (await client.get("/api/scenarios/sc-rc-pb-1-public/draft",
                             headers=reader)).status_code == 200
    r = await client.post(
        f"/api/projects/{pub}/scenarios/sc-rc-pb-1-public/copy", headers=reader,
        json={"targetProjectId": await _space(client, reader)})
    assert r.status_code == 201, r.text
    assert (await client.put("/api/scenarios/sc-rc-pb-1-public", headers=reader,
                             json=make_draft("sc-rc-pb-1-public"))).status_code in AUTHZ_REJECTED
    r = await client.post(
        f"/api/projects/{pub}/scenarios/sc-rc-pb-1-public/execute",
        headers=reader, json={})
    assert r.status_code == 403, r.text
    # 方案 / 按方案导出 False(公共不暴露方案,产品隐藏):方案读面按表 B
    # read 对公共读者放行 —— 位 False 但端点 200,见 test_product_hidden_cells
    assert (await client.get("/api/scenarios/sc-rc-pb-1-public/run-schemes",
                             headers=reader)).status_code == 200

    # 维护者(= 发布者,副本 owner_id):下架 / 转移 True → 放行
    _check(await _caps(client, owner, pub, "sc-rc-pb-1-public"),
           E["public_maintainer"])
    assert (await client.post("/api/scenarios/sc-rc-pb-1-public/unpublish",
                              headers=owner)).status_code == 200
    r = await client.post("/api/scenarios/sc-rc-pb-2-public/transfer",
                          headers=owner,
                          json={"toUserId": await _uid(client, admin)})
    assert r.status_code == 200, r.text

    # Admin+(非成员、非维护者):位与维护者同形,下架真打放行
    _check(await _caps(client, admin, pub, "sc-rc-pb-3-public"), E["public_admin"])
    assert (await client.post("/api/scenarios/sc-rc-pb-3-public/unpublish",
                              headers=admin)).status_code == 200


async def test_public_row_without_original_unpublish_is_resource_bound(client):
    """存量迁入的无原件公共行:维护者下架位 False(无对象可删),端点 409
    (资源约束,非鉴权拒绝)。"""
    from app.models.composer_scenario import ComposerScenario

    owner = await role_headers(client, "rc_pl_o", role="user")
    reader = await role_headers(client, "rc_pl_r", role="user")
    space = await _space(client, owner)
    await _mk_sc(client, space, owner, "sc-rc-pl-src")
    pub = await _pub_pid(client, reader)
    uid = await _uid(client, owner)
    async with db_module.SessionLocal() as db:
        src = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-rc-pl-src"))).scalar_one()
        import copy as _copy

        payload = _copy.deepcopy(src.payload or {})
        payload["definition"]["scenarioId"] = "sc-rc-pl-legacy"
        payload["definition"]["meta"]["scenarioId"] = "sc-rc-pl-legacy"
        db.add(ComposerScenario(
            scenario_id="sc-rc-pl-legacy", owner_id=uid, owner_name="rc_pl_o",
            project_id=pub, payload=payload))
        await db.commit()
    _check(await _caps(client, owner, pub, "sc-rc-pl-legacy"),
           EXPECTED["scenario"]["public_maintainer_no_original"])
    r = await client.post("/api/scenarios/sc-rc-pl-legacy/unpublish",
                          headers=owner)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "public_copy_is_original"


# ══ D · 归档项目:can() 冻结(D12)+ 能力位同口径 + 恢复可操作 ════════

async def test_archived_project_freezes_delete_publish_until_restored(client):
    """用归档前本来有权的主体:归档后 delete / publish / write 明确拒绝且
    数据不变,查看 / 导出 / 复制保留;恢复 active 后可操作。"""
    owner = await role_headers(client, "rc_ar_o", role="user")
    padm = await role_headers(client, "rc_ar_a", role="user")
    mem = await role_headers(client, "rc_ar_m", role="user")
    pid = await mk_normal_project("sc-rc-ar", {"rc_ar_o": "member",
                                            "rc_ar_a": "admin",
                                            "rc_ar_m": "member"})
    await _mk_sc(client, pid, owner, "sc-rc-ar-src")
    sid = await _mk_suite(client, pid, owner, "sc-rc-ar-suite",
                          member_sids=["sc-rc-ar-src"])
    before = await _caps(client, mem, pid, "sc-rc-ar-src")
    assert before["edit"] and before["delete"]

    r = await client.post(f"/api/projects/{pid}/archive", headers=padm)
    assert r.status_code == 200, r.text

    # 非属主成员:冻结后剩余查看 / 导出 / 复制
    _check(await _caps(client, mem, pid, "sc-rc-ar-src"),
           EXPECTED["scenario"]["archived_writer"])
    # 属主本人:share 位也是 False(协作项目不开放分享,与归档无关)
    assert (await _caps(client, owner, pid, "sc-rc-ar-src"))["share"] is False
    d = (await client.get(f"/api/suites/{sid}", headers=mem)).json()
    assert d["capabilities"] == EXPECTED["suite"]["archived_writer"]
    # 明确拒绝(表 B 归档冻结:write / delete / publish)
    assert (await client.delete("/api/scenarios/sc-rc-ar-src",
                                headers=mem)).status_code == 403
    assert (await client.delete(f"/api/suites/{sid}",
                                headers=mem)).status_code == 403
    assert (await client.post("/api/scenarios/sc-rc-ar-src/publish",
                              headers=mem)).status_code == 403
    assert (await client.post(f"/api/suites/{sid}/publish",
                              headers=mem)).status_code == 403
    draft = (await client.get("/api/scenarios/sc-rc-ar-src/draft",
                              headers=mem)).json()
    assert (await client.put("/api/scenarios/sc-rc-ar-src", headers=mem,
                             json=draft)).status_code == 403
    # 数据不变
    async with db_module.SessionLocal() as db:
        assert (await db.execute(select(ComposerScenario.scenario_id).where(
            ComposerScenario.scenario_id == "sc-rc-ar-src"))).scalar_one()
        assert await db.get(Project, pid) is not None
    # 查看 / 导出 / 复制保留(套件 fork 过读闸落我的默认私有空间)
    assert (await client.get("/api/scenarios/sc-rc-ar-src/draft",
                             headers=mem)).status_code == 200
    r = await client.post(f"/api/suites/{sid}/fork", headers=mem)
    assert r.status_code == 201, r.text

    # 恢复 active:位与端点同时解冻
    assert (await client.post(f"/api/projects/{pid}/restore",
                              headers=padm)).status_code == 200
    assert (await _caps(client, mem, pid, "sc-rc-ar-src"))["delete"] is True
    assert (await client.delete("/api/scenarios/sc-rc-ar-src",
                                headers=mem)).status_code == 204


# ══ E · 运行位:真打执行 ═════════════════════════════════════════════

async def test_run_cells_real_execute(client, plate_mock: PlateMock,  # noqa: F811
                                      monkeypatch: pytest.MonkeyPatch):
    from .conftest import seed_identity_fixture

    owner = await role_headers(client, "rc_run_o", role="user")
    usr = await role_headers(client, "rc_run_u", role="user")
    reader = await role_headers(client, "rc_run_r", role="user")
    pid = await mk_normal_project("sc-rc-run", {"rc_run_o": "member",
                                             "rc_run_u": "user"})
    await _mk_sc(client, pid, owner, "sc-rc-run-src", steps=[_STEP])
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(select(User.id).where(
            User.username == "rc_run_o"))).scalar_one()
        await seed_identity_fixture(
            s, alias="svc-a-main", username="sc-rc-run-cred", password="x",
            service="svc-a", owner_id=uid)
    _patch_launch_capture(monkeypatch, [])
    for h, expected_run in ((owner, True), (usr, True)):
        assert (await _caps(client, h, pid, "sc-rc-run-src"))["run"] is expected_run
        r = await client.post(f"/api/projects/{pid}/scenarios/sc-rc-run-src/execute",
                              headers=h, json={})
        assert r.status_code == 201, r.text
    # 公共副本:run 位 False,执行能力门 403 capability_forbidden
    space = await _space(client, owner)
    await _mk_sc(client, space, owner, "sc-rc-run-pub", steps=[_STEP])
    assert (await client.post("/api/scenarios/sc-rc-run-pub/publish",
                              headers=owner)).status_code == 200
    pub = await _pub_pid(client, reader)
    assert (await _caps(client, reader, pub, "sc-rc-run-pub-public"))["run"] is False
    r = await client.post(
        f"/api/projects/{pub}/scenarios/sc-rc-run-pub-public/execute",
        headers=reader, json={})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"


# ══ F · 套件矩阵 ════════════════════════════════════════════════════

async def _suite_list_caps(client, h: dict, pid: int, sid: int) -> dict:
    r = await client.get(f"/api/projects/{pid}/suites", headers=h)
    assert r.status_code == 200, r.text
    hit = next(i for i in r.json()["items"] if i["suiteId"] == sid)
    return {**hit["capabilities"], "hasPublicCopy": hit["hasPublicCopy"]}


async def test_suite_cells_private_owner_and_normal_roles(client):
    E = EXPECTED["suite"]
    owner = await role_headers(client, "rc_su_o", role="user")
    padm = await role_headers(client, "rc_su_a", role="user")
    pmem = await role_headers(client, "rc_su_m", role="user")
    pusr = await role_headers(client, "rc_su_u", role="user")
    reader = await role_headers(client, "rc_su_r", role="user")
    space = await _space(client, owner)
    npid = await mk_normal_project("sc-rc-su", {"rc_su_o": "member",
                                             "rc_su_a": "admin",
                                             "rc_su_m": "member",
                                             "rc_su_u": "user"})
    await _mk_sc(client, space, owner, "sc-rc-su-p")
    await _mk_sc(client, space, owner, "sc-rc-su-p2")
    await _mk_sc(client, npid, owner, "sc-rc-su-n")
    # 私有:属主全开(发布前无下架位)
    psid = await _mk_suite(client, space, owner, "sc-rc-su-priv",
                           member_sids=["sc-rc-su-p"])
    r = await client.get(f"/api/suites/{psid}", headers=owner)
    assert r.json()["capabilities"] == E["private_owner"]
    got = await _suite_list_caps(client, owner, space, psid)
    _check(got, E["private_owner"])
    assert got["hasPublicCopy"] is False
    assert (await client.post("/api/scenarios/sc-rc-su-p/publish",
                              headers=owner)).status_code == 200
    assert (await client.post(f"/api/suites/{psid}/publish",
                              headers=owner)).status_code == 200
    got = await _suite_list_caps(client, owner, space, psid)
    _check(got, E["private_owner_published"])
    assert got["hasPublicCopy"] is True
    assert (await client.delete(f"/api/suites/{psid}/publish",
                                headers=owner)).status_code == 200
    r = await client.post("/api/shares", headers=owner, json={
        "resourceType": "suite", "resourceId": str(psid),
        "granteeUserId": await _uid(client, reader)})
    assert r.status_code == 201, r.text
    assert (await client.post(f"/api/projects/{npid}/promotions", headers=owner,
                              json={"kind": "suite", "sourceId": str(psid)})
            ).status_code == 201
    assert (await client.delete(f"/api/suites/{psid}",
                                headers=owner)).status_code == 204

    # 协作:admin / member / user 三角色看他人套件
    nsid = await _mk_suite(client, npid, owner, "sc-rc-su-norm",
                           member_sids=["sc-rc-su-n"])
    for h, expected in ((padm, E["normal_padmin"]), (pmem, E["normal_member"]),
                        (pusr, E["normal_user"])):
        _check(await _suite_list_caps(client, h, npid, nsid), expected)
        assert (await client.get(f"/api/suites/{nsid}",
                                 headers=h)).json()["capabilities"] == expected
    for h in (padm, pmem):
        r = await client.patch(f"/api/suites/{nsid}", headers=h,
                               json={"name": "sc-rc-su-norm-r"})
        assert r.status_code == 200, r.text
        assert r.json()["capabilities"] == E[
            "normal_padmin" if h is padm else "normal_member"]
    # 复制:读闸即复制闸,任意可读成员 → 落接收人默认私有空间
    for h in (padm, pmem, pusr):
        r = await client.post(f"/api/suites/{nsid}/fork", headers=h)
        assert r.status_code == 201, r.text
        d = (await client.get(f"/api/suites/{r.json()['suiteId']}",
                              headers=h)).json()
        async with db_module.SessionLocal() as db:
            space_id = await default_space_id(db, await _uid(client, h))
        assert d["capabilities"]["edit"] is True
        async with db_module.SessionLocal() as db:
            from app.models.suite import Suite

            assert (await db.get(Suite, r.json()["suiteId"])).project_id == space_id
    # 审计:协作项目成员的复制记 suite.project_fork
    async with db_module.SessionLocal() as db:
        actions = set((await db.execute(select(AuditLog.action).where(
            AuditLog.resource_type == "suite"))).scalars().all())
    assert "suite.project_fork" in actions
    # 分享 = 他人套件 → 403;晋升 = 非私有源 → 拒绝
    r = await client.post("/api/shares", headers=pmem, json={
        "resourceType": "suite", "resourceId": str(nsid),
        "granteeUserId": await _uid(client, reader)})
    assert r.status_code == 403, r.text
    # 下架位 False(协作原件无下架语义):端点同样 403
    assert (await client.delete(f"/api/suites/{nsid}/publish",
                                headers=padm)).status_code == 403


async def test_suite_public_cells_maintainer_unpublish(client):
    E = EXPECTED["suite"]
    owner = await role_headers(client, "rc_sp_o", role="user")
    reader = await role_headers(client, "rc_sp_r", role="user")
    space = await _space(client, owner)
    await _mk_sc(client, space, owner, "sc-rc-sp-sc")
    assert (await client.post("/api/scenarios/sc-rc-sp-sc/publish",
                              headers=owner)).status_code == 200
    psid = await _mk_suite(client, space, owner, "sc-rc-sp-suite",
                           member_sids=["sc-rc-sp-sc"])
    r = await client.post(f"/api/suites/{psid}/publish", headers=owner)
    assert r.status_code == 200, r.text
    pub_sid = r.json()["suiteId"]
    pub = await _pub_pid(client, reader)

    assert r.json()["capabilities"] == E["public_maintainer"]
    _check(await _suite_list_caps(client, reader, pub, pub_sid),
           E["public_reader"])
    r = await client.post(f"/api/suites/{pub_sid}/fork", headers=reader)
    assert r.status_code == 201, r.text
    # 运行位 False(不变量 7:公共不可执行):运行闸按读闸同款 404
    assert (await client.post(f"/api/suites/{pub_sid}/run",
                              headers=reader)).status_code in AUTHZ_REJECTED
    assert (await client.delete(f"/api/suites/{pub_sid}/publish",
                                headers=owner)).status_code == 200


# ══ G · 反向三类 ════════════════════════════════════════════════════

async def test_unpublish_takes_the_publish_right_on_originals(client):
    """D3(授权体系 1d):下架权 = 发布权。协作项目的原件,开发者发不了、
    也下架不了,位与端点一致 —— 此前位恒 False(类型开关)而端点按 write
    对开发者放行,是登记在「产品隐藏」里的倒挂。套件同形,且此前普通项目
    的套件原件根本走不到下架(直接 403「无下架语义」),与场景不一致。"""
    padm = await role_headers(client, "rc_d3_a", role="user")
    dev = await role_headers(client, "rc_d3_m", role="user")
    maker = await role_headers(client, "rc_d3_o", role="user")
    pid = await mk_normal_project("sc-rc-d3", {"rc_d3_o": "member",
                                               "rc_d3_m": "member",
                                               "rc_d3_a": "admin"})
    await _mk_sc(client, pid, maker, "sc-rc-d3-n")
    sid = await _mk_suite(client, pid, maker, "sc-rc-d3-suite",
                          member_sids=["sc-rc-d3-n"])
    # 开发者:发布与下架都拒,两位都是 False
    assert (await client.post("/api/scenarios/sc-rc-d3-n/publish",
                              headers=dev)).status_code in AUTHZ_REJECTED
    assert (await client.post("/api/scenarios/sc-rc-d3-n/unpublish",
                              headers=dev)).status_code in AUTHZ_REJECTED
    assert (await client.delete(f"/api/suites/{sid}/publish",
                                headers=dev)).status_code in AUTHZ_REJECTED
    sc_caps = (await _caps(client, dev, pid, "sc-rc-d3-n"))
    assert sc_caps["publish"] is False and sc_caps["unpublish"] is False
    # 项目管理员:发布 → 下架位翻 True → 端点放行
    assert (await client.post("/api/scenarios/sc-rc-d3-n/publish",
                              headers=padm)).status_code == 200
    assert (await _caps(client, padm, pid,
                        "sc-rc-d3-n"))["unpublish"] is True
    # 已有公共副本之后,开发者的下架位仍是 False(位不按 write 给),端点也拒
    assert (await _caps(client, dev, pid,
                        "sc-rc-d3-n"))["unpublish"] is False
    assert (await client.post("/api/scenarios/sc-rc-d3-n/unpublish",
                              headers=dev)).status_code in AUTHZ_REJECTED
    assert (await client.post(f"/api/suites/{sid}/publish",
                              headers=padm)).status_code == 200
    # 套件:项目管理员可经原件下架(此前 403「无下架语义」);开发者仍拒
    assert (await client.delete(f"/api/suites/{sid}/publish",
                                headers=dev)).status_code in AUTHZ_REJECTED
    r = await client.delete(f"/api/suites/{sid}/publish", headers=padm)
    assert r.status_code == 200, r.text
    # 场景下架后位回 False(没有公共副本了)
    assert (await client.post("/api/scenarios/sc-rc-d3-n/unpublish",
                              headers=padm)).status_code == 200
    assert (await _caps(client, padm, pid,
                        "sc-rc-d3-n"))["unpublish"] is False


async def test_public_copy_is_not_edited_in_place(client):
    """授权拒绝:公共副本不就地改 —— 维护者(= 发布者)的 edit 位 False(类型
    开关),写端点同样拒绝(表 B write 不含维护者)。方案与数据集的写闸是
    父场景的 write,随之同拒;场景集的改名、成员编排、整表编排走同一道
    写闸。公共副本由原件重新发布来更新。此前这一格是「位假端点放行」。"""
    owner = await role_headers(client, "rc_ph_o", role="user")
    space = await _space(client, owner)
    await _mk_sc(client, space, owner, "sc-rc-ph-p")
    psid = await _mk_suite(client, space, owner, "sc-rc-ph-suite",
                           member_sids=["sc-rc-ph-p"])
    assert (await client.post("/api/scenarios/sc-rc-ph-p/publish",
                              headers=owner)).status_code == 200
    assert (await client.post(f"/api/suites/{psid}/publish",
                              headers=owner)).status_code == 200
    pub = await _pub_pid(client, owner)
    copy = "sc-rc-ph-p-public"
    caps = await _caps(client, owner, pub, copy)
    assert caps["edit"] is False and caps["delete"] is False
    draft = (await client.get(f"/api/scenarios/{copy}/draft",
                              headers=owner)).json()
    r = await client.put(f"/api/scenarios/{copy}", headers=owner, json=draft)
    assert r.status_code in AUTHZ_REJECTED, r.text
    # 场景集:改名与成员编排同拒
    pub_sid = (await client.get(f"/api/projects/{pub}/suites", headers=owner)
               ).json()["items"][0]["suiteId"]
    r = await client.patch(f"/api/suites/{pub_sid}", headers=owner,
                           json={"name": "rc-ph-renamed"})
    assert r.status_code in AUTHZ_REJECTED, r.text
    r = await client.post(f"/api/suites/{pub_sid}/members", headers=owner,
                          json={"scenarioIds": [copy]})
    assert r.status_code in AUTHZ_REJECTED, r.text
    # 原件那一侧不受影响:维护者照常改原件、重新发布
    draft = (await client.get("/api/scenarios/sc-rc-ph-p/draft",
                              headers=owner)).json()
    assert (await client.put("/api/scenarios/sc-rc-ph-p", headers=owner,
                             json=draft)).status_code == 200
    assert (await client.post("/api/scenarios/sc-rc-ph-p/publish",
                              headers=owner)).status_code == 200


async def test_public_copy_delete_by_maintainer_still_allows(client):
    """产品隐藏(剩下的一格):维护者删除公共副本 —— 位 False(公共库只读,
    菜单给的是「下架公共版」),端点按表 B delete 放行,与下架同效;无原件
    的存量公共行只有这一条移除路径。"""
    owner = await role_headers(client, "rc_ph_d", role="user")
    space = await _space(client, owner)
    await _mk_sc(client, space, owner, "sc-rc-ph-d")
    assert (await client.post("/api/scenarios/sc-rc-ph-d/publish",
                              headers=owner)).status_code == 200
    caps = await _caps(client, owner, await _pub_pid(client, owner),
                       "sc-rc-ph-d-public")
    assert caps["delete"] is False
    assert (await client.delete("/api/scenarios/sc-rc-ph-d-public",
                                headers=owner)).status_code == 204


async def test_resource_constraints_are_not_authorization(client):
    """资源约束:授权为真,对象态不满足 → 409 / 422(能力位不因此翻 False)。"""
    owner = await role_headers(client, "rc_rs_o", role="user")
    space = await _space(client, owner)
    # 空套件:copy / publish 位按授权为 True,fork 与发布被对象态拦
    empty = await _mk_suite(client, space, owner, "sc-rc-rs-empty")
    caps = (await client.get(f"/api/suites/{empty}", headers=owner)).json()
    assert caps["capabilities"]["copy"] is True
    assert caps["capabilities"]["publish"] is True
    r = await client.post(f"/api/suites/{empty}/fork", headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "suite_empty"
    # 草稿套件(画布拖入创建):发布 / 分享 409 suite_is_draft
    r = await client.post("/api/suites", headers=owner, json={})
    assert r.status_code == 201, r.text
    draft_sid = r.json()["suiteId"]
    assert r.json()["isDraft"] is True
    assert r.json()["capabilities"]["publish"] is True
    assert r.json()["capabilities"]["share"] is True
    r = await client.post(f"/api/suites/{draft_sid}/publish", headers=owner)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "suite_is_draft"
    r = await client.post("/api/shares", headers=owner, json={
        "resourceType": "suite", "resourceId": str(draft_sid),
        "granteeUserId": await _uid(client, owner)})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "suite_is_draft"
    # 成员场景未发布的套件:发布 422 suite_member_not_public
    await _mk_sc(client, space, owner, "sc-rc-rs-sc")
    full = await _mk_suite(client, space, owner, "sc-rc-rs-full",
                           member_sids=["sc-rc-rs-sc"])
    r = await client.post(f"/api/suites/{full}/publish", headers=owner)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "suite_member_not_public"

