/**
 * useGlobalSearch + TopbarSearch + SearchPalette — 顶栏全局检索(Ctrl+K)。
 *
 * 契约:
 * - 检索源注册表:项目 / 场景 / 套件 / 执行;服务端 q 下推(项目客户端过滤);
 *   每组上限 5;
 * - 300ms 防抖 + seq 竞态:慢响应晚到即丢弃;空词即清;
 * - 触发器在操作区之前(四钮 DOM 序不变),窄屏退化只剩图标;
 * - Ctrl+K / ⌘K 全局打开;must_change_password 态不响应;Esc 关闭、关闭清词;
 * - 面板:↑↓ 选中、Enter 跳转、分组渲染、空态 / 检索中。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { defineComponent } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import {
  useGlobalSearch, DEFAULT_SEARCH_SOURCES, type SearchHit, type SearchSource,
} from '@/composables/useGlobalSearch'

vi.mock('@/api/projects', () => ({ listMemberProjects: vi.fn() }))
vi.mock('@/api/scenario-composer', () => ({ listScenarioOptions: vi.fn(), getScenario: vi.fn() }))
vi.mock('@/api/suites', () => ({ listSuites: vi.fn(), getSuite: vi.fn() }))
vi.mock('@/api/executions', () => ({ listExecutions: vi.fn() }))
vi.mock('@/api/notifications', () => ({
  unreadCount: vi.fn().mockResolvedValue({ count: 0 }),
  list: vi.fn().mockResolvedValue({ items: [], unread: 0 }),
  markRead: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/access-tokens', () => ({ listAccessTokens: vi.fn().mockRejectedValue(new Error('x')) }))
import * as projects from '@/api/projects'
import * as composer from '@/api/scenario-composer'
import * as suites from '@/api/suites'
import * as executions from '@/api/executions'
import TopbarSearch from '@/components/chrome/TopbarSearch.vue'
import { useAuthStore } from '@/stores/auth'

const tick = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** 在真实组件 setup 里调用(onBeforeUnmount 需要组件实例) */
function setupSearch(sources: SearchSource[]) {
  let api!: ReturnType<typeof useGlobalSearch>
  const Probe = defineComponent({ setup() { api = useGlobalSearch(sources); return () => null } })
  const w = mount(Probe)
  return { api, w }
}

describe('useGlobalSearch — 数据层', () => {
  it('默认注册表四类源,顺序 = 项目 / 场景 / 套件 / 执行', () => {
    expect(DEFAULT_SEARCH_SOURCES.map((s) => s.key)).toEqual(['projects', 'scenarios', 'suites', 'executions'])
  })

  it('空词即清且不发请求', async () => {
    const run = vi.fn().mockResolvedValue([])
    const { api, w } = setupSearch([{ key: 'projects', label: '项目', search: run }])
    api.setQuery('')
    await tick(350)
    expect(run).not.toHaveBeenCalled()
    expect(api.hits.value).toEqual([])
    expect(api.loading.value).toBe(false)
    w.unmount()
  })

  it('300ms 防抖:连打只发末次;结果按源分组', async () => {
    const hits: SearchHit[] = [{ group: 'projects', label: '项目 A', to: '/projects/7' }]
    const search = vi.fn().mockResolvedValue(hits)
    const { api, w } = setupSearch([{ key: 'projects', label: '项目', search }])
    api.setQuery('a')
    api.setQuery('ab')
    expect(api.loading.value).toBe(true)
    await tick(150)
    expect(search).not.toHaveBeenCalled()
    await tick(200)
    expect(search).toHaveBeenCalledTimes(1)
    expect(search).toHaveBeenCalledWith('ab')
    await flushPromises()
    expect(api.loading.value).toBe(false)
    expect(api.groups.value).toEqual([{ key: 'projects', label: '项目', hits }])
    w.unmount()
  })

  it('竞态:慢响应晚到即丢弃(seq 守卫);慢源不拖住快源,某源失败不影响其他源', async () => {
    const resolvers: Array<(v: SearchHit[]) => void> = []
    const slow = () => new Promise<SearchHit[]>((r) => { resolvers.push(r) })
    const fast = vi.fn().mockResolvedValue([{ group: 'scenarios', label: 'S1', to: '/x' }])
    const failing = vi.fn().mockRejectedValue(new Error('boom'))
    const { api, w } = setupSearch([
      { key: 'projects', label: '项目', search: slow },
      { key: 'scenarios', label: '场景', search: fast },
      { key: 'suites', label: '套件', search: failing },
    ])
    api.setQuery('q')
    await tick(320)
    // 项目源还挂着,场景源已经落地(不等待慢源);仍有在飞 → loading
    expect(api.hits.value.map((h) => h.label)).toEqual(['S1'])
    expect(api.loading.value).toBe(true)
    // 第二次查询:快源命中新结果;第一次的慢响应此时晚到 → 丢弃
    api.setQuery('qq')
    await tick(320)
    expect(api.hits.value.map((h) => h.label)).toEqual(['S1'])
    resolvers[0]!([{ group: 'projects', label: '旧结果', to: '/old' }])
    await flushPromises()
    expect(api.hits.value.map((h) => h.label)).toEqual(['S1'])
    // 第二次查询自己的慢响应到达 → 落地(它不过期);全部落地 → loading 收
    resolvers[1]!([{ group: 'projects', label: '新结果', to: '/new' }])
    await flushPromises()
    expect(api.hits.value.map((h) => h.label).sort()).toEqual(['S1', '新结果'])
    expect(api.loading.value).toBe(false)
    w.unmount()
  })

  it('reset:清词、清结果、作废在飞', async () => {
    const search = vi.fn().mockResolvedValue([{ group: 'projects', label: 'P', to: '/p' }])
    const { api, w } = setupSearch([{ key: 'projects', label: '项目', search }])
    api.setQuery('q')
    api.reset()
    await tick(350)
    expect(search).not.toHaveBeenCalled()
    expect(api.query.value).toBe('')
    expect(api.loading.value).toBe(false)
    w.unmount()
  })
})

