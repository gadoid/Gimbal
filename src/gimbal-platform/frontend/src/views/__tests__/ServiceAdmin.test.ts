/**
 * ServiceAdmin.vue — 服务注册(按 stitch 原型完整重建后的行为面):
 *   - 指标条:服务/实例/凭据别名/缺配置;实时同步徽标;
 *   - plate 差异横幅:未登记候选、批量导入(POST /services/import-catalog)、
 *     单条预填登记;
 *   - 筛选矩阵:搜索 / 环境快切 / 分类页签 / 排序 + 服务卡分页;
 *   - 服务卡片:标识区(名/系统/接入态/漂移)、说明行内编辑、就绪度摘要、
 *     部署节点预览条;
 *   - 实例表:一环境一行(实例 = 服务 × 环境)、Tag(环境)过滤、就绪度
 *     三 chip、凭据槽位、每页 5 条分页;
 *   - 配置管理抽屉:连通测速、地址登记/编辑/删除、说明保存、调用身份卡
 *     (拨测/设默认/编辑/删除/复制)、实例配置、测试全槽位、保存配置;
 *   - 环境管理(聚焦态)与主档登记弹框保持。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ServiceAdmin from '@/views/ServiceAdmin.vue'
import * as envApi from '@/api/environments'
import * as depApi from '@/api/deployments'
import * as svcApi from '@/api/services'
import * as aliasApi from '@/api/service-aliases'
import * as authApi from '@/api/auth_sessions'
import { _resetAliasCacheForTest } from '@/utils/alias-cache'
import { confirmAction } from '@/utils/confirmAction'
import { toast } from '@/utils/toast'
import type { ServiceRow, InstanceRow } from '@/api/services'
import type { ServiceAliasRow } from '@/api/service-aliases'
import type { AuthSession, TestResult } from '@/api/auth_sessions'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn() }))
vi.mock('@/api/service-aliases', () => ({
  listAliases: vi.fn(),
  createAlias: vi.fn(),
  patchAlias: vi.fn(),
  deleteAlias: vi.fn(),
  getAliasReferences: vi.fn(),
  onAliasMutated: vi.fn(),
}))
vi.mock('@/api/auth_sessions', () => ({
  listAll: vi.fn(),
  testConnection: vi.fn(),
  setDefault: vi.fn(),
}))

const ENVS = [
  { id: 1, name: '测试', description: '', lines: {}, owner_id: null, is_default: true },
  { id: 2, name: '预发', description: '', lines: {}, owner_id: null, is_default: false },
]
const SERVICES: ServiceRow[] = [
  { name: 'fin-service', system: 'fin', kind: 'plate', abbr: '', inCatalog: true,
    description: '交易核心服务,负责订单/支付', createdAt: null, updatedAt: '2026-11-01T10:00:00' },
  { name: 'fin-report-service', system: 'fin', kind: 'plate', abbr: '', inCatalog: true,
    description: '', createdAt: null, updatedAt: '2026-11-02T10:00:00' },
  { name: 'wms-service', system: 'wms', kind: 'external', abbr: '', inCatalog: false,
    description: '', createdAt: null, updatedAt: null },
]
const INSTANCES: InstanceRow[] = [
  { system: 'fin', envId: 1, envName: '测试', groupId: 'g-fin-1',
    tags: ['测试'], loginUrl: 'http://fin/auth',
    line: '1.0', note: '联调用', updatedAt: null },
]
const DEPS = [
  { id: 11, baseService: 'fin-service', envId: 1, baseUrl: 'http://fin-dev' },
]
const ALIASES: ServiceAliasRow[] = [
  { aliasName: 'fin-service.merchant-b', baseService: 'fin-service',
    slot: 'fin-service.merchant-b', kind: 'plate', envId: 1,
    refMode: 'username', refUsername: 'merchant-b',
    display: '商户B视角', createdAt: '', updatedAt: '' },
  { aliasName: 'fin-service.admin', baseService: 'fin-service',
    slot: 'fin-service.admin', kind: 'plate', envId: 2,
    refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
]
const ACCOUNTS: AuthSession[] = [
  { id: 101, system: 'fin', envId: 1, username: 'merchant-b',
    token_type: 'cookie', expires_in: 7200, isDefault: false,
    created_at: '', updated_at: '', password_masked: '••••',
    accountFields: { tenant: 'fin' } },
  { id: 102, system: 'fin', envId: 2, username: 'admin',
    token_type: 'token', expires_in: 3600, isDefault: true,
    created_at: '', updated_at: '', password_masked: '••••' },
]

function mockAliases(): void {
  vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
    base?: string; q?: string; page?: number; page_size?: number
  }) => {
    const base = params?.base
    const items = base ? ALIASES.filter((a) => a.baseService === base) : ALIASES
    return Promise.resolve({
      items: params?.page_size === 1 ? [] : items,
      total: items.length,
      page: params?.page ?? 1,
      pageSize: params?.page_size ?? 100,
    })
  })
}

function setupBase(overrides: Partial<{
  services: ServiceRow[]
  envs: typeof ENVS
  deps: typeof DEPS
  instances: InstanceRow[]
  unregistered: string[]
  plateReachable: boolean
}> = {}) {
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue(overrides.envs ?? ENVS)
  vi.spyOn(depApi, 'listDeployments').mockResolvedValue(overrides.deps ?? DEPS)
  vi.spyOn(svcApi, 'listServices').mockResolvedValue({
    services: overrides.services ?? SERVICES,
    unregistered: overrides.unregistered ?? ['order-service'],
    plateReachable: overrides.plateReachable ?? true,
  })
  vi.spyOn(svcApi, 'listInstances').mockResolvedValue(overrides.instances ?? INSTANCES)
  vi.mocked(authApi.listAll).mockResolvedValue(ACCOUNTS)
  mockAliases()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  _resetAliasCacheForTest()   // 条目单源缓存跨用例隔离(alias-cache)
  document.body.innerHTML = ''
  setupBase()
})

async function mountPage() {
  const w = mount(ServiceAdmin, { global: { plugins: [createPinia()] }, attachTo: document.body })
  await flushPromises()
  return w
}

/** 带路由挂载:要断言 router-link 渲染出的 href 时用(其余用例不带路由) */
async function mountPageWithRouter() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/service-admin', component: ServiceAdmin },
      { path: '/service-admin/:alias', component: { template: '<div/>' } },
    ],
  })
  await router.push('/service-admin')
  await router.isReady()
  const w = mount(ServiceAdmin, {
    global: { plugins: [createPinia(), router] }, attachTo: document.body,
  })
  await flushPromises()
  return w
}

async function expand(w: Awaited<ReturnType<typeof mountPage>>, svc: string) {
  await w.get(`[data-testid="svc-expand-${svc}"]`).trigger('click')
  await flushPromises()
}

async function openDrawer(w: Awaited<ReturnType<typeof mountPage>>, svc: string, envId: number) {
  // 卡片可能已展开(连续开不同环境)- 只在缺少入口时点展开
  if (!w.find(`[data-testid="mx-inst-${svc}-${envId}"]`).exists()) {
    await expand(w, svc)
  }
  await w.get(`[data-testid="mx-inst-${svc}-${envId}"]`).trigger('click')
  await flushPromises()
}

