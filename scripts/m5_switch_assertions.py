#!/usr/bin/env python
"""M5 停机原地升级断言(切片 15;计划「15 · 开发库升级切换」步骤 4)。

验收 20 两腿的机械化(八类资产行数与内容抽样一致、运行与凭据数据为零):

* ``snapshot`` —— 升级前对目标库逐 public 表记录行数 + 内容摘要(列名
  与列型一并入档;json/jsonb 经 ``::jsonb::text`` 规范化后整体哈希;行序
  按行文本排序,与物理行序无关)。演练库在恢复态上执行;真实切换在停机
  备份后的 dev 库上执行。全程只读,零写入。
* ``reconcile-suite-zone`` —— 0067→0068 之间的一次整备步(唯一写入):
  按 0068 自身口径(套件区 = 既有 project_id,否则属主默认私有空间;
  场景区 = 既有 project_id,否则属主默认私有空间)解除将跨区的
  suite_members 成员行,只删成员行、不动套件与场景,审计入账。默认
  dry-run,``--apply`` 才执行。
* ``assert`` —— 升级后逐项比对(内容面 = 逐列摘要,按「快照列 ∩
  升级后列」比对,迁移加列与设计内退役列不影响可比性):
  ① alembic_version = 指定 head;
  ② 清零面行数为零(0071 投递与订阅态、0073 执行及从属行、0075 访问
  令牌 = D14 裁定);③ 资产行数找平 —— 其余表逐一相等,豁免表各按
  其迁移语义专项找平(integration_tasks 按 0071 审计标记 cleared 找平、
  projects 按 0067 每用户默认私有空间找平、suite_members 按整备标记
  detached 找平、audit_logs 只增);④ 内容摘要逐表相等 —— 摘要一律
  按**快照列集**投影重算(升级加列不影响可比性);被迁移改写行内容的
  表按排除单豁免(integration_tasks 行删、notifications 执行引用被
  外键置空、carry 两表由覆盖投影保证可比、清零面、audit_logs);
  列退役仅 0070 设计内的 exec_configs (scope, scope_id);⑤ 升级后
  新增表如实列出。

用法(演练,backend 目录跑 alembic):

    python scripts/m5_switch_assertions.py snapshot \
        --url postgresql://gimbal:gimbal@127.0.0.1:15432/gimbal_m5_rehearsal \
        --out D:/Gimbal/backups/m5-pre.json
    python -m alembic -c alembic.ini upgrade 0067_project_container
    python scripts/m5_switch_assertions.py reconcile-suite-zone \
        --url postgresql://gimbal:gimbal@127.0.0.1:15432/gimbal_m5_rehearsal \
        --apply
    python -m alembic -c alembic.ini upgrade head
    python scripts/m5_switch_assertions.py assert \
        --url postgresql://gimbal:gimbal@127.0.0.1:15432/gimbal_m5_rehearsal \
        --pre D:/Gimbal/backups/m5-pre.json --expect 0076_project_disposal

真实切换同型(--url 指向 dev 库);输出逐项落台账。
"""
from __future__ import annotations

import argparse
import json
import sys

WIPE_ZERO = frozenset({
    # 0073 执行及从属行(CASCADE)+ 0071 投递 + 0075 访问令牌及其 scopes
    "executions", "execution_events", "execution_rows", "execution_steps",
    "execution_snapshots", "execution_event_evidence", "execution_jobs",
    "webhook_deliveries", "access_tokens", "access_token_scopes",
})
# 行数找平豁免:版本行、追加型审计、按审计标记找平的 integration_tasks、
# 0067 补默认私有空间的 projects、整备解除成员行的 suite_members
COUNT_EXEMPT = frozenset({
    "alembic_version", "audit_logs", "integration_tasks",
    "projects", "suite_members",
})
# 摘要豁免:行集合被迁移增删/列值被外键置空的表 —— 行数口径另行断言
DIGEST_EXCLUDE = WIPE_ZERO | COUNT_EXEMPT | frozenset({"notifications"})
# 0070 设计内退役:exec_configs (scope, scope_id) 多态列换显式互斥 FK
EXPECTED_DROPS = {"exec_configs": {"scope", "scope_id"}}
# 0068 归区回填的既有列(迁移本职语义;回填正确性由迁移自身的
# SET NOT NULL 门保障,probe 整备 57 场景/12 套件逐一核实)
REWRITE_EXCLUDE = {"composer_scenarios": {"project_id"},
                   "suites": {"project_id"}}

SEP_FIELD, SEP_ROW = "chr(31)", "chr(30)"
_NUL = "\u2400"  # PG 文本合法的 NULL 哨兵(chr(0) 非法)

