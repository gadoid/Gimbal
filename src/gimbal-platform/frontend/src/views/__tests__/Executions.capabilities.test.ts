/**
 * 执行记录三动作读能力位(授权体系切片 1g-③)—— ExecutionsList.vue / Executions.vue。
 *
 * 取消 / 删除 / 重跑的**资格**由后端按当前主体求值(capabilities),前端不再按
 * 发起人、来源或项目角色自推;**状态条件**留在前端合成:
 *
 *   取消按钮 = capabilities.cancel ∧ cancelable(状态位,不看主体)
 *   删除按钮 = capabilities.delete ∧ 终态(端点只删已收口的执行,409)
 *   重跑按钮 = capabilities.rerun ∧ 不在飞
 *
 * 此前取消只看 cancelable(别人的执行在项目管理员眼里有按钮、点了 404),重跑按
 * 「场景来源 ∧ 不在飞」自判(没资格的人有按钮),删除在详情页恒显示。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import Executions from '@/views/Executions.vue'
import ExecutionsList from '@/views/ExecutionsList.vue'
import {
  cancelExecution, getExecutionsSummary, getRerunPreview, listExecutions, rerunExecution,
} from '@/api/executions'
import { useExecutionsStore } from '@/stores/executions'
import { removeExecution } from '@/utils/removeExecution'
import { toast } from '@/utils/toast'
import type { Execution, ExecutionCapabilities, ExecutionListItem } from '@/api/executions'

vi.mock('@/api/executions', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/executions')>()
  return {
    ...orig,
    cancelExecution: vi.fn().mockResolvedValue({}),
    rerunExecution: vi.fn().mockResolvedValue({ runId: 'run-9', executionId: 99 }),
    getRerunPreview: vi.fn().mockResolvedValue({
      mode: 'replay', note: null, suiteId: null, link: null,
      replayed: [], resolved: [], dropped: [] }),
    listExecutions: vi.fn().mockResolvedValue({
      items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 }),
    getExecutionsSummary: vi.fn().mockResolvedValue({
      windowDays: 7, totalExecutions: 0, totalRuns: 0, passedRuns: 0,
      failedRuns: 0, passRate: null, avgDurationSec: null,
      repeatFailureScenarios: 0, activeExecutions: 0, todayExecutions: 0,
    }),
    getBatchSummary: vi.fn().mockRejectedValue(new Error('no batch')),
    getScenarioSnapshot: vi.fn().mockRejectedValue(new Error('no snapshot')),
  }
})
vi.mock('@/utils/removeExecution', () => ({
  removeExecution: vi.fn().mockResolvedValue(true),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/executions/:id', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
      { path: '/suites/:id', component: { template: '<div/>' } },
    ],
  })
}

const NONE: ExecutionCapabilities = { cancel: false, delete: false, rerun: false }

function caps(over: Partial<ExecutionCapabilities>): ExecutionCapabilities {
  return { ...NONE, ...over }
}

// ── 列表 ───────────────────────────────────────────────────────────

function rowOf(id: number, over: Partial<ExecutionListItem> = {}): ExecutionListItem {
  return {
    id, scenario_id: `sc_${id}`, status: 'done', passed: 1, failed: 0, total_runs: 1,
    started_at: null, finished_at: null, has_scenario_snapshot: false, batch_id: null,
    consecutive_failures: 0, source_type: 'scenario', suite_id: null,
    configSummary: {}, capabilities: NONE,
    ...over,
  }
}

async function mountList(rows: ExecutionListItem[]) {
  vi.mocked(listExecutions).mockResolvedValue({
    items: rows, total: rows.length, page: 1, pageSize: 10, failedTotal: 0 })
  const router = makeRouter()
  router.push('/executions')
  await router.isReady()
  const w = mount(ExecutionsList, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

function buttonsOf(w: ReturnType<typeof mount>, id: number, text: string) {
  const row = w.find(`[data-testid="exec-list-row-${id}"]`)
  return row.findAll('button').filter((b) => b.text() === text)
}

async function expand(w: ReturnType<typeof mount>, id: number) {
  await w.find(`[data-testid="exec-list-row-${id}"`).trigger('click')
  await flushPromises()
}

describe('ExecutionsList — 取消按钮 = 资格 ∧ 状态位', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('有资格且可取消才出按钮;没资格 / 状态不可取消都不出', async () => {
    const { w } = await mountList([
      rowOf(1, { status: 'running', cancelable: true, capabilities: caps({ cancel: true }) }),
      // 状态上可取消,但这个主体没有资格(成员看别人的执行)—— 此前有按钮、点了 403
      rowOf(2, { status: 'running', cancelable: true, capabilities: caps({ cancel: false }) }),
      // 有资格,但状态不可取消(graph 链已认领 / 取消中)
      rowOf(3, { status: 'running', cancelable: false, capabilities: caps({ cancel: true }) }),
      // 能力位缺位(旧响应)一律只读
      rowOf(4, { status: 'running', cancelable: true, capabilities: undefined }),
    ])
    expect(buttonsOf(w, 1, '取消')).toHaveLength(1)
    expect(buttonsOf(w, 2, '取消')).toHaveLength(0)
    expect(buttonsOf(w, 3, '取消')).toHaveLength(0)
    expect(buttonsOf(w, 4, '取消')).toHaveLength(0)

    await buttonsOf(w, 1, '取消')[0].trigger('click')
    await flushPromises()
    expect(cancelExecution).toHaveBeenCalledWith(1)
    w.unmount()
  })
})

describe('ExecutionsList — 重跑按钮读能力位 rerun', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('位为真且不在飞才出「同配置重跑」;位为假不出(此前按来源自判,没资格的人也有)', async () => {
    const { w } = await mountList([
      rowOf(1, { capabilities: caps({ rerun: true }) }),
      // 场景来源、已收口 —— 旧判据会出按钮;后端说没资格(目标项目归档 / 场景已删)
      rowOf(2, { capabilities: caps({ rerun: false }) }),
      // 有资格但还在飞
      rowOf(3, { status: 'running', capabilities: caps({ rerun: true }) }),
      // 入站临时调用:不支持重跑
      rowOf(4, { source_type: 'ad_hoc', scenario_id: null }),
    ])
    for (const id of [1, 2, 3, 4]) await expand(w, id)
    expect(w.find('[data-testid="exec-rerun-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="exec-rerun-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="exec-rerun-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="exec-rerun-4"]').exists()).toBe(false)
    expect(w.find('[data-testid="exec-expand-1"]').text()).toContain(
      '重跑按当时的完整配方(config_json)重新发起')
    w.unmount()
  })

  it('点「同配置重跑」先开重跑前说明,确认后 → rerunExecution → 跳到新执行', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue({
      mode: 'replay', note: null, suiteId: null, link: null,
      replayed: [{ key: 'scheme', label: '执行方案', value: '回归 · s7', recorded: true }],
      resolved: [], dropped: [],
    })
    const { w, router } = await mountList([rowOf(1, { capabilities: caps({ rerun: true }) })])
    await expand(w, 1)
    await w.find('[data-testid="exec-rerun-1"]').trigger('click')
    await flushPromises()
    // 页面稿 P15:重跑前先看会沿用 / 会重新解析的内容,不在点击那一刻发起
    expect(getRerunPreview).toHaveBeenCalledWith(1)
    expect(rerunExecution).not.toHaveBeenCalled()
    document.querySelector<HTMLElement>('[data-testid="rerun-preview-confirm"]')!.click()
    await flushPromises()
    expect(rerunExecution).toHaveBeenCalledWith(1)
    expect(toast.success).toHaveBeenCalledWith('重跑已发起: run-9 — 新执行 #99')
    expect(router.currentRoute.value.fullPath).toBe('/executions/99')
    w.unmount()
  })

  it('集成来源:位为真出「按订阅重跑」,文案说明按订阅当前确认值;202 没有 runId', async () => {
    vi.mocked(rerunExecution).mockResolvedValue({ executionId: 88 } as never)
    vi.mocked(getRerunPreview).mockResolvedValue({
      mode: 'integration', note: '按订阅当前确认值', suiteId: null, link: null,
      replayed: [], resolved: [], dropped: [],
    })
    const { w, router } = await mountList([rowOf(1, {
      source_type: 'integration_subscription', scenario_id: null,
      capabilities: caps({ rerun: true }),
    })])
    await expand(w, 1)
    expect(w.find('[data-testid="exec-rerun-1"]').text()).toBe('按订阅重跑')
    expect(w.find('[data-testid="exec-expand-1"]').text()).toContain(
      '集成任务的重跑等同手动触发')
    await w.find('[data-testid="exec-rerun-1"]').trigger('click')
    await flushPromises()
    document.querySelector<HTMLElement>('[data-testid="rerun-preview-confirm"]')!.click()
    await flushPromises()
    expect(toast.success).toHaveBeenCalledWith('已按订阅当前确认值发起:新执行 #88')
    expect(router.currentRoute.value.fullPath).toBe('/executions/88')
    w.unmount()
  })

  it('Suite 编排执行不出重跑按钮,转去运行该 Suite(导航,不看位)', async () => {
    const { w } = await mountList([rowOf(1, {
      source_type: 'suite', suite_id: 3, scenario_id: null,
      capabilities: caps({ rerun: false }),
    })])
    await expand(w, 1)
    expect(w.find('[data-testid="exec-rerun-1"]').exists()).toBe(false)
    const link = w.find('[data-testid="exec-rerun-suite-1"]')
    expect(link.exists()).toBe(true)
    expect(link.text()).toBe('重新运行 Suite')
    w.unmount()
  })
})

// ── 列表行的删除(行操作梳理「新增 7」):此前列表里能取消、能重跑,删要进详情 ──
describe('ExecutionsList — 删除按钮 = 资格 ∧ 终态(与详情页同一口径)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(removeExecution).mockResolvedValue(true)
  })

  it('位为真且已收口才出「删除」;位为假、在飞、能力位缺位都不出', async () => {
    const { w } = await mountList([
      rowOf(1, { status: 'done', capabilities: caps({ delete: true }) }),
      // 有资格但还在飞(端点只删已收口的执行,409 execution_not_terminal)
      rowOf(2, { status: 'running', capabilities: caps({ delete: true }) }),
      // 已收口,但这个主体没有资格
      rowOf(3, { status: 'done', capabilities: caps({ delete: false }) }),
      // 已取消也是终态:能删
      rowOf(4, { status: 'canceled', capabilities: caps({ delete: true }) }),
      // 能力位缺位(旧响应)一律只读
      rowOf(5, { status: 'done', capabilities: undefined }),
    ])
    expect(w.find('[data-testid="exec-delete-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="exec-delete-1"]').text()).toBe('删除')
    for (const id of [2, 3, 5]) {
      expect(w.find(`[data-testid="exec-delete-${id}"]`).exists()).toBe(false)
    }
    expect(w.find('[data-testid="exec-delete-4"]').exists()).toBe(true)
    w.unmount()
  })

  it('点「删除」走统一的确认 → 删除流程,删完重取当前页与 KPI', async () => {
    const { w } = await mountList([rowOf(1, { capabilities: caps({ delete: true }) })])
    vi.mocked(listExecutions).mockClear()
    vi.mocked(getExecutionsSummary).mockClear()
    await w.find('[data-testid="exec-delete-1"]').trigger('click')
    await flushPromises()
    expect(removeExecution).toHaveBeenCalledTimes(1)
    const [id, remove] = vi.mocked(removeExecution).mock.calls[0]!
    expect(id).toBe(1)
    expect(typeof remove).toBe('function')
    expect(listExecutions).toHaveBeenCalledTimes(1)
    expect(getExecutionsSummary).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('确认框里取消:不重取列表', async () => {
    vi.mocked(removeExecution).mockResolvedValue(false)
    const { w } = await mountList([rowOf(1, { capabilities: caps({ delete: true }) })])
    vi.mocked(listExecutions).mockClear()
    await w.find('[data-testid="exec-delete-1"]').trigger('click')
    await flushPromises()
    expect(removeExecution).toHaveBeenCalledWith(1, expect.any(Function))
    expect(listExecutions).not.toHaveBeenCalled()
    w.unmount()
  })

  it('点行上的「删除」不会顺带展开那一行', async () => {
    const { w } = await mountList([rowOf(1, { capabilities: caps({ delete: true }) })])
    await w.find('[data-testid="exec-delete-1"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="exec-expand-1"]').exists()).toBe(false)
    w.unmount()
  })
})

// ── 详情 ───────────────────────────────────────────────────────────

const detailOf = (over: Partial<Execution> = {}): Execution => ({
  id: 1, scenario_id: 'sc_demo', status: 'done', total_runs: 4, passed: 3, failed: 1,
  started_at: null, finished_at: null, has_scenario_snapshot: false, batch_id: null,
  consecutive_failures: 0, config: {}, capabilities: NONE,
  ...over,
})

async function mountDetail(detail: Execution) {
  const execStore = useExecutionsStore()
  execStore.detail = detail
  execStore.fetchDetail = vi.fn().mockResolvedValue(detail)
  const router = makeRouter()
  router.push('/executions/1#detail')
  await router.isReady()
  const w = mount(Executions, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

const named = (w: ReturnType<typeof mount>, text: string) =>
  w.findAll('button').filter((b) => b.text() === text)

describe('Executions — 详情页的取消与删除', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('取消 = 资格 ∧ 状态位', async () => {
    const w1 = await mountDetail(detailOf({
      status: 'running', cancelable: true, capabilities: caps({ cancel: true, rerun: false }),
    }))
    expect(named(w1, '取消')).toHaveLength(1)
    w1.unmount()

    // 状态上可取消,但这个主体没有资格
    const w2 = await mountDetail(detailOf({
      status: 'running', cancelable: true, capabilities: caps({ cancel: false, rerun: false }),
    }))
    expect(named(w2, '取消')).toHaveLength(0)
    w2.unmount()

    // 有资格,但状态不可取消
    const w3 = await mountDetail(detailOf({
      status: 'running', cancelable: false, capabilities: caps({ cancel: true, rerun: false }),
    }))
    expect(named(w3, '取消')).toHaveLength(0)
    w3.unmount()
  })

  it('删除 = 资格 ∧ 终态;点击走 removeExecution(此前详情页恒显示)', async () => {
    const w1 = await mountDetail(detailOf({ capabilities: caps({ delete: true }) }))
    expect(w1.find('[data-testid="exec-delete"]').exists()).toBe(true)
    await w1.find('[data-testid="exec-delete"]').trigger('click')
    await flushPromises()
    expect(removeExecution).toHaveBeenCalledTimes(1)
    expect(vi.mocked(removeExecution).mock.calls[0][0]).toBe(1)
    w1.unmount()

    // 没资格(成员看项目管理员的执行;或归档项目 —— 删除是扩张动作)
    const w2 = await mountDetail(detailOf({ capabilities: caps({ delete: false }) }))
    expect(w2.find('[data-testid="exec-delete"]').exists()).toBe(false)
    w2.unmount()

    // 有资格,但还在飞(端点 409 execution_not_terminal)
    const w3 = await mountDetail(detailOf({
      status: 'running', cancelable: true, capabilities: caps({ cancel: true, delete: true }),
    }))
    expect(w3.find('[data-testid="exec-delete"]').exists()).toBe(false)
    w3.unmount()
  })
})
