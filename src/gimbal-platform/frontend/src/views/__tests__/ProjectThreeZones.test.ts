/**
 * ProjectThreeZones — 切片 14(三类空间)验收(计划表「14 · 三类空间」;
 * M4 唯一出口的 §7 腿,AC-18 组成件)。
 *
 * vitest 使用 **真实 router/store/组件**:@/router 全路由表(含守卫)、
 * 真实 pinia(ProjectContext 仓库 + 草稿仓库)、ProjectLayout 与七模块
 * 原组件;仅 API 传输层 mock。夹具先过运行时契约校验器
 * (generated/contractSchemas + validateContract,openapi.json 单源)
 * 再喂组件 —— 夹具漂移即红。
 *
 * 验收逐条(§7 能力矩阵逐位断言,含归档只读及删除错误态):
 *  - Private 非所有者不可见(context 404 not_found → 项目级失效错误态);
 *  - Private 所有者:执行 / 组合 / 项目 Carry / 默认环境 / 项目
 *    ExecConfig 入口全可见;无凭证池与边界 Token 入口(access 模块
 *    关闭);删除受默认空间保护;
 *  - Public:无执行 / 组合 / 凭证 Token / 项目 ExecConfig 入口;默认
 *    环境关闭;公共 Carry 可读;
 *  - Normal:admin / member / user 分别验证(开 ≠ 授权 —— access
 *    模块容器可见,页签按权限收;user 只读 + 执行);
 *  - 归档只读:capabilities 不变(模块导航仍在),effectivePermissions
 *    写域全落 False,执行入口收起(§13.1 归档冻结执行 —— 后端 409
 *    project_not_active 的前端投影,切片 14 统一判定
 *    executionEntryEnabled);
 *  - 删除错误态:409 project_not_empty 浮出、页面与项目原样(409 不是
 *    失效码);成功删除回项目列表。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import router from '@/router'
import * as projectsApi from '@/api/projects'
import * as composerApi from '@/api/scenario-composer'
import * as suitesApi from '@/api/suites'
import * as integrationApi from '@/api/integration'
import * as combosApi from '@/api/accountCombos'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { dialogState, acceptDialog } from '@/utils/confirmAction'
import { showError } from '@/utils/errorFallback'
import { toast } from '@/utils/toast'
import { assertContract } from '@/api/generated/validateContract'
import type { ProjectBehaviors, ProjectContext } from '@/api/projects'

// 真实 router/store/七模块原组件:首例导航现转整条模块图(单跑首例
// ≈0.7s,全量并发 fork 争抢时实测 3.6~4s+,5s 默认超时偶发击穿 ——
// 击穿后共享的真实 router 停在半途导航,后续用例连锁报 Invalid route
// component)。档位同 Auths.newSlot → 20s;只作用本文件(forks 池每
// 文件独立进程,不外溢)。
vi.setConfig({ testTimeout: 20000 })

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getProject: vi.fn().mockResolvedValue({
    id: 0, name: '', kind: 'normal', description: '', memberCount: 2,
    scenarioCount: 3, suiteCount: 2, taskCount: 1,
  }),
  getProjectContext: vi.fn(),
  createProject: vi.fn(),
  patchProject: vi.fn(),
  deleteProject: vi.fn(),
  archiveProject: vi.fn(),
  restoreProject: vi.fn(),
  getProjectSettings: vi.fn().mockResolvedValue(
    { projectId: 0, defaultEnvironmentId: null, defaultEnvironmentName: null }),
  patchProjectSettings: vi.fn().mockResolvedValue(
    { projectId: 0, defaultEnvironmentId: null, defaultEnvironmentName: null }),
  getSlotStatus: vi.fn().mockResolvedValue({ slots: [] }),
  getInstanceCredentialMatches: vi.fn().mockResolvedValue(
    { envId: null, instances: [] }),
  listMembers: vi.fn().mockResolvedValue([]),
  addMember: vi.fn(),
  patchMember: vi.fn(),
  removeMember: vi.fn(),
  getDefaultPrivateSpaceId: vi.fn().mockResolvedValue(55),
  getPublicProjectId: vi.fn().mockResolvedValue(1),
  listProjectBindings: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  listProjectScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  fetchScenarioFacets: vi.fn().mockResolvedValue(
    { modules: [], systems: [], tags: [], authors: [], priorities: [] }),
  fetchProjectScenarioFacets: vi.fn().mockResolvedValue(
    { modules: [], systems: [], tags: [], authors: [], priorities: [] }),
  listDataSets: vi.fn().mockResolvedValue([{ datasetId: 'd1' }]),
  runScenario: vi.fn().mockResolvedValue({ runId: 'r-1' }),
  executeProjectScenario: vi.fn().mockResolvedValue({ runId: 'r-px' }),
  copyProjectScenario: vi.fn(),
  starScenario: vi.fn().mockResolvedValue(undefined),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  listScenarioOptions: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 }),
  getScenario: vi.fn(),
  createRunScheme: vi.fn(),
  updateRunScheme: vi.fn(),
  deleteRunScheme: vi.fn(),
}))
vi.mock('@/api/scenario-filter-groups', () => ({
  listFilterGroups: vi.fn().mockResolvedValue([]),
  createFilterGroup: vi.fn(),
  deleteFilterGroup: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('@/api/suites', () => ({
  listSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  listProjectSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  createProjectSuite: vi.fn(),
  createSuite: vi.fn(),
  runSuite: vi.fn().mockResolvedValue({}),
  getSuite: vi.fn().mockResolvedValue({ members: [] }),
  forkPublicSuite: vi.fn(),
}))
vi.mock('@/api/integration', () => ({
  listIntegrationTasks: vi.fn().mockResolvedValue([]),
  listProjectIntegrationTasks: vi.fn().mockResolvedValue([]),
  getProjectIntegrationTask: vi.fn(),
  createIntegrationTask: vi.fn(),
  createProjectIntegrationTask: vi.fn(),
  runIntegrationTask: vi.fn().mockResolvedValue({ executionId: 606 }),
  deleteIntegrationTask: vi.fn(),
  pauseMySubscription: vi.fn(),
  resumeMySubscription: vi.fn(),
  patchIntegrationTask: vi.fn(),
  fetchScenarioPreview: vi.fn().mockResolvedValue({
    authAliases: [], missingCredentials: [], workingPreview: false,
  }),
  integrationErr: vi.fn((e: unknown) => (e as Error).message || '错误'),
  CHECK_TEXT: { pass: '检查通过', fail: '检查不通过', none: '无断言', unknown: '结论未知' },
}))
vi.mock('@/api/handoff', () => ({
  getRoster: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/execConfigs', () => ({
  listProjectExecConfigs: vi.fn().mockResolvedValue([]),
  createProjectExecConfig: vi.fn(),
  deleteProjectExecConfig: vi.fn(),
  setDefaultProjectExecConfig: vi.fn(),
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/carry', () => ({
  getDefaults: vi.fn().mockResolvedValue({}),
  getBindings: vi.fn().mockResolvedValue({}),
  getDrift: vi.fn().mockResolvedValue({ services: [], plateReachable: true }),
}))
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/services', () => ({
  listServices: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/executions', () => ({
  getExecutionsSummary: vi.fn().mockResolvedValue({
    windowDays: 7, totalExecutions: 4, totalRuns: 10, passedRuns: 9,
    failedRuns: 1, passRate: 0.9, avgDurationSec: 2, repeatFailureScenarios: 0,
    activeExecutions: 0, todayExecutions: 0,
  }),
  listExecutions: vi.fn().mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 }),
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/project-promotions', () => ({
  listPromotions: vi.fn().mockResolvedValue({ items: [] }),
  getPromotion: vi.fn(),
  approvePromotion: vi.fn(),
  rejectPromotion: vi.fn(),
  withdrawPromotion: vi.fn(),
}))
vi.mock('@/api/project_tokens', () => ({
  listProjectTokens: vi.fn().mockResolvedValue(
    { items: [], quota: { used: 0, limit: 0 } }),
  getProjectScopeCandidates: vi.fn().mockResolvedValue({ aliases: [], auths: [] }),
  createProjectToken: vi.fn(),
}))
vi.mock('@/api/project_credentials', () => ({
  listProjectCredentials: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/accountCombos', () => ({
  listAccountCombos: vi.fn().mockResolvedValue([]),
  createAccountCombo: vi.fn(),
  getAccountCombo: vi.fn(),
  updateAccountCombo: vi.fn(),
  setDefaultAccountCombo: vi.fn(),
  deleteAccountCombo: vi.fn(),
  probeComboContext: vi.fn(),
  getComboDiagnosis: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

// ── §7 能力矩阵(冻结设计唯一规范性矩阵;None 序列化为 False)────────
const MATRIX = {
  private: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: true, project_carry: true,
    project_default_environment: true, project_exec_config: true,
    project_credential_pool: false, project_token: false, execution: true,
    member_management: false, project_lifecycle: true,
  },
  public: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: false, project_carry: true,
    project_default_environment: false, project_exec_config: false,
    project_credential_pool: false, project_token: false, execution: false,
    member_management: false, project_lifecycle: false,
  },
  normal: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: true, project_carry: true,
    project_default_environment: true, project_exec_config: true,
    project_credential_pool: true, project_token: true, execution: true,
    member_management: true, project_lifecycle: true,
  },
} as const

type Kind = keyof typeof MATRIX

/**
 * effectivePermissions(§6 授权矩阵的项目级投影;与后端表 C
 * app/authz/behaviors.py 的项目级投影同口径 —— 授权体系切片 1g 起键名即表 C
 * 的键):role = private:owner / public:reader / normal:admin|member|user;
 * status ≠ active 时扩张档全关;normal delete = 平台 ops(opts.isOps)。
 * 默认空间不可删是端点的资源约束(409),不进权限位 —— 界面自己看 isDefault。
 */
