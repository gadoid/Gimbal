"""临时调用 × 执行配置换用的检查时序(多用户执行改造第 0 批)。

``prepare_adhoc`` 的地址落点、版本线、账户可取用三项校验,此前一律按步骤
**声明的**条目名判;执行配置的换用到派发段才折叠,而换用后的条目才是
实际取用的身份 —— 版本线按声明条目的标签算(换用后错位),地址与账户
没按它校验(校验绿、执行期才失败)。三项校验改为按换用后的最终身份判,
与派发同一折叠。

布景:条目 ``settle-service-sit``(标签的版本线 2.1)与
``settle-service-uat``(标签的版本线 1.0)同锚一个基础服务;个人执行
配置把前者换用为后者。

第八份外部评审(2026-12-17;台账 §3.111)补三条,同一个口径 —— 装载的
身份必须是校验过的、也是在令牌范围内的:换用目标之后被重指到别的基础
服务 → 409 ``slot_alias_mismatch``;令牌范围比对的是换用后的条目(此前
比对声明名、装载换用目标);范围比对用过的换用表钉给派发核对。布景相应
调整:令牌范围缺省带上换用目标的账户(``swap_in_scope``)。
"""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import (
    AuthAccount,
    Deployment,
    Environment,
    ServiceIdentity,
    SystemEnvInstance,
)
from app.models.exec_config import ExecConfig

from .inbound_fixtures import mk_user
from .test_access_tokens import _user_id
from .test_adhoc_run import (
    SERVICE,
    SVC,
    SYSTEM,
    _body,
    _executions,
    _patch_launch,
    _personal,
    _plate_ready,
    _post,
    _seed_target,
    _seed_user_auth,
    _snapshot,
    _step,
    _wait_terminal,
)
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 换用目标条目(username-ref)+ 它在属主池的账户名
UAT = "settle-service-uat"
UAT_USER = "uat-user"


async def _seed_uat_target(*, account_owner: int | None,
                           deploy: bool = True, alias: str = UAT,
                           account: str = UAT_USER) -> None:
    """uat 标签的环境 + 条目(缺省 UAT)+ 实例版本线 1.0。``account_owner``
    非空时在其个人池补该条目的账户;``deploy`` 控制 uat 标签的部署行;
    ``alias`` / ``account`` = 另种一个换用目标(钉住那条用例)。"""
    async with db_module.SessionLocal() as s:
        env = Environment(name=f"env-uat-{uuid.uuid4().hex[:6]}",
                          is_default=False)
        s.add(env)
        await s.flush()
        s.add(ServiceIdentity(alias_name=alias, base_service=SERVICE,
                              env_id=env.id, ref_mode="username",
                              ref_username=account))
        s.add(SystemEnvInstance(system=SYSTEM, env_id=env.id, line="1.0"))
        if deploy:
            s.add(Deployment(base_service=SERVICE, env_id=env.id,
                             base_url="https://settle.uat.local"))
        if account_owner is not None:
            s.add(AuthAccount(
                owner_id=account_owner, system=SYSTEM, env_id=env.id,
                username=account, password_enc=fernet_encrypt("uat-pass"),
                is_default=False))
        await s.commit()


async def _swap_ready(client, plate_mock: PlateMock, username: str, *,  # noqa: F811
                      account_owner: bool = True,
                      deploy: bool = True,
                      swap_in_scope: bool = True) -> tuple[dict, int]:
    """被调条目 SVC + 属主账户 + uat 条目(按参数补账户 / 部署)+ 个人
    令牌(范围 = SVC 条目 ∪ 属主默认账户;``swap_in_scope`` = 再带上换用
    目标的账户 —— 范围比对的是换用后的身份,不带的话换用发起会被拒)+
    plate 桩。返回 (请求头, uid)。"""
    await _seed_target()
    await mk_user(username)
    uid = await _user_id(username)
    account_user = await _seed_user_auth(username)
    await _seed_uat_target(account_owner=uid if account_owner else None,
                           deploy=deploy)
    h = await _personal(
        client, username, scope_aliases=(SVC,),
        cred_usernames=((account_user, UAT_USER) if swap_in_scope
                        else (account_user,)))
    _plate_ready(plate_mock)
    return h, uid