describe('默认检索源 — 参数下推与命中映射', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('场景 / 套件 / 执行吃 q;项目客户端按名称过滤', async () => {
    vi.mocked(projects.listMemberProjects).mockResolvedValue([
      { id: 1, name: '订单中心', kind: 'normal' }, { id: 2, name: '支付网关', kind: 'public' },
    ] as never)
    vi.mocked(composer.listScenarioOptions).mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '登录验证', visibility: 'private', owner: 'qa' }], total: 1, page: 1, pageSize: 5,
    })
    vi.mocked(suites.listSuites).mockResolvedValue({
      items: [{ suiteId: 3, name: '冒烟集', mode: 'aggregate', memberCount: 4 }], total: 1, page: 1, pageSize: 5,
    } as never)
    vi.mocked(executions.listExecutions).mockResolvedValue({
      items: [{ id: 88, scenario_display_name: '登录验证', scenario_id: 'sc-1', status: 'passed' }],
      total: 1, page: 1, pageSize: 5, failedTotal: 0,
    } as never)
    const by = Object.fromEntries(DEFAULT_SEARCH_SOURCES.map((s) => [s.key, s]))
    expect(await by.projects!.search('订单')).toEqual([{ group: 'projects', label: '订单中心', sub: '协作', to: '/projects/1' }])
    expect(await by.scenarios!.search('登录')).toEqual([{ group: 'scenarios', label: '登录验证', sub: '私有 · qa', to: '/scenarios/sc-1/detail' }])
    expect(composer.listScenarioOptions).toHaveBeenCalledWith({ q: '登录', scope: 'all', page_size: 5 })
    expect(await by.suites!.search('冒烟')).toEqual([{ group: 'suites', label: '冒烟集', sub: 'aggregate · 4 场景', to: '/suites/3' }])
    expect(suites.listSuites).toHaveBeenCalledWith({ q: '冒烟', scope: 'all', page_size: 5 })
    expect(await by.executions!.search('登录')).toEqual([{ group: 'executions', label: '登录验证', sub: '#88 · passed', to: '/executions/88' }])
    expect(executions.listExecutions).toHaveBeenCalledWith({ q: '登录', pageSize: 5 })
  })
})

