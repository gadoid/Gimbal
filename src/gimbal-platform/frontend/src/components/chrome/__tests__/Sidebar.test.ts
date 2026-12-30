import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import Sidebar from '@/components/chrome/Sidebar.vue'
import * as projectsApi from '@/api/projects'
import * as executionsApi from '@/api/executions'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import type { ProjectContext } from '@/api/projects'
import type { Router } from 'vue-router'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  listProjects: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn(),
  // 身份区统计格的计数源;默认软失败 → 格子显示 —(需要的用例各自设值)
  getProject: vi.fn().mockRejectedValue(new Error('统计软失败(测试默认)')),
}))
// 身份区统计格的执行两格来源(7 天摘要);同上默认软失败
vi.mock('@/api/executions', () => ({
  getExecutionsSummary: vi.fn().mockRejectedValue(new Error('执行摘要软失败(测试默认)')),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/services', component: { template: '<div/>' } },
      { path: '/services/:name', component: { template: '<div/>' } },
      { path: '/adaptations', component: { template: '<div/>' } },
      { path: '/integrations', component: { template: '<div/>' } },
      { path: '/run', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
      { path: '/analytics', component: { template: '<div/>' } },
      { path: '/service-admin', component: { template: '<div/>' } },
      { path: '/admin/users', component: { template: '<div/>' } },
      { path: '/admin/authz', component: { template: '<div/>' } },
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
    // 每用户恰一个默认私有空间(§4):private 夹具即默认空间(身份区徽章消费)
    isDefault: kind === 'private',
    status: 'active',
    capabilities: caps,
    effectivePermissions: {},
    configuration: {},
  } as unknown as ProjectContext
}

async function mountSidebar(
  opts: { isAdmin?: boolean; path?: string; project?: ProjectContext; router?: Router } = {},
) {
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

  const router = opts.router ?? makeRouter()
  await router.push(opts.path ?? '/home')
  await router.isReady()
  const wrapper = mount(Sidebar, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('Sidebar — 项目/全局两分组', () => {
  beforeEach(() => {
    // 最近项目的本标签页记忆(sessionStorage):用例间清零
    sessionStorage.clear()
    setActivePinia(createPinia())
  })
  afterEach(() => vi.clearAllMocks())

  it('侧栏只显示分析与全局功能,不再显示项目列表、工作台或个人资产入口', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    // 分析组(V1.2 §1;原「观测 / 记录」)常驻:执行记录 + 集成列表可用,数据分析灰占位
    // (字段来源分析 disabled 渲染为 span,不在 a.nav-item 之列);授权看板
    // (授权体系第 3 期)紧随用户管理 —— 同一能力门 users.manage
    expect(hrefs).toEqual([
      '/executions', '/integrations', '/analytics',
      '/services', '/adaptations', '/run', '/service-admin', '/admin/users',
      '/admin/authz',
    ])
    // brand(platform)已归属贯通顶栏:侧栏不再出现 brand 与回工作台入口
    expect(wrapper.find('[data-testid="sb-brand"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('platform')
    expect(hrefs).not.toContain('/home')
    expect(hrefs).not.toContain('/projects')
    expect(hrefs).not.toContain('/scenarios/mine')
    expect(hrefs).not.toContain('/suites')
    expect(hrefs).not.toContain('/auths')
    expect(hrefs).not.toContain('/exec-configs')
    expect(wrapper.find('[data-testid="theme-toggle"]').exists()).toBe(false)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['分析', '全局'])
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('无能力用户看不到平台治理入口', async () => {
    const wrapper = await mountSidebar()
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).not.toContain('/service-admin')
    expect(hrefs).not.toContain('/admin/users')
    expect(hrefs).not.toContain('/admin/authz')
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
      '/projects/18/exec-configs',
      '/projects/18/integrations',
      '/projects/18/settings',
    ]))
    // 账户组合并入执行配置中心(改造计划 S06):不再单列入口,中心那一条按页面稿 §2 改称
    expect(hrefs).not.toContain('/projects/18/account-combos')
    expect(wrapper.find('a[href="/projects/18/exec-configs"]').text()).toContain('执行配置中心')
    expect(hrefs).not.toContain('/projects')
    expect(hrefs).not.toContain('/projects/18/access')
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '分析', '全局'])
    // 分析组项目态带 ?projectId= 范围(V1.2 §2)
    expect(hrefs).toEqual(expect.arrayContaining([
      '/executions?projectId=18', '/integrations?projectId=18',
    ]))
    expect(wrapper.find('[data-testid="sb-project-scenarios"].active').exists()).toBe(true)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('项目 → 全局页:项目视角延续 —— 身份区与项目组保留、被点的全局项高亮;进工作台才退出', async () => {
    const router = makeRouter()
    const wrapper = await mountSidebar({
      path: '/projects/18/scenarios',
      project: context('private'),
      router,
    })
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)

    // 跳到全局页(ProjectLayout 卸载触发 leave:只解绑,store 保留最近项目)
    useProjectStore().leave()
    await router.push('/services')
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '分析', '全局'])
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).toEqual(expect.arrayContaining(['/projects/18/scenarios', '/services', '/run']))
    // 项目模块不再高亮,被点的全局项高亮;项目菜单仍可返回
    expect(wrapper.find('[data-testid="sb-project-scenarios"].active').exists()).toBe(false)
    expect(wrapper.find('a.nav-item[href="/services"].active').exists()).toBe(true)

    // 全局页的子页同样延续
    await router.push('/services/checkout')
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
    expect(wrapper.find('a.nav-item[href="/services"].active').exists()).toBe(true)

    // 回工作台 = 退出项目视角(App 的路由 watch 调 release;本测试无 App,显式调用)
    useProjectStore().release()
    await router.push('/home')
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)
    const homeHrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(homeHrefs).not.toContain('/projects/18/scenarios')
    expect(homeHrefs).toEqual(expect.arrayContaining(['/services', '/run']))
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['分析', '全局'])
    wrapper.unmount()
  })

  it('粘滞的全局页 → 回同一项目:日历不闪现,在途出中性骨架,就绪后原位换回', async () => {
    const router = makeRouter()
    const wrapper = await mountSidebar({
      path: '/projects/18/scenarios',
      project: context('private'),
      router,
    })
    useProjectStore().leave()
    await router.push('/services')
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)

    // 回项目 18,enter() 尚未落地:日历本就没显示 → 宽限不触发、不闪日历;
    // 直接中性骨架(/projects/ 路径要求 layoutBound,不闪旧缓存)
    await router.push('/projects/18/suites')
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="prj-detail-name"]').exists()).toBe(false)

    // enter() 落地 → 真实项目,场景集高亮
    useProjectStore().enter(18)
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间')
    expect(wrapper.find('[data-testid="sb-project-suites"].active').exists()).toBe(true)
    wrapper.unmount()
  })

  it('全局页上恢复最近项目(刷新后 resume):在途出同几何骨架,就绪后换项目组', async () => {
    vi.useFakeTimers()
    try {
      const router = makeRouter()
      const wrapper = await mountSidebar({ path: '/services', router })
      expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)

      sessionStorage.setItem('chrome.last-project:v1', '18')
      let resolveCtx!: (ctx: ProjectContext) => void
      vi.mocked(projectsApi.getProjectContext).mockReturnValue(
        new Promise<ProjectContext>((resolve) => { resolveCtx = resolve }),
      )
      const store = useProjectStore()
      store.resume()
      await flushPromises()
      expect(store.resuming).toBe(18)
      // 日历已在显示时才开始恢复(悬挂续拉 / 带 ?projectId= 的深链):同「离开无项目态」
      // 的 120ms 宽限 —— 先保持日历,不瞬闪骨架;刷新场景恢复先于首屏渲染,不经此宽限
      await vi.advanceTimersByTimeAsync(130)
      await flushPromises()
      expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="prj-detail-name"]').exists()).toBe(false)

      resolveCtx(context('private'))
      await flushPromises()
      expect(store.resuming).toBeNull()
      expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)
      expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间')
      expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '分析', '全局'])
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })

  it('全局页上恢复失败(网络 / 5xx)回日历:不永远挂着骨架', async () => {
    const router = makeRouter()
    const wrapper = await mountSidebar({ path: '/services', router })
    sessionStorage.setItem('chrome.last-project:v1', '18')
    vi.mocked(projectsApi.getProjectContext).mockRejectedValue(new Error('boom'))
    const store = useProjectStore()
    store.resume()
    await flushPromises()
    expect(store.resuming).toBeNull()
    expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['分析', '全局'])
    wrapper.unmount()
  })

  it('工作台重进同一项目:enter 前不闪现旧缓存,120ms 宽限内保持日历不瞬闪骨架,超时才出骨架', async () => {
    vi.useFakeTimers()
    try {
      const router = makeRouter()
      const wrapper = await mountSidebar({
        path: '/projects/18/scenarios',
        project: context('private'),
        router,
      })
      // 离开项目回到工作台(App 调 release 退出项目视角;此处显式调用)
      useProjectStore().leave()
      useProjectStore().release()
      await router.push('/home')
      await flushPromises()
      expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)

      // 从工作台切回项目 18,但 enter() 尚未落地:不得闪旧缓存,120ms 内也不瞬闪骨架
      await router.push('/projects/18')
      await flushPromises()
      expect(wrapper.find('[data-testid="prj-detail-name"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(true)

      // 超过 120ms 仍在途 → 正常露出中性骨架
      await vi.advanceTimersByTimeAsync(130)
      await flushPromises()
      expect(wrapper.find('[data-testid="sb-calendar-block"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(true)

      // enter() 落地后一步换为真实项目
      vi.mocked(projectsApi.getProjectContext).mockResolvedValue(context('private'))
      useProjectStore().enter(18)
      await flushPromises()
      expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间')
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })

  it('路由项目切换时不闪现上一个项目模块;在途期渲染同几何占位(防抖:导航不跳)', async () => {
    const wrapper = await mountSidebar({
      path: '/projects/19/scenarios',
      project: context('private'),
    })
    const hrefs = wrapper.findAll('a.nav-item').map((link) => link.attributes('href'))
    expect(hrefs).not.toContain('/projects/18/scenarios')
    // 在途:项目组出骨架(组标签 + 七模块行;+overview −监控指标 与旧几何同高),全局组紧随其后
    const skeleton = wrapper.get('[data-testid="sb-project-skeleton"]')
    expect(skeleton.text()).toBe('项目')
    expect(skeleton.element.children.length).toBe(8)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['项目', '分析', '全局'])
    // 身份区同门:新项目 context 未就绪 → 占位态(不含上一个项目的任何信息)
    const block = wrapper.get('[data-testid="sb-project-block"]')
    expect(block.classes()).toContain('is-placeholder')
    expect(block.attributes('aria-busy')).toBe('true')
    expect(wrapper.find('[data-testid="prj-detail-name"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="prj-avatar"]').text()).toBe('')
    expect(wrapper.get('[data-testid="sb-project-block"]').text()).not.toContain('默认空间')
    // 就绪后占位原位换成真实内容(骨架消失)
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue({ ...context('private'), id: 19 })
    useProjectStore().enter(19)
    await flushPromises()
    expect(wrapper.find('[data-testid="sb-project-skeleton"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间')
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

describe('Sidebar — 折叠', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    useSidebarCollapse().collapsed.value = false
  })
  afterEach(() => {
    useSidebarCollapse().collapsed.value = false
    localStorage.clear()
  })

  it('折叠后保留图标与组标签,偏好落 localStorage;文字只淡出不卸载(防抖)', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    await wrapper.find('[data-testid="sb-collapse"]').trigger('click')
    expect(wrapper.find('aside').classes()).toContain('w-[3.5rem]')
    // 折叠态 brand 同样不在侧栏(贯通顶栏承载)
    expect(wrapper.find('[data-testid="sb-brand"]').exists()).toBe(false)
    // 防抖:导航文字节点不卸载(行高不变),折叠 = 淡出 + 对辅助技术隐藏
    const texts = wrapper.findAll('.nav-text')
    expect(texts.length).toBeGreaterThan(0)
    for (const t of texts) {
      expect(t.classes()).toContain('opacity-0')
      expect(t.attributes('aria-hidden')).toBe('true')
    }
    // 组标签:同一定高行里左对齐正文淡出、居中小字淡入(字号切换不再引发布局变化)
    expect(wrapper.findAll('.group-label').map((label) => label.text())).toEqual(['分析', '全局'])
    expect(wrapper.findAll('.group-label-mini').map((label) => label.text())).toEqual(['分析', '全局'])
    expect(wrapper.get('.group-label').classes()).toContain('opacity-0')
    expect(wrapper.get('.group-label-mini').classes()).toContain('opacity-100')
    // 链接的可访问名由 aria-label 承担(文字已 aria-hidden)
    expect(wrapper.get('a.nav-item').attributes('aria-label')).toBe('执行记录')
    expect(localStorage.getItem('chrome.sidebar.collapsed:v1')).toBe('1')
    wrapper.unmount()
  })
  it('顶行整行即折叠钮:点击行任意位置完成折叠/展开;图标钉在图标轨中线只翻转(防抖)', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    // 展开态:顶行按钮整行宽(不局限小图标);图标居中钉在图标轨中线(与下方导航图标同列)
    const collapse = wrapper.get('[data-testid="sb-collapse"]')
    expect(collapse.element.tagName).toBe('BUTTON')
    expect(collapse.classes()).toContain('w-full')
    expect(collapse.classes()).toContain('justify-center')
    expect(collapse.classes()).not.toContain('justify-end')
    expect(collapse.attributes('aria-expanded')).toBe('true')
    expect(collapse.find('svg').classes()).not.toContain('rotate-180')
    // 导航行两态同一左内距:pl-2 + pl-3 + 16px 图标 → 图标中心恒 28px(轨中线);
    // 展开态右内距 pr-2;文字绝对定位锚在图标右侧,不参与行内分配
    // (否则折叠态吃掉余宽,图标贴左)
    const nav = wrapper.get('nav')
    expect(nav.classes()).toContain('pl-2')
    expect(nav.classes()).toContain('pr-2')
    const row = wrapper.get('a.nav-item .row')
    expect(row.classes()).toContain('pl-3')
    expect(row.find('.nav-icon').classes()).toEqual(expect.arrayContaining(['!h-4', '!w-4']))
    expect(row.get('.nav-text').classes()).toEqual(expect.arrayContaining(['absolute', 'left-9']))
    await collapse.trigger('click')
    // 折叠态:同一颗按钮换 testid,图标翻转 180°(不位移)
    const expand = wrapper.get('[data-testid="sb-expand"]')
    expect(expand.element.tagName).toBe('BUTTON')
    expect(expand.classes()).toContain('w-full')
    expect(expand.classes()).toContain('justify-center')
    expect(expand.attributes('aria-expanded')).toBe('false')
    expect(expand.find('svg').classes()).toContain('rotate-180')
    // 折叠态左内距不变、右内距归 0(scrollbar-gutter 让出的 0.5rem 还给行框 →
    // 高亮行框与组小字和图标同心);行不换内距、不靠 justify-center:图标位置与展开态逐像素相同
    expect(wrapper.get('nav').classes()).toContain('pl-2')
    expect(wrapper.get('nav').classes()).toContain('pr-0')
    const collapsedRow = wrapper.get('a.nav-item .row')
    expect(collapsedRow.classes()).toContain('pl-3')
    expect(collapsedRow.classes()).not.toContain('justify-center')
    expect(collapsedRow.get('.nav-text').classes()).toEqual(expect.arrayContaining(['absolute', 'left-9']))
    await expand.trigger('click')
    expect(wrapper.find('aside').classes()).toContain('w-[12.5rem]')
    wrapper.unmount()
  })
  it('用户区已迁入顶栏:两态都不再渲染身份徽章/铃铛/登出,导航轨通到底', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    const userArea = (w: typeof wrapper) =>
      ['user-badge-trigger', 'user-badge-profile', 'user-badge-logout', 'notification-bell']
        .filter((id) => w.find(`[data-testid="${id}"]`).exists())
    expect(userArea(wrapper)).toEqual([])
    expect(wrapper.text()).not.toContain('Alice')
    // aside 末子 = nav(底部账号区整个拿掉,不再是 border-t 页脚)
    expect(wrapper.get('aside').element.lastElementChild?.tagName).toBe('NAV')
    await wrapper.find('[data-testid="sb-collapse"]').trigger('click')
    expect(userArea(wrapper)).toEqual([])
    wrapper.unmount()
  })
})