function permsFor(
  kind: Kind, role: string, status = 'active',
  opts: { isDefault?: boolean; isOps?: boolean } = {},
): ProjectBehaviors {
  const active = status === 'active'
  const p: ProjectBehaviors = {
    'project.read': false, 'project.update': false, 'project.delete': false,
    'member.read': false, 'member.manage': false, 'execute': false,
    'content.create': false, 'content.write': false, 'credential.manage': false,
    'token.manage': false, 'public.govern': false,
  }
  if (kind === 'private' && role === 'owner') {
    p['project.read'] = true
    p['project.update'] = active
    p['project.delete'] = status !== 'deleting' && status !== 'delete_failed'
    p['execute'] = active
    p['content.create'] = active
    p['content.write'] = active
    p['carry.read'] = true
    p['carry.write'] = active
    p['carry.batch.manage'] = active
    p['exec_config.manage'] = active
  } else if (kind === 'public') {
    // 公共读者:全员基线两位(可读 + 公共 Carry 只读);ops 治理另叠加
    // public.govern(本片不展开)
    p['project.read'] = true
    p['carry.read'] = true
  } else if (role === 'admin') {
    p['project.read'] = true
    p['project.update'] = active
    p['project.delete'] = opts.isOps === true
    p['member.read'] = true
    p['member.manage'] = active
    p['execute'] = active
    p['content.create'] = active
    p['content.write'] = active
    p['credential.manage'] = active
    p['token.manage'] = active
  } else if (role === 'member') {
    p['project.read'] = true
    p['member.read'] = true
    p['execute'] = active
    p['content.create'] = active
    p['content.write'] = active
  } else if (role === 'user') {
    // M2b Q1 项目用户:只读 + 执行;成员列表对全体成员开放(member.read)
    p['project.read'] = true
    p['member.read'] = true
    p['execute'] = active
  }
  return p
}

