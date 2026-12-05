"""IntegrationTask — 外部系统集成「功能」的模板层(0071 拆表后)。

《GIMBAL-外部系统集成架构设计》§4(决策 1/3/8)+ UPC §11.5/计划 1A+1B:
单表两层自 0071 拆分 —— 本表只留**模板行**(目录 + 建议值 + 令牌注册
台账),订阅侧(holder、七项确认输入、同意事实与调度状态)迁至
``integration_subscriptions``。存量订阅与投递不迁移(0071 审计条数后
清空,用户重新订阅,D14)。

- **模板保存建议值**(D7:Template 提供建议值,Subscription 固化确认
  输入):trigger_cron/result_policy/target_system/output_mapping/
  state_mapping/scheme_id 是**建议**,订阅确认后不随模板改写;模板
  建议变化不覆盖已确认值(D10)。
- **不写执行记录**(决策 3):运行状态在订阅行,执行事实/事件/案卷
  随 3A/3B 落 executions —— 需要排查时执行器引擎日志可按需开启。
- ``target_type`` 一等列,scenario 先行,suite(Suite 层重构已收官)
  随后接入;执行链只消费 scenario。
- 模板删除走软删(``removed_at``),被订阅的公共模板硬删会让所有人
  卡片同时失效;卡片据 removed_at/可见性走「已移除」态。
- 平台模式的实例随平台模式退役;个人模式的订阅行 = 每个订阅者一条
  (integration_subscriptions)。

``revision``(0071):模板内容版本,行级触发器
``trg_integration_tasks_revision`` 在**内容列**(建议值 + 目录列)变化
时加一;UPDATE 语句不自行写 revision。同意指纹的目标身份投影取它
(拆表前取 ``updated_at`` —— 任何写入都推进、非内容写入也推进,不能
作版本;计划 D2 同款裁定)。触发器 DDL 单源 = ``INTEGRATION_TEMPLATE_
REVISION_DDL``,迁移 0071、``ensure_schema_sync`` fresh 路径与测试
conftest 三处共用。``source_template_id/source_template_version`` 是
公共模板 fork 的来源快照(软引用,不设 FK;D8),列随 0071 建,启用
闸随切片 1C 接入。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, ForeignKey, Integer, String,
)
from sqlalchemy import func, text
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime


class IntegrationTask(Base):
    __tablename__ = "integration_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)

    # ── 模板层(目录 + 建议值 + 令牌注册台账)──────────────────────
    name: Mapped[str] = mapped_column(String(128))
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False)
    # visibility 列随 0043 删除;API 的 visibility 入参语义不变
    #(公开 ⇔ project_id=公共项目,创建/更新走 zone.apply_*)。
    # 项目区:公共项目 = 公开模板(可订阅);普通项目模板对成员可见。
    # 管理门(routers/integration._require_manage)判平台模板用下方
    # is_platform_template(表 B 谓词 platform_admin),不比对属主。
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id"), nullable=True, index=True)
    # 「平台维护的保活模板」与「个人发布的公共模板」的
    # 区分依据(0038 起靠属主 == __platform__ 判定,软删挂靠行会误伤)
    is_platform_template: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false())
    # identity_mode 列随平台模式退役删除(0038 收敛 → 0039 删列)
    # scenario 先行,suite 随后(target_type + 两个可空引用)
    target_type: Mapped[str] = mapped_column(String(16), default="scenario")
    scenario_id: Mapped[str] = mapped_column(String(128), nullable=True)
    suite_id: Mapped[int] = mapped_column(Integer, nullable=True)
    # 建议方案 id(确认时由订阅侧固化 scheme_uid;建议变化不覆盖确认值)
    scheme_id: Mapped[str] = mapped_column(String(128), nullable=True)
    # 主要对接系统名(限流分组建议值;可空 = 不分组)
    target_system: Mapped[str] = mapped_column(String(64), default="")
    # ── 建议值(D7:订阅确认时拷入订阅行,此后模板改写不影响订阅)──
    trigger_cron: Mapped[str] = mapped_column(String(64), default="*/5 * * * *")
    result_policy: Mapped[str] = mapped_column(String(16), default="latest")
    # 卡片模板(固定 status;后续 kv/counter/list)
    card_template: Mapped[str] = mapped_column(String(16), default="status")
    # token 等敏感值禁止进 outputs/state_vars —— 由 runner 侧脱敏保证;
    # 此处仅存映射定义本身(建议值)
    output_mapping: Mapped[dict] = mapped_column(JsonVar, default=dict)
    state_mapping: Mapped[dict] = mapped_column(JsonVar, default=dict)
    # ── 版本与溯源(0071)──────────────────────────────────────────
    # 内容版本:trg_integration_tasks_revision 在内容列变化时加一
    #(见模块 docstring);同意指纹的目标身份取它
    revision: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=text("0"))
    # 公共模板 fork 的来源快照(D8,软引用不设 FK):1C 启用闸接入
    source_template_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True)
    source_template_version: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True)
    updated_by: Mapped[int] = mapped_column(Integer, nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # ── 令牌注册台账(webhook v4 §3.3)────────────────────────────
    # token_id = 注册本任务的访问令牌;JWT 创建的任务为 NULL → 不回调。
    # 模板公共化**不剥离**令牌绑定:只有注册方自己的订阅执行时写回调
    # 投递行;订阅者实例按自身身份运行,永不向原注册方回调。读面:非
    # 属主视角(公共模板列表/详情)隐藏 token/client_ref。
    # JWT 管理者可解绑:token_id 置空 + manual 暂停。
    token_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("access_tokens.id", ondelete="SET NULL",
                               name="fk_integration_tasks_token_id"),
        nullable=True)
    client_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    callback_path_override: Mapped[str | None] = mapped_column(
        String(256), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now())


#: 模板内容列 —— revision 触发器的推进面(建议值 + 目录列;时间戳、
#: updated_by、removed_at、令牌注册三列与 fork 溯源不推进:非内容写
#: 不强迫订阅重新确认,同 ExecConfig「is_default/时间戳不推进」纪律)。
INTEGRATION_TEMPLATE_CONTENT_COLUMNS: tuple[str, ...] = (
    "name", "target_type", "scenario_id", "suite_id", "scheme_id",
    "target_system", "trigger_cron", "result_policy", "card_template",
    "output_mapping", "state_mapping", "project_id",
)

#: revision 触发器 DDL(单源;迁移 0071 / ensure_schema_sync fresh
#: 路径 / 测试 conftest 三处共用 —— 与 PROJECT_CONTAINER_DDL 同纪律)。
INTEGRATION_TEMPLATE_REVISION_DDL: tuple[str, ...] = (
    """
    CREATE OR REPLACE FUNCTION integration_template_advance_revision()
    RETURNS trigger AS $$
    BEGIN
      IF """
    + "\n         OR ".join(
        f"NEW.{c} IS DISTINCT FROM OLD.{c}"
        for c in INTEGRATION_TEMPLATE_CONTENT_COLUMNS)
    + """ THEN
        NEW.revision := COALESCE(NEW.revision, 0) + 1;
      END IF;
      RETURN NEW;
    END $$ LANGUAGE plpgsql
    """,
    (
        "DROP TRIGGER IF EXISTS trg_integration_tasks_revision "
        "ON integration_tasks"
    ),
    """
    CREATE TRIGGER trg_integration_tasks_revision
    BEFORE UPDATE ON integration_tasks
    FOR EACH ROW EXECUTE FUNCTION integration_template_advance_revision()
    """,
)
