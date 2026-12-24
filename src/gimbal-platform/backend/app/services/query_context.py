"""查询取数上下文解析器。

rows 路由的前提(query_views.py 路由 docstring)——「service_url 由
前端按 authored config.services 求值后传入,后端无集中 resolver」——
已不成立(ADR-0003 #13):config.services 的地址面已退役,新场景恒空
⇒ 恒 ``service_url_required``。本模块把执行链同款
解析接到查询面,**复用既有单源,不建第二套规则**:

* 读权限:表 B scenario.read(与 GET /scenarios/{id}/draft 同判;
  不可读同 404 scenario_not_found,不泄露存在性);
* 执行标签、地址、换用、圈定、参与者映射:全部出自
  ``execution_context.resolve_effective_context`` —— 预检 / 生效预览 /
  派发的同一个解析入口(第三步第三片 · 画布调试条件,台账 §3.154)。入参
  也是同一组(``exec_config_id`` / ``exec_config_mode`` /
  ``credential_source`` / ``participant_overrides`` + 生效方案),所以
  **相同入口条件下取数、预览与执行是同一份结论**;此前这里自有一小段
  链(参与者只看项目默认行、标签只看这一个查询身份),带显式配置时与执行
  对不上;
* 查询身份:显式 ``query_alias`` > 步骤直接身份 > 步骤服务生效别名
  (``effective_alias`` —— 执行视角 = 查询视角的既有裁定不变;
  headers ``${auth.<tag>}`` 引用由前端解析后经 ``query_alias`` 显式
  点名,同时也是多直接身份的消歧通路)。点名的**声明名**再按生效上下文
  折成实际取用的条目:参与者标签 → 映射到的条目(含请求级的临时调整),
  声明条目 → 换用后的条目(仅显式选定配置的绑定);
* ``scenario_owner_id`` = 场景行属主(公共副本 = 维护者),仅作展示信息;
  **不是**凭证装载身份:凭证按请求人装载,与派发侧同视角(S2,防借维护者凭证)。

组合 v4 §7.1(方案感知,随 UPC M3 执行装配接入):绑定基础从定义级
改为「schemeId 解析 + 组合垫底」(查询视角 = 执行视角);§20.3 装配闸
(blocked 不进装配);步骤多直接身份且未显式点名不猜测(422
``query_identity_ambiguous``,复用 ``auth_ref_scan.step_auth_refs``
—— 含 ``call.user`` 直引;显式 ``query_alias`` 点名即消歧)。
**未保存编辑态不参与**:后端只认库中方案行。

生效上下文是**整个场景**的那一份(与执行一样),不只这一步:别的步骤的
参与者撞名 / 映射失效、有效身份标签混拼,取数同样拒 —— 这个场景本来就
跑不了,取数能通只是此前各看各的。
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ..services import participants
from ..services.auth_ref_scan import step_auth_refs
from ..services.env_chain import env_mixed_message
from ..services.scenario_store import definition_from_payload, get_row
from ..services.service_aliases import effective_alias


class QueryContextError(Exception):
    """上下文解析失败;路由层翻译为 HTTP(detail={code, msg})。

    (``self.code = code`` 单赋值形态是 gen_api_contract 的 coded-exc
    发现判据 —— 保持该形态,错误码才进契约快照。)
    """

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class QueryContext:
    """rows 调用面所需的最小解析产物。"""

    service: str              # 步骤服务键(service_mismatch 校验面)
    service_url: str          # 当前执行标签的部署地址
    scenario_owner_id: int    # 场景行属主(审计/展示;不是凭证装载身份,S2)
    query_alias: str | None   # 实际取用的身份条目(参与者映射 / 换用之后)
    project_id: int | None = None   # 场景所属项目
    # 凭证池(解析器第 ⑦ 步定下的那一个):None = 请求人个人池;非空 = 该
    # 普通项目的项目池。选了项目凭证而用不了不落到这里(409)
    cred_project_id: int | None = None
    # 这一次取数点名的声明名(标签 / 声明条目 / None = 服务默认别名)与
    # ``query_alias`` 的来处:explicit = 请求显式点名;participant = 步骤
    # 执行人是参与者,按生效配置行的映射;request_override = 同上、但这一次
    # 是请求级的临时调整;step_direct = 步骤直引的条目;service_default =
    # 步骤没点名,按服务生效别名
    declared_alias: str | None = None
    identity_source: str = "service_default"


def _config_unusable_message(label: str | None, by_default: bool,
                             e: Exception) -> str:
    """执行配置行用不了(``ExecConfigNotFound``)时取数面的话。项目默认行
    用不了(项目已归档 / 当前用户没有这个项目的执行面)不降级成「没有配置」
    去用别的身份 —— 与执行面同码(第十七份评审 P2-01:此前这个异常没人接,
    落到 500);步骤点名的是参与者标签时把标签带出来。显式选定 / 方案固定
    的那一行用不了,话用解析器给的(固定失效带处置指引)。"""
    if not by_default:
        return str(e)
    tail = ("场景所属项目的默认执行配置不可用(项目已归档,或当前用户没有这个"
            "项目的执行权限)—— 取数与执行同口径,不降级成「没有配置」去用"
            f"别的身份: {e}")
    if label is None:
        return tail
    return f"参与者「{label}」的映射取不到: {tail}"


async def resolve_query_context(
    db: AsyncSession, *, user, scenario_id: str, step_index: int,
    scheme_id: str | None = None,
    query_alias: str | None = None,
    exec_config_id: int | None = None,
    exec_config_mode: str | None = None,
    credential_source: str | None = None,
    participant_overrides: list[dict] | None = None,
) -> QueryContext:
    """已保存场景 + 步骤位 → 查询地址与身份(全链服务端解析)。

    未保存草稿没有稳定 scenario_id —— 调用方(前端)应先保存再查
    (01-04 §5.2 推荐路径);本函数只受理已保存场景。

    ``scheme_id``(组合 v4 §7.1,方案感知):前端传当前生效方案;
    **显式指定就严格核对** —— 不存在 / 跨场景 404 ``run_scheme_not_found``,
    不回落(第三十轮评审 P2-02:画布取数带着方案 id,画布加载后方案被
    删,预览 / 预检 / 发起都明确失败,取数却回落默认方案、按另一套身份与
    环境取候选值;四条链路的方案选择语义须一致)。未指定才走
    ``resolve_for_run`` 回落(默认 → 首个 → None);未保存编辑态不参与
    —— 解析到的是库中方案行的上一次保存内容。blocked 方案先于一切
    身份/标签/地址解析拒绝(§20.3,与执行面同码 409);查询 L1/单飞键随
    (view, 凭证) 不串台(见 runner)。

    ``query_alias``(调用方显式点名):身份优先级最高(显式 > 步骤直接
    身份 > 生效别名),**同时是 §7.1 多直接身份的消歧手段** —— 给了
    显式别名就按它走,不再因步骤声明多直接身份 422(错误文案
    "请改用明确的 query_alias" 指的就是这条通路)。

    ``exec_config_id`` / ``exec_config_mode`` / ``credential_source`` /
    ``participant_overrides``:与发起、预检、生效预览同一个入参面(含义见
    :func:`execution_context.resolve_effective_context`;互斥与形状在路由层
    先拦)。不带 = 执行面未显式选配置时的那一条链(方案固定 → 项目默认)。
    """
    from ..routers._ownership import can_read_scenario_row
    from ..schemas.scenario_composer import scrub_retired_bindings
    from ..services import scheme_store
    from ..services.exec_config import ExecConfigNotFound
    from ..services.execution_context import (
        ComboMissing,
        ParticipantBindingStale,
        ParticipantLabelClash,
        ParticipantOverrideInvalid,
        resolve_effective_context,
        scheme_pinned_exec_config,
    )
    from ..services.service_aliases import (
        BindingAliasInvalid,
        base_urls_for,
    )

    row = await get_row(db, scenario_id)
    if row is None or not await can_read_scenario_row(db, user, row):
        # 不可读与不存在同 404(不泄露存在性,draft 读闸同款)
        raise QueryContextError(
            "scenario_not_found", f"场景不存在或不可读: {scenario_id}",
            status=404)
    definition = definition_from_payload(row.payload)
    steps = definition.get("steps") or []
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        raise QueryContextError(
            "query_context_required",
            f"步骤上下文无效: stepIndex={step_index!r}(steps={len(steps)})")
    step = steps[step_index]
    call = step.get("call") if isinstance(step, dict) else None
    svc = call.get("service") if isinstance(call, dict) else None
    if not isinstance(svc, str) or not svc:
        raise QueryContextError(
            "step_service_required",
            f"步骤 #{step_index} 没有服务绑定(call.service 为空)")

    # ── §20.3 统一装配闸(UPC M3,查询面接入方案感知后适用)──────
    # 方案解析与执行面同源:显式指定严格核对(404,不回落 —— 预览、预检、
    # 新鲜发起同码 run_scheme_not_found;第三十轮评审 P2-02),未指定才
    # resolve_for_run 回落默认;blocked 先于任何身份/标签/地址/凭证解析
    # (该面虽不解密,下游 loader 会 —— 闸在解析入口统一拒)。
    scheme = None
    if scheme_id:
        try:
            scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
        except KeyError:
            raise QueryContextError(
                "run_scheme_not_found",
                f"执行方案不存在或不属于该场景: {scheme_id}",
                status=404) from None
    else:
        scheme = await scheme_store.resolve_for_run(db, scenario_id, None)
    if scheme is not None and scheme.repair_status == "blocked":
        raise QueryContextError(
            "scheme_repair_required",
            "运行方案处于待修复状态(组合依赖受阻),请先在方案修复"
            "入口完成修复(§20.3)", status=409)

    # ── 这一次取数点名的是哪个声明名、从哪来(折成实际条目之前)────
    #    step_auth_refs 复用(${auth.*} 模板 ∪ call.user 直引)。多直接
    #    身份且调用方未点名 → 422,不取第一个(前端 headers 首命中就是
    #    「取第一个」,这里替它挡住;显式 query_alias 是文案指名的消歧
    #    通路,先行短路)。
    direct_refs = step_auth_refs(step)
    if len(direct_refs) > 1 and not query_alias:
        raise QueryContextError(
            "query_identity_ambiguous",
            f"步骤 #{step_index} 声明了多个直接身份({direct_refs}),"
            "单身份取数无法唯一判定,请改用明确的 query_alias 语义或"
            "拆分步骤", status=422)
    declared = participants.resolve_labels(definition)
    if query_alias:
        asked = query_alias
    elif direct_refs:
        asked = direct_refs[0]
    else:
        asked = None
    is_participant = asked is not None and asked in declared

    # ── 生效执行上下文(预检 / 生效预览 / 派发的同一个解析入口)────
    #    绑定底 = 方案行的 serviceBindings(与预检同源;场景没有方案 =
    #    没有底,与执行面一样不看定义级的旧绑定);组合在解析器里垫底。
    #    领域错误按派发面的状态码映射(配置 404 → 绑定 / 组合 / 参与者
    #    409),先后 = 解析器的固定顺序。
    chosen_by_default = (
        exec_config_id is None
        and (exec_config_mode == "project_default"
             or scheme_pinned_exec_config(scheme) is None))
    try:
        ctx = await resolve_effective_context(
            db, user_id=user.id, scenario_payload=row.payload,
            project_id=row.project_id, scheme=scheme,
            base_bindings=(scrub_retired_bindings(
                scheme_store.normalized(scheme.payload).get("serviceBindings"))
                if scheme is not None else None),
            exec_config_id=exec_config_id, exec_config_mode=exec_config_mode,
            credential_source=credential_source,
            participant_overrides=participant_overrides)
    except ExecConfigNotFound as e:
        raise QueryContextError(
            "exec_config_not_found",
            _config_unusable_message(
                asked if is_participant else None, chosen_by_default, e),
            status=404) from e
    except BindingAliasInvalid as e:
        raise QueryContextError(e.code, e.message, status=409) from e
    except ComboMissing as e:
        raise QueryContextError(
            "identity_combo_missing", str(e), status=409) from e
    except ParticipantLabelClash as e:
        # 声明的参与者标签同时是登记的身份条目名:不猜是哪一个
        raise QueryContextError(
            "participant_label_conflict", str(e), status=409) from e
    except ParticipantBindingStale as e:
        # 映射到的条目已不存在 / 已改挂别的服务:提示重新绑定,不自动换用
        raise QueryContextError(
            "participant_binding_stale", str(e), status=409) from e
    except ParticipantOverrideInvalid as e:
        # 请求级的临时调整不合法(四道核在解析器里):不静默丢掉
        raise QueryContextError(
            "participant_override_invalid", str(e), status=409) from e

    # ── 声点名 → 实际取用的条目 ───────────────────────────────────
    if asked is None:
        alias, source = effective_alias(svc, ctx.bindings), "service_default"
    elif is_participant:
        # 步骤引用的名字是场景声明的参与者标签 p-<键>-<服务>,不是登记的
        # 身份条目:按生效配置行的映射折成条目(显式或项目默认;请求级的
        # 临时调整已并进去)。没有映射是缺口 —— 409 participant_unmapped,
        # 不报成「无部署地址」(此前标签被当成一个不存在的条目:环境链全空
        # → deployment_url_missing,指错了去处)。缺口不抛是解析器的口径
        # (预检未过 / 派发 409 / 预览只展示),这一面只用到这一个标签,在这里报。
        target = ctx.participant_map.get(asked)
        if target is None:
            raise QueryContextError(
                "participant_unmapped",
                participants.unmapped_message([
                    g for g in ctx.participant_gaps
                    if g["label"] == asked]), status=409)
        alias = target
        source = ("request_override" if asked in ctx.participant_overrides
                  else "participant")
    else:
        # 声明条目(含请求显式点名的):换用表折一次 —— 仅显式选定配置的
        # 绑定参与,默认行不自动换用;表里没有的保持原名
        alias, source = ctx.slot_map.get(asked, asked), (
            "explicit" if query_alias else "step_direct")

    # ── 凭证池(⑦):选了项目凭证而请求人用不了 → 409,与派发同码 ────
    if ctx.credential_source_invalid:
        raise QueryContextError(
            "credential_source_invalid",
            "项目凭证只能用于你所在普通项目的场景", status=409)

    # ── 圈定即承诺:这个身份是本次执行要取用的,却不在生效配置的圈定集
    #    里 → 409,与派发硬门同码同去处(未圈定 = 空集,跳过;请求显式点名
    #    一个场景没引用的条目不在取用集里,不归圈定管)─────────────────
    if ctx.circled and alias in ctx.folded and alias not in ctx.circled:
        raise QueryContextError(
            "identity_not_circled",
            "以下身份条目不在本次生效执行配置的圈定集内,请到执行配置"
            "页「纳入」后再取数: " + alias, status=409)

    # ── 执行标签与地址:上下文里那一份(全部有效身份;混拼 = 无环境)。
    #    无标签(环境链全空)= 没有 ③ 层,base_urls_for 返回空。
    if ctx.env is None:
        # 混拼 = 同一执行必须同一地址/登录口的既有不变量;派发侧 409
        # 硬拦,查询面同口径(静默选边会打到错误环境的部署地址)。
        raise QueryContextError(
            "environment_mixed", env_mixed_message(ctx.env_mixed),
            status=409)
    url = (await base_urls_for(db, [svc], env=ctx.env)).get(svc)
    if not url:
        raise QueryContextError(
            "deployment_url_missing",
            (f"服务 {svc} 无部署地址:环境链全空(身份/项目/平台默认皆未配)"
             if ctx.env.env_id is None else
             f"服务 {svc} 在环境 #{ctx.env.env_id} 无部署地址(部署表缺行)"))
    if not url.startswith(("http://", "https://")):
        raise QueryContextError(
            "service_url_invalid",
            f"服务 {svc} 的部署地址不是 http(s): {url!r}")
    return QueryContext(
        service=svc, service_url=url, scenario_owner_id=row.owner_id,
        query_alias=alias, project_id=row.project_id,
        cred_project_id=ctx.cred_project_id,
        declared_alias=asked, identity_source=source)
