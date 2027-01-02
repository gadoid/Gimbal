/** Suite 层重构第 4 步:SuiteCompose 画布(10–13)测试。
 *
 * 覆盖:空白画布自动弹 11 说明 +「从空白开始」关闭;首次拖入创建草稿
 * 并换 URL(同记录 alias,组件复用);连线推断(串联/环拒绝);完成编排
 * 命名转正(patchSuite clearDraft)→ 进管理页;两态可编辑位:已有对象按
 * 详情能力位 edit(edit=false 访问画布路由留在画布整页禁用并提示,出口到
 * 管理页;无能力位回包同样不放行),保存回包 edit=false 后不再落库;加载失败
 * 留在本页重试、不拿新草稿顶替;新建对象以首次落库成功为可编辑。
 * jsdom 无法模拟连线手势:addEdge 经 defineExpose 作为测试边界驱动。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

// jsdom 缺 ResizeObserver(vue-flow 依赖)→ 最小桩
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
;(globalThis as Record<string, unknown>).ResizeObserver ??= ResizeObserverStub

import SuiteCompose from '@/views/SuiteCompose.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'
import * as composerApi from '@/api/scenario-composer'

vi.mock('@/api/suites', () => ({
  createSuite: vi.fn(),
  getSuite: vi.fn(),
  patchSuite: vi.fn(),
  putSuiteComposition: vi.fn(),
  runSuite: vi.fn(),
  validateSuite: vi.fn(),
  suiteErrDetail: vi.fn((e: unknown) => {
    const resp = (e as { response?: { data?: unknown } })?.response
    return (resp?.data as Record<string, unknown> | undefined) ?? null
  }),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({
    items: [
      { scenarioId: 'sc-login', name: '登录' },
      { scenarioId: 'sc-order', name: '下单' },
      { scenarioId: 'sc-pay', name: '支付' },
    ], total: 3, page: 1, pageSize: 100,
  }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  getDataSet: vi.fn().mockResolvedValue(
    { datasetId: 'ds-1', name: 'DS', rows: [] }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))
// 「← Suite」/「返回场景集」的落点 = 默认私有空间(空间 = 55)的 suites 模块页:
// 不桩掉就去摸真 axios
vi.mock('@/api/projects', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/projects')>(),
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects/55/suites'),
}))

/** 生产同款:同一路由记录 + alias,首次拖入换 URL 不重挂组件。 */
function routerAt(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/55/suites', component: { template: '<div/>' } },
      {
        path: '/suites/:id(\\d+)/compose',
        alias: '/suites/:id(new)',
        component: SuiteCompose,
      },
      { path: '/suites/:id(\\d+)', component: { template: '<div/>' } },
    ],
  })
  router.push(path)
  return router
}

