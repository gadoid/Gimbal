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
    forkIntegrationTask: vi.fn(),
    transferIntegrationTask: vi.fn(),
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
  platformizeTask: vi.fn(),
  transferMaintenance: vi.fn(),
}))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
import { platformizeTask } from '@/api/projects'
import { confirmAction } from '@/utils/confirmAction'
import { INTEGRATION_BUSY_HINT } from '@/utils/rowActions'
import { deleteConfirmText, unsubscribeConfirmText } from '@/composables/useIntegrationTaskActions'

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
          template: '<div v-if="open" data-testid="unbind-stub" />',
        },
        SubscriptionDialog: {
          name: 'SubscriptionDialog',
          props: ['open', 'taskId', 'projectCredentialsAvailable'],
          emits: ['close', 'done'],
          template: '<div v-if="open" data-testid="sub-dialog-stub"><button data-testid="sub-done" @click="$emit(\'done\')">done</button></div>',
        },
        // 模板管理面的三个弹窗:桩只回传宿主给的入参,动作由桩的点击事件触发
        CopyTargetDialog: {
          props: ['open', 'kind', 'sourceName', 'sourceProjectId'],
          emits: ['close', 'confirm'],
          template: '<button v-if="open" data-testid="copy-stub" :data-kind="kind" :data-src="sourceName" :data-pid="sourceProjectId" @click="$emit(\'confirm\', 12, \'副本名\')" />',
        },
        TransferMaintenanceDialog: {
          props: ['open', 'resource', 'resourceId', 'resourceName'],
          emits: ['close', 'done'],
          template: '<button v-if="open" data-testid="transfer-stub" :data-res="resource" :data-rid="resourceId" @click="$emit(\'done\')" />',
        },
        IntegrationEditDialog: {
          props: ['open', 'task'],
          emits: ['close', 'saved'],
          template: '<button v-if="open" data-testid="edit-stub" :data-tid="task ? String(task.id) : \'\'" :data-name="task ? task.name : \'\'" @click="$emit(\'saved\', task)" />',
        },
        // ⋯ 菜单就地渲染(不走传送门),菜单项可在组件里直接找
        DropdownMenu: { template: '<div><slot /></div>' },
        DropdownMenuTrigger: { template: '<button><slot /></button>' },
        DropdownMenuContent: { template: '<div><slot /></div>' },
        DropdownMenuItem: { template: '<div><slot /></div>' },
        DropdownMenuSeparator: { template: '<hr/>' },
        DropdownMenuSub: { template: '<div><slot /></div>' },
        DropdownMenuSubTrigger: { template: '<div><slot /></div>' },
        DropdownMenuSubContent: { template: '<div><slot /></div>' },
      },
    },
  })
  await flushPromises()
  return { w, router }
}

type Mounted = Awaited<ReturnType<typeof mountModule>>

/** 行上平铺着的动作(外显的 act-btn;⋯ 的触发器不是 act-btn,不算)的 testid 后缀 */
function flatKeys(w: Mounted['w'], id = 42): string[] {
  return w.findAll(`[data-testid="prj-task-${id}"] button.act-btn`)
    .map((e) => e.attributes('data-testid') ?? '')
    .filter((t) => t.startsWith('prj-task-'))
    .map((t) => t.slice('prj-task-'.length, -(`-${id}`).length))
}

/** ⋯ 菜单项的 key 集(就地渲染的桩:菜单项在组件里直接找;触发器点了再找) */
async function menuKeys(w: Mounted['w'], id = 42): Promise<string[]> {
  await w.find(`[data-testid="prj-task-more-${id}"]`).trigger('click')
  await flushPromises()
  return w.findAll(`[data-testid$="-${id}"]`)
    .map((e) => e.attributes('data-testid')!)
    .filter((t) => t.startsWith('prj-task-') && t !== `prj-task-${id}`)   // 行本体不算
    .map((t) => t.slice('prj-task-'.length, -(`-${id}`).length))
    .filter((k) => !['more', 'run', 'detail', 'copy'].includes(k))
}

