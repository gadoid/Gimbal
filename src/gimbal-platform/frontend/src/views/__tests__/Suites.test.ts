/** SuiteManage — 管理页(20/21/30)测试。
 *
 * 覆盖:模式条与自动保存(composition 接线)、只读态隐藏编辑面、运行入口
 * 开预检、切模式确认丢弃 needs;⋯ 菜单与头部按钮按行级能力位渲染
 * (DP-08 一期:组件只消费后端下发的 capabilities)。
 * (列表页测试随孤儿视图退役迁至 ProjectScenariosTab / SuitesModule 组件测试) */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import SuiteManage from '@/views/SuiteManage.vue'
import * as suitesApi from '@/api/suites'
import type { SuiteCapabilities } from '@/api/suites'

vi.mock('@/api/suites', () => ({
  listSuites: vi.fn(),
  createSuite: vi.fn(),
  getSuite: vi.fn(),
  patchSuite: vi.fn(),
  deleteSuite: vi.fn(),
  addSuiteMembers: vi.fn(),
  putSuiteComposition: vi.fn(),
  runSuite: vi.fn(),
  listSuiteRuns: vi.fn(),
  rerunFailedUnits: vi.fn(),
  forkPublicSuite: vi.fn(),
  suitesOfScenario: vi.fn(),
  validateSuite: vi.fn(),
  postSuitePublish: vi.fn(),
  deleteSuitePublish: vi.fn(),
  suiteErrDetail: vi.fn((e: unknown) => {
    const resp = (e as { response?: { data?: unknown } })?.response
    return (resp?.data as Record<string, unknown> | undefined) ?? null
  }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  getDataSet: vi.fn().mockResolvedValue({ datasetId: 'ds-1', name: 'DS', rowCount: 1, rows: [] }),
}))
vi.mock('@/api/shares', () => ({
  createShare: vi.fn(),
}))
vi.mock('@/api/handoff', () => ({
  getRoster: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/projects', () => ({
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects/7/suites'),
  listMemberProjects: vi.fn().mockResolvedValue([]),
  transferMaintenance: vi.fn(),
}))
vi.mock('@/api/executions', () => ({
  getExecutionRows: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 500 }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))

function routerWith() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects', component: { template: '<div/>' } },
      { path: '/projects/:id/suites', component: { template: '<div/>' } },
      { path: '/suites/:id', component: SuiteManage },
      { path: '/suites/:id/compose', component: { template: '<div/>' } },
      { path: '/suites/new', component: { template: '<div/>' } },
      { path: '/executions/:id(\\d+)', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
    ],
  })
}

function suiteItem(over: Partial<suitesApi.SuiteSummary> = {}): suitesApi.SuiteSummary {
  return {
    suiteId: 1, name: '冒烟集', description: '上线前', visibility: 'private',
    mode: 'aggregate', memberCount: 5, rev: 3, isDraft: false,
    createdAt: null, updatedAt: null, latestRun: null,
    ...over,
  }
}

