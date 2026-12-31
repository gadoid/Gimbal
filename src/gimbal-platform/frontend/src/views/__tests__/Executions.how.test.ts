/**
 * Executions.vue — 「当时如何执行」与重跑入口(页面稿 P15;第五步 5-5)。
 *
 * 执行明细 tab 多两块:当时如何执行(config_json 里此前被隐藏的生效配置 / 凭证池 /
 * 换用表 / carry / 圈定 / 临时调整)与执行上下文快照(脱敏读面;没有快照写
 * 「未记录」)。页头多一个重跑键:资格 = 能力位 rerun ∧ 已收口 ∧ 挂真实场景;点了
 * 先开「重跑前说明」,确认后才发起并跳到新执行。建件与 mock 结构抄 Executions.test.ts。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import Executions from '@/views/Executions.vue'
import { getExecutionContext, getRerunPreview, rerunExecution } from '@/api/executions'
import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { useExecutionsStore } from '@/stores/executions'
import type { Execution } from '@/api/executions'

vi.mock('@/api/executions', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/executions')>()
  return {
    ...orig,
    cancelExecution: vi.fn().mockResolvedValue({}),
    rerunExecution: vi.fn().mockResolvedValue({ runId: 'run-9', executionId: 99 }),
    getRerunPreview: vi.fn().mockResolvedValue({
      mode: 'replay', note: null, suiteId: null, link: null,
      replayed: [{ key: 'scheme', label: '执行方案', value: '回归 · sch-7', recorded: true }],
      resolved: [{ key: 'scenarioContent', label: '场景内容', value: '当前版本', recorded: true }],
      dropped: [],
    }),
    getExecutionContext: vi.fn().mockResolvedValue({
      recorded: false, shape: 'none', execConfig: null, env: null, slotMap: {}, circled: [],
      participantOverrides: [], accounts: [], addresses: [], rowBindings: [], carrySteps: [],
      carryRules: {}, credProjectId: null,
    }),
    listExecutions: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    getExecutionsSummary: vi.fn().mockResolvedValue({
      windowDays: 7, totalExecutions: 0, totalRuns: 0, passedRuns: 0,
      failedRuns: 0, passRate: null, avgDurationSec: null,
      repeatFailureScenarios: 0, activeExecutions: 0, todayExecutions: 0,
    }),
  }
})
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...orig,
    listExecConfigs: vi.fn().mockResolvedValue([{ id: 12, name: '回归配置' } as never]),
    listProjectExecConfigs: vi.fn().mockResolvedValue([]),
  }
})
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
    ],
  })
}

const base: Execution = {
  id: 1, scenario_id: 'sc_demo', status: 'done', total_runs: 1, passed: 1, failed: 0,
  started_at: null, finished_at: null, has_scenario_snapshot: false, config: {},
  source_type: 'scenario', capabilities: { cancel: false, delete: false, rerun: false },
} as unknown as Execution

async function mountPage(detail: Execution) {
  const execStore = useExecutionsStore()
  execStore.detail = detail
  execStore.fetchDetail = vi.fn().mockResolvedValue(detail)
  execStore.startPolling = vi.fn().mockReturnValue(() => undefined)
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
  const router = makeRouter()
  router.push('/executions/1#detail')
  await router.isReady()
  const w = mount(Executions, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  return { w, router }
}

function q(testid: string): HTMLElement | null {
  return document.querySelector(`[data-testid="${testid}"]`)
}

describe('Executions.vue — 当时如何执行', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
  })

  it('执行明细里多一块「当时如何执行」:配置名按现名,未记录置灰', async () => {
    const { w } = await mountPage({ ...base, config: {
      execSlotMap: { maker: 'maker-zhang' }, execConfigId: 12, execConfigSource: 'scheme',
      credentialSource: 'project', credentialProjectId: 4, execCircledAliases: [],
    } } as Execution)
    await flushPromises()
    expect(w.get('[data-testid="exec-how-execConfig"]').text()).toBe('方案固定 · 回归配置')
    expect(listExecConfigs).toHaveBeenCalled()
    // 用了项目凭证池才去读该项目的配置
    expect(listProjectExecConfigs).toHaveBeenCalledWith(4)
    expect(w.get('[data-testid="exec-how-slotMap"]').text()).toBe('maker → maker-zhang')
    w.unmount()
  })

  it('旧记录:五行写「未记录」', async () => {
    const { w } = await mountPage({ ...base, config: { runId: 'r', scenarioId: 'sc_demo' } } as Execution)
    for (const key of ['execConfig', 'slotMap', 'carryOverrides', 'carryRemovals', 'circled']) {
      expect(w.get(`[data-testid="exec-how-${key}"]`).text(), key).toBe('未记录')
    }
    w.unmount()
  })

  it('执行上下文快照:没有快照写「未记录」;有快照出账户表', async () => {
    const { w } = await mountPage(base)
    expect(getExecutionContext).toHaveBeenCalledWith(1)
    expect(w.get('[data-testid="exec-context-empty"]').text()).toContain('未记录')
    w.unmount()
    vi.mocked(getExecutionContext).mockResolvedValue({
      recorded: true, shape: 'cases', execConfig: { id: 12, source: 'scheme', revision: 4 },
      env: null, slotMap: {}, circled: [], participantOverrides: [],
      accounts: [{ entry: 'maker-zhang', username: 'zhang', masked: false, exists: true,
        system: 'erp', envId: 3, envLabel: null, isDefault: false, loginUrl: null }],
      addresses: [], rowBindings: [], carrySteps: [], carryRules: {}, credProjectId: null,
    })
    const again = await mountPage(base)
    expect(again.w.get('[data-testid="exec-context-account-maker-zhang"]').text()).toContain('zhang')
    again.w.unmount()
  })
})

describe('Executions.vue — 重跑入口走「重跑前说明」', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
  })

  it('资格 = 能力位 rerun ∧ 已收口 ∧ 挂真实场景', async () => {
    const cases: Array<[Execution, boolean]> = [
      [{ ...base, capabilities: { cancel: false, delete: false, rerun: true } } as Execution, true],
      // 在飞
      [{ ...base, status: 'running', capabilities: { cancel: false, delete: false, rerun: true } } as Execution, false],
      // 没资格
      [base, false],
      // Suite / 临时调用:位真也不给(后端本就给假,这里只钉前端不自推)
      [{ ...base, source_type: 'suite', scenario_id: null,
        capabilities: { cancel: false, delete: false, rerun: true } } as Execution, false],
      [{ ...base, source_type: 'ad_hoc', scenario_id: null,
        capabilities: { cancel: false, delete: false, rerun: true } } as Execution, false],
    ]
    for (const [detail, expected] of cases) {
      const { w } = await mountPage(detail)
      expect(w.find('[data-testid="exec-rerun"]').exists()).toBe(expected)
      w.unmount()
    }
  })

  it('点了先开说明、不发起;确认后发起并跳到新执行', async () => {
    vi.mocked(rerunExecution).mockClear()
    const { w, router } = await mountPage(
      { ...base, capabilities: { cancel: false, delete: false, rerun: true } } as Execution)
    await w.get('[data-testid="exec-rerun"]').trigger('click')
    await flushPromises()
    expect(getRerunPreview).toHaveBeenCalledWith(1)
    expect(rerunExecution).not.toHaveBeenCalled()
    expect(q('rerun-preview-replayed-scheme')?.textContent?.trim()).toBe('回归 · sch-7')
    q('rerun-preview-confirm')!.click()
    await flushPromises()
    expect(rerunExecution).toHaveBeenCalledWith(1)
    expect(router.currentRoute.value.fullPath).toBe('/executions/99')
    w.unmount()
  })
})
