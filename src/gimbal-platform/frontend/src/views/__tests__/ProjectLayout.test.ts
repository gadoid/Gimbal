/**
 * ProjectLayout — 切片 11 钉子(UPC M4;计划表「11 · ProjectLayout」)。
 *
 * 验收逐条:
 *  - 「切模块与恢复深链接时项目与页签一致」:守卫同步重定向(旧 ?tab=
 *    深链 → 模块路径;registry 外模块段剥回)+ Layout 在 context 就绪后
 *    按能力落位(裸路径落首个可见模块;目标模块对该 kind 不可见时原地
 *    说明、URL 不动 —— 授权体系切片 2c 前是静默落首个可见模块;legacy
 *    ?tab=config 按 kind 分派 settings/exec-configs)。
 *  - 「未保存草稿保持正确归属」:模块/页签切换不触离开守卫,草稿归属
 *    不变;离开项目路由时该项目有未保存草稿须确认;其它项目的草稿
 *    不拦。
 *
 * 门禁与错误态(切片 10 store 的消费侧):授权请求在途不渲染任何缓存
 * 内容;404 not_found 项目级失效错误态(草稿随失效定点清);其余失败
 * 可重试。
 *
 * 用真实路由表(router/index.ts 的 routes + beforeEach)钉守卫行为。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import router from '@/router'
import { PROJECT_MODULES } from '@/router/projectModules'
import * as projectsApi from '@/api/projects'
import * as execApi from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { dialogState, acceptDialog, cancelDialog } from '@/utils/confirmAction'
import type { ProjectContext } from '@/api/projects'

// 真实路由表 + ProjectLayout 七模块懒加载:首例导航现转整条模块图
// (单跑首例 ≈0.7s,全量并发 fork 争抢时实测 4s+,5s 默认超时偶发击穿
// —— 击穿后共享的真实 router 停在半途导航,后续用例连锁报
// Invalid route component)。档位同 Auths.newSlot → 20s;只作用本文件
// (forks 池每文件独立进程,不外溢)。
vi.setConfig({ testTimeout: 20000 })

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getProject: vi.fn().mockResolvedValue({ id: 0, name: '', kind: 'normal', description: '', memberCount: 0, myRole: null }),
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
  listProjectBindings: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  fetchScenarioFacets: vi.fn().mockResolvedValue({
    modules: [], systems: [], tags: [], authors: [], priorities: [],
  }),
}))
vi.mock('@/api/scenario-filter-groups', () => ({
  listFilterGroups: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/suites', () => ({
  listSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  createSuite: vi.fn(),
  runSuite: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/integration', () => ({
  listIntegrationTasks: vi.fn().mockResolvedValue([]),
  runIntegrationTask: vi.fn().mockResolvedValue({ executionId: 1 }),
}))
vi.mock('@/api/executions', () => ({
  // OverviewModule 项目动态(§3.2:执行结果时间线)
  listExecutions: vi.fn().mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 20, failedTotal: 0 }),
}))
vi.mock('@/api/execConfigs', () => ({
  listProjectExecConfigs: vi.fn().mockResolvedValue([]),
  listExecConfigs: vi.fn().mockResolvedValue([]),
  createProjectExecConfig: vi.fn(),
  deleteProjectExecConfig: vi.fn(),
  setDefaultProjectExecConfig: vi.fn(),
}))
vi.mock('@/api/carry', () => ({
  getDefaults: vi.fn().mockResolvedValue({}),
  getBindings: vi.fn().mockResolvedValue({}),
  getDrift: vi.fn().mockResolvedValue({ services: [], plateReachable: true }),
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
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

/** context fixtures:normal(全能力)/ private(access 关)/ public(仅
 *  场景/套件/carry/integrations)。 */
