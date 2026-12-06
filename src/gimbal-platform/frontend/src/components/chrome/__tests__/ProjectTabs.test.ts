/**
 * usePinnedProjects + ProjectTabs — 顶栏项目标签区。
 *
 * 契约(☆ 已移到 ProjectSwitcher,本组件只负责标签):
 * - 无钉项目 → 整个标签区不渲染(不留空 flex 项);
 * - 标签 = 全部已钉项目(含当前项目:钉上立即出现;当前 chip 高亮
 *   aria-current,点击原地不重复导航),按钉序;
 * - 点标签切到该项目并保留当前模块;chip 上的 × 直接取消钉。
 *
 * 存档(2026-12-06 起走 useUserPreference('projects.pinned')):
 * - 服务端 user_prefs 为准(跟着账号走,换浏览器 / 换设备都在);localStorage
 *   镜像管首帧,键沿用迁移前的名字 `chrome.pinned-projects:v1:<用户名>`;
 * - 同机换账号,顶栏是新账号自己钉的那一份(2026-12-06 前全浏览器一把键,
 *   换账号后沿用上一个账号钉的项目,没权限的挂成「项目 #18」);
 * - 已经点过的收藏不丢:迁移前**不分账号**的全局键由升级后第一个加载的账号
 *   认领,旧键随即删掉;
 * - 上限 8(挤掉最早钉的);点收藏先等首轮拉取落定再动。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { nextTick } from 'vue'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectTabs from '@/components/chrome/ProjectTabs.vue'
import { getProjectContext, listProjects } from '@/api/projects'
import { getPreferences, putPreference } from '@/api/preferences'
import { usePinnedProjects, PINNED_MAX } from '@/composables/usePinnedProjects'
import { PREFERENCE_PUT_DEBOUNCE_MS, resetUserPreferencesForTest } from '@/composables/useUserPreferences'
import { refreshProjectNames, useProjectNames } from '@/composables/useProjectNames'
import { useProjectStore } from '@/stores/project'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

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
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/components/ui/dropdown-menu', () => ({
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<span class="dd-trigger"><slot /></span>' },
  DropdownMenuContent: { template: '<div class="dd-content"><slot /></div>' },
  DropdownMenuItem: { template: '<div class="dd-item" @click="$emit(\'select\')"><slot /></div>' },
}))

/** 迁移前的键:不带后缀 = 当时不分账号的全局键;带 `:<用户名>` = 现在的镜像 */
const LEGACY_KEY = 'chrome.pinned-projects:v1'
const keyOf = (username: string) => `${LEGACY_KEY}:${username}`
const stubs = { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }

/** 以某个账号的身份进入(换账号 = 在同一个 store 上改,与应用一致) */
function as(username: string): void {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.currentUser = { id: 1, username, display_name: username } as never
}
/** 全新的会话(新的 pinia)里以某个账号登录 */
function loginAs(username: string): void {
  setActivePinia(createPinia())
  as(username)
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

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  resetUserPreferencesForTest()
  // 项目名表是模块级的:先按游客归零,不接着上一条用例留下的「已为某个账号
  // 拉成」(同一身份不会重拉,下一条就会读到上一条的名字)
  useAuthStore().status = 'guest'
  void useProjectNames()
  vi.mocked(getPreferences).mockReset().mockResolvedValue({})
  vi.mocked(putPreference).mockReset().mockResolvedValue({} as never)
  vi.mocked(toast.error).mockClear()
  mockRoute.path = '/projects/7/scenarios'
  mockRoute.params = { projectId: '7', module: 'scenarios' }
  mockRoute.meta = {}
  push.mockReset()
})

// 每条用例结束清场,不靠用例自己走到最后一句:用例中途失败时,挂着的组件
// (身上的同步 watch 还活着)和 listProjects 模拟里没被取走的排队返回值会
// 留给下一条 —— 下一条以为取到的是自己「手动放行」的那两个请求,失败连锁。
afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
  vi.mocked(listProjects).mockReset()
  vi.mocked(listProjects).mockResolvedValue(DEFAULT_ROWS as never)
})

async function settled() {
  await nextTick()
  await nextTick()
}

