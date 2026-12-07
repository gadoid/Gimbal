"""行能力位求值(授权体系实现方案 §3.6):登记是求值的全部依据。

    行能力位 = 上界非拒绝(表 C:DIRECT 或 ROW)
            ∧ 行级授权条件(该动作的完整条件,始终求值)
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
的下架(没有公共副本),以及方案 §4.6 逐位点名登记的几位(待审批、未吊销)。

取数:``attach`` 每请求一次取上下文(会话缓存)、行所属项目(一条批量
查询)与该类型的跨行事实(批量装载器,不逐行打库)。
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.behaviors import upper
from ..authz.context import AuthzContext
from ..authz.row_rules import ROW_RULES, eval_cond
from ..authz.subjects import Subject, subject_of
from ..models.project import Project
from ..policies import row_feature_enabled
from ..routers._ownership import can_pure, is_row_owner


def _actor(user: Any) -> Any:
    """表 B 与主体映射要的 ``User``:入站分流面传来的是 ``Principal``。"""
    return user.user if hasattr(user, "identity_mode") else user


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


def evaluate(
    user: Any, obj_type: str, row: Any, *,
    project: Any | None, ctx: AuthzContext,
    loaded: Mapping[str, bool] | None = None,
    _cache: dict[Any, tuple[bool, bool, bool]] | None = None,
) -> dict[str, bool]:
    """纯函数求值(上下文可注入,与 ``can_pure`` 同口径)。

    ``user`` 是 ``User`` 或入站分流的 ``Principal``;``project`` 是行所属
    项目(只读 ``id`` / ``kind`` / ``owner_id`` / ``status``,不要求是 ORM
    实例),``None`` = 项目行缺失的悬空对象 → 全 False(默认拒绝)。
    ``loaded`` 是 ``attach`` 批量装载的跨行事实。未登记的对象类型、既没
    装载也没有读取器的行事实,都是编码错误,即刻 ``KeyError``。
    """
    rules = ROW_RULES[obj_type]
    if project is None:
        return dict.fromkeys(rules, False)
    actor = _actor(user)
    subject = subject_of(actor)
    facts: dict[str, bool] = dict(loaded or {})
    cache = {} if _cache is None else _cache
    in_public = (ctx.public_project_id is not None
                 and getattr(row, "project_id", None) == ctx.public_project_id)

    def table_b(verb: str) -> bool:
        return can_pure(actor, obj_type, verb, row,
                        public_project_id=ctx.public_project_id,
                        project_roles=ctx.project_roles,
                        private_project_ids=ctx.private_project_ids)

    def fact(name: str) -> bool:
        if name in facts:
            return facts[name]
        reader = _FACT_READERS.get(obj_type, {}).get(name)
        if reader is None:
            raise KeyError(
                f"行事实 {name!r} 在 {obj_type} 上既没有装载,也没有读取器")
        return bool(reader(subject, actor, row))

    out: dict[str, bool] = {}
    for feature, rule in rules.items():
        # 上界、生命周期、是否直接命中:表 C 的结论以布尔形态出包(三态不外泄)
        hit = cache.get(rule.bound)
        if hit is None:
            hit = cache[rule.bound] = upper(rule.bound, subject, project, ctx)
        allowed, life_frozen, direct = hit
        facts["bound_direct"] = direct
        out[feature] = bool(
            allowed
            and not life_frozen
            and row_feature_enabled(obj_type, feature, project.kind)
            and eval_cond(rule.row, table_b=table_b, fact=fact, in_public=in_public))
    return out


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
    # 三类项目配置行:没有跨行事实(资源态 —— 被引用 / 被绑定 —— 不进位)
    "project_credential": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "exec_config": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
    "account_combo": RowType(
        key=lambda r: r.id, project_id=lambda r: r.project_id, load=None),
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
    actor = _actor(user)
    subject = subject_of(actor)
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
                actor, obj_type, r, project=projects.get(pid), ctx=ctx,
                loaded=facts, _cache=per_project),
            facts=facts)
    return out


async def for_row(
    db: AsyncSession, user: Any, obj_type: str, row: Any,
) -> RowCaps:
    """单行求值(详情 / 保存 / 新建 / 复制的回包)。"""
    spec = row_type(obj_type)
    return (await attach(db, user, [row], obj_type))[spec.key(row)]
