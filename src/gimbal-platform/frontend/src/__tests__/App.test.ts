/**
 * App.vue — 三态 chrome 切换(评审补充的测试缺口)。
 *
 * 未认证 → 无 chrome(登录/注册裸渲染);认证 + meta.chromeMode
 * 'collapsed' → 只有顶栏无侧栏;默认 'full' → 顶栏 + 侧边栏两栏。
 * 顶栏两种认证态都是同一颗 Topbar(归一:原 AppTopbar / CollapsedTopbar 合一),
 * 此处用 header.app-topbar 钉住「同构」。
 * 配套 router.meta.test.ts 钉住真实路由表的 chromeMode 标注。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { defineComponent, h, onBeforeUnmount, onMounted, onUnmounted } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, useRoute, type Router } from 'vue-router'
import App from '@/App.vue'
import Topbar from '@/components/chrome/Topbar.vue'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import * as projectsApi from '@/api/projects'
import * as authApi from '@/api/auth'
import type { ProjectRef, UserPublic } from '@/api/auth'
import { recordVisit } from '@/api/visits'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn().mockResolvedValue({
    id: 18, name: '默认空间', kind: 'private', isDefault: true, status: 'active',
    capabilities: { scenario: true, suite: true }, effectivePermissions: {}, configuration: {},
  }),
  getProject: vi.fn().mockRejectedValue(new Error('noop')),
}))

// DP-03 recent-visits 写点(App.vue 项目分支,kind=project)
vi.mock('@/api/visits', () => ({
  recordVisit: vi.fn().mockResolvedValue({}),
  listRecentVisits: vi.fn(),
}))
// S8:App 挂载即拉 /auth/me(有令牌就拉,不再看 currentUser 是否为空)——
// 打桩不打真网络;缺省回与各用例种子相同的身份(alice),既有用例挂载后
// 状态不变。回填行为见文末 describe。
vi.mock('@/api/auth', () => ({
  me: vi.fn().mockResolvedValue({
    user: { id: 1, username: 'alice', display_name: 'Alice' }, projects: [],
  }),
  login: vi.fn(),
  register: vi.fn(),
  refresh: vi.fn(),
}))

function makeRouter(initial: string) {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', component: { template: '<div class="login-page"/>' } },
      { path: '/home', component: { template: '<div/>' }, meta: { requiresAuth: true } },
      { path: '/scenarios', component: { template: '<div/>' }, meta: { requiresAuth: true } },
      { path: '/constants', component: { template: '<div/>' }, meta: { requiresAuth: true, chromeMode: 'collapsed' } },
    ],
  })
}

async function mountApp(path: string, opts: { authed: boolean }) {
  const auth = useAuthStore()
  if (opts.authed) {
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
  }
  const router = makeRouter(path)
  router.push(path)
  await router.isReady()
  const w = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

describe('App — 三态 chrome', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('未认证:无侧栏、无顶栏(登录页裸渲染)', async () => {
    const w = await mountApp('/login', { authed: false })
    expect(w.find('.sidebar').exists()).toBe(false)
    expect(w.find('.app-topbar').exists()).toBe(false)
    expect(w.find('.login-page').exists()).toBe(true)
    w.unmount()
  })

  it('认证 + full(默认):顶栏 + 侧边栏在场,内容区让位随 --chrome-topbar-h', async () => {
    const w = await mountApp('/scenarios', { authed: true })
    expect(w.find('.sidebar').exists()).toBe(true)
    expect(w.find('.app-topbar').exists()).toBe(true)
    expect(w.get('main').classes()).toContain('pt-[var(--chrome-topbar-h)]')
    w.unmount()
  })

  it('认证 + collapsed(/constants):同一颗顶栏在场、无侧栏、面包屑含常量池', async () => {
    const w = await mountApp('/constants', { authed: true })
    expect(w.find('.sidebar').exists()).toBe(false)
    expect(w.findComponent(Topbar).exists()).toBe(true)
    expect(w.get('header.app-topbar').classes()).toContain('z-[1001]')
    expect(w.get('[data-testid="topbar-breadcrumb"]').text()).toContain('常量池')
    expect(w.get('main').classes()).toContain('pt-[var(--chrome-topbar-h)]')
    w.unmount()
  })

  it('项目路由裸路径落首个模块与模块切换复用同一视图实例,不整树重挂也不二次拉取 context', async () => {
    vi.mocked(projectsApi.getProjectContext).mockClear()
    let mounts = 0
    let unmounts = 0
    const FakeProjectLayout = defineComponent({
      setup() {
        onMounted(() => { mounts += 1 })
        onUnmounted(() => { unmounts += 1 })
        return () => h('div', { class: 'fake-project-layout' })
      },
    })
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/home', component: { template: '<div/>' }, meta: { requiresAuth: true } },
        { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', name: 'project', component: FakeProjectLayout, meta: { requiresAuth: true } },
      ],
    })
    await router.push('/projects/18')
    await router.isReady()
    const w = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(mounts).toBe(1)
    expect(unmounts).toBe(0)
    expect(projectsApi.getProjectContext).toHaveBeenCalledTimes(1)

    // 裸路径 → 首个模块 → 另一模块:viewKey 恒为 'project',实例不卸载重挂、不重复拉 context
    await router.replace('/projects/18/scenarios')
    await flushPromises()
    await router.push('/projects/18/suites')
    await flushPromises()
    expect(mounts).toBe(1)
    expect(unmounts).toBe(0)
    expect(projectsApi.getProjectContext).toHaveBeenCalledTimes(1)
    w.unmount()
  })
})

describe('App — 路由 ↔ 项目视角(enter / release / resume)', () => {
  const KEY = 'chrome.last-project:v1'

  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    vi.mocked(projectsApi.getProjectContext).mockClear()
  })

  function setAuth(): void {
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
  }

  function routerWith(routes: Array<{ path: string }>) {
    return createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/home', component: { template: '<div/>' } },
        { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', name: 'project', component: { template: '<div class="fake-project-layout"/>' } },
        ...routes.map((r) => ({ ...r, component: { template: '<div/>' } })),
      ],
    })
  }

  async function mountAt(router: Router) {
    await router.isReady()
    const w = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    return w
  }

  it('项目 → 全局页:项目视角延续(侧栏仍是项目态);进工作台:release 退出并清记忆', async () => {
    setAuth()
    const store = useProjectStore()
    const router = routerWith([{ path: '/services' }])
    await router.push('/projects/18/scenarios')
    const w = await mountAt(router)
    expect(store.currentId).toBe(18)
    expect(store.currentContext?.name).toBe('默认空间')
    expect(sessionStorage.getItem(KEY)).toBe('18')

    await router.push('/services')
    await flushPromises()
    expect(store.currentId).toBe(18)
    expect(w.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    expect(w.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)

    await router.push('/home')
    await flushPromises()
    expect(store.currentId).toBeNull()
    expect(sessionStorage.getItem(KEY)).toBeNull()
    expect(w.find('[data-testid="sb-project-block"]').exists()).toBe(false)
    expect(w.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)
    w.unmount()
  })

  it('全局页刷新后:按本标签页记忆 resume(不绑 Layout),侧栏出项目态', async () => {
    setAuth()
    sessionStorage.setItem(KEY, '18')
    const router = routerWith([{ path: '/services' }])
    await router.push('/services')
    const w = await mountAt(router)
    expect(projectsApi.getProjectContext).toHaveBeenCalledWith(18)
    const store = useProjectStore()
    expect(store.currentId).toBe(18)
    expect(store.layoutBound).toBe(false)
    expect(w.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    w.unmount()
  })

  it('全局页 URL 带 ?projectId= → resume 该项目', async () => {
    setAuth()
    const router = routerWith([{ path: '/executions' }])
    await router.push('/executions?projectId=18')
    await mountAt(router)
    expect(projectsApi.getProjectContext).toHaveBeenCalledWith(18)
    expect(useProjectStore().currentId).toBe(18)
  })

  it('落在工作台:即使有记忆也不 resume,且清掉记忆', async () => {
    setAuth()
    sessionStorage.setItem(KEY, '18')
    const router = routerWith([])
    await router.push('/home')
    await mountAt(router)
    expect(projectsApi.getProjectContext).not.toHaveBeenCalled()
    expect(sessionStorage.getItem(KEY)).toBeNull()
    expect(useProjectStore().currentId).toBeNull()
  })

  it('DP-03 recent-visits 写点:进项目记一次(kind=project);60s 同对象去抖;全局页/工作台不记', async () => {
    // 独立项目 id(21):去抖 Map 是模块级,避开本文件其他用例的 18
    vi.mocked(recordVisit).mockClear()
    vi.mocked(projectsApi.getProjectContext).mockClear()
    vi.useFakeTimers()
    try {
      setAuth()
      const router = routerWith([{ path: '/services' }])
      await router.push('/projects/21/scenarios')
      await mountAt(router)
      expect(recordVisit).toHaveBeenCalledTimes(1)
      expect(recordVisit).toHaveBeenCalledWith(
        { kind: 'project', objectId: '21' })

      // 同项目换模块(窗口内)→ 不重复记
      await router.push('/projects/21/suites')
      await flushPromises()
      expect(recordVisit).toHaveBeenCalledTimes(1)

      // 全局页 / 工作台 → 不记
      await router.push('/services')
      await flushPromises()
      await router.push('/home')
      await flushPromises()
      expect(recordVisit).toHaveBeenCalledTimes(1)

      // 窗口过后重进同一项目 → 再记一次
      vi.advanceTimersByTime(61_000)
      await router.push('/projects/21/scenarios')
      await flushPromises()
      expect(recordVisit).toHaveBeenCalledTimes(2)
    } finally {
      vi.useRealTimers()
    }
    vi.mocked(recordVisit).mockClear()
  })
})

describe('App — 刷新后回填 /auth/me(S8)', () => {
  const AUTH_KEY = 'gimbal-auth'
  const ME_USER: UserPublic = {
    id: 1, username: 'alice', display_name: 'Alice', role: 'user',
    is_active: true, created_at: 'x',
  }
  const ME_PROJECTS: ProjectRef[] = [
    { id: 1, name: '公共项目', kind: 'public', role: null },
    { id: 18, name: '订单项目', kind: 'normal', role: 'member' },
  ]

  beforeEach(() => {
    // 快照在档 = 刷新后的起点:store 建仓时读档,须先写档再建 pinia。
    // mockClear 只清调用记录,模块级缺省实现保留(各用例用 *Once 覆盖单次)
    localStorage.clear()
    vi.mocked(authApi.me).mockClear()
  })
  afterEach(() => { localStorage.clear() })

  /** 模拟刷新:身份快照 + 令牌已在 localStorage,再挂 App。 */
  async function mountRefreshed(path: string) {
    setActivePinia(createPinia())
    const router = makeRouter(path)
    await router.push(path)
    await router.isReady()
    const w = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    return w
  }

  it('快照在档(currentUser 非空)仍拉一次 /auth/me:auth.projects 回填,status 翻为 authenticated', async () => {
    localStorage.setItem(AUTH_KEY, JSON.stringify({
      accessToken: 'a', refreshToken: 'r', user: ME_USER,
      capabilities: ['ops.write'], mustChangePassword: false,
    }))
    vi.mocked(authApi.me).mockResolvedValueOnce({ user: ME_USER, projects: ME_PROJECTS })

    const w = await mountRefreshed('/scenarios')
    const auth = useAuthStore()
    expect(authApi.me).toHaveBeenCalledTimes(1)
    expect(auth.currentUser?.username).toBe('alice')   // 刷新首帧的身份来自快照
    expect(auth.projects).toEqual(ME_PROJECTS)         // 非持久化字段已回填
    expect(auth.status).toBe('authenticated')          // 令牌有效性经 /auth/me 确认
    w.unmount()
  })

  it('/auth/me 拉取失败(网络 / 5xx):不清已有快照与令牌,会话保持', async () => {
    localStorage.setItem(AUTH_KEY, JSON.stringify({
      accessToken: 'a', refreshToken: 'r', user: ME_USER,
    }))
    vi.mocked(authApi.me).mockRejectedValueOnce(
      Object.assign(new Error('boom'), { status: 503 }))

    const w = await mountRefreshed('/scenarios')
    const auth = useAuthStore()
    expect(authApi.me).toHaveBeenCalledTimes(1)
    expect(auth.currentUser?.username).toBe('alice')
    expect(auth.accessToken).toBe('a')
    expect(auth.refreshToken).toBe('r')
    // 快照仍在档(未被清):下一次刷新还靠它出首帧
    expect(JSON.parse(localStorage.getItem(AUTH_KEY) ?? 'null')?.user?.username).toBe('alice')
    // 有令牌 + 快照 → chrome 照常在场,不因一次拉取失败掉回登录页
    expect(w.find('.sidebar').exists()).toBe(true)
    w.unmount()
  })

  it('无令牌(未登录)不拉 /auth/me', async () => {
    const w = await mountRefreshed('/login')
    expect(authApi.me).not.toHaveBeenCalled()
    w.unmount()
  })
})