function draftSummary(over: Partial<suitesApi.SuiteSummary> = {}): suitesApi.SuiteSummary {
  return {
    suiteId: 7, name: '未命名 Suite 2', description: '', visibility: 'private',
    mode: 'aggregate', memberCount: 0, rev: 0, isDraft: true,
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
  readonlyMember: {
    edit: false, run: true, copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
} satisfies Record<string, suitesApi.SuiteCapabilities>

function detailOf(over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail {
  return {
    ...draftSummary({ suiteId: 5, name: '下单链', rev: 4, mode: 'chain' }),
    capabilities: CAPS.privateOwner, hasPublicCopy: false,
    modeConfig: { units: {} },
    members: [
      { scenarioId: 'sc-a', name: 'A', module: 'fin', visibility: 'private',
        role: 'main', sort: 0, addedAt: null },
      { scenarioId: 'sc-b', name: 'B', module: 'fin', visibility: 'private',
        role: 'main', sort: 1, addedAt: null },
    ],
    ...over,
  } as suitesApi.SuiteDetail
}

const linkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

/** 弹层(结构说明 / 完成编排)Teleport 到 body,经 document 取。 */
function dq(selector: string): DOMWrapper<Element> | null {
  const el = document.querySelector(selector)
  return el ? new DOMWrapper(el) : null
}

async function mountCompose(path: string) {
  const router = routerAt(path)
  await router.isReady()
  const w = mount(SuiteCompose, {
    global: { plugins: [router], stubs: { RouterLink: linkStub } },
  })
  await flushPromises()
  return { w, router }
}

describe('SuiteCompose — 新建画布(10/11/12)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  it('空白画布:自动弹四种结构说明,「从空白开始」关闭;状态条引导', async () => {
    const { w } = await mountCompose('/suites/new')
    // 11 弹层自动打开(未设「不再弹出」;Teleport 到 body)
    expect(dq('[data-testid="structure-guide-mask"]')).not.toBeNull()
    expect(dq('[data-testid="structure-guide-card-chain"]')?.text()).toContain('串联')
    await dq('[data-testid="structure-guide-blank"]')?.trigger('click')
    expect(dq('[data-testid="structure-guide-mask"]')).toBeNull()
    // 空态与状态条
    expect(w.find('[data-testid="suite-compose-empty"]').text()).toContain('把入口场景拖到这里')
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('拖入第一个场景开始')
    expect(w.find('[data-testid="suite-compose-finish"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('勾选「不再弹出」后关闭写标记,再次进入不自动弹', async () => {
    {
      const { w } = await mountCompose('/suites/new')
      await dq('[data-testid="structure-guide-dontshow"]')?.setValue(true)
      await dq('[data-testid="structure-guide-blank"]')?.trigger('click')
      expect(localStorage.getItem('suite-compose-guide-off')).toBe('1')
      w.unmount()
      document.body.innerHTML = ''
    }
    const { w } = await mountCompose('/suites/new')
    expect(dq('[data-testid="structure-guide-mask"]')).toBeNull()
    w.unmount()
  })

  it('「← Suite」落默认私有空间的 suites 模块页', async () => {
    const { w } = await mountCompose('/suites/new')
    expect(w.find('[data-testid="suite-compose-back"]').attributes('href'))
      .toBe('/projects/55/suites')
    w.unmount()
  })

  it('首次拖入创建草稿并换 URL;节点上屏,识别为聚合', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    const { w, router } = await mountCompose('/suites/new')
    const replace = vi.spyOn(router, 'replace')

    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()

    expect(suitesApi.createSuite).toHaveBeenCalledTimes(1)
    expect(suitesApi.createSuite).toHaveBeenCalledWith({})
    expect(replace).toHaveBeenCalledWith('/suites/7/compose')
    // 组件未重挂(alias 同记录):节点与选中态都在
    expect(w.find('[data-testid="suite-compose-node-sc-login"]').exists()).toBe(true)
    const status = w.find('[data-testid="suite-compose-status"]').text()
    expect(status).toContain('聚合')
    expect(status).toContain('1 单元')
    expect((w.find('[data-testid="suite-compose-name"]').element as HTMLInputElement).value)
      .toBe('未命名 Suite 2')
    w.unmount()
  })
})

describe('SuiteCompose — 连线与结构推断(12)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.setItem('suite-compose-guide-off', '1')
  })

  async function canvasWith(units: string[]) {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    const { w } = await mountCompose('/suites/new')
    for (const sid of units) {
      await w.find(`[data-testid="suite-drawer-add-${sid}"]`).trigger('click')
      await flushPromises()
    }
    return w
  }

  it('直线自动识别为串联;成环连线被拒并就地提示', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    const { w } = await mountCompose('/suites/new')
    const vm = w.vm as unknown as {
      addEdge: (producer: string, consumer: string) => void
    }
    // 两单元一条线 → 串联
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="suite-drawer-add-sc-order"]').trigger('click')
    await flushPromises()
    vm.addEdge('sc-login', 'sc-order')
    await flushPromises()
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('串联')

    // 补第三单元接成直线 → 仍是串联
    await w.find('[data-testid="suite-drawer-add-sc-pay"]').trigger('click')
    await flushPromises()
    vm.addEdge('sc-order', 'sc-pay')
    await flushPromises()
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('串联')

    // pay → login 会形成环:就地提示、边不落下(仍是串联)
    vm.addEdge('sc-pay', 'sc-login')
    await flushPromises()
    const cycle = w.find('[data-testid="suite-compose-cycle"]')
    expect(cycle.exists()).toBe(true)
    expect(cycle.text()).toContain('会形成环')
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('串联')
    w.unmount()
  })

  it('分叉识别为扇出;汇合变依赖编排;孤立单元计数提示', async () => {
    const w = await canvasWith(['sc-login', 'sc-order', 'sc-pay'])
    const vm = w.vm as unknown as {
      addEdge: (producer: string, consumer: string) => void
    }
    vm.addEdge('sc-login', 'sc-order')
    vm.addEdge('sc-login', 'sc-pay')
    await flushPromises()
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('扇出')

    vm.addEdge('sc-order', 'sc-pay')   // 汇合:超出扇出 → 依赖编排
    await flushPromises()
    expect(w.find('[data-testid="suite-compose-status"]').text()).toContain('依赖编排')
    w.unmount()
  })
})

