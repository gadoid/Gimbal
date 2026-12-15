/** IntegrationDetail — 项目路由优先、旧 query 兼容、项目集成面包屑,
 * 以及 Public/归档项目的操作门。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import IntegrationDetail from '@/views/IntegrationDetail.vue'
import * as api from '@/api/integration'
import * as projectsApi from '@/api/projects'
import { platformizeTask } from '@/api/projects'
import { confirmAction } from '@/utils/confirmAction'
import { deleteConfirmText, unsubscribeConfirmText } from '@/composables/useIntegrationTaskActions'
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
    unsubscribeIntegrationTask: vi.fn(),
    forkIntegrationTask: vi.fn(),
  }
})
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn(),
  platformizeTask: vi.fn(),
  transferMaintenance: vi.fn(),
}))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/api/handoff', () => ({ getRoster: vi.fn() }))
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
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        // ⋯ 菜单就地渲染;题头 ⋯ 背后的四个弹窗换成会回传入参的桩
        DropdownMenu: { template: '<div><slot /></div>' },
        DropdownMenuTrigger: { template: '<button><slot /></button>' },
        DropdownMenuContent: { template: '<div><slot /></div>' },
        DropdownMenuItem: { template: '<div><slot /></div>' },
        DropdownMenuSeparator: { template: '<hr/>' },
        DropdownMenuSub: { template: '<div><slot /></div>' },
        DropdownMenuSubTrigger: { template: '<div><slot /></div>' },
        DropdownMenuSubContent: { template: '<div><slot /></div>' },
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
        SubscriptionDialog: {
          name: 'SubscriptionDialog',
          props: ['open', 'taskId', 'projectCredentialsAvailable'],
          emits: ['close', 'done'],
          template: '<button v-if="open" data-testid="sub-stub" :data-tid="String(taskId)" @click="$emit(\'done\')" />',
        },
      },
    },
  })
  await flushPromises()
  return { w, router }
}

/** 题头 ⋯ 的菜单项 key 集(testid 形如 idtl-menu-<key>) */
async function openMenu(w: Awaited<ReturnType<typeof mountPage>>['w']): Promise<string[]> {
  await w.find('[data-testid="idtl-more"]').trigger('click')
  await flushPromises()
  return w.findAll('[data-testid^="idtl-menu-"]').map((e) =>
    e.attributes('data-testid')!.slice('idtl-menu-'.length))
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
      capabilities: OFF, subscribed: false,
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
      tokenId: null, tokenName: null, capabilities: SUBSCRIBER,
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

  it('删除:统一确认弹窗(红色);确认后回当前项目集成页,取消则留在本页', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null,
      tokenName: null,
      instance: { ...mkTask().instance!, state: 'idle', pausedReason: '' },
    }))
    vi.mocked(api.deleteIntegrationTask).mockResolvedValue(undefined)
    const native = vi.spyOn(window, 'confirm')
    // 取消:不调端点、不离开本页
    vi.mocked(confirmAction).mockResolvedValue(false)
    const cancelled = await mountPage()
    await cancelled.w.find('[data-testid="idtl-delete"]').trigger('click')
    await flushPromises()
    expect(api.deleteIntegrationTask).not.toHaveBeenCalled()
    expect(cancelled.router.currentRoute.value.path).toBe('/projects/3/integrations/20')
    cancelled.w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    const { w, router } = await mountPage()
    await w.find('[data-testid="idtl-delete"]').trigger('click')
    await flushPromises()
    const [text, , options] = vi.mocked(confirmAction).mock.calls[1]!
    // 文案与列表行同一份(useIntegrationTaskActions);旧文案的「功能」不再出现
    expect(text).toBe(deleteConfirmText('物流轨迹同步'))
    expect(text).not.toContain('功能「')
    expect(options).toMatchObject({ danger: true, confirmButtonText: '删除' })
    expect(api.deleteIntegrationTask).toHaveBeenCalledWith(20)
    expect(router.currentRoute.value.path).toBe('/projects/3/integrations')
    // 浏览器原生 confirm 不再使用(梳理稿修改 5)
    expect(native).not.toHaveBeenCalled()
    native.mockRestore()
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

  it('缺凭证横幅(项目凭证源):入口直达项目的「项目凭证」页签', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null,
      tokenName: null,
      instance: {
        ...mkTask().instance!, state: 'paused', pausedReason: 'missing_credential',
        credentialSource: 'project',
      },
    }))
    const { w } = await mountPage()
    const link = w.findAll('a').find((el) => el.text() === '去项目凭证')
    expect(link?.attributes('href')).toBe('/projects/3/exec-configs?tab=credentials')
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

