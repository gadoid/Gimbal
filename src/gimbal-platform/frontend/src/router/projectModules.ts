/**
 * projectModules.ts — 项目七模块 registry(UPC M4 切片 11;计划表
 * 「11 · ProjectLayout」模块表,设计依据冻结设计 §10 Resource Module
 * Registry)。
 *
 * 纯数据模块:不 import 组件/仓库 —— 路由守卫(synchronous)与
 * ProjectLayout(带 context)两侧共用同一张表,模块集合只有这一份。
 *
 * 可见性判定 = **容器能力**,不散落 kind 判断(§10:页面和操作由能力
 * 与权限渲染):入参是 ProjectContext.capabilities(§7 矩阵按 kind 的
 * 投影,None 已序列化为 False),即同一张表对三类空间自动成立:
 *  - scenarios/suites:场景/套件能力(三 kind 全开);
 *  - exec-configs:执行配置中心(改造计划 S06,2026-12-30 起账户组合并入)——
 *    可见 = 各页签能力的并集(项目 ExecConfig / 项目 Carry / 项目凭证池 /
 *    账户组合任一开启),页签各自受对应能力控制:仅有组合权限的项目落组合
 *    页签,组合可读但配置不可写的成员照样进得来;
 *  - integrations:integration_template(模板与订阅)、report_definition
 *    (报告定义)分别断言,任一开启即可见;执行入口另受 execution
 *    能力约束(组件内);
 *  - settings:项目默认环境、改名/归档/删除能力任一(public 全关 →
 *    不可见);
 *  - access:成员管理、项目边界 Token 能力任一(仅 normal)。
 */

/** ProjectContext.capabilities 的最小形状(registry 不 import API 层)。 */
export type ProjectCapabilities = Record<string, boolean>

export type ProjectModuleKey =
  | 'overview' | 'scenarios' | 'suites'
  | 'exec-configs' | 'integrations' | 'settings' | 'access'

export interface ProjectModuleDef {
  key: ProjectModuleKey
  /** 模块导航标签 */
  label: string
  /** 顶栏面包屑段文案(与导航标签同源注册;多数同 label,场景模块在面包屑
   *  语境用「场景库」) */
  crumbLabel: string
  /** 模块可见 = 这些容器能力任一开启(键 = ProjectContext.capabilities)。
   *  只在这里写这一份:visible 由它推出,无权说明也要报「缺的是哪些」。 */
  caps: readonly string[]
  /** 模块可见 = 容器能力任一开启(入参 = ProjectContext.capabilities) */
  visible: (caps: ProjectCapabilities) => boolean
  /** 列表型模块:ProjectLayout 根挂 .list-frame(固定工具条 → 滑轨列表体
   *  → 固定分页底栏,见 scenario-lib.css「列表页骨架」);未标记的模块
   *  (概览 / 执行配置 / 设置)保持整页滚动。 */
  frame?: true
}

const def = (
  key: ProjectModuleKey, label: string, crumbLabel: string,
  caps: readonly string[], frame?: true,
): ProjectModuleDef => ({
  key, label, crumbLabel, caps,
  // 没登记能力的模块(概览)恒可见
  visible: (c) => caps.length === 0 || caps.some((k) => c[k] === true),
  ...(frame ? { frame } : {}),
})

/** registry 顺序 = 「落首个可见模块」的兜底顺序(概览优先:V1.2 裸
 * 路径 / 切换器默认落概览,docs/project_view/项目概览设计方案-V1.2
 *  §1);可见性细则见文件头。overview 对三类空间恒可见(概览页只
 *  读,不依赖容器能力;空区块按能力降级)。
 *  账户组合原是独立模块(切片 13),改造计划 S06(2026-12-30)并入执行配置
 *  中心的页签 —— 旧模块段由守卫改写(见 LEGACY_MODULE_TO_TAB),不再登记。 */
export const PROJECT_MODULES: ProjectModuleDef[] = [
  def('overview', '概览', '概览', []),
  def('scenarios', '场景', '场景库', ['scenario'], true),
  def('suites', '场景集', '场景集', ['suite'], true),
  def('exec-configs', '执行配置中心', '执行配置中心',
    ['project_exec_config', 'project_carry', 'project_credential_pool', 'account_combo']),
  def('integrations', '集成任务', '集成任务', ['integration_template', 'report_definition'], true),
  def('settings', '项目设置', '项目设置', ['project_default_environment', 'project_lifecycle']),
  def('access', '成员与令牌', '成员与令牌', ['member_management', 'project_token'], true),
]

export function isModuleKey(k: string): k is ProjectModuleKey {
  return PROJECT_MODULES.some((m) => m.key === k)
}

/** 面包屑段文案(顶栏面包屑消费;未知 key 原样回显) */
export function moduleCrumbLabel(key: string): string {
  return PROJECT_MODULES.find((m) => m.key === key)?.crumbLabel ?? key
}

