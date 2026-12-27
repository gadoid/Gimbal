/**
 * ExecConfigsModule — 项目执行配置区块的写面门控(authz 实现评审 前端门控①)。
 *
 * 写面(新建 / 设默认 / 删除)读表 C 的 exec_config.manage(授权体系切片 1g:
 * 与后端写门同键 —— 私有空间属主 / 项目管理员,归档起由投影冻结)。此前是
 * 一个「member.manage ∨ public.govern ∨ project.update」的合成位;更早读
 * project.content.write —— 开发者(member)也有该位,看得见按钮、点下去必
 * 403。读面不变:成员照常看列表。Carry 装配面的两个写面位各读各的键
 * (credential.manage / carry.batch.manage),在下面单独钉。
 * 多用户执行改造第一批(台账 §3.99;页面稿 P02 / P06):模块改为页签
 * (?tab=exec | credentials | carry | check),项目凭证直达并在页头写明是
 * 哪个池;旧页内锚点按 hash 落页签 —— 在最后一个 describe 钉。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import ExecConfigsModule from '@/components/project/modules/ExecConfigsModule.vue'
import ProjectConfigPanel from '@/components/project/ProjectConfigPanel.vue'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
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

/** 模块读 ?tab= 与 hash(页签),挂载要带路由;路由留在 lastRouter 供断言。 */
let lastRouter: Router
async function mountModule(
  context: ProjectContext,
  opts: { tab?: string; hash?: string } = {},
) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:projectId/:module', component: { template: '<div/>' } },
      { path: '/profile/exec-configs', component: { template: '<div/>' } },
    ],
  })
  await router.push({
    path: '/projects/7/exec-configs',
    query: opts.tab ? { tab: opts.tab } : {},
    hash: opts.hash ?? '',
  })
  await router.isReady()
  lastRouter = router
  const w = mount(ExecConfigsModule, {
    props: { context },
    global: {
      plugins: [router],
      stubs: { ProjectConfigPanel: true, ProjectCredentialsPanel: true },
    },
  })
  await flushPromises()
  return w
}

/** 四个页签的标签文案(按出现顺序) */
function tabLabels(w: ReturnType<typeof mount>): string[] {
  return w.findAll('[data-testid^="prj-xc-tab-"]').map((b) => b.text())
}

/** 容器能力全开的普通项目(四个页签都在) */
const FULL_CAPS = { project_exec_config: true, project_carry: true, project_credential_pool: true }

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
    }, { capabilities: { project_exec_config: true, project_carry: true } }), { tab: 'carry' })
    const panel = w.find('project-config-panel-stub')
    expect(panel.exists()).toBe(true)
    expect(panel.attributes('canmanagecredential')).toBe('true')
    expect(panel.attributes('canopenbatch')).toBe('false')
    expect(panel.attributes('section')).toBe('carry')
    w.unmount()
  })
})

