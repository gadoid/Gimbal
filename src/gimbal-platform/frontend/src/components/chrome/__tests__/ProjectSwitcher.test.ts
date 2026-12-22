import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import { getProjectContext, listMemberProjects } from '@/api/projects'
import { listRecentVisits, type RecentVisitItem } from '@/api/visits'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { usePinnedProjects } from '@/composables/usePinnedProjects'
import { resetUserPreferencesForTest } from '@/composables/useUserPreferences'
import * as prefApi from '@/api/preferences'

vi.mock('@/api/projects', () => ({ listMemberProjects: vi.fn(), getProjectContext: vi.fn() }))
vi.mock('@/api/visits', () => ({ listRecentVisits: vi.fn(), recordVisit: vi.fn() }))
// 收藏 ☆ 走 useUserPreference(钉住的项目存服务端):接口不出测试
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/services', component: { template: '<div/>' } },
      // 分析组列表 / 资源详情:带 DP-07 切换规则依赖的 meta(与真实路由表同标注)
      { path: '/executions', component: { template: '<div/>' } },
      { path: '/executions/:id', component: { template: '<div/>' }, meta: { projectList: '/executions' } },
      { path: '/composer/:scenarioId', component: { template: '<div/>' }, meta: { projectModule: 'scenarios' } },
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
    setActivePinia(createPinia())
    resetUserPreferencesForTest()
    vi.mocked(prefApi.getPreferences).mockResolvedValue({})
    vi.mocked(prefApi.putPreference).mockReset().mockResolvedValue({} as never)
    vi.mocked(listMemberProjects).mockResolvedValue([
      { id: 18, name: '默认空间', kind: 'private', isDefault: true },
      { id: 19, name: '备用空间', kind: 'private', isDefault: false },
      { id: 1, name: '公共', kind: 'public' },
      { id: 7, name: '团队项目', kind: 'normal' },
    ] as never)
    vi.mocked(listRecentVisits).mockReset().mockResolvedValue([])
  })

  it('按公共、私有空间、协作分组展示可见项目;无最近访问时不出该组', async () => {
    const { wrapper } = await mountSwitcher()
    const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
    expect(trigger.text()).toContain('默认空间')
    // 项目名前不出状态点
    expect(trigger.find('.switcher-dot').exists()).toBe(false)
    await trigger.trigger('click')
    expect(wrapper.findAll('.switcher-group-label').map((node) => node.text())).toEqual([
      '公共项目', '我的私有空间', '协作项目',
    ])
    expect(wrapper.find('[data-testid="project-switcher-group-recent"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').classes()).toContain('selected')
    // 项目页上:项目行标当前,工作台行不标(它是去处,不是当前所在)
    expect(wrapper.get('[data-testid="project-switcher-home"]').classes()).not.toContain('selected')
    expect(wrapper.find('[data-testid="project-switcher-option-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="project-switcher-option-7"]').exists()).toBe(true)
    // 类型徽标:普通 → 协作
    expect(wrapper.get('[data-testid="project-switcher-trigger"]').text()).toContain('私有')
    wrapper.unmount()
  })

  it('DP-07 切换保留模块:项目模块页选其他项目 → 目标项目的同一模块(不可见由 ProjectLayout 修正)', async () => {
    const { wrapper, router } = await mountSwitcher()
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
    expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('DP-07 切换规则:工作台 / 全局页 → 概览;资源详情 → 对应模块列表;分析组列表与执行详情 → 换项目范围', async () => {
    // 工作台:目标项目概览(裸路径)
    const home = await mountSwitcher('/home')
    await home.wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await home.wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(home.router.currentRoute.value.path).toBe('/projects/7')
    home.wrapper.unmount()

    // 全局页:同上
    const global = await mountSwitcher('/services')
    await global.wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await global.wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(global.router.currentRoute.value.path).toBe('/projects/7')
    global.wrapper.unmount()

    // 资源详情(编排器):目标项目的场景库
    const composer = await mountSwitcher('/composer/sc-1')
    await composer.wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await composer.wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(composer.router.currentRoute.value.path).toBe('/projects/7/scenarios')
    composer.wrapper.unmount()

    // 分析组列表:保留列表类型,原地替换 ?projectId(其余筛选不带走)
    const list = await mountSwitcher('/executions?projectId=18&status=failed')
    await list.wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await list.wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(list.router.currentRoute.value.fullPath).toBe('/executions?projectId=7')
    list.wrapper.unmount()

    // 执行详情:目标项目范围的执行记录列表
    const detail = await mountSwitcher('/executions/123')
    await detail.wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await detail.wrapper.find('[data-testid="project-switcher-option-7"]').trigger('click')
    await flushPromises()
    expect(detail.router.currentRoute.value.fullPath).toBe('/executions?projectId=7')
    detail.wrapper.unmount()
  })

  describe('最近访问分组(DP-07;数据源 = recent-visits kind=project)', () => {
    function visit(objectId: string): RecentVisitItem {
      return {
        kind: 'project', objectId, title: `项目 ${objectId}`, projectId: Number(objectId),
        visitedAt: '2026-12-03T00:00:00Z', visitCount: 1,
      }
    }

    it('置顶展示、按访问序;行带类型徽标;列表里对不上的项目(已删 / 失权)不展示', async () => {
      vi.mocked(listRecentVisits).mockResolvedValue([visit('7'), visit('18'), visit('999'), visit('19')])
      const { wrapper, router } = await mountSwitcher()
      // 挂载不取;每次打开下拉现取(与项目列表同拍)
      expect(listRecentVisits).not.toHaveBeenCalled()
      await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
      await flushPromises()
      expect(listRecentVisits).toHaveBeenCalledWith({ kind: 'project', limit: 5 })
      expect(wrapper.findAll('.switcher-group-label').map((node) => node.text())).toEqual([
        '最近访问', '公共项目', '我的私有空间', '协作项目',
      ])
      const recent = wrapper.get('[data-testid="project-switcher-group-recent"]')
      const rows = recent.findAll('.switcher-option')
      expect(rows.map((r) => r.find('.option-name').text())).toEqual(['团队项目', '默认空间', '备用空间'])
      // 类型徽标:协作 / 私有;当前项目 ✓ 同样标在最近访问行
      expect(rows.map((r) => r.find('.option-badge').text())).toEqual(['协作', '私有', '私有'])
      expect(rows[0]!.find('.option-check').exists()).toBe(false)
      expect(rows[1]!.find('.option-check').exists()).toBe(true)
      expect(rows[1]!.classes()).toContain('selected')
      // 类型组照常全量(最近访问是快捷入口,不替代完整列表)
      expect(wrapper.findAll('.switcher-option')).toHaveLength(7)
      // 点最近访问行 = 切项目(保留模块)
      await rows[0]!.trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path).toBe('/projects/7/scenarios')
      wrapper.unmount()
    })

    it('检索态不出最近访问(结果只按类型归组,同一项目不重复)', async () => {
      vi.mocked(listRecentVisits).mockResolvedValue([visit('7'), visit('18')])
      const { wrapper } = await mountSwitcher()
      await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
      await flushPromises()
      expect(wrapper.find('[data-testid="project-switcher-group-recent"]').exists()).toBe(true)
      await wrapper.get('[data-testid="project-switcher-search"]').setValue('项目')
      expect(wrapper.find('[data-testid="project-switcher-group-recent"]').exists()).toBe(false)
      expect(wrapper.findAll('.switcher-option').map((n) => n.find('.option-name').text())).toEqual(['团队项目'])
      wrapper.unmount()
    })

    it('读失败 = 无此分组,不弹错也不影响项目列表', async () => {
      vi.mocked(listRecentVisits).mockRejectedValue(new Error('boom'))
      const { wrapper } = await mountSwitcher()
      await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
      await flushPromises()
      expect(wrapper.find('[data-testid="project-switcher-group-recent"]').exists()).toBe(false)
      expect(wrapper.findAll('.switcher-group-label').map((node) => node.text())).toEqual([
        '公共项目', '我的私有空间', '协作项目',
      ])
      wrapper.unmount()
    })
  })

  it('每次打开下拉都会刷新项目列表', async () => {
    const { wrapper } = await mountSwitcher()
    expect(listMemberProjects).toHaveBeenCalledTimes(1)
    await wrapper.find('[data-testid="project-switcher-trigger"]').trigger('click')
    await flushPromises()
    expect(listMemberProjects).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('「默认」徽标跟着每次打开取到的列表走(别处切了默认空间,重开即见新默认)', async () => {
    const space = (id: number, name: string, isDefault: boolean) =>
      ({ id, name, kind: 'private', isDefault, status: 'active' })
    vi.mocked(listMemberProjects).mockResolvedValue(
      [space(18, '空间甲', true), space(19, '空间乙', false)] as never)
    const { wrapper } = await mountSwitcher()
    const trigger = wrapper.find('[data-testid="project-switcher-trigger"]')
    await trigger.trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').text()).toContain('默认')
    expect(wrapper.find('[data-testid="project-switcher-option-19"]').text()).not.toContain('默认')
    // 关闭;在项目页把空间乙设为默认;重开 → 重新取列表,徽标换到空间乙
    await trigger.trigger('click')
    vi.mocked(listMemberProjects).mockResolvedValue(
      [space(18, '空间甲', false), space(19, '空间乙', true)] as never)
    await trigger.trigger('click')
    await flushPromises()
    expect(listMemberProjects).toHaveBeenCalledTimes(3)
    expect(wrapper.find('[data-testid="project-switcher-option-18"]').text()).not.toContain('默认')
    expect(wrapper.find('[data-testid="project-switcher-option-19"]').text()).toContain('默认')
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

  it('项目 → 全局页:延续最近项目(名字仍显示、选项标当前、☆ 可用);进工作台(release)后显示「工作台」、☆ 禁用', async () => {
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
    expect(home.wrapper.get('[data-testid="project-switcher-trigger"]').text()).toContain('工作台')
    expect(home.wrapper.get('[data-testid="project-switcher-trigger"]').text()).not.toContain('选择项目')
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

  // ── 工作台是下拉里的一个去处(2026-12-22 调整;台账 §3.142)────────────
  describe('工作台行与标签', () => {
    it('在工作台上:标签是「工作台」(title 同),不出类型徽标、不是无主的「选择项目」', async () => {
      const { wrapper } = await mountSwitcher('/home')
      const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
      expect(trigger.text()).toContain('工作台')
      expect(trigger.text()).not.toContain('选择项目')
      expect(trigger.attributes('title')).toBe('工作台')
      expect(trigger.find('.switcher-kind').exists()).toBe(false)
      wrapper.unmount()
    })

    it('不在工作台、也没有当前项目(刚登录就进全局页)仍是「选择项目」', async () => {
      const { wrapper } = await mountSwitcher('/services')
      const trigger = wrapper.get('[data-testid="project-switcher-trigger"]')
      expect(trigger.text()).toContain('选择项目')
      expect(trigger.text()).not.toContain('工作台')
      wrapper.unmount()
    })

    it('下拉第一行是「工作台」:在项目页点它回工作台并关下拉;项目列表加载失败时它也在', async () => {
      vi.mocked(listMemberProjects).mockRejectedValue(new Error('boom'))
      vi.mocked(listRecentVisits).mockRejectedValue(new Error('boom'))
      const { wrapper, router } = await mountSwitcher('/projects/18/scenarios')
      await wrapper.get('[data-testid="project-switcher-trigger"]').trigger('click')
      await flushPromises()
      expect(wrapper.text()).toContain('项目加载失败')      // 失败态只影响项目列表
      const home = wrapper.get('[data-testid="project-switcher-home"]')
      expect(home.text()).toContain('工作台')
      expect(home.classes()).not.toContain('selected')
      expect(home.find('.option-check').exists()).toBe(false)
      await home.trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path).toBe('/home')
      expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('在工作台上打开下拉:那一行标选中带 ✓,项目行都不标当前;再点只关下拉、不重复导航', async () => {
      const { wrapper, router } = await mountSwitcher('/home')
      await wrapper.get('[data-testid="project-switcher-trigger"]').trigger('click')
      await flushPromises()
      const home = wrapper.get('[data-testid="project-switcher-home"]')
      expect(home.classes()).toContain('selected')
      expect(home.find('.option-check').exists()).toBe(true)
      expect(wrapper.findAll('.switcher-option.selected')).toHaveLength(0)
      expect(wrapper.findAll('.option-check')).toHaveLength(1)
      const push = vi.spyOn(router, 'push')
      await home.trigger('click')
      await flushPromises()
      expect(push).not.toHaveBeenCalled()
      expect(wrapper.find('[data-testid="project-switcher-menu"]').exists()).toBe(false)
      wrapper.unmount()
    })

    it('「工作台」行排在检索框之前、不随检索过滤:搜不到项目时它仍在', async () => {
      const { wrapper } = await mountSwitcher('/projects/18/scenarios')
      await wrapper.get('[data-testid="project-switcher-trigger"]').trigger('click')
      await wrapper.get('[data-testid="project-switcher-search"]').setValue('不存在')
      expect(wrapper.get('[data-testid="project-switcher-search-empty"]').text()).toBe('无匹配项目')
      expect(wrapper.get('[data-testid="project-switcher-home"]').text()).toContain('工作台')
      // 次序:工作台行 → 检索框
      const menu = wrapper.get('[data-testid="project-switcher-menu"]').element
      const homeIdx = Array.from(menu.querySelectorAll('*')).indexOf(wrapper.get('[data-testid="project-switcher-home"]').element)
      const searchIdx = Array.from(menu.querySelectorAll('*')).indexOf(wrapper.get('[data-testid="project-switcher-search"]').element)
      expect(homeIdx).toBeLessThan(searchIdx)
      wrapper.unmount()
    })
  })

  it('☆ 与切换器同组:钉当前项目立即写入标签区,再点取消', async () => {
    const { wrapper } = await mountSwitcher('/projects/18/scenarios')
    const star = wrapper.get('[data-testid="project-pin-star"]')
    expect(star.attributes('aria-pressed')).toBe('false')
    await star.trigger('click')
    await flushPromises()
    expect(usePinnedProjects().ids.value).toEqual([18])
    expect(star.attributes('aria-pressed')).toBe('true')
    // 钉住的项目跟着账号走:立即落在当前登录账号(alice)自己的本地镜像里
    // (首帧用),服务端那一份由 usePinnedProjects 的用例钉
    expect(JSON.parse(localStorage.getItem('chrome.pinned-projects:v1:alice')!)).toEqual([18])
    await star.trigger('click')
    await flushPromises()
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
    // 命中「默认空间/备用空间」:仅私有空间组,顺序仍是公共→私有→协作的投影
    expect(wrapper.findAll('.switcher-group-label').map((n) => n.text())).toEqual(['我的私有空间'])
    expect(wrapper.findAll('.switcher-option').length).toBe(2)
    await search.setValue('')
    expect(wrapper.findAll('.switcher-group-label').map((n) => n.text())).toEqual([
      '公共项目', '我的私有空间', '协作项目',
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
