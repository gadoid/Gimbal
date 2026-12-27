"""execution_snapshot — 执行上下文快照(派发时冻结、Worker 只消费)。

一次执行用哪套身份 / 配置 / 环境 / 地址 / carry,在派发那一刻算一次、冻结成
一份纯值快照:Worker 只按快照装载,不再按条目名取用、查地址、建 carry ——
入队之后改了映射、条目、执行配置、部署地址,在途的执行用的仍是派发时确认
的那一份。集成订阅链的解析 DTO(``integration_dispatch._ctx_dto``)是同一个
范式,这里把它推到库场景链(片 A)、编排链(片 B)与临时调用(片 C —— 与库
场景走同一个派发漏斗 ``dispatch_target``,同一个冻结点)。

快照里**没有明文**:账户只记引用(账户 id、凭证版本、取用的条目、标签、登录
口),口令 / 用户名 / 令牌在 Worker 装载时按账户 id 取行解密,只存在于执行期
内存(``ResolvedAuth``)。凭证版本只记录、不强校验(要防的是换账户,不是换
口令 —— 账户轮换口令,在途的执行用新口令);引用的账户行已经不在了抛
``PickedAccountGone``,账户还在但所属系统 / 环境 / 凭证池变了抛
``PickedAccountMoved``,调用面都不下发(第二十七轮评审 P1-02:坐标变了,
新凭证会被发往派发时冻结的旧地址 / 旧登录口)。编排单元的场景定义进快照
前清空内置凭证基座(``config.users``)—— 存量场景里的历史明文不随新的快照
再落两处(第二十七轮评审 P1-03)。

存放两处、同一份:任务配方 ``payload.args.context``(Worker 的消费面,跨
Worker 重启与行级续跑都在)与 ``execution_snapshots.execution_context_snapshot``
(追溯与恢复)。

编排链是同一个范式、一个单元一份:每个单元的快照与库场景链同形(同一个
读取面直接用),另带派发时 compose 好的单元场景定义(入队之后改场景不会漏进
在途的编排);构建在 :func:`graph_context.freeze_graph`,读取面是
:class:`FrozenGraph`。执行配置的修订号与执行投影都是装载时那一次读行带
出来的(``ExecConfigChoice``),快照不二次读(第二十七轮评审 P1-01)。
"""
from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.auth_account import AuthAccount
from ..models.system_env_instance import SystemEnvInstance
from .run_prepare import PickedIdentity, ResolvedAuth, _materialize_identities

__all__ = [
    "SNAPSHOT_VERSION",
    "FrozenContext",
    "FrozenGraph",
    "account_ref",
    "annotate_picked",
    "assert_no_secrets",
    "carry_of_snapshot",
    "carry_snapshot",
    "cases_snapshot",
    "definition_for_snapshot",
    "effective_config_id",
    "freeze_cases",
    "graph_snapshot",
    "load_auths",
    "scheme_ref",
]

SNAPSHOT_VERSION = 1

#: 账户引用里不许出现的键(明文与加密后的秘密都不进快照;构建与用例守卫都查)
FORBIDDEN_REF_KEYS = frozenset({
    "password", "password_enc", "token", "username", "secret", "account_fields"})


def _plain(value: Any) -> Any:
    """JSON 往返归一(UUID / datetime / dataclass 以可落盘的形态出现)。"""
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def assert_no_secrets(snapshot: dict) -> None:
    """快照里没有明文 —— 有就是构建写错了,当场抛:①账户引用(执行级与
    行级)里没有秘密键;②编排单元的场景定义(``definition``)不带内置凭证
    基座 —— ``config.users`` 必须是空的(第二十七轮评审 P1-03:存量场景
    留着的历史明文只在原件里,不随快照再落两处)。"""
    refs = [*(snapshot.get("accounts") or {}).values(),
            *(snapshot.get("rowBindings") or [])]
    for ref in refs:
        bad = FORBIDDEN_REF_KEYS & set(ref)
        if bad:
            raise ValueError(f"执行上下文快照不得携带秘密键: {sorted(bad)}")
    definition = snapshot.get("definition")
    config = definition.get("config") if isinstance(definition, dict) else None
    if isinstance(config, dict) and config.get("users"):
        raise ValueError("执行上下文快照不得携带场景内置凭证(config.users)")


