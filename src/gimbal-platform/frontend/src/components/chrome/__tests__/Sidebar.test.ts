import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import Sidebar from '@/components/chrome/Sidebar.vue'
import * as projectsApi from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  listProjects: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn(),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/services', component: { template: '<div/>' } },
      { path: '/adaptations', component: { template: '<div/>' } },
      { path: '/integrations', component: { template: '<div/>' } },
      { path: '/run', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
      { path: '/analytics', component: { template: '<div/>' } },
      { path: '/service-admin', component: { template: '<div/>' } },
      { path: '/admin/users', component: { template: '<div/>' } },
      { path: '/projects/:projectId(\\d+)/:module([a-z-]+)?', component: { template: '<div/>' } },
    ],
  })
}

function context(kind: 'private' | 'public' | 'normal' = 'private'): ProjectContext {
  const caps: Record<string, boolean> = {
    scenario: true,
    suite: true,
    report_definition: true,
    integration_template: true,
    account_combo: kind !== 'public',
    project_carry: true,
    project_default_environment: kind !== 'public',
    project_exec_config: kind !== 'public',
    project_credential_pool: kind === 'normal',
    project_token: kind === 'normal',
    execution: kind !== 'public',
    member_management: kind === 'normal',
    project_lifecycle: kind !== 'public',
  }
  return {
    id: 18,
    name: kind === 'private' ? '默认空间' : kind === 'public' ? '公共' : '团队项目',
    kind,
    status: 'active',
    capabilities: caps,
    effectivePermissions: {},
    configuration: {},
  } as unknown as ProjectContext
}

async function mountSidebar(opts: { isAdmin?: boolean; path?: string; project?: ProjectContext } = {}) {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: 1,
    username: 'alice',
    display_name: 'Alice',
    role: opts.isAdmin ? 'super_admin' : 'user',
  } as never
  auth.capabilities = opts.isAdmin ? ['users.manage', 'ops.write'] : []

  if (opts.project) {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(opts.project)
    useProjectStore().enter(opts.project.id)
  }

  const router = makeRouter()
  await router.push(opts.path ?? '/home')
  await router.isReady()
  const wrapper = mount(Sidebar, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('Sidebar — 项目/全局两分组', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.clearAllMocks())

  it('侧栏只显示全局功能,不再显示项目列表、工作台或个人资产入口', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).toEqual([
      '/services', '/adaptations', '/integrations',
      '/run', '/executions', '/analytics', '/service-admin', '/admin/users',
    ])
    expect(hrefs).not.toContain('/home')
    expect(hrefs).not.toContain('/projects')
    expect(hrefs).not.toContain('/scenarios/mine')
    expect(hrefs).not.toContain('/suites')
    expect(hrefs).not.toContain('/auths')
    expect(hrefs).not.toContain('/exec-configs')
    expect(wrapper.find('[data-testid="theme-toggle"]').exists()).toBe(false)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['全局'])
    wrapper.unmount()
  })

  it('无能力用户看不到平台治理入口', async () => {
    const wrapper = await mountSidebar()
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).not.toContain('/service-admin')
    expect(hrefs).not.toContain('/admin/users')
    expect(hrefs).not.toContain('/projects')
    wrapper.unmount()
  })

  it('项目上下文就绪后,侧栏显示该项目能力允许的模块', async () => {
    const wrapper = await mountSidebar({
      path: '/projects/18/scenarios',
      project: context('private'),
    })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).toEqual(expect.arrayContaining([
      '/projects/18/scenarios',
      '/projects/18/suites',
      '/projects/18/account-combos',
      '/projects/18/exec-configs',
      '/projects/18/integrations',
      '/projects/18/settings',
    ]))
    expect(hrefs).not.toContain('/projects')
    expect(hrefs).not.toContain('/projects/18/access')
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '全局'])
    expect(wrapper.find('[data-testid="sb-project-scenarios"].active').exists()).toBe(true)
    wrapper.unmount()
  })

  it('离开项目路由进入全局页后保留项目模块', async () => {
    const wrapper = await mountSidebar({
      path: '/projects/18/scenarios',
      project: context('private'),
    })
    useProjectStore().leave()
    await flushPromises()
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).toEqual(expect.arrayContaining([
      '/projects/18/scenarios',
      '/projects/18/suites',
      '/projects/18/integrations',
      '/services',
      '/run',
    ]))
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '全局'])
    wrapper.unmount()
  })

  it('路由项目切换时不闪现上一个项目模块', async () => {
    const wrapper = await mountSidebar({
      path: '/projects/19/scenarios',
      project: context('private'),
    })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).not.toContain('/projects/18/scenarios')
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['全局'])
    wrapper.unmount()
  })

  it('公共项目按能力隐藏组合、设置与成员令牌', async () => {
    const wrapper = await mountSidebar({
      path: '/projects/1/scenarios',
      project: { ...context('public'), id: 1 },
    })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).toEqual(expect.arrayContaining([
      '/projects/1/scenarios',
      '/projects/1/suites',
      '/projects/1/exec-configs',
      '/projects/1/integrations',
    ]))
    expect(hrefs).not.toContain('/projects/1/account-combos')
    expect(hrefs).not.toContain('/projects/1/settings')
    expect(hrefs).not.toContain('/projects/1/access')
    wrapper.unmount()
  })

  it('字段来源分析仍是置灰不可点,数据分析保持延期入口', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    const fieldTrace = wrapper.findAll('.nav-item').find((node) => node.text().includes('字段来源分析'))
    expect(fieldTrace?.element.tagName).toBe('SPAN')
    expect(fieldTrace?.classes()).toContain('opacity-[.42]')
    const analytics = wrapper.findAll('a.nav-item').find((node) => node.text().includes('数据分析'))
    expect(analytics?.attributes('href')).toBe('/analytics')
    expect(analytics?.classes()).toContain('opacity-[.42]')
    wrapper.unmount()
  })
})

describe('Sidebar — 折叠与身份', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    useSidebarCollapse().collapsed.value = false
  })
  afterEach(() => {
    useSidebarCollapse().collapsed.value = false
    localStorage.clear()
  })

  it('折叠后保留图标与组标签,偏好落 localStorage', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    await wrapper.find('[data-testid="sb-collapse"]').trigger('click')
    expect(wrapper.find('aside').classes()).toContain('w-[3.5rem]')
    expect(wrapper.findAll('.nav-text').length).toBe(0)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['全局'])
    expect(localStorage.getItem('chrome.sidebar.collapsed:v1')).toBe('1')
    wrapper.unmount()
  })

  it('身份徽章与个人设置入口仍在', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    expect(wrapper.find('[data-testid="user-badge-trigger"]').exists()).toBe(true)
    expect(wrapper.find('.username').text()).toBe('Alice')
    wrapper.unmount()
  })
})
