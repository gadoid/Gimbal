"""执行行种子工厂(0073 约束族配套,仅测试用)。

0073 起 executions 带库级约束族:来源三件套必填、问责快照必填、
scenario 来源必须有项目双快照、suite 来源必须带 suite_id、冻结口径的
source_revision。存量用例的直插种子统一改经 :func:`mk_execution` ——
按旧口径的 ``kind``/``project_id`` 入参自动换算新列,免得每个用例手抄
约束族;需要精确控制新列(验收 11 的约束/生命周期用例)的场合仍直写
ORM/SQL,不经本工厂。

* 旧 ``kind`` 值迁移:suite_graph→suite、adhoc→ad_hoc(与 0073 迁移同表);
* scenario 缺项目时落常量种子项目 id(不与真实项目冲突,可见性行为与
  旧「无项目」一致:成员可见性判 false、owner 可见性不受影响);
* ``project_id`` 入参 → project_id_snapshot + 派生 project_uid_snapshot
  (库级约束只查双键同空/同在,uid 的真实匹配是 3C 读门的事);
* scenario/suite 默认 source_revision="0"(约束:终态行必须有实际版本)。
"""
from __future__ import annotations

import uuid

from app.models.execution import Execution

# 种子项目 id:远离真实序列的常量,避免与任何实际项目撞车
SEED_PROJECT_ID = 987_654_321
_SEED_NS = uuid.UUID("5f6d8a26-5f58-4d8e-9c2f-0073c0ffee01")

_LEGACY_KIND_MAP = {
    "scenario": "scenario",
    "suite_graph": "suite",
    "adhoc": "ad_hoc",
    "suite": "suite",
    "ad_hoc": "ad_hoc",
}


def seed_project_uid(project_id: int) -> str:
    """种子双键的 uid 派生(确定性,仅供库级约束成对)。"""
    return str(uuid.uuid5(_SEED_NS, f"exec-seed-{project_id}"))


def mk_execution(**kw) -> Execution:
    """旧口径 Execution(...) 种子 → 0073 形态(自动补来源/问责/双快照)。"""
    source_type = _LEGACY_KIND_MAP[kw.pop("kind", "scenario")]
    kw["source_type"] = source_type
    if source_type != "scenario":
        # 非场景来源 scenario_id 恒空(0073 起无占位写入)
        kw.pop("scenario_id", None)
    if "source_id" not in kw:
        if source_type == "scenario":
            kw["source_id"] = kw.get("scenario_id") or "sc-seed"
        elif source_type == "suite":
            kw["source_id"] = str(kw["suite_id"])
        else:  # ad_hoc
            kw["source_id"] = "adhoc-seed-run"
    if source_type == "scenario" and not kw.get("scenario_id"):
        kw["scenario_id"] = kw["source_id"]
    kw.setdefault("principal_id_snapshot", kw.get("owner_id") or 0)
    pid = kw.pop("project_id", None)
    if source_type == "ad_hoc":
        pid = None
    elif pid is None and "project_id_snapshot" not in kw:
        pid = SEED_PROJECT_ID
    if pid is not None:
        kw.setdefault("project_id_snapshot", pid)
        kw.setdefault("project_uid_snapshot", seed_project_uid(pid))
    if source_type != "ad_hoc":
        kw.setdefault("source_revision", "0")
    return Execution(**kw)