def definition_for_snapshot(composed: dict) -> dict:
    """编排单元进快照的场景定义:内置凭证基座(``config.users``)清空,不改
    入参。执行链不吃内置凭证(users 的唯一来源是按账户引用装载的清单),
    存量场景里留着的历史明文不该随新的持久化快照再落两处(第二十七轮评审
    P1-03)。清理语义与 ``scenario_store.strip_builtin_credentials`` 是同一
    份(键留着、值置空表)—— 那边收的是容器,这里收的是 compose 好的定义
    本体,套一层再调。"""
    from . import scenario_store

    cfg = composed.get("config")
    if not (isinstance(cfg, dict) and cfg.get("users")):
        return composed
    return scenario_store.strip_builtin_credentials(
        {"definition": {**composed, "config": dict(cfg)}})["definition"]


# ── 账户引用 ──────────────────────────────────────────────────────

def account_ref(p: PickedIdentity, *, credential_version: int | None,
                login_url: str | None) -> dict:
    """取用结果 → 账户引用(无秘密):Worker 按 ``account_id`` 取行解密,
    ``env_id`` / ``system`` 决定登录口坐标(与装载时查实例表同一口径)。"""
    return {"account_id": p.account_id,
            "credential_version": credential_version,
            "entry": p.slot,
            "env_id": p.env_id,
            "system": p.system,
            "base_service": p.base_service,
            "identity_env_id": p.identity_env_id,
            "is_default": bool(p.is_default),
            "login_url": login_url}


async def annotate_picked(db: AsyncSession,
                          picked: Iterable[PickedIdentity]) -> dict[str, dict]:
    """取用结果 → {取用条目名: 账户引用},补读凭证版本与登录口(派发时一次)。"""
    items = list(picked)
    if not items:
        return {}
    versions: dict[int, int] = {}
    acc_ids = {p.account_id for p in items}
    if acc_ids:
        rows = (await db.execute(
            select(AuthAccount.id, AuthAccount.credential_version)
            .where(AuthAccount.id.in_(acc_ids)))).all()
        versions = {int(aid): int(v) for aid, v in rows}
    # 登录口按实例行记,没有这一行记 "" —— 与 Worker 此前查表取值
    # (`.get(坐标, "")`)的产物相同。
    login_urls: dict[tuple[str, int], str | None] = {}
    systems = {p.system for p in items}
    if systems:
        login_urls = {(sys_, eid): url for sys_, eid, url in (await db.execute(
            select(SystemEnvInstance.system, SystemEnvInstance.env_id,
                   SystemEnvInstance.login_url).where(
                SystemEnvInstance.system.in_(systems)))).all()}
    return {p.slot: account_ref(
        p, credential_version=versions.get(p.account_id),
        login_url=login_urls.get((p.system, p.env_id), "")) for p in items}


def _identity_of(ref: dict) -> PickedIdentity:
    """账户引用 → 取用结果(装载面要的形状;与取用时同构)。"""
    return PickedIdentity(
        slot=ref["entry"], account_id=ref["account_id"], env_id=ref["env_id"],
        system=ref["system"], base_service=ref["base_service"],
        identity_env_id=ref["identity_env_id"],
        is_default=bool(ref.get("is_default")))


# ── carry 快照(与集成链 DTO 同形)────────────────────────────────

def carry_snapshot(carry_ctx) -> dict:
    """CarryContext(纯值冻结数据类:step_fields / service_bindings /
    global_defaults)按字段展平;None / 故障降级 = 空快照(零注入)。"""
    if carry_ctx is None:
        return {}
    if isinstance(carry_ctx, dict):
        return _plain(carry_ctx)
    return {
        "step_fields": getattr(carry_ctx, "step_fields", None) or {},
        "service_bindings": (getattr(carry_ctx, "service_bindings", None)
                             or {}),
        "global_defaults": getattr(carry_ctx, "global_defaults", None) or {},
    }


