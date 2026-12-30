"""改造计划 S07 的后端一侧(2026-12-30;台账 §3.198):候选用到的两份**已有**读面按读权
放开、执行另走 use 面、配置管理权限不变 —— 不加端点、不改代码,这里把口径钉住。

前端「从当前配置选人」的候选来自:
* 项目执行配置的读面(``GET /projects/{pid}/exec-configs``):``systems[].participants``
  (直接映射)与引用条目(``mode / comboRef / overrides``);
* 参与者组合的读面(``GET /projects/{pid}/account-combos/{cid}``):引用条目的映射
  要靠它展开。
两面都只走 ``project.read``(成员可读、局外人 404);拿配置去执行由
``services/exec_config.resolve_config_row`` 另判(use 面);改执行配置仍要项目管理员
(``exec_config.manage``)。参与者组合的写面按既有矩阵是 ``content.write``(成员可改,
原有组合是编排资源时定的)—— S07「保持配置管理权限」= 不动它。S07 写这条时发现的
不对称(成员改得了被项目配置引用的组合、改不了配置)在 S09 评审时由用户拍板收紧
(2026-12-30;台账 §3.201):**被配置引用的组合**改 / 换默认另要 ``exec_config.manage``,
没被引用的照旧成员可改 —— 口径钉在 ``tests/test_s09r_combo_reference_gate.py``。
"""
from __future__ import annotations

from app.core import db as db_module
from app.services import exec_config as exec_config_svc

from tests.helpers import mk_normal_project, register_and_login
from tests.test_access_tokens import _user_id
from tests.test_exec_config_combo_refs import DIRECT_A, A, _cfg, _combo, _ref
from tests.test_precheck_dispatch_consistency import _account, _deploy, _env, _identity


