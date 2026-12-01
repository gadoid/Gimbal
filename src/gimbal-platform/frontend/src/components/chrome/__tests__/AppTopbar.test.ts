/**
 * AppTopbar — 贯通顶栏(布局贯通轴换:左侧纵贯 → 顶部横贯全宽)。
 *
 * 契约:
 * - 顶栏横贯全宽(不再随侧栏折叠位移),左上角归属顶栏;
 * - 品牌锁排(Proof 标志 + 「Proof」+ 在线点;Proof Design V1.1 §1 / §3:
 *   应用侧栏只用 Proof)最左,可点回工作台;
 * - 右端工作台与主题入口均为图标按钮,顶栏与侧栏同色(Proof nav 令牌);
 * - 右端操作区:三颗图标钮(回到工作台 → 配色方案 → 通知)同一规格、gap-1
 *   紧凑排;其后身份下拉压最右,与收拢顶条(CollapsedTopbar)同序同一颗
 *   UserBadge。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { HomeIcon } from '@radix-icons/vue'
import AppTopbar from '@/components/chrome/AppTopbar.vue'
import { useAuthStore } from '@/stores/auth'

// 用户区自带的两个轻请求(铃铛轮询 / 待处理令牌角标)不打真网络
vi.mock('@/api/notifications', () => ({
  unreadCount: vi.fn().mockResolvedValue({ count: 0 }),
  list: vi.fn().mockResolvedValue({ items: [], unread: 0 }),
  markRead: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/access-tokens', () => ({
  listAccessTokens: vi.fn().mockRejectedValue(new Error('令牌面不可达(测试默认)')),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
    ],
  })
}

async function mountTopbar() {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice', role: 'user' } as never
  const router = makeRouter()
  await router.push('/projects')
  await router.isReady()
  const wrapper = mount(AppTopbar, {
    global: {
      plugins: [router],
      stubs: { ProjectSwitcher: { template: '<div />' } },
    },
  })
  await flushPromises()
  return wrapper
}

describe('AppTopbar', () => {
  it('右上角工作台与主题入口均为图标按钮,顶栏与侧栏同色', async () => {
    const wrapper = await mountTopbar()
    const link = wrapper.get('[data-testid="topbar-workbench"]')
    expect(link.attributes('href')).toBe('/home')
    expect(link.attributes('aria-label')).toBe('工作台')
    expect(link.attributes('title')).toBe('工作台')
    expect(link.text()).toBe('')
    expect(link.findComponent(HomeIcon).exists()).toBe(true)

    const theme = wrapper.get('[data-testid="theme-toggle"]')
    expect(theme.text()).toBe('')
    expect(theme.attributes('aria-label')).toContain('主题:')
    expect(theme.classes()).toContain('w-8')
    expect(theme.classes()).toContain('justify-center')
    expect(theme.find('svg').exists()).toBe(true)
    expect(wrapper.get('header').classes()).toContain('bg-signal-sidebar')
    wrapper.unmount()
  })

  it('顶栏层叠高于侧栏(z-[1001]):切换器下拉不被展开态侧栏盖住', async () => {
    const wrapper = await mountTopbar()
    // fixed 顶栏自成层叠上下文,菜单(内部 z:1200)被困本层:
    // 顶栏类钉 z-[1001] > 侧栏 z-[1000],下拉左侧半幅才不会被压在导航下面
    expect(wrapper.get('header').classes()).toContain('z-[1001]')
    expect(wrapper.get('header').classes()).not.toContain('z-[900]')
    wrapper.unmount()
  })

  it('Proof 品牌锁排归属顶栏左侧,可点回工作台(标志 + Proof,不出「见证」)', async () => {
    const wrapper = await mountTopbar()
    const brand = wrapper.get('[data-testid="topbar-brand"]')
    expect(brand.attributes('href')).toBe('/home')
    expect(brand.attributes('aria-label')).toBe('回到工作台')
    // 规范 §1:应用侧栏仅使用 Proof(「见证」与 Powered by Gimbal 留给登录页)
    expect(brand.text()).toBe('Proof')
    expect(brand.text()).not.toContain('见证')
    expect(brand.text()).not.toContain('Gimbal')
    // 标志 = 同一颗 BrandLogo(24 viewBox,线宽 1.8,取景框 + 山峰 + 地平线)
    const logo = brand.get('[data-testid="brand-logo"]')
    expect(logo.attributes('viewBox')).toBe('0 0 24 24')
    expect(logo.attributes('aria-hidden')).toBe('true')
    expect(logo.find('g').attributes('stroke-width')).toBe('1.8')
    expect(logo.findAll('path').length).toBe(3)
    expect(logo.classes()).toEqual(expect.arrayContaining(['h-5', 'w-5']))
    // 品牌名后不出状态点(顶栏左上只留标志 + 文字)
    expect(brand.find('.status-dot').exists()).toBe(false)
    // 品牌在切换器之前(顶栏最左):按 DOM 顺序断言,不受注释节点干扰
    const first = wrapper.get('header').element.firstElementChild as HTMLElement
    expect(first.dataset.testid).toBe('topbar-brand')
    wrapper.unmount()
  })

  it('右端操作区:回到工作台 → 配色方案 → 通知 → 身份下拉,账号类压右角', async () => {
    const wrapper = await mountTopbar()
    // 右端 DOM 序与收拢顶条同序 —— 进出编辑流账号入口不换位
    const ids = [...wrapper.get('header').element.querySelectorAll('[data-testid]')]
      .map((el) => el.getAttribute('data-testid'))
    expect(ids.slice(-4)).toEqual([
      'topbar-workbench', 'theme-toggle', 'notification-bell', 'user-badge-trigger',
    ])
    // 操作区整体是 header 的末子(压右角)
    const last = wrapper.get('header').element.lastElementChild as HTMLElement
    expect(last.dataset.testid).toBe('topbar-actions')
    expect(last.querySelector('[data-testid="user-badge-trigger"]')).not.toBeNull()
    expect(wrapper.get('.username').text()).toBe('Alice')
    expect(wrapper.get('.role-chip').text()).toBe('用户')
    wrapper.unmount()
  })

  it('三颗图标钮紧凑排(gap-1)且同一规格:32×32 / rounded-md / 无边框 / 图标 16px / Proof nav 令牌配色', async () => {
    const wrapper = await mountTopbar()
    const actions = wrapper.get('[data-testid="topbar-actions"]')
    expect(actions.classes()).toContain('gap-1')
    // 三颗同在一个紧凑容器里(铃铛经 UserBadge 挂载,容器 header 仍是它的祖先)
    expect(actions.element.contains(wrapper.get('[data-testid="notification-bell"]').element)).toBe(true)
    for (const id of ['topbar-workbench', 'theme-toggle', 'notification-bell']) {
      const btn = wrapper.get(`[data-testid="${id}"]`)
      // 常暗 chrome 配色走 tailwind nav.*(雾野次级 / 雪色 hover),不再写 slate / white 字面类
      for (const cls of ['h-8', 'w-8', 'rounded-md', 'text-nav-muted', 'hover:bg-nav-text/5', 'hover:text-nav-text']) {
        expect(btn.classes(), `${id} 缺 ${cls}`).toContain(cls)
      }
      // 原铃铛是带边框的小胶囊(26px / rounded-chip):与另两颗不一致,已统一
      expect(btn.classes().some((c) => c === 'border' || c.startsWith('border-')), `${id} 不应有边框`).toBe(false)
      expect(btn.classes(), `${id} 不应是胶囊`).not.toContain('rounded-chip')
      expect(btn.find('svg').classes(), `${id} 图标应 16px`).toEqual(expect.arrayContaining(['h-4', 'w-4']))
    }
    wrapper.unmount()
  })
})
