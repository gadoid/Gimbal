import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import PrivateProjectRedirect from '@/views/PrivateProjectRedirect.vue'
import * as projectsApi from '@/api/projects'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listMemberProjects: vi.fn(),
}))

async function redirect(path: string, projectModule: 'scenarios' | 'suites') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path, component: PrivateProjectRedirect, meta: { projectModule } },
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', component: { template: '<div/>' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(PrivateProjectRedirect, { global: { plugins: [router] } })
  await flushPromises()
  return { router, wrapper }
}

describe('PrivateProjectRedirect — 旧私有资产入口', () => {
  beforeEach(() => vi.clearAllMocks())

  it('默认私有空间优先,场景与场景集分别落到对应模块', async () => {
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([
      { id: 9, kind: 'private', isDefault: false },
      { id: 5, kind: 'private', isDefault: true },
      { id: 1, kind: 'public' },
    ] as never)

    const scenarios = await redirect('/scenarios/mine', 'scenarios')
    expect(scenarios.router.currentRoute.value.path).toBe('/projects/5/scenarios')
    scenarios.wrapper.unmount()

    const suites = await redirect('/suites', 'suites')
    expect(suites.router.currentRoute.value.path).toBe('/projects/5/suites')
    suites.wrapper.unmount()
  })

  it('没有默认私有空间时使用第一个私有空间', async () => {
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([
      { id: 8, kind: 'private', isDefault: false },
      { id: 9, kind: 'private', isDefault: false },
    ] as never)

    const { router, wrapper } = await redirect('/suites', 'suites')
    expect(router.currentRoute.value.path).toBe('/projects/8/suites')
    wrapper.unmount()
  })

  it('没有私有空间或列表加载失败时回落项目列表', async () => {
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValueOnce([{ id: 1, kind: 'public' }] as never)
    const empty = await redirect('/scenarios/mine', 'scenarios')
    expect(empty.router.currentRoute.value.path).toBe('/projects')
    empty.wrapper.unmount()

    vi.mocked(projectsApi.listMemberProjects).mockRejectedValueOnce(new Error('net'))
    const failed = await redirect('/suites', 'suites')
    expect(failed.router.currentRoute.value.path).toBe('/projects')
    failed.wrapper.unmount()
  })
})
