"""新入口按项目的开放状态(改造计划 S15;台账 §3.206)。

三个新入口,各自一张「已开放的项目」清单,来自部署配置(``core/config.py``
的三张清单,环境变量 / .env;运行期只读,改了重启生效):

* ``contract_v2``  —— 新工作选择:新版交互契约 v2。跟随项目默认时解析到的默认行
                      按显式语义换用(来源仍是 project_default)+ 预检证据链;
* ``scheme_batch`` —— 同场景多方案的批量发起(``schemeBatch: true`` 的预检)。
                      前提是 ``contract_v2`` 也开(它要求 v2);
* ``scheme_edit``  —— 新方案编辑:新界面(不提供固定 / 组合 / 服务绑定的写入口)
                      + 新编辑命令 ``PATCH``。缺省全开(S10 的后端一片早已在库)。

**不是授权**:只决定界面走哪一套规则、后端认不认新请求面;权限照旧由授权
体系判(任何批次不得以页面隐藏替代后端授权 —— 这里反过来也不是授权)。

**关闭 = 后端拒,不悄悄退回旧规则**:入口对某个项目关着时,带新标记的请求
403 ``exec_contract_not_open``(detail 点名 ``entry``)。预检看到的是 B、发起
跑成 A 是最坏的结果(收敛稿:禁止退回 A 静默执行)—— 所以关着的入口不是
「按旧规则照跑」,是明确拒绝;界面按读面 ``GET /projects/{id}/context`` 的
``entries`` 决定发不发新标记,刷新页面即回到旧规则。旧客户端 / 令牌面 /
集成面从不带新标记,整条链不受这三张清单影响(S14 对照过的 22 个旧入口)。

调用面:读面 ``routers/projects.project_context`` 给 ``entries``;四个 v2 请求面
经 ``execution_context.resolve_effective_context`` 一处;批量预检在
``routers.run_precheck``;新编辑命令在 ``routers.run_schemes``。
"""
from __future__ import annotations

from fastapi import HTTPException

from ..core.config import ENTRY_LIST_SETTINGS, parse_project_list, settings

ERR_ENTRY_NOT_OPEN = "exec_contract_not_open"      # 403

ENTRY_CONTRACT_V2 = "contract_v2"
ENTRY_SCHEME_BATCH = "scheme_batch"
ENTRY_SCHEME_EDIT = "scheme_edit"

_ENTRY_SETTING = {
    ENTRY_CONTRACT_V2: ENTRY_LIST_SETTINGS[0],
    ENTRY_SCHEME_BATCH: ENTRY_LIST_SETTINGS[1],
    ENTRY_SCHEME_EDIT: ENTRY_LIST_SETTINGS[2],
}

_ENTRY_MESSAGES = {
    ENTRY_CONTRACT_V2: "新版交互契约(跟随项目默认的换用与预检证据链)在本项目未开放或已关闭:"
                       "请刷新页面按原规则重新预检、发起",
    ENTRY_SCHEME_BATCH: "同场景多方案的批量发起在本项目未开放或已关闭:"
                        "请刷新页面,逐个方案单独发起",
    ENTRY_SCHEME_EDIT: "新方案编辑在本项目未开放或已关闭:"
                       "请刷新页面,在兼容区按整稿保存",
}


def entry_open(entry: str, project_id: int | None) -> bool:
    """入口 ``entry`` 对项目 ``project_id`` 开没开。清单是 ``*`` = 全部项目
    (没有项目的调用面同样算);否则只认清单里的项目 ID;``project_id`` 为
    None(没有项目)只在 ``*`` 时算开。每次读配置(测试与热改都认)。"""
    setting = _ENTRY_SETTING[entry]
    listed = parse_project_list(getattr(settings, setting), setting=setting)
    return listed is None or (project_id is not None and project_id in listed)


def entries_of(project_id: int | None) -> dict[str, bool]:
    """读面的 ``entries``:三个入口的开放状态。批量发起要求 v2,v2 没开时
    批量一并算关(界面不出多选,后端两道闸都会拒)。"""
    v2 = entry_open(ENTRY_CONTRACT_V2, project_id)
    return {
        "contractV2": v2,
        "schemeBatch": v2 and entry_open(ENTRY_SCHEME_BATCH, project_id),
        "schemeEdit": entry_open(ENTRY_SCHEME_EDIT, project_id),
    }


def require_entry(entry: str, project_id: int | None) -> None:
    """入口对项目开没开;没开抛 403 ``exec_contract_not_open``(点名 ``entry``)。"""
    if entry_open(entry, project_id):
        return
    raise HTTPException(
        status_code=403,
        detail={"code": ERR_ENTRY_NOT_OPEN, "entry": entry,
                "message": _ENTRY_MESSAGES[entry]})