async function openSvcMenu(w: Awaited<ReturnType<typeof mountPage>>, svc: string) {
  await w.get(`[data-testid="svc-more-${svc}"]`).trigger('click')
  await flushPromises()
}
function bodyEl(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

// ══ 指标条 / 差异横幅 / 筛选 ═══════════════════════════════════
describe('ServiceAdmin — 指标条与差异横幅', () => {
  it('指标:服务/实例/条目/缺配置 + 实时同步徽标', async () => {
    const w = await mountPage()
    expect(w.get('[data-testid="metric-services"]').text()).toContain('3')
    expect(w.get('[data-testid="metric-instances"]').text()).toContain('1')
    expect(w.get('[data-testid="metric-aliases"]').text()).toContain('2')
    expect(w.get('[data-testid="metric-gaps"]').text()).toContain('3')
    expect(w.get('[data-testid="sync-bar"]').text()).toContain('plate 目录同步正常')
    w.unmount()
  })

  it('差异横幅:未登记候选 + 批量导入 → importCatalog(names)', async () => {
    vi.spyOn(svcApi, 'importCatalog').mockResolvedValue({
      created: ['order-service'], skipped: [], unregistered: [], plateReachable: true,
    })
    const w = await mountPage()
    expect(w.get('[data-testid="recon-panel"]').text()).toContain('order-service')
    await w.get('[data-testid="recon-batch-import"]').trigger('click')
    await flushPromises()
    expect(svcApi.importCatalog).toHaveBeenCalledWith(['order-service'])
    w.unmount()
  })

  it('plate 不可达:不把「暂时失联」呈现成漂移/目录缺席(回归钉)', async () => {
    // 不可达时后端把全部 plate 行置 inCatalog=false —— 守卫前卡片会
    // 显示「漂移」chip、「Plate(目录缺席)」,页签计数清零
    setupBase({
      plateReachable: false,
      services: SERVICES.map((s) =>
        s.kind === 'plate' ? { ...s, inCatalog: false } : s),
    })
    const w = await mountPage()
    expect(w.get('[data-testid="sync-bar"]').text())
      .toContain('plate 目录不可达')
    // 漂移 chip 不出(对账暂停,不给结论)
    expect(w.find('[data-testid="mx-drift-fin-service"]').exists()).toBe(false)
    // 接入态 = 「同步状态未知」弱态,不冒充「目录缺席」
    expect(w.get('[data-testid="mx-row-fin-service"]').text())
      .toContain('Plate · 同步状态未知')
    // 「Plate 已同步」页签计数不因失联清零
    expect(w.get('[data-testid="metric-services"]').text()).toContain('3')
    w.unmount()
  })

  it('全局「导入 Plate 服务定义」→ importCatalog([]);plate 不可达时禁用', async () => {
    vi.spyOn(svcApi, 'importCatalog').mockResolvedValue({
      created: ['order-service'], skipped: [], unregistered: [], plateReachable: true,
    })
    const w = await mountPage()
    await w.get('[data-testid="import-catalog"]').trigger('click')
    await flushPromises()
    expect(svcApi.importCatalog).toHaveBeenCalledWith([])
    w.unmount()
  })

  it('筛选:搜索 / 分类页签 / 环境下拉(默认全部)', async () => {
    const w = await mountPage()
    // 环境下拉:默认「全部环境」,选项带已登记服务数
    const sel = w.get('[data-testid="dep-env-select"]').element as HTMLSelectElement
    expect(sel.value).toBe('')
    expect([...sel.options].map((o) => o.textContent?.trim()))
      .toEqual(['全部环境', '测试(2)', '预发(0)'])
    await w.get('[data-testid="svc-search"]').setValue('wms')
    await flushPromises()
    expect(w.findAll('[data-testid^="mx-row-"]')).toHaveLength(1)
    await w.get('[data-testid="svc-search"]').setValue('')
    await flushPromises()
    await w.get('[data-testid="tab-external"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="mx-row-"]')).toHaveLength(1)
    expect(w.find('[data-testid="mx-row-wms-service"]').exists()).toBe(true)
    await w.get('[data-testid="tab-all"]').trigger('click')
    await flushPromises()
    // 环境筛选 = 正向下钻:只显该标签下有登记(地址 ∨ 系统实例)的服务
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    expect(w.find('[data-testid="mx-row-fin-service"]').exists()).toBe(true)
    expect(w.find('[data-testid="mx-row-wms-service"]').exists()).toBe(false)
    w.unmount()
  })
})

// ══ 服务卡片 ═════════════════════════════════════════════════
describe('ServiceAdmin — 服务卡片', () => {
  it('标识区/就绪度/预览条/漂移徽章', async () => {
    vi.spyOn(svcApi, 'listServices').mockResolvedValue({
      services: [{ ...SERVICES[0], inCatalog: false }, ...SERVICES.slice(1)],
      unregistered: [], plateReachable: true,
    })
    const w = await mountPage()
    const card = w.get('[data-testid="mx-row-fin-service"]')
    expect(card.text()).toContain('Plate(目录缺席)')
    expect(w.find('[data-testid="mx-drift-fin-service"]').exists()).toBe(true)
    expect(w.get('[data-testid="svc-cov-fin-service"]').text()).toContain('1/2 实例就绪')
    expect(w.get('[data-testid="svc-cov-fin-service"]').text())
      .toContain('地址 1/2 · 登录口 1/2')
    expect(w.get('[data-testid="mx-prev-fin-service-1"]').text())
      .toContain('http://fin-dev')
    // wms 无部署 → 提示
    expect(w.get('[data-testid="mx-row-wms-service"]').text()).toContain('暂无部署节点')
    w.unmount()
  })

  it('说明行内编辑 → patchService', async () => {
    vi.spyOn(svcApi, 'patchService').mockResolvedValue({
      ...SERVICES[2], description: '仓储服务',
    })
    const w = await mountPage()
    await w.get('[data-testid="meta-cell-wms-service"]').trigger('click')
    await w.get('[data-testid="meta-input-wms-service"]').setValue('仓储服务')
    await w.get('[data-testid="meta-save-wms-service"]').trigger('click')
    await flushPromises()
    expect(svcApi.patchService).toHaveBeenCalledWith('wms-service', {
      description: '仓储服务',
    })
    w.unmount()
  })

  it('服务卡分页:5 条/页 + 翻页', async () => {
    const many: ServiceRow[] = Array.from({ length: 7 }, (_, i) => ({
      name: `svc-${i}`, system: `sys-${i}`, kind: 'plate' as const,
      abbr: '', inCatalog: true, description: '', createdAt: null,
      updatedAt: `2026-11-0${i + 1}T00:00:00`,
    }))
    setupBase({ services: many, deps: [], instances: [] })
    const w = await mountPage()
    expect(w.findAll('[data-testid^="mx-row-"]')).toHaveLength(5)
    expect(w.get('[data-testid="svc-page-info"]').text()).toContain('显示 1 - 5 项')
    await w.get('[data-testid="svc-page-next"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="mx-row-"]')).toHaveLength(2)
    expect(w.get('[data-testid="svc-page-info"]').text()).toContain('显示 6 - 7 项')
    w.unmount()
  })
})

// ══ 实例表(展开)═══════════════════════════════════════════════
describe('ServiceAdmin — 实例表', () => {
  it('展开:一环境一行 + 就绪度 + 槽位;服务内无 Tag 过滤,筛选只在外层', async () => {
    const w = await mountPage()
    await expand(w, 'fin-service')
    expect(w.get('[data-testid="inst-row-fin-service-1"]').text()).toContain('fin-service-测试')
    expect(w.get('[data-testid="inst-row-fin-service-1"]').text()).toContain('✓ 地址')
    expect(w.get('[data-testid="inst-row-fin-service-1"]').text()).toContain('✓ 登录口')
    expect(w.get('[data-testid="inst-row-fin-service-1"]').text()).toContain('1 个配置槽位')
    expect(w.get('[data-testid="inst-slots-fin-service-1"]').text()).toContain('ref merchant-b')
    // env2 缺地址/登录口;条目不在此环境(admin 属于 env2,但条目加载后按 env 过滤)
    expect(w.get('[data-testid="inst-row-fin-service-2"]').text()).toContain('缺地址')
    // 服务内部不再提供 Tag 过滤条(筛选轴只在外层筛选矩阵)
    expect(w.find('[data-testid="tag-fin-service-1"]').exists()).toBe(false)
    // 外层聚焦标签 = 正向下钻:只看该标签下有登记的服务
    await w.get('[data-testid="dep-env-select"]').setValue('2')
    await flushPromises()
    expect(w.find('[data-testid="mx-row-fin-service"]').exists()).toBe(false)
    // 聚焦 env1 → fin 在列,实例表只显 env1 一行
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    await flushPromises()
    expect(w.find('[data-testid="mx-row-fin-service"]').exists()).toBe(true)
    expect(w.find('[data-testid="inst-row-fin-service-1"]').exists()).toBe(true)
    expect(w.find('[data-testid="inst-row-fin-service-2"]').exists()).toBe(false)
    w.unmount()
  })

  it('实例分页:每页 5 条 + 翻页', async () => {
    const envs6 = Array.from({ length: 6 }, (_, i) => ({
      id: i + 1, name: `e${i + 1}`, description: '', lines: {},
      owner_id: null, is_default: i === 0,
    }))
    setupBase({ envs: envs6, deps: [], instances: [] })
    const w = await mountPage()
    await expand(w, 'fin-service')
    expect(w.findAll('[data-testid^="inst-row-fin-service-"]')).toHaveLength(5)
    expect(w.get('[data-testid="inst-page-info-fin-service"]').text())
      .toContain('显示第 1 - 5 条')
    await w.get('[data-testid="inst-page-next-fin-service"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="inst-row-fin-service-"]')).toHaveLength(1)
    expect(w.find('[data-testid="inst-row-fin-service-6"]').exists()).toBe(true)
    w.unmount()
  })
})

