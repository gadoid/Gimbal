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

重跑前说明(页面稿 P15;第五步 5-5)::func:`describe_replay` 把「会沿用
什么 / 会重新解析什么 / 不带什么」按人话列出来 —— 读的是同一个
:func:`replay_of`,回放规则改了说明自动跟着变,不在前端另抄一遍。旧行缺键
的项 ``recorded`` 为假,前端写「未记录」,不拿现值补历史。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models.execution import is_scenario_backed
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


# ── 重跑前说明 ───────────────────────────────────────────────────

@dataclass(frozen=True)
class ReplayLine:
    """说明里的一行。``recorded`` 假 = 快照里没有这个键(旧行),前端写
    「未记录」;``value`` 是给人读的脱敏值(配方里本就没有凭证明文)。"""

    key: str
    label: str
    value: str
    recorded: bool = True


@dataclass(frozen=True)
class ReplayDescription:
    """``GET /executions/{id}/rerun-preview`` 的正文(纯值)。

    ``mode``:``replay`` = 普通重跑(按配方回放)/ ``integration`` = 集成重跑
    (按订阅当前确认值)/ ``unsupported`` = Suite 编排与临时调用(只给指路)。
    ``replayed`` 会沿用、``resolved`` 会重新解析、``dropped`` 不带过去。
    """

    mode: str
    replayed: list[ReplayLine] = field(default_factory=list)
    resolved: list[ReplayLine] = field(default_factory=list)
    dropped: list[ReplayLine] = field(default_factory=list)
    note: str | None = None
    suite_id: int | None = None
    link: str | None = None


def _line(key: str, label: str, value: str, recorded: bool = True,
          *, unrecorded_text: str = "未记录") -> ReplayLine:
    return ReplayLine(key, label, value if recorded else unrecorded_text,
                      recorded)


def _binding_pairs(bindings: dict) -> str:
    """服务键 → 别名(S6 形态 ``{svc: {alias}}``;历史行 ``{authAlias, url}``
    退役形态也认);空 = 无。"""
    pairs = []
    for svc, b in (bindings or {}).items():
        alias = ((b.get("alias") or b.get("authAlias"))
                 if isinstance(b, dict) else b)
        pairs.append(f"{svc} → {alias}")
    return "；".join(pairs) if pairs else "无"


def _run_options_text(ro: dict | None) -> str:
    ro = ro or {}
    parts = []
    n = ro.get("n_runs")
    if n:
        parts.append(f"每行 {n} 次")
    p = ro.get("parallel")
    if p:
        parts.append(f"并发 {p}")
    st = ro.get("step_to")
    if st is not None:
        parts.append(f"停于第 {int(st) + 1} 步")
    return " · ".join(parts) if parts else "默认"


#: 会重新解析的六样(普通重跑恒在;顺序即界面顺序)
_RESOLVED_ALWAYS: tuple[tuple[str, str, str], ...] = (
    ("scenarioContent", "场景内容",
     "当前版本 —— 重跑读现库的场景,不读执行时的场景快照"),
    ("plateVersions", "系统与 Plate 版本", "当前修订(对比见详情的版本信息)"),
    ("accounts", "账户与凭证",
     "按身份条目现取:条目已删的会少注入,口令与令牌用当前值"),
    ("addresses", "服务地址", "按当前部署与环境实例取值"),
    ("carryContext", "carry 上下文",
     "按当前 Carry 资源重新构建(配置层的覆盖与删除按沿用的终值)"),
    ("datasetRows", "数据集行", "按当前数据集内容重读;数据集已删则不发起"),
)


