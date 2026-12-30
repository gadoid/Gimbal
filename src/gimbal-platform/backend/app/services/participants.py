"""参与者(映射来源第一步,2026-12-17;设计稿 Q01 / Q02 / Q05,解析稿 §1.1、
§5.3、§5.4;台账 §3.108)。

场景在 ``definition.config.participants``(平台旁挂键)声明参与者::

    [{"key": "creator", "display": "制单人",
      "services": {"fin.order": "p-creator-fin-order"}}]

稳定短键、显示名、各基础服务上的认证标签。

* 键是人可读的稳定短名(字母开头,字母 / 数字 / 下划线,≤ 32)。不含
  连字符 —— 标签 ``p-<键>-<服务>`` 的第一个连字符之后就是服务,拆得回来。
  显示名只是标签,重命名不改引用。
* 标签按「参与者 × 基础服务」一个:一个标签只能对应一个账户,同一参与者
  在同一系统的两个基础服务上是两个标签。标签由平台在保存时生成并随声明
  存下(显式映射保留,导入与复制时按同一规则校验撞名)。标签与身份条目名
  共用命名空间(不能带点):撞名报错,不由新声明接管旧引用 —— 两个方向
  都拦:场景保存时查已登记的条目名(:func:`check_and_normalize`),登记
  条目时查存量场景声明的标签(:func:`label_clashes`,第二步
  第二片;此前只拦前一个方向;报错只给请求人读得到的场景的明细)。
* 参与者步骤就是普通步骤:``call.service`` = 基础服务名,请求头里是
  ``${auth.<标签>.token}``。引擎与 Plate 看到的与直引没有区别 —— 标签在
  ``config.users`` 里由平台物化,账户来自执行配置的参与者映射
  (``systems[].participants``,解析在 ``execution_context`` 第 ④ 步给
  ``slot_map`` 加第二个来源,下游装载点不动)。
* 声明只在 Plate 边界剥(``plate_client.convert`` 的旁挂剥离):存储面照常
  携带,复制与导入随场景走;对注册表闸它是「已知的名字」,基础服务取标签
  对应的服务(``service_aliases.registry_gate_outcome``)。

本模块是声明的解析、校验、标签生成的唯一一份。
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.service_identity import ServiceIdentity
from .auth_ref_scan import step_auth_refs

if TYPE_CHECKING:
    from ..models.composer_scenario import ComposerScenario

KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}$")
# 与身份条目名共用命名空间:字符集同 auth_ref_scan._AUTH_RE 的标签段
LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
LABEL_PREFIX = "p-"
LABEL_MAX = 64
SERVICE_MAX = 128
DISPLAY_MAX = 64
PARTICIPANTS_MAX = 32
SERVICES_MAX = 32


class DeclarationError(ValueError):
    """声明不合法 —— ``ValueError("code: message")``,路由按码映状态(422)。

    码:``participant_invalid``(形状 / 键 / 显示名 / 服务需求)、
    ``participant_label_conflict``(标签撞名:场景内两个参与者相同,或已是
    登记的身份条目名)、``participant_service_mismatch``(步骤在别的服务上
    引用了某个参与者标签)。"""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class Participant:
    """一个参与者:键、显示名、各基础服务上的标签(保持声明顺序)。"""

    key: str
    display: str
    services: dict[str, str]


def label_for(key: str, service: str) -> str:
    """标签 = ``p-<键>-<服务>``:服务名里非字母 / 数字 / 下划线的字符换成
    连字符(标签不能带点),总长截到 64。"""
    slug = re.sub(r"[^A-Za-z0-9_]", "-", service)
    return f"{LABEL_PREFIX}{key}-{slug}"[:LABEL_MAX]


def _invalid(message: str) -> None:
    raise DeclarationError("participant_invalid", message)


def normalize(declaration: object) -> list[dict]:
    """校验声明并补全缺失的标签,返回规范化后的声明(就地写回前的形状)。

    ``services`` 的值给了就用(字符集校验),空 / 缺 = 平台生成。标签的
    场景内唯一在这里判;与身份条目名的撞名要查库,在
    :func:`check_and_normalize`。"""
    if declaration is None:
        return []
    if not isinstance(declaration, list):
        _invalid("participants 须是数组")
    if len(declaration) > PARTICIPANTS_MAX:
        _invalid(f"参与者最多 {PARTICIPANTS_MAX} 个(现有 {len(declaration)} 个)")
    out: list[dict] = []
    seen_keys: set[str] = set()
    labels: dict[str, str] = {}       # 标签 → 所属「键 / 服务」(报错时点名)
    for i, raw in enumerate(declaration):
        where = f"第 {i + 1} 个参与者"
        if not isinstance(raw, dict):
            _invalid(f"{where}须是对象")
        key = raw.get("key")
        if not isinstance(key, str) or not KEY_RE.match(key):
            _invalid(f"{where}的键须以字母开头,只含字母、数字、下划线,"
                     f"1～32 位(不含连字符)")
        if key in seen_keys:
            _invalid(f"参与者键重复: {key}")
        seen_keys.add(key)
        display = raw.get("display")
        if display is not None and not isinstance(display, str):
            _invalid(f"{where}的显示名须是字符串")
        display = ((display or "").strip() if isinstance(display, str) else "") or key
        if len(display) > DISPLAY_MAX:
            _invalid(f"{where}的显示名最多 {DISPLAY_MAX} 字")
        services = raw.get("services")
        if services is not None and not isinstance(services, dict):
            _invalid(f"{where}的服务需求须是对象(基础服务名 → 标签)")
        services = services or {}
        if len(services) > SERVICES_MAX:
            _invalid(f"{where}最多声明 {SERVICES_MAX} 个基础服务")
        norm: dict[str, str] = {}
        for service, label in services.items():
            if (not isinstance(service, str) or not service.strip()
                    or len(service) > SERVICE_MAX):
                _invalid(f"{where}的服务名须是 1～{SERVICE_MAX} 位的字符串")
            if label is None or label == "":
                label = label_for(key, service)
            if not isinstance(label, str) or not LABEL_RE.match(label):
                _invalid(f"{where}在 {service} 上的标签只能含字母、数字、下划线、"
                         f"连字符,1～64 位(不能带点)")
            if label in labels:
                raise DeclarationError(
                    "participant_label_conflict",
                    f"标签 {label} 被用了两次:{labels[label]} 与 {key} 在 {service} 上"
                    " —— 换个参与者键或服务名")
            labels[label] = f"{key} 在 {service} 上"
            norm[service] = label
        out.append({"key": key, "display": display, "services": norm})
    return out


def declared_of(definition: dict | None) -> list[Participant]:
    """读面的宽容解析:形状不对的条目跳过,不抛(存量与导入数据不该在读面
    炸;写面由 :func:`normalize` 把关)。"""
    cfg = (definition or {}).get("config")
    raw = cfg.get("participants") if isinstance(cfg, dict) else None
    if not isinstance(raw, list):
        return []
    out: list[Participant] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if not isinstance(key, str) or not KEY_RE.match(key):
            continue
        display = item.get("display")
        services: dict[str, str] = {}
        services_raw = item.get("services")
        if isinstance(services_raw, dict):
            for s, lab in services_raw.items():
                if isinstance(s, str) and s and isinstance(lab, str) and LABEL_RE.match(lab):
                    services[s] = lab
        out.append(Participant(
            key=key,
            display=display if isinstance(display, str) and display.strip() else key,
            services=services))
    return out


def resolve_labels(definition: dict | None) -> dict[str, tuple[str, str, str]]:
    """声明(含保存时会补全的标签)→ 标签 → (键, 显示名, 服务)。请求里的声明
    可能还没带标签(平台在保存时生成),这里按同一规则算出来 —— 注册表闸在
    落库之前跑,看到的是请求里的声明。声明不合法时退回读面的宽容解析
    (报错是写面 ``check_and_normalize`` 的事)。"""
    cfg = (definition or {}).get("config")
    raw = cfg.get("participants") if isinstance(cfg, dict) else None
    try:
        items = normalize(raw)
    except DeclarationError:
        items = [
            {"key": p.key, "display": p.display, "services": p.services}
            for p in declared_of(definition)]
    return {label: (p["key"], p["display"], service)
            for p in items for service, label in p["services"].items()}


def label_index(declared: dict[str, tuple[str, str, str]]) -> dict[tuple[str, str], str]:
    """(键, 声明服务) → 标签 —— :func:`resolve_labels` 的反查;同一个键在
    几个服务上就是几条。请求级的临时调整按这一对定位到标签。"""
    return {(key, service): label
            for label, (key, _display, service) in declared.items()}


# ── 解析(执行链:execution_context 第 ④ 步与令牌范围)────────────
# 前半(上面)管「声明合不合法、标签是什么」;这里管「标签落到哪个身份
# 条目」。映射只在执行配置行上(``systems[].participants``,按目录服务
# 一条),本模块不读配置行 —— 调用面把选定的那一行的 ``participants``
# 传进来(显式选定的行或项目默认行都算,Q05)。


def slot_map_for(declared: dict[str, tuple[str, str, str]],
                 cfg_participants: dict[str, dict[str, str]] | None,
                 bases: dict[str, str] | None = None) -> dict[str, str]:
    """声明的「键 × 服务 → 标签」× 执行配置行的参与者绑定(目录服务 →
    {键: 条目名})→ 标签 → 条目名(写进 ``slot_map``,与换用表同一个形状)。

    声明的服务有两种写法:就是目录(基础)服务名 —— 直接对上;或者是
    别名式的服务键(令牌能调用的场景只能用这种:令牌范围的别名须是登记
    条目)—— 按 ``bases`` 折回它的基础服务再对。都没有 = 不映射(缺口)。"""
    cfg = cfg_participants or {}
    bases = bases or {}
    out: dict[str, str] = {}
    for label, (key, _display, service) in declared.items():
        row = cfg.get(service) or cfg.get(bases.get(service, "")) or {}
        target = row.get(key)
        if target:
            out[label] = target
    return out


def gaps_for(declared: dict[str, tuple[str, str, str]], referenced: set[str],
             slot_map: dict[str, str]) -> list[dict]:
    """步骤引用了、却没有映射的声明标签 → ``[{key, display, service,
    label}]``(按标签排序;契约形状,预检 / 派发 / 预览原样带出)。"""
    return [
        {"key": key, "display": display, "service": service, "label": label}
        for label, (key, display, service) in sorted(declared.items())
        if label in referenced and label not in slot_map]


def referenced_labels(declared: dict, auth_aliases: list[str]) -> set[str]:
    """声明的标签里被引用到的那些(``auth_aliases`` = 注入清单,含
    setup / teardown 的 params;声明了但没人引用的标签不构成缺口)。"""
    return {a for a in auth_aliases if a in declared}


def ref_locations(definition: dict | None) -> dict[str, dict]:
    """声明的标签在定义里被引用的位置 —— 标签 → ``{"steps": [序号…],
    "hooks": ["setup" | "teardown"…]}``(序号从 1 起、升序;与保存面报错
    里的「第 N 步」同一个数)。扫描口径同 :func:`_check_steps` 的
    ``step_auth_refs``(模板引用 + ``call.user`` 直引);setup / teardown
    条目没有步骤序号,按所在槽记。没人引用的标签不在里面 —— 生效预览的
    参与者行、候选读面据它说清「哪几步用到这个参与者」。"""
    defn = definition or {}
    out: dict[str, dict] = {}

    def _add(label: str, *, step: int | None = None,
             hook: str | None = None) -> None:
        loc = out.setdefault(label, {"steps": [], "hooks": []})
        # 每一步只扫一次、step_auth_refs 自己去重,步骤序号不会重;同一个槽
        # (setup / teardown)可以有多个条目都引用同一个标签,槽名去重
        if step is not None:
            loc["steps"].append(step)
        if hook is not None and hook not in loc["hooks"]:
            loc["hooks"].append(hook)

    steps = defn.get("steps")
    if isinstance(steps, list):
        for idx, st in enumerate(steps):
            if isinstance(st, dict):
                for label in step_auth_refs(st):
                    _add(label, step=idx + 1)
    cfg = defn.get("config")
    if isinstance(cfg, dict):
        from .auth_ref_scan import scan_auth_aliases

        for slot in ("setup", "teardown"):
            entries = cfg.get(slot)
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if isinstance(entry, dict):
                    for label in scan_auth_aliases([entry]):
                        _add(label, hook=slot)
    return out


def override_message(items: list[dict]) -> str:
    """临时调整指定的条目现在不可用的提示(:func:`stale_targets` 的结果
    → 文案;与 :func:`stale_message` 同形,话说在「这一次的调整」上)。"""
    def _one(i: dict) -> str:
        gone = i["now"] is None
        return (f"参与者 {i['key']}({i['display']})在服务 {i['service']} 上"
                f"临时指定的身份条目 {i['target']} "
                + ("不存在" if gone else f"现在属于服务 {i['now']}"))

    return ("本次的临时调整不可用,请换一个身份条目: "
            + "、".join(_one(i) for i in items))


async def registered_clashes(db: AsyncSession, labels: set[str]) -> list[str]:
    """``labels`` 里已经是登记的身份条目名的 —— 「后登记撞名」:场景先
    声明了标签,之后有人登记了同名的条目。保存面只查得到反方向的撞名。"""
    names = sorted(labels)
    if not names:
        return []
    rows = (await db.execute(select(ServiceIdentity.alias_name).where(
        ServiceIdentity.alias_name.in_(names)))).scalars().all()
    return sorted(set(rows))


class ParticipantLabelTaken(ValueError):
    """要登记的身份条目名已是存量场景声明的参与者标签(「后登记撞名」的
    登记侧):条目登记 / 实例建身份 / 导入建条目 / 身份草稿在落库前拒 ——
    场景先声明了标签(保存面只查得到已登记的名字),之后登记同名条目,运行
    时就无从判断步骤引用的是哪一个。消息不带码前缀,码由调用面给
    (``participant_label_conflict`` / ``auth_draft_alias_is_participant_label``)。"""


@dataclass(frozen=True)
class LabelClashes:
    """登记名与存量场景声明的参与者标签撞名的清单(请求面的那份)。

    ``visible``:请求人读得到的那部分场景 —— 标签 → 说明清单(每条
    「<场景 id>(<参与者键> × <服务>)」,两侧都排序);``hidden``:请求人
    **读不到**的那部分 —— 标签 → 场景数(去重计;存量场景的标签在场景内
    唯一,通常就是行数),不带任何场景信息(第十七份评审 P1-02:撞名检查是
    全局的,但别人私有场景的 id / 参与者键 / 服务名不能随报错泄露给无权读取
    的人;这个数只在有明细时才随文案给出,见 :func:`taken_message`)。"""

    visible: dict[str, list[str]]
    hidden: dict[str, int]
    #: 读不到的场景**总数**(跨标签按场景 id 去重)。``hidden`` 是按标签各记一份:
    #: 一次查多个名字(身份草稿一次保存好几个)时,同一个场景声明了其中两个,在
    #: ``hidden`` 里出现两次 —— 文案里的「另有 N 个场景」不能用 hidden 相加
    #: (第十八轮评审 P3-01:此前同一个私有场景被算成两个)
    hidden_scenarios: int = 0

    def __bool__(self) -> bool:
        return bool(self.visible or self.hidden)

    def labels(self) -> list[str]:
        return sorted(set(self.visible) | set(self.hidden))


async def _clash_rows(
    db: AsyncSession, names: Iterable[str],
) -> list[tuple[str, ComposerScenario, str, str]]:
    """``names`` 里已是存量场景声明的参与者标签的 → (标签, 场景行, 参与者
    键, 服务)。**不看请求人** —— 裁剪在调用方。

    只看库里的场景行(未保存的编辑态不参与);声明不合法的条目按读面的
    宽容解析跳过(:func:`declared_of`),保存面由写面把关。粗筛走载荷文本
    (两个方言都行),精判在 Python 里按声明结构 —— 登记是低频操作,一次
    全表扫可接受;场景上万之后再考虑索引。"""
    wanted = {n for n in names if n}
    if not wanted:
        return []
    from sqlalchemy import Text

    from ..models.composer_scenario import ComposerScenario

    def _lit(name: str) -> str:
        # LIKE 的通配符按字面比(条目名的下划线很常见)
        escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f'%"{escaped}"%'

    text = cast(ComposerScenario.payload, Text)
    stmt = select(ComposerScenario).where(
        or_(*[text.like(_lit(name), escape="\\") for name in sorted(wanted)]))
    out: list[tuple[str, ComposerScenario, str, str]] = []
    for row in (await db.execute(stmt)).scalars():
        # 行里存的是容器 {definition, orchestration};声明在 definition.config
        payload = row.payload
        defn = payload.get("definition") if isinstance(payload, dict) else None
        for p in declared_of(defn):
            for service, label in p.services.items():
                if label in wanted:
                    out.append((label, row, p.key, service))
    return out


async def declared_label_clashes(
    db: AsyncSession, names: Iterable[str],
) -> dict[str, list[str]]:
    """``names`` 里已是存量场景声明的参与者标签的 → 标签 → 说明清单
    (每条「<场景 id>(<参与者键> × <服务>)」,两侧都排序)—— **完整明细,
    不看请求人**:审计脚本 / 管理核对用。请求面要用 :func:`label_clashes`
    (按请求人的读取权限裁剪)。"""
    out: dict[str, list[str]] = {}
    for label, row, key, service in await _clash_rows(db, names):
        out.setdefault(label, []).append(f"{row.scenario_id}({key} × {service})")
    return {label: sorted(owners) for label, owners in sorted(out.items())}


async def label_clashes(
    db: AsyncSession, names: Iterable[str], *, viewer: Any = None,
) -> LabelClashes:
    """同 :func:`declared_label_clashes` 的撞名判定,清单按请求人裁剪:
    请求人读得到的场景才给明细,读不到的只计场景数。

    ``viewer`` = 发起登记的请求人。**不传 = 全部按读不到处理**(fail-closed:
    漏传只会少说话,不会泄露);读取判定与场景读面同一个函数
    (``routers._ownership.can_read_scenario_row``,表 B scenario.read)。"""
    from ..routers._ownership import can_read_scenario_row

    visible: dict[str, list[str]] = {}
    unreadable: dict[str, set[str]] = {}     # 标签 → 读不到的场景 id(按场景计)
    for label, row, key, service in await _clash_rows(db, names):
        if viewer is not None and await can_read_scenario_row(db, viewer, row):
            visible.setdefault(label, []).append(
                f"{row.scenario_id}({key} × {service})")
        else:
            unreadable.setdefault(label, set()).add(row.scenario_id)
    return LabelClashes(
        {label: sorted(owners) for label, owners in sorted(visible.items())},
        {label: len(ids) for label, ids in sorted(unreadable.items())},
        len({sid for ids in unreadable.values() for sid in ids}))


def taken_message(clashes: LabelClashes) -> str:
    """登记侧撞名的提示(:func:`label_clashes` 的结果 → 文案)。读不到的那部分
    不带场景 id / 参与者键 / 服务名;**一条明细都没有时连有几个都不说** ——
    「名字被占」是登记人必须知道的,别人的场景有多少不是。有明细时才另计
    读不到的场景数(登记人看得出换个名字之外还有没有别的路);个数取
    ``hidden_scenarios``(跨标签按场景去重),不是 ``hidden`` 相加。"""
    head = ("名字已是场景声明的参与者标签,不能登记为身份条目 —— 运行时无从"
            "判断步骤引用的是哪一个;")
    if not clashes.visible:
        return head + "请换个条目名。"
    who = "、".join(
        f"{label}(场景 {'、'.join(owners)})" for label, owners in clashes.visible.items())
    tail = "请换个条目名(或改场景里的参与者键): " + who
    if clashes.hidden_scenarios:
        tail += f"(另有 {clashes.hidden_scenarios} 个你无权查看的场景也声明了这些标签)"
    return head + tail


async def base_services_of(db: AsyncSession, names: set[str]) -> dict[str, str]:
    """``names`` 里是登记条目的那些 → 它们的基础服务。"""
    if not names:
        return {}
    rows = (await db.execute(select(
        ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
        ServiceIdentity.alias_name.in_(sorted(names))))).all()
    return {alias: base for alias, base in rows if base}


async def stale_targets(
    db: AsyncSession, declared: dict[str, tuple[str, str, str]],
    mapping: dict[str, str], bases: dict[str, str], *,
    only: set[str],
) -> list[dict]:
    """映射到的条目里现在不能用的(第七份评审 P1-02):已不存在,或基础服务
    已不是声明服务的基础服务。执行配置保存时校验过一次「条目已登记、
    同基础服务」,之后条目可以被重指(external 条目)或删掉同名重建,而
    绑定是配置里的 JSON,条目的引用计数管不到 —— 不在解析时再核一次,
    步骤就会拿着属于别的服务的身份去跑。只看 ``only`` 里的标签(被步骤
    引用的;没人引用的映射失效了也不阻断,与缺口、撞名同一口径)。
    → ``[{key, display, service, label, target, now}]``(``now`` = 条目现在
    的基础服务,不存在 = None),按标签排序。``bases`` = 登记条目 → 基础
    服务(声明服务是别名式写法时按它折回)。"""
    if not mapping:
        return []
    target_bases = await base_services_of(db, set(mapping.values()))
    out: list[dict] = []
    for label, (key, display, service) in sorted(declared.items()):
        target = mapping.get(label)
        if not target or label not in only:
            continue
        now = target_bases.get(target)
        if now != bases.get(service, service):
            out.append({"key": key, "display": display, "service": service,
                        "label": label, "target": target, "now": now})
    return out


def stale_message(items: list[dict]) -> str:
    def _one(i: dict) -> str:
        gone = i["now"] is None
        return (f"参与者 {i['key']}({i['display']})在服务 {i['service']} 上"
                f"绑定的身份条目 {i['target']} "
                + ("已不存在" if gone else f"现在属于服务 {i['now']}"))

    return ("执行配置里的参与者绑定已失效,请到执行配置里重新绑定: "
            + "、".join(_one(i) for i in items))


def _gap_who(g: dict) -> str:
    return f"参与者 {g['key']}({g['display']})在服务 {g['service']} 上"


def unmapped_message(gaps: list[dict]) -> str:
    """「参与者未匹配」的人读提示。没有带 ``reason`` 的缺口(映射来源第一步
    起的形状)与此前一字不差;带 ``reason = override_orphaned`` 的(第四步第一
    片:执行配置条目引用的参与者组合里已经没有这个参与者,配置里对它的覆盖
    还在)另起一句 —— 这一格不是没绑,「到执行配置里指定条目」对它不成立
    (引用条目在执行配置页只读),处置是删掉这条差异或让组合加回参与者。
    派发 409、取数、编排三面同出这一句;预检行与生效预览的行上另带 reason。"""
    orphan = [g for g in gaps if g.get("reason")]
    plain = [g for g in gaps if not g.get("reason")]
    parts = []
    # 没有带 reason 的缺口(含空表):整句与此前一字不差
    if not orphan:
        return ("以下参与者在所选取的执行配置里还没有匹配身份条目,请到执行配置"
                "里为「参与者 × 服务」指定条目: "
                + "、".join(_gap_who(g) for g in gaps))
    if plain:
        parts.append(
            "以下参与者在所选取的执行配置里还没有匹配身份条目,请到执行配置"
            "里为「参与者 × 服务」指定条目: "
            + "、".join(_gap_who(g) for g in plain))
    if orphan:
        parts.append(
            "以下参与者已不在执行配置条目所引用的参与者组合里,而配置里对"
            "它们的覆盖还在 —— 覆盖不顶上,这一格按未匹配处理;请到执行配置里"
            "删掉对它的覆盖,或让组合加回这个参与者: "
            + "、".join(_gap_who(g) + "(覆盖已失效)" for g in orphan))
    return ";".join(parts)


def clash_message(labels: list[str]) -> str:
    return ("以下名字既是场景声明的参与者标签、又是登记的身份条目,无从判断"
            "步骤引用的是哪一个;请改名其一(场景里的参与者键 / 服务名,或"
            "身份条目名): " + "、".join(labels))


async def candidates(
    db: AsyncSession, *, definition: dict | None, key: str, service: str,
    user_id: int, cred_project_id: int | None = None,
    circled: frozenset[str] | set[str] | None = None,
    exec_config_id: int | None = None, exec_source: str | None = None,
) -> dict:
    """一个「参与者 × 服务」这一次能选哪些身份条目(候选读面,第三步第三片;
    ``GET /runs/participant-candidates`` 的实现,回包即 wire 形状)。

    候选 = 基础服务与声明服务相同的基础服务上的全部登记条目 —— 临时调整
    只能指到同基础服务的条目(执行配置保存面、解析时核的是同一条规则)。
    每个条目按**这次执行的凭证池**(执行人个人池,或 ``cred_project_id``
    的项目池)取用一次,口径与派发硬门同一个 ``_resolve_identities``:
    取得到的带账户(账号明文 —— 执行人自己的池,与检索面同一个口径;不带
    口令与账号扩展字段),取不到的标 ``account_missing`` / ``account_ambiguous``。
    ``loginUrl`` = 这个账户「系统 × 标签」的实例登录口(没有实例行或没配
    = null:以登录态面引用这个条目的步骤派发时会 409 login_missing)。

    ``poolAccounts`` = 这个系统(基础服务所属的系统)下、所选池里的全部账户
    —— 候选为空而它不为空,就是「账户登记好了、还没有身份条目指向它」,
    界面据此把人指去服务注册登记条目,而不是去登记凭证。

    声明的「参与者 × 服务」不存在抛 ``KeyError``(调用面 404)。

    ``circled``(改造计划 S09,2026-12-30)= 这次生效的执行配置行的圈定集
    (决策 1「圈定即承诺」;空 = 未圈定)。非空时圈外的条目标 ``not_circled``
    —— 临时调整只能指到圈内的条目,与预检 / 派发的 ``identity_not_circled``
    同一道门(此前读面不知道生效的是哪一套,圈外的条目显示成可用,选上了要到
    预检才被拦);圈外优先于取用原因(圈定是更硬的一道,补账户也救不回来),
    账户照给(拦它的是圈定,不是池)。回包带 ``circled`` 与 ``execConfigId`` /
    ``execConfigSource``,界面据此写「按哪一套配置的圈定」。不带配置选择 =
    ``circled`` 为空、两个键为 None,候选与此前逐字节相同。
    """
    from sqlalchemy import select as _select

    from ..models.auth_account import AuthAccount
    from ..models.service import Service
    from ..models.system_env_instance import SystemEnvInstance
    from . import run_prepare

    declared = resolve_labels(definition)
    label = label_index(declared).get((key, service))
    if label is None:
        raise KeyError((key, service))
    display = declared[label][1]
    base = (await base_services_of(db, {service})).get(service, service)
    svc = (await db.execute(_select(Service.system).where(
        Service.name == base))).first()
    system = svc.system if svc is not None else None
    idents = (await db.execute(
        _select(ServiceIdentity).where(ServiceIdentity.base_service == base)
        .order_by(ServiceIdentity.alias_name))).scalars().all()
    names = [i.alias_name for i in idents]
    picked, _missing, ambiguous = (
        await run_prepare._resolve_identities(
            db, user_id, names, cred_project_id=cred_project_id)
        if names else ({}, [], []))
    amb = set(ambiguous)
    acc_ids = sorted({p.account_id for p in picked.values()})
    accs = ({a.id: a for a in (await db.execute(_select(
        AuthAccount.id, AuthAccount.username, AuthAccount.env_id,
        AuthAccount.is_default).where(AuthAccount.id.in_(acc_ids)))).all()}
        if acc_ids else {})
    envs = sorted({accs[p.account_id].env_id for p in picked.values()
                   if p.account_id in accs})
    urls: dict[int, str] = {}
    if system is not None and envs:
        urls = {env: url for env, url in (await db.execute(_select(
            SystemEnvInstance.env_id, SystemEnvInstance.login_url).where(
            SystemEnvInstance.system == system,
            SystemEnvInstance.env_id.in_(envs)))).all() if url}
    rows: list[dict] = []
    for i in idents:
        p = picked.get(i.alias_name)
        acc = accs.get(p.account_id) if p is not None else None
        row: dict = {
            "aliasName": i.alias_name, "display": i.display or None,
            "envId": i.env_id, "baseService": i.base_service,
            "refMode": i.ref_mode, "account": None, "problem": None,
            "loginUrl": None}
        if acc is None:
            row["problem"] = ("account_ambiguous" if i.alias_name in amb
                              else "account_missing")
        else:
            row["account"] = {
                "id": acc.id, "username": acc.username, "envId": acc.env_id,
                "isDefault": bool(acc.is_default)}
            row["loginUrl"] = urls.get(acc.env_id)
        if circled and i.alias_name not in circled:
            # 圈外:取用照算(账户照给,拦它的是圈定不是池),原因换成圈定
            row["problem"] = "not_circled"
        rows.append(row)
    pool: list[dict] = []
    if system is not None:
        pool = [
            {"id": a.id, "username": a.username, "envId": a.env_id,
             "isDefault": bool(a.is_default)}
            for a in (await db.execute(_select(
                AuthAccount.id, AuthAccount.username, AuthAccount.env_id,
                AuthAccount.is_default).where(
                AuthAccount.system == system,
                run_prepare._pool_clause(user_id, cred_project_id))
                .order_by(AuthAccount.username, AuthAccount.id))).all()]
    return {
        "key": key, "display": display, "service": service, "label": label,
        "baseService": base, "system": system,
        "credentialSource": "project" if cred_project_id is not None else "personal",
        "candidates": rows, "poolAccounts": pool,
        "circled": sorted(circled or ()),
        "execConfigId": exec_config_id, "execConfigSource": exec_source}


def _check_steps(definition: dict, owners: dict[str, tuple[str, str, str]]) -> None:
    """步骤引用了某个声明的标签,这一步就必须跑在该标签对应的基础服务上
    (参与者解析出的身份条目与条目的 service 同基础服务,是写闸保证的;
    步骤换了服务,标签指的就是别家凭证)。没有 ``call.service`` 的步骤
    (setup / teardown 条目)无服务锚点,不比对。"""
    steps = definition.get("steps")
    if not isinstance(steps, list):
        return
    for idx, st in enumerate(steps):
        if not isinstance(st, dict):
            continue
        call = st.get("call")
        svc = call.get("service") if isinstance(call, dict) else None
        if not isinstance(svc, str) or not svc:
            continue
        for name in step_auth_refs(st):
            hit = owners.get(name)
            if hit is not None and hit[2] != svc:
                raise DeclarationError(
                    "participant_service_mismatch",
                    f"第 {idx + 1} 步引用了参与者 {hit[0]} 在服务 {hit[2]} 上的"
                    f"标签 {name},但这一步跑在服务 {svc} 上")


def rename_declared_service(definition: dict, old: str, new: str) -> None:
    """导入换名(``decision=create`` 带 ``createName``):步骤的 ``call.service``
    与 ``config.services`` 的键同步改写,参与者声明的服务键也跟着改 ——
    不改的话随后的 :func:`check_and_normalize` 看到的是「步骤在新别名上、
    声明还在原服务键上」,以 ``participant_service_mismatch`` 拒收。标签
    不变:带了的照留(模板引用的是标签);没带的按**原**服务键补上 ——
    作者在模板里引用的就是按原服务键算出来的那个,换名不改变标签。

    形状不对的条目不碰,留给 :func:`check_and_normalize` 报;新键已被同一
    参与者声明时也不改(换名把两个服务并成一个键),同样由它报不匹配,
    不静默覆盖。"""
    cfg = definition.get("config")
    raw = cfg.get("participants") if isinstance(cfg, dict) else None
    if not isinstance(raw, list):
        return
    for item in raw:
        services = item.get("services") if isinstance(item, dict) else None
        if not isinstance(services, dict) or old not in services or new in services:
            continue
        key = item.get("key")
        if (services[old] is None or services[old] == "") and isinstance(key, str):
            services[old] = label_for(key, old)
        item["services"] = {(new if s == old else s): lab for s, lab in services.items()}


async def check_and_normalize(db: AsyncSession, definition: dict) -> list[dict] | None:
    """保存面(创建 / 更新 / 导入,都经 ``scenario_store``):校验并补全标签、
    与登记的身份条目撞名、步骤与标签的服务是否对得上。返回规范化后的
    声明,调用方写回 ``definition.config.participants``;没有这个键 = None
    (调用方不写)。"""
    cfg = (definition or {}).get("config")
    if not isinstance(cfg, dict) or "participants" not in cfg:
        return None
    out = normalize(cfg["participants"])
    owners = resolve_labels(definition)
    if owners:
        taken = (await db.execute(select(ServiceIdentity.alias_name).where(
            ServiceIdentity.alias_name.in_(list(owners))))).scalars().all()
        if taken:
            who = "、".join(f"{t}(参与者 {owners[t][0]} 在 {owners[t][2]} 上)"
                            for t in sorted(taken))
            raise DeclarationError(
                "participant_label_conflict",
                f"标签已是登记的身份条目名,不能由参与者声明接管: {who}"
                " —— 换个参与者键或服务名")
    _check_steps(definition, owners)
    return out
