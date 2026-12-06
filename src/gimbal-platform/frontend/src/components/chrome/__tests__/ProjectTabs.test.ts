/**
 * usePinnedProjects + ProjectTabs — 顶栏项目标签区。
 *
 * 契约(☆ 已移到 ProjectSwitcher,本组件只负责标签):
 * - 无钉项目 → 整个标签区不渲染(不留空 flex 项);
 * - 标签 = 全部已钉项目(含当前项目:钉上立即出现;当前 chip 高亮
 *   aria-current,点击原地不重复导航),按钉序;
 * - 持久化 localStorage(chrome.pinned-projects:v1),上限 8(挤掉最早钉的);
 * - 点标签切到该项目并保留当前模块;chip 上的 × 直接取消钉。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectTabs from '@/components/chrome/ProjectTabs.vue'
import { getProjectContext } from '@/api/projects'
import { usePinnedProjects, PINNED_MAX } from '@/composables/usePinnedProjects'
import { useProjectStore } from '@/stores/project'

const mockRoute: {
  path: string
  params: Record<string, string>
  query: Record<string, unknown>
  meta: Record<string, unknown>
} = {
  path: '/projects/7/scenarios', params: { projectId: '7', module: 'scenarios' }, query: {}, meta: {},
}
const push = vi.fn()
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRoute: () => mockRoute, useRouter: () => ({ push }) }
})
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([
    { id: 7, name: '项目 A', kind: 'normal' },
    { id: 8, name: '项目 B', kind: 'private' },
    { id: 9, name: '项目 C', kind: 'public' },
  ]),
  getProjectContext: vi.fn(),
}))
vi.mock('@/components/ui/dropdown-menu', () => ({
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<span class="dd-trigger"><slot /></span>' },
  DropdownMenuContent: { template: '<div class="dd-content"><slot /></div>' },
  DropdownMenuItem: { template: '<div class="dd-item" @click="$emit(\'select\')"><slot /></div>' },
}))

const STORAGE_KEY = 'chrome.pinned-projects:v1'
const stubs = { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }

async function mountTabs() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }] })
  await router.push('/projects/7/scenarios')
  await router.isReady()
  const w = mount(ProjectTabs, { global: { plugins: [router], stubs } })
  await flushPromises()
  return w
}

describe('usePinnedProjects', () => {
  beforeEach(() => { localStorage.clear(); usePinnedProjects().ids.value = [] })

  it('toggle 钉 / 取消钉,按钉序,写 localStorage', () => {
    const p = usePinnedProjects()
    expect(p.toggle(8)).toBe(true)
    expect(p.toggle(9)).toBe(true)
    expect(p.ids.value).toEqual([8, 9])
    expect(JSON.parse(localStorage.getItem(STORAGE_KEY)!)).toEqual([8, 9])
    expect(p.isPinned(8)).toBe(true)
    expect(p.toggle(8)).toBe(false)
    expect(p.ids.value).toEqual([9])
    expect(p.isPinned(null)).toBe(false)
  })

  it('上限 8:超出挤掉最早钉的;已钉的再 toggle = 取消', () => {
    const p = usePinnedProjects()
    for (let i = 1; i <= PINNED_MAX; i++) p.toggle(i)
    expect(p.ids.value).toHaveLength(PINNED_MAX)
    p.toggle(100)
    expect(p.ids.value[0]).toBe(2)
    expect(p.ids.value.at(-1)).toBe(100)
    p.unpin(100)
    expect(p.ids.value).toEqual([2, 3, 4, 5, 6, 7, 8])
    expect(p.toggle(3)).toBe(false)
    expect(p.ids.value).toEqual([2, 4, 5, 6, 7, 8])
  })
})

describe('ProjectTabs', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    usePinnedProjects().ids.value = []
    mockRoute.path = '/projects/7/scenarios'
    mockRoute.params = { projectId: '7', module: 'scenarios' }
    mockRoute.meta = {}
    push.mockReset()
  })

  it('未钉任何项目:整个标签区不渲染', async () => {
    const w = await mountTabs()
    expect(w.find('[data-testid="project-tabs"]').exists()).toBe(false)
    expect(w.find('[data-testid="project-tabs-box"]').exists()).toBe(false)
    w.unmount()
  })

  it('已钉项目全部入列(含当前),当前 chip 高亮(aria-current)', async () => {
    usePinnedProjects().toggle(7)
    usePinnedProjects().toggle(8)
    const w = await mountTabs()
    // 裸 <template> 会被浏览器当真实元素,标签盒因此不参与布局 → 钉住回归
    expect(w.get('[data-testid="project-tabs"]').find('template').exists()).toBe(false)
    const chips = w.findAll('[data-testid^="project-tab-"]').filter((c) => !c.attributes('data-testid')!.includes('close'))
    expect(chips.map((c) => c.text().replace('×', ''))).toEqual(['项目 A', '项目 B'])
    expect(chips[0]!.attributes('title')).toBe('项目 A')
    expect(chips[0]!.attributes('aria-current')).toBe('true')
    expect(chips[1]!.attributes('aria-current')).toBeUndefined()
    // 点当前项目的 chip = 原地,不发起重复导航
    await chips[0]!.trigger('click')
    expect(push).not.toHaveBeenCalled()
    w.unmount()
  })

  it('点标签切项目并保留当前模块;不在项目页时落项目首页', async () => {
    usePinnedProjects().toggle(8)
    const w = await mountTabs()
    await w.get('[data-testid="project-tab-8"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/projects/8/scenarios')
    // 不在项目页(当前项目 ≠ 8)→ 落项目首页
    mockRoute.params = {}
    mockRoute.path = '/services'
    await flushPromises()
    await w.get('[data-testid="project-tab-8"]').trigger('click')
    expect(push).toHaveBeenLastCalledWith('/projects/8')
    w.unmount()
  })

  it('DP-07 切换规则与切换器同源:分析组列表换 projectId;资源详情落目标项目的对应模块列表', async () => {
    usePinnedProjects().toggle(8)
    const w = await mountTabs()
    // 分析组列表(执行记录):保留列表类型,原地替换 ?projectId
    mockRoute.params = {}
    mockRoute.path = '/executions'
    mockRoute.meta = {}
    await flushPromises()
    await w.get('[data-testid="project-tab-8"]').trigger('click')
    expect(push).toHaveBeenLastCalledWith({ path: '/executions', query: { projectId: '8' } })

    // 资源详情(编排器):目标项目的场景库
    mockRoute.params = { scenarioId: 'sc-1' }
    mockRoute.path = '/composer/sc-1'
    mockRoute.meta = { projectModule: 'scenarios' }
    await flushPromises()
    await w.get('[data-testid="project-tab-8"]').trigger('click')
    expect(push).toHaveBeenLastCalledWith('/projects/8/scenarios')
    w.unmount()
  })

  it('离开项目回到工作台后:不粘滞高亮旧项目,点击刚离开的已钉项目可直接跳回', async () => {
    usePinnedProjects().toggle(7)
    usePinnedProjects().toggle(8)
    useProjectStore().currentId = 7
    mockRoute.path = '/home'
    mockRoute.params = {}
    const w = await mountTabs()
    const chip7 = w.get('[data-testid="project-tab-7"]')
    expect(chip7.attributes('aria-current')).toBeUndefined()
    expect(chip7.classes()).not.toContain('bg-nav-selected')
    await chip7.trigger('click')
    expect(push).toHaveBeenCalledWith('/projects/7')
    w.unmount()
  })

  it('项目 → 全局页:延续最近项目(chip 高亮);进工作台(release)后不再高亮', async () => {
    usePinnedProjects().toggle(7)
    const store = useProjectStore()
    vi.mocked(getProjectContext).mockResolvedValue({
      id: 7, name: '项目 A', kind: 'normal', capabilities: {}, effectivePermissions: {}, configuration: {},
    } as never)
    store.enter(7)
    await flushPromises()
    store.leave() // ProjectLayout 卸载:只解绑,保留最近项目
    mockRoute.path = '/services'
    mockRoute.params = {}
    const w = await mountTabs()
    expect(w.get('[data-testid="project-tab-7"]').attributes('aria-current')).toBeDefined()

    store.release()
    await flushPromises()
    expect(w.get('[data-testid="project-tab-7"]').attributes('aria-current')).toBeUndefined()
    w.unmount()
  })

  it('chip 上的 × 取消钉且不触发切换', async () => {
    usePinnedProjects().toggle(8)
    const w = await mountTabs()
    await w.get('[data-testid="project-tab-close-8"]').trigger('click')
    expect(usePinnedProjects().ids.value).toEqual([])
    expect(push).not.toHaveBeenCalled()
    w.unmount()
  })


})
