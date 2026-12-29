"""方案写调用的访问日志计数与对账(改造计划 S00「旧写入观测」;台账 §3.193)。

审计行(``scheme_write_audit``)只记**成功写入**;「旧写调用有多少、被拒了多少、
成功数对不对得上」要看访问日志 —— 它独立于业务事务,是审计行的对账面。这里
只有纯函数:解析 uvicorn 访问日志行、按接口 / 结果 / 日期计数、与审计行按日
对账。IO 在 ``scripts/audit_scheme_writes.py``(只读)。

访问日志行形如 ``INFO:     127.0.0.1:13205 - "PUT /api/scenarios/sc-1/run-schemes/rs-1 HTTP/1.1" 200 OK``,
前面可能有 journald / loguru 的时间戳;几种常见写法都认,认不出就记 ``None``
(覆盖窗口按有时间的行算,没时间的行单列)。只读方法、路径、状态码;路径里
只有场景 / 方案编号,没有请求体、凭证与业务数据。

口径(改造计划 S00 旧写入观测):

* 旧 PUT 即使三个绑定标记全空也算旧调用 —— 这里只看接口,不看内容。
* 结果三分:2xx = 已提交;403 / 404 / 409 / 422 = 被拒(没有写入,不会有审计行);
  5xx = 出错(事务回滚,同样不该有审计行)。
* 对账按日、按接口种类:已提交的请求数应等于对应来源的审计行数。对不上、或
  某天有审计行却没有日志覆盖,都列成「不符 / 未知」,不下结论。
* 「日」是本机时间的日期:访问日志本来就是本机时间,审计行 ``created_at``
  是 UTC(``utc_to_local`` 换过来)—— 不换的话 UTC+8 上 0~8 点的写入会
  落到前一天,对出假「不符」。
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, date, datetime

REQUEST_RE = re.compile(
    r'"(?P<method>[A-Z]+) (?P<path>[^ ?"]+)(?:\?[^ "]*)? HTTP/[\d.]+" (?P<status>\d{3})')
_TS_ISO = re.compile(
    r"(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)")
_TS_UTC_OFFSET = re.compile(r"([+-]\d{2})(\d{2})$")
# journald short / syslog:「Dec 29 20:03:49」;不带年份,由调用方按需补
_TS_SYSLOG = re.compile(r"(?P<ts>[A-Z][a-z]{2} +\d{1,2} \d{2}:\d{2}:\d{2})\s")
_WRITE_PATH = re.compile(r"^/api/scenarios/(?P<sid>[^/]+)/run-schemes(?P<rest>/.+)?$")

#: 接口种类。``edit`` = S10 的新编辑命令(PATCH 方案本身);``other_write`` =
#: 其余落在 run-schemes 下的写方法(别的子路径上的 PATCH、没见过的命令)——
#: 都算写调用,单列不猜;GET / HEAD / OPTIONS 不算。
KINDS = ("create", "legacy_put", "edit", "delete", "repair", "other_write")
#: 旧写接口(退出的判据是这三类归零;repair 已是仅有的合法改绑入口,一并看)
LEGACY_KINDS = ("create", "legacy_put", "repair")
#: 审计行 (action, source) → 接口种类;None = 没有 HTTP 请求面(资产导入),
#: 对账时单列、不与访问日志比
AUDIT_TO_KIND = {
    ("scheme.create", "create"): "create",
    ("scheme.create", "import_copy"): None,
    ("scheme.update", "legacy_put"): "legacy_put",
    ("scheme.update", "repair"): "repair",
    ("scheme.update", "edit"): "edit",
    ("scheme.delete", "delete"): "delete",
}
AUDIT_ACTIONS = tuple(sorted({a for a, _ in AUDIT_TO_KIND}))

#: 被拒的状态码(没有写入,不该有审计行)
REJECTED = frozenset({403, 404, 409, 422})


def parse_timestamp(line: str, default_year: int | None = None) -> datetime | None:
    """行内的时间戳,统一成**本机时间的裸值**:ISO 8601(带时区的换算到
    本机;裸值当本机时间)与「Mon DD HH:MM:SS」(不带年份,由调用方补);
    都没有 → None。"""
    m = _TS_ISO.search(line)
    if m:
        try:
            return to_local_naive(datetime.fromisoformat(_iso(m.group("ts"))))
        except ValueError:
            return None
    m = _TS_SYSLOG.search(line)
    if m:
        try:
            dt = datetime.strptime(m.group("ts").strip(), "%b %d %H:%M:%S")
        except ValueError:
            return None
        return dt.replace(year=default_year) if default_year else dt
    return None


def _iso(ts: str) -> str:
    """``fromisoformat`` 认的写法:空格 / 逗号变体与 ``Z``、无冒号的时区偏移。"""
    ts = ts.replace(" ", "T").replace(",", ".")
    if ts.endswith("Z"):
        return ts[:-1] + "+00:00"
    m = _TS_UTC_OFFSET.search(ts)
    if m:
        ts = f"{ts[:m.start()]}{m.group(1)}:{m.group(2)}"
    return ts


def to_local_naive(ts: datetime) -> datetime:
    """带时区的时间换到本机时区后去掉 tzinfo;裸值原样(日志里的裸时间戳
    就是本机时间)。对账按「本机时间的日期」分日,两边都得先过这里。"""
    return ts.astimezone().replace(tzinfo=None) if ts.tzinfo else ts


def utc_to_local(ts: datetime) -> datetime:
    """审计行 ``created_at``(timestamptz;裸值按 UTC 口径,UtcDateTime)→
    本机时间裸值 —— 不换的话 UTC+8 上 0~8 点的写入会落到前一天,与访问
    日志对出假「不符」。"""
    return to_local_naive(ts.replace(tzinfo=UTC)
                          if ts.tzinfo is None else ts)


def local_to_utc(ts: datetime) -> datetime:
    """本机时间裸值 → UTC 裸值(给审计表 ``created_at`` 的区间过滤用)。"""
    return ts.astimezone(UTC).replace(tzinfo=None)


#: 读方法不算写调用(列表 / 单条读、健康探测)
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def classify(method: str, rest: str) -> str | None:
    """run-schemes 下的调用按方法 + 子路径归类;读方法 → None。"""
    if method in _READ_METHODS:
        return None
    if method == "POST" and not rest:
        return "create"
    if rest.count("/") == 1:
        return {"PUT": "legacy_put", "PATCH": "edit",
                "DELETE": "delete"}.get(method, "other_write")
    if method == "POST" and rest.rsplit("/", 1)[-1] in ("rebind-combo",
                                                        "confirm-no-combo"):
        return "repair"
    return "other_write"


def parse_access_line(line: str, default_year: int | None = None) -> dict | None:
    """一行访问日志 → ``{method, path, status, kind, ts}``;不是方案写调用 → None。"""
    m = REQUEST_RE.search(line)
    if not m:
        return None
    path = m.group("path")
    w = _WRITE_PATH.match(path)
    if not w:
        return None
    method = m.group("method")
    kind = classify(method, w.group("rest") or "")
    if kind is None:
        return None
    return {"method": method, "path": path, "status": int(m.group("status")),
            "kind": kind, "ts": parse_timestamp(line, default_year)}


def outcome(status: int) -> str:
    if 200 <= status < 300:
        return "committed"
    if status in REJECTED:
        return "rejected"
    if status >= 500:
        return "error"
    return "other"


def count_requests(records: list[dict]) -> dict:
    """按 (接口, 结果) 与按日 (接口, 结果, 日期) 计数;没时间的行另计。"""
    by_kind: Counter = Counter()
    by_day: Counter = Counter()
    undated = 0
    for r in records:
        o = outcome(r["status"])
        by_kind[(r["kind"], o)] += 1
        if r["ts"] is None:
            undated += 1
        else:
            by_day[(r["kind"], o, r["ts"].date())] += 1
    return {"by_kind": by_kind, "by_day": by_day, "undated": undated}


def coverage(records: list[dict]) -> tuple[datetime | None, datetime | None]:
    """日志覆盖窗口:最早 / 最晚的有时间的方案写调用(没有 → (None, None))。"""
    ts = [r["ts"] for r in records if r["ts"] is not None]
    return (min(ts), max(ts)) if ts else (None, None)


def legacy_share(by_kind: Counter) -> float | None:
    """已提交的写调用里旧接口(旧创建 / 整稿 PUT / 修复)的占比;没有写调用 → None。"""
    committed = sum(n for (k, o), n in by_kind.items() if o == "committed")
    if not committed:
        return None
    legacy = sum(n for (k, o), n in by_kind.items()
                 if o == "committed" and k in LEGACY_KINDS)
    return legacy / committed


def reconcile(by_day: Counter, audit_rows: list[dict]) -> dict:
    """按日对账。``audit_rows`` = ``[{action, source, ts}]``(审计行,成功写入)。

    每个接口种类:某天已提交的请求数应等于对应来源的审计行数。产出三张清单:
    ``mismatch``(两边都有、数不等)、``uncovered``(有审计行、日志里这天一条
    方案写调用都没有 —— 覆盖不到,按未知)、``audit_without_request``(没有请求
    面的来源,如导入复制,单列不计不符)。"""
    audit_by_day: Counter = Counter()
    unmapped: Counter = Counter()
    no_request_face: Counter = Counter()
    for r in audit_rows:
        kind = AUDIT_TO_KIND.get((r["action"], r.get("source")))
        if kind is None and (r["action"], r.get("source")) in AUDIT_TO_KIND:
            no_request_face[(r["action"], r.get("source"), r["ts"].date())] += 1
        elif kind is None:
            unmapped[(r["action"], r.get("source"))] += 1
        else:
            audit_by_day[(kind, r["ts"].date())] += 1
    log_days = {d for (_, _, d) in by_day}
    days = sorted(log_days | {d for (_, d) in audit_by_day})
    mismatch, uncovered = [], []
    for d in days:
        for kind in KINDS:
            committed = by_day.get((kind, "committed", d), 0)
            audited = audit_by_day.get((kind, d), 0)
            if d not in log_days and audited:
                uncovered.append({"day": d, "kind": kind, "audited": audited})
            elif committed != audited:
                mismatch.append({"day": d, "kind": kind,
                                 "committed": committed, "audited": audited})
    return {"days": days, "mismatch": mismatch, "uncovered": uncovered,
            "audit_without_request": no_request_face, "unmapped": unmapped,
            "ok": not mismatch and not uncovered and not unmapped}


def fmt_day(d: date) -> str:
    return d.isoformat()
