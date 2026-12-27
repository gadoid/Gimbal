"""场景导入流水线(场景导入 v2.3 方案,claude/scenario-import-design.md)。

precheck = 纯读析出分析(阻塞项/映射建议/认证引用);land = 一次性落库
(建别名 + 写 carry + 改写 definition + 建场景,单事务)。方案拍板在此
实现的落点:

* 「有接管者才清除」—— 一致性判定先行(Codfish 规则:
  同服务同路径各步骤取值不一致 → 不进 carry、不清除,保留各步字面
  值),清除计划粒度 = (step_index, path),只清该步骤自己 carry 面上
  的路径;body 字面值与 config.services URL 仅在本地有实际接管者时
  进清除集;
* 敏感路径(命名启发)不写 carry、不进清除集,字面值保留;
* plate 调用(面/目录/convert)全部在事务外完成;
* 复用判定路径级:文件面字面值路径集 vs 三层链解析值逐条比,
  本机缺值路径判"映射"并保留字面值;
* config.users 清空(明文凭证不落库);ref 重做:
  ``call.user`` 标签按条目口径落地 —— 见 :func:`_auth_rewrites`,
  落库结果回报「需要装载的身份条目 × 导入人装载状态」。
"""
from __future__ import annotations
from .run_semantics import INTEGRATION, PIN, UNDECLARED, WORKING, invalid_reason, record_category, ref_category

import json
import re
import secrets
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..core.config import settings
from ..core.db_errors import constraint_name

from ..models.composer_scenario import ComposerScenario
from ..models.service_identity import ServiceIdentity
from ..schemas.scenario_composer import ScenarioDraft
from . import endpoint_anchoring, plate_client, scenario_store
from .scenario_store import definition_from_payload
from . import service_aliases as alias_svc
from . import service_names
from .participants import ParticipantLabelTaken
from .carry_injection import build_carry_context
from .run_materialize import referenced_services

MAX_BODY_BYTES = 5 * 1024 * 1024
_SCENARIO_ID_RE = re.compile(r"^sc-[a-z0-9-]+$")
# 敏感路径命名启发(方案 §4:面无 ui_kind 类型信息时的退化判定,
# 漏检残余已拍板接受 —— 内网 + 当前面基本无密码类字段)。
# authz W6 单源化:与数据集敏感列共用 scenario_store.SENSITIVE_COLUMN_RE
# (同一启发,密改一处两处同步;W6 提交曾声称同源但未落地,review 补)
_SENSITIVE_RE = scenario_store.SENSITIVE_COLUMN_RE

_MISSING = object()


class ImportRejected(Exception):
    """可映射的导入错误(code + http + message),路由层统一转 HTTPException。

    ``capability``(可选):能力门错误(9.7 统一契约)附带的能力名,
    路由层并入 detail(authz W7:alias.write)。
    """

    def __init__(self, code: str, http: int, message: str,
                 capability: str | None = None):
        super().__init__(message)
        self.code, self.http, self.message = code, http, message
        self.capability = capability


def _integrity_rejected(e: IntegrityError, alias: str) -> ImportRejected:
    """建条目那一步撞上的 ``IntegrityError``(预检后到落库前的建名竞态)→
    可映射的导入错误。本事务还写 carry 值表:撞的是 carry 五键唯一就报
    ``carry_binding_conflict``,不然 blanket 成「别名被占用」会把人引去改
    条目名。约束名经 ``core.db_errors.constraint_name`` 取(台账 §3.178):
    这套驱动下此前恒取到空串,carry 那一支从没走到过。"""
    if "carry_svc_path" in constraint_name(e):
        return ImportRejected(
            "carry_binding_conflict", 409,
            "carry 值表并发冲突(他人刚写同键),请重试导入")
    return ImportRejected("alias_name_taken", 409,
                          f"别名 {alias!r} 已被占用(重预检)")


# ── 体积门 + 解析(方案 §1/§3.2-1:原始 Request,解析前拒绝)────────


async def read_bundle(request) -> dict:
    """读请求体并解析出 bundle dict:Content-Length 预检 + 限长流式读
    + len 复核。

    两个端点(precheck/import)共用;pydantic 不经手请求体,超大文件在
    json.loads 之前被拒(413 不做形式作用)。分块无 Content-Length 的
    请求按 ``request.stream()`` 累计,超限即弃读中止(不把整个请求体
    读进内存再判)。
    """
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
        raise ImportRejected("payload_too_large", 413, "请求体超 5MB 上限")
    buf = bytearray()
    async for chunk in request.stream():
        buf += chunk
        if len(buf) > MAX_BODY_BYTES:
            raise ImportRejected("payload_too_large", 413, "请求体超 5MB 上限")
    raw = bytes(buf)
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ImportRejected(
            "invalid_file", 422,
            f"文件不是合法 JSON(YAML 请先转存 JSON): {e}") from e
    if not isinstance(data, dict):
        raise ImportRejected("invalid_file", 422, "请求体顶层必须是 JSON 对象")
    return data


def bundle_definition(body: dict) -> dict:
    """请求体 → definition。可执行形态 ≡ definition 同 schema(方案 §1,
    无判别问题);结构底线 = scenarioId / meta / steps 三键。"""
    definition = body.get("bundle")
    if not isinstance(definition, dict):
        raise ImportRejected("invalid_file", 422, "请求体缺 bundle(场景文件)")
    for key in ("scenarioId", "meta", "steps"):
        if key not in definition:
            raise ImportRejected(
                "invalid_file", 422,
                f"bundle 缺 ``{key}`` 键 —— 不是场景可执行文件"
                "(请用「导出 JSON」产物;统一格式 = 可执行即导入)")
    return definition


# ── 纯工具 ──────────────────────────────────────────────────────────


def _is_template(v: Any) -> bool:
    return isinstance(v, str) and (v.startswith("${") or v.startswith("$."))


def _path_segs(path: str) -> list[str]:
    p = path[2:] if path.startswith("$.") else path.lstrip("$.")
    return [s for s in p.replace("[", ".").replace("]", "").split(".") if s]


