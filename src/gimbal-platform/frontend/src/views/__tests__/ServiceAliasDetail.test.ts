/**
 * ServiceAliasDetail.vue — 键详情/服务子页(registry 重构 P2-B.1 条目化):
 *   - 服务模式(param=服务名,主档 ∪ 目录):概览 + 身份条目 tab(服务端
 *     分页 + 行内搜索;登记带 环境/ref 维度)+ 说明(主档 description 门面)
 *     + 字段默认值(canManage);
 *   - 条目模式(param=条目名):概览(条目信息含 账户装载 行)+ 地址就绪
 *     矩阵(API 地址 + 实例登录口/版本线)+ 账户装载 tab(凭证管理反查
 *     深链 ?tab=credential);返回按钮按能力分流。
 * jsdom:reka TabsTrigger 打不开 → 直改 vm.activeTab;DropdownMenu 不涉及。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import ServiceAliasDetail from '@/views/ServiceAliasDetail.vue'
import * as aliasApi from '@/api/service-aliases'
import * as envApi from '@/api/environments'
import * as depApi from '@/api/deployments'
import * as metaApi from '@/api/service-meta'
import * as servicesApi from '@/api/services'
import * as catalog from '@/utils/catalog-services'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))
vi.mock('@/components/carry/ServiceBindingEditor.vue', () => ({
  default: { name: 'ServiceBindingEditor', template: '<div data-testid="binding-editor" />' },
}))

const ENVS = [
  { id: 1, name: '测试', description: '', lines: {}, owner_id: null, is_default: true },
]
/** 主档:fin-service 受管(fin 系统)/ jira 第三方(jira 系统)。 */
const SVC_ROWS: servicesApi.ServiceRow[] = [
  { name: 'fin-service', system: 'fin', kind: 'plate', abbr: '', description: '',
    inCatalog: true, createdAt: '', updatedAt: '' },
  { name: 'jira', system: 'jira', kind: 'external', abbr: '', description: '',
    inCatalog: false, createdAt: '', updatedAt: '' },
]
const ALIAS_ROWS: aliasApi.ServiceAliasRow[] = [
  { aliasName: 'fin-service-uat', baseService: 'fin-service', kind: 'plate',
    slot: 'uat-slot', envId: 1, refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
]
/** listAliases 按服务端语义:base 精确 + q 子串 + 分页(身份条目注册表)。 */
const FACES: aliasApi.ServiceAliasRow[] = [
  { aliasName: 'fin-service', baseService: 'fin-service', kind: 'plate',
    slot: null, envId: 1, refMode: 'default', refUsername: null,
    display: '', createdAt: '', updatedAt: '' },
  { aliasName: 'fin-service-uat', baseService: 'fin-service', kind: 'plate',
    slot: 'uat-slot', envId: 1, refMode: 'username', refUsername: 'bot',
    display: 'uat-slot', createdAt: '', updatedAt: '' },
]

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(aliasApi, 'listAllAliases').mockResolvedValue(ALIAS_ROWS)
  vi.spyOn(aliasApi, 'listAliases').mockImplementation(async (args) => {
    let items = args?.base
      ? FACES.filter((a) => a.baseService === args.base) : [...FACES]
    if (args?.q) {
      const q = args.q.toLowerCase()
      items = items.filter((a) => a.aliasName.toLowerCase().includes(q)
        || (a.slot ?? '').toLowerCase().includes(q))
    }
    const page = args?.page ?? 1
    const size = args?.page_size ?? 100
    return {
      items: items.slice((page - 1) * size, page * size),
      total: items.length, page, pageSize: size,
    }
  })
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue(ENVS)
  vi.spyOn(depApi, 'listDeployments').mockResolvedValue([])
  vi.spyOn(servicesApi, 'listServices').mockResolvedValue({
    services: SVC_ROWS, unregistered: [], plateReachable: true,
  })
  vi.spyOn(servicesApi, 'listInstances').mockResolvedValue([])
  vi.spyOn(metaApi, 'listServiceMeta').mockResolvedValue([
    { serviceName: 'fin-service', description: '交易核心服务,负责订单/支付', updatedAt: null },
  ])
  vi.spyOn(catalog, 'loadCatalogServiceNames').mockResolvedValue([
    'fin-service', 'jira', 'wms-service',
  ])
  vi.spyOn(catalog, 'loadCatalogServiceRows').mockResolvedValue([
    { name: 'fin-service', system: 'fin', endpointCount: 3, kind: 'sut' },
    { name: 'jira', system: 'jira', endpointCount: 2, kind: 'integration' },
  ])
})