def carry_of_snapshot(snap: dict | None):
    """carry 快照 → CarryContext(空快照 → None)。

    ``step_fields`` 的键是步骤下标(整数),经 JSON 往返后是字符串键 ——
    这里还原成整数:物化按下标取面,键缺席 = 无锚点(走降级门控),不还原
    就会把有锚点的步骤当成无锚点、按原值透传。集成链的恢复读同一形状,
    也走这一个还原。"""
    from .run_materialize import CarryContext

    if not snap:
        return None
    if isinstance(snap, CarryContext):
        return snap
    raw = snap.get("step_fields") or {}
    return CarryContext(
        step_fields={(int(k) if isinstance(k, str) else k): v
                     for k, v in raw.items()},
        service_bindings=snap.get("service_bindings") or {},
        global_defaults=snap.get("global_defaults") or {})


# ── 构建(库场景链)────────────────────────────────────────────────

def scheme_ref(scheme) -> dict | None:
    """方案引用:id / uid / 修订。方案行对象与 wire dict(``schemeId`` /
    ``schemeUid`` / ``revision``)都收;没有方案(裸基线、重跑回落到无方案)
    = None。"""
    if scheme is None:
        return None
    if isinstance(scheme, dict):
        return {"schemeId": scheme.get("schemeId"),
                "schemeUid": scheme.get("schemeUid"),
                "revision": scheme.get("revision")}
    return {"schemeId": scheme.scheme_id, "schemeUid": scheme.scheme_uid,
            "revision": scheme.revision}


def effective_config_id(exec_cfg, fallback: int | None = None) -> int | None:
    """生效配置行的 id:有摊平形态就取它自己的(请求显式 / 方案固定 / 项目
    默认行都算 —— 默认行同样是这一次执行消费的那一行);没有摊平形态(重跑
    回放不回查配置行)取回放的那一个。"""
    return (getattr(exec_cfg, "config_id", None) or None) or (fallback or None)


def combo_refs_snapshot(exec_cfg) -> list[dict]:
    """生效配置条目引用到的参与者组合 ``[{service, comboId, revision}]``
    (按服务排序;没有引用 = 空表,快照与配方都不带这个键)。与修订号 / 投影
    同出装载时那一次读行(``ExecConfigChoice.combo_refs``)—— 重跑回放不
    回查组合,追溯说明的是「当时按哪一版解析的」。"""
    infos = getattr(exec_cfg, "combo_refs", None) or {}
    return [
        {"service": service, "comboId": info.combo_id,
         "revision": int(info.revision)}
        for service, info in sorted(infos.items())]


