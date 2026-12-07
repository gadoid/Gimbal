/** IntegrationDetail — 项目路由优先、旧 query 兼容、项目集成面包屑,
 * 以及 Public/归档项目的操作门。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import IntegrationDetail from '@/views/IntegrationDetail.vue'
import * as api from '@/api/integration'
import * as projectsApi from '@/api/projects'
import type { ProjectContext } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/integration', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/integration')>()
  return {
    ...actual,
    getProjectIntegrationTask: vi.fn(),
    patchIntegrationTask: vi.fn(),
    runIntegrationTask: vi.fn(),
    deleteIntegrationTask: vi.fn(),
    pauseMySubscription: vi.fn(),
    resumeMySubscription: vi.fn(),
  }
})
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn(),
}))
vi.mock('@/api/access-tokens', () => ({
  getAccessToken: vi.fn(),
}))
vi.mock('@/api/project_tokens', () => ({
  getProjectToken: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

/** 行能力位夹具(授权体系切片 2b ⑤;同 IntegrationsModule 的口径):
 *  MANAGER = 管得了模板、且有一份自己订阅的请求者;SUBSCRIBER = 只读成员对
 *  别人模板的本人订阅;OFF = 公共库读者(禁直跑、禁订阅)。 */
const OFF = {
  edit: false, unbind: false, delete: false, run: false, subscribe: false,
  fork: false, platformize: false, transfer: false, pause: false,
  unsubscribe: false, resume: false,
}
const MANAGER = {
  ...OFF, edit: true, unbind: true, delete: true, run: true, subscribe: true,
  pause: true, unsubscribe: true, resume: true,
}
const SUBSCRIBER = {
  ...OFF, run: true, subscribe: true, pause: true, unsubscribe: true, resume: true,
}

function mkTask(over: Partial<api.IntegrationTaskItem> = {}): api.IntegrationTaskItem {
  return {
    id: 20,
    name: '物流轨迹同步',
    ownerId: 5,
    mine: true,
    canManage: true,
    capabilities: MANAGER,
    visibility: 'public',
    projectId: 3,
    targetType: 'scenario',
    scenarioId: 'sc-w',
    suiteId: null,
    schemeId: null,
    targetSystem: '',
    triggerCron: '0 * * * *',
    cronText: '每小时',
    resultPolicy: 'latest',
    cardTemplate: 'status',
    removed: false,
    subscribed: true,
    instance: {
      state: 'paused',
      enabled: true,
      lastRunAt: '2026-11-05T01:00:00Z',
      lastError: '',
      pausedReason: 'token_revoked',
      nextRunAt: null,
      failStreak: 0,
      runStatus: 'ok',
      checkStatus: 'pass',
      checkMessage: '',
      checkChangedAt: null,
    },
    tokenId: 9,
    tokenName: 'agent-nightly',
    tokenKind: 'personal',
    ...over,
  }
}