describe('SuiteCompose — 完成编排与非属主(13)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.setItem('suite-compose-guide-off', '1')
  })

  it('完成编排:命名转正(clearDraft)→ 保存后进管理页', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(
      detailOf({ suiteId: 7, rev: 1, mode: 'chain' }))
    vi.mocked(suitesApi.patchSuite).mockResolvedValue(draftSummary({ isDraft: false }))
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'chain', unitCount: 2, estimatedRuns: 2, runCap: 1000,
      gates: 0, degraded: false, inFlight: null, items: [],
    } as never)

    const { w, router } = await mountCompose('/suites/new')
    const push = vi.spyOn(router, 'push')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="suite-drawer-add-sc-order"]').trigger('click')
    await flushPromises()

    await w.find('[data-testid="suite-compose-finish"]').trigger('click')
    await flushPromises()
    expect(dq('[data-testid="suite-compose-finish-mask"]')).not.toBeNull()
    expect(dq('[data-testid="suite-compose-finish-summary"]')?.text())
      .toContain('聚合 · 2 单元')

    await dq('[data-testid="suite-compose-finish-name"]')?.setValue('下单主链')
    await dq('[data-testid="suite-compose-finish-save"]')?.trigger('click')
    await flushPromises()

    expect(suitesApi.patchSuite).toHaveBeenCalledWith(
      7, { name: '下单主链', description: '', clearDraft: true })
    expect(push).toHaveBeenCalledWith('/suites/7')
    w.unmount()
  })

  it('只读成员(edit=false)访问画布路由 → 留在画布整页禁用并提示,出口到管理页;无能力位回包同样;改动画布的入口都不动', async () => {
    const cases: Partial<suitesApi.SuiteDetail>[] = [
      { visibility: 'public', capabilities: CAPS.readonlyMember },
      // 能力位缺失(旧回包)= 不可编辑(fail-closed)
      { capabilities: null },
    ]
    for (const over of cases) {
      vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf(over))
      const router = routerAt('/suites/5/compose')
      await router.isReady()
      const replace = vi.spyOn(router, 'replace')
      const w = mount(SuiteCompose, {
        global: { plugins: [router], stubs: { RouterLink: linkStub } },
      })
      await flushPromises()
      // 授权体系切片 2c(方案 §5.6):此前直接重定向到管理页 —— 同一个只读
      // 成员在这里、方案工作台、编排器有三种体验,现统一为整页禁用 + 提示
      expect(replace).not.toHaveBeenCalled()
      expect(router.currentRoute.value.path).toBe('/suites/5/compose')
      const ro = w.find('[data-testid="suite-compose-readonly"]')
      expect(ro.exists()).toBe(true)
      expect(ro.text()).toContain('只读:当前权限不可修改这个场景集的结构')
      expect(ro.find('[data-testid="suite-compose-ro-manage"]').attributes('href'))
        .toBe('/suites/5')
      // 整页禁用:画布 / 抽屉 / 检查器整块 inert;名称与「完成编排」不可用
      expect(w.find('.scp-cols').attributes('inert')).toBeDefined()
      expect(w.find('.scp-cols').classes()).toContain('is-readonly')
      expect((w.find('[data-testid="suite-compose-name"]').element as HTMLInputElement).disabled).toBe(true)
      expect((w.find('[data-testid="suite-compose-finish"]').element as HTMLButtonElement).disabled).toBe(true)
      expect((w.find('[data-testid="suite-compose-tryrun"]').element as HTMLButtonElement).disabled).toBe(true)
      // 结构照常渲染(只读可看)
      expect(w.find('[data-testid="suite-compose-node-sc-a"]').exists()).toBe(true)
      // 第二道守卫:jsdom 不执行 inert,直接驱动暴露的入口 —— 画布不动、不落库
      const vm = w.vm as unknown as {
        addEdge(a: string, b: string): void
        addUnit(id: string, role: 'main'): Promise<void>
      }
      await vm.addUnit('sc-pay', 'main')
      vm.addEdge('sc-b', 'sc-a')   // 若没拦住会走到成环判断并闪出提示
      await flushPromises()
      expect(w.find('[data-testid="suite-compose-node-sc-pay"]').exists()).toBe(false)
      expect(w.find('[data-testid="suite-compose-cycle"]').exists()).toBe(false)
      expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()
      expect(suitesApi.patchSuite).not.toHaveBeenCalled()
      expect(suitesApi.createSuite).not.toHaveBeenCalled()
      w.unmount()
      vi.restoreAllMocks()
    }
  })

  it('预检交回逐单元的临时调整:随发起带上同一个键(第五步 5-4)', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.runSuite).mockResolvedValue(
      { executionId: 5, batchId: 'suite-5-x', mode: 'chain', units: 2, estimatedRuns: 2 } as never)
    const { w, router } = await mountCompose('/suites/5/compose')
    const push = vi.spyOn(router, 'push')
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'chain', unitCount: 2, estimatedRuns: 2, runCap: 1000,
      gates: 0, degraded: false, inFlight: null, items: [],
    })
    vi.mocked(suitesApi.patchSuite).mockResolvedValue(draftSummary({ suiteId: 5 }))
    await w.find('[data-testid="suite-compose-finish"]').trigger('click')
    await flushPromises()
    await dq('input[value="run"]')!.setValue(true)
    await dq('[data-testid="suite-compose-finish-save"]')!.trigger('click')
    await flushPromises()
    expect(w.findComponent(SuiteRunPreflight).props('open')).toBe(true)
    const ov = { 'sc-a': [{ key: 'maker', service: 'svc', identity: 't1' }] }
    w.findComponent(SuiteRunPreflight).vm.$emit('run', 'personal', ov)
    w.findComponent(SuiteRunPreflight).vm.$emit('run', 'personal', ov)
    expect(suitesApi.runSuite).toHaveBeenCalledTimes(1)
    await flushPromises()
    expect(suitesApi.runSuite)
      .toHaveBeenCalledWith(5, { credentialSource: 'personal', participantOverrides: ov }, undefined)
    expect(push).toHaveBeenCalledWith('/executions/5')
    w.unmount()
  })

  /** 第六轮 P1-01:新建画布 → 完成编排 → 立即运行,预检的执行配置上下文
   *  = 真实归属(创建/保存回包带 projectId;修前 SuiteSummaryOut 无此字段、
   *  save() 也不同步 —— alias 复用组件不走 applyDetail,弹窗上下文 undefined,
   *  同一套工作配置从新建入口与已有入口发起得到不同参数)。 */
  it('新建画布直接运行:预检拿得到归属项目(创建回包带 projectId,第六轮 P1-01)', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(
      draftSummary({ projectId: 55 }))
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(
      detailOf({ suiteId: 7, projectId: 55, rev: 1, mode: 'chain' }))
    vi.mocked(suitesApi.patchSuite).mockResolvedValue(
      draftSummary({ isDraft: false, projectId: 55 }))
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'chain', unitCount: 1, estimatedRuns: 1, runCap: 1000,
      gates: 0, degraded: false, inFlight: null, items: [],
    } as never)

    const { w } = await mountCompose('/suites/new')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()

    await w.find('[data-testid="suite-compose-finish"]').trigger('click')
    await flushPromises()
    await dq('input[value="run"]')!.setValue(true)
    await dq('[data-testid="suite-compose-finish-save"]')!.trigger('click')
    await flushPromises()
    // 完成编排流程里保存落库(拖入即 dirty,finish/save 都走 save()):
    // 保存回包即详情(带归属)—— save() 同步 suiteProjectId,修前只更新
    // rev/能力位,alias 复用组件不走 applyDetail,弹窗 exec-project-id
    // 一直 undefined
    expect(suitesApi.putSuiteComposition).toHaveBeenCalled()

    const pf = w.findComponent(SuiteRunPreflight)
    expect(pf.props('open')).toBe(true)
    // 归属贯通:执行配置上下文 = 55(真实归属),凭证资格按 store 里
    // 55 是否普通项目过滤(测试里无 → null,与既有夹具一致)
    expect(pf.props('execProjectId')).toBe(55)
    w.unmount()
  })

  it('选中段试跑先预检，失败后重试通过才按同一个 ref 发起，连击只提交一次', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf({ modeConfig: { units: { 'sc-b': { ref: 'buy' } } } }))
    vi.mocked(suitesApi.validateSuite).mockRejectedValueOnce(new Error('503')).mockResolvedValueOnce({
      ok: true, mode: 'chain', unitCount: 2, estimatedRuns: 2, runCap: 1000,
      gates: 0, degraded: false, inFlight: null, items: [],
      launch: { inputCredential: 'launch-sig', suiteRev: 4 },  // P1-04-R2 守卫
    })
    let finish!: () => void
    vi.mocked(suitesApi.runSuite).mockImplementationOnce(() => new Promise((resolve) => {
      finish = () => resolve({ executionId: 42, batchId: 'b', mode: 'chain', units: 2, estimatedRuns: 2 })
    }))
    const { w } = await mountCompose('/suites/5/compose')
    w.findComponent({ name: 'VueFlow' }).vm.$emit('node-click', { node: { id: 'sc-b' } })
    await flushPromises()
    await w.find('[data-testid="suite-compose-tryrun"]').trigger('click')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(5, undefined, undefined, { only: ['buy'] }, undefined)
    expect(suitesApi.runSuite).not.toHaveBeenCalled()
    expect(dq('[data-testid="suite-preflight-run"]')!.attributes('disabled')).toBeDefined()
    await dq('[data-testid="suite-preflight-retry"]')!.trigger('click')
    await flushPromises()
    const button = dq('[data-testid="suite-preflight-run"]')!.element as HTMLButtonElement
    button.click()
    button.click()
    await flushPromises()
    expect(button.disabled).toBe(true)
    expect(suitesApi.runSuite).toHaveBeenCalledTimes(1)
    expect(suitesApi.runSuite).toHaveBeenCalledWith(5, { only: ['buy'], credentialSource: 'personal' }, { inputCredential: 'launch-sig', suiteRev: 4 })
    finish()
    await flushPromises()
    w.unmount()
  })

  it('已有 Suite 按 mode 回归合成画布连线:chain → 状态条直接识别为串联', async () => {
    vi.useFakeTimers()
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    const { w, router } = await mountCompose('/suites/5/compose')
    const replace = vi.spyOn(router, 'replace')
    expect(w.find('[data-testid="suite-compose-node-sc-a"]').exists()).toBe(true)
    const status = w.find('[data-testid="suite-compose-status"]').text()
    expect(status).toContain('串联')
    expect(status).toContain('2 单元')
    // 可编辑:改动经自动保存落库
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    vi.advanceTimersByTime(900)
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(replace).not.toHaveBeenCalled()
    w.unmount()
    vi.useRealTimers()
  })
})