/** context 夹具(先过运行时契约校验器,再作 ProjectContext 供料)。 */
function ctxOf(
  id: number, kind: Kind, role: string,
  opts: { status?: string; isDefault?: boolean; isOps?: boolean; name?: string } = {},
): ProjectContext {
  const status = opts.status ?? 'active'
  const ctx: ProjectContext = {
    id, uid: `pc-${id}`, kind, name: opts.name ?? '我的项目',
    isDefault: opts.isDefault ?? false, status,
    effectivePermissions: permsFor(kind, role, status, opts),
    capabilities: { ...MATRIX[kind] },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    // 新入口在本项目的开放状态(改造计划 S15;缺省关 = 后端三张清单的部署缺省)
    entries: { contractV2: false, schemeBatch: false, schemeEdit: true },
  }
  assertContract('ProjectContextOut', ctx)
  return ctx
}

// ── 模块内容夹具(与 Projects.test 同形)───────────────────────────
const SCEN = {
  meta: {
    scenarioId: 'sc-1', name: '订单创建', description: '下单主链路',
    module: '订单', priority: 1, author: 'alice', owner: 'alice',
    tags: [] as string[], system: ['fin'], updateTime: '2026-11-01T10:00:00Z',
  },
  dataSetCount: 1, schemeCount: 0, stepCount: 3, varCount: 0,
  tags: ['回归'], starred: false, visibility: 'private' as const, projectId: 7,
}
/** 行级能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表):行菜单与
 *  方案展开只消费后端下发的能力位,夹具按主体列供料。 */
