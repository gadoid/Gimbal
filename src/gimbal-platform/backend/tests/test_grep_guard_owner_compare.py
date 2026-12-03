"""grep 守卫(authz M2a S1.2):routers/services 的属主等值比较形状冻结。

与角色字面量守卫(test_grep_guard_role_literals)同构的双断言:白名单
之外新增(或计数上涨)即红;白名单条目失效/计数下降也红(收编后忘删)。
条目锚定「路径:行内容:出现次数」—— 不含行号,无关编辑不挪条目。

形状三种:``.owner_id`` / ``.holder_id`` 等值比较、``ensure_owner(``
调用。S1.2 已收编场景 / suite / 数据集 / 运行方案 / 报告定义的写闸与
列表读面到 ``can()`` / ``zone_read_clause``;冻结的存量按类:

* 个人数据(终态):凭证会话 / 常量池 / 执行台账 / 集成订阅(holder)
  / 环境注册表行 —— 本来只属于个人的对象,等值比较即终态;
* 工具与镜头(终态):重名消解、cross_owner 脱敏判定、scope=mine
  浏览镜头、展示徽标(own/mine/canManage)、本人 KPI 过滤;
* 通知 / 审计分支(终态):越属主下架才通知/入审计的分支,非权限闸;
* 删用户处置(cat3,终态):users.py 处置段;
* 待收编(非终态,随切片删行):integration 模板闸(S1.7)、shares
  引用面(S7 退役)、suites 同属主成员约束(S1.5 换同区触发器)。

豁免:``_ownership.py``(表 B / 谓词求值单点)、``zone.py``
(zone_read_clause / apply_* 三区谓词单点)、``project_access.py``
(UPC M1 项目可见性/关系解析单点 —— AC-51 同源谓词的家)、
``execution_access.py``(3C §13.2 执行历史读权单点)。全部待收编行删空即终点。
"""
from __future__ import annotations
import pytest  # noqa: E402

import re
from collections import Counter
from pathlib import Path

_APP = Path(__file__).resolve().parents[1] / "app"

SHAPES = (
    re.compile(r"\.owner_id\s*[=!]="),
    re.compile(r"\bensure_owner\("),
    re.compile(r"\.holder_id\s*[=!]="),
)

