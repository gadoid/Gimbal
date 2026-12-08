"""UPC-04 能力与治理策略注册表(v2.10 §7)—— 本期唯一规范性矩阵。

能力表示容器允许什么(L1/L2 结构与功能之外的 L3 治理开关);权限
表示主体能做什么(§6);资源约束表示当前对象能否做。三者分别求值
(§7),策略集中注册、默认拒绝,不引入动态策略引擎。

* 开 ≠ 主体已授权 —— API 层仍须按 §6 矩阵鉴权;
* 关必须在 API 层拒绝(关闭能力后 API 同样拒绝,AC-07/AC-26);
* ``None`` 表示领域关系不存在(不适用),区别于显式关闭;
* 未来开放能力须修改此矩阵及对应测试 —— 矩阵之外不存在第二套开关。

私有凭证池/令牌关闭是为了避免当前无必要的秘密命名空间扩张;私有
Carry、默认环境与项目 ExecConfig 保留(它们属于容器而非主体,可隔离
同一用户的多个空间,§7 说明)。
"""
from __future__ import annotations

from ..models.project import Project

# kind → 能力开关(True/False/None=不适用);行序与 §7 矩阵一致
CAPABILITY_MATRIX: dict[str, dict[str, bool | None]] = {
    # 场景、套件、报告、模板(public 侧经发布/维护权限,§6)
    "scenario":            {"private": True,  "public": True,  "normal": True},
    "suite":               {"private": True,  "public": True,  "normal": True},
    "report_definition":   {"private": True,  "public": True,  "normal": True},
    "integration_template": {"private": True,  "public": True,  "normal": True},
    # 账户组合(M2 落地资源;public 关闭)
    "account_combo":       {"private": True,  "public": False, "normal": True},
    # 项目 Carry(public = 公共基线继承源,§11.4)
    "project_carry":       {"private": True,  "public": True,  "normal": True},
    "project_default_environment": {"private": True, "public": False, "normal": True},
    "project_exec_config": {"private": True,  "public": False, "normal": True},
    # 秘密命名空间:凭证池与边界 Token 仅 normal(本期;§7 说明)
    "project_credential_pool": {"private": False, "public": False, "normal": True},
    "project_token":       {"private": False, "public": False, "normal": True},
    # 执行/调度:public 关闭(复制后执行,§6 不变量 7)
    "execution":           {"private": True,  "public": False, "normal": True},
    # 成员关系:仅 normal 存在(领域关系,不是开关 —— None = 不适用)
    "member_management":   {"private": None,  "public": None,  "normal": True},
    # 改名/归档/删除(public = 系统治理,禁止普通删除)
    "project_lifecycle":   {"private": True,  "public": None,  "normal": True},
}


def capability_enabled(kind: str, capability: str) -> bool | None:
    """能力开关求值(集中注册、默认拒绝)。

    未登记的能力是编码错误(与 ``_ownership.roles_with`` 同口径,即刻
    KeyError,不静默拒绝)—— 未来开放能力 = 修矩阵 + 补测试。
    """
    row = CAPABILITY_MATRIX.get(capability)
    if row is None:
        raise KeyError(f"unknown capability: {capability!r}(§7 矩阵未登记)")
    if kind not in (Project.KIND_PRIVATE, Project.KIND_PUBLIC,
                    Project.KIND_NORMAL):
        raise KeyError(f"unknown project kind: {kind!r}")
    return row[kind]


def capabilities_of_kind(kind: str) -> dict[str, bool]:
    """ProjectContext.capabilities 的投影口径(§9):不适用(None)序列化
    为 False —— 前端只消费布尔;区别保留在矩阵里。"""
    return {cap: (row[kind] is True)
            for cap, row in CAPABILITY_MATRIX.items()}


