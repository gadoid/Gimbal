// AuthzBoard.test.ts — 授权看板页(授权体系第 3 期;行为稿 §8)。
// 四块各一个页签,状态全在地址栏:画像之间互相跳转就是换地址栏;流水面板的
// 筛选来自地址栏,面板里改了回写(replace,不灌历史)。三个块各自的细节在
// components/admin/__tests__/authzBlocks.test.ts,这里只钉页面把它们接起来的方式。
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import * as adminApi from '@/api/admin'
import * as authzApi from '@/api/adminAuthz'
import * as projectsApi from '@/api/projects'
import * as usersApi from '@/api/users'
import { resetUserPreferencesForTest } from '@/composables/useUserPreferences'
import { useAuthStore } from '@/stores/auth'
import AuthzBoard from '@/views/AuthzBoard.vue'
import { PROJECT_PROFILE, REFERENCE, USER_PROFILE } from '@/components/admin/__tests__/authzFixtures'

vi.mock('@/api/admin', () => ({ listAuditLogs: vi.fn(), exportAuditLogs: vi.fn() }))
vi.mock('@/api/adminAuthz', () => ({
  getAuthzReference: vi.fn(),
  getAuthzUserProfile: vi.fn(),
  getAuthzProjectProfile: vi.fn(),
}))
vi.mock('@/api/users', () => ({ list: vi.fn(), get: vi.fn() }))
vi.mock('@/api/projects', () => ({ listProjects: vi.fn() }))
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/utils/download', () => ({ downloadBlob: vi.fn(), downloadFile: vi.fn() }))

const ZHANG = { id: 7, username: 'zhang', display_name: '张三' }

async function mountAt(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/admin/authz', component: AuthzBoard },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  const w = mount(AuthzBoard, { global: { plugins: [createPinia(), router] } })
  await flushPromises()
  return Object.assign(w, { router })
}

/** 地址栏怎么换的:跳转走 push(能后退),面板里改筛选走 replace(不灌历史) */
function navigations(w: Awaited<ReturnType<typeof mountAt>>) {
  return {
    push: vi.spyOn(w.router, 'push').mockClear(),
    replace: vi.spyOn(w.router, 'replace').mockClear(),
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  localStorage.clear()
  resetUserPreferencesForTest()
  useAuthStore().currentUser = { id: 1, username: 'alice', display_name: 'alice' } as never
  vi.mocked(authzApi.getAuthzReference).mockResolvedValue(REFERENCE)
  vi.mocked(authzApi.getAuthzUserProfile).mockResolvedValue(USER_PROFILE)
  vi.mocked(authzApi.getAuthzProjectProfile).mockResolvedValue(PROJECT_PROFILE)
  vi.mocked(usersApi.list).mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 } as never)
  vi.mocked(usersApi.get).mockResolvedValue(ZHANG as never)
  vi.mocked(projectsApi.listProjects).mockResolvedValue([] as never)
  vi.mocked(adminApi.listAuditLogs).mockResolvedValue({
    items: [], total: 0, page: 1, pageSize: 20, actions: [], authzActions: [],
  })
})

