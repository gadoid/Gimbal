"""IntegrityError 里的约束名 —— 驱动差异只认一处(台账 §3.178)。

本服务跑在 asyncpg 上:``IntegrityError.orig`` 是适配层的异常,只有 sqlstate、
**不带** ``constraint_name``(那是 psycopg 的形状);名字在它包装的 asyncpg
异常(``__cause__``)上。仓库里几处「按约束名分派」照 psycopg 的形状写,在这套
驱动下恒取到空串、一直走的是兜底分支 —— 既有单测用的是带名字的假异常,
没碰过真库。

这里两层:
* 真库 —— 用 ORM 真造出五种违例(默认位部分唯一索引 / 归属 CHECK / 条目名
  唯一 / carry 五键唯一 / 账户实体键唯一),拿抛出来的那个 IntegrityError
  去过分派函数:各自的专门码要出来,兜底的照旧兜底;
* 单元 —— 按真身的形状造假异常,钉住「名字从哪里取」的三路与取不到时的
  回落(真库的报错话里本就带着名字,单测这一层把话里的名字也去掉,只剩被
  包装的异常那一路)。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import db as db_module
from app.models import (
    AuthAccount,
    CarryServiceBinding,
    ServiceIdentity,
)
from sqlalchemy.exc import IntegrityError

from tests.helpers import register_and_login
from tests.test_access_tokens import _user_id
from tests.test_precheck_dispatch_consistency import _env


async def _violate(build) -> IntegrityError:
    """在独立事务里造一次完整性违例,返回抛出来的 IntegrityError(真库真驱动)。"""
    async with db_module.SessionLocal() as s:
        build(s)
        with pytest.raises(IntegrityError) as ei:
            await s.commit()
    return ei.value


def _adapted(name: str | None, *, message: str | None = None) -> IntegrityError:
    """按真身的形状造:适配层异常(只有 sqlstate,没有 constraint_name)+
    被它包装的 asyncpg 异常(名字在这上面)。``message`` 缺省 = 话里也不带
    名字 —— 只剩被包装的异常那一路可取。"""
    class _Adapter(Exception):
        sqlstate = "23505"

    class _Asyncpg(Exception):
        sqlstate = "23505"
        constraint_name = name

    adapter = _Adapter(message or "(asyncpg.exceptions.UniqueViolationError) 违反唯一约束")
    adapter.pgcode = "23505"
    adapter.__cause__ = _Asyncpg()
    return IntegrityError("INSERT INTO …", {}, adapter)


# ── 真库 ──────────────────────────────────────────────────────────


async def test_real_violations_dispatch_to_their_codes(client, fresh_db):
    """真库上真造违例:默认位冲突 / 归属 CHECK / 条目名撞 / carry 五键撞,
    各分派函数给出各自的专门码(此前一律兜底:账户说「同名账户已存在」、
    场景说「场景 ID 已存在」、导入说「别名被占用」);兜底的那一种照旧兜底。"""
    from app.routers.services import _instance_integrity_conflict
    from app.services import scenario_import, scenario_store
    from app.services.account_integrity import account_integrity_conflict

    await register_and_login(client, "icn_u", "pw123456")
    uid = await _user_id("icn_u")
    env = await _env("env-icn_u")

    def account(system: str, username: str, *, is_default: bool = False,
                owner: int | None = uid):
        return AuthAccount(owner_id=owner, project_id=None, system=system,
                           env_id=env, username=username, password_enc="x",
                           is_default=is_default)

    # ① 同一人同系统的第二个默认账户(部分唯一索引 uq_account_default)
    e = await _violate(lambda s: s.add_all([
        account("sys-default", "u1", is_default=True),
        account("sys-default", "u2", is_default=True)]))
    assert account_integrity_conflict(e) == (
        "account_default_conflict", "该系统在此凭证池已有默认账户 —— 先取消原默认再设")

    # ② 既不归人、也不归项目(CHECK ck_account_owner_xor_project)
    e = await _violate(lambda s: s.add(
        account("sys-no-owner", "u1", owner=None)))
    assert account_integrity_conflict(e) == (
        "account_pool_invalid", "账户归属(个人池/项目池)冲突 —— 请检查请求口径")

    # ③ 条目名唯一:实例面说「身份名被占」,场景面说「条目名被占」,不是「场景 ID 已存在」
    def dup_alias(s):
        for _ in range(2):
            s.add(ServiceIdentity(alias_name="icn-dup", base_service="svc",
                                  env_id=env, ref_mode="default", ref_username=""))
    e = await _violate(dup_alias)
    assert _instance_integrity_conflict(e)[0] == "service_instance_identity_taken"
    assert scenario_store._integrity_conflict_code(e) == "auth_draft_alias_taken"
    assert scenario_import._integrity_rejected(e, "icn-dup").code == "alias_name_taken"

    # ④ carry 五键唯一:导入事务里说「carry 并发冲突」,不是「别名被占用」
    def dup_carry(s):
        for _ in range(2):
            s.add(CarryServiceBinding(
                scope="user", scope_id=uid, config_key="k", field_path="p",
                instance_env_id=0, value={"a": 1}, removed=False))
    e = await _violate(dup_carry)
    rejected = scenario_import._integrity_rejected(e, "whatever")
    assert (rejected.code, rejected.http) == ("carry_binding_conflict", 409)

    # ⑤ 账户实体键撞(同人同系统同环境同账号):这才是「同名账户已存在」;
    # 实例面回落到通用冲突,约束名随消息带出来便于诊断(此前恒是「唯一约束」四个字)
    e = await _violate(lambda s: s.add_all([
        account("sys-pool", "same"), account("sys-pool", "same")]))
    assert account_integrity_conflict(e) == ("account_exists", "")
    assert scenario_store._integrity_conflict_code(e) == "scenario_id_exists"
    code, message = _instance_integrity_conflict(e)
    assert code == "service_instance_conflict"
    assert "uq_account_pool_system_env_user" in message


async def test_real_violations_expose_their_constraint_names(client, fresh_db):
    """真库抛出来的 IntegrityError 上,约束名取得到 —— 五种各是各的名字。"""
    from app.core.db_errors import constraint_name

    await register_and_login(client, "icn_n", "pw123456")
    uid = await _user_id("icn_n")
    env = await _env("env-icn_n")

    def acct(system, username, **kw):
        return AuthAccount(owner_id=uid, project_id=None, system=system,
                           env_id=env, username=username, password_enc="x", **kw)

    e = await _violate(lambda s: s.add_all([
        acct("s1", "a", is_default=True), acct("s1", "b", is_default=True)]))
    assert constraint_name(e) == "uq_account_default"
    e = await _violate(lambda s: s.add(
        AuthAccount(owner_id=None, project_id=None, system="s2", env_id=env,
                    username="a", password_enc="x")))
    assert constraint_name(e) == "ck_account_owner_xor_project"
    e = await _violate(lambda s: s.add_all([
        ServiceIdentity(alias_name="icn-dup-2", base_service="svc", env_id=env,
                        ref_mode="default", ref_username="")
        for _ in range(2)]))
    assert constraint_name(e) == "service_identities_alias_name_key"
    e = await _violate(lambda s: s.add_all([
        CarryServiceBinding(scope="user", scope_id=uid, config_key="k",
                            field_path="p", instance_env_id=0,
                            value={"a": 1}, removed=False)
        for _ in range(2)]))
    assert constraint_name(e) == "uq_carry_svc_path"
    e = await _violate(lambda s: s.add_all([acct("s3", "same"), acct("s3", "same")]))
    assert constraint_name(e) == "uq_account_pool_system_env_user"


# ── 单元:按真身的形状 ────────────────────────────────────────────


def test_dispatchers_read_the_asyncpg_shape():
    """适配层异常不带名字、话里也不给 —— 只有被包装的 asyncpg 异常上有:
    五处分派都得认出来(此前恒取到空串,走兜底)。"""
    from app.routers.exec_configs import _integrity_conflict
    from app.routers.services import _instance_integrity_conflict
    from app.services import scenario_import, scenario_store
    from app.services.account_integrity import account_integrity_conflict

    assert account_integrity_conflict(_adapted("uq_account_default"))[0] == \
        "account_default_conflict"
    assert account_integrity_conflict(_adapted("ck_account_owner_xor_project"))[0] == \
        "account_pool_invalid"
    assert account_integrity_conflict(_adapted("uq_account_pool_system_env_user")) == \
        ("account_exists", "")
    alias = _adapted("service_identities_alias_name_key")
    assert _instance_integrity_conflict(alias)[0] == "service_instance_identity_taken"
    assert scenario_store._integrity_conflict_code(alias) == "auth_draft_alias_taken"
    assert scenario_import._integrity_rejected(alias, "a").code == "alias_name_taken"
    assert scenario_import._integrity_rejected(
        _adapted("uq_carry_svc_path"), "a").code == "carry_binding_conflict"
    assert _integrity_conflict(
        _adapted("fk_exec_config_combo_refs_combo"), "x").detail["code"] == \
        "exec_config_combo_not_found"
    assert _integrity_conflict(
        _adapted("uq_exec_configs_project_default"), "x").detail["code"] == \
        "exec_config_default_conflict"
    assert _integrity_conflict(_adapted("uq_exec_configs_project_name"), "x").detail["code"] == \
        "exec_config_name_exists"


def test_constraint_name_three_shapes_and_fallback():
    """名字从哪里取:psycopg 的形状 / 被包装的 asyncpg 异常 / 只剩话里;
    取不到 = 空串(调用方按各自的兜底办)。"""
    from app.core.db_errors import constraint_name

    psycopg = SimpleNamespace(constraint_name="uq_account_default")
    assert constraint_name(SimpleNamespace(orig=psycopg)) == "uq_account_default"
    diag = SimpleNamespace(diag=SimpleNamespace(constraint_name="ck_account_owner_xor_project"))
    assert constraint_name(SimpleNamespace(orig=diag)) == "ck_account_owner_xor_project"
    # 适配层的报错对象:只有 sqlstate;连话里也不给名字
    assert constraint_name(_adapted("uq_carry_svc_path")) == "uq_carry_svc_path"
    # 连 __cause__ 也没有、话里带着名字:从话里取
    e = IntegrityError("stmt", {}, Exception(
        'insert or update on table "exec_config_combo_refs" violates foreign key '
        'constraint "fk_exec_config_combo_refs_combo"'))
    assert constraint_name(e) == "fk_exec_config_combo_refs_combo"
    # 都没有
    assert constraint_name(_adapted(None)) == ""
    assert constraint_name(IntegrityError("stmt", {}, Exception("boom"))) == ""
    assert constraint_name(Exception("boom")) == ""
