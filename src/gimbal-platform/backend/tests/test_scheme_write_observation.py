"""方案写调用的访问日志计数与对账(改造计划 S00「旧写入观测」;台账 §3.193)。

纯函数,不碰库:uvicorn 访问日志行的解析(几种时间戳写法)、按接口归类、
结果三分、按日计数、覆盖窗口、旧接口占比、与审计行按日对账的三张清单;
外加对账脚本的读日志与报告组装(``read_records`` / ``build_report`` /
``print_report``,不连库)。日志里只取方法 / 路径 / 状态码,没有请求体。
审计行怎么发射见 ``test_scheme_write_audit.py``。
"""
from __future__ import annotations

import importlib.util
import sys
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from app.services import scheme_write_observation as obs
from app.services.audit import AUDIT_ACTIONS

_REPO = Path(__file__).resolve().parents[4]
_SCRIPT = _REPO / "scripts" / "audit_scheme_writes.py"
_BASE = "/api/scenarios/sc-1/run-schemes"
D1, D2, D3 = date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)


def _line(method: str, path: str, status: int, ts: str | None = None) -> str:
    head = f"{ts} host uvicorn[1]: " if ts else ""
    return (f'{head}INFO:     127.0.0.1:13205 - "{method} {path} HTTP/1.1" '
            f"{status} OK")


def _rec(kind: str, status: int, ts: datetime | None) -> dict:
    return {"method": "POST", "path": "/x", "status": status,
            "kind": kind, "ts": ts}


def _dt(d: date, hour: int = 10) -> datetime:
    return datetime(d.year, d.month, d.day, hour)


def _local(utc: datetime) -> datetime:
    return utc.astimezone().replace(tzinfo=None)