describe('Sidebar — 项目身份区(项目页头卡的项目名/logo/统计项移入侧栏)', () => {
  const detail = (over: Record<string, unknown> = {}) => ({
    id: 18, name: '默认空间', kind: 'private', description: '', memberCount: 5, myRole: null,
    scenarioCount: 12, suiteCount: 4, taskCount: 3, ...over,
  })

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    useSidebarCollapse().collapsed.value = false
    // 每个用例从软失败默认起步,需要的再各自设值(clearAllMocks 不清实现)
    vi.mocked(projectsApi.getProject).mockRejectedValue(new Error('统计软失败'))
    vi.mocked(executionsApi.getExecutionsSummary).mockRejectedValue(new Error('执行摘要软失败'))
  })
  afterEach(() => {
    useSidebarCollapse().collapsed.value = false
    localStorage.clear()
  })

  it('无项目上下文不渲染身份区,也不拉统计', async () => {
    const wrapper = await mountSidebar({ isAdmin: true })
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(false)
    expect(projectsApi.getProject).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('身份区 = logo/名称/可见性徽章/默认空间/meta + 六格统计(详情统计面 + 7 天执行摘要)', async () => {
    vi.mocked(projectsApi.getProject).mockResolvedValue(detail() as never)
    vi.mocked(executionsApi.getExecutionsSummary).mockResolvedValue(
      { passRate: 0.956, todayExecutions: 8 } as never)
    const wrapper = await mountSidebar({ path: '/projects/18/scenarios', project: context('private') })

    expect(wrapper.get('[data-testid="prj-avatar"]').text()).toBe('默')
    expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间')
    expect(wrapper.get('[data-testid="prj-vis-badge"]').text()).toBe('私有空间')
    expect(wrapper.find('[data-testid="prj-default-badge"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="prj-status-badge"]').exists()).toBe(false) // active 不出状态徽章
    // 私有空间进入者即属主:摘要读 myRole / kind(授权体系切片 1g)
    expect(wrapper.get('[data-testid="prj-meta"]').text()).toBe('默认环境 未设置 · 属主(可写)')

    expect(wrapper.get('[data-testid="prj-stat-scenarios"]').text()).toBe('12')
    expect(wrapper.get('[data-testid="prj-stat-suites"]').text()).toBe('4')
    expect(wrapper.get('[data-testid="prj-stat-tasks"]').text()).toBe('3')
    expect(wrapper.get('[data-testid="prj-stat-members"]').text()).toBe('5')
    expect(wrapper.get('[data-testid="prj-stat-passrate"]').text()).toBe('96%')
    expect(wrapper.get('[data-testid="prj-stat-today"]').text()).toBe('8')
    expect(projectsApi.getProject).toHaveBeenCalledWith(18)
    expect(executionsApi.getExecutionsSummary).toHaveBeenCalledWith(7, 18)

    // 头卡「执行历史」按钮退役:侧栏不出它(全局「执行记录」已承载)
    expect(wrapper.findAll('a.nav-item').some((n) => n.text() === '执行历史')).toBe(false)
    expect(wrapper.findAll('button').some((b) => b.text() === '执行历史')).toBe(false)
    wrapper.unmount()
  })

  it('统计软失败:格子显示 —,不抛错也不进项目错误态', async () => {
    const wrapper = await mountSidebar({ path: '/projects/18/scenarios', project: context('private') })
    expect(wrapper.get('[data-testid="prj-stat-scenarios"]').text()).toBe('—')
    expect(wrapper.get('[data-testid="prj-stat-passrate"]').text()).toBe('—')
    expect(wrapper.get('[data-testid="prj-stat-today"]').text()).toBe('—')
    expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('默认空间') // 身份不受影响
    expect(useProjectStore().entryOf(18)?.state).toBe('ready')
    wrapper.unmount()
  })

  it('换项目:上一个项目在飞的统计响应按 id 丢弃(迟到写入零落地)', async () => {
    const router = makeRouter()
    let resolveA!: (v: projectsApi.ProjectOut) => void
    vi.mocked(projectsApi.getProject).mockImplementationOnce(
      () => new Promise<projectsApi.ProjectOut>((res) => { resolveA = res }))
    const wrapper = await mountSidebar({ path: '/projects/18/scenarios', project: context('private'), router })
    // 在途:格子是骨架条(不是「—」= 不可用),与就绪后的值区分开
    const inFlight = wrapper.get('[data-testid="prj-stat-scenarios"]')
    expect(inFlight.text()).toBe('')
    expect(inFlight.find('.skeleton').exists()).toBe(true)

    // 切到项目 19:context 就绪 → 重拉,19 的计数先落
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(
      { ...context('normal'), id: 19, name: 'B 项目' })
    vi.mocked(projectsApi.getProject).mockResolvedValue(detail({ id: 19, name: 'B 项目', kind: 'normal', scenarioCount: 2 }) as never)
    await router.push('/projects/19/scenarios')
    useProjectStore().enter(19)
    await flushPromises()
    expect(wrapper.get('[data-testid="prj-detail-name"]').text()).toBe('B 项目')
    expect(wrapper.get('[data-testid="prj-stat-scenarios"]').text()).toBe('2')

    // 18 的迟到响应到达:不得覆盖 19 的格子
    resolveA(detail({ scenarioCount: 99 }) as never)
    await flushPromises()
    expect(wrapper.get('[data-testid="prj-stat-scenarios"]').text()).toBe('2')
    wrapper.unmount()
  })

  it('分析组:项目态入口带 ?projectId= 范围;数据分析灰占位承接原「监控指标」', async () => {
    const router = makeRouter()
    const wrapper = await mountSidebar({ path: '/projects/18/scenarios', project: context('private'), router })
    const items = wrapper.findAll('a.nav-item')
    // 执行记录 / 集成列表:项目范围显式进 URL(V1.2 §2;点击 = 当前项目范围)
    expect(items.find((n) => n.attributes('data-testid') === 'sb-observe-executions')?.attributes('href')).toBe('/executions?projectId=18')
    expect(items.find((n) => n.attributes('data-testid') === 'sb-observe-integrations')?.attributes('href')).toBe('/integrations?projectId=18')
    // 数据分析 = 原项目「监控指标」的承接位:置灰可点,同样带 projectId
    const analytics = items.find((n) => n.text().includes('数据分析'))
    expect(analytics?.attributes('href')).toBe('/analytics?projectId=18')
    expect(analytics?.classes()).toContain('opacity-[.42]') // 未实现:置灰但可点进去看说明
    // 分析组紧跟项目组(项目设置之后);全局组不再重复这些入口
    const hrefs = items.map((n) => n.attributes('href'))
    expect(hrefs.indexOf('/executions?projectId=18')).toBeGreaterThan(hrefs.indexOf('/projects/18/settings'))
    expect(hrefs).not.toContain('/executions')
    expect(hrefs).not.toContain('/integrations')

    // 进入 ?projectId=18 的 analytics:分析组「数据分析」高亮
    await router.push('/analytics?projectId=18')
    await flushPromises()
    const analyticsNow = wrapper.findAll('a.nav-item').find((n) => n.text().includes('数据分析'))
    expect(analyticsNow!.classes()).toContain('active')
    wrapper.unmount()
  })

  it('折叠态只显示 logo(title 提示项目名):身份文字淡出、统计格收为 0 高 —— 节点不卸载,导航不跳(防抖)', async () => {
    vi.mocked(projectsApi.getProject).mockResolvedValue(detail() as never)
    const wrapper = await mountSidebar({ path: '/projects/18/scenarios', project: context('private') })
    // 展开态 avatar 32px,文字列吃满余宽
    expect(wrapper.get('[data-testid="prj-avatar"]').classes()).toEqual(expect.arrayContaining(['h-8', 'w-8']))
    expect(wrapper.get('[data-testid="prj-detail-name"]').element.parentElement!.classList.contains('flex-1')).toBe(true)
    await wrapper.find('[data-testid="sb-collapse"]').trigger('click')
    expect(wrapper.find('[data-testid="sb-project-block"]').exists()).toBe(true)
    // 折叠态 avatar 缩档 32 → 20(不压过 16px 导航图标):本体缩、轨槽恒 32 宽
    // 钉在行首 → 中心恒在轨中线(与导航图标同列);行几何两态同一(轨槽不位移)
    const avatar = wrapper.get('[data-testid="prj-avatar"]')
    expect(avatar.text()).toBe('默')
    expect(avatar.attributes('title')).toBe('默认空间')
    expect(avatar.classes()).toEqual(expect.arrayContaining(['h-5', 'w-5']))
    expect(avatar.classes()).not.toContain('h-8')
    const slot = avatar.element.parentElement!
    expect(slot.classList.contains('w-8')).toBe(true)
    const identityRow = slot.parentElement!
    expect(identityRow.classList.contains('gap-2.5')).toBe(true)
    expect(identityRow.classList.contains('overflow-hidden')).toBe(true)
    // 文字列(名称 / 徽章 / meta)仍在 DOM:opacity 0 + aria-hidden,行高不变;仍吃余宽(折叠余宽 0)
    const textCol = wrapper.get('[data-testid="prj-detail-name"]').element.parentElement!
    expect(textCol.classList.contains('opacity-0')).toBe(true)
    expect(textCol.classList.contains('flex-1')).toBe(true)
    expect(textCol.getAttribute('aria-hidden')).toBe('true')
    expect(wrapper.find('[data-testid="prj-vis-badge"]').exists()).toBe(true)
    // 统计格:grid-template-rows 0fr(高度随宽度同步收拢)+ aria-hidden
    const statsWrap = wrapper.get('[data-testid="prj-stats"]').element.parentElement!.parentElement!
    expect(statsWrap.classList.contains('grid-rows-[0fr]')).toBe(true)
    expect(statsWrap.getAttribute('aria-hidden')).toBe('true')
    // 徽章行不换行、名称 / meta 单行截断:宽度过渡中行高恒定
    expect(wrapper.get('[data-testid="prj-vis-badge"]').element.parentElement!.classList.contains('flex-nowrap')).toBe(true)
    wrapper.unmount()
  })
  it('public 无默认环境能力 → meta 不出默认环境;归档项目出状态徽章', async () => {
    vi.mocked(projectsApi.getProject).mockResolvedValue(
      detail({ id: 1, name: '公共', kind: 'public', memberCount: 0 }) as never)
    const pub = await mountSidebar({ path: '/projects/1/scenarios', project: { ...context('public'), id: 1 } })
    expect(pub.get('[data-testid="prj-vis-badge"]').text()).toBe('全员可见')
    expect(pub.get('[data-testid="prj-meta"]').text()).toBe('只读')
    expect(pub.get('[data-testid="prj-meta"]').text()).not.toContain('默认环境')
    expect(pub.find('[data-testid="prj-default-badge"]').exists()).toBe(false)
    pub.unmount()

    const archived = await mountSidebar({
      path: '/projects/18/scenarios',
      project: { ...context('normal'), id: 18, name: '团队项目', status: 'archived' },
    })
    expect(archived.get('[data-testid="prj-detail-name"]').text()).toBe('团队项目')
    expect(archived.get('[data-testid="prj-status-badge"]').text()).toBe('已归档(只读)')
    archived.unmount()
  })

  it('文案②:权限摘要按空间语义取名 —— 私有空间属主显示「属主(可写)」,协作项目角色文案不变', async () => {
    // 私有空间属主(不落成员行,myRole = null;表 C:read / update / delete /
    // execute / content.*)—— 此前落到 content.write 分支被叫成「开发者(可写)」
    const owner = await mountSidebar({
      path: '/projects/18/scenarios',
      project: {
        ...context('private'),
        effectivePermissions: {
          'project.read': true, 'project.update': true, 'project.delete': true,
          'execute': true, 'content.create': true, 'content.write': true,
        },
      },
    })
    expect(owner.get('[data-testid="prj-vis-badge"]').text()).toBe('私有空间')
    expect(owner.get('[data-testid="prj-meta"]').text()).toBe('默认环境 未设置 · 属主(可写)')
    expect(owner.get('[data-testid="prj-meta"]').text()).not.toContain('开发者')
    owner.unmount()

    // 协作项目的开发者(角色文案读 myRole):文案不变
    const member = await mountSidebar({
      path: '/projects/7/scenarios',
      project: {
        ...context('normal'), id: 7, name: '团队项目', myRole: 'member',
        effectivePermissions: {
          'project.read': true, 'execute': true, 'content.create': true, 'content.write': true,
        },
      },
    })
    expect(member.get('[data-testid="prj-meta"]').text()).toContain('开发者(可写)')
    member.unmount()
  })
})