def _walk(node: Any, segs: list[str]) -> Any:
    cur = node
    for s in segs:
        if isinstance(cur, dict) and s in cur:
            cur = cur[s]
        else:
            return _MISSING
    return cur


def _rev_id(item: Any) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for k in ("ref", "id", "revision", "name"):
            v = item.get(k)
            if isinstance(v, str) and v:
                return v
    return None


def _step_body(step: dict) -> Any:
    req = step.get("request")
    return req.get("body") if isinstance(req, dict) else None


# ── S7.5(ref 重做,P2-B.6):call.user 标签 → 身份条目 ──────────────
# 运行期注入清单 = ``${auth.K}`` 模板扫描 ∪ 步骤引用服务的**条目名**
# (``exec_auth_aliases`` 单源,本模块不改它);``call.user: K`` 只是
# 「取 config.users[K]」的标签 —— 落库剥掉 config.users 后,K 必须由上
# 面两源之一注入,否则该步在引擎编译期报「标签不在 config.users」。
# 条目模型无「声明槽位」:注入键 = 条目名。落地面收口在导入侧 ——
# 服务的唯一未被模板引用的标签改写为该服务的生效条目名(映射到已有
# 条目或本次新建同样处理;被模板引用的标签本就进注入清单,改写反而
# 换了凭证);多标签/无条目如实回报为「未落地」。


def _builtin_user_tags(definition: dict) -> list[str]:
    users = (definition.get("config") or {}).get("users")
    return [str(k) for k in users] if isinstance(users, dict) else []


def _call_user_usage(steps: list) -> dict[str, set[str]]:
    """原服务键 → 该服务各步骤 ``call.user`` 标签集。"""
    out: dict[str, set[str]] = {}
    for step in steps:
        call = step.get("call") if isinstance(step, dict) else None
        if not isinstance(call, dict):
            continue
        svc, tag = call.get("service"), call.get("user")
        if isinstance(svc, str) and svc and isinstance(tag, str) and tag:
            out.setdefault(svc, set()).add(tag)
    return out


def _template_tags(definition: dict) -> set[str]:
    from .auth_ref_scan import scan_auth_aliases
    from .service_aliases import setup_teardown_nodes
    return set(scan_auth_aliases(
        [*(definition.get("steps") or []),
         *setup_teardown_nodes(definition)]))


def _auth_rewrites(
    definition: dict, *, eff_key: dict[str, str],
    identity_names: set[str], create_keys: set[str],
) -> dict[str, tuple[str, str]]:
    """原服务键 → (原标签, 生效条目名):``call.user`` 改写计划。

    改写三条件:该服务只用一个标签(多用账号无法收敛到单一条目)、
    标签不被模板引用(被引用的标签本就进注入清单,改写反而换了凭证)、
    生效键是**或将是**身份条目(映射到已有条目,或本次 decision=create
    新建 —— 条目名即注入键)。标签已等于条目名时无需改写。
    """
    usage = _call_user_usage(definition.get("steps") or [])
    templated = _template_tags(definition)
    renames: dict[str, tuple[str, str]] = {}
    for svc, tags in usage.items():
        if len(tags) != 1:
            continue
        tag = next(iter(tags))
        if tag in templated:
            continue
        eff = eff_key.get(svc, svc)
        if tag == eff:
            continue
        if eff in identity_names or svc in create_keys:
            renames[svc] = (tag, eff)
    return renames


async def _auth_report(
    db, definition: dict, *, user_id: int, builtin: list[str],
    renames: dict[str, tuple[str, str]],
) -> dict:
    """落库后的认证装载回报(结果页数据源;按**落库形态**重算,不信计划)。

    * ``authEntries``:注入清单(运行期真会向执行人要的身份条目)× 导
      入人是否已装载(条目→ref→账户解析命中);``fromBuiltin`` = 源文件
      内置凭证转来的(含改写目标);``system``/``envId`` = 条目自主档
      派生的登记坐标(前端「去登记」深链用,悬空条目为 null);
    * ``undeclaredUsers``:``call.user`` 标签不在注入清单 —— 该步执行时
      必报错,``reason`` = ``no_identity``(所用服务没有身份条目)/
      ``multi_user``(服务用到多个账号,无法自动改写到单一条目);
    * ``droppedUsers``:内置凭证里没有任何步骤用到的键(仅丢明文)。
    """
    from ..models.service import Service
    from .run_prepare import pick_bindings
    from .service_aliases import exec_auth_aliases_of_definition

    needed = await exec_auth_aliases_of_definition(db, definition)
    bound: set[str] = set()
    if needed:
        # §8.3:取用不校验标签 —— 无环境位
        picked = await pick_bindings(db, user_id, needed)
        bound = {p.slot for p in picked}
    # 登记坐标(条目 → 主档系统):悬空 base(不在主档)时 system=None,
    # 与解析链同口径 —— 这种条目执行期必 missing,深链退化为普通入口
    ident_meta: dict[str, tuple[str | None, int | None]] = {}
    usage = _call_user_usage(definition.get("steps") or [])
    probe = sorted(set(needed) | set(usage))
    if probe:
        rows = (await db.execute(select(
            ServiceIdentity.alias_name, ServiceIdentity.base_service,
            ServiceIdentity.env_id).where(
            ServiceIdentity.alias_name.in_(probe)))).all()
        svc_system = dict((await db.execute(select(
            Service.name, Service.system).where(
            Service.name.in_({r.base_service for r in rows})))).all())
        ident_meta = {r.alias_name: (svc_system.get(r.base_service),
                                     r.env_id) for r in rows}
    builtin_set = set(builtin)
    rename_targets = {to for _f, to in renames.values()}
    undeclared: dict[str, set[str]] = {}
    reasons: dict[str, str] = {}
    for svc, tags in usage.items():
        for tag in tags:
            if tag in needed:
                continue
            undeclared.setdefault(tag, set()).add(svc)
            if svc in ident_meta:
                reasons[tag] = "multi_user"
            else:
                reasons.setdefault(tag, "no_identity")
    used = set(needed) | set(undeclared) | {f for f, _t in renames.values()}
    return {
        "authEntries": [{"entry": s, "bound": s in bound,
                         "fromBuiltin": s in builtin_set or s in rename_targets,
                         "system": ident_meta.get(s, (None, None))[0],
                         "envId": ident_meta.get(s, (None, None))[1]}
                        for s in needed],
        "authRenames": [{"service": svc, "from": f, "to": to}
                        for svc, (f, to) in sorted(renames.items())],
        "undeclaredUsers": [{"tag": tag, "services": sorted(svcs),
                             "reason": reasons[tag]}
                            for tag, svcs in sorted(undeclared.items())],
        "droppedUsers": sorted(builtin_set - used),
    }