const PUBLIC_CTX = ctxOf({
  kind: 'public',
  effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': false },
  capabilities: { integration_template: true, execution: false },
})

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
      taskOf({ capabilities: OFF, subscribed: false, instance: null }),
    ])
    const ctx = ctxOf({
      kind: 'public',
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': false },
      capabilities: { integration_template: true, execution: false },
    })
    let w = (await mountModule(ctx)).w
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    // 一位都没有的行:外显的详情之外什么都没有,也不渲染 ⋯
    expect(flatKeys(w)).toEqual(['detail'])
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
    w.unmount()

    // 历史遗留的本人订阅:持有人退得掉(出口裁定 5)—— 退订在 ⋯ 里,没有暂停
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, unsubscribe: true } }),
    ])
    w = (await mountModule(ctx)).w
    expect(flatKeys(w)).toEqual(['detail'])
    expect(await menuKeys(w)).toEqual(['unsubscribe'])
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
    // 外显的只有详情;收缩动作(暂停 / 退订 / 解绑)都在 ⋯ 里
    expect(flatKeys(w)).toEqual(['detail'])
    expect(await menuKeys(w)).toEqual(['togglePause', 'unsubscribe', 'unbind'])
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

  it('管理:暂停任务可恢复;删除在 ⋯ 里,走统一确认后刷新列表', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({
        tokenId: 9,
        instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'manual' },
      }),
    ])
    vi.mocked(api.resumeMySubscription).mockResolvedValue(taskOf())
    vi.mocked(api.deleteIntegrationTask).mockResolvedValue(undefined)
    vi.mocked(confirmAction).mockResolvedValue(true)
    const native = vi.spyOn(window, 'confirm')
    const { w } = await mountModule()
    // 绑了令牌的可写行:⋯ 是 恢复 / 退订 / 解绑 / 编辑 / 删除
    expect(await menuKeys(w)).toEqual(['edit', 'togglePause', 'unsubscribe', 'unbind', 'delete'])
    await w.find('[data-testid="prj-task-togglePause-42"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(42)

    await w.find('[data-testid="prj-task-delete-42"]').trigger('click')
    await flushPromises()
    expect(api.deleteIntegrationTask).toHaveBeenCalledWith(42)
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(3)
    // 浏览器原生 confirm 不再使用(梳理稿修改 5)
    expect(native).not.toHaveBeenCalled()
    native.mockRestore()
    w.unmount()
  })

  it('订阅确认完成后刷新项目任务列表', async () => {
    // 还没订阅的可写角色:只有订阅位 —— 订阅在 ⋯ 里
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, subscribe: true }, subscribed: false, instance: null }),
    ])
    const { w } = await mountModule()
    expect(flatKeys(w)).toEqual(['detail'])
    expect(await menuKeys(w)).toEqual(['subscribe'])
    await w.find('[data-testid="prj-task-subscribe-42"]').trigger('click')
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
        capabilities: SUBSCRIBER,
        instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'manual' },
      }),
    ])
    vi.mocked(api.resumeMySubscription).mockResolvedValue(taskOf())
    vi.mocked(api.unsubscribeIntegrationTask).mockResolvedValue(undefined)
    vi.mocked(confirmAction).mockResolvedValue(true)
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': true },
    }))
    expect(flatKeys(w)).toEqual(['run', 'detail'])
    expect(await menuKeys(w)).toEqual(['togglePause', 'unsubscribe'])
    await w.find('[data-testid="prj-task-togglePause-42"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(42)
    await w.find('[data-testid="prj-task-unsubscribe-42"]').trigger('click')
    await flushPromises()
    expect(api.unsubscribeIntegrationTask).toHaveBeenCalledWith(42)
    w.unmount()
  })

  it('项目用户只读 + 执行:无创建/删除,可执行已有订阅任务', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: SUBSCRIBER }),
    ])
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': false, 'integration.manage': false, 'execute': true },
    }))
    expect(w.find('[data-testid="prj-task-create"]').exists()).toBe(false)
    expect(flatKeys(w)).toEqual(['run', 'detail'])
    expect(await menuKeys(w)).toEqual(['togglePause', 'unsubscribe'])
    w.unmount()
  })

  it('暂停入口只读行上的位:有「我的那份订阅」才有,是不是管理者、有没有项目写权都不加分', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      // 管理者自己的模板,但本人没有订阅行
      taskOf({ capabilities: { ...MANAGER, run: false, pause: false, unsubscribe: false, resume: false }, subscribed: false, instance: null }),
      // 只读成员的本人订阅(非管理者)
      taskOf({ id: 43, name: '他人任务', capabilities: SUBSCRIBER }),
    ])
    const { w } = await mountModule(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.create': true, 'integration.manage': true, 'execute': true },
    }))
    // 有项目写权 + 是模板管理者:编辑 / 订阅 / 删除在,但没有订阅行就没有暂停入口
    expect(await menuKeys(w, 42)).toEqual(['edit', 'subscribe', 'delete'])
    // 有那几个位就有入口,与是否管理者、有无项目写权无关
    expect(await menuKeys(w, 43)).toEqual(['togglePause', 'unsubscribe'])
    expect(w.find('[data-testid="prj-task-togglePause-43"]').text()).toBe('暂停')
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
    expect(w.find('[data-testid="prj-task-togglePause-51"]').text()).toBe('恢复')
    expect(w.find('[data-testid="prj-task-togglePause-52"]').text()).toBe('暂停')
    w.unmount()
  })

  it('行上没有能力位(旧后端):只读 —— 不按 canManage / subscribed 自推', async () => {
    const bare = taskOf({ tokenId: 9 })
    delete bare.capabilities
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([bare])
    const { w } = await mountModule()
    // 只剩外显的详情,没有 ⋯
    expect(flatKeys(w)).toEqual(['detail'])
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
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

// ── ⋯ 菜单与外显(梳理稿「新增 1 / 2 / 3」的入口与「修改 5 / 6」):
//    外显的只有执行 / 详情(公共库的行另把复制外显),其余全在 ⋯ 里 ──────────
describe('IntegrationsModule — ⋯ 菜单与外显', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('公共库:复制外显(普通读者在公共模板上唯一能做的事);⋯ 按位给 编辑 / 转移 / 转为平台模板', async () => {
    // 读者:只有复制位 → 复制外显,⋯ 一项不剩(不渲染空的 ⋯)
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true }, subscribed: false, instance: null }),
    ])
    let w = (await mountModule(PUBLIC_CTX)).w
    const copy = w.find('[data-testid="prj-task-copy-42"]')
    expect(copy.exists()).toBe(true)
    expect(copy.text()).toBe('复制…')
    expect(flatKeys(w)).toEqual(['detail', 'copy'])
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
    w.unmount()

    // 维护者:⋯ 是 编辑 / 转移维护者 / 删除
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true, edit: true, transfer: true, delete: true }, subscribed: false, instance: null }),
    ])
    w = (await mountModule(PUBLIC_CTX)).w
    expect(flatKeys(w)).toEqual(['detail', 'copy'])
    expect(await menuKeys(w)).toEqual(['edit', 'transfer', 'delete'])
    expect(w.find('[data-testid="prj-task-edit-42"]').text()).toBe('编辑…')
    expect(w.find('[data-testid="prj-task-transfer-42"]').text()).toBe('转移维护者…')
    expect(w.find('[data-testid="prj-task-delete-42"]').text()).toBe('删除')
    w.unmount()

    // 平台 Admin+(非维护者):⋯ 是 转为平台模板 / 转移维护者
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true, platformize: true, transfer: true }, subscribed: false, instance: null }),
    ])
    w = (await mountModule(PUBLIC_CTX)).w
    expect(await menuKeys(w)).toEqual(['platformize', 'transfer'])
    expect(w.find('[data-testid="prj-task-platformize-42"]').text()).toBe('转为平台模板')
    w.unmount()
  })

  it('私有空间 / 协作项目:外显的只有执行与详情;订阅面与管理面都在 ⋯ 里(修改 6)', async () => {
    // 没绑令牌的可写行、自己订阅了一份:⋯ 是 编辑 / 暂停 / 退订 / 删除
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf()])
    let w = (await mountModule()).w
    expect(flatKeys(w)).toEqual(['run', 'detail'])
    expect(await menuKeys(w)).toEqual(['edit', 'togglePause', 'unsubscribe', 'delete'])
    // 复制只对公共模板成立:这里没有复制
    expect(w.find('[data-testid="prj-task-copy-42"]').exists()).toBe(false)
    w.unmount()

    // 执行能力关着(公共库以外的归档 / 冻结):执行位在也不外显,⋯ 里不补一个
    w = (await mountModule(ctxOf({
      capabilities: { integration_template: true, execution: false },
    }))).w
    expect(flatKeys(w)).toEqual(['detail'])
    expect(await menuKeys(w)).toEqual(['edit', 'togglePause', 'unsubscribe', 'delete'])
    w.unmount()
  })

  it('订阅 / 重新确认在 ⋯ 里:还没订阅给「订阅」,停在待确认给「重新确认」;已订阅且无须确认则没有这一项', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      // 已订阅、无须重新确认:没有「订阅」
      taskOf({ id: 61, capabilities: MANAGER }),
      // 还没订阅:有「订阅」
      taskOf({ id: 62, capabilities: { ...OFF, subscribe: true }, subscribed: false, instance: null }),
      // 停在「内容已变更 · 待确认」:叫「重新确认」
      taskOf({
        id: 63, capabilities: SUBSCRIBER,
        instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'template_changed' },
      }),
    ])
    const { w } = await mountModule()
    expect(await menuKeys(w, 61)).not.toContain('subscribe')
    expect(await menuKeys(w, 62)).toEqual(['subscribe'])
    expect(w.find('[data-testid="prj-task-subscribe-62"]').text()).toBe('订阅')
    expect(await menuKeys(w, 63)).toEqual(['subscribe', 'togglePause', 'unsubscribe'])
    expect(w.find('[data-testid="prj-task-subscribe-63"]').text()).toBe('重新确认')
    w.unmount()
  })

  it('解绑:只有模板绑了令牌才在 ⋯ 里给;点了开解绑弹窗', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ id: 71, tokenId: 9 }),
      taskOf({ id: 72 }),
    ])
    const { w } = await mountModule()
    expect(await menuKeys(w, 71)).toContain('unbind')
    // 有 unbind 位、但没绑令牌:没有「解绑」这个对象
    expect(await menuKeys(w, 72)).not.toContain('unbind')
    await w.find('[data-testid="prj-task-unbind-71"]').trigger('click')
    expect(w.find('[data-testid="unbind-stub"]').exists()).toBe(true)
    w.unmount()
  })

  it('「⋯」只认能力位:一位都没有的行、只有外显动作的行、没有能力位的行,都不渲染 ⋯', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: OFF, subscribed: false, instance: null }),
    ])
    let w = (await mountModule()).w
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
    w.unmount()

    // 只有执行位(旧缓存等场景):执行外显了,⋯ 一项不剩
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...SUBSCRIBER, pause: false, unsubscribe: false, resume: false } }),
    ])
    w = (await mountModule()).w
    expect(flatKeys(w)).toEqual(['run', 'detail'])
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
    w.unmount()

    const bare = taskOf({ tokenId: 9 })
    delete bare.capabilities
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([bare])
    w = (await mountModule()).w
    expect(w.find('[data-testid="prj-task-more-42"]').exists()).toBe(false)
    w.unmount()
  })

  it('退订:先走统一确认弹窗(普通确认);确认后调端点并重拉,取消则什么都不做', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf({ capabilities: SUBSCRIBER })])
    vi.mocked(api.unsubscribeIntegrationTask).mockResolvedValue(undefined)
    const native = vi.spyOn(window, 'confirm')
    vi.mocked(confirmAction).mockResolvedValue(false)
    let w = (await mountModule()).w
    await w.find('[data-testid="prj-task-unsubscribe-42"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const [text, title, options] = vi.mocked(confirmAction).mock.calls[0]!
    // 文案与详情页头同一份;只说端点真会做的事 —— 删的是本人的订阅,
    // 不再说「执行历史将删除」(退订端点只删订阅行)
    expect(text).toBe(unsubscribeConfirmText('每日冒烟'))
    expect(text).toContain('定时触发随之停止')
    expect(text).not.toContain('执行历史')
    expect(title).toBe('退订')
    expect(options).toMatchObject({ confirmButtonText: '退订' })
    expect(options!.danger).toBeFalsy()
    expect(api.unsubscribeIntegrationTask).not.toHaveBeenCalled()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(1)
    expect(native).not.toHaveBeenCalled()
    w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    w = (await mountModule()).w
    await w.find('[data-testid="prj-task-unsubscribe-42"]').trigger('click')
    await flushPromises()
    expect(api.unsubscribeIntegrationTask).toHaveBeenCalledWith(42)
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(3)
    native.mockRestore()
    w.unmount()
  })

  it('删除:红色确认(不可恢复);确认后调端点并重拉,取消则什么都不做', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf()])
    vi.mocked(api.deleteIntegrationTask).mockResolvedValue(undefined)
    vi.mocked(confirmAction).mockResolvedValue(false)
    let w = (await mountModule()).w
    await w.find('[data-testid="prj-task-delete-42"]').trigger('click')
    await flushPromises()
    const [text, , options] = vi.mocked(confirmAction).mock.calls[0]!
    // 文案与详情页头同一份;旧文案的「功能」是功能卡时代的叫法,不再出现
    expect(text).toBe(deleteConfirmText('每日冒烟'))
    expect(text).toContain('删除后不能恢复')
    expect(text).not.toContain('功能「')
    expect(options).toMatchObject({ danger: true, confirmButtonText: '删除' })
    expect(api.deleteIntegrationTask).not.toHaveBeenCalled()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(1)
    w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    w = (await mountModule()).w
    await w.find('[data-testid="prj-task-delete-42"]').trigger('click')
    await flushPromises()
    expect(api.deleteIntegrationTask).toHaveBeenCalledWith(42)
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('管理动作在途:本行 ⋯ 里的暂停 / 退订 / 解绑 / 删除置灰并说明,做完恢复', async () => {
    let release!: (v: api.IntegrationTaskItem) => void
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf({ tokenId: 9 })])
    vi.mocked(api.pauseMySubscription).mockImplementation(
      () => new Promise<api.IntegrationTaskItem>((resolve) => { release = resolve }))
    const { w } = await mountModule()
    const item = (key: string) => w.find(`[data-testid="prj-task-${key}-42"]`)
    for (const key of ['togglePause', 'unsubscribe', 'unbind', 'delete']) {
      expect(item(key).attributes('disabled')).toBeUndefined()
    }
    await item('togglePause').trigger('click')
    await flushPromises()
    for (const key of ['unsubscribe', 'unbind', 'delete']) {
      expect(item(key).attributes('disabled')).toBeDefined()
      expect(item(key).attributes('title')).toBe(INTEGRATION_BUSY_HINT)
    }
    // 管理面的编辑不受牵连(它不在同一道在途闸下)
    expect(item('edit').attributes('disabled')).toBeUndefined()
    // 在途期间又点了本行的退订:同一时间只做一项 —— 不弹确认、不调端点
    await item('unsubscribe').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(api.unsubscribeIntegrationTask).not.toHaveBeenCalled()

    release(taskOf({ instance: { ...taskOf().instance!, state: 'paused', pausedReason: 'manual' } }))
    await flushPromises()
    for (const key of ['togglePause', 'unsubscribe', 'unbind', 'delete']) {
      expect(item(key).attributes('disabled')).toBeUndefined()
    }
    vi.mocked(api.pauseMySubscription).mockReset()
    w.unmount()
  })

  it('退订失败:提示错误、不重拉(列表还是原来的)', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf({ capabilities: SUBSCRIBER })])
    vi.mocked(api.unsubscribeIntegrationTask).mockRejectedValue(new Error('订阅名下存在未收口的执行'))
    vi.mocked(confirmAction).mockResolvedValue(true)
    const { toast } = await import('@/utils/toast')
    const { w } = await mountModule()
    await w.find('[data-testid="prj-task-unsubscribe-42"]').trigger('click')
    await flushPromises()
    expect(toast.error).toHaveBeenCalled()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('复制…:开选目标弹窗(种类 = 集成任务,源 = 本行);确认后带目标与副本名调 fork,并跳到副本的详情', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true }, subscribed: false, instance: null }),
    ])
    vi.mocked(api.forkIntegrationTask).mockResolvedValue(taskOf({ id: 77, name: '每日冒烟 副本', projectId: 12 }))
    const { w, router } = await mountModule(PUBLIC_CTX)
    await w.find('[data-testid="prj-task-copy-42"]').trigger('click')
    const stub = w.find('[data-testid="copy-stub"]')
    expect(stub.exists()).toBe(true)
    expect(stub.attributes('data-kind')).toBe('integration')
    expect(stub.attributes('data-src')).toBe('每日冒烟')
    expect(stub.attributes('data-pid')).toBe('7')
    await stub.trigger('click')
    await flushPromises()
    expect(api.forkIntegrationTask).toHaveBeenCalledWith(42, { projectId: 12, name: '副本名' })
    expect(router.currentRoute.value.path).toBe('/projects/12/integrations/77')
    w.unmount()
  })

  it('复制失败不跳转(fork 抛错:错误提示后留在列表)', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true }, subscribed: false, instance: null }),
    ])
    vi.mocked(api.forkIntegrationTask).mockRejectedValue(new Error('fork 依赖未就绪'))
    const { w, router } = await mountModule(PUBLIC_CTX)
    await w.find('[data-testid="prj-task-copy-42"]').trigger('click')
    await w.find('[data-testid="copy-stub"]').trigger('click')
    await flushPromises()
    expect(api.forkIntegrationTask).toHaveBeenCalledWith(42, { projectId: 12, name: '副本名' })
    expect(router.currentRoute.value.path).toBe('/projects/7/integrations')
    w.unmount()
  })

  it('转移维护者…:开转移弹窗(资源 = 集成任务,带行 id 与名称),完成后重拉列表', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true, edit: true, transfer: true }, subscribed: false, instance: null }),
    ])
    const { w } = await mountModule(PUBLIC_CTX)
    await w.find('[data-testid="prj-task-more-42"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="prj-task-transfer-42"]').trigger('click')
    await flushPromises()
    const stub = w.find('[data-testid="transfer-stub"]')
    expect(stub.exists()).toBe(true)
    expect(stub.attributes('data-res')).toBe('integration-tasks')
    expect(stub.attributes('data-rid')).toBe('42')
    await stub.trigger('click')
    await flushPromises()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('转为平台模板:先确认;确认后调用端点并重拉列表,取消则什么都不做', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([
      taskOf({ capabilities: { ...OFF, fork: true, platformize: true }, subscribed: false, instance: null }),
    ])
    vi.mocked(platformizeTask).mockResolvedValue({ platformTemplate: true })
    vi.mocked(confirmAction).mockResolvedValue(false)
    let w = (await mountModule(PUBLIC_CTX)).w
    await w.find('[data-testid="prj-task-more-42"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="prj-task-platformize-42"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    // 单向动作:说明里点明现任维护者随即失权、不能再转回
    expect(vi.mocked(confirmAction).mock.calls[0]![0]).toContain('现任维护者不再能改')
    expect(platformizeTask).not.toHaveBeenCalled()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(1)
    w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    w = (await mountModule(PUBLIC_CTX)).w
    await w.find('[data-testid="prj-task-more-42"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="prj-task-platformize-42"]').trigger('click')
    await flushPromises()
    expect(platformizeTask).toHaveBeenCalledWith(42)
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('编辑…:开编辑弹窗并读列表里的那一行;保存后关弹窗、重拉列表', async () => {
    vi.mocked(api.listProjectIntegrationTasks).mockResolvedValue([taskOf()])
    const { w } = await mountModule()
    await w.find('[data-testid="prj-task-more-42"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="prj-task-edit-42"]').trigger('click')
    await flushPromises()
    const stub = w.find('[data-testid="edit-stub"]')
    expect(stub.exists()).toBe(true)
    expect(stub.attributes('data-tid')).toBe('42')
    expect(stub.attributes('data-name')).toBe('每日冒烟')
    await stub.trigger('click')
    await flushPromises()
    expect(api.listProjectIntegrationTasks).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="edit-stub"]').exists()).toBe(false)
    w.unmount()
  })
})