function ctxOf(id: number, kind: 'normal' | 'private' | 'public' = 'normal',
  partial: Partial<ProjectContext> = {}): ProjectContext {
  const caps: Record<string, Record<string, boolean>> = {
    normal: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: true, project_carry: true, project_default_environment: true,
      project_exec_config: true, project_credential_pool: true, project_token: true,
      execution: true, member_management: true, project_lifecycle: true,
    },
    private: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: true, project_carry: true, project_default_environment: true,
      project_exec_config: true, project_credential_pool: false, project_token: false,
      execution: true, member_management: false, project_lifecycle: true,
    },
    public: {
      scenario: true, suite: true, report_definition: true, integration_template: true,
      account_combo: false, project_carry: true, project_default_environment: false,
      project_exec_config: false, project_credential_pool: false, project_token: false,
      execution: false, member_management: false, project_lifecycle: false,
    },
  }
  return {
    id, uid: `pc-${id}`, kind,
    name: kind === 'public' ? '公共' : '我的项目',
    isDefault: kind === 'private', status: 'active',
    effectivePermissions: {
      'project.read': true, 'content.create': true, 'content.write': true, 'execute': true,
      'member.manage': kind === 'normal', 'project.update': true,
      'project.delete': false, 'token.manage': kind === 'normal',
      'public.govern': false, 'credential.manage': true,
    },
    capabilities: caps[kind],
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...partial,
  }
}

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

/** 挂载宿主(router-view 内):组件级 onBeforeRouteLeave 只在 matched
 *  record 上下文注册 —— 裸 mount 不进 router-view 守卫不生效。 */
const hosts: Array<{ unmount: () => void }> = []
async function mountAt(path: string): Promise<void> {
  const host = mount({ template: '<router-view />' }, {
    global: { plugins: [router] }, attachTo: document.body,
  })
  hosts.push(host)
  await router.push(path)
  await flushPromises()
}

beforeEach(async () => {
  setActivePinia(createPinia())
  login()
  dialogState.current = null
  vi.mocked(projectsApi.getProjectContext).mockReset()
})

afterEach(() => {
  for (const h of hosts) h.unmount()
  hosts.length = 0
  document.body.innerHTML = ''
})

// ── 守卫:旧 ?tab= 深链 → 模块路径(重定向在守卫处理)──────────────
describe('守卫重定向(计划模块表「旧路由 → 去向」)', () => {
  it('?tab=members → /projects/:id/access?tab=members(页签保留)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await router.push('/projects/7?tab=members')
    await router.isReady()
    expect(router.currentRoute.value.fullPath).toBe('/projects/7/access?tab=members')
  })

  it('?tab=tasks → /projects/:id/integrations?tab=tasks', async () => {
    await router.push('/projects/7?tab=tasks')
    await router.isReady()
    expect(router.currentRoute.value.fullPath).toBe('/projects/7/integrations?tab=tasks')
  })

  it('?tab=config → settings(Layout 再按能力分派)', async () => {
    await router.push('/projects/7?tab=config')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/projects/7/settings')
    expect(router.currentRoute.value.query.tab).toBe('config') // legacy 标记留给 Layout
  })

  it('registry 外模块段剥回裸路径(不猜;Layout 落首个可见模块)', async () => {
    await router.push('/projects/7/bogus')
    await router.isReady()
    expect(router.currentRoute.value.path).toBe('/projects/7')
  })

  it('旧模块段 account-combos → 执行配置中心的 combos 页签,其余 query 原样带走(改造计划 S06)', async () => {
    await router.push('/projects/7/account-combos?sel=42&f=sys%3Aerp')
    await router.isReady()
    const r = router.currentRoute.value
    expect(r.path).toBe('/projects/7/exec-configs')
    expect(r.query).toEqual({ sel: '42', f: 'sys:erp', tab: 'combos' })
  })

  it('旧模块段:原 query 里已有的 tab 被页签目标覆盖(不能落到别的页签)', async () => {
    await router.push('/projects/7/account-combos?tab=exec')
    await router.isReady()
    expect(router.currentRoute.value.query).toEqual({ tab: 'combos' })
  })
})

