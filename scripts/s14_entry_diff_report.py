"""S14 按调用入口的差异报告(改造计划 S14;台账 §3.205)。只读。

**退役注记(剥离兼容层批 1,2026-12-31)**:基线对照使命已完结 —— 原
「旧入口 22 条与基线逐字节相同」的事实记录在台账 §3.205,是当时兼容层
在位的证明。批 1 起换用语义已统一(用户拍板「旧入口按新规则」),
``test_s14_compatibility.py`` 翻口径成统一行为的常规回归,本脚本不再
有对照对象;保留在库供历史报告复现,不再进任何门。

输入:同一份 ``tests/test_s14_compatibility.py`` 在**基线树**与**当前树**上各跑一遍
的两份 junit XML(``--junitxml`` + ``-o junit_family=xunit1``),每条用例的 ``s14``
属性是枚举值事实(最终身份 / 环境 / 地址 / 凭证池 / Carry / 圈定 / 执行条数 /
配置来源 / 幂等结果……,字母与枚举,不含 id 与时间戳)。
输出:按调用入口分组的对照表与结论(markdown,可另存文件)。

分类(收敛稿「默认配置里的换用」三行):

* **旧入口**(第 2、3 行:旧客户端、旧方案兼容入口、令牌、场景集与图单元、集成订阅、
  历史重跑,以及 Adhoc / 复制导入 / 发布 / 归档处置):基线事实 == 当前事实才算
  「不漂移」;不等 = 「有差异」(未预期变化);一侧有用例另一侧没有、或任一侧不是
  通过 = 「未证明」—— 未证明等价的旧方案留在兼容区,新版跟随不向它开放;
* **新版跟随**(第 1 行,``test_v2_*``,单列):基线树没有新版契约时 skip 是预期;
  当前树通过即「跟随 = 显式」(用例内部断言两侧事实相同、只差由谁定)。基线也有
  事实时(拿更晚的树当基线)同样逐字节比对。

用法::

    python scripts/s14_entry_diff_report.py --baseline s14-base.xml --current s14-cur.xml \\
        [--md docs/.../s14.md] [--baseline-ref 41269b61] [--current-ref <sha>]

退出码:0 = 旧入口全部不漂移、新版跟随全部成立;1 = 有差异或有未证明;2 = 输入缺
``s14`` 事实(没按 xunit1 跑,或两份文件不是同一份用例跑出来的)。
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

#: 用例 id → 调用入口(按「test_<名字>[<参数>]」匹配;先匹配先得)。
#: 顺序即报告里的分组顺序。
ENTRY_GROUPS: OrderedDict[str, list[tuple[str, str]]] = OrderedDict([
    ("旧客户端 / 旧方案兼容入口", [
        ("test_legacy_entry[legacy]", "不选(旧客户端)"),
        ("test_legacy_entry[legacy-follow]", "明确跟随项目默认"),
        ("test_legacy_entry[legacy-explicit]", "显式选同一行"),
        ("test_legacy_entry[pinned]", "方案固定(兼容入口)"),
    ]),
    ("令牌标准", [
        ("test_legacy_entry[personal-token]", "个人令牌"),
        ("test_legacy_entry[project-token]", "项目令牌"),
    ]),
    ("RAW", [
        ("test_legacy_entry[personal-raw]", "个人令牌 RAW"),
        ("test_legacy_entry[project-raw]", "项目令牌 RAW"),
    ]),
    ("场景集 / 编排图", [
        ("test_legacy_entry[aggregate]", "场景集聚合"),
        ("test_legacy_entry[suite]", "场景集编排"),
        ("test_legacy_entry[graph]", "编排图单元"),
    ]),
    ("Adhoc", [
        ("test_adhoc_entry[personal-none]", "个人令牌 · 未选配置"),
        ("test_adhoc_entry[personal-explicit]", "个人令牌 · 显式个人配置"),
        ("test_adhoc_entry[project-none]", "项目令牌 · 未选配置(取默认行)"),
        ("test_adhoc_entry[project-explicit]", "项目令牌 · 显式本项目行"),
    ]),
    ("复制 / 发布", [
        ("test_copy_and_publish", "复制到同项目 + 发布到公共项目"),
    ]),
    ("复制导入", [
        ("test_asset_import[repointed]", "目标项目有同名配置(重指)"),
        ("test_asset_import[unresolved]", "接不上(不固定,跟默认行)"),
    ]),
    ("归档 / 处置", [
        ("test_archive_and_disposal", "归档 → 恢复;配置行处置 → 解离固定"),
    ]),
    ("集成确认", [
        ("test_subscription_project_default", "跟随项目默认换用;变更后暂停"),
    ]),
    ("历史重跑", [
        ("test_ordinary_replay", "普通重跑(回放首发终值)"),
        ("test_integration_rerun", "集成重跑(按当前确认的订阅)"),
    ]),
])

V2_PREFIX = "test_v2_"


def load(path: Path) -> OrderedDict[str, tuple[str, dict | None]]:
    """junit XML → {用例 id: (状态, s14 事实)};状态 ∈ pass / fail / skip / error。"""
    out: OrderedDict[str, tuple[str, dict | None]] = OrderedDict()
    for tc in ET.parse(path).getroot().iter("testcase"):
        if tc.find("error") is not None:
            status = "error"
        elif tc.find("failure") is not None:
            status = "fail"
        elif tc.find("skipped") is not None:
            status = "skip"
        else:
            status = "pass"
        raw = next((p.get("value") for p in tc.iter("property")
                    if p.get("name") == "s14"), None)
        out[tc.get("name", "")] = (status, json.loads(raw) if raw else None)
    return out


def render(facts: dict | None) -> str:
    """事实 → 一格文字(按键名排序;嵌套的紧凑 JSON)。"""
    if facts is None:
        return "—"
    parts = []
    for k in sorted(facts):
        v = facts[k]
        parts.append(f"{k}={v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")
    return " / ".join(parts)


def classify(name: str, base: tuple[str, dict | None] | None,
             cur: tuple[str, dict | None] | None) -> tuple[str, str]:
    """一条用例的结论:(类别, 结论)。类别 ∈ legacy / v2 / unknown。"""
    if name.startswith(V2_PREFIX):
        if cur is None:
            return "v2", "未证明(当前树没有这条用例)"
        if cur[0] != "pass":
            return "v2", "不成立(当前树未通过)"
        if base is None or base[0] == "skip":
            return "v2", "跟随 = 显式(当前树;基线没有新版契约)"
        if base[0] != "pass":
            return "v2", "未证明(基线未通过)"
        return "v2", ("不漂移" if base[1] == cur[1] else "有差异")
    if base is None or cur is None:
        return "legacy", "未证明(只有一侧有这条用例)"
    if base[0] != "pass" or cur[0] != "pass":
        why = "基线" if base[0] != "pass" else "当前"
        return "legacy", f"未证明({why}树未通过)"
    if base[1] is None or cur[1] is None:
        return "legacy", "未证明(没有 s14 事实)"
    return "legacy", ("不漂移" if base[1] == cur[1] else "有差异")


def build(base: OrderedDict[str, tuple[str, dict | None]],
          cur: OrderedDict[str, tuple[str, dict | None]], *,
          baseline_ref: str, current_ref: str) -> tuple[str, dict]:
    names = list(OrderedDict.fromkeys([*base.keys(), *cur.keys()]))
    rows = {n: classify(n, base.get(n), cur.get(n)) for n in names}
    known = [n for group in ENTRY_GROUPS.values() for n, _ in group]
    grouped = {n for n in known}
    unknown = [n for n in names if n not in grouped and not n.startswith(V2_PREFIX)]

    legacy = [n for n, (kind, _) in rows.items() if kind == "legacy"]
    v2 = [n for n, (kind, _) in rows.items() if kind == "v2"]
    counted = {"不漂移": 0, "有差异": 0}
    unproven = 0
    for n in legacy:
        verdict = rows[n][1]
        if verdict == "不漂移":
            counted["不漂移"] += 1
        elif verdict == "有差异":
            counted["有差异"] += 1
        else:
            unproven += 1
    v2_ok = sum(1 for n in v2 if rows[n][1].startswith(("跟随 = 显式", "不漂移")))
    v2_bad = len(v2) - v2_ok

    lines = ["# S14 按调用入口的差异报告", ""]
    lines.append(f"- 基线树:`{baseline_ref}`;当前树:`{current_ref}`;"
                 f"生成于 {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}")
    lines.append(f"- 同一份 `tests/test_s14_compatibility.py`:基线 {len(base)} 条、"
                 f"当前 {len(cur)} 条;每条只记枚举值事实")
    lines.append(f"- **旧入口 {len(legacy)} 条:不漂移 {counted['不漂移']} / "
                 f"有差异 {counted['有差异']} / 未证明 {unproven}**")
    lines.append(f"- **新版跟随(单列){len(v2)} 条:成立 {v2_ok} / 不成立或未证明 {v2_bad}**")
    if not legacy or counted["不漂移"] != len(legacy) or v2_bad:
        lines.append("- **结论:未全部证明等价 —— 有差异 / 未证明的入口留在兼容区,"
                     "新版跟随不向它开放**")
    else:
        lines.append("- **结论:旧入口逐条不漂移;新版跟随与显式选同一行等价**")
    lines.append("")

    lines.append("## 旧入口:基线 × 当前")
    lines.append("")
    lines.append("| 调用入口 | 用例 | 基线事实 | 当前事实 | 结论 |")
    lines.append("|---|---|---|---|---|")
    for group, items in ENTRY_GROUPS.items():
        for name, label in items:
            if name not in rows:
                continue
            kind, verdict = rows[name]
            if kind != "legacy":
                continue
            b, c = base.get(name), cur.get(name)
            cur_cell = "同基线" if (b and c and b[1] == c[1]) else render(c[1] if c else None)
            base_cell = render(b[1] if b and b[0] == "pass" else None)
            if b and b[0] != "pass":
                base_cell = f"({b[0]})"
            if c and c[0] != "pass":
                cur_cell = f"({c[0]})"
            lines.append(f"| {group} | {label} | {base_cell} | {cur_cell} | {verdict} |")
    for name in unknown:
        kind, verdict = rows[name]
        b, c = base.get(name), cur.get(name)
        lines.append(f"| (未分组) | `{name}` | {render(b[1] if b else None)} | "
                     f"{render(c[1] if c else None)} | {verdict} |")
    lines.append("")

    lines.append("## 新版跟随(单列;换用矩阵第 1 行)")
    lines.append("")
    lines.append("| 用例 | 当前事实 | 结论 |")
    lines.append("|---|---|---|")
    for name in names:
        if name.startswith(V2_PREFIX):
            _, verdict = rows[name]
            lines.append(f"| `{name}` | {render(cur[name][1]) if name in cur else '—'} | {verdict} |")
    lines.append("")

    lines.append("## 未预期变化 / 未证明")
    lines.append("")
    flagged = [(n, rows[n][1]) for n in names
               if rows[n][1].startswith(("有差异", "未证明", "不成立"))]
    if not flagged:
        lines.append("无。")
    for n, verdict in flagged:
        b, c = base.get(n), cur.get(n)
        lines.append(f"- `{n}`:{verdict}")
        lines.append(f"  - 基线:{render(b[1]) if b else '—'}")
        lines.append(f"  - 当前:{render(c[1]) if c else '—'}")
    lines.append("")
    summary = {"legacy": len(legacy), **counted, "unproven": unproven,
               "v2": len(v2), "v2_ok": v2_ok, "v2_bad": v2_bad,
               "ok": bool(legacy) and counted["不漂移"] == len(legacy) and not v2_bad}
    return "\n".join(lines), summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", type=Path, required=True, help="基线树的 junit XML")
    ap.add_argument("--current", type=Path, required=True, help="当前树的 junit XML")
    ap.add_argument("--baseline-ref", default="baseline", help="基线的提交号(写进报告)")
    ap.add_argument("--current-ref", default="current", help="当前的提交号(写进报告)")
    ap.add_argument("--md", type=Path, default=None, help="报告另存 markdown")
    args = ap.parse_args(argv)

    base, cur = load(args.baseline), load(args.current)
    if not any(f for _, f in base.values()) or not any(f for _, f in cur.values()):
        print("两份 XML 里都没有 s14 事实:确认用 -o junit_family=xunit1 跑的、"
              "且是 test_s14_compatibility.py 的结果", file=sys.stderr)
        return 2
    report, summary = build(base, cur, baseline_ref=args.baseline_ref,
                            current_ref=args.current_ref)
    print(report)
    print(json.dumps(summary, ensure_ascii=False))
    if args.md:
        args.md.write_text(report, encoding="utf-8", newline="\n")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
