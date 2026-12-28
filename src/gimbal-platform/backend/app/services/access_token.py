"""访问令牌服务(webhook v4 §2–§6)— 认证、状态机、范围、回调白名单。

单一令牌 ``gtk_``:``Authorization: Bearer gtk_…`` 绑定一个用户(个人
令牌)。平台令牌随平台模式退役,本模块只承载个人令牌。本模块承载:

* :func:`authenticate` — §3.1 ①:hash 命中 → 状态机判定 → 个人令牌按
  属主当前角色与启用状态派生判定(不落库);
* :func:`check_scope` — §3.1 ⑤:别名集 ⊆ 范围别名 ∧ 凭证集 ⊆ 范围凭证,
  缺项按 §3.3 分类(未授权 / 对象已不存在);
* :func:`can_manage` — §5.1 的统一权限判定;
* 回调主机白名单(§6):保存/设置时校验;投递侧每行解析拒
  loopback / link-local(webhook_outbox);
* 明文 / hint / sha256 与 §3.4 状态机的纯函数部分。

错误码(§5.4)与暂停原因(§3.3)是**两套常量**,字面相同者
(``token_revoked`` / ``token_expired`` / ``resource_not_allowed``)
分别定义,勿互引。
"""
from __future__ import annotations

import hashlib
import ipaddress
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.security import fernet_decrypt, fernet_encrypt
from ..core.timeutil import ensure_aware
from ..models.access_token import AccessToken, AccessTokenScope
from ..models.user import User

# ── 常量(两套:HTTP 错误码 / 任务暂停原因)──────────────────────

TOKEN_PREFIX = "gtk_"
#: v3 旧前缀 —— 统一 401 token_invalid,message 注明迁移口径(§2.2)
LEGACY_PREFIXES = ("gic_", "ggt_")

TOKEN_DEFAULT_TTL_DAYS = 90
TOKEN_MAX_TTL_DAYS = 365
#: 个人每人 5 张(不含已吊销);平台全平台共享 5 张(D3)
TOKEN_LIMIT = 5
#: last_used_at 回写节流(秒)
LAST_USED_THROTTLE = 60.0

# §5.4 错误码(HTTP 面)
ERR_TOKEN_INVALID = "token_invalid"                # 401
ERR_TOKEN_EXPIRED = "token_expired"                # 401
ERR_TOKEN_INVALIDATED = "token_invalidated"        # 401
ERR_RESOURCE_NOT_ALLOWED = "resource_not_allowed"  # 403 / 422
ERR_ADHOC_PERSONAL_ONLY = "adhoc_personal_token_only"  # 403
#: 第五步 5-1(Q07):这枚令牌没有被授予临时调用(项目令牌缺省不授予;
#: ``access_tokens.allow_adhoc``)—— 403。JWT 面照旧 ``adhoc_personal_token_only``
ERR_ADHOC_NOT_GRANTED = "adhoc_not_granted"        # 403
ERR_REGENERATE_REQUIRED = "regenerate_required"    # 409
ERR_TOKEN_LIMIT_REACHED = "token_limit_reached"    # 409
ERR_TOKEN_REVOKED = "token_revoked"                # 409
ERR_CALLBACK_HOST_NOT_ALLOWED = "callback_host_not_allowed"  # 422
#: M2b Q2:项目令牌负责人失格(空 / 已删 / 停用 / 已非项目管理员)—— 401
ERR_TOKEN_HOLDER_INVALID = "token_holder_invalid"

# §3.3 暂停原因(integration_tasks.paused_reason 面)—— 与错误码分立
PAUSE_TOKEN_REVOKED = "token_revoked"
PAUSE_TOKEN_INVALIDATED = "token_invalidated"
PAUSE_TOKEN_EXPIRED = "token_expired"
PAUSE_SCOPE_DENIED = "scope_denied"
PAUSE_RESOURCE_NOT_ALLOWED = "resource_not_allowed"
#: M2b Q2:项目令牌负责人失格 → 注册方实例暂停(换绑生效后复活)
PAUSE_TOKEN_HOLDER_INVALID = "token_holder_invalid"

#: 失效成因(§3.4 invalidate):password | deactivated | admin
REASON_PASSWORD = "password"
REASON_DEACTIVATED = "deactivated"
REASON_ADMIN = "admin"

PERSONAL_KIND = "personal"
#: M2b Q2 项目令牌:以「项目用户」权限访问单个项目;执行恒用项目凭证
PROJECT_KIND = "project"

LEGACY_TOKEN_MESSAGE = (
    "v4 仅接受 gtk_ 访问令牌;旧凭证(gic_/ggt_)已随 v3 存储移除,"
    "请在「个人设置 → 访问令牌」重新签发")


def now_utc() -> datetime:
    return datetime.now(UTC)


