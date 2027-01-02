/**
 * Projects — M2a S7.1 项目页 IA 回归 + UPC M4 切片 11 模块化迁移。
 * 钉住:列表(公共置顶 + Admin+ 新建)、ProjectLayout 七模块(模块导航
 * 依能力渲染 / 场景与场景集模块挂原组件 / 集成任务模块 / access 模块
 * 页签权限)、context 404 错误态、在本项目新建(?projectId= 深链进编排器)。
 * 页签计数徽章 / 头卡统计随切片 12 列表接入回归(本片头卡为 context
 * 口径,不含内容计数)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import ProjectsView from '@/views/ProjectsView.vue'
import ProjectLayout from '@/views/ProjectLayout.vue'
import * as projectsApi from '@/api/projects'
import * as composerApi from '@/api/scenario-composer'
import * as suitesApi from '@/api/suites'
import * as integrationApi from '@/api/integration'
import * as handoffApi from '@/api/handoff'
import { refreshProjectNames } from '@/composables/useProjectNames'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn(),
  getProjectContext: vi.fn(),
  createProject: vi.fn(),
  setDefaultSpace: vi.fn(),
  patchProject: vi.fn(),
  deleteProject: vi.fn(),
  archiveProject: vi.fn(),
  restoreProject: vi.fn(),
  getProjectSettings: vi.fn(),
  patchProjectSettings: vi.fn(),
  joinProject: vi.fn(),
  withdrawJoinRequest: vi.fn(),
  getSlotStatus: vi.fn().mockResolvedValue({ slots: [] }),
  getInstanceCredentialMatches: vi.fn().mockResolvedValue(
    { envId: null, instances: [] }),
  listMembers: vi.fn().mockResolvedValue([]),
  addMember: vi.fn(),
  patchMember: vi.fn(),
  removeMember: vi.fn(),
  // 切片 12:Layout 头卡统计(项目详情批量计数)+ D5 复制目标解析
  getProject: vi.fn().mockResolvedValue({
    id: 7, name: '我的项目', kind: 'normal', description: '',
    scenarioCount: 3, suiteCount: 2, taskCount: 1, memberCount: 2,
  }),
  getDefaultPrivateSpaceId: vi.fn().mockResolvedValue(55),
  getPublicProjectId: vi.fn().mockResolvedValue(1),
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
  listProjectTokens: vi.fn().mockResolvedValue({ items: [], quota: { used: 0, limit: 0 } }),
  getProjectScopeCandidates: vi.fn().mockResolvedValue({ aliases: [], auths: [] }),
  createProjectToken: vi.fn(),
}))
vi.mock('@/api/project_credentials', () => ({
  listProjectCredentials: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  listDataSets: vi.fn().mockResolvedValue([{ datasetId: 'd1' }]),
  runScenario: vi.fn().mockResolvedValue({ runId: 'r-1' }),
  // 切片 12:project 桶列表/项目口径 facets/项目 execute 面(D6 路径寻址)
  listProjectScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  executeProjectScenario: vi.fn().mockResolvedValue({ runId: 'r-px' }),
  copyProjectScenario: vi.fn(),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  listScenarioOptions: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 }),
  getScenario: vi.fn(),
  // A 级批次:场景页签共享骨架的 facets 数据源(项目口径)
  fetchScenarioFacets: vi.fn().mockResolvedValue({
    modules: [], systems: [], tags: [], authors: [], priorities: [],
  }),
  fetchProjectScenarioFacets: vi.fn().mockResolvedValue({
    modules: [], systems: [], tags: [], authors: [], priorities: [],
  }),
}))
vi.mock('@/api/scenario-filter-groups', () => ({
  // A 级批次:project 桶分组(骨架会话加载,失败不阻断列表)
  listFilterGroups: vi.fn().mockResolvedValue([]),
  createFilterGroup: vi.fn(),
  deleteFilterGroup: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('@/api/executions', () => ({
  getExecutionsSummary: vi.fn().mockResolvedValue({
    windowDays: 7, totalExecutions: 4, totalRuns: 10, passedRuns: 9,
    failedRuns: 1, passRate: 0.9, avgDurationSec: 2, repeatFailureScenarios: 0,
    activeExecutions: 0, todayExecutions: 0,
  }),
  listExecutions: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 }),
}))
vi.mock('@/api/suites', () => ({
  listSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  // 切片 12:项目镜头列表/项目内新建(路径 = 唯一归属)
  listProjectSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  createProjectSuite: vi.fn(),
  createSuite: vi.fn(),
  runSuite: vi.fn().mockResolvedValue({}),
  validateSuite: vi.fn().mockResolvedValue({
    ok: true, mode: 'aggregate', unitCount: 5, estimatedRuns: 5, runCap: 1000,
    gates: 0, degraded: false, inFlight: null, items: [],
    // P1-07(复评):聚合与编排统一口径 —— 预检回包带 launch 凭据才可发起
    launch: { inputCredential: 'A.sig', suiteRev: 1 },
  }),
  // 行操作共享实现(useSuiteActions)的写面:本文件不触发,占位防缺导出
  patchSuite: vi.fn(), deleteSuite: vi.fn(), postSuitePublish: vi.fn(),
  deleteSuitePublish: vi.fn(), forkPublicSuite: vi.fn(),
  suiteErrDetail: vi.fn(() => null),
}))
vi.mock('@/api/integration', () => ({
  listIntegrationTasks: vi.fn().mockResolvedValue([]),
  // 切片 12:项目镜头列表(模块接项目路径)
  listProjectIntegrationTasks: vi.fn().mockResolvedValue([]),
  getProjectIntegrationTask: vi.fn(),
  createIntegrationTask: vi.fn(),
  createProjectIntegrationTask: vi.fn(),
  runIntegrationTask: vi.fn().mockResolvedValue(
    { executionId: 606, subscription: { state: 'idle', enabled: true } }),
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
vi.mock('@/api/project_credentials', () => ({
  listProjectCredentials: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({
  showError: vi.fn(),
}))
// 只换 confirmAction(dialogState 等保持原样:ConfirmHost 之类照常可渲染)
vi.mock('@/utils/confirmAction', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/utils/confirmAction')>(),
  confirmAction: vi.fn(),
}))
// 项目名表重拉是改动处的职责(顶栏标签 / 面包屑读它):这里只记调用
vi.mock('@/composables/useProjectNames', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/composables/useProjectNames')>(),
  refreshProjectNames: vi.fn(),
}))

const PUB = { id: 1, name: '公共', kind: 'public', description: '', memberCount: 0,
  myRole: null, behaviors: { 'project.read': true, 'carry.read': true } }
const MINE = { id: 7, name: '我的项目', kind: 'normal', description: 'd', memberCount: 2,
  myRole: 'member', scenarioCount: 3, suiteCount: 1, taskCount: 2,
  behaviors: { 'project.read': true, 'member.read': true, 'content.create': true,
    'content.write': true, 'execute': true },
  defaultEnvironmentId: null, defaultEnvironmentName: null }

/** ProjectContext fixture(切片 11:Layout 只吃 context,不再 getProject)。 */
function ctxOf(partial: Partial<ProjectContext> & { id: number }): ProjectContext {
  const kind = partial.kind ?? 'normal'
  const capsByKind: Record<string, Record<string, boolean>> = {
    normal: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: true, project_carry: true, project_default_environment: true,
      project_exec_config: true, project_credential_pool: true, project_token: true,
      execution: true, member_management: true, project_lifecycle: true,
    },
    public: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: false, project_carry: true, project_default_environment: false,
      project_exec_config: false, project_credential_pool: false, project_token: false,
      execution: false, member_management: false, project_lifecycle: false,
    },
    private: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: true, project_carry: true, project_default_environment: true,
      project_exec_config: true, project_credential_pool: false, project_token: false,
      execution: true, member_management: false, project_lifecycle: true,
    },
  }
  const permsByKind: Record<string, Record<string, boolean>> = {
    normal: {
      'project.read': true, 'member.read': true,
      'content.create': true, 'content.write': true, 'execute': true,
      'member.manage': false, 'project.update': false, 'project.delete': false,
      'token.manage': false, 'public.govern': false,
      'credential.manage': false,
    },
    admin: {
      'project.read': true, 'member.read': true,
      'content.create': true, 'content.write': true, 'execute': true,
      'member.manage': true, 'project.update': true, 'project.delete': false,
      'token.manage': true, 'public.govern': false,
      'credential.manage': true,
    },
    public: {
      'project.read': true, 'content.create': false, 'content.write': false, 'execute': false,
      'member.manage': false, 'project.update': false, 'project.delete': false,
      'token.manage': false, 'public.govern': false,
      'credential.manage': false,
    },
  }
  const perms = kind === 'normal' && partial.effectivePermissions
    ? partial.effectivePermissions
    : (kind === 'public' ? permsByKind.public : permsByKind.normal)
  return {
    uid: `pc-${partial.id}`, kind, name: '我的项目', isDefault: false, status: 'active',
    effectivePermissions: perms,
    capabilities: capsByKind[kind],
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...partial,
  }
}

