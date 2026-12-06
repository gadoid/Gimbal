/**
 * Topbar — 全站唯一顶栏(原 AppTopbar + CollapsedTopbar 归一)。
 *
 * 契约:
 * - 壳层:fixed 横贯全宽、与侧栏同色、z-[1001](高于侧栏 z-[1000],切换器下拉
 *   不被展开态侧栏盖住)、高度消费 --chrome-topbar-h(壳层单一变量);
 * - 结构序(左 → 右):品牌锁排 │ 面包屑 │ 切换器 ☆ 标签 │ 检索 │ 操作区;
 * - 品牌锁排(Proof 标志 + 「Proof」,不出「求索」)最左,可点回工作台;
 * - 面包屑全站贯通:项目模块页 / 编辑流页都有,无段页面退化为 spacer;
 * - 操作区两态同构:回到工作台 → 配色方案 → 通知 → 身份下拉,四颗同规格
 *   (32×32 / rounded-md / 无边框 / 图标 16px),collapsed 态也有工作台钮;
 * - 检索触发器在操作区之前,四钮 DOM 序不变。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { HomeIcon } from '@radix-icons/vue'
import Topbar from '@/components/chrome/Topbar.vue'
import { useAuthStore } from '@/stores/auth'
import { resetUserPreferencesForTest } from '@/composables/useUserPreferences'
import type { Scenario } from '@/types/scenario-composer'

vi.mock('@/api/notifications', () => ({
  unreadCount: vi.fn().mockResolvedValue({ count: 0 }),
  list: vi.fn().mockResolvedValue({ items: [], unread: 0 }),
  markRead: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/access-tokens', () => ({
  listAccessTokens: vi.fn().mockRejectedValue(new Error('令牌面不可达(测试默认)')),
}))
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([
    { id: 7, name: '项目 A', kind: 'normal' },
    { id: 8, name: '项目 B', kind: 'private' },
  ]),
}))
vi.mock('@/api/scenario-composer', () => ({ getScenario: vi.fn(), listScenarioOptions: vi.fn() }))
vi.mock('@/api/suites', () => ({ getSuite: vi.fn(), listSuites: vi.fn() }))
vi.mock('@/api/executions', () => ({ listExecutions: vi.fn() }))
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))

import * as composer from '@/api/scenario-composer'

function scenario(name: string, projectId: number | null): Scenario {
  return {
    meta: {
      scenarioId: 'sc-1', name, description: '', module: '订单', priority: 1, author: 'qa', owner: 'qa',
      tags: [], system: ['fin'], version: 'v0.1.0', expire: false, createTime: '2026-01-01T00:00:00Z',
    },
    steps: [], orchestration: { steps: [], resourceMeta: {} }, dataSetCount: 0, stepCount: 0, tags: [],
    projectId,
  }
}

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects/:projectId/:module?', component: { template: '<div/>' } },
      { path: '/composer/:scenarioId', component: { template: '<div/>' } },
      { path: '/constants', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
    ],
  })
}

async function mountTopbar(path = '/projects/7/scenarios') {
  setActivePinia(createPinia())
  resetUserPreferencesForTest()
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice', role: 'user' } as never
  const router = makeRouter()
  await router.push(path)
  await router.isReady()
  const wrapper = mount(Topbar, {
    global: {
      plugins: [router],
      stubs: {
        // 三块各有专测:此处只占位,锁住它们在顶栏里的位置
        ProjectSwitcher: { template: '<div data-testid="project-switcher-stub" />' },
        ProjectTabs: { template: '<div data-testid="project-tabs-stub" />' },
        TopbarSearch: { template: '<div data-testid="topbar-search-trigger" />' },
      },
    },
  })
  await flushPromises()
  return wrapper
}

const testids = (w: Awaited<ReturnType<typeof mountTopbar>>) =>
  [...w.get('header').element.querySelectorAll('[data-testid]')].map((el) => el.getAttribute('data-testid'))

describe('Topbar — 壳层与结构序', () => {
  it('fixed 横贯全宽、与侧栏同色、z-[1001]、高度消费 --chrome-topbar-h', async () => {
    const w = await mountTopbar()
    const cls = w.get('header').classes()
    for (const c of ['fixed', 'inset-x-0', 'top-0', 'bg-signal-sidebar', 'z-[1001]', 'h-[var(--chrome-topbar-h)]']) {
      expect(cls, `header 缺 ${c}`).toContain(c)
    }
    expect(cls).not.toContain('z-[900]')
    w.unmount()
  })

  it('结构序:品牌 │ 面包屑 │ 切换器 ☆ 标签 │ 检索 │ 操作区(操作区压右角)', async () => {
    const w = await mountTopbar()
    const header = w.get('header').element
    expect((header.firstElementChild as HTMLElement).dataset.testid).toBe('topbar-left-zone')
    expect(w.get('[data-testid="topbar-left-zone"]').classes()).toContain('w-1/3')
    const ids = testids(w)
    expect(ids.indexOf('topbar-brand')).toBeGreaterThan(ids.indexOf('topbar-left-zone'))
    expect(ids.indexOf('topbar-crumb-slot')).toBeGreaterThan(ids.indexOf('topbar-brand'))
    expect(ids.indexOf('topbar-context')).toBeGreaterThan(ids.indexOf('topbar-crumb-slot'))
    expect(ids.indexOf('project-switcher-stub')).toBeGreaterThan(ids.indexOf('topbar-context'))
    expect(ids.indexOf('project-tabs-stub')).toBeGreaterThan(ids.indexOf('project-switcher-stub'))
    expect(ids.indexOf('topbar-search-trigger')).toBeGreaterThan(ids.indexOf('project-tabs-stub'))
    expect(ids.indexOf('topbar-actions')).toBeGreaterThan(ids.indexOf('topbar-search-trigger'))
    expect((header.lastElementChild as HTMLElement).dataset.testid).toBe('topbar-actions')
    w.unmount()
  })

  it('Proof 品牌锁排最左,可点回工作台(标志 + Proof,不出「求索」)', async () => {
    const w = await mountTopbar()
    const brand = w.get('[data-testid="topbar-brand"]')
    expect(brand.attributes('href')).toBe('/home')
    expect(brand.attributes('aria-label')).toBe('回到工作台')
    expect(brand.text()).toBe('Proof')
    expect(brand.text()).not.toContain('求索')
    expect(brand.find('.status-dot').exists()).toBe(false)
    const logo = brand.get('[data-testid="brand-logo"]')
    expect(logo.attributes('viewBox')).toBe('0 0 24 24')
    expect(logo.find('g').attributes('stroke-width')).toBe('1.8')
    w.unmount()
  })
})

describe('Topbar — 全局面包屑贯通两种 chrome 态', () => {
  it('项目模块页:项目名(可点)/ 场景库(末段);面包屑限宽 40rem,其余让给切换器', async () => {
    const w = await mountTopbar('/projects/7/scenarios')
    const links = w.findAll('a.crumb-link')
    expect(links.map((l) => l.text())).toEqual(['项目 A'])
    expect(links[0]!.attributes('href')).toBe('/projects/7')
    expect(w.get('.crumb-current').text()).toBe('场景库')
    // 面包屑最多 3–4 层:自然宽封顶;切换器紧挨其后,标签区在中间区吃余宽
    expect(w.get('[data-testid="topbar-breadcrumb"]').classes()).toEqual(expect.arrayContaining(['max-w-[40rem]', 'w-full']))
    const slot = w.get('[data-testid="topbar-crumb-slot"]')
    expect(slot.classes()).toContain('flex-1')
    const context = w.get('[data-testid="topbar-context"]')
    expect(context.classes()).toContain('flex-1')
    expect(context.find('[data-testid="project-switcher-stub"]').exists()).toBe(true)
    expect(context.find('[data-testid="project-tabs-stub"]').exists()).toBe(true)
    w.unmount()
  })

  it('编辑流页(collapsed):项目名 / 场景库 / 场景名 / 编排,且工作台钮在场(两态操作区同构)', async () => {
    vi.mocked(composer.getScenario).mockResolvedValue(scenario('登录验证', 7))
    const w = await mountTopbar('/composer/sc-1')
    expect(w.findAll('a.crumb-link').map((l) => l.text())).toEqual(['项目 A', '场景库', '登录验证'])
    expect(w.findAll('a.crumb-link')[1]!.attributes('href')).toBe('/projects/7/scenarios')
    expect(w.get('.crumb-current').text()).toBe('编排')
    expect(w.find('[data-testid="topbar-workbench"]').exists()).toBe(true)
    w.unmount()
  })

  it('全局页:工作台 / 常量池;工作台自身不出面包屑(槽位仍在,退化为 spacer)', async () => {
    const w = await mountTopbar('/constants')
    expect(w.findAll('a.crumb-link').map((l) => l.text())).toEqual(['工作台'])
    expect(w.findAll('a.crumb-link')[0]!.attributes('href')).toBe('/home')
    expect(w.get('.crumb-current').text()).toBe('常量池')
    w.unmount()
    const h = await mountTopbar('/home')
    expect(h.find('[data-testid="topbar-breadcrumb"]').exists()).toBe(false)
    expect(h.find('[data-testid="topbar-crumb-slot"]').exists()).toBe(true)
    h.unmount()
  })
})

describe('Topbar — 操作区', () => {
  it('右端操作区:回到工作台 → 配色方案 → 通知 → 身份下拉,账号类压右角', async () => {
    const w = await mountTopbar()
    expect(testids(w).slice(-4)).toEqual([
      'topbar-workbench', 'theme-toggle', 'notification-bell', 'user-badge-trigger',
    ])
    expect(w.get('[data-testid="topbar-workbench"]').attributes('href')).toBe('/home')
    expect(w.get('.username').text()).toBe('Alice')
    expect(w.get('.role-chip').text()).toBe('用户')
    w.unmount()
  })

  it('图标钮紧凑排(gap-1)且同一规格:32×32 / rounded-md / 无边框 / 图标 16px / Proof nav 令牌配色', async () => {
    const w = await mountTopbar()
    const actions = w.get('[data-testid="topbar-actions"]')
    expect(actions.classes()).toContain('gap-1')
    expect(actions.element.contains(w.get('[data-testid="notification-bell"]').element)).toBe(true)
    expect(w.findComponent(HomeIcon).exists()).toBe(true)
    for (const id of ['topbar-workbench', 'theme-toggle', 'notification-bell']) {
      const btn = w.get(`[data-testid="${id}"]`)
      for (const cls of ['h-8', 'w-8', 'rounded-md', 'text-nav-muted', 'hover:bg-nav-text/5', 'hover:text-nav-text']) {
        expect(btn.classes(), `${id} 缺 ${cls}`).toContain(cls)
      }
      expect(btn.classes().some((c) => c === 'border' || c.startsWith('border-')), `${id} 不应有边框`).toBe(false)
      expect(btn.find('svg').classes(), `${id} 图标应 16px`).toEqual(expect.arrayContaining(['h-4', 'w-4']))
    }
    w.unmount()
  })
})
