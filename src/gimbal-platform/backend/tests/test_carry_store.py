"""carry 值层两表 — 行存在即注入;{"value": null} 显式空;行不存在=未配置
(spec §3.1)。计划切片 5(0074):value JSONB + 墓碑 —— 读写统一 union
条目({"value"} | {"removed"});裸值(str/None)兼容形态按值行收。
env 覆盖维已退役(§8.4,2026-11-17)—— 原稀疏覆盖用例随 0058 移除。"""
from __future__ import annotations

from sqlalchemy import select

from app.core import db as db_module
from app.models.carry_binding import CarryServiceBinding
from app.services import carry_store


async def test_put_get_bindings_roundtrip(fresh_db):
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(db, "fin-service",
                                       {"$.remark": "压测-张三",
                                        "$.notifyUsers": None},
                                       updated_by_id=None, updated_by_name="alice")
        await db.commit()
    async with db_module.SessionLocal() as db:
        got = await carry_store.get_bindings(db, "fin-service")
    # 计划切片 5:读回 union 条目(None 值行 = 显式 JSON null)
    assert got == {"$.remark": {"value": "压测-张三"},
                   "$.notifyUsers": {"value": None}}


async def test_put_replaces_whole_row_set(fresh_db):
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(db, "s", {"$.a": "1", "$.b": "2"}, updated_by_id=None, updated_by_name="u")
        await carry_store.put_bindings(db, "s", {"$.a": "1x"}, updated_by_id=None, updated_by_name="u")
        await db.commit()
        assert await carry_store.get_bindings(db, "s") == {"$.a": {"value": "1x"}}


async def test_defaults_null_semantics(fresh_db):
    async with db_module.SessionLocal() as db:
        await carry_store.put_defaults(db, {"$.appCode": "TRACE-V2",
                                            "$.remark": None},
                                       updated_by_id=None, updated_by_name="bob")
        await db.commit()
        defaults = await carry_store.get_defaults(db)
    assert defaults == {"$.appCode": {"value": "TRACE-V2"},
                        "$.remark": {"value": None}}
    # 行不存在才是"未配置":键不在 dict 里
    assert "$.absent" not in defaults


async def test_tombstone_row_and_union_shapes(fresh_db):
    """计划切片 5:墓碑行(SQL NULL + removed)与显式 null 是两个事实;
    union 两形读写,裸值兼容收值行;墓碑行替换值行、值行替换墓碑。"""
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(db, "t-svc", {
            "$.v": {"value": {"k": 1}},          # 对象值
            "$.n": {"value": None},              # 显式 JSON null
            "$.d": {"removed": True},            # 墓碑
        }, updated_by_id=None, updated_by_name="u")
        await db.commit()
        rows = (await db.execute(
            select(CarryServiceBinding))).scalars().all()
    got = {r.field_path: r for r in rows}
    # 墓碑 = SQL NULL + removed(计划切片 5 请求形状表:绕过 ORM 对
    # None 的 JSON 编码);显式 null = JSONB null + removed=false
    assert got["$.d"].removed is True and got["$.d"].value is None
    assert got["$.n"].removed is False and got["$.n"].value is None
    assert got["$.v"].value == {"k": 1}
    async with db_module.SessionLocal() as db:
        # 裸值兼容形态 → 值行;墓碑原位替换值行(整表替换:其余键随写集)
        await carry_store.put_bindings(
            db, "t-svc", {"$.v": {"removed": True},
                          "$.n": {"value": None},
                          "$.d": {"value": "back"}},   # 值行替换墓碑
            updated_by_id=None, updated_by_name="u")
        await db.commit()
        got2 = await carry_store.get_bindings(db, "t-svc")
    assert got2 == {"$.n": {"value": None}, "$.v": {"removed": True},
                    "$.d": {"value": "back"}}


async def test_pointer_key_normalization(fresh_db):
    """计划切片 5 JSON Pointer:~0/~1 解码、落 $. 面形;段内字面点/
    空段/数组下标段拒绝;归一碰撞拒绝。"""
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(db, "p-svc", {
            "/a/b": {"value": 1},          # → $.a.b
            "/a~1b": {"value": 2},         # 段内字面 / → $.a/b
            "/x~0y": {"value": 3},         # 段内字面 ~ → $.x~y
        }, updated_by_id=None, updated_by_name="u")
        await db.commit()
        got = await carry_store.get_bindings(db, "p-svc")
    assert got == {"$.a.b": {"value": 1}, "$.a/b": {"value": 2},
                   "$.x~y": {"value": 3}}
    for bad in ("/a.b", "/a//b", "/a/0", "/a~2b", "/"):
        try:
            carry_store.normalize_path_key(bad)
        except carry_store.CarryPathError:
            pass
        else:
            raise AssertionError(f"pointer should be rejected: {bad!r}")
    # 归一碰撞:/a/b 与 $.a.b 同址
    try:
        carry_store._normalize_entries({"/a/b": {"value": 1},
                                        "$.a.b": {"value": 2}})
    except carry_store.CarryPathError:
        pass
    else:
        raise AssertionError("duplicate normalized key should be rejected")
