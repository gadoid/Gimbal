/** P1-03(第八轮评审):画布自动保存不吞「在途期间的新编辑」。

 * 修前:saveState 三态('clean'|'dirty'|'saving')表达不了「上一份修改
 *  正在保存 + 用户又产生了新修改」—— 保存成功回调无条件
 *  ``saveState.value = 'clean'``,在途请求返回那一刻把新编辑标成已保存;
 *  防抖定时器触发时入口守卫(``saveState !== 'dirty'``)直接 return,第
 *  二次保存永不发生 → 画布与数据库不一致,刷新即丢(评审 §5.3 的
 *  1100ms 场景)。修后:editVersion / savedVersion 双计数 —— 成功回调只
 *  把 savedVersion 推到「保存发起那一刻」,其后新编辑仍 dirty 并立即
 *  补一轮防抖(评审 §5.4 的两条保存请求必须都发生)。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
;(globalThis as Record<string, unknown>).ResizeObserver ??= ResizeObserverStub

import SuiteCompose from '@/views/SuiteCompose.vue'
import * as suitesApi from '@/api/suites'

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
    items: [
      { scenarioId: 'sc-login', name: '登录' },
      { scenarioId: 'sc-order', name: '下单' },
    ], total: 2, page: 1, pageSize: 100,
  }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  getDataSet: vi.fn().mockResolvedValue(
    { datasetId: 'ds-1', name: 'DS', rows: [] }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))

const CAPS = {
  privateOwner: { read: true, edit: true, run: true, share: true, delete: true },
}

function detailOf(over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail {
  return {
    suiteId: 5, name: '下单链', description: '', visibility: 'private',
    isDraft: false, rev: 4, mode: 'chain', projectId: 55,
    capabilities: CAPS.privateOwner, hasPublicCopy: false,
    modeConfig: { units: {} },
    members: [
      { scenarioId: 'sc-a', name: 'A', module: 'fin', visibility: 'private',
        role: 'main', sort: 0, addedAt: null },
    ],
    ...over,
  } as suitesApi.SuiteDetail
}

const linkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

async function mountCompose(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/suites/:id/compose', component: SuiteCompose },
      { path: '/suites/new', component: SuiteCompose },
      { path: '/projects/:id/suites', component: { template: '<div />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const w = mount(SuiteCompose, {
    global: { plugins: [router], stubs: { RouterLink: linkStub } },
  })
  await flushPromises()
  return { w, router }
}

describe('SuiteCompose — 自动保存在途期间的新编辑(P1-03)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.setItem('suite-compose-guide-off', '1')
    vi.useFakeTimers()
  })

  it('在途保存期间添加第二个节点:两次保存都发生,最终落库含两个节点', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    // 第一发保存挂起(可控 Promise):模拟慢网络,在途窗口内继续编辑
    let releaseSave!: (v: suitesApi.SuiteDetail) => void
    vi.mocked(suitesApi.putSuiteComposition)
      .mockImplementationOnce(() => new Promise((res) => { releaseSave = res }))
      .mockResolvedValueOnce(detailOf({ rev: 6 }))
    const { w } = await mountCompose('/suites/5/compose')

    // 节点 1 拖入 → dirty → 800ms 防抖 → 第一发保存(挂起中)
    await w.find('[data-testid="suite-drawer-add-sc-a"]').exists()
      ? Promise.resolve()
      : Promise.resolve()
    // 拖入第一个场景(drawer 里第一个可加项)
    const addBtn = w.find('[data-testid="suite-drawer-add-sc-login"]')
    await addBtn.trigger('click')
    await flushPromises()
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)

    // 保存 A 在途(saving):再拖入第二个节点 —— 修前这里 markDirty 会被
    // 成功回调的 clean 吞掉;修后 editVersion 领先,必须再存
    await w.find('[data-testid="suite-drawer-add-sc-order"]').trigger('click')
    await flushPromises()

    // 放行第一发保存:成功回调只认「发起那一刻」的编辑
    releaseSave(detailOf({ rev: 5 }))
    await flushPromises()

    // 防抖窗口过后:第二次保存必须发生(修前:入口守卫看 clean 直接跳过)
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(2)

    // 第二发的请求体带着在途期间添加的节点(不丢)
    const secondBody = vi.mocked(suitesApi.putSuiteComposition)
      .mock.calls[1][1] as { members: { scenarioId: string }[] }
    const ids = secondBody.members.map((m) => m.scenarioId)
    expect(ids).toContain('sc-order')
    expect(ids).toContain('sc-login')
    w.unmount()
    vi.useRealTimers()
  })

  it('保存成功后无新编辑:不补发保存(基线不回退)', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition)
      .mockResolvedValue(detailOf({ rev: 5 }))
    const { w } = await mountCompose('/suites/5/compose')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    // 成功后静置:没有多余保存
    vi.advanceTimersByTime(5000)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    // 状态条:不再是「未保存的改动…」/「保存中…」(保存完成、无新编辑)
    const status = w.find('[data-testid="suite-compose-status"]').text()
    expect(status).not.toContain('保存中')
    expect(status).not.toContain('未保存')
    w.unmount()
    vi.useRealTimers()
  })
})

it('review: 慢响应期间编辑不能拿同一 rev 并发写回', async () => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  localStorage.setItem('suite-compose-guide-off','1')
  vi.useFakeTimers()
  const { ApiError } = await import('@/api/http')
  vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
  let release!: (v: suitesApi.SuiteDetail) => void
  const saved = detailOf({ rev: 5, members: [...detailOf().members, {...detailOf().members[0], scenarioId:'sc-login', name:'login', sort:1}] })
  vi.mocked(suitesApi.suiteErrDetail).mockReturnValue({latest:saved})
  vi.mocked(suitesApi.putSuiteComposition)
    .mockImplementationOnce(() => new Promise((resolve) => { release = resolve }))
    .mockImplementation(async (_,body) => {
      if (body.rev !== 5) throw new ApiError(409,'suite_rev_conflict','conflict',{latest:saved})
      return detailOf({ rev:6 })
    })
  const { w } = await mountCompose('/suites/5/compose')
  try {
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    vi.advanceTimersByTime(900)
    await flushPromises()
    await w.find('[data-testid="suite-drawer-add-sc-order"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="suite-compose-node-sc-order"]').exists()).toBe(true)
    vi.advanceTimersByTime(900)
    await flushPromises()
    release(saved)
    await flushPromises()
    vi.advanceTimersByTime(3000)
    await flushPromises()
    const calls = vi.mocked(suitesApi.putSuiteComposition).mock.calls
    const revs = calls.map(c=>c[1].rev)
    expect(revs).toEqual([4,5])
    expect(w.find('[data-testid="suite-compose-node-sc-order"]').exists()).toBe(true)
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})
