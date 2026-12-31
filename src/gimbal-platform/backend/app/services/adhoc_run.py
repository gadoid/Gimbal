"""services/adhoc_run.py — 临时调用(设计 2026-11-02)的派发前校验链。

请求 ``steps`` 是配方,与入站调用同一原则收紧(§三):只能带锚点、服务别名、
值与取回声明;method / path / headers / 地址 / 凭证 / 版本全部由平台按
plate 定义、别名表、环境版本线补。校验全部在派发前完成(§四 2–6),
不通过即 4xx、不建执行行;顺序:结构 → 锚点存在 → 服务别名 → 执行配置
换用 → 环境(校验链里只解析一次,地址落点与版本线共用;Runner 拆分 S3)
→ 地址落点 → 版本 → 取用 → 组装 → 干跑 convert。身份闸(§四.1,
403)在路由层。派发段按最终身份再解析一次环境,是装载前的第二道,留在
派发时刻(不在这里)。

干跑 convert 的结果不缓存进执行:执行期按正常链路再 convert 一次,
「派发前校验」与「执行」走同一代码路径,不分叉。

发起身份(第五步 5-1,Q07):个人令牌照旧;**项目令牌**经显式授予
(``access_tokens.allow_adhoc``)也可发起 —— ``prepare_adhoc`` 带
``project_id``,身份条目与账户只在项目池取用、执行配置只认该项目的行。
"""
from __future__ import annotations

from dataclasses import replace as dataclasses_replace
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.service import Service
from ..models.service_identity import ServiceIdentity
from . import plate_client
from .run_materialize import service_url_resolved
from .run_prepare import build_adhoc_payload, pick_bindings_full
from .run_semantics import PIN, ref_category

if TYPE_CHECKING:
    from . import env_chain

MAX_STEPS = 10
# 步骤白名单(§三 + 评审补项 pathParams):其余字段(含 call.* / config /
# headers 等)一律拒。pathParams 只是 plate 路径模板 {key} 占位的**值**
# (模板本身仍来自 plate 定义,执行器缺键报 PATH_PARAM_MISSING)—— 不补
# 它,带路径参数的接口临时调用永远调不了。
STEP_FIELDS = frozenset({"endpoint", "service", "body", "strategy", "pathParams"})
# 策略白名单(P3-D3)= 执行器 M2 StrategyUnion 全集(kind 判别);
# 结构按执行器 schema(extra='forbid')由干跑 convert 校验。
STRATEGY_KINDS = frozenset({"extract", "assertion", "assign"})
# RunRequest 上属「场景执行配方」的字段,临时调用一律拒收(§三):只留
# steps / release / clientRef / callbackPath。
RECIPE_FIELDS = (
    ("scheme_id", "schemeId"), ("scheme_name", "schemeName"),
    ("data_set_ids", "dataSetIds"), ("data_set_selection", "dataSetSelection"),
    ("service_bindings", "serviceBindings"),
    ("injection_entry_ids", "injectionEntryIds"), ("graph", "graph"),
    ("report_definition_id", "reportDefinitionId"), ("batch_id", "batchId"),
    ("run_options", "runOptions"),
)