# 0074 把 carry 两表 value Text→JSONB(USING CASE NULL→'null'::jsonb
# ELSE to_jsonb(value));快照按迁移同款 CASE 预投影,与升级后 jsonb
# 形态直接可比 —— 摘要零豁免,改写面显式受检
_CARRY_VALUE_COLS = {
    "carry_global_defaults": {"value"},
    "carry_service_bindings": {"value"},
}


def _connect(url: str):
    import psycopg

    conn = psycopg.connect(url, autocommit=True)
    with conn.cursor() as cur:
        cur.execute("SET timezone TO 'UTC'")
        cur.execute("SET DateStyle TO 'ISO, MDY'")
    return conn


def _tables(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
            "ORDER BY 1")
        return [r[0] for r in cur.fetchall()]


def _columns(conn, table: str) -> list[tuple[str, str]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s "
            "ORDER BY ordinal_position", (table,))
        return [(r[0], r[1]) for r in cur.fetchall()]


def _col_expr(table: str, name: str, data_type: str) -> str:
    # 标识符来自 information_schema,在 Python 侧双引号硬化;json/jsonb
    # 统一 ::jsonb::text 规范化。carry 覆盖只对升级前仍是 Text 的列生效
    # (快照侧);升级后已是 jsonb,走统一分支即与迁移产物同形
    col = '"' + name.replace('"', '""') + '"'
    if (name in _CARRY_VALUE_COLS.get(table, ())
            and data_type not in ("json", "jsonb")):
        return (f"coalesce((CASE WHEN {col} IS NULL THEN 'null'::jsonb "
                f"ELSE to_jsonb({col}) END)::text, '{_NUL}')")
    if data_type in ("json", "jsonb"):
        return f"coalesce(({col}::jsonb)::text, '{_NUL}')"
    return f"coalesce({col}::text, '{_NUL}')"


def _digest(conn, table: str, columns: list[tuple[str, str]]) -> str:
    exprs = ", ".join(_col_expr(table, n, t) for n, t in columns)
    sql = (
        "SELECT md5(coalesce(string_agg(t, "
        f"{SEP_ROW} ORDER BY t), '')) FROM (SELECT array_to_string("
        f"ARRAY[{exprs}], {SEP_FIELD}) AS t FROM \"{table}\") s")
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()[0]


def _count(conn, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f'SELECT count(*) FROM "{table}"')
        return cur.fetchone()[0]


def _read_state(conn, with_digest: bool = True) -> dict:
    state: dict = {"tables": {}}
    with conn.cursor() as cur:
        cur.execute("SELECT version_num FROM alembic_version")
        row = cur.fetchone()
        state["revision"] = row[0] if row else None
    for table in _tables(conn):
        cols = _columns(conn, table)
        entry: dict = {"columns": [[n, t] for n, t in cols],
                       "count": _count(conn, table)}
        if with_digest and entry["count"]:
            # 逐列摘要:每列一条 md5(同一行序口径)——断言侧可按
            # 「快照列 ∩ 升级后列」自由投影,迁移加列/设计内退役列
            # 都不影响可比性
            entry["col_digests"] = {
                n: _digest(conn, table, [(n, t)]) for n, t in cols}
        state["tables"][table] = entry
    return state


def cmd_snapshot(args: argparse.Namespace) -> int:
    conn = _connect(args.url)
    try:
        state = _read_state(conn)
    finally:
        conn.close()
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1, sort_keys=True)
    n = len(state["tables"])
    rows = sum(t["count"] for t in state["tables"].values())
    print(f"[snapshot] {n} tables / {rows} rows / "
          f"revision={state['revision']} -> {args.out}")
    return 0


def _split_clear_marker(conn) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT detail->>'clearedSubscriptions' FROM audit_logs "
            "WHERE action = 'integration.split_clear' "
            "ORDER BY created_at DESC LIMIT 1")
        row = cur.fetchone()
    if not row or row[0] is None:
        return None
    return int(row[0])


def _zone_reconcile_marker(conn) -> int | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT detail->>'detached' FROM audit_logs "
            "WHERE action = 'upc_m5_zone_reconcile' "
            "ORDER BY created_at DESC LIMIT 1")
        row = cur.fetchone()
    if not row or row[0] is None:
        return None
    return int(row[0])


def _default_space_count(conn) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM projects "
            "WHERE kind = 'private' AND is_default")
        return cur.fetchone()[0]


_ZoneCTE = """
    WITH dsp AS (
         SELECT p.owner_id AS uid, p.id AS pid FROM projects p
          WHERE p.kind = 'private' AND p.is_default),
    scen AS (
         SELECT cs.scenario_id,
                coalesce(cs.project_id, dsp.pid) AS pid
           FROM composer_scenarios cs
           JOIN users u ON u.id = cs.owner_id
      LEFT JOIN dsp ON dsp.uid = u.id),
    zone AS (
         SELECT s.id AS sid, coalesce(s.project_id, dsp.pid) AS pid
           FROM suites s
      LEFT JOIN dsp ON dsp.uid = s.owner_id)
"""


def cmd_reconcile(args: argparse.Namespace) -> int:
    """0067→0068 之间的整备步:解除将跨区的 suite_members。

    只删成员行,不删套件与场景;零明文,审计入账(与 0071 的
    integration.split_clear 标记同型)。区判定 = 0068 自身口径:既有
    project_id 优先,否则属主默认私有空间。前置核验(孤儿场景/无法
    归位套件 = 0)不过即中止,不做任何写入;默认 dry-run,--apply 才删。
    """
    conn = _connect(args.url)
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT count(*) FROM composer_scenarios cs
                 WHERE cs.project_id IS NULL
                   AND NOT EXISTS (
                        SELECT 1 FROM projects p
                         WHERE p.kind = 'private' AND p.is_default
                           AND p.owner_id = cs.owner_id)""")
            orphans = cur.fetchone()[0]
            cur.execute("""
                SELECT count(*) FROM suites s
                 WHERE s.project_id IS NULL
                   AND NOT EXISTS (
                        SELECT 1 FROM projects p
                         WHERE p.kind = 'private' AND p.is_default
                           AND p.owner_id = s.owner_id)""")
            unplaced = cur.fetchone()[0]
        if orphans or unplaced:
            print(f"[reconcile] ABORT: 孤儿场景={orphans} "
                  f"无法归位套件={unplaced}(先显式处置再升级)")
            return 1
        cur = conn.cursor()
        cur.execute(_ZoneCTE + """
            SELECT sm.suite_id, sm.scenario_id
              FROM suite_members sm
              JOIN zone ON zone.sid = sm.suite_id
              JOIN scen ON scen.scenario_id = sm.scenario_id
             WHERE zone.pid <> scen.pid
            """)
        bad = cur.fetchall()
        print(f"[reconcile] 跨区成员行 {len(bad)} 行:"
              + "; ".join(f"(suite {s}, {c})" for s, c in bad[:12]))
        if not args.apply:
            print("[reconcile] dry-run(加 --apply 执行;前置核验已过)")
            return 0
        with conn.transaction():
            cur.execute(_ZoneCTE + """
                DELETE FROM suite_members
                 WHERE (suite_id, scenario_id) IN (
                    SELECT sm.suite_id, sm.scenario_id
                      FROM suite_members sm
                      JOIN zone ON zone.sid = sm.suite_id
                      JOIN scen ON scen.scenario_id = sm.scenario_id
                     WHERE zone.pid <> scen.pid)
                """)
            detached = cur.rowcount
            cur.execute("""
                INSERT INTO audit_logs
                    (actor_id, actor_name, action, resource_type,
                     resource_id, detail, created_at)
                VALUES (NULL, 'migration', 'upc_m5_zone_reconcile',
                        'suite', 'm5_switch', %s::jsonb, now())
                """, (json.dumps(
                    {"detached": detached,
                     "policy": "私有套件引用公共/他区原件的存量成员行解除"
                               "(§20.6 同区不变量;公共原件按 1C fork 后"
                               "引用)"},
                    ensure_ascii=False),))
        print(f"[reconcile] 已解除 {detached} 行,审计标记入账")
        return 0
    finally:
        conn.close()


def cmd_assert(args: argparse.Namespace) -> int:
    with open(args.pre, encoding="utf-8") as fh:
        pre = json.load(fh)
    conn = _connect(args.url)
    post = _read_state(conn, with_digest=False)
    marker = _split_clear_marker(conn)
    zone = _zone_reconcile_marker(conn)
    spaces = _default_space_count(conn)
    pre_t, post_t = pre["tables"], post["tables"]
    checks: list[tuple[str, bool, str]] = []

    checks.append(("revision=head", post["revision"] == args.expect,
                   f"post={post['revision']} expect={args.expect}"))

    missing = sorted(set(pre_t) - set(post_t))
    checks.append(("无表消失", not missing, f"消失={missing}"))

    still = sorted(t for t in WIPE_ZERO if post_t.get(t, {}).get("count"))
    checks.append(("清零面为零(D14:0071 投递订阅态/0073 执行族/0075 令牌)",
                   not still, f"非零={still}"))

    common = set(pre_t) & set(post_t)
    diffs = [f"{t}:{pre_t[t]['count']}!={post_t[t]['count']}"
             for t in sorted(common - COUNT_EXEMPT - WIPE_ZERO)
             if pre_t[t]["count"] != post_t[t]["count"]]
    n_cmp = len(common - COUNT_EXEMPT - WIPE_ZERO)
    checks.append((f"行数逐一相等(共 {n_cmp} 表)", not diffs,
                   ";".join(diffs) or "全部一致"))

    if "integration_tasks" in common:
        if marker is None:
            checks.append(("integration_tasks 找平", False,
                           "audit 无 integration.split_clear 标记"))
        else:
            want = pre_t["integration_tasks"]["count"] - marker
            got = post_t["integration_tasks"]["count"]
            checks.append((
                "integration_tasks 找平(存量订阅态不迁移,D14)",
                want == got,
                (f"pre={pre_t['integration_tasks']['count']} "
                 f"cleared={marker} post={got}")))

    if "audit_logs" in common:
        a, b = pre_t["audit_logs"]["count"], post_t["audit_logs"]["count"]
        checks.append(("audit_logs 只增(迁移标记入账)", b >= a,
                       f"pre={a} post={b}"))

    if "projects" in common:
        want = pre_t["projects"]["count"] + spaces
        got = post_t["projects"]["count"]
        checks.append(("projects 找平(0067 每用户默认私有空间)",
                       want == got,
                       (f"pre={pre_t['projects']['count']} "
                        f"+defaultSpaces={spaces} post={got}")))

    if "suite_members" in common:
        if zone is None:
            checks.append(("suite_members 找平", False,
                           "audit 无 upc_m5_zone_reconcile 标记"))
        else:
            want = pre_t["suite_members"]["count"] - zone
            got = post_t["suite_members"]["count"]
            checks.append(("suite_members 找平(§20.6 跨区成员行解除)",
                           want == got,
                           (f"pre={pre_t['suite_members']['count']} "
                            f"detached={zone} post={got}")))

    gone_cols: dict[str, list[str]] = {}
    digest_bad: list[str] = []
    digest_n = 0
    for t in sorted(common):
        if t in DIGEST_EXCLUDE:
            continue
        pre_names = [c[0] for c in pre_t[t]["columns"]]
        post_types = {c[0]: c[1] for c in post_t[t]["columns"]}
        for n in pre_names:
            if n not in post_types and n not in EXPECTED_DROPS.get(t, set()):
                gone_cols.setdefault(t, []).append(n)
        pre_cd = pre_t[t].get("col_digests", {})
        for n in pre_names:
            if (n in post_types and n in pre_cd
                    and n not in gone_cols.get(t, ())
                    and n not in REWRITE_EXCLUDE.get(t, ())):
                digest_n += 1
                got = _digest(conn, t, [(n, post_types[n])])
                if got != pre_cd[n]:
                    digest_bad.append(
                        f"{t}.{n}:{pre_cd[n][:8]}!{got[:8]}")
    checks.append(("升级前列位全部保持(存量表;仅 0070 退役多态列)",
                   not gone_cols,
                   ";".join(f"{t}:{v}" for t, v in gone_cols.items())))
    checks.append((f"内容摘要逐列相等(共 {digest_n} 列)",
                   not digest_bad, ";".join(digest_bad) or "全部一致"))

    fresh = sorted(set(post_t) - set(pre_t))
    fresh_bad = [t for t in fresh if t in WIPE_ZERO
                 and post_t[t]["count"] > 0]
    checks.append(("新增表如实列出(清零面不得非零)", not fresh_bad,
                   f"新增={fresh} 异常={fresh_bad}"))

    failed = [c for c in checks if not c[1]]
    for name, _ok, detail in failed:
        print(f"  FAIL {name}\n       {detail}")
    print(f"[assert] {'PASS' if not failed else 'FAIL'} "
          f"({len(checks) - len(failed)}/{len(checks)} 项过;"
          f"表 {len(pre_t)}->{len(post_t)},新增 {len(fresh)},"
          f"审计找平 integration_tasks cleared={marker},"
          f"zone整备 detached={zone},默认空间 +{spaces})")
    conn.close()
    return 1 if failed else 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(
        description="M5 停机原地升级断言(验收 20 两腿机械化)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("snapshot", help="升级前逐表行数+摘要(只读)")
    p1.add_argument("--url", required=True)
    p1.add_argument("--out", required=True)
    p2 = sub.add_parser("assert", help="升级后逐项比对")
    p2.add_argument("--url", required=True)
    p2.add_argument("--pre", required=True)
    p2.add_argument("--expect", default="0077_m5_shape_converge")
    p3 = sub.add_parser(
        "reconcile-suite-zone",
        help="0067→0068 整备:解除跨区 suite_members(默认 dry-run)")
    p3.add_argument("--url", required=True)
    p3.add_argument("--apply", action="store_true",
                    help="实际执行删除并写审计标记(缺省只报告)")
    args = ap.parse_args()
    if args.cmd == "snapshot":
        return cmd_snapshot(args)
    if args.cmd == "reconcile-suite-zone":
        return cmd_reconcile(args)
    return cmd_assert(args)


if __name__ == "__main__":
    raise SystemExit(main())