/** 项目路由用一个与真 ProjectLayout 同一纪律的替身:挂载即 enter,卸载即 leave。 */
function makeProjectRouter(mounts: { n: number }): Router {
  const FakeProjectLayout = defineComponent({
    setup() {
      const route = useRoute()
      const store = useProjectStore()
      const pid = () => Number(route.params.projectId)
      onMounted(() => { mounts.n += 1; store.enter(pid()) })
      onBeforeUnmount(() => { store.leave(pid()) })
      return () => h('div', { class: 'fake-project-layout' })
    },
  })
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', component: { template: '<div class="login-page"/>' } },
      { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', name: 'project', component: FakeProjectLayout, meta: { requiresAuth: true } },
    ],
  })
}

describe('App — 未登录时不渲染受保护路由(2026-12-07)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    localStorage.clear()
    vi.mocked(projectsApi.getProjectContext).mockClear()
    vi.mocked(authApi.me).mockClear()
  })
  afterEach(() => { localStorage.clear() })

  it('游客打开受保护的深链接:那一页不渲染(空档里也不挂),登录页照常', async () => {
    const mounts = { n: 0 }
    const router = makeProjectRouter(mounts)
    await router.push('/projects/26/overview')
    await router.isReady()
    const w = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    // 没有令牌:受保护的那一页一个实例都不挂(真要挂了,它的进场请求全是无令牌的 401)
    expect(mounts.n).toBe(0)
    expect(w.find('.fake-project-layout').exists()).toBe(false)
    expect(projectsApi.getProjectContext).not.toHaveBeenCalled()
    expect(w.find('.app-topbar').exists()).toBe(false)

    await router.push('/login')
    await flushPromises()
    expect(w.find('.login-page').exists()).toBe(true)
    w.unmount()
  })

  it('在项目页退出登录:不再挂一个新的项目页实例去拉 context', async () => {
    const mounts = { n: 0 }
    const router = makeProjectRouter(mounts)
    await router.push('/projects/26/overview')
    await router.isReady()
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.status = 'authenticated'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    const w = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(mounts.n).toBe(1)
    expect(projectsApi.getProjectContext).toHaveBeenCalledTimes(1)

    // 与 UserBadge 的登出同一顺序:先清会话,再跳登录页(跳转晚几拍才完成 ——
    // 这几拍里路由仍是项目页)。此前未登录分支的裸 router-view 趁这个空档
    // 重挂了一个项目页:它带着已清空的令牌去拉 context,401 进全局拦截器,
    // 把「上一个账号所在的项目页」记成登录后的回跳地址
    await auth.logout()
    void router.push('/login')
    await flushPromises()
    expect(mounts.n).toBe(1)
    expect(projectsApi.getProjectContext).toHaveBeenCalledTimes(1)
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/login'))
    expect(w.find('.login-page').exists()).toBe(true)
    w.unmount()
  })
})