async def _swap_config(uid: int) -> int:
    """个人执行配置:把 SVC 换用为 UAT。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=uid, name="换uat", payload={"systems": [
            {"service": SERVICE, "bindings": {SVC: UAT}}]})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _pinned_version(execution_id: int) -> str:
    snap = await _snapshot(execution_id)
    return snap["definition"]["meta"]["plate"][SYSTEM]


async def test_version_follows_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """版本线按换用后的身份算:带配置 → uat 标签的线内最新 1.0#1;
    对照组不带配置 → 声明条目的 2.1#3。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_v")
    cfg_id = await _swap_config(uid)
    cases: list[dict] = []
    _patch_launch(monkeypatch, cases)

    r = await _post(client, h, _body())
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    assert await _pinned_version(ex.id) == "2.1#3"

    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    assert await _pinned_version(ex.id) == "1.0#1"


async def test_address_checked_against_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """换用目标的标签没有部署地址 → 422 adhoc_service_unresolved,不建
    执行行(此前按声明条目的标签判,校验绿、执行期才落不了地址)。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_a", deploy=False)
    cfg_id = await _swap_config(uid)
    _patch_launch(monkeypatch, [])
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 422, r.text
    d = r.json()["detail"]
    assert d["code"] == "adhoc_service_unresolved"
    assert d["services"] == [SVC]
    assert await _executions() == []


async def test_account_checked_against_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """换用目标在发起人个人池没有账户 → 422 identity_missing 点名换用
    目标,不建执行行(此前只校验声明条目的账户)。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_c",
                               account_owner=False)
    cfg_id = await _swap_config(uid)
    _patch_launch(monkeypatch, [])
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 422, r.text
    d = r.json()["detail"]
    assert d["code"] == "identity_missing"
    assert d["aliases"] == [UAT]
    assert await _executions() == []


async def _repoint(alias: str, base: str) -> None:
    """直接改条目的基础服务(模拟管理员重指 external 条目)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == alias).values(base_service=base))
        await s.commit()


async def test_token_scope_compares_the_swapped_identity(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """令牌范围里只有声明条目 SVC 的账户:换用后装载的是 UAT 的账户 →
    403,点名 UAT,不建执行行。此前比对的是声明名、放行 —— 装载的 UAT
    从没比对过(上面三条用例的令牌范围就只有 SVC,是这个漏洞的写照)。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_scope",
                               swap_in_scope=False)
    cfg_id = await _swap_config(uid)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["missing"] == [
        {"kind": "auth", "name": UAT, "deleted": False}]
    assert await _executions() == []