// ── Layout 落位修正(context 就绪后按能力)────────────────────────
describe('落位修正:裸路径 / kind 不可见 / legacy config', () => {
  it('裸路径 → ready 后落概览(registry 首位 = overview;V1.2 §1)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/overview')
  })

  it('目标模块对该 kind 不可见 → 原地说明缺哪些能力 + 出口,URL 不动(private 的 access)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(5, 'private'))
    await mountAt('/projects/5/access')
    await flushPromises()
    // 授权体系切片 2c(方案 §5.6):此前静默改落首个可见模块
    expect(router.currentRoute.value.path).toBe('/projects/5/access')
    const box = document.body.querySelector('[data-testid="prj-module-unavailable"]')
    expect(box?.textContent).toContain('此项目没有「成员与令牌」模块')
    expect(box?.textContent).toContain('「成员管理」或「项目令牌」')
    expect(box?.textContent).toContain('(私有空间)没有开放')
    expect(document.body.querySelector('[data-testid="prj-module-content"]')).toBeNull()
    // 出口 = 首个可见模块(registry 首位 = 概览)
    const go = document.body.querySelector<HTMLAnchorElement>('[data-testid="prj-goto-visible"]')
    expect(go?.getAttribute('href')).toBe('/projects/5/overview')
    expect(go?.textContent).toContain('去概览')
    go?.click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/5/overview')
    expect(document.body.querySelector('[data-testid="prj-module-unavailable"]')).toBeNull()
  })

  it('public:settings 不可见 → 原地说明;legacy config → exec-configs(Carry 保留)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(1, 'public'))
    await mountAt('/projects/1/settings')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/1/settings')
    expect(document.body.querySelector('[data-testid="prj-module-unavailable"]')?.textContent)
      .toContain('「项目默认环境」或「项目生命周期」')

    await router.push('/projects/1?tab=config')
    await flushPromises()
    // public:默认环境能力关、Carry 开 → 旧 config 的 Carry 落位
    expect(router.currentRoute.value.path).toBe('/projects/1/exec-configs')
  })

  it('可见模块照常渲染,不出说明块(normal 的 access)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/access')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/access')
    expect(document.body.querySelector('[data-testid="prj-module-unavailable"]')).toBeNull()
    // AccessModule 是多根片段,Layout 上的 data-testid 落不到根 —— 认它自己的页签条
    expect(document.body.querySelector('[data-testid="prj-access-tabs"]')).not.toBeNull()
  })

  it('normal:legacy config 落 settings(默认环境部分),legacy 标记清除', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7?tab=config')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/settings')
    expect(router.currentRoute.value.query.tab).toBeUndefined()
  })
})

// ── ready 门与错误态(切片 10 store 消费侧)────────────────────────
describe('ready 门与错误态', () => {
  it('授权请求在途:不渲染任何缓存内容(骨架占位,无模块内容)', async () => {
    let resolveCtx!: (v: ProjectContext) => void
    vi.mocked(projectsApi.getProjectContext).mockImplementation(
      () => new Promise<ProjectContext>((res) => { resolveCtx = res }))
    await mountAt('/projects/7/scenarios')
    const store = useProjectStore()
    const loading = document.querySelector('[data-testid="prj-loading"]')!
    expect(loading).toBeTruthy()
    // 防抖:在途态是「与模块页同形」的骨架(页头 / 工具条 / 表格行),不再是一行文字
    expect(loading.getAttribute('aria-busy')).toBe('true')
    expect(loading.textContent).toContain('正在载入项目…')
    expect(loading.querySelectorAll('.prj-skeleton .ps-row').length).toBe(6)
    expect(loading.querySelector('.ps-head')).not.toBeNull()
    expect(loading.querySelector('.ps-toolbar')).not.toBeNull()
    expect(store.currentContext).toBeNull() // ready 前 context 读不到
    expect(document.querySelector('[data-testid="prj-module-content"]')).toBeNull()
    expect(document.querySelector('[data-testid="prj-tabs"]')).toBeNull()
    resolveCtx(ctxOf(7))
    await flushPromises()
    expect(store.currentContext?.name).toBe('我的项目')
    expect(document.querySelector('[data-testid="prj-tabs"]')).toBeNull()
    expect(document.querySelector('[data-testid="prj-module-content"]')).toBeTruthy()
  })

  it('context 404 not_found:项目级失效错误态 + 该项目草稿定点清除', async () => {
    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(
      new ApiError(404, 'not_found', 'nf'))
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 7)
    await mountAt('/projects/7/scenarios')
    expect(document.body.textContent).toContain('项目不存在或已无权访问')
    expect(drafts.draft).toBeNull() // 失效定点清(切片 10 invalidateProject)
  })

  it('其余失败:错误态可重试(leave+enter 重取,404 不走这)', async () => {
    vi.mocked(projectsApi.getProjectContext)
      .mockRejectedValueOnce(new ApiError(503, 'upstream', 'boom'))
      .mockResolvedValueOnce(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    const host = document.querySelector('[data-testid="prj-load-failed"]')
    expect(host).toBeTruthy()
    ;(document.querySelector('[data-testid="prj-retry"]') as HTMLElement).click()
    await flushPromises()
    expect(useProjectStore().currentContext?.name).toBe('我的项目')
    expect(document.querySelector('[data-testid="prj-module-content"]')).toBeTruthy()
  })

  it('项目页不再渲染头卡:项目名/logo/统计项已移入侧栏,页面也不再拉统计', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    for (const tid of ['prj-head', 'prj-detail-name', 'prj-avatar', 'prj-stats',
      'prj-vis-badge', 'prj-meta', 'prj-history', 'prj-metrics']) {
      expect(document.querySelector(`[data-testid="${tid}"]`)).toBeNull()
    }
    expect(document.querySelector('[data-testid="prj-module-content"]')).toBeTruthy()
    // 统计拉取随头卡迁入侧栏身份区:项目页零统计请求(侧栏不在本宿主内)
    expect(projectsApi.getProject).not.toHaveBeenCalled()
  })
})

// ── 列表型模块固定骨架:registry frame 标记 → 根挂 .list-frame ─────────
describe('列表型模块固定骨架(registry frame 标记)', () => {
  it('带标记的恰是四个列表型模块;场景库模块根挂 list-frame,分页条落底栏', async () => {
    // 账户组合并入执行配置中心(改造计划 S06):不再是带 frame 标记的独立模块,
    // 它的页签激活时由 Layout 另判(见下一例)
    expect(PROJECT_MODULES.filter((m) => m.frame).map((m) => m.key)).toEqual([
      'scenarios', 'suites', 'integrations', 'access',
    ])
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    expect(document.querySelector('section.slib.p-layout')!.classList.contains('list-frame')).toBe(true)
    expect(document.querySelector('[data-testid="prj-module-content"]')).toBeTruthy()
    expect(document.querySelector('.list-frame__foot [data-testid="pager"]')).toBeTruthy()
  })

  it('概览不带标记:根不挂 list-frame(保持整页滚动)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/overview')
    expect(document.querySelector('section.slib.p-layout')!.classList.contains('list-frame')).toBe(false)
  })

  it('执行配置中心的其余页签整页滚动;「账户组合」页签激活时根挂 list-frame(S06)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/exec-configs')
    expect(document.querySelector('section.slib.p-layout')!.classList.contains('list-frame')).toBe(false)
    await router.push('/projects/7/exec-configs?tab=combos')
    await flushPromises()
    expect(document.querySelector('section.slib.p-layout')!.classList.contains('list-frame')).toBe(true)
    // 页签条在前、组合模块在后,模块根挂 list-frame__fill(头 / 滑轨体 / 分页底栏各就各位;
    // 测试环境里 <Transition> 是占位元素,父子里外关系以真实渲染为准,这里只看次序与类)
    const tabs = document.querySelector('[data-testid="prj-xc-tabs"]')!
    const section = document.querySelector('[data-testid="prj-acb-section"]')!
    expect(tabs.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(section.classList.contains('list-frame__fill')).toBe(true)
  })
})

