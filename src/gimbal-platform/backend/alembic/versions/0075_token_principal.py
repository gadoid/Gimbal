"""UPC M3 计划切片 6(0075):AccessToken 问责主体 principal_id。

单链 0074 → 0075。两类令牌统一问责主体,不留影子列、不留双主体
并存期(全部读写点随本片切到 ``principal_id``):

* **存量访问令牌不迁移**:审计条数(action ``token.dispose``,detail
  带 count)后清空 ``access_tokens``(scopes 随 CASCADE);模板行
  ``integration_tasks.token_id`` 与 ``webhook_deliveries.token_id``
  显式置空(executions 已在 0073 清空,引用 FK 本就 SET NULL)。用户
  重新签发并重新注册模板回调。
* **user_id 直接改名 principal_id**(RENAME COLUMN,无影子列):
  NOT NULL,FK ``users`` 由 CASCADE 改 **NO ACTION** —— 删用户必须
  先处置名下令牌,直接 SQL 整笔拒绝(CASCADE 会先级联删令牌、约束
  检查不到任何行)。旧 FK(自动命名 ``access_tokens_user_id_fkey``)
  删除重建为 ``fk_access_tokens_principal``,目录里不留 user_id 残留。
* **holder_id 随迁移删除**:项目令牌的负责人 = ``principal_id`` 本尊
  (创建点从只写 holder_id 改为直接写 principal_id);
  ``holder_pending_id`` 保留 —— 只记录换绑待确认工作流。
* **project_id 加 FK ``projects`` ON DELETE RESTRICT**:删项目前必须
  先处置项目令牌(应用路径删行;直接 SQL 整笔拒绝)。
* **ck_token_kind_shape 重定义**(文本单源 =
  ``app.models.access_token._TOKEN_KIND_SHAPE_CK``):个人令牌 = 主体
  非空 ∧ 无项目;项目令牌 = 两者都非空。原约束要求项目令牌属主列空,
  原样施加会拒绝所有项目令牌。
* **索引随列改名** ``ix_access_tokens_user`` → ``ix_access_tokens_principal``。

downgrade(有损):已清空的令牌不可复活;仅还原列 / 约束 / 索引形态
(CHECK 还旧文本、principal_id → user_id 可空 CASCADE、holder_id 回建、
project_id FK 摘除)。
"""
from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op
from app.models.access_token import _TOKEN_KIND_SHAPE_CK

revision = "0075_token_principal"
down_revision = "0074_carry_value_jsonb"

_OLD_CHECK = ("(kind = 'personal' AND user_id IS NOT NULL"
              " AND project_id IS NULL)"
              " OR (kind = 'project' AND user_id IS NULL"
              " AND project_id IS NOT NULL)")


def _cols(bind) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns("access_tokens")}


def _fks(bind, col: str) -> list[str]:
    return [fk["name"] for fk in sa.inspect(bind).get_foreign_keys(
        "access_tokens") if col in fk["constrained_columns"]]


def _indexes(bind) -> set[str]:
    return {i["name"] for i in sa.inspect(bind).get_indexes("access_tokens")}


def _has_check(bind, name: str) -> bool:
    return name in {c["name"] for c in
                    sa.inspect(bind).get_check_constraints("access_tokens")}