class _Mark:
    """取值观测里的不可比标记(模板/未填),与原始 JSON 值区分类型。"""

    def __init__(self, label: str) -> None:
        self.label = label


def _json_equal(a: Any, b: Any) -> bool:
    """JSON 值相等(布尔与数字分型:JSON true ≠ 1)。"""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    return a == b


def _obs_label(o: Any) -> str:
    if isinstance(o, _Mark):
        return o.label
    return json.dumps(o, ensure_ascii=False)


def _service_plan(ctx, raw_steps: list, svc: str, decision: str) -> dict:
    """单服务接管计划 —— 预检计数与落库清除/carry **共用的唯一计算函数**
    (合入评估 §1 修复:确认界面看到的必须就是落库要执行的)。

    一致性判定先行(Codfish 规则):同服务同路径,只要各步骤
    最终取值不一致就**不进 carry、不进清除集**,所有步骤保留各自的字
    面值 —— 只有各步取值一致的路径才可交给别名接管。参与观测的步骤 =
    ``call.service`` 命中且自身 carry 面(``step_fields[i]``,原始索引)
    非空;字面值不等,或字面值与模板/未填混用(无请求体的步骤同样按
    「未填」观测 —— carry 可能给它注入源文件没有的字段)→ 判不一致。
    纯模板/未填(该路径无任何字面值观测)不参与计数 —— 文件本就没有
    可接管的取值,模板原样保留、不清除。无锚点步骤不在 ``step_fields``
    (没有面,谈不上接管),``ext:`` 锚点的面是 plate 404 降级的空面
    —— 两者天然不参与、也永不被清除。

    ``decision``:create=非敏感一致路径;reuse=本机有值且相等;map=本机
    有值(本机为准);suggest=本机有值(预检建议口径,与 reuse/map 同集)。
    """
    seen: dict[str, list[Any]] = {}
    for i, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            continue
        call = step.get("call")
        if not (isinstance(call, dict) and call.get("service") == svc):
            continue
        face = ctx.step_fields.get(i) or {}
        body = _step_body(step)
        for path in face:
            if body is None:
                # 无请求体步骤按「未填」观测:否则
                # 其他步骤的一致字面值会被接管,carry 可能为它注入源
                # 文件里没有的字段 —— 「最终取值不一致不接管」的口径
                obs: Any = _Mark("<未填>")
            else:
                v = _walk(body, _path_segs(path))
                if v is _MISSING:
                    obs = _Mark("<未填>")
                elif _is_template(v):
                    obs = _Mark("<模板>")
                else:
                    obs = v
            seen.setdefault(path, []).append(obs)

    consistent: dict[str, Any] = {}
    inconsistent: dict[str, list[str]] = {}
    for path, obs_list in seen.items():
        lits = [o for o in obs_list if not isinstance(o, _Mark)]
        if not lits:
            continue   # 纯模板/未填:无可接管取值,模板原样保留
        first = lits[0]
        if (any(isinstance(o, _Mark) for o in obs_list)
                or not all(_json_equal(o, first) for o in lits)):
            inconsistent[path] = [_obs_label(o) for o in obs_list]
        else:
            consistent[path] = first

    sensitive = {p for p in consistent if _SENSITIVE_RE.search(p)}
    if decision == "create":
        provider = {p for p in consistent if p not in sensitive}
    elif decision == "reuse":
        provider = {
            p for p, v in consistent.items()
            if _local_value(ctx, svc, p) is not _MISSING
            and _local_value(ctx, svc, p) == v}
    else:   # map / suggest:本机有值即接管(本机为准)
        provider = {p for p in consistent
                    if _local_value(ctx, svc, p) is not _MISSING}
    return {"consistent": consistent, "inconsistent": inconsistent,
            "provider": provider, "sensitive": sensitive}


def _local_value(ctx, svc: str, path: str) -> Any:
    """三层链解析后的本机最终值(精确别名∪base 合并 > 全局默认);
    本机无值返回 _MISSING。"""
    resolved = ctx.service_bindings.get(svc)
    if resolved is None:
        resolved = {}
    v = resolved.get(path, _MISSING)
    if v is _MISSING or v is None:
        v = (ctx.global_defaults or {}).get(path, _MISSING)
    return v


async def _available_revisions(meta_plate: dict) -> dict:
    """声明修订缺失时的可选集(提示是增强:任何查询失败降级跳过)。"""
    out: dict[str, list[str]] = {}
    for system, ref in meta_plate.items():
        if not isinstance(ref, str) or ref_category(ref) != PIN:  # b2-3:可用修订仅对钉定
            continue
        line = ref.split("#")[0]
        try:
            items = await plate_client.list_line_revisions(system, line)
        except Exception as e:  # noqa: BLE001 — 提示降级,不阻塞导入
            logger.warning(
                "scenario_import: 修订提示查询失败({}#{})降级跳过:{}", system, line, e)
            continue
        refs = sorted({r for r in (_rev_id(i) for i in items) if r})
        if refs:
            out.setdefault(line, refs)
    return out


async def _free_scenario_id(db) -> str:
    for _ in range(20):
        cand = f"sc-import-{secrets.token_hex(3)}"
        hit = (await db.execute(
            select(ComposerScenario.scenario_id).where(
                ComposerScenario.scenario_id == cand)
        )).scalar_one_or_none()
        if hit is None:
            return cand
    raise ImportRejected(
        "internal_error", 500, "无法生成可用场景 ID,请重试")


# ── precheck(纯读,方案 §3.1)──────────────────────────────────────