// ── 改造计划 S06:账户组合并入执行配置中心 ───────────────────────────
describe('执行配置中心(S06:账户组合并入,按页签能力显示)', () => {
  it('模块表:七个模块,「执行配置中心」的可见 = 各页签能力的并集', () => {
    expect(PROJECT_MODULES.map((m) => m.key)).toEqual([
      'overview', 'scenarios', 'suites', 'exec-configs', 'integrations', 'settings', 'access',
    ])
    const center = PROJECT_MODULES.find((m) => m.key === 'exec-configs')!
    expect(center.label).toBe('执行配置中心')
    expect(center.caps).toEqual([
      'project_exec_config', 'project_carry', 'project_credential_pool', 'account_combo',
    ])
    // 只有组合能力 / 只有项目凭证池能力,中心照样可见
    expect(center.visible({ account_combo: true })).toBe(true)
    expect(center.visible({ project_credential_pool: true })).toBe(true)
    expect(center.visible({})).toBe(false)
  })

  it('旧路径落到组合页签:页签高亮、组合模块整段在、页根挂 list-frame', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/account-combos')
    expect(router.currentRoute.value.fullPath).toBe('/projects/7/exec-configs?tab=combos')
    const tab = document.querySelector('[data-testid="prj-xc-tab-combos"]') as HTMLElement
    expect(tab).toBeTruthy()
    expect(tab.classList.contains('on')).toBe(true)
    expect(document.querySelector('[data-testid="prj-acb-section"]')).toBeTruthy()
    expect(document.querySelector('[data-testid="prj-xc-section"]')).toBeNull() // 执行配置页签没在场上
    // 页签顺序(收敛稿 §2.1):执行配置｜账户组合｜项目凭证｜Carry｜资源检查
    const labels = [...document.querySelectorAll('[data-testid="prj-xc-tabs"] .tab')].map((t) => t.textContent?.trim())
    expect(labels).toEqual(['执行配置', '账户组合', '项目凭证', 'Carry', '资源检查'])
  })

  it('页签切换:?tab=combos ↔ 其余页签,组合页签的选中项不进别的页签', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/exec-configs?tab=combos')
    expect(document.querySelector('[data-testid="prj-acb-section"]')).toBeTruthy()
    ;(document.querySelector('[data-testid="prj-xc-tab-exec"]') as HTMLElement).click()
    await flushPromises()
    expect(router.currentRoute.value.query.tab).toBe('exec')
    expect(document.querySelector('[data-testid="prj-acb-section"]')).toBeNull()
    expect(document.querySelector('[data-testid="prj-xc-section"]')).toBeTruthy()
  })

  it('没有账户组合能力的项目(public):旧路径照常改写,落首个可见页签,不挂 list-frame', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'public'))
    await mountAt('/projects/7/account-combos')
    expect(router.currentRoute.value.fullPath).toBe('/projects/7/exec-configs?tab=combos')
    expect(document.querySelector('[data-testid="prj-xc-tab-combos"]')).toBeNull()
    expect(document.querySelector('[data-testid="prj-acb-section"]')).toBeNull()
    expect(document.querySelector('[data-testid="prj-carry-section"]')).toBeTruthy()
    expect(document.querySelector('section.slib.p-layout')!.classList.contains('list-frame')).toBe(false)
  })

  it('仅有组合权限的成员:中心可见、只有「账户组合」页签并落在它上面;配置 / 凭证 / Carry 页签都不出', async () => {
    const ctx = ctxOf(7, 'normal', {
      capabilities: { scenario: true, execution: true, account_combo: true },
    })
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctx)
    await mountAt('/projects/7/exec-configs')
    expect(document.querySelector('[data-testid="prj-module-unavailable"]')).toBeNull()
    const labels = [...document.querySelectorAll('[data-testid="prj-xc-tabs"] .tab')].map((t) => t.textContent?.trim())
    expect(labels).toEqual(['账户组合'])
    expect(document.querySelector('[data-testid="prj-xc-tab-combos"]')!.classList.contains('on')).toBe(true)
    expect(document.querySelector('[data-testid="prj-acb-section"]')).toBeTruthy()
    expect(document.querySelector('[data-testid="prj-xc-section"]')).toBeNull()
  })

  it('五项能力都没有的项目:中心不可见,原地说明缺哪些能力', async () => {
    const ctx = ctxOf(7, 'normal', { capabilities: { scenario: true, execution: true } })
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctx)
    await mountAt('/projects/7/exec-configs')
    const blocked = document.querySelector('[data-testid="prj-module-unavailable"]')
    expect(blocked).toBeTruthy()
    expect(blocked!.textContent).toContain('执行配置中心')
  })
})

