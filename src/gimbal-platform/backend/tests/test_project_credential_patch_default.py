"""项目凭证 PATCH:改所属系统的同时设默认(2026-12-26 第五轮评审 P2-02 的项目池
同款)。清位(credential_store.set_default 里的一条 UPDATE)此前排在改动之后 ——
它触发 autoflush,把「换了系统、还带着默认位」的账户提前写成一行:迁到已有默认
的系统时撞默认位唯一约束成了 500;不撞的时候提前写出的那一版不带版本递增。
现在清位按**目标系统**在改动之前做,整笔改动在提交时一次写成。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models import AuthAccount, Environment
from sqlalchemy import select

from .helpers import role_headers


async def _project_with_admin(client, name: str) -> tuple[dict[str, str], int]:
    from tests.helpers import mk_normal_project

    headers = await role_headers(client, name, role="user")
    return headers, await mk_normal_project(name, members={name: "admin"})


async def _default_env() -> int:
    async with db_module.SessionLocal() as db:
        env = (await db.execute(
            select(Environment.id).where(Environment.name == "测试"))
        ).scalar_one_or_none()
        if env is None:
            db.add(Environment(name="测试", is_default=True))
            await db.commit()
            env = (await db.execute(
                select(Environment.id).where(Environment.name == "测试"))
            ).scalar_one()
        return env


async def _seed_pool(client, headers: dict[str, str], pid: int) -> tuple[str, int]:
    env = await _default_env()
    base = f"/api/projects/{pid}/credentials"
    r = await client.post(base, headers=headers, json={
        "system": "fin", "envId": env, "username": "pd-u1", "password": "pw123456"})
    assert r.status_code == 201, r.text                 # fin 的默认
    r = await client.post(base, headers=headers, json={
        "system": "fin2", "envId": env, "username": "pd-u2", "password": "pw123456"})
    assert r.status_code == 201, r.text                 # fin2 的默认
    return base, env


async def _cred_version_of(account_id: int) -> int:
    async with db_module.SessionLocal() as db:
        return (await db.execute(
            select(AuthAccount.credential_version).where(
                AuthAccount.id == account_id))).scalar_one()


async def test_project_patch_system_and_default_displaces_old_default(client) -> None:
    headers, pid = await _project_with_admin(client, "pd_flush")
    base, _env = await _seed_pool(client, headers, pid)
    second = (await client.get(base, headers=headers)).json()["items"]
    moved = next(i for i in second if i["username"] == "pd-u2")
    r = await client.patch(f"{base}/{moved['id']}", headers=headers,
                           json={"system": "fin", "isDefault": True})
    assert r.status_code == 200, r.text
    assert r.json()["system"] == "fin" and r.json()["isDefault"] is True
    items = {i["username"]: i for i in (
        await client.get(base, headers=headers)).json()["items"]}
    assert items["pd-u1"]["isDefault"] is False, "目标系统的原默认让位"
    assert items["pd-u2"]["isDefault"] is True


async def test_project_patch_system_and_default_advances_version(client) -> None:
    headers, pid = await _project_with_admin(client, "pd_ver")
    base, env = await _seed_pool(client, headers, pid)
    r = await client.post(base, headers=headers, json={
        "system": "fin2", "envId": env, "username": "pd-u3", "password": "pw123456"})
    assert r.status_code == 201 and r.json()["isDefault"] is False
    u3 = r.json()
    r = await client.patch(f"{base}/{u3['id']}", headers=headers,
                           json={"system": "fin", "isDefault": True})
    assert r.status_code == 200, r.text
    assert await _cred_version_of(u3["id"]) == 1, "系统变了:版本递增"
