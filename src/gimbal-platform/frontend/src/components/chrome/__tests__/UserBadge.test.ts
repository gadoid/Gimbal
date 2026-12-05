/**
 * UserBadge — 顶栏右端用户区(自侧栏底部迁入;归一前贯通顶栏与收拢顶条
 * 两态共用同一颗)。
 *
 * 钉住:① 单一横排布局:铃铛在前、身份下拉在后,原侧栏底部的 footer/compact
 * 两态退役(用户名不再是直达个人设置的按钮);② 下拉三项 = 个人设置 /
 * 访问令牌 / 登出 —— 分别去 /profile、/profile/tokens、清 auth 态后去
 * /login;③ 用户名 display_name 优先、username 兜底,用户类型 chip 文案与
 * super_admin 高亮;④ 待处理令牌(7 天内到期 + 已失效)→ 身份角标 + 下拉
 * 「N 待处理」,令牌面不可达时静默无角标。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import UserBadge from '@/components/chrome/UserBadge.vue'
import * as tokensApi from '@/api/access-tokens'
import { useAuthStore } from '@/stores/auth'

// 下拉壳透传渲染(reka portal/定位在 jsdom 无意义,内容直接铺平)
vi.mock('@/components/ui/dropdown-menu', () => ({
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<span><slot /></span>' },
  DropdownMenuContent: { template: '<div class="menu-slot"><slot /></div>' },
  DropdownMenuItem: { template: '<button><slot /></button>' },
  DropdownMenuSeparator: { template: '<hr />' },
}))

vi.mock('@/api/access-tokens', () => ({
  listAccessTokens: vi.fn(),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/profile', component: { template: '<div/>' } },
      { path: '/profile/tokens', component: { template: '<div/>' } },
      { path: '/login', component: { template: '<div/>' } },
    ],
  })
}

async function mountBadge(user: { username: string; display_name?: string; role: string }) {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = { id: 1, ...user } as never
  const router = makeRouter()
  await router.push('/profile')
  await router.isReady()
  const w = mount(UserBadge, {
    global: {
      plugins: [router],
      // 铃铛自身的轮询/弹层归 NotificationBell.test;这里只钉它在用户区里
      stubs: { NotificationBell: { template: '<span data-testid="notification-bell" />' } },
    },
  })
  await flushPromises()
  return { w, router, auth }
}

describe('UserBadge — 顶栏右端用户区', () => {
  beforeEach(() => {
    vi.mocked(tokensApi.listAccessTokens)
      .mockRejectedValue(new Error('令牌面不可达(测试默认)'))
  })

  it('横排单行:铃铛在前、身份下拉在后;侧栏底部的直达个人设置按钮退役', async () => {
    const { w } = await mountBadge({ username: 'alice', display_name: 'Alice', role: 'user' })
    const ids = [...w.element.querySelectorAll('[data-testid]')]
      .map((el) => el.getAttribute('data-testid'))
    expect(ids.slice(0, 2)).toEqual(['notification-bell', 'user-badge-trigger'])
    // footer/compact 两态的直落点(用户名按钮 → 个人设置)不再存在
    expect(w.find('[data-testid="user-badge-profile"]').exists()).toBe(false)
    // 弹层 portal 到根层叠上下文:菜单自带 z-[1200],压过侧栏/顶栏
    expect(w.get('.menu-slot').classes()).toContain('z-[1200]')
    w.unmount()
  })

  it('下拉三项按序:个人设置 → /profile,访问令牌 → /profile/tokens', async () => {
    const { w, router } = await mountBadge({ username: 'alice', role: 'user' })
    expect(w.findAll('.menu-slot button').map((b) => b.text().trim()))
      .toEqual(['个人设置', '访问令牌', '登出'])
    await w.get('[data-testid="user-badge-tokens-item"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/profile/tokens')
    await w.get('[data-testid="user-badge-profile-item"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/profile')
    w.unmount()
  })

  it('登出:清 auth 态后去 /login', async () => {
    const { w, router, auth } = await mountBadge({ username: 'alice', role: 'user' })
    await w.get('[data-testid="user-badge-logout"]').trigger('click')
    await flushPromises()
    expect(auth.accessToken).toBe('')
    expect(auth.currentUser).toBeNull()
    expect(router.currentRoute.value.path).toBe('/login')
    w.unmount()
  })

  it('用户名 display_name 优先、username 兜底;用户类型 chip 文案与 super_admin 高亮', async () => {
    const a = await mountBadge({ username: 'alice', display_name: 'Alice', role: 'user' })
    expect(a.w.get('.username').text()).toBe('Alice')
    expect(a.w.get('.role-chip').text()).toBe('用户')
    expect(a.w.get('.role-chip').classes()).not.toContain('role-chip--super')
    a.w.unmount()
    const b = await mountBadge({ username: 'bob', role: 'super_admin' })
    expect(b.w.get('.username').text()).toBe('bob')
    // 文案①:super_admin 有中文映射(此前缺位 → 徽章显示原始串 super_admin),
    // 同时走 super_admin 琥珀高亮
    expect(b.w.get('.role-chip').text()).toBe('超级管理员')
    expect(b.w.get('.role-chip').classes()).toContain('role-chip--super')
    // 下拉副标题消费同一份文案
    expect(b.w.get('.menu-slot').text()).toContain('超级管理员 · 个人设置在此管理账号')
    b.w.unmount()
  })

  it('待处理令牌(7 天内到期 + 已失效)→ 身份角标 + 下拉「N 待处理」', async () => {
    vi.mocked(tokensApi.listAccessTokens).mockResolvedValue({
      items: [
        { id: 1, status: 'active', expiresAt: new Date(Date.now() + 86400e3).toISOString() },
        { id: 2, status: 'invalidated', expiresAt: null },
        { id: 3, status: 'active', expiresAt: new Date(Date.now() + 30 * 86400e3).toISOString() },
        { id: 4, status: 'active', expiresAt: null },
      ],
    } as never)
    const { w } = await mountBadge({ username: 'alice', role: 'user' })
    expect(tokensApi.listAccessTokens).toHaveBeenCalledWith('personal')
    expect(w.find('.token-dot').exists()).toBe(true)
    expect(w.get('.pending-chip').text()).toBe('2 待处理')
    w.unmount()
  })

  it('令牌面不可达:不出角标、不抛错', async () => {
    const { w } = await mountBadge({ username: 'alice', role: 'user' })
    expect(w.find('.token-dot').exists()).toBe(false)
    expect(w.find('.pending-chip').exists()).toBe(false)
    w.unmount()
  })
})
