"""执行配置的执行链消费面(v2.10 §11.2 单选契约;执行配置分层②)。

管理面(CRUD)在 ``routers/exec_configs``;本模块是**派发/预览链的
解析入口**:把一行配置摊平成链条消费的值对象。

单选序(§11.2 规范性,所有容器一致):

* **Explicit > ProjectDefault > None** —— 显式选定本人的个人配置或
  **当前项目**的项目配置;其他归属/不存在/失效/无 use 权限一律拒绝,
  **不降级**(fail-closed)。``exec_config.use`` 与 ``read`` 是两个
  权限:个人配置 use = 实际执行主体本人;项目配置 use = 项目执行面
  (§6 ``project.execute`` —— 含 private 属主/normal 三种成员角色)。
* **个人默认不参与后端自动解析**(§11.2:仅交互预选;签核项「取消
  个人默认自动回退」)—— 未显式时按**项目默认**行解析,且默认行
  同样过 use 面(0072「默认失权被拒」:行存在而当前主体无
  ``can_use_project_config`` → 拒绝,不降级为无配置);无项目默认
  行 → 无配置(全链回落零配置,显式传参才吃配置)。
* **单选对配置的全部字段生效**(§11.2 验收例):选定配置整体替换
  项目默认配置 —— 绑定/圈定/carry 覆盖都只来自选定行;项目 Carry
  资源层(公共 < 项目)与配置层正交,照常参与。
* **方案固定(Q04,2026-12-22)** —— 运行方案可固定一份执行配置
  (``composer_run_schemes.exec_config_id``),优先级 **Explicit >
  SchemePin > ProjectDefault > None**:请求显式选了听请求;否则方案
  固定了就用固定的;都没有走项目默认行。固定的行按「显式」过同一条
  use 面(存的人能用 ≠ 跑的人能用,执行主体不符照拒,不降级)。
  规则只在 ``services/execution_context.resolve_effective_context``
  一处实现,预检 / 令牌槽位 / 预览 / 派发 / 编排单元共用。

入口规则(0072,计划切片 2 —— 「令牌/编排/临时不吃」的旧排除随
本片取消,load_choice 对所有入口生效):JWT 手动与个人 Token 以场景
所属项目为目标项目(显式 = 本人个人行或当前项目行,缺省 = 项目默认);
项目 Token 只能显式选当前项目的配置(受其 scope 与边界约束),缺省
取项目默认;graph 显式携带由调用方 409 ``exec_config_unsupported``,
  各单元按单元场景所属项目取项目默认;临时调用无项目,只能显式选
  发起主体本人的个人配置,没有默认层。

引用模式(第四步第一片,2026-12-27;台账 §3.177):项目配置的服务条目可以
不直接写参与者映射,而是引用一份**参与者组合**(``systems[].mode =
"reference"`` + ``comboRef`` + ``overrides``,解析稿 §1.1)。装载时展开一次
(:func:`expand_combo_refs`)—— 下游(解析链 ``_resolve_participants``、令牌
范围、预览)拿到的 ``participants`` 已经是「组合的映射 ∪ 有效覆盖」,不改。
引用跟随**最新修订**:修订号随选择带出(``combo_refs``),进 ``resourceVersion``
与订阅指纹。
"""
from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.exec_config import ExecConfig


class ExecConfigNotFound(LookupError):
    """显式选定的执行配置不存在/不属本人/无 use 权限(调用方映射 404)。
    ``message`` 可覆盖(方案固定失效时给带处置指引的话)。"""

    def __init__(self, config_id: int, message: str | None = None) -> None:
        super().__init__(message or f"exec config not found: {config_id}")
        self.config_id = config_id


class ExecConfigComboUnusable(Exception):
    """执行配置条目引用的参与者组合用不了(第四步第一片):已不存在
    (``missing``)、不属于配置所在的项目(``scope`` —— 写面闸只管保存那一刻,
    行的内容被别的路径带到别的项目之后,装载不去解析别项目的组合),或不再是
    参与者组合(``kind`` —— 库里直接改的)。**不降级**成直接配置 —— 那会
    静默少掉这一格的身份;留着孤立覆盖顶上更不行。预检 ``contextError`` /
    派发与生效预览 409 ``exec_config_combo_unusable``,带 ``service`` /
    ``comboId`` / ``reason``。"""

    def __init__(self, config_id: int, service: str, combo_id: int,
                 reason: str, config_name: str = "") -> None:
        what = ("已不存在" if reason == "missing"
                else "不属于这套配置所在的项目" if reason == "scope"
                else "已不是参与者组合")
        super().__init__(
            f"执行配置「{config_name}」(#{config_id})在服务 {service} 上引用的"
            f"参与者组合 #{combo_id} {what}:请把该条目改回直接配置,"
            f"或改引用其他参与者组合")
        self.config_id = config_id
        self.service = service
        self.combo_id = combo_id
        self.reason = reason