def upgrade() -> None:
    bind = op.get_bind()
    # fresh 链守卫(0063 同款纪律):baseline create_all 已是终态
    # (principal_id / 无 holder_id / 新 CHECK / 双 FK),整体空转 ——
    # 存量令牌清空也只在升级腿发生(fresh 库无存量可清)
    if "user_id" not in _cols(bind):
        return
    bind.execute(sa.text("SET CONSTRAINTS ALL IMMEDIATE"))
    # ── ① 存量令牌清空(先审计条数,后删行;引用列显式置空)────────
    n = bind.execute(sa.text(
        "SELECT count(*) FROM access_tokens")).scalar_one()
    bind.execute(sa.text(
        "INSERT INTO audit_logs "
        "(actor_id, actor_name, action, resource_type, resource_id, "
        " detail, created_at) "
        "VALUES (NULL, 'migration', 'token.dispose', 'access_token', "
        "'access_tokens', CAST(:d AS jsonb), now())"),
        {"d": json.dumps({"reason": "0075-principal-rekey",
                          "count": int(n), "scopes": "cascade",
                          "references": ["integration_tasks.token_id",
                                         "webhook_deliveries.token_id",
                                         "executions.token_id"]},
                         ensure_ascii=False)})
    bind.execute(sa.text(
        "UPDATE integration_tasks SET token_id = NULL"
        " WHERE token_id IS NOT NULL"))
    bind.execute(sa.text(
        "UPDATE webhook_deliveries SET token_id = NULL"
        " WHERE token_id IS NOT NULL"))
    bind.execute(sa.text("DELETE FROM access_tokens"))
    # ── ② 约束 / 索引 / 列形态 ────────────────────────────────────
    if _has_check(bind, "ck_token_kind_shape"):
        op.drop_constraint("ck_token_kind_shape", "access_tokens",
                           type_="check")
    if "ix_access_tokens_user" in _indexes(bind):
        # 列改名后索引列引用自动跟随;此处只改目录名(无 user_id 残留)
        op.execute(sa.text(
            "ALTER INDEX ix_access_tokens_user RENAME TO"
            " ix_access_tokens_principal"))
    for fk in _fks(bind, "user_id"):
        op.drop_constraint(fk, "access_tokens", type_="foreignkey")
    op.execute(sa.text(
        "ALTER TABLE access_tokens RENAME COLUMN user_id TO principal_id"))
    op.execute(sa.text(
        "ALTER TABLE access_tokens ALTER COLUMN principal_id"
        " SET NOT NULL"))
    # CASCADE → NO ACTION:删用户先处置令牌,直接 SQL 整笔拒绝
    op.create_foreign_key("fk_access_tokens_principal", "access_tokens",
                          "users", ["principal_id"], ["id"],
                          ondelete="NO ACTION")
    if "holder_id" in _cols(bind):
        # 负责人列删除(FK 随列消失);principal_id 即负责人
        op.drop_column("access_tokens", "holder_id")
    if not _fks(bind, "project_id"):
        op.create_foreign_key("fk_access_tokens_project", "access_tokens",
                              "projects", ["project_id"], ["id"],
                              ondelete="RESTRICT")
    # CHECK 文本单源 = app.models.access_token._TOKEN_KIND_SHAPE_CK
    op.create_check_constraint("ck_token_kind_shape", "access_tokens",
                               _TOKEN_KIND_SHAPE_CK)


def downgrade() -> None:
    bind = op.get_bind()
    # 有损:升级腿清空的令牌不可复活, downgrade 只还原形态
    if _has_check(bind, "ck_token_kind_shape"):
        op.drop_constraint("ck_token_kind_shape", "access_tokens",
                           type_="check")
    for fk in _fks(bind, "project_id"):
        op.drop_constraint(fk, "access_tokens", type_="foreignkey")
    for fk in _fks(bind, "principal_id"):
        op.drop_constraint(fk, "access_tokens", type_="foreignkey")
    op.execute(sa.text(
        "ALTER TABLE access_tokens ALTER COLUMN principal_id DROP NOT NULL"))
    op.execute(sa.text(
        "ALTER TABLE access_tokens RENAME COLUMN principal_id TO user_id"))
    op.create_foreign_key("access_tokens_user_id_fkey", "access_tokens",
                          "users", ["user_id"], ["id"], ondelete="CASCADE")
    cols = _cols(bind)
    if "holder_id" not in cols:
        op.add_column("access_tokens", sa.Column(
            "holder_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    if "ix_access_tokens_principal" in _indexes(bind):
        op.execute(sa.text(
            "ALTER INDEX ix_access_tokens_principal RENAME TO"
            " ix_access_tokens_user"))
    op.create_check_constraint("ck_token_kind_shape", "access_tokens",
                               _OLD_CHECK)