class AdhocRejected(Exception):
    """派发前校验不通过 —— 路由映射为 HTTP ``status`` +
    ``{code, message, ...extra}``(错误码表见设计 §十一)。"""

    def __init__(self, code: str, message: str, *, status: int = 422,
                 extra: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra or {}


def recipe_fields_present(req: Any) -> list[str]:
    """RunRequest 上被临时调用拒收的配方字段(非空即算携带,口径同
    M1 ``_reject_inbound_recipe``)。"""
    out: list[str] = []
    for attr, wire in RECIPE_FIELDS:
        val = getattr(req, attr, None)
        if val is None:
            continue
        if isinstance(val, (list, dict, str)) and not val:
            continue
        out.append(wire)
    return out


def _system_of(endpoint: str) -> str:
    return endpoint.split(".", 1)[0]


def check_structure(steps: Any, release: Any) -> None:
    """§四.2:步数 1..10、字段白名单、策略白名单、release 形状。

    白名单外字段 / 不允许的策略 / 步数越界 → 422 ``adhoc_field_not_allowed``
    (``fields`` 列全部违规路径);必填缺失或形状错(endpoint / service 非
    非空字符串、body 非 dict|list|str、strategy 非列表)→ 422
    ``adhoc_step_invalid``。
    """
    if not isinstance(steps, list) or not (1 <= len(steps) <= MAX_STEPS):
        raise AdhocRejected(
            "adhoc_field_not_allowed",
            f"steps 须为 1..{MAX_STEPS} 步的数组", extra={"fields": ["steps"]})
    not_allowed: list[str] = []
    invalid: list[str] = []
    systems: set[str] = set()
    for i, st in enumerate(steps):
        p = f"steps[{i}]"
        if not isinstance(st, dict):
            invalid.append(p)
            continue
        for k in st:
            if k in STEP_FIELDS:
                continue
            # call.method / call.path / call.headers … 逐键列出,错误可读
            if k == "call" and isinstance(st[k], dict) and st[k]:
                not_allowed.extend(f"{p}.call.{ck}" for ck in st[k])
            else:
                not_allowed.append(f"{p}.{k}")
        ep = st.get("endpoint")
        if not isinstance(ep, str) or not ep.strip() or "." not in ep:
            invalid.append(f"{p}.endpoint")
        else:
            systems.add(_system_of(ep.strip()))
        svc = st.get("service")
        if not isinstance(svc, str) or not svc.strip():
            invalid.append(f"{p}.service")
        if "body" in st and not isinstance(st["body"], (dict, list, str)):
            invalid.append(f"{p}.body")
        pp = st.get("pathParams")
        if pp is not None and not (
                isinstance(pp, dict)
                and all(isinstance(k, str) and k
                        and isinstance(v, (str, int, float)) and not isinstance(v, bool)
                        for k, v in pp.items())):
            invalid.append(f"{p}.pathParams")
        strat = st.get("strategy")
        if strat is not None:
            if not isinstance(strat, list):
                invalid.append(f"{p}.strategy")
            else:
                for j, entry in enumerate(strat):
                    kind = entry.get("kind") if isinstance(entry, dict) else None
                    if kind not in STRATEGY_KINDS:
                        not_allowed.append(f"{p}.strategy[{j}].kind")
    if release is not None:
        if not isinstance(release, dict):
            not_allowed.append("release")
        else:
            for sys_, ref in release.items():
                if sys_ not in systems or ref_category(str(ref)) != PIN:
                    not_allowed.append(f"release.{sys_}")
    if not_allowed:
        raise AdhocRejected(
            "adhoc_field_not_allowed",
            "临时调用只接受 steps[*].{endpoint, service, body, pathParams, "
            "strategy}、策略 kind ∈ extract|assertion|assign、release 只能钉"
            "步骤锚到的系统且形如 <线>#<修订>: " + "、".join(not_allowed),
            extra={"fields": not_allowed})
    if invalid:
        raise AdhocRejected(
            "adhoc_step_invalid",
            "步骤缺必填或形状不对(endpoint 为 <系统>.<接口>、service 为"
            "别名名、body 为对象/数组/字符串、pathParams 为 {占位: 标量}、"
            "strategy 为数组): " + "、".join(invalid),
            extra={"fields": invalid})


async def load_alias_rows(
    db: AsyncSession, names: list[str],
) -> dict[tuple[ServiceIdentity, str]]:
    """条目行 + 主档 kind 元组(重构:kind 自服务主档)。"""
    if not names:
        return {}
    rows = (await db.execute(
        select(ServiceIdentity, Service.kind).join(
            Service, Service.name == ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_(names)))).all()
    return {r.alias_name: (r, kind or "plate") for r, kind in rows}


def check_services(
    steps: list[dict], rows: dict, endpoint_services: dict[str, str],
) -> None:
    """§四.3:别名存在、``kind=plate``、``base_service`` = 锚点在 plate 中
    **声明的服务**(别名不能拿来调别的服务的接口)→ 否则 422
    ``adhoc_service_mismatch``。

    比较对象是端点的 ``service`` 字段,不是锚点首段的系统名 —— 两者是
    不同命名空间(``fin.account.query_balance`` 属系统 ``fin``,其端点
    声明的 service 是 ``fin-service``;别名 ``base_service`` 取自 plate
    服务目录,即后者)。``endpoint_services`` 由
    :func:`lookup_endpoint_services` 预取。
    """
    offenders: list[dict] = []
    bad_alias: set[str] = set()            # unknown / not_plate 每个别名只报一次
    seen: set[tuple[str, str]] = set()
    for st in steps:
        svc, ep = str(st["service"]).strip(), str(st["endpoint"]).strip()
        if (svc, ep) in seen or svc in bad_alias:
            continue
        seen.add((svc, ep))
        hit = rows.get(svc)
        if hit is None:
            bad_alias.add(svc)
            offenders.append({"service": svc, "reason": "unknown"})
        elif hit[1] != "plate":
            bad_alias.add(svc)
            offenders.append({"service": svc, "reason": "not_plate"})
        elif hit[0].base_service != endpoint_services.get(ep):
            offenders.append({"service": svc, "reason": "service_mismatch",
                              "endpoint": ep,
                              "endpointService": endpoint_services.get(ep),
                              "baseService": hit[0].base_service})
    if offenders:
        raise AdhocRejected(
            "adhoc_service_mismatch",
            "service 必须是已登记的 plate 别名,且其 base_service 与锚点在"
            "plate 中声明的服务一致: " + "、".join(
                f"{o['service']}({o['reason']})" for o in offenders),
            extra={"services": offenders})


async def lookup_endpoint_services(steps: list[dict]) -> dict[str, str]:
    """按锚点取 plate 当前定义的 ``service``(``/api/endpoint/{id}/full``,
    共用进程级 TTL 缓存)。锚点在 plate 中不存在(404)→ 422
    ``adhoc_invalid``(``errors`` 形状同干跑 convert 的逐字段错误,比等到
    干跑更早、更明确);其余取不到(连不上 / 非 404 / 信封坏)→
    ``PlateUnavailableError``(路由 503)。
    """
    out: dict[str, str] = {}
    errors: list[dict] = []
    for ep in dict.fromkeys(str(st["endpoint"]).strip() for st in steps):
        res = await plate_client.get_endpoint_full(ep)
        if res.item is None:
            if res.status == 404:
                errors.extend(
                    {"path": f"steps[{i}].endpoint",
                     "message": f"plate 中不存在锚点 {ep}"}
                    for i, st in enumerate(steps)
                    if str(st["endpoint"]).strip() == ep)
                continue
            raise plate_client.PlateUnavailableError(
                f"plate_unavailable: 取端点 {ep} 定义失败"
                f"(status {res.status}): {res.reason}")
        out[ep] = str(res.item.get("service") or "")
    if errors:
        raise AdhocRejected(
            "adhoc_invalid", "锚点在 plate 中不存在", extra={"errors": errors})
    return out


async def resolve_tag_env(db, identity_names: list[str]) -> env_chain.EnvChoice:
    """校验链的环境只在这里解析一次(§8.2:身份标签 > 平台默认 —— adhoc
    无项目归属;``identity_names`` = 换用后的有效身份条目名集)。混拼 →
    409 ``env_mixed``(M3 §8.5:此前裸冒 500 —— 路由 except 清单只认
    AdhocRejected / PlateUnavailableError)。

    地址落点与版本线共用这一份(Runner 拆分 S3,台账 §3.122):此前
    ``check_addresses`` 与 ``resolve_versions`` 各解析一次 —— 两次之间
    环境变了,地址按旧环境核过、版本线按新环境取。派发段那一次不在这
    里:它按最终身份再解析,是装载前的第二道,留在派发时刻。"""
    from . import env_chain

    try:
        return await env_chain.resolve_execution_tag(
            db, identity_names=identity_names)
    except env_chain.EnvMixed as e:
        raise AdhocRejected("env_mixed", str(e), status=409,
                            extra={"identities": e.entries}) from None


def unresolved_address_error(missing: list[str]) -> AdhocRejected:
    """422 ``adhoc_service_unresolved``:被引用的服务没有落到地址。校验链的
    :func:`check_addresses` 与派发段冻结前的 :func:`check_frozen_addresses`
    共用同一句文案与明细。"""
    return AdhocRejected(
        "adhoc_service_unresolved",
        "以下服务未配置地址(所选标签的部署表均缺),"
        "执行器无从落地址: " + "、".join(missing),
        extra={"services": missing})


async def check_addresses(
    db, services: list[str], env: env_chain.EnvChoice,
) -> None:
    """§四.4 + §8.2:地址落点走执行同一条 ③ 层链(``base_urls_for``)。
    环境由调用方给(:func:`resolve_tag_env`,校验链里只解析一次;标签 =
    身份标签 > 平台默认 —— adhoc 无项目归属),这里不解析。缺 422
    ``adhoc_service_unresolved``。"""
    from . import service_aliases as _sa
    from .run_materialize import service_url_resolved

    alias_base_urls = await _sa.base_urls_for(db, list(services), env=env)
    missing = [s for s in services if not service_url_resolved(
        s, alias_base_urls=alias_base_urls)]
    if missing:
        raise unresolved_address_error(missing)


def check_frozen_addresses(services: list[str], resolved: dict) -> None:
    """派发段冻结前核地址完整性(第二十八轮评审 P2-01):校验链核过之后到
    派发这一刻,部署地址可能被撤 —— 查表成功但缺地址,不能按空表冻结入队
    (执行器拿到缺地址的任务)。``resolved`` = 这次查表落到的服务键
    (``execution_context.resolve_service_addresses`` 的返回,只有落到地址
    的键);被引用的服务里不在其中的即缺失,与校验链同码 422、不建执行行。
    不另查库。"""
    missing = [s for s in services if s not in resolved]
    if missing:
        raise unresolved_address_error(missing)


async def _exec_slot_map(db: AsyncSession, req: Any, user_id: int,
                         services: list[str], *,
                         project_id: int | None = None) -> dict[str, str]:
    """执行配置绑定的取用换条目映射({声明条目: 换用条目})。

    个人令牌(临时调用无项目):显式只能选发起主体本人的个人行(派发段
    ``_resolve_dispatch_exec_cfg`` 同口径);**项目令牌**(``project_id``
    = 令牌所属项目,第五步 5-1 Q07):显式只认该项目的项目行 —— 负责人
    自己的个人行同样 404(执行配置钉本项目,不回落个人行)。解析失败 404
    ``exec_config_not_found``,码与状态同派发面。步骤的 ``call.service``
    即条目名(``build_adhoc_payload`` 同形),换用表按它查。

    **未显式选**(剥离兼容层批 1,2026-12-31 拍板「旧入口统一按新规则」):
    项目令牌取**本项目的默认行**并应用其换用(个人令牌无项目可跟,空表)。
    此前未显式一律空表(旧规则不换用)—— 那是兼容层的分叉,已退役。

    换用目标的归属在这里复核(``slot_lookup_overrides`` 出表前的同一道
    闸,2026-12-17 第八份评审):声明条目与换用目标都须存在、同基础服务,
    不过 409 ``slot_alias_unknown`` / ``slot_alias_mismatch``(码与状态
    同库场景的派发面)—— 保存时校验过,之后目标被重指 / 删掉的,不再
    装载。"""
    from .exec_config import ExecConfigNotFound, load_choice
    from .execution_context import context_error_of
    from .service_aliases import BindingAliasInvalid, slot_lookup_overrides

    # 领域错误的码 / 状态 / 话 / 明细只有一处(execution_context.
    # context_error_of,台账 §3.159):配置行用不了 404,换用目标失效 409
    # 带明细 —— 与库场景的派发面同一个答案
    config_id = getattr(req, "exec_config_id", None)
    if config_id is None and project_id is None:
        return {}          # 个人令牌未显式选:无项目可跟(既有口径)
    try:
        if config_id is None:
            # 批 1:项目令牌未显式选 → 取本项目默认行(load_choice
            # 未显式时按项目默认装载,explicit=False —— 换用语义按显式
            # 算,与 resolve_effective_context 的统一口径一致;项目无
            # 默认行 = None → 空表)
            cfg = await load_choice(db, user_id, project_id, None)
            if cfg is not None:
                cfg = dataclasses_replace(cfg, explicit=True)
        else:
            cfg = await load_choice(db, user_id, project_id, config_id)
            if cfg is not None and project_id is not None \
                    and cfg.scope != "project":
                # 负责人本人的个人行:行解析对「本人」放行,项目令牌这里收紧
                raise ExecConfigNotFound(config_id)
    except ExecConfigNotFound as e:
        shape = context_error_of(e)
        raise AdhocRejected(
            shape.code, shape.message, status=shape.status) from None
    if cfg is None or not (cfg.explicit and cfg.bindings):
        return {}
    try:
        return await slot_lookup_overrides(
            db, [{"call": {"service": n}} for n in services], None,
            cfg.bindings)
    except BindingAliasInvalid as e:
        shape = context_error_of(e)
        raise AdhocRejected(
            shape.code, shape.message, status=shape.status,
            extra=shape.extra) from None


async def _latest_on_line(system: str, line: str) -> str | None:
    """线内最新修订 → ``<线>#<n>``;plate 无此系统/线 → None(调用方判
    422);plate 不可达上抛 PlateUnavailableError(路由映射 503)。"""
    try:
        items = await plate_client.list_lines(system)
    except plate_client.PlateRejectedError:
        return None
    for it in items or []:
        if not isinstance(it, dict) or str(it.get("line")) != line:
            continue
        latest = str(it.get("latest") or "")
        if ref_category(latest) == PIN:
            return latest
        break
    try:
        revs = await plate_client.list_line_revisions(system, line)
    except plate_client.PlateRejectedError:
        return None
    best = -1
    for r in revs or []:
        ref = str((r or {}).get("ref") or "") if isinstance(r, dict) else ""
        if ref_category(ref) == PIN:
            n = int(ref.rsplit("#", 1)[1])
            best = max(best, n)
    return f"{line}#{best}" if best >= 0 else None


async def resolve_versions(
    db: AsyncSession, steps: list[dict],
    release: dict[str, str] | None, *, env: env_chain.EnvChoice,
) -> dict[str, str]:
    """§四.5 / P3-D6 + §8.2:``release`` 指定的系统用它;否则**本次标签**
    (``env``:调用方解析好的那一份 —— :func:`resolve_tag_env`,校验链里
    只解析一次)的 ``lines[系统]`` → 线内最新修订。取不到(无标签 / 标签
    未声明该系统 / plate 无此线)→ 422 ``adhoc_version_unresolved``。
    """
    from . import env_chain

    systems = list(dict.fromkeys(
        _system_of(str(st["endpoint"]).strip()) for st in steps))
    meta_plate: dict[str, str] = {}
    unresolved: list[dict] = []
    # 重构 §1.2:版本线在 system_env_instances(ADR-0003 #17)
    env_line_map = await env_chain.instance_lines(db, env.env_id)
    for system in systems:
        if release and system in release:
            meta_plate[system] = str(release[system])
            continue
        line = env_line_map.get(system)
        if not line:
            unresolved.append({"system": system, "reason": "no_line"})
            continue
        line = str(line)
        ref = await _latest_on_line(system, line)
        if ref is None:
            unresolved.append({"system": system, "reason": "line_not_in_plate",
                               "line": line})
            continue
        meta_plate[system] = ref
    if unresolved:
        raise AdhocRejected(
            "adhoc_version_unresolved",
            "取不到版本:请在 release 显式指定 {系统: \"<线>#<修订>\"},或为别名"
            "配置声明了该系统版本线的环境: " + "、".join(
                f"{u['system']}({u['reason']})" for u in unresolved),
            extra={"systems": unresolved})
    return meta_plate


async def dry_run_convert(payload: dict) -> None:
    """§四.6:组装后调一次 plate /convert(与 preview-plate 同口径)——
    锚点不存在 / 未知字段 / 必填缺失 / 类型不符 → 422 ``adhoc_invalid``,
    ``errors`` 原样带回 plate 的逐字段错误;不可达上抛(路由 503)。"""
    try:
        data = await plate_client.convert(dict(payload["definition"]))
    except plate_client.PlateRejectedError as e:
        raise AdhocRejected(
            "adhoc_invalid", e.message or "plate 拒绝了该临时调用",
            extra={"errors": list(e.errors or [])}) from None
    converted = (data or {}).get("converted") or {}
    errors = converted.get("errors") if isinstance(converted, dict) else None
    if errors:
        raise AdhocRejected(
            "adhoc_invalid", "plate 字段校验不通过",
            extra={"errors": [e for e in errors if isinstance(e, dict)]})


def display_name(steps: list[dict]) -> str:
    first = steps[0]
    name = f"临时调用 · {first['service']} · {first['endpoint']}"
    if len(steps) > 1:
        name += f" 等 {len(steps)} 步"
    return name


async def prepare_adhoc(db: AsyncSession, req: Any, *, run_id: str,
                        user_id: int,
                        project_id: int | None = None) -> tuple[dict, dict[str, str]]:
    """§四 2–6 + §五:返回 (构造好、已干跑 convert 通过的容器 payload,
    执行配置换用表 ``{声明条目: 换用条目}``)。

    不建行、不改库;任何一步不通过抛 :class:`AdhocRejected`(422;执行
    配置不在 404、换用目标失效 409)或 ``plate_client.PlateUnavailableError``
    (路由 503)。换用表一并返回(2026-12-17 第八份评审):路由层的令牌
    范围比对与派发核对用的就是校验链这一份,不再各读一次配置。

    ``project_id``(第五步 5-1,Q07):**项目令牌**发起时 = 令牌所属项目 ——
    身份条目与账户**只在项目池**取用,不回落负责人的个人池(T14);执行
    配置只认该项目的行(``_exec_slot_map``)。个人令牌不传(无项目归属)。
    负责人已不是该项目成员 → 409 ``credential_source_invalid``(与库场景
    派发面的凭证来源门同码)。"""
    if project_id is not None:
        from .zone import can_use_project_credentials
        if not await can_use_project_credentials(db, user_id, project_id):
            raise AdhocRejected(
                "credential_source_invalid",
                "项目凭证只能用于你所在普通项目的场景", status=409)
    steps = req.steps
    check_structure(steps, req.release)
    steps = [dict(st) for st in steps]
    for st in steps:
        st["endpoint"] = str(st["endpoint"]).strip()
        st["service"] = str(st["service"]).strip()
    services = list(dict.fromkeys(st["service"] for st in steps))
    endpoint_services = await lookup_endpoint_services(steps)
    rows = await load_alias_rows(db, services)
    check_services(steps, rows, endpoint_services)
    # 执行配置换用先于地址 / 版本 / 取用三项校验:换用后的条目才是实际
    # 取用的身份(派发段 _resolve_slot_and_circled 同一折叠)。按声明条目
    # 判,版本线会随声明条目的标签算,地址与账户也不按最终身份校验。
    slot_map = await _exec_slot_map(db, req, user_id, services,
                                    project_id=project_id)
    effective = [slot_map.get(n, n) for n in rows]
    # §8.2:标签 = 身份标签 > 平台默认(条目名;无项目归属)。地址落点与
    # 版本线用同一份环境(S3:此前各解析一次)
    env = await resolve_tag_env(db, effective)
    await check_addresses(db, services, env)
    meta_plate = await resolve_versions(db, steps, req.release, env=env)
    # 身份条目须在本次的凭证池可取用(个人令牌 = 本人个人池;项目令牌 =
    # 项目池,两池互斥不混取)—— 此前缺账户静默漏到引擎层匿名调用;与场景
    # 派发 identity_missing 硬门同口径(422 是 adhoc 的拒发通道)。排在
    # 结构/地址/版本校验之后(未种条目的存量用例先吃 adhoc_* 422)。
    # missing/ambiguous 分类报 —— 差集统一报
    # 「未登记」会把 account_ambiguous 误标,排障指向错误修复面。
    _pool = ("项目凭证池未登记,请项目管理员在项目配置页登记"
             if project_id is not None
             else "你的个人凭证池未登记,请先在「凭证管理」登记")
    _picked, _missing_ids, _ambig_ids = await pick_bindings_full(
        db, user_id, effective, cred_project_id=project_id)
    if _missing_ids:
        raise AdhocRejected(
            "identity_missing",
            "以下身份条目在" + _pool + "后再发起临时调用:"
            + "、".join(_missing_ids),
            extra={"aliases": _missing_ids})
    if _ambig_ids:
        raise AdhocRejected(
            "identity_ambiguous",
            "以下身份条目命中多个候选账户(同引用多行且无同标签唯一"
            "命中),请调整条目环境标签或清理同名账户后重试:"
            + "、".join(_ambig_ids),
            extra={"aliases": _ambig_ids})
    payload = build_adhoc_payload(
        steps, run_id=run_id, meta_plate=meta_plate,
        # 条目名即注入键(call.user = 条目名,users 按名注入;P1 缺陷
        # 修复:旧代码对 (identity, kind) 元组取 .slot → 每次成功调用
        # 必 AttributeError,该路径自 P1 起未被任何测试执行过)
        credential_by_service={n: n for n in rows},
        name=display_name(steps))
    await dry_run_convert(payload)
    return payload, slot_map