/** 行级能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表) */
const CAPS = {
  privateOwner: {
    edit: true, run: true, copy: true, share: true, promote: true, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  publicReader: {
    edit: false, run: false, copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  publicMaintainer: {
    edit: false, run: false, copy: true, share: false, promote: false, publish: false,
    unpublish: true, transfer: true, delete: false,
  },
} satisfies Record<string, SuiteCapabilities>

function suiteDetail(over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail {
  return {
    ...suiteItem({ suiteId: 9, memberCount: 2, mode: 'aggregate' }),
    // 旧的 access / canEdit / canRun / canShare 投影已退役(授权体系切片 1g):
    // 入口门控与横幅都只看 capabilities
    capabilities: CAPS.privateOwner, hasPublicCopy: false,
    modeConfig: { units: {} },
    members: [
      { scenarioId: 'sc-login', name: '登录', module: 'fin', visibility: 'private',
        role: 'main', sort: 0, addedAt: null },
      { scenarioId: 'sc-order', name: '下单', module: 'fin', visibility: 'private',
        role: 'main', sort: 1, addedAt: null },
    ],
    ...over,
  } as suitesApi.SuiteDetail
}

const linkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

/** 打开 ⋯ 菜单(reka teleport 到 body)→ 当前渲染的菜单项 key 集。 */
async function menuKeys(w: ReturnType<typeof mount>): Promise<string[]> {
  await w.find('[data-testid="suite-manage-menu"]').trigger('click')
  await flushPromises()
  return [...document.body.querySelectorAll('[data-testid^="suite-manage-"]')]
    .map((e) => e.getAttribute('data-testid')!)
    .filter((t) => t !== 'suite-manage-menu' && !t.startsWith('suite-manage-menu-')
      && !t.startsWith('suite-manage-name') && !t.startsWith('suite-manage-run')
      && !t.startsWith('suite-manage-back'))
    .map((t) => t.slice('suite-manage-'.length))
}

describe('SuiteManage — 管理页(20/21/30)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(suitesApi.listSuiteRuns).mockResolvedValue([])
  })

  function mountManage(detail: suitesApi.SuiteDetail) {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detail)
    const router = routerWith()
    void router.push('/suites/9')
    // attachTo body:reka Dialog teleport 目标(document.querySelector 检索,
    // AddToSuiteDialog.test 同款惯例)
    const w = mount(SuiteManage, {
      attachTo: document.body,
      global: { plugins: [router], stubs: { RouterLink: linkStub } },
    })
    return { w, router }
  }

  it('渲染页头 + 模式条 + 成员;抽屉加入成员触发 composition 自动保存', async () => {
    const detail = suiteDetail()
    const { listScenarioOptions } = await import('@/api/scenario-composer')
    vi.mocked(listScenarioOptions).mockResolvedValue({
      items: [{ scenarioId: 'sc-pay', name: '支付' }],
    } as never)
    const { w } = mountManage(detail)
    await flushPromises()

    expect(w.find('[data-testid="suite-manage-name"]').text()).toContain('冒烟集')
    expect(w.find('[data-testid="suite-mode-aggregate"]').classes()).toContain('on')
    expect(w.findAll('[data-testid^="suite-member-row-"]').length).toBe(2)

    vi.useFakeTimers()
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(
      suiteDetail({ rev: 4, members: [
        ...detail.members,
        { scenarioId: 'sc-pay', name: '支付', module: 'fin', visibility: 'private',
          role: 'main', sort: 2, addedAt: null },
      ] }))
    await w.find('[data-testid="suite-drawer-add-sc-pay"]').trigger('click')
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    const body = vi.mocked(suitesApi.putSuiteComposition).mock.calls[0][1]
    expect(body.members.map((m) => m.scenarioId)).toContain('sc-pay')
    expect(body.rev).toBe(3)
    vi.useRealTimers()
    w.unmount()
    document.body.innerHTML = ''
  }, 15000)

  it('只读态(public):隐藏抽屉与模式切换,横幅说明来源;复制在、运行不在', async () => {
    const detail = suiteDetail({
      visibility: 'public', capabilities: CAPS.publicReader,
    })
    const { w } = mountManage(detail)
    await flushPromises()

    expect(w.find('[data-testid="suite-scenario-drawer"]').exists()).toBe(false)
    expect(w.find('[data-testid="suite-mode-aggregate"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="suite-readonly-banner"]').text()).toContain('公共 Suite')
    // 头部:运行位 false → 复制外显(caps.copy && !caps.run)
    expect(w.find('[data-testid="suite-manage-run"]').exists()).toBe(false)
    expect(w.find('[data-testid="suite-public-fork"]').text()).toBe('复制…')
    // 复制已在头部外显:⋯ 整表无项 → 不给空菜单(读者无下架 / 转移)
    expect(w.find('[data-testid="suite-manage-menu"]').exists()).toBe(false)
    w.unmount()
    document.body.innerHTML = ''
  })

  it('横幅只读行级能力位(授权体系切片 1g:旧的 access 投影退役)—— edit 位定「改得动 / 只读」', async () => {
    // 能改公共 Suite 的人(公共库维护者):「改动立即对所有人可见」,不出只读横幅
    const live = mountManage(suiteDetail({
      visibility: 'public', capabilities: { ...CAPS.privateOwner, run: false },
    }))
    await flushPromises()
    expect(live.w.find('[data-testid="suite-live-banner"]').text()).toContain('已公开')
    expect(live.w.find('[data-testid="suite-readonly-banner"]').exists()).toBe(false)
    live.w.unmount()
    document.body.innerHTML = ''

    // 普通项目只读成员(可运行、不可改):成员视角横幅
    const member = mountManage(suiteDetail({
      visibility: 'private', capabilities: { ...CAPS.publicReader, run: true },
    }))
    await flushPromises()
    expect(member.w.find('[data-testid="suite-readonly-banner"]').text()).toContain('项目成员视角')
    expect(member.w.find('[data-testid="suite-live-banner"]').exists()).toBe(false)
    member.w.unmount()
    document.body.innerHTML = ''
  })

  it('⋯ 菜单与头部按钮按行级能力位渲染(属主 / 维护者两列)', async () => {
    // 属主:可编辑 → 运行外显、复制进菜单;菜单 = 编排 / 重命名 / 复制 / 分享 /
    // 加入项目 / 发布 / 删除
    const own = mountManage(suiteDetail())
    await flushPromises()
    expect(own.w.find('[data-testid="suite-manage-run"]').exists()).toBe(true)
    expect(own.w.find('[data-testid="suite-public-fork"]').exists()).toBe(false)
    expect(await menuKeys(own.w)).toEqual([
      'edit', 'rename', 'copy', 'share', 'promote', 'publish', 'delete'])
    own.w.unmount()
    document.body.innerHTML = ''

    // 公共副本维护者:不可运行 → 复制外显;菜单 = 下架公共版 + 转移维护者
    const maint = mountManage(suiteDetail({
      visibility: 'public', capabilities: CAPS.publicMaintainer,
    }))
    await flushPromises()
    expect(maint.w.find('[data-testid="suite-public-fork"]').text()).toBe('复制…')
    expect(await menuKeys(maint.w)).toEqual(['unpublish', 'transfer'])
    maint.w.unmount()
    document.body.innerHTML = ''
  })

  it('运行入口三态:可运行 → 头部「运行前检查…」、⋯ 不重复给;空集 → 置灰且 ⋯ 里没有绕过的入口;只读 → 两处都没有', async () => {
    // (menuKeys 会滤掉 suite-manage-run* —— 头部按钮与同名菜单项共用一个
    //  testid,所以这里直接数打开菜单后 body 里这个 testid 的个数)
    const opened = async (w: ReturnType<typeof mount>) => {
      await w.find('[data-testid="suite-manage-menu"]').trigger('click')
      await flushPromises()
      return document.body.querySelectorAll('[data-testid="suite-manage-run"]').length
    }

    // 可运行:说清先过预检;按钮可点;⋯ 里没有第二个运行入口
    const live = mountManage(suiteDetail())
    await flushPromises()
    const run = live.w.find('[data-testid="suite-manage-run"]')
    expect(run.text()).toContain('运行前检查…')
    expect(run.attributes('disabled')).toBeUndefined()
    expect(await opened(live.w)).toBe(1)
    live.w.unmount()
    document.body.innerHTML = ''

    // 空场景集:外显置灰并说明;⋯ 里也没有能打开预检的运行项
    const empty = mountManage(suiteDetail({ members: [], memberCount: 0 }))
    await flushPromises()
    const dead = empty.w.find('[data-testid="suite-manage-run"]')
    expect(dead.attributes('disabled')).toBeDefined()
    expect(dead.attributes('title')).toBe('空场景集无可执行成员')
    expect(await opened(empty.w)).toBe(1)
    empty.w.unmount()
    document.body.innerHTML = ''

    // 只读(不可运行、无其余动作):头部没有运行,⋯ 整表无项不渲染
    const bare = mountManage(suiteDetail({
      capabilities: { ...CAPS.publicReader, copy: false } }))
    await flushPromises()
    expect(bare.w.find('[data-testid="suite-manage-run"]').exists()).toBe(false)
    expect(bare.w.find('[data-testid="suite-manage-menu"]').exists()).toBe(false)
    bare.w.unmount()
    document.body.innerHTML = ''
  })

  it('有公共版时发布文案为「更新公共版」,下架项在场', async () => {
    const { w } = mountManage(suiteDetail({
      hasPublicCopy: true,
      capabilities: { ...CAPS.privateOwner, unpublish: true },
    }))
    await flushPromises()
    await w.find('[data-testid="suite-manage-menu"]').trigger('click')
    await flushPromises()
    const publish = document.body.querySelector('[data-testid="suite-manage-publish"]')
    expect(publish?.textContent).toContain('更新公共版')
    expect(document.body.querySelector('[data-testid="suite-manage-unpublish"]')).toBeTruthy()
    w.unmount()
    document.body.innerHTML = ''
  })

  it('下架走共享动作:确认后 deleteSuitePublish 并重读详情', async () => {
    const { confirmAction } = await import('@/utils/confirmAction')
    const detail = suiteDetail({
      visibility: 'public',
      capabilities: CAPS.publicMaintainer,
    })
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detail)
    vi.mocked(suitesApi.deleteSuitePublish).mockResolvedValue(suiteItem())
    const { w } = mountManage(detail)
    await flushPromises()
    await w.find('[data-testid="suite-manage-menu"]').trigger('click')
    await flushPromises()
    ;(document.body.querySelector('[data-testid="suite-manage-unpublish"]') as HTMLElement).click()
    await flushPromises()
    expect(confirmAction).toHaveBeenCalled()
    expect(suitesApi.deleteSuitePublish).toHaveBeenCalledWith(9)
    expect(suitesApi.getSuite).toHaveBeenCalledTimes(2)   // onMutated → load()
    w.unmount()
    document.body.innerHTML = ''
  })

  it('「运行」先开预检(30):结论取服务端 validate(摘要+条目)', async () => {
    const detail = suiteDetail({
      mode: 'compose',
      modeConfig: { units: {
        'sc-login': {}, 'sc-order': { needs: ['sc-login'] },
      }, gates: [{ metric: 'pass_rate', op: 'gte', value: 1 }] },
    })
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'compose', unitCount: 2, estimatedRuns: 2,
      runCap: 1000, gates: 1, degraded: false, inFlight: null,
      items: [
        { level: 'ok', code: 'pass', message: '预检通过:成员方案有效、依赖图完整' },
      ],
    })
    const { w } = mountManage(detail)
    await flushPromises()

    await w.find('[data-testid="suite-manage-run"]').trigger('click')
    await flushPromises()
    // Dialog teleport 到 body;reka 的 attr fallthrough 不落容器 testid,
    // 以摘要行为准(AddToSuiteDialog.test 同款 body 检索惯例)
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(9, undefined, undefined, undefined, undefined)
    const summary = document.querySelector('[data-testid="suite-preflight-summary"]')
    expect(summary?.textContent).toContain('2 个单元')
    expect(summary?.textContent).toContain('判定门 1 条')
    expect(document.querySelector('[data-testid="suite-preflight-item-0"]')
      ?.textContent).toContain('预检通过')
    expect(document.querySelector('[data-testid="suite-preflight-run"]')).toBeTruthy()
    w.unmount()
    document.body.innerHTML = ''
  })

  it('预检 error 条目(如 CYCLE)禁用「开始运行」', async () => {
    const detail = suiteDetail({ mode: 'compose' })
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: false, mode: 'compose', unitCount: 2, estimatedRuns: 2,
      runCap: 1000, gates: 0, degraded: false, inFlight: null,
      items: [
        { level: 'error', code: 'CYCLE', message: '依赖存在循环(含 a)',
          units: ['sc-login'] },
      ],
    })
    const { w } = mountManage(detail)
    await flushPromises()
    await w.find('[data-testid="suite-manage-run"]').trigger('click')
    await flushPromises()
    const runBtn = document.querySelector(
      '[data-testid="suite-preflight-run"]') as HTMLButtonElement | null
    expect(runBtn).toBeTruthy()
    expect(runBtn?.disabled).toBe(true)
    expect(document.querySelector('[data-testid="suite-preflight-item-0"]')
      ?.textContent).toContain('依赖存在循环')
    w.unmount()
    document.body.innerHTML = ''
  })

  it('切到聚合丢弃 needs 前弹确认;确认后保存清空 needs', async () => {
    const detail = suiteDetail({
      mode: 'compose',
      modeConfig: { units: { 'sc-order': { needs: ['sc-login'] } } },
    })
    const { w } = mountManage(detail)
    await flushPromises()

    vi.useFakeTimers()
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(
      suiteDetail({ rev: 4, mode: 'aggregate', modeConfig: { units: { 'sc-order': {} } } }))
    const { confirmAction } = await import('@/utils/confirmAction')
    vi.mocked(confirmAction).mockResolvedValue(true)
    await w.find('[data-testid="suite-mode-aggregate"]').trigger('click')
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(confirmAction).toHaveBeenCalled()
    const body = vi.mocked(suitesApi.putSuiteComposition).mock.calls[0][1]
    expect(body.mode).toBe('aggregate')
    expect(body.modeConfig.units?.['sc-order']?.needs ?? []).toEqual([])
    vi.useRealTimers()
    w.unmount()
    document.body.innerHTML = ''
  })
})
