"""读时写库(实现评审 2026-12-04,P2):GET …/run-schemes 的默认方案自愈。

自愈(scheme_store.ensure_default_scheme)只对可写主体做,与同文件的
_require_owner 同一道写闸:归档项目与公共副本的只读读者不再因一次 GET
而在库里多出一行;可写主体在 active 项目上的既有自愈行为不变。
"""
from sqlalchemy import delete, func, select, update

from .helpers import make_draft
from .test_authz_s11_projects import _mk_project, _move_scenario_to_project
from .test_scenario_visibility_and_copy import _member


async def _drop_default_scheme(sid: str) -> None:
    """布景:制造「迁移/钩子漏网的存量场景」—— 把默认方案行删掉。"""
    from app.core import db as db_module
    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as db:
        await db.execute(delete(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid,
            ComposerRunScheme.is_default.is_(True)))
        await db.commit()


async def _scheme_rows(sid: str) -> int:
    from app.core import db as db_module
    from app.models.composer_run_scheme import ComposerRunScheme

    async with db_module.SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(
            ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid))).scalar_one()


async def test_get_run_schemes_no_self_heal_on_archived_project(client):
    from app.core import db as db_module
    from app.models.project import Project

    h = await _member(client, "rsw_arch")
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-rsw-arch"))
    assert r.status_code in (200, 201), r.text
    pid = await _mk_project("rsw-proj-arch", members={"rsw_arch": "admin"})
    await _move_scenario_to_project("sc-rsw-arch", pid)
    await _drop_default_scheme("sc-rsw-arch")
    assert await _scheme_rows("sc-rsw-arch") == 0
    async with db_module.SessionLocal() as db:
        await db.execute(update(Project).where(Project.id == pid)
                         .values(status="archived"))
        await db.commit()

    # 成员仍可读(读不冻结);但这一次读不得落库
    r = await client.get("/api/scenarios/sc-rsw-arch/run-schemes", headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == []
    assert await _scheme_rows("sc-rsw-arch") == 0


async def test_get_run_schemes_no_self_heal_for_public_reader(client):
    h = await _member(client, "rsw_pub_owner")
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-rsw-pub"))
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/scenarios/sc-rsw-pub/publish", headers=h)
    assert r.status_code == 200, r.text
    copy = "sc-rsw-pub-public"
    await _drop_default_scheme(copy)
    assert await _scheme_rows(copy) == 0

    h_stranger = await _member(client, "rsw_pub_reader")
    r = await client.get(f"/api/scenarios/{copy}/run-schemes",
                         headers=h_stranger)
    assert r.status_code == 200, r.text
    assert r.json() == []
    assert await _scheme_rows(copy) == 0


async def test_get_run_schemes_self_heals_for_writer_in_active_project(client):
    """对照:可写主体在 active 项目上,自愈行为不变。"""
    h = await _member(client, "rsw_live")
    r = await client.post("/api/scenarios", headers=h,
                          json=make_draft("sc-rsw-live"))
    assert r.status_code in (200, 201), r.text
    await _drop_default_scheme("sc-rsw-live")
    assert await _scheme_rows("sc-rsw-live") == 0

    r = await client.get("/api/scenarios/sc-rsw-live/run-schemes", headers=h)
    assert r.status_code == 200, r.text
    lst = r.json()
    assert len(lst) == 1 and lst[0]["isDefault"] is True
    assert await _scheme_rows("sc-rsw-live") == 1
