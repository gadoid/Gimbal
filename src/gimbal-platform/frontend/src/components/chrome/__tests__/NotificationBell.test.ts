/**
 * NotificationBell — 弹层管理收口(2026-11-12)。
 *
 * 钉住:① 弹层不再内嵌按 type 开关(偏好管理归个人设置 #notify,
 * 弹层只管通知流水);② 底部动作序 = 查看全部 → 管理通知类型;
 * ③ 点「管理通知类型」关弹层并深链 /profile/account#notify;
 * ④ 顶栏落点:面板贴铃铛左缘向右铺,宽 = 顶栏内容右缘 − 铃铛左缘(点铃铛时量),
 * portal 层级 z-[1200],侧栏锚点退役。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import NotificationBell from '@/components/chrome/NotificationBell.vue'
import * as api from '@/api/notifications'

// Popover 壳透传渲染(reka portal/定位在 jsdom 无意义,内容直接铺平)
vi.mock('@/components/ui/popover', () => ({
  Popover: { template: '<div><slot /></div>' },
  PopoverTrigger: { template: '<span class="trigger-slot"><slot /></span>' },
  PopoverContent: { template: '<div class="content-slot"><slot /></div>' },
}))

vi.mock('@/api/notifications', () => ({
  unreadCount: vi.fn().mockResolvedValue({ count: 2 }),
  list: vi.fn().mockResolvedValue({ items: [], unread: 2 }),
  markRead: vi.fn().mockResolvedValue({}),
  // 弹层不再读/写偏好(管理在个人设置);留 mock 防误用即可
  getPreferences: vi.fn().mockRejectedValue(new Error('should not be called')),
  putPreferences: vi.fn().mockRejectedValue(new Error('should not be called')),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/notifications', component: { template: '<div/>' } },
      { path: '/profile/account', component: { template: '<div/>' } },
    ],
  })
}

async function mountBell(attachTo?: Element) {
  const router = makeRouter()
  await router.push('/')
  await router.isReady()
  const w = mount(NotificationBell, { attachTo, global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('NotificationBell — 弹层管理收口', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('弹层无「通知开关」区(偏好管理归个人设置),偏好 API 不被调用', async () => {
    const { w } = await mountBell()
    expect(w.text()).not.toContain('通知开关')
    expect(api.getPreferences).not.toHaveBeenCalled()
    expect(api.putPreferences).not.toHaveBeenCalled()
    w.unmount()
  })

  it('底部动作序:查看全部 → 管理通知类型(查看全部下面)', async () => {
    const { w } = await mountBell()
    const viewAll = w.get('[data-testid="bell-view-all"]')
    const manage = w.get('[data-testid="bell-manage"]')
    // DOM 相邻:管理按钮紧跟查看全部(同一父,且查看全部在前)
    expect(manage.element.previousElementSibling).toBe(viewAll.element)
    w.unmount()
  })

  it('点「管理通知类型」→ 深链 /profile/account#notify', async () => {
    const { w, router } = await mountBell()
    await w.get('[data-testid="bell-manage"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/profile/account')
    expect(router.currentRoute.value.hash).toBe('#notify')
    w.unmount()
  })

  it('查看全部仍进通知中心', async () => {
    const { w, router } = await mountBell()
    await w.get('[data-testid="bell-view-all"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/notifications')
    w.unmount()
  })

  it('顶栏落点:面板贴铃铛左缘向右铺到顶栏内容右缘(铃铛这一列到最右边),宽度按跨度量;portal 层级压过侧栏/顶栏', async () => {
    // 铃铛挂在一条顶栏 <header> 里:面板几何 = 顶栏右缘 − 右内距 − 铃铛左缘
    const header = document.createElement('header')
    document.body.appendChild(header)
    const { w } = await mountBell(header)
    const content = w.get('.content-slot')
    expect(content.attributes('side')).toBe('bottom')
    expect(content.attributes('align')).toBe('start')
    // 宽度不是定值:外层 w-auto 抱住内层按跨度量出的宽
    expect(content.classes()).toContain('w-auto')
    // portal 到 body = 根层叠上下文,默认 z-50 压不过侧栏 z-[1000]/顶栏 z-[1001]
    expect(content.classes()).toContain('z-[1200]')

    header.getBoundingClientRect = () => ({ right: 1280 }) as DOMRect
    w.get('[data-testid="notification-bell"]').element.getBoundingClientRect = () => ({ left: 1080 }) as DOMRect
    const compute = window.getComputedStyle
    vi.spyOn(window, 'getComputedStyle').mockReturnValue({ paddingRight: '16px' } as CSSStyleDeclaration)
    await w.get('[data-testid="notification-bell"]').trigger('click')
    vi.restoreAllMocks()
    // 1280 − 16(顶栏右内距) − 1080(铃铛左缘)= 184
    expect((w.get('.bell-panel').element as HTMLElement).style.width).toBe('184px')

    // 原侧栏底部落点的隐形锚点(anchor-rail)不再存在
    expect(w.find('.rail-anchor').exists()).toBe(false)
    w.unmount()
    header.remove()
    expect(compute).toBe(window.getComputedStyle)
  })
})
