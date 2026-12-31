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
from ..models import ComposerDataSet, ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from ..schemas.scenario_composer import (
    ParticipantOverride,
    RunRequest,
    ServiceBinding,
    require_scheme_version_pair,
)
from ..services import run_dispatcher, scenario_store, scheme_store
from ..services.access_token import Principal
from ..services.entry_flags import ENTRY_SCHEME_BATCH, require_entry
from ..services.exec_config import ExecConfigNotFound
from ..services.run_dispatcher import definition_from_payload
from ..services.run_params import RAW_SCHEME_ID
from ._ownership import can_read_scenario_row, can_run_scenario, is_row_owner_id

router = APIRouter(prefix="/run", tags=["runs"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
PrincipalIn = Annotated[Principal, Depends(principal_or_user)]

_MAX_BATCH = 20

#: 检查矩阵(P06,页面稿 v0.43)用的保留值:``schemeId="default"`` = 该场景的
#: 默认方案 —— 调用方(项目页的场景 × 凭证池矩阵)不必逐场景先取方案表。
#: 真实方案编号是 rs-NNN(scheme_store._next_scheme_id),不会与之相撞;与
#: ``"raw"`` 一样是保留字,不是方案。预检不写库:场景还没有默认方案时按
#: 「方案不存在」定论(物化默认方案是 GET run-schemes 的读时自愈)。
DEFAULT_SCHEME_ID = "default"

#: 令牌面不得携带的预检入参(与派发面 runs._INBOUND_FORBIDDEN_FIELDS 的
#: 对应项同义):属性名 → 对外字段名。「给了就只认它」的两项 —— 临时绑定、
#: 凭证来源由服务端按方案 / 令牌定。请求级的临时调整(participantOverrides)
#: 自第五步 5-1(Q06,2026-12-28)起对令牌面开放:与发起、预览同一份解析,
#: 结论就是令牌发起会得到的那个;令牌范围按调整后的最终身份比。
_INBOUND_CONTEXT_FIELDS = (
    ("service_bindings", "serviceBindings"),
    ("credential_source", "credentialSource"),
    # 改造计划 S05(2026-12-29 用户裁决 ①):新版交互契约标记只给 JWT 面 ——
    # 令牌发起不带它(派发面 _INBOUND_FORBIDDEN_FIELDS 同列),预检若认了
    # 请求里的标记,结论就不是令牌发起会得到的那一个
    ("exec_config_contract", "execConfigContract"),
)

# ── 预检硬门(redesign §8.5)────────────────────────
# 硬门的实现住在 ``services/run_gate.py``:派发两侧(run_dispatcher、
# integration_dispatch)从服务层取用,不再经 routers;软面(本文件的
# _precheck_one)与它共用那里的分类私有函数。下面两个名字原位别名保留:
# 既有测试桩点(test_identity_circled_gate 等)从本模块取。
from ..services.run_gate import (
    AddressLookupFailed,
    _gate_classify_identities,
    _gate_unbound_services,
    _token_faces_of,
)
from ..services.run_gate import PrecheckGateError as PrecheckGateError
from ..services.run_gate import precheck_hard_gate as precheck_hard_gate


class PrecheckItem(BaseModel):
    """「这条用例 × 这个方案」预检入参(执行设计 §1.6)。"""

    model_config = ConfigDict(populate_by_name=True)

    scenario_id: str = Field(alias="scenarioId", min_length=3, max_length=128)
    scheme_id: str = Field(
        alias="schemeId", min_length=1, max_length=128,
        description="要检的方案编号;保留字:raw = 零方案的裸配方;"
                    "default = 该场景的默认方案(回包 schemeId 换成真实编号;"
                    "没有默认方案 = schemeFound false)")
    # §8.5:按该执行配置的口径预检(换用 slot_map 折进有效身份集合,
    # 与派发同一折叠);缺省 None = 项目默认行(同派发)。不可加载 =
    # 该条不可跑(``execConfigError``,码同派发面 404)。
    exec_config_id: "int | None" = Field(default=None, alias="execConfigId", ge=1)
    # Q04(2026-12-22):"project_default" = 明确跟随项目默认行(方案固定了
    # 也不用);缺省 None = 请求显式 > 方案固定 > 项目默认(与派发同一条
    # 规则)。与 execConfigId 同发 422 exec_config_invalid。
    exec_config_mode: Literal["project_default"] | None = Field(
        default=None, alias="execConfigMode")
    # 改造计划 S05(2026-12-29 用户裁决 ①;批 1 口径更新,2026-12-31):
    # 新版交互契约标记。批 1 起换用语义对所有入口统一(默认行一律按显式
    # 语义换用),本标记现在启用的是**预检证据链**:场景版本
    # (``scenarioRevision``)与输入凭据(``inputCredential``)的签发与
    # 复核,以及 v2 发起缺证据 422。不带 = 无证据链(换用不再有差异)。
    # 令牌面不得携带(与 serviceBindings / credentialSource 同码 422)。
    exec_config_contract: Literal["v2"] | None = Field(
        default=None, alias="execConfigContract")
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
    # 请求级的临时调整(第三步第三片,Q05):与发起请求同一个字段、同一次
    # 解析 —— 预检认了它,结论才是带着这份调整发起会得到的那一个。缺省
    # None = 没有。令牌面同款(第五步 5-1,Q06):令牌范围预检按调整后的
    # 最终身份比。
    participant_overrides: list[ParticipantOverride] | None = Field(
        default=None, alias="participantOverrides")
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

    # S12 由工作台显式请求逐行检查，普通队列即便属于同场景也不切换语义。
    scheme_batch: bool = Field(default=False, alias="schemeBatch")

    @model_validator(mode="after")
    def _expected_scheme_pair(self) -> PrecheckItem:
        require_scheme_version_pair(
            self.expected_revision, self.expected_scheme_uid)
        if self.scheme_batch and (
                self.exec_config_contract != "v2" or not self.expected_scheme_uid
                or self.scheme_id in (DEFAULT_SCHEME_ID, RAW_SCHEME_ID)
                or self.service_bindings):
            raise ValueError("多方案预检须使用 v2、具体方案及版本，不能携带服务绑定")
        return self


class SchemeBatchFacts(BaseModel):
    """与派发记录同口径，空选择含一条隐式基线，n_runs 在单行内执行。"""

    row_count: int = Field(alias="rowCount")
    injection_count: int = Field(alias="injectionCount")
    total_runs: int = Field(alias="totalRuns")
    credential_source: Literal["personal", "project"] = Field(alias="credentialSource")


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
    # 冲突定位(P06 第一片,页面稿 v0.43):混拓名单从一句文案升级为逐条
    # 坐标 ``[{alias, system, envId, envName}]`` —— envMixed=true 时非空,
    # 系统按取用同口径派生(base_service → services.system);文字结论仍在
    # 派发 409 detail。envWarnings 回归纯跨标签提示,不再重复混拼整句
    env_conflicts: list[dict] = Field(default_factory=list, alias="envConflicts")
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
    # Q04:生效配置是哪一行、由谁定(execConfigId = 生效行 id,显式或项目
    # 默认行;None = 无配置。execConfigSource:scheme = 方案固定 /
    # personal、project = 请求显式选的个人 / 项目配置 / project_default =
    # 场景所属项目的默认行)。界面据此显示「方案固定 · 某某」或
    # 「跟随项目默认 · 某某」;配置不可加载时两者皆空。
    exec_config_id: int | None = Field(default=None, alias="execConfigId")
    batch_facts: SchemeBatchFacts | None = Field(default=None, alias="batchFacts")
    resource_version: str | None = Field(default=None, alias="resourceVersion")
    exec_config_source: str | None = Field(default=None,
                                             alias="execConfigSource")
    # 改造计划 S05:这次预检实际读取的场景行版本(composer_scenarios.revision;
    # 调用方 v2 发起时经 expectedScenarioRevision 带回)。场景不可读 / 不存在
    # 的那条结论里为空。
    scenario_revision: int | None = Field(default=None, alias="scenarioRevision")
    # v2 预检签发的本次输入凭据(services.precheck_input:HMAC 签名的 JSON、
    # 无状态;载荷只有版本与 id,没有账户 / 口令 / 地址)。不带 v2 标记的
    # 预检不签发(None)。v2 发起原样带回(inputCredential),派发段逐项复核。
    input_credential: str | None = Field(default=None, alias="inputCredential")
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
    # ``[{key, display, service, label[, reason]}]``。非空即该条不可跑,其余
    # 检查不进行(派发在同一处、硬门之前 409 participant_unmapped);缺口
    # 标签不再报成「条目未登记」。``reason = override_orphaned``:配置条目
    # 引用参与者组合,组合里已删掉这个参与者而配置里对它的覆盖还在
    # (第四步第一片)—— 指去组合或改配置。
    participant_gaps: list[dict] = Field(
        default_factory=list, alias="participantGaps")
    # 请求级的临时调整里生效的那些(第三步第三片,Q05):
    # ``[{key, display, service, label, identity, originalIdentity}]``,与
    # 生效预览的参与者行、执行快照里的那一份同形。空 = 这次没有调整。
    # 调整本身不合法走 ``contextError``(participant_override_invalid),
    # 该条不可跑 —— 派发 409 同码
    participant_overrides: list[dict] = Field(
        default_factory=list, alias="participantOverrides")


@router.post("/precheck", response_model=list[PrecheckResult])
async def precheck_run(
    principal: PrincipalIn,
    db: DbSession,
    items: Annotated[list[PrecheckItem], Field(max_length=_MAX_BATCH)],
    token_id: Annotated[int | None, Query(alias="tokenId", ge=1)] = None,
) -> list[PrecheckResult]:
    """批量预检:队列 N 条一次发回判定面,逐条独立结论(一条 404 不连坐)。

    每条按派发同序解析生效执行配置(请求显式 > 方案固定 > 项目默认;不可
    加载 = 该条不可跑,``execConfigError`` 带派发面同一错误码),换用与圈定
    随配置生效 —— 省略配置 ID 时方案固定了用固定的,没有固定与派发一样落到
    项目默认行(``execConfigId`` / ``execConfigSource`` 回传生效的是哪一行)。``schemeId="raw"`` 是零方案
    的裸配方,与执行同款不做方案/数据集判定,其余检查照常。``schemeId="default"``
    (P06 检查矩阵)= 该场景的默认方案,调用方不必逐场景先取方案表。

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
    # 令牌面拒收临时的绑定与凭证来源(与派发面 _reject_inbound_recipe 同码):
    # 令牌执行时绑定由服务端按方案读取、凭证恒走令牌范围,预检若认了
    # 请求里的这两样,结论就不是令牌发起会得到的那一个。请求级的临时调整
    # 不在其中(第五步 5-1,Q06):发起面同样认它。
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
        if item.exec_config_id is not None and item.exec_config_mode is not None:
            # Q04:「跟随项目默认」与显式选配置互斥(与派发同码)
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "exec_config_invalid",
                    "message": "execConfigMode=project_default 与 execConfigId "
                               "不能同时提供",
                })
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
        # 包括环境混拼、凭证池不可用等提前返回的分支，多方案仅给通过项凭据。
        if item.scheme_batch and not one.scheme_valid:
            one.input_credential = None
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
        gaps = result.participant_gaps
        # 孤立差异(第四步第一片):这一格的处置不是「指定条目」—— 配置里对
        # 它的覆盖已失效,删掉覆盖或让组合加回参与者;其余缺口照旧那一句
        orphan = [g.get("label") for g in gaps if g.get("reason")]
        if not orphan:
            hint = "(到执行配置里为「参与者 × 服务」指定条目)"
        else:
            hint = ("(" + str(orphan) + " 是配置里对它的覆盖已失效 —— 引用的"
                    "参与者组合里已没有该参与者:删掉对它的覆盖,或让组合加回"
                    "这个参与者"
                    + (";其余到执行配置里为「参与者 × 服务」指定条目"
                       if len(orphan) < len(gaps) else "") + ")")
        out.append(("participant_unmapped", "参与者待匹配 "
                    + str([g.get("label") for g in gaps]) + hint))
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
    # 改造计划 S05:回传实际读取的场景行版本(下面每一条结论都带着它;v2
    # 发起经 expectedScenarioRevision 带回,派发段比的是同一列)
    result.scenario_revision = int(getattr(scen, "revision", 0) or 0)
    raw_payload = scen.payload or {}
    definition = definition_from_payload(raw_payload)

    scheme, payload, early = await _load_scheme_for_precheck(
        db, result, scen, item, user=user)
    if early is not None:
        return early
    if item.scheme_batch:
        # 改造计划 S15:批量发起的入口闸 —— 本项目没开放(或已关闭)403,与 v2
        # 那道同一码(点名 scheme_batch);不悄悄退成单条预检
        require_entry(ENTRY_SCHEME_BATCH, scen.project_id)
        if scheme is None or scheme_store.compat_kind(scheme)[0] != scheme_store.COMPAT_NEW:
            return _unrunnable(item, context_error={
                "code": "scheme_batch_incompatible", "message": "旧兼容方案请单独运行"})
        if user is None or not await can_run_scenario(
                db, user, scenario_id=scen.scenario_id,
                owner_id=scen.owner_id, project_id=scen.project_id):
            return _unrunnable(item, context_error={
                "code": "not_owner", "message": "当前没有场景执行权限"})
    selection = payload.get("dataSetSelection") or []
    entry_ids = payload.get("injectionEntryIds") or []

    ctx, early = await _resolve_context_for_precheck(
        db, scen, item, scheme=scheme, payload=payload, user_id=user_id,
        resolve_exec_cfg=resolve_exec_cfg, token=token)
    if early is not None:
        return early
    # Q04:生效配置回传(哪一行、由谁定)—— 早退的结论(配置不可加载等)
    # 不带,配置在那一格另报
    result.exec_config_id = (ctx.exec_cfg.config_id
                             if ctx.exec_cfg is not None else None)
    result.exec_config_source = ctx.exec_config_source
    result.resource_version = ctx.resource_version
    result.participant_overrides = list(ctx.participant_override_rows)
    bindings, slot_map, circled = ctx.bindings, ctx.slot_map, ctx.circled
    # 改造计划 S05(用户裁决 ② 无状态签名令牌):v2 预检签发本次输入凭据 ——
    # 预检实际消费的那一份输入(场景版本 / 方案实体与修订 / 选择来源与实际行 /
    # 资源版本 / 凭证池 / 生效的临时调整),v2 发起原样带回、派发段逐项复核。
    # 上下文取到了才签:取不到的结论(execConfigError / contextError)派发到
    # 不了复核那一步。schemeId="default" 的回包已换成真实编号,scheme 是那一行。
    # 凭据绑主体(用户 id),没有主体的调用面不签发。
    if item.exec_config_contract is not None and user_id is not None:
        from ..services import precheck_input
        result.input_credential = precheck_input.issue(
            scheme_batch=item.scheme_batch,
            user_id=int(user_id),
            project_id=scen.project_id, scenario_id=scen.scenario_id,
            scenario_revision=result.scenario_revision, scheme=scheme,
            config_row=result.exec_config_id, source=ctx.exec_config_source,
            resource_version=ctx.resource_version,
            pool=ctx.cred_project_id,
            overrides=ctx.participant_override_rows)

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
    # 冲突 —— 逐条坐标在 envConflicts(文案在派发 409 detail,不重复)。
    auth_aliases, folded = ctx.auth_aliases, ctx.folded
    env, env_mixed = ctx.env, ctx.env is None
    if env_mixed:
        result.env_mixed = True
        result.env_conflicts = await _env_conflict_rows(db, ctx.env_mixed)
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
    if item.scheme_batch and result.scheme_valid:
        assert user_id is not None
        try:
            facts = await run_dispatcher.check_scheme_rows(
                db, user_id, scen, ctx, RunRequest(
                    scenarioId=scen.scenario_id, dataSetSelection=selection,
                    injectionEntryIds=entry_ids),
                cross_owner=scen.owner_id is not None and not is_row_owner_id(user_id, scen))
            result.batch_facts = SchemeBatchFacts.model_validate(facts)
        except (run_dispatcher.Conflict, run_dispatcher.NotFound) as exc:
            result.scheme_valid = False
            result.context_error = {"code": exc.code, "message": exc.message,
                                    **getattr(exc, "extra", {})}
    return result


async def _load_scheme_for_precheck(
    db: AsyncSession, result: PrecheckResult, scen: ComposerScenario,
    item: PrecheckItem, *, user: "Any | None",
) -> tuple[Any | None, dict[str, Any], PrecheckResult | None]:
    """方案本体 → 待修复闸 → 版本校验 → 规整后的方案载荷。

    返回 ``(scheme, payload, early)``:``early`` 非空表示这一条已经定论
    (方案不存在 / 待修复 / 版本对不上),调用方原样返回它。raw 保留字:
    ``scheme`` 为空,``payload`` 是零方案的裸配方(派发同款)—— 不取方案
    与组合绑定,无数据集与注入条目;身份 / 凭证 / 标签 / 圈定的检查照常。
    default 保留字(P06 检查矩阵):取该场景的默认方案,回包的 ``schemeId``
    换成真实编号;没有默认方案与「方案不存在」同一定论,不物化。"""
    if item.scheme_id == RAW_SCHEME_ID:
        scheme_store.check_scheme_version(
            None, item.expected_revision, item.expected_scheme_uid)
        return None, scheme_store.normalized(None), None
    scheme = None
    try:
        if item.scheme_id == DEFAULT_SCHEME_ID:
            # 一场景一默认(ensure_default_scheme 的不变量);limit(1) 只是
            # 对存量脏数据不求全表唯一
            real_id = (await db.execute(
                select(ComposerRunScheme.scheme_id).where(
                    ComposerRunScheme.scenario_id == scen.scenario_id,
                    ComposerRunScheme.is_default.is_(True)).limit(1)
            )).scalars().first()
            if real_id is None:
                result.scheme_found = False
                result.scheme_valid = False
                return None, {}, result
            result.scheme_id = real_id
            item.scheme_id = real_id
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
    resolve_exec_cfg: bool, token: Any | None = None,
) -> tuple[Any | None, PrecheckResult | None]:
    """生效执行上下文(execution_context 单源):绑定 / 换用 / 圈定 / 标签 /
    凭证池与派发、生效预览取的是同一份,「先方案与组合绑定、再取配置、
    再按有效绑定算换用、再解标签」的顺序只在那里写一遍。请求带了临时
    绑定就只认它(与派发同款),不带按方案原值(组合垫底 —— 缺身份 / 环境
    判定按生效绑定算,不把组合条目误报成 identity_missing)。

    返回 ``(ctx, early)``。配置不可加载按「配置」报(execConfigError),
    不按「无配置」口径继续 —— 否则对派发必拒的条目给出可跑结论;别名
    失效 / 组合缺失 / 参与者撞名、绑定失效、缺口、临时调整不合法都是派发
    会拒的,``early`` 里带同一个码,其余检查不进行。

    ``token`` = 这一条按哪枚令牌的范围预检(令牌路径 = 当前令牌;JWT 带
    ``?tokenId`` = 那一枚;None = 不按令牌):是项目令牌时按派发面同一口径
    解析 —— 目标项目 = 令牌所属项目、只认项目行(负责人本人的个人行同样
    ``execConfigError``);场景在令牌所属项目里时**凭证池 = 该项目**(派发面
    把凭证来源写成 project;此前预检按请求的空值走了负责人的个人池,报
    「凭证池缺」而派发能跑,第五步 5-2 修),结论才是这枚令牌发起会得到的那
    一个。项目外的场景(JWT 按 ``?tokenId`` 预检不受区锁,M2b Q2)派发根本
    到不了解析这一步,这里不强行换池 —— 照请求的值(JWT 本人的个人池),
    只做令牌范围的比对。"""
    from ..schemas.scenario_composer import scrub_retired_bindings
    from ..services.execution_context import (
        CONTEXT_ERRORS,
        context_error_of,
        resolve_effective_context,
    )
    request_bindings = (
        {k: b.model_dump(by_alias=True)
         for k, b in item.service_bindings.items()}
        if item.service_bindings is not None else None)
    # 生效配置是哪一行、由谁定:解析器一取到配置就交回 —— 后面的步骤抛
    # 领域错误(绑定失效 / 参与者撞名 / 组合缺失…)时这里仍知道该指去哪一行
    # (2026-12-26 评审 P2-04:早退的结论此前两者皆空,检查矩阵的修复入口
    # 打不到项目配置那一行)
    chosen: list[tuple[int | None, str | None]] = []
    _ptok = token is not None and getattr(token, "kind", None) == "project"
    _ptok_in_project = (_ptok and scen.project_id is not None
                        and scen.project_id == token.project_id)
    try:
        ctx = await resolve_effective_context(
            db, user_id=user_id, scenario_payload=scen.payload or {},
            project_id=scen.project_id, scheme=scheme,
            base_bindings=(scrub_retired_bindings(payload.get("serviceBindings"))
                           if scheme is not None else None),
            request_bindings=request_bindings,
            exec_config_id=item.exec_config_id,
            exec_config_mode=item.exec_config_mode,
            # 改造计划 S05:新版交互契约标记(跟随项目默认也换用;取值在模型)
            exec_config_contract=item.exec_config_contract,
            load_exec_config=resolve_exec_cfg,
            credential_source=("project" if _ptok_in_project
                               else item.credential_source),
            participant_overrides=(
                [o.model_dump() for o in item.participant_overrides]
                if item.participant_overrides else None),
            exec_choice_sink=chosen,
            exec_choice_project_id=(token.project_id if _ptok else None),
            project_token=_ptok)
    except CONTEXT_ERRORS as e:
        # 码 / 话 / 明细只有一处(execution_context.context_error_of,台账
        # §3.159);预检面自己只定「进哪个槽」:配置行用不了进 execConfigError
        # (界面指去执行配置),其余进 contextError(2026-12-15 第二轮评审 P1-03)
        shape = context_error_of(e)
        if isinstance(e, ExecConfigNotFound):
            return None, _unrunnable(item, exec_config_error={
                "code": shape.code, "message": shape.message})
        # 配置行本身取到了才有的错:坐标照带(配置行用不了的那种上面已分走)
        cid, src = chosen[-1] if chosen else (None, None)
        return None, _unrunnable(item, context_error={
            "code": shape.code, "message": shape.message, **shape.extra},
            exec_config_id=cid, exec_config_source=src)
    # 步骤引用了参与者标签、所选取的执行配置行里没有映射:派发在解析
    # 上下文之后、硬门之前 409 participant_unmapped,这里同位判未过
    # (缺口标签不再报成「条目未登记」)
    if ctx.participant_gaps:
        return None, _unrunnable(
            item, participant_gaps=list(ctx.participant_gaps),
            exec_config_id=(ctx.exec_cfg.config_id
                            if ctx.exec_cfg is not None else None),
            exec_config_source=ctx.exec_config_source)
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


async def _env_conflict_rows(db: AsyncSession, entries: dict[str, int]) -> list[dict]:
    """混拓名单 → 逐条坐标 ``[{alias, system, envId, envName}]``
    (P06 冲突定位;条目名按名排序,报错稳定)。系统按取用同口径派生
    (base_service → services.system,run_prepare._resolve_identities
    同链):主档缺行 = None —— 悬空服务另有 identity_missing 分类,不在
    这里连坐;标签名查环境表,删行 = None(界面回退显 标签#id)。"""
    from ..models.environment import Environment
    from ..models.service import Service
    from ..models.service_identity import ServiceIdentity

    idents = dict((await db.execute(
        select(ServiceIdentity.alias_name, ServiceIdentity.base_service).where(
            ServiceIdentity.alias_name.in_(entries)))).all())
    system_of = dict((await db.execute(
        select(Service.name, Service.system).where(
            Service.name.in_(set(idents.values()))))).all()) if idents else {}
    env_names = dict((await db.execute(
        select(Environment.id, Environment.name).where(
            Environment.id.in_(set(entries.values()))))).all())
    return [{"alias": alias,
             "system": system_of.get(idents.get(alias)),
             "envId": env_id, "envName": env_names.get(env_id)}
            for alias, env_id in sorted(entries.items())]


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
