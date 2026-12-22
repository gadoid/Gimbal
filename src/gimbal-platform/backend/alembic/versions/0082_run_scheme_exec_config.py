"""0082:运行方案可固定一份执行配置(Q04,第三步第二片 · 台账 §3.141)。

* ``composer_run_schemes.exec_config_id``:可空,引用 ``exec_configs.id``
  —— 方案固定执行配置的唯一持久化事实(显式列,与 ``account_combo_id``
  同款;不进 payload)。NULL = 不固定,运行时跟场景所属项目的默认行
  (现有行为不变)。
* FK ``fk_scheme_exec_config`` ON DELETE NO ACTION:被方案固定的配置行不可删
  —— 删除面先查、报 409 ``exec_config_in_use``(库层兜底)。「固定」不会
  因为配置被删而静默变成「不固定」。
* 索引 ``ix_scheme_exec_config``:删除闸的反查。

存量行升级后一律 NULL(= 不固定),旧行为不变;回退本切片的代码而不降库
时,旧代码不读这列,照常成立。fresh 链(baseline 按当前模型 create_all)
天然就位,守卫空转。

三件(列 / 外键 / 索引)各按存在性守卫:迁移用例的时代造形可能只摘掉其中
一件(测试里的旧窗口降级会 drop exec_configs,须先摘外键),升到 head 时
把缺的那件真实补上 —— 终态恒等于模型形状。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0082_run_scheme_exec_config"
down_revision = "0081_project_join"
branch_labels = None
depends_on = None

_TABLE = "composer_run_schemes"
_COLUMN = "exec_config_id"
_FK = "fk_scheme_exec_config"
_INDEX = "ix_scheme_exec_config"


def _has_column(insp) -> bool:
    return _COLUMN in {c["name"] for c in insp.get_columns(_TABLE)}


def _has_fk(insp) -> bool:
    return any(fk.get("name") == _FK
               for fk in insp.get_foreign_keys(_TABLE))


def _has_index(insp) -> bool:
    return _INDEX in {i["name"] for i in insp.get_indexes(_TABLE)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not _has_column(insp):
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.Integer(), nullable=True))
    if not _has_fk(insp):
        op.create_foreign_key(_FK, _TABLE, "exec_configs", [_COLUMN], ["id"],
                              ondelete="NO ACTION")
    if not _has_index(insp):
        op.create_index(_INDEX, _TABLE, [_COLUMN])


def downgrade() -> None:
    """对称降级:方案不再固定执行配置(固定关系随之丢失)。"""
    insp = sa.inspect(op.get_bind())
    if _has_index(insp):
        op.drop_index(_INDEX, table_name=_TABLE)
    if _has_fk(insp):
        op.drop_constraint(_FK, _TABLE, type_="foreignkey")
    if _has_column(insp):
        op.drop_column(_TABLE, _COLUMN)
