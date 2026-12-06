/** IntegrationCenter — 跨项目只读概览:项目归属、状态/结果/下次触发、
 * 项目路由直达,以及不再暴露任何创建/执行/订阅管理入口。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import IntegrationCenter from '@/views/IntegrationCenter.vue'
import * as api from '@/api/integration'
import * as projectsApi from '@/api/projects'

vi.mock('@/api/integration', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/integration')>()
  return {
    ...actual,
    listIntegrationTasks: vi.fn(),
    integrationErr: vi.fn(() => '读取失败'),
  }
})
vi.mock('@/api/projects', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/projects')>()),
  listMemberProjects: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

function mkTask(over: Partial<api.IntegrationTaskItem> = {}): api.IntegrationTaskItem {
  return {
    id: 3,
    name: '下单服务保活',
    ownerId: 1,
    mine: true,
    canManage: true,
    visibility: 'public',
    projectId: 7,
    targetType: 'scenario',
    scenarioId: 'sc-probe',
    suiteId: null,
    schemeId: null,
    targetSystem: '',
    triggerCron: '*/5 * * * *',
    cronText: '每 5 分钟',
    resultPolicy: 'on_change',
    cardTemplate: 'status',
    removed: false,
    instance: {
      state: 'idle',
      enabled: true,
      lastRunAt: '2026-10-10T01:00:00Z',
      lastError: '',
      pausedReason: '',
      nextRunAt: '2026-10-10T01:05:00Z',
      failStreak: 0,
      runStatus: 'ok',
      checkStatus: 'pass',
      checkMessage: '',
      checkChangedAt: null,
    },
    ...over,
  }
}

async function mountPage(path = '/integrations') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/integrations', component: IntegrationCenter },
      { path: '/projects/:projectId/integrations', component: { template: '<div/>' } },
      { path: '/projects/:projectId/integrations/:taskId', component: { template: '<div/>' } },
      { path: '/integrations/:taskId', component: { template: '<div/>' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const w = mount(IntegrationCenter, {
    global: {
      plugins: [router],
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  })
  await flushPromises()
  return { w, router }
}

describe('IntegrationCenter — 跨项目只读概览', () => {
  beforeEach(() => {
    // 列表客户端分页的「每页行数」走用户偏好层(依赖 auth store)
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([
      { id: 7, name: '订单项目', kind: 'normal' },
      { id: 1, name: '公共项目', kind: 'public' },
    ] as never)
    vi.mocked(api.listIntegrationTasks).mockResolvedValue([mkTask()])
  })

  it('展示项目名、任务、场景、周期、状态、最近结果与下次触发', async () => {
    const { w } = await mountPage()
    const row = w.find('[data-testid="ig-row-3"]')
    expect(row.text()).toContain('订单项目')
    expect(row.text()).toContain('下单服务保活')
    expect(row.text()).toContain('sc-probe')
    expect(row.text()).toContain('每 5 分钟')
    expect(row.text()).toContain('运行正常')
    expect(row.text()).toContain('检查通过')
    expect(row.text()).toContain('10/10')
    const ths = w.findAll('thead th').map((h) => h.text())
    expect(ths).toEqual(expect.arrayContaining(['项目', '任务', '周期', '状态', '最近结果', '下次触发']))
    w.unmount()
  })

  it('任务名直达项目详情,项目名与操作直达项目集成页', async () => {
    const { w } = await mountPage()
    expect(w.find('[data-testid="ig-name-3"]').attributes('href'))
      .toBe('/projects/7/integrations/3')
    expect(w.find('[data-testid="ig-project-3"]').attributes('href'))
      .toBe('/projects/7/integrations')
    expect(w.find('[data-testid="ig-project-tasks-3"]').attributes('href'))
      .toBe('/projects/7/integrations')
    expect(w.find('[data-testid="ig-detail-3"]').attributes('href'))
      .toBe('/projects/7/integrations/3')
    w.unmount()
  })

  it('只读:不渲染创建、执行、删除、订阅、暂停或解绑按钮', async () => {
    vi.mocked(api.listIntegrationTasks).mockResolvedValue([
      mkTask({ subscribed: false, tokenId: 9 }),
    ])
    const { w } = await mountPage()
    expect(w.find('[data-testid="ig-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-create-mask"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-run-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-del-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-sub-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-pause-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="ig-unbind-3"]').exists()).toBe(false)
    expect(w.find('table').findAll('button')).toHaveLength(0)
    w.unmount()
  })

  it('运行异常时最近结论标「上次·」,状态显示运行异常', async () => {
    vi.mocked(api.listIntegrationTasks).mockResolvedValue([
      mkTask({
        instance: {
          ...mkTask().instance!,
          runStatus: 'transport',
          checkStatus: 'fail',
        },
      }),
    ])
    const { w } = await mountPage()
    const row = w.find('[data-testid="ig-row-3"]')
    expect(row.text()).toContain('网络异常')
    expect(row.text()).toContain('上次·检查不通过')
    w.unmount()
  })

  it('搜索同时匹配项目名', async () => {
    const { w } = await mountPage()
    await w.find('[data-testid="ig-search"]').setValue('订单项目')
    expect(w.find('[data-testid="ig-row-3"]').exists()).toBe(true)
    await w.find('[data-testid="ig-search"]').setValue('不存在')
    expect(w.find('[data-testid="ig-row-3"]').exists()).toBe(false)
    w.unmount()
  })

  it('旧 ?task= 深链解析项目后规范化到项目详情路由', async () => {
    const { router } = await mountPage('/integrations?task=3')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/integrations/3')
  })
})