afterEach(() => {
  document.body.innerHTML = ''
})

function setAuth(canManage: boolean): void {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: 1, username: 'u', role: canManage ? 'super_admin' : 'user',
  } as never
  auth.capabilities = canManage ? ['ops.write'] : []
}

async function mountAt(path: string): Promise<{ w: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/service-admin', component: { template: '<div />' } },
      { path: '/service-admin/:alias', component: ServiceAliasDetail },
      { path: '/profile/credentials', component: { template: '<div />' } },
      { path: '/services/:name', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  // 复用 beforeEach 的 active pinia(setAuth 写的就是它)
  const w = mount(ServiceAliasDetail, {
    global: { plugins: [getActivePinia()!, router] },
  })
  await flushPromises()
  return { w: w as unknown as ReturnType<typeof mount>, router }
}

function pokeTab(w: ReturnType<typeof mount>, value: string): void {
  ;(w.vm as unknown as { activeTab: string }).activeTab = value
}

// ── 服务模式:身份条目注册表 ────────────────────────────────────
describe('ServiceAliasDetail — 服务模式(身份条目子页)', () => {
  it('挂载即按服务取条目分页 + 说明回显;faces tab 内容可达(含环境/账户装载列)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service')
    expect(aliasApi.listAliases).toHaveBeenCalledWith({
      base: 'fin-service', q: undefined, page: 1, page_size: 10,
    })
    expect(w.text()).toContain('交易核心服务')
    pokeTab(w, 'faces')
    await flushPromises()
    expect(w.get('[data-testid="faces-table"]').text()).toContain('fin-service-uat')
    expect(w.find('[data-testid="face-row-fin-service"]').exists()).toBe(true)
    expect((w.vm as unknown as { faces: { total: number } }).faces.total).toBe(2)
    // 新列:环境名 + ref 用户名(条目化口径)
    expect(w.get('[data-testid="faces-table"]').text()).toContain('测试')
    expect(w.get('[data-testid="faces-table"]').text()).toContain('用户名 bot')
    w.unmount()
  })

  it('身份条目页写明改账户引用是全局的(编排页「去改绑 ↗」的落点)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service?tab=faces')
    const scope = w.get('[data-testid="faces-scope"]').text()
    expect(scope).toContain('全局')
    expect(scope).toContain('所有引用')
    w.unmount()
  })

  it('深链预填(2026-12-25 小件):?tab=faces&create=1 带 display/refUser/envId → 挂载即开登记表单,展示名 / ref 用户名 / 环境都预填', async () => {
    setAuth(true)
    const { w } = await mountAt(
      '/service-admin/fin-service?tab=faces&create=1&display=%E5%88%B6%E5%8D%95%E4%BA%BA&refUser=maker01&envId=1')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.get('[data-testid="face-slot"]').element as HTMLInputElement).value).toBe('制单人')
    expect((w.get('[data-testid="face-ref-mode"]').element as HTMLSelectElement).value).toBe('username')
    expect((w.get('[data-testid="face-ref-username"]').element as HTMLInputElement).value).toBe('maker01')
    expect((w.get('[data-testid="face-env"]').element as HTMLSelectElement).value).toBe('1')
    // 后缀仍要登记的人起(条目名是主键,不猜)
    expect((w.get('[data-testid="face-suffix"]').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('深链只有 create=1 与 display(池里账户不唯一):只预填展示名,ref 走默认账户', async () => {
    setAuth(true)
    const { w } = await mountAt(
      '/service-admin/fin-service?tab=faces&create=1&display=%E5%AE%A1%E6%A0%B8%E4%BA%BA')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.get('[data-testid="face-slot"]').element as HTMLInputElement).value).toBe('审核人')
    expect((w.get('[data-testid="face-ref-mode"]').element as HTMLSelectElement).value).toBe('default')
    expect(w.find('[data-testid="face-ref-username"]').exists()).toBe(false)
    w.unmount()
  })

  it('深链 create=1 没有维护权:不开表单,内部状态也不预填(没权限的人在抽屉那边拿的是问题摘要)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service?tab=faces&create=1&display=x')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(false)
    const vm = w.vm as unknown as { facesOpen: boolean; faceSlot: string }
    expect(vm.facesOpen).toBe(false)      // 模板的 canManage 与脚本的判权是两道闸,都核
    expect(vm.faceSlot).toBe('')
    w.unmount()
  })

  it('没有 create 参数:不自动开表单(普通深链只落 tab);create 不是 1 也不开', async () => {
    setAuth(true)
    const { w } = await mountAt('/service-admin/fin-service?tab=faces')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(false)
    expect((w.vm as unknown as { facesOpen: boolean }).facesOpen).toBe(false)
    w.unmount()
    const { w: w0 } = await mountAt('/service-admin/fin-service?tab=faces&create=0')
    expect(w0.find('[data-testid="faces-form"]').exists()).toBe(false)
    w0.unmount()
  })

  it('同页收到的 create=1 也消费:页已在这个服务上、深链只改 query,也开表单预填(第三十一轮评审整改)', async () => {
    setAuth(true)
    const { w, router } = await mountAt('/service-admin/fin-service?tab=faces')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(false)
    await router.push('/service-admin/fin-service?tab=faces&create=1&display=%E5%88%B6%E5%8D%95%E4%BA%BA')
    await flushPromises()
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.get('[data-testid="face-slot"]').element as HTMLInputElement).value).toBe('制单人')
    w.unmount()
  })

  it('登记表单先于环境清单打开:环境空着 → 清单回来补平台默认(第三十一轮评审整改)', async () => {
    setAuth(true)
    let resolveEnvs!: (v: typeof ENVS) => void
    vi.spyOn(envApi, 'listEnvironments').mockImplementation(
      () => new Promise<typeof ENVS>((res) => { resolveEnvs = res }))
    const { w } = await mountAt(
      '/service-admin/fin-service?tab=faces&create=1&display=%E5%AE%A1%E6%A0%B8%E4%BA%BA')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.get('[data-testid="face-env"]').element as HTMLSelectElement).value).toBe('')
    resolveEnvs(ENVS)
    await flushPromises()
    expect((w.get('[data-testid="face-env"]').element as HTMLSelectElement).value).toBe('1')
    w.unmount()
  })

  it('faces 行内搜索 → q 下推(300ms 防抖)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service')
    pokeTab(w, 'faces')
    await flushPromises()
    await w.get('[data-testid="faces-q"]').setValue('uat')
    await new Promise((r) => setTimeout(r, 400))
    await flushPromises()
    expect(aliasApi.listAliases).toHaveBeenLastCalledWith({
      base: 'fin-service', q: 'uat', page: 1, page_size: 10,
    })
    w.unmount()
  })

  it('canManage:登记表单(sut 派生)→ createAlias 带 envId/refMode', async () => {
    setAuth(true)
    const create = vi.spyOn(aliasApi, 'createAlias')
      .mockResolvedValue(ALIAS_ROWS[0])
    const { w } = await mountAt('/service-admin/fin-service')
    pokeTab(w, 'faces')
    await flushPromises()
    await w.get('[data-testid="faces-open-create"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.find('[data-testid="face-save"]').element as HTMLButtonElement).disabled)
      .toBe(true)   // 没写后缀不可提交
    // 环境缺省 = 平台默认环境(测试)
    expect((w.get('[data-testid="face-env"]').element as HTMLSelectElement).value).toBe('1')
    await w.get('[data-testid="face-suffix"]').setValue('prod2')
    await w.get('[data-testid="face-slot"]').setValue('maker')
    await w.get('[data-testid="face-save"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledWith({
      aliasName: 'fin-service-prod2', display: 'maker',
      kind: 'plate', baseService: null,
      envId: 1, refMode: 'default',
    })
    w.unmount()
  })

  it('integration 服务的登记 → kind external + 显式 baseService;ref 用户名带出 refUsername', async () => {
    setAuth(true)
    const create = vi.spyOn(aliasApi, 'createAlias')
      .mockResolvedValue(ALIAS_ROWS[0])
    const { w } = await mountAt('/service-admin/jira')
    pokeTab(w, 'faces')
    await flushPromises()
    await w.get('[data-testid="faces-open-create"]').trigger('click')
    await w.get('[data-testid="face-suffix"]').setValue('x')
    await w.get('[data-testid="face-ref-mode"]').setValue('username')
    await w.get('[data-testid="face-ref-username"]').setValue('bot')
    await w.get('[data-testid="face-save"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      aliasName: 'jira-x', kind: 'external', baseService: 'jira',
      envId: 1, refMode: 'username', refUsername: 'bot',
    }))
    w.unmount()
  })

  it('编辑 → patchAlias(aliasName, {display, refMode, refUsername});环境是实体键不可改', async () => {
    setAuth(true)
    const patch = vi.spyOn(aliasApi, 'patchAlias')
      .mockResolvedValue(FACES[1])
    const { w } = await mountAt('/service-admin/fin-service')
    pokeTab(w, 'faces')
    await flushPromises()
    await w.get('[data-testid="face-edit-fin-service-uat"]').trigger('click')
    const suffix = w.get('[data-testid="face-suffix"]')
    expect((suffix.element as HTMLInputElement).value).toBe('uat')
    expect((suffix.element as HTMLInputElement).disabled).toBe(true)   // 主键不可改
    expect((w.get('[data-testid="face-env"]').element as HTMLSelectElement).disabled)
      .toBe(true)   // 环境是实体键,不可改
    expect((w.get('[data-testid="face-ref-mode"]').element as HTMLSelectElement).value)
      .toBe('username')   // 回显既有 ref
    expect((w.get('[data-testid="face-ref-username"]').element as HTMLInputElement).value)
      .toBe('bot')
    await w.get('[data-testid="face-slot"]').setValue('maker2')
    await w.get('[data-testid="face-ref-mode"]').setValue('default')
    await w.get('[data-testid="face-save"]').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith('fin-service-uat', {
      display: 'maker2', refMode: 'default', refUsername: null,
    })
    w.unmount()
  })

  it('说明编辑 → putServiceMeta(key, text)并回显', async () => {
    setAuth(true)
    vi.spyOn(metaApi, 'putServiceMeta').mockResolvedValue(
      { serviceName: 'fin-service', description: '新说明', updatedAt: null })
    const { w } = await mountAt('/service-admin/fin-service')
    await w.get('[data-testid="svc-desc-edit"]').trigger('click')
    await w.get('[data-testid="svc-desc-input"]').setValue('新说明')
    await w.get('[data-testid="svc-desc-save"]').trigger('click')
    await flushPromises()
    expect(metaApi.putServiceMeta).toHaveBeenCalledWith('fin-service', '新说明')
    expect(w.get('[data-testid="svc-desc-fin-service"]').text()).toContain('新说明')
    w.unmount()
  })

  it('普通用户:登记/编辑/删除/说明编辑全部不在场(读面仍可用)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service')
    expect(w.find('[data-testid="faces-open-create"]').exists()).toBe(false)
    expect(w.find('[data-testid="svc-desc-edit"]').exists()).toBe(false)
    pokeTab(w, 'faces')
    await flushPromises()
    expect(w.find('[data-testid="face-row-fin-service-uat"]').exists()).toBe(true)
    expect(w.find('[data-testid="face-edit-fin-service-uat"]').exists()).toBe(false)
    expect(w.find('[data-testid="face-del-fin-service-uat"]').exists()).toBe(false)
    w.unmount()
  })
})

