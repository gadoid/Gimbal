/**
 * 工作台补登的功能页卡 —— 服务画像 / 凭证管理 / 变更适配 / 执行器,
 * 以及三张能力门卡(服务注册 / 默认值 = ops.write;用户管理 = users.manage)。
 * 钉住 §7 的三条契约:
 * - 每张卡复用完整页的取数与判定谓词,不另开口子、不另算一套计数;
 * - 能力门卡对无能力者完全不出现;
 * - 取数失败只落本卡空态,网格其余部分照常在。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import WorkbenchView from '@/views/WorkbenchView.vue'
import { workbenchRegistry } from '@/components/workbench/registry'
import { useAuthStore } from '@/stores/auth'
import { resetUserPreferencesForTest } from '@/composables/useUserPreferences'
import * as composerApi from '@/api/scenario-composer'
import * as adaptationsApi from '@/api/adaptations'
import * as authSessionsApi from '@/api/auth_sessions'
import * as catalogServices from '@/utils/catalog-services'

// 同 workbench.assembly:本文件同挂满板 WorkbenchView,CI 慢机实证
// (f25aacc8)同类超时面 —— 预热消主因,整测档位同步拉开防再红。
vi.setConfig({ testTimeout: 15000 })

vi.mock('@/api/constants', () => ({ list: vi.fn().mockResolvedValue([]) }))
vi.mock('@/api/executions', () => ({
  listExecutions: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}))
vi.mock('@/api/activity', () => ({ getActivity: vi.fn().mockResolvedValue({
  events: [], sources: { executions: true, scenarios: true, adaptations: true },
}) }))
// 卡头深链解析公共项目 / 默认私有空间(运行时数据):同样不能打真网络
vi.mock('@/api/projects', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/projects')>(),
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects'),
  publicProjectModuleUrl: vi.fn().mockResolvedValue('/projects'),
}))
vi.mock('@/api/scenario-composer', () => ({ listScenarios: vi.fn() }))
vi.mock('@/api/suites', () => ({
  listSuites: vi.fn().mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 8 }),
}))
vi.mock('@/api/notifications', () => ({
  list: vi.fn().mockResolvedValue(
    { items: [], unread: 0, total: 0, page: 1, pageSize: 8 }),
}))
vi.mock('@/api/adaptations', () => ({
  listBatches: vi.fn().mockResolvedValue([]),
  errMsg: (_e: unknown, d: string) => d,
}))
vi.mock('@/api/auth_sessions', () => ({ list: vi.fn().mockResolvedValue([]), listAll: vi.fn().mockResolvedValue([]) }))
vi.mock('@/api/service-aliases', () => ({ listAliases: vi.fn().mockResolvedValue([]), listAllAliases: vi.fn().mockResolvedValue([]) }))
vi.mock('@/api/carry', () => ({ getDefaults: vi.fn().mockResolvedValue({}) }))
vi.mock('@/api/users', () => ({ list: vi.fn().mockResolvedValue([]), listAll: vi.fn().mockResolvedValue([]) }))
// 工作台布局已改走服务端偏好(user_prefs)+ 本地镜像:不桩掉 pull 就会去摸
// 真 axios,用例一路等到超时。
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('@/utils/catalog-services', () => ({
  loadCatalogServiceRows: vi.fn().mockResolvedValue([]),
  loadCatalogEntries: vi.fn().mockResolvedValue([]),
}))

/** authz W8:能力注入。superAdmin = 表 A 全能力;false = 普通用户(无能力)。 */
function setAuth(isAdmin: boolean): void {
  const auth = useAuthStore()
  auth.currentUser = {
    id: 1, username: 'alice', display_name: 'A',
    role: isAdmin ? 'super_admin' : 'user',
  } as never
  auth.capabilities = isAdmin
    ? ['users.manage', 'ops.write', 'alias.write'] : []
}

function mountPage() {
  return mount(WorkbenchView, {
    global: {
      plugins: [getActivePinia()!],
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
    attachTo: document.body,
  })
}

/** 等某张卡的异步组件落地 */
async function waitCard(w: ReturnType<typeof mountPage>, id: string) {
  await vi.waitFor(() => {
    expect(w.find(`[data-testid="wb-card-${id}"]`).exists()).toBe(true)
  }, { timeout: 5000 })
}

const scen = (id: string, schemeCount: number, visibility = 'private') => ({
  meta: { scenarioId: id, name: `场景 ${id}`, module: '订单', priority: 1, author: 'A', owner: 'A', tags: [], system: [], updateTime: '2026-09-19T10:00:00Z' },
  steps: [], config: { vars: {} }, tags: [], starred: false, visibility, schemeCount,
}) as never

beforeEach(async () => {
  setActivePinia(createPinia())
  // 预热注册表全部异步卡 loader:冷 fork 下动态 import 偶发超 waitCard
  // 5s 窗(f25aacc8 CI 在 assembly 面实测引爆,本文件同挂 WorkbenchView
  // 同类隐患)—— 同 fork 模块缓存命中后挂载即时(与 WorkbenchView
  // .test.ts 同法)。
  await Promise.all(workbenchRegistry.map((d) => d.component()))
  localStorage.clear()
  // 布局偏好实例是模块作用域单例:不清零会带着上一条用例的 order 进来
  resetUserPreferencesForTest()
  vi.clearAllMocks()
  setAuth(false)
  vi.mocked(composerApi.listScenarios).mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 } as never)
  vi.mocked(adaptationsApi.listBatches).mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 200 } as never)
  vi.mocked(authSessionsApi.list).mockResolvedValue([] as never)
  vi.mocked(catalogServices.loadCatalogServiceRows).mockResolvedValue([])
})

afterEach(() => { document.body.innerHTML = '' })

describe('功能页卡登记(§7 第 2 条:registry 集中注册)', () => {
  it('普通用户:公共卡进网格(含新增的场景集×2/通知),三张能力门卡完全不出现', async () => {
    const w = mountPage()
    await waitCard(w, 'services')
    for (const id of ['services', 'auths', 'adaptations', 'runner',
                      'suites', 'public-suites', 'notifications']) {
      expect(w.find(`[data-testid="wb-slot-${id}"]`).exists()).toBe(true)
    }
    for (const id of ['service-aliases', 'carry', 'users']) {
      expect(w.find(`[data-testid="wb-slot-${id}"]`).exists()).toBe(false)
    }
    w.unmount()
  })

  it('超级管理员:三张能力门卡进网格', async () => {
    setAuth(true)
    const w = mountPage()
    await waitCard(w, 'users')
    for (const id of ['service-aliases', 'carry', 'users']) {
      expect(w.find(`[data-testid="wb-slot-${id}"]`).exists()).toBe(true)
    }
    w.unmount()
  })
})