describe('SuiteCompose — 加载失败与可编辑位刷新', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.setItem('suite-compose-guide-off', '1')
    vi.useFakeTimers()
  })

  it('详情加载失败:留在本页给重试,不重定向、不新建草稿顶替;重试成功后可编排', async () => {
    vi.mocked(suitesApi.getSuite).mockRejectedValueOnce(new Error('network'))
    const { w, router } = await mountCompose('/suites/5/compose')
    const replace = vi.spyOn(router, 'replace')

    expect(w.find('[data-testid="suite-compose-load-error"]').text()).toContain('加载失败')
    expect(replace).not.toHaveBeenCalled()
    // 加载失败时拖入:不上屏、不落库(不给保存不上去的幽灵节点),就地提示
    const { toast } = await import('@/utils/toast')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    expect(suitesApi.createSuite).not.toHaveBeenCalled()
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()
    expect(w.find('[data-testid="suite-compose-node-sc-login"]').exists()).toBe(false)
    expect(vi.mocked(toast.error).mock.calls[0][0]).toContain('尚未加载成功')

    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    await w.find('[data-testid="suite-compose-retry"]').trigger('click')
    await flushPromises()
    expect(suitesApi.getSuite).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="suite-compose-load-error"]').exists()).toBe(false)
    expect(w.find('[data-testid="suite-compose-node-sc-a"]').exists()).toBe(true)
    expect(replace).not.toHaveBeenCalled()

    // 重试成功 = 可编辑:拖入经自动保存落库
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    vi.advanceTimersByTime(900)
    vi.advanceTimersByTime(900)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    w.unmount()
    vi.useRealTimers()
  })

  it('保存回包能力位 edit=false(权限被收回)→ 此后改动不再落库', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(
      detailOf({ rev: 5, capabilities: CAPS.readonlyMember }))
    const { w } = await mountCompose('/suites/5/compose')

    const flush = async () => {
      vi.advanceTimersByTime(900)
      vi.advanceTimersByTime(900)
      await flushPromises()
    }
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    await flush()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)

    // 回包 edit=false:后续拖入 / 改名都不再发写请求
    await w.find('[data-testid="suite-drawer-add-sc-order"]').trigger('click')
    await flushPromises()
    await flush()
    const name = w.find('[data-testid="suite-compose-name"]')
    await name.setValue('改名')
    await name.trigger('change')
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)
    expect(suitesApi.patchSuite).not.toHaveBeenCalled()
    w.unmount()
    vi.useRealTimers()
  })

  it('新建:首次落库(创建门)失败 → 不上屏、不换 URL;成功后翻开可编辑', async () => {
    vi.mocked(suitesApi.createSuite).mockRejectedValueOnce(
      Object.assign(new Error('forbidden'), { response: { data: { code: 'project_create_denied' } } }))
    const { w, router } = await mountCompose('/suites/new')
    const replace = vi.spyOn(router, 'replace')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    expect(suitesApi.createSuite).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="suite-compose-node-sc-login"]').exists()).toBe(false)
    expect(w.find('[data-testid="suite-compose-empty"]').exists()).toBe(true)
    expect(replace).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('SuiteCompose — 加载不等于改动(自动保存只在用户改动之后)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  // 回归:applyDetail 用同步标志抑制自动保存,但 watch 回调异步执行,回调
  // 真正跑的时候标志已经复位 —— 打开页面 800ms 后保存一次(推进 rev),
  // 立刻离开时已卸载的实例照样保存。真时钟下才看得见(本文件前面的用例
  // 用完假时钟不复位,这里显式切回)。
  it('打开可编辑 Suite,不做任何改动:不触发自动保存', async () => {
    vi.useRealTimers()
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    const { w } = await mountCompose('/suites/5/compose')
    await new Promise((r) => setTimeout(r, 1000))      // 超过自动保存的防抖
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()
    w.unmount()
  })

  it('打开后立刻离开:卸载后不再保存', async () => {
    vi.useRealTimers()
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    const { w } = await mountCompose('/suites/5/compose')
    w.unmount()
    await new Promise((r) => setTimeout(r, 1000))
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()
  })

  // 卸载不让定时器活得比组件久:窗口内的改动立即落盘一次,之后不再补发
  it('改动还在防抖窗口内时卸载:立即落库一次,卸载后不再补发', async () => {
    vi.useFakeTimers()
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockResolvedValue(detailOf({ rev: 5 }))
    const { w } = await mountCompose('/suites/5/compose')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    expect(suitesApi.putSuiteComposition).not.toHaveBeenCalled()    // 还在防抖里
    w.unmount()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)   // 卸载即落盘
    await flushPromises()                                           // 落盘的回包处理完
    vi.advanceTimersByTime(5000)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)   // 之后没有补发
    vi.useRealTimers()
  })

  it('卸载时的落盘失败:不再由已卸载的实例重试', async () => {
    vi.useFakeTimers()
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
    vi.mocked(suitesApi.putSuiteComposition).mockRejectedValueOnce(new Error('network down'))
    const { w } = await mountCompose('/suites/5/compose')
    await w.find('[data-testid="suite-drawer-add-sc-login"]').trigger('click')
    await flushPromises()
    w.unmount()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)   // 卸载时试了一次
    await flushPromises()                                           // 失败分支跑完(该排重试了)
    vi.advanceTimersByTime(30000)
    await flushPromises()
    expect(suitesApi.putSuiteComposition).toHaveBeenCalledTimes(1)   // 没有重试
    vi.useRealTimers()
  })
})

