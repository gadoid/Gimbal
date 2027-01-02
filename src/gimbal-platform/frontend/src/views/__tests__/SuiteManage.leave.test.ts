/** SuiteManage — 离开保护(DP-07 useLeaveGuard)。
 *
 * 自动保存是 800ms 防抖、卸载即清定时器:窗口内离开原先静默丢改动。守卫
 * 只在 matched 路由记录上下文注册 → 经 <router-view> 挂载;fake timers 只
 * fake setTimeout/clearTimeout(调度器与 flushPromises 不受影响)。
 * 口径与 useLeaveGuard 单测一致:dirty 离开 / 同记录换场景集(A→B)拦截,
 * 取消留下,确认 = 立即落盘再走,保存失败留在页面;已落盘不拦。 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import SuiteManage from '@/views/SuiteManage.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'
import * as confirmModule from '@/utils/confirmAction'
import type { SuiteCapabilities } from '@/api/suites'

vi.mock('@/api/suites', () => ({
  listSuites: vi.fn(),
  createSuite: vi.fn(),
  getSuite: vi.fn(),
  patchSuite: vi.fn(),
  deleteSuite: vi.fn(),
  addSuiteMembers: vi.fn(),
  putSuiteComposition: vi.fn(),
  runSuite: vi.fn(),
  listSuiteRuns: vi.fn(),
  rerunFailedUnits: vi.fn(),
  forkPublicSuite: vi.fn(),
  suitesOfScenario: vi.fn(),
  validateSuite: vi.fn(),
  postSuitePublish: vi.fn(),
  deleteSuitePublish: vi.fn(),
  suiteErrDetail: vi.fn((e: unknown) => {
    const resp = (e as { response?: { data?: unknown } })?.response
    return (resp?.data as Record<string, unknown> | undefined) ?? null
  }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({
    items: [{ scenarioId: 'sc-pay', name: '支付' }], total: 1, page: 1, pageSize: 100,
  }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  getDataSet: vi.fn().mockResolvedValue({ datasetId: 'ds-1', name: 'DS', rowCount: 1, rows: [] }),
}))
vi.mock('@/api/shares', () => ({ createShare: vi.fn() }))
vi.mock('@/api/handoff', () => ({ getRoster: vi.fn().mockResolvedValue({ items: [] }) }))
vi.mock('@/api/projects', () => ({
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects/7/suites'),
  listMemberProjects: vi.fn().mockResolvedValue([]),
  transferMaintenance: vi.fn(),
}))
vi.mock('@/api/executions', () => ({
  getExecutionRows: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 500 }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))

const CAPS_OWNER: SuiteCapabilities = {
  edit: true, run: true, copy: true, share: true, promote: true, publish: true,
  unpublish: false, transfer: false, delete: true,
}

function detailOf(over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail {
  return {
    suiteId: 9, name: '冒烟集', description: '', visibility: 'private',
    mode: 'aggregate', memberCount: 2, rev: 3, isDraft: false,
    createdAt: null, updatedAt: null, latestRun: null,
    capabilities: CAPS_OWNER, hasPublicCopy: false,
    modeConfig: { units: {} },
    members: [
      { scenarioId: 'sc-login', name: '登录', module: 'fin', visibility: 'private',
        role: 'main', sort: 0, addedAt: null },
      { scenarioId: 'sc-order', name: '下单', module: 'fin', visibility: 'private',
        role: 'main', sort: 1, addedAt: null },
    ],
    ...over,
  } as suitesApi.SuiteDetail
}

const GUARD_ARGS = [
  '当前场景集有尚未保存的改动,离开将丢失这些改动。',
  '未保存的修改',
  { type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' },
]

const linkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

describe('SuiteManage — 离开保护(DP-07 useLeaveGuard)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(suitesApi.listSuiteRuns).mockResolvedValue([])
    vi.mocked(confirmModule.confirmAction).mockResolvedValue(true)
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  async function mountGuarded() {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/suites', component: { template: '<div/>' } },
        { path: '/suites/:id', component: SuiteManage },
      ],
    })
    await router.push('/suites/9')
    await router.isReady()
    const host = mount({ template: '<router-view />' }, {
      attachTo: document.body,
      global: { plugins: [router], stubs: { RouterLink: linkStub } },
    })
    await flushPromises()
    return { host, router }
  }

  /** 抽屉加入成员 = 标脏 + 起 800ms 防抖定时器(fake timers 下不落盘)。 */
  async function edit(host: ReturnType<typeof mount>) {
    await host.find('[data-testid="suite-drawer-add-sc-pay"]').trigger('click')
    await flushPromises()
  }

  it('保存模式期间把并发改为 7，下一次保存必须包含新值', async () => {
    const { host } = await mountGuarded()
    let release!: (out: suitesApi.SuiteDetail) => void
    const put = vi.mocked(suitesApi.putSuiteComposition)
    put.mockImplementationOnce(() => new Promise<suitesApi.SuiteDetail>((resolve) => { release = resolve }))
      .mockImplementationOnce(async (_, body) => detailOf({ rev: 5, mode: 'chain', modeConfig: body.modeConfig }))
    try {
      await host.get('[data-testid="suite-mode-chain"]').trigger('click')
      await flushPromises()
      vi.advanceTimersByTime(900)
      await flushPromises()
      expect(put).toHaveBeenCalledTimes(1)
      const field = host.get('[data-testid="suite-parallel"]')
      await field.setValue('7')
      await flushPromises()
      expect((field.element as HTMLInputElement).value).toBe('7')
      release(detailOf({ rev: 4, mode: 'chain' }))
      await flushPromises()
      vi.advanceTimersByTime(4000)
      await flushPromises()
      expect(put).toHaveBeenCalledTimes(2)
      expect(put.mock.calls[1][1].rev).toBe(4)
      expect(put.mock.calls[1][1].modeConfig?.parallel).toBe(7)
      expect((field.element as HTMLInputElement).value).toBe('7')
    } finally {
      host.unmount()
    }
  })

  it('review: 管理页保存模式期间调整顺序，必须用新版本再次保存', async () => {
    const { host } = await mountGuarded()
    let release!: (out: suitesApi.SuiteDetail) => void
    const put = vi.mocked(suitesApi.putSuiteComposition)
    put.mockImplementationOnce(() => new Promise<suitesApi.SuiteDetail>((resolve) => { release = resolve }))
      .mockResolvedValueOnce(detailOf({ rev: 5, mode: 'chain', members: detailOf().members.reverse() }))
    try {
      await host.find('[data-testid="suite-mode-chain"]').trigger('click')
      await flushPromises()
      vi.advanceTimersByTime(900)
      await flushPromises()
      expect(put).toHaveBeenCalledTimes(1)
      expect(put.mock.calls[0][1].mode).toBe('chain')
      expect(put.mock.calls[0][1].members[0].scenarioId).toBe('sc-login')
      await host.find('[data-testid="suite-member-row-sc-order"] button[title="上移"]').trigger('click')
      await flushPromises()
      expect(host.find('.mrow-sid').text()).toBe('sc-order')
      release(detailOf({ rev: 4, mode: 'chain' }))
      await flushPromises()
      vi.advanceTimersByTime(4000)
      await flushPromises()
      expect(put).toHaveBeenCalledTimes(2)
      expect(put.mock.calls[1][1].rev).toBe(4)
      expect(put.mock.calls[1][1].members.map(m => m.scenarioId)).toEqual(['sc-order', 'sc-login'])
    } finally {
      host.unmount()
    }
  })

  it('防抖窗口内离开(改动尚未落盘)→ 拦截;取消 = 留在页面且不落盘', async () => {
    const { host, router } = await mountGuarded()
    await edit(host)
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/suites')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/suites/9')
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()
    host.unmount()
  })

  it('确认(保存并离开)→ 立即落盘再离开', async () => {
    const { host, router } = await mountGuarded()
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 4 }))
    await edit(host)

    await router.push('/suites')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledTimes(1)
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(vi.mocked(suitesApi.putSuiteComposition).mock.calls[0][1].rev).toBe(3)
    expect(router.currentRoute.value.path).toBe('/suites')
    host.unmount()
  })

  it('保存失败 → 留在页面(改动不丢),提示错误', async () => {
    const { toast } = await import('@/utils/toast')
    const { host, router } = await mountGuarded()
    vi.mocked(suitesApi.putSuiteComposition).mockRejectedValue(new Error('network'))
    await edit(host)

    await router.push('/suites')
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/suites/9')
    expect(toast.error).toHaveBeenCalled()
    host.unmount()
  })

  it('已落盘(clean)离开不拦', async () => {
    const { host, router } = await mountGuarded()
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 4 }))
    await edit(host)
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)

    await router.push('/suites')
    await flushPromises()
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/suites')
    host.unmount()
  })

  it('同记录换场景集(A→B)同样是离开:拦截;取消留在 A', async () => {
    const { host, router } = await mountGuarded()
    await edit(host)

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/suites/10')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/suites/9')
    host.unmount()
  })

  it('未保存的编排先落盘，保存失败时不允许按旧版本预检', async () => {
    const { host } = await mountGuarded()
    await edit(host)
    vi.mocked(suitesApi.putSuiteComposition).mockRejectedValueOnce(new Error('保存失败'))
    const run = host.get('[data-testid="suite-manage-run"]')
    await run.trigger('click')
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(host.findComponent(SuiteRunPreflight).props('open')).toBe(false)
    expect(suitesApi.validateSuite).not.toHaveBeenCalled()
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValueOnce(detailOf({ rev: 4 }))
    await run.trigger('click')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(9, undefined, undefined, undefined, undefined)
    host.unmount()
  })

  it('预检交回逐单元的临时调整:随发起带上同一个键(第五步 5-4)', async () => {
    const { host, router } = await mountGuarded()
    vi.mocked(suitesApi.runSuite).mockResolvedValue(
      { executionId: 5, batchId: 'suite-9-x', mode: 'chain', units: 2, estimatedRuns: 2 } as never)
    const push = vi.spyOn(router, 'push')
    // 先过预检(弹窗打开,发起才知道是哪个场景集);界面一侧的补齐 / 临时调整
    // 在 SuiteRunPreflight.units 用例里,这里只验交接
    await host.find('[data-testid="suite-manage-run"]').trigger('click')
    await flushPromises()
    const ov = { 'sc-a': [{ key: 'maker', service: 'svc', identity: 't1' }] }
    host.findComponent(SuiteRunPreflight).vm.$emit('run', 'personal', ov)
    await flushPromises()
    expect(suitesApi.runSuite)
      .toHaveBeenCalledWith(9, { credentialSource: 'personal', participantOverrides: ov }, undefined)
    expect(push).toHaveBeenCalledWith('/executions/5')
    host.unmount()
  })
})