def cases_snapshot(*, scheme, exec_config_id: int | None,
                   exec_revision: int | None, exec_projection: dict | None,
                   exec_source: str | None,
                   bindings: dict, slot_map: dict, circled, aliases: list,
                   participant_map: dict, env_snapshot: dict,
                   accounts: dict[str, dict],
                   row_bindings: list[tuple[str, str, dict]],
                   addresses: dict, carry_ctx, carry_overrides,
                   carry_removals, cred_project_id: int | None,
                   kind: str = "cases", ref: str | None = None,
                   definition: dict | None = None,
                   project_id: int | None = None,
                   participant_overrides: list[dict] | None = None,
                   exec_combo_refs: list[dict] | None = None) -> dict:
    """库场景链的快照(纯装配;每一项都是派发时已经算好的那一份)。编排链
    的单元也是这一份(``kind="unit"``,另带 ``ref`` 单元 ref、``definition``
    派发时 compose 好的单元场景定义、``projectId`` 单元场景所属项目)。

    * ``scheme``:方案(实体 uid + 修订;重跑按回落规则取到的那一行);
    * ``exec_config_id``:生效配置行的 id(显式 / 方案固定 / 项目默认;
      重跑回放 = 首发快照里的 id);``exec_revision`` / ``exec_projection``:
      行的修订号与执行投影 —— 装载时那一次读行带出来的(与单元实际消费
      的内容同出一版),重跑回放不回查配置行,这两项为空;
    * ``exec_combo_refs``(有引用才带 ``execConfig.comboRefs`` 这个键):配置
      条目引用的参与者组合与当时的那一版(:func:`combo_refs_snapshot`;重跑
      按 ``slotMap`` 回放最终身份,这里只留档);
    * ``definition``(编排单元):派发时 compose 好的场景定义,内置凭证基座
      已清空(:func:`definition_for_snapshot`);
    * ``participantOverrides``(有调整才带这个键):请求级的临时调整里生效
      的那些 ``[{key, display, service, label, identity, originalIdentity}]``
      (第三步第三片,Q05)—— 生效的条目已经并进 ``slotMap`` 与
      ``participantMap``,这里是留档:这一次哪些位置是临时指的、原来指的是
      谁。纯值,不含账户;
    * ``accounts``::func:`annotate_picked` 的产物,键 = 取用条目名;
    * ``row_bindings``:行级 ``@slot`` 覆盖,每对 (槽, 绑定名) 一条引用;
    * ``addresses``:被引用的服务键 → {url, source, alias}
      (:func:`execution_context.resolve_service_addresses` 的形状)。
    """
    snap = {
        "v": SNAPSHOT_VERSION,
        "kind": kind,
        "scheme": scheme_ref(scheme),
        "execConfig": {
            "id": exec_config_id,
            "source": exec_source,
            "revision": exec_revision,
            "projection": exec_projection,
            # 引用的参与者组合与当时那一版(有引用才带;存量快照形状不变)
            **({"comboRefs": [dict(r) for r in exec_combo_refs]}
               if exec_combo_refs else {}),
        },
        "env": env_snapshot,
        "bindings": bindings,
        "slotMap": dict(slot_map or {}),
        "circled": sorted(circled or ()),
        "aliases": list(aliases),
        "participantMap": dict(participant_map or {}),
        **({"participantOverrides": [dict(r) for r in participant_overrides]}
           if participant_overrides else {}),
        "accounts": accounts,
        "rowBindings": [{"slot": slot, "entry": entry, **ref}
                        for slot, entry, ref in row_bindings],
        "addresses": addresses,
        "carry": carry_snapshot(carry_ctx),
        "carryRules": {"overrides": carry_overrides or {},
                       "removals": carry_removals or {}},
        "credProjectId": cred_project_id,
    }
    if ref is not None:
        snap["ref"] = ref
    if definition is not None:
        snap["definition"] = definition
    if project_id is not None:
        snap["projectId"] = project_id
    assert_no_secrets(snap)
    return _plain(snap)


# ── 读取(Worker 消费面)───────────────────────────────────────────

class FrozenContext:
    """快照的读取面:只读、不回查。"""

    def __init__(self, data: dict) -> None:
        self.data = data

    @property
    def aliases(self) -> list[str]:
        return list(self.data.get("aliases") or [])

    @property
    def slot_map(self) -> dict[str, str]:
        return dict(self.data.get("slotMap") or {})

    @property
    def env_snapshot(self) -> dict:
        return dict(self.data.get("env") or {})

    def login_urls(self) -> dict[tuple[str, int], str | None]:
        """{(系统, 标签): 登录口} —— 冻结时查表的那一份,装载时不再查。"""
        out: dict[tuple[str, int], str | None] = {}
        for ref in [*(self.data.get("accounts") or {}).values(),
                    *(self.data.get("rowBindings") or [])]:
            out[(ref["system"], ref["env_id"])] = ref.get("login_url")
        return out

    def alias_base_urls(self) -> dict[str, str]:
        """被引用服务键 → 部署地址(与 ``service_aliases.base_urls_for`` 的
        产物同形;没有地址的键不在里面)。"""
        return {svc: a["url"] for svc, a in (self.data.get("addresses") or {}).items()
                if a.get("url")}

    def carry_context(self):
        return carry_of_snapshot(self.data.get("carry"))


