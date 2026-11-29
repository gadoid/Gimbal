"""M2a S7.2 提升流程服务(私有 → 普通项目;D7 = 复制,Q1 = 冲突转审批)。

析出分析:carry 层序在两区的解析差 —— 私有区吃 公共项目层 < 执行人
个人层(S4 tier 序),项目区吃 公共项目层 < 项目层(不吃个人层)。
提升后个人层断供 → 凡「个人层 ∨ 项目层」绑定的路径,两区有效值不同
即是冲突(项目层缺口 projectValue=None 同样要裁决:采纳原件值 = 补写
项目层)。别名登记(S6 起团队共享)与账户装载(跟人走)只作提示面。

无冲突 → 立即复制进项目(strip="always":项目成员可读,内置凭证与
数据集敏感列不落副本 —— 与发布复制同口径);有冲突 → pending 申请,
批准时以**批准那一刻**的原件内容复制(decisions 先落项目层再复制,
复制的执行从此吃项目层)。用例集提升:成员场景须已在目标项目
(reference)或私有随行(promote,冲突并入同一张申请单)。
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.composer_scenario import ComposerScenario
from ..models.project import Project, ProjectMember
from ..models.project_promotion import ProjectPromotion
from ..models.suite import Suite, SuiteMember
from ..models.user import User
from . import carry_store, scenario_store
from .run_materialize import referenced_services
from .scenario_store import definition_from_payload


class PromotionError(HTTPException):
    """提升流程错误(detail = {code, message};路由直接抛)。"""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(status_code=status, detail={
            "code": code, "message": message})
        self.code = code
        self.message = message


class SimpleUser:
    """服务内部复用 analyze 的最小用户壳(只需 .id)。"""

    def __init__(self, user_id: int) -> None:
        self.id = user_id


async def require_member(
    db: AsyncSession, project_id: int, user_id: int, *,
    writable: bool = False,
) -> Project:
    """目标项目门:普通项目 + 主体是其成员(公共项目只有「发布」一条路)。
    ``writable=True``(提升 = 往项目里写内容):项目用户(只读 + 执行,
    M2b Q1)→ 403 ``project_role_readonly``。"""
    proj = await db.get(Project, project_id)
    if proj is None:
        raise PromotionError(404, "not_found",
                             f"project not found: {project_id}")
    if proj.kind == "public":
        raise PromotionError(
            422, "public_project_promote_forbidden",
            "公共项目不接受「加入」—— 请使用「发布」")
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id))).scalar_one_or_none()
    if role is None:
        raise PromotionError(404, "not_found",
                             f"project not found: {project_id}")
    if writable and role not in ProjectMember.WRITER_ROLES:
        raise PromotionError(403, "project_role_readonly",
                             "项目用户只能读和执行项目内容,不能加入内容")
    return proj


async def require_project_admin(
    db: AsyncSession, project_id: int, user,
) -> None:
    """裁决门(与项目层 carry 写面同口径):项目管理员 ∨ Admin+。"""
    from ..routers._ownership import has_capability

    if has_capability(user, "ops.write"):
        return
    ids = list((await db.execute(select(ProjectMember.user_id).where(
        ProjectMember.project_id == project_id,
        ProjectMember.role == ProjectMember.ROLE_ADMIN))).scalars().all())
    if user.id not in ids:
        raise PromotionError(403, "not_project_admin",
                             "只有项目管理员可以裁决加入申请")


async def project_admin_ids(db: AsyncSession, project_id: int) -> list[int]:
    return list((await db.execute(select(ProjectMember.user_id).where(
        ProjectMember.project_id == project_id,
        ProjectMember.role == ProjectMember.ROLE_ADMIN))).scalars().all())


async def _scen_in_private_zone(db: AsyncSession, project_id: int) -> bool:
    """场景是否位于私有空间容器(UPC M2:归属列恒非空,私有区由
    容器 kind 判定;套件成员分析用)。"""
    kind = (await db.execute(select(Project.kind).where(
        Project.id == project_id))).scalar_one_or_none()
    return kind == "private"


async def _load_source(
    db: AsyncSession, kind: str, source_id: str, applicant_id: int,
):
    """来源对象门:存在 + 属主是申请人 + 在**申请人私有空间**内
    (UPC M2:私有区 = 真实私有空间容器;旧「project_id 空」判定退役)。"""
    from .zone import my_private_projects

    priv = await my_private_projects(db, applicant_id)
    if kind == "scenario":
        row = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == source_id))).scalar_one_or_none()
        if row is None:
            raise PromotionError(404, "not_found",
                                 f"scenario not found: {source_id}")
        if row.owner_id != applicant_id:
            raise PromotionError(403, "not_owner", "只能加入自己名下的场景")
        if row.project_id not in priv:
            raise PromotionError(
                422, "source_not_private", "场景已在项目中,不能再次加入")
        return row
    if kind == "suite":
        row = ((await db.execute(select(Suite).where(
            Suite.id == int(source_id)))).scalar_one_or_none()
            if source_id.isdigit() else None)
        if row is None:
            raise PromotionError(404, "not_found",
                                 f"suite not found: {source_id}")
        if row.owner_id != applicant_id:
            raise PromotionError(403, "not_owner", "只能加入自己名下的用例集")
        if row.project_id not in priv:
            raise PromotionError(
                422, "source_not_private", "用例集已在项目中,不能再次加入")
        return row
    raise PromotionError(422, "kind_invalid", "kind ∈ scenario | suite")


def _referenced(definition: dict) -> set[str]:
    steps = [s for s in (definition.get("steps") or [])
             if isinstance(s, dict)]
    services = set(referenced_services(steps))
    for svc, b in ((definition.get("config") or {}).get(
            "serviceBindings") or {}).items():
        if isinstance(b, dict) and b.get("alias"):
            services.add(svc)
    return services


async def _carry_conflicts(
    db: AsyncSession, services: set[str], source_project_id: int | None,
    target_project_id: int,
) -> list[dict]:
    """两容器 carry 解析差(冲突清单;§11.2 单选):每容器有效值 =
    公共层 < 容器 Carry 层 < 容器默认执行配置覆盖(未显式时按项目
    默认解析 —— **个人默认不参与后端解析**,原「申请人默认执行配置」
    口径随 §11.2 退役)。绑定的路径里两侧不同即冲突(缺位 = None;
    ``path in`` 判成员而非 .get —— 显式 JSON null 与缺席是两个事实)。"""
    from .exec_config import project_default_carry_overrides

    out: list[dict] = []
    for svc in sorted(services):
        pub = await carry_store.get_bindings(db, svc) or {}
        src_layer = (await carry_store.get_bindings(
            db, svc, scope=("project", source_project_id)) or {}
        ) if source_project_id is not None else {}
        tgt_layer = (await carry_store.get_bindings(
            db, svc, scope=("project", target_project_id)) or {})
        src_cfg = ((await project_default_carry_overrides(
            db, source_project_id)) or {}).get(svc) or {}
        tgt_cfg = ((await project_default_carry_overrides(
            db, target_project_id)) or {}).get(svc) or {}
        paths = (set(src_cfg) | set(tgt_cfg)
                 | set(src_layer) | set(tgt_layer) | set(pub))
        for path in sorted(str(p) for p in paths):
            def _eff(layer: dict, cfg: dict):
                # 计划切片 5:layer = union 条目(墓碑 = 坐标已删除 →
                # (None, removed=True));cfg = 配置覆盖值形(None=显式 null)
                if path in cfg:
                    return cfg[path], False
                if path in layer:
                    e = layer[path]
                    return ((None, True) if e.get("removed")
                            else (e["value"], False))
                pe = pub.get(path)
                if pe is None:
                    return None, False
                return ((None, True) if pe.get("removed")
                        else (pe["value"], False))
            src_v, src_rm = _eff(src_layer, src_cfg)
            tgt_v, tgt_rm = _eff(tgt_layer, tgt_cfg)
            if (src_v, src_rm) != (tgt_v, tgt_rm):
                out.append({
                    "service": svc, "path": path,
                    "sourceValue": src_v, "projectValue": tgt_v,
                    **({"sourceRemoved": True} if src_rm else {}),
                    **({"projectRemoved": True} if tgt_rm else {}),
                })
    return out


async def _scenario_analysis(
    db: AsyncSession, row: ComposerScenario, project_id: int,
) -> dict:
    definition = definition_from_payload(row.payload)
    services = _referenced(definition)
    return {
        "services": sorted(services),
        "conflicts": await _carry_conflicts(
            db, services, row.project_id, project_id),
    }


async def _referenced_slots(db: AsyncSession, payload: dict) -> list[str]:
    """引用的条目(提示面:凭证跟人走,成员各自装载)。"""
    from .service_aliases import (credential_aliases_for,
                                  exec_auth_aliases_of_definition)
    names = await exec_auth_aliases_of_definition(
        db, definition_from_payload(payload))
    slots = (await credential_aliases_for(db, names)).values()
    return sorted(set(slots))


async def _referenced_identity_entries(
    db: AsyncSession, payload: dict, project_id: int,
) -> list[dict]:
    """身份条目分区(决策 1 阶段 4,§5 analyze 升级):逐条目输出
    ``{aliasName, baseService, envLabel, registered, granted,
    projectAccountReady}`` —— 裁决面板 / 项目呈现与账户就绪引导的
    数据面。``slots`` 保持平铺名清单不变(向后兼容);本分区是它的
    明细化。授权 = ``identity_project_grants`` 行(共享即授权)。

    ``projectAccountReady`` **镜像 ``run_prepare._resolve_identities``
    解析口径**(评审 P2 收口):① base_service → 主档 ``services.system``
    派生(条目名 ≠ 系统名时直比恒假);② ref 口径(username-ref 按
    (system, username) 命中,default-ref 只吃 ``is_default`` 行)——
    池里有任意账户 ≠ 就绪;③ **无 env 硬过滤**(执行链 env 只作
    `_pick_one` 取用偏好:同标签唯一 ∨ 全局唯一才落)。就绪 = 解析
    能落一行(0 行 / 多行歧义 = 未就绪)。呈现提示,不拦执行 ——
    执行解析不查授权表,拍板照默认口径。"""
    from ..models.auth_account import AuthAccount
    from ..models.environment import Environment
    from ..models.identity_grant import IdentityProjectGrant
    from ..models.service import Service
    from ..models.service_identity import ServiceIdentity
    from .service_aliases import exec_auth_aliases_of_definition

    names = await exec_auth_aliases_of_definition(
        db, definition_from_payload(payload))
    if not names:
        return []
    rows = (await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service,
               ServiceIdentity.env_id, ServiceIdentity.ref_mode,
               ServiceIdentity.ref_username, Environment.name)
        .outerjoin(Environment, Environment.id == ServiceIdentity.env_id)
        .where(ServiceIdentity.alias_name.in_(names)))).all()
    registered: dict[str, tuple[str, int, str, str, str | None]] = {
        alias: (base, env_id, ref_mode, ref_username, env_name)
        for alias, base, env_id, ref_mode, ref_username, env_name in rows}
    granted_aliases = set((await db.execute(
        select(ServiceIdentity.alias_name)
        .join(IdentityProjectGrant, IdentityProjectGrant.identity_id ==
              ServiceIdentity.id)
        .where(IdentityProjectGrant.project_id == project_id,
               ServiceIdentity.alias_name.in_(names)))).scalars())

    # ① base_service → services.system 派生(主档缺行 = 解析必 missing)
    bases = {base for base, *_ in registered.values()}
    system_of: dict[str, str] = dict((await db.execute(
        select(Service.name, Service.system).where(
            Service.name.in_(bases or {"__none__"})))).all())
    # ②③ 项目池账户一次性取(ref 口径 + 取用偏好都在内存裁)
    pool = (await db.execute(
        select(AuthAccount.system, AuthAccount.username,
               AuthAccount.env_id, AuthAccount.is_default).where(
            AuthAccount.project_id == project_id))).all()

    def _pick_one(cands: list, tag: int) -> bool:
        """镜像 run_prepare._pick_one:同标签唯一 ∨ 全局唯一 → 落行。"""
        if len(cands) == 1:
            return True
        same = [c for c in cands if c[2] == tag]
        return len(same) == 1

    def _ready(base: str, env_id: int, ref_mode: str, ref_username: str) -> bool:
        sysname = system_of.get(base)
        if not sysname:
            return False
        if ref_mode == "username" and ref_username:
            cands = [a for a in pool
                     if a[0] == sysname and a[1] == ref_username]
        else:  # default:吃池内默认账户(§8.3 同构)
            cands = [a for a in pool if a[0] == sysname and a[3]]
        return _pick_one(cands, env_id)

    out: list[dict] = []
    for alias in names:
        base, env_id, ref_mode, ref_username, env_name = \
            registered.get(alias, ("", None, "default", "", None))
        out.append({
            "aliasName": alias, "baseService": base,
            "envLabel": env_name or "", "registered": alias in registered,
            "granted": alias in granted_aliases,
            "projectAccountReady": bool(base) and _ready(
                base, env_id or 0, ref_mode, ref_username),
        })
    return out


async def _grant_identities(
    db: AsyncSession, promo: ProjectPromotion, payloads: list[dict],
) -> int:
    """批量 upsert 授权(共享即授权,execute/approve 落面):
    引用条目 × promo.project_id,``source_promotion_id`` 溯源;幂等
    (已存在跳过)。返回新建行数。"""
    from ..models.identity_grant import IdentityProjectGrant
    from ..models.service_identity import ServiceIdentity
    from .service_aliases import exec_auth_aliases_of_definition

    names: set[str] = set()
    for payload in payloads:
        names.update(await exec_auth_aliases_of_definition(
            db, definition_from_payload(payload)))
    if not names:
        return 0
    ids = (await db.execute(
        select(ServiceIdentity.id).where(
            ServiceIdentity.alias_name.in_(names)))).scalars().all()
    if not ids:
        return 0
    have = set((await db.execute(
        select(IdentityProjectGrant.identity_id).where(
            IdentityProjectGrant.identity_id.in_(ids),
            IdentityProjectGrant.project_id == promo.project_id)))
        .scalars())
    made = 0
    for identity_id in ids:
        if identity_id in have:
            continue
        db.add(IdentityProjectGrant(
            identity_id=identity_id, project_id=promo.project_id,
            source_promotion_id=promo.id))
        made += 1
    return made


async def revoke_grants(db: AsyncSession, promo_id: int) -> int:
    """共享回滚删授权(§5:回滚 → 删授权;按 source_promotion_id 溯源
    删,只删本表 —— 条目本体与项目数据不动)。幂等;当前状态机
    (approve 终态)下正常流不会触发,供 reject/withdraw 兜底与将来
    「撤销已批准」扩展复用。"""
    from sqlalchemy import delete as sa_delete

    from ..models.identity_grant import IdentityProjectGrant
    res = await db.execute(sa_delete(IdentityProjectGrant).where(
        IdentityProjectGrant.source_promotion_id == promo_id))
    return int(res.rowcount or 0)


async def analyze_promotion(
    db: AsyncSession, *, kind: str, source_id: str,
    project_id: int, user,
) -> dict:
    """析出分析(创建申请前的前置预览,与创建同口径)。"""
    await require_member(db, project_id, user.id, writable=True)
    src = await _load_source(db, kind, source_id, user.id)
    blockers: list[dict] = []
    if kind == "scenario":
        analysis = await _scenario_analysis(db, src, project_id)
        slots = await _referenced_slots(db, src.payload)
        identity_entries = await _referenced_identity_entries(
            db, src.payload, project_id)
    else:
        # 用例集:成员场景须已在目标项目(reference)或私有随行(promote);
        # 其余(他人私有 / 别的项目 / 公共副本 / 已删)= 阻断项
        members = (await db.execute(select(SuiteMember).where(
            SuiteMember.suite_id == src.id).order_by(
            SuiteMember.sort))).scalars().all()
        plan: list[dict] = []
        conflicts: list[dict] = []
        services: set[str] = set()
        for m in members:
            scen = (await db.execute(select(ComposerScenario).where(
                ComposerScenario.scenario_id == m.scenario_id))
            ).scalar_one_or_none()
            if scen is None:
                blockers.append({"scenarioId": m.scenario_id,
                                 "reason": "missing"})
                continue
            # 同区触发器(S1.5)钉死私有套件成员必私有;「已在项目」=
            # 该场景此前单独提升过 —— 项目里有 forked_from_id 指向它的
            # 副本,直接 reference(多副本取最近更新的)
            if scen.project_id == project_id:
                plan.append({"scenarioId": m.scenario_id,
                             "action": "reference", "role": m.role or "main"})
            elif await _scen_in_private_zone(db, scen.project_id):
                # UPC M2:私有区 = 场景所属容器 kind 判定(旧
                # 「project_id 空」分支退役);私有成员可随行提升
                promoted = (await db.execute(
                    select(ComposerScenario.scenario_id)
                    .where(ComposerScenario.project_id == project_id,
                           ComposerScenario.forked_from_id == scen.scenario_id)
                    .order_by(ComposerScenario.updated_at.desc())
                    .limit(1))).scalar_one_or_none()
                if promoted is not None:
                    plan.append({"scenarioId": m.scenario_id,
                                 "action": "reference",
                                 "copyOf": promoted,
                                 "role": m.role or "main"})
                elif scen.owner_id == src.owner_id:
                    plan.append({"scenarioId": m.scenario_id,
                                 "action": "promote",
                                 "role": m.role or "main"})
                    sub = await _scenario_analysis(db, scen, project_id)
                    conflicts += [{**c, "scenarioId": m.scenario_id}
                                  for c in sub["conflicts"]]
                    services.update(sub["services"])
                else:
                    blockers.append({"scenarioId": m.scenario_id,
                                     "reason": "not_owner"})
            else:
                blockers.append({"scenarioId": m.scenario_id,
                                 "reason": "in_other_project"})
        slots: list[str] = []
        identity_entries: list[dict] = []
        for m in members:
            scen = (await db.execute(select(ComposerScenario.payload).where(
                ComposerScenario.scenario_id == m.scenario_id))
            ).scalar_one_or_none()
            if scen:
                slots += await _referenced_slots(db, scen)
                identity_entries += await _referenced_identity_entries(
                    db, scen, project_id)
        analysis = {"services": sorted(services), "conflicts": conflicts,
                    "memberPlan": plan}
    return {**analysis, "blockers": blockers,
            "slots": sorted(set(slots)),
            # 身份条目分区(阶段 4 §5):slots 的逐条目明细(授权状态 +
            # 账户就绪);suite 分支重复名在此按条目名去重保序
            "identityEntries": list({
                e["aliasName"]: e for e in identity_entries}.values())}


async def _promote_scenario(
    db: AsyncSession, src: ComposerScenario, project_id: int,
) -> str:
    """复制场景进项目(同属主 = 维护者不变;strip=always 不落明文)。"""
    applicant = await db.get(User, src.owner_id)
    resolved, _ = await scenario_store.resolve_name_conflict(
        db, src.owner_id, src.name or src.scenario_id)
    out = await scenario_store.copy_scenario(
        db, src.scenario_id,
        new_owner=(applicant.display_name or applicant.username
                   if applicant else f"user-{src.owner_id}"),
        new_owner_id=src.owner_id, new_name=resolved,
        activity_kind="scenario.promoted",
        activity_detail={"projectId": project_id},
        origin_id=src.scenario_id,
        origin_owner_name=src.owner_name or "",
        project_id=project_id, strip="always")
    return out.meta.scenario_id


async def execute_promotion_copy(
    db: AsyncSession, promo: ProjectPromotion,
    decisions: list[dict], *, approver,
) -> dict:
    """复制执行(立即加入 ∨ 批准那一刻):先落「采纳原件值」裁决到
    项目层(**合并写** —— 只动 use=source 的路径,不动项目层其余值),
    再按当前原件内容复制。前置:调用方已过权限门与状态门。"""
    by_service: dict[str, dict[str, Any]] = {}
    for d in decisions:
        if d.get("use") == "source":
            # 计划切片 5:采纳墓碑(removed)写墓碑条目,其余包值条目
            by_service.setdefault(d["service"], {})[d["path"]] = (
                {"removed": True} if d.get("removed")
                else {"value": d.get("sourceValue")})
    for svc, entries in by_service.items():
        current = await carry_store.get_bindings(
            db, svc, scope=("project", promo.project_id))
        await carry_store.put_bindings(
            db, svc, {**current, **entries},
            updated_by_id=approver.id,
            updated_by_name=(approver.display_name or approver.username
                             if approver else f"user-{approver.id}"),
            scope=("project", promo.project_id))
    if promo.kind == "scenario":
        src = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == promo.source_id))
        ).scalar_one_or_none()
        if src is None:
            raise PromotionError(409, "source_deleted",
                                 "原件已删除,无法完成加入")
        made = await _grant_identities(db, promo, [src.payload])
        if made:
            await db.flush()
        return {"scenarioId": await _promote_scenario(
            db, src, promo.project_id)}
    # 用例集:按批准那一刻重新核对成员计划(原件在申请期间可能改过)
    suite = (await db.execute(select(Suite).where(
        Suite.id == int(promo.source_id)))).scalar_one_or_none()
    if suite is None:
        raise PromotionError(409, "source_deleted",
                             "原用例集已删除,无法完成加入")
    analysis = await analyze_promotion(
        db, kind="suite", source_id=promo.source_id,
        project_id=promo.project_id, user=SimpleUser(promo.applicant_id))
    if analysis["blockers"]:
        raise PromotionError(409, "members_blocked",
                             "成员场景状态变化,重新发起加入申请")
    from datetime import datetime, timezone
    from .suite_copy import suite_owner_display
    # 目标项目内名唯一(uq_suites_project_name,UPC M2 换轴):计数后缀
    existing = {n for (n,) in (await db.execute(
        select(Suite.name).where(
            Suite.project_id == promo.project_id))).all()}
    name = suite.name
    if name in existing:
        i = 2
        while f"{name}-{i}" in existing:
            i += 1
        name = f"{name}-{i}"
    new_suite = Suite(
        name=name, description=suite.description,
        owner_id=suite.owner_id, mode=suite.mode, rev=0,
        project_id=promo.project_id,
        forked_from_id=suite.id,
        forked_from_owner_name=await suite_owner_display(db, suite),
        forked_from_at=datetime.now(timezone.utc).replace(tzinfo=None),
        mode_config={})
    db.add(new_suite)
    await db.flush()
    mapping: dict[str, str] = {}
    sort = 0
    copied: list[str] = []
    for m in analysis["memberPlan"]:
        scen = (await db.execute(select(ComposerScenario).where(
            ComposerScenario.scenario_id == m["scenarioId"]))
        ).scalar_one()
        if m["action"] == "reference":
            new_sid = m.get("copyOf") or scen.scenario_id
        else:
            new_sid = await _promote_scenario(db, scen, promo.project_id)
            copied.append(new_sid)
        db.add(SuiteMember(suite_id=new_suite.id, scenario_id=new_sid,
                           project_id=new_suite.project_id,
                           role=m["role"], sort=sort))
        mapping[m["scenarioId"]] = new_sid
        sort += 1
    from .suite_copy import remap_config_references
    members_now = (await db.execute(select(SuiteMember).where(
        SuiteMember.suite_id == suite.id))).scalars().all()
    removed = {m.scenario_id for m in members_now} - set(mapping)
    new_suite.mode_config = remap_config_references(
        suite.mode_config or {}, mapping, removed)
    # 共享即授权(阶段 4 §5):成员场景引用条目批量落授权(approve 面)
    member_payloads = (await db.execute(
        select(ComposerScenario.payload).where(
            ComposerScenario.scenario_id.in_(
                {m["scenarioId"] for m in analysis["memberPlan"]}
                or {"__none__"})))).scalars().all()
    made = await _grant_identities(db, promo, list(member_payloads))
    if made:
        await db.flush()
    return {"suiteId": new_suite.id, "copiedScenarioIds": copied}


async def source_changed_since(
    db: AsyncSession, promo: ProjectPromotion,
) -> bool:
    """原件在申请后是否改过(审批页提示;批准按当前内容复制)。"""
    if promo.kind == "scenario":
        row = (await db.execute(select(ComposerScenario.updated_at).where(
            ComposerScenario.scenario_id == promo.source_id))
        ).scalar_one_or_none()
    else:
        row = (await db.execute(select(Suite.updated_at).where(
            Suite.id == int(promo.source_id)))).scalar_one_or_none()
    return row is not None and promo.created_at is not None \
        and row > promo.created_at
