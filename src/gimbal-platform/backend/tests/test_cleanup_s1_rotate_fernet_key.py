"""S1 第 6 步的重加密脚本（``scripts/rotate_fernet_key.py``）。

脚本不对任何真实库执行；这里在隔离库上布景覆盖全部加密列：旧密钥
加密的、新密钥已加密的（重跑 / 续跑）、空值的、两把都解不开的（此前
轮换时坏掉的）。另有对账守卫：``app/`` 下每一处加密调用都必须落进
脚本登记的列 —— 以后新增加密列而没登记，轮换时会被静默漏掉。
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.core import db as db_module
from app.core import security
from app.models.access_token import AccessToken
from app.models.auth_account import AuthAccount
from app.models.environment import Environment
from app.models.execution_runtime import ExecutorInstance
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from tests.helpers import mk_user_with_space

_REPO = Path(__file__).resolve().parents[4]
_SCRIPT = _REPO / "scripts" / "rotate_fernet_key.py"
_APP = Path(__file__).resolve().parents[1] / "app"

# 每次运行随机生成，与任何 .env 无关
K_OLD, K_NEW = (Fernet.generate_key().decode() for _ in range(2))
_PLAIN_ACCT = "pw-旧-1"          # 非 ASCII：解码链路一并覆盖


@pytest.fixture(scope="module")
def mod():
    path = list(sys.path)
    spec = importlib.util.spec_from_file_location("rotate_fernet_key", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # dataclass 解析字符串注解时要回 sys.modules 找本模块，先登记再执行
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path          # 脚本会把 backend 目录插到 sys.path，撤掉
        sys.modules.pop(spec.name, None)
    return module


async def _ciphers(ids: dict) -> dict:
    """三张表全部布景行的当前密文。"""
    out = {}
    async with db_module.SessionLocal() as s:
        for key, model, column in (
                *(("acct", AuthAccount, "password_enc"),
                  ("cred", AuthAccount, "password_enc"),
                  ("gone", AuthAccount, "password_enc"),
                  ("done", AuthAccount, "password_enc")),
                *(("tok", AccessToken, "callback_secret"),
                  ("tok_none", AccessToken, "callback_secret"),
                  ("tok_broken", AccessToken, "callback_secret")),
                *(("ex", ExecutorInstance, "auth_secret_enc"),)):
            out[key] = (await s.execute(
                select(getattr(model, column)).where(model.id == ids[key])
            )).scalar_one()
    return out


async def _seed() -> dict:
    old, new = Fernet(K_OLD), Fernet(K_NEW)
    now = datetime.now(UTC)
    async with db_module.SessionLocal() as s:
        uid = await mk_user_with_space("s1rot")
        env = Environment(name="s1-rotate-env")
        s.add(env)
        await s.flush()
        acct = AuthAccount(owner_id=uid, system="fin", env_id=env.id,
                           username="alice",
                           password_enc=old.encrypt(_PLAIN_ACCT.encode()).decode())
        cred = AuthAccount(project_id=424242, system="fin", env_id=env.id,
                           username="bob",
                           password_enc=old.encrypt(b"pw-proj").decode())
        gone = AuthAccount(owner_id=uid, system="fin", env_id=env.id,
                           username="carol",
                           password_enc="gitleaks:not-a-fernet-token")
        done = AuthAccount(owner_id=uid, system="fin", env_id=env.id,
                           username="dave",
                           password_enc=new.encrypt(b"pw-already-new").decode())
        tok = AccessToken(principal_id=uid, name="t1", token_hash="a" * 64,
                          expires_at=now + timedelta(days=1),
                          callback_secret=old.encrypt(b"cb-secret").decode())
        tok_none = AccessToken(principal_id=uid, name="t2", token_hash="b" * 64,
                               expires_at=now + timedelta(days=1),
                               callback_secret=None)
        tok_broken = AccessToken(principal_id=uid, name="t3",
                                 token_hash="c" * 64,
                                 expires_at=now + timedelta(days=1),
                                 callback_secret="broken")
        ex = ExecutorInstance(instance_id="inst-s1", endpoint="http://127.0.0.1:1",
                              auth_secret_enc=old.encrypt(b"exec-secret").decode(),
                              platform_process="s1-test", pid=1,
                              pid_started_at=now)
        s.add_all([acct, cred, gone, done, tok, tok_none, tok_broken, ex])
        await s.commit()
        ids = {k: v.id for k, v in {
            "acct": acct, "cred": cred, "gone": gone, "done": done,
            "tok": tok, "tok_none": tok_none, "tok_broken": tok_broken,
            "ex": ex}.items()}
        ids["acct_updated_at"] = acct.updated_at
        ids["before"] = await _ciphers(ids)
        return ids


def _by_table(result) -> dict:
    return {(r.table, r.column): r for r in result.reports}


async def test_dry_run_counts_everything_and_leaves_db_untouched(client, mod):
    ids = await _seed()
    result = await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                              new_key=K_NEW, apply=False)
    assert result.applied is False and result.detail == ""
    by = _by_table(result)
    acct = by[("auth_accounts", "password_enc")]
    assert (acct.rotated, acct.already_new, acct.undecryptable, acct.empty) == (
        2, 1, 1, 0)          # alice + 项目凭证 bob / dave / carol
    assert acct.undecryptable_ids == [ids["gone"]]
    tok = by[("access_tokens", "callback_secret")]
    assert (tok.rotated, tok.already_new, tok.undecryptable, tok.empty) == (
        1, 0, 1, 1)
    ex = by[("executor_instances", "auth_secret_enc")]
    assert (ex.rotated, ex.already_new, ex.undecryptable, ex.empty) == (1, 0, 0, 0)
    assert await _ciphers(ids) == ids["before"]


async def test_apply_aborts_on_undecryptable_rows_until_allowed(client, mod):
    ids = await _seed()
    result = await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                              new_key=K_NEW, apply=True)
    assert result.applied is False and "2 行" in result.detail
    assert await _ciphers(ids) == ids["before"]          # 整笔回滚

    result = await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                              new_key=K_NEW, apply=True,
                              allow_undecryptable=True)
    assert result.applied is True
    after = await _ciphers(ids)
    assert after["gone"] == ids["before"]["gone"]
    assert after["tok_broken"] == ids["before"]["tok_broken"]
    assert after["acct"] != ids["before"]["acct"]


async def test_apply_reencrypts_every_column_and_app_reads_them(
        client, mod, monkeypatch):
    ids = await _seed()
    result = await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                              new_key=K_NEW, apply=True,
                              allow_undecryptable=True)
    assert result.applied is True
    new, old = Fernet(K_NEW), Fernet(K_OLD)

    async with db_module.SessionLocal() as s:
        acct = await s.get(AuthAccount, ids["acct"])
        assert new.decrypt(acct.password_enc.encode()).decode() == _PLAIN_ACCT
        with pytest.raises(InvalidToken):
            old.decrypt(acct.password_enc.encode())
        # 只动密文列：版本号（进集成请求指纹）与更新时间保持原值
        assert acct.credential_version == 0
        assert acct.updated_at == ids["acct_updated_at"]
        # 新密钥已加密的行原样未动（没有被再包一层）
        done = await s.get(AuthAccount, ids["done"])
        assert done.password_enc == ids["before"]["done"]

    # 应用侧的解密入口（core/security）读得出原明文
    monkeypatch.setattr(security, "_fernet", new)
    async with db_module.SessionLocal() as s:
        for key, model, column, plain in (
                ("acct", AuthAccount, "password_enc", _PLAIN_ACCT),
                ("cred", AuthAccount, "password_enc", "pw-proj"),
                ("tok", AccessToken, "callback_secret", "cb-secret"),
                ("ex", ExecutorInstance, "auth_secret_enc", "exec-secret")):
            row = await s.get(model, ids[key])
            assert security.fernet_decrypt(getattr(row, column)) == plain
        assert (await s.get(AccessToken, ids["tok_none"])).callback_secret is None


async def test_rerun_touches_nothing(client, mod):
    ids = await _seed()
    await mod.rotate(db_module.SessionLocal, old_key=K_OLD, new_key=K_NEW,
                     apply=True, allow_undecryptable=True)
    once = await _ciphers(ids)
    again = await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                             new_key=K_NEW, apply=True,
                             allow_undecryptable=True)
    assert again.applied is True
    assert sum(r.rotated for r in again.reports) == 0
    # 是「认出已是新密钥」而跳过，不是当成解不开：首轮的 4 行加布景里
    # 本就用新密钥的 1 行，共 5 行已新；只剩 2 行两把都解不开的
    assert sum(r.already_new for r in again.reports) == 5
    assert sum(r.undecryptable for r in again.reports) == 2
    assert await _ciphers(ids) == once


async def test_failed_verification_rolls_everything_back(client, mod,
                                                         monkeypatch):
    ids = await _seed()

    async def _boom(db, new, expect, broken):
        raise mod.VerificationError("模拟回读不一致")

    monkeypatch.setattr(mod, "_verify", _boom)
    with pytest.raises(mod.VerificationError):
        await mod.rotate(db_module.SessionLocal, old_key=K_OLD,
                         new_key=K_NEW, apply=True,
                         allow_undecryptable=True)
    assert await _ciphers(ids) == ids["before"]


async def test_verify_rejects_tampered_and_unlisted_rows(client, mod):
    ids = await _seed()
    # 把布景当成「K_OLD 就是新密钥」的已轮换态：四行在清单里；carol、t3 与
    # 新密钥加密的 dave 在这个假设下都解不开，须登记
    key = Fernet(K_OLD)
    expect = {(table, ids[name]): hashlib.sha256(plain).digest()
              for table, name, plain in (
                  ("auth_accounts", "acct", _PLAIN_ACCT.encode()),
                  ("auth_accounts", "cred", b"pw-proj"),
                  ("access_tokens", "tok", b"cb-secret"),
                  ("executor_instances", "ex", b"exec-secret"))}
    none_listed = {table: set() for table, _, _ in mod.TARGETS}
    broken = {**none_listed,
              "auth_accounts": {ids["gone"], ids["done"]},
              "access_tokens": {ids["tok_broken"]}}

    async with db_module.SessionLocal() as s:
        await mod._verify(s, key, expect, broken)          # 自洽：放行
        with pytest.raises(mod.VerificationError, match="明文与原值不一致"):
            await mod._verify(
                s, key, {**expect, ("access_tokens", ids["tok"]): b"0" * 32},
                broken)
        with pytest.raises(mod.VerificationError, match="不在已知解不开的行里"):
            await mod._verify(s, key, expect, none_listed)
        with pytest.raises(mod.VerificationError, match="回读不到"):
            await mod._verify(
                s, key, {**expect, ("executor_instances", 10 ** 9): b"0" * 32},
                broken)


async def test_run_exit_codes(client, mod, monkeypatch):
    ids = await _seed()
    sf = db_module.SessionLocal

    # 密钥前置检查不过：没到库那一步
    code, result, message = await mod.run(sf, old_key=K_OLD, new_key=K_OLD,
                                          apply=True)
    assert (code, result) == (2, None) and "新旧密钥相同" in message

    # 正式跑遇到解不开的行：中止，库未变更
    code, result, message = await mod.run(sf, old_key=K_OLD, new_key=K_NEW,
                                          apply=True)
    assert code == 3 and message == ""
    assert result.applied is False and "2 行" in result.detail
    assert await _ciphers(ids) == ids["before"]

    # 回读校验不过：回滚，库未变更
    real_verify = mod._verify

    async def _boom(db, new, expect, broken):
        raise mod.VerificationError("模拟回读不一致")

    monkeypatch.setattr(mod, "_verify", _boom)
    code, result, message = await mod.run(
        sf, old_key=K_OLD, new_key=K_NEW, apply=True,
        allow_undecryptable=True)
    assert code == 4 and result is None and "已回滚" in message
    assert await _ciphers(ids) == ids["before"]

    # 放行后正式跑：完成并提交
    monkeypatch.setattr(mod, "_verify", real_verify)
    code, result, message = await mod.run(
        sf, old_key=K_OLD, new_key=K_NEW, apply=True,
        allow_undecryptable=True)
    assert (code, message) == (0, "") and result.applied is True


def test_key_guards(mod):
    ok = Fernet.generate_key().decode()
    assert mod.check_keys(ok, K_NEW, ephemeral=False) is None
    assert "旧密钥不是合法" in mod.check_keys("not-a-key", K_NEW, ephemeral=False)
    assert "没有配置 FERNET_KEY" in mod.check_keys(ok, K_NEW, ephemeral=True)
    assert "没有配置 FERNET_KEY" in mod.check_keys(ok, "", ephemeral=False)
    assert "不是合法" in mod.check_keys(ok, "also-bad", ephemeral=False)
    assert "新旧密钥相同" in mod.check_keys(ok, ok, ephemeral=False)


def test_old_key_comes_from_bare_file_env_file_or_variable(mod, tmp_path,
                                                           monkeypatch):
    bare = tmp_path / "key.txt"
    bare.write_text(K_OLD + "\n", encoding="utf-8")
    assert mod._old_key(bare) == K_OLD
    env_file = tmp_path / "env.bak"
    env_file.write_text(f"JWT_SECRET=x\nFERNET_KEY={K_OLD}\n", encoding="utf-8")
    assert mod._old_key(env_file) == K_OLD
    monkeypatch.setenv("GIMBAL_OLD_FERNET_KEY", K_OLD)
    assert mod._old_key(None) == K_OLD
    monkeypatch.delenv("GIMBAL_OLD_FERNET_KEY")
    with pytest.raises(SystemExit):
        mod._old_key(None)


def _encryption_sinks() -> tuple[set[str], list[str]]:
    """``app/`` 下每一处加密调用落进哪一列；落点认不出的连同位置返回。"""
    sinks: set[str] = set()
    unresolved: list[str] = []
    for path in sorted(_APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        parents: dict[ast.AST, ast.AST] = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            named = ((isinstance(node.func, ast.Name)
                      and node.func.id == "fernet_encrypt")
                     or (isinstance(node.func, ast.Attribute)
                         and node.func.attr == "encrypt_secret"))
            if not named:
                continue
            if path.parent.name == "core" and path.name == "security.py":
                continue                          # 定义本身
            sink, cur, wrapped = None, node, False
            while cur in parents:                 # 最近的落点：关键字参数或赋值目标
                cur = parents[cur]
                if isinstance(cur, ast.keyword):
                    sink = cur.arg
                    break
                if isinstance(cur, ast.Assign):
                    sink = getattr(cur.targets[0], "attr", None)
                    break
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # 包一层的那个入口放行；落进别的函数返回值 = 认不出
                    wrapped = (cur.name == "encrypt_secret"
                               and path.name == "access_token.py")
                    break
            if sink:
                sinks.add(sink)
            elif not wrapped:
                unresolved.append(f"{path.name}:{node.lineno}")
    return sinks, unresolved


def test_every_encryption_call_site_is_registered_for_rotation(mod):
    """新增加密列必须回 TARGETS 登记，否则轮换时被静默漏掉。"""
    sinks, unresolved = _encryption_sinks()
    assert not unresolved, f"加密结果的落点认不出：{unresolved}"
    assert sinks == {column for _, _, column in mod.TARGETS}