async def precheck(db, *, definition: dict, user) -> dict:
    out: dict = {
        "blocking": False, "formatError": None,
        "convert": {"ok": True, "errors": []},
        "metaPlate": {}, "availableRevisions": {},
        "idConflict": False, "suggestedId": None,
        "services": [], "authRefs": [], "builtinUsers": [],
        "workingDeclarations": [],
        "anchoring": {"anchored": [], "unresolved": []},
    }
    meta_plate = (definition.get("meta") or {}).get("plate") or {}
    if not isinstance(meta_plate, dict) or not meta_plate:
        raise ImportRejected(
            "meta_plate_required", 422, "文件缺 meta.plate(R19:须声明精确修订)")

    out["metaPlate"] = meta_plate
    # convert = 结构校验唯一权威;plate 不可达 → 502(方案 D6:导入无执行
    # 期兜底机会,比普通保存严是刻意的)
    try:
        await plate_client.convert(definition)
    except plate_client.PlateRejectedError as e:
        out["blocking"] = True
        out["convert"] = {"ok": False, "errors": [str(e)]}
        return out
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e
    # refs 存在性:缺失 → 阻塞 + 可选修订集(方案 D4 的可操作性)。
    # 注意 validate_meta_plate_refs 的拒收形态是 ValueError(带
    # meta_plate_invalid_ref 前缀),plate 不可达抛 PlateUnavailableError。
    try:
        await plate_client.validate_meta_plate_refs(meta_plate)
    except ValueError as e:
        out["blocking"] = True
        out["convert"] = {"ok": False, "errors": [str(e)]}
        out["availableRevisions"] = await _available_revisions(meta_plate)
        return out
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e

    out["workingDeclarations"] = sorted(
        s for s, ref in meta_plate.items() if ref_category(ref) == WORKING)  # 预览声明

    # 重锚定:可执行形态的无锚点步骤回填 endpoint。
    # 之后的析出分析(services/authRefs)与 land 落库同源 —— 都在锚定
    # 后的形态上算;报告随信封返回,unresolved 步骤落库后执行将走
    # carry 降级门控(该服务绑定全表注入),确认界面应予提示。
    try:
        definition, anchor_report = (
            await endpoint_anchoring.reanchor_import_definition(definition))
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e
    out["anchoring"] = {
        "anchored": [r for r in anchor_report
                     if endpoint_anchoring.is_anchored(r)],
        "unresolved": [r for r in anchor_report
                       if not endpoint_anchoring.is_anchored(r)],
    }

    sid = definition.get("scenarioId") or ""
    if sid and (await db.execute(
        select(ComposerScenario.scenario_id).where(
            ComposerScenario.scenario_id == sid)
    )).scalar_one_or_none() is not None:
        out["idConflict"] = True
        out["suggestedId"] = await _free_scenario_id(db)

    out["services"] = await analyze_services(db, definition, user.id)
    out["authRefs"] = await auth_refs(db, definition, user.id)
    out["builtinUsers"] = await builtin_users_preview(db, definition, user.id)
    return out


async def analyze_services(db, definition: dict,
                          user_id: int | None = None) -> list[dict]:
    """按服务键析出分析(方案 §3.1 组装表;plate 依赖在事务外取完)。

    计数与落库共用 :func:`_service_plan`(§1 修复:预检看到的 = 落库
    要执行的)。顶层 ``fieldsToAlias``/``fieldsKeptLiteral`` 是**建议
    决策**下的计数;``countsByDecision`` 给出 create/map/reuse 三套
    (用户切换决策后接管面不同 —— 本机无值时 map 接
    管 0 条、create 却会写 N 条 —— 确认界面按当前选择显示,确认的
    内容与实际执行保持一致)。``fieldsKeptLiteral`` 含两类:接管判定
    后保留的(敏感/本机缺值)+ 一致性判定不过的(各步取值不一致,
    ``inconsistentPaths`` 逐条列出供确认界面展示)。
    """
    raw_steps = list(definition.get("steps") or [])
    if not raw_steps:
        return []
    # S4:导入分析按导入人的可见层(公共项目层 < 个人层)
    ctx = await build_carry_context(db, definition, ui_field_states={},
                                    user_id=user_id)
    catalog = await service_names.known_service_names(db)
    alias_names = set((await db.execute(
        select(ServiceIdentity.alias_name))).scalars().all())

    def _counts(plan: dict) -> dict:
        return {
            "fieldsToAlias": len(plan["provider"]),
            "fieldsKeptLiteral": (len(plan["consistent"])
                                  - len(plan["provider"])
                                  + len(plan["inconsistent"])),
        }

    out: list[dict] = []
    for svc in referenced_services(
            [s for s in raw_steps if isinstance(s, dict)]):
        exists = svc in alias_names or svc in catalog
        plans = {d: _service_plan(ctx, raw_steps, svc, d)
                 for d in ("create", "map", "reuse")}
        if exists:
            # P7-⑤ 路径级复用判定(一致集上,consistent 与决策无关):
            # 全部路径本机有值且相等 → 复用;否则映射(本机为准),
            # 缺值路径保留字面值
            consistent = plans["map"]["consistent"]
            matched = {
                p for p, v in consistent.items()
                if _local_value(ctx, svc, p) is not _MISSING
                and _local_value(ctx, svc, p) == v}
            suggestion = ("reuse"
                          if consistent and matched == set(consistent)
                          else "map")
        else:
            suggestion = "create"
        provider = plans[suggestion]["provider"]
        out.append({
            "serviceKey": svc,
            "suggestion": suggestion,
            "localAlias": svc if exists else None,
            "fieldsToAlias": len(provider),
            "fieldsKeptLiteral": _counts(plans[suggestion])["fieldsKeptLiteral"],
            "countsByDecision": {d: _counts(plans[d])
                                 for d in ("create", "map", "reuse")},
            "inconsistentPaths": sorted(plans[suggestion]["inconsistent"]),
            "createNameAvailable": (
                svc not in alias_names
                and service_names.derive_base(svc, catalog) is not None),
            "sensitivePaths": sorted(plans[suggestion]["sensitive"]),
        })
    return out