// ══ 配置管理抽屉 ══════════════════════════════════════════════
describe('ServiceAdmin — 配置管理抽屉', () => {
  it('打开:就绪徽标 + 该标签下的条目卡(不混入其它环境)', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(true)
    expect(w.get('[data-testid="cfg-readiness"]').text()).toContain('配置就绪')
    expect(w.find('[data-testid="face-card-fin-service.merchant-b"]').exists()).toBe(true)
    expect(w.find('[data-testid="face-card-fin-service.admin"]').exists()).toBe(false)
    const face = w.get('[data-testid="face-card-fin-service.merchant-b"]')
    expect(face.text()).toContain('ref merchant-b')
    expect(face.text()).toContain('merchant-b')
    expect(face.text()).toContain('已托管(不回显)')
    expect(w.get('[data-testid="cfg-faces-count"]').text()).toContain('1')
    w.unmount()
  })

  it('抽屉分区按「部署 → 系统认证与版本 → 调用身份 → Carry 与引用」排列(页面稿 P03)', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const titles = w.findAll('[data-testid="cfg-drawer"] .svc-panel-title').map((el) => el.text())
    expect(titles[0]).toContain('部署')
    expect(titles[1]).toContain('系统认证与版本')
    expect(titles[2]).toContain('调用身份')
    w.unmount()
  })

  it('系统认证与版本:写明同系统同环境共享,并列出保存后受影响的服务', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const scope = w.get('[data-testid="cfg-auth-scope"]').text()
    expect(scope).toContain('同系统同环境')
    expect(scope).toContain('fin-service')
    expect(scope).toContain('fin-report-service')
    w.unmount()
  })

  it('调用身份:写明账户引用是全局的(保存后所有引用它的场景同时生效)—— 编排页撤下拉后的显式维护处', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const scope = w.get('[data-testid="cfg-faces-scope"]').text()
    expect(scope).toContain('全局')
    expect(scope).toContain('所有引用')
    w.unmount()
  })

  it('Carry 与引用:给出到服务子页「字段默认值」的维护入口', async () => {
    const w = await mountPageWithRouter()
    await openDrawer(w, 'fin-service', 1)
    expect(w.get('[data-testid="cfg-carry-fields-link"]').attributes('href'))
      .toBe('/service-admin/fin-service?tab=fields')
    w.unmount()
  })

  it('连通测速 → pingDeployment(id) 并展示结果', async () => {
    vi.spyOn(depApi, 'pingDeployment').mockResolvedValue({
      ok: true, statusCode: 200, latencyMs: 12, message: 'HTTP 200 · 12ms',
    })
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-ping"]').trigger('click')
    await flushPromises()
    expect(depApi.pingDeployment).toHaveBeenCalledWith(11)
    expect(w.get('[data-testid="cfg-ping-result"]').text()).toContain('HTTP 200 · 12ms')
    w.unmount()
  })

  it('地址编辑 → updateDeployment;缺地址 → createDeployment', async () => {
    vi.spyOn(depApi, 'updateDeployment').mockResolvedValue(
      { id: 11, baseService: 'fin-service', envId: 1, baseUrl: 'http://v2' })
    vi.spyOn(depApi, 'createDeployment').mockResolvedValue(
      { id: 12, baseService: 'fin-service', envId: 2, baseUrl: 'http://fin-uat' })
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-url-edit"]').trigger('click')
    await w.get('[data-testid="mx-url-fin-service-1"]').setValue('http://v2')
    await w.get('[data-testid="mx-save-fin-service-1"]').trigger('click')
    await flushPromises()
    expect(depApi.updateDeployment).toHaveBeenCalledWith(11, 'http://v2')
    // 切到 env2(缺地址)→ 登记
    await w.get('[data-testid="cfg-close"]').trigger('click')
    await openDrawer(w, 'fin-service', 2)
    await w.get('[data-testid="mx-new-url-fin-service-2"]').setValue('http://fin-uat')
    await w.get('[data-testid="mx-register-fin-service-2"]').trigger('click')
    await flushPromises()
    expect(depApi.createDeployment).toHaveBeenCalledWith({
      baseService: 'fin-service', envId: 2, baseUrl: 'http://fin-uat',
    })
    w.unmount()
  })

  it('实例配置与说明 → putInstance;底部保存合并 url+实例', async () => {
    // 登录口改了、同系统还有别的服务 → 先确认「修改共享登录入口」(下面单独有用例钉)
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.spyOn(svcApi, 'putInstance').mockResolvedValue({
      system: 'fin', envId: 1, envName: '测试', groupId: 'g-fin-1',
      tags: ['测试'], loginUrl: 'http://fin/auth2',
      line: '2.0', note: '新说明', updatedAt: null,
    })
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    expect((w.get('[data-testid="inst-form-url"]').element as HTMLInputElement).value)
      .toBe('http://fin/auth')
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="inst-form-line"]').setValue('2.0')
    await w.get('[data-testid="cfg-note"]').setValue('新说明')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(svcApi.putInstance).toHaveBeenCalledWith('fin', 1, {
      loginUrl: 'http://fin/auth2', line: '2.0', note: '新说明',
    })
    w.unmount()
  })

  it('条目卡凭据就绪(§8.3 口径):跨标签唯一默认账户命中,不误报缺账户', async () => {
    // fin-service.admin 改挂 env 1(default ref),唯一默认账户 102 在
    // env 2 —— 后端 _pick_one 语义:同标签无 → system 内唯一默认回落
    // 命中(0059 默认按 (池, system) 唯一,跨标签共用是正常形态)。
    // 旧实现按「条目 env == 账户 env」严判,此布景会误报「缺账户」。
    const shifted = ALIASES.map((a) => a.aliasName === 'fin-service.admin'
      ? { ...a, envId: 1 } : a)
    vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
      base?: string; q?: string; page?: number; page_size?: number
    }) => {
      const base = params?.base
      const items = base ? shifted.filter((a) => a.baseService === base) : shifted
      return Promise.resolve({
        items, total: items.length, page: 1, pageSize: params?.page_size ?? 100,
      })
    })
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    // 有账户只说明「已装载」(S04 R4:装载与拨测分开,拨过才说鉴权有效)
    expect(w.get('[data-testid="face-card-fin-service.admin"]').text())
      .toContain('已装载')
    // 同标签命中不受影响(username ref,账户 101 在 env 1)
    expect(w.get('[data-testid="face-card-fin-service.merchant-b"]').text())
      .toContain('已装载')
    w.unmount()
  })

  it('条目卡:拨测 / 设默认 / 编辑 / 删除', async () => {
    const { confirmAction } = await import('@/utils/confirmAction')
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.mocked(authApi.testConnection).mockResolvedValue({
      ok: true, status_code: 200, message: '连通成功',
    } as TestResult)
    vi.mocked(authApi.setDefault).mockResolvedValue({} as AuthSession)
    vi.mocked(aliasApi.patchAlias).mockResolvedValue(ALIASES[0])
    vi.mocked(aliasApi.deleteAlias).mockResolvedValue(undefined)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    // 拨测
    await w.get('[data-testid="face-probe-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    expect(authApi.testConnection).toHaveBeenCalledWith(101)
    expect(w.get('[data-testid="face-probe-result-fin-service.merchant-b"]').text())
      .toContain('连通成功')
    // 设默认
    await w.get('[data-testid="face-default-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    expect(authApi.setDefault).toHaveBeenCalledWith(101)
    // 编辑展示名
    await w.get('[data-testid="face-edit-fin-service.merchant-b"]').trigger('click')
    await w.get('[data-testid="alias-form-display"]').setValue('商户B')
    await w.get('[data-testid="alias-form-save"]').trigger('click')
    await flushPromises()
    expect(aliasApi.patchAlias).toHaveBeenCalledWith('fin-service.merchant-b', {
      refMode: 'username', refUsername: 'merchant-b', display: '商户B',
    })
    // 删除
    await w.get('[data-testid="face-del-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    expect(aliasApi.deleteAlias).toHaveBeenCalledWith('fin-service.merchant-b')
    w.unmount()
  })

  it('新增条目 → createAlias(服务锚 + 环境 + 引用)', async () => {
    vi.mocked(aliasApi.createAlias).mockResolvedValue(ALIASES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-alias-add"]').trigger('click')
    await w.get('[data-testid="alias-form-name"]').setValue('fin-service.merchant-c')
    await w.get('[data-testid="alias-form-refmode"]').setValue('username')
    await w.get('[data-testid="alias-form-refuser"]').setValue('merchant-c')
    await w.get('[data-testid="alias-form-display"]').setValue('商户C')
    await w.get('[data-testid="alias-form-save"]').trigger('click')
    await flushPromises()
    expect(aliasApi.createAlias).toHaveBeenCalledWith({
      aliasName: 'fin-service.merchant-c',
      kind: 'plate',
      baseService: 'fin-service',
      envId: 1,
      refMode: 'username',
      refUsername: 'merchant-c',
      display: '商户C',
    })
    w.unmount()
  })

  it('测试全槽位连通性 → 逐个 testConnection 并汇总', async () => {
    vi.mocked(authApi.testConnection).mockResolvedValue({
      ok: true, status_code: 200, message: 'ok',
    } as TestResult)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-test-all"]').trigger('click')
    await flushPromises()
    expect(authApi.testConnection).toHaveBeenCalledTimes(1)
    expect(w.get('[data-testid="cfg-test-all-result"]').text()).toContain('1/1 正常')
    w.unmount()
  })

  it('关闭:✕ 与遮罩均可收起', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-close"]').trigger('click')
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(false)
    // 收起卡片回到预览条 → 预览 chip 也能打开抽屉
    await w.get('[data-testid="svc-expand-fin-service"]').trigger('click')
    await w.get('[data-testid="mx-prev-fin-service-1"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(true)
    await w.get('[data-testid="cfg-backdrop"]').trigger('click')
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(false)
    w.unmount()
  })
})

// ══ 接入新实例 / 主档登记 ═══════════════════════════════════════
describe('ServiceAdmin — 接入与登记', () => {
  it('接入新实例:勾选已存在标签 → 直接打开配置抽屉(不登记)', async () => {
    const resolveSpy = vi.spyOn(envApi, 'resolveEnvironment')
    const w = await mountPage()
    await w.get('[data-testid="svc-access-global"]').trigger('click')
    await flushPromises()
    // reka Dialog teleport 到 body
    await bodyEl('[data-testid="access-form-service"]').setValue('wms-service')
    await bodyEl('[data-testid="access-tag-box"]').trigger('click')
    await flushPromises()
    await bodyEl('[data-testid="access-tag-opt-预发"]').trigger('change')
    await bodyEl('[data-testid="access-form-save"]').trigger('click')
    await flushPromises()
    expect(resolveSpy).not.toHaveBeenCalled()
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(true)
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('wms-service-预发')
    w.unmount()
  })

  it('标签即环境:新标签 → resolve 自动登记并打开抽屉', async () => {
    const created = { id: 3, name: 'UAT', description: '', lines: {},
      owner_id: null, is_default: false }
    vi.spyOn(envApi, 'resolveEnvironment').mockResolvedValue(created)
    vi.spyOn(envApi, 'listEnvironments')
      .mockResolvedValueOnce(ENVS)            // 挂载时:新标签尚不存在
      .mockResolvedValue([...ENVS, created])  // resolve 后刷新:标签已登记
    const w = await mountPage()
    await w.get('[data-testid="svc-access-global"]').trigger('click')
    await flushPromises()
    await bodyEl('[data-testid="access-form-service"]').setValue('wms-service')
    await bodyEl('[data-testid="access-tag-box"]').trigger('click')
    await bodyEl('[data-testid="access-tag-new"]').setValue('UAT')
    await bodyEl('[data-testid="access-tag-new"]').trigger('keyup.enter')
    await bodyEl('[data-testid="access-form-save"]').trigger('click')
    await flushPromises()
    expect(envApi.resolveEnvironment).toHaveBeenCalledWith('UAT')
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('wms-service-UAT')
    w.unmount()
  })

  it('多标签接入:resolve 后整组挂标签(putInstance + putInstanceTags)', async () => {
    const created = { id: 3, name: 'UAT', description: '', lines: {},
      owner_id: null, is_default: false }
    vi.spyOn(envApi, 'resolveEnvironment').mockResolvedValue(created)
    vi.spyOn(envApi, 'listEnvironments')
      .mockResolvedValueOnce(ENVS)
      .mockResolvedValue([...ENVS, created])
    vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    vi.spyOn(svcApi, 'putInstanceTags').mockResolvedValue({
      ...INSTANCES[0], envId: 3, envName: 'UAT', tags: ['预发', 'UAT'],
    })
    const w = await mountPage()
    await w.get('[data-testid="svc-access-global"]').trigger('click')
    await flushPromises()
    await bodyEl('[data-testid="access-form-service"]').setValue('wms-service')
    await bodyEl('[data-testid="access-tag-box"]').trigger('click')
    await bodyEl('[data-testid="access-tag-opt-预发"]').trigger('change')
    await bodyEl('[data-testid="access-tag-new"]').setValue('UAT')
    await bodyEl('[data-testid="access-tag-new"]').trigger('keyup.enter')
    await bodyEl('[data-testid="access-form-save"]').trigger('click')
    await flushPromises()
    expect(svcApi.putInstance).toHaveBeenCalledWith('wms', 2, {})
    expect(svcApi.putInstanceTags).toHaveBeenCalledWith('wms', 2, ['预发', 'UAT'])
    w.unmount()
  })

  it('从对账候选一键登记:预填服务名 → POST /services', async () => {
    vi.spyOn(svcApi, 'createService').mockResolvedValue({
      ...SERVICES[0], name: 'order-service', system: 'order',
    })
    const w = await mountPage()
    await w.get('[data-testid="recon-add-order-service"]').trigger('click')
    await flushPromises()
    expect((bodyEl('[data-testid="svc-form-name"]').element as HTMLInputElement).value)
      .toBe('order-service')
    await bodyEl('[data-testid="svc-form-system"]').setValue('order')
    await bodyEl('[data-testid="svc-form-save"]').trigger('click')
    await flushPromises()
    expect(svcApi.createService).toHaveBeenCalledWith(expect.objectContaining({
      name: 'order-service', system: 'order', kind: 'plate',
    }))
    w.unmount()
  })

  it('登记校验:缺系统名前置拦截', async () => {
    vi.spyOn(svcApi, 'createService')
    const w = await mountPage()
    await w.get('[data-testid="svc-new"]').trigger('click')
    await bodyEl('[data-testid="svc-form-name"]').setValue('new-svc')
    await bodyEl('[data-testid="svc-form-save"]').trigger('click')
    await flushPromises()
    expect(svcApi.createService).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('请输入系统名')
    w.unmount()
  })

  it('删除服务(卡片菜单):409 挂靠错误上屏', async () => {
    const { confirmAction } = await import('@/utils/confirmAction')
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.spyOn(svcApi, 'deleteService').mockRejectedValue(
      new Error('service_in_use: 该服务仍有部署地址或身份条目挂靠'))
    const w = await mountPage()
    await openSvcMenu(w, 'fin-service')
    await bodyEl('[data-testid="svc-del-fin-service"]').trigger('click')
    await flushPromises()
    expect(svcApi.deleteService).toHaveBeenCalledWith('fin-service')
    expect(w.get('[data-testid="dep-err"]').text()).toContain('service_in_use')
    w.unmount()
  })
})

// ══ 环境管理 ═══════════════════════════════════════════════════
describe('ServiceAdmin — 环境管理', () => {
  it('删除环境:两步确认 → DELETE 后退出聚焦', async () => {
    vi.spyOn(envApi, 'deleteEnvironment').mockResolvedValue(undefined)
    const w = await mountPage()
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    await flushPromises()
    await w.get('[data-testid="dep-env-del"]').trigger('click')
    expect(envApi.deleteEnvironment).not.toHaveBeenCalled()
    expect(w.text()).toContain('身份条目将一并删除')
    await w.get('[data-testid="dep-env-del-ok"]').trigger('click')
    await flushPromises()
    expect(envApi.deleteEnvironment).toHaveBeenCalledWith(1)
    expect(w.find('[data-testid="dep-current"]').exists()).toBe(false)
    w.unmount()
  })

  it('编辑环境:名称可改(环境降级为轻量标签)→ PUT 带 name', async () => {
    vi.spyOn(envApi, 'updateEnvironment').mockResolvedValue({
      ...ENVS[0], name: '测试二', description: '', lines: {},
    })
    const w = await mountPage()
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    await flushPromises()
    await w.get('[data-testid="dep-env-edit"]').trigger('click')
    await w.get('[data-testid="dep-env-name"]').setValue('测试二')
    await w.get('[data-testid="dep-env-save"]').trigger('click')
    await flushPromises()
    expect(envApi.updateEnvironment).toHaveBeenCalledWith(
      1, { name: '测试二', description: '', lines: {} })
    w.unmount()
  })

  it('环境表单取打开时快照:表单开着切聚焦,保存不误写其它环境(回归钉)', async () => {
    vi.spyOn(envApi, 'updateEnvironment').mockResolvedValue({
      ...ENVS[0], name: '测试二', description: '', lines: {},
    })
    const w = await mountPage()
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    await flushPromises()
    await w.get('[data-testid="dep-env-edit"]').trigger('click')
    // 表单打开期间切聚焦到 env 2 —— 旧实现保存取「保存时聚焦」会改名
    // env 2 并按 env 1 的行覆写其版本线;快照口径仍写 env 1
    await w.get('[data-testid="dep-env-select"]').setValue('2')
    await flushPromises()
    await w.get('[data-testid="dep-env-name"]').setValue('测试二')
    await w.get('[data-testid="dep-env-save"]').trigger('click')
    await flushPromises()
    expect(envApi.updateEnvironment).toHaveBeenCalledWith(
      1, { name: '测试二', description: '', lines: {} })
    w.unmount()
  })

  it('删除环境两步确认随聚焦复位:装配后切聚焦,确认钮撤下', async () => {
    vi.spyOn(envApi, 'deleteEnvironment').mockResolvedValue(undefined)
    const w = await mountPage()
    await w.get('[data-testid="dep-env-select"]').setValue('1')
    await flushPromises()
    await w.get('[data-testid="dep-env-del"]').trigger('click')
    expect(w.find('[data-testid="dep-env-del-ok"]').exists()).toBe(true)
    // 切聚焦 → armed 复位(确认的对象已不是装配时的环境)
    await w.get('[data-testid="dep-env-select"]').setValue('2')
    await flushPromises()
    expect(w.find('[data-testid="dep-env-del-ok"]').exists()).toBe(false)
    expect(envApi.deleteEnvironment).not.toHaveBeenCalled()
    w.unmount()
  })
})

// ══ 实例改标签 / 移除实例(环境降级交互补齐)════════════════════
describe('ServiceAdmin — 实例标签交互', () => {
  it('实例标签:双击标签框多选标签 → 整组提交;冲突 409 上屏', async () => {
    const moved = { system: 'fin', envId: 2, envName: '预发',
      groupId: 'g-fin-2', tags: ['预发'],
      loginUrl: 'http://fin/auth2', line: '2.0', note: '搬移后', updatedAt: null }
    vi.spyOn(svcApi, 'putInstanceTags').mockResolvedValue(moved)
    vi.spyOn(svcApi, 'putInstance').mockResolvedValue(moved)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    // 无独立「改标签」按钮:双击选框打开
    expect(w.find('[data-testid="cfg-move-env"]').exists()).toBe(false)
    await w.get('[data-testid="cfg-tag-box"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="cfg-tag-opt-预发"]').trigger('change')
    await flushPromises()
    expect(svcApi.putInstanceTags).toHaveBeenCalledWith(
      'fin', 1, ['测试', '预发'])
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('预发')
    // 搬移后表单坐标跟移:后续「保存配置变更」写**新** env(回归钉 ——
    // 旧实现 instForm 仍持 env 1,PUT 会重建刚删的旧标签行)
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(svcApi.putInstance).toHaveBeenCalledWith('fin', 2, {
      loginUrl: 'http://fin/auth2', line: '2.0', note: '搬移后',
    })
    expect(svcApi.putInstance).not.toHaveBeenCalledWith('fin', 1,
      expect.anything())
    w.unmount()

    // 目标标签被别的实例组占用:后端 409 → 抽屉错误条
    vi.spyOn(svcApi, 'putInstanceTags').mockRejectedValue(Object.assign(
      new Error('目标标签已属于该系统的其它实例'),
      { status: 409, code: 'instance_tag_conflict' }))
    const w2 = await mountPage()
    await openDrawer(w2, 'fin-service', 1)
    await w2.get('[data-testid="cfg-tag-box"]').trigger('click')
    await flushPromises()
    await w2.get('[data-testid="cfg-tag-opt-预发"]').trigger('change')
    await flushPromises()
    expect(w2.get('[data-testid="cfg-err"]').text()).toContain('目标标签已属于')
    w2.unmount()
  })

  it('移除实例:两步确认 → DELETE 实例行并关抽屉(防陈旧坐标重建)', async () => {
    vi.spyOn(svcApi, 'deleteInstance').mockResolvedValue(undefined)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-inst-del"]').trigger('click')
    expect(svcApi.deleteInstance).not.toHaveBeenCalled()
    await w.get('[data-testid="cfg-inst-del-ok"]').trigger('click')
    await flushPromises()
    expect(svcApi.deleteInstance).toHaveBeenCalledWith('fin', 1)
    // 抽屉主体已删 → 关闭(停留会让任一 upsert 保存钮静默重建该行)
    expect(w.find('[data-testid="cfg-drawer"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('FE-02 失败≠空态(读面降级三态)', () => {
  it('账户面失败 → 降级横幅 + 凭据 chip 显「读取失败」,不再误报 ✗ 凭据', async () => {
    vi.mocked(authApi.listAll).mockRejectedValue(new Error('auth down'))
    const w = await mountPage()
    expect(w.get('[data-testid="accounts-degraded"]').text()).toContain('账户面读取失败')
    await expand(w, 'fin-service')
    // merchant-b 条目在 env1:账户表空 + degraded → 不出「✗ 凭据」结论
    const ready = w.get('[data-testid="inst-ready-fin-service-1"]').text()
    expect(ready).toContain('凭据读取失败')
    expect(ready).not.toContain('✗ 凭据')
    w.unmount()
  })

  it('条目面失败 → 槽位列显「条目读取失败」,不再显示「未登记条目」', async () => {
    vi.mocked(aliasApi.listAliases).mockRejectedValue(new Error('alias down'))
    const w = await mountPage()
    await expand(w, 'fin-service')
    const slots = w.get('[data-testid="inst-slots-fin-service-1"]').text()
    expect(slots).toContain('条目读取失败')
    expect(slots).not.toContain('未登记条目')
    // review 收口(P2-7):计数 chip 同步降级 —— 不再与降级文案并显假「0 个」
    expect(slots).toContain('读取失败')
    expect(slots).not.toContain('0 个配置槽位')
    w.unmount()
  })
})

// ── 共享登录入口的保存前确认(页面稿 P03;维护动线收尾片 2,台账 §3.151)────
describe('ServiceAdmin — 共享登录入口的保存前确认', () => {
  it('登录口改了、同系统还有别的服务 → 先确认:标题 + 文案列出同系统全部服务;确认后才写', async () => {
    const confirm = vi.mocked(confirmAction).mockResolvedValue(true)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(confirm).toHaveBeenCalledTimes(1)
    const [message, title] = confirm.mock.calls[0] as unknown as [string, string]
    expect(title).toBe('修改共享登录入口')
    expect(message).toContain('fin × 测试')
    expect(message).toContain('2 个服务')
    expect(message).toContain('fin-service、fin-report-service')
    expect(put).toHaveBeenCalledWith('fin', 1, expect.objectContaining({ loginUrl: 'http://fin/auth2' }))
    w.unmount()
  })

  it('登录口没改(只改版本线 / 备注)→ 不问,直接保存', async () => {
    const confirm = vi.mocked(confirmAction).mockResolvedValue(true)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="inst-form-line"]').setValue('2.0')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(confirm).not.toHaveBeenCalled()
    expect(put).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('确认框点了取消 → 登录口不写、不提示成功', async () => {
    const confirm = vi.mocked(confirmAction).mockResolvedValue(false)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(put).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
    w.unmount()
  })

  it('系统只有一个服务 → 这份登录口没别人共用,不问', async () => {
    const confirm = vi.mocked(confirmAction).mockResolvedValue(true)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'wms-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://wms/auth')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(confirm).not.toHaveBeenCalled()
    expect(put).toHaveBeenCalledWith('wms', 1, expect.objectContaining({ loginUrl: 'http://wms/auth' }))
    w.unmount()
  })

  it('「保存实例配置」这一条路径同样先确认;取消则不写', async () => {
    const confirm = vi.mocked(confirmAction).mockResolvedValue(false)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="inst-form-save"]').trigger('click')
    await flushPromises()
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(put).not.toHaveBeenCalled()
    w.unmount()
  })
})

// ── 保存途中切换抽屉 / 标签搬移 / 单事务 / 共享范围(2026-12-29 外部评审 R1 / R7 / R10 / R2)────
function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}
/** 同组两枚标签(测试 / 预发)的 fin 实例:每个标签一行,配置共享 */
const FIN_TWO_TAGS: InstanceRow[] = [
  { system: 'fin', envId: 1, envName: '测试', groupId: 'g-fin-12',
    tags: ['测试', '预发'], loginUrl: 'http://fin/auth', line: '1.0', note: '联调用', updatedAt: null },
  { system: 'fin', envId: 2, envName: '预发', groupId: 'g-fin-12',
    tags: ['测试', '预发'], loginUrl: 'http://fin/auth', line: '1.0', note: '联调用', updatedAt: null },
]
describe('ServiceAdmin — 保存途中切换抽屉(R1)', () => {
  it('地址请求在途时切到别的抽屉:登录配置按点保存那一刻的对象与字段写,不读新抽屉的空字段;回包不改新抽屉', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-url-edit"]').trigger('click')
    await w.get('[data-testid="mx-url-fin-service-1"]').setValue('http://fin-dev-2')
    const jointReq = deferred<unknown>()
    const joint = vi.spyOn(svcApi, 'putServiceInstance')
      .mockImplementation(() => jointReq.promise as never)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const upd = vi.spyOn(depApi, 'updateDeployment')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    // 点保存那一刻就定了要写什么:一个请求(地址 + 实例配置),带着 fin 原来的登录配置
    expect(joint).toHaveBeenCalledTimes(1)
    expect(joint).toHaveBeenCalledWith('fin-service', {
      envId: 1, baseUrl: 'http://fin-dev-2', loginUrl: 'http://fin/auth', line: '1.0', note: '联调用',
    })
    // 在途:切到 wms 的抽屉(登录口为空)
    await openDrawer(w, 'wms-service', 1)
    expect((w.get('[data-testid="inst-form-url"]').element as HTMLInputElement).value).toBe('')
    jointReq.resolve({} as never)
    await flushPromises()
    // 回包之后没有再读新抽屉的表单去写旧坐标
    expect(put).not.toHaveBeenCalled()
    expect(upd).not.toHaveBeenCalled()
    expect(joint).toHaveBeenCalledTimes(1)
    // 新抽屉仍是 wms 的,表单没被回包动过
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('wms-service')
    expect((w.get('[data-testid="inst-form-url"]').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('「保存实例配置」在途时切抽屉:错误不落到新抽屉上', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const put = deferred<InstanceRow>()
    vi.spyOn(svcApi, 'putInstance').mockImplementation(() => put.promise)
    await w.get('[data-testid="inst-form-save"]').trigger('click')
    await flushPromises()
    await openDrawer(w, 'wms-service', 1)
    put.reject(new Error('fin 的保存失败'))
    await flushPromises()
    expect(w.get('[data-testid="cfg-drawer"]').text()).not.toContain('fin 的保存失败')
    w.unmount()
  })
})

describe('ServiceAdmin — 标签搬移后重建地址表单(R7)', () => {
  it('编辑测试环境地址后移除测试标签(组内还有预发):地址是预发自己的,旧草稿不写进预发', async () => {
    setupBase({
      instances: FIN_TWO_TAGS,
      deps: [
        { id: 11, baseService: 'fin-service', envId: 1, baseUrl: 'http://fin-dev' },
        { id: 12, baseService: 'fin-service', envId: 2, baseUrl: 'http://fin-pre' },
      ],
    })
    const moved = { ...FIN_TWO_TAGS[1], tags: ['预发'] }
    vi.spyOn(svcApi, 'putInstanceTags').mockResolvedValue(moved)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-url-edit"]').trigger('click')
    await w.get('[data-testid="mx-url-fin-service-1"]').setValue('http://fin-dev-edited')
    // 移除「测试」标签 → 抽屉跟到预发
    await w.get('[data-testid="cfg-tag-box"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="cfg-tag-opt-测试"]').trigger('change')
    await flushPromises()
    expect(svcApi.putInstanceTags).toHaveBeenCalledWith('fin', 1, ['预发'])
    const drawerText = w.get('[data-testid="cfg-drawer"]').text()
    expect(drawerText).toContain('http://fin-pre')
    expect(drawerText).not.toContain('http://fin-dev-edited')
    // 不再是编辑态:预发这一格没有地址输入框
    expect(w.find('[data-testid="mx-url-fin-service-2"]').exists()).toBe(false)
    // 保存配置变更:预发的地址不动,实例配置写到新坐标
    const upd = vi.spyOn(depApi, 'updateDeployment')
    const joint = vi.spyOn(svcApi, 'putServiceInstance')
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(moved)
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(upd).not.toHaveBeenCalled()
    expect(joint).not.toHaveBeenCalled()
    expect(put).toHaveBeenCalledWith('fin', 2, { loginUrl: 'http://fin/auth', line: '1.0', note: '联调用' })
    w.unmount()
  })

  it('改标签的请求在途时切到别的抽屉:回包不把抽屉拽回去', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const tags = deferred<InstanceRow>()
    vi.spyOn(svcApi, 'putInstanceTags').mockImplementation(() => tags.promise)
    await w.get('[data-testid="cfg-tag-box"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="cfg-tag-opt-预发"]').trigger('change')
    await flushPromises()
    await openDrawer(w, 'wms-service', 1)
    tags.resolve({ ...INSTANCES[0], envId: 2, envName: '预发', tags: ['预发'] })
    await flushPromises()
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('wms-service')
    w.unmount()
  })
})

describe('ServiceAdmin — 地址 + 登录口一笔事务(R10)', () => {
  it('一起改 → 走联合写入接口(一个请求);登录口非法被拒时地址也没有单独发出去', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-url-edit"]').trigger('click')
    await w.get('[data-testid="mx-url-fin-service-1"]').setValue('http://fin-dev-2')
    await w.get('[data-testid="inst-form-url"]').setValue('ftp://bad')
    vi.mocked(confirmAction).mockResolvedValue(true)      // 同系统两个服务:确认放行
    const joint = vi.spyOn(svcApi, 'putServiceInstance').mockRejectedValue(Object.assign(
      new Error('登录口地址必须以 http:// 或 https:// 开头'), { status: 422, code: 'login_url_invalid' }))
    const upd = vi.spyOn(depApi, 'updateDeployment').mockResolvedValue(undefined as never)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(joint).toHaveBeenCalledTimes(1)
    expect(joint).toHaveBeenCalledWith('fin-service', {
      envId: 1, baseUrl: 'http://fin-dev-2', loginUrl: 'ftp://bad', line: '1.0', note: '联调用',
    })
    expect(upd).not.toHaveBeenCalled()
    expect(put).not.toHaveBeenCalled()
    expect(w.get('[data-testid="cfg-err"]').text()).toContain('登录口地址')
    expect(toast.success).not.toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('只改地址(登录口原样带过去)→ 同样一笔', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    // 地址编辑 + 保存:登录口原样带过去(同一笔事务里不改它)
    await w.get('[data-testid="cfg-url-edit"]').trigger('click')
    await w.get('[data-testid="mx-url-fin-service-1"]').setValue('http://fin-dev-2')
    const joint = vi.spyOn(svcApi, 'putServiceInstance').mockResolvedValue({} as never)
    const upd = vi.spyOn(depApi, 'updateDeployment')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(joint).toHaveBeenCalledWith('fin-service', {
      envId: 1, baseUrl: 'http://fin-dev-2', loginUrl: 'http://fin/auth', line: '1.0', note: '联调用',
    })
    expect(upd).not.toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('地址没改(只看模式)→ 仍走实例端点,不动地址', async () => {
    const w2 = await mountPage()
    await openDrawer(w2, 'fin-service', 1)
    const joint2 = vi.spyOn(svcApi, 'putServiceInstance').mockResolvedValue({} as never)
    const put2 = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    await w2.get('[data-testid="inst-form-line"]').setValue('2.0')
    await w2.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(joint2).not.toHaveBeenCalled()
    expect(put2).toHaveBeenCalledWith('fin', 1, expect.objectContaining({ line: '2.0' }))
    w2.unmount()
  })
})

describe('ServiceAdmin — 共享范围:同组多标签也要问(R2)', () => {
  it('系统只有一个服务、但实例组有两枚标签(测试 / 预发):改登录口先确认,文案列全标签;取消不写', async () => {
    setupBase({
      instances: FIN_TWO_TAGS.map((r) => ({ ...r, system: 'wms', groupId: 'g-wms', loginUrl: 'http://wms/auth' })),
    })
    const confirm = vi.mocked(confirmAction).mockResolvedValue(false)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(INSTANCES[0])
    const w = await mountPage()
    await openDrawer(w, 'wms-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://wms/auth2')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    expect(confirm).toHaveBeenCalledTimes(1)
    const [message, title] = confirm.mock.calls[0] as unknown as [string, string]
    expect(title).toBe('修改共享登录入口')
    expect(message).toContain('wms × 测试')
    expect(message).toContain('2 个标签')
    expect(message).toContain('测试')
    expect(message).toContain('预发')
    expect(put).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalledWith('配置已保存')
    w.unmount()
  })

  it('两层都共享(同组两枚标签 + 同系统两个服务):标签与服务都列全;确认后才写', async () => {
    setupBase({ instances: FIN_TWO_TAGS })
    const confirm = vi.mocked(confirmAction).mockResolvedValue(true)
    const put = vi.spyOn(svcApi, 'putInstance').mockResolvedValue(FIN_TWO_TAGS[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="inst-form-url"]').setValue('http://fin/auth2')
    await w.get('[data-testid="cfg-save"]').trigger('click')
    await flushPromises()
    const [message] = confirm.mock.calls[0] as unknown as [string, string]
    expect(message).toContain('2 个标签')
    expect(message).toContain('测试 / 预发')
    expect(message).toContain('2 个服务')
    expect(message).toContain('fin-service、fin-report-service')
    expect(put).toHaveBeenCalledWith('fin', 1, expect.objectContaining({ loginUrl: 'http://fin/auth2' }))
    w.unmount()
  })
})

// ── 调用身份卡的场景引用(页面稿 P03「引用数 / 可见依赖」;台账 §3.151)────
describe('ServiceAdmin — 调用身份卡的场景引用', () => {
  /** 条目列表带计数:计数 > 0 / = 0 / 没算(null)三种形态各一个条目 */
  function withCounts() {
    const extra: ServiceAliasRow[] = [
      { ...ALIASES[0], aliasName: 'fin-service.zero', slot: 'fin-service.zero',
        refMode: 'default', refUsername: null, scenarioRefCount: 0 },
      { ...ALIASES[0], aliasName: 'fin-service.na', slot: 'fin-service.na',
        refMode: 'default', refUsername: null, scenarioRefCount: null },
    ]
    const all = [{ ...ALIASES[0], scenarioRefCount: 2 }, ...extra, ALIASES[1]]
    vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
      base?: string; q?: string; page?: number; page_size?: number
    }) => {
      const base = params?.base
      const items = base ? all.filter((a) => a.baseService === base) : all
      return Promise.resolve({
        items: params?.page_size === 1 ? [] : items,
        total: items.length, page: params?.page ?? 1, pageSize: params?.page_size ?? 100,
      })
    })
  }
  const bodyText = (sel: string): string =>
    document.body.querySelector(sel)?.textContent ?? ''

  it('计数来自条目列表:> 0 出可点 chip;0 显示「未被引用」;没算显示 —', async () => {
    withCounts()
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    expect(w.get('[data-testid="face-refs-fin-service.merchant-b"]').text()).toBe('2 场景')
    const zero = w.get('[data-testid="face-card-fin-service.zero"]')
    expect(zero.text()).toContain('未被引用')
    expect(zero.find('[data-testid="face-refs-fin-service.zero"]').exists()).toBe(false)
    const na = w.get('[data-testid="face-card-fin-service.na"]')
    expect(na.text()).not.toContain('未被引用')
    expect(na.find('[data-testid="face-refs-fin-service.na"]').exists()).toBe(false)
    w.unmount()
  })

  it('点开 → 取这个条目的反查端点 → 侧板列出条目自己的引用规则与引用它的场景;读不到的只计数', async () => {
    withCounts()
    vi.mocked(aliasApi.getAliasReferences).mockResolvedValue({
      identityRefs: [{ aliasName: 'fin-service.merchant-b', baseService: 'fin-service',
        envId: 1, refMode: 'username', refUsername: 'merchant-b' }],
      scenarioRefs: {
        visible: [{ scenarioId: 'sc-pay', name: '支付对账', kinds: ['template'], ownerId: 7 }],
        hidden_count: 1,
      },
    })
    const w = await mountPageWithRouter()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="face-refs-fin-service.merchant-b"]').trigger('click')
    await vi.waitFor(() => expect(bodyText('[data-testid="refs-sheet"]')).toContain('支付对账'))
    expect(aliasApi.getAliasReferences).toHaveBeenCalledWith('fin-service.merchant-b')
    expect(bodyText('[data-testid="refs-sheet"]')).toContain('被引用 · fin-service.merchant-b')
    expect(bodyText('[data-testid="refs-sheet"]')).toContain('ref merchant-b')
    expect(bodyText('[data-testid="refs-hidden-count"]')).toContain('1 条不可见')
    w.unmount()
  })

  it('反查失败:报错,侧板不出「无场景引用」(失败 ≠ 没有引用)', async () => {
    withCounts()
    vi.mocked(aliasApi.getAliasReferences).mockRejectedValue(new Error('boom'))
    const w = await mountPageWithRouter()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="face-refs-fin-service.merchant-b"]').trigger('click')
    // 页面里别的面(字段面等)也可能报错:只看有没有一条是这次反查的
    await vi.waitFor(() => expect(
      vi.mocked(toast.error).mock.calls.some((c) => String(c[0]).includes('反查失败')),
    ).toBe(true))
    // 等加载态过去再断言:失败后侧板是空的,不能渲染成「无」
    await vi.waitFor(() => expect(bodyText('[data-testid="refs-sheet"]')).not.toContain('扫描引用中'))
    const sheet = bodyText('[data-testid="refs-sheet"]')
    expect(sheet).not.toContain('无身份条目装载')
    expect(sheet).not.toContain('无可见场景引用')
    w.unmount()
  })
})

describe('「刷新」连条目一起重拉(2026-12-29 外部评审「换绑后旧账户缓存」)', () => {
  it('条目缓存是模块级单源:别处改过的条目,手点刷新要重拉(此前 done 短路、一直是旧的)', async () => {
    const w = await mountPage()
    const perBase = () => vi.mocked(aliasApi.listAliases).mock.calls
      .filter((c) => c[0]?.base).length
    const before = perBase()
    expect(before).toBeGreaterThan(0)
    await w.get('[data-testid="sync-refresh"]').trigger('click')
    await flushPromises()
    // 同一批服务各再取一次(不带 base 的那几次是卡头的条目总数,不在此列)
    expect(perBase()).toBe(before * 2)
    w.unmount()
  })
})

describe('跨标签装载的拨测提示(2026-12-29 外部评审「跨标签拨测提示」)', () => {
  const PROBE_OK = { ok: true, status_code: 200, message: 'ok' } as never

  it('条目登记在「测试」、账户只在「预发」:装载坐标写账户所在的标签;拨测行文与全槽位汇总点明打的是那一格', async () => {
    vi.mocked(authApi.listAll).mockResolvedValue([{ ...ACCOUNTS[0], envId: 2 }])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const card = w.get('[data-testid="face-card-fin-service.merchant-b"]')
    expect(card.text()).toContain('fin × 预发')
    expect(card.get('[data-testid="face-cross-tag-fin-service.merchant-b"]').text())
      .toContain('跨标签 · 账户在「预发」')
    // 登录口一栏的提示说清拨测用的是哪一格
    expect(w.get('[data-testid="cfg-drawer"]').text()).toContain('账户所在标签')
    vi.spyOn(authApi, 'testConnection').mockResolvedValue(PROBE_OK)
    await w.get('[data-testid="face-probe-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="face-probe-result-fin-service.merchant-b"]').text())
      .toContain('账户在「预发」,拨测用的是那一格的登录口')
    await w.get('[data-testid="cfg-test-all"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="cfg-test-all-result"]').text())
      .toContain('1/1 正常 · 1 个账户在别的标签')
    w.unmount()
  })

  it('同标签装载:坐标照旧、不出跨标签标记,全槽位汇总不加那一句', async () => {
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const card = w.get('[data-testid="face-card-fin-service.merchant-b"]')
    expect(card.text()).toContain('fin × 测试')
    expect(card.find('[data-testid="face-cross-tag-fin-service.merchant-b"]').exists()).toBe(false)
    vi.spyOn(authApi, 'testConnection').mockResolvedValue(PROBE_OK)
    await w.get('[data-testid="face-probe-fin-service.merchant-b"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="face-probe-cross-tag-fin-service.merchant-b"]').exists()).toBe(false)
    await w.get('[data-testid="cfg-test-all"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="cfg-test-all-result"]').text()).toBe('1/1 正常')
    w.unmount()
  })
})

