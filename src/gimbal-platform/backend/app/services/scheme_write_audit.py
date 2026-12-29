"""方案写入观测(改造计划 S00「旧写入观测」;台账 §3.193)。

旧整稿写接口、修复命令、导入复制在退役前还会被调用,物理退役的判据之一是
「旧写调用为零」。这里给每一次**成功写入**方案(建 / 改 / 删)落一条审计行:
动作、项目、场景、方案 UID、操作者、时间(审计行自带)、来源接口,以及写入
前后三个绑定标记 —— ``hasPin`` 固定执行配置 / ``hasCombo`` 直绑组合 /
``hasBindings`` 服务绑定。标记按行上**实际存储的值**判定(与改造计划 §3.1
的盘点 SQL 同口径):创建无前值、删除无后值,「清掉最后一个绑定」因此留得下
证据。不记请求体、凭证、账户名和任何业务数据。

**严格同事务**(用户 2026-12-29 定):审计行与方案写入同一事务,写不进就随
业务一起失败 —— 不走 ``audit.record`` 的 best-effort / savepoint,不留「写了
没记」。被拒的写(403 / 404 / 409 / 422)没有写入,不在这里;它们由访问日志
对账(``services/scheme_write_observation.py`` + ``scripts/audit_scheme_writes.py``)
按接口与结果计数,与这里的成功数对账。

发射点:``services/scheme_store.py``(建 / 整稿保存 / 删)、
``routers/run_schemes.py``(修复命令)、``services/scenario_asset_package.py``
(导入复制)。场景复制(``scheme_store.copy_schemes``)绑定恒剥、处置时的
批量删除随父场景 / 空间走,都不在此列。
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..models.permission import AuditLog

#: 来源接口(审计行 ``detail.source``)。``legacy_put`` 是现行的整稿 PUT,
#: ``edit`` 留给改造计划 S10 的新编辑命令(尚未实现)—— 两者在访问日志里的
#: 占比就是「旧写调用」的退出依据。
SOURCE_CREATE = "create"
SOURCE_LEGACY_PUT = "legacy_put"
SOURCE_EDIT = "edit"
SOURCE_DELETE = "delete"
SOURCE_REPAIR = "repair"
SOURCE_IMPORT_COPY = "import_copy"
SOURCES = (SOURCE_CREATE, SOURCE_LEGACY_PUT, SOURCE_EDIT, SOURCE_DELETE,
           SOURCE_REPAIR, SOURCE_IMPORT_COPY)

#: 操作者:(用户 id,展示名);None = 系统路径,不落审计行
Actor = tuple[int | None, str]


def binding_flags(row) -> dict[str, bool]:
    """三个绑定标记,按行上实际存储的值判 —— 与改造计划 §3.1 的盘点 SQL
    同口径(``exec_config_id`` / ``account_combo_id`` 显式列 + payload 的
    ``serviceBindings`` 非空)。"""
    payload = row.payload if isinstance(row.payload, dict) else {}
    bindings = payload.get("serviceBindings")
    return {
        "hasPin": row.exec_config_id is not None,
        "hasCombo": row.account_combo_id is not None,
        "hasBindings": bindings not in (None, {}, "null") and bool(bindings),
    }


def record(db: AsyncSession, *, action: str, actor: Actor,
           source: str, scheme_id: str, project_id: int | None,
           scenario_id: str, scheme_uid: str | None,
           before: dict[str, bool] | None,
           after: dict[str, bool] | None) -> None:
    """严格同事务落一行:只 ``add`` 不 commit,随调用方的事务一起成败;
    审计行写不进(约束 / 序列化失败)就让业务写入一并失败。``action`` 由
    调用点给字面量(``scheme.create`` / ``scheme.update`` / ``scheme.delete``,
    词表 services/audit.py::AUDIT_ACTIONS;资源 = run_scheme)—— 词表一致性
    测试按源码扫描本函数的调用点取值,调用点别写成变量。"""
    if source not in SOURCES:
        raise ValueError(f"unknown scheme write source: {source!r}")
    actor_id, actor_name = actor
    # 行上的 scheme_uid 是 UUID 对象,JSON 列只收字符串
    db.add(AuditLog(
        actor_id=actor_id, actor_name=actor_name or "", action=action,
        resource_type="run_scheme", resource_id=scheme_id,
        detail={"project_id": project_id, "scenario_id": scenario_id,
                "scheme_uid": None if scheme_uid is None else str(scheme_uid),
                "source": source, "before": before, "after": after}))
