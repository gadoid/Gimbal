"""ruff 基线门:逐文件只减不增。

仓库里 ruff 的历史欠账有三千多条(2026-12-05 按锁定的 ruff 版本清点),
一次清完不现实;此前也没有任何一道门看着它,回潮无人知。本门把欠账按
文件记成基线(``scripts/fixtures/ruff-baseline.json``),之后只许朝一个
方向走:

* 某文件的发现数比基线多 → 红。新文件带发现同样算多。
* 比基线少 → 也红,提示把基线下调。棘轮不收紧,清掉的债就能在别的
  改动里悄悄回来。
* 基线记着生成它的 ruff 版本;版本不同直接红 —— 规则集随版本变,数字
  不可比。ruff 的版本由 ``requirements.lock`` 钉死,升 lock 时连同基线
  一起重生。

范围与 CI 的「未定义名称守卫」一致(执行器、plate、bootstrap、平台
后端、脚本),外加平台后端的迁移目录。

用法(仓库根目录)::

    python scripts/check_ruff_baseline.py            # 检查,CI 跑的就是这条
    python scripts/check_ruff_baseline.py --update   # 清理欠账或升 ruff 之后重置基线
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASELINE = REPO / "scripts" / "fixtures" / "ruff-baseline.json"
SCOPE: tuple[str, ...] = (
    "src/gimbal",
    "src/gimbal_plate",
    "src/gimbal-bootstrap",
    "src/gimbal-platform/backend/app",
    "src/gimbal-platform/backend/tests",
    "src/gimbal-platform/backend/alembic",
    "scripts",
)


def ruff_version() -> str:
    out = subprocess.run(
        [sys.executable, "-m", "ruff", "--version"], cwd=REPO,
        capture_output=True, text=True, encoding="utf-8", check=False)
    if out.returncode != 0:
        raise SystemExit("ruff 不可用(它由 requirements.lock 钉版本安装):"
                         + (out.stderr or out.stdout).strip()[-300:])
    return out.stdout.strip().split()[-1]


def collect() -> Counter:
    """{仓库相对路径: 发现数}。"""
    out = subprocess.run(
        [sys.executable, "-m", "ruff", "check", *SCOPE, "--output-format", "json"],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=False)
    if out.returncode not in (0, 1):          # 1 = 有发现;其余是 ruff 自己出错
        raise SystemExit("ruff 没有给出结果:" + (out.stderr or "").strip()[-2000:])
    counts: Counter = Counter()
    for finding in json.loads(out.stdout or "[]"):
        path = Path(finding["filename"]).resolve().relative_to(REPO).as_posix()
        counts[path] += 1
    return counts


def compare(base: dict[str, int], cur: Counter) -> tuple[list, list]:
    """(变差的文件, 变好的文件),元素为 (路径, 基线数, 当前数)。"""
    worse, better = [], []
    for path in sorted(set(base) | set(cur)):
        b, c = base.get(path, 0), cur.get(path, 0)
        if c > b:
            worse.append((path, b, c))
        elif c < b:
            better.append((path, b, c))
    return worse, better


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ruff 基线门:逐文件只减不增")
    parser.add_argument("--update", action="store_true",
                        help="把基线写成当前状态(清理欠账或升 ruff 之后)")
    parser.add_argument("--top", type=int, default=8,
                        help="顺带列出发现数最多的几个文件(缺省 8,0 = 不列)")
    args = parser.parse_args(argv)

    version = ruff_version()
    cur = collect()
    if args.update:
        # 显式 LF:Windows 上缺省按平台换行写,工作区与索引不一致
        BASELINE.write_text(json.dumps(
            {"ruff": version, "scope": list(SCOPE), "total": sum(cur.values()),
             "files": dict(sorted(cur.items()))}, ensure_ascii=False,
            indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"基线已写入 {BASELINE.relative_to(REPO).as_posix()}:"
              f"ruff {version},{len(cur)} 个文件,{sum(cur.values())} 条")
        return 0

    if not BASELINE.exists():
        print(f"缺基线文件 {BASELINE.relative_to(REPO).as_posix()}:"
              "先运行 python scripts/check_ruff_baseline.py --update 并提交",
              file=sys.stderr)
        return 1
    saved = json.loads(BASELINE.read_text(encoding="utf-8"))
    if saved.get("ruff") != version:
        print(f"基线由 ruff {saved.get('ruff')} 生成,当前是 {version},"
              "数字不可比:升了 requirements.lock 里的 ruff 就连同基线一起"
              "重生(python scripts/check_ruff_baseline.py --update)",
              file=sys.stderr)
        return 1
    base = saved["files"]
    worse, better = compare(base, cur)
    total_base, total_cur = sum(base.values()), sum(cur.values())
    print(f"ruff {version}:基线 {total_base} 条 / 当前 {total_cur} 条"
          f"({total_cur - total_base:+d}),涉及 {len(cur)} 个文件")
    for path, n in cur.most_common(args.top):
        print(f"  {n:>4}  {path}")
    for path, b, c in worse:
        print(f"  变差  {path}: {b} -> {c}", file=sys.stderr)
    for path, b, c in better:
        print(f"  变好  {path}: {b} -> {c}", file=sys.stderr)
    if worse:
        print("有文件的发现数比基线多。清掉新增的发现后重试;"
              "确需放宽要在评审里说明理由,并 --update 重置基线。",
              file=sys.stderr)
        return 1
    if better:
        cut = sum(b - c for _, b, c in better)
        print(f"基线可以下调 {cut} 条:运行 python scripts/check_ruff_baseline.py"
              " --update,与本次改动一起提交(棘轮只朝一个方向走)。",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