// ── 改造计划 S06:项目页顶部的工作选择栏 ─────────────────────────────
describe('项目页顶部的工作选择栏(S06:切换只在这里)', () => {
  it('可执行的项目:授权就绪后页顶先出工作选择栏(在模块内容之前);切换写进 store', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    vi.mocked(execApi.listExecConfigs).mockResolvedValue([])
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([
      { id: 5, name: '北京标准回归', isDefault: false, revision: 1, systems: [] },
    ])
    await mountAt('/projects/7/overview')
    const bar = document.querySelector('[data-testid="prj-working-bar"]')
    expect(bar).toBeTruthy()
    const layout = document.querySelector('section.slib.p-layout')!
    expect(layout.firstElementChild).toBe(bar)
    expect(useProjectStore().workingChoiceOf(7)).toBe('')
    expect(document.querySelector('[data-testid="prj-working-summary"]')!.textContent)
      .toBe('跟随项目默认(项目没有默认配置)')
    const select = document.querySelector('[data-testid="prj-working-choice"]') as HTMLSelectElement
    await flushPromises() // 两份清单落地(选项在下拉里)
    select.value = '5'
    select.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(useProjectStore().workingChoiceOf(7)).toBe('5')
    expect(document.querySelector('[data-testid="prj-working-summary"]')!.textContent)
      .toBe('我选的配置 · 北京标准回归')
    // 换模块栏还在(它是项目页的,不属于某个模块)
    await router.push('/projects/7/suites')
    await flushPromises()
    expect(document.querySelector('[data-testid="prj-working-bar"]')).toBeTruthy()
    expect((document.querySelector('[data-testid="prj-working-choice"]') as HTMLSelectElement).value).toBe('5')
  })

  it('不开放执行的公共项目、归档项目不出工作选择栏', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'public'))
    await mountAt('/projects/7/overview')
    expect(document.querySelector('[data-testid="prj-working-bar"]')).toBeNull()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(8, 'normal', { status: 'archived' }))
    await mountAt('/projects/8/overview')
    expect(document.querySelector('[data-testid="prj-working-bar"]')).toBeNull()
  })

  it('授权在途不渲染工作选择栏(读不到 = 渲染不到);就绪后随项目重挂', async () => {
    let resolve!: (c: ProjectContext) => void
    vi.mocked(projectsApi.getProjectContext).mockReturnValue(new Promise<ProjectContext>((r) => { resolve = r }))
    await mountAt('/projects/7/overview')
    expect(document.querySelector('[data-testid="prj-loading"]')).toBeTruthy()
    expect(document.querySelector('[data-testid="prj-working-bar"]')).toBeNull()
    resolve(ctxOf(7))
    await flushPromises()
    expect(document.querySelector('[data-testid="prj-working-bar"]')).toBeTruthy()
  })
})