function ctxOf(over: Partial<ProjectContext> = {}): ProjectContext {
  return {
    id: 3,
    uid: 'p-3',
    kind: 'normal',
    name: '物流项目',
    isDefault: false,
    status: 'active',
    effectivePermissions: {
      'project.read': true,
      'integration.manage': true,
      'execute': true,
    },
    capabilities: { integration_template: true, execution: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...over,
  }
}

async function mountPage(path = '/projects/3/integrations/20') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:projectId/integrations/:taskId', component: IntegrationDetail },
      { path: '/integrations/:taskId', component: IntegrationDetail },
      { path: '/projects/:projectId/integrations', component: { template: '<div/>' } },
      { path: '/integrations', component: { template: '<div/>' } },
      { path: '/executions/:id', component: { template: '<div/>' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.currentUser = {
    id: 1, username: 't', display_name: '', role: 'user',
    is_active: true, created_at: '', updated_at: '',
  } as never
  const w = mount(IntegrationDetail, {
    attachTo: document.body,
    global: {
      plugins: [router, pinia],
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  })
  await flushPromises()
  return { w, router }
}

describe('IntegrationDetail — 项目集成详情', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf())
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask())
  })

  it('项目路由优先:按路径 projectId 读取,面包屑返回项目集成页', async () => {
    const { w } = await mountPage('/projects/3/integrations/20?projectId=9')
    expect(api.getProjectIntegrationTask).toHaveBeenCalledWith(3, '20')
    expect(api.getProjectIntegrationTask).not.toHaveBeenCalledWith(9, '20')
    const crumb = w.find('[data-testid="idtl-project-crumb"]')
    expect(crumb.text()).toContain('物流项目')
    expect(crumb.text()).toContain('集成任务')
    expect(crumb.attributes('href')).toBe('/projects/3/integrations')
    expect(w.find('[data-testid="idtl-run"]').exists()).toBe(true)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(true)
    w.unmount()
  })

  it('兼容旧 /integrations/:taskId?projectId=,加载后规范化到项目路由', async () => {
    const { router } = await mountPage('/integrations/20?projectId=3')
    await flushPromises()
    expect(api.getProjectIntegrationTask).toHaveBeenCalledWith(3, '20')
    expect(router.currentRoute.value.path).toBe('/projects/3/integrations/20')
  })

  it('Public:保留只读详情,但执行与管理入口全部收起', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf({
      kind: 'public',
      effectivePermissions: { 'project.read': true, 'integration.manage': false, 'execute': false },
      capabilities: { integration_template: true, execution: false },
    }))
    // 公共模板不可直跑、不可订阅(AC-50)→ 这几位的类型开关关着,入口同样收起
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      canManage: false, capabilities: OFF, subscribed: false,
    }))
    const { w } = await mountPage()
    expect(w.text()).toContain('物流轨迹同步')
    expect(w.find('[data-testid="idtl-run"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-pause"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-unbind"]').exists()).toBe(false)
    w.unmount()
  })

  it('归档项目:扩张动作(立即执行 / 删除)收起,收缩动作(暂停 / 解绑)照常可做', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf({
      status: 'archived',
      effectivePermissions: { 'project.read': true, 'integration.manage': false, 'execute': false },
    }))
    // 后端随行冻结扩张档的位;收缩档(integration.subscription.manage、
    // integration.unbind)归档后照常为真
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      instance: { ...mkTask().instance!, state: 'idle', pausedReason: '' },
      capabilities: { ...OFF, unbind: true, pause: true, unsubscribe: true },
    }))
    const { w } = await mountPage()
    expect(w.find('[data-testid="idtl-run"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-pause"]').text()).toBe('暂停')
    expect(w.find('[data-testid="idtl-unbind"]').exists()).toBe(true)
    w.unmount()
  })

  it('暂停 / 启动是订阅者自管 —— 无项目写权的订阅者可启动自己的实例(与列表页同源)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.manage': false, 'execute': true },
    }))
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      canManage: false, tokenId: null, tokenName: null, capabilities: SUBSCRIBER,
      instance: { ...mkTask().instance!, state: 'paused', pausedReason: 'manual' },
    }))
    vi.mocked(api.resumeMySubscription).mockResolvedValue(mkTask())
    const { w } = await mountPage()
    const pause = w.find('[data-testid="idtl-pause"]')
    expect(pause.exists()).toBe(true)
    expect(pause.text()).toBe('启动')
    // 项目写权面的入口仍收起(写权与订阅自管是两件事)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-unbind"]').exists()).toBe(false)
    await pause.trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledTimes(1)
    expect(api.resumeMySubscription).toHaveBeenCalledWith(20)
    w.unmount()
  })

  it('暂停入口只读行上的位 —— 没有订阅行的项目管理员不见它,管理面照常', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      subscribed: false, tokenId: null, tokenName: null,
      capabilities: { ...MANAGER, run: false, pause: false, unsubscribe: false, resume: false },
      instance: { ...mkTask().instance!, state: 'idle', pausedReason: '' },
    }))
    const { w } = await mountPage()
    expect(w.find('[data-testid="idtl-pause"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-run"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(true)
    w.unmount()
  })

  it('行上没有能力位(旧后端):只读;注册令牌的详情也不再去取', async () => {
    const bare = mkTask()
    delete bare.capabilities
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(bare)
    const { getAccessToken } = await import('@/api/access-tokens')
    const { w } = await mountPage()
    for (const key of ['run', 'pause', 'delete', 'unbind']) {
      expect(w.find(`[data-testid="idtl-${key}"]`).exists()).toBe(false)
    }
    expect(w.text()).toContain('物流轨迹同步')
    expect(getAccessToken).not.toHaveBeenCalled()
    w.unmount()
  })

  it('删除后返回当前项目集成页', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null,
      tokenName: null,
      instance: { ...mkTask().instance!, state: 'idle', pausedReason: '' },
    }))
    vi.mocked(api.deleteIntegrationTask).mockResolvedValue(undefined)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { w, router } = await mountPage()
    await w.find('[data-testid="idtl-delete"]').trigger('click')
    await flushPromises()
    expect(api.deleteIntegrationTask).toHaveBeenCalledWith(20)
    expect(router.currentRoute.value.path).toBe('/projects/3/integrations')
    confirm.mockRestore()
    w.unmount()
  })

  it('模板变更横幅的确认入口返回项目集成页,而非全局中心', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null,
      tokenName: null,
      instance: { ...mkTask().instance!, pausedReason: 'template_changed' },
    }))
    const { w } = await mountPage()
    const link = w.findAll('a').find((a) => a.text() === '去集成页确认')
    expect(link?.attributes('href')).toBe('/projects/3/integrations')
    w.unmount()
  })

  it('项目上下文读取失败时保留任务只读内容,不展示操作', async () => {
    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(new Error('context unavailable'))
    const { w } = await mountPage()
    expect(w.text()).toContain('物流轨迹同步')
    expect(w.find('[data-testid="idtl-context-err"]').exists()).toBe(true)
    expect(w.find('[data-testid="idtl-run"]').exists()).toBe(false)
    expect(w.find('[data-testid="idtl-delete"]').exists()).toBe(false)
    w.unmount()
  })

  it('令牌状态与最近运行仍从项目任务详情投影', async () => {
    const { getAccessToken } = await import('@/api/access-tokens')
    vi.mocked(getAccessToken).mockResolvedValue({
      id: 9,
      name: 'agent-nightly',
      tokenHint: 'ab12…9f3c',
      status: 'revoked',
      scopeCounts: { aliases: 2, auths: 2 },
      taskCounts: { total: 1, unsatisfied: 0 },
      callbackUrl: 'https://agent.internal/gimbal/callback',
    } as never)
    const { w } = await mountPage()
    expect(w.text()).toContain('已暂停 · 所属令牌已吊销')
    expect(w.text()).toContain('agent-nightly · gtk_ab12…9f3c')
    expect(w.text()).toContain('https://agent.internal/gimbal/callback')
    expect(w.text()).toContain('运行正常')
    w.unmount()
  })
})