/** admin 视角的 normal context(成员/令牌/设置模块内容可渲染)。 */
const MINE_ADMIN_CTX = ctxOf({
  id: 7,
  effectivePermissions: {
    'project.read': true, 'member.read': true,
    'content.create': true, 'content.write': true, 'execute': true,
    'member.manage': true, 'project.update': true, 'project.delete': false,
    'token.manage': true, 'public.govern': false,
    'credential.manage': true,
  },
})

function makeRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', component: ProjectLayout },
      { path: '/composer/:scenarioId', component: { template: '<div/>' } },
      // 头卡「执行历史 / 监控指标」跳转落点
      { path: '/executions', component: { template: '<div/>' } },
      { path: '/analytics', component: { template: '<div/>' } },
      { path: '/suites/:rest(.*)', component: { template: '<div/>' } },
      { path: '/scenarios/:rest(.*)', component: { template: '<div/>' } },
      { path: '/integrations/:rest(.*)', component: { template: '<div/>' } },
    ],
  })
}

async function mountView(comp: typeof ProjectsView, opts: {
  isAdmin?: boolean; path?: string; router?: Router;
} = {}) {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: 1, username: 'alice', display_name: 'Alice',
    role: opts.isAdmin ? 'super_admin' : 'user',
  } as never
  auth.capabilities = opts.isAdmin ? ['users.manage', 'ops.write'] : []
  const router = opts.router ?? makeRouter()
  if (!opts.router) {
    await router.push(opts.path ?? '/projects')
    await router.isReady()
  }
  const w = mount(comp, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

/** 挂 ProjectLayout:context mock 给定,路由落到指定模块路径。 */
async function mountLayout(path: string, context: ProjectContext) {
  vi.mocked(projectsApi.getProjectContext).mockResolvedValue(context)
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: 1, username: 'alice', display_name: 'Alice', role: 'user',
  } as never
  auth.capabilities = []
  const router = makeRouter()
  await router.push(path)
  await router.isReady()
  const w = mount(ProjectLayout, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.mocked(projectsApi.listProjects).mockReset()
  vi.mocked(projectsApi.getProjectContext).mockReset()
})

describe('ProjectsView — 项目列表', () => {
  it('公共项目置顶渲染;「新建项目」所有登录用户都有', async () => {
    // 后端排序保证公共置顶 —— 视图按返回序渲染
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, MINE] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    const cards = w.findAll('[data-testid^="prj-card-"]')
    expect(cards.length).toBe(2)
    expect(cards[0].attributes('data-testid')).toBe('prj-card-1')  // 公共置顶(后端序)
    expect(cards[0].find('[data-testid="prj-public-badge"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-create"]').exists()).toBe(true)
    w.unmount()
  })

  it('创建入口只有一个「新建项目」:不再有单独的「新建私有空间」按钮', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    for (const isAdmin of [false, true]) {
      const w = await mountView(ProjectsView, { isAdmin })
      expect(w.findAll('.slib-create').length).toBe(1)
      expect(w.find('[data-testid="prj-create"]').text()).toBe('+ 新建项目')
      expect(w.find('[data-testid="prj-create-private"]').exists()).toBe(false)
      w.unmount()
    }
  })

  it('卡片 ⋯ 菜单的每一项读 behaviors 里自己那一个键(授权体系切片 1g)', async () => {
    const cases = [
      // 项目管理员:编辑 / 成员管理在;删除要另带运维位(夹具未带)→ 不在
      { id: 21, over: { myRole: 'admin', behaviors: { 'project.update': true, 'member.manage': true } },
        menu: true, edit: true, members: true, del: false },
      // 只读成员:三项都没有 → 整卡不出 ⋯
      { id: 22, over: { myRole: 'user', behaviors: { 'project.update': false, 'member.manage': false } },
        menu: false, edit: false, members: false, del: false },
      // 私有空间属主:编辑在、删除在;私有空间没有成员管理(此前合成位 canManage
      // 会出一条点进去不存在的「成员管理」)
      { id: 23, over: { kind: 'private', myRole: null, behaviors: { 'project.update': true, 'project.delete': true } },
        menu: true, edit: true, members: false, del: true },
      // 默认空间:位为真,但端点必 409 default_space_protected —— 不出必然失败的入口
      { id: 24, over: { kind: 'private', isDefault: true, myRole: null,
        behaviors: { 'project.update': true, 'project.delete': true } },
        menu: true, edit: true, members: false, del: false },
    ]
    const inBody = (tid: string) => !!document.body.querySelector(`[data-testid="${tid}"]`)
    for (const c of cases) {
      vi.mocked(projectsApi.listProjects).mockResolvedValue(
        [PUB, { ...MINE, ...c.over, id: c.id }] as never)
      const w = await mountView(ProjectsView, { isAdmin: true })
      // 公共库整卡不出菜单(表 C 给平台 Admin+ 的公共库 member.manage 不是成员管理)
      expect(w.find('[data-testid="prj-more-1"]').exists()).toBe(false)
      const more = w.find(`[data-testid="prj-more-${c.id}"]`)
      expect(more.exists()).toBe(c.menu)
      if (c.menu) {
        await more.trigger('click')
        await flushPromises()
        expect(inBody(`prj-edit-${c.id}`)).toBe(c.edit)
        expect(inBody(`prj-members-${c.id}`)).toBe(c.members)
        expect(inBody(`prj-del-${c.id}`)).toBe(c.del)
      }
      w.unmount()
    }
  })

  it('?create=1 自动打开新建项目并清理查询参数', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    const router = makeRouter()
    await router.push('/projects?create=1')
    await router.isReady()
    const w = await mountView(ProjectsView, { isAdmin: true, router })
    await flushPromises()
    expect(document.querySelector('[data-testid="prj-name"]')).toBeTruthy()
    expect(router.currentRoute.value.query.create).toBeUndefined()
    w.unmount()
  })

})

describe('ProjectsView — 多个私有空间(§4 每用户可多个,恰一个默认)', () => {
  type Row = Record<string, unknown>
  /** 我的另一个私有空间:活跃、非默认,属主资格位全真 */
  const PRIV = (over: Row = {}): Row => ({
    ...MINE, id: 31, kind: 'private', myRole: null, name: '备用空间',
    isDefault: false, status: 'active',
    behaviors: { 'project.read': true, 'project.update': true, 'project.delete': true },
    ...over,
  })
  const inBody = (tid: string) => document.body.querySelector(`[data-testid="${tid}"]`)
  /** 弹窗与 ⋯ 菜单都走 Teleport,节点在 body:按 test-id 取出来点 */
  function clickInBody(tid: string): void {
    (inBody(tid) as HTMLElement).click()
  }
  /** 往弹窗里的名称框打字 */
  async function typeName(value: string): Promise<void> {
    const name = inBody('prj-name') as HTMLInputElement
    name.value = value
    name.dispatchEvent(new Event('input'))
    await flushPromises()
  }
  async function submitCreate(): Promise<void> {
    clickInBody('prj-save')
    await flushPromises()
  }
  beforeEach(() => {
    // 顶层 beforeEach 只重置列表与 context;下面三个在各用例间会累计调用
    vi.mocked(projectsApi.createProject).mockReset()
    vi.mocked(projectsApi.setDefaultSpace).mockReset()
    vi.mocked(confirmAction).mockReset()
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.mocked(refreshProjectNames).mockClear()
  })
  afterEach(() => {
    // 弹窗走 Teleport 落在 body:用例中途断言失败时 w.unmount() 走不到,留下来的
    // 弹窗会被下一条的 inBody() 捡到(失败连锁)。每条结束清场
    document.body.innerHTML = ''
  })

  const checkInBody = () => inBody('prj-create-private-check') as HTMLInputElement
  /** 勾 / 取消弹窗里的「私有」选框(原生 checkbox:v-model 听 change) */
  async function setPrivate(checked: boolean): Promise<void> {
    const check = checkInBody()
    check.checked = checked
    check.dispatchEvent(new Event('change'))
    await flushPromises()
  }
  const dialogTitle = () =>
    (document.body.querySelector('[role="dialog"]') as HTMLElement).textContent

  it('「私有」选框:普通用户进来就是勾上、不可改(建不了协作项目),不出首个项目管理员', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    expect(checkInBody().checked).toBe(true)
    expect(checkInBody().disabled).toBe(true)
    expect(inBody('prj-admin')).toBeNull()
    w.unmount()
  })

  it('「私有」选框:Admin+ 默认不勾(协作项目);勾上 → 首个项目管理员收起、标题切为私有空间;取消 → 恢复', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    const w = await mountView(ProjectsView, { isAdmin: true })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    expect(checkInBody().checked).toBe(false)
    expect(checkInBody().disabled).toBe(false)
    expect(inBody('prj-admin')).toBeTruthy()
    await setPrivate(true)
    expect(inBody('prj-admin')).toBeNull()
    expect(dialogTitle()).toContain('新建私有空间')
    await setPrivate(false)
    expect(inBody('prj-admin')).toBeTruthy()
    expect(dialogTitle()).toContain('新建项目')
    w.unmount()
  })

  it('空列表的空态里也有「新建项目」(普通用户也有)', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-create-empty"]').exists()).toBe(true)
    w.unmount()
  })

  it('普通用户新建:走私有空间 —— 弹窗不出「首个项目管理员」,提交只带 kind=private,建完落概览', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    vi.mocked(projectsApi.createProject).mockResolvedValue(PRIV() as never)
    const router = makeRouter()
    await router.push('/projects')
    await router.isReady()
    const w = await mountView(ProjectsView, { isAdmin: false, router })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    const dialog = document.body.querySelector('[role="dialog"]') as HTMLElement
    expect(dialog.textContent).toContain('新建私有空间')
    expect(inBody('prj-admin')).toBeNull()
    expect(dialog.textContent).not.toContain('首个项目管理员')
    await typeName('备用空间')
    await submitCreate()
    // 提交 = 异步校验 + 请求:等到调用落地再断言载荷
    await vi.waitFor(() => expect(projectsApi.createProject).toHaveBeenCalledTimes(1))
    // 私有空间不落成员行:载荷里没有 firstAdminUserId(带了后端 422)
    expect(vi.mocked(projectsApi.createProject).mock.calls[0]![0])
      .toEqual({ name: '备用空间', description: '', kind: 'private' })
    // 私有空间没有成员页签:落概览,而不是协作项目的成员页签
    await vi.waitFor(() =>
      expect(router.currentRoute.value.path).toBe('/projects/31/overview'))
    expect(toast.success).toHaveBeenCalledWith('私有空间已创建:备用空间')
    w.unmount()
  })

  it('Admin+ 新建协作项目:首个项目管理员默认是自己,候选里自己排第一(名册接口不含自己)', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    vi.mocked(projectsApi.createProject).mockResolvedValue({ id: 40, name: '新项目' } as never)
    vi.mocked(handoffApi.getRoster).mockResolvedValue({ items: [
      { id: 2, username: 'bob', display_name: 'Bob' }] })
    const router = makeRouter()
    await router.push('/projects')
    await router.isReady()
    const w = await mountView(ProjectsView, { isAdmin: true, router })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    // 登录态是 alice(id=1):没点过下拉,选中的已经是自己
    expect(inBody('prj-admin')?.textContent).toContain('我')
    // reka-ui 的 Select 听 pointerdown 打开;选项走 Teleport 落在 body
    ;(inBody('prj-admin') as HTMLElement).dispatchEvent(
      new MouseEvent('pointerdown', { button: 0, bubbles: true }))
    await flushPromises()
    expect([...document.body.querySelectorAll('[role="option"]')].map((o) => o.textContent?.trim()))
      .toEqual(['我 · Alice(alice)', 'Bob(bob)'])
    await typeName('新项目')
    await submitCreate()
    await vi.waitFor(() => expect(projectsApi.createProject).toHaveBeenCalledTimes(1))
    // 建项目的人建完就是这个项目的管理员(成员),不会落到「申请加入」那一边
    expect(vi.mocked(projectsApi.createProject).mock.calls[0]![0])
      .toEqual({ name: '新项目', description: '', firstAdminUserId: 1 })
    await vi.waitFor(() =>
      expect(router.currentRoute.value.path).toBe('/projects/40/access'))
    expect(router.currentRoute.value.query.tab).toBe('members')
    expect(toast.success).toHaveBeenCalledWith('项目已创建:新项目')
    w.unmount()
  })

  it('协作项目的守卫还在:取不到「自己」时首个项目管理员留空 → 字段下提示,不调接口', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    const w = await mountView(ProjectsView, { isAdmin: true })
    useAuthStore().currentUser = null          // 候选只剩名册,默认值无从取
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    await typeName('新项目')
    await submitCreate()
    // 以字段下提示的出现为准(提交已被处理),再断言没有发请求
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain('请选择首个项目管理员'))
    expect(projectsApi.createProject).not.toHaveBeenCalled()
    w.unmount()
  })

  it('Admin+ 勾「私有」后提交:只带 kind=private,不带 firstAdminUserId;建完落概览', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    vi.mocked(projectsApi.createProject).mockResolvedValue(PRIV() as never)
    const router = makeRouter()
    await router.push('/projects')
    await router.isReady()
    const w = await mountView(ProjectsView, { isAdmin: true, router })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    expect(inBody('prj-admin')).toBeTruthy()                       // 默认是协作项目
    await setPrivate(true)
    await typeName('备用空间')
    await submitCreate()
    await vi.waitFor(() => expect(projectsApi.createProject).toHaveBeenCalledTimes(1))
    expect(vi.mocked(projectsApi.createProject).mock.calls[0]![0])
      .toEqual({ name: '备用空间', description: '', kind: 'private' })
    await vi.waitFor(() =>
      expect(router.currentRoute.value.path).toBe('/projects/31/overview'))
    expect(toast.success).toHaveBeenCalledWith('私有空间已创建:备用空间')
    w.unmount()
  })

  it('新建成功后项目名表重拉(顶栏标签 / 面包屑解析得到新项目的名字);新建失败不拉', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB] as never)
    vi.mocked(projectsApi.createProject).mockResolvedValueOnce(PRIV() as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    await typeName('备用空间')
    await submitCreate()
    await vi.waitFor(() => expect(projectsApi.createProject).toHaveBeenCalledTimes(1))
    // 名表每个身份只拉一次,新项目不在表里:不重拉的话点收藏钉到顶栏只能挂「项目 #id」
    await vi.waitFor(() => expect(refreshProjectNames).toHaveBeenCalledTimes(1))

    vi.mocked(projectsApi.createProject).mockRejectedValueOnce(new Error('重名'))
    await w.find('[data-testid="prj-create"]').trigger('click')
    await flushPromises()
    await typeName('另一个空间')
    await submitCreate()
    await vi.waitFor(() => expect(projectsApi.createProject).toHaveBeenCalledTimes(2))
    await flushPromises()
    expect(refreshProjectNames).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('卡片:默认空间带「默认」徽章;「设为默认空间」只在非默认的活跃私有空间上', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([
      PUB,
      PRIV({ id: 30, name: '默认空间', isDefault: true }),
      PRIV(),
      // 归档的私有空间:project.update 位已冻结 → 没有入口
      PRIV({ id: 32, status: 'archived', behaviors: { 'project.update': false, 'project.delete': true } }),
      // 协作项目:项目管理员有 project.update,但「默认空间」是私有空间专属
      { ...MINE, id: 34, myRole: 'admin', behaviors: { 'project.update': true } },
    ] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-card-30"] [data-testid="prj-default-badge"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-card-31"] [data-testid="prj-default-badge"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-card-34"] [data-testid="prj-default-badge"]').exists()).toBe(false)
    const expectItem = async (id: number, present: boolean) => {
      await w.find(`[data-testid="prj-more-${id}"]`).trigger('click')
      await flushPromises()
      expect(inBody(`prj-default-${id}`) !== null).toBe(present)
    }
    await expectItem(30, false) // 已是默认:不出必然无意义的入口
    await expectItem(31, true)
    await expectItem(32, false)
    await expectItem(34, false)
    w.unmount()
  })

  it('设为默认空间:确认 → 调接口 → 刷新列表', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, PRIV()] as never)
    vi.mocked(projectsApi.setDefaultSpace).mockResolvedValue(PRIV({ isDefault: true }) as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    await w.find('[data-testid="prj-more-31"]').trigger('click')
    await flushPromises()
    clickInBody('prj-default-31')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.setDefaultSpace).toHaveBeenCalledWith(31)
    expect(toast.success).toHaveBeenCalledWith('默认空间已切换:备用空间')
    w.unmount()
  })

  it('设为默认空间:取消确认 → 不调接口、不刷新', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, PRIV()] as never)
    vi.mocked(confirmAction).mockResolvedValue(false)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-more-31"]').trigger('click')
    await flushPromises()
    clickInBody('prj-default-31')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.setDefaultSpace).not.toHaveBeenCalled()
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('设为默认空间失败:错误走 showError,不刷新列表,不抛未处理异常', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, PRIV()] as never)
    vi.mocked(projectsApi.setDefaultSpace).mockRejectedValue(new Error('default_space_switch_conflict'))
    const { showError } = await import('@/utils/errorFallback')
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-more-31"]').trigger('click')
    await flushPromises()
    clickInBody('prj-default-31')
    await flushPromises()
    expect(showError).toHaveBeenCalledWith('设为默认空间', undefined, 'default_space_switch_conflict')
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    w.unmount()
  })
})

