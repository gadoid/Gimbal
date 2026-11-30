import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import { listProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'

vi.mock('@/api/projects', () => ({ listProjects: vi.fn() }))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/services', component: { template: '<div/>' } },
      { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', component: { template: '<div/>' } },
    ],
  })
}

async function mountSwitcher(path = '/projects/18/scenarios', isAdmin = true) {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
  auth.capabilities = isAdmin ? ['ops.write'] : []
  const router = makeRouter()
  await router.push(path)
  await router.isReady()
  const wrapper = mount(ProjectSwitcher, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('ProjectSwitcher', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.mocked(listProjects).mockResolvedValue([
      { id: 18, name: '默认空间', kind: 'private', isDefault: true },
      { id: 19, name: '备用空间', kind: 'private', isDefault: false },
      { id: 1, name: '公共', kind: 'public' },
      { id: 7, name: '团队项目', kind: 'normal' },
    ] as never)
  })

  it('按私有、公共、普通分组展示可见项目', async () => {
    const { wrapper } = await mountSwitcher()
    expect(wrapper.find('[data-testid="project-switcher-trigger"]').text()).toContain('默认空间')
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.findAll('.switcher-group-label').map((node) => node.text())).toEqual([
      '私有项目', '公共项目', '普通项目',
    ])
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').classes()).toContain('selected')
    expect(wrapper.find('[data-testid="project-switcher-option-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="project-switcher-option-7"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('选择项目后进入项目根路径并由 ProjectLayout 修正模块', async () => {
    const { wrapper, router } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7')
    expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('每次打开下拉都会刷新项目列表', async () => {
    const { wrapper } = await mountSwitcher()
    expect(listProjects).toHaveBeenCalledTimes(1)
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await flushPromises()
    expect(listProjects).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('下拉底部承接查看全部项目与新建项目', async () => {
    const { wrapper, router } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.find('[data-testid="project-switcher-all"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects')

    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.find('[data-testid="project-switcher-create"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects')
    expect(router.currentRoute.value.query.create).toBe('1')
    wrapper.unmount()
  })

  it('无 ops.write 能力时不显示新建项目', async () => {
    const { wrapper } = await mountSwitcher('/home', false)
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.find('[data-testid="project-switcher-create"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="project-switcher-all"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('全局页面保留最近项目并可直接返回', async () => {
    const { wrapper, router } = await mountSwitcher('/services')
    useProjectStore().currentId = 18
    await flushPromises()
    expect(wrapper.find('[data-testid="project-switcher-trigger"]').text()).toContain('默认空间')
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').classes()).toContain('selected')
    await wrapper.find('[data-testid="project-switcher-option-18"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/18')
    wrapper.unmount()
  })

  it('工作台无当前项目时显示选择项目', async () => {
    const { wrapper } = await mountSwitcher('/home')
    expect(wrapper.find('[data-testid="project-switcher-trigger"]').text()).toContain('选择项目')
    wrapper.unmount()
  })
})
