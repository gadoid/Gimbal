/**
 * useActiveProject — 壳层(Sidebar / ProjectSwitcher / ProjectTabs)共用的
 * 「当前项目」口径(交互稿 §7:从项目进入全局资源后保留项目上下文)。
 *
 * - 路由项目(/projects/:id/... 或 ?projectId=)优先;/projects/ 路径下仍要求
 *   layoutBound(重进同一项目时不闪现旧缓存);
 * - 全局页上延续最近项目(store 保留的 currentId);进工作台 release 后归 null;
 * - 恢复在途(刷新后 / 悬挂续拉)→ resuming;activeProjectId 在途也算。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useActiveProject, toProjectId, WORKBENCH_PATH } from '@/composables/useActiveProject'
import { getProjectContext } from '@/api/projects'
import { useProjectStore } from '@/stores/project'

const mockRoute: { path: string; params: Record<string, string>; query: Record<string, unknown> } = {
  path: '/home', params: {}, query: {},
}
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRoute: () => mockRoute }
})
vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn().mockResolvedValue({
    id: 18, name: '默认空间', kind: 'private', isDefault: true, status: 'active',
    capabilities: {}, effectivePermissions: {}, configuration: {},
  }),
}))

describe('useActiveProject', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    mockRoute.path = '/home'
    mockRoute.params = {}
    mockRoute.query = {}
  })

  it('toProjectId:正整数才算,其余一律 null', () => {
    expect(toProjectId('18')).toBe(18)
    expect(toProjectId(['18'])).toBe(18)
    expect(toProjectId(18)).toBe(18)
    expect(toProjectId(undefined)).toBeNull()
    expect(toProjectId(null)).toBeNull()
    expect(toProjectId('abc')).toBeNull()
    expect(toProjectId('0')).toBeNull()
    expect(WORKBENCH_PATH).toBe('/home')
  })

  it('项目路由:layoutBound 且就绪才有 context;解绑后(重进在途)为 null,但 activeProjectId 仍指路由项目', async () => {
    const store = useProjectStore()
    mockRoute.path = '/projects/18/scenarios'
    mockRoute.params = { projectId: '18' }
    const { routeProjectId, activeContext, resuming, activeProjectId } = useActiveProject()
    expect(routeProjectId.value).toBe(18)
    expect(activeContext.value).toBeNull()
    expect(activeProjectId.value).toBe(18) // 在途也算:名字回退「项目 #18」
    expect(resuming.value).toBe(false)

    await store.enter(18)
    await flushPromises()
    expect(activeContext.value?.id).toBe(18)

    store.leave()
    expect(activeContext.value).toBeNull() // /projects/ 路径仍要求 layoutBound:不闪旧缓存
  })

  it('全局页:延续最近项目(leave 后保留的 context);release(进工作台)后归 null', async () => {
    const store = useProjectStore()
    await store.enter(18)
    await flushPromises()
    store.leave()

    mockRoute.path = '/services'
    mockRoute.params = {}
    const { routeProjectId, activeContext, activeProjectId } = useActiveProject()
    expect(routeProjectId.value).toBeNull()
    expect(activeContext.value?.id).toBe(18)
    expect(activeProjectId.value).toBe(18)

    store.release()
    expect(activeContext.value).toBeNull()
    expect(activeProjectId.value).toBeNull()
  })

  it('全局页:恢复在途 → resuming,activeProjectId 指向该项目;就绪后清', async () => {
    const store = useProjectStore()
    sessionStorage.setItem('chrome.last-project:v1', '18')
    mockRoute.path = '/services'
    const { activeContext, resuming, activeProjectId } = useActiveProject()
    expect(resuming.value).toBe(false)

    vi.mocked(getProjectContext).mockReturnValueOnce(new Promise(() => {}))
    store.resume()
    expect(store.resuming).toBe(18)
    expect(resuming.value).toBe(true)
    expect(activeContext.value).toBeNull()
    expect(activeProjectId.value).toBe(18)
  })

  it('?projectId= 的全局页:路由项目优先于最近项目', async () => {
    const store = useProjectStore()
    await store.enter(18)
    await flushPromises()
    store.leave()
    mockRoute.path = '/executions'
    mockRoute.query = { projectId: '7' }
    const { routeProjectId, activeContext } = useActiveProject()
    expect(routeProjectId.value).toBe(7)
    expect(activeContext.value).toBeNull() // 最近项目是 18,不让位冒充
  })
})