// ── 条目模式回归 ────────────────────────────────────────────────
describe('ServiceAliasDetail — 条目模式', () => {
  it('条目键:头部徽标(环境/ref)+ 账户装载 tab;返回按钮按能力分流', async () => {
    setAuth(true)
    const { w, router } = await mountAt('/service-admin/fin-service-uat')
    expect(w.text()).toContain('身份条目详情')
    expect((w.vm as unknown as { isAliasMode: boolean }).isAliasMode).toBe(true)
    expect(w.find('[data-testid="faces-q"]').exists()).toBe(false)
    // 头部徽标新口径:环境 + ref(槽位徽标已退役)
    expect(w.get('[data-testid="env-badge"]').text()).toBe('环境 测试')
    expect(w.get('[data-testid="ref-mode-badge"]').text()).toBe('ref 默认')
    // 概览:账户装载行(ref 语义)
    expect(w.get('[data-testid="alias-overview"]').text()).toContain('账户装载')
    // 账户装载 tab(凭证管理反查深链落点)
    pokeTab(w, 'credential')
    await flushPromises()
    expect(w.get('[data-testid="cred-ref-line"]').text()).toContain('ref 默认')
    expect(w.get('[data-testid="open-auths"]').text()).toContain('凭证管理')
    await w.get('[data-testid="back-admin"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/service-admin')
    w.unmount()
  })

  it('地址就绪矩阵:API 地址 + 实例登录口/版本线三面齐读', async () => {
    setAuth(true)
    vi.spyOn(depApi, 'listDeployments').mockResolvedValue([
      { id: 1, baseService: 'fin-service', envId: 1, baseUrl: 'https://fin.example/api' },
    ] as never)
    vi.spyOn(servicesApi, 'listInstances').mockResolvedValue([
      { system: 'fin', envId: 1, envName: '测试', groupId: 'g-fin-1',
        tags: ['测试'],
        loginUrl: 'https://fin.example/auth', line: '1.0', note: '', updatedAt: null },
    ])
    const { w } = await mountAt('/service-admin/fin-service-uat')
    const matrix = w.get('[data-testid="alias-ready-matrix"]').text()
    expect(matrix).toContain('https://fin.example/api')   // deployments
    expect(w.get('[data-testid="ready-login-测试"]').text())
      .toContain('https://fin.example/auth')              // 实例登录口
    expect(matrix).toContain('1.0')                        // 实例版本线
    w.unmount()
  })

  it('实例缺席 → 登录口列显缺(admin 深链服务注册)', async () => {
    setAuth(true)
    const { w } = await mountAt('/service-admin/fin-service-uat')
    const matrix = w.get('[data-testid="alias-ready-matrix"]').text()
    expect(matrix).toContain('去服务注册')
    expect(w.find('[data-testid="ready-login-测试"]').exists()).toBe(false)
    w.unmount()
  })

  it('普通用户条目键:返回落凭证管理(不撞路由守卫)', async () => {
    setAuth(false)
    const { w, router } = await mountAt('/service-admin/fin-service-uat')
    await w.get('[data-testid="back-admin"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/profile/credentials')
    w.unmount()
  })
})