describe('AuthzBoard — 授权看板', () => {
  it('默认落在「角色能力参照」:只取参照,不取任何画像', async () => {
    const w = await mountAt('/admin/authz')
    expect(authzApi.getAuthzReference).toHaveBeenCalledTimes(1)
    expect(authzApi.getAuthzUserProfile).not.toHaveBeenCalled()
    expect(authzApi.getAuthzProjectProfile).not.toHaveBeenCalled()
    expect(w.find('[data-testid="authz-platform"]').exists()).toBe(true)
    expect(w.find('[data-testid="authz-users-empty"]').exists()).toBe(false)
    w.unmount()
  })

  it('地址栏带着人与页签:直接落到那个人的画像;下拉里补上这个人', async () => {
    const w = await mountAt('/admin/authz?tab=users&userId=7')
    expect(authzApi.getAuthzUserProfile).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="authz-user-name"]').text()).toBe('张三 @zhang')
    const picker = w.find('[data-testid="authz-user-picker"]')
    expect(picker.findAll('option').map((o) => o.attributes('value'))).toContain('7')
    expect((picker.element as HTMLSelectElement).value).toBe('7')
    w.unmount()
  })

  it('用户页签没人时给空态;搜索防抖后拉候选;选中 → 地址栏换人', async () => {
    vi.mocked(usersApi.list).mockResolvedValue({
      items: [{ id: 3, username: 'ali', display_name: '阿狸' }], total: 1, page: 1, pageSize: 20,
    } as never)
    const w = await mountAt('/admin/authz?tab=users')
    expect(w.find('[data-testid="authz-users-empty"]').text()).toContain('选一个用户')
    expect(authzApi.getAuthzUserProfile).not.toHaveBeenCalled()

    await w.find('[data-testid="authz-user-search"]').setValue('al')
    expect(usersApi.list).not.toHaveBeenCalledWith({ q: 'al', page: 1, page_size: 20 })
    await new Promise((r) => setTimeout(r, 350))
    await flushPromises()
    expect(usersApi.list).toHaveBeenCalledWith({ q: 'al', page: 1, page_size: 20 })
    const picker = w.find('[data-testid="authz-user-picker"]')
    expect(picker.text()).toContain('阿狸（ali）')

    await picker.setValue('3')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'users', userId: '3' })
    expect(authzApi.getAuthzUserProfile).toHaveBeenCalledWith(3)
    w.unmount()
  })

  it('项目页签:候选只列普通项目;选中取画像;不在候选里的按编号打开', async () => {
    const entry = (id: number, name: string, kind: string) => ({
      id, name, kind, description: '', status: 'active', memberCount: 1, joinMode: 'apply', myRole: null,
    })
    vi.mocked(projectsApi.listProjects).mockResolvedValue([
      entry(5, '结算平台', 'normal'), entry(2, '我的空间', 'private'), entry(1, '公共库', 'public'),
    ] as never)
    const w = await mountAt('/admin/authz?tab=projects')
    expect(w.find('[data-testid="authz-projects-empty"]').text()).toContain('只对普通项目开放')
    const picker = w.find('[data-testid="authz-project-picker"]')
    expect(picker.findAll('option').map((o) => o.attributes('value'))).toEqual(['', '5'])

    await picker.setValue('5')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'projects', projectId: '5' })
    expect(authzApi.getAuthzProjectProfile).toHaveBeenCalledWith(5)
    expect(w.find('[data-testid="authz-project-name"]').text()).toBe('结算平台')

    await w.find('[data-testid="authz-project-id"]').setValue('77')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'projects', projectId: '77' })
    expect(authzApi.getAuthzProjectProfile).toHaveBeenCalledWith(77)
    w.unmount()
  })

  it('画像之间跳转 = 换地址栏:成员行 → 项目画像,成员 → 用户画像,「查看全部」→ 流水', async () => {
    const w = await mountAt('/admin/authz?tab=users&userId=7')
    const nav = navigations(w)

    // 跳转走 push:看完能一步步后退
    await w.find('[data-testid="authz-membership-6"]').trigger('click')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'projects', projectId: '6' })
    expect(authzApi.getAuthzProjectProfile).toHaveBeenCalledWith(6)
    expect(nav.push).toHaveBeenCalledTimes(1)
    expect(nav.replace).not.toHaveBeenCalled()

    await w.find('[data-testid="authz-member-7"]').trigger('click')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'users', userId: '7' })

    await w.find('[data-testid="authz-user-open-trail"]').trigger('click')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'trail', category: 'authz', userId: '7' })
    expect(adminApi.listAuditLogs).toHaveBeenCalledWith({
      category: 'authz', user_id: 7, page: 1, page_size: 20,
    })
    w.unmount()
  })

  it('流水页签:筛选来自地址栏;面板里改了回写地址栏(replace,不灌历史)', async () => {
    const w = await mountAt('/admin/authz?tab=trail&category=authz&projectId=5&since=2026-12-01T00:00:00.000Z')
    expect(adminApi.listAuditLogs).toHaveBeenCalledWith({
      category: 'authz', project_id: 5, since: '2026-12-01T00:00:00.000Z', page: 1, page_size: 20,
    })
    const nav = navigations(w)
    const loads = vi.mocked(adminApi.listAuditLogs).mock.calls.length

    await w.find('[data-testid="audit-user-filter"]').setValue('7')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({
      tab: 'trail', category: 'authz', projectId: '5',
      since: '2026-12-01T00:00:00.000Z', userId: '7',
    })
    expect(nav.replace).toHaveBeenCalledTimes(1)
    expect(nav.push).not.toHaveBeenCalled()
    // 改筛选拉一次;地址栏回传同一份内容不再拉
    expect(vi.mocked(adminApi.listAuditLogs).mock.calls.length).toBe(loads + 1)
    w.unmount()
  })

  it('换页签带着当前的人走:点页签从画像切到流水,筛选里就是他;不带别人', async () => {
    const w = await mountAt('/admin/authz?tab=users&userId=7&projectId=5')
    expect(adminApi.listAuditLogs).not.toHaveBeenCalled()
    // 走真实的页签触发器(reka 的 TabsTrigger 在 mousedown 上切换),不是直接改地址栏
    await w.find('[data-testid="authz-tab-trail"]').trigger('mousedown')
    await flushPromises()
    expect(w.router.currentRoute.value.query).toEqual({ tab: 'trail', userId: '7', projectId: '5' })
    expect(adminApi.listAuditLogs).toHaveBeenCalledWith({
      user_id: 7, project_id: 5, page: 1, page_size: 20,
    })
    expect((w.find('[data-testid="audit-user-filter"]').element as HTMLInputElement).value).toBe('7')
    expect((w.find('[data-testid="audit-project-filter"]').element as HTMLInputElement).value).toBe('5')
    w.unmount()
  })
})
