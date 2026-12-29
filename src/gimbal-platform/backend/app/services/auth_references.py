"""账户引用反查(重构 2026-11-16 账户实体化)— 读时计算,不建反向索引。

引用语义:身份条目按 ref(username/default)引用账户,场景按**条目名**
引用身份(``${auth.<条目名>.*}`` 模板 / ``config.users`` 快照键)。
账户 → 条目 → 场景两层聚合:

* ``template`` — steps 里的 ``${auth.<条目名>.*}`` 模板(扫描单一实现
  复用 ``auth_ref_scan``,与注入清单同源);
* ``snapshot`` — ``definition.config.users`` 的同名键(快照自足,非
  运行依赖 — 卫生信号:哪些场景揣着旧密码副本)。

列表计数口径:场景会取到这个条目的全部取用面(模板 / 方案绑定 / 执行
配置 / 服务键;2026-12-29 起,与面板同一次扫描、同一个答案),快照不进。
删除拦截口径(沿用 §1.4.3/§1.5 拍板,不随计数放宽):**硬 409 只对本人
场景的 template 引用**;其余取用面、快照与他人场景只在面板提示。可见性:计数照给,场景名按 ``can_read_scenario`` 过滤,
剩余计为 hidden。实时扫 O(场景数 × payload):内部平台量级可接受,
面板点开才算;扛不住的那天扩写路径,不另起表。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.auth_account import AuthAccount
from ..models.composer_scenario import ComposerScenario
from ..models.service import Service
from ..models.service_identity import ServiceIdentity
from .auth_ref_scan import scan_auth_aliases
from .scenario_store import definition_from_payload

KIND_TEMPLATE = "template"
KIND_SNAPSHOT = "snapshot"
# 2026-12-26 评审 P2-01 起另有三处取用面(见 _add_resolution_refs):
#   scheme — 方案绑定选的条目(serviceBindings.<服务>.alias)与方案固定的
#           账户组合垫底进来的条目;
#   config — 执行配置指到它的条目(换用目标 / 参与者映射)。
KIND_SCHEME = "scheme"
KIND_CONFIG = "config"
#   service — 步骤的服务键自己就是登记过的条目、且没有被绑定换名:运行时
#           按服务键默认命中注入它(exec_auth_aliases 的另一半,第三轮评审
#           P2-01)。
KIND_SERVICE = "service"

# 列表行的「N 场景」计数口径(2026-12-29 外部评审「引用计数」):与点开的
# 侧板同一个「场景会取到这个条目」—— 模板 / 方案绑定 / 执行配置 / 服务键
# 四类运行依赖都算;只有快照不进(卫生信号,不是依赖;侧板里照旧按 kind 列)。
# 此前只数模板:条目被方案绑定取用,列表却写「未被引用」,与同页的侧板矛盾。
COUNTED_KINDS = frozenset({
    KIND_TEMPLATE, KIND_SCHEME, KIND_CONFIG, KIND_SERVICE})
# 删除拦截另有一道更窄的口径:只看本人场景的模板引用(§1.4.3 / §1.5 拍板,
# 不随计数放宽 —— 那是「删了谁会当场失效」的另一个问题)。
BLOCKING_KINDS = frozenset({KIND_TEMPLATE})


@dataclass
class ScenarioRef:
    scenario_id: str
    owner_id: int
    visibility: str
    name: str
    # S1.1:区维度(读面谓词 can_pure 按 project_id 判)
    project_id: int | None = None
    kinds: set[str] = field(default_factory=set)


async def _scan_scenario_refs(db: AsyncSession) -> dict[str, list[ScenarioRef]]:
    """全场景一遍扫 → 条目名 → 引用记录。所有调用方共享同一次扫描。

    config.users 的键集合就是快照引用面(键名 = 身份条目名)。
    """
    # 模板之外另有三处会取到一个条目 —— 方案绑定、执行配置的换用 / 参与者
    # 映射(2026-12-26 评审 P2-01:此前只扫模板与快照,场景经参与者映射用
    # 这个条目、预检通过,反查却是零引用,换账户弹窗的影响范围漏报)——
    # 由 _add_resolution_refs 并进同一次结果。列表计数(COUNTED_KINDS)与
    # 侧板同口径(2026-12-29 起);删除拦截仍只认模板引用(BLOCKING_KINDS)。
    scenarios = (await db.execute(select(ComposerScenario))).scalars().all()

    by_alias: dict[str, list[ScenarioRef]] = {}
    per_scenario: dict[tuple[str, str], ScenarioRef] = {}
    # 场景 id → 「给这个场景记一笔 (条目名, kind)」的闭包(两处取用面复用)
    touch_of: dict[str, Callable[[str, str], None]] = {}
    # 场景 id → 运行时按服务键取条目的扫描节点(步骤 + setup/teardown)
    steps_of: dict[str, list] = {}
    for row in scenarios:
        defn = definition_from_payload(row.payload)
        meta = defn.get("meta") if isinstance(defn.get("meta"), dict) else {}
        name = str(meta.get("name") or row.scenario_id)

        def touch(a: str, kind: str, _row=row, _name=name) -> None:
            ref = per_scenario.get((a, _row.scenario_id))
            if ref is None:
                ref = ScenarioRef(
                    scenario_id=_row.scenario_id,
                    owner_id=_row.owner_id,
                    visibility=("public" if _row.project_id is not None
                                else "private"),
                    project_id=_row.project_id,
                    name=_name,
                )
                per_scenario[(a, _row.scenario_id)] = ref
                by_alias.setdefault(a, []).append(ref)
            ref.kinds.add(kind)

        touch_of[row.scenario_id] = touch

        template_aliases: list[str] = []
        steps = defn.get("steps")
        if isinstance(steps, list):
            template_aliases = scan_auth_aliases(steps)
        # webhook v4 §3.2:setup/teardown 条目的 ${auth.*} 同为模板引用
        # (与 exec_auth_aliases_of_definition 同一扫描源,不漂移)
        from .service_aliases import setup_teardown_nodes
        template_aliases.extend(
            scan_auth_aliases(setup_teardown_nodes(defn)))
        # 与 exec_auth_aliases 同一份节点:步骤 + setup/teardown 条目
        steps_of[row.scenario_id] = (
            (steps if isinstance(steps, list) else [])
            + list(setup_teardown_nodes(defn)))

        snapshot_aliases: list[str] = []
        users = defn.get("config")
        users = users.get("users") if isinstance(users, dict) else None
        if isinstance(users, dict):
            snapshot_aliases = [str(k) for k in users]

        for kind, aliases in ((KIND_TEMPLATE, template_aliases),
                              (KIND_SNAPSHOT, snapshot_aliases)):
            for a in aliases:
                touch(a, kind)
    await _add_resolution_refs(db, scenarios, touch_of, steps_of)
    return by_alias


async def _add_resolution_refs(
    db: AsyncSession, scenarios: list[ComposerScenario],
    touch_of: dict[str, Callable[[str, str], None]],
    steps_of: dict[str, list],
) -> None:
    """模板之外的三处取用,并进同一次扫描的结果。

    * 方案绑定:现行形状 ``serviceBindings.<服务>.alias``(已退役的
      ``authAlias`` 不读),连同方案固定的账户组合(``account_combo_id``)
      垫底进来的条目 —— 合并口径与执行链同一处(既有键胜出、组合垫底,
      account_combo.effective_scheme_bindings);
    * 执行配置:``systems[*].bindings`` 的值(换用目标)与 ``participants``
      的值(参与者映射;引用模式的条目取「组合的映射 ∪ 有效覆盖」)。作用域 —— 项目默认行 = 本项目全部场景(未显式
      改选的运行都用它);其余配置(个人 / 非默认项目行)= 方案固定它的
      场景。显式选用发生在运行时,静态扫不到 —— 换账户弹窗的全局提示
      (「所有引用这些条目的执行都会改用目标账户」)兜这一段。
    * 步骤服务键的默认命中:步骤 ``call.service`` 指向的服务键没被绑定换名
      时,生效别名就是服务键自己 —— 它若是登记过的身份条目,运行时会注入它
      (``exec_auth_aliases`` = 模板扫描 ∪ 步骤服务键的默认命中,同一套生效
      别名口径)。被绑定换名的那一半记 ``scheme``,不重复记。
    """
    from ..models.account_combo import AccountCombo
    from ..models.composer_run_scheme import ComposerRunScheme
    from ..models.exec_config import ExecConfig
    from .account_combo import combo_base_of, effective_scheme_bindings

    schemes = (await db.execute(select(
        ComposerRunScheme.scenario_id, ComposerRunScheme.exec_config_id,
        ComposerRunScheme.account_combo_id,
        ComposerRunScheme.payload))).all()
    # 方案固定的账户组合(2026-12-26 第二轮评审 P2-01):条目只在组合里、方案
    # 自己没写 serviceBindings 的,同样是运行依赖(组合是持久化关系)——
    # 此前漏扫,这样的场景反查是零引用。一次取齐被引用的组合;已删的组合
    # 按未绑定处理(执行时另有 combo_missing 拦)
    combo_ids = {cid for _s, _c, cid, _p in schemes if cid is not None}
    combos = {c.id: combo_base_of(c) for c in (await db.execute(
        select(AccountCombo).where(AccountCombo.id.in_(combo_ids))
    )).scalars().all()} if combo_ids else {}
    # 步骤服务键的默认命中(2026-12-26 第三轮评审 P2-01):此前反查只扫模板
    # 与绑定 —— 步骤按服务键直接取用同名条目的场景是零引用,条目改指到不
    # 存在的账户后预检立刻报缺,面板毫无征兆。与运行时 credential_alias_hits
    # 同一个判定:服务键的生效别名登记过才取
    from .run_materialize import referenced_services
    from .service_aliases import credential_aliases_for, effective_alias

    svc_keys = sorted({svc for nodes in steps_of.values()
                       for svc in referenced_services(nodes)})
    registered = set(await credential_aliases_for(db, svc_keys))
    scheme_sids: set[str] = set()
    pinned: dict[int, set[str]] = {}
    for sid, cfg_id, combo_id, payload in schemes:
        scheme_sids.add(sid)
        touch = touch_of.get(sid)
        if touch is None:
            continue
        combo = combos.get(combo_id) if combo_id is not None else None
        bindings = effective_scheme_bindings(payload, combo)
        for v in bindings.values():
            if isinstance(v, dict) and v.get("alias"):
                touch(str(v["alias"]), KIND_SCHEME)
        for svc in referenced_services(steps_of.get(sid) or []):
            if svc in registered and effective_alias(svc, bindings) == svc:
                touch(svc, KIND_SERVICE)
        if cfg_id is not None:
            pinned.setdefault(cfg_id, set()).add(sid)
    # 没有方案行的场景:按未绑定算
    for sid in set(steps_of) - scheme_sids:
        touch = touch_of.get(sid)
        if touch is not None:
            for svc in referenced_services(steps_of[sid]):
                if svc in registered:
                    touch(svc, KIND_SERVICE)

    configs = (await db.execute(select(
        ExecConfig.id, ExecConfig.is_default, ExecConfig.project_id,
        ExecConfig.payload))).all()
    # 引用模式的条目(第四步第一片):生效映射 = 组合在该服务上的参与者映射
    # ∪ 有效覆盖(孤立差异不并)—— 经组合间接用到的条目同样记 ``config``。
    # 组合一次取齐;已删 / 不再是参与者组合的按未引用处理(执行时另有
    # exec_config_combo_unusable 拦)
    from .account_combo import (
        KIND_PARTICIPANT,
        kind_of,
        load_participant_combos,
        resolve_reference,
    )

    def _is_ref(system: dict) -> bool:
        return (system.get("mode") == "reference"
                and isinstance(system.get("comboRef"), int))

    ref_combos = await load_participant_combos(db, [
        system["comboRef"]
        for _cid, _d, _p, payload in configs
        for system in (payload or {}).get("systems") or []
        if isinstance(system, dict) and _is_ref(system)])
    for cid, is_default, project_id, payload in configs:
        used: set[str] = set()
        for system in (payload or {}).get("systems") or []:
            if not isinstance(system, dict):
                continue
            for key in ("bindings", "participants"):
                mapping = system.get(key)
                if isinstance(mapping, dict):
                    used.update(str(v) for v in mapping.values() if v)
            if _is_ref(system):
                combo = ref_combos.get(system["comboRef"])
                if combo is not None and kind_of(combo) == KIND_PARTICIPANT:
                    used.update(resolve_reference(
                        combo, str(system.get("service") or ""),
                        system.get("overrides")).merged.values())
        if not used:
            continue
        targets = set(pinned.get(cid, ()))
        if is_default and project_id is not None:
            targets.update(
                r.scenario_id for r in scenarios if r.project_id == project_id)
        for sid in targets:
            touch = touch_of.get(sid)
            if touch is not None:
                for a in used:
                    touch(a, KIND_CONFIG)


async def identities_for_account(
    db: AsyncSession, account: AuthAccount,
) -> list[ServiceIdentity]:
    """ref 可能取到该账户的身份条目(§8.3:引用不校验标签 —— 匹配只看
    system + ref;与 run_prepare._resolve_identities 的 ref 解析同构,
    「可能取到」是超集展示,实际取用看解析的同标签优先序)。"""
    return await identities_resolving_to(
        db, system=account.system, username=account.username,
        is_default=bool(account.is_default))


async def identities_resolving_to(
    db: AsyncSession, *, system: str, username: str, is_default: bool,
) -> list[ServiceIdentity]:
    """某组坐标(系统 / 用户名 / 是否默认位)下可能取到的身份条目 ——
    identities_for_account 的本体;坐标不必来自一个现存的账户行(改账户所属
    系统时,旧坐标名下的条目也要算,auth_sessions.patch_auth)。"""
    idents = (await db.execute(
        select(ServiceIdentity, Service.system).join(
            Service, Service.name == ServiceIdentity.base_service
        ).where(
            Service.system == system,
        ))).all()
    out: list[ServiceIdentity] = []
    for ident, _svc in idents:
        if ident.ref_mode == "username":
            if ident.ref_username == username:
                out.append(ident)
        elif is_default:  # ref_mode=default:吃池内默认账户
            out.append(ident)
    return sorted(out, key=lambda i: i.alias_name)


async def default_followers(db: AsyncSession, system: str) -> list[str]:
    """该系统里「跟随默认」的条目名(ref_mode=default):默认账户一换,它们的
    取用行就换了人(auth_sessions 设默认账户时按这份清单清缓存)。"""
    rows = (await db.execute(
        select(ServiceIdentity.alias_name).join(
            Service, Service.name == ServiceIdentity.base_service)
        .where(Service.system == system,
               ServiceIdentity.ref_mode == "default"))).scalars().all()
    return sorted(rows)


async def _identity_name_map(
    db: AsyncSession, accounts: list[AuthAccount],
) -> dict[int, list[ServiceIdentity]]:
    """账户 id → ref 条目清单(列表页批量;一次查询全体条目+主档)。"""
    if not accounts:
        return {}
    rows = (await db.execute(
        select(ServiceIdentity, Service.system).join(
            Service, Service.name == ServiceIdentity.base_service)
    )).all()
    by_key: dict[str, list] = {}
    for ident, sysname in rows:
        by_key.setdefault(sysname, []).append(ident)
    out: dict[int, list[ServiceIdentity]] = {}
    for a in accounts:
        matched = []
        for ident in by_key.get(a.system, []):
            if (ident.ref_mode == "username"
                    and ident.ref_username == a.username):
                matched.append(ident)
            elif ident.ref_mode != "username" and a.is_default:
                matched.append(ident)
        out[a.id] = sorted(matched, key=lambda i: i.alias_name)
    return out


def _identity_ref(ident: ServiceIdentity) -> dict:
    return {"alias_name": ident.alias_name, "base_service": ident.base_service,
            "env_id": ident.env_id, "ref_mode": ident.ref_mode,
            "ref_username": ident.ref_username or None}


async def _refs_visibility_ctx(db: AsyncSession, *, user) -> dict:
    """场景引用可见性的裁决上下文(一次构建,聚合与逐条同源共用)。"""
    from .zone import (my_private_projects, my_project_roles,
                       public_project_id)
    return dict(public_project_id=await public_project_id(db),
                project_roles=await my_project_roles(db, user.id),
                private_project_ids=await my_private_projects(db, user.id))


def _refs_out(hits: list[ScenarioRef], *, user, ctx: dict) -> dict:
    """场景引用的回包形状:看得读的场景给名字,其余只计数(可见性 =
    ``can_pure(…, "scenario", "read", …)``,与场景读面同一道判定)。
    纯函数 —— 同一 ctx 可对每一条目名各调一次(P02 换账户逐条影响)。"""
    from types import SimpleNamespace

    from ..routers._ownership import can_pure
    visible = [r for r in hits
               if can_pure(user, "scenario", "read",
                           SimpleNamespace(owner_id=r.owner_id,
                                           project_id=r.project_id),
                           **ctx)]
    return {
        "visible": [
            {"scenario_id": r.scenario_id, "name": r.name,
             "kinds": sorted(r.kinds), "owner_id": r.owner_id}
            for r in sorted(visible, key=lambda r: r.scenario_id)
        ],
        "hidden_count": len(hits) - len(visible),
    }


async def _scenario_refs_out(db: AsyncSession, *, user, hits: list[ScenarioRef]) -> dict:
    """一次性的聚合回包(兼容壳):建一次上下文再交给纯函数。"""
    return _refs_out(hits, user=user,
                     ctx=await _refs_visibility_ctx(db, user=user))


async def references(
    db: AsyncSession, *, user, account: AuthAccount,
) -> dict:
    """反查面板数据:ref 条目清单 + 场景引用(条目名聚合,可见名 +
    不可见计数)。P02 批量换绑(v0.43)起每个条目行带自己的场景影响
    (``scenarioRefs``,同一道可见性裁决、同一次上下文)。"""
    by_alias = await _scan_scenario_refs(db)
    idents = await identities_for_account(db, account)
    hits: list[ScenarioRef] = []
    for ident in idents:
        hits.extend(by_alias.get(ident.alias_name, []))
    ctx = await _refs_visibility_ctx(db, user=user)
    return {
        "identity_refs": [
            {**_identity_ref(i),
             "scenario_refs": _refs_out(
                 by_alias.get(i.alias_name, []), user=user, ctx=ctx)}
            for i in idents],
        "scenario_refs": _refs_out(hits, user=user, ctx=ctx),
    }


async def alias_references(
    db: AsyncSession, *, user, ident: ServiceIdentity,
) -> dict:
    """条目的被引用反查(按条目名,与哪个账户来装载无关):模板 / 快照里引用了
    这个条目名的场景 —— 维护动线收尾片 2(页面稿 P03「列出可见依赖」)。
    回包与账户的反查同一个形状:``identity_refs`` 就是这个条目自己(带上它的
    引用规则),侧板首段照旧渲染。"""
    by_alias = await _scan_scenario_refs(db)
    return {
        "identity_refs": [_identity_ref(ident)],
        "scenario_refs": await _scenario_refs_out(
            db, user=user, hits=by_alias.get(ident.alias_name, [])),
    }


async def blocking_refs(
    db: AsyncSession, *, user, account: AuthAccount,
) -> list[str]:
    """删除拦截(窄口径):ref 该账户的条目被本人场景 template 引用 —
    删除会让这些场景下次运行真正失效。快照/他人场景不阻断。"""
    by_alias = await _scan_scenario_refs(db)
    idents = await identities_for_account(db, account)
    blocking: set[str] = set()
    for ident in idents:
        blocking.update(
            r.scenario_id for r in by_alias.get(ident.alias_name, [])
            if r.owner_id == user.id and (r.kinds & BLOCKING_KINDS))
    return sorted(blocking)


async def account_ref_counts(
    db: AsyncSession, accounts: list[AuthAccount],
) -> dict[int, dict[str, int]]:
    """列表页计数(一次扫描服务所有行):``{账户id: {条目数, 场景数}}``。
    场景计数 = ref 条目的模板引用去重场景数(快照不进计数)。"""
    by_alias = await _scan_scenario_refs(db)
    ident_map = await _identity_name_map(db, accounts)
    out: dict[int, dict[str, int]] = {}
    for aid, idents in ident_map.items():
        scen_ids = {
            r.scenario_id
            for i in idents
            for r in by_alias.get(i.alias_name, [])
            if r.kinds & COUNTED_KINDS}
        out[aid] = {"identity_count": len(idents),
                    "scenario_count": len(scen_ids)}
    return out


# ── M5-5 计数增量化(指纹缓存;反查面板 references() 保持实时扫)─────
_counts_cache: dict = {"fingerprint": None, "value": None}


async def _counts_fingerprint(db: AsyncSession) -> tuple:
    """计数依赖的每一张表的(行数, 最近更新时刻),一次查询取齐。

    ``_scan_scenario_refs`` 读到的表都要在这里 —— 少一张,改那张表时缓存就
    不失效(2026-12-29 外部评审:此前只有场景与条目两张,方案绑定 / 执行配置 /
    账户组合改了不重扫;计数只数模板时恰好无感,口径放宽后立刻陈旧)。
    """
    from ..models.account_combo import AccountCombo
    from ..models.composer_run_scheme import ComposerRunScheme
    from ..models.exec_config import ExecConfig

    cols = []
    for model in (ComposerScenario, ServiceIdentity, ComposerRunScheme,
                  ExecConfig, AccountCombo):
        cols.append(select(func.count()).select_from(model).scalar_subquery())
        cols.append(select(func.max(model.updated_at)).select_from(
            model).scalar_subquery())
    return (await db.execute(select(*cols))).one()


def reset_counts_cache_for_tests() -> None:
    _counts_cache["fingerprint"] = None
    _counts_cache["value"] = None


async def cached_scenario_refs(db: AsyncSession) -> dict[str, int]:
    """条目名 → 场景引用数(指纹缓存;口径 = COUNTED_KINDS,与侧板同一份扫描)。
    账户列表的计数走 account_ref_counts 实时扫,不经这里。"""
    fp = await _counts_fingerprint(db)
    if _counts_cache["value"] is not None and _counts_cache["fingerprint"] == fp:
        return _counts_cache["value"]
    by_alias = await _scan_scenario_refs(db)
    value = {
        name: len({r.scenario_id for r in refs if r.kinds & COUNTED_KINDS})
        for name, refs in by_alias.items()}
    _counts_cache["fingerprint"] = fp
    _counts_cache["value"] = value
    return value
