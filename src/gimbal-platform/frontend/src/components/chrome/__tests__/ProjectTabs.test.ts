/**
 * usePinnedProjects + ProjectTabs — 顶栏项目标签区。
 *
 * 契约(☆ 已移到 ProjectSwitcher,本组件只负责标签):
 * - 无钉项目 → 整个标签区不渲染(不留空 flex 项);
 * - 标签 = 全部已钉项目(含当前项目:钉上立即出现;当前 chip 高亮
 *   aria-current,点击原地不重复导航),按钉序;
 * - 持久化 localStorage,**按账号分键**(chrome.pinned-projects:v1:<用户名>),
 *   上限 8(挤掉最早钉的);同机换账号,顶栏是新账号自己钉的那一份(2026-12-06
 *   前全浏览器一把键,换账号后沿用上一个账号钉的项目,没权限的挂成「项目 #18」);
 * - 点标签切到该项目并保留当前模块;chip 上的 × 直接取消钉。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectTabs from '@/components/chrome/ProjectTabs.vue'
import { getProjectContext, listProjects } from '@/api/projects'
import { usePinnedProjects, PINNED_MAX } from '@/composables/usePinnedProjects'
import { useProjectNames } from '@/composables/useProjectNames'
import { useProjectStore } from '@/stores/project'
import { useAuthStore } from '@/stores/auth'

const mockRoute: {
  path: string
  params: Record<string, string>
  query: Record<string, unknown>
  meta: Record<string, unknown>
} = {
  path: '/projects/7/scenarios', params: { projectId: '7', module: 'scenarios' }, query: {}, meta: {},
}
const push = vi.fn()
/** listProjects 的默认返回(每个身份都看得到这三个项目) */
const { DEFAULT_ROWS } = vi.hoisted(() => ({
  DEFAULT_ROWS: [
    { id: 7, name: '项目 A', kind: 'normal' },
    { id: 8, name: '项目 B', kind: 'private' },
    { id: 9, name: '项目 C', kind: 'public' },
  ],
}))
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRoute: () => mockRoute, useRouter: () => ({ push }) }
})
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue(DEFAULT_ROWS),
  getProjectContext: vi.fn(),
}))
vi.mock('@/components/ui/dropdown-menu', () => ({
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<span class="dd-trigger"><slot /></span>' },
  DropdownMenuContent: { template: '<div class="dd-content"><slot /></div>' },
  DropdownMenuItem: { template: '<div class="dd-item" @click="$emit(\'select\')"><slot /></div>' },
}))

const STORAGE_KEY = 'chrome.pinned-projects:v1:alice'
const stubs = { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }

/** 钉住列表按账号存:以某个账号登录(每次一个新的 auth store) */
function loginAs(username: string): void {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.currentUser = { id: 1, username, display_name: username } as never
}

const mounted: VueWrapper[] = []

async function mountTabs() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }] })
  await router.push('/projects/7/scenarios')
  await router.isReady()
  const w = mount(ProjectTabs, { global: { plugins: [router], stubs } })
  mounted.push(w)
  await flushPromises()
  return w
}

// 每条用例结束清场,不靠用例自己走到最后一句:用例中途失败时,挂着的组件
// (身上的同步 watch 还活着)和 listProjects 模拟里没被取走的排队返回值会
// 留给下一条 —— 下一条以为取到的是自己「手动放行」的那两个请求,失败连锁。
afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
  vi.mocked(listProjects).mockReset()
  vi.mocked(listProjects).mockResolvedValue(DEFAULT_ROWS as never)
})

