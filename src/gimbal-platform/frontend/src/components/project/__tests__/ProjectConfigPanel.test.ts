/** ProjectConfigPanel —— 项目 Carry 与资源检查面(UPC M4 切片 11:旧
 *  「配置」页签的 Carry 部分收敛进 exec-configs 模块;默认环境节已拆去
 *  settings 模块,写面 PATCH /projects/{id}/settings,旧 PATCH 带
 *  defaultEnvironmentId 现返回 422 —— 环境两用例随拆分迁出本文件,由
 *  modules/__tests__/SettingsModule.test.ts 承接)。
 *  多用户执行改造第一批(台账 §3.99;页面稿 P06):左栏锚点导航撤下,分区按
 *  section 分两组 —— carry = 默认值(只读)+ carry 同步;check = 实例×凭证
 *  匹配 + 身份条目装载 + 生效预览。项目凭证迁到模块的「项目凭证」页签
 *  (见 ExecConfigsModule.test.ts)。公共项目只有 carry(全局默认只读)。 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import ProjectConfigPanel from '@/components/project/ProjectConfigPanel.vue'
import * as projectsApi from '@/api/projects'
import * as carryApi from '@/api/carry'
import * as aliasApi from '@/api/service-aliases'
import * as envApi from '@/api/environments'
import * as scenApi from '@/api/scenario-composer'
import * as credApi from '@/api/project_credentials'
import * as execApi from '@/api/execConfigs'

/** 新建配置表单已随 ⑧ 分区退场;body 查询场景只剩预览弹窗(直接用
 *  document.querySelector)。 */

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

/** 面板 props 已扁平化(UPC M4 切片 11:context 由 ProjectLayout 供给,
 *  面板不再收整只 ProjectOut)。写面的两个位由父级按表 C 传入(授权体系
 *  切片 1g):manage 同时给 credential.manage 与 carry.batch.manage;要分开
 *  测时直接传对象。 */
/** section = 页签分组:carry = 默认值(只读)+ carry 同步;check = 实例×
 *  凭证匹配 + 身份条目装载 + 生效预览。缺省 check(装载 / 预览 / 匹配的
 *  用例多在这一组);carry 类用例显式传 'carry'。 */
type Section = 'carry' | 'check'
const panelProps = (id: number, kind: string, manage = true,
  defaultEnvironmentId: number | null = 7, section: Section = 'check') => ({
  projectId: id, kind, canManageCredential: manage, canOpenBatch: manage,
  defaultEnvironmentId, section,
})

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([
    { id: 7, name: 'dev', description: '', lines: {}, owner_id: null, is_default: true },
    { id: 8, name: 'sit', description: '', lines: {}, owner_id: null, is_default: false },
  ] as never)
  vi.spyOn(execApi, 'listExecConfigs').mockResolvedValue([])
  vi.spyOn(carryApi, 'getDefaults').mockResolvedValue({ '$.a': { value: 'v' } })
  vi.spyOn(carryApi, 'putDefaults').mockResolvedValue({})
  vi.spyOn(carryApi, 'getBindings').mockResolvedValue({ 'fin-service': { '$.a': { value: '1' } } })
  // 三档键选择器选项面(registry C3b):条目注册表 + 主档
  vi.spyOn(aliasApi, 'listAllAliases').mockResolvedValue([
    { aliasName: 'fin-service-uat', baseService: 'fin-service', kind: 'plate',
      slot: 'fin-service-uat', envId: 7, refMode: 'default', refUsername: null,
      display: '', createdAt: '', updatedAt: '' },
  ])
  // 实例 × 凭证匹配(A 级批次 2026-11-18):聚合端点一次拉齐
  // (原 5 路前端拼装下沉;项目池凭证 envId=1 ≠ 标签 7 → 服务端过滤后不进行)
  vi.spyOn(projectsApi, 'getInstanceCredentialMatches').mockResolvedValue({
    envId: 7,
    instances: [{
      system: 'fin', tags: ['dev'], loginUrl: 'http://fin-login', line: 'v2',
      addresses: [{ service: 'fin-service', baseUrl: 'http://fin-api' }],
      projectCredentials: [],
      personalCount: 0,
    }],
  })
  vi.spyOn(carryApi, 'getDrift').mockResolvedValue({
    services: [{ service: 'fin-service', orphaned: ['$.old'], uncovered: [],
      renamedSuggestions: [] }],
    plateReachable: true, scope: 'project', scopeId: 3,
  })
  vi.spyOn(projectsApi, 'getSlotStatus').mockResolvedValue({
    slots: [{
      slot: 'qa', scenarios: ['sc-1'],
      members: [
        { userId: 1, username: 'u1', displayName: 'U1', bound: true },
        { userId: 2, username: 'u2', displayName: 'U2', bound: false },
      ],
    }],
  })
  vi.spyOn(scenApi, 'listProjectScenarios').mockResolvedValue({
    items: [{ meta: { scenarioId: 'sc-1', name: '退款', system: [], module: '' } }],
    total: 1, page: 1, page_size: 100,
  } as never)
  vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({
    items: [{
      id: 11, system: 'fin', envId: 1, username: 'proj-u',
      token_type: 'Bearer', expires_in: 7200, created_at: '', updated_at: '',
      password_masked: '<REDACTED>', isDefault: true, loginUrl: 'http://a',
    }],
  } as never)
  // 检查矩阵(页面稿 P06):批量预检按请求逐条回「就绪」,这里不关心格子的
  // 结论(格子的四态与展开由 ProjectCheckMatrix.test.ts 钉),只求不发真请求
  vi.spyOn(scenApi, 'precheckRun').mockImplementation(async (items) => items.map((it) => ({
    scenarioId: it.scenarioId, schemeId: 'rs-001', found: true, schemeFound: true,
    schemeValid: true, deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  })))
})

