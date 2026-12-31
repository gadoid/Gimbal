"""grep 守卫(authz M2a S1.2):routers / services / core / schemas / models
的属主等值比较形状冻结。

与角色字面量守卫(test_grep_guard_role_literals)同构的双断言:白名单
之外新增(或计数上涨)即红;白名单条目失效/计数下降也红(收编后忘删)。
条目锚定「路径:行内容:出现次数」—— 不含行号,无关编辑不挪条目。

形状三种:``.owner_id`` / ``.holder_id`` 等值比较、``ensure_owner(``
调用。S1.2 已收编场景 / suite / 数据集 / 运行方案 / 报告定义的写闸与
列表读面到 ``can()`` / ``zone_read_clause``;冻结的存量按类:

* 个人数据(终态):凭证会话 / 常量池 / 执行台账 / 集成订阅(holder)
  / 环境注册表行 —— 本来只属于个人的对象,等值比较即终态;
* 工具与镜头(终态):重名消解、cross_owner 脱敏判定、scope=mine
  浏览镜头、展示徽标(own/mine)、本人 KPI 过滤;
* 通知 / 审计分支(终态):越属主下架才通知/入审计的分支,非权限闸;
* 删用户处置(cat3,终态):users.py 处置段;
* 待收编(非终态,随切片删行):integration 模板闸(S1.7)、shares
  引用面(S7 退役)、suites 同属主成员约束(S1.5 换同区触发器)。

豁免:``_ownership.py``(表 B / 谓词求值单点)、``zone.py``
(zone_read_clause / apply_* 三区谓词单点)、``project_access.py``
(UPC M1 项目可见性/关系解析单点 —— AC-51 同源谓词的家)、
``execution_access.py``(3C §13.2 执行历史读权单点)。全部待收编行删空即终点。

9.2②(实现评审 2026-12-04,附 E.5「守卫」行):前三种是逐行正则;其中
两种等值形状只认「``.owner_id`` / ``.holder_id`` 在运算符左侧」。
``routers/adaptations.py`` 的 submit-suite 路由曾把属主判定写成
``user.id != suite.owner_id``,注释自述「值在前 …… grep 守卫冻结 .owner_id
在前的等值比较形状」,就此躲过冻结 —— ``x == owner_id`` 与
``owner_id == x`` 是同一个判定,守卫须等价看待。

形状第四种 **操作数反写**(对代码 AST 求值):等值比较两侧恰有一侧是
属主表达式(``.owner_id`` / ``.holder_id`` 属性,或
``getattr(x, "owner_id", …)``)。属主表达式在右即反写;在左的 getattr
形态正则同样看不见 —— 不论左右一并求值,口径对称。同一行最多计一次 ——
前三种优先,第四种只补正则看不见的行;跨行比较从起始行起算,注释与
文档串里的示例不算。

扫描范围(9.2③):``routers`` / ``services`` 加 ``core`` / ``schemas`` /
``models``,第 1 期(授权体系实现方案)起加 ``authz`` —— 表 C 的 ``o``
谓词复用 ``is_row_owner_id``,不在包内另写比较,故不设豁免。守卫自检:
反写形状配「命中 / 不命中」样例,样例是本文件里的字符串,不落在被扫目录。
"""
from __future__ import annotations
import pytest  # noqa: E402

import ast
import re
from collections import Counter
from pathlib import Path

_APP = Path(__file__).resolve().parents[1] / "app"

# 9.2③: 扫描范围由 routers / services 扩到 core / schemas / models;授权
# 体系第 1 期加 authz(表 C 求值器,属主比较复用 _ownership 的单点)。范围外
# 显式登记:auth(被测系统的登录认证器,无判权代码)、policies(能力矩阵
# 单源)、main.py(装配)—— app/ 下新增顶层包时范围自检会红,须显式归类
_SCAN_DIRS = ("routers", "services", "core", "schemas", "models", "authz")
_OUT_OF_SCOPE = ("auth", "policies", "main.py")

SHAPES = (
    re.compile(r"\.owner_id\s*[=!]="),
    re.compile(r"\bensure_owner\("),
    re.compile(r"\.holder_id\s*[=!]="),
)

# 9.2②: 第四种形状「操作数反写」,对代码(AST)求值 ─────────────────────
_OWNER_ATTRS = ("owner_id", "holder_id")


def _is_owner_expr(node: ast.AST) -> bool:
    """属主表达式:x.owner_id / x.holder_id 属性,或 getattr(x, "owner_id", …)。"""
    if isinstance(node, ast.Attribute):
        return node.attr in _OWNER_ATTRS
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "getattr" and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value in _OWNER_ATTRS)


