"""ruff 基线门（``scripts/check_ruff_baseline.py``）的判定逻辑。

门的语义是单向棘轮：变差即红；变少也要同步下调基线，否则红；ruff 版本
与基线不同即红。这里用合成的发现数验证判定，不真的跑 ruff。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[4]
_SCRIPT = _REPO / "scripts" / "check_ruff_baseline.py"


@pytest.fixture(scope="module")
def gate():
    path = list(sys.path)
    spec = importlib.util.spec_from_file_location("check_ruff_baseline", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = path
        sys.modules.pop(spec.name, None)
    return module


def _wire(monkeypatch, gate, tmp_path, *, version="0.17.0", cur=None, saved=None):
    baseline = tmp_path / "ruff-baseline.json"
    monkeypatch.setattr(gate, "BASELINE", baseline)
    monkeypatch.setattr(gate, "ruff_version", lambda: version)
    monkeypatch.setattr(gate, "collect", lambda: Counter(cur or {}))
    monkeypatch.setattr(gate, "REPO", tmp_path)
    if saved is not None:
        baseline.write_text(json.dumps(saved), encoding="utf-8")
    return baseline


def test_compare_sorts_files_into_worse_and_better(gate):
    base = {"a.py": 3, "b.py": 2, "gone.py": 5}
    cur = Counter({"a.py": 4, "b.py": 1, "new.py": 2})
    worse, better = gate.compare(base, cur)
    assert worse == [("a.py", 3, 4), ("new.py", 0, 2)]
    assert better == [("b.py", 2, 1), ("gone.py", 5, 0)]      # 文件没了也算清掉


def test_equal_counts_pass(gate, monkeypatch, tmp_path, capsys):
    _wire(monkeypatch, gate, tmp_path,
          cur={"a.py": 3}, saved={"ruff": "0.17.0", "files": {"a.py": 3}})
    assert gate.main([]) == 0
    assert "基线 3 条 / 当前 3 条" in capsys.readouterr().out


def test_increase_fails_even_with_update_available(gate, monkeypatch, tmp_path,
                                                   capsys):
    _wire(monkeypatch, gate, tmp_path,
          cur={"a.py": 3, "new.py": 1},
          saved={"ruff": "0.17.0", "files": {"a.py": 3}})
    assert gate.main([]) == 1
    err = capsys.readouterr().err
    assert "a.py" not in err                                # 没变的文件不报
    assert "变差  new.py: 0 -> 1" in err


def test_decrease_requires_tightening_the_baseline(gate, monkeypatch, tmp_path,
                                                   capsys):
    _wire(monkeypatch, gate, tmp_path,
          cur={"a.py": 1},
          saved={"ruff": "0.17.0", "files": {"a.py": 3, "b.py": 2}})
    assert gate.main([]) == 1
    assert "基线可以下调 4 条" in capsys.readouterr().err


def test_version_mismatch_fails(gate, monkeypatch, tmp_path, capsys):
    _wire(monkeypatch, gate, tmp_path, version="0.18.0",
          cur={"a.py": 3}, saved={"ruff": "0.17.0", "files": {"a.py": 3}})
    assert gate.main([]) == 1
    assert "ruff 0.17.0 生成,当前是 0.18.0" in capsys.readouterr().err


def test_missing_baseline_fails(gate, monkeypatch, tmp_path):
    _wire(monkeypatch, gate, tmp_path, cur={})
    assert gate.main([]) == 1


def test_update_writes_current_state(gate, monkeypatch, tmp_path):
    baseline = _wire(monkeypatch, gate, tmp_path, cur={"z.py": 1, "a.py": 2})
    assert gate.main(["--update"]) == 0
    saved = json.loads(baseline.read_text(encoding="utf-8"))
    assert saved["ruff"] == "0.17.0"
    assert saved["total"] == 3
    assert list(saved["files"]) == ["a.py", "z.py"]       # 排序后写入,diff 稳定
    # 写完立即自洽
    assert gate.main([]) == 0


def test_committed_baseline_matches_its_own_scope_and_version():
    """入库的基线自洽:带 ruff 版本、范围与门一致、总数等于逐文件之和。"""
    saved = json.loads((_REPO / "scripts" / "fixtures" / "ruff-baseline.json")
                       .read_text(encoding="utf-8"))
    assert saved["ruff"]
    assert saved["scope"] == [
        "src/gimbal", "src/gimbal_plate", "src/gimbal-bootstrap",
        "src/gimbal-platform/backend/app", "src/gimbal-platform/backend/tests",
        "src/gimbal-platform/backend/alembic", "scripts"]
    assert saved["total"] == sum(saved["files"].values())
    assert "\\" not in "".join(saved["files"])              # 仓库相对的 posix 路径
