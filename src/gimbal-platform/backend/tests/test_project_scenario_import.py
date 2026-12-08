"""项目内导入(D5,DP-08 一期):``POST /projects/{id}/scenarios/import(/precheck)``。

§9 R3 / §8:导入入口显式指定归属 —— 目标 = 路径项目,三 kind 创建门与
手工新建同一实现(``resolve_content_target``):公共 422 / 私有空间非属主
404 / 协作只读成员 403 / 归档 409;拒绝在任何 plate 调用与本地写之前,
不落场景行、不建别名。预检 = 读门(纯读分析)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.permission import AuditLog
from sqlalchemy import select

from .helpers import make_draft, mk_normal_project, role_headers
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from .test_scenario_import_pipeline import _bundle, _mock_faces, _seed_env

_MAPPINGS = [{"serviceKey": "fin-service", "decision": "reuse"}]


async def _import(client, pid: int, h: dict, sid: str = "sc-pimp-1"):
    return await client.post(f"/api/projects/{pid}/scenarios/import",
                             headers=h, json={"bundle": _bundle(sid),
                                              "mappings": _MAPPINGS})


async def _landed_project(sid: str) -> int | None:
    async with db_module.SessionLocal() as db:
        return (await db.execute(select(ComposerScenario.project_id).where(
            ComposerScenario.scenario_id == sid))).scalar_one_or_none()


async def test_import_lands_in_path_project(client, plate_mock: PlateMock):  # noqa: F811
    _mock_faces(plate_mock)
    await _seed_env()
    adm = await role_headers(client, "pimp_a", role="user")
    pid = await mk_normal_project("pimp-n", {"pimp_a": "admin"})
    r = await client.post(f"/api/projects/{pid}/scenarios/import/precheck",
                          headers=adm, json={"bundle": _bundle()})
    assert r.status_code == 200 and r.json()["blocking"] is False, r.text
    r = await _import(client, pid, adm)
    assert r.status_code == 201, r.text
    assert r.json()["scenarioId"] == "sc-pimp-1"
    assert await _landed_project("sc-pimp-1") == pid
    # 项目镜头列表可见,带能力位
    r = await client.get(f"/api/projects/{pid}/scenarios", headers=adm)
    hit = r.json()["items"][0]
    assert hit["meta"]["scenarioId"] == "sc-pimp-1"
    assert hit["capabilities"]["edit"] is True
    # 路径写明默认私有空间 → 落该空间(落库目标只来自路径)
    from .helpers import default_space_id

    uid = (await client.get("/api/auth/me", headers=adm)).json()["user"]["id"]
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)
    r = await _import(client, space, adm, "sc-pimp-2")
    assert r.status_code == 201, r.text
    assert await _landed_project("sc-pimp-2") == space
    # 全局 /api/scenarios/import(/precheck) 不再注册:404 = 无此路由;
    # 405 = 被 /scenarios/{scenario_id} 接住但方法不匹配
    r = await client.post("/api/scenarios/import", headers=adm, json={
        "bundle": _bundle("sc-pimp-retired"), "mappings": _MAPPINGS})
    assert r.status_code in (404, 405), r.text
    r = await client.post("/api/scenarios/import/precheck", headers=adm,
                          json={"bundle": _bundle("sc-pimp-retired")})
    assert r.status_code in (404, 405), r.text


async def test_import_gates_three_kinds_and_lifecycle(client, plate_mock: PlateMock):  # noqa: F811
    _mock_faces(plate_mock)
    await _seed_env()
    padm = await role_headers(client, "pimp_g_a", role="user")
    pusr = await role_headers(client, "pimp_g_u", role="user")
    outsider = await role_headers(client, "pimp_g_x", role="user")
    pid = await mk_normal_project("pimp-g", {"pimp_g_a": "admin",
                                             "pimp_g_u": "user"})
    pub = next(int(p["id"]) for p in
               (await client.get("/api/projects", headers=outsider)).json()
               if p["kind"] == "public")

    async def denied(res, status: int, code: str) -> None:
        assert res.status_code == status, res.text
        assert res.json()["detail"]["code"] == code

    # 公共项目:内容进公共项目只有发布一条路
    await denied(await _import(client, pub, padm, "sc-pimp-pub"),
                 422, "public_project_create_forbidden")
    # 协作只读成员:可见但无写权(授权体系切片 1d:项目路径的门读表 C
    # content.create → 403 behavior_forbidden,与手工新建同门)
    await denied(await _import(client, pid, pusr, "sc-pimp-ro"),
                 403, "behavior_forbidden")
    # 非成员:404 不泄露存在性
    await denied(await _import(client, pid, outsider, "sc-pimp-nm"), 404,
                 "not_found")
    # 归档:409 project_not_active
    assert (await client.post(f"/api/projects/{pid}/archive",
                              headers=padm)).status_code == 200
    await denied(await _import(client, pid, padm, "sc-pimp-arch"),
                 409, "project_not_active")
    # 他人私有空间:404;自己的额外私有空间:201 落该空间
    r = await client.post("/api/projects", headers=padm,
                          json={"name": "pimp-extra", "kind": "private"})
    extra = r.json()["id"]
    await denied(await _import(client, extra, outsider, "sc-pimp-priv"),
                 404, "not_found")
    assert (await _import(client, extra, padm, "sc-pimp-extra")).status_code == 201
    assert await _landed_project("sc-pimp-extra") == extra
    # 拒绝面零落地:无场景行、无别名审计(创建门在 plate / 本地写之前)
    async with db_module.SessionLocal() as db:
        for sid in ("sc-pimp-pub", "sc-pimp-ro", "sc-pimp-nm",
                    "sc-pimp-arch", "sc-pimp-priv"):
            assert (await db.execute(select(ComposerScenario).where(
                ComposerScenario.scenario_id == sid))).scalar_one_or_none() is None
        assert (await db.execute(select(AuditLog).where(
            AuditLog.action == "alias.write"))).scalars().all() == []


async def test_import_precheck_read_gate(client, plate_mock: PlateMock):  # noqa: F811
    """预检走读门:只读成员可预检(分析纯读),非成员 404。"""
    _mock_faces(plate_mock)
    usr = await role_headers(client, "pimp_pk_u", role="user")
    outsider = await role_headers(client, "pimp_pk_x", role="user")
    pid = await mk_normal_project("pimp-pk", {"pimp_pk_u": "user"})
    r = await client.post(f"/api/projects/{pid}/scenarios/import/precheck",
                          headers=usr, json={"bundle": _bundle()})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/projects/{pid}/scenarios/import/precheck",
                          headers=outsider, json={"bundle": _bundle()})
    assert r.status_code == 404, r.text


async def test_project_import_route_does_not_shadow_scenario_routes(client):
    """路由共存:``/scenarios/import`` 不与 ``/scenarios/{id}/(copy|execute)``
    撞段;``import`` 作为 scenarioId 的 copy 走 404(源不存在)。"""
    adm = await role_headers(client, "pimp_r_a", role="user")
    pid = await mk_normal_project("pimp-r", {"pimp_r_a": "admin"})
    assert (await client.post(
        f"/api/projects/{pid}/scenarios/import/copy", headers=adm,
        json={"targetProjectId": pid})).status_code == 404
    assert (await client.post(
        f"/api/projects/{pid}/scenarios", headers=adm,
        json=make_draft("sc-pimp-r"))).status_code == 201
