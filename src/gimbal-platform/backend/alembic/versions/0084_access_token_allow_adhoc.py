"""0084:访问令牌的临时调用(Adhoc)授予位(第五步 5-1 · Q07,2026-12-28 定)。

* ``access_tokens.allow_adhoc``:这枚令牌可否发起临时调用(``POST /api/runs``
  带 ``steps``)。迁移把**存量个人令牌回填 true** —— 临时调用自引入起只对
  个人令牌开放,行为不变;项目令牌缺省 false,存量项目令牌不因此新增权限,
  要显式授予(创建时勾选,或事后在令牌详情开关,写审计)。

闸在 ``routers/runs._post_adhoc_run``:未授予 → 403 ``adhoc_not_granted``。
项目令牌发起临时调用时恒用所属项目的凭证池、执行配置只认该项目的行,
圈定按项目默认执行配置的圈定集判(没有默认行时只按令牌范围)。

列按存在性守卫:迁移用例的时代造形里 baseline 的 ``create_all`` 按当前模型
建表、这一列天然就位(与 0082 的 ``exec_config_id`` 同一个情况),不守卫
``ADD COLUMN`` 会撞「已存在」。回填无条件跑 —— 幂等,只把个人令牌置 true;
fresh 链上没有行,空转。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0084_access_token_allow_adhoc"
down_revision = "0083_exec_config_combo_refs"
branch_labels = None
depends_on = None

_TABLE = "access_tokens"
_COLUMN = "allow_adhoc"


def _has_column(insp) -> bool:
    return _COLUMN in {c["name"] for c in insp.get_columns(_TABLE)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not _has_column(insp):
        op.add_column(_TABLE, sa.Column(
            _COLUMN, sa.Boolean(), nullable=False,
            server_default=sa.false()))
    # 存量个人令牌回填:此前「只对个人令牌开放」,行为不变
    op.execute(
        f"UPDATE {_TABLE} SET {_COLUMN} = true WHERE kind = 'personal'")


def downgrade() -> None:
    """对称降级:授予位随之丢失(降回 0083 后临时调用又只认令牌种类)。"""
    insp = sa.inspect(op.get_bind())
    if _has_column(insp):
        op.drop_column(_TABLE, _COLUMN)
