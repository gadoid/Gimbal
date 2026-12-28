"""IntegrationSubscription — 集成订阅(0071 拆表,UPC §11.5 / 计划 1A+1B)。

单表两层的 ``integration_tasks`` 自 0071 拆分:模板行留在原表(目录 +
建议值 + 令牌注册台账),本表保存**订阅侧事实**——七项确认输入、同意
事实与调度状态。存量订阅与投递**不迁移**(0071 审计条数后清空,用户
重新订阅),运行时不为存量数据设任何专用形态(D14)。

- **七项确认输入**(D7:Template 建议值,Subscription 固化):确认
  cron、result_policy、target_system、output_mapping、state_mapping、
  credential_source 与 Scheme 选择。``scheme_choice`` ∈ default /
  explicit / raw:schemeId 只用于请求寻址,服务端在确认时解析出方案行
  并固化不可变 ``scheme_uid``;default 必须解析到唯一合法默认并同样
  固化,raw 无 UID。Scheme 身份的比较一律用 ``scheme_uid``(删除后
  同号重建 = 新 UID → 旧订阅保持暂停,AC-50/验收 5)。
- **同意事实**(整组四项,同一事务一次写入):确认值、凭证来源、按
  确认 DTO 算出的同意指纹 ``consent_fingerprint``、``consented_at``。
  重确认成功即整组写入;3B 之后名下有没有非终态 Execution 都一样,
  收口时的重确认消费比较的就是这份已落库的指纹(计划 3B)。
- **调度状态门**(0071 先落列与 409 闸;3B 接入信号消费):
  ``resume_requested`` 记名下有非终态 Execution 期间收到的恢复请求,
  ``reconfirmed_pending`` 记同期间完成的重确认,两者都在执行收口时
  消费 —— 0071 尚无 Execution,信号列先建,写入点随 3B 接入。

订阅 state/run_status 等调度列的写入点分类沿用拆表前的归一登记
(见 :mod:`integration_task` 旧 docstring 的分类表):运行结果唯一
入口 = integration_dispatch 的终态事务(finalize_execution;旧
integration_runner._finish 已随 S13 清理删除);运维态(暂停/复活钩子/订阅确认
CAS)直接写 state;调度 CAS = _claim_due 与手动触发。新增写入点须回
此登记 —— 0076 项目删除管线已登记:运维态直写 = services.
project_disposal quiesce 步(项目模板名下订阅按 ``project_deleting``
暂停、清 due;disposed 步删行),调度门兜底 = _claim_run 拒绝非
active 项目。H3 已登记:运维态直写 = services.integration_dispatch
认领闸(持有人已停用不认领、不建 Execution)与停用入口
``pause_subscriptions_of_deactivated``,同按 ``holder_inactive`` 暂停。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ._types import JsonVar, UtcDateTime


class IntegrationSubscription(Base):
    __tablename__ = "integration_subscriptions"
    __table_args__ = (
        # 订阅定位:一个模板下每个持有人至多一个订阅(订阅即创建,
        # 退订删行;重订 = 重新确认重建)。
        Index("uq_integration_subscription", "template_id", "holder_id",
              unique=True),
        # 调度认领面(_claim_due;与拆表前 ix_integration_due 同形)
        Index("ix_integration_subscription_due", "state", "enabled",
              "next_run_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("integration_tasks.id", name="fk_integration_subscription_template"),
        nullable=False)
    holder_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_integration_subscription_holder"),
        nullable=False)

    # ── 七项确认输入(确认时固化;模板建议变化不覆盖确认值,D10)──
    trigger_cron: Mapped[str] = mapped_column(String(64), default="*/5 * * * *")
    result_policy: Mapped[str] = mapped_column(String(16), default="latest")
    target_system: Mapped[str] = mapped_column(String(64), default="")
    output_mapping: Mapped[dict] = mapped_column(JsonVar, default=dict)
    state_mapping: Mapped[dict] = mapped_column(JsonVar, default=dict)
    # 'project' = 模板所属(普通)项目的项目凭证;NULL = 持有人个人凭证
    credential_source: Mapped[str | None] = mapped_column(
        String(16), nullable=True)
    # Scheme 选择(§11.5):default / explicit / raw。scheme_id 是确认
    # 时刻的业务寻址快照(展示用);身份比较一律走 scheme_uid。
    scheme_choice: Mapped[str] = mapped_column(String(16), default="default")
    scheme_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    scheme_uid: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # ── 执行配置绑定(0072,计划切片 2)─────────────────────────────
    # 显式绑定的配置行(可空 = 未显式,派发按模板项目默认解析);真实
    # FK NO ACTION —— 删除被绑定行由 API 面 409 拦(先重绑或退订),
    # 库层不放行悬空引用。exec_config_revision = 绑定时看到的版本:
    # 指纹投影含「投影 + revision」,绑定行内容变化(触发器 +1)即
    # 失配暂停;重绑到投影与版本均相同的行只记审计(指纹不变)。
    exec_config_id: Mapped[int | None] = mapped_column(
        ForeignKey("exec_configs.id",
                    name="fk_integration_subscription_exec_config",
                    ondelete="NO ACTION"),
        nullable=True, index=True)
    exec_config_revision: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=text("0"))

    # ── 同意事实(整组四项,重确认事务一次写入)────────────────────
    # 指纹投影见 integration_runner.consent_fingerprint_of:七项确认
    # 输入 + 场景/方案/数据集/别名地址 + 目标(模板 revision)。调度
    # 认领与手动触发均要求指纹非空(0071 起空指纹 = 未确认,不派发)。
    consent_fingerprint: Mapped[str] = mapped_column(String(64), default="")
    consented_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    # ── 确认记录(页面稿 P14;迁移 0085):分块摘要 + 身份小抄 ──────────
    # 指纹是一个整份的 sha256,拆不出「当时确认的是哪几项」;这里按组块各
    # 记一枚 sha256,另存身份类组块的可读小抄(integration_context.
    # ConsentInputs.record)—— 详情页据此逐块比对「已确认版本 vs 当前有效
    # 条件」。存量订阅为 NULL = 未记录,下次确认才落(旧记录不拿现值补)。
    consent_blocks: Mapped[dict | None] = mapped_column(JsonVar, nullable=True)
    # ── 负责人变化(页面稿 P14;迁移 0085):项目令牌换绑负责人时,注册方
    # 订阅随模板迁到新负责人(integration_runner.rebind_token_templates)——
    # 记下换绑前的负责人与时刻;没有换绑过 = NULL。原负责人 id 不设外键
    # (注销后仍要点名「已注销」)。
    holder_prev_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    holder_moved_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)

    # ── 调度状态(与拆表前实例层同列同语义)─────────────────────────
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # idle / running / paused
    state: Mapped[str] = mapped_column(String(16), default="idle")
    # 暂停原因全集与拆表前一致 + 0076 新增:manual / fail_streak /
    # made_private / template_changed / auth_failed / missing_credential /
    # scope_denied / precheck_config / token_revoked / token_invalidated /
    # token_expired / token_holder_invalid / resource_not_allowed /
    # public_template / scheme_blocked / project_deleting(项目删除管线
    # quiesce 步的运维态直接写(services.project_disposal,新写入点按
    # 上述分类登记);无恢复面 —— 项目物理删除后订阅行随之删除)
    # H3 新增:holder_inactive(订阅持有人账号停用 —— 认领闸与停用入口
    # pause_subscriptions_of_deactivated 的运维态直接写;本人可经「启动」恢复)
    paused_reason: Mapped[str] = mapped_column(String(32), default="")
    # 本次运行的租约令牌(P0-3.1:认领写入,_finish/_pause_consent_
    # changed 行锁比对,迟到结果丢弃)
    running_since: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_outputs: Mapped[dict] = mapped_column(JsonVar, default=dict)
    state_vars: Mapped[dict] = mapped_column(JsonVar, default=dict)
    last_manual_run_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, nullable=True)
    fail_streak: Mapped[int] = mapped_column(Integer, default=0)
    # run: ok/auth/timeout/transport/contract/channel;check: pass/fail/
    # none/unknown(集成线 v2 I2,与拆表前同语义)
    run_status: Mapped[str] = mapped_column(String(16), default="")
    check_status: Mapped[str] = mapped_column(String(16), default="")
    check_message: Mapped[str] = mapped_column(Text, default="")
    check_changed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # D9:结论通知边沿合并的双回写位(语义见 _finish)
    check_notified_status: Mapped[str] = mapped_column(String(16), default="")
    check_notified_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    # ── 3B 信号列(0071 建列;写入点随 3B 的订阅状态门接入)──────────
    # 名下有非终态 Execution 期间的恢复请求 / 重确认,执行收口时消费
    resume_requested: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false())
    reconfirmed_pending: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false())

    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now())
