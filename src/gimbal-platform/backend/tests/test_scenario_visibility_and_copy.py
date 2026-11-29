"""P1 收紧 + 能力移植测试:visibility 隔离、发布/下架、深拷贝、
stars 清理、runs stepTo(injectCredentials 已随 RunRequest 收敛退役)。

首注册用户会被 bootstrap 为 admin,因此需要"普通成员"的测试都先
注册一个一次性 admin,再注册真正的成员。
"""
from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient

from .helpers import make_draft as _draft
from .helpers import register_and_login as _register_and_login
from .test_scenario_composer_plate_integration import (
    PlateMock,
    plate_mock,  # noqa: F401  pytest fixture re-export
)


async def _member(
    client: AsyncClient, username: str, password: str = "memberpass123"
) -> dict[str, str]:
    """注册一个普通成员(先注册一次性 admin 吃掉 bootstrap)。"""
    await _register_and_login(client, "admin0", "admin0pass123")
    return await _register_and_login(client, username, password)




async def _seed_ds(
    client: AsyncClient, headers: dict, *, scenario_id: str = "sc-test"
) -> None:
    r = await client.post(
        f"/api/scenarios/{scenario_id}/data-sets",
        headers=headers,
        json={"name": "ds", "rows": [{"qty": 1}]},
    )
    assert r.status_code == 201, r.text


# ── visibility 隔离 ────────────────────────────────────────────────
async def test_private_scenario_hidden_from_other_member(client: AsyncClient) -> None:
    bob = await _member(client, "bob")
    carol = await _register_and_login(client, "carol", "carolpass123")
    # bob(普通成员)建私有场景
    r = await client.post("/api/scenarios", headers=bob, json=_draft())
    assert r.status_code == 201
    assert r.json()["visibility"] == "private"

    # carol 列表看不到
    r = await client.get("/api/scenarios", headers=carol)
    ids = {s["meta"]["scenarioId"] for s in r.json()["items"]}
    assert "sc-test" not in ids
    # carol 详情 / draft 404(不泄露存在性)
    assert (
        await client.get("/api/scenarios/sc-test", headers=carol)
    ).status_code == 404
    assert (
        await client.get("/api/scenarios/sc-test/draft", headers=carol)
    ).status_code == 404
    # carol 不能 star 私有场景
    r = await client.post(
        "/api/scenarios/sc-test/star", headers=carol, json={"starred": True}
    )
    assert r.status_code == 404
    # bob 自己可见
    assert (
        await client.get("/api/scenarios/sc-test", headers=bob)
    ).status_code == 200


async def test_datasets_follow_scenario_visibility(client: AsyncClient) -> None:
    bob = await _member(client, "bob")
    carol = await _register_and_login(client, "carol", "carolpass123")
    await client.post(
        "/api/scenarios", headers=bob, json=_draft(vars_map={"qty": 1})
    )
    await _seed_ds(client, bob)

    # carol 列不出 bob 场景下的数据集;详情 404
    r = await client.get("/api/data-sets?scenarioId=sc-test", headers=carol)
    assert r.json() == []
    # bob 自己正常
    r = await client.get("/api/data-sets?scenarioId=sc-test", headers=bob)
    assert len(r.json()) == 1


# ── 发布 / 下架 ───────────────────────────────────────────────────
async def test_publish_unpublish_cycle(client: AsyncClient) -> None:
    bob = await _member(client, "bob")
    carol = await _register_and_login(client, "carol", "carolpass123")
    await client.post("/api/scenarios", headers=bob, json=_draft())

    # 非属主不能发布(他人私有先 404,不泄露存在性 —— authz W3)
    r = await client.post("/api/scenarios/sc-test/publish", headers=carol)
    assert r.status_code == 404

    # 属主发布(S1.3 = 复制)→ carol 可见的是公共副本
    r = await client.post("/api/scenarios/sc-test/publish", headers=bob)
    assert r.status_code == 200
    assert r.json()["visibility"] == "public"
    assert r.json()["meta"]["scenarioId"] == "sc-test-public"
    assert (
        await client.get("/api/scenarios/sc-test-public", headers=carol)
    ).status_code == 200
    # visibility 过滤参数:public 桶里是副本
    r = await client.get("/api/scenarios?visibility=public", headers=carol)
    assert "sc-test-public" in {
        s["meta"]["scenarioId"] for s in r.json()["items"]}

    # 下架(在原件上)→ 副本删除,carol 再次 404
    r = await client.post("/api/scenarios/sc-test/unpublish", headers=bob)
    assert r.status_code == 200
    assert r.json()["visibility"] == "private"
    assert (
        await client.get("/api/scenarios/sc-test-public", headers=carol)
    ).status_code == 404


# ── 深拷贝 ────────────────────────────────────────────────────────
async def test_copy_deep_copies_scenario_datasets(client: AsyncClient) -> None:
    bob = await _member(client, "bob")
    carol = await _register_and_login(client, "carol", "carolpass123")
    await client.post(
        "/api/scenarios",
        headers=bob,
        json=_draft(steps=[{"id": "s1"}, {"id": "s2"}], vars_map={"qty": 1}),
    )
    await _seed_ds(client, bob)

    # 私有场景不可被复制(切片 12:全局 POST /copy 路由已退役 ——
    # 无所属项目可走的项目路径,同样 404 不泄露)
    r = await client.post("/api/scenarios/sc-test/copy", headers=carol)
    assert r.status_code == 404

    await client.post("/api/scenarios/sc-test/publish", headers=bob)
    # S1.3:公共读面 = 副本;carol 复制的是副本 —— D5 项目路径复制,
    # 目标 = carol 默认私有空间(复制到我的)
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select as sa_select

    from tests.helpers import default_space_id, scenario_project_id

    async with db_module.SessionLocal() as s:
        carol_uid = (await s.execute(sa_select(User.id).where(
            User.username == "carol"))).scalar_one()
        target = await default_space_id(s, carol_uid)
        src_pid = await scenario_project_id(s, "sc-test-public")
    r = await client.post(
        f"/api/projects/{src_pid}/scenarios/sc-test-public/copy",
        headers=carol, json={"targetProjectId": target})
    assert r.status_code == 201, r.text
    body = r.json()
    new_sid = body["meta"]["scenarioId"]
    assert new_sid.startswith("sc-test-public-copy-")
    assert new_sid != "sc-test"
    assert body["meta"]["owner"] == "carol"
    assert body["visibility"] == "private"
    assert body["stepCount"] == 2
    assert body["dataSetCount"] == 1

    # 拷贝出的数据集归属 carol,可列出
    r = await client.get(f"/api/data-sets?scenarioId={new_sid}", headers=carol)
    dss = r.json()
    assert len(dss) == 1
    assert dss[0]["datasetId"].startswith("ds-001-copy-")
    # carol 是拷贝场景的属主(owner_id),可以改名
    r = await client.put(
        f"/api/scenarios/{new_sid}",
        headers=carol,
        json=_draft(scenario_id=new_sid, steps=[{"id": "s1"}], name="renamed"),
    )
    assert r.status_code == 200


# ── stars 孤儿清理 ────────────────────────────────────────────────
async def test_delete_scenario_clears_stars(client: AsyncClient) -> None:
    bob = await _member(client, "bob")
    carol = await _register_and_login(client, "carol", "carolpass123")
    await client.post("/api/scenarios", headers=bob, json=_draft())
    await client.post("/api/scenarios/sc-test/publish", headers=bob)
    # S1.3:公共读面 = 副本;星标打到副本上
    r = await client.post(
        "/api/scenarios/sc-test-public/star", headers=carol,
        json={"starred": True})
    assert r.status_code == 204

    # carol 删不了副本(非维护者);bob 删副本 → user_stars 不应残留
    # 孤儿行(CASCADE 接管,M6-2)
    r = await client.delete("/api/scenarios/sc-test-public", headers=carol)
    assert r.status_code in (403, 404)
    r = await client.delete("/api/scenarios/sc-test-public", headers=bob)
    assert r.status_code == 204
    from app.core import db as _db
    from app.models.permission import UserStar
    from sqlalchemy import select as _select

    async with _db.SessionLocal() as _s:
        orphan = (await _s.execute(
            _select(UserStar).where(
                UserStar.scenario_id == "sc-test-public")
        )).scalar_one_or_none()
    assert orphan is None