@pytest.fixture(scope="module")
def script():
    path = list(sys.path)
    spec = importlib.util.spec_from_file_location("audit_scheme_writes", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path          # 脚本会把 backend 目录插到 sys.path,撤掉
        sys.modules.pop(spec.name, None)
    return module


# ── 解析 ────────────────────────────────────────────────────────


def test_access_lines_are_classified_by_method_and_subpath():
    r = obs.parse_access_line(_line("PUT", f"{_BASE}/rs-1", 200))
    assert r == {"method": "PUT", "path": f"{_BASE}/rs-1", "status": 200,
                 "kind": "legacy_put", "ts": None}
    assert obs.parse_access_line(_line("POST", _BASE, 201))["kind"] == "create"
    assert obs.parse_access_line(
        _line("DELETE", f"{_BASE}/rs-1", 204))["kind"] == "delete"
    for sub in ("rebind-combo", "confirm-no-combo"):
        assert obs.parse_access_line(
            _line("POST", f"{_BASE}/rs-1/{sub}", 200))["kind"] == "repair"
    # S10 的新编辑命令 = PATCH 方案本身;别子路径的 PATCH 没见过 → 单列不猜
    assert obs.parse_access_line(
        _line("PATCH", f"{_BASE}/rs-1", 200))["kind"] == "edit"
    assert obs.parse_access_line(
        _line("PATCH", f"{_BASE}/rs-1/pin", 200))["kind"] == "other_write"
    assert obs.parse_access_line(
        _line("POST", f"{_BASE}/rs-1/edit", 200))["kind"] == "other_write"
    # 读面与别的面不算
    assert obs.parse_access_line(_line("GET", _BASE, 200)) is None
    assert obs.parse_access_line(_line("GET", f"{_BASE}/rs-1", 200)) is None
    assert obs.parse_access_line(_line("POST", "/api/runs", 201)) is None
    assert obs.parse_access_line(_line("PUT", "/api/scenarios/sc-1", 200)) is None
    assert obs.parse_access_line("garbage") is None
    # 查询串剥掉;状态码原样
    q = obs.parse_access_line(_line("PUT", f"{_BASE}/rs-1?x=1", 409))
    assert q["status"] == 409 and q["path"] == f"{_BASE}/rs-1"


def test_timestamps_become_local_wall_clock_or_none():
    p = f"{_BASE}/rs-1"
    naive = obs.parse_access_line(
        _line("PUT", p, 200, "2026-12-29 20:03:49,123"))["ts"]
    assert naive == datetime(2026, 12, 29, 20, 3, 49, 123000)
    # 带时区的换到本机:UTC 16:03 在本机是几点由机器时区决定
    for text in ("2026-12-29T16:03:49Z", "2026-12-29T16:03:49+00:00",
                 "2026-12-29T16:03:49+0000"):
        got = obs.parse_access_line(_line("PUT", p, 200, text))["ts"]
        assert got == _local(datetime(2026, 12, 29, 16, 3, 49,
                                      tzinfo=UTC)), text
    # syslog 不带年份:按调用方给的年补
    line = _line("DELETE", p, 204, "Dec 29 20:03:49")
    assert obs.parse_access_line(line, 2026)["ts"] == datetime(2026, 12, 29, 20, 3, 49)
    assert obs.parse_access_line(line)["ts"].year == 1900
    assert obs.parse_timestamp("nothing here") is None
    assert obs.parse_timestamp("2026-13-45T99:99:99 host") is None   # 形状对值非法
    # 审计行的 UTC 裸值 / 带值 → 本机;日志的裸值(本机时间)原样
    utc = datetime(2026, 12, 29, 16, 3, 49)
    assert obs.utc_to_local(utc) == _local(utc.replace(tzinfo=UTC))
    assert obs.utc_to_local(utc.replace(tzinfo=UTC)) == obs.utc_to_local(utc)
    assert obs.local_to_utc(obs.utc_to_local(utc)) == utc
    assert obs.to_local_naive(utc) == utc


# ── 计数与对账 ──────────────────────────────────────────────────


def test_outcome_counts_and_coverage():
    recs = [
        _rec("create", 201, _dt(D1, 9)), _rec("create", 409, _dt(D1, 10)),
        _rec("legacy_put", 200, _dt(D1, 11)), _rec("legacy_put", 200, _dt(D2, 9)),
        _rec("delete", 204, _dt(D2, 10)), _rec("repair", 500, _dt(D2, 11)),
        _rec("create", 422, None),                       # 没时间的行单列
    ]
    assert [obs.outcome(s) for s in (200, 201, 204)] == ["committed"] * 3
    assert [obs.outcome(s) for s in (403, 404, 409, 422)] == ["rejected"] * 4
    assert obs.outcome(500) == "error" and obs.outcome(304) == "other"
    c = obs.count_requests(recs)
    assert c["undated"] == 1
    assert c["by_kind"] == Counter({
        ("create", "committed"): 1, ("create", "rejected"): 2,
        ("legacy_put", "committed"): 2, ("delete", "committed"): 1,
        ("repair", "error"): 1})
    assert c["by_day"] == Counter({
        ("create", "committed", D1): 1, ("create", "rejected", D1): 1,
        ("legacy_put", "committed", D1): 1, ("legacy_put", "committed", D2): 1,
        ("delete", "committed", D2): 1, ("repair", "error", D2): 1})
    assert obs.coverage(recs) == (_dt(D1, 9), _dt(D2, 11))
    assert obs.coverage([_rec("create", 201, None)]) == (None, None)
    assert obs.coverage([]) == (None, None)


def test_legacy_share_is_over_committed_writes_only():
    by_kind = Counter({("create", "committed"): 1, ("legacy_put", "committed"): 2,
                       ("delete", "committed"): 1, ("other_write", "committed"): 1,
                       ("legacy_put", "rejected"): 7, ("repair", "error"): 1})
    assert obs.legacy_share(by_kind) == pytest.approx(0.6)
    assert obs.legacy_share(Counter({("legacy_put", "rejected"): 7})) is None
    assert obs.legacy_share(Counter()) is None


def test_reconcile_lists_mismatch_uncovered_no_face_and_unmapped():
    by_day = Counter({("legacy_put", "committed", D1): 2,
                      ("create", "committed", D1): 1,
                      ("delete", "committed", D2): 1})
    audit = [
        {"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 10)},
        {"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 11)},
        {"action": "scheme.create", "source": "create", "ts": _dt(D1, 9)},
        {"action": "scheme.delete", "source": "delete", "ts": _dt(D2, 10)},
        # 这天日志里有别的写调用、却没有修复请求 → 两边都有、数不等
        {"action": "scheme.update", "source": "repair", "ts": _dt(D2, 11)},
        {"action": "scheme.create", "source": "import_copy", "ts": _dt(D3, 9)},
        {"action": "scheme.delete", "source": "delete", "ts": _dt(D3, 10)},
        {"action": "scheme.update", "source": "legacy", "ts": _dt(D3, 11)},
    ]
    rec = obs.reconcile(by_day, audit)
    assert rec["days"] == [D1, D2, D3]
    assert rec["mismatch"] == [{"day": D2, "kind": "repair",
                                "committed": 0, "audited": 1}]
    assert rec["uncovered"] == [{"day": D3, "kind": "delete", "audited": 1}]
    assert rec["audit_without_request"] == Counter(
        {("scheme.create", "import_copy", D3): 1})
    assert rec["unmapped"] == Counter({("scheme.update", "legacy"): 1})
    assert rec["ok"] is False


def test_reconcile_is_ok_when_committed_requests_match_rows():
    # 被拒的请求没有写入、不该有审计行:不计不符;新编辑命令(PATCH)与整稿
    # PUT 各算各的
    good = obs.reconcile(
        Counter({("legacy_put", "committed", D1): 1,
                 ("create", "rejected", D1): 3,
                 ("edit", "committed", D1): 2}),
        [{"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1)},
         {"action": "scheme.update", "source": "edit", "ts": _dt(D1, 1)},
         {"action": "scheme.update", "source": "edit", "ts": _dt(D1, 2)}])
    assert good["ok"] and good["days"] == [D1]
    assert good["mismatch"] == good["uncovered"] == []
    assert obs.reconcile(Counter(), [])["ok"]
    # 审计多一行 → 不符
    bad = obs.reconcile(
        Counter({("legacy_put", "committed", D1): 1}),
        [{"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 1)},
         {"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 2)}])
    assert bad["mismatch"] == [{"day": D1, "kind": "legacy_put",
                                "committed": 1, "audited": 2}]
    # 新编辑命令的 PATCH 请求数对的是来源 edit 的行,不与整稿 PUT 混数
    mixed = obs.reconcile(
        Counter({("legacy_put", "committed", D1): 1, ("edit", "committed", D1): 1}),
        [{"action": "scheme.update", "source": "edit", "ts": _dt(D1)}])
    assert mixed["mismatch"] == [{"day": D1, "kind": "legacy_put",
                                  "committed": 1, "audited": 0}]


def test_kind_mapping_stays_inside_the_audit_vocabulary():
    assert obs.AUDIT_ACTIONS == ("scheme.create", "scheme.delete", "scheme.update")
    assert set(obs.AUDIT_ACTIONS) <= set(AUDIT_ACTIONS)
    assert {k for k in obs.AUDIT_TO_KIND.values() if k is not None} <= set(obs.KINDS)
    assert set(obs.LEGACY_KINDS) <= set(obs.KINDS)
    assert obs.fmt_day(D1) == "2026-12-29"


# ── 脚本 ────────────────────────────────────────────────────────


def test_script_reads_logs_and_builds_a_report(script, tmp_path, capsys):
    log = tmp_path / "access.log"
    log.write_text("\n".join([
        _line("POST", _BASE, 201, "2026-12-29T09:00:00"),
        _line("PUT", f"{_BASE}/rs-1", 200, "2026-12-29T10:00:00"),
        _line("PUT", f"{_BASE}/rs-1", 409, "2026-12-29T10:00:01"),
        _line("PUT", f"{_BASE}/rs-1", 200, "2026-12-30T10:00:00"),     # 区间外
        _line("GET", _BASE, 200, "2026-12-29T11:00:00"),
        _line("DELETE", f"{_BASE}/rs-1", 204, "Dec 29 12:00:00"),
        "noise",
    ]) + "\n", encoding="utf-8")
    since, until = datetime(2026, 12, 29), datetime(2026, 12, 30)
    recs = script.read_records([str(log)], 2026, since, until)
    assert [r["kind"] for r in recs] == ["create", "legacy_put", "legacy_put",
                                         "delete"]
    assert recs[3]["ts"] == datetime(2026, 12, 29, 12, 0, 0)
    rep = script.build_report(recs, [
        {"action": "scheme.create", "source": "create", "ts": _dt(D1, 9)},
        {"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 10)},
        {"action": "scheme.delete", "source": "delete", "ts": _dt(D1, 12)},
    ])
    assert rep["coverage"] == {"start": "2026-12-29T09:00:00",
                               "end": "2026-12-29T12:00:00",
                               "requests": 4, "undated": 0}
    assert rep["requests"]["legacy_put"] == {"committed": 1, "rejected": 1,
                                             "error": 0, "other": 0}
    assert rep["requests"]["delete"] == {"committed": 1, "rejected": 0,
                                         "error": 0, "other": 0}
    assert rep["legacy_share"] == pytest.approx(2 / 3)      # 建与 PUT 是旧接口,删除不是
    assert rep["audit"]["by_source"] == {"create": 1, "legacy_put": 1, "delete": 1}
    assert rep["audit"]["by_source_day"] == {
        "2026-12-29 create": 1, "2026-12-29 delete": 1, "2026-12-29 legacy_put": 1}
    assert rep["reconcile"]["ok"] is True
    assert rep["reconcile"]["days"] == ["2026-12-29"]
    script.print_report(rep)
    out = capsys.readouterr().out
    assert "覆盖窗口: 2026-12-29T09:00:00 ~ 2026-12-29T12:00:00" in out
    assert "结论: 对平" in out


def test_script_report_names_every_discrepancy(script, capsys):
    rep = script.build_report(
        [_rec("legacy_put", 200, _dt(D1, 10)), _rec("repair", 200, _dt(D1, 11))],
        [{"action": "scheme.update", "source": "legacy_put", "ts": _dt(D1, 10)},
         {"action": "scheme.update", "source": "legacy_put", "ts": _dt(D2, 10)},
         {"action": "scheme.create", "source": "import_copy", "ts": _dt(D2, 11)},
         {"action": "scheme.update", "source": "guess", "ts": _dt(D2, 12)}])
    r = rep["reconcile"]
    assert r["ok"] is False
    assert r["mismatch"] == [{"day": "2026-12-29", "kind": "repair",
                              "committed": 1, "audited": 0}]
    assert r["uncovered"] == [{"day": "2026-12-30", "kind": "legacy_put",
                               "audited": 1}]
    assert r["audit_without_request"] == [
        {"action": "scheme.create", "source": "import_copy",
         "day": "2026-12-30", "audited": 1}]
    assert r["unmapped"] == [{"action": "scheme.update", "source": "guess",
                              "rows": 1}]
    assert rep["legacy_share"] == pytest.approx(1.0)      # 修复也算旧接口
    script.print_report(rep)
    out = capsys.readouterr().out
    for text in ("不符   2026-12-29 repair: 已提交请求 1 / 审计行 0",
                 "未覆盖 2026-12-30 legacy_put: 审计行 1",
                 "无请求面 2026-12-30 scheme.create/import_copy: 1",
                 "未映射 scheme.update/guess: 1",
                 "结论: 有不符 / 未覆盖,见上"):
        assert text in out, text


def test_script_says_unknown_when_nothing_is_dated(script, capsys):
    empty = script.build_report([], [{"action": "scheme.create", "source": "create",
                                      "ts": _dt(D1)}])
    assert empty["coverage"]["requests"] == 0
    assert empty["coverage"]["start"] is None
    script.print_report(empty)
    out = capsys.readouterr().out
    assert "日志里没有方案写调用:无法建立覆盖窗口" in out
    assert "结论: 未知" in out
    undated = script.build_report([_rec("create", 201, None)], [])
    assert undated["legacy_share"] == pytest.approx(1.0)
    assert undated["coverage"]["start"] is None
    script.print_report(undated)
    assert "全都没时间" in capsys.readouterr().out
    clean = script.build_report([], [])
    script.print_report(clean)
    assert "结论: 未知" in capsys.readouterr().out


def test_window_conversion_round_trips():
    since = datetime(2026, 12, 29)
    assert obs.utc_to_local(obs.local_to_utc(since)) == since
    assert obs.local_to_utc(since) == since.astimezone(UTC).replace(tzinfo=None)
    assert (obs.local_to_utc(datetime(2026, 12, 30)) - obs.local_to_utc(since)
            == timedelta(days=1))