/** ── 检查器方案清单失败态(台账 §3.88 同款③)─────────────────────
 *  useSuiteSchemes 修前失败静默返回空:检查器冒充「无方案」。现在读不到
 *  给错误行 + 重试(强刷)。场景 id 用本文件其它用例没碰过的,避开模块级
 *  方案缓存(它们已把 sc-login / sc-order / sc-pay 缓存成空)。 */
describe('SuiteCompose — 检查器方案清单读不到', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  it('读不到给错误行 + 重试;重试成功补齐选项、错误行消失', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    vi.mocked(composerApi.listRunSchemes).mockRejectedValue(new Error('方案拉取失败'))

    const { w } = await mountCompose('/suites/new')
    const vm = w.vm as unknown as {
      addUnit(id: string, role: 'main'): Promise<void>
    }
    await vm.addUnit('sc-fresh-scheme', 'main')
    await flushPromises()

    const err = w.find('[data-testid="suite-unit-scheme-err-sc-fresh-scheme"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案加载失败')

    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([{
      schemeId: 'sk-1', name: '方案一', isDefault: true,
      dataSetSelection: [], injectionEntryIds: [],
      options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
      repairStatus: 'ready', revision: 1,
    } as never])
    await w.find('[data-testid="suite-unit-scheme-retry-sc-fresh-scheme"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-testid="suite-unit-scheme-err-sc-fresh-scheme"]').exists())
      .toBe(false)
    const opts = w.findAll('[data-testid="suite-unit-settings-sc-fresh-scheme"] option')
      .map((o) => o.text())
    expect(opts).toEqual(['默认方案', '方案一'])
    w.unmount()
  })
})