async def auth_refs(db, definition: dict, owner_id: int) -> list[dict]:
    """认证引用栏数据(P7-③):${auth.*} tag × 导入人凭证池(有/无)。"""
    from .auth_ref_scan import scan_auth_aliases
    from .run_prepare import pick_bindings

    tags = scan_auth_aliases(definition.get("steps") or [])
    if not tags:
        return []
    # 重构:注入按条目解析(条目→ref→账户);§8.3 取用不校验标签
    picked = await pick_bindings(db, owner_id, tags)
    pool = {p.slot for p in picked}
    return [{"tag": t, "inMyPool": t in pool} for t in tags]


async def builtin_users_preview(db, definition: dict,
                                owner_id: int) -> list[dict]:
    """S7.5 预检栏(ref 口径):文件内置凭证(``config.users``)的键 ——
    明文不落库。逐键给出使用它的服务(``call.user``)、是否被模板引用
    (模板键按同名条目装载)、导入人同名条目是否已装载账户。最终落地
    (改写为所属服务的条目名 / 按同名条目注入 / 未落地)取决于映射决
    策,以落库结果为准。"""
    from .run_prepare import pick_bindings

    tags = _builtin_user_tags(definition)
    if not tags:
        return []
    usage = _call_user_usage(definition.get("steps") or [])
    templated = _template_tags(definition)
    bound = {p.slot for p in await pick_bindings(db, owner_id, tags)}
    return [{"tag": t,
             "services": sorted(s for s, ts in usage.items() if t in ts),
             "templated": t in templated,
             "bound": t in bound} for t in tags]


# ── land(单事务落库,方案 §3.3)────────────────────────────────────


