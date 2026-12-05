/**
 * ExecConfigsModule — 项目执行配置区块的写面门控(authz 实现评审 前端门控①)。
 *
 * 写面(新建 / 设默认 / 删除)此前读 project.content.write —— 开发者
 * (member)也有该位,于是看得见按钮、点下去必 403(后端创建 / 改删面是
 * 项目管理员判定,S6 补齐)。现改读同文件的 canManage(项目管理位:
 * member.manage ∨ govern ∨ update)。读面不变:成员照常看列表。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ExecConfigsModule from '@/components/project/modules/ExecConfigsModule.vue'
import * as api from '@/api/execConfigs'
import type { ProjectContext } from '@/api/projects'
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
  effectivePermissions: Record<string, boolean>,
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

/** 权限投影夹具(与后端 effective_permissions 同口径)。 */
const DEVELOPER = ctxOf({
  'project.read': true, 'project.content.write': true, 'project.execute': true,
})
const ADMIN = ctxOf({
  'project.read': true, 'project.content.write': true, 'project.execute': true,
  'project.update': true, 'project.member.manage': true,
  'project.credential.manage': true, 'project.token.manage': true,
})

function rowOf(id: number, over: Partial<ExecConfigRow> = {}): ExecConfigRow {
  return { id, name: `配置${id}`, isDefault: false, revision: 1, systems: [], ...over }
}

async function mountModule(context: ProjectContext) {
  const w = mount(ExecConfigsModule, {
    props: { context },
    global: { stubs: { ProjectConfigPanel: true } },
  })
  await flushPromises()
  return w
}

describe('ExecConfigsModule — 写面门控读项目管理位(门控①)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true }), rowOf(2),
    ])
  })

  it('开发者(content.write):列表可读,新建 / 设默认 / 删除全无', async () => {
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
    const w = await mountModule(ADMIN)
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-default-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(true)
    w.unmount()
  })

  it('私有空间属主(project.update,无 member.manage):写面在', async () => {
    const w = await mountModule(ctxOf({
      'project.read': true, 'project.content.write': true,
      'project.execute': true, 'project.update': true, 'project.delete': true,
    }, { kind: 'private', isDefault: true }))
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(true)
    w.unmount()
  })

  it('归档项目:写域全关,写面随之全收', async () => {
    const w = await mountModule(ctxOf({
      'project.read': true, 'project.content.write': false,
      'project.execute': false, 'project.update': false,
      'project.member.manage': false,
    }, { status: 'archived' }))
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-default-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-xc-del-2"]').exists()).toBe(false)
    w.unmount()
  })
})
