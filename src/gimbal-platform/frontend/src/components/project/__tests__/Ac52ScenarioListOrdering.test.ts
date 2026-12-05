/**
 * AC-52 列表防乱序 —— 切片 12「列表接入」验收钉(跨项目与同项目连续
 * 筛选分别验证)。
 *
 * 场景模块(项目桶)是切片 12 的接线代表:ProjectScenariosTab 走
 * listProjectScenarios 项目路径(useScenarioListView → useServerList,
 * 切片 9 范式:参数变化先失效再拉;卸载取消在飞;过期响应零写入)。
 *
 *  - 同项目连续筛选:首拉在飞时改筛选词 → 防抖窗口内落地的旧响应
 *    零写入,防抖后的新参数请求才落 items;
 *  - 跨项目:项目 A 的响应在卸载后才落地 → 零写入(草稿/缓存/展示
 *    三不沾),项目 B 的挂载只消费 B 的响应。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import * as composerApi from '@/api/scenario-composer'
import * as suitesApi from '@/api/suites'
import type { ScenarioListItem } from '@/types/scenario-composer'

vi.mock('@/api/scenario-composer', () => ({
  listScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  listProjectScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
  fetchScenarioFacets: vi.fn().mockResolvedValue({ modules: [], systems: [], tags: [], authors: [], priorities: [] }),
  fetchProjectScenarioFacets: vi.fn().mockResolvedValue({ modules: [], systems: [], tags: [], authors: [], priorities: [] }),
  listDataSets: vi.fn().mockResolvedValue([]),
  runScenario: vi.fn().mockResolvedValue({ runId: 'r' }),
  executeProjectScenario: vi.fn().mockResolvedValue({ runId: 'r' }),
  copyProjectScenario: vi.fn(),
}))
vi.mock('@/api/suites', () => ({
  listSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
  listProjectSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 12 }),
}))
vi.mock('@/api/scenario-filter-groups', () => ({
  listFilterGroups: vi.fn().mockResolvedValue([]),
  createFilterGroup: vi.fn(),
  deleteFilterGroup: vi.fn().mockResolvedValue(undefined),
}))

function row(id: string): ScenarioListItem {
  return {
    meta: {
      scenarioId: id, name: id, description: '', module: 'm', priority: 1,
      author: 'a', owner: 'a', tags: [], system: [], updateTime: '2026-11-01T00:00:00Z',
    },
    dataSetCount: 0, schemeCount: 0, stepCount: 1, varCount: 0,
    tags: [], starred: false, visibility: 'private',
  } as unknown as ScenarioListItem
}

let router: Router
async function mountTab(projectId: number) {
  if (!router) {
    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div/>' } },
        { path: '/scenarios/:scenarioId/detail', component: { template: '<div/>' } },
        { path: '/composer/new', component: { template: '<div/>' } },
      ],
    })
    await router.push('/')
    await router.isReady()
  }
  return mount(ProjectScenariosTab, {
    props: { projectId, canCreate: true },
    global: { plugins: [router] },
  })
}

describe('AC-52 列表防乱序(切片 12:场景模块项目桶)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(composerApi.fetchProjectScenarioFacets).mockResolvedValue(
      { modules: [], systems: [], tags: [], authors: [], priorities: [] })
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
      { items: [], total: 0, page: 1, pageSize: 20 })
    vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
      { items: [], total: 0, page: 1, pageSize: 12 })
  })

  it('同项目连续筛选:首拉在飞时改词,旧响应(防抖窗口内落地)零写入', async () => {
    // 首拉挂起;筛选后的响应立即就绪
    let resolveFirst!: (v: unknown) => void
    const pending = new Promise<unknown>((r) => { resolveFirst = r })
    vi.mocked(composerApi.listProjectScenarios).mockImplementationOnce(
      () => pending as never)
    vi.mocked(composerApi.listProjectScenarios).mockImplementation(
      async (_pid, p) => ({ items: [row(`sc-${p?.q ?? ''}-hit`)], total: 1, page: 1, pageSize: 20 }))

    const w = await mountTab(7)
    await flushPromises()
    expect(w.find('[data-testid="prj-scen-q"]').exists()).toBe(true)
    // 首拉仍在飞 → loading
    expect(w.text()).toContain('加载中')

    // 防抖窗口内改筛选词(切片 9:立即失效旧 seq,300ms 防抖后按新参数拉)
    await w.find('[data-testid="prj-scen-q"]').setValue('退款')
    resolveFirst({ items: [row('sc-stale')], total: 1, page: 1, pageSize: 20 })
    await flushPromises()
    // 旧响应(项目 7 无词首拉)落地但已过期 → 不写 items
    expect(w.text()).not.toContain('sc-stale')

    // 防抖后的新参数请求落地 → 写入
    await new Promise((r) => setTimeout(r, 350))
    await flushPromises()
    const last = vi.mocked(composerApi.listProjectScenarios).mock.lastCall
    expect(last?.[0]).toBe(7)
    expect(last?.[1]).toEqual(expect.objectContaining({ q: '退款' }))
    expect(w.text()).toContain('sc-退款-hit')
    expect(w.text()).not.toContain('sc-stale')
    w.unmount()
  })

  it('跨项目:项目 A 卸载后落地的响应零写入,项目 B 只消费 B 的数据', async () => {
    let resolveA!: (v: unknown) => void
    const pendingA = new Promise<unknown>((r) => { resolveA = r })
    vi.mocked(composerApi.listProjectScenarios).mockImplementation((pid) => {
      if (pid === 7) {
        return pendingA as never
      }
      return Promise.resolve({ items: [row('sc-of-8')], total: 1, page: 1, pageSize: 20 })
    })

    const wa = await mountTab(7)
    await flushPromises()
    expect(wa.text()).toContain('加载中')   // A 的首拉还在飞
    wa.unmount()                            // 切到项目 B(A 卸载 → 在飞作废)

    resolveA({ items: [row('sc-stale-7')], total: 1, page: 1, pageSize: 20 })

    const wb = await mountTab(8)
    await flushPromises()
    // B 只渲染 B 的行;A 的迟到响应(已卸载 → seq 作废)零写入
    expect(wb.text()).toContain('sc-of-8')
    expect(wb.text()).not.toContain('sc-stale-7')
    expect(vi.mocked(composerApi.listProjectScenarios).mock.lastCall?.[0]).toBe(8)
    wb.unmount()
  })
})
