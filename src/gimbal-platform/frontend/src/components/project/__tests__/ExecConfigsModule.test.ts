/**
 * ExecConfigsModule — 项目执行配置区块的写面门控(authz 实现评审 前端门控①)。
 *
 * 写面(新建 / 设默认 / 删除)读表 C 的 exec_config.manage(授权体系切片 1g:
 * 与后端写门同键 —— 私有空间属主 / 项目管理员,归档起由投影冻结)。此前是
 * 一个「member.manage ∨ public.govern ∨ project.update」的合成位;更早读
 * project.content.write —— 开发者(member)也有该位,看得见按钮、点下去必
 * 403。读面不变:成员照常看列表。Carry 装配面的两个写面位各读各的键
 * (credential.manage / carry.batch.manage),在下面单独钉。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ExecConfigsModule from '@/components/project/modules/ExecConfigsModule.vue'
import * as api from '@/api/execConfigs'
import type { ProjectBehaviors, ProjectContext } from '@/api/projects'
import type { ExecConfigRow } from '@/api/execConfigs'

vi.mock('@/api/execConfigs', () => ({
  listProjectExecConfigs: vi.fn(),
  createProjectExecConfig: vi.fn(),
  setDefaultProjectExecConfig: vi.fn(),
  deleteProjectExecConfig: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
}))

function ctxOf(
  effectivePermissions: ProjectBehaviors,
  over: Partial<ProjectContext> = {},
): ProjectContext {
  return {
    id: 7, uid: 'p-7', kind: 'normal', name: '订单项目', isDefault: false,
    status: 'active',
    effectivePermissions,
    // 只开 ExecConfig 区块(Carry 区块的写面由 ProjectConfigPanel 自测)
    capabilities: { project_exec_config: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...over,
  }
}

/** 权限投影夹具(与后端表 C 的项目级投影同口径)。 */
const DEVELOPER = ctxOf({
  'project.read': true, 'member.read': true, 'content.create': true,
  'content.write': true, 'execute': true,
})
const ADMIN = ctxOf({
  'project.read': true, 'member.read': true, 'member.manage': true,
  'content.create': true, 'content.write': true, 'execute': true,
  'project.update': true, 'exec_config.manage': true,
  'credential.manage': true, 'carry.batch.manage': true, 'token.manage': true,
})

function rowOf(id: number, over: Partial<ExecConfigRow> = {}): ExecConfigRow {
  return { id, name: `配置${id}`, isDefault: false, revision: 1, systems: [], ...over }
}

/** 后端随行下发的能力位(授权体系切片 2b ④):三位的上界都是
 *  exec_config.manage,管得了的项目里三位的真值相同。 */
const ROW_FULL = { edit: true, delete: true, setDefault: true }

async function mountModule(context: ProjectContext) {
  const w = mount(ExecConfigsModule, {
    props: { context },
    global: { stubs: { ProjectConfigPanel: true } },
  })
  await flushPromises()
  return w
}

describe('ExecConfigsModule — 写面门控读 exec_config.manage(门控①)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true }), rowOf(2),
    ])
  })

  it('开发者(无 exec_config.manage):列表可读,新建 / 设默认 / 删除全无', async () => {
    const w = await mountModule(DEVELOPER)
    // 读面照常:区块与两行配置都在
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-1"]').text()).toContain('配置1')
    expect(w.find('[data-testid="prj-xc-2"]').text()).toContain('配置2')
    // 写面全收:开发者点这些按钮必 403,不该渲染
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-name"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(false)
    w.unmount()
  })

  it('项目管理员:新建 / 设默认(非默认行)/ 删除在;默认行不出「设为默认」', async () => {
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true, capabilities: ROW_FULL }),
      rowOf(2, { capabilities: ROW_FULL }),
    ])
    const w = await mountModule(ADMIN)
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-default-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(true)
    w.unmount()
  })

  it('行上的动作只读行能力位:位缺失(旧后端 / 个人行)或为假即无,不看项目级的键', async () => {
    // 项目级的键为真、行上没有位:新建照出(它没有行可读),行上的动作全无
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true }),
      rowOf(2, { capabilities: { edit: false, delete: false, setDefault: false } }),
    ])
    const w = await mountModule(ADMIN)
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(false)
    w.unmount()
  })

  it('私有空间属主(exec_config.manage,无 member.manage):写面在', async () => {
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true, capabilities: ROW_FULL }),
      rowOf(2, { capabilities: ROW_FULL }),
    ])
    const w = await mountModule(ctxOf({
      'project.read': true, 'content.create': true, 'content.write': true,
      'execute': true, 'project.update': true, 'project.delete': true,
      'exec_config.manage': true,
    }, { kind: 'private', isDefault: true }))
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(true)
    w.unmount()
  })

  it('归档项目:扩张档由投影冻结,写面随之全收', async () => {
    const w = await mountModule(ctxOf({
      'project.read': true, 'content.create': false, 'content.write': false,
      'execute': false, 'project.update': false,
      'member.manage': false, 'exec_config.manage': false,
    }, { status: 'archived' }))
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(false)
    w.unmount()
  })

  it('Carry 装配面的两个写面位各读各的键:凭证 = credential.manage,开批 = carry.batch.manage', async () => {
    const w = await mountModule(ctxOf({
      'project.read': true, 'credential.manage': true, 'carry.batch.manage': false,
    }, { capabilities: { project_exec_config: true, project_carry: true } }))
    const panel = w.find('project-config-panel-stub')
    expect(panel.exists()).toBe(true)
    expect(panel.attributes('canmanagecredential')).toBe('true')
    expect(panel.attributes('canopenbatch')).toBe('false')
    w.unmount()
  })
})