/** ── 晚到响应的请求归属(§3.89 问题二)───────────────────────────────
 *  修前 loadSchemes 不校验请求归属:A 的请求在途,切到 B 成功之后 A
 *  晚到的失败把 B 的检查器标成「方案加载失败」。 */
describe('SuiteCompose — 晚到的失败不串当前单元', () => {
  function deferred<T>(): {
    promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void
  } {
    let resolve!: (v: T) => void
    let reject!: (e: unknown) => void
    const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
    return { promise, resolve, reject }
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  it('A 的重试在途,切到 B 成功后 A 才失败:B 的检查器不被标失败', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    const lateA = deferred<composerApi.SchemeV2[]>()
    let aArmed = false
    vi.mocked(composerApi.listRunSchemes).mockImplementation(((sid: string) => {
      if (sid !== 'sc-late-a') return Promise.resolve([] as never)
      if (aArmed) return lateA.promise
      return Promise.reject(new Error('boom'))     // A 从未读成功,没有缓存可退
    }) as never)

    const { w } = await mountCompose('/suites/new')
    const vm = w.vm as unknown as {
      addUnit(id: string, role: 'main'): Promise<void>
    }
    await vm.addUnit('sc-late-a', 'main')
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-late-a"]').exists())
      .toBe(true)

    // 重试在途,随后切到 B(立即成功)
    aArmed = true
    await w.find('[data-testid="suite-unit-scheme-retry-sc-late-a"]').trigger('click')
    await vm.addUnit('sc-late-b', 'main')
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-late-b"]').exists())
      .toBe(false)

    // A 的晚到失败这时才回来:B 的检查器不被标失败
    lateA.reject(new Error('late boom'))
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-late-b"]').exists())
      .toBe(false)
    w.unmount()
  })
})