def _owner_compare_lines(tree: ast.AST) -> set[int]:
    """等值比较两侧恰有一侧是属主表达式的行号(属主表达式在右 = 反写;
    两侧都是或都不是的不算 —— 在左的属性形态由前三种正则计数)。"""
    out: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        sides = [node.left] + node.comparators
        for i, op in enumerate(node.ops):
            if (isinstance(op, (ast.Eq, ast.NotEq))
                    and _is_owner_expr(sides[i])
                    != _is_owner_expr(sides[i + 1])):
                out.add(node.lineno)
    return out


def _scan_text(source: str, rel: str) -> Counter:
    """一段源码的命中(键 = 路径:行内容;同一行最多计一次,前三种正则
    优先,第四种只补正则看不见的行)。自检样例也走这里。"""
    lines = source.splitlines()
    ast_lines = _owner_compare_lines(ast.parse(source, filename=rel))
    hits: Counter = Counter()
    for i, line in enumerate(lines, 1):
        if any(rx.search(line) for rx in SHAPES) or i in ast_lines:
            hits[f"{rel}:{line.strip()}"] += 1
    return hits

# 存量冻结(2026-11-08,S1.2 收编后 88 条;分类见模块注释)
_ALLOWLIST: dict[str, int] = {
# 存量冻结(2026-11-16 registry 重构后重扫,88 条;分类见模块注释 ——
#  AuthSession→AuthAccount 系同域改名,个人凭证数据类不变)
    'routers/access_tokens.py:.where(AuthAccount.owner_id == holder)': 1,
    # 动线评审高#2(台账 §3.208):角色影响预览点名「该成员名下将暂停的
    # idle 订阅」—— holder_id 是订阅持有人维度,不是对象属主判定;集合
    # 与写侧 pause_subscriptions_of_deactivated 同一谓词,预览只读
    'routers/projects.py:IntegrationSubscription.holder_id == member_user_id,': 1,
    'routers/activity.py:.where(Execution.owner_id == user.id)': 1,
    # UPC §11.2(2026-11-27):exec_config.use 面的属主语义 —— 私有空间项目
    # 配置写/用面 = 属主(项目_access 三件套的对象级用例,谓词单源仍归
    # can_view_project/effective_permissions;路由里那一处随授权体系切片
    # 1c 收编进统一门,表 C 的 o 谓词复用 _ownership.is_row_owner_id)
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
    # 不落成员行,所有者即治理者,与对象属主单判同类终态;个人默认空间处置
    # 是个人数据终态。(管理闸里的那一处随授权体系切片 1b 收编:表 C 的 o
    # 谓词复用 _ownership.is_row_owner_id;canManage / canWrite 徽标的两处
    # 随切片 1g 退役 —— 投影改读表 C,路由里不再写比较)
    # DP-04(2026-12-02):私有空间 Carry 值层 —— 私有无成员行,所有者即治理
    # 者;读面「我的私有空间」容器属主筛选,与上方 projects.py 私有空间治理
    # 同类终态。(写面属主闸 routers/carry.py:_resolve_scope 的那一处随授权
    # 体系切片 1e 收编:Carry 批的资格读表 C 的 o 谓词)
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
    # (UPC M2 的创建人位 —— 套件详情 access 投影 —— 随授权体系切片 1g
    # 退役:入口显隐读行级能力位,实际写权由表 B 把关)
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
    # AC-50(2026-11-27):公共模板无订阅面 —— 订阅闸拒非属主直订
    'services/integration_runner.py:IntegrationSubscription.holder_id == user_id,': 1,
    'services/integration_runner.py:IntegrationSubscription.holder_id != tpl.owner_id,': 2,
    # ── UPC M3 3B(2026-11-29):解析闸自 run_instance 移植进
    # integration_dispatch;S13 清理(2026-12-05)删掉旧实现后这里是
    # 唯一一份(白名单随之只剩这一份)──────────────────────────────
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
    # 实现评审 9.2②(2026-12-05):操作数反写形状与 core/ 目录纳入扫描后
    # 的存量,四处不改写 —— core.deps 一处是执行台账的发起人判定(执行属主
    # 语义;不让 core 反向依赖 routers._ownership;取消面的那一处随授权体系
    # 切片 1g-③ 退役,发起人判定归 services/execution_access);users.py 一处
    # 是删用户处置的 SET NULL(按属主批量置空,不是主体判定);run_precheck
    # 一处比的是执行人 id 与场景属主 id 两个标量
    'core/deps.py:if ex is None or ex.owner_id != user.id:': 1,
    'routers/users.py:sa_update(Environment).where(Environment.owner_id == user_id)': 1,
    'routers/run_precheck.py:or executor_id == scen_row.owner_id):': 1,
    # 第三轮评审 P1-02(2026-12-26):批量换绑的目标账户声明校验 —— 声明
    # toSource=personal 的账户须在发起人自己的个人池里(与 run_prepare 的
    # _pool_clause 同一对池坐标:个人池 = 发起人)。它定的是「在哪个池里
    # 重演逐条取用」,不是权限闸:换绑面本就是 ops.write 的全局资源写,
    # 目标是哪个账户、在谁的池里都不放宽也不收窄这个能力
    'services/service_aliases.py:if acc.project_id is not None or acc.owner_id != owner_id:': 1,
}