// ── 草稿按项目隔离:切模块保持归属;离开保护 ───────────────────────
describe('草稿隔离与离开保护(验收:未保存草稿保持正确归属)', () => {
  it('切模块 / 页签不触发离开守卫:草稿原样保留且归属不变', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 7)

    await router.push('/projects/7/suites')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/suites')
    expect(drafts.draft).not.toBeNull()
    expect(drafts.draftProjectId).toBe(7)
    expect(dialogState.current).toBeNull() // 模块切换不是「离开项目」
  })

  it('离开项目:该项目有未保存草稿 → confirm 拦截;取消 = 留下', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 7)

    const nav = router.push('/projects')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(dialogState.current?.title).toBe('离开项目?')
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios') // 尚未离开
    cancelDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
    expect(drafts.draft).not.toBeNull() // 草稿保住
  })

  it('离开项目:确认后放行;其它项目的草稿不拦', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 7)

    const nav = router.push('/projects')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects')

    // 归属项目 8 的草稿:离开项目 7 不拦(归属隔离)
    drafts.setDraft(draftOf(), 8)
    await router.push('/projects/7/scenarios')
    await flushPromises()
    expect(dialogState.current).toBeNull()
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
  })

  it('项目间切换(同记录换 projectId)有未保存草稿 → 同样确认(换参不触发 leave,守卫须补 update);取消 = 留在原项目', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    await mountAt('/projects/7/scenarios')
    const drafts = useScenarioDraftStore()
    drafts.setDraft(draftOf(), 7)

    // 切换器「保留模块」与标签区 chip 都走这条路径:/projects/7/:m → /projects/8/:m
    const nav = router.push('/projects/8/scenarios')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(dialogState.current?.title).toBe('离开项目?')
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
    cancelDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
    expect(drafts.draft).not.toBeNull()
    expect(drafts.draftProjectId).toBe(7)

    // 确认 → 放行,草稿仍归原项目(不带到项目 8)
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(8))
    const again = router.push('/projects/8/scenarios')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await again
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/8/scenarios')
    expect(drafts.draftProjectId).toBe(7)
  })

  it('项目间切换(同记录换 projectId)= 重进:ready 前旧项目内容不可见', async () => {
    vi.mocked(projectsApi.getProjectContext)
      .mockResolvedValueOnce(ctxOf(7, 'normal', { name: 'A 项目' }))
    const store = useProjectStore()
    await mountAt('/projects/7/scenarios')
    expect(store.currentContext?.name).toBe('A 项目')

    // 第二次调用(B 的 context)压进 pending:落定前 currentContext 必为 null
    let resolveB!: (v: ProjectContext) => void
    vi.mocked(projectsApi.getProjectContext).mockImplementationOnce(
      () => new Promise<ProjectContext>((res) => { resolveB = res }))
    await router.push('/projects/8/scenarios')
    await flushPromises()
    // 切项目立即清旧展示:context 读不到(ready 门靠构造)
    expect(store.currentContext).toBeNull()
    resolveB(ctxOf(8, 'normal', { name: 'B 项目' }))
    await flushPromises()
    expect(store.currentContext?.name).toBe('B 项目')
  })

  it('挂载前 context 已就绪(App 预拉完成):裸路径 /projects/:id 立即落首个可见模块', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7, 'private'))
    const store = useProjectStore()
    store.enter(7)
    await flushPromises()
    expect(store.currentContext?.id).toBe(7)

    // 模拟 page-fade 离场完后 ProjectLayout 才挂载:ready 初始已为 true,仍须落到概览
    await mountAt('/projects/7')
    expect(router.currentRoute.value.path).toBe('/projects/7/overview')
  })
})

// ── exec-configs 模块的 reportFailure 接线(切片 12 前的首个消费者)─
describe('ExecConfigsModule 失败上报(计划切片 10 reportFailure 消费)', () => {
  it('项目路径列表 404 not_found(scope=project)→ 项目级失效进错误态', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    vi.mocked(execApi.listProjectExecConfigs).mockRejectedValue(
      new ApiError(404, 'not_found', 'nf'))
    await mountAt('/projects/7/exec-configs')
    const store = useProjectStore()
    expect(store.entryOf(7)?.state).toBe('error')
    expect(store.entryOf(7)?.errorKind).toBe('project')
    expect(document.body.textContent).toContain('项目不存在或已无权访问')
  })

  it('能力门 403 capability_forbidden → 局部提示,不清项目', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(7))
    vi.mocked(execApi.listProjectExecConfigs).mockRejectedValue(
      new ApiError(403, 'capability_forbidden', 'f'))
    await mountAt('/projects/7/exec-configs')
    const store = useProjectStore()
    expect(store.entryOf(7)?.state).toBe('ready')
    expect(document.querySelector('[data-testid="prj-xc-err"]')).toBeTruthy()
  })
})
