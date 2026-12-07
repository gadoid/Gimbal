/** IntegrationsModule — 项目内创建/执行/详情/管理,以及 Public/归档只读门。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import IntegrationsModule from '@/components/project/modules/IntegrationsModule.vue'
import * as api from '@/api/integration'
import * as composerApi from '@/api/scenario-composer'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/integration', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/integration')>()
  return {
    ...actual,
    listProjectIntegrationTasks: vi.fn(),
    createProjectIntegrationTask: vi.fn(),
    runIntegrationTask: vi.fn(),
    deleteIntegrationTask: vi.fn(),
    unsubscribeIntegrationTask: vi.fn(),
    pauseMySubscription: vi.fn(),
    resumeMySubscription: vi.fn(),
    patchIntegrationTask: vi.fn(),
    fetchScenarioPreview: vi.fn().mockResolvedValue({
      authAliases: [], missingCredentials: [], workingPreview: false,
    }),
  }
})
vi.mock('@/api/scenario-composer', () => ({
  listProjectScenarios: vi.fn(),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  listScenarioOptions: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 }),
  getScenario: vi.fn(),
}))
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getPublicProjectId: vi.fn().mockResolvedValue(1),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

function ctxOf(over: Partial<ProjectContext> = {}): ProjectContext {
  // 表 C 的扩张档键(integration.create / manage / execute)归档起由后端投影
  // 冻结为假 —— 夹具按同一口径给值(组件不再自己判活跃)
  const status = over.status ?? 'active'
  const live = status === 'active'
  return {
    id: 7,
    uid: 'p-7',
    kind: 'normal',
    name: '订单项目',
    isDefault: false,
    status,
    effectivePermissions: {
      'project.read': true,
      'integration.create': live, 'integration.manage': live,
      'execute': live,
    },
    capabilities: { integration_template: true, execution: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...over,
  }
}

/** 行能力位夹具(授权体系切片 2b ⑤):后端按请求者与模板所在容器求值,组件
 *  只渲染位 —— 不再按 canManage / subscribed 自推。
 *  - MANAGER:管得了模板、且有一份自己订阅的请求者(私有空间属主 / 普通项目
 *    可写角色);
 *  - SUBSCRIBER:只读成员对别人模板的本人订阅(非管理者);
 *  - 公共库禁直跑、禁订阅,只给历史遗留的订阅留「退订」一格。 */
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

function taskOf(over: Partial<api.IntegrationTaskItem> = {}): api.IntegrationTaskItem {
  return {
    id: 42,
    name: '每日冒烟',
    ownerId: 1,
    mine: true,
    canManage: true,
    capabilities: MANAGER,
    visibility: 'public',
    projectId: 7,
    targetType: 'scenario',
    scenarioId: 'sc-1',
    suiteId: null,
    schemeId: null,
    targetSystem: '',
    triggerCron: '*/5 * * * *',
    cronText: '每 5 分钟',
    resultPolicy: 'latest',
    cardTemplate: 'status',
    removed: false,
    subscribed: true,
    instance: {
      state: 'idle',
      enabled: true,
      lastRunAt: '2026-11-01T00:00:00Z',
      lastError: '',
      pausedReason: '',
      nextRunAt: '2026-11-01T00:05:00Z',
      failStreak: 0,
      runStatus: 'ok',
      checkStatus: 'pass',
      checkMessage: '',
      checkChangedAt: null,
    },
    ...over,
  }
}