// ── 私有空间与协作项目补全 · 切片 3:项目目录与加入 ─────────────────
describe('ProjectsView — 项目目录与加入(私有空间与协作项目补全 · 切片 3)', () => {
  const CAT = (over: Partial<projectsApi.ProjectCatalogEntry> = {}): projectsApi.ProjectCatalogEntry => ({
    id: 41, name: '开放项目', kind: 'normal', description: '一起做', status: 'active',
    memberCount: 3, joinMode: 'apply', myRole: null, ...over,
  })
  /** 「我的申请」的行(授权体系切片 2b ③ 起带能力位):申请人本人 ∧ 待审批 →
   *  撤回位为真;裁决位对申请人是假的。 */
  const REQ = (over: Partial<projectsApi.ProjectJoinRequest> = {}): projectsApi.ProjectJoinRequest => ({
    id: 501, projectId: 41, projectName: '开放项目', status: 'pending', role: null,
    reason: '', createdAt: null, decidedAt: null,
    capabilities: { approve: false, reject: false, withdraw: true }, ...over,
  })

  beforeEach(() => {
    vi.mocked(projectsApi.listMyJoinRequests).mockReset().mockResolvedValue([])
    vi.mocked(projectsApi.joinProject).mockReset()
    vi.mocked(projectsApi.withdrawJoinRequest).mockReset()
    vi.mocked(confirmAction).mockReset().mockResolvedValue(true)
  })

  it('目录卡片:徽章「申请加入」(名称、描述、成员数);整卡不跳转,成员卡片照旧', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, MINE, CAT()] as never)
    const router = makeRouter()
    await router.push('/projects')
    await router.isReady()
    const w = await mountView(ProjectsView, { isAdmin: false, router })
    const card = w.find('[data-testid="prj-catalog-41"]')
    expect(card.exists()).toBe(true)
    // 徽章就是入口(一个 button),与成员卡片的角色徽章同一个位置;不再另标
    // 「协作项目」与加入方式 ——「申请加入」四个字已经说明了怎么进
    const badge = w.find('[data-testid="prj-catalog-join"]')
    expect(badge.text()).toBe('申请加入')
    expect(badge.element.tagName).toBe('BUTTON')
    expect(card.text()).not.toContain('协作项目')
    expect(card.text()).not.toContain('需申请')
    expect(card.text()).toContain('一起做')
    expect(card.text()).toContain('成员')
    expect(card.text()).toContain('3')
    expect(card.text()).toContain('你不是成员')
    // 成员行还是原来的卡片;目录行不是成员卡片、没有 ⋯ 菜单
    expect(w.find('[data-testid="prj-card-41"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-card-7"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-more-41"]').exists()).toBe(false)
    // 整卡可点进详情只对成员行成立
    await card.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects')
    expect(w.text()).toContain('1 个可加入')
    expect(projectsApi.listMyJoinRequests).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('显示优先级:项目可直接加入 → 徽章一律「加入」,旧申请一概不显', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT({ joinMode: 'direct' })] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue([
      REQ({ status: 'rejected', reason: '人满了' })] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    const card = w.find('[data-testid="prj-catalog-41"]')
    expect(card.text()).not.toContain('可直接加入')
    expect(w.find('[data-testid="prj-catalog-join"]').text()).toBe('加入')
    expect(w.find('[data-testid="prj-catalog-pending"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-catalog-reason"]').exists()).toBe(false)
    w.unmount()
  })

  it('需申请:最新一条待审批 → 「待审批 / 撤回申请」;撤回 → 调接口 → 刷新', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue([
      REQ({ id: 500, status: 'rejected', reason: '旧的' }), REQ({ id: 501 })] as never)
    vi.mocked(projectsApi.withdrawJoinRequest).mockResolvedValue(REQ({ status: 'withdrawn' }) as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-pending"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-catalog-pending"]').element.tagName).toBe('SPAN')  // 不可点
    expect(w.find('[data-testid="prj-catalog-join"]').exists()).toBe(false)   // 没有第二个加入入口
    expect(w.find('[data-testid="prj-catalog-reason"]').exists()).toBe(false) // 旧驳回不显
    await w.find('[data-testid="prj-catalog-withdraw"]').trigger('click')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(projectsApi.withdrawJoinRequest).toHaveBeenCalledWith(501)
    expect(toast.success).toHaveBeenCalledWith('已撤回加入「开放项目」的申请')
    w.unmount()
  })

  it('需申请:最新一条被驳回 → 理由 +「申请加入」(同一个徽章,点了就是重新申请)', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue([
      REQ({ status: 'rejected', reason: '人满了' })] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-reason"]').text()).toContain('人满了')
    expect(w.find('[data-testid="prj-catalog-join"]').text()).toBe('申请加入')
    expect(w.find('[data-testid="prj-catalog-join"]').attributes('title')).toContain('重新申请')
    expect(w.find('[data-testid="prj-catalog-pending"]').exists()).toBe(false)
    w.unmount()
  })

  it.each([
    ['没有申请', []],
    ['最新一条已撤回', [REQ({ status: 'withdrawn' })]],
    ['最新一条已批准(之后被移出了项目)', [REQ({ status: 'approved', role: 'user' })]],
  ])('需申请:%s → 「申请加入」', async (_label, requests) => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue(requests as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-join"]').text()).toBe('申请加入')
    expect(w.find('[data-testid="prj-catalog-pending"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-catalog-reason"]').exists()).toBe(false)
    w.unmount()
  })

  it('点「申请加入」:直接调加入入口(不确认);返回 pending → 提示等审批 → 刷新', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.joinProject).mockResolvedValue({ projectId: 41, outcome: 'pending' })
    const fetchMe = vi.spyOn(useAuthStore(), 'fetchMe').mockResolvedValue(null)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-join"]').trigger('click')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(confirmAction).not.toHaveBeenCalled()
    expect(projectsApi.joinProject).toHaveBeenCalledWith(41)
    expect(toast.success).toHaveBeenCalledWith('加入申请已提交,等「开放项目」的项目管理员审批')
    expect(fetchMe).not.toHaveBeenCalled()       // 还没成为成员:「我所在的项目」不用重取
    w.unmount()
  })

  it('点「加入」徽章:先确认;确认后加入;返回 joined → 提示 + 重取「我所在的项目」', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT({ joinMode: 'direct' })] as never)
    vi.mocked(projectsApi.joinProject).mockResolvedValue({ projectId: 41, outcome: 'joined' })
    const fetchMe = vi.spyOn(useAuthStore(), 'fetchMe').mockResolvedValue(null)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-join"]').trigger('click')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.joinProject).toHaveBeenCalledWith(41)
    expect(toast.success).toHaveBeenCalledWith('已加入项目「开放项目」,你是只读成员')
    expect(fetchMe).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('点「加入」徽章:取消确认 → 不调接口、不刷新', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT({ joinMode: 'direct' })] as never)
    vi.mocked(confirmAction).mockResolvedValue(false)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-join"]').trigger('click')
    await flushPromises()
    expect(projectsApi.joinProject).not.toHaveBeenCalled()
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('页面停在旧的加入方式上:徽章显示「申请加入」,后端按可直接加入走 → 以返回的 outcome 为准', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.joinProject).mockResolvedValue({ projectId: 41, outcome: 'joined' })
    const fetchMe = vi.spyOn(useAuthStore(), 'fetchMe').mockResolvedValue(null)
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-join"]').trigger('click')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(toast.success).toHaveBeenCalledWith('已加入项目「开放项目」,你是只读成员')
    expect(fetchMe).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('加入失败:错误带动作名走 showError,并重取一次列表;不抛未处理异常', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.joinProject).mockRejectedValue(new Error('join_request_exists'))
    const { showError } = await import('@/utils/errorFallback')
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-join"]').trigger('click')
    await vi.waitFor(() => expect(projectsApi.listProjects).toHaveBeenCalledTimes(2))
    expect(showError).toHaveBeenCalledWith('申请加入', undefined, 'join_request_exists')
    expect(toast.success).not.toHaveBeenCalled()
    w.unmount()
  })

  it('撤回失败:错误走 showError,不抛未处理异常', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue([REQ()] as never)
    vi.mocked(projectsApi.withdrawJoinRequest).mockRejectedValue(new Error('not_pending'))
    const { showError } = await import('@/utils/errorFallback')
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-catalog-withdraw"]').trigger('click')
    await vi.waitFor(() => expect(showError).toHaveBeenCalledWith('撤回申请', undefined, 'not_pending'))
    w.unmount()
  })

  it('撤回读申请行上的能力位:位缺失(旧后端)→ 仍显示「待审批」,但不出「撤回申请」', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    const bare = REQ()
    delete bare.capabilities
    vi.mocked(projectsApi.listMyJoinRequests).mockResolvedValue([bare] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-pending"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-catalog-withdraw"]').exists()).toBe(false)
    w.unmount()
  })

  it('我的申请取不到(比如后端还没升到切片 3):按「没有申请」处理,卡片照常,不抛未处理异常', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([CAT()] as never)
    vi.mocked(projectsApi.listMyJoinRequests).mockRejectedValue(new Error('Request failed with status code 404'))
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-41"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-catalog-join"]').text()).toBe('申请加入')
    w.unmount()
  })

  it('目录行不带 joinMode(旧后端):按「需申请」走 —— 徽章是「申请加入」', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([
      CAT({ joinMode: undefined as never })] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-catalog-join"]').text()).toBe('申请加入')
    w.unmount()
  })

  it('顺序:成员行与目录行按创建先后混排(公共置顶)—— 一个项目在所有人的列表里落在同一个位置', async () => {
    // 后端把目录行接在成员行之后;id 更小的协作项目在这里排到前面
    vi.mocked(projectsApi.listProjects).mockResolvedValue([
      MINE, CAT({ id: 5, name: '早建的项目' }), PUB] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.findAll('.proj-card').map((c) => c.attributes('data-testid')))
      .toEqual(['prj-card-1', 'prj-catalog-5', 'prj-card-7'])
    w.unmount()
  })

  it('视角:「可加入」只留目录卡片;「我参与」里没有目录卡片', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([MINE, CAT()] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-view-joining"]').text()).toContain('1')
    await w.find('[data-testid="prj-view-joining"]').trigger('click')
    expect(w.find('[data-testid="prj-catalog-41"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-card-7"]').exists()).toBe(false)
    await w.find('[data-testid="prj-view-mine"]').trigger('click')
    expect(w.find('[data-testid="prj-catalog-41"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-card-7"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('ProjectLayout — 七模块(UPC M4 切片 11)', () => {
  it('场景模块:不再渲染项目内页签;场景按 projectId 拉取,可「新建场景」', async () => {
    const { w } = await mountLayout('/projects/7/scenarios', MINE_ADMIN_CTX)
    // 项目名/logo/统计项已移入侧栏身份区:项目页只渲染模块内容
    expect(w.find('[data-testid="prj-head"]').exists()).toBe(false)
    expect(useProjectStore().currentContext?.name).toBe('我的项目')
    // 切片 12:project 桶走项目路径列表(路径 = 唯一归属)
    expect(composerApi.listProjectScenarios).toHaveBeenCalledWith(
      7, expect.objectContaining({ page: 1 }))
    expect(w.find('[data-testid="prj-scen-new"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-tabs"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-module-content"]').exists()).toBe(true)
    w.unmount()
  })

  it('access 模块:成员页签对全体成员开放(member.read);令牌页签读 token.manage;页签 = ?tab= 持久', async () => {
    const { w } = await mountLayout('/projects/7/access?tab=members', MINE_ADMIN_CTX)
    expect(w.find('[data-testid="prj-access-tab-members"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-members-panel"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-add-open"]').exists()).toBe(true)   // 管理员:有添加成员
    expect(w.find('[data-testid="prj-access-tab-tokens"]').exists()).toBe(true)
    w.unmount()

    // 普通成员:成员页签可读(授权体系切片 1g 前只对项目管理员显示,与后端不一致),
    // 但没有管理动作;tokens 页签按权限隐藏,promotions 可见
    const { w: w2 } = await mountLayout('/projects/7/access', ctxOf({ id: 7 }))
    expect(w2.find('[data-testid="prj-access-tab-members"]').exists()).toBe(true)
    expect(w2.find('[data-testid="prj-members-panel"]').exists()).toBe(true)
    expect(w2.find('[data-testid="prj-add-open"]').exists()).toBe(false)
    expect(w2.find('[data-testid="prj-access-tab-promotions"]').exists()).toBe(true)
    expect(w2.find('[data-testid="prj-access-tab-tokens"]').exists()).toBe(false)
    w2.unmount()
  })

  it('公共项目:场景模块与普通/私有同一套项目列表(按 projectId 取数);不再挂公共页,项目内无模块页签', async () => {
    const { w } = await mountLayout('/projects/1/scenarios', ctxOf({ id: 1, kind: 'public', name: '公共' }))
    await flushPromises()
    // 0b8440af:公共项目不再 embedded 公共页(同步组件,无动态 import 可等)
    expect(w.find('[data-testid="pub-search"]').exists()).toBe(false)
    // 走项目 API:按 projectId 边界取数;公共页的 visibility=public 拉取不再发生
    expect(composerApi.listProjectScenarios).toHaveBeenCalledWith(
      1, expect.objectContaining({ page: 1 }))
    expect(composerApi.listScenarios).not.toHaveBeenCalled()
    expect(w.find('[data-testid="prj-scen-new"]').exists()).toBe(false)  // 公共不可直建
    expect(w.find('[data-testid="prj-tabs"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-module-content"]').exists()).toBe(true)
    w.unmount()
  })

  it('集成模块执行入口受 execution 能力约束:Public(能力关)只留详情', async () => {
    vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue([
      { id: 42, name: '每日凌晨冒烟', ownerId: 1, mine: true, canManage: true,
        visibility: 'project', projectId: 1, targetType: 'scenario', scenarioId: 'sc-1',
        suiteId: null, schemeId: null, targetSystem: 'fin', triggerCron: '',
        cronText: '每天 02:00', resultPolicy: '', cardTemplate: '', removed: false,
        instance: { state: 'running', enabled: true, lastRunAt: null, lastError: '',
          pausedReason: '', nextRunAt: null, failStreak: 0, runStatus: 'ok',
          checkStatus: 'none', checkMessage: '', checkChangedAt: null } },
    ] as never)
    const { w } = await mountLayout('/projects/1/integrations', ctxOf({ id: 1, kind: 'public', name: '公共' }))
    await flushPromises()
    expect(w.find('[data-testid="prj-task-run-42"]').exists()).toBe(false)   // 执行关
    expect(w.find('[data-testid="prj-task-detail-42"]').exists()).toBe(true) // 详情在
    w.unmount()
  })

  it('context 404 not_found:项目级失效错误态(切片 10 store 接线)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(
      new ApiError(404, 'not_found', 'Not Found'))
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice', role: 'user' } as never
    const router = makeRouter()
    await router.push('/projects/99/scenarios')
    await router.isReady()
    const w = mount(ProjectLayout, { global: { plugins: [router] } })
    await flushPromises()
    expect(w.text()).toContain('项目不存在或已无权访问')
    w.unmount()
  })

  it('场景集模块:项目路径拉取 + 在本项目新建走 createProjectSuite(切片 12)', async () => {
    vi.mocked(suitesApi.createProjectSuite).mockResolvedValue(
      { suiteId: 11, name: 'x', isDraft: false } as never)
    const { w } = await mountLayout('/projects/7/suites', MINE_ADMIN_CTX)
    expect(suitesApi.listProjectSuites).toHaveBeenCalledWith(
      7, expect.objectContaining({ page: 1 }))
    await w.find('[data-testid="prj-suite-new"]').trigger('click')
    await flushPromises()
    expect(suitesApi.createProjectSuite).toHaveBeenCalledWith(7)
    w.unmount()
  })

  it('集成模块:项目路径列表(切片 12);执行入口受 execution 能力约束', async () => {
    const { w } = await mountLayout('/projects/7/integrations', MINE_ADMIN_CTX)
    expect(integrationApi.listProjectIntegrationTasks).toHaveBeenCalledWith(7)
    w.unmount()
  })

  it('settings 模块:默认环境写面 = PATCH /projects/{id}/settings(切片 7 唯一写面)', async () => {
    const settings = { projectId: 7, defaultEnvironmentId: 7, defaultEnvironmentName: 'dev' }
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue(settings)
    const patchSettings = vi.mocked(projectsApi.patchProjectSettings)
      .mockResolvedValue(settings)
    const envApi = await import('@/api/environments')
    vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([
      { id: 7, name: 'dev', description: '', lines: {}, owner_id: null, is_default: true },
    ] as never)
    vi.mocked(projectsApi.getProject).mockResolvedValue(MINE as never)
    const { w } = await mountLayout('/projects/7/settings', MINE_ADMIN_CTX)
    await flushPromises()
    const sel = w.find('[data-testid="prj-settings-env-select"]')
    expect((sel.element as HTMLSelectElement).value).toBe('7')
    await sel.setValue('7')
    await w.find('[data-testid="prj-settings-env-save"]').trigger('click')
    await flushPromises()
    expect(patchSettings).toHaveBeenCalledWith(7, { defaultEnvironmentId: 7 })
    // 旧 PATCH /projects/{id} 不再携带 defaultEnvironmentId(422 面)
    expect(projectsApi.patchProject).not.toHaveBeenCalled()
    w.unmount()
  })

  it('exec-configs 模块:列表走切片 7 项目路径', async () => {
    const execApi = await import('@/api/execConfigs')
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([])
    const { w, router } = await mountLayout('/projects/7/exec-configs', MINE_ADMIN_CTX)
    await flushPromises()
    expect(execApi.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    // carry/装配面(旧 config 页签的 Carry 部分)同模块、自有页签(多用户执行改造第一批)
    await router.push('/projects/7/exec-configs?tab=carry')
    await flushPromises()
    expect(w.find('[data-testid="prj-carry-section"]').exists()).toBe(true)
    w.unmount()
  })
})

// ── 行级形态回归(自 ProjectDetailView stitch 重建迁移)────────────
describe('ProjectLayout — 模块内容行级形态(2026-11-18 stitch 迁移)', () => {
  const SCEN = {
    meta: {
      scenarioId: 'sc-1', name: '订单创建', description: '下单主链路', module: '订单',
      priority: 1, author: 'alice', owner: 'alice', tags: [] as string[], system: ['fin'],
      updateTime: '2026-11-01T10:00:00Z',
    },
    dataSetCount: 1, schemeCount: 0, stepCount: 3, varCount: 0,
    tags: ['回归'], starred: false, visibility: 'private' as const, projectId: 7,
    // 行级能力位(后端下发;行菜单只消费它):私有空间属主
    capabilities: {
      edit: true, schemes: true, run: true, export: true, exportByScheme: true,
      copy: true, share: true, promote: true, publish: true,
      unpublish: false, transfer: false, delete: true,
    },
    hasPublicCopy: false,
  }
  const SUITE = {
    suiteId: 11, name: '电商主链路', description: '正向交易回归', visibility: 'private',
    projectId: 7, mode: 'chain', memberCount: 5, rev: 1, isDraft: true,
    // 行级能力位(后端下发):私有空间属主
    capabilities: { edit: true, run: true, copy: true, share: true, promote: true,
      publish: true, unpublish: false, transfer: false, delete: true },
    hasPublicCopy: false,
    createdAt: null, updatedAt: null, latestRun: { passed: 3, failed: 0 }, ownerName: 'alice',
  }
  const TASK = {
    id: 42, name: '每日凌晨冒烟', ownerId: 1, mine: true, canManage: true,
    visibility: 'project', projectId: 7, targetType: 'scenario', scenarioId: 'sc-1', suiteId: null,
    schemeId: null, targetSystem: 'fin', triggerCron: '', cronText: '每天 02:00', resultPolicy: '',
    cardTemplate: '', removed: false,
    instance: {
      state: 'running', enabled: true, lastRunAt: null, lastError: '', pausedReason: '',
      nextRunAt: '2026-11-19T02:00:00Z', failStreak: 0, runStatus: 'ok', checkStatus: 'none',
      checkMessage: '', checkChangedAt: null,
    },
  }

  async function mountModule(module: string, mocks: {
    scen?: unknown; suite?: unknown; task?: unknown[];
  }) {
    if (mocks.scen !== undefined) {
      vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
        { items: [mocks.scen], total: 1, page: 1, pageSize: 20 } as never)
    }
    if (mocks.suite !== undefined) {
      vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
        { items: [mocks.suite], total: 1, page: 1, pageSize: 12 } as never)
    }
    if (mocks.task !== undefined) {
      vi.mocked(integrationApi.listProjectIntegrationTasks).mockResolvedValue(mocks.task as never)
    }
    return mountLayout(`/projects/7/${module}`, MINE_ADMIN_CTX)
  }

  it('头卡已移出项目页:无执行历史/监控指标按钮(执行历史退役,监控指标在侧栏项目节)', async () => {
    const { w } = await mountModule('scenarios', { scen: SCEN })
    expect(w.find('[data-testid="prj-head"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-history"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-metrics"]').exists()).toBe(false)
    w.unmount()
  })

  it('场景模块行级:星标/筛选面/分组/⋯ 执行走 数据集全集 + 无 schemeId', async () => {
    const { w } = await mountModule('scenarios', { scen: SCEN })
    expect(w.find('[data-testid="prj-scen-name-sc-1"]').text()).toBe('订单创建')
    expect(w.find('.star-btn').exists()).toBe(true)
    // A 级批次:筛选面 = 共享骨架(FilterPopover + FilterGroups + 仅看关注)
    expect(w.find('[data-testid="filter-trigger"]').exists()).toBe(true)
    expect(w.find('[data-testid="filter-groups"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-scen-starred"]').exists()).toBe(true)
    expect(w.text()).toContain('P1')
    expect(w.text()).toContain('回归')
    // 切片 12:列表与 facets 都走项目路径(项目域 = 7)
    expect(composerApi.listProjectScenarios).toHaveBeenCalledWith(
      7, expect.objectContaining({ page: 1 }))
    expect(vi.mocked(composerApi.fetchProjectScenarioFacets).mock.calls.every(
      (c) => c[0] === 7)).toBe(true)
    // ⋯ 菜单 teleport 到 body:执行 = listDataSets 全集 + 项目 execute 面
    await w.find('[data-testid="prj-scen-more-sc-1"]').trigger('click')
    await flushPromises()
    const run = document.body.querySelector('[data-testid="prj-scen-run-sc-1"]') as HTMLElement
    expect(run).toBeTruthy()
    run.click()
    await flushPromises()
    expect(composerApi.executeProjectScenario).toHaveBeenCalledWith(
      7, 'sc-1', { dataSetIds: ['d1'] })
    w.unmount()
  })

  it('场景集模块卡片流:模式/草稿/统计/发布者;执行先过预检再走 runSuite', async () => {
    const { w } = await mountModule('suites', { suite: SUITE })
    const card = w.find('[data-testid="prj-suite-11"]')
    expect(card.exists()).toBe(true)
    expect(card.text()).toContain('串联编排')
    expect(card.text()).toContain('草稿')
    expect(card.text()).toContain('过 3 / 败 0')
    expect(card.text()).toContain('alice')
    // 点「▶ 执行」先开预检(查依赖 / 凭证 / 估算 / 在途冲突),不直接发起
    await w.find('[data-testid="prj-suite-run-11"]').trigger('click')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(11, undefined, undefined, undefined, undefined)   // 缺省个人凭证
    expect(suitesApi.runSuite).not.toHaveBeenCalled()
    const start = document.body.querySelector('[data-testid="suite-preflight-run"]') as HTMLElement
    expect(start).toBeTruthy()
    start.click()
    await flushPromises()
    expect(suitesApi.runSuite).toHaveBeenCalledWith(11, { credentialSource: 'personal' }, { inputCredential: 'A.sig', suiteRev: 1 })
    w.unmount()
  })

  it('集成模块任务表:TASK 标识 / Cron 触发徽章 / 下次触发 / 状态', async () => {
    const { w } = await mountModule('integrations', { task: [TASK] })
    const row = w.find('[data-testid="prj-task-42"]')
    expect(row.exists()).toBe(true)
    expect(row.text()).toContain('TASK-42')
    expect(row.text()).toContain('定时调度 (Cron)')
    expect(row.text()).toContain('下次')
    expect(row.text()).toContain('运行中')
    w.unmount()
  })

  it('集成模块:状态筛选 Tab + 搜索(客户端)', async () => {
    const paused = { ...TASK, id: 43, name: '契约校对', instance: {
      ...TASK.instance, state: 'paused', nextRunAt: null,
    } }
    const { w } = await mountModule('integrations', { task: [TASK, paused] })
    expect(w.find('[data-testid="prj-task-filter-all"]').text()).toContain('2')
    expect(w.find('[data-testid="prj-task-filter-running"]').text()).toContain('1')
    expect(w.find('[data-testid="prj-task-filter-paused"]').text()).toContain('1')

    await w.find('[data-testid="prj-task-filter-paused"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-task-42"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-43"]').exists()).toBe(true)

    await w.find('[data-testid="prj-task-filter-all"]').trigger('click')
    await w.find('[data-testid="prj-task-q"]').setValue('TASK-43')
    await flushPromises()
    expect(w.find('[data-testid="prj-task-42"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-43"]').exists()).toBe(true)
    w.unmount()
  })
})

