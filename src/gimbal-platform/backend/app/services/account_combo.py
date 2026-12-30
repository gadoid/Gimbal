"""账户组合:资源 CRUD、绑定闸与引用统计(UPC M2;组合 v4 §5 适配 UPC)。

组合 = 服务 → 已登记身份条目的引用集(``payload.entries``),归属
真实项目容器(``project_id``,§5;v4 的 (scope, scope_id) 多态归属随
UPC 收敛)。本模块职责:

* **CRUD/默认/revision** —— 条目全量校验只在**保存面**(复用
  ``validate_binding_aliases``:别名存在 ∧ 与服务键同基础服务);
  ``revision`` 仅条目变化 +1(元数据修改只动 updated_at + 审计);
  默认组合每项目至多一个(部分唯一索引为并发权威,置默认原子切换)。
* **能力闸** —— §7 矩阵:公共项目不创建组合(422;能力关闭必须在
  API 层拒绝,AC-07/26);创建门 = 项目内容写权(private 属主 /
  normal 可写成员,经 ``project_access.resolve_content_target``)。
* **引用统计与删除保护** —— 引用唯一事实源是方案**显式列**
  ``account_combos`` ← ``composer_run_schemes.account_combo_id``(§20.2,
  不扫 payload):被引用的组合删除 → 409 ``account_combo_in_use`` +
  引用方案清单(含所属场景);in-use 复核与删除同事务,不级联解绑。
* **绑定闸**(:func:`require_combo_bindable`)—— 方案保存面的组合
  绑定校验:存在 ∧ 可读 ∨ 同区(§5.1 硬同区 = combo.project_id ==
  scenario.project_id,两个私有空间同属一人也互斥)。

执行装配的垫底合并(``combo_base``/``scheme_bindings_with_combo``)
随 M3 执行装配接入;此处先立读取面(方案显式列 → 条目映射)。

**参与者组合**(第四步第一片,2026-12-27;台账 §3.177):``kind =
participant`` 的组合一个系统、每个基础服务一条 ``participants``(参与者键 →
身份条目名),只给执行配置条目引用 —— 不可绑到运行方案、不参与默认预选。
条目校验复用执行配置的参与者绑定写闸(键的字符集、条目已登记且同基础
服务),另加「全部条目同一系统」。删除闸多一路:被配置引用同样 409
``account_combo_in_use``(``detail.configs`` 点名)。

条目引用组合的**写面闸**(:func:`validate_combo_references`)与引用关系的
落库(:func:`sync_combo_refs`,关联表与配置内容同一事务)也在这里;读面的
展开在 ``services/exec_config.expand_combo_refs``,两边的生效映射同一个纯
函数(:func:`resolve_reference`)。
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, NamedTuple

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.account_combo import (
    KIND_PARTICIPANT,
    KIND_SERVICE_ALIAS,
    AccountCombo,
)
from ..models.composer_run_scheme import ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from ..models.exec_config import ExecConfig, ExecConfigComboRef
from ..policies import capability_enabled


class ComboError(Exception):
    """组合域业务违例(路由层映射 HTTP;``status`` + ``code``)。"""

    def __init__(self, status: int, code: str, message: str,
                 detail: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail or {}


def _entries_map(combo: AccountCombo) -> dict[str, str]:
    """``payload.entries`` → {service: alias}(形状无效条目跳过;
    保存面已全量校验,这里是读面的机械投影)。"""
    out: dict[str, str] = {}
    for entry in (combo.payload or {}).get("entries") or []:
        if not isinstance(entry, dict):
            continue
        service, alias = entry.get("service"), entry.get("alias")
        if (isinstance(service, str) and service
                and isinstance(alias, str) and alias):
            out[service] = alias
    return out


def kind_of(combo: Any) -> str:
    """组合的代次:原有组合(service_alias)/ 参与者组合(participant)。
    造出来的行(SimpleNamespace)没有这一列时按原有组合。"""
    return getattr(combo, "kind", None) or KIND_SERVICE_ALIAS


def participants_map(combo: AccountCombo) -> dict[str, dict[str, str]]:
    """参与者组合的 ``payload.entries`` → {service: {参与者键: 身份条目名}}
    (原有组合与形状无效的条目 → 空;与 ``_entries_map`` 同为读面投影)。"""
    out: dict[str, dict[str, str]] = {}
    if kind_of(combo) != KIND_PARTICIPANT:
        return out
    for entry in (combo.payload or {}).get("entries") or []:
        if not isinstance(entry, dict):
            continue
        service, mapping = entry.get("service"), entry.get("participants")
        if not (isinstance(service, str) and service and isinstance(mapping, dict)):
            continue
        clean = {str(k): str(v) for k, v in mapping.items()
                 if isinstance(k, str) and k and isinstance(v, str) and v}
        if clean:
            out[service] = clean
    return out


async def load_participant_combos(
    db: AsyncSession, combo_ids: Iterable[int], *, lock: bool = False,
) -> dict[int, AccountCombo]:
    """一次取齐被引用的组合(执行配置的装载面与写面校验共用;装载缓存按行
    复用内容,一次派发里每份组合只读这一遍)。``lock`` = 写面:``FOR KEY
    SHARE`` 并持有到提交 —— 与删除事务串行,校验通过到提交之间组合不会被
    删掉;改条目的 UPDATE(不动键)不受阻挡,读到的仍是本语句那快照上的一版,
    之后组合删掉参与者由读面的孤立差异规则接住。"""
    ids = sorted({int(c) for c in combo_ids if isinstance(c, int)})
    if not ids:
        return {}
    stmt = select(AccountCombo).where(AccountCombo.id.in_(ids))
    if lock:
        stmt = stmt.with_for_update(key_share=True)
    return {c.id: c for c in (await db.execute(stmt)).scalars().all()}


class ResolvedRef(NamedTuple):
    """引用条目展开的三件套(见 :func:`resolve_reference`)。"""

    #: 组合在该服务上的参与者映射
    inherited: dict[str, str]
    #: 并进去的覆盖(键是组合里声明过的那些)
    overrides: dict[str, str]
    #: 孤立差异:组合里已经没有这些参与者
    orphans: tuple[str, ...]

    @property
    def merged(self) -> dict[str, str]:
        """生效映射 = 继承 ∪ 有效覆盖(孤立差异不并:那一格没有映射)。"""
        return {**self.inherited, **self.overrides}


def resolve_reference(
    combo: Any, service: str, overrides: dict | None,
) -> ResolvedRef:
    """引用条目在某个服务上的生效映射(解析稿 §1.1;纯函数,读面与反查
    同源)。组合里没有这个服务的条目(之后被删掉的那一代)= 全部落空:配置
    里对它的每一份覆盖都是孤立差异。调用面先确认组合在、且是参与者组合
    (:class:`ExecConfigComboUnusable` / 写面 422 各自报)。"""
    inherited = participants_map(combo).get(service, {})
    overrides = {str(k): str(v) for k, v in (overrides or {}).items()
                 if isinstance(k, str) and k and isinstance(v, str) and v}
    return ResolvedRef(
        inherited=dict(inherited),
        overrides={k: v for k, v in overrides.items() if k in inherited},
        orphans=tuple(sorted(k for k in overrides if k not in inherited)))


@dataclass
class ComboBase:
    """组合条目映射、溯源与缺失信号(执行/预检装配的读取面)。"""

    combo_id: int | None
    name: str
    revision: int
    entries: dict[str, str] = field(default_factory=dict)
    missing: bool = False

    @property
    def bound(self) -> bool:
        return self.combo_id is not None


async def combo_base(db: AsyncSession, combo_id: int | None) -> ComboBase:
    """按方案显式列的组合 id 纯读取条目映射(§3.2 校验职责分层:
    自身不校验条目 —— 全量校验在保存面,执行/预检按引用服务校验)。"""
    if not isinstance(combo_id, int):
        return ComboBase(None, "", 0)
    combo = await db.get(AccountCombo, combo_id)
    if combo is None:
        return ComboBase(combo_id, "", 0, missing=True)
    return combo_base_of(combo)


def combo_base_of(combo: AccountCombo) -> ComboBase:
    """\u5df2\u53d6\u5230\u7684\u7ec4\u5408\u884c \u2192 \u8bfb\u53d6\u9762\u6295\u5f71
    (\u4e0e combo_base \u540c\u4e00\u53e3\u5f84;\u4e00\u6b21\u53d6\u9f50\u591a\u4efd\u7ec4\u5408\u7684\u6279\u91cf\u8bfb\u9762\u7528,
    \u514d\u5f97\u9010\u4efd\u518d\u67e5\u4e00\u904d)。"""
    return ComboBase(combo.id, combo.name, combo.revision or 1,
                     _entries_map(combo))


def pad_bindings(bindings: dict | None, combo: ComboBase) -> dict:
    """组合垫底(面内既有服务键原样胜出;组合永远垫底,v4 §3.1)。"""
    out = dict(bindings or {})
    if not combo.bound:
        return out
    for service, alias in combo.entries.items():
        if service not in out:
            out[service] = {"alias": alias}
    return out


async def scheme_bindings_with_combo(
    db: AsyncSession, scheme: ComposerRunScheme,
) -> dict:
    """方案生效身份绑定 = {**组合条目, **方案 serviceBindings}
    (逐服务 {alias} 形状,与 ServiceBinding wire 同形)。绑定唯一事实
    源是显式列,M3 各装配面经此取基础。"""
    combo = await combo_base(db, scheme.account_combo_id)
    return effective_scheme_bindings(scheme.payload, combo)


def effective_scheme_bindings(payload: dict | None, combo: ComboBase | None) -> dict:
    """\u65b9\u6848\u751f\u6548\u8eab\u4efd\u7ed1\u5b9a = {**\u7ec4\u5408\u6761\u76ee, **\u65b9\u6848 serviceBindings}
    (\u9010\u670d\u52a1 {alias} \u5f62\u72b6;\u9762\u5185\u65e2\u6709\u952e\u80dc\u51fa,\u7ec4\u5408\u57ab\u5e95)。
    \u65b9\u6848\u81ea\u5df1\u7684\u5217\u4e0e\u7ec4\u5408\u7684\u5408\u5e76\u53ea\u6709\u8fd9\u4e00\u5904\u5904\u65b9 —— \u9010\u65b9\u6848\u53d6\u7684
    scheme_bindings_with_combo \u4e0e\u5df2\u6279\u91cf\u62ff\u5230\u7ec4\u5408\u7684\u8bfb\u9762(\u8d26\u6237\u53cd\u67e5)
    \u90fd\u7ecf\u6b64;\u6ca1\u6709\u7ec4\u5408(None)= \u53ea\u6709\u65b9\u6848\u81ea\u5df1\u7684\u7ed1\u5b9a。"""
    from ..schemas.scenario_composer import scrub_retired_bindings

    scrubbed = scrub_retired_bindings((payload or {}).get("serviceBindings"))
    return pad_bindings(scrubbed, combo) if combo is not None else scrubbed


# ── 校验(保存面全量;§3.2 职责分层)──────────────────────────────

async def _system_of_services(db: AsyncSession, services: set[str]) -> dict[str, str]:
    """目录服务 → 所属系统(主档缺行的服务不在结果里)。"""
    from ..models.service import Service

    rows = (await db.execute(select(Service.name, Service.system).where(
        Service.name.in_(services or {"__none__"})))).all()
    return {name: system for name, system in rows}


async def _validate_participant_entries(
    db: AsyncSession, entries: list[dict],
) -> str:
    """参与者组合的条目:形状 ``{service, participants}``(参与者映射非空、不带
    ``alias``)、同一服务只一条;键的字符集与条目归属走执行配置的参与者绑定
    写闸(同一道口径:键 ``participant_key_invalid``、条目 ``slot_alias_unknown``
    / ``slot_alias_mismatch``);**全部条目同一系统**(「新组合优先按单系统维护」,
    页面稿 P04;``account_combo_cross_system``)。返回所属系统名(随 payload
    存下来,列表与筛选用)。"""
    seen: set[str] = set()
    shaped: list[SimpleNamespace] = []
    if not entries:
        # 一条都没有:是「条目不合法」,不是往下取首条时越界(评审一轮 P1)
        raise ComboError(
            422, "account_combo_entry_invalid",
            "参与者组合至少要有一个服务的参与者映射(条目不能为空)")
    for e in entries:
        service = e.get("service") if isinstance(e, dict) else None
        mapping = e.get("participants") if isinstance(e, dict) else None
        if (not isinstance(service, str) or not service
                or not isinstance(mapping, dict) or not mapping
                or (isinstance(e, dict) and e.get("alias") is not None)):
            raise ComboError(
                422, "account_combo_entry_invalid",
                "参与者组合条目须为 {service, participants}:参与者映射非空、"
                "不带 alias")
        if service in seen:
            raise ComboError(
                422, "account_combo_entry_invalid",
                f"服务 {service!r} 在组合中重复(一条一服务)")
        seen.add(service)
        shaped.append(SimpleNamespace(service=service, participants=dict(mapping)))
    from .service_aliases import BindingAliasInvalid, validate_participant_bindings

    try:
        await validate_participant_bindings(db, shaped)
    except BindingAliasInvalid as e:
        raise ComboError(422, e.code, e.message) from None
    systems = await _system_of_services(db, seen)
    first = entries[0]["service"]
    owner = systems.get(first)
    missing = sorted(s for s in seen if s not in systems)
    cross = sorted(s for s in seen if s in systems and systems[s] != owner)
    if owner is None or cross:
        raise ComboError(
            422, "account_combo_cross_system",
            "参与者组合须在同一个系统内:" + (
                f"服务 {missing[0]!r} 的主档缺失,无法判定所属系统"
                if owner is None else
                f"服务 {first!r} 属 {owner!r}," + "、".join(
                    f"{s!r} 属 {systems[s]!r}" for s in cross)))
    return owner


async def _validate_entries(
    db: AsyncSession, entries: list[dict], *, kind: str = KIND_SERVICE_ALIAS,
) -> str | None:
    """条目逐条过保存面校验:原有组合 → validate_binding_aliases(别名存在 ∧
    同基础服务),形状/重复服务 → 422 account_combo_entry_invalid;参与者组合
    → :func:`_validate_participant_entries`(返回所属系统,原有组合返回 None)。"""
    if kind == KIND_PARTICIPANT:
        return await _validate_participant_entries(db, entries)
    seen: set[str] = set()
    bindings: dict[str, dict] = {}
    for e in entries:
        if (not isinstance(e, dict) or not isinstance(e.get("service"), str)
                or not e.get("service")
                or not isinstance(e.get("alias"), str) or not e.get("alias")):
            raise ComboError(422, "account_combo_entry_invalid",
                             "组合条目须为 {service, alias} 且两者非空")
        service = e["service"]
        if service in seen:
            raise ComboError(
                422, "account_combo_entry_invalid",
                f"服务 {service!r} 在组合中重复(一条一服务)")
        seen.add(service)
        bindings[service] = {"alias": e["alias"]}
    from .service_aliases import BindingAliasInvalid, validate_binding_aliases

    try:
        await validate_binding_aliases(db, bindings)
    except BindingAliasInvalid as e:
        raise ComboError(422, e.code, e.message) from None
    return None


def _check_capability(project_kind: str) -> None:
    """§7 能力矩阵:公共项目不创建组合(关闭必须在 API 层拒绝)。"""
    if not capability_enabled(project_kind, "account_combo"):
        raise ComboError(
            422, "account_combo_capability_disabled",
            f"{project_kind} 项目未开放账户组合能力(§7 能力矩阵)")


# ── CRUD ─────────────────────────────────────────────────────────

def _payload_of(entries: list[dict], *, kind: str = KIND_SERVICE_ALIAS,
                system: str | None = None) -> dict:
    if kind == KIND_PARTICIPANT:
        return {"system": system, "entries": [
            {"service": e["service"],
             "participants": dict(sorted(
                 (str(k), str(v)) for k, v in e["participants"].items()))}
            for e in entries]}
    return {"entries": [
        {"service": e["service"], "alias": e["alias"]} for e in entries]}


async def create_combo(
    db: AsyncSession, *, project: Any, name: str, description: str = "",
    entries: list[dict] | None = None, is_default: bool = False,
    updated_by_id: int | None = None, kind: str = KIND_SERVICE_ALIAS,
) -> AccountCombo:
    """新建组合(创建门由路由层经 resolve_content_target 完成;能力
    闸在此)。条目形状/重复/别名校验先行;项目内重名 → 409。``kind``:
    原有组合(缺省)/ 参与者组合 —— 后者不参与默认预选(带 isDefault → 422)。"""
    _check_capability(project.kind)
    if kind not in (KIND_SERVICE_ALIAS, KIND_PARTICIPANT):
        raise ComboError(422, "account_combo_kind_invalid",
                         f"未知的组合类型: {kind!r}")
    if kind == KIND_PARTICIPANT and is_default:
        raise ComboError(
            422, "account_combo_kind_mismatch",
            "参与者组合不参与默认预选(它只给执行配置条目引用)")
    entries = entries or []
    system = await _validate_entries(db, entries, kind=kind)
    dup = (await db.execute(select(AccountCombo.id).where(
        AccountCombo.project_id == project.id,
        AccountCombo.name == name))).scalar_one_or_none()
    if dup is not None:
        raise ComboError(409, "account_combo_name_exists",
                         f"账户组合名 '{name}' 已存在")
    row = AccountCombo(
        project_id=project.id, name=name, description=description or "",
        is_default=bool(is_default), payload=_payload_of(
            entries, kind=kind, system=system),
        revision=1, updated_by_id=updated_by_id, kind=kind)
    db.add(row)
    await db.flush()
    return row


async def update_combo(
    db: AsyncSession, combo: AccountCombo, *,
    name: str | None = None, description: str | None = None,
    entries: list[dict] | None = None,
    updated_by_id: int | None = None,
) -> AccountCombo:
    """整体替换式更新:None = 不改;entries 显式给值(含 [])整体替换,
    逐条过保存面校验;**仅条目有实质变化 revision +1**(元数据只动
    updated_at + 审计,不制造新身份映射版本)。代次(``kind``)不可改:条目
    按行自己的代次校验。"""
    kind = kind_of(combo)
    if name is not None:
        dup = (await db.execute(select(AccountCombo.id).where(
            AccountCombo.project_id == combo.project_id,
            AccountCombo.name == name,
            AccountCombo.id != combo.id))).scalar_one_or_none()
        if dup is not None:
            raise ComboError(409, "account_combo_name_exists",
                             f"账户组合名 '{name}' 已存在")
        combo.name = name
    if description is not None:
        combo.description = description
    if entries is not None:
        system = await _validate_entries(db, entries, kind=kind)
        new_payload = _payload_of(entries, kind=kind, system=system)
        if new_payload != (combo.payload or {}):
            combo.payload = new_payload
            combo.revision += 1
    combo.updated_by_id = updated_by_id
    await db.flush()
    return combo


async def set_default(db: AsyncSession, combo: AccountCombo) -> AccountCombo:
    """换默认(同项目旧默认自动摘除;同事务原子切换,部分唯一索引
    为并发权威)。默认仅用于新建/另存方案的**预选提示**,不参与解析、
    不静默自动绑定(§5.1)。参与者组合没有「默认」(它不绑方案)。"""
    from sqlalchemy import update

    if kind_of(combo) == KIND_PARTICIPANT:
        raise ComboError(
            422, "account_combo_kind_mismatch",
            "参与者组合不参与默认预选(它只给执行配置条目引用)")
    await db.execute(
        update(AccountCombo)
        .where(AccountCombo.project_id == combo.project_id,
               AccountCombo.is_default.is_(True),
               AccountCombo.id != combo.id)
        .values(is_default=False))
    combo.is_default = True
    await db.flush()
    return combo


async def referencing_schemes(
    db: AsyncSession, combo_id: int,
) -> list[dict]:
    """引用清单(引用统计/删除前差异确认;显式列 SQL,不扫 payload):
    ``[{schemeId, schemeName, scenarioId, scenarioName}]``。"""
    rows = (await db.execute(
        select(ComposerRunScheme.scheme_id, ComposerRunScheme.name,
               ComposerRunScheme.scenario_id, ComposerScenario.name)
        .where(ComposerRunScheme.account_combo_id == combo_id)
        .outerjoin(ComposerScenario, and_(
            ComposerScenario.project_id == ComposerRunScheme.project_id,
            ComposerScenario.scenario_id == ComposerRunScheme.scenario_id))
        .order_by(ComposerRunScheme.scenario_id, ComposerRunScheme.name)
    )).all()
    return [{"schemeId": s, "schemeName": n,
             "scenarioId": sid, "scenarioName": (sn or sid)}
            for s, n, sid, sn in rows]


async def reference_count(db: AsyncSession, combo_id: int) -> int:
    return (await db.execute(select(func.count()).select_from(
        ComposerRunScheme).where(
            ComposerRunScheme.account_combo_id == combo_id))).scalar_one()


async def referencing_configs(
    db: AsyncSession, combo_id: int,
) -> list[dict]:
    """引用这份组合的执行配置(关联表 ``exec_config_combo_refs``,显式列 SQL,
    不扫 payload):``[{configId, configName, services: [引用它的服务条目]}]``,
    按配置 id 排序。"""
    rows = (await db.execute(
        select(ExecConfigComboRef.exec_config_id, ExecConfig.name,
               ExecConfigComboRef.service)
        .where(ExecConfigComboRef.combo_id == combo_id)
        .join(ExecConfig, ExecConfig.id == ExecConfigComboRef.exec_config_id)
        .order_by(ExecConfigComboRef.exec_config_id, ExecConfigComboRef.service)
    )).all()
    out: dict[int, dict] = {}
    for cid, name, service in rows:
        item = out.setdefault(cid, {"configId": cid, "configName": name,
                                    "services": []})
        item["services"].append(service)
    return list(out.values())


async def config_reference_counts(
    db: AsyncSession, combo_ids: list[int],
) -> dict[int, int]:
    """一批组合各自被几套执行配置引用(列表的批量计数;与 ``referenceCount``
    同一做法 —— group by,不逐行查)。"""
    if not combo_ids:
        return {}
    rows = (await db.execute(
        select(ExecConfigComboRef.combo_id,
               func.count(ExecConfigComboRef.exec_config_id.distinct()))
        .where(ExecConfigComboRef.combo_id.in_(combo_ids))
        .group_by(ExecConfigComboRef.combo_id))).all()
    return dict(rows)


async def config_referenced(db: AsyncSession, combo_id: int) -> bool:
    """这份组合有没有被任何执行配置引用(关联表里有没有行)。组合写面「改 / 换
    默认」的闸用(改造计划 S09 评审项:被配置引用的组合归配置管理)—— 与行能力位
    同一事实,那边走批量计数 :func:`config_reference_counts`。"""
    return (await config_reference_counts(db, [combo_id])).get(combo_id, 0) > 0


class ComboReferenceInvalid(Exception):
    """执行配置条目引用组合的写面闸不通过(调用方映射 422;``code``):
    ``exec_config_reference_conflict`` / ``exec_config_reference_scope`` /
    ``exec_config_combo_not_found`` / ``exec_config_combo_kind`` /
    ``exec_config_combo_service`` / ``exec_config_override_orphaned``,覆盖目标
    另带参与者绑定闸自己的码(``participant_key_invalid`` /
    ``slot_alias_unknown`` / ``slot_alias_mismatch``)。"""

    def __init__(self, code: str, message: str, *, service: str,
                 combo_id: int | None = None,
                 participants: list[str] | None = None,
                 alias: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.service = service
        self.combo_id = combo_id
        self.participants = list(participants or [])
        self.alias = alias


async def validate_combo_references(
    db: AsyncSession, systems: list, *, project_id: int | None,
) -> None:
    """执行配置 ``systems`` 的引用模式写面闸(创建与 PATCH 共用,挂在
    ``routers/exec_configs._validate_systems`` 末尾;``systems`` 的元素是
    ``SystemSubConfig`` 模型)。先后固定:

    ① 条目自身一致 —— 引用模式必须带 ``comboRef``、不得同时直接写
    ``participants``;直接模式不得带 ``comboRef`` / ``overrides``
    (同码 ``exec_config_reference_conflict``:一个条目只有一个来源);
    ② 只有**项目行**能引用(``exec_config_reference_scope``):个人配置照旧
    只能直接配置 —— 个人组合的归属未定义(解析稿 §1.1);
    ③ 组合存在且属于**本项目** —— 不存在与「别的项目的」同一句
    ``exec_config_combo_not_found``,不泄露别的项目有没有这份组合(同区校验
    退到应用层:执行配置是个人 / 项目共用单表,个人行没有项目 id,套不上
    库层同区外键);是参与者组合(``exec_config_combo_kind``);含本条的
    服务(``exec_config_combo_service``);
    ④ 覆盖先过参与者绑定闸(键的字符集、目标已登记且同服务 —— 与直接配置
    同一道闸),再核键是组合在该服务上声明的参与者
    (``exec_config_override_orphaned``:孤立差异不进库)。

    读组合行加 ``FOR KEY SHARE`` 并持有到提交(见
    :func:`load_participant_combos`)。"""
    refs: list[tuple[str, int, dict]] = []
    for s in systems or []:
        service = str(getattr(s, "service", "") or "")
        mode = getattr(s, "mode", "direct") or "direct"
        combo_id = getattr(s, "comboRef", None)
        overrides = dict(getattr(s, "overrides", None) or {})
        if mode == "direct":
            if combo_id is not None or overrides:
                raise ComboReferenceInvalid(
                    "exec_config_reference_conflict",
                    "直接配置的条目不带 comboRef / overrides;"
                    "要引用参与者组合请把该条设为 mode: reference",
                    service=service)
            continue
        if combo_id is None:
            raise ComboReferenceInvalid(
                "exec_config_reference_conflict",
                "引用模式的条目必须带 comboRef(参与者组合的 id)",
                service=service)
        if getattr(s, "participants", None):
            raise ComboReferenceInvalid(
                "exec_config_reference_conflict",
                "引用模式的条目不再直接写 participants;"
                "与组合的差异写进 overrides(键 = 组合里声明的参与者)",
                service=service)
        refs.append((service, int(combo_id), overrides))
    if not refs:
        return
    if project_id is None:
        raise ComboReferenceInvalid(
            "exec_config_reference_scope",
            "个人执行配置不能引用参与者组合(组合归属于项目);"
            "要共用一份参与者映射,请在项目执行配置里引用",
            service=refs[0][0])
    combos = await load_participant_combos(
        db, [c for _s, c, _o in refs], lock=True)
    for service, combo_id, overrides in refs:
        combo = combos.get(combo_id)
        if combo is None or combo.project_id != project_id:
            raise ComboReferenceInvalid(
                "exec_config_combo_not_found",
                f"参与者组合 #{combo_id} 不存在,或不是本项目的组合",
                service=service, combo_id=combo_id)
        if kind_of(combo) != KIND_PARTICIPANT:
            raise ComboReferenceInvalid(
                "exec_config_combo_kind",
                f"组合「{combo.name}」不是参与者组合"
                "(原有组合只给运行方案绑定,不含参与者映射)",
                service=service, combo_id=combo_id)
        inherited = participants_map(combo).get(service)
        if not inherited:
            raise ComboReferenceInvalid(
                "exec_config_combo_service",
                f"组合「{combo.name}」没有服务 {service} 的参与者映射",
                service=service, combo_id=combo_id)
    from .service_aliases import BindingAliasInvalid, validate_participant_bindings

    try:
        await validate_participant_bindings(db, [
            SimpleNamespace(service=service, participants=overrides)
            for service, _c, overrides in refs if overrides])
    except BindingAliasInvalid as e:
        raise ComboReferenceInvalid(
            e.code, e.message, service=e.service, alias=e.alias) from None
    for service, combo_id, overrides in refs:
        orphans = sorted(
            k for k in overrides
            if k not in participants_map(combos[combo_id]).get(service, {}))
        if orphans:
            raise ComboReferenceInvalid(
                "exec_config_override_orphaned",
                f"组合「{combos[combo_id].name}」在 {service} 上没有参与者 "
                f"{'、'.join(orphans)};覆盖只能针对组合里声明的参与者",
                service=service, combo_id=combo_id, participants=orphans)


async def sync_combo_refs(
    db: AsyncSession, config_id: int, systems: list | None,
) -> None:
    """关联表 ``exec_config_combo_refs`` 与配置内容**同一事务**整份替换
    (创建 / PATCH / 复制三个写点都先 flush 拿到行 id 再调;删配置行由
    CASCADE 带走)。``systems`` = 落库的 payload 形状(list[dict]):只有
    ``mode = reference`` 的条目成行,一条一服务(与 payload 的分组键同一
    唯一性,主键 (exec_config_id, service))。复制不经写面闸,照源配置成行
    (引用的组合删不掉 —— 删除闸 409,库层 NO ACTION 兜底)。"""
    refs = {
        str(s.get("service") or ""): s["comboRef"]
        for s in systems or []
        if isinstance(s, dict) and s.get("mode") == "reference"
        and isinstance(s.get("comboRef"), int)}
    from sqlalchemy import delete as sa_delete

    await db.execute(sa_delete(ExecConfigComboRef).where(
        ExecConfigComboRef.exec_config_id == config_id))
    if refs:
        db.add_all([
            ExecConfigComboRef(exec_config_id=config_id, service=service,
                               combo_id=combo_id)
            for service, combo_id in sorted(refs.items())])
    await db.flush()


async def delete_combo(db: AsyncSession, combo: AccountCombo) -> None:
    """删除保护(§5.1:引用中的组合不可直接删除,禁止级联解绑):
    in-use 复核与删除同事务。两路引用 —— 被方案引用 / 被执行配置引用 ——
    任一非空 → 409 ``account_combo_in_use``,``detail`` 分别带 ``schemes``
    与 ``configs`` 清单(库层 ``fk_exec_config_combo_refs_combo`` NO ACTION
    兜底并发)。"""
    refs = await referencing_schemes(db, combo.id)
    cfgs = await referencing_configs(db, combo.id)
    if refs or cfgs:
        parts = []
        if refs:
            parts.append(f"被 {len(refs)} 个方案引用,须先解绑或换绑")
        if cfgs:
            parts.append(f"被 {len(cfgs)} 套执行配置引用,须先把这些配置"
                         "改为直接配置或改引用其他组合")
        raise ComboError(
            409, "account_combo_in_use",
            f"组合{'、'.join(parts)}后再删除",
            detail={"schemes": refs, "configs": cfgs})
    await db.delete(combo)
    await db.flush()


# ── 诊断与探测上下文(切片 7 增项;M4 切片 13 前置,只读)────────────

async def diagnose_entries(
    db: AsyncSession, project: Any, entries: list[dict],
    viewer_id: int | None,
) -> list[dict]:
    """组合条目诊断(只读;探测上下文与既有组合详情共用):逐条目给
    注册事实与解析信号 —— 别名已登记 ∧ 与服务键同基础服务(保存面
    同源校验)、目标系统实例接入、本人/项目池账户装载(§8.3 ref 语义
    同构,不给任何账号信息)。``ok`` = 结构可保存(registered ∧
    baseMatch);运行信号为 Advisory,由前端提示「执行前需装载」。"""
    out: list[dict] = []
    if not entries:
        return out
    # 参与者组合:一条「服务 × 参与者键 → 条目」摊成逐条目的诊断行(带
    # participantKey);原有组合的条目原样
    flat: list[dict] = []
    for e in entries:
        if isinstance(e, dict) and isinstance(e.get("participants"), dict):
            for key, alias in e["participants"].items():
                flat.append({"service": e.get("service"), "alias": alias,
                             "participantKey": key})
        else:
            flat.append(e if isinstance(e, dict) else {})
    from ..models.auth_account import AuthAccount
    from ..models.service import Service
    from ..models.service_identity import ServiceIdentity
    from ..models.system_env_instance import SystemEnvInstance

    aliases = {e.get("alias") for e in flat
               if isinstance(e.get("alias"), str)}
    idents = {i.alias_name: i for i in (await db.execute(
        select(ServiceIdentity).where(
            ServiceIdentity.alias_name.in_(aliases or {"__none__"}))
    )).scalars().all()} if aliases else {}
    bases = {i.base_service for i in idents.values()}
    system_of = dict((await db.execute(
        select(Service.name, Service.system).where(
            Service.name.in_(bases or {"__none__"})))).all()) if bases \
        else {}
    sysnames = {s for s in system_of.values() if s}
    inst_counts = dict((await db.execute(
        select(SystemEnvInstance.system, func.count())
        .where(SystemEnvInstance.system.in_(sysnames or {"__none__"}))
        .group_by(SystemEnvInstance.system))).all()) if sysnames else {}
    # 本人池账户(ref 解析判定源;仅聚合信号,不回传账号)
    my_accounts: list[AuthAccount] = []
    if viewer_id is not None and sysnames:
        my_accounts = list((await db.execute(
            select(AuthAccount).where(
                AuthAccount.owner_id == viewer_id,
                AuthAccount.system.in_(sysnames)))).scalars().all())
    proj_accounts: list[AuthAccount] = []
    if project is not None and getattr(project, "kind", None) == "normal" \
            and sysnames:
        proj_accounts = list((await db.execute(
            select(AuthAccount).where(
                AuthAccount.project_id == project.id,
                AuthAccount.system.in_(sysnames)))).scalars().all())

    def _resolved(ident: ServiceIdentity | None, accounts: list) -> bool:
        """ref 语义(§8.3 不校验标签;与 slot-status 判定同构)。"""
        if ident is None:
            return False
        sysname = system_of.get(ident.base_service)
        if not sysname:
            return False
        if ident.ref_mode == "username":
            return any(a.system == sysname
                       and a.username == ident.ref_username
                       for a in accounts)
        return any(a.system == sysname and a.is_default for a in accounts)

    for e in flat:
        service = e.get("service")
        alias = e.get("alias")
        ident = idents.get(alias) if isinstance(alias, str) else None
        registered = ident is not None
        base_match = bool(registered and ident.base_service == service)
        sysname = system_of.get(ident.base_service) if registered else None
        out.append({
            "service": service,
            "alias": alias,
            "participantKey": e.get("participantKey"),
            "aliasRegistered": registered,
            "baseMatch": base_match,
            "system": sysname,
            "instanceCount": int(inst_counts.get(sysname, 0))
            if sysname else 0,
            "myAccountsLoaded": _resolved(ident, my_accounts),
            "projectAccountsAvailable": _resolved(ident, proj_accounts),
            "ok": registered and base_match,
        })
    return out


def _draft_signature(entries: list[dict], kind: str) -> list:
    """草稿条目的比较签名:原有组合 = 排序后的 {service, alias} 对;参与者
    组合 = 排序后的 (service, 排序后的参与者映射)。"""
    if kind == KIND_PARTICIPANT:
        return sorted(
            (e.get("service"), tuple(sorted((e.get("participants") or {}).items())))
            for e in entries
            if isinstance(e, dict) and isinstance(e.get("participants"), dict))
    return sorted((e.get("service"), e.get("alias")) for e in entries
                  if isinstance(e.get("service"), str)
                  and isinstance(e.get("alias"), str))


def _combo_signature(combo: AccountCombo) -> list:
    """既有组合的比较签名(与 ``_draft_signature`` 同一代次同一形状)。"""
    if kind_of(combo) == KIND_PARTICIPANT:
        return sorted((svc, tuple(sorted(mapping.items())))
                      for svc, mapping in participants_map(combo).items())
    return sorted(_entries_map(combo).items())


async def find_reuse_candidate(
    db: AsyncSession, project: Any, name: str | None,
    entries: list[dict], *, kind: str = KIND_SERVICE_ALIAS,
) -> tuple[bool, int | None]:
    """同候选探测(切片 13 重试语义):当前项目按 name 查找;命中则按
    **service 排序**比较条目 —— 完全一致才算可复用(相同名称但内容不同
    不得误复用;项目内名称唯一)。返回 (name_exists, matching_combo_id)。
    草稿按**自己的代次**(``kind``,探测入参带来的)出签名再与同名组合比:
    两代组合的签名形状不同(原有 = {service, alias} 对,参与者 = 服务 →
    排序后的参与者映射),拿一代的草稿撞上另一代的同名组合只算重名,
    不算可复用。"""
    if not name:
        return False, None
    combo = (await db.execute(select(AccountCombo).where(
        AccountCombo.project_id == project.id,
        AccountCombo.name == name))).scalar_one_or_none()
    if combo is None:
        return False, None
    if _draft_signature(entries, kind) == _combo_signature(combo):
        return True, combo.id
    return True, None


# ── 方案绑定闸(run-schemes 保存面;§16.1)──────────────────────────

async def require_combo_bindable(
    db: AsyncSession, user: Any, scenario_row: Any, combo_id: int | None,
    *, lock: bool = True,
) -> AccountCombo | None:
    """方案绑定闸:存在 ∧ 可读 ∧ **同区**(§5.1 硬同区 =
    combo.project_id == scenario.project_id;两个私有空间同属一人也
    互斥)。None = 解绑/未绑定,恒过。可选锁组合行串行化删除竞态。"""
    from . import project_access

    if combo_id is None:
        return None
    stmt = select(AccountCombo).where(AccountCombo.id == combo_id)
    if lock:
        stmt = stmt.with_for_update()
    combo = (await db.execute(stmt)).scalar_one_or_none()
    if combo is not None:
        from ..models.project import Project

        proj = await db.get(Project, combo.project_id)
        if proj is None or not await project_access.can_view_project(
                db, user.id, proj):
            combo = None
    if combo is None:
        raise ComboError(422, "account_combo_not_found",
                         f"组合不存在或不可读: {combo_id}")
    if kind_of(combo) == KIND_PARTICIPANT:
        raise ComboError(
            422, "account_combo_kind_mismatch",
            "参与者组合只给执行配置条目引用,不能绑定到运行方案")
    if combo.project_id != scenario_row.project_id:
        raise ComboError(422, "account_combo_scope_mismatch",
                         "组合与方案父场景须同项目(§5.1 硬同区)")
    return combo