@dataclass(frozen=True)
class ComboRefInfo:
    """引用条目展开后的样子(``ExecConfigChoice.combo_refs``:服务 → 本对象):
    引用的是哪份组合、哪一版(``combo_id`` / ``name`` / ``revision``),组合在
    该服务上的参与者映射(``inherited``),并进去的覆盖(``overrides``),与
    **孤立差异**(``orphans``:组合里已经没有这个参与者,配置里对它的覆盖
    还在 —— 不并进生效映射,那一格按缺口报 ``override_orphaned``)。"""

    combo_id: int
    name: str
    revision: int
    inherited: dict[str, str]
    overrides: dict[str, str]
    orphans: tuple[str, ...]


@dataclass(frozen=True)
class ExecConfigChoice:
    """一次执行选定的执行配置(摊平形态;零凭证值零地址值)。

    ``explicit`` = 是否显式选定(§11.2 单选的闸:未显式 = 项目默认行
    兜底;绑定/圈定/carry 全部来自选定行)。
    ``circled`` = 圈定集(决策 1 圈定即承诺):生效行 systems[].aliases
    的并集,**非空 = 白名单生效**、空 = 未圈定(存量兼容,等同关闭)。
    """
    config_id: int
    name: str
    is_default: bool
    explicit: bool
    # 别名全名 → 条目名(换池内取用;注入标签不变)
    bindings: dict[str, str] = field(default_factory=dict)
    # 目录服务名 → {字段: JSON 值|null=显式注入 null}(计划切片 5:
    # 值分型,对象/数组原样;union 值行的 tombstone 归入 removals)
    carry_overrides: dict[str, dict[str, Any]] = field(
        default_factory=dict)
    # 目录服务名 → (carry 键,…)(§11.4 remove 指针解码后的平键;被删
    # 键从生效 carry 对象消失,预览/物化同源,不再回填)
    carry_removals: dict[str, tuple[str, ...]] = field(
        default_factory=dict)
    # 圈定集(条目名并集;空 = 未圈定,执行闸跳过)
    circled: frozenset[str] = field(default_factory=frozenset)
    # 参与者绑定(映射来源第一步):目录服务名 → {参与者键: 条目名}。
    # 与 bindings 是两个来源:这里的映射选定行是默认行时同样生效
    # (Q05),旧换用仍只在显式选定时效
    participants: dict[str, dict[str, str]] = field(default_factory=dict)
    # 行的归属层(Q04 方案固定配置):personal = 个人行 / project = 项目行
    scope: str = "project"
    # 行的修订号与执行投影(与订阅确认指纹同一个块,见
    # choice_fingerprint_block)。
    # 与上面的内容出自**同一次读行**:执行上下文快照记的就是装载时消费
    # 的那一版,不另查第二遍(第二十七轮评审 P1-01 —— 派发期间配置被改,
    # 二次读到的修订 / 投影与单元实际用的内容对不上)。None = 没有行
    # (EMPTY_CHOICE / 造出来的行没有这一列)。
    revision: int | None = None
    projection: dict | None = None
    # 行所属的项目(项目行;个人行为 None)。派发内的装载缓存按行复用内容时
    # 用它核对「这一行确实属于当前项目」—— 显式选到别的项目的行照旧拒,
    # 不因为行内容已经在缓存里就放过去。
    project_id: int | None = None
    # 引用模式的条目(第四步第一片):目录服务名 → (组合 id, 覆盖)。
    # ``choice_of_row`` 的机械投影(行里写了什么);生效映射由
    # :func:`expand_combo_refs` 在装载时展开进 ``participants``
    references: dict[str, tuple[int, dict[str, str]]] = field(
        default_factory=dict)
    # 展开结果(目录服务名 → ComboRefInfo):只有经 :func:`load_choice` 装载的
    # 选择才有;修订号随这一份带出,``resourceVersion`` 与订阅指纹据此跟随
    # 组合的最新修订
    combo_refs: dict[str, ComboRefInfo] = field(default_factory=dict)

    @property
    def combo_versions(self) -> tuple[tuple[int, int], ...]:
        """引用到的组合 ``(id, revision)``,按 id 排序去重(两份条目可以引用
        同一份组合)—— ``resourceVersion`` 与指纹块 ``combos`` 同出这一份。"""
        return tuple(sorted(
            {(i.combo_id, int(i.revision)) for i in self.combo_refs.values()}))


