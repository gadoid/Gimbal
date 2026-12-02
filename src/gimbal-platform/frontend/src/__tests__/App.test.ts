/**
 * App.vue — 三态 chrome 切换(评审补充的测试缺口)。
 *
 * 未认证 → 无 chrome(登录/注册裸渲染);认证 + meta.chromeMode
 * 'collapsed' → 只有顶栏无侧栏;默认 'full' → 顶栏 + 侧边栏两栏。
 * 顶栏两种认证态都是同一颗 Topbar(归一:原 AppTopbar / CollapsedTopbar 合一),
 * 此处用 header.app-topbar 钉住「同构」。
 * 配套 router.meta.test.ts 钉住真实路由表的 chromeMode 标注。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { defineComponent, h, onMounted, onUnmounted } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import App from '@/App.vue'
import Topbar from '@/components/chrome/Topbar.vue'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import * as projectsApi from '@/api/projects'
import { recordVisit } from '@/api/visits'

vi.mock('@/api/projects', () => ({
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
