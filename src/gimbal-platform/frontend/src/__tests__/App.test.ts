/**
 * App.vue — 三态 chrome 切换(评审补充的测试缺口)。
 *
 * 未认证 → 无 chrome(登录/注册裸渲染);认证 + meta.chromeMode
 * 'collapsed' → 只有顶栏无侧栏;默认 'full' → 顶栏 + 侧边栏两栏。
 * 顶栏两种认证态都是同一颗 Topbar(归一:原 AppTopbar / CollapsedTopbar 合一),
 * 此处用 header.app-topbar 钉住「同构」。
 * 配套 router.meta.test.ts 钉住真实路由表的 chromeMode 标注。
 */
import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '@/App.vue'
import Topbar from '@/components/chrome/Topbar.vue'
import { useAuthStore } from '@/stores/auth'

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
})
