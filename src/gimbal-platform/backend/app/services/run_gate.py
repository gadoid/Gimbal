"""预检硬门(redesign §8.5)—— 三条派发路径(UI/JWT、access token、
webhook 定时)统一硬拦截:把「告警不拦截」的缺项升级为派发前 409,错误
时机从引擎步骤级报错前移。实现住在 services 层:派发两侧(run_dispatcher、
integration_dispatch)不再经 routers 取用;预检软面
(routers/run_precheck._precheck_one)与本门共用这里的分类私有函数,唯一
实现,遵守 run_dispatcher「不开第二份」原则。
"""
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .run_materialize import referenced_services

# ── 门码 ────────────────────────────────────────────────────────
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


class AddressLookupFailed(Exception):
    """部署地址查表失败 —— 预检面用它把「查询异常」与「地址确实缺失」
    分开(2026-12-16 第五份评审)。派发硬门不用:那边保守地按缺失拒绝。"""


def _token_faces_of(definition: dict) -> set[str]:
    """登录态面的身份名集(硬门与预检共用同一份):token 裸引 / call.user
    引用的条目才要求实例配了登录口 —— 静态令牌形态(纯字段面引用,
    引擎 PreToken)是合法配置,不硬拦。setup/teardown 条目一并扫描。"""
    from .auth_ref_scan import scan_token_faces
    from .service_aliases import setup_teardown_nodes
    return scan_token_faces(
        [*(definition.get("steps") or []),
         *setup_teardown_nodes(definition)])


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
    from .run_materialize import service_url_resolved

    steps = definition.get("steps") or []
    candidates = [
        svc for svc in referenced_services(steps)
        if not service_url_resolved(svc, alias_base_urls={})
    ]
    if candidates and env is not None and env.env_id is not None:
        try:
            from . import service_aliases
            alias_urls = await service_aliases.base_urls_for(
                db, candidates, env=env)
        except Exception as e:  # 下面原样抛出(BLE001 不记):预检报未完成
            if strict:
                raise AddressLookupFailed from e
            logger.warning("run_gate: 别名基址查表失败,按未解析保守多报:{}", e)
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
      (调用方对比执行标签后生成「凭证解耦」提示,不拦截);
    * ``picked``:这一次取用的结果({取用条目名: PickedIdentity})—— 派发
      面拿去冻结进执行上下文快照,取用只在门里做一次。
    """
    from ..models.service_identity import ServiceIdentity
    from ..models.system_env_instance import SystemEnvInstance
    from .run_prepare import _resolve_identities
    from .service_aliases import fold_slot_names

    out: dict = {"identity_missing": [], "account_missing": [],
                 "account_ambiguous": [], "login_missing": [],
                 "cross_tag": []}
    lookup = slot_map or {}
    folded = fold_slot_names(auth_aliases, slot_map)
    if not folded:
        return out
    picked, miss, amb = await _resolve_identities(
        db, user_id, folded, cred_project_id=cred_project_id)
    out["picked"] = picked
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


def _raise_identity_missing(cls: dict) -> None:
    if cls["identity_missing"]:
        raise PrecheckGateError(
            GATE_IDENTITY_MISSING,
            "以下身份条目未登记或已悬空,请先在服务注册页登记: "
            + "、".join(cls["identity_missing"]),
            {"aliases": cls["identity_missing"]})


def _raise_account_errors(cls: dict, *, cred_project_id: int | None) -> None:
    """条目在、凭证池里取不到(落空 / 歧义)—— 与 :func:`_raise_identity_missing`
    分开:全量硬门在两者之间判标签可解析,取用门只判这两段。"""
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


def not_circled_message(outside: list[str]) -> str:
    """圈定差集的话(硬门 ②b、临时调用的取用门与编排单元的调整共用一句)。"""
    return ("以下身份条目不在本次生效执行配置的圈定集内,请到执行配置"
            "页「纳入」后重跑: " + "、".join(sorted(outside)))


def _raise_not_circled(folded, circled) -> None:
    """圈定即承诺(决策 1 §4,阶段 1):``circled`` = 生效执行配置行的圈定集
    (非空才生效;None/空 = 未圈定,存量兼容跳过)。比对集 = 换用后取用集
    (``folded``,含 slot 换用目标);差集非空 → 硬拦。全量硬门与临时调用的
    取用门共用这一段。行级 @slot 绑定在派发侧同一码拦截
    (门不见行引用)。"""
    if not circled:
        return
    outside = sorted(set(folded) - set(circled))
    if outside:
        raise PrecheckGateError(
            GATE_IDENTITY_NOT_CIRCLED,
            not_circled_message(outside),
            {"aliases": outside})


async def precheck_pick_gate(
    db: AsyncSession, *, auth_aliases: list[str], user_id: int,
    slot_map: dict[str, str] | None = None,
    cred_project_id: int | None = None,
    circled: "frozenset[str] | set[str] | list[str] | None" = None,
) -> dict:
    """取用门(临时调用的派发段用):只做身份 / 账户这一段,并交回**这一刻**的
    取用结果(``picked``,派发段冻结进执行上下文快照)。

    临时调用有专属校验链(``adhoc_run.prepare_adhoc``:结构 → 地址 → 版本 →
    取用),不走全量硬门;它的执行上下文同样在派发时冻结,而冻结要的是派发
    这一刻的取用 —— 校验链那一次在路由层、结果没有带回,两次之间账户可以
    变。这里按硬门同一套分类再取用一次:取用结果交给派发段;条目 / 账户在这个
    窗口里解不到,按硬门同码拒(不带缺一份的取用结果出门)。登录口、地址、
    标签这些只有全量硬门才判的项这里不判。

    ``circled`` = 这次生效执行配置行的圈定集(非空才生效),与硬门 ②b 同一道
    差集、同码同明细(:func:`_raise_not_circled`)。第五步 5-1 起临时调用也判
    (2026-12-28 用户定收紧):此前只记不判 —— 个人令牌显式选了带圈定集的
    个人行、步骤用了圈外条目,快照里写着圈定、装载的却是圈外条目;项目令牌
    按令牌所属项目的行(显式行 / 项目默认行)。
    """
    from . import service_aliases as _sa

    cls = await _gate_classify_identities(
        db, auth_aliases=auth_aliases, user_id=user_id,
        cred_project_id=cred_project_id, slot_map=slot_map,
        login_required=())      # 登录口不在这一道判
    _raise_identity_missing(cls)
    _raise_account_errors(cls, cred_project_id=cred_project_id)
    _raise_not_circled(_sa.fold_slot_names(auth_aliases, slot_map), circled)
    return {"authAliases": auth_aliases, "picked": cls["picked"]}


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
    ``account_ambiguous`` / ``login_missing`` / ``cross_tag`` / ``picked``
    (取用结果 —— 派发面冻结进执行上下文快照)。
    """
    from . import service_aliases as _sa

    if auth_aliases is None:   # 调用方已扫过(派发漏斗)即直传,不二扫
        auth_aliases = await _sa.exec_auth_aliases_of_definition(
            db, definition, bindings)
    folded = _sa.fold_slot_names(auth_aliases, slot_map)
    # ① 标签(悬空名不参与判定,§8.2 —— 其根因在 ② identity_missing)
    if env is None:
        from .env_chain import EnvMixed, resolve_execution_tag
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
    # 判定顺序(先于 env_unspecified:悬空条目的根因是「条目未登记」而不是
    # 「标签不可解析」,错误码不给表象)与文案只有这一份 —— 取用门
    # (precheck_pick_gate)共用
    _raise_identity_missing(cls)
    if folded and (env is None or env.env_id is None):
        raise PrecheckGateError(
            GATE_ENV_UNSPECIFIED,
            "执行标签不可解析:场景用到身份条目,但 条目标签 > 项目默认"
            " > 平台默认 均未命中 —— 请为条目设置标签,或建/设项目或"
            "平台默认环境", {"aliases": sorted(set(folded))})
    _raise_account_errors(cls, cred_project_id=cred_project_id)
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
    _raise_not_circled(folded, circled)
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
