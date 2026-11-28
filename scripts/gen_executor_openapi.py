"""核心包执行器 server 契约快照(UPC 3B,随核心版本发布;2026-11-29)。

计划「切片 3B · 认领、派发与恢复」开工依赖段:核心包先改 server 契约
并**随核心版本发布 OpenAPI**,早于首个 3B 运行时代码提交 —— 执行器
``gimbal server`` 是 FastAPI 应用,契约快照取 ``create_app().openapi()``
原样落盘,入库漂移即红。快照放 ``src/gimbal/contract/``(随 wheel 发布,
与核心版本一一对应;title=Gimbal runner,version=gimbal.__version__)。

子命令(仿 ``gen_api_contract.py``)::

    gen    重生快照入库(契约变更须随提交重生)
    check  在内存重生,与入库快照逐字节比对 —— 漂移即非零退出

覆盖端点(UPC 3B 契约面):POST /runs(executionId+requestFingerprint
按键去重)/ GET /runs/{id}(同 POST 鉴权)/ GET /runs/key/{executionId}
(按键查询)/ POST /runs/key/{executionId}/seal(按键封口)/ 既有
debug、cancel、SSE events 端点形状不变。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
CONTRACT = SRC / "gimbal" / "contract"
OPENAPI_JSON = CONTRACT / "executor-openapi.json"


def build_openapi_text() -> str:
    """``create_app().openapi()`` 归一化落盘文本(sort_keys 钉死键序)。"""
    sys.path.insert(0, str(SRC))
    from gimbal.cli.context import CLIContext
    from gimbal.core.server import create_app

    app = create_app(CLIContext())
    spec = app.openapi()
    return json.dumps(spec, ensure_ascii=False, indent=2,
                      sort_keys=True) + "\n"


def cmd_gen() -> int:
    CONTRACT.mkdir(parents=True, exist_ok=True)
    text = build_openapi_text()
    OPENAPI_JSON.write_text(text, encoding="utf-8")
    paths = json.loads(text)["paths"]
    print(f"gen: {OPENAPI_JSON.relative_to(REPO)} "
          f"({len(paths)} paths, version见 info.version)")
    return 0


def cmd_check() -> int:
    if not OPENAPI_JSON.exists():
        print(f"check: 快照缺失: {OPENAPI_JSON.relative_to(REPO)}")
        return 1
    fresh = build_openapi_text()
    committed = OPENAPI_JSON.read_text(encoding="utf-8")
    if fresh == committed:
        print("check: executor-openapi.json 与入库快照一致")
        return 0
    import difflib
    diff = difflib.unified_diff(
        committed.splitlines(keepends=True),
        fresh.splitlines(keepends=True),
        fromfile="committed", tofile="regenerated")
    sys.stdout.writelines(diff[:400])
    print("check: 契约漂移 —— 请运行 `python scripts/gen_executor_openapi.py gen` "
          "并随提交重生快照")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["gen", "check"],
                        help="gen=重生入库快照;check=漂移比对")
    args = parser.parse_args(argv)
    if args.command == "gen":
        return cmd_gen()
    return cmd_check()


if __name__ == "__main__":
    raise SystemExit(main())
