/** 执行配置管理页测试(执行配置分层①/③;2026-11-18 注册簿驱动重构 +
 * 表单 v2 级联驱动 + 2026-11-19 表单 v3 carry 退场 + v4 原型改造)—
 * API 全走 mock,载荷与交互流钉住:选中回填 / 新建(行内「换用为」
 * 即成绑定)/保存 / 默认切换 / 复制 / 两步删除 / 409 内联;表单 v2
 * (身份条目表行内换用 + 装载列 + 实例过滤 + 存量绑定节);v3(配置级
 * carry 写面退场 —— 存量只读回写、无任何 carry 编辑控件、枢纽④漂移
 * 撤下);v4(左栏套件列表替代 chip 行 + 节点卡展开/收起 + 虚线追加
 * 节点大卡 + sticky 底栏 + Ping All:地址 ping 与绑定账户拨测的就地
 * 渲染与汇总);③ 枢纽(部署×实例并集矩阵含登录口 / 条目就绪 /
 * 预览)。§8.2 后配置无 env 位 —— 载荷不再带 environmentId。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ExecConfigsView from '@/views/ExecConfigsView.vue'
import { _resetAliasCacheForTest } from '@/utils/alias-cache'
import * as ecApi from '@/api/execConfigs'
import type { ExecConfigRow, SystemSubConfig } from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'
import * as envApi from '@/api/environments'
import * as depApi from '@/api/deployments'
import * as svcApi from '@/api/services'
import type { ServiceList } from '@/api/services'
import * as aliasApi from '@/api/service-aliases'
import type { ServiceAliasRow, AliasPage } from '@/api/service-aliases'
import * as authApi from '@/api/auth_sessions'
import * as scenApi from '@/api/scenario-composer'
import * as credApi from '@/api/project_credentials'
import * as projectsApi from '@/api/projects'
import * as combosApi from '@/api/accountCombos'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { EffectiveConfigPreview, PreviewParticipant } from '@/api/runs'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn(),
}))
vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn(),
  createExecConfig: vi.fn(),
  getExecConfig: vi.fn(),
  updateExecConfig: vi.fn(),
  setDefaultExecConfig: vi.fn(),
  copyExecConfig: vi.fn(),
  deleteExecConfig: vi.fn(),
  execConfigDrift: vi.fn(),
  // 项目变体(共用编辑器,P05 切片二)
  listProjectExecConfigs: vi.fn(),
  createProjectExecConfig: vi.fn(),
  updateProjectExecConfig: vi.fn(),
  setDefaultProjectExecConfig: vi.fn(),
  copyProjectExecConfig: vi.fn(),
  deleteProjectExecConfig: vi.fn(),
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn(),
}))
vi.mock('@/api/deployments', () => ({
  listDeployments: vi.fn(),
  pingDeployment: vi.fn(),
}))
vi.mock('@/api/auth_sessions', () => ({
  listAll: vi.fn(),
  testConnection: vi.fn(),
}))
// 注册簿:主档(listServices)+ 实例行(listInstances,登录口列/实例过滤)
vi.mock('@/api/services', () => ({
  listServices: vi.fn(),
  listInstances: vi.fn(),
}))
// 身份条目注册表:按 {base}(写面身份表)/ {q}(枢纽定向检索)分派
vi.mock('@/api/service-aliases', () => ({
  listAliases: vi.fn(),
  onAliasMutated: vi.fn(),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  listProjectScenarios: vi.fn(),
}))
// 项目变体的凭证池与能力位来源(共用编辑器,P05 切片二)
vi.mock('@/api/project_credentials', () => ({
  listProjectCredentials: vi.fn(),
  testProjectCredential: vi.fn(),
}))
vi.mock('@/api/projects', () => ({ getProjectContext: vi.fn() }))
// 参与者组合(第四步第三片:引用参与者组合 / 提取为组合);个人面不取
vi.mock('@/api/accountCombos', () => ({
  listAccountCombos: vi.fn().mockResolvedValue([]),
  probeComboContext: vi.fn(),
  createAccountCombo: vi.fn(),
  getAccountCombo: vi.fn(),
}))
vi.mock('@/components/runs/EffectivePreviewDialog.vue', () => ({
  default: { name: 'EffectivePreviewDialog', props: ['open', 'inline', 'scenarios',
    'execConfigId', 'envNames'], template: '<div data-testid="ec-preview-dialog" v-if="open"/>' },
}))
// 矩阵预览的「验证场景」走生效预览(第四步第四片);其余导出照旧
const previewMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/runs')>()),
  previewEffectiveConfig: previewMock,
}))

const ec = vi.mocked(ecApi)
const envs = vi.mocked(envApi)
const deps = vi.mocked(depApi)
const combos = vi.mocked(combosApi)

// ── 注册簿布景 ────────────────────────────────────────────────────
// 主档两条服务;条目 fin-service × 3(UAT 2 + SIT 1,供跨环境换用/实例
// 过滤用例)+ crm × 2。
const CATALOG: ServiceList = {
  services: [
    { name: 'fin-service', system: 'fin-service', kind: 'plate', abbr: '',
      description: '交易核心服务', inCatalog: true, createdAt: '', updatedAt: '' },
    { name: 'crm', system: 'crm', kind: 'plate', abbr: '',
      description: '客户关系服务', inCatalog: true, createdAt: '', updatedAt: '' },
  ],
  unregistered: [], plateReachable: true,
}

const ALIASES: ServiceAliasRow[] = [
  { aliasName: 'fin-service.merchant-b', baseService: 'fin-service',
    kind: 'plate', slot: 'fin-service.merchant-b', envId: 2,
    refMode: 'username', refUsername: 'merchant-b',
    display: '', createdAt: '', updatedAt: '' },
  { aliasName: 'merchant-b', baseService: 'fin-service',
    kind: 'plate', slot: 'merchant-b', envId: 2,
    refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
  { aliasName: 'merchant-sit', baseService: 'fin-service',
    kind: 'plate', slot: 'merchant-sit', envId: 1,
    refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
  { aliasName: 'crm.admin', baseService: 'crm',
    kind: 'plate', slot: 'crm.admin', envId: 1,
    refMode: 'username', refUsername: 'admin',
    display: '', createdAt: '', updatedAt: '' },
  { aliasName: 'admin', baseService: 'crm',
    kind: 'plate', slot: 'admin', envId: 1,
    refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
]

function dispatchAliases(params?: { base?: string; q?: string; page_size?: number }): Promise<AliasPage> {
  let items = ALIASES
  if (params?.base) items = items.filter((a) => a.baseService === params.base)
  if (params?.q) items = items.filter((a) => a.aliasName === params.q)
  return Promise.resolve({
    items, total: items.length, page: 1, pageSize: params?.page_size ?? 10,
  })
}

const ROW: ExecConfigRow = {
  id: 7, name: '商户B视角@UAT', isDefault: true, revision: 0,
  systems: [{
    service: 'fin-service',
    bindings: { 'fin-service.merchant-b': 'merchant-b' },
    carryOverrides: { 'merchant.grade': 'B' },
  }],
}

function setup(list: ExecConfigRow[] = [ROW]) {
  ec.listExecConfigs.mockResolvedValue(list)
  envs.listEnvironments.mockResolvedValue([
    { id: 1, name: 'SIT', description: '', lines: {}, owner_id: null, is_default: false },
    { id: 2, name: 'UAT', description: '', lines: {}, owner_id: null, is_default: true },
  ])
  deps.listDeployments.mockResolvedValue([
    { id: 1, baseService: 'fin-service', envId: 2, baseUrl: 'http://uat-fin' },
  ])
  vi.mocked(svcApi.listServices).mockResolvedValue(CATALOG)
  vi.mocked(svcApi.listInstances).mockResolvedValue([])
  vi.mocked(aliasApi.listAliases).mockImplementation(dispatchAliases)
  vi.mocked(authApi.listAll).mockResolvedValue([])
  // Ping All 默认:地址 ping 可达;拨测通过(用例覆盖失败路径)
  vi.mocked(depApi.pingDeployment).mockResolvedValue(
    { ok: true, statusCode: 200, latencyMs: 45, message: 'HTTP 200 · 45ms' })
  vi.mocked(authApi.testConnection).mockResolvedValue(
    { ok: true, status_code: 200, message: '连通成功' })
}

async function mountPage(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div/>' } },
      // 枢纽深链目标:服务注册(矩阵 + 服务子页;身份面入子页)
      { path: '/service-admin', component: { template: '<div/>' } },
      { path: '/service-admin/:alias', component: { template: '<div/>' } },
      { path: '/profile/credentials', component: { template: '<div/>' } },
      // 项目变体横幅上「回到项目的执行配置」的落点
      { path: '/projects/:projectId/exec-configs', component: { template: '<div/>' } },
    ],
  })
  const w = mount(ExecConfigsView, {
    props,
    global: { plugins: [createPinia(), router] },
  })
  await flushPromises()
  return w
}

/** select 的 optgroup → {label: [option values]}(断言换用候选分组) */
function optgroupsOf(el: HTMLSelectElement): Array<[string, string[]]> {
  return [...el.getElementsByTagName('optgroup')].map((g) => [
    g.label,
    [...g.getElementsByTagName('option')].map((o) => o.value),
  ])
}

/** 工作台页签切换(v6:编辑 / 就绪度 / 预览) */
async function openTab(w: Awaited<ReturnType<typeof mountPage>>, tab: string) {
  await w.get(`[data-testid="ec-tab-${tab}"]`).trigger('click')
  await flushPromises()
}

/** 节点进入编辑态(v6:节点卡默认只读,写面控件仅编辑态渲染) */
async function enterEdit(w: Awaited<ReturnType<typeof mountPage>>, i = 0) {
  await w.get(`[data-testid="ec-node-edit-${i}"]`).trigger('click')
  await flushPromises()
}

/** 头卡进入编辑态(v7:名称/说明/标签仅编辑态渲染) */
async function enterMetaEdit(w: Awaited<ReturnType<typeof mountPage>>) {
  await w.get('[data-testid="ec-meta-edit"]').trigger('click')
  await flushPromises()
}

/** 编辑态候选下拉加入一个调用身份(搜索词可选,先筛选再选) */
async function pickAlias(
  w: Awaited<ReturnType<typeof mountPage>>, i: number,
  alias: string, query = '',
) {
  if (query) {
    await w.get(`[data-testid="ec-pick-q-${i}"]`).setValue(query)
    await flushPromises()
  }
  await w.get(`[data-testid="ec-pick-${i}"]`).setValue(alias)
  await flushPromises()
}

