"""carry 值层存储(spec §3.1;重构 2026-11-16 坐标定死 §1.7;UPC 计划
切片 5(0074)起 value 迁 JSONB + 墓碑)。

行 = 一坐标一事实,严格 union(计划切片 5 请求形状表):
* 值行 ``removed=False``:``value`` 列存 JSON —— 字符串/数字/布尔/
  对象/数组,``Value`` 为 JSON null(显式空)即「显式覆盖为空值」;
  值为 None(Python)时 ORM 写 JSONB 'null' 用 ``JSON.NULL`` 标记,
  防 None 被编成 SQL NULL;
* 墓碑行 ``removed=True``:``value`` 为 **SQL NULL**(写面绕过 JSON
  编码直接置 NULL)= 「删除此坐标」,更粗层的值不再透出,细粒度层
  仍可重新定义(merge 见 carry_injection);
* CHECK ``ck_carry_*_tombstone`` 钉死两形互斥;(removed AND value IS
  NULL) OR (NOT removed AND value IS NOT NULL)。
坐标键(``field_path``)仍是点分字符串(面形 ``$.a.b`` 主形,存量裸
点分容忍);JSON Pointer 写键(/a/b,~0/~1)在 ``carry_store.
normalize_path_key`` 归一 —— 值表键无法区分段内字面点,指针段含
"." 拒绝(422)。

配置坐标 = (scope, config_key, field_path):
* scope 分层:公共项目层 < 项目层;``scope_id`` 多态指向
  projects.id / users.id,应用层校验,不落 FK;
* **环境维已退役(2026-11-17,redesign §8.4)**:环境只做轻量部署标签,
  不再承载 carry 配置层 —— 多服务共享一层配置时同名字段必然打架。
  原 ``env_id`` 覆盖行生产为 0,迁移 0058 直接删除;
* **实例档(2026-11-19,redesign §8.9)**:按部署差异化(测试/预发布/
  生产同字段不同值)的需求落**实例档** —— ``instance_env_id`` 非零行
  = (config_key=系统名, instance_env_id=环境) 实例键,替换原「系统名」
  粗档(系统级跨部署同值场景罕见,档位退场,存量 0 行守卫迁移 0063);
  语义与 §8.4 退役的「任意键 env 覆盖」不同:这是独立实例档,不是
  env 维覆盖。``instance_env_id=0`` = 条目/服务档基线行(默认)。
* ``config_key`` 层内解析序(**细到粗**,§8.9):身份条目名 >
  实例(system, env) > 服务名 > 层默认 —— 实例档压过服务档(部署
  差异化默认值),条目键压过一切;条目键 = 旧别名键(键域兼容,
  存量行自动落「服务」档)。
"""
from __future__ import annotations

from datetime import datetime

from ._types import JsonVar, UtcDateTime
from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base

# 计划切片 5:墓碑互斥(removed ⇒ SQL NULL;值行 ⇒ value 非 SQL NULL,
# 含 JSON null)。库级兜底,与迁移 0074 同名同式(fresh create_all 对齐)。
_TOMBSTONE_CK = "(removed AND value IS NULL) OR (NOT removed AND value IS NOT NULL)"


class CarryServiceBinding(Base):
    __tablename__ = "carry_service_bindings"
    __table_args__ = (
        # §8.9 五键:instance_env_id ∈ {0=基线行, 环境id=实例行}(sentinel
        # 0 避开 NULL 唯一性陷阱;同 config_key 两档并存靠该列区分)
        UniqueConstraint("scope", "scope_id", "config_key", "field_path",
                         "instance_env_id", name="uq_carry_svc_path"),
        # 计划切片 5:值/墓碑互斥(一坐标一事实)
        CheckConstraint(_TOMBSTONE_CK, name="ck_carry_svc_tombstone"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # 配置键(§8.9):身份条目名 / 服务名 / 系统名(实例档专用,配
    # instance_env_id 非零)。读侧按层内链归一(条目键 > 实例键 >
    # 服务键 > 默认表);写侧整表替换按 (scope, config_key,
    # instance_env_id) 坐标操作。
    config_key: Mapped[str] = mapped_column(String(128))
    # §8.9 实例档:0 = 条目/服务档基线行(默认);非零 = 实例键行的
    # 环境 id(config_key 须为该环境实例行的系统名)
    instance_env_id: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"))
    # S4:作用域('project'|'user';公共项目行 = 旧全局层)
    scope: Mapped[str] = mapped_column(String(16), nullable=False,
                                       default="project",
                                       server_default=text("'project'"))
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False,
                                          default=0,
                                          server_default=text("0"))
    field_path: Mapped[str] = mapped_column(String(255))
    # 计划切片 5(0074):Text → JSONB(JsonVar);SQL NULL 仅墓碑
    # (removed=True),值行的 JSON null 用 JSON.NULL 写入
    value: Mapped["object | None"] = mapped_column(JsonVar, nullable=True)
    removed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False,
        server_default=text("false"))
    # 三件套规范(§2.2):溯源列 FK SET NULL + 姓名快照
    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_name: Mapped[str] = mapped_column(String(128), default="")
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )


class CarryGlobalDefault(Base):
    """层默认(旧名 global_defaults 保留;S4 起全局 = 公共项目层)。"""
    __tablename__ = "carry_global_defaults"
    __table_args__ = (
        UniqueConstraint("scope", "scope_id", "field_path",
                         name="uq_carry_default_path"),
        CheckConstraint(_TOMBSTONE_CK, name="ck_carry_default_tombstone"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    field_path: Mapped[str] = mapped_column(String(255))
    scope: Mapped[str] = mapped_column(String(16), nullable=False,
                                       default="project",
                                       server_default=text("'project'"))
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False,
                                          default=0,
                                          server_default=text("0"))
    # 计划切片 5(0074):同绑定表,value JSONB + removed 墓碑
    value: Mapped["object | None"] = mapped_column(JsonVar, nullable=True)
    removed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False,
        server_default=text("false"))
    # 三件套规范(§2.2):溯源列 FK SET NULL + 姓名快照
    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_name: Mapped[str] = mapped_column(String(128), default="")
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )
