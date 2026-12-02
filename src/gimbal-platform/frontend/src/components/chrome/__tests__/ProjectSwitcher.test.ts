import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import { getProjectContext, listProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { usePinnedProjects } from '@/composables/usePinnedProjects'

vi.mock('@/api/projects', () => ({ listProjects: vi.fn(), getProjectContext: vi.fn() }))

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
    localStorage.clear()
    usePinnedProjects().ids.value = []
    setActivePinia(createPinia())
    vi.mocked(listProjects).mockResolvedValue([
      { id: 18, name: '默认空间', kind: 'private', isDefault: true },
      { id: 19, name: '备用空间', kind: 'private', isDefault: false },
      { id: 1, name: '公共', kind: 'public' },
      { id: 7, name: '团队项目', kind: 'normal' },
    ] as never)
  })

  it('按公共、私有、普通分组展示可见项目', async () => {
    const { wrapper } = await mountSwitcher()
    const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
    expect(trigger.text()).toContain('默认空间')
    // 项目名前不出状态点
    expect(trigger.find('.switcher-dot').exists()).toBe(false)
    await trigger.trigger('click')
    expect(wrapper.findAll('.switcher-group-label').map((node) => node.text())).toEqual([
      '公共项目', '私有项目', '普通项目',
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

  it('下拉底部承接项目列表与新建项目', async () => {
    const { wrapper, router } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.get('[data-testid="project-switcher-all"]').text()).toBe('项目列表')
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

  it('项目 → 全局页:延续最近项目(名字仍显示、选项标当前、☆ 可用);进工作台(release)后恢复「选择项目」', async () => {
    // 登录态先于项目就绪(与真实应用同序):store 的身份变化 watch 以用户名为键,
    // 后设登录态会被当作换账号而全清
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    const store = useProjectStore()
    vi.mocked(getProjectContext).mockResolvedValue({
      id: 18, name: '默认空间', kind: 'private', capabilities: {}, effectivePermissions: {}, configuration: {},
    } as never)
    store.enter(18)
    await flushPromises()
    store.leave() // ProjectLayout 卸载:只解绑,保留最近项目

    const { wrapper } = await mountSwitcher('/services')
    expect(wrapper.get('[data-testid="project-switcher-trigger"]').text()).toContain('默认空间')
    expect(wrapper.get('[data-testid="project-pin-star"]').attributes('disabled')).toBeUndefined()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').classes()).toContain('selected')
    wrapper.unmount()

    // 进工作台 = 退出项目视角(App 的路由 watch 调 release)
    store.release()
    const home = await mountSwitcher('/home')
    expect(home.wrapper.get('[data-testid="project-switcher-trigger"]').text()).toContain('选择项目')
    expect(home.wrapper.get('[data-testid="project-pin-star"]').attributes('disabled')).toBeDefined()
    home.wrapper.unmount()
  })

  it('全局页上恢复在途(刷新后 resume):标签即显示项目名,不闪「选择项目」', async () => {
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'alice', display_name: 'Alice' } as never
    const store = useProjectStore()
    vi.mocked(getProjectContext).mockReturnValue(new Promise(() => {}))
    store.resume(18)
    const { wrapper } = await mountSwitcher('/services')
    const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
    expect(trigger.text()).toContain('默认空间')
    expect(trigger.text()).not.toContain('选择项目')
    wrapper.unmount()
  })

  it('切换在途:项目名还拿不到时标签出定宽骨架,不闪「项目 #id」中间态(防抖);项目级失效回退文字', async () => {
    // 路由指向 99,项目列表里没有它、store 也没有它的 context → 名字未知
    const { wrapper } = await mountSwitcher('/projects/99/scenarios')
    const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
    expect(wrapper.find('[data-testid="project-switcher-label-skeleton"]').exists()).toBe(true)
    expect(trigger.text()).not.toContain('项目 #')
    expect(trigger.find('.switcher-kind').exists()).toBe(false)
    // 项目级失效(404 not_found 进 error 态)→ 骨架让位给「项目 #99」文字,不永远挂着
    useProjectStore().invalidateProject(99, '项目不存在或已无权访问')
    await flushPromises()
    expect(wrapper.find('[data-testid="project-switcher-label-skeleton"]').exists()).toBe(false)
    expect(trigger.text()).toContain('项目 #99')
    wrapper.unmount()
  })

  it('工作台无当前项目时显示选择项目', async () => {
    const { wrapper } = await mountSwitcher('/home')
    expect(wrapper.find('[data-testid="project-switcher-trigger"]').text()).toContain('选择项目')
    wrapper.unmount()
  })

  it('☆ 与切换器同组:钉当前项目立即写入标签区,再点取消', async () => {
    const { wrapper } = await mountSwitcher('/projects/18/scenarios')
    const star = wrapper.get('[data-testid="project-pin-star"]')
    expect(star.attributes('aria-pressed')).toBe('false')
    await star.trigger('click')
    expect(usePinnedProjects().ids.value).toEqual([18])
    expect(star.attributes('aria-pressed')).toBe('true')
    expect(JSON.parse(localStorage.getItem('chrome.pinned-projects:v1')!)).toEqual([18])
    await star.trigger('click')
    expect(usePinnedProjects().ids.value).toEqual([])
    expect(star.attributes('aria-pressed')).toBe('false')
    wrapper.unmount()
  })

  it('无当前项目时 ☆ 禁用;点 ☆ 会关闭已展开的下拉', async () => {
    const home = await mountSwitcher('/home')
    expect(home.wrapper.get('[data-testid="project-pin-star"]').attributes('disabled')).toBeDefined()
    home.wrapper.unmount()

    const { wrapper } = await mountSwitcher('/projects/18/scenarios')
    await wrapper.get('[data-testid="project-switcher-trigger"]').trigger('click')
    expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(true)
    await wrapper.get('[data-testid="project-pin-star"]').trigger('click')
    expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('检索按名称过滤并保留分组顺序,清空后恢复全量', async () => {
    const { wrapper } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    const search = wrapper.get('[data-testid="project-switcher-search"]')
    await search.setValue('空间')
    // 命中「默认空间/备用空间」:仅私有组,顺序仍是公共→私有→普通的投影
    expect(wrapper.findAll('.switcher-group-label').map((n) => n.text())).toEqual(['私有项目'])
    expect(wrapper.findAll('.switcher-option').length).toBe(2)
    await search.setValue('')
    expect(wrapper.findAll('.switcher-group-label').map((n) => n.text())).toEqual([
      '公共项目', '私有项目', '普通项目',
    ])
    expect(wrapper.findAll('.switcher-option').length).toBe(4)
    wrapper.unmount()
  })

  it('检索无匹配时给出提示且不显示空分组', async () => {
    const { wrapper } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.get('[data-testid="project-switcher-search"]').setValue('不存在')
    expect(wrapper.find('[data-testid="project-switcher-search-empty"]').text()).toBe('无匹配项目')
    expect(wrapper.findAll('.switcher-group').length).toBe(0)
    wrapper.unmount()
  })

  it('关闭下拉后重开,检索词已清空', async () => {
    const { wrapper } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.get('[data-testid="project-switcher-search"]').setValue('团队')
    expect(wrapper.findAll('.switcher-option').length).toBe(1)
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    const search = wrapper.get('[data-testid="project-switcher-search"]')
    expect((search.element as HTMLInputElement).value).toBe('')
    expect(wrapper.findAll('.switcher-option').length).toBe(4)
    wrapper.unmount()
  })
})