# 存量冻结(2026-11-08,S1.2 收编后 88 条;分类见模块注释)
_ALLOWLIST: dict[str, int] = {
# 存量冻结(2026-11-16 registry 重构后重扫,88 条;分类见模块注释 ——
#  AuthSession→AuthAccount 系同域改名,个人凭证数据类不变)
    'routers/access_tokens.py:.where(AuthAccount.owner_id == holder)': 1,
    'routers/activity.py:.where(Execution.owner_id == user.id)': 1,
    # UPC §11.2(2026-11-27):exec_config.use 面的属主语义 —— 个人配置
    # 仅本人可选;私有空间项目配置写/用面 = 属主(项目_access 三件套
    # 的对象级用例,谓词单源仍归 can_view_project/effective_permissions)
    'routers/exec_configs.py:if proj.owner_id != user.id:': 1,
    'services/exec_config.py:return proj.owner_id == user_id': 1,
    # 凭证治理阶段 2(2026-11-20)/架构一致性轮(2026-11-21):身份草稿的
    # 账户可见性 = 本人池 ∪ 场景项目池(pool_clause 单点;只决定「能否
    # 引用该账户」,不是权限闸放宽 —— 执行仍按 credentialSource 解析)。
    'services/auth_drafts.py:and_(AuthAccount.owner_id == owner_id,': 1,
    # 凭证治理阶段 2c(2026-11-20):双源检索的池谓词 —— pool_clause 单点
    # 收编(all 源 = or_ 个人池 ∪ 项目池;检索是独立口径,非权限闸放宽);
    # 旧 tt_counts 续行 .where(AuthAccount.owner_id == user.id) 同步换形删除
    'routers/auth_sessions.py:pool_clause = AuthAccount.owner_id == user.id': 1,
    'routers/auth_sessions.py:pool_clause = or_(AuthAccount.owner_id == user.id,': 1,
    # 0073:auth_sessions 的置默认/清除并轨 services/credential_store
    'routers/auth_sessions.py:AuthAccount.owner_id == user.id,': 1,
    'services/credential_store.py:AuthAccount.owner_id == account.owner_id': 1,
    'routers/auth_sessions.py:if a is None or a.owner_id != owner_id:': 1,
    'routers/constants.py:base = select(ConstantEntry).where(ConstantEntry.owner_id == user.id)': 1,
    'routers/constants.py:if entry is None or entry.owner_id != owner_id:': 1,
    # A 级批次(2026-11-18):summary 的 scope 变量(owner/project 二选一);
    # 3C(2026-11-29)起 owner 范围叠加 §13.2 读门(gate)—— 本人 KPI
    # 过滤仍是「范围」语义,行可见性由 execution_access 判
    'routers/executions.py:scope = and_(Execution.owner_id == user.id, gate)': 1,
    'routers/integration.py:"canManage": db_tpl.owner_id == current.id,': 1,
    'routers/integration.py:"mine": db_tpl.owner_id == current.id,': 1,
    # 0071 拆表:订阅读面收编 integration_runner.get_subscription 单点,
    # holder 等值比较只剩 holders 投影(模板属主徽标,终态)。
    'routers/integration.py:if has_capability(current, "ops.write") or db_tpl.owner_id == current.id:': 1,
    'routers/integration.py:if tpl.owner_id != user.id:': 1,
    'routers/integration.py:if tpl.token_id is None or tpl.owner_id != user.id:': 1,
    'routers/me.py:AuthAccount).where(AuthAccount.owner_id == user.id))).scalar_one())': 1,
    # A 级批次(2026-11-18):实例×凭证聚合端点的个人池计数(本人镜头)
    'routers/projects.py:.where(AuthAccount.owner_id == user.id,': 1,
    # UPC M1(§4/§6):私有空间治理 = 所有者关系(owner_id)判定 —— private
    # 不落成员行,所有者即治理者,与对象属主单判同类终态(delete/管理闸/
    # canManage/canWrite 徽标);个人默认空间处置是个人数据终态
    'routers/projects.py:if project.owner_id != user.id:': 1,
    'routers/projects.py:return proj.owner_id == user.id': 2,
    # DP-04(2026-12-02):私有空间 Carry 值层 —— 私有无成员行,所有者即治理
    # 者;写面属主闸(非属主 404 不泄露)与读面「我的私有空间」容器属主
    # 筛选,与上方 projects.py 私有空间治理同类终态
    'routers/carry.py:if proj.owner_id != user.id:': 1,
    'services/carry_store.py:Project.owner_id == user.id))).scalars().all()': 1,
    'routers/me.py:ComposerScenario.owner_id == user.id,': 1,
    'routers/me.py:Execution.owner_id == user.id,': 2,
    'routers/me.py:IntegrationSubscription.holder_id == user.id))': 1,
    'routers/me.py:IntegrationSubscription.holder_id == user.id))).scalar_one())': 1,
    'routers/scenarios.py:.where(Execution.owner_id == user.id,': 1,
    'routers/scenarios.py:if row.owner_id is not None and row.owner_id != user.id:': 1,
    'routers/scenarios.py:if su.owner_id is not None and su.owner_id != user.id:': 1,
    'routers/scenarios.py:own = row.owner_id == user.id': 1,
    'routers/scenarios.py:readable = [r for r in readable if r.owner_id == user.id]': 1,
    'routers/suites.py:Execution.owner_id == runner_id,': 1,
    # UPC M2:普通/公共项目内容的创建人位(access 投影提示,实际写权
    # 仍由表 B 把关)
    'routers/suites.py:elif suite.owner_id == user.id:': 1,
    'routers/suites.py:Execution.owner_id == user.id,': 2,
    'routers/suites.py:clauses = [Suite.owner_id == user.id]   # 镜头(含我维护的公共副本)': 1,
    'routers/suites.py:if copy.owner_id != user.id:': 1,
    'routers/suites.py:if ex.owner_id != user.id:': 1,
    'routers/users.py:.where(ComposerScenario.owner_id == user_id)': 3,
    'routers/users.py:IntegrationSubscription.holder_id != user_id))).scalars().all()': 1,
    'routers/users.py:IntegrationTask.owner_id == user_id))).scalars().all()': 1,
    'routers/users.py:IntegrationTask.owner_id == user_id,': 3,
    'routers/users.py:ReportDefinitionRow.owner_id == user_id)': 2,
    'routers/users.py:ReportDefinitionRow.owner_id == user_id,': 1,
    'routers/users.py:Suite.owner_id == user_id,': 1,
    'routers/users.py:sa_delete(AuthAccount).where(AuthAccount.owner_id == user_id))': 1,
    'routers/users.py:sa_delete(ConstantEntry).where(ConstantEntry.owner_id == user_id))': 1,
    'routers/users.py:sa_update(Execution).where(Execution.owner_id == user_id)': 1,
    'routers/users.py:sa_update(Suite).where(Suite.owner_id == user_id)': 1,
    'routers/users.py:select(Execution).where(Execution.owner_id == user_id)': 1,
    'routers/users.py:select(Suite.id).where(Suite.owner_id == user_id))).scalars())': 1,
    'services/access_token.py:IntegrationSubscription.holder_id == tpl.owner_id))).scalar()': 1,
    'services/adaptation_service.py:(refs_own if su.owner_id == owner_id': 1,
    'services/adaptation_service.py:ComposerScenario.owner_id == owner_id': 1,
    'services/adaptation_service.py:stmt = stmt.where(ComposerScenario.owner_id == user_id)': 1,
    'services/auth_references.py:if r.owner_id == user.id and (r.kinds & COUNTED_KINDS))': 1,
    # A 级批次(2026-11-18):streaks 泛化 owner/project 二选一,原
    # .where(Execution.owner_id == owner_id) 行形收进 scope
    'services/execution_store.py:scope = (Execution.owner_id == owner_id if owner_id is not None': 1,
    # 01-03 §4.1(2026-11-24):owner 实例的成员复核分支选择(同上方
    # ``_token`` 复核的「属主实例」面,终态类);移除联动的持有订阅
    # 检索(个人数据查询,同 get_subscription 单点)。
    'services/maintenance_transfer.py:IntegrationSubscription.holder_id == old_owner_id))': 1,
    'services/project_promotion.py:elif scen.owner_id == src.owner_id:': 1,
    'services/project_promotion.py:if row.owner_id != applicant_id:': 2,
    # C1 切片2(2026-11-23):clientRef 幂等条件(预查/回查两处同款)去重进
    # _dup_client_ref_id —— 单一实现在此保留白名单(等值比较 = 幂等身份
    # 维度与 0056 部分唯一索引同拍,非属主可见性判定)。
    'services/run_dispatcher.py:& (Execution.owner_id == user_id))': 1,
    'services/run_prepare.py:return DBAuthAccount.owner_id == owner_id': 1,
    'services/scenario_query.py:return ComposerScenario.owner_id == user.id': 1,
    # UPC M2 scope=private:「我的场景」= 我拥有的私有空间容器内容
    # (容器属主等值,非场景属主可见性判定)
    'services/scenario_query.py:_P.owner_id == user.id))': 1,
    'services/scenario_store.py:ComposerScenario.owner_id == owner_id))': 1,
    'services/scenario_store.py:ComposerScenario.owner_id == user.id': 1,
    'services/scenario_store.py:cross_owner = src.owner_id != new_owner_id': 1,
    'services/share_ref_retire.py:ComposerScenario.owner_id == owner_id,': 1,
    'services/share_ref_retire.py:Suite.owner_id == owner_id,': 1,
    'services/webhook_outbox.py:if sub.holder_id != tpl.owner_id:': 1,
    'services/integration_runner.py:and (sub.holder_id != user_id': 1,
    'services/integration_runner.py:IntegrationSubscription.holder_id == holder_id))).scalar()': 1,
    'services/integration_runner.py:mine = next((s for s in subs if s.holder_id == new_holder), None)': 1,
    'services/integration_runner.py:reg = next((s for s in subs if s.holder_id == old_holder), None)': 1,
    'services/integration_runner.py:if row_dict and sub.holder_id != scen.owner_id:': 1,
    # AC-50(2026-11-27):公共模板无订阅面 —— 成员门私有/公共两分支
    # 同形(仅属主);订阅闸拒非属主直订
    'services/integration_runner.py:_member_ok = sub.holder_id == tpl.owner_id': 1,
    'services/integration_runner.py:if _token is not None and sub.holder_id == tpl.owner_id:': 1,
    'services/integration_runner.py:IntegrationSubscription.holder_id == user_id,': 1,
    'services/integration_runner.py:IntegrationSubscription.holder_id != tpl.owner_id,': 2,
    # ── UPC M3 3B(2026-11-29):run_instance 的解析闸移植进
    # integration_dispatch(同一批判定的同形拷贝,白名单随迁)──────
    'services/integration_dispatch.py:_member_ok = sub.holder_id == tpl.owner_id': 1,
    'services/integration_dispatch.py:if _token is not None and sub.holder_id == tpl.owner_id:': 1,
    'services/integration_dispatch.py:if row_dict and sub.holder_id != scen.owner_id:': 1,
    # rerun 分流按当前持有人取订阅(与 get_subscription 同域的持有者筛选)
    'routers/executions.py:IntegrationSubscription.holder_id == user.id))).scalar_one_or_none()': 1,
    # ── UPC M2:用户处置面(按**被删用户**选资产集合 —— 属主域筛选,
    # 非权限判定)+ 执行闸的持有者=属主形(§4.1 成员复核分支)────────
    'routers/users.py:.where(ComposerScenario.owner_id == user_id)': 1,
    'routers/users.py:ComposerScenario.owner_id == user_id,': 2,
    'routers/users.py:IntegrationSubscription.holder_id == user_id))': 4,
    'routers/users.py:ReportDefinitionRow.owner_id == user_id,': 4,
    'routers/users.py:Suite.owner_id == user_id,': 5,
    'routers/users.py:_Proj.kind == "private", _Proj.owner_id == user_id))).scalars())': 1,
    'routers/users.py:sa_update(Suite).where(Suite.owner_id == user_id)': 2,
    # 0076 项目删除管线:默认私有空间接替者选取(§4 同主私有空间扫描,
    # 先原子切换默认项 —— 与 project_space.get_default_private_project
    # 同语义的候选查询,非授权判定放宽)
    'services/project_disposal.py:Project.owner_id == proj.owner_id,': 1,
    # 切片 7 组合诊断:本人池账户装载信号(§8.3 ref 解析;聚合布尔,
    # 零明文零授权放宽 —— 查自己的账户行,非属主判定)
    'services/account_combo.py:AuthAccount.owner_id == viewer_id,': 1,
}


