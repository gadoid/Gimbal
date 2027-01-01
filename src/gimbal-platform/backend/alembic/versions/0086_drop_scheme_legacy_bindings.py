"""剥离兼容层批 2(0086):方案旧绑定三件套退役(用户拍板「可以改数据
结构,但要剥离兼容层」;台账 §3.210)。

批 1 已统一换用语义;本片拆物理结构 —— ``composer_run_schemes`` 的
旧绑定三件套(列 / FK / 索引 / CHECK / payload 键)退役:

* ``account_combo_id`` 列 + 复合 FK ``fk_scheme_combo_zone`` + 索引
  ``ix_scheme_combo_zone``;
* ``exec_config_id`` 列 + FK ``fk_scheme_exec_config`` + 索引
  ``ix_scheme_exec_config``;
* payload 的 ``serviceBindings`` 键(jsonb ``- 'serviceBindings'``,值
  不再有方案侧消费者);
* ``ck_scheme_combo_repair`` CHECK 重建为「ready ⇒ 无原因;blocked ⇒
  组合绑定空」之外的收敛形态 —— blocked 的唯一成因(组合绑定)随列
  消失,约束收敛为修复状态自身的自洽(ready ⇒ reason IS NULL;
  blocked ⇒ reason IS NOT NULL;存量 blocked 非零已被防护拦下,这里
  只兜底清防护放行后的零星残行)。

**存量防护**:三类绑定任一非零 → RuntimeError 中止迁移并点名计数与
处置指引(先跑 ``scripts/audit_scheme_writes.py`` 盘点、把旧方案显式
固定/绑定清除后再升)。blocked 状态行同样非零即中止(评审 P2-01:升级
把它清成 ready 是不可逆的状态变化 —— 人工先解绑组合让修复链路自愈,
迁移不代改状态)。两台开发库盘点均为零(台账 §3.192),:8188
部署前先跑同一脚本确认。

fresh 链守卫(0063/0075 同款纪律):baseline create_all 按当前模型
建表(列已不在),整体空转 —— 存量清洗也只在升级腿发生。

downgrade(有损):旧绑定数据不可复活;仅还原列 / FK / 索引 / 旧
CHECK 形态(列可空、无数据回填)。schema 演进单向,回退 = 回退应用
版本 + 不降库(075 起的一贯口径)。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0086_drop_scheme_legacy_bindings"
down_revision = "0085_integration_consent_blocks"
branch_labels = None
depends_on = None

_TABLE = "composer_run_schemes"

#: 旧 CHECK(0068 原文;blocked ⇒ 组合绑定空的谓词引用了被删的列)
_OLD_CHECK = ("(repair_status = 'ready' AND repair_reason IS NULL) "
              "OR (repair_status = 'blocked' AND account_combo_id IS NULL "
              "AND repair_reason IS NOT NULL AND repair_reason IN ("
              "'combo_missing', 'combo_cross_zone', "
              "'combo_dependency_invalid'))")
#: 新 CHECK:收敛为修复状态自洽(blocked 的组合成因随列退役,历史行清 ready)
_NEW_CHECK = ("(repair_status = 'ready' AND repair_reason IS NULL) "
              "OR (repair_status = 'blocked' AND repair_reason IS NOT NULL)")


def _cols(bind) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(_TABLE)}


def _fks(bind) -> set[str]:
    return {fk["name"] for fk in sa.inspect(bind).get_foreign_keys(_TABLE)
            if fk.get("name")}


def _indexes(bind) -> set[str]:
    return {i["name"] for i in sa.inspect(bind).get_indexes(_TABLE)}


def _checks(bind) -> set[str]:
    return {c["name"] for c in
            sa.inspect(bind).get_check_constraints(_TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    # fresh 链守卫:baseline 按当前模型 create_all(列已不在)→ 空转
    cols = _cols(bind)
    if not ({"account_combo_id", "exec_config_id"} & cols) \
            and "ck_scheme_combo_repair" not in _checks(bind):
        return

    # 存量防护:三类绑定非零 → 中止并报数(先盘点/清除,再升)。
    # (直接用 bind 的连接执行 —— alembic 已开着事务,不再嵌套 begin)
    if "account_combo_id" in cols:
        n_combo = bind.execute(sa.text(
            f"SELECT count(*) FROM {_TABLE}"
            " WHERE account_combo_id IS NOT NULL")).scalar_one()
        if n_combo:
            raise RuntimeError(
                f"retire_scheme_legacy_bindings: {n_combo} 行带"
                " account_combo_id(方案直绑组合)—— 盘点"
                " scripts/audit_scheme_writes.py 后先在应用里清除"
                "绑定再升级;本迁移不代拆业务引用")
    if "exec_config_id" in cols:
        n_pin = bind.execute(sa.text(
            f"SELECT count(*) FROM {_TABLE}"
            " WHERE exec_config_id IS NOT NULL")).scalar_one()
        if n_pin:
            raise RuntimeError(
                f"retire_scheme_legacy_bindings: {n_pin} 行带"
                " exec_config_id(方案固定执行配置)—— 同一处置:"
                " 先解绑(release_scheme_pins / 应用面)再升级")
    n_bind = bind.execute(sa.text(
        f"SELECT count(*) FROM {_TABLE}"
        " WHERE payload ? 'serviceBindings'"
        "  AND payload->'serviceBindings' IS NOT NULL"
        "  AND payload->>'serviceBindings' NOT IN ('', 'null', '{}')"
    )).scalar_one()
    if n_bind:
        raise RuntimeError(
            f"retire_scheme_legacy_bindings: {n_bind} 行 payload 带"
            " serviceBindings(方案服务绑定)—— 同一处置,先清除再升级")
    # 评审 P2-01 修:历史 blocked 行是状态变化(升级后 ready、降级回不去)——
    # 非零即中止,由人工先在应用里处置(解绑组合后 0068 的自愈链路会把
    # blocked 转 ready,revision 正常推进);此前无条件清 ready,静默且不可逆
    if "account_combo_id" in cols:
        n_blocked = bind.execute(sa.text(
            f"SELECT count(*) FROM {_TABLE}"
            " WHERE repair_status = 'blocked'")).scalar_one()
        if n_blocked:
            raise RuntimeError(
                f"retire_scheme_legacy_bindings: {n_blocked} 行方案处于"
                " blocked(组合绑定受阻)—— 先在应用里解除其组合绑定"
                "(blocked 随修复链路自愈为 ready)再升级;本迁移不代改状态")

    # ① 兜底:清零星残行的 blocked(防护已拦下非零;这里只处理竞态窗口
    # 内 0→1 的理论可能,正常升级到这一步时 blocked 恒为 0 行)
    bind.execute(sa.text(
        f"UPDATE {_TABLE} SET repair_status = 'ready',"
        " repair_reason = NULL WHERE repair_status = 'blocked'"))

    # ② 摘旧 CHECK → 放新 CHECK(约束收敛)
    if "ck_scheme_combo_repair" in _checks(bind):
        op.drop_constraint("ck_scheme_combo_repair", _TABLE,
                           type_="check")
    if "ck_scheme_combo_repair" not in _checks(bind):
        op.create_check_constraint("ck_scheme_combo_repair", _TABLE,
                                   _NEW_CHECK)

    # ③ 摘 FK / 索引 / 列(exec_config_id)
    fks = _fks(bind)
    if "fk_scheme_exec_config" in fks:
        op.drop_constraint("fk_scheme_exec_config", _TABLE,
                           type_="foreignkey")
    if "ix_scheme_exec_config" in _indexes(bind):
        op.drop_index("ix_scheme_exec_config", table_name=_TABLE)
    if "exec_config_id" in _cols(bind):
        op.drop_column(_TABLE, "exec_config_id")

    # ④ 摘 FK / 索引 / 列(account_combo_id)
    if "fk_scheme_combo_zone" in _fks(bind):
        op.drop_constraint("fk_scheme_combo_zone", _TABLE,
                           type_="foreignkey")
    if "ix_scheme_combo_zone" in _indexes(bind):
        op.drop_index("ix_scheme_combo_zone", table_name=_TABLE)
    if "account_combo_id" in _cols(bind):
        op.drop_column(_TABLE, "account_combo_id")

    # ⑤ payload 剥 serviceBindings 键(存量防护已保证非空集为零,空集照剥)
    bind.execute(sa.text(
        f"UPDATE {_TABLE} SET payload = payload - 'serviceBindings'"))


def downgrade() -> None:
    bind = op.get_bind()
    # 有损回退:还原形态,不回填数据(075 起的一贯口径)
    if "account_combo_id" not in _cols(bind):
        op.add_column(_TABLE, sa.Column("account_combo_id",
                                        sa.Integer(), nullable=True))
    if "exec_config_id" not in _cols(bind):
        op.add_column(_TABLE, sa.Column("exec_config_id",
                                        sa.Integer(), nullable=True))
    if "ck_scheme_combo_repair" in _checks(bind):
        op.drop_constraint("ck_scheme_combo_repair", _TABLE, type_="check")
    op.create_check_constraint("ck_scheme_combo_repair", _TABLE,
                               _OLD_CHECK)
    if "ix_scheme_exec_config" not in _indexes(bind):
        op.create_index("ix_scheme_exec_config", _TABLE, ["exec_config_id"])
    if "fk_scheme_exec_config" not in _fks(bind):
        op.create_foreign_key("fk_scheme_exec_config", _TABLE,
                              "exec_configs", ["exec_config_id"], ["id"],
                              ondelete="NO ACTION")
    if "ix_scheme_combo_zone" not in _indexes(bind):
        op.create_index("ix_scheme_combo_zone", _TABLE,
                        ["project_id", "account_combo_id"])
    if "fk_scheme_combo_zone" not in _fks(bind):
        op.create_foreign_key("fk_scheme_combo_zone", _TABLE,
                              "account_combos",
                              ["project_id", "account_combo_id"],
                              ["project_id", "id"],
                              ondelete="NO ACTION", deferrable=True,
                              initially="IMMEDIATE")
