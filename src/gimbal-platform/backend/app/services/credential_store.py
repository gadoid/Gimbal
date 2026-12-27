"""凭证行写服务(UPC M3 0073,计划切片 3A):``auth_accounts`` 的唯一写入口。

个人池与项目池共用本服务。契约:``password`` / ``token_type`` /
``expires_in`` / ``account_fields`` / ``system`` / ``env`` / ``username``
任一**实际变更**在同一 UPDATE 递增 ``credential_version``;
``is_default`` 与时间戳不推进(设默认不迫使在途解析失配 —— 与
0072「只设默认不推进其他配置版本」同理由)。3B 的秘密装载按
``WHERE id=:id AND credential_version=:v`` 命中,握手在账户行锁下
复验同一版本,任何绕开本服务的直写都会破坏这对谓词。

写面三件:

* :func:`new_account` —— INSERT 面(credential_version 恒从 0 起,
  不接受调用方指定);
* :func:`set_default` —— 设默认(同池同 system 旧默认原子清除;
  不推进版本);
* :func:`stage_update` —— 更新面,提交前调用:内容列有实变更的行在
  同一 ORM UPDATE 里带上 ``credential_version = credential_version + 1``
  (SQL 表达式赋值,行锁下原子自增;同值重写不算变更)。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.auth_account import AuthAccount

# 内容列(任一实变更递增版本;is_default/时间戳不在内)
CREDENTIAL_CONTENT_COLUMNS: tuple[str, ...] = (
    "system", "env_id", "username", "password_enc",
    "token_type", "expires_in", "account_fields",
)


def new_account(**column_values: Any) -> AuthAccount:
    """创建凭证行(INSERT 面统一入口):版本恒从 0 起。"""
    if "credential_version" in column_values:
        raise ValueError(
            "credential_store.new_account: credential_version 不可由调用方指定")
    return AuthAccount(**column_values)


async def set_default(
    db: AsyncSession, account: AuthAccount, *, system: str | None = None,
) -> None:
    """置为同池同 system 的默认账户(旧默认原子清除;不推进版本)。

    ``system`` = 清位的系统,缺省取账户当前的。**改所属系统的写面须传改后的
    系统,并在改动账户行之前调**(2026-12-26 第五轮评审 P2-02):清位是一条
    UPDATE,排在改动之后发会触发 autoflush,把待提交的改动提前写出去 —— 账户
    还带着默认位迁到已有默认的系统时撞唯一约束成了 500;不撞的时候提前写出的
    那一版不带版本递增(实体坐标改了、凭证版本不动)。"""
    pool = (
        AuthAccount.owner_id == account.owner_id
        if account.project_id is None
        else AuthAccount.project_id == account.project_id
    )
    await db.execute(
        update(AuthAccount).where(
            pool,
            AuthAccount.system == (account.system if system is None else system),
            AuthAccount.id != account.id,
            AuthAccount.is_default.is_(True),
        ).values(is_default=False))
    account.is_default = True


def _content_changed(account: AuthAccount) -> bool:
    """内容列是否有**实际**变更(同值重写不算 —— 历史比对 added/deleted)。"""
    state = sa_inspect(account)
    for col in CREDENTIAL_CONTENT_COLUMNS:
        hist = state.attrs[col].history
        if not hist.has_changes():
            continue
        if (hist.deleted and len(hist.added) == len(hist.deleted)
                and all(a == d for a, d in zip(hist.added, hist.deleted))):
            continue  # 同值重写:不算变更、不推进
        return True
    return False


def stage_update(*accounts: AuthAccount) -> None:
    """更新面:提交前对每个脏行判内容变更,变更者同一 UPDATE 自增版本。"""
    for account in accounts:
        if _content_changed(account):
            account.credential_version = AuthAccount.credential_version + 1
