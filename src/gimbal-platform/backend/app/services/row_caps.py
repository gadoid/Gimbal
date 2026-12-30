"""行能力位求值(授权体系实现方案 §3.6):登记是求值的全部依据。

    行能力位 = 上界非拒绝(表 C:DIRECT 或 ROW)
            ∧ 行级授权条件(该动作的完整条件,始终求值)
            ∧ 主体类型收窄(令牌只操作本令牌注册的行;只收 JWT 的位对令牌恒假
              —— ``authz.row_rules.TOKEN_NARROWING`` / ``JWT_ONLY``)
            ∧ 类型开关(policies.ROW_FEATURES / ROW_TYPE_SWITCH,§7 L3)
            ∧ 生命周期(上界那个键在表 C 的档,§3.5)

每一位的项目级上界与行级授权条件登记在 ``app.authz.row_rules``(**改一格
就是一次产品决定**);这里只解释登记:表 B 谓词走 ``_ownership.can_pure``
单源,上界与生命周期走表 C,行事实按类型读行(读取器)或由 ``attach`` 批量
装载。切片 2b 之前这里按手写谓词算、与登记靠守卫对拍;现在没有第二份。

只投影、不新增授权逻辑:这里为 True 的格,对应端点以同一主体调用**不得**
返回 403 / 404 鉴权类错误(守卫 tests/test_row_capabilities_consistency)。
资源态的禁用(套件空成员 / 草稿 / 被引用 / 在飞)不进能力位 —— 由端点回
409 / 422,前端按行字段置灰并说明原因;并进位里的只有语义上无对象可做
的下架(没有公共副本),以及方案 §4.6 逐位点名登记的几位(待审批、未吊销、
未软删)。

取数:``attach`` 每请求一次取上下文(会话缓存)、行所属项目(一条批量
查询)与该类型的跨行事实(批量装载器,不逐行打库)。

执行记录是例外:它**先定域,再求值** —— 上界所读的项目由定域函数给(个人域
的执行没有项目,读表 C 的「无项目」列;重跑读目标当前所在的项目),所以
``attach`` 不接这一类,由 ``services/execution_access`` 按位调 :func:`bit`
(同一个公式、同一份登记)。
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.behaviors import PersonalScope, ProjectScope, hit, upper
from ..authz.context import AuthzContext
from ..authz.row_rules import JWT_ONLY, ROW_RULES, TOKEN_NARROWING, eval_cond
from ..authz.subjects import USER, Subject, subject_of
from ..models.project import Project
from ..policies import row_feature_enabled
from ..routers._ownership import can_pure, holder_matches, is_row_owner, is_row_owner_id


def _actor(user: Any) -> Any:
    """表 B 与主体映射要的 ``User``:入站分流面传来的是 ``Principal``。"""
    return user.user if hasattr(user, "identity_mode") else user


def _subject(user: Any) -> Subject:
    """求值用的主体:``User`` 或 ``Principal`` 都认。入站分流的 ``Principal``
    要原样映射 —— 令牌身份(主体类型收窄的依据)在 ``Principal`` 上,只取它的
    ``user`` 就丢了。"""
    return subject_of(user)


def initiated_token(subject: Subject, _user: Any, row: Any) -> bool:
    """行事实「发起令牌」:这条执行由主体的这枚令牌发起(读取器的三参形态)。"""
    return row.token_id is not None and row.token_id == subject.token_id


def _project_admin(subject: Subject, project: Any, *, personal: bool,
                   ctx: AuthzContext) -> bool:
    """内置行事实「项目管理员」(``authz.row_rules.ROW_FACTS``,与 ``bound_direct``
    同一类:主体 × 项目的关系,不是行上的列):普通项目 = 表 B 谓词 ``pad``;私有
    空间没有项目角色,属主即管理员(谓词 ``o``);个人域(无项目的执行)上界那一关
    本来就只放属主,算真;公共库没有项目管理员(``pad`` 在那里不命中)。"""
    if personal:
        return True
    scope = ProjectScope(project)
    return hit("o" if getattr(project, "kind", None) == Project.KIND_PRIVATE else "pad",
               subject, scope, ctx)


#: 行事实读取器:对象类型 → 事实名 → (主体, User, 行) → bool。只登记看行
#: 自身就能回答的事实;要跨行取数的(原件有没有公共副本……)由 ``attach``
#: 的批量装载器装好,求值时经 ``loaded`` 传入,同名以装载的为准。
_FACT_READERS: dict[str, dict[str, Callable[[Subject, Any, Any], bool]]] = {
    "scenario": {
        "row_owner": lambda _s, user, row: is_row_owner(user, row),
        "has_original": lambda _s, _u, row: row.forked_from_id is not None,
    },
    "suite": {
        "row_owner": lambda _s, user, row: is_row_owner(user, row),
        "has_original": lambda _s, _u, row: row.forked_from_id is not None,
    },
    "project_token": {
        "unrevoked": lambda _s, _u, row: row.revoked_at is None,
        "pending_holder_self": lambda s, _u, row: row.holder_pending_id == s.id,
    },
    "promotion": {
        "pending": lambda _s, _u, row: row.status == "pending",
        "applicant_self": lambda s, _u, row: row.applicant_id == s.id,
    },
    "join_request": {
        "pending": lambda _s, _u, row: row.status == "pending",
        "applicant_self": lambda s, _u, row: row.user_id == s.id,
    },
    "integration_template": {
        "not_removed": lambda _s, _u, row: row.removed_at is None,
        "registered_token": lambda s, _u, row: (
            s.token_id is not None and row.token_id == s.token_id),
    },
    # 执行记录:发起的那枚令牌 / 发起人本人(重跑的两个跨行事实没有读取器,
    # 由执行面批量装载后经 ``loaded`` 传入)
    "execution": {
        "initiated_token": initiated_token,
        "initiator_self": lambda s, user, row: (
            initiated_token(s, user, row) if s.kind != USER
            else is_row_owner_id(user.id, row)),
    },
}


@dataclass(frozen=True)
class RowCaps:
    """一行的求值结果:能力位 + 装载的跨行事实。"""

    capabilities: dict[str, bool]
    facts: Mapping[str, bool]

    @property
    def has_public_copy(self) -> bool:
        """场景 / 场景集:原件有没有公共副本(发布文案「发布 / 更新公共版」
        用)。"""
        return bool(self.facts.get("has_public_copy"))


def fact(
    user: Any, obj_type: str, name: str, row: Any, *,
    loaded: Mapping[str, bool] | None = None,
) -> bool:
    """单个行事实的读取入口(``bit`` 的组成块,也给按域求值的执行面用):
    ``loaded`` 里有的以它为准,否则读该类型的读取器。既没装载也没有读取器的
    行事实是编码错误,即刻 ``KeyError``。"""
    if loaded and name in loaded:
        return loaded[name]
    reader = _FACT_READERS.get(obj_type, {}).get(name)
    if reader is None:
        raise KeyError(
            f"行事实 {name!r} 在 {obj_type} 上既没有装载,也没有读取器")
    return bool(reader(_subject(user), _actor(user), row))


def bit(
    user: Any, obj_type: str, feature: str, row: Any, *,
    project: Any | None, ctx: AuthzContext,
    loaded: Mapping[str, bool] | None = None,
    _cache: dict[Any, tuple[bool, bool, bool]] | None = None,
) -> bool:
    """单个位的求值(``evaluate`` 的组成块),按 §3.6 的公式。

    ``project`` 是上界所读的项目:行所属项目(只读 ``id`` / ``kind`` /
    ``owner_id`` / ``status``,不要求是 ORM 实例)、``authz.behaviors.PERSONAL``
    (个人域的执行:读表 C 的「无项目」列,没有类型开关,也没有生命周期),或
    ``None`` = 定位失败 → 假(默认拒绝)。执行记录先定域再求值,重跑的上界读
    目标当前所在的项目,所以由执行面按位调这里;其余类型走 :func:`evaluate`。
    """
    if project is None:
        return False
    rule = ROW_RULES[obj_type][feature]
    actor = _actor(user)
    subject = _subject(user)
    personal = isinstance(project, PersonalScope)
    facts: dict[str, bool] = dict(loaded or {})

    def table_b(verb: str) -> bool:
        return can_pure(actor, obj_type, verb, row,
                        public_project_id=ctx.public_project_id,
                        project_roles=ctx.project_roles,
                        private_project_ids=ctx.private_project_ids)

    def read(name: str) -> bool:
        return fact(user, obj_type, name, row, loaded=facts)

    # 主体类型收窄(方案 §3.6 公式的第三项):登记了收窄的类型上,令牌主体只能
    # 操作本令牌注册或发起的行 —— 不是自己注册的,位为假。没有登记收窄的类型
    # 照旧按令牌属主求值(那些行上没有「哪枚令牌」这回事)。只收 JWT 的位对
    # 令牌恒假
    narrowing = TOKEN_NARROWING.get(obj_type)
    if (narrowing is not None and subject.kind != USER
            and not read(narrowing)):
        return False
    if subject.kind != USER and feature in JWT_ONLY.get(obj_type, ()):
        return False

    # 上界、生命周期、是否直接命中:表 C 的结论以布尔形态出包(三态不外泄)
    cache = {} if _cache is None else _cache
    hit = cache.get(rule.bound)
    if hit is None:
        hit = cache[rule.bound] = upper(rule.bound, subject, project, ctx)
    allowed, life_frozen, direct = hit
    facts["bound_direct"] = direct
    facts["project_admin"] = _project_admin(subject, project, personal=personal, ctx=ctx)
    in_public = (not personal and ctx.public_project_id is not None
                 and getattr(row, "project_id", None) == ctx.public_project_id)
    return bool(
        allowed
        and not life_frozen
        and (personal or row_feature_enabled(obj_type, feature, project.kind))
        and eval_cond(rule.row, table_b=table_b, fact=read, in_public=in_public))


def evaluate(
    user: Any, obj_type: str, row: Any, *,
    project: Any | None, ctx: AuthzContext,
    loaded: Mapping[str, bool] | None = None,
    _cache: dict[Any, tuple[bool, bool, bool]] | None = None,
) -> dict[str, bool]:
    """纯函数求值(上下文可注入,与 ``can_pure`` 同口径):一行全部的位。

    ``user`` 是 ``User`` 或入站分流的 ``Principal``(令牌身份要留着给主体
    类型收窄),``project`` 是行所属项目(只读 ``id`` / ``kind`` / ``owner_id`` /
    ``status``,不要求是 ORM 实例),``None`` = 项目行缺失的悬空对象 → 全 False
    (默认拒绝)。``loaded`` 是 ``attach`` 批量装载的跨行事实。未登记的对象
    类型、既没装载也没有读取器的行事实,都是编码错误,即刻 ``KeyError``。
    """
    rules = ROW_RULES[obj_type]
    if project is None:
        return dict.fromkeys(rules, False)
    return {feature: bit(user, obj_type, feature, row, project=project, ctx=ctx,
                         loaded=loaded, _cache=_cache)
            for feature in rules}


# ── 批量求值 ──────────────────────────────────────────────────────────

class RowType(NamedTuple):
    """一种带能力位的行:回包按什么键取、行挂在哪个项目、跨行事实怎么
    批量装载(``None`` = 没有跨行事实)。"""

    key: Callable[[Any], Any]
    project_id: Callable[[Any], int | None]
    load: (Callable[[AsyncSession, Subject, list[Any]],
                    Awaitable[dict[Any, Mapping[str, bool]]]] | None)


async def _public_copies(
    db: AsyncSession, obj_type: str, rows: list[Any],
) -> set[Any]:
    if obj_type == "scenario":
        from . import scenario_store

        return set(await scenario_store.find_public_copies(
            db, [r.scenario_id for r in rows]))
    from . import suite_copy

    return set(await suite_copy.find_public_suite_copies(
        db, [r.id for r in rows]))


async def _load_public_copies(
    db: AsyncSession, _subject: Subject, rows: list[Any], *, obj_type: str,
) -> dict[Any, Mapping[str, bool]]:
    copies = await _public_copies(db, obj_type, rows)
    out: dict[Any, Mapping[str, bool]] = {}
    for r in rows:
        key = r.scenario_id if obj_type == "scenario" else r.id
        out[key] = {"has_public_copy": key in copies}
    return out


async def _load_config_references(
    db: AsyncSession, _subject: Subject, rows: list[Any],
) -> dict[Any, Mapping[str, bool]]:
    """账户组合「改 / 换默认」的位看「有没有被执行配置引用」(改造计划 S09 评审项):
    一条 group by 取这批组合各自被几套配置引用(``services.account_combo.
    config_reference_counts``,列表的 ``configReferenceCount`` 同一做法)。不逐行打库。"""
    from . import account_combo as combo_svc

    counts = await combo_svc.config_reference_counts(db, [r.id for r in rows])
    return {r.id: {"config_unreferenced": counts.get(r.id, 0) == 0} for r in rows}


async def _load_my_subscriptions(
    db: AsyncSession, subject: Subject, rows: list[Any],
) -> dict[Any, Mapping[str, bool]]:
    """集成模板订阅面的位(立即执行、暂停、退订、启动)看「我的那份订阅」:一条
    IN 查询取这些模板下的订阅行(模板 id、持有人),持有人是不是本人经
    ``_ownership.holder_matches`` 单点判(属主比较冻结守卫:这里不直接写持有人
    等值比较)。不逐行打库。"""
    from ..models.integration_subscription import IntegrationSubscription

    pairs = (await db.execute(select(
        IntegrationSubscription.template_id, IntegrationSubscription.holder_id
    ).where(IntegrationSubscription.template_id.in_([r.id for r in rows])))).all()
    mine = {template_id for template_id, holder in pairs
            if holder_matches(holder, subject.id)}
    return {r.id: {"holder_subscribed": r.id in mine} for r in rows}


_ROW_TYPES: dict[str, RowType] = {
    "scenario": RowType(
        key=lambda r: r.scenario_id, project_id=lambda r: r.project_id,
        load=lambda db, s, rows: _load_public_copies(db, s, rows, obj_type="scenario")),
    "suite": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id,
        load=lambda db, s, rows: _load_public_copies(db, s, rows, obj_type="suite")),
    "project_token": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "promotion": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "join_request": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    # 三类项目配置行:资源态(被引用 / 被绑定 / 在用)不进位,由端点回 409 / 422
    # —— 唯一的例外是账户组合的「改 / 换默认」:有没有被执行配置引用进位(产品
    # 决定,改造计划 S09 评审项;批量装载 config_unreferenced)
    "project_credential": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "exec_config": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "account_combo": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id,
        load=_load_config_references),
    # 集成模板:订阅面的位要「我的那份订阅」,批量装载
    "integration_template": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id,
        load=_load_my_subscriptions),
    # 执行记录不在这里登记:它先定域再求值(个人域没有项目,重跑的上界读目标
    # 当前所在的项目),批量求值在 services/execution_access.action_capabilities
    # —— 按域调同一个位的求值(bit)
}


def row_type(obj_type: str) -> RowType:
    """该对象类型的批量装载登记;没登记即刻 ``KeyError``(与 ``evaluate``
    同口径)—— 新类型只登记位、不接批量装载,列表会退化成逐行求值。"""
    spec = _ROW_TYPES.get(obj_type)
    if spec is None:
        raise KeyError(f"unknown row object: {obj_type!r}(批量装载未登记)")
    return spec


async def attach(
    db: AsyncSession, user: Any, rows: list[Any], obj_type: str,
) -> dict[Any, RowCaps]:
    """批量求值:``{行键: RowCaps}``(场景 = scenario_id,其余 = id)。
    上下文走会话缓存;行所属项目一条批量查询;跨行事实由该类型的装载器
    批量取。"""
    if not rows:
        return {}
    spec = row_type(obj_type)
    # 主体原样交给求值:入站分流的 ``Principal`` 上的令牌身份是主体类型收窄的
    # 依据,在这里脱成 ``User`` 就丢了(令牌会在列表里看到 JWT 专属位为真)
    subject = _subject(user)
    ctx = await AuthzContext.load(db, subject)
    pids = {pid for r in rows if (pid := spec.project_id(r)) is not None}
    projects = {
        p.id: p for p in (await db.execute(
            select(Project).where(Project.id.in_(pids)))).scalars().all()
    } if pids else {}
    loaded = await spec.load(db, subject, rows) if spec.load else {}
    cache: dict[Any, dict[Any, tuple[bool, bool, bool]]] = {}
    out: dict[Any, RowCaps] = {}
    for r in rows:
        key = spec.key(r)
        pid = spec.project_id(r)
        # 上界与生命周期只看(项目, 键),同一项目的行共用一份
        per_project = cache.setdefault(pid, {})
        facts = loaded.get(key, {})
        out[key] = RowCaps(
            capabilities=evaluate(
                user, obj_type, r, project=projects.get(pid), ctx=ctx,
                loaded=facts, _cache=per_project),
            facts=facts)
    return out


async def for_row(
    db: AsyncSession, user: Any, obj_type: str, row: Any,
) -> RowCaps:
    """单行求值(详情 / 保存 / 新建 / 复制的回包)。"""
    spec = row_type(obj_type)
    return (await attach(db, user, [row], obj_type))[spec.key(row)]
