"""清理包 p(实现评审第 0 期):S6 —— 项目执行配置创建门对齐修改门。

修前 ``POST /projects/{id}/exec-configs`` 无角色判定:项目内任意成员
(含只读)可建,且 ``isDefault=true`` 会先清掉项目现有默认位
(``create_exec_config_core`` 内的 ``_clear_default``)—— 只读成员可抢占
项目默认位,而自己永远改不了。修后创建面复用修改门
``_project_gate(write=True)`` 的角色段(项目管理员;私有空间属主)。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.exec_config import ExecConfig
from sqlalchemy import func, select

from .helpers import mk_normal_project, role_headers


async def _n_rows(pid: int) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(func.count()).select_from(
            ExecConfig).where(ExecConfig.project_id == pid))).scalar_one()


async def test_create_gate_requires_project_admin(client):
    """只读成员创建 → 403 not_project_admin;非管理员(含可写的开发者)
    带 isDefault=true → 403 且不抢占项目默认位;非成员 → 404(可见性
    先行);管理员仍可建、可设默认。"""
    h_adm = await role_headers(client, "cp6_adm", role="user")
    h_dev = await role_headers(client, "cp6_dev", role="user")
    h_ro = await role_headers(client, "cp6_ro", role="user")
    h_out = await role_headers(client, "cp6_out", role="user")
    pid = await mk_normal_project("cp6-proj", {
        "cp6_adm": "admin", "cp6_dev": "member", "cp6_ro": "user"})
    face = f"/api/projects/{pid}/exec-configs"

    # 基线:项目管理员建,并占默认位
    r = await client.post(face, headers=h_adm,
                          json={"name": "dft", "isDefault": True})
    assert r.status_code == 201, r.text
    dft_id = r.json()["id"]
    assert r.json()["isDefault"] is True

    # 只读成员创建 → 403(与改 / 删 / 设默认同一道门、同一个码)
    r = await client.post(face, headers=h_ro, json={"name": "ro-cfg"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "not_project_admin"
    # 可写的开发者同样不是项目管理员:创建门对齐修改门
    r = await client.post(face, headers=h_dev, json={"name": "dev-cfg"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "not_project_admin"

    # 非管理员带 isDefault=true → 403;角色闸在核心之前,默认位不被清
    for h, name in ((h_ro, "grab-ro"), (h_dev, "grab-dev")):
        r = await client.post(face, headers=h,
                              json={"name": name, "isDefault": True})
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "not_project_admin"
    r = await client.get(face, headers=h_adm)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [c["id"] for c in rows] == [dft_id]       # 一行未多
    assert rows[0]["isDefault"] is True              # 默认位未被抢占

    # 非成员 → 404(可见性先于角色,不泄露存在性)
    r = await client.post(face, headers=h_out, json={"name": "outsider"})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "not_found"
    assert await _n_rows(pid) == 1

    # 管理员仍可建、可设默认(默认位原子切换)
    r = await client.post(face, headers=h_adm,
                          json={"name": "second", "isDefault": True})
    assert r.status_code == 201, r.text
    assert r.json()["isDefault"] is True
    r = await client.get(face, headers=h_adm)
    by_name = {c["name"]: c["isDefault"] for c in r.json()}
    assert by_name == {"dft": False, "second": True}
    assert await _n_rows(pid) == 2


async def test_private_space_owner_can_still_create(client):
    """私有空间:属主即容器治理面 —— 创建(含默认位)不受新角色闸影响;
    他人不可见 → 404。"""
    h = await role_headers(client, "cp6_spa", role="user")
    h_out = await role_headers(client, "cp6_spx", role="user")
    r = await client.post("/api/projects", headers=h,
                          json={"name": "cp6-space", "kind": "private"})
    assert r.status_code == 201, r.text
    face = f"/api/projects/{r.json()['id']}/exec-configs"

    r = await client.post(face, headers=h,
                          json={"name": "own", "isDefault": True})
    assert r.status_code == 201, r.text
    assert r.json()["scope"] == "project"
    assert r.json()["isDefault"] is True

    r = await client.post(face, headers=h_out, json={"name": "sneak"})
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "not_found"
