/**
 * ExecutionsList — 执行来源筛(页面稿 P15;第五步 5-5)。
 *
 * 列表此前只有状态 / 时间窗 / 批次三个筛选,来源(场景 / Suite 运行 / 集成订阅 /
 * 临时调用)只能靠眼睛。钉住:①下拉的四个值;②选了点「查询」才下推 sourceType
 * (草稿与已应用分离);③?sourceType= 深链到达即预置并随首查生效,认不出的值
 * 忽略;④场景格上给集成订阅 / 临时调用打标记,场景与 Suite 不重复打。
 * 建件与 mock 结构抄 ExecutionsList.expand.test.ts。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ExecutionsList from '@/views/ExecutionsList.vue'
import { listExecutions } from '@/api/executions'
import type { ExecutionListItem } from '@/api/executions'

vi.mock('@/api/executions', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/executions')>()
  return {
    ...orig,
    listExecutions: vi.fn().mockResolvedValue({
      items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 }),
    getExecutionsSummary: vi.fn().mockResolvedValue({
      windowDays: 7, totalExecutions: 0, totalRuns: 0, passedRuns: 0,
      failedRuns: 0, passRate: null, avgDurationSec: null,
      repeatFailureScenarios: 0, activeExecutions: 0, todayExecutions: 0,
    }),
    getBatchSummary: vi.fn().mockRejectedValue(new Error('no batch')),
    getRerunPreview: vi.fn().mockResolvedValue({
      mode: 'unsupported', replayed: [], resolved: [], dropped: [],
      note: null, suiteId: null, link: null }),
  }
})
vi.mock('@/api/projects', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/projects')>()
  return { ...orig, getProject: vi.fn().mockResolvedValue({ id: 5, name: '物流项目' }) }
})
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

function rowOf(id: number, over: Partial<ExecutionListItem> = {}): ExecutionListItem {
  return {
    id, scenario_id: `sc_${id}`, status: 'done', passed: 1, failed: 0, total_runs: 1,
    started_at: null, finished_at: null, has_scenario_snapshot: false, batch_id: null,
    consecutive_failures: 0, source_type: 'scenario', suite_id: null,
    configSummary: {}, capabilities: { cancel: false, delete: false, rerun: false },
    ...over,
  }
}

async function mountList(rows: ExecutionListItem[], path = '/executions') {
  vi.mocked(listExecutions).mockResolvedValue({
    items: rows, total: rows.length, page: 1, pageSize: 10, failedTotal: 0 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/executions', component: { template: '<div/>' } }],
  })
  router.push(path)
  await router.isReady()
  const w = mount(ExecutionsList, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

function lastParams() {
  const calls = vi.mocked(listExecutions).mock.calls
  return calls[calls.length - 1]?.[0] ?? {}
}

describe('ExecutionsList — 执行来源筛', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('下拉给四个来源;不选不下推', async () => {
    const w = await mountList([])
    const options = w.findAll('[data-testid="exec-filter-source"] option').map((o) => o.text())
    expect(options).toEqual(['全部来源', '场景', 'Suite 运行', '集成订阅', '临时调用'])
    expect(lastParams().sourceType).toBeUndefined()
    w.unmount()
  })

  it('选了点「查询」才下推 sourceType;改回全部就不再带', async () => {
    const w = await mountList([])
    await w.get('[data-testid="exec-filter-source"]').setValue('integration_subscription')
    // 草稿态:还没点查询,不发请求
    expect(lastParams().sourceType).toBeUndefined()
    await w.get('[data-testid="exec-apply"]').trigger('click')
    await flushPromises()
    expect(lastParams().sourceType).toBe('integration_subscription')
    await w.get('[data-testid="exec-filter-source"]').setValue('')
    await w.get('[data-testid="exec-apply"]').trigger('click')
    await flushPromises()
    expect(lastParams().sourceType).toBeUndefined()
    w.unmount()
  })

  it('?sourceType= 深链到达即预置并随首查生效;认不出的值忽略', async () => {
    const w = await mountList([], '/executions?sourceType=ad_hoc')
    expect((w.get('[data-testid="exec-filter-source"]').element as HTMLSelectElement).value).toBe('ad_hoc')
    expect(lastParams().sourceType).toBe('ad_hoc')
    w.unmount()
    const w2 = await mountList([], '/executions?sourceType=weird')
    expect((w2.get('[data-testid="exec-filter-source"]').element as HTMLSelectElement).value).toBe('')
    expect(lastParams().sourceType).toBeUndefined()
    w2.unmount()
  })

  it('场景格上给集成订阅 / 临时调用打标记;场景与 Suite 不打', async () => {
    const w = await mountList([
      rowOf(1),
      rowOf(2, { source_type: 'suite', suite_id: 3, scenario_id: null }),
      rowOf(3, { source_type: 'integration_subscription' }),
      rowOf(4, { source_type: 'ad_hoc', scenario_id: null, scenario_display_name: '临时调用 · x · y' }),
    ])
    expect(w.find('[data-testid="exec-source-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="exec-source-2"]').exists()).toBe(false)
    expect(w.get('[data-testid="exec-source-3"]').text()).toBe('集成订阅')
    expect(w.get('[data-testid="exec-source-4"]').text()).toBe('临时调用')
    w.unmount()
  })
})

describe('ExecutionsList — 项目范围 × 临时调用', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('项目范围内按「临时调用」筛必为空(临时调用不归属项目):给出提示;别的来源与全局范围不给', async () => {
    const w = await mountList([], '/executions?projectId=5&sourceType=ad_hoc')
    expect(lastParams()).toMatchObject({ projectId: 5, sourceType: 'ad_hoc' })
    const hint = w.find('[data-testid="exec-source-scope-hint"]')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('不归属项目')
    expect(hint.text()).toContain('物流项目')
    w.unmount()

    const r1 = await mountList([], '/executions?projectId=5&sourceType=scenario')
    expect(r1.find('[data-testid="exec-source-scope-hint"]').exists()).toBe(false)
    r1.unmount()

    const r2 = await mountList([], '/executions?sourceType=ad_hoc')
    expect(r2.find('[data-testid="exec-source-scope-hint"]').exists()).toBe(false)
    r2.unmount()
  })
})

/** 动线评审中#6(2026-12-31):clientRef 深链预置 —— 令牌「最近调用」按
 *  条目号查回执的落点;到达即过滤并下推服务端(与 ?batch_id 同语义)。 */
describe('ExecutionsList — ?client_ref= 深链(动线评审中#6)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })
  it('带 client_ref 到达:首查即带 clientRef 下推;清空筛选后不再带', async () => {
    const w = await mountList([], '/executions?client_ref=cr-77')
    expect(lastParams().clientRef).toBe('cr-77')
    // chip 清除条目号 → 重查后参数不再带(与批次 chip 同款交互)
    expect(w.find('[data-testid="exec-clientref-chip"]').exists()).toBe(true)
    await w.get('[data-testid="exec-clientref-chip"] button').trigger('click')
    await flushPromises()
    expect(lastParams().clientRef).toBeUndefined()
    w.unmount()
  })

  it('不带 client_ref:首查参数无 clientRef(原行为)', async () => {
    const w = await mountList([])
    expect(lastParams().clientRef).toBeUndefined()
    w.unmount()
  })
})