describe('usePinnedProjects', () => {
  beforeEach(() => {
    localStorage.clear()
    loginAs('alice')
    usePinnedProjects().ids.value = []
  })

  it('toggle 钉 / 取消钉,按钉序,写 localStorage(当前账号自己的键)', () => {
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

  it('按账号分键:同机换账号后是新账号自己钉的那一份,不沿用上一个账号的', () => {
    const pins = () => usePinnedProjects().ids.value
    usePinnedProjects().toggle(18)                 // alice 钉了 18
    expect(pins()).toEqual([18])
    loginAs('bob')
    expect(pins()).toEqual([])                     // bob 一个都没钉 → 顶栏是空的
    usePinnedProjects().toggle(7)
    loginAs('alice')
    expect(pins()).toEqual([18])                   // 各是各的
    loginAs('bob')
    expect(pins()).toEqual([7])
    expect(JSON.parse(localStorage.getItem('chrome.pinned-projects:v1:alice')!)).toEqual([18])
    expect(JSON.parse(localStorage.getItem('chrome.pinned-projects:v1:bob')!)).toEqual([7])
  })

  it('退出登录:钉住列表清空;再登录同一个账号,原样回来', () => {
    const pins = () => usePinnedProjects().ids.value
    usePinnedProjects().toggle(18)
    setActivePinia(createPinia())                  // 没有身份(退出后的全新会话)
    expect(pins()).toEqual([])
    loginAs('alice')
    expect(pins()).toEqual([18])
  })

  it('没有身份时只改内存、零写入', () => {
    setActivePinia(createPinia())
    const p = usePinnedProjects()
    p.toggle(7)
    expect(p.ids.value).toEqual([7])
    expect(localStorage.length).toBe(0)            // 不落任何键(连匿名键也不落)
  })

  it('旧的全局键(不分账号)读到即删,不迁给任何账号', () => {
    localStorage.setItem('chrome.pinned-projects:v1', '[18]')
    loginAs('carol')                               // 一次新的绑定 → 读走即删
    expect(usePinnedProjects().ids.value).toEqual([])
    expect(localStorage.getItem('chrome.pinned-projects:v1')).toBeNull()
    expect(localStorage.getItem('chrome.pinned-projects:v1:carol')).toBeNull()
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
  })

  it('chip 上的 × 取消钉且不触发切换', async () => {
    usePinnedProjects().toggle(8)
    const w = await mountTabs()
    await w.get('[data-testid="project-tab-close-8"]').trigger('click')
    expect(usePinnedProjects().ids.value).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })

  it('顶栏不卸载就换了账号:标签区换成新账号自己钉的项目,项目名按新账号重拉', async () => {
    const auth = useAuthStore()
    auth.status = 'authenticated'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    localStorage.setItem('chrome.pinned-projects:v1:alice', '[7]')
    localStorage.setItem('chrome.pinned-projects:v1:bob', '[8]')
    // 各账号看得见的项目不一样:alice 只有 7,bob 只有 8。bob 这一次先挂起
    // (手动放行),好观察「换了账号、新列表还没回来」的中间态
    vi.mocked(listProjects).mockResolvedValueOnce([
      { id: 7, name: 'Alice 的私有空间', kind: 'private' }] as never)
    let landBob!: (rows: Array<{ id: number; name: string; kind: string }>) => void
    vi.mocked(listProjects).mockReturnValueOnce(new Promise((resolve) => { landBob = resolve }) as never)
    const callsBefore = vi.mocked(listProjects).mock.calls.length
    const { nameOf } = useProjectNames()
    const w = await mountTabs()
    await flushPromises()
    expect(w.get('[data-testid="project-tab-7"]').text()).toContain('Alice 的私有空间')
    expect(w.find('[data-testid="project-tab-8"]').exists()).toBe(false)

    auth.currentUser = { id: 2, username: 'bob', display_name: 'Bob' } as never
    await flushPromises()
    // 换了账号(bob 的列表还没回来):上一个账号钉的项目不挂了,它的项目名也
    // 已经不可见 —— 7 解析不到,只能回落 #id
    expect(w.find('[data-testid="project-tab-7"]').exists()).toBe(false)
    expect(w.get('[data-testid="project-tab-8"]').text()).toContain('项目 #8')
    expect(nameOf(7)).toBe('项目 #7')
    expect(listProjects).toHaveBeenCalledTimes(callsBefore + 2)

    landBob([{ id: 8, name: 'Bob 的项目', kind: 'normal' }])
    await flushPromises()
    // 新账号自己钉的那一份、它自己的项目名到位
    expect(w.get('[data-testid="project-tab-8"]').text()).toContain('Bob 的项目')

    // 退出登录:标签区清空,项目名表也清空(不留给下一个人);不发请求
    // (令牌已清,发出去只会吃一个 401)
    auth.clear()
    await flushPromises()
    expect(w.find('[data-testid="project-tabs"]').exists()).toBe(false)
    expect(nameOf(8)).toBe('项目 #8')
    expect(listProjects).toHaveBeenCalledTimes(callsBefore + 2)
  })

  it('换账号时上一个账号还没回来的请求晚到:不写进新账号的项目名表', async () => {
    const auth = useAuthStore()
    // 先按游客归零:项目名表是模块级的,不接着上一条用例(中途失败时)留下的
    // 「已为某个账号拉成」—— 否则这里根本不发请求,报的是一句看不懂的错
    auth.status = 'guest'
    void useProjectNames()
    auth.status = 'authenticated'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    let landAlice!: (rows: Array<{ id: number; name: string }>) => void
    vi.mocked(listProjects).mockReturnValueOnce(
      new Promise((resolve) => { landAlice = resolve }) as never)
    const { nameOf } = useProjectNames()               // alice 的请求在途
    auth.currentUser = { id: 2, username: 'bob', display_name: 'Bob' } as never
    let landBob!: (rows: Array<{ id: number; name: string }>) => void
    vi.mocked(listProjects).mockReturnValueOnce(
      new Promise((resolve) => { landBob = resolve }) as never)
    void useProjectNames()                             // 以 bob 的身份重新求值

    landAlice([{ id: 7, name: 'Alice 的私有空间' }])    // 上一个账号的晚到
    await flushPromises()
    expect(nameOf(7)).toBe('项目 #7')
    landBob([{ id: 8, name: 'Bob 的项目' }])
    await flushPromises()
    expect(nameOf(8)).toBe('Bob 的项目')
    expect(nameOf(7)).toBe('项目 #7')
  })


})
