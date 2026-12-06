/**
 * SettingsModule — 项目设置模块的生命周期入口(authz 实现评审 S7)。
 *
 * S7:恢复按钮此前读 `canUpdate && status === 'archived'`,而后端在归档
 * 项目上把 project.update 恒置 false(services/project_access.py),两个
 * 条件互斥 → 归档项目无法从界面恢复。第一轮过渡读 project.delete 位;
 * 但普通项目上该位还要求 ops.write,不带运维权限的项目管理员归档了自己的
 * 项目后仍然没有入口。现读表 C 的独立能力位 `project.restore`(后端投影:
 * 私有空间属主 / 普通项目管理员,仅归档时为真)。归档态的 effectivePermissions
 * 夹具与后端投影同口径:写域与执行全关,只剩 read 与 restore。
 *
 * 多个私有空间(§4 每用户可多个,恰一个默认):不是默认的活跃私有空间出
 * 「设为默认空间」(资格读 project.update,与 set-default 端点同键);已是默认、
 * 协作项目、归档空间都不出必然失败的入口。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import SettingsModule from '@/components/project/modules/SettingsModule.vue'
import * as projectsApi from '@/api/projects'
import { getRoster } from '@/api/handoff'
import { ApiError } from '@/api/httpError'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { refreshProjectNames } from '@/composables/useProjectNames'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProject: vi.fn(),
  getProjectSettings: vi.fn(),
  patchProjectSettings: vi.fn(),
  archiveProject: vi.fn(),
  restoreProject: vi.fn(),
  deleteProject: vi.fn(),
  transferPrivateSpace: vi.fn(),
  // 项目仓库(stores/project)在模块加载时一并导入
  getProjectContext: vi.fn(),
  setDefaultSpace: vi.fn(),
}))
vi.mock('@/api/handoff', () => ({ getRoster: vi.fn() }))
vi.mock('@/utils/confirmAction', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/utils/confirmAction')>(),
  confirmAction: vi.fn(),
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))
// 项目名表重拉是改动处的职责(顶栏标签 / 面包屑读它):这里只记调用
vi.mock('@/composables/useProjectNames', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/composables/useProjectNames')>(),
  refreshProjectNames: vi.fn(),
}))

function ctxOf(
  status: 'active' | 'archived',
  effectivePermissions: Record<string, boolean>,
): ProjectContext {
  return {
    id: 8,
    uid: 'pc-8',
    kind: 'normal',
    name: '归档项目',
    isDefault: false,
    status,
    effectivePermissions,
    // 能力位不随状态变(§13.1:capabilities 不变,收的是写域)
    capabilities: { project_default_environment: true, project_lifecycle: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  }
}

const READ_ONLY: Record<string, boolean> = {
  'project.read': true, 'project.update': false, 'project.delete': false,
  'project.restore': false,
  'member.manage': false, 'execute': false,
  'content.create': false, 'content.write': false, 'credential.manage': false,
  'token.manage': false, 'public.govern': false,
}

/** 归档态:restore 位按调用方给;delete 位缺省为假(non-ops 的项目管理员)。 */
const archived = (canRestore: boolean, canDelete = false): ProjectContext =>
  ctxOf('archived', { ...READ_ONLY, 'project.restore': canRestore,
                      'project.delete': canDelete })

async function mountModule(context: ProjectContext) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/projects', component: { template: '<div/>' } }],
  })
  await router.push('/projects')
  await router.isReady()
  const w = mount(SettingsModule, {
    props: { context },
    global: { plugins: [router], stubs: { ProjectEditDialog: true } },
  })
  await flushPromises()
  return w
}

describe('SettingsModule — 归档项目的恢复入口(S7)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProject).mockResolvedValue({
      id: 8, name: '归档项目', kind: 'normal', status: 'archived',
    } as never)
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue({
      projectId: 8, defaultEnvironmentId: null, defaultEnvironmentName: null,
    })
  })

  it('归档 + restore 位为真(不带运维权限的项目管理员:delete 位为假):恢复按钮可见,点击调 restoreProject', async () => {
    vi.mocked(projectsApi.restoreProject).mockResolvedValue({
      id: 8, status: 'active',
    } as never)
    const w = await mountModule(archived(true, false))

    expect(w.find('[data-testid="prj-settings-unarchive"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-settings-archive"]').exists()).toBe(false) // 已归档,无再归档
    expect(w.find('[data-testid="prj-settings-delete"]').exists()).toBe(false)
    // 默认环境随 canUpdate 关闭:归档态只读
    expect(w.find('[data-testid="prj-settings-env-save"]').exists()).toBe(false)

    await w.find('[data-testid="prj-settings-unarchive"]').trigger('click')
    await flushPromises()
    expect(projectsApi.restoreProject).toHaveBeenCalledTimes(1)
    expect(projectsApi.restoreProject).toHaveBeenCalledWith(8)
    expect(toast.success).toHaveBeenCalledWith('项目已恢复为活跃')
    // 恢复后项目重又出现在项目目录里:顶栏标签 / 面包屑读的那份项目名表跟着重拉
    expect(refreshProjectNames).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('归档、删除成功后项目名表重拉', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.mocked(projectsApi.archiveProject).mockResolvedValue({
      id: 8, status: 'archived',
    } as never)
    const active = await mountModule(ctxOf('active', { ...READ_ONLY, 'project.update': true }))
    await active.find('[data-testid="prj-settings-archive"]').trigger('click')
    await flushPromises()
    expect(projectsApi.archiveProject).toHaveBeenCalledWith(8)
    expect(refreshProjectNames).toHaveBeenCalledTimes(1)
    active.unmount()

    vi.mocked(projectsApi.deleteProject).mockResolvedValue({ id: 8 } as never)
    const gone = await mountModule(archived(true, true))
    await gone.find('[data-testid="prj-settings-delete"]').trigger('click')
    await flushPromises()
    expect(projectsApi.deleteProject).toHaveBeenCalledWith(8)
    expect(refreshProjectNames).toHaveBeenCalledTimes(2)
    gone.unmount()
  })

  it('归档 + restore 位为真且 delete 位为真(带运维权限的项目管理员):恢复与删除都在', async () => {
    const w = await mountModule(archived(true, true))

    expect(w.find('[data-testid="prj-settings-unarchive"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-settings-delete"]').exists()).toBe(true)
    w.unmount()
  })

  it('恢复失败:错误走 showError,不抛未处理异常', async () => {
    vi.mocked(projectsApi.restoreProject).mockRejectedValue(
      new Error('project_not_archived'))
    const { showError } = await import('@/utils/errorFallback')
    const w = await mountModule(archived(true))

    await w.find('[data-testid="prj-settings-unarchive"]').trigger('click')
    await flushPromises()
    expect(projectsApi.restoreProject).toHaveBeenCalledWith(8)
    expect(showError).toHaveBeenCalledWith('恢复项目', undefined, 'project_not_archived')
    expect(toast.success).not.toHaveBeenCalledWith('项目已恢复为活跃')
    expect(refreshProjectNames).not.toHaveBeenCalled()     // 没改成,不重拉
    w.unmount()
  })

  it('归档 + restore 位为假(成员):无恢复入口,整个项目信息区块也不出', async () => {
    const w = await mountModule(archived(false))

    expect(w.find('[data-testid="prj-settings-unarchive"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-settings-archive"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-settings-meta"]').exists()).toBe(false)
    // 无恢复权限时不调恢复端点(入口与守卫同源)
    expect(projectsApi.restoreProject).not.toHaveBeenCalled()
    w.unmount()
  })

  it('活跃项目:归档入口在、恢复入口无(原行为不变)', async () => {
    const w = await mountModule(ctxOf('active', {
      ...READ_ONLY, 'project.update': true,
    }))

    expect(w.find('[data-testid="prj-settings-archive"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-settings-unarchive"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-settings-edit"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('SettingsModule — 私有空间的「设为默认空间」(§4)', () => {
  /** 我的另一个私有空间:活跃、非默认;属主资格位按用例给 */
  const privateCtx = (over: Partial<ProjectContext> = {}): ProjectContext => ({
    ...ctxOf('active', { ...READ_ONLY, 'project.update': true }),
    kind: 'private', name: '备用空间', isDefault: false, ...over,
  })

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProject).mockResolvedValue({
      id: 8, name: '备用空间', kind: 'private', status: 'active',
    } as never)
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue({
      projectId: 8, defaultEnvironmentId: null, defaultEnvironmentName: null,
    })
    vi.mocked(confirmAction).mockResolvedValue(true)
  })

  it('非默认的活跃私有空间:有入口;确认后调接口、区块切为「默认空间」说明', async () => {
    vi.mocked(projectsApi.setDefaultSpace).mockResolvedValue({
      id: 8, isDefault: true,
    } as never)
    const w = await mountModule(privateCtx())
    const btn = w.find('[data-testid="prj-settings-set-default"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(projectsApi.setDefaultSpace).toHaveBeenCalledWith(8)
    expect(toast.success).toHaveBeenCalledWith('默认空间已切换')
    // 切换后:入口消失,改为默认空间的说明(属性 context 重取落地前的即时呈现)
    expect(w.find('[data-testid="prj-settings-set-default"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-settings-default-space"]').text())
      .toContain('这是你的')
    w.unmount()
  })

  it('取消确认:不调接口,入口还在', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const w = await mountModule(privateCtx())
    await w.find('[data-testid="prj-settings-set-default"]').trigger('click')
    await flushPromises()
    expect(projectsApi.setDefaultSpace).not.toHaveBeenCalled()
    expect(w.find('[data-testid="prj-settings-set-default"]').exists()).toBe(true)
    w.unmount()
  })

  it('成功后重取共享的 context(仓库 reload):重取期间不回 loading、旧 context 仍可读', async () => {
    vi.mocked(projectsApi.setDefaultSpace).mockResolvedValue({
      id: 8, isDefault: true,
    } as never)
    let landReload!: (v: ProjectContext) => void
    vi.mocked(projectsApi.getProjectContext)
      .mockResolvedValueOnce(privateCtx())
      .mockReturnValueOnce(new Promise<ProjectContext>((res) => { landReload = res }))
    const store = useProjectStore()
    store.enter(8)
    await vi.waitFor(() => expect(store.currentContext?.isDefault).toBe(false))
    const w = await mountModule(privateCtx())
    await w.find('[data-testid="prj-settings-set-default"]').trigger('click')
    await flushPromises()
    expect(projectsApi.getProjectContext).toHaveBeenCalledTimes(2)
    // 重取在途:仍是 ready(模块不闪骨架),旧 context 仍可读
    expect(store.currentEntry?.state).toBe('ready')
    expect(store.currentContext?.isDefault).toBe(false)
    // 服务端口径落地:侧栏 / 切换器读的是仓库,默认位以它为准
    landReload({ ...privateCtx(), isDefault: true })
    await flushPromises()
    expect(store.currentEntry?.state).toBe('ready')
    expect(store.currentContext?.isDefault).toBe(true)
    w.unmount()
  })

  it('已是默认的私有空间:只读说明,没有入口', async () => {
    const w = await mountModule(privateCtx({ isDefault: true }))
    expect(w.find('[data-testid="prj-settings-default-space"]').text()).toContain('这是你的')
    expect(w.find('[data-testid="prj-settings-set-default"]').exists()).toBe(false)
    w.unmount()
  })

  it('归档的私有空间、协作项目:没有这一块', async () => {
    const archivedSpace = await mountModule(
      privateCtx({ status: 'archived', effectivePermissions: { ...READ_ONLY, 'project.restore': true } }))
    expect(archivedSpace.find('[data-testid="prj-settings-default-space"]').exists()).toBe(false)
    archivedSpace.unmount()
    const normal = await mountModule(ctxOf('active', { ...READ_ONLY, 'project.update': true }))
    expect(normal.find('[data-testid="prj-settings-default-space"]').exists()).toBe(false)
    normal.unmount()
  })

  it('设置失败:后端原因内联显示,不调成功提示,不抛未处理异常', async () => {
    vi.mocked(projectsApi.setDefaultSpace).mockRejectedValue(new Error('default_space_switch_conflict'))
    const w = await mountModule(privateCtx())
    await w.find('[data-testid="prj-settings-set-default"]').trigger('click')
    await flushPromises()
    expect(projectsApi.setDefaultSpace).toHaveBeenCalledWith(8)
    expect(w.find('[data-testid="prj-settings-default-err"]').text())
      .toContain('default_space_switch_conflict')
    expect(toast.success).not.toHaveBeenCalledWith('默认空间已切换')
    // 失败后入口还在,可以重试
    expect(w.find('[data-testid="prj-settings-set-default"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('SettingsModule — 私有空间的「转移空间」(私有空间与协作项目补全 · 切片 2)', () => {
  /** 属主名下一个可转移的私有空间:活跃、非默认;资格位 project.transfer 按用例给 */
  const OWNER: Record<string, boolean> = {
    ...READ_ONLY, 'project.update': true, 'project.transfer': true,
  }
  const spaceCtx = (over: Partial<ProjectContext> = {}): ProjectContext => ({
    ...ctxOf('active', OWNER),
    kind: 'private', name: '要转走的空间', isDefault: false, ...over,
  })
  /** 成员选择器 roster:在职、不含自己(接口保证);显示名可以空 */
  const ROSTER = [
    { id: 3, username: 'zhang', display_name: '张三' },
    { id: 4, username: 'li', display_name: '' },
  ]

  /** 从项目页挂载(路由停在 /projects/8),成功后的跳转才看得出走了 */
  async function mountSpace(context: ProjectContext) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/projects', component: { template: '<div/>' } },
        { path: '/projects/8', component: { template: '<div/>' } },
      ],
    })
    await router.push('/projects/8')
    await router.isReady()
    const w = mount(SettingsModule, {
      props: { context },
      global: { plugins: [router], stubs: { ProjectEditDialog: true } },
    })
    await flushPromises()
    return { w, router }
  }

  /** 仓库里项目 8 处于就绪态(成功后 release、404 后失效都落在它上面) */
  async function bindStore() {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(spaceCtx())
    const store = useProjectStore()
    store.enter(8)
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    return store
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProject).mockResolvedValue({
      id: 8, name: '要转走的空间', kind: 'private', status: 'active',
    } as never)
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue({
      projectId: 8, defaultEnvironmentId: null, defaultEnvironmentName: null,
    })
    vi.mocked(getRoster).mockResolvedValue({ items: ROSTER })
    vi.mocked(confirmAction).mockResolvedValue(true)
  })

  it('有资格的活跃私有空间:区块在,受让人下拉来自 roster;没选人时按钮禁用', async () => {
    const { w } = await mountSpace(spaceCtx())
    const section = w.find('[data-testid="prj-settings-transfer"]')
    expect(section.exists()).toBe(true)
    expect(getRoster).toHaveBeenCalledTimes(1)
    expect(section.findAll('option').map((o) => o.text()))
      .toEqual(['选择受让人…', '张三(zhang)', 'li'])
    const go = w.find('[data-testid="prj-settings-transfer-go"]')
    expect(go.attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('选人并确认:调转移接口;成功后回项目页、清掉最近项目、重取「我所在的项目」与项目名表', async () => {
    vi.mocked(projectsApi.transferPrivateSpace).mockResolvedValue(undefined)
    const store = await bindStore()
    const release = vi.spyOn(store, 'release')
    const fetchMe = vi.spyOn(useAuthStore(), 'fetchMe')
    const { w, router } = await mountSpace(spaceCtx())
    await w.find('[data-testid="prj-settings-transferee"]').setValue('3')
    const go = w.find('[data-testid="prj-settings-transfer-go"]')
    expect(go.attributes('disabled')).toBeUndefined()
    await go.trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    // 危险动作:确认文案点名空间与受让人
    expect(String(vi.mocked(confirmAction).mock.calls[0]?.[0])).toContain('张三')
    expect(projectsApi.transferPrivateSpace).toHaveBeenCalledTimes(1)
    expect(projectsApi.transferPrivateSpace).toHaveBeenCalledWith(8, 3)
    expect(toast.success).toHaveBeenCalledWith('私有空间已转移给 张三')
    expect(w.find('[data-testid="prj-settings-transfer-err"]').exists()).toBe(false)
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/projects'))
    expect(release).toHaveBeenCalledTimes(1)
    expect(fetchMe).toHaveBeenCalledTimes(1)
    // 原属主看得见的项目里不再有它:项目名表同理重拉
    expect(refreshProjectNames).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('取消确认:不调接口,人还选着', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const { w } = await mountSpace(spaceCtx())
    await w.find('[data-testid="prj-settings-transferee"]').setValue('3')
    await w.find('[data-testid="prj-settings-transfer-go"]').trigger('click')
    await flushPromises()
    expect(projectsApi.transferPrivateSpace).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
    expect((w.find('[data-testid="prj-settings-transferee"]').element as HTMLSelectElement).value).toBe('3')
    w.unmount()
  })

  it('端点拒绝(受让人名下已有同名空间):后端文案内联显示,不跳转、仓库不动,可重试', async () => {
    vi.mocked(projectsApi.transferPrivateSpace).mockRejectedValue(
      new ApiError(409, 'project_name_taken', '受让人名下已有同名的私有空间:要转走的空间'))
    const store = await bindStore()
    const release = vi.spyOn(store, 'release')
    const { w, router } = await mountSpace(spaceCtx())
    await w.find('[data-testid="prj-settings-transferee"]').setValue('3')
    await w.find('[data-testid="prj-settings-transfer-go"]').trigger('click')
    await flushPromises()
    expect(projectsApi.transferPrivateSpace).toHaveBeenCalledWith(8, 3)
    expect(w.find('[data-testid="prj-settings-transfer-err"]').text())
      .toContain('受让人名下已有同名的私有空间')
    expect(toast.success).not.toHaveBeenCalled()
    expect(release).not.toHaveBeenCalled()
    expect(store.currentEntry?.state).toBe('ready')
    expect(router.currentRoute.value.path).toBe('/projects/8')
    // 失败后入口还在、不再处于进行中,可以重试
    const go = w.find('[data-testid="prj-settings-transfer-go"]')
    expect(go.exists()).toBe(true)
    expect(go.attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('端点 404(空间已不归我,比如并发的另一次转移先成了):按项目级失效上报', async () => {
    vi.mocked(projectsApi.transferPrivateSpace).mockRejectedValue(
      new ApiError(404, 'not_found', 'project not found: 8'))
    const store = await bindStore()
    const { w } = await mountSpace(spaceCtx())
    await w.find('[data-testid="prj-settings-transferee"]').setValue('3')
    await w.find('[data-testid="prj-settings-transfer-go"]').trigger('click')
    await flushPromises()
    expect(store.currentEntry?.state).toBe('error')
    expect(store.currentEntry?.errorKind).toBe('project')
    expect(toast.success).not.toHaveBeenCalled()
    w.unmount()
  })

  it('默认空间:区块照常在(能不能转由端点判),说明里点明默认位会切走', async () => {
    const { w } = await mountSpace(spaceCtx({ isDefault: true }))
    const section = w.find('[data-testid="prj-settings-transfer"]')
    expect(section.exists()).toBe(true)
    expect(section.text()).toContain('这是你的默认空间')
    expect(w.find('[data-testid="prj-settings-transfer-go"]').exists()).toBe(true)
    w.unmount()
  })

  it('协作项目、归档的私有空间、没有 project.transfer 位的私有空间:没有这一块,也不取 roster', async () => {
    const normal = await mountSpace(ctxOf('active', OWNER))
    expect(normal.w.find('[data-testid="prj-settings-transfer"]').exists()).toBe(false)
    normal.w.unmount()
    const archived = await mountSpace(spaceCtx({
      status: 'archived', effectivePermissions: { ...READ_ONLY, 'project.restore': true, 'project.transfer': true },
    }))
    expect(archived.w.find('[data-testid="prj-settings-transfer"]').exists()).toBe(false)
    archived.w.unmount()
    const noBit = await mountSpace(spaceCtx({
      effectivePermissions: { ...READ_ONLY, 'project.update': true },
    }))
    expect(noBit.w.find('[data-testid="prj-settings-transfer"]').exists()).toBe(false)
    expect(getRoster).not.toHaveBeenCalled()
    noBit.w.unmount()
  })

  it('roster 为空或取不到:提示没有可接收的用户,按钮保持禁用,不抛未处理异常', async () => {
    vi.mocked(getRoster).mockResolvedValue({ items: [] })
    const empty = await mountSpace(spaceCtx())
    expect(empty.w.find('[data-testid="prj-settings-transfer-empty"]').exists()).toBe(true)
    expect(empty.w.find('[data-testid="prj-settings-transfer-go"]').attributes('disabled')).toBeDefined()
    empty.w.unmount()
    vi.mocked(getRoster).mockRejectedValue(new Error('network'))
    const failed = await mountSpace(spaceCtx())
    expect(failed.w.find('[data-testid="prj-settings-transfer-empty"]').exists()).toBe(true)
    expect(failed.w.find('[data-testid="prj-settings-transfer-go"]').attributes('disabled')).toBeDefined()
    failed.w.unmount()
  })
})

// ── 私有空间与协作项目补全 · 切片 3 ───────────────────────────────
describe('SettingsModule — 「加入方式」(私有空间与协作项目补全 · 切片 3)', () => {
  const ADMIN: Record<string, boolean> = {
    'project.read': true, 'project.update': true, 'project.settings': true,
    'project.delete': false, 'project.restore': false, 'member.manage': true,
    'execute': true, 'content.create': true, 'content.write': true,
    'credential.manage': true, 'token.manage': true, 'public.govern': false,
  }
  const settings = (joinMode: 'apply' | 'direct' | null) => ({
    projectId: 8, defaultEnvironmentId: null, defaultEnvironmentName: null,
    joinMode,
  })
  const active = (perms: Record<string, boolean>, kind = 'normal') => ({
    ...ctxOf('active', perms), kind, name: '开放项目',
  })
  const checked = (w: Awaited<ReturnType<typeof mountModule>>, mode: string) =>
    (w.find(`[data-testid="prj-settings-join-${mode}"]`).element as HTMLInputElement).checked

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue(settings('apply'))
    vi.mocked(projectsApi.patchProjectSettings).mockResolvedValue(settings('direct'))
  })

  it('普通项目:区块在,选中项读设置接口;选另一项立即保存,请求体只带 joinMode', async () => {
    const w = await mountModule(active(ADMIN))
    const sec = w.find('[data-testid="prj-settings-join-mode"]')
    expect(sec.exists()).toBe(true)
    expect(sec.text()).toContain('需申请')
    expect(sec.text()).toContain('可直接加入')
    expect(checked(w, 'apply')).toBe(true)
    expect(w.find('[data-testid="prj-settings-join-direct"]').attributes('disabled')).toBeUndefined()
    await w.find('[data-testid="prj-settings-join-direct"]').setValue(true)
    await flushPromises()
    expect(projectsApi.patchProjectSettings).toHaveBeenCalledWith(8, { joinMode: 'direct' })
    expect(toast.success).toHaveBeenCalledWith('加入方式已改为「可直接加入」')
    expect(checked(w, 'direct')).toBe(true)
    expect(checked(w, 'apply')).toBe(false)
    w.unmount()
  })

  it('当前值是「可直接加入」:挂载后选中的就是它(不是写死的「需申请」);改回需申请 → 请求体带 apply', async () => {
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue(settings('direct'))
    vi.mocked(projectsApi.patchProjectSettings).mockResolvedValue(settings('apply'))
    const w = await mountModule(active(ADMIN))
    expect(checked(w, 'direct')).toBe(true)
    expect(checked(w, 'apply')).toBe(false)
    await w.find('[data-testid="prj-settings-join-apply"]').setValue(true)
    await flushPromises()
    expect(projectsApi.patchProjectSettings).toHaveBeenCalledWith(8, { joinMode: 'apply' })
    expect(toast.success).toHaveBeenCalledWith('加入方式已改为「需申请」')
    w.unmount()
  })

  it('普通成员:区块在但不可改(单选禁用),说明只有项目管理员能改,不发请求', async () => {
    const w = await mountModule(active({ ...READ_ONLY }))
    expect(w.find('[data-testid="prj-settings-join-mode"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-settings-join-direct"]').attributes('disabled'))
      .toBeDefined()
    expect(w.find('[data-testid="prj-settings-join-mode"]').text())
      .toContain('只有项目管理员可以修改加入方式')
    expect(projectsApi.patchProjectSettings).not.toHaveBeenCalled()
    w.unmount()
  })

  it('保存失败:后端文案内联显示,选中项不变,不调成功提示', async () => {
    vi.mocked(projectsApi.patchProjectSettings).mockRejectedValue(new Error('项目状态为 archived'))
    const w = await mountModule(active(ADMIN))
    await w.find('[data-testid="prj-settings-join-direct"]').setValue(true)
    await vi.waitFor(() => expect(w.find('[data-testid="prj-settings-join-err"]').text())
      .toContain('项目状态为 archived'))
    expect(checked(w, 'apply')).toBe(true)
    expect(toast.success).not.toHaveBeenCalled()
    w.unmount()
  })

  it('设置接口不带 joinMode(旧后端):按「需申请」显示', async () => {
    vi.mocked(projectsApi.getProjectSettings).mockResolvedValue(settings(null))
    const w = await mountModule(active(ADMIN))
    expect(checked(w, 'apply')).toBe(true)
    w.unmount()
  })

  it('归档的普通项目:project.settings 位冻结 → 只读', async () => {
    const w = await mountModule(ctxOf('archived', { ...READ_ONLY, 'project.restore': true }))
    expect(w.find('[data-testid="prj-settings-join-mode"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-settings-join-direct"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('私有空间:没有这一块', async () => {
    const w = await mountModule({
      ...ctxOf('active', { ...READ_ONLY, 'project.update': true, 'project.delete': true }),
      kind: 'private', name: '空间',
    })
    expect(w.find('[data-testid="prj-settings-join-mode"]').exists()).toBe(false)
    w.unmount()
  })
})