describe('ExecConfigsModule — 页签与项目凭证直达(多用户执行改造第一批)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([rowOf(1, { isDefault: true })])
  })

  it('普通项目四个页签齐全;缺省落「执行配置」', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }))
    expect(tabLabels(w)).toEqual(['执行配置', '项目凭证', 'Carry', '资源检查'])
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    expect(w.find('project-credentials-panel-stub').exists()).toBe(false)
    w.unmount()
  })

  it('?tab=credentials 直达:页头写明是哪个池,凭证位随 credential.manage', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { tab: 'credentials' })
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-pool-title"]').text()).toBe('订单项目 项目凭证')
    // 两个池的边界写在页头:项目池 vs 个人中心「我的凭证」
    const hint = w.find('[data-testid="prj-cred-pool-hint"]').text()
    expect(hint).toContain('我的凭证')
    expect(hint).toContain('两个池')
    const panel = w.find('project-credentials-panel-stub')
    expect(panel.exists()).toBe(true)
    expect(panel.attributes('canmanage')).toBe('true')
    expect(panel.attributes('project')).toBe('[object Object]')
    // 落在项目凭证页签时不拉执行配置列表
    expect(api.listProjectExecConfigs).not.toHaveBeenCalled()
    w.unmount()
  })

  it('点页签 → ?tab= 随之变化(可复制、可刷新的直达地址)', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }))
    await w.find('[data-testid="prj-xc-tab-credentials"]').trigger('click')
    await flushPromises()
    expect(lastRouter.currentRoute.value.query.tab).toBe('credentials')
    expect(w.find('[data-testid="prj-cred-pool-title"]').exists()).toBe(true)
    await w.find('[data-testid="prj-xc-tab-check"]').trigger('click')
    await flushPromises()
    expect(lastRouter.currentRoute.value.query.tab).toBe('check')
    expect(w.find('project-config-panel-stub').attributes('section')).toBe('check')
    w.unmount()
  })

  it('?tab= 不合法或不可见 → 落首个可见页签', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { tab: 'nope' })
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(true)
    w.unmount()
  })

  it('旧页内锚点仍可深链:#prj-cfg-credentials → 项目凭证;#prj-cfg-drift → Carry;#prj-cfg-slots → 资源检查', async () => {
    const a = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { hash: '#prj-cfg-credentials' })
    expect(a.find('[data-testid="prj-cred-pool-title"]').exists()).toBe(true)
    a.unmount()
    const b = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { hash: '#prj-cfg-drift' })
    expect(b.find('project-config-panel-stub').attributes('section')).toBe('carry')
    b.unmount()
    const c = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { hash: '#prj-cfg-slots' })
    expect(c.find('project-config-panel-stub').attributes('section')).toBe('check')
    c.unmount()
  })

  it('分区 id 全在映射里:公共项目的只读漂移锚点 #prj-cfg-drift-readonly 也落 Carry(不回落首页签)', async () => {
    // 正常项目首页签是「执行配置」—— 映射缺这一条就会落错
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { hash: '#prj-cfg-drift-readonly' })
    expect(w.find('[data-testid="prj-xc-section"]').exists()).toBe(false)
    expect(w.find('project-config-panel-stub').attributes('section')).toBe('carry')
    w.unmount()
  })

  it('公共项目只有 Carry 页签(全局默认只读);不出项目凭证与资源检查', async () => {
    const w = await mountModule(ctxOf({ 'project.read': true }, {
      kind: 'public', capabilities: { project_carry: true },
    }))
    expect(tabLabels(w)).toEqual(['Carry'])
    expect(w.find('project-config-panel-stub').attributes('section')).toBe('carry')
    w.unmount()
  })

  it('私有空间没有项目凭证页签(能力矩阵 project_credential_pool 关)', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, {
      kind: 'private', isDefault: true,
      capabilities: { project_exec_config: true, project_carry: true },
    }))
    expect(tabLabels(w)).toEqual(['执行配置', 'Carry', '资源检查'])
    w.unmount()
  })

  it('同一实例内 Carry → 资源检查(不重新挂载)也要拉资源检查的数据', async () => {
    const projectsApi = await import('@/api/projects')
    const getSlots = vi.spyOn(projectsApi, 'getSlotStatus').mockResolvedValue({
      slots: [{ slot: 'qa', scenarios: ['sc-1'], members: [
        { userId: 1, username: 'u1', displayName: 'U1', bound: true },
      ] }],
    } as never)
    vi.spyOn(projectsApi, 'getInstanceCredentialMatches').mockResolvedValue({
      envId: null, instances: [],
    } as never)
    const carryApi = await import('@/api/carry')
    vi.spyOn(carryApi, 'getDefaults').mockResolvedValue({ '$.a': { value: 'v' } } as never)
    vi.spyOn(carryApi, 'getDrift').mockResolvedValue({
      services: [], plateReachable: true, scope: 'project', scopeId: 7,
    } as never)
    const envApi = await import('@/api/environments')
    vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([] as never)
    const scenApi = await import('@/api/scenario-composer')
    vi.spyOn(scenApi, 'listProjectScenarios').mockResolvedValue({
      items: [], total: 0, page: 1, page_size: 100,
    } as never)
    const context = ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/projects/:projectId/:module', component: { template: '<div/>' } }],
    })
    await router.push('/projects/7/exec-configs?tab=carry')
    await router.isReady()
    lastRouter = router
    const w = mount(ExecConfigsModule, {
      props: { context },
      global: { plugins: [router], stubs: { ProjectCredentialsPanel: true } },
    })
    await flushPromises()
    // Carry 页签:有默认值表,没有装载清单
    expect(w.find('[data-testid="prj-cfg-project-row-0"]').exists()).toBe(true)
    expect(getSlots).not.toHaveBeenCalled()
    // 切到资源检查:装载清单要出现,不能显示成「没有引用」
    await w.find('[data-testid="prj-xc-tab-check"]').trigger('click')
    await flushPromises()
    expect(getSlots).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="prj-slot-qa"]').exists()).toBe(true)
    expect(w.text()).not.toContain('还没有引用任何身份条目')
    w.unmount()
  })

  it('资源检查区的「登记」→ 切到项目凭证页签并带预填(系统与标签);表单关了 → 切回资源检查', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { tab: 'check' })
    w.findComponent(ProjectConfigPanel).vm.$emit('go-credentials', { system: 'fin-service', envId: 7 })
    await flushPromises()
    expect(lastRouter.currentRoute.value.query.tab).toBe('credentials')
    expect(w.find('[data-testid="prj-cred-pool-title"]').exists()).toBe(true)
    const panel = w.findComponent(ProjectCredentialsPanel)
    expect(panel.props('prefill')).toEqual({ system: 'fin-service', envId: 7 })
    // 登记表单关了(保存或取消):回到来源;新登记的账户出现在实例 × 凭证匹配里
    panel.vm.$emit('prefill-done')
    await flushPromises()
    expect(lastRouter.currentRoute.value.query.tab).toBe('check')
    expect(w.find('[data-testid="prj-check-section"]').exists()).toBe(true)
    w.unmount()
  })

  it('带预填进项目凭证页签后自己点别的页签:预填不留着(下次进来不凭空弹登记表单)', async () => {
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, { capabilities: FULL_CAPS }),
      { tab: 'check' })
    w.findComponent(ProjectConfigPanel).vm.$emit('go-credentials', { system: 'fin-service', envId: 7 })
    await flushPromises()
    await w.find('[data-testid="prj-xc-tab-check"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="prj-xc-tab-credentials"]').trigger('click')
    await flushPromises()
    expect(w.findComponent(ProjectCredentialsPanel).props('prefill')).toBeNull()
    w.unmount()
  })
})