const ROW_CAPS = {
  privateOwner: {
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: true, promote: true, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  normalUser: {
    edit: false, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  archivedWriter: {
    edit: false, schemes: true, run: false, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  publicReader: {
    edit: false, schemes: false, run: false, export: true, exportByScheme: false,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
}
const scenWith = (caps: typeof ROW_CAPS[keyof typeof ROW_CAPS]) => ({
  ...SCEN, capabilities: caps, hasPublicCopy: false,
})
const SUITE = {
  suiteId: 11, name: '电商主链路', description: '正向交易回归',
  visibility: 'private', projectId: 7, mode: 'chain', memberCount: 5,
  rev: 1, isDraft: true, createdAt: null, updatedAt: null,
  latestRun: { kind: 'suite' as const, passed: 3, failed: 0 },
  ownerName: 'alice',
}
/** 场景集行级能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表) */
const SUITE_CAPS = {
  publicReader: { edit: false, run: false, copy: true, share: false, promote: false,
    publish: false, unpublish: false, transfer: false, delete: false },
  normalUser: { edit: false, run: true, copy: true, share: false, promote: false,
    publish: false, unpublish: false, transfer: false, delete: false },
  archived: { edit: false, run: false, copy: true, share: false, promote: false,
    publish: false, unpublish: false, transfer: false, delete: false },
}
const suiteWith = (caps: typeof SUITE_CAPS[keyof typeof SUITE_CAPS]) => ({
  ...SUITE, capabilities: caps, hasPublicCopy: false,
})
/** 集成任务的行能力位(授权体系切片 2b ⑤):夹具请求者有一份自己的订阅 →
 *  「我的那份订阅」上的四个位为真;归档起扩张档(立即执行 / 启动)随行冻结,
 *  收缩档(暂停 / 退订)照常。 */
const TASK_CAPS = {
  edit: false, unbind: false, delete: false, run: true, subscribe: true, fork: false,
  platformize: false, transfer: false, pause: true, unsubscribe: true, resume: true,
}
const TASK_CAPS_ARCHIVED = { ...TASK_CAPS, run: false, subscribe: false, resume: false }
const TASK = {
  id: 42, name: '每日凌晨冒烟', ownerId: 1, mine: true, canManage: true,
  capabilities: TASK_CAPS,
  visibility: 'project', projectId: 7, targetType: 'scenario',
  scenarioId: 'sc-1', suiteId: null, schemeId: null, targetSystem: 'fin',
  triggerCron: '', cronText: '每天 02:00', resultPolicy: '',
  cardTemplate: '', removed: false,
  instance: {
    state: 'running', enabled: true, lastRunAt: null, lastError: '',
    pausedReason: '', nextRunAt: '2026-11-19T02:00:00Z', failStreak: 0,
    runStatus: 'ok', checkStatus: 'none', checkChangedAt: null,
  },
}
/** AccountComboView 行(切片 13 模块面;先过契约校验 —— 组合页测试
 *  挂载前同一形状的行经 listAccountCombos 进入真实模块)。 */
const combosRow = {
  id: 12, projectId: 7, name: '生产组合', description: '', isDefault: false,
  revision: 2, entries: [{ service: 'fin', alias: 'fin-qa1' }],
  referenceCount: 1,
}
assertContract('AccountComboView', combosRow)
/** RunSchemeOut 信封 + payload 随行(1A+1B 带字段模型;先过契约校验)。 */
const schemeRow = {
  schemeUid: 'rs-01HXNE', schemeId: 'sk-1', name: '默认方案',
  isDefault: true, accountComboId: null, repairStatus: 'ready',
  repairReason: null, revision: 3,
  compatKind: 'new', compatReasons: [],
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  serviceBindings: {}, options: {},
}
assertContract('RunSchemeOut', schemeRow)

type DraftSnapshot = Parameters<ReturnType<typeof useScenarioDraftStore>['setDraft']>[0]
function draftOf(): DraftSnapshot {
  return { definition: {}, orchestration: {}, scenarioId: null } as unknown as DraftSnapshot
}

function login(): void {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: 1, username: 'alice', display_name: 'Alice', role: 'user',
  } as never
  auth.capabilities = []
}

/** 挂载宿主(router-view 内):组件级守卫只在 matched record 上下文注册。 */
const hosts: Array<{ unmount: () => void }> = []
async function mountAt(path: string): Promise<void> {
  const host = mount({ template: '<router-view />' }, {
    global: { plugins: [router] }, attachTo: document.body,
  })
  hosts.push(host)
  await router.push(path)
  await flushPromises()
}

const tid = (name: string): HTMLElement | null =>
  document.querySelector(`[data-testid="${name}"]`)

beforeEach(async () => {
  setActivePinia(createPinia())
  login()
  dialogState.current = null
  vi.mocked(projectsApi.getProjectContext).mockReset()
  vi.mocked(projectsApi.deleteProject).mockReset()
  vi.mocked(combosApi.listAccountCombos).mockResolvedValue([])
  vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 20 })
  vi.mocked(composerApi.listScenarios).mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 20 })
  vi.mocked(composerApi.listRunSchemes).mockResolvedValue([])
  vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 12 })
  vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue([])
})

