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
  共用命名空间(不能带点):撞名报错,不由新声明接管旧引用。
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
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.service_identity import ServiceIdentity
from .auth_ref_scan import step_auth_refs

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
