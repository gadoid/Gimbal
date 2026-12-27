"""0083:执行配置引用组合(第四步第一片 · 台账 §3.177)。

* ``account_combos.kind``:两代组合同表 —— ``service_alias``(原有组合,一条
  一服务,只挂运行方案外键)/ ``participant``(参与者组合:一个系统、每个基础
  服务一条参与者映射,只给执行配置条目引用)。存量行升级后一律原有组合
  (server_default),旧行为不变;CHECK ``ck_account_combos_kind`` 钉住取值。
* ``exec_config_combo_refs``:执行配置条目 → 参与者组合的引用,显式列(与
  ``composer_run_schemes.account_combo_id`` 同一原则:引用只存显式列,引用
  统计不扫 payload)。一行 = 一条配置的一个服务条目引用一个参与者组合;
  创建 / PATCH / 复制在同一事务里整份重写。
  - FK ``fk_exec_config_combo_refs_config`` ON DELETE CASCADE:删配置,引用
    随之消失;
  - FK ``fk_exec_config_combo_refs_combo`` ON DELETE NO ACTION:被引用的组合
    删不掉 —— 删除面先查、报 409 ``account_combo_in_use``,库层兜底。同区
    校验在应用层(执行配置是个人 / 项目共用单表,套不上复合外键)。
  - 索引 ``ix_exec_config_combo_refs_combo``:删除闸与被引用计数的反查。

存量库里没有任何引用行;回退本切片的代码而不降库时,旧代码不读 ``kind``、
不读新表,照常成立。fresh 链(baseline 按当前模型 create_all)天然就位,
守卫空转。

三件(kind 列 / CHECK / 新表)各按存在性守卫:迁移用例的时代造形可能只摘掉
其中一件,升到 head 时把缺的那件真实补上 —— 终态恒等于模型形状。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0083_exec_config_combo_refs"
down_revision = "0082_run_scheme_exec_config"
branch_labels = None
depends_on = None

_COMBOS = "account_combos"
_COLUMN = "kind"
_CHECK = "ck_account_combos_kind"
_TABLE = "exec_config_combo_refs"
_INDEX = "ix_exec_config_combo_refs_combo"
_FK_CONFIG = "fk_exec_config_combo_refs_config"
_FK_COMBO = "fk_exec_config_combo_refs_combo"


def _has_column(insp) -> bool:
    return _COLUMN in {c["name"] for c in insp.get_columns(_COMBOS)}


def _has_check(insp) -> bool:
    return _CHECK in {c["name"] for c in insp.get_check_constraints(_COMBOS)}


def _has_table(insp) -> bool:
    return _TABLE in insp.get_table_names()


def _has_index(insp) -> bool:
    return _INDEX in {i["name"] for i in insp.get_indexes(_TABLE)}


def _has_fk(insp) -> bool:
    return any(fk.get("name") == _FK_COMBO
               for fk in insp.get_foreign_keys(_TABLE))


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not _has_column(insp):
        op.add_column(_COMBOS, sa.Column(
            _COLUMN, sa.String(16), nullable=False,
            server_default=sa.text("'service_alias'")))
    if not _has_check(insp):
        op.create_check_constraint(
            _CHECK, _COMBOS, "kind IN ('service_alias', 'participant')")
    if not _has_table(insp):
        op.create_table(
            _TABLE,
            sa.Column("exec_config_id", sa.Integer(), nullable=False),
            sa.Column("service", sa.String(length=128), nullable=False),
            sa.Column("combo_id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(
                ["exec_config_id"], ["exec_configs.id"],
                name=_FK_CONFIG, ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["combo_id"], ["account_combos.id"],
                name=_FK_COMBO, ondelete="NO ACTION"),
            sa.PrimaryKeyConstraint("exec_config_id", "service"),
        )
    if not _has_index(insp):
        op.create_index(_INDEX, _TABLE, ["combo_id"])


def downgrade() -> None:
    """对称降级:引用关系随表丢失;组合不再分代(参与者组合的行降后与原有
    组合同形,旧代码不读它的条目 —— 页面上是空条目的组合)。"""
    insp = sa.inspect(op.get_bind())
    if _has_table(insp):
        if _has_index(insp):
            op.drop_index(_INDEX, table_name=_TABLE)
        if _has_fk(insp):
            op.drop_constraint(_FK_COMBO, _TABLE, type_="foreignkey")
        op.drop_table(_TABLE)
    if _has_check(insp):
        op.drop_constraint(_CHECK, _COMBOS, type_="check")
    if _has_column(insp):
        op.drop_column(_COMBOS, _COLUMN)