afterEach(() => { document.body.innerHTML = '' })

/** FE-07 备正:面板不读 route.query(?path 深链已随决策 2B 撤除);
 * router 仅满足子组件依赖 */
function mountPanel(p: { projectId: number; kind: string; canManageCredential: boolean;
  canOpenBatch: boolean; defaultEnvironmentId: number | null; section: Section }
  = panelProps(3, 'normal')) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } }],
  })
  return mount(ProjectConfigPanel, {
    props: p,
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
}

describe('ProjectConfigPanel — 普通项目', () => {
  it('默认环境节已拆去 settings 模块:两个页签都不渲染环境选择与保存', async () => {
    for (const section of ['carry', 'check'] as const) {
      const w = mountPanel(panelProps(3, 'normal', true, 7, section))
      await flushPromises()
      expect(w.find('[data-testid="prj-config-env"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-config-env-save"]').exists()).toBe(false)
      w.unmount()
    }
  })

  it('左栏锚点导航已撤下(分区归页签):不再渲染 prj-cfg-nav', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-cfg-nav"]').exists()).toBe(false)
    w.unmount()
  })

  it('两个页签各拉各的数据:资源检查不拉默认值,Carry 不拉装载 / 场景候选', async () => {
    const check = mountPanel(panelProps(3, 'normal', true, 7, 'check'))
    await flushPromises()
    expect(projectsApi.getSlotStatus).toHaveBeenCalledTimes(1)
    expect(carryApi.getDefaults).not.toHaveBeenCalled()
    check.unmount()
    vi.mocked(projectsApi.getSlotStatus).mockClear()
    vi.mocked(scenApi.listProjectScenarios).mockClear()
    vi.mocked(scenApi.precheckRun).mockClear()
    const carry = mountPanel(panelProps(3, 'normal', true, 7, 'carry'))
    await flushPromises()
    expect(carryApi.getDefaults).toHaveBeenCalledTimes(1)
    expect(projectsApi.getSlotStatus).not.toHaveBeenCalled()
    expect(scenApi.listProjectScenarios).not.toHaveBeenCalled()
    expect(scenApi.precheckRun).not.toHaveBeenCalled()
    carry.unmount()
  })

  it('检查矩阵在资源检查页签最前:普通项目两列(个人 / 项目),场景取到后各查一列', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="prj-config-panel"] .cfg-body > *').attributes('id'))
      .toBe('prj-cfg-matrix')
    expect(w.find('[data-testid="prj-matrix-cell-sc-1-personal"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-matrix-cell-sc-1-project"]').exists()).toBe(true)
    const calls = vi.mocked(scenApi.precheckRun).mock.calls.map((c) => c[0])
    expect(calls).toEqual([
      [{ scenarioId: 'sc-1', schemeId: 'default', credentialSource: 'personal' }],
      [{ scenarioId: 'sc-1', schemeId: 'default', credentialSource: 'project' }],
    ])
    w.unmount()
  })

  it('私有空间没有项目凭证池:检查矩阵只有「个人凭证」一列,只查这一列', async () => {
    const w = mountPanel({ ...panelProps(3, 'private'), kind: 'private' })
    await flushPromises()
    expect(w.find('[data-testid="prj-matrix-cell-sc-1-personal"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-matrix-cell-sc-1-project"]').exists()).toBe(false)
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(1)
    expect(vi.mocked(scenApi.precheckRun).mock.calls[0][0][0].credentialSource).toBe('personal')
    w.unmount()
  })

  it('公共项目没有资源检查页签的内容:不出检查矩阵,也不查', async () => {
    const w = mountPanel({ ...panelProps(3, 'public'), kind: 'public' })
    await flushPromises()
    expect(w.find('[data-testid="prj-matrix"]').exists()).toBe(false)
    expect(scenApi.precheckRun).not.toHaveBeenCalled()
    w.unmount()
  })

  it('资源检查页签:实例区的「登记」发 go-credentials(由模块切到项目凭证页签)', async () => {
    const w = mountPanel()
    await flushPromises()
    await w.find('[data-testid="prj-inst-reg-fin"]').trigger('click')
    // 载荷 = 实例的系统与当前标签(项目凭证页按它预填登记表单,页面稿 P02)
    expect(w.emitted('go-credentials')).toEqual([[{ system: 'fin', envId: 7 }]])
    w.unmount()
  })

  it('装载状态:成员已绑/未绑 chips 渲染', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-slot-qa"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-slot-qa-1"]').classes()).toContain('ok')
    expect(w.find('[data-testid="prj-slot-qa-2"]').classes()).toContain('miss')
    w.unmount()
  })

  it('生效预览:选场景 → 打开弹框并展示逐值来源', async () => {
    const apiRuns = await import('@/api/runs')
    vi.spyOn(apiRuns, 'previewEffectiveConfig').mockResolvedValue({
      env: { environmentId: 7, environmentSource: 'project' },
      services: { 'fin-service': { url: 'http://x', source: 'deployment' } },
      auths: { qa: { bindingId: 11, system: 'fin-service', envId: null, isDefault: true } },
      missingAuths: [],
      carry: {},
      carryDefaults: {},
    })
    const w = mountPanel()
    await flushPromises()
    await w.find('[data-testid="prj-config-preview-scen"]').setValue('sc-1')
    await w.find('[data-testid="prj-config-preview-go"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="preview-dialog"]')).toBeTruthy()
    expect(document.body.textContent).toContain('项目默认')
    expect(document.body.textContent).toContain('服务注册')
    w.unmount()
  })

  it('默认值(只读):项目层键值呈现;手写编辑面不再渲染(Carry 页签)', async () => {
    const w = mountPanel(panelProps(3, 'normal', true, 7, 'carry'))
    await flushPromises()
    const row = w.find('[data-testid="prj-cfg-project-row-0"]')
    expect(row.exists()).toBe(true)
    expect(row.text()).toContain('$.a')
    expect(row.text()).toContain('v')
    w.unmount()
  })

  it('实例 × 凭证匹配:默认标签下的聚合行 地址/登录口/凭证匹配', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(projectsApi.getInstanceCredentialMatches).toHaveBeenCalledWith(3, 7)
    const row = w.find('[data-testid="prj-inst-row-fin"]')
    expect(row.exists()).toBe(true)
    expect(row.text()).toContain('fin-service')       // 地址(服务→系统归行)
    expect(row.text()).toContain('http://fin-api')
    expect(row.text()).toContain('http://fin-login')
    expect(row.text()).toContain('项目池未登记')       // 项目凭证 envId=1 ≠ 标签 7
    expect(row.text()).toContain('个人池 0 个账户')
    expect(w.find('[data-testid="prj-inst-reg-fin"]').exists()).toBe(true)
    w.unmount()
  })

  it('手写配置空间退场:两个页签都不渲染按键编辑 / 项目执行配置分区', async () => {
    for (const section of ['carry', 'check'] as const) {
      const w = mountPanel(panelProps(3, 'normal', true, 7, section))
      await flushPromises()
      expect(w.find('[data-testid="prj-config-svc"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-exec-configs"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-ec-add-open"]').exists()).toBe(false)
      w.unmount()
    }
    expect(execApi.listExecConfigs).not.toHaveBeenCalled()
  })
})

