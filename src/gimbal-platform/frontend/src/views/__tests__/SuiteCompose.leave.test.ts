/** SuiteCompose — 离开保护(DP-07 useLeaveGuard)。
 *
 * 口径与 useLeaveGuard 单测一致:自动保存 800ms 防抖窗口内离开 / 同记录
 * 换场景集(A→B)拦截,取消留下,确认 = 立即落盘再走。另钉一条时序:
 * 新建画布首次落库换 URL(/suites/new → /suites/:id/compose,同记录 alias)
 * 发生在标脏之前 —— 那一步不拦。
 * 守卫只在 matched 路由记录上下文注册 → 经 <router-view> 挂载。 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

// jsdom 缺 ResizeObserver(vue-flow 依赖)→ 最小桩
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
;(globalThis as Record<string, unknown>).ResizeObserver ??= ResizeObserverStub

import SuiteCompose from '@/views/SuiteCompose.vue'
import * as suitesApi from '@/api/suites'
import * as confirmModule from '@/utils/confirmAction'
import type { SuiteCapabilities } from '@/api/suites'

vi.mock('@/api/suites', () => ({
  createSuite: vi.fn(),
  getSuite: vi.fn(),
  patchSuite: vi.fn(),
  putSuiteComposition: vi.fn(),
  runSuite: vi.fn(),
  validateSuite: vi.fn(),
  suiteErrDetail: vi.fn((e: unknown) => {
    const resp = (e as { response?: { data?: unknown } })?.response
    return (resp?.data as Record<string, unknown> | undefined) ?? null
  }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({
    items: [{ scenarioId: 'sc-login', name: '登录' }], total: 1, page: 1, pageSize: 100,
  }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  getDataSet: vi.fn().mockResolvedValue({ datasetId: 'ds-1', name: 'DS', rows: [] }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))
// 「← Suite」的落点 = 默认私有空间的 suites 模块页(运行时解析):不桩掉就去摸真 axios
vi.mock('@/api/projects', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/projects')>(),
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects/55/suites'),
}))

const CAPS_OWNER: SuiteCapabilities = {
  edit: true, run: true, copy: true, share: true, promote: true, publish: true,
  unpublish: false, transfer: false, delete: true,
}

function summaryOf(over: Partial<suitesApi.SuiteSummary> = {}): suitesApi.SuiteSummary {
  return {
    suiteId: 5, name: '下单链', description: '', visibility: 'private',
    mode: 'aggregate', memberCount: 1, rev: 4, isDraft: false,
    createdAt: null, updatedAt: null, latestRun: null,
    ...over,
  }
}

function detailOf(over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail {
  return {
    ...summaryOf(),
    capabilities: CAPS_OWNER, hasPublicCopy: false,
    modeConfig: { units: {} },
    members: [
      { scenarioId: 'sc-a', name: 'A', module: 'fin', visibility: 'private',
        role: 'main', sort: 0, addedAt: null },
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

describe('SuiteCompose — 离开保护(DP-07 useLeaveGuard)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.setItem('suite-compose-guide-off', '1')
    vi.mocked(confirmModule.confirmAction).mockResolvedValue(true)
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  /** 生产同款:同一路由记录 + alias。 */
  async function mountGuarded(path: string) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/projects/55/suites', component: { template: '<div/>' } },
        {
          path: '/suites/:id(\\d+)/compose',
          alias: '/suites/:id(new)',
          component: SuiteCompose,
        },
      ],
    })
    await router.push(path)
    await router.isReady()
    const host = mount({ template: '<router-view />' }, {
      global: { plugins: [router], stubs: { RouterLink: linkStub } },
    })
    await flushPromises()
    return { host, router }
  }

  /** 抽屉加入单元 = 标脏 + 起 800ms 防抖定时器(fake timers 下不落盘)。 */
  async function edit(host: ReturnType<typeof mount>) {
    await host.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
  }

  it('防抖窗口内离开 → 拦截;取消 = 留在页面且不落盘;确认 = 立即落盘再离开', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    const { host, router } = await mountGuarded('/suites/5/compose')
    await edit(host)
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/projects/55/suites')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/suites/5/compose')
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()

    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    await router.push('/projects/55/suites')
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(vi.mocked(suitesApi.putSuiteComposition).mock.calls[0][1].rev).toBe(4)
    expect(router.currentRoute.value.path).toBe('/projects/55/suites')
    host.unmount()
  })

  it('同记录换场景集(A→B)同样是离开:拦截;取消留在 A', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    const { host, router } = await mountGuarded('/suites/5/compose')
    await edit(host)

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/suites/6/compose')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/suites/5/compose')
    host.unmount()
  })

  it('新建画布首次落库换 URL(new → id)发生在标脏之前:那一步不拦', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(summaryOf({ suiteId: 7, rev: 0, isDraft: true }))
    const { host, router } = await mountGuarded('/suites/new')
    await edit(host)
    await flushPromises()
    expect(suitesApi.createSuite).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/suites/7/compose')
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()

    // 换 URL 之后才标脏:防抖到点自动落盘
    await vi.advanceTimersByTimeAsync(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    host.unmount()
  })
})
