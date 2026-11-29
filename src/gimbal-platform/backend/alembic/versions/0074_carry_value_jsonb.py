"""UPC M3 计划切片 5(0074):carry 值 JSONB 化 + 墓碑。

单链 0073 → 0074。两张 carry 值表(carry_service_bindings /
carry_global_defaults)同形迁移:

* **value Text → JSONB**(模型 ``JsonVar`` 的 PG 形态)。存量行按
  计划切片 5 请求形状表保语义:
  ``USING CASE WHEN value IS NULL THEN 'null'::jsonb ELSE to_jsonb(value) END``
  —— 旧显式 null 行(value IS NULL)落 JSONB 'null'(removed=false,
  显式覆盖为空值);旧文本行 ``to_jsonb(text)`` 落 JSON 字符串(保留
  原文本字符串语义,注入面宽松转换不变)。
* **新列 removed**(boolean NOT NULL DEFAULT false):墓碑标记。
  墓碑行 value 为 **SQL NULL** = 「删除此坐标」,更粗层的值不再透出,
  细粒度层仍可重新定义(merge 语义在 carry_injection.merge_carry_tiers)。
* **CHECK**(文本单源 = ``app.models.carry_binding._TOMBSTONE_CK``,
  迁移与 create_all 两路径同形):
  ``(removed AND value IS NULL) OR (NOT removed AND value IS NOT NULL)``
  —— 墓碑与值行互斥,一坐标一事实。迁移在加约束前无存量违规行
  (旧 NULL 已全数转 JSON null + removed=false)。
* 坐标唯一约束不变(uq_carry_svc_path / uq_carry_default_path)——
  墓碑行占同一坐标,值行与墓碑行不可并存,一坐标一事实由唯一约束
  与 CHECK 共同保证。

downgrade(有损):删 CHECK → 删 removed → 删墓碑行(旧模型无法
表达)→ value 回 Text(``jsonb_typeof='null'`` 还原 NULL 显式空;
字符串取标量;对象/数组/数字/布尔为 0074 后新形态,退化为 JSON
文本)。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from app.models.carry_binding import _TOMBSTONE_CK

revision = "0074_carry_value_jsonb"
down_revision = "0073_execution_platform"


def _has_column(bind, table: str, column: str) -> bool:
    return column in {
        c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    # fresh 链守卫(0063 同款纪律,逐表):baseline create_all 已是终态
    # (JSONB + removed + CHECK),该表空转 —— 终态墓碑行的 SQL NULL
    # 不可再过 value 改型 CASE(会误转 JSON null 违 CHECK)
    for table, ck in (("carry_service_bindings", "ck_carry_svc_tombstone"),
                      ("carry_global_defaults", "ck_carry_default_tombstone")):
        if _has_column(bind, table, "removed"):
            continue
        # 旧值保语义:NULL(旧显式空)→ JSON null;文本 → JSON 字符串
        op.execute(sa.text(
            f"ALTER TABLE {table} ALTER COLUMN value TYPE JSONB "
            "USING CASE WHEN value IS NULL THEN 'null'::jsonb "
            "ELSE to_jsonb(value) END"))
        op.execute(sa.text(
            f"ALTER TABLE {table} ADD COLUMN removed boolean"
            " NOT NULL DEFAULT false"))
        # CHECK 文本单源 = app.models.carry_binding._TOMBSTONE_CK
        # (常量已含成对括号;CHECK 语法定级再包一层)
        op.execute(sa.text(
            f"ALTER TABLE {table} ADD CONSTRAINT {ck} CHECK ({_TOMBSTONE_CK})"))


def downgrade() -> None:
    for table, ck in (("carry_service_bindings", "ck_carry_svc_tombstone"),
                      ("carry_global_defaults", "ck_carry_default_tombstone")):
        op.execute(sa.text(f"ALTER TABLE {table} DROP CONSTRAINT {ck}"))
        # 墓碑行旧模型无法表达(有损,downgrade 仅回退链用)
        op.execute(sa.text(f"DELETE FROM {table} WHERE removed"))
        op.execute(sa.text(f"ALTER TABLE {table} DROP COLUMN removed"))
        # JSON null(jsonb_typeof='null' —— SQL NULL 在 DELETE 墓碑后
        # 已不存在)→ NULL 旧显式空;字符串取标量;其余新形态(对象/
        # 数组/数字/布尔)退化为 JSON 文本
        op.execute(sa.text(
            f"ALTER TABLE {table} ALTER COLUMN value TYPE TEXT "
            "USING CASE WHEN value IS NULL THEN NULL "
            "WHEN jsonb_typeof(value) = 'null' THEN NULL "
            "WHEN jsonb_typeof(value) = 'string' THEN value #>> '{}' "
            "ELSE value::text END"))