def describe_replay(config_json: dict | None, source_type: str | None, *,
                    suite_id: int | None = None,
                    client_ref: str | None = None) -> ReplayDescription:
    """重跑前说明(纯函数,不连库;与 :func:`replay_of` 同一份分叉)。

    分流与 ``routers/executions.rerun_execution`` 同判:集成 → 按订阅当前
    确认值;不挂真实场景的来源(Suite / 临时调用)→ 只给指路;其余 → 按
    配方回放。回放项里哪些键快照里有、哪些没有(旧行),以 ``"键" in cfg``
    为准 —— 与 ``replay_of`` 的「有键用快照、缺键回落」同一口径。
    """
    if source_type == "integration_subscription":
        return ReplayDescription(
            mode="integration",
            resolved=[
                ReplayLine("subscriptionConsent", "订阅确认值",
                           "按持有人对同一模板的当前确认值(指纹照常比较),"
                           "不沿用原执行冻结的配置与同意"),
                ReplayLine("configBinding", "配置绑定",
                           "按订阅当前绑定的那一行;改绑之后重跑旧执行用的是新绑定"),
                ReplayLine("scenarioContent", "场景内容", "当前版本"),
                ReplayLine("accounts", "账户与服务地址", "按当前条目与部署取值"),
            ],
            note="集成任务的重跑等同手动触发:按订阅当前确认值与当前配置绑定"
                 "重新发起,不回放原执行冻结的配置。")
    if not is_scenario_backed(source_type):
        if source_type == "suite":
            return ReplayDescription(
                mode="unsupported", suite_id=suite_id,
                link=f"/suites/{suite_id}" if suite_id is not None else None,
                note="Suite 编排执行不能按配方重放,请重新运行该 Suite"
                     "(过预检)。")
        return ReplayDescription(
            mode="unsupported",
            note="该执行形态不支持按配方重放。")
    cfg = config_json or {}
    replay = replay_of(cfg)
    params_mode = "params" in replay.request
    bindings = replay.request["serviceBindings"]
    replayed: list[ReplayLine] = [
        _line("dataSets", "数据集",
              "按入站参数(虚行),不用数据集" if params_mode
              else ("、".join(cfg.get("dataSetIds") or []) or "无"),
              "dataSetIds" in cfg),
        _line("dataSetSelection", "数据集选择",
              "不用" if params_mode
              else (f"{len(cfg.get('dataSetSelection') or [])} 行"
                    if cfg.get("dataSetSelection") else "全部行"),
              "dataSetSelection" in cfg),
        _line("serviceBindings", "服务绑定", _binding_pairs(bindings),
              "serviceBindings" in cfg),
        _line("injectionEntries", "注入条目",
              f"{len(replay.request['injectionEntryIds'])} 个",
              "injectionEntryIds" in cfg),
    ]
    if params_mode:
        replayed.append(_line(
            "inboundParams", "入站参数",
            "、".join(sorted((cfg.get("inboundParams") or {}).keys())),
            "inboundParams" in cfg))
    flat_options = any(k in cfg for k in ("stepTo", "nRuns", "parallel"))
    replayed.append(_line("runOptions", "运行选项",
                          _run_options_text(replay.request["runOptions"]),
                          "runOptions" in cfg or flat_options))
    sid = cfg.get("schemeId")
    replayed.append(_line(
        "scheme", "执行方案",
        "无方案" if sid is None else " · ".join(
            x for x in (cfg.get("schemeName"), sid) if x),
        "schemeId" in cfg))
    pool_pid = cfg.get("credentialProjectId")
    # 写入方约定:项目池才写 credentialSource 键(``_dispatch_config_json``),个人池
    # 从没有这个键 —— 缺键 = 个人池,是记了的(回放按同一份 config_json 也确实走
    # 个人池),不能按「键在不在」判成「未记录」(与详情页「当时如何执行」同口径)
    replayed.append(_line(
        "credentialSource", "凭证来源",
        "项目凭证池(项目 #{})".format(
            pool_pid if pool_pid is not None else "未记录")
        if cfg.get("credentialSource") == "project" else "个人凭证池"))
    resolved: list[ReplayLine] = []
    if replay.exec_replay is not None:
        er = replay.exec_replay
        cid = er.get("execConfigId")
        base = f"配置 #{cid}" if cid is not None else "默认链的终值(没有配置行)"
        counts = [f"换用 {len(er.get('slotMap') or {})} 项",
                  f"carry 覆盖 {_count_keys(er.get('carryOverrides'))} 项",
                  f"删除 {_count_keys(er.get('carryRemovals'))} 项",
                  f"圈定 {len(er.get('circledAliases') or [])} 项"]
        replayed.append(_line("execConfig", "执行配置终值",
                              base + " · " + " · ".join(counts)))
    else:
        resolved.append(ReplayLine(
            "execConfig", "执行配置",
            "这条执行未记录配置终值,按当前默认链重新解析", False))
    if replay.env_replay is not None:
        env = replay.env_replay
        src = env.get("environmentSource")
        replayed.append(_line(
            "environment", "执行环境",
            f"环境 #{env.get('environmentId')}"
            + (f" · {src}" if src else "")))
    else:
        resolved.append(ReplayLine(
            "environment", "执行环境",
            "这条执行未记录环境,按当前环境链重新解析", False))
    resolved.extend(ReplayLine(k, label, text) for k, label, text
                    in _RESOLVED_ALWAYS)
    # 「不带过去」这一组:recorded 在这里当「有值才列」用(前端只列记了的)——
    # 没有批次 / 没有对账键 / 没降级 / 没带调整的那些,是不带过去的空项,不列
    dropped = [
        _line("batchId", "批次键", cfg.get("batchId") or "无批次",
              bool(cfg.get("batchId"))),
        _line("clientRef", "调用方对账键", client_ref or "无",
              bool(client_ref)),
        _line("judgeDegraded", "判定降级标记", "是" if cfg.get("judgeDegraded") else "否",
              bool(cfg.get("judgeDegraded"))),
        _line("participantOverrides", "请求级临时调整",
              f"{len(cfg.get('participantOverrides') or [])} 项(已并进换用表)",
              bool(cfg.get("participantOverrides"))),
    ]
    return ReplayDescription(mode="replay", replayed=replayed,
                             resolved=resolved, dropped=dropped)


def _count_keys(obj) -> int:
    """carry 覆盖 / 删除的项数:两层的按内层字段数计,其余按键数。"""
    if not isinstance(obj, dict):
        return 0
    if all(isinstance(v, dict) for v in obj.values()) and obj:
        return sum(len(v) for v in obj.values())
    return len(obj)
