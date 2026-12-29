"""services/check_call.py — 令牌「检查调用」(页面稿 P13;第五步 5-2)。

只读:不执行、不登录预检、不新增外部调用配置对象。给界面三样东西:

① **该种类当前受支持的请求字段**(白名单)。标准调用(含 RAW)= ``RunRequest``
   的声明字段减去令牌面禁带清单(``routers.runs._INBOUND_FORBIDDEN_FIELDS``)、
   临时调用专属键(steps / release)与服务端写真的键;名字从模型与闸的清单
   推出来,这里只写说明 —— 模型加了字段、闸改了清单,白名单跟着变,不会各抄
   一份再漂。临时调用 = ``steps / release / execConfigId / clientRef /
   callbackPath``(显式声明;用例钉住它们都不在拒收清单里)。
② **脱敏示例**:按所选场景 / 方案 / 执行配置拼的请求体 —— 选了的是真值,
   没选的是占位符;没有任何凭证,令牌明文不在其中(界面拼 curl 时补占位符)。
   RAW 标明无方案、无组合、Carry 关闭。
③ **缺失范围**:选了场景时按这枚令牌的范围做一次预检(``routers.
   run_precheck.precheck_run`` 的令牌面,与发起同一道解析),回 可跑与否、
   原因(``blocking_reasons``)与范围缺项。临时调用没有预检面:只给 ① ②。

个人令牌与项目令牌同一个核心(两个路由各把各的门)。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..models.access_token import AccessToken
from ..models.user import User
from ..schemas.check_call import (
    CheckCallBlocking,
    CheckCallField,
    CheckCallIn,
    CheckCallOut,
)
from ..services.access_token import Principal

#: 三种都发到同一个端点;主机由界面按当前站点补
RUN_PATH = "/api/runs"

#: 标准调用(含 RAW)每个字段的一句说明 —— 键 = RunRequest 的对外字段名
_TOKEN_FIELD_DOCS: dict[str, tuple[str, str]] = {
    "scenarioId": (
        "string", "场景编号(sc-…);标准 / RAW 必带,与 steps 二选一"),
    "schemeId": (
        "string",
        '执行方案编号(rs-…);缺省 = 该场景的默认方案;RAW 写 "raw"'),
    "execConfigId": (
        "integer",
        ("显式选定执行配置:个人令牌可选本人个人行或场景所属项目的行;"
         "项目令牌只认令牌所属项目的行")),
    "execConfigMode": (
        '"project_default"',
        "明确跟随场景所属项目的默认行(压过方案固定);与 execConfigId 互斥"),
    "participantOverrides": (
        "[{key, service, identity}]",
        ("请求级的临时调整:这一次把哪位参与者换到哪个身份条目;仅本次,"
         "不落配置;令牌范围按调整后的最终身份比")),
    "runOptions.step_to": (
        "integer", "截断执行到第几步(0 起);runOptions 其余键对令牌不开放"),
    "expectedRevision": (
        "integer",
        ("方案版本(修订号),与 expectedSchemeUid 成对;不符 409 "
         "scheme_revision_conflict")),
    "expectedSchemeUid": ("string", "方案实体编号,与 expectedRevision 成对"),
    "expectedResourceVersion": (
        "string", "预检回传的资源版本;不符 409 run_resources_changed"),
    "params": (
        "object",
        "入站执行参数:键须命中场景 paramSlots,值 string | number | boolean"),
    "clientRef": ("string", "调用方自定义引用键,回调原样带回"),
    "callbackPath": ("string", "回调路径覆盖(只允许路径段;空 = 用令牌上的回调地址)"),
    "batchId": ("string", "批次归并键(纯归并,不参与分发)"),
    "reportDefinitionId": ("integer", "报告定义 id;缺省 = 默认报告"),
}
#: runOptions 在模型里是一个键;对令牌只开放其中的 step_to,清单里按内层键列
#: (内层键是模型上的名字 —— snake_case、无别名;清单与发起体同一个拼法,
#: 调用方照着拼不会被 422 拒,用例拿 RunOptions 对账)
_RUN_OPTIONS_WIRE = "runOptions"
_RUN_OPTIONS_OPEN = ("runOptions.step_to",)

#: 临时调用当前受支持的请求字段(显式声明;用例钉住它们都不在拒收清单里)
_ADHOC_FIELDS: tuple[str, ...] = ("steps", "release", "execConfigId",
                                  "clientRef", "callbackPath")
_ADHOC_FIELD_DOCS: dict[str, tuple[str, str]] = {
    "steps": (
        "[{endpoint, service, body?, strategy?, pathParams?}]",
        ("1～10 步;endpoint = plate 锚点(系统.资源.操作),service = 已登记的"
         "身份条目名;method / path / headers / 地址 / 凭证 / 版本由平台补")),
    "release": (
        '{"<系统>": "<线>#<修订>"}',
        "版本覆盖;不带则按身份条目所属环境的版本线取线内最新修订"),
    "execConfigId": (
        "integer",
        ("显式选定执行配置:个人令牌可选本人个人行(没有默认层);项目令牌"
         "只认令牌所属项目的行(不选 = 该项目的默认行)")),
    "clientRef": _TOKEN_FIELD_DOCS["clientRef"],
    "callbackPath": _TOKEN_FIELD_DOCS["callbackPath"],
}
#: 服务端写真的键(令牌面按方案写真值,调用方带了也被盖掉)
_SERVER_WRITTEN = frozenset({"schemeName"})
#: 令牌不在有效态:预检不看令牌状态(它判的是场景与范围),调用却会先在认证
#: 处吃 401 —— 结论恒为不可跑,原因的码就是那个 401 的码(与
#: ``access_token.authenticate`` 同一个:吊销与不存在同为 ``token_invalid``,
#: 防探测;``token_revoked`` 是写面 409 的码,真实调用吃不到)
_INACTIVE: dict[str, tuple[str, str]] = {
    "expired": ("token_expired", "已到期"),
    "invalidated": ("token_invalidated", "已失效"),
    "revoked": ("token_invalid", "已吊销"),
}


def _run_request_wire_names() -> list[str]:
    from ..schemas.scenario_composer import RunRequest

    return [(f.alias or name) for name, f in RunRequest.model_fields.items()]


def token_face_fields() -> list[str]:
    """标准调用(含 RAW)对令牌开放的字段名,顺序同模型声明。

    = RunRequest 的对外字段 − 令牌面禁带清单 − 临时调用专属键(steps /
    release)− 服务端写真的键;``runOptions`` 展开成对令牌开放的内层键(只有
    stepTo)。临时调用自己的拒收清单(``RECIPE_FIELDS``)这里**不减** ——
    batchId / reportDefinitionId 只对临时调用拒收,标准调用照常可带。"""
    from ..routers.runs import _INBOUND_FORBIDDEN_FIELDS

    drop = ({wire for _attr, wire in _INBOUND_FORBIDDEN_FIELDS}
            | _SERVER_WRITTEN | {"steps", "release"})
    out: list[str] = []
    for wire in _run_request_wire_names():
        if wire == _RUN_OPTIONS_WIRE:
            out.extend(_RUN_OPTIONS_OPEN)
        elif wire not in drop:
            out.append(wire)
    return out


def fields_for(kind: str) -> list[CheckCallField]:
    """该种类当前受支持的请求字段(白名单)。"""
    if kind == "adhoc":
        names, docs = list(_ADHOC_FIELDS), _ADHOC_FIELD_DOCS
    else:
        names, docs = token_face_fields(), _TOKEN_FIELD_DOCS
    out = []
    for name in names:
        typ, desc = docs[name]
        out.append(CheckCallField(
            name=name, type=typ, required=(name == "steps" if kind == "adhoc"
                                           else name == "scenarioId"),
            description=desc))
    return out


def example_body(kind: str, body: CheckCallIn) -> dict:
    """脱敏示例的请求体:选了的是真值,没选的是占位符。"""
    if kind == "adhoc":
        ex: dict[str, Any] = {"steps": [{
            "endpoint": "<系统>.<资源>.<操作>",
            "service": "<身份条目名>",
            "body": {"<字段>": "<值>"}}]}
        if body.execConfigId is not None:
            ex["execConfigId"] = body.execConfigId
        return ex
    ex = {"scenarioId": body.scenarioId or "<scenarioId>"}
    if kind == "raw":
        ex["schemeId"] = "raw"
    elif body.schemeId:
        ex["schemeId"] = body.schemeId
    elif not body.scenarioId:
        # 没选场景:整份都是占位模板,方案也留占位
        ex["schemeId"] = "<schemeId>"
    # 已选场景、用默认方案:**不带** schemeId —— 与发起体同一个拼法(缺省字段 =
    # 默认方案);带了字面量占位符提交会被 422 scheme_not_owned 拒(评审 P2)
    if body.execConfigId is not None:
        ex["execConfigId"] = body.execConfigId
    if body.execConfigMode is not None:
        ex["execConfigMode"] = body.execConfigMode
    if body.participantOverrides:
        ex["participantOverrides"] = [o.model_dump() for o in body.participantOverrides]
    if body.stepTo is not None:
        ex["runOptions"] = {"step_to": body.stepTo}
    return ex


def example_notes(kind: str, *, project_token: bool) -> list[str]:
    if kind == "adhoc":
        return [
            ("method / path / headers / 地址 / 凭证 / 版本全部由平台按 plate 定义、"
             "身份条目、环境版本线补;步骤里不能带。"),
            "身份条目与账户按令牌的池取用:"
            + ("项目令牌只在令牌所属项目的凭证池取用,不回落负责人的个人池;"
               if project_token else "个人令牌在你的个人凭证池取用;")
            + "取不到账户时 422 identity_missing,不发起。",
            "执行配置只认令牌的行"
            + ("(令牌所属项目的行;不选 = 该项目的默认行)。"
               if project_token else "(你本人的个人行;没有默认层)。"),
            ("临时调用不收 params / 数据集 / 注入 / 编排 / 方案,带 steps 时不能"
             "再带 scenarioId。"),
        ]
    notes = [
        "执行配方(服务绑定 / 数据集 / 注入)由服务端按方案读取,请求里不能带;"
        "凭证恒按令牌范围装载:"
        + ("项目令牌只用令牌所属项目的凭证池。" if project_token
           else "个人令牌用你的个人凭证池。"),
        "范围外的身份条目 / 凭证 → 403 resource_not_allowed,不发起。",
    ]
    if kind == "raw":
        notes.insert(0, ('schemeId="raw" 是零方案的裸配方:不取方案及其组合、'
                         "不带数据集,Carry 关闭(回包带 carrySkipped);不消费 params。"))
    elif kind == "standard":
        notes.insert(0, ("不写 schemeId = 该场景的默认方案;没有默认方案时按空配方"
                         "(基线执行)发起。"))
    return notes


async def check_call(db: AsyncSession, tok: AccessToken, body: CheckCallIn,
                     *, user: User) -> CheckCallOut:
    """核心一处(个人 / 项目令牌路由各把各的门之后调这里)。

    ``user`` = 发起检查的调用方(读权限由路由把门;这里只在令牌的问责主体
    查不到时兜底)—— 预检按令牌的问责主体做:池、可见性都是**这枚令牌发起
    时**的那一个,不是查它的人。
    闸序同真实调用:令牌不在有效态 → 结论恒为不可跑(码 = 认证处那个 401,
    对任何种类都在最前);此后临时调用未授予才 → 403 ``adhoc_not_granted``
    (与发起面同码同话,由 :class:`HTTPException` 抛出;这里只认位,不认
    令牌种类)。"""
    from fastapi import HTTPException

    from . import access_token as at

    kind = body.kind
    project_token = at.is_project_token(tok)
    out = CheckCallOut(
        kind=kind, path=RUN_PATH, tokenKind=tok.kind,
        allowAdhoc=bool(tok.allow_adhoc), fields=fields_for(kind),
        example=example_body(kind, body),
        notes=example_notes(kind, project_token=project_token))
    inactive = _INACTIVE.get(tok.status)
    if inactive is not None:
        code, label = inactive
        out.blocking.append(CheckCallBlocking(
            code=code, message=f"令牌{label}:调用会先在认证处得到 401 {code}"))
        out.runnable = False
        return out
    # 有效态才轮到授予位:真实调用的闸序是 认证 401 → 入口形状 → allow_adhoc 403
    if kind == "adhoc" and not tok.allow_adhoc:
        raise HTTPException(
            status_code=403,
            detail={"code": at.ERR_ADHOC_NOT_GRANTED,
                    "message": "该令牌未获授予临时调用(项目令牌须由项目管理员"
                               "在令牌管理里开启)"})
    if kind == "adhoc" or body.scenarioId is None:
        return out
    from ..routers.run_precheck import PrecheckItem, blocking_reasons, precheck_run
    from ..services.scenario_store import get_row as _scenario_row
    from ..services.scenario_store import steps_from_payload

    item = PrecheckItem(
        scenarioId=body.scenarioId,
        schemeId=("raw" if kind == "raw"
                  else (body.schemeId or "default")),
        execConfigId=body.execConfigId, execConfigMode=body.execConfigMode,
        participantOverrides=[o.model_dump() for o in body.participantOverrides]
        if body.participantOverrides else None)
    holder = await db.get(User, tok.principal_id)
    # 按这枚令牌的范围预检:令牌面(Principal 带令牌)与发起同一道解析、
    # 同一道区锁;查它的人是谁不影响结论
    principal = Principal(user=holder if holder is not None else user,
                          identity_mode=tok.kind, token=tok)
    result = (await precheck_run(principal, db, [item], None))[0]
    if result.found is False:
        out.precheck = result.model_dump(by_alias=True)
        out.runnable = False
        out.blocking = [CheckCallBlocking(
            code="scenario_not_found",
            message="场景不存在,或不在该令牌可见的范围内(项目令牌只能调用本项目内容)")]
        return out
    reasons = blocking_reasons(result, project_pool=project_token)
    out.precheck = result.model_dump(by_alias=True)
    # 截断步数的范围校验与派发共用一个判定(``run_dispatcher.step_to_problem``):
    # 派发在装配闸之前就查它,这里同样排在原因的最前(评审 P2:此前 stepTo=999
    # 检查通过,同一份提交被 409 step_to_out_of_range 拒)
    step_to_blocking = None
    if body.stepTo is not None:
        scen = await _scenario_row(db, body.scenarioId)
        step_to_blocking = _step_to_blocking(
            body.stepTo, len(steps_from_payload(scen.payload)) if scen else 0)
    out.runnable = result.scheme_valid and not reasons and step_to_blocking is None
    out.blocking = ([step_to_blocking] if step_to_blocking else []) + [
        CheckCallBlocking(code=code, message=msg) for code, msg in reasons]
    out.scopeMissing = list(result.scope_missing or [])
    return out


def _step_to_blocking(step_to: int, step_count: int) -> CheckCallBlocking | None:
    """截断步数越界 / 场景没有步骤 → 一条原因(码同派发面);合法 → None。"""
    from .run_dispatcher import step_to_problem
    problem = step_to_problem(step_to, step_count)
    if problem is None:
        return None
    code = problem[0]
    message = ("场景没有步骤,不能带截断步数(runOptions.step_to)" if code == "no_steps"
               else f"截断步数越界:step_to={step_to},场景共 {step_count} 步"
                    f"(可填 0..{step_count - 1})")
    return CheckCallBlocking(code=code, message=message)