class TokenAuthError(Exception):
    """令牌认证失败 —— deps 层映射为 HTTP ``status_code`` + {code, message}。

    ``token`` 字段携带 hash 命中的令牌行(可能已吊销/失效):审计的
    ``inbound.denied`` 据此把被拒请求归到该令牌名下(§7.2)。
    """

    def __init__(self, status_code: int, code: str, message: str,
                 token: "AccessToken | None" = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.token = token


@dataclass
class Principal:
    """分流后的统一调用方身份(webhook v4 §2.1)。

    JWT:``token=None``、identity_mode=personal(前端发起,不回调);
    个人令牌:personal(属主 = 执行 owner,凭证取属主池)。
    项目令牌(M2b Q2):identity_mode=project;``user`` = 负责人(执行
    记录属主 / 审计 actor),``project_id`` = 区锁(只能引用本项目内容),
    凭证恒取项目池。
    (platform 取值随平台令牌退役;字段保留兼容入站协议。)
    """

    user: User
    identity_mode: str                 # personal | project
    token: AccessToken | None = None

    @property
    def is_token(self) -> bool:
        return self.token is not None

    @property
    def token_id(self) -> int | None:
        return self.token.id if self.token is not None else None

    @property
    def project_id(self) -> int | None:
        """项目令牌的所属项目(区锁 + 凭证池);个人令牌 / JWT 为 None。"""
        if self.token is not None and self.token.kind == PROJECT_KIND:
            return self.token.project_id
        return None


def is_project_token(tok: "AccessToken | None") -> bool:
    return tok is not None and tok.kind == PROJECT_KIND


def zone_locked_out(principal: "Principal", project_id: "int | None") -> bool:
    """项目令牌区锁(M2b Q2 单点):项目令牌只能引用**本项目**内容 ——
    私有区(含负责人的私有区)、其他项目、公共项目一律拒(调用方 404,
    不泄露存在性)。个人令牌 / JWT 恒 False。"""
    pid = principal.project_id
    return pid is not None and project_id != pid


async def holder_problem(db: AsyncSession, tok: AccessToken) -> "str | None":
    """项目令牌负责人派生判定(不落库):项目须为普通项目,问责主体
    (principal_id = 负责人,0075)须存在、启用、仍是该项目的项目管理员。
    返回失格文案;合格返回 None。"""
    from ..models.project import Project, ProjectMember

    proj = await db.get(Project, tok.project_id) if tok.project_id else None
    if proj is None or proj.kind != "normal":
        return "令牌所属项目不存在"
    holder = await db.get(User, tok.principal_id)
    if holder is None or not holder.is_active:
        return "令牌负责人已停用或被删除,待换绑负责人"
    role = (await db.execute(select(ProjectMember.role).where(
        ProjectMember.project_id == tok.project_id,
        ProjectMember.user_id == tok.principal_id))).scalar_one_or_none()
    if role != ProjectMember.ROLE_ADMIN:
        return "令牌负责人已不是项目管理员,待换绑负责人"
    return None


# ── 明文 / hash / hint(§4.1)────────────────────────────────────


def generate_plaintext() -> str:
    """明文 = ``gtk_`` + ``secrets.token_urlsafe(32)``(43 字符)。"""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def generate_callback_secret() -> str:
    """回调签名密钥(HMAC);与令牌明文同源随机,不用 gtk_ 前缀。"""
    return secrets.token_urlsafe(32)


def sha256_hex(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_hint_of(plaintext: str) -> str:
    """hint = 随机部分前 4 + ``…`` + 后 4(不含 gtk_ 前缀)。"""
    rand = plaintext[len(TOKEN_PREFIX):]
    return f"{rand[:4]}…{rand[-4:]}" if len(rand) >= 8 else rand


def valid_callback_path(path: str) -> bool:
    """回调路径只允许路径段:以 / 开头、不含协议/主机(§6)。

    ``RunRequest.callbackPath``、``TaskIn.callbackPath`` 共用同一判定 ——
    回调 URL 恒为「令牌 callback_url + 路径」,调用方不能钉任意绝对地址。
    (迁自 services/inbound_identity,v3 文件删除时随入本模块。)
    """
    return path.startswith("/") and "://" not in path


# ── 认证(§3.1 ①)───────────────────────────────────────────────


async def authenticate(db: AsyncSession, plaintext: str) -> Principal:
    """``gtk_…`` → :class:`Principal`;失败抛 :class:`TokenAuthError`。

    校验链:hash 命中 → 未吊销(吊销与不存在同为 401 ``token_invalid``,
    防探测)→ 未失效 → 未到期 → 按问责主体**当前**启用状态派生判定
    (未启用 → 401)。成功即回写 ``last_used_at``(60s 节流;单次轻提交)。
    平台令牌的 ``__platform__`` 用户映射分支随平台模式退役。
    """
    now = now_utc()
    tok = (await db.execute(select(AccessToken).where(
        AccessToken.token_hash == sha256_hex(plaintext),
    ))).scalar_one_or_none()
    if tok is None or tok.revoked_at is not None:
        raise TokenAuthError(
            401, ERR_TOKEN_INVALID, "访问令牌无效或已吊销", token=tok)
    if tok.invalidated_at is not None:
        raise TokenAuthError(
            401, ERR_TOKEN_INVALIDATED,
            f"访问令牌已失效({tok.invalidated_reason or 'unknown'})",
            token=tok)
    if ensure_aware(tok.expires_at) <= now:
        raise TokenAuthError(401, ERR_TOKEN_EXPIRED, "访问令牌已到期",
                             token=tok)

    if tok.kind == PROJECT_KIND:
        # M2b Q2:项目令牌 —— 负责人(= principal_id,0075)派生判定
        # (不落库;换绑后自动恢复)
        problem = await holder_problem(db, tok)
        if problem is not None:
            raise TokenAuthError(401, ERR_TOKEN_HOLDER_INVALID, problem,
                                 token=tok)
        holder = await db.get(User, tok.principal_id)
        _touch_last_used(tok, now)
        await _commit_touch(db)
        return Principal(user=holder, identity_mode=PROJECT_KIND, token=tok)
    if tok.kind != PERSONAL_KIND:
        # kind 只剩 personal / project(0038 删尽平台令牌)
        raise TokenAuthError(401, ERR_TOKEN_INVALID,
                             "令牌类型已退役", token=tok)
    user = await db.get(User, tok.principal_id)
    if user is None:
        raise TokenAuthError(401, ERR_TOKEN_INVALIDATED,
                             "令牌属主已被删除", token=tok)
    if not user.is_active:
        # 派生拒绝(不落库):停用时令牌本已落库失效,这里是第二道防线
        raise TokenAuthError(401, ERR_TOKEN_INVALIDATED,
                             "令牌属主已停用", token=tok)

    # last_used_at 节流回写:轻提交,失败不影响判定
    if _touch_last_used(tok, now):
        await _commit_touch(db)
    return Principal(user=user, identity_mode=tok.kind, token=tok)


def _touch_last_used(tok: AccessToken, now: datetime) -> bool:
    if (tok.last_used_at is None or (
            now - ensure_aware(tok.last_used_at)).total_seconds()
            > LAST_USED_THROTTLE):
        tok.last_used_at = now
        return True
    return False


async def _commit_touch(db: AsyncSession) -> None:
    try:
        await db.commit()
    except Exception as e:  # noqa: BLE001 — 观测面写失败不拦认证
        logger.warning("access_token: 观测面 commit 失败已回滚,认证不受影响:{}", e)
        await db.rollback()


# ── 范围(§3.1 ⑤ / §3.2 / §3.3 缺项分类)────────────────────────


@dataclass
class ScopeSets:
    """一次请求/任务用到的资源集合(§3.2)。"""

    aliases: list[str] = field(default_factory=list)   # 需在范围别名集内
    auths: list[str] = field(default_factory=list)     # 需在范围凭证集内(别名)
    #: 范围外目标(D15 只记录不拦截):直连地址 / 内置认证 / 白名单外策略
    out_of_scope: dict = field(default_factory=lambda: {
        "targets": [], "builtinAuths": [], "strategyEntries": []})


@dataclass
class ScopeMissing:
    """缺项(§3.3 #6 分类):对象存在但不在范围 = 未授权;已删除 = 不存在。"""

    kind: str        # alias | auth
    name: str        # 别名 / 凭证别名
    deleted: bool    # True = 对象已不存在;False = 未授权


def _missing_summary(missing: list[ScopeMissing]) -> str:
    parts = []
    for m in missing:
        label = "服务别名" if m.kind == "alias" else "凭证"
        parts.append(f"{label} {m.name}"
                     + ("(已被删除)" if m.deleted else "(未授权)"))
    return "、".join(parts)


def missing_hint(missing: list[ScopeMissing]) -> str:
    """缺项的处置文案(§3.3 表格,403/预检/任务详情/通知统一口径)。"""
    lines: list[str] = []
    unauthorized = [m.name for m in missing if not m.deleted]
    deleted_aliases = [m.name for m in missing
                       if m.deleted and m.kind == "alias"]
    deleted_auths = [m.name for m in missing
                     if m.deleted and m.kind == "auth"]
    if unauthorized:
        lines.append("令牌未授权:" + "、".join(unauthorized)
                     + "。编辑令牌范围加入后启动")
    if deleted_aliases:
        lines.append("、".join(deleted_aliases)
                     + " 已被删除:重建后加入令牌范围;或修改场景不再引用;"
                       "或解绑任务")
    if deleted_auths:
        lines.append("、".join(deleted_auths)
                     + " 已被删除:重建后加入令牌范围;或修改场景不再引用;"
                       "或解绑任务(重建凭证会触发复活钩子,但新凭证 id "
                     "不在范围内,仍需加入范围)")
    return "".join(lines)


async def load_scope(db: AsyncSession, token_id: int) -> tuple[set, set]:
    """范围行 → (别名集, 凭证 id 集)。对象删除时范围行已级联消失。"""
    rows = (await db.execute(select(AccessTokenScope).where(
        AccessTokenScope.token_id == token_id))).scalars().all()
    return ({r.alias_name for r in rows if r.alias_name is not None},
            {r.auth_id for r in rows if r.auth_id is not None})


async def check_scope(
    db: AsyncSession, token: AccessToken, owner_id: int,
    used: ScopeSets,
    scope: "tuple[set, set] | None" = None,
) -> "list[ScopeMissing] | None":
    """子集判定:全在范围内返回 None;否则返回缺项(按 §3.3 分类)。

    ``owner_id`` = 执行属主(= 令牌属主),凭证存在性按其凭证池判;
    项目令牌(M2b Q2)按**项目凭证池**判(``owner_id`` 不参与)。
    范围行按外键存:范围里没有 ≠ 对象不存在 —— 缺项逐个查对象表分类。

    ``scope`` 可传入预载的 (别名集, 凭证 id 集) 免重查(§3.2 单一实现:
    详情页/PUT 试算的逐任务预检与运行前复核同走本函数,不另起一份)。
    """
    if scope is not None:
        scope_aliases, scope_auths = scope
    else:
        scope_aliases, scope_auths = await load_scope(db, token.id)
    missing: list[ScopeMissing] = []

    for alias in sorted(set(used.aliases)):
        if alias in scope_aliases:
            continue
        from ..models.service_identity import ServiceIdentity
        exists = (await db.execute(
            select(ServiceIdentity.id).where(
                ServiceIdentity.alias_name == alias))).scalar() is not None
        missing.append(ScopeMissing("alias", alias, not exists))

    if used.auths:
        # used.auths 存身份条目名;范围存账户 id —— 按属主池把条目解析
        # 到**确定性命中账户**比对(对齐执行链
        # run_prepare._pick_account_deterministic 的同标签唯一优先口径
        # —— 此前按候选集任一命中放行,同引用多候选(唯一约束含 env_id
        # 允许并存)时执行可确定性选中范围外账户,构成越权窗口;旧注释
        # 「范围从严覆盖」与实现相反,已废。同名不同 id 的重建不继承
        # 授权,§4.1。)
        from ..models.auth_account import AuthAccount
        from ..models.service import Service
        from ..models.service_identity import ServiceIdentity
        from .run_prepare import _pick_account_deterministic, _pool_clause
        pool = _pool_clause(
            owner_id, token.project_id if is_project_token(token) else None)
        idents = (await db.execute(
            select(ServiceIdentity, Service.system).join(
                Service, Service.name == ServiceIdentity.base_service).where(
                ServiceIdentity.alias_name.in_(set(used.auths)))
        )).all()
        pool_accounts = (await db.execute(
            select(AuthAccount).where(pool))).scalars().all()
        picked_id: dict[str, int | None] = {}
        for ident, sysname in idents:
            # 候选收集与执行单源同形:username 支路
            # 须带 ref_username 非空守卫 —— 空 ref_username 的 username
            # 条目按 default 口径解析(_resolve_identities 同款),否则该
            # 形态下候选恒空 → 鉴权比对被跳过,D1 窗口潜伏重开。
            if ident.ref_mode == "username" and ident.ref_username:
                cands = [a for a in pool_accounts
                         if a.system == sysname
                         and a.username == ident.ref_username]
            else:
                cands = [a for a in pool_accounts
                         if a.system == sysname and a.is_default]
            acc = _pick_account_deterministic(cands, ident.env_id)
            picked_id[ident.alias_name] = acc.id if acc is not None else None
        for alias in sorted(set(used.auths)):
            acc_id = picked_id.get(alias)
            if acc_id is None:
                # 池内无该条目的确定性可取用账户(缺账户/多候选歧义)——
                # 授权面无从谈起(范围只覆盖存在的账户;缺账户由执行链
                # S5/集成 missing 报,歧义由执行链 409 account_ambiguous
                # 收口,两处均 fail-closed)
                continue
            if acc_id in scope_auths:
                continue
            # 确定性命中账户不在范围 = 未授权(原码误引
            # 未定义名 rid → 复核路径 NameError 的缺陷已修;auth 支路无
            # 「已删除」分类 —— 账户删除即解析不出,走上句跳过)
            missing.append(ScopeMissing("auth", alias, False))
    return missing or None


# ── 集合计算(§3.2)—— 执行、注册、预检、定时复核共用 ────────────


async def used_sets_for_definition(
    db: AsyncSession, definition: dict,
    bindings: dict[str, dict] | None = None,
    *, project_id: int | None,
    extra_scan_nodes: list | None = None,
    lookup: dict[str, str] | None = None,
) -> ScopeSets:
    """场景执行/任务注册的资源集合(§3.2 表第一列)。

    * 别名集 = ``referenced_services(steps)`` 中经第 ③ 层(别名
      base_url)解析的服务键;经 ①(方案绑定 url)/②(场景 authored)
      层直连的服务进**范围外标记**(D15:记录不拦截);
    * 凭证集 = ``exec_auth_aliases_of_definition``(模板扫描 ∪ 绑定
      authAlias ∪ 别名默认,扫描源含 setup/teardown)∪ 注入条目物化
      (``extra_scan_nodes`` 传入,routes 面按需);
    * 内置认证(``config.users`` 键)与白名单外 setup/teardown 策略
      条目只记录不拦截。

    ``lookup`` = 换算表(声明名 → 实际取用的条目;调用面按选定的执行
    配置行算好传入,2026-12-17 映射来源第一步 / 第八份评审):凭证集
    比对的是最终身份 —— 参与者标签不是登记条目,不折的话范围比对会
    跳过它(未登记名不参与比对),映射到范围外条目也被放行;执行配置的
    旧换用同理(此前「令牌面不吃换用」的注释自 0072 令牌面可选执行
    配置起已不成立:比对的是声明名、装载的是换用目标)。表里是生效
    上下文的整份 ``slot_map`` —— 旧换用 ∪ 参与者映射。
    """
    from . import service_aliases
    from .auth_ref_scan import scan_auth_aliases
    from .run_materialize import referenced_services


    defn = definition or {}
    steps = defn.get("steps") or []
    cfg = defn.get("config") or {}
    bindings = bindings or {}
    referenced = referenced_services(steps)
    # 架构终态(2026-11-21):② authored 直连层退役 —— 引用键一律按
    # 「别名形态」进令牌范围(直连/范围外标记随层退役);③ 地址
    # 不影响集合归属(按环境的部署地址只决定 URL,不决定「是否别名
    # 形态引用」),故不查部署表。
    alias_set = set(referenced)
    aliases = sorted(alias_set)
    # ② 直连层的范围外标记随层退役:out_targets 恒空。
    out_targets: list[dict] = []
    builtin = cfg.get("users") if isinstance(cfg.get("users"), dict) else {}
    auths = await service_aliases.exec_auth_aliases_of_definition(
        db, defn, bindings)
    if extra_scan_nodes:
        auths = list(dict.fromkeys(
            [*auths, *scan_auth_aliases(extra_scan_nodes)]))
    if lookup:
        auths = list(dict.fromkeys(lookup.get(a, a) for a in auths))
    # 白名单外 setup/teardown 条目(同源 _SAFE_STRATEGY_KINDS;个人模式
    # 只记录,平台模式另由只读闸拒绝 D30)
    from .integration_runner import _SAFE_STRATEGY_KINDS
    unsafe_entries = [
        {"slot": slot, "kind": str(e.get("kind") or "?")}
        for slot, entries in (
            ("setup", (cfg.get("setup") or [])),
            ("teardown", (cfg.get("teardown") or [])))
        for e in (entries if isinstance(entries, list) else [])
        if isinstance(e, dict)
        and str(e.get("kind") or "") not in _SAFE_STRATEGY_KINDS
    ]
    return ScopeSets(
        aliases=aliases, auths=auths,
        out_of_scope={"targets": out_targets,
                      "builtinAuths": sorted(str(k) for k in builtin),
                      "strategyEntries": unsafe_entries})


async def used_sets_for_adhoc(
    db: AsyncSession, steps: list, *, lookup: dict[str, str] | None = None,
) -> ScopeSets:
    """临时调用的资源集合(§3.2 表第二列):别名集 = ``steps[].service``
    (必为别名,``adhoc_run`` 校验链保证);凭证集 = 别名表凭证默认(
    ``build_adhoc_payload`` 的 credential_by_service 即该面),按
    ``lookup``(执行配置的换用表,声明条目 → 换用条目;``adhoc_run.
    prepare_adhoc`` 返回的那一份,2026-12-17 第八份评审)折成最终身份
    —— 与场景面同一个口径:装载的身份必须在范围内;无范围外标记(请求
    钉不了任何 URL/凭证)。"""
    from . import service_aliases

    names = list(dict.fromkeys(
        str(st.get("service")).strip() for st in steps
        if isinstance(st, dict) and st.get("service")))
    auths: list[str] = []
    if names:
        hits = await service_aliases.credential_aliases_for(db, names)
        auths = sorted(set(hits.values()))
    if lookup:
        auths = sorted({lookup.get(a, a) for a in auths})
    return ScopeSets(
        aliases=names, auths=auths,
        out_of_scope={"targets": [], "builtinAuths": [],
                      "strategyEntries": []})


# ── 管理权(§5.1 can_manage / §2.3 矩阵)────────────────────────


def can_manage(user: User, token: AccessToken) -> bool:
    """写面管理权(与路由 ``_require_manage`` 同口径):
    属主(任意角色)∨ users.manage(管理面)。消费面:run_precheck 的
    tokenId 预检(user 属主自己的令牌可按其范围预检)。
    平台令牌分支随平台模式退役。

    项目令牌(授权体系 1c / B16,D12):运行面与管理面同口径,只认负责人
    (= principal_id,0075)本人 —— 不再放行平台 admin:管理面路由本就「Admin+
    不旁路」,两处口径相反时,非成员的平台 admin 能按任意项目令牌的范围做
    预检。完整管理面在 /projects/{pid}/tokens(项目管理员)。"""
    from ..routers._ownership import has_capability

    if is_project_token(token):
        return user.id == token.principal_id
    return user.id == token.principal_id or has_capability(
        user, "users.manage")


def can_view(user: User, token: AccessToken) -> bool:
    """读面:自己的令牌。authz W4:super_admin 越属主旁路删除 ——
    他人个人令牌对 admin/super_admin 同样不可见,排查走审计。
    项目令牌:负责人本人(同 :func:`can_manage`;B16 起不再放行平台 admin,
    投递面 ``webhook_deliveries`` 以此为闸)。"""
    if is_project_token(token):
        return user.id == token.principal_id
    return token.principal_id == user.id


# ── 回调主机白名单(§6)─────────────────────────────────────────


def _host_allowed(host: str, allowlist: list[str]) -> bool:
    """后缀通配按点边界:``*.internal`` 命中 ``a.internal``/``a.b.internal``,
    不命中 ``internal``/``evilinternal``;比较前小写、去末尾点。"""
    h = (host or "").strip().lower().rstrip(".")
    if not h:
        return False
    for pattern in allowlist:
        p = pattern.strip().lower().rstrip(".")
        if not p:
            continue
        if p.startswith("*."):
            base = p[2:]
            if h != base and h.endswith("." + base):
                return True
        elif h == p:
            return True
    return False


def callback_allowlist() -> list[str]:
    raw = getattr(settings, "CALLBACK_HOST_ALLOWLIST", "") or ""
    return [x.strip() for x in raw.split(",") if x.strip()]


def check_callback_url(url: str) -> "tuple[bool, str]":
    """保存与投递共用的地址检查:主机在白名单内。

    返回 (是否允许, 规范化主机)。空白名单 = 不允许任何回调地址(令牌
    仍可轮询使用)。URL 形态先校验(http/https + 有主机)。
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return False, ""
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme not in ("http", "https") or not host:
        return False, host
    return _host_allowed(host, callback_allowlist()), host


async def host_is_private(host: str) -> bool:
    """投递前地址检查(§6):解析结果落在 loopback / link-local /
    0.0.0.0 / ::1 即拒。解析失败同样拒(fail-closed)。

    DNS 解析走事件循环的 ``getaddrinfo``(调用方
    是异步投递循环,同步 ``socket.getaddrinfo`` 会阻塞整个循环)。"""
    import asyncio

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None)
    except OSError:
        return True
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if (ip.is_loopback or ip.is_link_local or ip.is_unspecified
                or ip == ipaddress.ip_address("169.254.169.254")):
            return True
    return False


# ── 令牌 → 任务的暂停 / 恢复联动(§3.3/§3.4)────────────────────


def remap_detach_pause(sub, message: str, *,
                       keep_running_since: bool = False) -> None:
    """§3.6 订阅暂停规则(单一实现;解绑 D26 与删除用户处置共用;
    0071 起作用对象是订阅行):

    未暂停的置 manual;成因依赖令牌的暂停(``token_*`` 与
    ``resource_not_allowed`` —— 后者的作用条件就是 ``tpl.token_id``
    非空)改为 manual(token_id 已置空,成因不再成立);其余已暂停
    原因(scope_denied 等)原样保留,不用 manual 覆盖掉真实成因。

    UPC 3B 取消位接线:名下有非终态 Execution 的订阅暂停时保留
    ``running_since``(调用方传 ``keep_running_since=True``),由收口
    侧保留暂停、在飞执行按撤销协作取消。"""
    if sub.state != "paused":
        sub.state = "paused"
        sub.paused_reason = "manual"
        sub.last_error = message
        if not keep_running_since:
            sub.running_since = None
    elif sub.paused_reason.startswith("token_") \
            or sub.paused_reason == PAUSE_RESOURCE_NOT_ALLOWED:
        sub.paused_reason = "manual"
        sub.last_error = message


async def registrant_subscription(db: AsyncSession, tpl) -> object | None:
    """注册方(模板属主 = 令牌属主)自己的订阅 —— #1–#4/#6 的作用域
    (§3.3)。只读,不播种;其他订阅者不在列。"""
    from ..models.integration_subscription import IntegrationSubscription

    if tpl.owner_id is None:
        return None
    return (await db.execute(select(IntegrationSubscription).where(
        IntegrationSubscription.template_id == tpl.id,
        IntegrationSubscription.holder_id == tpl.owner_id))).scalar()


async def token_task_instances(
    db: AsyncSession, tok: AccessToken,
) -> "list[tuple[object, object]]":
    """该令牌注册方自己的订阅(#1–#4/#6 作用域,§3.3):holder = 模板
    属主(= 令牌属主)的订阅。其他订阅者不在列。
    """
    from ..models.integration_task import IntegrationTask

    tpls = (await db.execute(select(IntegrationTask).where(
        IntegrationTask.removed_at.is_(None),
        IntegrationTask.token_id == tok.id))).scalars().all()
    out: list[tuple[object, object]] = []
    for tpl in tpls:
        sub = await registrant_subscription(db, tpl)
        if sub is not None:
            out.append((tpl, sub))
    return out


async def _subscription_slot_map(
    db: AsyncSession, sub, tpl, scen, scheme, bindings: dict,
) -> dict[str, str]:
    """注册方自己的订阅在运行期会用的换算表(声明名 → 最终身份:执行配置
    的旧换用 ∪ 参与者映射),解析与派发段同一实现
    (``integration_context.resolve_subscription_context``,台账 §3.159)。
    上下文解析出了领域错误(配置行不可用 / 换用或映射失效)→ 空表:派发段
    按 precheck_config 收口,这里不抢先报;其余异常(基础设施故障)不吞。"""
    from ..services.integration_context import resolve_subscription_context

    return (await resolve_subscription_context(
        db, scen, holder_id=sub.holder_id,
        exec_config_id=sub.exec_config_id, scheme=scheme, bindings=bindings,
        config_project_id=tpl.project_id)).slot_map


#: :func:`registrant_scope_sets` 的 ``sub`` 缺省值:没传 = 在函数里取订阅行
_UNSET: object = object()


async def registrant_scope_sets(
    db: AsyncSession, tpl, definition: dict, bindings: dict, *,
    project_id: int | None, tok: AccessToken | None = None,
    sub: object = _UNSET, scen=None, scheme=None,
) -> ScopeSets:
    """令牌注册的模板在运行期会用到的资源集合 —— 与派发前复核 #6 同口径
    (令牌页逐任务预检、保存面范围闸共用;2026-12-19,台账 §3.119):

    * 换算表按注册方自己的订阅**当前**的生效执行上下文折 —— 装载用的
      就是它(§3.111 给库场景与临时调用定下的同一口径;台账 §3.159 起含
      参与者映射)。注册方没有订阅行(退订之后,或创建面的播种没成 ——
      普通项目模板创建时会给属主播种一条确认订阅)、或上下文解析出了
      领域错误(配置行 / 换用目标 / 参与者映射已不可用)= 不折,按声明名
      比,与此前相同:后一种情形派发段会收口,走不到装载;
      ``scen`` / ``scheme`` = 这份上下文按哪个场景、哪一份方案解析
      (调用方定方案的那一步已经取到,与绑定同一份);
    * 订阅用项目凭证而令牌是个人令牌时不比凭证集(账户取自项目池;复核
      #6 的同一条规则)。``tok`` 为 None = 只折换算表,不带这条规则。
    * ``sub``:调用方已经取过注册方自己的订阅行就传进来(令牌页定方案
      时取过一次),没传才在这里取 —— 同一次请求里只读一遍。
    """
    if sub is _UNSET:
        sub = await registrant_subscription(db, tpl)
    lookup: dict[str, str] = {}
    if sub is not None:
        lookup = await _subscription_slot_map(
            db, sub, tpl, scen, scheme, bindings)
    used = await used_sets_for_definition(
        db, definition, bindings, project_id=project_id, lookup=lookup)
    if (sub is not None and tok is not None
            and sub.credential_source == "project"
            and not is_project_token(tok)):
        used.auths = []
    return used


async def pause_token_instances(
    db: AsyncSession, tok: AccessToken, paused_reason: str, message: str,
) -> list[dict]:
    """令牌失效/吊销/停用 → 暂停注册方订阅 + ``integration.paused``
    回调 + 通知(点对点发令牌属主)。

    已暂停的订阅不动(不覆盖真实成因)。调用方负责 commit。UPC 3B
    取消位接线:名下有非终态 Execution 的订阅保留 ``running_since``、
    清 due,返回值带 ``open_executions``(非终态执行 id 列表)—— 调用
    方在提交后经统一取消入口(:func:`integration_dispatch.
    cancel_open_executions`)置取消位。
    """
    from ..core.timeutil import iso_utc_z
    from ..services.integration_dispatch import open_execution_ids
    from ..services.webhook_outbox import enqueue_integration_event

    pairs = await token_task_instances(db, tok)
    names: list[dict] = []
    open_executions: list[int] = []
    now = now_utc()
    for tpl, sub in pairs:
        if sub.state == "paused":
            continue
        sub.state = "paused"
        sub.paused_reason = paused_reason
        sub.last_error = message[:500]
        ids = await open_execution_ids(db, sub.id)
        if ids:
            # 在飞腿:清 due、保留 running_since(收口侧保留暂停)
            sub.next_run_at = None
            open_executions.extend(ids)
        else:
            sub.running_since = None
        try:
            await enqueue_integration_event(
                db, tpl, sub, event_type="integration.paused",
                fields={"reason": paused_reason, "message": message[:500],
                        "at": iso_utc_z(now)})
        except Exception as e:  # noqa: BLE001 — 回调构造失败不拦暂停(S4)
            logger.warning("access_token: 暂停回调构造失败,暂停面继续:{}", e)
        names.append({"id": tpl.id, "name": tpl.name})
    # D33:admin 强制失效的处置说明必须到达属主 —— 即使没有暂停的任务
    # 也发通知(空任务面去掉任务列表段)。
    label = "、".join(f"「{n['name']}」" for n in names)
    title = ("访问令牌「" + tok.name + "」" +
             ("已吊销" if paused_reason == PAUSE_TOKEN_REVOKED else "已失效")
             + (f",{len(names)} 个任务暂停" if names else ""))
    body = message + (f";任务:{label}" if names else "")
    from ..services.notifications import create_notification
    try:
        recipient = tok.principal_id
        link = ("/profile#tokens" if tok.kind == PERSONAL_KIND
                else f"/projects/{tok.project_id}?tab=tokens")
        if recipient is not None:
            await create_notification(
                db, user_id=recipient, type_="integration",
                title=title, body=body, link=link)
    except Exception as e:  # noqa: BLE001 — 通知是增强(D33 处置说明)
        logger.warning("access_token: 令牌失效属主通知失败,主面继续:{}", e)
    return {"names": names, "open_executions": open_executions}


async def revive_token_tasks(db: AsyncSession, tok: AccessToken) -> None:
    """续期/重新生成 → 该令牌注册的 token_expired / token_invalidated
    暂停订阅自动恢复(§3.3 自动恢复,复活钩子同一机制)。best-effort。"""
    from ..services import integration_runner

    try:
        await integration_runner.revive_paused_instances(token_id=tok.id)
    except Exception as e:  # noqa: BLE001 — 恢复失败不影响主操作
        logger.warning("access_token: 令牌 {} 注册实例恢复失败:{}", tok.id, e)


# ── 状态机(§3.4)───────────────────────────────────────────────


def expire_at(ttl_days: int) -> datetime:
    return now_utc() + timedelta(days=max(1, min(int(ttl_days),
                                                 TOKEN_MAX_TTL_DAYS)))


def ensure_active_for_write(tok: AccessToken) -> None:
    """已吊销令牌只读:写操作一律 409(路由层调;再吊销幂等除外)。"""
    if tok.revoked_at is not None:
        raise TokenAuthError(
            409, ERR_TOKEN_REVOKED,
            "令牌已吊销(终态只读);在途回调照常投递,回调地址不可再改")


def rotate_plaintext(tok: AccessToken) -> str:
    """重新生成:新明文、新 hash、新 hint(三者一起换)。不落库。"""
    plaintext = generate_plaintext()
    tok.token_hash = sha256_hex(plaintext)
    tok.token_hint = token_hint_of(plaintext)
    return plaintext


def secret_usable(tok: "AccessToken") -> bool:
    """派生提示「签名密钥不可用」:已设密钥但解不开(FERNET_KEY 轮换)。"""
    if not tok.callback_secret:
        return False
    try:
        fernet_decrypt(tok.callback_secret)
        return True
    except ValueError:
        return False


def decrypt_secret(tok: AccessToken) -> "str | None":
    if not tok.callback_secret:
        return None
    try:
        return fernet_decrypt(tok.callback_secret)
    except ValueError:
        return None


def encrypt_secret(plain: str) -> str:
    return fernet_encrypt(plain)
