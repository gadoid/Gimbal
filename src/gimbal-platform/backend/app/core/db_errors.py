"""数据库完整性报错的读法 —— 驱动差异只在这里认。

本服务跑在 asyncpg 上:``sqlalchemy.exc.IntegrityError.orig`` 是适配层的异常
(``AsyncAdapt_asyncpg_dbapi.IntegrityError``),只有 ``pgcode`` / ``sqlstate``,
**不带** ``constraint_name`` —— 那是 psycopg 的形状。名字在被它包装的 asyncpg
异常(``__cause__``:适配层重新抛出时留下的)上;再退一步从话里取。

「按约束名分派」的几处此前各写了一遍、都照 psycopg 的形状取,在这套驱动下恒
取到空串、一直走的是兜底分支(默认位并发冲突被报成「同名账户已存在」、条目名
竞态被报成「场景 ID 已存在」……)—— 既有单测用的是带名字的假异常,没碰过真库。
并到这一处(台账 §3.178);真库上的证据在 ``tests/test_integrity_constraint_name.py``。
"""
from __future__ import annotations

import re

#: asyncpg / psycopg 的话里约束名的写法:``… violates … constraint "名字" …``
_CONSTRAINT_IN_TEXT = re.compile(r'constraint "([^"]+)"')


def constraint_name(e: BaseException) -> str:
    """``IntegrityError`` 里的约束名(唯一索引 / 唯一约束 / 外键 / CHECK 同一个
    口子);取不到 = 空串,调用方按各自的兜底办。

    三路依次:① psycopg 的形状(``orig.constraint_name`` 或
    ``orig.diag.constraint_name``);② 被包装的 asyncpg 异常上的 —— 不依赖
    报错话的文字(库端的 locale 改了话就变了,名字不会);③ 话里的。"""
    orig = getattr(e, "orig", None)
    name = (getattr(orig, "constraint_name", None)
            or getattr(getattr(orig, "diag", None), "constraint_name", None)
            or getattr(getattr(orig, "__cause__", None), "constraint_name", None))
    if not name:
        hit = _CONSTRAINT_IN_TEXT.search(str(e))
        name = hit.group(1) if hit else ""
    return str(name or "")
