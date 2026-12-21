"""POST /api/run/precheck — 执行器批量预检(执行设计 §1.6)。

入参是 ``{scenarioId, schemeId}`` **对**的列表 — 要检的本来就不是用例,
是"这条用例配上这个方案能不能跑"。每条返回::

    {scenarioId, schemeId, found, schemeValid,
     deadDatasetIds, danglingEntryIds, unboundServices}

两个收益(设计 §1.6):失效判定有**服务端唯一实现**(前端不用再抄一份;
悬空判定复用 run_dispatcher.filter_injection_entries — 与 dispatch 跳过
逻辑同一份代码),以及队列 N 条不必各装配一次(每条装配是 4 个并行请求
+ 凭证池)。方案引用的数据集被删的正确说法是「这个方案跑不了,换一个
方案就能跑」— 判定绑定在「用例 × 方案」上,不是用例状态(§1.4)。

读侧口径:场景按 ``can_read_scenario_row`` 收紧(authz W6 起含引用 ——
被分享人本就可跑;不可读 = ``found:false``,不泄露存在性);预检不产生
任何执行副作用。
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import principal_or_user
from ..models import ComposerDataSet
from ..models.composer_scenario import ComposerScenario
from ..schemas.scenario_composer import ServiceBinding, require_scheme_version_pair
from ..services import run_dispatcher, scenario_store, scheme_store
from ..services.access_token import Principal
from ..services.exec_config import ExecConfigNotFound
from ..services.run_dispatcher import definition_from_payload
from ..services.run_materialize import referenced_services
from ..services.run_params import RAW_SCHEME_ID
from ._ownership import can_read_scenario_row

router = APIRouter(prefix="/run", tags=["runs"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
PrincipalIn = Annotated[Principal, Depends(principal_or_user)]

_MAX_BATCH = 20

#: 令牌面不得携带的预检入参(与派发面 runs._INBOUND_FORBIDDEN_FIELDS 的
#: 对应两项同义):属性名 → 对外字段名
_INBOUND_CONTEXT_FIELDS = (
    ("service_bindings", "serviceBindings"),
    ("credential_source", "credentialSource"),
)

# ── 预检硬门(redesign §8.5)────────────────────────
# 三条派发路径(UI/JWT、access token、webhook 定时)统一硬拦截:把
# 「告警不拦截」的缺项升级为派发前 409,错误时机从引擎步骤级报错前移。
# 判定与 ``_precheck_one`` 共享一套分类私有函数(本文件);唯一实现,
# 遵守 run_dispatcher「不开第二份」原则。

GATE_ENV_UNSPECIFIED = "env_unspecified"      # 标签不可解析(链全空)
GATE_ENV_MIXED = "env_mixed"                  # 多身份标签不一致(混拼)
GATE_ADDRESS_MISSING = "address_missing"      # 服务地址 ②③ 层双缺
GATE_LOGIN_MISSING = "login_missing"          # 账户可解但实例登录口缺
GATE_IDENTITY_MISSING = "identity_missing"    # 身份条目未登记/悬空
GATE_ACCOUNT_MISSING = "account_missing"      # 条目在、凭证池无账户
GATE_ACCOUNT_AMBIGUOUS = "account_ambiguous"  # 多候选账户无同标签唯一命中
# 决策 1 圈定即承诺(阶段 1):生效执行配置的圈定集非空 = 白名单生效,
# 换用后取用集 ⊄ 圈定集 → 硬拦(派发 409 / 定时 precheck_config 暂停)。
GATE_IDENTITY_NOT_CIRCLED = "identity_not_circled"

#: 凭证域码(定时路径暂停沿用 missing_credential —— 复活钩子自动恢复)
_GATE_CREDENTIAL_CODES = frozenset({
    GATE_IDENTITY_MISSING, GATE_ACCOUNT_MISSING,
    GATE_LOGIN_MISSING, GATE_ACCOUNT_AMBIGUOUS})


class PrecheckGateError(Exception):
    """硬门不通过(M3 §8.5)—— 派发路径映射 409 ``{code, message,
    ...detail}``;webhook 定时路径映射实例暂停(凭证域 missing_credential,
    其余 precheck_config)。detail 必带 标签名/服务/系统/身份 上下文。"""

    def __init__(self, code: str, message: str,
                 detail: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}


class PrecheckItem(BaseModel):
    """「这条用例 × 这个方案」预检入参(执行设计 §1.6)。"""

    model_config = ConfigDict(populate_by_name=True)

    scenario_id: str = Field(alias="scenarioId", min_length=3, max_length=128)
    scheme_id: str = Field(alias="schemeId", min_length=1, max_length=128)
    # §8.5:按该执行配置的口径预检(换用 slot_map 折进有效身份集合,
    # 与派发同一折叠);缺省 None = 项目默认行(同派发)。不可加载 =
    # 该条不可跑(``execConfigError``,码同派发面 404)。
    exec_config_id: "int | None" = Field(default=None, alias="execConfigId", ge=1)
    # 2026-12-15 第二轮评审 P1-03:右栏的临时换绑与凭证来源随预检下发,
    # 与派发请求同一份(执行器从队列条的同一出处取)—— 生效预览与派发
    # 认的是它们,此前预检只看方案原值。``serviceBindings`` 缺省 None =
    # 不带(按方案原值预检:场景集校验、令牌范围预检);给了就只认它,
    # ``{}`` 也是一份明确的不带,与派发「只认请求」同款。令牌面(令牌
    # 路径与 ``tokenId`` 范围预检)不得携带,与派发同码 422 拒收。
    service_bindings: dict[str, ServiceBinding] | None = Field(
        default=None, alias="serviceBindings")
    credential_source: Literal["personal", "project"] | None = Field(
        default=None, alias="credentialSource")
    # 方案版本校验(2026-12-16 第五份评审):调用方看到的方案 revision。
    # 带了就与库里的当前版本比,不一致 → contextError
    # {code: scheme_revision_conflict, expectedRevision, currentRevision},
    # 该条不可跑 —— 派发带同一个值时 409 同码。缺省 None = 不校验。
    expected_revision: int | None = Field(default=None, ge=1,
                                           alias="expectedRevision")
    # 与 expectedRevision 成对(版本 = 实体 + 修订),只带一样 422;实体不同
    # → contextError 另带 schemeRecreated=true。
    expected_scheme_uid: str | None = Field(
        default=None, alias="expectedSchemeUid", max_length=64)

    @model_validator(mode="after")
    def _expected_scheme_pair(self) -> PrecheckItem:
        require_scheme_version_pair(
            self.expected_revision, self.expected_scheme_uid)
        return self


class PrecheckResult(BaseModel):
    """单条预检结论。字段全部是「这条方案配置」的事实,不是用例状态。"""

    model_config = ConfigDict(populate_by_name=True)

    scenario_id: str = Field(alias="scenarioId")
    scheme_id: str = Field(alias="schemeId")
    # false = 场景不可读 / 不存在。此时其余字段无意义(不泄露存在性)。
    found: bool = True
    # 方案本体存在(方案被删 → 不可跑,前端提示去工作台重建)
    scheme_found: bool = Field(default=True, alias="schemeFound")
    # 以上任一不成立即 False — 「这个方案跑不了,换一个方案就能跑」。
    # 2026-12-16(第五份评审)起 = 「派发硬门会不会拒」:地址未落点、标签
    # 混拼 / 不可解析、所选凭证池缺槽或歧义、缺登录口、预检没完成同样
    # 阻断,清单只在 blocking_reasons 一处。
    scheme_valid: bool = Field(default=True, alias="schemeValid")
    # 方案引用但已删的数据集(换方案可解)
    dead_dataset_ids: list[str] = Field(default_factory=list, alias="deadDatasetIds")
    # dispatch 侧同口径判死的注入条目 id(执行时会被跳过)
    dangling_entry_ids: list[str] = Field(default_factory=list, alias="danglingEntryIds")
    # steps 引用了、但三层地址链皆缺的 service —— 阻断(派发 409
    # address_missing 同判)。「查表失败」不在这里,单列 checkError
    unbound_services: list[str] = Field(default_factory=list, alias="unboundServices")
    # webhook v4 §5.3:令牌范围缺项(按 §3.3 分类:未授权 / 已删除);
    # 令牌路径自动以当前令牌预检,JWT 可传 tokenId 预检自己可管理的令牌
    scope_missing: list[dict] = Field(default_factory=list, alias="scopeMissing")
    # S8 收口:身份条目在执行人**个人池**未装载(与派发 fail-fast 同源
    # pick_bindings 取用差集;空 = 全部可取用)。歧义单列(复核收口
    # 同引用多候选无同标签唯一命中,执行将 409
    # account_ambiguous —— 混标「缺失」误导排障)。
    # 按所选凭证池非空即阻断(2026-12-16 起:派发硬门在同一处拒)
    missing_auths: list[str] = Field(default_factory=list, alias="missingAuths")
    ambiguous_auths: list[str] = Field(default_factory=list, alias="ambiguousAuths")
    # 项目凭证池的缺槽清单(None = 不适用:场景不属普通项目 / 执行人非
    # 成员;非空时前端提示可切「项目凭证」或去补登记)
    project_missing_auths: "list[str] | None" = Field(
        default=None, alias="projectMissingAuths")
    project_ambiguous_auths: "list[str] | None" = Field(
        default=None, alias="projectAmbiguousAuths")
    # §1.4 env 必填收紧 → §8.5 语义改写:执行标签不可解析(条目标签 >
    # 项目默认 > 平台默认 均未命中)且场景用到身份条目 —— 条目无从解析,
    # missingAuths 全数罗列只是表象;单列信号点名根因(派发侧 409)
    env_unspecified: bool = Field(default=False, alias="envUnspecified")
    # §8.5 契约扩展(全部可选、旧字段兼容):
    # envContext = 本次标签 {environmentId, environmentSource}(链空 =
    # None);envMixed = 多身份标签不一致(混拼,派发 409);envWarnings =
    # 跨标签凭证提示(账户标签 ≠ 执行标签 —— 凭证解耦,不拦截,执行期
    # 401 自然暴露)
    env_context: "dict | None" = Field(default=None, alias="envContext")
    env_mixed: bool = Field(default=False, alias="envMixed")
    env_warnings: list[str] = Field(default_factory=list, alias="envWarnings")
    # §7.1 范围外目标(直连地址/内置认证/白名单外策略,只记录不拦截)
    out_of_scope_targets: list[dict] = Field(
        default_factory=list, alias="outOfScopeTargets")
    # authz W6 预检告警(N9/E2):内置凭证主规则生效后,被分享人经
    # 引用执行不再带走作者凭证 —— 三条件同时满足才列出(钉「不吵」):
    # ① 执行人 ≠ 场景属主;② 场景 config.users 非空;③ 这些用户
    # (别名)在执行人自己的认证会话里解析不到。值为解析不到的别名
    # 清单;空 = 无告警
    builtin_auth_shadowed: list[str] = Field(
        default_factory=list, alias="builtinAuthShadowed")
    # 决策 1 圈定即承诺(阶段 1):按 PrecheckItem.execConfigId 口径,
    # 换用后取用集 ⊄ 该配置圈定集 的差集(真拒在派发 409
    # identity_not_circled,故非空时 scheme_valid=False 与 scope_missing
    # 同读法);未按执行配置口径预检 = 空清单(派发默认行口径时再拦)
    not_circled: list[str] = Field(
        default_factory=list, alias="notCircled")
    # §20.3 统一装配闸(precheck 形态):blocked 方案在凭证解析**之前**
    # 返回结构化阻塞诊断(不进行凭证解析或实际请求,AC-45)。repairReason
    # 经 §20.3 授权投影;对外稳定错误码 scheme_repair_required。
    repair_blocked: bool = Field(default=False, alias="repairBlocked")
    repair_reason: "str | None" = Field(default=None, alias="repairReason")
    repair_code: "str | None" = Field(default=None, alias="repairCode")
    # §20.3:稳定错误码携带方案 revision(修复命令的 expected_revision 数据源)
    repair_revision: "int | None" = Field(default=None,
                                         alias="repairRevision")
    # 生效执行配置不可加载({code, message};派发面同一配置是 404,码同
    # ``exec_config_not_found``):非空即该条不可跑(scheme_valid=False),
    # 其余检查不进行 —— 派发在该处拒绝,按「无配置」继续预检会给出相反结论
    exec_config_error: dict | None = Field(default=None,
                                             alias="execConfigError")
    # 生效上下文不可用(2026-12-15 第二轮评审 P1-03):临时绑定的别名失效
    # (binding_alias_unknown / binding_alias_mismatch)、方案绑定的账户
    # 组合已不存在(identity_combo_missing)、选了项目凭证而执行人用不了
    # (credential_source_invalid)—— 码同派发面。非空即该条不可跑
    # (scheme_valid=False),其余检查不进行:派发在同一处拒绝。
    context_error: dict | None = Field(default=None, alias="contextError")
    # 预检没完成(2026-12-16 第五份评审):{code, message} —— 目前只有
    # ``address_lookup_failed``(部署地址查表失败)。非空即该条不可跑
    # (scheme_valid=False),其余检查不进行。与「地址确实缺失」
    # (unboundServices,阻断)分开报:查表失败不是用户的配置问题,不该
    # 引导去改本来正常的部署;重新预检即可。
    check_error: dict | None = Field(default=None, alias="checkError")
    # 登录口缺:账户可解,但所属「系统 × 标签」实例未配登录地址 —— 派发
    # 409 login_missing 的同一组 ``{alias, system, envId}``;按所选凭证池
    # 判。阻断(2026-12-16 起,此前只提示)。
    login_missing: list[dict] = Field(default_factory=list, alias="loginMissing")
    # 参与者待匹配(映射来源第一步,2026-12-17):步骤引用了场景声明的
    # 参与者标签,而所选取的执行配置行里没有它的映射 ——
    # ``[{key, display, service, label}]``。非空即该条不可跑,其余检查
    # 不进行(派发在同一处、硬门之前 409 participant_unmapped);缺口
    # 标签不再报成「条目未登记」。
    participant_gaps: list[dict] = Field(
        default_factory=list, alias="participantGaps")


@router.post("/precheck", response_model=list[PrecheckResult])
async def precheck_run(
    principal: PrincipalIn,
    db: DbSession,
    items: Annotated[list[PrecheckItem], Field(max_length=_MAX_BATCH)],
    token_id: Annotated[int | None, Query(alias="tokenId", ge=1)] = None,
) -> list[PrecheckResult]:
    """批量预检:队列 N 条一次发回判定面,逐条独立结论(一条 404 不连坐)。

    每条按派发同序解析生效执行配置(显式 > 项目默认;不可加载 = 该条
    不可跑,``execConfigError`` 带派发面同一错误码),换用与圈定随配置生效
    —— 省略配置 ID 与派发一样落到项目默认行。``schemeId="raw"`` 是零方案
    的裸配方,与执行同款不做方案/数据集判定,其余检查照常。

    webhook v4 §5.3:``tokenId`` 查询参数把每条方案按**该令牌的范围**做
    预检(缺项 + 范围外目标);令牌路径(``Authorization: Bearer gtk_``)
    不传即自动以当前令牌预检。JWT 只能预检自己可管理的令牌
    (``can_manage``;user 角色仅限自己的个人令牌)。"""
    from ..services import access_token as at_svc

    user = principal.user
    token = principal.token if principal.is_token else None
    if token is None and token_id is not None:
        from ..models.access_token import AccessToken
        token = await db.get(AccessToken, token_id)
        if token is None or not at_svc.can_manage(user, token):
            token = None      # 不可管理 = 当作没传(不带范围预检,不 404 连坐;
                              # §5.3:JWT 只能预检自己可管理的令牌)
    # 令牌面拒收入站的生效上下文(与派发面 _reject_inbound_recipe 同码):
    # 令牌执行时绑定由服务端按方案读取、凭证恒走令牌范围,预检若认了
    # 请求里的临时绑定 / 凭证来源,结论就不是令牌发起会得到的那一个。
    if token is not None:
        for item in items:
            offenders = [label for attr, label in _INBOUND_CONTEXT_FIELDS
                         if getattr(item, attr) is not None]
            if offenders:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "inbound_field_not_allowed",
                        "message": ("令牌调用不能携带执行配方,以下字段由服务端按"
                                    "运行方案读取: " + "、".join(offenders)),
                        "fields": offenders,
                    })
    out: list[PrecheckResult] = []
    for item in items:
        scen_row = await scenario_store.get_row(db, item.scenario_id)
        # authz W6:读闸升为 ref-aware(can_read_scenario_row)—— 引用
        # 被分享人本就可跑(§7.6),预检的 found 与内置凭证告警都应
        # 服务到他们;纯判会把 ref 读者当「不存在」。
        # M2b Q2:项目令牌区锁(调用面令牌;JWT 按 tokenId 预检不受锁)
        locked = (principal.is_token
                  and at_svc.zone_locked_out(principal, getattr(
                      scen_row, "project_id", None)))
        if scen_row is None or locked or not await can_read_scenario_row(
                db, user, scen_row):
            out.append(PrecheckResult(
                scenario_id=item.scenario_id, scheme_id=item.scheme_id, found=False,
                scheme_found=False, scheme_valid=False,
            ))
            continue
        one = await _precheck_one(
            db, scen_row, item, token=token,
            user_id=user.id if user is not None else None,
            user=user, resolve_exec_cfg=True)
        # 评审二轮 P1-2(AC-45 口径):blocked 装配闸先行 —— 辅助的内置
        # 凭证告警会 resolve_exec_auths 解密执行人身份,repair_blocked 时
        # 一并跳过,凭证调用数为零
        if not one.repair_blocked and one.exec_config_error is None:
            one.builtin_auth_shadowed = await builtin_auth_shadowed(
                user.id if user is not None else None, scen_row)
        out.append(one)
    return out


def _unrunnable(item: PrecheckItem, **fields: Any) -> PrecheckResult:
    """「这条跑不了」的最小结论(scheme_valid=False + 指定字段):生效
    配置 / 上下文不可加载时用 —— 其余检查不进行,派发在同一处拒绝。"""
    bad = PrecheckResult(scenario_id=item.scenario_id,
                         scheme_id=item.scheme_id, **fields)
    bad.scheme_valid = False
    return bad


def _declared(auth_aliases: list[str], slot_map: dict | None,
              taken: set[str]) -> list[str]:
    """取用名集合 → 声明名清单(报告键回声明名;折叠与派发漏斗同口径)。"""
    lookup = slot_map or {}
    return sorted(a for a in set(auth_aliases) if lookup.get(a, a) in taken)


def blocking_reasons(result: PrecheckResult, *,
                     project_pool: bool = False) -> list[tuple[str, str]]:
    """这条为什么不可跑 —— ``[(码, 中文短语)]``,可跑 = 空清单。

    「预检通过 ⇔ 派发硬门会放行」的单一出处(2026-12-16 第五份评审):
    ``_precheck_one`` 末尾由它定 ``scheme_valid``;场景集离线校验复用
    ``_precheck_one``,把短语写进条目(执行器预检行按字段自己渲染,不用
    它)。次序 = 结论里排查的先后:生效配置 / 上下文 → 环境 → 方案引用
    → 地址 → 凭证池。``project_pool`` = 按项目凭证池判缺槽(选了项目
    凭证),否则按个人池;登录口清单本来就是按所选池报的。"""
    out: list[tuple[str, str]] = []
    if result.repair_blocked:
        out.append((result.repair_code or "scheme_repair_required",
                    result.repair_reason or "方案待修复"))
    for code, err in (("exec_config_error", result.exec_config_error),
                      ("context_error", result.context_error),
                      ("check_error", result.check_error)):
        if err:
            out.append((str(err.get("code") or code),
                        str(err.get("message") or "预检没完成")))
    if result.env_mixed:
        out.append(("env_mixed", "身份标签混拼(先统一标签)"))
    if result.participant_gaps:
        out.append(("participant_unmapped", "参与者待匹配 "
                    + str([g.get("label") for g in result.participant_gaps])
                    + "(到执行配置里为「参与者 × 服务」指定条目)"))
    if result.not_circled:
        out.append(("identity_not_circled", f"未圈定身份 {result.not_circled}"))
    if result.dead_dataset_ids:
        out.append(("dead_dataset", f"失效数据集 {result.dead_dataset_ids}"))
    if result.dangling_entry_ids:
        out.append(("dangling_entry", f"悬空注入 {result.dangling_entry_ids}"))
    if result.env_unspecified:
        out.append(("env_unspecified", "标签不可解析(先建默认环境或给条目标签)"))
    if result.unbound_services:
        out.append(("address_missing", f"服务未落点 {result.unbound_services}"))
    if result.scope_missing:
        out.append(("token_scope_missing",
                    f"令牌范围缺项 {[m.get('name') for m in result.scope_missing]}"))
    missing = (result.project_missing_auths if project_pool
               else result.missing_auths) or []
    ambiguous = (result.project_ambiguous_auths if project_pool
                 else result.ambiguous_auths) or []
    if missing:
        out.append(("account_missing", f"凭证池缺 {missing}"))
    if ambiguous:
        out.append(("account_ambiguous", f"账户歧义 {ambiguous}"))
    if result.login_missing:
        out.append(("login_missing",
                    f"缺登录口 {[m.get('alias') for m in result.login_missing]}"))
    return out


def _token_faces_of(definition: dict) -> set[str]:
    """登录态面的身份名集(硬门与预检共用同一份):token 裸引 / call.user
    引用的条目才要求实例配了登录口 —— 静态令牌形态(纯字段面引用,
    引擎 PreToken)是合法配置,不硬拦。setup/teardown 条目一并扫描。"""
    from ..services.auth_ref_scan import scan_token_faces
    from ..services.service_aliases import setup_teardown_nodes
    return scan_token_faces(
        [*(definition.get("steps") or []),
         *setup_teardown_nodes(definition)])


async def builtin_auth_shadowed(executor_id: int | None,
                                scen_row) -> list[str]:
    """authz W6 预检告警(N9/E2):三条件同时满足才告警(防噪)。

    ① 执行人 ≠ 场景属主(内置凭证主规则生效面);② 场景 config.users
    非空;③ 这些用户(别名)在执行人自己的认证会话里解析不到 —— 主规则
    已把作者凭证当空,执行人自己又没有,跑起来必在认证段失败,提前说
    清。任一不满足 = 空清单。单场景预检与 suite 预检(validate)共用。
    """
    from ..core import db as _dbm
    from ..services import run_prepare as _rp

    if (executor_id is None or scen_row.owner_id is None
            or executor_id == scen_row.owner_id):
        return []                       # ① 不满足(含令牌匿名面兜底)
    users = _rp.built_in_user_aliases(scen_row.payload)
    if not users:
        return []                       # ② 不满足
    # 只收会话工厂(N1-6):开独立短会话做快照读,不与请求会话混。
    # §8.3:取用不校验标签 —— 无环境位
    resolved = await _rp.resolve_exec_auths(
        _dbm.SessionLocal, executor_id, sorted(users))
    return sorted(set(users) - {a.alias for a in resolved})   # ③


async def _precheck_one(
    db: AsyncSession, scen: ComposerScenario, item: PrecheckItem,
    *, token: "Any | None" = None, user_id: int | None = None,
    user: "Any | None" = None,
    resolve_exec_cfg: bool = False,
) -> PrecheckResult:
    """一条「用例 × 方案」的预检结论。

    ``resolve_exec_cfg``:批量预检端点传 True —— 按派发同序解析生效执行
    配置(显式 > 项目默认),换用与圈定随配置生效;场景集校验不传(逐
    单元派发不吃换用与圈定,见 graph_dispatch)。

    检查按派发的先后排:方案本体与版本 → 生效执行上下文 → 数据集与
    注入条目 → 环境 → 凭证来源 → 圈定 → 地址 → 凭证池分类 → 令牌范围。
    哪一段定论了就直接返回,后面的检查不再进行;细则在各自的私有函数里。"""
    result = PrecheckResult(scenario_id=item.scenario_id, scheme_id=item.scheme_id)
    raw_payload = scen.payload or {}
    definition = definition_from_payload(raw_payload)

    scheme, payload, early = await _load_scheme_for_precheck(
        db, result, scen, item, user=user)
    if early is not None:
        return early
    selection = payload.get("dataSetSelection") or []
    entry_ids = payload.get("injectionEntryIds") or []

    ctx, early = await _resolve_context_for_precheck(
        db, scen, item, scheme=scheme, payload=payload, user_id=user_id,
        resolve_exec_cfg=resolve_exec_cfg)
    if early is not None:
        return early
    bindings, slot_map, circled = ctx.bindings, ctx.slot_map, ctx.circled

    # ── 数据集存在性(方案引用 × 本场景名下)─────────────────────
    ds_ids = sorted({s.get("datasetId") for s in selection
                     if isinstance(s, dict) and s.get("datasetId")})
    if ds_ids:
        rows = (await db.execute(
            select(ComposerDataSet.dataset_id).where(
                ComposerDataSet.scenario_id == scen.scenario_id,
                ComposerDataSet.dataset_id.in_(ds_ids),
            )
        )).scalars().all()
        result.dead_dataset_ids = sorted(set(ds_ids) - set(rows))

    # ── 注入条目悬空判定(dispatch 唯一实现)──────────────────────
    _, dangling, _degraded = await run_dispatcher.filter_injection_entries(
        raw_payload, [str(e) for e in entry_ids]
    )
    result.dangling_entry_ids = dangling

    # ── 环境:标签 = 有效身份标签 > 项目默认 > 平台默认,上下文里已经
    # 解析过一次。混拼 = 阻断(与派发硬门 409 env_mixed 同判):地址无从
    # 选、凭证池也定不下来,后面的检查没有意义,直接返回并优先提示环境
    # 冲突。
    auth_aliases, folded = ctx.auth_aliases, ctx.folded
    from ..services.env_chain import env_mixed_message
    env, env_mixed = ctx.env, ctx.env is None
    if env_mixed:
        result.env_mixed = True
        result.env_warnings.append(env_mixed_message(ctx.env_mixed))
        result.scheme_valid = False
        return result
    if env is not None and env.env_id is not None:
        result.env_context = env.snapshot()

    # ── 凭证来源不可用:派发 409 credential_source_invalid(先于圈定,与
    # 派发漏斗同序:凭证池裁决在预检硬门之前)────────────────────────
    if ctx.credential_source_invalid:
        result.scheme_valid = False
        result.context_error = {
            "code": "credential_source_invalid",
            "message": "项目凭证只能用于你所在普通项目的场景"}
        return result

    # ── 圈定即承诺:换用后取用集 ⊄ 圈定集 → notCircled 差集(真拒在派发
    # 409 identity_not_circled);未按执行配置口径预检 = 空清单。
    if auth_aliases and circled:
        result.not_circled = sorted(set(folded) - set(circled))
        if result.not_circled:
            result.scheme_valid = False

    # ── 未落点的服务引用(steps 引用 × 三层地址链皆缺)—— 阻断(与派发
    # 硬门 409 address_missing 同判)。查表失败不算「缺」:那是预检没
    # 完成,单列 checkError。
    try:
        result.unbound_services = await _gate_unbound_services(
            db, definition=definition, env=env, strict=True)
    except AddressLookupFailed:
        logger.warning("run_precheck: 别名基址查表失败,预检未完成(checkError)")
        return _unrunnable(item, check_error={
            "code": "address_lookup_failed",
            "message": "部署地址查询失败,预检没有完成;稍后重新预检"})

    # ── 凭证缺槽(个人池差集 + 项目池差集):按所选凭证池判 ─────────
    personal, project = await _classify_credential_pools(
        db, result, scen=scen, user_id=user_id, definition=definition,
        auth_aliases=auth_aliases, slot_map=slot_map, env=env,
        env_mixed=env_mixed)
    _apply_login_signals(
        result, chosen=(project if ctx.cred_project_id is not None else personal),
        env=env)

    # ── 令牌范围预检(缺项分类 + 范围外目标)─────────────────────────
    if token is not None:
        await _apply_token_scope(
            db, result, token=token, scen=scen, definition=definition,
            bindings=bindings, slot_map=slot_map)

    # ── 可跑与否 = 派发硬门会不会拒,清单在 blocking_reasons 一处 ────
    result.scheme_valid = result.scheme_valid and not blocking_reasons(
        result, project_pool=ctx.cred_project_id is not None)
    return result


async def _load_scheme_for_precheck(
    db: AsyncSession, result: PrecheckResult, scen: ComposerScenario,
    item: PrecheckItem, *, user: "Any | None",
) -> tuple[Any | None, dict[str, Any], PrecheckResult | None]:
    """方案本体 → 待修复闸 → 版本校验 → 规整后的方案载荷。

    返回 ``(scheme, payload, early)``:``early`` 非空表示这一条已经定论
    (方案不存在 / 待修复 / 版本对不上),调用方原样返回它。raw 保留字:
    ``scheme`` 为空,``payload`` 是零方案的裸配方(派发同款)—— 不取方案
    与组合绑定,无数据集与注入条目;身份 / 凭证 / 标签 / 圈定的检查照常。"""
    if item.scheme_id == RAW_SCHEME_ID:
        scheme_store.check_scheme_version(
            None, item.expected_revision, item.expected_scheme_uid)
        return None, scheme_store.normalized(None), None
    scheme = None
    try:
        scheme = await scheme_store.get_row(
            db, scen.scenario_id, item.scheme_id)
    except KeyError:
        result.scheme_found = False
        result.scheme_valid = False
        return None, {}, result

    # 待修复闸先于一切数据集 / 身份 / 凭证 / 地址解析:blocked 方案在
    # 凭证解析前返回授权投影,凭证调用数为零
    if scheme.repair_status == "blocked":
        result.scheme_valid = False
        result.repair_blocked = True
        result.repair_code = "scheme_repair_required"
        result.repair_revision = scheme.revision
        if user is not None:
            from ..services import scheme_repair
            result.repair_reason = await scheme_repair.projected_reason(
                db, user, scheme)
        else:
            from ..services.scheme_repair import GENERIC_PROJECTION
            result.repair_reason = GENERIC_PROJECTION
        return None, {}, result

    # 版本校验:带了 expectedRevision 与 expectedSchemeUid 就与刚取到的
    # 这一行比(实体 + 修订;校验与后面的装配消费同一份记录)。与派发同码
    # scheme_revision_conflict、同先后(待修复闸之后);实体不同另带
    # schemeRecreated。
    try:
        scheme_store.check_scheme_version(
            scheme, item.expected_revision, item.expected_scheme_uid)
    except scheme_store.SchemeRevisionConflict as e:
        return None, {}, _unrunnable(item, context_error={
            "code": "scheme_revision_conflict", "message": str(e),
            "expectedRevision": e.expected, "currentRevision": e.actual,
            **({"schemeRecreated": True} if e.recreated else {})})
    return scheme, scheme_store.normalized(scheme.payload), None


async def _resolve_context_for_precheck(
    db: AsyncSession, scen: ComposerScenario, item: PrecheckItem, *,
    scheme: Any | None, payload: dict[str, Any], user_id: int | None,
    resolve_exec_cfg: bool,
) -> tuple[Any | None, PrecheckResult | None]:
    """生效执行上下文(execution_context 单源):绑定 / 换用 / 圈定 / 标签 /
    凭证池与派发、生效预览取的是同一份,「先方案与组合绑定、再取配置、
    再按有效绑定算换用、再解标签」的顺序只在那里写一遍。请求带了临时
    绑定就只认它(与派发同款),不带按方案原值(组合垫底 —— 缺身份 / 环境
    判定按生效绑定算,不把组合条目误报成 identity_missing)。

    返回 ``(ctx, early)``。配置不可加载按「配置」报(execConfigError),
    不按「无配置」口径继续 —— 否则对派发必拒的条目给出可跑结论;别名
    失效 / 组合缺失 / 参与者撞名、绑定失效、缺口都是派发会拒的,
    ``early`` 里带同一个码,其余检查不进行。"""
    from ..schemas.scenario_composer import scrub_retired_bindings
    from ..services.execution_context import (
        ComboMissing,
        ParticipantBindingStale,
        ParticipantLabelClash,
        resolve_effective_context,
    )
    from ..services.service_aliases import BindingAliasInvalid
    request_bindings = (
        {k: b.model_dump(by_alias=True)
         for k, b in item.service_bindings.items()}
        if item.service_bindings is not None else None)
    try:
        ctx = await resolve_effective_context(
            db, user_id=user_id, scenario_payload=scen.payload or {},
            project_id=scen.project_id, scheme=scheme,
            base_bindings=(scrub_retired_bindings(payload.get("serviceBindings"))
                           if scheme is not None else None),
            request_bindings=request_bindings,
            exec_config_id=item.exec_config_id,
            load_exec_config=resolve_exec_cfg,
            credential_source=item.credential_source)
    except ExecConfigNotFound as e:
        return None, _unrunnable(item, exec_config_error={
            "code": "exec_config_not_found", "message": str(e)})
    except BindingAliasInvalid as e:
        return None, _unrunnable(item, context_error={
            "code": e.code, "message": e.message,
            "service": e.service, "alias": e.alias})
    except ComboMissing as e:
        return None, _unrunnable(item, context_error={
            "code": "identity_combo_missing", "message": str(e),
            "comboId": e.combo_id})
    except ParticipantLabelClash as e:
        # 声明的参与者标签与登记的身份条目同名:派发与生效预览 409 同码
        return None, _unrunnable(item, context_error={
            "code": "participant_label_conflict", "message": str(e),
            "labels": e.labels})
    except ParticipantBindingStale as e:
        # 映射到的条目已不存在 / 已改挂到别的服务:派发、生效预览与令牌面
        # 409 同码
        return None, _unrunnable(item, context_error={
            "code": "participant_binding_stale", "message": str(e),
            "bindings": e.items})
    # 步骤引用了参与者标签、所选取的执行配置行里没有映射:派发在解析
    # 上下文之后、硬门之前 409 participant_unmapped,这里同位判未过
    # (缺口标签不再报成「条目未登记」)
    if ctx.participant_gaps:
        return None, _unrunnable(item, participant_gaps=list(ctx.participant_gaps))
    return ctx, None


async def _classify_credential_pools(
    db: AsyncSession, result: PrecheckResult, *, scen: ComposerScenario,
    user_id: int | None, definition: dict, auth_aliases: list[str],
    slot_map: Any, env: Any | None, env_mixed: bool,
) -> tuple[dict | None, dict | None]:
    """凭证缺槽分类(个人池 / 项目池),与派发硬门同一个函数
    (``_gate_classify_identities``):条目未登记 / 账户缺 / 账户歧义 /
    登录口缺 / 跨标签一次算清。按所选凭证池判,缺槽与登录口缺都阻断 ——
    派发硬门本来就在同一处拒。结果写进 ``result``;返回 ``(个人池分类,
    项目池分类)``,没有身份引用时都是 None。"""
    if not auth_aliases:
        return None, None
    if env is None or env.env_id is None:
        result.env_unspecified = not env_mixed
    # 取用按换用后条目判(与派发漏斗同折叠;报告键回声明名)。
    # 登录口判定与硬门同一份登录态面(_token_faces_of)。
    faces = _token_faces_of(definition)
    personal = await _gate_classify_identities(
        db, auth_aliases=auth_aliases, user_id=user_id,
        slot_map=slot_map, login_required=faces)
    result.missing_auths = _declared(
        auth_aliases, slot_map,
        set(personal["identity_missing"]) | set(personal["account_missing"]))
    result.ambiguous_auths = _declared(
        auth_aliases, slot_map, set(personal["account_ambiguous"]))
    from ..services.zone import can_use_project_credentials
    if user_id is not None and await can_use_project_credentials(
            db, user_id, scen.project_id):
        project = await _gate_classify_identities(
            db, auth_aliases=auth_aliases, user_id=user_id,
            cred_project_id=scen.project_id,
            slot_map=slot_map, login_required=faces)
        result.project_missing_auths = _declared(
            auth_aliases, slot_map,
            set(project["identity_missing"]) | set(project["account_missing"]))
        result.project_ambiguous_auths = _declared(
            auth_aliases, slot_map, set(project["account_ambiguous"]))
        return personal, project
    return personal, None


def _apply_login_signals(result: PrecheckResult, *, chosen: dict | None,
                         env: Any | None) -> None:
    """登录口缺与跨标签提示按所选凭证池报(选了项目凭证就报项目池的;
    此前恒按个人池)。跨标签只是提示,不拦截;只提示真的跨标签的
    (账户标签 ≠ 执行标签)。"""
    if chosen is None:
        return
    result.login_missing = chosen["login_missing"]
    if env is not None and env.env_id is not None:
        result.env_warnings.extend(
            f"身份 {w['alias']} 的账户标签 #{w['accountEnvId']} 与执行标签"
            f" #{env.env_id} 不同(凭证解耦,不拦截;执行期 401 自然暴露)"
            for w in chosen["cross_tag"]
            if w["accountEnvId"] != env.env_id)


async def _apply_token_scope(
    db: AsyncSession, result: PrecheckResult, *, token: Any,
    scen: ComposerScenario, definition: dict, bindings: Any, slot_map: Any,
) -> None:
    """令牌范围预检(缺项分类 + 范围外目标):先折成最终身份再比对(执行
    配置换用 ∪ 参与者映射,与执行面令牌分支同一份换算表;缺口与撞名在
    上下文那一段已经判未过,到这里映射是齐的)。"""
    from ..services import access_token as at_svc
    used = await at_svc.used_sets_for_definition(
        db, definition, bindings, project_id=scen.project_id, lookup=slot_map)
    missing = await at_svc.check_scope(db, token, token.principal_id, used)
    if missing:
        result.scope_missing = [
            {"kind": m.kind, "name": m.name, "deleted": m.deleted}
            for m in missing]
        result.scheme_valid = False
    result.out_of_scope_targets = used.out_of_scope["targets"]


# ── M3 §8.5 共用分类私有函数(硬门与 _precheck_one 同一套判定)────


class AddressLookupFailed(Exception):
    """部署地址查表失败 —— 预检面用它把「查询异常」与「地址确实缺失」
    分开(2026-12-16 第五份评审)。派发硬门不用:那边保守地按缺失拒绝。"""


async def _gate_unbound_services(
    db: AsyncSession, *, definition: dict, env,
    strict: bool = False,
) -> list[str]:
    """未落点的服务引用(steps 引用 × 地址链皆缺)—— 与执行期地址链
    同口径:③ 标签部署地址 > ④ 缺口引擎报错(① 绑定 url 随 S6 退役;
    ② authored 声明随架构终态 2026-11-21 退役,场景不持有地址)。
    落点判定共用 ``run_materialize.service_url_resolved``(物化
    ``_apply_services`` 同一实现,规则不第二份重写);③ 层按需查询
    (不整表拉)。混拼/无标签时不给 ③(地址无从选,宁可多报缺)。
    ``strict`` = 查表失败抛 ``AddressLookupFailed`` 而不是按未解析多报
    (预检面 True:查询异常单列;派发硬门 False:保守拒绝)。"""
    from ..services.run_materialize import service_url_resolved

    steps = definition.get("steps") or []
    candidates = [
        svc for svc in referenced_services(steps)
        if not service_url_resolved(svc, alias_base_urls={})
    ]
    if candidates and env is not None and env.env_id is not None:
        try:
            from ..services import service_aliases
            alias_urls = await service_aliases.base_urls_for(
                db, candidates, env=env)
        except Exception as e:  # 下面原样抛出(BLE001 不记):预检报未完成
            if strict:
                raise AddressLookupFailed from e
            logger.warning("run_precheck: 别名基址查表失败,按未解析保守多报:{}", e)
            alias_urls = {}
        candidates = [s for s in candidates if not service_url_resolved(
            s, alias_base_urls=alias_urls)]
    return candidates


async def _gate_classify_identities(
    db: AsyncSession, *, auth_aliases, user_id,
    cred_project_id: "int | None" = None,
    slot_map: "dict[str, str] | None" = None,
    login_required: "set[str] | None" = None,
) -> dict:
    """身份/账户/登录口分类(§8.3 + §8.5;_precheck_one 与硬门共用)。

    ``slot_map`` = 执行配置换用(取用名换算后分类,与派发同一折叠);
    池口径:``cred_project_id`` 非空 = 项目池。``login_required`` =
    引用登录态面的身份名集(auth_ref_scan.scan_token_faces;None =
    不做登录口判定)。返回:

    * ``identity_missing``:条目未登记/悬空(表里查无此名);
    * ``account_missing``:条目在、凭证池取用落空(无 ref 命中行);
    * ``account_ambiguous``:多候选且无同标签唯一命中(§8.3);
    * ``login_missing``:``{alias, system, envId}`` —— 登录态面身份的
      账户可解但 (system, 账户标签) 实例登录口缺(§4.3 口径:缺席
      明确报);**纯字段面(静态令牌形态)不在内** —— 引擎 PreToken
      (password 即 token)是合法配置,不硬拦;
    * ``cross_tag``:``{alias, accountEnvId}`` —— 可解账户的标签
      (调用方对比执行标签后生成「凭证解耦」提示,不拦截)。
    """
    from ..models.service_identity import ServiceIdentity
    from ..models.system_env_instance import SystemEnvInstance
    from ..services.run_prepare import _resolve_identities
    from ..services.service_aliases import fold_slot_names

    out: dict = {"identity_missing": [], "account_missing": [],
                 "account_ambiguous": [], "login_missing": [],
                 "cross_tag": []}
    lookup = slot_map or {}
    folded = fold_slot_names(auth_aliases, slot_map)
    if not folded:
        return out
    picked, miss, amb = await _resolve_identities(
        db, user_id, folded, cred_project_id=cred_project_id)
    out["account_ambiguous"] = sorted(amb)
    # 缺失拆分:条目不存在 → identity_missing;条目在、取用落空 → account_missing
    if miss:
        known = set((await db.execute(
            select(ServiceIdentity.alias_name).where(
                ServiceIdentity.alias_name.in_(sorted(set(miss)))))).scalars())
        out["identity_missing"] = sorted(set(miss) - known)
        out["account_missing"] = sorted(set(miss) & known)
    if picked:
        _need_login = ({lookup.get(n, n) for n in (login_required or ())}
                       if login_required is not None else set(picked))
        inst_rows = (await db.execute(
            select(SystemEnvInstance.system, SystemEnvInstance.env_id,
                   SystemEnvInstance.login_url).where(
                SystemEnvInstance.system.in_(
                    {p.system for p in picked.values()})))).all()
        have = {(s, e): (u or "") for s, e, u in inst_rows}
        for name in sorted(picked):
            p = picked[name]
            if (name in _need_login
                    and not have.get((p.system, p.env_id))):
                out["login_missing"].append(
                    {"alias": name, "system": p.system, "envId": p.env_id})
            out["cross_tag"].append({"alias": name, "accountEnvId": p.env_id})
    return out


async def precheck_hard_gate(
    db: AsyncSession, *, project_id, definition: dict, user_id,
    bindings: "dict | None" = None,
    auth_aliases: "list[str] | None" = None,
    slot_map: "dict[str, str] | None" = None,
    cred_project_id: "int | None" = None,
    env=None,
    circled: "frozenset[str] | set[str] | None" = None,
) -> dict:
    """§8.5 预检硬门(三路径共用唯一实现;run_dispatcher「不开第二份」
    原则):UI/JWT、access token 经派发漏斗,webhook 定时路径在
    integration_runner 装载前。

    标签一次解析(``env`` 传入即复用 —— 派发侧已解析过,不二次解析);
    有效身份 = 绑定 + 执行配置换用(slot_map)后的取用集合。**硬拦截**
    (``PrecheckGateError`` → 派发 409 / 定时暂停):标签不可解析、混拼、
    身份/账户缺失、账户歧义、登录口缺、地址双缺。**提示不拦截**:
    跨标签凭证(envWarnings)、``out_of_scope_targets`` 只记录、
    ``scope_missing`` 仍置 ``scheme_valid=False``(真拒在 403 范围闸)、
    suites validate 保持 warn 聚合语义(离线校验面,HTTP 恒 200)。

    返回分类明细(预检端点填契约字段消费):``authAliases`` / ``env`` /
    ``unbound`` / ``identity_missing`` / ``account_missing`` /
    ``account_ambiguous`` / ``login_missing`` / ``cross_tag``。
    """
    from ..services import service_aliases as _sa

    if auth_aliases is None:   # 调用方已扫过(派发漏斗)即直传,不二扫
        auth_aliases = await _sa.exec_auth_aliases_of_definition(
            db, definition, bindings)
    folded = _sa.fold_slot_names(auth_aliases, slot_map)
    # ① 标签(悬空名不参与判定,§8.2 —— 其根因在 ② identity_missing)
    if env is None:
        from ..services.env_chain import EnvMixed, resolve_execution_tag
        try:
            env = await resolve_execution_tag(
                db, identity_names=folded, project_id=project_id)
        except EnvMixed as e:
            raise PrecheckGateError(GATE_ENV_MIXED, str(e),
                                    {"identities": e.entries}) from None
    # ② 身份/账户/登录口(先于 env_unspecified:悬空条目的根因是
    # 「条目未登记」而不是「标签不可解析」,错误码不给表象)。登录口
    # 判定收窄到登录态面(token 裸引/call.user)—— 静态令牌形态
    # (纯字段面引用,引擎 PreToken)是合法配置,不硬拦。
    cls = await _gate_classify_identities(
        db, auth_aliases=auth_aliases, user_id=user_id,
        cred_project_id=cred_project_id, slot_map=slot_map,
        # 登录态面与预检软面同一份(_token_faces_of):setup/teardown
        # 条目并入扫描 —— 其 params 可含 ${auth.*} 裸引(经
        # setup_teardown_nodes 进 auth_aliases,却漏在 steps-only 的
        # login_required 外),登录口缺失预检绿、运行期才暴露(引擎
        # 静态令牌降级步骤级 401)。
        login_required=_token_faces_of(definition))
    if cls["identity_missing"]:
        raise PrecheckGateError(
            GATE_IDENTITY_MISSING,
            "以下身份条目未登记或已悬空,请先在服务注册页登记: "
            + "、".join(cls["identity_missing"]),
            {"aliases": cls["identity_missing"]})
    if folded and (env is None or env.env_id is None):
        raise PrecheckGateError(
            GATE_ENV_UNSPECIFIED,
            "执行标签不可解析:场景用到身份条目,但 条目标签 > 项目默认"
            " > 平台默认 均未命中 —— 请为条目设置标签,或建/设项目或"
            "平台默认环境", {"aliases": sorted(set(folded))})
    if cls["account_missing"]:
        _proj = cred_project_id is not None
        raise PrecheckGateError(
            GATE_ACCOUNT_MISSING,
            ("以下身份条目项目凭证未登记,请项目管理员在项目配置页登记,"
             "或改用个人凭证:" if _proj else
             "以下身份条目在你名下未装载,请先在凭证管理登记账户或换绑条目:")
            + "、".join(cls["account_missing"]),
            {"aliases": cls["account_missing"],
             "credentialSource": "project" if _proj else "personal"})
    if cls["account_ambiguous"]:
        raise PrecheckGateError(
            GATE_ACCOUNT_AMBIGUOUS,
            "以下身份条目命中多候选账户(同系统多标签且无同标签唯一"
            "命中),请补充同标签账户或改绑: "
            + "、".join(cls["account_ambiguous"]),
            {"aliases": cls["account_ambiguous"]})
    if cls["login_missing"]:
        raise PrecheckGateError(
            GATE_LOGIN_MISSING,
            "以下身份的账户已装载,但所属「系统 × 标签」实例未配置登录口"
            "(请在实例配置中维护登录地址): " + "、".join(
                f"{m['alias']}(系统 {m['system']} × 标签#{m['envId']})"
                for m in cls["login_missing"]),
            {"logins": cls["login_missing"]})
    # ②b 圈定即承诺(决策 1 §4,阶段 1):``circled`` = 生效执行配置行的
    # 圈定集(非空才生效;None/空 = 未圈定,存量兼容跳过)。比对集 =
    # 换用后取用集(folded,含 slot 换用目标);差集非空 → 硬拦。重跑按
    # 首发快照照查(调用方传入),单一规则不豁免;行级 @slot 绑定在派发
    # 侧同一码拦截(precheck_hard_gate 不见行引用)。
    if circled:
        _outside = sorted(set(folded) - set(circled))
        if _outside:
            raise PrecheckGateError(
                GATE_IDENTITY_NOT_CIRCLED,
                "以下身份条目不在本次生效执行配置的圈定集内,请到执行配置"
                "页「纳入」后重跑: " + "、".join(_outside),
                {"aliases": _outside})
    # ③ 地址
    unbound = await _gate_unbound_services(
        db, definition=definition, env=env)
    if unbound:
        raise PrecheckGateError(
            GATE_ADDRESS_MISSING,
            "以下服务未配置地址(声明与所选标签的部署表均缺),执行器"
            "无从落地址: " + "、".join(unbound),
            {"services": unbound,
             **({"environmentId": env.env_id}
                if env is not None and env.env_id is not None else {})})
    return {"authAliases": auth_aliases, "env": env, "unbound": unbound, **cls}