def _scan() -> Counter:
    hits: Counter = Counter()
    for sub in ("routers", "services"):
        for py in sorted((_APP / sub).rglob("*.py")):
            if py.name in ("_ownership.py", "zone.py", "project_access.py",
                           "project_space.py", "execution_access.py"):
                continue
            for line in py.read_text(encoding="utf-8").splitlines():
                if any(rx.search(line) for rx in SHAPES):
                    hits[
                        f"{py.relative_to(_APP).as_posix()}:{line.strip()}"
                    ] += 1
    return hits


def test_no_new_owner_comparisons():
    """增量禁止:白名单之外的属主等值比较(或计数上涨)即失败。"""
    current = _scan()
    unknown = {k: v for k, v in current.items() if v != _ALLOWLIST.get(k)}
    assert not unknown, (
        "属主等值比较新增/计数变化(应走 can()/zone_read_clause,或归类"
        "进白名单):\n  " + "\n  ".join(f"{k}: {v}" for k, v in sorted(unknown.items())))


def test_allowlist_has_no_stale_entries():
    """白名单不腐化:收编后忘删(或计数下降)的条目同样失败。"""
    current = _scan()
    stale = {k: v for k, v in _ALLOWLIST.items() if current.get(k, 0) != v}
    assert not stale, (
        "白名单条目已不存在或计数下降(收编后请同步删除):\n  "
        + "\n  ".join(f"{k}: {v}" for k, v in sorted(stale.items())))
