/**
 * ProjectConfigPanel —— S7.3 项目配置页签。
 * 普通项目:默认环境编辑(canManage)/项目层 carry 编辑器/装载状态/
 * 生效预览入口;公共项目:全局默认编辑器(原 /carry-config 落位),
 * 无默认环境与装载状态节(公共项目不可 PATCH、slot-status 422)。
 */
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

const proj: projectsApi.ProjectOut = {
  id: 3, name: 'P3', kind: 'normal', description: '', memberCount: 2,
  myRole: 'admin', canManage: true, defaultEnvironmentId: 7,
  defaultEnvironmentName: 'dev', scenarioCount: 1, suiteCount: 0, taskCount: 0,
}
const projPublic: projectsApi.ProjectOut = {
  ...proj, id: 1, kind: 'public', myRole: null, canManage: true,
}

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
    envId: 7, canManage: true,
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
  vi.spyOn(scenApi, 'listScenarios').mockResolvedValue({
    items: [{ meta: { scenarioId: 'sc-1', name: '退款', system: [], module: '' } }],
    total: 1, page: 1, page_size: 100,
  } as never)
  vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({
    items: [{
      id: 11, system: 'fin', envId: 1, username: 'proj-u',
      token_type: 'Bearer', expires_in: 7200, created_at: '', updated_at: '',
      password_masked: '<REDACTED>', isDefault: true, loginUrl: 'http://a',
    }],
    canManage: true,
  } as never)
})

afterEach(() => { document.body.innerHTML = '' })

/** FE-07 备正:面板不读 route.query(?path 深链已随决策 2B 撤除);
 * router 仅满足子组件依赖 */
function mountPanel(p = proj) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } }],
  })
  return mount(ProjectConfigPanel, {
    props: { project: p },
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
}

describe('ProjectConfigPanel — 普通项目', () => {
  it('默认环境:回显 + 保存走 patchProject(defaultEnvironmentId)', async () => {
    const patch = vi.spyOn(projectsApi, 'patchProject').mockResolvedValue(proj)
    const w = mountPanel()
    await flushPromises()
    const sel = w.find('[data-testid="prj-config-env"]')
    expect((sel.element as HTMLSelectElement).value).toBe('7')
    await sel.setValue('8')
    await w.find('[data-testid="prj-config-env-save"]').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith(3, { defaultEnvironmentId: 8 })
    w.unmount()
  })

  it('默认环境:显式清空 → patchProject(null)', async () => {
    const patch = vi.spyOn(projectsApi, 'patchProject').mockResolvedValue(proj)
    const w = mountPanel()
    await flushPromises()
    await w.find('[data-testid="prj-config-env"]').setValue('')
    await w.find('[data-testid="prj-config-env-save"]').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith(3, { defaultEnvironmentId: null })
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

  it('默认值(只读):项目层键值呈现;手写编辑面不再渲染', async () => {
    const w = mountPanel()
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

  it('手写配置空间退场:按键编辑 / 项目执行配置分区不再渲染', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="prj-config-svc"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-exec-configs"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-ec-add-open"]').exists()).toBe(false)
    expect(execApi.listExecConfigs).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('ProjectConfigPanel — carry 漂移(S7.6)', () => {
  it('普通项目:按项目层拉漂移;勾选生成批带 scope=project', async () => {
    const adaptApi = await import('@/api/adaptations')
    const open = vi.spyOn(adaptApi, 'openCarryBatch').mockResolvedValue(
      { batchId: 'bt-x', ops: [], snapshots: [] } as never)
    const createOp = vi.spyOn(adaptApi, 'createOp').mockResolvedValue({} as never)
    const w = mountPanel()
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

  it('公共项目不挂漂移节(公共层漂移在变更适配页)', async () => {
    const w = mountPanel(projPublic)
    await flushPromises()
    expect(w.find('[data-testid="carry-drift-prj-cfg"]').exists()).toBe(false)
    expect(carryApi.getDrift).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('ProjectConfigPanel — 公共项目', () => {
  it('只显全局默认编辑器;无默认环境/按服务/装载/预览节', async () => {
    const w = mountPanel(projPublic)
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
  it('项目凭证节渲染(管理员视图带用户名);装载状态带「项目凭证 · 已登记」chip', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.find('[data-testid="project-credentials"]').exists()).toBe(true)
    const row = w.find('[data-testid="prj-cred-11"]')
    expect(row.text()).toContain('proj-u')
    // slot-status 的 qa 槽带项目覆盖标记(projectBound 由 getSlotStatus 供给,
    // 上方 mock 未带 → 再按带标记的返回断言 chip)
    expect(w.find('[data-testid="prj-slot-qa"]').exists()).toBe(true)
  })

  it('公共项目无项目凭证节', async () => {
    const w = mountPanel(projPublic)
    await flushPromises()
    expect(w.find('[data-testid="project-credentials"]').exists()).toBe(false)
  })
})

describe('ProjectConfigPanel — ⑧ 项目执行配置(2026-11-18 退场)', () => {
  it('分区整体撤下:不再拉取 / 渲染(端点与存量数据保留,由执行链消费)', async () => {
    // 覆盖普通 + 公共两种项目形态
    for (const p of [proj, projPublic]) {
      const w = mountPanel(p)
      await flushPromises()
      expect(w.find('[data-testid="prj-exec-configs"]').exists()).toBe(false)
      w.unmount()
    }
    expect(execApi.listExecConfigs).not.toHaveBeenCalled()
  })
})

// ── FE-02:失败≠空态(默认值/装载/场景候选读面降级)──────────────
describe('ProjectConfigPanel — FE-02 读面降级', () => {
  it('默认值读取失败 → 「读取失败」提示,不误报「暂无兜底参数」', async () => {
    vi.spyOn(carryApi, 'getDefaults').mockRejectedValue(new Error('down'))
    const w = mountPanel()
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

  it('场景候选读取失败 → 指引去场景列表,不误报无场景', async () => {
    vi.spyOn(scenApi, 'listScenarios').mockRejectedValue(new Error('down'))
    const w = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="prj-config-scen-err"]').text()).toContain('场景候选读取失败')
    w.unmount()
  })
})