EMPTY_CHOICE = ExecConfigChoice(
    config_id=0, name="", is_default=False, explicit=False)


def decode_carry_removal_pointer(pointer: str) -> str:
    """§11.4 remove 指针(相对服务对象)→ **最终请求体路径**:
    ``/headers/legacy`` → ``headers.legacy``;``~1``→``/``、``~0``→``~``;
    ``$.`` 前缀值表键写法兼容剥除(寻址统一按体路径);非法转义/空段/
    进入数组的段拒绝(ValueError —— 写面映射 422)。"""
    import re as _re

    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError(f"remove 指针须以 / 开头: {pointer!r}")
    parts: list[str] = []
    for tok in pointer[1:].split("/"):
        if "~" in tok and _re.search(r"~(?![01])", tok):
            raise ValueError(f"remove 指针转义非法: {pointer!r}")
        tok = tok.replace("~1", "/").replace("~0", "~")
        if tok.startswith("$."):      # 值表键写法兼容($.headers.legacy)
            tok = tok[2:]
        if not tok or tok.isdigit():
            raise ValueError(
                f"remove 指针含空段/数组下标段(进入数组拒绝): {pointer!r}")
        parts.append(tok)
    return ".".join(parts)


def _body_key(key: str) -> str:
    """配置覆盖键 → 体路径($. 前缀剥除;与 merge 的键归一同式)。"""
    return key[2:] if key.startswith("$.") else key


def _flatten(systems: Any) -> tuple[dict[str, str],
                                    dict[str, dict[str, Any]],
                                    dict[str, tuple[str, ...]],
                                    frozenset[str],
                                    dict[str, dict[str, str]]]:
    """payload systems → 链条值对象(计划切片 5 union 贯通):
    carryOverrides 条目 = ``{"value"}`` | ``{"removed": true}`` 两形
    (严格 union)或存量裸形(str | None)—— 三形都收;union 值行拆出
    JSON 值(None = 显式注入 JSON null),tombstone 行归入该服务的
    removals(体路径,与 carryRemovals 指针解码后的键同域)。
    末项 = 参与者绑定(服务 → {键: 条目名},映射来源第一步)。"""
    bindings: dict[str, str] = {}
    carries: dict[str, dict[str, Any]] = {}
    removals: dict[str, tuple[str, ...]] = {}
    circled: set[str] = set()
    participants: dict[str, dict[str, str]] = {}
    for s in systems or []:
        if not isinstance(s, dict):
            continue
        for k, v in (s.get("bindings") or {}).items():
            if isinstance(k, str) and isinstance(v, str) and v:
                bindings[k] = v
        svc = str(s.get("service") or "")
        _pm = {
            k: v for k, v in (s.get("participants") or {}).items()
            if isinstance(k, str) and k and isinstance(v, str) and v}
        if _pm:
            participants[svc] = _pm
        carry = s.get("carryOverrides")
        if isinstance(carry, dict) and carry:
            vals: dict[str, Any] = {}
            rms: list[str] = []
            for k, v in carry.items():
                if not isinstance(k, str):
                    continue
                if isinstance(v, dict):
                    if v.get("removed"):
                        rms.append(_body_key(k))
                        continue
                    v = v.get("value")
                vals[k] = v
            if vals:
                carries[svc] = vals
            if rms:
                removals[svc] = tuple(rms)
        rem = s.get("carryRemovals")
        if isinstance(rem, list) and rem:
            removals[svc] = tuple(
                (removals.get(svc) or ())
                + tuple(decode_carry_removal_pointer(p) for p in rem))
        for a in (s.get("aliases") or []):
            if isinstance(a, str) and a.strip():
                circled.add(a.strip())
    return bindings, carries, removals, frozenset(circled), participants