async def load_auths(db_factory: Any, data: dict) -> tuple[list[ResolvedAuth],
                                                           dict[tuple[str, str], ResolvedAuth]]:
    """按快照装载凭证(不解析条目名):返回 (执行级清单,行级覆盖映射)——
    库场景链 / 临时调用的 Worker(``run_dispatcher._fanout``)与编排链逐单元
    (:meth:`FrozenGraph.load_unit_auths`)都经这里装载。

    * 执行级:注入标签 = 声明名(场景引用不变),取用行 = 快照里那个账户;
    * 行级:{(槽, 绑定名): ResolvedAuth},每个 (槽, 绑定名) 只解密一次;
    * 账户行已经不在了抛 :class:`PickedAccountGone` —— 不带着少了一份
      凭证的清单下发。登录口取快照里冻结的那一个,不查实例表;
    * 取用行还在、但所属系统 / 环境 / 凭证池与派发时不一样了抛
      :class:`PickedAccountMoved`,同样不下发(第二十七轮评审 P1-02):
      口令、令牌类型这些凭证内容轮换照旧用新的,坐标变了就不能再往派发时
      冻结的旧地址 / 旧登录口发。坐标取快照里的引用,凭证池取快照的
      ``credProjectId``。
    """
    if data.get("v") != SNAPSHOT_VERSION:
        raise ValueError(f"未知的执行上下文快照版本: {data.get('v')!r}")
    fc = FrozenContext(data)
    accounts = data.get("accounts") or {}
    rows = data.get("rowBindings") or []
    pool = data.get("credProjectId")
    async with db_factory() as session:
        by_entry = (await _materialize_identities(
            session, {ref["entry"]: _identity_of(ref) for ref in accounts.values()},
            strict=True, login_urls=fc.login_urls(), pool_project_id=pool)
            if accounts else {})
        row = (await _materialize_identities(
            session, {(x["slot"], x["entry"]): _identity_of(x) for x in rows},
            strict=True, login_urls=fc.login_urls(), pool_project_id=pool)
            if rows else {})
    lookup = fc.slot_map
    exec_auths = []
    for a in dict.fromkeys(fc.aliases):
        name = lookup.get(a, a)
        if not name:
            continue
        if name not in by_entry:
            # 快照里没有这个条目的账户 = 快照不完整(派发时冻结会拦,配方
            # 只可能由派发产出)—— 不静默少一份凭证下发
            raise ValueError(f"执行上下文快照不完整:条目 {name!r} 没有账户引用")
        exec_auths.append(dataclasses.replace(by_entry[name], alias=a))
    return exec_auths, row