async def test_stale_swap_target_is_rejected(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """执行配置保存时校验过「同基础服务」,之后换用目标被重指到别的服务:
    409 slot_alias_mismatch(与写闸同码,点名声明条目与换用条目),不建
    执行行 —— 不为了兼容失效的历史绑定,继续装载跨服务的身份。"""
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_stale")
    cfg_id = await _swap_config(uid)
    await _repoint(UAT, "settle-elsewhere")
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert d["code"] == "slot_alias_mismatch"
    assert (d["service"], d["alias"]) == (SVC, UAT)
    assert await _executions() == []


async def test_scope_check_and_dispatch_consume_one_swap_map(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """范围比对之后、派发之前配置里的换用目标被改(UAT → UAT2;UAT2 的
    账户不在范围内)→ 409 exec_config_changed,不建执行行。"""
    from app.services import access_token as at

    UAT2, UAT2_USER = "settle-service-uat2", "uat-user-2"
    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_pin")
    await _seed_uat_target(account_owner=uid, alias=UAT2, account=UAT2_USER)
    cfg_id = await _swap_config(uid)
    real = at.check_scope

    async def _flip_after_check(db, token, owner, used):
        missing = await real(db, token, owner, used)
        if not missing:
            async with db_module.SessionLocal() as s:
                row = await s.get(ExecConfig, cfg_id)
                row.payload = {"systems": [
                    {"service": SERVICE, "bindings": {SVC: UAT2}}]}
                await s.commit()
        return missing

    monkeypatch.setattr(at, "check_scope", _flip_after_check)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert d["code"] == "exec_config_changed"
    assert d["slots"] == [{"label": SVC, "checked": UAT, "now": UAT2}]
    assert await _executions() == []


async def test_executor_env_and_addresses_follow_the_swapped_identity(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """换用跨环境时,执行环境与服务地址跟着换用后的身份(第九份评审
    P1-01 / P2-01 的临时调用面):版本线与凭证链早已按最终身份
    (prepare_adhoc 校验链),但派发段的环境解析此前还按声明身份 ——
    装载的是 UAT 的账户与版本,环境与地址却落在 SIT。断言到 worker 实参
    (env_snapshot)与 config_json 的 resolvedServices(追溯与执行同源)。"""
    from app.models import Environment

    from ._fanout_stub import _capture_fanout

    h, uid = await _swap_ready(client, plate_mock, "ad_cfg_env")
    cfg_id = await _swap_config(uid)
    async with db_module.SessionLocal() as s:
        uat_env = (await s.execute(sa.select(ServiceIdentity.env_id).where(
            ServiceIdentity.alias_name == UAT))).scalar_one()
        sit_env = (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()
    cases = await _capture_fanout(monkeypatch)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    assert len(cases) == 1
    assert cases[0]["env_snapshot"]["environmentId"] == uat_env
    assert cases[0]["env_snapshot"]["environmentId"] != sit_env
    assert cases[0]["slot_map"] == {SVC: UAT}
    resolved = ex.config_json["resolvedServices"]
    assert resolved[SVC]["url"] == "https://settle.uat.local"


async def test_multi_identity_swap_resolves_one_env(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """多身份换用后的环境判定(第十份评审 P1-01):两步 —— 第 1 步声明
    SIT、执行配置换用为 UAT;第 2 步声明 UAT、不换用。最终身份都是 UAT,
    应 201、两个服务地址都是 UAT 的。此前路由层的 env_mixed 兜底按声明
    身份算(SIT + UAT),合法请求被误判混拼 409;派发段(按最终身份)
    根本到不了。"""
    from ._fanout_stub import _capture_fanout

    _h, uid = await _swap_ready(client, plate_mock, "ad_cfg_multi",
                                swap_in_scope=False)
    cfg_id = await _swap_config(uid)             # {SVC: UAT}
    # 令牌范围:两个服务键都在范围内;凭证只放行最终身份 UAT 的账户
    h = await _personal(client, "ad_cfg_multi", scope_aliases=(SVC, UAT),
                        cred_usernames=(UAT_USER,))
    cases = await _capture_fanout(monkeypatch)
    r = await _post(client, h, {"steps": [_step(), _step(service=UAT)],
                                "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]
    assert cases[0]["slot_map"] == {SVC: UAT}
    resolved = ex.config_json["resolvedServices"]
    assert {resolved[SVC]["url"], resolved[UAT]["url"]} == {
        "https://settle.uat.local"}


async def test_mixed_env_without_a_swap_is_still_rejected(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """路由层那份按声明身份的 env_mixed 兜底删掉之后,真正的混环境仍被
    拒:两个声明身份分属 SIT / UAT、没有换用把它们折到同一环境 —— 409
    env_mixed,明细点名两个条目(与删除前同码同形);不建执行行。拒绝点
    是 prepare_adhoc 的校验链(check_addresses / resolve_versions,按最终
    身份 —— 无换用时声明身份就是最终身份);派发段的环境解析同样按最终
    身份,是装载前的第二道(变异核对见台账 §3.113)。"""
    _h, _uid = await _swap_ready(client, plate_mock, "ad_cfg_mixed0",
                                 swap_in_scope=False)
    h = await _personal(client, "ad_cfg_mixed0", scope_aliases=(SVC, UAT),
                        cred_usernames=("qa-cred-user", UAT_USER))
    r = await _post(client, h, {"steps": [_step(), _step(service=UAT)]})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "env_mixed"
    assert set(det["identities"]) == {SVC, UAT}
    assert await _executions() == []