def _scan() -> Counter:
    hits: Counter = Counter()
    # 9.2③: 扫描范围见 _SCAN_DIRS(core / schemas / models 一并求值)
    for sub in _SCAN_DIRS:
        for py in sorted((_APP / sub).rglob("*.py")):
            if py.name in ("_ownership.py", "zone.py", "project_access.py",
                           "project_space.py", "execution_access.py"):
                continue
            hits.update(_scan_text(py.read_text(encoding="utf-8"),
                                   py.relative_to(_APP).as_posix()))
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


# 9.2②: 守卫自检 —— 反写形状的「命中 / 不命中」样例。样例只是本文件里的
# 字符串,不落在被扫目录 ────────────────────────────────────────────────
def _if(cond: str) -> str:
    """样例只关心比较本身:把条件补成可解析的 if 语句。"""
    return f"if {cond}:\n    pass"


_HIT_SAMPLES = (
    # routers/adaptations.py submit-suite 的原形:值在前
    _if('user.id != suite.owner_id'),
    _if('user.id == tpl.owner_id'),
    _if('to_user.id == row.owner_id'),
    _if('executor_id == scen_row.owner_id'),
    # SQLAlchemy 列在左、属主列在右
    'q = select(User.id).where(User.id == Suite.owner_id)',
    # 投影字段(非权限闸,但同属冻结形状 —— 归类进白名单须先被看见)
    'd = {"mine": user.id == row.owner_id}',
    # getattr 取值:在右是反写,在左正则同样看不见 —— 不论左右
    _if('uid == getattr(row, "owner_id", None)'),
    _if('sub.user_id != getattr(t, "holder_id", None)'),
    'ok = getattr(row, "owner_id", None) == uid',
    # 跨行:逐行正则看不到,比较从起始行起算
    'if (ok\n        and user.id != row.owner_id):\n    pass',
)
_MISS_SAMPLES = (
    _if('row.owner_id is None'),
    _if('user.id != row.created_by'),
    _if('user.id == row.project_id'),
    'x = suite.owner_id',
    # 注释与文档串里的示例:反写形状对代码求值,不对注释求值
    '# if user.id != row.owner_id:',
    '"""recipient: to_user.id == row.owner_id"""',
)


@pytest.mark.parametrize("sample", _HIT_SAMPLES)
def test_self_check_reversed_shape_hits(sample: str):
    """自检 · 命中:反写的属主等值比较必须被冻结 —— 并证明是反写形状
    抓到的(前三种正则对同一段样例静默)。"""
    lines = sample.splitlines()
    assert not any(rx.search(line) for line in lines for rx in SHAPES), sample
    hits = _scan_text(sample, "<sample>.py")
    # 命中行 = 比较的起始行
    lineno = min(_owner_compare_lines(ast.parse(sample)))
    assert hits == Counter({f"<sample>.py:{lines[lineno - 1].strip()}": 1})


@pytest.mark.parametrize("sample", _MISS_SAMPLES)
def test_self_check_reversed_shape_ignores(sample: str):
    """自检 · 不命中:非属主等值比较、只取值不比较、注释与文档串里的示例。"""
    assert _scan_text(sample, "<sample>.py") == Counter()


def test_self_check_line_counted_once():
    """自检 · 计数口径不变:两侧都是属主表达式、或同一行既有正写又有反写,
    一行只计一次(前三种优先)—— 既有白名单的计数不因新形状漂移。"""
    for sample in (_if('sub.holder_id != scen.owner_id'),
                   _if('a.owner_id == b and user.id != c.owner_id')):
        hits = _scan_text(sample, "<sample>.py")
        assert sum(hits.values()) == 1, (sample, hits)


def test_scan_scope_covers_every_app_package():
    """范围自检(9.2③):app/ 下每个顶层包与模块要么在扫描范围内,要么
    显式登记为范围外 —— 新增顶层包(如第 1 期的 app/authz/)不得静默
    逃过守卫。"""
    top = {p.name for p in _APP.iterdir()
           if p.name not in ("__pycache__", "__init__.py")
           and (p.is_dir() or p.suffix == ".py")}
    declared = set(_SCAN_DIRS) | set(_OUT_OF_SCOPE)
    assert top == declared, (
        "扫描范围与 app/ 顶层内容不一致(新增包请归类进 _SCAN_DIRS 或 "
        f"_OUT_OF_SCOPE):未归类 {sorted(top - declared)},"
        f" 已登记但不存在 {sorted(declared - top)}")