async def freeze_cases(db: AsyncSession, *, scheme, exec_cfg,
                       exec_config_id: int | None, exec_source: str | None,
                       bindings: dict, slot_map: dict, circled, aliases: list,
                       participant_map: dict, env_choice, picked, row_picked,
                       addresses: dict, definition: dict, ui_field_states,
                       carry_overrides, carry_removals, skip_carry: bool,
                       project_id: int | None, user_id: int,
                       cred_project_id: int | None,
                       participant_overrides: list[dict] | None = None,
                       ) -> dict:
    """库场景链派发时的冻结点(每项事实在这里只算这一次):

    * 账户引用:预检硬门交回的取用结果 + 行级 ``@slot`` 取用,补读凭证
      版本与登录口;
    * carry:在派发时构建上下文(与 Worker 此前构建的入参逐项相同);故障
      降级为空快照(carry 是增强不是前置条件,与此前同口径);
    * 执行配置行:生效的是哪一行(显式 / 方案固定 / 项目默认)就记哪一行;
      修订号与执行投影是装载时那一次读行带出来的(``ExecConfigChoice``),
      与消费的内容同出一版,这里不二次读(第二十七轮评审 P1-01);重跑回放
      不回查配置行、只记首发快照里的 id(§7:配置后改不影响历史执行);
      条目引用的参与者组合与那一版随行带出(``execConfig.comboRefs``)。
    """
    from loguru import logger

    from .carry_injection import build_carry_context

    refs = await annotate_picked(
        db, [*(picked or {}).values(), *(row_picked or {}).values()])
    cfg_id = effective_config_id(exec_cfg, exec_config_id)
    revision = getattr(exec_cfg, "revision", None)
    projection = getattr(exec_cfg, "projection", None)
    carry_ctx = None
    if not skip_carry:
        try:
            carry_ctx = await build_carry_context(
                db, definition, ui_field_states=ui_field_states,
                project_id=project_id,
                user_id=(user_id if project_id is None else None),
                bindings=bindings, exec_overrides=carry_overrides,
                exec_removals=carry_removals, env_id=env_choice.env_id)
        except Exception:  # noqa: BLE001 — carry 绝不阻塞执行
            logger.opt(exception=True).warning(
                "execution_snapshot: carry context build failed; frozen as none")
            carry_ctx = None
    accounts = {name: refs[name] for name in picked if name in refs}
    # 完整性:场景引用的每个条目(换用后)都得有账户 —— 硬门通过即必然
    # (门拦的就是缺条目 / 缺账户 / 歧义);这里只是不让不完整的快照出门
    lookup = slot_map or {}
    _lost = sorted({a for a in aliases
                    if lookup.get(a, a) and lookup.get(a, a) not in accounts})
    if _lost:
        raise RuntimeError(
            f"执行上下文冻结不完整:取用结果缺条目 {_lost}")
    return cases_snapshot(
        scheme=scheme, exec_config_id=cfg_id, exec_revision=revision,
        exec_projection=projection, exec_source=exec_source, bindings=bindings,
        slot_map=slot_map,
        circled=circled, aliases=aliases, participant_map=participant_map,
        participant_overrides=participant_overrides,
        env_snapshot=env_choice.snapshot(),
        accounts=accounts,
        row_bindings=[(slot, entry, refs[entry])
                      for slot, entry in row_picked if entry in refs],
        addresses=addresses, carry_ctx=carry_ctx,
        carry_overrides=carry_overrides, carry_removals=carry_removals,
        cred_project_id=cred_project_id,
        exec_combo_refs=combo_refs_snapshot(exec_cfg))


# ── 编排链(一个单元一份)────────────────────────────────────────────

def graph_snapshot(units: list[dict]) -> dict:
    """编排链的快照:逐单元一份,按 before / units / after 的顺序。构建见
    :func:`graph_context.freeze_graph`,读取面是 :class:`FrozenGraph`。"""
    return {"v": SNAPSHOT_VERSION, "kind": "graph", "units": list(units)}


class FrozenGraph:
    """编排链快照的读取面:按派发时的顺序给出逐单元的那一份(每个单元就是
    一个 :class:`FrozenContext`)。"""

    def __init__(self, data: dict) -> None:
        data = data or {}
        if data.get("v") != SNAPSHOT_VERSION:
            raise ValueError(f"未知的执行上下文快照版本: {data.get('v')!r}")
        if data.get("kind") != "graph" or not isinstance(
                data.get("units"), list):
            raise ValueError("执行上下文快照不是编排链的形状")
        self.data = data

    @property
    def units(self) -> list[FrozenContext]:
        return [FrozenContext(u) for u in self.data["units"]]

    def refs(self) -> list[str]:
        return [u.data.get("ref") for u in self.units]

    def definitions(self) -> list[dict]:
        """逐单元派发时 compose 好的场景定义(与 :meth:`refs` 同序)。"""
        return [dict(u.data.get("definition") or {}) for u in self.units]

    def alias_lists(self) -> list[list[str]]:
        return [u.aliases for u in self.units]

    def slot_maps(self) -> list[dict[str, str]]:
        return [u.slot_map for u in self.units]

    def addresses(self) -> list[dict[str, str]]:
        return [u.alias_base_urls() for u in self.units]

    def carry_contexts(self) -> list:
        return [u.carry_context() for u in self.units]

    async def load_unit_auths(self, db_factory: Any) -> list[list[ResolvedAuth]]:
        """逐单元按快照里的账户引用装载(不解析条目名;注入标签仍是声明名)。
        引用的账户行已经不在了抛 :class:`PickedAccountGone`,所属系统 / 环境 /
        凭证池变了抛 :class:`PickedAccountMoved`;快照不完整、版本不认识抛
        ``ValueError``。"""
        return [(await load_auths(db_factory, u.data))[0] for u in self.units]
