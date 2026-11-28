"""SQLAlchemy model for the V3 Scenario Composer Scenario row.

A Scenario is the "structural definition layer" and owns 1:N DataSets.
``payload`` carries the full draft container
``{definition, orchestration}``; ``definition`` is the plate
Scenario structure (steps included) and lives in a JSON column because
the per-step shape is heterogeneous — M2 起列表侧的 meta 投影由下方
STORED 生成列自算(不再"从 SQL 查进 step 字段")。

M2(PG迁移方案 §2.2):七个 meta 投影 = STORED 生成列,DB 写入时自算,
应用写入侧一行不改,双写漂移物理上不可能(「payload 是唯一可写源」的
机构化表达)。表达式经 ``_json_path`` 按方言渲染(PG ``->/->>``,
SQLite ``json_extract``)。``users.role`` 不进 models(生成列方向翻转:
代码零读零写,回滚物理安全)。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Computed,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    cast,
    func,
    literal,
)
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._json_path import json_path_json, json_path_text
from ._types import JsonVar, UtcDateTime


def _meta(*keys: str):
    """``payload->definition->meta-><keys...>`` 的字面量路径段。"""
    return (literal("definition"), literal("meta"), *(literal(k) for k in keys))


# ── UPC M3 0073(切片 3A):场景内容版本 ────────────────────────────
# 内容列物理上只有 payload 一个 —— payload、UI 及管理字段(orchestration
# /meta)全部住在容器内,payload 变更即全部内容变更;生成列与时间戳不
# 推进(不是独立可写面)。推进机制与 0071/0072 的 revision 同款:行级
# 触发器加一,覆盖 ORM/原生 SQL/导入与复制的全部写点,UPDATE 语句不
# 自行写 revision。
SCENARIO_CONTENT_COLUMNS: tuple[str, ...] = ("payload",)

SCENARIO_REVISION_DDL: tuple[str, ...] = (
    ("CREATE OR REPLACE FUNCTION scenario_advance_revision() "
    "RETURNS trigger AS $fn$ "
    "BEGIN "
    "IF to_jsonb(NEW)->'payload' IS DISTINCT FROM to_jsonb(OLD)->'payload' THEN "
    "NEW.revision := COALESCE(OLD.revision, 0) + 1; "
    "END IF; "
    "RETURN NEW; "
    "END; $fn$ LANGUAGE plpgsql"),
    ("DROP TRIGGER IF EXISTS trg_composer_scenarios_revision "
    "ON composer_scenarios"),
    ("CREATE TRIGGER trg_composer_scenarios_revision "
    "BEFORE UPDATE ON composer_scenarios "
    "FOR EACH ROW EXECUTE FUNCTION scenario_advance_revision()"),
)


class ComposerScenario(Base):
    """A Scenario row (V3 composer).  ``payload`` carries the full draft."""

    __tablename__ = "composer_scenarios"
    __table_args__ = (
        # §20.2 复合 FK 目标候选键(非延迟;fk_scheme_scenario_zone 与
        # fk_suite_members_scenario_zone 共用)。全局 scenario_id 业务 ID
        # 唯一性不变(§20.2「不擅自改变业务 ID 唯一性」)。
        Index("uq_scenario_project_scenario_id", "project_id", "scenario_id",
              unique=True),
        # 列表分页锚(§2.2:排序 updated_at DESC + visibility 桶)
        # GIN 仅 PG 生效(JSONB 路径索引);SQLite 侧渲染为普通 btree
        #(本地量小,无害)。M3 检索 SQL 化时按需补 trgm。
        Index(
            "ix_composer_tags_gin",
            "tags",
            postgresql_using="gin",
            postgresql_ops={"tags": "jsonb_path_ops"},
        ),
        Index(
            "ix_composer_system_gin",
            "system",
            postgresql_using="gin",
            postgresql_ops={"system": "jsonb_path_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[str] = mapped_column(
        String(128), unique=True, index=True
    )  # matches meta.scenarioId
    # 属主字符串快照(展示;原 ``owner`` 列升正位为三件套规范命名)。
    # 归属判断的唯一权威是 owner_id。
    owner_name: Mapped[str] = mapped_column(String(128), default="")
    # 稳定属主快照(int user.id;M2:FK + SET NULL —— 人走场景留)。UPC
    # M2 起归属权威是 project_id(私有空间/项目/公共项目),owner_id 保留
    # 为审计与公共项目维护者快照(表 B maintainer 谓词)。
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # (旧「visibility」/「项目区空 = 私有区」的影子写层随 0043/0068 退役;
    #  现读取见 services.zone.derive_visibility —— 由 project_id 派生)
    # 副本来源三件套(权限域二期 P2,§7.3/§13.4-债1):场景与 suite 的
    # 副本共用此套字段,「副本 · 来自某人」徽标与将来对比原件的依据。
    forked_from_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True)
    forked_from_owner_name: Mapped[str | None] = mapped_column(
        String(128), nullable=True)
    forked_from_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    # 真实容器归属(UPC §5:NOT NULL FK —— 旧「project_id 空 = 私有区」
    # 语义随 M2 资源迁移收口,私有区内容落所有者的私有空间)。不加
    # ON DELETE:项目删除前置 409 清空(S1.4),库层 FK RESTRICT 兜底
    # 拦住漏网内容;用户删除先处置私有空间资产(§13)。
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id"), nullable=False, index=True)
    # Full draft container: {definition, orchestration} — the single
    # source of truth for meta/steps/config/resource.  列表侧的 meta 投影
    # 由下方生成列自算(源存果算,DB 物化,应用不可写)。
    payload: Mapped[dict] = mapped_column(JsonVar, default=dict)
    # 内容版本(0073):payload 变更时触发器加一,UPDATE 语句不自行写;
    # 执行行的 source_revision(scenario 形态)取它。
    revision: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa_text("0"))

    # ── 查询投影:STORED 生成列(§2.2;表达式按方言渲染)───────────────
    # 落库 meta 恒为归一后形态(scenario_store.create/update 写回校验后
    # 的 model_dump),SQL 抽取 1:1 复现 Python 读取,无第二口径。
    name: Mapped[str | None] = mapped_column(
        String(64), Computed(json_path_text(payload, *_meta("name")), persisted=True)
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        Computed(json_path_text(payload, *_meta("description")), persisted=True),
    )
    module: Mapped[str | None] = mapped_column(
        String(64), Computed(json_path_text(payload, *_meta("module")), persisted=True)
    )
    # 作者筛选用 meta.author(FilterPopover 维度),非 owner 快照。
    author: Mapped[str | None] = mapped_column(
        String(128), Computed(json_path_text(payload, *_meta("author")), persisted=True)
    )
    # int 0-3:priority 是必填 int(meta 校验先行;preccheck 对存量逐行核)。
    priority: Mapped[int | None] = mapped_column(
        SmallInteger,
        Computed(cast(json_path_text(payload, *_meta("priority")), Integer), persisted=True),
    )
    system: Mapped[list | None] = mapped_column(
        JsonVar, Computed(json_path_json(payload, *_meta("system")), persisted=True)
    )
    tags: Mapped[list | None] = mapped_column(
        JsonVar, Computed(json_path_json(payload, *_meta("tags")), persisted=True)
    )

    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )
