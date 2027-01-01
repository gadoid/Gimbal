/**
 * ProjectMembersPanel — A 级批次(2026-11-18)补齐:负责资产计数列 +
 * 权限清单 CSV 导出(papaparse unparse + downloadFile,全量成员口径)。
 * 角色行内改成员已有覆盖在 views/__tests__/Projects.test.ts
 * (prj-tab-members)与 ProjectTokensPanel.test.ts,不重复。
 * 管理动作的守门(授权体系切片 1g):成员列表页签对全体成员开放
 * (member.read),添加 / 改角色 / 移除由父级按 member.manage 传入 canManage。
 * 行能力位(授权体系切片 2a):canManage 只决定出不出管理控件 —— 某一行能
 * 不能动读那一行自己的 capabilities / grantableRoles / blockedReason(后端
 * 按表 D 求值下发),缺位一律只读;面板头另有「退出项目」(D9)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectMembersPanel from '@/components/project/ProjectMembersPanel.vue'
import { useAuthStore } from '@/stores/auth'
import * as projectsApi from '@/api/projects'
import * as confirmModule from '@/utils/confirmAction'
import { toast } from '@/utils/toast'
import { downloadFile } from '@/utils/download'

vi.mock('@/api/handoff', () => ({
  getRoster: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/utils/download', () => ({
  downloadFile: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(false),
  promptAction: vi.fn(),
}))

const proj: projectsApi.ProjectOut = {
  id: 3, name: 'P3', kind: 'normal', description: '', memberCount: 2,
  myRole: 'admin', behaviors: { 'member.read': true, 'member.manage': true },
}

/** 行能力位夹具(授权体系切片 2a):后端按表 D 求值随成员行下发。这里的
 *  viewer 是不在列表里的另一名项目管理员 —— 列表里的两行都改得动、移得动;
 *  leave 只在本人的行上为真,所以两行都是 false。 */
const MANAGEABLE = {
  capabilities: { changeRole: true, remove: true, leave: false },
  grantableRoles: ['admin', 'member', 'user'] as projectsApi.ProjectRole[],
  blockedReason: null,
}

const members: projectsApi.ProjectMember[] = [
  { userId: 1, username: 'alice', displayName: 'Alice', role: 'admin',
    addedAt: '2026-11-01T10:00:00Z', scenarioCount: 5, suiteCount: 2, ...MANAGEABLE },
  { userId: 2, username: 'bob', displayName: 'Bob', role: 'member',
    addedAt: '2026-11-02T10:00:00Z', scenarioCount: 0, suiteCount: 1, ...MANAGEABLE },
]

function mountPanel(canManage = false) {
  return mount(ProjectMembersPanel, {
    props: { projectId: proj.id, projectName: proj.name, canManage },
    // 批 0 起影响弹窗里有 RouterLink(换绑深链):无路由挂载下用桩,
    // 桩渲染 <a :to>(断言按 attributes('href') / getAttribute 读取)
    global: {
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot/></a>' } },
    },
  })
}

/** 带路由的挂载:退出成功后要回项目列表。 */
async function mountOnProject(canManage = false) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/projects/:id', component: { template: '<div/>' } },
             { path: '/projects', component: { template: '<div/>' } }],
  })
  await router.push('/projects/3')
  await router.isReady()
  const w = mount(ProjectMembersPanel, {
    props: { projectId: proj.id, projectName: proj.name, canManage },
    global: { plugins: [router] },
  })
  await flushPromises()
  return { w, router }
}

function login(id: number) {
  const auth = useAuthStore()
  auth.currentUser = { id, username: `u${id}`, display_name: `U${id}`, role: 'user' } as never
}

/** 行夹具(授权体系切片 2a + 动线评审高#2 共用):viewer 是不在列表里的
 *  另一名项目管理员,这一行改得动、移得动。 */
const row = (over: Partial<projectsApi.ProjectMember> = {}): projectsApi.ProjectMember => ({
  userId: 7, username: 'carl', displayName: 'Carl', role: 'member',
  capabilities: { changeRole: true, remove: true, leave: false },
  grantableRoles: ['admin', 'member', 'user'], blockedReason: null, ...over,
})

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(projectsApi, 'listMembers').mockResolvedValue(
    structuredClone(members))
})

describe('ProjectMembersPanel — 资产计数 + CSV 导出(A 级批次)', () => {
  it('成员行带场景/场景集计数列(端点新字段直渲染)', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-mem-scen-1"]').text()).toBe('5')
    expect(w.find('[data-testid="prj-mem-suite-1"]').text()).toBe('2')
    expect(w.find('[data-testid="prj-mem-scen-2"]').text()).toBe('0')
    expect(w.find('[data-testid="prj-mem-suite-2"]').text()).toBe('1')
    w.unmount()
  })

  it('导出 CSV:全量成员(不受前端筛选影响)+ BOM + 中文表头', async () => {
    const w = mountPanel()
    await flushPromises()
    // 前端筛掉 bob(浏览态)—— 清单仍是台账口径(2 行)
    await w.find('[data-testid="prj-mem-q"]').setValue('alice')
    await flushPromises()
    expect(w.findAll('[data-testid^="prj-member-"]').length).toBe(1)

    await w.find('[data-testid="prj-mem-export"]').trigger('click')
    expect(downloadFile).toHaveBeenCalledTimes(1)
    const [filename, content, mime] = vi.mocked(downloadFile).mock.calls[0]!
    expect(filename).toContain('项目成员权限清单-P3-')
    expect(filename.endsWith('.csv')).toBe(true)
    expect(mime).toContain('text/csv')
    expect(content.startsWith('\uFEFF')).toBe(true)      // BOM:Excel 中文不乱码
    expect(content).toContain('姓名,用户名,项目角色,场景数,场景集数,加入时间')
    expect(content).toContain('Alice,alice,项目管理员,5,2,')
    expect(content).toContain('Bob,bob,开发者,0,1,')      // 全量:被筛掉的也在
    w.unmount()
  })

  it('CSV 公式注入防护:= + - @ 开头的姓名/用户名前缀单引号', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([
      { ...members[0]!, displayName: '=HYPERLINK("x")', username: 'alice' },
      { ...members[1]!, displayName: '+SUM(1,1)', username: '-dash' },
    ] as never)
    const w = mountPanel()
    await flushPromises()
    await w.find('[data-testid="prj-mem-export"]').trigger('click')
    const content = vi.mocked(downloadFile).mock.calls[0]![1]
    // 前缀单引号存在(papaparse 对含引号/逗号单元格再包一层 CSV 引号)
    expect(content).toContain("'=HYPERLINK")
    expect(content).toContain("'+SUM(1,1)")
    expect(content).toContain("'-dash")
    // 普通值不加前缀
    expect(content).toContain(',alice,')
    w.unmount()
  })

  it('无成员时不渲染导出按钮', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([])
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-mem-export"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('ProjectMembersPanel — 管理动作按 member.manage 守门(授权体系切片 1g)', () => {
  it('管不了成员的(canManage 缺省):只读列表 —— 列表与导出都在,无添加 / 改角色 / 移除', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.findAll('[data-testid^="prj-member-"]').length).toBe(2)
    expect(w.find('[data-testid="prj-role-badge-1"]').text()).toBe('项目管理员')
    expect(w.find('[data-testid="prj-mem-export"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-add-open"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-role-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-rm-1"]').exists()).toBe(false)
    w.unmount()
  })

  it('项目管理员(canManage):添加 / 行内改角色 / 移除都在', async () => {
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-add-open"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-role-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-rm-2"]').exists()).toBe(true)
    w.unmount()
  })
})

// ── 私有空间与协作项目补全 · 切片 3 ───────────────────────────────
describe('ProjectMembersPanel — 待处理的加入申请(私有空间与协作项目补全 · 切片 3)', () => {
  /** 待处理的申请行(授权体系切片 2b ③ 起带能力位:裁决清单里批准 / 驳回对
   *  项目管理员为真,撤回只属于申请人)。 */
  const pending = (over: Partial<projectsApi.ProjectJoinRequestWithApplicant> = {}) => ({
    id: 501, projectId: 3, projectName: 'P3', status: 'pending' as const, role: null,
    reason: '', createdAt: '2026-12-06T02:00:00Z', decidedAt: null,
    userId: 9, username: 'carol', displayName: 'Carol',
    capabilities: { approve: true, reject: true, withdraw: false }, ...over,
  })
  const decide = { id: 501, projectId: 3, projectName: 'P3', status: 'approved' as const,
    role: 'user' as const, reason: '', createdAt: null, decidedAt: null }

  beforeEach(() => {
    vi.spyOn(projectsApi, 'listProjectJoinRequests').mockResolvedValue([pending()])
    vi.spyOn(projectsApi, 'approveJoinRequest').mockResolvedValue(decide)
    vi.spyOn(projectsApi, 'rejectJoinRequest').mockResolvedValue({ ...decide, status: 'rejected' })
  })

  it('管得了成员的人看得到待处理清单;批准默认只读成员,成功后刷新成员与清单并通知父级', async () => {
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-join-count"]').text()).toBe('1')
    const row = w.find('[data-testid="prj-join-501"]')
    expect(row.text()).toContain('Carol')
    expect(row.text()).toContain('carol')
    expect((w.find('[data-testid="prj-join-role-501"]').element as HTMLSelectElement).value)
      .toBe('user')
    // 清空待处理:批准之后这一条应当消失
    vi.mocked(projectsApi.listProjectJoinRequests).mockResolvedValue([])
    await w.find('[data-testid="prj-join-approve-501"]').trigger('click')
    await flushPromises()
    expect(projectsApi.approveJoinRequest).toHaveBeenCalledWith(3, 501, 'user')
    expect(projectsApi.listMembers).toHaveBeenCalledTimes(2)
    expect(w.emitted('changed')?.length).toBe(1)
    expect(toast.success).toHaveBeenCalledWith('Carol 已加入项目')
    expect(w.find('[data-testid="prj-join-requests"]').exists()).toBe(false)
    w.unmount()
  })

  it('批准角色下拉:选「开发者」后批准带 role=member', async () => {
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-join-role-501"]').setValue('member')
    await w.find('[data-testid="prj-join-approve-501"]').trigger('click')
    await flushPromises()
    expect(projectsApi.approveJoinRequest).toHaveBeenCalledWith(3, 501, 'member')
    w.unmount()
  })

  it('驳回:输入理由后调驳回接口(带理由);取消则不调', async () => {
    vi.mocked(confirmModule.promptAction).mockResolvedValueOnce('  人满了  ')
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-join-reject-501"]').trigger('click')
    await flushPromises()
    expect(projectsApi.rejectJoinRequest).toHaveBeenCalledWith(3, 501, '人满了')
    expect(toast.success).toHaveBeenCalledWith('已驳回 Carol 的加入申请')
    vi.mocked(confirmModule.promptAction).mockResolvedValueOnce(null)
    await w.find('[data-testid="prj-join-reject-501"]').trigger('click')
    await flushPromises()
    expect(projectsApi.rejectJoinRequest).toHaveBeenCalledTimes(1)
    // 取消就是什么都没发生:不出错、这一条还在
    expect(w.find('[data-testid="prj-join-merr"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-501"]').exists()).toBe(true)
    w.unmount()
  })

  it('管理权限中途没了:待处理清单随之消失(不等人再进面板)', async () => {
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-join-requests"]').exists()).toBe(true)
    await w.setProps({ canManage: false })
    expect(w.find('[data-testid="prj-join-requests"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-501"]').exists()).toBe(false)
    w.unmount()
  })

  it('并发裁决的后到一方(409):后端文案内联显示,清单不动,不抛未处理异常', async () => {
    vi.mocked(projectsApi.approveJoinRequest).mockRejectedValue(
      new Error('申请当前状态 approved,只有待审批的申请可以这样处理'))
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-join-approve-501"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-join-merr"]').text())
      .toContain('只有待审批的申请可以这样处理')
    expect(w.find('[data-testid="prj-join-501"]').exists()).toBe(true)
    expect(w.emitted('changed')).toBeUndefined()
    w.unmount()
  })

  it('管不了成员的人:不出这一条,也不读清单接口', async () => {
    const read = vi.spyOn(projectsApi, 'listProjectJoinRequests')
    const w = mountPanel(false)
    await flushPromises()
    expect(w.find('[data-testid="prj-join-requests"]').exists()).toBe(false)
    expect(read).not.toHaveBeenCalled()
    w.unmount()
  })

  it('批准 / 驳回读行上的能力位(授权体系切片 2c):位缺失(旧后端)或为假的那一行不出对应动作', async () => {
    const bare: projectsApi.ProjectJoinRequestWithApplicant = pending()
    delete bare.capabilities
    vi.mocked(projectsApi.listProjectJoinRequests).mockResolvedValue([
      bare,
      pending({
        id: 502, userId: 10, username: 'dave', displayName: 'Dave',
        capabilities: { approve: false, reject: true, withdraw: false },
      }),
    ] as never)
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-join-count"]').text()).toBe('2')
    expect(w.find('[data-testid="prj-join-approve-501"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-role-501"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-reject-501"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-approve-502"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-role-502"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-join-reject-502"]').exists()).toBe(true)
    w.unmount()
  })

  it('清单读不到:按没有处理,成员表照常', async () => {
    vi.mocked(projectsApi.listProjectJoinRequests).mockRejectedValue(new Error('boom'))
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-join-requests"]').exists()).toBe(false)
    expect(w.findAll('[data-testid^="prj-member-"]').length).toBe(2)
    w.unmount()
  })
})

// ── 授权体系切片 2a:行能力位 + 自助退出 ────────────────────────────
describe('ProjectMembersPanel — 行能力位与退出项目(授权体系切片 2a)', () => {
  const LAST_WHY =
    '最后一名有效项目管理员,不能降级、移除或退出;请先指定另一名项目管理员'
  it('角色下拉只列后端下发的 grantableRoles', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([
      row({ grantableRoles: ['member', 'user'] })])
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-role-7"]').findAll('option').map((o) => o.text()))
      .toEqual(['开发者', '只读成员'])          // 可授角色里没有「项目管理员」
    w.unmount()
  })

  it('改角色成功后重拉列表:名额随角色变,能力位与可授角色以后端为准', async () => {
    vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue(row({ role: 'user' }) as never)
    const list = vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    // 高#2 起改角色先过影响预览 + 确认;getRoleImpact 未 mock 时走
    // catch 分支(不拦操作)
    vi.spyOn(projectsApi, 'getRoleImpact')
      .mockRejectedValue(new Error('preview unavailable'))
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-role-7"]').setValue('user')
    await flushPromises()
    expect(projectsApi.patchMember).toHaveBeenCalledWith(3, 7, 'user')
    expect(list).toHaveBeenCalledTimes(2)
    expect(toast.success).toHaveBeenCalledWith('Carl 已改为只读成员')
    expect(w.emitted('changed')?.length).toBe(1)
    w.unmount()
  })

  it('末位有效项目管理员那一行:不出下拉,移除置灰并写出后端的原因;点了也不调接口', async () => {
    vi.spyOn(projectsApi, 'removeMember')
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      role: 'admin',
      capabilities: { changeRole: false, remove: false, leave: false },
      grantableRoles: ['admin'], blockedReason: LAST_WHY })])
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-role-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-role-badge-7"]').text()).toBe('项目管理员')
    const rm = w.find('[data-testid="prj-rm-7"]')
    expect(rm.attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="prj-rm-why-7"]').text()).toBe(LAST_WHY)
    await rm.trigger('click')
    expect(projectsApi.removeMember).not.toHaveBeenCalled()
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()
    w.unmount()
  })

  it('能力位缺位一律只读:管得了成员,也不动没有位的行,也不替它编原因', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([
      { userId: 7, username: 'carl', displayName: 'Carl', role: 'member' }])
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-role-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-rm-7"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="prj-rm-why-7"]').exists()).toBe(false)
    w.unmount()
  })

  it('管不了成员的成员:没有管理控件,但本人那一行带退出入口', async () => {
    login(7)
    // 行上带管理位也不出控件:项目级入口(canManage)与行能力位都为真才出,
    // 后端对管不了成员的请求者本来就不会下发这两个位
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      capabilities: { changeRole: true, remove: true, leave: true } })])
    const w = mountPanel(false)
    await flushPromises()
    expect(w.find('[data-testid="prj-role-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-rm-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-rm-why-7"]').exists()).toBe(false)
    const leave = w.find('[data-testid="prj-leave"]')
    expect(leave.exists()).toBe(true)
    expect(leave.attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('退出项目:确认后调自助退出接口,回项目列表,重取「我所在的项目」', async () => {
    login(7)
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      capabilities: { changeRole: true, remove: true, leave: true } })])
    vi.spyOn(projectsApi, 'leaveProject').mockResolvedValue(undefined)
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const fetchMe = vi.spyOn(useAuthStore(), 'fetchMe')
      .mockResolvedValue({} as never)
    const { w, router } = await mountOnProject(true)
    expect(router.currentRoute.value.path).toBe('/projects/3')
    await w.find('[data-testid="prj-leave"]').trigger('click')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.leaveProject).toHaveBeenCalledWith(3)
    expect(toast.success).toHaveBeenCalledWith('已退出项目「P3」')
    expect(fetchMe).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/projects')
    w.unmount()
  })

  it('取消确认:不调接口,留在原处', async () => {
    login(7)
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      capabilities: { changeRole: true, remove: true, leave: true } })])
    vi.spyOn(projectsApi, 'leaveProject')
    const { w, router } = await mountOnProject(true)
    await w.find('[data-testid="prj-leave"]').trigger('click')     // 确认框默认取消
    await flushPromises()
    expect(projectsApi.leaveProject).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/projects/3')
    w.unmount()
  })

  it('末位有效项目管理员退不了:入口置灰,原因挂在按钮上,点了不出确认框', async () => {
    login(7)
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      role: 'admin',
      capabilities: { changeRole: false, remove: false, leave: false },
      grantableRoles: ['admin'], blockedReason: LAST_WHY })])
    vi.spyOn(projectsApi, 'leaveProject')
    const { w } = await mountOnProject(true)
    const leave = w.find('[data-testid="prj-leave"]')
    expect(leave.attributes('disabled')).toBeDefined()
    expect(leave.attributes('title')).toBe(LAST_WHY)
    await leave.trigger('click')
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()
    expect(projectsApi.leaveProject).not.toHaveBeenCalled()
    w.unmount()
  })

  it('退出被拒(状态在我看到之后变了):后端文案内联显示,列表重拉,留在当前页', async () => {
    login(7)
    const list = vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row({
      capabilities: { changeRole: true, remove: true, leave: true } })])
    vi.spyOn(projectsApi, 'leaveProject')
      .mockRejectedValue(new Error('最后一个项目管理员不能退出(项目不能无人可管)'))
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const { w, router } = await mountOnProject(true)
    await w.find('[data-testid="prj-leave"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-merr"]').text())
      .toContain('最后一个项目管理员不能退出')
    expect(list).toHaveBeenCalledTimes(2)
    expect(router.currentRoute.value.path).toBe('/projects/3')
    expect(toast.success).not.toHaveBeenCalled()
    w.unmount()
  })

  it('本人那一行没有 leave 位:退出入口置灰(缺位一律只读),不出确认框', async () => {
    login(7)
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([
      { userId: 7, username: 'carl', displayName: 'Carl', role: 'member' }])
    vi.spyOn(projectsApi, 'leaveProject')
    const { w } = await mountOnProject(true)
    const leave = w.find('[data-testid="prj-leave"]')
    expect(leave.exists()).toBe(true)
    expect(leave.attributes('disabled')).toBeDefined()
    await leave.trigger('click')
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()
    expect(projectsApi.leaveProject).not.toHaveBeenCalled()
    w.unmount()
  })

  it('成员表读不到:不出退出入口(不知道自己是不是成员)', async () => {
    login(7)
    vi.spyOn(projectsApi, 'listMembers').mockRejectedValue(new Error('boom'))
    const w = mountPanel(true)
    await flushPromises()
    expect(w.find('[data-testid="prj-mem-error"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-leave"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('ProjectMembersPanel — 角色调整影响预览(动线评审高#2)', () => {
  /** viewer 是项目 admin,目标是另一名 admin carl:carl 是两张项目令牌的
   *  负责人、一条 idle 订阅的持有人 —— 改角色 / 移除前先看影响再确认。 */
  const impact = {
    userId: 7, tokenEffect: 'holder_ineligible',
    subscriptionEffect: 'paused',
    tokens: [
      { id: 11, name: 'ci-1', kind: 'project' },
      { id: 12, name: 'ci-2', kind: 'project' },
    ],
    subscriptions: [21],
  } satisfies projectsApi.RoleImpact

  it('改角色先弹影响预览:点名负责的令牌与将暂停的订阅;确认才调改接口', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact').mockResolvedValue(structuredClone(impact))
    vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue(row({ role: 'user' }) as never)
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-role-7"]').setValue('user')
    await flushPromises()
    expect(projectsApi.getRoleImpact).toHaveBeenCalledWith(3, 7, 'change_role', 'user')
    // 批 0 起有令牌受影响走自绘弹窗:点名 + 换绑深链(不再事后靠通知补救)
    const dlg = document.body.querySelector('[data-testid="prj-mem-impact"]')
    expect(dlg?.textContent).toContain('ci-1')
    expect(dlg?.textContent).toContain('ci-2')
    expect(dlg?.textContent).toContain('1 条订阅将被暂停')
    ;(document.body.querySelector('[data-testid="prj-mem-impact-confirm"]') as HTMLButtonElement).click()
    await flushPromises()
    expect(projectsApi.patchMember).toHaveBeenCalledWith(3, 7, 'user')
    w.unmount()
    document.body.innerHTML = ''
  })

  it('预览无影响(空清单):确认文案不带影响段,照常提交', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact').mockResolvedValue({
      userId: 7, tokens: [], subscriptions: [],
      tokenEffect: 'holder_ineligible', subscriptionEffect: 'paused',
    })
    vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue(row({ role: 'user' }) as never)
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-role-7"]').setValue('user')
    await flushPromises()
    const msg = vi.mocked(confirmModule.confirmAction).mock.calls[0]![0]
    expect(msg).not.toContain('令牌')
    expect(projectsApi.patchMember).toHaveBeenCalledWith(3, 7, 'user')
    w.unmount()
  })

  it('取消确认:不调改接口,下拉回显原角色(不留在半改状态)', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact').mockResolvedValue(structuredClone(impact))
    vi.spyOn(projectsApi, 'patchMember')
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-role-7"]').setValue('user')
    await flushPromises()
    ;(document.body.querySelector('[data-testid="prj-mem-impact-cancel"]') as HTMLButtonElement).click()
    await flushPromises()
    expect(projectsApi.patchMember).not.toHaveBeenCalled()
    expect((w.find('[data-testid="prj-role-7"]').element as HTMLSelectElement).value)
      .toBe('member')
    w.unmount()
    document.body.innerHTML = ''
  })

  it('预览读失败:不拦操作(预览不是闸),确认退回普通文案', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact')
      .mockRejectedValue(new Error('boom'))
    vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue(row({ role: 'user' }) as never)
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-role-7"]').setValue('user')
    await flushPromises()
    expect(projectsApi.patchMember).toHaveBeenCalledWith(3, 7, 'user')
    const msg = vi.mocked(confirmModule.confirmAction).mock.calls[0]![0]
    expect(msg).not.toContain('ci-1')
    w.unmount()
  })

  it('移除成员同样先看影响再确认(降级 / 移除 / 停用共面);取消则不动', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact').mockResolvedValue(structuredClone(impact))
    vi.spyOn(projectsApi, 'removeMember').mockResolvedValue(undefined)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-rm-7"]').trigger('click')
    await flushPromises()
    expect(projectsApi.getRoleImpact).toHaveBeenCalledWith(3, 7, 'remove', undefined)
    const dlg = document.body.querySelector('[data-testid="prj-mem-impact"]')
    expect(dlg?.textContent).toContain('ci-1')
    ;(document.body.querySelector('[data-testid="prj-mem-impact-cancel"]') as HTMLButtonElement).click()
    await flushPromises()
    expect(projectsApi.removeMember).not.toHaveBeenCalled()
    w.unmount()
    document.body.innerHTML = ''
  })
})