afterEach(() => {
  for (const h of hosts) h.unmount()
  hosts.length = 0
  document.body.innerHTML = ''
})

// ══════════════════════════════════════════════════════════════════
// Private:所有者全功能面;非所有者不可见
// ══════════════════════════════════════════════════════════════════
describe('Private(§7 逐位:全部开,凭证池/令牌/成员管理关)', () => {
  it('能力矩阵逐位:capabilities 深等于 §7 private 行', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      ctxOf(5, 'private', 'owner', { isDefault: true }))
    await mountAt('/projects/5')
    const store = useProjectStore()
    expect(store.currentContext?.capabilities).toEqual(MATRIX.private)
  })

  it('项目内不再渲染模块页签,由侧栏承担模块导航', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      ctxOf(5, 'private', 'owner', { isDefault: true }))
    await mountAt('/projects/5')
    expect(tid('prj-tabs')).toBeNull()
  })

  it('所有者能见:执行(场景 ⋯)/组合/项目 Carry/默认环境/项目 ExecConfig', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(5, 'private', 'owner'))
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
      { items: [scenWith(ROW_CAPS.privateOwner)], total: 1, page: 1, pageSize: 20 })
    // 执行入口:场景行 ⋯ 菜单含「执行」
    await mountAt('/projects/5/scenarios')
    await tid('prj-scen-more-sc-1')!.click()
    await flushPromises()
    expect(tid('prj-scen-run-sc-1')).toBeTruthy()

    // 组合入口 + 写面(两代分清后:两边都没有 → 落参与者组合,新建入口在那一侧;
    // 原有组合那一代切过去看)
    await router.push('/projects/5/account-combos')
    await flushPromises()
    expect(tid('prj-pcb-new')).toBeTruthy()
    await tid('prj-acb-gen-legacy')!.click()
    await flushPromises()
    expect(tid('prj-acb-new')).toBeTruthy()

    // 项目执行配置页签;Carry 自成页签(多用户执行改造第一批:模块改为页签)
    await router.push('/projects/5/exec-configs')
    await flushPromises()
    expect(tid('prj-xc-section')).toBeTruthy()
    expect(tid('prj-xc-create')).toBeTruthy() // exec_config.manage(属主)→ 新建(门控①)
    await router.push('/projects/5/exec-configs?tab=carry')
    await flushPromises()
    expect(tid('prj-carry-section')).toBeTruthy()

    // 默认环境(settings 模块;canUpdate → 选择器可用 + 保存钮)
    await router.push('/projects/5/settings')
    await flushPromises()
    expect(tid('prj-settings-env')).toBeTruthy()
    expect(tid('prj-settings-env-select')!.hasAttribute('disabled')).toBe(false)
    expect(tid('prj-settings-env-save')).toBeTruthy()
    expect(tid('prj-settings-archive')).toBeTruthy() // project.update
  })

  it('默认空间保护:isDefault = true → 无删除按钮;非默认 → 删除在(§7 改名/归档/删除行)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      ctxOf(5, 'private', 'owner', { isDefault: true }))
    await mountAt('/projects/5/settings')
    expect(tid('prj-settings-delete')).toBeNull()

    // 换项目重挂:项目 6 的夹具在进入前就位(enter 只在重进时重取)
    hosts.at(-1)!.unmount()
    hosts.length = 0
    document.body.innerHTML = ''
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(6, 'private', 'owner'))
    await mountAt('/projects/6/settings')
    expect(tid('prj-settings-delete')).toBeTruthy()
  })

  it('Private 非所有者不可见:context 404 not_found → 项目级失效错误态,草稿定点清', async () => {
    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(
      new ApiError(404, 'not_found', 'nf'))
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 9)
    await mountAt('/projects/9/scenarios')
    expect(document.body.textContent).toContain('项目不存在或已无权访问')
    expect(tid('prj-tabs')).toBeNull()
    expect(drafts.draft).toBeNull() // 失效定点清(切片 10 invalidateProject)
  })
})

