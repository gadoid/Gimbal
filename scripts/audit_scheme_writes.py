"""方案写调用的观测对账(改造计划 S00「旧写入观测」;台账 §3.193)。只读。

输入:uvicorn 访问日志(一个或多个文件,``-`` 读 stdin)+ 平台 PG 里的方案写
审计行(``scheme.create`` / ``scheme.update`` / ``scheme.delete``,每次成功写入
一行,严格同事务)。输出:日志覆盖窗口、按接口 × 结果的请求数、旧接口占比、
审计行按来源 × 日的成功数、逐日对账(不符 / 未覆盖 / 无请求面的来源)。

口径:旧 PUT 即使三个绑定标记全空也算旧调用(只看接口);被拒(403 / 404 /
409 / 422)与 5xx 的请求没有写入、不该有审计行;某天有审计行却没有任何日志
覆盖 → 按未知,不下结论。日志里只有方法、路径(场景 / 方案编号)与状态码,
没有请求体、凭证或业务数据。

用法::

    python scripts/audit_scheme_writes.py --access-log <访问日志文件> \\
        [--access-log ...] [--since 2026-12-29] [--until 2026-12-31] \\
        [--year 2026] [--json OUT]

共享开发机的访问日志在 journald 里,先导出再喂进来::

    journalctl -u gimbal-platform --since "2026-12-29" -o short-iso > access.log

``short-iso`` 行首是 ISO 时间戳;syslog 格式(``Dec 29 20:03:49``)不带年份,
用 ``--year`` 补;两种都认不出的行记为「没时间」,覆盖窗口不算它们。
「日」按本机时间算(审计行 ``created_at`` 是 UTC,查回来先换成本机时间)。
退出码:0 = 对平;1 = 有不符 / 未覆盖 / 未映射;2 = 日志覆盖不到任何一天,
无法对账。
连接复用后端 ``app.core.db.SessionLocal``(``backend/.env`` 的 DATABASE_URL),
会话置只读,只做 SELECT,不落任何变更。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import select, text

_REPO = Path(__file__).resolve().parents[1]
_BACKEND = _REPO / "src" / "gimbal-platform" / "backend"
sys.path.insert(0, str(_BACKEND))

from app.core.db import SessionLocal
from app.models.permission import AuditLog
from app.services import scheme_write_observation as obs


def read_records(paths: list[str], year: int | None,
                 since: datetime | None, until: datetime | None) -> list[dict]:
    records: list[dict] = []
    for p in paths:
        lines = (sys.stdin.read().splitlines() if p == "-"
                 else Path(p).read_text(encoding="utf-8", errors="replace").splitlines())
        for line in lines:
            r = obs.parse_access_line(line, year)
            if r is None:
                continue
            if r["ts"] is not None:
                if since and r["ts"] < since:
                    continue
                if until and r["ts"] >= until:
                    continue
            records.append(r)
    return records


async def fetch_audit_rows(since: datetime | None, until: datetime | None) -> list[dict]:
    """审计行(成功写入)。``since`` / ``until`` 是本机时间的边界,查表前换成
    UTC(``created_at`` 是 timestamptz);取回的时间再换回本机时间,与访问
    日志按同一种「日」对账。"""
    async with SessionLocal() as s:
        await s.execute(text("SET default_transaction_read_only = on"))
        stmt = select(AuditLog.action, AuditLog.detail, AuditLog.created_at).where(
            AuditLog.action.in_(obs.AUDIT_ACTIONS))
        if since:
            stmt = stmt.where(AuditLog.created_at >= obs.local_to_utc(since))
        if until:
            stmt = stmt.where(AuditLog.created_at < obs.local_to_utc(until))
        rows = (await s.execute(stmt.order_by(AuditLog.created_at))).all()
    return [{"action": a, "source": (d or {}).get("source"),
             "ts": obs.utc_to_local(ts)} for a, d, ts in rows]


def _day(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def build_report(records: list[dict], audit_rows: list[dict]) -> dict:
    counted = obs.count_requests(records)
    start, end = obs.coverage(records)
    rec = obs.reconcile(counted["by_day"], audit_rows)
    audit_by_source_day: Counter = Counter(
        (r.get("source"), r["ts"].date()) for r in audit_rows)
    audit_by_source: Counter = Counter(r.get("source") for r in audit_rows)
    return {
        "coverage": {"start": start.isoformat() if start else None,
                     "end": end.isoformat() if end else None,
                     "requests": len(records),
                     "undated": counted["undated"]},
        "requests": {k: {o: counted["by_kind"].get((k, o), 0)
                         for o in ("committed", "rejected", "error", "other")}
                     for k in obs.KINDS},
        "legacy_share": obs.legacy_share(counted["by_kind"]),
        "audit": {"by_source": dict(audit_by_source),
                  "by_source_day": {f"{obs.fmt_day(d)} {src}": n
                                    for (src, d), n in sorted(audit_by_source_day.items(),
                                                              key=lambda kv: (kv[0][1], kv[0][0] or ""))}},
        "reconcile": {
            "days": [obs.fmt_day(d) for d in rec["days"]],
            "mismatch": [{**m, "day": obs.fmt_day(m["day"])} for m in rec["mismatch"]],
            "uncovered": [{**u, "day": obs.fmt_day(u["day"])} for u in rec["uncovered"]],
            "audit_without_request": [
                {"action": a, "source": s, "day": obs.fmt_day(d), "audited": n}
                for (a, s, d), n in sorted(rec["audit_without_request"].items(),
                                           key=lambda kv: (kv[0][2], kv[0][0]))],
            "unmapped": [{"action": a, "source": s, "rows": n}
                         for (a, s), n in sorted(rec["unmapped"].items(),
                                                 key=lambda kv: (kv[0][0], kv[0][1] or ""))],
            "ok": rec["ok"],
        },
    }


def print_report(rep: dict) -> None:
    cov = rep["coverage"]
    print("=" * 64)
    print("方案写调用观测对账(改造计划 S00;只读)")
    print("=" * 64)
    if cov["requests"] == 0:
        print("日志里没有方案写调用:无法建立覆盖窗口,旧写调用量 = 未知")
    elif cov["start"] is None:
        print(f"方案写调用 {cov['requests']} 条全都没时间:覆盖窗口建不起来,无法对账")
    else:
        print(f"覆盖窗口: {cov['start']} ~ {cov['end']}"
              f"(方案写调用 {cov['requests']} 条;没时间的 {cov['undated']} 条)")
    print("\n请求数(接口 × 结果):")
    for k in obs.KINDS:
        r = rep["requests"][k]
        if any(r.values()):
            print(f"  {k:<12} 已提交 {r['committed']:>4}  被拒 {r['rejected']:>3}"
                  f"  出错 {r['error']:>3}  其它 {r['other']:>3}")
    share = rep["legacy_share"]
    print("\n旧接口占已提交写调用的比例: "
          + ("未知(没有已提交的写调用)" if share is None else f"{share:.1%}")
          + "(旧创建 / 整稿 PUT / 修复)")
    print("\n审计行(成功写入,按来源):",
          rep["audit"]["by_source"] or "无")
    for k, n in rep["audit"]["by_source_day"].items():
        print(f"  {k}: {n}")
    r = rep["reconcile"]
    print(f"\n对账:{len(r['days'])} 天;不符 {len(r['mismatch'])} 处;"
          f"未覆盖 {len(r['uncovered'])} 处;无请求面的来源 {len(r['audit_without_request'])} 项;"
          f"未映射 {len(r['unmapped'])} 项")
    for m in r["mismatch"]:
        print(f"  不符   {m['day']} {m['kind']}: 已提交请求 {m['committed']} / 审计行 {m['audited']}")
    for u in r["uncovered"]:
        print(f"  未覆盖 {u['day']} {u['kind']}: 审计行 {u['audited']},日志里这天没有方案写调用")
    for a in r["audit_without_request"]:
        print(f"  无请求面 {a['day']} {a['action']}/{a['source']}: {a['audited']}(不与日志比)")
    for u in r["unmapped"]:
        print(f"  未映射 {u['action']}/{u['source']}: {u['rows']}")
    if cov["start"] is None:
        verdict = "未知(日志覆盖不到任何一天,无法对账)"
    elif r["ok"]:
        verdict = "对平"
    else:
        verdict = "有不符 / 未覆盖,见上"
    print("\n结论: " + verdict)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--access-log", action="append", default=[],
                    help="uvicorn 访问日志文件;可重复;- 读 stdin")
    ap.add_argument("--since", type=_day, default=None, help="只看这天起(含)")
    ap.add_argument("--until", type=_day, default=None, help="只看这天前(不含)")
    ap.add_argument("--year", type=int, default=None,
                    help="syslog 格式的时间戳不带年份,用它补")
    ap.add_argument("--json", type=Path, default=None, help="报告另存 JSON")
    args = ap.parse_args()
    since = (datetime.combine(args.since, time.min) if args.since
             else None)
    until = (datetime.combine(args.until + timedelta(days=1), time.min) if args.until
             else None)
    records = read_records(args.access_log, args.year, since, until)
    audit_rows = asyncio.run(fetch_audit_rows(since, until))
    rep = build_report(records, audit_rows)
    print_report(rep)
    if args.json:
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        print(f"报告已存 {args.json}")
    if rep["coverage"]["start"] is None:
        return 2
    return 0 if rep["reconcile"]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
