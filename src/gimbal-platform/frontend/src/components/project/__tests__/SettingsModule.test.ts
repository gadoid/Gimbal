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
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import { useProjectStore } from '@/stores/project'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  getProject: vi.fn(),
  getProjectSettings: vi.fn(),
  patchProjectSettings: vi.fn(),
  archiveProject: vi.fn(),
  restoreProject: vi.fn(),
  deleteProject: vi.fn(),
  // 项目仓库(stores/project)在模块加载时一并导入
  getProjectContext: vi.fn(),
  setDefaultSpace: vi.fn(),
}))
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
    w.unmount()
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
