"""suite 深拷贝与编排配置引用清理(重构方案约束 6 / 约束 8)。

深拷贝三入口共用:拷贝分享 ``POST /shares``(copy)、引用转副本
``POST /shares/{id}/fork``、公共复制 ``POST /suites/{id}/fork`` ——
副本带完整编排(``mode`` / 成员 ``role`` / ``mode_config``),配置内全部
scenarioId 键与引用重映射到副本 id;副本 rev 归零、不是草稿;成员复制
被跳过时按约束 6 口径清理其配置引用。
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..models.composer_scenario import ComposerScenario
from ..models.project import Project
from ..models.suite import Suite, SuiteMember
from ..models.user import User
from . import scenario_store


def scrub_config_references(cfg: dict, removed: set[str]) -> dict:
    """约束 6 清理:从编排配置里摘除被删成员的一切引用(units 条目、
    他单元 needs、横切断言选择器里的字符串清单)。纯函数,不碰 DB。"""
    cfg = dict(cfg or {})
    units = cfg.get("units") or {}
    units = {k: v for k, v in units.items() if k not in removed}
    for v in units.values():
        if isinstance(v, dict) and isinstance(v.get("needs"), list):
            v["needs"] = [x for x in v["needs"] if x not in removed]
    cfg["units"] = units
    checks = cfg.get("checks")
    if isinstance(checks, list):
        def _scrub(o):
            if isinstance(o, dict):
                return {k: _scrub(x) for k, x in o.items()}
            if isinstance(o, list):
                if o and all(isinstance(x, str) for x in o):
                    return [x for x in o if x not in removed]
                return [_scrub(x) for x in o]
            return o
        cfg["checks"] = [_scrub(c) for c in checks]
    return cfg


def remap_config_references(
    cfg: dict, mapping: dict[str, str], removed: set[str],
) -> dict:
    """约束 8 重映射:配置里的 scenarioId 键与引用换成副本 id;
    ``removed``(拷贝被跳过的原成员)按约束 6 摘除;草稿标记不随副本。

    单元级 ``execConfigId``(第三轮评审 P2-02):执行配置的行是项目/
    私人域资产,跨域副本(转赠 / 项目导入 / 提升为共享)带不走 —— 指到
    目标域解不到的行只会让副本预检 ``exec_config_not_found``。一律摘除:
    副本单元回落跟随(默认链按批 1 语义解析),引用者在副本里重新选。"""
    cfg = dict(cfg or {})
    cfg.pop("draft", None)
    units = cfg.get("units") or {}
    units = {mapping[k]: v for k, v in units.items() if k in mapping}
    for v in units.values():
        if isinstance(v, dict):
            if isinstance(v.get("needs"), list):
                v["needs"] = [mapping[n] for n in v["needs"] if n in mapping]
            v.pop("execConfigId", None)   # 跨域不可迁移,副本回落跟随
    cfg["units"] = units
    # checks 选择器里的字符串引用同步处理(结构开放,逐串换名/摘除)
    checks = cfg.get("checks")
    if isinstance(checks, list):
        def _remap(o):
            if isinstance(o, dict):
                return {k: _remap(x) for k, x in o.items()}
            if isinstance(o, list):
                if o and all(isinstance(x, str) for x in o):
                    out = []
                    for x in o:
                        if x in mapping:
                            out.append(mapping[x])
                        elif x not in removed:
                            out.append(x)   # 非成员引用(如 bracket)原样
                    return out
                return [_remap(x) for x in o]
            return o
        cfg["checks"] = [_remap(c) for c in checks]
    return cfg


async def _resolve_name_in_project(
    db: AsyncSession, project_id: int, desired_name: str,
) -> str:
    """目标项目域内的重名软校验(与场景的项目作用域复制同一作用域):项目
    内已有同名就加计数后缀,否则原样。name 上限 64(ScenarioMeta.name
    max_length),拼后缀前先截断基名;现状无 name 唯一约束,这是软校验。"""
    base = desired_name[:64]
    names = {
        n for (n,) in await db.execute(select(
            ComposerScenario.name).where(
            ComposerScenario.project_id == project_id))
    }
    if base not in names:
        return base
    n = 2
    while True:
        suffix = f" ({n})"
        cand = base[:64 - len(suffix)] + suffix
        if cand not in names:
            return cand
        n += 1


async def deep_copy_suite(
    db: AsyncSession, suite: Suite, target: User, sharer_disp: str,
    *, target_project: Project | None = None,
) -> dict:
    """suite 单事务深拷贝:本体 + 成员(带 role)全部复制到接收人名下,
    编排配置随副本 id 重映射;每个副本写 forked_from 三件套;任何一步
    失败整体回滚。返回 {suiteId, name, count, mode}。

    ``target_project`` = 副本落的项目,由调用方先过该项目的创建门
    (``zone.ensure_can_create_in_project``,与场景复制同一口径);缺省 =
    接收人的默认私有空间。显式指定时成员场景的重名软校验按目标项目域
    (:func:`_resolve_name_in_project`),缺省沿用接收人名下(owner 域)。

    **提交只在本函数末尾一次**:成员场景走 ``copy_scenario(commit=False)``,
    场景行、默认方案、数据集、方案、事件全部只入队。本函数返回之前,
    目标项目里不会出现半份副本 —— 第二个成员失败、或中途的锁内重验
    拒绝,新场景集、成员关系、已复制的成员场景一起回滚。

    写点的锁内重验(与集成模板 fork 同一先例):写全部落在 ``target_project``,
    建副本之前以**接收人**的身份锁一次(显式目标刚在创建门里锁过,重复加锁
    无害;缺省的默认私有空间不过门,靠这一把)。锁持有到本函数末尾的提交;
    每个成员复制完、写下一行之前再验一次 —— 复制中途不再有提交,这一验
    读的是锁内的角色与状态,是「处理到一半还能不能写」的最后一道。"""
    # 失败即整体回滚,不等调用方在请求结束时关会话:目标项目的行锁与已入队
    # 的副本(场景集、成员关系、成员场景、事件)当场撤掉,再原样抛给调用方
    # 映射 —— 只回滚、不吞错。
    try:
        return await _copy_suite_rows(
            db, suite, target, sharer_disp, target_project=target_project)
    except Exception:
        await db.rollback()
        raise


async def _copy_suite_rows(
    db: AsyncSession, suite: Suite, target: User, sharer_disp: str,
    *, target_project: Project | None,
) -> dict:
    """:func:`deep_copy_suite` 的写入本体:全部只入队,末尾提交一次。"""
    members = (await db.execute(
        select(SuiteMember).where(SuiteMember.suite_id == suite.id)
        .order_by(SuiteMember.sort))).scalars().all()
    if not members:
        raise HTTPException(409, {
            "code": "suite_empty",
            "message": "suite 没有成员,无可拷贝内容"})

    explicit_target = target_project is not None
    if target_project is None:
        # UPC M2:接收人的私有区 = 其默认私有空间(真实容器归属)
        from .project_space import get_default_private_project
        target_project = await get_default_private_project(db, target.id)
    if target_project is None:
        raise HTTPException(404, {
            "code": "default_space_missing",
            "message": f"接收人 {target.username} 没有默认私有空间"
                       "(用户处置未完成或异常状态)"})

    # SUITE_CAP(草稿不计入,Python 侧过滤)/ SUITE_MEMBER_CAP(§7.8)
    own_cfgs = (await db.execute(
        select(Suite.mode_config).where(Suite.project_id == target_project.id)
    )).all()
    n_formal = sum(1 for (cfg,) in own_cfgs
                   if not (cfg or {}).get("draft"))
    if n_formal >= settings.SUITE_CAP:
        raise HTTPException(409, {
            "code": "suite_cap_exceeded",
            "message": f"suite cap per user is {settings.SUITE_CAP}"})
    if len(members) > settings.SUITE_MEMBER_CAP:
        raise HTTPException(409, {
            "code": "suite_member_cap_exceeded",
            "message": f"suite member cap is {settings.SUITE_MEMBER_CAP}"})

    # suite 名冲突:计数后缀(scenario resolve 同款策略;项目内唯一)
    name = suite.name
    existing = {n for (n,) in (await db.execute(
        select(Suite.name).where(
            Suite.project_id == target_project.id)))}
    if name in existing:
        i = 2
        while f"{name}-{i}" in existing:
            i += 1
        name = f"{name}-{i}"

    from datetime import datetime, timezone

    from ..authz.gates import lock_project_write

    await lock_project_write(db, target, target_project, "content.create")
    new_suite = Suite(
        name=name, description=suite.description, owner_id=target.id,
        project_id=target_project.id,
        mode=suite.mode, rev=0,          # 副本 rev 归零(约束 8)
        forked_from_id=suite.id,
        forked_from_owner_name=sharer_disp,
        forked_from_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(new_suite)
    await db.flush()               # 拿 new_suite.id

    mapping: dict[str, str] = {}   # 原 scenarioId → 副本 scenarioId
    sort = 0
    for m in members:
        src = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == m.scenario_id))
        ).scalar_one_or_none()
        if src is None:
            continue               # 瞬态:拷贝窗口内被删 → 跳过(引用随后摘除)
        desired = src.name or src.scenario_id
        if explicit_target:
            resolved = await _resolve_name_in_project(
                db, target_project.id, desired)
        else:
            resolved = (await scenario_store.resolve_name_conflict(
                db, target.id, desired))[0]
        out = await scenario_store.copy_scenario(
            db, src.scenario_id,
            new_owner=target.display_name or target.username,
            new_owner_id=target.id, new_name=resolved,
            project_id=target_project.id,
            activity_kind="scenario.share_copy",
            activity_detail={"viaSuite": suite.id},
            origin_id=src.scenario_id,
            origin_owner_name=src.owner_name or "",
            commit=False)      # 只入队:提交统一在本函数末尾
        # 下一行写之前再验一次(锁内重读角色与状态;拒绝即整体回滚)
        await lock_project_write(db, target, target_project, "content.create")
        db.add(SuiteMember(
            suite_id=new_suite.id,
            scenario_id=out.meta.scenario_id,
            project_id=new_suite.project_id,  # §20.6 校验键随套件
            role=m.role or "main",    # 前置/后置角色随副本(约束 8)
            sort=sort))
        mapping[m.scenario_id] = out.meta.scenario_id
        sort += 1
    if not mapping:
        raise HTTPException(409, {
            "code": "suite_empty",
            "message": "suite 成员在拷贝窗口内全部被删,无可拷贝内容"})
    removed = {m.scenario_id for m in members} - set(mapping)
    new_suite.mode_config = remap_config_references(
        suite.mode_config or {}, mapping, removed)
    await db.commit()
    await db.refresh(new_suite)
    return {"suiteId": new_suite.id, "name": name, "count": len(mapping),
            "mode": new_suite.mode}


async def suite_owner_display(db: AsyncSession, suite: Suite) -> str:
    """深拷贝的来源属主名(约束 8 连带修复:转副本/公共复制都要记原属主,
    不是操作者自己)。"""
    # 属主行按主键取(主键查找不是属主判定,不写等值比较形状)
    row = (await db.get(User, suite.owner_id)
           if suite.owner_id is not None else None)
    if row is None:
        return f"user-{suite.owner_id}"
    return row.display_name or row.username


async def find_public_suite_copies(
    db: AsyncSession, suite_ids: list[int],
) -> dict[int, int]:
    """套件公共副本批量查:``{原套件 id: 公共副本 id}``(forked_from_id =
    原套件 id ∧ 公共项目)—— 行级能力位 hasPublicCopy / unpublish 的数据源,
    列表一条查询不逐行打库。"""
    from .zone import public_project_id

    pid = await public_project_id(db)
    if pid is None or not suite_ids:
        return {}
    rows = (await db.execute(
        select(Suite.forked_from_id, Suite.id)
        .where(Suite.forked_from_id.in_(suite_ids),
               Suite.project_id == pid))).all()
    return {forked_from: sid for forked_from, sid in rows}


async def find_public_suite_copy(db: AsyncSession, suite_id: int) -> Suite | None:
    """套件的公共副本(forked_from_id = 套件 id ∧ 公共项目);无 → None。"""
    copy_id = (await find_public_suite_copies(db, [suite_id])).get(suite_id)
    if copy_id is None:
        return None
    return await db.get(Suite, copy_id)
