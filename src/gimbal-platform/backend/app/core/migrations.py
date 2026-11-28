"""启动分叉的 schema 策略(PG迁移方案 §2.1;ADR-0003 #18 后 PG-only)。

create_all 时代结束;本模块是 lifespan 唯一的 schema 入口:

* **空库**(无业务表)→ ``alembic upgrade head`` 从零建起(baseline 的
  fresh 路径);
* **已有 alembic_version**:只校验不迁移 —— current ≠ head 拒绝启动并
  打印待执行 revision(DDL 永远由人在带备份的窗口里手动执行,启动自动
  upgrade 是脚枪);
* **存量 pre-alembic 库**(有业务表、无版本表)→ ``upgrade head`` 走
  baseline 的 **legacy-adapt** 路径原地适配(列改名/补列/新表/快照搬
  家,数据全保留)。

conftest 的新建临时 schema 仍走 create_all(测试专用,不进本模块)。
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from loguru import logger
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

_BACKEND_ROOT = Path(__file__).resolve().parents[2]  # backend/


def _sync_url(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql+psycopg://")


def _alembic_config(sync_url: str) -> Config:
    cfg = Config(str(_BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_ROOT / "alembic"))
    # configparser 插值语义:URL 里的 % 必须转义(带 query 参数的 URL
    # 如 ?options=-csearch_path=... 含 %xx 编码,PG 面实测踩中)
    cfg.set_main_option("sqlalchemy.url", sync_url.replace("%", "%%"))
    return cfg


def _sync_engine(url: str) -> Engine:
    return create_engine(_sync_url(url), future=True)


def _has_business_tables(engine: Engine) -> bool:
    names = set(inspect(engine).get_table_names())
    names.discard("alembic_version")
    return bool(names)


def ensure_schema_sync(async_url: str) -> None:
    engine = _sync_engine(async_url)
    try:
        has_version = inspect(engine).has_table("alembic_version")
        has_tables = _has_business_tables(engine)

        if not has_version and not has_tables:
            # 空库 = 当前模型形态(baseline fresh 段 create_all + PG 特化
            # 索引),然后直接 stamp head —— 不顺序重放 0002..N 历史增量:
            # 0057 registry 重构退役了 service_aliases/auth_sessions/
            # service_meta 模型后,0006 等历史 DDL 引用的表在当前模型里
            # 已不存在,重放链对空库自相矛盾。fresh 语义 = 模型即形态;
            # 存量库(有 alembic_version)仍走完整增量链,不受影响。
            #
            # §20.4 正式新库初始化 = create_all + 附加 DDL + stamp head:
            # 触发器/函数不在模型元数据里,历史链由各 revision 挂,fresh
            # 路径在此以同一单源补挂(zone 同区触发器 + UPC 容器不变量),
            # 保证双路径结构一致(此前 fresh 库缺 suite 触发器即该缺口)。
            cfg = _alembic_config(engine.url.render_as_string(hide_password=False))
            logger.info("schema: 空库 → baseline fresh 建表 + 附加 DDL + stamp head")
            command.upgrade(cfg, "0001_baseline")
            from sqlalchemy import text as _sa_text

            from ..models.project import PROJECT_CONTAINER_DDL

            with engine.begin() as conn:
                for stmt in PROJECT_CONTAINER_DDL:
                    conn.execute(_sa_text(stmt))
                # 0071:模板内容版本触发器(迁移链同单源,双路径一致)
                from ..models.integration_task import (
                    INTEGRATION_TEMPLATE_REVISION_DDL,
                )
                for stmt in INTEGRATION_TEMPLATE_REVISION_DDL:
                    conn.execute(_sa_text(stmt))
                # 0072:ExecConfig 内容版本触发器(同单源,双路径一致)
                from ..models.exec_config import EXEC_CONFIG_REVISION_DDL
                for stmt in EXEC_CONFIG_REVISION_DDL:
                    conn.execute(_sa_text(stmt))
                # 0073:执行行 once-written 触发器 + 场景内容版本触发器
                # (约束族随 __table_args__ 建,触发器在此同单源补挂)
                from ..models.composer_scenario import SCENARIO_REVISION_DDL
                from ..models.execution import EXECUTION_ONCE_WRITTEN_DDL
                for stmt in SCENARIO_REVISION_DDL:
                    conn.execute(_sa_text(stmt))
                for stmt in EXECUTION_ONCE_WRITTEN_DDL:
                    conn.execute(_sa_text(stmt))
            command.stamp(cfg, "head")
            return

        if has_version:
            with engine.connect() as conn:
                current = MigrationContext.configure(conn).get_current_revision()
            head = ScriptDirectory(
                str(_BACKEND_ROOT / "alembic")).get_current_head()
            if current == head:
                return
            # PG-only(ADR-0003 #18):无本地自动 upgrade,
            # 落后一律拒绝启动 —— DDL 永远由人在带备份的窗口里手动执行。
            raise RuntimeError(
                f"pg_schema_behind: 库版本 {current} != head {head} —— "
                "启动只校验不迁移;请在带备份的窗口执行 "
                "`alembic upgrade head`(runbook-pg.md §4)"
            )

        # 存量 pre-alembic 库:legacy-adapt(baseline 内省适配)
        logger.warning(
            "schema: 检测到 pre-alembic 存量库 → baseline legacy-adapt "
            "原地适配(列改名/补列/新表;数据保留)"
        )
        command.upgrade(_alembic_config(engine.url.render_as_string(hide_password=False)), "head")
        logger.info("schema: legacy-adapt 完成,已打 alembic 版本戳")
    finally:
        engine.dispose()


async def ensure_schema(async_url: str) -> None:
    await asyncio.to_thread(ensure_schema_sync, async_url)