// ── FE-02:失败≠空态(就绪矩阵/键判定降级)──────────────────────
describe('ServiceAliasDetail — FE-02 读面降级三态', () => {
  it('目录读取失败 → 键不可判定空态,不误报「找不到」', async () => {
    setAuth(false)
    vi.spyOn(catalog, 'loadCatalogServiceNames')
      .mockRejectedValue(new Error('plate down'))
    const { w } = await mountAt('/service-admin/unknown-service')
    expect(w.get('[data-testid="key-unresolved"]').text()).toContain('无法判定')
    expect(w.text()).not.toContain('找不到')
    w.unmount()
  })

  it('地址面读取失败 → 降级横幅 + 矩阵格显「读取失败」,不出「缺」结论', async () => {
    setAuth(true)
    vi.spyOn(depApi, 'listDeployments').mockRejectedValue(new Error('dep down'))
    const { w } = await mountAt('/service-admin/fin-service-uat')
    expect(w.get('[data-testid="ready-degraded"]').text()).toContain('API 地址')
    // API 地址格(td[1])显「读取失败」;登录口格实例面正常,真实缺照报
    const cells = w.get('[data-testid="ready-env-测试"]').findAll('td')
    expect(cells[1].text()).toBe('读取失败')
    expect(cells[1].text()).not.toContain('缺')
    w.unmount()
  })

  it('环境面读取失败 → 矩阵暂不可用提示,不误报「平台还没有环境」', async () => {
    setAuth(false)
    vi.spyOn(envApi, 'listEnvironments').mockRejectedValue(new Error('env down'))
    const { w } = await mountAt('/service-admin/fin-service-uat')
    expect(w.text()).toContain('环境面读取失败')
    expect(w.text()).not.toContain('平台还没有环境')
    w.unmount()
  })
})

// ── 条目的场景引用(页面稿 P03「引用数 / 可见依赖」;维护动线收尾片 2,台账 §3.151)
describe('ServiceAliasDetail — 场景引用', () => {
  /** 条目列表带计数:条目模式读 listAllAliases,身份条目表读 listAliases */
  function withCounts(counts: Record<string, number | null>) {
    vi.spyOn(aliasApi, 'listAllAliases').mockResolvedValue(
      ALIAS_ROWS.map((a) => ({ ...a, scenarioRefCount: counts[a.aliasName] ?? null })))
    vi.spyOn(aliasApi, 'listAliases').mockResolvedValue({
      items: FACES.map((a) => ({ ...a, scenarioRefCount: counts[a.aliasName] ?? null })),
      total: FACES.length, page: 1, pageSize: 10,
    })
  }
  const bodyText = (sel: string): string =>
    document.body.querySelector(sel)?.textContent ?? ''

  it('条目模式:概览的「场景引用」= 列表随行的计数;> 0 可点,0 显示未被引用,没算显示 —', async () => {
    setAuth(false)
    withCounts({ 'fin-service-uat': 3 })
    const one = await mountAt('/service-admin/fin-service-uat')
    expect(one.w.get('[data-testid="alias-refs-open"]').text()).toBe('3 场景')
    one.w.unmount()
    document.body.innerHTML = ''
    withCounts({ 'fin-service-uat': 0 })
    const zero = await mountAt('/service-admin/fin-service-uat')
    expect(zero.w.get('[data-testid="alias-refs-cell"]').text()).toContain('未被引用')
    expect(zero.w.find('[data-testid="alias-refs-open"]').exists()).toBe(false)
    zero.w.unmount()
    document.body.innerHTML = ''
    withCounts({})
    const na = await mountAt('/service-admin/fin-service-uat')
    expect(na.w.get('[data-testid="alias-refs-cell"]').text().trim()).toBe('—')
    expect(na.w.find('[data-testid="alias-refs-open"]').exists()).toBe(false)
    na.w.unmount()
  })

  it('服务模式:身份条目表多一列「场景引用」;点开取这个条目的反查端点,侧板列出条目与场景', async () => {
    setAuth(false)
    withCounts({ 'fin-service-uat': 2, 'fin-service': 0 })
    vi.spyOn(aliasApi, 'getAliasReferences').mockResolvedValue({
      identityRefs: [{ aliasName: 'fin-service-uat', baseService: 'fin-service',
        envId: 1, refMode: 'default', refUsername: null }],
      scenarioRefs: {
        visible: [{ scenarioId: 'sc-pay', name: '支付对账', kinds: ['template'], ownerId: 5 }],
        hidden_count: 2,
      },
    })
    const { w } = await mountAt('/service-admin/fin-service?tab=faces')
    expect(w.get('[data-testid="faces-table"]').text()).toContain('场景引用')
    expect(w.get('[data-testid="face-refs-fin-service-uat"]').text()).toBe('2 场景')
    expect(w.get('[data-testid="face-row-fin-service"]').text()).toContain('未被引用')
    await w.get('[data-testid="face-refs-fin-service-uat"]').trigger('click')
    await vi.waitFor(() => expect(bodyText('[data-testid="refs-sheet"]')).toContain('支付对账'))
    expect(aliasApi.getAliasReferences).toHaveBeenCalledWith('fin-service-uat')
    expect(bodyText('[data-testid="refs-sheet"]')).toContain('被引用 · fin-service-uat')
    expect(bodyText('[data-testid="refs-sheet"]')).toContain('ref 默认')
    expect(bodyText('[data-testid="refs-hidden-count"]')).toContain('2 条不可见')
    w.unmount()
  })

  it('反查失败:报错,侧板不出「无场景引用」(失败 ≠ 没有引用)', async () => {
    setAuth(false)
    withCounts({ 'fin-service-uat': 2 })
    vi.spyOn(aliasApi, 'getAliasReferences').mockRejectedValue(new Error('boom'))
    const { w } = await mountAt('/service-admin/fin-service-uat')
    await w.get('[data-testid="alias-refs-open"]').trigger('click')
    // 等加载态过去再断言:失败后侧板是空的,不能渲染成「无」
    await vi.waitFor(() => expect(aliasApi.getAliasReferences).toHaveBeenCalled())
    await vi.waitFor(() => expect(bodyText('[data-testid="refs-sheet"]')).not.toContain('扫描引用中'))
    const sheet = bodyText('[data-testid="refs-sheet"]')
    expect(sheet).not.toContain('无身份条目装载')
    expect(sheet).not.toContain('无可见场景引用')
    expect(bodyText('[data-testid="refs-hidden-count"]')).toBe('')
    w.unmount()
  })
})