// ══════════════════════════════════════════════════════════════════
// Public:只读公共层
// ══════════════════════════════════════════════════════════════════
describe('Public(§7 逐位:组合/默认环境/ExecConfig/凭证池/令牌/执行关,公共 Carry 开)', () => {
  it('能力矩阵逐位:capabilities 深等于 §7 public 行', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public', 'reader'))
    await mountAt('/projects/1')
    const store = useProjectStore()
    expect(store.currentContext?.capabilities).toEqual(MATRIX.public)
  })

  it('公共项目内不渲染模块页签,由侧栏按能力显示模块', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public', 'reader'))
    await mountAt('/projects/1')
    expect(tid('prj-tabs')).toBeNull()
  })

  it('无执行入口:集成任务行只有详情;场景/场景集公共页不渲染执行钮', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public', 'reader'))
    vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue([TASK] as never)
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue({
      items: [{ ...SCEN, projectId: 1 }], total: 1, page: 1, pageSize: 20,
    } as never)
    vi.mocked(suitesApi.listProjectSuites).mockResolvedValue({
      items: [suiteWith(SUITE_CAPS.publicReader)], total: 1, page: 1, pageSize: 12,
    } as never)
    await mountAt('/projects/1/integrations')
    expect(tid('prj-task-42')).toBeTruthy()
    expect(tid('prj-task-run-42')).toBeNull() // §7 执行关:run 钮收起
    expect(tid('prj-task-detail-42')).toBeTruthy() // 详情读面保留

    // 场景模块共用项目列表，公共原件无新建/执行项
    await router.push('/projects/1/scenarios')
    await flushPromises()
    expect(tid('prj-scen-sc-1')).toBeTruthy()
    expect(tid('prj-scen-new')).toBeNull()
    expect(tid('prj-scen-run-sc-1')).toBeNull()
    expect(vi.mocked(composerApi.listProjectScenarios).mock.calls.at(-1)?.[0]).toBe(1)
    // 场景集模块共用项目列表，保留公共复制
    await router.push('/projects/1/suites')
    await flushPromises()
    expect(document.querySelector('[data-testid^="prj-suite-run-"]')).toBeNull()
    expect(tid('prj-suite-new')).toBeNull()
    expect(document.querySelector('[data-testid^="prj-suite-copy-"]')).toBeTruthy()
    expect(vi.mocked(suitesApi.listProjectSuites).mock.calls.at(-1)?.[0]).toBe(1)
  })

  it('默认环境关闭:settings 模块不可见(深链原地说明缺哪些能力 + 出口;URL 不动)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public', 'reader'))
    await mountAt('/projects/1/settings')
    // 授权体系切片 2c(方案 §5.6):此前静默落首个可见模块;现在 URL 不动,
    // 说明块点出模块需要的容器能力,出口 = 首个可见模块(registry 首位 = overview)
    expect(router.currentRoute.value.path).toBe('/projects/1/settings')
    const box = tid('prj-module-unavailable')
    expect(box?.textContent).toContain('此项目没有「项目设置」模块')
    expect(box?.textContent).toContain('「项目默认环境」或「项目生命周期」')
    expect(box?.textContent).toContain('(公共项目)没有开放')
    expect(tid('prj-goto-visible')?.getAttribute('href')).toBe('/projects/1/overview')
    // 「头卡无默认环境」随头卡迁入侧栏身份区(Sidebar.test 钉:public meta 无默认环境)
  })

  it('公共 Carry 可读;项目 ExecConfig 区块关闭', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public', 'reader'))
    await mountAt('/projects/1/exec-configs')
    expect(tid('prj-xc-section')).toBeNull() // project_exec_config 关
    expect(tid('prj-carry-section')).toBeTruthy() // 公共基线继承源可读
  })
})