def _references_of(
    systems: Any,
) -> dict[str, tuple[int, dict[str, str]]]:
    """payload systems 里引用模式的条目 → {服务: (组合 id, 覆盖)}(机械投影:
    ``mode = reference`` 且带整数 ``comboRef`` 才算;覆盖的值须是非空串)。"""
    out: dict[str, tuple[int, dict[str, str]]] = {}
    for s in systems or []:
        if not (isinstance(s, dict) and s.get("mode") == "reference"
                and isinstance(s.get("comboRef"), int)):
            continue
        overrides = {
            str(k): str(v) for k, v in (s.get("overrides") or {}).items()
            if isinstance(k, str) and k and isinstance(v, str) and v}
        out[str(s.get("service") or "")] = (s["comboRef"], overrides)
    return out


def choice_of_row(row: ExecConfig, *, explicit: bool) -> ExecConfigChoice:
    systems = (row.payload or {}).get("systems")
    bindings, carries, removals, circled, participants = _flatten(systems)
    # getattr:造出来的行(SimpleNamespace)可能没有修订号列
    _rev = getattr(row, "revision", None)
    return ExecConfigChoice(
        config_id=row.id, name=row.name, is_default=row.is_default,
        explicit=explicit, bindings=bindings, carry_overrides=carries,
        carry_removals=removals, circled=circled, participants=participants,
        references=_references_of(systems),
        # getattr:测试与部分调用面用 SimpleNamespace 造行,没有归属列时按项目行
        scope=("personal" if getattr(row, "principal_id", None) is not None
               else "project"),
        # 修订号与投影与上面摊平的内容同出这一行(快照不再二次读)
        revision=(int(_rev) if _rev is not None else None),
        projection=execution_projection(row),
        project_id=getattr(row, "project_id", None))


async def can_use_project_config(
    db: AsyncSession, user_id: int, project_id: int,
) -> bool:
    """项目配置的 ``exec_config.use`` 面(§11.2「区分 use 与 read」):
    项目执行能力 = active 容器 ∧ 可见 ∧(private 属主 ∨ normal 成员
    —— §6 三种成员角色均具 ``project.execute``)。公共项目无项目配置
    (§7 能力矩阵),恒 False。"""
    from ..models.project import Project, ProjectMember

    proj = await db.get(Project, project_id)
    if proj is None or proj.status != Project.STATUS_ACTIVE:
        return False
    if proj.kind == Project.KIND_PRIVATE:
        return proj.owner_id == user_id
    if proj.kind == Project.KIND_PUBLIC:
        return False
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id))).scalar_one_or_none()
    return role is not None


async def resolve_config_row(
    db: AsyncSession, user_id: int, project_id: int | None,
    config_id: int | None,
) -> ExecConfig | None:
    """§11.2 单选的**行解析**(:func:`load_choice` 与订阅绑定共用,
    规则不得漂移):显式 → 本人个人行或当前项目行;未显式 → 项目
    默认行(**同样过 use 面**,0072「默认失权被拒」);无项目默认行 /
    无项目语境 → None。归属错误/不存在/无 use 权限 →
    :class:`ExecConfigNotFound`,不降级。"""
    if config_id is not None:
        row = await db.get(ExecConfig, config_id)
        if row is None:
            raise ExecConfigNotFound(config_id)
        if row.principal_id is not None:
            # 个人配置:仅实际执行主体本人可显式选择(§11.2)
            if row.principal_id != user_id:
                raise ExecConfigNotFound(config_id)
        else:
            # 项目配置:仅当前项目可用 + 项目执行面(use 权限独立于 read)
            if (project_id is None or row.project_id != project_id
                    or not await can_use_project_config(
                        db, user_id, row.project_id)):
                raise ExecConfigNotFound(config_id)
        return row
    if project_id is None:
        return None
    row = (await db.execute(
        select(ExecConfig).where(
            ExecConfig.project_id == project_id,
            ExecConfig.is_default.is_(True)))).scalar()
    if row is None:
        return None
    # 项目默认 use 面(fail-closed):行存在而当前主体无执行面 → 拒,
    # 不降级为「无配置」—— 显式与默认同一条闸(计划切片 2)。
    if not await can_use_project_config(db, user_id, project_id):
        raise ExecConfigNotFound(row.id)
    return row