# ── runs:stepTo(V1 能力移植)──────────────────────────────────────
async def test_run_step_to_out_of_range_409(
    client: AsyncClient, plate_mock: PlateMock
) -> None:
    bob = await _member(client, "bob")
    await client.post(
        "/api/scenarios",
        headers=bob,
        json=_draft(steps=[{"id": "s1"}, {"id": "s2"}], vars_map={"qty": 1}),
    )
    await _seed_ds(client, bob)

    r = await client.post(
        "/api/runs",
        headers=bob,
        json={
            "scenarioId": "sc-test",
            "dataSetIds": ["ds-001"],
            "runOptions": {"step_to": 5},
        },
    )
    assert r.status_code == 409
    assert "step_to_out_of_range" in r.text


async def test_run_step_to_passes_halt_at(
    client: AsyncClient,
    plate_mock: PlateMock,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """stepTo=1(0-based 含端点)→ gimbal launch 透传 --step-to(step_to=1)。"""
    bob = await _member(client, "bob")
    await client.post(
        "/api/scenarios",
        headers=bob,
        json=_draft(steps=[{"id": "s1"}, {"id": "s2"}], vars_map={"qty": 1}),
    )
    await _seed_ds(client, bob)

    from app.services.gimbal_launcher import LaunchResult  # B6③ 清漏:旧 gl 别名已删

    from tests import _fake_engine as fe  # B6③:假引擎缝(legacy 链退役)

    calls: list[dict] = []

    async def _capture(case_path, **kw: object):
        calls.append(kw)
        return LaunchResult(launch_status="ok", exit_code=0,
                            total=1, passed=1)

    monkeypatch.setattr(fe, "launch", _capture)

    r = await client.post(
        "/api/runs",
        headers=bob,
        json={
            "scenarioId": "sc-test",
            "dataSetIds": ["ds-001"],
            "runOptions": {"step_to": 1},
        },
    )
    assert r.status_code == 201

    for _ in range(50):
        if len(calls) >= 1:
            break
        await asyncio.sleep(0.05)
    assert len(calls) == 1
    assert calls[0].get("step_to") == 1


# ── F2(2026-09-23 批次):另存为自定义名 + 重名软校验 ───────────────
async def test_save_as_custom_name_and_conflict_409(client: AsyncClient) -> None:
    """另存为带 name:无重名直接生效;重名 409 + 计数后缀 suggestion;
    缺省 body 沿用 (副本) 后缀(向后兼容)。

    切片 12(D5):复制走项目路径 —— 源在 bob 默认私有空间,
    srcPid = target = 该空间(复制到我的);重名软校验 = 目标项目域。"""
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select as sa_select

    from tests.helpers import default_space_id

    bob = await _member(client, "bob")
    await client.post("/api/scenarios", headers=bob, json=_draft())

    async with db_module.SessionLocal() as s:
        bob_uid = (await s.execute(sa_select(User.id).where(
            User.username == "bob"))).scalar_one()
        space = await default_space_id(s, bob_uid)
    _copy = f"/api/projects/{space}/scenarios/sc-test/copy"

    r = await client.post(
        _copy, headers=bob,
        json={"name": "另存一号", "targetProjectId": space})
    assert r.status_code == 201, r.text
    assert r.json()["meta"]["name"] == "另存一号"

    r = await client.post(
        _copy, headers=bob,
        json={"name": "另存一号", "targetProjectId": space})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "name_taken"
    assert r.json()["detail"]["suggestion"] == "另存一号 (2)"

    # 按 suggestion 重发成功;再撞同名 → (3)
    r = await client.post(
        _copy, headers=bob,
        json={"name": "另存一号 (2)", "targetProjectId": space})
    assert r.status_code == 201, r.text
    r = await client.post(
        _copy, headers=bob,
        json={"name": "另存一号", "targetProjectId": space})
    assert r.status_code == 409
    assert r.json()["detail"]["suggestion"] == "另存一号 (3)"

    # 缺省 body(仍须显式 target):旧「复制到我的」命名行为不变
    r = await client.post(
        _copy, headers=bob, json={"targetProjectId": space})
    assert r.status_code == 201, r.text
    assert r.json()["meta"]["name"] == "Test (副本)"


async def test_resolve_name_conflict_truncates_to_64(
    client: AsyncClient,
) -> None:
    """name 上限 64:拼后缀前先截断基名(ScenarioMeta max_length)。

    必须挂 client 夹具:SessionLocal 的每测试覆盖由它驱动,不挂会
    直连 .env 的常驻库(隔离漏洞,2026-09-23 全量跑发现)。
    """
    from app.core import db as db_module
    from app.models import ComposerScenario
    from app.services import scenario_store

    from .helpers import ensure_fk_users

    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
        long_name = "x" * 64
        from tests.helpers import default_space_id

        s.add(ComposerScenario(
            scenario_id="sc-long-name", owner_id=1, owner_name="垫底",
            project_id=await default_space_id(s, 1),
            payload={"definition": {"meta": {"name": long_name}}}))

        # 生成列 name 由 payload 派生;flush 后才可查询
        await s.flush()
        resolved, taken = await scenario_store.resolve_name_conflict(s, 1, long_name)
        assert taken is True
        assert len(resolved) == 64
        assert resolved == "x" * 60 + " (2)"
        await s.rollback()


async def test_resolve_name_conflict_clamps_base_even_without_conflict(
    client: AsyncClient,
) -> None:
    """不撞名也钳基名:源场景 name 为空时调用方以 scenario_id 兜底
    (最长 128),超 ScenarioMeta.name 64 上限会在 meta 校验变成一个
    不好理解的 422(2026-09-23 评审修补)。同上:必须挂 client 夹具。
    """
    from app.core import db as db_module
    from app.services import scenario_store

    from .helpers import ensure_fk_users

    async with db_module.SessionLocal() as s:
        await ensure_fk_users(s, 1)
        resolved, taken = await scenario_store.resolve_name_conflict(
            s, 1, "sc-" + "y" * 125)   # 128 字符的 scenario_id 兜底名
        assert taken is False          # 没撞名,不加计数后缀
        assert len(resolved) == 64     # 但基名被钳到上限
        await s.rollback()


# ── 浏览镜头 scope(《Suite成员层、引用分享与浏览镜头-设计方案》§5.1)──
async def test_scope_mine_admin_default_lens(client: AsyncClient) -> None:
    """admin 与普通用户同镜头(authz W3:私有区收窄):默认(all)不含
    他人 private,scope=mine 只见自己创建的。

    首注册用户 bootstrap 为 admin:直接用它当 admin,再注册一个普通
    成员建私有场景。
    """
    admin = await _register_and_login(client, "lensadmin", "lensadminpass123")
    member = await _register_and_login(client, "lensbob", "lensbobpass123")
    r = await client.post(
        "/api/scenarios", headers=member, json=_draft("sc-lens-bob"))
    assert r.status_code == 201, r.text

    def ids(resp) -> set:
        return {s["meta"]["scenarioId"] for s in resp.json()["items"]}

    # 默认(all):admin 与普通用户同镜头(authz W3 收窄)—— 他人
    # private 不可见,只剩公共 + 自己的 + 被引用的
    r = await client.get("/api/scenarios", headers=admin)
    assert "sc-lens-bob" not in ids(r)
    # scope=mine:admin 只看自己创建的,他人的 private 不再涌入
    r = await client.get("/api/scenarios", headers=admin, params={"scope": "mine"})
    assert "sc-lens-bob" not in ids(r)


async def test_scope_mine_includes_own_public(client: AsyncClient) -> None:
    """mine = 自己创建的全部(含已发布)——修复「发布后从我的页消失」。"""
    await _register_and_login(client, "admin1", "admin1pass123")  # 吃掉 bootstrap
    bob = await _member(client, "lenscarol")
    r = await client.post(
        "/api/scenarios", headers=bob, json=_draft("sc-lens-mine"))
    assert r.status_code == 201, r.text
    r = await client.post("/api/scenarios/sc-lens-mine/publish", headers=bob)
    assert r.status_code == 200, r.text

    def ids(resp) -> set:
        return {s["meta"]["scenarioId"] for s in resp.json()["items"]}

    # 自己 scope=mine 仍能看到已发布的自己场景
    r = await client.get("/api/scenarios", headers=bob, params={"scope": "mine"})
    assert "sc-lens-mine" in ids(r)
    # 他人 scope=mine 看不到(不是他创建的)
    dave = await _register_and_login(client, "lensdave", "lensdavepass123")
    r = await client.get("/api/scenarios", headers=dave, params={"scope": "mine"})
    assert "sc-lens-mine" not in ids(r)
    # 他人默认(all)能看到的是公共副本(S1.3)
    r = await client.get("/api/scenarios", headers=dave)
    assert "sc-lens-mine-public" in ids(r)
    assert "sc-lens-mine" not in ids(r)


async def test_scope_not_stacked_on_public_visibility(client: AsyncClient) -> None:
    """visibility=public 是公共页专用口径,scope 不叠加——行为不变。"""
    await _register_and_login(client, "admin2", "admin2pass123")
    bob = await _member(client, "lenserin")
    r = await client.post(
        "/api/scenarios", headers=bob, json=_draft("sc-lens-pub"))
    assert r.status_code == 201, r.text
    r = await client.post("/api/scenarios/sc-lens-pub/publish", headers=bob)
    assert r.status_code == 200, r.text

    dave = await _register_and_login(client, "lensfrank", "lensfrankpass123")
    # 公共页(visibility=public)即使带了 scope=mine 也按公共口径返回
    r = await client.get(
        "/api/scenarios", headers=dave,
        params={"visibility": "public", "scope": "mine"})
    ids = {s["meta"]["scenarioId"] for s in r.json()["items"]}
    assert "sc-lens-pub-public" in ids   # S1.3:公共页 = 公共副本


async def test_facets_scope_mine(client: AsyncClient) -> None:
    """facets 与 list 同口径:mine 只统计自己创建的。"""
    await _register_and_login(client, "admin3", "admin3pass123")
    bob = await _member(client, "lensgina")
    r = await client.post(
        "/api/scenarios", headers=bob,
        json=_draft("sc-lens-facet", module="lensmod"))
    assert r.status_code == 201, r.text

    dave = await _register_and_login(client, "lenshank", "lenshankpass123")

    def mods(resp) -> set:
        return {m["value"] for m in resp.json()["modules"]}

    # dave 默认 facets 看不到 bob private 场景的 module(可见性不变量)
    r = await client.get("/api/scenarios/facets", headers=dave)
    assert "lensmod" not in mods(r)
    # bob 自己的 mine / all 都统计得到(自己的 private)
    r = await client.get(
        "/api/scenarios/facets", headers=bob, params={"scope": "mine"})
    assert "lensmod" in mods(r)
    r = await client.get("/api/scenarios/facets", headers=bob)
    assert "lensmod" in mods(r)
