/**
 * ExecutionsList — 展开行「下一步」不留点不动的入口。
 *
 * 《行操作菜单梳理》删除 4(2026-12-09):「用这次执行做来源分析」自上线起恒置灰
 * (字段来源分析没有实现,悬停提示说的也是内部说法),这里钉住它不在 —— 占位哪天
 * 又加回来就转红。建件与 mock 结构抄 Executions.capabilities.test.ts。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ExecutionsList from '@/views/ExecutionsList.vue'
import { listExecutions } from '@/api/executions'
import type { ExecutionCapabilities, ExecutionListItem } from '@/api/executions'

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
    getScenarioSnapshot: vi.fn().mockRejectedValue(new Error('no snapshot')),
  }
})
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

const NONE: ExecutionCapabilities = { cancel: false, delete: false, rerun: false }

function rowOf(id: number, caps: ExecutionCapabilities): ExecutionListItem {
  return {
    id, scenario_id: `sc_${id}`, status: 'done', passed: 1, failed: 0, total_runs: 1,
    started_at: null, finished_at: null, has_scenario_snapshot: false, batch_id: null,
    consecutive_failures: 0, source_type: 'scenario', suite_id: null,
    configSummary: {}, capabilities: caps,
  }
}

async function mountList(rows: ExecutionListItem[]) {
  vi.mocked(listExecutions).mockResolvedValue({
    items: rows, total: rows.length, page: 1, pageSize: 10, failedTotal: 0 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/executions', component: { template: '<div/>' } }],
  })
  router.push('/executions')
  await router.isReady()
  const w = mount(ExecutionsList, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

async function expand(w: ReturnType<typeof mount>, id: number) {
  await w.find(`[data-testid="exec-list-row-${id}"]`).trigger('click')
  await flushPromises()
  return w.find(`[data-testid="exec-expand-${id}"]`)
}

describe('ExecutionsList — 展开行「下一步」不留点不动的入口', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('有重跑资格:展开行只有「查看详情」与重跑', async () => {
    const w = await mountList([rowOf(1, { ...NONE, rerun: true })])
    const expanded = await expand(w, 1)
    expect(expanded.exists()).toBe(true)
    expect(expanded.findAll('button').map((b) => b.text())).toEqual(['查看详情', '同配置重跑'])
    w.unmount()
  })

  it('没有任何资格:展开行只剩「查看详情」,也不拿置灰的占位凑数', async () => {
    const w = await mountList([rowOf(2, NONE)])
    const expanded = await expand(w, 2)
    expect(expanded.findAll('button').map((b) => b.text())).toEqual(['查看详情'])
    w.unmount()
  })

  it('「用这次执行做来源分析」的占位不在:没有这个按钮,展开行里没有置灰的按钮', async () => {
    const w = await mountList([rowOf(3, { ...NONE, rerun: true })])
    const expanded = await expand(w, 3)
    expect(expanded.text()).not.toContain('用这次执行做来源分析')
    expect(expanded.findAll('button[disabled]')).toHaveLength(0)
    // 悬停提示(内部说法)也不该跟着占位回来
    expect(w.html()).not.toContain('carry 快照落库')
    w.unmount()
  })

  it('页头说明不再指向一个不存在的入口;页面定位不变', async () => {
    const w = await mountList([rowOf(4, NONE)])
    // 说明文字挂在问号图标的 data-tip 上(QTip 的约定,弹层走 portal 不好断言)
    const tips = w.findAll('[data-tip]').map((el) => el.attributes('data-tip') ?? '').join('\n')
    expect(tips).toContain('台账只记事实,判断留给字段来源分析')
    expect(tips).toContain('尚未实现')
    expect(tips).not.toContain('入口是灰的')
    expect(tips).not.toContain('它拿走 execution id')
    w.unmount()
  })
})