async def load_choice(
    db: AsyncSession, user_id: int, project_id: int | None,
    config_id: int | None,
) -> ExecConfigChoice | None:
    """§11.2 单选解析(执行与预览同源):显式 → 本人个人行或当前项目
    行(归属错误/不存在/无 use 权限 → :class:`ExecConfigNotFound`,
    调用方 404,不降级);未显式 → 项目默认行(explicit=False);
    无项目默认行 / 无项目语境 → None(零配置,显式传参才吃)。
    行里带引用模式的条目时接着展开(:func:`expand_combo_refs`;组合用不了
    抛 :class:`ExecConfigComboUnusable`,不降级)。"""
    row = await resolve_config_row(db, user_id, project_id, config_id)
    if row is None:
        return None
    choice = choice_of_row(row, explicit=config_id is not None)
    if not choice.references:
        return choice
    return await expand_combo_refs(db, choice)


async def expand_combo_refs(
    db: AsyncSession, choice: ExecConfigChoice,
) -> ExecConfigChoice:
    """引用条目展开(装载时做一次;派发内的装载缓存缓存的就是展开后的
    内容 —— 一次派发里每份组合只读这一遍,逐单元各读的话管理员恰好在两个
    单元之间改了组合,拼出来的就是两版)。

    * 生效映射 = 组合在该服务上的参与者映射 ∪ 有效覆盖
      (:func:`account_combo.resolve_reference`),并进 ``participants``;孤立
      差异**不并**:那一格没有映射 → 解析链按缺口报,``reason`` 点名
      ``override_orphaned``(失败关闭:不拿覆盖值顶上)。
    * 圈定:配置已经圈了身份(``circled`` 非空 = 白名单生效)时,继承与覆盖到
      的条目视同圈定 —— 引用条目没法把继承来的条目逐个写进 ``aliases``,
      不并入的话白名单一生效它们全被 ``identity_not_circled`` 拦住;没圈过
      (空集)**不**因为引用而打开白名单(与等价的直接配置同一行为)。
    * 组合已不存在 / 不属于配置所在的项目 / 不再是参与者组合 →
      :class:`ExecConfigComboUnusable`(读面同样核「同项目」:写面闸只管保存
      那一刻,行被别的路径挪了项目之后,装载不得去解析别项目的组合 —— 那是
      越区的身份映射)。
    """
    from ..models.account_combo import KIND_PARTICIPANT
    from .account_combo import (
        kind_of,
        load_participant_combos,
        resolve_reference,
    )

    combos = await load_participant_combos(
        db, [combo_id for combo_id, _o in choice.references.values()])
    participants = dict(choice.participants)
    infos: dict[str, ComboRefInfo] = {}
    # 白名单生效与否看行自己圈的集(引用并入之前的那一份)
    circled = set(choice.circled)
    for service, (combo_id, overrides) in sorted(choice.references.items()):
        combo = combos.get(combo_id)
        if combo is None:
            raise ExecConfigComboUnusable(
                choice.config_id, service, combo_id, "missing", choice.name)
        if combo.project_id != choice.project_id:
            raise ExecConfigComboUnusable(
                choice.config_id, service, combo_id, "scope", choice.name)
        if kind_of(combo) != KIND_PARTICIPANT:
            raise ExecConfigComboUnusable(
                choice.config_id, service, combo_id, "kind", choice.name)
        resolved = resolve_reference(combo, service, overrides)
        merged = resolved.merged
        if merged:
            participants[service] = merged
        else:
            participants.pop(service, None)
        if circled:
            circled.update(merged.values())
        infos[service] = ComboRefInfo(
            combo_id=combo.id, name=combo.name,
            revision=int(combo.revision or 1),
            inherited=resolved.inherited, overrides=resolved.overrides,
            orphans=resolved.orphans)
    return dataclasses.replace(
        choice, participants=participants, circled=frozenset(circled),
        combo_refs=infos)