describe('usePinnedProjects — 存档跟着账号走', () => {
  // PUT 是防抖合并的:这一组只接管 setTimeout / clearTimeout,等窗口不用真等
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    loginAs('alice')
  })
  afterEach(() => { vi.useRealTimers() })

  const pins = () => usePinnedProjects().ids.value
  /** 等过 PUT 的合并窗口 */
  const pastDebounce = () => vi.advanceTimersByTimeAsync(PREFERENCE_PUT_DEBOUNCE_MS + 1)

  it('toggle 钉 / 取消钉,按钉序;点完立即落镜像,PUT 防抖合并、载荷包一层 ids', async () => {
    const p = usePinnedProjects()
    expect(await p.toggle(8)).toBe(true)
    expect(await p.toggle(9)).toBe(true)
    expect(p.ids.value).toEqual([8, 9])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([8, 9])   // 镜像立即生效
    expect(p.isPinned(8)).toBe(true)
    expect(await p.toggle(8)).toBe(false)
    expect(p.ids.value).toEqual([9])
    expect(p.isPinned(null)).toBe(false)
    expect(putPreference).not.toHaveBeenCalled()                               // 还在合并窗口里
    await pastDebounce()
    expect(putPreference).toHaveBeenCalledTimes(1)                              // 三次点击合并成一次
    expect(putPreference).toHaveBeenLastCalledWith('projects.pinned', { ids: [9] })
  })

  it('首帧按镜像(不闪);服务端有值 → 以服务端为准,并回填镜像', async () => {
    localStorage.setItem(keyOf('alice'), '[8]')
    vi.mocked(getPreferences).mockResolvedValue({ 'projects.pinned': { ids: [7, 5] } })
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([8])
    await settled()
    expect(p.ids.value).toEqual([7, 5])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([7, 5])
  })

  it('服务端那份形态不对 → 当作没有,保留镜像值', async () => {
    localStorage.setItem(keyOf('alice'), '[8]')
    vi.mocked(getPreferences).mockResolvedValue({ 'projects.pinned': { nope: 1 } } as never)
    const p = usePinnedProjects()
    await settled()
    expect(p.ids.value).toEqual([8])
  })

  it('镜像有、服务端没有 → 播种上云(本地已有的收藏不丢)', async () => {
    localStorage.setItem(keyOf('alice'), '[18,5]')
    usePinnedProjects()
    await settled()
    await pastDebounce()
    expect(putPreference).toHaveBeenCalledWith('projects.pinned', { ids: [18, 5] })
  })

  it('旧的全局键(不分账号):升级后第一个加载的账号认领 —— 写成本账号的镜像、旧键删掉、随后上云;下一个账号不继承', async () => {
    localStorage.setItem(LEGACY_KEY, '[18]')
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([18])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([18])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
    await pastDebounce()
    expect(putPreference).toHaveBeenCalledWith('projects.pinned', { ids: [18] })

    as('bob')
    await settled()
    expect(p.ids.value).toEqual([])
    expect(localStorage.getItem(keyOf('bob'))).toBeNull()
  })

  it('账号已有自己的存档 → 旧键只清不并', () => {
    localStorage.setItem(keyOf('alice'), '[7]')
    localStorage.setItem(LEGACY_KEY, '[18]')
    expect(pins()).toEqual([7])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([7])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
  })

  it('旧键内容坏了:只清掉,不认领', () => {
    localStorage.setItem(LEGACY_KEY, 'not-json')
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
    expect(localStorage.getItem(keyOf('alice'))).toBeNull()
  })

  it('同机换账号:换成新账号自己钉的那一份;新账号的改动写进他自己的镜像', async () => {
    localStorage.setItem(keyOf('alice'), '[18]')
    localStorage.setItem(keyOf('bob'), '[7]')
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([18])
    as('bob')
    await settled()
    expect(p.ids.value).toEqual([7])
    expect(await p.toggle(8)).toBe(true)
    expect(JSON.parse(localStorage.getItem(keyOf('bob'))!)).toEqual([7, 8])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([18])
  })

  it('退出登录:ids 清空(不留给下一个人);重新登录 = 按镜像重新读', async () => {
    localStorage.setItem(keyOf('alice'), '[18]')
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([18])
    useAuthStore().currentUser = null
    expect(p.ids.value).toEqual([])
    await settled()                                  // 退出登录与重新登录隔着导航
    localStorage.setItem(keyOf('alice'), '[5]')       // 退出期间镜像变了
    as('alice')
    await settled()
    expect(p.ids.value).toEqual([5])
  })

  it('没有身份:ids 恒为空、点收藏不动、一个键都不碰、不发请求', async () => {
    setActivePinia(createPinia())
    localStorage.setItem(LEGACY_KEY, '[18]')
    const p = usePinnedProjects()
    expect(p.ids.value).toEqual([])
    expect(await p.toggle(7)).toBe(false)
    expect(p.ids.value).toEqual([])
    await pastDebounce()
    expect(putPreference).not.toHaveBeenCalled()
    expect(getPreferences).not.toHaveBeenCalled()
    expect(localStorage.getItem(LEGACY_KEY)).toBe('[18]')
    expect(localStorage.length).toBe(1)
  })

  it('首轮拉取还没回来就点收藏:等服务端那一份到了再动(不把它冲掉)', async () => {
    let land!: (v: Record<string, unknown>) => void
    vi.mocked(getPreferences).mockReturnValueOnce(
      new Promise((resolve) => { land = resolve }) as never)
    const p = usePinnedProjects()
    const clicking = p.toggle(7)                     // 用户立刻点了收藏
    await settled()
    expect(p.ids.value).toEqual([])                  // 还没动
    land({ 'projects.pinned': { ids: [3, 4] } })
    expect(await clicking).toBe(true)
    expect(p.ids.value).toEqual([3, 4, 7])           // 在服务端那一份的基础上加
    await pastDebounce()
    expect(putPreference).toHaveBeenLastCalledWith('projects.pinned', { ids: [3, 4, 7] })
  })

  it('保存失败:冒一句提示;本机这一份保留', async () => {
    vi.mocked(putPreference).mockRejectedValueOnce(new Error('网络异常'))
    const p = usePinnedProjects()
    expect(await p.toggle(7)).toBe(true)
    await pastDebounce()
    expect(toast.error).toHaveBeenCalledWith('偏好保存失败(仅本机生效):网络异常')
    expect(p.ids.value).toEqual([7])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual([7])
  })

  it('上限 8:超出挤掉最早钉的;已钉的再 toggle = 取消', async () => {
    const p = usePinnedProjects()
    for (let i = 1; i <= PINNED_MAX; i++) expect(await p.toggle(i)).toBe(true)
    expect(p.ids.value).toHaveLength(PINNED_MAX)
    expect(await p.toggle(100)).toBe(true)
    expect(p.ids.value[0]).toBe(2)
    expect(p.ids.value.at(-1)).toBe(100)
    await p.unpin(100)
    expect(p.ids.value).toEqual([2, 3, 4, 5, 6, 7, 8])
    expect(await p.toggle(3)).toBe(false)
    expect(p.ids.value).toEqual([2, 4, 5, 6, 7, 8])
  })
})

