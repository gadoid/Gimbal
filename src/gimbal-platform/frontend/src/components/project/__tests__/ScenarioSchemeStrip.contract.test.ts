/**
 * ScenarioSchemeStrip · 快捷运行接上新版交互契约(改造计划 S08;台账 §3.199)。
 *
 * 场景库方案卡的「先预检再直发」是第三条交互式发起面(另两条:运行弹窗、执行器
 * 队列)。开关缺省关 —— 预检入参与直发请求都不带标记与证据;开关开 —— 预检入参带
 * 标记,直发请求带标记 + 回包的证据两样(与 expectedResourceVersion 同一条链);
 * 发起被后端判 409 precheck_input_changed —— 不说成「执行失败」,转运行弹窗重新
 * 检查(与 run_resources_changed 同一套去处)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ScenarioSchemeStrip from '@/components/project/ScenarioSchemeStrip.vue'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { execContract, type ProjectEntries } from '@/utils/exec-contract'
import { getProjectContext } from '@/api/projects'
vi.mock('@/api/projects', () => ({
  getProjectContext: vi.fn(async (id: number) => (
    { id, uid: `pc-${id}`, kind: 'normal', name: `项目 ${id}`, isDefault: false, status: 'active',
      effectivePermissions: {}, capabilities: { execution: true },
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null } })),
}))

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, precheckRun: vi.fn(), runScenario: vi.fn() }
})
vi.mock('@/composables/useScenarioRuns', () => ({
  useScenarioRuns: () => ({
    load: vi.fn().mockResolvedValue(undefined),
    lastRunOfScheme: () => null,
    runsOf: () => ref([]),
  }),
}))
vi.mock('@/composables/useExecConfigNames', () => ({
  useExecConfigNames: () => ({ nameOf: () => null, project: ref([]) }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

import { precheckRun, runScenario } from '@/api/scenario-composer'
import { toast } from '@/utils/toast'
import { ApiError } from '@/api/httpError'
import { useProjectStore } from '@/stores/project'

const SCHEME: SchemeV2 = {
  schemeId: 'rs-1', name: '冒烟', isDefault: false, revision: 3, schemeUid: 'u-1',
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  serviceBindings: { fin: { alias: 'fin-maker' } },
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const pass = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
} as PrecheckResult)

async function mountStrip(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  const push = vi.spyOn(router, 'push').mockResolvedValue(undefined)
  const w = mount(ScenarioSchemeStrip, {
    props: { scenarioId: 'sc-1', scenarioName: '下单', schemes: [SCHEME], canEdit: false, canRun: true, ...props },
    global: {
      plugins: [router],
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' },
        SchemeCard: {
          props: ['scheme', 'sourceLabel'], emits: ['run'],
          template: '<span data-testid="card-source">{{ sourceLabel }}</span><button data-testid="card-run" @click="$emit(\'run\', scheme)">run</button>',
        },
      },
    },
  })
  await flushPromises()
  return { w, push }
}

const lastItem = () => vi.mocked(precheckRun).mock.calls.at(-1)![0][0] as unknown as Record<string, unknown>
const lastRequest = () => vi.mocked(runScenario).mock.calls.at(-1)![0] as unknown as Record<string, unknown>

beforeEach(() => {
  setActivePinia(createPinia())
  execContract.enabled = false
  vi.mocked(precheckRun).mockReset()
  vi.mocked(runScenario).mockReset()
  vi.mocked(toast.info).mockReset()
  vi.mocked(toast.error).mockReset()
  vi.mocked(toast.success).mockReset()
})

describe('ScenarioSchemeStrip · 快捷运行(改造计划 S08)', () => {
  it('开关缺省关:预检入参与直发请求都不带标记与证据;通过后直发', async () => {
    vi.mocked(precheckRun).mockResolvedValue([pass({ resourceVersion: 'rv-1', scenarioRevision: 4, inputCredential: 'c' } as Partial<PrecheckResult>)])
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
    const { w } = await mountStrip()
    await w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigContract')
    expect(lastRequest()).toMatchObject({ expectedResourceVersion: 'rv-1' })
    for (const k of ['execConfigContract', 'expectedScenarioRevision', 'inputCredential']) {
      expect(lastRequest()).not.toHaveProperty(k)
    }
    expect(toast.success).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('开关开:预检入参带标记;直发请求带标记 + 回包的证据两样', async () => {
    execContract.enabled = true
    try {
      vi.mocked(precheckRun).mockResolvedValue([pass({ resourceVersion: 'rv-1', scenarioRevision: 4, inputCredential: 'c' } as Partial<PrecheckResult>)])
      vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
      const { w } = await mountStrip()
      await w.find('[data-testid="card-run"]').trigger('click')
      await flushPromises()
      expect(lastItem()).toHaveProperty('execConfigContract', 'v2')
      expect(lastRequest()).toMatchObject({
        execConfigContract: 'v2', expectedResourceVersion: 'rv-1',
        expectedScenarioRevision: 4, inputCredential: 'c',
      })
      w.unmount()
    } finally {
      execContract.enabled = false
    }
  })

  it('按项目(改造计划 S15):场景所属项目的 context 说 v2 开着 —— 兜底关着也带标记与证据', async () => {
    vi.mocked(getProjectContext).mockResolvedValueOnce(
      { id: 7, uid: 'pc-7', kind: 'normal', name: '项目 7', isDefault: false, status: 'active',
        effectivePermissions: {}, capabilities: { execution: true },
        configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
        entries: { contractV2: true, schemeBatch: true, schemeEdit: true } } as never)
    vi.mocked(precheckRun).mockResolvedValue([pass({ resourceVersion: 'rv-1', scenarioRevision: 4, inputCredential: 'c' } as Partial<PrecheckResult>)])
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
    const { w } = await mountStrip({ projectId: 7 })
    await w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(getProjectContext).toHaveBeenCalledWith(7)
    expect(lastItem()).toHaveProperty('execConfigContract', 'v2')
    expect(lastRequest()).toMatchObject({
      execConfigContract: 'v2', expectedScenarioRevision: 4, inputCredential: 'c',
    })
    w.unmount()
  })

  it('按项目(改造计划 S15):本项目 v2 关着 —— 兜底开关开着也不带;旧后端的 context 没有 entries 落兜底', async () => {
    execContract.enabled = false
    const ctx = (entries?: ProjectEntries) => (
      { id: 7, uid: 'pc-7', kind: 'normal', name: '项目 7', isDefault: false, status: 'active',
        effectivePermissions: {}, capabilities: { execution: true },
        configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
        ...(entries ? { entries } : {}) })
    vi.mocked(getProjectContext).mockResolvedValueOnce(ctx({ contractV2: false, schemeBatch: false, schemeEdit: true }) as never)
    vi.mocked(precheckRun).mockResolvedValue([pass({ resourceVersion: 'rv-1', scenarioRevision: 4, inputCredential: 'c' } as Partial<PrecheckResult>)])
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
    const closed = await mountStrip({ projectId: 7 })
    await closed.w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigContract')
    expect(lastRequest()).not.toHaveProperty('inputCredential')
    closed.w.unmount()
    // 旧后端(没有 entries 字段):同样落兜底
    vi.mocked(getProjectContext).mockResolvedValueOnce(ctx() as never)
    const legacy = await mountStrip({ projectId: 7 })
    await legacy.w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigContract')
    legacy.w.unmount()
  })

  it('发起被判 409 precheck_input_changed:不说成「执行失败」,转运行弹窗重新检查', async () => {
    vi.mocked(precheckRun).mockResolvedValue([pass()])
    vi.mocked(runScenario).mockRejectedValue(new ApiError(409, 'precheck_input_changed', '预检之后输入有变化'))
    const { w, push } = await mountStrip()
    await w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(toast.error).not.toHaveBeenCalled()
    expect(toast.info).toHaveBeenCalledTimes(1)
    expect(vi.mocked(toast.info).mock.calls[0][0]).toContain('输入有变化')
    expect(push).toHaveBeenCalledTimes(1)
    expect(String(push.mock.calls[0][0])).toContain('/composer/sc-1')
    w.unmount()
  })

  it('快捷运行按工作选择(S06 / S08):显式选了一套 → 预检与直发都带那一套;跟随 = 不带两个键;卡片来源如实写', async () => {
    const store = useProjectStore()
    store.setWorkingChoice(7, '5')
    vi.mocked(precheckRun).mockResolvedValue([pass()])
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
    const { w } = await mountStrip({ projectId: 7 })
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    await flushPromises()
    expect(w.find('[data-testid="card-source"]').text()).toContain('我选的配置')
    await w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(lastItem()).toMatchObject({ execConfigId: 5 })
    expect(lastRequest()).toMatchObject({ execConfigId: 5 })
    w.unmount()
    // 跟随(选回跟随):不带两个键;来源写「跟随项目默认」
    store.setWorkingChoice(7, '')
    const { w: w2 } = await mountStrip({ projectId: 7 })
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    await flushPromises()
    expect(w2.find('[data-testid="card-source"]').text()).toContain('跟随项目默认')
    await w2.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigId')
    expect(lastRequest()).not.toHaveProperty('execConfigId')
    w2.unmount()
  })

  it('旧兼容方案(带固定配置 / 组合 / 绑定)不套工作选择:保持它自己的条件(收敛稿 §3 第 3 条)', async () => {
    const store = useProjectStore()
    store.setWorkingChoice(7, '5')
    vi.mocked(precheckRun).mockResolvedValue([pass()])
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r1', executionId: 9 } as never)
    const compat: SchemeV2 = { ...SCHEME, compatKind: 'compat', compatReasons: ['bindings'], execConfigId: 2 }
    const { w } = await mountStrip({ projectId: 7, schemes: [compat] })
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    await flushPromises()
    await w.find('[data-testid="card-run"]').trigger('click')
    await flushPromises()
    // 请求不带选择键 = 后端按方案自己固定的那一套解析;工作选择的 5 不盖过它
    expect(lastItem()).not.toHaveProperty('execConfigId')
    expect(lastRequest()).not.toHaveProperty('execConfigId')
    w.unmount()
  })
})