describe('改造计划 S04 三项补差(2026-12-29;台账 §3.193)', () => {
  const PROBE_OK = { ok: true, status_code: 200, message: 'ok' } as never
  const PROBE_401 = { ok: false, status_code: 401, message: '401 Unauthorized' } as never
  const chipOf = (w: Awaited<ReturnType<typeof mountPage>>, alias: string) =>
    w.get(`[data-testid="face-probe-chip-${alias}"]`)

  it('R4 · 装载与拨测分开:有账户只说明「已装载」;拨测失败后头上不再是「鉴权有效」,通过才是', async () => {
    // 同一标签下再放一条没账户的身份(viewer),缺账户的结论照旧
    const viewer: ServiceAliasRow = { ...ALIASES[0], aliasName: 'fin-service.viewer',
      slot: 'fin-service.viewer', refUsername: 'viewer', display: '' }
    vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
      base?: string; q?: string; page?: number; page_size?: number
    }) => {
      const items = params?.base
        ? [ALIASES[0], viewer].filter((a) => a.baseService === params.base) : [ALIASES[0], viewer]
      return Promise.resolve({
        items: params?.page_size === 1 ? [] : items, total: items.length,
        page: params?.page ?? 1, pageSize: params?.page_size ?? 100,
      })
    })
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const alias = 'fin-service.merchant-b'
    const card = w.get(`[data-testid="face-card-${alias}"]`)
    expect(chipOf(w, alias).text()).toContain('已装载')
    expect(card.text()).not.toContain('鉴权有效')
    // 评审复现:账户所在那一格的登录口 401 —— 失败消息与头部结论要一致
    vi.spyOn(authApi, 'testConnection').mockResolvedValue(PROBE_401)
    await w.get(`[data-testid="face-probe-${alias}"]`).trigger('click')
    await flushPromises()
    expect(w.get(`[data-testid="face-probe-result-${alias}"]`).text()).toContain('401')
    expect(chipOf(w, alias).text()).toContain('鉴权失败')
    expect(chipOf(w, alias).classes()).toContain('danger')
    expect(chipOf(w, alias).classes()).not.toContain('ok')
    expect(card.text()).not.toContain('鉴权有效')
    // 缺账户的条目照旧说「缺账户」
    expect(chipOf(w, 'fin-service.viewer').text()).toContain('缺账户')
    w.unmount()
  })

  it('R4 · 拨测通过才说「鉴权有效」;条目的账户引用变了(编辑 / 换默认账户)→ 结论作废,回到「已装载」', async () => {
    const { confirmAction } = await import('@/utils/confirmAction')
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.spyOn(authApi, 'testConnection').mockResolvedValue(PROBE_OK)
    vi.mocked(authApi.setDefault).mockResolvedValue({} as AuthSession)
    vi.mocked(aliasApi.patchAlias).mockResolvedValue(ALIASES[0])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    const alias = 'fin-service.merchant-b'
    await w.get(`[data-testid="face-probe-${alias}"]`).trigger('click')
    await flushPromises()
    expect(chipOf(w, alias).text()).toContain('鉴权有效')
    expect(chipOf(w, alias).classes()).toContain('ok')
    // 编辑条目(ref 可能改了)→ 上一轮结论不再成立
    await w.get(`[data-testid="face-edit-${alias}"]`).trigger('click')
    await w.get('[data-testid="alias-form-display"]').setValue('商户B')
    await w.get('[data-testid="alias-form-save"]').trigger('click')
    await flushPromises()
    expect(chipOf(w, alias).text()).toContain('已装载')
    expect(chipOf(w, alias).text()).not.toContain('鉴权有效')
    // 换默认账户同理
    await w.get(`[data-testid="face-probe-${alias}"]`).trigger('click')
    await flushPromises()
    expect(chipOf(w, alias).text()).toContain('鉴权有效')
    await w.get(`[data-testid="face-default-${alias}"]`).trigger('click')
    await flushPromises()
    expect(chipOf(w, alias).text()).toContain('已装载')
    w.unmount()
  })

  it('R5 · 全槽位汇总的分母是抽屉里全部身份条目:一条缺账户、一条成功 →「1/2 正常 · 缺账户 1」,不提示全部正常', async () => {
    // 同一标签下两条身份:merchant-b 有账户 101,viewer 没有账户
    const viewer: ServiceAliasRow = { ...ALIASES[0], aliasName: 'fin-service.viewer',
      slot: 'fin-service.viewer', refUsername: 'viewer', display: '' }
    vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
      base?: string; q?: string; page?: number; page_size?: number
    }) => {
      const items = params?.base
        ? [ALIASES[0], viewer].filter((a) => a.baseService === params.base) : [ALIASES[0], viewer]
      return Promise.resolve({
        items: params?.page_size === 1 ? [] : items, total: items.length,
        page: params?.page ?? 1, pageSize: params?.page_size ?? 100,
      })
    })
    vi.spyOn(authApi, 'testConnection').mockResolvedValue(PROBE_OK)
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    expect(w.findAll('[data-testid^="face-card-"]').length).toBe(2)
    await w.get('[data-testid="cfg-test-all"]').trigger('click')
    await flushPromises()
    // 缺账户的不拨;分母是 2
    expect(authApi.testConnection).toHaveBeenCalledTimes(1)
    expect(w.get('[data-testid="cfg-test-all-result"]').text()).toBe('1/2 正常 · 缺账户 1')
    expect(w.get('[data-testid="cfg-test-all-result"]').classes()).not.toContain('ok')
    expect(toast.success).not.toHaveBeenCalledWith(expect.stringContaining('全部'))
    expect(toast.warning).toHaveBeenCalledWith('1 个槽位鉴权未通过(其中 1 个缺账户)')
    w.unmount()
  })

  it('R5 · 全部缺账户:仍给结论「0/2 正常 · 缺账户 2」,不是一句 toast 了事', async () => {
    const viewer: ServiceAliasRow = { ...ALIASES[0], aliasName: 'fin-service.viewer',
      slot: 'fin-service.viewer', refUsername: 'viewer', display: '' }
    vi.mocked(aliasApi.listAliases).mockImplementation((params?: {
      base?: string; q?: string; page?: number; page_size?: number
    }) => {
      const items = params?.base
        ? [ALIASES[0], viewer].filter((a) => a.baseService === params.base) : [ALIASES[0], viewer]
      return Promise.resolve({
        items: params?.page_size === 1 ? [] : items, total: items.length,
        page: params?.page ?? 1, pageSize: params?.page_size ?? 100,
      })
    })
    vi.mocked(authApi.listAll).mockResolvedValue([])
    const w = await mountPage()
    await openDrawer(w, 'fin-service', 1)
    await w.get('[data-testid="cfg-test-all"]').trigger('click')
    await flushPromises()
    expect(authApi.testConnection).not.toHaveBeenCalled()
    expect(w.get('[data-testid="cfg-test-all-result"]').text()).toBe('0/2 正常 · 缺账户 2')
    expect(toast.warning).toHaveBeenCalledWith('2 个槽位缺账户,没有可拨测的账户')
    w.unmount()
  })
})