// ── 卡片 ⋯ 的归档 / 恢复(行操作梳理「新增 6」):各读 behaviors 里自己那一个键 ──
// 表 C 把生命周期档求进位:project.archive 仅活跃时为真、project.restore 仅归档时
// 为真 —— 两项不同时出现。此前归档只能进设置页找,归档项目在列表上没有任何标记。
describe('ProjectsView — 卡片 ⋯ 的归档与恢复', () => {
  const inBody = (tid: string) => document.body.querySelector(`[data-testid="${tid}"]`)
  function clickInBody(tid: string): void {
    const el = inBody(tid)
    if (!(el instanceof HTMLElement)) throw new Error(`body 里找不到 ${tid}`)
    el.click()
  }
  /** 活跃的项目管理员行:归档位为真 */
  const LIVE = (over: Record<string, unknown> = {}) => ({
    ...MINE, id: 61, name: '结算项目', myRole: 'admin', status: 'active',
    behaviors: { 'project.read': true, 'project.update': true, 'project.archive': true },
    ...over,
  })
  /** 已归档的项目管理员行:恢复位为真,扩张档的位已冻结 */
  const ARCHIVED = (over: Record<string, unknown> = {}) => ({
    ...MINE, id: 62, name: '旧项目', myRole: 'admin', status: 'archived',
    behaviors: { 'project.read': true, 'project.restore': true, 'project.delete': true },
    ...over,
  })

  beforeEach(() => {
    vi.mocked(confirmAction).mockReset()
    vi.mocked(refreshProjectNames).mockClear()
  })

  it('归档只在活跃且 project.archive 为真的卡上;恢复只在归档且 project.restore 为真的卡上', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([
      PUB, LIVE(), ARCHIVED(),
      // 普通成员:两位都没有
      { ...MINE, id: 63, myRole: 'member', behaviors: { 'project.read': true } },
      // 只有归档位、别的都没有的行:⋯ 也得出(否则这一位没有入口)
      { ...MINE, id: 64, myRole: 'admin', behaviors: { 'project.archive': true } },
    ] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    const items = async (id: number) => {
      await w.find(`[data-testid="prj-more-${id}"]`).trigger('click')
      await flushPromises()
      return {
        archive: inBody(`prj-archive-${id}`) !== null,
        restore: inBody(`prj-restore-${id}`) !== null,
        archiveText: inBody(`prj-archive-${id}`)?.textContent?.trim(),
        restoreText: inBody(`prj-restore-${id}`)?.textContent?.trim(),
      }
    }
    expect(await items(61)).toMatchObject({ archive: true, restore: false, archiveText: '归档项目' })
    expect(await items(62)).toMatchObject({ archive: false, restore: true, restoreText: '恢复为活跃' })
    // 普通成员:整卡不出 ⋯
    expect(w.find('[data-testid="prj-more-63"]').exists()).toBe(false)
    expect(await items(64)).toMatchObject({ archive: true, restore: false })
    w.unmount()
  })

  it('归档的项目在卡片上带「已归档」标记;活跃的卡没有', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([LIVE(), ARCHIVED()] as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    expect(w.find('[data-testid="prj-card-62"] [data-testid="prj-archived-badge"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-card-62"]').text()).toContain('已归档')
    expect(w.find('[data-testid="prj-card-61"] [data-testid="prj-archived-badge"]').exists()).toBe(false)
    w.unmount()
  })

  it('归档:确认 → 调接口 → 刷新列表与项目名表;取消确认则什么都不做', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, LIVE()] as never)
    vi.mocked(projectsApi.archiveProject).mockReset()
    vi.mocked(projectsApi.archiveProject).mockResolvedValue(LIVE({ status: 'archived' }) as never)
    vi.mocked(confirmAction).mockResolvedValue(false)
    let w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-more-61"]').trigger('click')
    await flushPromises()
    clickInBody('prj-archive-61')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0]![0]).toContain('归档后冻结新写入与执行,可随时恢复')
    expect(projectsApi.archiveProject).not.toHaveBeenCalled()
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    w = await mountView(ProjectsView, { isAdmin: false })
    const loads = vi.mocked(projectsApi.listProjects).mock.calls.length
    await w.find('[data-testid="prj-more-61"]').trigger('click')
    await flushPromises()
    clickInBody('prj-archive-61')
    await flushPromises()
    expect(projectsApi.archiveProject).toHaveBeenCalledWith(61)
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(loads + 1)
    expect(toast.success).toHaveBeenCalledWith('项目已归档')
    expect(refreshProjectNames).toHaveBeenCalled()
    w.unmount()
  })

  it('恢复:不经确认 → 调接口 → 刷新列表与项目名表', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, ARCHIVED()] as never)
    vi.mocked(projectsApi.restoreProject).mockResolvedValue(
      ARCHIVED({ status: 'active' }) as never)
    const w = await mountView(ProjectsView, { isAdmin: false })
    const loads = vi.mocked(projectsApi.listProjects).mock.calls.length
    await w.find('[data-testid="prj-more-62"]').trigger('click')
    await flushPromises()
    clickInBody('prj-restore-62')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(projectsApi.restoreProject).toHaveBeenCalledWith(62)
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(loads + 1)
    expect(toast.success).toHaveBeenCalledWith('项目已恢复为活跃')
    expect(refreshProjectNames).toHaveBeenCalled()
    w.unmount()
  })

  it('归档失败:错误走 showError,不刷新列表,不抛未处理异常', async () => {
    vi.mocked(projectsApi.listProjects).mockResolvedValue([PUB, LIVE()] as never)
    vi.mocked(projectsApi.archiveProject).mockReset()
    vi.mocked(projectsApi.archiveProject).mockRejectedValue(new Error('project_not_active'))
    vi.mocked(confirmAction).mockResolvedValue(true)
    const { showError } = await import('@/utils/errorFallback')
    const w = await mountView(ProjectsView, { isAdmin: false })
    await w.find('[data-testid="prj-more-61"]').trigger('click')
    await flushPromises()
    clickInBody('prj-archive-61')
    await flushPromises()
    expect(showError).toHaveBeenCalledWith('归档项目', undefined, 'project_not_active')
    expect(projectsApi.listProjects).toHaveBeenCalledTimes(1)
    w.unmount()
  })
})