// ── 深链落点(2026-12-29 外部评审两条深链)──────────────────────────
// 键是条目还是服务,是 listAllAliases 回来后才知道的(row 为空时先按服务
// 模式算)。此前模式守卫只在挂载时求值一次、也不随数据回来重算:
//   · ?tab=credential 每次都被压回概览(凭证页反查侧板的条目链接就是它);
//   · ?tab=faces 落到带同名默认条目的服务上,身份条目 tab 在条目模式摆
//     不出来,activeTab 却停在 faces → 整屏空白。
describe('ServiceAliasDetail — 深链落点', () => {
  it('?tab=credential 落在「账户装载」(数据回来后按 query 点名的那个落)', async () => {
    setAuth(false)
    const { w } = await mountAt('/service-admin/fin-service-uat?tab=credential')
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('credential')
    expect(w.find('[data-testid="cred-ref-line"]').exists()).toBe(true)
    w.unmount()
  })

  it('?tab=faces 落到带同名默认条目的键上:条目模式摆不出身份条目 tab → 回落概览,不空白', async () => {
    setAuth(false)
    vi.spyOn(aliasApi, 'listAllAliases').mockResolvedValue([...ALIAS_ROWS, FACES[0]])
    const { w } = await mountAt('/service-admin/fin-service?tab=faces')
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('overview')
    expect(w.find('[data-testid="faces-table"]').exists()).toBe(false)
    // 概览有内容:条目模式的「条目信息」在屏上
    expect(w.text()).toContain('条目信息')
    expect(w.text()).toContain('场景引用')
    w.unmount()
  })

  it('改造计划 S04 R8:补齐抽屉的登记链接带 target=service,落到同名基础服务上按服务模式解析 —— 登记表单打开、展示名预填', async () => {
    setAuth(true)
    vi.spyOn(aliasApi, 'listAllAliases').mockResolvedValue([...ALIAS_ROWS, FACES[0]])
    const { w } = await mountAt(
      '/service-admin/fin-service?tab=faces&create=1&target=service&display=%E5%88%B6%E5%8D%95%E4%BA%BA')
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('faces')
    expect(w.find('[data-testid="faces-form"]').exists()).toBe(true)
    expect((w.get('[data-testid="face-slot"]').element as HTMLInputElement).value).toBe('制单人')
    // 页头是服务模式(不带 target 时同一条链接落在条目模式,见上一条)
    expect(w.text()).toContain('服务详情')
    expect(w.text()).not.toContain('身份条目详情')
    w.unmount()
  })

  it('带了 query 的键在条目 ↔ 服务之间切换照旧兜底(点名的 tab 摆不出来 → 概览)', async () => {
    setAuth(false)
    const { w, router } = await mountAt('/service-admin/fin-service-uat?tab=credential')
    // 条目(credential 可摆)→ 服务键(query 仍是 credential:摆不出来 → 概览)
    await router.push('/service-admin/fin-service?tab=credential')
    await flushPromises()
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('overview')
    // 服务键(faces 可摆)→ 条目键(query 是 faces:摆不出来 → 概览)
    await router.push('/service-admin/fin-service?tab=faces')
    await flushPromises()
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('faces')
    await router.push('/service-admin/fin-service-uat?tab=faces')
    await flushPromises()
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('overview')
    w.unmount()
  })

  it('没带 query:数据回来不改用户已经点开的 tab', async () => {
    setAuth(true)
    let release!: (rows: aliasApi.ServiceAliasRow[]) => void
    vi.spyOn(aliasApi, 'listAllAliases').mockReturnValue(
      new Promise<aliasApi.ServiceAliasRow[]>((res) => { release = res }))
    const { w, router } = await mountAt('/service-admin/fin-service-uat')
    pokeTab(w, 'fields')          // 数据没回来时用户已点开「字段默认值」
    release([...ALIAS_ROWS, FACES[0]])   // 回来才知道这个键是条目
    await flushPromises()
    expect((w.vm as unknown as { activeTab: string }).activeTab).toBe('fields')
    void router
    w.unmount()
  })
})
