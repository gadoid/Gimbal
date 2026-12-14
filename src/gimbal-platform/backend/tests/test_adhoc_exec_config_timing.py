"""临时调用 × 执行配置换用的检查时序(多用户执行改造第 0 批)。

``prepare_adhoc`` 的地址落点、版本线、账户可取用三项校验,此前一律按步骤
**声明的**条目名判;执行配置的换用到派发段才折叠,而换用后的条目才是
实际取用的身份 —— 版本线按声明条目的标签算(换用后错位),地址与账户
没按它校验(校验绿、执行期才失败)。三项校验改为按换用后的最终身份判,
与派发同一折叠。

布景:条目 ``settle-service-sit``(标签的版本线 2.1)与
``settle-service-uat``(标签的版本线 1.0)同锚一个基础服务;个人执行
配置把前者换用为后者。
"""
from __future__ import annotations

import uuid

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
    _wait_terminal,
)
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 换用目标条目(username-ref)+ 它在属主池的账户名
UAT = "settle-service-uat"
UAT_USER = "uat-user"


async def _seed_uat_target(*, account_owner: int | None,
                           deploy: bool = True) -> None:
    """uat 标签的环境 + 条目 UAT + 实例版本线 1.0。``account_owner``
    非空时在其个人池补 UAT 的账户;``deploy`` 控制 uat 标签的部署行。"""
    async with db_module.SessionLocal() as s:
        env = Environment(name=f"env-uat-{uuid.uuid4().hex[:6]}",
                          is_default=False)
        s.add(env)
        await s.flush()
        s.add(ServiceIdentity(alias_name=UAT, base_service=SERVICE,
                              env_id=env.id, ref_mode="username",
                              ref_username=UAT_USER))
        s.add(SystemEnvInstance(system=SYSTEM, env_id=env.id, line="1.0"))
        if deploy:
            s.add(Deployment(base_service=SERVICE, env_id=env.id,
                             base_url="https://settle.uat.local"))
        if account_owner is not None:
            s.add(AuthAccount(
                owner_id=account_owner, system=SYSTEM, env_id=env.id,
                username=UAT_USER, password_enc=fernet_encrypt("uat-pass"),
                is_default=False))
        await s.commit()


async def _swap_ready(client, plate_mock: PlateMock, username: str, *,  # noqa: F811
                      account_owner: bool = True,
                      deploy: bool = True) -> tuple[dict, int]:
    """被调条目 SVC + 属主账户 + uat 条目(按参数补账户 / 部署)+ 个人
    令牌(范围 = SVC 条目 ∪ 属主默认账户)+ plate 桩。返回 (请求头, uid)。"""
    await _seed_target()
    await mk_user(username)
    uid = await _user_id(username)
    account_user = await _seed_user_auth(username)
    await _seed_uat_target(account_owner=uid if account_owner else None,
                           deploy=deploy)
    h = await _personal(client, username, scope_aliases=(SVC,),
                        cred_usernames=(account_user,))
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