describe('ExecConfigsModule — 「深度编辑」入口(P05 切片二,共用编辑器;台账 §3.170)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([
      rowOf(1, { isDefault: true }), rowOf(2),
    ])
  })

  it('每行都有「深度编辑」(读 = 项目成员,不限入口);点了进共用编辑器的项目变体', async () => {
    const w = await mountModule(DEVELOPER)
    expect(w.find('[data-testid="prj-xc-edit-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-xc-edit-2"]').exists()).toBe(true)
    await w.find('[data-testid="prj-xc-edit-2"]').trigger('click')
    await flushPromises()
    expect(lastRouter.currentRoute.value.fullPath)
      .toBe('/profile/exec-configs?projectId=7&configId=2')
    w.unmount()
  })

  it('空态提示指向真实存在的路径(运行弹窗「另存为项目配置」),不再说个人页可复制为项目变体', async () => {
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([])
    const w = await mountModule(ADMIN)
    const hint = w.find('[data-testid="prj-xc-empty"]').text()
    expect(hint).toContain('另存为项目配置')
    expect(hint).not.toContain('复制为项目变体')
    w.unmount()
  })

  it('私有空间的空态不提「另存为项目配置」(另存弹窗的项目档只对协作 / 公共项目开)', async () => {
    vi.mocked(api.listProjectExecConfigs).mockResolvedValue([])
    const w = await mountModule(ctxOf(ADMIN.effectivePermissions, {
      kind: 'private', isDefault: true,
    }))
    const hint = w.find('[data-testid="prj-xc-empty"]').text()
    expect(hint).toContain('新建')
    expect(hint).not.toContain('另存为项目配置')
    w.unmount()
  })
})