describe('ExecConfigsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()   // 条目单源缓存跨用例隔离(alias-cache)
    setup()
  })

  it('首载:默认配置选中 → 只读态已选列表 + 编辑态回填换用值 + 存量 carry 只读', async () => {
    const w = await mountPage()
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).toContain('on')
    // v7:头卡默认只读 —— 名称以文本呈现,input 仅在编辑态
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('商户B视角@UAT')
    expect(w.find('[data-testid="ec-name"]').exists()).toBe(false)
    await enterMetaEdit(w)
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('商户B视角@UAT')
    // 服务 = 主档下拉,回填值命中主档选项
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
      .toBe('fin-service')
    // v6:默认只读态 —— 已选身份紧凑列表可见,写面控件不可见
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-view-slot-0-fin-service.merchant-b"]').text())
      .toContain('merchant-b')
    expect(w.find('[data-testid="ec-idents-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-pick-0"]').exists()).toBe(false)
    // 「编辑」进入写面:已选明细表回显换用值
    await enterEdit(w)
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-idents-0"]').text())
      .toContain('fin-service.merchant-b')
    expect((w.get('[data-testid="ec-swap-0-fin-service.merchant-b"]').element as HTMLSelectElement).value).toBe('merchant-b')
    // v3:存量 carry 只读视图(无编辑控件、无字段面)
    const legacy = w.get('[data-testid="ec-carry-legacy-0"]')
    expect(legacy.text()).toContain('merchant.grade')
    expect(legacy.text()).toContain('B')
    expect(w.find('[data-testid="ec-carryv-0-merchant.grade"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-face-0"]').exists()).toBe(false)
    // 手写拼行按钮全站退场
    expect(w.find('[data-testid="ec-bind-add-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-carry-add-0"]').exists()).toBe(false)
    // 默认配置:无「设为默认」钮,有「默认配置」标
    expect(w.find('[data-testid="ec-set-default"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-is-default"]').exists()).toBe(true)
    w.unmount()
  })

  it('v7 头卡两态:只读呈现名称/说明/标签;编辑态改说明并卡片级保存', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 0,
      description: '商户B端回归主配置', tags: ['UAT', '核心'],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockResolvedValue(META)
    const w = await mountPage()
    // 只读态:名称文本 + 默认徽章 + 标签 chips + 说明;无 input
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('元信息套')
    expect(w.find('[data-testid="ec-is-default"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-meta-tag-UAT"]').text()).toBe('UAT')
    expect(w.get('[data-testid="ec-meta-tag-核心"]').text()).toBe('核心')
    expect(w.get('[data-testid="ec-meta-desc"]').text()).toContain('商户B端回归主配置')
    expect(w.find('[data-testid="ec-name"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-desc"]').exists()).toBe(false)
    // 编辑态:回填 + 改说明 + 卡片级保存(PATCH 只带元信息:条目没动就不
    // 提交 systems,后端缺省 = 保持原样 —— 第七份评审 P1-01)
    await enterMetaEdit(w)
    expect((w.get('[data-testid="ec-desc"]').element as HTMLInputElement).value)
      .toBe('商户B端回归主配置')
    // 动作行在编辑态收起
    expect(w.find('[data-testid="ec-copy"]').exists()).toBe(false)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    // v8.2:取消/保存统一在头卡动作行(底部常驻条撤下)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(21, {
      expectedRevision: 0,
      name: '元信息套', description: '新说明', tags: ['UAT', '核心'],
    })
    expect(toast.success).toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('FE-05 在飞守卫:保存落定前按钮禁用且不双发(create 双击曾双 POST 撞名 409)', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 0,
      description: 'd', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockReset()
    let release!: (v: ExecConfigRow) => void
    ec.updateExecConfig.mockReturnValueOnce(
      new Promise<ExecConfigRow>((r) => { release = r }))
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    const btn = w.get('[data-testid="ec-save"]')
    await btn.trigger('click')
    // saving 态:UI 禁用 + 文案切换
    expect(btn.attributes('disabled')).toBeDefined()
    expect(btn.text()).toContain('保存中')
    // 程序化点击仍会派发事件(VTU dispatchEvent 不看 disabled)——
    // 钉的是 save() 的 saving 早退守卫:不双发 PATCH
    await btn.trigger('click')
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    release(META)
    await flushPromises()
    expect(w.get('[data-testid="ec-save"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('0072 版本 CAS:409 冲突保留未保存草稿并提示服务端当前版本', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 3,
      description: 'd', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockRejectedValueOnce(new ApiError(
      409, 'exec_config_revision_conflict', '执行配置已被其他会话修改',
      { code: 'exec_config_revision_conflict', revision: 4,
        message: '执行配置已被其他会话修改' }))
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('第二会话的修改')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    // 按打开草稿时的版本提交(v3)
    expect(ec.updateExecConfig).toHaveBeenCalledWith(21, expect.objectContaining({
      expectedRevision: 3 }))
    // 第二编辑会话草稿保留:输入值不回滚;提示带服务端当前版本(v4)
    expect((w.get('[data-testid="ec-desc"]').element as HTMLInputElement).value)
      .toBe('第二会话的修改')
    expect(w.get('[data-testid="ec-err"]').text()).toContain('v4')
    expect(w.get('[data-testid="ec-err"]').text()).toContain('草稿已保留')
    expect(toast.success).not.toHaveBeenCalled()
    expect(ec.listExecConfigs).toHaveBeenCalledTimes(1)   // 未重载列表
    w.unmount()
  })

  it('v7/v8.2 取消:放弃全部未保存改动,头卡与节点回到只读态', async () => {
    const META: ExecConfigRow = {
      id: 22, name: '取消套', isDefault: false, revision: 0,
      description: '原说明', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-name"]').setValue('改坏了')
    await enterEdit(w)
    // v8.2:取消 = 放弃全部未保存改动(fillForm 回填),头卡与节点均回默认态
    await w.get('[data-testid="ec-cancel"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('取消套')
    expect(w.find('[data-testid="ec-name"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-idents-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('v7 左栏:标签 chips + 说明副行;搜索命中说明/标签', async () => {
    const META: ExecConfigRow = {
      id: 23, name: '左栏元信息套', isDefault: true, revision: 0,
      description: '商户B端回归主配置', tags: ['UAT', '核心', '回归'],
      systems: [],
    }
    setup([META])
    const w = await mountPage()
    // 行内:默认徽章 + 前 2 枚标签 + +N + 说明
    expect(w.get('[data-testid="ec-list-tag-23-UAT"]').text()).toBe('UAT')
    expect(w.get('[data-testid="ec-list-tag-23-核心"]').text()).toBe('核心')
    expect(w.get('[data-testid="ec-list-row-23"]').text()).toContain('+1')
    expect(w.get('[data-testid="ec-list-desc-23"]').text()).toBe('商户B端回归主配置')
    // 搜索命中标签 / 说明
    await w.get('[data-testid="ec-list-search"]').setValue('回归')
    expect(w.find('[data-testid="ec-list-row-23"]').exists()).toBe(true)
    await w.get('[data-testid="ec-list-search"]').setValue('不存在的词')
    expect(w.find('[data-testid="ec-list-row-23"]').exists()).toBe(false)
    w.unmount()
  })

  it('v4 左栏:套件列表渲染(默认徽章 + 副行计数)+ 点击切换选中', async () => {
    ec.listExecConfigs.mockResolvedValue([
      ROW,
      { id: 9, name: '跨境链路@PRE', isDefault: false, revision: 0, systems: [
        { service: 'crm', bindings: { 'crm.admin': 'admin' }, carryOverrides: {} },
      ] },
    ])
    const w = await mountPage()
    const first = w.get('[data-testid="ec-list-row-7"]')
    expect(first.text()).toContain('商户B视角@UAT')
    // 默认徽章只在 isDefault 行
    expect(first.text()).toContain('默认')
    expect(w.find('[data-testid="ec-list-default-9"]').exists()).toBe(false)
    // 副行:N 服务 · M 换用(自 payload 派生)
    expect(w.get('[data-testid="ec-list-row-9"]').text()).toContain('1 服务 · 1 换用')
    // 搜索过滤(纯前端)
    await w.get('[data-testid="ec-list-search"]').setValue('跨境')
    expect(w.find('[data-testid="ec-list-row-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-list-row-9"]').exists()).toBe(true)
    await w.get('[data-testid="ec-list-search"]').setValue('')
    // 点击切换:选中态与表单跟随
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    expect(w.get('[data-testid="ec-list-row-9"]').classes()).toContain('on')
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).not.toContain('on')
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
      .toBe('crm')
    w.unmount()
  })

  it('v4/v6 节点卡:默认只读已选列表;收起态摘要行 + 展开/收起切换', async () => {
    const w = await mountPage()
    // 默认展开 + 只读:已选列表可见,收起态不可见
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-node-collapsed-0"]').exists()).toBe(false)
    await w.get('[data-testid="ec-node-toggle-0"]').trigger('click')
    // 收起:摘要 = §8.10 圈定集口径(存量推导 = bindings 声明键 1 条;
    // 无账户 → 1 缺装载;注册表 3 行中未圈选 2 行不计)
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(false)
    const fold = w.get('[data-testid="ec-node-collapsed-0"]')
    expect(fold.text()).toContain('1 个身份条目')
    expect(fold.text()).toContain('1 条换用')
    expect(fold.text()).toContain('1 条缺装载')
    // 再点展开恢复只读态
    await w.get('[data-testid="ec-node-toggle-0"]').trigger('click')
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('新建:勾选纳入 → 行上选「换用为」 → POST 载荷(§8.10 圈定集 + §8.2 无 env 位)', async () => {
    const CREATED = { id: 8, name: '新配置', isDefault: false, revision: 0, systems: [] }
    ec.createExecConfig.mockResolvedValue(CREATED)
    const w = await mountPage()
    // 保存后的 reload 返回含新配置的列表(选中新行需要它在列表里)
    ec.listExecConfigs.mockResolvedValue([ROW, CREATED])
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('新配置')
    // v4:虚线追加节点大卡(替代原「+ 添加服务」小钮)
    await w.get('[data-testid="ec-node-add-card"]').trigger('click')
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises() // 该服务条目表懒加载
    // v6:已选列表 + 搜索加入 —— 从候选下拉加入 crm.admin,再在行上选换用
    await pickAlias(w, 0, 'crm.admin')
    expect(w.get('[data-testid="ec-idents-0"]').text()).toContain('crm.admin')
    await w.get('[data-testid="ec-swap-0-crm.admin"]').setValue('admin')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.createExecConfig).toHaveBeenCalledWith({
      name: '新配置',
      description: '',
      tags: [],
      systems: [
        // §8.10 aliases = 圈定集 ∪ 换用目标值(决策 1 阶段 1:绑定换到的
        // 取用条目自动写入圈定,白名单生效时换用目标必在圈内)
        { service: 'crm', aliases: ['crm.admin', 'admin'],
          bindings: { 'crm.admin': 'admin' }, carryOverrides: {} },
      ],
    })
    expect(w.get('[data-testid="ec-list-row-8"]').classes()).toContain('on')
    w.unmount()
  })

  it('编辑保存 → PATCH 载荷(存量 carry 原样回写)+ 成功 toast', async () => {
    ec.updateExecConfig.mockResolvedValue(ROW)
    const w = await mountPage()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(7, {
      expectedRevision: 0,
      name: '商户B视角@UAT',
      description: '',
      tags: [],
      systems: [{
        service: 'fin-service',
        // §8.10:存量行无 aliases → 按 bindings 声明键推导,保存固化;
        // 换用目标 merchant-b 随决策 1 阶段 1 一并写入圈定集
        aliases: ['fin-service.merchant-b', 'merchant-b'],
        bindings: { 'fin-service.merchant-b': 'merchant-b' },
        // 存量 carry 覆盖逐字保留(v3 只读回写)
        carryOverrides: { 'merchant.grade': 'B' },
      }],
    })
    expect(toast.success).toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('脏检查:有未保存改动 → 切换先确认;取消则不切换', async () => {
    ec.listExecConfigs.mockResolvedValue([
      ROW,
      { id: 9, name: '变体', isDefault: false, revision: 0, systems: [] },
    ])
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const w = await mountPage()
    // 改名 → dirty(v7:名称输入在头卡编辑态)
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-name"]').setValue('改过的名字')
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalled()
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).toContain('on')
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('改过的名字')
    // 确认放行 → 切换到变体(头卡回只读态,再进编辑读名称)
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-list-row-9"]').classes()).toContain('on')
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('变体')
    await enterMetaEdit(w)
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('变体')
    w.unmount()
  })

  it('无改动切换不拦截(confirmAction 不调用)', async () => {
    ec.listExecConfigs.mockResolvedValue([
      ROW,
      { id: 9, name: '变体', isDefault: false, revision: 0, systems: [] },
    ])
    const w = await mountPage()
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    w.unmount()
  })

  it('移除服务节点:有绑定先确认;取消则保留,确认则移除', async () => {
    const w = await mountPage()
    // ROW 的 fin-service 节点有 1 条绑定 → 确认弹窗
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalled()
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    // 确认 → 节点移除,底栏保存时 systems 为空
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('移除节点后编辑态不串位:后继节点原位继承被移除节点的写面(回归钉)', async () => {
    const TWO: ExecConfigRow = {
      id: 7, name: '双节点', isDefault: true, revision: 0,
      systems: [
        { service: 'fin-service',
          bindings: { 'fin-service.merchant-b': 'merchant-b' },
          carryOverrides: {} },
        { service: 'crm', bindings: {}, carryOverrides: {} },
      ],
    }
    setup([TWO])
    const w = await mountPage()
    // 节点 0(fin-service)进入编辑态;节点 1(crm)保持只读
    await enterEdit(w, 0)
    expect(w.find('[data-testid="ec-pick-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-pick-1"]').exists()).toBe(false)
    // 移除节点 0(有绑定 → 确认放行)
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    // 原 crm 节点顶到下标 0 —— 不得继承被移除节点的编辑态(写面
    // 控件不渲染);显式进入编辑后才出现
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-pick-0"]').exists()).toBe(false)
    await enterEdit(w, 0)
    expect(w.find('[data-testid="ec-pick-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('设为默认/复制:有未保存改动先确认,取消则不发请求', async () => {
    // 「设为默认」钮只在非默认配置上渲染(v-if="!selected.isDefault")
    ec.listExecConfigs.mockResolvedValue([{ ...ROW, isDefault: false }])
    const COPY = { id: 10, name: '副本', isDefault: false, revision: 0, systems: [] }
    ec.setDefaultExecConfig.mockResolvedValue(
      { id: 7, name: '默认套', isDefault: true, revision: 0, systems: [] })
    ec.copyExecConfig.mockResolvedValue(COPY)
    const w = await mountPage()
    // 节点加入身份 → dirty(设默认/复制钮在头卡只读态动作行,meta
    // 编辑态会将其收起,故用节点编辑制造脏态)
    await enterEdit(w, 0)
    await pickAlias(w, 0, 'merchant-sit')
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await w.get('[data-testid="ec-set-default"]').trigger('click')
    await flushPromises()
    expect(ec.setDefaultExecConfig).not.toHaveBeenCalled()
    // 确认放行 → 设默认照常(收尾整表单回填)
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-set-default"]').trigger('click')
    await flushPromises()
    expect(ec.setDefaultExecConfig).toHaveBeenCalledWith(7)
    // 复制同守卫:重新制造脏态 → 拦截
    await enterEdit(w, 0)
    await pickAlias(w, 0, 'merchant-sit')
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await w.get('[data-testid="ec-copy"]').trigger('click')
    await w.get('[data-testid="ec-copy-name"]').setValue('副本')
    await w.get('[data-testid="ec-copy-ok"]').trigger('click')
    await flushPromises()
    expect(ec.copyExecConfig).not.toHaveBeenCalled()
    w.unmount()
  })

  it('新建后取消 → 回到新建前选中的配置(不落空白工作台)', async () => {
    const w = await mountPage()
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).toContain('on')
    await w.get('[data-testid="ec-new"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-name"]').element).toBeTruthy()   // 新建态
    await w.get('[data-testid="ec-cancel"]').trigger('click')
    await flushPromises()
    // 回选 ROW:左栏高亮复位 + 头卡只读名恢复
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).toContain('on')
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('商户B视角@UAT')
    w.unmount()
  })

  it('存量 carry 含 null:只读视图显式标注,保存载荷 null 不丢真(回归钉)', async () => {
    const NULL_ROW: ExecConfigRow = {
      id: 11, name: '含null配置', isDefault: true, revision: 0,
      systems: [{
        service: 'fin-service',
        bindings: {},
        carryOverrides: { 'merchant.grade': null },
      }],
    }
    setup([NULL_ROW])
    ec.updateExecConfig.mockResolvedValue(NULL_ROW)
    const w = await mountPage()
    await enterEdit(w)
    const legacy = w.get('[data-testid="ec-carry-legacy-0"]')
    expect(legacy.text()).toContain('null(显式)')
    // 写面退场:无 null 开关
    expect(w.find('[data-testid="ec-carry-null-0-merchant.grade"]').exists()).toBe(false)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    // 保存载荷:null 原样保留(执行链照常消费)
    expect(ec.updateExecConfig).toHaveBeenCalledWith(11, {
      expectedRevision: 0,
      name: '含null配置',
      description: '',
      tags: [],
      systems: [{
        service: 'fin-service',
        aliases: [],   // §8.10:无 bindings → 推导空集
        bindings: {},
        carryOverrides: { 'merchant.grade': null },
      }],
    })
    w.unmount()
  })

  it('换用候选按环境 optgroup 分组(跨环境换用 = 换环境机制)', async () => {
    const w = await mountPage()
    await enterEdit(w)
    const sel = w.get('[data-testid="ec-swap-0-fin-service.merchant-b"]').element as HTMLSelectElement
    // 候选 = 该服务全部条目(排除自身)按环境分组,不被实例过滤收窄
    expect(optgroupsOf(sel)).toEqual([
      ['UAT', ['merchant-b']],
      ['SIT', ['merchant-sit']],
    ])
    w.unmount()
  })

  it('存量:声明 ∉ 注册表落存量绑定节;跨服务换用值落存量组,保存不丢', async () => {
    const LEGACY: ExecConfigRow = {
      id: 13, name: '存量配置', isDefault: true, revision: 0,
      systems: [{
        service: 'fin-service',
        bindings: { 'ghost.entry': 'admin', 'fin-service.merchant-b': 'admin' },
        carryOverrides: {},
      }],
    }
    setup([LEGACY])
    ec.updateExecConfig.mockResolvedValue(LEGACY)
    const w = await mountPage()
    await enterEdit(w)
    // 未登记声明条目 → 存量绑定节(手输可改可删,不再提供新增)
    const sec = w.get('[data-testid="ec-legacy-binds-0"]')
    expect((sec.get('[data-testid="ec-bind-0-0"]').element as HTMLInputElement).value)
      .toBe('ghost.entry')
    expect((sec.get('[data-testid="ec-slot-0-0"]').element as HTMLInputElement).value)
      .toBe('admin')
    // 已登记行上的跨服务换用值('admin' 属 crm)→ 存量 optgroup 兜底
    const sel = w.get('[data-testid="ec-swap-0-fin-service.merchant-b"]').element as HTMLSelectElement
    expect(sel.value).toBe('admin')
    expect(optgroupsOf(sel)).toContainEqual(['存量(不在该服务条目表)', ['admin']])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(13, {
      expectedRevision: 0,
      name: '存量配置',
      description: '',
      tags: [],
      systems: [{
        service: 'fin-service',
        // §8.10:存量推导 = bindings 声明键(ghost.entry 未登记也并入 —— 恒视为已纳入)
        // + 换用目标值 admin(决策 1 阶段 1:取用条目自动写入圈定)
        aliases: ['ghost.entry', 'fin-service.merchant-b', 'admin'],
        bindings: { 'ghost.entry': 'admin', 'fin-service.merchant-b': 'admin' },
        carryOverrides: {},
      }],
    })
    w.unmount()
  })

  it('实例过滤(v6):收窄候选集;已选明细不随过滤消失;换用候选不收窄', async () => {
    // fin-service(SIT=1)有实例;UAT 无实例行
    vi.mocked(svcApi.listInstances).mockResolvedValue([
      { system: 'fin-service', envId: 1, envName: 'SIT', groupId: 'g-sit',
        tags: ['SIT'], loginUrl: 'http://sit-login', line: '', note: '',
        updatedAt: null },
    ])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-inst-0"]').setValue('1')
    await flushPromises()
    // 候选 = SIT 且未选 → 只有 merchant-sit(已选行仍在明细表中)
    const pick = w.get('[data-testid="ec-pick-0"]').element as HTMLSelectElement
    expect(optgroupsOf(pick)).toEqual([['SIT', ['merchant-sit']]])
    expect(w.find('[data-testid="ec-ident-0-fin-service.merchant-b"]').exists())
      .toBe(true)
    // 加入 SIT 行后,换用候选仍含全环境条目(跨环境换用不受过滤器影响)
    await pickAlias(w, 0, 'merchant-sit')
    const sel = w.get('[data-testid="ec-swap-0-merchant-sit"]').element as HTMLSelectElement
    expect(optgroupsOf(sel)).toContainEqual(['UAT', ['fin-service.merchant-b', 'merchant-b']])
    w.unmount()
  })

  it('已选明细装载列(§8.3 口径):同标签命中;跨标签唯一默认回落不误报缺', async () => {
    // (fin-service, UAT=2) 唯一默认账户 —— 声明行(username ref)同标签命中;
    // SIT 条目(default ref)按「system 内唯一回落」也命中(0059 默认按
    // (池, system) 唯一,跨标签共用是正常形态 —— 与后端 _pick_one 同口径)
    vi.mocked(authApi.listAll).mockResolvedValue([
      { id: 1, system: 'fin-service', envId: 2, username: 'merchant-b',
        isDefault: true },
    ] as never)
    const w = await mountPage()
    await enterEdit(w)
    // 声明行(fin-service.merchant-b)取用 merchant-b → 已装载
    expect(w.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('已装载')
    // 加入 SIT 行 → 取用自身(default ref)→ 跨标签唯一默认 → 已装载
    await pickAlias(w, 0, 'merchant-sit')
    expect(w.get('[data-testid="ec-ident-0-merchant-sit"]').text())
      .toContain('已装载')
    w.unmount()
  })

  it('缺账户 + 深链:池内无 ref 命中行 → 缺账户,深链按条目坐标预填', async () => {
    // 池内无 fin-service 账户 → 声明行(username ref merchant-b)缺账户
    vi.mocked(authApi.listAll).mockResolvedValue([] as never)
    const w = await mountPage()
    await enterEdit(w)
    expect(w.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('缺账户')
    expect(w.get('[data-testid="ec-ident-auth-fin-service.merchant-b"]')
      .attributes('href')).toBe('/profile/credentials?system=fin-service&envId=2')
    w.unmount()
  })

  it('服务不在主档 → 存量兜底 option 可见,保存不丢', async () => {
    const LEGACY_SVC: ExecConfigRow = {
      id: 12, name: '存量服务配置', isDefault: true, revision: 0,
      systems: [{ service: 'legacy-svc', bindings: {}, carryOverrides: {} }],
    }
    setup([LEGACY_SVC])
    ec.updateExecConfig.mockResolvedValue(LEGACY_SVC)
    const w = await mountPage()
    const sel = w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement
    expect(sel.value).toBe('legacy-svc')
    const legacyOpt = [...sel.options].find((o) => o.value === 'legacy-svc')
    expect(legacyOpt).toBeTruthy()
    expect((legacyOpt!.parentElement as HTMLOptGroupElement).label)
      .toBe('存量(未在主档)')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(12, {
      expectedRevision: 0,
      name: '存量服务配置',
      description: '',
      tags: [],
      systems: [{ service: 'legacy-svc', aliases: [], bindings: {}, carryOverrides: {} }],
    })
    w.unmount()
  })

  it('设为默认 → POST /{id}/default + 刷新', async () => {
    ec.listExecConfigs.mockResolvedValue([
      { id: 7, name: '默认套', isDefault: true, revision: 0, systems: [] },
      { id: 9, name: '变体', isDefault: false, revision: 0, systems: [] },
    ])
    ec.setDefaultExecConfig.mockResolvedValue(
      { id: 9, name: '变体', isDefault: true, revision: 0, systems: [] })
    const w = await mountPage()
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await w.get('[data-testid="ec-set-default"]').trigger('click')
    await flushPromises()
    expect(ec.setDefaultExecConfig).toHaveBeenCalledWith(9)
    expect(ec.listExecConfigs).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('复制为新配置 → copyExecConfig(id, name) 并选中副本', async () => {
    const COPY = { id: 10, name: '副本', isDefault: false, revision: 0, systems: ROW.systems }
    ec.copyExecConfig.mockResolvedValue(COPY)
    const w = await mountPage()
    ec.listExecConfigs.mockResolvedValue([ROW, COPY])
    await w.get('[data-testid="ec-copy"]').trigger('click')
    await w.get('[data-testid="ec-copy-name"]').setValue('副本')
    await w.get('[data-testid="ec-copy-ok"]').trigger('click')
    await flushPromises()
    expect(ec.copyExecConfig).toHaveBeenCalledWith(7, '副本')
    expect(w.get('[data-testid="ec-list-row-10"]').classes()).toContain('on')
    w.unmount()
  })

  it('删除:两步确认 → DELETE 后回落首行', async () => {
    ec.listExecConfigs.mockResolvedValue([
      { id: 7, name: '默认套', isDefault: true, revision: 0, systems: [] },
      { id: 9, name: '变体', isDefault: false, revision: 0, systems: [] },
    ])
    ec.deleteExecConfig.mockResolvedValue(undefined)
    const w = await mountPage()
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await w.get('[data-testid="ec-del"]').trigger('click')
    expect(ec.deleteExecConfig).not.toHaveBeenCalled()
    await w.get('[data-testid="ec-del-ok"]').trigger('click')
    await flushPromises()
    expect(ec.deleteExecConfig).toHaveBeenCalledWith(9)
    expect(w.get('[data-testid="ec-list-row-7"]').classes()).toContain('on')
    w.unmount()
  })

  it('重名 409 → detail.message 内联展示', async () => {
    // FE-08e:http 拦截器归一后错误是 Error(message 含 detail)——
    // 桩改真实形状(旧 response.data.detail 形状在真链路不可达)
    ec.createExecConfig.mockRejectedValue(Object.assign(
      new Error("执行配置名 'x' 已存在"),
      { status: 409, code: 'exec_config_name_exists' }))
    const w = await mountPage()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('x')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-err"]').text())
      .toContain("执行配置名 'x' 已存在")
    w.unmount()
  })

  it('空态:无配置 → 空态文案,无编辑表单', async () => {
    setup([])
    const w = await mountPage()
    expect(w.text()).toContain('暂无执行配置')
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-form-edit"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-set-default"]').exists()).toBe(false)
    w.unmount()
  })

  it('v4 Ping All:地址 ping + 绑定账户拨测,结果就地渲染 + 汇总', async () => {
    // merchant-b(换用条目,ref 默认)在个人池有默认账户(id=5)→ 拨测目标
    vi.mocked(authApi.listAll).mockResolvedValue([
      { id: 5, system: 'fin-service', envId: 2, username: 'merchant-b',
        isDefault: true },
    ] as never)
    // 地址 ping 成功,拨测失败 → 1/2
    vi.mocked(depApi.pingDeployment).mockResolvedValue(
      { ok: true, statusCode: 200, latencyMs: 45, message: 'HTTP 200 · 45ms' })
    vi.mocked(authApi.testConnection).mockResolvedValue(
      { ok: false, status_code: 401, message: '认证失败' })
    const w = await mountPage()
    await openTab(w, 'readiness')
    await w.get('[data-testid="ec-ping-all"]').trigger('click')
    await flushPromises()
    // 目标:配置内服务的部署行(id=1)+ 换用条目解析账户(id=5)
    expect(depApi.pingDeployment).toHaveBeenCalledWith(1)
    expect(authApi.testConnection).toHaveBeenCalledWith(5)
    // 就地渲染:枢纽①地址行 ping 徽章;枢纽②装载行拨测徽章
    expect(w.get('[data-testid="ec-dep-ping-fin-service-2"]').text())
      .toContain('200')
    expect(w.get('[data-testid="ec-slot-probe-merchant-b"]').text())
      .toContain('拨测失败')
    // 汇总 chip + warning toast
    expect(w.get('[data-testid="ec-ping-all-result"]').text()).toBe('1/2 正常')
    expect(toast.warning).toHaveBeenCalledWith('1 项检测失败')
    w.unmount()
  })

  it('v4 Ping All:无部署行且无已装载换用条目 → 不发检测,提示无目标', async () => {
    // crm 无部署行;默认布景无账户(拨测目标空)→ 双目标皆空
    setup([{ id: 14, name: '无目标配置', isDefault: true, revision: 0,
      systems: [{ service: 'crm', bindings: {}, carryOverrides: {} }] }])
    const w = await mountPage()
    await openTab(w, 'readiness')
    await w.get('[data-testid="ec-ping-all"]').trigger('click')
    await flushPromises()
    expect(depApi.pingDeployment).not.toHaveBeenCalled()
    expect(authApi.testConnection).not.toHaveBeenCalled()
    expect(toast.warning).toHaveBeenCalledWith(
      expect.stringContaining('没有可检测的目标'))
    w.unmount()
  })

  it('就绪度页签:地址矩阵就绪 + 条目缺账户预填深链 + 预览页签内嵌', async () => {
    const w = await mountPage()
    await openTab(w, 'readiness')
    // 地址就绪(§8.2 全环境矩阵,部署×实例并集):fin-service 的部署行
    // (UAT=2)逐环境展示,含登录口列
    expect(w.get('[data-testid="ec-hub-deps"]').text()).toContain('登录口')
    const uat = w.get('[data-testid="ec-dep-fin-service-2"]')
    expect(uat.text()).toContain('http://uat-fin')
    expect(uat.text()).toContain('UAT')
    expect(uat.text()).toContain('就绪')
    // 条目缺账户:merchant-b 条目在个人池无 (system, env) 命中 →
    // 缺账户 + /auths 按装载坐标(system+envId)预填直达
    expect(w.get('[data-testid="ec-slot-miss-merchant-b"]').text()).toContain('缺账户')
    expect(w.get('[data-testid="ec-goto-auth-merchant-b"]').attributes('href'))
      .toBe('/profile/credentials?system=fin-service&envId=2')
    // 装载坐标列(建账户的落点)
    expect(w.get('[data-testid="ec-hub-bindings"]').text())
      .toContain('fin-service × UAT · ref 默认')
    // v3:carry 漂移读面撤下(端点保留)
    expect(ec.execConfigDrift).not.toHaveBeenCalled()
    expect(w.find('[data-testid="ec-hub-carry"]').exists()).toBe(false)
    // 预览页签:内嵌 pickable 预览(open 常真,execConfigId = 选定配置)
    await openTab(w, 'preview')
    expect(w.find('[data-testid="ec-preview-dialog"]').exists()).toBe(true)
    w.unmount()
  })

  it('就绪度页签:实例环境无部署行 → 并集出行(缺地址但登录口可见)', async () => {
    // SIT(1) 有 fin-service 实例但无部署地址;部署只有 UAT(2)
    vi.mocked(svcApi.listInstances).mockResolvedValue([
      { system: 'fin-service', envId: 1, envName: 'SIT', groupId: 'g-sit',
        tags: ['SIT'], loginUrl: 'http://sit-login', line: '', note: '',
        updatedAt: null },
    ])
    const w = await mountPage()
    await openTab(w, 'readiness')
    const sit = w.get('[data-testid="ec-dep-fin-service-1"]')
    expect(sit.text()).toContain('SIT')
    expect(sit.text()).toContain('http://sit-login')
    expect(sit.text()).toContain('缺地址')
    expect(w.get('[data-testid="ec-dep-fin-service-2"]').text()).toContain('就绪')
    w.unmount()
  })

  it('就绪度页签:条目 ref 命中个人池账户 → 已装载不出深链缺口', async () => {
    // merchant-b 条目 ref 默认 → (fin-service, UAT=2) 需默认账户
    vi.mocked(authApi.listAll).mockResolvedValue([
      { id: 1, system: 'fin-service', envId: 2, username: 'merchant-b',
        isDefault: true },
    ] as never)
    const w = await mountPage()
    await openTab(w, 'readiness')
    expect(w.find('[data-testid="ec-slot-miss-merchant-b"]').exists()).toBe(false)
    expect(w.text()).toContain('已装载')
    w.unmount()
  })

  it('就绪度页签:default ref 只认 is_default 账户(非默认行不算命中)', async () => {
    vi.mocked(authApi.listAll).mockResolvedValue([
      { id: 1, system: 'fin-service', envId: 2, username: 'merchant-b',
        isDefault: false },
    ] as never)
    const w = await mountPage()
    await openTab(w, 'readiness')
    expect(w.get('[data-testid="ec-slot-miss-merchant-b"]').text()).toContain('缺账户')
    w.unmount()
  })

  it('§8.10 移除已选:一并移除该行换用,保存载荷不含该条目', async () => {
    ec.updateExecConfig.mockResolvedValue(ROW)
    const w = await mountPage()
    await enterEdit(w)
    // 首载:声明行已选(存量推导)+ 换用 merchant-b
    expect(w.find('[data-testid="ec-ident-0-fin-service.merchant-b"]').exists())
      .toBe(true)
    await w.get('[data-testid="ec-unuse-0-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    // 不用即不换:行与换用控件一并消失,回空态提示
    expect(w.find('[data-testid="ec-ident-0-fin-service.merchant-b"]').exists())
      .toBe(false)
    expect(w.find('[data-testid="ec-swap-0-fin-service.merchant-b"]').exists())
      .toBe(false)
    expect(w.find('[data-testid="ec-use-hint"]').exists()).toBe(true)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(7, {
      expectedRevision: 0,
      name: '商户B视角@UAT',
      description: '',
      tags: [],
      systems: [{
        service: 'fin-service',
        aliases: [],   // 圈定集空
        bindings: {},  // 换用随移除一并移除
        carryOverrides: { 'merchant.grade': 'B' },  // 存量 carry 不动
      }],
    })
    w.unmount()
  })

  it('§8.10 就绪度:未换用的所选条目也进装载面板(此前只看换用绑定)', async () => {
    // 圈定 merchant-sit(无换用、无账户)→ 面板出该行 + 缺账户 + 深链
    const CHOSEN: ExecConfigRow = {
      id: 15, name: '圈定无换用', isDefault: true, revision: 0,
      systems: [{ service: 'fin-service', aliases: ['merchant-sit'],
                  bindings: {}, carryOverrides: {} }],
    }
    setup([CHOSEN])
    const w = await mountPage()
    // 编辑页签只读态:已选回显
    expect(w.get('[data-testid="ec-view-slot-0-merchant-sit"]').text())
      .toContain('merchant-sit')
    await openTab(w, 'readiness')
    const row = w.get('[data-testid="ec-slot-row-merchant-sit"]')
    expect(row.text()).toContain('merchant-sit')
    expect(row.text()).not.toContain('换用')
    expect(w.get('[data-testid="ec-slot-miss-merchant-sit"]').text()).toContain('缺账户')
    expect(w.get('[data-testid="ec-goto-auth-merchant-sit"]').attributes('href'))
      .toBe('/profile/credentials?system=fin-service&envId=1')
    w.unmount()
  })

  it('就绪度页签:绑定条目的注册表状态按名定向检索(不再全量拉取)', async () => {
    const w = await mountPage()
    await openTab(w, 'readiness')
    // q = 声明/换用条目精确名;不是 listAllAliases 全量
    expect(vi.mocked(aliasApi.listAliases)).toHaveBeenCalledWith({
      q: 'fin-service.merchant-b', page_size: 10,
    })
    expect(vi.mocked(aliasApi.listAliases)).toHaveBeenCalledWith({
      q: 'merchant-b', page_size: 10,
    })
    // 精确命中 → 无「未登记」flag
    expect(w.find('[data-testid="ec-goto-faces-fin-service.merchant-b"]').exists())
      .toBe(false)
    expect(w.get('[data-testid="ec-hub-bindings"]').text()).toContain('merchant-b')
    w.unmount()
  })

  it('节点卡头:主档说明/系统回显 + 服务子页深链(服务列表页签撤下后归位)', async () => {
    const w = await mountPage()
    const node = w.get('[data-testid="ec-node-0"]')
    expect(node.text()).toContain('fin-service')
    // 说明直读主档(services.description;service-meta 兼容层退役)
    expect(node.text()).toContain('交易核心服务')
    expect(w.get('[data-testid="ec-goto-faces-fin-service"]').attributes('href'))
      .toBe('/service-admin/fin-service?tab=faces&target=service')
    w.unmount()
  })

  it('v6 搜索加入:搜索词过滤候选 → 加入 → 明细行出现 + 保存载荷含新条目', async () => {
    ec.updateExecConfig.mockResolvedValue(ROW)
    const w = await mountPage()
    await enterEdit(w)
    // 搜索 'sit' → 候选只剩 merchant-sit
    await w.get('[data-testid="ec-pick-q-0"]').setValue('sit')
    await flushPromises()
    const pick = w.get('[data-testid="ec-pick-0"]').element as HTMLSelectElement
    expect(optgroupsOf(pick)).toEqual([['SIT', ['merchant-sit']]])
    // 加入 → 明细行出现
    await w.get('[data-testid="ec-pick-0"]').setValue('merchant-sit')
    await flushPromises()
    expect(w.find('[data-testid="ec-ident-0-merchant-sit"]').exists()).toBe(true)
    // 保存载荷:圈定集含新旧两条(存量推导 + 新加入)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(7, {
      expectedRevision: 0,
      name: '商户B视角@UAT',
      description: '',
      tags: [],
      systems: [{
        service: 'fin-service',
        // 末位 = 换用目标值(决策 1 阶段 1 自动写入圈定)
        aliases: ['fin-service.merchant-b', 'merchant-sit', 'merchant-b'],
        bindings: { 'fin-service.merchant-b': 'merchant-b' },
        carryOverrides: { 'merchant.grade': 'B' },
      }],
    })
    w.unmount()
  })

  it('v6 注册表截断:>200 未全量载入 → 提示去服务子页管理', async () => {
    vi.mocked(aliasApi.listAliases).mockResolvedValue({
      items: ALIASES.filter((a) => a.baseService === 'fin-service'),
      total: 300, page: 1, pageSize: 200,
    })
    const w = await mountPage()
    await enterEdit(w)
    expect(w.text()).toContain('注册表超过 200 条未全量载入')
    w.unmount()
  })

  it('就绪度页签:未登记的绑定条目 → 去该服务子页身份条目 tab 登记', async () => {
    vi.mocked(aliasApi.listAliases).mockResolvedValue({
      items: [], total: 0, page: 1, pageSize: 10,
    })
    const w = await mountPage()
    await openTab(w, 'readiness')
    await flushPromises()
    expect(w.get('[data-testid="ec-goto-faces-fin-service.merchant-b"]').attributes('href'))
      .toBe('/service-admin/fin-service?tab=faces&target=service')
    expect(w.get('[data-testid="ec-hub-bindings"]').text()).toContain('✕ 未登记')
    w.unmount()
  })

  it('页签:三页签默认编辑 + 就绪度缺口角标 + 切页签保留表单态', async () => {
    const w = await mountPage()
    // 默认编辑页签:节点卡可见,就绪度/预览不可见;服务列表页签已撤下
    expect(w.get('[data-testid="ec-tab-edit"]').classes()).toContain('on')
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-hub"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-tab-services"]').exists()).toBe(false)
    // 就绪度角标:1 缺账户(merchant-b;地址行就绪)
    const badge = w.get('[data-testid="ec-tab-readiness"] .cnt')
    expect(badge.classes()).toContain('alert')
    expect(badge.text()).toBe('1')
    // 切换页签保留表单态:改名 + 节点进入编辑 → 切回,值仍在
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-name"]').setValue('页签保留名')
    await enterEdit(w)
    await openTab(w, 'readiness')
    await openTab(w, 'edit')
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('页签保留名')
    expect(w.find('[data-testid="ec-idents-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('新建模式不显页签(恒编辑页签内容)', async () => {
    const w = await mountPage()
    await w.get('[data-testid="ec-new"]').trigger('click')
    expect(w.find('[data-testid="ec-tabs"]').exists()).toBe(false)
    // 新建即编辑态:名称输入可用;机制说明已收进页头问号(v8)
    expect(w.find('[data-testid="ec-name"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mech"]').exists()).toBe(false)
    w.unmount()
  })

  it('v8/v8.1 节点状态徽章组统一贴服务选框(未圈选 / 条目·换用·装载同位置)', async () => {
    // 未圈选态
    setup([{ id: 31, name: '未圈定套', isDefault: false, revision: 0,
      systems: [{ service: 'fin-service', aliases: [],
                  bindings: {}, carryOverrides: {} }] }])
    const w = await mountPage()
    const titleRow = w.get('[data-testid="ec-node-0"] .node-title-row')
    expect(titleRow.text()).toContain('未圈选身份')
    expect(w.find('[data-testid="ec-node-unpicked-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-node-0"] .node-status').exists()).toBe(true)
    w.unmount()
    // 有圈定态:条目/换用/装载在同一位置(ROW = 1 条目 · 1 换用 · 1 缺装载)
    setup()
    const w2 = await mountPage()
    const titleRow2 = w2.get('[data-testid="ec-node-0"] .node-title-row')
    expect(titleRow2.text()).toContain('1 条目')
    expect(titleRow2.text()).toContain('1 换用')
    expect(titleRow2.text()).toContain('1 缺装载')
    w2.unmount()
  })
})

describe('FE-02 失败≠空态(旁路/条目面降级)', () => {
  // 条目单源缓存跨用例隔离(alias-cache;本 describe 不经上方 setup)
  beforeEach(() => { _resetAliasCacheForTest() })
  it('旁路四面失败 → 降级横幅点名失败面,不静默伪装空数据', async () => {
    vi.mocked(authApi.listAll).mockRejectedValue(new Error('auth down'))
    vi.mocked(svcApi.listServices).mockRejectedValue(new Error('svc down'))
    vi.mocked(svcApi.listInstances).mockRejectedValue(new Error('inst down'))
    vi.mocked(scenApi.listScenarioOptions).mockRejectedValue(new Error('scen down'))
    const w = await mountPage()
    const banner = w.get('[data-testid="ec-bypass-degraded"]').text()
    expect(banner).toContain('账户(装载判定)')
    expect(banner).toContain('主档(服务选项)')
    expect(banner).toContain('实例(登录口)')
    expect(banner).toContain('场景(预览下拉)')
    w.unmount()
  })

  it('缺槽统计:账户面读取失败的行不算「缺装载」,另计一笔「读取失败」(2026-12-29 外部评审)', async () => {
    vi.mocked(authApi.listAll).mockRejectedValue(new Error('auth down'))
    const w = await mountPage()
    // 头卡:缺装载 0、读取失败 1 —— 此前读不到的行都算缺,一次读取失败多报几条缺
    const meta = w.get('[data-testid="ec-head-meta"]').text()
    expect(meta).toContain('0 条缺装载')
    expect(w.get('[data-testid="ec-head-read-failed"]').text()).toContain('1 条读取失败')
    // 节点摘要:没装载的行是「读取失败」,不是「缺装载」;也不写「装载齐」
    const titleRow = w.get('[data-testid="ec-node-0"] .node-title-row')
    expect(titleRow.text()).toContain('读取失败')
    expect(titleRow.text()).not.toContain('缺装载')
    expect(titleRow.text()).not.toContain('装载齐')
    w.unmount()
    // 账户面正常:没有读取失败那一笔,缺装载照旧数
    vi.mocked(authApi.listAll).mockResolvedValue([])
    const w2 = await mountPage()
    expect(w2.find('[data-testid="ec-head-read-failed"]').exists()).toBe(false)
    expect(w2.get('[data-testid="ec-head-meta"]').text()).toContain('1 条缺装载')
    w2.unmount()
  })

  it('条目面失败 → 节点徽章显「条目读取失败」,不误报「未登记条目」', async () => {
    vi.mocked(aliasApi.listAliases).mockRejectedValue(new Error('alias down'))
    const w = await mountPage()
    expect(w.get('[data-testid="ec-node-alias-err-0"]').text()).toContain('条目读取失败')
    // 就绪度页签:取用条目解析不到 → 「读取失败」而非「未登记」
    await openTab(w, 'readiness')
    expect(w.text()).not.toContain('✕ 未登记')
    w.unmount()
  })
})

describe('第七份评审 P1-01:本页不编辑的键保真(participants / carryRemovals)', () => {
  // 接口建的配置:条目里有本页没有写面的键。后端对 systems 是整体替换,
  // 编辑器装载后不回写就等于清空 —— 此前只改说明都会。
  const FULL: ExecConfigRow = {
    id: 31, name: '接口建的配置', isDefault: false, revision: 0,
    description: '原说明', tags: [],
    systems: [{
      service: 'fin-service', aliases: ['merchant-b'], bindings: {},
      carryOverrides: {}, carryRemovals: ['/headers/legacy'],
      participants: { creator: 'merchant-b' },
    }],
  }
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
    setup([FULL])
    ec.updateExecConfig.mockResolvedValue(FULL)
  })

  it('只改说明 → 不提交 systems(后端缺省 = 保持原样)', async () => {
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig).toHaveBeenCalledWith(31, {
      expectedRevision: 0, name: '接口建的配置', description: '新说明', tags: [],
    })
    w.unmount()
  })

  it('动了条目 → participants / carryRemovals 随 systems 原样回写', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await pickAlias(w, 0, 'merchant-sit')     // 加一个换用:条目变了
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    const body = ec.updateExecConfig.mock.calls[0][1]
    expect(body.systems).toHaveLength(1)
    expect(body.systems?.[0]).toEqual(expect.objectContaining({
      service: 'fin-service',
      participants: { creator: 'merchant-b' },
      carryRemovals: ['/headers/legacy'],
    }))
    w.unmount()
  })

  it('行换了服务 → 整条服务配置替换(装载时带过来的键也不跟着走)', async () => {
    // 第八份评审 P1-02 起,换服务 = 整条替换(有内容先确认,下面一组用例
    // 盯细节);这条守的是其中的「本页不编辑的键不跟着走」
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    const body = ec.updateExecConfig.mock.calls[0][1]
    expect(body.systems?.[0]).toEqual({ service: 'crm', aliases: [], bindings: {}, carryOverrides: {} })
    expect(body.systems?.[0]).not.toHaveProperty('participants')
    expect(body.systems?.[0]).not.toHaveProperty('carryRemovals')
    w.unmount()
  })

  it('取消 → 回到装载时的原样,之后只改说明的保存仍不碰 systems', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    await w.get('[data-testid="ec-cancel"]').trigger('click')
    await flushPromises()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledWith(31, {
      expectedRevision: 0, name: '接口建的配置', description: '新说明', tags: [],
    })
    w.unmount()
  })
})

describe('第四步第三片:引用参与者组合的服务条目(编辑器写面;台账 §3.180)', () => {
  // 项目配置的服务条目可以引用本项目的参与者组合:mode = reference + comboRef +
  // 与组合的差异 overrides,不带 participants。写面在 ParticipantsSourceBlock
  // (自己的用例在 components/exec-configs/__tests__);这里钉视图这一层:装载 →
  // 行态 → 请求体、保存前的本地校验、徽标与只读说明、清单装载与重取、提取
  // 之后的「尚未关联」横幅。第一片时这一段是只读的最小守卫。
  const COMBO: ParticipantComboRow = {
    id: 7, projectId: 7, name: '标准组', description: '', isDefault: false, revision: 3,
    kind: 'participant', system: 'fin-service',
    entries: [{ service: 'fin-service', participants: { maker: 'merchant-b', auditor: 'merchant-sit' } }],
    referenceCount: 0, configReferenceCount: 1,
  }
  const REF: ExecConfigRow = {
    id: 51, name: '引用组合的配置', isDefault: false, revision: 3,
    description: '原说明', tags: [], scope: 'project',
    systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { maker: 'merchant-b' },
    }, {
      service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
      participants: { clerk: 'admin' },
    }],
    capabilities: { edit: true, delete: true, setDefault: true },
  }
  /** 直接配置的条目(提取 / 切换对比用):maker 与组合相同、clerk 仅本配置 */
  const DIRECT: ExecConfigRow = {
    ...REF, id: 52, name: '北京回归',
    systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { maker: 'merchant-b', clerk: 'merchant-sit' },
    }],
  }
  const EXTRACTED: ParticipantComboRow = {
    ...COMBO, id: 9, name: '北京回归 · fin-service', revision: 1,
    entries: [{ service: 'fin-service', participants: { maker: 'merchant-b', clerk: 'merchant-sit' } }],
  }
  const PCTX = {
    id: 7, kind: 'normal',
    effectivePermissions: { 'exec_config.manage': true, 'credential.manage': true },
  }
  const okCtx = {
    projectId: 7, nameExists: false, exactMatch: false, matchingComboId: null,
    entries: [{ service: 'fin-service', alias: 'merchant-b', participantKey: 'maker',
                aliasRegistered: true, baseMatch: true, system: 'fin-service', instanceCount: 1,
                myAccountsLoaded: false, projectAccountsAvailable: true, ok: true }],
  }
  const mountRef = () => mountPage({ projectId: 7 })
  const bodyOf = () => ec.updateProjectExecConfig.mock.calls[0]?.[2]
  const tid = (id: string) => document.querySelector(`[data-testid="${id}"]`) as HTMLElement | null

  function setupProject(list: ExecConfigRow[], combosList: ParticipantComboRow[] = [COMBO]) {
    setup(list)
    ec.listProjectExecConfigs.mockReset().mockResolvedValue(list)
    ec.updateProjectExecConfig.mockReset()
    vi.mocked(projectsApi.getProjectContext).mockReset().mockResolvedValue(PCTX as never)
    vi.mocked(credApi.listProjectCredentials).mockReset().mockResolvedValue({ items: [] } as never)
    vi.mocked(scenApi.listProjectScenarios).mockReset().mockResolvedValue({ total: 0, items: [] } as never)
    combos.listAccountCombos.mockReset().mockResolvedValue(combosList)
    combos.probeComboContext.mockReset().mockResolvedValue(okCtx)
    combos.createAccountCombo.mockReset()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    // 本组有用例把确认改成「取消」:clearAllMocks 不还原实现,这里落回缺省(确认)
    vi.mocked(confirmAction).mockReset().mockResolvedValue(true)
    _resetAliasCacheForTest()
    document.body.innerHTML = ''
    setupProject([REF])
    ec.updateProjectExecConfig.mockResolvedValue({ ...REF, revision: 4 })
  })

  it('徽标带组合名;只读说明点出继承与覆盖;「编辑」可点 —— 进得了编辑态,参与者那一段是引用块', async () => {
    const w = await mountRef()
    expect(combos.listAccountCombos).toHaveBeenCalledWith(7, 'participant')
    expect(w.get('[data-testid="ec-node-ref-0"]').text()).toBe('引用「标准组」')
    const view = w.get('[data-testid="ec-node-ref-view-0"]').text()
    expect(view).toContain('组合「标准组」')
    expect(view).toContain('继承 2 个参与者')
    expect(view).toContain('本配置覆盖:maker → merchant-b')
    // 引用条目不落「未圈选调用身份」那句;直接配置的条目照旧
    expect(view).not.toContain('未圈选调用身份')
    expect(w.get('[data-testid="ec-node-view-1"]').text()).toContain('未圈选调用身份')
    expect(w.find('[data-testid="ec-node-ref-1"]').exists()).toBe(false)

    const edit = w.get('[data-testid="ec-node-edit-0"]')
    expect(edit.attributes('disabled')).toBeUndefined()
    await edit.trigger('click')
    await flushPromises()
    // 圈定 / 换用那一段照常在;参与者那一段 = 来源二选一 + 引用块(继承行只读)
    expect(w.find('[data-testid="ec-pick-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-src-reference"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="ec-ref-item-auditor"]').text()).toContain('merchant-sit')
    expect(w.get('[data-testid="ec-ref-item-maker"]').text()).toContain('本配置覆盖')
    expect(w.find('[data-testid="ec-part-add-0"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-ref-open-combos"]').text()).toContain('编辑共享组合')

    // 收起摘要也点名
    await w.get('[data-testid="ec-node-toggle-0"]').trigger('click')
    expect(w.get('[data-testid="ec-node-ref-fold-0"]').text()).toContain('引用「标准组」')
    w.unmount()
  })

  it('只改说明 → 不提交 systems(引用键不经本页回写)', async () => {
    const w = await mountRef()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateProjectExecConfig).toHaveBeenCalledWith(7, 51, {
      expectedRevision: 3, name: '引用组合的配置', description: '新说明', tags: [],
    })
    w.unmount()
  })

  it('动了别的条目 → 引用条目的三个键原样回写、不带 participants', async () => {
    const w = await mountRef()
    await enterEdit(w, 1)
    await pickAlias(w, 1, 'crm.admin')            // 第二个条目变了
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    const body = bodyOf()
    expect(body?.systems).toHaveLength(2)
    expect(body?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { maker: 'merchant-b' },
    })
    expect(body?.systems?.[1]).toEqual(expect.objectContaining({ participants: { clerk: 'admin' } }))
    w.unmount()
  })

  it('覆盖 → 写进 overrides;恢复继承 → 删掉这条差异', async () => {
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-ref-override-auditor"]').trigger('click')
    await w.get('[data-testid="ec-ref-target-auditor"]').setValue('merchant-b')
    await w.get('[data-testid="ec-ref-restore-maker"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { auditor: 'merchant-b' },
    })
    w.unmount()
  })

  it('直接 → 引用:先出对比(相同 / 仅本配置 / 仅组合),确认才切;取消不变、可退回直接配置', async () => {
    setupProject([DIRECT])
    ec.updateProjectExecConfig.mockResolvedValue({ ...DIRECT, revision: 4 })
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-src-direct"]').attributes('aria-pressed')).toBe('true')
    await w.get('[data-testid="ec-src-reference"]').trigger('click')
    // 选了引用、还没选组合:直接映射先留着(行不显示,块顶说明去留规则)
    expect(w.find('[data-testid="ec-part-0-0"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-ref-kept-note"]').text()).toContain('2 条直接映射先留着')
    await w.get('[data-testid="ec-ref-combo"]').setValue(7)
    expect(w.get('[data-testid="ec-ref-compare"]').text()).toContain('相同(继承)')
    expect(w.get('[data-testid="ec-ref-cmp-clerk"]').text()).toContain('仅本配置')
    expect(w.get('[data-testid="ec-ref-cmp-auditor"]').text()).toContain('仅组合')
    expect(w.get('[data-testid="ec-ref-compare-lost"]').text()).toContain('clerk')
    await w.get('[data-testid="ec-ref-switch-cancel"]').trigger('click')
    expect(w.find('[data-testid="ec-ref-compare"]').exists()).toBe(false)
    await w.get('[data-testid="ec-src-direct"]').trigger('click')      // 退回:映射原样
    expect(w.find('[data-testid="ec-part-0-1"]').exists()).toBe(true)

    // 再来一次,确认切换:相同的不写覆盖 → 不带 overrides 键、不带 participants
    await w.get('[data-testid="ec-src-reference"]').trigger('click')
    await w.get('[data-testid="ec-ref-combo"]').setValue(7)
    await w.get('[data-testid="ec-ref-switch"]').trigger('click')
    expect(w.find('[data-testid="ec-ref-compare"]').exists()).toBe(false)
    // 切过去之后这一条就是引用条目:原有的直接映射不再留痕(收起摘要只说引用)
    await w.get('[data-testid="ec-node-edit-0"]').trigger('click')
    await w.get('[data-testid="ec-node-toggle-0"]').trigger('click')
    const fold = w.get('[data-testid="ec-node-collapsed-0"]').text()
    expect(fold).toContain('引用「标准组」')
    expect(fold).not.toContain('参与者绑定')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7,
    })
    w.unmount()
  })

  it('选了「引用」但还没选组合 → 提交时拦下点名', async () => {
    setupProject([DIRECT])
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-src-reference"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text())
      .toBe('第 1 个服务条目选了「引用参与者组合」,但还没选组合')
    w.unmount()
  })

  it('选了「引用」之后留着没显示的直接行不拦保存(它们不随这一笔提交);退回直接配置时照旧查(自评审整改)', async () => {
    setupProject([DIRECT])
    ec.updateProjectExecConfig.mockResolvedValue({ ...DIRECT, revision: 4 })
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-part-add-0"]').trigger('click')      // 加一行只填了键
    await w.get('[data-testid="ec-part-key-0-2"]').setValue('auditor')
    await w.get('[data-testid="ec-src-reference"]').trigger('click')   // 改走引用:直接行不显示了
    expect(w.find('[data-testid="ec-part-0-2"]').exists()).toBe(false)
    await w.get('[data-testid="ec-save"]').trigger('click')            // 没选组合:拦的是「选组合」,不是那一行
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toBe('第 1 个服务条目选了「引用参与者组合」,但还没选组合')
    await w.get('[data-testid="ec-src-direct"]').trigger('click')      // 退回直接配置:那一行回来了,照旧查
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('没填完整的参与者绑定')
    await w.get('[data-testid="ec-src-reference"]').trigger('click')
    await w.get('[data-testid="ec-ref-combo"]').setValue(7)
    await w.get('[data-testid="ec-ref-switch"]').trigger('click')      // 对比确认切换:原有的直接映射按对比处理完
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)
    expect(bodyOf()?.systems?.[0]).toMatchObject({ mode: 'reference', comboRef: 7 })
    w.unmount()
  })

  it('切换对比里的冲突留作本配置的覆盖(生效映射不变)', async () => {
    setupProject([{ ...DIRECT, systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { maker: 'merchant-sit' },
    }] }])
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-src-reference"]').trigger('click')
    await w.get('[data-testid="ec-ref-combo"]').setValue(7)
    expect(w.get('[data-testid="ec-ref-cmp-maker"]').text()).toContain('冲突')
    await w.get('[data-testid="ec-ref-switch"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { maker: 'merchant-sit' },
    })
    w.unmount()
  })

  it('解除引用:转为直接配置 = 当前生效映射(三个键去掉);或清空重配', async () => {
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-ref-detach"]').trigger('click')
    expect(w.get('[data-testid="ec-ref-detach-box"]').text()).toContain('继承 2 个参与者,本配置覆盖 1 个')
    await w.get('[data-testid="ec-ref-detach-ok"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    const row = bodyOf()?.systems?.[0]
    expect(row).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { maker: 'merchant-b', auditor: 'merchant-sit' },
    })
    expect(row && 'mode' in row).toBe(false)
    w.unmount()

    const c = await mountRef()
    await enterEdit(c, 0)
    await c.get('[data-testid="ec-ref-detach"]').trigger('click')
    await c.get('[data-testid="ec-ref-detach-clear"]').setValue(true)
    await c.get('[data-testid="ec-ref-detach-ok"]').trigger('click')
    await c.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig.mock.calls.at(-1)?.[2]?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
    })
    c.unmount()
  })

  it('移除引用条目:确认里点名引用的是哪一份(与圈定 / 换用同一份判断)', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const w = await mountRef()
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenLastCalledWith(
      expect.stringContaining('引用参与者组合「标准组」'), expect.stringContaining('移除'), expect.anything())
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('孤立的覆盖(组合里已经没有这个参与者)→ 页面点名、拦保存、不调接口;删掉后可存', async () => {
    // 组合改过:没有了 maker,本配置对它的覆盖成了孤立差异
    setupProject([REF], [{ ...COMBO, entries: [{ service: 'fin-service', participants: { auditor: 'merchant-sit' } }] }])
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-item-maker"]').text()).toContain('覆盖已失效')
    await enterEdit(w, 1)
    await pickAlias(w, 1, 'crm.admin')          // 动了别的条目 → 要提交 systems
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text())
      .toBe('第 1 个服务条目对参与者「maker」的覆盖已失效:组合「标准组」在服务 fin-service 上已经没有这些参与者 —— 删掉这些覆盖,或让组合加回')
    await w.get('[data-testid="ec-ref-drop-maker"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)
    expect(bodyOf()?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7,
    })
    w.unmount()
  })

  it('引用的组合不在清单里(已删 / 别的项目)→ 标不可用、只能清空重配;提交 systems 时拦下点名', async () => {
    setupProject([REF], [])
    const w = await mountRef()
    expect(w.get('[data-testid="ec-node-ref-view-0"]').text()).toContain('不可用')
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-missing"]').text()).toContain('#7 不存在')
    await w.get('[data-testid="ec-ref-detach"]').trigger('click')
    expect(w.get('[data-testid="ec-ref-detach-keep"]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid="ec-ref-detach-cancel"]').trigger('click')
    await enterEdit(w, 1)
    await pickAlias(w, 1, 'crm.admin')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text())
      .toBe('第 1 个服务条目引用的参与者组合 #7 不存在,或不是本项目的组合 —— 改选其他组合,或解除引用')
    w.unmount()
  })

  it('组合没有本服务的映射 → 提交时拦下(这一条运行时会全部落缺口)', async () => {
    setupProject([REF], [{ ...COMBO, entries: [{ service: 'crm', participants: { ops: 'admin' } }] }])
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-no-service"]').text()).toContain('全部落缺口')
    expect(w.find('[data-testid="ec-ref-override-auditor"]').exists()).toBe(false)   // 继承表不出(没有可继承的)
    await enterEdit(w, 1)
    await pickAlias(w, 1, 'crm.admin')                                        // 动了别的条目 → 要提交 systems
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('没有服务 fin-service 的参与者映射')
    w.unmount()
  })

  it('清单没取到时页面不判:后端写闸的话原样上屏、草稿保留', async () => {
    combos.listAccountCombos.mockRejectedValue(new Error('网络不通'))
    ec.updateProjectExecConfig.mockRejectedValue(new ApiError(
      422, 'exec_config_override_orphaned',
      '组合「标准组」在 fin-service 上没有参与者 maker;覆盖只能针对组合里声明的参与者',
      { service: 'fin-service', comboId: 7, participants: ['maker'] }))
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-combos-err"]').text()).toContain('读取失败')
    await enterEdit(w, 1)
    await pickAlias(w, 1, 'crm.admin')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)      // 页面没拦(清单没取到)
    expect(w.get('[data-testid="ec-err"]').text()).toContain('覆盖只能针对组合里声明的参与者')
    expect(w.get('[data-testid="ec-node-ref-0"]').text()).toBe('引用「#7」')   // 草稿还在
    w.unmount()
  })

  it('清单读取失败:引用块里错误行 + 重试;只改说明的保存不经手它', async () => {
    combos.listAccountCombos.mockRejectedValueOnce(new Error('网络不通'))
    const w = await mountRef()
    expect(w.get('[data-testid="ec-node-ref-view-0"]').text()).toContain('组合清单未取到')
    await enterEdit(w, 0)
    expect(w.find('[data-testid="ec-ref-combos-err"]').exists()).toBe(true)
    await w.get('[data-testid="ec-ref-combos-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ec-ref-combos-err"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-ref-item-maker"]').text()).toContain('merchant-b')
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig)
      .toHaveBeenCalledWith(7, 51, expect.objectContaining({ description: '新说明' }))
    w.unmount()
  })

  it('「提取为组合」只在条目有完整绑定、且在项目里才给:没有绑定 / 只填了一栏的不出', async () => {
    setupProject([{ ...DIRECT, systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }] }])
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.find('[data-testid="ec-extract"]').exists()).toBe(false)
    await w.get('[data-testid="ec-part-add-0"]').trigger('click')
    await w.get('[data-testid="ec-part-key-0-0"]').setValue('maker')
    expect(w.find('[data-testid="ec-extract"]').exists()).toBe(false)      // 只填了键:不算
    const options = w.get('[data-testid="ec-part-target-0-0"]').findAll('option')
      .map((o) => (o.element as HTMLOptionElement).value).filter(Boolean)
    await w.get('[data-testid="ec-part-target-0-0"]').setValue(options[0]!)
    expect(w.find('[data-testid="ec-extract"]').exists()).toBe(true)
    w.unmount()
  })

  it('去组合页改了共享组合、回来重取:修订变了的点名,继承行按新修订显示、本配置的覆盖不变', async () => {
    // 另一套也引用这份组合:换过去时修订起点从装载这一刻记起,不出「已更新」的提示
    const OTHER: ExecConfigRow = { ...REF, id: 53, name: '后来打开的' }
    setupProject([REF, OTHER])
    const w = await mountRef()
    await enterEdit(w, 0)
    expect(w.find('[data-testid="ec-ref-rev-note"]').exists()).toBe(false)
    combos.listAccountCombos.mockResolvedValue([{
      ...COMBO, revision: 4,
      entries: [{ service: 'fin-service', participants: { maker: 'merchant-b2', auditor: 'merchant-sit' } }],
    }])
    await w.get('[data-testid="ec-ref-refresh"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-ref-rev-note"]').text()).toContain('r3 → r4')
    const maker = w.get('[data-testid="ec-ref-item-maker"]').text()
    expect(maker).toContain('merchant-b2')     // 组合里的值(新修订)
    expect(maker).toContain('本配置覆盖')      // 本配置的覆盖不变

    await w.get('[data-testid="ec-list-row-53"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-meta-name"]').text()).toContain('后来打开的')
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-item-maker"]').text()).toContain('merchant-b2')
    expect(w.find('[data-testid="ec-ref-rev-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('窗口重新可见时重取组合清单(修改共享资源返回后检查修订)', async () => {
    const w = await mountRef()
    const before = combos.listAccountCombos.mock.calls.length
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(combos.listAccountCombos.mock.calls.length).toBe(before + 1)
    w.unmount()
  })

  it('个人配置不能引用:那一档禁用并说明;不取组合清单、不给提取', async () => {
    setup([ROW])                               // 个人面
    const w = await mountPage()
    expect(combos.listAccountCombos).not.toHaveBeenCalled()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-src-reference"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="ec-src-note"]').text()).toContain('个人配置不能引用参与者组合')
    expect(w.find('[data-testid="ec-extract"]').exists()).toBe(false)
    w.unmount()
  })

  it('提取为组合:探测 → 创建 → 本服务改为引用(不自动保存);保存后才关联、横幅撤掉', async () => {
    setupProject([DIRECT], [])
    // 保存后的回包与重取到的清单:这一条已是引用条目(与真实回包同形)
    const SAVED: ExecConfigRow = {
      ...DIRECT, revision: 4,
      systems: [{
        service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
        mode: 'reference', comboRef: 9,
      }],
    }
    ec.updateProjectExecConfig.mockResolvedValue(SAVED)
    ec.listProjectExecConfigs.mockResolvedValueOnce([DIRECT]).mockResolvedValue([SAVED])
    combos.createAccountCombo.mockResolvedValue(EXTRACTED)
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-extract"]').trigger('click')
    await flushPromises()
    expect(tid('exc-service')?.textContent).toContain('fin-service')
    expect(tid('exc-mapping')?.textContent).toContain('clerk → merchant-sit')
    expect((tid('exc-name') as HTMLInputElement | null)?.value).toBe('北京回归 · fin-service')
    tid('exc-confirm')?.click()
    await flushPromises()
    const entries = [{ service: 'fin-service', participants: { maker: 'merchant-b', clerk: 'merchant-sit' } }]
    expect(combos.probeComboContext).toHaveBeenCalledWith(7, {
      name: '北京回归 · fin-service', kind: 'participant', entries,
    })
    expect(combos.createAccountCombo).toHaveBeenCalledWith(7, {
      name: '北京回归 · fin-service', description: '', kind: 'participant', entries,
    })
    // 条目切过去了(建成的行当场并进清单:引用块认得它);不自动保存
    expect(w.get('[data-testid="ec-node-ref-0"]').text()).toBe('引用「北京回归 · fin-service」')
    expect(w.get('[data-testid="ec-ref-item-clerk"]').text()).toContain('merchant-sit')
    expect(w.get('[data-testid="ec-ref-pending"]').text()).toContain('尚未关联')
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[0]).toEqual({
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 9,
    })
    // 保存成功 → 回填、横幅撤掉(再进编辑态也不在 —— 引用块只在编辑态渲染,
    // 收起时看不见不算数)
    expect(w.find('[data-testid="ec-ref-pending"]').exists()).toBe(false)
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-ref-item-clerk"]').text()).toContain('merchant-sit')
    expect(w.find('[data-testid="ec-ref-pending"]').exists()).toBe(false)
    w.unmount()
  })

  it('提取时保存正在途:等保存落地(收尾重装表单)之后再把这一条切过去,不丢用户的选择(自评审整改)', async () => {
    setupProject([DIRECT], [])
    let release!: (v: ExecConfigRow) => void
    ec.updateProjectExecConfig.mockImplementationOnce(
      () => new Promise<ExecConfigRow>((res) => { release = res }))
    combos.createAccountCombo.mockResolvedValue(EXTRACTED)
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-save"]').trigger('click')            // 保存:PATCH 在途
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-extract"]').trigger('click')         // 在途时打开提取,提交(勾着「改为引用」)
    await flushPromises()
    tid('exc-confirm')?.click()
    await flushPromises()
    expect(combos.createAccountCombo).toHaveBeenCalledTimes(1)
    release({ ...DIRECT, revision: 4 })                               // 保存落地:回填重装了表单
    await flushPromises()
    await enterEdit(w, 0)
    expect(w.get('[data-testid="ec-node-ref-0"]').text()).toBe('引用「北京回归 · fin-service」')
    expect(w.get('[data-testid="ec-ref-item-clerk"]').text()).toContain('merchant-sit')
    expect(w.get('[data-testid="ec-ref-pending"]').text()).toContain('尚未关联')
    w.unmount()
  })

  it('提取后保存失败:横幅留着(重试保存即关联);不勾「改为引用」只建组合', async () => {
    setupProject([DIRECT], [])
    ec.updateProjectExecConfig.mockRejectedValue(new ApiError(409, 'exec_config_revision_conflict', '冲突', { revision: 9 }))
    combos.createAccountCombo.mockResolvedValue(EXTRACTED)
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-extract"]').trigger('click')
    await flushPromises()
    tid('exc-confirm')?.click()
    await flushPromises()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('其他会话修改')
    expect(w.get('[data-testid="ec-ref-pending"]').text()).toContain('尚未关联')
    w.unmount()

    combos.createAccountCombo.mockClear()
    const c = await mountRef()
    await enterEdit(c, 0)
    await c.get('[data-testid="ec-extract"]').trigger('click')
    await flushPromises()
    ;(tid('exc-switch') as HTMLInputElement | null)?.click()      // 不改为引用
    tid('exc-confirm')?.click()
    await flushPromises()
    expect(combos.createAccountCombo).toHaveBeenCalledTimes(1)
    expect(c.find('[data-testid="ec-node-ref-0"]').exists()).toBe(false)
    expect(c.find('[data-testid="ec-part-0-0"]').exists()).toBe(true)
    c.unmount()
  })

  it('提取:同名同内容 → 复用那一份(不建);清单重取后引用块认得它', async () => {
    setupProject([DIRECT], [])
    combos.probeComboContext.mockResolvedValue({ ...okCtx, nameExists: true, exactMatch: true, matchingComboId: 7 })
    combos.listAccountCombos.mockReset()
      .mockResolvedValueOnce([])                                     // 首取:没有
      .mockResolvedValue([{ ...COMBO, entries: EXTRACTED.entries }])  // 提取后重取:有那一份
    const w = await mountRef()
    await enterEdit(w, 0)
    await w.get('[data-testid="ec-extract"]').trigger('click')
    await flushPromises()
    tid('exc-confirm')?.click()
    await flushPromises()
    expect(combos.createAccountCombo).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-node-ref-0"]').text()).toBe('引用「标准组」')
    expect(w.get('[data-testid="ec-ref-pending"]').text()).toContain('尚未关联')
    w.unmount()
  })
})

