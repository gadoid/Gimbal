"""S1 第 6 步：FERNET_KEY 轮换后的存量密文重加密（方案附 F.7）。

``core/security.py`` 只持一把 Fernet 密钥。直接换 ``backend/.env`` 里的
FERNET_KEY，库里用它加密的列就全部解不开。本脚本在后端与执行器**全部
停掉**的窗口里，用旧密钥解、新密钥重新加密：单事务，提交前逐行回读
校验，校验不过整笔回滚。

加密面（``fernet_encrypt`` 的全部落库点；新增加密列须回 TARGETS 登记，
``tests/test_cleanup_s1_rotate_fernet_key.py`` 有对账守卫）::

    auth_accounts.password_enc           认证条目口令、项目凭证（同一张表）
    access_tokens.callback_secret        令牌回调签名密钥
    executor_instances.auth_secret_enc   执行器实例凭据

不落库的派生值不用迁移：数据集的行敏感短键
（``scenario_store.sensitive_row_key``）每次读取现算。但它意味着轮换前
打开的数据集编辑页，保存时旧键全部失配，该数据集的敏感列会被清空
（``merge_sensitive_columns`` 对未知键按新行处理）。重启后让成员先刷新
页面再保存。

只动密文列：``credential_version``（进集成请求指纹）与 ``updated_at``
保持原值 —— 明文没变，轮换对业务不可见。两把密钥都解不开的行（此前
轮换时已经坏掉的）原样保留并逐列列出，应用侧本就按「待重录」降级处理
（见 ``routers/auth_sessions.py``、``services/access_token.py`` 的派生
提示）；正式跑默认因此中止，确认后加 ``--allow-undecryptable`` 放行。

用法（仓库根目录；后端进程、执行器都已停掉，库已备份）::

    # 1. 生成新密钥并写进 backend/.env 的 FERNET_KEY（不要贴进终端或聊天）
    # 2. 试跑：只统计，不写
    python scripts/rotate_fernet_key.py --old-key-file <旧密钥文件>
    # 3. 正式跑
    python scripts/rotate_fernet_key.py --old-key-file <旧密钥文件> --apply

旧密钥经文件或环境变量 ``GIMBAL_OLD_FERNET_KEY`` 传入，不走命令行参数
（参数会进 shell 历史与进程列表）。新密钥取自 ``backend/.env``，即重启
后应用实际使用的那把。输出只有计数与行号，不回显任何密钥、密文或明文。
脚本可重入：新密钥已解得开的行原样跳过。
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select, update

_REPO = Path(__file__).resolve().parents[1]
_BACKEND = _REPO / "src" / "gimbal-platform" / "backend"
sys.path.insert(0, str(_BACKEND))

from app.models.access_token import AccessToken
from app.models.auth_account import AuthAccount
from app.models.execution_runtime import ExecutorInstance

# (表, 模型, 列):全部加密列
TARGETS: tuple[tuple[str, type, str], ...] = (
    ("auth_accounts", AuthAccount, "password_enc"),
    ("access_tokens", AccessToken, "callback_secret"),
    ("executor_instances", ExecutorInstance, "auth_secret_enc"),
)
_BATCH = 500       # 按主键分页读,大表不整表进内存
_LIST_IDS = 20     # 每列最多列出的「解不开」行号


@dataclass
class ColumnReport:
    table: str
    column: str
    empty: int = 0            # 空值，不动
    rotated: int = 0          # 旧密钥可解（试跑 = 将重加密，正式 = 已重加密）
    already_new: int = 0      # 新密钥已解得开，原样跳过
    undecryptable: int = 0    # 两把都解不开，原样保留
    undecryptable_ids: list[int] = field(default_factory=list)


@dataclass
class RotateResult:
    reports: list[ColumnReport]
    applied: bool             # 正式跑且已提交
    detail: str = ""          # 中止原因（库未变更）


class VerificationError(RuntimeError):
    """回读校验不过：事务已回滚，库里没有任何变更。"""


def _opens(fernet: Fernet, enc: str) -> bytes | None:
    try:
        return fernet.decrypt(enc.encode())
    except InvalidToken:
        return None


async def _rows(db, model, col, batch_size: int):
    """按主键分页读 (行号, 密文)。整批取回再交出：消费方在同一连接上
    发 UPDATE 时没有挂起的游标。"""
    last_id = None
    while True:
        stmt = select(model.id, col).order_by(model.id).limit(batch_size)
        if last_id is not None:
            stmt = stmt.where(model.id > last_id)
        batch = list((await db.execute(stmt)).all())
        if not batch:
            return
        for row in batch:
            yield row
        last_id = batch[-1][0]


async def _verify(db, new: Fernet, expect: dict, broken: dict) -> None:
    """回读每一列：本次重加密的行，明文摘要对得上；其余非空行要么新
    密钥解得开，要么就是已登记「解不开」的那些。任何一处对不上都抛错。"""
    seen: set = set()
    for table, model, column in TARGETS:
        async for row_id, enc in _rows(db, model, getattr(model, column),
                                       _BATCH):
            if not enc:
                continue
            plain = _opens(new, enc)
            key = (table, row_id)
            if key in expect:
                seen.add(key)
                if plain is None or hashlib.sha256(plain).digest() != expect[key]:
                    raise VerificationError(
                        f"{table}.{column} 行 {row_id}：回读的明文与原值不一致")
            elif plain is None and row_id not in broken[table]:
                raise VerificationError(
                    f"{table}.{column} 行 {row_id}：新密钥解不开，"
                    "且不在已知解不开的行里")
    missing = len(expect) - len(seen)
    if missing:
        raise VerificationError(f"{missing} 行重加密后回读不到")


async def rotate(session_factory, *, old_key: str, new_key: str,
                 apply: bool, allow_undecryptable: bool = False) -> RotateResult:
    """重加密全部加密列。试跑只读；正式跑单事务，回读校验后提交。"""
    old, new = Fernet(old_key.encode()), Fernet(new_key.encode())
    reports: list[ColumnReport] = []
    expect: dict[tuple[str, int], bytes] = {}   # (表, 行号) → 明文摘要
    broken: dict[str, set[int]] = {}             # 表 → 两把都解不开的行号
    async with session_factory() as db:
        for table, model, column in TARGETS:
            rep = ColumnReport(table, column)
            reports.append(rep)
            broken[table] = set()
            async for row_id, enc in _rows(db, model, getattr(model, column),
                                           _BATCH):
                if not enc:
                    rep.empty += 1
                    continue
                if _opens(new, enc) is not None:
                    rep.already_new += 1
                    continue
                plain = _opens(old, enc)
                if plain is None:
                    rep.undecryptable += 1
                    broken[table].add(row_id)
                    if len(rep.undecryptable_ids) < _LIST_IDS:
                        rep.undecryptable_ids.append(row_id)
                    continue
                if apply:
                    # updated_at 显式保留原值：ORM 的 onupdate 会把它改成
                    # 现在，而这次没有任何用户可见的内容变化
                    await db.execute(
                        update(model).where(model.id == row_id).values(
                            {column: new.encrypt(plain).decode(),
                             "updated_at": model.updated_at}))
                    expect[(table, row_id)] = hashlib.sha256(plain).digest()
                rep.rotated += 1

        if not apply:
            return RotateResult(reports, applied=False)
        stuck = sum(r.undecryptable for r in reports)
        if stuck and not allow_undecryptable:
            return RotateResult(
                reports, applied=False,
                detail=f"{stuck} 行两把密钥都解不开（明细见上表）；"
                       "确认这些行可以重录后，加 --allow-undecryptable 重跑")
        await _verify(db, new, expect, broken)
        await db.commit()
    return RotateResult(reports, applied=True)


def check_keys(old_key: str, new_key: str, ephemeral: bool) -> str | None:
    """两把密钥的前置检查；返回中止原因，None = 可以继续。"""
    try:
        Fernet(old_key.encode())
    except (TypeError, ValueError):
        return "旧密钥不是合法的 Fernet 密钥（urlsafe base64 的 32 字节）"
    if ephemeral or not new_key:
        return ("backend/.env 里没有配置 FERNET_KEY（settings 生成了仅本进程"
                "有效的临时密钥）——先把新密钥写进去")
    try:
        Fernet(new_key.encode())
    except (TypeError, ValueError):
        return "backend/.env 里的 FERNET_KEY 不是合法的 Fernet 密钥"
    if new_key == old_key:
        return "新旧密钥相同，没有可轮换的内容"
    return None


def _old_key(path: Path | None) -> str:
    """旧密钥:文件里只有密钥一行,或是一份含 ``FERNET_KEY=`` 行的 env
    文件(免得把密钥复制来复制去);没给文件就读环境变量。"""
    if path is not None:
        text = path.read_text(encoding="utf-8")
    else:
        import os
        text = os.environ.get("GIMBAL_OLD_FERNET_KEY") or ""
    key = ""
    for line in text.splitlines():
        if line.strip().startswith("FERNET_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        key = text.strip()
    if not key:
        raise SystemExit(
            "没有拿到旧密钥：用 --old-key-file <文件> 或环境变量 "
            "GIMBAL_OLD_FERNET_KEY 传入（不要走命令行参数）")
    return key


def _print_report(result: RotateResult) -> None:
    if result.applied:
        mode = "已提交"
    elif result.detail:
        mode = "已中止，库未变更"
    else:
        mode = "试跑，库未变更"
    print(f"FERNET_KEY 重加密：{mode}")
    print(f"{'table':<20}{'column':<18}{'rotated':>9}{'already_new':>13}"
          f"{'undecryptable':>16}{'empty':>8}")
    for r in result.reports:
        print(f"{r.table:<20}{r.column:<18}{r.rotated:>9}{r.already_new:>13}"
              f"{r.undecryptable:>16}{r.empty:>8}")
        if r.undecryptable:
            more = "…" if r.undecryptable > len(r.undecryptable_ids) else ""
            print(f"{'':<20}解不开的行号：{r.undecryptable_ids}{more}")
    if result.applied:
        print("回读校验通过。可以启动后端；启动后让成员刷新已打开的数据集"
              "页面再保存（旧页面上保存会清空该数据集的敏感列）")
    elif result.detail:
        print(f"中止：{result.detail}")
    else:
        print("试跑不改库；确认数字后加 --apply 正式跑")


async def run(session_factory, *, old_key: str, new_key: str,
             ephemeral: bool = False, apply: bool = False,
             allow_undecryptable: bool = False
             ) -> tuple[int, RotateResult | None, str]:
    """一次完整执行：前置检查 → 重加密。返回 (退出码, 报告, 说明)。

    退出码：0 完成（试跑，或正式跑并已提交）；2 密钥前置检查不过；
    3 正式跑中止 —— 有两把都解不开的行且未放行，库未变更；
    4 回读校验不过，事务已回滚，库未变更。
    """
    reason = check_keys(old_key, new_key, ephemeral)
    if reason:
        return 2, None, f"中止：{reason}"
    try:
        result = await rotate(
            session_factory, old_key=old_key, new_key=new_key, apply=apply,
            allow_undecryptable=allow_undecryptable)
    except VerificationError as exc:
        return 4, None, (f"中止：回读校验不过，事务已回滚（库里没有任何变更）："
                         f"{exc}")
    return (3 if (apply and result.detail) else 0), result, ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="FERNET_KEY 轮换：旧密钥解、新密钥重新加密全部加密列")
    parser.add_argument("--old-key-file", type=Path,
                        help="旧密钥所在文件：只有密钥一行，或含 FERNET_KEY= "
                             "行的 env 文件；不给则读环境变量 "
                             "GIMBAL_OLD_FERNET_KEY")
    parser.add_argument("--apply", action="store_true",
                        help="正式写库（缺省只统计）")
    parser.add_argument("--allow-undecryptable", action="store_true",
                        help="两把密钥都解不开的行原样保留并继续（缺省中止）")
    args = parser.parse_args(argv)

    old_key = _old_key(args.old_key_file)
    from app.core.config import settings
    from app.core.db import SessionLocal
    code, result, message = asyncio.run(run(
        SessionLocal, old_key=old_key, new_key=settings.FERNET_KEY,
        ephemeral=bool(getattr(settings, "FERNET_KEY_EPHEMERAL", False)),
        apply=args.apply, allow_undecryptable=args.allow_undecryptable))
    if result is not None:
        _print_report(result)
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
