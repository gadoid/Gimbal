#!/usr/bin/env python
"""增量升级门:上一交付点 schema → head → 模型比对。

初版教训(2026-10-15 用户实测推翻):「干净库跑完整迁移链」测不到增量
路径 —— 0001 baseline 在空库上执行的就是**当前模型**的 create_all,
后续所有迁移的 _has_table/_has_column 守卫全部跳过,与空库门同路径;
把 0024 改回 sa.DateTime() 门照样绿。初版的「负向验证」(链跑完后手工
ALTER 列)只证明了比对器看得见漂移,没证明缺陷迁移真的会执行。

本版:库从**上一交付点的 schema 快照**建起,再用当前检出的迁移链
upgrade 到 head,最后与当前模型比对。快照两种来源:

* 默认:入库的 schema-only 转储 ``scripts/fixtures/schema-snapshot-*.sql``
  (psql 恢复;不执行任何历史代码 —— 2026-10-15 依赖治理下架 passlib/
  python-jose 后,worktree 复跑历史迁移会 ImportError);可直接换成
  生产/dev 库的真实转储,保真度最高;
* ``--from-ref``:git worktree 检出交付点,用其自身代码建库(要求当前
  环境装得起该提交的依赖;排障用)。

两者都免疫「当前模型 create_all」同义反复。**窗口 =
SNAPSHOT_REF 之后的全部迁移,包括对它们的任何返工**。注意合同的口径
是「最终 schema 必须与模型一致」:若后续迁移能把某列治愈到正确形态
(如 0027 之于被改坏的 0024),门绿是**正确**结论(链收敛 = 无漂移);
门要拦的是「窗口内迁移在真实存量库上执行后仍留下与模型不同的形态」。

快照随发版推进(交付后重新转储替换 fixture);长期方案 = 迁移链压平为
冻结静态 DDL baseline(此时本门退化为快照直接比对)。

另:执行面序列类型单列断言(compare_metadata 不比对序列;0028);
服务端默认值自 0080 起纳入比对(``compare_server_default``,Alembic 默认
不比 —— 存量库与模型 54 处默认值漂移此前在门前不可见,见台账 §3.58)。

用法(CI,postgres 容器内 gimbal 是超级用户):
  python scripts/check_migration_drift.py \
      --url postgresql://gimbal:gimbal@localhost:5432/gimbal

本地受限环境(gimbal 无建库权限的 dev PG)加 --schema 走独立 schema +
search_path(仅 --from-ref 模式);--keep 保留临时对象排障。Windows 无
psql 时可放一个 psql 垫片进 PATH(把 -f 文件经 stdin 喂给容器内 psql)。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 执行面序列(0028;与 backend/tests/test_empty_db_bootstrap 同表)
EXEC_FACE_SEQUENCES = {
    "executions_id_seq", "execution_events_id_seq", "execution_rows_id_seq",
    "execution_jobs_id_seq", "adaptation_ops_id_seq",
    "adaptation_snapshots_id_seq",
}
BACKEND = ROOT / "src" / "gimbal-platform" / "backend"

# 交付点快照(M7 清理 2026-12-03:交付点 98b57215 = alembic
# 0079_project_bindings,取自 dev 库真实存量路径终态;0080+ 全部在窗口内
# —— 0024..0079 已随发版收进快照,原 0023 快照退役)。发版时推进到此交付提交。
SNAPSHOT_REF = "98b57215"
# 默认快照源 = 入库的 schema-only 转储(整体评审 2026-10-15):worktree 复跑
# 历史代码会被已下架的历史依赖卡住(passlib/python-jose,ImportError),
# 转储恢复不执行任何历史代码,且可直接换成生产/dev 库的真实转储(更保真)。
SNAPSHOT_SQL = ROOT / "scripts" / "fixtures" / "schema-snapshot-0079.sql"


def _fail(msg: str) -> None:
    print(f"[chain-gate] FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def _to_asyncpg(sync_url: str) -> str:
    return sync_url.replace("postgresql://", "postgresql+asyncpg://", 1)


def _alembic(cwd: Path, target_async_url: str, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": target_async_url}
    r = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
        cwd=cwd, env=env)
    if r.returncode != 0:
        _fail(f"alembic {' '.join(args)} 失败 @ {cwd}(见上方输出)")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="增量升级门(快照交付点 → head → 模型比对)")
    ap.add_argument("--url", required=True,
                    help="管理连接(psycopg 形式;建库模式须有权建库)")
    ap.add_argument("--scratch", default="gimbal_chain",
                    help="临时库名(默认)或临时 schema 名(--schema)")
    ap.add_argument("--schema", action="store_true",
                    help="schema 模式:无建库权限环境用独立 schema + search_path")
    ap.add_argument("--snapshot-sql", default=str(SNAPSHOT_SQL),
                    help="快照 schema 转储(默认入库 fixture;psql 恢复)")
    ap.add_argument("--from-ref", default=None,
                    help=("改用 worktree 模式:检出该交付点并用其自身代码建库"
                          "(要求当前环境装得起该提交的依赖;排障用)"))
    ap.add_argument("--keep", action="store_true",
                    help="保留临时对象(排障)")
    args = ap.parse_args()

    import psycopg

    # 目标库防护(2027-01-01 事故教训:自写 psql 垫片忽略连接串,把 0079
    # 快照恢复进了业务库 gimbal,覆掉 0086 终态):恢复步写入的库**只允许
    # 是本脚本自己建的临时对象** —— 名字必须匹配 scratch 且不是管理连接
    # 指向的库。垫片/连接串配错在这一步直接红,不进 psql。
    base = args.url.split("?")[0]
    tgt_db = None
    if args.schema:
        create_sql = f'CREATE SCHEMA "{args.scratch}"'
        drop_sql = f'DROP SCHEMA IF EXISTS "{args.scratch}" CASCADE'
        target_sync = f"{base}?options=-csearch_path%3D{args.scratch}"
    else:
        admin_head = base.rsplit("/", 1)[0]
        create_sql = f'CREATE DATABASE "{args.scratch}"'
        drop_sql = f'DROP DATABASE IF EXISTS "{args.scratch}" WITH (FORCE)'
        target_sync = f"{admin_head}/{args.scratch}"
        tgt_db = target_sync.rsplit("/", 1)[1]
        admin_db = args.url.rsplit("/", 1)[1]
        if tgt_db != args.scratch:
            _fail(f"恢复目标 {tgt_db!r} 不是临时库名 {args.scratch!r} —— "
                  "连接串/垫片配错,拒绝恢复")
        if tgt_db == admin_db:
            _fail(f"恢复目标 {tgt_db!r} 与管理连接是同一个库 —— "
                  "快照恢复不得指向管理/业务库")

        # DROP 前归属确认(第七轮 P1-02):已存在同名库时,先确认它是残留的
        # 临时库(无业务表)才删 —— 同名业务库被一把 DROP 掉同样是事故。
        # 判据:public 里除 alembic_version 外没有任何表;库不存在 = 正常
        # 首跑,直接过。
        try:
            _probe = psycopg.connect(target_sync, autocommit=True)
        except psycopg.OperationalError:
            _probe = None
        if _probe is not None:
            try:
                with _probe.cursor() as cur:
                    cur.execute(
                        "select count(*) from information_schema.tables "
                        "where table_schema='public' "
                        "and table_type='BASE TABLE' "
                        "and table_name <> 'alembic_version'")
                    n_biz = cur.fetchone()[0]
            finally:
                _probe.close()
            if n_biz:
                _fail(f"临时库 {args.scratch!r} 已存在且含 {n_biz} 张非版本表"
                      " —— 名字撞上业务库,拒绝 DROP;换 --scratch 名或"
                      "先人工核查")
    target_async = _to_asyncpg(target_sync)

    conn = psycopg.connect(args.url, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(drop_sql)
            cur.execute(create_sql)
    except Exception as e:  # noqa: BLE001 — 建不出来 = 环境问题,报因退出
        _fail(f"临时对象建不出来({'schema' if args.schema else 'database'} "
              f"{args.scratch!r}): {e}")
    finally:
        conn.close()

    workdir = Path(tempfile.mkdtemp(prefix="chain-snap-"))
    prev = workdir / "prev"
    try:
        if args.from_ref:
            # ① 快照(worktree 模式):检出交付点,cwd 优先让 `import app`
            #    解析到交付点自己的模型(baseline create_all 用旧模型)
            r = subprocess.run(
                ["git", "worktree", "add", "--detach", str(prev),
                 args.from_ref], cwd=ROOT)
            if r.returncode != 0:
                _fail(f"git worktree add {args.from_ref} 失败(提交在本地吗?)")
            _alembic(prev / "src" / "gimbal-platform" / "backend",
                     target_async, "upgrade", "head")
            label = args.from_ref
        else:
            # ① 快照(默认):psql 恢复 schema-only 转储(含 alembic_version)
            if args.schema:
                _fail("--schema 模式不支持转储恢复(转储按 public 限定);"
                      "受限环境请用 --from-ref 或有建库权限的连接")
            psql = shutil.which("psql")
            if not psql:
                _fail("需要 psql 恢复快照转储(apt install postgresql-client)")
            # 管理库指纹(2027-01-01 事故教训):psql 垫片可能忽略连接串、
            # 把恢复写进管理库(= 业务库)。恢复前取管理库的版本+public 表数,
            # 恢复后复核 —— 被覆写必现「版本=快照版、表数=快照表数」。
            # 空管理库合法(第七轮 P1-01:CI 用独立空 PG 服务,alembic_version
            # 不存在 = 空指纹 (None, 0),不算错 —— 指纹只用来比对「变了没」)。
            def _admin_fingerprint() -> tuple[str | None, int]:
                ac = psycopg.connect(args.url.split("?")[0], autocommit=True)
                try:
                    with ac.cursor() as cur:
                        cur.execute(
                            "select exists (select 1 from information_schema"
                            ".tables where table_schema='public' "
                            "and table_name='alembic_version')")
                        has_rev = cur.fetchone()[0]
                        if has_rev:
                            cur.execute("select version_num from alembic_version")
                            row = cur.fetchone()
                            rev = row[0] if row else None
                        else:
                            rev = None
                        cur.execute(
                            "select count(*) from information_schema.tables "
                            "where table_schema='public' "
                            "and table_type='BASE TABLE'")
                        n = int(cur.fetchone()[0])
                    return (rev, n)
                finally:
                    ac.close()

            pre_fp = _admin_fingerprint()

            # 管理库指纹守卫必须在**一切早退路径**上执行(第七轮 P1-02:修前
            # psql 失败/快照未落库直接 _fail,指纹比对被跳过 —— 恢复已经把
            # 管理库写坏了,脚本却带着「恢复失败」的假因退出)。
            def _fail_with_fp_check(msg: str) -> None:
                post_fp = _admin_fingerprint()
                if post_fp != pre_fp:
                    _fail(f"管理库指纹在恢复步发生变化({pre_fp} → {post_fp})"
                          " —— psql/垫片把快照写进了管理库(业务库);"
                          "立即停手,按 runbook 从备份恢复"
                          f"(原始错误:{msg})")
                _fail(msg)

            # 选项必须排在连接串**之前**:GNU getopt 会把选项重排到位置参数前,
            # 不重排的 psql 构建(Windows)则把其后的 -v/-f 当多余位置参数忽略且
            # 退 0 —— 空库继续跑链,报出与真因无关的迁移错误(下方守卫兜底)。
            r = subprocess.run(
                [psql, "-q", "-v", "ON_ERROR_STOP=1",
                 "-f", args.snapshot_sql, target_sync],
                stdout=subprocess.DEVNULL)
            if r.returncode != 0:
                _fail_with_fp_check(f"快照转储恢复失败: {args.snapshot_sql}")
            # 恢复生效守卫:alembic_version 有行才算快照落库
            chk = psycopg.connect(target_sync, autocommit=True)
            try:
                with chk.cursor() as cur:
                    cur.execute("select version_num from alembic_version")
                    snap_rev = cur.fetchone()
            except psycopg.Error as e:
                _fail_with_fp_check(f"快照未落库(alembic_version 不可读):{e}")
            finally:
                chk.close()
            if not snap_rev:
                _fail_with_fp_check(
                    f"快照未落库:{args.snapshot_sql}(alembic_version 空表)")
            # 管理库未被覆写守卫:指纹变了 = 恢复写错了地方,立即红并停手
            post_fp = _admin_fingerprint()
            if post_fp != pre_fp:
                _fail(f"管理库指纹在恢复步发生变化({pre_fp} → {post_fp})"
                      " —— psql/垫片把快照写进了管理库(业务库);"
                      "立即停手,按 runbook 从备份恢复")
            label = Path(args.snapshot_sql).name

        # ② 窗口:当前检出的迁移链在快照之上升级到 head —— 快照期之后
        #    的迁移在这里**真实执行**(守卫不再跳过)
        _alembic(BACKEND, target_async, "upgrade", "head")

        # ③ 比对:最终 schema vs 当前模型(白名单外任何差异即红)
        os.environ["DATABASE_URL"] = target_async   # app 导入期校验用
        from alembic.autogenerate import compare_metadata
        from alembic.runtime.migration import MigrationContext
        from sqlalchemy import create_engine

        from app import models  # noqa: F401 — 注册全部表
        from app.core.db import Base

        # 比对用同步引擎:显式走项目声明的 psycopg 3(backend/pyproject 只装
        # psycopg[binary] + asyncpg,没有 psycopg2 —— 裸 postgresql:// 会落到
        # psycopg2 方言直接 ImportError;与 alembic env 的 asyncpg→psycopg 翻译同口径)
        eng = create_engine(target_sync.replace("postgresql://", "postgresql+psycopg://", 1))
        # Alembic 对生成列(Computed)只做粗比对并告警「cannot be modified」,
        # 不产出差异项 —— 打开 compare_server_default 后的固定噪音
        warnings.filterwarnings(
            "ignore", message="Computed default on .* cannot be modified",
            category=UserWarning)
        with eng.connect() as c:
            # compare_server_default(0080 起):服务端默认值纳入比对
            diffs = compare_metadata(
                MigrationContext.configure(
                    c, opts={"compare_server_default": True}),
                Base.metadata)
            # 序列类型(整体评审 2026-10-15 #10):compare_metadata 不比对
            # 序列,ALTER COLUMN 改 bigint 也不会带动 serial 序列 —— 单列
            # 一项断言:执行面序列在增量路径终态必须是 bigint
            seq_rows = c.exec_driver_sql(
                "select sequencename, data_type from pg_sequences "
                "where schemaname = current_schema()").fetchall()
        eng.dispose()
        seq_bad = sorted(
            f"{name}={dtype}" for name, dtype in seq_rows
            if name in EXEC_FACE_SEQUENCES and dtype != "bigint")

        def _whitelisted(d) -> bool:
            # trgm GIN 索引:迁移建、模型不声明 —— 有意差异,非漂移
            return (isinstance(d, tuple) and d
                    and d[0] in ("add_index", "remove_index")
                    and "trgm" in (getattr(d[1], "name", "") or ""))

        kept = [d for d in diffs if _whitelisted(d)]
        bad = [d for d in diffs if not _whitelisted(d)]
        print(f"[chain-gate] 快照 {label} → head:"
              f"差异 {len(diffs)} 项,"
              f"白名单(trgm 索引){len(kept)} 项,拦截 {len(bad)} 项")
        for d in bad:
            print(f"  DRIFT: {d}")
        for item in seq_bad:
            print(f"  SEQUENCE: {item}(应为 bigint)")
        if seq_bad:
            _fail(f"执行面序列非 bigint {len(seq_bad)} 项 —— 迁移须同时 "
                  "ALTER SEQUENCE ... AS bigint")
        if bad:
            _fail(f"增量路径终态与模型漂移 {len(bad)} 项 —— "
                  f"窗口迁移(快照 {label} 之后)与模型必须同改")
        return 0
    finally:
        if args.from_ref:
            subprocess.run(["git", "worktree", "remove", "--force", str(prev)],
                           cwd=ROOT, capture_output=True)
        shutil.rmtree(workdir, ignore_errors=True)
        if not args.keep:
            conn = psycopg.connect(args.url, autocommit=True)
            try:
                with conn.cursor() as cur:
                    cur.execute(drop_sql)
            finally:
                conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
