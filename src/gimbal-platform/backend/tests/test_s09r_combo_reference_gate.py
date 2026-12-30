"""S09 评审项:被配置引用的组合,改 / 换默认归配置管理(用户 2026-12-30 拍板;台账 §3.201)。

S07(台账 §3.198)写用例时发现的不对称:普通项目里成员(``content.write``)改得了
参与者组合、改不了执行配置(``exec_config.manage`` = 项目管理员);而参与者组合
现在只给项目配置引用,跟着项目默认配置进所有人的生效映射 —— 删除被引用的组合
已是 409,改却拦不住。

拍板的口径:**被(任意)执行配置引用的组合**(``configReferenceCount > 0``),改 /
换默认要项目管理员;没被引用的照旧成员可改、可新建。行能力位与端点同一事实
(``services/row_caps`` 给组合批量装载 ``config_unreferenced``;上界 ``content.write``
不动,行级条件「没被引用 ∨ 项目管理员」);解除引用之后位与端点一起放开。

这里钉的口径:
* 成员:列表 / 详情里被引用的组合 ``edit`` 为假、没被引用的为真;改前者 403
  ``behavior_forbidden``(``exec_config.manage``),改后者 200;
* 项目管理员:两种都能改;只读角色(``user``)第一道门照旧 403,与引用无关;
* 解除引用(配置改走直接映射)之后成员又能改 —— 位与端点同步;
* 私有空间:属主一个人,照旧能改;
* 原有组合(``service_alias``)不被配置引用,成员照旧可改。
"""
from __future__ import annotations

from tests.helpers import mk_normal_project, register_and_login
from tests.test_access_tokens import _user_id
from tests.test_exec_config_combo_refs import (
    DIRECT_A,
    A,
    _cfg,
    _combo,
    _patch_cfg,
    _patch_combo,
    _ref,
    _setup,
)
from tests.test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _deploy,
    _env,
    _identity,
)

ENTRIES = [{"service": SVC, "participants": {"maker": A}}]


async def _caps_of(client, h: dict, pid: int) -> dict[str, dict]:
    r = await client.get(f"/api/projects/{pid}/account-combos", headers=h)
    assert r.status_code == 200, r.text
    return {row["name"]: row for row in r.json()}


async def _patch(client, h: dict, pid: int, cid: int, body: dict):
    return await client.patch(f"/api/projects/{pid}/account-combos/{cid}",
                              headers=h, json=body)


