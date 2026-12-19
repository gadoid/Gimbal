"""执行配置里失效绑定的存量审计(多用户执行 · 映射来源;台账 §3.111)。

只读连接平台 PG,不写任何表。遍历 ``exec_configs`` 的每一行(个人行与
项目行),逐个服务条目判两类绑定,口径与写闸 ``validate_slot_overrides``
及参与者写闸同一套 —— 目标条目须存在、且与声明侧同基础服务:

* ``bindings``(旧换用):声明条目与换用目标都须存在、同基础服务;
* ``participants``(参与者映射):映射到的条目须存在、与该条 ``service``
  的基础服务同(别名式的服务键折回它的基础服务);
* ``service`` 重复(2026-12-19,第十三份评审 P1-03):同一个服务出现多条
  子配置 —— 参与者绑定、carry 按服务只取最后一条,前一条的不生效。写
  入口(创建 / PATCH / 复制)现在查重(422 ``exec_config_duplicate_service``),
  存量行在这里点名。这一类运行期**不拦**,读面没有改;
* ``service`` 带首尾空白 / 纯空白(2026-12-19,第十四份评审 P2-01):这样的
  服务键与任何步骤服务都对不上,这一条的参与者绑定、carry 不生效;此前
  直写 API 能存进去(查重按原样比,``"a"`` 与 ``"a "`` 算两个服务)。写
  入口现在拒(422 ``exec_config_service_key_invalid``)。运行期**不拦**,
  读面没有改。首尾的 BOM(U+FEFF)同算(2026-12-20,第十五份评审 P3-01):
  前端 ``trim()`` 去得掉、Python ``strip()`` 去不掉的字符只有这一个,
  ``"\\ufeffa"`` 与 ``"a"`` 在页面上是同一个名字、在后端是两个键。

写闸只在保存时过一次;之后条目可以被重指(external 条目)或删掉同名重建,
而绑定是配置里的 JSON,条目的引用计数管不到。运行期现在会在解析时复核
(``slot_lookup_overrides`` / 参与者解析:预检 contextError、派发与令牌面
409 ``slot_alias_unknown`` / ``slot_alias_mismatch`` /
``participant_binding_stale``)—— **部署前在目标库上跑一遍**,就知道有
多少存量配置会被拦、该找谁重新绑定。

输出只含 id 与名字,不含任何凭证或地址。

用法::

    python scripts/audit_stale_exec_config_bindings.py [--json OUT]

连接复用后端 ``app.core.db.SessionLocal``(``backend/.env`` 的
DATABASE_URL);只做 SELECT,不落任何变更。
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
from app.models.exec_config import ExecConfig
from app.models.service_identity import ServiceIdentity
from app.services.service_aliases import (
    duplicate_services,
    malformed_service_key_reason,
    malformed_service_keys,
)

# 服务名重复 / 带空白 / 带 BOM 与写面闸同一实现(validate_systems_shape):
# 这里判出来的就是写入口会拦的


def _reason(registry: dict[str, str], declared_base: str,
            target: object) -> str | None:
    """换用 / 映射到的条目现在能不能用:不存在 → ``target_missing``;基础
    服务与声明侧不同 → ``base_mismatch``;能用 = None。"""
    name = str(target or "")
    if name not in registry:
        return "target_missing"
    if registry[name] != declared_base:
        return "base_mismatch"
    return None


async def collect(session) -> dict:
    """逐行逐条判。→ ``{configs, configsWithIssues, staleBindings,
    staleParticipants, duplicateServices, malformedServices}``;四个清单按
    配置行 id 升序。前两个每项带配置 id / 名称 / 归属、服务键、声明侧、
    目标、目标现在的基础服务与原因;第三个带配置 id / 名称 / 归属、重复的
    服务键与出现次数;第四个带配置 id / 名称 / 归属、带空白 / BOM 的服务键
    (原样)与原因(``padded`` 首尾空白 / ``bom`` 首尾 BOM / ``blank`` 去掉
    之后是空)。``configsWithIssues`` 是四个清单涉及的配置行并集的行数。"""
    registry = {name: base for name, base in (await session.execute(
        select(ServiceIdentity.alias_name,
               ServiceIdentity.base_service))).all()}
    rows = (await session.execute(select(
        ExecConfig.id, ExecConfig.name, ExecConfig.principal_id,
        ExecConfig.project_id, ExecConfig.payload).order_by(
        ExecConfig.id))).all()

    stale_bindings: list[dict] = []
    stale_participants: list[dict] = []
    duplicate: list[dict] = []
    malformed: list[dict] = []
    for cfg_id, name, principal_id, project_id, payload in rows:
        owner = {
            "configId": cfg_id, "name": name,
            "scope": "personal" if principal_id is not None else "project",
            "ownerId": principal_id, "projectId": project_id,
        }
        systems = (payload or {}).get("systems") or []
        for svc, count in duplicate_services(systems).items():
            duplicate.append({**owner, "system": svc, "type": "duplicate",
                              "count": count})
        for key in malformed_service_keys(systems):
            malformed.append({
                **owner, "system": key, "type": "malformed",
                "reason": malformed_service_key_reason(key)})
        for system in systems:
            if not isinstance(system, dict):
                continue
            service = str(system.get("service") or "")
            # 别名式的服务键(登记条目)折回它的基础服务;目录服务即自身
            service_base = registry.get(service, service)
            bindings = system.get("bindings")
            for declared, target in (bindings or {}).items():
                if declared == target:
                    continue
                declared_base = registry.get(str(declared))
                if declared_base is None:
                    reason = "declared_missing"
                else:
                    reason = _reason(registry, declared_base, target)
                if reason is not None:
                    stale_bindings.append({
                        **owner, "system": service, "type": "binding",
                        "declared": declared, "target": target,
                        "targetBase": registry.get(str(target or "")),
                        "reason": reason})
            mapping = system.get("participants")
            for key, target in (mapping or {}).items():
                reason = _reason(registry, service_base, target)
                if reason is not None:
                    stale_participants.append({
                        **owner, "system": service, "type": "participant",
                        "declared": key, "target": target,
                        "targetBase": registry.get(str(target or "")),
                        "reason": reason})

    affected = {item["configId"] for item in (*stale_bindings,
                                              *stale_participants,
                                              *duplicate, *malformed)}
    return {
        "configs": len(rows),
        "configsWithIssues": len(affected),
        "staleBindings": stale_bindings,
        "staleParticipants": stale_participants,
        "duplicateServices": duplicate,
        "malformedServices": malformed,
    }


def _line(item: dict) -> str:
    head = (f"  配置 #{item['configId']}「{item['name']}」"
            f"({item['scope']})")
    if item["type"] == "duplicate":
        return (f"{head}  服务 {item['system']}  服务名重复 ×{item['count']}"
                "  [运行期不拦:参与者绑定、carry 按服务只取最后一条]")
    if item["type"] == "malformed":
        why = {"blank": "纯空白",
               "bom": "首尾 BOM(U+FEFF,不可见)"}.get(item["reason"], "首尾空白")
        return (f"{head}  服务名 {item['system']!r}  [{why};运行期不拦:与任何"
                "步骤服务都对不上,这一条的参与者绑定、carry 不生效]")
    kind = "换用" if item["type"] == "binding" else "参与者"
    return (f"{head}  服务 {item['system']}  {kind} "
            f"{item['declared']} → {item['target']}"
            f"  [{item['reason']};目标现在属于 "
            f"{item['targetBase'] or '(不存在)'}]")


async def main(json_out: Path | None) -> int:
    async with SessionLocal() as session:
        out = await collect(session)

    print("=" * 64)
    print("执行配置失效绑定存量审计(部署前核对;只读)")
    print("=" * 64)
    print(f"执行配置行总数            : {out['configs']}")
    print(f"有问题的配置行数          : {out['configsWithIssues']}"
          "(失效绑定 / 服务名重复 / 服务名带空白 / BOM)")
    print(f"失效的换用(bindings)    : {len(out['staleBindings'])}")
    print(f"失效的参与者映射          : {len(out['staleParticipants'])}")
    print(f"服务名重复的子配置        : {len(out['duplicateServices'])}")
    print(f"服务名带空白/BOM 的子配置 : {len(out['malformedServices'])}")
    print()
    stale = (*out["staleBindings"], *out["staleParticipants"])
    hits = (*stale, *out["duplicateServices"], *out["malformedServices"])
    if hits:
        print("── 清单(前 50,全量见 --json)──")
        for item in hits[:50]:
            print(_line(item))
        if len(hits) > 50:
            print(f"  …(共 {len(hits)} 条)")
        print()
    if stale:
        print("处置(失效绑定):运行期会在解析时拒绝(slot_alias_unknown / "
              "slot_alias_mismatch / participant_binding_stale),"
              "不会装载跨服务的身份。请通知配置属主 / 项目负责人到执行"
              "配置里重新绑定后再发起。")
    else:
        print("✅ 没有失效的绑定 —— 现有执行配置在运行期复核下都能照常使用。")
    if out["duplicateServices"]:
        print()
        print("处置(服务名重复):运行期不拦 —— 参与者绑定、carry 按服务只取"
              "最后一条,前一条的不生效;复制与改子配置会被写入口拦(422 "
              "exec_config_duplicate_service)。请配置属主 / 项目负责人把"
              "同一服务的多条子配置合并成一条后再保存。")
    if out["malformedServices"]:
        print()
        print("处置(服务名带空白 / BOM):运行期不拦 —— 这样的服务键与任何步骤"
              "服务都对不上,这一条的参与者绑定、carry 不生效;复制与改子配置会"
              "被写入口拦(422 exec_config_service_key_invalid)。请配置属主 / "
              "项目负责人去掉首尾空白(纯空白的是无效条目,删掉);带 BOM 的把"
              "服务名重新敲一遍(别从表格 / 文本里复制)再保存。")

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