describe('ProjectConfigPanel — carry 漂移(S7.6)', () => {
  it('普通项目:按项目层拉漂移;勾选生成批带 scope=project', async () => {
    const adaptApi = await import('@/api/adaptations')
    const open = vi.spyOn(adaptApi, 'openCarryBatch').mockResolvedValue(
      { batchId: 'bt-x', ops: [], snapshots: [] } as never)
    const createOp = vi.spyOn(adaptApi, 'createOp').mockResolvedValue({} as never)
    const w = mountPanel(panelProps(3, 'normal', true, 7, 'carry'))
    await flushPromises()
    expect(carryApi.getDrift).toHaveBeenCalledWith({ scope: 'project', projectId: 3 })
    const panel = w.find('[data-testid="carry-drift-prj-cfg"]')
    expect(panel.exists()).toBe(true)
    expect(panel.text()).toContain('孤儿绑定 $.old')
    await panel.find('input[type="checkbox"]').setValue(true)
    await panel.find('[data-action="drift-generate"]').trigger('click')
    await flushPromises()
    expect(open).toHaveBeenCalledWith('fin-service', { scope: 'project', projectId: 3 })
    expect(createOp).toHaveBeenCalledWith('bt-x', {
      opType: 'removeCarryBinding',
      payload: { service: 'fin-service', path: '$.old' },
    })
    w.unmount()
  })

  it('非项目管理员:漂移节只读观测(拉得到漂移,无勾选与生成批)', async () => {
    /** B5 / 动线稿议题 7:后端漂移读 carry.read,成员都看得到;前端渲染面
     *  跟上 —— 以前整节只对 canManage 渲染,普通成员点了导航锚点滚不到。 */
    const adaptApi = await import('@/api/adaptations')
    const open = vi.spyOn(adaptApi, 'openCarryBatch').mockResolvedValue(
      { batchId: 'bt-x', ops: [], snapshots: [] } as never)
    const w = mountPanel(panelProps(3, 'normal', false, 7, 'carry'))
    await flushPromises()
    expect(carryApi.getDrift).toHaveBeenCalledWith({ scope: 'project', projectId: 3 })
    const panel = w.find('[data-testid="carry-drift-prj-cfg"]')
    expect(panel.exists()).toBe(true)
    expect(panel.text()).toContain('孤儿绑定 $.old')
    expect(panel.find('[data-testid="drift-readonly-item"]').exists()).toBe(true)
    expect(panel.find('input[type="checkbox"]').exists()).toBe(false)
    expect(panel.find('[data-action="drift-generate"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cfg-drift-readonly"]').text()).toContain('只读观测')
    expect(open).not.toHaveBeenCalled()
    w.unmount()
  })

  it('两个写面各读各的位:能开批但管不了凭证 → 资源检查无「登记凭证」', async () => {
    const w = mountPanel({
      projectId: 3, kind: 'normal', canManageCredential: false, canOpenBatch: true,
      defaultEnvironmentId: 7, section: 'check',
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-inst-row-fin"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-inst-reg-fin"]').exists()).toBe(false)
    w.unmount()
  })

  it('两个写面各读各的位:能开批但管不了凭证 → Carry 有勾选生成,不挂只读说明', async () => {
    const w = mountPanel({
      projectId: 3, kind: 'normal', canManageCredential: false, canOpenBatch: true,
      defaultEnvironmentId: 7, section: 'carry',
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-cfg-drift-readonly"]').exists()).toBe(false)
    const panel = w.find('[data-testid="carry-drift-prj-cfg"]')
    expect(panel.find('input[type="checkbox"]').exists()).toBe(true)
    expect(panel.find('[data-action="drift-generate"]').exists()).toBe(true)
    w.unmount()
  })

  it('两个写面各读各的位:管得了凭证但开不了批 → 资源检查有「登记凭证」', async () => {
    const w = mountPanel({
      projectId: 3, kind: 'normal', canManageCredential: true, canOpenBatch: false,
      defaultEnvironmentId: 7, section: 'check',
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-inst-reg-fin"]').exists()).toBe(true)
    w.unmount()
  })

  it('两个写面各读各的位:管得了凭证但开不了批 → Carry 漂移只读', async () => {
    const w = mountPanel({
      projectId: 3, kind: 'normal', canManageCredential: true, canOpenBatch: false,
      defaultEnvironmentId: 7, section: 'carry',
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-cfg-drift-readonly"]').exists()).toBe(true)
    const panel = w.find('[data-testid="carry-drift-prj-cfg"]')
    expect(panel.find('input[type="checkbox"]').exists()).toBe(false)
    w.unmount()
  })

  it('公共项目不挂漂移节(公共层漂移在变更适配页)', async () => {
    const w = mountPanel(panelProps(1, 'public', true, 7, 'carry'))
    await flushPromises()
    expect(w.find('[data-testid="carry-drift-prj-cfg"]').exists()).toBe(false)
    expect(carryApi.getDrift).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('ProjectConfigPanel — 公共项目', () => {
  it('只显全局默认视图;无默认环境/按服务/装载/预览节', async () => {
    const w = mountPanel(panelProps(1, 'public', true, 7, 'carry'))
    await flushPromises()
    expect(w.find('[data-testid="prj-config-env"]').exists()).toBe(false)
    // 编辑器 tid 锚:公共项目 = 全局层(prj-cfg-global-* 行),非项目层
    // (getDefaults mock 有一行 → row 锚不依赖 canWrite)
    expect(w.find('[data-testid="prj-cfg-global-row-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cfg-project-row-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-config-svc"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-config-preview-scen"]').exists()).toBe(false)
    // 公共项目不拉装载状态
    expect(projectsApi.getSlotStatus).not.toHaveBeenCalled()
    w.unmount()
  })
})


describe('ProjectConfigPanel — S8 项目凭证/装载项目覆盖', () => {
  it('项目凭证已迁到模块的「项目凭证」页签:本面板两个页签都不再渲染它', async () => {
    for (const section of ['carry', 'check'] as const) {
      const w = mountPanel(panelProps(3, 'normal', true, 7, section))
      await flushPromises()
      expect(w.find('[data-testid="project-credentials"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-cred-11"]').exists()).toBe(false)
      w.unmount()
    }
    expect(credApi.listProjectCredentials).not.toHaveBeenCalled()
  })

  it('装载状态:身份条目装载清单在资源检查页签', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-slot-qa"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('ProjectConfigPanel — ⑧ 项目执行配置(2026-11-18 退场)', () => {
  it('分区整体撤下:不再拉取 / 渲染(端点与存量数据保留,由执行链消费)', async () => {
    // 覆盖普通 + 公共两种项目形态 × 两个页签
    for (const section of ['carry', 'check'] as const) {
      for (const p of [panelProps(3, 'normal', true, 7, section),
                      panelProps(1, 'public', true, 7, section)]) {
        const w = mountPanel(p)
        await flushPromises()
        expect(w.find('[data-testid="prj-exec-configs"]').exists()).toBe(false)
        w.unmount()
      }
    }
    expect(execApi.listExecConfigs).not.toHaveBeenCalled()
  })
})

// ── FE-02:失败≠空态(默认值/装载/场景候选读面降级)──────────────
describe('ProjectConfigPanel — FE-02 读面降级', () => {
  it('默认值读取失败 → 「读取失败」提示,不误报「暂无兜底参数」', async () => {
    vi.spyOn(carryApi, 'getDefaults').mockRejectedValue(new Error('down'))
    const w = mountPanel(panelProps(3, 'normal', true, 7, 'carry'))
    await flushPromises()
    expect(w.get('[data-testid="prj-cfg-project-err"]').text()).toContain('默认值读取失败')
    expect(w.text()).not.toContain('该层暂无兜底参数')
    w.unmount()
  })

  it('装载清单读取失败 → 「读取失败」提示,不误报「还没有引用」', async () => {
    vi.spyOn(projectsApi, 'getSlotStatus').mockRejectedValue(new Error('down'))
    const w = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="prj-slots-err"]').text()).toContain('装载清单读取失败')
    expect(w.text()).not.toContain('项目场景还没有引用任何身份条目')
    w.unmount()
  })

  it('场景候选读取失败 → 指引去场景列表,不误报无场景;检查矩阵同样不查、不说没场景', async () => {
    vi.spyOn(scenApi, 'listProjectScenarios').mockRejectedValue(new Error('down'))
    const w = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="prj-config-scen-err"]').text()).toContain('场景候选读取失败')
    expect(w.get('[data-testid="prj-matrix-scen-err"]').text()).toContain('不代表项目没有场景')
    expect(w.find('[data-testid="prj-matrix-empty"]').exists()).toBe(false)
    expect(scenApi.precheckRun).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('ProjectConfigPanel — 场景候选翻页取全(评审整改 P3-02;台账 §3.172)', () => {
  it('超过 10 页也接着取:矩阵是台账不是下拉,覆盖全部场景;场景多时不自动查并说明请求数', async () => {
    const total = 1050
    vi.spyOn(scenApi, 'listProjectScenarios').mockImplementation(async (_pid, params) => {
      const n = params?.page ?? 1
      const start = (n - 1) * 100
      const count = Math.min(100, total - start)
      return {
        items: Array.from({ length: count }, (_, i) => ({
          meta: { scenarioId: `sc-${start + i + 1}`, name: `场景${start + i + 1}`,
            system: [], module: '' },
        })),
        total, page: n, page_size: 100,
      } as never
    })
    const w = mountPanel()
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(11)
    const idle = w.get('[data-testid="prj-matrix-idle"]').text()
    expect(idle).toContain('1050 个')
    expect(idle).toContain('106 个请求')
    expect(scenApi.precheckRun).not.toHaveBeenCalled()
    w.unmount()
  })


  /** 第 2 页(第一次)停在半路,由用例放行;项目 3 共 350 个场景,项目 4 共 150 个 */
  function pagingMock() {
    const held: { release: (() => void) | null } = { release: null }
    const gate = new Promise<void>((resolve) => { held.release = resolve })
    let heldOnce = false
    vi.spyOn(scenApi, 'listProjectScenarios').mockImplementation(async (pid, params) => {
      const n = params?.page ?? 1
      const total = pid === 3 ? 350 : 150
      if (n === 2 && !heldOnce) {
        heldOnce = true
        await gate
      }
      const start = (n - 1) * 100
      const count = Math.min(100, total - start)
      return {
        items: Array.from({ length: count }, (_, i) => ({
          meta: { scenarioId: `p${pid}-sc-${start + i + 1}`, name: `场景${start + i + 1}`,
            system: [], module: '' },
        })),
        total, page: n, page_size: 100,
      } as never
    })
    return held
  }

  it('卸载后场景候选不再翻页', async () => {
    const held = pagingMock()
    const w = mountPanel()
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(2)   // 第 2 页在途
    w.unmount()
    held.release?.()
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(2)   // 没有第 3 页
  })

  it('换项目后上一项目的翻页作废:不再往下发,晚到的页也不写进来', async () => {
    const held = pagingMock()
    const w = mountPanel()
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(2)   // 项目 3:第 2 页在途
    await w.setProps({ projectId: 4 })
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(4)   // 项目 4 取全 2 页(150 个)
    held.release?.()                                              // 项目 3 的第 2 页此刻才回来
    await flushPromises()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledTimes(4)   // 项目 3 不再翻第 3 页
    const idle = w.get('[data-testid="prj-matrix-idle"]').text()
    expect(idle).toContain('150 个')                              // 清单是项目 4 的
    w.unmount()
  })
})
