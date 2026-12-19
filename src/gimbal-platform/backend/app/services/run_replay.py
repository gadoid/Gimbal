"""重跑回放的读取入口(Runner 拆分第一步 S4,2026-12-19;台账 §3.123)。

``POST /executions/{id}/rerun`` 按**首发行的** ``config_json`` 重建一次
发起:配方(数据集、绑定、注入、方案、入站参数、运行选项、凭证来源)、
执行配置的终值(配置 id、换用表、carry 覆盖与删除、圈定集)、环境快照。
这些键以前由路由函数 ``executions.rerun_execution`` 自己一处一处读;现在
只有 :func:`replay_of` 一个函数知道「快照里有哪些键、各键怎么回放」。

分叉逻辑原样搬过来,没有改:

* **执行配置**(分层④):``execSlotMap`` / ``execCarryOverrides`` 有键的行
  = 直用首发终值,不回查配置行;旧行缺键 = ``exec_replay`` 为 None,派发段
  按默认链解析。``execCarryRemovals`` / ``execCircledAliases`` 缺键 =
  无删除 / 当时未圈(圈定即承诺:圈定集按首发快照回放照查)。
* **环境**(§8.2 快照兼容):``environmentId`` 有值 = 按首发快照回放、不
  重解析;旧行缺键 = None,按新链解析。
* **入站参数**(设计 2026-11-13 §5):带 ``inboundParams`` 的行走虚行路径,
  不消费数据集 / 注入 —— 回放时一并剥掉(首发混合模式下方案带入的
  dataSetIds 与 params 互斥,不剥会 409)。params / schemeId("raw" 原样)
  按快照重放,快照语义不重校验(与 dataSetSelection 回放同口径)。
* **运行选项**(W19):新行存 ``runOptions``;旧行平铺 stepTo / nRuns /
  parallel,按同一组缺省映射(重跑语义不断链 —— 历史执行照常按配方重放)。
* **绑定**:归档形态可能带退役的 url / authAlias,回放剥离(历史数据不
  422;地址与凭证由环境快照与条目装载给出)。
* **不回放**:clientRef、batchId(重跑是新的一次独立发起)、judgeDegraded
  等上一次运行的审计标记 —— 不在这里读,自然不会带过去。

派发段怎么用这两份回放输入(``exec_replay`` / ``env_replay`` 的分叉:
``run_dispatcher`` 里「有快照用快照、没有按新链解析」)不在这一步,没有动。
"""
from __future__ import annotations

from dataclasses import dataclass

from ..schemas.scenario_composer import scrub_retired_bindings


@dataclass(frozen=True)
class ReplayInputs:
    """首发行的快照 → 这一次重跑的输入。

    ``request``:``RunRequest`` 除 ``scenarioId`` 之外的关键字参数;
    ``exec_replay`` / ``env_replay``:``run_dispatcher.dispatch_run`` 的同名
    参数(None = 不回放,派发段按新链解析)。
    """

    request: dict
    exec_replay: dict | None
    env_replay: dict | None


def replay_of(config_json: dict | None) -> ReplayInputs:
    """:func:`ReplayInputs` 的唯一组装处(纯函数,不连库)。"""
    cfg = config_json or {}
    run_options = cfg.get("runOptions") or {
        "step_to": cfg.get("stepTo"),
        "n_runs": cfg.get("nRuns") or 1,
        "parallel": cfg.get("parallel") or 1,
    }
    replay_params = cfg.get("inboundParams") or None
    request = {
        "dataSetIds": ([] if replay_params
                       else cfg.get("dataSetIds") or []),
        "dataSetSelection": ([] if replay_params
                             else cfg.get("dataSetSelection") or []),
        "serviceBindings": scrub_retired_bindings(
            cfg.get("serviceBindings")),
        "injectionEntryIds": ([] if replay_params
                              else cfg.get("injectionEntryIds") or []),
        "runOptions": run_options,
        "schemeId": cfg.get("schemeId"),
        "schemeName": cfg.get("schemeName"),
        # S8:凭证来源按快照回放(重跑人须仍是项目成员,派发闸判)
        "credentialSource": cfg.get("credentialSource"),
        **({"params": replay_params} if replay_params else {}),
    }
    exec_replay = None
    if "execSlotMap" in cfg or "execCarryOverrides" in cfg:
        exec_replay = {
            "execConfigId": cfg.get("execConfigId"),
            "slotMap": cfg.get("execSlotMap") or {},
            "carryOverrides": cfg.get("execCarryOverrides") or None,
            "carryRemovals": cfg.get("execCarryRemovals") or None,
            "circledAliases": cfg.get("execCircledAliases") or [],
        }
    env_replay = ({"environmentId": cfg.get("environmentId"),
                   "environmentSource": cfg.get("environmentSource")}
                  if cfg.get("environmentId") is not None else None)
    return ReplayInputs(request=request, exec_replay=exec_replay,
                        env_replay=env_replay)