describe('第四步第四片:矩阵预览(编辑器页签;台账 §3.181)', () => {
  // 页面稿 P05 操作表「切换矩阵」:按「参与者 × 系统」看一份配置,格内一行一个基础服务;
  // 它是配置的视图(映射层 = 当前草稿),点格子 / 补齐回编辑器。组件自己的用例在
  // components/exec-configs/__tests__;这里钉视图这一层:页签、草稿即时、回编辑器与
  // 补齐的三条路(服务在 / 不在 / 引用条目)、脏草稿与保存后重验、没有管理权、T05。
  /** 主档:三个系统各一个基础服务(列 = 系统,与服务名不同,才看得出是按系统聚的) */
  const MX_CATALOG: ServiceList = {
    services: [
      { name: 'fin-service', system: 'ERP', kind: 'plate', abbr: '', description: '',
        inCatalog: true, createdAt: '', updatedAt: '' },
      { name: 'crm', system: 'CRM', kind: 'plate', abbr: '', description: '',
        inCatalog: true, createdAt: '', updatedAt: '' },
      { name: 'wms', system: 'WMS', kind: 'plate', abbr: '', description: '',
        inCatalog: true, createdAt: '', updatedAt: '' },
    ],
    unregistered: [], plateReachable: true,
  }
  const alias = (base: string, name: string): ServiceAliasRow => ({
    aliasName: name, baseService: base, kind: 'plate', slot: name, envId: 1,
    refMode: 'default', refUsername: null, display: '', createdAt: '', updatedAt: '',
  })
  const MX_ALIASES = [
    alias('fin-service', 'merchant-b'), alias('fin-service', 'merchant-bj'),
    alias('fin-service', 'merchant-c'), alias('fin-service', 'merchant-sit'),
    alias('crm', 'admin'), alias('wms', 'keeper-a'),
  ]
  const COMBO: ParticipantComboRow = {
    id: 7, projectId: 7, name: '标准组', description: '', isDefault: false, revision: 3,
    kind: 'participant', system: 'ERP',
    entries: [{ service: 'fin-service', participants: { maker: 'merchant-b', seller2: 'merchant-c', auditor: 'merchant-sit' } }],
    referenceCount: 0, configReferenceCount: 1,
  }
  /** 两位销售员:maker(制单人)与 seller2(另一位销售员)—— 同角色、不同的参与者 */
  const CFG: ExecConfigRow = {
    id: 51, name: '订单回归', isDefault: false, revision: 3,
    description: '原说明', tags: [], scope: 'project',
    systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { maker: 'merchant-bj' },
    }, {
      service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
      participants: { clerk: 'admin' },
    }],
    capabilities: { edit: true, delete: true, setDefault: true },
  }
  const PCTX = {
    id: 7, kind: 'normal',
    effectivePermissions: { 'exec_config.manage': true, 'credential.manage': true },
  }
  const mountRef = () => mountPage({ projectId: 7 })
  const get = (w: Awaited<ReturnType<typeof mountPage>>, id: string) =>
    w.get(`[data-testid="${id}"]`)
  const val = (w: Awaited<ReturnType<typeof mountPage>>, id: string) =>
    (get(w, id).element as HTMLInputElement).value
  const pRow = (key: string, display: string, service: string, identity: string | null,
                steps: number[], account?: string): PreviewParticipant => ({
    key, display, service, label: `p-${key}-${service}`, identity, steps, hooks: [],
    source: identity ? 'exec_config' : null,
    account: account ? { id: 1, username: account, envId: 1, isDefault: true } : null,
  })
  const okPreview = (participants: PreviewParticipant[]): EffectiveConfigPreview => ({
    env: { environmentId: 1, environmentSource: 'identities' },
    services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
    execConfigId: 51, execConfigSource: 'project', participants,
  })

  function setupMx(list: ExecConfigRow[] = [CFG], combosList: ParticipantComboRow[] = [COMBO]) {
    setup(list)
    ec.listProjectExecConfigs.mockReset().mockResolvedValue(list)
    ec.updateProjectExecConfig.mockReset()
    vi.mocked(projectsApi.getProjectContext).mockReset().mockResolvedValue(PCTX as never)
    vi.mocked(credApi.listProjectCredentials).mockReset().mockResolvedValue({ items: [] } as never)
    vi.mocked(scenApi.listProjectScenarios).mockReset()
      .mockResolvedValue({ total: 1, items: [{ meta: { scenarioId: 'sc-p1', name: '订单全流程' } }] } as never)
    combos.listAccountCombos.mockReset().mockResolvedValue(combosList)
    vi.mocked(svcApi.listServices).mockResolvedValue(MX_CATALOG)
    vi.mocked(aliasApi.listAliases).mockImplementation((params) => {
      let items = MX_ALIASES
      if (params?.base) items = items.filter((a) => a.baseService === params.base)
      return Promise.resolve({ items, total: items.length, page: 1, pageSize: 200 })
    })
    previewMock.mockReset()
  }
  const bodyOf = () => ec.updateProjectExecConfig.mock.calls[0]?.[2]

  beforeEach(() => {
    vi.mocked(confirmAction).mockReset().mockResolvedValue(true)
    setupMx()
    ec.updateProjectExecConfig.mockResolvedValue({ ...CFG, revision: 4 })
  })

  it('页签「矩阵预览」排在「编辑配置」之后;进去是表 —— 列 = 系统、行 = 参与者,直接 / 继承 / 覆盖(引用条目按组合展开)', async () => {
    const w = await mountRef()
    expect(w.findAll('[data-testid="ec-tabs"] .tab').map((t) => t.attributes('data-testid')).slice(0, 2))
      .toEqual(['ec-tab-edit', 'ec-tab-matrix'])
    expect(w.find('[data-testid="ec-matrix"]').exists()).toBe(false)     // 没进去不渲染
    await openTab(w, 'matrix')
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-col-ERP"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-col-CRM"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-col-WMS"]').exists()).toBe(false)  // 配置里没有 WMS
    expect(w.findAll('[data-testid^="ec-mx-row-"]').map((r) => r.attributes('data-testid')))
      .toEqual(['ec-mx-row-maker', 'ec-mx-row-seller2', 'ec-mx-row-auditor', 'ec-mx-row-clerk'])
    expect(get(w, 'ec-mx-line-maker-fin-service-overridden').text()).toContain('merchant-bj')
    expect(get(w, 'ec-mx-line-seller2-fin-service-inherited').text()).toContain('merchant-c')
    expect(get(w, 'ec-mx-line-clerk-crm-direct').text()).toContain('admin')
    expect(get(w, 'ec-mx-scenario').text()).toContain('订单全流程')
    expect(previewMock).not.toHaveBeenCalled()                           // 没选场景不验
    w.unmount()
  })

  it('草稿改了矩阵即时跟着变(不保存):在编辑页签加一条绑定,回矩阵就看到', async () => {
    const w = await mountRef()
    await enterEdit(w, 1)                     // crm 这一条
    await get(w, 'ec-part-add-1').trigger('click')
    await get(w, 'ec-part-key-1-1').setValue('boss')
    await get(w, 'ec-part-target-1-1').setValue('admin')
    await openTab(w, 'matrix')
    expect(get(w, 'ec-mx-row-boss').text()).toContain('boss')
    expect(get(w, 'ec-mx-line-boss-crm-direct').text()).toContain('admin')
    expect(w.find('[data-testid="ec-mx-dirty"]').exists()).toBe(false)   // 没选验证场景,不说那句
    expect(ec.updateProjectExecConfig).not.toHaveBeenCalled()
    w.unmount()
  })

  it('点映射行 = 回编辑页签那一条:收着的也展开,并进编辑态', async () => {
    const w = await mountRef()
    await get(w, 'ec-node-toggle-0').trigger('click')                      // 先把那一条收起
    expect(w.find('[data-testid="ec-node-collapsed-0"]').exists()).toBe(true)
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-open-maker-fin-service').trigger('click')
    await flushPromises()
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    expect(w.find('[data-testid="ec-matrix"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-node-collapsed-0"]').exists()).toBe(false)   // 展开了
    expect(get(w, 'ec-ref-item-maker').text()).toContain('merchant-b')     // 引用块开着
    expect(w.find('[data-testid="ec-fix-hint"]').exists()).toBe(false)     // 只是去看,不留话
    w.unmount()
  })

  it('补齐(服务在配置里):回编辑页签、那一条进编辑态、参与者键预填进一条新行、顶部留一句;选了条目保存就带上', async () => {
    // 办事员那一行的服务键是别名式的(crm-admin):折回基础服务 crm,不另起一列
    previewMock.mockResolvedValue(okPreview([
      pRow('clerk', '办事员', 'crm-admin', 'admin', [1], 'u_clerk'),
      pRow('boss', '主管', 'crm', null, [2]),
    ]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledWith({ scenarioId: 'sc-p1', execConfigId: 51 })
    expect(get(w, 'ec-mx-count').text()).toBe('使用 2 项,共 4 项')
    expect(w.find('[data-testid="ec-mx-col-crm-admin"]').exists()).toBe(false)
    expect(get(w, 'ec-mx-cell-clerk-CRM').text()).toContain('账户 u_clerk')
    await get(w, 'ec-mx-gapfix-boss-crm').trigger('click')
    await flushPromises()
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    expect(val(w, 'ec-part-key-1-1')).toBe('boss')                        // 预填了键
    expect(get(w, 'ec-fix-hint').text()).toContain('参与者「boss」在服务 crm 上还没匹配')
    expect(get(w, 'ec-fix-hint').text()).toContain('选一个身份条目')
    // 回矩阵:选中的场景还在、自动重验;再点一次「补齐」不重复预填,话照留
    await openTab(w, 'matrix')
    expect(val(w, 'ec-mx-scenario')).toBe('sc-p1')
    expect(get(w, 'ec-mx-gap-boss-crm').text()).toContain('主管')
    await get(w, 'ec-mx-gapfix-boss-crm').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-part-key-1-"]')).toHaveLength(2)
    expect(get(w, 'ec-fix-hint').text()).toContain('已经预填了参与者键')
    await get(w, 'ec-part-target-1-1').setValue('admin')
    // 选了条目还没保存:缺口还在(验证按已保存的内容),再点「补齐」改口说草稿里已经配了
    await openTab(w, 'matrix')
    expect(get(w, 'ec-mx-cell-boss-CRM').text()).toContain('草稿里已配,保存后生效')
    await get(w, 'ec-mx-gapfix-boss-crm').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-part-key-1-"]')).toHaveLength(2)
    expect(get(w, 'ec-fix-hint').text()).toContain('草稿里已经配了')
    // 只是去看看另一格:上面留的那句话收掉
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-open-clerk-crm').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ec-fix-hint"]').exists()).toBe(false)
    expect(val(w, 'ec-part-target-1-1')).toBe('admin')                    // 填过的还在
    await get(w, 'ec-save').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[1]).toEqual({
      service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
      participants: { clerk: 'admin', boss: 'admin' },
    })
    w.unmount()
  })

  it('补齐(服务不在配置里):追加一个节点并选中该服务,再预填参与者键;保存后多了这一条', async () => {
    previewMock.mockResolvedValue(okPreview([pRow('keeper', '仓管员', 'wms', null, [3])]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(get(w, 'ec-mx-col-WMS').text()).toContain('场景用到')           // 场景把系统带进来
    await get(w, 'ec-mx-gapfix-keeper-wms').trigger('click')
    await flushPromises()
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    expect(w.findAll('[data-testid^="ec-node-edit-"]')).toHaveLength(3)   // 多了一个节点
    expect(val(w, 'ec-sys-2')).toBe('wms')                                // 服务选上了
    expect(val(w, 'ec-part-key-2-0')).toBe('keeper')
    await get(w, 'ec-part-target-2-0').setValue('keeper-a')
    await get(w, 'ec-save').trigger('click')
    await flushPromises()
    expect(bodyOf()?.systems?.[2]).toEqual({
      service: 'wms', aliases: [], bindings: {}, carryOverrides: {},
      participants: { keeper: 'keeper-a' },
    })
    w.unmount()
  })

  it('补齐落在引用条目上:不预填(覆盖只能针对组合里声明的参与者),留一句怎么办', async () => {
    setupMx([{
      ...CFG,
      systems: [{
        service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
        mode: 'reference', comboRef: 7,
        overrides: { maker: 'merchant-bj', boss2: 'merchant-b' },
      }],
    }])
    previewMock.mockResolvedValue(okPreview([
      pRow('boss2', '主管', 'fin-service', null, [4]),
    ]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    await get(w, 'ec-mx-fix-boss2-fin-service').trigger('click')
    await flushPromises()
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    expect(w.find('[data-testid="ec-ref-item-boss2"]').exists()).toBe(true)   // 引用块开着
    expect(w.find('[data-testid="ec-part-add-0"]').exists()).toBe(false)     // 没有直接行可预填
    expect(get(w, 'ec-fix-hint').text()).toContain('引用')
    expect(get(w, 'ec-fix-hint').text()).toContain('boss2')
    await get(w, 'ec-fix-hint-close').trigger('click')
    expect(w.find('[data-testid="ec-fix-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('草稿脏了矩阵顶部说清(验证按已保存的内容);保存之后自动重新验证', async () => {
    previewMock.mockResolvedValue(okPreview([pRow('clerk', '办事员', 'crm', 'admin', [1])]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(get(w, 'ec-mx-count').text()).toBe('使用 1 项,共 4 项')
    expect(w.find('[data-testid="ec-mx-dirty"]').exists()).toBe(false)
    await enterMetaEdit(w)                   // 改说明 = 草稿脏了(与映射无关,也算)
    await get(w, 'ec-desc').setValue('新说明')
    expect(get(w, 'ec-mx-dirty').text()).toContain('已保存')
    await get(w, 'ec-save').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledTimes(1)
    expect(previewMock).toHaveBeenCalledTimes(2)                            // 保存后自动重验
    expect(w.find('[data-testid="ec-mx-dirty"]').exists()).toBe(false)
    expect(get(w, 'ec-mx-count').text()).toBe('使用 1 项,共 4 项')
    w.unmount()
  })

  it('没有管理权:矩阵照看、缺口照样点名,但不给「补齐」;点不在配置里的格子不追加节点', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue({
      id: 7, kind: 'normal',
      effectivePermissions: { 'exec_config.manage': false, 'credential.manage': false },
    } as never)
    previewMock.mockResolvedValue(okPreview([pRow('keeper', '仓管员', 'wms', null, [3])]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    expect(get(w, 'ec-mx-table').text()).toContain('merchant-bj')          // 照看
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(get(w, 'ec-mx-gap-keeper-wms').text()).toContain('仓管员')       // 照样点名
    expect(w.find('[data-testid="ec-mx-gapfix-keeper-wms"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-fix-keeper-wms"]').exists()).toBe(false)
    // 点配置里已有的服务:回编辑页签看那一条(只读态,不进编辑);节点没多
    await get(w, 'ec-mx-open-maker-fin-service').trigger('click')
    await flushPromises()
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    expect(w.find('[data-testid="ec-node-ref-view-0"]').exists()).toBe(true)
    expect(w.findAll('[data-testid^="ec-node-edit-"]')).toHaveLength(2)
    w.unmount()
  })

  it('T05:两位销售员(同角色、不同参与者)各占一行、各是各的条目与账户;改其中一位,另一位不动', async () => {
    previewMock.mockResolvedValue(okPreview([
      pRow('maker', '制单人', 'fin-service', 'merchant-b', [2], 'u_b'),
      pRow('seller2', '另一位销售员', 'fin-service', 'merchant-c', [3], 'u_c'),
    ]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    // 各是各的:制单人是本配置的覆盖,另一位销售员继承
    expect(w.find('[data-testid="ec-mx-row-maker"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-row-seller2"]').exists()).toBe(true)
    expect(get(w, 'ec-mx-line-maker-fin-service-overridden').text()).toContain('merchant-bj')
    expect(get(w, 'ec-mx-line-seller2-fin-service-inherited').text()).toContain('merchant-c')
    // 在编辑器里改制单人(撤掉覆盖 = 恢复继承)
    await openTab(w, 'edit')
    await enterEdit(w, 0)
    await get(w, 'ec-ref-restore-maker').trigger('click')
    await openTab(w, 'matrix')
    expect(w.find('[data-testid="ec-mx-line-maker-fin-service-overridden"]').exists()).toBe(false)
    expect(get(w, 'ec-mx-line-maker-fin-service-inherited').text()).toContain('merchant-b')
    expect(get(w, 'ec-mx-line-seller2-fin-service-inherited').text()).toContain('merchant-c')   // 没动
    // 验证场景:两位各自解析到各自的条目与账户
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(get(w, 'ec-mx-part-maker-fin-service').text()).toContain('账户 u_b')
    expect(get(w, 'ec-mx-part-seller2-fin-service').text()).toContain('账户 u_c')
    expect(get(w, 'ec-mx-count').text()).toBe('使用 2 项,共 4 项')
    expect(get(w, 'ec-mx-gaps-ok').text()).toContain('2 项都有匹配')
    w.unmount()
  })

  it('换了一份配置:上一份选的验证场景不带过去', async () => {
    setupMx([CFG, { ...CFG, id: 52, name: '另一份' }])
    previewMock.mockResolvedValue(okPreview([pRow('clerk', '办事员', 'crm', 'admin', [1])]))
    const w = await mountRef()
    await openTab(w, 'matrix')
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(get(w, 'ec-mx-count').text()).toBe('使用 1 项,共 4 项')
    await get(w, 'ec-list-row-52').trigger('click')
    await flushPromises()
    await openTab(w, 'matrix')
    expect(val(w, 'ec-mx-scenario')).toBe('')
    expect(w.find('[data-testid="ec-mx-count"]').exists()).toBe(false)
    expect(get(w, 'ec-mx-pickme').text()).toContain('选一个验证场景')
    expect(previewMock).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('配置里没有服务条目:矩阵是空态,指回「编辑配置」', async () => {
    setupMx([{ ...CFG, systems: [] }])
    const w = await mountRef()
    await openTab(w, 'matrix')
    expect(get(w, 'ec-mx-empty').text()).toContain('还没有服务条目')
    await get(w, 'ec-mx-to-edit').trigger('click')
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')
    w.unmount()
  })

  it('个人页也有矩阵预览(没有可选的验证场景时下拉禁用并说明)', async () => {
    // 个人配置不能引用组合:这里用直接配置的条目
    setup([{
      ...CFG, scope: 'user', capabilities: undefined,
      systems: [
        { service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
          participants: { maker: 'merchant-b' } },
        { service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
          participants: { clerk: 'admin' } },
      ],
    }])
    const w = await mountPage()
    await openTab(w, 'matrix')
    expect(get(w, 'ec-mx-table').text()).toContain('merchant-b')
    expect((get(w, 'ec-mx-scenario').element as HTMLSelectElement).disabled).toBe(true)
    expect(get(w, 'ec-mx-scenario').text()).toContain('没有可选的验证场景')
    w.unmount()
  })

  // ── 链接带页签(第四步收尾;台账 §3.182):P04 影响块的「矩阵预览 ↗」直达这一页签 ──
  it('链接带 tab=matrix:打开即落到矩阵预览页签;没带照旧落编辑页签', async () => {
    const w = await mountPage({ projectId: 7, configId: 51, tab: 'matrix' })
    expect(get(w, 'ec-tab-matrix').classes()).toContain('on')
    expect(get(w, 'ec-tab-edit').classes()).not.toContain('on')
    expect(w.find('[data-testid="ec-matrix"]').exists()).toBe(true)
    w.unmount()
    w.unmount()
    const e = await mountPage({ projectId: 7, configId: 51 })
    expect(get(e, 'ec-tab-edit').classes()).toContain('on')
    expect(e.find('[data-testid="ec-matrix"]').exists()).toBe(false)
    e.unmount()
  })

  it('链接的页签只管「打开时落到哪」:之后在左栏点别的配置照旧回编辑页签;地址栏换页签 / 换行才再落过去', async () => {
    setupMx([CFG, { ...CFG, id: 52, name: '另一份' }, { ...CFG, id: 53, name: '第三份' }])
    const w = await mountPage({ projectId: 7, configId: 51, tab: 'matrix' })
    expect(get(w, 'ec-tab-matrix').classes()).toContain('on')
    await w.setProps({ configId: 52, tab: 'readiness' })             // 地址栏换成另一行并带页签
    await flushPromises()
    expect(get(w, 'ec-list-row-52').classes()).toContain('on')       // 选它
    expect(get(w, 'ec-tab-readiness').classes()).toContain('on')     // 并落过去
    await get(w, 'ec-list-row-51').trigger('click')                  // 左栏点另一份(地址不变)
    await flushPromises()
    expect(get(w, 'ec-list-row-51').classes()).toContain('on')
    expect(get(w, 'ec-tab-edit').classes()).toContain('on')          // 照旧回编辑页签,不被链接的页签带走
    await w.setProps({ tab: 'matrix' })                              // 地址栏只换页签
    await flushPromises()
    expect(get(w, 'ec-tab-matrix').classes()).toContain('on')        // 落到当前选中的这一行的那个页签
    await w.setProps({ configId: 53 })                               // 换行、页签不变:新的一行也落到那个页签
    await flushPromises()
    expect(get(w, 'ec-list-row-53').classes()).toContain('on')
    expect(get(w, 'ec-tab-matrix').classes()).toContain('on')
    w.unmount()
  }),

  it('停在新建(没有选中的行)时地址栏换页签:不落过去 —— 那几个页签要有选中的行才渲染(自评审整改)', async () => {
    setupMx([CFG, { ...CFG, id: 52, name: '另一份' }])
    const w = await mountPage({ projectId: 7, configId: 51, tab: 'matrix' })
    expect(get(w, 'ec-tab-matrix').classes()).toContain('on')
    await get(w, 'ec-new').trigger('click')                            // 新建:回到编辑页签的空草稿(新建态没有页签条)
    await flushPromises()
    expect(w.find('[data-testid="ec-edit-gate"]').exists()).toBe(true)
    expect((get(w, 'ec-name').element as HTMLInputElement).value).toBe('')
    await w.setProps({ tab: 'readiness' })                             // 地址栏 / 前进后退只换了页签,configId 没变
    await flushPromises()
    expect(w.find('[data-testid="ec-edit-gate"]').exists()).toBe(true)   // 还停在新建的编辑面上,主区不空
    expect((get(w, 'ec-name').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('引用的组合在别处改了(窗口回到可见、清单带新修订):矩阵里选中的场景自动重验(自评审整改)', async () => {
    previewMock.mockResolvedValue(okPreview([]))
    const w = await mountPage({ projectId: 7, configId: 51, tab: 'matrix' })
    await get(w, 'ec-mx-scenario').setValue('sc-p1')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    combos.listAccountCombos.mockResolvedValue([{ ...COMBO, revision: 4 }])
    document.dispatchEvent(new Event('visibilitychange'))           // 去别处改了组合回来
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    expect(previewMock.mock.calls.at(-1)).toEqual([{ scenarioId: 'sc-p1', execConfigId: 51 }])
    w.unmount()
  })
})

describe('第八份评审 P1-02:换服务 = 整条服务配置替换', () => {
  // 行上的内容(圈定、换用、carry、本页不能编辑的键)都是按原服务的条目
  // 登记的:跟着走到别的服务上,后端写闸会拒(用户被卡住),碰巧过闸的
  // 就是错配置。此前换服务只换服务名,其余原样保留。
  const LOADED: ExecConfigRow = {
    id: 41, name: '内容齐全', isDefault: false, revision: 0,
    description: '', tags: [],
    systems: [{
      service: 'fin-service', aliases: ['merchant-b', 'merchant-sit'],
      bindings: { 'merchant-b': 'merchant-sit' },
      carryOverrides: { 'merchant.grade': 'B' },
      carryRemovals: ['/headers/legacy'],
      participants: { maker: 'merchant-b' },
    }],
  }
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
    setup([LOADED])
    ec.updateExecConfig.mockResolvedValue(LOADED)
  })

  it('行上有内容 → 先确认,提示列出将被清空的内容', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const [message, title] = vi.mocked(confirmAction).mock.calls[0]
    expect(title).toBe('切换服务')
    expect(message).toContain('fin-service')
    expect(message).toContain('crm')
    expect(message).toContain('圈定别名 2 个')
    expect(message).toContain('换用 1 条')
    expect(message).toContain('carry 覆盖 1 条')
    // 参与者绑定自第二步第二片起本页能编辑:单列一类,不再算「不能编辑的键」
    expect(message).toContain('参与者绑定 1 条')
    expect(message).toContain('本页不能编辑的键 1 个')
    expect(message).toContain('carryRemovals')
    expect(message).not.toContain('participants')
    w.unmount()
  })

  it('确认 → 整条替换:保存的条目只剩新服务名', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toEqual([
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    w.unmount()
  })

  it('取消 → 恢复成原服务,内容不动(之后保存不提交 systems)', async () => {
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
      .toBe('fin-service')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
    w.unmount()
  })

  it('新行(还没有内容)选服务 → 不确认', async () => {
    const w = await mountPage()
    await w.get('[data-testid="ec-node-add-card"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="ec-sys-1"]').setValue('crm')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    // 选完服务再加内容、再换:这时才确认
    await w.get('[data-testid="ec-sys-1"]').setValue('fin-service')
    expect(confirmAction).not.toHaveBeenCalled()
    w.unmount()
  })

  it('确认还没答的时候又改回原服务 → 这一次作废:清空不发生', async () => {
    // 不作废的话:确认之后会按「换成 crm」清空整行并记 svcOf = crm,而
    // 服务名已经被改回 fin-service
    const w = await mountPage()
    await enterEdit(w)
    let answer: (ok: boolean) => void = () => {}
    vi.mocked(confirmAction).mockImplementationOnce(
      () => new Promise<boolean>((resolve) => { answer = resolve }))
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    expect(confirmAction).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-sys-0"]').setValue('fin-service')
    answer(true)
    await flushPromises()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
    w.unmount()
  })

  it('取消之后再选原服务 → 不算换服务,不再确认', async () => {
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    await w.get('[data-testid="ec-sys-0"]').setValue('fin-service')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
    w.unmount()
  })

  it('换完之后这一行就属于新服务:再换时提示点名的是新服务', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    await pickAlias(w, 0, 'admin')                    // 给 crm 加一个圈定
    await w.get('[data-testid="ec-sys-0"]').setValue('fin-service')
    await flushPromises()
    const [message] = vi.mocked(confirmAction).mock.calls[1]
    expect(message).toContain('「crm」上已有 圈定别名 1 个')
    expect(message).not.toContain('换用')
    w.unmount()
  })

  it('只有换用的行:提示只点名额有的内容(空的本页不能编辑的键不列)', async () => {
    setup([ROW])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    const [message] = vi.mocked(confirmAction).mock.calls[0]
    expect(message).toContain('圈定别名 1 个')        // ROW 的圈定集按绑定声明键推导
    expect(message).toContain('换用 1 条')
    expect(message).toContain('carry 覆盖 1 条')
    expect(message).not.toContain('本页不能编辑的键')
    w.unmount()
  })

  it('本页不能编辑的键是空值(接口建的空对象 / 空数组)→ 不算内容', async () => {
    setup([{
      ...ROW, systems: [{
        ...ROW.systems![0], participants: {}, carryRemovals: [],
      }],
    }])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    const [message] = vi.mocked(confirmAction).mock.calls[0]
    expect(message).toContain('换用 1 条')
    expect(message).not.toContain('本页不能编辑的键')
    w.unmount()
  })

  it('行上只有空值 → 换服务不确认', async () => {
    setup([{
      ...ROW, systems: [{
        service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
        participants: {}, carryRemovals: [],
      }],
    }])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value).toBe('crm')
    w.unmount()
  })

  it('主档缺席 → 手输服务名,改完同样走确认', async () => {
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    const w = await mountPage()
    await enterEdit(w)
    const input = w.get('[data-testid="ec-sys-0"]')
    expect(input.element.tagName).toBe('INPUT')
    await input.setValue('crm')
    await input.trigger('change')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0][0]).toContain('圈定别名 2 个')
    w.unmount()
  })

  it('手输改了服务名、change 还没跑就保存 → 保存前补同一次确认,整条替换', async () => {
    // 极端时序兜底(第九份评审 P2-02):真实操作里失焦的 change 先于保存
    // 按钮的 click;这里只触发 input 直接点保存。此前圈定 / 换用 / carry
    // 会挂在新的服务名下提交,只有本页不能编辑的键被兜底拦住
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')     // 只触发 input
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toEqual([
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    w.unmount()
  })

  describe('清空服务名(第十份评审 P2-02)', () => {
    // 有内容的行把服务名清空:payloadOf 会把空服务名的行整行丢掉,后端对
    // systems 是整体替换 —— 等于不经确认删掉整行(圈定 / 换用 / carry /
    // 参与者映射)。要删用条目上的「移除」;没有内容的空行照常忽略
    it('手输把服务名清成全空格、change 还没跑就保存 → 不调接口,提示用「移除」', async () => {
      vi.mocked(svcApi.listServices).mockResolvedValue(
        { services: [], unregistered: [], plateReachable: true } as never)
      const w = await mountPage()
      await enterEdit(w)
      await w.get('[data-testid="ec-sys-0"]').setValue('   ')   // 只触发 input
      await w.get('[data-testid="ec-save"]').trigger('click')
      await flushPromises()
      expect(ec.updateExecConfig).not.toHaveBeenCalled()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(w.get('[data-testid="ec-err"]').text()).toContain('「移除」')
      w.unmount()
    })

    it('选框选回「(选择服务…)」而行上有内容 → 服务名恢复、不弹确认、提示用「移除」', async () => {
      const w = await mountPage()
      await enterEdit(w)
      await w.get('[data-testid="ec-sys-0"]').setValue('')
      await flushPromises()
      expect(confirmAction).not.toHaveBeenCalled()
      expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
        .toBe('fin-service')
      expect(w.get('[data-testid="ec-err"]').text()).toContain('「移除」')
      // 行上的内容还在:保存照常提交,条目原样
      await w.get('[data-testid="ec-save"]').trigger('click')
      await flushPromises()
      expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
      w.unmount()
    })

    it('没有内容的新行清空服务名 → 照常:不提示,保存时该行不提交', async () => {
      const w = await mountPage()
      await w.get('[data-testid="ec-node-add-card"]').trigger('click')
      await flushPromises()
      await w.get('[data-testid="ec-sys-1"]').setValue('crm')
      await w.get('[data-testid="ec-sys-1"]').setValue('')
      await flushPromises()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(w.find('[data-testid="ec-err"]').exists()).toBe(false)
      await w.get('[data-testid="ec-save"]').trigger('click')
      await flushPromises()
      expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
      w.unmount()
    })

    it('只有参与者绑定的行 → 同样拦:整行删掉是用户没打算做的删除', async () => {
      const ONLY_EXTRA: ExecConfigRow = {
        id: 43, name: '只有参与者映射', isDefault: false, revision: 0,
        description: '', tags: [],
        systems: [{ service: 'fin-service', aliases: [], bindings: {},
                    carryOverrides: {}, participants: { maker: 'merchant-b' } }],
      }
      setup([ONLY_EXTRA])
      ec.updateExecConfig.mockResolvedValue(ONLY_EXTRA)
      const w = await mountPage()
      await enterEdit(w)
      await w.get('[data-testid="ec-sys-0"]').setValue('')
      await flushPromises()
      expect(confirmAction).not.toHaveBeenCalled()
      expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
        .toBe('fin-service')
      expect(w.get('[data-testid="ec-err"]').text()).toContain('「移除」')
      // 行没动:保存不提交 systems,participants 原样留在服务端
      await w.get('[data-testid="ec-save"]').trigger('click')
      await flushPromises()
      expect(ec.updateExecConfig.mock.calls[0][1].systems).toBeUndefined()
      w.unmount()
    })

    // 第 2 条只有参与者绑定:保存前的兜底同样要算它
    it('保存前的兜底点名是第几个条目;只有参与者绑定的行同样拦', async () => {
      const TWO: ExecConfigRow = {
        ...LOADED, id: 42, name: '两条',
        systems: [LOADED.systems![0],
                  { service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
                    participants: { maker: 'crm-b' } }],
      }
      setup([TWO])
      // 主档缺席 → 手输框(setup 之后覆盖:setup 自己会把主档桩回填成目录)
      vi.mocked(svcApi.listServices).mockResolvedValue(
        { services: [], unregistered: [], plateReachable: true } as never)
      ec.updateExecConfig.mockResolvedValue(TWO)
      const w = await mountPage()
      await enterEdit(w, 1)
      await w.get('[data-testid="ec-sys-1"]').setValue('   ')   // 只触发 input
      await w.get('[data-testid="ec-save"]').trigger('click')
      await flushPromises()
      expect(ec.updateExecConfig).not.toHaveBeenCalled()
      expect(w.get('[data-testid="ec-err"]').text()).toContain('第 2 个服务条目')
      w.unmount()
    })
  })

  it('保存前的换服务确认被取消 → 不调接口,行保持原样', async () => {
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig).not.toHaveBeenCalled()
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLInputElement).value)
      .toBe('crm')
    w.unmount()
  })
})

describe('第十一份评审建议项:移除服务节点的确认范围与换服务同一份判断', () => {
  // 此前「移除」只在有换用 / carry 时确认;只有圈定、或只有本页不能编辑的键
  // (carryRemovals;当时 participants 也在这一类)的行不经确认直接删 —— 这些
  // 内容跟着整行一起丢。确认范围复用 rowContentSummary(与换服务、清空服务名
  // 同一份「行上有没有内容」的判断)。
  const meta = { isDefault: false, revision: 0, description: '', tags: [] }
  const CIRCLED: ExecConfigRow = {
    ...meta, id: 51, name: '只有圈定',
    systems: [{ service: 'fin-service', aliases: ['merchant-b', 'merchant-sit'],
                bindings: {}, carryOverrides: {} }],
  }
  const ONLY_PARTICIPANTS: ExecConfigRow = {
    ...meta, id: 52, name: '只有参与者映射',
    systems: [{ service: 'fin-service', aliases: [], bindings: {},
                carryOverrides: {}, participants: { maker: 'merchant-b' } }],
  }
  const BARE: ExecConfigRow = {
    ...meta, id: 53, name: '空行',
    systems: [{ service: 'fin-service', aliases: [], bindings: {},
                carryOverrides: {} }],
  }
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
    setup([CIRCLED])
  })

  it('只有圈定的行 → 先确认,提示点名圈定;取消则保留', async () => {
    const w = await mountPage()
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0][0]).toContain('圈定别名 2 个')
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('只有参与者绑定的行 → 先确认,提示点名它(本页能编辑,不再说「需另行重新配置」)', async () => {
    setup([ONLY_PARTICIPANTS])
    const w = await mountPage()
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const message = vi.mocked(confirmAction).mock.calls[0][0]
    expect(message).toContain('参与者绑定 1 条')
    expect(message).not.toContain('重新配置')
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('有换用与 carry 的行 → 仍确认,提示两类都点名', async () => {
    setup([ROW])
    const w = await mountPage()
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const message = vi.mocked(confirmAction).mock.calls[0][0]
    expect(message).toContain('换用 1 条')
    expect(message).toContain('carry 覆盖 1 条')
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('没有内容的行 → 不确认,直接移除', async () => {
    setup([BARE])
    const w = await mountPage()
    await w.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(w.find('[data-testid="ec-node-0"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('第十六份评审 P2-01:存量服务名带不可见字符 / 空白', () => {
  // 服务名闸(台账 §3.121、§3.125)之前,带首尾空白 / BOM 的服务名存得进来。
  // 评审的复现:只改说明并保存 —— 页面装载时把名字 trim 了去比,与库里的
  // 原样不同 → 保存前被判成「换了服务」→ 确认后整条清空(参与者映射、圈定、
  // carry 删除全丢);而 BOM 不可见,用户看到的前后名字一模一样。
  type Content = Pick<SystemSubConfig, 'aliases' | 'bindings' | 'carryOverrides'
    | 'carryRemovals' | 'participants'>
  const CONTENT: Content = {
    aliases: ['merchant-b'], bindings: {},
    carryOverrides: {}, carryRemovals: ['/headers/legacy'],
    participants: { creator: 'merchant-b' },
  }

  function config(id: number, systems: SystemSubConfig[]): ExecConfigRow {
    return { id, name: `存量 ${id}`, isDefault: false, revision: 0,
      description: '原说明', tags: [], systems }
  }
  /** 评审的复现布景:服务名前有一个 BOM */
  const BOM_ROW = config(51, [{ service: '\uFEFFfin-service', ...CONTENT }])
  /** 修正之后的同一行(保存成功后接口回给页面的样子) */
  const FIXED_ROW = config(51, [{ service: 'fin-service', ...CONTENT }])

  async function saveDescriptionOnly(w: Awaited<ReturnType<typeof mountPage>>) {
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('仅改说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
  })

  it('评审的复现:只改说明并保存 → 不弹「切换服务」、不提交 systems(条目原样留在库里)', async () => {
    setup([BOM_ROW])
    ec.updateExecConfig.mockResolvedValue(BOM_ROW)
    const w = await mountPage()
    await saveDescriptionOnly(w)
    expect(confirmAction).not.toHaveBeenCalled()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig).toHaveBeenCalledWith(51, {
      expectedRevision: 0, name: '存量 51', description: '仅改说明', tags: [],
    })
    w.unmount()
  })

  it('节点上明说服务名带不可见字符;页面按去掉之后的名字装载(命中主档)', async () => {
    setup([BOM_ROW])
    const w = await mountPage()
    const hint = w.get('[data-testid="ec-name-junk-0"]')
    expect(hint.text()).toContain('不可见')
    expect(hint.text()).toContain('BOM')
    expect(hint.text()).toContain('不生效')
    const select = w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement
    expect(select.value).toBe('fin-service')
    // 不再落「存量(未在主档)」兜底组
    expect(optgroupsOf(select)).not.toContainEqual(
      ['存量(未在主档)', ['\uFEFFfin-service']])
    w.unmount()
  })

  it('修正服务名 ≠ 换服务:点「去掉并保留配置」→ 保存提交去掉之后的名字,圈定 / 参与者 / carry 删除都在,不弹切换确认', async () => {
    setup([BOM_ROW])
    ec.updateExecConfig.mockResolvedValue(FIXED_ROW)
    const w = await mountPage()
    await w.get('[data-testid="ec-name-fix-0"]').trigger('click')
    await flushPromises()
    // 保存后服务端已是去掉之后的名字
    ec.listExecConfigs.mockResolvedValue([FIXED_ROW])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    const body = ec.updateExecConfig.mock.calls[0][1]
    expect(body.systems).toHaveLength(1)
    expect(body.systems?.[0]).toEqual(expect.objectContaining({
      service: 'fin-service', aliases: ['merchant-b'],
      participants: { creator: 'merchant-b' }, carryRemovals: ['/headers/legacy'],
    }))
    expect(w.find('[data-testid="ec-name-junk-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('动了这一条的内容 → 保存时名字一并去掉、其余内容保留(不弹切换确认)', async () => {
    setup([BOM_ROW])
    ec.updateExecConfig.mockResolvedValue(FIXED_ROW)
    const w = await mountPage()
    await enterEdit(w)
    await pickAlias(w, 0, 'merchant-sit')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(ec.updateExecConfig.mock.calls[0][1].systems?.[0]).toEqual(
      expect.objectContaining({
        service: 'fin-service', aliases: ['merchant-b', 'merchant-sit'],
        participants: { creator: 'merchant-b' }, carryRemovals: ['/headers/legacy'],
      }))
    w.unmount()
  })

  it('换成别的服务仍然是换服务:先确认,确认后整条替换', async () => {
    setup([BOM_ROW])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    // 换成了别的服务:这一行是「新服务的新行」,不再带着修正提示
    expect(w.find('[data-testid="ec-name-junk-0"]').exists()).toBe(false)
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0][1]).toBe('切换服务')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls[0][1].systems).toEqual([
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    w.unmount()
  })

  it('新行选了服务:不出修正提示(只有存量行才可能带)', async () => {
    const row = config(57, [{ service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    setup([row])
    const w = await mountPage()
    await w.get('[data-testid="ec-node-add-card"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="ec-sys-1"]').setValue('fin-service')
    await flushPromises()
    expect(w.find('[data-testid="ec-name-junk-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-name-junk-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('手输 / 粘贴的名字首尾带控制字符(trim() 不去的):保存提交去掉之后的形态', async () => {
    // 主档缺席 → 手输框。这种字符页面上看不见:不去掉就原样提交、后端 422
    const row = config(58, [{ service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    setup([row])
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    ec.updateExecConfig.mockResolvedValue(row)
    const w = await mountPage()
    await w.get('[data-testid="ec-node-add-card"]').trigger('click')
    await flushPromises()
    const input = w.get('[data-testid="ec-sys-1"]')
    expect(input.element.tagName).toBe('INPUT')
    await input.setValue('\u001Cfin-service\u0085')
    await input.trigger('change')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    // 就绪度页签的地址矩阵按去掉之后的名字取部署行(表单里的服务集合)
    await openTab(w, 'readiness')
    expect(w.find('[data-testid="ec-dep-fin-service-2"]').exists()).toBe(true)
    await openTab(w, 'edit')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    const systems = ec.updateExecConfig.mock.calls[0][1].systems
    expect(systems?.map((s) => s.service)).toEqual(['crm', 'fin-service'])
    w.unmount()
  })

  it.each([' fin-service ', '\u00A0fin-service', 'fin-service\u3000',
    ' \uFEFFfin-service\uFEFF '])(
    '首尾带空白的存量服务名 %j:只改说明的保存同样不碰条目', async (service) => {
      const row = config(52, [{ service, ...CONTENT }])
      setup([row])
      ec.updateExecConfig.mockResolvedValue(row)
      const w = await mountPage()
      expect(w.find('[data-testid="ec-name-junk-0"]').exists()).toBe(true)
      await saveDescriptionOnly(w)
      expect(confirmAction).not.toHaveBeenCalled()
      expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
      expect(ec.updateExecConfig.mock.calls[0][1]).not.toHaveProperty('systems')
      w.unmount()
    })

  it('去掉之后重名的两条:只改说明照常可存;点「修正」再存 → 页面报重复、不调接口', async () => {
    const row = config(53, [
      { service: '\uFEFFfin-service', ...CONTENT },
      { service: ' fin-service ', aliases: [], bindings: {}, carryOverrides: {} },
    ])
    setup([row])
    ec.updateExecConfig.mockResolvedValue(row)
    const w = await mountPage()
    await saveDescriptionOnly(w)
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig.mock.calls[0][1]).not.toHaveProperty('systems')
    await w.get('[data-testid="ec-name-fix-0"]').trigger('click')
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(w.get('[data-testid="ec-err"]').text()).toContain('服务名重复')
    w.unmount()
  })

  it('服务名是纯空白的存量条目:只改说明的保存不提交 systems(这一条不会被悄悄删掉),提示选择服务或移除', async () => {
    const row = config(54, [
      { service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} },
      { service: '   ', ...CONTENT },
    ])
    setup([row])
    ec.updateExecConfig.mockResolvedValue(row)
    const w = await mountPage()
    const hint = w.get('[data-testid="ec-name-junk-1"]')
    expect(hint.text()).toContain('空白')
    expect(w.find('[data-testid="ec-name-fix-1"]').exists()).toBe(false)
    await saveDescriptionOnly(w)
    expect(confirmAction).not.toHaveBeenCalled()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig.mock.calls[0][1]).not.toHaveProperty('systems')
    w.unmount()
  })

  it.each(['\u001Cfin-service', 'fin-service\u0085'])(
    '后端多拒的控制字符 %j:同样按去掉之后的名字装载并提示', async (service) => {
      const row = config(55, [{ service, ...CONTENT }])
      setup([row])
      const w = await mountPage()
      expect(w.find('[data-testid="ec-name-junk-0"]').exists()).toBe(true)
      expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
        .toBe('fin-service')
      // 就绪度页签的地址矩阵按去掉之后的名字取部署行
      await openTab(w, 'readiness')
      expect(w.find('[data-testid="ec-dep-fin-service-2"]').exists()).toBe(true)
      w.unmount()
    })

  it('已有内容的行上,手输成带控制字符的同一个名字(粘贴)→ 不算换服务:不确认,内容不动', async () => {
    const row = config(59, [{ service: 'fin-service', ...CONTENT }])
    setup([row])
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    ec.updateExecConfig.mockResolvedValue(row)
    const w = await mountPage()
    await enterEdit(w)
    const input = w.get('[data-testid="ec-sys-0"]')
    expect(input.element.tagName).toBe('INPUT')
    await input.setValue('\u001Cfin-service\u0085')
    await input.trigger('change')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    // 去掉之后与装载时一样:条目没动,不提交
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig.mock.calls[0][1]).not.toHaveProperty('systems')
    w.unmount()
  })

  it('手输带控制字符、change 还没跑就保存(动了别的条目)→ 保存前不确认,提交的名字是去掉之后的、内容保留', async () => {
    const row = config(60, [
      { service: 'fin-service', ...CONTENT },
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} },
    ])
    setup([row])
    vi.mocked(svcApi.listServices).mockResolvedValue(
      { services: [], unregistered: [], plateReachable: true } as never)
    ec.updateExecConfig.mockResolvedValue(row)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('\u001Cfin-service')   // 只触发 input
    await w.get('[data-testid="ec-sys-rm-1"]').trigger('click')             // 让条目算动过
    await flushPromises()
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    const systems = ec.updateExecConfig.mock.calls[0][1].systems
    expect(systems).toHaveLength(1)
    expect(systems?.[0]).toEqual(expect.objectContaining({
      service: 'fin-service', aliases: ['merchant-b'],
      participants: { creator: 'merchant-b' }, carryRemovals: ['/headers/legacy'],
    }))
    w.unmount()
  })

  it('点了「去掉并保留配置」还没保存就切到别的配置 → 按有未保存改动先确认;没点不拦', async () => {
    const other = config(56, [{ service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    setup([BOM_ROW, other])
    const w = await mountPage()
    // 没点:原样装载不算有改动(此前 trim 后的条目与库里不同,也没算过)
    await w.get('[data-testid="ec-list-row-56"]').trigger('click')
    await flushPromises()
    expect(confirmAction).not.toHaveBeenCalled()
    await w.get('[data-testid="ec-list-row-51"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="ec-name-fix-0"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="ec-list-row-56"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0][1]).toBe('未保存的改动')
    w.unmount()
  })
})

describe('第二步第二片:参与者绑定(场景「参与者 × 服务」→ 身份条目)在本页编辑', () => {
  // 后端的模型与写闸 2026-12-17 就位(systems[].participants = {参与者键: 身份条目名},
  // 基础服务 = 本条的 service),但本页只能原样回写 —— 场景声明了参与者,页面上却
  // 没处绑,执行器只说「去执行配置里指定条目」。本片把它从「本页不能编辑的键」里
  // 拿出来:每个服务节点内编辑,随保存提交。
  const meta = { isDefault: false, revision: 0, description: '', tags: [] }
  const BOUND: ExecConfigRow = {
    ...meta, id: 61, name: '带参与者绑定',
    systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { creator: 'merchant-b', auditor: 'merchant-sit' },
    }],
  }
  const BARE: ExecConfigRow = {
    ...meta, id: 62, name: '没有绑定',
    systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
  }
  const bodyOf = () => ec.updateExecConfig.mock.calls[0][1]
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
    setup([BARE])
    ec.updateExecConfig.mockReset()
    ec.updateExecConfig.mockResolvedValue(BARE)
  })

  it('装载:只读态列出绑定(键 → 条目);收起态摘要带上数量', async () => {
    setup([BOUND])
    const w = await mountPage()
    const view = w.get('[data-testid="ec-node-view-0"]')
    expect(view.text()).toContain('参与者绑定')
    expect(view.text()).toContain('creator → merchant-b')
    expect(view.text()).toContain('auditor → merchant-sit')
    await w.get('[data-testid="ec-node-toggle-0"]').trigger('click')
    expect(w.get('[data-testid="ec-node-collapsed-0"]').text()).toContain('2 个参与者绑定')
    w.unmount()
  })

  it('编辑态:绑定是「键 → 条目」行;条目候选 = 本服务全部条目(按环境分组),别的服务的不在', async () => {
    setup([BOUND])
    const w = await mountPage()
    await enterEdit(w)
    expect(w.get('[data-testid="ec-parts-0"]').text()).toContain('参与者绑定')
    expect((w.get('[data-testid="ec-part-key-0-0"]').element as HTMLInputElement).value)
      .toBe('creator')
    const sel = w.get('[data-testid="ec-part-target-0-0"]').element as HTMLSelectElement
    expect(sel.value).toBe('merchant-b')
    expect(optgroupsOf(sel)).toEqual([
      ['UAT', ['fin-service.merchant-b', 'merchant-b']],
      ['SIT', ['merchant-sit']],
    ])
    // 后端写闸:条目的基础服务必须是本条的 service —— crm 的条目不在候选里
    expect([...sel.options].map((o) => o.value)).not.toContain('admin')
    w.unmount()
  })

  it('添加绑定:填键、选条目 → 保存时随 systems 提交 participants(键去首尾空白)', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-part-add-0"]').trigger('click')
    await w.get('[data-testid="ec-part-key-0-0"]').setValue(' creator ')
    await w.get('[data-testid="ec-part-target-0-0"]').setValue('merchant-b')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(bodyOf().systems).toEqual([{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { creator: 'merchant-b' },
    }])
    w.unmount()
  })

  it('改条目 → 提交改后的;删到最后一个绑定 → 条目不带 participants 键', async () => {
    setup([BOUND])
    ec.updateExecConfig.mockResolvedValue(BOUND)
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-part-target-0-0"]').setValue('merchant-sit')
    await w.get('[data-testid="ec-part-rm-0-1"]').trigger('click')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf().systems?.[0].participants).toEqual({ creator: 'merchant-sit' })
    w.unmount()
    const w2 = await mountPage()
    await enterEdit(w2)
    await w2.get('[data-testid="ec-part-rm-0-0"]').trigger('click')
    await w2.get('[data-testid="ec-part-rm-0-0"]').trigger('click')
    await w2.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig.mock.calls.at(-1)![1].systems).toEqual([
      { service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }])
    w2.unmount()
  })

  it('本地校验(后端写闸同一规则的子集):没填完整 / 键不合规 / 键重复 → 不调接口,提示点名第几个条目', async () => {
    setup([{ ...BARE, id: 63, name: '两条', systems: [
      BARE.systems![0],
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} },
    ] }])
    const w = await mountPage()
    await enterEdit(w, 1)
    await w.get('[data-testid="ec-part-add-1"]').trigger('click')
    await w.get('[data-testid="ec-part-key-1-0"]').setValue('buyer')      // 没选条目
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('第 2 个服务条目')
    expect(w.get('[data-testid="ec-err"]').text()).toContain('没填完整')
    await w.get('[data-testid="ec-part-target-1-0"]').setValue('admin')
    await w.get('[data-testid="ec-part-key-1-0"]').setValue('order-buyer')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('不含连字符')
    await w.get('[data-testid="ec-part-key-1-0"]').setValue('buyer')
    await w.get('[data-testid="ec-part-add-1"]').trigger('click')
    await w.get('[data-testid="ec-part-key-1-1"]').setValue('buyer')
    await w.get('[data-testid="ec-part-target-1-1"]').setValue('admin')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('参与者键重复')
    // 两栏都没填的空行不算内容,照常保存
    await w.get('[data-testid="ec-part-key-1-1"]').setValue('')
    await w.get('[data-testid="ec-part-target-1-1"]').setValue('')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    expect(bodyOf().systems?.[1]).toEqual({
      service: 'crm', aliases: [], bindings: {}, carryOverrides: {},
      participants: { buyer: 'admin' },
    })
    w.unmount()
  })

  it('存量目标不在该服务条目表(条目被删 / 重指)→ 兜底组保留原值,照常提交,由后端拒', async () => {
    setup([{ ...meta, id: 64, name: '目标已不在', systems: [{
      service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {},
      participants: { creator: 'gone-entry' },
    }] }])
    const w = await mountPage()
    await enterEdit(w)
    const sel = w.get('[data-testid="ec-part-target-0-0"]').element as HTMLSelectElement
    expect(sel.value).toBe('gone-entry')
    expect(optgroupsOf(sel).map((g) => g[0])).toContain('存量(不在该服务条目表)')
    // 原值保留:再加一条绑定、保存,存量那条原样提交(由后端判它还在不在)
    await w.get('[data-testid="ec-part-add-0"]').trigger('click')
    await w.get('[data-testid="ec-part-key-0-1"]').setValue('buyer')
    await w.get('[data-testid="ec-part-target-0-1"]').setValue('merchant-b')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf().systems?.[0].participants)
      .toEqual({ creator: 'gone-entry', buyer: 'merchant-b' })
    w.unmount()
  })

  it('绑定算行上的内容:换服务先确认并点名,确认后清空;移除节点同样确认', async () => {
    setup([BOUND])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('crm')
    await flushPromises()
    const [message] = vi.mocked(confirmAction).mock.calls[0]
    expect(message).toContain('参与者绑定 2 条')
    expect(message).not.toContain('本页不能编辑的键')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(bodyOf().systems).toEqual([
      { service: 'crm', aliases: [], bindings: {}, carryOverrides: {} }])
    w.unmount()
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const w2 = await mountPage()
    await w2.get('[data-testid="ec-sys-rm-0"]').trigger('click')
    await flushPromises()
    expect(vi.mocked(confirmAction).mock.calls[0][0]).toContain('参与者绑定 2 条')
    expect(w2.find('[data-testid="ec-node-0"]').exists()).toBe(true)
    w2.unmount()
  })

  it('只有绑定的行清空服务名 → 按有内容处理:恢复、提示用「移除」', async () => {
    setup([BOUND])
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-sys-0"]').setValue('')
    await flushPromises()
    expect((w.get('[data-testid="ec-sys-0"]').element as HTMLSelectElement).value)
      .toBe('fin-service')
    expect(w.get('[data-testid="ec-err"]').text()).toContain('「移除」')
    w.unmount()
  })

  it('后端拒了(键不合规 / 条目不存在 / 条目属于别的服务)→ 错误原样显示,行保留', async () => {
    const w = await mountPage()
    await enterEdit(w)
    await w.get('[data-testid="ec-part-add-0"]').trigger('click')
    await w.get('[data-testid="ec-part-key-0-0"]').setValue('buyer')
    await w.get('[data-testid="ec-part-target-0-0"]').setValue('merchant-b')
    ec.updateExecConfig.mockRejectedValueOnce(new ApiError(422, 'slot_alias_mismatch',
      '参与者 buyer 绑定的身份条目 merchant-b 属于基础服务 fin-service,不是 crm'))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('属于基础服务 fin-service')
    expect((w.get('[data-testid="ec-part-key-0-0"]').element as HTMLInputElement).value).toBe('buyer')
    w.unmount()
  })
})

describe('ExecConfigsView — 共用编辑器的项目变体(页面稿 P05,第四步;台账 §3.170)', () => {
  // 项目行带能力位(授权体系切片 2b):21 全开、22 全关。条目按现在的写法
  // 圈定(aliases 在行上)、不带换用 —— 这样只改说明的保存不提交 systems,
  // 与个人面同一条规则
  const PSYS: SystemSubConfig[] = [{
    service: 'fin-service',
    // 声明条目 fin-service.merchant-b(ref username merchant-b × UAT)
    aliases: ['fin-service.merchant-b'], bindings: {},
    carryOverrides: { 'merchant.grade': 'B' },
  }]
  const PROW: ExecConfigRow = {
    ...ROW, id: 21, name: '项目常设', isDefault: false, scope: 'project',
    systems: PSYS, capabilities: { edit: true, delete: true, setDefault: true },
  }
  const PROW_RO: ExecConfigRow = {
    ...ROW, id: 22, name: '只读行', isDefault: false, scope: 'project',
    systems: PSYS, capabilities: { edit: false, delete: false, setDefault: false },
  }
  /** 项目上下文:exec_config.manage(写面)与 credential.manage(项目池的账户名
   *  可见 = 装载可判定)各读各的键;kind 缺省普通项目 */
  const ctxOf = (manage: boolean, credManage = manage, kind = 'normal') => ({
    id: 7, kind,
    effectivePermissions: { 'exec_config.manage': manage, 'credential.manage': credManage },
  })
  /** 项目池的一行:fin-service × UAT 的 merchant-b —— 声明条目的 ref 命中 */
  const POOL_ROW = {
    id: 5, system: 'fin-service', envId: 2, username: 'merchant-b',
    token_type: 'Bearer', expires_in: 7200, created_at: '', updated_at: '',
    password_masked: 'x',
  }
  /** 缺账户的补录去处:项目页「执行配置」模块里的项目凭证页签(坐标预筛同款) */
  const POOL_HREF = '/projects/7/exec-configs?tab=credentials&system=fin-service&env=2'

  beforeEach(() => {
    setup([PROW, PROW_RO])
    vi.mocked(projectsApi.getProjectContext).mockReset()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(true) as never)
    ec.listProjectExecConfigs.mockReset().mockResolvedValue([PROW, PROW_RO])
    ec.updateProjectExecConfig.mockReset()
    vi.mocked(credApi.listProjectCredentials).mockReset()
      .mockResolvedValue({ items: [] } as never)
    vi.mocked(credApi.testProjectCredential).mockReset()
      .mockResolvedValue({ ok: true, status_code: 200, message: '通' })
    vi.mocked(scenApi.listProjectScenarios).mockReset().mockResolvedValue({
      total: 1,
      items: [{ meta: { scenarioId: 'sc-p1', name: '项目场景一' } }],
    } as never)
  })

  it('接口来源:清单读项目入口、不碰个人入口;configId 选中带过来的那一行;页头写明项目归属', async () => {
    const w = await mountPage({ projectId: 7, configId: 22 })
    expect(ec.listProjectExecConfigs).toHaveBeenCalledTimes(1)
    expect(ec.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(ec.listExecConfigs).not.toHaveBeenCalled()
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('只读行')
    expect(w.get('[data-testid="ec-project-scope"]').text())
      .toContain('修改对所有成员同时生效')
    expect(w.find('[data-testid="ec-readonly"]').exists()).toBe(false)
    w.unmount()
  })

  it('凭证池:账户清单走项目池(不碰个人池),条目按项目池解析;预览场景只列本项目的', async () => {
    vi.mocked(credApi.listProjectCredentials).mockResolvedValue({ items: [POOL_ROW] } as never)
    const w = await mountPage({ projectId: 7 })
    expect(credApi.listProjectCredentials).toHaveBeenCalledTimes(1)
    expect(credApi.listProjectCredentials).toHaveBeenCalledWith(7)
    expect(authApi.listAll).not.toHaveBeenCalled()
    expect(scenApi.listProjectScenarios).toHaveBeenCalledWith(7, expect.objectContaining({ page: 1 }))
    expect(scenApi.listScenarioOptions).not.toHaveBeenCalled()
    // 取用条目 fin-service.merchant-b(ref username merchant-b)在项目池命中 → 已装载;
    // 列头写明是项目池
    await enterEdit(w)
    expect(w.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('已装载')
    expect(w.get('[data-testid="ec-idents-0"]').text()).toContain('项目池')
    expect(w.get('[data-testid="ec-idents-0"]').text()).not.toContain('个人池')
    w.unmount()
  })

  it('缺账户的补录去处:本项目的凭证页签(与概览页「登记凭证」同一个深链形状)', async () => {
    const w = await mountPage({ projectId: 7 })
    await enterEdit(w)
    expect(w.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('缺账户')
    expect(w.get('[data-testid="ec-ident-auth-fin-service.merchant-b"]')
      .attributes('href')).toBe(POOL_HREF)
    // 装载面板:同一条深链;列头同样是项目池
    await openTab(w, 'readiness')
    expect(w.get('[data-testid="ec-slot-miss-fin-service.merchant-b"]').text())
      .toContain('缺账户')
    expect(w.get('[data-testid="ec-goto-auth-fin-service.merchant-b"]')
      .attributes('href')).toBe(POOL_HREF)
    expect(w.get('[data-testid="ec-hub-bindings"]').text()).toContain('项目池')
    w.unmount()
  })

  it('账户名不可见(成员视图 / 无 credential.manage):装载列写「不判定」—— 不报缺账户、不出补录链接', async () => {
    // 没有管理权的成员:项目池行 username 是掩码(空串),写面整体只读 —— 节点
    // 编辑进不去(评审整改 P2-06;此前这一半靠 jsdom 不拦禁用 fieldset 里的
    // 点击才进得了编辑态,真实浏览器进不去);装载面板照常可读
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(false) as never)
    vi.mocked(credApi.listProjectCredentials).mockResolvedValue({
      items: [{ ...POOL_ROW, username: '' }],
    } as never)
    const w = await mountPage({ projectId: 7 })
    expect(w.find('[data-testid="ec-readonly"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-node-edit-0"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="ec-ident-0-fin-service.merchant-b"]').exists()).toBe(false)
    await openTab(w, 'readiness')
    expect(w.get('[data-testid="ec-slot-row-fin-service.merchant-b"]').text())
      .toContain('不判定')
    expect(w.find('[data-testid="ec-slot-miss-fin-service.merchant-b"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-goto-auth-fin-service.merchant-b"]').exists()).toBe(false)
    w.unmount()
    // 两个键各读各的:能改执行配置、但看不到账户名 —— 编辑态的装载列同样不判定
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(true, false) as never)
    const w2 = await mountPage({ projectId: 7 })
    expect(w2.find('[data-testid="ec-readonly"]').exists()).toBe(false)
    await enterEdit(w2)
    expect(w2.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('不判定')
    expect(w2.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .not.toContain('缺账户')
    expect(w2.find('[data-testid="ec-ident-auth-fin-service.merchant-b"]').exists()).toBe(false)
    w2.unmount()
  })

  it('保存走项目入口的改:PATCH /projects/7/exec-configs/21,带 expectedRevision', async () => {
    ec.updateProjectExecConfig.mockResolvedValue({ ...PROW, revision: 1, description: '新说明' })
    const w = await mountPage({ projectId: 7 })
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('新说明')
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateProjectExecConfig).toHaveBeenCalledWith(7, 21, {
      expectedRevision: 0, name: '项目常设', description: '新说明', tags: [],
    })
    expect(ec.updateExecConfig).not.toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('没有 exec_config.manage:只读 —— 写入口全收、编辑页签整体置灰;页签导航与查看照常', async () => {
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(false) as never)
    const w = await mountPage({ projectId: 7 })
    expect(w.get('[data-testid="ec-readonly"]').text()).toContain('只读')
    expect(w.find('[data-testid="ec-new"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-meta-edit"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-set-default"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-copy"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-del"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-save"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-edit-gate"]').attributes('disabled')).toBeDefined()
    // 查看不受影响:页签照常可切、左栏照常可选
    await w.get('[data-testid="ec-tab-readiness"]').trigger('click')
    expect(w.find('[data-testid="ec-hub"]').exists()).toBe(true)
    await w.get('[data-testid="ec-list-row-22"]').trigger('click')
    expect(w.get('[data-testid="ec-meta-name"]').text()).toBe('只读行')
    w.unmount()
  })

  it('行能力位:行上关掉的能力不出对应入口(管理权有,但这一行只读)', async () => {
    const w = await mountPage({ projectId: 7, configId: 22 })
    expect(w.find('[data-testid="ec-meta-edit"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-set-default"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-del"]').exists()).toBe(false)
    // 换到全开的那一行:三个入口都在
    await w.get('[data-testid="ec-list-row-21"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ec-meta-edit"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-set-default"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-del"]').exists()).toBe(true)
    w.unmount()
  })

  it('项目里还没有配置:空态指路「新建」与运行时的「另存为项目配置」', async () => {
    ec.listProjectExecConfigs.mockResolvedValue([])
    const w = await mountPage({ projectId: 7 })
    expect(w.get('[data-testid="ec-empty"]').text()).toContain('另存为项目配置')
    w.unmount()
  })

  it('私有空间没有项目凭证池:凭证池按属主个人池走(清单 / 解析 / 列头 / 补录深链同个人面);接口来源与写面仍走项目路径', async () => {
    // 私有空间不落成员行 —— 后端 can_use_project_credentials 为假,执行按属主
    // 个人池解析;credential.manage 在这里不是判定的依据
    vi.mocked(projectsApi.getProjectContext)
      .mockResolvedValue(ctxOf(true, false, 'private') as never)
    // 属主个人池里有命中的账户 → 已装载;列头是个人池;项目池入口不碰
    vi.mocked(authApi.listAll).mockResolvedValue([POOL_ROW] as never)
    const w = await mountPage({ projectId: 7 })
    expect(credApi.listProjectCredentials).not.toHaveBeenCalled()
    expect(authApi.listAll).toHaveBeenCalled()
    expect(ec.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="ec-readonly"]').exists()).toBe(false)
    await enterEdit(w)
    expect(w.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('已装载')
    expect(w.get('[data-testid="ec-idents-0"]').text()).toContain('个人池')
    w.unmount()
    // 个人池里没有 → 缺账户,补录去个人中心(与个人面同一条深链)
    vi.mocked(authApi.listAll).mockResolvedValue([] as never)
    const w2 = await mountPage({ projectId: 7 })
    await enterEdit(w2)
    expect(w2.get('[data-testid="ec-ident-0-fin-service.merchant-b"]').text())
      .toContain('缺账户')
    expect(w2.get('[data-testid="ec-ident-auth-fin-service.merchant-b"]')
      .attributes('href')).toBe('/profile/credentials?system=fin-service&envId=2')
    w2.unmount()
  })

  it('两个横幅都带「回到项目的执行配置」—— 深度编辑有来有回', async () => {
    const w = await mountPage({ projectId: 7 })
    expect(w.get('[data-testid="ec-project-scope"]').text()).toContain('项目执行配置')
    expect(w.get('[data-testid="ec-back-project"]').attributes('href'))
      .toBe('/projects/7/exec-configs')
    w.unmount()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(false) as never)
    const w2 = await mountPage({ projectId: 7 })
    expect(w2.get('[data-testid="ec-readonly"]').text()).toContain('只读')
    expect(w2.get('[data-testid="ec-back-project"]').attributes('href'))
      .toBe('/projects/7/exec-configs')
    w2.unmount()
  })
})

describe('ExecConfigsView — 归属切换、在途请求与写面门(评审整改 P1-02 / P2-06 / P3-01;台账 §3.172)', () => {
  const PSYS: SystemSubConfig[] = [{
    service: 'fin-service', aliases: ['fin-service.merchant-b'], bindings: {},
    carryOverrides: {},
  }]
  const PROW: ExecConfigRow = {
    ...ROW, id: 21, name: '项目常设', isDefault: true, scope: 'project', systems: PSYS,
    capabilities: { edit: true, delete: true, setDefault: true },
  }
  const PROW_RO: ExecConfigRow = {
    ...PROW, id: 22, name: '只读行', isDefault: false,
    capabilities: { edit: false, delete: false, setDefault: false },
  }
  const ctxOf = (manage: boolean) => ({
    id: 7, kind: 'normal', effectivePermissions: { 'exec_config.manage': manage },
  })

  beforeEach(() => {
    setup([ROW])
    vi.mocked(projectsApi.getProjectContext).mockReset()
    vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctxOf(true) as never)
    ec.listProjectExecConfigs.mockReset().mockResolvedValue([])
    vi.mocked(credApi.listProjectCredentials).mockReset().mockResolvedValue({ items: [] } as never)
    vi.mocked(scenApi.listProjectScenarios).mockReset().mockResolvedValue({ total: 0, items: [] } as never)
  })

  it('归属切换:个人页没保存的草稿不跨归属进项目编辑器;项目清单为空也不留上一份', async () => {
    const w = await mountPage()                        // 个人面
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('个人草稿')
    // 同一路由记录下换地址(侧栏 / 前进后退 / 地址栏):组件实例被复用
    await w.setProps({ projectId: 7, configId: null })
    await flushPromises()
    expect(ec.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(false)
    expect(w.text()).not.toContain('个人草稿')
    expect(w.get('[data-testid="ec-empty"]').text()).toContain('另存为项目配置')
    w.unmount()
  })

  it('换归属前先确认:拒绝就留在原地、草稿不动(路由守卫拦在提交之前);同意才换', async () => {
    const qid = (v: unknown) => {
      const n = typeof v === 'string' ? Number(v) : NaN
      return Number.isInteger(n) && n > 0 ? n : null
    }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{
        path: '/profile/exec-configs', component: ExecConfigsView,
        props: (route: { query: Record<string, unknown> }) => ({
          projectId: qid(route.query.projectId), configId: qid(route.query.configId) }),
      }],
    })
    await router.push('/profile/exec-configs')
    await router.isReady()
    const w = mount(
      { template: '<RouterView />' , components: { RouterView } },
      { global: { plugins: [createPinia(), router] } })
    await flushPromises()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('舍不得的草稿')

    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await router.push('/profile/exec-configs?projectId=7')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/profile/exec-configs')
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('舍不得的草稿')
    expect(ec.listProjectExecConfigs).not.toHaveBeenCalled()

    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    await router.push('/profile/exec-configs?projectId=7')
    await flushPromises()
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-list-row-21"]').exists()).toBe(true)
    w.unmount()
  })

  it('在途的旧清单不盖新的:个人清单晚回,项目页的行还是项目的', async () => {
    let release: (r: ExecConfigRow[]) => void = () => {}
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((resolve) => {
      release = resolve
    }))
    const w = await mountPage()                       // 个人清单在途
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    await w.setProps({ projectId: 7 })
    await flushPromises()
    expect(w.find('[data-testid="ec-list-row-21"]').exists()).toBe(true)
    release([ROW])
    await flushPromises()
    expect(w.find('[data-testid="ec-list-row-7"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-list-row-21"]').exists()).toBe(true)
    w.unmount()
  })

  it('行上 edit=false:整个写面收起(节点编辑 / 移除 / 追加 / 保存都不可用),只读查看照常', async () => {
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    const w = await mountPage({ projectId: 7, configId: 22 })
    expect(w.find('[data-testid="ec-save"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-edit-gate"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="ec-node-edit-0"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="ec-sys-rm-0"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="ec-node-add-card"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="ec-node-view-0"]').exists()).toBe(true)
    // 换到可编辑的那一行:写面回来
    await w.get('[data-testid="ec-list-row-21"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ec-save"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-node-edit-0"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('项目行没带能力位(旧后端回包):按只读处理,不默认放行', async () => {
    const noCaps: ExecConfigRow = { ...PROW, capabilities: undefined }
    ec.listProjectExecConfigs.mockResolvedValue([noCaps])
    const w = await mountPage({ projectId: 7 })
    expect(w.find('[data-testid="ec-save"]').exists()).toBe(false)
    expect(w.get('[data-testid="ec-node-edit-0"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('写操作后的重取清单晚到:期间换了归属就不再选中、不动表单(复制这一路的实例)', async () => {
    ec.copyExecConfig.mockResolvedValue({ ...ROW, id: 70, name: '副本', isDefault: false })
    const w = await mountPage()                              // 个人面
    await w.get('[data-testid="ec-copy"]').trigger('click')
    await w.get('[data-testid="ec-copy-name"]').setValue('副本')
    let release: (r: ExecConfigRow[]) => void = () => {}
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((resolve) => {
      release = resolve
    }))
    await w.get('[data-testid="ec-copy-ok"]').trigger('click')
    await flushPromises()
    expect(ec.copyExecConfig).toHaveBeenCalledTimes(1)     // 复制已成功,清单重取在途
    // 期间切到项目面,开始写一份新的项目草稿
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    await w.setProps({ projectId: 7 })
    await flushPromises()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('项目草稿')
    release([ROW, { ...ROW, id: 70, name: '副本' }])      // 个人清单此刻才回来
    await flushPromises()
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(true)
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value)
      .toBe('项目草稿')
    w.unmount()
  })

  it('切回个人面而个人清单读取失败:左栏不留上一归属的项目配置,错误照实显示', async () => {
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    const w = await mountPage({ projectId: 7 })
    expect(w.find('[data-testid="ec-list-row-21"]').exists()).toBe(true)
    ec.listExecConfigs.mockRejectedValueOnce(new Error('个人清单读取失败'))
    await w.setProps({ projectId: null })
    await flushPromises()
    expect(w.find('[data-testid="ec-list-row-21"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-list-row-22"]').exists()).toBe(false)
    expect(w.text()).toContain('个人清单读取失败')
    w.unmount()
  })

  it('就绪度页的装载说明写对池:个人面说个人池,项目变体说项目池', async () => {
    const p = await mountPage()
    await openTab(p, 'readiness')
    expect(p.get('[data-testid="ec-hub-slots"]').text()).toContain('取个人池账户')
    expect(p.get('[data-testid="ec-hub-slots"]').text()).not.toContain('取项目池账户')
    p.unmount()
    ec.listProjectExecConfigs.mockResolvedValue([PROW, PROW_RO])
    const j = await mountPage({ projectId: 7 })
    await openTab(j, 'readiness')
    expect(j.get('[data-testid="ec-hub-slots"]').text()).toContain('取项目池账户')
    expect(j.get('[data-testid="ec-hub-slots"]').text()).not.toContain('取个人池账户')
    j.unmount()
  })
})

describe('ExecConfigsView — 同一归属内的选择与编辑保护(2026-12-26 第三轮评审 P2-02;台账 §3.174)', () => {
  // 归属代次(bootSeq)管的是「换了个人 / 项目」;同一归属内,写操作在飞时用户
  // 换选中、改草稿,回来的收尾回填此前照旧执行 —— 复制 44 后切到 45 并编辑,
  // 清单回来自动跳到副本 46,45 的草稿丢失。
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    _resetAliasCacheForTest()
    setup()
  })

  const OTHER: ExecConfigRow = {
    id: 9, name: '跨境链路@PRE', isDefault: false, revision: 3, description: '原说明',
    systems: [{ service: 'crm', bindings: { 'crm.admin': 'admin' }, carryOverrides: {} }],
  }
  const descOf = (w: Awaited<ReturnType<typeof mountPage>>) =>
    (w.get('[data-testid="ec-desc"]').element as HTMLInputElement).value

  it('复制在飞时切到另一份并编辑:清单回来后不跳到副本,停在改的那一份、草稿不丢', async () => {
    const COPY = { id: 10, name: '副本', isDefault: false, revision: 0, systems: ROW.systems }
    ec.listExecConfigs.mockResolvedValue([ROW, OTHER])
    ec.copyExecConfig.mockResolvedValue(COPY)
    const w = await mountPage()                         // 选中默认的 7
    await w.get('[data-testid="ec-copy"]').trigger('click')
    await w.get('[data-testid="ec-copy-name"]').setValue('副本')
    let release!: (r: ExecConfigRow[]) => void
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((r) => { release = r }))
    await w.get('[data-testid="ec-copy-ok"]').trigger('click')
    await flushPromises()
    expect(ec.copyExecConfig).toHaveBeenCalledTimes(1)   // 复制已成功,清单重取在途
    await w.get('[data-testid="ec-list-row-9"]').trigger('click')
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('在飞时改的草稿')
    release([ROW, OTHER, COPY])                          // 清单此刻才回来
    await flushPromises()
    expect(w.get('[data-testid="ec-list-row-9"]').classes()).toContain('on')
    expect(w.get('[data-testid="ec-list-row-10"]').classes()).not.toContain('on')
    expect(w.find('[data-testid="ec-list-row-10"]').exists()).toBe(true)   // 副本在左栏
    expect(descOf(w)).toBe('在飞时改的草稿')
    w.unmount()
  })

  it('保存在飞时接着改草稿:成功后不整表单回填(新改动留着、头卡还在编辑态);再保存按刚落库的版本', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 0, description: 'd', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockResolvedValue({ ...META, revision: 1 })
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('第一笔')
    let release!: (r: ExecConfigRow[]) => void
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((r) => { release = r }))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-desc"]').setValue('第一笔 + 在飞时改的第二笔')
    release([{ ...META, revision: 1 }])                  // 保存后的清单此刻才回来
    await flushPromises()
    expect(descOf(w)).toBe('第一笔 + 在飞时改的第二笔')
    // 接着保存:草稿基线已对到刚落库的 v1 —— 不撞自己刚写进去的那一版
    ec.listExecConfigs.mockResolvedValue([{ ...META, revision: 2 }])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenLastCalledWith(21, expect.objectContaining({
      expectedRevision: 1, description: '第一笔 + 在飞时改的第二笔',
    }))
    w.unmount()
  })

  it('对照:在飞时什么都没动,照旧收尾(复制完成选中副本)', async () => {
    const COPY = { id: 10, name: '副本', isDefault: false, revision: 0, systems: ROW.systems }
    ec.copyExecConfig.mockResolvedValue(COPY)
    const w = await mountPage()
    ec.listExecConfigs.mockResolvedValue([ROW, COPY])
    await w.get('[data-testid="ec-copy"]').trigger('click')
    await w.get('[data-testid="ec-copy-name"]').setValue('副本')
    await w.get('[data-testid="ec-copy-ok"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-list-row-10"]').classes()).toContain('on')
    w.unmount()
  })

  it('保存成功后别的会话紧接着又存了一版:保存基线取回包的版本(这次 UPDATE 产生的那一版),不从重取的清单里拿 —— 清单里版本更新时保留草稿、提示并发冲突;再保存照旧按自己的版本提交', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 0, description: 'd', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockResolvedValue({ ...META, revision: 1, description: '第一笔' })
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('第一笔')
    let release!: (r: ExecConfigRow[]) => void
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((r) => { release = r }))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-desc"]').setValue('第一笔 + 在飞时改的第二笔')
    release([{ ...META, revision: 2, description: '别的会话的改动' }])   // B 在 A 的 v1 之后又存了 v2
    await flushPromises()
    expect(descOf(w)).toBe('第一笔 + 在飞时改的第二笔')
    const err = w.get('[data-testid="ec-err"]').text()
    expect(err).toContain('v2')
    expect(err).toContain('草稿已保留')
    ec.listExecConfigs.mockResolvedValue([{ ...META, revision: 2 }])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    // 按 v1(自己见过的最后一版)提交 —— 后端的版本冲突拦住,不会带着 v2 越过 B 的修改
    expect(ec.updateExecConfig).toHaveBeenLastCalledWith(21, expect.objectContaining({
      expectedRevision: 1 }))
    w.unmount()
  })

  it('新建在飞时接着编辑:成功后绑定到新建的那一行(切到编辑模式、记下它的版本),后续输入留着 —— 再保存是改这一行,不会再建一份', async () => {
    const CREATED = { id: 31, name: '新套', isDefault: false, revision: 0, systems: [] }
    ec.createExecConfig.mockResolvedValue(CREATED)
    const w = await mountPage()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('新套')
    let release!: (r: ExecConfigRow[]) => void
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((r) => { release = r }))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.createExecConfig).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="ec-desc"]').setValue('在飞时接着填的说明')
    release([ROW, CREATED])                               // 清单此刻才回来
    await flushPromises()
    expect(w.get('[data-testid="ec-list-row-31"]').classes()).toContain('on')
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(false)
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value).toBe('新套')
    expect(descOf(w)).toBe('在飞时接着填的说明')
    ec.listExecConfigs.mockResolvedValue([ROW, { ...CREATED, revision: 1 }])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.createExecConfig).toHaveBeenCalledTimes(1)      // 没有再建
    expect(ec.updateExecConfig).toHaveBeenLastCalledWith(31, expect.objectContaining({
      expectedRevision: 0, description: '在飞时接着填的说明',
    }))
    w.unmount()
  })

  it('对照:新建在飞时又点了一次「新建」(表单已重置成另一份空草稿)—— 回来不把这份绑到刚建的那一行', async () => {
    const CREATED = { id: 31, name: '新套', isDefault: false, revision: 0, systems: [] }
    ec.createExecConfig.mockResolvedValue(CREATED)
    const w = await mountPage()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('新套')
    let release!: (r: ExecConfigRow[]) => void
    ec.listExecConfigs.mockReturnValueOnce(new Promise<ExecConfigRow[]>((r) => { release = r }))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="ec-new"]').trigger('click')   // 放弃并新建:表单回空
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value).toBe('')
    release([ROW, CREATED])
    await flushPromises()
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(true)
    expect((w.get('[data-testid="ec-name"]').element as HTMLInputElement).value).toBe('')
    expect(w.get('[data-testid="ec-list-row-31"]').classes()).not.toContain('on')
    w.unmount()
  })

  it('新建成功但清单重取失败:编辑器不得退回新建态 —— 先认下新建的那一行(之后保存是改这一行),清单重取只报错', async () => {
    const CREATED = { id: 31, name: '新套', isDefault: false, revision: 0, systems: [] }
    ec.createExecConfig.mockResolvedValue(CREATED)
    const w = await mountPage()
    await w.get('[data-testid="ec-new"]').trigger('click')
    await w.get('[data-testid="ec-name"]').setValue('新套')
    ec.listExecConfigs.mockRejectedValueOnce(new Error('网络异常'))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.createExecConfig).toHaveBeenCalledTimes(1)
    expect(toast.success).toHaveBeenCalledWith('配置已创建')
    expect(w.find('[data-testid="ec-form-create"]').exists()).toBe(false)
    // 建成的行已在本地清单里(清单没取回来):左栏有它、编辑器认得选中的是这一行
    expect(w.find('[data-testid="ec-list-row-31"]').exists()).toBe(true)
    expect(w.get('[data-testid="ec-list-row-31"]').classes()).toContain('on')
    expect(w.get('[data-testid="ec-err"]').text()).toContain('网络异常')
    // 再保存:改这一行,不再建一份
    ec.listExecConfigs.mockResolvedValue([ROW, CREATED])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.createExecConfig).toHaveBeenCalledTimes(1)
    expect(ec.updateExecConfig).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('保存成功但清单重取失败:版本基线照样对到这次存进去的那一版 —— 再保存不撞自己刚写的那一版', async () => {
    const META: ExecConfigRow = {
      id: 21, name: '元信息套', isDefault: true, revision: 0, description: 'd', tags: [],
      systems: [{ service: 'fin-service', aliases: [], bindings: {}, carryOverrides: {} }],
    }
    setup([META])
    ec.updateExecConfig.mockResolvedValue({ ...META, revision: 1 })
    const w = await mountPage()
    await enterMetaEdit(w)
    await w.get('[data-testid="ec-desc"]').setValue('第一笔')
    ec.listExecConfigs.mockRejectedValueOnce(new Error('网络异常'))
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="ec-err"]').text()).toContain('网络异常')
    expect(descOf(w)).toBe('第一笔')                       // 草稿不丢
    ec.listExecConfigs.mockResolvedValue([{ ...META, revision: 1 }])
    await w.get('[data-testid="ec-save"]').trigger('click')
    await flushPromises()
    expect(ec.updateExecConfig).toHaveBeenLastCalledWith(21, expect.objectContaining({
      expectedRevision: 1 }))
    w.unmount()
  })
})