async def land(
    db, *, definition: dict, mappings: list[dict] | None,
    id_mode: str, new_id: str | None, user,
    project_id: int | None = None,
) -> dict:
    """一次性落库。plate 依赖(面/目录/convert)在事务外取完(P7-④),
    事务内只做本地读写;任何冲突整体回滚。

    ``project_id``:目标项目(项目路径导入由路由显式传入);缺省 = 导入人
    默认私有空间。三 kind 创建门走 ``resolve_content_target``(与手工新建
    同一实现:公共项目 422 / 私有空间非属主 404 / 协作只读成员 403 /
    归档 409),拒绝转译为 ImportRejected,且在任何 plate 调用与本地写
    之前。decision=create 的 carry 接管值写**目标项目层**(H4:运行时
    tier 序读得到的那一层,与场景同容器)。

    mappings 项:{serviceKey, decision: reuse|map|create, createName?,
    credentialAlias?}——**无值覆盖字段**(P7-⑥:非敏感值照文件、敏感值
    不进 carry,均无用户改写)。
    """
    from .project_access import resolve_content_target
    from .zone import ProjectCreateDenied

    try:
        target = await resolve_content_target(db, user.id, project_id)
    except ProjectCreateDenied as e:
        raise ImportRejected(e.code, e.status, e.message) from None
    by_key: dict[str, dict] = {}
    for m in mappings or []:
        if (not isinstance(m, dict) or m.get("decision") not in
                ("reuse", "map", "create") or not m.get("serviceKey")):
            raise ImportRejected("invalid_file", 422, f"非法映射项: {m!r}")
        by_key[m["serviceKey"]] = m

    # authz W7:decision=create(在别名注册表新建条目)需 alias.write
    # 能力(方案 §2.1「Admin 维护服务别名注册表」;导入门已放开给
    # 全体用户,建名仍是 Admin 面)。任一映射要求 create 而无能力 →
    # 整体 403 不落库(单事务语义;此时还没做任何 plate/本地写)。
    from ..routers._ownership import has_capability

    if any(m["decision"] == "create" for m in by_key.values()) and not (
            has_capability(user, "alias.write")):
        raise ImportRejected(
            "capability_forbidden", 403,
            "新建别名需要 alias.write 能力;请改用「映射到已有别名」",
            capability="alias.write")

    # ── 事务外:plate 调用(P7-④)──────────────────────────────────
    try:
        await plate_client.convert(definition)
    except plate_client.PlateRejectedError as e:
        raise ImportRejected(
            "convert_rejected", 422, f"按声明修订校验失败: {e}") from e
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e
    meta_plate = (definition.get("meta") or {}).get("plate") or {}
    if isinstance(meta_plate, dict) and meta_plate:
        try:
            await plate_client.validate_meta_plate_refs(meta_plate)
        except plate_client.PlateUnavailableError:
            pass  # 导入路径 plate 不可达已在 convert 处 502,这里不会走到
        except ValueError as e:
            raise ImportRejected("meta_plate_invalid_ref", 422, str(e)) from e
    # 注:create_in_transaction 内的 enforce_meta_plate 会再验一次 refs
    # (与常规创建同路径,store 唯一写入口收口⑥ 的既有契约,幂等读)。

    # 重锚定:无锚点可执行步骤按 (service, method,
    # path) 反查回填 endpoint —— 不锚则 dispatch 的 carry 降级门控会把
    # 服务绑定全表灌进每个请求体。剥离 binding 派生字段由
    # create_in_transaction 的 strip_binding_fields 收口,此处只加锚;
    # 下方 carry 析出/清除计划随之自然在锚定形态上工作(无锚点步骤
    # 本就"没有面,谈不上接管",两条路径口径一致)。plate 不可达上抛
    # 502(convert 同口径 — 静默不锚 = 落库后必踩降级门控)。
    try:
        definition, _anchor_report = (
            await endpoint_anchoring.reanchor_import_definition(definition))
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e

    steps = [s for s in (definition.get("steps") or []) if isinstance(s, dict)]
    raw_steps = list(definition.get("steps") or [])
    # S4:导入分析按导入人的可见层(公共项目层 < 个人层)
    ctx = await build_carry_context(db, definition, ui_field_states={},
                                    user_id=user.id)
    catalog = await service_names.known_service_names(db)

    # ── 本地重算(不信任预检快照;方案 §3.3)───────────────────────
    alias_names = set((await db.execute(
        select(ServiceIdentity.alias_name))).scalars().all())

    sid = definition.get("scenarioId") or ""
    if id_mode == "new":
        if not new_id or not _SCENARIO_ID_RE.match(new_id):
            raise ImportRejected(
                "invalid_file", 422, "newId 不合法(须 ^sc-[a-z0-9-]+$)")
        sid = new_id
    if (await db.execute(
        select(ComposerScenario.scenario_id).where(
            ComposerScenario.scenario_id == sid)
    )).scalar_one_or_none() is not None:
        raise ImportRejected(
            "scenario_id_exists", 409, f"场景 ID {sid} 已存在")

    eff_key: dict[str, str] = {}      # 原服务键 → 生效键(create 换名时变)
    for key, m in by_key.items():
        if m["decision"] == "create":
            name = m.get("createName") or key
            if name in alias_names:
                raise ImportRejected(
                    "alias_name_taken", 409, f"别名 {name} 已存在(重预检)")
            if service_names.derive_base(name, catalog) is None:
                raise ImportRejected(
                    "mapping_stale", 409,
                    f"别名 {name!r} 不落在 plate 服务目录内(重预检)")
            eff_key[key] = name
        else:
            if key not in alias_names and key not in catalog:
                raise ImportRejected(
                    "mapping_stale", 409, f"服务 {key} 本机已不存在(重预检)")
            eff_key[key] = key

    # ── S7.5(ref 重做):call.user → 条目名改写计划(纯计划;
    # 改写在 definition 改写段)── 条目模型无声明位:注入键 = 条目名,
    # 映射项的 slot/credentialAlias 旧键随挂认证下拉退役,不再读取。
    builtin = _builtin_user_tags(definition)
    identity_names = set((await db.execute(select(
        ServiceIdentity.alias_name).where(
        ServiceIdentity.alias_name.in_(sorted(set(eff_key.values()) | set(
        _call_user_usage(raw_steps))))))).scalars().all())
    create_keys = {k for k, m in by_key.items() if m["decision"] == "create"}
    renames = _auth_rewrites(
        definition, eff_key=eff_key, identity_names=identity_names,
        create_keys=create_keys)

    # ── 清除计划(P5:有接管者才清除;§1 修复:一致性先行 + 按步骤)──
    # 接管集与预检计数共用 _service_plan(唯一真源)。粒度 =
    # (step_index, path):只清该步骤**自己 carry 面**上、且在接管集内
    # 的路径 —— 取值不一致的路径不进接管集(三种决策一致,保留字面
    # 值),无锚点/ext: 步骤没有面,永不被清。
    plan_by_key: dict[str, dict] = {}
    provider_by_key: dict[str, set[str]] = {}
    for key, m in by_key.items():
        plan = _service_plan(ctx, raw_steps, key, m["decision"])
        plan_by_key[key] = plan
        provider_by_key[key] = plan["provider"]
    clear_by_step: dict[int, set[str]] = {}
    for i, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            continue
        call = step.get("call")
        svc = call.get("service") if isinstance(call, dict) else None
        if svc not in provider_by_key:
            continue
        face = ctx.step_fields.get(i) or {}
        hit = provider_by_key[svc] & set(face)
        if hit:
            clear_by_step[i] = hit

    # ── definition 改写(纯内存)──────────────────────────────────
    defn = json.loads(json.dumps(definition))  # 深拷贝,不碰请求原对象
    defn["scenarioId"] = sid
    meta = dict(defn.get("meta") or {})
    meta["scenarioId"] = sid
    defn["meta"] = meta
    config = dict(defn.get("config") or {})
    # config.users 清空(P2:明文凭证不落库);call.user 标签已在上方
    # 按条目口径拟好改写计划(S7.5 ref),在步骤循环里与服务换名同轮完成
    config.pop("users", None)
    services_cfg = dict(config.get("services") or {})
    # body 字面值清除(P5:仅清除集内路径)—— 按 (step_index, path) 计
    # 划执行,索引与 step_fields 同一原始列表(T8 对齐);先于
    # call.service 改写(接管集按原服务键索引)
    for i, step in enumerate(defn.get("steps") or []):
        hit = clear_by_step.get(i)
        if not hit:
            continue
        body = _step_body(step)
        if body is None:
            continue
        for path in hit:
            _delete_path(body, _path_segs(path))
    # S7.5 改写(ref 口径):映射/新建到条目的服务 → 步骤 call.user 换为
    # 生效条目名(注入键;按原服务键匹配,先于服务换名)
    for step in defn.get("steps") or []:
        call = step.get("call") if isinstance(step, dict) else None
        if not isinstance(call, dict):
            continue
        hit = renames.get(call.get("service"))
        if hit and call.get("user") == hit[0]:
            call["user"] = hit[1]
    # 参与者声明的服务键跟着步骤改(标签不变;解析稿 §2「导入改写」)
    from . import participants
    for key, new_name in eff_key.items():
        if new_name == key:
            continue
        # create 换名:call.service 与 config.services 键同步改写
        if key in services_cfg:
            services_cfg[new_name] = services_cfg.pop(key)
        participants.rename_declared_service(defn, key, new_name)
        for step in defn.get("steps") or []:
            call = step.get("call") if isinstance(step, dict) else None
            if isinstance(call, dict) and call.get("service") == key:
                call["service"] = new_name
    # URL 清除同一不变量:本机部署表已给该服务(其基础服务)登记地址
    # 才清,否则保留源 URL(扫全部被引用服务键,不限映射集 —— 本机接管
    # URL 与 carry 析出的映射决策是两件事)。S6:地址源 = 部署表
    from ..models.deployment import Deployment
    base_of = dict((await db.execute(select(
        ServiceIdentity.alias_name, ServiceIdentity.base_service))).all())
    deployed = set((await db.execute(
        select(Deployment.base_service).distinct())).scalars().all())
    for key in referenced_services(steps):
        if base_of.get(key, key) in deployed:
            services_cfg.pop(key, None)
    config["services"] = services_cfg
    defn["config"] = config

    # ── 复验:改写后的 definition 再过一次 convert(合入评估 §3)──
    # 首次 convert 验的是原始文件;落库的是改写后的形态(剥 config.users/
    # 清字面值/换服务名)。校验输入镜像 create_in_transaction 的存储管线
    # (剥平台 meta.scenarioId 等非 M2 键与 binding 派生字段)—— 真
    # plate 的 Scenario 禁 meta extra 键,不剥会把落库前的过渡形态误报
    # 为拒收(回环测试真 plate 面抓到过)。仍在事务外(P7-④)。
    check_defn = scenario_store._strip_user_view_keys(
        scenario_store.strip_binding_fields({
            **defn,
            "meta": scenario_store._strip_platform_meta(
                defn.get("meta") or {}),
        }))
    try:
        await plate_client.convert(check_defn)
    except plate_client.PlateRejectedError as e:
        raise ImportRejected(
            "convert_rejected", 422,
            f"接管改写后校验失败: {e}") from e
    except plate_client.PlateUnavailableError as e:
        raise ImportRejected("plate_unavailable", 502, e.message) from e

    # ── 单事务本地写(P7-④ 之后:无 plate 调用)───────────────────
    created_aliases: list[str] = []
    try:
        for key, m in by_key.items():
            if m["decision"] != "create":
                continue
            name = eff_key[key]
            # 别名团队共享(个人别名退役);registry:导入建的条目
            # ref=默认账户(env 落平台默认环境;账户装载关系在服务注册
            # 页按 ref 配置,导入面不挂)
            await alias_svc.create_alias_in_transaction(
                db, alias_name=name, catalog_names=catalog, viewer=user)
            alias_names.add(name)
            created_aliases.append(name)
            # carry 写接管集内的一致字面值(P7-②:敏感/不一致路径不落)
            entries = {p: v for p, v in plan_by_key[key]["consistent"].items()
                       if p in provider_by_key[key]}
            if entries:
                # H4(实现评审 S12):接管值落目标项目层(场景所在容器 ——
                # 运行时 tier 序读得到的那一层)
                await carry_store_put(db, name, entries, user,
                                      project_id=target.id)
    except ValueError as e:
        # 导入要建的条目名是存量场景声明的参与者标签(登记侧的撞名检查,
        # create_alias_in_transaction 收口;ParticipantLabelTaken 是
        # ValueError 的子类,先于下一条判):回滚,409 与条目登记同码
        if isinstance(e, ParticipantLabelTaken):
            await db.rollback()
            raise ImportRejected(
                "participant_label_conflict", 409, str(e)) from e
        # 条目 env 必填兜底(no_environment):空环境库上导入建条目是
        # 环境前置缺位,不是文件问题 —— 映射为可读的 422,不落库
        if not str(e).startswith("no_environment"):
            raise
        await db.rollback()
        raise ImportRejected(
            "no_environment", 422,
            "身份条目必须挂环境 —— 平台尚无默认环境,请管理员先在环境"
            "管理建环境并设默认,再导入(或改用「映射到已有服务」)") from e
    except IntegrityError as e:
        # 预检后到落库前的建名竞态:按约束名分派(本事务还写 carry 值表
        # —— blanket 把绑定并发冲突误报成「别名被占用」);回滚保证
        # 部分写入的别名/carry 不残留
        await db.rollback()
        raise _integrity_rejected(e, eff_key.get(key, '')) from e

    # ── 决策 1 引用即登记(阶段 0):改写后的最终形态上做声明侧存在闸
    # (identity-registry §2;REGISTRY_ONLY_IDENTITIES 三态)。后于映射
    # create 建条目 —— 同事务里 create 出的条目算已登记;enforce 拒收
    # 时整个事务(含新条目)随请求回滚,与单事务语义一致。audit 态以
    # identityWarnings 键随响应 dict 返回(导入响应是自由 dict;场景
    # create/update 走 X-Identity-Warnings 头 —— 两种载体前端阶段 2
    # 选取器统一收口)。运行方案保存无定义侧引用面,由既有
    # validate_binding_aliases 覆盖,不在此重复挂。
    # 同 base 步(阶段 3,TOK-07 声明面收口):已登记条目 base 须同
    # 所在步骤服务;enforce 422 identity_base_mismatch,audit 以
    # identityBaseWarnings 键随响应返回(与路由层 X-Identity-Base-
    # Warnings 头同款载体)。
    identity_warnings: list[str] = []
    identity_base_warnings: list[dict] = []
    service_warnings: dict = {}
    # 范围形状/环境严格校验(与注册化开关无关):新契约只接受
    # {service, envId} 对象(envId 必填);旧 string[] 由一次性迁移脚本转换。
    from .service_scope import validate_service_scope
    try:
        await validate_service_scope(db, defn)
    except ValueError as e:
        code = str(e).split(":", 1)[0]
        raise ImportRejected(code, 422, str(e)) from e
    # 参与者声明(映射来源第一步):与保存面同一道校验、同一处补全标签。
    # create_in_transaction 把错误映射交给调用方 —— 导入这一面显式转成
    # ImportRejected(422,码同保存面),否则是 500。放在注册表闸之前:
        # 声明不合法先报声明本身,不把它的标签报成「身份条目未登记」。
    try:
        await participants.check_and_normalize(db, defn)
    except participants.DeclarationError as e:
        raise ImportRejected(e.code, 422, str(e)) from e
    # ── 注册化闸判定单源:身份三态 + 服务引用三态
    # 的解析与判定在 service_aliases.registry_gate_outcome(与保存面
    # _registry_gates 同源;此前本文件重实现判定分支且未知 mode 静默
    # 放行 —— 无告警)。本面只做 ImportRejected/响应 dict 载体映射。
    out = await alias_svc.registry_gate_outcome(db, defn)
    if out.identity_mode == "enforce":
        if out.unregistered:
            raise ImportRejected(
                "identity_not_registered", 422,
                "引用的身份条目未登记:" + "、".join(out.unregistered)
                + " —— 去服务注册页登记,或改绑已有条目")
        if out.base_violations:
            raise ImportRejected(
                "identity_base_mismatch", 422,
                "身份条目与所在步骤服务不同源:" + "、".join(
                    f"{r['identity']}({r['identityBase']})"
                    f"@步骤{r['index'] + 1}[{r['service']}/"
                    f"{r['serviceBase']}]" for r in out.base_violations)
                + " —— 改绑同源条目,或去服务注册页核对条目归属")
    else:
        if out.unregistered:
            logger.warning(
                "registry gate(audit,import) identity_not_registered: %s",
                out.unregistered)
            identity_warnings = out.unregistered
        if out.base_violations:
            logger.warning(
                "registry gate(audit,import) identity_base_mismatch: %s",
                out.base_violations)
            identity_base_warnings = out.base_violations
    if out.service_mode == "enforce":
        if out.service_unregistered:
            raise ImportRejected(
                "service_not_registered", 422,
                "服务键未注册:" + "、".join(out.service_unregistered)
                + " —— 去服务注册页登记(或同步目录到主档)后引用;"
                  "地址由部署表按环境给出")
        if out.service_authored_urls:
            raise ImportRejected(
                "service_url_declared", 422,
                "导入包携带内嵌服务地址:"
                + "、".join(out.service_authored_urls)
                + " —— 场景不持有地址;地址请配置到「服务注册」的"
                  "部署表(按环境)")
    elif out.service_unregistered or out.service_authored_urls:
        logger.warning(
            "service gate(audit,import) unregistered=%s "
            "declaredUrls=%s", out.service_unregistered,
            out.service_authored_urls)
        service_warnings = {"unregistered": out.service_unregistered,
                            "declaredUrls": out.service_authored_urls}

    draft = ScenarioDraft(definition=defn)
    try:
        row = await scenario_store.create_in_transaction(
            db, draft, owner=user.display_name or user.username,
            owner_id=user.id, project_id=target.id, viewer=user)
        await db.commit()
    except IntegrityError as e:
        # 按约束名分派:同事务还可能撞别名表
        # 唯一(store._integrity_conflict_code 既有分派),blanket 把
        # 条目竞态误报成「场景 ID 已存在」
        await db.rollback()
        code = scenario_store._integrity_conflict_code(e)
        if code == "scenario_id_exists":
            raise ImportRejected(
                "scenario_id_exists", 409,
                f"场景 ID {sid} 已存在") from e
        raise ImportRejected(
            code, 409,
            scenario_store._integrity_message(code, sid)) from e

    # ── 事务后:默认方案自愈 + 审计(T2:best-effort,不回滚业务)──
    from . import scheme_store
    await scheme_store.ensure_default_scheme(db, sid)
    await _write_audit(db, user=user, created_aliases=created_aliases,
                       entries_count={
                           eff_key[k]: len(v) for k, v in provider_by_key.items()
                           if by_key[k]["decision"] == "create" and v},
                       carry_scope=("project", target.id))
    # 时间线:导入也是「场景哪来的」一条来源(与手工新建的
    # scenario.created 同 kind,detail.source 区分)
    from . import activity as activity_svc
    await activity_svc.record(
        db, actor_id=user.id, kind="scenario.created",
        resource_type="scenario", resource_id=sid,
        detail={"name": row.name, "source": "import"})
    await db.refresh(row)
    report = await _auth_report(
        db, definition_from_payload(row.payload or {}), user_id=user.id,
        builtin=builtin, renames=renames)
    out = {"scenarioId": row.scenario_id, "idMode": id_mode, **report}
    if identity_warnings:
        out["identityWarnings"] = identity_warnings
    if identity_base_warnings:
        out["identityBaseWarnings"] = identity_base_warnings
    if service_warnings:
        out["serviceWarnings"] = service_warnings
    return out