// ── 题头 ⋯:模板管理面(编辑 / 复制 / 转为平台模板 / 转移维护者)与题头没外显的
//    订阅 / 退订,与列表行的菜单同一份登记(梳理稿「新增 1 / 2 / 3」)──────────
describe('IntegrationDetail — 题头 ⋯ 与行菜单同一份登记', () => {
  const IDLE = { state: 'idle' as const, enabled: true, lastRunAt: '2026-11-05T01:00:00Z',
    lastError: '', pausedReason: '', nextRunAt: null, failStreak: 0, runStatus: 'ok',
    checkStatus: 'pass', checkMessage: '', checkChangedAt: null }

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf())
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(
      mkTask({ tokenId: null, tokenName: null, instance: IDLE }))
  })

  it('已订阅的可写角色:⋯ 是 编辑 / 退订 —— 题头外显的执行 / 暂停 / 删除不重复', async () => {
    const { w } = await mountPage()
    for (const key of ['run', 'pause', 'delete']) {
      expect(w.find(`[data-testid="idtl-${key}"]`).exists()).toBe(true)
    }
    expect(await openMenu(w)).toEqual(['edit', 'unsubscribe'])
    w.unmount()
  })

  it('公共 · 维护者:⋯ 是 编辑 / 复制… / 转移维护者;复制确认后带目标与名称调 fork 并跳到副本', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null, subscribed: false, instance: null,
      capabilities: { ...OFF, edit: true, fork: true, transfer: true },
    }))
    vi.mocked(api.forkIntegrationTask).mockResolvedValue(
      mkTask({ id: 77, name: '物流轨迹同步 副本', projectId: 12 }))
    const { w, router } = await mountPage()
    expect(await openMenu(w)).toEqual(['edit', 'copy', 'transfer'])
    await w.find('[data-testid="idtl-menu-copy"]').trigger('click')
    const stub = w.find('[data-testid="copy-stub"]')
    expect(stub.attributes('data-kind')).toBe('integration')
    expect(stub.attributes('data-src')).toBe('物流轨迹同步')
    expect(stub.attributes('data-pid')).toBe('3')
    await stub.trigger('click')
    await flushPromises()
    expect(api.forkIntegrationTask).toHaveBeenCalledWith(20, { projectId: 12, name: '副本名' })
    expect(router.currentRoute.value.path).toBe('/projects/12/integrations/77')
    w.unmount()
  })

  it('公共 · 读者(只有复制位):外显的都收起,⋯ 里只有「复制…」', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf({
      kind: 'public',
      effectivePermissions: { 'project.read': true, 'integration.manage': false, 'execute': false },
      capabilities: { integration_template: true, execution: false },
    }))
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null, subscribed: false, instance: null,
      capabilities: { ...OFF, fork: true },
    }))
    const { w } = await mountPage()
    expect(await openMenu(w)).toEqual(['copy'])
    expect(w.find('[data-testid="idtl-menu-copy"]').text()).toBe('复制…')
    w.unmount()
  })

  it('转为平台模板:确认后调用端点并重读详情;取消则不调', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null, subscribed: false, instance: null,
      capabilities: { ...OFF, fork: true, platformize: true },
    }))
    vi.mocked(platformizeTask).mockResolvedValue({ platformTemplate: true })
    vi.mocked(confirmAction).mockResolvedValue(false)
    let w = (await mountPage()).w
    await openMenu(w)
    await w.find('[data-testid="idtl-menu-platformize"]').trigger('click')
    await flushPromises()
    expect(platformizeTask).not.toHaveBeenCalled()
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(1)
    w.unmount()

    vi.mocked(confirmAction).mockResolvedValue(true)
    w = (await mountPage()).w
    await openMenu(w)
    await w.find('[data-testid="idtl-menu-platformize"]').trigger('click')
    await flushPromises()
    expect(platformizeTask).toHaveBeenCalledWith(20)
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('转移维护者…与编辑…:弹窗拿到当前任务,完成后重读详情', async () => {
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null, subscribed: false, instance: null,
      capabilities: { ...OFF, edit: true, transfer: true },
    }))
    const { w } = await mountPage()
    expect(await openMenu(w)).toEqual(['edit', 'transfer'])
    await w.find('[data-testid="idtl-menu-transfer"]').trigger('click')
    const tStub = w.find('[data-testid="transfer-stub"]')
    expect(tStub.attributes('data-res')).toBe('integration-tasks')
    expect(tStub.attributes('data-rid')).toBe('20')
    await tStub.trigger('click')
    await flushPromises()
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(2)

    await openMenu(w)
    await w.find('[data-testid="idtl-menu-edit"]').trigger('click')
    const eStub = w.find('[data-testid="edit-stub"]')
    expect(eStub.attributes('data-tid')).toBe('20')
    expect(eStub.attributes('data-name')).toBe('物流轨迹同步')
    await eStub.trigger('click')
    await flushPromises()
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('停在「待重新确认」的订阅者:⋯ 给 重新确认(开订阅弹窗)与 退订(先确认)', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf({
      effectivePermissions: { 'project.read': true, 'integration.manage': false, 'execute': true },
    }))
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null, capabilities: SUBSCRIBER,
      instance: { ...IDLE, state: 'paused', pausedReason: 'template_changed' },
    }))
    vi.mocked(api.unsubscribeIntegrationTask).mockResolvedValue(undefined)
    vi.mocked(confirmAction).mockResolvedValue(false)
    const { w } = await mountPage()
    expect(await openMenu(w)).toEqual(['subscribe', 'unsubscribe'])
    expect(w.find('[data-testid="idtl-menu-subscribe"]').text()).toBe('重新确认')

    await w.find('[data-testid="idtl-menu-subscribe"]').trigger('click')
    const sStub = w.find('[data-testid="sub-stub"]')
    expect(sStub.exists()).toBe(true)
    expect(sStub.attributes('data-tid')).toBe('20')
    await sStub.trigger('click')
    await flushPromises()
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(2)

    await openMenu(w)
    await w.find('[data-testid="idtl-menu-unsubscribe"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    // 文案与列表行同一份;普通确认(不是红色)
    expect(vi.mocked(confirmAction).mock.calls[0]![0]).toBe(unsubscribeConfirmText('物流轨迹同步'))
    expect(vi.mocked(confirmAction).mock.calls[0]![2]!.danger).toBeFalsy()
    expect(api.unsubscribeIntegrationTask).not.toHaveBeenCalled()

    vi.mocked(confirmAction).mockResolvedValue(true)
    await openMenu(w)
    await w.find('[data-testid="idtl-menu-unsubscribe"]').trigger('click')
    await flushPromises()
    expect(api.unsubscribeIntegrationTask).toHaveBeenCalledWith(20)
    // 首次读取 + 订阅完成后重读 + 退订完成后重读;取消的那一次不重读
    expect(api.getProjectIntegrationTask).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('⋯ 只认能力位:管理面与订阅面一位都没有、能力位缺失、上下文读取失败,都不出 ⋯', async () => {
    // 管不了模板、已订阅且无须重新确认:题头只剩暂停 / 启动
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({
      tokenId: null, tokenName: null,
      capabilities: { ...OFF, pause: true, resume: true }, instance: IDLE,
    }))
    let w = (await mountPage()).w
    expect(w.find('[data-testid="idtl-pause"]').exists()).toBe(true)
    expect(w.find('[data-testid="idtl-more"]').exists()).toBe(false)
    w.unmount()

    const bare = mkTask({ tokenId: null, tokenName: null, instance: IDLE })
    delete bare.capabilities
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(bare)
    w = (await mountPage()).w
    expect(w.find('[data-testid="idtl-more"]').exists()).toBe(false)
    w.unmount()

    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(new Error('context unavailable'))
    vi.mocked(api.getProjectIntegrationTask).mockResolvedValue(mkTask({ instance: IDLE }))
    w = (await mountPage()).w
    expect(w.find('[data-testid="idtl-more"]').exists()).toBe(false)
    w.unmount()
  })
})