def execution_projection(row: ExecConfig) -> dict:
    """最终执行投影(0072,计划切片 2):systems 的 service、aliases、
    bindings、carryOverrides、carryRemovals,规范化排序后进指纹 ——
    description/tags 不参与执行,不入投影(改说明不该触发重确认)。
    canonical JSON 在指纹侧按 sort_keys 再兜底,此处显式排序让投影
    形状本身稳定(排障对照友好)。"""
    systems: list[dict] = []
    raw = sorted(
        (s for s in ((row.payload or {}).get("systems") or [])
         if isinstance(s, dict)),
        key=lambda s: str(s.get("service") or ""))
    for s in raw:
        systems.append({
            "service": str(s.get("service") or ""),
            "aliases": sorted(str(a) for a in (s.get("aliases") or [])
                              if isinstance(a, str) and a.strip()),
            "bindings": dict(sorted(
                (k, v) for k, v in (s.get("bindings") or {}).items()
                if isinstance(k, str) and isinstance(v, str) and v)),
            "carryOverrides": dict(sorted(
                (k, v) for k, v in (s.get("carryOverrides") or {}).items()
                if isinstance(k, str))),
            "carryRemovals": sorted(
                str(p) for p in (s.get("carryRemovals") or [])
                if isinstance(p, str) and p),
        })
        # 参与者绑定进指纹(映射来源第一步)—— **只在非空时带键**:存量
        # 配置的投影逐字节不变,已绑定的订阅不会因为这次改动被迫重确认
        _pm = {
            str(k): str(v) for k, v in (s.get("participants") or {}).items()
            if isinstance(k, str) and k and isinstance(v, str) and v}
        if _pm:
            systems[-1]["participants"] = dict(sorted(_pm.items()))
        # 引用模式的条目(第四步第一片):mode / comboRef / overrides 进投影 ——
        # 同样只在引用时带键,存量配置的投影逐字节不变。组合那一版不在这里:
        # 指纹块另带 combos(:func:`choice_fingerprint_block`)
        if s.get("mode") == "reference" and isinstance(s.get("comboRef"), int):
            systems[-1]["mode"] = "reference"
            systems[-1]["comboRef"] = s["comboRef"]
            systems[-1]["overrides"] = dict(sorted(
                (str(k), str(v)) for k, v in (s.get("overrides") or {}).items()
                if isinstance(k, str) and k and isinstance(v, str) and v))
    return {"systems": systems}


def choice_fingerprint_block(choice: ExecConfigChoice) -> dict:
    """指纹的执行配置组块(计划切片 2):投影 + **revision**;不含 configId /
    name / is_default —— 重绑到投影与版本均相同的行指纹不变(只记审计),
    设默认不推进版本、订阅不被迫重新确认。入参是摊平后的选择:修订号与
    投影随行带出(同一次读行),订阅确认摘要 / 确认提交 / 派发前 / 收口
    重算四个面都从 ``integration_context.SubscriptionContext.block`` 取
    这一块,不另读行。

    引用了参与者组合的选择另带 ``combos: [{id, revision}]``(第四步第一片):
    组合改了、配置没动,订阅也要重新确认。没有引用**不带这个键** ——
    存量订阅的指纹逐字节不变。"""
    block: dict = {"revision": int(choice.revision or 0),
                   "projection": choice.projection}
    if choice.combo_versions:
        block["combos"] = [{"id": cid, "revision": rev}
                           for cid, rev in choice.combo_versions]
    return block


class ExecConfigRevisionConflict(Exception):
    """CAS 失配(计划切片 2 验收 8):``expected_revision`` 与当前版本
    不一致 —— 409 ``exec_config_revision_conflict`` 并带当前 revision
    (第二编辑会话据此保留草稿刷新比对)。"""

    def __init__(self, config_id: int, current_revision: int) -> None:
        super().__init__(
            f"exec config revision conflict: {config_id}"
            f" expected != {current_revision}")
        self.config_id = config_id
        self.current_revision = int(current_revision or 0)