async def carry_store_put(db, service_name: str, entries: dict, user, *,
                          project_id: int) -> None:
    from . import carry_store
    # H4(实现评审 S12):接管值落**目标项目层** —— 运行时合并只读公共层
    # 与场景所在项目层(carry_injection.build_carry_context 的 tier 序);
    # 个人层 ("user", uid) 已随决策 8 退役,全仓无读点,写进去 = 步骤体
    # 字面值已清、值在运行时丢失。层口径同项目层 carry 写面(明文
    # JSONB,项目成员可读):敏感路径在 _service_plan 已排除(P7-②),
    # 此处不另判。合并写(同 project_promotion):put_bindings 是整表
    # 替换,直写会连带删掉该键在项目层的其余行(createName 可落在
    # 服务档键上)—— 只覆盖接管路径。
    # 计划切片 5:接管字面值包值条目(union 贯通;store 对裸值也兼容,
    # 此处显式收口)
    scope = ("project", project_id)
    current = await carry_store.get_bindings(db, service_name, scope)
    entries = {k: {"value": v} for k, v in (entries or {}).items()}
    await carry_store.put_bindings(
        db, service_name, {**current, **entries},
        updated_by_id=user.id,
        updated_by_name=user.display_name or user.username,
        scope=scope)


async def _write_audit(db, *, user, created_aliases: list[str],
                       entries_count: dict[str, int],
                       carry_scope: tuple[str, int]) -> None:
    """审计后置(事务提交后写;P1 权限口径与既有别名/carry 路由一致)。"""
    from . import audit as audit_svc
    label = user.display_name or user.username
    for name in created_aliases:
        await audit_svc.record(
            db, actor_id=user.id, actor_name=label,
            action="alias.write", resource_type="alias",
            resource_id=name, resource_name=name,
            detail={"fn": "create", "source": "scenario_import"})
        if entries_count.get(name):
            await audit_svc.record(
                db, actor_id=user.id, actor_name=label,
                action="carry.write", resource_type="carry",
                resource_id=name, resource_name=name,
                detail={"service": name,
                        "source": "scenario_import",
                        # H4(实现评审 S12):接管值落项目层 —— 层标签与
                        # carry 写面路由同款(scope / scopeId)
                        "scope": carry_scope[0],
                        "scopeId": carry_scope[1]})


def _delete_path(node: Any, segs: list[str]) -> None:
    """按路径删除字面值节点(清除集专用;中间缺失 = 已无可清)。"""
    if not segs:
        return
    cur = node
    for s in segs[:-1]:
        if isinstance(cur, dict) and s in cur:
            cur = cur[s]
        else:
            return
    if isinstance(cur, dict):
        cur.pop(segs[-1], None)