async def test_candidate_sources_follow_read_right_use_is_separate_management_unchanged(
        client, fresh_db):
    await register_and_login(client, "s07_pa", "pw123456")   # 项目管理员
    await register_and_login(client, "s07_pm", "pw123456")   # 成员(读得到、用得了、改不了)
    await register_and_login(client, "s07_px", "pw123456")   # 局外人
    h_pa = await register_and_login(client, "s07_pa", "pw123456")
    h_pm = await register_and_login(client, "s07_pm", "pw123456")
    h_px = await register_and_login(client, "s07_px", "pw123456")
    uid_pm = await _user_id("s07_pm")
    uid_px = await _user_id("s07_px")
    pid = await mk_normal_project("s07-proj", members={"s07_pa": "admin", "s07_pm": "member"})

    # 管理员备料:身份条目(候选要指向的)+ 参与者组合 + 两套项目配置
    # (一套引用组合、一套直接映射;引用的那套设为项目默认)
    uid_pa = await _user_id("s07_pa")
    env = await _env("env-s07")
    await _identity(A, env, "s07_pa-a")
    await _account(uid_pa, env, "s07_pa-a")
    await _deploy(env)
    r = await _combo(client, h_pa, pid, {"maker": A}, name="ERP 标准组")
    assert r.status_code == 201, r.text
    combo_id = r.json()["id"]
    r = await _cfg(client, h_pa, pid, [_ref(combo_id)], name="北京标准回归", is_default=True)
    assert r.status_code == 201, r.text
    ref_cfg = r.json()
    r = await _cfg(client, h_pa, pid, [DIRECT_A], name="直接映射")
    assert r.status_code == 201, r.text
    direct_cfg = r.json()

    # ① 候选来源之一:项目配置读面 —— 成员读得到;条目带着候选要用的形状
    r = await client.get(f"/api/projects/{pid}/exec-configs", headers=h_pm)
    assert r.status_code == 200, r.text
    rows = {row["name"]: row for row in r.json()}
    assert rows["北京标准回归"]["isDefault"] is True
    assert rows["直接映射"]["systems"][0]["participants"] == {"maker": A}
    ref_entry = rows["北京标准回归"]["systems"][0]
    assert (ref_entry["mode"], ref_entry["comboRef"]) == ("reference", combo_id)
    r = await client.get(f"/api/projects/{pid}/exec-configs/{ref_cfg['id']}", headers=h_pm)
    assert r.status_code == 200 and r.json()["systems"][0]["comboRef"] == combo_id

    # ② 候选来源之二:被引用的参与者组合 —— 成员同样读得到(展开引用条目要靠它)
    r = await client.get(f"/api/projects/{pid}/account-combos/{combo_id}", headers=h_pm)
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "participant"
    assert r.json()["entries"] == [{"service": ref_entry["service"], "participants": {"maker": A}}]

    # ③ 读权:局外人两面都 404(不泄露存在性)—— 读不到配置 = 读不到候选
    r = await client.get(f"/api/projects/{pid}/exec-configs", headers=h_px)
    assert r.status_code == 404, r.text
    r = await client.get(f"/api/projects/{pid}/exec-configs/{ref_cfg['id']}", headers=h_px)
    assert r.status_code == 404, r.text
    r = await client.get(f"/api/projects/{pid}/account-combos/{combo_id}", headers=h_px)
    assert r.status_code == 404, r.text

    # ④ 执行权另判(use 面,不走读面):成员用得了(引用条目展开成生效映射);
    #    局外人即使报出 id 也用不了(ExecConfigNotFound → 调用面 404,不降级)
    async with db_module.SessionLocal() as s:
        choice = await exec_config_svc.load_choice(s, uid_pm, pid, ref_cfg["id"])
        assert choice is not None and choice.explicit is True
        assert choice.participants == {ref_entry["service"]: {"maker": A}}
        default = await exec_config_svc.load_choice(s, uid_pm, pid, None)
        assert default is not None and default.config_id == ref_cfg["id"]
        for cfg_id, who in ((ref_cfg["id"], uid_px), (direct_cfg["id"], uid_px), (None, uid_px)):
            try:
                await exec_config_svc.load_choice(s, who, pid, cfg_id)
            except exec_config_svc.ExecConfigNotFound:
                pass
            else:
                raise AssertionError(f"局外人不应能用配置 {cfg_id}")

    # ⑤ 配置管理权限不变(S07 不动它):读得到、用得了的成员改执行配置仍是 403
    #    (exec_config.manage = 项目管理员)。参与者组合:这份被项目默认配置引用 ——
    #    成员改它同样 403(S09 评审拍板:被配置引用的组合归配置管理;改它会让引用
    #    它的项目配置的生效映射跟着变);列表里它的 edit 位对成员为假
    r = await client.patch(
        f"/api/projects/{pid}/exec-configs/{direct_cfg['id']}", headers=h_pm,
        json={"expectedRevision": direct_cfg["revision"], "systems": [DIRECT_A]})
    assert r.status_code == 403, r.text
    r = await client.delete(f"/api/projects/{pid}/exec-configs/{direct_cfg['id']}", headers=h_pm)
    assert r.status_code == 403, r.text
    r = await client.patch(
        f"/api/projects/{pid}/account-combos/{combo_id}", headers=h_pm,
        json={"entries": [{"service": ref_entry["service"], "participants": {"maker": A}}]})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["behavior"] == "exec_config.manage"
    r = await client.get(f"/api/projects/{pid}/account-combos", headers=h_pm)
    assert r.status_code == 200, r.text
    combo_row = next(row for row in r.json() if row["id"] == combo_id)
    assert (combo_row["configReferenceCount"], combo_row["capabilities"]["edit"]) == (1, False)
    # 局外人改不了任何一样
    r = await client.patch(f"/api/projects/{pid}/exec-configs/{direct_cfg['id']}", headers=h_px,
                           json={"expectedRevision": direct_cfg["revision"], "systems": [DIRECT_A]})
    assert r.status_code == 404, r.text
    r = await client.patch(f"/api/projects/{pid}/account-combos/{combo_id}", headers=h_px,
                           json={"entries": [{"service": ref_entry["service"],
                                              "participants": {"maker": A}}]})
    assert r.status_code == 404, r.text