/** ── 数据集晚到的请求归属(§3.90 问题三)───────────────────────────
 *  方案返回后的 datasetOf 循环没有再核对序号:A 等数据集时切到 B
 *  (B 已完整),A 的数据集晚到回来写进检查器的 datasetRows。 */
describe('SuiteCompose — 数据集晚到不串当前单元', () => {
  function deferred<T>(): {
    promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void
  } {
    let resolve!: (v: T) => void
    let reject!: (e: unknown) => void
    const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
    return { promise, resolve, reject }
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  it('A 的数据集晚到,B 的检查器 datasetRows 不被替换', async () => {
    vi.mocked(suitesApi.createSuite).mockResolvedValue(draftSummary())
    const lateDs = deferred<{ datasetId: string; name: string; rows: unknown[] }>()
    vi.mocked(composerApi.listRunSchemes).mockImplementation(((sid: string) => {
      if (sid === 'sc-ds-a') {
        return Promise.resolve([{
          schemeId: 'sk-a', name: 'A方案', isDefault: true, dataSetIds: ['ds-a'],
          dataSetSelection: [], injectionEntryIds: [],
          options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
          repairStatus: 'ready', revision: 1,
        } as never])
      }
      return Promise.resolve([{
        schemeId: 'sk-b', name: 'B方案', isDefault: true, dataSetIds: ['ds-b'],
        dataSetSelection: [], injectionEntryIds: [],
        options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
        repairStatus: 'ready', revision: 1,
      } as never])
    }) as never)
    vi.mocked(composerApi.getDataSet).mockImplementation(((id: string) => {
      if (id === 'ds-a') return lateDs.promise
      return Promise.resolve({ datasetId: 'ds-b', name: 'B数据集', rows: [{}, {}] } as never)
    }) as never)

    const { w } = await mountCompose('/suites/new')
    const vm = w.vm as unknown as {
      addUnit(id: string, role: 'main'): Promise<void>
    }
    // 打开 A:方案已返回,数据集在途
    await vm.addUnit('sc-ds-a', 'main')
    await flushPromises()
    // 切到 B:方案 + 数据集都齐
    await vm.addUnit('sc-ds-b', 'main')
    await flushPromises()

    const rowsOf = () => (w.findComponent({ name: 'UnitSettings' })
      .props('datasetRows') as { datasetId: string; name: string }[])
    expect(rowsOf()).toEqual([
      { datasetId: 'ds-b', name: 'B数据集', rowCount: 2 },
    ])

    // A 的数据集晚到:B 的检查器 datasetRows 不被替换
    lateDs.resolve({ datasetId: 'ds-a', name: 'A数据集', rows: [{}] })
    await flushPromises()
    expect(rowsOf()).toEqual([
      { datasetId: 'ds-b', name: 'B数据集', rowCount: 2 },
    ])
    w.unmount()
  })
})