describe('服务画像卡', () => {
  it('计数与行都来自 loadCatalogServiceRows,行深链到服务画像', async () => {
    vi.mocked(catalogServices.loadCatalogServiceRows).mockResolvedValue([
      { name: 'fin', system: '财务', endpointCount: 12 },
      { name: 'ord', system: '交易', endpointCount: 3 },
    ])
    const w = mountPage()
    await waitCard(w, 'services')
    const card = w.find('[data-testid="wb-card-services"]')
    expect(card.find('.chead-count').text()).toBe('2')
    expect(card.find('[data-testid="wb-svc-row-fin"]').text()).toContain('12 端点')
    expect(card.find('[data-testid="wb-svc-row-fin"]').attributes('href')).toBe('/services/fin')
    w.unmount()
  })

  it('plate 不可达只落本卡空态,其余卡照常渲染', async () => {
    vi.mocked(catalogServices.loadCatalogServiceRows).mockRejectedValue(new Error('plate down'))
    const w = mountPage()
    await waitCard(w, 'auths')
    const card = w.find('[data-testid="wb-card-services"]')
    expect(card.find('.card-empty').text()).toContain('Plate 目录不可达')
    expect(w.find('[data-testid="wb-slot-services"]').exists()).toBe(true)
    expect(w.find('[data-testid="wb-slot-services-error"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('凭证管理卡', () => {
  it('未被引用 = identityRefCount 与 scenarioRefCount 都空', async () => {
    // registry:账户实体,行键 = username@system
    const AUTHS = [
      { id: 1, system: 'fin', envId: 1, token_type: 'Bearer', loginUrl: 'u',
        username: 'codfish', updated_at: '', identityRefCount: 0, scenarioRefCount: 0 },
      { id: 2, system: 'fin', envId: 1, token_type: 'Basic', loginUrl: 'u',
        username: 'svc-bot', updated_at: '', identityRefCount: 0, scenarioRefCount: 2 },
    ]
    vi.mocked(authSessionsApi.list).mockResolvedValue({
      items: AUTHS, total: 2, page: 1, pageSize: 200,
    } as never)
    vi.mocked(authSessionsApi.listAll).mockResolvedValue(AUTHS as never)
    const w = mountPage()
    await waitCard(w, 'auths')
    const card = w.find('[data-testid="wb-card-auths"]')
    expect(card.find('.chead-count').text()).toBe('2')
    expect(card.find('[data-testid="wb-ar-row-codfish"]').text()).toContain('未被引用')
    expect(card.find('[data-testid="wb-ar-row-svc-bot"]').text()).toContain('2 处引用')
    w.unmount()
  })
})

describe('变更适配卡', () => {
  it('member 只发 listBatches("mine") —— A-6 后卡上无 admin 目录面', async () => {
    const w = mountPage()
    await waitCard(w, 'adaptations')
    expect(adaptationsApi.listBatches).toHaveBeenCalledWith({ scope: 'mine' })
    w.unmount()
  })

  it('批次行走 BATCH_LABEL 文案并深链批次详情', async () => {
    vi.mocked(adaptationsApi.listBatches).mockResolvedValue({ items: [{
      batchId: 'b1', endpointId: 'fin.pay.create', fromVersion: 'v1', toVersion: 'v2',
      status: 'open', operatorId: 1, createdAt: '2026-09-19T10:00:00Z', opCounts: { api: 2 },
    }], total: 1, page: 1, pageSize: 50 } as never)
    setAuth(true)
    const w = mountPage()
    await waitCard(w, 'adaptations')
    const row = w.find('[data-testid="wb-ad-row-b1"]')
    expect(row.text()).toContain('待处理')
    expect(row.text()).toContain('v1→v2')
    expect(row.attributes('href')).toBe('/adaptations/batches/b1')
    w.unmount()
  })
})

describe('执行器卡', () => {
  it('可执行 = scope=mine 返回集中有方案的(含自己的已发布);缺方案进行里', async () => {
    vi.mocked(composerApi.listScenarios).mockResolvedValue({
      items: [scen('p1', 0), scen('p2', 2), scen('pub', 1, 'public')],
      total: 3, page: 1, pageSize: 100,
    } as never)
    const w = mountPage()
    await waitCard(w, 'runner')
    const card = w.find('[data-testid="wb-card-runner"]')
    // 卡片自带 scope=mine 查询(§5.1 口径):mock 返回集即「自己创建的
    // 全部」——p2 与 pub(owner 可跑自己的已发布)都算可执行;p1 缺方案
    expect(card.find('.chead-count').text()).toBe('2 可跑')
    expect(card.find('[data-testid="wb-rn-row-p1"]').exists()).toBe(true)
    expect(card.find('[data-testid="wb-rn-row-p2"]').exists()).toBe(false)
    expect(card.find('[data-testid="wb-rn-row-p1"]').attributes('href'))
      .toBe('/scenarios/p1/schemes')
    expect(composerApi.listScenarios).toHaveBeenCalledWith(
      expect.objectContaining({ scope: 'mine' }))
    w.unmount()
  })
})