describe('ProjectMembersPanel — 换绑入口(剥离兼容层批 0;高#2 的落点)', () => {
  const impact = {
    userId: 7, tokenEffect: 'holder_ineligible',
    subscriptionEffect: 'paused',
    tokens: [
      { id: 11, name: 'ci-1', kind: 'project' },
      { id: 12, name: 'ci-2', kind: 'project' },
    ],
    subscriptions: [21],
  } satisfies projectsApi.RoleImpact

  it('预览带令牌时确认弹窗给「前往换绑」深链(令牌页 rebind 参数),普通确认文案不再只有一句话', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact').mockResolvedValue(structuredClone(impact))
    vi.spyOn(projectsApi, 'removeMember').mockResolvedValue(undefined)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-rm-7"]').trigger('click')
    await flushPromises()
    // Portal 弹窗:点名列 + 换绑深链(到本项目令牌页,rebind 指第一枚令牌)
    const dlg = document.body.querySelector('[data-testid="prj-mem-impact"]')
    expect(dlg).not.toBeNull()
    expect(dlg!.textContent).toContain('ci-1')
    expect(dlg!.textContent).toContain('ci-2')
    const link = document.body.querySelector('[data-testid="prj-mem-rebind-link"]') as HTMLAnchorElement
    expect(link).not.toBeNull()
    expect(link.getAttribute('href')).toContain('/projects/3/access?tab=tokens&rebind=11')
    // 确认仍执行移除(预览不是闸;换绑是提醒,不是强制)
    const ok = document.body.querySelector('[data-testid="prj-mem-impact-confirm"]') as HTMLButtonElement
    ok.click()
    await flushPromises()
    expect(projectsApi.removeMember).toHaveBeenCalledWith(3, 7)
    w.unmount()
    document.body.innerHTML = ''
  })

  it('预览读失败/空清单:不出影响弹窗清单,退回普通 confirmAction 文案', async () => {
    vi.spyOn(projectsApi, 'listMembers').mockResolvedValue([row()])
    vi.spyOn(projectsApi, 'getRoleImpact')
      .mockRejectedValue(new Error('boom'))
    vi.spyOn(projectsApi, 'removeMember').mockResolvedValue(undefined)
    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(true)
    const w = mountPanel(true)
    await flushPromises()
    await w.find('[data-testid="prj-rm-7"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-mem-impact"]')).toBeNull()
    expect(confirmModule.confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.removeMember).toHaveBeenCalledWith(3, 7)
    w.unmount()
    document.body.innerHTML = ''
  })
})