async def update_content_with_cas(
    db: AsyncSession, config_id: int, *, expected_revision: int,
    values: dict, before_commit: Callable[[], Awaitable[None]] | None = None,
) -> ExecConfig:
    """ExecConfig 内容写面的**统一服务**(计划切片 2):payload、
    name 等写点全部经此 —— 同一 UPDATE 按 ``expected_revision`` 匹配
    (过期 → :class:`ExecConfigRevisionConflict`),revision 由触发器
    推进、UPDATE 语句不自行写;RETURNING 取回新版本。名冲突
    (IntegrityError)回滚后向上抛,调用方映射 409。

    ``before_commit`` = 与这次内容**同一事务**落库的收尾(第四步第一片:
    PATCH 带引用模式的条目时重写关联表 ``exec_config_combo_refs``):排在
    CAS 匹配、取回这一版之后,提交之前 —— 内容与引用要么都在、要么都不在
    (IntegrityError 与既有的路相同:回滚后向上抛;别的异常随请求结束时的
    会话收口回滚)。None = 没有。"""
    from sqlalchemy import update as _update

    stmt = (_update(ExecConfig)
            .where(ExecConfig.id == config_id,
                   ExecConfig.revision == expected_revision)
            .values(**values)
            .returning(ExecConfig.revision))
    try:
        new_revision = (await db.execute(stmt)).scalar_one_or_none()
        if new_revision is None:
            await db.rollback()
            current = (await db.execute(
                select(ExecConfig.revision).where(
                    ExecConfig.id == config_id))).scalar_one_or_none()
            raise ExecConfigRevisionConflict(config_id, int(current or 0))
        # 取回这一版 —— 在提交**之前**读:同一事务里读到的就是这次 UPDATE 写出的
        # 那一版(行锁握到提交,别的会话按旧版本的 CAS 要等这一笔落定)。提交之后
        # 再读,回包可能已是别的会话紧接着提交的下一版:调用方拿回包的版本当
        # 草稿基线,就越过了自己没见过的那次修改(2026-12-26 第四轮评审 P1-03)。
        # expire_on_commit=False → 显式 populate 才是当前值;身份映射里的旧实例
        # 不带新版本
        row = (await db.execute(
            select(ExecConfig).where(ExecConfig.id == config_id)
            .execution_options(populate_existing=True))).scalar_one()
        if before_commit is not None:
            await before_commit()
        await db.commit()
    except ExecConfigRevisionConflict:
        raise
    except IntegrityError:
        await db.rollback()
        raise
    return row


async def bound_subscription_count(db: AsyncSession, config_id: int) -> int:
    """绑定引用计数(删除闸):被订阅绑定的行删除 → 409,提示先重绑
    或退订(计划切片 2;FK NO ACTION 在库层兜底)。"""
    from ..models.integration_subscription import IntegrationSubscription

    return int((await db.execute(
        select(func.count()).select_from(IntegrationSubscription).where(
            IntegrationSubscription.exec_config_id == config_id))).scalar()
        or 0)


async def pinned_scheme_count(db: AsyncSession, config_id: int) -> int:
    """被多少运行方案固定(Q04 第二道删除闸):被固定的行删除 → 409,
    提示先解除方案的固定;FK ``fk_scheme_exec_config`` NO ACTION 兜底
    ——「固定」不会因为配置被删而静默变成「不固定」。"""
    from ..models.composer_run_scheme import ComposerRunScheme

    return int((await db.execute(
        select(func.count()).select_from(ComposerRunScheme).where(
            ComposerRunScheme.exec_config_id == config_id))).scalar()
        or 0)


async def release_scheme_pins(
    db: AsyncSession, *, principal_id: int | None = None,
    project_ids: list[int] | None = None,
) -> int:
    """配置行即将随**主体 / 容器处置**删除时,解离引用它们的方案固定
    (Q04;用户处置、私有空间处置、项目处置三处同调,先于删配置行 ——
    否则 ``fk_scheme_exec_config`` NO ACTION 拒绝、整笔处置回滚)。
    返回解离的方案数。固定值置 NULL(= 不固定,运行时跟场景所属项目的
    默认行)并 ``revision + 1``:方案的行为变了,拿着旧版本发起的执行
    按 ``scheme_revision_conflict`` 被拒,不会按「还固定着」的理解跑。
    组合绑定在同样位置是置 blocked 待修复;执行配置没有修复状态机,
    处置后跟项目默认是能落地的终态(配置本身已不存在,无从修复)。"""
    from sqlalchemy import or_
    from sqlalchemy import update as sa_update

    from ..models.composer_run_scheme import ComposerRunScheme

    conds = []
    if principal_id is not None:
        conds.append(ExecConfig.principal_id == principal_id)
    if project_ids:
        conds.append(ExecConfig.project_id.in_(project_ids))
    if not conds:
        return 0
    res = await db.execute(
        sa_update(ComposerRunScheme).where(
            ComposerRunScheme.exec_config_id.in_(
                select(ExecConfig.id).where(or_(*conds))))
        .values(exec_config_id=None,
                revision=ComposerRunScheme.revision + 1))
    return int(res.rowcount or 0)


