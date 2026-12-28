"""0085:集成订阅的确认记录与负责人变化(第五步 5-6 · 页面稿 P14,2026-12-29 定)。

* ``integration_subscriptions.consent_blocks``:同意指纹的**分块摘要 + 身份
  小抄**。指纹(``consent_fingerprint``)是一个整份的 sha256,拆不出「当时确认
  的是哪几项」;这里按组块(场景内容 / 方案内容 / 方案身份 / 目标 / 确认输入 /
  执行配置 / 参与者映射 / 数据集首行 / 周期 / 服务地址 / 默认凭证命中 / 行级
  绑定)各记一枚 sha256,另存身份类组块的可读小抄。详情页据此逐块比对「已确认
  版本 vs 当前有效条件」(``GET /api/integration/tasks/{id}/subscription/
  compare``)。数据集首行、默认命中、行级绑定只记摘要、不落值。
  **存量订阅为 NULL = 未记录**,下次确认才落 —— 旧记录不拿现值补,没有回填。
* ``holder_prev_id`` / ``holder_moved_at``:项目令牌换绑负责人时,注册方订阅随
  模板迁到新负责人(``integration_runner.rebind_token_templates``)—— 记下换绑
  前的负责人与时刻;没有换绑过 = NULL。

列按存在性守卫:迁移用例的时代造形里 baseline 的 ``create_all`` 按当前模型
建表、这三列天然就位(与 0082 / 0084 同一个情况),不守卫 ``ADD COLUMN`` 会撞
「已存在」。升级不回填、不改任何既有行。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0085_integration_consent_blocks"
down_revision = "0084_access_token_allow_adhoc"
branch_labels = None
depends_on = None

_TABLE = "integration_subscriptions"

# 与模型的 JsonVar 同一写法(PG 上 JSONB)
_JSONB = sa.JSON().with_variant(JSONB(), "postgresql")


def _columns(insp) -> set[str]:
    return {c["name"] for c in insp.get_columns(_TABLE)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    cols = _columns(insp)
    if "consent_blocks" not in cols:
        op.add_column(_TABLE, sa.Column(
            "consent_blocks", _JSONB, nullable=True))
    if "holder_prev_id" not in cols:
        op.add_column(_TABLE, sa.Column(
            "holder_prev_id", sa.Integer(), nullable=True))
    if "holder_moved_at" not in cols:
        op.add_column(_TABLE, sa.Column(
            "holder_moved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """对称降级:确认记录与换绑留痕随之丢失(降回 0084 后详情页的分块比对
    与「负责人变化」无从给出;同意指纹本身不受影响)。"""
    insp = sa.inspect(op.get_bind())
    cols = _columns(insp)
    for name in ("holder_moved_at", "holder_prev_id", "consent_blocks"):
        if name in cols:
            op.drop_column(_TABLE, name)