/** 单模块对该 context 是否可见(未知 key = false,调用方守卫已剥)。 */
export function moduleVisible(key: string, caps: ProjectCapabilities): boolean {
  return PROJECT_MODULES.some((m) => m.key === key && m.visible(caps))
}

/**
 * 执行入口开关(§7 执行/调度 + §13.1 生命周期):容器能力开 ∧ 项目
 * 活跃。归档起冻结新执行(后端各执行端点 409 ``project_not_active``),
 * 前端入口按同一投影收起 —— 场景/场景集/集成模块的「▶ 执行」统一走
 * 本判定,不散落;历史读面(执行历史)不受影响。
 */
export function executionEntryEnabled(
  caps: ProjectCapabilities, status: string | undefined,
): boolean {
  return caps['execution'] === true && status === 'active'
}

/** 首个可见模块(registry 顺序;overview 恒可见 = 裸路径默认落概览,
 *  兜底 scenarios 仅防御式保留)。 */
export function firstVisibleModule(caps: ProjectCapabilities): ProjectModuleKey {
  return (PROJECT_MODULES.find((m) => m.visible(caps))?.key ?? 'scenarios')
}

/** 模块路径(ProjectLayout 内导航与守卫重定向共用同一拼法)。 */
export function modulePath(projectId: number | string, key: ProjectModuleKey): string {
  return `/projects/${projectId}/${key}`
}

// ── 旧路由迁移(切片 11 模块表「旧路由 → 去向」)──────────────────
/**
 * 旧 `/projects/:id?tab=<key>` 深链 → 新模块路径。守卫同步处理
 * (计划:「重定向在守卫处理」);`tab` 保留 = 目标模块内页签仍用该键
 * (模块内页签使用 ?tab= query),`tab` 丢弃 = 目标模块无此页签。
 *
 *  - tasks → integrations(页签 tasks 收敛进集成模块,模块内页签同名);
 *  - members/promotions/tokens → access(模块内页签同名保留);
 *  - config → settings 并保留 `?tab=config` 作 legacy 标记 —— config 是
 *    唯一跨两模块的旧页签(Carry 部分归 exec-configs):ProjectLayout
 *    在 context 就绪后按能力修正 —— public(默认环境能力关、Carry 开)
 *    落到 exec-configs,私有/普通留在 settings 并清掉标记。
 */
export const LEGACY_TAB_TO_MODULE: Record<string, { module: ProjectModuleKey; tab?: string }> = {
  scenarios: { module: 'scenarios' },
  suites: { module: 'suites' },
  tasks: { module: 'integrations', tab: 'tasks' },
  members: { module: 'access', tab: 'members' },
  promotions: { module: 'access', tab: 'promotions' },
  tokens: { module: 'access', tab: 'tokens' },
  config: { module: 'settings', tab: 'config' },
}

/** 守卫用:旧 tab 键 → 模块目标;null = 非旧键(不含 tab 或未知键,
 *  未知键不猜,交给 Layout 落首个可见模块)。 */
export function legacyTabTarget(
  tab: string,
): { module: ProjectModuleKey; tab?: string } | null {
  if (!tab) return null
  return LEGACY_TAB_TO_MODULE[tab] ?? null
}

// ── 旧模块段 → 配置中心页签(改造计划 S06;页面稿 §2「保留旧链接」)────
/**
 * 账户组合并入执行配置中心后,旧模块段 `account-combos` 由守卫改写到
 * `exec-configs?tab=combos`:项目不变、其余 query(筛选 / 选中项)原样带走;
 * 目标页签在该项目不可见时(没有账户组合能力)由模块落首个可见页签。
 */
export const LEGACY_MODULE_TO_TAB: Record<string, { module: ProjectModuleKey; tab: string }> = {
  'account-combos': { module: 'exec-configs', tab: 'combos' },
}

/** 守卫用:旧模块段 → 模块 + 页签;null = 不是旧模块段。 */
export function legacyModuleTarget(
  moduleParam: string,
): { module: ProjectModuleKey; tab: string } | null {
  return LEGACY_MODULE_TO_TAB[moduleParam] ?? null
}

/** 配置中心「账户组合」页签的可见性(账户组合能力;Public 关闭)。工作台的
 *  组合卡、共用编辑器的「编辑共享组合 ↗」按它判 —— 模块本身不再按它判。 */
export function accountComboTabVisible(caps: ProjectCapabilities): boolean {
  return caps['account_combo'] === true
}

/** 配置中心某个页签的站内路径(`?tab=`;链接用,守卫不改写它)。 */
export function configCenterTabPath(projectId: number | string, tab: string): string {
  return `${modulePath(projectId, 'exec-configs')}?tab=${tab}`
}