// ══════════════════════════════════════════════════════════════════
// Normal:admin / member / user 分验
// ══════════════════════════════════════════════════════════════════
describe('Normal(§7 逐位:全开;开 ≠ 授权 —— 页签按权限收)', () => {
  it('能力矩阵逐位:capabilities 深等于 §7 normal 行(成员/用户同 —— 矩阵是容器位)', async () => {
    for (const role of ['admin', 'member', 'user']) {
      vi.mocked(projectsApi.getProjectContext).mockReset()
      vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
        ctxOf(7, 'normal', role))
      await mountAt('/projects/7')
      const store = useProjectStore()
      expect(store.currentContext?.capabilities).toEqual(MATRIX.normal)
      store.leave()
      hosts.at(-1)!.unmount()
      hosts.length = 0
    }
  })

  it('admin:项目内无模块页签;access 页签 = 成员/加入申请/令牌全开;设置写面在', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'normal', 'admin'))
    await mountAt('/projects/7')
    expect(tid('prj-tabs')).toBeNull()
    await router.push('/projects/7/access')
    await flushPromises()
    expect(tid('prj-access-tab-members')).toBeTruthy()
    expect(tid('prj-access-tab-promotions')).toBeTruthy()
    expect(tid('prj-access-tab-tokens')).toBeTruthy()
    await router.push('/projects/7/settings')
    await flushPromises()
    expect(tid('prj-settings-env-save')).toBeTruthy()
    expect(tid('prj-settings-archive')).toBeTruthy()
    expect(tid('prj-settings-delete')).toBeNull() // delete = 平台 ops(admin 非 ops)
  })

  it('member:写面在(组合/场景新建),ExecConfig 只读(门控①);access 的成员页签可读但无管理动作、无令牌页签;设置环境只读', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'normal', 'member'))
    await mountAt('/projects/7/account-combos')
    expect(tid('prj-pcb-new')).toBeTruthy() // content.create(落参与者组合,新建入口在那一侧)
    await tid('prj-acb-gen-legacy')!.click()
    await flushPromises()
    expect(tid('prj-acb-new')).toBeTruthy() // content.create
    await router.push('/projects/7/exec-configs')
    await flushPromises()
    // 门控①:执行配置写面读表 C 的 exec_config.manage —— 开发者虽有
    // content.write 也不见新建钮(原钉「开发者可见」即缺陷本身:点下去必 403)
    expect(tid('prj-xc-create')).toBeNull()
    await router.push('/projects/7/settings')
    await flushPromises()
    expect(tid('prj-settings-env')).toBeTruthy()
    expect(tid('prj-settings-env-select')!.hasAttribute('disabled')).toBe(true)
    expect(tid('prj-settings-env-save')).toBeNull() // canUpdate false
    expect(tid('prj-settings-meta')).toBeNull() // 无改名/归档
    await router.push('/projects/7/access')
    await flushPromises()
    // 成员列表对全体成员开放(member.read;授权体系切片 1g 前页签只对项目管理员
    // 显示,与后端不一致);管理动作另看 member.manage
    expect(tid('prj-access-tab-members')).toBeTruthy()
    expect(tid('prj-members-panel')).toBeTruthy()
    expect(tid('prj-add-open')).toBeNull() // member.manage false → 无「添加成员」
    expect(tid('prj-access-tab-tokens')).toBeNull() // token.manage false
    expect(tid('prj-access-tab-promotions')).toBeTruthy()
  })

  it('user:只读 + 执行(§6 项目用户)—— 列表无新建/写面,执行入口与 run 钮全在', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'normal', 'user'))
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
      { items: [scenWith(ROW_CAPS.normalUser)], total: 1, page: 1, pageSize: 20 })
    vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
      { items: [suiteWith(SUITE_CAPS.normalUser)], total: 1, page: 1, pageSize: 12 })
    vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue([TASK] as never)

    await mountAt('/projects/7/scenarios')
    expect(tid('prj-scen-new')).toBeNull() // content.create false
    // ⋯ 菜单:执行在(execute),复制到我的在
    await tid('prj-scen-more-sc-1')!.click()
    await flushPromises()
    expect(tid('prj-scen-run-sc-1')).toBeTruthy()

    await router.push('/projects/7/suites')
    await flushPromises()
    expect(tid('prj-suite-new')).toBeNull()
    expect(tid('prj-suite-run-11')).toBeTruthy() // 只读 + 执行

    await router.push('/projects/7/integrations')
    await flushPromises()
    expect(tid('prj-task-run-42')).toBeTruthy()

    await router.push('/projects/7/account-combos')
    await flushPromises()
    expect(tid('prj-pcb-new')).toBeNull() // 两代的新建都读 content.create
    await tid('prj-acb-gen-legacy')!.click()
    await flushPromises()
    expect(tid('prj-acb-new')).toBeNull()

    await router.push('/projects/7/exec-configs')
    await flushPromises()
    expect(tid('prj-xc-name')).toBeNull()
    await router.push('/projects/7/exec-configs?tab=carry')
    await flushPromises()
    expect(tid('prj-carry-section')).toBeTruthy()
  })
})