async function mountModule(context = ctxOf()) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:projectId/integrations', component: { template: '<div/>' } },
      { path: '/projects/:projectId/integrations/:taskId', component: { template: '<div/>' } },
      { path: '/executions/:id', component: { template: '<div/>' } },
    ],
  })
  await router.push('/projects/7/integrations')
  await router.isReady()
  const w = mount(IntegrationsModule, {
    props: { context },
    attachTo: document.body,
    global: {
      plugins: [router],
      stubs: {
        UnbindTokenDialog: {
          props: ['open', 'task'],
          emits: ['close', 'done'],
          template: '<div />',
        },
        SubscriptionDialog: {
          name: 'SubscriptionDialog',
          props: ['open', 'taskId', 'projectCredentialsAvailable'],
          emits: ['close', 'done'],
          template: '<div v-if="open" data-testid="sub-dialog-stub"><button data-testid="sub-done" @click="$emit(\'done\')">done</button></div>',
        },
      },
    },
  })
  await flushPromises()
  return { w, router }
}

describe('IntegrationsModule — 项目集成任务', () => {
  beforeEach(() => {
    // 列表客户端分页的「每页行数」走用户偏好层(依赖 auth store)
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf()])
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue({
      items: [{
        meta: { scenarioId: 'sc-1', name: '订单场景' },
      }],
      total: 1,
      page: 1,
      pageSize: 100,
    } as never)
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([])
    vi.mocked(api.createProjectIntegrationTask).mockResolvedValue(taskOf())
    vi.mocked(api.runIntegrationTask).mockResolvedValue({
      executionId: 99,
      subscription: taskOf().instance!,
    })
  })

  it('项目路径取数,任务行与详情按钮直达项目集成详情路由', async () => {
    const { w, router } = await mountModule()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="prj-task-42"]').text()).toContain('每日冒烟')
    expect(w.find('[data-testid="prj-task-42"]').text()).toContain('检查通过')
    await w.find('[data-testid="prj-task-detail-42"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/integrations/42')
    w.unmount()
  })

  it('创建按钮 = integration_template ∩ integration.create(归档由投影冻结)', async () => {
    let { w } = await mountModule()
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(true)
    w.unmount()

    ;({ w } = await mountModule(ctxOf({
      capabilities: { integration_template: false, execution: true },
    })))
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    w.unmount()

    ;({ w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': true },
    })))
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    w.unmount()

    ;({ w } = await mountModule(ctxOf({ status: 'archived' })))
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    w.unmount()
  })

  it('项目创建表单只列当前项目场景,并调用 createProjectIntegrationTask', async () => {
    const { w } = await mountModule()
    await w.find('[data-testid="prj-task-create"]').trigger('click')
    await flushPromises()
    expect(composerApi.listProjectScenarios).toHaveBeenCalledWith(
      7, expect.objectContaining({ page: 1 }))
    expect(composerApi.listScenarioOptions).not.toHaveBeenCalled()
    expect(w.find('[data-testid="ig-form-scenario"]').text()).toContain('订单场景')

    await w.find('[data-testid="ig-form-name"]').setValue('项目保活')
    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-1')
    await flushPromises()
    expect(composerApi.listRunSchemes).toHaveBeenCalledWith('sc-1')
    await w.find('[data-testid="ig-form-save"]').trigger('click')
    await flushPromises()

    expect(api.createProjectIntegrationTask).toHaveBeenCalledWith(7, expect.objectContaining({
      name: '项目保活',
      scenarioId: 'sc-1',
      visibility: 'private',
      triggerCron: '*/5 * * * *',
      resultPolicy: 'latest',
    }))
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="ig-create-dialog"]').exists()).toBe(false)
    w.unmount()
  })

  it('Public:创建 / 执行 / 模板管理全无;公共模板禁订阅,只给历史遗留的订阅留「退订」', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ canManage: false, capabilities: OFF, subscribed: false, instance: null }),
    ])
    const ctx = ctxOf({
      kind: 'public',
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': false },
      capabilities: { integration_template: true, execution: false },
    })
    let w = (await mountModule(ctx)).w
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    for (const key of ['run', 'pause', 'delete', 'unbind', 'sub']) {
      expect(w.find(`[data-testid="prj-task-${key}-42"]`).exists()).toBe(false)
    }
    expect(w.find('[data-testid="prj-task-detail-42"]').exists()).toBe(true)
    w.unmount()

    // 历史遗留的本人订阅:持有人退得掉(出口裁定 5)
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ canManage: false, capabilities: { ...OFF, unsubscribe: true } }),
    ])
    w = (await mountModule(ctx)).w
    expect(w.find('[data-testid="prj-task-unsub-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-pause-42"]').exists()).toBe(false)
    w.unmount()
  })

  it('归档项目:创建 / 执行 / 删除收起,收缩动作(暂停 / 退订 / 解绑)照常可做', async () => {
    // 归档起扩张档的位由后端随行冻结为假;收缩档(integration.subscription.manage、
    // integration.unbind)照常为真 —— 入口跟着位走,不再按项目状态一刀切
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, unbind: true, pause: true, unsubscribe: true }, tokenId: 9 }),
    ])
    const { w } = await mountModule(ctxOf({
      status: 'archived',
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': false },
    }))
    expect(w.find('[data-testid="prj-task-readonly"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-run-42"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-delete-42"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-pause-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-unsub-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-unbind-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-detail-42"]').exists()).toBe(true)
    w.unmount()
  })

  it('执行调用队列接口并跳转执行详情', async () => {
    const { w, router } = await mountModule()
    await w.find('[data-testid="prj-task-run-42"]').trigger('click')
    await flushPromises()
    expect(api.runIntegrationTask).toHaveBeenCalledWith(42)
    expect(router.currentRoute.value.path).toBe('/executions/99')
    w.unmount()
  })

  it('管理:暂停任务可恢复,删除走确认并刷新列表', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({
        tokenId: 9,
        instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'manual' },
      }),
    ])
    vi.mocked(api.resumeMySubscription).mockResolvedValue(taskOf())
    vi.mocked(api.deleteIntegrationTask).mockResolvedValue(undefined)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { w } = await mountModule()
    expect(w.find('[data-testid="prj-task-unbind-42"]').exists()).toBe(true)
    await w.find('[data-testid="prj-task-pause-42"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(42)

    await w.find('[data-testid="prj-task-delete-42"]').trigger('click')
    await flushPromises()
    expect(api.deleteIntegrationTask).toHaveBeenCalledWith(42)
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(3)
    confirm.mockRestore()
    w.unmount()
  })

  it('订阅确认完成后刷新项目任务列表', async () => {
    // 还没订阅的可写角色:只有订阅位
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, subscribe: true }, subscribed: false, instance: null }),
    ])
    const { w } = await mountModule()
    await w.find('[data-testid="prj-task-sub-42"]').trigger('click')
    expect(w.find('[data-testid="sub-dialog-stub"]').exists()).toBe(true)
    expect(w.findComponent({ name: 'SubscriptionDialog' }).props('taskId')).toBe(42)
    await w.find('[data-testid="sub-done"]').trigger('click')
    await flushPromises()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('订阅者可暂停或退订自己的实例,无需项目写权', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({
        canManage: false,
        capabilities: SUBSCRIBER,
        instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'manual' },
      }),
    ])
    vi.mocked(api.resumeMySubscription).mockResolvedValue(taskOf())
    vi.mocked(api.unsubscribeIntegrationTask).mockResolvedValue(undefined)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': true },
    }))
    await w.find('[data-testid="prj-task-pause-42"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(42)
    await w.find('[data-testid="prj-task-unsub-42"]').trigger('click')
    await flushPromises()
    expect(api.unsubscribeIntegrationTask).toHaveBeenCalledWith(42)
    confirm.mockRestore()
    w.unmount()
  })

  it('项目用户只读 + 执行:无创建/删除,可执行已有订阅任务', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ canManage: false, capabilities: SUBSCRIBER }),
    ])
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': true },
    }))
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-delete-42"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-pause-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-run-42"]').exists()).toBe(true)
    w.unmount()
  })

  it('暂停入口只读行上的位:有「我的那份订阅」才有,是不是管理者、有没有项目写权都不加分', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      // 管理者自己的模板,但本人没有订阅行
      taskOf({ capabilities: { ...MANAGER, run: false, pause: false, unsubscribe: false, resume: false }, subscribed: false, instance: null }),
      // 只读成员的本人订阅(非管理者)
      taskOf({ id: 43, name: '他人任务', canManage: false, capabilities: SUBSCRIBER }),
    ])
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': true, 'integration.manage': true, 'execute': true },
    }))
    // 有项目写权 + 是模板管理者:删除在,但没有订阅行就没有暂停入口
    expect(w.find('[data-testid="prj-task-delete-42"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-pause-42"]').exists()).toBe(false)
    // 有那几个位就有入口,与是否管理者、有无项目写权无关
    expect(w.find('[data-testid="prj-task-pause-43"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-pause-43"]').text()).toBe('暂停')
    w.unmount()
  })

  it('已暂停看 resume、没暂停看 pause:两个位上界不同,各读各的', async () => {
    const paused = { ...taskOf().instance!, state: 'paused' as const, pausedReason: 'manual' }
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      // 能启动不能暂停(只剩 resume)
      taskOf({ id: 51, capabilities: { ...OFF, resume: true }, instance: paused }),
      // 能暂停不能启动(只剩 pause)
      taskOf({ id: 52, capabilities: { ...OFF, pause: true } }),
    ])
    const { w } = await mountModule()
    expect(w.find('[data-testid="prj-task-pause-51"]').text()).toBe('恢复')
    expect(w.find('[data-testid="prj-task-pause-52"]').text()).toBe('暂停')
    w.unmount()
  })

  it('行上没有能力位(旧后端):只读 —— 不按 canManage / subscribed 自推', async () => {
    const bare = taskOf({ tokenId: 9 })
    delete bare.capabilities
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([bare])
    const { w } = await mountModule()
    for (const key of ['run', 'pause', 'delete', 'unbind', 'sub']) {
      expect(w.find(`[data-testid="prj-task-${key}-42"]`).exists()).toBe(false)
    }
    expect(w.find('[data-testid="prj-task-detail-42"]').exists()).toBe(true)
    w.unmount()
  })

  it('固定骨架分页:筛选结果每页 20 条;底栏统计挂载总数 + 筛选命中;换筛选回首页', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue(
      Array.from({ length: 25 }, (_, i) => taskOf({ id: i + 1, name: `任务 ${i + 1}` })))
    const { w } = await mountModule()
    // 首页 20 行,其余在第 2 页;底栏恒在,统计走「挂载 / 筛选」口径
    expect(w.findAll('[data-testid^="prj-task-"][class="slib-row"]')).toHaveLength(20)
    expect(w.find('[data-testid="prj-task-21"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-task-foot"]').text()).toContain('共挂载 25 个集成任务')
    expect(w.find('[data-testid="prj-task-foot"]').text()).not.toContain('当前筛选')
    // 列表体在滑轨里,工具条与分页条在滑轨外
    const body = w.find('[data-testid="list-body"]')
    expect(body.classes()).toContain('lib-card')
    expect(body.find('[data-testid="prj-task-q"]').exists()).toBe(false)
    expect(body.find('[data-testid="pager"]').exists()).toBe(false)
    expect(w.find('.list-frame__foot [data-testid="pager"]').exists()).toBe(true)

    await w.find('button[aria-label="第 2 页"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-task-21"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-1"]').exists()).toBe(false)

    // 在第 2 页上换筛选 → 回首页,统计补上筛选命中数
    await w.find('[data-testid="prj-task-q"]').setValue('任务 2')
    await flushPromises()
    expect(w.find('[data-testid="prj-task-20"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-task-foot"]').text()).toContain('当前筛选')
    w.unmount()
  })
})
