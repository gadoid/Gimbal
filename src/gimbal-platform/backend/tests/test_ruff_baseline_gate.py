"""ruff 基线门（``scripts/check_ruff_baseline.py``）的判定逻辑。

门的语义是单向棘轮：变差即红；变少也要同步下调基线，否则红；ruff 版本
与基线不同即红。登记的生成文件不计入，但清单自检不过即红。这里用合成的
发现数验证判定，不真的跑 ruff。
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
    for rel in gate.GENERATED:                 # 登记的生成文件:自检要它们在
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'"""\nM2 运行形态（{gate.GENERATED_MARKER}）。\n"""\n',
                        encoding="utf-8")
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


# ── 生成文件的豁免(第 1 期出口)────────────────────────────────────────

def test_generated_files_are_registered_marked_and_out_of_the_baseline(gate):
    """豁免只给登记过的生成文件:清单钉死两份 M2 副本(只减不增),每份都在、
    文件头带生成器写的标记;入库的基线里没有它们。"""
    assert gate.GENERATED == (
        "src/gimbal/schema/_m2.py",
        "src/gimbal-platform/backend/app/schemas/_m2.py")
    assert gate.generated_problems() == []                   # 真仓库
    saved = json.loads((_REPO / "scripts" / "fixtures" / "ruff-baseline.json")
                       .read_text(encoding="utf-8"))
    assert not set(saved["files"]) & set(gate.GENERATED)


def test_generated_check_reports_missing_and_unmarked_files(gate, monkeypatch,
                                                            tmp_path):
    """登记的文件不存在、或文件头没有生成标记(手改过 / 已不是生成文件),
    自检都报出来 —— 豁免不能变成给手写文件开的口子。"""
    monkeypatch.setattr(gate, "GENERATED", ("src/g/ok.py", "src/g/bad.py",
                                            "src/g/gone.py"))
    (tmp_path / "src" / "g").mkdir(parents=True)
    (tmp_path / "src" / "g" / "ok.py").write_text(
        f'"""\nM2 运行形态（{gate.GENERATED_MARKER}）。\n"""\n', encoding="utf-8")
    (tmp_path / "src" / "g" / "bad.py").write_text('"""手写文件"""\n',
                                                   encoding="utf-8")

    problems = gate.generated_problems(tmp_path)

    assert len(problems) == 2
    assert any("不存在" in p and "src/g/gone.py" in p for p in problems)
    assert any("没有生成标记" in p and "src/g/bad.py" in p for p in problems)


def test_main_fails_when_a_generated_file_lost_its_marker(gate, monkeypatch,
                                                          tmp_path, capsys):
    _wire(monkeypatch, gate, tmp_path,
          cur={"a.py": 3}, saved={"ruff": "0.17.0", "files": {"a.py": 3}})
    (tmp_path / gate.GENERATED[0]).write_text('"""标记被手改掉了"""\n',
                                              encoding="utf-8")

    assert gate.main([]) == 1
    err = capsys.readouterr().err
    assert "没有生成标记" in err and gate.GENERATED[0] in err


def test_counts_leave_generated_files_out(gate, monkeypatch, tmp_path):
    """逐文件计数时生成文件不计,手写文件照计。"""
    monkeypatch.setattr(gate, "REPO", tmp_path)
    findings = [{"filename": str(tmp_path / "src" / "hand.py")}] * 3
    findings += [{"filename": str(tmp_path / rel)}
                 for rel in gate.GENERATED for _ in range(5)]

    counts = gate._counts(findings)

    assert counts == Counter({"src/hand.py": 3})