# ── 对象行功能开关(§7 L3 治理策略在**对象行**上的投影)──────────────
# 行级能力位(DP-08 一期)= 这张类型开关 ∧ 表 B 授权谓词 ∧ 行状态
# (services/row_caps 单源求值)。它不是矩阵之外的第二套开关:每个功能
# 格都以 CAPABILITY_MATRIX 为上界 —— ``run`` 以该类 ``execution`` 为界,
# 其余以该类 ``scenario`` / ``suite`` 为界(跨表守卫 tests/test_row_caps.py)。
# public 列的 False 是产品裁定(公共项目 = 只读模板库 + 维护者 / Admin+
# 下架),比表 B 更窄;表 B 与其快照不因此改动。
# unpublish 的 normal 列为 True(授权体系 1d / D3:下架权 = 发布权):普通
# 项目的原件下架自己的公共副本,此前位恒假而端点对项目管理员放行
# (test_row_capabilities_consistency 登记过的「产品隐藏」),位与端点对齐。
# share 的 normal 列为 False:协作项目的内容随项目授权,不单独分享(要给谁
# 用就把 TA 加为项目成员);POST /shares 对协作项目的源同形拒绝。分享只在
# 私有空间成立。复制不分「到我的」与「在本项目」两位:源侧只看 copy,目标
# 侧由目标项目的创建门判(位 = copy,前端按目标项目的 content.create
# 列候选)。
# 对象类型 → 功能 → kind 开关;行序即 §7 勘误登记的顺序。
ROW_FEATURES: dict[str, dict[str, dict[str, bool]]] = {
    "scenario": {
        "edit":           {"private": True,  "public": False, "normal": True},
        "schemes":        {"private": True,  "public": False, "normal": True},
        "run":            {"private": True,  "public": False, "normal": True},
        "export":         {"private": True,  "public": True,  "normal": True},
        "exportByScheme": {"private": True,  "public": False, "normal": True},
        "copy":           {"private": True,  "public": True,  "normal": True},
        "share":          {"private": True,  "public": False, "normal": False},
        "promote":        {"private": True,  "public": False, "normal": False},
        "publish":        {"private": True,  "public": False, "normal": True},
        "unpublish":      {"private": True,  "public": True,  "normal": True},
        "transfer":       {"private": False, "public": True,  "normal": False},
        "delete":         {"private": True,  "public": False, "normal": True},
    },
    "suite": {
        "edit":       {"private": True,  "public": False, "normal": True},
        "run":        {"private": True,  "public": False, "normal": True},
        "copy":       {"private": True,  "public": True,  "normal": True},
        "share":      {"private": True,  "public": False, "normal": False},
        "promote":    {"private": True,  "public": False, "normal": False},
        "publish":    {"private": True,  "public": False, "normal": True},
        "unpublish":  {"private": True,  "public": True,  "normal": True},
        "transfer":   {"private": False, "public": True,  "normal": False},
        "delete":     {"private": True,  "public": False, "normal": True},
    },
    # 集成模板(授权体系切片 2b):逐位开关 —— 公共库是只读模板库,模板在那里
    # 不能直接执行 / 订阅,暂停与启动也没有对象;fork、转为平台模板、转移维护者
    # 只对公共模板成立。改 / 删 / 解绑三类容器都开,行上谁能不能做由表 B 判。
    # 退订在公共库另开一格(表 C integration.subscription.manage 公共库 = 行级,
    # 第 1 期出口裁定 5):公共模板不开调度,但建模板时给属主播的订阅行与历史
    # 遗留的订阅行都还在 —— 持有人退得掉,端点真删;位在同一条件下为真
    "integration_template": {
        "edit":        {"private": True,  "public": True,  "normal": True},
        "unbind":      {"private": True,  "public": True,  "normal": True},
        "delete":      {"private": True,  "public": True,  "normal": True},
        "run":         {"private": True,  "public": False, "normal": True},
        "subscribe":   {"private": True,  "public": False, "normal": True},
        "fork":        {"private": False, "public": True,  "normal": False},
        "platformize": {"private": False, "public": True,  "normal": False},
        "transfer":    {"private": False, "public": True,  "normal": False},
        "pause":       {"private": True,  "public": False, "normal": True},
        "unsubscribe": {"private": True,  "public": True,  "normal": True},
        "resume":      {"private": True,  "public": False, "normal": True},
    },
}

# 跨表守卫的界:功能格以哪一项 §7 能力为上界
ROW_FEATURE_BOUND: dict[str, str] = {
    "run": "execution",
}

# 整类随 §7 模块开关走的行类型(授权体系切片 2b):对象类型 → 能力名。这些类型
# 的每一位都随该模块在容器上的开关(``None`` 不适用按关闭算),没有逐位的
# 收窄,所以不在这里再抄一份逐位字典 —— 位名登记在 ``app.authz.row_rules``,
# 两边的类型集合由守卫对拍(tests/test_authz_row_rules)。
ROW_TYPE_SWITCH: dict[str, str] = {
    "project_token": "project_token",         # 仅普通项目
    # 加入项目申请 / 加入方式申请:成员关系只在普通项目存在
    "promotion": "member_management",
    "join_request": "member_management",
    # 三类项目配置行:凭证池仅普通项目;执行配置与账户组合在私有空间与普通项目
    "project_credential": "project_credential_pool",
    "exec_config": "project_exec_config",
    "account_combo": "account_combo",
    # 执行记录:私有空间与普通项目(执行 / 调度,公共库关闭)。无项目的执行
    # (个人域)没有容器,这一类开关对它不适用 —— 上界读表 C 的「无项目」列
    "execution": "execution",
}

#: 三类容器(与表 C 的格一一对应)
PROJECT_KINDS: tuple[str, ...] = (
    Project.KIND_PRIVATE, Project.KIND_PUBLIC, Project.KIND_NORMAL)


def row_feature_enabled(obj_type: str, feature: str, kind: str) -> bool:
    """对象行功能开关求值(集中注册、默认拒绝)。

    ``ROW_FEATURES`` 里的类型逐位登记开关:未登记的位是编码错误,即刻
    ``KeyError``。``ROW_TYPE_SWITCH`` 里的类型整类随模块开关:位是否登记
    由 ``app.authz.row_rules`` 把关,这里只答「该类型在这个容器开不开」。
    未登记的对象类型与未知的容器类型同样 ``KeyError``(与
    ``capability_enabled`` 同口径,不静默拒绝)。
    """
    if kind not in PROJECT_KINDS:
        raise KeyError(f"unknown project kind: {kind!r}")
    explicit = ROW_FEATURES.get(obj_type)
    if explicit is not None:
        switches = explicit.get(feature)
        if switches is None:
            raise KeyError(
                f"unknown row feature: {obj_type}.{feature}(ROW_FEATURES 未登记)")
        return switches[kind]
    capability = ROW_TYPE_SWITCH.get(obj_type)
    if capability is None:
        raise KeyError(f"unknown row object: {obj_type!r}(行类型未登记)")
    return CAPABILITY_MATRIX[capability][kind] is True
