"""UPC-02(M2,剥离兼容层批 2 重写):运行方案行(v2.10 §5)。

A RunScheme is the complete preparation for one execution (dataset rows +
injection entries + run params).  Formerly embedded in
``composer_scenarios.payload.orchestration.runSchemes``; promoted to its
own table for PG-friendly relational modelling — relational dimensions
(scenario ownership, name uniqueness, default flag) as indexed columns,
the config document itself as one JSON payload.

**剥离兼容层批 2(0086,2026-12-31 用户拍板「可以改数据结构,但要剥离
兼容层」)**:方案旧绑定三件套(直绑组合 ``account_combo_id``、固定执行
配置 ``exec_config_id``、payload ``serviceBindings``)整体退役 —— 参与者
与映射全部由执行配置承载,方案只是数据与参数。旧绑定字面进写面一律
422 ``binding_field_retired``(不静默忽略);修复状态机因 blocked 的唯一
成因(组合绑定)消亡而收敛(ready ⇒ 无原因;blocked ⇒ 有原因)。

保留的物理契约:

* **§20.2 第一组复合 FK** — ``project_id`` 是从父 Scenario **派生**的
  归属校验键:(project_id, scenario_id) → composer_scenarios(同列)
  防冗余键与父归属不一致;DEFERRABLE INITIALLY IMMEDIATE(移动/发布
  事务显式 DEFERRED)。
* **不可变 UID** — ``scheme_uid`` 服务端生成,唯一非空,禁止客户端
  指定;删除重建同名/同业务 ID 的方案是新身份(订阅按 UID 悬停,
  AC-50),与 ``projects.project_uid`` 同纪律(§13.2)。
* **``revision`` 乐观锁** — 新编辑命令 PATCH 的 expected_revision
  原子校验(修复命令的绑定语义已退役,编辑命令仍在用)。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, ForeignKeyConstraint, Index,
    Integer, String, Uuid, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime


class ComposerRunScheme(Base):
    __tablename__ = "composer_run_schemes"
    __table_args__ = (
        Index("uq_run_scheme_scenario_name", "scenario_id", "name", unique=True),
        # 每场景恰一个默认方案(partial unique index)
        Index(
            "uq_run_scheme_default",
            "scenario_id",
            unique=True,
            postgresql_where=text("is_default IS TRUE"),
        ),
        # §20.2 第一组:方案与父场景同区(冗余校验键 + 业务 ID 复合边)
        ForeignKeyConstraint(
            ["project_id", "scenario_id"],
            ["composer_scenarios.project_id", "composer_scenarios.scenario_id"],
            name="fk_scheme_scenario_zone",
            ondelete="NO ACTION", deferrable=True, initially="IMMEDIATE",
        ),
        Index("ix_scheme_scenario_zone", "project_id", "scenario_id"),
        # 修复状态自洽(批 2 收敛:blocked 的组合成因随列退役;ready ⇒
        # 无原因;blocked ⇒ 有原因)
        CheckConstraint(
            "(repair_status = 'ready' AND repair_reason IS NULL) "
            "OR (repair_status = 'blocked' AND repair_reason IS NOT NULL)",
            name="ck_scheme_combo_repair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scheme_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    # §13.2 不可复用方案身份:服务端生成,唯一非空(同 project_uid 纪律)
    scheme_uid: Mapped[str] = mapped_column(
        Uuid, nullable=False, unique=True, server_default=func.gen_random_uuid())
    # §20.2 冗余校验键:从父 Scenario 派生,两组复合 FK 钉死一致性,
    # 不存在独立修改归属的合法路径(移动/复制/发布是专门操作)
    project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scenario_id: Mapped[str] = mapped_column(String(128), nullable=False)
    # 修复状态(批 2 收敛:不再有组合成因,blocked 仅为历史兼容保留形状;
    # 迁移 0086 已把存量 blocked 行清为 ready)
    repair_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ready", server_default="ready")
    repair_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 乐观锁:修复命令与绑定变更 expected_revision 原子校验(§20.3)
    revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1"))
    name: Mapped[str] = mapped_column(String(64))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    payload: Mapped[dict] = mapped_column(JsonVar, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )
