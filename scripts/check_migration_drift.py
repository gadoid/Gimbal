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

P1-01 防误删重排(第八轮评审):全部校验前置到任何 DDL 之前(参数 /
psql / 快照文件);缺省临时名带随机后缀;同名已存在一律拒绝(存在性查
pg_database / information_schema.schemata,不连目标库猜);CREATE 成功
登记 created_by_us,清理只删本次创建的对象。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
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
    ap.add_argument("--scratch", default=None,
                    help=("临时库名(缺省 = gimbal_chain_<随机后缀>,每跑唯一)"
                          "或临时 schema 名(--schema);显式传名撞上已有对象"
                          "直接拒绝执行"))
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

    # ── 前置校验层(P1-01 重排:一切检查先于任何 DDL)────────────────
    # 第八轮评审 P1-01:修前 DROP/CREATE 发生在 psql 工具检查、快照文件
    # 检查之前 —— 「参数不对/工具缺失,但 DROP 已经落了」的窗口。现在
    # 全部前置:参数、依赖工具、快照文件全绿之后才碰数据库。
    if not args.schema and not args.from_ref:
        psql = shutil.which("psql")
        if not psql:
            _fail("需要 psql 恢复快照转储(apt install postgresql-client)"
                  " —— 检查在任何 DDL 之前,数据库零变更")
        if not Path(args.snapshot_sql).is_file():
            _fail(f"快照转储不存在: {args.snapshot_sql}"
                  " —— 检查在任何 DDL 之前,数据库零变更")
    if args.schema and not args.from_ref:
        _fail("--schema 模式不支持转储恢复(转储按 public 限定);"
              "受限环境请用 --from-ref 或有建库权限的连接"
              " —— 检查在任何 DDL 之前,数据库零变更")

    # 缺省临时名带随机后缀(P1-01:固定名撞上同名对象的概率归零;显式
    # 传名仍尊重 —— 但同名已存在时下方直接拒绝,不再先 DROP)
    scratch = args.scratch or f"gimbal_chain_{uuid.uuid4().hex[:8]}"

    # 目标对象防护(2027-01-01 事故教训:自写 psql 垫片忽略连接串,把 0079
    # 快照恢复进了业务库 gimbal,覆掉 0086 终态):恢复步写入的对象**只允许
    # 是本脚本自己建的临时对象** —— 名字必须不是管理连接指向的库;同名
    # 对象已存在一律拒绝(存在性经管理连接查系统表判定,不连目标猜 ——
    # 连接失败与「对象不存在」在系统表面前一目了然,不存在把网络/权限
    # 异常误判成「可以继续」的面)。垫片/连接串配错在这层直接红,不进 psql。
    base = args.url.split("?")[0]
    tgt_db = None
    admin_head = base.rsplit("/", 1)[0]
    admin_db = base.rsplit("/", 1)[1]
    conn = psycopg.connect(args.url, autocommit=True)
    try:
        if args.schema:
            create_sql = f'CREATE SCHEMA "{scratch}"'
            drop_sql = f'DROP SCHEMA IF EXISTS "{scratch}" CASCADE'
            target_sync = f"{base}?options=-csearch_path%3D{scratch}"
            # Schema 模式与库模式同等级防护(P1-01:修前 schema 分支零防护,
            # DROP SCHEMA ... CASCADE 直接级联删同名业务 schema)
            with conn.cursor() as cur:
                cur.execute(
                    "select 1 from information_schema.schemata "
                    f"where schema_name = '{scratch.replace(chr(39), '')}'")
                if cur.fetchone() is not None:
                    _fail(f"schema {scratch!r} 已存在 —— 拒绝执行"
                          "(同名对象不 DROP;换 --scratch 名或先人工核查;"
                          "缺省名带随机后缀,撞名基本意味着传名撞上业务对象)")
        else:
            create_sql = f'CREATE DATABASE "{scratch}"'
            drop_sql = f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)'
            target_sync = f"{admin_head}/{scratch}"
            tgt_db = scratch
            if tgt_db == admin_db:
                _fail(f"恢复目标 {tgt_db!r} 与管理连接是同一个库 —— "
                      "快照恢复不得指向管理/业务库")
            # 同名已存在直接拒绝(P1-01:修前按「public 无非版本表」推断
            # 归属 —— 业务表全在别的 schema / 只有视图函数 / 权限受限的
            # 库都会被误判成可删的残留临时库。存在性查 pg_database,
            # 不连目标库猜「连接失败 = 不存在」)
            with conn.cursor() as cur:
                cur.execute(
                    "select 1 from pg_database "
                    f"where datname = '{scratch.replace(chr(39), '')}'")
                if cur.fetchone() is not None:
                    _fail(f"临时库 {scratch!r} 已存在 —— 拒绝执行"
                          "(同名对象不 DROP;换 --scratch 名或先人工核查;"
                          "缺省名带随机后缀,撞名基本意味着传名撞上业务库)")
    except Exception as e:  # noqa: BLE001 — 防护层失败 = 零变更退出
        _fail(f"目标对象防护检查失败: {e} —— 数据库零变更")
    finally:
        conn.close()
    target_async = _to_asyncpg(target_sync)

    # created_by_us(P1-01:清理只删「本脚本本次成功创建」的对象)——
    # CREATE 落定才置位;创建失败/链上任何失败走 finally 时,同名旧对象
    # 不会被误删(修前 finally 无条件 DROP IF EXISTS)
    created_by_us = False
    conn = psycopg.connect(args.url, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(create_sql)
            created_by_us = True
    except Exception as e:  # noqa: BLE001 — 建不出来 = 环境问题,报因退出
        _fail(f"临时对象建不出来({'schema' if args.schema else 'database'} "
              f"{scratch!r}): {e}")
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
            # (psql 存在性与快照文件检查已前置到任何 DDL 之前;--schema
            #  模式的拒绝同样前置)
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
        from app import models  # noqa: F401 — 注册全部表
        from app.core.db import Base
        from sqlalchemy import create_engine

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
        # 只清「本脚本本次成功创建」的对象(P1-01:created_by_us 登记)——
        # CREATE 没落定(含防护层直接拒绝、建库失败)的早退路径不再无条件
        # DROP IF EXISTS,同名旧对象零触碰。--keep 排障保留。
        if created_by_us and not args.keep:
            conn = psycopg.connect(args.url, autocommit=True)
            try:
                with conn.cursor() as cur:
                    cur.execute(drop_sql)
            finally:
                conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