// ══════════════════════════════════════════════════════════════════
// 归档只读(§13.1:capabilities 不变,写域与执行入口全收)
// ══════════════════════════════════════════════════════════════════
describe('归档只读(admin;capabilities 位不变,写域 + 执行入口收起)', () => {
  async function mountArchived(): Promise<void> {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      ctxOf(8, 'normal', 'admin', { status: 'archived', name: '归档项目' }))
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
      { items: [scenWith(ROW_CAPS.archivedWriter)], total: 1, page: 1, pageSize: 20 })
    vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
      { items: [suiteWith(SUITE_CAPS.archived)], total: 1, page: 1, pageSize: 12 })
    vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue(
      [{ ...TASK, capabilities: TASK_CAPS_ARCHIVED }] as never)
    await mountAt('/projects/8')
  }

  it('项目内不渲染模块页签(「已归档」徽章随头卡迁入侧栏身份区,Sidebar.test 钉)', async () => {
    await mountArchived()
    expect(tid('prj-tabs')).toBeNull()
  })

  it('执行入口收起(§13.1 归档冻结执行):场景/场景集/集成三处 run 全无', async () => {
    await mountArchived()
    await router.push('/projects/8/scenarios')
    await flushPromises()
    await tid('prj-scen-more-sc-1')!.click()
    await flushPromises()
    expect(tid('prj-scen-run-sc-1')).toBeNull()

    await router.push('/projects/8/suites')
    await flushPromises()
    expect(tid('prj-suite-run-11')).toBeNull()

    await router.push('/projects/8/integrations')
    await flushPromises()
    expect(tid('prj-task-run-42')).toBeNull()
    expect(tid('prj-task-detail-42')).toBeTruthy() // 详情读面保留
  })

  it('写面收起:新建/组合/ExecConfig/归档按钮全无;环境只读;access 的成员页签可读但无管理动作', async () => {
    await mountArchived()
    await router.push('/projects/8/scenarios')
    await flushPromises()
    expect(tid('prj-scen-new')).toBeNull()
    await router.push('/projects/8/suites')
    await flushPromises()
    expect(tid('prj-suite-new')).toBeNull()
    await router.push('/projects/8/account-combos')
    await flushPromises()
    expect(tid('prj-pcb-new')).toBeNull() // 两代的新建都收起
    await tid('prj-acb-gen-legacy')!.click()
    await flushPromises()
    expect(tid('prj-acb-new')).toBeNull()
    await router.push('/projects/8/exec-configs')
    await flushPromises()
    expect(tid('prj-xc-create')).toBeNull()
    await router.push('/projects/8/settings')
    await flushPromises()
    expect(tid('prj-settings-meta')).toBeNull() // project.update false → 无归档/改名
    expect(tid('prj-settings-env-select')!.hasAttribute('disabled')).toBe(true)
    expect(tid('prj-settings-env-save')).toBeNull()
    await router.push('/projects/8/access')
    await flushPromises()
    // 读面不冻结:成员列表归档仍可读(member.read 是 read 档);管理动作随
    // 扩张档关闭(member.manage)
    expect(tid('prj-access-tab-members')).toBeTruthy()
    expect(tid('prj-add-open')).toBeNull()
    expect(tid('prj-access-tab-promotions')).toBeTruthy()
  })
})

// ══════════════════════════════════════════════════════════════════
// 删除错误态(409 project_not_empty)与成功删除
// ══════════════════════════════════════════════════════════════════
describe('删除错误态与成功删除(normal admin + 平台 ops)', () => {
  async function mountOpsProject(): Promise<void> {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      ctxOf(7, 'normal', 'admin', { isOps: true }))
    await mountAt('/projects/7/settings')
  }

  it('409 project_not_empty:错误浮出,项目不失效、页面原样(409 不是失效码)', async () => {
    await mountOpsProject()
    expect(tid('prj-settings-delete')).toBeTruthy() // delete = is_ops
    vi.mocked(projectsApi.deleteProject).mockRejectedValueOnce(
      new ApiError(409, 'project_not_empty', '项目内仍有内容'))
    await tid('prj-settings-delete')!.click()
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(dialogState.current?.title).toBe('删除项目')
    acceptDialog()
    await flushPromises()
    expect(showError).toHaveBeenCalledWith(
      '删除项目', undefined, expect.stringContaining('项目内仍有内容'))
    const store = useProjectStore()
    expect(store.entryOf(7)?.state).toBe('ready') // 局部错误:项目级失效只有 404 not_found
    expect(router.currentRoute.value.path).toBe('/projects/7/settings')
  })

  it('成功删除:回项目列表', async () => {
    await mountOpsProject()
    vi.mocked(projectsApi.deleteProject).mockResolvedValueOnce(undefined)
    await tid('prj-settings-delete')!.click()
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await vi.waitFor(() => expect(toast.success).toHaveBeenCalled())
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/projects'))
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects')
  })
})