describe('ProjectTabs', () => {
  /** 以 alice 的身份、钉着这几个项目进入(镜像管首帧) */
  function signIn(ids: number[] = []): void {
    if (ids.length) localStorage.setItem(keyOf('alice'), JSON.stringify(ids))
    as('alice')
  }

  it('未钉任何项目:整个标签区不渲染', async () => {
    signIn()
    const w = await mountTabs()
    expect(w.find('[data-testid="project-tabs"]').exists()).toBe(false)
    expect(w.find('[data-testid="project-tabs-box"]').exists()).toBe(false)
  })

  it('已钉项目全部入列(含当前),当前 chip 高亮(aria-current)', async () => {
    signIn([7, 8])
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
    signIn([8])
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
    signIn([8])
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
    signIn([7, 8])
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
    signIn([7])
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
    signIn([8])
    const w = await mountTabs()
    await w.get('[data-testid="project-tab-close-8"]').trigger('click')
    await flushPromises()
    expect(usePinnedProjects().ids.value).toEqual([])
    expect(push).not.toHaveBeenCalled()
  })

  it('顶栏不卸载就换了账号:标签区换成新账号自己钉的项目,项目名按新账号重拉', async () => {
    const auth = useAuthStore()
    auth.status = 'authenticated'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    localStorage.setItem(keyOf('alice'), '[7]')
    localStorage.setItem(keyOf('bob'), '[8]')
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

  it('钉着名表里还没有的项目(刚新建的那个):项目名表重拉后标签跟着换成名字', async () => {
    // 名表每个身份只拉一次,新建的项目不在里面 —— 靠新建处调 refreshProjectNames()
    signIn([26])
    const w = await mountTabs()
    expect(w.get('[data-testid="project-tab-26"]').text()).toContain('项目 #26')

    vi.mocked(listProjects).mockResolvedValueOnce([
      ...DEFAULT_ROWS, { id: 26, name: '新项目', kind: 'private' }] as never)
    await refreshProjectNames()
    await flushPromises()
    expect(w.get('[data-testid="project-tab-26"]').text()).toContain('新项目')
    expect(w.get('[data-testid="project-tab-26"]').attributes('title')).toBe('新项目')
  })
})
