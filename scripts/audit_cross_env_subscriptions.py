"""集成订阅跨环境换用的存量审计(多用户执行;台账 §3.115)。

只读连接平台 PG,不写任何表。遍历 ``integration_subscriptions``,对绑定了
执行配置(显式或模板项目默认)的订阅,按**派发段同一套解析**算生效换用表
(执行方案 + 账户组合合并后的绑定),再按同一道标签链比模板环境与换用后
的最终环境 —— 列出跨环境换用的订阅。升级后它们会在派发段暂停
``precheck_config``,确认与恢复也会被拦(集成订阅暂不支持跨环境换用)。
现有的失效绑定检查脚本(``audit_stale_exec_config_bindings.py``)覆盖不到
这一类:跨环境的两个条目都可能合法存在,并且属于同一个基础服务。

每条列出:订阅 id、模板 id / 名称、执行配置 id / 名称、声明条目 → 换用
条目、模板环境与最终环境(id 与名称)、订阅当前状态与暂停原因。解析不了
的订阅(模板或场景缺失、执行配置已不可用、换用已失效、模板环境混拼)
单列,带原因;换用后的身份自身混拼的定不出「最终环境」,照常列出、
只记明细。

输出只含 id 与名字,不含任何凭证或地址。只做 SELECT,不落任何变更。

用法::

    python scripts/audit_cross_env_subscriptions.py [--json OUT]

连接复用后端 ``app.core.db.SessionLocal``(``backend/.env`` 的
DATABASE_URL)。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import select

_REPO = Path(__file__).resolve().parents[1]
_BACKEND = _REPO / "src" / "gimbal-platform" / "backend"
sys.path.insert(0, str(_BACKEND))

from app.core.db import SessionLocal
from app.models.composer_scenario import ComposerScenario
from app.models.environment import Environment
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.services import integration_context as _ic
from app.services import integration_dispatch as _idp
from app.services import integration_runner as _ir
from app.services.env_chain import EnvMixed, resolve_execution_tag
from app.services.exec_config import ExecConfigNotFound
from app.services.scenario_store import definition_from_payload
from app.services.service_aliases import BindingAliasInvalid, exec_auth_aliases_of_definition


async def _env_names(session, ids: set) -> dict:
    """环境 id → 名称(None = 标签链解析到「无环境」,记为「无」)。"""
    wanted = sorted(i for i in ids if i is not None)
    if not wanted:
        return {}
    rows = (await session.execute(select(
        Environment.id, Environment.name).where(
        Environment.id.in_(wanted)))).all()
    return {int(i): str(n) for i, n in rows}


async def collect(session) -> dict:
    """逐个订阅判。→ ``{subscriptions, bound, crossEnv, unresolved}``;
    两个清单按订阅 id 升序。"""
    sub_ids = (await session.execute(select(
        IntegrationSubscription.id).order_by(
        IntegrationSubscription.id))).scalars().all()
    cross_env: list[dict] = []
    unresolved: list[dict] = []
    bound = 0
    for sub_id in sub_ids:
        sub = await session.get(IntegrationSubscription, sub_id)
        tpl = (await session.get(IntegrationTask, sub.template_id)
               if sub.template_id is not None else None)
        base = {"subscriptionId": sub.id,
                "templateId": sub.template_id,
                "templateName": tpl.name if tpl is not None else None,
                "holderId": sub.holder_id,
                "state": sub.state,
                "pausedReason": sub.paused_reason or None}
        if tpl is None:
            unresolved.append({**base, "reason": "template_missing"})
            continue
        try:
            scen = None
            if tpl.scenario_id:
                scen = (await session.execute(select(ComposerScenario).where(
                    ComposerScenario.scenario_id == tpl.scenario_id))).scalar()
            if scen is None:
                unresolved.append({**base, "reason": "scenario_missing"})
                continue
            scheme = await _ir._scheme_of_subscription(session, scen, sub)
            # 与派发段同一份解析(台账 §3.159):按订阅自己记的方案选择取
            # 方案行、折形态,再解生效执行上下文(显式 > 方案固定 > 默认行)
            scheme_payload, bindings, _row_dict, _ = await (
                _ir._exec_shape_of_scheme(session, scen, scheme))
            definition = definition_from_payload(scen.payload)
            sub_ctx = await _ic.resolve_subscription_context(
                session, scen, holder_id=sub.holder_id,
                exec_config_id=sub.exec_config_id, scheme=scheme,
                bindings=bindings, config_project_id=tpl.project_id)
            err = sub_ctx.error
            if isinstance(err, ExecConfigNotFound):
                unresolved.append({**base, "reason": "exec_config_unavailable",
                                   "detail": str(err)})
                continue
            cfg = sub_ctx.exec_cfg
            if cfg is None:
                continue                      # 没有生效的执行配置
            bound += 1
            base.update({"execConfigId": cfg.config_id,
                         "execConfigName": cfg.name})
            if err is not None:
                # 上下文解析不出(换用失效 / 组合缺失 / 参与者撞名、映射
                # 失效):派发段会暂停 precheck_config,这里列不出来由
                unresolved.append({**base, "reason": (
                    "stale_swap" if isinstance(err, BindingAliasInvalid)
                    else "context_unresolved"), "detail": str(err)})
                continue
            slot_map = sub_ctx.slot_map
            if not slot_map:
                continue                      # 绑定了配置,但没有换用
            try:
                template_env = await _ir._template_env(
                    session, scen, scheme_payload, identity_names=(
                        [sub_ctx.participants.get(a, a) for a in
                         await exec_auth_aliases_of_definition(
                             session, definition, bindings)]
                        if sub_ctx.participants else None))
                hit = await _idp.cross_env_swap_of(
                    session, scen, definition, bindings, slot_map,
                    template_env)
            except EnvMixed as e:
                unresolved.append({**base, "reason": "template_env_mixed",
                                   "detail": str(e)})
                continue
            if hit is None:
                continue                      # 换用后仍在模板环境
        except ExecConfigNotFound as e:
            unresolved.append({**base, "reason": "exec_config_unavailable",
                               "detail": str(e)})
            continue
        kind, detail = hit
        declared = list(await exec_auth_aliases_of_definition(
            session, definition, bindings))
        pairs = [{"declared": a, "target": slot_map[a]}
                 for a in declared if slot_map.get(a, a) != a]
        # 换用后的身份自身分属多个环境:定不出「最终环境」,只记明细
        final_id = None
        if kind != "mixed":
            final_id = (await resolve_execution_tag(
                session,
                identity_names=[slot_map.get(a, a) for a in declared],
                project_id=scen.project_id)).env_id
        names = await _env_names(session, {template_env.env_id, final_id})
        cross_env.append({
            **base, "kind": kind, "detail": detail, "swaps": pairs,
            "templateEnvId": template_env.env_id,
            "templateEnv": names.get(template_env.env_id, "无"),
            "finalEnvId": final_id,
            "finalEnv": (f"分属多个环境:{detail}" if kind == "mixed"
                         else names.get(final_id, "无")),
        })
    return {"subscriptions": len(sub_ids), "bound": bound,
            "crossEnv": cross_env, "unresolved": unresolved}


def _line(item: dict) -> str:
    swaps = "、".join(
        "{} → {}".format(s["declared"], s["target"]) for s in item["swaps"])
    paused = "({})".format(item["pausedReason"]) if item["pausedReason"] else ""
    return ("  订阅 #{}  模板 #{}「{}」  执行配置 #{}「{}」  状态 {}{}\n"
            "      换用 {}  环境 {} → {}").format(
        item["subscriptionId"], item["templateId"], item["templateName"],
        item["execConfigId"], item["execConfigName"], item["state"], paused,
        swaps or "(见明细)", item["templateEnv"], item["finalEnv"])


async def main(json_out: Path | None) -> int:
    async with SessionLocal() as session:
        out = await collect(session)

    print("=" * 64)
    print("集成订阅跨环境换用存量审计(部署前核对;只读)")
    print("=" * 64)
    print(f"订阅总数                  : {out['subscriptions']}")
    print(f"绑定了执行配置的订阅      : {out['bound']}")
    print(f"跨环境换用(升级后会暂停) : {len(out['crossEnv'])}")
    print(f"解析不了的订阅            : {len(out['unresolved'])}")
    print()
    if out["crossEnv"]:
        print("── 清单(前 50,全量见 --json)──")
        for item in out["crossEnv"][:50]:
            print(_line(item))
        if len(out["crossEnv"]) > 50:
            print(f"  …(共 {len(out['crossEnv'])} 条)")
        print()
        print("处置:升级后派发段会暂停 precheck_config(确认与恢复同样被拦)。"
              "请通知订阅人在执行配置里把换用目标改到模板所在环境、或解除"
              "绑定,再恢复订阅。")
    else:
        print("✅ 没有跨环境换用的订阅 —— 升级不会因此暂停任何订阅。")
    if out["unresolved"]:
        print("\n── 解析不了的订阅(前 20;派发段会按各自的原因暂停)──")
        for item in out["unresolved"][:20]:
            print(f"  订阅 #{item['subscriptionId']}  "
                  f"模板 #{item['templateId']}  [{item['reason']}]")

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n明细已写入 {json_out}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", type=Path, default=None,
                    help="全量明细输出路径(缺省只打印汇总)")
    args = ap.parse_args()
    raise SystemExit(asyncio.run(main(args.json)))