describe('TopbarSearch — 入口与快捷键', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setActivePinia(createPinia())
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice', role: 'user' } as never
  })
  afterEach(() => { document.body.innerHTML = ''; document.body.style.overflow = '' })

  async function mountSearch() {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }] })
    await router.push('/home')
    await router.isReady()
    // Teleport 在 jsdom 里铺回组件内(全屏 overlay 的定位/层级无意义,内容照测)
    const w = mount(TopbarSearch, { attachTo: document.body, global: { plugins: [router], stubs: { teleport: true } } })
    await flushPromises()
    return { w, router }
  }

  it('触发器 = 药丸钮(搜索 + 快捷键 kbd),窄屏文字与 kbd 隐藏(xl:inline)', async () => {
    const { w } = await mountSearch()
    const t = w.get('[data-testid="topbar-search-trigger"]')
    expect(t.classes()).toEqual(expect.arrayContaining(['h-8', 'rounded-md', 'border']))
    expect(t.text()).toContain('搜索')
    expect(t.find('kbd').classes()).toContain('xl:inline')
    expect(w.find('[data-testid="search-palette"]').exists()).toBe(false)
    w.unmount()
  })

  it('Ctrl+K 打开面板并聚焦输入;Esc 关闭;关闭清词', async () => {
    const { w } = await mountSearch()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }))
    await flushPromises()
    const input = w.find('[data-testid="search-input"]')
    expect(input.exists()).toBe(true)
    expect(document.activeElement).toBe(input.element as HTMLInputElement)
    await input.setValue('登录')
    expect((input.element as HTMLInputElement).value).toBe('登录')
    await input.trigger('keydown', { key: 'Escape' })
    await flushPromises()
    expect(w.find('[data-testid="search-palette"]').exists()).toBe(false)
    // 重开是空词
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true, cancelable: true }))
    await flushPromises()
    expect((w.get('[data-testid="search-input"]').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('全屏 overlay:role=dialog、锁页面滚动;点遮罩关闭并恢复滚动', async () => {
    const { w } = await mountSearch()
    document.body.style.overflow = 'auto'
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }))
    await flushPromises()
    const overlay = w.get('[data-testid="search-overlay"]')
    expect(overlay.attributes('role')).toBe('dialog')
    expect(overlay.attributes('aria-modal')).toBe('true')
    expect(overlay.classes()).toEqual(expect.arrayContaining(['fixed', 'inset-0', 'z-[1400]']))
    expect(document.body.style.overflow).toBe('hidden')
    await w.get('[data-testid="search-backdrop"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="search-overlay"]').exists()).toBe(false)
    expect(document.body.style.overflow).toBe('auto')
    w.unmount()
  })

  it('must_change_password 态:Ctrl+K 不响应;无修饰键的 k 不响应', async () => {
    useAuthStore().mustChangePassword = true
    const { w } = await mountSearch()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }))
    await flushPromises()
    expect(w.find('[data-testid="search-palette"]').exists()).toBe(false)
    useAuthStore().mustChangePassword = false
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', bubbles: true, cancelable: true }))
    await flushPromises()
    expect(w.find('[data-testid="search-palette"]').exists()).toBe(false)
    w.unmount()
  })

  it('输入后出分组结果;↑↓ 选中、Enter 跳转', async () => {
    vi.mocked(composer.listScenarioOptions).mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '登录验证', visibility: 'private', owner: 'qa' },
        { scenarioId: 'sc-2', name: '登录回归', visibility: 'public', owner: 'dev' }], total: 2, page: 1, pageSize: 5,
    })
    vi.mocked(projects.listMemberProjects).mockResolvedValue([{ id: 1, name: '登录平台', kind: 'normal' }] as never)
    vi.mocked(suites.listSuites).mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 5 })
    vi.mocked(executions.listExecutions).mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 5, failedTotal: 0 } as never)
    const { w, router } = await mountSearch()
    // 走快捷键打开全屏面板
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }))
    await flushPromises()
    const input = w.get('[data-testid="search-input"]')
    await input.setValue('登录')
    expect(w.find('[data-testid="search-loading"]').exists()).toBe(true)
    await tick(320)
    await flushPromises()
    const groups = w.findAll('[data-testid^="search-group-"]').map((g) => g.attributes('data-testid'))
    expect(groups).toEqual(['search-group-projects', 'search-group-scenarios'])
    const hits = w.findAll('[data-testid="search-hit-scenarios"]')
    expect(hits.map((h) => h.text())).toEqual(['登录验证私有 · qa', '登录回归公共 · dev'])
    // ↓ 一次从「无选中」落到首条(项目组在前),Enter 跳首条
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/1')
    w.unmount()
  })
})