async def test_config_referenced_combo_is_admin_only(client, fresh_db):
    """成员改被引用的组合 403(exec_config.manage)、改没被引用的 200;管理员都能改;
    只读角色照旧 403(content.write);解除引用之后成员又能改。位与端点同步。"""
    for name in ("s09r_pa", "s09r_pm", "s09r_pu"):
        await register_and_login(client, name, "pw123456")
    h_pa = await register_and_login(client, "s09r_pa", "pw123456")      # 项目管理员
    h_pm = await register_and_login(client, "s09r_pm", "pw123456")      # 成员(可写)
    h_pu = await register_and_login(client, "s09r_pu", "pw123456")      # 只读成员
    pid = await mk_normal_project("s09r-proj", members={
        "s09r_pa": "admin", "s09r_pm": "member", "s09r_pu": "user"})

    # 管理员备料:身份条目 + 两份参与者组合(一份被项目配置引用、一份没人引用)
    # + 一套引用前者的项目配置
    uid_pa = await _user_id("s09r_pa")
    env = await _env("env-s09r")
    await _identity(A, env, "s09r_pa-a")
    await _account(uid_pa, env, "s09r_pa-a")
    await _deploy(env)
    r = await _combo(client, h_pa, pid, {"maker": A}, name="被引用")
    assert r.status_code == 201, r.text
    bound = r.json()
    assert bound["capabilities"] == {"edit": True, "delete": True, "setDefault": False}
    r = await _combo(client, h_pa, pid, {"maker": A}, name="没人引用")
    assert r.status_code == 201, r.text
    free = r.json()
    r = await _combo(client, h_pa, pid, name="原有组合", kind="service_alias",
                     entries=[{"service": SVC, "alias": A}])
    assert r.status_code == 201, r.text
    legacy = r.json()
    r = await _cfg(client, h_pa, pid, [_ref(bound["id"])], name="标准回归")
    assert r.status_code == 201, r.text
    cfg = r.json()

    # 位:成员看到被引用的那份 edit 为假(换默认:参与者组合本来就没有);没被引用的
    # 照旧;原有组合不被配置引用,照旧
    rows = await _caps_of(client, h_pm, pid)
    assert (rows["被引用"]["configReferenceCount"],
            rows["被引用"]["capabilities"]) == (1, {"edit": False, "delete": True, "setDefault": False})
    assert rows["没人引用"]["capabilities"] == {"edit": True, "delete": True, "setDefault": False}
    assert rows["原有组合"]["capabilities"] == {"edit": True, "delete": True, "setDefault": True}
    # 管理员:被引用的也能改
    rows = await _caps_of(client, h_pa, pid)
    assert rows["被引用"]["capabilities"]["edit"] is True
    # 详情同列表
    r = await client.get(f"/api/projects/{pid}/account-combos/{bound['id']}", headers=h_pm)
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"]["edit"] is False

    # 端点:成员改被引用的 → 403 exec_config.manage(条目与改名 / 说明一样拦:
    # 整份组合归配置管理);改没被引用的 → 200
    for body in ({"entries": ENTRIES}, {"name": "想改名"}, {"description": "想改说明"}):
        r = await _patch(client, h_pm, pid, bound["id"], body)
        assert r.status_code == 403, (body, r.text)
        assert r.json()["detail"]["code"] == "behavior_forbidden"
        assert r.json()["detail"]["behavior"] == "exec_config.manage"
    r = await _patch(client, h_pm, pid, free["id"], {"entries": ENTRIES})
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"]["edit"] is True
    r = await _patch(client, h_pm, pid, legacy["id"], {"description": "成员照旧可改"})
    assert r.status_code == 200, r.text
    # 换默认:被引用的参与者组合同样先过配置管理这一道(位本来就是假)
    r = await client.post(f"/api/projects/{pid}/account-combos/{bound['id']}/set-default",
                          headers=h_pm)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["behavior"] == "exec_config.manage"

    # 管理员:被引用的也能改,回包的位为真
    r = await _patch(client, h_pa, pid, bound["id"], {"entries": ENTRIES})
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == {"edit": True, "delete": True, "setDefault": False}

    # 只读角色:第一道门照旧(content.write),与引用无关
    r = await _patch(client, h_pu, pid, free["id"], {"entries": ENTRIES})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["behavior"] == "content.write"
    r = await _patch(client, h_pu, pid, bound["id"], {"entries": ENTRIES})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["behavior"] == "content.write"

    # 解除引用:配置改走直接映射 → 成员又能改了(位与端点同步)
    r = await _patch_cfg(client, h_pa, pid, cfg, [DIRECT_A])
    assert r.status_code == 200, r.text
    rows = await _caps_of(client, h_pm, pid)
    assert (rows["被引用"]["configReferenceCount"],
            rows["被引用"]["capabilities"]["edit"]) == (0, True)
    r = await _patch(client, h_pm, pid, bound["id"], {"entries": ENTRIES})
    assert r.status_code == 200, r.text


async def test_private_space_owner_still_edits_referenced_combo(client, fresh_db):
    """私有空间:属主一个人(没有项目角色,属主即管理员),被引用的照旧能改。"""
    h, _uid, _sid, _scheme, pid = await _setup(client, "s09r_owner", "sc-s09r-owner")
    cid = (await _combo(client, h, pid, {"maker": A})).json()["id"]
    r = await _cfg(client, h, pid, [_ref(cid)])
    assert r.status_code == 201, r.text
    rows = {row["name"]: row for row in (
        await client.get(f"/api/projects/{pid}/account-combos", headers=h)).json()}
    assert rows["ERP 标准组"]["configReferenceCount"] == 1
    assert rows["ERP 标准组"]["capabilities"]["edit"] is True
    r = await _patch_combo(client, h, pid, cid, {"maker": A})
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"]["edit"] is True