class ExecConfigBindError(ValueError):
    """方案固定执行配置的写面校验不通过(调用方映射 422;``code`` ∈
    ``run_scheme_exec_config_not_found`` / ``run_scheme_exec_config_scope_mismatch``)。"""

    def __init__(self, code: str, config_id: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.config_id = config_id


async def require_exec_config_bindable(
    db: AsyncSession, user_id: int, scenario_project_id: int,
    config_id: int | None,
) -> None:
    """方案固定执行配置的写面校验(Q04;与组合的 ``require_combo_bindable``
    同款节奏):``None`` = 不固定,直接放行。能被固定的只有两类行 ——
    发起人**本人**的个人配置、**场景所属项目**的项目配置;不存在 / 归属
    不符 → :class:`ExecConfigBindError`,不降级。行加锁读(与删除闸互斥:
    校验通过到提交之间配置不会被删掉)。use 面(项目执行权限)留给运行时
    的 ``load_choice`` 按实际执行主体判 —— 存的人能用不代表跑的人能用。"""
    if config_id is None:
        return
    row = (await db.execute(
        select(ExecConfig).where(ExecConfig.id == config_id)
        .with_for_update())).scalar_one_or_none()
    if row is None:
        raise ExecConfigBindError(
            "run_scheme_exec_config_not_found", config_id,
            "要固定的执行配置不存在")
    if row.principal_id is not None:
        # 个人配置只能由本人固定(§11.2:use = 实际执行主体本人)
        if row.principal_id != user_id:
            raise ExecConfigBindError(
                "run_scheme_exec_config_scope_mismatch", config_id,
                "只能固定本人的个人执行配置或场景所属项目的项目配置")
    elif row.project_id != scenario_project_id:
        # 项目配置只能固定到同一项目的场景上
        raise ExecConfigBindError(
            "run_scheme_exec_config_scope_mismatch", config_id,
            "只能固定本人的个人执行配置或场景所属项目的项目配置")


async def bindable_options(
    db: AsyncSession, holder_id: int, project_id: int | None,
) -> list[dict]:
    """确认对话框的可绑定配置清单(0072):本人个人行 + 模板(或私有
    空间)项目行。只暴露 id/name/scope/isDefault/revision —— 内容
    投影按选择在摘要面解析,不在清单展开(配置内容不在摘要预载)。"""
    def _opt(r: ExecConfig, scope: str) -> dict:
        return {"id": r.id, "name": r.name, "scope": scope,
                "isDefault": bool(r.is_default),
                "revision": int(r.revision or 0)}

    out = [_opt(r, "user") for r in (await db.execute(
        select(ExecConfig).where(ExecConfig.principal_id == holder_id)
        .order_by(ExecConfig.is_default.desc(),
                  ExecConfig.name.asc()))).scalars().all()]
    if project_id is not None:
        out.extend(_opt(r, "project") for r in (await db.execute(
            select(ExecConfig).where(ExecConfig.project_id == project_id)
            .order_by(ExecConfig.is_default.desc(),
                      ExecConfig.name.asc()))).scalars().all())
    return out


def carry_overrides_for(
    choice: ExecConfigChoice | None,
) -> dict[str, dict[str, Any]] | None:
    """选定配置的 carry 覆盖 —— 「选定执行配置层」的链位输入(§11.4:
    公共 < 项目 Carry 资源 < 选定执行配置覆盖)。单选语义下选定行即
    全部配置层;执行与预览共用本裁决,口径不得漂移。"""
    if choice is None or not choice.carry_overrides:
        return None
    return choice.carry_overrides


def carry_removals_for(
    choice: ExecConfigChoice | None,
) -> dict[str, tuple[str, ...]] | None:
    """选定配置的 carry 删除(§11.4 remove;与 carry_overrides_for 同
    单选语义 —— 预览与物化同一 merged,被删键不回填)。"""
    if choice is None or not choice.carry_removals:
        return None
    return choice.carry_removals


async def project_default_carry_overrides(
    db: AsyncSession, project_id: int | None,
) -> dict[str, dict[str, Any]] | None:
    """容器默认执行配置的 carry 覆盖(**分析面专用** —— 晋升冲突对照
    等非执行链读者;执行链的单选已含该行,不经过本函数)。确定性取
    默认行(容器管理员/属主维护;无默认行 = 无本层)。"""
    if project_id is None:
        return None
    row = (await db.execute(
        select(ExecConfig).where(
            ExecConfig.project_id == project_id,
            ExecConfig.is_default.is_(True)))).scalar()
    return choice_of_row(row, explicit=False).carry_overrides \
        if row is not None else None
